# CMPE344 demonstration guide

Choose the Railway walkthrough to demonstrate role-based viewing. Use the separate Windows demo to show how an edit changes the underlying data.

## Railway walkthrough

Open the [Railway sign-in page](https://ev-charging-db-production.up.railway.app/login) and check for **Read-only review**. The team created dedicated **Customer** and **Employee** demonstration accounts in the Railway database. Obtain the assigned login privately. Pause screen sharing while signing in or switching accounts.

These steps describe expected behavior. Verification with both deployed accounts is pending. See the [deployment record](docs/DEPLOYMENT.md) for checks already completed.

1. **Customer** — Open **Overview**, **Vehicles**, **Charging sessions** and **Payments**. Check that only the signed-in customer's activity appears. If the account has no history, show the empty state. Leave the data unchanged.
2. **Switch accounts** — Sign out, confirm that the dashboard requires sign-in again, then sign in privately as Employee.
3. **Employee** — Open **Chargers** and filter by status. In **Reports**, choose **Monthly charging activity** to compare session volume and energy use. Choose **Monthly revenue by garage** for a month with data and open **View SQL** to see the read-only query.
4. **Check boundaries** — Both roles should lack **Users** and **Roles** access. Of these two roles, only the Employee should see **Reports**. Confirm editing controls are absent. Sign out when finished.

Keep private records, profile details, login information and Railway settings off the projector. Use the [access matrix](docs/ACCESS_CONTROL.md) to explain the **Admin** and **Technician** roles. If sign-in fails or the read-only notice is missing, stop the online walkthrough and contact the team.

## Local demonstration with synthetic data

Use the isolated `ev_charging_local` database for the remaining steps. It contains synthetic charging activity and five local accounts. Create a fresh garage and charger for each rehearsal to avoid scheduling conflicts.

### Start the local application

Follow the [local setup instructions](README.md#start-the-windows-demo), then run the launcher from the project root in PowerShell.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_local.ps1 -OpenEdge
```

Edge opens [the sign-in page](http://127.0.0.1:8050/login). The [health endpoint](http://127.0.0.1:8050/health) returns `{"status":"ok"}`. Retrieve the local Admin and Technician sign-in details privately from the ignored `.local-mysql/demo-users.json` file. Confirm you are using port 8050 and the local dataset before continuing. Choose a new two-digit rehearsal suffix and use it in place of `NN` throughout this guide.

### Demonstrate changes locally

| Step | Action | Expected result and database operation |
| --- | --- | --- |
| 1 | Sign in as the local Admin and open Dashboard. | Cards summarize actual garage, charger, customer, energy, billing, collection, and maintenance records. Chart tooltips show the underlying local monthly activity. |
| 2 | Open **Garages** and create `Presentation Garage NN`, city `Nicosia`, address `1 Demonstration Way`. Search for it, edit its address to `2 Demonstration Way`, and open **Details**. | The inserted and edited `garages` row appears. Its initial charger and session figures are zero. |
| 3 | Open **Chargers** and register a `CCS` unit at this garage with `50.0` kW and status `Available`. Record the assigned charger ID, then filter by garage and status. | The new `chargers` row appears in the filtered list and in the garage Details screen. |
| 4 | In **Users**, create `presentation_nn`, name `Presentation Customer NN`, role `Customer`, type `Private`, garage `Presentation Garage NN`, and status `Active`. Choose a private password of at least 12 characters. Visit **Roles** and select **View users** on Customer. | The new account is linked by `users.role_id` and `users.garage_id`. It appears under the assigned role. |
| 5 | In **Vehicles**, register `Demo EV`, `55.0` kWh, plate `PRES-NN`, owner `Presentation Customer NN`. | The `vehicles` row belongs to the new customer. **History** opens a charging-history page. |
| 6 | In **Charging sessions**, select the new customer, vehicle and charger. Enter `2026-12-10 09:00` to `10:30` and `20.00` kWh. | `sp_register_session` returns the new ID. With the supplied `0.340` tariff, the base fixtures calculate `1.50` hours and `6.80` billed. The insert trigger creates one pending payment. Record the session ID. |
| 7 | Open that session's **Details**. Correct energy to `21.00` kWh using **Update energy**, then revisit Details. | The existing tariff remains in use, the bill becomes `7.14`, and the payment trigger updates the pending amount. |
| 8 | Open **Payments**, search for the session ID and record the `Invoice` method. Filter for Paid. | `sp_pay_session` records `paid` and a payment timestamp. A second attempt leaves the first payment intact. |
| 9 | Open **Maintenance**. Report `Connector inspection NN` for the same charger with today's date. Check **Chargers**. | `trg_maintenance_ai` sets the charger to `maintenance`. |
| 10 | Close the maintenance issue with cost `12.50`. Return to the charger. | `sp_close_maintenance` sets the resolution date and cost. `trg_maintenance_au` sets the charger to `available` after its last open issue closes. |
| 11 | Open **Reports** and choose **Energy and revenue by garage**, **Payments and outstanding balances**, and **Monthly revenue by garage**. Enter year `2026` and month `12`, then choose **Run report**. Open **View SQL**. | The new garage has one session, `21.00` kWh and `7.14` billed. Reports aggregate through SQL joins, functions, and grouping. |
| 12 | Sign out and sign in as `presentation_nn`. Open Vehicles, Charging sessions and Payments. Sign out again, then sign in as the local Technician and open Chargers and Maintenance. | The customer sees the newly created vehicle, session and payment. The technician sees charger and maintenance screens. Direct navigation to `/users` returns 403 for both roles. |

Use the date and expected amounts in this guide with the unchanged local tariffs. If a rehearsal modifies tariffs, verify the session's actual tariff and calculate amount from its recorded price per kWh before presenting.

### Demonstrate stored SQL locally

Start the local MySQL client with the isolated connection settings from the ignored `.local-mysql/app.env` file. Enter the local database password privately at the prompt.

```powershell
$localUser = Read-Host 'Local MySQL user'
& '.local-mysql/mysql-8.4.13.1-winx64/bin/mysql.exe' --no-defaults --host=127.0.0.1 --port=43306 --user=$localUser --password --database=ev_charging_local
```

Run the following examples only in the local schema. Change `nn` and `NN` to the chosen suffix.

```sql
SET @presentation_user = (
    SELECT user_id FROM users WHERE username = 'presentation_nn'
);

CALL sp_monthly_revenue(2026, 12);
SELECT fn_user_total_kwh(@presentation_user) AS total_kwh;

SELECT d.session_id, d.duration_hours, d.energy_kwh, d.cost,
       p.amount, p.method, p.status
FROM v_session_details d
JOIN payments p ON p.session_id = d.session_id
WHERE d.user_id = @presentation_user;

SELECT c.charger_id, c.status, COUNT(m.maintenance_id) AS issues,
       SUM(m.cost) AS maintenance_cost
FROM chargers c
JOIN garages g ON g.garage_id = c.garage_id
LEFT JOIN maintenance m ON m.charger_id = c.charger_id
WHERE g.name = 'Presentation Garage NN'
GROUP BY c.charger_id, c.status;
```

Expected function output is `21.00`. Point to the pending payment created and updated in steps 6 and 7 and the charger status transitions in steps 9 and 10 as trigger evidence. The SQL files and recorded evidence in the repository provide the source and broader coverage.

## Close the demonstration

Sign out and close any private files. For another local rehearsal, keep the history and choose a new suffix. Record the environment, role and observed outcome separately for each walkthrough. [Original team repository](https://github.com/22322973/ev-charging-db) · [Academic requirements checklist](ACADEMIC_REQUIREMENTS_CHECKLIST.md)
