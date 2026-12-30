"""Browser tests. They need the built dashboard (npm run build) and Chromium
(python -m playwright install chromium); without the build they are skipped."""
import socket
import threading
import time

import pytest
import uvicorn

from api import FRONTEND, create_app

playwright_api = pytest.importorskip("playwright.sync_api")
expect = playwright_api.expect
pytestmark = pytest.mark.skipif(not FRONTEND.exists(), reason="Run `npm run build` in frontend first")


@pytest.fixture(scope="module")
def url():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(seed=1), port=port, log_level="error"))
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join()


@pytest.fixture(scope="module")
def browser():
    with playwright_api.sync_playwright() as p:
        chromium = p.chromium.launch()
        yield chromium
        chromium.close()


@pytest.fixture
def page(browser, url):
    page = browser.new_page(viewport={"width": 1360, "height": 850})
    page.goto(url)
    page.get_by_role("button", name="Clear all events").click()
    expect(page.get_by_text("No events yet")).to_be_visible()
    yield page
    page.close()


@pytest.mark.parametrize("name,score,action", [
    ("Normal payment", "0", "Allow"),
    ("Genuine large payment", "150", "Allow"),
    ("Scam call", "850", "Block + Case"),
    ("Mule ring", "1000", "Block + Case"),
    ("Structuring", "320", "Alert"),
    ("Account takeover", "550", "Step-up"),
    ("High-risk payee", "750", "Hold"),
])
def test_scenario_button_shows_decision(page, name, score, action):
    page.get_by_role("button", name=name, exact=True).click()
    expect(page.get_by_test_id("score")).to_have_text(score)
    expect(page.get_by_test_id("action")).to_have_text(action)


def test_scam_call_shows_reasons_and_comparison(page):
    page.get_by_role("button", name="Scam call").click()
    expect(page.get_by_text("Remote-access tool is active")).to_be_visible()
    compare = page.get_by_test_id("compare")
    expect(compare).to_contain_text("Device alone350Alert")
    expect(compare).to_contain_text("FRM alone250Allow")
    expect(compare).to_contain_text("One engine850Block + Case")


def test_close_case(page):
    page.get_by_role("button", name="Scam call").click()
    page.get_by_role("button", name="Cases (1 open)").click()
    page.get_by_role("button", name="Close as fraud").click()
    expect(page.get_by_text("Closed as fraud.")).to_be_visible()
    expect(page.get_by_role("button", name="Cases (0 open)")).to_be_visible()


def test_live_events_start_and_pause(page):
    rows = page.locator(".row")
    page.get_by_role("button", name="Start live events").click()
    expect(rows).to_have_count(2, timeout=8000)
    page.get_by_role("button", name="Pause live events").click()
    page.wait_for_timeout(300)
    count = rows.count()
    page.wait_for_timeout(2500)
    assert rows.count() == count


def test_message_when_server_is_down(page):
    page.route("**/api/**", lambda route: route.abort())
    page.get_by_role("button", name="Scam call").click()
    expect(page.get_by_role("alert")).to_contain_text("not responding")
