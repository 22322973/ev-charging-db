"""Database-driven KPI, chart and academic report queries."""
from datetime import date

from flask import abort, current_app, g, render_template, request

from auth import login_required, require_roles
from db import call, get_db, one, query

CHARGER_COUNTS = """
SELECT COUNT(*) AS chargers,
       COUNT(CASE WHEN status = 'available' THEN 1 END) AS available,
       COUNT(CASE WHEN status = 'in_use' THEN 1 END) AS occupied,
       COUNT(CASE WHEN status = 'maintenance' THEN 1 END) AS maintenance,
       COUNT(CASE WHEN status = 'offline' THEN 1 END) AS offline
FROM chargers
"""
SESSION_TOTALS = """
SELECT COUNT(*) AS sessions, COALESCE(SUM(s.energy_kwh), 0) AS energy,
       COALESCE(AVG(s.duration_hours), 0) AS duration, COALESCE(SUM(s.cost), 0) AS billed,
       COALESCE(SUM(CASE WHEN p.status = 'paid' THEN p.amount END), 0) AS collected,
       COALESCE(SUM(CASE WHEN p.status IN ('pending', 'failed') THEN p.amount END), 0) AS outstanding
FROM sessions s LEFT JOIN payments p ON p.session_id = s.session_id
"""
SESSION_MONTHS = """
SELECT LEFT(s.start_time, 7) AS month, COUNT(*) AS sessions,
       SUM(s.energy_kwh) AS energy, SUM(s.cost) AS billed
FROM sessions s
{where}
GROUP BY LEFT(s.start_time, 7) ORDER BY month DESC LIMIT 12
"""
PAYMENT_MONTHS = """
SELECT LEFT(p.paid_at, 7) AS month, SUM(p.amount) AS collected
FROM payments p JOIN sessions s ON s.session_id = p.session_id
WHERE p.status = 'paid' AND p.paid_at IS NOT NULL {scope}
GROUP BY LEFT(p.paid_at, 7) ORDER BY month DESC LIMIT 12
"""
MONTHLY_REVENUE_SELECT = """
SELECT g.name AS garage, COUNT(s.session_id) AS sessions,
       ROUND(SUM(s.energy_kwh), 2) AS kwh, ROUND(SUM(s.cost), 2) AS revenue
FROM sessions s JOIN chargers c ON c.charger_id = s.charger_id
JOIN garages g ON g.garage_id = c.garage_id
WHERE YEAR(s.start_time) = %s AND MONTH(s.start_time) = %s
GROUP BY g.garage_id, g.name ORDER BY revenue DESC
"""

