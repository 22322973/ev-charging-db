# Live application report evidence

These rows were read from MySQL 8.4.13 on the synthetic local dataset. The statements are the same ones executed by the Flask reports screen.

## Monthly charging activity

Compare billed charges, energy and session volume by charging month.

Application screen `/reports?report=monthly`.

```sql
SELECT month, sessions, kwh AS energy_kwh, revenue AS billed FROM v_monthly_revenue ORDER BY month DESC
```

| month | sessions | energy_kwh | billed |
| --- | --- | --- | --- |
| 2026-12 | 4 | 135.80 | 46.18 |
| 2026-11 | 4 | 114.00 | 38.76 |
| 2026-10 | 2 | 54.20 | 18.43 |
| 2026-09 | 2 | 73.60 | 25.02 |
| 2026-08 | 1 | 44.80 | 15.23 |
| 2026-07 | 1 | 24.00 | 8.16 |

## Energy and revenue by garage

Compare throughput, average charging duration and billed totals across sites.

Application screen `/reports?report=garage-energy`.

```sql
SELECT g.name AS garage, COUNT(s.session_id) AS sessions,
                  COALESCE(SUM(s.energy_kwh), 0) AS energy_kwh,
                  ROUND(AVG(s.duration_hours), 2) AS mean_hours,
                  COALESCE(SUM(s.cost), 0) AS billed
           FROM garages g LEFT JOIN chargers c ON c.garage_id = g.garage_id
           LEFT JOIN sessions s ON s.charger_id = c.charger_id
           GROUP BY g.garage_id, g.name ORDER BY energy_kwh DESC, g.name
```

| garage | sessions | energy_kwh | mean_hours | billed |
| --- | --- | --- | --- | --- |
| Central Exchange | 5 | 212.00 | 2.05 | 72.08 |
| North Terminal | 6 | 163.00 | 1.58 | 55.43 |
| Coastal Garage | 3 | 71.40 | 1.83 | 24.27 |

## Charger utilization

Rank charge points by recorded charging hours and session volume.

Application screen `/reports?report=charger-usage`.

```sql
SELECT c.charger_id, g.name AS garage, c.status, COUNT(s.session_id) AS sessions,
                  COALESCE(SUM(s.duration_hours), 0) AS recorded_hours
           FROM chargers c JOIN garages g ON g.garage_id = c.garage_id
           LEFT JOIN sessions s ON s.charger_id = c.charger_id
           GROUP BY c.charger_id, g.name, c.status
           ORDER BY recorded_hours DESC, sessions DESC, c.charger_id LIMIT 100
```

| charger_id | garage | status | sessions | recorded_hours |
| --- | --- | --- | --- | --- |
| 4 | Central Exchange | available | 4 | 8.25 |
| 1 | North Terminal | available | 4 | 5.75 |
| 6 | Coastal Garage | available | 3 | 5.50 |
| 2 | North Terminal | available | 2 | 3.75 |
| 5 | Central Exchange | maintenance | 1 | 2.00 |
| 3 | North Terminal | in_use | 0 | 0.00 |
| 7 | Coastal Garage | offline | 0 | 0.00 |

## Average duration by charger type

Compare typical charging time for different connector types.

Application screen `/reports?report=duration`.

```sql
SELECT c.charger_type, COUNT(*) AS sessions, ROUND(AVG(s.duration_hours), 2) AS mean_hours
           FROM sessions s JOIN chargers c ON c.charger_id = s.charger_id
           GROUP BY c.charger_type ORDER BY mean_hours DESC, c.charger_type
```

| charger_type | sessions | mean_hours |
| --- | --- | --- |
| CHAdeMO | 1 | 2.00 |
| Type2 | 5 | 1.85 |
| CCS | 8 | 1.75 |

## Highest-energy customers

Rank up to 100 customers above the average customer energy total.

Application screen `/reports?report=customers`.

```sql
SELECT u.user_id, u.name AS customer, COUNT(*) AS sessions, SUM(s.energy_kwh) AS energy_kwh
           FROM sessions s JOIN users u ON u.user_id = s.user_id
           JOIN roles r ON r.role_id = u.role_id AND r.role_name = 'customer'
           GROUP BY u.user_id, u.name
           HAVING SUM(s.energy_kwh) > (SELECT AVG(t.energy) FROM (
               SELECT SUM(s2.energy_kwh) AS energy FROM sessions s2
               JOIN users u2 ON u2.user_id = s2.user_id
               JOIN roles r2 ON r2.role_id = u2.role_id AND r2.role_name = 'customer'
               GROUP BY s2.user_id
           ) t)
           ORDER BY energy_kwh DESC, u.user_id LIMIT 100
```

