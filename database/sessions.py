from decimal import Decimal, ROUND_HALF_UP

from flask import Blueprint, g, url_for

from auth import require_roles
from chargers import get_charger_options
from db import call, one
from ops import (Rejected, action, choice_list, decimal_number, field, identifier, local_datetime,
                 locked_row, matched, mutate, options, page, records, require_row)
from payments import lock_session, payment_action, submit_payment
from vehicles import customer_lock, customer_options, is_customer


sessions_bp = Blueprint("sessions", __name__)
ROLES = ("admin", "employee", "customer")
STAFF = ("admin", "employee")
ENDPOINT = "sessions.list_sessions"
PAYMENT_STATES = ("pending", "paid", "failed", "unrecorded")
SESSION_SELECT = """SELECT d.session_id, d.user_id, d.user_name, d.garage, d.charger_id, d.charger_type,
                           d.start_time, d.end_time, d.duration_hours, d.energy_kwh, d.tariff,
                           d.price_per_kwh, d.cost, COALESCE(d.payment_status, 'unrecorded') AS payment_status,
                           v.model AS vehicle, v.plate_number, c.garage_id
                    FROM v_session_details d JOIN sessions s ON s.session_id = d.session_id
                    JOIN chargers c ON c.charger_id = d.charger_id
                    LEFT JOIN vehicles v ON v.vehicle_id = s.vehicle_id"""


def session_fields():
    fields = []
    vehicle_filter = "WHERE u.is_active = 1"
    args = ()
    if is_customer():
        vehicle_filter += " AND u.user_id = %s"
        args = (g.user["user_id"],)
    else:
        fields.append(field("user_id", "Customer", "select", options=customer_options()))
    vehicles = choice_list(
        f"""SELECT v.vehicle_id AS id, CONCAT(v.model, ' · ', COALESCE(v.plate_number, 'No plate'),
                                              ' · ', u.username) AS label
            FROM vehicles v JOIN users u ON u.user_id = v.user_id
            {vehicle_filter} ORDER BY u.username, v.model, v.vehicle_id""",
        args,
    )
    return fields + [
        field("vehicle_id", "Vehicle", "select", required=False, options=vehicles),
        field("charger_id", "Charger", "select", options=get_charger_options(available_only=True)),
        field("start_time", "Start time", "datetime-local"),
        field("end_time", "End time", "datetime-local"),
        energy_field(),
    ]


def energy_field(value=""):
    return field("energy_kwh", "Energy (kWh)", "number", value=value, min="0", max="999999.99", step="0.01")


def read_energy():
    return decimal_number("energy_kwh", "energy", "0", "999999.99", 2)


def visible_sessions():
    if is_customer():
        return SESSION_SELECT + " WHERE d.user_id = %s", (g.user["user_id"],)
    return SESSION_SELECT, ()


def row_actions(row, *, details=True):
    key = dict(session_id=row["session_id"])
    actions = [action(url_for("sessions.session_detail", **key), "Details")] if details else []
    if not is_customer() and row["payment_status"] == "pending":
        actions.append(action(url_for("sessions.update_energy", **key), "Update energy", "post",
                              fields=[energy_field(row["energy_kwh"])]))
    if row["payment_status"] in ("pending", "failed"):
        actions.append(payment_action(url_for("sessions.pay_session", **key)))
    if g.user["role_name"] == "admin" and row["payment_status"] == "pending":
        actions.append(action(url_for("sessions.delete_session", **key), "Delete", "post",
                              confirm="Remove this unpaid session and its pending payment?"))
    return actions


def session_columns():
    columns = [("session_id", "ID"), ("garage", "Garage"), ("charger_type", "Connector"), ("vehicle", "Vehicle"),
               ("start_time", "Start"), ("duration_hours", "Hours"), ("energy_kwh", "Energy (kWh)"),
               ("cost", "Cost"), ("payment_status", "Payment")]
    if not is_customer():
        columns.insert(1, ("user_name", "Customer"))
    return columns


@sessions_bp.get("/sessions")
@require_roles(*ROLES)
def list_sessions():
    sql, args = visible_sessions()
    garage_choices = choice_list("SELECT garage_id AS id, name AS label FROM garages ORDER BY name, garage_id")
    search = ("session_id", "garage", "vehicle", "plate_number")
    if not is_customer():
        search += ("user_name",)
    state = page(
        ENDPOINT, sql, args, searchable=search,
        filters=(("garage_id", "Garage", garage_choices), ("payment_status", "Payment", options(PAYMENT_STATES))),
        sort={"new": ("Newest", "start_time DESC, session_id DESC"),
              "energy": ("Highest energy", "energy_kwh DESC, session_id DESC"),
              "cost": ("Highest cost", "cost DESC, session_id DESC")},
    )
    for row in state["rows"]:
        row["_actions"] = row_actions(row)
    return records(
        **state, title="Charging sessions",
        description="Register sessions and review calculated energy costs and payment status.",
        columns=session_columns(), fields=session_fields(), form_action=url_for("sessions.add_session"),
        form_title="Register session", submit_label="Register session",
    )


@sessions_bp.get("/sessions/<int:session_id>")
@require_roles(*ROLES)
def session_detail(session_id):
    sql, args = visible_sessions()
    condition = " AND " if is_customer() else " WHERE "
    row = require_row(one(sql + condition + "d.session_id = %s", (*args, session_id)))
    row["_actions"] = row_actions(row, details=False)
    return records(
        title=f"Session #{session_id}", description=f"{row['garage']} · Charger #{row['charger_id']}",
        columns=session_columns() + [("end_time", "End"), ("plate_number", "Plate"),
                                     ("tariff", "Tariff"), ("price_per_kwh", "Price per kWh")],
        rows=[row], back_url=url_for(ENDPOINT),
    )


