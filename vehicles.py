from flask import Blueprint, g, url_for

from auth import require_roles
from db import one
from ops import (Rejected, action, choice_list, decimal_number, edit_fields, field, identifier,
                 locked_row, matched, mutate, page, records, require_row, text)


vehicles_bp = Blueprint("vehicles", __name__)
ROLES = ("admin", "employee", "customer")
ENDPOINT = "vehicles.list_vehicles"


def is_customer():
    return g.user["role_name"] == "customer"


def customer_options():
    return choice_list(
        """SELECT u.user_id AS id, CONCAT(u.name, ' (', u.username, ')') AS label
           FROM users u JOIN roles r ON r.role_id = u.role_id
           WHERE r.role_name = 'customer' AND u.is_active = 1 ORDER BY u.name, u.user_id"""
    )


def customer_lock(cursor, user_id):
    cursor.execute("SELECT role_id, is_active FROM users WHERE user_id = %s FOR UPDATE", (user_id,))
    user = cursor.fetchone()
    if (not user or not user["is_active"] or not matched(
            cursor, "SELECT role_id FROM roles WHERE role_id = %s AND role_name = 'customer'", (user["role_id"],)
    )):
        raise Rejected("Choose an active customer.")


def vehicle_scope(vehicle_id):
    sql = "SELECT * FROM vehicles WHERE vehicle_id = %s"
    if is_customer():
        return sql + " AND user_id = %s", (vehicle_id, g.user["user_id"])
    return sql, (vehicle_id,)


def vehicle_fields(owners):
    fields = [] if is_customer() else [field("user_id", "Owner", "select", options=owners)]
    return fields + [
        field("model", "Model", maxlength=60),
        field("battery_kwh", "Battery capacity (kWh)", "number", min="0.1", max="9999.9", step="0.1"),
        field("plate_number", "Plate number", required=False, maxlength=15),
    ]


def vehicle_values():
    return (text("model", "a model", 60), decimal_number("battery_kwh", "battery capacity", "0.1", "9999.9", 1),
            text("plate_number", "a plate number", 15, required=False))


def load_page(edit=None):
    sql = """SELECT v.vehicle_id, v.user_id, v.model, v.battery_kwh, v.plate_number, u.name AS owner,
                    (SELECT COUNT(*) FROM sessions s WHERE s.vehicle_id = v.vehicle_id) AS session_count
             FROM vehicles v JOIN users u ON u.user_id = v.user_id"""
    args = ()
    owners = []
    filters = ()
    searchable = ("model", "plate_number")
    if is_customer():
        sql += " WHERE v.user_id = %s"
        args = (g.user["user_id"],)
    else:
        owners = customer_options()
        if edit and all(user_id != edit["user_id"] for user_id, _ in owners):
            owner = one("SELECT name FROM users WHERE user_id = %s", (edit["user_id"],))
            owners.append((edit["user_id"], owner["name"]))
        filters = (("user_id", "Owner", owners),)
        searchable += ("owner",)
    state = page(
        ENDPOINT, sql, args, searchable=searchable, filters=filters,
        sort={"model": ("Model", "model, vehicle_id"), "new": ("Newest", "vehicle_id DESC"),
              "battery": ("Battery capacity", "battery_kwh DESC, vehicle_id")},
    )
    for row in state["rows"]:
        key = dict(vehicle_id=row["vehicle_id"])
        row["_actions"] = [
            action(url_for("vehicles.vehicle_history", **key), "History"),
            action(url_for("vehicles.edit_vehicle", **key), "Edit"),
        ]
        if row["session_count"] == 0:
            row["_actions"].append(action(url_for("vehicles.delete_vehicle", **key), "Delete", "post",
                                          confirm="Remove this vehicle?"))
    fields = vehicle_fields(owners)
    columns = [("model", "Model"), ("plate_number", "Plate"), ("battery_kwh", "Battery (kWh)"), ("session_count", "Sessions")]
    if not is_customer():
        columns.insert(0, ("owner", "Owner"))
    return records(
        **state, title="Vehicles", description="Manage registered vehicles and review their charging history.",
        columns=columns, fields=edit_fields(fields, edit) if edit else fields,
        form_action=url_for("vehicles.update_vehicle", vehicle_id=edit["vehicle_id"]) if edit else url_for("vehicles.add_vehicle"),
        form_title="Edit vehicle" if edit else "Register vehicle",
        submit_label="Save changes" if edit else "Register vehicle", cancel_url=url_for(ENDPOINT) if edit else None,
    )


