from datetime import timedelta
from decimal import Decimal

import pytest

from conftest import csrf, fetch, record, sign_in, submit, write


pytestmark = pytest.mark.mysql


def signed_in(client, demo_users, role):
    response = sign_in(client, demo_users[role])
    assert response.status_code in {302, 303}
    assert response.headers["Location"].endswith("/dashboard")


def test_login_logout_csrf_and_error_pages(client, demo_users):
    assert client.get("/health").status_code == 200
    assert client.get("/").status_code in {200, 302, 303}
    assert client.get("/dashboard").headers["Location"].startswith("/login")
    assert client.get("/not-a-route").status_code == 404
    assert client.post("/login", data=demo_users["admin"]).status_code == 400
    signed_in(client, demo_users, "admin")
    assert client.get("/dashboard").status_code == 200
    assert client.get("/logout").status_code == 405
    assert client.post("/logout").status_code == 400
    logout = client.post("/logout", data={"csrf_token": csrf(client.get("/dashboard"))})
    assert logout.status_code in {302, 303}
    assert client.get("/dashboard").headers["Location"].startswith("/login")


def test_bad_password_and_unknown_user_are_rejected(client, demo_users):
    incorrect = {**demo_users["admin"], "password": "intentionally incorrect"}
    for account in (incorrect, {"username": "no-such-local-account", "password": "incorrect"}):
        response = sign_in(client, account)
        assert response.status_code in {200, 400, 401}
        assert client.get("/dashboard").headers["Location"].startswith("/login")


@pytest.mark.parametrize(
    ("role", "allowed", "denied"),
    [
        ("admin", "/garages /chargers /users /roles /vehicles /tariffs /sessions /payments /maintenance /reports", ""),
        ("employee", "/garages /chargers /vehicles /tariffs /sessions /payments /maintenance", "/roles"),
        ("technician", "/chargers /maintenance", "/users /roles /vehicles /tariffs /sessions /payments"),
        ("customer", "/vehicles /sessions /payments", "/users /roles /maintenance /reports"),
    ],
)
def test_role_screen_permissions(client, demo_users, role, allowed, denied):
    signed_in(client, demo_users, role)
    for url in ("/dashboard", "/profile", *allowed.split()):
        assert client.get(url).status_code == 200, url
    for url in denied.split():
        assert client.get(url).status_code == 403, url


def test_customer_direct_write_permission(client, demo_users, sql):
    signed_in(client, demo_users, "customer")
    role_count = len(fetch(sql, "SELECT role_id FROM roles"))
    assert submit(client, "/users/add", {"role_id": 1}).status_code == 403
    assert submit(client, "/maintenance/add", {}).status_code == 403
    assert len(fetch(sql, "SELECT role_id FROM roles")) == role_count


def test_garage_create_search_edit_delete_and_guard(client, demo_users, sql, qa_data):
    signed_in(client, demo_users, "admin")
    name = f"QA annex {qa_data['token']}"
    form = {"name": name, "city": "Nicosia", "address": "Driver's Lane"}
    assert submit(client, "/garages/add", form).status_code == 200
    garage = record(sql, "SELECT * FROM garages WHERE name=%s", (name,))
    assert garage["address"] == "Driver's Lane"
    garage_id = garage["garage_id"]
    assert name in client.get("/garages", query_string={"q": name}).get_data(as_text=True)
    assert client.get(f"/garages/{garage_id}").status_code == 200
    assert client.get(f"/garages/{garage_id}/edit").status_code == 200
    assert submit(client, f"/garages/{garage_id}/update", {**form, "city": "Kyrenia"}).status_code == 200
    assert record(sql, "SELECT city FROM garages WHERE garage_id=%s", (garage_id,))["city"] == "Kyrenia"
    assert submit(client, f"/garages/{garage_id}/delete", {}).status_code == 200
    assert record(sql, "SELECT * FROM garages WHERE garage_id=%s", (garage_id,)) is None
    assert submit(client, f"/garages/{qa_data['garage']}/delete", {}).status_code in {200, 409}
    assert record(sql, "SELECT * FROM garages WHERE garage_id=%s", (qa_data["garage"],))


