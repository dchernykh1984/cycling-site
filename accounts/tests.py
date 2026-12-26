import datetime
import html
import os
import re
import uuid
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

from allauth.account.models import EmailAddress
from allauth.account.signals import email_confirmed
from django.conf import settings
from django.contrib.auth.models import Group
from django.core import mail
from django.core.exceptions import ValidationError
from django.db import connection
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext

from accounts import roles
from accounts.access import EMAIL_CONFIRMATION_REQUIRED_MESSAGE
from accounts.adapters import AccountAdapter, SocialAccountAdapter
from accounts.models import User
from accounts.signals import ROLE_GROUP_MAP, _sync_user_group
from accounts.views import connected_services, signin_providers
from accounts.wagtail_hooks import _RoleEnforcedMixin
from tests.language_urls import in_language


def make_user(username="alice", role=User.Role.GUEST, **kwargs):
    user = User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="Pass1234!",
        role=role,
        **kwargs,
    )
    return user


class UserModelTests(TestCase):
    def test_default_role_is_guest(self):
        user = make_user()
        self.assertEqual(user.role, User.Role.GUEST)

    def test_get_role_rank_all_roles(self):
        expected = {
            User.Role.GUEST: 0,
            User.Role.PARTICIPANT: 1,
            User.Role.ORGANIZER: 2,
            User.Role.ADMIN: 3,
            User.Role.OWNER: 4,
        }
        for role, rank in expected.items():
            user = User(role=role)
            self.assertEqual(user.get_role_rank(), rank, f"rank for {role}")

    def test_get_role_rank_unknown_role(self):
        user = User(role="nonexistent")
        self.assertEqual(user.get_role_rank(), 0)

    def test_public_display_name_uses_full_name(self):
        user = User(first_name="Anna", last_name="Smith", email="anna@example.com")
        self.assertEqual(user.public_display_name, "Anna Smith")

    def test_public_display_name_falls_back_without_exposing_email(self):
        user = User(email="secret@example.com")
        name = user.public_display_name
        self.assertNotIn("secret@example.com", name)
        self.assertTrue(name)  # a non-empty neutral label

    def test_can_assign_role_guest_cannot_assign(self):
        guest = User(role=User.Role.GUEST)
        self.assertFalse(roles.can_assign_role(guest, User.Role.PARTICIPANT))

    def test_can_assign_role_participant_cannot_assign(self):
        participant = User(role=User.Role.PARTICIPANT)
        self.assertFalse(roles.can_assign_role(participant, User.Role.PARTICIPANT))

    def test_can_assign_role_organizer_can_assign_organizer(self):
        organizer = User(role=User.Role.ORGANIZER)
        self.assertTrue(roles.can_assign_role(organizer, User.Role.ORGANIZER))

    def test_can_assign_role_organizer_cannot_assign_admin(self):
        organizer = User(role=User.Role.ORGANIZER)
        self.assertFalse(roles.can_assign_role(organizer, User.Role.ADMIN))

    def test_can_assign_role_admin_can_assign_organizer_and_admin(self):
        admin = User(role=User.Role.ADMIN)
        self.assertTrue(roles.can_assign_role(admin, User.Role.ORGANIZER))
        self.assertTrue(roles.can_assign_role(admin, User.Role.ADMIN))

    def test_can_assign_role_organizer_cannot_assign_participant(self):
        organizer = User(role=User.Role.ORGANIZER)
        self.assertFalse(roles.can_assign_role(organizer, User.Role.PARTICIPANT))

    def test_can_assign_role_admin_can_assign_participant_edge_case(self):
        admin = User(role=User.Role.ADMIN)
        self.assertTrue(roles.can_assign_role(admin, User.Role.PARTICIPANT))

    def test_can_assign_role_superuser_bypasses_role_check(self):
        superuser = User(role=User.Role.GUEST, is_superuser=True)
        for role in User.Role.values:
            self.assertTrue(roles.can_assign_role(superuser, role), f"superuser should be able to assign {role}")

    def test_can_assign_role_unknown_target_returns_false(self):
        owner = User(role=User.Role.OWNER)
        self.assertFalse(roles.can_assign_role(owner, "nonexistent"))
        superuser = User(role=User.Role.GUEST, is_superuser=True)
        self.assertFalse(roles.can_assign_role(superuser, "nonexistent"))

    def test_can_manage_user_admin_cannot_manage_owner(self):
        admin = User(role=User.Role.ADMIN)
        owner = User(role=User.Role.OWNER)
        self.assertFalse(roles.can_manage_user(admin, owner))

    def test_can_manage_user_admin_can_manage_organizer(self):
        admin = User(role=User.Role.ADMIN)
        organizer = User(role=User.Role.ORGANIZER)
        self.assertTrue(roles.can_manage_user(admin, organizer))

    def test_can_manage_user_superuser_can_manage_owner(self):
        superuser = User(role=User.Role.GUEST, is_superuser=True)
        owner = User(role=User.Role.OWNER)
        self.assertTrue(roles.can_manage_user(superuser, owner))

    def test_role_choices_contains_all_five(self):
        values = [v for v, _ in User.Role.choices]
        self.assertIn("guest", values)
        self.assertIn("participant", values)
        self.assertIn("organizer", values)
        self.assertIn("admin", values)
        self.assertIn("owner", values)


class GroupSyncTests(TestCase):
    def test_participant_role_creates_and_assigns_group(self):
        user = make_user(role=User.Role.PARTICIPANT)
        self.assertTrue(user.groups.filter(name="Participants").exists())

    def test_organizer_role_creates_and_assigns_group(self):
        user = make_user(role=User.Role.ORGANIZER)
        self.assertTrue(user.groups.filter(name="Organizers").exists())

    def test_guest_role_has_no_managed_group(self):
        user = make_user(role=User.Role.GUEST)
        managed = set(ROLE_GROUP_MAP.values())
        self.assertFalse(user.groups.filter(name__in=managed).exists())

    def test_role_change_swaps_group(self):
        user = make_user(role=User.Role.PARTICIPANT)
        self.assertTrue(user.groups.filter(name="Participants").exists())

        user.role = User.Role.ORGANIZER
        user.save()

        self.assertFalse(user.groups.filter(name="Participants").exists())
        self.assertTrue(user.groups.filter(name="Organizers").exists())

    def test_role_change_to_guest_removes_group(self):
        user = make_user(role=User.Role.PARTICIPANT)
        user.role = User.Role.GUEST
        user.save()
        managed = set(ROLE_GROUP_MAP.values())
        self.assertFalse(user.groups.filter(name__in=managed).exists())

    def test_sync_is_idempotent(self):
        user = make_user(role=User.Role.PARTICIPANT)
        _sync_user_group(user)
        _sync_user_group(user)
        self.assertEqual(user.groups.filter(name="Participants").count(), 1)

    def test_sync_removes_stale_group_when_group_deleted(self):
        user = make_user(role=User.Role.PARTICIPANT)
        Group.objects.filter(name="Participants").delete()
        user.role = User.Role.GUEST
        user.save()
        managed = set(ROLE_GROUP_MAP.values())
        self.assertFalse(user.groups.filter(name__in=managed).exists())

    def test_sync_cleans_stale_groups_when_target_already_present(self):
        user = make_user(role=User.Role.PARTICIPANT)
        admins_group, _ = Group.objects.get_or_create(name="Admins")
        user.groups.add(admins_group)
        _sync_user_group(user)
        self.assertTrue(user.groups.filter(name="Participants").exists())
        self.assertFalse(user.groups.filter(name="Admins").exists())


class EmailConfirmedSignalTests(TestCase):
    def test_email_confirmed_upgrades_guest_to_participant(self):
        user = make_user(role=User.Role.GUEST)
        ea = EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)

        request = RequestFactory().get("/")
        email_confirmed.send(sender=EmailAddress, request=request, email_address=ea)

        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.PARTICIPANT)

    def test_email_confirmed_does_not_downgrade_existing_role(self):
        user = make_user(role=User.Role.ORGANIZER)
        ea = EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)

        request = RequestFactory().get("/")
        email_confirmed.send(sender=EmailAddress, request=request, email_address=ea)

        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.ORGANIZER)


class ConfirmationLinkTests(TestCase):
    def test_confirming_someone_elses_address_signs_the_other_account_out(self):
        from allauth.account.models import EmailConfirmationHMAC

        newcomer = make_user("newcomer", role=User.Role.GUEST)
        address = EmailAddress.objects.create(user=newcomer, email=newcomer.email, verified=False, primary=True)
        self.client.force_login(make_user("other", role=User.Role.PARTICIPANT))
        self.client.post(reverse("account_confirm_email", args=[EmailConfirmationHMAC(address).key]))
        self.assertNotIn("_auth_user_id", self.client.session)
        address.refresh_from_db()
        newcomer.refresh_from_db()
        self.assertTrue(address.verified)
        self.assertEqual(newcomer.role, User.Role.PARTICIPANT)


class AccountAdapterTests(TestCase):
    def test_save_user_sets_guest_role(self):
        adapter = AccountAdapter()
        request = RequestFactory().get("/")

        user = User()
        form = MagicMock()

        with patch("allauth.account.adapter.DefaultAccountAdapter.save_user", return_value=user):
            result = adapter.save_user(request, user, form, commit=False)

        self.assertEqual(result.role, User.Role.GUEST)

    def test_save_user_with_commit_saves_to_db(self):
        adapter = AccountAdapter()
        request = RequestFactory().get("/")
        form = MagicMock()

        user = User(username="adaptertest", email="adaptertest@example.com")
        user.set_password("Pass1234!")

        with patch("allauth.account.adapter.DefaultAccountAdapter.save_user", return_value=user):
            result = adapter.save_user(request, user, form, commit=True)

        self.assertEqual(result.role, User.Role.GUEST)
        self.assertTrue(User.objects.filter(username="adaptertest").exists())


class ProfilePreferenceTests(TestCase):
    """Saved calendar-filter preferences on the profile (issue #229)."""

    def setUp(self):
        from calendar_app.models import Discipline, DisciplineCategory
        from locations.models import Location

        self.user = make_user(username="prefs", role=User.Role.PARTICIPANT)
        self.cat = DisciplineCategory.objects.create(name="RoadCat", name_ru="RoadCat", name_en="RoadCat")
        self.disc = Discipline.objects.create(name="IttDisc", name_ru="IttDisc", name_en="IttDisc", category=self.cat)
        self.country = Location.add_root(name="KzCountry", name_ru="KzCountry", name_en="KzCountry")
        self.city = self.country.add_child(name="AlmatyCity", name_ru="AlmatyCity", name_en="AlmatyCity")

    def _base_post(self, **extra):
        data = {
            "first_name": "",
            "last_name": "",
            "gender": "",
            "birth_date": "",
            "team": "",
            "city": "",
            "strava_link": "",
        }
        data.update(extra)
        return data

    def test_edit_page_renders_the_pickers(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("account_profile_edit"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "pref-categories-data")
        self.assertContains(response, reverse("calendar_places_script"))

    def test_post_saves_all_three_preference_sets(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("account_profile_edit"),
            self._base_post(
                preferred_directions=[self.cat.pk],
                preferred_disciplines=[self.disc.pk],
                preferred_locations=[self.city.pk],
            ),
        )
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertEqual(list(self.user.preferred_directions.values_list("pk", flat=True)), [self.cat.pk])
        self.assertEqual(list(self.user.preferred_disciplines.values_list("pk", flat=True)), [self.disc.pk])
        self.assertEqual(list(self.user.preferred_locations.values_list("pk", flat=True)), [self.city.pk])
        # The free-text city is unrelated and must stay untouched by the new fields.
        self.assertEqual(self.user.city, "")

    def test_post_without_the_fields_clears_them(self):
        self.user.preferred_directions.add(self.cat)
        self.user.preferred_locations.add(self.city)
        self.client.force_login(self.user)
        response = self.client.post(reverse("account_profile_edit"), self._base_post())
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertEqual(self.user.preferred_directions.count(), 0)
        self.assertEqual(self.user.preferred_locations.count(), 0)

    def test_invalid_post_keeps_the_in_progress_picker_selection(self):
        # A bad value in an unrelated field must not throw away the preferences the user just picked.
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("account_profile_edit"),
            self._base_post(
                strava_link="https://strava.example/" + "a" * 120,  # exceeds max_length -> form invalid
                preferred_directions=[self.cat.pk],
                preferred_locations=[self.city.pk],
            ),
        )
        self.assertEqual(response.status_code, 200)  # re-rendered, not redirected/saved
        self.assertContains(response, f'name="preferred_directions" value="{self.cat.pk}"')
        self.assertContains(response, f'name="preferred_locations" value="{self.city.pk}"')
        self.user.refresh_from_db()
        self.assertEqual(self.user.preferred_directions.count(), 0)

    def test_profile_page_shows_saved_preferences(self):
        self.user.preferred_directions.add(self.cat)
        self.user.preferred_disciplines.add(self.disc)
        self.user.preferred_locations.add(self.city)
        self.client.force_login(self.user)
        response = self.client.get(reverse("account_profile"))
        self.assertContains(response, "RoadCat")
        self.assertContains(response, "IttDisc")
        self.assertContains(response, "AlmatyCity")


