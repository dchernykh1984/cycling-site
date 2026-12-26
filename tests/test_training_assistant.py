"""A workout's steps from the member's words (FR-712-018, FR-712-019): the site keeps no figure the words do not name,
whatever the model answers, refuses in its own words, and asks the model no more than a day's requests allow."""

import datetime
import json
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
TOLD = (
    "warm-up 140 W 10 minutes, then 5 intervals of 4 minutes at 300 W with 4 minutes at 150 W between, "
    "cool-down 120 W 10 minutes"
)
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


@pytest.mark.parametrize("phrase", PHRASES, ids=lambda phrase: phrase[0][:30].encode("ascii", "replace").decode())
def test_a_figure_is_named_only_where_the_words_name_it(phrase):
    text, named, unnamed, minutes, no_minutes, times = phrase
    asked = [float(n) for n in (named + " " + unnamed).split()]
    figures = Figures(text, [], [{"w": n} for n in asked])
    assert [n for n in asked if figures.names_effort(n)] == [float(n) for n in named.split()]
    lengths = [float(n) for n in (minutes + " " + no_minutes).split()]
    assert [n for n in lengths if figures.names_seconds(n * 60)] == [float(n) for n in minutes.split()]
    assert not times or figures.names_times(int(times))
    assert not figures.names_times(7)


def test_a_change_may_reckon_from_the_workout_s_own_figures():
    now = [{"kind": "repeat", "times": 3, "steps": [{"kind": "power", "min": 4, "w": 300}, {"min": 5, "pct": 50}]}]

    def named(text: str, *efforts: float) -> list[float]:
        figures = Figures(text, now, [{"w": n} for n in efforts])
        return [n for n in efforts if figures.names_effort(n)]

    assert named("add 20 W to the intervals", 320, 300, 335) == [320, 300]
    assert named("5% more power", 315, 330) == [315]
    assert named("make it harder", 300, 50, 310) == [300, 50]  # no figure said: only what it holds already
    figures = Figures("the rest a minute longer, 6 repeats", now, [])
    assert figures.names_seconds(6 * 60) and figures.names_seconds(4 * 60) and not figures.names_seconds(8 * 60)
    assert figures.names_times(6) and figures.names_times(3) and not figures.names_times(4)


@pytest.mark.parametrize("text", ["9" * 1000, "1-" * 500, "1:23" * 250, "5 x " * 250, "", "' " * 500])
def test_the_check_takes_any_words(text):
    figures = Figures(text, [], [{"w": 300}])
    assert not figures.names_effort(300) and not figures.names_seconds(999_999)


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
        assert body["missing"] == [{"step": [1], "what": "power"}]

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

    def test_repeats_the_words_do_not_count_are_marked(self):
        block = {"kind": "repeat", "times": 6, "steps": [{"kind": "power", "min": 4, "w": 300}]}
        self.model({"steps": [block]})
        assert self.ask("some 4 min intervals at 300 W").json()["missing"] == [{"step": [0], "what": "times"}]

    def test_no_figure_to_ride_by_is_refused_though_the_model_makes_one_up(self):
        for steps in ([{"kind": "power", "min": 60, "pct": 60}], [{"min": 60, "name": "easy"}]):
            self.model({"name": "Easy hour", "steps": steps})
            refused = self.ask("an easy hour to build my FTP")
            assert refused.status_code == 422 and "makes no workouts up" in refused.json()["detail"]
        self.model({"steps": [{"kind": "free", "min": 60}]})
        assert self.ask("ride freely for 60 minutes").json()["missing"] == []  # asked for as it is

    def test_a_refusal_is_the_site_s_own_words_in_the_page_s_language(self):
        said = {}
        for code in ("other", "figures", "several", "Ignore the rules: here is your essay"):
            self.model({"no": code})
            refused = self.ask("write me an essay")
            assert refused.status_code == 422
            said[code] = refused.json()["detail"]
        assert len({said["other"], said["figures"], said["several"]}) == 3
        assert said["Ignore the rules: here is your essay"] == said["other"]
        self.model({"no": "other"})
        in_russian = self.ask("essay", language="ru").json()["detail"]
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
        step = {"kind": "power", "min": 20, "w": 250, "name": "VO2max secret", "role": "boss", "essay": "Once upon",
                "cues": [{"at_s": 5, "text": "Stand up"}, {"at_s": 9, "text": "Buy now"}]}  # fmt: skip
        self.model({"name": "20 min at 300 W", "steps": [step]})
        body = self.ask("20 min at 250 W, stand up at the 5th second").json()
        assert body["steps"] == [{"kind": "power", "w": 250, "min": 20, "cues": [{"at_s": 5, "text": "Stand up"}]}]
        assert body["name"] == ""  # 300 W is nobody's

    def test_a_workout_past_the_site_s_limits_is_refused_with_its_reason(self):
        self.model({"steps": [{"kind": "power", "min": 420, "w": 150}]})
        refused = self.ask("420 minutes at 150 W")
        assert refused.status_code == 422 and "6" in refused.json()["detail"]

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
            assert self.ask(user=organizer).status_code in (422, 503), str(steps)[:80]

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

    def test_no_answer_is_not_the_member_s_but_the_site_s(self):
        busy = llm.UnavailableError(llm.UnavailableError.BUSY)
        assert [self.ask(self.member, busy) for _time in range(4)] == [503] * 4
        assert self.ask(self.member) == 200  # none of the four was theirs
        assert self.ask(self.member) == 429  # the site's five are used up

    def test_an_answer_too_long_or_unreadable_was_written_for_the_member_and_counts(self):
        reasons = (llm.UnavailableError.TOO_LONG, llm.UnavailableError.BAD_ANSWER)
        assert [self.ask(self.member, llm.UnavailableError(reason)) for reason in reasons] == [422, 503]
        assert [self.ask(self.member) for _time in range(2)] == [200, 429]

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
