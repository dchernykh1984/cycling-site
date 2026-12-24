"""The model's answer, checked into the event form's values (issue #353).

The answer is input like any other (constitution X): each value is checked against its field, and
only what passes reaches the page. A link must appear in the user's own messages, in the form or in one of
its documents, and a place must be one of the site's (constitution I). What is left out becomes a note the
chat shows, so that a reply never claims what the form does not hold.
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cached_property
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.utils.translation import gettext as _

from assistant import images as pictures
from assistant import places
from assistant.models import Conversation
from assistant.prompt import LANGUAGES, NEWS_FIELDS, RICH_FIELDS, TEXT_FIELDS, URL_FIELDS
from calendar_app.models import (
    SCHEDULE_MAX_DAYS,
    SCHEDULE_MAX_ROWS,
    SCHEDULE_TEXT_MAX_LENGTH,
    Competition,
    Discipline,
    EventType,
)
from cycling_site.sanitize import sanitize_rich_html
from locations.models import on_earth
from news.models import NewsArticle

# A description or a body is not cut: the form's own check bounds it, and a cut would break its HTML.
_MAX = {
    "title": Competition._meta.get_field("title").max_length,
    "preview_text": Competition._meta.get_field("preview_text").max_length,
    "intro": NewsArticle._meta.get_field("intro").max_length,
}
_URL_MAX = Competition._meta.get_field("url_route").max_length or 200
_SCHEME = re.compile(r"^(?:https?://|mailto:|tel:)?(?:www\.)?", re.IGNORECASE)
_LANGUAGES = "|".join(re.escape(code) for code, _name in settings.LANGUAGES)
_LANGUAGE_PREFIX = re.compile(rf"^/(?:{_LANGUAGES})(?=/|$)")
# a time of day as people write it -- "7:00" as well as "07:00" --, kept as HH:MM
_CLOCK = re.compile(r"^([01]?[0-9]|2[0-3]):([0-5][0-9])(?::00)?$")


@dataclass
class Checked:
    """What a reply may do: ``set`` is kept, in the contract's words; ``form`` goes to the page."""

    set: dict = field(default_factory=dict)
    form: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def _bare(url: str) -> str:
    return _SCHEME.sub("", url.strip()).rstrip("/").lower()


def _site_host() -> str:
    base = settings.SITE_BASE_URL or settings.WAGTAILADMIN_BASE_URL
    return urlsplit(base).netloc.lower().removeprefix("www.")


def _without_language(path: str) -> str:
    return _LANGUAGE_PREFIX.sub("", path) or "/"


def _site_page(bare: str) -> str | None:
    """The page of this site a bare link names, without its language ("/calendar/301" for
    "<site>/kk/calendar/301" or "/en/calendar/301"); None for a link to anywhere else."""
    host = _site_host()
    if bare.startswith(host + "/"):
        return _without_language(bare[len(host) :])
    return _without_language(bare) if bare.startswith("/") else None


def _site_pages(texts: list[str]) -> set[str]:
    """The site's own pages ``texts`` link to, each without its language."""
    rest = r"[^\s\"'<>\u00ab\u00bb]*"  # up to a space, a quote, an angle bracket or a guillemet
    # The site's own host, not one that merely ends with it ("fake" + host), or a path from the root.
    site = rf"(?:^|[^\w.-])(?:www\.)?{re.escape(_site_host())}(/{rest})"
    mention = re.compile(rf"{site}|(?<![\w.:/-])(/(?:{_LANGUAGES})/{rest})")
    pages = set()
    for text in texts:
        for found in mention.finditer(text.lower()):
            path = (found.group(1) or found.group(2)).rstrip(".,;:!?)").rstrip("/")
            pages.add(_without_language(path))
    return pages


def written_by_them(url: str, texts: list[str]) -> bool:
    """Whether one of ``texts`` holds this link, give or take its scheme, "www." and a final slash.

    The link must be there whole: "routes/12" is not written by whoever wrote "routes/123". A page of
    the site itself is one page in every language, so a stage's Kazakh text may link to the Kazakh page
    of the race whose Russian page the user gave.
    """
    bare = _bare(url)
    if not bare:
        return False
    page = _site_page(bare)
    if page is not None and page in _site_pages(texts):
        return True
    whole = re.compile(re.escape(bare) + r"(?![\w-])")
    return any(whole.search(text.lower()) for text in texts)


def _line(value) -> str:
    return value.strip()[: _MAX["title"]] if isinstance(value, str) else ""


