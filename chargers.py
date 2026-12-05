import oracledb
from flask import Blueprint, render_template, request, redirect, url_for, flash

from db import get_db, login_required

chargers_bp = Blueprint("chargers", __name__)

TYPES = ["Type2", "CCS", "CHAdeMO"]
STATUSES = ["available", "in_use", "maintenance", "offline"]


def load_page(edit=None):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """SELECT c.charger_id, g.name, c.charger_type, c.power_kw, c.status
           FROM chargers c JOIN garages g ON g.garage_id = c.garage_id
           ORDER BY c.charger_id"""
    )
    chargers = cur.fetchall()
    cur.execute("SELECT garage_id, name FROM garages ORDER BY name")
    garages = cur.fetchall()
    conn.close()
    return render_template(
        "chargers.html", chargers=chargers, garages=garages,
        types=TYPES, statuses=STATUSES, edit=edit,
    )


def run_change(sql, params, ok_message):
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        conn.commit()
        flash(ok_message)
    except oracledb.DatabaseError as e:
        conn.rollback()
        flash("Database error: " + str(e))
    finally:
        conn.close()


@chargers_bp.route("/chargers")
@login_required
def list_chargers():
    return load_page()


@chargers_bp.route("/chargers/add", methods=["POST"])
@login_required
def add_charger():
    run_change(
        """INSERT INTO chargers (garage_id, charger_type, power_kw, status)
           VALUES (:g, :t, :p, :s)""",
        {"g": request.form["garage_id"], "t": request.form["charger_type"],
         "p": request.form["power_kw"], "s": request.form["status"]},
        "Charger added",
    )
    return redirect(url_for("chargers.list_chargers"))


@chargers_bp.route("/chargers/<int:charger_id>/edit")
@login_required
def edit_charger(charger_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """SELECT charger_id, garage_id, charger_type, power_kw, status
           FROM chargers WHERE charger_id = :id""",
        {"id": charger_id},
    )
    row = cur.fetchone()
    conn.close()
    if row is None:
        flash("Charger not found")
        return redirect(url_for("chargers.list_chargers"))
    return load_page(edit=row)


@chargers_bp.route("/chargers/<int:charger_id>/update", methods=["POST"])
@login_required
def update_charger(charger_id):
    run_change(
        """UPDATE chargers
           SET garage_id = :g, charger_type = :t, power_kw = :p, status = :s
           WHERE charger_id = :id""",
        {"g": request.form["garage_id"], "t": request.form["charger_type"],
         "p": request.form["power_kw"], "s": request.form["status"], "id": charger_id},
        "Charger updated",
    )
    return redirect(url_for("chargers.list_chargers"))


@chargers_bp.route("/chargers/<int:charger_id>/delete", methods=["POST"])
@login_required
def delete_charger(charger_id):
    run_change(
        "DELETE FROM chargers WHERE charger_id = :id",
        {"id": charger_id},
        "Charger deleted",
    )
    return redirect(url_for("chargers.list_chargers"))