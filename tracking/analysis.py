"""What the background thread works out of a track for the maps (issue #447, research R10, R14): its stays, its window,
the rider's start and finish. Worked out as its positions come, from where it was left (``analysed_to``); every
set-back raises ``analysis_version`` and clears it, and the thread writes what it worked out only if the version is
still the one it read -- a set-back meanwhile wins, and the track is worked again from what is then held.
"""

import datetime
import zoneinfo

from django.db.models import F, Max, OuterRef, Subquery
from django.utils import timezone

from event_photos.bindings import parse_line
from event_photos.models import IssuedBib
from protocols.models import ONLINE_JUDGE_DEVICE, GroupTimesUpload, StartListUpload
from protocols.streams import group_name, one_line

from . import crossings, geometry, line, pieces
from .crossings import Point
from .models import (
    FINISH_POINT,
    STAY_LEAST_S,
    Crossing,
    Gate,
    GateKind,
    Piece,
    PieceState,
    SourceKind,
    Track,
    TrackSource,
)

#: A stay: a stretch of at least STAY_LEAST_S in which every position lies within this of the stretch's first.
STAY_RADIUS_M = 100.0
#: The reader's window opens at the rider's first position this near a start gate of their group.
START_NEAR_M = 500.0
_EPOCH = datetime.date(1970, 1, 1)
#: The devices whose group lines are the event's wall time, as ``clock`` writes them; another device's are read as
#: its zone's standard time, as the protocol generator reads a chronometer's (R10).
_WALL_DEVICES = (ONLINE_JUDGE_DEVICE, "virtual-race-")


def _ms(moment: datetime.datetime) -> int:
    return int(moment.timestamp() * 1000)


def _moment(ms: int) -> datetime.datetime:
    return datetime.datetime.fromtimestamp(ms / 1000, tz=datetime.UTC)


# -- Stays -------------------------------------------------------------------------------------------------------------


def stays_step(stays: list, candidate: dict | None, points: list[Point]) -> tuple[list, dict | None]:
    """The stays carried on over the next positions: a stretch from a position on, while every next one lies within
    STAY_RADIUS_M of it; once it is STAY_LEAST_S long it is a stay, lengthened as it goes on. A break ends it."""
    stays = [list(s) for s in stays]
    for point in points:
        if (
            candidate is None
            or point.after_break
            or geometry.metres((candidate["lat"], candidate["lon"]), point.place) > STAY_RADIUS_M
        ):
            candidate = {"from": point.t, "lat": point.lat, "lon": point.lon, "last": point.t}
            continue
        candidate["last"] = point.t
        if candidate["last"] - candidate["from"] >= STAY_LEAST_S * 1000:
            if stays and stays[-1][0] == candidate["from"]:
                stays[-1][1] = candidate["last"]
            else:
                stays.append(
                    [candidate["from"], candidate["last"], round(candidate["lat"] * 1e6), round(candidate["lon"] * 1e6)]
                )
    return stays, candidate


# -- The rider's group, start and finish -------------------------------------------------------------------------------


def _gates_of(track: Track) -> list[Gate]:
    return crossings.serving(track)


def _start_list_line(track: Track):
    """The rider's first line of the event's start list as the generator merges it -- devices in id order --, found
    by their ``r<registration>`` reference, else by their bib."""
    entry = track.registration
    if entry is None:
        return None
    bibs = set(IssuedBib.objects.filter(registration=entry, state=IssuedBib.State.ACTIVE).values_list("bib", flat=True))
    by_bib = None
    for upload in StartListUpload.objects.filter(competition_id=entry.competition_id).order_by("device_id"):
        for item in upload.items:
            parsed, _warning = parse_line(item, max_stages=1)
            if entry.pk in parsed.refs:
                return parsed
            if by_bib is None and bibs & set(parsed.bibs):
                by_bib = parsed
    return by_bib


