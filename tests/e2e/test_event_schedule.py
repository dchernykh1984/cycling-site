"""The event's schedule (issue #614) as its organizer fills it and a reader sees it -- in every browser, device and
skin, as e2e.yml runs this suite.

The rows are added, taken out and brought back by the page's own script, the mark of the start is one radio across
them, and a row's place is found by its name among the site's venues: nothing but a browser exercises that. What
matters is that what the organizer did reaches the event, and that its start stands on the page's first screen.
"""

import datetime

import pytest
from django.utils.translation import gettext, pgettext
from django.utils.translation import override as translation_override
from playwright.sync_api import Page, expect

from calendar_app.models import CompetitionScheduleItem
from tests.e2e.conftest import inject_session
from tests.e2e.test_interface_rules import _REACH
from tests.e2e.test_quick_repeat import _told_of_the_rule

PHONE_WIDTH = 360


def _ru(text: str, context: str = "") -> str:
    """The page's words, in the Russian the suite reads it in."""
    with translation_override("ru"):
        return pgettext(context, text) if context else gettext(text)


def _edit(page: Page, live_server, organizer, event):
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/ru/calendar/{event.pk}/edit/")
    return page.locator("#schedule-container .schedule-row")


def _save(page: Page, live_server, event):
    """The navbar's language switcher is a submit button too -- take the edit form's own."""
    page.locator("form[enctype='multipart/form-data'] button[type='submit']").click()
    page.wait_for_url(f"{live_server.url}/ru/calendar/{event.pk}/")


def _row(event, hour, minute, **fields):
    return CompetitionScheduleItem.objects.create(competition=event, time=datetime.time(hour, minute), **fields)


@pytest.mark.django_db(transaction=True)
def test_an_organizer_fills_the_schedule_and_its_start_stands_on_the_event_s_first_screen(
    page: Page, live_server, organizer, kz_competition, location_tree
):
    _told_of_the_rule(organizer)  # the reminder of repeats, shown once above every page, answered (issue #613)
    rows = _edit(page, live_server, organizer, kz_competition)
    start_mark, time, text = _ru("Start", "a schedule's start"), _ru("Time"), _ru("What happens")
    # the row a new schedule comes with, marked as the start: its organizer makes it the meeting, at a venue
    expect(rows).to_have_count(1)
    meeting = rows.nth(0)
    expect(meeting.get_by_label(start_mark, exact=True)).to_be_checked()
    meeting.get_by_label(time, exact=True).fill("06:30")
    meeting.get_by_label(text, exact=True).fill("Meeting")
    meeting.get_by_label(_ru("Where"), exact=True).fill("Velodrome, Almaty")
    # and on to the next field, as a person does: Safari's list of venues, left open, takes the next click itself
    meeting.get_by_label(_ru("Where"), exact=True).press("Tab")
    # the start a row of its own, the mark moved to it -- the button pressed from the keyboard: Safari on a phone still
    # scrolled to the field the Tab went to, and a tap landed below the button (CI, 2026-12-10), until pages jumped
    page.get_by_role("button", name=_ru("Add an item", "a schedule's row")).press("Enter")
    expect(rows).to_have_count(2)
    start = rows.nth(1)
    start.get_by_label(time, exact=True).fill("07:00")
    # its start mark set from the keyboard too: the time just typed still scrolled Safari on a phone to its field, and
    # a tap aimed meanwhile landed on the row's fields, the mark left as it was (CI, 2026-12-17)
    start.get_by_label(start_mark, exact=True).press("Space")
    expect(start.get_by_label(start_mark, exact=True)).to_be_checked()
    expect(meeting.get_by_label(start_mark, exact=True)).not_to_be_checked()
    # a row added by mistake goes outright with its "x" -- added from the keyboard too: the check above still scrolled
    # Safari on a phone to its box, and a tap aimed meanwhile added no row (CI, 2026-12-16)
    page.get_by_role("button", name=_ru("Add an item", "a schedule's row")).press("Enter")
    rows.nth(2).get_by_label(time, exact=True).fill("12:00")
    rows.nth(2).get_by_role("button", name=_ru("Remove")).click()
    expect(rows).to_have_count(2)
    _save(page, live_server, kz_competition)

    saved = CompetitionScheduleItem.objects.filter(competition=kz_competition)
    rows_saved = saved.values_list("time", "text_ru", "is_start", "location_id")
    assert [(at, words or "", start, place) for at, words, start, place in rows_saved] == [
        (datetime.time(6, 30), "Meeting", False, location_tree["real"].pk),
        (datetime.time(7, 0), "", True, None),
    ]
    shown = page.locator("#event-schedule .event-schedule-row")
    expect(shown).to_have_count(2)
    expect(shown.nth(0)).to_contain_text("06:30")
    expect(shown.nth(0)).to_contain_text("Meeting")
    expect(shown.nth(0)).to_contain_text("Velodrome")
    expect(shown.nth(1)).to_contain_text("07:00")
    expect(shown.nth(1)).to_contain_text(start_mark)
    expect(shown.nth(1)).to_be_in_viewport(ratio=1)


