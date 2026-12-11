"""E2E: repeating a regular event in a few taps (issue #613; calendar_app.repeat).

On a phone a member publishes a repeat of their weekly ride in three taps from the calendar and in two from an
event's page, typing nothing; someone else's copy waits for review and its author is told; the rule is told once;
the list, the card, the notice and the reminder fit a phone and answer a tap across 44 px.
"""

import datetime
import re

import pytest
from playwright.sync_api import Page, ViewportSize, expect

from accounts.models import User
from calendar_app import repeat
from calendar_app.models import Competition, CompetitionScheduleItem
from tests.e2e.conftest import inject_session
from tests.e2e.test_interface_rules import _REACH

PHONE: ViewportSize = {"width": 360, "height": 740}
LAST_WEEK = datetime.date.today() - datetime.timedelta(days=7)
#: The event's page a sent card opens. The copy is read only once it has: a click can return before the form's answer
#: comes (WebKit's did in CI), and then the copy is not made yet.
EVENT_PAGE = re.compile(r"/en/calendar/\d+/$")


def _ride(author, title="Sunday ride", **fields) -> Competition:
    return Competition.objects.create(
        title_ru=title,
        title_en=title,
        date_start=LAST_WEEK,
        status=Competition.Status.APPROVED,
        submitted_by=author,
        **fields,
    )


def _member(name: str, role=User.Role.PARTICIPANT) -> User:
    return User.objects.create_user(username=name, email=f"{name}@test.local", password="pw", role=role)


def _told_of_the_rule(member) -> None:
    """The reminder that others may repeat one's public events, answered: shown once, above every page."""
    member.dismissed_hints = [*member.dismissed_hints, repeat.RULE_HINT]
    member.save(update_fields=["dismissed_hints"])


@pytest.mark.django_db(transaction=True)
def test_three_taps_from_the_calendar_typing_nothing(page: Page, live_server, organizer):
    ride = _ride(organizer)
    _told_of_the_rule(organizer)
    inject_session(page, live_server, organizer)
    page.set_viewport_size(PHONE)
    page.goto(f"{live_server.url}/en/calendar/list/")
    # three taps, nothing typed: "+", the ride's row, the card's button
    page.locator(".calendar-add").click()
    page.get_by_role("link", name="Sunday ride").click()
    expect(page).to_have_url(f"{live_server.url}/en/calendar/{ride.pk}/repeat/")
    publish = page.get_by_role("button", name="Publish", exact=True)
    expect(publish).to_be_in_viewport()
    publish.click()
    page.wait_for_url(EVENT_PAGE)
    copy = Competition.objects.exclude(pk=ride.pk).get(title_ru="Sunday ride")
    expect(page).to_have_url(f"{live_server.url}/en/calendar/{copy.pk}/")
    assert copy.date_start == repeat.next_day(ride)
    assert copy.status == Competition.Status.APPROVED
    expect(page.get_by_role("button", name="Share")).to_be_in_viewport()


@pytest.mark.django_db(transaction=True)
def test_two_taps_from_an_events_page(page: Page, live_server, organizer):
    ride = _ride(organizer)
    rider = _member("repeat-rider")
    inject_session(page, live_server, rider)
    page.set_viewport_size(PHONE)
    page.goto(f"{live_server.url}/en/calendar/{ride.pk}/")
    # two taps, nothing typed: "Repeat" under the title, the card's button
    page.locator("#event-manage").get_by_role("link", name="Repeat", exact=True).click()
    page.get_by_role("button", name="Submit for review").click()
    page.wait_for_url(EVENT_PAGE)
    copy = Competition.objects.get(submitted_by=rider)
    expect(page).to_have_url(f"{live_server.url}/en/calendar/{copy.pk}/")
    assert copy.repeated_from == ride
    assert copy.status == Competition.Status.PENDING_APPROVAL


@pytest.mark.django_db(transaction=True)
def test_the_full_form_opens_with_the_day_and_start_typed_on_the_card(page: Page, live_server, organizer):
    """The card's "Open the full form" was a link drawn with its first day: what the member typed was left behind
    (the review, 2026-12-11)."""
    ride = _ride(organizer)
    CompetitionScheduleItem.objects.create(
        competition=ride, day=1, time=datetime.time(8, 0), text_ru="Start", is_start=True
    )
    _told_of_the_rule(organizer)
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/{ride.pk}/repeat/")
    day = repeat.next_day(ride) + datetime.timedelta(days=1)
    page.locator("#id_date_start").fill(day.isoformat())
    page.locator("#id_start_time").fill("19:30")
    page.get_by_role("button", name="Open the full form").click()
    expect(page).to_have_url(re.compile(r"/en/calendar/submit/\?"))
    expect(page.locator("#id_date_start")).to_have_value(day.isoformat())
    start = page.locator("#schedule-container .schedule-row").first.get_by_label("Time", exact=True)
    expect(start).to_have_value(re.compile(r"^19:30"))
    assert not Competition.objects.filter(submitted_by=organizer).exclude(pk=ride.pk).exists()


