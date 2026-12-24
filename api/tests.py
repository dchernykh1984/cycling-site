"""Tests for django-ninja API v1 endpoints."""

import json
import shutil
import tempfile
import threading
import uuid
from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection, connections, transaction
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.test.utils import CaptureQueriesContext

from accounts.models import User
from calendar_app.models import Competition, CompetitionFavorite, Discipline, DisciplineCategory, EventType
from knowledge.models import DraftSubmission, KnowledgeArticle
from locations.models import (
    Location,
    lock_competition_location,
    move_location,
    soft_delete_location,
)
from news.models import NewsArticle
from protocols.models import (
    CompetitionLiveStats,
    FinishTimesUpload,
    GroupTimesUpload,
    RemotePointUpload,
    StartListUpload,
)
from protocols.streams import group_name
from registrations.models import CompetitionRegistration, RegistrationCategory, Team
from tests.language_urls import in_language

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _user(username, role=User.Role.PARTICIPANT, **kwargs):
    u = User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="Pass1234!",
        role=role,
        **kwargs,
    )
    u.api_token = uuid.uuid4()
    u.save(update_fields=["api_token"])
    return u


def _competition(**kwargs):
    defaults = {
        "title_ru": "Race",
        "date_start": date(2026, 7, 1),
        "status": Competition.Status.APPROVED,
    }
    defaults.update(kwargs)
    # disciplines and event_types are many-to-many - set them after the row exists.
    disciplines = defaults.pop("disciplines", None)
    event_types = defaults.pop("event_types", None)
    comp = Competition.objects.create(**defaults)
    if disciplines:
        comp.disciplines.set(disciplines)
    if event_types:
        comp.event_types.set(event_types)
    return comp


def _location(**kwargs):
    defaults = {"name": "City", "name_ru": "City", "name_kk": "", "name_en": ""}
    defaults.update(kwargs)
    return Location.add_root(**defaults)


def _city():
    """A depth-3 city node (Country > Region > City) for venue-proposal tests."""
    country = Location.add_root(name="KZ", name_ru="KZ")
    region = country.add_child(name="Region", name_ru="Region")
    return region.add_child(name="City", name_ru="City")


def _draft(author, submission_type=DraftSubmission.SubmissionType.NEWS, **kwargs):
    defaults = {
        "author": author,
        "submission_type": submission_type,
        "title": "My Draft",
        "body": "Body text",
        "locale": "ru",
        "category": "",
    }
    defaults.update(kwargs)
    return DraftSubmission.objects.create(**defaults)


def _article(**kwargs):
    defaults = {
        "title_ru": "Title RU",
        "title_kk": "Title KK",
        "title_en": "Title EN",
        "intro_ru": "Intro RU",
        "intro_kk": "Intro KK",
        "intro_en": "Intro EN",
        "body_ru": "Body RU",
        "body_kk": "Body KK",
        "body_en": "Body EN",
    }
    defaults.update(kwargs)
    return NewsArticle.objects.create(**defaults)


def _registration(competition, **kwargs):
    defaults = {
        "competition": competition,
        "first_name": "Ivan",
        "last_name": "Petrov",
        "birth_date": date(1990, 6, 15),
        "gender": "M",
        "is_approved": True,
        "is_paid": True,
    }
    defaults.update(kwargs)
    return CompetitionRegistration.objects.create(**defaults)


class ApiTestMixin:
    def auth(self, user):
        return {"HTTP_AUTHORIZATION": f"Bearer {user.api_token}"}

    def get(self, url, user=None, **kwargs):
        headers = self.auth(user) if user else {}
        return self.client.get(url, **headers, **kwargs)

    def post(self, url, data, user=None, content_type="application/json", **kwargs):
        headers = self.auth(user) if user else {}
        return self.client.post(url, data, content_type=content_type, **headers, **kwargs)

    def patch(self, url, data, user=None, content_type="application/json", **kwargs):
        headers = self.auth(user) if user else {}
        return self.client.patch(url, data, content_type=content_type, **headers, **kwargs)

    def delete(self, url, user=None, **kwargs):
        headers = self.auth(user) if user else {}
        return self.client.delete(url, **headers, **kwargs)


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------


class ApiTokenAuthTest(TestCase, ApiTestMixin):
    def test_valid_token_authenticates(self):
        user = _user("org", role=User.Role.ORGANIZER)
        comp = _competition(submitted_by=user)
        resp = self.get(f"/api/v1/competitions/{comp.pk}", user=user)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["competition_token"], str(comp.upload_token))

    def test_invalid_token_returns_401(self):
        resp = self.client.get(
            "/api/v1/competitions/",
            HTTP_AUTHORIZATION="Bearer not-a-real-token",
        )
        self.assertEqual(resp.status_code, 401)

    def test_no_token_returns_200_on_public_list(self):
        resp = self.client.get("/api/v1/competitions/")
        self.assertEqual(resp.status_code, 200)

    def test_no_token_on_locations_returns_200(self):
        resp = self.client.get("/api/v1/locations/")
        self.assertEqual(resp.status_code, 200)

    def test_participant_token_grants_read_access(self):
        participant = _user("par_read", role=User.Role.PARTICIPANT)
        resp = self.get("/api/v1/competitions/", user=participant)
        self.assertEqual(resp.status_code, 200)

    def test_participant_token_grants_location_read_access(self):
        participant = _user("par_loc", role=User.Role.PARTICIPANT)
        resp = self.get("/api/v1/locations/", user=participant)
        self.assertEqual(resp.status_code, 200)

    def test_inactive_user_token_returns_401_on_auth_endpoint(self):
        user = _user("inactive_auth", role=User.Role.PARTICIPANT)
        user.is_active = False
        user.save(update_fields=["is_active"])
        resp = self.get("/api/v1/competitions/", user=user)
        self.assertEqual(resp.status_code, 401)

    def test_inactive_user_token_returns_401_on_optional_auth_endpoint(self):
        user = _user("inactive_opt", role=User.Role.PARTICIPANT)
        user.is_active = False
        user.save(update_fields=["is_active"])
        resp = self.get("/api/v1/locations/", user=user)
        self.assertEqual(resp.status_code, 401)


# ---------------------------------------------------------------------------
# Competitions
# ---------------------------------------------------------------------------


class CompetitionListTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.reader = _user("reader", role=User.Role.PARTICIPANT)

    def test_returns_approved_by_default(self):
        _competition(status=Competition.Status.APPROVED)
        _competition(status=Competition.Status.PENDING_APPROVAL)
        resp = self.get("/api/v1/competitions/", user=self.reader)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()), 1)

    def test_non_admin_cannot_see_others_pending_via_status_filter(self):
        _competition(status=Competition.Status.PENDING_APPROVAL)
        resp = self.get("/api/v1/competitions/?status=pending_approval", user=self.reader)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()), 0)

    def test_non_admin_sees_own_pending_via_status_filter(self):
        _competition(status=Competition.Status.PENDING_APPROVAL, submitted_by=self.reader)
        _competition(status=Competition.Status.PENDING_APPROVAL)
        resp = self.get("/api/v1/competitions/?status=pending_approval", user=self.reader)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()), 1)

    def test_admin_sees_all_pending_via_status_filter(self):
        admin = _user("list_admin", role=User.Role.ADMIN)
        _competition(status=Competition.Status.PENDING_APPROVAL)
        _competition(status=Competition.Status.PENDING_APPROVAL)
        resp = self.get("/api/v1/competitions/?status=pending_approval", user=admin)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()), 2)

    def test_only_favorite_filters_to_callers_favorites(self):
        favorited = _competition(title_ru="Fav")
        _competition(title_ru="Other")
        CompetitionFavorite.objects.create(user=self.reader, competition=favorited)
        resp = self.get("/api/v1/competitions/?only_favorite=true", user=self.reader)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual([c["id"] for c in resp.json()], [favorited.pk])

    def test_only_favorite_requires_authentication(self):
        _competition()
        resp = self.get("/api/v1/competitions/?only_favorite=true")  # anonymous
        self.assertEqual(resp.status_code, 401)

    def test_filter_by_location_ids(self):
        city = _location()
        _competition(location=city)
        _competition()
        resp = self.get(f"/api/v1/competitions/?location_ids={city.pk}", user=self.reader)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()), 1)

    def test_filter_by_location_includes_descendants(self):
        country = _location(name="Country", name_ru="Country")
        region = country.add_child(name="Region", name_ru="Region", name_kk="", name_en="")
        city = region.add_child(name="City", name_ru="City", name_kk="", name_en="")
        _competition(location=city)
        _competition()
        resp = self.get(f"/api/v1/competitions/?location_ids={country.pk}", user=self.reader)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()), 1)

    def test_filter_by_discipline_ids(self):
        cat = DisciplineCategory.objects.create(name="Road")
        disc = Discipline.objects.create(name="Race", category=cat)
        _competition(disciplines=[disc])
        _competition()
        resp = self.get(f"/api/v1/competitions/?discipline_ids={disc.pk}", user=self.reader)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()), 1)

    def test_filter_by_event_type_ids(self):
        et = EventType.objects.create(name="Stage race")
        _competition(event_types=[et])
        _competition()
        resp = self.get(f"/api/v1/competitions/?event_type_ids={et.pk}", user=self.reader)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()), 1)

    def test_multiple_discipline_ids_or_logic(self):
        cat = DisciplineCategory.objects.create(name="Cat")
        d1 = Discipline.objects.create(name="D1", category=cat)
        d2 = Discipline.objects.create(name="D2", category=cat)
        _competition(disciplines=[d1])
        _competition(disciplines=[d2])
        _competition()
        resp = self.get(f"/api/v1/competitions/?discipline_ids={d1.pk}&discipline_ids={d2.pk}", user=self.reader)
        self.assertEqual(len(resp.json()), 2)

    def test_filter_by_direction_ids(self):
        road = DisciplineCategory.objects.create(name="Road")
        mtb = DisciplineCategory.objects.create(name="MTB")
        road_disc = Discipline.objects.create(name="Road Race", category=road)
        mtb_disc = Discipline.objects.create(name="XCO", category=mtb)
        _competition(disciplines=[road_disc])
        _competition(disciplines=[mtb_disc])
        resp = self.get(f"/api/v1/competitions/?direction_ids={road.pk}", user=self.reader)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()), 1)

    def test_multiple_direction_ids_or_logic(self):
        road = DisciplineCategory.objects.create(name="Road")
        mtb = DisciplineCategory.objects.create(name="MTB")
        run = DisciplineCategory.objects.create(name="Run")
        _competition(disciplines=[Discipline.objects.create(name="Road Race", category=road)])
        _competition(disciplines=[Discipline.objects.create(name="XCO", category=mtb)])
        _competition(disciplines=[Discipline.objects.create(name="10k", category=run)])
        resp = self.get(f"/api/v1/competitions/?direction_ids={road.pk}&direction_ids={mtb.pk}", user=self.reader)
        self.assertEqual(len(resp.json()), 2)

    def test_direction_filter_matches_event_with_several_disciplines_once(self):
        # A competition with two disciplines of the same direction must appear once (distinct join).
        road = DisciplineCategory.objects.create(name="Road")
        d1 = Discipline.objects.create(name="Road Race", category=road)
        d2 = Discipline.objects.create(name="Crit", category=road)
        _competition(disciplines=[d1, d2])
        resp = self.get(f"/api/v1/competitions/?direction_ids={road.pk}", user=self.reader)
        self.assertEqual(len(resp.json()), 1)

    def test_direction_filter_matches_multi_direction_event(self):
        road = DisciplineCategory.objects.create(name="Road")
        gravel = DisciplineCategory.objects.create(name="Gravel")
        comp = _competition(
            disciplines=[
                Discipline.objects.create(name="Road Race", category=road),
                Discipline.objects.create(name="Gravel Race", category=gravel),
            ]
        )
        for direction in (road, gravel):
            resp = self.get(f"/api/v1/competitions/?direction_ids={direction.pk}", user=self.reader)
            self.assertEqual([c["id"] for c in resp.json()], [comp.pk])

    def test_discipline_and_direction_filters_are_ored(self):
        # Same contract as the web calendar/list/map: a whole direction plus another direction's
        # discipline returns both groups (OR), not their intersection (AND).
        road = DisciplineCategory.objects.create(name="Road")
        mtb = DisciplineCategory.objects.create(name="MTB")
        road_event = _competition(disciplines=[Discipline.objects.create(name="Road Race", category=road)])
        mtb_disc = Discipline.objects.create(name="XCO", category=mtb)
        mtb_event = _competition(disciplines=[mtb_disc])
        _competition(
            disciplines=[Discipline.objects.create(name="10k", category=DisciplineCategory.objects.create(name="Run"))]
        )
        resp = self.get(f"/api/v1/competitions/?direction_ids={road.pk}&discipline_ids={mtb_disc.pk}", user=self.reader)
        self.assertEqual({c["id"] for c in resp.json()}, {road_event.pk, mtb_event.pk})

    def test_hidden_competition_not_in_list_for_non_admin(self):
        _competition(is_hidden=True)
        resp = self.get("/api/v1/competitions/", user=self.reader)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()), 0)

    def test_hidden_competition_visible_to_owner(self):
        owner = _user("hidden_owner", role=User.Role.ORGANIZER)
        _competition(submitted_by=owner, is_hidden=True)
        resp = self.get("/api/v1/competitions/", user=owner)
        self.assertEqual(len(resp.json()), 1)

    def test_hidden_competition_visible_to_admin(self):
        admin = _user("hidden_admin", role=User.Role.ADMIN)
        _competition(is_hidden=True)
        resp = self.get("/api/v1/competitions/", user=admin)
        self.assertEqual(len(resp.json()), 1)

    def test_filter_by_multiple_location_ids_uses_or_semantics(self):
        loc_a = _location(name="LocA", name_ru="LocA")
        loc_b = _location(name="LocB", name_ru="LocB")
        _competition(location=loc_a)
        _competition(location=loc_b)
        _competition()
        resp = self.get(
            f"/api/v1/competitions/?location_ids={loc_a.pk}&location_ids={loc_b.pk}",
            user=self.reader,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()), 2)

    def test_localized_title_in_response(self):
        _competition(title_ru="Race RU", title_kk="Race KK", title_en="Race")
        resp = self.get("/api/v1/competitions/", user=self.reader)
        data = resp.json()[0]
        self.assertEqual(data["title"]["ru"], "Race RU")
        self.assertEqual(data["title"]["kk"], "Race KK")
        self.assertEqual(data["title"]["en"], "Race")

    def test_anonymous_sees_only_approved_visible(self):
        _competition(status=Competition.Status.APPROVED, is_hidden=False)
        _competition(status=Competition.Status.APPROVED, is_hidden=True)
        _competition(status=Competition.Status.PENDING_APPROVAL)
        resp = self.get("/api/v1/competitions/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()), 1)


class CompetitionRejectionReasonApiTest(TestCase, ApiTestMixin):
    """The API exposes rejection_reason so a client (e.g. an agent) can learn from refusals,
    without leaking one user's reason to another (rejected competitions are owner/admin-only)."""

    def setUp(self):
        self.owner = _user("reason_owner", role=User.Role.ORGANIZER)
        self.other = _user("reason_other", role=User.Role.ORGANIZER)
        self.rejected = _competition(
            status=Competition.Status.REJECTED,
            submitted_by=self.owner,
            rejection_reason="Too similar to another event",
        )

    def test_owner_sees_reason_in_list(self):
        resp = self.get("/api/v1/competitions/?status=rejected", user=self.owner)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual([c["rejection_reason"] for c in resp.json()], ["Too similar to another event"])

    def test_owner_sees_reason_in_detail(self):
        resp = self.get(f"/api/v1/competitions/{self.rejected.pk}", user=self.owner)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["rejection_reason"], "Too similar to another event")

    def test_other_user_cannot_list_or_open_rejected(self):
        # No leak: another user neither sees it in their list nor can open its detail.
        self.assertEqual(self.get("/api/v1/competitions/?status=rejected", user=self.other).json(), [])
        self.assertEqual(self.get(f"/api/v1/competitions/{self.rejected.pk}", user=self.other).status_code, 404)

    def test_admin_sees_reason(self):
        admin = _user("reason_admin", role=User.Role.ADMIN)
        resp = self.get("/api/v1/competitions/?status=rejected", user=admin)
        self.assertIn("Too similar to another event", [c["rejection_reason"] for c in resp.json()])

    def test_approved_competition_has_empty_reason(self):
        approved = _competition(status=Competition.Status.APPROVED, submitted_by=self.owner)
        resp = self.get(f"/api/v1/competitions/{approved.pk}", user=self.owner)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["rejection_reason"], "")


class CompetitionDetailTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.reader = _user("det_reader", role=User.Role.PARTICIPANT)

    def test_returns_competition(self):
        comp = _competition()
        resp = self.get(f"/api/v1/competitions/{comp.pk}", user=self.reader)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["id"], comp.pk)

    def test_token_shown_to_owner(self):
        owner = _user("owner", role=User.Role.ORGANIZER)
        comp = _competition(submitted_by=owner)
        resp = self.get(f"/api/v1/competitions/{comp.pk}", user=owner)
        self.assertEqual(resp.json()["competition_token"], str(comp.upload_token))

    def test_token_hidden_from_stranger(self):
        stranger = _user("stranger", role=User.Role.PARTICIPANT)
        comp = _competition()
        resp = self.get(f"/api/v1/competitions/{comp.pk}", user=stranger)
        self.assertIsNone(resp.json()["competition_token"])

    def test_pending_competition_hidden_from_stranger(self):
        owner = _user("pending_owner", role=User.Role.ORGANIZER)
        comp = _competition(submitted_by=owner, status=Competition.Status.PENDING_APPROVAL)
        resp = self.get(f"/api/v1/competitions/{comp.pk}", user=self.reader)
        self.assertEqual(resp.status_code, 404)

    def test_owner_can_get_own_pending(self):
        owner = _user("own_pending", role=User.Role.ORGANIZER)
        comp = _competition(submitted_by=owner, status=Competition.Status.PENDING_APPROVAL)
        resp = self.get(f"/api/v1/competitions/{comp.pk}", user=owner)
        self.assertEqual(resp.status_code, 200)

    def test_admin_can_get_pending(self):
        admin = _user("det_admin", role=User.Role.ADMIN)
        comp = _competition(status=Competition.Status.PENDING_APPROVAL)
        resp = self.get(f"/api/v1/competitions/{comp.pk}", user=admin)
        self.assertEqual(resp.status_code, 200)

    def test_hidden_competition_returns_404_for_stranger(self):
        comp = _competition(is_hidden=True)
        resp = self.get(f"/api/v1/competitions/{comp.pk}", user=self.reader)
        self.assertEqual(resp.status_code, 404)

    def test_hidden_competition_accessible_to_owner(self):
        owner = _user("hidden_det_owner", role=User.Role.ORGANIZER)
        comp = _competition(submitted_by=owner, is_hidden=True)
        resp = self.get(f"/api/v1/competitions/{comp.pk}", user=owner)
        self.assertEqual(resp.status_code, 200)

    def test_hidden_competition_accessible_to_admin(self):
        admin = _user("hidden_det_admin", role=User.Role.ADMIN)
        comp = _competition(is_hidden=True)
        resp = self.get(f"/api/v1/competitions/{comp.pk}", user=admin)
        self.assertEqual(resp.status_code, 200)

    def test_anonymous_can_get_approved_competition(self):
        comp = _competition()
        resp = self.get(f"/api/v1/competitions/{comp.pk}")
        self.assertEqual(resp.status_code, 200)
        self.assertIsNone(resp.json()["competition_token"])

    def test_anonymous_hidden_competition_returns_404(self):
        comp = _competition(is_hidden=True)
        resp = self.get(f"/api/v1/competitions/{comp.pk}")
        self.assertEqual(resp.status_code, 404)

    def test_404_for_missing(self):
        resp = self.get("/api/v1/competitions/99999", user=self.reader)
        self.assertEqual(resp.status_code, 404)


class CompetitionCreateTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.organizer = _user("org", role=User.Role.ORGANIZER)
        self.admin = _user("adm", role=User.Role.ADMIN)
        self.participant = _user("par", role=User.Role.PARTICIPANT)

    def _payload(self, **kwargs):
        defaults = {
            "title": {"ru": "Race RU", "kk": "", "en": ""},
            "description": {"ru": "", "kk": "", "en": ""},
            "date_start": "2026-07-01",
        }
        defaults.update(kwargs)
        return defaults

    def test_admin_create_onto_pending_geography_stays_pending(self):
        """An admin's competition publishes only where the geography above the venue is public."""
        from locations.models import LocationProposal, add_location_child

        admin = _user("create-admin", role=User.Role.ADMIN)
        organizer = _user("create-org", role=User.Role.ORGANIZER)
        country = _location()
        region = add_location_child(country, name="R", name_ru="R")
        pending_city = add_location_child(region, name="Pend", name_ru="Pend")
        LocationProposal.objects.create(location=pending_city, submitted_by=organizer)
        venue = add_location_child(pending_city, name="V", name_ru="V")
        LocationProposal.objects.create(location=venue, submitted_by=organizer)

        resp = self.post(
            "/api/v1/competitions/",
            {"title": {"ru": "C", "kk": "", "en": ""}, "date_start": "2026-09-01", "location_id": venue.pk},
            user=admin,
        )
        self.assertEqual(resp.status_code, 201)
        comp = Competition.objects.get(pk=resp.json()["id"])
        self.assertEqual(comp.status, Competition.Status.PENDING_APPROVAL)
        # The organizer's proposal is not held hostage.
        pending_city.reject_and_reset_competitions()

    def test_organizer_creates_pending(self):
        resp = self.post("/api/v1/competitions/", self._payload(), user=self.organizer)
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["status"], Competition.Status.PENDING_APPROVAL)

    def test_admin_creates_approved(self):
        resp = self.post("/api/v1/competitions/", self._payload(), user=self.admin)
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["status"], Competition.Status.APPROVED)

    def test_participant_forbidden(self):
        resp = self.post("/api/v1/competitions/", self._payload(), user=self.participant)
        self.assertEqual(resp.status_code, 403)

    def test_token_shown_to_creator(self):
        resp = self.post("/api/v1/competitions/", self._payload(), user=self.organizer)
        self.assertIsNotNone(resp.json()["competition_token"])

    def test_requires_auth(self):
        resp = self.post("/api/v1/competitions/", self._payload())
        self.assertEqual(resp.status_code, 401)

    def test_create_with_discipline_ids(self):
        cat = DisciplineCategory.objects.create(name="Road")
        d1 = Discipline.objects.create(name="Road Race", category=cat)
        d2 = Discipline.objects.create(name="Gravel", category=cat)
        resp = self.post("/api/v1/competitions/", self._payload(discipline_ids=[d1.pk, d2.pk]), user=self.admin)
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(set(resp.json()["discipline_ids"]), {d1.pk, d2.pk})

    def test_create_defaults_to_no_disciplines(self):
        resp = self.post("/api/v1/competitions/", self._payload(), user=self.admin)
        self.assertEqual(resp.json()["discipline_ids"], [])

    def test_a_nul_character_is_refused_rather_than_failing_on_save(self):
        for payload in (
            self._payload(title={"ru": "Race\x00", "kk": "", "en": ""}),
            self._payload(description={"ru": "<p>a\x00b</p>", "kk": "", "en": ""}),
            self._payload(url_route="https://example.com/\x00"),
        ):
            with self.subTest(payload=payload):
                resp = self.post("/api/v1/competitions/", payload, user=self.admin)
                self.assertEqual(resp.status_code, 422)
        self.assertFalse(Competition.objects.exists())

    def test_a_title_is_required_in_some_language(self):
        for title in ({"ru": "", "kk": "", "en": ""}, {"ru": "  ", "kk": "", "en": " "}):
            with self.subTest(title=title):
                resp = self.post("/api/v1/competitions/", self._payload(title=title), user=self.admin)
                self.assertEqual(resp.status_code, 422)
        resp = self.post(
            "/api/v1/competitions/", self._payload(title={"ru": "", "kk": "", "en": "Only English"}), user=self.admin
        )
        self.assertEqual(resp.status_code, 201)

    def test_an_end_before_the_start_is_refused(self):
        resp = self.post(
            "/api/v1/competitions/", self._payload(date_start="2026-07-10", date_end="2026-07-01"), user=self.admin
        )
        self.assertEqual(resp.status_code, 422)
        self.assertFalse(Competition.objects.filter(title_ru="Race RU").exists())
        resp = self.post(
            "/api/v1/competitions/", self._payload(date_start="2026-07-10", date_end="2026-07-10"), user=self.admin
        )
        self.assertEqual(resp.status_code, 201)

    def test_a_day_whose_year_can_only_be_a_slip_is_refused(self):
        """A year typed in two digits, or an extra digit: the form refuses it too."""
        for day in ("0026-01-10", "2206-05-01", "9999-12-31"):
            with self.subTest(day=day):
                resp = self.post("/api/v1/competitions/", self._payload(date_start=day), user=self.admin)
                self.assertEqual(resp.status_code, 422)
                self.assertIn("date_start", resp.json()["detail"])
        self.assertFalse(Competition.objects.filter(title_ru="Race RU").exists())
        resp = self.post("/api/v1/competitions/", self._payload(date_start="2000-06-18"), user=self.admin)
        self.assertEqual(resp.status_code, 201)

    def test_a_link_must_be_a_web_address(self):
        # Each link lands in an href on the event's and the moderation page.
        for field in ("url_route", "url_announcement", "url_registration", "url_regulations", "url_results"):
            for bad in ("javascript:alert(document.cookie)", "data:text/html,<script>alert(1)</script>", "vbscript:x"):
                with self.subTest(field=field, bad=bad):
                    resp = self.post("/api/v1/competitions/", self._payload(**{field: bad}), user=self.organizer)
                    self.assertEqual(resp.status_code, 422)
        self.assertFalse(Competition.objects.filter(title_ru="Race RU").exists())

    def test_a_link_is_taken_as_the_site_form_takes_it(self):
        resp = self.post(
            "/api/v1/competitions/",
            self._payload(url_announcement="example.com/race", url_registration="https://example.com/reg"),
            user=self.organizer,
        )
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["url_announcement"], "https://example.com/race")
        self.assertEqual(resp.json()["url_registration"], "https://example.com/reg")

    def test_create_rejects_unknown_discipline_id(self):
        resp = self.post("/api/v1/competitions/", self._payload(discipline_ids=[999999]), user=self.admin)
        self.assertEqual(resp.status_code, 404)
        self.assertFalse(Competition.objects.filter(title_ru="Race RU").exists())


