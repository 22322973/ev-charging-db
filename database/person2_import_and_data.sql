-- =====================================================
-- PERSON 2: data import, data generation, DML, extra queries (MySQL 8)
-- LEGACY REFERENCE. Do not execute against the shared Railway database.
-- Run AFTER ev_charging_final.sql (roles + login columns + tariff_id + triggers).
-- Run it on a database WITHOUT the sample INSERTs from the DDL file
-- (or delete them first), otherwise IDs will clash.
-- Adjust column names / formats marked CHECK to match your real CSV.
-- =====================================================
USE ev_charging_local;

-- -----------------------------------------------------
-- STEP 1: lookup data (skip what Person 1 already seeded)
-- -----------------------------------------------------
-- roles are already seeded by ev_charging_final.sql

INSERT INTO tariffs (name, price_per_kwh, valid_from) VALUES
  ('Standard 2018', 1.50, '2018-01-01'),
  ('Standard 2019', 1.70, '2019-07-01');

-- -----------------------------------------------------
-- STEP 2: staging table (all text, so nothing fails on load)
-- CHECK: open the CSV first. Count columns, check the delimiter (; or ,),
-- the date format, and whether IDs are numbers or text like 'AdO3-1'.
-- -----------------------------------------------------
DROP TABLE IF EXISTS staging_sessions;
CREATE TABLE staging_sessions (
    session_id        VARCHAR(30),
    garage_id         VARCHAR(30),
    user_id           VARCHAR(30),
    user_type         VARCHAR(20),
    shared_id         VARCHAR(30),
    start_plugin      VARCHAR(30),
    start_plugin_hour VARCHAR(10),
    end_plugout       VARCHAR(30),
    end_plugout_hour  VARCHAR(10),
    el_kwh            VARCHAR(30),
    duration_hours    VARCHAR(30),
    month_plugin      VARCHAR(10),
    weekdays_plugin   VARCHAR(20),
    plugin_category   VARCHAR(30),
    duration_category VARCHAR(30)
);

-- Needs: SET GLOBAL local_infile = 1;  and the client started with --local-infile=1
-- (Workbench: Connection > Advanced > Others > OPT_LOCAL_INFILE=1)
LOAD DATA LOCAL INFILE 'C:/path/to/charging_sessions.csv'
INTO TABLE staging_sessions
FIELDS TERMINATED BY ';' OPTIONALLY ENCLOSED BY '"'
LINES TERMINATED BY '\r\n'
IGNORE 1 ROWS;

SELECT COUNT(*) AS rows_loaded FROM staging_sessions;
SELECT * FROM staging_sessions LIMIT 5;      -- eyeball: are columns lined up?

-- -----------------------------------------------------
-- STEP 3: clean and convert types
-- -----------------------------------------------------
DELETE FROM staging_sessions
WHERE start_plugin IN ('', 'NA') OR end_plugout IN ('', 'NA') OR el_kwh IN ('', 'NA');

ALTER TABLE staging_sessions
    ADD COLUMN start_dt DATETIME,
    ADD COLUMN end_dt   DATETIME,
    ADD COLUMN kwh      DECIMAL(8,2);

-- CHECK the date format in your CSV (e.g. 25.03.2019 18:30 -> '%d.%m.%Y %H:%i')
UPDATE staging_sessions
SET start_dt = STR_TO_DATE(start_plugin, '%d.%m.%Y %H:%i'),
    end_dt   = STR_TO_DATE(end_plugout,  '%d.%m.%Y %H:%i'),
    kwh      = REPLACE(el_kwh, ',', '.');          -- decimal comma -> point

DELETE FROM staging_sessions
WHERE start_dt IS NULL OR end_dt IS NULL OR end_dt <= start_dt OR kwh < 0;

-- surrogate key used as session_id (works even if original IDs are text)
ALTER TABLE staging_sessions ADD COLUMN seq INT AUTO_INCREMENT PRIMARY KEY FIRST;

SELECT COUNT(*) AS clean_rows FROM staging_sessions;

-- -----------------------------------------------------
-- STEP 4: map original codes to integer keys (safe for text or numeric IDs)
-- -----------------------------------------------------
DROP TABLE IF EXISTS map_garage;
DROP TABLE IF EXISTS map_user;

CREATE TABLE map_garage AS
SELECT code, ROW_NUMBER() OVER (ORDER BY code) AS new_id
FROM (SELECT DISTINCT garage_id AS code FROM staging_sessions) x;

CREATE TABLE map_user AS
SELECT code, ROW_NUMBER() OVER (ORDER BY code) AS new_id
FROM (SELECT DISTINCT user_id AS code FROM staging_sessions) x;

-- -----------------------------------------------------
-- STEP 5: load real data into the final tables (order matters: parents first)
-- -----------------------------------------------------
INSERT INTO garages (garage_id, name, city)
SELECT new_id, CONCAT('Garage ', code), 'Trondheim' FROM map_garage;