@vehicles_bp.get("/vehicles")
@require_roles(*ROLES)
def list_vehicles():
    return load_page()


@vehicles_bp.get("/vehicles/<int:vehicle_id>")
@require_roles(*ROLES)
def vehicle_history(vehicle_id):
    vehicle = require_row(one(*vehicle_scope(vehicle_id)))
    state = page(
        "vehicles.vehicle_history",
        """SELECT s.session_id, d.garage, s.start_time, s.end_time, s.duration_hours, s.energy_kwh, s.cost, d.payment_status
           FROM sessions s JOIN v_session_details d ON d.session_id = s.session_id
           WHERE s.vehicle_id = %s AND s.user_id = %s""", (vehicle_id, vehicle["user_id"]),
        searchable=("garage",),
        sort={"new": ("Newest", "start_time DESC, session_id DESC"), "energy": ("Highest energy", "energy_kwh DESC, session_id DESC")},
        route_values={"vehicle_id": vehicle_id},
    )
    for row in state["rows"]:
        row["_actions"] = [action(url_for("sessions.session_detail", session_id=row["session_id"]), "Details")]
    return records(
        **state, title=vehicle["model"], description=f"Charging history for {vehicle['plate_number'] or 'this vehicle'}.",
        columns=[("session_id", "ID"), ("garage", "Garage"), ("start_time", "Start"), ("end_time", "End"),
                 ("duration_hours", "Hours"), ("energy_kwh", "Energy (kWh)"), ("cost", "Cost"), ("payment_status", "Payment")],
        back_url=url_for(ENDPOINT),
    )


@vehicles_bp.post("/vehicles/add")
@require_roles(*ROLES)
def add_vehicle():
    def apply(cursor):
        owner = g.user["user_id"] if is_customer() else identifier("user_id", "owner")
        values = vehicle_values()
        customer_lock(cursor, owner)
        cursor.execute("INSERT INTO vehicles (user_id, model, battery_kwh, plate_number) VALUES (%s, %s, %s, %s)",
                       (owner, *values))

    return mutate(ENDPOINT, apply, "Vehicle registered.")


@vehicles_bp.get("/vehicles/<int:vehicle_id>/edit")
@require_roles(*ROLES)
def edit_vehicle(vehicle_id):
    return load_page(require_row(one(*vehicle_scope(vehicle_id))))


@vehicles_bp.post("/vehicles/<int:vehicle_id>/update")
@require_roles(*ROLES)
def update_vehicle(vehicle_id):
    def apply(cursor):
        sql, args = vehicle_scope(vehicle_id)
        owner = g.user["user_id"] if is_customer() else identifier("user_id", "owner")
        values = vehicle_values()
        cursor.execute(sql, args)
        existing = require_row(cursor.fetchone())
        if existing["user_id"] != owner:
            customer_lock(cursor, owner)
        vehicle = locked_row(cursor, sql + " FOR UPDATE", args)
        if vehicle["user_id"] != existing["user_id"]:
            raise Rejected("The owner changed while you were editing. Reload the vehicle and try again.")
        if vehicle["user_id"] != owner and matched(
            cursor, "SELECT session_id FROM sessions WHERE vehicle_id = %s LIMIT 1 FOR UPDATE", (vehicle_id,),
        ):
            raise Rejected("A vehicle with charging history must keep its recorded owner.")
        cursor.execute("UPDATE vehicles SET user_id = %s, model = %s, battery_kwh = %s, plate_number = %s WHERE vehicle_id = %s",
                       (owner, *values, vehicle_id))

    return mutate(ENDPOINT, apply, "Vehicle updated.")


@vehicles_bp.post("/vehicles/<int:vehicle_id>/delete")
@require_roles(*ROLES)
def delete_vehicle(vehicle_id):
    def apply(cursor):
        sql, args = vehicle_scope(vehicle_id)
        locked_row(cursor, sql + " FOR UPDATE", args)
        if matched(cursor, "SELECT session_id FROM sessions WHERE vehicle_id = %s LIMIT 1 FOR UPDATE", (vehicle_id,)):
            raise Rejected("This vehicle has charging history and cannot be removed.")
        cursor.execute("DELETE FROM vehicles WHERE vehicle_id = %s", (vehicle_id,))

    return mutate(ENDPOINT, apply, "Vehicle removed.")
