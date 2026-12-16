# Relational model and data dictionary

MySQL 8.4 with InnoDB. The nine relations and ten foreign keys come from the original schema. The separate integrity migration adds checks, an interval index, and stored-program protections.

See the [vector ER diagram](diagrams/er-diagram.svg) and [high-resolution image](diagrams/er-diagram.png).

## Relational model

| Relation | Primary key | Foreign keys | Non-primary unique keys |
| --- | --- | --- | --- |
| `roles` | `role_id` | — | `role_name` |
| `garages` | `garage_id` | — | — |
| `tariffs` | `tariff_id` | — | — |
| `users` | `user_id` | `role_id` → `roles.role_id`, `garage_id` → `garages.garage_id` | `username`, `email` |
| `chargers` | `charger_id` | `garage_id` → `garages.garage_id` | — |
| `vehicles` | `vehicle_id` | `user_id` → `users.user_id` | `plate_number` |
| `sessions` | `session_id` | `user_id` → `users.user_id`, `charger_id` → `chargers.charger_id`, `vehicle_id` → `vehicles.vehicle_id`, `tariff_id` → `tariffs.tariff_id` | — |
| `payments` | `payment_id` | `session_id` → `sessions.session_id` | `session_id` |
| `maintenance` | `maintenance_id` | `charger_id` → `chargers.charger_id` | — |

## Cardinalities and referential actions

Every parent may have zero or more child records, except that a session has at most one payment. The insert trigger creates a pending payment for a new session. Nullable foreign keys allow an account without a home garage and a session without a vehicle or tariff in historical data. A new session requires an effective tariff after the integrity migration.

| Child foreign key | Child → parent | Parent → child | On delete |
| --- | --- | --- | --- |
| `users.role_id` | 1..1 | 0..* | RESTRICT (default) |
| `users.garage_id` | 0..1 | 0..* | RESTRICT (default) |
| `chargers.garage_id` | 1..1 | 0..* | CASCADE |
| `vehicles.user_id` | 1..1 | 0..* | CASCADE |
| `sessions.user_id` | 1..1 | 0..* | RESTRICT (default) |
| `sessions.charger_id` | 1..1 | 0..* | RESTRICT (default) |
| `sessions.vehicle_id` | 0..1 | 0..* | RESTRICT (default) |
| `sessions.tariff_id` | 0..1 | 0..* | RESTRICT (default) |
| `payments.session_id` | 1..1 | 0..1 | CASCADE |
| `maintenance.charger_id` | 1..1 | 0..* | CASCADE |

## Column definitions

A nullable column with no explicit default receives NULL when omitted. Auto-increment primary keys are generated. Required columns without a default must be provided.

### `roles`

| Column | Type | PK | FK | Nullable | Default | Other constraints | Purpose |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `role_id` | `INT` | Yes | — | No | — | AUTO_INCREMENT | Application role identifier |
| `role_name` | `VARCHAR(30)` | — | — | No | — | UNIQUE | Role used by route authorization |

### `garages`

| Column | Type | PK | FK | Nullable | Default | Other constraints | Purpose |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `garage_id` | `INT` | Yes | — | No | — | AUTO_INCREMENT | Garage identifier |
| `name` | `VARCHAR(100)` | — | — | No | — | — | Display name |
| `city` | `VARCHAR(60)` | — | — | Yes | `'Trondheim'` | — | Location city |
| `address` | `VARCHAR(150)` | — | — | Yes | `NULL` | — | Street or site address |

### `tariffs`

| Column | Type | PK | FK | Nullable | Default | Other constraints | Purpose |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `tariff_id` | `INT` | Yes | — | No | — | AUTO_INCREMENT | Tariff identifier |
| `name` | `VARCHAR(50)` | — | — | No | — | — | Tariff display name |
| `price_per_kwh` | `DECIMAL(6,3)` | — | — | No | — | — | Charge per kWh |
| `valid_from` | `DATE` | — | — | No | — | — | First valid calendar date |

