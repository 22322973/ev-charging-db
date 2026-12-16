import json
import os
import threading
from html.parser import HTMLParser
from pathlib import Path
from uuid import uuid4

import pymysql
import pytest
from dotenv import dotenv_values
from werkzeug.serving import make_server


ROOT = Path(__file__).resolve().parents[1]
DEMO_DIR = ROOT / ".local-mysql"


class PrivateSettings(dict):
    def __repr__(self):
        return "<private local test settings>"


def pytest_addoption(parser):
    parser.addoption(
        "--browser", action="store_true", help="Run desktop and mobile Edge tests."
    )
    parser.addoption(
        "--screenshots",
        action="store_true",
        help="Capture application evidence in screenshots/ during the browser tests.",
    )


def pytest_configure(config):
    config.addinivalue_line("markers", "browser: real HTTP tests in a web browser")
    config.addinivalue_line("markers", "mysql: requires the isolated local MySQL database")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--browser") or config.getoption("--screenshots"):
        return
    skipped = pytest.mark.skip(reason="enable real browser tests with --browser")
    for item in items:
        if "browser" in item.keywords:
            item.add_marker(skipped)


@pytest.fixture(scope="session")
def local_database():
    env_file = DEMO_DIR / "app.env"
    if not env_file.is_file():
        pytest.skip("local MySQL credentials missing, see the README's local setup")
    config = PrivateSettings(dotenv_values(env_file))
    if (
        config.get("DB_HOST") != "127.0.0.1"
        or config.get("DB_PORT") != "43306"
        or config.get("DB_NAME") != "ev_charging_local"
        or config.get("APP_ENV") not in {"development", "testing", "local"}
        or config.get("DB_USER") in {None, "", "root"}
    ):
        pytest.fail("the test harness requires the isolated local MySQL 8.4 configuration")
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setenv("APP_ENV_FILE", str(env_file))
        for key in ("APP_ENV", "SECRET_KEY", "DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD"):
            if config.get(key) is None:
                pytest.fail(f"the ignored local app.env is missing {key}")
            monkeypatch.setenv(key, config[key])
        required = ("DB_SSL_CA", "DB_SSL_MODE", "DB_SSL_VERIFY_IDENTITY")
        for key in required:
            monkeypatch.delenv(key, raising=False)
        yield config


@pytest.fixture
def sql(local_database):
    connection = pymysql.connect(
        host=local_database["DB_HOST"],
        port=int(local_database["DB_PORT"]),
        user=local_database["DB_USER"],
        password=local_database["DB_PASSWORD"],
        database=local_database["DB_NAME"],
        charset="utf8mb4",
        autocommit=True,
        cursorclass=pymysql.cursors.DictCursor,
    )
    with connection:
        yield connection


@pytest.fixture(scope="session")
def demo_users(local_database):
    path = DEMO_DIR / "demo-users.json"
    if not path.is_file():
        pytest.fail("the ignored demo-users.json is missing from the local setup")
    accounts = json.loads(path.read_text(encoding="utf-8-sig"))
    return PrivateSettings({role: PrivateSettings(account) for role, account in accounts.items()})


@pytest.fixture(scope="session")
def app(local_database):
    from main import create_app

    return create_app()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture(scope="session")
def live_url(app):
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join(timeout=5)


class CSRFInput(HTMLParser):
    def __init__(self):
        super().__init__()
        self.value = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "input" and attributes.get("name") == "csrf_token":
            self.value = attributes.get("value")


def csrf(response):
    parser = CSRFInput()
    parser.feed(response.get_data(as_text=True))
    assert parser.value, "the rendered page did not contain a CSRF field"
    return parser.value


def sign_in(client, account):
    token = csrf(client.get("/login"))
    return client.post("/login", data={**account, "csrf_token": token})


def submit(client, path, data, page="/dashboard"):
    token = csrf(client.get(page))
    return client.post(path, data={**data, "csrf_token": token}, follow_redirects=True)


def fetch(connection, statement, params=()):
    with connection.cursor() as cursor:
        cursor.execute(statement, params)
        return cursor.fetchall()


def record(connection, statement, params=()):
    rows = fetch(connection, statement, params)
    return rows[0] if rows else None


def write(connection, statement, params=()):
    with connection.cursor() as cursor:
        cursor.execute(statement, params)
        return cursor.lastrowid


@pytest.fixture
def qa_data(sql, demo_users):
    token = uuid4().hex[:12]
    owner = record(
        sql, "SELECT user_id FROM users WHERE username = %s", (demo_users["customer"]["username"],)
    )["user_id"]
    other_owner = record(
        sql, "SELECT user_id FROM users WHERE username = %s", (demo_users["customer2"]["username"],)
    )["user_id"]
    garage = write(sql, "INSERT INTO garages (name, city) VALUES (%s, %s)", (f"QA {token}", "Nicosia"))
    try:
        charger = write(
            sql,
            "INSERT INTO chargers (garage_id, charger_type, power_kw) VALUES (%s, 'CCS', 50)",
            (garage,),
        )
        other_plate = f"{token}X"
        other_vehicle = write(
            sql,
            """INSERT INTO vehicles (user_id, model, battery_kwh, plate_number)
               VALUES (%s, 'QA other vehicle', 70, %s)""",
            (other_owner, other_plate),
        )
        yield dict(
            token=token,
            garage=garage,
            charger=charger,
            owner=owner,
            other_owner=other_owner,
            other_vehicle=other_vehicle,
            other_plate=other_plate,
            plate=f"{token}A",
            today=record(sql, "SELECT CURDATE() AS today")["today"],
        )
    finally:
        fetch(
            sql,
            "DELETE s FROM sessions s JOIN chargers c ON s.charger_id=c.charger_id WHERE c.garage_id=%s",
            (garage,),
        )
        fetch(sql, "DELETE FROM vehicles WHERE plate_number IN (%s, %s)", (f"{token}A", f"{token}X"))
        fetch(sql, "DELETE FROM users WHERE username = %s", (f"qa-{token}",))
        fetch(sql, "DELETE FROM tariffs WHERE name = %s", (f"QA tariff {token}",))
        fetch(sql, "DELETE FROM garages WHERE garage_id = %s OR name = %s", (garage, f"QA annex {token}"))
