"""The organizer's watch of an event's riders (issue #447, US7, FR-037, FR-038): who is silent, whose track has holes,
their phones and batteries -- the silent first. Every entry with a key or a track, and every track whose entry was
deleted, read only."""

import datetime
import itertools

from django.db.models import Max, Sum
from django.utils import timezone

from event_photos.bindings import line_bibs
from registrations.models import CompetitionRegistration

from . import exchange
from .models import EventTracking, HelpCall, Piece, PieceState, SourceKind, Track, TrackerKey, TrackSource


def _ms(moment: datetime.datetime | None) -> int | None:
    return int(moment.timestamp() * 1000) if moment is not None else None


def missing(track: Track) -> list[list[int]]:
    """The holes of missing pieces: where a phone's numbers jump and no other phone's pieces cover the time."""
    held = list(Piece.objects.filter(track=track, state=PieceState.HELD).order_by("source_id", "seq"))
    holes = []
    for before, after in itertools.pairwise(held):
        if before.source_id == after.source_id and after.seq > before.seq + 1 and before.t_last and after.t_first:
            holes.append((before.t_last, after.t_first))
    found: list[list[int]] = []
    for start, end in holes:
        covered = any(p.t_first <= start and p.t_last >= end for p in held if p.t_first and p.t_last)
        if not covered:
            found.append([int(start.timestamp() * 1000), int(end.timestamp() * 1000)])
    return sorted(found)


def _battery(track: Track) -> int | None:
    """The battery of the rider's newest position that has a reading, by its own time: of the positions ahead of the
    track and the last held piece's end -- -1 is a phone that has none (the contract)."""
    known = [(p.get("t", 0), p.get("battery")) for p in track.ahead]
    last = Piece.objects.filter(track=track, state=PieceState.HELD).order_by("-t_last").first()
    if last is not None and last.last:
        known.append((last.last.get("t", 0), last.last.get("battery")))
    readings = [(t, battery) for t, battery in known if isinstance(battery, int) and battery >= 0]
    return max(readings)[1] if readings else None


def _row(tracking: EventTracking, track: Track | None, entry, bibs: dict, now) -> dict:
    sources = list(TrackSource.objects.filter(track=track)) if track is not None else []
    phones = [s for s in sources if s.kind == SourceKind.PHONE]
    pieces = Piece.objects.filter(track=track) if track is not None else Piece.objects.none()
    keys = TrackerKey.objects.filter(registration=entry, revoked_at__isnull=True) if entry is not None else []
    newest = track.newest_at if track is not None else None
    return {
        "registration": entry.pk if entry is not None else None,
        "track": track.pk if track is not None else None,
        "name": entry.display_name if entry is not None else (track.user.get_full_name() if track else ""),
        "bib": bibs.get(entry.pk, "") if entry is not None else "",
        "group": entry.category.name if entry is not None and entry.category is not None else "",
        "last_piece_at": _ms(pieces.aggregate(last=Max("received_at"))["last"]),
        "newest_at": _ms(newest),
        "silent_s": int((now - newest).total_seconds()) if newest is not None else None,
        # past the event's limit (FR-037): marked on the page and the map
        "silent": newest is not None and (now - newest).total_seconds() >= tracking.silent_after_s,
        "missing": missing(track) if track is not None else [],
        "battery": _battery(track) if track is not None else None,
        "phones": [
            {
                "key": key.pk,
                "source": key.installation[:12],
                "last_at": _ms(key.used_at),
            }
            for key in keys
        ],
        "finished": track is not None and track.finished_at is not None,
        "whole": bool(phones) and all(exchange.whole(s, tracking) for s in phones),
        "help": track is not None
        and HelpCall.objects.filter(track=track, called_off_at__isnull=True, answered_at__isnull=True).exists(),
        "hidden": track is not None and track.hidden_at is not None,
        "mocked": pieces.aggregate(n=Sum("mocked"))["n"] or 0,
        "files": [
            {
                "file": s.pk,
                "name": s.file_name,
                "state": s.file_state,
                "reason": s.file_reason,
                "overlap_s": s.overlap_s,
                "median_m": s.median_m,
            }
            for s in sources
            if s.kind == SourceKind.FILE
        ],
    }


def riders(tracking: EventTracking) -> list[dict]:
    """Every entry of the event with a key or a track, and the tracks whose entry is gone; the silent first."""
    now = timezone.now()
    held = list(Track.objects.filter(tracking=tracking).select_related("user"))
    tracks = {t.registration_id: t for t in held if t.registration_id is not None}
    entries = CompetitionRegistration.objects.filter(competition_id=tracking.competition_id).select_related("category")
    keyed = set(
        TrackerKey.objects.filter(registration__in=entries, revoked_at__isnull=True).values_list(
            "registration_id", flat=True
        )
    )
    shown = [e for e in entries if e.pk in tracks or e.pk in keyed]
    bibs = line_bibs(registration__in=shown)
    rows = [_row(tracking, tracks.get(e.pk), e, bibs, now) for e in shown]
    rows += [_row(tracking, t, None, bibs, now) for t in held if t.registration_id is None]  # each, entry gone
    return sorted(rows, key=lambda r: (-(r["silent_s"] if r["silent_s"] is not None else -1), r["name"]))
