"""Calls for help (issue #447, research R12): who is told, and how. One who may edit an event whose keys can still bring
a call -- until a week after its last day and margin -- has a banner on every page, also when timing by tracks was
switched off before the call came."""

import datetime
import enum
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db.models import F, Q
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import formats, timezone, translation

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


class Mail(enum.Enum):
    """The mails a call sends its event's author (FR-046), each once, by the field that marks it sent: the call; a
    newer place, when the call's mail told none or an old one; its calling off, when the call's mail went."""

    CALL = "mailed_at"
    NEWER = "remailed_at"
    OFF = "off_mailed_at"


#: How a moment is written on the event's clock: in the mail, and on the settings page as the cabinet writes dates --
#: with the clock named (its offset, or UTC for an event whose place has no zone), so no one reads it as their own.
MAIL_MOMENT = "%Y-%m-%d %H:%M %Z"
PAGE_MOMENT = "%d.%m.%Y %H:%M %Z"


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
    # whether they may edit it first: it needs no query, while an event's end reads its place's zone
    return [t for t in candidates if can_manage_or_own(user, t.competition) and now <= ends_at(t)]


def banner(user) -> list[dict] | None:
    """What a page's calls banner starts with, drawn with the page so that nothing moves once it is (principle 5):
    None for a member no event's call can reach -- the page carries no banner --, else the open calls of the events
    they may edit, each with its moment on the reader's clock."""
    events = _events_listening(user)
    if not events:
        return None
    rows = _open(events)
    today = timezone.localdate()
    for row in rows:
        moment = timezone.localtime(datetime.datetime.fromtimestamp(row["at"] / 1000, tz=datetime.UTC))
        row["when"] = formats.date_format(moment, "H:i" if moment.date() == today else "j E H:i")
    return rows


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
    return _open(_events_listening(user))


def _open(events: list[EventTracking]) -> list[dict]:
    found = HelpCall.objects.filter(
        track__tracking__in=events, called_off_at__isnull=True, answered_at__isnull=True
    ).order_by("at")
    return _dicts(found)


def answer(call: HelpCall, user) -> None:
    """An editor's answer: the call's mark goes from what readers are given, after the event's days too."""
    if call.answered_at is None:
        call.answered_at, call.answered_by = timezone.now(), user
        call.save(update_fields=["answered_at", "answered_by"])
        EventTracking.objects.filter(pk=call.track.tracking_id).update(shown_asked_at=timezone.now())


def mail_calls() -> int:
    """Each call not mailed yet sent to its event's author, in their language, once (FR-046), with the place it has
    and that place's time; tried again next round if the mail does not go. An event with no author has no one to mail:
    the call stays on the administrators' banner. A call its rider called off before its mail raises no alarm; one
    called off after it sends that it was called off. A call whose mail told no place, or one older than a minute at
    the press, sends one more mail when a newer place comes, while it is open. Returns how many went."""
    sent = 0
    related = ("track__registration", "track__tracking__competition__submitted_by", "track__user")
    for call in HelpCall.objects.filter(mailed_at__isnull=True).select_related(*related):
        if call.called_off_at is not None:
            # pressed and called off before a mail could go: the page lists it, called off; no alarm, nor its end
            HelpCall.objects.filter(pk=call.pk).update(mailed_at=timezone.now(), off_mailed_at=timezone.now())
            continue
        if _send(call, Mail.CALL):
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
        if _send(call, Mail.NEWER):
            HelpCall.objects.filter(pk=call.pk).update(remailed_at=timezone.now())
            sent += 1
    off = HelpCall.objects.filter(mailed_at__isnull=False, off_mailed_at__isnull=True, called_off_at__isnull=False)
    for call in off.select_related(*related):
        if _send(call, Mail.OFF):
            HelpCall.objects.filter(pk=call.pk).update(off_mailed_at=timezone.now())
            sent += 1
    return sent


def _send(call: HelpCall, kind: Mail) -> bool:
    """Mails ``call`` to its event's author: True when it went; False when it did not -- tried again next round -- or
    when there is no one to send it to, which is marked done so that it is not tried again."""
    author = call.track.tracking.competition.submitted_by
    if author is None or not author.email or not author.is_active:  # an account switched off reads no mail
        HelpCall.objects.filter(pk=call.pk).update(**{kind.value: timezone.now()})
        return False
    try:
        send_mail(*_mail(call, author, kind), settings.DEFAULT_FROM_EMAIL, [author.email], fail_silently=False)
    except Exception:
        logger.warning("the call for help %s could not be mailed; tried again next round", call.pk, exc_info=True)
        return False
    return True


def _mail(call: HelpCall, author, kind: Mail = Mail.CALL) -> tuple[str, str]:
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
            "newer": kind is Mail.NEWER,
            "called_off": kind is Mail.OFF,
            "lat": call.lat,
            "lon": call.lon,
            "links": point_links(call.lat, call.lon, row["name"]) if call.lat is not None else [],
            "settings_url": f"{base}{reverse('tracking_settings', args=[event.pk])}#tracking-help",
        }
        subject = " ".join(render_to_string("tracking/mail/help_subject.txt", context).split())
        body = render_to_string("tracking/mail/help_body.txt", context)
    return subject, body
