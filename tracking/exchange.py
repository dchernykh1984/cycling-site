"""One exchange of a phone with the site (issue #447, contracts/tracker-api.md): the newest position, a piece, the
word that the recording is over. Each part is taken by itself; the answer says what became of the piece and what the
site holds of the phone's pieces.
"""

import datetime
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, TypeIs

from django.db import OperationalError, connection, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext

from calendar_app.models import Competition
from cycling_site.storage import has_room

from . import analysis, crossings, line, pieces, shown, store
from .models import EventTracking, HelpCall, Piece, PieceState, SourceKind, Track, TrackerKey, TrackSource

#: How many of the newest positions a track keeps ahead of its pieces.
AHEAD_MAX = 200
#: How long a request waits for a track another one is writing before it answers ``later``, ``busy``.
LOCK_WAIT = "3s"


class Result:
    KEPT = "kept"
    REFUSED = "refused"
    LATER = "later"


class Code:
    MALFORMED = "malformed"
    CONFLICT = "conflict"
    TRACKING_OFF = "tracking_off"
    EVENT_CLOSED = "event_closed"
    DISK_FULL = "disk_full"
    BUSY = "busy"
    OUTSIDE_DAYS = "outside_days"


def _reason(code: str) -> str:
    return {
        Code.MALFORMED: gettext("The site cannot read this part of the track."),
        Code.CONFLICT: gettext("The site holds another part of the track under this number."),
        Code.TRACKING_OFF: gettext("Timing by tracks is off for this event."),
        Code.EVENT_CLOSED: gettext("The event is not open now."),
        Code.DISK_FULL: gettext("The site's disk is nearly full: the track will be sent later."),
        Code.BUSY: gettext("The site is busy with this track: it will be sent again."),
        Code.OUTSIDE_DAYS: gettext("This part of the track is outside the event's days."),
    }.get(code, "")


# -- The key's allowance (R15) -----------------------------------------------------------------------------------------


@dataclass
class _Bucket:
    tokens: float
    at: float


class Allowance:
    """Requests a key may make: 30 at once, one more every two seconds, kept in the process's memory. A key, not an
    address: an event's phones may all come through one operator's address."""

    BURST = 30
    EVERY_S = 2.0

    def __init__(self):
        self._buckets: dict[int, _Bucket] = {}
        self._lock = threading.Lock()

    def take(self, key_id: int) -> bool:
        now = time.monotonic()
        with self._lock:
            bucket = self._buckets.setdefault(key_id, _Bucket(self.BURST, now))
            bucket.tokens = min(self.BURST, bucket.tokens + (now - bucket.at) / self.EVERY_S)
            bucket.at = now
            if bucket.tokens < 1:
                return False
            bucket.tokens -= 1
            return True


allowance = Allowance()


# -- The exchange ------------------------------------------------------------------------------------------------------


def _moment(ms: int) -> datetime.datetime:
    return datetime.datetime.fromtimestamp(ms / 1000, tz=datetime.UTC)


def _ms(moment: datetime.datetime) -> int:
    return int(moment.timestamp() * 1000)


def _open(event: Competition) -> bool:
    return not event.is_deleted and not event.is_hidden and event.status == Competition.Status.APPROVED


def _track(key: TrackerKey, tracking: EventTracking) -> Track:
    track, _ = Track.objects.get_or_create(
        tracking=tracking, registration=key.registration, defaults={"user": key.user}
    )
    return track


def _source(track: Track, key: TrackerKey) -> TrackSource:
    """The phone's source in the track; the first phone seen is the first in rank, the newest key named."""
    name = key.installation[:12]
    found = TrackSource.objects.filter(track=track, source=name).first()
    if found is None:
        rank = TrackSource.objects.filter(track=track, kind=SourceKind.PHONE).count()
        # a call for help takes no lock: another request of the phone's first contact may make the row meanwhile
        found, made = TrackSource.objects.get_or_create(
            track=track, source=name, defaults={"kind": SourceKind.PHONE, "key": key, "rank": rank}
        )
        if made:
            return found
    if found.key_id != key.pk:
        found.key = key
        found.save(update_fields=["key"])
    return found


