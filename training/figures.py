"""Whether a figure of the assistant's answer is one the member wrote (FR-712-018): "nothing made up" held by the
site, whatever the model does.

Each number of the words is read with its unit -- watts, a share of FTP, a cadence, a heart rate, a length, a count, or
none said -- from the words about it (``number_words.txt``, in the site's three languages). A figure of a step holds
when its number stands there under that unit or none, or in the workout being changed. It may follow from those only as
the words themselves say: "add 20 W", "5% more", "50% of it".

shortcut: a figure said of one step holds for any other -- "4 min rest" given the warm-up's 140 W passes: whose each
number is takes the reading the model is asked for. The member looks the steps over before saving them.
"""

from __future__ import annotations

import functools
import itertools
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: what each figure of a step is said in; a gear's numbers have no unit of their own
_UNITS = {
    **{f"{key}{end}": key for key in ("w", "pct", "cad", "hr") for end in ("", "_hi")},
    "f": "gear",
    "r": "gear",
}
#: a decimal has one or two digits: "87,5" is one number, "150,200,250" are three
_NUMBER = re.compile(r"\d+(?:[.,]\d{1,2}(?!\d))?")
#: what joins the numbers of one figure: "200-220 W", "60/70/80%", "1:30"
_JOINED = re.compile(r"\s*[-\u2013\u2014/:]\s*")
#: "5x4", "5 * 4": the x of a count -- the Latin letter, the Cyrillic one that looks like it, the sign
_TIMES = re.compile(r"\s*[x\u0445\u00d7*]\s*")
#: "5 x 4 min": a bigger number before an x or "times" is what is ridden, not how many times
_BIGGEST_COUNT = 100
#: "30/30" are seconds with no word for it; "300" alone is watts, not five minutes
_BIGGEST_BARE_SECONDS = 120
#: "0.9 FTP" is 90%; "250 FTP" is no share
_BIGGEST_SHARE = 3


def is_number(value: Any) -> bool:
    """Whether ``value`` is a number a step could hold: not true, NaN, less than nothing, or past every limit."""
    return isinstance(value, int | float) and not isinstance(value, bool) and 0 <= value < 10**7


@functools.cache
def _words() -> dict[str, re.Pattern]:
    """Each line of ``number_words.txt`` as a pattern of its words."""
    patterns = {}
    for line in Path(__file__).with_name("number_words.txt").read_text(encoding="utf-8").splitlines():
        kind, colon, words = line.partition(":")
        if colon and not line.startswith("#"):
            each = [word.strip() for word in (words.split("|") if "|" in words else words.split())]
            ends = (re.escape(word.rstrip("*")) + ("" if word.endswith("*") else r"(?!\w)") for word in each)
            patterns[kind] = re.compile("|".join(sorted(ends, key=len, reverse=True)))
    return patterns


def _says(kind: str, words: str) -> bool:
    """Whether ``words`` hold a word of ``kind``, as a word of its own or the beginning of one."""
    return any(not words[: found.start()][-1:].isalnum() for found in _words()[kind].finditer(words))


@dataclass(frozen=True)
class _Said:
    """A number of the words: its unit, or "" when none is said, and whether it is how much more or less, or what
    share of a power said before."""

    value: float
    unit: str
    change: bool = False
    share: bool = False


def _after(value: float, after: str) -> str:
    """The unit the words right after a number say."""
    glued = _words()["glued"].match(after)
    if glued:
        return "length"
    told = after.lstrip(" '\"\u2032\u2033")
    for unit in ("other", "length", "w", "pct", "cad", "hr", "count"):
        if _words()[unit].match(told):
            return "" if unit == "count" and value > _BIGGEST_COUNT else unit
    if _TIMES.fullmatch(after) and value <= _BIGGEST_COUNT:
        return "count"
    return "share" if value <= _BIGGEST_SHARE and _words()["ftp"].match(told) else ""