| user_id | customer | sessions | energy_kwh |
| --- | --- | --- | --- |
| 5 | Demo Customer Two | 7 | 243.80 |

## Payments and outstanding balances

Distinguish collected payments from pending or failed records.

Application screen `/reports?report=payments`.

```sql
SELECT status, COUNT(*) AS records, SUM(amount) AS total_amount,
                  SUM(CASE WHEN status <> 'paid' THEN amount ELSE 0 END) AS outstanding
           FROM payments GROUP BY status ORDER BY status
```

| status | records | total_amount | outstanding |
| --- | --- | --- | --- |
| paid | 10 | 116.01 | 0.00 |
| pending | 4 | 35.77 | 35.77 |

## Maintenance cost by garage

Compare recorded costs and open work orders by site.

Application screen `/reports?report=maintenance`.

```sql
SELECT g.name AS garage, COUNT(m.maintenance_id) AS work_orders,
                  COUNT(CASE WHEN m.maintenance_id IS NOT NULL AND m.resolved_on IS NULL THEN 1 END) AS open_issues,
                  COALESCE(SUM(m.cost), 0) AS recorded_cost
           FROM garages g LEFT JOIN chargers c ON c.garage_id = g.garage_id
           LEFT JOIN maintenance m ON m.charger_id = c.charger_id
           GROUP BY g.garage_id, g.name ORDER BY recorded_cost DESC, g.name
```

| garage | work_orders | open_issues | recorded_cost |
| --- | --- | --- | --- |
| Coastal Garage | 1 | 0 | 95.00 |
| North Terminal | 1 | 0 | 62.50 |
| Central Exchange | 1 | 1 | 0.00 |

## Peak charging hours

Identify the clock hours with the most session starts.

Application screen `/reports?report=peaks`.

```sql
SELECT HOUR(start_time) AS hour_of_day, COUNT(*) AS sessions,
                  ROUND(AVG(energy_kwh), 2) AS mean_kwh
           FROM sessions GROUP BY HOUR(start_time) ORDER BY sessions DESC, hour_of_day
```

| hour_of_day | sessions | mean_kwh |
| --- | --- | --- |
| 9 | 3 | 41.93 |
| 8 | 2 | 46.20 |
| 12 | 2 | 15.90 |
| 15 | 2 | 25.20 |
| 11 | 1 | 32.70 |
| 13 | 1 | 19.50 |
| 14 | 1 | 28.00 |
| 16 | 1 | 39.60 |
| 17 | 1 | 26.20 |

## Charger status distribution

Track the current availability and service status of the charge points.

Application screen `/reports?report=status`.

```sql
SELECT status, COUNT(*) AS chargers FROM v_charger_status GROUP BY status ORDER BY chargers DESC, status
```

| status | chargers |
| --- | --- |
| available | 4 |
| in_use | 1 |
| maintenance | 1 |
| offline | 1 |

## Collections by payment month

Track paid amounts by payment date independently of the session date.

Application screen `/reports?report=collected`.

```sql
SELECT LEFT(paid_at, 7) AS month, COUNT(*) AS payments, SUM(amount) AS collected
           FROM payments WHERE status = 'paid' AND paid_at IS NOT NULL
           GROUP BY LEFT(paid_at, 7) ORDER BY month DESC
```

| month | payments | collected |
| --- | --- | --- |
| 2026-12 | 1 | 15.03 |
| 2026-11 | 3 | 34.14 |
| 2026-10 | 2 | 18.43 |
| 2026-09 | 2 | 25.02 |
| 2026-08 | 1 | 15.23 |
| 2026-07 | 1 | 8.16 |

## Monthly revenue procedure

Aggregate the selected charging month by garage.

Application screen `/reports?report=monthly-procedure&year=2026&month=7`.

```sql
CALL sp_monthly_revenue(2026, 7);
```

| garage | sessions | kwh | revenue |
| --- | --- | --- | --- |
| North Terminal | 1 | 24.00 | 8.16 |
