from datetime import date, datetime, time
from decimal import Decimal
from http import HTTPStatus
from typing import Literal

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.urls import reverse
from django.utils import translation
from django.utils.cache import patch_cache_control
from ninja import Query, Router, Schema, Status
from ninja.errors import HttpError
from pydantic import Field

from accounts import roles
from api.auth import ApiTokenAuth, OptionalApiTokenAuth
from api.schemas import (
    MAX_SCHEDULE_ROWS,
    MAX_SCHEDULE_ROWS_SENT,
    ClockTime,
    LocalizedPreviewText,
    LocalizedScheduleText,
    LocalizedStr,
    LocalizedTitle,
    Point,
    Url,
    localize_field,
    refuse_nulls,
)
from calendar_app import changes, organizers, repeat
from calendar_app import files as event_files
from calendar_app import schedule as schedules
from calendar_app.feeds import build_calendar, calendar_response, site_base_url
from calendar_app.models import Competition, Discipline, EventType
from calendar_app.tracks import route_track
from calendar_app.visibility import (
    can_delete,
    can_manage_or_own,
    is_public,
    moves_over_event_ahead,
    public_events_q,
)
from cycling_site.richtext import MAX_RICH_TEXT_LENGTH, is_too_large
from locations.models import (
    Level,
    Location,
    LocationConflictError,
    LocationProposal,
    competition_location_block_reason,
    geography_above_is_approved,
    lock_competition_location,
)
from protocols import fpg
from ratings.results import needs as rating_needs
from trainer import discord

auth = ApiTokenAuth()
optional_auth = OptionalApiTokenAuth()
router = Router(tags=["competitions"])
_PENDING = LocationProposal.Status.PENDING_APPROVAL


# -- Schemas ---------------------------------------------------------------


class ScheduleRowIn(Schema):
    """One of the event's own schedule rows (#614). A row marked ``"source": "virtual_ride"`` -- a ride's start, sent
    back as it was read -- is passed over: a ride's start is the ride's, set on the virtual ride page."""

    time: ClockTime
    text: LocalizedScheduleText = LocalizedScheduleText()
    day: int = 1  # from 1 in the event's own rows (_own_schedule); a ride's may fall before its first day
    start: bool = False
    location_id: int | None = None
    point: Point | None = None
    source: Literal["event", "virtual_ride"] = "event"


class ScheduleRowOut(Schema):
    """A row of the event's schedule as its page shows it (#614): its own, ``"source": "event"``, or a start of a
    virtual ride it is held in, ``"source": "virtual_ride"`` -- with its ride, its category in a group race whose
    categories start apart, whether it is a time trial's last rider's, whether the ride is cancelled -- only read."""

    day: int
    time: str
    text: LocalizedStr
    start: bool
    source: str
    location_id: int | None = None
    point: Point | None = None
    ride_id: int | None = None
    category_id: int | None = None
    last_start: bool = False
    cancelled: bool = False


class CompetitionIn(Schema):
    title: LocalizedTitle
    description: LocalizedStr = LocalizedStr()
    # The line a chat shows under a pasted link; empty keeps the generated summary (#318).
    preview_text: LocalizedPreviewText = LocalizedPreviewText()
    event_type_ids: list[int] = []  # noqa: RUF012
    discipline_ids: list[int] = []  # noqa: RUF012
    location_id: int | None = None
    date_start: date
    date_end: date | None = None
    url_route: Url = ""
    url_announcement: Url = ""
    url_registration: Url = ""
    url_regulations: Url = ""
    url_results: Url = ""
    # First wherever events are listed; admins only.
    is_top: bool = False
    # The event's own schedule (#614); none when left out.
    schedule: list[ScheduleRowIn] = Field(default=[], max_length=MAX_SCHEDULE_ROWS_SENT)
    # its author's box against repeats by other members (issue #613, calendar_app.repeat)
    repeat_forbidden: bool = False


class CompetitionPatchIn(Schema):
    title: LocalizedTitle | None = None
    description: LocalizedStr | None = None
    preview_text: LocalizedPreviewText | None = None
    event_type_ids: list[int] | None = None
    discipline_ids: list[int] | None = None
    location_id: int | None = None
    date_start: date | None = None
    date_end: date | None = None
    url_route: Url | None = None
    url_announcement: Url | None = None
    url_registration: Url | None = None
    url_regulations: Url | None = None
    url_results: Url | None = None
    is_hidden: bool | None = None
    is_top: bool | None = None
    # Left out, the schedule stays; a list replaces the event's own rows, [] clears them; null is refused.
    schedule: list[ScheduleRowIn] | None = Field(default=None, max_length=MAX_SCHEDULE_ROWS_SENT)
    repeat_forbidden: bool | None = None


