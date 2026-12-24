"""A rider's track file uploaded by the event's editor (issue #447, US6, research R13, FR-014 - FR-016).

The request only stores the file and answers ``reading``; the background thread reads it -- GPX, TCX and FIT with
each position's moment (``calendar_app.tracks.timed_points``), or the tracker app's own file --, compares it with the
track held where the two overlap in time, and either adds it as a source ranked below the phones, filling only the
time they lack, or leaves it as ``differs``: a median distance over 200 m at the same moments needs the organizer's yes,
which makes it a source ranked above them for the time it covers. Nothing held is deleted either way.
"""

import datetime
import logging
import statistics
import uuid
from pathlib import Path

from django.db import transaction
from django.utils.translation import gettext_lazy

from calendar_app import tracks
from calendar_app.tracks import TIMED_KINDS, timed_points
from cycling_site.storage import has_room

from . import analysis, crossings, geometry, line, pieces, store, streams
from .models import FileState, Piece, PieceState, SourceKind, Track, TrackSource

logger = logging.getLogger(__name__)

MAX_BYTES = 50 * 1024 * 1024
#: A file this far from the track held, as a median over the moments both cover, differs.
DIFFERS_M = 200.0
#: How a file's positions are kept: pieces of this many, as a phone's.
PIECE_SIZE = pieces.MAX_POSITIONS
_APP_HEADER = "# ride-track v1"
_NO_TIMES = {"kml", "kmz", "geojson"}
#: Files rank below every phone when they fill, above every phone when they replace: phones count from 0.
_FILLING_RANK = 1000
_REPLACING_RANK = -1000


class Reason:
    NO_TIMES = "no_times"
    FORMAT = "format"
    ANOTHER_RIDE = "another_ride"
    EMPTY = "empty"
    OTHER_DAYS = "other_days"


#: Why a file was refused, in the organizer's words (spec story 7.2): the page says it beside "refused".
REASON_WORDS = {
    Reason.NO_TIMES: gettext_lazy("its kind of file keeps no times"),
    Reason.FORMAT: gettext_lazy("it could not be read"),
    Reason.ANOTHER_RIDE: gettext_lazy("it is another rider's or another event's"),
    Reason.EMPTY: gettext_lazy("it holds no positions"),
    Reason.OTHER_DAYS: gettext_lazy("none of its points falls on the event's days"),
}


def kind_of(name: str, head: bytes) -> str:
    """The file's kind: the tracker app's own by its first line, else by its name's extension."""
    if head.startswith(_APP_HEADER.encode()):
        return "app"
    return Path(name).suffix.lower().lstrip(".")


def path_of(source: TrackSource) -> Path:
    return store.root() / str(source.track.tracking.competition_id) / "files" / f"{source.pk}.{source.file_kind}"


def take(track: Track, upload, name: str) -> TrackSource:
    """The upload stored on the private disk, to be read by the thread; refused at once where its kind has no times."""
    head = upload.read(64)
    upload.seek(0)
    kind = kind_of(name, head)
    source = TrackSource.objects.create(
        track=track,
        source=f"file-{uuid.uuid4().hex[:10]}",
        kind=SourceKind.FILE,
        rank=_FILLING_RANK,
        file_name=name[:200],
        file_kind=kind[:8],
    )  # no state until its file is whole on the disk: the thread reads only what is
    if kind in _NO_TIMES or (kind not in TIMED_KINDS and kind != "app"):
        source.file_state = FileState.REFUSED
        source.file_reason = Reason.NO_TIMES if kind in _NO_TIMES else Reason.FORMAT
        source.save(update_fields=["file_state", "file_reason"])
        return source
    target = path_of(source)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("wb") as out:
            for chunk in upload.chunks():
                out.write(chunk)
    except BaseException:
        target.unlink(missing_ok=True)
        source.delete()
        raise
    source.file_state = FileState.READING
    source.save(update_fields=["file_state"])
    return source


def _app_points(path: Path, track: Track):
    """The tracker app's file: a header naming its event and entry, then a position a line."""
    with path.open(encoding="utf-8", errors="replace") as file:
        header = file.readline()
        words = dict(word.split("=", 1) for word in header.split()[3:] if "=" in word)
        entry = track.registration
        if ("event" in words and words["event"] != str(track.tracking.competition_id)) or (
            "entry" in words and entry is not None and words["entry"] != str(entry.pk)
        ):
            raise ValueError(Reason.ANOTHER_RIDE)
        for text in file:
            if text.startswith("#") or not text.rstrip().endswith("#"):
                continue
            fields = text.rstrip().split("#")
            try:
                t, lat, lon, acc, speed, battery, flags = (int(v) for v in fields[:7])
            except ValueError:
                continue
            if pieces.is_moment(t) and pieces.is_place(lat, lon):  # what a phone's piece may hold, no more
                yield pieces.Position(t, t, lat, lon, acc, speed, battery, flags)


def positions_of(source: TrackSource) -> list[pieces.Position]:
    path = path_of(source)
    if source.file_kind == "app":
        return list(_app_points(path, source.track))
    return [
        pieces.Position(t, t, round(lat * 1e6), round(lon * 1e6), -1, -1, -1, 0)
        for t, lat, lon in timed_points(path, source.file_kind)
    ]


def _held_at(track: Track, source: TrackSource) -> list[tuple[int, float, float]]:
    """The track held by its other sources, in time order: what a file is compared with."""
    return [
        (p.t, p.lat, p.lon) for piece, points in line.best_runs(track) if piece.source_id != source.pk for p in points
    ]


