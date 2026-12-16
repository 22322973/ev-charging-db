import os
from pathlib import Path
from platform import system
from uuid import uuid4

import pytest

from conftest import fetch, write


pytestmark = [pytest.mark.mysql, pytest.mark.browser]
SCREENSHOTS = Path(__file__).resolve().parents[1] / "screenshots"

ADMIN_PAGES = {
    "/dashboard": "dashboard",
    "/garages": "garages",
    "/chargers": "chargers",
    "/users": "users",
    "/roles": "roles",
    "/vehicles": "vehicles",
    "/tariffs": "tariffs",
    "/sessions": "sessions",
    "/payments": "payments",
    "/maintenance": "maintenance",
    "/reports": "reports",
    "/profile": "profile",
}


@pytest.fixture(scope="session")
def browser():
    playwright = pytest.importorskip("playwright.sync_api")
    default_channel = "msedge" if system() == "Windows" else None
    channel = os.environ.get("EV_QA_BROWSER_CHANNEL") or default_channel
    with playwright.sync_playwright() as driver:
        instance = driver.chromium.launch(channel=channel)
        try:
            yield instance
        finally:
            instance.close()


def capture(page, name, request):
    if request.config.getoption("--screenshots"):
        SCREENSHOTS.mkdir(exist_ok=True)
        page.evaluate("document.fonts.ready")
        page.screenshot(path=SCREENSHOTS / f"{name}.png", animations="disabled")


def open_page(page, url, expected=200):
    response = page.goto(url)
    assert response.status == expected, url
    return response


def log_in(page, account, base_url):
    page.locator('input[name="username"]').fill(account["username"])
    page.locator('input[name="password"]').fill(account["password"])
    page.locator('form:has(input[name="username"]) button[type="submit"]').click()
    page.wait_for_url(f"{base_url}/dashboard")


def track_client_errors(page):
    failures = []
    page.on("pageerror", lambda exc: failures.append(str(exc)))
    page.on(
        "response",
        lambda resp: failures.append(f"asset {resp.status} at {resp.url}")
        if "/static/" in resp.url and resp.status >= 400 else None,
    )
    page.on(
        "requestfailed",
        lambda req: failures.append(f"asset request failed at {req.url}")
        if "/static/" in req.url and req.failure != "net::ERR_ABORTED" else None,
    )
    return failures


def test_desktop_navigation_charts_and_error_pages(browser, live_url, demo_users, request):
    context = browser.new_context(viewport={"width": 1440, "height": 1024}, reduced_motion="reduce")
    try:
        page = context.new_page()
        failures = track_client_errors(page)
        open_page(page, f"{live_url}/login")
        assert page.locator('input[name="username"]').is_visible()
        capture(page, "login", request)
        log_in(page, demo_users["admin"], live_url)
        for path, name in ADMIN_PAGES.items():
            if path != "/dashboard":
                link = page.locator(f'aside a[href="{path}"]').first
                assert link.is_visible(), path
                link.click()
                page.wait_for_url(f"{live_url}{path}")
            assert page.locator("main h1").is_visible(), path
            assert page.locator("body").evaluate("(body) => body.scrollWidth") <= 1440, path
            if path == "/dashboard":
                chart = page.locator("canvas").first
                chart.wait_for()
                page.wait_for_function(
                    """() => [...document.querySelectorAll('canvas')]
                        .some(canvas => window.Chart && Chart.getChart(canvas)?.data.datasets.length > 0)"""
                )
                page.locator("#activity-metric").select_option("energy")
                page.wait_for_function(
                    """() => Chart.getChart('activity-chart').data.datasets[0].label === 'Energy (kWh)'"""
                )
                page.locator("#activity-metric").select_option("revenue")
                chart.hover()
                if request.config.getoption("--screenshots"):
                    page.locator(".chart-grid").screenshot(path=SCREENSHOTS / "dashboard-charts.png")
                page.evaluate("window.scrollTo(0, 0)")
            capture(page, name, request)
        open_page(page, f"{live_url}/page-not-found", expected=404)
        capture(page, "error-404", request)
        assert not failures
    finally:
        context.close()


