"""The phone's exchange with the site (issue #447, contracts/tracker-api.md): getting a key and giving it back.

Every answer is ``Cache-Control: no-store``; times are milliseconds since 1970, UTC.
"""

import datetime
import json
import zlib
from http import HTTPStatus

from django.http import HttpResponse
from django.utils import translation
from ninja import Router, Schema
from ninja.errors import HttpError
from pydantic import Field

from accounts.adapters import user_display
from api.auth import TrackerAccountAuth, TrackerKeyAuth
from event_photos.bindings import line_bibs
from tracking import exchange, keys
from tracking.access import who_sees_words
from tracking.models import TrackerAccount

router = Router(tags=["tracker"])

#: A request's body as sent, and once unpacked (Content-Encoding: gzip); the exchange's version.
MAX_BODY = 16 * 1024
MAX_UNPACKED = 64 * 1024
VERSION = 1


class KeyIn(Schema):
    code: str = Field(max_length=128)
    installation: str = Field(max_length=32)
    verifier: str = Field("", max_length=128)


class AccountIn(Schema):
    code: str = Field(max_length=128)
    installation: str = Field(max_length=32)
    verifier: str = Field(max_length=128)


class TrackerTitleOut(Schema):
    ru: str
    kk: str
    en: str


class TrackerEventOut(Schema):
    id: int
    title: TrackerTitleOut
    first_day: datetime.date
    last_day: datetime.date
    ends_at: int  # when the site takes no more of its tracks
    audience: str
    who_sees: str  # the same in words, in the asker's language


class TrackerRiderOut(Schema):
    name: str
    bib: str
    entry: int


class TrackerEntryOut(Schema):
    event: TrackerEventOut
    rider: TrackerRiderOut
    opens_at: int


class TrackerEntriesOut(Schema):
    entries: list[TrackerEntryOut]
    pick: int | None  # the entry the app takes by itself


class TrackerCallOut(Schema):
    id: str  # as the phone named it
    received: bool
    called_off: bool
    answered: bool


class TrackerStateOut(Schema):
    """The pieces' numbers are ranges: ``[[1, 7], [9, 12]]``."""

    event: TrackerEventOut
    held: list[list[int]]
    refused: list[list[int]]
    waiting: list[list[int]]
    finished: bool
    whole: bool
    ends_at: int
    server_time: int
    help: list[TrackerCallOut]


def _ms(moment) -> int:
    return int(moment.timestamp() * 1000)


def _event(registration, closes=None) -> dict:
    """The event as a key's answer gives it; ``closes``, its window's end, where the caller worked it out already."""
    event = registration.competition
    tracking = event.tracking
    title_ru = event.title_ru or ""
    return {
        "id": event.pk,
        "title": {"ru": title_ru, "kk": event.title_kk or title_ru, "en": event.title_en or title_ru},
        "first_day": event.date_start.isoformat(),
        "last_day": (event.date_end or event.date_start).isoformat(),
        "ends_at": _ms(closes or tracking.window()[1]),
        "audience": tracking.audience,
        "who_sees": who_sees_words(tracking.audience),
    }


def _rider(registration) -> dict:
    """Who the key sends for: their name, their line's own bib -- never a stage's or one under review -- and the
    entry."""
    bib = line_bibs(registration=registration).get(registration.pk, "")
    return {"name": registration.display_name, "bib": bib, "entry": registration.pk}


@router.post("/keys", auth=None, summary="Exchange a one-time code for a phone's key")
def get_key(request, payload: KeyIn, response: HttpResponse):
    response["Cache-Control"] = "no-store"
    made = keys.exchange(payload.code, payload.installation, payload.verifier)
    if made is None:
        raise HttpError(HTTPStatus.BAD_REQUEST, "The code is not known, used or too old")
    secret, key = made
    with translation.override(_language(request)):
        return {"key": secret, "event": _event(key.registration), "rider": _rider(key.registration)}


@router.delete("/keys/current", auth=TrackerKeyAuth(), response={HTTPStatus.NO_CONTENT: None})
def give_key_back(request, response: HttpResponse):
    """The phone gives its key back; it sends nothing more."""
    response["Cache-Control"] = "no-store"
    keys.revoke(request.tracker_key)
    return HTTPStatus.NO_CONTENT, None


# -- The app signed in to the account (the maintainer, 2026-12-20) ----------------------------------------------------


@router.post("/accounts", auth=None, summary="Exchange the app's sign-in code for its account's token")
def sign_in(request, payload: AccountIn, response: HttpResponse):
    """The app's sign-in to the member's account: its token lists the member's entries and gets a key for one."""
    response["Cache-Control"] = "no-store"
    made = keys.exchange_account(payload.code, payload.installation, payload.verifier)
    if made is None:
        raise HttpError(HTTPStatus.BAD_REQUEST, "The code is not known, used or too old")
    secret, account = made
    return {"token": secret, "name": user_display(account.user)}


