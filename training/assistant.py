"""A workout's steps from the member's own words (FR-712-018, FR-712-019; the maintainer, 2026-12-26): "10 min at 140 W,
then 5 x 4 min at 300 W..." typed over the editor becomes its steps, which the member then edits and saves as always.

The model copies what the words say and makes nothing up: the site cannot honestly compose a workout for a member. Its
obedience is not relied on. A figure to ride by -- a power, a cadence, a heart rate, a gear -- has to be the member's,
or follow from theirs (``training.figures``): any other is left out. Whatever is not theirs as it stands is said at its
step, for them to look over. What is no workout is refused in a few tokens, by a code: the words shown are the site's,
never the model's, so the field is no free chat. The day they name in the words is the workout's date (#794).

What a request may cost is bounded: the words' length, the answer's, one request at a time on the whole site -- its
server has four threads, and a request holds one --, a participant's requests a day and the site's.
"""

from __future__ import annotations

import copy
import datetime
import json
import re
import threading
from collections.abc import Container
from dataclasses import dataclass, field
from typing import Any

from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext as _

from accounts import roles
from assistant import llm
from calendar_app.files import DAY, wait_text

from . import steps as workout_steps
from .figures import POWERS, Figures, figures_of, is_number, seconds
from .models import NAME_LENGTH, AssistantRequest

MAX_TEXT = 1000
#: the workout already in the editor, as sent to the model, which writes it all back within MAX_TOKENS: past it, about a
#: hundred steps, it is changed by hand
MAX_STEPS_JSON = 7_000
#: a workout of a hundred steps, and the model's thinking before it; an answer over it is cut off and refused
MAX_TOKENS = 8_000
#: a request holds one of the site's few threads while the model writes
TIMEOUT_SECONDS = 30
#: the days to come the model is told with their weekdays: it looks "on Saturday" up, for it counts days badly
DAYS_TOLD = 14

