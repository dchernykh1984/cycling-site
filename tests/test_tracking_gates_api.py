"""An event's gates through the API (issue #447, FR-017 - FR-019, FR-022; data-model.md "Gate")."""

from django.test import TestCase

from accounts.models import User
from api.tests import ApiTestMixin, _competition, _user
from registrations.models import RegistrationCategory
from tracking.models import Audience, EventTracking, Gate

FINISH = {"kind": "line_either", "a": [43.0, 76.0], "b": [43.0, 76.001], "point": 0, "name": {"en": "Finish"}}


class GatesApiTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.author = _user("author", role=User.Role.ORGANIZER)
        self.comp = _competition(submitted_by=self.author)
        self.url = f"/api/v1/competitions/{self.comp.pk}/tracking/gates"
        self.men = RegistrationCategory.objects.create(competition=self.comp, name="Men")
        self.women = RegistrationCategory.objects.create(competition=self.comp, name="Women")

    def _add(self, data):
        return self.post(self.url, data, user=self.author)

    def _recount_asked(self):
        return EventTracking.objects.get(competition=self.comp).recount_asked_at

    def test_its_editor_adds_a_gate_and_the_tracks_are_counted_again(self):
        resp = self._add(FINISH)
        self.assertEqual(resp.status_code, 201, resp.content)
        data = resp.json()
        self.assertEqual((data["a"], data["b"], data["point"]), ([43.0, 76.0], [43.0, 76.001], 0))
        self.assertEqual(data["name"], {"ru": "", "kk": "", "en": "Finish"})
        self.assertIsNotNone(self._recount_asked())
        listed = self.get(self.url, user=self.author)
        self.assertEqual([g["id"] for g in listed.json()], [data["id"]])
        self.assertEqual(listed["Cache-Control"], "no-store")

    def test_a_gate_must_be_whole(self):
        for bad in (
            {"kind": "line_one_way", "a": [43.0, 76.0], "point": 1},
            {"kind": "circle", "centre": [43.0, 76.0], "radius_m": 4, "point": 1},
            {"kind": "circle", "centre": [43.0, 76.0], "point": 1},
            FINISH | {"kind": "line_one_way", "point_back": 2},
            FINISH | {"starts_groups": True},
            FINISH | {"point": None},
            FINISH | {"kind": "triangle"},
        ):
            with self.subTest(bad=bad):
                self.assertEqual(self._add(bad).status_code, 422)
        self.assertFalse(Gate.objects.exists())

    def test_no_point_is_timed_twice_for_one_group(self):
        self.assertEqual(self._add(FINISH | {"categories": [self.men.pk]}).status_code, 201)
        self.assertEqual(self._add(FINISH | {"categories": [self.men.pk]}).status_code, 422)
        self.assertEqual(self._add(FINISH).status_code, 422)  # no categories: every group
        self.assertEqual(self._add(FINISH | {"categories": [self.women.pk]}).status_code, 201)

    def test_one_start_gate_gives_a_group_its_start(self):
        start = {"kind": "circle", "centre": [43.0, 76.0], "radius_m": 50, "is_start": True, "starts_groups": True}
        self.assertEqual(self._add(start).status_code, 201)
        self.assertEqual(self._add(start | {"centre": [43.1, 76.0]}).status_code, 422)

    def test_a_gates_words_change_without_a_recount_and_its_place_with_one(self):
        gate = self._add(FINISH).json()
        EventTracking.objects.update(recount_asked_at=None)
        renamed = self.patch(f"{self.url}/{gate['id']}", {"name": {"ru": "Finish RU"}, "order": 3}, user=self.author)
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual((renamed.json()["name"]["ru"], renamed.json()["point"]), ("Finish RU", 0))
        self.assertIsNone(self._recount_asked())
        moved = self.patch(f"{self.url}/{gate['id']}", {"b": [43.0, 76.002]}, user=self.author)
        self.assertEqual(moved.json()["b"], [43.0, 76.002])
        self.assertIsNotNone(self._recount_asked())

    def test_a_removed_gate_asks_a_recount(self):
        gate = self._add(FINISH).json()
        EventTracking.objects.update(recount_asked_at=None)
        self.assertEqual(self.delete(f"{self.url}/{gate['id']}", user=self.author).status_code, 204)
        self.assertFalse(Gate.objects.exists())
        self.assertIsNotNone(self._recount_asked())

    def test_one_who_may_not_edit_the_event_finds_no_gate(self):
        gate = self._add(FINISH).json()
        stranger = _user("stranger")
        self.assertEqual(self.get(self.url, user=stranger).status_code, 404)
        self.assertEqual(self.post(self.url, FINISH, user=stranger).status_code, 404)
        self.assertEqual(self.delete(f"{self.url}/{gate['id']}", user=stranger).status_code, 404)

    def test_readers_the_event_lets_see_the_riders_read_its_gates_and_change_none(self):
        """FR-033: who sees the riders sees the gates -- a visitor too where everyone may; editors alone change them."""
        gate = self._add(FINISH).json()
        EventTracking.objects.filter(competition=self.comp).update(enabled=True, audience=Audience.EVERYONE)
        self.client.logout()
        listed = self.client.get(self.url)
        self.assertEqual(listed.status_code, 200, listed.content)
        self.assertEqual([g["id"] for g in listed.json()], [gate["id"]])
        self.assertEqual(listed["Cache-Control"], "no-store")
        stranger = _user("stranger")
        self.assertEqual(self.get(self.url, user=stranger).status_code, 200)
        self.assertNotEqual(self.post(self.url, FINISH, user=stranger).status_code, 200)
        self.assertEqual(self.delete(f"{self.url}/{gate['id']}", user=stranger).status_code, 404)

    def test_a_place_off_the_earth_is_refused(self):
        for place in ({"a": [100.0, 76.0]}, {"b": [43.0, 200.0]}):
            refused = self._add(FINISH | place)
            self.assertEqual(refused.status_code, 422, refused.content)
            self.assertIn("-90", refused.json()["detail"])  # in the asker's language, its numbers the same
        self.assertFalse(Gate.objects.exists())

    def test_a_category_of_another_event_is_refused(self):
        other = RegistrationCategory.objects.create(competition=_competition(), name="Other")
        self.assertEqual(self._add(FINISH | {"categories": [other.pk]}).status_code, 422)
