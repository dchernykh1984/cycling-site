"""Ratings (issue #436), as the site's pages give them: a member rates an event they took part in, or
refuses to, once; nothing keeps who wrote a review.

The answers follow the review form (``ratings.form``): a score by question key -- ``overall`` from 1 to 5,
required -- and the text ones, ``comment``.
"""

import datetime
from http import HTTPStatus

from django.db import IntegrityError
from django.shortcuts import get_object_or_404
from django.utils import translation
from ninja import Router, Schema, Status
from ninja.errors import HttpError
from pydantic import Field

from accounts import roles
from api.auth import OptionalApiTokenAuth, member_auth
from api.schemas import LocalizedStr, localize_field
from assistant import llm
from calendar_app.models import Competition
from calendar_app.visibility import can_manage_or_own, can_open, listed_for
from locations.models import deepest_chosen
from ratings import digest, form, participants, rules, scores
from ratings.config import ConfigRefusedError, replace_config
from ratings.models import OLDEST_AGE, AgeGroup, RatingGroup

router = Router(tags=["ratings"])


class PendingOut(Schema):
    competition_id: int
    title: str
    last_day: datetime.date


class ReviewIn(Schema):
    answers: dict[str, int | str]  # by question key: "overall" (1-5), "comment"


@router.get(
    "/pending",
    response=list[PendingOut],
    auth=member_auth,
    summary="The events I, or people without an account I added, took part in and I may rate",
)
def pending(request):
    return [PendingOut(competition_id=c.pk, title=c.title, last_day=c.last_day) for c in rules.reviewable(request.auth)]


@router.post(
    "/events/{competition_id}/review",
    response={HTTPStatus.NO_CONTENT: None},
    auth=member_auth,
    summary="Rate an event I took part in; nothing keeps that the review is mine",
)
def review(request, competition_id: int, payload: ReviewIn):
    competition = get_object_or_404(Competition, pk=competition_id)
    answers, errors = form.clean(payload.answers)
    if errors:
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, "; ".join(f"{key}: {text}" for key, text in errors.items()))
    if not rules.answer(request.auth, competition, answers):
        raise HttpError(HTTPStatus.CONFLICT, "You may not rate this event, or you have answered already")
    return Status(HTTPStatus.NO_CONTENT, None)


@router.post(
    "/events/{competition_id}/decline",
    response={HTTPStatus.NO_CONTENT: None},
    auth=member_auth,
    summary="Refuse to rate an event I took part in; final, as a review is",
)
def decline(request, competition_id: int):
    competition = get_object_or_404(Competition, pk=competition_id)
    if not rules.answer(request.auth, competition):
        raise HttpError(HTTPStatus.CONFLICT, "You may not rate this event, or you have answered already")
    return Status(HTTPStatus.NO_CONTENT, None)


class OwnDigestOut(Schema):
    competition_id: int
    title: str
    last_day: datetime.date
    reviews: int
    digest_reviews: int | None  # how many reviews the digest in the language was written from; None: not written


@router.get(
    "/mine",
    response=list[OwnDigestOut],
    auth=member_auth,
    summary="The events I posted with reviews enough for a digest, the latest first",
)
def mine(request, language: str = ""):
    """``language`` -- ru, kk or en -- picks the titles and the digest; the request's otherwise."""
    with translation.override(language or translation.get_language()):
        return [
            OwnDigestOut(
                competition_id=row["competition"].pk,
                title=row["competition"].title,
                last_day=row["competition"].last_day,
                reviews=row["reviews"],
                digest_reviews=row["written"],
            )
            for row in digest.of_author(request.auth)
        ]


class OrganizerOut(Schema):
    user_id: int
    name: str
    average: float  # of the overall scores, from 1 to 5
    reviews: int
    events: int


@router.get(
    "/organizers", response=list[OrganizerOut], auth=None, summary="The organizers rated by their events' participants"
)
def organizers(request):
    """The best first; an organizer shows from ``ratings.scores.PUBLIC_FROM`` scores."""
    return [
        OrganizerOut(
            user_id=row["organizer"].pk,
            name=row["organizer"].public_display_name,
            average=round(row["average"], 2),
            reviews=row["reviews"],
            events=row["events"],
        )
        for row in scores.organizers()
    ]


