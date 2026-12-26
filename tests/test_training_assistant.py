"""A workout's steps from the member's words (FR-712-018, FR-712-019): the site keeps no figure the words do not name,
whatever the model answers, refuses in its own words, and asks the model no more than a day's requests allow."""

import datetime
import json
import time
import uuid
from pathlib import Path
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
PHRASES = [
    [part.strip() for part in line.split("|")]
    for line in Path(__file__).with_name("workout_phrases.txt").read_text(encoding="utf-8").splitlines()
    if line.strip() and not line.startswith("#")
]


def _user(name: str, role: str = User.Role.PARTICIPANT) -> User:
    return User.objects.create_user(
        username=name, email=f"{name}@example.com", password="pw", api_token=uuid.uuid4(), role=role
    )


KEYS = {"W": "w", "%": "pct", "R": "cad", "H": "hr"}


@pytest.mark.parametrize("phrase", PHRASES, ids=lambda phrase: phrase[0][:30].encode("ascii", "replace").decode())
def test_a_figure_is_named_only_where_the_words_name_it(phrase):
    text, named, unnamed, minutes, no_minutes, times, no_times = phrase

    def told(part: str) -> list[tuple[str, float]]:
        return [(KEYS[figure[-1]], float(figure[:-1])) for figure in part.split()]

    asked = told(named) + told(unnamed)
    figures = Figures(text).follow([{key: value} for key, value in asked])
    assert [one for one in asked if figures.kept(*one) is not None] == told(named)
    lengths = [float(n) for n in (minutes + " " + no_minutes).split()]
    assert [n for n in lengths if figures.names_seconds(n * 60)] == [float(n) for n in minutes.split()]
    counts = [int(n) for n in (times + " " + no_times).split()]
    assert [n for n in counts if figures.names_times(n)] == [int(n) for n in times.split()]


def test_a_change_reckons_from_the_workout_s_own_figures_only_as_the_words_say():
    now = [{"kind": "repeat", "times": 3, "steps": [{"kind": "power", "min": 4, "w": 245}, {"min": 5, "pct": 50}]}]

    def kept(text: str, *watts: float) -> list[float | None]:
        figures = Figures(text, now).follow([{"w": n} for n in watts])
        return [figures.kept("w", n) for n in watts]

    assert kept("add 20 W to the intervals", 265, 245, 280) == [265, 245, None]
    assert kept("5% more power", 257.25, 257, 270) == [
        257,
        257,
        None,
    ]  # watts are whole: 257.25 is no reason to lose it
    assert kept("make it harder", 245, 260) == [245, None]  # no figure said: only what it holds already
    assert kept("a cadence of 90 in the rest", 245, 335, 155) == [245, None, None]  # 90 is no difference of powers
    figures = Figures("the rest a minute longer, 6 repeats", now)
    assert figures.names_seconds(6 * 60) and figures.names_seconds(4 * 60) and not figures.names_seconds(8 * 60)
    assert figures.names_times(6) and figures.names_times(3) and not figures.names_times(4)
    assert not Figures("the rest easier", now).names_seconds(6 * 60)


def test_a_climb_is_named_by_its_ends_and_its_step():
    climb = [{"w": n} for n in range(150, 301, 25)]
    figures = Figures("2 min each, from 150 W up by 25 to 300").follow([*climb, {"w": 160}])
    assert [figures.kept("w", one["w"]) for one in climb] == [one["w"] for one in climb]
    assert figures.kept("w", 160) is None
    figures = Figures("2 min each, 150 W, 25 min, 300 W").follow(climb)  # 25 is no step of theirs here
    assert [n for n in range(150, 301, 25) if figures.kept("w", n)] == [150, 300]


@pytest.mark.parametrize(
    "text",
    ["9" * 1000, "9" * 310 + ":30 at 300 W", "1-" * 500, "+1 " * 333, "1:23" * 250, "", "' " * 500, "+1% " * 250],
)
def test_the_check_takes_any_words_and_quickly(text):
    now = [{"kind": "power", "min": n % 60 + 1, "w": 100 + n} for n in range(100)]
    began = time.perf_counter()
    figures = Figures(text, now).follow([{"w": n} for n in range(1, 600, 2)])
    assert not figures.names_seconds(999_999)
    assert time.perf_counter() - began < 2  # about ten milliseconds


