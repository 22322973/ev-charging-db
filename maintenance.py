from flask import Blueprint, g, url_for

from auth import require_roles
from chargers import get_charger_options
from db import call, one
from ops import (Rejected, action, calendar_date, decimal_number, edit_fields, field, identifier,
                 locked_row, matched, mutate, options, page, records, require_row, text)


maintenance_bp = Blueprint("maintenance", __name__)
ROLES = ("admin", "employee", "technician")
ENDPOINT = "maintenance.list_maintenance"


def maintenance_fields(chargers, editing):
    specs = [] if editing else [field("charger_id", "Charger", "select", options=chargers)]
    return specs + [field("issue", "Issue", maxlength=200), field("reported_on", "Reported on", "date")]


def maintenance_values(cursor):
    issue = text("issue", "an issue description", 200)
    reported = calendar_date("reported_on", "report date")
    cursor.execute("SELECT CURRENT_DATE AS today")
    if reported > cursor.fetchone()["today"]:
        raise Rejected("The report date cannot be in the future.")
    return issue, reported


def load_page(edit=None):
    chargers = get_charger_options()
    state = page(
        ENDPOINT,
        """SELECT m.maintenance_id, c.charger_id, c.charger_type, g.name AS garage,
                  m.issue, m.reported_on, m.resolved_on, m.cost,
                  CASE WHEN m.resolved_on IS NULL THEN 'open' ELSE 'closed' END AS status
           FROM maintenance m JOIN chargers c ON c.charger_id = m.charger_id
           JOIN garages g ON g.garage_id = c.garage_id""",
        searchable=("issue", "garage", "charger_id"),
        filters=(("status", "Status", options(("open", "closed"))), ("charger_id", "Charger", chargers)),
        sort={"new": ("Newest report", "reported_on DESC, maintenance_id DESC"),
              "open": ("Open issues first", "resolved_on IS NOT NULL, reported_on DESC, maintenance_id DESC"),
              "cost": ("Highest cost", "cost DESC, maintenance_id DESC")},
    )
    for row in state["rows"]:
        row["_actions"] = []
        if row["status"] == "open":
            key = dict(mid=row["maintenance_id"])
            row["_actions"] = [
                action(url_for("maintenance.edit_maintenance", **key), "Edit"),
                action(url_for("maintenance.close_maintenance", **key), "Close", "post",
                       fields=[field("cost", "Resolution cost", "number", row["cost"], required=False,
                                     min="0", max="99999999.99", step="0.01")],
                       confirm="Close this maintenance record?"),
            ]
            if g.user["role_name"] == "admin" and row["cost"] is None:
                row["_actions"].append(action(url_for("maintenance.delete_maintenance", **key), "Delete", "post",
                                              confirm="Delete this open maintenance record?"))
    fields = maintenance_fields(chargers, bool(edit))
    return records(
        **state, title="Maintenance", description="Report charger issues and record their resolution and cost.",
        columns=[("charger_id", "Charger"), ("garage", "Garage"), ("issue", "Issue"), ("reported_on", "Reported"),
                 ("resolved_on", "Resolved"), ("status", "Status"), ("cost", "Cost")],
        fields=edit_fields(fields, edit) if edit else fields,
        form_action=url_for("maintenance.update_maintenance", mid=edit["maintenance_id"]) if edit else url_for("maintenance.add_maintenance"),
        form_title="Edit maintenance issue" if edit else "Report an issue",
        submit_label="Save changes" if edit else "Report issue", cancel_url=url_for(ENDPOINT) if edit else None,
    )


def lock_record(cursor, mid):
    cursor.execute("SELECT charger_id FROM maintenance WHERE maintenance_id = %s", (mid,))
    record = require_row(cursor.fetchone())
    locked_row(cursor, "SELECT charger_id FROM chargers WHERE charger_id = %s FOR UPDATE", (record["charger_id"],))
    return locked_row(cursor, "SELECT * FROM maintenance WHERE maintenance_id = %s FOR UPDATE", (mid,))


@maintenance_bp.get("/maintenance")
@require_roles(*ROLES)
def list_maintenance():
    return load_page()


@maintenance_bp.post("/maintenance/add")
@require_roles(*ROLES)
def add_maintenance():
    def apply(cursor):
        charger_id = identifier("charger_id", "charger")
        issue, reported = maintenance_values(cursor)
        locked_row(cursor, "SELECT charger_id FROM chargers WHERE charger_id = %s FOR UPDATE", (charger_id,))
        cursor.execute("INSERT INTO maintenance (charger_id, issue, reported_on) VALUES (%s, %s, %s)",
                       (charger_id, issue, reported))

    return mutate(ENDPOINT, apply, "Maintenance issue opened. The charger is now under maintenance.")


@maintenance_bp.get("/maintenance/<int:mid>/edit")
@require_roles(*ROLES)
def edit_maintenance(mid):
    return load_page(require_row(one(
        "SELECT * FROM maintenance WHERE maintenance_id = %s AND resolved_on IS NULL", (mid,),
    )))


@maintenance_bp.post("/maintenance/<int:mid>/update")
@require_roles(*ROLES)
def update_maintenance(mid):
    def apply(cursor):
        issue, reported = maintenance_values(cursor)
        if lock_record(cursor, mid)["resolved_on"] is not None:
            raise Rejected("Closed maintenance records are retained as history.")
        cursor.execute("UPDATE maintenance SET issue = %s, reported_on = %s WHERE maintenance_id = %s",
                       (issue, reported, mid))

    return mutate(ENDPOINT, apply, "Maintenance issue updated.")


@maintenance_bp.post("/maintenance/<int:mid>/close")
@require_roles(*ROLES)
def close_maintenance(mid):
    def apply(cursor):
        cost = decimal_number("cost", "resolution cost", "0", "99999999.99", 2, required=False)
        record = lock_record(cursor, mid)
        if record["resolved_on"] is not None:
            raise Rejected("This maintenance record is already closed.")
        cursor.execute("SELECT CURRENT_DATE AS today")
        if record["reported_on"] > cursor.fetchone()["today"]:
            raise Rejected("The record cannot close before its report date.")
        call(cursor, "sp_close_maintenance", (mid, cost if cost is not None else record["cost"]))

    return mutate(ENDPOINT, apply, "Maintenance issue closed.")


@maintenance_bp.post("/maintenance/<int:mid>/delete")
@require_roles("admin")
def delete_maintenance(mid):
    def apply(cursor):
        record = lock_record(cursor, mid)
        if record["resolved_on"] is not None or record["cost"] is not None:
            raise Rejected("Resolved issues and those with a cost are retained as history.")
        cursor.execute("DELETE FROM maintenance WHERE maintenance_id = %s", (mid,))
        if not matched(cursor, """SELECT maintenance_id FROM maintenance WHERE charger_id = %s
                                  AND resolved_on IS NULL LIMIT 1 FOR UPDATE""", (record["charger_id"],)):
            cursor.execute("UPDATE chargers SET status = 'available' WHERE charger_id = %s AND status = 'maintenance'",
                           (record["charger_id"],))

    return mutate(ENDPOINT, apply, "Maintenance issue deleted.")
