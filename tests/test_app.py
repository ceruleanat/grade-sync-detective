# grade-sync-detective/tests/test_app.py
import socket
import sys
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import MAX_BYTES, MAX_EDITS, app  # noqa: E402

client = TestClient(app)


@pytest.fixture(scope="module")
def site():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert time.monotonic() < deadline, "the demo server did not start in 10 seconds"
        time.sleep(0.02)
    yield f"http://127.0.0.1:{port}/"
    server.should_exit = True
    thread.join(timeout=10)


@pytest.fixture(scope="module")
def browser():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch()
        yield chromium
        chromium.close()


@pytest.fixture
def page(browser, site):
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    opened = context.new_page()
    opened.goto(site)
    yield opened
    context.close()


def expect(target):
    from playwright.sync_api import expect as playwright_expect

    return playwright_expect(target)


def badge(page, student_id):
    return page.locator(f"#student-{student_id} .badge")


def test_fix_and_sync_delivers_the_grade(page):
    page.click("#student-priya")
    expect(page.locator(".check")).to_have_count(6)
    expect(page.locator(".check.fail")).to_contain_text("20418")
    page.click("#fix")
    expect(badge(page, "priya")).to_have_text("Ready to sync")
    page.click("#sync")
    expect(badge(page, "priya")).to_have_text("Delivered")
    expect(page.locator("#records-score")).to_have_text("91")


def test_a_ready_grade_can_be_synced_from_its_own_path(page):
    page.click("#student-marcus")
    expect(page.locator("#records-score")).to_have_text("None yet")
    page.click("#fix")
    page.click("#sync-here")
    expect(badge(page, "marcus")).to_have_text("Delivered")


def test_refresh_restores_the_starting_school(page):
    page.click("#student-theo")
    page.click("#fix")
    expect(badge(page, "theo")).to_have_text("Ready to sync")
    page.reload()
    expect(badge(page, "theo")).to_have_text("Blocked")


def test_start_over_restores_the_starting_school(page):
    page.click("#student-theo")
    page.click("#fix")
    expect(badge(page, "theo")).to_have_text("Ready to sync")
    page.click("#reset")
    expect(badge(page, "theo")).to_have_text("Blocked")


def test_a_grade_typed_then_synced_in_one_click_is_delivered(page):
    page.click("#student-eli")
    page.fill("#field-score", "81")
    page.click("#sync", delay=150)
    expect(badge(page, "eli")).to_have_text("Delivered")


def test_a_refused_value_is_explained_and_put_back(page):
    page.click("#student-ava")
    page.fill("#field-score", "140")
    page.keyboard.press("Enter")
    expect(page.locator("#message")).to_contain_text("0 to 100")
    expect(page.locator("#field-score")).to_have_value("94")
    page.click("#sync")
    expect(page.locator("#runs li").first).to_contain_text("Sync 2")


def slow_replies(page, milliseconds):
    page.evaluate("""(wait) => {
        const send = window.fetch;
        window.fetch = async (...args) => {
            const reply = await send(...args);
            await new Promise((done) => setTimeout(done, wait));
            return reply;
        };
    }""", milliseconds)


def test_a_refusal_is_in_view_on_a_phone(page):
    page.set_viewport_size({"width": 390, "height": 844})
    page.click("#student-ava")
    page.fill("#field-score", "140")
    page.keyboard.press("Enter")
    expect(page.locator("#message")).to_contain_text("0 to 100")
    expect(page.locator("#message")).to_be_in_viewport(ratio=1)


@pytest.mark.parametrize("wait, key_delay", [(300, 120), (150, 0), (40, 60)])
def test_a_late_reply_leaves_typing_alone(page, wait, key_delay):
    page.click("#student-ava")
    slow_replies(page, wait)
    page.fill("#field-score", "81")
    page.click("#field-number")
    page.keyboard.press("Control+A")
    page.keyboard.type("20418", delay=key_delay)
    page.wait_for_timeout(wait + 100)
    expect(page.locator("#field-number")).to_have_value("20418")
    page.keyboard.press("Enter")
    expect(page.locator(".check.fail")).to_contain_text("20418")
    expect(page.locator("#field-score")).to_have_value("81")


def test_text_selected_before_a_late_reply_is_still_replaced(page):
    page.click("#student-ava")
    slow_replies(page, 200)
    page.fill("#field-score", "81")
    page.click("#field-number")
    page.keyboard.press("Control+A")
    expect(page.locator("#message")).to_contain_text("Gradebook updated")
    page.keyboard.type("20418")
    expect(page.locator("#field-number")).to_have_value("20418")


