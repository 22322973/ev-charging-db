# Application access matrix

Roles are read from MySQL on each authenticated request. Direct route decorators and object ownership conditions enforce the matrix. The application stores an account ID and credential fingerprint in the signed session. Deactivation and password changes invalidate the old session on the next request.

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
| Reports | Live reports and procedure | Live reports and procedure | — | — |

The authentication stack uses Werkzeug password hashes, global Flask-WTF CSRF on state changes, HTTP-only SameSite=Lax cookies, secure cookies in production, and no caching for dynamic responses. Logout is a POST action. Existing compatible hashes work unchanged. Accounts with historical dependencies can be deactivated rather than removed. Closed maintenance records and paid session charges are protected.