class CompetitionOut(Schema):
    id: int
    title: LocalizedStr
    description: LocalizedStr
    preview_text: LocalizedStr
    event_type_ids: list[int]
    discipline_ids: list[int]
    location_id: int | None
    # The city the location sits in (its depth-3 ancestor, or itself when it is one). A start venue
    # is too fine a place to compare two events by -- one calendar's "Grebnevo Estate" and another's
    # "other location" are the same race -- while the city is the level both agree on, which is what
    # the import agent's duplicate detection needs.
    location_city_id: int | None
    date_start: date
    date_end: date | None
    status: str
    # Why a submission was rejected. Only non-empty for rejected competitions, which the list and
    # detail endpoints already restrict to the submitter and admins -- so this never leaks another
    # user's rejection reason. Lets an API client (e.g. an agent proposing events) learn from it.
    rejection_reason: str = ""
    submitted_by_id: int | None
    url_route: str
    url_announcement: str
    url_registration: str
    url_regulations: str
    url_results: str
    # the virtual ride or race the event is ridden in, its page in the caller's language; empty for any other event
    virtual_ride_url: str = ""
    is_hidden: bool
    is_deleted: bool
    is_top: bool
    # Repeating (issue #613, calendar_app.repeat): its author's box against repeats by others, and the other member's
    # event its content was first copied from -- none for an event added otherwise, nor for its author's own repeats.
    repeat_forbidden: bool = False
    repeated_from_id: int | None = None

    # Its schedule as its page shows it, and the moment it starts with its place's offset, or null (#614).
    schedule: list[ScheduleRowOut] = []  # noqa: RUF012
    start_at: datetime | None = None

    @staticmethod
    def resolve_schedule(obj: Competition) -> list[ScheduleRowOut]:
        return [_row_out(obj, row) for row in _rows_of(obj)]

    @staticmethod
    def resolve_start_at(obj: Competition) -> datetime | None:
        start = schedules.start_of(_rows_of(obj))
        return start.astimezone(_zone_of(obj)) if start is not None else None

    @staticmethod
    def resolve_virtual_ride_url(obj: Competition) -> str:
        ride = schedules.page_ride(obj) if obj.virtual_ride else None
        return f"{reverse('virtual_ride')}?group={ride}" if ride else ""

    @staticmethod
    def resolve_location_city_id(obj: Competition) -> int | None:
        # The list endpoint resolves every row's city in one query and caches it here; anything else
        # falls back to looking this row's up, so the field is right however the schema is used.
        if hasattr(obj, "_city_id"):
            return obj._city_id
        return city_id_of(obj.location)

    @staticmethod
    def resolve_title(obj: Competition) -> LocalizedStr:
        return localize_field(obj, "title")

    @staticmethod
    def resolve_description(obj: Competition) -> LocalizedStr:
        return localize_field(obj, "description")

    @staticmethod
    def resolve_preview_text(obj: Competition) -> LocalizedStr:
        # An empty locale means the chat uses its generated summary; a fallback here would
        # turn an API read/write round trip into an unwanted translation. An event held in virtual rides gives the
        # line its page gives, built from its rides' start (#614) -- from the rows the response has already read.
        if obj.held_in_rides:
            rows, zone = _rows_of(obj), _zone_of(obj)
            lines = {code: schedules.link_line(obj, code, rows, zone) for code in ("ru", "kk", "en")}
            return LocalizedStr(**lines)
        return LocalizedStr(ru=obj.link_line("ru"), kk=obj.link_line("kk"), en=obj.link_line("en"))

    @staticmethod
    def resolve_discipline_ids(obj: Competition) -> list[int]:
        return [d.pk for d in obj.disciplines.all()]

    @staticmethod
    def resolve_event_type_ids(obj: Competition) -> list[int]:
        return [e.pk for e in obj.event_types.all()]


def _zone_of(obj: Competition):
    """The zone at the event's place, worked out once for a response."""
    if "_api_zone" not in obj.__dict__:
        obj.__dict__["_api_zone"] = obj.timezone
    return obj.__dict__["_api_zone"]


def _rows_of(obj: Competition) -> list:
    """The event's schedule rows, read once for a response; its place's zone worked out only when it has rows."""
    if "_api_rows" not in obj.__dict__:
        has_rows = schedules.has_rows(obj)
        obj.__dict__["_api_rows"] = obj.schedule_rows(_zone_of(obj)) if has_rows else []
    return obj.__dict__["_api_rows"]


def _row_out(obj: Competition, row) -> ScheduleRowOut:
    item = row.item
    if item is not None:
        point = (
            Point(lat=float(item.lat), lng=float(item.lng)) if item.lat is not None and item.lng is not None else None
        )
        return ScheduleRowOut(
            day=item.day,
            time=f"{item.time:%H:%M}",
            # as written: an empty language is empty, so that a round trip translates nothing
            text=LocalizedStr(ru=item.text_ru or "", kk=item.text_kk or "", en=item.text_en or ""),
            start=row.is_start,
            source="event",
            location_id=item.location_id,
            point=point,
        )
    return ScheduleRowOut(
        day=(row.date - obj.date_start).days + 1,
        time=f"{row.time:%H:%M}",
        text=LocalizedStr(),
        start=row.is_start,
        source="virtual_ride",
        ride_id=row.ride.pk,
        category_id=row.category.pk if row.category is not None else None,
        last_start=row.last_start,
        cancelled=row.cancelled,
    )


def _with_schedules(competitions: list[Competition]) -> list[Competition]:
    """A page of events ready for their schedules (#614): the rides of all of them in one query, and each place's zone
    worked out once, for the events that have a schedule."""
    schedules.attach_rides(competitions)
    zones: dict = {}
    for competition in competitions:
        if schedules.has_rows(competition):
            if competition.location_id not in zones:
                zones[competition.location_id] = competition.timezone
            competition.__dict__["_api_zone"] = zones[competition.location_id]
    return competitions


def _shows_approval(obj: Competition) -> bool:
    return getattr(obj, "_approval_visible", False) and obj.status == Competition.Status.APPROVED


class StatusChangeOut(Schema):
    """One step of an event's way through review: added, or moved to ``status`` from ``previous_status``."""

    added: bool
    status: str
    previous_status: str
    changed_by_id: int | None = None
    changed_at: datetime
    reason: str


class ChangeOut(Schema):
    """What a participant changed in the title, days, place or links of their published event, and the schedule changed
    while its days wait, kept until a moderator approves it (calendar_app.changes): only the fields it changes, by the
    names and in the shapes a patch takes them. A rejected one says when and why; the next patch takes its place."""

    title: LocalizedStr | None = None
    date_start: date | None = None
    date_end: date | None = None
    location_id: int | None = None
    url_announcement: str | None = None
    url_registration: str | None = None
    url_route: str | None = None
    url_regulations: str | None = None
    url_results: str | None = None
    schedule: list[ScheduleRowIn] | None = None
    fields: list[str]
    submitted_at: datetime
    rejected_at: datetime | None = None
    rejection_reason: str = ""


class RatingNeedsOut(Schema):
    """What the participants' rating needs of a race, true where the race has it."""

    # its entries' bibs, from a start list sent to the site
    start_list: bool
    # a final protocol with a structured document that has a table of places: neither HTML, nor heats alone, nor a
    # cup's standings
    protocol: bool
    # a discipline chosen for each section with such a protocol; null where the event's disciplines rate together
    disciplines: bool | None = None


