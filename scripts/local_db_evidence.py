"""Verify database objects and write evidence using only the isolated MySQL instance."""

import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from threading import Event
from unittest.mock import patch

import pymysql
from dotenv import dotenv_values

from local_db import (APP_USER, DEFAULT_MYSQL, HOST, PORT, PROJECT, RUNTIME, SCHEMA,
                      initialization_sources, root_sql, server_identity)


def connect():
    settings = dotenv_values(RUNTIME / "app.env")
    if (settings.get("DB_HOST"), settings.get("DB_PORT"), settings.get("DB_NAME"), settings.get("DB_USER")) != (
            HOST, str(PORT), SCHEMA, APP_USER):
        raise RuntimeError("Refusing database evidence outside the isolated project schema")
    metadata = json.loads((RUNTIME / "instance.json").read_text(encoding="utf-8"))
    connection = pymysql.connect(
        host=HOST, port=PORT, database=SCHEMA, user=APP_USER, password=settings["DB_PASSWORD"],
        charset="utf8mb4", connect_timeout=3, read_timeout=8, write_timeout=8,
    )
    with connection.cursor() as cur:
        cur.execute("SELECT @@server_uuid, DATABASE(), VERSION()")
        server_uuid, schema, version = cur.fetchone()
    if server_uuid != metadata["server_uuid"] or schema != SCHEMA or not version.startswith("8.4."):
        connection.close()
        raise RuntimeError("Refusing database evidence on an unrecognized MySQL instance")
    connection.rollback()
    return connection


def rows(cur, sql, args=None):
    cur.execute(sql, args)
    return cur.fetchall()


def call(cur, sql, args):
    cur.execute(sql, args)
    result = cur.fetchall()
    while cur.nextset():
        pass
    return result


def register(cur, user, charger, vehicle, start, end, kwh):
    call(cur, "CALL sp_register_session(%s,%s,%s,%s,%s,%s,@evidence_sid)",
         (user, charger, vehicle, start, end, kwh))
    return rows(cur, "SELECT @evidence_sid")[0][0]


def rejected(action, code, message=""):
    try:
        action()
    except pymysql.MySQLError as error:
        assert error.args[0] == code and message in error.args[1], error
        return f"MySQL {error.args[0]} · {error.args[1]}"
    raise AssertionError(f"Expected a MySQL {code} error")


def render_table(headers, records):
    def line(record):
        return "| " + " | ".join(str(value).replace("|", "\\|") if value is not None else "NULL"
                                 for value in record) + " |"
    if not records:
        return "That statement returned zero rows."
    return "\n".join([line(headers), line(["---"] * len(headers)), *(line(record) for record in records)])


def object_evidence(cur, distribution):
    statements = {
        "Table types": "SELECT TABLE_TYPE, COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() GROUP BY TABLE_TYPE",
        "Constraints": "SELECT CONSTRAINT_TYPE, COUNT(*) FROM information_schema.TABLE_CONSTRAINTS WHERE TABLE_SCHEMA=DATABASE() GROUP BY CONSTRAINT_TYPE",
        "Routines": "SELECT ROUTINE_TYPE, COUNT(*) FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA=DATABASE() GROUP BY ROUTINE_TYPE",
    }
    output = []
    observed = {}
    for label, script in statements.items():
        results = rows(cur, script)
        observed[label] = results
        output.append(f"### {label}\n\n" + render_table([column[0] for column in cur.description], results))
    assert dict(observed["Table types"]) == {"BASE TABLE": 9, "VIEW": 3}
    assert dict(observed["Constraints"])["PRIMARY KEY"] == 9
    assert dict(observed["Constraints"])["FOREIGN KEY"] == 10
    assert dict(observed["Routines"]) == {"FUNCTION": 2, "PROCEDURE": 4}

    # Trigger metadata is visible to the isolated local schema owner. The
    # application account keeps its narrower runtime grant.
    config = json.loads((RUNTIME / "instance.json").read_text(encoding="utf-8"))
    if server_identity(distribution, config) != config["server_uuid"]:
        raise RuntimeError("Refusing to read trigger definitions from an unrecognized local instance")
    listing = root_sql(distribution, config, "SELECT TRIGGER_NAME, EVENT_OBJECT_TABLE, ACTION_TIMING, "
                       "EVENT_MANIPULATION, ACTION_ORDER FROM information_schema.TRIGGERS "
                       "WHERE TRIGGER_SCHEMA=DATABASE() ORDER BY TRIGGER_NAME;", schema=SCHEMA)
    triggers = [line.split("\t") for line in listing.splitlines()]
    assert {item[0] for item in triggers} == {
        "trg_sessions_bi", "trg_sessions_bi_check_charger", "trg_sessions_bu", "trg_sessions_ai_payment",
        "trg_sessions_au_payment", "trg_maintenance_ai", "trg_maintenance_au", "trg_maintenance_bu_guard",
        "trg_tariffs_bu_guard",
    }
    output.append(
        f"### Triggers\n\nThe local schema owner observed {len(triggers)} triggers.\n\n" +
        render_table(("Trigger", "Table", "Timing", "Event", "Action order"), triggers)
    )

    counts = []
    for table in ("roles", "garages", "tariffs", "users", "chargers", "vehicles", "sessions", "payments", "maintenance"):
        counts.append((table, rows(cur, f"SELECT COUNT(*) FROM {table}")[0][0]))
    output.append("### Synthetic fixture counts\n\n" + render_table(("Table", "Rows"), counts))
    return "\n\n".join(output)


