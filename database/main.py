from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import check_password_hash

from db import get_db, login_required
from chargers import chargers_bp
from vehicles import vehicles_bp
from tariffs import tariffs_bp
from maintenance import maintenance_bp
from users import users_bp
from garages import garages_bp
from sessions import sessions_bp

app = Flask(__name__)
app.secret_key = "ev-charging-secret-key-2026"
app.register_blueprint(chargers_bp)
app.register_blueprint(vehicles_bp)
app.register_blueprint(tariffs_bp)
app.register_blueprint(maintenance_bp)
app.register_blueprint(users_bp)
app.register_blueprint(garages_bp)
app.register_blueprint(sessions_bp)

# Which roles may open which screens
ACCESS = {
    "/garages": ["admin", "employee"],
    "/chargers": ["admin", "employee", "technician"],
    "/vehicles": ["admin", "employee", "customer"],
    "/tariffs": ["admin", "employee"],
    "/sessions": ["admin", "employee", "customer"],
    "/maintenance": ["admin", "employee", "technician"],
    "/users": ["admin"],
}


@app.before_request
def check_access():
    if "user_id" not in session:
        return None
    for prefix, roles in ACCESS.items():
        if request.path.startswith(prefix):
            if session.get("role") not in roles:
                flash("You do not have access to that page")
                return redirect(url_for("dashboard"))
    return None


@app.route("/")
def home():
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            """SELECT u.user_id, u.password_hash, u.name, r.role_name, u.is_active
               FROM users u
               JOIN roles r ON r.role_id = u.role_id
               WHERE u.username = :u""",
            {"u": username},
        )
        row = cur.fetchone()
        conn.close()

        if row and row[4] == 1 and check_password_hash(row[1], password):
            session["user_id"] = row[0]
            session["name"] = row[2]
            session["role"] = row[3]
            return redirect(url_for("dashboard"))

        flash("Wrong username or password")

    return render_template("login.html")


@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", name=session["name"], role=session["role"])


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


if __name__ == "__main__":
    import getpass, os
    os.environ["DB_PASSWORD"] = getpass.getpass("Enter ev_app database password: ")
    app.run(debug=True, use_reloader=False)