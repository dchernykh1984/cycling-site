"""What a reader is shown of an event's riders (issue #447, research R10), built by the background thread for each
level of reader and saved as ``ShownMarks``: a reader's poll only reads what was built, and the browser never holds
what the reader may not see.

Editors are given every rider with a track, where they are now. Any other reader is given a rider only once their
shown moment -- now less the event's delay, or with "movement only" the moment their moving time was the delay less
than it is at the end of what is analysed -- has reached the rider's window, each where they were at that moment;
never a rider whose entry is deleted or whom an editor hid.
"""

import datetime
import functools
import itertools

from django.db.models import OuterRef, Q, Subquery
from django.utils import timezone

from event_photos.bindings import line_bibs

from . import crossings, pieces
from .models import (
    FINISH_POINT,
    EventTracking,
    Gate,
    HelpCall,
    LinePoint,
    MarkField,
    Piece,
    PieceState,
    ShownLevel,
    ShownMarks,
    Track,
)


def _ms(moment: datetime.datetime) -> int:
    return int(moment.timestamp() * 1000)


def _moment(ms: int) -> datetime.datetime:
    return datetime.datetime.fromtimestamp(ms / 1000, tz=datetime.UTC)


@functools.lru_cache(maxsize=1024)
def _movement(
    track: Track, analysis_version: int, since: datetime.datetime, until: datetime.datetime
) -> list[tuple[int, int]]:
    """The stretches of movement between two moments: covered by held positions and outside the stays; unknown time
    is not movement. Kept while the track's analysis stands: a round every five seconds read every piece of a race of
    several days again."""
    covered: list[list[int]] = []
    for first, last in (
        Piece.objects.filter(track=track, state=PieceState.HELD, t_last__gte=since, t_first__lte=until)
        .order_by("t_first")
        .values_list("t_first", "t_last")
    ):
        if first is None or last is None:
            continue
        a, b = max(_ms(first), _ms(since)), min(_ms(last), _ms(until))
        if covered and a <= covered[-1][1]:
            covered[-1][1] = max(covered[-1][1], b)
        elif a <= b:
            covered.append([a, b])
    out = []
    for a, b in covered:
        parts = [(a, b)]
        for stay_from, stay_to, _lat, _lon in track.stays:
            parts = [part for x, y in parts for part in _without(x, y, stay_from, stay_to)]
        out += parts
    return out


def _without(a: int, b: int, cut_from: int, cut_to: int) -> list[tuple[int, int]]:
    if cut_to <= a or cut_from >= b:
        return [(a, b)]
    return [part for part in ((a, cut_from), (cut_to, b)) if part[1] > part[0]]


def shown_moment(track: Track, tracking: EventTracking, now: datetime.datetime) -> datetime.datetime | None:
    """A reader's moment of the rider: now less the delay, or by movement; None while it has not reached the window."""
    if track.shown_from is None:
        return None
    if not tracking.delay_moving_only:
        moment = now - datetime.timedelta(seconds=tracking.delay_s)
    else:
        end = track.analysed_to or track.shown_from
        moving = _movement(track, track.analysis_version, track.shown_from, end)
        target = sum(b - a for a, b in moving) - tracking.delay_s * 1000
        if target < 0:
            return None
        moment = track.shown_from
        for a, b in moving:
            if target <= b - a:
                moment = _moment(a + target)
                break
            target -= b - a
    return moment if moment >= track.shown_from else None


def newest_place(track: Track) -> dict | None:
    """The rider's newest position the site holds, of any of their phones, by its own time: what a call is given
    when its request tells none newer (research R12)."""
    return _where(track, None, ahead_too=True)


#: A track's newest line point and its newest held piece, either None where it has none.
Newest = tuple[LinePoint | None, Piece | None]


def _held_ends():
    """The pieces a position may be taken from: held, with a last one."""
    return Piece.objects.filter(state=PieceState.HELD, last__isnull=False)


