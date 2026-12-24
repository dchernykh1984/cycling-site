"""Repeating an event (issue #613): every rule of it, kept once for the site and the API.

A member repeats a regular event -- a weekly ride -- in a few taps: the copy is the member's own event, on the next
day of the original's weekday, carrying what made the event and nothing of the edition repeated. The add page's
"Repeat" list, "Repeat" under an event's title (the card, ``RepeatCompetitionView``), the full form the card links to
and ``POST /api/v1/competitions/{id}/repeat`` all come here.

Who repeats what (the maintainer, 2026-12-07, and their review of the same day): whoever may edit an event repeats it,
whatever its state; a member from participant up repeats someone else's public event too, unless its author forbade
it -- on the event, or for all their events in the profile -- and unless it is a copy of another member's event
itself. A copy of someone else's event takes less (no links nor files of another organizer's announcement,
registration and regulations; registration on the site off), always waits for review, names its original -- whose
author is told -- and counts against a participant's day of copies. A copy keeps the original's files rather than
writing them again (calendar_app.files).

An event tied to a virtual ride or race is repeated on the virtual ride page, where its ride and room are made
(``ride_of``): nothing here copies it.
"""

import datetime
from functools import partial

from django.conf import settings
from django.core.files.storage import default_storage
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.http import urlencode
from django.utils.translation import gettext as _

from accounts import roles
from accounts.models import User
from locations.models import LocationConflictError, geography_above_is_approved, lock_competition_location

from . import files as event_files
from .models import REGISTRATION_SETTINGS, Competition, CompetitionStatusChange
from .visibility import can_manage_or_own, can_open, is_public, public_events_q

#: How many rows the add page's "Repeat" list shows at most: the issue's "three to five".
CHOICES = 5
#: How many notices of copies a page shows at once, the newest first: the next ones come as these are answered.
NOTICES_AT_ONCE = 3
#: The reminder of the rule among the reminders a member has closed (``User.dismissed_hints``).
RULE_HINT = "repeat_rule"

#: What every copy takes: the event's words in every language and its route.
WORDS = (
    "title_ru",
    "title_kk",
    "title_en",
    "description_ru",
    "description_kk",
    "description_en",
    "preview_text_ru",
    "preview_text_kk",
    "preview_text_en",
    "url_route",
)
#: What only a copy of an event its maker may edit takes: the links that send a reader to its organizer's
#: announcement, registration and regulations -- another organizer's, and another day's, on someone else's.
OWN_LINKS = ("url_announcement", "url_registration", "url_regulations")
#: The files every copy keeps, and those only a copy of an event its maker may edit keeps.
FILES = ("preview_image", "file_route")
OWN_FILES = ("file_announcement", "file_regulations")
#: An event's descriptions, which a list of events need not read: one can carry a megabyte of pictures.
DESCRIPTIONS = ("description", "description_ru", "description_kk", "description_en")
#: A registration category's own fields, which a copy's categories take.
CATEGORY_FIELDS = (
    "name",
    "male",
    "female",
    "birth_from",
    "birth_to",
    "laps",
    "bib_from",
    "bib_to",
    "max_participants",
    "order",
)


class RepeatRefusedError(Exception):
    """Why a repeat was not made, said to the member, with what the caller shows beside it."""

    GONE = "gone"  # no such event, or one the member may not open: a 404
    FORBIDDEN = "forbidden"  # one they see but may not repeat: a 403
    EXISTS = "exists"  # they have the event on that day already: ``existing``
    PLACE = "place"  # its place can no longer take an event
    VIRTUAL_RIDE = "virtual_ride"  # it is repeated on the virtual ride page: ``url``
    DATES = "dates"  # an end before the start
    DAY_CAP = "day_cap"  # a participant's day of copies is used up

    def __init__(self, kind: str, message: str, *, existing=None, url: str = ""):
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.existing = existing
        self.url = url


def edits(user, event) -> bool:
    """Whether ``user`` may edit ``event`` (calendar_app.visibility): a copy of it is a copy of their own event."""
    return can_manage_or_own(user, event)


