"""Edit and Cancel on the profile's own registrations.

The profile listed the reader's entries with no way to act on them: to change a name or cancel a
place they had to open the event, then the participant list, then find their own row. The two
buttons live in the cards above the table, and they appear on the rule the edit and delete views
themselves apply, so the profile never offers a button the server refuses. The table below them is
the archive -- every entry the reader ever made, read rather than edited.
"""

import datetime

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone, translation

from accounts.models import User
from calendar_app.models import Competition
from calendar_app.views import date_range_words
from locations.models import Location
from registrations.models import CompetitionRegistration


def _event_today():
    """Today where an event without a place is: UTC (issue #344). The machine's own date is not it --
    between midnight and five in Almaty the two are different days, and a test asking about
    "yesterday's race" would ask about the wrong one."""
    return timezone.localdate(timezone=datetime.UTC)


def _make_user(username, role=User.Role.PARTICIPANT):
    return User.objects.create_user(username=username, email=f"{username}@example.com", password="Pass1234!", role=role)


class ProfileRegistrationActionsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rider = _make_user("rider")
        cls.url = reverse("account_profile")

    def _competition(self, **kwargs):
        defaults = {
            "title_ru": "Race",
            "date_start": _event_today() + datetime.timedelta(days=30),
            "status": Competition.Status.APPROVED,
            "registration_enabled": True,
            "registration_mode": Competition.RegistrationMode.FREE,
            "birth_date_mode": "year",
        }
        defaults.update(kwargs)
        return Competition.objects.create(**defaults)

    def _registration(self, competition, user=None, **kwargs):
        defaults = {
            "competition": competition,
            "user": self.rider if user is None else user,
            "first_name": "Denis",
            "last_name": "Test",
            "birth_date": datetime.date(1990, 1, 1),
            "gender": "M",
        }
        defaults.update(kwargs)
        return CompetitionRegistration.objects.create(**defaults)

    def _profile(self, user=None):
        self.client.force_login(user or self.rider)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        return response

    def _row(self, response, reg):
        return next(r for r in response.context["registrations"] if r.pk == reg.pk)

    def test_an_open_registration_offers_edit_and_cancel(self):
        comp = self._competition()
        reg = self._registration(comp)
        response = self._profile()
        self.assertTrue(self._row(response, reg).can_edit)
        self.assertContains(response, reverse("registrations:edit_registration", args=[comp.pk, reg.pk]))
        self.assertContains(response, reverse("registrations:delete_registration", args=[comp.pk, reg.pk]))

    def test_edit_leads_to_the_same_page_the_participant_list_leads_to(self):
        comp = self._competition()
        reg = self._registration(comp)
        self._profile()
        target = reverse("registrations:edit_registration", args=[comp.pk, reg.pk])
        self.assertEqual(self.client.get(target).status_code, 200)

    def test_a_closed_registration_offers_nothing(self):
        """Past the deadline the edit view refuses, so the profile must not show the button."""
        comp = self._competition(registration_deadline=timezone.now() - datetime.timedelta(days=1))
        reg = self._registration(comp)
        response = self._profile()
        self.assertFalse(self._row(response, reg).can_edit)
        self.assertNotContains(response, reverse("registrations:edit_registration", args=[comp.pk, reg.pk]))

    def test_registration_switched_off_offers_nothing(self):
        comp = self._competition(registration_enabled=False)
        reg = self._registration(comp)
        self.assertFalse(self._row(self._profile(), reg).can_edit)

    def test_a_rejected_entry_offers_nothing(self):
        comp = self._competition()
        reg = self._registration(comp, is_rejected=True)
        self.assertFalse(self._row(self._profile(), reg).can_edit)

    def test_a_full_field_still_lets_its_riders_edit(self):
        """The rider already holds a place, so the limit must not lock them out (ignore_limit)."""
        comp = self._competition(max_participants=1)
        reg = self._registration(comp)
        self.assertTrue(comp.is_limit_reached())
        self.assertTrue(self._row(self._profile(), reg).can_edit)

    def test_a_manager_keeps_the_buttons_after_the_deadline(self):
        """Manager rights take precedence in the edit view; the profile follows the same order."""
        organizer = _make_user("organizer", role=User.Role.ORGANIZER)
        comp = self._competition(
            submitted_by=organizer,
            registration_deadline=timezone.now() - datetime.timedelta(days=1),
        )
        reg = self._registration(comp, user=organizer)
        self.assertTrue(self._row(self._profile(organizer), reg).can_edit)

    def test_the_archive_table_carries_no_buttons_at_all(self):
        """Everything actionable is in the cards; the table is for reading, and stays narrow."""
        import re

        comp = self._competition()
        reg = self._registration(comp)
        response = self._profile()
        html = response.content.decode()
        table = re.search(r"<table[^>]*>.*?</table>", html, flags=re.S).group(0)
        with translation.override("ru"):
            self.assertNotIn(translation.gettext("Actions"), table)
        self.assertNotIn("btn", table)
        # The entry is editable -- so its buttons must be somewhere, just not in the table.
        self.assertTrue(self._row(response, reg).can_edit)
        self.assertContains(response, reverse("registrations:edit_registration", args=[comp.pk, reg.pk]))


