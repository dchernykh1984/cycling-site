"""The text an event's "Share" hands a chat (issue #613), in the page's language.

A line each, in this order: the day as the calendar's list of days heads it, the place, the title and
the link; a line with nothing to say is left out. The Russian and Kazakh days are written from their
code points: source files stay ASCII (see the pre-commit hook).
"""

import datetime
import re
from html import unescape

from django.test import TestCase
from django.urls import reverse
from django.utils.translation import override as translation_override

from accounts.models import User
from calendar_app.models import Competition
from calendar_app.share import chat_text
from calendar_app.views import day_groups
from locations.models import Location
from tests.language_urls import in_language

SUNDAY = datetime.date(2026, 12, 13)
LINK = "https://example.org/en/calendar/1/"
# "13 dekabrya, voskresen'e": the month in its genitive, as Russian writes a date
RUSSIAN_SUNDAY = (
    "13 \u0434\u0435\u043a\u0430\u0431\u0440\u044f, \u0432\u043e\u0441\u043a\u0440\u0435\u0441\u0435\u043d\u044c\u0435"
)
# "13 zheltoqsan, zheksenbi", as the calendar's list of days writes a Kazakh day
KAZAKH_SUNDAY = (
    "13 \u0436\u0435\u043b\u0442\u043e\u049b\u0441\u0430\u043d, \u0436\u0435\u043a\u0441\u0435\u043d\u0431\u0456"
)


def _place(*names, hidden=()):
    """A chain of places from the country down to the venue, each called alike in the three languages;
    the levels in ``hidden`` (1 the country ... 4 the venue) are stand-ins nobody named."""
    node = None
    for depth, name in enumerate(names, start=1):
        fields = {"name": name, "name_ru": name, "name_kk": name, "name_en": name, "is_hidden": depth in hidden}
        node = Location.add_root(**fields) if node is None else node.add_child(**fields)
    return node


def _event(**kwargs):
    fields = {
        "title_ru": "Voskresnyi zaezd",
        "title_en": "Sunday ride",
        "date_start": SUNDAY,
        "status": Competition.Status.APPROVED,
    }
    fields.update(kwargs)
    return Competition.objects.create(**fields)


def _text(event, language="en"):
    with translation_override(language):
        return chat_text(event, LINK)