def within_reach(user, event) -> bool:
    """Whether ``event`` is one ``user`` may come to repeat at all: one they may open, or edit -- an author edits and
    repeats their event an admin hid, as the API lets them (FR-EVT-002). Any other is no event to them: nothing of it
    is shown, and a repeat of it is refused as of one not there."""
    return can_open(user, event) or edits(user, event)


def refusal(user, event) -> str | None:
    """Why ``user`` may not repeat ``event``, in their words; None when they may. Asked about an event they may open:
    one they may not is no event to them, and the callers answer as for one that is not there. A member below
    participant repeats none, their own neither -- a repeat adds an event, as they may not --, whoever made them so
    with their events and their token left."""
    if not roles.at_least(user, roles.REPEAT_EVENTS):
        return _("Only a member with a confirmed address can repeat events.")
    if edits(user, event):
        return None
    if not is_public(event):
        return _("Other members can repeat an event only once it is published for everybody.")
    if event.repeated_from_id:
        return _("This event is a copy of another member's event: only whoever may edit it can repeat it.")
    if event.repeat_forbidden:
        return _("Its author has forbidden others to repeat this event.")
    if event.submitted_by_id and event.submitted_by.forbid_repeats:
        return _("Its author has forbidden others to repeat their events.")
    return None


def may_repeat(user, event) -> bool:
    """Whether ``user`` may repeat ``event`` -- through the card, the full form or the API."""
    return getattr(user, "is_authenticated", False) and refusal(user, event) is None


def ride_of(event) -> int | None:
    """The virtual ride or race ``event`` is tied to whose repeat is made on the virtual ride page with a ride of its
    own: the one of its earliest start not cancelled, which its page shows (issue #614) -- else, every one cancelled,
    the one its page opens, else the first; None for an event tied to none. One its page opens that is no longer on the
    site still ties it: the virtual ride page says it is gone."""
    rides = event.rides()  # by start
    live = [ride for ride in rides if not ride.cancelled]
    if live:
        return live[0].pk
    return event.virtual_ride or (rides[0].pk if rides else None)


def ride_url(event, ride: int, day: datetime.date | None = None) -> str:
    """Where ``event``, tied to the virtual ride ``ride``, is repeated: the virtual ride page, its gather form to be
    filled as that ride was, the start on ``day`` at the ride's wall-clock at the event's place -- by default on the
    repeat's own day (``next_day``), or a week later when that wall-clock is already past today: the gather form
    takes no start in the past. A ride no longer on the site gives the day alone, and the page says it is gone."""
    from trainer.models import GroupRide

    start = GroupRide.objects.filter(pk=ride).values_list("start_at", flat=True).first()
    if start is None:
        day = day or next_day(event)
        return f"{reverse('virtual_ride')}?{urlencode({'repeat': event.pk, 'ride': ride, 'start': day.isoformat()})}"
    zone = event.timezone
    there = timezone.localtime(start, zone)
    asked = day is not None
    # by default on the weekday of the ride's start, which need not be the event's first day's
    day = day or next_day(event, first=there.date())
    at = datetime.datetime.combine(day, there.time().replace(microsecond=0)).replace(tzinfo=zone)
    if not asked and at <= timezone.now():
        at += datetime.timedelta(days=7)
    return f"{reverse('virtual_ride')}?{urlencode({'repeat': event.pk, 'ride': ride, 'start': at.isoformat()})}"


def next_day(event, today: datetime.date | None = None, first: datetime.date | None = None) -> datetime.date:
    """The day a repeat of ``event`` is given: the first day on its weekday that is today or later at its place and
    later than its own first day -- last Sunday's ride goes to the coming Sunday, the coming Sunday's to the one
    after. ``first`` stands for its first day where another day gives the weekday: its ride's (``ride_url``)."""
    first = first or event.date_start
    today = today or timezone.localdate(timezone=event.timezone)
    day = max(today, first + datetime.timedelta(days=1))
    return day + datetime.timedelta(days=(first.weekday() - day.weekday()) % 7)


#: How far from today a repeat may go, ahead or back: further, the day is a slip of the keyboard, and near either end
#: of the calendar the copy's last day or registration deadline would fall off it (the maintainer's reviews,
#: 2026-12-09 and 2026-12-10).
REACH = datetime.timedelta(days=5 * 366)