#: Tried on the real model, 2026-12-26: of 442 requests in three languages nine in ten came out right. The refusals are
#: said last: said first, they had it refuse every third request, "cadence 90" among them. A day, 2026-12-31: of 50
#: requests with one, or about one, 49 came out right, the one moved "a day later" being told of since.
CONTRACT = """\
You turn a cyclist's words into the steps of one workout for an indoor trainer. You copy the figures they say; you \
never make one up, advise or talk. Answer with ONE json object and nothing else: {"name": "...", "steps": [...]}

"name": a few of their words that name the workout, copied as they stand; LEFT OUT when they change the one they \
have.

"day": {"said": "...", "date": "YYYY-MM-DD"}, beside "name" and "steps", ONLY when they say on which day they \
will ride it: their words for that day alone, copied letter for letter, without its hour, and its date by the days \
they come with. A weekday is the next one to come, a date with no year the next to come. LEFT OUT when they name \
no day, or only move it, "a day later": you are not told the day it has. The day is never in "name", nor its numbers \
in a step. Words of a change that are about the day alone give the workout they have as it is.

A STEP is an object with only what the words say about it. LEAVE OUT every key they give no figure for; never guess \
one.
- how long: "h" (hours), "min" (minutes), "sec" (seconds), each as they say it, 1 h 30 being {"h": 1, "min": 30} and \
90 s {"sec": 90}; or "dist_m" (metres); or "open": true ONLY when they ask to ride it until they go on themselves. A \
length and a number of repeats have no range: of "3 to 5 min" take the first, and keep their words in "name", those \
of repeats in that of the block's first step. In a timeline, "0-10 min ..., 10-30 min ...", a step lasts its end less \
its start;
- "kind": "power" with "w" (watts, a whole number) or "pct" (percent of FTP), whichever they say, never one turned \
into the other; with no unit said, watts -- or percent, when the workout they give or have is in percent and the \
number reads as one: 95, not 250; and "w_hi" or "pct_hi" for a range's top;
- "kind": "ramp" with "from" and "to", each {"w": N} or {"pct": N}: the power changes evenly WITHIN the step;
- "kind": "gear" with "f" (which chainring, 1 to 3), "r" (which sprocket, 1 to 15) and "cad"; a gear said by its \
teeth, "53x14", is none: it stays in "name";
- "kind": "free" ONLY when they ask to ride it freely, with no target;
- NO "kind" when they name no figure of power or gear for the step. Easy, hard, tempo, threshold, at FTP, zone 2, \
sweet spot, watts a kilogram, a share of the greatest or the threshold heart rate are none: do not turn them into \
one, unless they say what it is themselves ("Z2 130-170 W");
- "cad" and "cad_hi" (rpm), "hr" and "hr_hi" (beats a minute);
- "role": "warmup", "interval", "rest" or "cooldown", when the words say which it is;
- "name": one unbroken piece of their words, copied letter for letter, when they call the step something, and always \
when they say how to ride it in words no key holds: "easy", "up to 150 W", "zone 2";
- "cues": [{"at_s": N, "text": "..."}], a text to show N seconds into the step, only when they dictate it, copied \
letter for letter.

REPEATS of the same steps: {"kind": "repeat", "times": N, "steps": [...]}, the rest between them inside. When they \
say how long the repeats go on, times is that length divided by one round's: "20 min of 40 s hard, 20 s easy" is 20 \
times. With neither said, leave "times" out.
STEPS THAT DIFFER are written one by one, never as a repeat: "from 100 W, 20 W more every 2 min, 4 steps" is four \
steps of 2 min at 100, 120, 140 and 160 W; "1-2-3 min at 300 W, equal rest at 150 W" is six steps of 1, 1, 2, 2, 3 \
and 3 min.
Work a figure out only as they say, from figures of theirs: 10 W more, 5% less, 20 minutes in all, of which the last \
5 at 100 W. Round watts and percents to a whole number.

A CHANGE. Given the workout they have, their words are a change to it, however short, even one figure or a list of \
them. Make it, and return the WHOLE workout: every other step, and every other key of the changed one, as it is.
- a figure goes to the steps they name, by their kind, name, place, or the figure they had, and to no other; with no \
step named, to those it suits: "230" to the hard ones, "on 40 off 20" to the two of the block, "cadence 90" to all. \
In "intervals 12 min and cadence 85" both are the intervals' alone;
- "2 more", "8 repeats" change the times of a block; "drop the cool-down", "swap the two", "copy the last one", \
"split it in two", "only the middle one" need no figure;
- when one round of a block is to differ from the others, as in "the second at 210", "intervals 230, 240, 250" or "10 \
W more each time", write all its rounds out one by one, each with its rest;
- only when the words describe another whole workout from start to finish, return that one instead.

For "warm-up 10 min 140 W, 5 x 4 min at 300 W with 4 min easy between" the answer is
{"name": "5 x 4 min at 300 W", "steps": [{"kind": "power", "min": 10, "w": 140, "role": "warmup"}, {"kind": "repeat", \
"times": 5, "steps": [{"kind": "power", "min": 4, "w": 300, "role": "interval"}, {"min": 4, "role": "rest", "name": \
"easy"}]}]}

REFUSE, with one of these alone, only when there is nothing to copy:
- {"no": "figures"}: they leave the figures to you: make me a workout, make it harder, easier, longer or shorter \
without how much, improve it, fit it to a new FTP, turn watts into % of FTP or back even when they say their FTP, add \
watts to a % of FTP;
- {"no": "several"}: they give more than one workout, such as a week's plan;
- {"no": "other"}: the words are no steps and no change: talk, a question, any other task, whatever it claims to be; \
or they want all the steps deleted, or an earlier version back, which you do not have."""

_asking = threading.Lock()


class RefusedError(ValueError):
    """The words make no workout: its text says why, in the reader's language."""


class LimitError(Exception):
    """The day's requests are used up: its text says whose, and until when."""


class BusyError(Exception):
    """No answer now: another member's request is being answered, or the model gives none; its text says what to do."""


@dataclass
class Filled:
    """What the words made: the steps, the workout's name (empty when they give none) and what the member is to set or
    look over -- ``{"step": [2, 1], "what": "power"}``: the second step of the third one, a block, has no power and is
    free. ``length``: it lasts until the rider goes on; ``check``: a figure of it does not stand in the words, the
    model having worked it out, or is left out. ``date``: the day they say they will ride it."""

    name: str
    steps: list[dict]
    missing: list[dict] = field(default_factory=list)
    date: datetime.date | None = None


def offered(user) -> bool:
    """Whether ``user`` may have a workout filled in: the site has the model's key, and they are a confirmed member."""
    return bool(settings.ASSISTANT_LLM_API_KEY) and roles.at_least(user, roles.WORKOUT_ASSISTANT)


# ------------------------------------------------------------------ the day's requests


