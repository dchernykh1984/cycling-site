"""Connecting Strava from the profile's card of connected services, and taking it back (the maintainer, 2026-12-03).

A member connected Strava, got someone else's account -- the one signed in on strava.com in their browser --, removed
it and connected again, and the same account came back each time: Strava's own default sends an athlete who allowed
the site before straight back, without its page. Strava is stood in for here: the site's redirect to it is answered as
Strava answers such an athlete, with nothing shown, so only the site's side is under test.
"""

import html
from unittest import mock
from urllib.parse import parse_qs, urlparse

import pytest
from allauth.socialaccount.models import SocialAccount
from allauth.socialaccount.providers.strava.views import StravaOAuth2Adapter
from playwright.sync_api import Page, expect

from accounts.models import User
from tests.e2e.conftest import inject_session

#: the athlete signed in on strava.com in the member's browser: not the member
OTHER = {"id": 777, "firstname": "Other", "lastname": "Rider"}
TOKEN = {"access_token": "t", "token_type": "Bearer", "expires_in": 21600, "refresh_token": "r"}


@pytest.fixture
def strava(page: Page, settings):
    """Strava, as it answers an athlete who allowed the site before: straight back with that athlete. What the site
    asked it for is kept, one address a connection."""
    settings.SOCIALACCOUNT_PROVIDERS = {
        **settings.SOCIALACCOUNT_PROVIDERS,
        "strava": {**settings.SOCIALACCOUNT_PROVIDERS["strava"], "APP": {"client_id": "1", "secret": "s"}},
    }
    asked: list[dict] = []

    def answer(route):
        # Playwright does not route the hop of a redirect, so the site's own answer is read and its way to Strava
        # turned straight back to the site: the card's own Strava button goes there at once (one connection, the
        # maintainer, 2026-12-05), allauth's own page by a form
        if route.request.method != "POST" and "/virtual-ride/strava/connect/" not in route.request.url:
            route.continue_()
            return
        response = route.fetch(max_redirects=0)
        where = response.headers.get("location", "")
        if not where.startswith(StravaOAuth2Adapter.authorize_url):
            route.fulfill(response=response)
            return
        query = parse_qs(urlparse(where).query)
        asked.append(query)
        back = f"{query['redirect_uri'][0]}?code=c&state={query['state'][0]}&scope=read"
        # a page that goes on at once rather than a 302, which WebKit does not let a route answer with; the site's
        # cookies come with it
        headers = {name: value for name, value in response.headers.items() if name.lower() != "location"}
        page_back = f'<meta http-equiv="refresh" content="0;url={html.escape(back)}">'
        route.fulfill(status=200, headers={**headers, "content-type": "text/html"}, body=page_back)

    page.route("**/accounts/strava/login/**", answer)
    page.route("**/virtual-ride/strava/connect/**", answer)
    page.route("https://www.strava.com/**", lambda route: route.abort())  # nothing reaches the real one
    with (
        mock.patch("allauth.socialaccount.providers.oauth2.client.OAuth2Client.get_access_token", return_value=TOKEN),
        mock.patch.object(
            StravaOAuth2Adapter,
            "complete_login",
            autospec=True,
            side_effect=lambda adapter, request, app, token, **kw: adapter.get_provider().sociallogin_from_response(
                request, OTHER
            ),
        ),
    ):
        yield asked


def _strava_row(page: Page):
    return page.locator("#service-strava")


def _connect(page: Page) -> None:
    # pressed rather than tapped: back on the card by its #anchor, WebKit was still scrolling to it, and a tap
    # meanwhile landed nowhere (the iPhone job, 2026-12-03), until pages jumped; Strava's own button goes there at once
    _strava_row(page).get_by_role("link", name="Connect with Strava").press("Enter")
    page.wait_for_url("**/accounts/profile/#services")


@pytest.mark.django_db(transaction=True)
def test_someone_else_s_strava_is_named_taken_back_in_one_tap_and_strava_asked_each_time(
    page: Page, live_server, strava
):
    member = User.objects.create_user(
        username="connector", email="connector@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )
    inject_session(page, live_server, member)
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/en/accounts/profile/")
    for _ in range(2):
        _connect(page)
        # whose account it is, in the message and on the card, with the athlete's page to look at
        expect(page.locator(".alert").filter(has_text="Strava is connected: Other Rider.")).to_be_visible()
        link = _strava_row(page).get_by_role("link", name="Other Rider")
        expect(link).to_have_attribute("href", "https://www.strava.com/athletes/777")
        assert list(SocialAccount.objects.filter(user=member).values_list("uid", flat=True)) == ["777"]
        # no page of radio buttons; pressed, as the link above is
        _strava_row(page).get_by_role("button", name="Disconnect Strava").press("Enter")
        page.wait_for_url("**/accounts/profile/#services")
        expect(_strava_row(page)).to_contain_text("Not connected.")
        assert not SocialAccount.objects.filter(user=member).exists()
    # Strava showed its page each time, the athlete signed in there named on it: the way out of the loop; and it was
    # asked for everything the site does with it, the one connection
    assert [query.get("approval_prompt") for query in strava] == [["force"], ["force"]]
    assert {query["scope"][0] for query in strava} == {"read,activity:write,activity:read_all"}
