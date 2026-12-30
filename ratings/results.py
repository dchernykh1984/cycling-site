"""The results the participants' rating reads (issue #436, `specs/436-ratings/spec.md`).

Only what the site draws itself and can tie to its own entries counts (the maintainer, 2026-12-12): a protocol's
structured document, never an HTML file; final, not live; not a cup's standings, which add up races already
counted; of an approved event that is neither deleted nor hidden -- an invite-only one counts. A row is a person's
only through its bib, the one a start list gave their entry (``IssuedBib``): somebody it cannot tie holds a place in
the field and gets no rating, and a DNF, a DNS or a DSQ counts for nothing; so does a virtual race's row ridden in
demo mode, its power set by hand, the others moving up (the maintainer, 2026-12-18).

Which rating a result goes to is data (``RatingGroup``): a kind of event that rates on its own -- a virtual race --
first; then the event's disciplines, when they all rate in one group; then the discipline the organizer chose for
the protocol's section. A section that none of these settles is not rated.
"""

from __future__ import annotations

import datetime
import hashlib
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from django.db.models import prefetch_related_objects

from calendar_app.models import Competition
from event_photos.index import normalize_bib
from event_photos.models import IssuedBib
from protocols.models import Protocol, ProtocolSection
from protocols.sections import FIRST
from ratings import strength
from ratings.models import RatingGroup
from trainer.models import RODE_DEMO, GroupRideMember

#: The generator of a cup's standings: its protocols add up races the rating reads already
CUP_GENERATOR = "CupProtocolGenerator"
#: A row's status for somebody who did not finish, did not start or was disqualified: no place in the order
NOT_FINISHED = frozenset({"dnf", "dns", "dsq"})
#: The kind of section whose rows are a race's order; a ladder's heats are not one
TABLE = "table"
#: Roles of a protocol's columns the rating reads (protocols/schema)
NAME, BIB, PLACE = "name", "bib", "place"

_LEADING_NUMBER = re.compile(r"^\s*(\d+)")


@dataclass(frozen=True)
class Person:
    """Somebody the rating names: an account (``u12``), a person without an account (``v5``), or an entry an account
    made in another name (``u12-<digest of the name>``, ``flagged``) -- a parent entering a child, say."""

    key: str
    last_name: str
    first_name: str
    sex: str
    birth_year: int | None
    #: The account the person is, whose person without an account they are, or that entered them
    owner_id: int | None
    flagged: bool = False

    @property
    def name(self) -> str:
        return f"{self.last_name} {self.first_name}".strip()


@dataclass(frozen=True)
class RaceMeta:
    """Where a race was run: its event, its day, and the path of its venue in the place tree."""

    competition_id: int
    day: datetime.date
    place_path: str


@dataclass(frozen=True)
class Rated:
    """The races of one rating group."""

    group_id: int
    race: strength.Race
    meta: RaceMeta


def _name_key(last_name: str, first_name: str) -> str:
    return " ".join(sorted(f"{last_name} {first_name}".casefold().replace("\u0451", "\u0435").split()))


# The letters of the site's Cyrillic languages in Latin -- the Russian alphabet, then the letters it lacks --, to
# tell a name typed in one script from the same name typed in the other; "-" stands for a sign that has no letter.
_TO_LATIN = dict(
    zip(
        map(chr, range(0x430, 0x450)),
        "a b v g d e zh z i i k l m n o p r s t u f h ts ch sh sch - y - e yu ya".split(),
        strict=True,
    )
)
_TO_LATIN.update(
    {
        chr(code): latin
        for code, latin in (
            (0x451, "e"),
            (0x4D9, "a"),
            (0x493, "g"),
            (0x49B, "k"),
            (0x4A3, "n"),
            (0x4E9, "o"),
            (0x4B1, "u"),
            (0x4AF, "u"),
            (0x4BB, "h"),
            (0x456, "i"),
        )
    }
)
#: The laps of an entry whose category tells none, when a table's other categories ride different numbers
UNKNOWN_LAPS = 0
#: First names that begin with this many same letters, once in one spelling, are taken for one name: Andrei, Andrew
NAME_PREFIX = 3