def stored_evidence(cur):
    uid, vehicle = rows(cur, "SELECT u.user_id, MIN(v.vehicle_id) FROM users u JOIN vehicles v ON v.user_id=u.user_id "
                              "WHERE u.username='demo_customer' GROUP BY u.user_id")[0]
    other_vehicle = rows(cur, "SELECT MIN(v.vehicle_id) FROM users u JOIN vehicles v ON v.user_id=u.user_id "
                              "WHERE u.username='demo_customer2'")[0][0]
    cur.execute("INSERT INTO garages (name) VALUES ('Evidence garage')")
    garage = cur.lastrowid
    defaults = rows(cur, "SELECT city FROM garages WHERE garage_id=%s", (garage,))[0][0]
    assert defaults == "Trondheim"
    cur.execute("INSERT INTO chargers (garage_id, charger_type, power_kw) VALUES (%s, 'Type2', 22)", (garage,))
    charger = cur.lastrowid
    start, end = "2025-03-10 18:00:00", "2025-03-10 21:00:00"
    sid = register(cur, uid, charger, vehicle, start, end, "12.50")
    session = rows(cur, "SELECT duration_hours, tariff_id, cost FROM sessions WHERE session_id=%s", (sid,))[0]
    assert session[0] == Decimal("3.00") and session[2] == Decimal("3.50")
    payment = rows(cur, "SELECT amount, status FROM payments WHERE session_id=%s", (sid,))[0]
    assert payment == (Decimal("3.50"), "pending")

    cur.execute("UPDATE sessions SET energy_kwh=20 WHERE session_id=%s", (sid,))
    correction = rows(cur, "SELECT s.energy_kwh,s.cost,p.amount,p.status FROM sessions s "
                           "JOIN payments p USING (session_id) WHERE s.session_id=%s", (sid,))[0]
    assert correction == (Decimal("20.00"), Decimal("5.60"), Decimal("5.60"), "pending")

    cur.execute("UPDATE payments SET amount=5.59 WHERE session_id=%s", (sid,))
    wrong_amount = rejected(lambda: call(cur, "CALL sp_pay_session(%s,'card')", (sid,)), 1644, "does not match")
    cur.execute("UPDATE payments SET amount=5.60 WHERE session_id=%s", (sid,))
    method = rejected(lambda: call(cur, "CALL sp_pay_session(%s,'cash')", (sid,)), 1644, "valid payment method")
    call(cur, "CALL sp_pay_session(%s,'card')", (sid,))
    paid = rows(cur, "SELECT status,method,paid_at IS NOT NULL FROM payments WHERE session_id=%s", (sid,))[0]
    assert paid == ("paid", "card", 1)
    duplicate = rejected(lambda: call(cur, "CALL sp_pay_session(%s,'app')", (sid,)), 1644, "already recorded")
    historical = rejected(lambda: cur.execute("UPDATE sessions SET energy_kwh=99 WHERE session_id=%s", (sid,)), 1644,
                          "unpaid payment")
    tariff = rejected(lambda: cur.execute("UPDATE tariffs SET price_per_kwh=10 WHERE tariff_id=%s", (session[1],)),
                      1644, "historical terms")

    energy, revenue = rows(cur, "SELECT fn_user_total_kwh(%s),fn_garage_revenue(%s,2025)", (uid, garage))[0]
    assert energy == rows(cur, "SELECT SUM(energy_kwh) FROM sessions WHERE user_id=%s", (uid,))[0][0]
    assert revenue == Decimal("5.60")
    monthly = call(cur, "CALL sp_monthly_revenue(%s,%s)", (2025, 3))
    assert ("Evidence garage", 1, Decimal("20.00"), Decimal("5.60")) in monthly

    overlapping = rejected(lambda: register(cur, uid, charger, vehicle, start, end, 2), 1644, "overlaps")
    ownership = rejected(lambda: register(cur, uid, charger, other_vehicle, start, end, 2), 1644, "does not belong")
    invalid_time = rejected(lambda: register(cur, uid, charger, vehicle, end, start, 2), 1644, "End time")
    invalid_energy = rejected(lambda: register(cur, uid, charger, vehicle, end, "2025-03-10 22:00:00", -2), 1644,
                              "nonnegative energy")
    no_tariff = rejected(lambda: register(cur, uid, charger, vehicle, "2010-03-10 09:00:00", "2010-03-10 10:00:00", 2),
                         1644, "No tariff")
    invalid_fk = rejected(lambda: cur.execute("INSERT INTO chargers (garage_id,charger_type,power_kw) VALUES (999999,'CCS',50)"),
                          1452, "foreign key constraint fails")
    invalid_price = rejected(lambda: cur.execute("INSERT INTO tariffs (name,price_per_kwh,valid_from) VALUES ('Evidence',-1,CURDATE())"),
                             3819, "chk_tariff_price")

    for issue in ("Evidence fault A", "Evidence fault B"):
        cur.execute("INSERT INTO maintenance (charger_id,issue,reported_on) VALUES (%s,%s,CURDATE())", (charger, issue))
    mids = [record[0] for record in rows(cur, "SELECT maintenance_id FROM maintenance WHERE charger_id=%s ORDER BY maintenance_id", (charger,))]
    status_query = "SELECT status FROM chargers WHERE charger_id=%s"
    opened = rows(cur, status_query, (charger,))[0][0]
    assert opened == "maintenance"
    unavailable = rejected(lambda: register(cur, uid, charger, vehicle, end, "2025-03-10 22:00:00", 2), 1644, "not available")
    negative_cost = rejected(lambda: call(cur, "CALL sp_close_maintenance(%s,-1)", (mids[0],)), 1644, "nonnegative")
    call(cur, "CALL sp_close_maintenance(%s,75.00)", (mids[0],))
    first_closed = rows(cur, status_query, (charger,))[0][0]
    assert first_closed == "maintenance"
    call(cur, "CALL sp_close_maintenance(%s,NULL)", (mids[1],))
    assert rows(cur, "SELECT cost, resolved_on IS NOT NULL FROM maintenance WHERE maintenance_id=%s", (mids[1],)) == ((None, 1),)
    last_closed = rows(cur, status_query, (charger,))[0][0]
    assert last_closed == "available"
    reopen = rejected(lambda: cur.execute("UPDATE maintenance SET resolved_on=NULL WHERE maintenance_id=%s", (mids[1],)),
                      1644, "historical")

    view_session = rows(cur, "SELECT garage,duration_hours,energy_kwh,cost,payment_status FROM v_session_details WHERE session_id=%s", (sid,))[0]
    view_charger = rows(cur, "SELECT status,total_sessions,open_issues FROM v_charger_status WHERE charger_id=%s", (charger,))[0]
    view_month = rows(cur, "SELECT month,sessions,kwh,revenue FROM v_monthly_revenue WHERE month='2025-03'")[0]
    assert view_session == ("Evidence garage", Decimal("3.00"), Decimal("20.00"), Decimal("5.60"), "paid")
    assert view_charger == ("available", 1, 0)
    assert view_month[1] >= 1

    programs = [
        ("sp_register_session", "`CALL sp_register_session(uid,cid,vid,start,end,12.5,@evidence_sid)`", "`sessions` · OUT session ID", f"Session {sid}"),
        ("sp_pay_session", "`CALL sp_pay_session(sid,'card')`", "`sessions`, `payments` · no return value", f"{paid[0]}, {paid[1]}, timestamp set"),
        ("sp_monthly_revenue", "`CALL sp_monthly_revenue(2025,3)`", "`sessions`, `chargers`, `garages` · result set", "Evidence garage, 1 session, 20.00 kWh, 5.60 billed"),
        ("sp_close_maintenance", "`CALL sp_close_maintenance(mid1,75.00)` and `CALL sp_close_maintenance(mid2,NULL)`", "`maintenance`, `chargers` · no return value", f"After one closure {first_closed}, after last closure {last_closed}, unknown cost remains NULL"),
        ("fn_user_total_kwh", "`SELECT fn_user_total_kwh(uid)`", "`sessions` · DECIMAL(10,2)", f"{energy} kWh"),
        ("fn_garage_revenue", "`SELECT fn_garage_revenue(gid,2025)`", "`sessions`, `chargers` · DECIMAL(12,2)", f"{revenue} billed"),
        ("trg_sessions_bi", "Insert or register a session", "`tariffs`, `sessions` · calculated fields", f"{session[0]} hours, tariff {session[1]}, cost {session[2]}"),
        ("trg_sessions_bi_check_charger", "Register while charger has an open issue", "`chargers`, `sessions`, `users`, `vehicles` · rejects invalid booking", unavailable),
        ("trg_sessions_bu", "`UPDATE sessions SET energy_kwh=20 WHERE session_id=sid`", "`sessions`, `payments`, `tariffs` · historical rate", f"{correction[0]} kWh, cost {correction[1]}"),
        ("trg_sessions_ai_payment", "Register a session", "`sessions`, `payments` · pending row", f"{payment[0]}, {payment[1]}"),
        ("trg_sessions_au_payment", "Correct unpaid session energy", "`sessions`, `payments` · amount", f"{correction[2]}, {correction[3]}"),
        ("trg_maintenance_ai", "Insert an open maintenance row", "`maintenance`, `chargers` · status", opened),
        ("trg_maintenance_au", "Resolve the last open issue", "`maintenance`, `chargers` · status", last_closed),
        ("trg_maintenance_bu_guard", "Try to reopen a resolved issue", "`maintenance` · protects history", reopen),
        ("trg_tariffs_bu_guard", "Try to change a linked tariff price", "`tariffs`, `sessions` · protects terms", tariff),
    ]
    invalid = (("Duplicate payment", duplicate), ("Stale amount", wrong_amount), ("Unrecognized payment method", method),
               ("Edit paid session", historical), ("Overlapping session", overlapping), ("Mismatched vehicle", ownership),
               ("Reversed timestamps", invalid_time), ("Negative energy", invalid_energy), ("Missing tariff", no_tariff),
               ("Missing garage foreign key", invalid_fk), ("Negative tariff", invalid_price), ("Negative maintenance cost", negative_cost))
    views = (("v_session_details", view_session), ("v_charger_status", view_charger), ("v_monthly_revenue", view_month))

    cur.execute("INSERT INTO garages (name) VALUES ('Evidence DML')")
    dml_id = cur.lastrowid
    cur.execute("UPDATE garages SET city='Nicosia' WHERE garage_id=%s", (dml_id,))
    updated = rows(cur, "SELECT city FROM garages WHERE garage_id=%s", (dml_id,))[0][0]
    cur.execute("DELETE FROM garages WHERE garage_id=%s", (dml_id,))
    deleted = cur.rowcount
    assert updated == "Nicosia" and deleted == 1
    return garage, "\n\n".join([
        "## Stored programs\n\n" + render_table(("Object", "Execution", "Tables and result contract", "Observed result"), programs),
        "## Rejected mutations\n\n" + render_table(("Case", "Observed result"), invalid),
        "## View execution\n\n" + render_table(("View", "Row"), views),
        f"## DML\n\n`INSERT INTO garages (name) VALUES ('Evidence DML')` created row {dml_id}. "
        f"`UPDATE garages SET city='Nicosia' WHERE garage_id={dml_id}` set city to {updated}. "
        f"`DELETE FROM garages WHERE garage_id={dml_id}` affected {deleted} row. "
        f"A separate insert omitting `city` returned the schema default `{defaults}`.",
    ])


