"""Calls for help (issue #447, research R12): who is told, and how. One who may edit an event whose keys can still bring
a call -- until a week after its last day and margin -- has a banner on every page, also when timing by tracks was
switched off before the call came."""

import datetime
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db.models import F, Q
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation

from calendar_app.visibility import can_manage_or_own
from event_photos.bindings import line_bibs
from locations.maps import point_links

from .keys import ends_at
from .models import EventTracking, HelpCall

logger = logging.getLogger(__name__)

#: The events looked at for the banner: those whose last day is this recent, the keys' own span and more.
_RECENT = datetime.timedelta(days=10)

#: A place older than this at the press is an old one: a newer place, once the mail has told it, sends one more.
FRESH_PLACE = datetime.timedelta(minutes=1)

#: How a moment is written on the event's clock: in the mail, and on the settings page as the cabinet writes dates.
MAIL_MOMENT = "%Y-%m-%d %H:%M"
PAGE_MOMENT = "%d.%m.%Y %H:%M"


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
        "place_at": int(call.place_at.timestamp() * 1000) if call.place_at else None,
        "received_at": int(call.received_at.timestamp() * 1000),
        "called_off_at": int(call.called_off_at.timestamp() * 1000) if call.called_off_at else None,
        "answered_at": int(call.answered_at.timestamp() * 1000) if call.answered_at else None,
        "answered_by": call.answered_by.get_full_name() if call.answered_by else "",
    }


def clock(ms: int | None, zone, form: str) -> str:
    """A moment in milliseconds written in ``form`` on the event's clock -- a place may be from another day --;
    nothing for no moment."""
    if ms is None:
        return ""
    return timezone.localtime(datetime.datetime.fromtimestamp(ms / 1000, tz=datetime.UTC), zone).strftime(form)


def _dicts(found) -> list[dict]:
    found = list(
        found.select_related("track__registration", "track__tracking__competition", "track__user", "answered_by")
    )
    entries = [c.track.registration_id for c in found if c.track.registration_id]
    bibs = line_bibs(registration_id__in=entries)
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


def mail_calls() -> int:
    """Each call not mailed yet sent to its event's author, in their language, once (FR-046), with the place it has
    and that place's time; tried again next round if the mail does not go. An event with no author has no one to mail:
    the call stays on the administrators' banner. A call whose mail told no place, or one older than a minute at the
    press, sends one more mail when a newer place comes, while it is open. Returns how many went."""
    sent = 0
    related = ("track__registration", "track__tracking__competition__submitted_by", "track__user")
    for call in HelpCall.objects.filter(mailed_at__isnull=True).select_related(*related):
        if _send(call, newer=False):
            HelpCall.objects.filter(pk=call.pk).update(mailed_at=timezone.now(), mailed_place_at=call.place_at)
            sent += 1
    newer = HelpCall.objects.filter(
        mailed_at__isnull=False,
        remailed_at__isnull=True,
        place_at__isnull=False,
        called_off_at__isnull=True,
        answered_at__isnull=True,
    ).filter(
        Q(mailed_place_at__isnull=True)
        | Q(mailed_place_at__lt=F("at") - FRESH_PLACE, place_at__gt=F("mailed_place_at"))
    )
    for call in newer.select_related(*related):
        if _send(call, newer=True):
            HelpCall.objects.filter(pk=call.pk).update(remailed_at=timezone.now())
            sent += 1
    return sent


def _send(call: HelpCall, *, newer: bool) -> bool:
    """Mails ``call`` to its event's author: True when it went; False when it did not -- tried again next round -- or
    when there is no one to send it to, which is marked done so that it is not tried again."""
    author = call.track.tracking.competition.submitted_by
    if author is None or not author.email:
        stamp = {"remailed_at": timezone.now()} if newer else {"mailed_at": timezone.now()}
        HelpCall.objects.filter(pk=call.pk).update(**stamp)
        return False
    try:
        send_mail(*_mail(call, author, newer=newer), settings.DEFAULT_FROM_EMAIL, [author.email], fail_silently=False)
    except Exception:
        logger.warning("the call for help %s could not be mailed; tried again next round", call.pk, exc_info=True)
        return False
    return True


def _mail(call: HelpCall, author, *, newer: bool = False) -> tuple[str, str]:
    event = call.track.tracking.competition
    entry = call.track.registration
    with translation.override(author.preferred_language or settings.LANGUAGE_CODE):
        bibs = line_bibs(registration=entry)
        row = call_dict(call, bibs)
        base = settings.SITE_BASE_URL.rstrip("/")
        context = {
            "name": row["name"],
            "bib": row["bib"],
            "event": event.title,
            "when": timezone.localtime(call.at, event.timezone).strftime(MAIL_MOMENT),
            "place_when": clock(row["place_at"], event.timezone, MAIL_MOMENT),
            "newer": newer,
            "lat": call.lat,
            "lon": call.lon,
            "links": point_links(call.lat, call.lon, row["name"]) if call.lat is not None else [],
            "settings_url": f"{base}{reverse('tracking_settings', args=[event.pk])}#tracking-help",
        }
        subject = " ".join(render_to_string("tracking/mail/help_subject.txt", context).split())
        body = render_to_string("tracking/mail/help_body.txt", context)
    return subject, body
