"""A plan file as training_plan_generator writes it, taken into Training (FR-712-016)."""

import re
import uuid

import pytest
from django.test import TestCase
from django.utils import timezone, translation

from accounts.models import ManagedMember, User
from api.tests import ApiTestMixin
from training import plan_file
from training.models import Workout


@pytest.fixture(autouse=True)
def _in_english():
    """The refusals come in the reader's language: read here in the source's."""
    with translation.override("en"):
        yield


API = "/api/v1/training/workouts/import"
# training_plan_generator's own example (examples/cycling_intervals.json)
EXAMPLE = {
    "name": "3x8 Cycling Intervals",
    "description": "VO2max build block: 3 sets of 8-minute efforts at 105-115% FTP",
    "sport": "cycling",
    "ftp_watts": 260,
    "estimated_tss": 90,
    "steps": [
        {
            "type": "warmup",
            "name": "Easy Spin",
            "duration_seconds": 600,
            "targets": [{"type": "power", "low": 130, "high": 170}],
        },
        {
            "type": "interval",
            "name": "1km Build",
            "duration_type": "distance",
            "duration_seconds": 1000,
            "targets": [{"type": "power", "low": 200, "high": 240}],
        },
        {
            "type": "repeat",
            "count": 3,
            "steps": [
                {
                    "type": "interval",
                    "name": "8min Effort",
                    "duration_seconds": 480,
                    "targets": [
                        {"type": "power", "low": 260, "high": 300},
                        {"type": "cadence", "low": 88, "high": 92},
                        {"type": "heart_rate", "low": 155, "high": 165},
                    ],
                },
                {
                    "type": "rest",
                    "name": "Active Recovery",
                    "duration_type": "open",
                    "targets": [{"type": "heart_rate", "low": 110, "high": 130}],
                },
            ],
        },
        {
            "type": "cooldown",
            "name": "Easy Spin Down",
            "duration_seconds": 300,
            "targets": [{"type": "power", "low": 90, "high": 120}],
        },
    ],
}


def _day(name, date, watts=130):
    steps = [
        {"type": "interval", "duration_seconds": 2100, "targets": [{"type": "power", "low": watts, "high": watts}]}
    ]
    return {"name": name, "sport": "cycling", "date": date, "indoor": True, "steps": steps}


def _user(name):
    return User.objects.create_user(
        username=name, email=f"{name}@example.com", password="pw", api_token=uuid.uuid4(), role=User.Role.PARTICIPANT
    )


def test_the_tool_s_example_maps_step_for_step():
    (workout,) = plan_file.parse(EXAMPLE)
    assert workout["name"] == "3x8 Cycling Intervals" and workout["date"] is None
    assert workout["description"].startswith("VO2max build block")
    warm, build, block, cool = workout["steps"]
    assert warm == {"kind": "power", "role": "warmup", "min": 10, "name": "Easy Spin", "w": 130, "w_hi": 170}
    assert build == {"kind": "power", "role": "interval", "dist_m": 1000, "name": "1km Build", "w": 200, "w_hi": 240}
    effort, rest = block["steps"]
    assert block["kind"] == "repeat" and block["times"] == 3
    assert (effort["cad"], effort["cad_hi"], effort["hr"], effort["hr_hi"]) == (88, 92, 155, 165)
    assert rest == {"kind": "free", "role": "rest", "open": True, "name": "Active Recovery", "hr": 110, "hr_hi": 130}
    assert cool["role"] == "cooldown" and (cool["min"], cool["w"], cool["w_hi"]) == (5, 90, 120)


def test_a_block_repeated_once_is_laid_out():
    once = {"type": "repeat", "count": 1, "steps": [EXAMPLE["steps"][0], EXAMPLE["steps"][3]]}
    (workout,) = plan_file.parse({**EXAMPLE, "steps": [once]})
    assert [step["role"] for step in workout["steps"]] == ["warmup", "cooldown"]


