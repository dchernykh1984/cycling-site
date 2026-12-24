"""Timing by tracks (issue #447, contracts/event-tracking-api.md): an event's settings, for those who may edit it,
under ``/api/v1/competitions/{id}/tracking/``; and a member's own phones' keys, under ``/api/v1/tracking/``.
404 for an event the asker may not edit, or not see.
"""

import json
import threading
import time
from datetime import UTC, datetime
from http import HTTPStatus

from django.db import transaction
from django.forms.models import model_to_dict
from django.http import HttpResponse, JsonResponse
from django.utils import timezone, translation
from ninja import File, Router, Schema
from ninja.errors import HttpError
from ninja.files import UploadedFile
from pydantic import Field

from api.auth import OptionalApiTokenAuth, member_auth
from api.schemas import asked_language
from calendar_app.models import Competition
from calendar_app.visibility import can_manage_or_own
from cycling_site.storage import has_room
from registrations.models import CompetitionRegistration
from tracking import crossings, files, keys, line, shown, watch
from tracking import help as help_calls
from tracking.access import NOTHING, Level, View, view
from tracking.forms import GATE_FIELDS, GATE_WORDS, GateForm, TrackingSettingsForm, gate_dict, settings_of
from tracking.models import (
    GROUP_STARTS_POINT,
    EventTracking,
    FileState,
    Gate,
    HelpCall,
    ShownLevel,
    ShownMarks,
    SourceKind,
    Track,
    TrackerAccount,
    TrackerKey,
    TrackSource,
)
from tracking.views import link_of

router = Router(tags=["tracking"])
member_router = Router(tags=["tracking"])


class TrackingOut(Schema):
    recount: str  # "idle" or "waiting": the tracks are to be counted again
    link: str  # the secret link, to the event's editors alone; empty until a setting is saved
    enabled: bool
    priority: int
    audience: str
    mark_fields: list[str]
    delay_s: int
    delay_moving_only: bool
    silent_after_s: int
    margin_h: int
    stages_by_day: bool


class TrackingIn(Schema):
    """Any of the settings; those left out stay as they are."""

    enabled: bool | None = None
    priority: int | None = None
    audience: str | None = Field(None, max_length=16)
    mark_fields: list[str] | None = None
    delay_s: int | None = None
    delay_moving_only: bool | None = None
    silent_after_s: int | None = None
    margin_h: int | None = None
    stages_by_day: bool | None = None


def _edited_event(user, competition_id: int) -> Competition:
    competition = Competition.objects.filter(pk=competition_id, is_deleted=False).first()
    if competition is None or not can_manage_or_own(user, competition):
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found")
    return competition


def _tracking(competition: Competition) -> EventTracking:
    """The event's row, or its defaults unsaved: a row is made the first time a setting is saved."""
    return EventTracking.objects.filter(competition=competition).first() or EventTracking(competition=competition)


@router.get(
    "/{competition_id}/tracking/", response=TrackingOut, auth=member_auth, summary="An event's tracking settings"
)
def get_tracking(request, competition_id: int):
    return _settings_out(request, _tracking(_edited_event(request.auth, competition_id)))


@router.put("/{competition_id}/tracking/", response=TrackingOut, auth=member_auth, summary="Change tracking settings")
def put_tracking(request, competition_id: int, payload: TrackingIn):
    competition = _edited_event(request.auth, competition_id)
    with transaction.atomic():
        Competition.objects.select_for_update().get(pk=competition.pk)
        tracking = _tracking(competition)
        data = settings_of(tracking) | payload.dict(exclude_none=True)
        form = TrackingSettingsForm(data, instance=tracking)
        if not form.is_valid():
            raise HttpError(
                HTTPStatus.UNPROCESSABLE_ENTITY,
                "; ".join(f"{field}: {' '.join(str(e) for e in errors)}" for field, errors in form.errors.items()),
            )
        return _settings_out(request, form.save())