class CompetitionLocationValidationTest(TestCase, ApiTestMixin):
    """Competition location_id can't be a deleted node or another user's pending proposal (review #3)."""

    def setUp(self):
        self.organizer = _user("clv_org", role=User.Role.ORGANIZER)
        self.admin = _user("clv_adm", role=User.Role.ADMIN)
        self.participant = _user("clv_par", role=User.Role.PARTICIPANT)
        self.city = _city()
        self.venue = self.city.add_child(name="Venue", name_ru="Venue")

    def _payload(self, **kw):
        d = {
            "title": {"ru": "Race", "kk": "", "en": ""},
            "description": {"ru": "", "kk": "", "en": ""},
            "date_start": "2026-07-01",
        }
        d.update(kw)
        return d

    def test_create_with_approved_location_ok(self):
        resp = self.post("/api/v1/competitions/", self._payload(location_id=self.venue.pk), user=self.organizer)
        self.assertEqual(resp.status_code, 201)

    def test_create_rejects_other_users_pending_location(self):
        pending = Location.propose_venue(self.city, "Pend", submitted_by=self.participant)
        resp = self.post("/api/v1/competitions/", self._payload(location_id=pending.pk), user=self.organizer)
        self.assertEqual(resp.status_code, 403)

    def test_create_rejects_nonexistent_location(self):
        resp = self.post("/api/v1/competitions/", self._payload(location_id=999999), user=self.organizer)
        self.assertEqual(resp.status_code, 404)

    def test_create_rejects_structural_location(self):
        # A competition must point at a venue (depth 4), not a city/region/country.
        resp = self.post("/api/v1/competitions/", self._payload(location_id=self.city.pk), user=self.organizer)
        self.assertEqual(resp.status_code, 403)

    def test_create_rejects_deleted_location(self):
        self.venue.is_deleted = True
        self.venue.save(update_fields=["is_deleted"])
        resp = self.post("/api/v1/competitions/", self._payload(location_id=self.venue.pk), user=self.organizer)
        self.assertEqual(resp.status_code, 403)

    def test_admin_may_use_other_users_pending_location(self):
        pending = Location.propose_venue(self.city, "Pend2", submitted_by=self.participant)
        resp = self.post("/api/v1/competitions/", self._payload(location_id=pending.pk), user=self.admin)
        self.assertEqual(resp.status_code, 201)

    def test_update_rejects_other_users_pending_location(self):
        created = self.post(
            "/api/v1/competitions/", self._payload(location_id=self.venue.pk), user=self.organizer
        ).json()
        pending = Location.propose_venue(self.city, "Pend3", submitted_by=self.participant)
        resp = self.patch(f"/api/v1/competitions/{created['id']}", {"location_id": pending.pk}, user=self.organizer)
        self.assertEqual(resp.status_code, 403)


class CityFallbackVenueTest(TestCase, ApiTestMixin):
    """POST /locations/{id}/fallback-venue/ returns a city's catch-all venue, or a region's (organizer+)."""

    def setUp(self):
        self.organizer = _user("fv_org", role=User.Role.ORGANIZER)
        self.participant = _user("fv_par", role=User.Role.PARTICIPANT)
        self.city = _city()  # Country > Region > City (depth 3)

    def _url(self, city_id):
        return f"/api/v1/locations/{city_id}/fallback-venue/"

    def test_organizer_gets_hidden_fallback_venue(self):
        resp = self.post(self._url(self.city.pk), {}, user=self.organizer)
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["depth"], 4)
        self.assertEqual(body["parent_id"], self.city.pk)
        self.assertTrue(body["is_hidden"])
        self.assertFalse(body["is_deleted"])

    def test_idempotent_returns_same_venue(self):
        first = self.post(self._url(self.city.pk), {}, user=self.organizer).json()
        second = self.post(self._url(self.city.pk), {}, user=self.organizer).json()
        self.assertEqual(first["id"], second["id"])
        self.city.refresh_from_db()
        self.assertEqual(self.city.get_children().filter(is_hidden=True).count(), 1)

    def _catch_all_city(self, **kwargs):
        from locations.models import CATCH_ALL_SORT_ORDER, add_location_child

        fields = {"is_hidden": True, "sort_order": CATCH_ALL_SORT_ORDER, **kwargs}
        return add_location_child(self.city.get_parent(), name="Other city", name_ru="Other city", **fields)

    def test_a_region_answers_with_the_venue_of_its_catch_all_city(self):
        """An announcement naming a region and no town is filed where the event form files it."""
        other_city = self._catch_all_city()
        resp = self.post(self._url(self.city.get_parent().pk), {}, user=self.organizer)
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual((body["depth"], body["parent_id"], body["is_hidden"]), (4, other_city.pk, True))
        again = self.post(self._url(self.city.get_parent().pk), {}, user=self.organizer).json()
        self.assertEqual(again["id"], body["id"])

    def test_a_region_without_a_catch_all_city_returns_404(self):
        region = self.city.get_parent()  # depth 2
        resp = self.post(self._url(region.pk), {}, user=self.organizer)
        self.assertEqual(resp.status_code, 404)

    def test_a_city_an_admin_hid_is_not_taken_for_the_regions_catch_all(self):
        self._catch_all_city(sort_order=1)
        resp = self.post(self._url(self.city.get_parent().pk), {}, user=self.organizer)
        self.assertEqual(resp.status_code, 404)

    def test_a_country_returns_404(self):
        country = self.city.get_parent().get_parent()  # depth 1
        resp = self.post(self._url(country.pk), {}, user=self.organizer)
        self.assertEqual(resp.status_code, 404)

    def test_nonexistent_city_returns_404(self):
        resp = self.post(self._url(999999), {}, user=self.organizer)
        self.assertEqual(resp.status_code, 404)

    def test_participant_forbidden(self):
        resp = self.post(self._url(self.city.pk), {}, user=self.participant)
        self.assertEqual(resp.status_code, 403)

    def test_requires_auth(self):
        resp = self.post(self._url(self.city.pk), {})
        self.assertEqual(resp.status_code, 401)


class CompetitionUpdateTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.owner = _user("owner", role=User.Role.ORGANIZER)
        self.admin = _user("adm", role=User.Role.ADMIN)
        self.stranger = _user("stranger", role=User.Role.ORGANIZER)
        self.comp = _competition(submitted_by=self.owner)

    def test_patch_onto_pending_geography_demotes_a_published_event(self):
        """The API must mirror the web edit: re-pointing a published event at a proposal un-publishes it."""
        from locations.models import LocationProposal, add_location_child

        organizer = _user("patch-org", role=User.Role.ORGANIZER)
        country = _location()
        region = add_location_child(country, name="R", name_ru="R")
        pending_city = add_location_child(region, name="Pend", name_ru="Pend")
        LocationProposal.objects.create(location=pending_city, submitted_by=organizer)
        venue = add_location_child(pending_city, name="V", name_ru="V")
        LocationProposal.objects.create(location=venue, submitted_by=organizer)

        comp = Competition.objects.create(
            title_ru="C", date_start="2026-09-01", submitted_by=organizer, status=Competition.Status.APPROVED
        )
        resp = self.patch(f"/api/v1/competitions/{comp.pk}", {"location_id": venue.pk}, user=organizer)
        self.assertEqual(resp.status_code, 200)
        comp.refresh_from_db()
        self.assertEqual(comp.status, Competition.Status.PENDING_APPROVAL)

    def test_a_patch_that_blanks_every_title_is_refused(self):
        resp = self.patch(
            f"/api/v1/competitions/{self.comp.pk}", {"title": {"ru": "", "kk": "", "en": ""}}, user=self.owner
        )
        self.assertEqual(resp.status_code, 422)
        self.comp.refresh_from_db()
        self.assertEqual(self.comp.title_ru, "Race")

    def test_a_patch_that_puts_the_end_before_the_start_is_refused(self):
        self.comp.date_end = self.comp.date_start
        self.comp.save()
        before = self.comp.date_start
        for change in ({"date_end": str(before - timedelta(days=1))}, {"date_start": str(before + timedelta(days=1))}):
            with self.subTest(change=change):
                resp = self.patch(f"/api/v1/competitions/{self.comp.pk}", change, user=self.owner)
                self.assertEqual(resp.status_code, 422)
                self.comp.refresh_from_db()
                self.assertEqual((self.comp.date_start, self.comp.date_end), (before, before))

    def test_a_patched_link_must_be_a_web_address(self):
        resp = self.patch(
            f"/api/v1/competitions/{self.comp.pk}", {"url_announcement": "javascript:alert(1)"}, user=self.owner
        )
        self.assertEqual(resp.status_code, 422)
        self.comp.refresh_from_db()
        self.assertNotIn("javascript", self.comp.url_announcement)

    def test_owner_can_update(self):
        resp = self.patch(
            f"/api/v1/competitions/{self.comp.pk}",
            {"title": {"ru": "New Title", "kk": "", "en": ""}},
            user=self.owner,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["title"]["ru"], "New Title")

    def test_stranger_forbidden(self):
        resp = self.patch(
            f"/api/v1/competitions/{self.comp.pk}",
            {"title": {"ru": "Hacked", "kk": "", "en": ""}},
            user=self.stranger,
        )
        self.assertEqual(resp.status_code, 403)

    def test_stranger_gets_404_for_pending_competition(self):
        pending = _competition(submitted_by=self.owner, status=Competition.Status.PENDING_APPROVAL)
        resp = self.patch(
            f"/api/v1/competitions/{pending.pk}",
            {"title": {"ru": "X", "kk": "", "en": ""}},
            user=self.stranger,
        )
        self.assertEqual(resp.status_code, 404)

    def test_admin_can_update(self):
        resp = self.patch(
            f"/api/v1/competitions/{self.comp.pk}",
            {"title": {"ru": "Admin Title", "kk": "", "en": ""}},
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 200)

    def test_owner_can_replace_disciplines(self):
        cat = DisciplineCategory.objects.create(name="Road")
        d1 = Discipline.objects.create(name="Road Race", category=cat)
        d2 = Discipline.objects.create(name="Gravel", category=cat)
        self.comp.disciplines.set([d1])
        resp = self.patch(
            f"/api/v1/competitions/{self.comp.pk}",
            {"discipline_ids": [d2.pk]},
            user=self.owner,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["discipline_ids"], [d2.pk])
        self.assertEqual(list(self.comp.disciplines.values_list("pk", flat=True)), [d2.pk])

    def test_any_patch_moves_the_events_edit_time(self):
        """The sitemap dates an event by it (#348), the many-to-many edits included."""
        cat = DisciplineCategory.objects.create(name="Road")
        road_race = Discipline.objects.create(name="Road Race", category=cat)
        for body in ({"title": {"ru": "Moved", "kk": "", "en": ""}}, {"discipline_ids": [road_race.pk]}):
            with self.subTest(body=list(body)):
                Competition.objects.filter(pk=self.comp.pk).update(updated_at=None)
                resp = self.patch(f"/api/v1/competitions/{self.comp.pk}", body, user=self.owner)
                self.assertEqual(resp.status_code, 200)
                self.comp.refresh_from_db()
                self.assertIsNotNone(self.comp.updated_at)

    def test_patch_can_clear_disciplines(self):
        cat = DisciplineCategory.objects.create(name="Road")
        d1 = Discipline.objects.create(name="Road Race", category=cat)
        self.comp.disciplines.set([d1])
        resp = self.patch(
            f"/api/v1/competitions/{self.comp.pk}",
            {"discipline_ids": []},
            user=self.owner,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["discipline_ids"], [])

    def test_patch_omitting_disciplines_keeps_them(self):
        cat = DisciplineCategory.objects.create(name="Road")
        d1 = Discipline.objects.create(name="Road Race", category=cat)
        self.comp.disciplines.set([d1])
        resp = self.patch(
            f"/api/v1/competitions/{self.comp.pk}",
            {"title": {"ru": "Kept", "kk": "", "en": ""}},
            user=self.owner,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(list(self.comp.disciplines.values_list("pk", flat=True)), [d1.pk])

    def test_patch_rejects_unknown_discipline_id(self):
        resp = self.patch(
            f"/api/v1/competitions/{self.comp.pk}",
            {"discipline_ids": [999999]},
            user=self.owner,
        )
        self.assertEqual(resp.status_code, 404)

    def test_patch_rejects_null_disciplines(self):
        cat = DisciplineCategory.objects.create(name="Road")
        d1 = Discipline.objects.create(name="Road Race", category=cat)
        self.comp.disciplines.set([d1])
        resp = self.patch(
            f"/api/v1/competitions/{self.comp.pk}",
            {"discipline_ids": None},
            user=self.owner,
        )
        self.assertEqual(resp.status_code, 422)
        # The existing disciplines are left untouched.
        self.assertEqual(list(self.comp.disciplines.values_list("pk", flat=True)), [d1.pk])

    def test_non_admin_cannot_change_visibility(self):
        resp = self.patch(
            f"/api/v1/competitions/{self.comp.pk}",
            {"is_hidden": True},
            user=self.owner,
        )
        self.assertEqual(resp.status_code, 403)

    def test_admin_can_change_visibility(self):
        resp = self.patch(
            f"/api/v1/competitions/{self.comp.pk}",
            {"is_hidden": True},
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["is_hidden"])


class CompetitionDescriptionSanitizeTest(TestCase, ApiTestMixin):
    _DIRTY = (
        "<p>Hi <strong>x</strong></p>"
        '<a href="https://x.com">l</a>'
        '<img src="https://x.com/i.png" alt="a">'
        "<script>alert(1)</script>"
    )

    def setUp(self):
        self.admin = _user("desc_adm", role=User.Role.ADMIN)
        self.organizer = _user("desc_org", role=User.Role.ORGANIZER)

    def test_create_sanitizes_description(self):
        resp = self.post(
            "/api/v1/competitions/",
            {
                "title": {"ru": "Desc Race", "kk": "", "en": ""},
                "description": {"ru": self._DIRTY, "kk": "", "en": ""},
                "date_start": "2026-07-01",
            },
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 201)
        desc = resp.json()["description"]["ru"]
        self.assertIn("<strong>x</strong>", desc)
        self.assertIn('href="https://x.com"', desc)
        self.assertIn("<img", desc)  # images allowed for competition descriptions
        self.assertNotIn("<script", desc)

    def test_patch_sanitizes_description(self):
        comp = _competition(submitted_by=self.organizer)
        resp = self.patch(
            f"/api/v1/competitions/{comp.pk}",
            {"description": {"ru": self._DIRTY, "kk": "", "en": ""}},
            user=self.organizer,
        )
        self.assertEqual(resp.status_code, 200)
        desc = resp.json()["description"]["ru"]
        self.assertIn("<img", desc)
        self.assertNotIn("<script", desc)

    def test_create_response_and_reget_sanitize_fallback_locales(self):
        # The canonical column is served as the fallback for empty translations, so every
        # locale of the create response AND a subsequent GET must be sanitized (not just ru).
        resp = self.post(
            "/api/v1/competitions/",
            {
                "title": {"ru": "Fallback Race", "kk": "", "en": ""},
                "description": {"ru": self._DIRTY, "kk": "", "en": ""},
                "date_start": "2026-07-01",
            },
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 201)
        for loc in ("ru", "kk", "en"):
            self.assertNotIn("<script", resp.json()["description"][loc], f"create resp {loc}")
        cid = Competition.objects.get(title_ru="Fallback Race").pk
        got = self.get(f"/api/v1/competitions/{cid}", user=self.admin)
        for loc in ("ru", "kk", "en"):
            self.assertNotIn("<script", got.json()["description"][loc], f"reget {loc}")

    def test_patch_response_sanitizes_fallback_locales(self):
        comp = _competition(submitted_by=self.organizer)
        resp = self.patch(
            f"/api/v1/competitions/{comp.pk}",
            {"description": {"ru": self._DIRTY, "kk": "", "en": ""}},
            user=self.organizer,
        )
        self.assertEqual(resp.status_code, 200)
        for loc in ("ru", "kk", "en"):
            self.assertNotIn("<script", resp.json()["description"][loc], f"patch resp {loc}")

    def test_create_under_non_default_locale_does_not_leak_translation(self):
        # Regression: creating from a kk/en UI must not copy the RU body into the empty
        # kk/en columns (modeltranslation descriptor footgun in _apply_localized).
        resp = self.post(
            in_language("/api/v1/competitions/", "en"),
            {
                "title": {"ru": "Iso Race", "kk": "", "en": ""},
                "description": {"ru": "<p>only ru</p>", "kk": "", "en": ""},
                "date_start": "2026-07-01",
            },
            user=self.admin,
            HTTP_ACCEPT_LANGUAGE="en",
        )
        self.assertEqual(resp.status_code, 201)
        comp = Competition.objects.get(title_ru="Iso Race")
        self.assertIn("<p>only ru</p>", comp.description_ru)
        self.assertFalse(comp.description_kk)
        self.assertFalse(comp.description_en)

    def test_create_rejects_oversized_description(self):
        from cycling_site.richtext import MAX_RICH_TEXT_LENGTH

        resp = self.post(
            "/api/v1/competitions/",
            {
                "title": {"ru": "Big", "kk": "", "en": ""},
                "description": {"ru": "a" * (MAX_RICH_TEXT_LENGTH + 1), "kk": "", "en": ""},
                "date_start": "2026-07-01",
            },
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 422)

    def test_patch_rejects_oversized_description(self):
        from cycling_site.richtext import MAX_RICH_TEXT_LENGTH

        comp = _competition(submitted_by=self.organizer)
        resp = self.patch(
            f"/api/v1/competitions/{comp.pk}",
            {"description": {"ru": "a" * (MAX_RICH_TEXT_LENGTH + 1), "kk": "", "en": ""}},
            user=self.organizer,
        )
        self.assertEqual(resp.status_code, 422)


class CompetitionDeleteTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.owner = _user("owner", role=User.Role.ORGANIZER)
        self.stranger = _user("stranger", role=User.Role.ORGANIZER)
        # still to come: one that is over is deleted by an admin alone (tests/test_deleting_events_over.py)
        self.comp = _competition(submitted_by=self.owner, date_start=date.today() + timedelta(days=30))

    def test_owner_can_delete(self):
        resp = self.delete(f"/api/v1/competitions/{self.comp.pk}", user=self.owner)
        self.assertEqual(resp.status_code, 204)
        self.comp.refresh_from_db()
        self.assertTrue(self.comp.is_deleted)

    def test_stranger_cannot_delete(self):
        resp = self.delete(f"/api/v1/competitions/{self.comp.pk}", user=self.stranger)
        self.assertEqual(resp.status_code, 403)

    def test_stranger_gets_404_for_pending_competition(self):
        pending = _competition(submitted_by=self.owner, status=Competition.Status.PENDING_APPROVAL)
        resp = self.delete(f"/api/v1/competitions/{pending.pk}", user=self.stranger)
        self.assertEqual(resp.status_code, 404)

    def test_deleted_competition_not_in_list(self):
        self.delete(f"/api/v1/competitions/{self.comp.pk}", user=self.owner)
        resp = self.get("/api/v1/competitions/", user=self.owner)
        self.assertEqual(len(resp.json()), 0)


class CompetitionFavoritesCountTest(TestCase, ApiTestMixin):
    """The event detail says how many members have the event in favorites, as its page does under the star."""

    def setUp(self):
        self.member = _user("fc_member")
        self.event = Competition.objects.create(
            title_ru="Fav", date_start=date(2026, 7, 1), status=Competition.Status.APPROVED
        )
        CompetitionFavorite.objects.create(user=_user("fc_fan"), competition=self.event)

    def test_a_member_reads_how_many_members_have_the_event_in_favorites(self):
        # The caller's own star counts; one on another event does not.
        CompetitionFavorite.objects.create(user=self.member, competition=self.event)
        other = Competition.objects.create(
            title_ru="Other", date_start=date(2026, 7, 2), status=Competition.Status.APPROVED
        )
        CompetitionFavorite.objects.create(user=self.member, competition=other)
        data = self.get(f"/api/v1/competitions/{self.event.pk}", user=self.member).json()
        self.assertEqual(data["favorites_count"], 2)

    def test_a_visitor_and_an_event_not_approved_get_no_count(self):
        self.assertIsNone(self.get(f"/api/v1/competitions/{self.event.pk}").json()["favorites_count"])
        pending = Competition.objects.create(
            title_ru="Pending",
            date_start=date(2026, 7, 1),
            status=Competition.Status.PENDING_APPROVAL,
            submitted_by=self.member,
        )
        data = self.get(f"/api/v1/competitions/{pending.pk}", user=self.member).json()
        self.assertIsNone(data["favorites_count"])


# ---------------------------------------------------------------------------
# Drafts (news)
# ---------------------------------------------------------------------------


class NewsReadApiTest(TestCase, ApiTestMixin):
    """Public reads of the published NewsArticle (list/detail, hide/delete filters); a news
    DraftSubmission must never leak into the article API."""

    def setUp(self):
        self.author = _user("author", role=User.Role.PARTICIPANT)
        self.admin = _user("adm", role=User.Role.ADMIN)
        self.other = _user("other", role=User.Role.PARTICIPANT)

    def test_published_article_visible_to_authenticated_users(self):
        article = _article()
        resp = self.get("/api/v1/news/", user=self.author)
        self.assertIn(article.pk, [d["id"] for d in resp.json()])

    def test_any_user_can_get_published_article(self):
        article = _article()
        resp = self.get(f"/api/v1/news/{article.pk}", user=self.other)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["id"], article.pk)

    def test_anonymous_can_list_published_articles(self):
        article = _article()
        resp = self.get("/api/v1/news/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(article.pk, [d["id"] for d in resp.json()])

    def test_hidden_article_not_in_public_list(self):
        _article(is_hidden=True)
        resp = self.get("/api/v1/news/")
        self.assertEqual(resp.json(), [])

    def test_admin_sees_hidden_article_in_list(self):
        article = _article(is_hidden=True)
        resp = self.get("/api/v1/news/", user=self.admin)
        self.assertIn(article.pk, [d["id"] for d in resp.json()])

    def test_anonymous_can_get_published_article(self):
        article = _article()
        resp = self.get(f"/api/v1/news/{article.pk}")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["id"], article.pk)

    def test_hidden_article_returns_404_for_anonymous(self):
        article = _article(is_hidden=True)
        resp = self.get(f"/api/v1/news/{article.pk}")
        self.assertEqual(resp.status_code, 404)

    def test_news_submission_draft_not_in_article_list(self):
        _draft(self.author)
        resp = self.get("/api/v1/news/")
        self.assertEqual(resp.json(), [])

    def test_article_returns_all_locale_fields(self):
        article = _article(
            title_ru="Title RU",
            title_kk="Title KK",
            title_en="Title EN",
            intro_ru="Intro RU",
            intro_kk="Intro KK",
            intro_en="Intro EN",
            body_ru="Body RU",
            body_kk="Body KK",
            body_en="Body EN",
        )
        resp = self.get(f"/api/v1/news/{article.pk}")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["title"]["ru"], "Title RU")
        self.assertEqual(data["title"]["kk"], "Title KK")
        self.assertEqual(data["title"]["en"], "Title EN")
        self.assertEqual(data["intro"]["ru"], "Intro RU")
        self.assertEqual(data["intro"]["kk"], "Intro KK")
        self.assertEqual(data["intro"]["en"], "Intro EN")
        self.assertEqual(data["body"]["ru"], "Body RU")
        self.assertEqual(data["body"]["kk"], "Body KK")
        self.assertEqual(data["body"]["en"], "Body EN")

    def test_the_list_carries_no_texts_and_reads_none(self):
        """The maintainer, 2026-12-24: a list, or one item -- never every text in one answer."""
        _article(body_ru="Body RU")
        with CaptureQueriesContext(connection) as asked:
            [row] = self.get("/api/v1/news/").json()
        self.assertNotIn("body", row)
        self.assertEqual([query["sql"] for query in asked if "body" in query["sql"]], [])

    def test_article_locale_fields_in_list_response(self):
        _article(title_ru="RU Title", title_kk="KK Title", title_en="EN Title")
        resp = self.get("/api/v1/news/")
        data = resp.json()[0]
        self.assertEqual(data["title"]["ru"], "RU Title")
        self.assertEqual(data["title"]["kk"], "KK Title")
        self.assertEqual(data["title"]["en"], "EN Title")

    def test_invalid_token_returns_401_on_news_endpoint(self):
        # A bad token must 401 on the news router itself (not a different router).
        resp = self.client.get("/api/v1/news/", HTTP_AUTHORIZATION="Bearer bad-token")
        self.assertEqual(resp.status_code, 401)