def _url(value: str) -> str | None:
    url = value.strip()
    if not re.match(r"^https?://", url, re.IGNORECASE):
        url = "https://" + url
    try:
        URLValidator(schemes=["http", "https"])(url)
    except ValidationError:
        return None
    return url if len(url) <= _URL_MAX else None


def _typed_point(place: dict, texts: list[str]) -> places.Point | None:
    """The coordinates the model gave, when the user wrote both numbers."""
    try:
        lat, lng = float(place["lat"]), float(place["lng"])
    except (KeyError, TypeError, ValueError):
        return None
    if not on_earth(lat, lng):
        return None
    said = " ".join(texts)
    # a comma is the decimal point of "43,25 76,95" and parts the two of "43.25,76.95"
    for spoken in (said.replace(",", "."), said.replace(",", " ")):
        if all(re.search(rf"(?<![\d.]){re.escape(str(number))}", spoken) for number in (place["lat"], place["lng"])):
            return lat, lng
    return None


def _numbers(place: dict) -> tuple[float, float] | None:
    """A place's latitude and longitude as numbers kept to six decimals, as a row holds them; None without both."""
    try:
        return round(float(place["lat"]), 6), round(float(place["lng"]), 6)
    except (KeyError, TypeError, ValueError):
        return None


class _Checker:
    def __init__(
        self,
        current: dict,
        texts: list[str],
        rows: list[dict],
        point: places.Point | None,
        images: list[str],
        documents: Callable[[], list[str]],
    ):
        self.current = current
        self._documents = documents
        self.images = images
        self.texts = texts
        # A link may also come from the form as it stands: an edited event's own links, and the ones
        # its descriptions or a news item's text carry, were written by people too.
        written = [
            text for name in RICH_FIELDS if isinstance(current.get(name), dict) for text in current[name].values()
        ]
        self.sources = [*texts, *(str(current.get(name) or "") for name in URL_FIELDS), *map(str, written)]
        self.rows = rows
        self.point = point
        self.out = Checked()

    @cached_property
    def documents(self) -> list[str]:
        """What the form's own documents say, read only for a link or a point found nowhere else."""
        return self._documents()

    def _known(self, url: str) -> bool:
        """Whether people wrote this link: in the conversation, in the form, or in one of its documents."""
        return written_by_them(url, self.sources) or written_by_them(url, self.documents)

    def _typed(self, place: dict) -> places.Point | None:
        """The place's coordinates, when the user or one of the form's documents wrote both numbers."""
        if _numbers(place) is None:
            return None
        return _typed_point(place, self.texts) or _typed_point(place, self.documents)

    def texts_in_three_languages(self, answer: dict, names: tuple[str, ...]) -> None:
        for name in names:
            value = answer.get(name)
            if not isinstance(value, dict):
                continue
            kept = {}
            for lang in LANGUAGES:
                text = value.get(lang)
                if not isinstance(text, str):
                    continue
                text = text.strip()
                if name in RICH_FIELDS:
                    # The page gets the pictures back; what is kept for the conversation does without
                    # them, since the next turn's form brings them again.
                    shown = self._own_links_only(
                        sanitize_rich_html(pictures.restore(text, self.images), allow_img=True)
                    )
                    self.out.form[f"{name}_{lang}"] = shown
                    kept[lang] = sanitize_rich_html(shown)
                else:
                    kept[lang] = self.out.form[f"{name}_{lang}"] = text[: _MAX[name]]
            if kept:
                self.out.set[name] = kept

    def _left_out(self, url: str) -> None:
        note = _("A link that is in neither your messages nor the form was left out: %(url)s") % {"url": url}
        if note not in self.out.notes:
            self.out.notes.append(note)

    def _own_links_only(self, html: str) -> str:
        """``html`` with each link nobody wrote turned back into its words."""
        soup = BeautifulSoup(html, "html.parser")
        for anchor in soup.find_all("a"):
            href = str(anchor.get("href") or "")
            if href and not self._known(href):
                self._left_out(href)
                anchor.unwrap()
        return str(soup)

    def dates(self, answer: dict) -> None:
        for name in ("date_start", "date_end"):
            if name not in answer:
                continue
            value = answer[name]
            if value in ("", None):
                self.out.set[name] = self.out.form[name] = ""
                continue
            try:
                self.out.set[name] = self.out.form[name] = datetime.date.fromisoformat(str(value)).isoformat()
            except ValueError:
                continue
        # An end before the start -- the model's, or the form's own after the start moved -- is emptied.
        start = self.out.form.get("date_start", self.current.get("date_start", ""))
        end = self.out.form.get("date_end", self.current.get("date_end", ""))
        if start and end and end < start:
            self.out.set["date_end"] = self.out.form["date_end"] = ""

    def ids(self, answer: dict) -> None:
        for name, form_name, model in (
            ("event_type_ids", "event_types", EventType),
            ("discipline_ids", "disciplines", Discipline),
        ):
            value = answer.get(name)
            if not isinstance(value, list):
                continue
            asked = [int(item) for item in value if str(item).isdecimal()]
            known = set(model.objects.filter(pk__in=asked).values_list("pk", flat=True))
            self.out.set[name] = self.out.form[form_name] = [pk for pk in asked if pk in known]

    def tracking(self, answer: dict) -> None:
        """The form's "Timing by tracks" box (issue #447, R18): ticked or not, nothing else."""
        value = answer.get("timing_by_tracks")
        if isinstance(value, bool):
            self.out.set["timing_by_tracks"] = self.out.form["timing_by_tracks"] = value

    def links(self, answer: dict) -> None:
        for name in URL_FIELDS:
            value = answer.get(name)
            if not isinstance(value, str):
                continue
            if not value.strip():
                self.out.set[name] = self.out.form[name] = ""
                continue
            url = _url(value)
            if url is None or not self._known(value):
                self._left_out(value)
                continue
            self.out.set[name] = self.out.form[name] = url

    def place(self, answer: dict) -> None:
        given = answer.get("place")
        if not isinstance(given, dict):
            return
        venue = given.get("venue")
        venue = venue if isinstance(venue, dict) else {}
        place = {
            **{key: _line(given.get(key)) for key in ("country", "region", "city")},
            "venue": {lang: _line(venue.get(lang)) for lang in LANGUAGES},
            "lat": given.get("lat") if isinstance(given.get("lat"), (int, float, str)) else None,
            "lng": given.get("lng") if isinstance(given.get("lng"), (int, float, str)) else None,
        }
        found = places.resolve(place, self.rows, self._typed(place) or self.point)
        if found.location is not None:
            self.out.form["location"] = found.location
        elif found.new_venue is not None:
            self.out.form["new_venue"] = found.new_venue
        else:
            if found.missing_city:
                self.out.notes.append(
                    _("%(city)s is not among the site's places: choose the place in the form.")
                    % {"city": found.missing_city}
                )
            return
        self.out.set["place"] = place


