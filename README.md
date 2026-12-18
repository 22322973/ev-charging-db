# EV Charging Management System

A database and web application for managing residential EV charging. CIU Database Management Systems and Programming II, CMPE344, Fall 2026–2027.

[Sign in on Railway](https://ev-charging-db-production.up.railway.app/login) · [Demo guide](DEMO_GUIDE.md) · [Team repository](https://github.com/22322973/ev-charging-db)

The application tracks residential chargers, vehicles, charging sessions, energy tariffs, payments and maintenance. It uses Python 3.12, Flask, PyMySQL, MySQL 8.4, Jinja, Bootstrap and Chart.js.

## Online demonstration

The Railway deployment is **live and read-only**. Look for **Read-only review** on the sign-in page. You can browse permitted records, filter lists and run reports where your role allows. The site blocks changes for every role, including Admin. Use the [local demo](#start-the-windows-demo) for exercises that change records.

The team has created dedicated **Customer** and **Employee** demonstration accounts in the Railway database. Request access privately from the team. Live sign-in and role-specific checks for these accounts are still pending.

| Role | What you can view on Railway |
| --- | --- |
| Admin | Network overview, operations, users, roles and reports |
| Employee | Charging operations, vehicles, maintenance, tariffs, payments and reports |
| Customer | Your own activity, vehicles, charging sessions and payments |
| Technician | Technical overview, charger status and maintenance issues |

The December 18, 2026 deployment checks confirmed the sign-in page, database health and a blocked edit route. See [deployment evidence](docs/DEPLOYMENT.md) and the [access matrix](docs/ACCESS_CONTROL.md) for the scope of these checks.

## Start the Windows demo

With the project's local MySQL instance and virtual environment already set up, run the launcher from the directory containing `main.py`.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_local.ps1 -OpenEdge
```

The launcher reuses the saved MySQL instance and starts the web app in the background on [port 8050](http://127.0.0.1:8050). Omit `-OpenEdge` to skip opening a browser. Use `-MySqlDir` if you keep the portable MySQL installation outside its default directory.

### First-time setup

From the project directory containing `main.py`:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe scripts/local_db.py start --mysql-dir 'C:\path\to\mysql-8.4.x-winx64'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_local.ps1 -MySqlDir 'C:\path\to\mysql-8.4.x-winx64' -OpenEdge
```

The initializer creates synthetic records and stores local sign-in details in the ignored `.local-mysql/demo-users.json` file. Keep this file private and use it only on loopback. The database runs on loopback port 43306 and uses `ev_charging_local`. See [database operations and prerequisites](docs/database-operations.md).

## Configuration

Set environment variables or copy `.env.example` to an ignored `.env` file. The optional `APP_ENV_FILE` points to a different file. Process variables take precedence.

| Variable | Purpose |
| --- | --- |
| `APP_ENV` | `development`, `testing`, or `production` |
| `APP_READ_ONLY` | When set to `1`, expose viewing and reporting with read-only database sessions |
| `DB_HOST`, `DB_PORT` | MySQL hostname and port, with port defaulting to 3306 |
| `DB_USER`, `DB_PASSWORD`, `DB_NAME` | Restricted database account and existing schema |
| `SECRET_KEY` | Random session signing secret of at least 32 characters |
| `PORT` | Web server port, default 8000 |
| `DB_SSL_CA` | Optional PEM trust bundle for verified DB TLS |

The baseline SQL catalog and old CSV import are retained for academic review. The approved setup path for fixtures is the guarded `local_db.py` command. The separately versioned integrity migration requires review against a clone before shared rollout.

## Tests and evidence

Run configuration tests without a database using `.\.venv\Scripts\python.exe -m pytest -q -m "not mysql"`. The full suite below creates and removes test records. Use only the isolated local setup above.

```powershell
.\.venv\Scripts\python.exe -m pip install -r tests/requirements-browser.txt
.\.venv\Scripts\python.exe -m pytest -q --browser
.\.venv\Scripts\python.exe scripts/local_db_evidence.py
.\.venv\Scripts\python.exe -m scripts.export_report_evidence
```

See [browser test commands](docs/TEST_EVIDENCE.md#reproduce-the-checks), [database execution evidence](docs/database-evidence.md), and [local report outputs](docs/report-evidence.md).

## Project map

| Path | Content |
| --- | --- |
| `main.py`, `config.py`, `db.py`, `auth.py` | Flask factory, connection settings, transactions, authentication and authorization |
| `analytics.py`, top-level feature modules, `database/sessions.py` | Dashboard, live inquiry/report SQL, CRUD and procedures |
| `templates/`, `static/` | Responsive templates, local vendor assets and frontend behavior |
| `database/`, `migrations/` | Schema, original DML, queries, fixture scripts, and integrity migration |
| `tests/`, `screenshots/`, `docs/`, `reports/` | Test suite, captured screens, academic and deployment deliverables |
| `Dockerfile` | Gunicorn runtime container for Railway |

## Submission and release

- [ER diagram and relational model](docs/RELATIONAL_MODEL.md)
- [Academic requirements checklist](ACADEMIC_REQUIREMENTS_CHECKLIST.md)
- [User manual](docs/USER_MANUAL.md) and [demo guide](DEMO_GUIDE.md)
- [Final academic report](reports/EV_Charging_CMPE344_Report.docx), [PDF](reports/EV_Charging_CMPE344_Report.pdf), and [editable slides](reports/EV_Charging_CMPE344_Presentation.pptx)
- [Railway deployment and GitHub collaboration](docs/DEPLOYMENT.md)
- [Read-only review of the existing Railway database](docs/DEPLOYMENT.md#read-only-review-of-the-original-database)
- [Implementation and audit report](docs/IMPLEMENTATION_REPORT.md)

The team merged the application changes from `improved-version` into `main` in [PR #1](https://github.com/22322973/ev-charging-db/pull/1). Railway deployed [commit `6a7ce62`](https://github.com/22322973/ev-charging-db/commit/6a7ce62ef70ac2a42b2b2fef9aeabfc68d296f07) from `main`.

The academic deliverables and checklist reflect an earlier project stage. Use the [current team roster](#contributors) and [deployment record](docs/DEPLOYMENT.md) for the latest names and release status. Review the roster and deployment text in the document generators before rebuilding the editable Office files.

```powershell
.\.venv\Scripts\python.exe -m pip install python-docx python-pptx Pillow
.\.venv\Scripts\python.exe scripts/build_academic_report.py
.\.venv\Scripts\python.exe scripts/build_presentation.py
```

## Contributors

| Student ID | Name |
| --- | --- |
| 22115538 | Fadhl Alsharif |
| 22322973 | Mohamed Abdalrahman |
| 22306602 | Mohammed Essam Abdallah |
| 22211842 | Salem Alawbathani |
| 22213119 | Ahmad Haj Kasem |

The source export included no project license. Third-party asset license notices are in [static/vendor](static/vendor/).
