# Railway schema review

Run the local inventory first from the repository root with its Python dependencies installed. It checks the isolated MySQL instance created by `scripts/local_db.py`.

```powershell
.\.venv\Scripts\python.exe -m scripts.compare_railway_schema
```

Run the comparison after the database owner authorizes read-only access and provides a dedicated review account. The profile lives in ignored `.local-railway/read-only.env` and is shared with the Railway connection inspector. Specify `--mysql-dir` if the portable MySQL installation used for the local instance is outside the default location.

```powershell
.\.venv\Scripts\python.exe -m scripts.compare_railway_schema --railway --output schema-review.md
```

`--output` writes a new Markdown file in ignored `.local-railway/`. Omit it for terminal output. The comparison uses verified MySQL TLS. If certificate or hostname verification fails, obtain the trusted CA bundle and, when needed, the certificate’s server name from the database owner for the review profile. An unauthorized or unavailable connection leaves Railway unverified. A report exits successfully when comparison ran, including when it identified differences or unknowns.

The remote review starts a read-only transaction and uses `SELECT` on MySQL metadata and `SHOW` for table declarations and session TLS status. It closes the connection afterward. Reports include expected project object names and redacted property differences. Connection values, row data, default values, stored source text, and unrelated object names stay out of the report.

## Reading the result

- **Matches compared metadata** means the properties in scope agreed. The check covers the original nine tables and their columns, types, defaults, nullability, keys, constraints, indexes, and storage settings. It also checks the three views, four procedures, two functions, and nine local triggers where visible. A match does not exercise application operations on Railway.
- **Difference observed** identifies which visible properties or named declarations differ. A local-only check, index, or stored-program change can be expected because the local instance includes `001_integrity.sql`. Differences in definition text can also reflect server rendering or SQL formatting. Review them before proposing a migration. [Baseline SQL](../database/ev_charging_final.sql), [Integrity migration](../migrations/001_integrity.sql).
- **Unknown** means an object or its definition could not be confirmed with the review account. The absence of catalog rows alone cannot establish that an object is missing. MySQL may expose routine signatures without the body and hide triggers entirely from an account without the relevant privileges. Ask the database owner to inspect these objects through an already authorized account. [MySQL metadata visibility](https://dev.mysql.com/doc/refman/8.4/en/information-schema-introduction.html), [Stored routine privileges](https://dev.mysql.com/doc/refman/8.4/en/stored-routines-privileges.html), [Trigger visibility](https://dev.mysql.com/doc/refman/8.4/en/information-schema-triggers-table.html).

This review supports compatibility planning. Verifying historical records, role accounts, authorization, and application behavior requires its own approved scope. Migration and deployment approvals are separate.