class CompetitionDetailOut(CompetitionOut):
    competition_token: str | None = None
    # Who approved the event and when, and its whole way through review -- admins only, as on the
    # event's page; null for everyone else, and for approvals made before they were recorded.
    approved_by_id: int | None = None
    approved_at: datetime | None = None
    moderation_history: list[StatusChangeOut] | None = None
    # How many members have the event in favorites -- for a signed-in caller on an approved event, as its
    # page shows it under the star; null for everyone else.
    favorites_count: int | None = None
    # the invitation to the Discord voice room of the event's virtual race, as its page offers it; else empty
    discord_room_url: str = ""
    # what its participant author changed and no moderator has approved yet -- for whoever may edit or review it
    change: ChangeOut | None = None
    # what the race has and lacks to count in the participants' rating, as its page tells whoever may edit it; null for
    # everyone else and for an event that rates nowhere
    rating_needs: RatingNeedsOut | None = None

    @staticmethod
    def resolve_rating_needs(obj: Competition) -> dict | None:
        return getattr(obj, "_rating_needs", None)

    @staticmethod
    def resolve_change(obj: Competition) -> dict | None:
        return getattr(obj, "_api_change", None)

    @staticmethod
    def resolve_discord_room_url(obj: Competition) -> str:
        return discord.room_of(obj)

    @staticmethod
    def resolve_competition_token(obj: Competition) -> str | None:
        return getattr(obj, "_api_token", None)

    @staticmethod
    def resolve_approved_by_id(obj: Competition) -> int | None:
        # The same columns hold a rejection's reviewer; the history names both.
        return obj.approved_by_id if _shows_approval(obj) else None

    @staticmethod
    def resolve_approved_at(obj: Competition) -> datetime | None:
        return obj.approved_at if _shows_approval(obj) else None

    @staticmethod
    def resolve_moderation_history(obj: Competition) -> list | None:
        return list(obj.status_changes.all()) if getattr(obj, "_approval_visible", False) else None

    @staticmethod
    def resolve_favorites_count(obj: Competition) -> int | None:
        return getattr(obj, "_favorites_count", None)


class RouteTrackOut(Schema):
    """The track an event's route file draws on its page: a GeoJSON Feature, longitude first."""

    type: str = "Feature"
    geometry: dict
    properties: dict


# -- Helpers ---------------------------------------------------------------


def _city_path(location) -> str | None:
    """The treebeard path of the city ``location`` belongs to, or None above city level."""
    if location is None or location.depth < Level.CITY:
        return None
    return location.path[: Location.steplen * Level.CITY]


def city_id_of(location) -> int | None:
    """The id of the city a location sits in (itself when it is one); None above city level."""
    path = _city_path(location)
    if path is None:
        return None
    if location.depth == Level.CITY:
        return location.pk
    return Location.objects.filter(path=path, depth=Level.CITY).values_list("pk", flat=True).first()


def _annotate_city_ids(competitions: list) -> list:
    """Resolve every row's city in one query, so serializing a list is not one query per row."""
    wanted = {path for comp in competitions if (path := _city_path(comp.location)) is not None}
    by_path = dict(Location.objects.filter(path__in=wanted, depth=Level.CITY).values_list("path", "pk"))
    for comp in competitions:
        comp._city_id = by_path.get(_city_path(comp.location))
    return competitions


def _descendant_location_ids(location_ids: list[int]) -> set[int]:
    """Return PKs of all locations at or below the given location IDs (treebeard path prefix match)."""
    if not location_ids:
        return set()
    paths = list(Location.objects.filter(pk__in=location_ids).values_list("path", flat=True))
    if not paths:
        return set()
    q = Q()
    for path in paths:
        q |= Q(path__startswith=path)
    return set(Location.objects.filter(q).values_list("pk", flat=True))


def _get_or_404(pk: int) -> Competition:
    try:
        return (
            Competition.objects.select_related("location")
            .prefetch_related("disciplines", "event_types")
            .get(pk=pk, is_deleted=False)
        )
    except Competition.DoesNotExist:
        raise HttpError(HTTPStatus.NOT_FOUND, "Competition not found") from None


def _require_owner_or_admin(user, competition: Competition) -> None:
    if not can_manage_or_own(user, competition):
        raise HttpError(HTTPStatus.FORBIDDEN, "Forbidden")


def _require_visible_or_404(user, competition: Competition) -> None:
    # An invite-only event is not served to invitees here: the API is read by tools and agents,
    # and what an invitation opens is the site, for the person who accepted it (issue #313).
    if not (is_public(competition) or can_manage_or_own(user, competition)):
        raise HttpError(HTTPStatus.NOT_FOUND, "Competition not found")


def _apply_localized(obj, field: str, value: LocalizedStr) -> list[str]:
    """Set all three language variants of a translated field; return the updated field names."""
    updated = []
    for lang, val in (("ru", value.ru), ("kk", value.kk), ("en", value.en)):
        setattr(obj, f"{field}_{lang}", val)
        updated.append(f"{field}_{lang}")
    # Keep the canonical column in sync via __dict__: setattr(obj, field, ...) would go through
    # modeltranslation's descriptor and, under a non-default active language, write the value
    # into that language's column instead (corrupting an otherwise-empty translation).
    obj.__dict__[field] = value.ru or value.kk or value.en
    updated.append(field)
    return updated


def _validate_description_length(value: LocalizedStr) -> None:
    """Reject an oversized description (inline images are base64) on the untrusted API path."""
    for loc in (value.ru, value.kk, value.en):
        if is_too_large(loc):
            raise HttpError(
                HTTPStatus.UNPROCESSABLE_ENTITY, f"Description is too large (max {MAX_RICH_TEXT_LENGTH} characters)"
            )


def _validate_dates(date_start, date_end) -> None:
    """An end before the start, which the site's form refuses: the API stored one."""
    if date_start is not None and date_end is not None and date_end < date_start:
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, "date_end cannot be before date_start")


def _validate_years(date_start, date_end) -> None:
    """A day whose year can only be a slip, refused as the site's form refuses it."""
    for name, day in (("date_start", date_start), ("date_end", date_end)):
        if repeat.mistyped(day):
            raise _unprocessable(f"{name} must lie from 1900 to five years from today")


def _unprocessable(message: str) -> HttpError:
    return HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, message)


def _days_between(date_start, date_end) -> int:
    return ((date_end or date_start) - date_start).days + 1 if date_end and date_end > date_start else 1