def too_far(day: datetime.date | None) -> bool:
    """Whether ``day`` lies further from today than a repeat goes (``REACH``), ahead or back."""
    if day is None:
        return False
    today = timezone.localdate()
    return not today - REACH <= day <= today + REACH


#: The earliest day an event may be on. The calendar, the list and the map offer every year from the first event's on.
EARLIEST = datetime.date(1900, 1, 1)


def mistyped(day: datetime.date | None) -> bool:
    """Whether ``day`` can only be a slip for an event's: 2026 typed as "26" is the year 0026. An event may be long past
    -- old results are published too --, and as far ahead as a repeat goes (``REACH``)."""
    return day is not None and not EARLIEST <= day <= timezone.localdate() + REACH


def too_far_text() -> str:
    return _("A repeat goes at most five years from today: choose another day.")


def end_for(event, day: datetime.date) -> datetime.date | None:
    """The last day of a repeat of ``event`` starting on ``day``: a multi-day event keeps its length."""
    if not event.date_end or event.date_end <= event.date_start:
        return None
    return day + (event.date_end - event.date_start)


def _days_of(event) -> int:
    """How many days ``event`` runs: one for an event without a later last day."""
    return (event.date_end - event.date_start).days + 1 if event.date_end and event.date_end > event.date_start else 1


def ride_day(event) -> datetime.date | None:
    """The day, at ``event``'s place, of the ride it is repeated with on the virtual ride page (``ride_of``); None for
    an event tied to none, or to one no longer on the site."""
    from trainer.models import GroupRide

    start = GroupRide.objects.filter(pk=ride_of(event) or 0).values_list("start_at", flat=True).first()
    return timezone.localtime(start, event.timezone).date() if start is not None else None


def own_rows(source, first: datetime.date | None = None) -> list[dict]:
    """The original's own schedule rows a repeat starts with (issue #614): each on the same day of the event, at the
    same time on the clock at its place, with its words and its place, the start marked -- none in an event held in
    virtual rides, whose rides' starts are its starts. A venue since hidden, deleted or awaiting review is left out,
    the row kept, as the edit form leaves it (calendar_app.forms._row_venues). ``first`` counts the days from another
    day than the original's first: its ride's, for a repeat on the virtual ride page, whose event begins on the new
    ride's day -- a row before it has no day there and is left out."""
    from .forms import _row_venues
    from .models import CompetitionScheduleItem

    items = list(CompetitionScheduleItem.objects.filter(competition=source).order_by("day", "time", "pk"))
    named = {item.location_id for item in items if item.location_id}
    venues = set(_row_venues().filter(pk__in=named).values_list("pk", flat=True)) if named else set()
    held = bool(items) and source.held_in_rides
    shift = (first - source.date_start).days if first is not None else 0
    return [
        {
            "day": item.day - shift,
            "time": item.time,
            **{f"text_{code}": getattr(item, f"text_{code}") or "" for code in ("ru", "kk", "en")},
            "location": item.location_id if item.location_id in venues else None,
            "lat": item.lat,
            "lng": item.lng,
            "is_start": item.is_start and not held,
        }
        for item in items
        if item.day - shift >= 1
    ]


def with_start(rows: list[dict], start: datetime.time | None) -> list[dict]:
    """``rows`` (``own_rows``) with their start at ``start`` -- a row of its own on the first day where none is marked
    --; as they are when ``start`` is None."""
    if start is None:
        return rows
    marked = next((row for row in rows if row["is_start"]), None)
    if marked is not None:
        marked["time"] = start
        return rows
    blank = {"text_ru": "", "text_kk": "", "text_en": "", "location": None, "lat": None, "lng": None}
    return [*rows, {"day": 1, "time": start, **blank, "is_start": True}]


def start_clock(event, zone=None) -> datetime.time | None:
    """The time of ``event``'s start on the clock at its place, to the minute -- its own row marked as the start, or
    its rides' earliest (issue #614); None for an event without one."""
    from . import schedule

    if not schedule.has_rows(event):
        return None
    zone = zone or event.timezone
    moment = event.start_moment(zone)
    return moment.astimezone(zone).time().replace(second=0, microsecond=0) if moment is not None else None


