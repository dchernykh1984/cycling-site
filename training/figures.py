"""Whether a figure of the assistant's answer is one the member wrote (FR-712-018): "nothing made up" held by the
site, whatever the model does.

A figure holds when it stands in the member's words, or in the workout they were changing, or follows from those by
the arithmetic people ask for: "from 150 W up by 25", "5% more", "rest at 50% of it". A number said of a length or a
count -- "60 min", "5 x" -- is no power, and one said of a power is no length: ``number_words.txt`` holds the words
that tell them apart, in the site's three languages.
"""

from __future__ import annotations

import functools
import math
import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

_EFFORTS = frozenset({"w", "w_hi", "pct", "pct_hi", "cad", "cad_hi", "hr", "hr_hi", "f", "r"})
_NUMBER = r"\d+(?:[.,]\d+)?"
#: "5x4", "5 * 4": the x of a count -- the Latin letter, the Cyrillic one that looks like it, the sign
_TIMES = r"[x\u0445\u00d7*]\s*(?=\d)"
#: "up by 25": what a power goes up or down by; a bigger number is a power of its own, no difference between two
_BIGGEST_DIFFERENCE = 100
#: "5 x 4 min": a bigger number before an x or "times" is what is ridden, not how many times
_BIGGEST_COUNT = 100
#: "30/30" are seconds with no word for it; "300" alone is watts, not five minutes
_BIGGEST_BARE_SECONDS = 120


def is_number(value: Any) -> bool:
    """Whether ``value`` is a number a step could hold: not true, NaN, less than nothing, or past every limit."""
    return isinstance(value, int | float) and not isinstance(value, bool) and 0 <= value < 10**7


@functools.cache
def _words() -> dict[str, str]:
    """``number_words.txt`` as patterns: each kind of word after a number, and each length said with none."""
    patterns = {}
    for line in Path(__file__).with_name("number_words.txt").read_text(encoding="utf-8").splitlines():
        kind, colon, words = line.partition(":")
        if colon and not line.startswith("#"):
            found = words.split("|") if "|" in words else words.split()
            patterns[kind] = "|".join(
                re.escape(word[:-1]) if word.endswith("*") else re.escape(word) + r"(?!\w)"
                for word in map(str.strip, found)
            )
    return {**patterns, "count": f"{_TIMES}|{patterns['count']}"}


def _number(words: str) -> float:
    return float(words.replace(",", "."))


def _numbers(text: str) -> Iterator[tuple[float, str]]:
    """Each number of the text with what is said of it: the kind of the word after it, or after its range's or pair's
    other end ("90-120 min", "300/150 W"), or nothing. A clock's -- "1:30" -- are lengths, and "30/30" with no word."""
    kinds = {kind: words for kind, words in _words().items() if not kind.isdigit()}
    said = "|".join(f"(?P<{kind}>{words})" for kind, words in kinds.items())
    one = rf"(?P<n>{_NUMBER})(?:\s*(?P<to>[-\u2013\u2014/])\s*(?P<top>{_NUMBER}))?\s*['\"]?\s*(?:{said})?"
    for found in re.finditer(rf"(?P<clock>\d+:\d\d)|{one}", text):
        if found["clock"]:
            yield from ((_number(part), "length") for part in found["clock"].split(":"))
            continue
        kind = next((kind for kind in kinds if found[kind]), "")
        values = [_number(part) for part in (found["n"], found["top"]) if part]
        if not kind and found["to"] == "/" and max(values) <= _BIGGEST_BARE_SECONDS:
            kind = "length"
        for value in values:
            yield value, "" if kind == "count" and value > _BIGGEST_COUNT else kind


def _under(value: Any, keys: Iterable[str]) -> Iterator[float]:
    """Every number ``value`` holds under one of ``keys``, at any depth."""
    waiting = [value]
    while waiting:
        item = waiting.pop()
        if isinstance(item, dict):
            for key, inner in item.items():
                if isinstance(inner, dict | list):
                    waiting.append(inner)
                elif key in keys and is_number(inner):
                    yield inner
        elif isinstance(item, list):
            waiting += item