class SummaryOut(Schema):
    reviews: int
    average: float | None  # from digest.DIGEST_FROM reviews up, as the spread and the digest
    spread: dict[int, int] | None  # score -> how many gave it
    digest: str | None
    digest_reviews: int | None  # how many reviews the digest was written from


def _edited(request, competition_id: int):
    competition = get_object_or_404(Competition, pk=competition_id, is_deleted=False)
    if can_manage_or_own(request.auth, competition):  # its author, even of one hidden from them
        return competition
    if not can_open(request.auth, competition):
        raise HttpError(HTTPStatus.NOT_FOUND, "Not Found")
    raise HttpError(HTTPStatus.FORBIDDEN, "Only the people who edit the event see what its participants think")


def _summary_out(competition) -> SummaryOut:
    figures = digest.figures(competition)
    kept = digest.kept(competition) if figures["shown"] else None
    return SummaryOut(
        reviews=figures["reviews"],
        average=round(figures["average"], 2) if figures["shown"] else None,
        spread=dict(figures["spread"]) if figures["shown"] else None,
        digest=kept.text if kept else None,
        digest_reviews=kept.reviews if kept else None,
    )


@router.get(
    "/events/{competition_id}/summary",
    response=SummaryOut,
    auth=member_auth,
    summary="What the participants think of an event (who edits it)",
)
def summary(request, competition_id: int, language: str = ""):
    """``language`` -- ru, kk or en -- picks the digest's language; the request's otherwise."""
    competition = _edited(request, competition_id)
    with translation.override(language or translation.get_language()):
        return _summary_out(competition)


@router.post(
    "/events/{competition_id}/summary",
    response=SummaryOut,
    auth=member_auth,
    summary="Write the digest of an event's reviews, again once more came (who edits it)",
)
def write_summary(request, competition_id: int, language: str = ""):
    competition = _edited(request, competition_id)
    with translation.override(language or translation.get_language()):
        try:
            digest.write(competition)
        except ValueError:
            raise HttpError(HTTPStatus.CONFLICT, "Too few reviews for a digest") from None
        except llm.UnavailableError:
            raise HttpError(
                HTTPStatus.SERVICE_UNAVAILABLE, "The language model did not answer; try again later"
            ) from None
        return _summary_out(competition)


# The participants' rating (issue #436): its lists, a person's card, a member's own, and its data for the admins.


class PoolOut(Schema):
    pool: str
    people: int


class ParticipantRowOut(Schema):
    position: int
    key: str
    name: str
    rating: int
    provisional: bool
    starts: int
    last_day: datetime.date
    # null for an event the reader may not see, as a card's (specs/716-invite-only-virtual-rides, FR-008)
    last_competition_id: int | None


class RatingGroupOut(Schema):
    id: int
    name: LocalizedStr


class AgeGroupOut(Schema):
    id: int
    name: LocalizedStr
    age_from: int | None
    age_to: int | None


class RatingPlaceOut(Schema):
    id: int
    name: LocalizedStr
    #: 1 a country, 2 a region, 3 a city
    depth: int


class ParticipantsOut(Schema):
    group_id: int | None
    sex: str
    age_group_id: int | None
    place_id: int | None
    #: The places ``location`` named that count: the deepest of them
    location_ids: list[int]
    pool: str | None
    #: The pools the same filter reaches besides this one: people who never raced with these
    other_pools: list[PoolOut]
    rows: list[ParticipantRowOut]
    #: What a list may be asked by, as the page's filters offer it: the groups somebody is in, the age groups, and
    #: the places this group's races were run in
    groups: list[RatingGroupOut]
    age_groups: list[AgeGroupOut]
    places: list[RatingPlaceOut]


class RaceOut(Schema):
    # null for an event the reader may not see: an invite-only one counts, named to whom it is open
    # (specs/716-invite-only-virtual-rides, FR-008)
    competition_id: int | None
    day: datetime.date
    place: int
    field: int
    score: int


class StandingOut(Schema):
    group_id: int
    group: LocalizedStr
    rating: int
    provisional: bool
    starts: int
    overall_place: int | None
    overall_of: int | None
    age_group_id: int | None
    age_group_place: int | None
    age_group_of: int | None
    races: list[RaceOut]


