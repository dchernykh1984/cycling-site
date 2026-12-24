"""A NUL character in an address is dropped: Postgres refuses it, and the page was a 500 (audit, 2026-12-24)."""

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone

from calendar_app.models import Competition

pytestmark = pytest.mark.django_db


def test_a_nul_character_in_an_address_is_dropped_not_a_server_error():
    owner = get_user_model().objects.create_user("o", "o@example.com", "pw", role="organizer")
    event = Competition.objects.create(
        title_ru="Zz",
        title_en="Zzquery",
        date_start=timezone.localdate(),
        submitted_by=owner,
        status=Competition.Status.APPROVED,
    )
    for address in (
        "/en/search/?query=%00",
        "/en/search/?query=Zz%00query",
        "/en/api/teams/autocomplete/?q=%00",
        "/en/api/cities/autocomplete/?q=a%00b",
        f"/en/calendar/{event.pk}/photos/?bib=%001",
        f"/en/calendar/{event.pk}/photos/archive/?bib=%00",
    ):
        page = Client(raise_request_exception=False).get(address)
        assert page.status_code < 500, (address, page.status_code)
    found = Client().get("/en/search/?query=Zz%00query")
    assert [e.pk for e in found.context["competition_results"]] == [event.pk]
