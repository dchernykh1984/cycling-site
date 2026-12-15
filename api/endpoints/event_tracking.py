"""Timing by tracks: an event's settings, for those who may edit it (issue #447, contracts/event-tracking-api.md).

Base ``/api/v1/competitions/{id}/tracking/``; 404 for an event the asker may not edit.
"""

from http import HTTPStatus

from django.db import transaction
from ninja import Router, Schema
from ninja.errors import HttpError

from api.auth import member_auth
from calendar_app.models import Competition
from calendar_app.visibility import can_manage_or_own
from tracking.forms import TrackingSettingsForm, settings_of
from tracking.models import EventTracking

router = Router(tags=["tracking"])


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
