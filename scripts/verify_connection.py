"""Display read-only database metadata using the configured application account."""
from flask import Flask
from pymysql import MySQLError

from config import settings
from db import close_db, one


def main():
    app = Flask(__name__)
    app.config.from_mapping(settings())
    app.teardown_appcontext(close_db)
    try:
        with app.app_context():
            server = one("SELECT VERSION() AS version")["version"]
            objects = one(
                """SELECT
                  (SELECT COUNT(*) FROM information_schema.tables
                    WHERE table_schema = DATABASE() AND table_type = 'BASE TABLE') AS tables_found,
                  (SELECT COUNT(*) FROM information_schema.views
                    WHERE table_schema = DATABASE()) AS views_found,
                  (SELECT COUNT(*) FROM information_schema.routines
                    WHERE routine_schema = DATABASE() AND routine_type = 'PROCEDURE') AS procedures_found,
                  (SELECT COUNT(*) FROM information_schema.routines
                    WHERE routine_schema = DATABASE() AND routine_type = 'FUNCTION') AS functions_found,
                  (SELECT COUNT(*) FROM information_schema.triggers
                    WHERE trigger_schema = DATABASE()) AS visible_triggers"""
            )
    except MySQLError as error:
        raise SystemExit(f"MySQL connection or metadata query failed ({type(error).__name__}).") from None
    print(f"MySQL {server}")
    for label, amount in objects.items():
        print(f"{label}: {amount}")


if __name__ == "__main__":
    main()