def test_charger_add_status_filter_update_and_delete(client, demo_users, sql, qa_data):
    signed_in(client, demo_users, "admin")
    form = {"garage_id": qa_data["garage"], "charger_type": "Type2", "power_kw": "22.0", "status": "available"}
    assert submit(client, "/chargers/add", form).status_code == 200
    row = record(sql, "SELECT * FROM chargers WHERE garage_id=%s AND charger_type='Type2'", (qa_data["garage"],))
    charger = row["charger_id"]
    assert row["power_kw"] == Decimal("22.0")
    assert client.get(f"/chargers/{charger}/edit").status_code == 200
    assert submit(client, f"/chargers/{charger}/update", {**form, "status": "offline"}).status_code == 200
    assert record(sql, "SELECT status FROM chargers WHERE charger_id=%s", (charger,))["status"] == "offline"
    filtered = client.get("/chargers", query_string={"garage_id": qa_data["garage"], "status": "offline"})
    assert filtered.status_code == 200
    assert b"Offline" in filtered.data or b"offline" in filtered.data
    assert submit(client, f"/chargers/{charger}/delete", {}).status_code == 200
    assert record(sql, "SELECT * FROM chargers WHERE charger_id=%s", (charger,)) is None


def test_admin_account_management_and_inactive_login(client, app, demo_users, sql, qa_data):
    signed_in(client, demo_users, "admin")
    role = record(sql, "SELECT role_id FROM roles WHERE role_name='customer'")["role_id"]
    credentials = {"username": f"qa-{qa_data['token']}", "password": "Synthetic-test-password-90!"}
    form = {
        **credentials,
        "name": "Temporary QA account",
        "role_id": role,
        "is_active": "1",
        "email": f"{qa_data['token']}@example.test",
        "user_type": "Private",
    }
    assert submit(client, "/users/add", form).status_code == 200
    row = record(sql, "SELECT * FROM users WHERE username=%s", (credentials["username"],))
    user_id = row["user_id"]
    assert row["password_hash"] != credentials["password"]
    current_session = app.test_client()
    signed_in(current_session, {"new": credentials}, "new")
    assert client.get(f"/users/{user_id}/edit").status_code == 200
    updated = {**form, "password": "", "is_active": "0", "name": "Deactivated QA account"}
    assert submit(client, f"/users/{user_id}/update", updated).status_code == 200
    row = record(sql, "SELECT is_active, name FROM users WHERE user_id=%s", (user_id,))
    assert row == {"is_active": 0, "name": "Deactivated QA account"}
    assert current_session.get("/dashboard").headers["Location"].startswith("/login")
    inactive_client = app.test_client()
    sign_in(inactive_client, credentials)
    assert inactive_client.get("/dashboard").headers["Location"].startswith("/login")
    assert submit(client, f"/users/{user_id}/delete", {}).status_code == 200


def test_customer_vehicle_crud_and_ownership(client, demo_users, sql, qa_data):
    signed_in(client, demo_users, "customer")
    form = {"model": "QA electric car", "battery_kwh": "56.0", "plate_number": qa_data["plate"]}
    assert submit(client, "/vehicles/add", form).status_code == 200
    vehicle = record(sql, "SELECT * FROM vehicles WHERE plate_number=%s", (qa_data["plate"],))
    vehicle_id = vehicle["vehicle_id"]
    assert vehicle["user_id"] == qa_data["owner"]
    assert client.get(f"/vehicles/{vehicle_id}").status_code == 200
    assert client.get(f"/vehicles/{vehicle_id}/edit").status_code == 200
    assert client.get(f"/vehicles/{qa_data['other_vehicle']}").status_code == 404
    assert client.get(f"/vehicles/{qa_data['other_vehicle']}/edit").status_code == 404
    assert qa_data["other_plate"].encode() not in client.get("/vehicles").data
    assert submit(client, f"/vehicles/{qa_data['other_vehicle']}/update", form).status_code == 404
    assert submit(client, f"/vehicles/{qa_data['other_vehicle']}/delete", {}).status_code == 404
    assert submit(client, f"/vehicles/{vehicle_id}/update", {**form, "battery_kwh": "60.0"}).status_code == 200
    assert record(sql, "SELECT battery_kwh FROM vehicles WHERE vehicle_id=%s", (vehicle_id,))["battery_kwh"] == Decimal("60.0")
    assert submit(client, f"/vehicles/{vehicle_id}/delete", {}).status_code == 200
    assert record(sql, "SELECT * FROM vehicles WHERE vehicle_id=%s", (vehicle_id,)) is None


