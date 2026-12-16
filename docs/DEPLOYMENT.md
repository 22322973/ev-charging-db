# Railway and GitHub deployment

Railway deployment is pending authorization and configuration. The existing Railway database and original team repository are the deployment targets. [Original team repository](https://github.com/22322973/ev-charging-db)

## Read-only review of the original database

Obtain a dedicated account with `SELECT` and, where the owner approves, `SHOW VIEW` on the existing schema. Use the already-authorized Railway TCP proxy host and port or another private path approved by the database owner. An approved existing Admin or Employee application account allows the original records and reports to be verified through normal sign-in. [Railway MySQL connection options](https://docs.railway.com/databases/mysql)

Run the local credential prompt from the directory containing `main.py`. Password input is masked. The generated profile is restricted to the current Windows user and ignored by Git. Add `-IncludeAppLogin` only if you want to save the approved app login for automated verification. You can also sign in directly in the browser.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\configure_railway_readonly.ps1
```

The local review verifies MySQL TLS before authenticating. For a database that uses an owner-managed CA, obtain the trusted CA PEM from the owner. If a TCP proxy forwards a certificate named for the database, also obtain its expected certificate DNS name from the owner. The review uses that name for certificate verification. [Railway TCP proxy](https://docs.railway.com/networking/tcp-proxy) · [MySQL TLS verification](https://dev.mysql.com/doc/refman/8.4/en/using-encrypted-connections.html)

```powershell
.\.venv\Scripts\python.exe -m scripts.compare_railway_schema --railway
.\.venv\Scripts\python.exe -m scripts.preview_railway --verify-ui
.\.venv\Scripts\python.exe -m scripts.preview_railway
```

The last command serves [the read-only sign-in page](http://127.0.0.1:8051/login) in the foreground. Leave that terminal open while reviewing the app. The synthetic local app on port 8050 uses a separate connection profile and session cookie. The Railway preview uses read-only MySQL sessions, rejects editing routes, and uses SELECT for all reports. Automated verification reports page status and row counts, with actual records shown only in the authenticated app. Protect or remove unneeded credentials in the ignored profile after the review.

On December 12, 2026, the local preview passed its connection and rendering checks over verified TLS against the synthetic MySQL 8.4.13 instance. All 32 tests passed, including three Edge browser tests and five preview-specific checks. The Railway profile has yet to be provided. An actual schema comparison, migration decision, and original-data verification depend on the authorized connection. [Read-only schema review](RAILWAY_SCHEMA_REVIEW.md)

## Release preparation

The `improved-version` branch starts from the original repository’s `main` and preserves its history. Review the diff and credential findings before publishing the branch or opening a pull request. Confirm the target Railway project, deployment environment, and authorized reviewers before release. Local backups, database files, and generated credentials belong outside the release. The original Git history contains a hardcoded Flask signing key and a populated database password in an old configuration template. The owners should rotate any exposed credentials still in use.

## Web service

1. After approval, attach a web service to the existing repository in the Railway environment that hosts the MySQL service. Set the root directory to the directory containing `Dockerfile`. Railway can use the container startup command. It launches Gunicorn on `0.0.0.0:$PORT`.
2. Configure `/health` as the healthcheck path with a 30-second timeout in the service's deployment settings. Railway injects `PORT`. The route performs `SELECT 1` and returns HTTP 503 when MySQL is unavailable. Use the dashboard settings for new services with existing databases.
3. Set `APP_ENV=production` and a new randomly generated `SECRET_KEY` of at least 32 characters. A staged read-only release can also set `APP_READ_ONLY=1` and use the read-only database account. After approval for write workflows, review the shared schema comparison and integrity migration first. Add these variables by referencing private values from the actual MySQL service. Keep the web service in the same Railway environment:

   | Application variable | Value |
   | --- | --- |
   | `DB_HOST` | MySQL private service hostname, usually `${{MySQL.MYSQLHOST}}` |
   | `DB_PORT` | MySQL internal port, usually `${{MySQL.MYSQLPORT}}` |
   | `DB_NAME` | Existing database name, often `${{MySQL.MYSQLDATABASE}}` |
   | `DB_USER` | Restricted application account approved by the database owner |
   | `DB_PASSWORD` | Restricted account secret from Railway variables |
   | `DB_SSL_CA` | Optional path to the trusted CA bundle for certificate and hostname verification |
   | `DB_SSL_SERVER_NAME` | Owner-approved certificate name if it differs from the connection host; requires `DB_SSL_CA` |

   The restricted account needs SELECT, INSERT, UPDATE, DELETE and EXECUTE on its project schema for the implemented workflows. The account used to review and apply schema migrations is separate.
4. After read-only access has been authorized, run `python -m scripts.verify_connection` from the web service environment or an authorized network. It checks server version and object counts. Inspect the migration preflight and current function/trigger definitions with the database owner. Obtain separate approval for the database changes. Use reviewed migrations and an owner-approved rollback and backup plan.
5. After deployment authorization, release the web service and add or confirm its HTTPS domain. Confirm a 200 response at `/health`, then use designated test accounts to verify sign-in, role-specific navigation, dashboard and reports. Run writes only on approved demonstration records. Record the URL, time, role, release revision and observed behavior in the academic report.

[Railway MySQL](https://docs.railway.com/databases/mysql) · [Railway variables](https://docs.railway.com/variables) · [Railway healthchecks](https://docs.railway.com/deployments/healthchecks) · [Railway configuration migration](https://docs.railway.com/config-as-code)

## Collaboration

- **Railway.** The project owner uses Project Settings → Members to invite the confirmed teammates. Choose a role consistent with each member's duties and confirm invite acceptance. [Railway project members](https://docs.railway.com/projects/project-members)
- **GitHub.** The repository owner uses repository Settings → Collaborators or Collaborators and teams to invite the confirmed GitHub accounts. Confirm acceptance. The owner can change visibility after publication approval and a successful secret review. Verify public accessibility in a signed-out browser and record the URL in the report. [GitHub collaboration](https://docs.github.com/en/repositories/creating-and-managing-repositories/access-to-repositories) · [GitHub visibility](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/setting-repository-visibility)
