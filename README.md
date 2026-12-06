# EV Charging Management System

CMPE344 Database Management Systems and Programming II, Term Project, Fall 2026-2027
Cyprus International University

## Team

| Student number | Name | Responsibility |
|---|---|---|
|22322973 |Mohamed Abdalrahman | Database (schema, data, queries, stored programs) |
|22306602 |Mohammed Essam      |  backend  (PLSQL, website, database, sql files)   | 
| | | |
| | | |
| | | |

## About

A database and web application for managing residential EV charging: garages,
chargers, customers, vehicles, charging sessions, payments, tariffs and maintenance.
Session data comes from the Norway residential EV charging dataset (Kaggle).
Chargers, vehicles, payments, maintenance records and staff accounts are generated.

## Database

- MySQL 8.4, hosted on Railway
- 9 tables, 3 views, 7 triggers, 2 functions, 4 procedures
- User groups: admin, employee, technician, customer (`roles` table, login in `users`)

| File | Content |
|---|---|
| `database/ev_charging_final.sql` | DDL: tables, constraints, triggers, functions, procedures, views |
| `database/person2_import_and_data.sql` | Data import from the CSV, data generation, DML examples |
| `database/ev_charging_tests.sql` | Tests for every stored program |
| `database/ev_charging_queries.sql` | 15 management queries |
| `database/er_diagram.png` | ER diagram |

## Run it locally

1. Run `database/ev_charging_final.sql` in MySQL 8.0.16 or newer.
2. Load the dataset with `database/person2_import_and_data.sql` (edit the CSV path).
3. Copy `.env.example` to `.env` and fill in the connection details.

## Web application

Flask + PyMySQL. See `app/` for the code.

## Report

Link to the report: (add before submission)