class NewsArticleCrudTest(TestCase, ApiTestMixin):
    """Admin CRUD for NewsArticle via the API (create/update/soft-delete); body is sanitized and
    size-limited centrally, mirroring the competitions API."""

    def setUp(self):
        self.admin = _user("news_art_adm", role=User.Role.ADMIN)
        self.participant = _user("news_art_part", role=User.Role.PARTICIPANT)

    def _payload(self, **kwargs):
        defaults = {
            "title": {"ru": "Zagolovok", "kk": "Taqyryp", "en": "Headline"},
            "intro": {"ru": "Vstuplenie", "kk": "Kirispe", "en": "Intro line"},
            "body": {
                "ru": "<h2>Razdel</h2><p>Tekst</p>",
                "kk": "<h2>Bolim</h2><p>Maatin</p>",
                "en": "<h2>Section</h2><p>Body text</p>",
            },
        }
        defaults.update(kwargs)
        return defaults

    def test_admin_creates_article(self):
        resp = self.post("/api/v1/news/", self._payload(), user=self.admin)
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertEqual(data["title"]["en"], "Headline")
        self.assertEqual(data["title"]["ru"], "Zagolovok")
        self.assertEqual(data["title"]["kk"], "Taqyryp")
        article = NewsArticle.objects.get(pk=data["id"])
        self.assertEqual(article.published_by_id, self.admin.pk)
        self.assertTrue(article.slug)

    def test_create_rejects_empty_title(self):
        resp = self.post("/api/v1/news/", self._payload(title={"ru": "", "kk": "", "en": ""}), user=self.admin)
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(NewsArticle.objects.count(), 0)

    def test_create_rejects_oversized_title(self):
        # 256 chars > the model's 255 cap: must be a controlled 422, not a DB DataError (500).
        resp = self.post("/api/v1/news/", self._payload(title={"ru": "a" * 256, "kk": "", "en": ""}), user=self.admin)
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(NewsArticle.objects.count(), 0)

    def test_create_rejects_oversized_intro(self):
        resp = self.post("/api/v1/news/", self._payload(intro={"ru": "a" * 501, "kk": "", "en": ""}), user=self.admin)
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(NewsArticle.objects.count(), 0)

    def test_create_accepts_boundary_title(self):
        resp = self.post("/api/v1/news/", self._payload(title={"ru": "a" * 255, "kk": "", "en": ""}), user=self.admin)
        self.assertEqual(resp.status_code, 201)

    def test_update_rejects_oversized_title(self):
        pk = self.post("/api/v1/news/", self._payload(), user=self.admin).json()["id"]
        resp = self.patch(f"/api/v1/news/{pk}", {"title": {"ru": "a" * 256, "kk": "", "en": ""}}, user=self.admin)
        self.assertEqual(resp.status_code, 422)

    def test_update_rejects_blanking_title(self):
        pk = self.post("/api/v1/news/", self._payload(), user=self.admin).json()["id"]
        resp = self.patch(f"/api/v1/news/{pk}", {"title": {"ru": "", "kk": "", "en": ""}}, user=self.admin)
        self.assertEqual(resp.status_code, 422)

    def test_create_rejects_whitespace_only_title(self):
        # A whitespace-only title is truthy but visually empty; it must be rejected, not saved as a
        # blank article with the technical "article" slug.
        resp = self.post("/api/v1/news/", self._payload(title={"ru": "   ", "kk": "", "en": ""}), user=self.admin)
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(NewsArticle.objects.count(), 0)

    def test_update_rejects_whitespace_only_title(self):
        pk = self.post("/api/v1/news/", self._payload(), user=self.admin).json()["id"]
        resp = self.patch(f"/api/v1/news/{pk}", {"title": {"ru": "   ", "kk": " ", "en": ""}}, user=self.admin)
        self.assertEqual(resp.status_code, 422)
        # The stored title is left unchanged by the rejected update.
        self.assertEqual(NewsArticle.objects.get(pk=pk).title_ru, "Zagolovok")

    def test_validation_error_is_localized_by_request_language(self):
        from django.utils.translation import gettext, override

        for loc in ("ru", "kk", "en"):
            with self.subTest(locale=loc):
                resp = self.post(
                    in_language("/api/v1/news/", loc),
                    self._payload(title={"ru": "a" * 256, "kk": "", "en": ""}),
                    user=self.admin,
                    HTTP_ACCEPT_LANGUAGE=loc,
                )
                self.assertEqual(resp.status_code, 422)
                with override(loc):
                    expected = gettext("Title is too long (max %(limit)d characters).") % {"limit": 255}
                self.assertEqual(resp.json()["detail"], expected)

    def test_empty_active_locale_not_overwritten_by_fallback(self):
        # Regression: the canonical column is set via __dict__, so an empty RU locale (the active
        # language) is NOT overwritten with the kk/en fallback through modeltranslation's descriptor.
        pk = self.post(
            "/api/v1/news/",
            self._payload(title={"ru": "", "kk": "Takyryp", "en": "Headline"}),
            user=self.admin,
        ).json()["id"]
        article = NewsArticle.objects.get(pk=pk)
        self.assertEqual(article.title_ru, "")
        self.assertEqual(article.title_kk, "Takyryp")
        self.assertEqual(article.title_en, "Headline")

    def test_created_article_appears_in_api_list(self):
        resp = self.post("/api/v1/news/", self._payload(), user=self.admin)
        pk = resp.json()["id"]
        listed = self.get("/api/v1/news/").json()
        self.assertIn(pk, [d["id"] for d in listed])

    def test_created_article_appears_on_front_list_and_detail(self):
        resp = self.post("/api/v1/news/", self._payload(), user=self.admin)
        pk = resp.json()["id"]
        # Front list page (rendered NewsListView) shows the localized title.
        front = self.client.get(in_language("/ru/news/", "en"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertEqual(front.status_code, 200)
        self.assertContains(front, "Headline")
        # Detail page renders the rich HTML body unescaped.
        detail = self.client.get(in_language(f"/ru/news/articles/{pk}/", "en"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, '<h2 id="section-section">Section</h2>')  # with its anchor
        self.assertContains(detail, "Body text")

    def test_participant_cannot_create_article(self):
        resp = self.post("/api/v1/news/", self._payload(), user=self.participant)
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(NewsArticle.objects.count(), 0)

    def test_anonymous_cannot_create_article(self):
        resp = self.client.post(
            "/api/v1/news/",
            self._payload(),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(NewsArticle.objects.count(), 0)

    def test_body_is_sanitized(self):
        payload = self._payload(
            body={
                "ru": "<p>safe</p><script>alert(1)</script>",
                "kk": '<p onclick="x()">kk</p>',
                "en": '<p>ok</p><a href="javascript:alert(1)">x</a>',
            }
        )
        resp = self.post("/api/v1/news/", payload, user=self.admin)
        self.assertEqual(resp.status_code, 201)
        article = NewsArticle.objects.get(pk=resp.json()["id"])
        self.assertNotIn("<script", article.body_ru)
        self.assertIn("safe", article.body_ru)
        self.assertNotIn("onclick", article.body_kk)
        self.assertNotIn("javascript:", article.body_en)

    def test_create_rejects_oversized_body(self):
        from cycling_site.richtext import MAX_RICH_TEXT_LENGTH

        payload = self._payload(body={"ru": "a" * (MAX_RICH_TEXT_LENGTH + 1), "kk": "", "en": ""})
        resp = self.post("/api/v1/news/", payload, user=self.admin)
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(NewsArticle.objects.count(), 0)

    def test_body_keeps_safe_image(self):
        # Regression: the endpoint must not strip images the model allows (no double, stricter
        # sanitize) -- API and on-site form must store identical markup.
        payload = self._payload(body={"ru": '<p><img src="https://x.com/i.png" alt="a"></p>', "kk": "", "en": ""})
        resp = self.post("/api/v1/news/", payload, user=self.admin)
        self.assertEqual(resp.status_code, 201)
        article = NewsArticle.objects.get(pk=resp.json()["id"])
        self.assertIn("<img", article.body_ru)
        self.assertIn('src="https://x.com/i.png"', article.body_ru)

    def test_hidden_article_not_on_public_front(self):
        resp = self.post("/api/v1/news/", self._payload(is_hidden=True), user=self.admin)
        self.assertEqual(resp.status_code, 201)
        front = self.client.get(in_language("/ru/news/", "en"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertNotContains(front, "Headline")

    def _create(self):
        return self.post("/api/v1/news/", self._payload(), user=self.admin).json()["id"]

    def test_admin_updates_article(self):
        pk = self._create()
        resp = self.patch(f"/api/v1/news/{pk}", {"title": {"ru": "Novyy", "kk": "", "en": "New"}}, user=self.admin)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["title"]["ru"], "Novyy")
        self.assertEqual(NewsArticle.objects.get(pk=pk).title_ru, "Novyy")

    def test_update_sanitizes_body(self):
        pk = self._create()
        resp = self.patch(
            f"/api/v1/news/{pk}",
            {"body": {"ru": "<p>ok</p><script>alert(1)</script>", "kk": "", "en": ""}},
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 200)
        article = NewsArticle.objects.get(pk=pk)
        self.assertIn("ok", article.body_ru)
        self.assertNotIn("<script", article.body_ru.lower())

    def test_update_rejects_oversized_body(self):
        from cycling_site.richtext import MAX_RICH_TEXT_LENGTH

        pk = self._create()
        resp = self.patch(
            f"/api/v1/news/{pk}",
            {"body": {"ru": "a" * (MAX_RICH_TEXT_LENGTH + 1), "kk": "", "en": ""}},
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 422)

    def test_participant_cannot_update_article(self):
        pk = self._create()
        resp = self.patch(f"/api/v1/news/{pk}", {"title": {"ru": "X", "kk": "", "en": ""}}, user=self.participant)
        self.assertEqual(resp.status_code, 403)

    def test_update_missing_returns_404(self):
        resp = self.patch("/api/v1/news/999999", {"title": {"ru": "X", "kk": "", "en": ""}}, user=self.admin)
        self.assertEqual(resp.status_code, 404)

    def test_admin_soft_deletes_article(self):
        pk = self._create()
        self.assertEqual(self.delete(f"/api/v1/news/{pk}", user=self.admin).status_code, 204)
        self.assertTrue(NewsArticle.objects.get(pk=pk).is_deleted)
        self.assertEqual(self.get(f"/api/v1/news/{pk}", user=self.admin).status_code, 404)

    def test_participant_cannot_delete_article(self):
        pk = self._create()
        self.assertEqual(self.delete(f"/api/v1/news/{pk}", user=self.participant).status_code, 403)
        self.assertFalse(NewsArticle.objects.get(pk=pk).is_deleted)


# ---------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------


class LocationListTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.reader = _user("loc_reader", role=User.Role.PARTICIPANT)
        self.admin = _user("loc_list_adm", role=User.Role.ADMIN)

    def _api_location(self, name_ru="City", name_kk="", name_en="", parent_id=None, is_hidden=False):
        payload = {"name": {"ru": name_ru, "kk": name_kk, "en": name_en}, "is_hidden": is_hidden}
        if parent_id is not None:
            payload["parent_id"] = parent_id
        resp = self.post("/api/v1/locations/", payload, user=self.admin)
        self.assertEqual(resp.status_code, 201)
        return resp.json()

    def test_guest_cannot_create_location(self):
        # An unconfirmed user (GUEST) may not propose a location via the API either.
        guest = _user("loc_guest", role=User.Role.GUEST)
        resp = self.post("/api/v1/locations/", {"name": {"ru": "GuestLoc", "kk": "", "en": ""}}, user=guest)
        self.assertEqual(resp.status_code, 403)

    def test_hidden_location_excluded(self):
        before = len(self.get("/api/v1/locations/", user=self.reader).json())
        self._api_location()
        self._api_location(is_hidden=True)
        after = len(self.get("/api/v1/locations/", user=self.reader).json())
        self.assertEqual(after - before, 1)

    def test_include_hidden_ignored_for_non_admin(self):
        before = len(self.get("/api/v1/locations/?include_hidden=true", user=self.reader).json())
        self._api_location()
        hidden = self._api_location(is_hidden=True)
        after = len(self.get("/api/v1/locations/?include_hidden=true", user=self.reader).json())
        self.assertEqual(after - before, 1)
        ids = {d["id"] for d in self.get("/api/v1/locations/?include_hidden=true", user=self.reader).json()}
        self.assertNotIn(hidden["id"], ids)

    def test_include_hidden_works_for_admin(self):
        before = len(self.get("/api/v1/locations/?include_hidden=true", user=self.admin).json())
        self._api_location()
        hidden = self._api_location(is_hidden=True)
        after = len(self.get("/api/v1/locations/?include_hidden=true", user=self.admin).json())
        self.assertEqual(after - before, 2)
        ids = {d["id"] for d in self.get("/api/v1/locations/?include_hidden=true", user=self.admin).json()}
        self.assertIn(hidden["id"], ids)

    def test_tree_nests_children_under_parent(self):
        parent = self._api_location(name_ru="Parent")
        child = self._api_location(name_ru="Child", parent_id=parent["id"])
        resp = self.get("/api/v1/locations/", user=self.reader)
        data = resp.json()
        parent_data = next(d for d in data if d["id"] == parent["id"])
        child_ids = [c["id"] for c in parent_data["children"]]
        self.assertIn(child["id"], child_ids)

    def test_root_nodes_appear_at_top_level(self):
        loc = self._api_location()
        resp = self.get("/api/v1/locations/", user=self.reader)
        top_ids = [d["id"] for d in resp.json()]
        self.assertIn(loc["id"], top_ids)

    def test_deep_tree_nests_correctly(self):
        country = self._api_location(name_ru="Country")
        region = self._api_location(name_ru="Region", parent_id=country["id"])
        city = self._api_location(name_ru="City", parent_id=region["id"])
        resp = self.get("/api/v1/locations/", user=self.reader)
        data = resp.json()
        country_data = next(d for d in data if d["id"] == country["id"])
        region_data = next(d for d in country_data["children"] if d["id"] == region["id"])
        city_ids = [c["id"] for c in region_data["children"]]
        self.assertIn(city["id"], city_ids)

    def test_name_falls_back_to_canonical_when_locale_variants_empty(self):
        # Simulate pre-modeltranslation data: only the canonical `name` column has a value.
        loc = self._api_location()
        with connection.cursor() as cur:
            cur.execute(
                "UPDATE locations_location SET name=%s, name_ru=%s, name_kk=%s, name_en=%s WHERE id=%s",
                ["FallbackCity", "", "", "", loc["id"]],
            )
        resp = self.get("/api/v1/locations/", user=self.reader)
        data = resp.json()
        node = next(d for d in data if d["id"] == loc["id"])
        self.assertEqual(node["name"]["ru"], "FallbackCity")
        self.assertEqual(node["name"]["kk"], "FallbackCity")
        self.assertEqual(node["name"]["en"], "FallbackCity")

    def test_name_falls_back_to_canonical_when_locale_variants_null(self):
        # Pre-migration rows may have NULL (not empty string) in locale columns.
        loc = self._api_location()
        with connection.cursor() as cur:
            cur.execute(
                "UPDATE locations_location SET name=%s, name_ru=NULL, name_kk=NULL, name_en=NULL WHERE id=%s",
                ["NullFallback", loc["id"]],
            )
        resp = self.get("/api/v1/locations/", user=self.reader)
        data = resp.json()
        node = next(d for d in data if d["id"] == loc["id"])
        self.assertEqual(node["name"]["ru"], "NullFallback")
        self.assertEqual(node["name"]["kk"], "NullFallback")
        self.assertEqual(node["name"]["en"], "NullFallback")

    def test_locale_variant_takes_precedence_over_canonical(self):
        loc = self._api_location()
        with connection.cursor() as cur:
            cur.execute(
                "UPDATE locations_location SET name=%s, name_ru=%s, name_kk=%s, name_en=%s WHERE id=%s",
                ["Canonical", "RuName", "", "", loc["id"]],
            )
        resp = self.get("/api/v1/locations/", user=self.reader)
        data = resp.json()
        node = next(d for d in data if d["id"] == loc["id"])
        self.assertEqual(node["name"]["ru"], "RuName")
        self.assertEqual(node["name"]["kk"], "Canonical")
        self.assertEqual(node["name"]["en"], "Canonical")

    def test_anonymous_can_list_locations(self):
        resp = self.get("/api/v1/locations/")
        self.assertEqual(resp.status_code, 200)

    def test_localized_name_in_list_response(self):
        loc = self._api_location(name_ru="City RU", name_kk="City KK", name_en="City EN")
        resp = self.get("/api/v1/locations/", user=self.reader)
        data = next(d for d in resp.json() if d["id"] == loc["id"])
        self.assertEqual(data["name"]["ru"], "City RU")
        self.assertEqual(data["name"]["kk"], "City KK")
        self.assertEqual(data["name"]["en"], "City EN")


class LocationDetailTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.reader = _user("loc_det_reader", role=User.Role.PARTICIPANT)
        self.admin = _user("loc_det_adm", role=User.Role.ADMIN)

    def _api_location(self, name_ru="City", name_kk="", name_en="", parent_id=None, is_hidden=False):
        payload = {"name": {"ru": name_ru, "kk": name_kk, "en": name_en}, "is_hidden": is_hidden}
        if parent_id is not None:
            payload["parent_id"] = parent_id
        resp = self.post("/api/v1/locations/", payload, user=self.admin)
        self.assertEqual(resp.status_code, 201)
        return resp.json()

    def test_get_location(self):
        loc = self._api_location()
        resp = self.get(f"/api/v1/locations/{loc['id']}", user=self.reader)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["id"], loc["id"])

    def test_404_for_missing(self):
        resp = self.get("/api/v1/locations/99999", user=self.reader)
        self.assertEqual(resp.status_code, 404)

    def test_anonymous_can_get_location(self):
        loc = self._api_location()
        resp = self.get(f"/api/v1/locations/{loc['id']}")
        self.assertEqual(resp.status_code, 200)

    def test_localized_name_in_detail_response(self):
        loc = self._api_location(name_ru="City RU", name_kk="City KK", name_en="City EN")
        resp = self.get(f"/api/v1/locations/{loc['id']}", user=self.reader)
        data = resp.json()
        self.assertEqual(data["name"]["ru"], "City RU")
        self.assertEqual(data["name"]["kk"], "City KK")
        self.assertEqual(data["name"]["en"], "City EN")

    def test_hidden_location_returns_404_for_participant(self):
        loc = self._api_location(is_hidden=True)
        resp = self.get(f"/api/v1/locations/{loc['id']}", user=self.reader)
        self.assertEqual(resp.status_code, 404)

    def test_hidden_location_returns_404_for_anonymous(self):
        loc = self._api_location(is_hidden=True)
        resp = self.get(f"/api/v1/locations/{loc['id']}")
        self.assertEqual(resp.status_code, 404)

    def test_hidden_location_accessible_to_admin(self):
        loc = self._api_location(is_hidden=True)
        resp = self.get(f"/api/v1/locations/{loc['id']}", user=self.admin)
        self.assertEqual(resp.status_code, 200)


class LocationCreateTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.admin = _user("adm", role=User.Role.ADMIN)
        self.organizer = _user("org", role=User.Role.ORGANIZER)

    def test_admin_can_create(self):
        resp = self.post(
            "/api/v1/locations/",
            {"name": {"ru": "Almaty RU", "kk": "Almaty RU", "en": "Almaty"}},
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["name"]["ru"], "Almaty RU")

    def test_organizer_creates_approved_venue_under_city(self):
        # Issue #111 + review #2: organizer creates an approved venue (depth 4) under a city.
        city = _city()
        resp = self.post(
            "/api/v1/locations/",
            {"name": {"ru": "City RU", "kk": "", "en": ""}, "parent_id": city.pk},
            user=self.organizer,
        )
        self.assertEqual(resp.status_code, 201)
        loc = Location.objects.get(pk=resp.json()["id"])
        self.assertFalse(loc.is_pending)
        self.assertEqual(loc.depth, 4)

    def test_a_point_is_on_the_globe_and_whole(self):
        city = _city()
        for point in ({"lat": "999", "lng": "10"}, {"lat": "43.2", "lng": "-500"}, {"lat": "43.2"}, {"lng": "76.9"}):
            with self.subTest(point=point):
                resp = self.post(
                    "/api/v1/locations/",
                    {"name": {"ru": "Venue", "kk": "", "en": ""}, "parent_id": city.pk, **point},
                    user=self.organizer,
                )
                self.assertEqual(resp.status_code, 422)
        self.assertFalse(Location.objects.filter(name_ru="Venue").exists())
        resp = self.post(
            "/api/v1/locations/",
            {"name": {"ru": "Venue", "kk": "", "en": ""}, "parent_id": city.pk, "lat": "-90", "lng": "180"},
            user=self.organizer,
        )
        self.assertEqual(resp.status_code, 201)

    def test_organizer_without_city_parent_forbidden(self):
        resp = self.post("/api/v1/locations/", {"name": {"ru": "X", "kk": "", "en": ""}}, user=self.organizer)
        self.assertEqual(resp.status_code, 403)

    def test_organizer_proposes_region_under_country(self):
        # The events agent needs a region for a race in a part of the world the tree lacks; it lands
        # pending, so an organizer can use it at once but nobody else sees it until it is approved.
        country = _location()  # depth 1
        resp = self.post(
            "/api/v1/locations/",
            {"name": {"ru": "New Region", "kk": "", "en": ""}, "parent_id": country.pk},
            user=self.organizer,
        )
        self.assertEqual(resp.status_code, 201)
        loc = Location.objects.get(pk=resp.json()["id"])
        self.assertEqual(loc.depth, 2)
        self.assertTrue(loc.is_pending)

    def test_organizer_proposes_city_under_region(self):
        country = _location()
        region = country.add_child(name="Region", name_ru="Region")
        resp = self.post(
            "/api/v1/locations/",
            {"name": {"ru": "New City", "kk": "", "en": ""}, "parent_id": region.pk},
            user=self.organizer,
        )
        self.assertEqual(resp.status_code, 201)
        loc = Location.objects.get(pk=resp.json()["id"])
        self.assertEqual(loc.depth, 3)
        self.assertTrue(loc.is_pending)

    def test_admin_creates_region_approved(self):
        country = _location()
        resp = self.post(
            "/api/v1/locations/",
            {"name": {"ru": "Admin Region", "kk": "", "en": ""}, "parent_id": country.pk},
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 201)
        self.assertFalse(Location.objects.get(pk=resp.json()["id"]).is_pending)

    def test_participant_cannot_propose_region(self):
        # Geography is organizer+ territory: a participant may still propose a venue, nothing above.
        participant = _user("part", role=User.Role.PARTICIPANT)
        country = _location()
        resp = self.post(
            "/api/v1/locations/",
            {"name": {"ru": "X", "kk": "", "en": ""}, "parent_id": country.pk},
            user=participant,
        )
        self.assertEqual(resp.status_code, 403)

    def test_cannot_build_under_another_users_pending_proposal(self):
        """A pending node is invisible to everyone but its proposer, so nothing may hang off it.

        Answering 404 rather than 403 also stops the endpoint from confirming that the hidden
        proposal exists.
        """
        from locations.models import LocationProposal, add_location_child

        other = _user("other-proposer", role=User.Role.ORGANIZER)
        country = _location()
        hidden_city = add_location_child(
            add_location_child(country, name="R", name_ru="R"), name="Hidden", name_ru="Hidden"
        )
        LocationProposal.objects.create(location=hidden_city, submitted_by=other)

        resp = self.post(
            "/api/v1/locations/",
            {"name": {"ru": "Venue", "kk": "", "en": ""}, "parent_id": hidden_city.pk},
            user=self.organizer,
        )
        self.assertEqual(resp.status_code, 404)
        resp = self.post(f"/api/v1/locations/{hidden_city.pk}/fallback-venue/", {}, user=self.organizer)
        self.assertEqual(resp.status_code, 404)

    def test_node_under_an_invisible_parent_is_not_promoted_to_a_root(self):
        """A branch hidden behind someone else's pending node must not surface as a country.

        The tree is rebuilt from paths, so a child whose parent was filtered out has to be dropped,
        not appended to the roots.
        """
        from locations.models import LocationProposal, add_location_child

        other = _user("tree-proposer", role=User.Role.ORGANIZER)
        country = _location()
        hidden_city = add_location_child(
            add_location_child(country, name="R", name_ru="R"), name="HiddenCity", name_ru="HiddenCity"
        )
        LocationProposal.objects.create(location=hidden_city, submitted_by=other)
        add_location_child(hidden_city, name="DeepVenue", name_ru="DeepVenue")

        roots = self.client.get("/api/v1/locations/").json()
        self.assertNotIn("DeepVenue", [node["name"]["ru"] for node in roots])

    def test_fallback_venue_in_a_pending_city_is_pending_too(self):
        """The agent proposes a city and then asks for its catch-all venue on every run.

        Created bare the venue would be public inside a city nobody else can see, and the branch
        would then hold approved work, which blocks the city's rejection.
        """
        from locations.models import LocationProposal, add_location_child

        country = _location()
        own_city = add_location_child(add_location_child(country, name="R", name_ru="R"), name="Mine", name_ru="Mine")
        LocationProposal.objects.create(location=own_city, submitted_by=self.organizer)

        resp = self.post(f"/api/v1/locations/{own_city.pk}/fallback-venue/", {}, user=self.organizer)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(Location.objects.get(pk=resp.json()["id"]).is_pending)

    def test_venue_under_own_pending_city_stays_pending(self):
        """A venue is only public when the geography above it is.

        Otherwise an organizer could publish a venue inside their own unreviewed city, which leaks
        that city's name through any competition attached to it and blocks its rejection for good.
        """
        from locations.models import LocationProposal, add_location_child

        country = _location()
        own_city = add_location_child(add_location_child(country, name="R", name_ru="R"), name="Mine", name_ru="Mine")
        LocationProposal.objects.create(location=own_city, submitted_by=self.organizer)

        resp = self.post(
            "/api/v1/locations/",
            {"name": {"ru": "Venue", "kk": "", "en": ""}, "parent_id": own_city.pk},
            user=self.organizer,
        )
        self.assertEqual(resp.status_code, 201)
        self.assertTrue(Location.objects.get(pk=resp.json()["id"]).is_pending)

    def test_proposer_can_still_build_under_their_own_pending_city(self):
        from locations.models import LocationProposal, add_location_child

        country = _location()
        own_city = add_location_child(add_location_child(country, name="R", name_ru="R"), name="Mine", name_ru="Mine")
        LocationProposal.objects.create(location=own_city, submitted_by=self.organizer)

        resp = self.post(
            "/api/v1/locations/",
            {"name": {"ru": "Venue", "kk": "", "en": ""}, "parent_id": own_city.pk},
            user=self.organizer,
        )
        self.assertEqual(resp.status_code, 201)
        resp = self.post(f"/api/v1/locations/{own_city.pk}/fallback-venue/", {}, user=self.organizer)
        self.assertEqual(resp.status_code, 200)

    def test_create_with_parent(self):
        parent = _location()
        resp = self.post(
            "/api/v1/locations/",
            {"name": {"ru": "Child RU", "kk": "", "en": ""}, "parent_id": parent.pk},
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["parent_id"], parent.pk)

    def test_invalid_parent_404(self):
        resp = self.post(
            "/api/v1/locations/",
            {"name": {"ru": "X", "kk": "", "en": ""}, "parent_id": 99999},
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 404)


class LocationUpdateTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.admin = _user("adm", role=User.Role.ADMIN)
        self.loc = _location()

    def test_admin_can_update(self):
        resp = self.patch(
            f"/api/v1/locations/{self.loc.pk}",
            {"name": {"ru": "New RU", "kk": "", "en": ""}},
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["name"]["ru"], "New RU")

    def test_a_rename_in_another_language_keeps_each_languages_name(self):
        name = {"ru": "A", "kk": "", "en": "B"}
        for language in ("kk", "en"):
            with self.subTest(language=language):
                resp = self.patch(
                    f"/api/v1/locations/{self.loc.pk}", {"name": name}, user=self.admin, HTTP_ACCEPT_LANGUAGE=language
                )
                self.assertEqual(resp.status_code, 200)
                self.loc.refresh_from_db()
                self.assertEqual((self.loc.name_ru, self.loc.name_kk, self.loc.name_en), ("A", "", "B"))

    def test_a_patch_keeps_the_point_on_the_globe_and_whole(self):
        self.loc.lat, self.loc.lng = 43.2, 76.9
        self.loc.save()
        for change in ({"lat": "95"}, {"lng": "181"}, {"lng": None}):
            with self.subTest(change=change):
                resp = self.patch(f"/api/v1/locations/{self.loc.pk}", change, user=self.admin)
                self.assertEqual(resp.status_code, 422)
        self.loc.refresh_from_db()
        self.assertEqual((float(self.loc.lat), float(self.loc.lng)), (43.2, 76.9))
        resp = self.patch(f"/api/v1/locations/{self.loc.pk}", {"lat": None, "lng": None}, user=self.admin)
        self.assertEqual(resp.status_code, 200)

    def test_system_fallback_cannot_be_unhidden(self):
        region = self.loc.add_child(name="R", name_ru="R")
        city = region.add_child(name="C", name_ru="C")
        fallback = Location.get_or_create_other_location(city)
        resp = self.patch(
            f"/api/v1/locations/{fallback.pk}",
            {"is_hidden": False},
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 409)
        fallback.refresh_from_db()
        self.assertTrue(fallback.is_hidden)


class LocationDeleteTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.admin = _user("adm", role=User.Role.ADMIN)
        self.loc = _location()

    def test_admin_soft_deletes(self):
        resp = self.delete(f"/api/v1/locations/{self.loc.pk}", user=self.admin)
        self.assertEqual(resp.status_code, 204)
        self.loc.refresh_from_db()
        self.assertTrue(self.loc.is_deleted)

    def test_system_fallback_cannot_be_deleted(self):
        region = self.loc.add_child(name="R", name_ru="R")
        city = region.add_child(name="C", name_ru="C")
        fallback = Location.get_or_create_other_location(city)
        resp = self.delete(f"/api/v1/locations/{fallback.pk}", user=self.admin)
        self.assertEqual(resp.status_code, 409)
        fallback.refresh_from_db()
        self.assertFalse(fallback.is_deleted)

    def test_deleted_not_in_list(self):
        before = len(self.get("/api/v1/locations/", user=self.admin).json())
        self.delete(f"/api/v1/locations/{self.loc.pk}", user=self.admin)
        after = len(self.get("/api/v1/locations/", user=self.admin).json())
        self.assertEqual(after, before - 1)

    def test_cannot_delete_node_with_active_subtree(self):
        # Soft-deleting a node with live descendants would orphan them under a vanished ancestor.
        region = self.loc.add_child(name="R", name_ru="R")
        region.add_child(name="C", name_ru="C")
        resp = self.delete(f"/api/v1/locations/{self.loc.pk}", user=self.admin)
        self.assertEqual(resp.status_code, 409)
        self.loc.refresh_from_db()
        self.assertFalse(self.loc.is_deleted)

    def test_cannot_delete_venue_with_competitions(self):
        venue = self.loc.add_child(name="V", name_ru="V")
        _competition(location=venue)
        resp = self.delete(f"/api/v1/locations/{venue.pk}", user=self.admin)
        self.assertEqual(resp.status_code, 409)
        venue.refresh_from_db()
        self.assertFalse(venue.is_deleted)

    def test_can_delete_venue_with_only_soft_deleted_competitions(self):
        # A soft-deleted competition does not keep the venue alive.
        venue = self.loc.add_child(name="VArch", name_ru="VArch")
        _competition(location=venue, is_deleted=True)
        resp = self.delete(f"/api/v1/locations/{venue.pk}", user=self.admin)
        self.assertEqual(resp.status_code, 204)
        venue.refresh_from_db()
        self.assertTrue(venue.is_deleted)


# ---------------------------------------------------------------------------
# Protocol upload (extra coverage for uncovered lines)
# ---------------------------------------------------------------------------


def _html_file(content: bytes = b"<html></html>", name: str = "p.html") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, content, content_type="text/html")


class ProtocolExtraCoverageTest(TestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp()
        self._settings = override_settings(MEDIA_ROOT=self.media_root)
        self._settings.enable()
        self.comp = Competition.objects.create(
            title_ru="Race",
            date_start=date(2026, 7, 1),
            status=Competition.Status.APPROVED,
        )

    def tearDown(self):
        self._settings.disable()
        shutil.rmtree(self.media_root, ignore_errors=True)

    def _post(self, **kwargs):
        data = {
            "competition_token": str(self.comp.upload_token),
            "protocol_type": "absolute",
            "html_file": _html_file(),
        }
        data.update(kwargs)
        return self.client.post("/api/v1/protocols/upload/", data)

    def test_non_html_content_rejected(self):
        resp = self._post(html_file=_html_file(b"not html content at all!", "p.html"))
        self.assertEqual(resp.status_code, 400)

    def test_htm_extension_accepted(self):
        resp = self._post(html_file=_html_file(b"<html></html>", "p.htm"))
        self.assertEqual(resp.status_code, 200)


# ---------------------------------------------------------------------------
# Start-list exchange (StartProtocolMaker -> site -> FinishProtocolGenerator)
# ---------------------------------------------------------------------------


class StartListApiTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.comp = Competition.objects.create(
            title_ru="Race",
            date_start=date(2026, 7, 1),
            status=Competition.Status.APPROVED,
        )
        self.token = str(self.comp.upload_token)

    def _post(self, **kwargs):
        # Auto-increment the revision per call so successive uploads look like a real client
        # (strictly-increasing counter); tests override client_revision explicitly when needed.
        self._rev = getattr(self, "_rev", 0) + 1
        data = {
            "competition_token": self.token,
            "device_id": "dev-a",
            "items": ["1#Ivanov##1#", "2#Petrov##1#"],
            "client_revision": self._rev,
        }
        data.update(kwargs)
        return self.post("/api/v1/start-list/", data)

    def test_upload_creates_row(self):
        resp = self._post()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"device_id": "dev-a", "count": 2, "client_revision": self._rev})
        upload = StartListUpload.objects.get(competition=self.comp, device_id="dev-a")
        self.assertEqual(upload.items, ["1#Ivanov##1#", "2#Petrov##1#"])

    def test_a_line_too_long_is_named_by_its_number(self):
        """The whole list is refused for it, so the organizer has to find it."""
        resp = self._post(items=["1#Ivanov##1#", "2#" + "x" * 2000])
        self.assertEqual((resp.status_code, StartListUpload.objects.count()), (400, 0))
        self.assertIn("Item 2 is too long", resp.json()["detail"])

    def test_same_device_overwrites(self):
        self._post()
        self._post(items=["3#Sidorov##1#"])
        self.assertEqual(StartListUpload.objects.filter(competition=self.comp).count(), 1)
        upload = StartListUpload.objects.get(competition=self.comp, device_id="dev-a")
        self.assertEqual(upload.items, ["3#Sidorov##1#"])

    def test_invalid_token_rejected(self):
        resp = self._post(competition_token=str(uuid.uuid4()))
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(StartListUpload.objects.count(), 0)

    def test_malformed_token_rejected(self):
        # A non-UUID token must be a clean 401, not a 500 from the UUID field's ValidationError.
        resp = self._post(competition_token="not-a-uuid")
        self.assertEqual(resp.status_code, 401)

    def test_blank_device_id_rejected(self):
        resp = self._post(device_id="   ")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(StartListUpload.objects.count(), 0)

    def test_get_merges_all_devices_in_device_order(self):
        self._post(device_id="dev-b", items=["10#B##1#"])
        self._post(device_id="dev-a", items=["1#A##1#", "2#A2##1#"])
        resp = self.get(f"/api/v1/start-list/?competition_token={self.token}")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual([d["device_id"] for d in data["devices"]], ["dev-a", "dev-b"])
        # merged convenience list is concatenated in device-id order
        self.assertEqual(data["items"], ["1#A##1#", "2#A2##1#", "10#B##1#"])

    def test_get_invalid_token_rejected(self):
        resp = self.get(f"/api/v1/start-list/?competition_token={uuid.uuid4()}")
        self.assertEqual(resp.status_code, 401)

    def test_get_empty_when_no_uploads(self):
        resp = self.get(f"/api/v1/start-list/?competition_token={self.token}")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"devices": [], "items": []})

    def test_upload_rejects_too_many_items(self):
        resp = self._post(items=["x"] * 20001)
        self.assertEqual(resp.status_code, 400)

    def test_body_over_byte_cap_is_clean_400(self):
        # ~2.2 MB of ASCII: over the app's body cap but under Django's DATA_UPLOAD_MAX_MEMORY_SIZE,
        # so the handler returns a controlled 400 instead of Django rejecting the body first.
        resp = self._post(items=["x" * 2000 for _ in range(1100)])
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(StartListUpload.objects.count(), 0)

    def test_body_under_byte_cap_accepted(self):
        resp = self._post(items=["x" * 1000 for _ in range(300)])  # ~300 KB body
        self.assertEqual(resp.status_code, 200)

    def test_non_bmp_body_over_cap_is_clean_400(self):
        # Non-BMP (emoji) chars escape to a 12-byte surrogate pair, so the same char count is twice
        # the bytes of Cyrillic; a payload whose real serialized body exceeds the cap (but is under
        # Django's limit) must still be a clean app 400 -- which a char-count estimate would miss.
        from api.endpoints.start_list import _MAX_BODY_BYTES

        emoji_item = chr(0x1F600) * 1000  # 1000 non-BMP chars -> ~12000 serialized bytes
        n = _MAX_BODY_BYTES // 12000 + 5
        resp = self._post(items=[emoji_item] * n)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(StartListUpload.objects.count(), 0)

    def test_non_bmp_body_under_cap_fits_django_limit(self):
        # An accepted non-BMP payload's real serialized body (what the client sends) stays under
        # Django's body limit, so it is never rejected by Django before the handler runs.
        from django.conf import settings

        emoji_item = chr(0x1F600) * 1000
        items = [emoji_item] * 100  # ~1.2 MB serialized, under the cap
        payload = {"competition_token": self.token, "device_id": "dev-a", "items": items, "client_revision": 1}
        wire = json.dumps(payload).encode("utf-8")  # ensure_ascii=True, like the client
        self.assertLessEqual(len(wire), settings.DATA_UPLOAD_MAX_MEMORY_SIZE)
        resp = self.post("/api/v1/start-list/", payload)
        self.assertEqual(resp.status_code, 200)

    def test_newer_revision_overwrites(self):
        self._post(items=["old"], client_revision=1000)
        self._post(items=["new"], client_revision=1005)
        upload = StartListUpload.objects.get(competition=self.comp, device_id="dev-a")
        self.assertEqual(upload.items, ["new"])
        self.assertEqual(upload.client_revision, 1005)

    def test_stale_revision_rejected_and_keeps_newer(self):
        # Reverse-order delivery: the newer snapshot lands first, then a delayed older one arrives.
        # The stale one must be rejected so registrations added after it are not rolled back.
        self._post(items=["a", "b", "c"], client_revision=1005)
        resp = self._post(items=["a"], client_revision=1000)
        self.assertEqual(resp.status_code, 409)
        upload = StartListUpload.objects.get(competition=self.comp, device_id="dev-a")
        self.assertEqual(upload.items, ["a", "b", "c"])  # newer list preserved, not truncated
        self.assertEqual(upload.client_revision, 1005)

    def test_equal_revision_same_items_is_noop(self):
        # A genuine retry (same revision, identical payload) is accepted as a true no-op: the list
        # is unchanged AND updated_at does not move (so a consumer polling it isn't misled).
        import time

        self._post(items=["a", "b"], client_revision=1000)
        before = StartListUpload.objects.get(competition=self.comp, device_id="dev-a").updated_at
        time.sleep(0.01)  # ensure a stray save() would produce a visibly different timestamp
        resp = self._post(items=["a", "b"], client_revision=1000)
        self.assertEqual(resp.status_code, 200)
        after = StartListUpload.objects.get(competition=self.comp, device_id="dev-a")
        self.assertEqual(after.items, ["a", "b"])
        self.assertEqual(after.updated_at, before)

    def test_equal_revision_different_items_conflicts(self):
        # Two different snapshots that collide on the same revision must not silently overwrite.
        self._post(items=["a"], client_revision=1000)
        resp = self._post(items=["b"], client_revision=1000)
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(StartListUpload.objects.get(competition=self.comp, device_id="dev-a").items, ["a"])

    def test_missing_revision_rejected(self):
        # The revision is required; a payload without it is a 422, not a silent last-write-wins.
        resp = self.post(
            "/api/v1/start-list/",
            {"competition_token": self.token, "device_id": "dev-a", "items": ["a"]},
        )
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(StartListUpload.objects.count(), 0)

    def test_nonpositive_revision_rejected(self):
        resp = self._post(client_revision=0)
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(StartListUpload.objects.count(), 0)

    def test_max_bigint_revision_accepted(self):
        resp = self._post(client_revision=2**63 - 1)
        self.assertEqual(resp.status_code, 200)

    def test_revision_above_bigint_rejected_not_500(self):
        # A value past PostgreSQL bigint must be a controlled 422, not a DB range error (500).
        resp = self._post(client_revision=2**63)
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(StartListUpload.objects.count(), 0)

    def test_post_returns_accepted_revision(self):
        resp = self._post(items=["a"], client_revision=42)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["client_revision"], 42)

    def test_get_exposes_device_revision_for_recovery(self):
        # A client that lost its local counter can read the device's current revision from GET and
        # resume from there.
        self._post(items=["a"], client_revision=7)
        data = self.get(f"/api/v1/start-list/?competition_token={self.token}").json()
        dev = next(d for d in data["devices"] if d["device_id"] == "dev-a")
        self.assertEqual(dev["client_revision"], 7)

    def test_stale_409_reports_stored_revision(self):
        # The 409 detail carries the stored revision so a client can recover without a second call.
        self._post(items=["a"], client_revision=1005)
        resp = self._post(items=["a"], client_revision=1000)
        self.assertEqual(resp.status_code, 409)
        self.assertIn("1005", resp.json()["detail"])


