"""The one-off catch-up of the events held in virtual rides made before issue #614 (spec FR-014, plan step 11).

Before the change the virtual ride page wrote an event's start into its description -- a "Start" item linking to the
ride -- and drew its picture once, keeping its lines nowhere, and the event's days were the ones the member's page
gave. No migration touches them: approved events are the maintainer's. After the deploy, only on the maintainer's
word, a script in the production shell (the production-access skill) calls these helpers:

    from calendar_app import catch_up
    events = catch_up.events()
    for event in events:
        print(catch_up.changes(event))  # what would change; nothing written
    path = catch_up.keep(events)  # the old values, in a file outside the repository, before anything is written
    for event in events:
        catch_up.catch_up(event)

and ``catch_up.put_back_from(path)`` rolls them back -- one, with its ``event_id``. The file outlives the shell's
session; copy it off the instance as well. Nothing here runs by itself.
"""

from __future__ import annotations

import base64
import datetime
import json
import re
import tempfile
from pathlib import Path, PurePosixPath

from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q

from calendar_app import ride_picture, schedule
from calendar_app.models import Competition

LANGUAGES = ("ru", "kk", "en")

#: The "Start" item the virtual ride page wrote into an event's description (ev.raceText and ev.rideText before issue
#: #614), in each language: the word in bold, the words before the time, and the words of the link to the ride on its
#: page (?group=<id>), which the sanitizer gave its rel and target. Matched as the page wrote it, so that an item an
#: organizer wrote stays.
_START_WORDS = {
    "ru": (
        "\u0421\u0442\u0430\u0440\u0442",  # "Start"
        "\u0432 ",  # "at"
        # "on the virtual ride page"
        "\u043d\u0430 \u0441\u0442\u0440\u0430\u043d\u0438\u0446\u0435 \u0432\u0438\u0440\u0442\u0443\u0430\u043b\u044c"
        "\u043d\u043e\u0433\u043e \u0437\u0430\u0435\u0437\u0434\u0430",
    ),
    "kk": (
        "\u0421\u0442\u0430\u0440\u0442",
        "\u0441\u0430\u0493\u0430\u0442 ",
        "\u0432\u0438\u0440\u0442\u0443\u0430\u043b\u0434\u044b \u0437\u0430\u0435\u0437\u0434 \u0431\u0435\u0442\u0456"
        "\u043d\u0434\u0435",
    ),
    "en": ("Start", "at ", "on the virtual ride page"),
}
_START_ITEM = {
    language: re.compile(
        rf"\s*<li>\s*<strong>{re.escape(word)}</strong>:\s*{re.escape(before)}[^<]*"
        rf'<a href="[^"]*\?group=\d+"[^>]*>\s*{re.escape(link)}\s*</a>\s*</li>'
    )
    for language, (word, before, link) in _START_WORDS.items()
}
#: The route's length and climb as the page wrote them into the Russian description from the route's track -- "{km}
#: km, climbing {climb} m", every route's way words in maps/*/map.js -- and the picture's words for them (route.meta in
#: text/ru.js).
_FACTS = re.compile(
    r"(?P<km>\d+(?:,\d+)?) \u043a\u043c, \u043d\u0430\u0431\u043e\u0440 \u0432\u044b\u0441\u043e\u0442\u044b "
    r"(?P<climb>\d+) \u043c"
)
_FACTS_LINE = "{km} \u043a\u043c, \u043d\u0430\u0431\u043e\u0440 {climb} \u043c"


def without_start(html: str, language: str) -> str:
    """The description without the "Start" item the virtual ride page wrote into it; the rest as it is."""
    return _START_ITEM[language].sub("", html or "")


def events() -> list[Competition]:
    """The events held in virtual rides, by id, deleted ones left out. Those made before the change are the ones the
    catch-up brings into step; one made after has nothing to change but what its rides change anyway."""
    from trainer.models import GroupRide

    gathered = GroupRide.objects.filter(competition__isnull=False).values("competition_id")
    found = list(
        Competition.objects.filter(Q(virtual_ride__isnull=False) | Q(pk__in=gathered), is_deleted=False).order_by("pk")
    )
    schedule.attach_rides(found)
    return [event for event in found if event.held_in_rides]


def picture_lines(event: Competition) -> dict | None:
    """The lines to draw again a picture the site drew for the event before it kept them: the route of the ride its
    page opens, its title, and the route's length and climb as its description gives them -- the page wrote them
    there and on the picture from the route's track --, in Russian; with none found the picture has no such line.
    None for a picture its organizer put in place of the site's, one drawn since the change, and a route without a
    view."""
    if event.picture_lines or not ride_picture.named_as_drawn(event):
        return None
    rides = event.rides()
    ride = next((r for r in rides if r.pk == event.virtual_ride), rides[0] if rides else None)
    if ride is None or ride_picture.view_of(ride.route) is None:
        return None
    found = _FACTS.search(event.description_ru or "")
    facts = _FACTS_LINE.format(km=found["km"], climb=found["climb"]) if found else ""
    return {"route": ride.route, "title": event.title_ru or "", "facts": facts, "language": "ru"}


