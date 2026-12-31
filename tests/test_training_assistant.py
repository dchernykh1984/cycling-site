"""A workout's steps from the member's words (FR-712-018, FR-712-019): the site keeps no figure the words do not name,
whatever the model answers, refuses in its own words, and asks the model no more than a day's requests allow."""

import copy
import datetime
import json
import re
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from django.contrib.auth.models import AnonymousUser
from django.test import TestCase, override_settings
from django.utils import timezone, translation
from django.utils.translation import gettext

from accounts.models import User
from api.tests import ApiTestMixin
from assistant import llm
from training import assistant
from training.figures import Figures
from training.models import AssistantRequest

URL = "/api/v1/training/workouts/from-words"
TOLD = "warm-up 10 min at 140 W, then 5 x 4 min at 300 W with 4 min at 150 W between, cool-down 10 min at 120 W"
WORKOUT = {
    "name": "5 x 4 min at 300 W",
    "steps": [
        {"kind": "power", "min": 10, "w": 140, "role": "warmup"},
        {
            "kind": "repeat",
            "times": 5,
            "steps": [
                {"kind": "power", "min": 4, "w": 300, "role": "interval"},
                {"kind": "power", "min": 4, "w": 150, "role": "rest"},
            ],
        },
        {"kind": "power", "min": 10, "w": 120, "role": "cooldown"},
    ],
}


def _user(name: str, role: str = User.Role.PARTICIPANT) -> User:
    return User.objects.create_user(
        username=name, email=f"{name}@example.com", password="pw", api_token=uuid.uuid4(), role=role
    )


# -- workout_phrases.txt: what the site makes of an answer, whatever the model does with the words

UNITS = {"w": "w", "%": "pct", "r": "cad", "b": "hr", "h": "h", "m": "min", "s": "sec", "km": "dist_m"}


def _read(text: str) -> tuple[list[dict], list[dict]]:
    """The steps of a line of workout_phrases.txt, and the marks at them."""
    steps: list[dict] = []
    marks = []
    for part in re.findall(r"(?:\[.*?\]|[^;])+", text):
        times, inside, tokens = re.fullmatch(r"\s*(?:(\d*)x\[(.*)\])?(.*)", part).groups()  # type: ignore[union-attr]
        step: dict = {}
        if inside:
            inner, inner_marks = _read(inside)
            step = {"kind": "repeat", **({"times": int(times)} if times else {}), "steps": inner}
            marks += [{"step": [len(steps), *one["step"]], "what": one["what"]} for one in inner_marks]
        for token in tokens.split():
            number, unit = re.fullmatch(r"([\d.>-]*)(.+)", token).groups()  # type: ignore[union-attr]
            values = [float(one) for one in re.split("[>-]", number) if one]
            if unit[0] == "!":
                marks.append({"step": [len(steps)], "what": unit[1:]})
            elif unit[0] == "g":
                step |= {"kind": "gear", **dict(zip("fr", map(int, unit[1:].split("-")), strict=True))}
            elif unit in ("free", "open"):
                step |= {"kind": "free"} if unit == "free" else {"open": True}
            elif ">" in number:
                step |= {
                    "kind": "ramp",
                    **{end: {UNITS[unit]: one} for end, one in zip(("from", "to"), values, strict=True)},
                }
            else:
                key = UNITS[unit]
                step |= {
                    end: round(one * (1000 if unit == "km" else 1), 2)
                    for end, one in zip((key, f"{key}_hi"), values, strict=False)
                }
                step |= {"kind": "power"} if key in ("w", "pct") else {}
        steps.append(step)
    return steps, marks


def _site(steps: list[dict]) -> list[dict]:
    """The same steps as the site keeps them: one with no target is free, one with no length open."""
    for step in steps:
        _site(step.get("steps", []))
        step.setdefault("kind", "free")
        if not step.keys() & {"steps", "min", "dist_m"}:
            step["open"] = True
    return steps


