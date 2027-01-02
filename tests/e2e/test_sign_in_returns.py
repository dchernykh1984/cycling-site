"""Signing in from the header brings the reader back to the page they were on.

It brought them to the home page, so a reader who opened an event from a chat and signed in to
enter the race had to find the race again.
"""

from urllib.parse import urlencode

import pytest
from django.utils.translation import gettext
from django.utils.translation import override as translation_override
from playwright.sync_api import Page, expect

from calendar_app.models import Competition
from tests.e2e.conftest import UPCOMING


@pytest.mark.django_db(transaction=True)
def test_signing_in_from_the_header_returns_to_the_event(page: Page, live_server):
    from allauth.account.models import EmailAddress

    from accounts.models import User

    user = User.objects.create_user(
        username="e2e_back", email="e2e_back@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )
    EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
    event = Competition.objects.create(
        title_ru="E2E sign-in race", date_start=UPCOMING, status=Competition.Status.APPROVED
    )
    with translation_override("ru"):
        log_in = gettext("Log in")
    page.set_viewport_size({"width": 1280, "height": 800})
    page.goto(f"{live_server.url}/ru/calendar/{event.pk}/")
    page.locator("header, nav").get_by_role("link", name=log_in, exact=True).first.click()
    page.locator("input[name='login']").fill(user.email)
    # Enter, not the button: the site's font, come in the very moment of the click, moved the button from under the
    # mouse, and nothing was sent (CI, 2027-01-01)
    page.locator("input[name='password']").fill("testpass123!")
    page.locator("input[name='password']").press("Enter")
    expect(page).to_have_url(f"{live_server.url}/ru/calendar/{event.pk}/")


@pytest.mark.browser_context_args(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/159.0.0.0 Safari/537.36")
@pytest.mark.django_db(transaction=True)
def test_the_app_s_allow_button_is_seen_on_a_laptop_right_after_the_sign_in(page: Page, live_server):
    """Under the list of what the app may do, "Allow" stood below a laptop's first screen, and the page greeted the
    member with "signed in": they went back to the app, still a Guest there (the maintainer, 2027-01-02)."""
    from allauth.account.models import EmailAddress

    from accounts.models import User

    user = User.objects.create_user(
        username="e2e_app", email="e2e_app@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )
    EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
    asked = {
        "redirect_uri": "http://127.0.0.1:52811/callback",
        "state": "s-1",
        "code_challenge": "A" * 43,
        "code_challenge_method": "S256",
        "installation": "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d",
        "name": "Virtual Ride, win32",
    }
    allow = page.locator("button[name='allow']")
    for lang in ("ru", "kk", "en"):
        page.context.clear_cookies()
        page.context.add_cookies([{"name": "django_language", "value": lang, "url": live_server.url}])
        # a laptop of 1366x768 leaves a page about this much of its height
        page.set_viewport_size({"width": 1366, "height": 625})
        page.goto(f"{live_server.url}/{lang}/virtual-ride/app/allow/?{urlencode(asked)}")
        page.locator("input[name='login']").fill(user.email)
        page.locator("input[name='password']").fill("testpass123!")
        page.locator("input[name='password']").press("Enter")
        expect(allow).to_be_in_viewport(ratio=1)
