"""E2E for the rider's way into the tracker app (issue #447, FR-011): on a phone, in every language, a rider with an
entry taps "Link the phone to the entry" on the event's page and gets the page that hands the code to the app; nothing
scrolls sideways and its button takes a tap; in every skin it reads."""

import datetime

import pytest
from playwright.sync_api import Page, expect

from accounts.models import User
from registrations.models import CompetitionRegistration
from tests.e2e.conftest import inject_session
from tests.e2e.contrast import is_large, legibility
from tests.e2e.test_skin_contrast import NO_FADES, _in_state
from tracking.models import EventTracking, TrackerCode


@pytest.fixture
def rider(approved_competition):
    user = User.objects.create_user(username="e2e_rider", email="e2e_rider@test.local", password="testpass123!")
    EventTracking.objects.create(competition=approved_competition, enabled=True)
    CompetitionRegistration.objects.create(
        competition=approved_competition,
        user=user,
        first_name="Ivan",
        last_name="Petrov",
        birth_date=datetime.date(1990, 6, 15),
        gender="M",
    )
    return user


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_on_a_phone_a_rider_opens_the_tracker_from_the_events_page(
    page: Page, live_server, rider, approved_competition, lang
):
    inject_session(page, live_server, rider)
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/{lang}/calendar/{approved_competition.pk}/")
    # Pressed from the keyboard: a click landed beside it while the page still scrolled, until they jumped (conftest.py)
    page.locator(".ride-with-tracker .btn").press("Enter")
    expect(page.locator(".tracker-hand-over .btn")).to_be_visible()
    page.wait_for_load_state("load")
    assert TrackerCode.objects.count() == 1
    assert page.evaluate("document.scrollingElement.scrollWidth <= document.scrollingElement.clientWidth")
    box = page.locator(".tracker-hand-over .btn").bounding_box()
    assert box and min(round(box["height"], 1), round(box["width"], 1)) >= 44, box
    # The address's QR code: square, large enough to scan from the screen, within the phone's width.
    qr = page.locator(".tracker-qr svg").bounding_box()
    assert qr and 160 <= round(qr["width"]) == round(qr["height"]) and qr["x"] + qr["width"] <= 360, qr


