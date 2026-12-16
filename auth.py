"""Authentication and request-time access control."""
from functools import wraps
from hashlib import sha256
from hmac import compare_digest

from flask import abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from db import one

DUMMY_HASH = generate_password_hash("unusable-authentication-value")
ROLES = {"admin", "employee", "technician", "customer"}


def _credential_stamp(password_hash):
    return sha256(password_hash.encode()).hexdigest()


def load_user():
    g.user = None
    if "user_id" not in session:
        return
    user = one(
        """SELECT u.user_id, u.name, u.username, u.email, u.is_active, u.password_hash,
                  u.user_type, u.created_at, r.role_name, garages.name AS garage
           FROM users u JOIN roles r ON r.role_id = u.role_id
           LEFT JOIN garages ON garages.garage_id = u.garage_id
           WHERE u.user_id = %s""",
        (session["user_id"],),
    )
    if user:
        stamp = _credential_stamp(user.pop("password_hash"))
        user["role_name"] = user["role_name"].lower()
        if user["is_active"] == 1 and user["role_name"] in ROLES and compare_digest(stamp, session.get("credential", "")):
            g.user = user
            return
    session.clear()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def require_roles(*roles):
    def decorate(view):
        @login_required
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user["role_name"] not in roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorate


def login():
    if g.user:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = None
        if 0 < len(username) <= 50 and 0 < len(password) <= 256:
            user = one(
                """SELECT u.user_id, u.password_hash, u.is_active, r.role_name
                   FROM users u JOIN roles r ON r.role_id = u.role_id
                   WHERE u.username = %s""",
                (username,),
            )
        candidate_hash = user["password_hash"] if user else DUMMY_HASH
        try:
            valid = check_password_hash(candidate_hash, password[:256])
        except ValueError:
            valid = False
        if valid and user and user["is_active"] == 1 and user["role_name"].lower() in ROLES:
            session.clear()
            session.permanent = True
            session["user_id"] = user["user_id"]
            session["credential"] = _credential_stamp(user["password_hash"])
            return redirect(url_for("dashboard"))
        flash("The username or password was incorrect.", "danger")
    return render_template("login.html")


def logout():
    session.clear()
    return redirect(url_for("login"))