def _name_tokens(text: str) -> set[str]:
    """The words of a name in one Latin spelling, whatever its script, its case or the marks around it."""
    words = set()
    for word in unicodedata.normalize("NFKC", text or "").casefold().split():
        latin = re.sub(r"[^a-z]", "", "".join(_TO_LATIN.get(letter, letter) for letter in word))
        latin = re.sub(r"^y[eo]", "e", latin).replace("x", "ks").replace("kh", "h")
        latin = latin.replace("y", "i").replace("j", "i").replace("ii", "i")
        if len(latin) > 1:
            words.add(latin)
    return words


def _same_name(one: set[str], other: set[str]) -> bool:
    return any(a == b or (len(a) >= NAME_PREFIX and a[:NAME_PREFIX] == b[:NAME_PREFIX]) for a in one for b in other)


#: An entry born this many years from its account's holder may still be them: a year mistyped by one
YEAR_SLIP = 1


def _may_be_holder(registration, user) -> bool:
    """Whether an entry's sex and year of birth let it be its account's holder: a child entered under a parent's
    account -- another sex, another generation -- is somebody else whatever their names share."""
    if user.gender and registration.gender and user.gender != registration.gender:
        return False
    born, entered = user.birth_date, registration.birth_date
    return not (born and entered and abs(born.year - entered.year) > YEAR_SLIP)


def _ambiguous(entries: dict[int, dict[str, Any]]) -> set[int]:
    """The accounts with no name of their own whose entries name two different people: neither can be taken for
    the account's holder."""
    names: dict[int, list[set[str]]] = defaultdict(list)
    for by_bib in entries.values():
        for registration in by_bib.values():
            user = getattr(registration, "user", None)
            if user is None or registration.virtual_member_id or _name_tokens(f"{user.first_name} {user.last_name}"):
                continue
            if not _may_be_holder(registration, user):
                continue
            tokens = _name_tokens(registration.first_name)
            if tokens and not any(_same_name(tokens, seen) for seen in names[user.pk]):
                names[user.pk].append(tokens)
    return {user_id for user_id, seen in names.items() if len(seen) > 1}


def _person(registration, people: dict[str, Person], ambiguous: set[int]) -> str | None:
    """The key of the person an entry is, filling ``people``; None for an entry nobody can be named by -- its account
    or person deleted, or a relay team's."""
    if registration.is_rejected or registration.participant_names.strip():
        return None
    birth = registration.birth_date.year if registration.birth_date else None
    if registration.virtual_member_id:
        member = registration.virtual_member
        key = f"v{member.pk}"
        people.setdefault(
            key,
            Person(
                key,
                member.last_name,
                member.first_name,
                member.gender or registration.gender,
                member.birth_date.year if member.birth_date else birth,
                member.owner_id,
            ),
        )
        return key
    user = registration.user
    if user is None:
        return None
    # The account's holder entered themselves unless the entry is somebody else: another sex or generation, or a
    # first name that cannot be the holder's -- an account often has no name, half of one or another spelling of it,
    # and its name and surname are often swapped, so the entry's first name is looked for in either
    given = _name_tokens(f"{user.first_name} {user.last_name}")
    first = _name_tokens(registration.first_name)
    named = (not first or _same_name(given, first)) if given else user.pk not in ambiguous
    own = named and _may_be_holder(registration, user)
    if own:
        key = f"u{user.pk}"
        people.setdefault(
            key,
            Person(
                key,
                registration.last_name or user.last_name,
                registration.first_name or user.first_name,
                registration.gender or user.gender,
                birth or (user.birth_date.year if user.birth_date else None),
                user.pk,
            ),
        )
        return key
    entered = _name_key(registration.last_name, registration.first_name)
    key = f"u{user.pk}-{hashlib.sha256(entered.encode()).hexdigest()[:8]}"
    people.setdefault(
        key,
        Person(key, registration.last_name, registration.first_name, registration.gender, birth, user.pk, flagged=True),
    )
    return key


