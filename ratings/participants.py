"""The participants' rating as the pages and the API give it (issue #436): each rating group's people with their
ratings, a list by sex, age group and place, one person's card, and a member's own.

Everything is worked out from the protocols at once and kept until a protocol, a start list, an event, a section or
the rating's data changes -- or an hour passes, which is how an account deleted since leaves the lists.
"""

from __future__ import annotations

import datetime
import hashlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import cast

from django.core.cache import cache
from django.db.models import Count, Max
from django.utils import timezone

from accounts.models import User
from calendar_app.models import Competition
from event_photos.models import IssuedBib
from locations.models import Level, Location
from protocols.models import ProtocolSection
from ratings import results, strength
from ratings.models import AgeGroup, RatingGroup

KEPT_SECONDS = 60 * 60
KEPT_AS = "ratings:participants"
#: The lists show whoever raced within this many days; an older person keeps their card
SHOWN_FOR_DAYS = 730
SEXES = (User.Gender.MALE, User.Gender.FEMALE)


@dataclass
class Entry:
    """A person in one rating group: their rating and what it was made of."""

    person: str
    rating: float
    starts: int
    provisional: bool
    pool: str
    last_day: datetime.date
    last_competition_id: int
    places: frozenset[str]
    races: list[tuple[strength.Score, results.RaceMeta]] = field(default_factory=list)

    @property
    def points(self) -> int:
        return round(self.rating)


@dataclass
class Snapshot:
    today: datetime.date
    boards: dict[int, dict[str, Entry]]
    people: dict[str, results.Person]


def age_of(person: results.Person, today: datetime.date) -> int | None:
    """The age a race's categories count: the year less the year of birth."""
    return today.year - person.birth_year if person.birth_year else None


def age_group_of(person: results.Person, today: datetime.date, groups: list[AgeGroup]) -> AgeGroup | None:
    age = age_of(person, today)
    return next((group for group in groups if group.holds(age)), None) if age is not None else None


def compute(today: datetime.date) -> Snapshot:
    rated, people = results.collect(today)
    ages = list(AgeGroup.objects.all())
    half_life = {}
    for key, person in people.items():
        group = age_group_of(person, today, ages)
        if group is not None:
            half_life[key] = float(group.half_life_months)
    races: dict[int, list[strength.Race]] = defaultdict(list)
    metas = {}
    for item in rated:
        races[item.group_id].append(item.race)
        metas[item.race.key] = item.meta
    boards: dict[int, dict[str, Entry]] = {}
    for group_id, group_races in races.items():
        board = {}
        for key, rated_person in strength.rate(group_races, today, half_life).items():
            ridden = sorted(((score, metas[score.race]) for score in rated_person.scores), key=lambda x: x[1].day)
            last = ridden[-1][1]
            board[key] = Entry(
                person=key,
                rating=rated_person.rating,
                starts=rated_person.starts,
                provisional=rated_person.provisional,
                pool=rated_person.pool,
                last_day=last.day,
                last_competition_id=last.competition_id,
                places=frozenset(meta.place_path for _score, meta in ridden if meta.place_path),
                races=ridden,
            )
        boards[group_id] = board
    return Snapshot(today, boards, people)


def _stamp(today: datetime.date) -> str:
    """What the rating is made of, in a word: it changes when any of it does. Only the events it reads are looked at,
    by their protocols -- which an event hidden, deleted or rejected takes away without telling its own time of
    change; a live protocol sent every few seconds of a race, or a bib given for a race to come, is none of it."""
    protocols = results.counted(today)
    events = protocols.values("competition_id")
    parts = [
        list(protocols.order_by("pk").values_list("pk", "last_updated")),
        IssuedBib.objects.filter(competition_id__in=events).aggregate(n=Count("pk"), last=Max("updated_at")),
        Competition.objects.filter(pk__in=events).aggregate(n=Count("pk"), last=Max("updated_at")),
        ProtocolSection.objects.filter(competition_id__in=events).aggregate(n=Count("pk"), last=Max("updated_at")),
        RatingGroup.objects.aggregate(n=Count("pk"), last=Max("updated_at")),
        AgeGroup.objects.aggregate(n=Count("pk"), last=Max("updated_at")),
    ]
    return hashlib.sha256(repr(parts).encode()).hexdigest()[:16]


def snapshot() -> Snapshot:
    """The rating as it stands: kept under one key beside the stamp of what it was made of, so that one copy sits in
    memory however often it is worked out again."""
    today = timezone.localdate()
    stamp = f"{today}:{_stamp(today)}"
    kept = cache.get(KEPT_AS)
    if kept is None or kept[0] != stamp:
        kept = (stamp, compute(today))
        cache.set(KEPT_AS, kept, KEPT_SECONDS)
    return cast(Snapshot, kept[1])


@dataclass(frozen=True)
class Row:
    position: int
    entry: Entry
    person: results.Person