class ProfileViewTests(TestCase):
    def setUp(self):
        self.user = make_user(username="viewer", role=User.Role.PARTICIPANT)

    def test_profile_redirects_anonymous(self):
        response = self.client.get(reverse("account_profile"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/ru/accounts/login/", response["Location"])

    def test_profile_accessible_when_logged_in(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("account_profile"))
        self.assertEqual(response.status_code, 200)

    def test_profile_contains_user_email(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("account_profile"))
        self.assertContains(response, self.user.email)

    def test_profile_lists_own_submitted_events_needs_attention_first(self):
        from calendar_app.models import Competition

        approved = Competition.objects.create(
            title_ru="Approved Ev",
            submitted_by=self.user,
            date_start=datetime.date(2026, 7, 1),
            status=Competition.Status.APPROVED,
        )
        pending = Competition.objects.create(
            title_ru="Pending Ev",
            submitted_by=self.user,
            date_start=datetime.date(2026, 7, 2),
            status=Competition.Status.PENDING_APPROVAL,
        )
        other = make_user(username="other_submitter", role=User.Role.PARTICIPANT)
        Competition.objects.create(
            title_ru="Other Ev",
            submitted_by=other,
            date_start=datetime.date(2026, 7, 3),
            status=Competition.Status.PENDING_APPROVAL,
        )
        self.client.force_login(self.user)
        response = self.client.get(reverse("account_profile"))
        ids = [row.event.pk for row in response.context["my_submissions"]]
        self.assertEqual(ids, [pending.pk, approved.pk])  # non-approved first, approved last
        self.assertContains(response, reverse("competition_detail", args=[pending.pk]))

    def test_events_articles_and_news_sent_are_one_table_those_to_be_seen_to_first(self):
        """The maintainer, 2026-12-06: one table of what the member sent, with its type; an event's date is the day
        it takes place, an article's or a news item's the day it was sent, as each list had it."""
        from calendar_app.models import Competition
        from calendar_app.views import date_range_words
        from knowledge.models import DraftSubmission

        event = Competition.objects.create(
            title_ru="Sent race",
            submitted_by=self.user,
            date_start=datetime.date(2026, 7, 2),
            status=Competition.Status.APPROVED,
        )
        article = DraftSubmission.objects.create(
            author=self.user,
            submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE,
            locale="kk",
            title="Sent article",
            body="Text",
        )
        news = DraftSubmission.objects.create(
            author=self.user,
            submission_type=DraftSubmission.SubmissionType.NEWS,
            locale="ru",
            title="Sent news",
            body="Text",
            status=DraftSubmission.Status.APPROVED,
            submitted_at=datetime.datetime(2026, 5, 1, 12, tzinfo=datetime.UTC),
        )
        self.client.force_login(self.user)
        response = self.client.get(reverse("account_profile"))
        # the article waits: first; then the settled ones by their dates, 2 July before 1 May
        self.assertEqual([row.event or row.draft for row in response.context["my_submissions"]], [article, event, news])
        page = response.content.decode()
        self.assertEqual(page.count("my-submissions"), 1)
        self.assertIn(date_range_words(event.date_start, None), page)  # the event's own day
        self.assertIn("01.05.2026", page)  # the day the news item was sent
        self.assertIn("Sent article", page)

    def test_an_article_turned_down_goes_by_its_date_not_above_every_event(self):
        """Nothing is left to do with an article or a news item turned down -- no button resends or deletes it --: it
        stayed above every approved event for good as one to be seen to (review, 2026-12-06)."""
        from calendar_app.models import Competition
        from knowledge.models import DraftSubmission

        refused = DraftSubmission.objects.create(
            author=self.user,
            submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE,
            locale="ru",
            title="Refused article",
            body="Text",
            status=DraftSubmission.Status.REJECTED,
            submitted_at=datetime.datetime(2026, 1, 5, 12, tzinfo=datetime.UTC),
        )
        event = Competition.objects.create(
            title_ru="Approved race",
            submitted_by=self.user,
            date_start=datetime.date(2026, 7, 2),
            status=Competition.Status.APPROVED,
        )
        turned_down = Competition.objects.create(
            title_ru="Refused race",
            submitted_by=self.user,
            date_start=datetime.date(2026, 3, 1),
            status=Competition.Status.REJECTED,
        )
        self.client.force_login(self.user)
        rows = self.client.get(reverse("account_profile")).context["my_submissions"]
        # the event turned down may be resent or deleted: first; then by date, the article's January last
        self.assertEqual([row.event or row.draft for row in rows], [turned_down, event, refused])

    def test_the_type_of_what_was_sent_is_in_the_page_s_language(self):
        """The model's own names of an article and a news item are English words: the table showed them so on a
        Russian or Kazakh page, beside the translated event's (review, 2026-12-06)."""
        from knowledge.models import DraftSubmission

        for kind in DraftSubmission.SubmissionType:
            DraftSubmission.objects.create(author=self.user, submission_type=kind, locale="ru", title=kind, body="Text")
        self.client.force_login(self.user)
        for lang in ("ru", "kk"):
            with self.subTest(lang), translation.override(lang):
                page = self.client.get(reverse("account_profile")).content.decode()
                for english in ("Knowledge article", "News item"):
                    said = translation.pgettext("a submission's type", english)
                    self.assertNotEqual(said, english)
                    self.assertIn(f"{said} &middot; RU", page)

    def test_the_status_of_an_article_or_a_news_item_sent_is_in_the_page_s_language(self):
        """Their statuses came as the model's English words, beside an event's translated ones (review, 2026-12-06)."""
        from knowledge.models import DraftSubmission

        for status in DraftSubmission.Status:
            DraftSubmission.objects.create(
                author=self.user,
                submission_type=DraftSubmission.SubmissionType.NEWS,
                locale="ru",
                title=status,
                body="Text",
                status=status,
            )
        self.client.force_login(self.user)
        for lang in ("ru", "kk"):
            with self.subTest(lang), translation.override(lang):
                page = self.client.get(reverse("account_profile")).content.decode()
                for english in ("Pending", "Approved", "Rejected"):
                    self.assertNotEqual(gettext(english), english)
                    self.assertIn(f">{gettext(english)}</span>", page)
                    self.assertNotIn(f">{english}</span>", page)

    def test_profile_shows_unverified_warning_without_confirmed_email(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("account_profile"))
        self.assertContains(response, "alert-danger")
        self.assertContains(response, EMAIL_CONFIRMATION_REQUIRED_MESSAGE)

    def test_profile_hides_unverified_warning_when_email_confirmed(self):
        from allauth.account.models import EmailAddress

        EmailAddress.objects.create(user=self.user, email=self.user.email, verified=True, primary=True)
        self.client.force_login(self.user)
        response = self.client.get(reverse("account_profile"))
        self.assertNotContains(response, "alert-danger")


class ProfileRegistrationListTests(TestCase):
    """Profile page 'My registrations' section shows only the logged-in user's registrations
    across all competition types and hides other users' registrations."""

    def setUp(self):
        import datetime

        from calendar_app.models import Competition
        from registrations.models import CompetitionRegistration

        self.Competition = Competition
        self.CompetitionRegistration = CompetitionRegistration

        self.user = make_user("reg_user", role=User.Role.PARTICIPANT, gender="M", birth_date=datetime.date(1990, 1, 1))
        self.other = make_user("other_user", role=User.Role.PARTICIPANT)
        self.url = reverse("account_profile")

    def _make_comp(self, **kwargs):
        import datetime

        defaults = {
            "title_ru": "Race",
            # Ahead of the suite's run day: the profile shows an entry's full state on its card,
            # and a card is only drawn while the race is still to come.
            "date_start": datetime.date.today() + datetime.timedelta(days=30),
            "status": self.Competition.Status.APPROVED,
            "registration_enabled": True,
            "registration_mode": self.Competition.RegistrationMode.FREE,
            "birth_date_mode": "year",
        }
        defaults.update(kwargs)
        return self.Competition.objects.create(**defaults)

    _UNSET = object()

    def _make_reg(self, competition, user=_UNSET, **kwargs):
        import datetime

        defaults = {
            "competition": competition,
            "user": self.user if user is self._UNSET else user,
            "first_name": "Denis",
            "last_name": "Test",
            "birth_date": datetime.date(1990, 1, 1),
            "gender": "M",
        }
        defaults.update(kwargs)
        return self.CompetitionRegistration.objects.create(**defaults)

    def _registrations_in_response(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        return list(response.context["registrations"])

    def test_self_only_registration_appears_in_profile(self):
        comp = self._make_comp(registration_mode=self.Competition.RegistrationMode.SELF_ONLY)
        reg = self._make_reg(comp)
        regs = self._registrations_in_response()
        self.assertIn(reg, regs)

    def test_free_mode_registration_appears_in_profile(self):
        comp = self._make_comp(registration_mode=self.Competition.RegistrationMode.FREE)
        reg = self._make_reg(comp)
        regs = self._registrations_in_response()
        self.assertIn(reg, regs)

    def test_relay_registration_appears_in_profile(self):
        comp = self._make_comp(
            registration_mode=self.Competition.RegistrationMode.FREE,
            relay_enabled=True,
            relay_max_members=4,
        )
        reg = self._make_reg(comp, first_name="", last_name="", participant_names="Ivan<BR>Vasya")
        regs = self._registrations_in_response()
        self.assertIn(reg, regs)

    def test_registration_with_approval_required_appears_in_profile(self):
        comp = self._make_comp(require_approval=True)
        reg = self._make_reg(comp, is_approved=False)
        regs = self._registrations_in_response()
        self.assertIn(reg, regs)

    def test_registration_with_payment_required_appears_in_profile(self):
        comp = self._make_comp(require_payment=True)
        reg = self._make_reg(comp, is_paid=False)
        regs = self._registrations_in_response()
        self.assertIn(reg, regs)

    def test_approved_registration_appears_in_profile(self):
        comp = self._make_comp(require_approval=True)
        reg = self._make_reg(comp, is_approved=True)
        regs = self._registrations_in_response()
        self.assertIn(reg, regs)

    def test_rejected_registration_appears_in_profile(self):
        comp = self._make_comp(require_approval=True)
        reg = self._make_reg(comp, is_rejected=True, rejection_note="Too slow")
        regs = self._registrations_in_response()
        self.assertIn(reg, regs)

    def test_other_users_registration_not_shown(self):
        comp = self._make_comp()
        own_reg = self._make_reg(comp, user=self.user)
        other_reg = self._make_reg(comp, user=self.other, first_name="Other")
        regs = self._registrations_in_response()
        self.assertIn(own_reg, regs)
        self.assertNotIn(other_reg, regs)

    def test_registration_with_user_none_not_shown(self):
        comp = self._make_comp()
        self._make_reg(comp, user=None)
        regs = self._registrations_in_response()
        self.assertEqual(len(regs), 0)

    def test_deleted_competition_registration_not_shown(self):
        # Registrations for soft-deleted competitions must not appear (issue #161).
        comp = self._make_comp()
        reg = self._make_reg(comp)
        comp.is_deleted = True
        comp.save(update_fields=["is_deleted"])
        regs = self._registrations_in_response()
        self.assertNotIn(reg, regs)

    def test_competition_title_links_to_detail_page(self):
        # The competition name in "my registrations" links to its calendar page (issue #161).
        comp = self._make_comp(title_ru="Linkable Race")
        self._make_reg(comp)
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        detail_url = reverse("competition_detail", args=[comp.pk])
        self.assertContains(response, f'href="{detail_url}"')

    def test_profile_shows_no_registrations_when_none(self):
        regs = self._registrations_in_response()
        self.assertEqual(len(regs), 0)

    def _response(self, language="ru"):
        self.client.force_login(self.user)
        return self.client.get(in_language(self.url, language))

    def test_an_event_that_asks_for_no_approval_shows_no_badge_of_one(self):
        comp = self._make_comp(require_approval=False)
        self._make_reg(comp, is_approved=True)
        self.assertNotContains(self._response(), "bg-success")
        self.assertNotContains(self._response(), "bg-warning")

    def test_approval_required_pending_shows_pending_badge(self):
        comp = self._make_comp(require_approval=True)
        self._make_reg(comp, is_approved=False)
        self.assertContains(self._response(), "bg-warning")

    def test_approval_required_approved_shows_success_badge(self):
        comp = self._make_comp(require_approval=True)
        self._make_reg(comp, is_approved=True)
        self.assertContains(self._response(), "bg-success")

    def test_payment_required_unpaid_shows_not_paid_badge(self):
        comp = self._make_comp(require_approval=False, require_payment=True)
        self._make_reg(comp, is_approved=True, is_paid=False)
        self.assertContains(self._response("en"), "Not paid")

    def test_payment_required_paid_shows_paid_badge(self):
        comp = self._make_comp(require_approval=False, require_payment=True)
        self._make_reg(comp, is_approved=True, is_paid=True)
        self.assertContains(self._response("en"), "Paid")

    def test_no_payment_required_no_payment_badge(self):
        comp = self._make_comp(require_payment=False)
        self._make_reg(comp, is_approved=True, is_paid=True)
        self.assertNotContains(self._response(), "Not paid")


class RegistrationFlowTests(TestCase):
    def test_signup_creates_guest_user(self):
        response = self.client.post(
            reverse("account_signup"),
            {
                "email": "newuser@example.com",
                "password1": "SuperPass123!",
                "password2": "SuperPass123!",
                "privacy": "on",
            },
        )
        self.assertIn(response.status_code, [200, 302])
        user = User.objects.get(email="newuser@example.com")
        self.assertEqual(user.role, User.Role.GUEST)

    def test_signup_with_a_taken_address_says_so_and_makes_no_second_account(self):
        # With optional confirmation a new address signs the visitor in at once and a taken one cannot,
        # so allauth cannot hide it; the maintainer kept it so on 2026-11-20 (hiding it would add a step
        # to every sign-up and still leave a check in two steps).
        User.objects.create_user(username="exists@example.com", email="exists@example.com", password="SuperPass123!")
        response = self.client.post(
            in_language(reverse("account_signup"), "en"),
            {
                "email": "exists@example.com",
                "password1": "SuperPass123!",
                "password2": "SuperPass123!",
                "privacy": "on",
            },
        )
        self.assertContains(response, "A user is already registered with this email address.")
        self.assertEqual(User.objects.filter(email="exists@example.com").count(), 1)

    def test_sign_in_and_a_reset_tell_a_taken_address_from_a_free_one_in_nothing(self):
        user = User.objects.create_user(
            username="exists@example.com", email="exists@example.com", password="SuperPass123!"
        )
        EmailAddress.objects.create(user=user, email="exists@example.com", verified=True, primary=True)
        login, reset = in_language(reverse("account_login"), "en"), in_language(reverse("account_reset_password"), "en")
        answers = []
        for address in ("exists@example.com", "free@example.com"):
            refused = self.client.post(login, {"login": address, "password": "Wrong-pass-2026"})
            asked = self.client.post(reset, {"email": address})
            answers.append(
                (refused.status_code, refused.context["form"].errors, asked.status_code, asked.get("Location"))
            )
        self.assertEqual(answers[0], answers[1])
        self.assertEqual(
            answers[0][1], {"__all__": ["The email address and/or password you specified are not correct."]}
        )

    def test_email_confirmation_flow(self):
        from django.core import mail

        self.client.post(
            reverse("account_signup"),
            {
                "email": "confirm@example.com",
                "password1": "SuperPass123!",
                "password2": "SuperPass123!",
                "privacy": "on",
            },
        )
        user = User.objects.get(email="confirm@example.com")
        self.assertEqual(user.role, User.Role.GUEST)

        self.assertGreater(len(mail.outbox), 0, "Confirmation email was not sent")
        email_body = mail.outbox[0].body
        match = re.search(r"http[s]?://\S+/accounts/confirm-email/\S+/", email_body)
        self.assertIsNotNone(match, "Confirmation URL not found in email body")
        confirm_url = match.group(0).replace("http://testserver", "")  # type: ignore[union-attr]
        # allauth 65.x HMAC flow: GET shows form, POST actually confirms
        self.client.post(confirm_url)
        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.PARTICIPANT)


class SocialLoginButtonTests(TestCase):
    """The social-login buttons must use each provider's official brand treatment.

    Strava's API brand guidelines require the "Connect with Strava" button (its fixed
    wording plus the Strava logo) for the OAuth entry point -- which is also what the
    Strava Developer Program review checks against the submitted screenshots. Google and
    GitHub carry their own marks.
    """

    def _pages(self):
        return [
            self.client.get(reverse("account_login")),
            self.client.get(reverse("account_signup")),
        ]

    def test_strava_uses_official_connect_button(self):
        for response in self._pages():
            self.assertContains(response, "social-btn--strava")
            self.assertContains(response, "Connect with Strava")

    def test_google_and_github_use_branded_buttons(self):
        for response in self._pages():
            self.assertContains(response, "social-btn--google")
            self.assertContains(response, "Continue with Google")
            self.assertContains(response, "social-btn--github")
            self.assertContains(response, "Continue with GitHub")

    def test_buttons_stack_in_a_column(self):
        # The buttons render inside the stacking container (full-width column) so labels of
        # different lengths line up instead of wrapping unevenly across rows.
        for response in self._pages():
            self.assertContains(response, "social-btn-list")


class SocialAccountAdapterTests(TestCase):
    def _make_sociallogin(self, verified=True, has_email=True):
        sociallogin = MagicMock()
        sociallogin.get_redirect_url.return_value = None  # begun from no page
        if has_email:
            ea = MagicMock()
            ea.verified = verified
            sociallogin.email_addresses = [ea]
        else:
            sociallogin.email_addresses = []
        return sociallogin

    def _call_adapter(self, user, sociallogin):
        adapter = SocialAccountAdapter()
        request = RequestFactory().get("/")
        with patch(
            "allauth.socialaccount.adapter.DefaultSocialAccountAdapter.save_user",
            return_value=user,
        ):
            return adapter.save_user(request, sociallogin, form=None)

    def test_verified_social_email_upgrades_guest_to_participant(self):
        user = make_user(username="social_verified", role=User.Role.GUEST)
        self._call_adapter(user, self._make_sociallogin(verified=True))
        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.PARTICIPANT)

    def test_unverified_social_email_stays_guest(self):
        user = make_user(username="social_unverified", role=User.Role.GUEST)
        self._call_adapter(user, self._make_sociallogin(verified=False))
        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.GUEST)

    def test_no_email_stays_guest(self):
        user = make_user(username="telegram_user", role=User.Role.GUEST)
        self._call_adapter(user, self._make_sociallogin(has_email=False))
        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.GUEST)

    def test_existing_higher_role_not_overwritten(self):
        user = make_user(username="organizer_social", role=User.Role.ORGANIZER)
        self._call_adapter(user, self._make_sociallogin(verified=True))
        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.ORGANIZER)

    def _call_pre_social_login(self, user, verified=True, has_email=True):
        adapter = SocialAccountAdapter()
        request = RequestFactory().get("/")
        sociallogin = MagicMock()
        sociallogin.is_existing = True
        sociallogin.state = {}
        sociallogin.user = user
        if has_email:
            ea = MagicMock()
            ea.verified = verified
            sociallogin.email_addresses = [ea]
        else:
            sociallogin.email_addresses = []
        adapter.pre_social_login(request, sociallogin)

    def test_pre_social_login_upgrades_existing_guest_with_verified_email(self):
        user = make_user(username="pre_verified", role=User.Role.GUEST)
        self._call_pre_social_login(user, verified=True)
        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.PARTICIPANT)

    def test_pre_social_login_unverified_email_stays_guest(self):
        user = make_user(username="pre_unverified", role=User.Role.GUEST)
        self._call_pre_social_login(user, verified=False)
        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.GUEST)

    def test_pre_social_login_no_email_stays_guest(self):
        user = make_user(username="pre_noemail", role=User.Role.GUEST)
        self._call_pre_social_login(user, has_email=False)
        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.GUEST)


