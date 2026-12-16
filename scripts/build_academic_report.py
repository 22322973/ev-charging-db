"""Build the editable CMPE344 report from project sources and captured evidence."""
from pathlib import Path
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "EV_Charging_CMPE344_Report.docx"
GITHUB_URL = "https://github.com/22322973/ev-charging-db"
TEAM = [
    ("Mohamed Abdalrahman", "22322973"),
    ("Mohammed Essam", "22306602"),
    ("FADHL AMEEN HASAN ALI AL-SHARIF", "22115538"),
    ("[Team member name]", "[Student number]"),
    ("[Team member name]", "[Student number]"),
]

SCREENS = [
    ("login.png", "Sign in", "main.py, auth.py", "login",
     "A username and a valid password establish an eight-hour signed session. Failed sign-in has one generic message."),
    ("dashboard.png", "Dashboard", "analytics.py", "dashboard",
     "The administrator dashboard reads network indicators and the latest session records from MySQL."),
    ("garages.png", "Garages", "garages.py", "list_garages",
     "The screen lists sites, supports record maintenance, and links to the chargers and statistics for a garage."),
    ("chargers.png", "Chargers", "chargers.py", "list_chargers",
     "Filter by garage or status and review power and utilization. Technicians have a limited status-edit workflow."),
    ("users.png", "Users", "users.py", "list_users",
     "Administrators maintain individual accounts, assign roles, and deactivate users with operational history."),
    ("roles.png", "Roles", "users.py", "list_roles",
     "The role list shows access descriptions and account counts derived from the roles and users tables."),
    ("vehicles.png", "Vehicles", "vehicles.py", "list_vehicles",
     "The list offers eligible vehicle updates and links to the vehicle charging history."),
    ("tariffs.png", "Tariffs", "tariffs.py", "list_tariffs",
     "Administrators maintain effective-date pricing. Referenced prices and their dates preserve the historical charge."),
    ("sessions.png", "Charging sessions", "database/sessions.py", "list_sessions",
     "Registration calls a MySQL procedure. The data trigger calculates duration, assigns a tariff, and opens a pending payment."),
    ("payments.png", "Payments", "payments.py", "list_payments",
     "The payment register shows recorded demonstration methods and statuses with owner-level visibility for customers."),
    ("maintenance.png", "Maintenance", "maintenance.py", "list_maintenance",
     "An open issue puts a charger in maintenance. Closing the final open issue releases a charger in maintenance."),
    ("reports.png", "Reports", "analytics.py", "reports",
     "Authorized staff can run ten live SQL summaries and the monthly revenue procedure."),
    ("profile.png", "Profile", "main.py", "profile",
     "The current account can read its own details and role."),
]

DOC = Document()
DOC.core_properties.title = "EV Charging Management System"
DOC.core_properties.subject = "CMPE344 Database Management Systems and Programming II"
SECTION = DOC.sections[0]
SECTION.left_margin = Inches(.72)
SECTION.right_margin = Inches(.72)
SECTION.top_margin = Inches(.68)
SECTION.bottom_margin = Inches(.62)
STYLE = DOC.styles["Normal"]
STYLE.font.name = "Calibri"
STYLE.font.size = Pt(11)
STYLE.font.color.rgb = RGBColor.from_string("233640")
for name, size, color in (("Title", 32, "123841"), ("Heading 1", 23, "123841"),
                          ("Heading 2", 16, "176650"), ("Heading 3", 12, "176650")):
    style = DOC.styles[name]
    style.font.name = "Calibri"
    style.font.size = Pt(size)
    style.font.color.rgb = RGBColor.from_string(color)


def prose(text):
    return DOC.add_paragraph(text)


def link(paragraph, url):
    hyperlink = OxmlElement("w:hyperlink")
    relationship = paragraph.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    hyperlink.set(qn("r:id"), relationship)
    run = paragraph.add_run(url)
    run.font.color.rgb = RGBColor.from_string("0563C1")
    run.underline = True
    hyperlink.append(run._r)
    paragraph._p.append(hyperlink)


def heading(text, level=1, new_page=False):
    p = DOC.add_heading(text, level)
    if new_page:
        p.paragraph_format.page_break_before = True


