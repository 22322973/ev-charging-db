-- =====================================================
-- Tests for the stored programs (screenshot each result for the report)
-- Legacy demonstration for disposable imports only. Run the current
-- scripts/local_db_evidence.py to collect verified outputs using local fixtures.
-- Cleans up after itself at the end.
-- =====================================================
USE ev_charging_local;

-- test data: first customer, one of their vehicles, first available charger
SET @uid = (SELECT user_id FROM users
            WHERE role_id = (SELECT role_id FROM roles WHERE role_name = 'customer')
            ORDER BY user_id LIMIT 1);
SET @vid = (SELECT vehicle_id FROM vehicles WHERE user_id = @uid LIMIT 1);
SET @cid = (SELECT charger_id FROM chargers WHERE status = 'available' ORDER BY charger_id LIMIT 1);

-- ---- P1 sp_register_session + T1 trg_sessions_bi (duration, tariff, cost)
CALL sp_register_session(@uid, @cid, @vid, '2019-03-10 18:00:00', '2019-03-10 21:00:00', 12.5, @sid);
SELECT @sid AS new_session_id;
SELECT session_id, duration_hours, tariff_id, cost FROM sessions WHERE session_id = @sid;

-- ---- T4 trg_sessions_ai_payment (pending payment created automatically)
SELECT * FROM payments WHERE session_id = @sid;

-- ---- T3 trg_sessions_bu + T5 trg_sessions_au_payment (cost and pending amount follow the update)
UPDATE sessions SET energy_kwh = 20 WHERE session_id = @sid;
SELECT s.energy_kwh, s.cost, p.amount, p.status
FROM sessions s JOIN payments p ON p.session_id = s.session_id
WHERE s.session_id = @sid;

-- ---- P2 sp_pay_session
CALL sp_pay_session(@sid, 'card');
SELECT * FROM payments WHERE session_id = @sid;

-- ---- F1 fn_user_total_kwh and F2 fn_garage_revenue
SELECT @uid AS user_id, fn_user_total_kwh(@uid) AS total_kwh;
SELECT g.garage_id, g.name, fn_garage_revenue(g.garage_id, 2019) AS revenue_2019
FROM garages g ORDER BY revenue_2019 DESC LIMIT 5;

-- ---- P3 sp_monthly_revenue
CALL sp_monthly_revenue(2019, 3);

-- ---- T6 trg_maintenance_ai (open issue -> charger goes to maintenance)
INSERT INTO maintenance (charger_id, issue, reported_on) VALUES (@cid, 'Test fault', CURDATE());
SET @mid = LAST_INSERT_ID();
SELECT charger_id, status FROM chargers WHERE charger_id = @cid;          -- expect: maintenance

-- ---- T2 trg_sessions_bi_check_charger (expect an ERROR: charger not available)
-- Run this line on its own, screenshot the error, then continue:
-- CALL sp_register_session(@uid, @cid, @vid, '2019-03-11 10:00:00', '2019-03-11 11:00:00', 5, @sid2);

-- ---- P4 sp_close_maintenance + T7 trg_maintenance_au (charger available again)
CALL sp_close_maintenance(@mid, 75.00);
SELECT charger_id, status FROM chargers WHERE charger_id = @cid;          -- expect: available

-- ---- validation errors raised by sp_register_session (run one at a time)
-- CALL sp_register_session(@uid, @cid, @vid, '2019-03-11 12:00:00', '2019-03-11 11:00:00', 5, @x);  -- end before start
-- CALL sp_register_session(999999, @cid, NULL, '2019-03-11 10:00:00', '2019-03-11 11:00:00', 5, @x); -- unknown user

-- ---- views
SELECT * FROM v_session_details ORDER BY session_id DESC LIMIT 5;
SELECT * FROM v_charger_status ORDER BY open_issues DESC LIMIT 5;
SELECT * FROM v_monthly_revenue ORDER BY month;

-- ---- clean up the test records (payment is removed by ON DELETE CASCADE)
DELETE FROM sessions    WHERE session_id    = @sid;
DELETE FROM maintenance WHERE maintenance_id = @mid;
