"""Real-browser checks of all three pages. Uses installed Chrome, or BROWSER_CHANNEL."""

import os
import re
import threading
from datetime import datetime

import psycopg
import pytest
from conftest import ADMIN
from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

MESSAGE = "First line <img src=x onerror=alert(1)>\n\nSecond paragraph"


@pytest.fixture(scope="session")
def chrome():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=os.environ.get("BROWSER_CHANNEL", "chrome"))
        yield browser
        browser.close()


@pytest.fixture(scope="session")
def site(module):
    module.DEVELOPMENT = True  # the local test server speaks plain http
    server = make_server("127.0.0.1", 0, module.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture
def guest(database_url):
    with psycopg.connect(database_url) as conn:
        conn.execute("INSERT INTO guests (display_name, normalized_name, personal_message)"
                     " VALUES ('ProHor', 'prohor', %s)", (MESSAGE,))


@pytest.fixture
def page(chrome, site):
    contexts = []

    def make(width=390, height=844, now=None, **options):
        context = chrome.new_context(viewport={"width": width, "height": height},
                                     base_url=site, **options)
        contexts.append(context)
        tab = context.new_page()
        tab.problems = []
        tab.on("pageerror", lambda error: tab.problems.append(str(error)))
        if now:
            tab.clock.set_fixed_time(datetime.fromisoformat(now))
        return tab
    yield make
    for context in contexts:
        context.close()


def enter(tab, name="prohor"):
    tab.goto("/")
    tab.get_by_label("Your name").fill(name)
    tab.keyboard.press("Enter")
    tab.wait_for_url("**/invitation")
    expect(tab.locator("#open")).to_be_enabled()


def test_guest_journey_by_keyboard(page, guest):
    tab = page()
    enter(tab, "PROHOR")
    expect(tab.locator(".for")).to_have_text("For ProHor")
    tab.keyboard.press("Tab")
    expect(tab.locator("#open")).to_be_focused()
    tab.keyboard.press("Enter")
    expect(tab.locator("#cover")).to_have_count(0)

    expect(tab.locator(".dear")).to_have_text("Dear ProHor,")
    assert tab.locator("#message").text_content() == MESSAGE  # plain text, never HTML
    assert tab.locator("#message img").count() == 0

    assert "Grand Hall" not in tab.content()
    tab.locator("#venue-open").focus()
    tab.keyboard.press("Enter")
    expect(tab.locator("#venue-name")).to_contain_text("Grand Hall")
    link = tab.get_by_role("link", name="Open in Google Maps")
    expect(link).to_have_attribute("href", "https://maps.app.goo.gl/7W8vJc3yP7oB63Rq5")
    expect(link).to_have_attribute("rel", "noopener noreferrer")
    expect(tab.locator("#google")).to_have_attribute("href", re.compile("20270122%2F20270123"))
    with tab.expect_download() as download:
        tab.get_by_role("link", name="Download calendar invite").click()
    assert download.value.suggested_filename == "nikah-prohor-samia.ics"
    tab.locator(".closing").scroll_into_view_if_needed()
    assert tab.evaluate("document.querySelector('#photo').naturalWidth") == 390
    assert tab.evaluate("localStorage.length + sessionStorage.length") == 0
    assert tab.url.endswith("/invitation")
    assert tab.problems == []




def test_unknown_name_gets_the_gentle_message(page, guest):
    tab = page()
    tab.goto("/")
    tab.get_by_label("Your name").fill("Proho")
    tab.get_by_role("button").click()
    expect(tab.get_by_role("alert")).to_have_text(
        "Hmm, we couldn't quite find that name. Please try the name or nickname we know you by.")
    assert "ProHor" not in tab.content()


@pytest.mark.parametrize("now, count, label", [
    ("2027-01-02T12:00:00+06:00", "20", "days until Nikah day"),
    ("2027-01-20T23:59:00+06:00", "2", "days until Nikah day"),
    ("2027-01-20T18:00:00+00:00", "1", "day until Nikah day"),  # already the 21st in Dhaka
    ("2027-01-22T00:00:00+06:00", "Today", "is Nikah day"),
    ("2027-01-22T23:59:00+06:00", "Today", "is Nikah day"),
    ("2027-01-23T00:00:00+06:00", "With gratitude",
     "Nikah day has passed. Thank you for your love and prayers."),
])
def test_countdown_follows_dhaka_dates(page, guest, now, count, label):
    tab = page(now=now, timezone_id="America/New_York")
    enter(tab)
    expect(tab.locator("#count")).to_have_text(count)
    expect(tab.locator("#count-label")).to_have_text(label)


@pytest.mark.parametrize("width, height", [(320, 568), (390, 844), (844, 390), (1366, 768)])
def test_layout_fits(page, guest, database_url, width, height):
    with psycopg.connect(database_url) as conn:
        conn.execute("UPDATE guests SET display_name = %s", ("Wolfeschlegelsteinhausen",))
    tab = page(width, height, reduced_motion="reduce")
    tab.goto("/")
    wide = "document.documentElement.scrollWidth - document.documentElement.clientWidth"
    assert tab.evaluate(wide) <= 0
    enter(tab)
    box = tab.locator("#open").bounding_box()
    assert box["y"] >= 0
    tab.locator("#open").click()
    expect(tab.locator("#cover")).to_have_count(0)
    assert tab.evaluate(wide) <= 0
    assert tab.evaluate("getComputedStyle(document.querySelector('.dear')).opacity") == "1"


def test_admin_page(page):
    tab = page(1366, 768)
    tab.goto(f"/{ADMIN}")
    expect(tab.get_by_text("No guests yet.")).to_be_visible()
    form = tab.locator("#add")

    def add(name, message="Hello"):
        form.get_by_label("Guest name").fill(name)
        form.get_by_label("Personalized message").fill(message)
        form.get_by_role("button").click()

    add("Mina", "See <b>you</b>")
    expect(tab.get_by_role("status")).to_have_text("Added Mina. Their invitation is ready.")
    expect(tab.locator("#guests .message")).to_have_text("See <b>you</b>")
    add("MINA")
    expect(form.get_by_role("alert")).to_contain_text("choose a different one-word nickname")
    tab.get_by_role("button", name="Edit Mina").click()
    tab.locator(".edit [name=display_name]").fill("Minu")
    tab.get_by_role("button", name="Save changes").click()
    expect(tab.get_by_role("heading", name="Minu")).to_be_visible()
    tab.get_by_role("button", name="Delete Minu").click()
    tab.get_by_role("button", name="Keep guest").click()
    expect(tab.get_by_role("heading", name="Minu")).to_be_visible()
    tab.get_by_role("button", name="Delete Minu").click()
    tab.get_by_role("button", name="Delete guest").click()
    expect(tab.get_by_text("No guests yet.")).to_be_visible()
    assert tab.problems == []


@pytest.mark.parametrize("height", [568, 844])
def test_scroll_hint_shows_then_leaves(page, guest, height):
    tab = page(390, height)
    enter(tab)
    hint = tab.get_by_role("link", name="Scroll for more")
    expect(hint).to_have_count(0)  # not offered while the cover is closed
    tab.locator("#open").click()
    expect(hint).to_be_visible()
    expect(hint).to_be_in_viewport()
    tab.mouse.move(200, 300)
    tab.mouse.wheel(0, 300)
    expect(hint).to_be_hidden()


def test_back_button_restores_the_welcome_page(page, guest):
    tab = page()
    enter(tab)
    tab.go_back()
    expect(tab.locator(".panel")).to_have_css("opacity", "1")
    expect(tab.get_by_role("button")).to_be_enabled()