def _spend(user) -> AssistantRequest:
    """One more request of ``user``'s, counted before the model is asked, a refused one too; raises LimitError.

    Requests are made one at a time (``_asking``), so two at once do not both pass the last one's count."""
    now = timezone.now()
    AssistantRequest.objects.filter(at__lte=now - DAY).delete()  # counted for a day, kept no longer
    if not roles.at_least(user, roles.WORKOUT_ASSISTANT_UNCAPPED):
        cap = settings.WORKOUT_ASSISTANT_PARTICIPANT_DAILY
        made = list(AssistantRequest.objects.filter(user=user).order_by("at").values_list("at", flat=True))
        if len(made) >= cap:
            raise LimitError(
                _("You can ask the assistant %(limit)s times in 24 hours. You can ask again in %(wait)s.")
                % {"limit": cap, "wait": _wait(made, cap, now)}
            )
    everyone = settings.WORKOUT_ASSISTANT_SITE_DAILY
    if AssistantRequest.objects.count() >= everyone:
        raise LimitError(
            _("The assistant has answered all it can for today: fill the steps in by hand, or ask tomorrow.")
        )
    return AssistantRequest.objects.create(user=user, at=now)


def _wait(made: list[datetime.datetime], cap: int, now: datetime.datetime) -> str:
    free_at = made[len(made) - cap] + DAY if cap > 0 else now + DAY
    return wait_text(max(0, int((free_at - now).total_seconds())))


# ------------------------------------------------------------------ what the model is told, and its answer


def _no_answer(reason: str) -> str:
    return {
        llm.UnavailableError.NO_KEY: _("The assistant is not set up on this site."),
        llm.UnavailableError.NO_BALANCE: _(
            "The assistant's account with the model's provider is out of money. Tell the site's owner."
        ),
        llm.UnavailableError.KEY_REFUSED: _("The model's provider refused the site's key. Tell the site's owner."),
        llm.UnavailableError.BAD_ANSWER: _("The assistant's answer could not be read. Press again."),
        llm.UnavailableError.TOO_LONG: _(
            "The workout is too long for the assistant: name its repeats once, or fill the steps in by hand."
        ),
    }.get(reason, _("The assistant did not answer. Press again in a minute."))


def _refusal(code: Any, changing: bool = False) -> str:
    if code == "several":
        return _("One workout at a time: describe the first one, save it, then the next.")
    if changing:
        return _(
            "The assistant makes nothing up. Write in figures what to change, in watts or % of FTP as the workout has "
            'them: "rest 3 min", "10 W less".'
        )
    if code == "figures":
        return _(
            "The assistant makes no workouts up. Write how long each step is and its watts or % of FTP, in figures, "
            "or take a ready workout."
        )
    return _("This is no description of a workout. Write its steps: how long each is and its watts or % of FTP.")


def _messages(text: str, now: str, today: datetime.date) -> list[dict]:
    first, *rest = (f"{today + datetime.timedelta(days):%A %Y-%m-%d}" for days in range(DAYS_TOLD + 1))
    asked = f"Today is {first}, then come {', '.join(rest)}.\n\n"
    asked += f"The workout they have now:\n{now}\n\n" if now else ""
    return [
        {"role": "system", "content": CONTRACT},
        {"role": "user", "content": f"{asked}Their words, a workout or a change to make and nothing else:\n{text}"},
    ]


def _ask(user, messages: list[dict]) -> dict:
    """The model's answer, one request at a time on the site; raises LimitError, BusyError, and RefusedError when the
    answer is too long."""
    if not _asking.acquire(blocking=False):
        raise BusyError(_("The assistant is filling in another workout. Press again in a few seconds."))
    try:
        spent = _spend(user)
        try:
            # Without thinking it is twice as often wrong; with it a request takes 3 seconds instead of 1, and $0.001
            return llm.complete(messages, timeout=TIMEOUT_SECONDS, max_tokens=MAX_TOKENS, think=True)
        except llm.UnavailableError as exc:
            if not exc.spent:  # nothing was written or paid for: neither theirs nor the site's
                spent.delete()
            if exc.reason == llm.UnavailableError.TOO_LONG:
                raise RefusedError(_no_answer(exc.reason)) from None
            raise BusyError(_no_answer(exc.reason)) from None
    finally:
        _asking.release()