def laps_of(track: Track) -> int:
    """The rider's laps: their start-list line's, else their category's, else one."""
    found = _start_list_line(track)
    if found is not None:
        return found.laps
    category = track.registration.category if track.registration is not None else None
    return category.laps if category is not None and category.laps else 1


def _line_moment(text: str, zone, wall: bool) -> datetime.datetime | None:
    """A stream's ``D H:M:S.mmm`` as a moment: the event's wall time for the site's own devices, its zone's standard
    time for another's, as the generator reads a chronometer's mark."""
    try:
        day, clock = text.strip().split(" ", 1)
        hours, minutes, seconds = clock.split(":")
        local = datetime.datetime.combine(
            _EPOCH + datetime.timedelta(days=int(day)), datetime.time()
        ) + datetime.timedelta(hours=int(hours), minutes=int(minutes), seconds=float(seconds))
    except ValueError:
        return None
    if wall:
        return local.replace(tzinfo=zone).astimezone(datetime.UTC)
    probe = local.replace(tzinfo=zone)
    standard = (probe.utcoffset() or datetime.timedelta()) - (probe.dst() or datetime.timedelta())
    return (local - standard).replace(tzinfo=datetime.UTC)


def _day(moment: datetime.datetime, zone) -> datetime.date:
    """The day of the event's zone a moment falls on: a race of days is a window a day."""
    return moment.astimezone(zone).date()


def _day_end(day: datetime.date, zone) -> datetime.datetime:
    return datetime.datetime.combine(day + datetime.timedelta(days=1), datetime.time(), tzinfo=zone).astimezone(
        datetime.UTC
    )


def group_start(track: Track, day: datetime.date | None = None) -> datetime.datetime | None:
    """The rider's group's start where the site knows one: its line in the event's group-times streams, of the
    smallest priority number among the streams that give that group -- chosen a group at a time, as the generator
    chooses --, the first in the streams' order where two share it; with ``day``, only a start on that day of the
    event's zone -- the day before's start is no start of today's stage."""
    entry = track.registration
    if entry is None:
        return None
    group = group_name(entry.category)
    rows = GroupTimesUpload.objects.filter(competition_id=entry.competition_id).order_by("priority", "device_id")
    zone = entry.competition.timezone or zoneinfo.ZoneInfo("UTC")
    for row in rows:
        wall = row.device_id.startswith(_WALL_DEVICES)
        for item in row.items:
            fields = item.split("#")
            if len(fields) > 1 and one_line(fields[0]) == group:
                moment = _line_moment(fields[1], zone, wall)
                if moment is not None and (day is None or _day(moment, zone) == day):
                    return moment
    return None


def start_of(track: Track, day: datetime.date | None = None) -> datetime.datetime | None:
    """The rider's start: their group's start and their own start delay, else their first counted crossing of a
    start gate of their group -- a start at will; with ``day``, that day's of the event's zone."""
    start = group_start(track, day)
    if start is not None:
        found = _start_list_line(track)
        return start + datetime.timedelta(seconds=found.shift_s if found is not None else 0)
    gates = [g for g in _gates_of(track) if g.is_start]
    rows = crossings.starting(Crossing.objects.filter(track=track, counted=True, gate__in=gates))
    if day is not None:
        zone = track.tracking.competition.timezone
        begins = datetime.datetime.combine(day, datetime.time(), tzinfo=zone).astimezone(datetime.UTC)
        rows = rows.filter(at__gte=begins, at__lt=_day_end(day, zone))
    first = rows.order_by("at").first()
    return first.at if first is not None else None