def _settings_out(request, tracking: EventTracking) -> dict:
    asked = tracking.pk is not None and (
        tracking.recount_asked_at is not None
        or Track.objects.filter(tracking=tracking, recount_asked_at__isnull=False).exists()
    )
    link = link_of(request, tracking) if tracking.pk else ""
    return settings_of(tracking) | {"recount": "waiting" if asked else "idle", "link": link}


@router.post(
    "/{competition_id}/tracking/recount",
    response={HTTPStatus.ACCEPTED: TrackingOut},
    auth=member_auth,
    summary="Count the event's tracks again",
)
def ask_recount(request, competition_id: int):
    competition = _edited_event(request.auth, competition_id)
    tracking, _ = EventTracking.objects.get_or_create(competition=competition)
    _ask_recount(tracking)
    tracking.refresh_from_db()
    return HTTPStatus.ACCEPTED, _settings_out(request, tracking)


@router.post("/{competition_id}/tracking/link", response=TrackingOut, auth=member_auth, summary="A new secret link")
def replace_link(request, competition_id: int):
    """The old link opens nothing, and those who came by it see the riders no more (FR-034)."""
    competition = _edited_event(request.auth, competition_id)
    tracking, _ = EventTracking.objects.get_or_create(competition=competition)
    tracking.replace_key()
    return _settings_out(request, tracking)


# -- The member's own phones (the cabinet, and the event page's button) ------------------------------------------------


class CodeIn(Schema):
    registration: int


class CodeOut(Schema):
    code: str


class KeyOut(Schema):
    id: int
    event: int
    event_title: str
    # the phone's name, the first letters of its own id, as the cabinet tells two phones of one entry apart
    phone: str
    created_at: datetime
    used_at: datetime | None


class AccountSignInOut(Schema):
    id: int
    # the phone's name, as its keys give it
    phone: str
    created_at: datetime
    used_at: datetime | None


@router.post(
    "/{competition_id}/tracking/keys/code",
    response=CodeOut,
    auth=member_auth,
    summary="A one-time code for a phone's key, for one of the member's own entries",
)
def make_code(request, competition_id: int, payload: CodeIn, response: HttpResponse):
    response["Cache-Control"] = "no-store"
    entry = (
        CompetitionRegistration.objects.select_related("competition")
        .filter(pk=payload.registration, competition_id=competition_id)
        .first()
    )
    refused = keys.Refusal.NOT_OWN if entry is None else keys.refusal(request.auth, entry)
    if refused is not None:
        status, reason = _REFUSALS[refused]
        raise HttpError(status, reason)
    return {"code": keys.issue_code(request.auth, entry)}


_REFUSALS = {
    keys.Refusal.NOT_OWN: (HTTPStatus.NOT_FOUND, "Not found"),
    keys.Refusal.REJECTED: (HTTPStatus.FORBIDDEN, "The entry is rejected"),
    keys.Refusal.OFF: (HTTPStatus.CONFLICT, "Timing by tracks is off for this event"),
    keys.Refusal.OVER: (HTTPStatus.CONFLICT, "The event is over"),
}


def _own_keys(user):
    return TrackerKey.objects.filter(user=user, revoked_at__isnull=True).select_related("registration__competition")


@member_router.get("/keys", response=list[KeyOut], auth=member_auth, summary="The member's phones' keys")
def list_keys(request):
    return [
        {
            "id": key.pk,
            "event": key.registration.competition_id,
            "event_title": key.registration.competition.title,
            "phone": key.phone_name,
            "created_at": key.created_at,
            "used_at": key.used_at,
        }
        for key in keys.still_sending(request.auth)
    ]


@member_router.delete(
    "/keys/{key_id}", response={HTTPStatus.NO_CONTENT: None}, auth=member_auth, summary="Take a phone's key back"
)
def revoke_key(request, key_id: int):
    key = _own_keys(request.auth).filter(pk=key_id).first()
    if key is None:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found")
    keys.revoke(key)
    return HTTPStatus.NO_CONTENT, None


