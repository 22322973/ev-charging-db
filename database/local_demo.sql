-- Synthetic demonstration fixtures. scripts/local_db.py injects individual,
-- randomly generated Werkzeug hashes and runs this on its new local schema.
START TRANSACTION;

INSERT INTO garages (name, city, address) VALUES
    ('North Terminal', 'Nicosia', '12 Terminal Avenue'),
    ('Central Exchange', 'Nicosia', '40 Exchange Road'),
    ('Coastal Garage', 'Kyrenia', '7 Coastal Road');

INSERT INTO tariffs (name, price_per_kwh, valid_from) VALUES
    ('Standard', 0.280, '2020-01-01'),
    ('Standard 2026', 0.340, '2026-01-01');

INSERT INTO users (role_id, garage_id, username, password_hash, name, email, user_type) VALUES
    /* DEMO_USERS */;

INSERT INTO chargers (garage_id, charger_type, power_kw, status) VALUES
    (1, 'CCS', 150, 'available'),
    (1, 'Type2', 22, 'available'),
    (1, 'Type2', 11, 'in_use'),
    (2, 'CCS', 100, 'available'),
    (2, 'CHAdeMO', 50, 'available'),
    (3, 'Type2', 22, 'available'),
    (3, 'CCS', 75, 'offline');

SET @customer_one = (SELECT user_id FROM users WHERE username = 'demo_customer');
SET @customer_two = (SELECT user_id FROM users WHERE username = 'demo_customer2');

INSERT INTO vehicles (user_id, model, battery_kwh, plate_number) VALUES
    (@customer_one, 'Nissan Leaf', 40, 'DEMO-001'),
    (@customer_one, 'Renault Megane E-Tech', 60, 'DEMO-002'),
    (@customer_two, 'Hyundai Ioniq 5', 77.4, 'DEMO-003');

SET @month = CAST(DATE_FORMAT(CURDATE(), '%Y-%m-01') AS DATE);
SET @m1 = DATE_SUB(@month, INTERVAL 1 MONTH);
SET @m2 = DATE_SUB(@month, INTERVAL 2 MONTH);
SET @m3 = DATE_SUB(@month, INTERVAL 3 MONTH);
SET @m4 = DATE_SUB(@month, INTERVAL 4 MONTH);
SET @m5 = DATE_SUB(@month, INTERVAL 5 MONTH);

INSERT INTO sessions (user_id, charger_id, vehicle_id, start_time, end_time, energy_kwh) VALUES
    (@customer_one, 1, 1, TIMESTAMP(@m5, '09:00:00'), TIMESTAMP(@m5, '10:00:00'), 24.00),
    (@customer_two, 4, 3, TIMESTAMP(@m4, '09:00:00'), TIMESTAMP(@m4, '11:30:00'), 44.80),
    (@customer_one, 6, 2, TIMESTAMP(@m3, '16:00:00'), TIMESTAMP(@m3, '19:00:00'), 39.60),
    (@customer_two, 5, 3, TIMESTAMP(@m3, '15:00:00'), TIMESTAMP(@m3, '17:00:00'), 34.00),
    (@customer_one, 1, 1, TIMESTAMP(@m2, '17:00:00'), TIMESTAMP(@m2, '18:30:00'), 26.20),
    (@customer_two, 4, 3, TIMESTAMP(@m2, '14:00:00'), TIMESTAMP(@m2, '15:00:00'), 28.00),
    (@customer_one, 2, 1, TIMESTAMP(@m1, '13:00:00'), TIMESTAMP(@m1, '15:45:00'), 19.50),
    (@customer_one, 1, 2, TIMESTAMP(@m1, '11:30:00'), TIMESTAMP(@m1, '13:00:00'), 32.70),
    (@customer_two, 4, 3, TIMESTAMP(@m1, '08:00:00'), TIMESTAMP(@m1, '10:00:00'), 48.20),
    (@customer_two, 6, 3, TIMESTAMP(@m1, '12:00:00'), TIMESTAMP(@m1, '13:00:00'), 13.60),
    (@customer_one, 1, 2, TIMESTAMP(@month, '08:00:00'), TIMESTAMP(@month, '09:45:00'), 44.20),
    (@customer_two, 4, 3, TIMESTAMP(@month, '09:00:00'), TIMESTAMP(@month, '11:45:00'), 57.00),
    (@customer_one, 2, 1, TIMESTAMP(@month, '15:30:00'), TIMESTAMP(@month, '16:30:00'), 16.40),
    (@customer_two, 6, 3, TIMESTAMP(@month, '12:00:00'), TIMESTAMP(@month, '13:30:00'), 18.20);

CALL sp_pay_session(1, 'card');
CALL sp_pay_session(2, 'app');
CALL sp_pay_session(3, 'invoice');
CALL sp_pay_session(4, 'card');
CALL sp_pay_session(5, 'app');
CALL sp_pay_session(6, 'card');
CALL sp_pay_session(7, 'invoice');
CALL sp_pay_session(8, 'card');
CALL sp_pay_session(9, 'app');
CALL sp_pay_session(11, 'invoice');

-- The sample has no incoming payment event stream. Place the synthetic
-- recorded payments on their session dates so monthly reports show history.
UPDATE payments p JOIN sessions s ON s.session_id = p.session_id
SET p.paid_at = s.end_time WHERE p.status = 'paid';

INSERT INTO maintenance (charger_id, issue, reported_on, resolved_on, cost) VALUES
    (5, 'Connector inspection', DATE_SUB(CURDATE(), INTERVAL 6 DAY), NULL, NULL),
    (2, 'Cable sleeve replacement', DATE_SUB(CURDATE(), INTERVAL 28 DAY), DATE_SUB(CURDATE(), INTERVAL 24 DAY), 62.50),
    (6, 'Preventive meter calibration', DATE_SUB(CURDATE(), INTERVAL 12 DAY), DATE_SUB(CURDATE(), INTERVAL 10 DAY), 95.00);

COMMIT;
