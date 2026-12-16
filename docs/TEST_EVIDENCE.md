# Local test evidence

On December 16, 2026, the integrated `improved-version` checkout passed all 32 tests in 58.70 seconds, including the three Edge browser tests and five read-only regressions. The run used Python 3.12.10, pytest 9.2.0, Microsoft Edge 159.0.4402.55, and the isolated MySQL 8.4.13 server on loopback. The standalone database evidence and report checks also passed, covering 15 stored programs, three views, and 15 original management queries.

On December 11, 2026, the final run passed all 27 tests in 33.26 seconds. There were zero failures and zero skips. Tests used Python 3.12.10, pytest 9.2.0, MySQL Community 8.4.13, Playwright 1.66.0, and Microsoft Edge 158.0.4370.61. The test harness verified the database version and used the isolated `ev_charging_local` schema with synthetic records. The browser exercised the Flask application over loopback HTTP. [Pytest console output](test-execution.txt)

| Test group | Passed | Verified behavior |
| --- | ---: | --- |
| Application and security | 17 | Authentication, logout, CSRF, four roles, object ownership, CRUD workflows, tariff controls, billing and payment history, maintenance transitions and optional costs, dashboard, every report choice, error handling |
| Database | 4 | MySQL version, nine base tables and primary keys, seeded roles, foreign keys, checks, defaults, original views and routines, rollback, concurrent overlap rejection |
| Configuration | 3 | Missing settings, port validation, production HTTPS cookie and security header configuration |
| Browser | 3 | Desktop navigation, local assets, Chart.js metric switching, search, filtering, pagination, form submission, success messages, delete confirmation and cancellation, mobile navigation, role-restricted and missing pages |

The first full run returned 26 passes and one browser assertion failure. The browser test expected an alert for a successful save, and the application correctly presented the result with the accessibility role `status`. The revised check verified that notice and the record it created. The initial failure report also included generated demo credentials through pytest's fixture representation. The five disposable demo accounts received new credentials, and fixture reports now redact the values.

The SQL evidence records actual outputs for the three views, stored programs, management queries, rollback, and concurrency. The dataset for this run was the synthetic local fixture. [Database execution evidence](database-evidence.md)

## Reproduce the checks

```powershell
.\.venv\Scripts\python.exe -m pip install -r tests/requirements-browser.txt
.\.venv\Scripts\python.exe scripts/local_db.py start
.\.venv\Scripts\python.exe -m pytest -v --tb=short --color=no --browser --screenshots
```

The browser tests use the installed Edge channel on Windows. Set `EV_QA_BROWSER_CHANNEL` to an installed supported Chromium channel to use another browser. The default `pytest` invocation skips browser tests. Use `--browser` to run them or `--screenshots` to also refresh the application images.

## Screenshots

The screenshots show real pages connected to the synthetic local database. Desktop captures use a 1440 × 1024 viewport. Mobile captures use a 390 × 844 touch viewport.

| Screen | Evidence |
| --- | --- |
| Login | [Desktop](../screenshots/login.png), [mobile](../screenshots/login-mobile.png) |
| Dashboard | [Management metrics](../screenshots/dashboard.png), [monthly activity and charger status](../screenshots/dashboard-charts.png), [customer mobile dashboard](../screenshots/dashboard-mobile.png) |
| Garages | [Site inventory and add form](../screenshots/garages.png) |
| Chargers | [Charger inventory, status and filters](../screenshots/chargers.png) |
| Users | [Account management](../screenshots/users.png) |
| Roles | [Role summary and account counts](../screenshots/roles.png) |
| Vehicles | [Vehicle records and history links](../screenshots/vehicles.png) |
| Tariffs | [Effective dates and pricing](../screenshots/tariffs.png) |
| Charging sessions | [Registration and recorded sessions](../screenshots/sessions.png) |
| Payments | [Paid and pending records](../screenshots/payments.png) |
| Maintenance | [Issue reporting and work records](../screenshots/maintenance.png) |
| Reports | [Selected SQL query with results](../screenshots/reports.png) |
| Profile | [Signed-in account](../screenshots/profile.png) |
| Error pages | [Role restriction](../screenshots/error-403.png), [missing page](../screenshots/error-404.png) |
| Development environment | [Playwright Trace Viewer replay of local login and health requests](../screenshots/development-playwright.png) |

The health probe performed a live database query. The development trace used public loopback requests and empty login fields. The trace archive was removed after capture.

Production deployment and Railway database connectivity require separate verification.
