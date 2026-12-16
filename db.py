"""MySQL connection and transaction helpers for the Flask application."""
from contextlib import contextmanager

from flask import current_app, g
import pymysql


def get_db():
    if "mysql" not in g:
        connection = pymysql.connect(**current_app.config["MYSQL"])
        try:
            if current_app.config.get("APP_READ_ONLY"):
                with connection.cursor() as cursor:
                    cursor.execute("SET SESSION TRANSACTION READ ONLY")
        except pymysql.MySQLError:
            connection.close()
            raise
        g.mysql = connection
    return g.mysql


def close_db(_error=None):
    connection = g.pop("mysql", None)
    if connection is not None:
        connection.close()


@contextmanager
def transaction():
    connection = get_db()
    try:
        connection.begin()
        with connection.cursor() as cursor:
            yield cursor
        connection.commit()
    except BaseException:
        connection.rollback()
        raise


def query(sql, args=()):
    with get_db().cursor() as cursor:
        cursor.execute(sql, args or None)
        return cursor.fetchall()


def one(sql, args=()):
    with get_db().cursor() as cursor:
        cursor.execute(sql, args or None)
        return cursor.fetchone()


def execute(sql, args=()):
    with transaction() as cursor:
        return cursor.execute(sql, args or None)


def call(cursor, name, args=(), out=0):
    """Call a named project routine and fully consume its MySQL result sets."""
    if name not in {
        "sp_register_session", "sp_pay_session", "sp_monthly_revenue", "sp_close_maintenance"
    }:
        raise ValueError("Unknown stored procedure.")
    cursor.callproc(name, tuple(args) + (None,) * out)
    result_sets = []
    while True:
        if cursor.description:
            result_sets.append(cursor.fetchall())
        if not cursor.nextset():
            break
    outputs = ()
    if out:
        variables = ", ".join(f"@_{name}_{index} AS value_{index}" for index in range(len(args), len(args) + out))
        cursor.execute(f"SELECT {variables}")
        row = cursor.fetchone()
        outputs = tuple(row[f"value_{index}"] for index in range(len(args), len(args) + out))
    return result_sets, outputs
