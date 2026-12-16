from flask import Blueprint, g, request, url_for

from auth import require_roles
from db import one
from ops import (Rejected, action, choice_list, decimal_number, edit_fields, field, identifier,
                 locked_row, matched, mutate, options, page, records, require_row, select)


chargers_bp = Blueprint("chargers", __name__)
ROLES = ("admin", "employee", "technician")
MANAGERS = ("admin", "employee")
TYPES = ("Type2", "CCS", "CHAdeMO")
STATUSES = ("available", "in_use", "maintenance", "offline")
ENDPOINT = "chargers.list_chargers"


def get_charger_options(available_only=False):
    condition = "WHERE c.status = 'available'" if available_only else ""
    return choice_list(
        f"""SELECT c.charger_id AS id, CONCAT('#', c.charger_id, ' · ', g.name, ' · ', c.charger_type) AS label
            FROM chargers c JOIN garages g ON g.garage_id = c.garage_id
            {condition} ORDER BY g.name, c.charger_id"""
    )


def charger_fields(garages):
    specs = []
    if g.user["role_name"] in MANAGERS:
        specs = [
            field("garage_id", "Garage", "select", options=garages),
            field("charger_type", "Connector", "select", options=[(kind, kind) for kind in TYPES]),
            field("power_kw", "Charging power (kW)", "number", min="0.1", max="9999.9", step="0.1"),
        ]
    return specs + [field("status", "Status", "select", "available", options=options(STATUSES))]


def charger_values():
    return (identifier("garage_id", "garage"), select("charger_type", "connector", TYPES),
            decimal_number("power_kw", "charging power", "0.1", "9999.9", 1))


def load_page(edit=None):
    garages = choice_list("SELECT garage_id AS id, name AS label FROM garages ORDER BY name, garage_id")
    state = page(
        ENDPOINT,
        """SELECT c.charger_id, c.garage_id, c.charger_type, c.power_kw, c.status,
                  v.garage, v.total_sessions, v.open_issues,
                  (SELECT COUNT(*) FROM maintenance m WHERE m.charger_id = c.charger_id) AS maintenance_records,
                  (SELECT COALESCE(SUM(s.duration_hours), 0) FROM sessions s
                   WHERE s.charger_id = c.charger_id) AS recorded_hours
           FROM chargers c JOIN v_charger_status v ON v.charger_id = c.charger_id""",
        searchable=("charger_id", "garage", "charger_type"),
        filters=(("garage_id", "Garage", garages), ("status", "Status", options(STATUSES))),
        sort={"id": ("Charger ID", "charger_id"), "power": ("Highest power", "power_kw DESC, charger_id"),
              "use": ("Most used", "recorded_hours DESC, charger_id")},
    )
    for row in state["rows"]:
        key = dict(charger_id=row["charger_id"])
        row["_actions"] = [action(url_for("chargers.edit_charger", **key), "Edit")]
        if g.user["role_name"] == "admin" and not row["total_sessions"] and not row["maintenance_records"]:
            row["_actions"].append(action(url_for("chargers.delete_charger", **key), "Delete", "post",
                                          confirm="Delete this charger?"))
    may_add = g.user["role_name"] in MANAGERS
    fields = charger_fields(garages) if edit or may_add else []
    form_action = url_for("chargers.add_charger") if may_add else None
    if edit:
        fields = edit_fields(fields, edit)
        form_action = url_for("chargers.update_charger", charger_id=edit["charger_id"])
    return records(
        **state, title="Chargers", description="Monitor availability, connector types, and recorded usage.",
        columns=[("charger_id", "ID"), ("garage", "Garage"), ("charger_type", "Connector"), ("power_kw", "Power (kW)"),
                 ("status", "Status"), ("total_sessions", "Sessions"), ("recorded_hours", "Recorded hours"),
                 ("open_issues", "Open issues")],
        fields=fields, form_action=form_action, form_title="Edit charger" if edit else "Register charger",
        submit_label="Save changes" if edit else "Register charger", cancel_url=url_for(ENDPOINT) if edit else None,
    )


@chargers_bp.get("/chargers")
@require_roles(*ROLES)
def list_chargers():
    return load_page()


@chargers_bp.post("/chargers/add")
@require_roles(*MANAGERS)
def add_charger():
    def apply(cursor):
        status = select("status", "status", STATUSES)
        cursor.execute(
            "INSERT INTO chargers (garage_id, charger_type, power_kw, status) VALUES (%s, %s, %s, %s)",
            (*charger_values(), status),
        )

    return mutate(ENDPOINT, apply, "Charger registered.")


@chargers_bp.get("/chargers/<int:charger_id>/edit")
@require_roles(*ROLES)
def edit_charger(charger_id):
    return load_page(require_row(one("SELECT * FROM chargers WHERE charger_id = %s", (charger_id,))))


def charger_has_history(cursor, charger_id):
    return (matched(cursor, "SELECT session_id FROM sessions WHERE charger_id = %s LIMIT 1 FOR UPDATE", (charger_id,))
            or matched(cursor, "SELECT maintenance_id FROM maintenance WHERE charger_id = %s LIMIT 1 FOR UPDATE", (charger_id,)))


@chargers_bp.post("/chargers/<int:charger_id>/update")
@require_roles(*ROLES)
def update_charger(charger_id):
    def apply(cursor):
        status = select("status", "status", STATUSES)
        charger = locked_row(cursor, "SELECT * FROM chargers WHERE charger_id = %s FOR UPDATE", (charger_id,))
        if status != "maintenance" and matched(
            cursor, """SELECT maintenance_id FROM maintenance
                       WHERE charger_id = %s AND resolved_on IS NULL LIMIT 1 FOR UPDATE""", (charger_id,),
        ):
            raise Rejected("Close open maintenance records before changing this charger's status.")
        if g.user["role_name"] == "technician":
            if any(name in request.form for name in ("garage_id", "charger_type", "power_kw")):
                raise Rejected("Technicians may change the status only.")
            cursor.execute("UPDATE chargers SET status = %s WHERE charger_id = %s", (status, charger_id))
            return
        garage, connector, power = charger_values()
        if (garage != charger["garage_id"] or connector != charger["charger_type"]) and charger_has_history(cursor, charger_id):
            raise Rejected("This charger has history. Its garage and connector must be preserved.")
        cursor.execute(
            """UPDATE chargers SET garage_id = %s, charger_type = %s, power_kw = %s, status = %s
               WHERE charger_id = %s""", (garage, connector, power, status, charger_id),
        )

    return mutate(ENDPOINT, apply, "Charger updated.")


@chargers_bp.post("/chargers/<int:charger_id>/delete")
@require_roles("admin")
def delete_charger(charger_id):
    def apply(cursor):
        locked_row(cursor, "SELECT charger_id FROM chargers WHERE charger_id = %s FOR UPDATE", (charger_id,))
        if charger_has_history(cursor, charger_id):
            raise Rejected("This charger has charging or maintenance history. Set it offline to retire it.")
        cursor.execute("DELETE FROM chargers WHERE charger_id = %s", (charger_id,))

    return mutate(ENDPOINT, apply, "Charger deleted.")
