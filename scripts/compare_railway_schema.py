"""Compare only the project's MySQL metadata in read-only transactions."""

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from dotenv import dotenv_values
import pymysql
from pymysql.cursors import DictCursor

from scripts.local_db import APP_USER, DEFAULT_MYSQL, HOST, PORT, PROJECT, RUNTIME, SCHEMA, root_sql, server_identity


TABLES = ("roles", "garages", "tariffs", "users", "chargers", "vehicles", "sessions", "payments", "maintenance")
VIEWS = ("v_session_details", "v_charger_status", "v_monthly_revenue")
PROCEDURES = ("sp_register_session", "sp_pay_session", "sp_monthly_revenue", "sp_close_maintenance")
FUNCTIONS = ("fn_user_total_kwh", "fn_garage_revenue")
TRIGGERS = (
    "trg_sessions_bi", "trg_sessions_bi_check_charger", "trg_sessions_bu", "trg_sessions_ai_payment",
    "trg_sessions_au_payment", "trg_maintenance_ai", "trg_maintenance_au", "trg_tariffs_bu_guard",
    "trg_maintenance_bu_guard",
)
TRIGGER_REFERENCE = "database/ev_charging_final.sql and migrations/001_integrity.sql"
PRIVATE_REPORTS = PROJECT / ".local-railway"
VISIBILITY_ERRORS = {1044, 1142, 1143, 1146, 1227, 1356, 1370}


def catalog(table, fields, schema_field, name_field, names):
    # These identifiers and names are project constants, never profile inputs.
    objects = ", ".join(f"'{name}'" for name in names)
    return (f"SELECT {', '.join(fields)} FROM information_schema.{table} "
            f"WHERE {schema_field}=DATABASE() AND {name_field} IN ({objects})")


CATALOGS = {
    "tables": ("TABLES", ("TABLE_NAME", "TABLE_TYPE", "ENGINE", "TABLE_COLLATION"),
               "TABLE_SCHEMA", "TABLE_NAME", TABLES + VIEWS),
    "columns": ("COLUMNS", ("TABLE_NAME", "COLUMN_NAME", "ORDINAL_POSITION", "COLUMN_TYPE", "IS_NULLABLE",
                            "COLUMN_DEFAULT", "EXTRA", "CHARACTER_SET_NAME", "COLLATION_NAME", "GENERATION_EXPRESSION"),
                "TABLE_SCHEMA", "TABLE_NAME", TABLES + VIEWS),
    "views": ("VIEWS", ("TABLE_NAME", "VIEW_DEFINITION", "CHECK_OPTION", "IS_UPDATABLE", "SECURITY_TYPE"),
              "TABLE_SCHEMA", "TABLE_NAME", VIEWS),
    "routines": ("ROUTINES", ("ROUTINE_NAME", "ROUTINE_TYPE", "DTD_IDENTIFIER", "IS_DETERMINISTIC", "SQL_DATA_ACCESS",
                              "SECURITY_TYPE", "ROUTINE_DEFINITION"),
                 "ROUTINE_SCHEMA", "ROUTINE_NAME", PROCEDURES + FUNCTIONS),
    "parameters": ("PARAMETERS", ("SPECIFIC_NAME", "ROUTINE_TYPE", "ORDINAL_POSITION", "PARAMETER_MODE",
                                  "PARAMETER_NAME", "DTD_IDENTIFIER"),
                   "SPECIFIC_SCHEMA", "SPECIFIC_NAME", PROCEDURES + FUNCTIONS),
    "triggers": ("TRIGGERS", ("TRIGGER_NAME", "EVENT_OBJECT_TABLE", "ACTION_TIMING", "EVENT_MANIPULATION",
                              "ACTION_ORDER", "ACTION_STATEMENT"), "TRIGGER_SCHEMA", "TRIGGER_NAME", TRIGGERS),
}
SQL_LITERAL = re.compile(r"('(?:''|\\.|[^'\\])*'|\"(?:\"\"|\\.|[^\"\\])*\")", re.DOTALL)
DDL_NAME = r"(?:`(?P<quoted>(?:[^`]|``)+)`|(?P<plain>[A-Za-z0-9_$]+))"
DDL_COLUMN = re.compile(r"^\s+(?:`((?:[^`]|``)+)`|([A-Za-z0-9_$]+))\s+[a-z]", re.IGNORECASE | re.MULTILINE)
KEY_LINE = re.compile(rf"^(?:(?:UNIQUE|FULLTEXT|SPATIAL) )?KEY\s+{DDL_NAME}\s*\(", re.IGNORECASE)
CONSTRAINT_LINE = re.compile(rf"^CONSTRAINT\s+{DDL_NAME}\s+(?P<kind>CHECK|FOREIGN KEY)\b", re.IGNORECASE)
SAFE_LABEL = re.compile(r"^[A-Za-z0-9_]+$")


