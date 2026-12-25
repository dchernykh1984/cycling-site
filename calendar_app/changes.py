"""What a participant changed in their published event, waiting for a moderator (the maintainer, 2026-12-24).

An event is approved for its title, days, place and links. Whoever may not publish events changes those through a
review: until it everyone reads the event as it was. The rest of the edit -- the words, the files, the schedule -- is
seen at once; but a schedule edited while the days wait waits with them, its rows' days counted from the first one. An
event has one such change at most, the last edit's; one gathered a virtual ride asks for days no more."""

import datetime
import json
from decimal import Decimal

from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.utils import timezone
from django.utils.translation import get_language, pgettext
from django.utils.translation import gettext as _

from accounts import roles
from calendar_app import schedule
from calendar_app.models import Competition, CompetitionChange
from calendar_app.repeat import own_rows
from calendar_app.visibility import OverEventMovedAheadError, can_manage_or_own, moderates, moves_over_event_ahead
from locations.models import (
    Location,
    LocationPendingError,
    geography_above_is_approved,
    lock_competition_location,
    pending_place_paths,
)

TITLES = ("title_ru", "title_kk", "title_en")
DAYS = ("date_start", "date_end")
LINKS = ("url_announcement", "url_registration", "url_route", "url_regulations", "url_results")
DESCRIPTIONS = [f"competition__description{suffix}" for suffix in ("", "_ru", "_kk", "_en")]
REVIEWED = (*TITLES, *DAYS, "location_id", *LINKS)
#: Among a change's values, the event's own schedule rows that wait with its days, in the shape of ``repeat.own_rows``.
SCHEDULE = "schedule"


class DaysMovedMeanwhileError(Exception):
    """The event's days were changed since the change was made, and the change's no longer go with them."""


def _same(one, other) -> bool:
    return (one or None) == (other or None)


def _read(change) -> dict:
    """The change's values as the event holds them: a day is kept as its ISO words. Not its schedule rows."""
    return {
        name: datetime.date.fromisoformat(value) if name in DAYS and value else value
        for name, value in change.values.items()
        if name != SCHEDULE
    }


def _as_json(values):
    """``values`` as the database gives back what a change keeps."""
    return json.loads(DjangoJSONEncoder().encode(values))


def _as_kept(rows: list[dict]) -> list[dict]:
    """Schedule rows as a change keeps them, in the order of their time: what two lists of rows are compared by, a
    point with as many digits as the database holds."""
    kept = _as_json(rows)
    for row in kept:
        row.update({name: f"{Decimal(row[name]):.6f}" for name in ("lat", "lng") if row[name] is not None})
    return sorted(kept, key=lambda row: (row["day"], row["time"]))


def _of(event) -> CompetitionChange | None:
    return CompetitionChange.objects.filter(competition=event).first()


def _own_waiting(event, user) -> CompetitionChange | None:
    """The waiting change ``user``'s next edit goes on from: their own event's. Not for an author who may publish events
    by now, whose edit waits for nobody: it would be published over a later edit of theirs."""
    own = user.pk == event.submitted_by_id and not roles.at_least(user, roles.PUBLISH_EVENTS)
    change = _of(event) if own else None
    return change if change is not None and change.rejected_at is None else None


def reviewed(event, user) -> dict | None:
    """What of ``event`` ``user`` changes through a review, as it is before their edit; None when their edit waits for
    nobody: an event not published yet, or someone who publishes events themselves."""
    if event.status != Competition.Status.APPROVED or roles.at_least(user, roles.PUBLISH_EVENTS):
        return None
    return {name: getattr(event, name) for name in REVIEWED} | {"title": event.__dict__.get("title")}


def overlay(event, user) -> None:
    """``event`` in hand with its waiting change on it: what its author's next edit goes on from. Not to be saved. A
    place refused or deleted meanwhile is left out: the form knew it by no name and sent the event off with none."""
    change = _own_waiting(event, user)
    if change is None:
        return
    for name, value in _read(change).items():
        if name != "location_id" or not value or Location.objects.filter(pk=value, is_deleted=False).exists():
            setattr(event, name, value)


def waiting_rows(event, user) -> list[dict] | None:
    """The schedule rows of the waiting change, for the same edit; None when they do not wait."""
    change = _own_waiting(event, user)
    rows = change.values.get(SCHEDULE) if change is not None else None
    return rows and [{**row, "time": datetime.time.fromisoformat(row["time"])} for row in rows]


def put_back(event, before: dict | None) -> dict | None:
    """Take out of ``event``, edited in memory, what waits for a review, leaving it as ``before`` (``reviewed``);
    returns what was taken, None for an edit that waits for nobody."""
    if before is None:
        return None
    taken = {name: getattr(event, name) for name in REVIEWED if not _same(getattr(event, name), before[name])}
    # the column behind the title's languages is read and set as it is: its attribute answers for the page's language
    event.__dict__["title"] = before["title"]
    for name in REVIEWED:
        setattr(event, name, before[name])
    return taken