def _group_of(competition: Competition, section_discipline: int | None, by_type: dict, by_discipline: dict):
    types = [by_type[t.pk] for t in competition.event_types.all() if t.pk in by_type]
    if types:
        return min(types, key=lambda group: (group.order, group.pk)).pk
    disciplines = {d.pk for d in competition.disciplines.all()}
    # The organizer's choice for the section before what the event's disciplines tell together: one that rates
    # nowhere keeps the section out; one the event has since dropped decides nothing
    if section_discipline in disciplines:
        chosen = by_discipline.get(section_discipline)
        return chosen.pk if chosen is not None else None
    groups = {by_discipline[d].pk for d in disciplines if d in by_discipline}
    return groups.pop() if len(groups) == 1 else None


def _first_of(groups: list[RatingGroup], field: str) -> dict[int, RatingGroup]:
    """Each discipline's (or kind of event's) group: the first in the groups' order when an admin put it in two."""
    owner: dict[int, RatingGroup] = {}
    for group in groups:
        for item in getattr(group, field).all():
            owner.setdefault(item.pk, group)
    return owner


def _tables(document: dict) -> list[dict]:
    """The document's top tables that list people: each is a race (a ladder's heats are not)."""
    return [
        section
        for section in document.get("sections") or []
        if (section.get("type") or TABLE) == TABLE
        and section.get("rows")
        and any(column.get("role") == NAME for column in section.get("columns") or [])
    ]


def _text(cell) -> str:
    if isinstance(cell, dict):
        return str(cell.get("text") or "")
    return str(cell or "")


def _rows(table: dict) -> list[tuple[str, int | None]]:
    """Each finisher's bib and place as the protocol gives it (None when it gives none), in its order."""
    role = {column.get("role"): column.get("id") for column in table.get("columns") or [] if column.get("role")}
    rows = []
    for row in table["rows"]:
        if str(row.get("status") or "").strip().casefold() in NOT_FINISHED:
            continue
        cells = row.get("cells") or {}
        place = _LEADING_NUMBER.match(_text(cells.get(role.get(PLACE))))
        rows.append((_text(cells.get(role.get(BIB))), int(place.group(1)) if place else None))
    return rows


def _distances(key: str, rows: list[tuple[str, int | None]], registrations: dict) -> list[tuple[str, list]]:
    """One table's race -- or one per distance, when its entries' categories ride different numbers of laps -- as
    (key, [(bib, place)]). The protocol's places stand while the table is one race; split, a race's places are its
    own order: the entries whose category tells no laps are one more race together (``UNKNOWN_LAPS``), and a row
    without an entry, which nothing tells the distance of, has no race to hold a place in."""
    laps = {}
    for index, (bib, _place) in enumerate(rows):
        registration = registrations.get(normalize_bib(bib)) if bib else None
        if registration is not None:
            laps[index] = (registration.category.laps if registration.category_id else None) or UNKNOWN_LAPS
    distances = sorted(set(laps.values()))
    if len([d for d in distances if d != UNKNOWN_LAPS]) < 2:
        return [
            (key, [(bib, place if place is not None else position) for position, (bib, place) in enumerate(rows, 1)])
        ]
    return [
        (
            f"{key}l{distance}",
            [(rows[i][0], position) for position, i in enumerate(sorted(i for i in laps if laps[i] == distance), 1)],
        )
        for distance in distances
    ]


