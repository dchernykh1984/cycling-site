"""A phone's key (issue #447, research R2, contracts/tracker-api.md): a one-time code, its exchange, the key's life.

The code comes from the event page's button or its scanned code (no challenge), or from the app's own sign-in (a PKCE
challenge, S256), and lives five minutes, as the desktop app's (``trainer.app_tokens``). Only hashes are kept.

The app's sign-in to the member's account (the maintainer, 2026-12-20) gets a code with no entry, exchanged with its
verifier for the account's token: the app lists the member's entries with it and gets a key for one, the nearest
taken by itself.
"""

import dataclasses
import datetime
import enum
import hmac
import re
import secrets

from django.db import transaction
from django.utils import timezone

from registrations.models import CompetitionRegistration
from trainer.app_tokens import APP_CODE_LIFETIME, VERIFIER, digest, s256

from .models import EventTracking, TrackerAccount, TrackerCode, TrackerKey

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
#: The sign-in's word, from the app since its account sign-in, that it signs in to the account, not to one entry: an
#: older app, sending none, still chooses an entry on the page.
ACCOUNT_SIGN_IN = "account"


class Refusal(enum.Enum):
    """Why an entry gets no code."""

    NOT_OWN = enum.auto()  # not the member's own entry, or its event is not open to them
    REJECTED = enum.auto()
    OFF = enum.auto()  # the event has timing by tracks off
    OVER = enum.auto()  # its keys would end at once
    # the phone's key for the entry was taken back -- by its member or the event's editor --: the account does not
    # give it again by itself; the event page's button, the member's own word, does (review)
    REVOKED = enum.auto()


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
    ).select_related("competition__tracking", "competition__location", "category")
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
            # the code's own row locked: its entry is joined from the side a code with none leaves empty
            TrackerCode.objects.select_for_update(of=("self",))
            .select_related("registration__competition")
            # the account's code, which has no entry, is not taken here, nor spent: its token is its own exchange's
            .filter(digest=digest(code or ""), registration__isnull=False)
            .first()
        )
        registration = found.registration if found is not None else None
        if found is None or registration is None:  # the second never: the filter above, which mypy cannot see
            return None
        found.delete()  # one exchange, right or wrong: a guessed verifier gets no second try
        if timezone.now() - found.created_at > APP_CODE_LIFETIME or not _verified(found.challenge, verifier):
            return None
        if not EventTracking.objects.filter(competition_id=registration.competition_id, enabled=True).exists():
            return None
        TrackerKey.objects.filter(registration=registration, installation=installation).delete()
        secret = secrets.token_urlsafe(32)
        key = TrackerKey.objects.create(
            user=found.user, registration=registration, digest=digest(secret), installation=installation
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


def forget(user) -> bool:
    """Every phone of the member's let go at once, its keys, its sign-in and the codes on their way; whether there was
    any. A key taken back by hand keeps its mark: the account gives that phone no new one by itself."""
    TrackerCode.objects.filter(user=user).delete()
    phones, _each = TrackerAccount.objects.filter(user=user).delete()
    keys, _each = TrackerKey.objects.filter(user=user, revoked_at__isnull=True).delete()
    return bool(phones or keys)


# -- The app signed in to the account (the maintainer, 2026-12-20) ----------------------------------------------------


def issue_account_code(user, challenge: str) -> str:
    """A one-time code for the app's sign-in to the member's account, its PKCE challenge always: the caller checked
    it."""
    TrackerCode.objects.filter(created_at__lt=timezone.now() - APP_CODE_LIFETIME).delete()
    code = secrets.token_urlsafe(32)
    TrackerCode.objects.create(user=user, registration=None, digest=digest(code), challenge=challenge)
    return code


def exchange_account(code: str, installation: str, verifier: str) -> tuple[str, TrackerAccount] | None:
    """The account's token for its code, once: within its lifetime and with the verifier its challenge was made
    from. A key's code is not taken here, nor spent; the phone's earlier sign-in is replaced."""
    if not INSTALLATION.fullmatch(installation or "") or not VERIFIER.fullmatch(verifier or ""):
        return None
    with transaction.atomic():
        found = (
            TrackerCode.objects.select_for_update()
            .select_related("user")
            .filter(digest=digest(code or ""), registration__isnull=True)
            .first()
        )
        if found is None:
            return None
        found.delete()  # one exchange, right or wrong
        fresh = timezone.now() - found.created_at <= APP_CODE_LIFETIME
        if not (fresh and found.challenge and found.user.is_active and _verified(found.challenge, verifier)):
            return None
        secret = secrets.token_urlsafe(32)
        # the phone's earlier sign-in replaced in one step: two of its sign-ins at once both found none to replace,
        # and the second broke the one-a-phone rule with a 500 (review); Django's update_or_create takes that race
        account, _made = TrackerAccount.objects.update_or_create(
            installation=installation,
            defaults={"user": found.user, "digest": digest(secret), "created_at": timezone.now(), "used_at": None},
        )
    return secret, account


def find_account(secret: str) -> TrackerAccount | None:
    """The account's token while its member is active and nobody took it back."""
    account = TrackerAccount.objects.select_related("user").filter(digest=digest(secret or "")).first()
    return account if account is not None and account.user.is_active else None


def touch_account(account: TrackerAccount) -> None:
    now = timezone.now()
    if account.used_at is None or now - account.used_at >= KEY_USE_EVERY:
        TrackerAccount.objects.filter(pk=account.pk).update(used_at=now)
        account.used_at = now


def _revoked(registration, installation: str) -> bool:
    return TrackerKey.objects.filter(
        registration=registration, installation=installation, revoked_at__isnull=False
    ).exists()


@dataclasses.dataclass(frozen=True)
class Coming:
    """An entry the app may send for, its event's window and the day now is in its zone worked out once: each
    working-out walks the event's place for its zone, and the list did it five times an entry (review)."""

    entry: CompetitionRegistration
    opens: datetime.datetime
    closes: datetime.datetime
    today: datetime.date


def coming_entries(user, installation: str = "") -> list[Coming]:
    """The member's entries the app may send for whose window has not closed, the soonest first: an event over
    lists nothing, though its keys still take its calls a week; nor one whose key the phone had taken back."""
    now = timezone.now()
    found = []
    for entry in sending_entries(user):
        event = entry.competition
        zone = event.timezone
        opens, closes = event.tracking.window(zone)
        if now <= closes and not (installation and _revoked(entry, installation)):
            found.append(Coming(entry, opens, closes, now.astimezone(zone).date()))
    return sorted(found, key=lambda coming: (coming.opens, coming.entry.pk))


def nearest(entries: list[Coming]) -> Coming | None:
    """The entry the app takes by itself (the maintainer, 2026-12-20): the one whose event is today, its days in its
    own zone; else one that ended yesterday, its window still open -- a brevet through midnight, its rider still on
    the course (review) -- while no later one's window has opened: then the member chooses between them (review);
    else the one whose event comes next; None where two share that place -- two events today, two on the next one's
    day --: the member chooses in the app. Not by the windows alone: their margins overlap, and races on two days
    running had two open on each race day (review)."""

    def days(coming: Coming) -> tuple[datetime.date, datetime.date]:
        event = coming.entry.competition
        return event.date_start, event.date_end or event.date_start

    today = [coming for coming in entries if days(coming)[0] <= coming.today <= days(coming)[1]]
    if not today:  # the list holds only windows still open
        today = [coming for coming in entries if days(coming)[1] == coming.today - datetime.timedelta(days=1)]
        now = timezone.now()
        if today and any(days(coming)[0] > coming.today and coming.opens <= now for coming in entries):
            return None
    if not today:
        ahead = [coming for coming in entries if days(coming)[0] > coming.today]
        first = min((days(coming)[0] for coming in ahead), default=None)
        today = [coming for coming in ahead if days(coming)[0] == first]
    return today[0] if len(today) == 1 else None


def key_for(account: TrackerAccount, entry_id: int) -> tuple[str, TrackerKey] | Refusal:
    """The phone's key for one of its member's entries, as the event page's button gives one: the entry the member's
    own and sending; the phone's earlier key for it replaced."""
    entry = CompetitionRegistration.objects.select_related("competition").filter(pk=entry_id).first()
    if entry is None:
        return Refusal.NOT_OWN
    why = refusal(account.user, entry)
    if why is not None:
        return why
    if _revoked(entry, account.installation):
        return Refusal.REVOKED
    with transaction.atomic():
        TrackerKey.objects.filter(registration=entry, installation=account.installation).delete()
        secret = secrets.token_urlsafe(32)
        key = TrackerKey.objects.create(
            user=account.user, registration=entry, digest=digest(secret), installation=account.installation
        )
    return secret, key