def _own_schedule(rows: list[ScheduleRowIn], days: int, user, held: bool) -> list[dict]:
    """The event's own rows of a create or a patch (#614), checked as the site's form checks them -- a ride's rows
    passed over --, in the shape of ``calendar_app.repeat.own_rows``; a 422 names the row and the field."""
    own = [(index, row) for index, row in enumerate(rows) if row.source == "event"]
    if len(own) > MAX_SCHEDULE_ROWS:
        raise _unprocessable(f"schedule: at most {MAX_SCHEDULE_ROWS} rows of the event's own")
    starts = [index for index, row in own if row.start]
    if len(starts) > 1:
        raise _unprocessable(f"schedule[{starts[1]}].start: one row at most is the start")
    is_admin = roles.at_least(user, roles.APPROVE_PLACES)
    for index, row in own:
        if row.day < 1:
            raise _unprocessable(f"schedule[{index}].day: the event's days are counted from 1")
        if row.day > days:
            raise _unprocessable(f"schedule[{index}].day: the event has no day {row.day}")
        if row.start and held:
            raise _unprocessable(f"schedule[{index}].start: an event held in virtual rides starts at its rides' starts")
        if row.location_id is None:
            continue
        if row.point is not None:
            raise _unprocessable(f"schedule[{index}]: a venue or a point, not both")
        # a venue as the site's form takes it for a row: approved and shown -- a row's place is shown to every reader
        venue = Location.objects.filter(pk=row.location_id).exclude(proposal__status=_PENDING).first()
        if venue is None or venue.is_hidden or competition_location_block_reason(venue, user, is_admin=is_admin):
            raise _unprocessable(f"schedule[{index}].location_id: not a venue this caller may choose")
    return [
        {
            "day": row.day,
            "time": time.fromisoformat(row.time),
            **{f"text_{code}": getattr(row.text, code) for code in ("ru", "kk", "en")},
            "is_start": row.start,
            "location": row.location_id,
            "lat": Decimal(f"{row.point.lat:.6f}") if row.point else None,
            "lng": Decimal(f"{row.point.lng:.6f}") if row.point else None,
        }
        for _, row in own
    ]


def _refuse_null_lists(data: dict) -> None:
    """A list a patch carries: left out, it is unchanged; [] clears it; null is refused, so it cannot mean either."""
    for field in ("discipline_ids", "event_type_ids", "schedule"):
        if field in data and data[field] is None:
            raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, f"{field} cannot be null; pass [] to clear")


def _refuse_changes_to_rides_words(competition: Competition, data: dict) -> None:
    """An event held in virtual rides takes its days and the line under its link from them (#614): a patch may send them
    as they are, so that a client's round trip works, and other values are refused, as the form shows them fixed.
    Sent as they are, they are taken out of the patch: the line built from the rides is never stored as the event's
    own, to be shown as it was should the event no longer be held in them."""
    if not competition.held_in_rides:
        return
    stored = {"date_start": competition.date_start, "date_end": competition.date_end}
    for field, value in stored.items():
        if field in data and data[field] != value:
            raise _unprocessable(f"{field}: an event held in virtual rides takes its days from its rides")
    built = {code: competition.link_line(code) for code in ("ru", "kk", "en")}
    sent = data.get("preview_text")
    if "preview_text" in data and (sent is None or LocalizedStr(**sent).dict() != built):
        raise _unprocessable("preview_text: an event held in virtual rides builds this line from its rides")
    for field in ("date_start", "date_end", "preview_text"):
        data.pop(field, None)


def _patched_rows(
    competition: Competition, payload, set_schedule: bool, user, dates_changed: bool, waited: list[dict] | None
) -> list[dict] | None:
    """The event's own rows a patch writes, checked against its days as patched; None when it leaves them. Dates
    shortened past the day of a row -- a saved one, or one that ``waited`` for a moderator -- are refused rather than
    the row dropped, as on the site (#614) -- checked only when the patch changes them or goes on from rows that
    waited: a row left past them by an older rule does not stop a change of the title. An event held in a virtual ride
    still to be ridden takes its own rows to the day after its rides' last, as its form does -- a finish after midnight
    (``schedule.own_days_offered``)."""
    days = _days_between(competition.date_start, competition.date_end)
    if set_schedule:
        offered = schedules.own_days_offered(competition) if competition.held_in_rides else None
        return _own_schedule(payload.schedule or [], max(days, offered or 0), user, held=competition.held_in_rides)
    if dates_changed or waited is not None:
        used = competition.schedule.values_list("day", flat=True) if waited is None else [row["day"] for row in waited]
        if max(used, default=1) > days:
            raise _unprocessable("date_end: the event's schedule has a row on a day past its new last day")
    return None


def _validate_title(competition: Competition) -> None:
    """A title in at least one language: without one every list showed the event as an empty link."""
    if not any((getattr(competition, f"title_{code}") or "").strip() for code, _name in settings.LANGUAGES):
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, "A title is required in at least one language")


def _validate_location_id(location_id, user) -> None:
    """Reject a forged location_id: missing, deleted, or another user's pending proposal (review #3)."""
    if location_id is None:
        return
    location = Location.objects.filter(pk=location_id).first()
    if location is None:
        raise HttpError(HTTPStatus.NOT_FOUND, "Location not found")
    reason = competition_location_block_reason(location, user, is_admin=roles.at_least(user, roles.APPROVE_PLACES))
    if reason:
        raise HttpError(HTTPStatus.FORBIDDEN, reason)


def _lock_location_for_competition(location_id, user):
    """Lock + re-validate the location under its row lock (inside the caller's transaction) so a
    concurrent delete/level-change can't bind a competition to a removed/non-venue node. Returns the
    locked pk (or None). Raises LocationConflictError if it is no longer usable."""
    if location_id is None:
        return None
    may_approve = roles.at_least(user, roles.APPROVE_PLACES)
    locked = lock_competition_location(Location(pk=location_id), user, is_admin=may_approve)
    return locked.pk