@pytest.mark.django_db(transaction=True)
def test_a_saved_row_taken_out_with_its_x_comes_back_with_undo(page: Page, live_server, organizer, kz_competition):
    _row(kz_competition, 7, 0, is_start=True)
    _row(kz_competition, 9, 0, text_ru="Finish")
    rows = _edit(page, live_server, organizer, kz_competition)
    expect(rows).to_have_count(2)
    finish = rows.nth(1)
    finish.get_by_role("button", name=_ru("Remove")).click()
    expect(finish.get_by_text(_ru("This row will be removed when you save."))).to_be_visible()
    expect(finish.get_by_label(_ru("Time"), exact=True)).to_be_hidden()
    finish.get_by_role("button", name=_ru("Undo")).click()
    expect(finish.get_by_label(_ru("Time"), exact=True)).to_have_value("09:00")
    _save(page, live_server, kz_competition)
    expect(page.locator("#event-schedule .event-schedule-row")).to_have_count(2)
    assert CompetitionScheduleItem.objects.filter(competition=kz_competition).count() == 2


@pytest.mark.django_db(transaction=True)
def test_a_row_taken_out_with_a_name_in_its_where_that_is_no_venue_does_not_stop_the_save(
    page: Page, live_server, organizer, kz_competition
):
    _row(kz_competition, 7, 0, is_start=True)
    _row(kz_competition, 9, 0, text_ru="Finish")
    rows = _edit(page, live_server, organizer, kz_competition)
    finish = rows.nth(1)
    finish.get_by_label(_ru("Where"), exact=True).fill("Nowhere in particular")
    finish.get_by_role("button", name=_ru("Remove")).click()
    _save(page, live_server, kz_competition)
    assert CompetitionScheduleItem.objects.filter(competition=kz_competition).count() == 1


@pytest.mark.django_db(transaction=True)
def test_dates_cut_short_of_a_row_s_day_come_back_with_that_row_s_day_to_change(
    page: Page, live_server, organizer, kz_competition
):
    kz_competition.date_end = kz_competition.date_start + datetime.timedelta(days=1)
    kz_competition.save()
    _row(kz_competition, 9, 0, day=2, text_ru="Finish")
    rows = _edit(page, live_server, organizer, kz_competition)
    page.locator("#id_date_end").fill("")
    page.locator("form[enctype='multipart/form-data'] button[type='submit']").click()
    refusal = _ru("The event has no day %(day)s: change this row's day or the event's dates.") % {"day": 2}
    expect(page.get_by_text(refusal)).to_be_visible()
    expect(rows.nth(0).locator(".schedule-day")).to_be_visible()
    expect(rows.nth(0).locator(".schedule-day select")).to_have_value("2")


@pytest.mark.django_db(transaction=True)
def test_on_a_phone_the_start_is_on_the_first_screen_and_the_plus_and_x_answer_a_tap_across_44px(
    page: Page, live_server, organizer, kz_competition
):
    _row(kz_competition, 6, 30, text_ru="Meeting")
    _row(kz_competition, 7, 0, is_start=True)
    page.set_viewport_size({"width": PHONE_WIDTH, "height": 740})
    page.goto(f"{live_server.url}/ru/calendar/{kz_competition.pk}/")
    start = page.locator("#event-schedule .event-schedule-row").nth(1)
    expect(start).to_contain_text("07:00")
    expect(start).to_be_in_viewport(ratio=1)
    assert page.evaluate("document.documentElement.scrollWidth") <= PHONE_WIDTH

    rows = _edit(page, live_server, organizer, kz_competition)
    assert page.evaluate("document.documentElement.scrollWidth") <= PHONE_WIDTH
    page.mouse.move(0, 0)
    for control in (
        page.get_by_role("button", name=_ru("Add an item", "a schedule's row")),
        rows.nth(0).get_by_role("button", name=_ru("Remove")),
        rows.nth(0).locator(".schedule-start-check"),  # the start's mark and its word, one label
    ):
        control.scroll_into_view_if_needed()
        wide, high = control.evaluate(_REACH)
        assert wide >= 44 and high >= 44, (wide, high)


@pytest.mark.django_db(transaction=True)
def test_on_a_phone_the_link_beside_no_start_time_answers_a_tap_across_44px(
    page: Page, live_server, organizer, kz_competition
):
    _told_of_the_rule(organizer)  # the reminder of repeats, shown once above every page, answered (issue #613)
    inject_session(page, live_server, organizer)
    page.set_viewport_size({"width": PHONE_WIDTH, "height": 740})
    page.goto(f"{live_server.url}/ru/calendar/{kz_competition.pk}/")
    link = page.locator("#no-start a")
    expect(link).to_have_text(_ru("Add it to the schedule"))
    page.mouse.move(0, 0)
    wide, high = link.evaluate(_REACH)
    assert wide >= 44 and high >= 44, (wide, high)
