# Application access matrix

## Railway access

The [deployed application](https://ev-charging-db-production.up.railway.app/login) runs with **read-only mode enabled**. The application gives all four roles access to sign-in, **Overview**, **My profile** and sign-out. The dashboard and available screens depend on the account's role.

| Role | Overview | Other screens available in read-only mode |
| --- | --- | --- |
| Admin | Network activity and operational totals | Garages, Chargers, Charging sessions, Maintenance, Vehicles, Tariffs, Payments, Reports, Users and Roles |
| Employee | Network activity and operational totals | Garages, Chargers, Charging sessions, Maintenance, Vehicles, Tariffs, Payments and Reports |
| Customer | Personal activity, energy use, charges and payments | Own vehicles and history, charging sessions and payments |
| Technician | Charger availability, maintenance costs and open issues | Chargers and Maintenance |

Only Admin can access Users and Roles. Admin and Employee can run reports. Customer queries use the signed-in user's ID to restrict both lists and detail views. Technician access excludes customer, billing and reporting screens.

The team has created dedicated **Customer** and **Employee** demonstration accounts in the Railway database. Request access privately. The table describes the permissions implemented in the application. [Local checks](DEPLOYMENT.md#verification-status) exercised all four roles with synthetic accounts. Verification with the live demonstration accounts is still pending.

## How read-only mode works

- [Request checks](../main.py) block editing routes and data-changing requests, with exceptions for signing in and out. The interface hides editing controls. Direct edit requests return HTTP 403.
- [Database connections](../db.py) set each application session to read-only. This setting leaves database grants unchanged.
- [Monthly revenue by garage](../analytics.py) uses a `SELECT` query in read-only mode. Search, filters, pagination and permitted detail views remain available.

Read-only access can still reveal personal information. For a public demonstration, use aggregate reports such as **Monthly charging activity** and keep customer lists, identifiable reports and profile details off screen.

## Permissions in the writable local demo

The following matrix applies to the [isolated local demonstration](../DEMO_GUIDE.md#local-demonstration-with-synthetic-data) with writes enabled. The Railway deployment blocks every change listed here, including Admin actions. A dash indicates no access to that screen.

| Screen or operation | Admin | Employee | Technician | Customer |
| --- | --- | --- | --- | --- |
| Dashboard and profile | Network and own profile | Network and own profile | Technical totals and own profile | Own activity and profile |
| Garages | List, add, edit, eligible delete | List, add, edit | — | — |
| Chargers | List, add, edit, eligible delete | List, add, edit | List and status changes | Available choices during registration |
| Users and roles | Manage users and review role assignments | — | — | — |
| Vehicles | Manage customer vehicles | Manage customer vehicles | — | Manage own vehicles |
| Tariffs | List, add, edit, eligible delete | List | — | Applied charge in history |
| Sessions | Register, view, adjust pending energy, delete pending | Register, view, adjust pending energy | — | Register and read own sessions |
| Demonstration payments | Read/record | Read/record | — | Read/record own |
| Maintenance | List, open, edit, close, eligible delete | List, open, edit, close | List, open, edit, close | — |
| Reports | Reports and monthly procedure | Reports and monthly procedure | — | — |

## Session and record protection

[Authentication](../auth.py) checks the active account and role on each authenticated request. The signed session holds the account ID and a credential fingerprint. Deactivation or a password change invalidates the old session on the next request. Route checks enforce permissions even when a user enters a URL directly.

The application uses Werkzeug password verification, Flask-WTF CSRF protection, HTTP-only SameSite=Lax cookies, secure cookies in production and no caching for dynamic responses. Sign-out uses POST. In writable mode, accounts with linked history can be deactivated to preserve their records. Paid charges and closed maintenance records have additional protections.
