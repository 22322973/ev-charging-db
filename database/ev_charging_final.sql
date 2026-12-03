-- =====================================================
-- EV Charging Management System - FINAL SCHEMA (MySQL 8.0.16+)
-- CMPE344 term project. 9 tables, 7 triggers, 2 functions,
-- 4 procedures, 3 views.
-- Run order: this file -> person2_import_and_data.sql -> ev_charging_tests.sql
-- NOTE: no sample data here. Roles are seeded at the bottom of the tables.
-- =====================================================

DROP DATABASE IF EXISTS ev_charging;
CREATE DATABASE ev_charging CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE ev_charging;

-- =====================================================
-- TABLES
-- =====================================================

CREATE TABLE roles (
    role_id   INT AUTO_INCREMENT PRIMARY KEY,
    role_name VARCHAR(30) NOT NULL UNIQUE          -- admin, employee, technician, customer
) ENGINE=InnoDB;

CREATE TABLE garages (
    garage_id INT AUTO_INCREMENT PRIMARY KEY,
    name      VARCHAR(100) NOT NULL,
    city      VARCHAR(60)  DEFAULT 'Trondheim',
    address   VARCHAR(150)
) ENGINE=InnoDB;

CREATE TABLE tariffs (
    tariff_id     INT AUTO_INCREMENT PRIMARY KEY,
    name          VARCHAR(50)  NOT NULL,
    price_per_kwh DECIMAL(6,3) NOT NULL,
    valid_from    DATE         NOT NULL,
    CONSTRAINT chk_tariff_price CHECK (price_per_kwh >= 0)
) ENGINE=InnoDB;

CREATE TABLE users (
    user_id       INT AUTO_INCREMENT PRIMARY KEY,
    role_id       INT          NOT NULL,
    garage_id     INT          NULL,                 -- NULL for staff accounts
    username      VARCHAR(50)  NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    name          VARCHAR(100) NOT NULL,
    email         VARCHAR(120) UNIQUE,
    user_type     VARCHAR(20)  NULL,                 -- Private / Shared, customers only
    is_active     TINYINT(1)   NOT NULL DEFAULT 1,
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_users_role   FOREIGN KEY (role_id)   REFERENCES roles(role_id),
    CONSTRAINT fk_users_garage FOREIGN KEY (garage_id) REFERENCES garages(garage_id),
    CONSTRAINT chk_user_type   CHECK (user_type IS NULL OR user_type IN ('Private','Shared'))
) ENGINE=InnoDB;

CREATE TABLE chargers (
    charger_id   INT AUTO_INCREMENT PRIMARY KEY,
    garage_id    INT          NOT NULL,
    charger_type VARCHAR(20)  NOT NULL,
    power_kw     DECIMAL(5,1) NOT NULL,
    status       VARCHAR(20)  NOT NULL DEFAULT 'available',
    CONSTRAINT fk_chargers_garage FOREIGN KEY (garage_id)
        REFERENCES garages(garage_id) ON DELETE CASCADE,
    CONSTRAINT chk_charger_type   CHECK (charger_type IN ('Type2','CCS','CHAdeMO')),
    CONSTRAINT chk_charger_power  CHECK (power_kw > 0),
    CONSTRAINT chk_charger_status CHECK (status IN ('available','in_use','maintenance','offline'))
) ENGINE=InnoDB;

CREATE TABLE vehicles (
    vehicle_id   INT AUTO_INCREMENT PRIMARY KEY,
    user_id      INT          NOT NULL,
    model        VARCHAR(60)  NOT NULL,
    battery_kwh  DECIMAL(5,1) NOT NULL,
    plate_number VARCHAR(15)  UNIQUE,
    CONSTRAINT fk_vehicles_user FOREIGN KEY (user_id)
        REFERENCES users(user_id) ON DELETE CASCADE,
    CONSTRAINT chk_battery CHECK (battery_kwh > 0)
) ENGINE=InnoDB;

