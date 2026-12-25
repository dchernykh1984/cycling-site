"""E2E tests for the competition calendar view (FullCalendar)."""

import datetime

import pytest
from django.conf import settings
from django.utils.formats import date_format
from django.utils.translation import override as translation_override
from playwright.sync_api import Page, Route, expect


@pytest.mark.django_db(transaction=True)
def test_a_wide_screen_opens_on_the_month_grid(page: Page, live_server):
    page.set_viewport_size({"width": 1280, "height": 900})
    page.goto(f"{live_server.url}/ru/calendar/")
    expect(page.locator(".fc-dayGridMonth-view")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_a_phone_opens_on_days_and_month_opens_the_grid(page: Page, live_server):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{live_server.url}/ru/calendar/")
    expect(page.locator(".fc-listRange-view")).to_be_visible()
    page.locator('[data-period-kind="month"]').click()
    expect(page.locator(".fc-dayGridMonth-view")).to_be_visible()
    page.goto(f"{live_server.url}/ru/calendar/")
    expect(page.locator(".fc-dayGridMonth-view")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_resizing_retains_the_calendar_layout(page: Page, live_server):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{live_server.url}/en/calendar/")
    expect(page.locator(".fc-listRange-view")).to_be_visible()
    page.set_viewport_size({"width": 1280, "height": 900})
    expect(page.locator(".fc-listRange-view")).to_be_visible()
    page.locator('[data-period-kind="month"]').click()
    page.set_viewport_size({"width": 390, "height": 844})
    expect(page.locator(".fc-dayGridMonth-view")).to_be_visible()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("path", ("/ru/calendar/", "/ru/calendar/list/", "/ru/calendar/map/"))
def test_no_tab_scrolls_sideways_on_a_phone(page: Page, live_server, path):
    """The rows above the content are nearly the width of a phone screen and must wrap.

    Unwrapped, the calendar's toolbar once measured 456px inside a 388px container on a Pixel 7 and
    took the whole document out to 468px in a 412px screen: every page scrolled sideways.
    """
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{live_server.url}{path}")
    expect(page.locator("#period-nav")).to_be_visible()
    widths = page.evaluate("() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert widths[0] <= widths[1], f"the page overflows: {widths[0]}px in {widths[1]}px"


@pytest.mark.django_db(transaction=True)
def test_switching_tabs_moves_none_of_the_controls(page: Page, live_server):
    """Calendar, list and map share one header: a tap on a tab must not make the buttons jump."""
    page.set_viewport_size({"width": 390, "height": 844})
    controls = (
        "#filter-toggle",
        "#view-link-calendar",
        "#view-link-list",
        "#view-link-map",
        '[data-period-kind="days"]',
        '[data-period-kind="month"]',
        '[data-period-step="-1"]',
        '[data-period-step="1"]',
        "#period-label",
        "[data-period-today]",
    )
    boxes = {}
    for path in ("/ru/calendar/", "/ru/calendar/list/", "/ru/calendar/map/"):
        page.goto(f"{live_server.url}{path}")
        expect(page.locator("#period-nav")).to_be_visible()
        boxes[path] = [page.locator(selector).bounding_box() for selector in controls]
    calendar, listing, mapping = boxes.values()
    assert calendar == listing == mapping, boxes


@pytest.mark.django_db(transaction=True)
def test_month_arrows_retain_the_phone_layout(page: Page, live_server):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{live_server.url}/en/calendar/")
    expect(page.locator(".fc-listRange-view")).to_be_visible()
    page.locator('[data-period-step="1"]').click()
    expect(page.locator(".fc-listRange-view")).to_be_visible()
    page.goto(f"{live_server.url}/en/calendar/")
    expect(page.locator(".fc-listRange-view")).to_be_visible()
    page.locator('[data-period-kind="month"]').click()
    expect(page.locator(".fc-dayGridMonth-view")).to_be_visible()
    page.locator('[data-period-step="1"]').click()
    expect(page.locator(".fc-dayGridMonth-view")).to_be_visible()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("language", ["ru", "kk", "en"])
def test_grid_weekdays_use_the_readers_catalogue(page: Page, live_server, language):
    monday = datetime.date(2001, 1, 1)
    with translation_override(language):
        names = [date_format(monday + datetime.timedelta(days=n), "D") for n in range(7)]
    # The site's week in every language (settings.CALENDAR_FIRST_WEEKDAY, 0 for Sunday)
    shift = (settings.CALENDAR_FIRST_WEEKDAY - 1) % 7
    names = names[shift:] + names[:shift]
    page.set_viewport_size({"width": 1280, "height": 900})
    page.goto(f"{live_server.url}/{language}/calendar/")
    expect(page.locator(".fc-col-header-cell")).to_have_text(names)


@pytest.mark.django_db(transaction=True)
def test_the_calendar_asks_for_no_missing_file_and_has_its_reader_s_language(page: Page, live_server):
    missing: list[str] = []

    def answered(response):
        if response.status >= 400:
            missing.append(response.url)

    page.on("response", answered)
    # a browser that blocks a foreign script's error page (Chromium's ORB) reports a failed request instead
    page.on("requestfailed", lambda request: missing.append(request.url))
    page.goto(f"{live_server.url}/kk/calendar/")
    expect(page.locator("#period-nav")).to_be_visible()
    page.wait_for_load_state("load")
    assert missing == [], missing
    # FullCalendar's own words (popover and link hints for a screen reader) come from its locales
    assert page.evaluate("FullCalendar.globalLocales.some(locale => locale.code === 'kk')")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("tab", ["", "map/"])
def test_an_older_days_answer_that_comes_late_says_nothing_of_the_days_shown(page: Page, live_server, tab: str):
    """(review) On a slow connection the days left were answered after those shown: "no events found" stood while
    these were on their way, and "could not load" over the events drawn."""
    page.set_viewport_size({"width": 360, "height": 800})
    held: list[Route] = []
    page.route(f"**/calendar/{tab}events/?**", lambda route: held.append(route))
    page.goto(f"{live_server.url}/en/calendar/{tab}")
    for asked in (2, 3):
        page.locator('[data-period-step="1"]').click()
        for _ in range(250):  # five seconds, not for ever
            if len(held) >= asked:
                break
            page.wait_for_timeout(20)
        assert len(held) == asked
    calendar, failed = page.locator("#calendar"), page.get_by_text("Could not load events. Try again.")
    held[0].fulfill(json=[])
    if not tab:
        page.wait_for_timeout(100)
        expect(calendar).to_contain_text("Loading...")
    held[2].fulfill(json=[])
    if not tab:
        expect(calendar).to_contain_text("No events found for the selected period.")
    held[1].abort()
    page.wait_for_timeout(100)
    expect(failed).to_be_hidden()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("tab", "script"),
    [("", "fullcalendar/index.global.min.js"), ("map/", "leaflet.js"), ("map/", "leaflet.markercluster.js")],
)
def test_without_its_own_script_the_page_says_the_events_did_not_load(page: Page, live_server, tab: str, script: str):
    """(review) The calendar stood on "Loading..." for good, and the map blank with no word."""
    page.route(f"**/{script}*", lambda route: route.abort())
    page.goto(f"{live_server.url}/en/calendar/{tab}")
    expect(page.get_by_text("Could not load events. Try again.")).to_be_visible()
    expect(page.locator("#calendar" if not tab else "#calendar-map")).not_to_contain_text("Loading...")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [360, 1280])
def test_events_on_their_way_or_not_come_are_not_called_none_found(page: Page, live_server, width: int):
    """(audit, 2026-12-24) The calendar said "no events found" before the answer had come, and when none came."""
    page.set_viewport_size({"width": width, "height": 800})
    held: list[Route] = []
    page.route("**/calendar/events/?**", lambda route: held.append(route))
    page.goto(f"{live_server.url}/en/calendar/")
    calendar, failed = page.locator("#calendar"), page.get_by_text("Could not load events. Try again.")
    none_found = "No events found for the selected period."
    expect(calendar.locator(".fc-view")).to_be_visible()
    if width == 360:  # days in a list; a month's grid is drawn without its events
        expect(calendar).to_contain_text("Loading...")
    expect(calendar).not_to_contain_text(none_found)
    expect(failed).to_be_hidden()
    held.pop().abort()
    expect(failed).to_be_visible()
    expect(calendar).not_to_contain_text(none_found)
    # the next period loads: the words go
    page.unroute("**/calendar/events/?**")
    page.locator('[data-period-step="1"]').click()
    expect(failed).to_be_hidden()
    if width == 360:
        expect(calendar).to_contain_text(none_found)