class RoleEnforcedMixinTests(TestCase):
    """Unit tests for _RoleEnforcedMixin without going through the full Wagtail HTTP stack."""

    def _make_view(self, editor_role, target_user=None):
        """Return a view instance with the mixin and a trivial super().form_valid."""
        editor = User(role=editor_role)
        editor.ROLE_HIERARCHY = User.ROLE_HIERARCHY

        class BaseView:
            def form_valid(self, form):
                return "valid"

            def form_invalid(self, form):
                return "invalid"

        class TestView(_RoleEnforcedMixin, BaseView):
            pass

        request = RequestFactory().post("/")
        request.user = editor
        view = TestView()
        view.request = request
        if target_user is not None:
            view.object = target_user
        return view

    def test_blocks_role_editor_cannot_assign(self):
        view = self._make_view(User.Role.ADMIN)
        form = MagicMock()
        form.cleaned_data = {"role": User.Role.OWNER}
        result = view.form_valid(form)
        self.assertEqual(result, "invalid")
        form.add_error.assert_called_once()

    def test_allows_role_editor_can_assign(self):
        # Only a superuser (which OWNER becomes on save) can assign the OWNER role.
        # Simulate an actual saved OWNER by setting is_superuser=True explicitly.
        view = self._make_view(User.Role.OWNER)
        view.request.user.is_superuser = True
        form = MagicMock()
        form.cleaned_data = {"role": User.Role.OWNER}
        result = view.form_valid(form)
        self.assertEqual(result, "valid")

    def test_no_role_in_form_passes_through(self):
        view = self._make_view(User.Role.ADMIN)
        form = MagicMock()
        form.cleaned_data = {}
        result = view.form_valid(form)
        self.assertEqual(result, "valid")

    def test_blocks_when_editor_cannot_manage_target(self):
        owner = User(role=User.Role.OWNER)
        view = self._make_view(User.Role.ADMIN, target_user=owner)
        form = MagicMock()
        form.cleaned_data = {"role": User.Role.ADMIN}
        result = view.form_valid(form)
        self.assertEqual(result, "invalid")
        form.add_error.assert_called_once()


class WagtailUserViewSetTests(TestCase):
    def test_copy_view_disabled(self):
        from accounts.wagtail_hooks import UserViewSet

        self.assertFalse(UserViewSet.copy_view_enabled)


class DjangoAdminRoleEnforcementTests(TestCase):
    def _make_staff_user(self, username, role):
        """Non-superuser staff user with all User model permissions."""
        from django.contrib.auth.models import Permission
        from django.contrib.contenttypes.models import ContentType

        user = make_user(username=username, role=role)
        user.is_staff = True
        user.save()
        ct = ContentType.objects.get_for_model(User)
        user.user_permissions.set(Permission.objects.filter(content_type=ct))
        return user

    def _change_url(self, target):
        return reverse("admin:accounts_user_change", args=[target.pk])

    def _post_role_change(self, target, new_role):
        return self.client.post(
            self._change_url(target),
            {
                "username": target.username,
                "email": target.email,
                "role": new_role,
                "is_active": "on",
                "date_joined_0": "2024-01-01",
                "date_joined_1": "00:00:00",
                "_save": "Save",
            },
        )

    def test_admin_cannot_assign_owner_via_django_admin(self):
        admin = self._make_staff_user("admin_da", User.Role.ADMIN)
        self.client.force_login(admin)
        target = make_user(username="target_da", role=User.Role.PARTICIPANT)
        self._post_role_change(target, User.Role.OWNER)
        target.refresh_from_db()
        self.assertNotEqual(target.role, User.Role.OWNER)

    def test_owner_can_assign_owner_via_django_admin(self):
        owner = self._make_staff_user("owner_da", User.Role.OWNER)
        self.client.force_login(owner)
        target = make_user(username="target_da2", role=User.Role.ADMIN)
        self._post_role_change(target, User.Role.OWNER)
        target.refresh_from_db()
        self.assertEqual(target.role, User.Role.OWNER)

    def test_superuser_with_guest_role_can_assign_any_role(self):
        """Bootstrap: createsuperuser (is_superuser=True, role=guest) bypasses role checks."""
        superuser = make_user(username="bootstrap_su", role=User.Role.GUEST)
        superuser.is_superuser = True
        superuser.save()
        self.assertTrue(roles.can_assign_role(superuser, User.Role.OWNER))
        self.assertTrue(roles.can_assign_role(superuser, User.Role.ADMIN))

    def test_admin_cannot_demote_owner_via_django_admin(self):
        admin = self._make_staff_user("admin_dem", User.Role.ADMIN)
        self.client.force_login(admin)
        target = make_user(username="target_dem", role=User.Role.OWNER)
        self._post_role_change(target, User.Role.ADMIN)
        target.refresh_from_db()
        self.assertEqual(target.role, User.Role.OWNER)

    def test_admin_cannot_escalate_is_superuser_via_django_admin(self):
        admin = self._make_staff_user("admin_esc", User.Role.ADMIN)
        self.client.force_login(admin)
        target = make_user(username="target_esc", role=User.Role.PARTICIPANT)
        self.client.post(
            self._change_url(target),
            {
                "username": target.username,
                "email": target.email,
                "role": target.role,
                "is_active": "on",
                "is_superuser": "on",
                "date_joined_0": "2024-01-01",
                "date_joined_1": "00:00:00",
                "_save": "Save",
            },
        )
        target.refresh_from_db()
        self.assertFalse(target.is_superuser)


