from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta
from threading import Barrier

import pymysql
import pytest

from conftest import fetch, record, write


pytestmark = pytest.mark.mysql


def test_mysql_version_tables_roles_and_primary_keys(sql):
    assert record(sql, "SELECT VERSION() AS version")["version"].startswith("8.4.")
    tables = set(
        row["TABLE_NAME"]
        for row in fetch(
            sql,
            """SELECT TABLE_NAME FROM information_schema.TABLES
               WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE'""",
        )
    )
    assert tables == {"roles", "garages", "tariffs", "users", "chargers", "vehicles", "sessions", "payments", "maintenance"}
    keys = fetch(
        sql,
        """SELECT TABLE_NAME, COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE
           WHERE TABLE_SCHEMA = DATABASE() AND CONSTRAINT_NAME = 'PRIMARY'""",
    )
    assert len(keys) == 9
    assert {row["TABLE_NAME"] for row in keys} == tables
    assert {row["role_name"] for row in fetch(sql, "SELECT role_name FROM roles")} == {
        "admin", "employee", "technician", "customer"
    }


def test_views_and_stored_program_inventory(sql):
    for view in ("v_session_details", "v_charger_status", "v_monthly_revenue"):
        row = record(sql, f"SELECT COUNT(*) AS n FROM {view}")
        assert row["n"] > 0
    routines = {
        (row["ROUTINE_TYPE"], row["ROUTINE_NAME"])
        for row in fetch(
            sql, "SELECT ROUTINE_TYPE, ROUTINE_NAME FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA=DATABASE()"
        )
    }
    for routine in ("sp_register_session", "sp_pay_session", "sp_monthly_revenue", "sp_close_maintenance"):
        assert ("PROCEDURE", routine) in routines
    for routine in ("fn_user_total_kwh", "fn_garage_revenue"):
        assert ("FUNCTION", routine) in routines


def test_constraints_defaults_and_rollback(sql, qa_data):
    assert record(sql, "SELECT status FROM chargers WHERE charger_id=%s", (qa_data["charger"],))["status"] == "available"
    with pytest.raises(pymysql.MySQLError) as exc:
        write(
            sql,
            "INSERT INTO chargers (garage_id, charger_type, power_kw) VALUES (-1, 'CCS', 50)",
        )
    assert exc.value.args[0] == 1452
    with pytest.raises(pymysql.MySQLError) as exc:
        write(
            sql, "INSERT INTO vehicles (user_id, model, battery_kwh) VALUES (%s, 'QA invalid', -1)",
            (qa_data["owner"],),
        )
    assert exc.value.args[0] == 3819
    sql.begin()
    garage = write(sql, "INSERT INTO garages (name) VALUES (%s)", (f"Rollback QA {qa_data['token']}",))
    assert record(sql, "SELECT city FROM garages WHERE garage_id=%s", (garage,))["city"] == "Trondheim"
    sql.rollback()
    assert record(sql, "SELECT city FROM garages WHERE garage_id=%s", (garage,)) is None


def test_two_writers_cannot_register_overlapping_sessions(local_database, sql, qa_data):
    start = datetime.combine(qa_data["today"] - timedelta(days=2), time(14))
    stop = start + timedelta(hours=1)
    ready = Barrier(2, timeout=10)

    def register(owner, offset):
        connection = pymysql.connect(
            host=local_database["DB_HOST"], port=int(local_database["DB_PORT"]),
            user=local_database["DB_USER"], password=local_database["DB_PASSWORD"],
            database=local_database["DB_NAME"], autocommit=False, read_timeout=20,
        )
        with connection:
            with connection.cursor() as cursor:
                ready.wait()
                try:
                    cursor.execute(
                        "CALL sp_register_session(%s, %s, NULL, %s, %s, 8, @sid)",
                        (owner, qa_data["charger"], start + offset, stop + offset),
                    )
                    while cursor.nextset():
                        pass
                    connection.commit()
                    return "registered"
                except pymysql.MySQLError as err:
                    connection.rollback()
                    return err.args[0]

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(register, qa_data["owner"], timedelta())
        b = pool.submit(register, qa_data["other_owner"], timedelta(minutes=15))
        assert {a.result(timeout=30), b.result(timeout=30)} == {"registered", 1644}
    row = record(sql, "SELECT COUNT(*) AS n FROM sessions WHERE charger_id=%s", (qa_data["charger"],))
    assert row["n"] == 1