def _set_disciplines(competition: Competition, discipline_ids: list[int] | None) -> None:
    """Replace the competition's disciplines from a list of IDs, rejecting any that don't exist."""
    if discipline_ids is None:
        return
    ids = list(dict.fromkeys(discipline_ids))  # de-dup, keep order
    disciplines = list(Discipline.objects.filter(pk__in=ids))
    if len(disciplines) != len(ids):
        raise HttpError(HTTPStatus.NOT_FOUND, "Discipline not found")
    competition.disciplines.set(disciplines)


def _set_event_types(competition: Competition, event_type_ids: list[int] | None) -> None:
    """Replace the competition's types from a list of IDs, rejecting any that do not exist."""
    if event_type_ids is None:
        return
    ids = list(dict.fromkeys(event_type_ids))  # de-dup, keep order
    event_types = list(EventType.objects.filter(pk__in=ids))
    if len(event_types) != len(ids):
        raise HttpError(HTTPStatus.NOT_FOUND, "Event type not found")
    competition.event_types.set(event_types)


def _apply_patch_fields(competition: Competition, data: dict, user) -> list[str]:
    """Apply scalar/localized/location fields from a PATCH payload; return the changed columns.

    The disciplines M2M is handled separately by the caller (it isn't an update_fields column).
    """
    update_fields: list[str] = []
    for field, value in data.items():
        if isinstance(value, dict) and field in ("title", "description", "preview_text"):
            loc = LocalizedStr(**value)
            if field == "description":
                _validate_description_length(loc)
            # Descriptions are sanitized centrally in Competition.save().
            update_fields.extend(_apply_localized(competition, field, loc))
        elif field == "location_id":
            competition.location_id = _lock_location_for_competition(value, user)
            update_fields.append("location_id")
        else:
            setattr(competition, field, value)
            update_fields.append(field)
    return update_fields


def _change_out(competition: Competition, user) -> dict | None:
    change = changes.shown_to(user, competition)
    if change is None:
        return None
    asked = dict(change.values)
    titles = {name: asked.pop(name) for name in changes.TITLES if name in asked}
    if titles:
        # a patch carries all three languages: those the change leaves as the event has them
        whole = {name[-2:]: titles.get(name, getattr(competition, name)) or "" for name in changes.TITLES}
        asked["title"] = LocalizedStr(**whole)
    if changes.SCHEDULE in asked:
        asked[changes.SCHEDULE] = [
            {
                "day": row["day"],
                "time": row["time"][:5],
                "text": {code: row[f"text_{code}"] or "" for code in ("ru", "kk", "en")},
                "start": row["is_start"],
                "location_id": row["location"],
                "point": {"lat": float(row["lat"]), "lng": float(row["lng"])} if row["lat"] is not None else None,
            }
            for row in asked[changes.SCHEDULE]
        ]
    return {
        **asked,
        "fields": sorted(asked),
        "submitted_at": change.submitted_at,
        "rejected_at": change.rejected_at,
        "rejection_reason": change.rejection_reason,
    }


def _to_detail(competition: Competition, user=None) -> Competition:
    """Attach competition_token to obj for serialization (avoids extra dict merging)."""
    can_see = user is not None and can_manage_or_own(user, competition)
    # upload_token is nullable (a manager can delete it); don't serialize a null as "None".
    competition._api_token = str(competition.upload_token) if can_see and competition.upload_token else None
    competition._rating_needs = rating_needs(competition) if can_see else None
    competition._approval_visible = user is not None and roles.at_least(user, roles.MANAGE_ALL_EVENTS)
    competition._api_change = _change_out(competition, user) if user is not None else None
    # A visitor comes as AnonymousUser, not None.
    competition._favorites_count = (
        competition.favorited_by.count()
        if user is not None and user.is_authenticated and competition.status == Competition.Status.APPROVED
        else None
    )
    return competition


def _listable_by(qs, user, deleted: bool):
    """Narrow a competition list to what ``user`` is allowed to see.

    A deleted competition is off the site, so it is never public: only its author -- in practice
    the import agent asking what it submitted -- and admins may list it. The agent needs that to
    tell an event it proposed was thrown away and stop proposing it; without it, deleting an
    unwanted event only hides it until the next nightly run puts it back.
    """
    if deleted:
        if not user.is_authenticated:
            raise HttpError(HTTPStatus.UNAUTHORIZED, "Authentication is required to list deleted competitions.")
        return qs if roles.at_least(user, roles.MANAGE_ALL_EVENTS) else qs.filter(submitted_by=user)
    if roles.at_least(user, roles.MANAGE_ALL_EVENTS):
        return qs
    visible = public_events_q()
    if user.is_authenticated:
        visible |= Q(submitted_by=user)
    return qs.filter(visible)


# -- Endpoints -------------------------------------------------------------


@router.get("/", response=list[CompetitionOut], auth=optional_auth, summary="List competitions")
def list_competitions(
    request,
    status: Competition.Status = Competition.Status.APPROVED,
    discipline_ids: list[int] = Query(default=[]),  # noqa: B008
    direction_ids: list[int] = Query(default=[]),  # noqa: B008
    event_type_ids: list[int] = Query(default=[]),  # noqa: B008
    location_ids: list[int] = Query(default=[]),  # noqa: B008
    organizer_ids: list[int] = Query(default=[]),  # noqa: B008
    repeated_from_ids: list[int] = Query(default=[]),  # noqa: B008
    only_favorite: bool = False,
    deleted: bool = False,
):
    user = request.auth
    # Both id lists in the response walk a many-to-many, so prefetch each: one query per set for
    # the whole page instead of one per row.
    qs = _listable_by(
        Competition.objects.filter(is_deleted=deleted).prefetch_related("disciplines", "event_types"),
        user,
        deleted,
    )
    qs = qs.filter(status=status)
    # discipline_ids and direction_ids (DisciplineCategory) are the same taxonomy dimension and are
    # OR-ed: a competition matches if it has a selected discipline OR a discipline in a selected
    # direction. That is what v1 has always meant, so it stays (FR-API-005), though the web pages
    # now let a chosen discipline win over the directions; a client wanting that sends the
    # disciplines alone. distinct() drops the duplicate M2M-join rows.
    if discipline_ids or direction_ids:
        match = Q()
        if discipline_ids:
            match |= Q(disciplines__id__in=discipline_ids)
        if direction_ids:
            match |= Q(disciplines__category_id__in=direction_ids)
        qs = qs.filter(match).distinct()
    if event_type_ids:
        # A competition may carry several types, so the join can repeat a row.
        qs = qs.filter(event_types__id__in=event_type_ids).distinct()
    if location_ids:
        qs = qs.filter(location_id__in=_descendant_location_ids(list(location_ids)))
    if organizer_ids:
        # The members who posted the events (issue #336), as the calendar's organizer filter names them.
        qs = qs.filter(submitted_by_id__in=organizer_ids)
    if repeated_from_ids:
        # the copies of these events (issue #613), as their authors' notices name them
        qs = qs.filter(repeated_from_id__in=repeated_from_ids)
    # only_favorite restricts to the authenticated user's favorites (issue #183). There is no way
    # to favorite via the API -- it is filter-only -- so an anonymous caller has no favorites and
    # asking for them is a 401 rather than a silently empty list.
    if only_favorite:
        if not user.is_authenticated:
            raise HttpError(HTTPStatus.UNAUTHORIZED, "Authentication is required to filter by favorites.")
        qs = qs.filter(favorited_by__user=user)
    return _with_schedules(_annotate_city_ids(list(qs.select_related("location").prefetch_related("schedule"))))