def finish_of(track: Track, day: datetime.date | None = None) -> datetime.datetime | None:
    """The rider's finish: as many counted crossings of their finish line after their start as their laps. A crossing
    within the pause after the start, where the finish gate is a start gate too, is the rider rolling over the line.
    With ``day``, that day's of the event's zone: each stage's laps counted from its own start."""
    start = start_of(track, day)
    if start is None:
        return None
    finishes = [g for g in _gates_of(track) if FINISH_POINT in g.points()]
    rows = Crossing.objects.filter(track=track, counted=True, gate__in=finishes, at__gt=start)
    if day is not None:
        rows = rows.filter(at__lt=_day_end(day, track.tracking.competition.timezone))
    passes = []
    for row in rows.order_by("at"):
        if crossings.point_of(row.gate, row.forward) != FINISH_POINT:
            continue  # the other way of a line passed either way as two points times another point
        if row.gate.is_start and row.at - start <= datetime.timedelta(seconds=row.gate.pause_s):
            continue
        passes.append(row.at)
    laps = laps_of(track)
    return passes[laps - 1] if len(passes) >= laps else None


# -- The window --------------------------------------------------------------------------------------------------------


def _near_start(gates: list[Gate], point: Point) -> bool:
    for gate in gates:
        if gate.kind == GateKind.CIRCLE and gate.lat is not None and gate.lon is not None:
            centre = (gate.lat, gate.lon)
        elif gate.a_lat is not None and gate.a_lon is not None and gate.b_lat is not None and gate.b_lon is not None:
            # halfway the short way round: a line across the antimeridian has its middle there, not at longitude 0
            centre = ((gate.a_lat + gate.b_lat) / 2, gate.a_lon + geometry.east_of(gate.b_lon, gate.a_lon) / 2)
        else:
            continue
        if geometry.metres(centre, point.place) <= START_NEAR_M:
            return True
    return False


def _recording_end(track: Track) -> datetime.datetime | None:
    """Where every phone of the rider said its recording ended: the last moment held so far, moved on by a late piece.
    A rider's file says nothing of it."""
    phones = list(TrackSource.objects.filter(track=track, kind=SourceKind.PHONE))
    if not phones or any(p.finished_pieces is None for p in phones):
        return None
    return Piece.objects.filter(track=track, state=PieceState.HELD).aggregate(last=Max("t_last"))["last"]


def analyse(track: Track) -> bool:
    """The track's stays and window worked on from where they were left; False when a set-back came meanwhile."""
    version = track.analysis_version
    # as far as the held pieces reach, whatever the runs keep: a worse phone's piece past a better one's end is read
    # by no run, and left behind it would be asked for again every round
    # nothing from a phone's clock ahead of the site's: it would carry where the analysis was left into the future,
    # and every true piece after it would set the track back
    lead = timezone.now() + pieces.CLOCK_LEAD
    held = Piece.objects.filter(track=track, state=PieceState.HELD, t_last__lte=lead)
    newest = held.aggregate(last=Max("t_last"))["last"]
    runs = line.best_runs(track, since=track.analysed_to)
    # inside the event's days as they are now: a piece held whole keeps positions of days since moved, which open no
    # window and close none
    days_from, days_to = track.tracking.window()
    start, end = _ms(days_from), _ms(min(days_to, lead))
    points = [
        p
        for _piece, pts in runs
        for p in pts
        if (track.analysed_to is None or p.t > _ms(track.analysed_to)) and start <= p.t <= end
    ]
    stays, candidate = stays_step(track.stays, track.stay_candidate, points)
    zone = track.tracking.competition.timezone
    shown_from = track.shown_from
    starts = [g for g in _gates_of(track) if g.is_start]
    shown_day = None
    if track.tracking.stages_by_day:
        # a window a day of the event's own: it opens at the day's first position near a start gate, so a race of days
        # shows each stage -- none on the margin's days, where a phone left recording passes the start town (review)
        event = track.tracking.competition
        first_day, last_day = event.date_start, event.date_end or event.date_start
        shown_day = _day(shown_from, zone) if shown_from is not None else None
        # the next day's first moment, worked out once a window rather than for each of a day's thousands of points
        next_day = _ms(_day_end(shown_day, zone)) if shown_day is not None else None
        for point in points if starts else ():
            if (next_day is None or point.t >= next_day) and _near_start(starts, point):
                day = _day(_moment(point.t), zone)
                if first_day <= day <= last_day:
                    shown_from, shown_day = _moment(point.t), day
                    next_day = _ms(_day_end(shown_day, zone))
    elif shown_from is None:
        # one race: its window opens once, at the first position near a start gate, and runs on through midnight
        opening = next((p for p in points if starts and _near_start(starts, p)), None)
        shown_from = _moment(opening.t) if opening is not None else None
    finished = finish_of(track, shown_day)
    reached = [m for m in (_moment(points[-1].t) if points else None, newest, track.analysed_to) if m is not None]
    analysed_to = max(reached) if reached else None
    return bool(
        Track.objects.filter(pk=track.pk, analysis_version=version).update(
            stays=stays,
            stay_candidate=candidate,
            shown_from=shown_from,
            shown_to=_window_end(track, finished, shown_day) if shown_from is not None else None,
            finished_at=finished,
            analysed_to=analysed_to,
        )
    )


