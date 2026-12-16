# EV Charging Management System

Cyprus International University · CMPE344 Database Management Systems and Programming II · December 2026

## Project team
- Mohamed Abdalrahman · 22322973
- Mohammed Essam · 22306602
- FADHL AMEEN HASAN ALI AL-SHARIF · 22115538
- [Additional member name] · [Student number]
- [Additional member name] · [Student number]

**Speaker notes**
The instructor is Prof. Dr. Melike Şah Direkoğlu. The last two lines are editable placeholders for any confirmed additional members. The group limit is still pending clarification because the supplied instructions mention both four and five.

## Problem and objectives
- Residential sites need a single record of which chargers are usable and which sessions they served.
- Operators need to reconcile session costs, payments, and maintenance activity.
- Customers need access to their own vehicles and usage history.

**Speaker notes**
Introduce the charging workflow and explain why the same database supports daily operations, analysis, and accountability. Payment records are for the academic workflow.

## Application architecture
- The browser uses Flask-rendered pages, Bootstrap, and Chart.js.
- Flask blueprints validate requests and apply role and ownership checks.
- Parameterized PyMySQL commands reach the nine-table MySQL database.
- Views, procedures, functions and triggers supply reporting and business rules.

**Visual** `docs/diagrams/architecture.png`

**Speaker notes**
Show where server-side authorization and database integrity each act. Local verification uses a disposable MySQL 8.4 instance. Railway setup is prepared for the shared remote database subject to approval.

## Entity relationship diagram
- Nine entities with keys and cardinalities from the MySQL schema.
- Roles, garages, and tariffs organize users, chargers, and sessions.
- Each session has at most one payment, enforced by a unique session foreign key.

**Figure** `docs/diagrams/er-diagram.png`

**Speaker notes**
Trace one session from customer and charger through its optional vehicle and tariff and on to its optional payment. The vehicle and tariff foreign keys are nullable in the schema. The usual application registration supplies a tariff and creates a pending payment.

## Relational model and integrity
- Roles group users, and users own vehicles.
- Garages contain chargers, and chargers can have maintenance issues.
- Sessions reference users, chargers, vehicles and tariffs. Payments reference sessions.
- Unique account, plate and payment keys support consistency.

**Speaker notes**
Explain the distinction between schema-level constraints and the registration workflow. Duration and historical billing amounts are stored derived values. Refer to the data dictionary for nullability, domains, and defaults.

## Authentication and permissions
- Administrator manages accounts, assignments, prices, and eligible asset deletion.
- Employee manages charging, vehicles, payment records, and reports.
- Technician manages charger status and maintenance.
- Customer can view or act on their own vehicles, sessions, and payments.

**Visual** `screenshots/roles.png`

**Speaker notes**
User role and active status come from the database for every authenticated request. Direct links and post actions use the same permission checks as navigation. Customer queries and writes include the owner ID.

## Data definition and data changes
- DDL defines primary keys, foreign keys, uniqueness, defaults and valid input ranges.
- Local CRUD exercises INSERT, SELECT, UPDATE and eligible DELETE.
- The original staging and import SQL is preserved with its source and mapping assumptions.
- Local demonstration accounts and sample activity use synthetic fixtures.

**Visual** `screenshots/garages.png`

**Speaker notes**
Show the garage create and edit flow. Once a charger or user is linked, the garage delete guard protects the dependent records. The original source CSV was not shipped in the project archive, so do not ascribe local fixture counts to the historical dataset.

## Dashboard
- Database totals show asset status, charging activity, billing, collections, and service work.
- Monthly charts distinguish the charging date from the payment date.
- The dashboard changes scope with the current role.

**Visual** `screenshots/dashboard.png`

**Speaker notes**
Hover over a chart point to show a database aggregate. Point to recent activity and explain that customer totals are computed exclusively from their own sessions and payments.

## Statistical reports
- Monthly charging, peak hours and average duration describe activity.
- Energy by garage, utilization, and status describe infrastructure use.
- Outstanding balances, collections, and maintenance reports show financial totals.
- Customer ranking uses a grouped subquery and a HAVING condition.

**Visual** `screenshots/reports.png`