def compare(found: list[pieces.Position], held: list[tuple[int, float, float]]) -> tuple[int, float | None]:
    """How long the file and the track held overlap, and the median distance between them at the file's moments."""
    if not held:
        return 0, None
    distances = []
    j = 0
    for p in found:
        while j + 1 < len(held) and held[j + 1][0] <= p.t:
            j += 1
        if j + 1 >= len(held) or not held[j][0] <= p.t <= held[j + 1][0]:
            continue
        (t1, a1, b1), (t2, a2, b2) = held[j], held[j + 1]
        share = (p.t - t1) / (t2 - t1) if t2 > t1 else 0
        at = (a1 + (a2 - a1) * share, b1 + (b2 - b1) * share)
        distances.append(geometry.metres(at, (p.lat / 1e6, p.lon / 1e6)))
    if not distances:
        return 0, None
    first = max(found[0].t, held[0][0])
    last = min(found[-1].t, held[-1][0])
    return max(0, (last - first) // 1000), statistics.median(distances)


def read(source: TrackSource) -> None:
    """A file waiting to be read: refused, left as differs, or added as a filling source (the thread's)."""
    try:
        found = sorted(positions_of(source), key=lambda p: p.t)
    except ValueError as exc:
        _refuse(source, str(exc) if str(exc) == Reason.ANOTHER_RIDE else Reason.FORMAT)
        return
    except Exception:  # a cut or broken file -- an XML parser's error is a SyntaxError -- is never read again
        logger.info("a rider's file %s could not be read", source.pk, exc_info=True)
        _refuse(source, Reason.FORMAT)
        return
    if not found:
        # a route drawn with no moments -- a GPX or TCX of where to ride -- keeps no times; nothing at all, no positions
        untimed = source.file_kind != "app" and tracks.read(path_of(source).read_bytes()) is not None
        _refuse(source, Reason.NO_TIMES if untimed else Reason.EMPTY)
        return
    days_from, days_to = source.track.tracking.window()
    if not any(days_from <= _moment(p.t) <= days_to for p in found):  # kept, it would time nothing and not say so
        _refuse(source, Reason.OTHER_DAYS)
        return
    if source.replaces:  # the organizer said yes to a file that differed
        _add(source, found, replaces=True)
        return
    overlap, median = compare(found, _held_at(source.track, source))
    source.overlap_s, source.median_m = overlap, round(median) if median is not None else None
    if median is not None and median > DIFFERS_M:
        source.file_state = FileState.DIFFERS
        source.save(update_fields=["file_state", "overlap_s", "median_m"])
        return
    _add(source, found, replaces=False)


def replace(source: TrackSource) -> None:
    """The organizer's yes for a file that differs: read again by the thread, it replaces the track for the time it
    covers (FR-016)."""
    source.replaces, source.file_state = True, FileState.READING
    source.save(update_fields=["replaces", "file_state"])


def _refuse(source: TrackSource, reason: str) -> None:
    source.file_state, source.file_reason = FileState.REFUSED, reason
    source.save(update_fields=["file_state", "file_reason"])


def _moment(ms: int) -> datetime.datetime:
    return datetime.datetime.fromtimestamp(ms / 1000, tz=datetime.UTC)


def _add(source: TrackSource, found: list[pieces.Position], replaces: bool) -> None:
    """The file's positions kept as its pieces, the lock taken only to append them; the track counted again."""
    track = source.track
    files = TrackSource.objects.filter(track=track, kind=SourceKind.FILE).exclude(pk=source.pk).count()
    records = []
    for seq, start in enumerate(range(0, len(found), PIECE_SIZE), start=1):
        part = found[start : start + PIECE_SIZE]
        piece = pieces.encode(source.source, seq, part)
        records.append((seq, part, piece, store.record(source.source, seq, piece)))
    if not has_room(sum(len(r[3]) for r in records)):
        return  # read again in a later round, when the disk has room
    with transaction.atomic():
        locked = Track.objects.select_for_update(no_key=True).get(pk=track.pk)
        for seq, part, piece, data in records:
            Piece.objects.create(
                track=locked,
                source=source,
                seq=seq,
                state=PieceState.HELD,
                offset=store.append(locked, data),
                length=len(pieces.canonical(piece)),
                checksum=pieces.checksum(piece),
                count=len(part),
                t_first=_moment(part[0].t),
                t_last=_moment(part[-1].t),
                first=part[0].brief(),
                last=part[-1].brief(),
                after_break=bool(part[0].flags & pieces.FLAG_AFTER_BREAK),
            )
        source.rank = (_REPLACING_RANK - files) if replaces else (_FILLING_RANK + files)
        source.replaces = replaces
        source.covers_from, source.covers_to = _moment(found[0].t), _moment(found[-1].t)
        source.file_state = FileState.ADDED
        source.save(
            update_fields=["rank", "replaces", "covers_from", "covers_to", "file_state", "overlap_s", "median_m"]
        )
        Track.objects.filter(pk=locked.pk).update(line_dirty=True, recount_asked_at=datetime.datetime.now(datetime.UTC))
        analysis.set_back(Track.objects.filter(pk=locked.pk))


def drop(source: TrackSource) -> None:
    """A file dropped: its pieces and crossings go with it, the file from the disk, the track counted again -- and
    the event's points written anew, since a recount never sees crossings gone before it reads them (R6)."""
    track = source.track
    path_of(source).unlink(missing_ok=True)
    source.delete()
    crossings.mark_changed(track.tracking, streams.all_points(track.tracking))
    Track.objects.filter(pk=track.pk).update(line_dirty=True, recount_asked_at=datetime.datetime.now(datetime.UTC))
    analysis.set_back(Track.objects.filter(pk=track.pk))
