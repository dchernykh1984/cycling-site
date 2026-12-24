from django import template
from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from django.utils.dateformat import format as date_format
from django.utils.html import format_html
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from calendar_app import files, uploads
from cycling_site.page_mixins import active_locale_page_url
from cycling_site.text_search import fold_table
from locations.models import LocationsMapPage

register = template.Library()


@register.simple_tag
def filter_places_limit() -> dict:
    """A place picker's limit and what it says past it (calendar_app.place_filter)."""
    from calendar_app.place_filter import MAX_FILTER_PLACES, too_many_text

    return {"max": MAX_FILTER_PLACES, "text": too_many_text()}


# The Reset link's mark in a calendar page's address (``?reset=1``): the reader cleared the filter themselves
RESET_MARK = "reset"


@register.simple_tag(takes_context=True)
def saved_places_held(context) -> bool:
    """Whether the page opened on every place in place of the reader's saved places -- past the places limit, kept
    before it came in (DefaultFilterRedirectMixin): saving from it leaves them alone then, unless the place filter is
    changed there. A page whose address names places saves those, and a page the reader reset saves it cleared, as
    "always save" does (review, 2026-12-05)."""
    from calendar_app.place_filter import MAX_FILTER_PLACES, place_filter

    request = context["request"]
    if not request.user.is_authenticated or RESET_MARK in request.GET or any(request.GET.getlist("location")):
        return False
    saved = list(request.user.preferred_locations.values_list("pk", flat=True))
    # a filter shows at most the places it names: the tree is read only for a long one
    return len(saved) > MAX_FILTER_PLACES and place_filter(saved, request.user).too_many


@register.simple_tag
def cascade_context():
    """What the shared checkbox cascade (``_filter_multiselect_js.html``) needs from the server: its
    words, and the letters its search folds to Latin as the site's other searches do."""
    return {"more": _("%(count)s more: refine the search"), "fold": fold_table()}


@register.filter
def getitem(form, field_name):
    try:
        return form[field_name].value()
    except (KeyError, AttributeError):
        return None


def _utc_offset(moment) -> str:
    """``UTC+5``, ``UTC+5:30``, ``UTC-3``, ``UTC`` -- the same in every language."""
    minutes = int(moment.utcoffset().total_seconds()) // 60
    if not minutes:
        return "UTC"
    hours, rest = divmod(abs(minutes), 60)
    return f"UTC{'+' if minutes > 0 else '-'}{hours}" + (f":{rest:02d}" if rest else "")


def _moment_words(moment) -> str:
    """5 January 2027, 19:00 (UTC+5): the day in an event's own words, the time after it as a chat's text has it."""
    return f"{date_range_words(moment.date())}, {date_format(moment, 'H:i')} ({_utc_offset(moment)})"


@register.simple_tag(takes_context=True)
def event_time(context, moment, event_zone):
    """A moment bound to an event's place (issue #344): in the event's zone with its offset, and
    again in the reader's when their browser has told it and the two offsets differ at that moment."""
    if moment is None:
        return ""
    there = timezone.localtime(moment, event_zone)
    shown = _moment_words(there)
    reader_zone = getattr(context.get("request"), "reader_timezone", None)
    if reader_zone is None:
        return shown
    here = timezone.localtime(moment, reader_zone)
    if here.utcoffset() == there.utcoffset():
        return shown
    return format_html(
        "{} &middot; {}",
        shown,
        _("your time: %(time)s") % {"time": _moment_words(here)},
    )


def _row_place(row, competition, map_page: str) -> dict | None:
    """A schedule row's place beside its time, linked to the site's map: its venue, its point, or, for the start that
    names none, the event's venue -- or, at its city's "Other location", that the start's place is not given."""
    item = row.item
    if item is None:
        return None

    def on_map(query: str) -> str:
        return f"{map_page}?{query}" if map_page else ""

    if item.location_id is not None and not item.location.is_deleted:
        return {"name": item.location.name, "href": on_map(f"location={item.location_id}")}
    if item.lat is not None and item.lng is not None:
        return {"name": _("a point on the map"), "href": on_map(f"point={item.lat},{item.lng}")}
    venue = competition.location
    if not row.is_start or venue is None:
        return None
    if venue.is_hidden:
        return {"name": _("the start's place is not given"), "href": ""}
    return {"name": venue.name, "href": on_map(f"location={venue.pk}")}


def _reader_time(row, zone, reader_zone) -> str:
    """A schedule row's time on the reader's clock when their zone's offset differs from the place's, with their day
    when it is another; "" else."""
    from calendar_app.views import day_words

    there, here = row.moment.astimezone(zone), row.moment.astimezone(reader_zone)
    if here.utcoffset() == there.utcoffset():
        return ""
    time = f"{date_format(here, 'H:i')} ({_utc_offset(here)})"
    if here.date() != row.date:
        time = f"{time}, {day_words(here.date())}"
    return _("your time: %(time)s") % {"time": time}


