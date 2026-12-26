"""Which figures of the assistant's answer are the member's (FR-712-018): "nothing made up" is held by the site,
whatever the model does.

A figure is theirs when its number stands in their words, or it is in the workout they are changing. One the model has
worked out -- 10 W more, 5% less, each step 20 W above the last -- follows from theirs when the words hold a number for
it: one the answer uses for nothing else. What the words mean is the model's reading, and theirs to look over: the site
reads no language, for the ways to say a change are without end. But a number with its unit is of that unit alone, and
one said once with none is one thing: "60 min easy" is no hour at 60%.
"""

from __future__ import annotations

import functools
import itertools
import re
from collections import Counter, defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import Any

POWERS = ("w", "pct")
RIDDEN_BY = (*POWERS, "cad", "hr", "f", "r")
#: the other figures of a step or a block; its length is one more, ``s``
_OTHERS = ("dist_m", "times", "at_s")
_LASTS = {"h": 3600, "min": 60, "sec": 1}
#: how long a step lasts, and when in it a cue is shown
_TIMES = ("s", "at_s")
#: a decimal has one or two digits: "87,5" is one number, "150,200,250" are three
_NUMBER = re.compile(r"\d+(?:[.,]\d{1,2}(?!\d))?")


def is_number(value: Any) -> bool:
    """Whether ``value`` is a number a step could hold: not true, NaN, less than nothing, or past every limit."""
    return isinstance(value, int | float) and not isinstance(value, bool) and 0 <= value < 10**7


@functools.cache
def _words() -> dict[str, re.Pattern]:
    """Each line of ``number_words.txt`` as a pattern of its words, whole or beginnings."""
    patterns = {}
    for line in Path(__file__).with_name("number_words.txt").read_text(encoding="utf-8").splitlines():
        kind, colon, words = line.partition(":")
        if colon and not line.startswith("#"):
            each = [word.strip() for word in words.split("|")]
            ends = [re.escape(word.rstrip("*")) + ("" if word.endswith("*") else r"(?!\w)") for word in each]
            # "90 a minute", "30 km an hour" in Russian, with "v", are no lengths
            starts = r"(?<!\w)(?<! \u0432 )" if kind.isdigit() else ""
            starts += r"(?<!\d )" if kind == "3600" else ""  # the "hours" of "2 hours" are no length of their own
            patterns[kind] = re.compile(f"{starts}(?:{'|'.join(sorted(ends, key=len, reverse=True))})")
    return patterns


def _objects(value: Any) -> Iterator[dict]:
    """Every object of an answer or a workout, at any depth: its steps, a ramp's ends, a step's cues."""
    waiting = [value]
    while waiting:
        item = waiting.pop()
        if isinstance(item, dict):
            yield item
        if isinstance(item, dict | list):
            waiting += item.values() if isinstance(item, dict) else item


def seconds(step: dict) -> int:
    """How long a step says it lasts, its hours, minutes and seconds together; 0 when it says nothing."""
    return round(sum(step[key] * of for key, of in _LASTS.items() if is_number(step.get(key))))


def _own(item: dict) -> Iterator[tuple[str, float]]:
    """An object's own figures with their kinds: a range's top is of the kind of its bottom, and nought is no figure."""
    if lasts := seconds(item):
        yield "s", lasts
    for key, one in item.items():
        if (kind := key.removesuffix("_hi")) in (*RIDDEN_BY, *_OTHERS) and is_number(one) and one:
            yield kind, one


def figures_of(value: Any) -> set[tuple[str, float]]:
    """Every figure of a step, a workout or an answer, with its kind."""
    return {one for item in _objects(value) for one in _own(item)}


