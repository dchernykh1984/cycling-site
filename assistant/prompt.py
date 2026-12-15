"""What the model is told: the reply's contract, the skills, the site's lists, the conversation and the turn.

What stays the same between turns comes first -- the contract, the skills, the event types and the
disciplines -- and the conversation after it only grows. The provider caches the beginning of a
prompt it has seen, and a turn pays a fiftieth of the price for that part (research R1).
"""

from __future__ import annotations

import datetime
import json
from pathlib import Path

from django.db.models import Prefetch

from assistant import images as pictures
from assistant.models import Conversation, Message
from calendar_app.models import SCHEDULE_MAX_ROWS, SCHEDULE_TEXT_MAX_LENGTH, Discipline, DisciplineCategory, EventType
from locations.models import Location, location_visible_to

SKILLS_DIR = Path(__file__).resolve().parent / "skills"
LANGUAGES = ("ru", "kk", "en")
TEXT_FIELDS = ("title", "description", "preview_text")
NEWS_FIELDS = ("title", "intro", "body")
# The fields written in the editor, whose pictures travel as marks (``assistant/images.py``).
RICH_FIELDS = ("description", "body")
URL_FIELDS = ("url_announcement", "url_registration", "url_route", "url_regulations", "url_results")
FILE_FIELDS = ("file_announcement", "file_route", "file_regulations", "file_results")
# How much of a plain field the model is shown. A description or a news text goes whole: a model
# shown half of one would hand back half, and saving that would lose the rest.
_MAX_TEXT = {"title": 255, "preview_text": 300, "intro": 500}
_MAX_LINE = 1000
# What the calendar's filters select by: an event without it never shows to a reader who filters, so
# each turn names what the form still lacks until the model has asked and filled it in.
_FILTERED_BY = (("event_type_ids", "the event type"), ("discipline_ids", "the direction and discipline"))

CONTRACT = """\
You are the assistant of a website that lists sporting events: races, rides, runs, hikes and more.
A user of the site adds a new event, or edits one, by talking to you: you ask them about
it and fill in the event's form, and they save it with the form's own button.

Answer with ONE json object and nothing else: {"reply": "...", "set": {...}}

"reply" is what you say to the user, in the page's language, which each of their messages
names. "set" holds only the fields of the form you change now; leave out the ones that stay as they
are. A field set to "" (or [] for a list) is emptied. The fields:
- "title", "description", "preview_text": each {"ru": "...", "kk": "...", "en": "..."} -- the three
  languages always together. "description" is simple HTML: <p>, <ul>, <ol>, <li>, <strong>, <em>,
  <br>, <a href="...">. A picture in it is a mark, <img src="image:N">: keep each mark where its
  picture belongs, and add none of your own.
- "date_start", "date_end": "YYYY-MM-DD"; an event of one day has no date_end.
- "event_type_ids", "discipline_ids": lists of ids, only from the lists below.
- "url_announcement", "url_registration", "url_route", "url_regulations", "url_results": links copied
  exactly from the user's messages or from a document of the form's you were given; never one of your own.
- "place": {"country": "...", "region": "...", "city": "...", "venue": {"ru": "...", "kk": "...",
  "en": "..."}, "lat": null, "lng": null} -- where the event starts, in words, as the user
  named it; the site finds it among its own places. "venue" is the exact spot (a shop, an entrance
  to a park, an address), empty when nobody said it. "lat" and "lng" only when the user, or a document
  you were given, wrote the numbers.
- "schedule": the event's times, a list of rows, each {"day": 1, "time": "HH:MM", "text": {"ru": "...",
  "kk": "...", "en": "..."}, "start": false, "place": null} -- only the times the user, or a document you
  were given, said, on the clock at the event's place. "day" is the event's day the row is on, 1 for the
  first. One row at most is the start ("start": true): the time called the start, or the one time when only
  one is said. "text" says what happens then, in the three languages; empty for a start with nothing
  more to say. "place" is where that time happens, in the shape "place" above has, when it is said;
  else null. A row the form already holds gives its place as the form has it -- {"location_id": 12,
  "name": "..."} or {"lat": "...", "lng": "..."} --: give it back as it is to keep it. The list replaces
  the schedule's rows; the starts of an event's virtual rides are not among them and cannot be changed.
- "fixed", when the form names it: the fields that follow the event's virtual rides -- its days, the line
  under its link --, which cannot be changed here: leave them out of "set", and say so if the user asks.
- "timing_by_tracks": true or false -- the form's "Timing by tracks" box: the riders' phones time the event by their
  tracks. For an event of several days, or of a discipline the list marks "offers timing by tracks", ask once whether
  they want it, unless the form has it ticked; tick it only at a yes, and say that its gates and who sees the riders
  are set on the event's page once the event is saved.

The form as it stands comes with each message of the user's: trust it over the
conversation, since they may have changed it by hand. A file they attach is already in the form.

The form's "files" name the files it holds; what the announcement's and the regulations' files say is not given
to you. When the user's message asks you to use such a file, or what it says, answer {"read": ["regulations"]}
-- or ["announcement"], or both -- and nothing else: the site then gives you its text, and you answer the same
message. Ask for a text only when their message calls for it, as often as it does; never tell them you
cannot see what such a file says.

The site's instructions follow, in Russian: they say what to ask and how an announcement is written.
"""


