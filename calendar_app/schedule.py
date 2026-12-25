"""An event's schedule as its page shows it (issue #614): its own rows and its virtual rides' starts, each at its
moment at the event's place.

An event's own rows are a day within it and a time of day on the clock at its place; their moments are worked out
on each use from the event's dates and its place's zone (#344), a clock time the place skips read with the offset
before the jump and one it passes twice as the first (fold 0). An event held in virtual rides -- the one its page
opens (``virtual_ride``) and every ride or race gathered for it -- also has their starts among its rows, read from
the rides and kept nowhere else: a ride's, each category's in a group race whose categories start apart, and a time
trial's first and last. A cancelled ride gives no row; while every ride is cancelled, the one the page opens gives
its start marked cancelled, and the event has no start.
"""

from __future__ import annotations

import dataclasses
import datetime
from typing import TYPE_CHECKING, Any

from django.db.models import F, Q

if TYPE_CHECKING:
    from calendar_app.models import Competition, CompetitionScheduleItem


@dataclasses.dataclass(frozen=True)
class Row:
    """One row as the page shows it: an event's own (``item``) or one of its rides' starts (``ride``).

    ``moment`` is in UTC, so rows compare and sort as instants whatever the clocks at the place do; ``date`` and
    ``time`` are the row's day and time on the clock at the event's place.
    """

    moment: datetime.datetime
    date: datetime.date
    time: datetime.time
    is_start: bool
    item: CompetitionScheduleItem | None = None
    ride: Any = None  # trainer.models.GroupRide
    category: Any = None  # registrations.models.RegistrationCategory: one category's start in a group race
    last_start: bool = False  # a time trial's last rider's start
    cancelled: bool = False

    @property
    def text(self) -> str:
        """The event's own row's text in the reader's language, the Russian when that one is empty; "" for a
        ride's, whose words the page builds from its ride and category."""
        return (self.item.text or "") if self.item is not None else ""


def caption(row: Row) -> str:
    """A row's words in the active language: an event's own row's text; a ride's, its route's name -- in that language
    as the route's map names it, else as the ride was saved --, with its category's in a group race whose categories
    start apart, or that it is the last rider's start of a time trial.
    """
    from django.utils.translation import get_language, gettext

    from trainer.records import route_names_by_language

    if row.item is not None:
        return row.item.text or ""
    named = route_names_by_language().get(row.ride.route, {})
    words = named.get((get_language() or "")[:2]) or row.ride.route_name or row.ride.route
    if row.category is not None:
        words = f"{words}, {row.category.name}"
    if row.last_start:
        words = gettext("%(route)s: the last rider's start") % {"route": words}
    return words


def rides_of(event: Competition) -> list:
    """The rides the event is held in, by start, cancelled or not; read once and kept on the event."""
    if event.pk is None:
        return []  # an event not saved yet -- a form's, a draft's -- holds no ride
    if "_rides" not in event.__dict__:
        attach_rides([event])
    return event.__dict__["_rides"]


def page_ride(event: Competition) -> int | None:
    """The ride or race the event's page opens ("Go to the virtual ride", the API's ``virtual_ride_url``, its Discord
    room): the one it opens (``virtual_ride``) -- unless that one is cancelled, or a race the event does not hold,
    while the event holds a race still on: then the first of those; None when the one it opens is cancelled or gone
    and it holds none still on. A closed event never lets go of the ride it
    opens, which would be left with no event and open to all (specs/716-invite-only-virtual-rides); its page opens the
    race it holds all the same."""
    from trainer.models import GroupRide

    rides = rides_of(event)
    opened = next((ride for ride in rides if ride.pk == event.virtual_ride), None)
    held = [ride for ride in rides if ride.competition_id == event.pk and not ride.cancelled]
    untimed = opened is not None and opened.kind == GroupRide.Kind.RACE and opened.competition_id != event.pk
    if held and (opened is None or opened.cancelled or untimed):
        return held[0].pk
    # every ride of an event made before a ride and its event were one cancelled, or its ride gone: none to open, a
    # cancelled ride being nobody's
    return event.virtual_ride if opened is not None and not opened.cancelled else None


