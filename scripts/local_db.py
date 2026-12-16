"""Start/stop the project's isolated Windows MySQL 8.4 database."""

import argparse
import json
import os
import re
import secrets
import socket
import subprocess
import time
from pathlib import Path

from werkzeug.security import generate_password_hash


PROJECT = Path(__file__).resolve().parents[1]
RUNTIME = PROJECT / ".local-mysql"
SCHEMA = "ev_charging_local"
HOST = "127.0.0.1"
PORT = 43306
APP_USER = "ev_local_app"
DEFAULT_MYSQL = RUNTIME / "mysql-8.4.13.1-winx64"
SCHEMA_SWITCH = re.compile(r"^\s*(?:USE\b|(?:CREATE|DROP|ALTER)\s+(?:DATABASE|SCHEMA)\b)", re.IGNORECASE | re.MULTILINE)


def local_environment():
    # mysql.exe honors some connection settings outside option files.
    inherited = os.environ.copy()
    for setting in ("MYSQL_PWD", "MYSQL_HOST", "MYSQL_TCP_PORT", "MYSQL_UNIX_PORT", "MYSQL_TEST_LOGIN_FILE"):
        inherited.pop(setting, None)
    return inherited


def binary(distribution, name):
    return str(distribution / "bin" / f"{name}.exe")


def invoke(distribution, tool, args, stdin=None):
    result = subprocess.run(
        [binary(distribution, tool), *args], input=stdin, text=True, encoding="utf-8",
        capture_output=True, check=False, env=local_environment(),
    )
    if result.returncode:
        # A client error can include the rejected SQL line. Keep raw SQL and
        # generated credentials out of the terminal.
        error = result.stderr.splitlines()[-1].split(":", 1)[0] if result.stderr else ""
        raise RuntimeError(f"{tool} exited with code {result.returncode} ({error})")
    return result.stdout.strip()


def root_args(config, authenticated=True):
    defaults = [f"--defaults-file={RUNTIME / 'root.cnf'}"] if authenticated else ["--no-defaults"]
    return defaults + ["--no-login-paths", "--protocol=MEMORY", f"--shared-memory-base-name={config['channel']}", "--user=root"]


def root_sql(distribution, config, sql, *, schema=None, authenticated=True):
    args = root_args(config, authenticated) + ["--batch", "--skip-column-names", "--default-character-set=utf8mb4"]
    if schema:
        if schema != SCHEMA:
            raise RuntimeError("Refusing a non-disposable database name")
        args.append(f"--database={schema}")
    return invoke(distribution, "mysql", args, sql)


def server_reachable():
    try:
        with socket.create_connection((HOST, PORT), timeout=0.25):
            return True
    except OSError:
        return False


def server_identity(distribution, config, authenticated=True):
    output = root_sql(distribution, config, "SELECT @@server_uuid, @@datadir, VERSION();", authenticated=authenticated)
    server_uuid, data_dir, version = output.split("\t")
    # mysql --batch renders path separators as escaped backslashes.
    if Path(data_dir.replace("\\\\", "\\")).resolve() != RUNTIME / "data" or not version.startswith("8.4."):
        raise RuntimeError("MySQL server did not match the project's local 8.4 data directory")
    return server_uuid


def spawn_server(distribution, config, *, isolated):
    args = [
        "--no-defaults", f"--basedir={distribution}", f"--datadir={RUNTIME / 'data'}",
        f"--shared-memory-base-name={config['channel']}", "--shared-memory", "--mysqlx=OFF",
        "--local-infile=OFF", "--skip-name-resolve", "--skip-log-bin", "--innodb-buffer-pool-size=64M",
        f"--log-error={RUNTIME / 'server.log'}", f"--pid-file={RUNTIME / 'server.pid'}",
        f"--bind-address={HOST}", f"--port={PORT}",
    ]
    if isolated:
        args.append("--skip-networking")
    subprocess.Popen(
        [binary(distribution, "mysqld"), *args], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, cwd=RUNTIME, env=local_environment(),
        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW,
    )
    for _ in range(60):
        try:
            return server_identity(distribution, config, authenticated=not isolated)
        except RuntimeError as error:
            if "data directory" in str(error):
                raise
            time.sleep(0.5)
    raise RuntimeError("MySQL did not start. Inspect the project's .local-mysql/server.log")


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def seed_sql(credentials):
    accounts = []
    names = {"admin": "Demo Administrator", "employee": "Demo Employee", "technician": "Demo Technician",
             "customer": "Demo Customer One", "customer2": "Demo Customer Two"}
    for key, account in credentials.items():
        role = "customer" if key.startswith("customer") else key
        password_hash = generate_password_hash(account["password"])
        garage = "1" if key == "customer" else "2" if key == "customer2" else "NULL"
        user_type = "'Private'" if key == "customer" else "'Shared'" if key == "customer2" else "NULL"
        accounts.append(
            f"((SELECT role_id FROM roles WHERE role_name = '{role}'),{garage},"
            f"'{account['username']}','{password_hash}','{names[key]}',"
            f"'{account['username']}@example.invalid',{user_type})"
        )
    return (PROJECT / "database" / "local_demo.sql").read_text(encoding="utf-8").replace(
        "/* DEMO_USERS */", ",\n".join(accounts))


