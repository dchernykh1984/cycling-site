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
from tests.whole_site import World, named_addresses

#: The pages that ask more for each of their rows, and why that was left so.
KNOWN = {
    "registrations:register": "two a person: whom an event refuses twice is asked person by person (rows_for)",
    "account_profile": "three an entry of an event with photos: its bibs and its photos (registration_summary)",
    "event_photos:event": "the same three for each entry the reader looks after",
    "calendar_moderate": "six a waiting change: its old and its new place and schedule (changes.differences)",
    "GET /event-photos/me/registrations": "the same three",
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


@pytest.mark.parametrize("visitor", ["owner", "organizer", "rider", None])
def test_more_rows_ask_no_more_of_a_page(world, visitor):
    client = Client()
    if visitor:
        client.force_login(getattr(world, visitor))
    assert not _grown(world, client, {name: world.address(name) for name in named_addresses()})


@pytest.mark.parametrize("visitor", ["owner", "rider", None])
def test_more_rows_ask_no_more_of_the_api(world, visitor):
    known = world.of_api
    addresses = {}
    for operation, told in OPERATIONS.items():
        if operation.startswith("GET "):
            needed = {p["name"]: known.get(p["name"], 1) for p in told.get("parameters", []) if p.get("required")}
            addresses[operation] = _address(operation, known, **needed)
    client = Client(headers={"Authorization": f"Bearer {getattr(world, visitor).api_token}"} if visitor else {})
    assert not _grown(world, client, addresses)
