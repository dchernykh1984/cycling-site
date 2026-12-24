"""A workout's steps (FR-712-011, FR-712-012): checked whole on save, expanded into the ride's steps and cues."""

import pytest
from django.utils import translation

from training import steps as workout_steps


@pytest.fixture(autouse=True)
def _in_english():
    """The refusals come in the reader's language: read here in the source's."""
    with translation.override("en"):
        yield


WARM = {"kind": "ramp", "min": 10, "from": {"w": 120}, "to": {"pct": 75}}
ON = {
    "kind": "power",
    "min": 3,
    "pct": 105,
    "cad": 95,
    "cues": [{"at_s": 0, "text": "Go"}, {"at_s": 170, "text": "Ten"}],
}
OFF = {"kind": "power", "min": 2, "pct": 55}
BLOCK = {"kind": "repeat", "times": 5, "steps": [ON, OFF]}
COOL = {"kind": "free", "min": 5}


def test_a_workout_of_a_ramp_five_blocks_and_a_free_cool_down_is_kept():
    workout_steps.check([WARM, BLOCK, COOL])


@pytest.mark.parametrize(
    ("steps", "field"),
    [
        ([], "steps"),
        ([{"kind": "power", "min": 3, "w": 0}], "steps[0].w"),
        ([{"kind": "power", "min": 3, "w": 3001}], "steps[0].w"),
        ([{"kind": "power", "min": 3, "pct": 301}], "steps[0].pct"),
        ([{"kind": "power", "min": 3, "w": 200, "pct": 80}], "steps[0]"),
        ([{"kind": "power", "min": 3, "w": 200, "cad": 19}], "steps[0].cad"),
        ([{"kind": "gear", "min": 3, "f": 4, "r": 1, "cad": 90}], "steps[0].f"),
        ([{"kind": "ramp", "min": 3, "from": {"w": 100}}], "steps[0].to"),
        ([{"kind": "sprint", "min": 3}], "steps[0].kind"),
        ([{"kind": "repeat", "times": 1, "steps": [OFF]}], "steps[0].times"),
        ([{"kind": "repeat", "times": 2, "steps": [BLOCK]}], "steps[0].steps[0].kind"),  # a block holds no block
        ([{"kind": "free", "min": 1, "cues": [{"at_s": 61, "text": "late"}]}], "steps[0].cues[0].at_s"),
        ([{"kind": "free", "min": 1, "cues": [{"at_s": 1, "text": "x" * 201}]}], "steps[0].cues[0].text"),
        ([{"kind": "repeat", "times": 100, "steps": [OFF] * 6}], "steps: at most 500"),
        ([{"kind": "free", "min": 361}], "steps[0].min: from 1 second to 360 minutes"),
        ([{"kind": "repeat", "times": 61, "steps": [{"kind": "free", "min": 6}]}], "6 hours"),
        ([{"kind": "power", "min": 3, "w": 200, "w_hi": 190}], "steps[0].w_hi"),
        ([{"kind": "power", "min": 3, "w": 200, "pct_hi": 90}], "steps[0].pct_hi"),
        ([{"kind": "free", "min": 3, "hr": 120, "hr_hi": 251}], "steps[0].hr_hi"),
        ([{"kind": "free", "min": 3, "cad_hi": 90}], "steps[0].cad"),
        ([{"kind": "free", "min": 3, "role": "sprint"}], "steps[0].role"),
        ([{"kind": "free", "min": 3, "name": "x" * 81}], "steps[0].name"),
        ([{"kind": "free", "min": 3, "open": True}], "steps[0]: one of min, dist_m and open"),
        ([{"kind": "free", "dist_m": 5}], "steps[0].dist_m"),
        ([{"kind": "free", "open": 1}], "steps[0].open"),
        ([{"kind": "ramp", "dist_m": 1000, "from": {"w": 100}, "to": {"w": 200}}], "steps[0].min"),
        ([{"kind": "ramp", "min": 3, "from": {"w": 100, "w_hi": 120}, "to": {"w": 200}}], "steps[0].from"),
        # NaN and Infinity, which a JSON body may carry: refused as any other non-number (review)
        ([{"kind": "power", "min": 3, "w": float("nan")}], "steps[0].w"),
        ([{"kind": "power", "min": 3, "w": 200, "cad": float("inf")}], "steps[0].cad"),
        ([{"kind": "free", "min": float("nan")}], "steps[0].min"),
        ([{"kind": "power", "min": 3, "w": 10**400}], "steps[0].w"),  # too big for a float: no 500
    ],
)
def test_a_workout_out_of_bounds_names_its_field(steps, field):
    with pytest.raises(workout_steps.StepsError, match=field.replace("[", r"\[").replace("]", r"\]")):
        workout_steps.check(steps)


def test_cues_after_the_repeats_count_against_their_limit():
    noisy = {"kind": "free", "min": 1, "cues": [{"at_s": k, "text": "go"} for k in range(3)]}
    with pytest.raises(workout_steps.StepsError, match="cues: at most 200"):
        workout_steps.check([{"kind": "repeat", "times": 67, "steps": [noisy]}])


