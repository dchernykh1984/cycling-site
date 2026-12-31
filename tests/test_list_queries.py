"""A page asks the database the same number of times however many rows it lists.

A query a row is not seen on a computer with three events in its database and is a slow page on the site. Every page and
every reading operation of the API is opened by the owner, a member and a guest, then again with more rows in every list
there is (audit, 2026-12-24).
"""

import re
from collections import Counter
from http import HTTPStatus

import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext

from tests.test_api_bad_values import OPERATIONS, _address
from tests.whole_site import World

#: The pages that ask more for each of their rows, and why that was left so.
KNOWN = {
    "registrations:register": "two a person: whom an event refuses twice is asked person by person (rows_for)",
    "account_profile": "three an entry of an event with photos: its bibs and its photos (registration_summary)",
    "event_photos:event": "the same three for each entry the reader looks after",
    "calendar_moderate": "six a waiting change: its old and its new place and schedule (changes.differences)",
    "GET /event-photos/me/registrations": "the same three",
    "GET /ratings/pending": "two an event waiting for a review: its protocols, the second kept a day (started_bibs)",
}


#: What nobody opens in this world, by what it would take: the tests that go round the site say nothing of these.
UNOPENED = {
    "an answer of another site": {
        "event_photos:bib_archive",
        "event_photos:declared_archive",
        "event_photos:registration_archive",
        "event_photos:thumb",
        "github_callback",
        "google_callback",
        "google_login_by_token",
        "socialaccount_login_error",
        "strava_callback",
        "virtual_ride_strava_connect",
        "GET /event-photos/competitions/{competition_id}/photos/archive",
        "GET /event-photos/declared-bibs/{declared_bib_id}/photos/archive",
        "GET /event-photos/photos/{photo_id}/thumbnail",
        "GET /event-photos/registrations/{registration_id}/photos/archive",
        "GET /training/intervals/workouts",
        "GET /training/intervals/workouts/{event_id}",
        "GET /virtual-ride/intervals/workouts",
        "GET /virtual-ride/intervals/workouts/{event_id}",
        "GET /virtual-ride/rides/{ride_id}/intervals",
        "GET /virtual-ride/rides/{ride_id}/strava",
        "GET /virtual-ride/strava/segments",
        "GET /virtual-ride/strava/segments/{segment_id}",
    },
    "a word of the phone's or the desktop app": {
        "tracker_sign_in",
        "virtual_ride_app_allow",
        "GET /tracker/entries",
        "GET /tracker/state",
    },
    "a file or a track the world has none of": {
        "calendar_draft_picture",
        "GET /competitions/{competition_id}/track",
        "GET /competitions/{competition_id}/tracking/tracks/{registration}",
        "GET /live-stats/{competition_id}/{bib}",
        "GET /virtual-ride/rides/{ride_id}/file",
    },
    "a password to ask for again": {"account_reauthenticate", "wagtailcore_authenticate_with_password"},
    "a person on their way: a consent or a password still to give, a code sent, another site's sign-up": {
        "account_change_password",
        "account_confirm_login_code",
        "account_privacy_consent",
        "socialaccount_signup",
    },
    "no page of its own: it sends on to a file, the app, an invitation's event, an address of today": {
        "event_photos:open",
        "gallery_albums",
        "tracking_invite",
        "virtual_ride_app_open",
        "wagtailcore_login",
        "GET /event-photos/photos/{photo_id}/open",
    },
}


@pytest.fixture
def world(db, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    world = World()
    world.grow(2)
    return world


def _asked(client: Client, address: str) -> Counter:
    """The queries of a page by their words, without their values; its second opening's, what the site keeps kept."""
    client.get(address)
    with CaptureQueriesContext(connection) as queries:
        status = client.get(address).status_code
    assert status < HTTPStatus.INTERNAL_SERVER_ERROR or "thumb" in address, address  # a thumbnail is another site's
    return Counter(re.sub(r"'[^']*'|\b\d+\b", "?", re.sub(r"IN \([^)]*\)", "IN ()", one["sql"])) for one in queries)


def _grown(world, client: Client, addresses: dict[str, str]) -> str:
    few = {name: _asked(client, address) for name, address in addresses.items()}
    world.grow(4)
    told = []
    for name, address in addresses.items():
        many = _asked(client, address)
        if many.total() > few[name].total() and name not in KNOWN:
            told.append(f"{name}: {few[name].total()} -> {many.total()}: {(many - few[name]).most_common(2)}"[:900])
    return "\n".join(told)


def _operations(world) -> dict[str, str]:
    """The addresses of all the API gives to read."""
    known, addresses = world.of_api, {}
    for operation, told in OPERATIONS.items():
        if operation.startswith("GET "):
            asked = [p["name"] for p in told.get("parameters", []) if p.get("required") and p["in"] == "query"]
            addresses[operation] = _address(operation, known, **{name: known.get(name, 1) for name in asked})
    return addresses


def test_no_address_is_passed_by_in_silence(world):
    """A page of a new kind asks for something of its own: until ``World`` holds it the answer is a refusal or another
    page, and no test that goes round the site has read this one."""
    addresses, opened = world.pages() | _operations(world), set()
    for person in (world.owner, world.rider, None):
        client = Client(headers={"Authorization": f"Bearer {person.api_token}"} if person else {})
        if person:
            client.force_login(person)
        for name in addresses.keys() - opened:
            if client.get(addresses[name]).status_code in (HTTPStatus.OK, HTTPStatus.METHOD_NOT_ALLOWED):
                opened.add(name)
    assert addresses.keys() - opened == set().union(*UNOPENED.values())


@pytest.mark.parametrize("visitor", ["owner", "organizer", "rider", None])
def test_more_rows_ask_no_more_of_a_page(world, visitor):
    client = Client()
    if visitor:
        client.force_login(getattr(world, visitor))
    assert not _grown(world, client, world.pages())


@pytest.mark.parametrize("visitor", ["owner", "rider", None])
def test_more_rows_ask_no_more_of_the_api(world, visitor):
    client = Client(headers={"Authorization": f"Bearer {getattr(world, visitor).api_token}"} if visitor else {})
    assert not _grown(world, client, _operations(world))