class _ScheduleChecker(_Checker):
    """The schedule's rows of an answer (issue #614), checked as the event form checks them."""

    def schedule(self, answer: dict) -> None:
        given = answer.get("schedule")
        if not isinstance(given, list):
            return
        kept, shown, started = [], [], False
        for row in given[:SCHEDULE_MAX_ROWS]:
            time = _CLOCK.match(str(row.get("time") or "").strip()) if isinstance(row, dict) else None
            if time is None:
                continue  # a row is kept only with a time, as the form keeps it
            text = row.get("text") if isinstance(row.get("text"), dict) else {}
            texts = {
                lang: text[lang].strip()[:SCHEDULE_TEXT_MAX_LENGTH] if isinstance(text.get(lang), str) else ""
                for lang in LANGUAGES
            }
            day = str(row.get("day") or "1")
            if day.isdecimal() and int(day) > SCHEDULE_MAX_DAYS:
                continue  # no event's day -- a date written in its place --, and no list of days runs that far
            start = row.get("start") is True and not started
            started = started or start
            clock = f"{int(time[1]):02d}:{time[2]}"
            words = {"day": int(day) if day.isdecimal() and int(day) >= 1 else 1, "time": clock}
            place, said = self._row_place(row.get("place"), clock)
            kept.append({**words, "text": texts, "start": start, "place": said})
            shown.append({**words, **{f"text_{lang}": texts[lang] for lang in LANGUAGES}, "start": start, **place})
        if given and not kept:
            # rows none of whose times could be read change nothing: an empty list would take every row out
            self.out.notes.append(_("The schedule was left as it is: none of its times could be read."))
            return
        self.out.set["schedule"] = kept
        self.out.form["schedule"] = shown

    def _form_places(self) -> tuple[set[int], set[tuple[float, float]]]:
        """The places the form's own rows hold (prompt._schedule): venues by id, points as numbers -- written by people,
        as the form's links are, so an answer that gives one back keeps it."""
        venues, points = set(), set()
        for row in self.current.get("schedule") or []:
            place = row.get("place") if isinstance(row, dict) else None
            if not isinstance(place, dict):
                continue
            if isinstance(place.get("location_id"), int):
                venues.add(place["location_id"])
            point = _numbers(place)
            if point is not None:
                points.add(point)
        return venues, points

    def _row_place(self, given, time: str) -> tuple[dict, dict | None]:
        """A row's place, found as the event's is: one the form's row holds, given back; a venue of the site's, or the
        numbers the user wrote; a spot the site does not have, or a city alone, leaves the row without one, with a
        note -- a row proposes no new venue."""
        if not isinstance(given, dict):
            return {}, None
        venues, points = self._form_places()
        if isinstance(given.get("location_id"), int) and given["location_id"] in venues:
            return {"location": given["location_id"]}, given
        point = _numbers(given)
        if point is not None and point in points:
            return {"lat": point[0], "lng": point[1]}, given
        named_venue: dict = given["venue"] if isinstance(given.get("venue"), dict) else {}
        venue_names = {lang: _line(named_venue.get(lang)) for lang in LANGUAGES}
        place = {
            **{key: _line(given.get(key)) for key in ("country", "region", "city")},
            "venue": venue_names,
            "lat": given.get("lat") if isinstance(given.get("lat"), (int, float, str)) else None,
            "lng": given.get("lng") if isinstance(given.get("lng"), (int, float, str)) else None,
        }
        typed = self._typed(place)
        found = places.resolve(place, self.rows, typed)
        named = next((row for row in self.rows if row.get("pk") == found.location), None)
        if found.location is not None and named is not None and not named.get("is_hidden"):
            return {"location": found.location}, place
        if typed is not None:
            # to the six decimals a row keeps, as a point tapped on its map is: more is refused on saving
            return {"lat": round(typed[0], 6), "lng": round(typed[1], 6)}, place
        spot = next((name for name in venue_names.values() if name), "") or _line(given.get("city"))
        if spot:
            note = _("Choose the place of the %(time)s row in the form: %(place)s is not one of the site's venues.") % {
                "time": time,
                "place": spot,
            }
            if note not in self.out.notes:
                self.out.notes.append(note)
        return {}, None