class Figures:
    """The figures of a member's words and of ``now``, the workout they change; ``answer`` is the model's steps, whose
    powers may climb from a said one by a said difference."""

    def __init__(self, text: str, now: list, answer: list):
        self._text = " ".join(text.casefold().split())
        self._names = [*(" ".join(name.casefold().split()) for name in _strings(now)), self._text]
        found = [(value, kind) for value, kind in _numbers(self._text) if is_number(value)]  # "999...9" is no figure
        self._all = [value for value, _kind in found]
        self._counts = {value for value, kind in found if kind != "effort"} | set(_under(now, {"times"}))
        self._now_seconds = [minutes * 60 for minutes in _under(now, {"min"})]
        self._now_metres = list(_under(now, {"dist_m"}))
        said = [value for value, kind in found if kind in ("", "effort")]
        asked = set(_under(answer, _EFFORTS))
        # a number the answer rides by is a power of its own, not a difference between two -- unless said twice
        by = {value for value in said if value not in asked or said.count(value) > 1}
        self._efforts = self._reached(asked, {*said, *_under(now, _EFFORTS)}, by)
        self._lengths = [(value, kind) for value, kind in found if kind in ("", "length")]
        self._seconds = self._said_seconds()

    @staticmethod
    def _reached(asked: set[float], said: set[float], by: set[float]) -> set[float]:
        """Those of ``asked`` that are said, or are a said share of a said one or so much more or less than it -- and
        then those a said difference further on, step after step, for a climb."""
        shares = {s * share for s in said for p in by for share in (p / 100, 1 + p / 100, 1 - p / 100)}
        rounded = {whole for share in shares for whole in (math.floor(share), math.ceil(share))}
        held = {v for v in asked if v in said or v in rounded}
        at = {round(v): v for v in asked}
        reached = [*said, *held]
        while reached:
            value = reached.pop()
            for difference in by:
                for further in (value + difference, value - difference):
                    v = at.get(round(further))
                    if difference <= _BIGGEST_DIFFERENCE and v is not None and v not in held:
                        held.add(v)
                        reached.append(v)
        return held

    def _said_seconds(self) -> set[int]:
        """Every length the words can be read as, in seconds: a number of minutes, of seconds or of hours, "1:30" and
        "1 min 30" both ways, a length said in words, and the workout's own lengths, longer or shorter by a said one."""
        read = [n * unit for n, _kind in self._lengths for unit in (60, 3600)]
        read += [n for n, kind in self._lengths if kind or n <= _BIGGEST_BARE_SECONDS]
        for a, b in re.findall(rf"({_NUMBER})\s*(?::|(?:{_words()['length']})\w*)\s*({_NUMBER})", self._text):
            read += [_number(a) * 60 + _number(b), _number(a) * 3600 + _number(b) * 60]
        for seconds, words in _words().items():
            if seconds.isdigit() and re.search(rf"(?<!\w)(?:{words})", self._text):
                read.append(int(seconds))
        changed = [now + sign * said for now in self._now_seconds for said in read for sign in (1, -1)]
        changed += [now * (1 + sign * p / 100) for now in self._now_seconds for p in self._all for sign in (1, -1)]
        return {round(seconds) for seconds in (*read, *self._now_seconds, *changed)}

    def names_effort(self, value: float) -> bool:
        """Watts, a share of FTP, a cadence, a heart rate, a gear."""
        return value in self._efforts

    def names_seconds(self, seconds: float) -> bool:
        return any(round(seconds) + off in self._seconds for off in (0, 1, -1))  # 0.33 of a minute is 20 s or 19.8

    def names_metres(self, metres: float) -> bool:
        return metres in self._now_metres or any(metres in (n, n * 1000) for n, _kind in self._lengths)

    def names_times(self, times: int) -> bool:
        return times in self._counts

    def quotes(self, words: Any) -> bool:
        """Whether ``words`` are the member's own, or stand in the workout already."""
        asked = " ".join(words.casefold().split()) if isinstance(words, str) else ""
        return bool(asked) and any(asked in name for name in self._names)

    def holds_all_of(self, name: str) -> bool:
        """Whether every number of a workout's name is in the words: "5 x 4 min 300 W"."""
        return all(_number(n) in self._all for n in re.findall(_NUMBER, name))


def _strings(value: Any) -> Iterator[str]:
    """Every name and cue of the workout being changed."""
    waiting = [value]
    while waiting:
        item = waiting.pop()
        if isinstance(item, dict):
            yield from (item[key] for key in ("name", "text") if isinstance(item.get(key), str))
            waiting += [inner for inner in item.values() if isinstance(inner, dict | list)]
        elif isinstance(item, list):
            waiting += item