def attached(events) -> list:
    """``events`` read, each with its rides kept on it (attach_rides): one query for the rides of them all."""
    events = list(events)
    attach_rides(events)
    return events


def attach_rides(events) -> None:
    """Read the rides of every one of ``events`` in one query and keep each event's on it."""
    from trainer.models import GroupRide

    events = [e for e in events if e.pk is not None]
    for event in events:
        event.__dict__["_rides"] = []
    if not events:
        return
    by_id = {e.pk: e for e in events}
    named: dict[int, list] = {}
    for event in events:
        if event.virtual_ride:
            named.setdefault(event.virtual_ride, []).append(event)
    found = list(GroupRide.objects.filter(Q(competition_id__in=by_id) | Q(pk__in=named)).order_by("start_at", "pk"))
    _attach_categories(found)
    for ride in found:
        holders = {e.pk: e for e in named.get(ride.pk, [])}
        if ride.competition_id in by_id:
            holders[ride.competition_id] = by_id[ride.competition_id]
        for event in holders.values():
            event.__dict__["_rides"].append(ride)


def _attach_categories(rides: list) -> None:
    """The categories of every race among ``rides`` whose categories start apart, read in one query and kept on each,
    for its rows (``ride_rows``): a list of events or a calendar feed asks no query of each race (the maintainer,
    2026-12-09)."""
    from registrations.models import RegistrationCategory

    gapped = {ride.competition_id for ride in rides if ride.group_gap_s and ride.competition_id}
    by_event: dict[int, list] = {pk: [] for pk in gapped}
    if gapped:
        listed = RegistrationCategory.objects.filter(competition_id__in=gapped, is_deleted=False)
        for category in listed.order_by("order", "pk"):
            by_event[category.competition_id].append(category)
    for ride in rides:
        if ride.competition_id in by_event:
            ride.__dict__["_categories"] = by_event[ride.competition_id]


def _at(day: datetime.date, time: datetime.time, zone) -> datetime.datetime:
    """``time`` on ``day`` on the clock at the place, in UTC: a time the place skips read with the offset before
    the jump, and one it passes twice as the first of the two (fold 0)."""
    return datetime.datetime.combine(day, time, tzinfo=zone).astimezone(datetime.UTC)


def _own_row(event: Competition, item: CompetitionScheduleItem, zone, held: bool) -> Row:
    day = event.date_start + datetime.timedelta(days=item.day - 1)
    # in an event held in virtual rides, its rides' starts are its starts (FR-002)
    return Row(
        moment=_at(day, item.time, zone), date=day, time=item.time, is_start=item.is_start and not held, item=item
    )


def _ride_row(moment: datetime.datetime, zone, **kwargs) -> Row:
    moment = moment.astimezone(datetime.UTC)
    local = moment.astimezone(zone)
    return Row(moment=moment, date=local.date(), time=local.time().replace(tzinfo=None), **kwargs)


def _ride_rows(event: Competition, zone) -> list[Row]:
    return ride_rows(rides_of(event), event.virtual_ride, zone)


