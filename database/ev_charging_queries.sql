-- =====================================================
-- EV Charging Management System - REPORT QUERIES (MySQL 8)
-- 15 management queries against the final schema.
-- Run each query on its own (select it, press Ctrl+Enter) and screenshot
-- the statement together with the result grid.
-- Select your authorized database explicitly before running. The legacy
-- dataset was absent from the source export so previous counts are unverified.
-- =====================================================
-- Q1. Dashboard totals
-- Technique: JOIN, COUNT, SUM, AVG, CASE
SELECT COUNT(*)                                   AS total_sessions,
       ROUND(SUM(s.energy_kwh), 1)                AS total_kwh,
       ROUND(AVG(s.energy_kwh), 2)                AS avg_kwh_per_session,
       ROUND(AVG(s.duration_hours), 2)            AS avg_hours_per_session,
       ROUND(SUM(s.cost), 2)                      AS total_revenue,
       ROUND(SUM(CASE WHEN p.status = 'paid'  THEN p.amount ELSE 0 END), 2) AS collected,
       ROUND(SUM(CASE WHEN p.status <> 'paid' THEN p.amount ELSE 0 END), 2) AS outstanding
FROM sessions s
JOIN payments p ON p.session_id = s.session_id;

-- Q2. Peak charging hours
-- Technique: GROUP BY, ORDER BY, COUNT, AVG
SELECT HOUR(start_time)            AS hour_of_day,
       COUNT(*)                    AS sessions,
       ROUND(AVG(energy_kwh), 2)   AS avg_kwh
FROM sessions
GROUP BY HOUR(start_time)
ORDER BY sessions DESC
LIMIT 10;

-- Q3. Monthly energy and revenue
-- Technique: GROUP BY with date formatting, SUM, COUNT
SELECT DATE_FORMAT(start_time, '%Y-%m') AS month,
       COUNT(*)                         AS sessions,
       ROUND(SUM(energy_kwh), 1)        AS kwh,
       ROUND(SUM(cost), 2)              AS revenue
FROM sessions
GROUP BY DATE_FORMAT(start_time, '%Y-%m')
ORDER BY month;

-- Q4. Top 10 customers by energy consumed
-- Technique: multi-table JOIN, GROUP BY, SUM, ORDER BY, LIMIT
SELECT u.user_id, u.name, u.user_type, g.name AS home_garage,
       COUNT(*)                    AS sessions,
       ROUND(SUM(s.energy_kwh), 1) AS total_kwh
FROM sessions s
JOIN users u   ON u.user_id   = s.user_id
JOIN garages g ON g.garage_id = u.garage_id
GROUP BY u.user_id, u.name, u.user_type, g.name
ORDER BY total_kwh DESC
LIMIT 10;

-- Q5. Charger utilization (busiest chargers)
-- Technique: LEFT JOIN, GROUP BY, SUM, IFNULL
SELECT c.charger_id, g.name AS garage, c.power_kw, c.status,
       COUNT(s.session_id)                         AS sessions,
       ROUND(IFNULL(SUM(s.duration_hours), 0), 1)  AS hours_used,
       ROUND(IFNULL(SUM(s.energy_kwh), 0), 1)      AS kwh
FROM chargers c
JOIN garages g ON g.garage_id = c.garage_id
LEFT JOIN sessions s ON s.charger_id = c.charger_id
GROUP BY c.charger_id, g.name, c.power_kw, c.status
ORDER BY hours_used DESC
LIMIT 10;

-- Q6. Private vs Shared customers
-- Technique: JOIN, GROUP BY, COUNT DISTINCT, AVG, SUM
SELECT u.user_type,
       COUNT(DISTINCT u.user_id)       AS customers,
       COUNT(*)                        AS sessions,
       ROUND(AVG(s.energy_kwh), 2)     AS avg_kwh,
       ROUND(AVG(s.duration_hours), 2) AS avg_hours,
       ROUND(SUM(s.cost), 2)           AS revenue
FROM sessions s
JOIN users u ON u.user_id = s.user_id
GROUP BY u.user_type;

-- Q7. Garages ranked by revenue
-- Technique: 3-table JOIN, GROUP BY, SUM, window function RANK
SELECT g.name AS garage,
       COUNT(s.session_id)   AS sessions,
       ROUND(SUM(s.cost), 2) AS revenue,
       RANK() OVER (ORDER BY SUM(s.cost) DESC) AS revenue_rank
FROM garages g
JOIN chargers c ON c.garage_id = g.garage_id
JOIN sessions s ON s.charger_id = c.charger_id
GROUP BY g.garage_id, g.name
ORDER BY revenue DESC
LIMIT 10;

