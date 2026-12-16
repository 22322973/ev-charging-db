-- Apply once to a backup or isolated staging copy with writes suspended.
-- Uses the schema explicitly selected by the migration operator.
-- No historical rows are rewritten. Existing overlaps may reflect the
-- original import's synthetic charger assignment.

ALTER TABLE sessions ADD INDEX idx_sessions_charger_interval (charger_id, start_time, end_time);
ALTER TABLE maintenance ADD CONSTRAINT chk_maintenance_cost CHECK (cost >= 0);
ALTER TABLE payments ADD CONSTRAINT chk_payment_amount CHECK (amount >= 0);
ALTER TABLE users ADD CONSTRAINT chk_user_active CHECK (is_active IN (0, 1));

DROP TRIGGER trg_sessions_bi_check_charger;
DROP TRIGGER trg_sessions_bi;
DROP TRIGGER trg_sessions_bu;
DROP TRIGGER trg_sessions_au_payment;
DROP TRIGGER trg_maintenance_au;
DROP PROCEDURE sp_pay_session;
DROP PROCEDURE sp_close_maintenance;

DELIMITER $$

CREATE TRIGGER trg_sessions_bi_check_charger BEFORE INSERT ON sessions
FOR EACH ROW
BEGIN
    DECLARE v_active TINYINT DEFAULT NULL;
    DECLARE v_owner INT DEFAULT NULL;
    DECLARE v_status VARCHAR(20) DEFAULT NULL;
    DECLARE v_overlap INT DEFAULT NULL;

    SELECT is_active INTO v_active FROM users WHERE user_id = NEW.user_id FOR SHARE;
    IF v_active IS NULL OR v_active <> 1 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'User not found or inactive';
    END IF;

    -- The charger is the lock shared by every registration for this resource.
    SELECT status INTO v_status FROM chargers WHERE charger_id = NEW.charger_id FOR UPDATE;
    IF v_status IS NULL OR v_status <> 'available' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Charger is not available for new sessions';
    END IF;

    IF NEW.vehicle_id IS NOT NULL THEN
        SELECT user_id INTO v_owner FROM vehicles WHERE vehicle_id = NEW.vehicle_id FOR SHARE;
        IF v_owner IS NULL OR v_owner <> NEW.user_id THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Vehicle does not belong to this user';
        END IF;
    END IF;

    SELECT session_id INTO v_overlap
    FROM sessions
    WHERE charger_id = NEW.charger_id AND start_time < NEW.end_time AND end_time > NEW.start_time
    LIMIT 1 FOR SHARE;
    IF v_overlap IS NOT NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Session overlaps an existing session for this charger';
    END IF;
END$$

CREATE TRIGGER trg_sessions_bi BEFORE INSERT ON sessions
FOR EACH ROW FOLLOWS trg_sessions_bi_check_charger
BEGIN
    DECLARE v_price DECIMAL(6,3) DEFAULT NULL;
    DECLARE v_tid INT DEFAULT NULL;

    IF NEW.end_time <= NEW.start_time OR NEW.energy_kwh < 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Session requires positive duration and nonnegative energy';
    END IF;

    SELECT tariff_id, price_per_kwh INTO v_tid, v_price
    FROM tariffs WHERE valid_from <= DATE(NEW.start_time)
    ORDER BY valid_from DESC, tariff_id DESC
    LIMIT 1 FOR SHARE;
    IF v_tid IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No tariff is effective for this session';
    END IF;

    SET NEW.tariff_id = v_tid;
    SET NEW.duration_hours = ROUND(TIMESTAMPDIFF(SECOND, NEW.start_time, NEW.end_time) / 3600, 2);
    SET NEW.cost = ROUND(NEW.energy_kwh * v_price, 2);
END$$

CREATE TRIGGER trg_sessions_bu BEFORE UPDATE ON sessions
FOR EACH ROW
BEGIN
    DECLARE v_status VARCHAR(10) DEFAULT NULL;
    DECLARE v_price DECIMAL(6,3) DEFAULT NULL;

    IF NEW.session_id <> OLD.session_id OR NEW.user_id <> OLD.user_id
       OR NEW.charger_id <> OLD.charger_id OR NOT (NEW.vehicle_id <=> OLD.vehicle_id)
       OR NEW.start_time <> OLD.start_time OR NEW.end_time <> OLD.end_time
       OR NOT (NEW.tariff_id <=> OLD.tariff_id) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Session ownership, timing and tariff are historical';
    END IF;

    SET NEW.cost = OLD.cost;
    SET NEW.duration_hours = OLD.duration_hours;
    IF NEW.energy_kwh <> OLD.energy_kwh THEN
        SELECT status INTO v_status FROM payments WHERE session_id = OLD.session_id FOR UPDATE;
        IF v_status IS NULL OR v_status = 'paid' THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only sessions with an unpaid payment can be corrected';
        END IF;
        SELECT price_per_kwh INTO v_price FROM tariffs WHERE tariff_id = OLD.tariff_id FOR SHARE;
        IF v_price IS NULL THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Session does not have a historical tariff';
        END IF;
        SET NEW.cost = ROUND(NEW.energy_kwh * v_price, 2);
    END IF;
