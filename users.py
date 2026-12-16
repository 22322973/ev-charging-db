from flask import Blueprint, abort, g, request, url_for
from werkzeug.security import generate_password_hash

from auth import require_roles
from db import one
from ops import (Rejected, action, choice_list, edit_fields, field, identifier,
                 matched, mutate, options, page, records, require_row, text)


users_bp = Blueprint("users", __name__)
ENDPOINT = "users.list_users"
ROLE_DESCRIPTIONS = {
    "admin": "Account and role administration, asset management, operations, and reports",
    "employee": "Charging operations, customer vehicles, payments, maintenance, and reports",
    "technician": "Charger status and maintenance operations",
    "customer": "Own profile, vehicles, charging sessions, and payments",
}


def user_fields(roles, garages, editing):
    return [
        field("name", "Full name", maxlength=100), field("username", "Username", maxlength=50),
        field("email", "Email", "email", required=False, maxlength=120),
        field("password", "New password (optional)" if editing else "Password", "password",
              required=not editing, minlength=12, maxlength=128, autocomplete="new-password"),
        field("role_id", "Role", "select", options=roles),
        field("is_active", "Account status", "select", 1, options=[(1, "Active"), (0, "Inactive")]),
        field("user_type", "Customer type", "select", required=False, options=options(("Private", "Shared"))),
        field("garage_id", "Assigned garage", "select", required=False, options=garages),
    ]


def user_values(editing):
    name = text("name", "a full name", 100)
    username = text("username", "a username", 50)
    email = text("email", "an email address", 120, required=False)
    if email and (email.count("@") != 1 or any(character.isspace() for character in email)
                  or not all(email.split("@"))):
        raise Rejected("Enter a valid email address.")
    password = request.form.get("password", "")
    if (password or not editing) and (not 12 <= len(password) <= 128 or not password.strip()):
        raise Rejected("Use a password of 12 to 128 characters.")
    role_id = identifier("role_id", "role")
    active = request.form.get("is_active", "1")
    if active not in ("0", "1", "on"):
        raise Rejected("Choose an account status.")
    user_type = request.form.get("user_type") or None
    if user_type not in (None, "Private", "Shared"):
        raise Rejected("Choose a valid customer type.")
    garage_id = identifier("garage_id", "garage", required=False)
    return (username, name, email, role_id, int(active != "0"), user_type, garage_id,
            generate_password_hash(password) if password else None)


def allowed_role(cursor, role_id, user_type, garage_id):
    cursor.execute("SELECT role_name FROM roles WHERE role_id = %s", (role_id,))
    role = cursor.fetchone()
    if not role or role["role_name"] not in ROLE_DESCRIPTIONS:
        raise Rejected("Choose a valid application role.")
    if role["role_name"] != "customer" and (user_type or garage_id):
        raise Rejected("Customer type and garage assignment apply to customers only.")
    return role["role_name"]


def guard_admin(cursor):
    # Serialize account administration, then check the actor against the latest committed role.
    cursor.execute("SELECT role_id FROM roles WHERE role_name = 'admin' FOR UPDATE")
    admin = cursor.fetchone()
    cursor.execute("SELECT role_id, is_active FROM users WHERE user_id = %s FOR UPDATE", (g.user["user_id"],))
    actor = cursor.fetchone()
    if not admin or not actor or actor["role_id"] != admin["role_id"] or not actor["is_active"]:
        abort(403)


def load_page(edit=None):
    roles = choice_list("SELECT role_id AS id, role_name AS label FROM roles ORDER BY role_id")
    roles = [(key, label.capitalize()) for key, label in roles if label in ROLE_DESCRIPTIONS]
    garages = choice_list("SELECT garage_id AS id, name AS label FROM garages ORDER BY name, garage_id")
    state = page(
        ENDPOINT,
        """SELECT u.user_id, u.username, u.name, u.email, r.role_name, u.role_id, u.is_active,
                  CASE WHEN u.is_active = 1 THEN 'active' ELSE 'inactive' END AS status,
                  (SELECT COUNT(*) FROM vehicles v WHERE v.user_id = u.user_id) AS vehicle_count,
                  (SELECT COUNT(*) FROM sessions s WHERE s.user_id = u.user_id) AS session_count
           FROM users u JOIN roles r ON r.role_id = u.role_id""",
        searchable=("username", "name", "email"),
        filters=(("role_id", "Role", roles), ("status", "Status", options(("active", "inactive")))),
        sort={"name": ("Name", "name, user_id"), "new": ("Newest", "user_id DESC"),
              "role": ("Role", "role_name, name, user_id")},
    )
    for row in state["rows"]:
        key = dict(user_id=row["user_id"])
        row["_actions"] = [action(url_for("users.edit_user", **key), "Edit")]
        if row["user_id"] != g.user["user_id"] and not row["vehicle_count"] and not row["session_count"]:
            row["_actions"].append(action(url_for("users.delete_user", **key), "Delete", "post",
                                          confirm="Permanently delete this account?"))
    fields = user_fields(roles, garages, bool(edit))
    return records(
        **state, title="Users", description="Manage account details, roles and access.",
        columns=[("name", "Name"), ("username", "Username"), ("email", "Email"), ("role_name", "Role"), ("status", "Status")],
        fields=edit_fields(fields, edit) if edit else fields,
        form_action=url_for("users.update_user", user_id=edit["user_id"]) if edit else url_for("users.add_user"),
        form_title="Edit user" if edit else "Create user",
        submit_label="Save changes" if edit else "Create user", cancel_url=url_for(ENDPOINT) if edit else None,
    )