@pytest.mark.django_db(transaction=True)
def test_the_apps_sign_in_hands_the_entry_chosen_to_the_app(page: Page, live_server, rider, approved_competition):
    """The entry chosen and Continue pressed: the page that hands the code to the app, not the CSRF check's refusal --
    with no referrer at all the browser sent the form's Origin as null (the maintainer's phone, 2026-12-20)."""
    from trainer.app_tokens import s256

    inject_session(page, live_server, rider)
    challenge = s256("v" * 43)
    page.goto(f"{live_server.url}/en/tracker/sign-in/?challenge={challenge}&installation={'a' * 32}&state={'s' * 22}")
    page.locator(".tracker-sign-in .btn").press("Enter")
    expect(page.locator(".tracker-hand-over .btn")).to_be_visible()
    assert TrackerCode.objects.filter(challenge=challenge).count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_on_a_phone_the_apps_account_sign_in_lets_a_member_with_no_entry_in(page: Page, live_server, lang):
    """The app signs in to the account whatever entries there are (the maintainer, 2026-12-20): "Allow" pressed in a
    real browser hands the code over -- the CSRF check passes, as the entry's sign-in's had not --, a finger's 44 px."""
    from trainer.app_tokens import s256

    nobody = User.objects.create_user(  # confirmed: an unconfirmed address is sent to confirm it first
        username="e2e_nobody", email="e2e_nobody@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )
    inject_session(page, live_server, nobody)
    page.set_viewport_size({"width": 360, "height": 800})
    challenge = s256("v" * 43)
    query = f"?account=1&challenge={challenge}&installation={'a' * 32}&state={'s' * 22}"
    page.goto(f"{live_server.url}/{lang}/tracker/sign-in/{query}")
    allow = page.locator(".tracker-sign-in .btn")
    box = allow.bounding_box()
    assert box and min(round(box["height"], 1), round(box["width"], 1)) >= 44, box
    assert page.evaluate("document.scrollingElement.scrollWidth <= document.scrollingElement.clientWidth")
    assert not TrackerCode.objects.exists()  # nothing for opening the page
    allow.press("Enter")
    expect(page.locator(".tracker-hand-over .btn")).to_be_visible()
    assert TrackerCode.objects.filter(challenge=challenge, registration__isnull=True, user=nobody).count() == 1


@pytest.mark.django_db(transaction=True)
def test_the_trackers_pages_read_in_this_skin(page: Page, live_server, rider, approved_competition):
    """Their buttons and their quiet lines stay 4.5:1 (3:1 large) at rest, under the pointer and in focus."""
    inject_session(page, live_server, rider)
    page.goto(f"{live_server.url}/en/calendar/{approved_competition.pk}/")
    selectors = ".ride-with-tracker .btn, .ride-with-tracker .small"
    shortfalls = _shortfalls(page, selectors)
    page.locator(".ride-with-tracker .btn").press("Enter")
    expect(page.locator(".tracker-hand-over .btn")).to_be_visible()
    shortfalls += _shortfalls(page, ".tracker-hand-over .btn, .tracker-hand-over .small")
    page.goto(f"{live_server.url}/en/tracker/open/?code=x")
    shortfalls += _shortfalls(page, ".tracker-open .btn, .tracker-open .small")
    assert not shortfalls, shortfalls


def _shortfalls(page: Page, selectors: str) -> list[str]:
    page.add_style_tag(content=NO_FADES)
    found = []
    for control in page.locator(selectors).all():
        for state in ("rest", "hover", "focus"):
            _in_state(page, control, state)
            value = legibility(control)
            if value < (3 if is_large(control) else 4.5):
                found.append(f"{control.inner_text()!r} ({state}): {value:.2f}")
    return found


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_on_a_phone_the_cabinets_tracker_phone_is_taken_back_with_a_tap(
    page: Page, live_server, rider, approved_competition, lang
):
    """The cabinet's "Revoke" by a tracker phone takes a finger in every skin: 44 px, whatever height a skin gives
    a small button."""
    from tracking.models import TrackerKey

    entry = CompetitionRegistration.objects.get(user=rider)
    TrackerKey.objects.create(user=rider, registration=entry, digest="d" * 64, installation="a" * 32)
    inject_session(page, live_server, rider)
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/{lang}/accounts/profile/#tracker-phones")
    button = page.locator(".tracker-phone .btn").first
    expect(button).to_be_visible()
    box = button.bounding_box()
    assert box and box["height"] >= 44, box


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_a_rider_with_two_entries_chooses_one_by_a_finger(page: Page, live_server, rider, approved_competition, lang):
    """The event page's list of their entries and the app's sign-in's choice of them each take a finger, 44 px."""
    from trainer.app_tokens import s256

    CompetitionRegistration.objects.create(
        competition=approved_competition,
        user=rider,
        first_name="Ivan",
        last_name="Petrov",
        birth_date=datetime.date(1990, 6, 15),
        gender="M",
    )
    inject_session(page, live_server, rider)
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/{lang}/calendar/{approved_competition.pk}/")
    box = page.locator("#ride-entry").bounding_box()
    assert box and box["height"] >= 44, box
    query = f"?challenge={s256('v' * 43)}&installation={'a' * 32}&state={'s' * 22}"
    page.goto(f"{live_server.url}/{lang}/tracker/sign-in/{query}")
    choices = page.locator(".tracker-sign-in .tracking-check").all()
    assert len(choices) == 2
    for choice in choices:
        box = choice.bounding_box()
        assert box and box["height"] >= 44, box
