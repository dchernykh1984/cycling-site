"""The first ready workouts (decision 13, FR-712-020, FR-712-034): every one keepable, the FTP tests ride with no FTP,
their words in three languages."""

import pytest

from training import steps as workout_steps
from training.models import FtpTestRule, ReadyWorkout


@pytest.mark.django_db
def test_the_first_ready_workouts_are_keepable_and_say_themselves_in_three_languages():
    ready = list(ReadyWorkout.objects.all())
    assert {r.group for r in ready} == {"ftp_test", "base", "cadence_gears"} and len(ready) == 12
    for workout in ready:
        workout_steps.check(workout.steps)
        assert all(
            getattr(workout, f"{field}_{lang}") for field in ("name", "description") for lang in ("ru", "kk", "en")
        )


@pytest.mark.django_db
def test_the_ftp_tests_need_no_ftp_and_carry_their_rule():
    tests = ReadyWorkout.objects.filter(group="ftp_test")
    assert {t.test_rule for t in tests} == {FtpTestRule.RAMP, FtpTestRule.TWENTY, FtpTestRule.TWO_BY_EIGHT}
    for test in tests:
        assert not workout_steps.needs_ftp(test.steps)
        assert workout_steps.expand(test.steps, ftp=None)["steps"]
    light = ReadyWorkout.objects.get(name_en="Ramp test (light)")
    assert workout_steps.expand(light.steps, ftp=None)["steps"][1]["w"] == 40  # a child's start


@pytest.mark.django_db
def test_the_base_workouts_ride_by_ftp_and_the_cadence_ones_by_gears():
    for workout in ReadyWorkout.objects.filter(group="base"):
        assert workout_steps.needs_ftp(workout.steps)
    for workout in ReadyWorkout.objects.filter(group="cadence_gears"):
        assert all(step["kind"] == "gear" for step in workout_steps.flatten(workout.steps))