@member_router.get(
    "/accounts", response=list[AccountSignInOut], auth=member_auth, summary="The phones signed in to the account"
)
def list_account_sign_ins(request):
    """The tracker phones signed in to the member's account, as the cabinet lists them (2026-12-20)."""
    return [
        {"id": found.pk, "phone": found.phone_name, "created_at": found.created_at, "used_at": found.used_at}
        for found in TrackerAccount.objects.filter(user=request.auth)
    ]


@member_router.delete(
    "/accounts/{account_id}",
    response={HTTPStatus.NO_CONTENT: None},
    auth=member_auth,
    summary="Sign a phone out of the account",
)
def sign_a_phone_out(request, account_id: int):
    deleted, _ = TrackerAccount.objects.filter(user=request.auth, pk=account_id).delete()
    if not deleted:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found")
    return HTTPStatus.NO_CONTENT, None


# -- Gates (editor) ----------------------------------------------------------------------------------------------------


class GateNames(Schema):
    ru: str = Field("", max_length=100)
    kk: str = Field("", max_length=100)
    en: str = Field("", max_length=100)


class GateOut(Schema):
    id: int
    kind: str
    a: list[float] | None
    b: list[float] | None
    centre: list[float] | None
    radius_m: int | None
    name: GateNames
    point: int | None
    point_back: int | None
    categories: list[int]
    pause_s: int
    is_start: bool
    starts_groups: bool
    burst_s: int
    burst_percent: int
    order: int


class GateIn(Schema):
    """A gate; for a change, only what it names."""

    kind: str | None = Field(None, max_length=16)
    a: list[float] | None = Field(None, min_length=2, max_length=2)
    b: list[float] | None = Field(None, min_length=2, max_length=2)
    centre: list[float] | None = Field(None, min_length=2, max_length=2)
    radius_m: int | None = None
    name: GateNames | None = None
    point: int | None = None
    point_back: int | None = None
    categories: list[int] | None = None
    pause_s: int | None = None
    is_start: bool | None = None
    starts_groups: bool | None = None
    burst_s: int | None = None
    burst_percent: int | None = None
    order: int | None = None


def _gate_data(gate: Gate, given: dict) -> dict:
    """The gate's form data: what it holds, with what a payload names (``exclude_unset``) on top."""
    data = model_to_dict(gate, fields=GATE_FIELDS)  # a new gate's: the model's defaults
    data["categories"] = [c.pk for c in gate.categories.all()] if gate.pk else []
    given = dict(given)
    for pair, lat, lon in (("a", "a_lat", "a_lon"), ("b", "b_lat", "b_lon"), ("centre", "lat", "lon")):
        if pair in given:
            data[lat], data[lon] = given.pop(pair) or (None, None)
    if given.get("name") is not None:
        names = given.pop("name")
        data |= {f"name_{code}": names.get(code, "") for code in ("ru", "kk", "en")}
    given.pop("name", None)
    return {k: v for k, v in (data | given).items() if v is not None}


def _save_gate(competition: Competition, gate: Gate, payload: GateIn) -> Gate:
    with transaction.atomic():
        Competition.objects.select_for_update().get(pk=competition.pk)
        tracking, _ = EventTracking.objects.get_or_create(competition=competition)
        before = _gate_data(gate, {}) if gate.pk else None
        form = GateForm(_gate_data(gate, payload.dict(exclude_unset=True)), instance=gate, tracking=tracking)
        if not form.is_valid():
            raise HttpError(
                HTTPStatus.UNPROCESSABLE_ENTITY,
                "; ".join(f"{field}: {' '.join(str(e) for e in errors)}" for field, errors in form.errors.items()),
            )
        gate = form.save(commit=False)
        gate.tracking = tracking
        gate.save()
        form.save_m2m()
        after = _gate_data(gate, {})
        if before is None or any(before.get(k) != after.get(k) for k in (set(before) | set(after)) - GATE_WORDS):
            _ask_recount(tracking)
            # the points it timed and times: a point changed alone moves no crossing, so the recount marks neither,
            # and one moved with its place leaves the old point's lines (R6)
            was = {before.get("point"), before.get("point_back")} if before else set()
            crossings.mark_changed(tracking, gate.points() | (was - {None}))
        if gate.starts_groups or (before or {}).get("starts_groups"):
            # its burst, its categories or whether it gives starts: the groups' starts worked out again (R7)
            crossings.mark_changed(tracking, {GROUP_STARTS_POINT})
    return gate


