import getpass
import oracledb
from werkzeug.security import generate_password_hash

db_password = getpass.getpass("Enter ev_app database password: ")
demo_password = getpass.getpass("Choose a demo login password for all users: ")

conn = oracledb.connect(user="ev_app", password=db_password,
                        dsn="localhost:1522/freepdb1")
cur = conn.cursor()

hashed = generate_password_hash(demo_password)
cur.execute("UPDATE users SET password_hash = :h", {"h": hashed})
print(cur.rowcount, "users updated")

conn.commit()
conn.close()