def table(headers, rows, size=9):
    t = DOC.add_table(rows=1, cols=len(headers))
    t.style = "Light Shading Accent 1"
    for column, value in zip(t.rows[0].cells, headers):
        column.text = str(value)
    header = OxmlElement("w:tblHeader")
    t.rows[0]._tr.get_or_add_trPr().append(header)
    for row in rows:
        for column, value in zip(t.add_row().cells, row):
            column.text = str(value)
    for row in t.rows:
        for c in row.cells:
            for p in c.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(size)
    DOC.add_paragraph().paragraph_format.space_after = Pt(0)


def code(value):
    p = DOC.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    r = p.add_run(value)
    r.font.name = "Consolas"
    r.font.size = Pt(8)


def picture(relative, caption, max_width=6.9, max_height=4.75):
    path = ROOT / relative
    if not path.is_file():
        prose(f"Pending screenshot or diagram · {relative}")
        return
    with Image.open(path) as image:
        width, height = image.size
    ratio = min(max_width / width, max_height / height)
    p = DOC.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(path), width=Inches(width * ratio))
    p = DOC.add_paragraph(caption, "Caption")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER


def excerpt(relative, function, limit=7):
    file = relative
    if function == "login":
        file = "auth.py"
    source = (ROOT / file).read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(source):
        if re.match(rf"\s*def {re.escape(function)}\(", line):
            body = []
            for item in source[i:i + limit]:
                if body and (not item or item.startswith("@") or item.lstrip().startswith("def ")):
                    break
                body.append(item.lstrip() if not body else item)
            code("\n".join(body))
            return


def markdown_excerpt(path, start=None):
    """Import the tables, code blocks and text in the project evidence."""
    items = (ROOT / path).read_text(encoding="utf-8").splitlines()
    active = start is None
    in_code = False
    snippet = []
    cells = []

    def flush():
        if cells:
            table(cells[0], cells[2:], size=8)
            cells.clear()

    for line in items:
        if not active:
            if line == start:
                active = True
            else:
                continue
        if line.startswith("```"):
            if in_code:
                code("\n".join(snippet))
                snippet.clear()
            in_code = not in_code
        elif in_code:
            snippet.append(line)
        elif line.startswith("|"):
            cells.append([token.strip().strip("`") for token in re.split(r"(?<!\\)\|", line)[1:-1]])
        else:
            flush()
            if line.startswith("## "):
                heading(line[3:], 3)
            elif line.startswith("### "):
                heading(line[4:], 3)
            elif line and not line.startswith("# "):
                clean = re.sub(r"\[([^]]+)\]\(([^)]+)\)", r"\1 (\2)", line).replace("`", "")
                prose(clean)
    flush()


footer = SECTION.footer.paragraphs[0]
footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
footer.add_run("CMPE344  /  DECEMBER 2026     ")
field = OxmlElement("w:fldSimple")
field.set(qn("w:instr"), "PAGE")
footer._p.append(field)

p = prose("CYPRUS INTERNATIONAL UNIVERSITY")
p.paragraph_format.space_before = Pt(105)
p.runs[0].bold = True
DOC.add_heading("EV Charging\nManagement System", 0)
prose("Database Management Systems and Programming II  ·  CMPE344")
prose("Instructor  ·  Prof. Dr. Melike Şah Direkoğlu")
prose("December 2026")
prose("Term project weighting 15% ? Report due December 20 ? Presentations December 21?30")
table(("Project member", "Student number"), TEAM, size=11)
prose("The instructor’s brief gives a maximum group size of both four and five. The confirmed limit and the remaining editable entries are pending.")
DOC.add_page_break()

heading("1. Introduction")
prose("Residential charging networks need a reliable record of charging activity, operational availability, price history and collected payments. The project implements a web interface over the team's MySQL data model so users can retrieve authorized records and staff can manage the network and reconcile charges.")
prose("The scope covers residential garages, charge points, people and vehicles, effective-date tariffs, historical charging sessions, simulated payment records, and service issues. Charger status is a database value updated by staff and maintenance procedures. The system assumes a recorded tariff per charge and a single payment record per session. A customer retains control of their privately scoped history.")
table(("Role", "Main responsibility"), (
    ("Admin", "System, accounts and role assignment, reports and operations"),
    ("Employee", "Operational assets, vehicles, charging and payment recording"),
    ("Technician", "Charger status and maintenance"),
    ("Customer", "Own vehicles, sessions, payments and profile"),
))
prose("The three confirmed students appear on the cover. The source export attributes database work to Mohamed Abdalrahman and backend, website and database work to Mohammed Essam. Other contribution descriptions await confirmation.")

