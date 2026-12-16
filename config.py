"""Read local or Railway settings, keeping credentials out of diagnostics."""
import os
from pathlib import Path
import ssl

from dotenv import dotenv_values
from pymysql.cursors import DictCursor

ROOT = Path(__file__).resolve().parent


def _port(env, name, default):
    try:
        port = int(env.get(name, str(default)))
        if 1 <= port <= 65535:
            return port
    except (TypeError, ValueError):
        pass
    raise RuntimeError(f"{name} must be a port number between 1 and 65535.")


def _mysql_tls_context(env):
    ca_file = env.get("DB_SSL_CA") or None
    identity = env.get("DB_SSL_SERVER_NAME")
    if identity and not ca_file:
        raise RuntimeError("An alternate TLS certificate name requires the database owner's CA bundle.")
    try:
        context = ssl.create_default_context(cafile=ca_file)
    except (OSError, ValueError):
        raise RuntimeError("The MySQL TLS CA bundle could not be loaded.") from None
    if identity:
        # A TCP proxy hostname can differ from the database certificate name.
        wrap_socket = context.wrap_socket

        def verify_database_name(sock, *, server_hostname):
            return wrap_socket(sock, server_hostname=identity)

        context.wrap_socket = verify_database_name
    return context


def mysql_options(env, *, require_verified_tls=False):
    required = ("DB_HOST", "DB_USER", "DB_PASSWORD", "DB_NAME")
    missing = [name for name in required if not env.get(name)]
    if missing:
        raise RuntimeError("Missing environment variables: " + ", ".join(missing))
    options = {
        "host": env["DB_HOST"],
        "port": _port(env, "DB_PORT", 3306),
        "user": env["DB_USER"],
        "password": env["DB_PASSWORD"],
        "database": env["DB_NAME"],
        "charset": "utf8mb4",
        "cursorclass": DictCursor,
        "connect_timeout": 5,
        "read_timeout": 15,
        "write_timeout": 15,
        "autocommit": True,
    }
    if require_verified_tls or env.get("DB_SSL_CA") or env.get("DB_SSL_SERVER_NAME"):
        options["ssl"] = _mysql_tls_context(env)
    return options


def settings():
    env = {**dotenv_values(os.getenv("APP_ENV_FILE", ROOT / ".env")), **os.environ}
    environment = (env.get("APP_ENV") or "development").strip().lower()
    if environment not in {"development", "testing", "production"}:
        raise RuntimeError("APP_ENV must be development, testing, or production.")
    mysql = mysql_options(env)
    secret_key = env.get("SECRET_KEY") or ""
    if len(secret_key) < 32:
        raise RuntimeError("SECRET_KEY must be set and at least 32 characters.")
    read_only = (env.get("APP_READ_ONLY") or "0").strip().lower()
    if read_only not in {"0", "1", "false", "true"}:
        raise RuntimeError("APP_READ_ONLY must be 0, 1, false, or true.")
    return {
        "APP_ENV": environment,
        "APP_READ_ONLY": read_only in {"1", "true"},
        "SECRET_KEY": secret_key,
        "MYSQL": mysql,
        "PORT": _port(env, "PORT", 8000),
    }