CREATE TABLE sessions (
    session_id     INT AUTO_INCREMENT PRIMARY KEY,
    user_id        INT          NOT NULL,
    charger_id     INT          NOT NULL,
    vehicle_id     INT          NULL,
    tariff_id      INT          NULL,                -- set by trigger
    start_time     DATETIME     NOT NULL,
    end_time       DATETIME     NOT NULL,
    energy_kwh     DECIMAL(8,2) NOT NULL,
    duration_hours DECIMAL(8,2) NULL,                -- set by trigger
    cost           DECIMAL(10,2) NULL,               -- set by trigger
    CONSTRAINT fk_sessions_user    FOREIGN KEY (user_id)    REFERENCES users(user_id),
    CONSTRAINT fk_sessions_charger FOREIGN KEY (charger_id) REFERENCES chargers(charger_id),
    CONSTRAINT fk_sessions_vehicle FOREIGN KEY (vehicle_id) REFERENCES vehicles(vehicle_id),
    CONSTRAINT fk_sessions_tariff  FOREIGN KEY (tariff_id)  REFERENCES tariffs(tariff_id),
    CONSTRAINT chk_times  CHECK (end_time > start_time),
    CONSTRAINT chk_energy CHECK (energy_kwh >= 0),
    INDEX idx_sessions_start (start_time)
) ENGINE=InnoDB;

CREATE TABLE payments (
    payment_id INT AUTO_INCREMENT PRIMARY KEY,
    session_id INT           NOT NULL UNIQUE,
    amount     DECIMAL(10,2) NOT NULL,
    method     VARCHAR(20)   NULL,
    status     VARCHAR(10)   NOT NULL DEFAULT 'paid',
    paid_at    DATETIME      NULL,
    CONSTRAINT fk_payments_session FOREIGN KEY (session_id)
        REFERENCES sessions(session_id) ON DELETE CASCADE,
    CONSTRAINT chk_pay_method CHECK (method IS NULL OR method IN ('card','app','invoice')),
    CONSTRAINT chk_pay_status CHECK (status IN ('paid','pending','failed'))
) ENGINE=InnoDB;

CREATE TABLE maintenance (
    maintenance_id INT AUTO_INCREMENT PRIMARY KEY,
    charger_id     INT          NOT NULL,
    issue          VARCHAR(200) NOT NULL,
    reported_on    DATE         NOT NULL,
    resolved_on    DATE         NULL,
    cost           DECIMAL(10,2) NULL,
    CONSTRAINT fk_maint_charger FOREIGN KEY (charger_id)
        REFERENCES chargers(charger_id) ON DELETE CASCADE,
    CONSTRAINT chk_resolved CHECK (resolved_on IS NULL OR resolved_on >= reported_on)
) ENGINE=InnoDB;

INSERT INTO roles (role_name) VALUES ('admin'), ('employee'), ('technician'), ('customer');

-- =====================================================
-- STORED PROGRAMS
-- (mysql client / Workbench: keep the DELIMITER lines. In phpMyAdmin set the
--  delimiter box to $$ and remove the DELIMITER lines.)
-- =====================================================
DELIMITER $$

-- ---------- TRIGGERS ----------

-- T1: sessions BEFORE INSERT -> duration, tariff and cost
CREATE TRIGGER trg_sessions_bi
BEFORE INSERT ON sessions
FOR EACH ROW
BEGIN
    DECLARE v_price DECIMAL(6,3) DEFAULT 0;
    DECLARE v_tid   INT DEFAULT NULL;

    SET NEW.duration_hours = ROUND(TIMESTAMPDIFF(SECOND, NEW.start_time, NEW.end_time) / 3600, 2);

    SELECT tariff_id, price_per_kwh INTO v_tid, v_price
    FROM tariffs
    WHERE valid_from <= DATE(NEW.start_time)
    ORDER BY valid_from DESC
    LIMIT 1;

    SET NEW.tariff_id = v_tid;
    SET NEW.cost = ROUND(NEW.energy_kwh * IFNULL(v_price, 0), 2);
END$$

-- T2: sessions BEFORE INSERT -> refuse chargers that are in maintenance/offline
CREATE TRIGGER trg_sessions_bi_check_charger
BEFORE INSERT ON sessions
FOR EACH ROW
BEGIN
    DECLARE v_status VARCHAR(20);

    SELECT status INTO v_status FROM chargers WHERE charger_id = NEW.charger_id;

    IF v_status IN ('maintenance', 'offline') THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Charger is not available for new sessions';
    END IF;
