"""What a virtual ride takes to Strava and intervals.icu: its wind, the invitation, the rider's language, the page."""

import datetime

from django.test import TestCase, override_settings
from django.utils import timezone, translation
from django.utils.translation import gettext
from wagtail.models import Site

from accounts.models import User
from calendar_app.models import Competition, CompetitionInvite
from trainer.invitation import WIND_FROM, club_name, invitation, ride_description, ride_name, wind_words
from trainer.models import GroupRide, VirtualRide

NAMED = {"SITE_BASE_URL": "https://ride.test/", "ORGANIZATION_SHORT_NAME": "UBT", "ORGANIZATION_NAME": "Big Club"}


def _words(language: str, club: str) -> str:
    with translation.override(language):
        return gettext("Ride with %(club)s!") % {"club": club}


WIND_LINE = "Virtual wind: %(ms)s m/s (%(kmh)s km/h), %(from)s"
EVENT_TITLES = {"ru": "Night race (ru)", "kk": "Night race (kk)", "en": "Night race (en)"}


def _wind(language: str, ms: int, kmh: int, point: str) -> str:
    with translation.override(language):
        return gettext(WIND_LINE) % {"ms": ms, "kmh": kmh, "from": gettext(point)}


@override_settings(**NAMED)
class InvitationTests(TestCase):
    def test_the_rider_s_own_language_names_the_words_and_the_page(self):
        for language in ("ru", "kk", "en"):
            rider = User(username=language, preferred_language=language)
            with translation.override("en" if language != "en" else "ru"):  # whatever the request came in
                text = invitation(rider)
            self.assertEqual(text, f"{_words(language, 'UBT')}\nhttps://ride.test/{language}/virtual-ride/")

    def test_without_a_choice_the_language_of_the_request_decides(self):
        with translation.override("kk"):
            text = invitation(User(username="anna"))
        self.assertEqual(text, f"{_words('kk', 'UBT')}\nhttps://ride.test/kk/virtual-ride/")

    def test_each_language_has_its_own_words(self):
        self.assertEqual(len({_words(language, "UBT") for language in ("ru", "kk", "en")}), 3)

    def test_the_club_is_the_short_name_then_the_full_one_then_the_site_s(self):
        self.assertEqual(club_name(), "UBT")
        with override_settings(ORGANIZATION_SHORT_NAME=""):
            self.assertEqual(club_name(), "Big Club")
        Site.objects.filter(is_default_site=True).update(site_name="Cycling")
        with override_settings(ORGANIZATION_SHORT_NAME="", ORGANIZATION_NAME=""):
            self.assertEqual(club_name(), "Cycling")
            Site.objects.update(site_name="")
            with translation.override("en"):
                self.assertEqual(invitation(User(username="anna")), "https://ride.test/en/virtual-ride/")


@override_settings(**NAMED)
class WindInTheDescriptionTests(TestCase):
    """Strava takes no weather with an activity: the wind of a ride goes into its description, as to intervals.icu."""

    def _ride(self, language="", **wind):
        return VirtualRide(user=User(username="anna", preferred_language=language), route="center", **wind)

    def test_a_ride_without_wind_says_nothing_of_it(self):
        ride = self._ride("ru")
        self.assertEqual(ride_description(ride), invitation(ride.user))

    def test_a_ride_with_wind_names_it_after_the_invitation_in_the_rider_s_language(self):
        for language in ("ru", "kk", "en"):
            ride = self._ride(language, wind_ms=5, wind_from_deg=180)
            with translation.override("en" if language != "en" else "ru"):  # whatever the request came in
                text = ride_description(ride)
            self.assertEqual(text, f"{invitation(ride.user)}\n{_wind(language, 5, 18, 'from the south')}")

    def test_the_point_is_the_nearest_of_the_trainer_s_eight(self):
        # race.js names it Math.round(from / 45) % 8
        for degrees, point in (
            (0, "from the north"),
            (22, "from the north"),
            (23, "from the north-east"),
            (90, "from the east"),
            (225, "from the south-west"),
            (337, "from the north-west"),
            (338, "from the north"),
            (359, "from the north"),
        ):
            with translation.override("en"):
                words = wind_words(self._ride(wind_ms=3, wind_from_deg=degrees))
            self.assertTrue(words.endswith(point), (degrees, words))

    def test_a_half_rounds_up_as_the_trainer_rounds_it(self):
        # Python's round() takes 2.5 to 2; the trainer shows 3
        with translation.override("en"):
            self.assertIn("3 m/s (9 km/h)", wind_words(self._ride(wind_ms=2.5, wind_from_deg=0)))

    def test_every_point_and_the_line_have_their_own_words_in_russian_and_kazakh(self):
        for language in ("ru", "kk"):
            with translation.override(language):
                for msgid in (*WIND_FROM, WIND_LINE):
                    self.assertNotEqual(gettext(msgid), msgid, (language, msgid))


