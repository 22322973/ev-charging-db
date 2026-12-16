from flask import Blueprint, g, url_for

from auth import require_roles
from db import one
from ops import (Rejected, action, calendar_date, decimal_number, edit_fields, field, locked_row,
                 matched, mutate, options, page, records, require_row, text)


tariffs_bp = Blueprint("tariffs", __name__)
ENDPOINT = "tariffs.list_tariffs"
ROLES = ("admin", "employee")


def tariff_fields():
    return [
        field("name", "Name", maxlength=50),
        field("price_per_kwh", "Price per kWh", "number", min="0", max="999.999", step="0.001"),
        field("valid_from", "Effective date", "date"),
    ]


def tariff_values():
    return (text("name", "a tariff name", 50),
            decimal_number("price_per_kwh", "price per kWh", "0", "999.999", 3),
            calendar_date("valid_from", "effective date"))


def load_page(edit=None):
    state = page(
        ENDPOINT,
        """SELECT t.tariff_id, t.name, t.price_per_kwh, t.valid_from,
                  CASE WHEN t.valid_from > CURRENT_DATE THEN 'scheduled'
                       WHEN t.tariff_id = (SELECT a.tariff_id FROM tariffs a WHERE a.valid_from <= CURRENT_DATE
                                           ORDER BY a.valid_from DESC, a.tariff_id DESC LIMIT 1) THEN 'effective'
                       ELSE 'historical' END AS status,
                  (SELECT COUNT(*) FROM sessions s WHERE s.tariff_id = t.tariff_id) AS sessions
           FROM tariffs t""",
        searchable=("name",),
        filters=(("status", "Status", options(("effective", "scheduled", "historical"))),),
        sort={"date": ("Latest effective date", "valid_from DESC, tariff_id DESC"),
              "price": ("Highest price", "price_per_kwh DESC, tariff_id DESC"), "name": ("Name", "name, tariff_id")},
    )
    admin = g.user["role_name"] == "admin"
    for row in state["rows"]:
        row["_actions"] = []
        if admin:
            key = dict(tariff_id=row["tariff_id"])
            row["_actions"].append(action(url_for("tariffs.edit_tariff", **key), "Edit"))
            if not row["sessions"] and row["status"] == "scheduled":
                row["_actions"].append(action(url_for("tariffs.delete_tariff", **key), "Delete", "post",
                                              confirm="Delete this unused scheduled tariff?"))
    fields = tariff_fields() if admin else []
    form_action = url_for("tariffs.add_tariff") if admin else None
    if edit:
        fields = edit_fields(fields, edit)
        form_action = url_for("tariffs.update_tariff", tariff_id=edit["tariff_id"])
    return records(
        **state, title="Tariffs",
        description="Review current and scheduled energy prices. A tariff change must leave recorded sessions intact.",
        columns=[("name", "Tariff"), ("price_per_kwh", "Price per kWh"), ("valid_from", "Effective date"),
                 ("status", "Status"), ("sessions", "Sessions")],
        fields=fields, form_action=form_action, form_title="Edit tariff" if edit else "Create tariff",
        submit_label="Save changes" if edit else "Create tariff", cancel_url=url_for(ENDPOINT) if edit else None,
    )


def validate_tariff_date(cursor, effective, tariff_id=0):
    if matched(cursor, "SELECT tariff_id FROM tariffs WHERE valid_from = %s AND tariff_id <> %s LIMIT 1 FOR UPDATE",
               (effective, tariff_id)):
        raise Rejected("A tariff already has that effective date.")
    if matched(cursor, "SELECT session_id FROM sessions WHERE start_time >= %s LIMIT 1 FOR UPDATE", (effective,)):
        raise Rejected("Choose an effective date after all recorded sessions to protect their pricing.")


@tariffs_bp.get("/tariffs")
@require_roles(*ROLES)
def list_tariffs():
    return load_page()


@tariffs_bp.post("/tariffs/add")
@require_roles("admin")
def add_tariff():
    def apply(cursor):
        name, price, effective = tariff_values()
        validate_tariff_date(cursor, effective)
        cursor.execute("INSERT INTO tariffs (name, price_per_kwh, valid_from) VALUES (%s, %s, %s)",
                       (name, price, effective))

    return mutate(ENDPOINT, apply, "Tariff created.")


@tariffs_bp.get("/tariffs/<int:tariff_id>/edit")
@require_roles("admin")
def edit_tariff(tariff_id):
    return load_page(require_row(one("SELECT * FROM tariffs WHERE tariff_id = %s", (tariff_id,))))


@tariffs_bp.post("/tariffs/<int:tariff_id>/update")
@require_roles("admin")
def update_tariff(tariff_id):
    def apply(cursor):
        name, price, effective = tariff_values()
        tariff = locked_row(cursor, "SELECT * FROM tariffs WHERE tariff_id = %s FOR UPDATE", (tariff_id,))
        if price != tariff["price_per_kwh"] or effective != tariff["valid_from"]:
            if matched(cursor, "SELECT session_id FROM sessions WHERE tariff_id = %s LIMIT 1 FOR UPDATE", (tariff_id,)):
                raise Rejected("This tariff has been used. Keep its price and effective date and create a new tariff.")
            validate_tariff_date(cursor, effective, tariff_id)
            if effective != tariff["valid_from"] and matched(
                cursor, "SELECT session_id FROM sessions WHERE start_time >= %s LIMIT 1 FOR UPDATE", (tariff["valid_from"],),
            ):
                raise Rejected("Moving this tariff could change how past sessions are priced.")
        cursor.execute("UPDATE tariffs SET name = %s, price_per_kwh = %s, valid_from = %s WHERE tariff_id = %s",
                       (name, price, effective, tariff_id))

    return mutate(ENDPOINT, apply, "Tariff updated.")


@tariffs_bp.post("/tariffs/<int:tariff_id>/delete")
@require_roles("admin")
def delete_tariff(tariff_id):
    def apply(cursor):
        tariff = locked_row(cursor, """SELECT valid_from, CURRENT_DATE AS today FROM tariffs
                                      WHERE tariff_id = %s FOR UPDATE""", (tariff_id,))
        if tariff["valid_from"] <= tariff["today"] or matched(
            cursor, "SELECT session_id FROM sessions WHERE tariff_id = %s LIMIT 1 FOR UPDATE", (tariff_id,),
        ):
            raise Rejected("Only unused scheduled tariffs can be deleted.")
        cursor.execute("DELETE FROM tariffs WHERE tariff_id = %s", (tariff_id,))

    return mutate(ENDPOINT, apply, "Tariff deleted.")
