from html import unescape
from html.parser import HTMLParser

from flask import url_for
import pymysql
import pytest

from conftest import csrf, record, sign_in


pytestmark = pytest.mark.mysql


@pytest.fixture
def preview_app(local_database, monkeypatch):
    from main import create_app

    monkeypatch.setenv("APP_READ_ONLY", "1")
    app = create_app()
    assert app.config["APP_READ_ONLY"] is True
    return app


@pytest.fixture
def preview_client(preview_app, demo_users):
    client = preview_app.test_client()
    response = sign_in(client, demo_users["admin"])
    assert response.status_code in {302, 303}
    assert response.headers["Location"].endswith("/dashboard")
    return client


class RecordControls(HTMLParser):
    def __init__(self):
        super().__init__()
        self.post_forms = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "form" and attributes.get("method", "get").lower() == "post":
            self.post_forms.append(attributes.get("action"))
        if tag == "a" and "href" in attributes:
            self.links.append(attributes["href"])


def test_preview_login_health_logout_and_cookie_isolation(preview_app, demo_users, monkeypatch):
    from main import create_app

    with monkeypatch.context() as settings:
        settings.setenv("APP_READ_ONLY", "0")
        normal_app = create_app()
        assert normal_app.config["APP_READ_ONLY"] is False
    normal = normal_app.test_client()
    assert sign_in(normal, demo_users["admin"]).status_code in {302, 303}
    assert normal.get("/dashboard").status_code == 200
    regular_cookie = normal_app.config["SESSION_COOKIE_NAME"]
    preview_cookie = preview_app.config["SESSION_COOKIE_NAME"]
    assert preview_cookie != regular_cookie

    preview = preview_app.test_client()
    preview.set_cookie(regular_cookie, normal.get_cookie(regular_cookie).value)
    assert preview.get("/dashboard").headers["Location"].startswith("/login")
    assert preview.get("/health").json == {"status": "ok"}
    assert preview.post("/login", data=demo_users["admin"]).status_code == 400
    assert sign_in(preview, demo_users["admin"]).status_code in {302, 303}
    assert preview.get_cookie(preview_cookie) is not None
    dashboard = preview.get("/dashboard")
    assert dashboard.status_code == 200
    assert b"kWh" in dashboard.data
    assert preview.post("/logout").status_code == 400
    response = preview.post("/logout", data={"csrf_token": csrf(dashboard)})
    assert response.status_code in {302, 303}
    assert preview.get("/dashboard").headers["Location"].startswith("/login")


def test_preview_displays_records_without_mutation_controls(preview_client, qa_data):
    paths = (
        "/garages", "/chargers", "/users", "/roles", "/vehicles", "/tariffs",
        "/sessions", "/payments", "/maintenance", "/reports", "/profile",
    )
    for path in paths:
        page = preview_client.get(path)
        assert page.status_code == 200, path
        controls = RecordControls()
        controls.feed(page.get_data(as_text=True))
        assert controls.post_forms == ["/logout"], path
        assert not any(
            link == "#record-form" or link.endswith("/edit") for link in controls.links
        ), path

    url = f"/garages/{qa_data['garage']}"
    garage = preview_client.get("/garages", query_string={"q": qa_data["token"]})
    assert url.encode() in garage.data
    assert preview_client.get(url).status_code == 200
    assert preview_client.get(f"{url}/edit").status_code == 403


def test_preview_blocks_authenticated_post_routes(preview_app, preview_client, sql, qa_data):
    token = csrf(preview_client.get("/dashboard"))
    with preview_app.test_request_context():
        mutation_urls = [
            url_for(rule.endpoint, **dict.fromkeys(rule.arguments, 2147483647))
            for rule in preview_app.url_map.iter_rules()
            if "POST" in rule.methods and rule.endpoint not in {"login", "logout"}
        ]
    assert "/garages/add" in mutation_urls
    assert "/payments/2147483647/record" in mutation_urls
    for path in mutation_urls:
        response = preview_client.post(path, data={"csrf_token": token})
        assert response.status_code == 403, path

    name = f"QA annex {qa_data['token']}"
    response = preview_client.post(
        "/garages/add", data={"csrf_token": token, "name": name, "city": "Nicosia"},
    )
    assert response.status_code == 403
    assert record(sql, "SELECT garage_id FROM garages WHERE name = %s", (name,)) is None


def test_preview_mysql_session_rejects_writes(preview_app, sql, qa_data):
    from db import get_db, one, transaction

    garage_id = qa_data["garage"]
    update = "UPDATE garages SET city = %s WHERE garage_id = %s"
    values = ("QA read-only write attempt", garage_id)
    with preview_app.app_context():
        assert one("SELECT @@session.transaction_read_only AS enabled")["enabled"] == 1
        with get_db().cursor() as cursor, pytest.raises(pymysql.MySQLError) as autocommit:
            cursor.execute(update, values)
        assert autocommit.value.args[0] == 1792
        with pytest.raises(pymysql.MySQLError) as explicit:
            with transaction() as cursor:
                cursor.execute(update, values)
        assert explicit.value.args[0] == 1792
        assert one("SELECT city FROM garages WHERE garage_id = %s", (garage_id,))["city"] == "Nicosia"
    assert record(sql, "SELECT city FROM garages WHERE garage_id = %s", (garage_id,))["city"] == "Nicosia"


def test_preview_monthly_report_uses_select(preview_client, sql, monkeypatch):
    month = record(sql, """SELECT YEAR(MAX(start_time)) AS year, MONTH(MAX(start_time)) AS month
                           FROM sessions""")
    garage = record(
        sql,
        """SELECT g.name FROM sessions s JOIN chargers c ON c.charger_id = s.charger_id
           JOIN garages g ON g.garage_id = c.garage_id
           WHERE YEAR(s.start_time) = %s AND MONTH(s.start_time) = %s LIMIT 1""",
        (month["year"], month["month"]),
    )
    execute = pymysql.cursors.DictCursor.execute

    def select_without_call(cursor, statement, params=None):
        assert not statement.lstrip().upper().startswith("CALL ")
        return execute(cursor, statement, params)

    def no_callproc(*_args, **_kwargs):
        pytest.fail("the read-only monthly report must avoid stored procedure execution")

    monkeypatch.setattr(pymysql.cursors.DictCursor, "execute", select_without_call)
    monkeypatch.setattr(pymysql.cursors.DictCursor, "callproc", no_callproc)
    response = preview_client.get("/reports", query_string={"report": "monthly-procedure", **month})
    assert response.status_code == 200
    assert garage["name"] in unescape(response.get_data(as_text=True))
    assert b"SELECT" in response.data