-- customers (generated names/emails; real hashes only needed for staff logins)
INSERT INTO users (user_id, garage_id, user_type, name, email, username, password_hash, role_id)
SELECT mu.new_id,
       MIN(mg.new_id),
       MAX(s.user_type),
       CONCAT('Customer ', mu.new_id),
       CONCAT('customer', mu.new_id, '@example.com'),
       CONCAT('customer', mu.new_id),
       'NOT_USED',
       (SELECT role_id FROM roles WHERE role_name = 'customer')
FROM staging_sessions s
JOIN map_user mu   ON mu.code = s.user_id
JOIN map_garage mg ON mg.code = s.garage_id
GROUP BY mu.new_id;

-- 2 chargers per garage (generated)
INSERT INTO chargers (garage_id, charger_type, power_kw, status)
SELECT g.garage_id, 'Type2', IF(n.i = 1, 3.7, 7.4), 'available'
FROM garages g
JOIN (SELECT 1 AS i UNION SELECT 2) n;

-- 1 vehicle per customer (generated)
INSERT INTO vehicles (user_id, model, battery_kwh, plate_number)
SELECT user_id,
       ELT(1 + (user_id MOD 4), 'Nissan Leaf', 'Tesla Model 3', 'VW e-Golf', 'Hyundai Kona Electric'),
       ELT(1 + (user_id MOD 4), 40, 60, 35.8, 64),
       CONCAT('EL', LPAD(user_id, 5, '0'))
FROM users
WHERE role_id = (SELECT role_id FROM roles WHERE role_name = 'customer');

-- sessions: BEFORE INSERT triggers fill duration, tariff_id and cost.
-- The AFTER INSERT payment trigger is switched off for the bulk load;
-- payments are generated below with varied methods and statuses.
SET @skip_payment_trigger = 1;
INSERT INTO sessions (session_id, user_id, charger_id, vehicle_id, start_time, end_time, energy_kwh)
SELECT st.seq, mu.new_id, c.charger_id, v.vehicle_id, st.start_dt, st.end_dt, st.kwh
FROM staging_sessions st
JOIN map_user mu   ON mu.code = st.user_id
JOIN map_garage mg ON mg.code = st.garage_id
JOIN (SELECT charger_id, garage_id,
             ROW_NUMBER() OVER (PARTITION BY garage_id ORDER BY charger_id) - 1 AS rn,
             COUNT(*)     OVER (PARTITION BY garage_id)                         AS cnt
      FROM chargers) c
  ON c.garage_id = mg.new_id AND c.rn = (st.seq MOD c.cnt)
JOIN vehicles v ON v.user_id = mu.new_id;
SET @skip_payment_trigger = 0;

-- payments (skips sessions that already have one, in case Person 3's
-- AFTER INSERT trigger creates payments automatically)
INSERT INTO payments (session_id, amount, method, status, paid_at)
SELECT s.session_id, s.cost,
       ELT(1 + (s.session_id MOD 3), 'card', 'app', 'invoice'),
       IF(s.session_id MOD 20 = 0, 'pending', 'paid'),
       s.end_time
FROM sessions s
LEFT JOIN payments p ON p.session_id = s.session_id
WHERE p.session_id IS NULL;

-- maintenance records (generated, mix of open and resolved)
INSERT INTO maintenance (charger_id, issue, reported_on, resolved_on, cost)
SELECT charger_id,
       ELT(1 + (charger_id MOD 4), 'Connector worn', 'Display fault', 'Cable damaged', 'Software update'),
       DATE_ADD('2019-05-10', INTERVAL (charger_id * 7) DAY),
       IF(charger_id MOD 3 = 0, NULL, DATE_ADD('2019-05-10', INTERVAL (charger_id * 7 + 3) DAY)),
       ROUND(50 + ((charger_id * 13) MOD 400), 2)
FROM chargers
WHERE charger_id MOD 2 = 0;

-- staff demo accounts: password_hash must be generated by the Flask app's
-- hashing method (Werkzeug generate_password_hash). Replace the placeholders.
INSERT INTO users (garage_id, user_type, name, email, username, password_hash, role_id) VALUES
 (NULL, NULL, 'Admin User',    'admin@evcharge.test',    'admin',    'PASTE_HASH_HERE', (SELECT role_id FROM roles WHERE role_name='admin')),
 (NULL, NULL, 'Employee User', 'employee@evcharge.test', 'employee', 'PASTE_HASH_HERE', (SELECT role_id FROM roles WHERE role_name='employee')),
 (NULL, NULL, 'Technician',    'tech@evcharge.test',     'tech',     'PASTE_HASH_HERE', (SELECT role_id FROM roles WHERE role_name='technician'));

