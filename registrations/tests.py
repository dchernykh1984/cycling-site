import datetime
import json

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone, translation

from accounts.access import EMAIL_CONFIRMATION_REQUIRED_MESSAGE
from accounts.models import User
from calendar_app.models import Competition
from registrations.models import (
    CompetitionRegistration,
    RegistrationCategory,
    Team,
    check_duplicate,
)
from tests.language_urls import in_language


def make_user(username, role=User.Role.PARTICIPANT, **kwargs):
    return User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="Pass123!",
        role=role,
        **kwargs,
    )


def make_competition(title="Test Race", status=Competition.Status.APPROVED, **kwargs):
    defaults = {
        "title_ru": title,
        # Dated from the day the suite runs. An event with no deadline of its own closes once it
        # has been ridden, so a fixed date would drift into the past and shut every fixture here.
        "date_start": datetime.date.today() + datetime.timedelta(days=30),
        "status": status,
    }
    defaults.update(kwargs)
    return Competition.objects.create(**defaults)


def make_open_competition(**kwargs):
    defaults = {
        "registration_enabled": True,
        "registration_mode": "free",
        "birth_date_mode": "year",
        "status": Competition.Status.APPROVED,
    }
    defaults.update(kwargs)
    return make_competition(**defaults)


def make_category(competition, name="Elite", **kwargs):
    defaults = {"male": True, "female": True}
    defaults.update(kwargs)
    return RegistrationCategory.objects.create(competition=competition, name=name, **defaults)


def make_registration(competition, **kwargs):
    defaults = {
        "first_name": "Test",
        "last_name": "User",
        "birth_date": datetime.date(1990, 1, 1),
        "gender": "M",
    }
    defaults.update(kwargs)
    return CompetitionRegistration.objects.create(competition=competition, **defaults)


class TeamModelTests(TestCase):
    def test_get_or_restore_creates_new(self):
        team = Team.get_or_restore("Rockets")
        self.assertEqual(team.name, "Rockets")
        self.assertFalse(team.is_deleted)

    def test_get_or_restore_returns_existing(self):
        t1 = Team.objects.create(name="Eagles")
        t2 = Team.get_or_restore("Eagles")
        self.assertEqual(t1.pk, t2.pk)

    def test_get_or_restore_case_insensitive(self):
        t1 = Team.objects.create(name="tigers")
        t2 = Team.get_or_restore("Tigers")
        self.assertEqual(t1.pk, t2.pk)

    def test_get_or_restore_restores_deleted(self):
        team = Team.objects.create(name="Wolves", is_deleted=True)
        restored = Team.get_or_restore("Wolves")
        self.assertEqual(team.pk, restored.pk)
        restored.refresh_from_db()
        self.assertFalse(restored.is_deleted)

    def test_autocomplete_excludes_deleted(self):
        Team.objects.create(name="Active Team", is_deleted=False)
        Team.objects.create(name="Deleted Team", is_deleted=True)
        self.client.force_login(make_user("ac_user"))
        response = self.client.get(reverse("registrations:team_autocomplete"))
        data = json.loads(response.content)
        names = [r["name"] for r in data["results"]]
        self.assertIn("Active Team", names)
        self.assertNotIn("Deleted Team", names)

    def test_existing_registration_retains_team_after_soft_delete(self):
        comp = make_competition()
        team = Team.objects.create(name="OldTeam")
        reg = make_registration(comp, team=team)
        team.is_deleted = True
        team.save()
        reg.refresh_from_db()
        self.assertIsNotNone(reg.team)
        self.assertEqual(reg.team.name, "OldTeam")

    def test_city_autocomplete_excludes_pending_competition_cities(self):
        pending_comp = make_competition(title="Pending", status=Competition.Status.PENDING_APPROVAL)
        make_registration(pending_comp, city="SecretCity")
        response = self.client.get(reverse("registrations:city_autocomplete"))
        data = json.loads(response.content)
        cities = [r["name"] for r in data["results"]]
        self.assertNotIn("SecretCity", cities)

    def test_city_autocomplete_excludes_hidden_competition_cities(self):
        hidden_comp = make_competition(title="Hidden", is_hidden=True)
        make_registration(hidden_comp, city="HiddenCity")
        response = self.client.get(reverse("registrations:city_autocomplete"))
        data = json.loads(response.content)
        cities = [r["name"] for r in data["results"]]
        self.assertNotIn("HiddenCity", cities)

    def test_city_autocomplete_includes_approved_competition_cities(self):
        approved_comp = make_competition(title="Approved Race")
        make_registration(approved_comp, city="PublicCity")
        response = self.client.get(reverse("registrations:city_autocomplete"))
        data = json.loads(response.content)
        cities = [r["name"] for r in data["results"]]
        self.assertIn("PublicCity", cities)

    def test_city_autocomplete_excludes_deleted_competition_cities(self):
        deleted_comp = make_competition(title="Deleted Race", is_deleted=True)
        make_registration(deleted_comp, city="DeletedCompCity")
        response = self.client.get(reverse("registrations:city_autocomplete"))
        data = json.loads(response.content)
        cities = [r["name"] for r in data["results"]]
        self.assertNotIn("DeletedCompCity", cities)

    def test_city_autocomplete_excludes_rejected_registration_cities(self):
        comp = make_competition(title="Active Race")
        make_registration(comp, city="RejectedCity", is_rejected=True)
        response = self.client.get(reverse("registrations:city_autocomplete"))
        data = json.loads(response.content)
        cities = [r["name"] for r in data["results"]]
        self.assertNotIn("RejectedCity", cities)

    def test_city_autocomplete_excludes_unapproved_city_when_approval_required(self):
        comp = make_competition(title="Approval Race", require_approval=True)
        make_registration(comp, city="UnapprovedCity", is_approved=False)
        response = self.client.get(reverse("registrations:city_autocomplete"))
        data = json.loads(response.content)
        cities = [r["name"] for r in data["results"]]
        self.assertNotIn("UnapprovedCity", cities)

    def test_city_autocomplete_excludes_unpaid_city_when_payment_required(self):
        comp = make_competition(title="Payment Race", require_payment=True)
        make_registration(comp, city="UnpaidCity", is_paid=False)
        response = self.client.get(reverse("registrations:city_autocomplete"))
        data = json.loads(response.content)
        cities = [r["name"] for r in data["results"]]
        self.assertNotIn("UnpaidCity", cities)

    def test_city_autocomplete_includes_approved_paid_city(self):
        comp = make_competition(title="Full Race", require_approval=True, require_payment=True)
        make_registration(comp, city="ApprovedPaidCity", is_approved=True, is_paid=True)
        response = self.client.get(reverse("registrations:city_autocomplete"))
        data = json.loads(response.content)
        cities = [r["name"] for r in data["results"]]
        self.assertIn("ApprovedPaidCity", cities)


class RegistrationCategoryMatchesTests(TestCase):
    def setUp(self):
        self.comp = make_competition()

    def test_matches_male_only_category(self):
        cat = make_category(self.comp, male=True, female=False)
        bd = datetime.date(1990, 1, 1)
        self.assertTrue(cat.matches("M", bd))
        self.assertFalse(cat.matches("F", bd))

    def test_matches_female_only_category(self):
        cat = make_category(self.comp, male=False, female=True)
        bd = datetime.date(1990, 1, 1)
        self.assertTrue(cat.matches("F", bd))
        self.assertFalse(cat.matches("M", bd))

    def test_matches_birth_date_in_range(self):
        cat = make_category(
            self.comp,
            birth_from=datetime.date(1980, 1, 1),
            birth_to=datetime.date(1999, 12, 31),
        )
        self.assertTrue(cat.matches("M", datetime.date(1990, 6, 15)))
        self.assertFalse(cat.matches("M", datetime.date(2000, 1, 1)))
        self.assertFalse(cat.matches("M", datetime.date(1979, 12, 31)))

    def test_matches_null_bounds_always_true(self):
        cat = make_category(self.comp, birth_from=None, birth_to=None)
        self.assertTrue(cat.matches("M", datetime.date(1950, 1, 1)))
        self.assertTrue(cat.matches("F", datetime.date(2005, 1, 1)))

    def test_matches_null_from_open_below(self):
        cat = make_category(self.comp, birth_from=None, birth_to=datetime.date(1999, 12, 31))
        self.assertTrue(cat.matches("M", datetime.date(1950, 1, 1)))
        self.assertFalse(cat.matches("M", datetime.date(2000, 6, 1)))

    def test_matches_boundaries_are_inclusive(self):
        # A "2020-2025" year category (birth_from = Jan 1 2020, birth_to = Dec 31 2025) must accept
        # both ends inclusively: a 2020-born and a 2025-born are eligible, 2019/2026 are not.
        cat = make_category(
            self.comp,
            birth_from=datetime.date(2020, 1, 1),
            birth_to=datetime.date(2025, 12, 31),
        )
        self.assertTrue(cat.matches("F", datetime.date(2020, 1, 1)))  # lower boundary
        self.assertTrue(cat.matches("F", datetime.date(2025, 12, 31)))  # upper boundary
        self.assertTrue(cat.matches("F", datetime.date(2025, 6, 15)))
        self.assertFalse(cat.matches("F", datetime.date(2019, 12, 31)))
        self.assertFalse(cat.matches("F", datetime.date(2026, 1, 1)))


