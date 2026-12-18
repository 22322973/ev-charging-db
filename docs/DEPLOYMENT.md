# Railway deployment

[Sign in on Railway](https://ev-charging-db-production.up.railway.app/login) · [Health endpoint](https://ev-charging-db-production.up.railway.app/health) · [Team repository](https://github.com/22322973/ev-charging-db)

The EV Charging Management System is deployed in the existing Railway project. **Production runs in read-only mode for every application role.** Use the [online walkthrough](../DEMO_GUIDE.md#railway-walkthrough) for presentations.

## Release record

| Item | Recorded deployment on December 18, 2026 |
| --- | --- |
| Railway target | `ev-charging` project, `production` environment, `ev-charging-db` web service |
| GitHub source | [PR #1](https://github.com/22322973/ev-charging-db/pull/1) merged into `main`, deployed at [`6a7ce62`](https://github.com/22322973/ev-charging-db/commit/6a7ce62ef70ac2a42b2b2fef9aeabfc68d296f07) |
| Runtime | Root [Dockerfile](../Dockerfile), Gunicorn on Railway's injected `PORT`, HTTP health check at `/health` |
| Application settings | `APP_ENV=production`, `APP_READ_ONLY=1` |
| Data | Existing MySQL service on the private network. The web release ran no migrations or seed scripts. |

Railway tracks `main`. Changes pushed only to `improved-version` are available for review on GitHub. They do not update this production release.

## Verification status

| Evidence | Scope |
| --- | --- |
| Verified during deployment | Railway reported success. HTTPS sign-in rendered on desktop and mobile-sized Edge. The page displayed **Read-only review**. |
| Verified public checks | `/health` returned HTTP 200 with `{"status":"ok"}`. Anonymous visits to `/dashboard` and `/reports` redirected to sign-in. A GET of `/garages/0/edit` returned HTTP 403 with the read-only message. |
| Team confirmation | Dedicated Customer and Employee demonstration accounts have been created in the Railway database. Request access privately from the team. |
| Pending verification on Railway | Successful sign-in, role-specific navigation, Customer record ownership, Employee reports and sign-out with the dedicated accounts. Authenticated Admin and Technician screens also remain unverified online. |
| Verified locally | On December 18, 2026, all 32 tests passed with a disposable loopback MySQL 8.4 instance, including the three Edge tests. Separate read-only checks covered 12 routes per role with synthetic accounts. |

The [health handler](../main.py) runs `SELECT 1` through the application connection and returns HTTP 503 on a MySQL error. A successful response establishes basic connectivity. Account access and report accuracy require separate checks.

## Operating the read-only service

- Keep `APP_READ_ONLY=1`. The application blocks edit routes and data changes and opens read-only MySQL sessions. The [access matrix](ACCESS_CONTROL.md) describes what each role can view.
- Keep the database connection settings and signing key in Railway's private variables. Use the existing application schema and a restricted database account. Never share configuration screenshots, login details, database dumps or personal records in an issue or pull request.
- Use the isolated [Windows demo](../README.md#start-the-windows-demo) for data-changing exercises. Point automated tests only at the disposable local schema. Do not initialize, seed or migrate the shared database during a demonstration.
- For a future release, review the GitHub revision and all staged Railway changes before deployment. Keep migrations and changes to write access subject to separate owner approval and a tested recovery plan.

[Railway MySQL](https://docs.railway.com/databases/mysql) · [Variables](https://docs.railway.com/variables) · [Health checks](https://docs.railway.com/deployments/healthchecks)

## Read-only review of the original database

**Optional, owner-authorized review only.** This workflow connects a local preview to the shared database. Use a dedicated account with `SELECT` and, where the owner approves, `SHOW VIEW` on the existing schema. Use the already-authorized Railway TCP proxy host and port or another private path approved by the database owner. An approved existing Admin or Employee application account allows the original records and reports to be verified through normal sign-in. [Railway MySQL connection options](https://docs.railway.com/databases/mysql)

Run the local credential prompt from the directory containing `main.py`. Password input is masked. The generated profile is restricted to the current Windows user and ignored by Git. Add `-IncludeAppLogin` only if you want to save the approved app login for automated verification. If you prefer to sign in directly in the browser, skip the `--verify-ui` command below.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\configure_railway_readonly.ps1
```

The external proxy previously failed certificate verification. Stop if the client cannot verify the certificate chain and hostname before authentication. For a database that uses an owner-managed CA, obtain the trusted CA PEM from the owner. If a TCP proxy forwards a certificate named for the database, also obtain its expected certificate DNS name from the owner. The review uses that name for certificate verification. [Railway TCP proxy](https://docs.railway.com/networking/tcp-proxy) · [MySQL TLS verification](https://dev.mysql.com/doc/refman/8.4/en/using-encrypted-connections.html)

```powershell
.\.venv\Scripts\python.exe -m scripts.compare_railway_schema --railway
.\.venv\Scripts\python.exe -m scripts.preview_railway --verify-ui
.\.venv\Scripts\python.exe -m scripts.preview_railway
```

The last command serves [the read-only sign-in page](http://127.0.0.1:8051/login) in the foreground. Leave that terminal open while reviewing the app. The synthetic local app on port 8050 uses a separate connection profile and session cookie. The Railway preview uses read-only MySQL sessions, rejects editing routes, and uses SELECT for all reports. Automated verification reports page status and row counts, with actual records shown only in the authenticated app. Protect or remove unneeded credentials in the ignored profile after the review.

The earlier Railway Console comparison covered column metadata, view access and routine names. Full comparison of constraints and stored definitions remains pending. See the [schema review procedure](RAILWAY_SCHEMA_REVIEW.md) for the scope of future checks.

## Collaboration

GitHub repository access, Railway project membership and application roles are separate. The team should confirm invitations through [Railway project members](https://docs.railway.com/projects/project-members) and [GitHub repository access](https://docs.github.com/en/repositories/creating-and-managing-repositories/access-to-repositories). Membership and acceptance have not been verified for every contributor.

Keep backups, private settings and generated credentials outside Git. The repository owner should rotate any previously exposed secrets that remain in use. Rotation status is unconfirmed.