def _window_end(track: Track, finished: datetime.datetime | None, day: datetime.date | None) -> datetime.datetime:
    """The window closes at the rider's finish, every phone's word that the recording ended, the day's end -- the
    next day's stage opens a window of its own -- or the event's end."""
    ends = [finished, _recording_end(track), track.tracking.window()[1]]
    if day is not None:
        ends.append(_day_end(day, track.tracking.competition.timezone))
    return min(m for m in ends if m is not None)


def ask_finish(tracks) -> int:
    """The tracks' finishes and windows' ends worked out again by the thread (R14) -- their start list or a group's
    start moved, which changes nothing a track's file says: no file is read again."""
    return tracks.update(finish_asked_at=timezone.now())


def finishes_asked():
    return (
        Track.objects.filter(finish_asked_at__isnull=False, tracking__enabled=True)
        .select_related("tracking__competition", "registration__category")
        .order_by("finish_asked_at")
    )


def refinish(track: Track) -> bool:
    """The rider's finish and the window's end from the rows as they are now; written only if neither a set-back nor
    another ask came meanwhile -- a set-back works them out with the rest."""
    asked, version = track.finish_asked_at, track.analysis_version
    shown_from, zone = track.shown_from, track.tracking.competition.timezone
    day = _day(shown_from, zone) if shown_from is not None and track.tracking.stages_by_day else None
    finished = finish_of(track, day)
    return bool(
        Track.objects.filter(pk=track.pk, analysis_version=version, finish_asked_at=asked).update(
            finished_at=finished,
            shown_to=_window_end(track, finished, day) if track.shown_from is not None else None,
            finish_asked_at=None,
        )
    )


def set_back(tracks) -> int:
    """The tracks' analysis worked again from their beginning (R14): a gate, a rider's category, the event's days,
    margin or place, a group's start, laps or the start list changed, or a piece came behind it."""
    return tracks.update(
        analysed_to=None,
        stays=[],
        stay_candidate=None,
        shown_from=None,
        shown_to=None,
        finished_at=None,
        analysis_version=F("analysis_version") + 1,
    )


def to_analyse(tracking_ids=None):
    """The tracks with something new: never analysed, or held positions past where the analysis was left -- a piece
    waiting outside the days is not held."""
    held = Piece.objects.filter(
        track=OuterRef("pk"), state=PieceState.HELD, t_last__lte=timezone.now() + pieces.CLOCK_LEAD
    )
    # by the pieces' index, a track at a time: the greatest of them all joined every piece of every event, every round
    newest = Subquery(held.order_by("-t_last").values("t_last")[:1])
    tracks = Track.objects.annotate(newest=newest).filter(tracking__enabled=True)
    if tracking_ids is not None:
        tracks = tracks.filter(tracking_id__in=tracking_ids)
    return (
        tracks.filter(newest__isnull=False)
        .exclude(analysed_to__gte=F("newest"))
        .select_related("tracking__competition", "registration__category")
    )
