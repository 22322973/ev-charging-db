import oracledb
from flask import Blueprint, render_template, request, redirect, url_for, flash

from db import get_db, login_required

garages_bp = Blueprint("garages", __name__)


def load_page(edit=None):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT garage_id, name, city, address FROM garages ORDER BY garage_id"
    )
    garages = cur.fetchall()
    conn.close()
    return render_template("garages.html", garages=garages, edit=edit)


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
    return {
        "n": request.form["name"].strip(),
        "c": request.form["city"].strip(),
        "a": request.form["address"].strip(),
    }


@garages_bp.route("/garages")
@login_required
def list_garages():
    return load_page()


@garages_bp.route("/garages/add", methods=["POST"])
@login_required
def add_garage():
    run_change(
        "INSERT INTO garages (name, city, address) VALUES (:n, :c, :a)",
        read_form(),
        "Garage added",
    )
    return redirect(url_for("garages.list_garages"))


@garages_bp.route("/garages/<int:garage_id>/edit")
@login_required
def edit_garage(garage_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT garage_id, name, city, address FROM garages WHERE garage_id = :id",
        {"id": garage_id},
    )
    row = cur.fetchone()
    conn.close()
    if row is None:
        flash("Garage not found")
        return redirect(url_for("garages.list_garages"))
    return load_page(edit=row)


@garages_bp.route("/garages/<int:garage_id>/update", methods=["POST"])
@login_required
def update_garage(garage_id):
    params = read_form()
    params["id"] = garage_id
    run_change(
        """UPDATE garages SET name = :n, city = :c, address = :a
           WHERE garage_id = :id""",
        params,
        "Garage updated",
    )
    return redirect(url_for("garages.list_garages"))


@garages_bp.route("/garages/<int:garage_id>/delete", methods=["POST"])
@login_required
def delete_garage(garage_id):
    run_change(
        "DELETE FROM garages WHERE garage_id = :id",
        {"id": garage_id},
        "Garage deleted",
    )
    return redirect(url_for("garages.list_garages"))