def concurrent_overlap(connection):
    with connection.cursor() as cur:
        user_ids = rows(cur, "SELECT user_id FROM users WHERE username IN ('demo_customer','demo_customer2') ORDER BY username")
        cur.execute("INSERT INTO chargers (garage_id,charger_type,power_kw) "
                    "SELECT MIN(garage_id),'CCS',100 FROM garages")
        charger = cur.lastrowid
    connection.commit()
    start, end = "2025-03-12 10:00:00", "2025-03-12 11:00:00"
    ready = Event()

    def competing_registration():
        contender = connect()
        try:
            with contender.cursor() as cur:
                # Create a repeatable-read snapshot before the first registration commits.
                assert rows(cur, "SELECT COUNT(*) FROM sessions WHERE charger_id=%s", (charger,)) == ((0,),)
                ready.set()
                return rejected(lambda: register(cur, user_ids[1][0], charger, None, start, end, 10), 1644, "overlaps")
        finally:
            contender.rollback()
            contender.close()

    try:
        with connection.cursor() as cur:
            register(cur, user_ids[0][0], charger, None, start, end, 10)
        with ThreadPoolExecutor(max_workers=1) as pool:
            competing = pool.submit(competing_registration)
            assert ready.wait(5), "Competing database connection did not reach its snapshot"
            connection.commit()
            outcome = competing.result(timeout=10)
        with connection.cursor() as cur:
            count = rows(cur, "SELECT COUNT(*) FROM sessions WHERE charger_id=%s", (charger,))[0][0]
        assert count == 1
        return f"Two connections tried the same interval on one charger. MySQL stored {count} session. The contender received `{outcome}`."
    finally:
        connection.rollback()
        with connection.cursor() as cur:
            cur.execute("DELETE FROM sessions WHERE charger_id=%s", (charger,))
            cur.execute("DELETE FROM chargers WHERE charger_id=%s", (charger,))
        connection.commit()