**Speaker notes**
Run Energy and revenue by garage and show LEFT JOIN, grouped counts and sums. Run the above-average customer report to demonstrate HAVING and the derived average. The procedure-backed monthly garage report returns a separate result set.

## Stored procedures and functions
- sp_register_session validates inputs and returns the session ID through an OUT parameter.
- sp_pay_session records payment method, status, and timestamp.
- sp_monthly_revenue returns grouped garage totals. sp_close_maintenance closes an open issue.
- fn_user_total_kwh and fn_garage_revenue return single aggregate values.

**Speaker notes**
Use the rehearsal session ID from the demo guide. Compare the procedure return and rendered query output. Execute the energy function for the demonstration customer and show the actual result during the demonstration.

## Triggers and consistency
- Session triggers derive hours, tariff and cost and create a pending payment.
- A permitted energy correction updates the payment amount with the original tariff.
- Opening maintenance marks a charger under maintenance.
- Closing the last open issue releases the charger.

**Speaker notes**
The original design has seven triggers. The local migration adds guards for tariff history and closed maintenance records. Show one payment trigger and the charger status transition. Application transactions handle overlapping session and duplicate payment attempts.

## Observed SQL results
- sp_monthly_revenue(2025, 3) returned one session, 20.00 kWh, and 5.60 billed for the evidence garage.
- fn_garage_revenue returned 5.60 for that garage and year.
- v_session_details returned 3.00 hours, 20.00 kWh, 5.60, and payment status Paid.
- When two transactions submitted the same interval on one charger, MySQL stored one session and rejected the overlap.

**Speaker notes**
These are observed results from the synthetic local fixture and controlled evidence records on MySQL 8.4.13. Open docs/database-evidence.md to show the original source paths, input cases, procedure results, and rollback and concurrency evidence.

## Charging sessions and payments
- Choose a customer, available charger, time interval, and optional owned vehicle.
- Register energy, inspect the calculated charge, and record a demo payment.
- Pending correction is permitted for staff. Paid billing history is preserved.

**Visual** `screenshots/sessions.png`

**Speaker notes**
Open the session details, update the energy before payment and then record a method. In Payments, filter by paid status and point to the recorded amount and timestamp.

## Maintenance workflow
- Report an issue against its charger and review open work.
- Record the resolution and cost through the close procedure.
- View charger status and closed maintenance history.

**Visual** `screenshots/maintenance.png`

**Speaker notes**
Open two issues on one charger to demonstrate that closing one keeps it under maintenance. Close the other and observe the available status. Costs feed the garage-level maintenance report.

## Testing and development evidence
- Python checks and pytest cover startup, routes, forms, authorization and business rules.
- MySQL tests cover schema objects, procedure outputs, triggers, rollback and concurrency.
- Browser checks cover desktop and mobile paths and data-driven charts.

**Evidence** `docs/test-execution.txt`

**Visual** `screenshots/development-playwright.png`

**Speaker notes**
Read only the totals from the checked-in execution evidence. Point to the local synthetic fixture and verified screenshots. Identify any skipped tests or blockers from the test report.

## Railway deployment
- Use the existing Railway MySQL service and deployment configuration.
- The Flask WSGI server listens on the assigned PORT and exposes /health.
- Verify the live URL, database connection, login, and approved operational flows after deployment authorization.

**Speaker notes**
Online deployment and live verification are pending authorization. Shared database changes and collaborator invitations require the project owner's approval. Local preparation is recorded in the academic report.

## GitHub and collaboration
- https://github.com/22322973/ev-charging-db
- The local improved-version branch preserves the original team history.
- The branch is ready for team review before publication.

**Speaker notes**
Open the original team repository using the slide link. Show the local source tree and academic checklist. Confirm contributor access and review the branch before the final submission. Team placeholders are intentional until member information is confirmed.

## Conclusion and live demonstration
- The project connects residential EV charging operations with relational database reporting.
- Local demonstration spans garage setup, session calculation, payment recording and charger maintenance.
- Consult the evidence and checklist for exact completion status of each academic phase.

**Speaker notes**
Open the running application and follow DEMO_GUIDE.md. Keep the final discussion focused on the database decisions, actual results and the remaining production and submission work.