class PersonOut(Schema):
    key: str
    name: str
    standings: list[StandingOut]
    #: The account an entry in another name was made under: the admins see it, as on the person's card
    entered_by_user_id: int | None = None


class RatingGroupIO(Schema):
    id: int | None = None
    name: LocalizedStr
    discipline_ids: list[int] = Field(default_factory=list)
    event_type_ids: list[int] = Field(default_factory=list)


class AgeGroupIO(Schema):
    id: int | None = None
    name: LocalizedStr
    age_from: int | None = Field(default=None, ge=0, le=OLDEST_AGE)
    age_to: int | None = Field(default=None, ge=0, le=OLDEST_AGE)
    half_life_months: int = 12


class RatingConfigIO(Schema):
    groups: list[RatingGroupIO]
    age_groups: list[AgeGroupIO]


@router.get(
    "/participants",
    response=ParticipantsOut,
    auth=OptionalApiTokenAuth(),
    summary="The participants' rating: one group's list for a sex, an age group and a place, the strongest first",
)
def participants_list(
    request,
    group: int | None = None,
    sex: str | None = None,
    age: int | None = None,
    place: int | None = None,
    location: str = "",
    pool: str | None = None,
):
    """Without a group -- or with one nobody is in -- the group with the most people, as the page opens; without a
    sex, the caller's own, else the one with more people; an age group or a place the answer does not offer is left
    out; ``pool`` opens another of the pools the filter reaches (``other_pools``). ``location`` takes places as the
    page's own filter does: ids of any level joined by commas, the deepest of them counting; it wins over ``place``."""
    snap = participants.snapshot()
    groups = participants.groups_with_people(snap)
    chosen = next((g for g in groups if g.pk == group), None)
    if chosen is None and groups:
        chosen = max(groups, key=lambda g: (len(snap.boards[g.pk]), -g.order, -g.pk))
    if sex not in participants.SEXES:
        user = request.auth
        board = snap.boards.get(chosen.pk, {}) if chosen is not None else {}
        counts = {s: sum(1 for key in board if snap.people[key].sex == s) for s in participants.SEXES}
        own = getattr(user, "gender", "") if getattr(user, "is_authenticated", False) else ""
        sex = own if own in participants.SEXES else max(participants.SEXES, key=lambda s: counts[s])
    ages = list(AgeGroup.objects.all())
    age_group = next((a for a in ages if a.pk == age), None)
    places = participants.places_of(snap, chosen)
    location_of_place = next((p for p in places if p.pk == place), None)
    ticked = deepest_chosen({int(part) for part in location.split(",") if part.isdecimal()})
    found = participants.listing(snap, chosen, sex, age_group, ticked or location_of_place, pool, ages=ages)
    seen = _seen({row.entry.last_competition_id for row in found.rows}, request.auth)
    return ParticipantsOut(
        groups=[RatingGroupOut(id=g.pk, name=localize_field(g, "name")) for g in groups],
        age_groups=[
            AgeGroupOut(id=a.pk, name=localize_field(a, "name"), age_from=a.age_from, age_to=a.age_to) for a in ages
        ],
        places=[RatingPlaceOut(id=p.pk, name=localize_field(p, "name"), depth=p.depth) for p in places],
        group_id=chosen.pk if chosen else None,
        sex=sex,
        age_group_id=age_group.pk if age_group else None,
        place_id=location_of_place.pk if location_of_place and not ticked else None,
        location_ids=sorted(p.pk for p in ticked),
        pool=found.pool,
        other_pools=[PoolOut(pool=p, people=n) for p, n in found.other_pools],
        rows=[
            ParticipantRowOut(
                position=row.position,
                key=row.person.key,
                name=row.person.name,
                rating=round(row.entry.rating),
                provisional=row.entry.provisional,
                starts=row.entry.starts,
                last_day=row.entry.last_day,
                last_competition_id=row.entry.last_competition_id if row.entry.last_competition_id in seen else None,
            )
            for row in found.rows
        ],
    )


def _seen(events: set[int], user) -> set[int]:
    """Of ``events``, the ones the reader may see in a listing (listed_for), in one query: an invite-only event counts
    in the rating, its id the people's it is open to (specs/716-invite-only-virtual-rides, FR-008)."""
    return set(listed_for(Competition.objects.filter(pk__in=events), user).values_list("pk", flat=True))