def test_tariff_admin_controls_and_values(client, app, demo_users, sql, qa_data):
    signed_in(client, demo_users, "admin")
    name = f"QA tariff {qa_data['token']}"
    valid_from = qa_data["today"] + timedelta(days=95)
    form = {"name": name, "price_per_kwh": "0.850", "valid_from": valid_from.isoformat()}
    assert submit(client, "/tariffs/add", {**form, "price_per_kwh": "-1"}).status_code in {200, 400, 422}
    assert record(sql, "SELECT * FROM tariffs WHERE name=%s", (name,)) is None
    assert submit(client, "/tariffs/add", form).status_code == 200
    tariff = record(sql, "SELECT * FROM tariffs WHERE name=%s", (name,))
    tariff_id = tariff["tariff_id"]
    assert tariff["price_per_kwh"] == Decimal("0.850")
    assert client.get(f"/tariffs/{tariff_id}/edit").status_code == 200
    assert submit(client, f"/tariffs/{tariff_id}/update", {**form, "price_per_kwh": ".900"}).status_code == 200
    assert record(sql, "SELECT price_per_kwh FROM tariffs WHERE tariff_id=%s", (tariff_id,))["price_per_kwh"] == Decimal(".900")
    employee = app.test_client()
    signed_in(employee, demo_users, "employee")
    assert submit(employee, "/tariffs/add", form).status_code == 403
    assert submit(client, f"/tariffs/{tariff_id}/delete", {}).status_code == 200
    assert record(sql, "SELECT * FROM tariffs WHERE tariff_id=%s", (tariff_id,)) is None


def test_session_ownership_overlap_energy_payment_and_paid_history(client, app, demo_users, sql, qa_data):
    signed_in(client, demo_users, "employee")
    vehicle = write(
        sql,
        "INSERT INTO vehicles (user_id, model, battery_kwh, plate_number) VALUES (%s, 'QA EV', 50, %s)",
        (qa_data["owner"], qa_data["plate"]),
    )
    day = (qa_data["today"] - timedelta(days=2)).isoformat()
    form = {
        "user_id": qa_data["owner"],
        "vehicle_id": vehicle,
        "charger_id": qa_data["charger"],
        "start_time": f"{day}T08:00",
        "end_time": f"{day}T09:30",
        "energy_kwh": "10",
    }
    for invalid in (
        {**form, "vehicle_id": qa_data["other_vehicle"]},
        {**form, "end_time": f"{day}T07:00"},
        {**form, "energy_kwh": "-3"},
    ):
        assert submit(client, "/sessions/add", invalid).status_code in {200, 400, 422}
        assert record(sql, "SELECT * FROM sessions WHERE charger_id=%s", (qa_data["charger"],)) is None
    assert submit(client, "/sessions/add", form).status_code == 200
    row = record(sql, "SELECT * FROM sessions WHERE charger_id=%s", (qa_data["charger"],))
    sid = row["session_id"]
    assert row["duration_hours"] == Decimal("1.50")
    assert row["energy_kwh"] == Decimal("10")
    assert row["tariff_id"] is not None
    assert row["cost"] > 0
    assert client.get(f"/sessions/{sid}").status_code == 200
    overlap = {**form, "start_time": f"{day}T09:00", "end_time": f"{day}T10:00"}
    assert submit(client, "/sessions/add", overlap).status_code in {200, 400, 409, 422}
    assert len(fetch(sql, "SELECT session_id FROM sessions WHERE charger_id=%s", (qa_data["charger"],))) == 1
    assert submit(client, f"/sessions/{sid}/energy", {"energy_kwh": "12.5"}).status_code == 200
    revised = record(sql, "SELECT energy_kwh, cost FROM sessions WHERE session_id=%s", (sid,))
    payment = record(sql, "SELECT amount, status FROM payments WHERE session_id=%s", (sid,))
    assert revised["energy_kwh"] == Decimal("12.5")
    assert payment == {"amount": revised["cost"], "status": "pending"}
    other_client = app.test_client()
    signed_in(other_client, demo_users, "customer2")
    assert other_client.get(f"/sessions/{sid}").status_code == 404
    assert submit(other_client, f"/payments/{sid}/record", {"method": "card"}).status_code == 404
    assert submit(client, f"/payments/{sid}/record", {"method": "card"}).status_code == 200
    paid = record(sql, "SELECT method, status, paid_at FROM payments WHERE session_id=%s", (sid,))
    assert paid["method"] == "card" and paid["status"] == "paid" and paid["paid_at"] is not None
    assert submit(client, f"/payments/{sid}/record", {"method": "invoice"}).status_code in {200, 409, 422}
    assert submit(client, f"/sessions/{sid}/energy", {"energy_kwh": "99"}).status_code in {200, 409, 422}
    assert record(sql, "SELECT method, status, paid_at FROM payments WHERE session_id=%s", (sid,)) == paid
    assert record(sql, "SELECT energy_kwh, cost FROM sessions WHERE session_id=%s", (sid,)) == revised