@pytest.mark.parametrize("wait", [0, 300])
def test_a_double_click_acts_once(page, wait):
    page.click("#student-theo")
    slow_replies(page, wait)
    page.dblclick("#fix")
    expect(page.locator("#message")).to_contain_text("Fixed for Theo")
    page.wait_for_timeout(wait * 2 + 100)
    expect(page.locator("#message")).to_contain_text("Fixed for Theo")
    page.dblclick("#sync")
    expect(page.locator("#message")).to_contain_text("2 delivered")
    page.wait_for_timeout(wait * 2 + 100)
    expect(page.locator("#runs > li")).to_have_count(2)


def test_a_sync_pressed_while_a_fix_is_pending_still_runs(page):
    page.click("#student-theo")
    slow_replies(page, 300)
    page.click("#fix")
    page.click("#sync")
    expect(badge(page, "theo")).to_have_text("Delivered")


def test_a_second_sync_after_a_queued_fix_still_runs(page):
    page.click("#student-theo")
    slow_replies(page, 300)
    page.click("#sync")
    page.click("#fix")
    page.click("#sync")
    expect(badge(page, "theo")).to_have_text("Delivered")


def test_a_second_sync_after_a_queued_edit_still_runs(page):
    page.click("#student-ava")
    slow_replies(page, 300)
    for grade in ("81", "82"):
        page.fill("#field-score", grade)
        page.click("#sync")
    expect(page.locator("#records-score")).to_have_text("82")


def test_a_fix_after_a_queued_start_over_still_runs(page):
    page.click("#student-theo")
    slow_replies(page, 300)
    page.click("#fix")
    page.click("#reset")
    page.click("#fix")
    expect(page.locator("#message")).to_contain_text("Back to the starting school")
    expect(badge(page, "theo")).to_have_text("Ready to sync")


def test_a_late_reply_leaves_an_open_picker_alone(page):
    page.click("#student-ava")
    slow_replies(page, 200)
    page.fill("#field-score", "81")
    page.click("#field-section")
    page.evaluate("document.getElementById('field-section').dataset.same = 'yes'")
    expect(page.locator("#message")).to_contain_text("Gradebook updated")
    page.wait_for_timeout(100)
    expect(page.locator("#field-section")).to_have_attribute("data-same", "yes")
    page.select_option("#field-section", "BIO-2")
    expect(page.locator(".check.fail")).to_contain_text("BIO-2")


@pytest.mark.parametrize("height", [844, 900])
def test_the_message_never_covers_the_box_being_edited(page, height):
    page.set_viewport_size({"width": 390 if height == 844 else 1440, "height": height})
    page.click("#student-ava")
    page.fill("#field-score", "140")
    page.keyboard.press("Enter")
    expect(page.locator("#message")).to_contain_text("0 to 100")
    page.wait_for_timeout(100)
    field, message = page.locator("#field-score").bounding_box(), page.locator("#message").bounding_box()
    assert field["y"] + field["height"] <= message["y"], "the message covers the grade it is about"
    page.keyboard.type("9")
    expect(page.locator("#message")).to_be_empty()


def test_visitors_do_not_share_edits(page, browser, site):
    page.click("#student-theo")
    page.click("#fix")
    expect(badge(page, "theo")).to_have_text("Ready to sync")
    other = browser.new_page()
    other.goto(site)
    expect(badge(other, "theo")).to_have_text("Blocked")
    other.close()


def test_phone_width_has_no_sideways_scroll(page):
    page.set_viewport_size({"width": 390, "height": 844})
    for student_id in ("priya", "juno", "eli"):
        page.click(f"#student-{student_id}")
        wide = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert wide == 0, f"{student_id} scrolls sideways by {wide}px"


@pytest.mark.parametrize("body, status", [
    ("not json", 400), ("[" * 5000, 400), ("{}", 422), ('[{"type":"erase"}]', 422),
    ('[{"type":"set","student":"ava","field":"score","value":1' + "0" * 400 + "}]", 422),
    ("[" + ",".join(['{"type":"sync"}'] * (MAX_EDITS + 1)) + "]", 413), (" " * (MAX_BYTES + 1), 413),
])
def test_bad_edits_are_refused(body, status):
    response = client.post("/demo/render", content=body)
    assert response.status_code == status
    assert response.json()["error"], "the visitor gets a message, not a crash"


def test_pages_are_not_cached():
    assert client.get("/").headers["cache-control"] == "no-store"