REPORTS = {
    "monthly": (
        "Monthly charging activity", "Compare billed charges, energy and session volume by charging month.",
        "SELECT month, sessions, kwh AS energy_kwh, revenue AS billed FROM v_monthly_revenue ORDER BY month DESC",
    ),
    "garage-energy": (
        "Energy and revenue by garage", "Compare throughput, average charging duration and billed totals across sites.",
        """SELECT g.name AS garage, COUNT(s.session_id) AS sessions,
                  COALESCE(SUM(s.energy_kwh), 0) AS energy_kwh,
                  ROUND(AVG(s.duration_hours), 2) AS mean_hours,
                  COALESCE(SUM(s.cost), 0) AS billed
           FROM garages g LEFT JOIN chargers c ON c.garage_id = g.garage_id
           LEFT JOIN sessions s ON s.charger_id = c.charger_id
           GROUP BY g.garage_id, g.name ORDER BY energy_kwh DESC, g.name""",
    ),
    "charger-usage": (
        "Charger utilization", "Rank charge points by recorded charging hours and session volume.",
        """SELECT c.charger_id, g.name AS garage, c.status, COUNT(s.session_id) AS sessions,
                  COALESCE(SUM(s.duration_hours), 0) AS recorded_hours
           FROM chargers c JOIN garages g ON g.garage_id = c.garage_id
           LEFT JOIN sessions s ON s.charger_id = c.charger_id
           GROUP BY c.charger_id, g.name, c.status
           ORDER BY recorded_hours DESC, sessions DESC, c.charger_id LIMIT 100""",
    ),
    "duration": (
        "Average duration by charger type", "Compare typical charging time for different connector types.",
        """SELECT c.charger_type, COUNT(*) AS sessions, ROUND(AVG(s.duration_hours), 2) AS mean_hours
           FROM sessions s JOIN chargers c ON c.charger_id = s.charger_id
           GROUP BY c.charger_type ORDER BY mean_hours DESC, c.charger_type""",
    ),
    "customers": (
        "Highest-energy customers", "Rank up to 100 customers above the average customer energy total.",
        """SELECT u.user_id, u.name AS customer, COUNT(*) AS sessions, SUM(s.energy_kwh) AS energy_kwh
           FROM sessions s JOIN users u ON u.user_id = s.user_id
           JOIN roles r ON r.role_id = u.role_id AND r.role_name = 'customer'
           GROUP BY u.user_id, u.name
           HAVING SUM(s.energy_kwh) > (SELECT AVG(t.energy) FROM (
               SELECT SUM(s2.energy_kwh) AS energy FROM sessions s2
               JOIN users u2 ON u2.user_id = s2.user_id
               JOIN roles r2 ON r2.role_id = u2.role_id AND r2.role_name = 'customer'
               GROUP BY s2.user_id
           ) t)
           ORDER BY energy_kwh DESC, u.user_id LIMIT 100""",
    ),
    "payments": (
        "Payments and outstanding balances", "Distinguish collected payments from pending or failed records.",
        """SELECT status, COUNT(*) AS records, SUM(amount) AS total_amount,
                  SUM(CASE WHEN status <> 'paid' THEN amount ELSE 0 END) AS outstanding
           FROM payments GROUP BY status ORDER BY status""",
    ),
    "maintenance": (
        "Maintenance cost by garage", "Compare recorded costs and open work orders by site.",
        """SELECT g.name AS garage, COUNT(m.maintenance_id) AS work_orders,
                  COUNT(CASE WHEN m.maintenance_id IS NOT NULL AND m.resolved_on IS NULL THEN 1 END) AS open_issues,
                  COALESCE(SUM(m.cost), 0) AS recorded_cost
           FROM garages g LEFT JOIN chargers c ON c.garage_id = g.garage_id
           LEFT JOIN maintenance m ON m.charger_id = c.charger_id
           GROUP BY g.garage_id, g.name ORDER BY recorded_cost DESC, g.name""",
    ),
    "peaks": (
        "Peak charging hours", "Identify the clock hours with the most session starts.",
        """SELECT HOUR(start_time) AS hour_of_day, COUNT(*) AS sessions,
                  ROUND(AVG(energy_kwh), 2) AS mean_kwh
           FROM sessions GROUP BY HOUR(start_time) ORDER BY sessions DESC, hour_of_day""",
    ),
    "status": (
        "Charger status distribution", "Track the current availability and service status of the charge points.",
        "SELECT status, COUNT(*) AS chargers FROM v_charger_status GROUP BY status ORDER BY chargers DESC, status",
    ),
    "collected": (
        "Collections by payment month", "Track paid amounts by payment date independently of the session date.",
        """SELECT LEFT(paid_at, 7) AS month, COUNT(*) AS payments, SUM(amount) AS collected
           FROM payments WHERE status = 'paid' AND paid_at IS NOT NULL
           GROUP BY LEFT(paid_at, 7) ORDER BY month DESC""",
    ),
}


def _metric(label, value, icon, suffix=""):
    display = f"{value:,.2f}" if not isinstance(value, int) else f"{value:,}"
    return {"label": label, "value": display, "icon": icon, "suffix": suffix}


def _activity(user_id=None):
    scoped = user_id is not None
    args = (user_id,) if scoped else ()
    totals = one(SESSION_TOTALS + (" WHERE s.user_id = %s" if scoped else ""), args)
    sessions = query(SESSION_MONTHS.format(where="WHERE s.user_id = %s" if scoped else ""), args)
    payments = query(PAYMENT_MONTHS.format(scope="AND s.user_id = %s" if scoped else ""), args)
    session_months = {row["month"]: row for row in sessions}
    payment_months = {row["month"]: row for row in payments}
    months = sorted(session_months.keys() | payment_months.keys())[-12:]
    trend = {
        "labels": months,
        "billed": [float(session_months.get(month, {}).get("billed") or 0) for month in months],
        "collected": [float(payment_months.get(month, {}).get("collected") or 0) for month in months],
        "energy": [float(session_months.get(month, {}).get("energy") or 0) for month in months],
        "sessions": [session_months.get(month, {}).get("sessions", 0) for month in months],
    }
    return totals, trend