def expected_cost(energy, tariff):
    cost = (energy * tariff["price_per_kwh"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if cost > Decimal("99999999.99"):
        raise Rejected("The calculated price exceeds the supported amount.")
    return cost


def verify_cost(cursor, session_id, tariff, cost):
    cursor.execute("SELECT tariff_id, cost FROM sessions WHERE session_id = %s", (session_id,))
    session = cursor.fetchone()
    if not session or session["tariff_id"] != tariff["tariff_id"] or session["cost"] != cost:
        raise Rejected("The database did not preserve the expected tariff and cost. No changes were saved.")


@sessions_bp.post("/sessions/add")
@require_roles(*ROLES)
def add_session():
    def apply(cursor):
        user_id = g.user["user_id"] if is_customer() else identifier("user_id", "customer")
        charger_id = identifier("charger_id", "charger")
        vehicle_id = identifier("vehicle_id", "vehicle", required=False)
        start = local_datetime("start_time", "start time")
        end = local_datetime("end_time", "end time")
        duration_seconds = (end - start).total_seconds()
        if duration_seconds < 18 or duration_seconds > 3599999964:
            raise Rejected("End time must follow the start by at least 18 seconds and fit the supported duration.")
        energy = read_energy()
        customer_lock(cursor, user_id)
        charger = locked_row(cursor, "SELECT status FROM chargers WHERE charger_id = %s FOR UPDATE", (charger_id,))
        if charger["status"] != "available":
            raise Rejected("Choose an available charger.")
        if vehicle_id is not None and not matched(
            cursor, "SELECT vehicle_id FROM vehicles WHERE vehicle_id = %s AND user_id = %s FOR UPDATE",
            (vehicle_id, user_id),
        ):
            raise Rejected("Select a vehicle owned by the session customer.")
        if matched(cursor, """SELECT session_id FROM sessions WHERE charger_id = %s
                              AND start_time < %s AND end_time > %s LIMIT 1 FOR UPDATE""", (charger_id, end, start)):
            raise Rejected("This charger already has a session during that time.")
        if vehicle_id is not None and matched(
            cursor, """SELECT session_id FROM sessions WHERE vehicle_id = %s
                       AND start_time < %s AND end_time > %s LIMIT 1 FOR UPDATE""", (vehicle_id, end, start),
        ):
            raise Rejected("This vehicle already has a session during that time.")
        cursor.execute(
            """SELECT tariff_id, price_per_kwh FROM tariffs WHERE valid_from <= %s
               ORDER BY valid_from DESC, tariff_id DESC LIMIT 1 FOR SHARE""", (start.date(),),
        )
        tariff = cursor.fetchone()
        if tariff is None:
            raise Rejected("No tariff was effective at the start of this session.")
        cost = expected_cost(energy, tariff)
        _, outputs = call(cursor, "sp_register_session", (user_id, charger_id, vehicle_id, start, end, energy), out=1)
        session_id = outputs[0]
        verify_cost(cursor, session_id, tariff, cost)
        if not matched(cursor, "SELECT payment_id FROM payments WHERE session_id = %s AND amount = %s AND status = 'pending'",
                       (session_id, cost)):
            raise Rejected("The database did not create the pending payment. No changes were saved.")
        return session_id

    return mutate(ENDPOINT, apply, lambda session_id: f"Session #{session_id} registered with a pending payment.")


@sessions_bp.post("/sessions/<int:session_id>/energy")
@require_roles(*STAFF)
def update_energy(session_id):
    def apply(cursor):
        energy = read_energy()
        session = lock_session(cursor, session_id)
        cursor.execute("SELECT status FROM payments WHERE session_id = %s FOR UPDATE", (session_id,))
        payment = cursor.fetchone()
        if not payment or payment["status"] != "pending":
            raise Rejected("Energy may be corrected only while the payment is pending.")
        cursor.execute("SELECT tariff_id, price_per_kwh FROM tariffs WHERE tariff_id = %s FOR SHARE", (session["tariff_id"],))
        tariff = cursor.fetchone()
        if tariff is None:
            raise Rejected("This session has no historical tariff for repricing.")
        cost = expected_cost(energy, tariff)
        cursor.execute("UPDATE sessions SET energy_kwh = %s WHERE session_id = %s", (energy, session_id))
        verify_cost(cursor, session_id, tariff, cost)
        cursor.execute("SELECT amount FROM payments WHERE session_id = %s", (session_id,))
        if cursor.fetchone()["amount"] != cost:
            raise Rejected("The database did not refresh the pending payment. No changes were saved.")

    return mutate(ENDPOINT, apply, "Session energy and its pending charge updated.")


@sessions_bp.post("/sessions/<int:session_id>/pay")
@require_roles(*ROLES)
def pay_session(session_id):
    return submit_payment(session_id, ENDPOINT)


@sessions_bp.post("/sessions/<int:session_id>/delete")
@require_roles("admin")
def delete_session(session_id):
    def apply(cursor):
        lock_session(cursor, session_id)
        cursor.execute("SELECT status FROM payments WHERE session_id = %s FOR UPDATE", (session_id,))
        payment = cursor.fetchone()
        if not payment or payment["status"] != "pending":
            raise Rejected("Only sessions with pending payments can be deleted.")
        cursor.execute("DELETE FROM sessions WHERE session_id = %s", (session_id,))

    return mutate(ENDPOINT, apply, "Unpaid session deleted.")
