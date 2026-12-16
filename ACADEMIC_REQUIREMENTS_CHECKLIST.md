# CMPE344 academic requirements checklist

The supplied brief is the requirements source for this checklist. Local evidence uses synthetic records on MySQL 8.4.13. Publication, collaborator invitations, and shared Railway verification have separate approvals.

| Phase and requirement | Status | Implementation and evidence |
| --- | --- | --- |
| Design · six or more tables | Completed and verified | Nine tables in [DDL](database/ev_charging_final.sql), counted in [MySQL evidence](docs/database-evidence.md) |
| Design · ER diagram and cardinalities | Completed and verified | [Vector ER diagram](docs/diagrams/er-diagram.svg) and [relational model](docs/RELATIONAL_MODEL.md), cross-checked against the DDL |
| Design · primary and foreign keys | Completed and verified | 9 primary and 10 foreign key constraints, [runtime catalog and rejection](docs/database-evidence.md) |
| Design · constraints and defaults | Completed and verified | 14 CHECK and 5 UNIQUE constraints, [column dictionary](docs/RELATIONAL_MODEL.md) and [DML/default evidence](docs/database-evidence.md) |
| Design · database authentication | Completed and verified | [auth.py](auth.py), [login screen](screenshots/login.png), [QA](docs/TEST_EVIDENCE.md) |
| Design · role permissions | Completed and verified | [Access matrix](docs/ACCESS_CONTROL.md), [roles screen](screenshots/roles.png), request-level and ownership tests |
| Develop · at least five GUI screens | Completed and verified | [13 core screen captures](screenshots/), desktop/mobile [browser QA](docs/TEST_EVIDENCE.md) |
| Develop · manage at least six tables | Completed and verified | Users and roles, garages, chargers, vehicles, tariffs, sessions, payments and maintenance |
| Develop · INSERT and UPDATE | Completed and verified | Feature modules, [workflow tests](tests/), and [safe database DML outputs](docs/database-evidence.md) |
| Develop · DELETE where eligible | Completed and verified | Authorized guarded deletes, linked-record and history protections in [QA](docs/TEST_EVIDENCE.md) |
| Develop · retrieve and view | Completed and verified | MySQL-backed records views with search, filters, pagination and sorting |
| Query · seven aggregate queries | Completed and verified | 10 live report queries, [outputs and SQL](docs/report-evidence.md); 15 original queries executed separately |
| Query · client display | Completed and verified | [Reports interface](screenshots/reports.png), reporting route tests |
| Query · five stored programs | Completed and verified | Four procedures, two functions, nine triggers on migrated local schema. [Signatures, source and behavior](docs/database-operations.md#stored-program-reference) |
| Query · actual stored-program outputs | Completed and verified | [Observed examples and results](docs/database-evidence.md) |
| Deploy · cloud MySQL | Implemented but not verified | Existing Railway MySQL identified in the brief, [configuration and read-only probe](docs/DEPLOYMENT.md), connection pending authorization |
| Deploy · verified online web application | Pending authorization | [Dockerfile](Dockerfile) and deployment guide prepared. Public URL, cloud health, sign-in, and live workflows pending |
| Deploy · Railway collaborators | Pending authorization | [Invitation instructions](docs/DEPLOYMENT.md#collaboration); accounts and acceptance pending |
| GitHub · full source and design artifacts | Completed and verified | Source, evidence, and documentation prepared on `improved-version` for review |
| GitHub · public repository | Completed and verified | [Original team repository](https://github.com/22322973/ev-charging-db) is publicly accessible |
| GitHub · team collaborators | Pending authorization | Repository owner confirms GitHub handles, invites and acceptances |
| Report · introduction, design, software, GitHub, conclusion | Completed and verified | [Editable report](reports/EV_Charging_CMPE344_Report.docx) and [PDF](reports/EV_Charging_CMPE344_Report.pdf) |
| Report · team names and student numbers | Partially completed | The report and presentation include the student numbers already published by the team and the additional number approved for publication in those two deliverables. Editable placeholders and instructor clarification are pending. |
| Report · connection and GUI code | Completed and verified | [db.py](db.py), [config.py](config.py), [main.py](main.py), [templates](templates/) and code excerpts in the report |
| Report · live application screenshots | Completed and verified | [Desktop and mobile captures](screenshots/) from actual loopback MySQL-backed application |
| Report · development environment | Completed and verified | [Local development evidence](docs/TEST_EVIDENCE.md) |
| Presentation and demo | Completed and verified | [Editable deck](reports/EV_Charging_CMPE344_Presentation.pptx), [outline](docs/PRESENTATION_OUTLINE.md), [demonstration](DEMO_GUIDE.md) |

Use these status terms when maintaining the checklist. Completed and verified, Implemented but not verified, Partially completed, Pending authorization, Blocked, Not implemented.