class ActiveRegistrationsSectionTests(TestCase):
    """The cards above the table: the entries a rider can still act on, nearest race first."""

    @classmethod
    def setUpTestData(cls):
        cls.rider = _make_user("card_rider")
        cls.url = reverse("account_profile")

    def _race(self, days_ahead, **kwargs):
        return Competition.objects.create(
            title_ru=f"Race in {days_ahead}",
            date_start=_event_today() + datetime.timedelta(days=days_ahead),
            status=Competition.Status.APPROVED,
            registration_enabled=True,
            registration_mode=Competition.RegistrationMode.FREE,
            birth_date_mode="year",
            **kwargs,
        )

    def _entry(self, competition, user=None, first_name="Denis", last_name="Test"):
        return CompetitionRegistration.objects.create(
            competition=competition,
            user=user or self.rider,
            first_name=first_name,
            last_name=last_name,
            birth_date=datetime.date(1990, 1, 1),
            gender="M",
        )

    def _profile(self, user=None):
        self.client.force_login(user or self.rider)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        return response

    def test_an_open_entry_gets_a_card_with_both_buttons(self):
        comp = self._race(20)
        reg = self._entry(comp)
        response = self._profile()
        self.assertEqual([r.pk for r in response.context["active_registrations"]], [reg.pk])
        self.assertContains(response, reverse("registrations:edit_registration", args=[comp.pk, reg.pk]))
        self.assertContains(response, reverse("registrations:delete_registration", args=[comp.pk, reg.pk]))

    def test_the_card_carries_the_date_of_the_race(self):
        comp = self._race(20)
        self._entry(comp)
        self.assertContains(self._profile(), date_range_words(comp.date_start))

    def test_each_card_names_whose_entry_it_is(self):
        """Two children entered by one parent were two equal cards, each asking to cancel "your" registration
        (audit, 2026-12-24)."""
        comp = self._race(20)
        rider = self.rider
        self._entry(comp, first_name=rider.first_name, last_name=rider.last_name)
        self._entry(comp, first_name="Dana", last_name="Sokolova")
        with translation.override("ru"):
            page = self._profile()
            self.assertContains(page, '<div class="small">Sokolova Dana</div>', html=True)
            self.assertContains(page, f'<div class="small">{rider.last_name} {rider.first_name}</div>', html=True)
            for words in ("Cancel your registration?", "Cancel this registration?"):
                self.assertContains(page, f"confirm('{translation.gettext(words)}')", count=1)

    def test_the_nearest_race_comes_first(self):
        far = self._entry(self._race(60))
        near = self._entry(self._race(3))
        response = self._profile()
        self.assertEqual([r.pk for r in response.context["active_registrations"]], [near.pk, far.pk])

    def test_a_ridden_race_leaves_the_section(self):
        """Registration closes the day after the race, so its entry is history, not a card."""
        comp = self._race(-1)
        self._entry(comp)
        self.assertEqual(list(self._profile().context["active_registrations"]), [])

    def test_a_closed_deadline_leaves_the_section(self):
        comp = self._race(20, registration_deadline=timezone.now() - datetime.timedelta(hours=1))
        self._entry(comp)
        self.assertEqual(list(self._profile().context["active_registrations"]), [])

    def test_a_manager_does_not_collect_cards_for_races_already_ridden(self):
        """Manager rights outlive the window; the section is about what is still ahead."""
        organizer = _make_user("card_organizer", role=User.Role.ORGANIZER)
        old = self._race(-30, submitted_by=organizer)
        self._entry(old, user=organizer)
        soon = self._race(10, submitted_by=organizer)
        current = self._entry(soon, user=organizer)
        response = self._profile(organizer)
        self.assertEqual([r.pk for r in response.context["active_registrations"]], [current.pk])

    def test_no_section_when_nothing_is_open(self):
        with translation.override("ru"):
            heading = translation.gettext("Active registrations")
        self._entry(self._race(-5))
        self.assertNotContains(self._profile(), heading)

    def test_the_entry_still_shows_in_the_table_below(self):
        comp = self._race(-5)
        reg = self._entry(comp)
        response = self._profile()
        self.assertIn(reg.pk, [r.pk for r in response.context["registrations"]])


