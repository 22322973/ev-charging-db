from flask import Blueprint, g, request, url_for

from auth import require_roles
from db import one
from ops import action, edit_fields, field, locked_row, matched, mutate, page, records, require_row, Rejected, text


garages_bp = Blueprint("garages", __name__)
ROLES = ("admin", "employee")
ENDPOINT = "garages.list_garages"


def garage_fields():
    return [
        field("name", "Name", maxlength=100),
        field("city", "City", value="Trondheim", maxlength=60, required=False),
        field("address", "Address", maxlength=150, required=False),
    ]


def garage_values(*, creating=False):
    default_city = "Trondheim" if creating and "city" not in request.form else None
    return (text("name", "a garage name", 100), text("city", "a city", 60, required=False, default=default_city),
            text("address", "an address", 150, required=False))


def load_page(edit=None):
    state = page(
        ENDPOINT,
        """SELECT g.garage_id, g.name, g.city, g.address,
                  (SELECT COUNT(*) FROM chargers c WHERE c.garage_id = g.garage_id) AS chargers,
                  (SELECT COUNT(*) FROM users u WHERE u.garage_id = g.garage_id) AS assigned_users
           FROM garages g""",
        searchable=("name", "city", "address"),
        sort={"name": ("Name", "name, garage_id"), "new": ("Newest", "garage_id DESC"),
              "chargers": ("Charger count", "chargers DESC, garage_id")},
    )
    for row in state["rows"]:
        key = dict(garage_id=row["garage_id"])
        row["_actions"] = [
            action(url_for("garages.garage_detail", **key), "Details"),
            action(url_for("garages.edit_garage", **key), "Edit"),
        ]
        if g.user["role_name"] == "admin" and not row["chargers"] and not row["assigned_users"]:
            row["_actions"].append(action(url_for("garages.delete_garage", **key), "Delete", "post",
                                          confirm="Delete this garage?"))
    fields = garage_fields()
    return records(
        **state,
        title="Garages",
        description="Manage charging sites and see their associated chargers.",
        columns=[("name", "Garage"), ("city", "City"), ("address", "Address"), ("chargers", "Chargers")],
        fields=edit_fields(fields, edit) if edit else fields,
        form_action=url_for("garages.update_garage", garage_id=edit["garage_id"]) if edit else url_for("garages.add_garage"),
        form_title="Edit garage" if edit else "Add garage",
        submit_label="Save changes" if edit else "Add garage",
        cancel_url=url_for(ENDPOINT) if edit else None,
    )


@garages_bp.get("/garages")
@require_roles(*ROLES)
def list_garages():
    return load_page()


@garages_bp.get("/garages/<int:garage_id>")
@require_roles(*ROLES)
def garage_detail(garage_id):
    garage = require_row(one("SELECT name, city, address FROM garages WHERE garage_id = %s", (garage_id,)))
    stats = one(
        """SELECT COUNT(s.session_id) AS sessions, COALESCE(SUM(s.energy_kwh), 0) AS energy_kwh,
                  COALESCE(SUM(s.cost), 0) AS billed
           FROM chargers c LEFT JOIN sessions s ON s.charger_id = c.charger_id
           WHERE c.garage_id = %s""",
        (garage_id,),
    )
    endpoint = "garages.garage_detail"
    # Endpoint values are needed for pagination and search on a specific garage.
    state = page(
        endpoint,
        """SELECT c.charger_id, c.charger_type, c.power_kw, c.status, v.total_sessions, v.open_issues
           FROM chargers c JOIN v_charger_status v ON v.charger_id = c.charger_id
           WHERE c.garage_id = %s""",
        (garage_id,),
        sort={"id": ("Charger ID", "charger_id"), "power": ("Charging power", "power_kw DESC, charger_id")},
        route_values={"garage_id": garage_id},
    )
    city = ", ".join(part for part in (garage["address"], garage["city"]) if part)
    return records(
        **state, title=garage["name"], description=city,
        columns=[("charger_id", "Charger"), ("charger_type", "Connector"), ("power_kw", "Power (kW)"),
                 ("status", "Status"), ("total_sessions", "Sessions"), ("open_issues", "Open issues")],
        stats=[("Charging sessions", stats["sessions"]), ("Energy (kWh)", stats["energy_kwh"]), ("Billed", stats["billed"])],
        back_url=url_for(ENDPOINT),
    )


@garages_bp.post("/garages/add")
@require_roles(*ROLES)
def add_garage():
    def apply(cursor):
        cursor.execute("INSERT INTO garages (name, city, address) VALUES (%s, %s, %s)", garage_values(creating=True))

    return mutate(ENDPOINT, apply, "Garage added.")


@garages_bp.get("/garages/<int:garage_id>/edit")
@require_roles(*ROLES)
def edit_garage(garage_id):
    return load_page(require_row(one("SELECT * FROM garages WHERE garage_id = %s", (garage_id,))))


@garages_bp.post("/garages/<int:garage_id>/update")
@require_roles(*ROLES)
def update_garage(garage_id):
    def apply(cursor):
        values = garage_values()
        locked_row(cursor, "SELECT garage_id FROM garages WHERE garage_id = %s FOR UPDATE", (garage_id,))
        cursor.execute("UPDATE garages SET name = %s, city = %s, address = %s WHERE garage_id = %s",
                       (*values, garage_id))

    return mutate(ENDPOINT, apply, "Garage updated.")


@garages_bp.post("/garages/<int:garage_id>/delete")
@require_roles("admin")
def delete_garage(garage_id):
    def apply(cursor):
        locked_row(cursor, "SELECT garage_id FROM garages WHERE garage_id = %s FOR UPDATE", (garage_id,))
        if (matched(cursor, "SELECT charger_id FROM chargers WHERE garage_id = %s LIMIT 1 FOR UPDATE", (garage_id,))
                or matched(cursor, "SELECT user_id FROM users WHERE garage_id = %s LIMIT 1 FOR UPDATE", (garage_id,))):
            raise Rejected("Remove or move related chargers and user assignments before deleting this garage.")
        cursor.execute("DELETE FROM garages WHERE garage_id = %s", (garage_id,))

    return mutate(ENDPOINT, apply, "Garage deleted.")