class CompetitionLocationConcurrencyTest(TransactionTestCase):
    """Binding a competition to a venue must serialize with deleting / re-levelling that venue, so a
    competition can never end up on a soft-deleted node or one that is no longer a depth-4 venue.
    Driven through the same locked helpers the web/API create/update paths use."""

    def setUp(self):
        self.admin = _user("comp_conc_admin", role=User.Role.ADMIN)
        country = Location.add_root(name="C", name_ru="C")
        self.region = country.add_child(name="R", name_ru="R")
        city = self.region.add_child(name="City", name_ru="City")
        self.venue = city.add_child(name="V", name_ru="V")  # depth-4 venue

    def _create_competition_on_venue(self):
        # Mirrors the create paths: lock + re-validate the location, then save in one transaction.
        with transaction.atomic():
            location = lock_competition_location(self.venue, self.admin, is_admin=True)
            Competition.objects.create(
                title_ru="Race",
                date_start=date(2026, 7, 1),
                status=Competition.Status.APPROVED,
                location=location,
                submitted_by=self.admin,
            )

    def _run(self, fn_a, fn_b):
        from locations.models import LocationConflictError

        barrier = threading.Barrier(2)
        outcomes: dict = {}

        def wrap(key, fn):
            try:
                barrier.wait(timeout=10)
                fn()
                outcomes[key] = "ok"
            except LocationConflictError:
                outcomes[key] = "conflict"
            except Exception as exc:  # surface a real crash as a failure
                outcomes[key] = repr(exc)
            finally:
                connections.close_all()

        threads = {
            "a": threading.Thread(target=wrap, args=("a", fn_a)),
            "b": threading.Thread(target=wrap, args=("b", fn_b)),
        }
        for t in threads.values():
            t.start()
        for t in threads.values():
            t.join(timeout=15)
        self.assertEqual([k for k, t in threads.items() if t.is_alive()], [], "thread hung")
        self.assertEqual(set(outcomes), {"a", "b"}, outcomes)
        for key, outcome in outcomes.items():
            self.assertIn(outcome, ("ok", "conflict"), f"{key} crashed: {outcome}")

    def test_create_vs_delete_never_binds_to_deleted_venue(self):
        self._run(self._create_competition_on_venue, lambda: soft_delete_location(self.venue))
        self.venue.refresh_from_db()
        live_here = Competition.objects.filter(location=self.venue, is_deleted=False).exists()
        self.assertFalse(self.venue.is_deleted and live_here)  # never a live comp on a deleted venue

    def test_create_vs_level_change_keeps_competition_on_a_venue(self):
        # Demote the venue to a city (depth 3) while a competition is being attached to it.
        self._run(self._create_competition_on_venue, lambda: move_location(self.venue, self.region))
        for comp in Competition.objects.filter(is_deleted=False).select_related("location"):
            self.assertEqual(comp.location.depth, 4)  # every live competition still sits on a venue

    def test_update_vs_delete_never_binds_to_deleted_venue(self):
        # An existing competition is re-pointed to a second venue that is being deleted.
        other = self.venue.get_parent().add_child(name="V2", name_ru="V2")  # another depth-4 venue
        comp = Competition.objects.create(
            title_ru="Race", date_start=date(2026, 7, 1), status=Competition.Status.APPROVED, location=self.venue
        )

        def repoint():
            with transaction.atomic():
                comp.location = lock_competition_location(other, self.admin, is_admin=True)
                comp.save(update_fields=["location"])

        self._run(repoint, lambda: soft_delete_location(other))
        other.refresh_from_db()
        comp.refresh_from_db()
        self.assertFalse(other.is_deleted and comp.location_id == other.pk)


class StartListConcurrencyTest(TransactionTestCase):
    """Two parallel first uploads for the same device must not crash (IntegrityError/500) and must
    end with the newer revision stored, never the older one."""

    def setUp(self):
        self.comp = Competition.objects.create(
            title_ru="Race", date_start=date(2026, 7, 1), status=Competition.Status.APPROVED
        )
        self.token = str(self.comp.upload_token)

    def _upload(self, results, name, revision, items):
        try:
            self._barrier.wait(timeout=10)
            # raise_request_exception=False so a server-side crash surfaces as a captured 500
            # response instead of re-raising in the thread (which would skip the assertion).
            resp = Client(raise_request_exception=False).post(
                "/api/v1/start-list/",
                json.dumps(
                    {"competition_token": self.token, "device_id": "dev", "items": items, "client_revision": revision}
                ),
                content_type="application/json",
            )
            results[name] = resp.status_code
        finally:
            connections.close_all()  # release the thread's DB connection so teardown can drop the DB

    def test_concurrent_first_uploads_newer_wins_without_500(self):
        self._barrier = threading.Barrier(2)
        results: dict = {}
        threads = [
            threading.Thread(target=self._upload, args=(results, "older", 1000, ["old"])),
            threading.Thread(target=self._upload, args=(results, "newer", 1005, ["a", "b"])),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15)

        # Both requests completed with a response, and neither crashed with a 500 on the
        # unique-constraint collision.
        self.assertEqual(len(results), 2, results)
        self.assertNotIn(500, results.values())
        # Exactly one row, holding the newer snapshot regardless of arrival order.
        upload = StartListUpload.objects.get(competition=self.comp, device_id="dev")
        self.assertEqual(upload.client_revision, 1005)
        self.assertEqual(upload.items, ["a", "b"])


# ---------------------------------------------------------------------------
# Knowledge article drafts
# ---------------------------------------------------------------------------