def _ask_recount(tracking: EventTracking) -> None:
    """A gate added, removed or moved: every track is counted again (R14)."""
    EventTracking.objects.filter(pk=tracking.pk).update(recount_asked_at=timezone.now())


def _event_gate(request, competition_id: int, gate_id: int) -> tuple[Competition, Gate]:
    competition = _edited_event(request.auth, competition_id)
    gate = Gate.objects.filter(pk=gate_id, tracking__competition=competition).first()
    if gate is None:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found")
    return competition, gate


#: A reader's poll: the member's token or session, else a visitor not signed in where the event lets everyone see.
reader_auth = [*member_auth, OptionalApiTokenAuth()]


@router.get("/{competition_id}/tracking/gates", response=list[GateOut], auth=reader_auth, summary="An event's gates")
def list_gates(request, competition_id: int, response: HttpResponse):
    """The event's gates: its editors', and every reader's the event lets see the riders (FR-033)."""
    response["Cache-Control"] = "no-store"
    competition, _seen = _seen_event(request.auth, competition_id)
    gates = Gate.objects.filter(tracking__competition=competition).prefetch_related("categories")
    return [gate_dict(gate) for gate in gates]


@router.post(
    "/{competition_id}/tracking/gates",
    response={HTTPStatus.CREATED: GateOut},
    auth=member_auth,
    summary="Add a gate",
)
def add_gate(request, competition_id: int, payload: GateIn):
    competition = _edited_event(request.auth, competition_id)
    with translation.override(asked_language(request)):
        return HTTPStatus.CREATED, gate_dict(_save_gate(competition, Gate(), payload))


@router.patch("/{competition_id}/tracking/gates/{gate_id}", response=GateOut, auth=member_auth, summary="Change a gate")
def change_gate(request, competition_id: int, gate_id: int, payload: GateIn):
    competition, gate = _event_gate(request, competition_id, gate_id)
    with translation.override(asked_language(request)):
        return gate_dict(_save_gate(competition, gate, payload))


@router.delete(
    "/{competition_id}/tracking/gates/{gate_id}",
    response={HTTPStatus.NO_CONTENT: None},
    auth=member_auth,
    summary="Remove a gate",
)
def remove_gate(request, competition_id: int, gate_id: int):
    _competition, gate = _event_gate(request, competition_id, gate_id)
    tracking = gate.tracking
    with transaction.atomic():
        # its crossings go with it: its points lose their lines, and the groups it started their starts
        crossings.mark_changed(tracking, gate.points() | ({GROUP_STARTS_POINT} if gate.starts_groups else set()))
        gate.delete()
    _ask_recount(tracking)
    return HTTPStatus.NO_CONTENT, None


# -- The riders, for those the event lets see them (R9, R10) -----------------------------------------------------------

#: How long a process keeps the marks it read: any number of readers poll, one row is read a few times a minute.
SHOWN_KEPT_S = 5.0
_kept: dict[tuple[int, str], tuple[float, ShownMarks | None]] = {}


class ShownRiderOut(Schema):
    """A rider on the map: where they are now for an editor, at their shown moment for a reader; what a reader is not
    told -- the moment under a delay by movement alone, the silence under any -- is left out."""

    registration: int
    fields: dict[str, str]  # what the event writes on a mark, by its ``mark_fields``
    lat: float
    lon: float
    at: int | None = None
    silent_s: int | None = None
    finished: bool
    stopped: bool = False  # a reader's: at the end of what is shown of them
    help: bool


class PositionsOut(Schema):
    as_of: int | None  # null until they are first built
    late_s: int
    moving_only: bool
    silent_after_s: int | None
    riders: list[ShownRiderOut]


class WayOut(Schema):
    """Each place is ``[lat, lon, moment]``, or ``[lat, lon]`` where no moments are given."""

    line: list[list[float]]
    points: list[list[float]]  # told since the line's end
    breaks: list[int]  # the line's places, by their number, that nothing is drawn to