def test_maintenance_updates_and_last_issue_closes_charger(client, demo_users, sql, qa_data):
    signed_in(client, demo_users, "technician")
    form = {"charger_id": qa_data["charger"], "reported_on": qa_data["today"].isoformat()}
    ids = []
    for issue in ("QA cooling inspection", "QA cable inspection"):
        assert submit(client, "/maintenance/add", {**form, "issue": issue}).status_code == 200
        ids.append(record(sql, "SELECT maintenance_id FROM maintenance WHERE charger_id=%s AND issue=%s",
                          (qa_data["charger"], issue))["maintenance_id"])
    assert record(sql, "SELECT status FROM chargers WHERE charger_id=%s", (qa_data["charger"],))["status"] == "maintenance"
    assert client.get(f"/maintenance/{ids[0]}/edit").status_code == 200
    edited = {**form, "issue": "QA cooling inspection revised"}
    assert submit(client, f"/maintenance/{ids[0]}/update", edited).status_code == 200
    assert record(sql, "SELECT issue FROM maintenance WHERE maintenance_id=%s", (ids[0],))["issue"] == edited["issue"]
    assert submit(client, f"/maintenance/{ids[0]}/close", {"cost": "-1"}).status_code == 200
    assert record(sql, "SELECT resolved_on FROM maintenance WHERE maintenance_id=%s", (ids[0],))["resolved_on"] is None
    for maintenance_id, charger_status, cost in zip(ids, ("maintenance", "available"), (Decimal("12.75"), None)):
        form_cost = str(cost) if cost is not None else ""
        assert submit(client, f"/maintenance/{maintenance_id}/close", {"cost": form_cost}).status_code == 200
        row = record(sql, "SELECT resolved_on, cost FROM maintenance WHERE maintenance_id=%s", (maintenance_id,))
        assert row == {"resolved_on": qa_data["today"], "cost": cost}
        assert record(sql, "SELECT status FROM chargers WHERE charger_id=%s", (qa_data["charger"],))["status"] == charger_status


def test_customer_registers_and_records_own_payment(client, demo_users, sql, qa_data):
    signed_in(client, demo_users, "customer")
    day = (qa_data["today"] - timedelta(days=3)).isoformat()
    session = {
        "charger_id": qa_data["charger"],
        "start_time": f"{day}T08:00",
        "end_time": f"{day}T09:00",
        "energy_kwh": "8",
    }
    assert submit(client, "/sessions/add", session).status_code == 200
    row = record(sql, "SELECT user_id, session_id FROM sessions WHERE charger_id=%s", (qa_data["charger"],))
    assert row["user_id"] == qa_data["owner"]
    sid = row["session_id"]
    assert client.get(f"/sessions/{sid}").status_code == 200
    assert submit(client, f"/payments/{sid}/record", {"method": "app"}).status_code == 200
    assert record(sql, "SELECT status, method FROM payments WHERE session_id=%s", (sid,)) == {
        "status": "paid",
        "method": "app",
    }


def test_dashboard_and_report_render_data(client, demo_users, qa_data):
    from analytics import REPORTS

    signed_in(client, demo_users, "admin")
    dashboard = client.get("/dashboard")
    assert dashboard.status_code == 200
    assert b"kWh" in dashboard.data
    for key, (title, _, _) in REPORTS.items():
        report = client.get("/reports", query_string={"report": key})
        assert report.status_code == 200, key
        assert title.encode() in report.data
        if key == "garage-energy":
            assert f"QA {qa_data['token']}".encode() in report.data
    result = client.get("/reports", query_string={"report": "monthly-procedure"})
    assert result.status_code == 200
    assert b"sp_monthly_revenue" in result.data
    invalid = client.get("/reports", query_string={"report": "monthly-procedure", "month": "13"})
    assert invalid.status_code == 400
    assert client.get("/reports", query_string={"report": "unknown"}).status_code == 404


def test_internal_and_database_error_pages(client, demo_users, monkeypatch):
    import main
    from pymysql import OperationalError

    signed_in(client, demo_users, "admin")
    render_template = main.render_template

    def broken_profile(template, **context):
        if template == "profile.html":
            raise RuntimeError("controlled QA application exception")
        return render_template(template, **context)

    monkeypatch.setattr(main, "render_template", broken_profile)
    failure = client.get("/profile")
    assert failure.status_code == 500
    assert b"controlled QA application exception" not in failure.data

    def unavailable(*_args):
        raise OperationalError(2003, "controlled QA database exception")

    monkeypatch.setattr(main, "one", unavailable)
    health = client.get("/health")
    assert health.status_code == 503
    assert b"controlled QA database exception" not in health.data