class CheckDuplicateTests(TestCase):
    def setUp(self):
        self.user = make_user("dupuser")
        self.comp = make_competition(registration_mode="self_only")

    def test_self_only_no_duplicate_initially(self):
        self.assertFalse(check_duplicate(self.comp, self.user, "A", "B", datetime.date(1990, 1, 1)))

    def test_self_only_duplicate_by_user(self):
        make_registration(self.comp, user=self.user)
        self.assertTrue(check_duplicate(self.comp, self.user, "A", "B", datetime.date(1990, 1, 1)))

    def test_self_only_ignores_allow_multiple_registrations(self):
        # allow_multiple_registrations has no effect in self_only mode
        self.comp.allow_multiple_registrations = True
        self.comp.save()
        make_registration(self.comp, user=self.user)
        self.assertTrue(check_duplicate(self.comp, self.user, "A", "B", datetime.date(1990, 1, 1)))

    def test_free_duplicate_by_name_and_year(self):
        self.comp.registration_mode = "free"
        self.comp.save()
        make_registration(self.comp, first_name="Ivan", last_name="Petrov", birth_date=datetime.date(1990, 6, 1))
        self.assertTrue(check_duplicate(self.comp, None, "Ivan", "Petrov", datetime.date(1990, 3, 15)))

    def test_free_no_duplicate_different_year(self):
        self.comp.registration_mode = "free"
        self.comp.save()
        make_registration(self.comp, first_name="Ivan", last_name="Petrov", birth_date=datetime.date(1990, 6, 1))
        self.assertFalse(check_duplicate(self.comp, None, "Ivan", "Petrov", datetime.date(1991, 3, 15)))

    def test_free_name_check_is_case_insensitive(self):
        self.comp.registration_mode = "free"
        self.comp.save()
        make_registration(self.comp, first_name="ivan", last_name="petrov", birth_date=datetime.date(1990, 1, 1))
        self.assertTrue(check_duplicate(self.comp, None, "IVAN", "PETROV", datetime.date(1990, 5, 5)))