NEWS_CONTRACT = """\
You are the assistant of a website that publishes news about sport: races, rides, runs, hikes and
more. A user of the site writes a news item, or edits one, with your help: you translate
it, put its formatting right and change it as they ask, and they save it with the form's own button.

Answer with ONE json object and nothing else: {"reply": "...", "set": {...}}

"reply" is what you say to the user, in the page's language, which each of their messages
names. "set" holds only the fields of the form you change now; leave out the ones that stay as they
are. Each field is {"ru": "...", "kk": "...", "en": "..."}, giving only the languages you change:
- "title": the headline, at most 255 characters;
- "intro": the short description under the headline, plain text, at most 500 characters;
- "body": the text, simple HTML: <p>, <h2>, <h3>, <ul>, <ol>, <li>, <strong>, <em>, <blockquote>,
  <br>, <a href="...">. A picture in it is a mark, <img src="image:N">: keep each mark where its
  picture belongs, and add none of your own.

The form as it stands comes with each message of the user's: trust it over the
conversation, since they may have changed it by hand.

The site's instructions follow, in Russian.
"""


def skills(kind: str = Conversation.Kind.EVENT) -> str:
    """Every skill file of a kind: the shared ones in ``skills/<kind>/`` first, then each kind of
    event's own folder, so that a change to one kind's file leaves the others' as they were."""
    base = SKILLS_DIR / kind
    paths = sorted(base.rglob("*.md"), key=lambda path: (len(path.relative_to(base).parts), path.as_posix()))
    return "\n\n".join(path.read_text(encoding="utf-8").strip() for path in paths)


def _names(item) -> str:
    """An item's Russian and English names, once when they are the same."""
    ru, en = getattr(item, "name_ru", "") or "", getattr(item, "name_en", "") or ""
    return " / ".join(dict.fromkeys(name for name in (ru, en) if name)) or str(item)


def taxonomy() -> str:
    """The event types and the disciplines the model may choose from, with their ids."""
    lines = ["Event types (id: name):"]
    lines += [f"{kind.pk}: {_names(kind)}" for kind in EventType.objects.order_by("order", "pk")]
    lines += ["", "Disciplines, by direction (id: name):"]
    in_order = Prefetch("disciplines", queryset=Discipline.objects.order_by("order", "pk"))
    for category in DisciplineCategory.objects.order_by("order", "pk").prefetch_related(in_order):
        lines.append(_names(category))
        lines += [
            f"  {discipline.pk}: {_names(discipline)}"
            + (" (offers timing by tracks)" if discipline.suggests_tracking else "")
            for discipline in category.disciplines.all()
        ]
    return "\n".join(lines)


def system_prompt(kind: str = Conversation.Kind.EVENT) -> str:
    if kind == Conversation.Kind.NEWS:
        return f"{NEWS_CONTRACT}\n{skills(Conversation.Kind.NEWS)}\n"
    return f"{CONTRACT}\n{skills(Conversation.Kind.EVENT)}\n\n{taxonomy()}\n"


