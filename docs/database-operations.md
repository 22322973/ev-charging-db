# MySQL database operations

## Start a disposable Windows instance

Use the project’s virtual environment and an extracted Windows ZIP distribution of MySQL Community Server 8.4. The project creates a private data directory under `.local-mysql`, initializes through Windows shared memory, and exposes the finished server on `127.0.0.1:43306`. The MySQL server downloads page identifies the Windows ZIP and provides checksums. The ZIP distribution needs the Visual C++ runtime listed in the Windows installation manual. [MySQL Community Server 8.4 downloads](https://dev.mysql.com/downloads/mysql/8.4.html?os=3), [MySQL Windows installation manual](https://dev.mysql.com/doc/refman/8.4/en/windows-installation.html).

```powershell
.\.venv\Scripts\python.exe scripts/local_db.py start --mysql-dir 'C:\path\to\mysql-8.4.x-winx64'
.\.venv\Scripts\python.exe scripts/local_db_evidence.py --mysql-dir 'C:\path\to\mysql-8.4.x-winx64'
.\.venv\Scripts\python.exe scripts/local_db.py status --mysql-dir 'C:\path\to\mysql-8.4.x-winx64'
.\.venv\Scripts\python.exe scripts/local_db.py stop --mysql-dir 'C:\path\to\mysql-8.4.x-winx64'
```

`--mysql-dir` can be omitted when the ZIP is extracted as `.local-mysql/mysql-8.4.13.1-winx64`. First startup applies the baseline SQL, the numbered migrations, and the synthetic fixtures to `ev_charging_local`. The script saves randomly generated app credentials and a separate signing secret in `.local-mysql/app.env`. Demo accounts and their independently generated passwords belong to the local workspace and are in `.local-mysql/demo-users.json`. The app database account has `SELECT`, `INSERT`, `UPDATE`, `DELETE`, and `EXECUTE` on the one disposable schema.

Repeat `start` to resume the same instance and retain local data. To make a fresh fixture database after stopping this instance, preserve the existing `.local-mysql/data` and its matching `instance.json`, `root.cnf`, `app.env` and `demo-users.json` together in an archive directory before repeating `start`. If a first bootstrap fails, check `.local-mysql/initialize.log` and `.local-mysql/server.log`; preserve the partially written data directory under a separate name before retrying. The evidence script checks the local server UUID before executing and uses rollback and targeted fixture cleanup. Auto-increment counters can advance.

## Shared database migration

The baseline keeps nine existing data tables and three views. Migration `001_integrity.sql` preserves the four procedures, two functions, and seven original triggers and adds two guards for referenced tariff changes and closed maintenance edits. It adds one charger/time interval index and three check constraints. SQL source and observed outputs are in [the baseline](../database/ev_charging_final.sql), [the migration](../migrations/001_integrity.sql), and [database evidence](database-evidence.md).

- Session insertion acquires the charger row lock, checks availability and ownership, and checks for an overlapping half-open interval. Adjacent intervals meet at an endpoint without overlap. Registration keeps the existing procedure signature and returns the inserted ID. The trigger selects the effective tariff by the latest date and then highest ID on a tie, and rejects a date with no tariff. For unpaid sessions, energy corrections use the assigned tariff's historical price. User, vehicle, charger, timing, and tariff identity remain historical.
- Payment recording locks the session and payment, accepts `card`, `app`, or `invoice`, and checks that the amount matches the session cost. A paid row retains its original payment. The existing unique `session_id` enforces one payment row per session.
- Maintenance uses the original open/close state. Closing a maintenance issue locks its charger and releases a charger in maintenance after its last open issue closes. Historical closed issues can be viewed but their identity, dates, cost, and issue are protected.
- The migration leaves historical rows intact, including overlapping old sessions that can result from synthetic charger assignment. The new CHECK constraints require existing `users.is_active` values of 0 or 1, nonnegative payment amounts, and nonnegative or NULL maintenance costs.

Run the following preflight as read-only in a clone of the shared database, after getting the database owner’s approval for the clone and access. Inspect the results, server version, schema, existing definitions, and privileges before scheduling an approved migration. `ALTER TABLE` and drop/create operations require a restorable schema and a maintenance window because MySQL DDL commits implicitly.

```sql
SELECT VERSION(), DATABASE();
SELECT COUNT(*) AS abnormal_users FROM users WHERE is_active NOT IN (0, 1);
SELECT COUNT(*) AS negative_payments FROM payments WHERE amount < 0;
SELECT COUNT(*) AS negative_maintenance FROM maintenance WHERE cost < 0;
SELECT COUNT(*) AS sessions_missing_tariff FROM sessions WHERE tariff_id IS NULL;
SELECT COUNT(*) AS mismatched_payments
FROM payments p JOIN sessions s ON s.session_id = p.session_id
WHERE NOT (p.amount <=> s.cost);
SELECT COUNT(*) AS overlaps
FROM sessions a JOIN sessions b ON a.charger_id = b.charger_id AND a.session_id < b.session_id
  AND a.start_time < b.end_time AND a.end_time > b.start_time;
```

On a reviewed clone, run `migrations/001_integrity.sql` once using the DDL owner and run database and application tests. Inspect `SHOW CREATE` for all replaced objects. Back up the shared schema definitions and data through the owner’s approved process before rollout. Resume writes after verifying the migrated objects, login, and an approved test workflow. A partial failure requires keeping writes suspended and restoring the reviewed definitions or backup before resuming. Normal app boot only connects to MySQL and executes queries on request. Production migration, new production records, and Railway verification remain subject to owner approval.

## Dataset provenance and loader

The original repository identifies a Kaggle mirror of residential EV charging sessions from Trondheim, Norway. The staging columns and time format match Dataset 1 in Sørensen, Lindberg, Sartori, and Andresen’s 2021 data article. Their published source has 6,878 sessions, 97 user IDs and 24 garage IDs, with observations from December 2018 to January 2020. These are source publication figures. The exact Kaggle mirror and CSV version used by the team were absent from the source export, and the team's Railway rows and legacy count comments remain unverified. [Data article and Dataset 1 variables](https://doi.org/10.1016/j.dib.2021.107105), [Mendeley source dataset](https://data.mendeley.com/datasets/jbks2rcwyj/1).

The [legacy SQL](../database/person2_import_and_data.sql) loads a semicolon-delimited CSV with charging session ID, garage code, user code, private/shared ownership, shared charger identifier, start/end timestamps and clock hours, charging energy, duration, and calendar/category columns. It stages fields as strings, discards missing timestamps and energy, parses date/times and decimal commas, rejects invalid date order and negative kWh, assigns surrogate session IDs, and maps garage and user codes into integer keys. Charging interval and energy originate from the CSV. Home garage selection, account details, two charger records per garage, alternating charger assignment, vehicles, tariffs, payment statuses and methods, maintenance, and staff are generated assumptions. The original charger assignment is a modeling approximation and may yield overlapping sessions on synthetic chargers.

The retained script is a reference for an isolated baseline-schema import review. It contains a placeholder path, assumes an empty schema, uses `LOAD DATA LOCAL INFILE`, drops staging tables, seeds placeholder account hashes, and includes broad demonstration cleanup statements. A reconfirmed import needs the exact CSV and its license, a separately isolated baseline schema, a reviewed column mapping and duplicate/NULL policy, and removal or scoping of the demonstration cleanup. The standard local bootstrap only loads `local_demo.sql`, which contains synthetic operating records. Report counts for the local data come from execution evidence.

## Stored program reference

The definitions below use the effective local bootstrap schema. The source named in each row contains the full MySQL implementation including `DELIMITER` blocks. [Baseline SQL](../database/ev_charging_final.sql), [Integrity migration SQL](../migrations/001_integrity.sql), [Executed examples and outputs](database-evidence.md#stored-programs).

| Program and inputs | Output and tables | Business rule | Effective SQL source |
| --- | --- | --- | --- |
| `sp_register_session(IN p_user_id INT, IN p_charger_id INT, IN p_vehicle_id INT, IN p_start DATETIME, IN p_end DATETIME, IN p_kwh DECIMAL(8,2), OUT p_session_id INT)` | Returns session ID through the `OUT` parameter. Reads `users`, `vehicles`, and inserts into `sessions`. The insert triggers read `chargers`, `tariffs` and create `payments`. | Requires an active user, matching vehicle if provided, eligible charger, valid interval, applicable tariff, and nonnegative energy. | Baseline |
| `sp_pay_session(IN p_session_id INT, IN p_method VARCHAR(20))` | No returned value. Reads and locks `sessions` and `payments`, then writes `payments`. | Accepts a recognized method and matching amount; a prior successful payment cannot be recorded again. | Migration 001 |
| `sp_monthly_revenue(IN p_year INT, IN p_month INT)` | Result set of garage name, session count, energy kWh, and billed revenue. Reads `sessions`, `chargers`, and `garages`. | Uses session start month, grouped by garage ID and name, descending revenue. | Baseline |
| `sp_close_maintenance(IN p_maintenance_id INT, IN p_cost DECIMAL(10,2))` | No returned value. Locks related `chargers` and updates `maintenance`; the update trigger may write `chargers`. | Accepts a nonnegative amount or NULL for unknown cost and resolves one existing open issue on the MySQL server date. | Migration 001 |
| `fn_user_total_kwh(p_user_id INT)` | Returns `DECIMAL(10,2)` from `sessions`. | Sums lifetime kWh for the user, returning zero if they have no session. | Baseline |
| `fn_garage_revenue(p_garage_id INT, p_year INT)` | Returns `DECIMAL(12,2)` from `sessions` joined to `chargers`. | Sums billed cost for a garage in the session start year, returning zero if there is no data. | Baseline |
| `trg_sessions_bi_check_charger` (`BEFORE INSERT`, `NEW` session row) | No returned value. Reads and locks `users`, `chargers`, `vehicles`, and `sessions`. | Verifies active user, available charger, matching optional vehicle, and absence of an overlapping interval. | Migration 001 |
| `trg_sessions_bi` (`BEFORE INSERT`, `NEW` session row) | Sets new `sessions.tariff_id`, `duration_hours`, and `cost` from `tariffs` and session inputs. | Applies the latest effective tariff with highest ID on a date tie. Rounds duration hours and charging cost to two decimal places. | Migration 001 |
| `trg_sessions_bu` (`BEFORE UPDATE`, `OLD` and `NEW` session rows) | Sets `sessions.cost` for energy changes. Reads and locks `payments` and `tariffs`. | Protects historical identities and dates, checks that the payment is unpaid, and reuses the originally assigned tariff. | Migration 001 |
| `trg_sessions_ai_payment` (`AFTER INSERT`, `NEW` session row) | Inserts a `payments` row linked to `sessions`. | Initializes one pending payment at the computed cost. The legacy loader’s session-local `@skip_payment_trigger` flag allows it to supply generated payment rows. | Baseline |
| `trg_sessions_au_payment` (`AFTER UPDATE`, `OLD` and `NEW` session rows) | Updates the linked `payments.amount` when `sessions.cost` changes. | Keeps the balance synchronized for pending or failed payments. | Migration 001 |
| `trg_maintenance_ai` (`AFTER INSERT`, `NEW` maintenance row) | Updates the associated `chargers.status`. | An unresolved issue puts the charger into maintenance. Inserting a record already marked resolved leaves charger status unchanged. | Baseline |
| `trg_maintenance_au` (`AFTER UPDATE`, `OLD` and `NEW` maintenance rows) | Checks `maintenance` and may update `chargers.status`. | Closing the last open issue releases a charger currently in maintenance. | Migration 001 |
| `trg_maintenance_bu_guard` (`BEFORE UPDATE`, `OLD` and `NEW` maintenance rows) | No returned value. Validates the `maintenance` row. | Keeps the charger assignment fixed and prevents changes to a closed issue. | Migration 001 |
| `trg_tariffs_bu_guard` (`BEFORE UPDATE`, `OLD` and `NEW` tariff rows) | No returned value. Reads `sessions` to guard the write to `tariffs`. | Keeps the price and effective date of a referenced tariff intact. | Migration 001 |

The three views expose session details including effective tariffs and payment status (`v_session_details`), charger counts and open maintenance by charger (`v_charger_status`), and calendar-month billed revenue and energy (`v_monthly_revenue`). The routines leave transaction control with their callers. A caller commits successful session, payment, and maintenance mutations together with related work and rolls back when any part fails.