def save_rows(event, taken: dict | None, rows: list[dict] | None) -> None:
    """The event's own schedule ``rows`` as an edit asks for them, in its transaction, None for one that asks for
    none: they wait, put with ``taken``, while its days do -- those it has already do not --, else they are written."""
    if rows is None:
        return
    if not taken or not any(name in taken for name in DAYS):
        schedule.write_rows(event, rows)
    elif _as_kept(rows) != _as_kept(own_rows(event)):
        taken[SCHEDULE] = _as_kept(rows)


def keep(event, user, taken: dict | None) -> None:
    """After the edit is saved: what it changed through a review waits, in place of the change before -- the same one
    when it asks for no other, none when the edit asks for the event as it is. An edit that waits for nobody leaves that
    change, unless the event now is as it asks."""
    change = _of(event)
    if taken:
        if change is None or change.rejected_at is not None or change.values != _as_json(taken):
            CompetitionChange.objects.update_or_create(
                competition=event,
                defaults={
                    "values": taken,
                    "submitted_by": user,
                    "submitted_at": timezone.now(),
                    "rejected_at": None,
                    "rejection_reason": "",
                },
            )
        return
    if change is None:
        return
    rows = change.values.get(SCHEDULE)
    if taken is not None or (
        all(_same(getattr(event, name), value) for name, value in _read(change).items())
        and (rows is None or rows == _as_kept(own_rows(event)))
    ):
        change.delete()


def settle_days(event) -> None:
    """``event`` was gathered a virtual ride, which gives it its days: a change that waits asks for others no more, and
    what else it asks for is read anew. The event stands, with its schedule or the one that waited, on the first of
    these to hold its rides' days: those asked for, its own, the rides'."""
    change = _of(event)
    waits = change is not None and change.rejected_at is None and any(name in change.values for name in DAYS)
    span = schedule.rides_span(event) if waits else None
    if change is None or span is None:
        return
    asked, rows, own = _read(change), change.values.get(SCHEDULE), (event.date_start, event.date_end)
    wished = (asked.get("date_start", own[0]), asked.get("date_end", own[1]))
    first, last = next((days for days in (wished, own) if days[0] <= span[0] and span[1] <= (days[1] or days[0])), span)
    change.values = {name: value for name, value in change.values.items() if name not in (*DAYS, SCHEDULE)}
    with transaction.atomic():
        if change.values:
            change.submitted_at = timezone.now()
            change.save(update_fields=["values", "submitted_at"])
        else:
            change.delete()
        event.date_start, event.date_end = first, last if last and last > first else None
        event.save(update_fields=["date_start", "date_end", "updated_at"])
        if rows is not None:
            schedule.write_rows(event, rows)


def waiting():
    """The changes waiting for a review, the oldest first."""
    return CompetitionChange.objects.filter(
        rejected_at=None, competition__status=Competition.Status.APPROVED, competition__is_deleted=False
    ).order_by("submitted_at")


def awaiting_review(user) -> list:
    """The waiting changes ``user`` can act on, by the rules of ``visibility.awaiting_review`` for new events."""
    changes = [
        change
        # the banner counts them on every page: a description can carry a megabyte of pictures
        for change in waiting().select_related("submitted_by", "competition__location").defer(*DESCRIPTIONS)
        if moderates(user, change.competition)
    ]
    if not changes or roles.at_least(user, roles.APPROVE_PLACES):
        return changes
    pending, places = pending_place_paths(), _places(changes)
    return [change for change in changes if geography_above_is_approved(_place(change, places), pending)]


def _places(changes) -> dict[int, Location]:
    """The places ``changes`` ask for, by their numbers, read together."""
    asked = {change.values["location_id"] for change in changes if change.values.get("location_id")}
    return Location.objects.in_bulk(asked)


def _place(change, places: dict[int, Location]) -> Location | None:
    """The place the event would stand at, of ``places`` when the change asks for another."""
    return places.get(change.values["location_id"]) if "location_id" in change.values else change.competition.location


def _place_words(place) -> str:
    names = [node.name for node in [place, *reversed(place.get_ancestors())]] if place is not None else []
    return ", ".join(dict.fromkeys(names))  # a city named as its region once, as on the event's page