def normalized_sql(sql, schema):
    if sql is None:
        return None
    quoted_schema = "`" + schema.replace("`", "``") + "`."
    parts = SQL_LITERAL.split(sql)
    for index in range(0, len(parts), 2):
        parts[index] = re.sub(r"\s+", " ", parts[index].replace(quoted_schema, ""))
    return "".join(parts).strip()


def read_catalog(cursor, sql):
    try:
        cursor.execute(sql)
        return cursor.fetchall()
    except pymysql.MySQLError as error:
        if error.args and error.args[0] in VISIBILITY_ERRORS:
            return ()
        raise


def read_snapshot(connection, *, require_verified_tls=None):
    with connection.cursor() as cursor:
        if require_verified_tls:
            require_verified_tls(cursor)
        cursor.execute("START TRANSACTION READ ONLY")
        cursor.execute("SELECT VERSION() AS server_version, DATABASE() AS selected_schema")
        server = cursor.fetchone()
        match = re.match(r"^\d+\.\d+\.\d+", server["server_version"])
        snapshot = {key: read_catalog(cursor, catalog(*spec)) for key, spec in CATALOGS.items()}
        snapshot["version"] = match.group() if match else "unknown"
        snapshot["schema"] = server["selected_schema"]
        visible_tables = {row["TABLE_NAME"] for row in snapshot["tables"] if row["TABLE_TYPE"] == "BASE TABLE"}
        snapshot["ddl"] = {}
        for name in TABLES:
            if name in visible_tables:
                results = read_catalog(cursor, f"SHOW CREATE TABLE `{name}`")
                if results and results[0].get("Create Table"):
                    snapshot["ddl"][name] = results[0]["Create Table"]
    return snapshot


def local_snapshot(distribution):
    env = dotenv_values(RUNTIME / "app.env", interpolate=False)
    if (env.get("DB_HOST"), env.get("DB_PORT"), env.get("DB_NAME"), env.get("DB_USER")) != (
            HOST, str(PORT), SCHEMA, APP_USER):
        raise RuntimeError("The local comparison profile must target the isolated project schema.")
    config = json.loads((RUNTIME / "instance.json").read_text(encoding="utf-8"))
    with pymysql.connect(host=HOST, port=PORT, database=SCHEMA, user=APP_USER, password=env.get("DB_PASSWORD"),
                         charset="utf8mb4", cursorclass=DictCursor, connect_timeout=3, read_timeout=8) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT @@server_uuid AS server_uuid")
            if cursor.fetchone()["server_uuid"] != config["server_uuid"]:
                raise RuntimeError("The local comparison server identity did not match the project instance.")
        snapshot = read_snapshot(connection)
    snapshot["local_owner"] = False
    # Stored object bodies may be filtered for the app grant. Only the known
    # local owner channel can supplement them; the cloud never uses this path.
    if (distribution / "bin" / "mysql.exe").is_file():
        try:
            if server_identity(distribution, config) != config["server_uuid"]:
                raise RuntimeError("Local owner identity mismatch")
            for kind in ("views", "routines", "parameters", "triggers"):
                spec = CATALOGS[kind]
                props = ", ".join(f"'{name}', metadata.{name}" for name in spec[1])
                sql = f"START TRANSACTION READ ONLY; SELECT HEX(JSON_OBJECT({props})) FROM ({catalog(*spec)}) metadata;"
                output = root_sql(distribution, config, sql, schema=SCHEMA)
                snapshot[kind] = tuple(json.loads(bytes.fromhex(line)) for line in output.splitlines())
            snapshot["local_owner"] = True
        except (OSError, RuntimeError, ValueError):
            pass
    return snapshot


def table_requirements(ddl, schema):
    groups = {"indexes and keys": {}, "foreign keys": {}, "checks": {}}
    for line in ddl.splitlines():
        line = line.strip().rstrip(",")
        if line.startswith("PRIMARY KEY "):
            groups["indexes and keys"]["PRIMARY"] = normalized_sql(line, schema)
        elif match := KEY_LINE.match(line):
            name = match["quoted"] or match["plain"]
            groups["indexes and keys"][name] = normalized_sql(line, schema)
        elif match := CONSTRAINT_LINE.match(line):
            label = "checks" if match["kind"].upper() == "CHECK" else "foreign keys"
            name = match["quoted"] or match["plain"]
            groups[label][name] = normalized_sql(line, schema)
    return groups


def named(rows, *keys):
    return {tuple(row[key] for key in keys): row for row in rows}


def report_label(name):
    return f"`{name}`" if SAFE_LABEL.fullmatch(name) else "an unnamed identifier"


