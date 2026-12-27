"""The event form draws each of its own blocks once.

The submit and edit pages render most fields in one generic loop and give a few of them a block of
their own. A field with its own block has to be kept out of the loop, or the page shows it twice --
which is what happened to the link preview upload: two file pickers under two different labels.
"""

import datetime

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext

from accounts.models import User
from calendar_app.models import Competition
from calendar_app.views import EVENT_DRAFT
from trainer.models import GroupRide


class _EventFormPages(TestCase):
    """The submit page and an event's edit page, as an organizer sees them."""

    @classmethod
    def setUpTestData(cls):
        cls.organizer = User.objects.create_user(
            username="org", email="org@example.com", password="pw", role=User.Role.ORGANIZER
        )
        cls.event = Competition.objects.create(
            title_ru="Race",
            date_start=datetime.date(2030, 1, 1),
            status=Competition.Status.APPROVED,
            submitted_by=cls.organizer,
        )

    def _pages(self):
        self.client.force_login(self.organizer)
        # the empty form as "New event" opens it: a member with events of their own meets the Repeat list first (#613)
        for name, url in (
            ("submit", reverse("calendar_submit") + "?new=1"),
            ("edit", reverse("competition_edit", args=[self.event.pk])),
        ):
            yield name, self.client.get(url).content.decode()


class FormFieldsDrawnOnceTests(_EventFormPages):
    def test_the_preview_upload_appears_once(self):
        for name, html in self._pages():
            with self.subTest(page=name):
                self.assertEqual(html.count('name="preview_image"'), 1)

    def test_the_invite_only_tick_appears_once(self):
        for name, html in self._pages():
            with self.subTest(page=name):
                self.assertEqual(html.count('name="invite_only"'), 1)

    def test_the_invite_only_box_says_that_the_events_virtual_ride_closes_with_it(self):
        """(the maintainer, 2026-12-26) and says nothing of one to an event that has none."""
        words = "Its virtual ride is seen by them alone too."
        with translation.override("en"):
            for name, html in self._pages():
                with self.subTest(page=name):
                    self.assertNotIn(words, html)
            ride = GroupRide.objects.create(
                route="oldtown", host=self.organizer, start_at=timezone.now() + datetime.timedelta(days=5)
            )
            Competition.objects.filter(pk=self.event.pk).update(virtual_ride=ride.pk)
            self.assertIn(words, dict(self._pages())["edit"])
            session = self.client.session
            session[EVENT_DRAFT] = {"title_ru": "Ride", "virtual_ride": ride.pk}
            session.save()
            self.assertContains(self.client.get(reverse("calendar_submit") + "?draft=1"), words)


class MistakesTests(_EventFormPages):
    def test_two_mistakes_of_one_field_are_told_apart(self):
        self.client.force_login(self.organizer)
        with translation.override("en"):
            page = self.client.post(reverse("calendar_submit"), {"title_ru": "Race", "url_announcement": "x " * 150})
        self.assertContains(page, "Enter a valid URL. Ensure this value has at most 200 characters")


class LanguageTabsTests(_EventFormPages):
    def test_the_kazakh_tab_is_named_for_the_language_as_everywhere_else(self):
        """KK, the language, as the buttons in the header say it -- not KZ, the country."""
        User.objects.filter(pk=self.organizer.pk).update(role=User.Role.ADMIN)
        pages = {**dict(self._pages()), "news": self.client.get(reverse("news_article_create")).content.decode()}
        for name, html in pages.items():
            with self.subTest(page=name):
                self.assertRegex(html, r'data-bs-target="#(tab|pane)-kk"[^>]*>\s*KK\s*</button>')
                self.assertNotRegex(html, r">\s*KZ\s*<")


class RegistrationModeTests(_EventFormPages):
    """What a mode means is said while it can still be chosen: the first save locks it (FR-REG-001)."""

    def test_both_modes_are_explained_before_the_choice(self):
        self.client.force_login(self.organizer)
        with translation.override("en"):
            page = self.client.get(reverse("calendar_submit") + "?new=1")
        self.assertContains(page, "Self only (linked to user account)</label>")
        self.assertContains(page, "Free (can register any person)</label>")
        self.assertContains(page, "It cannot be changed after saving.")  # nor was that said (2026-12-24)


class RouteHintTests(_EventFormPages):
    """Under the route's link the form asks for its file as well, not instead (maintainer, 2026-11-01)."""

    def test_the_route_asks_for_its_file_too_and_the_other_documents_for_one_or_the_other(self):
        for name, html in self._pages():
            with self.subTest(page=name):
                self.assertIn('id="route-file-hint"', html)
                self.assertEqual(html.count("and the track file, from which the map draws the track"), 0)
                with translation.override("ru"):
                    self.assertEqual(html.count(gettext("and the track file, from which the map draws the track")), 1)
                    self.assertEqual(html.count(gettext("or upload file")), 3)


class OrganizerOfferTests(_EventFormPages):
    """What the form keeps for an organizer is told to the one who is none, with the way to the role (the maintainer,
    2026-12-26)."""

    def test_a_participant_is_told_what_an_organizer_may_and_where_to_ask(self):
        for role, told in ((User.Role.PARTICIPANT, 1), (User.Role.ORGANIZER, 0)):
            User.objects.filter(pk=self.organizer.pk).update(role=role)
            for name, html in self._pages():
                with self.subTest(role=role, page=name):
                    self.assertEqual(html.count('id="organizer-offer"'), told)
                    self.assertEqual(html.count(reverse("account_request_role")), told)


class SubmitButtonTests(TestCase):
    """The submit page's button says what happens to the event: a participant's waits for a moderator, an
    organizer's is published as it is saved."""

    def test_the_button_says_whether_the_event_waits_for_review(self):
        for role, says, not_says in (
            (User.Role.PARTICIPANT, "Submit for review", "Save"),
            (User.Role.ORGANIZER, "Save", "Submit for review"),
        ):
            with self.subTest(role):
                member = User.objects.create_user(username=role, email=f"{role}@example.com", password="pw", role=role)
                self.client.force_login(member)
                with translation.override("ru"):
                    page = self.client.get(reverse("calendar_submit")).content.decode()
                    button = '<button type="submit" class="btn btn-primary">{}</button>'
                    self.assertIn(button.format(gettext(says)), page)
                    self.assertNotIn(button.format(gettext(not_says)), page)