class CalendarOrganizerOut(Schema):
    user_id: int
    name: str  # last name first, as the calendar's filter names them


@router.get(
    "/organizers", response=list[CalendarOrganizerOut], auth=None, summary="The organizers the calendar filters by"
)
def list_organizers(request):
    """Whoever posted a public event, but the site's agents (issue #336); their ids go to ``organizer_ids``."""
    return [CalendarOrganizerOut(user_id=row["pk"], name=row["name"]) for row in organizers.choices()]


@router.get("/{competition_id}", response=CompetitionDetailOut, auth=optional_auth, summary="Get competition detail")
def get_competition(request, competition_id: int):
    competition = _get_or_404(competition_id)
    user = request.auth
    _require_visible_or_404(user, competition)
    return _to_detail(competition, user)


@router.get("/{competition_id}/ics", auth=optional_auth, summary="One competition's calendar file (iCalendar)")
def competition_ics(
    request,
    competition_id: int,
    lang: str = Query(settings.LANGUAGE_CODE, pattern="^(" + "|".join(code for code, _ in settings.LANGUAGES) + ")$"),
):
    """What "Add to calendar" on the event's page hands a reader (issue #398), in the language asked for."""
    competition = _get_or_404(competition_id)
    _require_visible_or_404(request.auth, competition)
    with translation.override(lang):
        body = build_calendar([competition], site_base_url(request))
    response = calendar_response(body, f"event-{competition.pk}.ics")
    # An owner's hidden or pending event is theirs alone: no shared cache keeps a copy.
    patch_cache_control(response, private=True)
    return response