class ResendEmailConfirmationTests(TestCase):
    def setUp(self):
        self.user = make_user(username="resender", role=User.Role.GUEST)
        self.url = reverse("account_resend_confirmation")

    def test_redirects_anonymous(self):
        resp = self.client.post(self.url)
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/ru/accounts/login/", resp["Location"])

    def test_sends_confirmation_and_sets_cooldown(self):
        self.client.force_login(self.user)
        with patch.object(EmailAddress, "send_confirmation") as mock_send:
            resp = self.client.post(self.url)
        self.assertRedirects(resp, reverse("account_profile"))
        mock_send.assert_called_once()
        self.user.refresh_from_db()
        self.assertIsNotNone(self.user.last_mail_action_at)

    def test_cooldown_prevents_immediate_resend(self):
        self.client.force_login(self.user)
        with patch.object(EmailAddress, "send_confirmation"):
            self.client.post(self.url)
        with patch.object(EmailAddress, "send_confirmation") as mock_send:
            resp = self.client.post(self.url)
        self.assertRedirects(resp, reverse("account_profile"))
        mock_send.assert_not_called()

    def test_already_verified_skips_send(self):
        EmailAddress.objects.create(user=self.user, email=self.user.email, verified=True, primary=True)
        self.client.force_login(self.user)
        with patch.object(EmailAddress, "send_confirmation") as mock_send:
            resp = self.client.post(self.url)
        self.assertRedirects(resp, reverse("account_profile"))
        mock_send.assert_not_called()

    def test_profile_shows_resend_button_when_unverified(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse("account_profile"))
        self.assertContains(resp, "/ru/accounts/resend-confirmation/")

    def test_profile_button_disabled_during_cooldown(self):
        self.client.force_login(self.user)
        with patch.object(EmailAddress, "send_confirmation"):
            self.client.post(self.url)
        resp = self.client.get(reverse("account_profile"))
        self.assertContains(resp, "disabled")

    def test_concurrent_resends_send_only_one_email(self):
        # A second resend from the same guest arriving while the first is still inside
        # send_confirmation() must be throttled: the slot is reserved before sending, so a
        # check-then-send-then-save TOCTOU race cannot fire two confirmation emails.
        from django.test import Client

        self.client.force_login(self.user)
        concurrent = Client()
        concurrent.force_login(self.user)
        original = EmailAddress.send_confirmation
        state = {"reentered": False}

        def reentrant_send(email_address, *args, **kwargs):
            if not state["reentered"]:
                state["reentered"] = True
                concurrent.post(self.url)  # concurrent resend lands mid-send
            return original(email_address, *args, **kwargs)

        with patch.object(EmailAddress, "send_confirmation", autospec=True, side_effect=reentrant_send):
            resp = self.client.post(self.url)
        self.assertRedirects(resp, reverse("account_profile"))
        self.assertTrue(state["reentered"])  # the concurrent resend really ran mid-send
        self.assertEqual(len(mail.outbox), 1)  # only one confirmation email went out

    def test_send_failure_releases_resend_slot(self):
        self.client.force_login(self.user)
        with (
            patch("django.core.mail.backends.locmem.EmailBackend.send_messages", side_effect=OSError("smtp down")),
            self.assertLogs("accounts.adapters", level="ERROR") as cm,
        ):
            resp = self.client.post(self.url)
        self.assertRedirects(resp, reverse("account_profile"))
        self.user.refresh_from_db()
        self.assertIsNone(self.user.last_mail_action_at)  # slot released so the guest can retry
        self.assertEqual(len(mail.outbox), 0)
        self.assertTrue(any("Failed to send the confirmation email" in line for line in cm.output))


class _DjangoAdminRoleEnforcementExtraTests(TestCase):
    def _make_staff_user(self, username, role):
        from django.contrib.auth.models import Permission
        from django.contrib.contenttypes.models import ContentType

        user = make_user(username=username, role=role)
        user.is_staff = True
        user.save()
        ct = ContentType.objects.get_for_model(User)
        user.user_permissions.set(Permission.objects.filter(content_type=ct))
        return user

    def _change_url(self, target):
        return reverse("admin:accounts_user_change", args=[target.pk])

    def test_owner_can_set_is_staff_via_django_admin(self):
        owner = self._make_staff_user("owner_staff", User.Role.OWNER)
        self.client.force_login(owner)
        target = make_user(username="target_staff", role=User.Role.ADMIN)
        self.client.post(
            self._change_url(target),
            {
                "username": target.username,
                "email": target.email,
                "role": target.role,
                "is_active": "on",
                "is_staff": "on",
                "date_joined_0": "2024-01-01",
                "date_joined_1": "00:00:00",
                "_save": "Save",
            },
        )
        target.refresh_from_db()
        self.assertTrue(target.is_staff)


class InitialSuperuserMigrationTests(TestCase):
    @staticmethod
    def _get_fn():
        import importlib

        module = importlib.import_module("accounts.migrations.0002_initial_superuser")
        return module.create_initial_superuser

    def test_creates_superuser_when_env_vars_set(self):
        fn = self._get_fn()
        env = {
            "INITIAL_SUPERUSER_USERNAME": "deploy_admin",
            "INITIAL_SUPERUSER_PASSWORD": "StrongPass999!",
        }
        with patch.dict("os.environ", env, clear=False):
            fn(apps=None, schema_editor=None)

        user = User.objects.get(username="deploy_admin")
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.is_staff)

    def test_skips_when_env_vars_missing(self):
        fn = self._get_fn()
        with patch.dict("os.environ", {}, clear=True):
            fn(apps=None, schema_editor=None)
        self.assertFalse(User.objects.filter(username="deploy_admin").exists())

    def test_idempotent_when_user_already_exists(self):
        fn = self._get_fn()
        User.objects.create_superuser(username="existing_su", email="su@localhost", password="x")
        env = {
            "INITIAL_SUPERUSER_USERNAME": "existing_su",
            "INITIAL_SUPERUSER_PASSWORD": "AnotherPass!",
        }
        with patch.dict("os.environ", env, clear=False):
            fn(apps=None, schema_editor=None)
        self.assertEqual(User.objects.filter(username="existing_su").count(), 1)


class MigrateRepairCommandTests(TestCase):
    def test_repair_is_noop_when_accounts_migration_already_applied(self):
        from accounts.management.commands.migrate import _repair_accounts_initial_if_needed

        # Test DB has all migrations applied - function should return silently.
        _repair_accounts_initial_if_needed()

    def test_repair_handles_recorder_exception_gracefully(self):
        from accounts.management.commands.migrate import _repair_accounts_initial_if_needed

        with patch("accounts.management.commands.migrate.MigrationRecorder") as mock_cls:
            mock_cls.return_value.applied_migrations.side_effect = Exception("DB unavailable")
            _repair_accounts_initial_if_needed()