def _newest_of(tracks: list[Track], until: datetime.datetime) -> dict[int, Newest]:
    """Each track's newest line point and held piece up to ``until``, read for all of them at once: asked for rider by
    rider, one round of an event of three hundred cost fourteen hundred queries, every five seconds."""
    points = LinePoint.objects.filter(track=OuterRef("pk"), moment__lte=until).order_by("-moment")
    held = _held_ends().filter(track=OuterRef("pk"), t_last__lte=until).order_by("-t_last")
    asked = list(
        Track.objects.filter(pk__in=[track.pk for track in tracks]).values_list(
            "pk", Subquery(points.values("pk")[:1]), Subquery(held.values("pk")[:1])
        )
    )
    point_of = LinePoint.objects.in_bulk([point for _track, point, _piece in asked if point is not None])
    piece_of = Piece.objects.in_bulk([piece for _track, _point, piece in asked if piece is not None])
    return {track: (point_of.get(point), piece_of.get(piece)) for track, point, piece in asked}


def _where(
    track: Track,
    until: datetime.datetime | None,
    ahead_too: bool,
    since: datetime.datetime | None = None,
    newest: Newest | None = None,
) -> dict | None:
    """The rider's last position at or before ``until`` (now when None) and, for a reader, at or after ``since``,
    the window's opening -- the way from home is never shown, not one thinned step of it: of the line, the pieces'
    ends and, where allowed, the positions ahead of the track -- never one stamped ahead of the site's clock, a
    phone's wrong clock, held in a piece or not. ``newest``: the track's, read with the others' (_newest_of); what of
    it is after the moment asked is looked for again behind that."""
    latest = timezone.now() + pieces.CLOCK_LEAD
    until = latest if until is None else min(until, latest)
    found: list[tuple[int, float, float]] = []
    last, piece = newest if newest is not None else (None, None)
    if newest is None or (last is not None and last.moment > until):
        last = LinePoint.objects.filter(track=track, moment__lte=until).order_by("-moment").first()
    if last is not None and (since is None or last.moment >= since):
        found.append((_ms(last.moment), last.lat, last.lon))
    if newest is None or (piece is not None and piece.t_last is not None and piece.t_last > until):
        piece = _held_ends().filter(track=track, t_last__lte=until).order_by("-t_last").first()
    if piece is not None and piece.last and piece.t_last is not None and (since is None or piece.t_last >= since):
        found.append((piece.last["t"], piece.last["lat"] / 1e6, piece.last["lon"] / 1e6))
    if ahead_too:
        low, high = _ms(since) if since is not None else 0, _ms(until)
        found += [(p["t"], p["lat"] / 1e6, p["lon"] / 1e6) for p in track.ahead if low <= p["t"] <= high]
    if not found:
        return None
    t, lat, lon = max(found)
    return {"t": t, "lat": lat, "lon": lon}


def _fields(track: Track, tracking: EventTracking, bibs: dict[int, str]) -> dict:
    entry = track.registration
    if entry is None:
        return {}
    values = {
        MarkField.NAME: entry.display_name,
        MarkField.BIB: bibs.get(entry.pk, ""),
        MarkField.GROUP: entry.category.name if entry.category is not None else "",
        MarkField.TEAM: entry.team.name if entry.team is not None else "",
        MarkField.CITY: entry.city,
    }
    return {name: values[MarkField(name)] for name in tracking.mark_fields}


def ask(competition_id: int) -> None:
    """The event's marks to be built again by the thread, also once its days are over: a rider an editor hid or showed
    again, an entry deleted -- the marks built last are otherwise kept for good."""
    EventTracking.objects.filter(competition_id=competition_id).update(shown_asked_at=timezone.now())