- `chk_tariff_price` validates `(price_per_kwh >= 0)`.

### `users`

| Column | Type | PK | FK | Nullable | Default | Other constraints | Purpose |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `user_id` | `INT` | Yes | — | No | — | AUTO_INCREMENT | Account identifier |
| `role_id` | `INT` | — | `roles.role_id` | No | — | — | Assigned application role |
| `garage_id` | `INT` | — | `garages.garage_id` | Yes | `NULL` | — | Optional home garage |
| `username` | `VARCHAR(50)` | — | — | No | — | UNIQUE | Unique sign-in name |
| `password_hash` | `VARCHAR(255)` | — | — | No | — | — | Werkzeug-compatible credential hash |
| `name` | `VARCHAR(100)` | — | — | No | — | — | Display name |
| `email` | `VARCHAR(120)` | — | — | Yes | `NULL` | UNIQUE | Optional contact email |
| `user_type` | `VARCHAR(20)` | — | — | Yes | `NULL` | — | Residential customer category |
| `is_active` | `TINYINT(1)` | — | — | No | `1` | — | Account access switch |
| `created_at` | `DATETIME` | — | — | No | `CURRENT_TIMESTAMP` | — | Account creation timestamp |

- `chk_user_type` validates `(user_type IS NULL OR user_type IN ('Private','Shared'))`.

### `chargers`

| Column | Type | PK | FK | Nullable | Default | Other constraints | Purpose |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `charger_id` | `INT` | Yes | — | No | — | AUTO_INCREMENT | Charge point identifier |
| `garage_id` | `INT` | — | `garages.garage_id` | No | — | — | Garage hosting this charger |
| `charger_type` | `VARCHAR(20)` | — | — | No | — | — | Connector standard |
| `power_kw` | `DECIMAL(5,1)` | — | — | No | — | — | Rated power in kW |
| `status` | `VARCHAR(20)` | — | — | No | `'available'` | — | Current operational state |

- `chk_charger_type` validates `(charger_type IN ('Type2','CCS','CHAdeMO'))`.
- `chk_charger_power` validates `(power_kw > 0)`.
- `chk_charger_status` validates `(status IN ('available','in_use','maintenance','offline'))`.

### `vehicles`

| Column | Type | PK | FK | Nullable | Default | Other constraints | Purpose |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `vehicle_id` | `INT` | Yes | — | No | — | AUTO_INCREMENT | Vehicle identifier |
| `user_id` | `INT` | — | `users.user_id` | No | — | — | Vehicle owner |
| `model` | `VARCHAR(60)` | — | — | No | — | — | Model |
| `battery_kwh` | `DECIMAL(5,1)` | — | — | No | — | — | Battery capacity in kWh |
| `plate_number` | `VARCHAR(15)` | — | — | Yes | `NULL` | UNIQUE | Optional plate number |

- `chk_battery` validates `(battery_kwh > 0)`.

### `sessions`

| Column | Type | PK | FK | Nullable | Default | Other constraints | Purpose |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `session_id` | `INT` | Yes | — | No | — | AUTO_INCREMENT | Charging session identifier |
| `user_id` | `INT` | — | `users.user_id` | No | — | — | Charging account |
| `charger_id` | `INT` | — | `chargers.charger_id` | No | — | — | Assigned charger |
| `vehicle_id` | `INT` | — | `vehicles.vehicle_id` | Yes | `NULL` | — | Optional vehicle |
| `tariff_id` | `INT` | — | `tariffs.tariff_id` | Yes | `NULL` | — | Historical tariff selected on creation |
| `start_time` | `DATETIME` | — | — | No | — | — | Charging start timestamp |
| `end_time` | `DATETIME` | — | — | No | — | — | Charging end timestamp |
| `energy_kwh` | `DECIMAL(8,2)` | — | — | No | — | — | Energy delivered in kWh |
| `duration_hours` | `DECIMAL(8,2)` | — | — | Yes | `NULL` | — | Trigger-calculated duration in hours |
| `cost` | `DECIMAL(10,2)` | — | — | Yes | `NULL` | — | Historical billed charge computed by trigger |