class ProfileEditViewTests(TestCase):
    def setUp(self):
        self.user = make_user(username="editme", role=User.Role.PARTICIPANT)

    def test_get_shows_form(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("account_profile_edit"))
        self.assertEqual(response.status_code, 200)

    def test_redirects_anonymous(self):
        response = self.client.get(reverse("account_profile_edit"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response["Location"])

    def test_post_updates_profile(self):
        self.client.force_login(self.user)
        self.client.post(
            reverse("account_profile_edit"),
            {
                "first_name": "Alice",
                "last_name": "Smith",
                "gender": "F",
                "birth_date": "1995-03-10",
            },
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Alice")
        self.assertEqual(self.user.gender, "F")
        self.assertEqual(self.user.birth_date, datetime.date(1995, 3, 10))

    def test_post_updates_team_and_city(self):
        self.client.force_login(self.user)
        self.client.post(
            reverse("account_profile_edit"),
            {
                "first_name": "Alice",
                "last_name": "Smith",
                "gender": "F",
                "birth_date": "1995-03-10",
                "team": "UBT",
                "city": "Almaty",
            },
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.team, "UBT")
        self.assertEqual(self.user.city, "Almaty")

    def test_post_updates_strava_link(self):
        self.client.force_login(self.user)
        self.client.post(
            reverse("account_profile_edit"),
            {
                "first_name": "Alice",
                "last_name": "Smith",
                "gender": "F",
                "birth_date": "1995-03-10",
                "strava_link": "https://www.strava.com/athletes/12345",
            },
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.strava_link, "https://www.strava.com/athletes/12345")

    def test_edit_form_shows_strava_link_field(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("account_profile_edit"))
        self.assertContains(response, 'name="strava_link"')

    def test_profile_shows_strava_link_when_set(self):
        self.user.strava_link = "https://www.strava.com/athletes/99"
        self.user.save()
        self.client.force_login(self.user)
        response = self.client.get(reverse("account_profile"))
        self.assertContains(response, "https://www.strava.com/athletes/99")

    def test_birth_date_prefilled_as_typed_in_every_language(self):
        # the field is typed as DD.MM.YYYY whatever the page's language: a localized form, or ISO for a browser's
        # date input, would be a date the reader did not type
        self.user.birth_date = datetime.date(1990, 6, 21)
        self.user.save()
        self.client.force_login(self.user)
        for lang in ("ru", "kk", "en"):
            resp = self.client.get(in_language(reverse("account_profile_edit"), lang))
            m = re.search(r'name="birth_date"[^>]*value="([^"]*)"', resp.content.decode())
            self.assertEqual(m.group(1), "21.06.1990", lang)

    def test_post_redirects_to_profile(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("account_profile_edit"),
            {
                "first_name": "Bob",
                "last_name": "Jones",
            },
        )
        self.assertRedirects(response, reverse("account_profile"))


class UserGenderBirthDateTests(TestCase):
    def test_gender_and_birth_date_defaults_to_empty(self):
        user = make_user(username="newuser")
        self.assertEqual(user.gender, "")
        self.assertIsNone(user.birth_date)

    def test_gender_and_birth_date_can_be_saved(self):
        user = make_user(username="savegender")
        user.gender = "M"
        user.birth_date = datetime.date(1990, 6, 15)
        user.save(update_fields=["gender", "birth_date"])
        user.refresh_from_db()
        self.assertEqual(user.gender, "M")
        self.assertEqual(user.birth_date, datetime.date(1990, 6, 15))


class ThemeFieldTests(TestCase):
    @override_settings(DEFAULT_SKIN="dark")
    def test_a_new_member_starts_in_the_default_skin(self):
        user = make_user(username="theme_user")
        self.assertEqual(user.theme, "dark")

    def test_theme_can_be_set_to_dark(self):
        user = make_user(username="dark_user")
        user.theme = "dark"
        user.save(update_fields=["theme"])
        user.refresh_from_db()
        self.assertEqual(user.theme, "dark")


class ThemeUpdateViewTests(TestCase):
    def setUp(self):
        self.user = make_user(username="theme_view_user")
        self.client.login(username="theme_view_user@example.com", password="Pass1234!")

    def test_update_theme_to_dark(self):
        import json

        response = self.client.post(
            reverse("account_theme"),
            data=json.dumps({"theme": "dark"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.theme, "dark")

    def test_update_theme_rejects_invalid_value(self):
        import json

        response = self.client.post(
            reverse("account_theme"),
            data=json.dumps({"theme": "rainbow"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)

    def test_update_theme_requires_auth(self):
        import json

        self.client.logout()
        response = self.client.post(
            reverse("account_theme"),
            data=json.dumps({"theme": "dark"}),
            content_type="application/json",
        )
        self.assertIn(response.status_code, [302, 403])


class ApiTokenRegenerateViewTests(TestCase):
    def setUp(self):
        self.url = reverse("account_api_token_regenerate")

    def test_guest_redirected_to_profile_when_generating_token(self):
        guest = make_user(username="token_guest", role=User.Role.GUEST)
        self.client.force_login(guest)
        resp = self.client.post(self.url)
        self.assertRedirects(resp, reverse("account_profile"))
        guest.refresh_from_db()
        self.assertIsNone(guest.api_token)

    def test_a_token_goes_with_the_role_of_whoever_is_lowered_to_a_guest(self):
        for written in (None, ["role"]):
            with self.subTest(update_fields=written):
                member = make_user(username=f"lowered{written}", role=User.Role.ORGANIZER, api_token=uuid.uuid4())
                stale = User.objects.get(pk=member.pk)
                member.role = User.Role.PARTICIPANT
                member.save(update_fields=written)
                self.assertIsNotNone(User.objects.get(pk=member.pk).api_token)
                member.role = stale.role = User.Role.GUEST
                stale.save(update_fields=["last_login"])  # a sign-in writes no role: the token stays
                self.assertIsNotNone(User.objects.get(pk=member.pk).api_token)
                member.save(update_fields=written)
                self.assertIsNone(User.objects.get(pk=member.pk).api_token)

    def test_participant_can_generate_token(self):
        participant = make_user(username="token_part", role=User.Role.PARTICIPANT)
        self.client.force_login(participant)
        resp = self.client.post(self.url)
        self.assertRedirects(resp, reverse("account_profile"))
        participant.refresh_from_db()
        self.assertIsNotNone(participant.api_token)

    def test_organizer_can_generate_token(self):
        organizer = make_user(username="token_org", role=User.Role.ORGANIZER)
        self.client.force_login(organizer)
        resp = self.client.post(self.url)
        self.assertRedirects(resp, reverse("account_profile"))
        organizer.refresh_from_db()
        self.assertIsNotNone(organizer.api_token)

    def test_profile_shows_api_section_for_participant(self):
        participant = make_user(username="api_part_profile", role=User.Role.PARTICIPANT)
        self.client.force_login(participant)
        resp = self.client.get(reverse("account_profile"))
        self.assertContains(resp, "api-token/regenerate")

    def test_profile_hides_api_section_for_guest(self):
        guest = make_user(username="api_guest_profile", role=User.Role.GUEST)
        self.client.force_login(guest)
        resp = self.client.get(reverse("account_profile"))
        self.assertNotContains(resp, "api-token/regenerate")

    def test_regenerate_invalidates_old_token(self):
        participant = make_user(username="token_rotate", role=User.Role.PARTICIPANT)
        self.client.force_login(participant)

        self.client.post(self.url)
        participant.refresh_from_db()
        old_token = participant.api_token
        self.assertIsNotNone(old_token)
        self.assertEqual(
            self.client.get("/api/v1/competitions/", HTTP_AUTHORIZATION=f"Bearer {old_token}").status_code,
            200,
        )

        self.client.post(self.url)
        participant.refresh_from_db()
        new_token = participant.api_token
        self.assertNotEqual(new_token, old_token)

        # The regenerated token replaces the field, so the old token matches no user.
        self.assertEqual(
            self.client.get("/api/v1/competitions/", HTTP_AUTHORIZATION=f"Bearer {old_token}").status_code,
            401,
        )
        self.assertEqual(
            self.client.get("/api/v1/competitions/", HTTP_AUTHORIZATION=f"Bearer {new_token}").status_code,
            200,
        )


class ContactOwnersViewTests(TestCase):
    """Registered users (participant+) can email the site owners (issue #122)."""

    def setUp(self):
        self.url = reverse("account_contact_owners")

    def test_anonymous_redirects_to_login(self):
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, 302)
        self.assertIn("login", resp.url)

    def test_guest_redirected_to_profile(self):
        guest = make_user(username="contact_guest", role=User.Role.GUEST)
        self.client.force_login(guest)
        self.assertRedirects(self.client.get(self.url), reverse("account_profile"))
        self.assertRedirects(self.client.post(self.url, {"subject": "x", "message": "y"}), reverse("account_profile"))
        self.assertEqual(len(mail.outbox), 0)

    def test_participant_can_open_form(self):
        self.client.force_login(make_user(username="contact_part", role=User.Role.PARTICIPANT))
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'name="subject"')
        self.assertContains(resp, 'name="message"')

    def test_form_marks_required_fields_with_asterisk(self):
        self.client.force_login(make_user(username="contact_ast", role=User.Role.PARTICIPANT))
        resp = self.client.get(in_language(self.url, "en"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(resp, "Subject *")
        self.assertContains(resp, "Message *")

    def test_post_sends_email_to_owner_mailbox(self):
        self.client.force_login(make_user(username="contact_sender", role=User.Role.PARTICIPANT))
        resp = self.client.post(self.url, {"subject": "Need help", "message": "Reach me at @mytg; my problem is X."})
        self.assertRedirects(resp, reverse("account_profile"))
        self.assertEqual(len(mail.outbox), 1)
        msg = mail.outbox[0]
        self.assertEqual(msg.to, [settings.DEFAULT_FROM_EMAIL])
        self.assertEqual(msg.from_email, settings.DEFAULT_FROM_EMAIL)
        self.assertIn("Need help", msg.subject)
        self.assertIn("contact_sender@example.com", msg.body)
        self.assertIn("contact_sender", msg.body)
        self.assertIn("Reach me at @mytg", msg.body)

    def test_organizer_can_send(self):
        self.client.force_login(make_user(username="contact_org", role=User.Role.ORGANIZER))
        resp = self.client.post(self.url, {"subject": "Q", "message": "body"})
        self.assertRedirects(resp, reverse("account_profile"))
        self.assertEqual(len(mail.outbox), 1)

    def test_empty_message_shows_error_and_sends_nothing(self):
        self.client.force_login(make_user(username="contact_empty", role=User.Role.PARTICIPANT))
        resp = self.client.post(self.url, {"subject": "Hi", "message": ""})
        self.assertEqual(resp.status_code, 200)
        self.assertIn("message", resp.context["form"].errors)
        self.assertEqual(len(mail.outbox), 0)

    def test_profile_shows_contact_button_for_participant(self):
        self.client.force_login(make_user(username="contact_btn", role=User.Role.PARTICIPANT))
        resp = self.client.get(reverse("account_profile"))
        self.assertContains(resp, reverse("account_contact_owners"))

    def test_contact_button_disabled_with_countdown_during_cooldown(self):
        user = make_user(username="contact_cd_btn", role=User.Role.PARTICIPANT)
        user.last_mail_action_at = timezone.now()
        user.save(update_fields=["last_mail_action_at"])
        self.client.force_login(user)
        resp = self.client.get(reverse("account_profile"))
        self.assertGreater(resp.context["contact_cooldown_seconds"], 0)
        self.assertContains(resp, "btn btn-sm btn-outline-primary disabled")

    def test_contact_button_enabled_without_cooldown(self):
        self.client.force_login(make_user(username="contact_nocd_btn", role=User.Role.PARTICIPANT))
        resp = self.client.get(reverse("account_profile"))
        self.assertEqual(resp.context["contact_cooldown_seconds"], 0)
        self.assertNotContains(resp, "btn btn-sm btn-outline-primary disabled")

    def test_profile_hides_contact_button_for_guest(self):
        self.client.force_login(make_user(username="contact_nobtn", role=User.Role.GUEST))
        resp = self.client.get(reverse("account_profile"))
        self.assertNotContains(resp, reverse("account_contact_owners"))

    def test_second_message_is_rate_limited(self):
        self.client.force_login(make_user(username="contact_rl", role=User.Role.PARTICIPANT))
        r1 = self.client.post(self.url, {"subject": "a", "message": "b"})
        self.assertRedirects(r1, reverse("account_profile"))
        self.assertEqual(len(mail.outbox), 1)
        r2 = self.client.post(self.url, {"subject": "c", "message": "d"})
        self.assertEqual(r2.status_code, 200)  # blocked, re-rendered (not sent)
        self.assertEqual(len(mail.outbox), 1)

    def test_can_send_again_after_cooldown(self):
        user = make_user(username="contact_cd", role=User.Role.PARTICIPANT)
        self.client.force_login(user)
        self.assertRedirects(self.client.post(self.url, {"subject": "a", "message": "b"}), reverse("account_profile"))
        self.assertEqual(len(mail.outbox), 1)
        User.objects.filter(pk=user.pk).update(last_mail_action_at=timezone.now() - datetime.timedelta(seconds=61))
        self.assertRedirects(self.client.post(self.url, {"subject": "c", "message": "d"}), reverse("account_profile"))
        self.assertEqual(len(mail.outbox), 2)

    def test_overlong_message_is_rejected(self):
        self.client.force_login(make_user(username="contact_long", role=User.Role.PARTICIPANT))
        resp = self.client.post(self.url, {"subject": "S", "message": "x" * 5001})
        self.assertEqual(resp.status_code, 200)
        self.assertIn("message", resp.context["form"].errors)
        self.assertEqual(len(mail.outbox), 0)

    def test_long_but_allowed_message_is_sent(self):
        self.client.force_login(make_user(username="contact_ok_long", role=User.Role.PARTICIPANT))
        resp = self.client.post(self.url, {"subject": "S", "message": "y" * 5000})
        self.assertRedirects(resp, reverse("account_profile"))
        self.assertEqual(len(mail.outbox), 1)

    def test_email_failure_is_logged_and_does_not_500(self):
        from unittest.mock import patch

        self.client.force_login(make_user(username="contact_fail", role=User.Role.PARTICIPANT))
        with (
            patch("accounts.views.send_mail", side_effect=Exception("smtp down")),
            self.assertLogs("accounts.views", level="ERROR") as cm,
        ):
            resp = self.client.post(self.url, {"subject": "S", "message": "M"})
        self.assertEqual(resp.status_code, 200)  # re-rendered, not a 500 or redirect
        self.assertEqual(len(mail.outbox), 0)
        self.assertTrue(any("Failed to send contact-owners email" in line for line in cm.output))

    def test_subject_newlines_are_sanitized(self):
        self.client.force_login(make_user(username="contact_nl", role=User.Role.PARTICIPANT))
        resp = self.client.post(self.url, {"subject": "Line1\nLine2\rLine3", "message": "M"})
        self.assertRedirects(resp, reverse("account_profile"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertNotIn("\n", mail.outbox[0].subject)
        self.assertNotIn("\r", mail.outbox[0].subject)
        self.assertIn("Line1 Line2 Line3", mail.outbox[0].subject)

    def test_owner_email_is_fixed_english_regardless_of_locale(self):
        # The owner notification is internal and must not depend on the sender's UI language.
        self.client.force_login(make_user(username="contact_en", role=User.Role.PARTICIPANT))
        resp = self.client.post(self.url, {"subject": "Hi", "message": "M"}, headers={"accept-language": "ru"})
        self.assertRedirects(resp, reverse("account_profile"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("New message from a registered site user", mail.outbox[0].body)
        self.assertTrue(mail.outbox[0].subject.startswith("Site contact:"))

    def test_labels_are_localized(self):
        # The page must render the Russian translation (pulled from the catalog, not the
        # English source) - confirms the .po/.mo translations are wired up.
        from django.utils import translation

        with translation.override("ru"):
            expected = translation.gettext("Contact site owners")
        self.assertNotEqual(expected, "Contact site owners")  # a real translation exists
        self.client.force_login(make_user(username="contact_loc", role=User.Role.PARTICIPANT))
        resp = self.client.get(self.url, headers={"accept-language": "ru"})
        self.assertContains(resp, expected)

    def test_concurrent_posts_reserve_slot_and_send_one_email(self):
        # The slot must be reserved (timestamp flipped) *before* the email is sent, so a
        # second request from the same user arriving mid-send is throttled. A
        # check-then-send-then-save flow (TOCTOU) would let both pass the stale check and
        # fire two emails. We simulate the concurrent request from inside send_mail().
        from unittest.mock import patch

        from django.test import Client

        from accounts import views as accounts_views

        user = make_user(username="contact_race", role=User.Role.PARTICIPANT)
        self.client.force_login(user)
        concurrent = Client()
        concurrent.force_login(user)

        original_send_mail = accounts_views.send_mail
        state = {"reentered": False}

        def reentrant_send_mail(*args, **kwargs):
            if not state["reentered"]:
                state["reentered"] = True
                # A concurrent POST from the same user lands while we are still "sending".
                concurrent.post(self.url, {"subject": "race2", "message": "m2"})
            return original_send_mail(*args, **kwargs)

        with patch("accounts.views.send_mail", side_effect=reentrant_send_mail):
            resp = self.client.post(self.url, {"subject": "race1", "message": "m1"})
        self.assertRedirects(resp, reverse("account_profile"))
        self.assertTrue(state["reentered"])  # the concurrent request really ran mid-send
        self.assertEqual(len(mail.outbox), 1)  # only the first send went out

    def test_send_failure_releases_slot_for_retry(self):
        from unittest.mock import patch

        user = make_user(username="contact_release", role=User.Role.PARTICIPANT)
        self.client.force_login(user)
        with patch("accounts.views.send_mail", side_effect=Exception("smtp down")):
            self.client.post(self.url, {"subject": "S", "message": "M"})
        user.refresh_from_db()
        # The reserved slot is rolled back so a transient failure does not lock the user out.
        self.assertIsNone(user.last_mail_action_at)
        resp = self.client.post(self.url, {"subject": "S2", "message": "M2"})
        self.assertRedirects(resp, reverse("account_profile"))
        self.assertEqual(len(mail.outbox), 1)


class OptionalEmailVerificationTests(TestCase):
    """With ACCOUNT_EMAIL_VERIFICATION='optional' an unverified user can log in but gets a
    minimal cabinet (data + resend) until they confirm and become participant+."""

    def test_signup_logs_in_unverified_user(self):
        self.client.post(
            reverse("account_signup"),
            {
                "email": "opt_signup@example.com",
                "password1": "SuperPass123!",
                "password2": "SuperPass123!",
                "privacy": "on",
            },
        )
        # optional verification logs the user in immediately (mandatory would not)
        self.assertEqual(self.client.get(reverse("account_profile")).status_code, 200)

    def test_unverified_guest_can_open_profile(self):
        self.client.force_login(make_user(username="opt_guest", role=User.Role.GUEST))
        self.assertEqual(self.client.get(reverse("account_profile")).status_code, 200)

    def test_guest_cabinet_is_minimal(self):
        self.client.force_login(make_user(username="opt_guest2", role=User.Role.GUEST))
        resp = self.client.get(reverse("account_profile"))
        self.assertContains(resp, reverse("account_resend_confirmation"))  # resend block shown
        self.assertNotContains(resp, reverse("account_api_token_regenerate"))  # API section hidden
        self.assertNotContains(resp, reverse("knowledge_submit"))  # submissions section hidden

    def test_verified_participant_sees_full_cabinet(self):
        user = make_user(username="opt_part", role=User.Role.PARTICIPANT)
        EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
        self.client.force_login(user)
        resp = self.client.get(reverse("account_profile"))
        self.assertContains(resp, reverse("account_api_token_regenerate"))
        self.assertContains(resp, reverse("knowledge_submit"))
        self.assertNotContains(resp, reverse("account_resend_confirmation"))  # verified -> no resend


class SignupConfirmationRateLimitTests(TestCase):
    """The shared mail cooldown (last_mail_action_at) must also cover the first confirmation
    email allauth sends at signup, otherwise a fresh guest could immediately resend a second
    one and bypass the wait entirely."""

    def test_signup_stamps_last_mail_action_at(self):
        self.client.post(
            reverse("account_signup"),
            {"email": "stamp@example.com", "password1": "SuperPass123!", "password2": "SuperPass123!", "privacy": "on"},
        )
        user = User.objects.get(email="stamp@example.com")
        self.assertEqual(len(mail.outbox), 1)  # exactly one confirmation email at signup
        self.assertIsNotNone(user.last_mail_action_at)  # ...and the cooldown is recorded

    def test_resend_right_after_signup_is_rate_limited(self):
        self.client.post(
            reverse("account_signup"),
            {"email": "fresh@example.com", "password1": "SuperPass123!", "password2": "SuperPass123!", "privacy": "on"},
        )
        self.assertEqual(len(mail.outbox), 1)
        # The signup confirmation already stamped the cooldown, so an immediate resend is blocked.
        resp = self.client.post(reverse("account_resend_confirmation"))
        self.assertRedirects(resp, reverse("account_profile"))
        self.assertEqual(len(mail.outbox), 1)  # no second email within the cooldown window


class RepointUserForeignKeysTests(TestCase):
    """Regression for issue #124: production had user FKs pointing at the legacy auth_user
    table, raising IntegrityError -> 500 on image/document upload and page editing. The
    repair SQL must move a drifted FK back to accounts_user (idempotently) and must be a
    safe no-op when there is no auth_user table (fresh/CI database)."""

    def _fk_target(self, table, column):
        with connection.cursor() as cur:
            cur.execute(
                """
                SELECT confrelid::regclass::text
                FROM pg_constraint
                WHERE contype = 'f' AND conrelid = %s::regclass
                  AND conkey[1] = (
                      SELECT attnum FROM pg_attribute
                      WHERE attrelid = %s::regclass AND attname = %s
                  )
                """,
                [table, table, column],
            )
            row = cur.fetchone()
            return row[0] if row else None

    def _fk_name(self, table, column):
        with connection.cursor() as cur:
            cur.execute(
                """
                SELECT conname
                FROM pg_constraint
                WHERE contype = 'f' AND conrelid = %s::regclass
                  AND conkey[1] = (
                      SELECT attnum FROM pg_attribute
                      WHERE attrelid = %s::regclass AND attname = %s
                  )
                """,
                [table, table, column],
            )
            return cur.fetchone()[0]

    def test_repoints_drifted_fk_back_to_accounts_user(self):
        from accounts.user_fk_repair import REPOINT_USER_FKS_SQL

        table, column = "wagtailimages_image", "uploaded_by_user_id"
        self.assertEqual(self._fk_target(table, column), "accounts_user")
        original = self._fk_name(table, column)
        with connection.cursor() as cur:
            # Reproduce the production drift: a legacy auth_user table and the FK on it.
            cur.execute("CREATE TABLE auth_user (id integer PRIMARY KEY)")
            cur.execute(f'ALTER TABLE {table} DROP CONSTRAINT "{original}"')
            cur.execute(
                f"ALTER TABLE {table} ADD CONSTRAINT {table}_uploaded_by_fk_auth_user "
                f"FOREIGN KEY ({column}) REFERENCES auth_user(id) DEFERRABLE INITIALLY DEFERRED"
            )
            self.assertEqual(self._fk_target(table, column), "auth_user")
            cur.execute(REPOINT_USER_FKS_SQL)
            cur.execute(REPOINT_USER_FKS_SQL)  # idempotent: second pass is a no-op
        self.assertEqual(self._fk_target(table, column), "accounts_user")

    def test_noop_when_auth_user_absent(self):
        from accounts.user_fk_repair import REPOINT_USER_FKS_SQL

        table, column = "wagtailimages_image", "uploaded_by_user_id"
        self.assertEqual(self._fk_target(table, column), "accounts_user")
        with connection.cursor() as cur:
            cur.execute(REPOINT_USER_FKS_SQL)  # must not raise on a healthy database
        self.assertEqual(self._fk_target(table, column), "accounts_user")


class DropLegacyAuthUserTests(TestCase):
    """Cleanup migration (#124): once user FKs are repointed, the legacy auth_user table
    and its m2m tables must be dropped, idempotently, and only when present."""

    def _table_exists(self, name):
        with connection.cursor() as cur:
            cur.execute("SELECT to_regclass(%s)", [name])
            return cur.fetchone()[0] is not None

    def test_drops_legacy_auth_user_and_its_m2m_tables(self):
        from accounts.user_fk_repair import DROP_LEGACY_AUTH_USER_SQL

        self.assertFalse(self._table_exists("auth_user"))  # fresh DB never had it
        with connection.cursor() as cur:
            cur.execute("CREATE TABLE auth_user (id integer PRIMARY KEY)")
            cur.execute(
                "CREATE TABLE auth_user_groups (id integer PRIMARY KEY, user_id integer REFERENCES auth_user(id))"
            )
            cur.execute(
                "CREATE TABLE auth_user_user_permissions "
                "(id integer PRIMARY KEY, user_id integer REFERENCES auth_user(id))"
            )
            self.assertTrue(self._table_exists("auth_user"))
            cur.execute(DROP_LEGACY_AUTH_USER_SQL)
            cur.execute(DROP_LEGACY_AUTH_USER_SQL)  # idempotent: second pass is a no-op
        self.assertFalse(self._table_exists("auth_user"))
        self.assertFalse(self._table_exists("auth_user_groups"))
        self.assertFalse(self._table_exists("auth_user_user_permissions"))

    def test_noop_when_auth_user_absent(self):
        from accounts.user_fk_repair import DROP_LEGACY_AUTH_USER_SQL

        with connection.cursor() as cur:
            cur.execute(DROP_LEGACY_AUTH_USER_SQL)  # must not raise on a healthy database
        self.assertFalse(self._table_exists("auth_user"))


class SyncDefaultSiteHostTests(TestCase):
    """The deploy's migrate keeps the default Wagtail Site -- and the django.contrib.sites Site
    used by non-Wagtail sitemaps -- pointed at the canonical host, so switching the live domain is
    just a PRIMARY_HOST env change + redeploy."""

    def test_sets_host_and_https_port_from_primary_host(self):
        from django.contrib.sites.models import Site as DjangoSite
        from wagtail.models import Site

        from accounts.management.commands.migrate import _sync_default_site_host

        Site.objects.filter(is_default_site=True).update(site_name="Universal Bicycle Team")
        with patch.dict(os.environ, {"PRIMARY_HOST": "universalbicycle.team"}, clear=False):
            _sync_default_site_host()
        site = Site.objects.get(is_default_site=True)
        self.assertEqual(site.hostname, "universalbicycle.team")
        self.assertEqual(site.port, 443)
        # The knowledge sitemap and allauth emails read the django.contrib.sites Site: its domain
        # must track the canonical host, and its name must reuse the Wagtail display brand.
        django_site = DjangoSite.objects.get(pk=settings.SITE_ID)
        self.assertEqual(django_site.domain, "universalbicycle.team")
        self.assertEqual(django_site.name, "Universal Bicycle Team")

    def test_falls_back_to_first_virtual_host(self):
        from wagtail.models import Site

        from accounts.management.commands.migrate import _sync_default_site_host

        with patch.dict(os.environ, {"VIRTUAL_HOST": "cycling.codered.cloud,universalbicycle.team"}, clear=False):
            os.environ.pop("PRIMARY_HOST", None)
            _sync_default_site_host()
        self.assertEqual(Site.objects.get(is_default_site=True).hostname, "cycling.codered.cloud")

    def test_noop_without_env(self):
        from django.contrib.sites.models import Site as DjangoSite
        from wagtail.models import Site

        from accounts.management.commands.migrate import _sync_default_site_host

        site = Site.objects.get(is_default_site=True)
        before = (site.hostname, site.port)
        django_domain_before = DjangoSite.objects.get(pk=settings.SITE_ID).domain
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PRIMARY_HOST", None)
            os.environ.pop("VIRTUAL_HOST", None)
            _sync_default_site_host()
        site.refresh_from_db()
        self.assertEqual((site.hostname, site.port), before)
        self.assertEqual(DjangoSite.objects.get(pk=settings.SITE_ID).domain, django_domain_before)


class StravaProfileLinkTests(TestCase):
    """Signing up through Strava fills the profile's Strava link (same hook as first/last name)."""

    def _populate(self, user, provider="strava", uid="1613761"):
        adapter = SocialAccountAdapter()
        request = RequestFactory().get("/")
        sociallogin = MagicMock()
        sociallogin.account.provider = provider
        sociallogin.account.uid = uid
        with patch(
            "allauth.socialaccount.adapter.DefaultSocialAccountAdapter.populate_user",
            return_value=user,
        ):
            return adapter.populate_user(request, sociallogin, {})

    def test_strava_signup_fills_the_profile_link(self):
        user = User(username="strava_new", email="strava_new@test.local")
        self._populate(user)
        self.assertEqual(user.strava_link, "https://www.strava.com/athletes/1613761")

    def test_link_is_not_overwritten_when_the_member_already_set_one(self):
        user = User(username="strava_own", strava_link="https://www.strava.com/athletes/999")
        self._populate(user, uid="1613761")
        self.assertEqual(user.strava_link, "https://www.strava.com/athletes/999")

    def test_other_providers_do_not_set_a_strava_link(self):
        for provider in ("google", "github"):
            user = User(username=f"{provider}_user")
            self._populate(user, provider=provider, uid="42")
            self.assertEqual(user.strava_link, "")

    def test_missing_athlete_id_leaves_the_link_empty(self):
        user = User(username="strava_no_uid")
        self._populate(user, uid="")
        self.assertEqual(user.strava_link, "")

    def test_generated_link_fits_the_model_field(self):
        user = User(username="strava_len")
        self._populate(user)
        self.assertLessEqual(len(user.strava_link), User._meta.get_field("strava_link").max_length)

    def test_helper_builds_the_public_profile_url_from_the_athlete_id(self):
        from accounts.adapters import strava_profile_url

        account = MagicMock()
        account.uid = "1613761"
        self.assertEqual(strava_profile_url(account), "https://www.strava.com/athletes/1613761")


class StravaOAuthScopeTests(TestCase):
    """Signing in with Strava asks for everything the site does with Strava, as connecting it does: one connection
    signs in, uploads the virtual rides and races the live segments (the maintainer, 2026-12-05). A sign-in asking
    less would leave the rides' grant stale. The scope is pinned in settings and guarded here."""

    def _provider(self):
        from allauth.socialaccount.adapter import get_adapter

        return get_adapter().get_provider(RequestFactory().get("/"), "strava")

    def test_signing_in_asks_for_the_rides_and_the_live_segments_too(self):
        # one string: Strava reads its scopes split by commas, and allauth joins a list's items with spaces
        self.assertEqual(self._provider().get_scope(), ["read,activity:write,activity:read_all"])

    def test_the_provider_default_is_the_one_being_overridden(self):
        # If a future allauth release changes its default, this override (and its comment in settings) can be
        # revisited -- this test is what will tell us.
        self.assertIn("activity:read", ",".join(self._provider().get_default_scope()))


class SigninMethodsTests(TestCase):
    """The ways in on the profile's card of connected services (issue #237; one card, the maintainer, 2026-12-05).

    allauth already lets one account carry an email/password login plus any number of linked
    providers; these cover the state we compute for that card and the safety rule that a member
    must never be offered a way to remove their last remaining way in.
    """

    def _connect(self, user, provider, uid="1"):
        from allauth.socialaccount.models import SocialAccount

        return SocialAccount.objects.create(user=user, provider=provider, uid=uid)

    def _strip_email(self, user):
        """Leave the account with no address at all, as a Strava-only signup can be."""
        user.email = ""
        user.save(update_fields=["email"])
        EmailAddress.objects.filter(user=user).delete()

    def _strip_password(self, user):
        user.set_unusable_password()
        user.save(update_fields=["password"])

    def test_email_and_password_account_is_ready(self):
        user = make_user(username="pw_user")
        state = connected_services(user)
        self.assertTrue(state["has_email"])
        self.assertTrue(state["has_password"])
        self.assertTrue(state["password_ready"])
        self.assertEqual(state["method_count"], 1)

    def test_password_without_email_is_not_a_usable_method(self):
        # Sign-in is by email, so a password alone (a Strava-only signup) cannot be used.
        user = make_user(username="no_email")
        self._strip_email(user)
        state = connected_services(user)
        self.assertFalse(state["has_email"])
        self.assertFalse(state["password_ready"])
        self.assertEqual(state["method_count"], 0)

    def test_social_only_account_counts_the_provider(self):
        user = make_user(username="social_only")
        self._strip_email(user)
        self._strip_password(user)
        self._connect(user, "strava")
        state = connected_services(user)
        self.assertFalse(state["has_password"])
        self.assertEqual(state["method_count"], 1)
        self.assertFalse(state["can_disconnect"])

    def test_all_three_providers_can_be_connected_at_once(self):
        user = make_user(username="all_three")
        for i, provider in enumerate(("google", "github", "strava")):
            self._connect(user, provider, uid=str(i))
        state = connected_services(user)
        self.assertTrue(all(p["accounts"] for p in state["providers"]))
        # three providers plus the email/password login
        self.assertEqual(state["method_count"], 4)
        self.assertTrue(state["can_disconnect"])

    def test_providers_are_listed_even_when_not_connected(self):
        user = make_user(username="none_connected")
        state = connected_services(user)
        self.assertEqual([p["id"] for p in state["providers"]], ["google", "github", "strava"])
        self.assertFalse(any(p["accounts"] for p in state["providers"]))

    def test_two_accounts_of_one_provider_are_two_ways_in(self):
        # someone else's Strava linked beside one's own: either may go while the other stays, as allauth allows
        user = make_user(username="two_stravas")
        self._strip_email(user)
        self._strip_password(user)
        self._connect(user, "strava", uid="1")
        self._connect(user, "strava", uid="2")
        state = connected_services(user)
        self.assertEqual(state["method_count"], 2)
        self.assertTrue(state["can_disconnect"])

    def test_the_setup_hint_counts_the_ways_in_as_the_card_does_without_naming_them(self):
        from accounts.views import signin_method_count

        user = make_user(username="counted")
        self._connect(user, "strava", uid="1")
        self._connect(user, "google", uid="2")
        with patch("accounts.adapters.linked_account") as naming:
            counted = signin_method_count(user)
        naming.assert_not_called()  # naming looks each provider up: the hint runs on the site's pages
        self.assertEqual(counted, connected_services(user)["method_count"])
        self.assertEqual(counted, 3)

    def test_last_remaining_method_cannot_be_disconnected(self):
        user = make_user(username="only_google")
        self._strip_email(user)
        self._strip_password(user)
        self._connect(user, "google")
        self.assertFalse(connected_services(user)["can_disconnect"])
        # Adding a second way in unlocks disconnecting the first.
        self._connect(user, "strava", uid="2")
        self.assertTrue(connected_services(user)["can_disconnect"])


class SigninMethodsCardTests(TestCase):
    """The card renders on the profile page and points at the allauth pages that do the work."""

    def setUp(self):
        self.user = make_user(username="card_user")
        self.client.force_login(self.user)

    def test_card_is_shown_on_the_profile(self):
        resp = self.client.get(reverse("account_profile"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'id="services"')

    def test_card_lists_every_provider(self):
        resp = self.client.get(reverse("account_profile"))
        for name in ("Google", "GitHub", "Strava"):
            self.assertContains(resp, name)

    # Strava signs in alone where the site cannot keep its grant: allauth's own connect, as for the others -- whatever
    # a developer's .env names
    @override_settings(
        SOCIALACCOUNT_PROVIDERS={
            **settings.SOCIALACCOUNT_PROVIDERS,
            "strava": {**settings.SOCIALACCOUNT_PROVIDERS["strava"], "APP": {"client_id": "", "secret": ""}},
        }
    )
    def test_a_provider_is_connected_straight_from_the_card_and_strava_shows_its_page_every_time(self):
        # Strava's own default sends an athlete who allowed the site before straight back: whoever is signed in on
        # strava.com in the browser was linked again unseen (the maintainer, 2026-12-03)
        page = self.client.get(reverse("account_profile")).content.decode()
        links = {
            provider: parse_qs(urlsplit(html.unescape(href)).query)
            for href, provider in re.findall(r'href="([^"]*/accounts/(\w+)/login/[^"]*)"', page)
        }
        self.assertEqual(set(links), {"google", "github", "strava"})
        for query in links.values():
            self.assertEqual(query["process"], ["connect"])
            self.assertEqual(query["next"], [reverse("account_profile") + "#services"])
        self.assertEqual(links["strava"]["auth_params"], ["approval_prompt=force"])
        self.assertNotIn("auth_params", links["google"])

    def test_a_linked_account_is_named_with_its_page(self):
        from allauth.socialaccount.models import SocialAccount

        athlete = {"id": 777, "firstname": "Other", "lastname": "Rider"}
        SocialAccount.objects.create(user=self.user, provider="strava", uid="777", extra_data=athlete)
        resp = self.client.get(reverse("account_profile"))
        link = '<a href="https://www.strava.com/athletes/777" target="_blank" rel="noopener">Other Rider</a>'
        self.assertContains(resp, link, html=True)

    def test_a_linked_account_is_disconnected_with_one_button(self):
        from allauth.socialaccount.models import SocialAccount

        account = SocialAccount.objects.create(user=self.user, provider="strava", uid="777")
        page = self.client.get(reverse("account_profile"))
        self.assertContains(page, f'<input type="hidden" name="account" value="{account.pk}">', html=True)
        resp = self.client.post(reverse("account_signin_disconnect"), {"account": account.pk}, follow=True)
        self.assertRedirects(resp, reverse("account_profile") + "#services")
        self.assertFalse(SocialAccount.objects.filter(pk=account.pk).exists())
        self.assertContains(resp, gettext("Not connected."))

    def test_the_last_way_in_stays_and_the_card_says_why(self):
        from allauth.socialaccount.models import SocialAccount

        self.user.email = ""
        self.user.set_unusable_password()
        self.user.save(update_fields=["email", "password"])
        EmailAddress.objects.filter(user=self.user).delete()
        self.client.force_login(self.user)
        account = SocialAccount.objects.create(user=self.user, provider="strava", uid="777")
        page = self.client.get(reverse("account_profile"))
        why = gettext(
            "This is your only way to sign in: to disconnect it, first add an email address and a password above."
        )
        self.assertContains(page, why)  # in words on the page, not a tooltip a phone never shows
        self.assertNotContains(page, reverse("account_signin_disconnect"))
        resp = self.client.post(reverse("account_signin_disconnect"), {"account": account.pk}, follow=True)
        self.assertTrue(SocialAccount.objects.filter(pk=account.pk).exists())
        self.assertTrue([m for m in resp.context["messages"] if m.level_tag == "error"])

    def test_another_member_s_account_is_not_disconnected(self):
        from allauth.socialaccount.models import SocialAccount

        theirs = SocialAccount.objects.create(user=make_user(username="someone"), provider="strava", uid="9")
        resp = self.client.post(reverse("account_signin_disconnect"), {"account": theirs.pk}, follow=True)
        self.assertTrue(SocialAccount.objects.filter(pk=theirs.pk).exists())
        self.assertTrue([m for m in resp.context["messages"] if m.level_tag == "error"])

    def test_disconnecting_takes_a_post(self):
        self.assertEqual(self.client.get(reverse("account_signin_disconnect")).status_code, 405)

    def test_account_with_a_password_is_offered_the_change_page(self):
        resp = self.client.get(reverse("account_profile"))
        self.assertContains(resp, reverse("account_change_password"))

    def test_account_without_a_password_is_offered_the_set_page(self):
        self.user.set_unusable_password()
        self.user.save(update_fields=["password"])
        # Changing the password rotates the session auth hash, so sign back in before asking
        # for the page (a real social-only member is signed in through their provider).
        self.client.force_login(self.user)
        resp = self.client.get(reverse("account_profile"))
        self.assertContains(resp, reverse("account_set_password"))

    def _assert_links(self, resp, url, label):
        self.assertRegex(resp.content.decode(), rf'href="{re.escape(url)}"[^>]*>\s*{re.escape(label)}\s*</a>')

    def test_account_without_an_email_is_asked_to_add_one_first(self):
        self.user.email = ""
        self.user.save(update_fields=["email"])
        EmailAddress.objects.filter(user=self.user).delete()
        resp = self.client.get(reverse("account_profile"))
        self._assert_links(resp, reverse("account_email"), gettext("Add email"))
        self.assertNotContains(resp, gettext("Change email"))

    def test_account_with_an_address_is_offered_to_change_it(self):
        resp = self.client.get(reverse("account_profile"))
        self._assert_links(resp, reverse("account_email"), gettext("Change email"))
        self.assertNotContains(resp, gettext("Add email"))

    def test_two_accounts_of_one_provider_each_have_a_line_with_its_own_button(self):
        # someone else's Strava beside one's own: told apart before one is taken back (the review of #592)
        from allauth.socialaccount.models import SocialAccount

        mine = SocialAccount.objects.create(
            user=self.user, provider="github", uid="1", extra_data={"login": "anna-own"}
        )
        theirs = SocialAccount.objects.create(
            user=self.user, provider="github", uid="2", extra_data={"login": "someone-else"}
        )
        page = self.client.get(reverse("account_profile")).content.decode()
        row = page[page.index('id="service-github"') :]
        spots = [row.index(x) for x in ("anna-own", f'value="{mine.pk}"', "someone-else", f'value="{theirs.pk}"')]
        self.assertEqual(spots, sorted(spots))  # each name, then its own button, then the next

    @override_settings(
        SOCIALACCOUNT_PROVIDERS={
            **settings.SOCIALACCOUNT_PROVIDERS,
            "strava": {**settings.SOCIALACCOUNT_PROVIDERS["strava"], "APP": {"client_id": "1", "secret": "s"}},
        }
    )
    def test_the_card_s_words_of_state_come_in_the_readable_colours(self):
        # the plain success and warning colours read under 4.5:1 on the light skins' white (the interface's rule 11):
        # "Connected:" and, for a Strava sign-in without the rides' grant, the line saying they are not sent
        from allauth.socialaccount.models import SocialAccount

        SocialAccount.objects.create(user=self.user, provider="strava", uid="1", extra_data={"id": 1})
        page = self.client.get(reverse("account_profile")).content.decode()
        start = page.index('id="services"')
        card = page[start : page.index("</details>", start)]
        self.assertIn("text-success-emphasis", card)
        self.assertIn("text-warning-emphasis", card)
        self.assertNotRegex(card, r'class="[^"]*\btext-(success|warning)"')

    def test_the_password_sits_beside_the_address_in_the_main_block(self):
        # the maintainer, 2026-12-05: the address and the password are changed in one place, the profile's own block
        page = self.client.get(reverse("account_profile")).content.decode()
        card = page.index('id="services"')
        for url in (reverse("account_email"), reverse("account_change_password")):
            self.assertLess(page.index(f'href="{url}"'), card, url)
        self.assertNotIn(gettext("Email and password"), page)


class LinkedAccountTests(TestCase):
    """Whose a linked sign-in account is, as the card and the message after connecting name it (2026-12-03)."""

    def _account(self, provider, **extra):
        from allauth.socialaccount.models import SocialAccount

        member = make_user(username=f"linked_{provider}")
        return SocialAccount(user=member, provider=provider, uid="5", extra_data=extra)

    def test_a_strava_athlete_is_named_and_linked(self):
        from accounts.adapters import linked_account

        shown = linked_account(self._account("strava", id=5, firstname="Other", lastname="Rider"))
        self.assertEqual((shown["label"], shown["url"]), ("Other Rider", "https://www.strava.com/athletes/5"))

    def test_an_athlete_strava_gave_no_name_is_still_told_apart_by_its_page(self):
        from accounts.adapters import linked_account

        shown = linked_account(self._account("strava", id=5))
        self.assertEqual((shown["label"], shown["url"]), ("Strava", "https://www.strava.com/athletes/5"))

    def test_a_page_address_that_is_no_web_page_is_not_linked(self):
        from accounts.adapters import linked_account

        shown = linked_account(self._account("github", login="other", html_url="javascript:alert(1)"))
        self.assertEqual((shown["label"], shown["url"]), ("other", ""))

    def test_google_and_github_keep_allauth_s_own_word(self):
        from accounts.adapters import linked_account

        google = linked_account(self._account("google", email="other@example.com", name="Other Rider"))
        github = linked_account(self._account("github", login="other", name="Other Rider"))
        self.assertEqual((google["label"], github["label"]), ("other@example.com", "other"))

    def test_the_message_after_connecting_names_the_account_and_the_way_back(self):
        from types import SimpleNamespace

        from django.template.loader import render_to_string

        account = self._account("strava", id=5, firstname="O'Brien", lastname="Rider")
        said = render_to_string(
            "socialaccount/messages/account_connected.txt", {"sociallogin": SimpleNamespace(account=account)}
        ).strip()
        self.assertEqual(
            said,
            gettext(
                "%(service)s is connected: %(name)s. If this is not your account, disconnect it and sign out of "
                "%(service)s before connecting again."
            )
            % {"service": "Strava", "name": "O'Brien Rider"},  # plain text: the page escapes a message itself
        )

    def test_the_message_is_in_the_language_of_the_page_it_is_read_on(self):
        # written on Strava's way back, an address with no language: the page it returns to names one
        from types import SimpleNamespace

        from django.contrib.messages import get_messages
        from django.contrib.messages.storage.fallback import FallbackStorage
        from django.utils import translation

        request = RequestFactory().get("/accounts/strava/login/callback/")
        request.session = {}
        request._messages = FallbackStorage(request)
        account = self._account("strava", id=5, firstname="Other", lastname="Rider")
        sociallogin = SimpleNamespace(account=account, state={"next": "/kk/accounts/profile/#services"})
        with translation.override("ru"):
            AccountAdapter(request).add_message(
                request, 20, "socialaccount/messages/account_connected.txt", {"sociallogin": sociallogin}
            )
        with translation.override("kk"):
            expected = gettext(
                "%(service)s is connected: %(name)s. If this is not your account, disconnect it and sign out of "
                "%(service)s before connecting again."
            ) % {"service": "Strava", "name": "Other Rider"}
        self.assertEqual([str(m) for m in get_messages(request)], [expected])


class DisconnectLockoutGuardTests(TestCase):
    """Unlinking the last provider must never leave a member unable to sign in (issue #237).

    allauth's own check only asks whether a usable password exists. Sign-in here is by email
    address, so an account that set a password but never added an address would still be locked
    out; ``SocialAccountAdapter.validate_disconnect`` closes that gap.
    """

    def _accounts_for(self, user):
        from allauth.socialaccount.models import SocialAccount

        return SocialAccount.objects.filter(user=user)

    def _connect(self, user, provider, uid="1"):
        from allauth.socialaccount.models import SocialAccount

        return SocialAccount.objects.create(user=user, provider=provider, uid=uid)

    def _validate(self, user, account):
        SocialAccountAdapter().validate_disconnect(account, self._accounts_for(user))

    def test_password_and_email_allow_unlinking_the_last_provider(self):
        user = make_user(username="dc_full")
        account = self._connect(user, "strava")
        self._validate(user, account)  # must not raise

    def test_another_provider_allows_unlinking(self):
        user = make_user(username="dc_two")
        user.set_unusable_password()
        user.save(update_fields=["password"])
        account = self._connect(user, "strava")
        self._connect(user, "google", uid="2")
        self._validate(user, account)  # must not raise

    def test_password_without_an_email_is_refused(self):
        # The gap allauth misses: a password is useless when sign-in is by email and there is none.
        user = make_user(username="dc_no_email")
        user.email = ""
        user.save(update_fields=["email"])
        EmailAddress.objects.filter(user=user).delete()
        account = self._connect(user, "strava")
        with self.assertRaises(ValidationError):
            self._validate(user, account)

    def test_no_password_at_all_is_refused(self):
        user = make_user(username="dc_no_pw")
        user.set_unusable_password()
        user.save(update_fields=["password"])
        account = self._connect(user, "strava")
        with self.assertRaises(ValidationError):
            self._validate(user, account)


class CanSignInWithPasswordTests(TestCase):
    def test_requires_both_an_email_and_a_password(self):
        user = make_user(username="both")
        self.assertTrue(user.can_sign_in_with_password())

    def test_password_without_email_is_not_enough(self):
        user = make_user(username="pw_only")
        user.email = ""
        user.save(update_fields=["email"])
        EmailAddress.objects.filter(user=user).delete()
        self.assertFalse(user.can_sign_in_with_password())

    def test_email_without_password_is_not_enough(self):
        user = make_user(username="email_only")
        user.set_unusable_password()
        user.save(update_fields=["password"])
        self.assertFalse(user.can_sign_in_with_password())

    def test_an_allauth_email_record_counts_as_an_address(self):
        user = make_user(username="allauth_email")
        user.email = ""
        user.save(update_fields=["email"])
        EmailAddress.objects.create(user=user, email="kept@example.com", verified=False, primary=True)
        self.assertTrue(user.can_sign_in_with_password())


class HasEmailAddressTests(TestCase):
    def test_user_row_address_counts(self):
        user = make_user(username="row_email")
        EmailAddress.objects.filter(user=user).delete()
        self.assertTrue(user.has_email_address())

    def test_allauth_record_counts_when_the_row_is_blank(self):
        user = make_user(username="record_email")
        user.email = ""
        user.save(update_fields=["email"])
        EmailAddress.objects.create(user=user, email="rec@example.com", verified=False, primary=True)
        self.assertTrue(user.has_email_address())

    def test_no_address_anywhere(self):
        user = make_user(username="no_addr")
        user.email = ""
        user.save(update_fields=["email"])
        EmailAddress.objects.filter(user=user).delete()
        self.assertFalse(user.has_email_address())


class SigninProvidersListTests(TestCase):
    """The card's provider list follows settings, so enabling one does not need a code change."""

    def test_lists_every_configured_provider_in_settings_order(self):
        self.assertEqual([pid for pid, _ in signin_providers()], list(settings.SOCIALACCOUNT_PROVIDERS))

    def test_uses_the_display_name_from_allauth(self):
        names = dict(signin_providers())
        self.assertEqual(names["github"], "GitHub")
        self.assertEqual(names["strava"], "Strava")

    @override_settings(SOCIALACCOUNT_PROVIDERS={"strava": {}, "made_up": {}})
    def test_an_unknown_provider_still_gets_a_readable_name(self):
        self.assertEqual(dict(signin_providers())["made_up"], "Made_up")


class MailCooldownTests(TestCase):
    """How long a reader waits before the site will send anything on their behalf again.

    One timestamp governs every outgoing mail -- the confirmation to their own inbox, a message to
    the owners, a role request -- and the wait is a minute. Ten minutes was long enough to strand
    somebody who cannot use the site until the confirmation arrives.
    """

    def setUp(self):
        self.user = make_user("cooldown_user", role=User.Role.PARTICIPANT)
        self.client.force_login(self.user)

    def _stamp(self, seconds_ago):
        User.objects.filter(pk=self.user.pk).update(
            last_mail_action_at=timezone.now() - datetime.timedelta(seconds=seconds_ago)
        )

    def test_a_confirmation_can_be_asked_for_again_after_a_minute(self):
        self._stamp(61)
        with patch.object(EmailAddress, "send_confirmation") as mock_send:
            self.client.post(reverse("account_resend_confirmation"))
        mock_send.assert_called_once()

    def test_a_confirmation_asked_for_twice_inside_the_minute_goes_out_once(self):
        self._stamp(30)
        with patch.object(EmailAddress, "send_confirmation") as mock_send:
            self.client.post(reverse("account_resend_confirmation"))
        mock_send.assert_not_called()

    def test_the_owners_can_be_written_to_again_after_a_minute(self):
        self._stamp(61)
        self.client.post(reverse("account_contact_owners"), {"subject": "Hello", "message": "Anybody there?"})
        self.assertEqual(len(mail.outbox), 1)

    def test_the_owners_are_not_written_to_twice_inside_the_minute(self):
        self._stamp(30)
        response = self.client.post(
            reverse("account_contact_owners"), {"subject": "Hello", "message": "Anybody there?"}
        )
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(response.status_code, 200)

    def test_the_button_counts_down_from_a_minute(self):
        self._stamp(20)
        context = self.client.get(reverse("account_profile")).context
        self.assertGreater(context["resend_cooldown_seconds"], 0)
        self.assertLessEqual(context["resend_cooldown_seconds"], 40)
        self.assertEqual(context["contact_cooldown_seconds"], context["resend_cooldown_seconds"])

    def test_no_countdown_before_the_first_mail(self):
        User.objects.filter(pk=self.user.pk).update(last_mail_action_at=None)
        context = self.client.get(reverse("account_profile")).context
        self.assertEqual(context["resend_cooldown_seconds"], 0)
        self.assertEqual(context["contact_cooldown_seconds"], 0)