def _read(text: str) -> list[_Said]:
    """Every number of the text, each with what the words around it say of it."""
    found = [one for one in _NUMBER.finditer(text) if len(one[0]) < 10]  # "999...9" is no figure
    if not found:
        return []
    values = [float(one[0].replace(",", ".")) for one in found]
    ends = [*(one.start() for one in found[1:]), len(text)]
    gaps = [text[one.end() : end] for one, end in zip(found, ends, strict=True)]  # the words after each
    before = [text[: found[0].start()], *gaps]
    units = [_after(value, gap) for value, gap in zip(values, gaps, strict=True)]
    joined = [bool(_JOINED.fullmatch(gap)) for gap in gaps[:-1]]
    for i in reversed(range(len(joined))):  # "60/70/80%": the unit is said once, after the last
        if joined[i] and not units[i]:
            units[i] = "length" if ":" in gaps[i] else units[i + 1]
    for i, unit in enumerate(units):
        if unit in ("", "w"):
            told = ("cad", "hr", *(() if "%" in before[i] else ("other",)))  # "95% of FTP, 300 W": the watts are said
            units[i] = next((kind for kind in told if _says(f"before {kind}", before[i])), unit)
        # "a cadence of 85-95", "1:30"; and "1h30", where the hour's letter joins them
        if i and not units[i] and (joined[i - 1] or (units[i - 1] == "length" and before[i].isalpha())):
            units[i] = units[i - 1]
    for i, one in enumerate(joined):
        if (
            one
            and "/" in gaps[i]
            and not units[i]
            and not units[i + 1]
            and max(values[i : i + 2]) <= _BIGGEST_BARE_SECONDS
        ):
            units[i] = units[i + 1] = "length"
    return [
        _Said(
            value=round(value * 100, 2) if unit == "share" else value,
            unit="pct" if unit == "share" else unit,
            change=_says("change before", before[i])
            or bool(re.match(rf"\W*(?:[^\W\d]+\W+)?(?:{_words()['change after'].pattern})", gaps[i])),
            share=unit == "pct" and _says("share after", gaps[i]),
        )
        for i, (value, unit) in enumerate(zip(values, units, strict=True))
    ]


def _under(value: Any, keys: Iterable[str]) -> Iterator[float]:
    """Every number ``value`` holds under one of ``keys``, at any depth."""
    for key, one in _items(value):
        if key in keys and is_number(one):
            yield one


def _items(value: Any) -> Iterator[tuple[str, Any]]:
    """Every key of ``value`` with what stands under it, at any depth."""
    waiting = [value]
    while waiting:
        item = waiting.pop()
        if isinstance(item, dict):
            yield from item.items()
            waiting += [inner for inner in item.values() if isinstance(inner, dict | list)]
        elif isinstance(item, list):
            waiting += item