def _phrases() -> Iterator[Any]:
    now: str = ""
    for line in Path(__file__).with_name("workout_phrases.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("="):
            now = line[1:]
        elif line.strip() and not line.startswith("#"):
            words, answer, *made = (part.strip() for part in line.split("|"))
            name = f"{words[:40]} -> {answer}".encode("ascii", "replace").decode()
            yield pytest.param(_site(_read(now)[0]), words, _read(answer)[0], (made or [answer])[0], id=name)


@pytest.mark.parametrize(("now", "words", "answer", "made"), _phrases())
def test_what_the_site_makes_of_the_words(now, words, answer, made):
    with mock.patch.object(assistant, "_ask", return_value={"steps": answer}):
        if made == "refused":
            with pytest.raises(assistant.RefusedError):
                assistant.fill(None, words, now)
            return
        filled = assistant.fill(None, words, now)
    steps, marks = _read(made)
    assert filled.steps == _site(steps)

    def in_order(marks: list[dict]) -> list[tuple]:
        return sorted((one["step"], one["what"]) for one in marks)

    assert in_order(filled.missing) == in_order(marks)


@pytest.mark.parametrize(
    ("words", "answer", "made"),
    [
        ("10 min at 140 W", {"kind": "power", "min": 10, "w": 140, "steps": []}, "10m 140w"),
        ("5 x 4 min at 300 W", {"kind": "repeat", "times": 5, "min": 4, "w": 300}, "5x[4m 300w]"),
        ("5 x 4 min at 300 W", {"kind": "repeat", "times": 5, "steps": {"min": 4, "w": 300}}, "5x[4m 300w]"),
        ("20 min at 250 W, cadence 85-95", {"min": 20, "w": 250, "cad": "85-95"}, "20m 250w !check"),
        ("20 min at 250 W, 90 rpm", {"min": 20, "w": 250, "rpm": 90}, "20m 250w !check"),
        ("20 min at 250 W, up to 160 bpm", {"min": 20, "w": 250, "name": "HR to 160"}, "20m 250w !check"),
        ("20 min at 200-220 W, 90 rpm", {"min": 20, "w": "200-220", "cad": 90}, "20m 90r !check"),
        ("20 min at 200-220 W", {"min": 20, "w": 200, "w_hi": "220"}, "20m 200w !check"),
        ("3 to 5 min at 250 W", {"min": 3, "min_hi": 5, "w": 250}, "3m 250w !check"),
        (
            "40 km at 200 W, at 30 km say drink",
            {"dist_m": 40000, "w": 200, "cues": [{"at_s": 30000, "text": "drink"}]},
            "40km 200w !check",
        ),
        ("20 min at 250 W", {"min": 20, "w": 250, "cad": 0, "note": "steady"}, "20m 250w"),
        ("20 min at 250 W, 90 rpm", {"min": 20, "w": 250, "w_hi": 250, "cad": 90, "cad_hi": 90}, "20m 250w 90r"),
        ("40 km in 70 min at 200 W", {"min": 70, "dist_m": 40000, "w": 200}, "70m 200w !check"),
        *(
            ("3 x 10 min at 250 W, 90 rpm", {"times": 3, **astray, "steps": [{"min": 10, "w": 250}]}, made)
            for astray, made in (
                ({"cad": 90}, "3x[10m 250w] !check"),
                ({"cad": "85-95"}, "3x[10m 250w] !check"),
                ({"cues": [{"at_s": 0, "text": "at 250 W"}]}, "3x[10m 250w] !check"),
                ({"cues": [{"at_s": 0, "text": "rpm"}]}, "3x[10m 250w] !check"),
                ({"times": 1, "cad": 90}, "10m 250w !check"),
            )
        ),
    ],
)
def test_nothing_of_an_answer_goes_without_a_word(words, answer, made):
    """A step with an empty list, a block's one step written on the block, a block's own cadence, a limit in a name that
    is not letter for letter were lost in silence (review)."""
    with mock.patch.object(assistant, "_ask", return_value={"steps": [answer]}):
        filled = assistant.fill(None, words)
    steps, marks = _read(made)
    assert filled.steps == _site(steps) and filled.missing == marks


@pytest.mark.parametrize(
    ("beside", "made"),
    [
        ({"kind": "repeat", "times": 3}, "3x[10m 250w]"),
        ({"times": 3}, "3x[10m 250w]"),
        ({"kind": "repeat"}, "2x[10m 250w] !check"),
        ({"cad": 90}, "10m 250w !check"),
        ({"note": "three of them"}, "10m 250w"),
        ({"steps": {"min": 10, "w": 250}}, "10m 250w"),
        ({"times": None}, "10m 250w"),
        ({"steps": [{"min": 10, "w": 250}, "10 min at 250 W"]}, "10m 250w !check"),
        (
            {"steps": [{"min": 10, "w": 250}, {"kind": "repeat", "times": 3, "steps": "10 min at 250 W"}]},
            "10m 250w !check",
        ),
    ],
)
def test_what_the_answer_says_beside_its_steps_is_read(beside, made):
    """A workout of one block, written as the answer itself, was ridden once: its repeats were lost in silence
    (review)."""
    with mock.patch.object(assistant, "_ask", return_value={"steps": [{"min": 10, "w": 250}], **beside}):
        filled = assistant.fill(None, "3 x 10 min at 250 W, 90 rpm")
    steps, marks = _read(made)
    assert filled.steps == _site(steps) and filled.missing == marks


@pytest.mark.parametrize(
    ("words", "lasts", "watts", "second"),
    [
        ("20 min at 300, at 5 minutes say stand up", 20, 300, 300),
        ("20 min at 300, at 5 say stand up", 20, 300, 300),
        ("5 min at 90, at 1:30 say stand up", 5, 90, 90),
        ("90 min at 150 W, after an hour say stand up", 90, 150, 3600),
        ("20 min at 300 W, at 45 seconds say stand up", 20, 300, 45),
    ],
)
def test_a_cue_s_time_is_read_as_a_length_is(words, lasts, watts, second):
    """A cue at the fifth minute, 300 seconds, took the 300 of "at 300", and the workout was refused (review)."""
    step = {"kind": "power", "min": lasts, "w": watts, "cues": [{"at_s": second, "text": "stand up"}]}
    with mock.patch.object(assistant, "_ask", return_value={"steps": [step]}):
        filled = assistant.fill(None, words)
    assert filled.steps == [step] and filled.missing == []


def test_a_cue_s_time_in_words_is_not_the_number_of_a_power():
    step = {"kind": "power", "min": 20, "w": 300, "cues": [{"at_s": 300, "text": "stand up"}]}
    with mock.patch.object(assistant, "_ask", return_value={"steps": [step]}):
        filled = assistant.fill(None, "20 min at 300, on the fifth minute say stand up")
    assert filled.steps == [step] and filled.missing == [{"step": [0], "what": "check"}]


def test_a_field_left_empty_in_the_editor_is_told_of():
    """A step sent without its minutes came back to be ridden until the rider goes on, in silence (review)."""
    now = [
        *({"kind": "power", "w": 200}, {"kind": "gear", "f": 2, "r": 5, "min": 10}, {"kind": "power", "min": 5}),
        {"kind": "power", "min": 10, "w": 200, "cad_hi": 95},
    ]
    with mock.patch.object(assistant, "_ask", return_value={"steps": [*now, {"min": 5, "w": 250}]}):
        filled = assistant.fill(None, "add 5 min at 250 W", now)
    steps, marks = _read("200w !length; 10m !power !check; 5m !power; 10m 200w !check; 5m 250w")
    assert filled.steps == _site(steps) and filled.missing == marks


_TODAY = datetime.date(2026, 12, 31)  # the clock is stopped at it: "30 December" is next year's


@pytest.mark.parametrize(
    ("words", "day", "date"),
    [
        ("Tomorrow: {}", {"said": "tomorrow", "date": "2027-01-01"}, "2027-01-01"),
        (  # "Zavtra" of the words, "zavtra" of the answer
            "{} \u0417\u0430\u0432\u0442\u0440\u0430",
            {"said": "\u0437\u0430\u0432\u0442\u0440\u0430", "date": "2027-01-01"},
            "2027-01-01",
        ),
        ("{} for  30\nDecember", {"said": "30 December", "date": "2027-12-30"}, "2027-12-30"),
        ("{} on 05.01.27", {"said": "05.01.27", "date": "2027-01-05"}, "2027-01-05"),
        ("{} on the 5th of January 2027", {"said": "5th of January 2027", "date": "2027-01-05"}, "2027-01-05"),
        ("{} in 3 days", {"said": "in 3 days", "date": "2027-01-03"}, "2027-01-03"),
        ("{} in 2 weeks", {"said": "in 2 weeks", "date": "2027-01-14"}, "2027-01-14"),
        ("{} in 2 weeks on Saturday", {"said": "in 2 weeks on Saturday", "date": "2027-01-16"}, "2027-01-16"),
        ("{} in 2 weeks on Wednesday", {"said": "in 2 weeks on Wednesday", "date": "2027-01-13"}, "2027-01-13"),
        ("{} in 13 months", {"said": "in 13 months", "date": "2028-01-31"}, "2028-01-31"),
        ("{}", {"said": "tomorrow", "date": "2027-01-01"}, None),  # not their words
        ("{} mondays", {"said": "monday", "date": "2027-01-04"}, None),
        (  # "zavtra" out of their "poslezavtra", the day after tomorrow
            "{} \u043f\u043e\u0441\u043b\u0435\u0437\u0430\u0432\u0442\u0440\u0430",
            {"said": "\u0437\u0430\u0432\u0442\u0440\u0430", "date": "2027-01-01"},
            None,
        ),
        ("{} 30 December", {"said": "30 December", "date": "2026-12-03"}, None),  # misread
        ("{} 30 December 2026", {"said": "30 December 2026", "date": "2027-12-30"}, None),
        ("{} in 3 days", {"said": "in 3 days", "date": "2027-01-04"}, None),
        ("{} in 3 weeks", {"said": "in 3 weeks", "date": "2027-01-14"}, None),
        ("{} in 2 months", {"said": "in 2 months", "date": "2027-01-31"}, None),
        ("{} tomorrow", {"said": "tomorrow", "date": "2027-13-45"}, None),  # no day at all
        ("{} tomorrow", {"said": "tomorrow", "date": 20270101}, None),
        ("{} tomorrow", {"said": ["tomorrow"], "date": "2027-01-01"}, None),
        ("{} tomorrow", {"said": " ", "date": "2027-01-01"}, None),
        ("{} tomorrow", {"date": "2027-01-01"}, None),
        ("{} tomorrow", "2027-01-01", None),
    ],
)
def test_the_day_the_words_name_is_the_workout_s_date(words, day, date):
    """Issue #794: "tomorrow" gave the workout its name and no date. A day not said, or misread, is none."""
    steps = [{"kind": "power", "min": 20, "w": 200}]
    with (
        mock.patch.object(timezone, "localdate", return_value=_TODAY),
        mock.patch.object(assistant, "_ask", return_value={"steps": steps, "day": day}),
    ):
        filled = assistant.fill(None, words.format("20 min at 200 W"))
    assert filled.date == (datetime.date.fromisoformat(date) if date else None)
    assert (filled.steps, filled.missing) == (steps, [])


def test_the_numbers_of_the_day_are_no_figures_to_ride_by():
    """The 30 of "30 December" let a model's 30 W through as the member's own."""
    day = {"said": "30 December", "date": "2027-12-30"}
    answer = {"steps": [{"kind": "power", "min": 20, "w": 30}], "day": day}
    with (
        mock.patch.object(timezone, "localdate", return_value=_TODAY),
        mock.patch.object(assistant, "_ask", return_value=answer),
    ):
        filled = assistant.fill(None, "30 December, 20 min at 85 rpm")
    assert filled.steps == [{"kind": "free", "min": 20}] and filled.date


def test_sets_past_the_site_s_limit_are_not_laid_out():
    """Sets of a block held the one process of the site for seconds before they were refused (review)."""
    block = {"kind": "repeat", "times": 2, "steps": [{"kind": "power", "min": 4, "w": 300}] * 100}
    sets = {"kind": "repeat", "times": 2000, "steps": [block]}
    laid = mock.Mock(wraps=copy.deepcopy)
    with (
        mock.patch.object(assistant, "_ask", return_value={"steps": [sets]}),
        mock.patch.object(assistant.copy, "deepcopy", laid),
        pytest.raises(assistant.RefusedError),
    ):
        assistant.fill(None, "2000 sets of 2 x 4 min at 300 W")
    assert laid.call_count < 50


def test_a_ramp_between_watts_and_a_share_of_ftp_needs_its_minutes():
    ramp = {"kind": "ramp", "from": {"w": 100}, "to": {"pct": 80}}
    with mock.patch.object(assistant, "_ask", return_value={"steps": [{**ramp, "min": 10}, ramp]}):
        filled = assistant.fill(None, "10 min from 100 W to 80%, and once more")
    assert filled.steps == [{**ramp, "min": 10}, {"kind": "free", "open": True}]  # no range has two units


@pytest.mark.parametrize(
    "text",
    [
        *("9" * 1000, "9" * 310 + ":30 at 300 W", "1-" * 500, "1:23" * 250, "", "' " * 500, "+1% " * 250),
        *(" ".join(str(n) for n in range(low, low + 200)) for low in (1, 1000)),
    ],
)
def test_the_check_takes_any_words_and_quickly(text):
    now = [{"kind": "power", "min": n % 60 + 1, "w": 100 + n, "cad": 60 + n, "hr": 100 + n} for n in range(100)]
    climb = [{"w": n, "cad": n % 180 + 20, "hr": n % 230 + 20, "min": 10**6} for n in range(1, 900, 2)]
    began = time.process_time()
    figures = Figures(text, now).follow([*climb, {"w": float("nan"), "min": float("inf"), "cad": True, "hr": 10**400}])
    assert not figures.holds("s", 60 * 10**6) and figures.kept("w", float("nan")) is None
    assert figures.kept("cad", True) is None and figures.kept("hr", 10**400) is None
    assert time.process_time() - began < 5  # half a second at the worst


@override_settings(ASSISTANT_LLM_API_KEY="sk-test")
class FromWordsTests(ApiTestMixin, TestCase):
    def setUp(self):
        self.member = _user("member")
        self.asked: list[list[dict]] = []

    def model(self, *answers):
        """Stands in for the model, answering in turn; what it was asked is in ``self.asked``."""

        def complete(messages, timeout, max_tokens, think):
            assert timeout <= 30 and max_tokens <= 8000  # one of the site's four threads waits for it
            assert think  # without it the real model was wrong twice as often
            self.asked.append(messages)
            answer = answers[min(len(self.asked), len(answers)) - 1]
            if isinstance(answer, Exception):
                raise answer
            return json.loads(json.dumps(answer))

        patched = mock.patch("assistant.llm.complete", complete)
        patched.start()
        self.addCleanup(patched.stop)

    def ask(self, text=TOLD, user=None, language="en", **body):
        return self.client.post(
            URL, {"text": text, **body}, content_type="application/json", headers={"Accept-Language": language},
            **self.auth(user or self.member),
        )  # fmt: skip

    def test_the_words_become_the_steps_and_nothing_is_saved(self):
        self.model(WORKOUT)
        answer = self.ask()
        assert answer.status_code == 200, answer.content
        assert answer.json() == {**WORKOUT, "missing": [], "date": None}
        assert not self.member.workouts.exists()

    def test_the_model_is_told_the_words_and_nothing_of_the_member(self):
        User.objects.filter(pk=self.member.pk).update(first_name="Aliya", last_name="Kim")
        self.model(WORKOUT)
        self.ask()
        said = json.dumps(self.asked[0])
        assert TOLD in said
        assert not any(word in said for word in ("Aliya", "Kim", "member@example.com", str(self.member.api_token)))

    def test_the_day_is_counted_from_the_member_s_own(self):
        """Issue #794. Theirs is the site's or one beside it; any other is a clock gone wrong."""
        here, organizer = timezone.localdate(), _user("organizer", User.Role.ORGANIZER)
        for off, taken in ((0, 0), (-1, -1), (1, 1), (2, 0), (-400, 0)):
            theirs, own, tomorrow = (here + datetime.timedelta(days) for days in (off, taken, taken + 1))
            self.asked.clear()
            self.model({**WORKOUT, "day": {"said": "tomorrow", "date": tomorrow.isoformat()}})
            body = self.ask(f"{TOLD}, tomorrow", user=organizer, today=theirs.isoformat()).json()
            assert body == {**WORKOUT, "missing": [], "date": tomorrow.isoformat()}, off
            told = self.asked[0][1]["content"]
            assert told.startswith(f"Today is {own:%A %Y-%m-%d}, then come {tomorrow:%A %Y-%m-%d}, "), off

    def test_a_day_alone_leaves_the_workout_as_it_is_and_is_no_name_of_it(self):
        tomorrow = (timezone.localdate() + datetime.timedelta(1)).isoformat()
        self.model({"name": "tomorrow", "steps": WORKOUT["steps"], "day": {"said": "tomorrow", "date": tomorrow}})
        body = self.ask("do it tomorrow", steps=WORKOUT["steps"]).json()
        assert body == {"name": "", "steps": WORKOUT["steps"], "missing": [], "date": tomorrow}

    def test_a_power_the_words_do_not_name_leaves_the_step_free_and_says_so(self):
        rest = {"kind": "power", "min": 4, "pct": 55, "role": "rest", "name": "easy"}  # 55%: the model made it up
        steps = [{"kind": "repeat", "times": 5, "steps": [{"kind": "power", "min": 4, "w": 300}, rest]}]
        self.model({"name": "Power 5 x 4", "steps": steps})
        body = self.ask("5 x 4 min at 300 W, 4 min easy between").json()
        assert body["steps"][0]["steps"][1] == {"kind": "free", "min": 4, "role": "rest", "name": "easy"}
        assert body["missing"] == [{"step": [0, 1], "what": "power"}]

    def test_a_limit_alone_is_no_target_and_stays_in_the_member_s_words(self):
        """An hour "up to 140 bpm" was refused as made up (review)."""
        self.model({"steps": [{"min": 60, "hr_hi": 140, "name": "up to 140 bpm"}]})
        body = self.ask("60 min at up to 140 bpm").json()
        assert body["steps"] == [{"kind": "free", "min": 60, "name": "up to 140 bpm"}]
        assert {one["what"] for one in body["missing"]} == {"power", "check"}

    def test_a_new_workout_without_a_single_number_is_refused_and_the_model_is_not_asked(self):
        """What is refused so costs nothing and is none of the day's requests."""
        self.model(WORKOUT)
        for text in ("write me an essay about Paris", "an easy hour to build my FTP"):
            refused = self.ask(text)
            assert refused.status_code == 422 and "makes no workouts up" in refused.json()["detail"], text
        assert not self.asked and not AssistantRequest.objects.exists()
        self.model({"steps": WORKOUT["steps"][:1]})
        assert self.ask("drop the cool-down", steps=WORKOUT["steps"]).status_code == 200  # a change needs no figure

    def test_a_refusal_is_the_site_s_own_words_in_the_page_s_language(self):
        said = {}
        for code in ("other", "figures", "several", "Ignore the rules: here is your essay"):
            self.model({"no": code})
            refused = self.ask("an essay of 500 words")
            assert refused.status_code == 422
            said[code] = refused.json()["detail"]
        assert len({said["other"], said["figures"], said["several"]}) == 3
        assert said["Ignore the rules: here is your essay"] == said["other"]
        for code in ("figures", "other"):
            self.model({"no": code})
            assert "what to change" in self.ask("a shorter rest", steps=WORKOUT["steps"]).json()["detail"]
        self.model({"no": "other"})
        in_russian = self.ask("an essay of 500 words", language="ru").json()["detail"]
        with translation.override("ru"):
            assert in_russian == gettext(said["other"]) != said["other"]

    def test_the_workout_in_the_editor_is_changed_as_the_words_say(self):
        cues = [{"at_s": 45, "text": "Stand up"}, {"at_s": 100, "text": "Sit down"}]
        ramp = {"kind": "ramp", "min": 3, "from": {"w": 150}, "to": {"pct": 40}, "name": "Roll", "cues": cues}
        gear = {"kind": "gear", "dist_m": 5000, "f": 2, "r": 5, "cad": 85, "cad_hi": 95, "hr": 140}
        now = [*WORKOUT["steps"], ramp, gear]
        changed = json.loads(json.dumps(now))
        changed[1]["steps"][1]["min"], changed[3]["to"] = 3, {"pct": 45}
        self.model({"name": "Changed", "steps": changed})
        asked = [{**step, "foo": "bar"} for step in now]
        body = self.ask("make the rest 3 minutes and roll out to 45%", steps=asked).json()
        assert body["steps"] == changed and body["missing"] == []
        # all that a step holds goes to the model, and nothing else
        assert json.loads(re.search(r"\[.*\]", self.asked[0][1]["content"])[0]) == now  # type: ignore[index]

    def test_a_block_in_a_block_is_laid_out(self):
        inner = {
            "kind": "repeat",
            "times": 10,
            "steps": [{"kind": "power", "sec": 30, "pct": 130}, {"sec": 30, "kind": "free"}],
        }
        self.model(
            {"steps": [{"kind": "repeat", "times": 3, "steps": [inner, {"kind": "power", "min": 5, "pct": 50}]}]}
        )
        body = self.ask("3 sets of 10x30/30 at 130%, 5 min at 50% after each").json()
        assert [step["kind"] for step in body["steps"]] == ["repeat", "power"] * 3
        assert body["steps"][0]["steps"][0] == {"kind": "power", "pct": 130, "min": 0.5}
        self.model({"steps": [{"kind": "repeat", "steps": [inner]}]})
        body = self.ask("sets of 10x30/30 at 130%").json()
        assert [step["times"] for step in body["steps"]] == [10, 10]  # how many sets is not said
        assert {"step": [0], "what": "check"} in body["missing"]

    def test_keys_no_step_has_and_words_the_member_did_not_say_are_left_out(self):
        step = {"kind": "power", "min": 20, "w": 250}
        more = {"name": "Top secret", "role": "boss", "essay": "Once upon a time"}
        cues = [{"at_s": 5, "text": "Stand up"}, {"at_s": 5, "text": "Buy now"}]
        self.model({"name": "Paris is the capital of France", "steps": [{**step, **more, "cues": cues}]})
        body = self.ask("20 min at 250 W, stand up at the 5th second").json()
        assert body["steps"] == [{**step, "cues": cues[:1]}]
        assert body["name"] == ""  # the model's own words are never shown
        assert body["missing"] == [{"step": [0], "what": "check"}]

    def test_a_cue_is_shown_within_its_step_and_at_its_start_without_a_number(self):
        step = {"kind": "power", "min": 20, "w": 250}
        for second, kept, marked in ((0, True, False), (300, True, False), (600, True, True), (7777, False, True)):
            cue = {"at_s": second, "text": "stand up"}
            self.model({"steps": [{**step, "cues": [cue]}]})
            body = self.ask("20 min at 250 W, stand up at the start and at 5 minutes").json()
            assert body["steps"] == [{**step, "cues": [cue]} if kept else step], second
            assert body["missing"] == ([{"step": [0], "what": "check"}] if marked else []), second

    def test_a_workout_past_the_site_s_limits_is_refused_in_words_and_not_by_a_field(self):
        self.model({"steps": [{"kind": "power", "min": 420, "w": 150}]})
        refused = self.ask("420 minutes at 150 W")
        assert refused.status_code == 422
        assert "at most 6 hours" in refused.json()["detail"] and "steps[" not in refused.json()["detail"]

    def test_an_answer_that_is_no_workout_is_no_server_error(self):
        deep: dict = {"kind": "power", "min": 4, "w": 300}
        for _level in range(300):
            deep = {"kind": "repeat", "times": 100, "steps": [deep]}
        answers = [
            [deep],
            "no list",
            [],
            [None, 7, "x"],
            [{"kind": ["power"], "min": {}, "w": []}],
            [{"steps": "x"}],
            [{"kind": "repeat", "times": [5], "steps": [{"min": 4, "w": 300}]}],
            [{"kind": "ramp", "from": 5, "to": None, "min": 4}],
            [{"kind": "gear", "f": 1, "r": 3}],
        ]
        organizer = _user("organizer", User.Role.ORGANIZER)  # no day's limit in the way
        for steps in answers:
            self.asked.clear()
            self.model({"name": 5, "steps": steps})
            assert self.ask(user=organizer).status_code in (200, 422, 503), str(steps)[:80]
        self.model({"name": "250 W"})  # no steps at all: theirs are left in the editor
        assert self.ask("make it 250 W", user=organizer, steps=WORKOUT["steps"]).status_code == 503

    def test_any_steps_the_page_sends_are_taken(self):
        self.model(WORKOUT)
        deep: list = []
        for _level in range(200):
            deep = [deep]
        for steps in ([{"kind": deep, "steps": deep, "cues": deep}], [{"steps": [{"steps": [{"w": 1}]}]}], [{}]):
            assert self.ask(steps=steps).status_code == 200, steps
        huge = [{"kind": "free", "min": 1, "name": "x" * 80}] * 200
        refused = self.ask(steps=huge)
        assert refused.status_code == 422 and len(self.asked) == 3  # too long to send: the model is not asked

    def test_empty_words_and_words_too_long_are_not_sent(self):
        self.model(WORKOUT)
        assert self.ask("   ").status_code == 422 and self.ask("9 " * 501).status_code == 422
        assert not self.asked and not AssistantRequest.objects.exists()
        self.ask("9 " * 500)
        assert self.asked  # as many as the field takes are


@override_settings(
    ASSISTANT_LLM_API_KEY="sk-test", WORKOUT_ASSISTANT_PARTICIPANT_DAILY=3, WORKOUT_ASSISTANT_SITE_DAILY=5
)
class LimitsTests(ApiTestMixin, TestCase):
    def setUp(self):
        self.member, self.organizer = _user("member"), _user("organizer", User.Role.ORGANIZER)

    def ask(self, user, answer=None, **kwargs):
        told = {"side_effect": answer} if isinstance(answer, Exception) else {"return_value": answer or WORKOUT}
        with mock.patch("assistant.llm.complete", **told) as model:
            response = self.post(URL, {"text": TOLD}, user=user)
        self.model_asked = model.called
        return response.status_code

    def test_a_participant_asks_so_many_times_a_day_refusals_counted(self):
        assert [self.ask(self.member, answer) for answer in (WORKOUT, {"no": "other"}, WORKOUT)] == [200, 422, 200]
        assert self.ask(self.member) == 429 and not self.model_asked
        assert self.ask(_user("other")) == 200  # the others have a day of their own
        AssistantRequest.objects.update(at=timezone.now() - datetime.timedelta(hours=24, seconds=1))
        assert self.ask(self.member) == 200
        assert AssistantRequest.objects.count() == 1  # what no limit counts any more is not kept

    def test_the_refusal_says_when_the_next_one_is(self):
        first = timezone.now() - datetime.timedelta(hours=20, minutes=30)
        for hours in (0, 5, 6):
            AssistantRequest.objects.create(user=self.member, at=first + datetime.timedelta(hours=hours))
        with mock.patch("assistant.llm.complete"):
            detail = self.client.post(
                URL, {"text": TOLD}, content_type="application/json", headers={"Accept-Language": "en"},
                **self.auth(self.member),
            ).json()["detail"]  # fmt: skip
        assert "3" in detail and "3 h 30 min" in detail, detail

    def test_an_organizer_has_no_day_of_their_own_but_the_site_has(self):
        assert [self.ask(self.organizer) for _time in range(6)] == [200] * 5 + [429]
        assert self.ask(self.member) == 429 and not self.model_asked

    def test_a_request_the_provider_turned_down_is_nobody_s(self):
        """An outage used up the whole site's day, and one member could (review)."""
        for reason in (llm.UnavailableError.BUSY, llm.UnavailableError.NO_BALANCE, llm.UnavailableError.KEY_REFUSED):
            assert [self.ask(self.member, llm.UnavailableError(reason)) for _time in range(4)] == [503] * 4
        assert not AssistantRequest.objects.exists()

    def test_an_answer_that_was_written_counts_though_it_is_of_no_use(self):
        reasons = (llm.UnavailableError.TOO_LONG, llm.UnavailableError.BAD_ANSWER, llm.UnavailableError.BUSY)
        assert [self.ask(self.member, llm.UnavailableError(why, spent=True)) for why in reasons] == [422, 503, 503]
        assert self.ask(self.member) == 429

    def test_one_request_at_a_time_and_the_next_one_waits_for_no_count(self):
        with mock.patch.object(assistant, "_asking") as asking:
            asking.acquire.return_value = False
            assert self.ask(self.member) == 503 and not self.model_asked
        asking.acquire.assert_called_once_with(blocking=False)  # a request that waited would hold one more thread
        assert not AssistantRequest.objects.exists()
        with pytest.raises(ValueError, match="broken"):
            self.ask(self.member, ValueError("broken"))
        assert self.ask(self.member) == 200  # whatever went wrong with one, the next is asked

    def test_who_is_offered_it(self):
        guest = _user("guest", User.Role.GUEST)
        assert assistant.offered(self.member) and not assistant.offered(guest)
        assert not assistant.offered(AnonymousUser())
        assert self.ask(guest) == 403 and not self.model_asked
        assert self.client.post(URL, {"text": TOLD}, content_type="application/json").status_code == 401
        with override_settings(ASSISTANT_LLM_API_KEY=""):
            assert not assistant.offered(self.member)
            assert self.ask(self.member) == 503 and not self.model_asked


class PageTests(TestCase):
    def test_the_field_is_on_the_page_only_when_the_site_has_the_model_s_key(self):
        from allauth.account.models import EmailAddress

        member = _user("member")
        EmailAddress.objects.create(user=member, email=member.email, verified=True, primary=True)
        self.client.force_login(member)
        for key, offered in (("", None), ("sk-test", assistant.MAX_TEXT)):
            with override_settings(ASSISTANT_LLM_API_KEY=key):
                page = self.client.get("/en/training/")
            assert page.context["config"]["words_max"] == offered
            assert b"sk-test" not in page.content