END$$

-- T3: sessions BEFORE UPDATE -> recalculate duration, tariff and cost
CREATE TRIGGER trg_sessions_bu
BEFORE UPDATE ON sessions
FOR EACH ROW
BEGIN
    DECLARE v_price DECIMAL(6,3) DEFAULT 0;
    DECLARE v_tid   INT DEFAULT NULL;

    SET NEW.duration_hours = ROUND(TIMESTAMPDIFF(SECOND, NEW.start_time, NEW.end_time) / 3600, 2);

    SELECT tariff_id, price_per_kwh INTO v_tid, v_price
    FROM tariffs
    WHERE valid_from <= DATE(NEW.start_time)
    ORDER BY valid_from DESC
    LIMIT 1;

    SET NEW.tariff_id = v_tid;
    SET NEW.cost = ROUND(NEW.energy_kwh * IFNULL(v_price, 0), 2);
END$$

-- T4: sessions AFTER INSERT -> create a pending payment
-- (bulk imports can switch this off with: SET @skip_payment_trigger = 1;)
CREATE TRIGGER trg_sessions_ai_payment
AFTER INSERT ON sessions
FOR EACH ROW
BEGIN
    IF IFNULL(@skip_payment_trigger, 0) = 0 THEN
        INSERT INTO payments (session_id, amount, method, status, paid_at)
        VALUES (NEW.session_id, NEW.cost, NULL, 'pending', NULL);
    END IF;
END$$

-- T5: sessions AFTER UPDATE -> keep pending payment amount in sync with cost
CREATE TRIGGER trg_sessions_au_payment
AFTER UPDATE ON sessions
FOR EACH ROW
BEGIN
    IF NEW.cost <> OLD.cost THEN
        UPDATE payments SET amount = NEW.cost
        WHERE session_id = NEW.session_id AND status = 'pending';
    END IF;
END$$

-- T6: maintenance AFTER INSERT -> open issue puts the charger in maintenance
CREATE TRIGGER trg_maintenance_ai
AFTER INSERT ON maintenance
FOR EACH ROW
BEGIN
    IF NEW.resolved_on IS NULL THEN
        UPDATE chargers SET status = 'maintenance' WHERE charger_id = NEW.charger_id;
    END IF;
END$$

-- T7: maintenance AFTER UPDATE -> when the last open issue is resolved,
--     the charger becomes available again
CREATE TRIGGER trg_maintenance_au
AFTER UPDATE ON maintenance
FOR EACH ROW
BEGIN
    IF NEW.resolved_on IS NOT NULL AND OLD.resolved_on IS NULL THEN
        IF (SELECT COUNT(*) FROM maintenance
            WHERE charger_id = NEW.charger_id AND resolved_on IS NULL) = 0 THEN
            UPDATE chargers SET status = 'available' WHERE charger_id = NEW.charger_id;
        END IF;
    END IF;
END$$

-- ---------- FUNCTIONS ----------

-- F1: total energy a user has charged
CREATE FUNCTION fn_user_total_kwh(p_user_id INT)
RETURNS DECIMAL(10,2)
READS SQL DATA
BEGIN
    DECLARE v_total DECIMAL(10,2);
    SELECT IFNULL(SUM(energy_kwh), 0) INTO v_total
    FROM sessions WHERE user_id = p_user_id;
    RETURN v_total;
END$$

-- F2: revenue of one garage in one year
CREATE FUNCTION fn_garage_revenue(p_garage_id INT, p_year INT)
RETURNS DECIMAL(12,2)
READS SQL DATA
BEGIN
    DECLARE v_rev DECIMAL(12,2);
    SELECT IFNULL(SUM(s.cost), 0) INTO v_rev
    FROM sessions s
    JOIN chargers c ON c.charger_id = s.charger_id
    WHERE c.garage_id = p_garage_id AND YEAR(s.start_time) = p_year;
    RETURN v_rev;
END$$

-- ---------- PROCEDURES ----------

-- P1: validated session registration (used by the GUI)
CREATE PROCEDURE sp_register_session(
    IN  p_user_id    INT,
    IN  p_charger_id INT,
    IN  p_vehicle_id INT,
    IN  p_start      DATETIME,
    IN  p_end        DATETIME,
    IN  p_kwh        DECIMAL(8,2),
    OUT p_session_id INT)