def test_a_refusal_names_the_file_s_own_place_of_its_step_and_workout():
    # (review) after a block repeated once, the site's index of a step was not the file's; a name or description too
    # long was refused without the workout it was in
    once = {"type": "repeat", "count": 1, "steps": [EXAMPLE["steps"][0], EXAMPLE["steps"][3]]}
    hard = {"type": "interval", "duration_seconds": 60, "targets": [{"type": "power", "low": 5000, "high": 5000}]}
    for bad, said in (
        ({**EXAMPLE, "steps": [once, hard]}, 'workouts[0] "3x8 Cycling Intervals".steps[1].w'),
        ({**EXAMPLE, "steps": [{**once, "count": 101}]}, ".steps[0].count: 1 to 100 times"),
        ({**EXAMPLE, "name": "x" * 121}, ".name: 1 to 120 characters"),
        ({**EXAMPLE, "description": "x" * 5001}, '"3x8 Cycling Intervals".description: at most 5000'),
        ({**EXAMPLE, "steps": [{**hard, "duration_seconds": 10**400}]}, ".steps[0].duration_seconds: at most"),
        (
            {**EXAMPLE, "steps": [{**hard, "targets": [{"type": ["power"], "low": 9}]}]},
            ".targets[0].type: one of power",
        ),
        ({**EXAMPLE, "steps": [{**hard, "targets": [{"type": "power", "low": 10**400, "high": 10**400}]}]}, ".w: from"),
    ):
        with pytest.raises(plan_file.PlanFileError, match=re.escape(said)):
            plan_file.parse(bad)


class PlanFileTests(ApiTestMixin, TestCase):
    def setUp(self):
        self.member, self.mentor, self.stranger = _user("member"), _user("mentor"), _user("stranger")
        ManagedMember.objects.create(manager=self.mentor, member=self.member, accepted_at=timezone.now())

    def test_a_week_s_plan_taken_in_twice_replaces_its_days_and_adds_the_undated_again(self):
        week = [_day("Easy spin 40 min", "2026-12-23"), _day("VO2 4x4", "2026-12-24", 250), EXAMPLE]
        first = self.post(API, week, user=self.member)
        assert first.status_code == 201, first.content
        assert [w["date"] for w in first.json()] == ["2026-12-23", "2026-12-24", None]
        again = self.post(API, [_day("Easy spin 40 min", "2026-12-23", 140), EXAMPLE], user=self.member)
        assert again.status_code == 201
        assert Workout.objects.filter(owner=self.member).count() == 4  # the day replaced, the undated one added
        easy = Workout.objects.get(owner=self.member, date="2026-12-23")
        assert easy.steps[0]["w"] == 140 and easy.changed_by == self.member

    def test_a_mentor_takes_a_plan_in_for_their_member_and_a_stranger_cannot(self):
        given = self.post(f"{API}?member={self.member.pk}", EXAMPLE, user=self.mentor)
        assert given.status_code == 201 and given.json()[0]["owner_id"] == self.member.pk
        assert Workout.objects.get(owner=self.member).author == self.mentor
        assert self.post(f"{API}?member={self.member.pk}", EXAMPLE, user=self.stranger).status_code == 404

    def test_a_file_with_one_workout_refused_keeps_none_and_names_it(self):
        run = {**_day("Tempo run", "2026-12-25"), "sport": "running"}
        refused = self.post(API, [_day("Easy", "2026-12-23"), run], user=self.member)
        assert refused.status_code == 422 and '"Tempo run".sport' in refused.json()["detail"]
        nothing = [{"type": "interval", "duration_seconds": 60, "targets": [{"type": "power", "low": 0, "high": 0}]}]
        low = {**_day("Too easy", "2026-12-23"), "steps": nothing}
        refused = self.post(API, [low], user=self.member)
        assert refused.status_code == 422 and '"Too easy".steps[0].w' in refused.json()["detail"]
        assert not Workout.objects.exists()