def named_differences(reference, candidate, label, *, describe_changes):
    notes = []
    for name in sorted(reference.keys() - candidate.keys()):
        notes.append(f"{label} {report_label(name)} is absent from the returned definition")
    for name in sorted(reference.keys() & candidate.keys()):
        if changes := describe_changes(reference[name], candidate[name]):
            notes.append(f"{label} {report_label(name)} differs{changes}")
    if additions := len(candidate.keys() - reference.keys()):
        notes.append(f"{additions} additional visible {label} item(s)")
    return notes


def property_difference(reference, candidate, fields):
    return [field.lower().replace("_", " ") for field in fields if reference[field] != candidate[field]]


def column_differences(local, railway, name):
    reference = {row["COLUMN_NAME"]: row for row in local["columns"] if row["TABLE_NAME"] == name}
    candidate = {row["COLUMN_NAME"]: row for row in railway["columns"] if row["TABLE_NAME"] == name}
    fields = CATALOGS["columns"][1][2:]

    def changes(base, target):
        changed = property_difference(base, target, fields)
        return " (" + ", ".join(changed) + ")" if changed else None

    declaration = railway["ddl"].get(name, "")
    declared = {quoted.replace("``", "`") or plain for quoted, plain in DDL_COLUMN.findall(declaration)}
    hidden = {column for column in reference.keys() - candidate.keys() if not declared or column in declared}
    notes = named_differences({key: value for key, value in reference.items() if key not in hidden}, candidate,
                              "column", describe_changes=changes)
    unknown = [f"Column {report_label(column)} is not visible in column metadata" for column in sorted(hidden)]
    return notes, unknown


def describe(notes, unknown):
    details = ". ".join(item.rstrip(".") for item in notes + unknown) + "."
    if notes and unknown:
        return "Difference observed, coverage incomplete", details
    if notes:
        return "Difference observed", details
    if unknown:
        return "Unknown", details
    return "Matches compared metadata", "Visible properties agree."


def compare_tables(local, railway):
    reference = named(local["tables"], "TABLE_NAME")
    candidate = named(railway["tables"], "TABLE_NAME")
    for name in TABLES:
        key = (name,)
        if key not in reference or key not in candidate:
            yield name, "Unknown", "The table was not visible in both catalogs."
            continue
        if candidate[key]["TABLE_TYPE"] != "BASE TABLE":
            yield name, "Difference observed", "Railway reports an object type other than a base table."
            continue
        notes = property_difference(reference[key], candidate[key], ("ENGINE", "TABLE_COLLATION"))
        notes = [f"{item} differs" for item in notes]
        ddl_visible = name in local["ddl"] and name in railway["ddl"]
        columns, unknown = column_differences(local, railway, name)
        notes.extend(columns)
        if ddl_visible:
            base = table_requirements(local["ddl"][name], local["schema"])
            target = table_requirements(railway["ddl"][name], railway["schema"])
            for group in base:
                notes.extend(named_differences(base[group], target[group], group,
                                               describe_changes=lambda before, after: " in its declaration" if before != after else None))
        else:
            unknown.append("Complete index and constraint declarations were not visible in both catalogs.")
        yield name, *describe(notes, unknown)


def compare_views(local, railway):
    local_objects = named(local["tables"], "TABLE_NAME")
    remote_objects = named(railway["tables"], "TABLE_NAME")
    reference = named(local["views"], "TABLE_NAME")
    candidate = named(railway["views"], "TABLE_NAME")
    for name in VIEWS:
        key = (name,)
        if key not in local_objects or key not in remote_objects:
            yield name, "Unknown", "The view was not visible in both catalogs."
            continue
        if remote_objects[key]["TABLE_TYPE"] != "VIEW":
            yield name, "Difference observed", "Railway reports an object type other than a view."
            continue
        notes, unknown = column_differences(local, railway, name)
        before, after = reference.get(key), candidate.get(key)
        if before and after:
            notes.extend(f"{item} differs" for item in property_difference(before, after, CATALOGS["views"][1][2:]))
        if not before or not after or not before["VIEW_DEFINITION"] or not after["VIEW_DEFINITION"]:
            unknown.append("View definition was not visible in both catalogs.")
        elif normalized_sql(before["VIEW_DEFINITION"], local["schema"]) != normalized_sql(after["VIEW_DEFINITION"], railway["schema"]):
            notes.append("View definition text differs.")
        yield name, *describe(notes, unknown)


def routine_parameters(snapshot):
    groups = defaultdict(list)
    for row in snapshot["parameters"]:
        key = (row["SPECIFIC_NAME"], row["ROUTINE_TYPE"])
        groups[key].append(tuple(row[field] for field in CATALOGS["parameters"][1][2:]))
    return {key: tuple(sorted(parameters)) for key, parameters in groups.items()}


