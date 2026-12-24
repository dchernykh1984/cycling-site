"""A word of an event's name wider than a phone breaks on every page the event is on (audit, 2026-12-24)."""

import pytest
from django.urls import reverse
from django.utils.translation import override
from playwright.sync_api import Page

from calendar_app.models import Competition, CompetitionReport
from registrations.models import CompetitionRegistration
from tests.e2e.conftest import UPCOMING, inject_session

WORD = "Zz" * 30


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [320, 360])
def test_a_long_word_of_an_event_s_name_pushes_no_page_sideways(page: Page, live_server, organizer, admin_user, width):
    # the reader's own, with an entry waiting for them: the banner over every page names it too
    race = Competition.objects.create(
        title_ru=WORD,
        date_start=UPCOMING,
        submitted_by=admin_user,
        status=Competition.Status.APPROVED,
        registration_enabled=True,
        require_approval=True,
    )
    Competition.objects.create(
        title_ru=WORD + "b", date_start=UPCOMING, submitted_by=organizer, status=Competition.Status.PENDING_APPROVAL
    )
    entry = CompetitionRegistration.objects.create(
        competition=race,
        category=race.registration_categories.create(name=WORD),
        user=admin_user,
        first_name="A",
        last_name="B",
        gender="M",
        birth_date=UPCOMING.replace(year=1990, day=1),
    )
    reported = Competition.objects.create(
        title_ru=WORD + "c", date_start=UPCOMING, submitted_by=organizer, status=Competition.Status.APPROVED
    )
    CompetitionReport.objects.create(competition=reported, reported_by=organizer, reason=WORD)
    by_hand = Competition.objects.create(
        title_ru="R",
        date_start=UPCOMING,
        submitted_by=admin_user,
        status=Competition.Status.APPROVED,
        registration_enabled=True,
        registration_mode=Competition.RegistrationMode.FREE,
    )
    by_hand.registration_categories.create(name=WORD)
    inject_session(page, live_server, admin_user)
    page.set_viewport_size({"width": width, "height": 740})
    wide = {}
    event = (
        "competition_detail",
        "registrations:participant_list",
        "registrations:register",
        "event_photos:event",
        "competition_repeat",
        "competition_edit",
        "tracking_settings",
    )
    with override("ru"):
        paths = [
            reverse("calendar"),
            reverse("calendar_moderate"),
            reverse("account_profile"),
            *(reverse(name, args=[race.pk]) for name in event),
            reverse("registrations:edit_registration", args=[race.pk, entry.pk]),
            reverse("registrations:manual_add", args=[by_hand.pk]),
        ]
    for path in paths:
        answer = page.goto(f"{live_server.url}{path}")
        assert answer is not None and answer.status == 200, path
        if path == paths[0]:
            page.wait_for_selector(".fc-list-event-title, .fc-list-empty")
        page.evaluate(
            "document.querySelectorAll('main .collapse').forEach((e) => e.classList.add('show'))"
        )  # folded cards too
        wide[path] = page.evaluate("document.documentElement.scrollWidth")
    assert {path: w for path, w in wide.items() if w > width} == {}