def _picture_left(event: Competition) -> str:
    """Why the catch-up leaves the event's picture as it is."""
    if not event.preview_image:
        return "no picture"
    if not ride_picture.named_as_drawn(event):
        return "its organizer's own"
    if event.picture_lines:
        return "drawn since the change: it follows its rides"
    return "no view of its route"


def _texts(event: Competition) -> dict[str, str]:
    """The descriptions the catch-up writes: each without the "Start" item, those it changes alone."""
    texts = {f"description_{lang}": without_start(getattr(event, f"description_{lang}"), lang) for lang in LANGUAGES}
    return {name: text for name, text in texts.items() if text != (getattr(event, name) or "")}


def changes(event: Competition) -> dict:
    """What ``catch_up`` would change in the event, nothing written: its days, before and after, when they move; the
    languages whose description has the "Start" item; and the lines its picture would be drawn again with, or why it
    is left."""
    days, before = schedule.rides_days(event), (event.date_start, event.date_end)
    move = None
    if days is not None and (days[0], days[1] or days[0]) != (before[0], before[1] or before[0]):
        move = {"from": [_iso(day) for day in before], "to": [_iso(day) for day in days]}
    lines = picture_lines(event)
    return {
        "id": event.pk,
        "title": event.title_ru,
        "days": move,
        "start_item": [name.removeprefix("description_") for name in _texts(event)],
        "picture": {"drawn again": lines} if lines else {"left": _picture_left(event)},
    }


def _iso(day: datetime.date | None) -> str | None:
    return day.isoformat() if day else None


def kept(event: Competition) -> dict:
    """What ``catch_up`` may change in the event, as it stands, for ``put_back``: to be saved outside the repository
    before it runs. Its picture's bytes go with it, None when its file cannot be read."""
    picture = None
    if event.preview_image:
        data: str | None = None
        try:
            with event.preview_image.open("rb") as file:
                data = base64.b64encode(file.read()).decode("ascii")
        except OSError:
            pass
        picture = {"name": event.preview_image.name, "data": data}
    return {
        "id": event.pk,
        "date_start": event.date_start.isoformat(),
        "date_end": event.date_end.isoformat() if event.date_end else None,
        **{f"description_{lang}": getattr(event, f"description_{lang}") or "" for lang in LANGUAGES},
        "picture": picture,
        "picture_lines": event.picture_lines,
    }


def keep(events: list[Competition], folder: str | Path | None = None) -> Path:
    """Write what ``catch_up`` may change in each of ``events`` (``kept``) to a JSON file outside the repository, before
    anything is written -- in ``folder``, else the system's temporary one --, so that a session cut short after the
    catch-up still has them to roll back with (FR-014). Returns the file's path, for ``put_back_from``."""
    from django.utils import timezone

    path = Path(folder or tempfile.gettempdir()) / f"catch-up-614-{timezone.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps([kept(event) for event in events], ensure_ascii=False), encoding="utf-8")
    return path


def catch_up(event: Competition) -> dict:
    """Bring the event into step with its rides: its days, the "Start" item out of its description in each language,
    and the picture the site drew for it drawn again, its lines kept; one its organizer put in its place stays as it
    is. Returns what it found to change (``changes``)."""
    found = changes(event)
    with transaction.atomic():
        schedule.follow(event)  # its days, and a picture drawn since the change
        texts = _texts(event)
        if texts:
            for name, text in texts.items():
                setattr(event, name, text)
            # these fields alone saved -- not the event's others, nor its review --, and saved rather than updated in
            # the database: the journal, the search index and IndexNow hear of it
            event.save(update_fields=[*texts, "updated_at"])
        lines = picture_lines(event)
        if lines is not None:
            event.picture_lines = lines
            if not ride_picture.redraw(event):
                event.picture_lines = {}
    return found


def put_back(old: dict) -> None:
    """Roll the event back to what ``kept`` read: its days, its descriptions, its picture's file and lines."""
    event = Competition.objects.get(pk=old["id"])
    fields = {
        "date_start": datetime.date.fromisoformat(old["date_start"]),
        "date_end": datetime.date.fromisoformat(old["date_end"]) if old["date_end"] else None,
        **{f"description_{lang}": old[f"description_{lang}"] for lang in LANGUAGES},
        "picture_lines": old["picture_lines"],
    }
    picture, drawn = old.get("picture") or {}, event.preview_image.name
    if picture.get("data") and picture["name"] != drawn:
        data = ContentFile(base64.b64decode(picture["data"]))
        event.preview_image.save(PurePosixPath(picture["name"]).name, data, save=False)
        fields["preview_image"] = event.preview_image.name
        storage = event.preview_image.storage
        if drawn:
            transaction.on_commit(lambda: storage.delete(drawn))
    for name, value in fields.items():
        setattr(event, name, value)
    event.save(update_fields=[*fields, "updated_at"])


def put_back_from(path: str | Path, event_id: int | None = None) -> int:
    """Roll back from a file ``keep`` wrote: every event in it, or the one ``event_id`` names. Returns how many."""
    olds = json.loads(Path(path).read_text(encoding="utf-8"))
    chosen = [old for old in olds if event_id is None or old["id"] == event_id]
    for old in chosen:
        put_back(old)
    return len(chosen)