def _ways(kind: str, value: float, item: dict) -> list[list[tuple[str, float]]]:
    """The ways a figure of ``item`` may be said, each by its numbers with their units: 90 s as "1:30", as it is given,
    as "1.5 min" or "90 s"; 1500 m as "1.5 km"; 90% as "0.9 FTP" -- but the "1." of a list is no 1.0 FTP."""
    if kind in _TIMES:
        given = [(key, item[key]) for key in _LASTS if is_number(item.get(key))]
        clocks = [[("h", value // 3600), ("min", value % 3600 / 60)], [("min", value // 60), ("sec", value % 60)]]
        ways = [*clocks, given, *([(unit, value / of)] for unit, of in _LASTS.items())]
    else:
        units = {"dist_m": {"m": 1, "km": 1000}, "pct": {"pct": 1, "ftp": 100} if value % 100 else {"pct": 1}}
        ways = [[(unit, value / of)] for unit, of in units.get(kind, {kind: 1}).items()]
    rounded = [[(unit, round(number, 2)) for unit, number in way] for way in ways]
    return [way for way in rounded if any(number for _unit, number in way)]


class Figures:
    """The figures of a member's words and of ``now``, the workout they change; and, once ``follow`` has read an
    answer, which of its figures are theirs (``held``) and which follow from theirs (``reckoned``)."""

    def __init__(self, text: str, now: list | None = None):
        # "90 w/ 10 easy" is with and no watts -- "20 W/min" are --, "300 \u0447/\u0437 4" -- through -- no hours
        words = re.sub(r"(?<![\w.])\.(?=\d)", "0.", " ".join(text.casefold().split()))  # ".9 FTP"
        words = re.sub(r" w/(?!kg|min|\u043a\u0433|\u043c\u0438\u043d)|\u0447[/-]\u0437(?!\w)", " ", words)
        self._now = Counter(one for item in _objects(now or []) for one in _own(item))
        self._units: Counter[tuple[str, float]] = Counter()  # the numbers with a unit, and how often each is said
        self._bare: Counter[float] = Counter()  # those with none
        for one in _NUMBER.finditer(words):
            if len(one[0]) < 10:  # "999...9" is no figure
                after = words[one.end() : one.end() + 20].lstrip()
                clock = re.search(r"\d:$", words[: one.start()])  # "1:30 min": the 30 is no minutes
                units = (kind for kind, said in _words().items() if kind.isalpha() and said.match(after))
                unit = None if clock else next(units, None)
                # "300,4 min" may be 300 and 4 minutes: a decimal's parts are said, too, the first with no unit
                *first, last = map(float, re.split("[.,]", one[0]))
                whole = {float(one[0].replace(",", ".")), last}
                self._units.update((unit, number) for number in whole if unit)
                self._bare.update(first if unit else {*first, *whole})
        self._beside = {*itertools.pairwise(map(float, re.findall(r"\d+", words)))}  # as the two of "1:30" or "1 h 30"
        self._lengths: set[int] = set()  # those said with no number
        for kind, said in _words().items():
            if kind.isdigit():
                words, often = said.subn(" ", words)  # found once: "half an hour" is no hour
                self._lengths |= {int(kind)} if often else set()
        told = (text, *(one for item in _objects(now or []) for one in (item.get("name"), item.get("text"))))
        self._theirs = [" ".join(one.casefold().split()) for one in told if isinstance(one, str)]
        self._taken: dict[float, set[str]] = defaultdict(set)  # what each bare number is, once an answer is read
        self.held: set[tuple[str, float]] = set()
        self.reckoned: set[tuple[str, float]] = set()

    @property
    def numbers(self) -> bool:
        """Whether the words hold a number at all."""
        return bool(self._bare or self._units)

    @property
    def ridden_by(self) -> bool:
        """Whether the words name anything to ride by, as their units or the answer read them."""
        return any(kind in RIDDEN_BY for kind, _value in self._units.keys() | self.held)

    def follow(self, answer: dict | list) -> Figures:
        said = [(kind, value, item) for item in _objects(answer) for kind, value in _own(item)]
        said.sort(key=lambda one: one[0] in POWERS)  # a power takes what the rest leave
        for turned in (False, True):  # "five minutes at 300" says 300 W: only a number left over is its 300 seconds
            for kind, value, item in said:
                theirs = (kind, value) in self._now  # a power of theirs still takes its number: "a finish at 300"
                if (theirs and kind not in POWERS) or self._says(kind, value, item, turned) or theirs:
                    self.held.add((kind, value))
        # "100 W harder" where the rest is at 100 W: what the workout they change has already is not of the words
        answered = Counter((kind, value) for kind, value, _item in said)
        used, changed = answered - self._now, {kind for kind, _value in self._now - answered}
        for kind in RIDDEN_BY:
            have = {value for of, value in self.held | self._now.keys() | self._units.keys() if of == kind}
            asked = {value for of, value, _item in said if of == kind} - have
            have |= {100} if kind == "pct" else set()  # "5% above FTP"
            self.reckoned |= {(kind, value) for value in self._reckon(have, asked, self._spare(kind, used, changed))}
        return self

    def _spare(self, kind: str, used: Counter[tuple[str, float]], changed: set[str]) -> set[float]:
        """The numbers to work figures of ``kind`` out with: those the words say more often, with its unit or with none,
        than the answer has them for a figure -- "start at 50 W, +50 W" --, and percents as well."""
        numbers = {*self._bare, *(value for of, value in self._units if of == kind)}
        left = {
            one
            for one in numbers
            if self._bare[one] + self._units[kind, one] > len(self._taken[one] - {kind}) + used[kind, one]
            # "all 50 W easier" where a step is at 100 W: 50 W is what comes of it, too
            or (kind in changed and self._now[kind, 2 * one])
        }
        return left | {value for of, value in self._units - used if of == "pct"}

    def _says(self, kind: str, value: float, item: dict, turned: bool) -> bool:
        """Whether the words hold the figure in one of its ways: every number of it with its unit, or with none and not
        taken for a figure of another kind -- it is then this one's. A time in one number with no unit is said as the
        answer gives it; in another unit only when ``turned``."""
        if kind in _TIMES and value in self._lengths:
            return True
        ways = []
        for way in _ways(kind, value, item):
            bare = [number for unit, number in way if (unit, number) not in self._units]
            own = turned or not bare or len(way) > 1 or kind not in _TIMES or way[0] in item.items()
            if own and self._beside.issuperset(itertools.pairwise(number for _unit, number in way)):
                ways.append(bare)
        for bare in sorted(ways, key=bool):  # with its units first: a cue "at 5 minutes" is not the 300 of "at 300"
            if all(self._bare[one] > len(self._taken[one] - {kind}) for one in bare):
                for one in bare:
                    self._taken[one].add(kind)
                return True
        return False

    @staticmethod
    def _reckon(have: set[float], asked: set[float], spare: set[float]) -> set[float]:
        """Those of ``asked`` a spare number makes of a figure they have: so much or so many percent more or less, that
        share of it -- and so on from each to the next, as a climb goes."""
        near: dict[int, set[float]] = defaultdict(set)  # those asked, by the whole numbers beside each
        for one in asked:
            for whole in range(int(one) - 1, int(one) + 2):
                near[whole].add(one)
        found: set[float] = set()
        waiting = [*have] if asked and spare else []
        while waiting:
            one = waiting.pop()
            for by in spare:
                for made in (one + by, abs(one - by), one * (1 + by / 100), one * (1 - by / 100), one * by / 100):
                    # rounded either way, as they come: 55% less 5% is 52.25, 52.2, 52.3, 52 or 53
                    new = {it for it in near.get(int(made), ()) if abs(it - made) < (0.1 if it % 1 else 1)} - found
                    found |= new
                    waiting += new
        return found

    def holds(self, kind: str, value: Any) -> bool:
        """Whether a figure of the answer is theirs as it stands."""
        return is_number(value) and (kind, value) in self.held

    def kept(self, kind: str, value: Any) -> float | None:
        """A figure to ride by when it is theirs or follows from theirs: whole, but for a share of FTP."""
        if not self.holds(kind, value) and not (is_number(value) and (kind, value) in self.reckoned):
            return None
        return value if kind == "pct" else int(value + 0.5)

    def quotes(self, words: Any) -> bool:
        """Whether ``words`` are the member's own, or stand in the workout already."""
        asked = " ".join(words.casefold().split()) if isinstance(words, str) else ""
        return bool(asked) and any(asked in one for one in self._theirs)

    def worded(self, name: Any) -> bool:
        """Whether ``name`` is made of the member's words, in whatever order: a workout's name is, or it is left out."""
        said = {word for one in self._theirs for word in re.findall(r"\w+", one)}
        return isinstance(name, str) and all(word in said for word in re.findall(r"\w+", name.casefold()))