@router.delete("/accounts/current", auth=TrackerAccountAuth(), response={HTTPStatus.NO_CONTENT: None})
def sign_out(request, response: HttpResponse):
    """The app signs out of the account; the keys it got for entries stay, each taken back by itself."""
    response["Cache-Control"] = "no-store"
    TrackerAccount.objects.filter(pk=request.tracker_account.pk).delete()
    return HTTPStatus.NO_CONTENT, None


@router.get(
    "/entries",
    response=TrackerEntriesOut,
    auth=TrackerAccountAuth(),
    summary="The member's entries the app may send for",
)
def entries(request, response: HttpResponse):
    """The member's own entries in events with timing by tracks whose window has not closed, the soonest first, and
    the one the app takes by itself: its event today, else one that ended yesterday while no later window has opened,
    else the next; none where two share that place."""
    response["Cache-Control"] = "no-store"
    found = keys.coming_entries(request.user, request.tracker_account.installation)
    pick = keys.nearest(found)
    with translation.override(_language(request)):
        listed = [
            {"event": _event(c.entry, c.closes), "rider": _rider(c.entry), "opens_at": _ms(c.opens)} for c in found
        ]
    return {"entries": listed, "pick": pick.entry.pk if pick is not None else None}


@router.post("/entries/{entry}/key", auth=TrackerAccountAuth(), summary="The phone's key for one of the entries")
def entry_key(request, entry: int, response: HttpResponse):
    """As the code's exchange answers: the key, its event and its rider; the phone's earlier key for the entry
    replaced. 404 for an entry not the member's own; 409 for one that may not send -- rejected, off, over, or its key
    for this phone taken back."""
    response["Cache-Control"] = "no-store"
    made = keys.key_for(request.tracker_account, entry)
    if made is keys.Refusal.NOT_OWN:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found")
    if isinstance(made, keys.Refusal):
        raise HttpError(HTTPStatus.CONFLICT, "The entry may not send")
    secret, key = made
    with translation.override(_language(request)):
        return {"key": secret, "event": _event(key.registration), "rider": _rider(key.registration)}


def _language(request) -> str:
    return translation.get_language_from_request(request)


def _body(request) -> dict:
    """The exchange's body, or 400: too large, unreadable, of a version the site does not know."""
    if int(request.META.get("CONTENT_LENGTH") or 0) > MAX_BODY or len(request.body) > MAX_BODY:
        raise HttpError(HTTPStatus.BAD_REQUEST, "The request is too large")
    raw = request.body
    if request.headers.get("Content-Encoding", "").lower() == "gzip":
        unpacker = zlib.decompressobj(16 + zlib.MAX_WBITS)
        try:
            raw = unpacker.decompress(raw, MAX_UNPACKED + 1)
        except zlib.error as exc:
            raise HttpError(HTTPStatus.BAD_REQUEST, "The request cannot be unpacked") from exc
        if len(raw) > MAX_UNPACKED or unpacker.unconsumed_tail:
            raise HttpError(HTTPStatus.BAD_REQUEST, "The request is too large unpacked")
    try:
        body = json.loads(raw)
    except ValueError as exc:
        raise HttpError(HTTPStatus.BAD_REQUEST, "The request is not JSON") from exc
    if not isinstance(body, dict) or body.get("v") != VERSION:
        raise HttpError(HTTPStatus.BAD_REQUEST, "The site does not know this version")
    return body


def _sending_key(request):
    key = request.tracker_key
    if key.registration.is_rejected:
        raise HttpError(HTTPStatus.FORBIDDEN, "The entry is rejected")
    return key


@router.post("/exchange", auth=TrackerKeyAuth(), summary="The newest position, a piece of the track, its end")
def exchange_(request, response: HttpResponse):
    """Each part is taken by itself (contracts/tracker-api.md); the answer says what became of the piece and what the
    site holds of the phone's pieces."""
    response["Cache-Control"] = "no-store"
    body = _body(request)
    key = _sending_key(request)
    # a request carrying a call for help is counted, never refused; an empty or broken one is no call
    if not exchange.allowance.take(key.pk) and not exchange.is_call(body.get("help")):
        raise HttpError(HTTPStatus.TOO_MANY_REQUESTS, "Too many requests")
    tracking = key.registration.competition.tracking
    with translation.override(_language(request)):
        answer = {}
        if "help" in body:  # first: a call is heard whatever becomes of the rest
            answer["help"] = exchange.take_help(key, tracking, body["help"], body.get("now"))
        if "now" in body:
            exchange.take_now(key, tracking, body["now"])
        if "piece" in body:
            answer["piece"] = exchange.take_piece(key, tracking, body["piece"])
        if "finished" in body:
            exchange.take_finished(key, tracking, body["finished"])
        return answer | exchange.holding(key, tracking)


@router.get(
    "/state",
    response=TrackerStateOut,
    auth=TrackerKeyAuth(),
    summary="The event as it is now and what the site holds of the phone",
)
def state(request, response: HttpResponse):
    response["Cache-Control"] = "no-store"
    key = _sending_key(request)
    with translation.override(_language(request)):
        tracking = key.registration.competition.tracking
        return (
            {"event": _event(key.registration)}
            | exchange.holding(key, tracking)
            | {"help": exchange.calls(key, tracking)}
        )
