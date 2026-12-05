import oracledb
from flask import Blueprint, render_template, request, redirect, url_for, flash
from werkzeug.security import generate_password_hash

from db import get_db, login_required

users_bp = Blueprint("users", __name__)


def load_page(edit=None):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """SELECT u.user_id, u.username, u.name, r.role_name, u.is_active
           FROM users u
           JOIN roles r ON r.role_id = u.role_id
           ORDER BY u.user_id"""
    )
    users = cur.fetchall()
    cur.execute("SELECT role_id, role_name FROM roles ORDER BY role_id")
    roles = cur.fetchall()
    conn.close()
    return render_template("users.html", users=users, roles=roles, edit=edit)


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


@users_bp.route("/users")
@login_required
def list_users():
    return load_page()


@users_bp.route("/users/add", methods=["POST"])
@login_required
def add_user():
    password = request.form["password"].strip()
    if not password:
        flash("Password is required for a new user")
        return redirect(url_for("users.list_users"))

    run_change(
        """INSERT INTO users (username, password_hash, name, role_id, is_active)
           VALUES (:u, :p, :n, :r, :a)""",
        {
            "u": request.form["username"].strip(),
            "p": generate_password_hash(password),
            "n": request.form["name"].strip(),
            "r": request.form["role_id"],
            "a": 1 if request.form.get("is_active") else 0,
        },
        "User added",
    )
    return redirect(url_for("users.list_users"))


@users_bp.route("/users/<int:user_id>/edit")
@login_required
def edit_user(user_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """SELECT user_id, username, name, role_id, is_active
           FROM users WHERE user_id = :id""",
        {"id": user_id},
    )
    row = cur.fetchone()
    conn.close()
    if row is None:
        flash("User not found")
        return redirect(url_for("users.list_users"))
    return load_page(edit=row)


@users_bp.route("/users/<int:user_id>/update", methods=["POST"])
@login_required
def update_user(user_id):
    password = request.form.get("password", "").strip()
    params = {
        "u": request.form["username"].strip(),
        "n": request.form["name"].strip(),
        "r": request.form["role_id"],
        "a": 1 if request.form.get("is_active") else 0,
        "id": user_id,
    }
    if password:
        params["p"] = generate_password_hash(password)
        sql = """UPDATE users
                 SET username = :u, password_hash = :p, name = :n, role_id = :r, is_active = :a
                 WHERE user_id = :id"""
    else:
        sql = """UPDATE users
                 SET username = :u, name = :n, role_id = :r, is_active = :a
                 WHERE user_id = :id"""

    run_change(sql, params, "User updated")
    return redirect(url_for("users.list_users"))


@users_bp.route("/users/<int:user_id>/delete", methods=["POST"])
@login_required
def delete_user(user_id):
    run_change(
        "DELETE FROM users WHERE user_id = :id",
        {"id": user_id},
        "User deleted",
    )
    return redirect(url_for("users.list_users"))