"""Timing by tracks (issue #447, contracts/event-tracking-api.md): an event's settings, for those who may edit it,
under ``/api/v1/competitions/{id}/tracking/``; and a member's own phones' keys, under ``/api/v1/tracking/``.
404 for an event the asker may not edit, or not see.
"""

from datetime import datetime
from http import HTTPStatus

from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from ninja import Router, Schema
from ninja.errors import HttpError

from api.auth import member_auth
from calendar_app.models import Competition
from calendar_app.visibility import can_manage_or_own, can_open
from registrations.models import CompetitionRegistration
from tracking import keys
from tracking.forms import TrackingSettingsForm, settings_of
from tracking.models import EventTracking, TrackerKey

router = Router(tags=["tracking"])
member_router = Router(tags=["tracking"])


class TrackingOut(Schema):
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
    audience: str | None = None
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
    return settings_of(_tracking(_edited_event(request.auth, competition_id)))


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
        return settings_of(form.save())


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
    competition = Competition.objects.filter(pk=competition_id).first()
    if competition is None or not can_open(request.auth, competition):
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found")
    entry = CompetitionRegistration.objects.filter(
        pk=payload.registration, competition=competition, user=request.auth
    ).first()
    if entry is None:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found")
    if entry.is_rejected:
        raise HttpError(HTTPStatus.FORBIDDEN, "The entry is rejected")
    tracking = EventTracking.objects.filter(competition=competition, enabled=True).first()
    if tracking is None:
        raise HttpError(HTTPStatus.CONFLICT, "Timing by tracks is off for this event")
    if timezone.now() > keys.ends_at(tracking):
        raise HttpError(HTTPStatus.CONFLICT, "The event is over")
    return {"code": keys.issue_code(request.auth, entry)}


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