@users_bp.get("/users")
@require_roles("admin")
def list_users():
    return load_page()


@users_bp.get("/roles")
@require_roles("admin")
def list_roles():
    state = page(
        "users.list_roles",
        """SELECT r.role_id, r.role_name, COUNT(u.user_id) AS users,
                  COUNT(CASE WHEN u.is_active = 1 THEN 1 END) AS active_users
           FROM roles r LEFT JOIN users u ON u.role_id = r.role_id
           GROUP BY r.role_id, r.role_name""",
        sort={"role": ("Role", "role_id")},
    )
    for row in state["rows"]:
        row["permissions"] = ROLE_DESCRIPTIONS.get(row["role_name"], "No application permissions")
        row["_actions"] = [action(url_for(ENDPOINT, role_id=row["role_id"]), "View users")]
    return records(
        **state, title="Roles", description="Review permissions and assigned accounts.",
        columns=[("role_name", "Role"), ("permissions", "Permissions"), ("users", "Accounts"), ("active_users", "Active")],
    )


@users_bp.post("/users/add")
@require_roles("admin")
def add_user():
    def apply(cursor):
        username, name, email, role_id, active, user_type, garage_id, password = user_values(False)
        guard_admin(cursor)
        allowed_role(cursor, role_id, user_type, garage_id)
        cursor.execute(
            """INSERT INTO users (username, name, email, role_id, is_active, user_type, garage_id, password_hash)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (username, name, email, role_id, active, user_type, garage_id, password),
        )

    return mutate(ENDPOINT, apply, "User created.")


@users_bp.get("/users/<int:user_id>/edit")
@require_roles("admin")
def edit_user(user_id):
    return load_page(require_row(one(
        """SELECT user_id, username, name, email, role_id, is_active, user_type, garage_id
           FROM users WHERE user_id = %s""", (user_id,),
    )))


def user_has_history(cursor, user_id):
    return (matched(cursor, "SELECT vehicle_id FROM vehicles WHERE user_id = %s LIMIT 1 FOR UPDATE", (user_id,))
            or matched(cursor, "SELECT session_id FROM sessions WHERE user_id = %s LIMIT 1 FOR UPDATE", (user_id,)))


@users_bp.post("/users/<int:user_id>/update")
@require_roles("admin")
def update_user(user_id):
    def apply(cursor):
        username, name, email, role_id, active, user_type, garage_id, password = user_values(True)
        guard_admin(cursor)
        cursor.execute("SELECT role_id FROM users WHERE user_id = %s FOR UPDATE", (user_id,))
        existing = require_row(cursor.fetchone())
        role = allowed_role(cursor, role_id, user_type, garage_id)
        if user_id == g.user["user_id"] and (role != "admin" or not active):
            raise Rejected("You must keep your own administrator account active.")
        if existing["role_id"] != role_id and user_has_history(cursor, user_id):
            raise Rejected("This account has vehicle or charging records. Deactivate it to preserve the history.")
        cursor.execute(
            """UPDATE users SET username = %s, name = %s, email = %s, role_id = %s, is_active = %s,
                                user_type = %s, garage_id = %s, password_hash = COALESCE(%s, password_hash)
               WHERE user_id = %s""",
            (username, name, email, role_id, active, user_type, garage_id, password, user_id),
        )

    return mutate(ENDPOINT, apply, "User updated.")


@users_bp.post("/users/<int:user_id>/delete")
@require_roles("admin")
def delete_user(user_id):
    def apply(cursor):
        guard_admin(cursor)
        if user_id == g.user["user_id"]:
            raise Rejected("You cannot delete the account you are using.")
        cursor.execute("SELECT user_id FROM users WHERE user_id = %s FOR UPDATE", (user_id,))
        require_row(cursor.fetchone())
        if user_has_history(cursor, user_id):
            raise Rejected("This account has vehicle or charging records. Deactivate it to preserve the history.")
        cursor.execute("DELETE FROM users WHERE user_id = %s", (user_id,))

    return mutate(ENDPOINT, apply, "User deleted.")
