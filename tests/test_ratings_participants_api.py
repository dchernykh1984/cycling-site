"""The participants' rating through the API (issue #436): the lists, a card, a member's own, and its data, which
only the admins replace."""

import json
from http import HTTPStatus
from unittest import mock

from django.test import TransactionTestCase

from accounts.models import User
from calendar_app.models import Discipline, DisciplineCategory, EventType
from ratings import config
from ratings.models import RatingGroup
from registrations.tests import make_user
from tests.test_ratings_participants import DEFAULTS, _World
from tests.test_virtual_members import _bearer


class ApiTest(_World):
    def _admin(self):
        return make_user("admin", role=User.Role.ADMIN)

    def test_the_list_and_a_card(self):
        self._race(["Ann Bell", "Bob Card"])
        listed = self.client.get("/api/v1/ratings/participants", {"group": self.road_group.pk, "sex": "M"}).json()
        self.assertEqual([row["name"] for row in listed["rows"]], ["Bell Ann", "Card Bob"])
        self.assertTrue(listed["rows"][0]["provisional"])
        card = self.client.get(f"/api/v1/ratings/participants/{listed['rows'][0]['key']}").json()
        self.assertEqual(card["standings"][0]["group_id"], self.road_group.pk)
        self.assertEqual(card["standings"][0]["races"][0]["place"], 1)
        self.assertEqual(self.client.get("/api/v1/ratings/participants/u0").status_code, HTTPStatus.NOT_FOUND)

    def test_an_event_tells_whoever_may_edit_it_what_it_lacks_to_count(self):
        author = make_user("author")
        event = self._event(submitted_by=author)
        self._enter(event, self._rider("Ann Bell"), "1")
        url = f"/api/v1/competitions/{event.pk}"
        needs = {"start_list": True, "protocol": False, "disciplines": None}
        for reader, told in ((_bearer(author), needs), (_bearer(self._admin()), needs)):
            self.assertEqual(self.client.get(url, **reader).json()["rating_needs"], told)
        for reader in ({}, _bearer(self.riders["Ann Bell"])):
            self.assertIsNone(self.client.get(url, **reader).json()["rating_needs"])

    def test_a_card_and_the_list_give_a_closed_event_s_id_only_to_whom_it_is_open(self):
        # specs/716-invite-only-virtual-rides, FR-008: it counts, its id null to a reader the event is not open to
        event = self._race(["Ann Bell", "Bob Card"], invite_only=True)
        ann = self.riders["Ann Bell"]
        asked = {"group": self.road_group.pk, "sex": "M"}

        def lasts(**reader):
            rows = self.client.get("/api/v1/ratings/participants", asked, **reader).json()["rows"]
            return {row["last_competition_id"] for row in rows}

        self.assertEqual(lasts(), {None})
        self.assertEqual(lasts(**_bearer(self.riders["Bob Card"])), {event.pk})

        def raced(answer):
            return [race["competition_id"] for standing in answer.json()["standings"] for race in standing["races"]]

        self.assertEqual(raced(self.client.get(f"/api/v1/ratings/participants/u{ann.pk}")), [None])
        stranger = _bearer(make_user("stranger"))
        self.assertEqual(raced(self.client.get(f"/api/v1/ratings/participants/u{ann.pk}", **stranger)), [None])
        bob = _bearer(self.riders["Bob Card"])
        self.assertEqual(raced(self.client.get(f"/api/v1/ratings/participants/u{ann.pk}", **bob)), [event.pk])
        mine = self.client.get("/api/v1/ratings/participants/mine", **_bearer(ann)).json()
        self.assertEqual([race["competition_id"] for race in mine[0]["standings"][0]["races"]], [event.pk])

    def test_the_list_names_what_it_may_be_asked_by_and_opens_the_biggest_group_for_one_nobody_is_in(self):
        self._race(["Ann Bell", "Bob Card"])
        listed = self.client.get("/api/v1/ratings/participants", {"group": self.mtb_group.pk, "sex": "M"}).json()
        # nobody raced MTB: the list opens on the group with people, as the page does
        self.assertEqual(listed["group_id"], self.road_group.pk)
        self.assertEqual([(g["id"], g["name"]["en"]) for g in listed["groups"]], [(self.road_group.pk, "Road")])
        self.assertEqual([a["id"] for a in listed["age_groups"]], [self.kids.pk, self.adults.pk])
        self.assertEqual(listed["age_groups"][0]["age_to"], 18)
        places = [(place["id"], place["depth"]) for place in listed["places"]]
        north = self.north.get_parent()
        self.assertEqual(places, [(north.get_parent().pk, 1), (north.pk, 2), (self.north.pk, 3)])
        # a place the group's races were not run in narrows nothing
        elsewhere = self.client.get("/api/v1/ratings/participants", {"sex": "M", "place": self.south.pk}).json()
        self.assertIsNone(elsewhere["place_id"])
        self.assertEqual(len(elsewhere["rows"]), 2)

    def test_the_list_takes_the_places_the_pages_filter_sends(self):
        self._race(["Ann Bell", "Bob Card"])
        self._race(["Cid Dale", "Ann Bell"], venue=self.south_venue)
        country = self.north.get_parent().get_parent()
        # a country and two venues: the venues count, as the deepest ticked
        asked = {"sex": "M", "location": f"{country.pk},{self.south_venue.pk},x"}
        listed = self.client.get("/api/v1/ratings/participants", asked).json()
        self.assertEqual(listed["location_ids"], [self.south_venue.pk])
        self.assertCountEqual([row["name"] for row in listed["rows"]], ["Bell Ann", "Dale Cid"])
        both = f"{self.north_venue.pk},{self.south_venue.pk}"
        listed = self.client.get("/api/v1/ratings/participants", {"sex": "M", "location": both}).json()
        self.assertEqual(len(listed["rows"]), 3)

    def test_the_admins_see_whose_account_an_entry_in_another_name_was_made_under(self):
        parent = self._rider("Ann Bell", sex="F")
        event = self._event()
        self._enter(event, parent, "1", first_name="Kid", last_name="Bell", gender="M")
        self._protocol(event, [("1", 1, None)])
        key = self.client.get("/api/v1/ratings/participants", {"group": self.road_group.pk, "sex": "M"}).json()
        key = key["rows"][0]["key"]
        self.assertIsNone(self.client.get(f"/api/v1/ratings/participants/{key}").json()["entered_by_user_id"])
        card = self.client.get(f"/api/v1/ratings/participants/{key}", **_bearer(self._admin())).json()
        self.assertEqual(card["entered_by_user_id"], parent.pk)

    def test_mine_is_a_members_own(self):
        self._race(["Ann Bell", "Bob Card"])
        self.assertEqual(self.client.get("/api/v1/ratings/participants/mine").status_code, HTTPStatus.UNAUTHORIZED)
        mine = self.client.get("/api/v1/ratings/participants/mine", **_bearer(self.riders["Ann Bell"])).json()
        self.assertEqual([person["name"] for person in mine], ["Bell Ann"])

    def test_mine_lists_the_member_first_then_the_people_they_answer_for(self):
        parent, child, _event = self._family()
        mine = self.client.get("/api/v1/ratings/participants/mine", **_bearer(parent)).json()
        self.assertEqual([person["name"] for person in mine], ["Bell Ann", "Bell Dan", "Bell Kid"])
        self.assertEqual(mine[0]["key"], f"u{parent.pk}")
        self.assertEqual(mine[2]["key"], f"v{child.pk}")

    def test_the_admins_replace_the_data_with_the_defaults_and_ids_stay(self):
        admin = self._admin()
        for discipline_id in range(1, 115):
            Discipline.objects.get_or_create(
                pk=discipline_id, defaults={"name": f"D{discipline_id}", "category": self.road.category}
            )
        for type_id in range(1, 10):
            EventType.objects.get_or_create(pk=type_id, defaults={"name": f"T{type_id}"})
        data = json.loads(DEFAULTS.read_text())
        put = self.client.put(
            "/api/v1/ratings/config", json.dumps(data), content_type="application/json", **_bearer(admin)
        )
        self.assertEqual(put.status_code, HTTPStatus.OK, put.content)
        stored = put.json()
        self.assertEqual(len(stored["groups"]), 20)
        self.assertEqual(stored["age_groups"][-1]["age_to"], None)
        stored["groups"][0]["name"]["en"] = "Road racing"
        again = self.client.put(
            "/api/v1/ratings/config", json.dumps(stored), content_type="application/json", **_bearer(admin)
        ).json()
        self.assertEqual(again["groups"][0]["id"], stored["groups"][0]["id"])
        self.assertEqual(again["groups"][0]["name"]["en"], "Road racing")

    def test_the_data_is_refused_with_a_gap_an_overlap_or_a_discipline_in_two_groups(self):
        admin = self._admin()
        name = {"ru": "a", "kk": "a", "en": "a"}
        cases = [
            {"groups": [], "age_groups": [{"name": name, "age_to": 10}, {"name": name, "age_from": 12}]},
            {"groups": [], "age_groups": [{"name": name, "age_to": 10}, {"name": name, "age_from": 10}]},
            {"groups": [], "age_groups": [{"name": name, "age_to": 10}]},
            # an age past any column would fail the database, not the data
            {"groups": [], "age_groups": [{"name": name, "age_to": 40000}, {"name": name, "age_from": 40001}]},
            {
                "groups": [
                    {"name": name, "discipline_ids": [self.road.pk]},
                    {"name": name, "discipline_ids": [self.road.pk]},
                ],
                "age_groups": [],
            },
            {"groups": [{"name": {"ru": "a"}}], "age_groups": []},
            {"groups": [{"name": {**name, "en": "a" * 101}}], "age_groups": []},
        ]
        for data in cases:
            response = self.client.put(
                "/api/v1/ratings/config", json.dumps(data), content_type="application/json", **_bearer(admin)
            )
            self.assertEqual(response.status_code, HTTPStatus.UNPROCESSABLE_ENTITY, data)
        self.assertEqual(RatingGroup.objects.count(), 3)


class WrittenWholeTest(TransactionTestCase):
    """With a real commit: the database refuses the group's tie to a discipline that is gone only as it commits."""

    def test_a_discipline_deleted_while_the_data_is_written_refuses_it_and_changes_nothing(self):
        admin = make_user("admin", role=User.Role.ADMIN)
        gone = Discipline.objects.create(name="Gone", category=DisciplineCategory.objects.create(name="Cycling"))
        name = {"ru": "a", "kk": "a", "en": "a"}
        data = {"groups": [{"name": name, "discipline_ids": [gone.pk]}], "age_groups": []}
        kept = config._kept

        def vanish(model, given, where):
            # the checks passed; the discipline goes before the group is tied to it
            Discipline.objects.filter(pk=gone.pk).delete()
            return kept(model, given, where)

        with mock.patch("ratings.config._kept", side_effect=vanish):
            response = self.client.put(
                "/api/v1/ratings/config", json.dumps(data), content_type="application/json", **_bearer(admin)
            )
        self.assertEqual(response.status_code, HTTPStatus.UNPROCESSABLE_ENTITY, response.content)
        self.assertFalse(RatingGroup.objects.exists())