class Figures:
    """The figures of a member's words and of ``now``, the workout they change."""

    def __init__(self, text: str, now: list | None = None):
        self._text = " ".join(text.casefold().split())
        self._now = now or []
        self._said = _read(self._text)
        names = (one for key, one in _items(self._now) if key in ("name", "text") and isinstance(one, str))
        self._theirs = [self._text, *(" ".join(name.casefold().split()) for name in names)]
        self._seconds = self._lengths()
        self._held: dict[str, set[float]] = {}

    @property
    def ridden_by(self) -> bool:
        """Whether the words name anything to ride by: a power, a cadence, a heart rate, or a free ride."""
        return _says("free", self._text) or any(one.unit in ("w", "pct", "cad", "hr", "") for one in self._said)

    @property
    def free(self) -> bool:
        """Whether a step with nothing to ride by is asked for: in the words, or in the workout they change."""
        return _says("free", self._text) or any(key == "kind" and one == "free" for key, one in _items(self._now))

    @property
    def open(self) -> bool:
        return _says("open", self._text) or any(key == "open" and one is True for key, one in _items(self._now))

    def follow(self, answer: list) -> Figures:
        """Reckons which figures of ``answer`` follow from the said ones as the words say; asked before ``kept``."""
        for unit in ("w", "pct", "cad", "hr", "gear"):
            keys = [key for key, of in _UNITS.items() if of == unit]
            said = {one.value for one in self._said if one.unit in (unit, "")} | set(_under(self._now, keys))
            self._held[unit] = said | self._reckoned(unit, said, set(_under(answer, keys)))
        return self

    def _reckoned(self, unit: str, said: set[float], asked: set[float]) -> set[float]:
        """Those of ``asked`` a said change or share makes of a said one -- and, for a climb, of one another."""
        changes = [one for one in self._said if one.change]
        by = {one.value for one in changes if one.unit in (unit, "")}
        shares = {1 + sign * one.value / 100 for one in changes if one.unit in ("pct", "") for sign in (1, -1)}
        shares |= {one.value / 100 for one in self._said if one.share}
        made = {s * share for s in said for share in shares}
        held = {v for v in asked if any(abs(v - one) <= 0.5 for one in made)}
        waiting = [*said, *held] if by else []
        near = {round(v): v for v in asked - said}
        while waiting:
            value = waiting.pop()
            for further in {round(value + sign * one) for one in by for sign in (1, -1)}:
                if further in near and near[further] not in held:
                    held.add(near[further])
                    waiting.append(near[further])
        return held

    def kept(self, key: str, value: Any) -> float | None:
        """The figure under ``key`` when the member's words hold it: whole, but for a share of FTP said with a part."""
        held = self._held[_UNITS[key]]
        if not is_number(value) or value not in held:
            return None
        return value if key.startswith("pct") else int(value + 0.5)

    def _lengths(self) -> set[int]:
        """Every length the words can be read as, in seconds: a number of minutes, of seconds or of hours, "1:30" and
        "1 min 30" both ways, one said in words, and the workout's own, longer or shorter by a said one."""
        lengths = [one if one.unit in ("length", "") else None for one in self._said]
        read = {one.value * unit for one in lengths if one for unit in (60, 3600)}
        read |= {one.value for one in lengths if one and (one.unit or one.value <= _BIGGEST_BARE_SECONDS)}
        for a, b in itertools.pairwise(lengths):
            if a and b and b.value < 60:
                read |= {a.value * 60 + b.value, a.value * 3600 + b.value * 60}
        read |= {float(kind) for kind in _words() if kind.isdigit() and _says(kind, self._text)}
        now = {minutes * 60 for minutes in _under(self._now, {"min"})}
        if _says("longer", self._text) or any(one.change for one in self._said):
            shares = {one.value / 100 for one in self._said if one.unit == "pct"}
            changes = {(length, more) for length in now for more in (*read, *(length * p for p in shares))}
            now |= {length + sign * more for length, more in changes for sign in (1, -1)}
        return {round(seconds) for seconds in read | now if is_number(seconds)}

    def names_seconds(self, seconds: float) -> bool:
        return any(round(seconds) + off in self._seconds for off in (0, 1, -1))  # 0.33 of a minute is 20 s or 19.8

    def names_metres(self, metres: float) -> bool:
        said = {round(one.value * of) for one in self._said if one.unit in ("length", "") for of in (1, 1000)}
        return round(metres) in said or metres in _under(self._now, {"dist_m"})

    def names_times(self, times: float) -> bool:
        said = {one.value for one in self._said if one.unit in ("count", "")}
        return times in said or times in _under(self._now, {"times"})

    def quotes(self, words: Any) -> bool:
        """Whether ``words`` are the member's own, or stand in the workout already."""
        asked = " ".join(words.casefold().split()) if isinstance(words, str) else ""
        return bool(asked) and any(asked in one for one in self._theirs)

    def worded(self, name: Any) -> bool:
        """Whether ``name`` is made of the member's words, in whatever order: a workout's name is, or it is left out."""
        said = {word for one in self._theirs for word in re.findall(r"\w+", one)}
        return isinstance(name, str) and all(word in said for word in re.findall(r"\w+", name.casefold()))