def ride_rows(rides: list, opened: int | None, zone) -> list[Row]:
    """The starts of these rides as rows: each live ride's -- its categories' in a group race whose categories start
    apart, a time trial's first and last --; while every one is cancelled, the start of the one an event's page opens
    (``opened``), marked cancelled. The event form opened from a draft reads its ride's this way."""
    from trainer.race import categories

    live = [r for r in rides if not r.cancelled]
    rows: list[Row] = []
    for ride in live:
        if ride.mode == ride.Mode.ITT:
            rows.append(_ride_row(ride.start_at, zone, is_start=True, ride=ride))
            if ride.last_start_at is not None and ride.last_start_at > ride.start_at:
                rows.append(_ride_row(ride.last_start_at, zone, is_start=False, ride=ride, last_start=True))
            continue
        groups: list = []
        if ride.group_gap_s and ride.competition_id:
            # read with the rides (_attach_categories), else now -- a draft's ride, read on its own
            groups = ride.__dict__["_categories"] if "_categories" in ride.__dict__ else categories(ride.competition)
        if not groups:
            rows.append(_ride_row(ride.start_at, zone, is_start=True, ride=ride))
            continue
        gap = datetime.timedelta(seconds=ride.group_gap_s)
        rows.extend(
            _ride_row(ride.start_at + gap * index, zone, is_start=True, ride=ride, category=category)
            for index, category in enumerate(groups)
        )
    if rides and not live:
        # the one its page opens, else the first: a cancelled row stands for them, so the event gets no time
        shown = next((r for r in rides if r.pk == opened), rides[0])
        rows.append(_ride_row(shown.start_at, zone, is_start=True, ride=shown, cancelled=True))
    return rows


def has_rows(event: Competition) -> bool:
    """Whether the event has a row at all -- its own, or a ride's --, read from what a list already fetched."""
    return event.pk is not None and (bool(event.schedule.all()) or bool(rides_of(event)))


def rows_of(event: Competition, zone=None) -> list[Row]:
    """The event's rows as its page shows them, in order of their day and time as written; its own first at the same
    day and time. The place's zone is worked out only for an event with rows."""
    if not has_rows(event):
        return []
    zone = zone or event.timezone
    held = bool(rides_of(event))
    rows = [_own_row(event, item, zone, held) for item in event.schedule.all()]
    rows.extend(_ride_rows(event, zone))
    # in order of their day and time as written: on a day the clocks jump, a time they skip is still read where it is
    # written, not by the moment it is taken as (the maintainer, 2026-12-09)
    return sorted(rows, key=lambda r: (r.date, r.time, r.item is None, r.item.pk if r.item is not None else 0))


def _timed(rows: list[Row]) -> list[Row]:
    """The rows that give the event a time: none while every ride of an event held in rides is cancelled."""
    if any(r.cancelled for r in rows):
        return []
    return rows


def start_of(rows: list[Row]) -> datetime.datetime | None:
    """The start among an event's rows: the earliest marked as the start and not cancelled, else None."""
    return min((r.moment for r in _timed(rows) if r.is_start), default=None)


def start_moment(event: Competition, zone=None) -> datetime.datetime | None:
    """The event's start: its earliest row marked as the start and not cancelled, else None."""
    return start_of(rows_of(event, zone))


def entry_start(event: Competition, zone=None) -> datetime.datetime | None:
    """Where the event's calendar entry begins: its earliest row, marked or not; None without a schedule and while
    every ride of an event held in rides is cancelled."""
    rows = _timed(rows_of(event, zone))
    return min(r.moment for r in rows) if rows else None


def _end_of(event: Competition, rows: list[Row], zone) -> datetime.datetime | None:
    first, last = min(r.moment for r in rows), max(r.moment for r in rows)
    if last > first:
        return last
    if event.date_end and event.date_end > event.date_start:
        end = _at(event.date_end + datetime.timedelta(days=1), datetime.time(), zone)
        # a row past the last day -- dates cut short where nothing checks the rows, as the admin -- gets no end
        # before its start, which no calendar takes
        return end if end > first else None
    return None


def end_moment(event: Competition, zone=None) -> datetime.datetime | None:
    """Where the event's calendar entry ends (the maintainer, 2026-12-08): its latest row when that is later than its
    earliest; else, for an event over several days, the midnight after its last day at the place; else None."""
    rows = _timed(rows_of(event, zone))  # the place's zone worked out only for an event with rows
    return _end_of(event, rows, zone or event.timezone) if rows else None