def legacy_report_queries(cur):
    source = (PROJECT / "database" / "ev_charging_queries.sql").read_text(encoding="utf-8")
    parts = re.split(r"^-- (Q\d+\. .+)$", source, flags=re.MULTILINE)
    assert len(parts[1:]) == 30
    output = []
    for title, sql in zip(parts[1::2], parts[2::2], strict=True):
        result = rows(cur, sql)
        headers = [field[0] for field in cur.description]
        output.append(f"### {title}\n\n" + render_table(headers, result))
    return "\n\n".join(output)


def isolation_evidence(distribution):
    scripts = ", ".join(name for name, _ in initialization_sources())
    config = json.loads((RUNTIME / "instance.json").read_text(encoding="utf-8"))
    try:
        root_sql(distribution, config, "SELECT 1;", schema="railway")
    except RuntimeError as error:
        assert "non-disposable" in str(error)
    else:
        raise AssertionError("Expected isolation guard to reject a non-disposable schema")
    with patch(__name__ + ".dotenv_values", return_value={"DB_HOST": "production.example.invalid",
                                                        "DB_PORT": str(PORT), "DB_NAME": SCHEMA, "DB_USER": APP_USER}):
        try:
            connect()
        except RuntimeError as error:
            assert "isolated project schema" in str(error)
        else:
            raise AssertionError("Expected evidence guard to reject a remote hostname")
    return (f"The bootstrap screened `{scripts}` before SQL execution, with the legacy loader excluded. "
            "The owner SQL wrapper rejected a non-disposable schema name and the evidence runner rejected "
            "an injected remote hostname before either attempted a connection.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mysql-dir", type=Path, default=DEFAULT_MYSQL)
    distribution = parser.parse_args().mysql_dir.resolve()
    isolation = isolation_evidence(distribution)
    connection = connect()
    try:
        with connection.cursor() as cur:
            version, tested_at = rows(cur, "SELECT VERSION(),CURRENT_TIMESTAMP")[0]
            catalog = object_evidence(cur, distribution)
            garage, stored = stored_evidence(cur)
        connection.rollback()
        with connection.cursor() as cur:
            assert rows(cur, "SELECT COUNT(*) FROM garages WHERE garage_id=%s", (garage,)) == ((0,),)
        timing = concurrent_overlap(connection)
        with connection.cursor() as cur:
            queries = legacy_report_queries(cur)
        tested_at = tested_at.isoformat(sep=" ") if isinstance(tested_at, datetime) else str(tested_at)
        report = (
            "# Local MySQL execution evidence\n\n"
            f"Generated by `scripts/local_db_evidence.py` on MySQL {version} at {tested_at} server time. "
            "All rows are synthetic. Database writes were rolled back or cleaned up. MySQL auto-increment counters can advance.\n\n"
            "SQL definitions are in [the base schema](../database/ev_charging_final.sql) and "
            "[the integrity migration](../migrations/001_integrity.sql). "
            "The SQL for Q1–Q15 is in [the original report query file](../database/ev_charging_queries.sql).\n\n"
            f"## Isolation safeguards\n\n{isolation}\n\n## Catalog\n\n{catalog}\n\n{stored}\n\n"
            "## Rollback and concurrency\n\n"
            "After the transaction rollback, the temporary garage count was zero. "
            f"{timing}\n\n## Original management query results\n\n{queries}\n"
        )
        output = PROJECT / "docs" / "database-evidence.md"
        output.parent.mkdir(exist_ok=True)
        output.write_text(report, encoding="utf-8")
        print("Verified MySQL catalog, 15 stored programs, 3 views, DML, concurrent overlap and 15 report queries.")
        print("Evidence saved to docs/database-evidence.md.")
    finally:
        connection.rollback()
        connection.close()


if __name__ == "__main__":
    main()