def title_key(titles) -> tuple[str, ...]:
    """Titles as a repeat compares them: in every language, ignoring case and the spaces at their ends."""
    return tuple((title or "").strip().casefold() for title in titles)


def titles_of(event) -> tuple[str, ...]:
    return title_key((event.title_ru, event.title_kk, event.title_en))


def choices(user) -> list:
    """The add page's "Repeat" list: the member's own events, neither deleted, hidden nor rejected, one row for those
    with the same titles at the same place on the same weekday at the same start time (``start_clock``) -- the one
    with the latest first day --, the latest first, at most CHOICES: a training at 07:00 and one at 19:00 are two
    events, each its row (the maintainer, 2026-12-10). Grouped by what they say rather than by the event they were
    copied from, so the events cloned before repeating existed fall into their rows too."""
    from django.db.models import prefetch_related_objects

    from . import schedule

    if not getattr(user, "is_authenticated", False):
        return []
    events = (
        Competition.objects.filter(submitted_by=user, is_deleted=False, is_hidden=False)
        .exclude(status=Competition.Status.REJECTED)
        .select_related("location", "submitted_by")
        .defer(*DESCRIPTIONS)
        .order_by("-date_start", "-pk")
    )
    rows: list = []
    seen: set = set()
    zones: dict = {}  # each place's zone once: worked out per event, a place without coordinates was a query each
    read = 0
    while len(rows) < CHOICES:
        # fifty at a time, their rows and rides read in a query each: a member's hundred weekly rides are one row
        chunk = list(events[read : read + 50])
        if not chunk:
            break
        read += len(chunk)
        prefetch_related_objects(chunk, "schedule")
        schedule.attach_rides(chunk)
        for event in chunk:
            if event.location_id not in zones:
                zones[event.location_id] = event.timezone
            key = (
                titles_of(event),
                event.location_id,
                event.date_start.weekday(),
                start_clock(event, zones[event.location_id]),
            )
            if key in seen:
                continue
            seen.add(key)
            rows.append(event)
            if len(rows) == CHOICES:
                break
    return rows


def same_day(user, titles: tuple[str, ...], location_id, day: datetime.date, start: datetime.time | None = None):
    """The member's event, not deleted, with these titles at this place on ``day`` at the ``start`` time (none for an
    event without one, ``start_clock``): a repeat onto it would be a second copy of a tap made twice or a request
    retried. The same training at another time that day is another event (the maintainer, 2026-12-10)."""
    on_day = Competition.objects.filter(submitted_by=user, is_deleted=False, location_id=location_id, date_start=day)
    for event in on_day.select_related("location").defer(*DESCRIPTIONS):
        if titles_of(event) == titles and start_clock(event) == start:
            return event
    return None


def exists_text(event) -> str:
    return _("You already have this event on that day: %(title)s.") % {"title": event.title}


def _copies_of_the_day(user) -> list[datetime.datetime]:
    """When the member added the events naming an original that count against their day of copies, oldest first:
    their copies of other members' events and their repeats of such copies, of the last 24 hours (files.DAY)."""
    since = timezone.now() - event_files.DAY
    return list(
        CompetitionStatusChange.objects.filter(
            added=True,
            changed_at__gte=since,
            competition__submitted_by=user,
            competition__repeated_from__isnull=False,
        )
        .order_by("changed_at")
        .values_list("changed_at", flat=True)
    )


def day_cap_refusal(user) -> str | None:
    """Why a participant may not make another copy of another member's event now, with when they may; None when
    they may, and for an organizer and above."""
    if roles.at_least(user, roles.REPEATS_UNCAPPED):
        return None
    made, cap = _copies_of_the_day(user), settings.REPEATS_PARTICIPANT_DAILY
    if len(made) < cap:
        return None
    free_at = made[len(made) - cap] + event_files.DAY if cap > 0 else None
    wait = max(0, int((free_at - timezone.now()).total_seconds())) if free_at else 0
    return _(
        "You can make at most %(limit)s copies of other members' events in a day. You can make the next one in "
        "%(wait)s."
    ) % {"limit": cap, "wait": event_files.wait_text(wait)}


