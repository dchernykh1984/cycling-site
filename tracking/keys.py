"""A phone's key (issue #447, research R2, contracts/tracker-api.md): a one-time code, its exchange, the key's life.

The code comes from the event page's button or its scanned code (no challenge), or from the app's own sign-in (a PKCE
challenge, S256), and lives five minutes, as the desktop app's (``trainer.app_tokens``). Only hashes are kept.
"""

import datetime
import enum
import hmac
import re
import secrets

from django.db import transaction
from django.utils import timezone

from registrations.models import CompetitionRegistration
from trainer.app_tokens import APP_CODE_LIFETIME, VERIFIER, digest, s256

from .models import EventTracking, TrackerCode, TrackerKey

#: A key ends this long after its event's window, the window worked out when it is used: a call for help is heard
#: until then.
KEY_AFTER_EVENT = datetime.timedelta(days=7)
#: Its last use is written at most this often: a phone sends every minute.
KEY_USE_EVERY = datetime.timedelta(minutes=15)
#: The phone's own id: 32 lowercase hex digits.
INSTALLATION = re.compile(r"[0-9a-f]{32}")
#: The app's own random word for one sign-in, given back in its return link: the app sends its verifier only with a
#: code that carries it, as the page's button gives a code with none (research R2).
STATE = re.compile(r"[A-Za-z0-9_-]{16,128}")


class Refusal(enum.Enum):
    """Why an entry gets no code."""

    NOT_OWN = enum.auto()  # not the member's own entry, or its event is not open to them
    REJECTED = enum.auto()
    OFF = enum.auto()  # the event has timing by tracks off
    OVER = enum.auto()  # its keys would end at once


def refusal(user, entry: CompetitionRegistration) -> Refusal | None:
    """Whether a member may have a code for an entry (FR-003, FR-011): their own, not rejected, in an event they may
    open that has timing by tracks on and is not over."""
    from calendar_app.visibility import can_open

    if entry.user_id != user.pk or not can_open(user, entry.competition):
        return Refusal.NOT_OWN
    if entry.is_rejected:
        return Refusal.REJECTED
    tracking = EventTracking.objects.filter(competition_id=entry.competition_id, enabled=True).first()
    if tracking is None:
        return Refusal.OFF
    if timezone.now() > ends_at(tracking):
        return Refusal.OVER
    return None


def sending_entries(user, competition=None) -> list[CompetitionRegistration]:
    """The member's entries that may have a code -- in one event, or in every event with timing by tracks on."""
    if not user.is_authenticated:
        return []
    entries = CompetitionRegistration.objects.filter(
        user=user, is_rejected=False, competition__tracking__enabled=True, competition__is_deleted=False
    ).select_related("competition", "category")
    if competition is not None:
        entries = entries.filter(competition=competition)
    return [entry for entry in entries.order_by("competition__date_start", "pk") if refusal(user, entry) is None]


def issue_code(user, registration, challenge: str = "") -> str:
    """A one-time code for the member's own entry; the caller has checked the entry and the challenge. Codes never
    exchanged leave as each new one comes, their lifetime past."""
    TrackerCode.objects.filter(created_at__lt=timezone.now() - APP_CODE_LIFETIME).delete()
    code = secrets.token_urlsafe(32)
    TrackerCode.objects.create(user=user, registration=registration, digest=digest(code), challenge=challenge)
    return code


def exchange(code: str, installation: str, verifier: str = "") -> tuple[str, TrackerKey] | None:
    """The key for a code, once: within its lifetime, with the verifier its challenge was made from (none for a code
    the page gave), for an event with timing by tracks on. The phone's earlier key for that entry is replaced."""
    if not INSTALLATION.fullmatch(installation or ""):
        return None
    with transaction.atomic():
        found = (
            TrackerCode.objects.select_for_update()
            .select_related("registration__competition")
            .filter(digest=digest(code or ""))
            .first()
        )
        if found is None:
            return None
        found.delete()  # one exchange, right or wrong: a guessed verifier gets no second try
        if timezone.now() - found.created_at > APP_CODE_LIFETIME or not _verified(found.challenge, verifier):
            return None
        if not EventTracking.objects.filter(competition_id=found.registration.competition_id, enabled=True).exists():
            return None
        TrackerKey.objects.filter(registration=found.registration, installation=installation).delete()
        secret = secrets.token_urlsafe(32)
        key = TrackerKey.objects.create(
            user=found.user, registration=found.registration, digest=digest(secret), installation=installation
        )
    return secret, key


def _verified(challenge: str, verifier: str) -> bool:
    if not challenge:
        return not verifier
    return bool(VERIFIER.fullmatch(verifier or "")) and hmac.compare_digest(s256(verifier), challenge)


def ends_at(tracking: EventTracking) -> datetime.datetime:
    """When the event's keys stop sending."""
    return tracking.window()[1] + KEY_AFTER_EVENT


def find(secret: str) -> TrackerKey | None:
    """A key still good: not taken back, its member active, its event not over a week ago. An event deleted, hidden
    or sent back to review still takes the calls; its pieces wait (the contract)."""
    key = (
        TrackerKey.objects.select_related("user", "registration__competition__tracking")
        .filter(digest=digest(secret or ""), revoked_at__isnull=True)
        .first()
    )
    if key is None or not key.user.is_active:
        return None
    event = key.registration.competition
    try:
        tracking = event.tracking
    except EventTracking.DoesNotExist:
        return None
    if timezone.now() > ends_at(tracking):
        return None
    return key


def still_sending(user) -> list[TrackerKey]:
    """The member's keys that still send, as ``find`` takes them: not taken back, their event's tracks still taken.
    A key a week past its event's end sends nothing, and is listed no more."""
    now = timezone.now()
    found = TrackerKey.objects.filter(user=user, revoked_at__isnull=True).select_related(
        "registration__competition__tracking"
    )
    live = []
    for key in found:
        try:
            tracking = key.registration.competition.tracking
        except EventTracking.DoesNotExist:
            continue
        if now <= ends_at(tracking):
            live.append(key)
    return live


def touch(key: TrackerKey) -> None:
    now = timezone.now()
    if key.used_at is None or now - key.used_at >= KEY_USE_EVERY:
        TrackerKey.objects.filter(pk=key.pk).update(used_at=now)
        key.used_at = now


def revoke(key: TrackerKey) -> None:
    TrackerKey.objects.filter(pk=key.pk, revoked_at__isnull=True).update(revoked_at=timezone.now())