@override_settings(ASSISTANT_LLM_API_KEY="sk-test")
class FromWordsTests(ApiTestMixin, TestCase):
    def setUp(self):
        self.member = _user("member")
        self.asked: list[list[dict]] = []

    def model(self, *answers):
        """Stands in for the model, answering in turn; what it was asked is in ``self.asked``."""

        def complete(messages, timeout, max_tokens):
            assert timeout <= 30 and max_tokens <= 3000  # one of the site's four threads waits for it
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
        assert answer.json() == {**WORKOUT, "missing": []}
        assert not self.member.workouts.exists()

    def test_the_model_is_told_the_words_and_nothing_of_the_member(self):
        User.objects.filter(pk=self.member.pk).update(first_name="Aliya", last_name="Kim")
        self.model(WORKOUT)
        self.ask()
        said = json.dumps(self.asked[0])
        assert TOLD in said
        assert not any(word in said for word in ("Aliya", "Kim", "member@example.com", str(self.member.api_token)))

    def test_a_power_the_words_do_not_name_leaves_the_step_free_and_says_so(self):
        rest = {"kind": "power", "min": 4, "pct": 55, "role": "rest", "name": "easy"}  # 55%: the model made it up
        steps = [{"kind": "repeat", "times": 5, "steps": [{"kind": "power", "min": 4, "w": 300}, rest]}]
        self.model({"name": "Power 5 x 4", "steps": steps})
        body = self.ask("5 x 4 min at 300 W, 4 min easy between").json()
        assert body["steps"][0]["steps"][1] == {"kind": "free", "min": 4, "role": "rest", "name": "easy"}
        assert body["missing"] == [{"step": [0, 1], "what": "power"}]

    def test_a_cadence_is_no_power_and_a_power_no_cadence(self):
        """3 x 10 min "sweet spot at 90 rpm" kept 90% of FTP, and 20 min at 90% a cadence of 90 (review)."""
        self.model({"steps": [{"kind": "power", "min": 10, "pct": 90, "cad": 90}]})
        body = self.ask("10 min sweet spot at 90 rpm").json()
        assert body["steps"] == [{"kind": "free", "min": 10, "cad": 90}]
        assert body["missing"] == [{"step": [0], "what": "power"}]
        body = self.ask("10 min at 90%").json()
        assert body["steps"] == [{"kind": "power", "min": 10, "pct": 90}]
        assert body["missing"] == [{"step": [0], "what": "figure"}]

    def test_minutes_and_seconds_go_together(self):
        self.model({"steps": [{"kind": "power", "min": 1, "sec": 30, "w": 350}]})
        for text in ("1 min 30 s at 350 W", "1:30 at 350 W", "1min30s at 350 W"):
            body = self.ask(text).json()
            assert body["steps"] == [{"kind": "power", "min": 1.5, "w": 350}] and body["missing"] == [], text

    def test_a_limit_alone_is_no_target_and_stays_in_the_member_s_words(self):
        """An hour "up to 140 bpm" was refused as made up (review)."""
        self.model({"steps": [{"min": 60, "hr_hi": 140, "name": "up to 140 bpm"}]})
        body = self.ask("60 min at up to 140 bpm").json()
        assert body["steps"] == [{"kind": "free", "min": 60, "name": "up to 140 bpm"}]
        assert {one["what"] for one in body["missing"]} == {"power", "figure"}

    def test_a_free_or_an_open_step_nobody_asked_for_is_marked(self):
        free = {"kind": "free", "min": 4, "name": "easy"}
        self.model({"steps": [{"kind": "power", "w": 140, "open": True}, {"kind": "power", "min": 4, "w": 300}, free]})
        body = self.ask("warm up at 140 W, then 4 min at 300 W and 4 min easy").json()
        assert body["missing"] == [{"step": [0], "what": "length"}, {"step": [2], "what": "power"}]
        self.model({"steps": [{"kind": "power", "w": 140, "open": True}, {"kind": "free", "min": 4}]})
        body = self.ask("140 W until I press the button, then 4 min ridden freely").json()
        assert body["missing"] == []

    def test_a_power_made_up_beside_a_named_cadence_is_marked_and_a_cadence_alone_is_enough(self):
        self.model({"steps": [{"kind": "power", "min": 20, "w": 210, "cad": 95}]})
        body = self.ask("20 min at 95 rpm").json()
        assert body["steps"] == [{"kind": "free", "min": 20, "cad": 95}]
        assert body["missing"] == [{"step": [0], "what": "power"}]
        self.model({"steps": [{"min": 20, "cad": 95}, {"min": 10, "hr": 140, "hr_hi": 150}]})
        body = self.ask("20 min at 95 rpm, 10 min at a heart rate of 140-150").json()
        assert body["steps"][1] == {"kind": "free", "min": 10, "hr": 140, "hr_hi": 150} and body["missing"] == []

    def test_a_gear_is_taken_whole_or_not_at_all(self):
        self.model(
            {
                "steps": [
                    {"kind": "gear", "f": 2, "r": 5, "cad": 90, "min": 10},
                    {"kind": "gear", "f": 2, "r": 5, "min": 3},
                ]
            }
        )
        body = self.ask("10 min in gear 2-5 at 90 rpm, then 3 min in it").json()
        assert body["steps"] == [{"kind": "gear", "f": 2, "r": 5, "cad": 90, "min": 10}, {"kind": "free", "min": 3}]
        assert body["missing"] == [{"step": [1], "what": "power"}]  # a gear is not ridden without its cadence
        self.model({"steps": [{"kind": "ramp", "from": {"w": 100}, "to": {"w": 200}, "dist_m": 5000}]})
        body = self.ask("5 km from 100 to 200 W").json()  # a ramp runs over minutes: which way it ran is lost
        assert body["steps"] == [{"kind": "power", "w": 100, "w_hi": 200, "dist_m": 5000}]
        assert body["missing"] == [{"step": [0], "what": "figure"}]

    def test_a_length_the_words_do_not_name_leaves_the_step_open_and_says_so(self):
        self.model({"steps": [{"kind": "power", "min": 10, "w": 140}, {"kind": "power", "min": 20, "w": 250}]})
        body = self.ask("warm up at 140 W, then 20 min at 250 W").json()
        assert body["steps"] == [{"kind": "power", "w": 140, "open": True}, {"kind": "power", "w": 250, "min": 20}]
        assert body["missing"] == [{"step": [0], "what": "length"}]
        assert body["name"] == ""

    def test_a_ramp_with_no_length_named_is_the_range_it_runs_through(self):
        self.model({"steps": [{"kind": "ramp", "from": {"w": 200}, "to": {"w": 100}}]})
        body = self.ask("cool down from 200 to 100 W").json()
        assert body["steps"] == [{"kind": "power", "w": 100, "w_hi": 200, "open": True}]
        assert body["missing"] == [{"step": [0], "what": "length"}]

    def test_repeats_the_words_do_not_count_are_as_few_as_a_block_has_and_marked(self):
        steps = [{"kind": "power", "min": 4, "w": 300}]
        for block in ({"kind": "repeat", "times": 6, "steps": steps}, {"kind": "repeat", "steps": steps}):
            self.model({"steps": [block]})
            body = self.ask("some 4 min intervals at 300 W").json()
            assert body["steps"] == [{"kind": "repeat", "times": 2, "steps": steps}]
            assert body["missing"] == [{"step": [0], "what": "times"}]

    def test_words_with_no_figure_to_ride_by_are_refused_and_the_model_is_not_asked(self):
        """What is refused so costs nothing and is none of the day's requests."""
        self.model(WORKOUT)
        for text in ("write me an essay about Paris", "an easy hour to build my FTP", "60 min easy", "3 times a week"):
            refused = self.ask(text)
            assert refused.status_code == 422 and "makes no workouts up" in refused.json()["detail"], text
        assert not self.asked and not AssistantRequest.objects.exists()
        self.model({"steps": [{"kind": "free", "min": 60}]})
        assert self.ask("ride freely for 60 minutes").json()["missing"] == []  # asked for as it is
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
        self.model({"no": "other"})
        in_russian = self.ask("an essay of 500 words", language="ru").json()["detail"]
        with translation.override("ru"):
            assert in_russian == gettext(said["other"]) != said["other"]

    def test_the_workout_in_the_editor_is_changed_as_the_words_say(self):
        now = [*WORKOUT["steps"], {"kind": "free", "min": 3, "foo": "bar", "name": "Roll"}]
        changed = json.loads(json.dumps(WORKOUT["steps"]))
        changed[1]["steps"][1]["min"] = 3
        self.model({"name": "Changed", "steps": [*changed, {"kind": "free", "min": 3, "name": "Roll"}]})
        body = self.ask("make the rest 3 minutes", steps=now).json()
        assert body["steps"][1]["steps"][1] == {"kind": "power", "min": 3, "w": 150, "role": "rest"}
        assert body["steps"][3]["name"] == "Roll" and body["missing"] == []
        assert "foo" not in json.dumps(self.asked)  # only what a step holds goes to the model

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

    def test_keys_no_step_has_and_words_the_member_did_not_say_are_left_out(self):
        cues = [("Stand up", 5), ("Buy now", 5), ("stand up", 777)]
        step = {
            **{"kind": "power", "min": 20, "w": 250, "name": "VO2max secret", "role": "boss", "essay": "Once upon"},
            "cues": [{"at_s": second, "text": text} for text, second in cues],
        }
        self.model({"name": "Paris is the capital of France", "steps": [step]})
        body = self.ask("20 min at 250 W, stand up at the 5th second").json()
        assert body["steps"] == [{"kind": "power", "w": 250, "min": 20, "cues": [{"at_s": 5, "text": "Stand up"}]}]
        assert body["name"] == ""  # the model's own words are never shown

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
            [{"kind": "ramp", "from": 5, "to": None, "min": 4}],
            [{"kind": "gear", "f": 1, "r": 3}],
        ]
        organizer = _user("organizer", User.Role.ORGANIZER)  # no day's limit in the way
        for steps in answers:
            self.asked.clear()
            self.model({"name": 5, "steps": steps})
            assert self.ask(user=organizer).status_code in (200, 422, 503), str(steps)[:80]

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
        assert self.ask("   ").status_code == 422 and self.ask("x" * 1001).status_code == 422
        assert not self.asked and not AssistantRequest.objects.exists()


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
        with assistant._asking:
            assert self.ask(self.member) == 503 and not self.model_asked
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
