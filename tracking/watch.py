"""The organizer's watch of an event's riders (issue #447, US7, FR-037, FR-038): who is silent, whose track has holes,
their phones and batteries -- the silent first. Every entry with a key or a track, and every track whose entry was
deleted, read only."""

import datetime
import itertools
from collections.abc import Mapping, Sequence
from typing import Any, NamedTuple

from django.utils import timezone

from event_photos.bindings import line_bibs
from registrations.models import CompetitionRegistration

from . import exchange
from .models import EventTracking, HelpCall, Piece, PieceState, SourceKind, Track, TrackerKey, TrackSource


def _ms(moment: datetime.datetime | None) -> int | None:
    return int(moment.timestamp() * 1000) if moment is not None else None


def missing(held: Sequence[Mapping[str, Any]]) -> list[list[int]]:
    """The holes of missing pieces: where a phone's numbers jump and no other phone's pieces cover the time -- of a
    track's held pieces, each phone's in their order."""
    holes = []
    for before, after in itertools.pairwise(held):
        jumps = before["source_id"] == after["source_id"] and after["seq"] > before["seq"] + 1
        if jumps and before["t_last"] and after["t_first"]:
            holes.append((before["t_last"], after["t_first"]))
    found: list[list[int]] = []
    for start, end in holes:
        covered = any(p["t_first"] <= start and p["t_last"] >= end for p in held if p["t_first"] and p["t_last"])
        if not covered:
            found.append([int(start.timestamp() * 1000), int(end.timestamp() * 1000)])
    return sorted(found)


def _battery(track: Track, held: Sequence[Mapping[str, Any]]) -> int | None:
    """The battery of the rider's newest position that has a reading, by its own time: of the positions ahead of the
    track and the last held piece's end -- -1 is a phone that has none (the contract)."""
    known = [(p.get("t", 0), p.get("battery")) for p in track.ahead]
    timed = [r for r in held if r["t_last"]]
    last = max(timed, key=lambda r: r["t_last"])["last"] if timed else None
    if last:
        known.append((last.get("t", 0), last.get("battery")))
    readings = [(t, battery) for t, battery in known if isinstance(battery, int) and battery >= 0]
    return max(readings)[1] if readings else None


class _Read(NamedTuple):
    """What the watch reads once for the whole event: the tracks' sources, the entries' phones, the open calls."""

    sources: dict[int, list[TrackSource]]
    keys: dict[int, list[TrackerKey]]
    calling: set[int]


_PIECE = ("source_id", "seq", "state", "t_first", "t_last", "last", "received_at", "mocked")


def _row(tracking: EventTracking, track: Track | None, entry, bibs: dict, now, read: _Read, rows: list[dict]) -> dict:
    """One rider of the watch; ``rows`` are the track's pieces, each phone's in their order."""
    sources = read.sources.get(track.pk, []) if track is not None else []
    phones = [s for s in sources if s.kind == SourceKind.PHONE]
    held = [r for r in rows if r["state"] == PieceState.HELD]
    keys = read.keys.get(entry.pk, []) if entry is not None else []
    newest = track.newest_at if track is not None else None
    return {
        "registration": entry.pk if entry is not None else None,
        "track": track.pk if track is not None else None,
        "name": entry.display_name if entry is not None else (track.user.get_full_name() if track else ""),
        "bib": bibs.get(entry.pk, "") if entry is not None else "",
        # a rejected entry's passings are written nowhere, with a bib or without
        "waits_for_bib": entry is not None and not entry.is_rejected and not bibs.get(entry.pk),
        "group": entry.category.name if entry is not None and entry.category is not None else "",
        "last_piece_at": _ms(max((r["received_at"] for r in rows), default=None)),
        "newest_at": _ms(newest),
        "silent_s": int((now - newest).total_seconds()) if newest is not None else None,
        # past the event's limit (FR-037): marked on the page and the map
        "silent": newest is not None and (now - newest).total_seconds() >= tracking.silent_after_s,
        "missing": missing(held),
        "battery": _battery(track, held) if track is not None else None,
        "phones": [
            {
                "key": key.pk,
                "source": key.installation[:12],
                "last_at": _ms(key.used_at),
            }
            for key in keys
        ],
        "finished": track is not None and track.finished_at is not None,
        "whole": bool(phones)
        and all(exchange.whole(s, tracking, [r for r in rows if r["source_id"] == s.pk]) for s in phones),
        "help": track is not None and track.pk in read.calling,
        "hidden": track is not None and track.hidden_at is not None,
        "mocked": sum(r["mocked"] for r in rows),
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


def without_phone(tracking: EventTracking) -> tuple[int, list[CompetitionRegistration]]:
    """How many entries the event has, and those of them with no phone linked now and none that has ever sent."""
    entries = CompetitionRegistration.objects.filter(competition_id=tracking.competition_id, is_rejected=False)
    linked = TrackerKey.objects.filter(registration__in=entries, revoked_at__isnull=True).values("registration_id")
    sent = TrackSource.objects.filter(track__registration__in=entries, kind=SourceKind.PHONE)
    rest = entries.exclude(pk__in=linked).exclude(pk__in=sent.values("track__registration_id"))
    return entries.count(), list(rest.order_by("last_name", "first_name", "pk"))


def riders(tracking: EventTracking) -> list[dict]:
    """Every entry of the event with a key or a track, and the tracks whose entry is gone; the silent first."""
    now = timezone.now()
    held = list(Track.objects.filter(tracking=tracking).select_related("user"))
    tracks = {t.registration_id: t for t in held if t.registration_id is not None}
    entries = CompetitionRegistration.objects.filter(competition_id=tracking.competition_id).select_related("category")
    read = _Read({}, {}, set())
    for source in TrackSource.objects.filter(track__tracking=tracking):
        read.sources.setdefault(source.track_id, []).append(source)
    for key in TrackerKey.objects.filter(registration__competition_id=tracking.competition_id, revoked_at__isnull=True):
        read.keys.setdefault(key.registration_id, []).append(key)
    read.calling.update(
        HelpCall.objects.filter(
            track__tracking=tracking, called_off_at__isnull=True, answered_at__isnull=True
        ).values_list("track_id", flat=True)
    )
    shown = [e for e in entries if e.pk in tracks or e.pk in read.keys]
    bibs = line_bibs(registration__in=shown)
    # every rider's pieces in one read, one rider's in the memory at a time: hundreds of riders send many thousands
    unread = {t.pk: t for t in held}
    named: dict[int | None, CompetitionRegistration] = {e.pk: e for e in shown}
    pieces = Piece.objects.filter(track__tracking=tracking).order_by("track_id", "source_id", "seq")
    rows = []
    for pk, own in itertools.groupby(pieces.values("track_id", *_PIECE).iterator(), key=lambda p: p["track_id"]):
        track = unread.pop(pk, None)
        if track is not None:  # one come since the tracks were read is the next look's
            entry = named.pop(track.registration_id, None)
            rows.append(_row(tracking, track, entry, bibs, now, read, list(own)))
    rows += [_row(tracking, t, named.pop(t.registration_id, None), bibs, now, read, []) for t in unread.values()]
    rows += [_row(tracking, None, e, bibs, now, read, []) for e in named.values()]
    return sorted(rows, key=lambda r: (-(r["silent_s"] if r["silent_s"] is not None else -1), r["name"]))
