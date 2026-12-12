"""How strong each finisher is, from the races they finished (issue #436, `specs/436-ratings/spec.md`).

Every race scores each finisher against its field: the level and the spread of the field's ratings, read from the
people who raced elsewhere too -- the "ranked runners" of the IOF's World Ranking -- and how far up the field the
finisher came, the place turned into the normal score of its share of the field. A person's rating is the average
of ALL their race scores: the recent weigh more, the ones far from the person's level less, and a prior worth a
quarter of a race holds the average. So a strong newcomer climbs at once, one lucky day after many races moves a
person little, and racing more lifts nobody (the maintainer, 2026-12-12; Elo-MMR's two phases, a performance per
round and a rating from the history of performances). The whole history is scored again every time, so a protocol
put right puts everything right.

People who never raced together, directly or through others, are not compared: each such pool has a scale of its
own, ``AVERAGE`` its average and ``SPREAD`` its spread.
"""

from __future__ import annotations

import datetime
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field

AVERAGE = 1000.0
SPREAD = 200.0
#: The prior every person starts from: the average, weighing as this share of one race
PRIOR_WEIGHT = 0.25
#: A race score further than this from the person's level weighs proportionally less (a crash, a lucky day)
OUTLIER = 2 * SPREAD
#: Rounds of scoring the races against the ratings the round before gave
ROUNDS = 10
#: A field's level is read from the people who raced elsewhere too once there are this many of them
KNOWN_FROM = 3
#: The least spread a field's ratings, and their normal scores, are taken to have
LEAST_SPREAD = SPREAD / 2
LEAST_Z_SPREAD = 0.3
#: A rating from fewer races than this is provisional
CONFIRMED_FROM = 2
DAYS_PER_MONTH = 30.44
DEFAULT_HALF_LIFE_MONTHS = 12.0

_NORMAL = statistics.NormalDist()
_UNNAMED = "~"


@dataclass(frozen=True)
class Finisher:
    """A row of a race's result: whom it names -- None for somebody the site cannot name, who holds a place in
    the field and gets no rating -- and their place; finishers on one place tie."""

    person: str | None
    place: int


@dataclass(frozen=True)
class Race:
    key: str
    day: datetime.date
    finishers: tuple[Finisher, ...]


@dataclass(frozen=True)
class Score:
    """What one race said of a person: their place of the field, and the race score it gave."""

    race: str
    place: int
    field: int
    score: float


@dataclass
class Rated:
    person: str
    rating: float
    starts: int
    pool: str
    scores: list[Score] = field(default_factory=list)

    @property
    def provisional(self) -> bool:
        return self.starts < CONFIRMED_FROM


def normal_scores(places: list[int]) -> list[float]:
    """How far up its field each place is, in standard deviations of a normal field: the winner of twenty
    about 1.96, the middle 0. Tied places share the average of the positions they hold."""
    n = len(places)
    order = sorted(range(n), key=lambda i: places[i])
    z = [0.0] * n
    first = 0
    while first < n:
        last = first
        while last + 1 < n and places[order[last + 1]] == places[order[first]]:
            last += 1
        shared = statistics.fmean(_NORMAL.inv_cdf((n - position - 0.5) / n) for position in range(first, last + 1))
        for position in range(first, last + 1):
            z[order[position]] = shared
        first = last + 1
    return z


def _fields(races: list[Race]) -> list[list[str]]:
    """Each race's finishers by key; somebody unnamed -- or named twice in one race -- is a person of that row."""
    fields = []
    for race in races:
        seen: set[str] = set()
        ids = []
        for row, finisher in enumerate(race.finishers):
            if finisher.person is None or finisher.person in seen:
                ids.append(f"{_UNNAMED}{race.key}:{row}")
            else:
                seen.add(finisher.person)
                ids.append(finisher.person)
        fields.append(ids)
    return fields


