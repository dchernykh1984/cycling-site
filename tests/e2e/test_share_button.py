"""The share button (issues #327, #613), as a reader uses it.

One rule for every button: a touch screen -- the suite's Pixel 7 and iPhone 15 -- opens its share
sheet; a computer copies, even where its browser has a share sheet, and so does a touch screen
without one. An event's button hands over its text for a chat, the others their link. The share
sheet and the clipboard are replaced with stand-ins that record what they were handed, so the tests
check the very text or link the reader would send, in every browser.
"""

import re

import pytest
from django.utils.translation import gettext
from django.utils.translation import override as translation_override
from playwright.sync_api import Page, expect

from calendar_app.models import Competition
from calendar_app.share import chat_text
from locations.models import Location
from tests.e2e.conftest import UPCOMING, inject_session

RECORD_SHARE = "navigator.share = (data) => { window.__shared = data; return Promise.resolve(); };"
RECORD_COPY = "navigator.clipboard.writeText = (t) => { window.__copied = t; return Promise.resolve(); };"
NO_SHARE_SHEET = "delete Navigator.prototype.share; navigator.share = undefined;"


@pytest.fixture
def touch_screen(browser_context_args) -> bool:
    """Whether this run is on one of the suite's phones, whose devices come with a touch screen."""
    return bool(browser_context_args.get("has_touch"))


def _in_russian(msgid):
    with translation_override("ru"):
        return gettext(msgid)


def _handed_over(page):
    """What the button handed over, whichever way it went: to the share sheet, or to the clipboard."""
    shared = page.evaluate("window.__shared")
    return (shared.get("text") or shared["url"]) if shared else page.evaluate("window.__copied")


@pytest.fixture
def ride(db, organizer):
    """A public ride at a venue of its own, so its text has all its lines: the day, the place, the title, the link."""
    names = ("E2E Country", "E2E Region", "E2E City", "E2E Venue")
    place = Location.add_root(name=names[0], name_ru=names[0], name_kk=names[0], name_en=names[0])
    for name in names[1:]:
        place = place.add_child(name=name, name_ru=name, name_kk=name, name_en=name)
    return Competition.objects.create(
        title_ru="E2E Ride",
        date_start=UPCOMING,
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
        location=place,
    )


def _text_of(event, live_server):
    """The event's text as its Russian page makes it, with the page's own address."""
    with translation_override("ru"):
        return chat_text(event, f"{live_server.url}/ru/calendar/{event.pk}/")


@pytest.mark.django_db(transaction=True)
def test_the_suites_phones_have_a_coarse_pointer_and_its_computers_a_fine_one(page: Page, live_server, touch_screen):
    """What the rule stands on: a finger points coarsely, a mouse finely, whatever the screen's width."""
    page.goto(f"{live_server.url}/ru/news/")
    assert page.evaluate("matchMedia('(pointer: coarse)').matches") is touch_screen


@pytest.mark.django_db(transaction=True)
def test_the_calendar_is_shared_with_its_filters(page: Page, live_server, race_event_type):
    page.add_init_script(RECORD_SHARE + RECORD_COPY)
    page.goto(f"{live_server.url}/ru/calendar/?event_type={race_event_type.pk}")
    page.wait_for_load_state("load")

    button = page.locator(".share-btn").first
    heading = page.locator("h1").first
    expect(button).to_be_visible()
    # Beside the heading, not tucked away in a menu: on a phone too.
    hb, bb = heading.bounding_box(), button.bounding_box()
    assert hb is not None and bb is not None
    assert bb["y"] < hb["y"] + hb["height"] and bb["y"] + bb["height"] > hb["y"], (hb, bb)

    button.click()
    link = _handed_over(page)
    assert re.search(rf"/ru/calendar/\?.*event_type={race_event_type.pk}", link), link
    assert "favorite" not in link


@pytest.mark.django_db(transaction=True)
def test_an_invite_only_event_is_shared_as_its_invitation(page: Page, live_server, organizer):
    event = Competition.objects.create(
        title_ru="E2E Private",
        date_start=UPCOMING,
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
        invite_only=True,
    )
    page.add_init_script(RECORD_SHARE + RECORD_COPY)
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/ru/calendar/{event.pk}/")
    page.locator(".share-btn").click()
    assert _handed_over(page).endswith(f"/ru/calendar/{event.pk}/invite/{event.invite_key}/")


