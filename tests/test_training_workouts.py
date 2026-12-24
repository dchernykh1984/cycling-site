"""A member's workouts made, changed, copied and taken by one rule, and their status (FR-712-010..016, FR-712-022)."""

import datetime

import pytest
from django.utils import timezone, translation

from accounts.models import User
from trainer.models import VirtualRide
from training import workouts
from training.models import FtpTestRule, ReadyWorkout, ServiceRide, Workout


@pytest.fixture(autouse=True)
def _in_english():
    """The refusals come in the reader's language: read here in the source's."""
    with translation.override("en"):
        yield


DAY = datetime.date(2026, 12, 22)
STEADY = [{"kind": "power", "min": 30, "pct": 70}]


def _user(name):
    return User.objects.create_user(username=name, email=f"{name}@example.com", password="x")


@pytest.mark.django_db
def test_a_workout_is_made_checked_and_named():
    member = _user("m")
    made = workouts.create(member, member, name="  Steady  ", steps=STEADY, date=DAY)
    assert made.name == "Steady" and made.author == member and made.changed_by == member
    with pytest.raises(workouts.WorkoutError, match="steps"):
        workouts.create(member, member, name="Bad", steps=[{"kind": "power", "min": 3, "w": 0}])
    with pytest.raises(workouts.WorkoutError, match="name"):
        workouts.create(member, member, name=" ", steps=STEADY)


@pytest.mark.django_db
def test_a_member_keeps_at_most_the_limit(monkeypatch):
    member = _user("m")
    monkeypatch.setattr(workouts, "LIMIT", 1)
    workouts.create(member, member, name="One", steps=STEADY)
    with pytest.raises(workouts.WorkoutError, match="at most 1"):
        workouts.create(member, member, name="Two", steps=STEADY)


@pytest.mark.django_db
def test_the_last_save_wins_says_who_and_an_edited_test_loses_its_rule():
    member, coach = _user("m"), _user("c")
    test = workouts.create(member, coach, name="Ramp", steps=STEADY, test_rule=FtpTestRule.RAMP)
    workouts.change(test, member, name="Ramp, mine")
    assert test.test_rule == FtpTestRule.RAMP and test.changed_by == member  # same steps: still the protocol
    workouts.change(test, coach, steps=[{"kind": "power", "min": 20, "pct": 70}])
    assert test.test_rule == "" and test.changed_by == coach


@pytest.mark.django_db
def test_a_copy_to_a_member_is_theirs_dated_with_a_fresh_uid_and_no_event():
    member, coach = _user("m"), _user("c")
    own = workouts.create(coach, coach, name="Over-unders", steps=STEADY, intervals_event_id=5, test_rule="twenty_95")
    copied = workouts.copy_to(own, member, coach, DAY)
    assert copied.owner == member and copied.date == DAY and copied.uid != own.uid
    assert copied.intervals_event_id is None and copied.test_rule == "twenty_95" and copied.source == "composed"


@pytest.mark.django_db
def test_a_taken_ready_workout_speaks_the_page_s_language():
    member = _user("m")
    ready = ReadyWorkout.objects.get(name_en="20-minute test")
    taken = workouts.take(ready, member, member, language="en")
    assert taken.name == "20-minute test" and taken.test_rule == ready.test_rule and taken.ready == ready
    cue = taken.steps[2]["cues"][0]
    assert cue == {"at_s": 0, "text": cue["text"]} and "20 minutes" in cue["text"]


@pytest.mark.django_db
def test_a_workout_s_status_by_its_rides_and_the_reader_s_today():
    member = _user("m")
    planned, missed, early, late, undated, paired = (
        workouts.create(member, member, name=n, steps=STEADY, date=d)
        for n, d in (("p", DAY + datetime.timedelta(1)), ("m", DAY - datetime.timedelta(1)), ("e", DAY),
                     ("l", DAY - datetime.timedelta(2)), ("u", None), ("x", DAY - datetime.timedelta(3)))
    )  # fmt: skip
    ride = dict(user=member, route="center", duration_s=600, distance_m=5000, finished_at=timezone.now())
    VirtualRide.objects.create(workout=early, ridden_on=DAY - datetime.timedelta(1), **ride)
    VirtualRide.objects.create(workout=late, ridden_on=DAY - datetime.timedelta(1), **ride)
    VirtualRide.objects.create(workout=undated, ridden_on=DAY, **ride)
    Workout.objects.filter(pk=paired.pk).update(intervals_event_id=77)
    paired.refresh_from_db()
    ServiceRide.objects.create(
        user=member, service="intervals", external_id="i1", started_at=timezone.now(), ridden_on=paired.date,
        paired_event_id=77,
    )  # fmt: skip
    found = workouts.statuses([planned, missed, early, late, undated, paired], DAY)
    assert [found[w.pk]["status"] for w in (planned, missed, early, late, undated, paired)] == [
        "planned", "missed", "done_early", "done_late", None, "done"
    ]  # fmt: skip
    assert found[undated.pk]["rides"] == 1


@pytest.mark.django_db
def test_a_ride_and_its_twin_from_intervals_icu_count_once_for_their_workout():
    # (review) a site ride with the workout and its copy intervals.icu paired with the workout's event made "2 rides"
    member = _user("m")
    workout = workouts.create(member, member, name="u", steps=STEADY, date=None)
    Workout.objects.filter(pk=workout.pk).update(intervals_event_id=77)
    workout.refresh_from_db()
    site = VirtualRide.objects.create(
        user=member, route="center", duration_s=600, distance_m=5000, finished_at=timezone.now(), workout=workout
    )
    ServiceRide.objects.create(
        user=member, service="intervals", external_id="i1", started_at=timezone.now(), ridden_on=DAY,
        paired_event_id=77, duplicate_of_ride=site,
    )  # fmt: skip
    assert workouts.statuses([workout], DAY)[workout.pk]["rides"] == 1