def test_desktop_search_filters_pagination_and_form(browser, live_url, demo_users, sql):
    prefix = f"QA Browser {uuid4().hex[:8]}"
    context = browser.new_context(viewport={"width": 1440, "height": 1024})
    try:
        page = context.new_page()
        open_page(page, f"{live_url}/login")
        log_in(page, demo_users["admin"], live_url)
        for index in range(35):
            write(sql, "INSERT INTO garages (name, city) VALUES (%s, 'Nicosia')", (f"{prefix} {index:02}",))
        open_page(page, f"{live_url}/garages")
        search = page.locator('form[method="get" i] input[name="q"]')
        search.fill(prefix)
        search.press("Enter")
        page.wait_for_url("**/garages?*")
        table = page.locator("main table")
        assert prefix in table.inner_text()
        next_page = page.locator('a[href*="page=2"]').first
        assert next_page.is_visible()
        before = table.inner_text()
        next_page.click()
        page.wait_for_url("**/garages?*page=2*")
        assert prefix in table.inner_text()
        assert table.inner_text() != before
        add_form = page.locator('form[action="/garages/add"]')
        if not add_form.is_visible():
            page.get_by_role("button", name="Add garage").click()
        add_form.locator('input[name="name"]').fill(f"{prefix} submitted")
        add_form.locator('input[name="city"]').fill("Nicosia")
        add_form.locator('button[type="submit"]').click()
        page.wait_for_url("**/garages")
        assert page.get_by_role("status").get_by_text("Garage added.").is_visible()
        search.fill(f"{prefix} submitted")
        search.press("Enter")
        page.wait_for_url("**/garages?*")
        assert page.get_by_text(f"{prefix} submitted").first.is_visible()
        row = page.get_by_role("row", name=f"{prefix} submitted", exact=False)
        row.get_by_role("button", name="Delete").click()
        page.get_by_role("dialog").get_by_role("button", name="Cancel").click()
        assert row.is_visible()
        row.get_by_role("button", name="Delete").click()
        page.get_by_role("dialog").get_by_role("button", name="Confirm").click()
        page.wait_for_url("**/garages")
        assert page.get_by_text("Garage deleted.").first.is_visible()
        open_page(page, f"{live_url}/chargers")
        status = page.locator('form[method="get" i] select[name="status"]')
        status.select_option("offline")
        status.locator('xpath=ancestor::form').locator('button[type="submit"]').click()
        page.wait_for_url("**/chargers?*status=offline*")
        assert "Offline" in page.locator("main table").inner_text() or "offline" in page.locator("main table").inner_text()
    finally:
        context.close()
        fetch(sql, "DELETE FROM garages WHERE name LIKE %s", (f"{prefix}%",))


def test_mobile_customer_dashboard_and_forbidden_page(browser, live_url, demo_users, request):
    context = browser.new_context(
        viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=1
    )
    try:
        page = context.new_page()
        failures = track_client_errors(page)
        open_page(page, f"{live_url}/login")
        capture(page, "login-mobile", request)
        log_in(page, demo_users["customer"], live_url)
        assert page.locator("body").evaluate("(body) => body.scrollWidth") <= 390
        capture(page, "dashboard-mobile", request)
        menu = page.get_by_role("button", name="Open navigation")
        menu.click()
        assert menu.get_attribute("aria-expanded") == "true"
        page.get_by_role("link", name="Vehicles").click()
        page.wait_for_url(f"{live_url}/vehicles")
        for path in ("/vehicles", "/sessions", "/payments", "/profile"):
            open_page(page, f"{live_url}{path}")
            assert page.locator("main h1").is_visible()
            assert page.locator("body").evaluate("(body) => body.scrollWidth") <= 390, path
        open_page(page, f"{live_url}/users", expected=403)
        capture(page, "error-403", request)
        assert not failures
    finally:
        context.close()
