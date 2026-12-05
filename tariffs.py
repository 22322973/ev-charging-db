from datetime import datetime

import oracledb
from flask import Blueprint, render_template, request, redirect, url_for, flash

from db import get_db, login_required

tariffs_bp = Blueprint("tariffs", __name__)


def load_page(edit=None):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT tariff_id, name, price_per_kwh, valid_from FROM tariffs ORDER BY tariff_id"
    )
    tariffs = [
        (r[0], r[1], r[2], r[3].strftime("%Y-%m-%d")) for r in cur.fetchall()
    ]
    conn.close()
    return render_template("tariffs.html", tariffs=tariffs, edit=edit)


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
        "n": request.form["name"],
        "p": request.form["price_per_kwh"],
        "d": datetime.strptime(request.form["valid_from"], "%Y-%m-%d"),
    }


@tariffs_bp.route("/tariffs")
@login_required
def list_tariffs():
    return load_page()


@tariffs_bp.route("/tariffs/add", methods=["POST"])
@login_required
def add_tariff():
    run_change(
        "INSERT INTO tariffs (name, price_per_kwh, valid_from) VALUES (:n, :p, :d)",
        read_form(),
        "Tariff added",
    )
    return redirect(url_for("tariffs.list_tariffs"))


@tariffs_bp.route("/tariffs/<int:tariff_id>/edit")
@login_required
def edit_tariff(tariff_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT tariff_id, name, price_per_kwh, valid_from FROM tariffs WHERE tariff_id = :id",
        {"id": tariff_id},
    )
    row = cur.fetchone()
    conn.close()
    if row is None:
        flash("Tariff not found")
        return redirect(url_for("tariffs.list_tariffs"))
    return load_page(edit=(row[0], row[1], row[2], row[3].strftime("%Y-%m-%d")))


@tariffs_bp.route("/tariffs/<int:tariff_id>/update", methods=["POST"])
@login_required
def update_tariff(tariff_id):
    params = read_form()
    params["id"] = tariff_id
    run_change(
        """UPDATE tariffs SET name = :n, price_per_kwh = :p, valid_from = :d
           WHERE tariff_id = :id""",
        params,
        "Tariff updated",
    )
    return redirect(url_for("tariffs.list_tariffs"))


@tariffs_bp.route("/tariffs/<int:tariff_id>/delete", methods=["POST"])
@login_required
def delete_tariff(tariff_id):
    run_change(
        "DELETE FROM tariffs WHERE tariff_id = :id",
        {"id": tariff_id},
        "Tariff deleted",
    )
    return redirect(url_for("tariffs.list_tariffs"))