def entry_bounds(event: Competition, zone=None) -> tuple[datetime.datetime | None, datetime.datetime | None]:
    """Where the event's calendar entry begins and ends, from one reading of its rows: (None, None) for whole days."""
    rows = _timed(rows_of(event, zone))  # the place's zone worked out only for an event with rows
    if not rows:
        return None, None
    return min(r.moment for r in rows), _end_of(event, rows, zone or event.timezone)


def rides_span(event: Competition) -> tuple[datetime.date, datetime.date] | None:
    """The days of an event's rides' starts that are still to be ridden, at its place, read afresh: the first and the
    last; None while every ride is cancelled, or for an event that holds none."""
    if event.pk is None:
        return None
    attach_rides([event])
    # the starts alone: a time trial's last rider's start, which moves as riders join, adds no day
    starts = [row for row in _ride_rows(event, event.timezone) if row.is_start and not row.cancelled]
    if not starts:
        return None
    return min(row.date for row in starts), max(row.date for row in starts)


def rides_days(event: Competition) -> tuple[datetime.date, datetime.date | None] | None:
    """The days an event held in virtual rides takes (``follow_rides``): from the earlier of its rides' first day and
    its own first row's to the later of their last and its own last row's -- its own rows keep their dates as its
    rides move (the maintainer, 2026-12-09). Its first day and its last, None for one day; None while every ride is
    cancelled, or for an event that holds none."""
    span = rides_span(event)
    if span is None:
        return None
    return with_own_rows(event, *span)


def with_own_rows(
    event: Competition, first: datetime.date, last: datetime.date
) -> tuple[datetime.date, datetime.date | None]:
    """The days from ``first`` to ``last``, reaching the event's own rows where they lie further: its rows keep their
    dates. Its first day and its last, None for one day."""
    own = [event.date_start + datetime.timedelta(days=item.day - 1) for item in _own_items(event)]
    if own:
        first, last = min(first, *own), max(last, *own)
    return first, (last if last > first else None)


def own_days_offered(event: Competition) -> int | None:
    """How many days, counted from its first, an event held in virtual rides still to be ridden offers its own rows: to
    the day after its rides' last -- a finish after midnight -- and no further, however far its own rows have taken its
    days (SCHEDULE_HELD_EXTRA_DAYS). None for an event with no ride to be ridden: its own rows keep to its dates."""
    from calendar_app.models import SCHEDULE_HELD_EXTRA_DAYS

    span = rides_span(event)
    if span is None:
        return None
    return max((span[1] - event.date_start).days + 1, 1) + SCHEDULE_HELD_EXTRA_DAYS


def _own_items(event: Competition) -> list:
    from calendar_app.models import CompetitionScheduleItem

    return list(CompetitionScheduleItem.objects.filter(competition=event).only("day"))


def write_rows(event: Competition, rows: list[dict]) -> None:
    """Make ``rows``, in the shape of ``repeat.own_rows``, the event's own ones, inside the caller's transaction. A
    venue a row may no longer name is left out, the row kept."""
    from calendar_app.forms import _row_venues
    from calendar_app.models import CompetitionScheduleItem

    named = {row["location"] for row in rows if row["location"]}
    venues = set(_row_venues().filter(pk__in=named).values_list("pk", flat=True)) if named else set()
    columns = ("day", "time", "text_ru", "text_kk", "text_en", "is_start", "lat", "lng")
    event.schedule.all().delete()
    CompetitionScheduleItem.objects.bulk_create(
        CompetitionScheduleItem(
            competition=event,
            location_id=row["location"] if row["location"] in venues else None,
            **{name: row[name] for name in columns},
        )
        for row in rows
    )


