MySQL 8.4 database assets

ev_charging_final.sql       Baseline for a newly selected, empty schema
local_demo.sql             Synthetic fixtures rendered by scripts/local_db.py
ev_charging_queries.sql    Original 15 read-only management queries
ev_charging_tests.sql      Legacy SQL examples scoped to ev_charging_local
person2_import_and_data.sql Legacy original dataset import reference

For setup, migration, and dataset provenance, see docs/database-operations.md.
For measured local outputs, see docs/database-evidence.md after running the
scripts/local_db_evidence.py verifier.
