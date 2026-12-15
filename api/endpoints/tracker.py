"""The phone's exchange with the site (issue #447, contracts/tracker-api.md): getting a key and giving it back.

Every answer is ``Cache-Control: no-store``; times are milliseconds since 1970, UTC.
"""

from http import HTTPStatus

from django.http import HttpResponse
from django.utils import translation
from ninja import Router, Schema
from ninja.errors import HttpError

from api.auth import TrackerKeyAuth
from event_photos.actions import registration_bibs
from tracking import keys
from tracking.access import who_sees_words

router = Router(tags=["tracker"])


class KeyIn(Schema):
    code: str
    installation: str
    verifier: str = ""


def _ms(moment) -> int:
    return int(moment.timestamp() * 1000)


def _event(registration) -> dict:
    event = registration.competition
    tracking = event.tracking
    title_ru = event.title_ru or ""
    return {
        "id": event.pk,
        "title": {"ru": title_ru, "kk": event.title_kk or title_ru, "en": event.title_en or title_ru},
        "first_day": event.date_start.isoformat(),
        "last_day": (event.date_end or event.date_start).isoformat(),
        "ends_at": _ms(tracking.window()[1]),
        "audience": tracking.audience,
        "who_sees": who_sees_words(tracking.audience),
    }


def _rider(registration) -> dict:
    bibs = registration_bibs(registration)
    return {"name": registration.display_name, "bib": bibs[0] if bibs else "", "entry": registration.pk}


@router.post("/keys", auth=None, summary="Exchange a one-time code for a phone's key")
def get_key(request, payload: KeyIn, response: HttpResponse):
    response["Cache-Control"] = "no-store"
    made = keys.exchange(payload.code, payload.installation, payload.verifier)
    if made is None:
        raise HttpError(HTTPStatus.BAD_REQUEST, "The code is not known, used or too old")
    secret, key = made
    with translation.override(translation.get_language_from_request(request)):
        return {"key": secret, "event": _event(key.registration), "rider": _rider(key.registration)}


@router.delete("/keys/current", auth=TrackerKeyAuth(), response={HTTPStatus.NO_CONTENT: None})
def give_key_back(request, response: HttpResponse):
    """The phone gives its key back; it sends nothing more."""
    response["Cache-Control"] = "no-store"
    keys.revoke(request.tracker_key)
    return HTTPStatus.NO_CONTENT, None