class RiderWayOut(WayOut):
    registration: int
    fields: dict[str, str]


class HistoryOut(Schema):
    moments: bool
    riders: list[RiderWayOut]


def _as_built(answer: dict) -> JsonResponse:
    """An answer polled by any number of readers, given as it was built: not read over against its description each
    time, which the tests do."""
    return JsonResponse(answer, headers={"Cache-Control": "no-store"})


def _seen_event(user, competition_id: int) -> tuple[Competition, View]:
    competition = Competition.objects.filter(pk=competition_id).first()
    seen = view(user, competition) if competition is not None else NOTHING
    if competition is None or seen.level == Level.NONE:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found")
    return competition, seen


def _marks(competition: Competition, seen: View) -> ShownMarks | None:
    level = ShownLevel.EDITOR if seen.level == Level.EDITOR else ShownLevel.READER
    key = (competition.pk, level)
    now = time.monotonic()
    kept = _kept.get(key)
    if kept is None or kept[0] < now:
        row = ShownMarks.objects.filter(tracking__competition=competition, level=level).first()
        _kept[key] = kept = (now + SHOWN_KEPT_S, row)
    return kept[1]


@router.get(
    "/{competition_id}/tracking/positions",
    response=PositionsOut,
    auth=reader_auth,
    summary="Where the event's riders are",
)
def positions(request, competition_id: int):
    """Each rider the asker may see, where they are now (an editor) or at their shown moment (a reader), as the
    background thread last built it (R10)."""
    competition, seen = _seen_event(request.auth, competition_id)
    marks = _marks(competition, seen)
    # how long a rider is silent before the map marks them, as the event's page gives every reader (FR-037); none for
    # an editor's event not set up yet
    silent_after = (
        EventTracking.objects.filter(competition=competition).values_list("silent_after_s", flat=True).first()
    )
    return _as_built(
        {
            "as_of": int(marks.built_at.timestamp() * 1000) if marks else None,
            "late_s": seen.delay_s,
            "moving_only": seen.moving_only,
            "silent_after_s": silent_after,
            "riders": marks.riders if marks else [],
        }
    )


@router.get(
    "/{competition_id}/tracking/tracks/{registration}",
    response=WayOut,
    auth=reader_auth,
    summary="A rider's track as held",
)
def track(request, competition_id: int, registration: int):
    """The rider's thinned line, the positions ahead of it, and where no line is drawn; for a reader cut to their
    window and shown moment, without moments where ``positions`` gives none; 404 for a rider not given there."""
    competition, seen = _seen_event(request.auth, competition_id)
    found = Track.objects.filter(tracking__competition=competition, registration_id=registration).first()
    way = _way(found, line.lines([found])[found.pk], seen, _marks(competition, seen)) if found is not None else None
    if way is None:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found")
    return _as_built(way)


def _way(found: Track, held: list[line.Place], seen: View, marks: ShownMarks | None) -> dict | None:
    """The rider's line, ``held`` whole, as the asker may see it, None where it is not given them: an editor every
    position, a reader their window up to their shown moment."""
    if seen.level == Level.EDITOR:
        return _line_out(found, held, None, None, ahead_until=None, moments=True)
    until_ms = (marks.shown_at if marks else {}).get(str(found.registration_id))
    since_ms = (marks.opened_at if marks else {}).get(str(found.registration_id))
    if until_ms is None or since_ms is None:
        return None
    # both from the marks as built: the track's own opening is cleared while its analysis is set back (R10)
    until = datetime.fromtimestamp(until_ms / 1000, tz=UTC)
    since = datetime.fromtimestamp(since_ms / 1000, tz=UTC)
    ahead = None if seen.moving_only else until_ms
    return _line_out(found, held, since, until, ahead_until=ahead, moments=not seen.moving_only)