- `chk_times` validates `(end_time > start_time)`.
- `chk_energy` validates `(energy_kwh >= 0)`.

### `payments`

| Column | Type | PK | FK | Nullable | Default | Other constraints | Purpose |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `payment_id` | `INT` | Yes | — | No | — | AUTO_INCREMENT | Payment record identifier |
| `session_id` | `INT` | — | `sessions.session_id` | No | — | UNIQUE | Unique linked session |
| `amount` | `DECIMAL(10,2)` | — | — | No | — | — | Payment amount |
| `method` | `VARCHAR(20)` | — | — | Yes | `NULL` | — | Recorded demonstration payment method |
| `status` | `VARCHAR(10)` | — | — | No | `'paid'` | — | Payment transaction state |
| `paid_at` | `DATETIME` | — | — | Yes | `NULL` | — | Time the payment was recorded |

- `chk_pay_method` validates `(method IS NULL OR method IN ('card','app','invoice'))`.
- `chk_pay_status` validates `(status IN ('paid','pending','failed'))`.

### `maintenance`

| Column | Type | PK | FK | Nullable | Default | Other constraints | Purpose |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `maintenance_id` | `INT` | Yes | — | No | — | AUTO_INCREMENT | Issue identifier |
| `charger_id` | `INT` | — | `chargers.charger_id` | No | — | — | Charger being serviced |
| `issue` | `VARCHAR(200)` | — | — | No | — | — | Description |
| `reported_on` | `DATE` | — | — | No | — | — | Report date |
| `resolved_on` | `DATE` | — | — | Yes | `NULL` | — | Closure date |
| `cost` | `DECIMAL(10,2)` | — | — | Yes | `NULL` | — | Recorded service cost |

- `chk_resolved` validates `(resolved_on IS NULL OR resolved_on >= reported_on)`.

## Indexes and integrity migration

Primary and unique keys create their own indexes. InnoDB adds supporting indexes for foreign keys without an existing suitable index. The baseline uses `idx_sessions_start (start_time)` for session date lookups. Migration 001 adds `idx_sessions_charger_interval (charger_id, start_time, end_time)` for charger overlap detection, checks `users.is_active IN (0, 1)`, and requires nonnegative recorded maintenance costs and payment amounts. NULL remains permitted for maintenance cost. All foreign keys use the default restrictive update action.

## Normalization

Columns store atomic values, and the declared primary keys are single-column identifiers. The schema therefore satisfies the usual 1NF and 2NF checks for these keys. Roles, site attributes, pricing and account attributes reside in separate entities. The key dependencies in roles, garages, tariffs, users, chargers, vehicles and maintenance support 3NF under the documented domain assumptions. A nullable unique attribute permits multiple NULLs in MySQL and is an alternate identifier only where supplied.

Session duration and billed cost are deliberately materialized. Duration depends on the interval, and cost depends on recorded energy and the tariff’s historical rate. The payment amount repeats the session charge for a separate financial event. These derivations create update anomalies if the values can drift. The triggers synchronize unpaid amounts and prevent modification of paid session values, while tariff version protection keeps historical rates available for permitted corrections. The normalized entities and the controlled financial snapshots should be described separately in the presentation.

A user may change home garage without changing the garage that hosted past sessions. A charger records its current state, so the baseline has no state timeline for calculating percentage uptime. A maintenance issue links to its charger and has no technician assignment column. The application preserves these relationships.

Source and runtime evidence are in [schema DDL](../database/ev_charging_final.sql), [migration SQL](../migrations/001_integrity.sql), and [database evidence](database-evidence.md).
