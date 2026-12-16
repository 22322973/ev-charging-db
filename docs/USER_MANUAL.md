# User manual

Sign in using the account assigned by your administrator. The sidebar lists the screens available to your role. **My profile** shows your account information and **Sign out** ends your session. On a small screen, use **Open navigation** to show the sidebar.

## Screens and access

| Screen | Administrator | Employee | Technician | Customer |
| --- | --- | --- | --- | --- |
| Dashboard | System metrics and activity | Operational metrics and activity | Charger and maintenance overview | Own energy, charges, payments and activity |
| Garages | Add, edit and delete empty garages | Add and edit | | |
| Chargers | Register, edit, change status and delete unused chargers | Register, edit and change status | View chargers and change status | |
| Users and Roles | Create, edit, assign roles, deactivate and delete eligible accounts | | | |
| Vehicles | Register, edit, remove eligible vehicles and view history | Register, edit, remove eligible vehicles and view history | | Own vehicles and their history |
| Tariffs | Create, edit and remove unused scheduled tariffs | View pricing | | |
| Charging sessions | Register sessions, correct pending charges, record payments and remove pending sessions | Register sessions, correct pending charges and record payments | | Register and view own sessions and record own payments |
| Payments | View and record | View and record | | View and record own payments |
| Maintenance | Open, edit, close and delete eligible issues | Open, edit and close | Open, edit and close | |
| Reports | SQL reports and monthly procedure | SQL reports and monthly procedure | | |
| Profile | Own account | Own account | Own account | Own account |

Search and filtering run against stored records. Use **Apply filters** to update results, **Clear** to reset them and **Previous** or **Next** to browse the results. **Edit** opens the selected record in the form. Destructive operations ask for confirmation, and the application reports validation and database errors after submitting a form.

On the dashboard, change the monthly metric to inspect revenue, energy, or sessions. **View monthly values** opens the underlying values in a table. Keyboard users can move to the main area with the **Skip to main content** link and focus scrollable tables when they need to inspect more columns.

## Register and pay for a charging session

1. Open **Charging sessions** and select an available charger. Operators also select the session customer. If you choose a vehicle, it must belong to that customer.
2. Enter start and end times and the energy used. The session cannot overlap another session on that charger or vehicle. An energy tariff must cover the start date.
3. Open **Details** for the session ID to see the duration, tariff, billed amount and payment status. Staff can correct energy while payment is pending, and the amount follows the original tariff.
4. Open **Payments** or use **Record payment** on the session. Choose **Card**, **App**, or **Invoice** and confirm. These methods record academic payment entries. A paid entry keeps its original method and timestamp.

## Manage charger availability

Report hardware faults in **Maintenance** with the charger, issue description, and report date. Opening an issue changes its charger status to Maintenance. Use **Close** and enter any resolution cost once work is complete. A charger returns to Available when its last open issue closes. Charger service and session history remain visible after a charger is marked Offline.

## Manage prices and accounts

An administrator schedules prices in **Tariffs** using an effective date and a nonnegative price per kWh. A change to the terms must preserve recorded billing. An administrator can create or deactivate accounts under **Users** and review each role under **Roles**. New passwords require 12 to 128 characters. Deactivate accounts with operational history so their linked records remain accessible to authorized staff.

## Run a management report

Administrators and employees can choose a report from **Reports**. The report table shows the current database results. **View SQL** displays the statement for the selected report. To run the stored procedure, select **Monthly revenue by garage**, enter a year and month, and choose **Run report**.

## Troubleshooting

An access-restricted page means the signed-in role cannot open the screen. A missing-record page can also mean the current customer does not own it. For an expired form, reload the page and submit it again.