def gone() -> RepeatRefusedError:
    """The refusal of an event no longer on the site: deleted, or one the member may no longer open."""
    return RepeatRefusedError(RepeatRefusedError.GONE, _("This event is no longer on the site."))


def lock_source(event):
    """``event``'s row, locked, read again: its files are named under the lock that the saves letting them go take,
    so a deletion running at the same time ends first or waits for the copy (calendar_app.files)."""
    source = (
        Competition.objects.select_for_update(of=("self",))
        .select_related("submitted_by")
        .filter(pk=event.pk, is_deleted=False)
        .first()
    )
    if source is None:
        raise gone()
    return source


def original_of(source, user):
    """The other member's event a repeat of ``source`` by ``user`` names: ``source`` itself when it is someone else's,
    else the one ``source`` names, if any -- so its maker's repeats of their copy name the same original."""
    return source.repeated_from if edits(user, source) else source


def as_own(user, source) -> bool:
    """Whether a repeat of ``source`` by ``user`` goes as a repeat of their own event -- published as their form
    publishes it, telling the original's author nothing more: one they may edit, unless it is their copy of someone
    else's event still to be approved, whose words no moderator but its maker has passed and of which its author was
    told nothing yet."""
    return edits(user, source) and (not source.repeated_from_id or source.status == Competition.Status.APPROVED)


def check(
    source,
    user,
    *,
    titles,
    location_id,
    day: datetime.date,
    names_original: bool,
    start: datetime.time | None = None,
) -> None:
    """Refuse a repeat of the locked ``source`` by ``user`` onto ``day``, as ``RepeatRefusedError``, when it may not be
    made: the member may not repeat it, their day of copies is used up, or they have the event on that day already, at
    the ``start`` time the copy would have (``same_day``). Inside the transaction that saves the copy: the member's own
    row is locked first, so two taps or two retries cannot both pass."""
    why = refusal(user, source)
    if why:
        raise RepeatRefusedError(RepeatRefusedError.FORBIDDEN, why)
    list(User.objects.select_for_update().filter(pk=user.pk).values_list("pk", flat=True))
    if names_original:
        over = day_cap_refusal(user)
        if over:
            raise RepeatRefusedError(RepeatRefusedError.DAY_CAP, over)
    existing = same_day(user, titles, location_id, day, start)
    if existing is not None:
        raise RepeatRefusedError(RepeatRefusedError.EXISTS, exists_text(existing), existing=existing)


def kept_files(source, user, fields=None) -> tuple[dict[str, str], list[str]]:
    """The stored files of the locked ``source`` that a copy by ``user`` keeps, by field, and the fields whose file is
    missing from the disk, which it cannot keep. ``fields`` narrows them: those the full form neither removed nor
    replaced."""
    allowed = FILES + (OWN_FILES if edits(user, source) else ())
    kept: dict[str, str] = {}
    missing: list[str] = []
    for field in allowed:
        if fields is not None and field not in fields:
            continue
        name = getattr(source, field).name
        if not name:
            continue
        if default_storage.exists(name):
            kept[field] = name
        else:
            missing.append(field)
    return kept, missing


def status_for(comp, source, user) -> None:
    """The copy's place in review: as for an event added through the form -- an organizer's published at once, unless
    its place awaits approval; a participant's waiting -- save that a copy of someone else's event always waits, an
    organizer's too, and so does its maker's repeat of it while it waits itself (``as_own``), until a moderator other
    than its maker approves it (on its page or in the queue)."""
    publishes = roles.at_least(user, roles.PUBLISH_EVENTS) and geography_above_is_approved(comp.location)
    if as_own(user, source) and publishes:
        comp.status = Competition.Status.APPROVED
        comp.approved_by = user
        comp.approved_at = timezone.now()
    else:
        comp.status = Competition.Status.PENDING_APPROVAL
        comp.approved_by = None
        comp.approved_at = None


