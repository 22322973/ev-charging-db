from datetime import datetime

import oracledb
from flask import Blueprint, render_template, request, redirect, url_for, flash

from db import get_db, login_required

maintenance_bp = Blueprint("maintenance", __name__)


def fmt(d):
    return d.strftime("%Y-%m-%d") if d else ""


def load_page(edit=None):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """SELECT m.maintenance_id, c.charger_id, c.charger_type, g.name,
                  m.issue, m.reported_on, m.resolved_on, m.cost
           FROM maintenance m
           JOIN chargers c ON c.charger_id = m.charger_id
           JOIN garages g ON g.garage_id = c.garage_id
           ORDER BY m.maintenance_id"""
    )
    records = [
        (r[0], r[1], r[2], r[3], r[4], fmt(r[5]), fmt(r[6]), r[7])
        for r in cur.fetchall()
    ]
    cur.execute(
        """SELECT c.charger_id, c.charger_type, g.name
           FROM chargers c JOIN garages g ON g.garage_id = c.garage_id
           ORDER BY c.charger_id"""
    )
    chargers = cur.fetchall()
    conn.close()
    return render_template("maintenance.html", records=records, chargers=chargers, edit=edit)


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


def read_form():
    resolved = request.form.get("resolved_on", "").strip()
    cost = request.form.get("cost", "").strip()
    return {
        "c": request.form["charger_id"],
        "i": request.form["issue"],
        "r": datetime.strptime(request.form["reported_on"], "%Y-%m-%d"),
        "s": datetime.strptime(resolved, "%Y-%m-%d") if resolved else None,
        "k": cost if cost else None,
    }


@maintenance_bp.route("/maintenance")
@login_required
def list_maintenance():
    return load_page()


@maintenance_bp.route("/maintenance/add", methods=["POST"])
@login_required
def add_maintenance():
    run_change(
        """INSERT INTO maintenance (charger_id, issue, reported_on, resolved_on, cost)
           VALUES (:c, :i, :r, :s, :k)""",
        read_form(),
        "Maintenance record added",
    )
    return redirect(url_for("maintenance.list_maintenance"))


@maintenance_bp.route("/maintenance/<int:mid>/edit")
@login_required
def edit_maintenance(mid):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """SELECT maintenance_id, charger_id, issue, reported_on, resolved_on, cost
           FROM maintenance WHERE maintenance_id = :id""",
        {"id": mid},
    )
    row = cur.fetchone()
    conn.close()
    if row is None:
        flash("Record not found")
        return redirect(url_for("maintenance.list_maintenance"))
    edit = (row[0], row[1], row[2], fmt(row[3]), fmt(row[4]),
            row[5] if row[5] is not None else "")
    return load_page(edit=edit)


@maintenance_bp.route("/maintenance/<int:mid>/update", methods=["POST"])
@login_required
def update_maintenance(mid):
    params = read_form()
    params["id"] = mid
    run_change(
        """UPDATE maintenance
           SET charger_id = :c, issue = :i, reported_on = :r, resolved_on = :s, cost = :k
           WHERE maintenance_id = :id""",
        params,
        "Maintenance record updated",
    )
    return redirect(url_for("maintenance.list_maintenance"))


@maintenance_bp.route("/maintenance/<int:mid>/delete", methods=["POST"])
@login_required
def delete_maintenance(mid):
    run_change(
        "DELETE FROM maintenance WHERE maintenance_id = :id",
        {"id": mid},
        "Maintenance record deleted",
    )
    return redirect(url_for("maintenance.list_maintenance"))