-- Q8. Customers above the average total consumption
-- Technique: subquery in HAVING, nested subquery, GROUP BY
SELECT u.user_id, u.name, ROUND(SUM(s.energy_kwh), 1) AS total_kwh
FROM users u
JOIN sessions s ON s.user_id = u.user_id
GROUP BY u.user_id, u.name
HAVING SUM(s.energy_kwh) > (SELECT AVG(t.total)
                            FROM (SELECT SUM(energy_kwh) AS total
                                  FROM sessions GROUP BY user_id) t)
ORDER BY total_kwh DESC
LIMIT 10;

-- Q9. Open maintenance issues and how long they have been open
-- Technique: JOIN, WHERE IS NULL, DATEDIFF
SELECT m.maintenance_id, c.charger_id, g.name AS garage, m.issue,
       m.reported_on, DATEDIFF(CURDATE(), m.reported_on) AS days_open
FROM maintenance m
JOIN chargers c ON c.charger_id = m.charger_id
JOIN garages g  ON g.garage_id  = c.garage_id
WHERE m.resolved_on IS NULL
ORDER BY days_open DESC;

-- Q10. Outstanding (unpaid) amounts per garage
-- Technique: 4-table JOIN, WHERE, GROUP BY, SUM
SELECT g.name AS garage,
       COUNT(*)                AS unpaid_sessions,
       ROUND(SUM(p.amount), 2) AS unpaid_amount
FROM payments p
JOIN sessions s ON s.session_id = p.session_id
JOIN chargers c ON c.charger_id = s.charger_id
JOIN garages g  ON g.garage_id  = c.garage_id
WHERE p.status <> 'paid'
GROUP BY g.garage_id, g.name
ORDER BY unpaid_amount DESC
LIMIT 10;

-- Q11. Sessions per weekday
-- Technique: GROUP BY on date functions, COUNT, AVG
SELECT DAYNAME(start_time)         AS weekday,
       COUNT(*)                    AS sessions,
       ROUND(AVG(energy_kwh), 2)   AS avg_kwh
FROM sessions
GROUP BY DAYNAME(start_time), WEEKDAY(start_time)
ORDER BY WEEKDAY(start_time);

-- Q12. Revenue per tariff
-- Technique: JOIN, GROUP BY, SUM, COUNT
SELECT t.name AS tariff, t.price_per_kwh,
       COUNT(*)                   AS sessions,
       ROUND(SUM(s.energy_kwh), 1) AS kwh,
       ROUND(SUM(s.cost), 2)       AS revenue
FROM sessions s
JOIN tariffs t ON t.tariff_id = s.tariff_id
GROUP BY t.tariff_id, t.name, t.price_per_kwh
ORDER BY t.valid_from;

-- Q13. The 10 longest charging sessions
-- Technique: 4-table JOIN, ORDER BY, LIMIT
SELECT s.session_id, u.name AS customer, g.name AS garage,
       s.start_time, s.duration_hours, s.energy_kwh, s.cost
FROM sessions s
JOIN users u    ON u.user_id    = s.user_id
JOIN chargers c ON c.charger_id = s.charger_id
JOIN garages g  ON g.garage_id  = c.garage_id
ORDER BY s.duration_hours DESC
LIMIT 10;

-- Q14. Sessions grouped by length
-- Technique: CASE expression, GROUP BY alias, AVG, SUM
SELECT CASE WHEN duration_hours < 1  THEN '1) under 1 hour'
            WHEN duration_hours < 3  THEN '2) 1-3 hours'
            WHEN duration_hours < 8  THEN '3) 3-8 hours'
            WHEN duration_hours < 12 THEN '4) 8-12 hours'
            ELSE '5) over 12 hours' END       AS duration_band,
       COUNT(*)                               AS sessions,
       ROUND(AVG(energy_kwh), 2)              AS avg_kwh,
       ROUND(SUM(cost), 2)                    AS revenue
FROM sessions
GROUP BY duration_band
ORDER BY duration_band;

-- Q15. Sessions that used more energy than the average of their own garage
-- Technique: correlated subquery, JOIN, ORDER BY, LIMIT
SELECT s.session_id, g.name AS garage, s.energy_kwh,
       (SELECT ROUND(AVG(s2.energy_kwh), 2)
        FROM sessions s2
        JOIN chargers c2 ON c2.charger_id = s2.charger_id
        WHERE c2.garage_id = g.garage_id) AS garage_avg_kwh
FROM sessions s
JOIN chargers c ON c.charger_id = s.charger_id
JOIN garages g  ON g.garage_id  = c.garage_id
WHERE s.energy_kwh > (SELECT AVG(s2.energy_kwh)
                      FROM sessions s2
                      JOIN chargers c2 ON c2.charger_id = s2.charger_id
                      WHERE c2.garage_id = g.garage_id)
ORDER BY s.energy_kwh DESC
LIMIT 10;