#: How long the riders' ways are given as they were made: with 300 riders they are 7 MB and the server's work for
#: seconds, the same for every reader of one level -- the map puts the places polled since on their ends (the
#: maintainer, 2026-12-24).
WAYS_KEPT_S = 60.0
#: A rider heard of after longer than this has ridden a stretch the kept ways lack: the map asks for them again at
#: once (tracking-map.js HOLE_MS), and only once.
HOLE_MS = 360_000
#: By event and view: until when, whom they give with which words and last moment, and the answer itself.
_ways_kept: dict[tuple[int, View], tuple[float, dict[int, tuple[dict, int]], bytes]] = {}
_making_ways = threading.Lock()


def _ways_serve(kept: dict[int, tuple[dict, int]], given: dict[int, tuple[dict, int]]) -> bool:
    """Whether the ways made for the riders ``kept`` serve those ``given``: no rider come, or given no more, or named
    otherwise, or back after a break."""
    return kept.keys() == given.keys() and all(
        kept[rider][0] == words and at - kept[rider][1] <= HOLE_MS for rider, (words, at) in given.items()
    )


@router.get(
    "/{competition_id}/tracking/history",
    response=HistoryOut,
    auth=reader_auth,
    summary="The riders' ways for the map's slider",
)
def history(request, competition_id: int, response: HttpResponse):
    """Each rider ``positions`` gives the asker, with their way as ``tracks`` gives it, at once: the map's time slider
    sets every mark where its rider was at a moment (issue #679); up to a minute old. A map late by movement alone
    gives no moments -- they would say where the riders are now --, so no slider: ``moments`` false and no riders."""
    response["Cache-Control"] = "no-store"
    competition, seen = _seen_event(request.auth, competition_id)
    if seen.moving_only and seen.level != Level.EDITOR:
        return {"moments": False, "riders": []}
    marks = _marks(competition, seen)
    given = {rider["registration"]: (rider["fields"], rider.get("at", 0)) for rider in marks.riders} if marks else {}
    with _making_ways:  # one ask makes them, those come meanwhile wait and take the same
        now = time.monotonic()
        kept = _ways_kept.get((competition.pk, seen))
        if kept is None or kept[0] < now or not _ways_serve(kept[1], given):
            for old in [key for key, (until, *_) in _ways_kept.items() if until < now]:
                del _ways_kept[old]
            answer = json.dumps({"moments": True, "riders": _ways(competition, seen, marks)}).encode()
            _ways_kept[competition.pk, seen] = kept = (now + WAYS_KEPT_S, given, answer)
    return HttpResponse(kept[2], content_type="application/json", headers={"Cache-Control": "no-store"})


def _ways(competition: Competition, seen: View, marks: ShownMarks | None) -> list[dict]:
    given = marks.riders if marks else []
    tracks = {
        track.registration_id: track
        for track in Track.objects.filter(
            tracking__competition=competition, registration_id__in=[rider["registration"] for rider in given]
        )
    }
    held = line.lines(tracks.values())
    riders = []
    for rider in given:
        found = tracks.get(rider["registration"])
        way = _way(found, held[found.pk], seen, marks) if found is not None else None
        if way is None:
            continue
        # the way ends where the mark stands: the mark may be a held piece's own last place, which the thinned line
        # need not keep and the positions ahead no longer hold -- 250 m behind it, the slider moved the rider back
        last = max((point[2] for point in way["line"] + way["points"]), default=None)
        if "at" in rider and (last is None or rider["at"] > last):
            way["points"].append([rider["lat"], rider["lon"], rider["at"]])
        riders.append({"registration": rider["registration"], "fields": rider["fields"], **way})
    return riders


def _line_out(found: Track, held: list[line.Place], since, until, *, ahead_until: int | None, moments: bool) -> dict:
    def point(lat, lon, at):
        return [lat, lon, at] if moments else [lat, lon]

    rows = line.between(held, until, since)
    if until is None:
        ahead = found.ahead  # an editor: every position told, now
    elif ahead_until is None:
        ahead = []  # by movement: nothing ahead of the track, which would say where the rider is now
    else:  # a reader: inside their window, never the way from home before it opened
        since_ms = int(since.timestamp() * 1000)
        ahead = [p for p in found.ahead if since_ms <= p["t"] <= ahead_until]
    return {
        "line": [point(r.lat, r.lon, int(r.moment.timestamp() * 1000)) for r in rows],
        "points": [point(p["lat"] / 1e6, p["lon"] / 1e6, p["t"]) for p in ahead],
        "breaks": [i for i, r in enumerate(rows) if r.after_gap],
    }