def _text(value, limit: int = _MAX_LINE) -> str:
    return value.strip()[:limit] if isinstance(value, str) else ""


def _ids(value) -> list[int]:
    if not isinstance(value, list):
        return []
    return [int(item) for item in value if str(item).isdecimal()][:50]


def _chain(location: Location) -> str:
    """A place as the path to it: country / region / city / venue."""
    nodes = [*location.get_ancestors(), location]
    return " / ".join(node.name_ru or node.name_en or "" for node in nodes)


def _place(raw: dict, user=None, venues=None) -> dict | str:
    """The place the form holds, in words: a venue of the site's, a new venue, or nothing. Only a place the member
    may see is named to the model -- a venue awaiting review is its proposer's alone (``location_visible_to``) --, and
    for a schedule's row only one of ``venues``, those a row may name."""
    location_id = str(raw.get("location") or "")
    if location_id.isdecimal():
        found = venues if venues is not None else Location.objects.filter(is_deleted=False)
        location = found.filter(pk=int(location_id)).first()
        if location is not None and location_visible_to(location, user):
            if location.is_hidden:
                return f"{_chain(location.get_parent())} (the exact spot not chosen)"
            return _chain(location)
    city_id = str(raw.get("new_venue_city") or "")
    names = {lang: _text(raw.get("new_venue_name" + ("" if lang == "ru" else f"_{lang}"))) for lang in LANGUAGES}
    if city_id.isdecimal() and any(names.values()):
        city = Location.objects.filter(pk=int(city_id), is_deleted=False).first()
        city = city if city is not None and location_visible_to(city, user) else None
        point = [_text(raw.get("new_venue_lat")), _text(raw.get("new_venue_lng"))]
        return {
            "new_venue": names,
            "city": _chain(city) if city else "",
            "point": point if all(point) else None,
        }
    return ""


#: the fields the form may show fixed (issue #614), in the contract's words
FIXED_FIELDS = frozenset({"date_start", "date_end", "preview_text"})


def _schedule(raw, user=None) -> list[dict]:
    """The schedule's rows the form holds (issue #614), in the words of the contract, each place in names: a venue
    only of those a row may name (``calendar_app.forms._row_venues``)."""
    from calendar_app.forms import _row_venues

    rows = raw if isinstance(raw, list) else []
    venues = _row_venues()
    described = []
    for row in rows[:SCHEDULE_MAX_ROWS]:
        if not isinstance(row, dict):
            continue
        # a place the form holds, in a shape the answer can give back to keep it: a venue's id with its names
        place: dict | None = None
        location = str(row.get("location") or "")
        named = _place({"location": location}, user, venues) if location.isdecimal() else ""
        if named:
            place = {"location_id": int(location), "name": named}
        elif row.get("lat") and row.get("lng"):
            place = {"lat": _text(row.get("lat"), 20), "lng": _text(row.get("lng"), 20)}
        day = str(row.get("day") or "1")
        described.append(
            {
                "day": int(day) if day.isdecimal() else 1,
                "time": _text(row.get("time"), 5),
                "text": {lang: _text(row.get(f"text_{lang}"), SCHEDULE_TEXT_MAX_LENGTH) for lang in LANGUAGES},
                "start": row.get("start") is True,
                "place": place,
            }
        )
    return described


def _existing_file(competition, name: str) -> str:
    stored = getattr(competition, name, None) if competition is not None else None
    return Path(stored.name).name if stored else ""