def stamp(comp, source, user) -> None:
    """What a repeat of ``source`` by ``user`` writes on the new event ``comp`` whatever door it took: the original it
    names, whether its author is still to be told of it, and registration on the site off on a copy of someone else's
    event or one that waits for review, until its maker turns it on."""
    original = original_of(source, user)
    comp.repeated_from = original
    # told once per maker: a copy of someone else's event is news to its author; its maker's repeats of it are not,
    # once it is approved -- a repeat of it still waiting is told of when public --, nor is anything to an author who
    # is gone, or to the account the events agents post through
    author = original.submitted_by if original is not None else None
    comp.repeat_noticed = not (
        original is not None
        and not as_own(user, source)
        and author is not None
        and author.pk != user.pk
        and not author.is_service_account
    )
    if not edits(user, source) or comp.status != Competition.Status.APPROVED:
        comp.registration_enabled = False
        comp.registration_mode_locked = False


def _shifted_deadline(source, days: int):
    """The source's registration deadline ``days`` later, as a wall-clock at its place (issue #344)."""
    if not source.registration_deadline:
        return None
    zone = source.timezone
    local = timezone.localtime(source.registration_deadline, zone).replace(tzinfo=None)
    return (local + datetime.timedelta(days=days)).replace(tzinfo=zone)


def registration_changes(source, user, day: datetime.date) -> dict:
    """What a repeat changes in ``source``'s registration settings for the full form: switched off on someone else's
    event, the deadline at the same distance from the start."""
    deadline = _shifted_deadline(source, (day - source.date_start).days)
    changes: dict = {
        "registration_deadline": (
            timezone.localtime(deadline, source.timezone).replace(tzinfo=None) if deadline is not None else None
        )
    }
    if not edits(user, source):
        changes["registration_enabled"] = False
    return changes


def form_initial(source, user, day: datetime.date, end: datetime.date | None = None) -> dict:
    """The full event form's fields for a repeat of ``source`` by ``user`` on ``day``, as the card would publish it."""
    own = edits(user, source)
    initial: dict = {name: getattr(source, name) or "" for name in WORDS}
    if own:
        initial.update({name: getattr(source, name) or "" for name in OWN_LINKS})
    initial.update(
        {
            "event_types": list(source.event_types.values_list("pk", flat=True)),
            "disciplines": list(source.disciplines.values_list("pk", flat=True)),
            "location": source.location_id,
            "invite_only": own and source.invite_only,
            "repeat_forbidden": own and source.repeat_forbidden,
            "date_start": day,
            "date_end": end if end is not None else end_for(source, day),
        }
    )
    return initial


def _copy_categories(source, comp) -> None:
    from registrations.models import RegistrationCategory

    RegistrationCategory.objects.bulk_create(
        RegistrationCategory(competition=comp, **{name: getattr(category, name) for name in CATEGORY_FIELDS})
        for category in RegistrationCategory.objects.filter(competition=source, is_deleted=False).order_by(
            "order", "pk"
        )
    )


def _copy_rows(source, comp, start: datetime.time | None) -> None:
    """The original's own schedule rows on its copy, on the same days of the event, the start at ``start`` when given
    (``with_start``): a weekly ride keeps its meeting time and its start (FR-005; the review, 2026-12-10)."""
    from .models import CompetitionScheduleItem

    CompetitionScheduleItem.objects.bulk_create(
        CompetitionScheduleItem(competition=comp, **row) for row in with_start(own_rows(source), start)
    )


def _minute(start: datetime.time | None) -> datetime.time | None:
    """A start to the minute, as ``start_clock`` reads one: asked with seconds, it passed ``same_day`` (the review,
    2026-12-11)."""
    return start.replace(second=0, microsecond=0) if start is not None else None


def _refuse_rows_past(source, day: datetime.date, end: datetime.date | None) -> None:
    """Refuse a copy made shorter than ``source`` (the API's date_end) that would keep a row past its last day, the day
    named, as the site's form and the API's create and patch refuse such a row (the review, 2026-12-11)."""
    days = (end - day).days + 1 if end is not None else 1
    if days >= _days_of(source):
        return
    past = max((row["day"] for row in own_rows(source)), default=0)
    if past > days:
        raise RepeatRefusedError(
            RepeatRefusedError.DATES,
            _("The event has no day %(day)s: change this row's day or the event's dates.") % {"day": past},
        )