heading("2. Database")
prose("The local runtime catalog on MySQL 8.4.13 lists nine InnoDB tables, three views, four procedures, two functions, nine triggers, nine primary keys, ten foreign keys, five unique constraints and fourteen checks. The original schema contributes seven triggers. Integrity migration 001 adds two guards, three checks, and a charger time-interval index.")
picture("docs/diagrams/er-diagram.png", "Figure 1. Physical relationships and attributes in the nine-table MySQL schema.", max_height=5.1)
prose("The original residential sessions dataset is attributed to the Trondheim data from Sørensen, Lindberg, Sartori and Andresen, DOI 10.1016/j.dib.2021.107105. The legacy loader stages semicolon-delimited text, parses dates and decimal values, maps user and garage codes, and filters incomplete or invalid records. Synthetic generation provides accounts, chargers, assignments, vehicles, tariffs, payment statuses and maintenance. The exact CSV and the shared import count are pending confirmation.")
prose("The verified local fixture has 4 roles, 3 garages, 2 tariffs, 5 users, 7 chargers, 3 vehicles, 14 sessions, 14 payments and 3 maintenance records. Published dataset counts describe a different scope.")
prose("Atomic attributes and single-column primary keys satisfy the usual 1NF and 2NF checks. Entity attributes are separated by responsibility. Session duration and cost are materialized from dates, tariff and energy. Payment amount records the session charge for collection. Historical-rate protection and synchronization reduce the associated update anomalies. Details follow in Appendix A.")
heading("2.1 DDL, DML and database integrity", 2)
prose("The complete DDL, legacy DML and migration are in database/ev_charging_final.sql, database/person2_import_and_data.sql and migrations/001_integrity.sql. The local harness runs schema setup and synthetic fixture loading separately from shared infrastructure.")
code("INSERT INTO garages (name) VALUES ('Evidence DML');\nUPDATE garages SET city = 'Nicosia' WHERE garage_id = <inserted ID>;\nDELETE FROM garages WHERE garage_id = <inserted ID>;")
prose("The local test inserted the garage, retrieved the updated city and deleted one row. Another insert returned the default city Trondheim. Rolling back a temporary garage left zero matching rows. Concurrent transactions submitted the same charger and interval and MySQL stored one session.")
heading("2.2 Database programs and verified outputs", 2)
table(("Program", "Observed execution"), (
    ("sp_register_session", "Returned the new session ID; inserted duration of 3.00 hours, tariff 1 and charge 3.50"),
    ("sp_pay_session", "Set status to paid, recorded card method and populated timestamp; duplicate rejected"),
    ("sp_monthly_revenue", "One March 2025 evidence session, 20.00 kWh, 5.60 billed"),
    ("sp_close_maintenance", "Released the charger after its last issue closed; accepted unknown cost"),
    ("fn_user_total_kwh", "Returned 222.60 kWh for evidence customer"),
    ("fn_garage_revenue", "Returned 5.60 for 2025 evidence garage"),
    ("trg_sessions_bi and trg_sessions_ai_payment", "Calculated bill and inserted linked pending payment"),
    ("trg_sessions_bu and trg_sessions_au_payment", "Updated pending session and payment to 5.60"),
    ("trg_sessions_bi_check_charger", "Unavailable and overlapping charger intervals rejected"),
    ("trg_maintenance_ai and trg_maintenance_au", "Status moved to maintenance and then available"),
    ("trg_maintenance_bu_guard and trg_tariffs_bu_guard", "Reopening an issue and changing a referenced price rejected"),
))
prose("The full example calls, parameter types, affected tables, source locations and observed outputs for all programs appear in docs/database-operations.md and docs/database-evidence.md. The DDL defines all three views v_session_details, v_charger_status and v_monthly_revenue, each exercised in the local evidence.")
heading("2.3 Statistical queries", 2)
prose("The app runs ten report queries and a separate monthly revenue procedure. The original SQL file also provides fifteen queries that were independently executed. The synthetic snapshot had 14 sessions, 446.40 kWh, a mean duration of 1.80 hours, 151.78 billed, 116.01 collected, and 35.77 outstanding. Appendix B contains each web report query, purpose and actual result rows.")

