"""A workout's steps (FR-712-011, FR-712-012): checked whole on save, expanded into the ride's steps and cues."""

import pytest

from training import steps as workout_steps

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
        ([{"kind": "free", "min": 361}], "steps[0].min"),
        ([{"kind": "repeat", "times": 61, "steps": [{"kind": "free", "min": 6}]}], "6 hours"),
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
    assert first == {"min": 10, "w": 120, "w2": 188, "cad": None}  # 75% of 250, rounded
    assert on == {"min": 3, "w": 262, "w2": 262, "cad": 95} and off["w"] == 138
    assert len(ridden["steps"]) == 1 + 10 + 1 and ridden["steps"][-1]["w"] is None
    assert [c["at_s"] for c in ridden["cues"]][:4] == [600, 770, 900, 1070]  # each block's start and its 10 s left
    assert ridden["needs_ftp"] is False and ridden["ftp_w"] == 250


def test_a_share_of_ftp_without_an_ftp_rides_nothing_and_says_so():
    assert workout_steps.expand([BLOCK], ftp=None) == {"steps": [], "cues": [], "needs_ftp": True, "ftp_w": None}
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
    assert out["steps"] == [{"min": 5, "f": 1, "r": 3, "cad": 85}] and out["cues"] == [{"at_s": 0, "text": "k"}]