def _schedule_words(rows: list[dict], first: datetime.date) -> str:
    """The rows in words, each with its day, its time and what happens then, whether it is the start, and where."""
    from calendar_app.views import day_words  # the views import this module

    text, start = f"text_{(get_language() or 'ru')[:2]}", pgettext("a schedule's start", "Start")
    venues = Location.objects.in_bulk({row["location"] for row in rows if row["location"]})
    said = []
    for row in _as_kept(rows):
        words = row.get(text) or row["text_ru"] or (start if row["is_start"] else "")
        about = [start] if row["is_start"] and words != start else []
        if row["location"] in venues:
            about.append(venues[row["location"]].name)
        elif row["lat"] is not None:
            about.append(f"{float(row['lat'])}, {float(row['lng'])}")
        day = day_words(first + datetime.timedelta(days=row["day"] - 1))
        said.append(f"{day} {row['time'][:5]} {words}{f' ({", ".join(about)})' if about else ''}".strip())
    return "; ".join(said)


def differences(change) -> list[dict]:
    """The change in words, a row for each thing it changes: its ``label``, what it ``was`` and what it ``becomes``;
    ``link`` for an address, which a moderator opens."""
    from calendar_app.views import date_range_words  # the views import this module

    event, new = change.competition, _read(change)
    labels = {
        "url_announcement": _("Announcement"),
        "url_registration": _("External registration link"),
        "url_route": _("Route"),
        "url_regulations": _("Regulations"),
        "url_results": _("External results link"),
    }
    rows = [
        {"label": f"{_('Title')} ({name[-2:].upper()})", "was": getattr(event, name), "becomes": new[name]}
        for name in TITLES
        if name in new
    ]
    if any(name in new for name in DAYS):
        days = [new.get(name, getattr(event, name)) for name in DAYS]
        rows.append(
            {
                "label": _("Dates"),
                "was": date_range_words(event.date_start, event.date_end),
                "becomes": date_range_words(*days),
            }
        )
    if SCHEDULE in change.values:
        rows.append(
            {
                "label": pgettext("an event's schedule", "Schedule"),
                "was": _schedule_words(own_rows(event), event.date_start),
                "becomes": _schedule_words(change.values[SCHEDULE], new.get("date_start", event.date_start)),
            }
        )
    if "location_id" in new:
        rows.append(
            {
                "label": _("Where it takes place"),
                "was": _place_words(event.location),
                "becomes": _place_words(_place(change, _places([change]))),
            }
        )
    rows += [
        {"label": labels[name], "was": getattr(event, name), "becomes": new[name], "link": True}
        for name in LINKS
        if name in new
    ]
    return rows


def shown_to(user, event) -> CompetitionChange | None:
    """The event's change for its page: a waiting one to whoever may edit the event or review it, a rejected one, with
    its reason, to whoever may edit it."""
    if not user.is_authenticated or event.status != Competition.Status.APPROVED:
        return None
    edits = can_manage_or_own(user, event)
    if not (edits or moderates(user, event)):
        return None
    change = _of(event)
    return change if change is not None and (edits or change.rejected_at is None) else None


def _refuse_days_that_do_not_fit(event, rows: list[dict] | None) -> None:
    """The change's days on the event, whose others may have moved since: the last not before the first, and every row
    of its schedule -- ``rows``, None for those it has -- on one of them."""
    days = ((event.date_end or event.date_start) - event.date_start).days + 1
    used = [row["day"] for row in (own_rows(event) if rows is None else rows)]
    if max(used, default=1) > days or days < 1:
        raise DaysMovedMeanwhileError


def approve(change, reviewer) -> None:
    """Make the event what the change asks; one reviewed or sent anew meanwhile is left. Raises, as an event's approval
    and an edit do, ``LocationPendingError``, ``LocationConflictError`` and ``OverEventMovedAheadError``, and
    ``DaysMovedMeanwhileError``."""
    new, place = _read(change), None
    with transaction.atomic():
        if new.get("location_id"):  # the place before the event: the order every save of an event locks them in
            place = lock_competition_location(Location(pk=new["location_id"]), reviewer, is_admin=True)
            if not roles.at_least(reviewer, roles.APPROVE_PLACES) and not geography_above_is_approved(place):
                raise LocationPendingError(
                    "This event's location is still awaiting review; an administrator must approve it first."
                )
        event = Competition.objects.select_for_update().get(pk=change.competition_id)
        if not waiting().filter(pk=change.pk, submitted_at=change.submitted_at).exists():
            return
        was_over = event.is_over
        for name, value in new.items():
            setattr(event, name, value)
        if moves_over_event_ahead(reviewer, was_over, event):
            raise OverEventMovedAheadError
        rows = change.values.get(SCHEDULE)
        if any(name in new for name in DAYS):
            _refuse_days_that_do_not_fit(event, rows)
        event.save()
        if rows is not None:
            schedule.write_rows(event, rows)
        event.follow_rides()  # one held in virtual rides has their days, at the place it stands at
        change.delete()
    if place is not None:
        place.approve_with_competition(reviewer)


def reject(change, reason: str) -> None:
    waiting().filter(pk=change.pk, submitted_at=change.submitted_at).update(
        rejected_at=timezone.now(), rejection_reason=reason
    )
