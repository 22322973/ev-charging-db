"""Flask entry point for the EV Charging Management System."""
from datetime import timedelta
import os

from flask import Flask, abort, g, jsonify, redirect, render_template, request, url_for
from flask_wtf.csrf import CSRFError, CSRFProtect
from pymysql import MySQLError
from werkzeug.middleware.proxy_fix import ProxyFix

from analytics import dashboard, reports
from auth import load_user, login, login_required, logout
from config import settings
from db import close_db, one

csrf = CSRFProtect()
READ_ONLY_MESSAGE = "Editing is unavailable during the read-only review."


def create_app(configuration=None):
    app = Flask(__name__)
    app.config.from_mapping(settings() if configuration is None else configuration)
    production = app.config["APP_ENV"] == "production"
    read_only = app.config["APP_READ_ONLY"]
    app.config.update(
        SESSION_COOKIE_NAME="ev_charging_preview_session" if read_only else "ev_charging_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SECURE=production,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_REFRESH_EACH_REQUEST=False,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    if production:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1)
    csrf.init_app(app)
    app.teardown_appcontext(close_db)

    from chargers import chargers_bp
    from database.sessions import sessions_bp
    from garages import garages_bp
    from maintenance import maintenance_bp
    from payments import payments_bp
    from tariffs import tariffs_bp
    from users import users_bp
    from vehicles import vehicles_bp

    for blueprint in (chargers_bp, garages_bp, maintenance_bp, payments_bp, sessions_bp, tariffs_bp, users_bp, vehicles_bp):
        app.register_blueprint(blueprint)

    app.add_url_rule("/login", view_func=login, methods=["GET", "POST"])
    app.add_url_rule("/logout", view_func=logout, methods=["POST"])
    app.add_url_rule("/dashboard", view_func=dashboard)
    app.add_url_rule("/reports", view_func=reports)

    @app.before_request
    def load_authenticated_user():
        if read_only:
            endpoint_action = (request.endpoint or "").rpartition(".")[2]
            changes_data = (
                request.method not in {"GET", "HEAD", "OPTIONS"}
                and request.endpoint not in {"login", "logout"}
            )
            if changes_data or endpoint_action.startswith("edit_"):
                abort(403, description=READ_ONLY_MESSAGE)
        if request.endpoint not in {"health", "static"}:
            load_user()

    @app.after_request
    def secure_response(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self'; "
            "script-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        )
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        if production and request.is_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    @app.get("/")
    def home():
        return redirect(url_for("dashboard" if g.user else "login"))

    @app.get("/health")
    def health():
        try:
            one("SELECT 1 AS available")
        except MySQLError as err:
            app.logger.warning("MySQL health probe failed (%s).", type(err).__name__)
            return jsonify(status="unavailable"), 503
        return jsonify(status="ok")

    @app.get("/profile")
    @login_required
    def profile():
        return render_template("profile.html")

    @app.errorhandler(CSRFError)
    def csrf_error(_error):
        return render_template(
            "error.html", code=400, title="Form expired",
            message="Reload the page and submit the form again."
        ), 400

    @app.errorhandler(400)
    def bad_request(error):
        return render_template("error.html", code=400, title="Invalid request", message=error.description), 400

    @app.errorhandler(403)
    def forbidden(error):
        message = "Your account does not have permission to open this page."
        if error.description == READ_ONLY_MESSAGE:
            message = READ_ONLY_MESSAGE
        return render_template("error.html", code=403, title="Access restricted", message=message), 403

    @app.errorhandler(404)
    def missing(_error):
        return render_template("error.html", code=404, title="Page not found", message="The page or record may have moved or been removed."), 404

    @app.errorhandler(500)
    def unexpected(_error):
        return render_template("error.html", code=500, title="Something went wrong", message="Try again in a moment."), 500

    @app.errorhandler(MySQLError)
    def database_error(error):
        app.logger.error("Database request failed (%s, code %s).", type(error).__name__, error.args[0] if error.args else "unknown")
        return render_template("error.html", code=503, title="Database unavailable", message="Try again in a moment."), 503

    return app


if __name__ == "__main__":
    application = create_app()
    if os.name == "nt":
        from waitress import serve

        serve(application, host="127.0.0.1", port=application.config["PORT"])
    else:
        application.run(host="127.0.0.1", port=application.config["PORT"])