@login_required
def dashboard():
    role = g.user["role_name"]
    customer = role == "customer"
    technical = role == "technician"
    metrics = []
    statuses = None
    trend = None
    recent = []
    if not customer:
        chargers = one(CHARGER_COUNTS)
        garages = one("SELECT COUNT(*) AS total FROM garages")
        maintenance = one(
            """SELECT COUNT(CASE WHEN resolved_on IS NULL THEN 1 END) AS open_issues,
                      COALESCE(SUM(cost), 0) AS cost FROM maintenance"""
        )
        metrics.extend([
            _metric("Garages", garages["total"], "warehouse"),
            _metric("Chargers", chargers["chargers"], "plug"),
            _metric("Available chargers", chargers["available"], "circle-check"),
            _metric("Occupied chargers", chargers["occupied"], "activity"),
            _metric("Chargers in maintenance", chargers["maintenance"], "wrench"),
            _metric("Open maintenance issues", maintenance["open_issues"], "clipboard-list"),
            _metric("Maintenance costs", maintenance["cost"], "wallet"),
        ])
        statuses = [chargers[key] for key in ("available", "occupied", "maintenance", "offline")]
    if not technical:
        user_id = g.user["user_id"] if customer else None
        totals, trend = _activity(user_id)
        if customer:
            vehicles = one("SELECT COUNT(*) AS total FROM vehicles WHERE user_id = %s", (user_id,))
        else:
            vehicles = one("SELECT COUNT(*) AS total FROM vehicles")
            users = one(
                """SELECT COUNT(*) AS total FROM users u JOIN roles r ON r.role_id = u.role_id
                   WHERE r.role_name = 'customer'"""
            )
            metrics.append(_metric("Customers", users["total"], "users"))
        activity_metrics = [
            _metric("Charging sessions", totals["sessions"], "zap"),
            _metric("Energy delivered", totals["energy"], "battery-charging", "kWh"),
            _metric("Billed charges", totals["billed"], "receipt"),
            _metric("Payments collected", totals["collected"], "wallet"),
            _metric("Outstanding payments", totals["outstanding"], "clock"),
            _metric("Average duration", totals["duration"], "timer", "h"),
            _metric("Vehicles", vehicles["total"], "car-front"),
        ]
        metrics = activity_metrics[:4] + metrics + activity_metrics[4:]
        recent = query(
            """SELECT session_id, garage, charger_type, start_time, energy_kwh, cost, payment_status
               FROM v_session_details"""
            + (" WHERE user_id = %s" if customer else "")
            + " ORDER BY start_time DESC, session_id DESC LIMIT 6",
            (user_id,) if customer else (),
        )
    return render_template("dashboard.html", metrics=metrics, statuses=statuses, trend=trend, recent=recent)


@require_roles("admin", "employee")
def reports():
    selected = request.args.get("report", "monthly")
    today = date.today()
    year, month = today.year, today.month
    if selected == "monthly-procedure":
        try:
            year = int(request.args.get("year", year))
            month = int(request.args.get("month", month))
            if year < 1000:
                raise ValueError
            date(year, month, 1)
        except (ValueError, OverflowError):
            abort(400, description="Choose a valid report year and month.")
        columns = ["garage", "sessions", "kwh", "revenue"]
        title = "Monthly revenue by garage"
        if current_app.config["APP_READ_ONLY"]:
            sql = MONTHLY_REVENUE_SELECT
            rows = query(sql, (year, month))
            description = "Compare billed charges by garage for the selected charging month."
        else:
            with get_db().cursor() as cursor:
                result_sets, _ = call(cursor, "sp_monthly_revenue", (year, month))
            rows = result_sets[0]
            description = "Run the stored procedure for the selected charging month."
            sql = "CALL sp_monthly_revenue(%s, %s);"
    else:
        if selected not in REPORTS:
            abort(404)
        title, description, sql = REPORTS[selected]
        with get_db().cursor() as cursor:
            cursor.execute(sql)
            columns = [item[0] for item in cursor.description]
            rows = cursor.fetchall()
    return render_template(
        "reports.html", catalog=REPORTS, selected=selected, title=title, description=description,
        sql=sql, columns=columns, rows=rows, year=year, month=month,
    )