def compare_programs(local, railway, kind):
    if kind == "routines":
        keys = ("ROUTINE_NAME", "ROUTINE_TYPE")
        names = [(name, "PROCEDURE") for name in PROCEDURES] + [(name, "FUNCTION") for name in FUNCTIONS]
        definition = "ROUTINE_DEFINITION"
        fields = CATALOGS[kind][1][2:-1]
        local_params, remote_params = routine_parameters(local), routine_parameters(railway)
    else:
        keys = ("TRIGGER_NAME",)
        names = [(name,) for name in TRIGGERS]
        definition = "ACTION_STATEMENT"
        fields = CATALOGS[kind][1][1:-1]
    reference, candidate = named(local[kind], *keys), named(railway[kind], *keys)
    for key in names:
        if key not in reference or key not in candidate:
            yield key[0], "Unknown", "The program was not visible in both catalogs."
            continue
        before, after = reference[key], candidate[key]
        notes = [f"{item} differs" for item in property_difference(before, after, fields)]
        unknown = []
        if kind == "routines":
            if key not in local_params or key not in remote_params:
                unknown.append("Routine parameter metadata was not visible in both catalogs.")
            elif local_params[key] != remote_params[key]:
                notes.append("Parameter or return signature differs.")
        if not before[definition] or not after[definition]:
            unknown.append("Program body was not visible in both catalogs.")
        elif normalized_sql(before[definition], local["schema"]) != normalized_sql(after[definition], railway["schema"]):
            notes.append("Program body text differs.")
        yield key[0], *describe(notes, unknown)


def comparison_report(local, railway):
    origin = ("The isolated local owner supplied stored-object metadata." if local["local_owner"] else
              f"Local stored-object metadata is privilege-filtered. The expected trigger names come from {TRIGGER_REFERENCE}.")
    status = (f"Metadata compared using local MySQL {local['version']} and Railway MySQL {railway['version']}."
              if railway else f"Local-only inventory on MySQL {local['version']}. Railway was not contacted.")
    lines = ["# EV Charging MySQL schema review", "", status, "", origin, "",
             "Structure and stored-object definitions only. Application workflows and existing data were not examined."]
    if not railway:
        lines.append("")
        for key in ("tables", "columns", "views", "routines", "parameters", "triggers"):
            lines.append(f"- {len(local[key])} {key} metadata rows visible in scope")
        lines.append(f"- {len(local['ddl'])} full table declarations visible in scope")
    else:
        sections = (("Base tables", compare_tables(local, railway)), ("Views", compare_views(local, railway)),
                    ("Procedures and functions", compare_programs(local, railway, "routines")),
                    ("Triggers", compare_programs(local, railway, "triggers")))
        for title, comparison in sections:
            lines.extend(["", f"## {title}", "", "| Object | Status | Detail |", "| --- | --- | --- |"])
            lines.extend(f"| `{name}` | {status} | {detail} |" for name, status, detail in comparison)
    return "\n".join(lines) + "\n"


def save_report(report, filename):
    if not re.fullmatch(r"[A-Za-z0-9_-]+\.md", filename):
        raise RuntimeError("Report output must be a plain Markdown filename.")
    if PRIVATE_REPORTS.resolve() != PRIVATE_REPORTS:
        raise RuntimeError("The private report folder must be in the project workspace.")
    PRIVATE_REPORTS.mkdir(exist_ok=True)
    target = PRIVATE_REPORTS / filename
    if target.resolve() != target:
        raise RuntimeError("The private report path must point to a project file.")
    with target.open("x", encoding="utf-8") as file:
        file.write(report)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--railway", action="store_true", help="Use the separately authorized Railway review profile.")
    parser.add_argument("--mysql-dir", type=Path, default=DEFAULT_MYSQL, help="Portable MySQL location for local owner metadata.")
    parser.add_argument("--output", metavar="REPORT.md", help="Save a new report inside ignored .local-railway/.")
    args = parser.parse_args(argv)
    stage = "local inventory"
    try:
        local = local_snapshot(args.mysql_dir.resolve())
        railway = None
        if args.railway:
            stage = "Railway metadata review"
            from scripts.railway_profile import connection_options, require_tls

            with pymysql.connect(**connection_options()) as connection:
                railway = read_snapshot(connection, require_verified_tls=require_tls)
        stage = "redacted report"
        report = comparison_report(local, railway)
        if args.output:
            save_report(report, args.output)
            print("Redacted report saved in .local-railway/.")
        else:
            print(report, end="")
    except (OSError, RuntimeError, ValueError, ImportError, KeyError, pymysql.MySQLError) as error:
        code = error.args[0] if isinstance(error, pymysql.MySQLError) and error.args and isinstance(error.args[0], int) else None
        suffix = f" (MySQL {code})" if code else ""
        print(f"Could not complete the {stage}{suffix}. See docs/RAILWAY_SCHEMA_REVIEW.md.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