def initialization_sources():
    paths = [PROJECT / "database" / "ev_charging_final.sql",
             *sorted((PROJECT / "migrations").glob("[0-9][0-9][0-9]_*.sql"))]
    scripts = []
    for path in paths:
        sql = path.read_text(encoding="utf-8")
        if SCHEMA_SWITCH.search(sql):
            raise RuntimeError(f"Refusing a schema switch or database-wide DDL in {path.name}")
        scripts.append((path.name, sql))
    return scripts


def bootstrap(distribution):
    if (RUNTIME / "data").exists():
        raise RuntimeError("The local data directory already exists. Preserve it under a different name to initialize a fresh copy")
    sources = initialization_sources()
    config = {"channel": "EV_CHARGING_" + secrets.token_hex(12)}
    root_password = secrets.token_urlsafe(32)
    app_password = secrets.token_urlsafe(32)
    credentials = {role: {"username": "demo_" + role, "password": secrets.token_urlsafe(18)}
                   for role in ("admin", "employee", "technician", "customer", "customer2")}
    invoke(distribution, "mysqld", ["--no-defaults", "--initialize-insecure", f"--basedir={distribution}",
                                    f"--datadir={RUNTIME / 'data'}", f"--log-error={RUNTIME / 'initialize.log'}"])
    config["server_uuid"] = spawn_server(distribution, config, isolated=True)
    authenticated = False
    try:
        (RUNTIME / "root.cnf").write_text(f"[client]\npassword={root_password}\n", encoding="ascii")
        root_sql(distribution, config, f"ALTER USER 'root'@'localhost' IDENTIFIED BY '{root_password}';", authenticated=False)
        authenticated = True
        root_sql(distribution, config, f"CREATE DATABASE `{SCHEMA}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;\n"
                 f"CREATE USER '{APP_USER}'@'{HOST}' IDENTIFIED BY '{app_password}';\n"
                 f"GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE ON `{SCHEMA}`.* TO '{APP_USER}'@'{HOST}';")
        for name, sql in sources:
            try:
                root_sql(distribution, config, sql, schema=SCHEMA)
            except RuntimeError as error:
                raise RuntimeError(f"{name} failed: {error}") from error
        root_sql(distribution, config, seed_sql(credentials), schema=SCHEMA)
    finally:
        invoke(distribution, "mysqladmin", root_args(config, authenticated) + ["shutdown"])
    (RUNTIME / "app.env").write_text(
        f"APP_ENV=development\nDB_HOST={HOST}\nDB_PORT={PORT}\nDB_USER={APP_USER}\n"
        f"DB_PASSWORD={app_password}\nDB_NAME={SCHEMA}\nSECRET_KEY={secrets.token_urlsafe(48)}\nPORT=5000\n",
        encoding="ascii",
    )
    save_json(RUNTIME / "demo-users.json", credentials)
    save_json(RUNTIME / "instance.json", config)
    return config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("start", "stop", "status"))
    parser.add_argument("--mysql-dir", type=Path, default=DEFAULT_MYSQL)
    args = parser.parse_args()
    distribution = args.mysql_dir.resolve()
    if os.name != "nt" or not Path(binary(distribution, "mysqld")).is_file():
        parser.exit(1, "Provide a Windows MySQL 8.4 ZIP distribution via --mysql-dir.\n")
    try:
        if RUNTIME.resolve() != RUNTIME or (RUNTIME / "data").resolve() != RUNTIME / "data":
            raise RuntimeError("Refusing a redirected local MySQL data directory")
        if " Ver 8.4." not in invoke(distribution, "mysqld", ["--no-defaults", "--version"]):
            raise RuntimeError("The portable MySQL installation must be version 8.4")
        RUNTIME.mkdir(exist_ok=True)
        marker = RUNTIME / "instance.json"
        if not marker.exists() and args.action != "start":
            print("Local MySQL instance has not been initialized.")
            return
        if not marker.exists() and server_reachable():
            raise RuntimeError(f"Port {PORT} is occupied. No database was changed")
        config = json.loads(marker.read_text(encoding="utf-8")) if marker.exists() else bootstrap(distribution)
        running = server_reachable()
        if running and server_identity(distribution, config) != config["server_uuid"]:
            raise RuntimeError(f"Port {PORT} does not belong to the initialized database")
        if args.action == "start" and not running:
            if spawn_server(distribution, config, isolated=False) != config["server_uuid"]:
                raise RuntimeError("Local MySQL server identity mismatch")
            running = True
        elif args.action == "stop" and running:
            invoke(distribution, "mysqladmin", root_args(config) + ["shutdown"])
            running = False
        if running:
            print(f"Local MySQL is ready at {HOST}:{PORT}/{SCHEMA}.")
            print("App settings: .local-mysql/app.env. Demo accounts: .local-mysql/demo-users.json.")
        else:
            print("Local MySQL is stopped.")
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
