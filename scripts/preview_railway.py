"""Verify and serve the real application against the Railway review account."""
import argparse
from html.parser import HTMLParser
import re
import secrets

import pymysql
from waitress import serve

from analytics import REPORTS
from db import one
from main import create_app
from scripts.railway_profile import app_credentials, connection_options, require_tls

PREVIEW_PORT = 8051
LOGIN_CSRF = re.compile(r'name="csrf_token" value="([^"]+)"')


class TableRows(HTMLParser):
    """Count rendered results without retaining their text."""

    def __init__(self):
        super().__init__()
        self.in_body = False
        self.count = 0

    def handle_starttag(self, tag, _attrs):
        if tag == "tbody":
            self.in_body = True
        if tag == "tr" and self.in_body:
            self.count += 1

    def handle_endtag(self, tag):
        if tag == "tbody":
            self.in_body = False


def build_preview():
    options = connection_options()
    with pymysql.connect(**options) as connection, connection.cursor() as cursor:
        require_tls(cursor)
        cursor.execute("SET SESSION TRANSACTION READ ONLY")
        cursor.execute("SELECT VERSION() AS version")
        match = re.match(r"\d+\.\d+\.\d+", cursor.fetchone()["version"])
        print(f"Verified MySQL TLS and connectivity. Version {match[0] if match else 'not reported'}.")
    return create_app({
        "APP_ENV": "development",
        "APP_READ_ONLY": True,
        "MYSQL": options,
        "PORT": PREVIEW_PORT,
        "SECRET_KEY": secrets.token_urlsafe(48),
    })


def verify_ui(app):
    credentials = app_credentials()
    with app.test_client() as client:
        if client.get("/health").status_code != 200:
            raise RuntimeError("The application health endpoint failed.")
        page = client.get("/login")
        match = LOGIN_CSRF.search(page.get_data(as_text=True))
        if page.status_code != 200 or match is None:
            raise RuntimeError("The application sign-in screen failed.")
        print("GET /health and /login returned HTTP 200.")
        if credentials is None:
            raise RuntimeError("An approved app login is still required to verify the protected screens.")
        username, password = credentials
        signed_in = client.post("/login", data={"username": username, "password": password, "csrf_token": match[1]})
        if signed_in.status_code != 302 or signed_in.location != "/dashboard":
            raise RuntimeError("The approved app account could not sign in. Ask the owner to check its access and hash format.")

        with app.app_context():
            latest = one(
                """SELECT YEAR(MAX(start_time)) AS year, MONTH(MAX(start_time)) AS month
                   FROM sessions"""
            )
        reports = [f"/reports?report={key}" for key in REPORTS]
        report_month = f"&year={latest['year']}&month={latest['month']}" if latest and latest["year"] else ""
        reports.append(f"/reports?report=monthly-procedure{report_month}")
        for path in ("/dashboard", "/garages", "/chargers", "/sessions", "/payments", *reports):
            page = client.get(path)
            if page.status_code != 200:
                raise RuntimeError(f"{path.split('&', 1)[0]} failed with HTTP {page.status_code}. Check schema and role access.")
            content = page.get_data(as_text=True)
            if "Read-only review" not in content:
                raise RuntimeError("The page did not display the read-only review indicator.")
            rows = TableRows()
            rows.feed(content)
            print(f"{path.split('&', 1)[0]} · HTTP 200 · {rows.count} rendered table rows.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-ui", action="store_true", help="Verify pages using the saved approved app login.")
    args = parser.parse_args()
    try:
        app = build_preview()
        if args.verify_ui:
            verify_ui(app)
        else:
            print(f"Read-only Railway preview at http://127.0.0.1:{PREVIEW_PORT}/login")
            serve(app, host="127.0.0.1", port=PREVIEW_PORT)
    except RuntimeError as error:
        parser.exit(1, f"{error}\n")
    except pymysql.MySQLError as error:
        code = error.args[0] if error.args and isinstance(error.args[0], int) else "unknown"
        parser.exit(1, f"MySQL review connection or query failed (code {code}). Check the endpoint, account, and TLS trust.\n")


if __name__ == "__main__":
    main()
