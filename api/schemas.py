"""Shared schema types used across multiple API endpoints.

The bounded string types below exist because a limit that lives only in the database is enforced in
the worst possible place: an over-long value passes validation, reaches the INSERT, and comes back
as a 500 rather than a 422 naming the field. That is how a 294-character registration link -- a
Google form with a Facebook click-id glued on -- failed a nightly agent run twice against a
varchar(200) column, and it would have done the same to anyone using the site's own form.

The numbers are written out rather than read off the models, so they are plain in the generated
OpenAPI and mypy can see them. ``api.tests`` asserts each one still matches the column it stands
for, so widening a column cannot leave the API refusing what the database would now accept.
"""

from http import HTTPStatus
from typing import Annotated, Any

from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import translation
from ninja import Schema
from ninja.errors import HttpError
from pydantic import AfterValidator, Field

# calendar_app.Competition.url_route and its four siblings (Django's URLField default).
MAX_URL_LENGTH = 200
# calendar_app.Competition.title and locations.Location.name, the two this bounds.
MAX_TITLE_LENGTH = 255
# calendar_app.Competition.preview_text, the line a chat shows under a pasted link (#318).
MAX_PREVIEW_TEXT_LENGTH = 200
# calendar_app.CompetitionScheduleItem.text, a row of an event's schedule (#614), and how many rows it takes.
MAX_SCHEDULE_TEXT_LENGTH = 100
MAX_SCHEDULE_ROWS = 20
# How many rows a request's schedule may carry: the event's own, and the rows of the rides it is held in sent back as
# they were read -- a group race whose categories start apart gives one each --, which are passed over.
MAX_SCHEDULE_ROWS_SENT = 10 * MAX_SCHEDULE_ROWS


def _web_link(value: str) -> str:
    """What the site's own form takes as a link, and as it stores it.

    The event's page and the moderation page put the link in an href, so a ``javascript:`` or
    ``data:`` address an API caller sent ran in the session of whoever clicked it.
    """
    if not value:
        return value
    try:
        return forms.URLField(max_length=MAX_URL_LENGTH).clean(value)
    except ValidationError as error:
        raise ValueError(" ".join(error.messages)) from None


Url = Annotated[str, Field(max_length=MAX_URL_LENGTH), AfterValidator(_web_link)]
Title = Annotated[str, Field(max_length=MAX_TITLE_LENGTH)]
PreviewText = Annotated[str, Field(max_length=MAX_PREVIEW_TEXT_LENGTH)]
ScheduleText = Annotated[str, Field(max_length=MAX_SCHEDULE_TEXT_LENGTH)]
# A time of day on the clock at the event's place (#614): "HH:MM", or "HH:MM:00" as many clients write it -- never a
# zone, an offset, a second or a number, which pydantic's own time type would take, and never read in another zone.
ClockTime = Annotated[str, Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9](:00)?$", examples=["07:00"])]


class LocalizedStr(Schema):
    """A string value with translations for all three supported locales."""

    ru: str = ""
    kk: str = ""
    en: str = ""


class LocalizedTitle(LocalizedStr):
    """A localized name or title, every locale bounded like the column behind it."""

    ru: Title = ""
    kk: Title = ""
    en: Title = ""


class LocalizedPreviewText(LocalizedStr):
    """An event's link preview line, every locale bounded like the column behind it."""

    ru: PreviewText = ""
    kk: PreviewText = ""
    en: PreviewText = ""


class LocalizedScheduleText(LocalizedStr):
    """A schedule row's text (#614), every locale bounded like the column behind it."""

    ru: ScheduleText = ""
    kk: ScheduleText = ""
    en: ScheduleText = ""


class Point(Schema):
    """A point on the earth, as a venue's coordinates are written."""

    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


def localize_field(obj: Any, field: str) -> LocalizedStr:
    # Use __dict__ to bypass modeltranslation's language proxy and read the raw DB column value.
    raw = obj.__dict__.get(field) if hasattr(obj, "__dict__") else None
    fallback = raw if isinstance(raw, str) and raw else ""
    return LocalizedStr(
        ru=getattr(obj, f"{field}_ru", None) or fallback,
        kk=getattr(obj, f"{field}_kk", None) or fallback,
        en=getattr(obj, f"{field}_en", None) or fallback,
    )


def refuse_nulls(data: dict, *fields: str) -> None:
    """A patch's null for a field that holds none is a 422: saved, it failed, or put another language's words there."""
    nulls = [field for field in fields if field in data and data[field] is None]
    if nulls:
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, f"{', '.join(nulls)} cannot be null")


def asked_language(request) -> str:
    """The language the asking page speaks, by its first Accept-Language, else the member's own: a refusal shown on
    a page -- a gate's on the settings page, a workout's on Training -- is told in that page's words."""
    asked = request.headers.get("Accept-Language", "").split(",")[0].split("-")[0].strip().lower()
    return asked if asked in dict(settings.LANGUAGES) else translation.get_language()