class ProfileRegistrationTableTests(TestCase):
    """The archive below the cards: what happened, when the race was, and nothing that scrolls."""

    @classmethod
    def setUpTestData(cls):
        cls.rider = _make_user("table_rider")
        cls.url = reverse("account_profile")

    def _race(self, day, **kwargs):
        return Competition.objects.create(
            title_ru="Race",
            date_start=day,
            status=Competition.Status.APPROVED,
            registration_enabled=True,
            registration_mode=Competition.RegistrationMode.FREE,
            birth_date_mode="year",
            **kwargs,
        )

    def _entry(self, competition, **kwargs):
        defaults = {
            "competition": competition,
            "user": self.rider,
            "first_name": "Denis",
            "last_name": "Test",
            "birth_date": datetime.date(1990, 1, 1),
            "gender": "M",
        }
        defaults.update(kwargs)
        return CompetitionRegistration.objects.create(**defaults)

    def _table(self):
        import re

        self.client.force_login(self.rider)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        return response, re.search(r"<table[^>]*>.*?</table>", response.content.decode(), flags=re.S).group(0)

    def test_the_date_shown_is_the_race_not_the_day_the_form_was_filled_in(self):
        comp = self._race(_event_today() - datetime.timedelta(days=400))
        reg = self._entry(comp)
        _response, table = self._table()
        self.assertIn(date_range_words(comp.date_start), table)
        self.assertNotIn(date_range_words(reg.registered_at), table)

    def test_the_most_recent_race_comes_first(self):
        old = self._entry(self._race(_event_today() - datetime.timedelta(days=800)))
        recent = self._entry(self._race(_event_today() - datetime.timedelta(days=10)))
        response, _table = self._table()
        self.assertEqual([r.pk for r in response.context["registrations"]][:2], [recent.pk, old.pk])

    def test_the_category_column_is_gone(self):
        from registrations.models import RegistrationCategory

        comp = self._race(_event_today() - datetime.timedelta(days=10))
        category = RegistrationCategory.objects.create(competition=comp, name="Masters 40+")
        self._entry(comp, category=category)
        _response, table = self._table()
        self.assertNotIn("Masters 40+", table)
        with translation.override("ru"):
            self.assertNotIn(translation.gettext("Category"), table)

    def test_a_confirmed_entry_shows_no_badge(self):
        self._entry(self._race(_event_today() - datetime.timedelta(days=10)), is_approved=True)
        _response, table = self._table()
        self.assertNotIn("badge", table)

    def test_a_rejected_entry_still_says_so(self):
        comp = self._race(_event_today() - datetime.timedelta(days=10))
        self._entry(comp, is_rejected=True, rejection_note="No slot")
        _response, table = self._table()
        with translation.override("ru"):
            self.assertIn(translation.gettext("Rejected"), table)
        self.assertIn("No slot", table)

    def test_an_entry_still_waiting_says_so(self):
        comp = self._race(_event_today() + datetime.timedelta(days=10), require_approval=True)
        self._entry(comp, is_approved=False)
        _response, table = self._table()
        with translation.override("ru"):
            self.assertIn(translation.gettext("Pending"), table)

    def test_an_unpaid_entry_says_so(self):
        comp = self._race(_event_today() + datetime.timedelta(days=10), require_payment=True)
        self._entry(comp, is_paid=False)
        _response, table = self._table()
        with translation.override("ru"):
            self.assertIn(translation.gettext("Not paid"), table)

    def test_the_participant_list_still_dates_a_row_by_its_registration(self):
        """Only the profile changed: on the event's own list the sign-up date is the useful one.

        That column belongs to whoever runs the event, so the check reads it as the organizer.
        """
        organizer = _make_user("list_organizer", role=User.Role.ORGANIZER)
        comp = self._race(_event_today() + datetime.timedelta(days=10), submitted_by=organizer)
        reg = self._entry(comp)
        self.client.force_login(organizer)
        response = self.client.get(reverse("registrations:participant_list", args=[comp.pk]))
        self.assertContains(response, timezone.localtime(reg.registered_at).strftime("%d.%m.%Y"))


class ProfileRegistrationQueryCountTests(TestCase):
    """Deciding who may edit must not cost a query per row.

    An organizer's rights depend on who submitted the event, so the check touches
    ``competition.submitted_by``; without that row travelling with the registrations query the
    profile fetched it once per registration.
    """

    def _organizer_with(self, count, username):
        organizer = _make_user(username, role=User.Role.ORGANIZER)
        for n in range(count):
            comp = Competition.objects.create(
                title_ru=f"Race {n}",
                date_start=_event_today() + datetime.timedelta(days=30 + n),
                status=Competition.Status.APPROVED,
                registration_enabled=True,
                registration_mode=Competition.RegistrationMode.FREE,
                birth_date_mode="year",
                submitted_by=organizer,
                # A place, so that the registration window -- reckoned in the zone there -- reads it.
                location=Location.add_root(name_ru=f"{username} {n}", lat="35.689500", lng="139.691700"),
            )
            CompetitionRegistration.objects.create(
                competition=comp,
                user=organizer,
                first_name="Denis",
                last_name="Test",
                birth_date=datetime.date(1990, 1, 1),
                gender="M",
            )
        return organizer

    def _queries_for(self, user):
        self.client.force_login(user)
        self.client.get(reverse("account_profile"))  # warm any per-session queries
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get(reverse("account_profile"))
        self.assertEqual(response.status_code, 200)
        return len(captured.captured_queries), list(response.context["registrations"])

    def test_the_query_count_does_not_grow_with_the_number_of_registrations(self):
        few, rows_few = self._queries_for(self._organizer_with(1, "organizer_one"))
        many, rows_many = self._queries_for(self._organizer_with(6, "organizer_six"))
        self.assertEqual(len(rows_few), 1)
        self.assertEqual(len(rows_many), 6)
        self.assertTrue(all(row.can_edit for row in rows_many))
        self.assertEqual(few, many, "the profile queries once per registration")