class RideNameTests(TestCase):
    """A ride goes to Strava and intervals.icu under the name of the event it was ridden in, else of its route."""

    def setUp(self):
        self.rider = User.objects.create_user(username="anna", preferred_language="kk")
        self.group = GroupRide.objects.create(route="center", host=self.rider, start_at=timezone.now())

    def _event(self, days=0, **fields):
        published = {"status": Competition.Status.APPROVED}
        titles = {f"title_{language}": title for language, title in EVENT_TITLES.items()}
        return Competition.objects.create(
            **{**published, **titles, **fields}, date_start=timezone.localdate() + datetime.timedelta(days=days)
        )

    def _name(self, group=None, route_name="Center loop", rider=None):
        return ride_name(VirtualRide(user=rider or self.rider, route="center", route_name=route_name, group=group))

    def test_a_ride_in_no_event_is_named_after_its_route(self):
        self.assertEqual(self._name(), "Center loop")
        self.assertEqual(self._name(self.group), "Center loop")
        self.assertEqual(self._name(route_name=""), "center")

    def test_a_race_held_by_an_event_is_named_after_it_in_the_rider_s_language(self):
        GroupRide.objects.filter(pk=self.group.pk).update(competition=self._event())
        self.group.refresh_from_db()
        for language, title in EVENT_TITLES.items():
            self.rider.preferred_language = language
            with translation.override("en" if language != "en" else "ru"):  # whatever the request came in
                self.assertEqual(self._name(self.group), title)

    def test_a_ride_an_event_was_made_from_is_named_after_it(self):
        # a coffee ride: a ride together, which holds no event's timing, made into an event on the page
        self.group.kind = GroupRide.Kind.RIDE
        self.group.save()
        self._event(virtual_ride=self.group.pk, title_kk="", title_en="")
        self.assertEqual(self._name(self.group), EVENT_TITLES["ru"], "a title in one language names it in every one")

    def test_the_event_holding_the_race_comes_before_another_made_from_it(self):
        self._event(days=-1, virtual_ride=self.group.pk, title_kk="Announcement")
        GroupRide.objects.filter(pk=self.group.pk).update(competition=self._event())
        self.group.refresh_from_db()
        self.assertEqual(self._name(self.group), EVENT_TITLES["kk"])

    def test_an_event_closed_to_the_rider_names_nothing(self):
        author = User.objects.create_user(username="org", role=User.Role.ORGANIZER)
        for closed in (
            {"is_deleted": True, "submitted_by": self.rider},
            {"is_hidden": True, "submitted_by": author},
            {"invite_only": True, "submitted_by": author},
            {"status": Competition.Status.PENDING_APPROVAL, "submitted_by": author},
        ):
            GroupRide.objects.filter(pk=self.group.pk).update(competition=self._event(**closed))
            self.group.refresh_from_db()
            self.assertEqual(self._name(self.group), "Center loop", closed)

    def test_an_unpublished_event_names_nobody_s_ride_whatever_their_role(self):
        riders = [self.rider] + [
            User.objects.create_user(username=role, role=role) for role in (User.Role.ORGANIZER, User.Role.ADMIN)
        ]
        for status in (Competition.Status.DRAFT, Competition.Status.PENDING_APPROVAL, Competition.Status.REJECTED):
            event = self._event(virtual_ride=self.group.pk, status=status, submitted_by=self.rider)
            for rider in riders:  # its author, a moderator, an admin
                self.assertEqual(self._name(self.group, rider=rider), "Center loop", (status, rider.role))
            event.delete()

    def test_an_invite_only_event_names_the_rides_of_those_let_in(self):
        event = self._event(virtual_ride=self.group.pk, invite_only=True)
        CompetitionInvite.objects.create(competition=event, user=self.rider)
        self.assertEqual(self._name(self.group), EVENT_TITLES["kk"])
