"""Five events in time -- one over, one in the third of its days, today's, tomorrow's and one whose year was mistyped --
through every list, map, feed and search of the site: which of them each shows.

An event of several days used to be shown or not by its first day alone in one list and by its last in another, and only
today's was ever tried (audit, 2026-12-24). A new list takes a line of the table.
"""

import datetime

import pytest
from django.test import Client
from django.utils import timezone

from locations.models import Location
from registrations.tests import make_open_competition

#: From the first day to the last, in days from today.
DAYS = {"over": (-4, -1), "third-day": (-2, 1), "today": (0, None), "tomorrow": (1, None)}
AHEAD = {"third-day", "today", "tomorrow"}
OF_THE_MONTH = {"over", *AHEAD}
EVERY = {*OF_THE_MONTH, "year-26"}

SHOWN = {
    "/ru/calendar/": AHEAD,
    "/ru/calendar/list/": AHEAD,
    "/ru/calendar/list/?period=upcoming": AHEAD,
    "/ru/calendar/list/?date_from={today}&date_to={today}": {"third-day", "today"},
    "/ru/calendar/list/?date_from={before}&date_to={after}": OF_THE_MONTH,
    "/ru/calendar/events/?start={before}&end={after}": OF_THE_MONTH,
    "/ru/calendar/map/events/?date_from={today}&date_to={today}": {"third-day", "today"},
    "/ru/calendar/map/events/?date_from={before}&date_to={after}": OF_THE_MONTH,
    "/ru/calendar/calendar.ics": OF_THE_MONTH,
    "/ru/calendar/events.rss": EVERY,  # what was added lately, whenever it takes place
    "/ru/calendar/events.atom": EVERY,
    "/ru/search/?query=zq": EVERY,
    "/api/v1/competitions/": EVERY,
}


@pytest.fixture
def events(db):
    names = {"name_ru": "Zq", "name_kk": "Zq", "name_en": "Zq"}
    place = Location.add_root(**names).add_child(**names).add_child(**names).add_child(**names, lat=43.2, lng=76.9)
    today = timezone.localdate()
    days = {
        name: [None if day is None else today + datetime.timedelta(days=day) for day in span]
        for name, span in DAYS.items()
    }
    days["year-26"] = [datetime.date(26, 5, 1), None]
    return {
        name: make_open_competition(title=f"zq-{name}", date_start=first, date_end=last, location=place)
        for name, (first, last) in days.items()
    }


def _body(answer) -> str:
    return (answer.getvalue() if answer.streaming else answer.content).decode()


@pytest.mark.parametrize("address", SHOWN)
def test_a_list_shows_the_events_of_its_days(events, address):
    today = timezone.localdate()
    around = datetime.timedelta(days=15)
    answer = Client().get(address.format(today=today, before=today - around, after=today + around))
    assert answer.status_code == 200
    assert {name for name in events if f"zq-{name}" in _body(answer)} == SHOWN[address]


@pytest.mark.parametrize("name", [*DAYS, "year-26"])
def test_an_event_of_any_day_opens(events, name):
    pk = events[name].pk
    for address in (f"/ru/calendar/{pk}/", f"/ru/calendar/{pk}/event.ics", f"/api/v1/competitions/{pk}"):
        assert Client().get(address).status_code == 200, address