def build(tracking: EventTracking, now: datetime.datetime | None = None) -> None:
    """Both levels' marks of the event, saved for its readers' polls."""
    now = now or timezone.now()
    tracks = list(
        Track.objects.filter(tracking=tracking, registration__isnull=False).select_related(
            "registration__category", "registration__team"
        )
    )
    bibs = line_bibs(registration_id__in=[t.registration_id for t in tracks])
    gates = list(Gate.objects.filter(tracking=tracking).prefetch_related("categories"))
    calling = set(
        HelpCall.objects.filter(track__in=tracks, called_off_at__isnull=True, answered_at__isnull=True).values_list(
            "track_id", flat=True
        )
    )
    built = ShownMarks.objects.filter(tracking=tracking, level=ShownLevel.READER).first()
    last = {str(r["registration"]): r for r in built.riders} if built is not None else {}
    editors, readers, shown_at, opened_at = [], [], {}, {}
    newest_of = behind_of = _newest_of(tracks, timezone.now() + pieces.CLOCK_LEAD)
    if tracking.delay_s and not tracking.delay_moving_only:
        behind_of = _newest_of(tracks, now - datetime.timedelta(seconds=tracking.delay_s))
    for track in tracks:
        newest, behind = newest_of.get(track.pk, (None, None)), behind_of.get(track.pk, (None, None))
        fields = _fields(track, tracking, bibs)
        here = _where(track, None, ahead_too=True, newest=newest)
        if here is not None:
            silent = int((now - track.newest_at).total_seconds()) if track.newest_at else None
            editors.append(
                {
                    "registration": track.registration_id,
                    "fields": fields,
                    "lat": here["lat"],
                    "lon": here["lon"],
                    "at": here["t"],
                    "silent_s": silent,
                    "finished": track.finished_at is not None,
                    "help": track.pk in calling,
                }
            )
        key = str(track.registration_id)
        rider = _for_reader(track, tracking, now, fields, crossings.serving(track, gates), newest, behind)
        if rider is None and built is not None and _set_back(track) and key in last and key in built.opened_at:
            rider = _kept(track, tracking, now, fields, last[key], built.shown_at[key], built.opened_at[key], behind)
        if rider is not None:
            rider["help"] = track.pk in calling  # to everyone who sees the rider (FR-042)
            readers.append(rider)
            shown_at[key] = rider.pop("_moment")
            opened_at[key] = rider.pop("_from")
    for level, riders, moments, openings in (
        (ShownLevel.EDITOR, editors, {}, {}),
        (ShownLevel.READER, readers, shown_at, opened_at),
    ):
        ShownMarks.objects.update_or_create(
            tracking=tracking,
            level=level,
            defaults={"built_at": now, "riders": riders, "shown_at": moments, "opened_at": openings},
        )
    # only the ask this row was read with is spent: one that came after -- a setting changed while the round built
    # other events first -- is built again next round, from the row as it is then
    EventTracking.objects.filter(pk=tracking.pk, shown_asked_at=tracking.shown_asked_at).update(shown_asked_at=None)


def _set_back(track: Track) -> bool:
    """The track's analysis was set back and has not caught up again: its window and shown moment are unknown, not
    gone -- a hidden rider, or one whose entry was rejected, is never kept."""
    return track.analysed_to is None and track.hidden_at is None and not _rejected(track)


def _rejected(track: Track) -> bool:
    """Its entry was rejected: riders are the entries not rejected (R9)."""
    return track.registration is not None and track.registration.is_rejected


def _kept(
    track: Track,
    tracking: EventTracking,
    now: datetime.datetime,
    fields: dict,
    was: dict,
    was_at: int,
    opened: int,
    newest: Newest,
) -> dict | None:
    """While its analysis is set back, a rider as last built -- nothing new until it catches up, and no vanishing
    from the map for the minutes it takes --, cut at the earlier of then and their shown moment now, so a delay raised
    meanwhile holds (R10); none once that moment falls before the window opened -- the way from home is never shown.
    None by movement: that moment is the analysis's alone to know."""
    if tracking.delay_moving_only:
        return None
    cut = min(was_at, _ms(now - datetime.timedelta(seconds=tracking.delay_s)))
    if cut < opened:
        return None
    rider = {name: value for name, value in was.items() if name != "silent_s"}
    if cut < was_at:
        here = _where(track, _moment(cut), ahead_too=True, since=_moment(opened), newest=newest)
        if here is None:
            return None
        rider |= {"lat": here["lat"], "lon": here["lon"], "at": here["t"], "finished": False, "stopped": False}
    if not tracking.delay_s and track.newest_at is not None:
        rider["silent_s"] = int((now - track.newest_at).total_seconds())
    return rider | {"fields": fields, "_moment": cut, "_from": opened}