def _raced(standings: list) -> set[int]:
    return {meta.competition_id for standing in standings for _score, meta in standing.entry.races}


def _person_out(person, found: list, seen: set[int]) -> PersonOut:
    standings = []
    for standing in found:
        entry = standing.entry
        standings.append(
            StandingOut(
                group_id=standing.group.pk,
                group=localize_field(standing.group, "name"),
                rating=round(entry.rating),
                provisional=entry.provisional,
                starts=entry.starts,
                overall_place=standing.overall[0] if standing.overall else None,
                overall_of=standing.overall[1] if standing.overall else None,
                age_group_id=standing.age_group.pk if standing.age_group else None,
                age_group_place=standing.in_age_group[0] if standing.in_age_group else None,
                age_group_of=standing.in_age_group[1] if standing.in_age_group else None,
                races=[
                    RaceOut(
                        competition_id=meta.competition_id if meta.competition_id in seen else None,
                        day=meta.day,
                        place=score.place,
                        field=score.field,
                        score=round(score.score),
                    )
                    for score, meta in entry.races
                ],
            )
        )
    return PersonOut(key=person.key, name=person.name, standings=standings)


@router.get(
    "/participants/mine",
    response=list[PersonOut],
    auth=member_auth,
    summary="My places in the participants' rating, and those of the people I answer for",
)
def participants_mine(request):
    snap = participants.snapshot()
    people = participants.of_member(snap, request.auth)
    found = participants.standings_of(snap, [person.key for person in people])
    seen = _seen(_raced([standing for person in people for standing in found[person.key]]), request.auth)
    return [_person_out(person, found[person.key], seen) for person in people if found[person.key]]


@router.get(
    "/participants/{key}",
    response=PersonOut,
    auth=OptionalApiTokenAuth(),
    summary="A person's card in the participants' rating: each group, their places, the races it was made of",
)
def participant(request, key: str):
    snap = participants.snapshot()
    found = participants.standings(snap, key)
    if not found:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found")
    person = snap.people[key]
    out = _person_out(person, found, _seen(_raced(found), request.auth))
    if person.flagged and roles.at_least(request.auth, roles.MANAGE_RATINGS):
        out.entered_by_user_id = person.owner_id
    return out


def _config() -> RatingConfigIO:
    return RatingConfigIO(
        groups=[
            RatingGroupIO(
                id=group.pk,
                name=localize_field(group, "name"),
                discipline_ids=sorted(group.disciplines.values_list("pk", flat=True)),
                event_type_ids=sorted(group.event_types.values_list("pk", flat=True)),
            )
            for group in RatingGroup.objects.all()
        ],
        age_groups=[
            AgeGroupIO(
                id=age.pk,
                name=localize_field(age, "name"),
                age_from=age.age_from,
                age_to=age.age_to,
                half_life_months=age.half_life_months,
            )
            for age in AgeGroup.objects.all()
        ],
    )


def _admin(request):
    if not roles.at_least(request.auth, roles.MANAGE_RATINGS):
        raise HttpError(HTTPStatus.FORBIDDEN, "Only admins keep the participants' rating's data")


@router.get(
    "/config",
    response=RatingConfigIO,
    auth=member_auth,
    summary="The participants' rating's groups of disciplines and its age groups (admins)",
)
def rating_config(request):
    _admin(request)
    return _config()


@router.put(
    "/config",
    response=RatingConfigIO,
    auth=member_auth,
    summary="Replace the participants' rating's groups and age groups, in their order (admins)",
)
def put_rating_config(request, payload: RatingConfigIO):
    """A group or an age group given with its id keeps it; one left out is deleted. Every discipline and kind of
    event rates in one group at most; the age groups cover every age once, the youngest first (422 otherwise)."""
    _admin(request)
    try:
        replace_config(payload.dict())
    except ConfigRefusedError as exc:
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, str(exc)) from None
    except IntegrityError:
        # a discipline or a kind of event deleted between the check and the write: nothing was changed
        raise HttpError(
            HTTPStatus.UNPROCESSABLE_ENTITY,
            "A discipline or a kind of event was deleted meanwhile: read them and send the data again",
        ) from None
    return _config()
