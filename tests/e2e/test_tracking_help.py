"""E2E for the calls-for-help banner (issue #447, R12, FR-042): one who may edit the event finds the open call at the
top of a page and opens it; in every skin the banner reads."""

import datetime
import re

import pytest
from django.utils import timezone
from playwright.sync_api import Page, expect

from accounts.models import User
from registrations.models import CompetitionRegistration
from tests.e2e.conftest import inject_session
from tests.e2e.contrast import is_large, legibility
from tests.e2e.test_skin_contrast import NO_FADES, _in_state
from tracking.models import EventTracking, HelpCall, Track, TrackSource


@pytest.fixture
def called(organizer):
    from calendar_app.models import Competition

    comp = Competition.objects.create(
        title_ru="E2E Brevet",
        title_en="E2E Brevet",
        date_start=timezone.localdate(),
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
    )
    tracking = EventTracking.objects.create(competition=comp, enabled=True)
    rider = User.objects.create_user(username="e2e_caller", email="e2e_caller@test.local", password="pw12345!")
    entry = CompetitionRegistration.objects.create(
        competition=comp,
        user=rider,
        first_name="Ivan",
        last_name="Petrov",
        birth_date=datetime.date(1990, 6, 15),
        gender="M",
    )
    track = Track.objects.create(tracking=tracking, registration=entry, user=rider)
    source = TrackSource.objects.create(track=track, source="abcdef012345")
    HelpCall.objects.create(track=track, source=source, call_id="c1", at=timezone.now(), lat=43.2, lon=76.9)
    return comp


@pytest.mark.django_db(transaction=True)
def test_its_editor_finds_the_call_at_the_top_of_a_page_and_opens_it(page: Page, live_server, organizer, called):
    inject_session(page, live_server, organizer)
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/en/calendar/")
    banner = page.locator("#tracking-help-banner")
    expect(banner).to_be_visible()
    expect(banner).to_contain_text("Petrov Ivan")
    answer = banner.locator("a.btn").first  # a row of its words and a button, as the site's other banners
    box = answer.bounding_box()
    assert box and min(box["height"], box["width"]) >= 44, box
    answer.press("Enter")
    expect(page.locator("#tracking-help")).to_be_visible()
    assert page.evaluate("document.scrollingElement.scrollWidth <= document.scrollingElement.clientWidth")


@pytest.mark.django_db(transaction=True)
def test_a_call_that_comes_on_the_settings_page_itself_opens_from_the_banner(
    page: Page, live_server, organizer, called
):
    """(review, 2026-12-25) The page was drawn before the call, without its section: Answer, a jump to it on the same
    page, did nothing."""
    kept = list(HelpCall.objects.values("track_id", "source_id", "call_id", "at", "lat", "lon"))
    HelpCall.objects.all().delete()
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/{called.pk}/tracking/")
    expect(page.locator("#tracking-help-banner")).to_be_hidden()
    expect(page.locator("#tracking-help")).to_have_count(0)
    HelpCall.objects.create(**kept[0])
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")  # asked anew, as every half minute
    page.locator("#tracking-help-banner a.btn").first.press("Enter")
    expect(page.locator("#tracking-help")).to_be_visible()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["kk", "en"])
def test_the_banner_tells_an_older_calls_day_on_the_24_hour_clock(page: Page, live_server, organizer, called, lang):
    """In the page's language, whatever the browser's: a call two days old is not read as this morning's."""
    at = timezone.now() - datetime.timedelta(days=2)
    HelpCall.objects.update(at=at)
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/{lang}/calendar/")
    banner = page.locator("#tracking-help-banner")
    expect(banner).to_be_visible()
    sent = banner.inner_text()
    # the page draws them itself when the calls change
    page.evaluate(
        "() => { document.getElementById('tracking-help-banner').dataset.ids = ''; "
        "document.dispatchEvent(new Event('visibilitychange')); }"
    )
    page.wait_for_function("() => document.getElementById('tracking-help-banner').dataset.ids")
    day = str(timezone.localtime(at).day)
    for text in (sent, banner.inner_text()):
        assert day in text.split(",")[-1] and "AM" not in text and "PM" not in text, text
        if lang == "kk":  # Chrome has no Kazakh dates and wrote "M12 24" (audit, 2026-12-24)
            assert not re.search(r"[A-Za-z]", text.split(",")[-1]), text


@pytest.mark.django_db(transaction=True)
def test_the_banner_reads_in_this_skin(page: Page, live_server, organizer, called):
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/")
    expect(page.locator("#tracking-help-banner a").first).to_be_visible()
    page.add_style_tag(content=NO_FADES)
    shortfalls = []
    for control in page.locator("#tracking-help-banner a").all():
        for state in ("rest", "hover", "focus"):
            _in_state(page, control, state)
            value = legibility(control)
            if value < (3 if is_large(control) else 4.5):
                shortfalls.append(f"{control.inner_text()!r} ({state}): {value:.2f}")
    assert not shortfalls, shortfalls