def test_expanded_steps_ride_in_watts_with_their_cues_at_their_seconds_repeated_with_the_block():
    ridden = workout_steps.expand([WARM, BLOCK, COOL], ftp=250)
    first, on, off = ridden["steps"][0], ridden["steps"][1], ridden["steps"][2]
    assert first == {"min": 10, "w": 120, "w2": 188, "cad": None, "cues": []}  # 75% of 250, rounded
    cues = [{"at_s": 0, "text": "Go"}, {"at_s": 170, "text": "Ten"}]  # seconds into their step
    assert on == {"min": 3, "w": 262, "w2": 262, "cad": 95, "cues": cues} and off["w"] == 138
    assert len(ridden["steps"]) == 1 + 10 + 1 and ridden["steps"][-1]["w"] is None
    assert all(step["cues"] == cues for step in ridden["steps"][1:11:2])  # each block's work says them again
    assert ridden["needs_ftp"] is False and ridden["ftp_w"] == 250


def test_a_share_of_ftp_without_an_ftp_rides_nothing_and_says_so():
    assert workout_steps.expand([BLOCK], ftp=None) == {"steps": [], "needs_ftp": True, "ftp_w": None}
    # watts and free steps need none: an FTP test rides without one
    ramp_test = [{"kind": "power", "min": 1, "w": 100 + 20 * k} for k in range(30)]
    assert workout_steps.expand(ramp_test, ftp=None)["steps"][29]["w"] == 680


def test_a_gear_step_keeps_its_gear_and_a_ready_workout_s_cue_speaks_the_page_s_language():
    gear = {
        "kind": "gear",
        "min": 5,
        "f": 1,
        "r": 3,
        "cad": 85,
        "cues": [{"at_s": 0, "text_ru": "r", "text_kk": "k", "text_en": "e"}],
    }
    out = workout_steps.expand([gear], ftp=None, language="kk")
    assert out["steps"] == [{"min": 5, "f": 1, "r": 3, "cad": 85, "cues": [{"at_s": 0, "text": "k"}]}]


# As training_plan_generator writes a workout (the maintainer, 2026-12-22): a part and a name for each step, a range of
# power, cadence and heart rate, a step of metres or one ridden until the rider goes on
RECOVERY = {
    "kind": "power", "min": 35, "w": 125, "w_hi": 135, "cad": 85, "cad_hi": 100, "role": "interval", "name": "Recovery",
}  # fmt: skip
EASY = {"kind": "free", "open": True, "hr": 110, "hr_hi": 130, "role": "rest", "name": "Active recovery"}
BUILD = {"kind": "power", "dist_m": 1000, "pct": 80, "pct_hi": 90, "role": "warmup"}


def test_a_step_keeps_its_part_its_name_its_ranges_and_a_length_in_metres_or_until_the_rider_goes_on():
    workout_steps.check([BUILD, RECOVERY, EASY])
    ridden = workout_steps.expand([BUILD, RECOVERY, EASY], ftp=300)["steps"]
    # a range is held at its middle and shown whole; the heart rate only shown
    assert ridden[0] == {"dist_m": 1000, "w": 255, "w2": 255, "w_lo": 240, "w_hi": 270, "cad": None, "role": "warmup",
                         "cues": []}  # fmt: skip
    assert ridden[1] == {"min": 35, "w": 130, "w2": 130, "w_lo": 125, "w_hi": 135, "cad": 85, "cad_hi": 100,
                         "role": "interval", "name": "Recovery", "cues": []}  # fmt: skip
    assert ridden[2] == {"open": True, "w": None, "w2": None, "cad": None, "hr": 110, "hr_hi": 130, "role": "rest",
                         "name": "Active recovery", "cues": []}  # fmt: skip
    assert workout_steps.total_seconds([BUILD, RECOVERY, EASY]) == 35 * 60  # the metres and the open step: the rider's
    assert workout_steps.untimed([BUILD, RECOVERY, EASY]) is True and workout_steps.untimed([RECOVERY]) is False


def test_a_ready_workout_s_names_and_cues_come_in_one_language_for_a_member_s_copy():
    ready = [{"kind": "free", "min": 1, "name_ru": "r", "name_en": "e", "cues": [{"at_s": 0, "text_en": "go"}]}]
    assert workout_steps.one_language(ready, "kk") == [
        {"kind": "free", "min": 1, "name": "r", "cues": [{"at_s": 0, "text": "go"}]}
    ]  # a language left empty takes the first there is


def test_a_workout_s_training_stress_counts_its_timed_powers_against_ftp():
    hour_at_ftp = [{"kind": "power", "min": 60, "pct": 100}]
    assert workout_steps.tss(hour_at_ftp, ftp=None) == 100  # shares need no FTP to be measured
    assert workout_steps.tss([{"kind": "power", "min": 60, "w": 150}], ftp=300) == 25
    assert workout_steps.tss([{"kind": "ramp", "min": 60, "from": {"pct": 50}, "to": {"pct": 100}}], 300) == 58
    assert workout_steps.tss([{"kind": "power", "min": 60, "w": 150}], ftp=None) is None  # watts against nothing
    assert workout_steps.tss([COOL, EASY], ftp=300) is None  # no power asked for: the rider's own