def _locked(track: Track) -> Track:
    """The track's row locked for writing, or OperationalError after LOCK_WAIT."""
    with connection.cursor() as cursor:
        cursor.execute(f"SET LOCAL lock_timeout = '{LOCK_WAIT}'")
    return Track.objects.select_for_update(no_key=True).get(pk=track.pk)


def take_now(key: TrackerKey, tracking: EventTracking, now: dict) -> None:
    """The newest position: kept, a few ahead of the pieces, only inside the window and with timing by tracks on."""
    if not tracking.enabled or not isinstance(now, dict):
        return
    t, lat, lon = now.get("t"), now.get("lat"), now.get("lon")
    if not pieces.is_moment(t) or not pieces.is_place(lat, lon):
        return
    start, end = tracking.window()
    moment = _moment(t)
    if not start <= moment <= end or not _not_ahead(t):
        return
    position = {"t": t, "lat": lat, "lon": lon}
    for name in ("acc", "battery"):
        if pieces.is_whole(now.get(name)):
            position[name] = now[name]
    position["mock"] = bool(now.get("mock"))
    try:
        with transaction.atomic():
            track = _locked(_track(key, tracking))
            track.ahead = [*track.ahead, position][-AHEAD_MAX:]
            if track.newest_at is None or moment > track.newest_at:
                track.newest_at = moment
            track.save(update_fields=["ahead", "newest_at"])
    except OperationalError:
        return  # the track is being written: the phone tells a newer position in its next exchange


def _answer(result: str, code: str = "", dropped: int = 0) -> dict:
    return {"result": result, "code": code, "dropped": dropped, "reason": _reason(code)}


def take_piece(key: TrackerKey, tracking: EventTracking, piece) -> dict:
    """What becomes of a piece (FR-005 - FR-010): kept, refused for good, or later."""
    event = tracking.competition
    if not tracking.enabled:
        return _answer(Result.LATER, Code.TRACKING_OFF)
    if not _open(event):
        return _answer(Result.LATER, Code.EVENT_CLOSED)
    try:
        source_name, seq = pieces.number(piece)
    except pieces.MalformedError:
        return _answer(Result.REFUSED, Code.MALFORMED)
    if source_name != key.installation[:12]:
        return _answer(Result.REFUSED, Code.MALFORMED)
    try:
        with transaction.atomic():
            track = _locked(_track(key, tracking))
            return _take_locked(key, tracking, track, piece, seq)
    except OperationalError:
        return _answer(Result.LATER, Code.BUSY)