def _pools(fields: list[list[str]]) -> dict[str, str]:
    """Each person's pool -- the people linked to them by races ridden together -- named by its first named
    member, so that the name stays while the pool does."""
    parent: dict[str, str] = {}

    def find(person: str) -> str:
        root = person
        while parent[root] != root:
            root = parent[root]
        while parent[person] != root:
            parent[person], person = root, parent[person]
        return root

    for ids in fields:
        for person in ids:
            parent.setdefault(person, person)
        for person in ids[1:]:
            parent[find(person)] = find(ids[0])
    members: dict[str, list[str]] = defaultdict(list)
    for person in parent:
        members[find(person)].append(person)
    names = {}
    for people in members.values():
        named = sorted(p for p in people if not p.startswith(_UNNAMED)) or sorted(people)
        for person in people:
            names[person] = named[0]
    return names


def _race_scores(ids: list[str], places: list[int], rating: dict[str, float], starts: Counter) -> list[float]:
    z = normal_scores(places)
    known = [k for k, person in enumerate(ids) if starts[person] >= CONFIRMED_FROM]
    if len(known) >= KNOWN_FROM:
        # The IOF's RP = MP + SP * (MT - RT) / ST, the place's normal score standing for the time: the result is
        # read against where the people known from elsewhere stood in this very race.
        levels = [rating[ids[k]] for k in known]
        level, spread = statistics.fmean(levels), max(statistics.pstdev(levels), LEAST_SPREAD)
        known_z = [z[k] for k in known]
        mean_z, spread_z = statistics.fmean(known_z), max(statistics.pstdev(known_z), LEAST_Z_SPREAD)
        return [level + spread * (zi - mean_z) / spread_z for zi in z]
    levels = [rating[person] for person in ids]
    level, spread = statistics.fmean(levels), max(statistics.pstdev(levels), LEAST_SPREAD)
    return [level + spread * zi for zi in z]


def rate(races: list[Race], today: datetime.date, half_life: dict[str, float] | None = None) -> dict[str, Rated]:
    """Every named finisher's rating, as of ``today``; ``half_life`` gives a person's months for a result to
    weigh half as much (a child grows faster), ``DEFAULT_HALF_LIFE_MONTHS`` for anybody it leaves out."""
    half_life = half_life or {}
    races = sorted(races, key=lambda race: (race.day, race.key))
    fields = _fields(races)
    starts = Counter(person for ids in fields for person in ids)
    pool = _pools(fields)
    rating = dict.fromkeys(pool, AVERAGE)
    got: dict[str, list[tuple[Race, int, int, float]]] = {}
    for _round in range(ROUNDS):
        got = defaultdict(list)
        for race, ids in zip(races, fields, strict=True):
            places = [finisher.place for finisher in race.finishers]
            for person, place, score in zip(ids, places, _race_scores(ids, places, rating, starts), strict=True):
                got[person].append((race, place, len(ids), score))
        new = {}
        for person, results in got.items():
            months = half_life.get(person, DEFAULT_HALF_LIFE_MONTHS)
            total, weight = PRIOR_WEIGHT * AVERAGE, PRIOR_WEIGHT
            for race, _place, _field, score in results:
                w = 0.5 ** (max((today - race.day).days, 0) / DAYS_PER_MONTH / months)
                distance = abs(score - rating[person])
                if distance > OUTLIER:
                    w *= OUTLIER / distance
                total += w * score
                weight += w
            new[person] = total / weight
        by_pool: dict[str, list[str]] = defaultdict(list)
        for person in new:
            by_pool[pool[person]].append(person)
        for people in by_pool.values():
            values = [new[person] for person in people]
            mean, spread = statistics.fmean(values), statistics.pstdev(values)
            for person in people:
                rating[person] = AVERAGE + SPREAD * (new[person] - mean) / spread if spread else AVERAGE
    return {
        person: Rated(
            person=person,
            rating=rating[person],
            starts=starts[person],
            pool=pool[person],
            scores=[Score(race.key, place, size, score) for race, place, size, score in got[person]],
        )
        for person in starts
        if not person.startswith(_UNNAMED)
    }