heading("3. Software", new_page=True)
picture("docs/diagrams/architecture.png", "Figure 2. Browser, Flask application and MySQL database.", max_height=2.2)
prose("Flask handles authentication, validation and page routing. Jinja renders the responsive Bootstrap application. Chart.js draws data supplied from MySQL. The browser does not connect directly to the database.")
prose("config.py validates required environment fields and constructs a PyMySQL connection configuration. db.py opens one connection per Flask context, executes bound statements, and rolls back failed write transactions. The stored procedure helper drains procedure result sets before reading the session ID returned by MySQL.")
excerpt("db.py", "get_db")
prose("Werkzeug verifies compatible password hashes. The application reads role and active status from MySQL each request. Global CSRF protection covers writes and sign-out. The secure production session cookie and user-scoped record queries protect access and history.")
heading("3.1 Verification and release", 2)
qa = ROOT / "docs" / "test-execution.txt"
if qa.is_file():
    lines = qa.read_text(encoding="utf-8").splitlines()
    result = next((line.strip() for line in reversed(lines) if re.search(r"\d+ passed", line)), None)
    if result:
        code(result)
prose("Pytest verifies startup configuration, authenticated roles, customer ownership, validation, critical CRUD, transactional integrity and report rendering. Browser automation exercises the app over loopback HTTP using Edge in desktop and mobile layouts. Evidence and exact commands are in docs/TEST_EVIDENCE.md.")
picture("screenshots/development-playwright.png", "Figure 3. Playwright Trace Viewer replay of the actual local health and login checks.", max_height=3.45)
prose("Railway deployment is prepared with a Python container and Gunicorn on the injected port. The environment uses restricted access to the existing MySQL instance, a generated secret and a healthcheck. The public URL, shared migration, authorization and release verification are pending.")
heading("3.2 Screen and implementation evidence", 2)
for i, (filename, label, file, function, purpose) in enumerate(SCREENS, 4):
    if i != 4:
        DOC.add_page_break()
    heading(label, 3)
    prose(purpose)
    picture("screenshots/" + filename, f"Figure {i}. {label} on the running application with synthetic records.", max_height=4.85)
    prose(f"Implementation · {file} · {function}()")
    excerpt(file, function)

DOC.add_page_break()
heading("Dashboard charts and mobile evidence", 2)
picture("screenshots/dashboard-charts.png", "Interactive monthly activity and charger-status charts.", max_height=3.0)
picture("screenshots/dashboard-mobile.png", "Responsive customer dashboard with account-scoped metrics.", max_height=4.2)
DOC.add_page_break()
heading("4. GitHub")
link(prose(""), GITHUB_URL)
prose("The repaired project is integrated locally on the improved-version branch, based on the original team history. The branch is ready for team review before publication.")
prose("The source tree contains feature modules, Flask templates, static assets, database SQL, migration, tests, screenshots and documentation. README.md documents installation and test commands. docs/DEPLOYMENT.md explains Railway setup and GitHub collaborator invitations.")
heading("5. Conclusion")
prose("The team schema now supports a MySQL-backed Flask application with role-scoped operational CRUD, statistical reporting, and an isolated academic demonstration. Verification covers stored programs, data integrity, transactional failures, and real desktop and mobile browser workflows. A guarded migration preserves operational and financial history in the local test schema.")
prose("The remaining academic work is to confirm group size and complete editable team rows, confirm approved collaboration, authorize the shared migration and deployment, and record the online verification. The existing schema has no technician assignment or charger-state timeline, and simulated payments are for academic demonstration.")
DOC.add_page_break()
heading("Appendix A. Relational model and data dictionary")
markdown_excerpt("docs/RELATIONAL_MODEL.md", "## Relational model")
DOC.add_page_break()
heading("Appendix B. Live report source and output")
markdown_excerpt("docs/report-evidence.md")
OUT.parent.mkdir(exist_ok=True)
DOC.save(OUT)
print(OUT.name)