def replaced(current: dict, form: dict, said: list[str]) -> str | None:
    """A note naming the dates and links of the form's that an answer from a document changed: the model does not
    always say so, and nothing the organizer had put there goes unseen. None when there are none -- a link the user
    wrote themselves (``said``), or the same one written another way, is no surprise."""
    held = []
    for name in ("date_start", "date_end", *URL_FIELDS):
        old, new = str(current.get(name) or ""), str(form.get(name) or "")
        if not old or name not in form or new == old:
            continue
        if name in URL_FIELDS and (_bare(new) == _bare(old) or written_by_them(new, said)):
            continue
        held.append(_day(old) if name.startswith("date") else old)
    return (
        _("Changed in the form, where it was: %(old)s. If that was right, say so.") % {"old": ", ".join(held)}
        if held
        else None
    )


def _day(value: str) -> str:
    """The form's day in the page's words; as it stands when the browser or a program wrote it some other way."""
    from calendar_app.views import date_range_words  # the views link conversations: import late

    try:
        return date_range_words(datetime.date.fromisoformat(value))
    except ValueError:
        return value


def check(
    answer: dict,
    *,
    kind: str = Conversation.Kind.EVENT,
    current: dict,
    texts: list[str],
    rows: list[dict],
    point: places.Point | None = None,
    images: list[str] | None = None,
    documents: Callable[[], list[str]] = list,
) -> Checked:
    """The parts of the model's ``set`` that pass, as kept and as the page's form values, with notes.

    ``current`` is the form as it stands (``prompt.describe_form``), ``texts`` everything the
    user wrote in the conversation, ``rows`` the places the page offers, ``point`` the
    start of a track they attached, ``images`` the pictures the descriptions' marks stand for, and
    ``documents`` reads what the form's documents say: the model may name a link it read there before.
    """
    checker = _ScheduleChecker(current, texts, rows, point, images or [], documents)
    fixed = set(current.get("fixed") or [])
    if isinstance(answer, dict) and fixed & set(answer):
        # what follows the event's virtual rides is not the answer's to change (issue #614)
        answer = {name: value for name, value in answer.items() if name not in fixed}
        checker.out.notes.append(
            _("The event's days and the line under its link follow its virtual rides: they were left as they are.")
        )
    if isinstance(answer, dict) and kind == Conversation.Kind.NEWS:
        checker.texts_in_three_languages(answer, NEWS_FIELDS)
    elif isinstance(answer, dict):
        checker.texts_in_three_languages(answer, TEXT_FIELDS)
        checker.dates(answer)
        checker.ids(answer)
        checker.tracking(answer)
        checker.links(answer)
        checker.place(answer)
        checker.schedule(answer)
    return checker.out