class RegisterForCompetitionViewTests(TestCase):
    def setUp(self):
        self.user = make_user("reguser", gender="M", birth_date=datetime.date(1990, 1, 1))
        self.comp = make_open_competition()
        self.url = reverse("registrations:register", args=[self.comp.pk])

    def test_get_shows_form(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)

    def test_birth_date_prefilled_as_typed_under_ru_locale(self):
        # A date-mode competition pre-fills the user's birth_date as the field takes it typed: DD.MM.YYYY in every
        # language (cycling_site/typed_date.py), the calendar beside it opening on it.
        import re

        comp = make_open_competition(birth_date_mode="date")
        make_category(comp)
        self.client.force_login(self.user)  # self.user.birth_date == 1990-01-01
        resp = self.client.get(
            in_language(reverse("registrations:register", args=[comp.pk]), "ru"), HTTP_ACCEPT_LANGUAGE="ru"
        )
        m = re.search(r'name="birth_date"[^>]*value="([^"]*)"', resp.content.decode())
        self.assertEqual(m.group(1), "01.01.1990")

    def test_team_and_city_prefilled_from_profile(self):
        import re

        self.user.team = "UBT"
        self.user.city = "Almaty"
        self.user.save()
        make_category(self.comp)
        self.client.force_login(self.user)
        html = self.client.get(self.url).content.decode()
        city = re.search(r'name="city"[^>]*value="([^"]*)"', html)
        team = re.search(r'name="team_name"[^>]*value="([^"]*)"', html)
        self.assertEqual(city.group(1), "Almaty")
        self.assertEqual(team.group(1), "UBT")

    def test_anonymous_redirected(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)

    def test_guest_redirected_to_profile(self):
        guest = make_user("guest_reg", role=User.Role.GUEST)
        self.client.force_login(guest)
        response = self.client.get(self.url)
        self.assertRedirects(response, reverse("account_profile"))

    def test_unverified_signup_user_redirected_to_profile_when_registering(self):
        from allauth.account.models import EmailAddress

        signup_email = "unverified-registration@example.com"
        self.client.post(
            reverse("account_signup"),
            {"email": signup_email, "password1": "SuperPass123!", "password2": "SuperPass123!", "privacy": "on"},
        )
        user = User.objects.get(email=signup_email)
        self.assertEqual(user.role, User.Role.GUEST)
        self.assertFalse(EmailAddress.objects.filter(user=user, verified=True).exists())

        response = self.client.get(self.url, follow=True)
        self.assertRedirects(response, reverse("account_profile"))
        self.assertContains(response, EMAIL_CONFIRMATION_REQUIRED_MESSAGE)

        category = make_category(self.comp)
        response = self.client.post(
            self.url,
            {
                "first_name": "Unverified",
                "last_name": "Rider",
                "gender": "M",
                "birth_year": 1990,
                "category": category.pk,
            },
            follow=True,
        )
        self.assertRedirects(response, reverse("account_profile"))
        self.assertContains(response, EMAIL_CONFIRMATION_REQUIRED_MESSAGE)
        self.assertFalse(CompetitionRegistration.objects.filter(competition=self.comp, user=user).exists())

    def test_registration_closed_when_disabled(self):
        self.comp.registration_enabled = False
        self.comp.save()
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["registration_closed"])

    def test_registration_closed_after_deadline(self):
        # A deadline earlier today (time already passed) closes registration.
        self.comp.registration_deadline = timezone.now() - datetime.timedelta(hours=1)
        self.comp.save()
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertTrue(response.context["registration_closed"])

    def test_registration_open_when_deadline_later_today(self):
        # A deadline later today (time not yet passed) keeps registration open.
        self.comp.registration_deadline = timezone.now() + datetime.timedelta(hours=1)
        self.comp.save()
        make_category(self.comp)
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertNotIn("registration_closed", response.context)
        self.assertIn("form", response.context)

    def test_post_creates_registration(self):
        self.client.force_login(self.user)
        cat = make_category(self.comp)
        response = self.client.post(
            self.url,
            {
                "first_name": "Denis",
                "last_name": "Test",
                "gender": "M",
                "birth_year": 1990,
                "category": cat.pk,
            },
        )
        self.assertEqual(response.status_code, 302)
        reg = CompetitionRegistration.objects.get(competition=self.comp, first_name="Denis", last_name="Test")
        self.assertEqual(reg.user, self.user)

    def test_self_only_requires_profile_complete(self):
        user_incomplete = make_user("incomplete")
        comp = make_open_competition(registration_mode="self_only")
        self.client.force_login(user_incomplete)
        response = self.client.post(
            reverse("registrations:register", args=[comp.pk]),
            {
                "birth_year": 1990,
            },
        )
        self.assertEqual(response.status_code, 403)

    def test_auto_approved_when_approval_not_required(self):
        self.client.force_login(self.user)
        cat = make_category(self.comp)
        self.client.post(
            self.url, {"first_name": "Denis", "last_name": "T", "gender": "M", "birth_year": 1990, "category": cat.pk}
        )
        reg = CompetitionRegistration.objects.get(competition=self.comp)
        self.assertTrue(reg.is_approved)

    def test_not_auto_approved_when_approval_required(self):
        comp = make_open_competition(require_approval=True)
        self.client.force_login(self.user)
        cat = make_category(comp)
        self.client.post(
            reverse("registrations:register", args=[comp.pk]),
            {"first_name": "Denis", "last_name": "T", "gender": "M", "birth_year": 1990, "category": cat.pk},
        )
        reg = CompetitionRegistration.objects.get(competition=comp)
        self.assertFalse(reg.is_approved)

    def test_auto_paid_when_payment_not_required(self):
        self.client.force_login(self.user)
        cat = make_category(self.comp)
        self.client.post(
            self.url, {"first_name": "Denis", "last_name": "T", "gender": "M", "birth_year": 1990, "category": cat.pk}
        )
        reg = CompetitionRegistration.objects.get(competition=self.comp)
        self.assertTrue(reg.is_paid)

    def test_not_auto_paid_when_payment_required(self):
        comp = make_open_competition(require_payment=True)
        self.client.force_login(self.user)
        cat = make_category(comp)
        self.client.post(
            reverse("registrations:register", args=[comp.pk]),
            {"first_name": "Denis", "last_name": "T", "gender": "M", "birth_year": 1990, "category": cat.pk},
        )
        reg = CompetitionRegistration.objects.get(competition=comp)
        self.assertFalse(reg.is_paid)

    def test_duplicate_registration_rejected(self):
        self.client.force_login(self.user)
        cat = make_category(self.comp)
        self.client.post(
            self.url,
            {
                "first_name": "Denis",
                "last_name": "Test",
                "gender": "M",
                "birth_year": 1990,
                "category": cat.pk,
            },
        )
        response = self.client.post(
            self.url,
            {
                "first_name": "Denis",
                "last_name": "Test",
                "gender": "M",
                "birth_year": 1990,
                "category": cat.pk,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(CompetitionRegistration.objects.filter(competition=self.comp).count(), 1)

    def test_pending_competition_register_returns_404(self):
        pending_comp = make_open_competition(status=Competition.Status.PENDING_APPROVAL)
        url = reverse("registrations:register", args=[pending_comp.pk])
        self.client.force_login(self.user)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)

    def test_registration_rejected_when_limit_already_reached(self):
        comp = make_open_competition(max_participants=1)
        make_registration(comp)
        url = reverse("registrations:register", args=[comp.pk])
        self.client.force_login(self.user)
        response = self.client.post(
            url,
            {"first_name": "New", "last_name": "Person", "gender": "M", "birth_year": 1990},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(CompetitionRegistration.objects.filter(competition=comp).count(), 1)


class RefusedEntryPageTests(TestCase):
    """An entry refused after the form was filled in shows the page again whole: the category filter
    still has the event's categories, and a relay team keeps the members typed in."""

    def setUp(self):
        self.user = make_user("refused", gender="M", birth_date=datetime.date(1990, 1, 1))
        self.client.force_login(self.user)

    def test_the_last_place_taken_while_the_form_was_open_is_said_in_words(self):
        comp = make_open_competition(max_participants=1)
        make_registration(comp, category=make_category(comp))
        data = {"first_name": "Denis", "last_name": "Test", "gender": "M", "birth_year": 1990}
        response = self.client.post(reverse("registrations:register", args=[comp.pk]), data)
        expected = translation.gettext("Registration is closed: all places are taken (%(n)s).") % {"n": 1}
        self.assertContains(response, expected, status_code=403)

    def test_an_event_whose_every_category_is_full_is_closed(self):
        # its form was offered still, with an empty category menu and not a word (audit, 2026-12-24)
        for mode in Competition.RegistrationMode.values:
            with self.subTest(mode=mode):
                comp = make_open_competition(registration_mode=mode)
                men, women = make_category(comp, max_participants=1), make_category(comp, "Women", max_participants=2)
                register = reverse("registrations:register", args=[comp.pk])
                day = f"date_from={comp.date_start}&date_to={comp.date_start}"
                pages = (reverse("competition_detail", args=[comp.pk]), f"{reverse('calendar_list')}?{day}")
                make_registration(comp, category=men)
                make_registration(comp, category=women)
                for page in pages:
                    self.assertContains(self.client.get(page), register)
                make_registration(comp, category=women, first_name="Second")
                for page in pages:
                    self.assertNotContains(self.client.get(page), register)
                expected = translation.gettext("Registration is closed: all places are taken (%(n)s).") % {"n": 3}
                self.assertContains(self.client.get(register), expected)
                self.assertContains(self.client.get(pages[0]), expected)  # and where a reader stands (review)

    def test_a_closed_event_tells_its_rider_of_their_own_entry_still(self):
        # (review) with its last place taken it said that alone, and nothing of the reader's own place
        full = make_open_competition()
        over = make_open_competition(registration_deadline=timezone.now() - datetime.timedelta(hours=1))
        for comp, category in ((full, make_category(full, max_participants=1)), (over, make_category(over))):
            url = reverse("competition_detail", args=[comp.pk])
            entry = make_registration(comp, user=self.user, category=category)
            page = self.client.get(url)
            self.assertContains(page, translation.gettext("You are registered"))
            self.assertContains(page, translation.gettext("Registration is closed.").removesuffix("."))
            self.assertNotContains(page, reverse("registrations:register", args=[comp.pk]))
            CompetitionRegistration.objects.filter(pk=entry.pk).update(is_rejected=True)
            self.assertContains(self.client.get(url), translation.gettext("Rejected"))

    def test_the_page_of_an_event_without_categories_says_so(self):
        comp = make_open_competition()
        page = self.client.get(reverse("competition_detail", args=[comp.pk]))
        self.assertContains(page, translation.gettext("Registration is closed: the event has no categories."))

    def test_a_refused_entry_keeps_the_category_filter(self):
        comp = make_open_competition()
        cat = make_category(comp, name="Masters")
        url = reverse("registrations:register", args=[comp.pk])
        data = {"first_name": "Denis", "last_name": "Test", "gender": "M", "birth_year": 1990, "category": cat.pk}
        self.client.post(url, data)
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual([c["name"] for c in json.loads(response.context["all_categories_json"])], ["Masters"])
        self.assertContains(response, f'const allCategories = [{{"id": {cat.pk}')

    def test_a_category_name_cannot_close_the_pages_script(self):
        comp = make_open_competition()
        make_category(comp, name="</script><script>window.x=1</script>")
        response = self.client.get(reverse("registrations:register", args=[comp.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "</script><script>window.x=1")
        self.assertEqual(
            [c["name"] for c in json.loads(response.context["all_categories_json"])],
            ["</script><script>window.x=1</script>"],
        )

    def test_a_refused_entry_leaves_the_teams_as_they_were(self):
        comp = make_open_competition()
        women_only = make_category(comp, male=False)
        gone = Team.objects.create(name="Gone", is_deleted=True)
        url = reverse("registrations:register", args=[comp.pk])
        data = {
            "first_name": "Denis",
            "last_name": "Test",
            "gender": "M",
            "birth_year": 1990,
            "category": women_only.pk,
        }
        for team in ("Brand New", "Gone"):
            self.assertEqual(self.client.post(url, {**data, "team_name": team}).status_code, 200)
        self.assertFalse(Team.objects.filter(name="Brand New").exists())
        gone.refresh_from_db()
        self.assertTrue(gone.is_deleted)

    def test_a_refused_relay_entry_keeps_the_team_typed_in(self):
        comp = make_relay_competition()
        women_only = make_category(comp, male=False)
        url = reverse("registrations:register", args=[comp.pk])
        response = self.client.post(
            url,
            {
                "participant_name": ["Ivanov Ivan", "Petrov Vasya"],
                "gender": "M",
                "birth_year": 1990,
                "category": women_only.pk,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CompetitionRegistration.objects.exists())
        self.assertContains(response, 'value="Ivanov Ivan"')
        self.assertContains(response, 'value="Petrov Vasya"')


class BirthYearBoundTests(TestCase):
    def test_the_birth_year_goes_up_to_this_year(self):
        """Written as a fixed year, the bound would refuse in the browser everyone born after it."""
        user = make_user("bound", gender="M", birth_date=datetime.date(1990, 1, 1))
        self.client.force_login(user)
        comp = make_open_competition()
        make_category(comp)
        html = self.client.get(reverse("registrations:register", args=[comp.pk])).content.decode()
        self.assertIn(f'min="1900" max="{datetime.date.today().year}"', html)


class RelayBirthYearBoundTests(TestCase):
    def test_a_relay_members_birth_year_goes_up_to_this_year(self):
        """As the single person's field does: a year written into the page would refuse later births."""
        comp = make_relay_competition()
        make_category(comp)
        self.client.force_login(make_user("relay_bound", gender="M", birth_date=datetime.date(1990, 1, 1)))
        html = self.client.get(reverse("registrations:register", args=[comp.pk])).content.decode()
        bound = f'min="1900" max="{datetime.date.today().year}"'
        self.assertEqual(html.count(bound), 2)  # the first member's row, and the row the script adds
        self.assertNotIn('max="2030"', html)


class RefusalLanguageTests(TestCase):
    def test_a_refusal_is_said_in_the_pages_language(self):
        user = make_user("lang_refused", gender="M", birth_date=datetime.date(1990, 1, 1))
        comp = make_open_competition()
        cat = make_category(comp)
        make_registration(comp, first_name="Denis", last_name="Test", birth_date=datetime.date(1990, 1, 1))
        self.client.force_login(user)
        data = {"first_name": "Denis", "last_name": "Test", "gender": "M", "birth_year": 1990, "category": cat.pk}
        for lang in ("ru", "kk", "en"):
            with self.subTest(lang), translation.override(lang):
                response = self.client.post(in_language(reverse("registrations:register", args=[comp.pk]), lang), data)
                said = translation.gettext("A participant with this name and birth year is already registered.")
                self.assertIn(said, response.context["form"].non_field_errors())


class RegistrationStravaFieldTests(TestCase):
    def setUp(self):
        self.user = make_user("stravauser", gender="M", birth_date=datetime.date(1990, 1, 1))

    def _register_url(self, comp):
        return reverse("registrations:register", args=[comp.pk])

    def test_free_mode_label_is_additional_info(self):
        from registrations.forms import RegistrationForm

        comp = make_open_competition(additional_info_mode="free")
        with translation.override("en"):
            form = RegistrationForm(competition=comp)
            self.assertEqual(str(form.fields["additional_info"].label), "Additional info")

    def test_strava_mode_label_is_strava_link(self):
        from registrations.forms import RegistrationForm

        comp = make_open_competition(additional_info_mode="strava")
        with translation.override("en"):
            form = RegistrationForm(competition=comp)
            self.assertEqual(str(form.fields["additional_info"].label), "Strava link")

    def test_none_mode_removes_field(self):
        from registrations.forms import RegistrationForm

        comp = make_open_competition(additional_info_mode="none")
        form = RegistrationForm(competition=comp)
        self.assertNotIn("additional_info", form.fields)

    def test_none_mode_view_hides_additional_info_input(self):
        comp = make_open_competition(additional_info_mode="none")
        self.client.force_login(self.user)
        resp = self.client.get(self._register_url(comp))
        self.assertNotContains(resp, 'name="additional_info"')

    def test_strava_mode_prefills_additional_info_from_profile(self):
        import re

        self.user.strava_link = "https://www.strava.com/athletes/555"
        self.user.save()
        comp = make_open_competition(additional_info_mode="strava")
        make_category(comp)
        self.client.force_login(self.user)
        html = self.client.get(self._register_url(comp)).content.decode()
        m = re.search(r'name="additional_info"[^>]*value="([^"]*)"', html)
        self.assertEqual(m.group(1), "https://www.strava.com/athletes/555")

    def test_strava_mode_without_profile_link_shows_banner(self):
        comp = make_open_competition(additional_info_mode="strava")
        make_category(comp)
        self.client.force_login(self.user)  # no strava_link on profile
        resp = self.client.get(in_language(self._register_url(comp), "en"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(resp, "Your profile has no Strava link")

    def test_strava_mode_with_profile_link_hides_banner(self):
        self.user.strava_link = "https://www.strava.com/athletes/1"
        self.user.save()
        comp = make_open_competition(additional_info_mode="strava")
        self.client.force_login(self.user)
        resp = self.client.get(in_language(self._register_url(comp), "en"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertNotContains(resp, "Your profile has no Strava link")

    def test_strava_mode_renders_strava_label(self):
        comp = make_open_competition(additional_info_mode="strava")
        make_category(comp)
        self.client.force_login(self.user)
        resp = self.client.get(in_language(self._register_url(comp), "en"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(resp, "Strava link")

    def test_edit_form_label_follows_mode(self):
        from registrations.forms import EditRegistrationForm

        strava_comp = make_open_competition(additional_info_mode="strava")
        free_comp = make_open_competition(additional_info_mode="free")
        with translation.override("en"):
            strava_form = EditRegistrationForm(competition=strava_comp)
            free_form = EditRegistrationForm(competition=free_comp)
            self.assertEqual(str(strava_form.fields["additional_info"].label), "Strava link")
            self.assertEqual(str(free_form.fields["additional_info"].label), "Additional info")

    def test_failed_post_rerenders_strava_field_and_banner(self):
        comp = make_open_competition(additional_info_mode="strava")
        make_category(comp)
        self.client.force_login(self.user)  # no strava_link on profile
        # Missing the required last_name makes the form invalid and re-renders the page.
        resp = self.client.post(
            in_language(self._register_url(comp), "en"),
            {"first_name": "A", "gender": "M", "birth_year": "1990"},
            HTTP_ACCEPT_LANGUAGE="en",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Your profile has no Strava link")
        self.assertContains(resp, 'type="url" name="additional_info"')

    def test_strava_label_localized_to_ru(self):
        from django.utils.translation import gettext

        comp = make_open_competition(additional_info_mode="strava")
        make_category(comp)
        self.client.force_login(self.user)
        resp = self.client.get(in_language(self._register_url(comp), "ru"), HTTP_ACCEPT_LANGUAGE="ru")
        with translation.override("ru"):
            expected = gettext("Strava link")
        self.assertNotEqual(expected, "Strava link")  # the ru translation is actually loaded
        self.assertContains(resp, expected)


class BuildParticipantGroupsTests(TestCase):
    def setUp(self):
        self.comp = make_competition(registration_enabled=True)

    def test_groups_by_category_with_bib_numbering(self):
        from registrations.views import build_participant_groups

        cat_a = make_category(self.comp, name="A", bib_from=100, order=1)
        cat_b = make_category(self.comp, name="B", bib_from=1, order=2)
        a1 = make_registration(self.comp, category=cat_a, last_name="A1")
        a2 = make_registration(self.comp, category=cat_a, last_name="A2")
        b1 = make_registration(self.comp, category=cat_b, last_name="B1")
        groups = build_participant_groups([a1, a2, b1], [cat_a, cat_b])
        self.assertEqual([g["category"] for g in groups], [cat_a, cat_b])
        self.assertEqual(groups[0]["rows"], [(100, a1), (101, a2)])
        self.assertEqual(groups[0]["count"], 2)
        self.assertEqual(groups[1]["rows"], [(1, b1)])

    def test_bib_from_defaults_to_one(self):
        from registrations.views import build_participant_groups

        cat = make_category(self.comp, name="C")  # bib_from is None
        reg = make_registration(self.comp, category=cat)
        groups = build_participant_groups([reg], [cat])
        self.assertEqual(groups[0]["rows"], [(1, reg)])

    def test_uncategorized_group_last_numbered_from_one(self):
        from registrations.views import build_participant_groups

        cat = make_category(self.comp, name="A", bib_from=10, order=1)
        cr = make_registration(self.comp, category=cat)
        u1 = make_registration(self.comp, category=None, last_name="U1")
        u2 = make_registration(self.comp, category=None, last_name="U2")
        groups = build_participant_groups([cr, u1, u2], [cat])
        self.assertIsNone(groups[-1]["category"])
        self.assertEqual(groups[-1]["rows"], [(1, u1), (2, u2)])

    def test_empty_categories_omitted(self):
        from registrations.views import build_participant_groups

        cat_a = make_category(self.comp, name="A", order=1)
        cat_b = make_category(self.comp, name="B", order=2)  # no registrations
        reg = make_registration(self.comp, category=cat_a)
        groups = build_participant_groups([reg], [cat_a, cat_b])
        self.assertEqual([g["category"] for g in groups], [cat_a])

    def test_no_registrations_gives_no_groups(self):
        from registrations.views import build_participant_groups

        cat = make_category(self.comp, name="A")
        self.assertEqual(build_participant_groups([], [cat]), [])

    def test_non_counting_rows_get_no_number_and_do_not_shift(self):
        from registrations.views import build_participant_groups

        cat = make_category(self.comp, name="A", bib_from=1)
        r1 = make_registration(self.comp, category=cat, last_name="R1")
        rej = make_registration(self.comp, category=cat, last_name="Rej", is_rejected=True)
        r2 = make_registration(self.comp, category=cat, last_name="R2")
        groups = build_participant_groups([r1, rej, r2], [cat], counts=lambda r: not r.is_rejected)
        self.assertEqual(groups[0]["rows"], [(1, r1), (None, rej), (2, r2)])
        self.assertEqual(groups[0]["count"], 2)

    def test_an_entry_counts_unless_rejected_unapproved_or_unpaid_where_asked(self):
        from registrations.models import counts

        comp = make_competition(require_approval=True, require_payment=True)
        ok = make_registration(comp, is_approved=True, is_paid=True)
        unapproved = make_registration(comp, is_approved=False, is_paid=True)
        unpaid = make_registration(comp, is_approved=True, is_paid=False)
        rejected = make_registration(comp, is_approved=True, is_paid=True, is_rejected=True)
        self.assertTrue(counts(ok, comp))
        self.assertFalse(counts(unapproved, comp))
        self.assertFalse(counts(unpaid, comp))
        self.assertFalse(counts(rejected, comp))


class ParticipantListViewTests(TestCase):
    def setUp(self):
        self.organizer = make_user("org", role=User.Role.ORGANIZER)
        self.comp = make_competition(submitted_by=self.organizer, registration_enabled=True)
        self.url = reverse("registrations:participant_list", args=[self.comp.pk])

    def test_list_renders_category_sections_with_bib_numbers(self):
        cat = make_category(self.comp, name="Elite Men", bib_from=137)
        make_registration(self.comp, category=cat, last_name="Petrov")
        self.client.force_login(self.organizer)
        resp = self.client.get(self.url)
        self.assertContains(resp, "Elite Men")  # section heading
        self.assertContains(resp, ">137<")  # bib number = bib_from
        groups = resp.context["participant_groups"]
        self.assertEqual(groups[0]["rows"][0][0], 137)

    def test_list_shows_total_count_and_limit_near_title(self):
        self.comp.max_participants = 80
        self.comp.save()
        cat = make_category(self.comp, name="A", bib_from=1)
        make_registration(self.comp, category=cat, last_name="One")
        make_registration(self.comp, category=cat, last_name="Two")
        resp = self.client.get(self.url)  # public view
        self.assertContains(resp, "2/80")  # qualified_count / max_participants

    def test_list_shows_uncategorized_section(self):
        make_registration(self.comp, category=None, last_name="NoCat")
        self.client.force_login(self.organizer)
        resp = self.client.get(in_language(self.url, "en"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(resp, "No category")

    def test_public_list_also_grouped(self):
        cat = make_category(self.comp, name="Women", bib_from=50)
        make_registration(self.comp, category=cat, last_name="Ivanova")
        resp = self.client.get(self.url)  # anonymous
        self.assertContains(resp, "Women")
        self.assertContains(resp, ">50<")

    def test_rejected_registration_gets_no_bib_and_does_not_shift(self):
        cat = make_category(self.comp, name="A", bib_from=1)
        make_registration(self.comp, category=cat, last_name="Rejected", is_rejected=True)
        make_registration(self.comp, category=cat, last_name="Racer")
        self.client.force_login(self.organizer)
        rows = self.client.get(self.url).context["participant_groups"][0]["rows"]
        self.assertIsNone(rows[0][0])  # the rejected row has no number
        self.assertEqual(rows[1][0], 1)  # the real racer still starts at bib_from

    def test_info_column_hidden_from_public_when_toggle_off(self):
        self.comp.additional_info_mode = "strava"
        self.comp.show_additional_info_in_list = False
        self.comp.save()
        cat = make_category(self.comp, name="A", bib_from=1)
        make_registration(self.comp, category=cat, additional_info="https://www.strava.com/athletes/7")
        # Public view: the additional-info value is not rendered at all.
        resp = self.client.get(self.url)
        self.assertNotContains(resp, "https://www.strava.com/athletes/7")
        # Manager view: still visible.
        self.client.force_login(self.organizer)
        resp_mgr = self.client.get(self.url)
        self.assertContains(resp_mgr, "https://www.strava.com/athletes/7")

    def test_info_column_shown_to_public_when_toggle_on(self):
        self.comp.additional_info_mode = "strava"
        self.comp.show_additional_info_in_list = True
        self.comp.save()
        cat = make_category(self.comp, name="A", bib_from=1)
        make_registration(self.comp, category=cat, additional_info="https://www.strava.com/athletes/8")
        resp = self.client.get(self.url)  # public
        self.assertContains(resp, "https://www.strava.com/athletes/8")

    def test_uncategorized_section_localized_to_ru(self):
        from django.utils.translation import gettext

        make_registration(self.comp, category=None)
        resp = self.client.get(in_language(self.url, "ru"), HTTP_ACCEPT_LANGUAGE="ru")
        with translation.override("ru"):
            expected = gettext("No category")
        self.assertNotEqual(expected, "No category")  # the ru translation is loaded
        self.assertContains(resp, expected)

    def test_anonymous_can_view_list(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)

    def test_manager_sees_all_registrations(self):
        make_registration(self.comp, is_rejected=True)
        make_registration(self.comp, first_name="Bob")
        self.client.force_login(self.organizer)
        response = self.client.get(self.url)
        self.assertEqual(len(response.context["registrations"]), 2)
        self.assertTrue(response.context["is_manager"])

    def test_public_hides_rejected(self):
        make_registration(self.comp, is_rejected=True)
        make_registration(self.comp, first_name="Visible")
        response = self.client.get(self.url)
        regs = list(response.context["registrations"])
        self.assertEqual(len(regs), 1)
        self.assertEqual(regs[0].first_name, "Visible")

    def test_require_approval_hides_unapproved_in_public(self):
        self.comp.require_approval = True
        self.comp.save()
        make_registration(self.comp, is_approved=True)
        make_registration(self.comp, is_approved=False)
        response = self.client.get(self.url)
        regs = list(response.context["registrations"])
        self.assertEqual(len(regs), 1)
        self.assertTrue(regs[0].is_approved)

    def test_pending_competition_participant_list_returns_404(self):
        pending_comp = make_competition(title="Pending Race", status=Competition.Status.PENDING_APPROVAL)
        url = reverse("registrations:participant_list", args=[pending_comp.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)

    def test_pending_competition_participant_list_accessible_to_manager(self):
        pending_comp = make_competition(
            title="Manager Pending", status=Competition.Status.PENDING_APPROVAL, submitted_by=self.organizer
        )
        url = reverse("registrations:participant_list", args=[pending_comp.pk])
        self.client.force_login(self.organizer)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)


class ManagementActionTests(TestCase):
    def setUp(self):
        self.organizer = make_user("mgr", role=User.Role.ORGANIZER)
        self.other = make_user("other", role=User.Role.PARTICIPANT)
        self.comp = make_competition(submitted_by=self.organizer, registration_mode="free")
        self.reg = make_registration(self.comp)
        self.client.force_login(self.organizer)

    def test_approve_sets_flag(self):
        url = reverse("registrations:approve", args=[self.comp.pk, self.reg.pk])
        self.client.post(url)
        self.reg.refresh_from_db()
        self.assertTrue(self.reg.is_approved)
        self.assertFalse(self.reg.is_rejected)

    def test_reject_sets_flag_and_note(self):
        url = reverse("registrations:reject", args=[self.comp.pk, self.reg.pk])
        self.client.post(url, {"rejection_note": "Missing docs"})
        self.reg.refresh_from_db()
        self.assertTrue(self.reg.is_rejected)
        self.assertFalse(self.reg.is_approved)
        self.assertEqual(self.reg.rejection_note, "Missing docs")

    def test_a_rejection_note_longer_than_the_column_is_refused_with_a_message(self):
        limit = CompetitionRegistration._meta.get_field("rejection_note").max_length
        url = reverse("registrations:reject", args=[self.comp.pk, self.reg.pk])
        response = self.client.post(url, {"rejection_note": "x" * (limit + 1)}, follow=True)
        self.assertEqual(response.status_code, 200)
        self.reg.refresh_from_db()
        self.assertFalse(self.reg.is_rejected)
        self.assertEqual(len(list(response.context["messages"])), 1)

        self.client.post(url, {"rejection_note": " " + "x" * (limit - 1)})
        self.reg.refresh_from_db()
        self.assertTrue(self.reg.is_rejected)
        self.assertEqual(self.reg.rejection_note, " " + "x" * (limit - 1))

    def test_mark_paid_sets_flag(self):
        url = reverse("registrations:mark_paid", args=[self.comp.pk, self.reg.pk])
        self.client.post(url)
        self.reg.refresh_from_db()
        self.assertTrue(self.reg.is_paid)

    def test_an_answer_leads_back_to_the_entry_in_the_list(self):
        row = f"{reverse('registrations:participant_list', args=[self.comp.pk])}#entry-{self.reg.pk}"
        for answer in ("approve", "mark_paid", "reject"):
            with self.subTest(answer=answer):
                response = self.client.post(reverse(f"registrations:{answer}", args=[self.comp.pk, self.reg.pk]))
                self.assertEqual(response.url, row)
        self.assertContains(self.client.get(row), f'id="entry-{self.reg.pk}"')

    def test_delete_removes_registration(self):
        url = reverse("registrations:delete_registration", args=[self.comp.pk, self.reg.pk])
        self.client.post(url)
        self.assertFalse(CompetitionRegistration.objects.filter(pk=self.reg.pk).exists())

    def test_non_manager_cannot_approve(self):
        self.client.force_login(self.other)
        url = reverse("registrations:approve", args=[self.comp.pk, self.reg.pk])
        response = self.client.post(url)
        self.assertEqual(response.status_code, 403)

    def test_manual_add_in_free_mode(self):
        url = reverse("registrations:manual_add", args=[self.comp.pk])
        response = self.client.post(
            url,
            {
                "first_name": "Manual",
                "last_name": "Add",
                "gender": "M",
                "birth_year": 1990,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(CompetitionRegistration.objects.filter(competition=self.comp, first_name="Manual").exists())

    def test_a_manual_entry_fixes_the_registration_mode_as_a_readers_entry_does(self):
        self.comp.registration_mode_locked = False
        self.comp.save(update_fields=["registration_mode_locked"])
        url = reverse("registrations:manual_add", args=[self.comp.pk])
        data = {"first_name": "Manual", "last_name": "Lock", "gender": "M", "birth_year": 1990}
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.comp.refresh_from_db()
        self.assertTrue(self.comp.registration_mode_locked)

    def test_manual_add_blocked_in_self_only_mode(self):
        self.comp.registration_mode = "self_only"
        self.comp.save()
        url = reverse("registrations:manual_add", args=[self.comp.pk])
        response = self.client.post(
            url,
            {
                "first_name": "Manual",
                "last_name": "Add",
                "gender": "M",
                "birth_year": 1990,
            },
        )
        self.assertEqual(response.status_code, 403)


class EditRegistrationViewTests(TestCase):
    def setUp(self):
        self.organizer = make_user("editmgr", role=User.Role.ORGANIZER)
        self.comp_self = make_competition(submitted_by=self.organizer, registration_mode="self_only")
        self.comp_free = make_competition(title="Free Race", submitted_by=self.organizer, registration_mode="free")
        self.reg_self = make_registration(self.comp_self)
        self.reg_free = make_registration(self.comp_free)
        self.client.force_login(self.organizer)

    def test_edit_self_only_keeps_service_fields_only(self):
        url = reverse("registrations:edit_registration", args=[self.comp_self.pk, self.reg_self.pk])
        response = self.client.post(url, {"is_approved": "on", "is_paid": "on"})
        self.assertEqual(response.status_code, 302)
        self.reg_self.refresh_from_db()
        self.assertTrue(self.reg_self.is_approved)
        self.assertTrue(self.reg_self.is_paid)

    def test_edit_free_mode_updates_all_fields(self):
        url = reverse("registrations:edit_registration", args=[self.comp_free.pk, self.reg_free.pk])
        response = self.client.post(
            url,
            {
                "first_name": "Updated",
                "last_name": "Name",
                "birth_date": "1995-05-05",
                "gender": "F",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.reg_free.refresh_from_db()
        self.assertEqual(self.reg_free.first_name, "Updated")
        self.assertEqual(self.reg_free.gender, "F")

    def test_xss_payload_in_relay_fields_is_escaped_on_save(self):
        relay_reg = make_registration(
            self.comp_free,
            participant_names="Rider One<BR>Rider Two",
            participant_birth_years="1990<BR>1995",
            participant_cities="City A<BR>City B",
        )
        url = reverse("registrations:edit_registration", args=[self.comp_free.pk, relay_reg.pk])
        self.client.post(
            url,
            {
                "first_name": "",
                "last_name": "",
                "birth_date": "1990-01-01",
                "gender": "M",
                "participant_names": "<script>alert(1)</script><BR>Rider Two",
                "participant_birth_years": "<img src=x><BR>1995",
                "participant_cities": "<b>City A</b><BR>City B",
            },
        )
        relay_reg.refresh_from_db()
        self.assertNotIn("<script>", relay_reg.participant_names)
        self.assertNotIn("<img", relay_reg.participant_birth_years)
        self.assertNotIn("<b>", relay_reg.participant_cities)

    def test_relay_xss_not_rendered_as_html_in_participant_list(self):
        relay_reg = make_registration(
            self.comp_free,
            participant_names="Rider One<BR>Rider Two",
        )
        url_edit = reverse("registrations:edit_registration", args=[self.comp_free.pk, relay_reg.pk])
        self.client.post(
            url_edit,
            {
                "first_name": "",
                "last_name": "",
                "birth_date": "1990-01-01",
                "gender": "M",
                "participant_names": "<script>xss</script><BR>Rider Two",
            },
        )
        url_list = reverse("registrations:participant_list", args=[self.comp_free.pk])
        resp = self.client.get(url_list)
        self.assertNotIn(b"<script>xss</script>", resp.content)


class ParticipantsAPIViewTests(TestCase):
    def setUp(self):
        self.comp = make_competition(
            registration_enabled=True,
            registration_mode="free",
        )
        self.token = str(self.comp.upload_token)
        self.url = "/api/v1/participants/"

    def test_missing_token_returns_422(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 422)

    def test_invalid_token_returns_401(self):
        response = self.client.get(self.url, {"competition_token": "00000000-0000-0000-0000-000000000000"})
        self.assertEqual(response.status_code, 401)

    def test_valid_token_returns_200(self):
        response = self.client.get(self.url, {"competition_token": self.token})
        self.assertEqual(response.status_code, 200)

    def test_response_structure(self):
        response = self.client.get(self.url, {"competition_token": self.token})
        data = json.loads(response.content)
        self.assertIn("participants", data)
        self.assertIn("categories", data)
        self.assertIn("require_approval", data)
        self.assertIn("require_payment", data)

    def test_rejected_excluded_from_response(self):
        make_registration(self.comp, first_name="Rejected", is_rejected=True)
        make_registration(self.comp, first_name="Valid")
        response = self.client.get(self.url, {"competition_token": self.token})
        data = json.loads(response.content)
        names = [p["first_name"] for p in data["participants"]]
        self.assertNotIn("Rejected", names)
        self.assertIn("Valid", names)

    def test_require_approval_filters_unapproved(self):
        self.comp.require_approval = True
        self.comp.save()
        make_registration(self.comp, first_name="Approved", is_approved=True)
        make_registration(self.comp, first_name="Pending", is_approved=False)
        response = self.client.get(self.url, {"competition_token": self.token})
        data = json.loads(response.content)
        names = [p["first_name"] for p in data["participants"]]
        self.assertIn("Approved", names)
        self.assertNotIn("Pending", names)

    def test_require_payment_filters_unpaid(self):
        self.comp.require_payment = True
        self.comp.save()
        make_registration(self.comp, first_name="Paid", is_paid=True)
        make_registration(self.comp, first_name="Unpaid", is_paid=False)
        response = self.client.get(self.url, {"competition_token": self.token})
        data = json.loads(response.content)
        names = [p["first_name"] for p in data["participants"]]
        self.assertIn("Paid", names)
        self.assertNotIn("Unpaid", names)

    def test_category_id_in_participant_json(self):
        cat = make_category(self.comp)
        make_registration(self.comp, category=cat)
        response = self.client.get(self.url, {"competition_token": self.token})
        data = json.loads(response.content)
        self.assertIn("category_id", data["participants"][0])

    def test_soft_deleted_category_included_if_referenced(self):
        cat = make_category(self.comp)
        make_registration(self.comp, category=cat)
        cat.is_deleted = True
        cat.save()
        response = self.client.get(self.url, {"competition_token": self.token})
        data = json.loads(response.content)
        category_ids = [c["id"] for c in data["categories"]]
        self.assertIn(cat.pk, category_ids)

    def test_non_approved_competition_returns_401(self):
        comp = make_competition(
            title="Pending",
            status=Competition.Status.PENDING_APPROVAL,
            registration_enabled=True,
        )
        response = self.client.get(self.url, {"competition_token": str(comp.upload_token)})
        self.assertEqual(response.status_code, 401)


class ExportCSVViewTests(TestCase):
    def setUp(self):
        self.organizer = make_user("csvmgr", role=User.Role.ORGANIZER)
        self.comp = make_competition(submitted_by=self.organizer)
        make_registration(self.comp)

    def test_csv_returns_correct_content_type(self):
        self.client.force_login(self.organizer)
        url = reverse("registrations:export_csv", args=[self.comp.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])

    def test_non_manager_gets_403(self):
        other = make_user("csvother")
        self.client.force_login(other)
        url = reverse("registrations:export_csv", args=[self.comp.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 403)

    def test_the_registration_time_is_written_at_the_events_place(self):
        import csv
        import io

        from locations.models import Location

        # A place in Almaty: UTC+5, so an entry made at 20:30 UTC was made at 01:30 the next day there.
        country = Location.add_root(name_ru="KZ", name_en="KZ")
        venue = country.add_child(name_ru="Start", name_en="Start", lat="43.238949", lng="76.889709")
        self.comp.location = venue
        self.comp.save(update_fields=["location"])
        reg = self.comp.registrations.get()
        reg.registered_at = datetime.datetime(2026, 10, 1, 20, 30, tzinfo=datetime.UTC)
        reg.save(update_fields=["registered_at"])
        self.client.force_login(self.organizer)
        response = self.client.get(reverse("registrations:export_csv", args=[self.comp.pk]))
        rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
        self.assertEqual(rows[1][rows[0].index("Registered at")], "2026-10-02 01:30")

    def test_a_relays_names_and_towns_are_written_as_typed(self):
        # they are kept escaped, and the file carried "O&#x27;Neill" (audit, 2026-12-24)
        import csv
        import io

        make_registration(
            self.comp,
            participant_names="O&#x27;Neill Sam<BR>Kim &amp; Co",
            participant_birth_years="1990<BR>1991",
            participant_cities="=1+1<BR>Val d&#x27;Or",
        )
        self.client.force_login(self.organizer)
        response = self.client.get(reverse("registrations:export_csv", args=[self.comp.pk]))
        rows = list(csv.reader(io.StringIO(response.content.decode())))
        row = next(r for r in rows if "O'Neill Sam; Kim & Co" in r)
        self.assertIn("'=1+1; Val d'Or", row)  # a formula still stays text

    def test_an_entry_that_looks_like_a_formula_stays_text(self):
        import csv
        import io

        make_registration(
            self.comp, first_name='=HYPERLINK("http://x")', last_name="@SUM(A1)", city="-2+3", additional_info="+7 701"
        )
        self.client.force_login(self.organizer)
        response = self.client.get(reverse("registrations:export_csv", args=[self.comp.pk]))
        rows = list(csv.reader(io.StringIO(response.content.decode())))
        row = next(r for r in rows if "'@SUM(A1)" in r)
        self.assertIn('\'=HYPERLINK("http://x")', row)
        self.assertIn("'-2+3", row)
        self.assertIn("'+7 701", row)
        # Plain values and the other participant are left as they were.
        self.assertTrue(any(r[0] == "1" for r in rows[1:]))

    def test_excel_on_windows_reads_the_letters_of_the_file(self):
        # it takes a CSV without the mark for one in the computer's old alphabet (audit, 2026-12-24)
        self.client.force_login(self.organizer)
        content = self.client.get(reverse("registrations:export_csv", args=[self.comp.pk])).content
        self.assertTrue(content.startswith("\ufeff#,Participant(s)".encode()))

    def test_the_same_table_as_an_excel_file(self):
        import csv
        import io

        from openpyxl import load_workbook

        name = "\u0410\u0441\u0435\u043b\u044c"
        odd = {"first_name": name, "last_name": "=1+1", "city": "-2+3", "additional_info": "a\x0bb"}
        make_registration(self.comp, **odd, is_approved=True)
        page = reverse("registrations:export_excel", args=[self.comp.pk])
        self.client.force_login(make_user("xlsxother"))
        self.assertEqual(self.client.get(page).status_code, 403)
        self.client.force_login(self.organizer)
        response = self.client.get(page)
        self.assertIn(f"participants_{self.comp.pk}.xlsx", response["Content-Disposition"])
        cells = list(load_workbook(io.BytesIO(response.content)).active.iter_rows())
        rows = [[cell.value for cell in row] for row in cells]
        listed = self.client.get(reverse("registrations:export_csv", args=[self.comp.pk])).content.decode("utf-8-sig")
        header = next(csv.reader(io.StringIO(listed)))
        self.assertEqual(rows[0], header)
        self.assertEqual(len(rows), 3)
        entry = dict(zip(header, next(row for row in cells if name in {cell.value for cell in row}), strict=True))
        self.assertEqual((entry["Last name"].value, entry["Last name"].data_type), ("=1+1", "s"))  # typed, no formula
        self.assertEqual((entry["City/Cities"].value, entry["Additional info"].value), ("-2+3", "ab"))
        self.assertIs(entry["Approved"].value, True)


# ---------------------------------------------------------------------------
# Relay registration tests
# ---------------------------------------------------------------------------


def make_relay_competition(**kwargs):
    defaults = {
        "registration_enabled": True,
        "registration_mode": "free",
        "birth_date_mode": "year",
        "status": Competition.Status.APPROVED,
        "relay_enabled": True,
        "relay_max_members": 3,
    }
    defaults.update(kwargs)
    return make_competition(**defaults)


class RelayModelTests(TestCase):
    def setUp(self):
        self.comp = make_competition()

    def test_is_relay_true_when_participant_names_set(self):
        reg = make_registration(self.comp, participant_names="Ivanov Ivan<BR>Petrov Vasya")
        self.assertTrue(reg.is_relay)

    def test_is_relay_false_when_participant_names_empty(self):
        reg = make_registration(self.comp)
        self.assertFalse(reg.is_relay)

    def test_str_individual_uses_last_first(self):
        reg = make_registration(self.comp, first_name="Ivan", last_name="Petrov")
        self.assertIn("Petrov", str(reg))
        self.assertIn("Ivan", str(reg))

    def test_str_relay_uses_participant_names(self):
        reg = make_registration(self.comp, first_name="", last_name="", participant_names="Ivanov Ivan<BR>Petrov Vasya")
        result = str(reg)
        self.assertIn("Ivanov Ivan", result)
        self.assertIn("Petrov Vasya", result)
        self.assertNotIn("<BR>", result)

    def test_relay_registration_skips_duplicate_check(self):
        # Two relay entries with empty first/last name should both save without error.
        make_registration(self.comp, first_name="", last_name="", participant_names="Team A<BR>Rider B")
        try:
            make_registration(self.comp, first_name="", last_name="", participant_names="Team C<BR>Rider D")
        except Exception as e:
            self.fail(f"Second relay registration raised {e}")


class RelayRegistrationViewTests(TestCase):
    def setUp(self):
        self.user = make_user("relayuser", gender="M", birth_date=datetime.date(1990, 1, 1))
        self.comp = make_relay_competition()
        self.cat = make_category(self.comp)
        self.url = reverse("registrations:register", args=[self.comp.pk])
        self.client.force_login(self.user)

    def test_get_shows_relay_context(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["relay_enabled"])
        self.assertEqual(response.context["relay_max_members"], 3)

    def test_post_relay_creates_registration_with_participant_names(self):
        response = self.client.post(
            self.url,
            {
                "participant_name": ["Ivanov Ivan", "Petrov Vasya", "Sidorov Petr"],
                "gender": "M",
                "birth_year": 1990,
                "category": self.cat.pk,
            },
        )
        self.assertEqual(response.status_code, 302)
        reg = CompetitionRegistration.objects.get(competition=self.comp)
        self.assertEqual(reg.participant_names, "Ivanov Ivan<BR>Petrov Vasya<BR>Sidorov Petr")
        self.assertEqual(reg.first_name, "")
        self.assertEqual(reg.last_name, "")
        self.assertEqual(reg.user, self.user)

    def test_post_relay_rejects_empty_names(self):
        response = self.client.post(
            self.url,
            {
                "participant_name": ["", "  "],
                "gender": "M",
                "birth_year": 1990,
                "category": self.cat.pk,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CompetitionRegistration.objects.filter(competition=self.comp).exists())

    def test_post_relay_rejects_over_max_members(self):
        response = self.client.post(
            self.url,
            {
                "participant_name": ["A", "B", "C", "D"],  # max is 3
                "gender": "M",
                "birth_year": 1990,
                "category": self.cat.pk,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CompetitionRegistration.objects.filter(competition=self.comp).exists())

    def test_a_members_name_or_city_as_long_as_no_single_persons_may_be_is_refused(self):
        """One such line had the event's whole start list refused; what was typed stays in the form."""
        organizer = make_user("relaylong", role=User.Role.ORGANIZER)
        Competition.objects.filter(pk=self.comp.pk).update(submitted_by=organizer)
        long, ways = (
            "x" * 101,
            ((self.user, self.url), (organizer, reverse("registrations:manual_add", args=[self.comp.pk]))),
        )
        for reader, url in ways:
            for name, city in (("Solo Rider", long), (long, "Almaty")):
                with self.subTest(url=url, name=name[:4]):
                    self.client.force_login(reader)
                    sent = {"participant_name": [name], "participant_birth_year": ["1990"], "participant_city": [city]}
                    page = self.client.post(url, sent | {"gender": "M", "category": self.cat.pk})
                    self.assertContains(page, f'value="{long}"')
                    self.assertIn("100", str(page.context["form"].non_field_errors()))
        self.assertFalse(CompetitionRegistration.objects.filter(competition=self.comp).exists())

    def test_post_single_relay_member_accepted(self):
        response = self.client.post(
            self.url,
            {
                "participant_name": ["Solo Rider"],
                "gender": "M",
                "birth_year": 1990,
                "category": self.cat.pk,
            },
        )
        self.assertEqual(response.status_code, 302)
        reg = CompetitionRegistration.objects.get(competition=self.comp)
        self.assertEqual(reg.participant_names, "Solo Rider")


class RelayManualAddTests(TestCase):
    def setUp(self):
        self.organizer = make_user("relayorg", role=User.Role.ORGANIZER)
        self.comp = make_relay_competition(submitted_by=self.organizer)
        self.cat = make_category(self.comp)
        self.url = reverse("registrations:manual_add", args=[self.comp.pk])
        self.client.force_login(self.organizer)

    def test_get_shows_relay_context(self):
        response = self.client.get(self.url)
        self.assertTrue(response.context["relay_enabled"])

    def test_manual_add_relay_creates_registration(self):
        response = self.client.post(
            self.url,
            {
                "participant_name": ["Kozlov Artem", "Dyakov Nikolay"],
                "gender": "M",
                "birth_year": 1992,
                "category": self.cat.pk,
            },
        )
        self.assertEqual(response.status_code, 302)
        reg = CompetitionRegistration.objects.get(competition=self.comp)
        self.assertEqual(reg.participant_names, "Kozlov Artem<BR>Dyakov Nikolay")


class RelayAPITests(TestCase):
    def setUp(self):
        self.comp = make_relay_competition()
        self.token = str(self.comp.upload_token)
        self.url = "/api/v1/participants/"

    def test_relay_participant_names_in_api(self):
        CompetitionRegistration.objects.create(
            competition=self.comp,
            first_name="",
            last_name="",
            participant_names="Ivanov Ivan<BR>Petrov Vasya",
            birth_date=datetime.date(1990, 1, 1),
            gender="M",
        )
        response = self.client.get(self.url, {"competition_token": self.token})
        data = json.loads(response.content)
        self.assertEqual(data["participants"][0]["participant_names"], "Ivanov Ivan<BR>Petrov Vasya")

    def test_individual_participant_names_is_full_name(self):
        CompetitionRegistration.objects.create(
            competition=self.comp,
            first_name="Ivan",
            last_name="Petrov",
            birth_date=datetime.date(1990, 1, 1),
            gender="M",
        )
        response = self.client.get(self.url, {"competition_token": self.token})
        data = json.loads(response.content)
        self.assertEqual(data["participants"][0]["participant_names"], "Petrov Ivan")


class RelayCSVExportTests(TestCase):
    def setUp(self):
        self.organizer = make_user("relaycsv", role=User.Role.ORGANIZER)
        self.comp = make_relay_competition(submitted_by=self.organizer)
        self.url = reverse("registrations:export_csv", args=[self.comp.pk])

    def test_relay_csv_shows_semicolon_separated_names(self):
        CompetitionRegistration.objects.create(
            competition=self.comp,
            first_name="",
            last_name="",
            participant_names="Ivanov Ivan<BR>Petrov Vasya",
            birth_date=datetime.date(1990, 1, 1),
            gender="M",
        )
        self.client.force_login(self.organizer)
        response = self.client.get(self.url)
        content = response.content.decode()
        self.assertIn("Ivanov Ivan; Petrov Vasya", content)


class SelfEditRegistrationTests(TestCase):
    """A participant may edit or cancel their OWN registration while registration is open;
    managers keep their admin controls (which take precedence), and nobody can act on
    someone else's entry -- not even with a crafted POST."""

    def setUp(self):
        self.organizer = make_user("selfedit_org", role=User.Role.ORGANIZER)
        self.owner = make_user("reg_owner")
        self.other = make_user("reg_other")
        self.comp = make_open_competition(submitted_by=self.organizer, registration_mode="self_only")
        self.reg = make_registration(self.comp, user=self.owner)

    def _edit_url(self):
        return reverse("registrations:edit_registration", args=[self.comp.pk, self.reg.pk])

    def _delete_url(self):
        return reverse("registrations:delete_registration", args=[self.comp.pk, self.reg.pk])

    def _valid_data(self, **over):
        # Identity values match the stored registration (a no-op unless a test overrides them);
        # ``city`` is the editable field that is free to change in either registration mode.
        data = {"first_name": "Test", "last_name": "User", "birth_date": "1990-01-01", "gender": "M", "city": "Newtown"}
        data.update(over)
        return data

    # --- positive ---
    def test_owner_edit_form_hides_service_and_category_fields(self):
        self.client.force_login(self.owner)
        response = self.client.get(self._edit_url())
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn('name="city"', content)
        self.assertNotIn('name="is_approved"', content)
        self.assertNotIn('name="is_paid"', content)
        self.assertNotIn('name="category"', content)

    def test_owner_can_update_editable_fields(self):
        self.client.force_login(self.owner)
        response = self.client.post(self._edit_url(), self._valid_data(city="Riverside"))
        self.assertEqual(response.status_code, 302)
        self.reg.refresh_from_db()
        self.assertEqual(self.reg.city, "Riverside")

    def test_owner_cannot_self_approve_or_change_category_via_post(self):
        cat = make_category(self.comp)
        self.client.force_login(self.owner)
        response = self.client.post(self._edit_url(), self._valid_data(is_approved="on", is_paid="on", category=cat.pk))
        self.assertEqual(response.status_code, 302)
        self.reg.refresh_from_db()
        self.assertFalse(self.reg.is_approved)
        self.assertFalse(self.reg.is_paid)
        self.assertIsNone(self.reg.category_id)

    def test_editing_approved_entry_resets_to_pending(self):
        self.comp.require_approval = True
        self.comp.save()
        self.reg.is_approved = True
        self.reg.save()
        self.client.force_login(self.owner)
        self.client.post(self._edit_url(), self._valid_data(city="Movedtown"))
        self.reg.refresh_from_db()
        self.assertFalse(self.reg.is_approved)

    def test_owner_can_cancel_own_registration(self):
        self.client.force_login(self.owner)
        response = self.client.post(self._delete_url())
        self.assertEqual(response.status_code, 302)
        self.assertFalse(CompetitionRegistration.objects.filter(pk=self.reg.pk).exists())

    def test_owner_sees_edit_and_cancel_controls_in_list(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("registrations:participant_list", args=[self.comp.pk]))
        content = response.content.decode()
        self.assertIn(self._edit_url(), content)
        self.assertIn(self._delete_url(), content)

    def test_manager_owning_registration_keeps_admin_controls(self):
        # A manager editing their own entry gets the admin form (service fields), not the
        # restricted participant form -- admin rights take precedence.
        mgr_reg = make_registration(self.comp, user=self.organizer)
        self.client.force_login(self.organizer)
        response = self.client.get(reverse("registrations:edit_registration", args=[self.comp.pk, mgr_reg.pk]))
        self.assertIn('name="is_approved"', response.content.decode())

    def test_self_only_form_locks_identity_fields(self):
        # self.comp is self_only: identity fields come from the profile and stay locked, matching
        # the read-only registration policy; city/team/additional_info remain editable.
        from registrations.forms import EditRegistrationForm

        form = EditRegistrationForm(competition=self.comp, participant_fields_only=True)
        self.assertTrue(form.fields["first_name"].disabled)
        self.assertTrue(form.fields["birth_date"].disabled)
        self.assertTrue(form.fields["gender"].disabled)
        self.assertFalse(form.fields["city"].disabled)

    def test_self_only_owner_cannot_change_identity_via_post(self):
        self.client.force_login(self.owner)
        response = self.client.post(self._edit_url(), self._valid_data(first_name="Hacked", city="Elsewhere"))
        self.assertEqual(response.status_code, 302)
        self.reg.refresh_from_db()
        self.assertEqual(self.reg.first_name, "Test")  # identity locked in self-only mode
        self.assertEqual(self.reg.city, "Elsewhere")  # editable field still saved

    def test_free_mode_form_allows_identity_edit(self):
        from registrations.forms import EditRegistrationForm

        free_comp = make_open_competition(registration_mode="free")
        form = EditRegistrationForm(competition=free_comp, participant_fields_only=True)
        self.assertFalse(form.fields["first_name"].disabled)

    def test_free_mode_owner_can_change_identity(self):
        # In free mode a participant may register on another's behalf, so identity is editable --
        # and the same must hold when they edit that entry.
        free_comp = make_open_competition(submitted_by=self.organizer, registration_mode="free")
        free_reg = make_registration(free_comp, user=self.owner)
        self.client.force_login(self.owner)
        url = reverse("registrations:edit_registration", args=[free_comp.pk, free_reg.pk])
        response = self.client.post(url, self._valid_data(first_name="Renamed"))
        self.assertEqual(response.status_code, 302)
        free_reg.refresh_from_db()
        self.assertEqual(free_reg.first_name, "Renamed")

    # --- negative ---
    def test_other_user_cannot_get_edit(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self._edit_url()).status_code, 403)

    def test_other_user_cannot_post_edit(self):
        self.client.force_login(self.other)
        response = self.client.post(self._edit_url(), self._valid_data(first_name="Hacked"))
        self.assertEqual(response.status_code, 403)
        self.reg.refresh_from_db()
        self.assertNotEqual(self.reg.first_name, "Hacked")

    def test_other_user_cannot_cancel(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(self._delete_url()).status_code, 403)
        self.assertTrue(CompetitionRegistration.objects.filter(pk=self.reg.pk).exists())

    def test_anonymous_is_redirected_to_login(self):
        self.assertEqual(self.client.get(self._edit_url()).status_code, 302)

    def test_owner_cannot_edit_after_deadline(self):
        self.comp.registration_deadline = timezone.now() - datetime.timedelta(hours=1)
        self.comp.save()
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self._edit_url()).status_code, 403)
        response = self.client.post(self._edit_url(), self._valid_data(first_name="Late"))
        self.assertEqual(response.status_code, 403)

    def test_owner_cannot_cancel_after_deadline(self):
        self.comp.registration_deadline = timezone.now() - datetime.timedelta(hours=1)
        self.comp.save()
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(self._delete_url()).status_code, 403)
        self.assertTrue(CompetitionRegistration.objects.filter(pk=self.reg.pk).exists())

    def test_owner_cannot_edit_rejected_registration(self):
        self.reg.is_rejected = True
        self.reg.save()
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self._edit_url()).status_code, 403)

    def test_ownerless_registration_not_self_editable(self):
        orphan = make_registration(self.comp)  # user is None
        self.client.force_login(self.other)
        url = reverse("registrations:edit_registration", args=[self.comp.pk, orphan.pk])
        self.assertEqual(self.client.get(url).status_code, 403)


class AdditionalInfoRequiredTests(TestCase):
    """The additional-info field can be made mandatory at registration via a competition
    setting; it defaults to optional and never forces managers editing an entry."""

    def setUp(self):
        self.user = make_user("req_user", gender="M", birth_date=datetime.date(1990, 1, 1))

    def _register(self, comp, **extra):
        cat = make_category(comp)
        data = {"first_name": "Reg", "last_name": "Rider", "gender": "M", "birth_year": 1990, "category": cat.pk}
        data.update(extra)
        self.client.force_login(self.user)
        return self.client.post(reverse("registrations:register", args=[comp.pk]), data)

    # --- form flag ---
    def test_form_field_required_when_flag_set(self):
        from registrations.forms import RegistrationForm

        # The required flag is honoured regardless of registration mode (self-only or free).
        for mode in ("free", "self_only"):
            comp = make_open_competition(
                additional_info_mode="free", additional_info_required=True, registration_mode=mode
            )
            self.assertTrue(RegistrationForm(competition=comp).fields["additional_info"].required, mode)

    def test_form_field_optional_when_flag_unset(self):
        from registrations.forms import RegistrationForm

        comp = make_open_competition(additional_info_mode="free", additional_info_required=False)
        self.assertFalse(RegistrationForm(competition=comp).fields["additional_info"].required)

    # --- registration flow ---
    def test_register_rejects_empty_when_required(self):
        comp = make_open_competition(additional_info_mode="free", additional_info_required=True)
        response = self._register(comp, additional_info="")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CompetitionRegistration.objects.filter(competition=comp).exists())

    def test_register_accepts_filled_when_required(self):
        comp = make_open_competition(additional_info_mode="free", additional_info_required=True)
        response = self._register(comp, additional_info="my info")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(CompetitionRegistration.objects.filter(competition=comp, additional_info="my info").exists())

    def test_register_accepts_empty_when_not_required(self):
        comp = make_open_competition(additional_info_mode="free", additional_info_required=False)
        response = self._register(comp, additional_info="")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(CompetitionRegistration.objects.filter(competition=comp).exists())

    def test_manual_add_rejects_empty_when_required(self):
        # The organiser-side "register on behalf of others" flow (free mode / manual add) uses the
        # same RegistrationForm, so the required rule applies there too.
        organizer = make_user("req_org", role=User.Role.ORGANIZER)
        comp = make_open_competition(
            submitted_by=organizer, registration_mode="free", additional_info_mode="free", additional_info_required=True
        )
        cat = make_category(comp)
        self.client.force_login(organizer)
        response = self.client.post(
            reverse("registrations:manual_add", args=[comp.pk]),
            {
                "first_name": "M",
                "last_name": "A",
                "gender": "M",
                "birth_year": 1990,
                "category": cat.pk,
                "additional_info": "",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CompetitionRegistration.objects.filter(competition=comp).exists())

    # --- edit forms ---
    def test_participant_self_edit_requires_field_when_flag_set(self):
        from registrations.forms import EditRegistrationForm

        # Required-ness is independent of registration mode (the field is editable in both).
        for mode in ("free", "self_only"):
            comp = make_open_competition(
                additional_info_mode="strava", additional_info_required=True, registration_mode=mode
            )
            form = EditRegistrationForm(competition=comp, participant_fields_only=True)
            self.assertTrue(form.fields["additional_info"].required, mode)

    def test_manager_edit_field_stays_optional_when_required_flag_set(self):
        from registrations.forms import EditRegistrationForm

        comp = make_open_competition(additional_info_mode="strava", additional_info_required=True)
        self.assertFalse(EditRegistrationForm(competition=comp).fields["additional_info"].required)

    def test_none_mode_removes_additional_info_from_self_edit_form(self):
        from registrations.forms import EditRegistrationForm

        comp = make_open_competition(additional_info_mode="none")
        form = EditRegistrationForm(competition=comp, participant_fields_only=True)
        self.assertNotIn("additional_info", form.fields)

    # --- settings persistence ---
    def test_settings_persist_required_flag(self):
        from calendar_app.forms import RegistrationSettingsForm
        from calendar_app.views import _apply_registration_settings

        comp = make_competition()
        form = RegistrationSettingsForm(data={"additional_info_mode": "free", "additional_info_required": "on"})
        self.assertTrue(form.is_valid())
        _apply_registration_settings(comp, form, True)
        self.assertTrue(comp.additional_info_required)

    def test_settings_default_not_required(self):
        from calendar_app.forms import RegistrationSettingsForm
        from calendar_app.views import _apply_registration_settings

        comp = make_competition()
        form = RegistrationSettingsForm(data={"additional_info_mode": "free"})
        self.assertTrue(form.is_valid())
        _apply_registration_settings(comp, form, True)
        self.assertFalse(comp.additional_info_required)


class RequiredFieldAsteriskTests(TestCase):
    """Required fields are flagged with an asterisk on the registration-edit form, just as at
    registration; optional fields are not."""

    def test_edit_form_marks_required_and_not_optional_fields(self):
        organizer = make_user("ast_org", role=User.Role.ORGANIZER)
        comp = make_competition(submitted_by=organizer, registration_mode="free")
        reg = make_registration(comp)
        self.client.force_login(organizer)
        url = reverse("registrations:edit_registration", args=[comp.pk, reg.pk])
        content = self.client.get(url).content.decode()
        with translation.override("ru"):
            self.assertIn(translation.gettext("Gender") + " *", content)  # required field is marked
            self.assertNotIn(translation.gettext("City") + " *", content)  # optional field is not


class FormLabelsInThePageLanguageTests(TestCase):
    """The organizer's add page and the edit page print the forms' own labels, and none of them was
    translated: "First name", "Gender" with "M" and "F" to choose from, in English on every page."""

    def setUp(self):
        organizer = make_user("labels_org", role=User.Role.ORGANIZER)
        self.comp = make_competition(submitted_by=organizer, registration_mode="free")
        self.reg = make_registration(self.comp)
        self.client.force_login(organizer)

    def _labels_on(self, url, msgids):
        for lang in ("ru", "kk"):
            content = self.client.get(in_language(url, lang)).content.decode()
            with self.subTest(url=url, lang=lang), translation.override(lang):
                for msgid in msgids:
                    self.assertIn(translation.gettext(msgid), content)
                self.assertNotIn("First name", content)

    def test_the_manual_add_page(self):
        url = reverse("registrations:manual_add", args=[self.comp.pk])
        self._labels_on(url, ("First name", "Last name", "Gender", "Male", "Female", "City", "Team"))

    def test_the_empty_choice_of_a_select(self):
        """Django 6 names a select's empty choice "- Select an option -" and has no Russian or Kazakh for it."""
        url = reverse("registrations:manual_add", args=[self.comp.pk])
        self._labels_on(url, ("- Select an option -",))
        for lang in ("ru", "kk"):
            with translation.override(lang):
                self.assertNotEqual(translation.gettext("- Select an option -"), "- Select an option -")
            self.assertNotIn("Select an option", self.client.get(in_language(url, lang)).content.decode())

    def test_the_edit_page(self):
        url = reverse("registrations:edit_registration", args=[self.comp.pk, self.reg.pk])
        self._labels_on(url, ("First name", "Last name", "Gender", "Male", "Female", "Approved", "Paid"))


class BirthDateBoundsTests(TestCase):
    """A date of birth lies between 1900 and today -- one in the future was taken, and categories by
    birth date read it -- and the year field's end is this year when the form is sent."""

    def test_the_registration_form_refuses_a_birth_in_the_future_or_before_1900(self):
        from registrations.forms import RegistrationForm

        comp = make_competition(registration_enabled=True, birth_date_mode="date", status=Competition.Status.APPROVED)
        tomorrow = datetime.date.today() + datetime.timedelta(days=1)
        for born in (tomorrow, datetime.date(1899, 12, 31)):
            with self.subTest(born=born.isoformat()):
                form = RegistrationForm(
                    data={"first_name": "A", "last_name": "B", "gender": "M", "birth_date": born.isoformat()},
                    competition=comp,
                )
                self.assertIn("birth_date", form.errors)
        form = RegistrationForm(
            data={"first_name": "A", "last_name": "B", "gender": "M", "birth_date": "1990-05-05"}, competition=comp
        )
        self.assertNotIn("birth_date", form.errors)

    def test_the_year_field_ends_at_this_year_when_the_form_is_sent(self):
        from unittest import mock

        from registrations.forms import RegistrationForm

        comp = make_competition(registration_enabled=True, birth_date_mode="year", status=Competition.Status.APPROVED)
        later = datetime.date(datetime.date.today().year + 3, 6, 1)
        data = {"first_name": "A", "last_name": "B", "gender": "M", "birth_year": str(later.year - 1)}
        self.assertIn("birth_year", RegistrationForm(data=data, competition=comp).errors)
        with mock.patch("django.utils.timezone.localdate", return_value=later):
            self.assertNotIn("birth_year", RegistrationForm(data=data, competition=comp).errors)

    def test_the_profile_refuses_a_birth_in_the_future(self):
        from accounts.views import ProfileEditForm

        user = make_user("born-later")
        tomorrow = datetime.date.today() + datetime.timedelta(days=1)
        form = ProfileEditForm(data={"birth_date": tomorrow.isoformat()}, instance=user)
        self.assertIn("birth_date", form.errors)