def counted(today: datetime.date):
    """The final protocol documents of the events the rating reads: approved, neither deleted nor hidden, begun."""
    return Protocol.objects.filter(
        document__isnull=False,
        is_live=False,
        competition__status=Competition.Status.APPROVED,
        competition__is_deleted=False,
        competition__is_hidden=False,
        competition__date_start__lte=today,
    )


def _protocols(today: datetime.date) -> dict[tuple[int, int], Protocol]:
    """The protocol each section of a counted event is read from: its absolute one, else its group one."""
    protocols = (
        counted(today)
        .select_related("competition", "competition__location")
        .prefetch_related("competition__disciplines", "competition__event_types")
        .order_by("competition_id", "section", "pk")
    )
    chosen: dict[tuple[int, int], Protocol] = {}
    for protocol in protocols:
        if ((protocol.document or {}).get("generator") or {}).get("name") == CUP_GENERATOR:
            continue
        key = (protocol.competition_id, protocol.section)
        if key not in chosen or protocol.protocol_type == Protocol.ProtocolType.ABSOLUTE:
            chosen[key] = protocol
    return chosen


def needs(competition: Competition) -> dict[str, bool | None] | None:
    """What the rating needs of a race and whether the race has it, for whoever may edit the event (the maintainer,
    2026-12-26): its entries' bibs from a start list, a final protocol the site draws a table of places from and, where
    its disciplines rate apart (None where they do not), a discipline for each section with one. None at all where the
    event counts for nothing whatever it has: no rating group takes it, its organizer gave every section a discipline
    that rates nowhere, or it is hidden, deleted or not approved."""
    if competition.status != Competition.Status.APPROVED or competition.is_deleted or competition.is_hidden:
        return None
    prefetch_related_objects([competition], "event_types", "disciplines")
    groups = list(RatingGroup.objects.prefetch_related("disciplines", "event_types"))
    by_type, by_discipline = _first_of(groups, "event_types"), _first_of(groups, "disciplines")
    rates_by_type = any(kind.pk in by_type for kind in competition.event_types.all())
    rates_in = {by_discipline[d.pk].pk for d in competition.disciplines.all() if d.pk in by_discipline}
    if not (rates_by_type or rates_in):
        return None
    named = dict(
        ProtocolSection.objects.filter(competition=competition, is_deleted=False).values_list("number", "discipline")
    )
    own = {d.pk for d in competition.disciplines.all()}
    chosen = {number: discipline for number, discipline in named.items() if discipline in own}
    drawn = {
        section
        for section, document in counted(competition.date_start)
        .filter(competition=competition)
        .values_list("section", "document")
        if (document.get("generator") or {}).get("name") != CUP_GENERATOR and _tables(document)
    }
    # shortcut: a table of places is taken for a race as it stands, its bibs and finishers not matched with the entries;
    # read the races themselves (_read) once an organizer is told "all it needs" of one the rating leaves out
    rated = {
        section
        for section in drawn | {FIRST, *named}
        if section not in chosen or _group_of(competition, chosen[section], by_type, by_discipline) is not None
    }
    if not rated:
        return None
    read = rated & drawn
    apart = not rates_by_type and len(rates_in) > 1
    return {
        "start_list": IssuedBib.objects.filter(competition=competition, state=IssuedBib.State.ACTIVE).exists(),
        "protocol": bool(read),
        # of the sections it is read from, else of all there are: a discipline is chosen ahead of the race too
        "disciplines": (read or rated) <= chosen.keys() if apart else None,
    }


def _entries(competitions: set[int]) -> dict[int, dict[str, Any]]:
    """Each event's entries by the bib its start list gave them."""
    entries: dict[int, dict[str, Any]] = defaultdict(dict)
    for issued in IssuedBib.objects.filter(
        competition_id__in=competitions, state=IssuedBib.State.ACTIVE
    ).select_related("registration__user", "registration__virtual_member", "registration__category"):
        entries[issued.competition_id][normalize_bib(issued.bib)] = issued.registration
    return entries


