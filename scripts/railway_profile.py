"""Use the explicitly configured Railway review profile and verified MySQL TLS."""
from ipaddress import ip_address
import re

from dotenv import dotenv_values

from config import ROOT, mysql_options

PROFILE = ROOT / ".local-railway" / "read-only.env"


def _profile_values():
    if not PROFILE.is_file():
        raise RuntimeError("The Railway review profile is missing. Run configure_railway_readonly.ps1.")
    return dotenv_values(PROFILE, interpolate=False)


def connection_options():
    env = _profile_values()
    options = mysql_options(env, require_verified_tls=True)
    hostname = options["host"].strip().rstrip(".")
    try:
        address = ip_address(hostname)
    except ValueError:
        address = None
    if (
        not re.fullmatch(r"[a-zA-Z0-9._:-]+", hostname)
        or hostname.lower() == "localhost"
        or (address is not None and (address.is_loopback or address.is_unspecified))
        or options["database"].lower() in {"ev_charging_local", "mysql", "performance_schema", "information_schema", "sys"}
        or options["user"].lower() == "root"
    ):
        raise RuntimeError("Use the existing Railway endpoint, application schema, and dedicated review account.")
    options["host"] = hostname
    return options


def require_tls(cursor):
    cursor.execute("SHOW SESSION STATUS LIKE 'Ssl_cipher'")
    if not (cursor.fetchone() or {}).get("Value"):
        raise RuntimeError("The connection did not negotiate verified TLS.")


def app_credentials():
    env = _profile_values()
    username = env.get("REVIEW_APP_USERNAME")
    password = env.get("REVIEW_APP_PASSWORD")
    if username and password:
        return username, password
    return None