@register.simple_tag(takes_context=True)
def event_schedule(context, competition) -> dict | None:
    """The event's schedule as its page shows it (issue #614), or None without one: its rows -- its own and its
    virtual rides' starts -- in order, each with its time on the clock at the place, its words, its ride's page and its
    place, the offset of the place's zone said once; and, where the reader's browser has told the site an offset that
    differs, the reader's time -- the start's, and every row's of an event held in virtual rides, whose riders join
    from anywhere."""
    from django.utils.translation import pgettext

    from calendar_app import schedule
    from calendar_app.views import day_words

    zone = competition.timezone
    rows = competition.schedule_rows(zone)
    if not rows:
        return None
    reader_zone = getattr(context.get("request"), "reader_timezone", None)
    held = competition.held_in_rides
    ride_page = reverse("virtual_ride")
    map_page = active_locale_page_url(LocationsMapPage) or ""
    # rows on several days name each day once; an event over several days names its rows' day whatever they are, so
    # that rows all on its second day are not read as its first's (the maintainer, 2026-12-09)
    dated = bool(competition.date_end and competition.date_end > competition.date_start)
    dated = dated or len({row.date for row in rows}) > 1
    shown = []
    for index, row in enumerate(rows):
        words = schedule.caption(row)
        timed = reader_zone is not None and (row.is_start or held) and not row.cancelled
        shown.append(
            {
                "time": row.time,
                "iso": row.moment.isoformat(),
                # a schedule over several days names each day once, above its first row
                "day": day_words(row.date) if dated and (index == 0 or rows[index - 1].date != row.date) else "",
                "words": words or (pgettext("a schedule's start", "Start") if row.is_start else ""),
                # the mark of the start beside words of their own; a start without them reads "Start" alone
                "marked": row.is_start and bool(words) and not row.cancelled,
                "cancelled": row.cancelled,
                # a cancelled ride is nobody's (specs/716-invite-only-virtual-rides): its row links nowhere
                "link": f"{ride_page}?group={row.ride.pk}" if row.ride is not None and not row.cancelled else "",
                "place": _row_place(row, competition, map_page),
                "reader": _reader_time(row, zone, reader_zone) if timed else "",
            }
        )
    return {"rows": shown, "offset": _utc_offset(rows[0].moment.astimezone(zone))}


@register.filter
def weekday_words(start, end=None):
    """``{{ comp.date_start|weekday_words:comp.date_end }}``: the weekdays those days fall on."""
    from calendar_app.views import weekday_words as words

    return words(start, end)


@register.filter
def date_range_words(start, end=None):
    """``{{ comp.date_start|date_range_words:comp.date_end }}``: an event's days in words (rule 12)."""
    from calendar_app.views import date_range_words as words

    return words(start, end) if start else ""


@register.simple_tag(takes_context=True)
def files_room(context):
    """What a participant may still add to the event on the page and upload now (calendar_app.files.room), whole MB
    for the line the page shows and bytes with the words for its check before sending; None for an organizer."""
    request = context.get("request")
    room = files.room(request.user, context.get("competition")) if request else None
    if room is None:
        return None
    used = sum(nbytes for _seconds, nbytes in room["frees"])
    texts = {
        "event": files.event_text("%(total)s"),
        "day": files.day_text("%(total)s", "%(wait)s"),
        "day_too_big": files.day_too_big_text("%(total)s"),
        "hours": _("%(hours)s h %(minutes)s min"),
        "minutes": _("%(minutes)s min"),
        # the room line itself (_files_room.html), said again as files are picked, uploaded and removed
        "room": _(
            "You can add %(event_left)s MB more to this event (of %(event_cap)s MB) and upload %(day_left)s MB more "
            "now (%(day_cap)s MB a day)."
        ),
    }
    return {
        "event_left_mb": max(0, room["event_cap"] - room["event_kept"]) // files.MB,
        "event_cap_mb": room["event_cap"] // files.MB,
        "day_left_mb": max(0, room["day_cap"] - used) // files.MB,
        "day_cap_mb": room["day_cap"] // files.MB,
        "data": {**room, "texts": texts},
    }


@register.simple_tag(takes_context=True)
def picked_uploads(context):
    """What the event form's files need to go as they are picked (calendar_app.uploads): where to, in which language,
    the words the page says, and the uploads a form sent back named -- shown uploaded again, not lost."""
    request = context.get("request")
    return {
        "url": reverse("api_v1:upload"),
        "language": (get_language() or settings.LANGUAGE_CODE)[:2],
        "kept": uploads.kept_for_page(request) if request is not None and request.method == "POST" else [],
        "words": {
            "uploading": _("Uploading: %(name)s"),
            "progress": _("Uploading: %(name)s, %(done)s of %(total)s MB"),
            "uploaded": _("Uploaded: %(name)s, %(size)s MB"),
            "uploaded_kb": _("Uploaded: %(name)s, %(size)s KB"),
            "remove": _("Remove"),
            "failed": _("The file did not upload. Pick it again."),
            "waiting": _("Wait until the files finish uploading, then save."),
        },
    }


@register.simple_tag
def kept_file(field, file) -> dict:
    """A file the event keeps from before, said under its field as a file uploaded on the page is (_kept_file.html):
    its name linked to it and its size, a ``small`` one's in KB, else in MB; with the name of what a save sends to take
    it away, and whether a save sent back with a mistake had it taken away already."""
    name = file.name.rsplit("/", 1)[-1]
    size = files.size(file.name)
    small = 0 < size < files.MB / 10
    clear = field.field.widget.clear_checkbox_name(field.html_name)
    return {
        "name": name,
        "link": format_html('<a href="{}" target="_blank" rel="noopener">{}</a>', file.url, name),
        "small": small,
        "size": size / (1024 if small else files.MB),
        "clear": clear,
        "cleared": bool(field.form.is_bound and field.form.data.get(clear)),
    }
