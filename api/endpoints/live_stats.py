"""Live per-competitor race stats for the Garmin Connect IQ data field.

FinishProtocolGenerator (authenticated by the competition ``upload_token``) POSTs a full snapshot
mapping each competitor's bib to an opaque ``string -> string`` dict of stats (place, gaps, laps,
...). The site stores it verbatim -- it neither parses nor hardcodes the individual keys, so new
stats can be added later with no site change -- and serves one bib's dict via a public GET for an
approved, visible competition. The Garmin field polls that GET by competition id + bib.

Participant packs use four absolute-statistics keys: gap_prev_pack_abs / gap_next_pack_abs
(signed time to the nearest member of the neighbouring pack) and qty_prev_pack_abs /
qty_next_pack_abs (its size). FinishProtocolGenerator chains consecutive riders with gaps
at most the configured threshold (10 seconds by default); missing neighbours omit the keys.
"""

from datetime import datetime
from http import HTTPStatus

from ninja import Router, Schema
from ninja.errors import HttpError

from api.auth import competition_by_token
from calendar_app.models import Competition
from protocols.models import CompetitionLiveStats

router = Router(tags=["live-stats"])

# Kept under Django's DATA_UPLOAD_MAX_MEMORY_SIZE (2.5 MB default), like the timing endpoints.
_MAX_BODY_BYTES = 2_000_000
_MAX_COMPETITORS = 20000
_MAX_KEYS_PER_COMPETITOR = 50
_MAX_BIB_LEN = 64
_MAX_KEY_LEN = 64
_MAX_VALUE_LEN = 256


# -- Schemas ---------------------------------------------------------------


class LiveStatsIn(Schema):
    competition_token: str
    # bib -> {key: value}; values are strings so the "dumb" watch just maps key -> text.
    stats: dict[str, dict[str, str]]


class LiveStatsUploadOut(Schema):
    count: int
    updated_at: datetime


class LiveStatsOut(Schema):
    competition_id: int
    bib: str
    stats: dict[str, str]
    updated_at: datetime


# -- Helpers ---------------------------------------------------------------


def _validate_stats(request, stats: dict[str, dict[str, str]]) -> None:
    if len(request.body) > _MAX_BODY_BYTES:
        raise HttpError(HTTPStatus.BAD_REQUEST, f"Payload is too large (max {_MAX_BODY_BYTES} bytes)")
    if len(stats) > _MAX_COMPETITORS:
        raise HttpError(HTTPStatus.BAD_REQUEST, f"Too many competitors (max {_MAX_COMPETITORS})")
    for bib, values in stats.items():
        if len(bib) > _MAX_BIB_LEN:
            raise HttpError(HTTPStatus.BAD_REQUEST, f"A bib is too long (max {_MAX_BIB_LEN} characters)")
        if len(values) > _MAX_KEYS_PER_COMPETITOR:
            raise HttpError(
                HTTPStatus.BAD_REQUEST, f"Too many keys for one competitor (max {_MAX_KEYS_PER_COMPETITOR})"
            )
        for key, value in values.items():
            if len(key) > _MAX_KEY_LEN:
                raise HttpError(HTTPStatus.BAD_REQUEST, f"A key is too long (max {_MAX_KEY_LEN} characters)")
            if len(value) > _MAX_VALUE_LEN:
                raise HttpError(HTTPStatus.BAD_REQUEST, f"A value is too long (max {_MAX_VALUE_LEN} characters)")


def _bib_of(bib: str, stats: dict) -> str | None:
    """The competitor ``bib`` names: the very bib first, else the one the same but for spaces and leading zeros -- a
    phone's keyboard adds a space after the number typed into the watch field's settings, which then showed "--"."""

    def bare(text: str) -> str:
        text = text.strip()
        return text.lstrip("0") or text[-1:]  # a bib of zeros alone is a zero, not a blank

    return bib if bib in stats else next((held for held in stats if bare(held) == bare(bib)), None)


# -- Endpoints -------------------------------------------------------------


@router.post("/", response=LiveStatsUploadOut, auth=None, summary="Upload the live per-competitor stats snapshot")
def upload_live_stats(request, payload: LiveStatsIn):
    competition = competition_by_token(payload.competition_token)
    stats = payload.stats or {}
    _validate_stats(request, stats)
    obj, _ = CompetitionLiveStats.objects.update_or_create(competition=competition, defaults={"data": stats})
    return {"count": len(stats), "updated_at": obj.updated_at}


@router.get("/{int:competition_id}/{bib}", response=LiveStatsOut, auth=None, summary="Get one competitor's live stats")
def get_live_stats(request, competition_id: int, bib: str):
    try:
        competition = Competition.objects.get(
            pk=competition_id,
            status=Competition.Status.APPROVED,
            is_deleted=False,
            is_hidden=False,
        )
    except Competition.DoesNotExist:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found") from None
    try:
        live = competition.live_stats
    except CompetitionLiveStats.DoesNotExist:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found") from None
    found = _bib_of(bib, live.data)
    if found is None:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found")
    return {"competition_id": competition.pk, "bib": found, "stats": live.data[found], "updated_at": live.updated_at}