@dataclass
class Listing:
    group: RatingGroup | None
    sex: str
    age_group: AgeGroup | None
    place: Location | list[Location] | None
    pool: str | None
    rows: list[Row]
    #: The other pools the same filter reaches -- people who never raced with these -- as (pool, people)
    other_pools: list[tuple[str, int]]


def groups_with_people(snap: Snapshot) -> list[RatingGroup]:
    return [group for group in RatingGroup.objects.prefetch_related("disciplines") if snap.boards.get(group.pk)]


def _shown(snap: Snapshot, board: dict[str, Entry]) -> list[Entry]:
    since = snap.today - datetime.timedelta(days=SHOWN_FOR_DAYS)
    return [entry for entry in board.values() if entry.last_day >= since]


def listing(
    snap: Snapshot,
    group: RatingGroup | None,
    sex: str,
    age_group: AgeGroup | None = None,
    place: Location | list[Location] | None = None,
    pool: str | None = None,
    *,
    ages: list[AgeGroup] | None = None,
) -> Listing:
    """A group's list for one sex, an age group (or every age), a place or any of several (or anywhere) and one pool:
    the biggest the filter reaches unless ``pool`` names another; the strongest first. ``ages``: the age groups,
    when read already."""
    within = [place.path] if isinstance(place, Location) else [chosen.path for chosen in place or ()]
    board = snap.boards.get(group.pk, {}) if group is not None else {}
    if ages is None:
        ages = list(AgeGroup.objects.all()) if age_group is not None else []
    chosen = []
    for entry in _shown(snap, board):
        person = snap.people[entry.person]
        if person.sex != sex:
            continue
        if age_group is not None:
            held = age_group_of(person, snap.today, ages)
            if held is None or held.pk != age_group.pk:
                continue
        if within and not any(path.startswith(start) for path in entry.places for start in within):
            continue
        chosen.append(entry)
    pools = Counter(entry.pool for entry in chosen)
    if pool not in pools:
        pool = min(pools, key=lambda p: (-pools[p], p)) if pools else None
    ordered = sorted(
        (entry for entry in chosen if entry.pool == pool),
        key=lambda entry: (-entry.rating, snap.people[entry.person].name),
    )
    rows = [Row(position, entry, snap.people[entry.person]) for position, entry in enumerate(ordered, start=1)]
    others = sorted(((p, n) for p, n in pools.items() if p != pool), key=lambda item: (-item[1], item[0]))
    return Listing(group, sex, age_group, place, pool, rows, others)


def places_of(snap: Snapshot, group: RatingGroup | None) -> list[Location]:
    """The countries, regions and cities the group's races were run in, in the tree's order."""
    if group is None:
        return []
    step = Location.steplen
    paths = set()
    for entry in snap.boards.get(group.pk, {}).values():
        for path in entry.places:
            for depth in range(Level.COUNTRY, Level.VENUE):
                if len(path) >= step * depth:
                    paths.add(path[: step * depth])
    return list(Location.objects.filter(path__in=paths, is_deleted=False).order_by("path"))


@dataclass
class Standing:
    """A person in one rating group, as their card shows it."""

    group: RatingGroup
    entry: Entry
    overall: tuple[int, int] | None
    age_group: AgeGroup | None
    in_age_group: tuple[int, int] | None


def standings_of(snap: Snapshot, keys: list[str]) -> dict[str, list[Standing]]:
    """Every rating group each person is in, with their places in their sex's list overall and in their age group --
    each list made once for them all: a coach answers for hundreds."""
    ages = list(AgeGroup.objects.all())
    groups = list(RatingGroup.objects.all())
    made: dict[tuple, tuple[dict[str, int], int]] = {}

    def place_in(group, person, entry, age_group=None):
        wanted = (group.pk, person.sex, age_group.pk if age_group else None, entry.pool)
        if wanted not in made:
            found = listing(snap, group, person.sex, age_group, None, entry.pool, ages=ages)
            made[wanted] = ({row.entry.person: row.position for row in found.rows}, len(found.rows))
        positions, total = made[wanted]
        return (positions[entry.person], total) if entry.person in positions else None

    standing: dict[str, list[Standing]] = {}
    for key in keys:
        person = snap.people.get(key)
        age_group = age_group_of(person, snap.today, ages) if person is not None else None
        standing[key] = [
            Standing(
                group=group,
                entry=entry,
                overall=place_in(group, person, entry),
                age_group=age_group,
                in_age_group=place_in(group, person, entry, age_group) if age_group else None,
            )
            for group in groups
            if person is not None and (entry := snap.boards.get(group.pk, {}).get(key)) is not None
        ]
    return standing


def standings(snap: Snapshot, key: str) -> list[Standing]:
    """Every rating group a person is in, with their places in their sex's list overall and in their age group."""
    return standings_of(snap, [key])[key]


def of_member(snap: Snapshot, user) -> list[results.Person]:
    """The member and the people they answer for -- those without an account they added, and entries they made in
    another name -- the member first."""
    own = [person for person in snap.people.values() if person.owner_id == user.pk]
    return sorted(own, key=lambda person: (person.key != f"u{user.pk}", person.name))
