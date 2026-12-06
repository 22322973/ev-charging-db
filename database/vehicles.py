import oracledb
from flask import Blueprint, render_template, request, redirect, url_for, flash, session

from db import get_db, login_required

vehicles_bp = Blueprint("vehicles", __name__)


def is_customer():
    return session.get("role") == "customer"


def load_page(edit=None):
    conn = get_db()
    cur = conn.cursor()
    if is_customer():
        uid = {"owner": session["user_id"]}
        cur.execute(
            """SELECT v.vehicle_id, u.name, v.model, v.battery_kwh, v.plate_number
               FROM vehicles v JOIN users u ON u.user_id = v.user_id
               WHERE v.user_id = :owner ORDER BY v.vehicle_id""",
            uid,
        )
        vehicles = cur.fetchall()
        cur.execute("SELECT user_id, name FROM users WHERE user_id = :owner", uid)
        owners = cur.fetchall()
    else:
        cur.execute(
            """SELECT v.vehicle_id, u.name, v.model, v.battery_kwh, v.plate_number
               FROM vehicles v JOIN users u ON u.user_id = v.user_id
               ORDER BY v.vehicle_id"""
        )
        vehicles = cur.fetchall()
        cur.execute(
            """SELECT u.user_id, u.name FROM users u
               JOIN roles r ON r.role_id = u.role_id
               WHERE r.role_name = 'customer' ORDER BY u.name"""
        )
        owners = cur.fetchall()
    conn.close()
    return render_template("vehicles.html", vehicles=vehicles, owners=owners, edit=edit)


def run_change(sql, params, ok_message):
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        if cur.rowcount == 0:
            conn.rollback()
            flash("Nothing changed (vehicle not found or not yours)")
        else:
            conn.commit()
            flash(ok_message)
    except oracledb.DatabaseError as e:
        conn.rollback()
        flash("Database error: " + str(e))
    finally:
        conn.close()


def owner_id():
    return session["user_id"] if is_customer() else request.form["user_id"]


@vehicles_bp.route("/vehicles")
@login_required
def list_vehicles():
    return load_page()


@vehicles_bp.route("/vehicles/add", methods=["POST"])
@login_required
def add_vehicle():
    run_change(
        """INSERT INTO vehicles (user_id, model, battery_kwh, plate_number)
           VALUES (:u, :m, :b, :p)""",
        {"u": owner_id(), "m": request.form["model"],
         "b": request.form["battery_kwh"], "p": request.form["plate_number"]},
        "Vehicle added",
    )
    return redirect(url_for("vehicles.list_vehicles"))


@vehicles_bp.route("/vehicles/<int:vehicle_id>/edit")
@login_required
def edit_vehicle(vehicle_id):
    sql = """SELECT vehicle_id, user_id, model, battery_kwh, plate_number
             FROM vehicles WHERE vehicle_id = :id"""
    params = {"id": vehicle_id}
    if is_customer():
        sql += " AND user_id = :owner"
        params["owner"] = session["user_id"]
    conn = get_db()
    cur = conn.cursor()
    cur.execute(sql, params)
    row = cur.fetchone()
    conn.close()
    if row is None:
        flash("Vehicle not found")
        return redirect(url_for("vehicles.list_vehicles"))
    return load_page(edit=row)


@vehicles_bp.route("/vehicles/<int:vehicle_id>/update", methods=["POST"])
@login_required
def update_vehicle(vehicle_id):
    sql = """UPDATE vehicles
             SET user_id = :u, model = :m, battery_kwh = :b, plate_number = :p
             WHERE vehicle_id = :id"""
    params = {"u": owner_id(), "m": request.form["model"],
              "b": request.form["battery_kwh"], "p": request.form["plate_number"],
              "id": vehicle_id}
    if is_customer():
        sql += " AND user_id = :owner"
        params["owner"] = session["user_id"]
    run_change(sql, params, "Vehicle updated")
    return redirect(url_for("vehicles.list_vehicles"))


@vehicles_bp.route("/vehicles/<int:vehicle_id>/delete", methods=["POST"])
@login_required
def delete_vehicle(vehicle_id):
    sql = "DELETE FROM vehicles WHERE vehicle_id = :id"
    params = {"id": vehicle_id}
    if is_customer():
        sql += " AND user_id = :owner"
        params["owner"] = session["user_id"]
    run_change(sql, params, "Vehicle deleted")
    return redirect(url_for("vehicles.list_vehicles"))