def _take_locked(key: TrackerKey, tracking: EventTracking, track: Track, piece: dict, seq: int) -> dict:
    source = _source(track, key)
    sum_ = pieces.checksum(piece)
    length = len(pieces.canonical(piece))
    held = Piece.objects.filter(source=source, seq=seq).first()
    if held is not None and (held.checksum != sum_ or held.length != length):
        return _answer(Result.REFUSED, Code.CONFLICT)
    if held is not None and held.state == PieceState.REFUSED:
        return _answer(Result.REFUSED, held.code)
    try:
        found = pieces.positions(piece)
    except pieces.MalformedError:
        Piece.objects.create(
            track=track,
            source=source,
            seq=seq,
            state=PieceState.REFUSED,
            code=Code.MALFORMED,
            checksum=sum_,
            length=length,
        )
        return _answer(Result.REFUSED, Code.MALFORMED)
    start, end = tracking.window()
    dropped = sum(1 for p in found if not start <= _moment(p.t) <= end)
    if held is not None and held.state == PieceState.HELD:
        return _answer(Result.KEPT, dropped=dropped)
    if source.finished_pieces is not None and seq > source.finished_pieces:
        source.finished_pieces = None  # a piece past the word takes it back: the recording goes on
        source.save(update_fields=["finished_pieces"])
    row = held or Piece(track=track, source=source, seq=seq, checksum=sum_, length=length)
    row.count = len(found)
    row.t_first, row.t_last = _moment(found[0].t), _moment(found[-1].t)
    row.first, row.last = found[0].brief(), found[-1].brief()
    row.mocked = sum(1 for p in found if p.mocked)
    row.after_break = bool(found[0].flags & pieces.FLAG_AFTER_BREAK)
    if dropped == len(found):
        row.state, row.code = PieceState.WAITING, Code.OUTSIDE_DAYS
        row.save()
        return _answer(Result.LATER, Code.OUTSIDE_DAYS)
    data = store.record(source.source, seq, piece)
    if not has_room(len(data)):
        return _answer(Result.LATER, Code.DISK_FULL)
    row.offset = store.append(track, data)
    row.state, row.code = PieceState.HELD, ""
    row.save()
    crossed = crossings.on_held(track, source, row, found)
    line.on_held(track, source, row, found)
    if (
        track.analysed_to is not None
        and row.t_first <= track.analysed_to
        and (crossed or not line.covered_by_better(track, source, row))
    ):
        # a hole filled behind the analysis (R14); a worse phone's piece a better one covers, crossing no gate,
        # changes nothing it read
        analysis.set_back(Track.objects.filter(pk=track.pk))
    if TrackSource.objects.filter(track=track, kind=SourceKind.FILE).exists():
        # a rider's file among the sources: which crossings count is the recount's rule (R5, R13)
        Track.objects.filter(pk=track.pk).update(recount_asked_at=timezone.now())
    first, last = found[0].t, found[-1].t
    track.ahead = [p for p in track.ahead if not first <= p.get("t", 0) <= last]
    track.bytes += len(data)
    track.save(update_fields=["ahead", "bytes"])
    return _answer(Result.KEPT, dropped=dropped)


def take_finished(key: TrackerKey, tracking: EventTracking, finished) -> None:
    """The rider ended the recording: the source has that many pieces."""
    count = finished.get("pieces") if isinstance(finished, dict) else None
    if not pieces.is_whole(count) or not 0 <= count <= pieces.MAX_SEQ:
        return
    try:
        with transaction.atomic():
            track = _locked(_track(key, tracking))
            source = _source(track, key)
            source.finished_pieces = count
            source.save(update_fields=["finished_pieces"])
    except OperationalError:
        # the phone says it again; meanwhile the answer may still carry an earlier word -- a recording started again
        # after its End --, which the phone holds against its own last number (the tracker's research R4)
        return


def holding(key: TrackerKey, tracking: EventTracking) -> dict:
    """What the site holds of the key's source: in every answer."""
    track = Track.objects.filter(tracking=tracking, registration=key.registration).first()
    source = TrackSource.objects.filter(track=track, source=key.installation[:12]).first() if track else None
    rows = list(Piece.objects.filter(source=source).values("seq", "state", "t_first", "t_last")) if source else []
    by_state = {state: [r["seq"] for r in rows if r["state"] == state] for state in PieceState.values}
    return {
        "held": pieces.ranges(by_state[PieceState.HELD]),
        "refused": pieces.ranges(by_state[PieceState.REFUSED]),
        "waiting": pieces.ranges(by_state[PieceState.WAITING]),
        "finished": source is not None and source.finished_pieces is not None,
        "whole": source is not None and _whole(source, tracking, rows),
        "ends_at": _ms(tracking.window()[1]),
        "server_time": _ms(timezone.now()),
    }


def whole(source: TrackSource, tracking: EventTracking) -> bool:
    """The phone said its recording ended, and every piece up to its word is held, refused for good, or waiting while
    every position of it stays outside the event's days as they are now -- the phone's answer and the watch alike."""
    return _whole(
        source, tracking, list(Piece.objects.filter(source=source).values("seq", "state", "t_first", "t_last"))
    )