class KnowledgeArticlePublicApiTest(TestCase, ApiTestMixin):
    """Public knowledge GET endpoints serve the published KnowledgeArticle (sanitized, with
    hide/delete filters), not the approved DraftSubmission."""

    def setUp(self):
        self.admin = _user("ka_adm", role=User.Role.ADMIN)
        self.visible = KnowledgeArticle.objects.create(title="Visible KA", locale="ru", body="<p>ok</p>")
        self.hidden = KnowledgeArticle.objects.create(title="Hidden KA", locale="ru", is_hidden=True)
        self.deleted = KnowledgeArticle.objects.create(title="Deleted KA", locale="ru", is_deleted=True)

    def test_list_returns_visible_only_for_public(self):
        ids = [a["id"] for a in self.get("/api/v1/knowledge/").json()]
        self.assertIn(self.visible.pk, ids)
        self.assertNotIn(self.hidden.pk, ids)
        self.assertNotIn(self.deleted.pk, ids)

    def test_the_list_carries_no_texts_and_reads_none(self):
        """The maintainer, 2026-12-24: the list answered with the whole knowledge base, 15 MB of it."""
        with CaptureQueriesContext(connection) as asked:
            [row] = self.get("/api/v1/knowledge/").json()
        self.assertEqual(row["title"], "Visible KA")
        self.assertNotIn("body", row)
        self.assertEqual([query["sql"] for query in asked if "body" in query["sql"]], [])
        self.assertEqual(self.get(f"/api/v1/knowledge/{row['id']}").json()["body"], "<p>ok</p>")

    def test_admin_sees_hidden_but_not_deleted(self):
        ids = [a["id"] for a in self.get("/api/v1/knowledge/", user=self.admin).json()]
        self.assertIn(self.hidden.pk, ids)
        self.assertNotIn(self.deleted.pk, ids)

    def test_detail_returns_article(self):
        resp = self.get(f"/api/v1/knowledge/{self.visible.pk}")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["title"], "Visible KA")

    def test_hidden_detail_404_public_but_200_admin(self):
        self.assertEqual(self.get(f"/api/v1/knowledge/{self.hidden.pk}").status_code, 404)
        self.assertEqual(self.get(f"/api/v1/knowledge/{self.hidden.pk}", user=self.admin).status_code, 200)

    def test_deleted_detail_404_even_for_admin(self):
        self.assertEqual(self.get(f"/api/v1/knowledge/{self.deleted.pk}", user=self.admin).status_code, 404)

    def test_body_is_sanitized_in_api(self):
        art = KnowledgeArticle.objects.create(title="Dirty KA", locale="ru", body="<p>ok</p><script>alert(1)</script>")
        self.assertNotIn("<script", self.get(f"/api/v1/knowledge/{art.pk}").json()["body"])

    def test_hide_and_delete_reflected_in_api(self):
        self.assertEqual(self.get(f"/api/v1/knowledge/{self.visible.pk}").status_code, 200)
        self.visible.is_hidden = True
        self.visible.save(update_fields=["is_hidden"])
        self.assertEqual(self.get(f"/api/v1/knowledge/{self.visible.pk}").status_code, 404)


class KnowledgeArticleCreateApiTest(TestCase, ApiTestMixin):
    """Admin create of a KnowledgeArticle (one article per locale, own slug/URL)."""

    def setUp(self):
        self.admin = _user("ka_create_adm", role=User.Role.ADMIN)
        self.participant = _user("ka_create_part", role=User.Role.PARTICIPANT)

    def _payload(self, **kwargs):
        defaults = {
            "title": "Kak polzovatsya",
            "locale": "ru",
            "body": "<h2>Razdel</h2><p>Tekst</p>",
            "category": "Instrumenty",
        }
        defaults.update(kwargs)
        return defaults

    def test_admin_creates_article(self):
        resp = self.post("/api/v1/knowledge/", self._payload(), user=self.admin)
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertEqual(data["title"], "Kak polzovatsya")
        self.assertEqual(data["locale"], "ru")
        self.assertEqual(data["category"], "Instrumenty")
        article = KnowledgeArticle.objects.get(pk=data["id"])
        self.assertEqual(article.published_by_id, self.admin.pk)
        self.assertTrue(article.slug)

    def test_each_locale_is_its_own_article(self):
        ids = set()
        slugs = set()
        for loc in ("ru", "kk", "en"):
            resp = self.post("/api/v1/knowledge/", self._payload(locale=loc, title=f"T {loc}"), user=self.admin)
            self.assertEqual(resp.status_code, 201)
            ids.add(resp.json()["id"])
            slugs.add(resp.json()["slug"])
        self.assertEqual(len(ids), 3)
        self.assertEqual(len(slugs), 3)  # distinct slugs -> distinct URLs per locale

    def test_participant_forbidden(self):
        resp = self.post("/api/v1/knowledge/", self._payload(), user=self.participant)
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(KnowledgeArticle.objects.count(), 0)

    def test_anonymous_unauthorized(self):
        resp = self.post("/api/v1/knowledge/", self._payload())
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(KnowledgeArticle.objects.count(), 0)

    def test_rejects_empty_title(self):
        resp = self.post("/api/v1/knowledge/", self._payload(title="   "), user=self.admin)
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(KnowledgeArticle.objects.count(), 0)

    def test_rejects_unknown_locale(self):
        resp = self.post("/api/v1/knowledge/", self._payload(locale="fr"), user=self.admin)
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(KnowledgeArticle.objects.count(), 0)

    def test_rejects_oversized_title(self):
        # 256 chars > the model's 255 cap: a controlled 422, not a DB DataError (500).
        resp = self.post("/api/v1/knowledge/", self._payload(title="a" * 256), user=self.admin)
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(KnowledgeArticle.objects.count(), 0)

    def test_rejects_oversized_category(self):
        resp = self.post("/api/v1/knowledge/", self._payload(category="a" * 101), user=self.admin)
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(KnowledgeArticle.objects.count(), 0)

    def test_body_is_sanitized_on_create(self):
        resp = self.post(
            "/api/v1/knowledge/",
            self._payload(body="<p>ok</p><script>alert(1)</script>"),
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 201)
        self.assertNotIn("<script", resp.json()["body"])

    def test_hidden_flag_respected(self):
        resp = self.post("/api/v1/knowledge/", self._payload(is_hidden=True), user=self.admin)
        self.assertEqual(resp.status_code, 201)
        self.assertTrue(KnowledgeArticle.objects.get(pk=resp.json()["id"]).is_hidden)


class KnowledgeArticleUpdateApiTest(TestCase, ApiTestMixin):
    """Admin PATCH of a published KnowledgeArticle."""

    def setUp(self):
        self.admin = _user("ka_upd_adm", role=User.Role.ADMIN)
        self.participant = _user("ka_upd_part", role=User.Role.PARTICIPANT)
        self.article = KnowledgeArticle.objects.create(
            title="Original", locale="ru", body="<p>original</p>", category="Cat"
        )

    def test_admin_updates_body(self):
        resp = self.patch(f"/api/v1/knowledge/{self.article.pk}", {"body": "<p>updated body</p>"}, user=self.admin)
        self.assertEqual(resp.status_code, 200)
        self.article.refresh_from_db()
        self.assertIn("updated body", self.article.body)
        self.assertEqual(self.article.title, "Original")  # untouched fields kept

    def test_slug_is_stable_on_title_change(self):
        original_slug = self.article.slug
        resp = self.patch(f"/api/v1/knowledge/{self.article.pk}", {"title": "Renamed"}, user=self.admin)
        self.assertEqual(resp.status_code, 200)
        self.article.refresh_from_db()
        self.assertEqual(self.article.slug, original_slug)
        self.assertEqual(self.article.title, "Renamed")

    def test_body_is_sanitized_on_update(self):
        resp = self.patch(
            f"/api/v1/knowledge/{self.article.pk}",
            {"body": "<p>ok</p><script>alert(1)</script>"},
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("<script", resp.json()["body"])

    def test_hidden_can_be_toggled(self):
        self.patch(f"/api/v1/knowledge/{self.article.pk}", {"is_hidden": True}, user=self.admin)
        self.assertTrue(KnowledgeArticle.objects.get(pk=self.article.pk).is_hidden)

    def test_participant_forbidden(self):
        resp = self.patch(f"/api/v1/knowledge/{self.article.pk}", {"body": "<p>x</p>"}, user=self.participant)
        self.assertEqual(resp.status_code, 403)
        self.article.refresh_from_db()
        self.assertIn("original", self.article.body)

    def test_anonymous_unauthorized(self):
        resp = self.patch(f"/api/v1/knowledge/{self.article.pk}", {"body": "<p>x</p>"})
        self.assertEqual(resp.status_code, 401)

    def test_unknown_article_404(self):
        resp = self.patch("/api/v1/knowledge/999999", {"body": "<p>x</p>"}, user=self.admin)
        self.assertEqual(resp.status_code, 404)

    def test_deleted_article_404(self):
        self.article.is_deleted = True
        self.article.save(update_fields=["is_deleted"])
        resp = self.patch(f"/api/v1/knowledge/{self.article.pk}", {"body": "<p>x</p>"}, user=self.admin)
        self.assertEqual(resp.status_code, 404)

    def test_rejects_blank_title(self):
        resp = self.patch(f"/api/v1/knowledge/{self.article.pk}", {"title": "   "}, user=self.admin)
        self.assertEqual(resp.status_code, 422)

    def test_rejects_unknown_locale(self):
        resp = self.patch(f"/api/v1/knowledge/{self.article.pk}", {"locale": "fr"}, user=self.admin)
        self.assertEqual(resp.status_code, 422)

    def test_rejects_oversized_title(self):
        resp = self.patch(f"/api/v1/knowledge/{self.article.pk}", {"title": "a" * 256}, user=self.admin)
        self.assertEqual(resp.status_code, 422)


class KnowledgeDraftApiTest(TestCase, ApiTestMixin):
    """Participant/organizer draft-submission workflow (admin authors auto-publish)."""

    def setUp(self):
        self.participant = _user("kd_part", role=User.Role.PARTICIPANT)
        self.organizer = _user("kd_org", role=User.Role.ORGANIZER)
        self.admin = _user("kd_adm", role=User.Role.ADMIN)
        self.guest = _user("kd_guest", role=User.Role.GUEST)

    def _payload(self, **kwargs):
        defaults = {"title": "Draft T", "body": "<p>Draft body</p>", "locale": "ru", "category": "Tools"}
        defaults.update(kwargs)
        return defaults

    def test_participant_submits_pending_draft(self):
        resp = self.post("/api/v1/knowledge/drafts/", self._payload(), user=self.participant)
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["status"], DraftSubmission.Status.PENDING)
        # A participant's submission is not published until a manager approves it.
        self.assertEqual(KnowledgeArticle.objects.count(), 0)

    def test_organizer_submits_pending_draft(self):
        resp = self.post("/api/v1/knowledge/drafts/", self._payload(), user=self.organizer)
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["status"], DraftSubmission.Status.PENDING)

    def test_admin_submission_is_auto_published(self):
        resp = self.post("/api/v1/knowledge/drafts/", self._payload(title="Auto Pub"), user=self.admin)
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["status"], DraftSubmission.Status.APPROVED)
        self.assertTrue(KnowledgeArticle.objects.filter(title="Auto Pub", locale="ru").exists())

    def test_guest_role_forbidden(self):
        resp = self.post("/api/v1/knowledge/drafts/", self._payload(), user=self.guest)
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(DraftSubmission.objects.count(), 0)

    def test_anonymous_unauthorized(self):
        resp = self.post("/api/v1/knowledge/drafts/", self._payload())
        self.assertEqual(resp.status_code, 401)

    def test_create_rejects_unknown_locale(self):
        resp = self.post("/api/v1/knowledge/drafts/", self._payload(locale="fr"), user=self.participant)
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(DraftSubmission.objects.count(), 0)

    def test_list_scopes_to_own_for_non_admin(self):
        _draft(self.participant, submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE, title="Mine")
        _draft(self.organizer, submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE, title="Theirs")
        titles = [d["title"] for d in self.get("/api/v1/knowledge/drafts/", user=self.participant).json()]
        self.assertEqual(titles, ["Mine"])

    def test_admin_lists_all_drafts(self):
        _draft(self.participant, submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE, title="Mine")
        _draft(self.organizer, submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE, title="Theirs")
        titles = {d["title"] for d in self.get("/api/v1/knowledge/drafts/", user=self.admin).json()}
        self.assertEqual(titles, {"Mine", "Theirs"})

    def test_get_draft_owner_ok_stranger_forbidden_admin_ok(self):
        draft = _draft(self.participant, submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE)
        self.assertEqual(self.get(f"/api/v1/knowledge/drafts/{draft.pk}", user=self.participant).status_code, 200)
        self.assertEqual(self.get(f"/api/v1/knowledge/drafts/{draft.pk}", user=self.organizer).status_code, 403)
        self.assertEqual(self.get(f"/api/v1/knowledge/drafts/{draft.pk}", user=self.admin).status_code, 200)

    def test_owner_updates_pending_draft(self):
        draft = _draft(self.participant, submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE)
        resp = self.patch(f"/api/v1/knowledge/drafts/{draft.pk}", {"title": "Edited"}, user=self.participant)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["title"], "Edited")

    def test_non_owner_cannot_update(self):
        draft = _draft(self.participant, submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE)
        resp = self.patch(f"/api/v1/knowledge/drafts/{draft.pk}", {"title": "Hax"}, user=self.organizer)
        self.assertEqual(resp.status_code, 403)

    def test_cannot_edit_approved_draft(self):
        draft = _draft(
            self.participant,
            submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE,
            status=DraftSubmission.Status.APPROVED,
        )
        resp = self.patch(f"/api/v1/knowledge/drafts/{draft.pk}", {"title": "Edited"}, user=self.participant)
        self.assertEqual(resp.status_code, 409)

    def test_owner_deletes_pending_draft(self):
        draft = _draft(self.participant, submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE)
        resp = self.delete(f"/api/v1/knowledge/drafts/{draft.pk}", user=self.participant)
        self.assertEqual(resp.status_code, 204)
        self.assertFalse(DraftSubmission.objects.filter(pk=draft.pk).exists())

    def test_cannot_delete_approved_draft(self):
        draft = _draft(
            self.participant,
            submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE,
            status=DraftSubmission.Status.APPROVED,
        )
        resp = self.delete(f"/api/v1/knowledge/drafts/{draft.pk}", user=self.participant)
        self.assertEqual(resp.status_code, 409)


# ---------------------------------------------------------------------------
# Participants
# ---------------------------------------------------------------------------


class ParticipantsAPITest(TestCase, ApiTestMixin):
    def setUp(self):
        self.comp = _competition()

    def test_returns_participants(self):
        _registration(self.comp)
        resp = self.get(f"/api/v1/participants/?competition_token={self.comp.upload_token}")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["competition_id"], self.comp.pk)
        self.assertEqual(len(data["participants"]), 1)

    def test_a_group_is_named_as_the_sites_own_streams_name_it(self):
        category = RegistrationCategory.objects.create(competition=self.comp, name="Kids  #1 (to 12) ")
        _registration(self.comp, category=category)
        data = self.get(f"/api/v1/participants/?competition_token={self.comp.upload_token}").json()
        self.assertEqual([group["name"] for group in data["categories"]], ["Kids 1 (to 12)"])
        self.assertEqual(data["participants"][0]["category_name"], group_name(category))

    def test_an_apostrophe_in_a_relay_carries_no_separator(self):
        stored = {"participant_names": "O&#x27;Neill Sam<BR>Kim &lt;Kay&gt;", "participant_cities": "Val d&#x27;Or<BR>"}
        entry = _registration(self.comp)
        CompetitionRegistration.objects.filter(pk=entry.pk).update(**stored)
        row = self.get(f"/api/v1/participants/?competition_token={self.comp.upload_token}").json()["participants"][0]
        self.assertEqual(row["participant_names"], "O'Neill Sam<BR>Kim &lt;Kay&gt;")
        self.assertEqual(row["participant_cities"], "Val d'Or<BR>")

    def test_no_field_carries_a_separator_or_a_line_too_long_for_a_start_list(self):
        # (the maintainer, 2026-12-24): a "#" parts the fields of the referee programs' lines
        entry = _registration(self.comp)
        entry.team = Team.objects.create(name="Team #1")
        entry.save(update_fields=["team"])
        fields = {"first_name": "An #na", "last_name": "Li#", "city": "#Almaty", "additional_info": "bike # 7"}
        CompetitionRegistration.objects.filter(pk=entry.pk).update(**fields)
        Competition.objects.filter(pk=self.comp.pk).update(title_ru="Race #5")
        address = f"/api/v1/participants/?competition_token={self.comp.upload_token}"
        answer = self.get(address).json()
        row = answer["participants"][0]
        self.assertEqual((row["first_name"], row["last_name"], row["participant_names"]), ("An na", "Li", "Li An na"))
        self.assertEqual((row["city"], row["participant_cities"]), ("Almaty", "Almaty"))
        self.assertEqual((row["team"], row["additional_info"]), ("Team 1", "bike 7"))
        self.assertEqual(answer["competition_title"], "Race 5")
        # one entered before the site refused it: the list would be refused for its line, each member cut to his own
        CompetitionRegistration.objects.filter(pk=entry.pk).update(participant_names=f"{'A' * 3100}<BR>Kim #2")
        row = self.get(address).json()["participants"][0]
        self.assertEqual(row["participant_names"], f"{'A' * 100}<BR>Kim 2")
        # counted as typed, not as stored: a hundred letters are whole, a longer name ends with a whole letter
        CompetitionRegistration.objects.filter(pk=entry.pk).update(
            participant_names=f"{'A' * 98}&amp;B<BR>{'A' * 99}&amp;B"
        )
        row = self.get(address).json()["participants"][0]
        self.assertEqual(row["participant_names"], f"{'A' * 98}&amp;B<BR>{'A' * 99}&amp;")

    def test_invalid_token_returns_401(self):
        resp = self.get("/api/v1/participants/?competition_token=not-a-valid-uuid")
        self.assertEqual(resp.status_code, 401)

    def test_unknown_token_returns_401(self):
        resp = self.get(f"/api/v1/participants/?competition_token={uuid.uuid4()}")
        self.assertEqual(resp.status_code, 401)

    def test_deleted_competition_returns_401(self):
        self.comp.is_deleted = True
        self.comp.save(update_fields=["is_deleted"])
        resp = self.get(f"/api/v1/participants/?competition_token={self.comp.upload_token}")
        self.assertEqual(resp.status_code, 401)

    def test_pending_competition_returns_401(self):
        comp = _competition(status=Competition.Status.PENDING_APPROVAL)
        resp = self.get(f"/api/v1/participants/?competition_token={comp.upload_token}")
        self.assertEqual(resp.status_code, 401)

    def test_unapproved_excluded_when_approval_required(self):
        self.comp.require_approval = True
        self.comp.save(update_fields=["require_approval"])
        _registration(self.comp, is_approved=True)
        _registration(self.comp, is_approved=False, first_name="Unapproved")
        resp = self.get(f"/api/v1/participants/?competition_token={self.comp.upload_token}")
        self.assertEqual(len(resp.json()["participants"]), 1)

    def test_all_returned_when_no_approval_required(self):
        _registration(self.comp, is_approved=False)
        _registration(self.comp, is_approved=True)
        resp = self.get(f"/api/v1/participants/?competition_token={self.comp.upload_token}")
        self.assertEqual(len(resp.json()["participants"]), 2)

    def test_unpaid_excluded_by_default_when_payment_required(self):
        """An old copy of the timing tools cannot tell paid from unpaid, so it keeps the old list."""
        self.comp.require_payment = True
        self.comp.save(update_fields=["require_payment"])
        _registration(self.comp, is_paid=True)
        _registration(self.comp, is_paid=False, first_name="Unpaid")
        resp = self.get(f"/api/v1/participants/?competition_token={self.comp.upload_token}")
        self.assertEqual(len(resp.json()["participants"]), 1)

    def test_unpaid_returned_when_asked_for(self):
        self.comp.require_payment = True
        self.comp.save(update_fields=["require_payment"])
        _registration(self.comp, is_paid=True)
        _registration(self.comp, is_paid=False, first_name="Unpaid")
        resp = self.get(f"/api/v1/participants/?competition_token={self.comp.upload_token}&include_unpaid=true")
        data = resp.json()
        self.assertEqual(len(data["participants"]), 2)
        self.assertTrue(data["require_payment"])
        by_name = {p["first_name"]: p for p in data["participants"]}
        self.assertFalse(by_name["Unpaid"]["is_paid"])
        self.assertTrue(by_name["Ivan"]["is_paid"])

    def test_asking_for_unpaid_changes_nothing_where_payment_is_not_required(self):
        """The flag widens one filter; it must not let through anything else."""
        _registration(self.comp, is_paid=False)
        _registration(self.comp, is_paid=True)
        resp = self.get(f"/api/v1/participants/?competition_token={self.comp.upload_token}&include_unpaid=true")
        data = resp.json()
        self.assertEqual(len(data["participants"]), 2)
        self.assertFalse(data["require_payment"])

    def test_approval_still_filters_when_unpaid_are_asked_for(self):
        """Two gates, one flag: paying is not the same as being let in."""
        self.comp.require_approval = True
        self.comp.require_payment = True
        self.comp.save(update_fields=["require_approval", "require_payment"])
        _registration(self.comp, is_approved=True, is_paid=False, first_name="Unpaid")
        _registration(self.comp, is_approved=False, is_paid=False, first_name="Unapproved")
        resp = self.get(f"/api/v1/participants/?competition_token={self.comp.upload_token}&include_unpaid=true")
        names = [p["first_name"] for p in resp.json()["participants"]]
        self.assertEqual(names, ["Unpaid"])

    def test_a_rejected_entry_is_never_returned_even_with_the_flag(self):
        self.comp.require_payment = True
        self.comp.save(update_fields=["require_payment"])
        _registration(self.comp, is_paid=False, is_rejected=True, first_name="Rejected")
        resp = self.get(f"/api/v1/participants/?competition_token={self.comp.upload_token}&include_unpaid=true")
        self.assertEqual(resp.json()["participants"], [])

    def test_returns_all_groups_even_without_participants(self):
        # Groups (categories) are returned in full so the offline timing tools can sync the group
        # list even before anyone registers for a given group.
        RegistrationCategory.objects.create(competition=self.comp, name="Elite", laps=5, bib_from=1)
        RegistrationCategory.objects.create(competition=self.comp, name="Amateur", laps=3, bib_from=100)
        resp = self.get(f"/api/v1/participants/?competition_token={self.comp.upload_token}")
        self.assertEqual(resp.status_code, 200)
        cats = resp.json()["categories"]
        self.assertEqual([c["name"] for c in cats], ["Elite", "Amateur"])
        self.assertEqual([c["laps"] for c in cats], [5, 3])
        self.assertEqual(len(resp.json()["participants"]), 0)

    def test_groups_include_unused_categories(self):
        used = RegistrationCategory.objects.create(competition=self.comp, name="Used", laps=2, bib_from=1)
        RegistrationCategory.objects.create(competition=self.comp, name="Unused", laps=4, bib_from=50)
        _registration(self.comp, category=used)
        resp = self.get(f"/api/v1/participants/?competition_token={self.comp.upload_token}")
        names = {c["name"] for c in resp.json()["categories"]}
        self.assertEqual(names, {"Used", "Unused"})

    def test_groups_scoped_to_competition(self):
        other = _competition()
        RegistrationCategory.objects.create(competition=other, name="OtherGroup", bib_from=1)
        RegistrationCategory.objects.create(competition=self.comp, name="MineGroup", bib_from=1)
        resp = self.get(f"/api/v1/participants/?competition_token={self.comp.upload_token}")
        self.assertEqual([c["name"] for c in resp.json()["categories"]], ["MineGroup"])

    def test_unused_soft_deleted_group_excluded(self):
        RegistrationCategory.objects.create(competition=self.comp, name="Active", bib_from=1)
        RegistrationCategory.objects.create(competition=self.comp, name="Removed", bib_from=50, is_deleted=True)
        resp = self.get(f"/api/v1/participants/?competition_token={self.comp.upload_token}")
        self.assertEqual([c["name"] for c in resp.json()["categories"]], ["Active"])

    def test_soft_deleted_group_kept_when_a_participant_still_in_it(self):
        # A category removed after someone registered in it must still be returned, so the
        # participant's group name is not lost for the timing tools.
        removed = RegistrationCategory.objects.create(
            competition=self.comp, name="Removed", bib_from=1, is_deleted=True
        )
        _registration(self.comp, category=removed)
        resp = self.get(f"/api/v1/participants/?competition_token={self.comp.upload_token}")
        names = {c["name"] for c in resp.json()["categories"]}
        self.assertIn("Removed", names)


# ---------------------------------------------------------------------------
# Protocol upload (success paths)
# ---------------------------------------------------------------------------