class ChatTextTests(TestCase):
    def test_a_line_each_for_the_day_the_place_the_title_and_the_link(self):
        event = _event(location=_place("Kazakhstan", "Almaty Region", "Almaty", "Medeu"))
        self.assertEqual(_text(event), f"13 December, Sunday\nMedeu, Almaty\nSunday ride\n{LINK}")

    def test_russian_names_the_month_in_its_case_and_the_title_in_russian(self):
        self.assertEqual(_text(_event(), "ru").splitlines()[:2], [RUSSIAN_SUNDAY, "Voskresnyi zaezd"])

    def test_kazakh_names_the_day_as_the_calendar_writes_it_and_the_title_in_kazakh(self):
        event = _event(title_kk="Zheksenbi zaezd")
        self.assertEqual(_text(event, "kk").splitlines()[:2], [KAZAKH_SUNDAY, "Zheksenbi zaezd"])

    def test_the_day_reads_as_the_list_of_days_heads_it_in_every_language(self):
        event = _event()
        for language in ("ru", "kk", "en"):
            with self.subTest(language=language), translation_override(language):
                self.assertEqual(chat_text(event, LINK).splitlines()[0], day_groups([event])[0]["label"])

    def test_an_event_over_several_days_names_the_day_it_ends(self):
        event = _event(date_end=SUNDAY + datetime.timedelta(days=2))
        self.assertEqual(_text(event).splitlines()[0], "13 December, Sunday \u2013 15 December")

    def test_the_start_time_follows_the_day_it_falls_on(self):
        """The start (#614) on the clock at the event's place (the review, 2026-12-10); none without one."""
        from calendar_app.models import CompetitionScheduleItem

        place = _place("Kazakhstan", "Almaty Region", "Almaty", "Medeu")
        Location.objects.filter(pk=place.pk).update(lat="43.15", lng="77.05")
        event = _event(location=Location.objects.get(pk=place.pk))
        CompetitionScheduleItem.objects.create(competition=event, day=1, time=datetime.time(7, 30))
        self.assertEqual(_text(event).splitlines()[0], "13 December, Sunday")
        CompetitionScheduleItem.objects.create(competition=event, day=1, time=datetime.time(8, 0), is_start=True)
        self.assertEqual(_text(event).splitlines()[0], "13 December, Sunday, 08:00")
        Competition.objects.filter(pk=event.pk).update(date_end=SUNDAY + datetime.timedelta(days=1))
        CompetitionScheduleItem.objects.filter(competition=event, is_start=True).update(day=2)
        later = Competition.objects.get(pk=event.pk)
        self.assertEqual(_text(later).splitlines()[0], "13 December, Sunday \u2013 14 December, 08:00")

    def test_without_a_named_place_the_line_is_left_out(self):
        stand_ins = _place("Other country", "Other region", "Other city", "Other location", hidden={1, 2, 3, 4})
        for case, event in (("no place", _event()), ("stand-ins only", _event(location=stand_ins))):
            with self.subTest(case):
                self.assertEqual(_text(event), f"13 December, Sunday\nSunday ride\n{LINK}")

    def test_a_stand_in_venue_is_named_by_its_city(self):
        event = _event(location=_place("Kazakhstan", "Almaty Region", "Almaty", "Other location", hidden={4}))
        self.assertEqual(_text(event).splitlines()[1], "Almaty")

    def test_a_venue_in_a_stand_in_city_is_named_alone(self):
        event = _event(location=_place("Kazakhstan", "Almaty Region", "Other city", "Medeu", hidden={3}))
        self.assertEqual(_text(event).splitlines()[1], "Medeu")

    def test_with_no_venue_or_city_of_its_own_the_nearest_place_above_names_it(self):
        for region, hidden, named in (
            ("Almaty Region", {3, 4}, "Almaty Region"),
            ("Other region", {2, 3, 4}, "Kazakhstan"),
        ):
            place = _place("Kazakhstan", region, "Other city", "Other location", hidden=hidden)
            with self.subTest(named):
                self.assertEqual(_text(_event(location=place)).splitlines()[1], named)

    def test_a_venue_called_as_its_city_is_named_once(self):
        event = _event(location=_place("Kazakhstan", "Almaty Region", "Almaty", "Almaty"))
        self.assertEqual(_text(event).splitlines()[1], "Almaty")


def _shared_text(html):
    m = re.search(r'share-btn[^>]*data-share-text="([^"]*)"', html, re.S)
    return unescape(m.group(1)) if m else None


class EventPageTests(TestCase):
    def test_the_page_hands_over_the_text_in_its_own_language(self):
        event = _event()
        for language, day in (("ru", RUSSIAN_SUNDAY), ("kk", KAZAKH_SUNDAY), ("en", "13 December, Sunday")):
            with self.subTest(language=language):
                address = in_language(reverse("competition_detail", args=[event.pk]), language)
                lines = _shared_text(self.client.get(address).content.decode()).splitlines()
                self.assertEqual(lines[0], day)
                self.assertTrue(lines[-1].startswith("http"), lines)
                self.assertTrue(lines[-1].endswith(address), lines)

    def test_an_invite_only_events_text_carries_its_invitation_link(self):
        author = User.objects.create_user(
            username="author", email="author@example.com", password="pw", role=User.Role.ORGANIZER
        )
        event = _event(submitted_by=author, invite_only=True)
        self.client.force_login(author)
        text = _shared_text(self.client.get(reverse("competition_detail", args=[event.pk])).content.decode())
        invitation = reverse("competition_invite", args=[event.pk, event.invite_key])
        self.assertTrue(text.splitlines()[-1].endswith(invitation), text)
