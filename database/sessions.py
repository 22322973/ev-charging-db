from datetime import datetime

import oracledb
from flask import Blueprint, render_template, request, redirect, url_for, flash, session

from db import get_db, login_required

sessions_bp = Blueprint("sessions", __name__)

METHODS = ["card", "app", "invoice"]


def is_customer():
    return session.get("role") == "customer"


def fmt(d):
    return d.strftime("%Y-%m-%d %H:%M") if d else ""


def load_page():
    conn = get_db()
    cur = conn.cursor()
    if is_customer():
        uid = {"owner": session["user_id"]}
        cur.execute(
            """SELECT session_id, user_name, garage, charger_type, start_time,
                      duration_hours, energy_kwh, cost, payment_status
               FROM v_session_details WHERE user_id = :owner
               ORDER BY start_time DESC""",
            uid,
        )
    else:
        cur.execute(
            """SELECT session_id, user_name, garage, charger_type, start_time,
                      duration_hours, energy_kwh, cost, payment_status
               FROM v_session_details ORDER BY start_time DESC"""
        )
    rows = [
        (r[0], r[1], r[2], r[3], fmt(r[4]), r[5], r[6], r[7], r[8])
        for r in cur.fetchall()
    ]
    if is_customer():
        cur.execute("SELECT username, name FROM users WHERE user_id = :owner", uid)
        customers = cur.fetchall()
        cur.execute(
            """SELECT v.plate_number, v.model, u.name
               FROM vehicles v JOIN users u ON u.user_id = v.user_id
               WHERE v.user_id = :owner ORDER BY v.model""",
            uid,
        )
        vehicles = cur.fetchall()
    else:
        cur.execute(
            """SELECT u.username, u.name FROM users u
               JOIN roles r ON r.role_id = u.role_id
               WHERE r.role_name = 'customer' ORDER BY u.name"""
        )
        customers = cur.fetchall()
        cur.execute(
            """SELECT v.plate_number, v.model, u.name
               FROM vehicles v JOIN users u ON u.user_id = v.user_id
               ORDER BY u.name, v.model"""
        )
        vehicles = cur.fetchall()
    cur.execute(
        """SELECT c.charger_id, c.charger_type, g.name, c.status
           FROM chargers c JOIN garages g ON g.garage_id = c.garage_id
           ORDER BY c.charger_id"""
    )
    chargers = cur.fetchall()
    conn.close()
    return render_template(
        "sessions.html", sessions=rows, customers=customers,
        vehicles=vehicles, chargers=chargers, methods=METHODS,
    )


def run_change(action, ok_message):
    conn = get_db()
    cur = conn.cursor()
    try:
        action(cur)
        conn.commit()
        flash(ok_message)
    except oracledb.DatabaseError as e:
        conn.rollback()
        flash("Database error: " + str(e))
    finally:
        conn.close()


def owns_session(session_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT COUNT(*) FROM sessions WHERE session_id = :id AND user_id = :owner",
        {"id": session_id, "owner": session["user_id"]},
    )
    count = cur.fetchone()[0]
    conn.close()
    return count > 0


@sessions_bp.route("/sessions")
@login_required
def list_sessions():
    return load_page()


@sessions_bp.route("/sessions/add", methods=["POST"])
@login_required
def add_session():
    start = datetime.strptime(request.form["start_time"], "%Y-%m-%dT%H:%M")
    end = datetime.strptime(request.form["end_time"], "%Y-%m-%dT%H:%M")

    def action(cur):
        if is_customer():
            cur.execute("SELECT username FROM users WHERE user_id = :owner",
                        {"owner": session["user_id"]})
            username = cur.fetchone()[0]
        else:
            username = request.form["username"]
        cur.callproc("sp_create_session", [
            username,
            int(request.form["charger_id"]),
            request.form["plate_number"],
            start, end,
            float(request.form["energy_kwh"]),
        ])

    run_change(action, "Session added (a pending payment was created)")
    return redirect(url_for("sessions.list_sessions"))


@sessions_bp.route("/sessions/<int:session_id>/energy", methods=["POST"])
@login_required
def update_energy(session_id):
    if is_customer():
        flash("Customers cannot change a session's energy")
        return redirect(url_for("sessions.list_sessions"))

    def action(cur):
        cur.execute(
            "UPDATE sessions SET energy_kwh = :e WHERE session_id = :id",
            {"e": request.form["energy_kwh"], "id": session_id},
        )

    run_change(action, "Energy updated (cost recalculated by trigger)")
    return redirect(url_for("sessions.list_sessions"))


@sessions_bp.route("/sessions/<int:session_id>/pay", methods=["POST"])
@login_required
def pay_session(session_id):
    if is_customer() and not owns_session(session_id):
        flash("You can only pay your own sessions")
        return redirect(url_for("sessions.list_sessions"))

    def action(cur):
        cur.callproc("sp_pay_session", [session_id, request.form["method"]])

    run_change(action, "Payment completed")
    return redirect(url_for("sessions.list_sessions"))


@sessions_bp.route("/sessions/<int:session_id>/delete", methods=["POST"])
@login_required
def delete_session(session_id):
    if is_customer():
        flash("Customers cannot delete sessions")
        return redirect(url_for("sessions.list_sessions"))

    def action(cur):
        cur.execute("DELETE FROM sessions WHERE session_id = :id", {"id": session_id})

    run_change(action, "Session deleted (its payment was deleted too)")
    return redirect(url_for("sessions.list_sessions"))