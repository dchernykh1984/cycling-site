"""Add to calendar on an event's page (issue #398), as a reader sees and taps it.

The button stands beside "Share" and looks like it in every skin; it leads to the event's own
calendar file, which the reader's calendar offers to add.
"""

import datetime
import re

import pytest
from django.utils.translation import gettext
from django.utils.translation import override as translation_override
from playwright.sync_api import Page, expect

from calendar_app.models import Competition, CompetitionScheduleItem, EventType
from tests.e2e.conftest import UPCOMING, inject_session
from tests.e2e.test_interface_rules import _REACH
from tests.e2e.test_skin_contrast import NO_FADES, _in_state


@pytest.fixture
def race(db, organizer):
    return Competition.objects.create(
        title_ru="E2E calendar race", date_start=UPCOMING, submitted_by=organizer, status=Competition.Status.APPROVED
    )


def _open(page: Page, live_server, race):
    page.goto(f"{live_server.url}/ru/calendar/{race.pk}/")
    return page.locator(".calendar-btn"), page.locator(".share-btn")


@pytest.mark.django_db(transaction=True)
def test_beside_share_it_leads_to_the_event_s_calendar_file(page: Page, live_server, race):
    button, share = _open(page, live_server, race)
    expect(button).to_be_visible()
    # In the heading's row, right after Share
    sb, bb = share.bounding_box(), button.bounding_box()
    assert sb is not None and bb is not None
    assert bb["y"] < sb["y"] + sb["height"] and bb["y"] + bb["height"] > sb["y"], (sb, bb)
    assert bb["x"] >= sb["x"] + sb["width"], (sb, bb)
    response = page.request.get(f"{live_server.url}{button.get_attribute('href')}")
    assert response.status == 200
    assert response.headers["content-type"].startswith("text/calendar")
    assert "SUMMARY:E2E calendar race" in response.text()


@pytest.mark.django_db(transaction=True)
def test_on_a_phone_it_is_an_icon_the_size_of_share_that_a_tap_reaches_across_44px(page: Page, live_server, race):
    page.set_viewport_size({"width": 360, "height": 740})
    button, share = _open(page, live_server, race)
    # The word folds away as Share's does, and the button is still named in words
    expect(button.locator("span")).to_be_hidden()
    with translation_override("ru"):
        expect(button).to_have_attribute("aria-label", gettext("Add to calendar"))
    sb, bb = share.bounding_box(), button.bounding_box()
    assert sb is not None and bb is not None
    assert abs(sb["width"] - bb["width"]) < 1 and abs(sb["height"] - bb["height"]) < 1, (sb, bb)
    page.mouse.move(0, 0)
    wide, high = button.evaluate(_REACH)
    assert wide >= 44 and high >= 44, (wide, high)
    # Its zone stops short of Share: a tap on Share still shares
    share_wide, _ = share.evaluate(_REACH)
    assert share_wide >= sb["width"] - 1, (share_wide, sb)


@pytest.mark.django_db(transaction=True)
def test_with_a_schedule_its_file_runs_from_the_earliest_row_to_the_latest(page: Page, live_server, race):
    """Issue #614: the entry begins at the earliest row's moment at the event's place, not on the whole day."""
    for hour, minute, start in ((7, 0, True), (6, 30, False)):
        CompetitionScheduleItem.objects.create(competition=race, time=datetime.time(hour, minute), is_start=start)
    button, _share = _open(page, live_server, race)
    text = page.request.get(f"{live_server.url}{button.get_attribute('href')}").text()
    zone = race.timezone

    def at(hour, minute):
        return datetime.datetime.combine(race.date_start, datetime.time(hour, minute), tzinfo=zone)

    assert f"DTSTART:{at(6, 30).astimezone(datetime.UTC):%Y%m%dT%H%M%SZ}" in text, text
    assert f"DTEND:{at(7, 0).astimezone(datetime.UTC):%Y%m%dT%H%M%SZ}" in text, text