END$$

CREATE TRIGGER trg_sessions_au_payment AFTER UPDATE ON sessions
FOR EACH ROW
BEGIN
    IF NOT (NEW.cost <=> OLD.cost) THEN
        UPDATE payments SET amount = NEW.cost
        WHERE session_id = NEW.session_id AND status IN ('pending', 'failed');
    END IF;
END$$

CREATE TRIGGER trg_tariffs_bu_guard BEFORE UPDATE ON tariffs
FOR EACH ROW
BEGIN
    DECLARE v_session INT DEFAULT NULL;

    IF NEW.price_per_kwh <> OLD.price_per_kwh OR NEW.valid_from <> OLD.valid_from THEN
        SELECT session_id INTO v_session FROM sessions WHERE tariff_id = OLD.tariff_id LIMIT 1 FOR SHARE;
        IF v_session IS NOT NULL THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'A referenced tariff keeps its historical terms';
        END IF;
    END IF;
END$$

CREATE PROCEDURE sp_pay_session(IN p_session_id INT, IN p_method VARCHAR(20))
BEGIN
    DECLARE v_cost DECIMAL(10,2) DEFAULT NULL;
    DECLARE v_amount DECIMAL(10,2) DEFAULT NULL;
    DECLARE v_status VARCHAR(10) DEFAULT NULL;

    IF p_method IS NULL OR p_method NOT IN ('card', 'app', 'invoice') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Select a valid payment method';
    END IF;
    SELECT cost INTO v_cost FROM sessions WHERE session_id = p_session_id FOR UPDATE;
    SELECT amount, status INTO v_amount, v_status FROM payments WHERE session_id = p_session_id FOR UPDATE;
    IF v_status IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No payment found for this session';
    END IF;
    IF v_status = 'paid' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Session payment is already recorded';
    END IF;
    IF v_cost IS NULL OR v_amount <> v_cost OR v_amount < 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Payment amount does not match the session cost';
    END IF;

    UPDATE payments SET method = p_method, status = 'paid', paid_at = NOW()
    WHERE session_id = p_session_id;
END$$

CREATE TRIGGER trg_maintenance_bu_guard BEFORE UPDATE ON maintenance
FOR EACH ROW
BEGIN
    IF NEW.maintenance_id <> OLD.maintenance_id OR NEW.charger_id <> OLD.charger_id THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Maintenance charger and identity cannot be changed';
    END IF;
    IF OLD.resolved_on IS NOT NULL AND
       (NOT (NEW.resolved_on <=> OLD.resolved_on) OR NEW.reported_on <> OLD.reported_on
        OR NEW.issue <> OLD.issue OR NOT (NEW.cost <=> OLD.cost)) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Closed maintenance is historical';
    END IF;
END$$

CREATE TRIGGER trg_maintenance_au AFTER UPDATE ON maintenance
FOR EACH ROW
BEGIN
    DECLARE v_open INT DEFAULT NULL;

    IF NEW.resolved_on IS NOT NULL AND OLD.resolved_on IS NULL THEN
        SELECT maintenance_id INTO v_open FROM maintenance
        WHERE charger_id = NEW.charger_id AND resolved_on IS NULL
        LIMIT 1 FOR SHARE;
        IF v_open IS NULL THEN
            UPDATE chargers SET status = 'available'
            WHERE charger_id = NEW.charger_id AND status = 'maintenance';
        END IF;
    END IF;
END$$

CREATE PROCEDURE sp_close_maintenance(IN p_maintenance_id INT, IN p_cost DECIMAL(10,2))
BEGIN
    DECLARE v_charger INT DEFAULT NULL;
    DECLARE v_locked INT DEFAULT NULL;

    IF p_cost < 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Maintenance cost must be nonnegative when supplied';
    END IF;
    SELECT charger_id INTO v_charger FROM maintenance WHERE maintenance_id = p_maintenance_id;
    SELECT charger_id INTO v_locked FROM chargers WHERE charger_id = v_charger FOR UPDATE;
    UPDATE maintenance SET resolved_on = CURDATE(), cost = p_cost
    WHERE maintenance_id = p_maintenance_id AND charger_id = v_locked AND resolved_on IS NULL;
    IF ROW_COUNT() <> 1 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Maintenance record not found or already closed';
    END IF;
END$$

DELIMITER ;
