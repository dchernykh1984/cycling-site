"""Calls for help (issue #447, research R12): who is told, and how. One who may edit an event whose keys can still bring
a call -- until a week after its last day and margin -- has a banner on every page, also when timing by tracks was
switched off before the call came."""

import datetime

from django.utils import timezone

from calendar_app.visibility import can_manage_or_own
from event_photos.models import IssuedBib

from .keys import ends_at
from .models import EventTracking, HelpCall

#: The events looked at for the banner: those whose last day is this recent, the keys' own span and more.
_RECENT = datetime.timedelta(days=10)


def _events_listening(user) -> list[EventTracking]:
    """The events ``user`` may edit whose keys can still bring a call."""
    if not user.is_authenticated:
        return []
    since = timezone.localdate() - _RECENT
    candidates = EventTracking.objects.filter(competition__is_deleted=False).select_related("competition")
    candidates = candidates.filter(competition__date_start__gte=since) | candidates.filter(
        competition__date_end__gte=since
    )
    now = timezone.now()
    return [t for t in candidates if now <= ends_at(t) and can_manage_or_own(user, t.competition)]


def listens(user) -> bool:
    return bool(_events_listening(user))


def call_dict(call: HelpCall, bibs: dict[int, str]) -> dict:
    entry = call.track.registration
    return {
        "id": call.pk,
        "registration": entry.pk if entry is not None else None,
        "event": call.track.tracking.competition_id,
        "event_title": call.track.tracking.competition.title,
        "name": entry.display_name if entry is not None else call.track.user.get_full_name(),
        "bib": bibs.get(entry.pk, "") if entry is not None else "",
        "at": int(call.at.timestamp() * 1000),
        "lat": call.lat,
        "lon": call.lon,
        "received_at": int(call.received_at.timestamp() * 1000),
        "called_off_at": int(call.called_off_at.timestamp() * 1000) if call.called_off_at else None,
        "answered_at": int(call.answered_at.timestamp() * 1000) if call.answered_at else None,
        "answered_by": call.answered_by.get_full_name() if call.answered_by else "",
    }


def _dicts(found) -> list[dict]:
    found = list(
        found.select_related("track__registration", "track__tracking__competition", "track__user", "answered_by")
    )
    entries = [c.track.registration_id for c in found if c.track.registration_id]
    bibs = dict(
        IssuedBib.objects.filter(registration_id__in=entries, state=IssuedBib.State.ACTIVE).values_list(
            "registration_id", "bib"
        )
    )
    return [call_dict(c, bibs) for c in found]


def of_event(tracking: EventTracking) -> list[dict]:
    """The event's calls, open first, then the newest."""
    found = HelpCall.objects.filter(track__tracking=tracking)
    rows = _dicts(found)
    return sorted(rows, key=lambda r: (r["called_off_at"] is not None or r["answered_at"] is not None, -r["at"]))


def open_for(user) -> list[dict]:
    """The open calls of the events ``user`` may edit: what the banner shows."""
    events = _events_listening(user)
    found = HelpCall.objects.filter(
        track__tracking__in=events, called_off_at__isnull=True, answered_at__isnull=True
    ).order_by("at")
    return _dicts(found)


def answer(call: HelpCall, user) -> None:
    if call.answered_at is None:
        call.answered_at, call.answered_by = timezone.now(), user
        call.save(update_fields=["answered_at", "answered_by"])