@pytest.mark.django_db(transaction=True)
def test_someone_elses_copy_waits_for_review_and_its_author_is_told(page: Page, live_server, organizer):
    ride = _ride(organizer)
    _told_of_the_rule(organizer)
    rider = _member("copy-maker")
    inject_session(page, live_server, rider)
    page.goto(f"{live_server.url}/en/calendar/{ride.pk}/repeat/")
    expect(page.get_by_text("will wait for a moderator's review")).to_be_visible()
    expect(page.get_by_text("Its author will be told of it.")).to_be_visible()
    page.get_by_role("button", name="Submit for review").click()
    page.wait_for_url(EVENT_PAGE)
    copy = Competition.objects.get(submitted_by=rider)
    # a moderator approves it on its page
    moderator = _member("moderator", User.Role.ORGANIZER)
    _told_of_the_rule(moderator)
    inject_session(page, live_server, moderator)
    page.goto(f"{live_server.url}/en/calendar/{copy.pk}/")
    with page.expect_navigation():
        page.get_by_role("button", name="Approve").click()
    copy.refresh_from_db()
    assert copy.status == Competition.Status.APPROVED
    # its author's next page tells them, and one tap keeps others from repeating the ride again
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/list/")
    notices = page.get_by_role("region", name="Your events were repeated")
    expect(notices.get_by_role("link", name="Sunday ride")).to_be_visible()
    notices.get_by_role("button", name="Forbid others to repeat").click()
    expect(page.get_by_role("region", name="Your events were repeated")).to_have_count(0)
    inject_session(page, live_server, rider)
    page.goto(f"{live_server.url}/en/calendar/{ride.pk}/")
    expect(page.locator("#event-manage")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_the_rule_is_told_once(page: Page, live_server, organizer):
    _ride(organizer)
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/list/")
    reminder = page.get_by_role("region", name="Repeating your events")
    expect(reminder).to_be_visible()
    reminder.get_by_role("button", name="Let them repeat").click()
    # the answer's own page comes back without it; a page asked for before then could cut the answer off
    expect(page.get_by_role("region", name="Repeating your events")).to_have_count(0)
    page.goto(f"{live_server.url}/en/calendar/list/")
    expect(page.get_by_role("region", name="Repeating your events")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("language", ["kk", "ru", "en"])
def test_the_list_card_notice_and_reminder_fit_a_phone(page: Page, live_server, organizer, language):
    ride = _ride(organizer)
    rider = _member("fit-rider")
    copy = repeat.copy(ride, rider)
    Competition.objects.filter(pk=copy.pk).update(status=Competition.Status.APPROVED)
    inject_session(page, live_server, organizer)
    page.set_viewport_size(PHONE)
    for path, controls in (
        ("calendar/submit/", ".repeat-list a.repeat-row, .repeat-list .btn"),
        (f"calendar/{ride.pk}/repeat/", ".repeat-card .btn, .repeat-card .form-control"),
        ("calendar/list/", ".repeat-notices .btn, .repeat-rule .btn"),
    ):
        page.goto(f"{live_server.url}/{language}/{path}")
        sideways = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert sideways <= 0, f"{path} scrolls sideways by {sideways} px in {language}"
        found = page.locator(controls)
        assert found.count() > 0, f"nothing to tap on {path}"
        for index in range(found.count()):
            control = found.nth(index)
            control.scroll_into_view_if_needed()
            wide, high = control.evaluate(_REACH)
            assert wide >= 44 and high >= 44, f"{path}: a control answers a tap across {wide} x {high} px"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("language", ["kk", "ru", "en"])
def test_the_lists_hint_takes_one_line_on_a_phone(page: Page, live_server, organizer, language):
    """A hint is read at a glance (the interface's principle 12): a second line pushes the list down."""
    _ride(organizer)
    _told_of_the_rule(organizer)
    inject_session(page, live_server, organizer)
    page.set_viewport_size(PHONE)
    page.goto(f"{live_server.url}/{language}/calendar/submit/")
    hint = page.locator(".repeat-hint")
    expect(hint).to_be_visible()
    lines = hint.evaluate("el => el.getBoundingClientRect().height / parseFloat(getComputedStyle(el).lineHeight)")
    assert round(lines) == 1, f"{language}: {lines} lines"