BEGIN
    IF NOT EXISTS (SELECT 1 FROM users WHERE user_id = p_user_id AND is_active = 1) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'User not found or inactive';
    END IF;

    IF p_vehicle_id IS NOT NULL AND NOT EXISTS
       (SELECT 1 FROM vehicles WHERE vehicle_id = p_vehicle_id AND user_id = p_user_id) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Vehicle does not belong to this user';
    END IF;

    IF p_end <= p_start THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'End time must be after start time';
    END IF;

    INSERT INTO sessions (user_id, charger_id, vehicle_id, start_time, end_time, energy_kwh)
    VALUES (p_user_id, p_charger_id, p_vehicle_id, p_start, p_end, p_kwh);

    SET p_session_id = LAST_INSERT_ID();
END$$

-- P2: pay a session
CREATE PROCEDURE sp_pay_session(IN p_session_id INT, IN p_method VARCHAR(20))
BEGIN
    IF NOT EXISTS (SELECT 1 FROM payments WHERE session_id = p_session_id) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No payment found for this session';
    END IF;

    UPDATE payments
    SET method = p_method, status = 'paid', paid_at = NOW()
    WHERE session_id = p_session_id;
END$$

-- P3: monthly revenue report per garage (dashboard)
CREATE PROCEDURE sp_monthly_revenue(IN p_year INT, IN p_month INT)
BEGIN
    SELECT g.name AS garage,
           COUNT(s.session_id)         AS sessions,
           ROUND(SUM(s.energy_kwh), 2) AS kwh,
           ROUND(SUM(s.cost), 2)       AS revenue
    FROM sessions s
    JOIN chargers c ON c.charger_id = s.charger_id
    JOIN garages  g ON g.garage_id  = c.garage_id
    WHERE YEAR(s.start_time) = p_year AND MONTH(s.start_time) = p_month
    GROUP BY g.garage_id, g.name
    ORDER BY revenue DESC;
END$$

-- P4: close a maintenance record (trigger T7 frees the charger)
CREATE PROCEDURE sp_close_maintenance(IN p_maintenance_id INT, IN p_cost DECIMAL(10,2))
BEGIN
    UPDATE maintenance
    SET resolved_on = CURDATE(), cost = p_cost
    WHERE maintenance_id = p_maintenance_id AND resolved_on IS NULL;

    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Maintenance record not found or already closed';
    END IF;
END$$

DELIMITER ;

-- =====================================================
-- VIEWS (for the GUI)
-- =====================================================
CREATE VIEW v_session_details AS
SELECT s.session_id, u.user_id, u.name AS user_name, u.user_type,
       g.name AS garage, c.charger_id, c.charger_type,
       s.start_time, s.end_time, s.duration_hours, s.energy_kwh,
       t.name AS tariff, t.price_per_kwh, s.cost,
       p.status AS payment_status
FROM sessions s
JOIN users u    ON u.user_id    = s.user_id
JOIN chargers c ON c.charger_id = s.charger_id
JOIN garages g  ON g.garage_id  = c.garage_id
LEFT JOIN tariffs  t ON t.tariff_id  = s.tariff_id
LEFT JOIN payments p ON p.session_id = s.session_id;

CREATE VIEW v_charger_status AS
SELECT c.charger_id, g.name AS garage, c.charger_type, c.power_kw, c.status,
       (SELECT COUNT(*) FROM sessions s WHERE s.charger_id = c.charger_id) AS total_sessions,
       (SELECT COUNT(*) FROM maintenance m
         WHERE m.charger_id = c.charger_id AND m.resolved_on IS NULL)      AS open_issues
FROM chargers c JOIN garages g ON g.garage_id = c.garage_id;

CREATE VIEW v_monthly_revenue AS
SELECT DATE_FORMAT(start_time, '%Y-%m') AS month,
       COUNT(*)                         AS sessions,
       ROUND(SUM(energy_kwh), 2)        AS kwh,
       ROUND(SUM(cost), 2)              AS revenue
FROM sessions
GROUP BY DATE_FORMAT(start_time, '%Y-%m');