class ProtocolUploadSuccessTest(TestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp()
        self._settings = override_settings(MEDIA_ROOT=self.media_root)
        self._settings.enable()
        self.comp = Competition.objects.create(
            title_ru="Race",
            date_start=date(2026, 7, 1),
            status=Competition.Status.APPROVED,
        )

    def tearDown(self):
        self._settings.disable()
        shutil.rmtree(self.media_root, ignore_errors=True)

    def _post(self, **kwargs):
        data = {
            "competition_token": str(self.comp.upload_token),
            "protocol_type": "absolute",
            "html_file": SimpleUploadedFile("p.html", b"<html></html>", content_type="text/html"),
        }
        data.update(kwargs)
        return self.client.post("/api/v1/protocols/upload/", data)

    def test_success_returns_id_and_hash(self):
        resp = self._post()
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("id", data)
        self.assertIn("file_hash", data)

    def test_invalid_token_returns_401(self):
        resp = self._post(competition_token=str(uuid.uuid4()))
        self.assertEqual(resp.status_code, 401)

    def test_deleted_competition_returns_401(self):
        self.comp.is_deleted = True
        self.comp.save(update_fields=["is_deleted"])
        resp = self._post()
        self.assertEqual(resp.status_code, 401)

    def test_invalid_protocol_type_returns_400(self):
        resp = self._post(protocol_type="invalid")
        self.assertEqual(resp.status_code, 400)

    def test_group_protocol_type_accepted(self):
        resp = self._post(protocol_type="group")
        self.assertEqual(resp.status_code, 200)


# ---------------------------------------------------------------------------
# Disciplines & EventTypes
# ---------------------------------------------------------------------------


class DisciplineListTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.reader = _user("disc_reader", role=User.Role.PARTICIPANT)
        self.cat = DisciplineCategory.objects.create(name="Road", name_ru="Road_ru", name_kk="", name_en="Road")
        self.disc = Discipline.objects.create(
            name="Race", name_ru="Race_ru", name_kk="", name_en="Race", category=self.cat
        )

    def test_returns_categories_with_disciplines(self):
        resp = self.get("/api/v1/disciplines/", user=self.reader)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        cat_data = next((d for d in data if d["id"] == self.cat.pk), None)
        self.assertIsNotNone(cat_data)
        self.assertEqual(cat_data["name"]["ru"], "Road_ru")
        disc_ids = [d["id"] for d in cat_data["disciplines"]]
        self.assertIn(self.disc.pk, disc_ids)
        disc_data = next(d for d in cat_data["disciplines"] if d["id"] == self.disc.pk)
        self.assertEqual(disc_data["name"]["en"], "Race")

    def test_get_single_category(self):
        resp = self.get(f"/api/v1/disciplines/{self.cat.pk}", user=self.reader)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["id"], self.cat.pk)

    def test_404_for_missing_category(self):
        resp = self.get("/api/v1/disciplines/99999", user=self.reader)
        self.assertEqual(resp.status_code, 404)

    def test_anonymous_can_list_disciplines(self):
        resp = self.get("/api/v1/disciplines/")
        self.assertEqual(resp.status_code, 200)

    def test_the_hiking_category_is_seeded_in_all_three_locales(self):
        """Migration 0026: the mountain communities' hikes need a discipline to land in, and the
        agents read this endpoint -- so the category must arrive seeded and fully localized."""
        resp = self.get("/api/v1/disciplines/")
        hiking = next((c for c in resp.json() if c["name"]["en"] == "Hiking"), None)
        self.assertIsNotNone(hiking, "the seeded hiking category should be exposed")
        self.assertTrue(hiking["name"]["ru"])
        self.assertTrue(hiking["name"]["kk"])
        names_en = {d["name"]["en"] for d in hiking["disciplines"]}
        self.assertEqual(names_en, {"Day Hike", "Multi-Day Trek", "Summit Hike", "Other (Hiking)"})
        for discipline in hiking["disciplines"]:
            for locale in ("ru", "kk", "en"):
                self.assertTrue(discipline["name"][locale], f"{discipline['name']} misses {locale}")


class SeededEventTypeNamesTest(TestCase, ApiTestMixin):
    """The seeded types are read by every agent and shown to every visitor, in three locales."""

    def setUp(self):
        self.reader = _user("et_names_reader", role=User.Role.PARTICIPANT)

    def test_the_leisure_type_no_longer_calls_every_outing_a_ride(self):
        """Migration 0027: hikes land in this type, and in English it used to say "Ride"."""
        resp = self.get("/api/v1/event-types/", user=self.reader)
        names_en = {t["name"]["en"] for t in resp.json()}
        self.assertIn("Training / Leisure Outing", names_en)
        self.assertNotIn("Training / Leisure Ride", names_en)

    def test_every_seeded_type_carries_all_three_locales(self):
        for event_type in self.get("/api/v1/event-types/", user=self.reader).json():
            for locale in ("ru", "kk", "en"):
                self.assertTrue(event_type["name"][locale], f"{event_type['name']} misses {locale}")


class EventTypeListTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.reader = _user("et_reader", role=User.Role.PARTICIPANT)
        self.et = EventType.objects.create(name="Stage race", name_ru="Stage_ru", name_kk="", name_en="Stage race")

    def test_returns_event_types(self):
        resp = self.get("/api/v1/event-types/", user=self.reader)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        ids = [d["id"] for d in data]
        self.assertIn(self.et.pk, ids)
        entry = next(d for d in data if d["id"] == self.et.pk)
        self.assertEqual(entry["name"]["ru"], "Stage_ru")
        self.assertEqual(entry["name"]["en"], "Stage race")

    def test_anonymous_can_list_event_types(self):
        resp = self.get("/api/v1/event-types/")
        self.assertEqual(resp.status_code, 200)


# ===========================================================================
# Competition - full locale CRUD + web view verification
# ===========================================================================


class CompetitionLocaleCRUDTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.admin = _user("cl_admin", role=User.Role.ADMIN)
        self.reader = _user("cl_reader", role=User.Role.PARTICIPANT)

    def _create(self, **overrides):
        payload = {
            "title": {"ru": "Title RU", "kk": "Title KK", "en": "Title EN"},
            "description": {"ru": "Desc RU", "kk": "Desc KK", "en": "Desc EN"},
            "date_start": "2026-07-01",
        }
        payload.update(overrides)
        resp = self.post("/api/v1/competitions/", payload, user=self.admin)
        self.assertEqual(resp.status_code, 201)
        return resp.json()["id"]

    def test_detail_returns_all_locale_title_fields(self):
        pk = self._create()
        data = self.get(f"/api/v1/competitions/{pk}", user=self.reader).json()
        self.assertEqual(data["title"]["ru"], "Title RU")
        self.assertEqual(data["title"]["kk"], "Title KK")
        self.assertEqual(data["title"]["en"], "Title EN")

    def test_detail_returns_all_locale_description_fields(self):
        pk = self._create()
        data = self.get(f"/api/v1/competitions/{pk}", user=self.reader).json()
        self.assertEqual(data["description"]["ru"], "Desc RU")
        self.assertEqual(data["description"]["kk"], "Desc KK")
        self.assertEqual(data["description"]["en"], "Desc EN")

    def test_list_returns_all_locale_fields(self):
        pk = self._create()
        entries = self.get("/api/v1/competitions/", user=self.reader).json()
        entry = next(e for e in entries if e["id"] == pk)
        self.assertEqual(entry["title"]["ru"], "Title RU")
        self.assertEqual(entry["title"]["kk"], "Title KK")
        self.assertEqual(entry["title"]["en"], "Title EN")
        self.assertEqual(entry["description"]["ru"], "Desc RU")

    def test_patch_updates_all_locale_title_fields(self):
        pk = self._create()
        self.patch(
            f"/api/v1/competitions/{pk}",
            {"title": {"ru": "New RU", "kk": "New KK", "en": "New EN"}},
            user=self.admin,
        )
        data = self.get(f"/api/v1/competitions/{pk}", user=self.admin).json()
        self.assertEqual(data["title"]["ru"], "New RU")
        self.assertEqual(data["title"]["kk"], "New KK")
        self.assertEqual(data["title"]["en"], "New EN")

    def test_delete_removes_competition_from_api(self):
        pk = self._create()
        self.delete(f"/api/v1/competitions/{pk}", user=self.admin)
        self.assertEqual(self.get(f"/api/v1/competitions/{pk}", user=self.admin).status_code, 404)

    def test_competition_visible_in_web_view_after_api_create(self):
        pk = self._create()
        resp = self.client.get(f"/ru/calendar/{pk}/")
        self.assertEqual(resp.status_code, 200)

    def test_web_form_creates_competition_with_all_locale_fields_visible_via_api(self):
        organizer = _user("wf_org", role=User.Role.ORGANIZER)
        self.client.force_login(organizer)
        self.client.post(
            "/ru/calendar/submit/",
            {
                "title_ru": "Form RU",
                "title_kk": "Form KK",
                "title_en": "Form EN",
                "date_start": "2026-07-01",
            },
        )
        resp = self.get("/api/v1/competitions/", user=organizer)
        entry = next((c for c in resp.json() if c["title"]["ru"] == "Form RU"), None)
        self.assertIsNotNone(entry, "Competition created via web form not visible in API")
        self.assertEqual(entry["title"]["kk"], "Form KK")
        self.assertEqual(entry["title"]["en"], "Form EN")


# ===========================================================================
# Competition - access control: every role x every endpoint
# ===========================================================================


class CompetitionAccessTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.guest = _user("ca_guest", role=User.Role.GUEST)
        self.participant = _user("ca_par", role=User.Role.PARTICIPANT)
        self.organizer = _user("ca_org", role=User.Role.ORGANIZER)
        self.owner = _user("ca_owner", role=User.Role.ORGANIZER)
        self.admin = _user("ca_admin", role=User.Role.ADMIN)
        self.approved = _competition()
        self.hidden = _competition(is_hidden=True)
        self.owned = _competition(submitted_by=self.owner)

    def _payload(self):
        return {
            "title": {"ru": "T", "kk": "", "en": ""},
            "description": {"ru": "", "kk": "", "en": ""},
            "date_start": "2026-07-01",
        }

    # --- GET list ---

    def test_list_anonymous_sees_approved_visible(self):
        resp = self.get("/api/v1/competitions/")
        self.assertEqual(resp.status_code, 200)
        ids = [c["id"] for c in resp.json()]
        self.assertIn(self.approved.pk, ids)
        self.assertNotIn(self.hidden.pk, ids)

    def test_list_participant_does_not_see_hidden(self):
        ids = [c["id"] for c in self.get("/api/v1/competitions/", user=self.participant).json()]
        self.assertNotIn(self.hidden.pk, ids)

    def test_list_admin_sees_hidden(self):
        ids = [c["id"] for c in self.get("/api/v1/competitions/", user=self.admin).json()]
        self.assertIn(self.hidden.pk, ids)

    def test_list_owner_sees_own_hidden(self):
        hidden_owned = _competition(submitted_by=self.owner, is_hidden=True)
        ids = [c["id"] for c in self.get("/api/v1/competitions/", user=self.owner).json()]
        self.assertIn(hidden_owned.pk, ids)

    def test_list_participant_cannot_see_others_pending(self):
        pending = _competition(status=Competition.Status.PENDING_APPROVAL)
        resp = self.get("/api/v1/competitions/?status=pending_approval", user=self.participant)
        ids = [c["id"] for c in resp.json()]
        self.assertNotIn(pending.pk, ids)

    def test_list_owner_sees_own_pending(self):
        pending = _competition(submitted_by=self.owner, status=Competition.Status.PENDING_APPROVAL)
        resp = self.get("/api/v1/competitions/?status=pending_approval", user=self.owner)
        ids = [c["id"] for c in resp.json()]
        self.assertIn(pending.pk, ids)

    def test_list_admin_sees_all_pending(self):
        pending = _competition(status=Competition.Status.PENDING_APPROVAL)
        resp = self.get("/api/v1/competitions/?status=pending_approval", user=self.admin)
        ids = [c["id"] for c in resp.json()]
        self.assertIn(pending.pk, ids)

    # --- GET detail ---

    def test_detail_anonymous_gets_approved_visible(self):
        self.assertEqual(self.get(f"/api/v1/competitions/{self.approved.pk}").status_code, 200)

    def test_detail_anonymous_404_for_hidden(self):
        self.assertEqual(self.get(f"/api/v1/competitions/{self.hidden.pk}").status_code, 404)

    def test_detail_guest_404_for_hidden(self):
        self.assertEqual(self.get(f"/api/v1/competitions/{self.hidden.pk}", user=self.guest).status_code, 404)

    def test_detail_participant_404_for_hidden(self):
        self.assertEqual(self.get(f"/api/v1/competitions/{self.hidden.pk}", user=self.participant).status_code, 404)

    def test_detail_admin_200_for_hidden(self):
        self.assertEqual(self.get(f"/api/v1/competitions/{self.hidden.pk}", user=self.admin).status_code, 200)

    def test_detail_owner_200_for_own_hidden(self):
        hidden_owned = _competition(submitted_by=self.owner, is_hidden=True)
        self.assertEqual(self.get(f"/api/v1/competitions/{hidden_owned.pk}", user=self.owner).status_code, 200)

    def test_detail_non_owner_404_for_pending(self):
        pending = _competition(status=Competition.Status.PENDING_APPROVAL)
        self.assertEqual(self.get(f"/api/v1/competitions/{pending.pk}", user=self.participant).status_code, 404)

    def test_detail_owner_200_for_own_pending(self):
        pending = _competition(submitted_by=self.owner, status=Competition.Status.PENDING_APPROVAL)
        self.assertEqual(self.get(f"/api/v1/competitions/{pending.pk}", user=self.owner).status_code, 200)

    def test_detail_admin_200_for_pending(self):
        pending = _competition(status=Competition.Status.PENDING_APPROVAL)
        self.assertEqual(self.get(f"/api/v1/competitions/{pending.pk}", user=self.admin).status_code, 200)

    def test_detail_token_hidden_from_non_owner(self):
        data = self.get(f"/api/v1/competitions/{self.approved.pk}", user=self.participant).json()
        self.assertIsNone(data["competition_token"])

    def test_detail_token_visible_to_owner(self):
        data = self.get(f"/api/v1/competitions/{self.owned.pk}", user=self.owner).json()
        self.assertIsNotNone(data["competition_token"])

    def test_detail_token_visible_to_admin(self):
        data = self.get(f"/api/v1/competitions/{self.approved.pk}", user=self.admin).json()
        self.assertIsNotNone(data["competition_token"])

    # --- POST create ---

    def test_create_anonymous_returns_401(self):
        self.assertEqual(self.post("/api/v1/competitions/", self._payload()).status_code, 401)

    def test_create_guest_returns_403(self):
        self.assertEqual(self.post("/api/v1/competitions/", self._payload(), user=self.guest).status_code, 403)

    def test_create_participant_returns_403(self):
        self.assertEqual(self.post("/api/v1/competitions/", self._payload(), user=self.participant).status_code, 403)

    def test_create_organizer_returns_201_pending(self):
        resp = self.post("/api/v1/competitions/", self._payload(), user=self.organizer)
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["status"], Competition.Status.PENDING_APPROVAL)

    def test_create_admin_returns_201_approved(self):
        resp = self.post("/api/v1/competitions/", self._payload(), user=self.admin)
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["status"], Competition.Status.APPROVED)

    # --- PATCH update ---

    def test_update_anonymous_returns_401(self):
        self.assertEqual(
            self.patch(f"/api/v1/competitions/{self.approved.pk}", {"url_route": "http://x.com"}).status_code, 401
        )

    def test_update_guest_returns_403(self):
        self.assertEqual(
            self.patch(
                f"/api/v1/competitions/{self.approved.pk}", {"url_route": "http://x.com"}, user=self.guest
            ).status_code,
            403,
        )

    def test_update_participant_returns_403(self):
        self.assertEqual(
            self.patch(
                f"/api/v1/competitions/{self.approved.pk}", {"url_route": "http://x.com"}, user=self.participant
            ).status_code,
            403,
        )

    def test_update_non_owner_organizer_returns_403(self):
        self.assertEqual(
            self.patch(
                f"/api/v1/competitions/{self.approved.pk}", {"url_route": "http://x.com"}, user=self.organizer
            ).status_code,
            403,
        )

    def test_update_owner_returns_200(self):
        self.assertEqual(
            self.patch(
                f"/api/v1/competitions/{self.owned.pk}", {"url_route": "http://x.com"}, user=self.owner
            ).status_code,
            200,
        )

    def test_update_admin_returns_200(self):
        self.assertEqual(
            self.patch(
                f"/api/v1/competitions/{self.approved.pk}", {"url_route": "http://x.com"}, user=self.admin
            ).status_code,
            200,
        )

    def test_update_is_hidden_by_owner_returns_403(self):
        self.assertEqual(
            self.patch(f"/api/v1/competitions/{self.owned.pk}", {"is_hidden": True}, user=self.owner).status_code, 403
        )

    def test_update_is_hidden_by_admin_returns_200(self):
        self.assertEqual(
            self.patch(f"/api/v1/competitions/{self.approved.pk}", {"is_hidden": True}, user=self.admin).status_code,
            200,
        )

    def test_update_participant_owner_returns_200(self):
        """PATCH checks ownership only - a participant who owns a competition in the DB can update it."""
        owned_by_par = _competition(submitted_by=self.participant)
        self.assertEqual(
            self.patch(
                f"/api/v1/competitions/{owned_by_par.pk}", {"url_route": "http://x.com"}, user=self.participant
            ).status_code,
            200,
        )

    # --- DELETE ---

    def test_delete_anonymous_returns_401(self):
        self.assertEqual(self.delete(f"/api/v1/competitions/{self.approved.pk}").status_code, 401)

    def test_delete_guest_returns_403(self):
        self.assertEqual(self.delete(f"/api/v1/competitions/{self.approved.pk}", user=self.guest).status_code, 403)

    def test_delete_participant_returns_403(self):
        self.assertEqual(
            self.delete(f"/api/v1/competitions/{self.approved.pk}", user=self.participant).status_code, 403
        )

    def test_delete_non_owner_organizer_returns_403(self):
        self.assertEqual(self.delete(f"/api/v1/competitions/{self.approved.pk}", user=self.organizer).status_code, 403)

    def test_delete_owner_returns_204(self):
        comp = _competition(submitted_by=self.owner, date_start=date.today() + timedelta(days=30))  # still to come
        self.assertEqual(self.delete(f"/api/v1/competitions/{comp.pk}", user=self.owner).status_code, 204)

    def test_delete_admin_returns_204(self):
        comp = _competition()
        self.assertEqual(self.delete(f"/api/v1/competitions/{comp.pk}", user=self.admin).status_code, 204)


# ===========================================================================
# News article - locale via web form -> API + web view
# ===========================================================================


class NewsLocaleTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.admin = _user("nl_admin", role=User.Role.ADMIN)

    def test_article_created_via_web_form_has_all_locale_fields_in_api(self):
        from datetime import datetime as dt

        self.client.force_login(self.admin)
        self.client.post(
            "/ru/news/articles/create/",
            {
                "title_ru": "Article RU",
                "title_kk": "Article KK",
                "title_en": "Article EN",
                "intro_ru": "Intro RU",
                "intro_kk": "Intro KK",
                "intro_en": "Intro EN",
                "body_ru": "",
                "body_kk": "",
                "body_en": "",
                "published_at": dt.now().strftime("%Y-%m-%dT%H:%M"),
            },
        )
        article = NewsArticle.objects.filter(title_ru="Article RU").first()
        self.assertIsNotNone(article, "Article not created by web form")
        resp = self.get(f"/api/v1/news/{article.pk}", user=self.admin)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["title"]["ru"], "Article RU")
        self.assertEqual(data["title"]["kk"], "Article KK")
        self.assertEqual(data["title"]["en"], "Article EN")
        self.assertEqual(data["intro"]["ru"], "Intro RU")
        self.assertEqual(data["intro"]["kk"], "Intro KK")
        self.assertEqual(data["intro"]["en"], "Intro EN")

    def test_article_created_via_web_form_appears_in_api_list(self):
        from datetime import datetime as dt

        self.client.force_login(self.admin)
        self.client.post(
            "/ru/news/articles/create/",
            {
                "title_ru": "List Article RU",
                "title_kk": "List Article KK",
                "title_en": "List Article EN",
                "intro_ru": "",
                "intro_kk": "",
                "intro_en": "",
                "body_ru": "",
                "body_kk": "",
                "body_en": "",
                "published_at": dt.now().strftime("%Y-%m-%dT%H:%M"),
            },
        )
        article = NewsArticle.objects.filter(title_ru="List Article RU").first()
        self.assertIsNotNone(article)
        ids = [d["id"] for d in self.get("/api/v1/news/").json()]
        self.assertIn(article.pk, ids)

    def test_api_created_article_visible_in_web_view(self):
        article = _article()
        resp = self.client.get(f"/ru/news/articles/{article.pk}/")
        self.assertEqual(resp.status_code, 200)


# ===========================================================================
# News - access control: every role x every endpoint
# ===========================================================================


class NewsAccessTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.guest = _user("na_guest", role=User.Role.GUEST)
        self.participant = _user("na_par", role=User.Role.PARTICIPANT)
        self.other = _user("na_other", role=User.Role.PARTICIPANT)
        self.admin = _user("na_admin", role=User.Role.ADMIN)
        self.article = _article()
        self.hidden_article = _article(is_hidden=True)

    def _payload(self):
        return {"title": {"ru": "T", "kk": "", "en": ""}, "body": {"ru": "<p>B</p>", "kk": "", "en": ""}}

    # --- GET list (NewsArticle) ---

    def test_list_anonymous_sees_public_articles(self):
        resp = self.get("/api/v1/news/")
        self.assertEqual(resp.status_code, 200)
        ids = [d["id"] for d in resp.json()]
        self.assertIn(self.article.pk, ids)

    def test_list_anonymous_excludes_hidden(self):
        ids = [d["id"] for d in self.get("/api/v1/news/").json()]
        self.assertNotIn(self.hidden_article.pk, ids)

    def test_list_guest_excludes_hidden(self):
        ids = [d["id"] for d in self.get("/api/v1/news/", user=self.guest).json()]
        self.assertNotIn(self.hidden_article.pk, ids)

    def test_list_participant_excludes_hidden(self):
        ids = [d["id"] for d in self.get("/api/v1/news/", user=self.participant).json()]
        self.assertNotIn(self.hidden_article.pk, ids)

    def test_list_admin_includes_hidden(self):
        ids = [d["id"] for d in self.get("/api/v1/news/", user=self.admin).json()]
        self.assertIn(self.hidden_article.pk, ids)

    # --- GET detail (NewsArticle) ---

    def test_detail_anonymous_200_for_visible(self):
        self.assertEqual(self.get(f"/api/v1/news/{self.article.pk}").status_code, 200)

    def test_detail_anonymous_404_for_hidden(self):
        self.assertEqual(self.get(f"/api/v1/news/{self.hidden_article.pk}").status_code, 404)

    def test_detail_guest_404_for_hidden(self):
        self.assertEqual(self.get(f"/api/v1/news/{self.hidden_article.pk}", user=self.guest).status_code, 404)

    def test_detail_participant_404_for_hidden(self):
        self.assertEqual(self.get(f"/api/v1/news/{self.hidden_article.pk}", user=self.participant).status_code, 404)

    def test_detail_admin_200_for_hidden(self):
        self.assertEqual(self.get(f"/api/v1/news/{self.hidden_article.pk}", user=self.admin).status_code, 200)

    # --- POST create (NewsArticle, admin-only) ---

    def test_create_anonymous_returns_401(self):
        self.assertEqual(self.post("/api/v1/news/", self._payload()).status_code, 401)

    def test_create_guest_returns_403(self):
        self.assertEqual(self.post("/api/v1/news/", self._payload(), user=self.guest).status_code, 403)

    def test_create_participant_returns_403(self):
        self.assertEqual(self.post("/api/v1/news/", self._payload(), user=self.participant).status_code, 403)

    def test_create_admin_returns_201(self):
        self.assertEqual(self.post("/api/v1/news/", self._payload(), user=self.admin).status_code, 201)

    # --- PATCH update (NewsArticle, admin-only) ---

    def test_update_anonymous_returns_401(self):
        self.assertEqual(self.patch(f"/api/v1/news/{self.article.pk}", {"is_hidden": True}).status_code, 401)

    def test_update_participant_returns_403(self):
        resp = self.patch(f"/api/v1/news/{self.article.pk}", {"is_hidden": True}, user=self.participant)
        self.assertEqual(resp.status_code, 403)

    def test_update_admin_returns_200(self):
        resp = self.patch(f"/api/v1/news/{self.article.pk}", {"is_hidden": True}, user=self.admin)
        self.assertEqual(resp.status_code, 200)

    # --- DELETE (NewsArticle, admin-only, soft) ---

    def test_delete_anonymous_returns_401(self):
        self.assertEqual(self.delete(f"/api/v1/news/{self.article.pk}").status_code, 401)

    def test_delete_participant_returns_403(self):
        self.assertEqual(self.delete(f"/api/v1/news/{self.article.pk}", user=self.participant).status_code, 403)

    def test_delete_admin_returns_204(self):
        self.assertEqual(self.delete(f"/api/v1/news/{self.article.pk}", user=self.admin).status_code, 204)


# ===========================================================================
# Location - access control: every role x every endpoint
# ===========================================================================


class LocationAccessTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.guest = _user("la_guest", role=User.Role.GUEST)
        self.participant = _user("la_par", role=User.Role.PARTICIPANT)
        self.organizer = _user("la_org", role=User.Role.ORGANIZER)
        self.admin = _user("la_admin", role=User.Role.ADMIN)
        self.loc = _location()

    def _create_payload(self):
        return {"name": {"ru": "Loc RU", "kk": "Loc KK", "en": "Loc EN"}}

    # --- GET list (all can read) ---

    def test_list_anonymous_returns_200(self):
        self.assertEqual(self.get("/api/v1/locations/").status_code, 200)

    def test_list_guest_returns_200(self):
        self.assertEqual(self.get("/api/v1/locations/", user=self.guest).status_code, 200)

    def test_list_participant_returns_200(self):
        self.assertEqual(self.get("/api/v1/locations/", user=self.participant).status_code, 200)

    # --- GET detail (all can read) ---

    def test_detail_anonymous_returns_200(self):
        self.assertEqual(self.get(f"/api/v1/locations/{self.loc.pk}").status_code, 200)

    def test_detail_participant_returns_200(self):
        self.assertEqual(self.get(f"/api/v1/locations/{self.loc.pk}", user=self.participant).status_code, 200)

    # --- POST create (ADMIN only) ---

    def test_create_anonymous_returns_401(self):
        self.assertEqual(self.post("/api/v1/locations/", self._create_payload()).status_code, 401)

    def test_create_guest_returns_403(self):
        self.assertEqual(self.post("/api/v1/locations/", self._create_payload(), user=self.guest).status_code, 403)

    def test_create_participant_proposes_pending(self):
        # Issue #111: a participant may create a venue under a city as a pending proposal.
        resp = self.post(
            "/api/v1/locations/", {**self._create_payload(), "parent_id": _city().pk}, user=self.participant
        )
        self.assertEqual(resp.status_code, 201)
        loc = Location.objects.get(pk=resp.json()["id"])
        self.assertTrue(loc.is_pending)
        self.assertEqual(loc.proposal.submitted_by, self.participant)

    def test_create_organizer_creates_approved(self):
        # Issue #111: organizer+ creates an approved venue under a city (no proposal).
        resp = self.post("/api/v1/locations/", {**self._create_payload(), "parent_id": _city().pk}, user=self.organizer)
        self.assertEqual(resp.status_code, 201)
        loc = Location.objects.get(pk=resp.json()["id"])
        self.assertFalse(loc.is_pending)
        self.assertFalse(hasattr(loc, "proposal"))

    def test_create_non_admin_requires_city_parent(self):
        # Review #2: non-admins cannot create root/structural nodes via the API.
        resp = self.post("/api/v1/locations/", self._create_payload(), user=self.organizer)
        self.assertEqual(resp.status_code, 403)

    def test_create_admin_returns_201(self):
        resp = self.post("/api/v1/locations/", self._create_payload(), user=self.admin)
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertEqual(data["name"]["ru"], "Loc RU")
        self.assertEqual(data["name"]["kk"], "Loc KK")
        self.assertEqual(data["name"]["en"], "Loc EN")

    # --- Pending-proposal visibility (issue #111) ---

    def _propose_pending(self):
        resp = self.post(
            "/api/v1/locations/", {**self._create_payload(), "parent_id": _city().pk}, user=self.participant
        )
        self.assertEqual(resp.status_code, 201)
        return resp.json()["id"]

    def _list_ids(self, user=None):
        def collect(nodes):
            ids = set()
            for n in nodes:
                ids.add(n["id"])
                ids |= collect(n.get("children", []))
            return ids

        return collect(self.get("/api/v1/locations/", user=user).json())

    def test_pending_location_hidden_from_anonymous_and_others(self):
        pid = self._propose_pending()
        other = _user("la_other", role=User.Role.PARTICIPANT)
        self.assertNotIn(pid, self._list_ids())
        self.assertNotIn(pid, self._list_ids(user=other))

    def test_pending_location_visible_to_author_and_admin(self):
        pid = self._propose_pending()
        self.assertIn(pid, self._list_ids(user=self.participant))
        self.assertIn(pid, self._list_ids(user=self.admin))

    def test_pending_location_detail_404_for_other_user(self):
        pid = self._propose_pending()
        other = _user("la_other2", role=User.Role.PARTICIPANT)
        self.assertEqual(self.get(f"/api/v1/locations/{pid}").status_code, 404)
        self.assertEqual(self.get(f"/api/v1/locations/{pid}", user=other).status_code, 404)

    def test_pending_location_detail_visible_to_author_and_admin(self):
        pid = self._propose_pending()
        self.assertEqual(self.get(f"/api/v1/locations/{pid}", user=self.participant).status_code, 200)
        self.assertEqual(self.get(f"/api/v1/locations/{pid}", user=self.admin).status_code, 200)

    # --- PATCH update (ADMIN only) ---

    def test_update_anonymous_returns_401(self):
        self.assertEqual(
            self.patch(f"/api/v1/locations/{self.loc.pk}", {"name": {"ru": "X", "kk": "", "en": ""}}).status_code, 401
        )

    def test_update_guest_returns_403(self):
        self.assertEqual(
            self.patch(
                f"/api/v1/locations/{self.loc.pk}", {"name": {"ru": "X", "kk": "", "en": ""}}, user=self.guest
            ).status_code,
            403,
        )

    def test_update_participant_returns_403(self):
        self.assertEqual(
            self.patch(
                f"/api/v1/locations/{self.loc.pk}", {"name": {"ru": "X", "kk": "", "en": ""}}, user=self.participant
            ).status_code,
            403,
        )

    def test_update_organizer_returns_403(self):
        self.assertEqual(
            self.patch(
                f"/api/v1/locations/{self.loc.pk}", {"name": {"ru": "X", "kk": "", "en": ""}}, user=self.organizer
            ).status_code,
            403,
        )

    def test_update_admin_returns_200(self):
        resp = self.patch(
            f"/api/v1/locations/{self.loc.pk}",
            {"name": {"ru": "New RU", "kk": "New KK", "en": "New EN"}},
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["name"]["ru"], "New RU")
        self.assertEqual(data["name"]["kk"], "New KK")
        self.assertEqual(data["name"]["en"], "New EN")

    # --- DELETE (ADMIN only) ---

    def test_delete_anonymous_returns_401(self):
        self.assertEqual(self.delete(f"/api/v1/locations/{self.loc.pk}").status_code, 401)

    def test_delete_guest_returns_403(self):
        loc = _location()
        self.assertEqual(self.delete(f"/api/v1/locations/{loc.pk}", user=self.guest).status_code, 403)

    def test_delete_participant_returns_403(self):
        loc = _location()
        self.assertEqual(self.delete(f"/api/v1/locations/{loc.pk}", user=self.participant).status_code, 403)

    def test_delete_organizer_returns_403(self):
        loc = _location()
        self.assertEqual(self.delete(f"/api/v1/locations/{loc.pk}", user=self.organizer).status_code, 403)

    def test_delete_admin_returns_204(self):
        loc = _location()
        self.assertEqual(self.delete(f"/api/v1/locations/{loc.pk}", user=self.admin).status_code, 204)


# (url, model, extra payload fields) for each per-device timing stream.
_TIMING_STREAMS = [
    ("/api/v1/group-times/", GroupTimesUpload, {}),
    ("/api/v1/finish-times/", FinishTimesUpload, {}),
    ("/api/v1/remote-points/", RemotePointUpload, {"point_number": 1}),
]


class TimingsConcurrencyTest(TransactionTestCase):
    """Concurrent first uploads for timing streams must behave like start-list uploads."""

    def setUp(self):
        self.comp = Competition.objects.create(
            title_ru="Race",
            date_start=date(2026, 7, 1),
            status=Competition.Status.APPROVED,
        )
        self.token = str(self.comp.upload_token)

    def _upload(self, url, extra, results, name, revision, items):
        try:
            self._barrier.wait(timeout=10)
            payload = {"competition_token": self.token, "device_id": "dev", "items": items, "client_revision": revision}
            payload.update(extra)
            resp = Client(raise_request_exception=False).post(
                url,
                json.dumps(payload),
                content_type="application/json",
            )
            results[name] = resp.status_code
        finally:
            connections.close_all()

    def test_concurrent_first_uploads_newer_wins_without_500(self):
        for url, model, extra in _TIMING_STREAMS:
            with self.subTest(url=url):
                model.objects.all().delete()
                self._barrier = threading.Barrier(2)
                results: dict = {}
                threads = [
                    threading.Thread(target=self._upload, args=(url, extra, results, "older", 1000, ["old"])),
                    threading.Thread(target=self._upload, args=(url, extra, results, "newer", 1005, ["a", "b"])),
                ]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join(timeout=15)

                self.assertEqual([t for t in threads if t.is_alive()], [], "thread hung")
                self.assertEqual(len(results), 2, results)
                self.assertNotIn(500, results.values())
                upload = model.objects.get(competition=self.comp, device_id="dev", **extra)
                self.assertEqual(upload.client_revision, 1005)
                self.assertEqual(upload.items, ["a", "b"])


class TimingsApiTest(TestCase, ApiTestMixin):
    """Group / finish / remote-point timing exchange (mirrors the start-list endpoint)."""

    def setUp(self):
        self.comp = Competition.objects.create(
            title_ru="Race",
            date_start=date(2026, 7, 1),
            status=Competition.Status.APPROVED,
        )
        self.token = str(self.comp.upload_token)
        self._rev = 0

    def _post(self, url, **kwargs):
        self._rev += 1
        data = {
            "competition_token": self.token,
            "device_id": "dev-a",
            "items": ["1#0 0:0:1#"],
            "client_revision": self._rev,
        }
        data.update(kwargs)
        return self.post(url, data)

    # -- group times --
    def test_group_upload_and_merge(self):
        self.assertEqual(self._post("/api/v1/group-times/", device_id="dev-b", items=["G2#0 0:0:2#"]).status_code, 200)
        self.assertEqual(self._post("/api/v1/group-times/", device_id="dev-a", items=["G1#0 0:0:1#"]).status_code, 200)
        data = self.get(f"/api/v1/group-times/?competition_token={self.token}").json()
        self.assertEqual([d["device_id"] for d in data["devices"]], ["dev-a", "dev-b"])
        self.assertEqual(data["items"], ["G1#0 0:0:1#", "G2#0 0:0:2#"])

    # -- finish times --
    def test_finish_upload_overwrites_same_device(self):
        self._post("/api/v1/finish-times/")
        self._post("/api/v1/finish-times/", items=["9#0 0:9:9#finish#"])
        self.assertEqual(FinishTimesUpload.objects.filter(competition=self.comp).count(), 1)
        self.assertEqual(
            FinishTimesUpload.objects.get(competition=self.comp, device_id="dev-a").items, ["9#0 0:9:9#finish#"]
        )

    # -- remote points --
    def test_remote_points_merge_per_point_across_devices(self):
        # Two devices time point 1; one device times point 2.
        self.assertEqual(
            self._post("/api/v1/remote-points/", device_id="dev-a", point_number=1, items=["1#0 0:1:0#"]).status_code,
            200,
        )
        self.assertEqual(
            self._post("/api/v1/remote-points/", device_id="dev-b", point_number=1, items=["2#0 0:1:5#"]).status_code,
            200,
        )
        self.assertEqual(
            self._post("/api/v1/remote-points/", device_id="dev-a", point_number=2, items=["1#0 0:2:0#"]).status_code,
            200,
        )
        data = self.get(f"/api/v1/remote-points/?competition_token={self.token}").json()
        self.assertEqual([p["point_number"] for p in data["points"]], [1, 2])
        # point 1 merges both devices (device-id order); point 2 has one device
        self.assertEqual(data["points"][0]["items"], ["1#0 0:1:0#", "2#0 0:1:5#"])
        self.assertEqual(data["points"][1]["items"], ["1#0 0:2:0#"])

    def test_remote_point_number_keys_separate_rows(self):
        self._post("/api/v1/remote-points/", point_number=1)
        self._post("/api/v1/remote-points/", point_number=2)
        self.assertEqual(RemotePointUpload.objects.filter(competition=self.comp, device_id="dev-a").count(), 2)

    def test_remote_requires_point_number(self):
        # point_number is required (>=1) on the remote endpoint.
        resp = self.post(
            "/api/v1/remote-points/",
            {"competition_token": self.token, "device_id": "dev-a", "items": [], "client_revision": 1},
        )
        self.assertEqual(resp.status_code, 422)

    # -- shared behaviour --
    def test_stale_revision_conflict(self):
        self._post("/api/v1/finish-times/", client_revision=5)
        resp = self._post("/api/v1/finish-times/", client_revision=3, items=["x#0 0:0:9#"])
        self.assertEqual(resp.status_code, 409)

    def test_invalid_token_rejected_on_all_streams(self):
        for url in ("/api/v1/group-times/", "/api/v1/finish-times/"):
            self.assertEqual(self._post(url, competition_token=str(uuid.uuid4())).status_code, 401)
        self.assertEqual(
            self._post("/api/v1/remote-points/", competition_token=str(uuid.uuid4()), point_number=1).status_code, 401
        )

    def test_get_empty_streams(self):
        self.assertEqual(
            self.get(f"/api/v1/group-times/?competition_token={self.token}").json(), {"devices": [], "items": []}
        )
        self.assertEqual(self.get(f"/api/v1/remote-points/?competition_token={self.token}").json(), {"points": []})

    # -- compare-and-set invariants shared with /start-list/ (group/finish/remote) --

    def _payload(self, url, *, items, revision, extra):
        data = {"competition_token": self.token, "device_id": "dev-a", "items": items, "client_revision": revision}
        data.update(extra)
        return self.post(url, data)

    def test_same_revision_same_items_is_noop(self):
        # Re-sending the identical snapshot at the same revision (e.g. a background retry) is a
        # no-op: it returns the stored row and does not move updated_at.
        for url, model, extra in _TIMING_STREAMS:
            with self.subTest(url=url):
                model.objects.all().delete()
                items = ["1#0 0:0:1#"]
                self.assertEqual(self._payload(url, items=items, revision=5, extra=extra).status_code, 200)
                row = model.objects.get(competition=self.comp, device_id="dev-a")
                ts = row.updated_at
                resp = self._payload(url, items=items, revision=5, extra=extra)
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(resp.json()["client_revision"], 5)
                row.refresh_from_db()
                self.assertEqual(row.updated_at, ts)  # unchanged: true no-op

    def test_same_revision_different_items_conflicts(self):
        for url, model, extra in _TIMING_STREAMS:
            with self.subTest(url=url):
                model.objects.all().delete()
                self._payload(url, items=["1#0 0:0:1#"], revision=5, extra=extra)
                resp = self._payload(url, items=["2#0 0:0:2#"], revision=5, extra=extra)
                self.assertEqual(resp.status_code, 409)

    def test_stale_revision_409_reports_stored_revision(self):
        # A client that lost its counter recovers the stored revision from the 409 message.
        for url, model, extra in _TIMING_STREAMS:
            with self.subTest(url=url):
                model.objects.all().delete()
                self._payload(url, items=["1#0 0:0:1#"], revision=7, extra=extra)
                resp = self._payload(url, items=["9#0 0:9:9#"], revision=3, extra=extra)
                self.assertEqual(resp.status_code, 409)
                self.assertIn("7", resp.json()["detail"])

    def test_limits_apply_to_all_streams(self):
        from api.endpoints.timings import _MAX_BODY_BYTES

        for url, model, extra in _TIMING_STREAMS:
            with self.subTest(url=url):
                model.objects.all().delete()
                self.assertEqual(self._payload(url, items=["x"] * 20001, revision=1, extra=extra).status_code, 400)
                self.assertEqual(self._payload(url, items=["x" * 2001], revision=1, extra=extra).status_code, 400)
                # Real serialized body over the cap (but under Django's limit) is a clean 400.
                big = ["x" * 2000 for _ in range(_MAX_BODY_BYTES // 2000 + 5)]
                self.assertEqual(self._payload(url, items=big, revision=1, extra=extra).status_code, 400)
                self.assertEqual(model.objects.count(), 0)

    def test_remote_point_number_is_part_of_the_cas_key(self):
        # Same device + same revision but a different point_number is a separate row, not a conflict.
        self._payload("/api/v1/remote-points/", items=["1#0 0:1:0#"], revision=5, extra={"point_number": 1})
        resp = self._payload("/api/v1/remote-points/", items=["1#0 0:2:0#"], revision=5, extra={"point_number": 2})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(RemotePointUpload.objects.filter(competition=self.comp, device_id="dev-a").count(), 2)


# ---------------------------------------------------------------------------
# Live stats (Garmin data field)
# ---------------------------------------------------------------------------


class TimingsPriorityApiTest(TestCase, ApiTestMixin):
    """Each device's priority in the timing exchange, and the online judge's reserved id (#447, FR-030/031)."""

    def setUp(self):
        self.comp = Competition.objects.create(
            title_ru="Race",
            date_start=date(2026, 7, 1),
            status=Competition.Status.APPROVED,
        )
        self.token = str(self.comp.upload_token)

    def _post(self, url, extra, revision, **kwargs):
        data = {"competition_token": self.token, "device_id": "dev-a", "items": ["1#0 0:0:1#"]}
        data.update(extra, client_revision=revision, **kwargs)
        return self.post(url, data)

    def _devices(self, url):
        data = self.get(f"{url}?competition_token={self.token}").json()
        return data["points"][0]["devices"] if "points" in data else data["devices"]

    def test_each_devices_priority_is_kept_and_answered(self):
        for url, _model, extra in _TIMING_STREAMS:
            with self.subTest(url=url):
                self.assertEqual(self._post(url, extra, 1, priority=10).status_code, 200)
                self.assertEqual(self._post(url, extra, 1, device_id="dev-b").status_code, 200)
                devices = self._devices(url)
                self.assertEqual([(d["device_id"], d["priority"]) for d in devices], [("dev-a", 10), ("dev-b", 50)])

    def test_a_newer_revision_carries_a_priority_alone(self):
        for url, model, extra in _TIMING_STREAMS:
            with self.subTest(url=url):
                self._post(url, extra, 1, priority=30)
                self.assertEqual(self._post(url, extra, 2, priority=20).status_code, 200)
                self.assertEqual(model.objects.get(competition=self.comp, device_id="dev-a").priority, 20)

    def test_a_same_revision_resend_changes_no_priority(self):
        for url, model, extra in _TIMING_STREAMS:
            with self.subTest(url=url):
                self._post(url, extra, 1, priority=30)
                self.assertEqual(self._post(url, extra, 1, priority=20).status_code, 200)
                self.assertEqual(model.objects.get(competition=self.comp, device_id="dev-a").priority, 30)

    def test_a_priority_out_of_range_is_refused(self):
        for url, model, extra in _TIMING_STREAMS:
            for priority in (0, 100):
                with self.subTest(url=url, priority=priority):
                    self.assertEqual(self._post(url, extra, 1, priority=priority).status_code, 422)
            self.assertFalse(model.objects.filter(competition=self.comp).exists())

    def test_no_program_may_upload_as_the_online_judge(self):
        for url, model, extra in _TIMING_STREAMS:
            for device in ("online-judge", " online-judge "):
                with self.subTest(url=url, device=device):
                    self.assertEqual(self._post(url, extra, 1, device_id=device).status_code, 400)
            self.assertFalse(model.objects.filter(competition=self.comp).exists())


class LiveStatsApiTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.comp = _competition()
        self.token = str(self.comp.upload_token)
        self.stats = {
            "12": {"place_abs": "3", "qty_abs": "48", "gap_prev_abs": "+0:12", "laps": "3/7"},
            "7": {"place_abs": "DSQ", "qty_abs": "48", "laps": "2/7"},
        }

    def _upload(self, stats=None, token=None):
        return self.post(
            "/api/v1/live-stats/",
            {"competition_token": token or self.token, "stats": self.stats if stats is None else stats},
        )

    def test_upload_then_get_bib(self):
        self.assertEqual(self._upload().status_code, 200)
        resp = self.get(f"/api/v1/live-stats/{self.comp.pk}/12")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["bib"], "12")
        self.assertEqual(data["stats"]["place_abs"], "3")
        self.assertEqual(data["stats"]["laps"], "3/7")
        self.assertIn("updated_at", data)

    def test_get_is_public_no_auth(self):
        self._upload()
        # No Authorization header at all.
        resp = self.client.get(f"/api/v1/live-stats/{self.comp.pk}/7")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["stats"]["place_abs"], "DSQ")

    def test_a_bib_is_found_but_for_spaces_and_leading_zeros_the_very_one_first(self):
        """A phone adds a space after the number typed into the watch field's settings, and the field showed "--"."""
        self._upload(stats={"7": {"place": "1"}, "07": {"place": "2"}, "012": {"place": "3"}, "0": {"place": "4"}})
        asked = {"7": "7", "07": "07", "007": "7", "7%20": "7", "%2012%20": "012", "12": "012", "00": "0"}
        for bib, found in asked.items():
            with self.subTest(bib=bib):
                self.assertEqual(self.get(f"/api/v1/live-stats/{self.comp.pk}/{bib}").json()["bib"], found)
        for missing in ("%20", "70", "1"):
            with self.subTest(bib=missing):
                self.assertEqual(self.get(f"/api/v1/live-stats/{self.comp.pk}/{missing}").status_code, 404)

    def test_participant_pack_fields_survive_upload_and_public_read(self):
        pack_stats = {
            "gap_prev_pack_abs": "+0:35.1",
            "gap_next_pack_abs": "-1:04.2",
            "qty_prev_pack_abs": "100",
            "qty_next_pack_abs": "1",
        }
        self.stats["12"].update(pack_stats)
        self.assertEqual(self._upload().status_code, 200)
        response = self.client.get(f"/api/v1/live-stats/{self.comp.pk}/12")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["stats"], self.stats["12"])
        # A new snapshot omits a missing neighbour; no old pack value may survive.
        self.assertEqual(self._upload(stats={"12": {"place_abs": "1", "laps": "4/7"}}).status_code, 200)
        response = self.client.get(f"/api/v1/live-stats/{self.comp.pk}/12")
        self.assertEqual(response.json()["stats"], {"place_abs": "1", "laps": "4/7"})

    def test_upload_replaces_whole_snapshot(self):
        self._upload()
        self._upload(stats={"99": {"place_abs": "1"}})
        self.assertEqual(self.get(f"/api/v1/live-stats/{self.comp.pk}/12").status_code, 404)
        self.assertEqual(self.get(f"/api/v1/live-stats/{self.comp.pk}/99").status_code, 200)

    def test_invalid_token_401(self):
        self.assertEqual(self._upload(token="not-a-uuid").status_code, 401)
        self.assertEqual(self._upload(token=str(uuid.uuid4())).status_code, 401)

    def test_pending_competition_upload_401(self):
        comp = _competition(status=Competition.Status.PENDING_APPROVAL)
        resp = self.post(
            "/api/v1/live-stats/",
            {"competition_token": str(comp.upload_token), "stats": {"1": {"place_abs": "1"}}},
        )
        self.assertEqual(resp.status_code, 401)

    def test_get_unknown_bib_404(self):
        self._upload()
        self.assertEqual(self.get(f"/api/v1/live-stats/{self.comp.pk}/9999").status_code, 404)

    def test_get_no_snapshot_404(self):
        self.assertEqual(self.get(f"/api/v1/live-stats/{self.comp.pk}/12").status_code, 404)

    def test_get_hidden_competition_404(self):
        self._upload()
        self.comp.is_hidden = True
        self.comp.save(update_fields=["is_hidden"])
        self.assertEqual(self.get(f"/api/v1/live-stats/{self.comp.pk}/12").status_code, 404)

    def test_get_deleted_competition_404(self):
        self._upload()
        self.comp.is_deleted = True
        self.comp.save(update_fields=["is_deleted"])
        self.assertEqual(self.get(f"/api/v1/live-stats/{self.comp.pk}/12").status_code, 404)

    def test_get_pending_competition_404(self):
        self._upload()
        self.comp.status = Competition.Status.PENDING_APPROVAL
        self.comp.save(update_fields=["status"])
        self.assertEqual(self.get(f"/api/v1/live-stats/{self.comp.pk}/12").status_code, 404)

    def test_get_invite_only_competition_is_public(self):
        # The maintainer's choice (2026-10-31): an invite-only race keeps out who is not invited, it
        # is not a secret one -- it can be watched from the roadside -- and a rider's watch reads here.
        self._upload()
        self.comp.invite_only = True
        self.comp.save(update_fields=["invite_only"])
        self.assertEqual(self.get(f"/api/v1/live-stats/{self.comp.pk}/12").status_code, 200)

    def test_non_string_value_rejected_422(self):
        resp = self.post(
            "/api/v1/live-stats/",
            {"competition_token": self.token, "stats": {"12": {"place_abs": 3}}},
        )
        self.assertEqual(resp.status_code, 422)

    def test_oversized_value_400(self):
        resp = self._upload(stats={"12": {"place_abs": "x" * 257}})
        self.assertEqual(resp.status_code, 400)

    def test_too_many_keys_400(self):
        resp = self._upload(stats={"12": {f"k{i}": "v" for i in range(51)}})
        self.assertEqual(resp.status_code, 400)

    def test_empty_snapshot_ok(self):
        resp = self._upload(stats={})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(CompetitionLiveStats.objects.get(competition=self.comp).data, {})


