# Final implementation and audit report

## Original source and recovery

The 31-file ZIP export had no Git metadata. An untouched sibling backup named `ev-charging-original-20261211-232015` was verified by comparing SHA-256 for all 31 files. The project's original feature boundaries, lower-case role names, nine-table schema, import methodology, 15 SQL queries, business-program names and contributor attributions remain traceable.

| Finding | Resolution |
| --- | --- |
| Oracle driver and placeholders used against a MySQL schema | MySQL 8.4 and PyMySQL DictCursor, bound values, explicit write transactions, procedure result-set draining and OUT extraction |
| Two Flask entry points, duplicate vehicles module, and a wrong procedure name | Single Flask factory, consolidated vehicle routes, and verified `sp_register_session` integration |
| Login-only authorization on most original mutations | Request-time role checks, customer ownership, CSRF, secure cookies and explicit write policies |
| Hardcoded Flask secret and a bulk password helper | Startup-validated environment configuration and a retired bulk reset command. Existing hashes retain Werkzeug compatibility. The original signing key is flagged for rotation if it was deployed. |
| Destructive and stale initialization guidance | Guarded disposable loopback server and synthetic fixtures. The legacy loader and original initialization source remain research artifacts with documented safety constraints. |
| Hardcoded or identity-only dashboard and missing payment/profile/report screens | Live KPIs, accessible charts, operational CRUD, payments, profile, roles, and 10 analytical reports |
| Weak history and concurrent session checks | Separate reviewed migration, locking and NULL-aware guards, protected history, and end-to-end checks |
| No runnable environment, academic diagrams, or release configuration | Local Windows server and Oracle-signed MySQL 8.4 runtime, Railway Dockerfile and guide, reports, diagrams, tests, and editable presentation |

## Verified local result

MySQL Community 8.4.13 served Flask over loopback. `GET /health` returned HTTP 200 with `status: ok`. The catalog has nine base tables, three views, four procedures, two functions and nine triggers. Seven trigger names and the two functions and four procedures came from the original project. Two guards were added by migration. The fixture run produced 14 sessions, 446.40 kWh, average 1.80 hours, 151.78 billed, 116.01 collected, and 35.77 outstanding. MySQL ran 15 original reporting queries, and Flask displays 10 live reports plus the monthly procedure screen. Independent concurrent connections proved one successful same-interval booking and one rejected booking.

The final run passed 27 tests, including three Edge browser tests, with zero failures and zero skips. The first run exposed generated local demo passwords in a pytest failure report. Those passwords were replaced, and the fixture output now redacts them. Commands are in [QA evidence](TEST_EVIDENCE.md). See [actual SQL results](report-evidence.md), [stored-program and integrity observations](database-evidence.md), and [running application screenshots](../screenshots/).

## Source and deliverables

- Reworked original files `main.py`, `db.py`, `chargers.py`, `garages.py`, `maintenance.py`, `tariffs.py`, `users.py`, `vehicles.py`, `database/sessions.py`, `set_passwords.py`, `README.md`, `.env.example`, and `.gitignore`. The database README and four original SQL documents were updated to clarify usage, safety and evidence. The original copies remain in the sibling backup.
- Removed superseded duplicates `database/main.py`, `database/vehicles.py`, and the old `database/templates/` files. Their originals are in the verified backup.
- Added configuration/authentication, payments, analytics, shared record handling, accessible templates and locally hosted assets, isolated database setup and verifier scripts, integrity migration, automated tests, screenshots, design documentation and editable academic materials.
- [Installation and startup commands](../README.md#start-the-windows-demo), [local database and migration details](database-operations.md), [deployment and GitHub instructions](DEPLOYMENT.md), and [academic checklist](../ACADEMIC_REQUIREMENTS_CHECKLIST.md) are wired to the deliverables.
- [Academic report](../reports/EV_Charging_CMPE344_Report.docx), [PDF](../reports/EV_Charging_CMPE344_Report.pdf), [presentation](../reports/EV_Charging_CMPE344_Presentation.pptx), [demo](../DEMO_GUIDE.md), and [user manual](USER_MANUAL.md).

## Authorization and remaining items

The improvements are integrated locally on `improved-version`, based on the original team history. The branch is ready for team review before publication. [Original team repository](https://github.com/22322973/ev-charging-db)

The runtime container is prepared. This Windows environment had no Docker CLI for a container build. The Windows application ran via Waitress. The public site URL, actual Railway connection and live workflows, shared schema migration, and collaborator invitations remain pending. Deploy only after explicit release approval, and separately approve any shared database migration and approved test records. The original dataset CSV is absent from the source export and was not reimported. Confirm the instructor's group size and the remaining editable team entries before official submission. The data model records payment metadata for academic demonstration and does not connect to a bank or charging hardware.