def _whole(source: TrackSource, tracking: EventTracking, rows: Sequence[Mapping[str, Any]]) -> bool:
    if source.finished_pieces is None:
        return False
    start, end = tracking.window()
    settled = {r["seq"] for r in rows if r["state"] != PieceState.WAITING or not _overlaps(r, start, end)}
    return pieces.all_settled(settled, source.finished_pieces)


def _overlaps(row: Mapping[str, Any], start: datetime.datetime, end: datetime.datetime) -> bool:
    return row["t_first"] is not None and row["t_first"] <= end and row["t_last"] >= start


def is_call(call: object) -> TypeIs[dict]:
    """A call for help the site can take: its own id and the moment it was pressed."""
    if not isinstance(call, dict):
        return False
    call_id = call.get("id")
    return isinstance(call_id, str) and 1 <= len(call_id) <= 64 and pieces.is_moment(call.get("t"))


def take_help(key: TrackerKey, tracking: EventTracking, call, now) -> dict | None:
    """A call for help, or its calling off (R12): taken whenever the key is good -- timing by tracks off, outside the
    days, the event closed --, once for its own id. Each of its requests may bring a newer place: the newest, by the
    place's own time, is kept -- the same exchange's position or the newest the site holds."""
    if not is_call(call):
        return None
    call_id, at = call["id"], call["t"]
    with transaction.atomic():
        track = _track(key, tracking)
        source = _source(track, key)
        place = _newest_place(track, now)
        lat, lon, place_at = place if place is not None else (None, None, None)
        found, made = HelpCall.objects.get_or_create(
            track=track,
            call_id=call_id,
            defaults={
                "key": key,
                "source": source,
                "at": _moment(at),
                "lat": lat,
                "lon": lon,
                "place_at": place_at,
            },
        )
        if not made and place_at is not None:
            # compared in the update itself: two senders of one call never put an older place over a newer
            HelpCall.objects.filter(pk=found.pk).filter(Q(place_at__isnull=True) | Q(place_at__lt=place_at)).update(
                lat=lat, lon=lon, place_at=place_at
            )
        changed = made
        if call.get("called_off") is True and found.called_off_at is None:
            found.called_off_at = timezone.now()
            found.save(update_fields=["called_off_at"])
            changed = True
        if changed:  # a new call's mark, or its calling off, reaches readers after the event's days too
            EventTracking.objects.filter(pk=tracking.pk).update(shown_asked_at=timezone.now())
    return _call(found)


def _newest_place(track: Track, now) -> tuple[float, float, datetime.datetime] | None:
    """The newest place a call can be given, with its own time: the request's position or the newest the site holds
    -- of the line, the held pieces and the positions ahead of them, whichever phone sent it."""
    known: list[tuple[int, float, float]] = []
    held = shown.newest_place(track)
    if held is not None:
        known.append((held["t"], held["lat"], held["lon"]))
    if (
        isinstance(now, dict)
        and pieces.is_moment(now.get("t"))
        and pieces.is_place(now.get("lat"), now.get("lon"))
        and _not_ahead(now["t"])
    ):
        known.append((now["t"], now["lat"] / 1e6, now["lon"] / 1e6))
    if not known:
        return None
    t, lat, lon = max(known)
    return lat, lon, _moment(t)


def _not_ahead(t: int) -> bool:
    """A position's moment is no further ahead of the site's clock than a phone's true one can be."""
    return _moment(t) <= timezone.now() + pieces.CLOCK_LEAD


def _call(found: HelpCall) -> dict:
    return {
        "id": found.call_id,
        "received": True,
        "called_off": found.called_off_at is not None,
        "answered": found.answered_at is not None,
    }


def calls(key: TrackerKey, tracking: EventTracking) -> list[dict]:
    """The phone's calls, whichever of its keys made them: ``/tracker/state`` gives them."""
    track = Track.objects.filter(tracking=tracking, registration=key.registration).first()
    if track is None:
        return []
    return [_call(c) for c in HelpCall.objects.filter(track=track, source__source=key.installation[:12])]