@pytest.mark.django_db(transaction=True)
def test_a_computer_copies_the_link_even_where_its_browser_has_a_share_sheet(page: Page, live_server, touch_screen):
    if touch_screen:
        pytest.skip("a computer's rule: a touch screen opens its share sheet")
    page.add_init_script(RECORD_SHARE + RECORD_COPY)
    page.goto(f"{live_server.url}/ru/news/")
    button = page.locator(".share-btn")
    button.click()
    assert page.evaluate("window.__copied").endswith("/ru/news/")
    assert page.evaluate("window.__shared") is None
    expect(button.locator(".share-label")).to_have_text(_in_russian("Link copied"))


@pytest.mark.django_db(transaction=True)
def test_a_touch_screen_hands_the_link_to_its_share_sheet(page: Page, live_server, touch_screen):
    if not touch_screen:
        pytest.skip("a touch screen's rule: a computer copies")
    page.add_init_script(RECORD_SHARE + RECORD_COPY)
    page.goto(f"{live_server.url}/ru/news/")
    page.locator(".share-btn").click()
    shared = page.evaluate("window.__shared")
    assert shared["url"].endswith("/ru/news/"), shared
    assert shared["title"] == page.title(), shared
    assert page.evaluate("window.__copied") is None


@pytest.mark.django_db(transaction=True)
def test_a_computer_copies_the_events_whole_text_and_says_so(page: Page, live_server, ride, touch_screen):
    if touch_screen:
        pytest.skip("a computer's rule: a touch screen opens its share sheet")
    page.add_init_script(RECORD_SHARE + RECORD_COPY)
    page.goto(f"{live_server.url}/ru/calendar/{ride.pk}/")
    button = page.locator(".share-btn")
    button.click()
    assert page.evaluate("window.__copied") == _text_of(ride, live_server)
    assert page.evaluate("window.__shared") is None
    expect(button.locator(".share-label")).to_have_text(_in_russian("Text copied"))


@pytest.mark.django_db(transaction=True)
def test_a_touch_screen_hands_the_events_whole_text_to_its_share_sheet(page: Page, live_server, ride, touch_screen):
    if not touch_screen:
        pytest.skip("a touch screen's rule: a computer copies")
    page.add_init_script(RECORD_SHARE + RECORD_COPY)
    page.goto(f"{live_server.url}/ru/calendar/{ride.pk}/")
    page.locator(".share-btn").click()
    # The text alone, its link inside: the chat gets the message as the site wrote it.
    assert page.evaluate("window.__shared") == {"text": _text_of(ride, live_server)}
    assert page.evaluate("window.__copied") is None


@pytest.mark.django_db(transaction=True)
def test_without_a_share_sheet_the_events_text_is_copied(page: Page, live_server, ride):
    page.add_init_script(NO_SHARE_SHEET + RECORD_COPY)
    page.goto(f"{live_server.url}/ru/calendar/{ride.pk}/")
    button = page.locator(".share-btn")
    button.click()
    assert page.evaluate("window.__copied") == _text_of(ride, live_server)
    label = button.locator(".share-label")
    expect(label).to_have_text(_in_russian("Text copied"))
    expect(label).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_a_second_click_inside_the_moment_leaves_the_button_as_it_was(page: Page, live_server):
    page.add_init_script(NO_SHARE_SHEET + RECORD_COPY)
    page.goto(f"{live_server.url}/ru/news/")
    button = page.locator(".share-btn")
    label = button.locator(".share-label")
    at_rest, shown = label.text_content(), label.is_visible()
    button.click()
    expect(label).to_have_text(_in_russian("Link copied"))
    button.click()
    # The moment over, the button's own word again -- not the copied one it wore at the second click --,
    # and on a phone the icon alone again.
    expect(label).to_have_text(at_rest or "", timeout=10_000)
    expect(label).to_be_visible(visible=shown)


@pytest.mark.django_db(transaction=True)
def test_without_a_share_sheet_the_link_is_copied(page: Page, live_server):
    page.add_init_script(NO_SHARE_SHEET + RECORD_COPY)
    page.goto(f"{live_server.url}/ru/news/")
    button = page.locator(".share-btn")
    button.click()
    assert page.evaluate("window.__copied").endswith("/ru/news/")
    label = button.locator(".share-label")
    expect(label).to_have_text(_in_russian("Link copied"))
    # Seen, not only set: on a phone the button is an icon, and the word has to appear beside it.
    expect(label).to_be_visible()