def follow_rides(event: Competition) -> bool:
    """The one writer of the days of an event held in virtual rides (issue #614): from the day of its rides' earliest
    start to the day of their latest, at its place, read afresh from the rides -- and as far as its own rows, which
    keep their dates: when its first day moves, their days are counted afresh from it. While every ride is cancelled,
    or the event holds none, its days stay. Every listing filters and orders on the dates in the database, so they are
    kept as a copy of the rides' (Complexity Tracking); a ride gathered, cancelled or left, the draft's event saved, the
    event's place, its own rows or its race's categories changed -- on its page or in the admin -- and a ride saved in
    the admin all come here. Returns whether the days changed."""
    days = rides_days(event)
    if days is None:
        return False
    first, date_end = days
    if (event.date_start, event.date_end or event.date_start) == (first, date_end or first):
        return False
    move_days(event, first, date_end)
    # saved, not updated in the database alone: the journal, the search index and IndexNow hear of the new days, as
    # of any other change (the maintainer, 2026-12-09)
    event.save(update_fields=["date_start", "date_end", "updated_at"])
    return True


def move_days(event: Competition, first: datetime.date, date_end: datetime.date | None) -> None:
    """Give the event these days, not saved, its own rows keeping their dates: when its first day moves, their days
    are counted afresh from it."""
    from calendar_app.models import CompetitionScheduleItem

    shift = (event.date_start - first).days
    if shift:
        CompetitionScheduleItem.objects.filter(competition=event).update(day=F("day") + shift)
        getattr(event, "_prefetched_objects_cache", {}).pop("schedule", None)  # read afresh at their new days
    event.date_start, event.date_end = first, date_end


def line_words(title: str, start, zone, day: datetime.date, language: str) -> str:
    """The line a chat shows under a link to an event held in virtual rides (issue #614): its title and its start's day
    and time on the clock at its place -- the day alone while every ride is cancelled -- in ``language``. No longer
    than an event's own line may be (``preview_text``), which its forms and the API show it as: a long title is cut
    short to fit, its day and time kept whole."""
    from django.utils import translation
    from django.utils.text import Truncator
    from django.utils.translation import gettext

    from calendar_app.models import Competition
    from calendar_app.templatetags.calendar_tags import _utc_offset
    from calendar_app.views import day_words

    longest = Competition._meta.get_field("preview_text").max_length or 200
    with translation.override(language):
        if start is None:
            template, words = gettext("%(title)s, %(day)s"), {"day": day_words(day)}
        else:
            there = start.astimezone(zone)
            template = gettext("%(title)s, %(day)s, %(time)s")
            words = {"day": day_words(there.date()), "time": f"{there:%H:%M} ({_utc_offset(there)})"}
        line = template % {"title": title, **words}
        over = len(line) - longest
        if over > 0:
            line = template % {"title": Truncator(title).chars(max(len(title) - over, 1)), **words}
        return line


def link_line(event: Competition, language: str, rows: list[Row] | None = None, zone=None) -> str:
    """The line under a link to an event held in virtual rides, built when shown from its title and its rides' start --
    kept nowhere, so that it never says a start the rides no longer have. ``rows`` and ``zone`` save reading them again
    when the caller has them."""
    zone = zone or event.timezone
    titles = {"ru": event.title_ru, "kk": event.title_kk, "en": event.title_en}
    title = titles.get(language) or event.title_ru or ""
    start = start_of(rows) if rows is not None else start_moment(event, zone)
    return line_words(title, start, zone, event.date_start, language)


def follow(event: Competition) -> None:
    """An event held in virtual rides follows them: its days (``follow_rides``), other ones asked for before no more
    (``changes.settle_days``), and the day and time on the picture the site drew for it (``ride_picture.redraw``), whose
    start may move with its days or without them."""
    from calendar_app import changes, ride_picture

    changes.settle_days(event)
    follow_rides(event)
    ride_picture.redraw(event)


def follow_ride(ride) -> None:
    """Every event held in this ride follows it again: the one its page opens, and the one it was gathered for."""
    from calendar_app.models import Competition

    held = Competition.objects.filter(Q(virtual_ride=ride.pk) | Q(pk=ride.competition_id or 0), is_deleted=False)
    for event in held:
        follow(event)
