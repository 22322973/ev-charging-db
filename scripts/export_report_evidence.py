"""Capture the live application's report SQL and evidence from its local fixtures."""
from pathlib import Path
import json

from dotenv import dotenv_values
from pymysql import connect
from pymysql.cursors import DictCursor

from analytics import REPORTS
from db import call

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".local-mysql"


def cell(value):
    return "—" if value is None else str(value).replace("|", r"\|").replace("\n", " ")


def collect(title, description, sql, columns, rows, url):
    lines = [f"## {title}", "", description, "", f"Application screen `{url}`.", "",
             "```sql", sql, "```", ""]
    if not rows:
        return lines + ["MySQL returned no rows.", ""]
    lines += ["| " + " | ".join(columns) + " |", "| " + " | ".join("---" for _ in columns) + " |"]
    lines.extend("| " + " | ".join(cell(row[key]) for key in columns) + " |" for row in rows)
    return lines + [""]


def main():
    env = dotenv_values(LOCAL / "app.env")
    local = json.loads((LOCAL / "instance.json").read_text(encoding="utf-8"))
    if (env.get("DB_HOST"), env.get("DB_PORT"), env.get("DB_NAME")) != (
        "127.0.0.1", "43306", "ev_charging_local"
    ):
        raise SystemExit("Report evidence requires the separately initialized loopback instance.")
    with connect(
        host="127.0.0.1",
        port=43306,
        user=env["DB_USER"],
        password=env["DB_PASSWORD"],
        database="ev_charging_local",
        cursorclass=DictCursor,
    ) as connection, connection.cursor() as cursor:
        cursor.execute("SELECT @@server_uuid AS server_id, VERSION() AS version")
        server = cursor.fetchone()
        if server["server_id"] != local["server_uuid"] or not server["version"].startswith("8.4."):
            raise SystemExit("The database identity does not match the disposable MySQL 8.4 instance.")
        lines = [
            "# Live application report evidence",
            "",
            f"These rows were read from MySQL {server['version']} on the synthetic local dataset. "
            "The statements are the same ones executed by the Flask reports screen.",
            "",
        ]
        for slug, (title, description, sql) in REPORTS.items():
            cursor.execute(sql)
            columns = [field[0] for field in cursor.description]
            lines.extend(collect(title, description, sql, columns, cursor.fetchall(), f"/reports?report={slug}"))
        cursor.execute("SELECT YEAR(MIN(start_time)) AS year, MONTH(MIN(start_time)) AS month FROM sessions")
        first = cursor.fetchone()
        if first["year"] is not None:
            results, _ = call(cursor, "sp_monthly_revenue", (first["year"], first["month"]))
            year, month = first["year"], first["month"]
            lines.extend(collect(
                "Monthly revenue procedure", "Aggregate the selected charging month by garage.",
                f"CALL sp_monthly_revenue({year}, {month});", ["garage", "sessions", "kwh", "revenue"], results[0],
                f"/reports?report=monthly-procedure&year={year}&month={month}",
            ))
    (ROOT / "docs" / "report-evidence.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