class CompetitionResubmitApiTest(TestCase, ApiTestMixin):
    """POST /competitions/{id}/resubmit sends a rejected competition back for review (owner)."""

    def setUp(self):
        self.author = _user("resub_author", role=User.Role.PARTICIPANT)
        self.stranger = _user("resub_stranger", role=User.Role.PARTICIPANT)
        self.comp = _competition(status=Competition.Status.REJECTED, submitted_by=self.author)

    def _url(self):
        return f"/api/v1/competitions/{self.comp.pk}/resubmit"

    def test_owner_resubmits_rejected_to_pending(self):
        resp = self.post(self._url(), {}, user=self.author)
        self.assertEqual(resp.status_code, 200)
        self.comp.refresh_from_db()
        self.assertEqual(self.comp.status, Competition.Status.PENDING_APPROVAL)

    def test_stranger_cannot_see_or_resubmit(self):
        resp = self.post(self._url(), {}, user=self.stranger)
        self.assertEqual(resp.status_code, 404)  # a rejected comp is invisible to a stranger

    def test_resubmit_non_rejected_conflicts(self):
        Competition.objects.filter(pk=self.comp.pk).update(status=Competition.Status.APPROVED)
        resp = self.post(self._url(), {}, user=self.author)
        self.assertEqual(resp.status_code, 409)

    def test_requires_auth(self):
        self.assertEqual(self.post(self._url(), {}).status_code, 401)


class DeletedCompetitionListingTests(ApiTestMixin, TestCase):
    """Listing deleted competitions, so the import agent stops re-proposing what was thrown away.

    Deleting an unwanted event used to hide it from everyone including the agent, which then
    proposed it again on the next nightly run. The author (the agent) and admins can now list it.
    """

    URL = "/api/v1/competitions/?status=pending_approval&deleted=true"

    def setUp(self):
        self.agent = _user("importer", role=User.Role.ORGANIZER)
        self.other = _user("someone_else", role=User.Role.ORGANIZER)
        self.admin = _user("api_admin", role=User.Role.ADMIN)
        self.thrown_away = _competition(
            title_ru="Thrown away",
            status=Competition.Status.PENDING_APPROVAL,
            submitted_by=self.agent,
            is_deleted=True,
        )
        self.live = _competition(
            title_ru="Still here",
            status=Competition.Status.PENDING_APPROVAL,
            submitted_by=self.agent,
        )

    def _titles(self, resp):
        return [row["title"]["ru"] for row in resp.json()]

    def test_author_sees_its_own_deleted_competition(self):
        resp = self.get(self.URL, self.agent)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self._titles(resp), ["Thrown away"])

    def test_deleted_are_not_mixed_into_the_normal_listing(self):
        resp = self.get("/api/v1/competitions/?status=pending_approval", self.agent)
        self.assertEqual(self._titles(resp), ["Still here"])

    def test_another_author_does_not_see_it(self):
        self.assertEqual(self._titles(self.get(self.URL, self.other)), [])

    def test_admin_sees_every_deleted_competition(self):
        self.assertEqual(self._titles(self.get(self.URL, self.admin)), ["Thrown away"])

    def test_anonymous_is_refused(self):
        self.assertEqual(self.get(self.URL).status_code, 401)

    def test_a_deleted_but_approved_race_is_not_public(self):
        # Without the auth gate this would leak: the public branch lets anyone see approved races.
        _competition(title_ru="Deleted approved", is_deleted=True)
        self.assertEqual(self.get("/api/v1/competitions/?deleted=true").status_code, 401)


class CompetitionCityFieldTests(ApiTestMixin, TestCase):
    """The city of a competition's location, which the import agent compares events by.

    A start venue is too fine a place to judge two events by -- one calendar's named venue and
    another's "other location" are the same race -- so the listing carries the city above it.
    """

    def setUp(self):
        self.user = _user("city_api_user", role=User.Role.ORGANIZER)
        self.country = Location.add_root(name="KZ", name_ru="KZ", name_kk="KZ", name_en="KZ")
        self.region = self.country.add_child(name="Region", name_ru="Region", name_kk="R", name_en="R")
        self.city = self.region.add_child(name="Almaty", name_ru="Almaty", name_kk="A", name_en="A")
        self.venue = self.city.add_child(name="Velodrome", name_ru="Velodrome", name_kk="V", name_en="V")

    def _rows(self):
        resp = self.get("/api/v1/competitions/?status=approved")
        self.assertEqual(resp.status_code, 200)
        return {row["title"]["ru"]: row for row in resp.json()}

    def test_a_venue_reports_the_city_above_it(self):
        _competition(title_ru="At a venue", location=self.venue)
        self.assertEqual(self._rows()["At a venue"]["location_city_id"], self.city.pk)

    def test_a_city_reports_itself(self):
        _competition(title_ru="In a city", location=self.city)
        self.assertEqual(self._rows()["In a city"]["location_city_id"], self.city.pk)

    def test_a_region_has_no_city(self):
        _competition(title_ru="In a region", location=self.region)
        self.assertIsNone(self._rows()["In a region"]["location_city_id"])

    def test_a_competition_without_a_location_has_no_city(self):
        _competition(title_ru="Nowhere", location=None)
        self.assertIsNone(self._rows()["Nowhere"]["location_city_id"])

    def test_listing_resolves_every_city_without_a_query_per_row(self):
        """The city is resolved for the whole page at once; a query per row would not scale."""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        for n in range(3):
            _competition(title_ru=f"Race {n}", location=self.venue)
        # a process's first request also clears the uploads no save took, once an hour (stats.middleware): not a row's
        self.get("/api/v1/competitions/?status=approved")
        with CaptureQueriesContext(connection) as few:
            rows = self.get("/api/v1/competitions/?status=approved").json()
        self.assertEqual({row["location_city_id"] for row in rows}, {self.city.pk})

        for n in range(3, 12):
            _competition(title_ru=f"Race {n}", location=self.venue)
        with CaptureQueriesContext(connection) as many:
            self.get("/api/v1/competitions/?status=approved")
        self.assertEqual(len(many), len(few), "four times the rows must not cost more queries")


class RequestLengthLimitTests(ApiTestMixin, TestCase):
    """A value longer than its column must come back as a 422 naming the field, never as a 500.

    Left unbounded, the schema accepted anything and Postgres refused it inside the INSERT: the
    caller saw a 500 and the maintainer got an error email. A 294-character registration link -- a
    Google form with a Facebook click-id glued on -- did exactly that on two nightly agent runs.
    """

    def setUp(self):
        self.organizer = _user("length-org", role=User.Role.ORGANIZER)

    def _payload(self, **kwargs):
        payload = {
            "title": {"ru": "Race RU", "kk": "", "en": ""},
            "description": {"ru": "", "kk": "", "en": ""},
            "date_start": "2026-07-01",
        }
        payload.update(kwargs)
        return payload

    def _long(self, limit):
        return "https://example.com/x?q=" + "a" * limit

    def test_an_over_long_link_is_refused_with_422(self):
        limit = Competition._meta.get_field("url_registration").max_length
        resp = self.post(
            "/api/v1/competitions/",
            self._payload(url_registration=self._long(limit)),
            user=self.organizer,
        )
        self.assertEqual(resp.status_code, 422, resp.content[:300])
        self.assertIn("url_registration", resp.content.decode())

    def test_every_link_field_is_refused_the_same_way(self):
        limit = Competition._meta.get_field("url_route").max_length
        for name in ("url_route", "url_announcement", "url_registration", "url_regulations", "url_results"):
            with self.subTest(field=name):
                resp = self.post(
                    "/api/v1/competitions/", self._payload(**{name: self._long(limit)}), user=self.organizer
                )
                self.assertEqual(resp.status_code, 422)

    def test_a_link_of_exactly_the_column_length_is_accepted(self):
        """The bound has to be the column's, not one character tighter."""
        limit = Competition._meta.get_field("url_route").max_length
        url = "https://example.com/" + "a" * (limit - len("https://example.com/"))
        self.assertEqual(len(url), limit)
        resp = self.post("/api/v1/competitions/", self._payload(url_route=url), user=self.organizer)
        self.assertEqual(resp.status_code, 201, resp.content[:300])
        self.assertEqual(Competition.objects.get(pk=resp.json()["id"]).url_route, url)

    def test_an_over_long_title_is_refused_in_every_locale(self):
        limit = Competition._meta.get_field("title").max_length
        for locale in ("ru", "kk", "en"):
            with self.subTest(locale=locale):
                title = {"ru": "Race", "kk": "", "en": ""}
                title[locale] = "x" * (limit + 1)
                resp = self.post("/api/v1/competitions/", self._payload(title=title), user=self.organizer)
                self.assertEqual(resp.status_code, 422)

    def test_patching_an_over_long_link_is_refused_too(self):
        """The create path was fixed once before and the patch path was left behind; not again."""
        comp = _competition(submitted_by=self.organizer, status=Competition.Status.PENDING_APPROVAL)
        limit = Competition._meta.get_field("url_route").max_length
        resp = self.patch(
            f"/api/v1/competitions/{comp.pk}",
            {"url_route": self._long(limit)},
            user=self.organizer,
        )
        self.assertEqual(resp.status_code, 422)

    def test_the_declared_limits_still_match_the_columns_they_guard(self):
        """The schema writes the numbers out; this is what stops them drifting from the database.

        Only the columns these aliases actually stand in front of are checked -- asserting against a
        column nothing here bounds would fail the day that column was widened for its own reasons.
        """
        from api import schemas
        from locations.models import Location

        for field in ("url_route", "url_announcement", "url_registration", "url_regulations", "url_results"):
            with self.subTest(field=field):
                self.assertEqual(schemas.MAX_URL_LENGTH, Competition._meta.get_field(field).max_length)
        for model, field in ((Competition, "title"), (Location, "name")):
            with self.subTest(model=model.__name__, field=field):
                self.assertEqual(schemas.MAX_TITLE_LENGTH, model._meta.get_field(field).max_length)
        self.assertEqual(schemas.MAX_PREVIEW_TEXT_LENGTH, Competition._meta.get_field("preview_text").max_length)


class LoneSurrogateTests(ApiTestMixin, TestCase):
    """Half of a UTF-16 pair, as a JSON escape writes it alone ("\\ud83d"), is text no column can store: a 422,
    as the NUL character is, never a 500 on save that every retry of the same snapshot met again."""

    def test_a_lone_surrogate_is_refused_wherever_it_is_sent(self):
        from protocols.models import ProtocolSection
        from trainer.models import TrainerSettings

        author = _user("lone-org", role=User.Role.ORGANIZER)
        comp = _competition(submitted_by=author)
        token = str(comp.upload_token)
        stream = {"competition_token": token, "device_id": "dev-a", "client_revision": 1}
        for method, url, body in (
            ("post", "/api/v1/finish-times/", {**stream, "items": ["7#12:00:01.000#DSQ: fell \ud83d#"]}),
            ("post", "/api/v1/finish-times/", {**stream, "device_id": "dev-\ud83d", "items": []}),
            ("post", "/api/v1/start-list/", {**stream, "items": ["7#Ivanov\ud83d#M40#1#1#1990#team#city##0##"]}),
            ("post", "/api/v1/live-stats/", {"competition_token": token, "stats": {"7": {"place": "1\ud83d"}}}),
            (
                "post",
                f"/api/v1/protocols/competitions/{comp.pk}/sections",
                {"name": {"ru": "Day \ud83d", "kk": "Day", "en": "Day"}},
            ),
            ("put", "/api/v1/virtual-ride/settings", {"settings": {"plan": "a\ud83d"}, "base": 0}),
            ("put", "/api/v1/virtual-ride/settings", {"settings": {"k\ude00": 1}, "base": 0}),  # the other half
        ):
            sent = json.dumps(body)  # the surrogate as its escape, as a client writes it, and as xdist can report it
            with self.subTest(url=url, body=sent):
                send = getattr(self.client, method)
                response = send(url, sent, content_type="application/json", **self.auth(author))
                self.assertEqual(response.status_code, 422, response.content[:200])
        for model in (FinishTimesUpload, StartListUpload, CompetitionLiveStats, ProtocolSection, TrainerSettings):
            self.assertFalse(model.objects.exists(), model.__name__)
        # Both halves together are one character, an emoji, sent as two escapes and kept.
        whole = self.post("/api/v1/finish-times/", {**stream, "items": ["7#12:00:01.000#DSQ: fell \U0001f600#"]})
        self.assertEqual(whole.status_code, 200, whole.content[:200])


class LocationNameLengthTests(ApiTestMixin, TestCase):
    """A location name longer than its column is a 422, not a database error behind a 500."""

    def setUp(self):
        self.admin = _user("length-admin", role=User.Role.ADMIN)

    def _limit(self):
        from locations.models import Location

        return Location._meta.get_field("name").max_length

    def test_an_over_long_name_is_refused(self):
        country = _location()
        resp = self.post(
            "/api/v1/locations/",
            {"name": {"ru": "x" * (self._limit() + 1), "kk": "", "en": ""}, "parent_id": country.pk},
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 422, resp.content[:300])

    def test_an_over_long_name_in_any_locale_is_refused(self):
        country = _location()
        for locale in ("ru", "kk", "en"):
            with self.subTest(locale=locale):
                name = {"ru": "Fine", "kk": "", "en": ""}
                name[locale] = "x" * (self._limit() + 1)
                resp = self.post("/api/v1/locations/", {"name": name, "parent_id": country.pk}, user=self.admin)
                self.assertEqual(resp.status_code, 422)

    def test_a_name_of_exactly_the_column_length_is_accepted(self):
        country = _location()
        resp = self.post(
            "/api/v1/locations/",
            {"name": {"ru": "x" * self._limit(), "kk": "", "en": ""}, "parent_id": country.pk},
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 201, resp.content[:300])

    def test_renaming_a_location_is_bounded_too(self):
        country = _location()
        resp = self.patch(
            f"/api/v1/locations/{country.pk}",
            {"name": {"ru": "x" * (self._limit() + 1), "kk": "", "en": ""}},
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 422)


class DraftLengthLimitTests(ApiTestMixin, TestCase):
    """Only the body of a draft was ever measured; its title and category could outgrow the column.

    The article endpoints next door have refused an over-long title since they were written, with a
    translated message. Drafts get the same sentence rather than a second wording.
    """

    def setUp(self):
        self.admin = _user("draft-length-admin", role=User.Role.ADMIN)

    def _limits(self):
        from knowledge.models import DraftSubmission

        return (
            DraftSubmission._meta.get_field("title").max_length,
            DraftSubmission._meta.get_field("category").max_length,
        )

    def test_an_over_long_draft_title_is_refused(self):
        title_max, _category_max = self._limits()
        resp = self.post(
            "/api/v1/knowledge/drafts/",
            {"title": "x" * (title_max + 1), "body": "<p>hi</p>", "locale": "ru"},
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 422, resp.content[:300])

    def test_an_over_long_draft_category_is_refused(self):
        _title_max, category_max = self._limits()
        resp = self.post(
            "/api/v1/knowledge/drafts/",
            {"title": "Fine", "body": "<p>hi</p>", "locale": "ru", "category": "c" * (category_max + 1)},
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 422, resp.content[:300])

    def test_a_draft_that_fits_is_still_accepted(self):
        title_max, category_max = self._limits()
        resp = self.post(
            "/api/v1/knowledge/drafts/",
            {"title": "x" * title_max, "body": "<p>hi</p>", "locale": "ru", "category": "c" * category_max},
            user=self.admin,
        )
        self.assertEqual(resp.status_code, 201, resp.content[:300])

    def test_the_refusal_is_translated_like_the_article_one(self):
        from django.utils.translation import gettext, override

        title_max, _category_max = self._limits()
        for locale in ("ru", "kk", "en"):
            with self.subTest(locale=locale):
                resp = self.post(
                    in_language("/api/v1/knowledge/drafts/", locale),
                    {"title": "x" * (title_max + 1), "body": "<p>hi</p>", "locale": "ru"},
                    user=self.admin,
                    HTTP_ACCEPT_LANGUAGE=locale,
                )
                self.assertEqual(resp.status_code, 422)
                with override(locale):
                    expected = gettext("Title is too long (max %(limit)d characters).") % {"limit": title_max}
                self.assertEqual(resp.json()["detail"], expected)


class CompetitionEventTypesApiTests(TestCase, ApiTestMixin):
    """The API takes a set of types, the way it already takes a set of disciplines.

    A start is often more than one thing at once -- a race with a kids race inside it, an open mass
    start that also holds a professional field -- and one type per event forced those to be posted
    as two events or as neither.
    """

    def setUp(self):
        self.admin = _user("etypes_adm", role=User.Role.ADMIN)
        self.reader = _user("etypes_read", role=User.Role.PARTICIPANT)
        self.race = EventType.objects.get(name_en="Race")
        self.kids = EventType.objects.get(name_en="Kids Race")
        self.professional = EventType.objects.get(name_en="Professional Race")

    def _payload(self, **kwargs):
        payload = {
            "title": {"ru": "Race RU", "kk": "", "en": ""},
            "description": {"ru": "", "kk": "", "en": ""},
            "date_start": "2026-07-01",
        }
        payload.update(kwargs)
        return payload

    def _create(self, **kwargs):
        return self.post("/api/v1/competitions/", self._payload(**kwargs), user=self.admin)

    def test_creating_with_several_types_keeps_all_of_them(self):
        resp = self._create(event_type_ids=[self.race.pk, self.kids.pk])
        self.assertEqual(resp.status_code, 201, resp.content[:300])
        self.assertEqual(set(resp.json()["event_type_ids"]), {self.race.pk, self.kids.pk})
        competition = Competition.objects.get(pk=resp.json()["id"])
        self.assertEqual(set(competition.event_types.values_list("pk", flat=True)), {self.race.pk, self.kids.pk})

    def test_creating_without_a_type_leaves_the_set_empty(self):
        """The type stays optional: plenty of announcements never say what kind of start it is."""
        self.assertEqual(self._create().json()["event_type_ids"], [])

    def test_creating_with_an_unknown_type_is_refused_and_saves_nothing(self):
        resp = self._create(event_type_ids=[999999])
        self.assertEqual(resp.status_code, 404)
        self.assertFalse(Competition.objects.filter(title_ru="Race RU").exists())

    def test_a_repeated_id_is_stored_once(self):
        resp = self._create(event_type_ids=[self.race.pk, self.race.pk])
        self.assertEqual(resp.json()["event_type_ids"], [self.race.pk])

    def test_patching_replaces_the_whole_set(self):
        pk = self._create(event_type_ids=[self.race.pk]).json()["id"]
        resp = self.patch(f"/api/v1/competitions/{pk}", {"event_type_ids": [self.professional.pk]}, user=self.admin)
        self.assertEqual(resp.status_code, 200, resp.content[:300])
        self.assertEqual(resp.json()["event_type_ids"], [self.professional.pk])

    def test_patching_with_an_empty_list_clears_the_set(self):
        pk = self._create(event_type_ids=[self.race.pk]).json()["id"]
        resp = self.patch(f"/api/v1/competitions/{pk}", {"event_type_ids": []}, user=self.admin)
        self.assertEqual(resp.json()["event_type_ids"], [])

    def test_patching_without_mentioning_them_leaves_them_alone(self):
        """Omitting a field must not silently empty it -- the same rule disciplines follow."""
        pk = self._create(event_type_ids=[self.race.pk]).json()["id"]
        resp = self.patch(f"/api/v1/competitions/{pk}", {"date_end": "2026-07-02"}, user=self.admin)
        self.assertEqual(resp.json()["event_type_ids"], [self.race.pk])

    def test_patching_them_to_null_is_refused_rather_than_guessed(self):
        pk = self._create(event_type_ids=[self.race.pk]).json()["id"]
        resp = self.patch(f"/api/v1/competitions/{pk}", {"event_type_ids": None}, user=self.admin)
        self.assertEqual(resp.status_code, 422)

    def test_patching_to_an_unknown_type_is_refused(self):
        pk = self._create(event_type_ids=[self.race.pk]).json()["id"]
        resp = self.patch(f"/api/v1/competitions/{pk}", {"event_type_ids": [999999]}, user=self.admin)
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(Competition.objects.get(pk=pk).event_types.count(), 1)

    def test_filtering_finds_an_event_that_carries_the_type_among_others(self):
        self._create(event_type_ids=[self.race.pk, self.kids.pk])
        self._create(title={"ru": "Elite", "kk": "", "en": ""}, event_type_ids=[self.professional.pk])
        rows = self.get(f"/api/v1/competitions/?event_type_ids={self.kids.pk}", user=self.reader).json()
        self.assertEqual([row["title"]["ru"] for row in rows], ["Race RU"])

    def test_filtering_by_two_of_an_events_types_returns_it_once(self):
        """The join can repeat a row; a caller must not receive one race twice."""
        self._create(event_type_ids=[self.race.pk, self.kids.pk])
        rows = self.get(
            f"/api/v1/competitions/?event_type_ids={self.race.pk}&event_type_ids={self.kids.pk}",
            user=self.reader,
        ).json()
        self.assertEqual(len(rows), 1)


class CompetitionPreviewTextApiTests(TestCase, ApiTestMixin):
    """The link preview line travels through the API like the title does (issue #318)."""

    def setUp(self):
        self.admin = _user("preview_adm", role=User.Role.ADMIN)

    def _payload(self, **kwargs):
        payload = {"title": {"ru": "Ride RU", "kk": "", "en": ""}, "date_start": "2026-07-01"}
        payload.update(kwargs)
        return payload

    def _create(self, **kwargs):
        return self.post("/api/v1/competitions/", self._payload(**kwargs), user=self.admin)

    def test_creating_with_one_keeps_every_language(self):
        line = {"ru": "Meet 6:15", "kk": "Meet 6:15 kk", "en": "Meet 6:15 en"}
        resp = self._create(preview_text=line)
        self.assertEqual(resp.status_code, 201, resp.content[:300])
        self.assertEqual(resp.json()["preview_text"], line)
        competition = Competition.objects.get(pk=resp.json()["id"])
        self.assertEqual(competition.preview_text_kk, "Meet 6:15 kk")

    def test_creating_without_one_leaves_it_empty(self):
        """Optional, like the description: an agent that knows nothing about it changes nothing."""
        resp = self._create()
        self.assertEqual(resp.status_code, 201, resp.content[:300])
        self.assertEqual(Competition.objects.get(pk=resp.json()["id"]).preview_text_ru or "", "")

    def test_reading_one_language_preserves_empty_preview_translations(self):
        line = {"ru": "Meet 6:15", "kk": "", "en": ""}
        created = self._create(preview_text=line).json()
        self.assertEqual(created["preview_text"], line)
        response = self.get(f"/api/v1/competitions/{created['id']}", user=self.admin)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["preview_text"], line)

    def test_patching_replaces_it(self):
        pk = self._create(preview_text={"ru": "Meet 6:15"}).json()["id"]
        resp = self.patch(f"/api/v1/competitions/{pk}", {"preview_text": {"ru": "Meet 7:00"}}, user=self.admin)
        self.assertEqual(resp.status_code, 200, resp.content[:300])
        self.assertEqual(Competition.objects.get(pk=pk).preview_text_ru, "Meet 7:00")

    def test_patching_one_language_clears_the_others(self):
        """The whole field is replaced, as with title: a PATCH with only ru empties kk and en."""
        line = {"ru": "Meet 6:15", "kk": "Meet 6:15 kk", "en": "Meet 6:15 en"}
        pk = self._create(preview_text=line).json()["id"]
        resp = self.patch(f"/api/v1/competitions/{pk}", {"preview_text": {"ru": "Meet 7:00"}}, user=self.admin)
        self.assertEqual(resp.status_code, 200, resp.content[:300])
        competition = Competition.objects.get(pk=pk)
        self.assertEqual(resp.json()["preview_text"], {"ru": "Meet 7:00", "kk": "", "en": ""})
        self.assertEqual(competition.preview_text_ru, "Meet 7:00")
        self.assertEqual(competition.preview_text_kk or "", "")
        self.assertEqual(competition.preview_text_en or "", "")

    def test_a_line_longer_than_the_column_is_a_422_not_a_500(self):
        from api import schemas

        resp = self._create(preview_text={"ru": "x" * (schemas.MAX_PREVIEW_TEXT_LENGTH + 1)})
        self.assertEqual(resp.status_code, 422, resp.content[:300])
        self.assertFalse(Competition.objects.filter(title_ru="Ride RU").exists())