@router.get(
    "/{competition_id}/fpg-config",
    auth=auth,
    summary="The event's FinishProtocolGenerator config (it holds the event's token)",
)
def competition_fpg_config(
    request,
    competition_id: int,
    lang: str = Query(settings.LANGUAGE_CODE, pattern="^(" + "|".join(code for code, _ in settings.LANGUAGES) + ")$"),
):
    """What "Download the FinishProtocolGenerator config" on the event's page gives (protocols.fpg), its words in the
    language asked for: to an organizer or above who sees the event's timing token; 404 for an event with no token, or
    with neither registration on the site nor a virtual race."""
    competition = _get_or_404(competition_id)
    _require_visible_or_404(request.auth, competition)
    if not fpg.may_download(request.auth, competition):
        raise HttpError(HTTPStatus.FORBIDDEN, "Only an organizer or above who manages the event gets its timing config")
    if not fpg.offered(competition):
        raise HttpError(
            HTTPStatus.NOT_FOUND, "This event has no timing token, or neither registration here nor a virtual race"
        )
    body = fpg.config(competition, request.build_absolute_uri("/").rstrip("/"), lang)
    response = HttpResponse(body, content_type="text/plain; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{fpg.FILE_NAME}"'
    patch_cache_control(response, private=True, no_store=True)  # it holds the token
    return response


@router.get(
    "/{competition_id}/track",
    response=RouteTrackOut,
    auth=optional_auth,
    summary="The track the route file draws on the event's map (GeoJSON)",
)
def competition_track(request, competition_id: int):
    """The line the event's page draws from its route file, with the file's address; 404 when it draws none."""
    competition = _get_or_404(competition_id)
    _require_visible_or_404(request.auth, competition)
    geometry = route_track(competition)
    if geometry is None:
        raise HttpError(HTTPStatus.NOT_FOUND, "This event has no route file, or its route file holds no track")
    return {
        "type": "Feature",
        "geometry": geometry,
        "properties": {"file": request.build_absolute_uri(competition.file_route.url)},
    }


@router.post("/", response={HTTPStatus.CREATED: CompetitionDetailOut}, auth=auth, summary="Create competition")
def create_competition(request, payload: CompetitionIn):
    user = request.auth
    if not roles.role_at_least(user, roles.Role.ORGANIZER):
        raise HttpError(HTTPStatus.FORBIDDEN, "ORGANIZER role or higher is required")

    if payload.is_top and not roles.at_least(user, roles.MARK_TOP_EVENTS):
        raise HttpError(HTTPStatus.FORBIDDEN, "Only admins can mark a top event")
    _validate_location_id(payload.location_id, user)
    _validate_years(payload.date_start, payload.date_end)
    _validate_dates(payload.date_start, payload.date_end)
    own_rows = _own_schedule(payload.schedule, _days_between(payload.date_start, payload.date_end), user, held=False)
    # An admin's event is published at once; anybody else's waits for review, as api.md says.
    published = roles.at_least(user, roles.Role.ADMIN)
    status = Competition.Status.APPROVED if published else Competition.Status.PENDING_APPROVAL
    competition = Competition(submitted_by=user, status=status)
    _validate_description_length(payload.description)
    _apply_localized(competition, "title", payload.title)
    _validate_title(competition)
    # Descriptions are sanitized centrally in Competition.save().
    _apply_localized(competition, "description", payload.description)
    _apply_localized(competition, "preview_text", payload.preview_text)

    for field in (
        "date_start",
        "date_end",
        "url_route",
        "url_announcement",
        "url_registration",
        "url_regulations",
        "url_results",
        "is_top",
        "repeat_forbidden",
    ):
        setattr(competition, field, getattr(payload, field))

    try:
        # Lock + re-validate the location and save in one transaction so a concurrent
        # delete/level-change can't bind the competition to a removed or non-venue node.
        with transaction.atomic():
            competition.location_id = _lock_location_for_competition(payload.location_id, user)
            # An admin's competition is created approved -- but not onto geography still under
            # review: that would publish the branch and, if it is another user's proposal, hold it
            # hostage (its rejection is blocked while approved work sits inside). Publish only where
            # the geography above the venue is already public; otherwise leave it pending.
            if competition.status == Competition.Status.APPROVED and not geography_above_is_approved(
                competition.location
            ):
                competition.status = Competition.Status.PENDING_APPROVAL
            competition.save()
            _set_disciplines(competition, payload.discipline_ids)
            _set_event_types(competition, payload.event_type_ids)
            schedules.write_rows(competition, own_rows)
            if competition.status == Competition.Status.APPROVED and competition.location is not None:
                competition.location.approve_with_competition(user)
    except LocationConflictError:
        raise HttpError(HTTPStatus.CONFLICT, "Location is no longer usable for a competition") from None
    return Status(HTTPStatus.CREATED, _to_detail(competition, user))


# The fields a PATCH may send that the event's columns hold no null for.
_NOT_NULL = (
    "title",
    "description",
    "preview_text",
    "date_start",
    "url_route",
    "url_announcement",
    "url_registration",
    "url_regulations",
    "url_results",
    "is_hidden",
    "is_top",
    "repeat_forbidden",
)


def _refuse_nulls(data: dict) -> None:
    """A PATCH's null where none is taken, as a 422 rather than a failed save: the lists (``_refuse_null_lists``), and
    the columns that hold no null -- a text, the first day, a link ("" clears it), a mark, the box against repeats."""
    _refuse_null_lists(data)
    refuse_nulls(data, *_NOT_NULL)


def _keep_over_event_over(user, was_over: bool, competition: Competition) -> None:
    """Refuse a patch below an admin that made an event that was over one ahead again: its author could then delete it
    after all (specs/716-invite-only-virtual-rides, FR-015)."""
    if moves_over_event_ahead(user, was_over, competition):
        raise HttpError(HTTPStatus.FORBIDDEN, "An event that is over is moved ahead only by an administrator")


def _go_on_from_change(competition: Competition, reviewed: dict | None, stays: bool, user) -> list[dict] | None:
    """The event in hand with its waiting change on it, which an author's patch goes on from -- but for the place when
    the patch names the event's own (``stays``); returns the schedule rows that wait too, None for none."""
    if reviewed is None:
        return None
    changes.overlay(competition, user)
    if stays:
        competition.location_id = reviewed["location_id"]
    return changes.waiting_rows(competition, user)


def _save_rows_and_change(competition: Competition, user, asked, own_rows, waited) -> None:
    """The event's own schedule rows of a patch -- one that names none goes on from those that ``waited`` --, and what
    of it waits for a moderator (``_put_back``)."""
    changes.save_rows(competition, asked, waited if own_rows is None else own_rows)
    changes.keep(competition, user, asked)


def _put_back(user, was_over: bool, competition: Competition, reviewed: dict | None) -> dict | None:
    """What of a patch waits for a review, taken out of the event (``changes.put_back``) -- a move ahead of an event
    that is over refused first: kept for a review it would pass (one held in virtual rides has no days of its own)."""
    if not competition.held_in_rides:
        _keep_over_event_over(user, was_over, competition)
    return changes.put_back(competition, reviewed)


def _check_new_place(competition: Competition, data: dict, user) -> bool:
    """A patch's place, if it names one: the event's own again, whoever proposed it, is no change and leaves the patch
    -- True, for a change that waits may ask for another --; another is one this caller may choose."""
    if "location_id" not in data:
        return False
    if data["location_id"] == competition.location_id:
        del data["location_id"]
        return True
    _validate_location_id(data["location_id"], user)
    return False


@router.patch("/{competition_id}", response=CompetitionDetailOut, auth=auth, summary="Update competition")
def update_competition(request, competition_id: int, payload: CompetitionPatchIn):
    user = request.auth
    competition = _get_or_404(competition_id)
    _require_visible_or_404(user, competition)
    _require_owner_or_admin(user, competition)

    data = payload.dict(exclude_unset=True)
    reviewed = changes.reviewed(competition, user)  # what a moderator checks first (calendar_app.changes)
    was_over = competition.is_over  # before the patch's days and place (moves_over_event_ahead)

    if "is_hidden" in data and not roles.at_least(user, roles.Role.ADMIN):
        raise HttpError(HTTPStatus.FORBIDDEN, "Only admins can change visibility")
    if "is_top" in data and not roles.at_least(user, roles.MARK_TOP_EVENTS):
        raise HttpError(HTTPStatus.FORBIDDEN, "Only admins can mark a top event")
    stays = _check_new_place(competition, data, user)
    _refuse_nulls(data)
    _refuse_changes_to_rides_words(competition, data)
    # the schedule's rows as sent, not the dicts the payload's dump made of them
    set_schedule = data.pop("schedule", None) is not None

    # disciplines is a many-to-many: set it after the row is saved, not via update_fields.
    set_disciplines = "discipline_ids" in data
    discipline_ids = data.pop("discipline_ids", None)
    set_event_types = "event_type_ids" in data
    event_type_ids = data.pop("event_type_ids", None)

    try:
        # Lock + re-validate a changed location and save in one transaction so a concurrent
        # delete/level-change can't bind the competition to a removed or non-venue node.
        with transaction.atomic():
            waited = _go_on_from_change(competition, reviewed, stays, user)
            update_fields = _apply_patch_fields(competition, data, user)
            _validate_years(competition.date_start, competition.date_end)
            _validate_dates(competition.date_start, competition.date_end)
            _validate_title(competition)
            dates_changed = "date_start" in data or "date_end" in data
            own_rows = _patched_rows(competition, payload, set_schedule, user, dates_changed, waited)
            asked = _put_back(user, was_over, competition, reviewed)
            # Re-pointing a published event at geography still under review publishes that branch, and then it can
            # never be rejected. As the web edit does: such an event goes back for review, unless the caller may bless
            # geography anyway or the place itself waits for a moderator.
            if "location_id" in data and competition.unpublish_if_geography_is_pending(user):
                update_fields += ["status", "approved_by", "approved_at"]
            if update_fields or set_disciplines or set_event_types or own_rows is not None:
                # The edit time moves with any change, the many-to-many ones too (#348).
                competition.save(update_fields=[*update_fields, "updated_at"])
            if set_disciplines:
                _set_disciplines(competition, discipline_ids)
            if set_event_types:
                _set_event_types(competition, event_type_ids)
            _save_rows_and_change(competition, user, asked, own_rows, waited)
            if "location_id" in data or own_rows is not None:
                # moved, an event held in virtual rides takes its rides' days at its new place, and given its own
                # rows, it reaches the last of them; a patch of anything else leaves its days -- those made before
                # #614 are the one-off catch-up's to move (FR-014)
                competition.follow_rides()
            # last: its days as its fields, its place, its own rows and its rides now make them.
            # shortcut: refused here, a picture its rides' start drew again for its new days stays on the disk, named
            # by no row; drop it on this refusal if one is ever seen
            _keep_over_event_over(user, was_over, competition)
    except LocationConflictError:
        raise HttpError(HTTPStatus.CONFLICT, "Location is no longer usable for a competition") from None

    return _to_detail(competition, user)


class RepeatIn(Schema):
    """A repeat's days and start (issue #613), each optional: the next day of the original's weekday, its length kept,
    and the original's start time on the clock at the event's place (#614)."""

    date_start: date | None = None
    date_end: date | None = None
    start_time: time | None = None


class RepeatOut(CompetitionDetailOut):
    """The copy's detail, and the fields whose file the original no longer had on the disk, so the copy has none (the
    site's warning after a repeat says the same)."""

    missing_files: list[str] = []  # noqa: RUF012


class RepeatRefusedOut(Schema):
    """Why a repeat was not made: the event already on that day (``existing_id``), or the virtual ride page an event
    tied to a virtual ride is repeated on (``virtual_ride_url``)."""

    detail: str
    existing_id: int | None = None
    virtual_ride_url: str = ""


# the status a refusal of calendar_app.repeat answers with
_REFUSAL_STATUS = {
    repeat.RepeatRefusedError.GONE: HTTPStatus.NOT_FOUND,
    repeat.RepeatRefusedError.FORBIDDEN: HTTPStatus.FORBIDDEN,
    repeat.RepeatRefusedError.EXISTS: HTTPStatus.CONFLICT,
    repeat.RepeatRefusedError.PLACE: HTTPStatus.CONFLICT,
    repeat.RepeatRefusedError.VIRTUAL_RIDE: HTTPStatus.CONFLICT,
    repeat.RepeatRefusedError.DATES: HTTPStatus.UNPROCESSABLE_ENTITY,
    repeat.RepeatRefusedError.DAY_CAP: HTTPStatus.UNPROCESSABLE_ENTITY,
}


@router.post(
    "/{competition_id}/repeat",
    response={
        HTTPStatus.CREATED: RepeatOut,
        HTTPStatus.CONFLICT: RepeatRefusedOut,
        HTTPStatus.UNPROCESSABLE_ENTITY: RepeatRefusedOut,
    },
    auth=auth,
    summary="Repeat a competition as my own on another day",
)
def repeat_competition(request, competition_id: int, payload: RepeatIn | None = None):
    """The repeat card's one request (issue #613), by the site's rules (calendar_app.repeat): who may repeat which
    event, what the copy takes, whether it waits for review, its default day, one copy a day, a participant's day of
    copies. An event tied to a virtual ride is repeated on the virtual ride page, which the 409 names."""
    user = request.auth
    competition = _get_or_404(competition_id)
    _require_visible_or_404(user, competition)
    days = payload or RepeatIn()
    _validate_dates(days.date_start, days.date_end)
    try:
        with translation.override("en"):
            copy = repeat.copy(competition, user, day=days.date_start, end=days.date_end, start=days.start_time)
    except repeat.RepeatRefusedError as refused:
        status = _REFUSAL_STATUS[refused.kind]
        if status in (HTTPStatus.NOT_FOUND, HTTPStatus.FORBIDDEN):
            raise HttpError(status, refused.message) from None
        url = request.build_absolute_uri(refused.url) if refused.url else ""
        existing = refused.existing.pk if refused.existing is not None else None
        return Status(status, RepeatRefusedOut(detail=refused.message, existing_id=existing, virtual_ride_url=url))
    detail = _to_detail(_get_or_404(copy.pk), user)
    detail.missing_files = copy.missing_files
    return Status(HTTPStatus.CREATED, detail)


@router.post(
    "/{competition_id}/resubmit",
    response=CompetitionOut,
    auth=auth,
    summary="Resubmit a rejected competition for review (owner)",
)
def resubmit_competition(request, competition_id: int):
    user = request.auth
    competition = _get_or_404(competition_id)
    _require_visible_or_404(user, competition)
    _require_owner_or_admin(user, competition)
    if competition.status != Competition.Status.REJECTED:
        raise HttpError(HTTPStatus.CONFLICT, "Only a rejected competition can be resubmitted for review")
    competition.resubmit()
    return _to_detail(competition, user)


@router.delete(
    "/{competition_id}", response={HTTPStatus.NO_CONTENT: None}, auth=auth, summary="Delete competition (soft)"
)
def delete_competition(request, competition_id: int):
    user = request.auth
    competition = _get_or_404(competition_id)
    _require_visible_or_404(user, competition)
    _require_owner_or_admin(user, competition)
    if not can_delete(user, competition):  # its riders' protocols and photos stay (specs/716-invite-only-virtual-rides)
        raise HttpError(HTTPStatus.FORBIDDEN, "An event that is over is deleted only by an administrator")
    event_files.delete_event(competition)  # its files leave the disk at once (calendar_app.files)
    return Status(HTTPStatus.NO_CONTENT, None)