def _refuse_at_once(event, user, day: datetime.date | None) -> None:
    """Refuse what no lock changes: a member who may not repeat ``event`` -- told so before anything else --, and an
    event tied to a virtual ride, repeated on the virtual ride page, which the refusal names."""
    why = refusal(user, event)
    if why:
        raise RepeatRefusedError(RepeatRefusedError.FORBIDDEN, why)
    ride = ride_of(event)
    if ride is not None:
        raise RepeatRefusedError(RepeatRefusedError.VIRTUAL_RIDE, ride_text(), url=ride_url(event, ride, day))


def ride_text() -> str:
    return _("This event is repeated on the virtual ride page, with a virtual ride of its own.")


def _lock_place(location, user):
    """``location`` locked for a copy to be bound to it (locations.models.lock_competition_location), or the refusal
    of a place that can no longer take an event."""
    try:
        return lock_competition_location(location, user, is_admin=roles.at_least(user, roles.APPROVE_PLACES))
    except LocationConflictError:
        raise RepeatRefusedError(
            RepeatRefusedError.PLACE,
            _("This event's place can no longer take an event: choose another in the full form."),
        ) from None


def copy(
    event,
    user,
    *,
    day: datetime.date | None = None,
    end: datetime.date | None = None,
    start: datetime.time | None = None,
):
    """Repeat ``event`` as ``user``'s own event on ``day`` (``next_day`` when not given), ending on ``end`` (its length
    kept when not given), starting at ``start`` on the clock at its place (its original's start when not given), its
    own schedule rows taken (``own_rows``), in one transaction. Raises ``RepeatRefusedError`` when it may not be made;
    the new event carries the fields whose kept file was missing from the disk in ``missing_files``."""
    start = _minute(start)
    _refuse_at_once(event, user, day)
    if too_far(day) or too_far(end):
        raise RepeatRefusedError(RepeatRefusedError.DATES, too_far_text())
    with transaction.atomic():
        # the place first, then the event, as every write that binds an event to a place takes them (locations.models):
        # the other way round, a repeat and an edit of the event at the same place would wait for each other
        location = _lock_place(event.location, user)
        source = lock_source(event)
        if source.location_id != getattr(location, "pk", None):  # moved while the event's lock was waited for
            location = _lock_place(source.location, user)
        own = edits(user, source)
        day = day or next_day(source)
        end = end if end is not None else end_for(source, day)
        if end is not None and end < day:
            raise RepeatRefusedError(RepeatRefusedError.DATES, _("The last day cannot be before the first."))
        _refuse_rows_past(source, day, end)
        check(
            source,
            user,
            titles=titles_of(source),
            location_id=source.location_id,
            day=day,
            names_original=original_of(source, user) is not None,
            start=start if start is not None else start_clock(source),
        )
        comp = Competition(
            submitted_by=user,
            location=location,
            date_start=day,
            date_end=end if end != day else None,
            invite_only=own and source.invite_only and roles.at_least(user, roles.PUBLISH_EVENTS),
            repeat_forbidden=own and source.repeat_forbidden,
        )
        for name in WORDS + (OWN_LINKS if own else ()):
            setattr(comp, name, getattr(source, name))
        for name in ("title", "description", "preview_text"):
            # the column each translated field falls back to, as it stands: through the field, modeltranslation would
            # write the active language's column instead (api.endpoints.competitions._apply_localized)
            comp.__dict__[name] = source.__dict__.get(name)
        runs_registration = roles.at_least(user, roles.PUBLISH_EVENTS)
        if runs_registration:
            for name in REGISTRATION_SETTINGS:
                setattr(comp, name, getattr(source, name))
            comp.registration_deadline = _shifted_deadline(source, (day - source.date_start).days)
        status_for(comp, source, user)
        comp.registration_enabled = runs_registration and source.registration_enabled
        comp.registration_mode_locked = comp.registration_enabled
        stamp(comp, source, user)
        kept, missing = kept_files(source, user)
        for field, name in kept.items():
            setattr(comp, field, name)  # the stored name: nothing is written (calendar_app.files)
        comp.save()
        comp.event_types.set(source.event_types.all())
        comp.disciplines.set(source.disciplines.all())
        if runs_registration:
            _copy_categories(source, comp)
        _copy_rows(source, comp, start)
    comp.missing_files = missing
    return comp