def _demo(entries: dict[int, dict[str, Any]]) -> set[int]:
    """The entries whose virtual race of an event was ridden in demo mode, its power set by hand: their rows count for
    nothing. The race's membership keeps the mark, where deleting the ride leaves it; a ride saved before the mark was
    kept tells it too; the entry has it once the membership is gone, with the rider's account or the race, and is asked
    only while none is left: a race held again counts as it was ridden anew (review).
    shortcut: a rider who never saved their ride still counts; a page that sent its crossings marked would close
    that."""
    members = GroupRideMember.objects.filter(group__competition_id__in=entries, registration__isnull=False)
    left = {entry.pk for of_event in entries.values() for entry in of_event.values() if entry.rode_demo}
    left -= set(members.filter(registration_id__in=left).values_list("registration_id", flat=True))
    return left.union(members.filter(RODE_DEMO).values_list("registration_id", flat=True))


def _without(
    rows: list[tuple[str, int | None]], registrations: dict, dropped: set[int]
) -> list[tuple[str, int | None]]:
    """The rows less those of the entries ``dropped``, the others moved up: a place is one more than the places kept
    ahead of it, ties kept -- a row the protocol gives no place counted by its position, as ``_distances`` counts it,
    or the rows after it tied with it (review)."""

    def entry(bib: str) -> int | None:
        registration = registrations.get(normalize_bib(bib)) if bib else None
        return registration.pk if registration is not None else None

    kept = [
        (bib, place if place is not None else at)
        for at, (bib, place) in enumerate(rows, 1)
        if entry(bib) not in dropped
    ]
    if len(kept) == len(rows):
        return rows
    places = [place for _bib, place in kept]
    return [(bib, 1 + sum(other < place for other in places)) for bib, place in kept]


def _read(
    protocol: Protocol,
    group_id: int,
    registrations: dict,
    people: dict[str, Person],
    ambiguous: set[int],
    demo: set[int],
) -> list[Rated]:
    competition = protocol.competition
    meta = RaceMeta(competition.pk, competition.date_start, competition.location.path if competition.location else "")
    rated = []
    for index, table in enumerate(_tables(protocol.document or {})):
        raced = _without(_rows(table), registrations, demo)  # a row ridden in demo mode, as if it never raced
        for race_key, rows in _distances(f"p{protocol.pk}t{index}", raced, registrations):
            finishers = []
            for bib, place in rows:
                registration = registrations.get(normalize_bib(bib)) if bib else None
                finishers.append(
                    strength.Finisher(_person(registration, people, ambiguous) if registration else None, place)
                )
            if finishers:
                rated.append(Rated(group_id, strength.Race(race_key, competition.date_start, tuple(finishers)), meta))
    return rated


def collect(today: datetime.date) -> tuple[list[Rated], dict[str, Person]]:
    """Every rated race, by rating group, and everybody the races name."""
    groups = list(RatingGroup.objects.prefetch_related("disciplines", "event_types"))
    by_type, by_discipline = _first_of(groups, "event_types"), _first_of(groups, "disciplines")
    chosen = _protocols(today)
    competitions = {competition_id for competition_id, _section in chosen}
    section_discipline = {
        (section.competition_id, section.number): section.discipline_id
        for section in ProtocolSection.objects.filter(
            competition_id__in=competitions, is_deleted=False, discipline__isnull=False
        )
    }
    entries = _entries(competitions)
    ambiguous = _ambiguous(entries)
    demo = _demo(entries)
    people: dict[str, Person] = {}
    rated: list[Rated] = []
    for (competition_id, section), protocol in chosen.items():
        group_id = _group_of(
            protocol.competition, section_discipline.get((competition_id, section)), by_type, by_discipline
        )
        registrations = entries.get(competition_id, {})
        if group_id is not None and registrations:
            rated += _read(protocol, group_id, registrations, people, ambiguous, demo)
    return rated, people