# -- The watch (editor) ------------------------------------------------------------------------------------------------


class WatchedPhoneOut(Schema):
    key: int
    source: str
    last_at: int | None


class WatchedFileOut(Schema):
    file: int
    name: str
    state: str
    reason: str
    overlap_s: int | None
    median_m: int | None


class WatchedRiderOut(Schema):
    registration: int | None  # null for a track whose entry is gone
    track: int | None
    name: str
    bib: str
    group: str
    last_piece_at: int | None
    newest_at: int | None
    silent_s: int | None
    silent: bool  # for longer than the event lets one be
    missing: list[list[int]]  # from when to when no piece has come
    battery: int | None
    phones: list[WatchedPhoneOut]
    finished: bool
    whole: bool
    help: bool
    hidden: bool
    mocked: int
    files: list[WatchedFileOut]


@router.get(
    "/{competition_id}/tracking/riders",
    response=list[WatchedRiderOut],
    auth=member_auth,
    summary="The event's riders as their editor watches",
)
def watch_riders(request, competition_id: int, response: HttpResponse):
    """Every entry with a key or a track, and every track whose entry is gone; the silent first (US7)."""
    response["Cache-Control"] = "no-store"
    competition = _edited_event(request.auth, competition_id)
    tracking = EventTracking.objects.filter(competition=competition).first()
    return watch.riders(tracking) if tracking is not None else []


def _edited_track(request, competition_id: int, registration: int) -> Track:
    competition = _edited_event(request.auth, competition_id)
    found = Track.objects.filter(tracking__competition=competition, registration_id=registration).first()
    if found is None:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found")
    return found


@router.post(
    "/{competition_id}/tracking/tracks/{registration}/hide",
    response={HTTPStatus.NO_CONTENT: None},
    auth=member_auth,
    summary="Take a rider out of what readers are given",
)
def hide_rider(request, competition_id: int, registration: int):
    """For a rider who left the course and rides home with the app on: mark and track alike (R10)."""
    Track.objects.filter(pk=_edited_track(request, competition_id, registration).pk).update(hidden_at=timezone.now())
    shown.ask(competition_id)
    return HTTPStatus.NO_CONTENT, None


@router.delete(
    "/{competition_id}/tracking/tracks/{registration}/hide",
    response={HTTPStatus.NO_CONTENT: None},
    auth=member_auth,
    summary="Put a rider back into what readers are given",
)
def show_rider(request, competition_id: int, registration: int):
    Track.objects.filter(pk=_edited_track(request, competition_id, registration).pk).update(hidden_at=None)
    shown.ask(competition_id)
    return HTTPStatus.NO_CONTENT, None


@router.delete(
    "/{competition_id}/tracking/keys/{key_id}",
    response={HTTPStatus.NO_CONTENT: None},
    auth=member_auth,
    summary="Take a rider's phone key back",
)
def revoke_rider_key(request, competition_id: int, key_id: int):
    competition = _edited_event(request.auth, competition_id)
    key = TrackerKey.objects.filter(pk=key_id, registration__competition=competition, revoked_at__isnull=True).first()
    if key is None:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found")
    keys.revoke(key)
    return HTTPStatus.NO_CONTENT, None


# -- Calls for help (R12) ----------------------------------------------------------------------------------------------


class HelpCallOut(Schema):
    id: int
    registration: int | None  # null once the entry is deleted
    event: int
    event_title: str
    name: str
    bib: str
    at: int
    lat: float | None
    lon: float | None
    place_at: int | None  # when the rider was there
    received_at: int
    called_off_at: int | None
    answered_at: int | None
    answered_by: str