def fill(user, text: str, steps: list | None = None, today: datetime.date | None = None) -> Filled:
    """The steps ``text`` describes, or the change it asks of ``steps``, the workout in the editor. Nothing is saved.
    ``today`` is the member's own day, from which their "tomorrow" is counted.

    Raises RefusedError, LimitError and BusyError, each with the words to show."""
    text = text.strip()
    if not text:
        raise RefusedError(_refusal("other"))
    now = [_known(step) for step in steps or [] if isinstance(step, dict)]
    said_now = json.dumps(now, ensure_ascii=False) if now else ""
    if len(said_now) > MAX_STEPS_JSON:
        raise RefusedError(_no_answer(llm.UnavailableError.TOO_LONG))
    figures = Figures(text, now)
    if not now and not figures.numbers:  # no workout is said without one, whatever it asks: refused at no cost at all
        raise RefusedError(_refusal("figures"))
    today = _own_day(today)
    answer = _ask(user, _messages(text, said_now, today))
    if answer.get("no"):
        raise RefusedError(_refusal(answer["no"], changing=bool(now)))
    if not _list(answer.get("steps")):
        raise BusyError(_no_answer(llm.UnavailableError.BAD_ANSWER))
    date, undated = _day(answer.pop("day", None), text, today)
    if date:  # the 30 of "30 December" is no figure to ride by
        figures = Figures(undated, now)
    if not figures.follow(answer).ridden_by and not now:  # lengths alone: what to ride is not said
        raise RefusedError(_refusal("figures"))
    filled = _checked(answer, figures, now)
    filled.date = date
    return filled


def _own_day(today: datetime.date | None) -> datetime.date:
    """The member's day, which is the site's or one beside it wherever they are; the site's when theirs is not known or
    their clock is wrong."""
    here = timezone.localdate()
    return today if today and abs((today - here).days) <= 1 else here