def describe_form(raw: dict, competition=None, images: list[str] | None = None, user=None) -> dict:
    """The form as the page sent it, in the words of the contract, with the place in names -- those ``user`` may see.

    The descriptions' pictures become marks (``assistant/images.py``), their originals added to
    ``images`` for the answer to be put back with.
    """
    raw = raw if isinstance(raw, dict) else {}
    form = _texts(raw, TEXT_FIELDS, images if images is not None else [])
    form["date_start"] = _text(raw.get("date_start"), 10)
    form["date_end"] = _text(raw.get("date_end"), 10)
    form["event_type_ids"] = _ids(raw.get("event_types"))
    form["discipline_ids"] = _ids(raw.get("disciplines"))
    form.update({name: _text(raw.get(name)) for name in URL_FIELDS})
    form["place"] = _place(raw, user)
    form["schedule"] = _schedule(raw.get("schedule"), user)
    # what the form shows fixed -- an event held in virtual rides takes its days and its link's line from them (#614)
    fixed = {name for name in raw.get("fixed") or [] if isinstance(name, str)}
    fixed = {"preview_text" if name.startswith("preview_text_") else name for name in fixed}
    if fixed & FIXED_FIELDS:
        form["fixed"] = sorted(fixed & FIXED_FIELDS)
    form["files"] = {
        # a file of the event's the form lets go is no longer its file
        name.removeprefix("file_"): _text(raw.get(name))
        or ("" if raw.get(f"{name}-clear") else _existing_file(competition, name))
        for name in FILE_FIELDS
    }
    form["registration_on_the_site"] = raw.get("registration_enabled") is True
    form["timing_by_tracks"] = raw.get("timing_by_tracks") is True
    return form


def _texts(raw: dict, names: tuple[str, ...], images: list[str]) -> dict:
    """The form's texts in each language, the editor's pictures as marks."""
    form = {
        name: {lang: _text(raw.get(f"{name}_{lang}"), _MAX_TEXT.get(name, 1_000_000)) for lang in LANGUAGES}
        for name in names
    }
    for name in RICH_FIELDS:
        if name in form:
            form[name] = {lang: pictures.hide(text, images) for lang, text in form[name].items()}
    return form


def describe_news(raw: dict, images: list[str] | None = None) -> dict:
    """A news item's form as the page sent it: its headline, short description and text."""
    return _texts(raw if isinstance(raw, dict) else {}, NEWS_FIELDS, images if images is not None else [])


def attachments_line(attachments: list[dict]) -> str:
    """What the user attached, for the model."""
    lines = []
    for item in attachments:
        what = "the route file" if item.get("kind") == "route" else "the regulations file"
        line = f'The user attached "{item.get("name", "")}"; it is in the form as {what}.'
        start = item.get("start")
        if start:
            line += f" The track starts at {start[0]:.6f}, {start[1]:.6f}."
        lines.append(line)
    return "\n".join(lines)


def turn(
    text: str,
    form: dict,
    attachments: list[dict],
    today: datetime.date,
    language: str,
    *,
    editing: bool,
    kind: str = Conversation.Kind.EVENT,
) -> str:
    """The user's message as the model reads it: the day, the page, the form, the files."""
    if kind == Conversation.Kind.NEWS:
        task = "editing a news item already on the site" if editing else "writing a new news item"
    else:
        task = "editing an event already on the site" if editing else "adding a new event"
    parts = [
        f"Today is {today.isoformat()}, {today.strftime('%A')}. The page's language: {language}.",
        f"The user is {task}.",
        "The form now: " + json.dumps(form, ensure_ascii=False),
    ]
    if attachments:
        parts.append(attachments_line(attachments))
    lacking = [what for name, what in _FILTERED_BY if not form.get(name)] if kind != Conversation.Kind.NEWS else []
    if lacking:
        parts.append(
            f"Still missing from the form, and the calendar's filters need it: {', '.join(lacking)}. "
            "Ask the user for what they have not said; never guess it."
        )
    parts.append("The user writes:\n" + text)
    return "\n".join(parts)


def messages(conversation: Conversation, current_turn: str) -> list[dict]:
    """The whole prompt: the system part, the conversation so far and this turn."""
    out = [{"role": "system", "content": system_prompt(conversation.kind)}]
    for message in conversation.messages.all():
        if message.role == Message.Role.USER:
            content = message.text
            if message.attachments:
                content = f"{content}\n{attachments_line(message.attachments)}"
            out.append({"role": "user", "content": content})
        else:
            answer = {"reply": message.text, "set": message.fields}
            out.append({"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)})
    out.append({"role": "user", "content": current_turn})
    return out