@router.get(
    "/{competition_id}/tracking/help",
    response=list[HelpCallOut],
    auth=member_auth,
    summary="The event's calls for help, open first",
)
def event_calls(request, competition_id: int, response: HttpResponse):
    response["Cache-Control"] = "no-store"
    competition = _edited_event(request.auth, competition_id)
    tracking = EventTracking.objects.filter(competition=competition).first()
    return help_calls.of_event(tracking) if tracking is not None else []


@router.post(
    "/{competition_id}/tracking/help/{call_id}/answer",
    response={HTTPStatus.NO_CONTENT: None},
    auth=member_auth,
    summary="Mark a call for help answered",
)
def answer_call(request, competition_id: int, call_id: int):
    competition = _edited_event(request.auth, competition_id)
    call = HelpCall.objects.filter(pk=call_id, track__tracking__competition=competition).first()
    if call is None:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found")
    help_calls.answer(call, request.auth)
    return HTTPStatus.NO_CONTENT, None


@member_router.get(
    "/help/open",
    response=list[HelpCallOut],
    auth=member_auth,
    summary="The open calls for help of the events the asker may edit",
)
def open_calls(request, response: HttpResponse):
    response["Cache-Control"] = "no-store"
    return help_calls.open_for(request.auth)


# -- A rider's track file (R13) ----------------------------------------------------------------------------------------


@router.post(
    "/{competition_id}/tracking/tracks/{registration}/file",
    auth=member_auth,
    summary="Upload a rider's track file; it is read in the background",
)
def upload_file(request, competition_id: int, registration: int, file: UploadedFile = File(...)):  # noqa: B008
    competition = _edited_event(request.auth, competition_id)
    entry = CompetitionRegistration.objects.filter(pk=registration, competition=competition).first()
    if entry is None:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found")
    if entry.user_id is None:
        raise HttpError(HTTPStatus.CONFLICT, "A rider without an account is outside timing by tracks")
    if entry.is_rejected:
        raise HttpError(HTTPStatus.CONFLICT, "A rejected entry is outside timing by tracks")
    if (file.size or 0) > files.MAX_BYTES:
        raise HttpError(HTTPStatus.BAD_REQUEST, f"The file is too large (max {files.MAX_BYTES} bytes)")
    if not has_room(file.size or 0):
        raise HttpError(HTTPStatus.INSUFFICIENT_STORAGE, "The site's disk is nearly full")
    tracking, _ = EventTracking.objects.get_or_create(competition=competition)
    found, _ = Track.objects.get_or_create(tracking=tracking, registration=entry, defaults={"user_id": entry.user_id})
    source = files.take(found, file, file.name or "")
    return {"file": source.pk, "result": source.file_state, "reason": source.file_reason}


def _file_of(request, competition_id: int, registration: int, file_id: int) -> TrackSource:
    competition = _edited_event(request.auth, competition_id)
    source = TrackSource.objects.filter(
        pk=file_id, kind=SourceKind.FILE, track__tracking__competition=competition, track__registration_id=registration
    ).first()
    if source is None:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found")
    return source


@router.post(
    "/{competition_id}/tracking/tracks/{registration}/file/{file_id}/replace",
    auth=member_auth,
    summary="The organizer's yes for a file that differs: it replaces the track for the time it covers",
)
def replace_file(request, competition_id: int, registration: int, file_id: int):
    source = _file_of(request, competition_id, registration, file_id)
    if source.file_state != FileState.DIFFERS:
        raise HttpError(HTTPStatus.CONFLICT, "Only a file that differs waits for a yes")
    files.replace(source)
    return {"file": source.pk, "result": source.file_state, "reason": ""}


@router.delete(
    "/{competition_id}/tracking/tracks/{registration}/file/{file_id}",
    response={HTTPStatus.NO_CONTENT: None},
    auth=member_auth,
    summary="Drop a rider's track file",
)
def drop_file(request, competition_id: int, registration: int, file_id: int):
    files.drop(_file_of(request, competition_id, registration, file_id))
    return HTTPStatus.NO_CONTENT, None
