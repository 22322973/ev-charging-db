import os
from functools import wraps

import oracledb
from flask import session, redirect, url_for


def get_db():
    return oracledb.connect(
        user="ev_app",
        password=os.environ["DB_PASSWORD"],
        dsn="localhost:1522/freepdb1",
    )


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapper