"""E2E: a moderator can open a pending competition's page and approve it there (issue #180)."""

import pytest
from django.utils.translation import gettext
from django.utils.translation import override as translation_override
from playwright.sync_api import Dialog, Page, expect

from calendar_app.models import Competition
from cycling_site.skins import registry
from locations.models import Location, LocationProposal
from tests.e2e.conftest import UPCOMING, inject_session
from tests.e2e.contrast import legibility

ADVICE = (
    "Approve an event when it is clear what the race is and where to go. Check the venue on the map and that the "
    "dates, distances and links are real. An invented start point is worse than no event at all."
)


@pytest.mark.django_db(transaction=True)
def test_moderator_approves_pending_from_detail_page(page: Page, live_server, superuser, organizer):
    comp = Competition.objects.create(
        title_ru="PendingModZ",
        title_en="PendingModZ",
        title_kk="PendingModZ",
        date_start=UPCOMING,
        submitted_by=organizer,
        status=Competition.Status.PENDING_APPROVAL,
    )
    inject_session(page, live_server, superuser)
    page.goto(f"{live_server.url}/ru/calendar/{comp.pk}/")

    # The pending page opens for a moderator and offers the approve action.
    approve_btn = page.locator(f'form[action="/ru/calendar/{comp.pk}/approve/"] button[type="submit"]')
    expect(approve_btn).to_be_visible()
    with page.expect_navigation():
        approve_btn.click()

    comp.refresh_from_db()
    assert comp.status == Competition.Status.APPROVED


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("language", ["ru", "kk", "en"])
def test_on_a_phone_the_moderation_banner_is_a_row_and_its_advice_is_on_the_moderation_page(
    page: Page, live_server, superuser, organizer, language
):
    Competition.objects.create(
        title_ru="WaitsZ", date_start=UPCOMING, submitted_by=organizer, status=Competition.Status.PENDING_APPROVAL
    )
    inject_session(page, live_server, superuser)
    with translation_override(language):
        advice = page.get_by_text(gettext(ADVICE))
        heading = page.get_by_text(gettext("Awaiting your moderation"), exact=True)
    banner = page.locator(".moderation-waiting")

    page.set_viewport_size({"width": 360, "height": 740})
    page.goto(f"{live_server.url}/{language}/calendar/")
    expect(banner).to_be_visible()
    expect(heading).to_be_hidden()
    expect(advice).to_be_hidden()
    box = banner.bounding_box()
    assert box is not None and box["height"] <= 100, box  # it was 368 with the advice in it
    page.goto(f"{live_server.url}/{language}/calendar/moderate/")
    expect(advice.filter(visible=True)).to_have_count(1)

    page.set_viewport_size({"width": 1280, "height": 800})  # a computer: as it was, and said once
    expect(heading).to_be_visible()
    expect(advice.filter(visible=True)).to_have_count(1)
    expect(banner.filter(has=advice)).to_be_visible()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("skin", list(registry()))
def test_the_banners_button_is_a_finger_high_and_can_be_read_in_every_skin(
    page: Page, live_server, superuser, organizer, skin
):
    """(review) 33 px high in two skins, and near-black on dark brown, 1.3:1, in the dark one."""
    superuser.theme = skin
    superuser.save(update_fields=["theme"])
    Competition.objects.create(
        title_ru="WaitsZ", date_start=UPCOMING, submitted_by=organizer, status=Competition.Status.PENDING_APPROVAL
    )
    inject_session(page, live_server, superuser)
    page.set_viewport_size({"width": 360, "height": 740})
    page.goto(f"{live_server.url}/en/calendar/")
    button = page.locator(".moderation-waiting .btn").first
    box = button.bounding_box()
    assert box is not None and box["height"] >= 43.5, box  # Firefox gives 43.99999 for its 44
    assert legibility(button) >= 4.5


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("language", ["ru", "kk", "en"])
def test_rejecting_a_venue_asks_first(page: Page, live_server, superuser, organizer, language):
    region = Location.add_root(name_ru="RejectLandZ", name_en="RejectLandZ").add_child(name_ru="R", name_en="R")
    venue = Location.propose_venue(region.add_child(name_ru="C", name_en="C"), "RejectVenueZ", submitted_by=organizer)
    inject_session(page, live_server, superuser)
    page.goto(f"{live_server.url}/{language}/calendar/moderate/")

    # The English question has an apostrophe ("city's"), which used to end the script's string: the
    # browser then rejected the venue without asking.
    questions = []

    def answer_no(dialog: Dialog) -> None:
        questions.append(dialog.message)
        dialog.dismiss()

    page.once("dialog", answer_no)
    form = page.locator(f'form[action="/{language}/locations/{venue.pk}/reject/"]')
    form.locator("button[type=submit]").click()
    expect(form).to_be_visible()
    assert len(questions) == 1
    assert LocationProposal.objects.get(location=venue).status == LocationProposal.Status.PENDING_APPROVAL