# What a reader sees of a button: its words' colour, its fill, its frame and its corners.
_LOOK = "el => { const s = getComputedStyle(el); return [s.color, s.backgroundColor, s.borderColor, s.borderRadius]; }"


@pytest.mark.django_db(transaction=True)
def test_it_looks_like_the_share_button_beside_it(page: Page, live_server, race):
    """In whatever skin the suite runs in, at rest, under the pointer and in focus."""
    button, share = _open(page, live_server, race)
    page.add_style_tag(content=NO_FADES)
    for state in ("rest", "hover", "focus"):
        _in_state(page, share, state)
        expected = share.evaluate(_LOOK)
        _in_state(page, button, state)
        assert button.evaluate(_LOOK) == expected, state


# "Mezhdunarodnaya velogonka" and "Veloorientirovanie": a common word that the second button leaves no
# room for on a 360px phone, and one that never had any. Code points, since sources are ASCII.
LONG_TITLES = (
    "\u041c\u0435\u0436\u0434\u0443\u043d\u0430\u0440\u043e\u0434\u043d\u0430\u044f"
    " \u0432\u0435\u043b\u043e\u0433\u043e\u043d\u043a\u0430",
    "\u0412\u0435\u043b\u043e\u043e\u0440\u0438\u0435\u043d\u0442\u0438\u0440\u043e\u0432\u0430\u043d\u0438\u0435",
)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("signed_in", [False, True])
def test_a_long_word_in_the_title_never_pushes_a_phone_s_page_sideways(page: Page, live_server, organizer, signed_in):
    if signed_in:
        inject_session(page, live_server, organizer)  # the favourite star joins the row
    page.set_viewport_size({"width": 360, "height": 740})
    for title in LONG_TITLES:
        race = Competition.objects.create(
            title_ru=title, date_start=UPCOMING, submitted_by=organizer, status=Competition.Status.APPROVED
        )
        page.goto(f"{live_server.url}/ru/calendar/{race.pk}/")
        assert page.evaluate("document.documentElement.scrollWidth") <= 360, title
        box = page.locator(".calendar-btn").bounding_box()
        assert box is not None and box["x"] + box["width"] <= 360, (title, box)


@pytest.mark.django_db(transaction=True)
def test_the_calendar_filtered_can_be_subscribed_to_beside_all_of_it(page: Page, live_server, kz_competition):
    """(audit, 2026-12-24) Fifty events on the screen, and the one link subscribed to all hundred and seventy."""
    kind = EventType.objects.create(name_ru="Camp", name_en="Camp", name_kk="Camp")
    camp = Competition.objects.create(
        title_ru="Spring camp",
        date_start=UPCOMING,
        status=Competition.Status.APPROVED,
    )
    camp.event_types.add(kind)
    page.goto(f"{live_server.url}/en/calendar/")
    everything = page.get_by_role("link", name="Subscribe to all events (.ics)")
    filtered = page.get_by_role("link", name="Subscribe with the chosen filters (.ics)")
    expect(everything).to_be_visible()
    expect(filtered).to_be_hidden()
    page.goto(f"{live_server.url}/en/calendar/?event_type={kind.pk}&date_from=2026-01-01&date_to=2026-01-31")
    expect(filtered).to_have_attribute("href", re.compile(rf"/en/calendar/calendar\.ics\?event_type={kind.pk}$"))
    for link, race_too in ((everything, True), (filtered, False)):
        feed = page.request.get(live_server.url + (link.get_attribute("href") or "")).text()
        assert ("Spring camp" in feed, kz_competition.title_ru in feed) == (True, race_too)
    page.locator("#et-menu-1 .mf-all").evaluate(
        "box => { box.checked = false; box.dispatchEvent(new Event('change', {bubbles: true})); }"
    )
    expect(filtered).to_be_hidden()