-- -----------------------------------------------------
-- STEP 6: verification (screenshot these for the report)
-- -----------------------------------------------------
SELECT 'garages' AS tbl, COUNT(*) AS n FROM garages
UNION ALL SELECT 'users',       COUNT(*) FROM users
UNION ALL SELECT 'chargers',    COUNT(*) FROM chargers
UNION ALL SELECT 'vehicles',    COUNT(*) FROM vehicles
UNION ALL SELECT 'sessions',    COUNT(*) FROM sessions
UNION ALL SELECT 'payments',    COUNT(*) FROM payments
UNION ALL SELECT 'maintenance', COUNT(*) FROM maintenance;

-- sessions that were lost during import (should be 0 or explained)
SELECT (SELECT COUNT(*) FROM staging_sessions) - (SELECT COUNT(*) FROM sessions) AS lost_rows;

-- cost/duration filled by trigger? (should be 0 NULLs)
SELECT COUNT(*) AS null_cost FROM sessions WHERE cost IS NULL OR tariff_id IS NULL;

-- =====================================================
-- DML EXAMPLES FOR THE REPORT (insert / update / delete)
-- =====================================================

-- INSERT: a new session (trigger computes duration, tariff, cost)
INSERT INTO sessions (user_id, charger_id, vehicle_id, start_time, end_time, energy_kwh)
VALUES (1, 1, (SELECT MIN(vehicle_id) FROM vehicles WHERE user_id = 1),
        '2019-08-01 18:00:00', '2019-08-01 21:00:00', 12.5);
SET @test_session = LAST_INSERT_ID();
SELECT session_id, duration_hours, tariff_id, cost FROM sessions WHERE session_id = @test_session;
SELECT * FROM payments WHERE session_id = @test_session;   -- pending payment created by trigger

-- UPDATE: put a charger offline, then back (status changes for the report)
UPDATE chargers SET status = 'offline' WHERE charger_id = 1;
UPDATE chargers SET status = 'available' WHERE charger_id = 1;

-- UPDATE: correct an energy value (trigger recalculates cost)
UPDATE sessions SET energy_kwh = 13.0 WHERE session_id = @test_session;

-- UPDATE: mark pending payments older than a date as failed
UPDATE payments SET status = 'failed'
WHERE status = 'pending' AND paid_at < '2019-02-01';

-- DELETE: remove the test session (payment is removed by ON DELETE CASCADE)
DELETE FROM sessions WHERE session_id = @test_session;

-- DELETE: remove resolved maintenance records older than a date
DELETE FROM maintenance WHERE resolved_on IS NOT NULL AND resolved_on < '2019-06-01';

-- =====================================================
-- EXTRA QUERIES (use with queries 1-10 from ev_charging_mysql.sql)
-- =====================================================

-- Q11. Garages ranked by revenue (join + group by + order by)
SELECT g.name, COUNT(s.session_id) AS sessions, ROUND(SUM(s.cost),2) AS revenue
FROM garages g
JOIN chargers c ON c.garage_id = g.garage_id
JOIN sessions s ON s.charger_id = c.charger_id
GROUP BY g.garage_id, g.name
ORDER BY revenue DESC;

-- Q12. Users above the average total consumption (subquery + having)
SELECT u.user_id, u.name, ROUND(SUM(s.energy_kwh),1) AS total_kwh
FROM users u JOIN sessions s ON s.user_id = u.user_id
GROUP BY u.user_id, u.name
HAVING SUM(s.energy_kwh) > (SELECT AVG(t.total) FROM
                              (SELECT SUM(energy_kwh) AS total FROM sessions GROUP BY user_id) t)
ORDER BY total_kwh DESC;

-- Q13. Chargers that were never used (left join)
SELECT c.charger_id, g.name AS garage
FROM chargers c
JOIN garages g ON g.garage_id = c.garage_id
LEFT JOIN sessions s ON s.charger_id = c.charger_id
WHERE s.session_id IS NULL;

-- Q14. Sessions per weekday (group by + order by)
SELECT DAYNAME(start_time) AS weekday, COUNT(*) AS sessions, ROUND(AVG(energy_kwh),2) AS avg_kwh
FROM sessions
GROUP BY DAYNAME(start_time), WEEKDAY(start_time)
ORDER BY WEEKDAY(start_time);

-- Q15. Unpaid revenue by garage
SELECT g.name, COUNT(*) AS unpaid_sessions, ROUND(SUM(p.amount),2) AS unpaid_amount
FROM payments p
JOIN sessions s ON s.session_id = p.session_id
JOIN chargers c ON c.charger_id = s.charger_id
JOIN garages g  ON g.garage_id = c.garage_id
WHERE p.status <> 'paid'
GROUP BY g.garage_id, g.name
ORDER BY unpaid_amount DESC;