def _finish_ahead(track: Track, gates: list[Gate], newest: Newest) -> datetime.datetime | None:
    """The first finish among the positions ahead of the track, each with the one before it, coarsely, as they come:
    a reader is shown nothing past it until the analysis has read the piece that holds it (R10) -- a lap's crossing
    too, for that minute. A start gate's crossing within its pause of the window's opening is the rider rolling over
    the line at the start."""
    finishes = [gate for gate in gates if FINISH_POINT in gate.points()]
    if not finishes or not track.ahead:
        return None
    seam = _where(track, None, ahead_too=False, newest=newest)
    chain = [crossings.Point(seam["t"], seam["lat"], seam["lon"], 0)] if seam is not None else []
    chain += sorted((crossings.Point.brief(p) for p in track.ahead), key=lambda p: p.t)
    opened = _ms(track.shown_from) if track.shown_from is not None else None
    for first, second in itertools.pairwise(chain):
        for gate in finishes:
            crossed = crossings.found(gate, first, second)
            if crossed is None or crossings.point_of(gate, crossed.forward) != FINISH_POINT:
                continue
            at = int(first.t + crossed.fraction * (second.t - first.t))
            if gate.is_start and opened is not None and at - opened <= gate.pause_s * 1000:
                continue
            return _moment(at)
    return None


def _for_reader(
    track: Track,
    tracking: EventTracking,
    now: datetime.datetime,
    fields: dict,
    gates: list[Gate],
    newest: Newest,
    behind: Newest,
) -> dict | None:
    """``newest``: the track's by now; ``behind``: by the readers' moment, where the event's delay names one."""
    if track.hidden_at is not None or _rejected(track):
        return None
    moment = shown_moment(track, tracking, now)
    if moment is None:
        return None
    finish = track.finished_at
    finished = finish is not None and now - datetime.timedelta(seconds=tracking.delay_s) >= finish
    until: datetime.datetime = moment
    if finish is not None and finished:
        until = finish  # the finish line is no secret, and nothing after it is shown
    elif track.shown_to is not None:
        until = min(moment, track.shown_to)
    if not finished and not tracking.delay_moving_only:
        ahead = _finish_ahead(track, gates, newest)
        if ahead is not None:
            until = min(until, ahead)
    here = _where(track, until, ahead_too=not tracking.delay_moving_only, since=track.shown_from, newest=behind)
    if here is None:
        return None
    rider = {
        "registration": track.registration_id,
        "fields": fields,
        "lat": here["lat"],
        "lon": here["lon"],
        "finished": finished,
        "stopped": track.shown_to is not None and moment >= track.shown_to and not finished,
        "_moment": _ms(until),
        "_from": _ms(track.shown_from) if track.shown_from is not None else None,
    }
    if not tracking.delay_moving_only:
        rider["at"] = here["t"]
    if not tracking.delay_s and track.newest_at is not None:
        rider["silent_s"] = int((now - track.newest_at).total_seconds())
    return rider


def events_to_build():
    """The events whose readers' marks may change: timing by tracks on, inside their days, margin and delay; and any
    event asked to be built again."""
    now = timezone.now()
    asked = Q(shown_asked_at__isnull=False)
    for tracking in EventTracking.objects.filter(Q(enabled=True) | asked).select_related("competition"):
        start, end = tracking.window()
        if tracking.shown_asked_at is not None or start <= now <= end + datetime.timedelta(seconds=tracking.delay_s):
            yield tracking
