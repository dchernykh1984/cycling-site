"""Timing by tracks (issue #447, contracts/event-tracking-api.md): an event's settings, for those who may edit it,
under ``/api/v1/competitions/{id}/tracking/``; and a member's own phones' keys, under ``/api/v1/tracking/``.
404 for an event the asker may not edit, or not see.
"""

from datetime import datetime
from http import HTTPStatus

from django.db import transaction
from django.forms.models import model_to_dict
from django.http import HttpResponse
from django.utils import timezone
from ninja import Router, Schema
from ninja.errors import HttpError
from pydantic import Field

from api.auth import member_auth
from calendar_app.models import Competition
from calendar_app.visibility import can_manage_or_own
from registrations.models import CompetitionRegistration
from tracking import crossings, keys
from tracking.forms import GATE_FIELDS, GATE_WORDS, GateForm, TrackingSettingsForm, gate_dict, settings_of
from tracking.models import GROUP_STARTS_POINT, EventTracking, Gate, Track, TrackerKey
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
            "created_at": key.created_at,
            "used_at": key.used_at,
        }
        for key in _own_keys(request.auth)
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


@router.get("/{competition_id}/tracking/gates", response=list[GateOut], auth=member_auth, summary="An event's gates")
def list_gates(request, competition_id: int, response: HttpResponse):
    response["Cache-Control"] = "no-store"
    competition = _edited_event(request.auth, competition_id)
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
    return HTTPStatus.CREATED, gate_dict(_save_gate(competition, Gate(), payload))


@router.patch("/{competition_id}/tracking/gates/{gate_id}", response=GateOut, auth=member_auth, summary="Change a gate")
def change_gate(request, competition_id: int, gate_id: int, payload: GateIn):
    competition, gate = _event_gate(request, competition_id, gate_id)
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