def notice_copies(user):
    """The copies of ``user``'s events that someone else made and that are public now, their originals not deleted:
    those ``user`` is told of and may answer, and nobody else -- a copy still waiting is not confirmed to exist. None
    for the events agents' account."""
    if not getattr(user, "is_authenticated", False) or user.is_service_account:
        return Competition.objects.none()
    return Competition.objects.filter(
        public_events_q(), repeated_from__submitted_by=user, repeated_from__is_deleted=False
    ).exclude(submitted_by=user)


def notices(user) -> list:
    """The ``notice_copies`` of ``user`` not yet answered: the newest first, NOTICES_AT_ONCE at a time."""
    return list(
        notice_copies(user)
        .filter(repeat_noticed=False)
        .select_related("submitted_by", "repeated_from")
        .defer(*DESCRIPTIONS, *(f"repeated_from__{name}" for name in DESCRIPTIONS))  # a megabyte of pictures, each
        .order_by("-pk")[:NOTICES_AT_ONCE]
    )


def answer(copy_event, forbid: bool) -> None:
    """The original's author answers the notice of ``copy_event``: told, and -- with ``forbid`` -- the original's box
    ticked, so that others repeat it no more."""
    original = copy_event.repeated_from
    if forbid and original is not None and not original.repeat_forbidden:
        original.repeat_forbidden = True
        original.save(update_fields=["repeat_forbidden"])
    Competition.objects.filter(pk=copy_event.pk).update(repeat_noticed=True)


def rule_reminder(user) -> bool:
    """Whether ``user`` is still to be told, once, that other members may repeat their public events: they have one
    others may repeat, and have answered neither this reminder nor -- by forbidding it -- the question."""
    if not getattr(user, "is_authenticated", False) or user.is_service_account or user.forbid_repeats:
        return False
    if RULE_HINT in (user.dismissed_hints or []):
        return False
    return Competition.objects.filter(
        public_events_q(), submitted_by=user, repeat_forbidden=False, repeated_from__isnull=True
    ).exists()


def answer_rule(user, forbid: bool) -> None:
    """``user`` answers the reminder of the rule: it is not shown again, and with ``forbid`` the profile's "Forbid
    others to repeat my events" is on."""
    hints = list(user.dismissed_hints or [])
    if RULE_HINT not in hints:
        hints.append(RULE_HINT)
    user.dismissed_hints = hints
    fields = ["dismissed_hints"]
    if forbid:
        user.forbid_repeats = True
        fields.append("forbid_repeats")
    user.save(update_fields=fields)


def mail_on_approval(comp) -> None:
    """Once its first approval is committed, a copy of someone else's event is mailed to the original's author who
    asked for such mails (the profile's "Mail me when someone repeats my event")."""
    if comp.repeated_from_id and not comp.repeat_noticed:
        transaction.on_commit(partial(_mail_author, comp.pk))


def _mail_author(pk: int) -> None:
    from django.core.mail import send_mail
    from django.template.loader import render_to_string
    from django.utils import translation

    comp = Competition.objects.select_related("submitted_by", "repeated_from__submitted_by").filter(pk=pk).first()
    if comp is None or comp.repeated_from is None:
        return
    original = comp.repeated_from
    author = original.submitted_by
    if (
        author is None
        or not author.repeat_mail
        or author.is_service_account
        or not author.email
        or original.is_deleted
        or comp.repeat_noticed
        or not is_public(comp)
    ):
        return
    base = settings.SITE_BASE_URL.rstrip("/")
    with translation.override(author.preferred_language or settings.LANGUAGE_CODE):
        context = {
            "copy": comp,
            "original": original,
            "maker": comp.submitted_by.public_display_name if comp.submitted_by else _("Participant"),
            "copy_url": f"{base}{comp.get_absolute_url()}",
            "original_url": f"{base}{original.get_absolute_url()}",
            "profile_url": f"{base}{reverse('account_profile_edit')}#repeats",
        }
        subject = " ".join(render_to_string("calendar_app/mail/repeat_subject.txt", context).split())
        body = render_to_string("calendar_app/mail/repeat_body.txt", context)
    send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [author.email], fail_silently=True)