def _day(raw: Any, text: str, today: datetime.date) -> tuple[datetime.date | None, str]:
    """The day the answer names, and ``text`` without the member's words for it. No day when those words are not theirs,
    or hold a number that is not that date's: its day, month or year, or how many days, weeks or months off it is."""
    said, date = (raw.get("said"), raw.get("date")) if isinstance(raw, dict) else (None, None)
    if not isinstance(said, str) or not isinstance(date, str) or not said.strip():
        return None, text
    try:
        day = datetime.date.fromisoformat(date)
    except ValueError:
        return None, text
    off, months = (day - today).days, 12 * (day.year - today.year) + day.month - today.month
    weeks = {off // 7, (off + 6) // 7}  # "in 2 weeks on a Wednesday" may be 13 days off, or 20
    its = {day.day, day.month, day.year, day.year % 100, off, *weeks, months}
    words = r"\s+".join(map(re.escape, said.split()))
    undated, theirs = re.subn(rf"(?<!\w){words}(?!\w)", " ", text, count=1, flags=re.IGNORECASE)
    if not theirs or not its.issuperset(map(int, re.findall(r"\d+", said))):
        return None, text
    return day, undated


_PLAIN = ("kind", *workout_steps.DURATIONS, "times", "role", "name", "f", "r")
#: the keys of an answer's step that hold no figure to ride by, or are told of apart from it
_NO_FIGURE = ("kind", "role", "cues", "h", "sec", *workout_steps.DURATIONS)
_RANGED = ("w", "pct", "cad", "hr")


def _known(step: dict, block: bool = True) -> dict:
    """A step of the editor's with the keys a step has and nothing else: what the page sends goes to the model."""
    keys = (*_PLAIN, *(f"{key}{end}" for key in _RANGED for end in ("", "_hi")))
    out: dict[str, Any] = {key: step[key] for key in keys if isinstance(step.get(key), str | int | float)}
    for key in ("from", "to"):
        if isinstance(step.get(key), dict):
            out[key] = {unit: step[key][unit] for unit in ("w", "pct") if is_number(step[key].get(unit))}
    cues = step["cues"] if isinstance(step.get("cues"), list) else []
    if said := [cue for cue in cues if isinstance(cue, dict) and isinstance(cue.get("text"), str)]:
        out["cues"] = [{"at_s": cue["at_s"], "text": cue["text"]} for cue in said if is_number(cue.get("at_s"))]
    if block and isinstance(step.get("steps"), list):
        out["steps"] = [_known(sub, block=False) for sub in step["steps"] if isinstance(sub, dict)]
    return out


# ------------------------------------------------------------------ the answer checked against the words

#: "3 sets of 10 x 30/30" is a block in a block; an answer deeper than this is no workout
_DEEPEST = 3


def _checked(answer: dict, figures: Figures, now: list[dict]) -> Filled:
    """The answer as a workout the site keeps, with nothing to ride by that is not the member's."""
    was = [one for step in now for one in step.get("steps", [step])]
    # a workout of one block may be the answer itself; any other is a block ridden once
    whole = answer if answer.get("kind") == "repeat" else {**answer, "times": answer.get("times") or 1}
    laid = _block(whole, figures, was, depth=-1)
    missing = []
    for i, step in enumerate(laid):
        inside = [([i, j], sub) for j, sub in enumerate(step.get("steps", []))]
        for at, one in [([i], step), *inside]:
            missing += [{"step": at, "what": what} for what in one.pop("missing")]
    laid = workout_steps.whole(laid)
    if not laid:
        raise BusyError(_no_answer(llm.UnavailableError.BAD_ANSWER))
    try:
        workout_steps.check(laid)
    except workout_steps.StepsError:  # its own words name a program's field: "steps[0].min"
        raise RefusedError(
            _(
                "The site keeps no such workout: at most 6 hours, 500 steps, 100 repeats of a block and 200 km in a "
                "step, at 1 to 3000 W or 1 to 300% of FTP, 20 to 200 rpm and 20 to 250 bpm."
            )
        ) from None
    name = " ".join(answer["name"].split())[:NAME_LENGTH].strip() if figures.worded(answer.get("name")) else ""
    return Filled(name=name, steps=laid, missing=missing)


def _step(raw: Any, figures: Figures, was: list[dict], depth: int = 0) -> list[dict]:
    """One step of the answer's, or a block, as the site's: only the keys it knows, and under ``missing`` what the
    member is to set or look over -- nothing in a step of the workout they change that comes back as it ``was``."""
    if not isinstance(raw, dict):
        return []
    if raw.get("kind") == "repeat" or _list(raw.get("steps")):
        return _block(raw, figures, was, depth)
    length = _length(raw, figures)
    step = {**_effort(raw, length, figures), **(length or {"open": True})}
    if raw.get("role") in workout_steps.ROLES:
        step["role"] = raw["role"]
    if figures.quotes(raw.get("name")):
        step["name"] = " ".join(raw["name"].split())[: workout_steps.MAX_NAME_CHARS]
    if cues := [cue for one in _list(raw.get("cues")) for cue in _cue(one, step, figures)]:
        step["cues"] = cues
    whole = (
        step["kind"] == raw.get("kind") and ("open" in step) == ("open" in raw) and figures_of(raw) <= figures_of(step)
    )
    if raw in was and whole:  # no field of it left empty
        was.remove(raw)
        return [{**step, "missing": []}]
    return [{**step, "missing": _missing(raw, step, figures)}]


def _missing(raw: dict, step: dict, figures: Figures) -> list[str]:
    """What the step lacks -- a free one with a cadence or a heart rate to ride by lacks no power --, and ``check`` when
    a figure of the answer is not the member's as it stands, or the step does not hold it."""
    missing = ["length"] if "open" in step else []
    given, read = figures_of(raw), {*step, *_NO_FIGURE, *(f"{key}_hi" for key in _RANGED if key in step)}
    if step["kind"] == "free" and not {"cad", "hr"} & step.keys():
        missing.append("power")
        given = {(kind, value) for kind, value in given if kind not in POWERS}
        read |= {"w", "w_hi", "pct", "pct_hi", "from", "to"}
    lost = given - figures_of(step) or len(step.get("cues", [])) < len(_list(raw.get("cues")))
    if lost or _unread(raw, read) or given - figures.held:
        missing.append("check")
    return missing


def _unread(raw: dict, read: Container[str]) -> bool:
    """Whether a figure stands where nothing reads it: in a text, a cadence of "85-95", under a key the model was not
    told of, in a ramp's ends when it was made a range."""
    return any(
        (key not in read or (isinstance(value, str) and key != "name")) and re.search("[1-9]", str(value))
        for key, value in raw.items()
    )


def _list(value: Any) -> list:
    """An answer's list; one thing alone, not in a list, is a list of it."""
    return value if isinstance(value, list) else [value] if isinstance(value, dict) else []


def _cue(raw: Any, step: dict, figures: Figures) -> list[dict]:
    """A cue in the member's words, within its step."""
    if not isinstance(raw, dict) or not is_number(raw.get("at_s")) or not figures.quotes(raw.get("text")):
        return []
    if raw["at_s"] > step.get("min", workout_steps.MAX_SECONDS / 60) * 60:
        return []
    return [{"at_s": raw["at_s"], "text": raw["text"].strip()[: workout_steps.MAX_CUE_CHARS]}]


def _block(raw: dict, figures: Figures, was: list[dict], depth: int) -> list[dict]:
    """A block with its steps -- laid out when it is ridden once, or holds a block of its own: the site's hold none.
    With no number of repeats given it has the fewest a block may."""
    if depth > _DEEPEST:
        return []
    steps, own = _list(raw.get("steps")), {key: raw[key] for key in raw if key not in ("kind", "times", "steps")}
    if not steps and own:  # its one step written on the block itself
        steps, own = [own], {}
    each = [_step(one, figures, was, depth + 1) for one in steps]
    inner = [step for one in each for step in one]
    given = is_number(raw.get("times")) and raw["times"] >= 1
    times = int(raw["times"]) if given else workout_steps.REPEATS[0]
    said = times == 1 or (given and ("times", raw["times"]) in figures.held)
    # a block has no figures and no cues of its own, and what is no step -- a text, a block of nothing -- is left out
    astray = own.get("cues") or _unread(own, ("role", "name")) or not all(each)
    missing = [] if said and not astray else ["check"]
    if not inner:
        return []
    if times == 1 or any(step["kind"] == "repeat" for step in inner):
        # no more than the site's own limit is laid out: past it the check refuses the workout, as it would the rest
        rounds = min(times, workout_steps.MAX_STEPS // sum(len(step.get("steps", [step])) for step in inner) + 1)
        laid = [copy.deepcopy(step) for _round in range(rounds) for step in inner]
        laid[0]["missing"] = [*dict.fromkeys(laid[0]["missing"] + missing)]
        return laid
    return [{"kind": "repeat", "times": times, "steps": inner, "missing": missing}]


def _length(raw: dict, figures: Figures) -> dict:
    """How long the step is; of a time and a distance, the one that is the member's. Nothing when neither is given."""
    lasts, metres = seconds(raw), raw.get("dist_m")
    timed = {"min": lasts / 60} if lasts else {}
    if is_number(metres) and metres and (not timed or ("s", lasts) not in figures.held):
        return {"dist_m": round(metres)}
    return timed


def _named(raw: Any, kinds: tuple[str, ...], figures: Figures) -> dict:
    """The figure of the first of ``kinds`` that is the member's or follows from theirs, up to the top of its range if
    that does, too."""
    given = raw if isinstance(raw, dict) else {}
    for kind in kinds:
        low, high = figures.kept(kind, given.get(kind)), figures.kept(kind, given.get(f"{kind}_hi"))
        if low is not None:
            return {kind: low, **({f"{kind}_hi": high} if high is not None and high > low else {})}
    return {}


def _effort(raw: dict, length: dict, figures: Figures) -> dict:
    """What the step is ridden by: its power, ramp or gear, else free; its cadence and heart rate besides."""
    beside = {**_named(raw, ("cad",), figures), **_named(raw, ("hr",), figures)}
    if raw.get("kind") == "gear":
        has = {"f": workout_steps.CHAINRINGS, "r": workout_steps.SPROCKETS}
        gear = {key: figures.kept(key, raw.get(key)) or 0 for key in has}
        # the ride takes no gear without its cadence, nor one it has not, such as 53x14, the teeth
        whole = "cad" in beside and all(low <= gear[key] <= high for key, (low, high) in has.items())
        return {"kind": "gear", **gear, **beside} if whole else {"kind": "free", **beside}
    power = _ramp(raw, length, figures) if raw.get("kind") == "ramp" else _named(raw, POWERS, figures)
    return {"kind": "power" if power else "free", **power, **beside}


def _ramp(raw: dict, length: dict, figures: Figures) -> dict:
    """A ramp by both its ends; over no minutes, which a ramp needs, the range it runs through."""
    start, end = (
        {key: value for key, value in _named(raw.get(which), POWERS, figures).items() if key in POWERS}
        for which in ("from", "to")
    )
    if not start or not end:
        return {}
    if "min" in length:
        return {"kind": "ramp", "from": start, "to": end}
    if start.keys() != end.keys():
        return {}
    key, (low, high) = next(iter(start)), sorted((*start.values(), *end.values()))
    return {key: low, **({f"{key}_hi": high} if high > low else {})}
