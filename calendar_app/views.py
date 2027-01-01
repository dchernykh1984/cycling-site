import datetime
import functools
import json
import uuid
from calendar import monthrange
from enum import StrEnum
from urllib.parse import urlencode as query_string

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import redirect_to_login
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.paginator import Paginator
from django.core.serializers.json import DjangoJSONEncoder
from django.db import IntegrityError, transaction
from django.db.models import Max, Min, Prefetch, Q
from django.db.models.functions import Coalesce
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render, resolve_url
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.cache import patch_cache_control
from django.utils.dates import MONTHS
from django.utils.html import format_html
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.generic import TemplateView, View

from accounts import managing, roles, virtual_members
from accounts.access import ParticipantRequiredMixin
from assistant.conversations import link as link_conversation
from cycling_site.forms import flash_first_error, save_comment
from cycling_site.sanitize import sanitize_rich_html
from cycling_site.setup_hints import sign_in_url
from locations.maps import map_links, start_point
from locations.models import (
    Location,
    LocationConflictError,
    LocationPendingError,
    LocationProposal,
    catch_all_pks,
    chain_is_approved,
    deepest_chosen,
    geography_above_is_approved,
    listed_under_label,
    listed_under_order,
    locations_filter_data,
    lock_competition_location,
    map_display_node,
    own_places,
    places_above,
    public_places_version,
)
from protocols import fpg
from protocols import sections as protocol_sections
from protocols.access import shows_protocols
from ratings.results import needs as rating_needs
from registrations import registering
from registrations.models import counts, taken_places
from trainer import discord
from trainer.records import name_now

from . import changes, last_view, organizers, repeat, reports, ride_picture, schedule
from . import draft as drafts
from . import files as event_files
from . import uploads as picked_uploads
from .forms import (
    AddCompetitionCommentForm,
    CompetitionFilterForm,
    CompetitionMaterialFormSet,
    CompetitionScheduleFormSet,
    RegistrationSettingsForm,
    RejectCompetitionForm,
    RepeatDayForm,
    ReportCompetitionForm,
    SubmitCompetitionForm,
    birth_bound,
)
from .guest_region import OFFERED_COOKIE, guest_region
from .listing_seo import CATCH_ALL_DISCIPLINE_PREFIX, describe_filters, index_policy, landing_filters
from .models import (
    REGISTRATION_SETTINGS,
    RELAY_MAX_MEMBERS_DEFAULT,
    SCHEDULE_HELD_EXTRA_DAYS,
    SCHEDULE_MAX_DAYS,
    Competition,
    CompetitionComment,
    CompetitionFavorite,
    CompetitionInvite,
    CompetitionMaterial,
    CompetitionReport,
    CompetitionScheduleItem,
    Discipline,
    DisciplineCategory,
    EventType,
    attach_places,
)
from .place_filter import place_filter, too_many_saved_text
from .seo import sports_event
from .share import chat_text, day_heading, day_label, place_words
from .tracks import route_track
from .visibility import (
    OverEventMovedAheadError,
    awaiting_review,
    can_delete,
    can_manage_or_own,
    can_open,
    can_see,
    listed_events,
    manages,
    moderates,
    moves_over_event_ahead,
    public_events,
    refusal,
)

# Top events first, then by day; the pk keeps the order the same from one page to the next.
LISTING_ORDER = ("-is_top", "date_start", "pk")
LIST_PAGE_SIZE = 20


def _get_locations_data(user=None) -> list:
    """Approved Location nodes (+ the given user's own pending proposals) in 3 languages.

    Includes hidden depth-4 fallback venue nodes so that JS can use them for
    auto-assignment when no real venue is selected. Pending locations are visible
    only to the user who proposed them, so they can pick their own before approval.
    """
    return locations_filter_data(user)


def _resolve_competition_location(cd, user, *, approved):
    """Location for a competition: a freshly proposed venue if the form asked for one.

    Organizer+ submitters get an approved venue directly; everyone else proposes a
    pending venue they can use immediately (issue #111).
    """
    new_name = (cd.get("new_venue_name") or "").strip()
    city = cd.get("new_venue_city")
    if new_name and city is not None:
        return Location.propose_venue(
            city,
            new_name,
            cd.get("new_venue_lat"),
            cd.get("new_venue_lng"),
            name_kk=(cd.get("new_venue_name_kk") or "").strip(),
            name_en=(cd.get("new_venue_name_en") or "").strip(),
            submitted_by=user,
            # A venue is only public where the geography above it is. The submitter may pick their
            # own pending city here, and publishing a venue inside it would leak that city through
            # the competition and leave the branch holding approved work, which blocks its rejection.
            approved=approved and chain_is_approved(city),
        )
    if cd.get("location") is None and city is not None:
        # The city picked with no venue stands for its catch-all, which the page could not name: a city added on the
        # site has none until it is asked for.
        return Location.catch_all_of(city)
    return cd.get("location")


def _disciplines_for_locale() -> list:
    """Disciplines with the name resolved for the active language.

    Uses the model's translated ``name`` (modeltranslation fallback ru->en->kk) rather than the raw
    ``name_<lang>`` column: an empty translation would otherwise yield blank picker options that
    collapse distinct disciplines into one checkbox via the cascade's name de-duplication.
    ``catch_all``: whether it is its direction's "Other (...)", what the direction chosen alone stands for.
    """
    disciplines = Discipline.objects.annotate(catch_all=Q(name_en__startswith=CATCH_ALL_DISCIPLINE_PREFIX))
    return [{"pk": d.pk, "name": d.name, "category_id": d.category_id, "catch_all": d.catch_all} for d in disciplines]


def _selected_discipline_ids(form) -> list:
    """The discipline ids currently chosen on the submit/edit form (initial ints or POSTed
    strings), as a JSON-serializable list so the discipline picker can restore its state."""
    selected: list[int] = []
    for value in form["disciplines"].value() or []:
        try:
            pk = int(value)
        except (TypeError, ValueError):
            continue
        if pk not in selected:
            selected.append(pk)
    return selected


def _categories_for_locale() -> list:
    """Direction categories with the name resolved for the active language (modeltranslation fallback)."""
    return [{"pk": c.pk, "name": c.name} for c in DisciplineCategory.objects.all()]


def _discipline_picker_context(form) -> dict:
    """Context for the direction->discipline cascade discipline picker on the submit/edit forms.

    ``discipline_categories_json`` is keyed distinctly from the registration ``categories_json``
    those views already pass, so the two never collide.
    """
    return {
        "discipline_categories_json": _categories_for_locale(),
        "disciplines_json": _disciplines_for_locale(),
        "selected_disciplines": _selected_discipline_ids(form),
    }


def _event_types_for_locale() -> list:
    """Event types with the name resolved for the active language (modeltranslation fallback)."""
    return [{"pk": e.pk, "name": e.name} for e in EventType.objects.all()]


def _parse_date(value, default):
    """Parse an ISO date string, falling back to ``default`` on missing/invalid input."""
    if value:
        try:
            return datetime.date.fromisoformat(value)
        except (ValueError, TypeError):
            return default
    return default


def _parse_int_ids(values) -> set:
    """Flatten GET values into a set of ints; ignore non-integer junk.

    Each value may itself be a comma-joined group of ids (same-name nodes merged
    into one multi-select choice), and several values may be passed via getlist.
    """
    ids: set[int] = set()
    for value in values or []:
        for part in str(value).split(","):
            part = part.strip()
            if not part:
                continue
            try:
                ids.add(int(part))
            except (ValueError, TypeError):
                continue
    return ids


def _location_descendant_pks(location_ids) -> set:
    """Union of descendant pks (incl. self) for the deepest of the given location ids."""
    ids = _parse_int_ids(location_ids)
    if not ids:
        return set()
    pks: set[int] = set()
    for loc in deepest_chosen(ids):
        pks.update(loc.get_descendants(include_self=True).values_list("pk", flat=True))
    return pks


def _apply_id_filters(qs, event_type_ids, discipline_ids, direction_ids):
    """Apply integer-keyed multi-select filters; non-integer values are ignored.

    Each argument is a list of GET values (each value may itself be a comma-joined
    group of ids). Chosen disciplines win over directions, as a city does over its country: with
    any discipline in the query a competition matches by its disciplines alone, and the directions
    only say which disciplines the picker offers (the page keeps them in the address so their boxes
    stay ticked); without one, it matches by a discipline in a chosen direction. Both
    ``event_types`` and ``disciplines`` are many-to-many, so each join is de-duplicated -- without
    that a race carrying two of the selected values would be listed twice.
    """
    event_types = _parse_int_ids(event_type_ids)
    if event_types:
        qs = qs.filter(event_types__id__in=event_types).distinct()
    disciplines = _parse_int_ids(discipline_ids)
    directions = _parse_int_ids(direction_ids)
    if disciplines:
        qs = qs.filter(disciplines__in=disciplines).distinct()
    elif directions:
        qs = qs.filter(disciplines__category_id__in=directions).distinct()
    return qs


def _apply_organizer_filter(qs, values):
    """The events the chosen organizers -- the members who posted them -- posted (issue #336); a value that
    is no id is no filter."""
    ids = _parse_int_ids(values)
    return qs.filter(submitted_by_id__in=ids) if ids else qs


def _organizers_days(user, values) -> tuple[datetime.date, datetime.date] | None:
    """The first and the last day of the chosen organizers' events ``user`` may see: a page about an
    organizer shows every one of them, past and to come, unless its days are asked for (issue #336)."""
    ids = _parse_int_ids(values)
    if not ids:
        return None
    span = (
        listed_events(user)
        .filter(submitted_by_id__in=ids)
        .aggregate(first=Min("date_start"), last=Max(Coalesce("date_end", "date_start")))
    )
    return (span["first"], span["last"]) if span["first"] else None


def _only_favorite_requested(request) -> bool:
    """Whether the ``?favorite`` flag asks to show only the current user's favorites (issue #183)."""
    return (request.GET.get("favorite") or "").strip().lower() in ("1", "true", "on", "yes")


def _apply_favorite_filter(qs, request):
    """Restrict ``qs`` to the user's favorites when ``?favorite`` is set; anonymous users have none."""
    if not _only_favorite_requested(request):
        return qs
    if not request.user.is_authenticated:
        return qs.none()
    return qs.filter(favorited_by__user=request.user)


def _favorited_ids(request, competitions) -> set:
    """Ids among ``competitions`` the current user has favorited (empty for anonymous).

    ``competitions`` may be a queryset or an already-fetched sequence of competitions -- the list
    view passes the evaluated page rows so the page query is not re-run as an ``IN`` subquery.
    """
    if not request.user.is_authenticated:
        return set()
    return set(
        CompetitionFavorite.objects.filter(user=request.user, competition__in=competitions).values_list(
            "competition_id", flat=True
        )
    )


class ModeratorRequiredMixin(LoginRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not roles.at_least(request.user, roles.MODERATE_EVENTS):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


def _user_filter_default_params(user) -> tuple[list, bool]:
    """(param, ids) pairs reproducing the user's saved calendar-filter preferences (issue #229), and whether their
    places were past the limit and left out (calendar_app.place_filter), kept before it came in.

    Directions go as ``discipline_category`` and disciplines as ``discipline`` -- the same names the
    filter widgets restore from -- so the redirect below reconstructs exactly the saved selection.
    Each goes as one comma-joined value, and the places as the page's own place filter sends them
    (calendar_app.place_filter): one parameter per saved id put a member's few hundred places past the
    request line the server accepts, "Request Line is too large (4604 > 4094)" before any page (the
    maintainer, 2026-12-04).
    """
    if not user.is_authenticated:
        return [], False
    # The direction filter merges same-name disciplines across categories into one checkbox (e.g.
    # "Relay" lives under 11 directions), so a saved discipline stands in for all its same-name
    # siblings. Expand to that merged group (matching a name in any locale), so the redirect
    # reproduces exactly what the widget round-trips; the directions go along whole, and the
    # disciplines win over them on every page, as they do when picked by hand.
    names = {n for d in user.preferred_disciplines.all() for n in (d.name_ru, d.name_kk, d.name_en) if n}
    merged = (
        Discipline.objects.filter(Q(name_ru__in=names) | Q(name_kk__in=names) | Q(name_en__in=names))
        if names
        else Discipline.objects.none()
    )
    discipline_ids = list(merged.order_by("pk").values_list("pk", flat=True))
    places = place_filter(user.preferred_locations.values_list("pk", flat=True), user)
    pairs = [
        ("discipline_category", user.preferred_directions.order_by("pk").values_list("pk", flat=True)),
        ("discipline", discipline_ids),
        # past the limit, kept before it came in, it opens on every place, which the mixin says
        ("location", [] if places.too_many else places.sent),
        ("event_type", user.preferred_event_types.order_by("pk").values_list("pk", flat=True)),
    ]
    return [(name, ",".join(map(str, ids))) for name, ids in pairs if ids], places.too_many


class DefaultFilterRedirectMixin:
    """Open a filter page (calendar/list/map) with the user's saved preferences pre-applied.

    Fires only on a fresh visit -- a request with no query string at all. Once any param is present
    (including after the user clears the filter, which still submits the date range), the page is
    left exactly as asked, so the default is a starting point the user can always override or empty.
    Users without saved preferences are unaffected (issue #229). A guest opens on their own region
    instead, once a visit (calendar_app.guest_region, issue #332).
    """

    def get(self, request, *args, **kwargs):
        if not request.GET:
            pairs, too_many = _user_filter_default_params(request.user)
            if too_many:
                messages.warning(request, too_many_saved_text())
            if pairs:
                return redirect(f"{request.path}?{query_string(pairs, safe=',')}")
            region = guest_region(request)
            if region is not None:
                response = redirect(f"{request.path}?{urlencode([('location', region.pk)])}")
                # For the visit only: a guest who clears the region keeps the whole calendar after it.
                response.set_cookie(OFFERED_COOKIE, "1", samesite="Lax", secure=request.is_secure(), httponly=True)
                # It depends on where the guest is, which no address or cache key carries: no shared cache
                # may hand one guest's region to the next.
                patch_cache_control(response, private=True, no_store=True)
                return response
        return super().get(request, *args, **kwargs)


def upcoming_competitions(user, limit: int = 20) -> list[Competition]:
    """The next events, as plain rows.

    The grid draws itself from JSON after the page loads, so a crawler that does not run
    scripts sees a calendar with nothing in it. These rows are rendered into the page itself,
    which gives every event a link that can be followed from /calendar/ -- and gives a reader
    on a slow connection something to read before the grid appears.
    """
    today = timezone.localdate()
    events = list(
        # Hidden stays out for everybody, admins too: these rows carry no "hidden" badge, and they
        # are what a crawler reads. Invite-only rows are the reader's own business.
        listed_events(user)
        .filter(is_hidden=False)
        # A stage race that started yesterday and ends on Sunday is still ahead of the reader,
        # and dropping it the morning after day one is how a multi-day event disappears mid-race.
        .filter(Q(date_start__gte=today) | Q(date_end__gte=today))
        .select_related("location")
        .order_by(*LISTING_ORDER)[:limit]
    )
    attach_places(events)
    return events


#: The month names the picker offers. They are the same twelve strings the grid's own title is
#: built from, so a reader never sees two spellings of the same month on one page.
def calendar_year_choices() -> list[int]:
    """Every year the month picker can jump to, on the calendar, the list and the map alike.

    The arrows move one month per click, so reaching a race from six years ago meant seventy clicks
    on `prev`. The years span the events the site actually holds, and always include the current
    one -- an empty calendar still offers this year.
    """
    from django.db.models import Max, Min

    bounds = public_events().aggregate(first=Min("date_start"), last=Max("date_start"), last_end=Max("date_end"))
    years = [timezone.localdate().year]
    years += [when.year for when in bounds.values() if when]
    return list(range(min(years), max(years) + 1))


class ListingIndexMixin:
    """Tell search engines which calendar pages are pages (listing_seo.index_policy).

    The answer travels as an X-Robots-Tag header, not a meta tag, so a skin with its own base.html
    cannot lose it.
    """

    is_list = False

    def index_context(self, context, count=None, page_number=1):
        canonical_path, noindex = index_policy(self.request, is_list=self.is_list, count=count, page_number=page_number)
        if canonical_path:
            context["canonical_path"] = canonical_path
            context["canonical_url"] = self.request.build_absolute_uri(canonical_path)
        context["robots_noindex"] = noindex

    def render_to_response(self, context, **response_kwargs):
        response = super().render_to_response(context, **response_kwargs)
        if context.get("robots_noindex"):
            response["X-Robots-Tag"] = "noindex"
        return response


def overlapping(qs, date_from: datetime.date | None, date_to: datetime.date | None):
    """The events of ``qs`` that run on any day from ``date_from`` to ``date_to``, either end open.

    A race from Friday to Sunday is a weekend race, and one that began last week is still on: the list
    and the map show what the calendar's grid shows (issue #352), which asks FullCalendar's range the
    same way with its end excluded.
    """
    if date_from is not None:
        qs = qs.filter(Q(date_end__gte=date_from) | Q(date_end__isnull=True, date_start__gte=date_from))
    if date_to is not None:
        qs = qs.filter(date_start__lte=date_to)
    return qs


def end_of_month(day: datetime.date) -> datetime.date:
    """The last day of the month `day` falls in."""
    return day.replace(day=monthrange(day.year, day.month)[1])


def opening_last_day(today: datetime.date) -> datetime.date:
    """The last day a listing opens on: this month's, or the next month's once less than a week of this one is left --
    on 31 December it held three events, with seventeen ahead in January. The calendar says the same in its script
    (periodNav.opening)."""
    last = end_of_month(today)
    return last if today + datetime.timedelta(days=7) <= last else end_of_month(last + datetime.timedelta(days=1))


def last_day(date_from: datetime.date, date_to: datetime.date | None) -> datetime.date | None:
    """The last day a listing shows: one before the first day -- the page's own, once the reader moved the first past
    it -- gives way to the end of the first day's month. The calendar and the map say the same in their scripts."""
    return end_of_month(date_from) if date_to is not None and date_to < date_from else date_to


class Period(StrEnum):
    """What ``?period=`` names in place of dates (calendar_app/_period_nav.html)."""

    MONTH = "month"  # the days every page opens on (opening_last_day), asked for on purpose
    UPCOMING = "upcoming"  # every day from today on, with no last one


def map_home_area(location_ids) -> list | None:
    """The corners of the area in settings.MAP_HOME_AREAS that holds every chosen place, if one does.

    A place counts by its own point; one without coordinates says nothing. No place, a place outside
    every area, or places in two areas -- the map fits its events instead.
    """
    points = [
        (float(loc.lat), float(loc.lng))
        for loc in deepest_chosen(location_ids)
        if loc.lat is not None and loc.lng is not None
    ]
    if not points:
        return None
    for (south, west), (north, east) in settings.MAP_HOME_AREAS.values():
        if all(south <= lat <= north and west <= lng <= east for lat, lng in points):
            return [[south, west], [north, east]]
    return None


def month_picker_choices() -> dict:
    """The words and years the period row above the calendar, the list and the map is built from."""
    return {
        "calendar_months": [(number, str(name)) for number, name in MONTHS.items()],
        "calendar_years": calendar_year_choices(),
        "calendar_date_words": calendar_date_words(),
        "calendar_week": {"first_day": settings.CALENDAR_FIRST_WEEKDAY, "weekend": list(settings.CALENDAR_WEEKEND)},
    }


def _filter_panel_context(request) -> dict:
    """What the filter panel of the calendar, the list and the map shows: its choices and the period picker."""
    return {
        "event_types_json": _event_types_for_locale(),
        "categories_json": _categories_for_locale(),
        "disciplines_json": _disciplines_for_locale(),
        "organizers_json": organizers.choices(),
        "only_favorite": _only_favorite_requested(request),
        **month_picker_choices(),
    }


def calendar_date_words() -> dict:
    """Month and weekday names the calendar script writes dates with, in the reader's language.

    FullCalendar leans on the browser's Intl for these, and browsers do not agree on Kazakh: some
    write "2026 M10 1 THU" for a day heading. Django's own catalogues do, so the script borrows
    them -- months in the form a date takes (the Russian genitive), weekdays from Monday.

    Inside a date Russian and Kazakh write both in lower case, while the catalogues give the
    weekdays, and Kazakh the months too, capitalised as they stand alone.
    English keeps its capitals.
    """
    from django.utils.formats import date_format

    monday = datetime.date(2001, 1, 1)
    months = [date_format(datetime.date(2001, month, 1), "E") for month in range(1, 13)]
    weekdays = [date_format(monday + datetime.timedelta(days=day), "l") for day in range(7)]
    weekday_short = [date_format(monday + datetime.timedelta(days=day), "D") for day in range(7)]
    if not (get_language() or "").startswith("en"):
        months = [month.lower() for month in months]
        weekdays = [weekday.lower() for weekday in weekdays]
    return {
        "months": months,
        "weekdays": weekdays,
        "weekday_short": weekday_short,
        "year_first": (get_language() or "").startswith("kk"),
    }


@functools.lru_cache(maxsize=8)
def _months_in(language: str) -> tuple[str, ...]:
    """``calendar_date_words``' months for ``language``, the language active when it is asked."""
    return tuple(calendar_date_words()["months"])


def date_range_words(start, end=None) -> str:
    """An event's days in the words the period line names them in (the interface skill, rule 12):
    "24 October 2026", "24-25 October 2026", "30 September - 2 October 2026", and both years when
    the days cross into a new one -- the month in its Russian case, the year first in Kazakh, an en
    dash between. The period line builds the same words in the browser (``label()`` in
    ``_period_nav.html``): a change to one belongs in the other.
    """
    language = get_language() or ""
    months = _months_in(language)

    def with_year(text, year):
        return f"{year} {text}" if language.startswith("kk") else f"{text} {year}"

    def day(d):
        return f"{d.day} {months[d.month - 1]}"

    if not end or end <= start:
        return with_year(day(start), start.year)
    if end.year != start.year:
        return f"{with_year(day(start), start.year)} \u2013 {with_year(day(end), end.year)}"
    if end.month == start.month:
        return with_year(f"{start.day}\u2013{day(end)}", start.year)
    return with_year(f"{day(start)} \u2013 {day(end)}", start.year)


def weekday_words(start, end=None) -> str:
    """The weekdays an event's first and last days fall on: "Saturday", "Saturday - Sunday"."""
    names = calendar_date_words()["weekdays"]
    first = names[start.weekday()]
    return f"{first} \u2013 {names[end.weekday()]}" if end and end > start else first


def day_words(day) -> str:
    """A day of an event in the words of its dates, without the year: "13 December", as ``date_range_words`` says it."""
    return f"{day.day} {_months_in(get_language() or '')[day.month - 1]}"


def day_groups(rows) -> list[dict]:
    """A list page's rows under their first day, for the list of days a phone shows (issue #330).

    Each day is headed as the calendar heads it ("22 October, Thursday"), from the same catalogue
    words, and as an event's "Share" names its day (calendar_app.share); a race over several days
    stands once, on its first day, with the day it ends.
    """
    words = calendar_date_words()

    def label(day):
        return day_label(day, words)

    groups: list[dict] = []
    # Top events come first in the list (and first among its rows); they go under a heading of
    # their own, each with its dates, before the days -- the same divider the table draws.
    top = [comp for comp in rows if comp.is_top]
    if top:
        groups.append({"date": None, "label": _("Top events"), "top": True, "rows": []})
        for comp in top:
            when = label(comp.date_start)
            if comp.date_end and comp.date_end > comp.date_start:
                when = f"{when} \u2013 {label(comp.date_end)}"
            groups[-1]["rows"].append({"comp": comp, "until": "", "when": when})
    for comp in rows:
        if comp.is_top:
            continue
        day = comp.date_start
        if not groups or groups[-1]["date"] != day:
            groups.append({"date": day, "label": day_heading(day, words), "rows": []})
        until = label(comp.date_end) if comp.date_end and comp.date_end > day else ""
        groups[-1]["rows"].append({"comp": comp, "until": until})
    return groups


class RemembersCalendarViewMixin:
    """Keeps the view a reader opened as the one to come back to (calendar_app.last_view)."""

    calendar_view = last_view.VIEWS[0]

    def render_to_response(self, context, **kwargs):
        return last_view.remember(super().render_to_response(context, **kwargs), self.calendar_view)


class CalendarView(RemembersCalendarViewMixin, ListingIndexMixin, DefaultFilterRedirectMixin, TemplateView):
    template_name = "calendar_app/calendar.html"
    calendar_view = "calendar"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        self.index_context(context)
        context["upcoming"] = upcoming_competitions(self.request.user)
        # Links to the filtered lists worth being pages of their own, so a crawler (and a reader
        # scanning for their own city) can reach them without building a filter first.
        regions, places, kinds = landing_filters(limit_places=24, limit_kinds=12, limit_regions=12)
        context["landing_regions"] = regions
        context["landing_places"] = places
        context["landing_kinds"] = kinds
        context.update(_filter_panel_context(self.request))
        return context


class LocationsDataView(View):
    """The location tree the filter cascade is built from, as its own cacheable response.

    It used to be inlined into every calendar page: a megabyte of JSON on the two addresses that
    are loaded and crawled most. Served separately it is fetched once and then answered from the
    browser cache, and the page itself becomes small enough to read.
    """

    #: Ten minutes. The tree changes when a venue is approved, and a filter list that is a few
    #: minutes behind costs nothing; a fresh copy on every page load costs a megabyte.
    MAX_AGE = 600

    #: The same query and the same megabyte of JSON for everyone, so it is built once per worker
    #: rather than once per visitor. Half the browser's lifetime, so nobody holds a copy older
    #: than MAX_AGE by much.
    SERVER_CACHE_SECONDS = 300
    CACHE_KEY = "calendar:locations-tree"

    def get(self, request):
        payload = cache.get(self.CACHE_KEY)
        if payload is None:
            payload = json.dumps(_get_locations_data(), cls=DjangoJSONEncoder)
            cache.set(self.CACHE_KEY, payload, self.SERVER_CACHE_SECONDS)
        response = HttpResponse(payload, content_type="application/json")
        response["Cache-Control"] = f"public, max-age={self.MAX_AGE}"
        return response


class PlacesScriptView(View):
    """The same tree as a script, for the forms that choose a place (``locations/_form_places.html``): loaded before
    theirs, so nothing on the page waits for it. Its address names the tree (``public_places_version``), so a browser
    keeps it until the tree changes, and a place added a moment ago is in the next form."""

    def get(self, request):
        version = public_places_version()
        key = f"calendar:places-script:{version}"
        payload = cache.get(key)
        if payload is None:
            payload = f"window.sitePlaces = {json.dumps(_get_locations_data(), cls=DjangoJSONEncoder)};"
            cache.set(key, payload, LocationsDataView.SERVER_CACHE_SECONDS)
        response = HttpResponse(payload, content_type="text/javascript")
        asked = request.GET.get("v") == version  # another tree's address is never answered for good with this one
        response["Cache-Control"] = "public, max-age=31536000, immutable" if asked else "no-cache"
        return response


class CalendarEventsAPIView(View):
    def get(self, request):
        qs = listed_events(request.user).prefetch_related("event_types").prefetch_related("disciplines__category")
        # The grid sends ISO datetimes; a value that is not a date is dropped, as the list's filters drop it.
        start = _parse_date((request.GET.get("start") or "")[:10], None)
        end = _parse_date((request.GET.get("end") or "")[:10], None)
        if start and end:
            # Include multi-day events that overlap the visible range:
            # event starts before range end AND (has no end date but starts in range,
            # OR has end date that reaches into the range)
            qs = qs.filter(
                Q(date_start__lt=end) & (Q(date_end__gte=start) | Q(date_end__isnull=True, date_start__gte=start))
            )
        elif start:
            qs = qs.filter(Q(date_end__gte=start) | Q(date_end__isnull=True, date_start__gte=start))
        elif end:
            qs = qs.filter(date_start__lt=end)
        qs = _apply_id_filters(
            qs,
            request.GET.getlist("event_type"),
            request.GET.getlist("discipline"),
            request.GET.getlist("direction"),
        )
        location_ids = _parse_int_ids(request.GET.getlist("location"))
        if location_ids:
            qs = qs.filter(location_id__in=_location_descendant_pks(location_ids))
        qs = _apply_organizer_filter(qs, request.GET.getlist("organizer"))
        qs = _apply_favorite_filter(qs, request)

        # Evaluate once (with its select_related/prefetch) and reuse the rows for the favorite
        # lookup, so the events query is not re-run as an IN subquery just to flag favorites.
        competitions = list(qs)
        favorited_ids = _favorited_ids(request, competitions)
        events = [
            {
                "id": comp.pk,
                "title": comp.title,
                "start": comp.date_start.isoformat(),
                "end": comp.get_calendar_end(),
                "url": comp.get_absolute_url(),
                "extendedProps": {
                    "event_type": comp.event_type_label,
                    "discipline": comp.disciplines_label,
                    "favorite": comp.pk in favorited_ids,
                    # The grid puts a top event first in its day (eventOrder in calendar.html).
                    "top": comp.is_top,
                },
            }
            for comp in competitions
        ]
        return JsonResponse(events, safe=False)


class CompetitionListView(RemembersCalendarViewMixin, ListingIndexMixin, DefaultFilterRedirectMixin, TemplateView):
    template_name = "calendar_app/list.html"
    calendar_view = "calendar_list"
    is_list = True

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(_filter_panel_context(self.request))
        form = CompetitionFilterForm(self.request.GET or None)
        today = timezone.localdate()
        date_from = today
        # A filter counts only when it names something. "?location=" -- a cleared select, a stale
        # link -- carries a value that is no id at all, and reading it as a filter both empties the
        # page and drops the date window from it.
        chosen = {
            name: _parse_int_ids(self.request.GET.getlist(name))
            for name in ("location", "discipline", "discipline_category", "event_type", "organizer")
        }
        # The unfiltered list is a "what is on soon" page: the rest of this month -- and the next near its end -- the
        # period the calendar and the map open on too (issue #330). A list filtered down to one city or one
        # discipline is a page about that city -- and two rows of it is not a page about anything,
        # so the whole season ahead stands. An explicit date_to from the reader still wins over both.
        faceted = any(chosen.values())
        period = self.request.GET.get("period")
        # "All upcoming" has no last day, filtered or not.
        upcoming = period == Period.UPCOMING
        date_to = None if upcoming or (faceted and period != Period.MONTH) else opening_last_day(today)
        # A list about organizers is all their events, past and to come (issue #336), unless a period is asked.
        span = None if period else _organizers_days(self.request.user, chosen["organizer"])
        if span:
            date_from, date_to = span

        is_manager = roles.at_least(self.request.user, roles.MANAGE_ALL_EVENTS)
        qs = (
            listed_events(self.request.user)
            .select_related("location")
            .prefetch_related("event_types")
            .prefetch_related("disciplines__category")
            .prefetch_related("registration_categories")
        )

        if form.is_valid():
            if form.cleaned_data.get("date_from"):
                date_from = form.cleaned_data["date_from"]
            if form.cleaned_data.get("date_to"):
                date_to = form.cleaned_data["date_to"]
        date_to = last_day(date_from, date_to)

        qs = _apply_id_filters(
            qs,
            self.request.GET.getlist("event_type"),
            self.request.GET.getlist("discipline"),
            self.request.GET.getlist("discipline_category"),
        )
        if chosen["location"]:
            qs = qs.filter(location_id__in=_location_descendant_pks(chosen["location"]))
        qs = _apply_organizer_filter(qs, chosen["organizer"])
        qs = _apply_favorite_filter(qs, self.request)

        # Top events first, then the rest by date; the page draws a divider between the two. The id
        # settles a day's events: without it the database may order them anew for every page, and
        # one event shows on two pages while another on none.
        qs = overlapping(qs, date_from, date_to).order_by(*LISTING_ORDER)
        paginator = Paginator(qs, LIST_PAGE_SIZE)
        page = paginator.get_page(self.request.GET.get("page", 1))
        attach_places(page)
        context["competitions"] = page
        context["top_count"] = sum(1 for comp in page if comp.is_top)
        # The same rows by day, for a phone: a table of ten columns does not read on one.
        context["days"] = day_groups(page)
        # Pass the evaluated page rows (not the sliced queryset) so the star lookup reuses them
        # instead of re-running the paginated query as an IN subquery.
        context["favorited_ids"] = _favorited_ids(self.request, list(page))
        # Registration run on this site has no URL field for the row to show, so the row asks the
        # event; the entries that fill a limit are counted once for them all.
        taking = [comp for comp in page if comp.registration_enabled]
        taken = taken_places(taking)
        context["registration_open_ids"] = {
            comp.pk for comp in taking if comp.is_registration_open(taken=taken[comp.pk])
        }
        context["date_from"] = date_from
        context["date_to"] = date_to
        context["upcoming"] = upcoming
        context["is_manager"] = is_manager
        # A filtered list is a page about a city or a discipline; say so, instead of leaving every
        # combination sharing one title and one site-wide description.
        meta_title, heading, meta_description = describe_filters(
            locations={loc.pk for loc in deepest_chosen(_parse_int_ids(self.request.GET.getlist("location")))},
            disciplines=_parse_int_ids(self.request.GET.getlist("discipline")),
            directions=chosen["discipline_category"],
            event_types=_parse_int_ids(self.request.GET.getlist("event_type")),
            count=page.paginator.count,
            competitions=qs,
            date_from=date_from,
            date_to=date_to,
        )
        if meta_title:
            context["meta_title"] = meta_title
            context["list_heading"] = heading
            context["meta_description"] = meta_description
        self.index_context(context, count=page.paginator.count, page_number=page.number)
        return context


class CalendarMapView(RemembersCalendarViewMixin, ListingIndexMixin, DefaultFilterRedirectMixin, TemplateView):
    template_name = "calendar_app/map.html"
    calendar_view = "calendar_map"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        self.index_context(context)
        context.update(_filter_panel_context(self.request))
        today = timezone.localdate()
        context["date_from"] = _parse_date(self.request.GET.get("date_from"), today)
        upcoming = self.request.GET.get("period") == Period.UPCOMING
        context["date_to"] = _parse_date(self.request.GET.get("date_to"), None if upcoming else opening_last_day(today))
        # As on the list: the chosen organizers' events, every one of them, unless days are asked for.
        asked = any(self.request.GET.get(key) for key in ("period", "date_from", "date_to"))
        span = None if asked else _organizers_days(self.request.user, self.request.GET.getlist("organizer"))
        if span:
            context["date_from"], context["date_to"] = span
        context["date_to"] = last_day(context["date_from"], context["date_to"])
        context["map_home_area"] = map_home_area(_parse_int_ids(self.request.GET.getlist("location")))
        context["map_default_view"] = settings.MAP_DEFAULT_VIEW
        return context


class CalendarMapAPIView(View):
    """Locations that have competitions matching the filters.

    Filters: date range + event type + direction/discipline (no location filter -
    the map itself is the location view). A competition attached to a hidden "other
    location" venue (or any venue without coordinates) is shown at the nearest ancestor
    with coordinates (city -> region -> country), labelled with that ancestor's name, so
    the city appears rather than an "other location" pin (issue #113). Each marker
    carries its matching competitions so the popup can link to them.

    A competition at a place drawn at an ancestor's marker names that place in ``place``, and the
    marker lists them by place: its own first (``place`` null), then the catch-all's, then each other
    place's by its id -- top events first within each.
    """

    def get(self, request):
        qs = listed_events(request.user).filter(location__isnull=False, location__is_deleted=False)
        qs = qs.select_related("location")
        qs = overlapping(
            qs, _parse_date(request.GET.get("date_from"), None), _parse_date(request.GET.get("date_to"), None)
        )
        qs = _apply_id_filters(
            qs,
            request.GET.getlist("event_type"),
            request.GET.getlist("discipline"),
            request.GET.getlist("direction"),
        )
        qs = _apply_organizer_filter(qs, request.GET.getlist("organizer"))
        qs = _apply_favorite_filter(qs, request)

        by_path = {loc.path: loc for loc in Location.objects.filter(is_deleted=False)}
        catch_alls = catch_all_pks()
        groups: dict = {}
        order: dict = {}
        # Top events first at each place, as everywhere else events are listed.
        for comp in qs.order_by(*LISTING_ORDER):
            base = by_path.get(comp.location.path, comp.location)
            display = map_display_node(base, by_path)
            if display is None:
                continue  # nothing in the ancestry has coordinates - cannot place it
            group = groups.get(display.pk)
            if group is None:
                group = groups[display.pk] = {
                    "location_id": display.pk,
                    "name": display.name,
                    "lat": float(display.lat),
                    "lng": float(display.lng),
                    "competitions": [],
                }
            group["competitions"].append(
                {
                    "id": comp.id,
                    "title": comp.title,
                    "url": comp.get_absolute_url(),
                    "date_start": comp.date_start.isoformat(),
                    "date_end": comp.date_end.isoformat() if comp.date_end else None,
                    "when": date_range_words(comp.date_start, comp.date_end),
                    "place": None if base.pk == display.pk else listed_under_label(base, display, by_path),
                }
            )
            order[comp.id] = (0,) if base.pk == display.pk else (1, *listed_under_order(base, catch_alls))
        for group in groups.values():
            # A stable sort: within one place the events keep the listing order.
            group["competitions"].sort(key=lambda c: order[c["id"]])
        return JsonResponse(list(groups.values()), safe=False)


def _preview_image_tags(request, competition) -> dict:
    """What a chat should show for this event, if it brought a picture of its own.

    An empty dict when it did not: the page then falls back to the site mark, which is what every
    event showed before. The size travels with the URL so a messenger can lay the card out without
    downloading the file.
    """
    image = competition.preview_image
    if not image:
        return {}
    try:
        width, height = image.width, image.height
    except (OSError, ValueError):
        # The row points at a file that is no longer on disk; the site mark is a better answer
        # than a broken picture.
        return {}
    return {
        "og_image": request.build_absolute_uri(image.url),
        "og_image_width": width,
        "og_image_height": height,
    }


def _link_preview_tags(request, competition) -> dict:
    """What a search engine and a chat read in the head of a page about this event."""
    return {
        # What a search engine reads: the event's own name and a sentence about it, instead of
        # the one site-wide line every page used to carry. A chat reads og_description below.
        "meta_title": competition.title,
        "meta_description": competition.search_summary(),
        # What a chat shows under the title: the organizer's own line in the page's language
        # when they wrote one (the meeting time and place, which the summary cannot know), else
        # the summary above, in that same language. The language's own column, not the
        # translated field: its fallback put a Russian line into a Kazakh chat, where the form
        # promises the date and the place.
        # An event held in virtual rides builds the line from their start when shown (issue #614).
        "og_description": competition.link_line(get_language()),
        "og_type": "article",
        # The picture a chat shows for this event. Absolute, because the messenger fetching it
        # has nothing to resolve a relative path against.
        **_preview_image_tags(request, competition),
    }


def _share_url(request, competition, *, is_public: bool, invite_url: str | None) -> str | None:
    """What an event page's share button hands out (issue #327), or None for no button.

    The page's own address when anybody can open it. For an invite-only event, its invitation link
    -- ``invite_url`` is only there for the people who may edit it, who could as well make it public.
    A hidden or not-yet-approved event, or an invitee, gets no button: the link would open for nobody
    it was sent to.
    """
    if is_public:
        return request.build_absolute_uri(competition.get_absolute_url())
    if competition.invite_only and competition.status == Competition.Status.APPROVED and not competition.is_hidden:
        return invite_url
    return None


def _moderation_history(competition) -> list[dict]:
    """The event's way through review, oldest first, as admins see it at the foot of its page (#741).

    Only what was recorded: an old event's steps may start late or miss a resubmission (see
    CompetitionStatusChange). The e-mail stands beside the name: two accounts may carry one name.
    """
    history = []
    for step in competition.status_changes.select_related("changed_by"):
        who = step.changed_by
        name = None
        if who is not None:
            full = who.get_full_name()
            name = f"{full} ({who.email})" if full and who.email else (full or who.email or who.username)
        history.append({"at": step.changed_at, "label": step.label, "by": name, "reason": step.reason})
    return history


class CompetitionDetailView(View):
    def get(self, request, pk):
        competition = get_object_or_404(
            # its schedule's rows and their venues read once, for every place that builds them: its start on the
            # first screen, its schedule, the line under its link (the maintainer, 2026-12-09)
            Competition.objects.select_related("submitted_by").prefetch_related(
                "disciplines__category", "schedule__location"
            ),
            pk=pk,
        )
        if not can_open(request.user, competition):
            raise Http404
        is_manager = manages(request.user, competition)
        can_moderate = moderates(request.user, competition)
        # upload_token is a secret credential: only show it to the submitter or to users
        # who can manage this specific competition (superuser, admin+, or the organizer
        # who submitted it). Removed the broad rank >= ORGANIZER check that exposed
        # tokens of other organizers' competitions.
        can_edit = can_manage_or_own(request.user, competition)
        no_start = competition.start_moment() is None  # its rows read once for both marks
        own_entry, own_entry_counts, registers_others = None, False, False
        closed_reason = "" if competition.is_registration_open() else registering.closed_reason(competition)
        if request.user.is_authenticated:
            # Of several entries the best one speaks: one that counts, else one still waiting, else one turned down.
            own_entry = max(
                competition.registrations.filter(user=request.user),
                key=lambda entry: (counts(entry, competition), not entry.is_rejected),
                default=None,
            )
            own_entry_counts = own_entry is not None and counts(own_entry, competition)
            # Registered oneself, one may still register the members one manages (issue #315) and the
            # people without an account one added (issue #438), on the page for several, which a relay
            # does not have; and anybody at all where the event takes anyone's data.
            registers_others = (
                own_entry is not None
                and not competition.relay_enabled
                and (
                    registering.is_free(competition)
                    or bool(managing.member_ids(request.user))
                    or virtual_members.of(request.user).exists()
                )
            )

        comments = competition.comments.select_related("author")
        can_comment = roles.at_least(request.user, roles.COMMENT)
        is_public = competition.is_public
        # Only admins+ act on reports (dismiss / edit / delete); show them the open reports so they
        # know what was flagged. Organizers who merely own the event are not report moderators here.
        open_reports = (
            list(competition.reports.filter(resolved=False).select_related("reported_by"))
            if roles.at_least(request.user, roles.MANAGE_ALL_EVENTS)
            else []
        )
        ctx: dict = {
            "competition": competition,
            # Each section of the event's protocols that holds any, under its own heading (issue #452); none on a
            # page whose reader may not open them -- a hidden event's, which its managers still see.
            "protocol_sections": (
                protocol_sections.shown(competition) if shows_protocols(request.user, competition) else []
            ),
            # Photo and video coverage, in the order its author arranged it. Shown to everyone who
            # can see the event at all -- the links are public pages, not a manager's business.
            "materials": competition.materials.all(),
            # the ride its "Go to the virtual ride" opens: a closed event's own one may be cancelled or untimed while
            # it holds a race (schedule.page_ride)
            "page_ride": schedule.page_ride(competition) if competition.virtual_ride else None,
            # the voice room of its virtual race, beside the button that opens the race (trainer.discord)
            "discord_room_url": (room := discord.room_of(competition) if competition.virtual_ride else ""),
            # a closed event's room is open to everyone on the club's server all the same: who edits it is told so
            # (specs/716-invite-only-virtual-rides, FR-007)
            "discord_room_public": bool(room) and can_edit and (competition.invite_only or competition.is_hidden),
            "show_upload_token": can_edit,
            # what the race still lacks to count in the participants' rating (the maintainer, 2026-12-26)
            "rating_needs": (needed := rating_needs(competition) if can_edit else None),
            "rating_lacks": needed is not None and False in needed.values(),
            "fpg_config": (fpg_config := fpg.may_download(request.user, competition) and fpg.offered(competition)),
            # a virtual race's config reads its data from the site, another event's from the referee's disk
            "fpg_reads_site": fpg_config and fpg.races(competition).exists(),
            "fpg_minimal_lap": fpg.MINIMAL_LAP_S,
            "is_manager": is_manager,
            # The author (any role) may edit/delete/resubmit their own submission (#200); Hide and
            # the upload token stay manager-only via is_manager.
            "can_edit": can_edit,
            # once it is over, its author below an admin keeps it: its riders' protocols and photos (specs/716)
            "can_delete": can_edit and can_delete(request.user, competition),
            # an event without a start stands out to whoever may edit it, until it is over (issue #614, FR-019)
            "no_start": no_start,
            "editors_see_no_start": can_edit and not competition.is_over and no_start,
            # "Repeat" under the title, in place of Clone (issue #613): whoever may edit the event, and every member
            # on a public event others may repeat (calendar_app.repeat)
            "can_repeat": repeat.may_repeat(request.user, competition),
            "closed_reason": closed_reason,
            "own_entry": own_entry,
            "own_entry_counts": own_entry_counts,
            "registers_others": registers_others,
            "site_base_url": request.build_absolute_uri("/").rstrip("/"),
            "comments": comments,
            "can_comment": can_comment,
            "comment_form": AddCompetitionCommentForm() if can_comment else None,
            "user_can_delete_comment": is_manager,
            "is_favorited": request.user.is_authenticated
            and CompetitionFavorite.objects.filter(user=request.user, competition=competition).exists(),
            # How many members have the event in favorites, shown under the star a member gets.
            "favorites_count": competition.favorited_by.count()
            if request.user.is_authenticated and competition.status == Competition.Status.APPROVED
            else None,
            # Approve/reject is offered only to moderators (organizer+) and only while pending.
            "can_moderate": can_moderate and competition.status == Competition.Status.PENDING_APPROVAL,
            "change": changes.shown_to(request.user, competition),
            "reviews_change": can_moderate,
            "reject_form": RejectCompetitionForm(),
            **reports.box(request.user, competition),
            "open_reports": open_reports,
            "can_dismiss_reports": bool(open_reports),
            "moderation_history": (
                _moderation_history(competition) if roles.at_least(request.user, roles.MANAGE_ALL_EVENTS) else None
            ),
            **_link_preview_tags(request, competition),
            "structured_data": sports_event(competition, f"{request.scheme}://{request.get_host()}"),
        }
        # Resolve the map pin: a venue with its own coordinates, else the nearest visible ancestor
        # (city -> region -> country). The hidden "other location" placeholder carries no coordinates,
        # so map_display_node resolves it up to the real place instead of showing nothing.
        loc = competition.location
        display = None
        if loc is not None:
            by_path = {node.path: node for node in [*loc.get_ancestors(), loc]}
            display = map_display_node(loc, by_path)
        # Links to the outside map services are a different question from the pin: they are meant to
        # be forwarded and driven to, so they are offered only for a venue's own point, never for a
        # city resolved from a venue that has none (locations.maps.start_point).
        # The name only becomes a caption on the pin, so it is the place's own name -- the full
        # country-region-city path would read as a wall of text over a single point.
        ctx["map_links"] = map_links(loc, (loc.name if loc is not None else "") or competition.title)
        # The route file's track, drawn on the map with the start; a city's point is no start, so the
        # map then opens on the track alone.
        ctx["route_track"] = route_track(competition)
        from tracking.views import riders_map  # the riders' layer of timing by tracks (issue #447)

        ctx["tracking_riders"] = riders_map(request, competition)
        ctx["route_start_is_exact"] = start_point(loc) is not None
        if display is not None:
            lat = float(display.lat)
            lng = float(display.lng)
            ctx["location_lat"] = f"{lat:.6f}"
            ctx["location_lng"] = f"{lng:.6f}"
            lat_dir = _("N") if lat >= 0 else _("S")
            lng_dir = _("E") if lng >= 0 else _("W")
            ctx["location_lat_display"] = f"{abs(lat):.6f}\u00b0 {lat_dir}"
            ctx["location_lng_display"] = f"{abs(lng):.6f}\u00b0 {lng_dir}"
        if competition.invite_only and is_manager:
            ctx["invite_url"] = request.build_absolute_uri(
                reverse("competition_invite", args=[competition.pk, competition.invite_key])
            )
        ctx["share_url"] = _share_url(request, competition, is_public=is_public, invite_url=ctx.get("invite_url"))
        if ctx["share_url"]:
            # what "Share" hands a chat: the day, the place, the title and that link (issue #613)
            ctx["share_text"] = chat_text(competition, ctx["share_url"])
        response = render(request, "calendar_app/detail.html", ctx)
        if competition.invite_only:
            # Only people let in ever reach this page, but say it plainly in case a crawler does.
            response["X-Robots-Tag"] = "noindex"
        return response


# What the event form writes into an event as it stands, beside its place, people and review state.
_TEXT_FIELDS = (
    "title_kk",
    "title_en",
    "description_ru",
    "description_kk",
    "description_en",
    "preview_text_ru",
    "preview_text_kk",
    "preview_text_en",
    "url_announcement",
    "url_registration",
    "url_route",
    "url_regulations",
    "url_results",
)
_UPLOADS = event_files.UPLOADS


def _fill_from_form(comp, form) -> None:
    """Copy the event form's ``cleaned_data`` into ``comp``; an upload left empty keeps its file, one taken away
    drops it. A text the form shows fixed -- the line under the link an event held in virtual rides builds from
    them (issue #614) -- is never stored as the event's own."""
    cd = form.cleaned_data
    comp.title_ru = cd["title_ru"]
    for name in _TEXT_FIELDS:
        if not form.fields[name].disabled:
            setattr(comp, name, cd.get(name, ""))
    comp.date_start = cd["date_start"]
    comp.date_end = cd.get("date_end")
    for name in _UPLOADS:
        if cd.get(name):
            setattr(comp, name, cd[name])
        elif cd.get(name) is False:  # its kept file taken away on the page (forms.RemovableFileInput)
            setattr(comp, name, "")


def _competition_or_403(request, pk, may=can_manage_or_own) -> Competition:
    """The event ``pk`` unless deleted, when ``may`` lets the requester act on it; a 404 or a 403 else."""
    competition = get_object_or_404(Competition, pk=pk, is_deleted=False)
    if not may(request.user, competition):
        raise refusal(request.user, competition)
    return competition


def _validate_deadline(reg_form, date_start, date_end):
    """Add error to reg_form if registration_deadline exceeds the competition end date."""
    deadline = reg_form.cleaned_data.get("registration_deadline")
    if not deadline:
        return True
    max_date = date_end if date_end else date_start
    # The wall-clock typed, so its day is the day at the event's place.
    if deadline.date() > max_date:
        message = (
            _("Registration deadline cannot be later than the competition date end.")
            if date_end
            else _("Registration deadline cannot be later than the competition date start.")
        )
        reg_form.add_error("registration_deadline", message)
        return False
    return True


def _apply_registration_settings(comp, reg_form, is_organizer_plus):
    if not is_organizer_plus:  # not theirs to set: an edit leaves what an organizer set as it is
        return
    cd = reg_form.cleaned_data
    reg_enabled = cd.get("registration_enabled", False)
    comp.registration_enabled = reg_enabled
    if not comp.registration_mode_locked:
        comp.registration_mode = cd.get("registration_mode") or Competition.RegistrationMode.SELF_ONLY
    comp.birth_date_mode = cd.get("birth_date_mode") or Competition.BirthDateMode.YEAR
    comp.require_approval = cd.get("require_approval", False)
    comp.require_payment = cd.get("require_payment", False)
    effective_mode = comp.registration_mode if comp.registration_mode_locked else cd.get("registration_mode")
    self_only = effective_mode == Competition.RegistrationMode.SELF_ONLY
    comp.allow_multiple_registrations = False if self_only else cd.get("allow_multiple_registrations", False)
    deadline = cd.get("registration_deadline")
    # The wall-clock typed, at the event's place (issue #344): the location has to be set first.
    comp.registration_deadline = deadline.replace(tzinfo=comp.timezone) if deadline else None
    comp.max_participants = cd.get("max_participants")
    comp.show_unapproved_in_list = cd.get("show_unapproved_in_list", False) if comp.require_approval else False
    comp.show_unpaid_in_list = cd.get("show_unpaid_in_list", False) if comp.require_payment else False
    comp.show_approval_status_col = cd.get("show_approval_status_col", False) if comp.require_approval else False
    comp.show_payment_status_col = cd.get("show_payment_status_col", False) if comp.require_payment else False
    comp.additional_info_mode = cd.get("additional_info_mode") or Competition.AdditionalInfoMode.FREE
    comp.show_additional_info_in_list = cd.get("show_additional_info_in_list", True)
    comp.additional_info_required = cd.get("additional_info_required", False)
    comp.additional_info_label = (cd.get("additional_info_label") or "").strip()
    comp.relay_enabled = cd.get("relay_enabled", False)
    comp.relay_max_members = cd.get("relay_max_members") or RELAY_MAX_MEMBERS_DEFAULT
    if reg_enabled and not comp.registration_mode_locked:
        comp.registration_mode_locked = True


def _rows_and_races(comp) -> tuple[list[dict], int]:
    """What an edit may change of what gives an event held in virtual rides its days: its own rows, and how many
    categories its race has -- in one whose categories start apart, one more or fewer moves its last start (#614)."""
    from registrations.models import RegistrationCategory

    return repeat.own_rows(comp), RegistrationCategory.objects.filter(competition=comp, is_deleted=False).count()


def _save_categories(comp, reg_form, is_organizer_plus):
    if not is_organizer_plus:  # categories are part of registration config -> organizer-only (#200)
        return
    from registrations.models import RegistrationCategory

    cats = reg_form.get_categories()
    for cat_data in cats:
        cat_id = cat_data.get("id")
        is_del = cat_data.get("is_deleted", False)
        # The form refused any bound its mode cannot read, on every row but those being deleted
        # (RegistrationSettingsForm.clean); a deleted row's bounds are not read at all.
        by_date = comp.birth_date_mode == Competition.BirthDateMode.DATE
        keep = not is_del
        birth_from = (
            birth_bound(cat_data["birth_from"], by_date, last=False) if keep and cat_data.get("birth_from") else None
        )
        birth_to = birth_bound(cat_data["birth_to"], by_date, last=True) if keep and cat_data.get("birth_to") else None

        if cat_id and str(cat_id).isdecimal():
            try:
                cat = RegistrationCategory.objects.get(pk=cat_id, competition=comp)
                if is_del:
                    cat.is_deleted = True
                    cat.save(update_fields=["is_deleted"])
                    continue
                cat.name = cat_data.get("name", cat.name).strip()
                cat.male = cat_data.get("male", True)
                cat.female = cat_data.get("female", True)
                cat.birth_from = birth_from
                cat.birth_to = birth_to
                cat.laps = cat_data.get("laps") or None
                cat.bib_from = cat_data.get("bib_from") or None
                cat.bib_to = cat_data.get("bib_to") or None
                cat.max_participants = cat_data.get("max_participants") or None
                cat.save()
            except RegistrationCategory.DoesNotExist:
                pass
        else:
            if is_del:
                continue
            name = cat_data.get("name", "").strip()
            if not name:
                continue
            RegistrationCategory.objects.create(
                competition=comp,
                name=name,
                male=cat_data.get("male", True),
                female=cat_data.get("female", True),
                birth_from=birth_from,
                birth_to=birth_to,
                laps=cat_data.get("laps") or None,
                bib_from=cat_data.get("bib_from") or None,
                bib_to=cat_data.get("bib_to") or None,
                max_participants=cat_data.get("max_participants") or None,
            )


# The prefix the coverage-links formset posts under. The edit template reads it back off the formset
# rather than repeating it, so the two cannot drift apart.
MATERIALS_PREFIX = "materials"


def _material_formset(request, comp):
    """The coverage-links formset for this request, bound only if the request actually carried one.

    An edit that never mentions the links -- no management form anywhere in the post -- is not an
    edit of the links, and leaving them alone beats failing the whole save over data the caller
    never sent. The two helpers below read an unbound formset as exactly that: nothing to say.
    """
    posted = request.method == "POST" and f"{MATERIALS_PREFIX}-TOTAL_FORMS" in request.POST
    return CompetitionMaterialFormSet(
        request.POST if posted else None, request.FILES if posted else None, instance=comp, prefix=MATERIALS_PREFIX
    )


def _materials_are_valid(formset) -> bool:
    return not formset.is_bound or formset.is_valid()


def _uploads_found(form, missing: str | None) -> bool:
    """A file uploaded as it was picked and named by the save must be there: else the save says so (uploads). Asked
    before the rest: sent back with another mistake alone, the page no longer names the file, and the next save goes
    without it."""
    if missing:
        form.add_error(None, missing)
    return missing is None


def _within_files_cap(form, user, comp, formset) -> bool:
    """A participant's caps -- the event's files, the day's uploads (calendar_app.files): past one, the form says so."""
    refusal = event_files.participant_refusal(user, comp, form.cleaned_data, formset, event_files.sent_with(form.files))
    if refusal:
        form.add_error(None, refusal)
    return refusal is None


def _save_materials(formset, comp):
    """Store the coverage links, numbering the survivors in the order the page showed them.

    The order is rewritten on every save rather than kept per row, so deleting a link from the
    middle closes the gap instead of leaving one, and a row moved by an edit lands where the editor
    put it. Rows left blank never reach here: Django drops an untouched extra form. A file a row lets go -- the
    row removed, or its file given up for another or for a link -- leaves the disk once the save is committed.
    """
    if not formset.is_bound:
        return
    formset.instance = comp
    formset.save(commit=False)
    storage = CompetitionMaterial._meta.get_field("file").storage
    gone = [removed.file.name for removed in formset.deleted_objects if removed.file]
    for removed in formset.deleted_objects:
        removed.delete()
    position = 0
    for form in formset.forms:
        if form in formset.deleted_forms or not form.cleaned_data:
            continue
        material = form.instance
        material.competition = comp
        material.order = position
        material.save()
        position += 1
        if form.dropped:
            gone.append(form.dropped)
    for name in gone:
        transaction.on_commit(lambda name=name: storage.delete(name))


# The prefix the schedule's rows post under (issue #614); its templates read it back off the formset.
SCHEDULE_PREFIX = "schedule"


def _date_given(value) -> datetime.date | None:
    if isinstance(value, datetime.date):
        return value
    try:
        return datetime.date.fromisoformat(str(value or ""))
    except ValueError:
        return None


def _days_of(form) -> int:
    """How many days the event the form holds lasts, by its dates as posted or filled in; one when they say less, and
    at most as many as a schedule's list of days offers (SCHEDULE_MAX_DAYS)."""
    start, end = _date_given(form["date_start"].value()), _date_given(form["date_end"].value())
    return min((end - start).days + 1, SCHEDULE_MAX_DAYS) if start and end and end > start else 1


def _schedule_rides(comp=None, draft=None) -> list[dict]:
    """The virtual rides' starts the schedule's form shows fixed (issue #614): an event's own rides', or the ride of the
    draft the form was opened from; none for any other."""
    from calendar_app import schedule
    from locations.models import Location, timezone_of
    from trainer.models import GroupRide

    if comp is not None and comp.pk is not None:
        rows = [row for row in comp.schedule_rows() if row.item is None]
    elif draft and draft.get("virtual_ride"):
        venue = Location.objects.filter(pk=draft.get("location") or 0).first()
        rides = list(GroupRide.objects.filter(pk=draft["virtual_ride"]))
        rows = schedule.ride_rows(rides, draft["virtual_ride"], timezone_of(venue))
    else:
        return []
    return [
        {"time": row.time, "day": day_words(row.date), "words": schedule.caption(row), "cancelled": row.cancelled}
        for row in rows
    ]


def _fixed_fields(comp=None, draft=None) -> dict:
    """What an event held in virtual rides shows fixed in its form, taken from its rides (issue #614): its days, the
    line under its link and the picture the site drew for it -- its own, or those of the draft it is made from; none
    for any other event."""
    from calendar_app import schedule

    if comp is not None and comp.pk is not None:
        if not comp.held_in_rides:
            return {}
        fixed = {"date_start": comp.date_start, "date_end": comp.date_end}
        fixed.update({f"preview_text_{code}": comp.link_line(code) for code in ("ru", "kk", "en")})
        if ride_picture.drew(comp):
            fixed["preview_image"] = None
        return fixed
    if not (draft and draft.get("virtual_ride") and draft.get("date_start")):
        return {}
    from locations.models import Location, timezone_of
    from trainer.models import GroupRide

    day = _date_given(draft["date_start"])
    zone = timezone_of(Location.objects.filter(pk=draft.get("location") or 0).first())
    start = GroupRide.objects.filter(pk=draft["virtual_ride"]).values_list("start_at", flat=True).first()
    fixed = {"date_start": day, "date_end": None}
    for code in ("ru", "kk", "en"):
        title = draft.get(f"title_{code}") or draft.get("title_ru") or ""
        fixed[f"preview_text_{code}"] = schedule.line_words(title, start, zone, day, code) if day else ""
    if draft.get("picture"):
        fixed["preview_image"] = None
    return fixed


def _offered_days(user, form, comp=None, draft=None) -> int | None:
    """How many days an event held in a virtual ride still to be ridden offers its own rows, to the day after its
    rides' last (``schedule.own_days_offered``): a draft's ride only when it is the member's own and not cancelled, as
    only such a ride holds the event made from it (``_apply_draft``). None for any other event: its dates."""
    from calendar_app import schedule
    from trainer.models import GroupRide

    if comp is not None and comp.pk is not None:
        return schedule.own_days_offered(comp)
    ride = (draft or {}).get("virtual_ride") or 0
    if ride and GroupRide.objects.filter(pk=ride, host=user, cancelled=False).exists():
        return _days_of(form) + SCHEDULE_HELD_EXTRA_DAYS
    return None


def _schedule_formset(request, comp, form, initial=None, rides=None, draft=None):
    """The event's own schedule rows for this request (issue #614), bound only when the request carried them: a post
    that never mentions the schedule leaves it as it was, as one that never mentions the materials does. A schedule
    with no rows comes with one ready, marked as the start -- but for an event held in virtual rides, whose rides'
    starts (``rides``) stand fixed beside its own rows and are its starts; a copy's with its source's rows, and an
    event's whose rows wait for a moderator with those (``initial``). An event held in a virtual ride still to be
    ridden offers its own rows to the day after its rides' last -- a finish after midnight --, its days then reaching
    it (FR-015; the maintainer, 2026-12-09)."""
    posted = request.method == "POST" and f"{SCHEDULE_PREFIX}-TOTAL_FORMS" in request.POST
    offered = _offered_days(request.user, form, comp, draft)
    formset = CompetitionScheduleFormSet(
        request.POST if posted else None,
        instance=comp if comp is not None else Competition(),
        queryset=None if posted or initial is None else CompetitionScheduleItem.objects.none(),
        prefix=SCHEDULE_PREFIX,
        days=max(_days_of(form), offered or 0),
        user=request.user,
        initial=None if posted else initial,
    )
    formset.rides = rides or []
    formset.held = bool(rides)
    formset.offered_days = offered
    if not posted:
        saved = initial is None and comp is not None and comp.pk is not None and comp.schedule.exists()
        formset.extra = len(initial) if initial else 0 if saved or formset.held else 1
        if initial and len(initial) > formset.max_num:
            # a repeat's rows -- its original's own -- all shown, none cut unseen: the save's own limit asks its
            # organizer which to leave out
            formset.max_num = len(initial)
    return formset


def _schedule_is_valid(formset) -> bool:
    return not formset.is_bound or formset.is_valid()


def _schedule_fits(formset, cd) -> bool:
    """Each row on one of the event's days: dates shortened past a row's day are refused with the row named, rather
    than the row dropped (#614)."""
    if not formset.is_bound:
        return True
    days = max(((cd.get("date_end") or cd["date_start"]) - cd["date_start"]).days + 1, formset.offered_days or 0)
    fits = True
    for row in formset.forms:
        if row in formset.deleted_forms or not row.cleaned_data:
            continue
        if row.cleaned_data["day"] > days:
            row.add_error(
                "day",
                _("The event has no day %(day)s: change this row's day or the event's dates.")
                % {"day": row.cleaned_data["day"]},
            )
            fits = False
    return fits


def _rows_given(formset, comp) -> list[dict] | None:
    """The event's own rows as the form asks for them, in the shape of ``repeat.own_rows``: the row marked as the start
    the one start -- none in an event held in virtual rides, whose rides' starts are its starts (FR-002). None when the
    post never mentioned the schedule."""
    if not formset.is_bound:
        return None
    held = comp.held_in_rides
    return [
        {
            **{name: form.cleaned_data[name] for name in ("day", "time", "lat", "lng")},
            **{name: form.cleaned_data[name] or "" for name in ("text_ru", "text_kk", "text_en")},
            "location": form.cleaned_data["location"].pk if form.cleaned_data["location"] else None,
            "is_start": form.prefix == formset.start_prefix and not held,
        }
        for form in formset.forms
        if form.cleaned_data and form not in formset.deleted_forms
    ]


def _save_schedule_and_change(formset, comp, user, asked: dict | None) -> None:
    """The event's own schedule rows as the form holds them, whatever rows the event has by now -- a change approved
    since the form was opened, a patch --, and what of the edit waits for a moderator (``changes.put_back``)."""
    rows, waited = _rows_given(formset, comp), changes.waiting_rows(comp, user)
    # the ready row is sent though left empty, one taken out of the page is not; an event held in rides is given none
    left = f"{formset.prefix}-0-day" in formset.data or not formset.total_form_count()
    if left and not (rows or waited or formset.initial_form_count()):
        rows = None  # the form says nothing of a schedule written since it was opened
    changes.save_rows(comp, asked, waited if rows is None else rows)
    changes.keep(comp, user, asked)


def _competition_initial(comp) -> dict:
    """The edit form's fields, filled from an existing competition. A repeat fills its form otherwise
    (calendar_app.repeat.form_initial)."""
    held = comp.held_in_rides
    return {
        "title_ru": comp.title_ru or "",
        "title_kk": comp.title_kk or "",
        "title_en": comp.title_en or "",
        "description_ru": comp.description_ru or "",
        "description_kk": comp.description_kk or "",
        "description_en": comp.description_en or "",
        # not the line of an event held in virtual rides, built from its rides and shown fixed (_fixed_fields)
        "preview_text_ru": "" if held else comp.preview_text_ru or "",
        "preview_text_kk": "" if held else comp.preview_text_kk or "",
        "preview_text_en": "" if held else comp.preview_text_en or "",
        "event_types": list(comp.event_types.values_list("pk", flat=True)),
        "disciplines": list(comp.disciplines.values_list("pk", flat=True)),
        "location": comp.location_id,
        "url_announcement": comp.url_announcement,
        "url_registration": comp.url_registration,
        "url_route": comp.url_route,
        "url_regulations": comp.url_regulations,
        "invite_only": comp.invite_only,
        "date_start": comp.date_start,
        "date_end": comp.date_end,
        "url_results": comp.url_results,
    }


def _save_tracking(comp, reg_form) -> None:
    """The form's "Timing by tracks" box made the event's switch (issue #447, R18): a row is made only when it is
    ticked, or changed where one exists."""
    from tracking.models import EventTracking

    on = bool(reg_form.cleaned_data.get("timing_by_tracks"))
    if on or EventTracking.objects.filter(competition=comp).exists():
        EventTracking.objects.update_or_create(competition=comp, defaults={"enabled": on})


def _registration_initial(comp) -> dict:
    """The registration settings of an existing competition, as form initial data."""
    from tracking.models import EventTracking

    return {
        "timing_by_tracks": EventTracking.objects.filter(competition=comp, enabled=True).exists(),
        "registration_enabled": comp.registration_enabled,
        **{name: getattr(comp, name) for name in REGISTRATION_SETTINGS},
        # As the organizer typed it: the wall-clock at the event's place (issue #344).
        "registration_deadline": (
            timezone.localtime(comp.registration_deadline, comp.timezone).replace(tzinfo=None)
            if comp.registration_deadline
            else None
        ),
    }


def _category_rows(comp, birth_date_mode: str = "") -> list[dict]:
    """A competition's registration categories in the shape the category editor reads.

    Birth bounds are dates in the database and either a date or a bare year in the editor, which is
    what birth_date_mode decides. Pass one to redraw the form the way it was just submitted, when
    the organizer changed that setting and the page is being re-rendered with their error.
    """
    from registrations.models import RegistrationCategory

    by_date = (birth_date_mode or comp.birth_date_mode) == Competition.BirthDateMode.DATE

    def bound(value):
        if value is None:
            return None
        return value.isoformat() if by_date else str(value.year)

    return [
        {**row, "birth_from": bound(row["birth_from"]), "birth_to": bound(row["birth_to"])}
        for row in RegistrationCategory.objects.filter(competition=comp, is_deleted=False).values(
            "id",
            "name",
            "male",
            "female",
            "birth_from",
            "birth_to",
            "laps",
            "bib_from",
            "bib_to",
            "max_participants",
        )
    ]


def _posted_categories(request, comp, birth_date_mode: str = "") -> str:
    """The category editor's rows for a refused edit shown again: as they were posted; the event's own where none came
    -- a page without the editor, or an event without categories --, in the shape the mode just submitted reads."""
    posted = request.POST.get("categories_json", "")
    return posted if posted not in ("", "[]") else json.dumps(_category_rows(comp, birth_date_mode))


def _place_shown_again(form, comp) -> int | str:
    """The place a refused edit is shown again with: the one picked on it; the event's own while the one picked is
    itself what was refused -- the menus could not draw it, and the next save would drop the place."""
    if "location" in form.errors:
        return comp.location_id or ""
    return form["location"].value() or ""


def _new_category_rows(source) -> list[dict]:
    """``source``'s categories for the editor of a new event made from it: without their ids, which name ``source``'s
    own rows -- the save would look each up on the new event, find none and drop it (_save_categories)."""
    return [{name: value for name, value in row.items() if name != "id"} for row in _category_rows(source)]


# A draft of an event another page hands the event form to start from (the virtual ride's "Add event"): kept for
# the member's session until the event is submitted. Its words in each language, its date, and its types and
# disciplines named in English, as every database's lists name them -- their ids are each database's own.
EVENT_DRAFT = "event_draft"
_DRAFT_WORDS = ("title_ru", "title_kk", "title_en", "preview_text_ru", "preview_text_kk", "preview_text_en")
_DRAFT_RICH = ("description_ru", "description_kk", "description_en")
# far more than a draft's words need, and little enough for a session to carry
_DRAFT_MAX_CHARS = 20000


class SubmitDraftView(ParticipantRequiredMixin, View):
    """Keep a draft for the event form, then open the form filled with it; nothing is an event until submitted."""

    def post(self, request):
        draft = {name: request.POST.get(name, "")[:_DRAFT_MAX_CHARS] for name in _DRAFT_WORDS}
        draft.update({name: sanitize_rich_html(request.POST.get(name, "")[:_DRAFT_MAX_CHARS]) for name in _DRAFT_RICH})
        try:
            draft["date_start"] = datetime.date.fromisoformat(request.POST.get("date_start", "")).isoformat()
        except ValueError:
            pass  # no date, or none a calendar has: the form asks for it
        for field, model, name in (("event_types", EventType, "event_type"), ("disciplines", Discipline, "discipline")):
            named = model.objects.filter(name_en__in=request.POST.getlist(name))
            draft[field] = list(named.values_list("pk", flat=True))
        # the virtual ride's (calendar_app.draft): its route's start in the virtual world, registration with its
        # categories, the route's track and the race the event is to hold
        route = request.POST.get("picture_route", "")
        names = {lang: name_now(route, request.POST.get(f"route_name_{lang}", "")) for lang in ("ru", "kk", "en")}
        location = drafts.virtual_venue(
            request.user, request.POST.get("start_lat"), request.POST.get("start_lng"), names
        )
        if location:
            draft["location"] = location
        if request.POST.get("registration") == drafts.REGISTERS:
            draft["registration"] = drafts.registration(request.POST)
            draft["categories"] = drafts.categories(request.POST.get("categories", ""))
        track = drafts.track(request.POST.get("track_name", ""), request.POST.get("track_gpx", ""))
        if track:
            draft["track"] = track
        ride = drafts.ride_of(request.user, request.POST.get("virtual_ride"))
        # a ride has one event at most (specs/716-invite-only-virtual-rides): the one it has opens in place of a second
        if (held := drafts.event_of(ride)) is not None:
            return _to_the_rides_event(request, held)
        if ride:
            draft["virtual_ride"] = ride
            # its day where its venue is, not the member's browser's: gathered at UTC+1 for 01:00 in Almaty, the
            # event was dated the day before
            from locations.models import Location, timezone_of
            from trainer.models import GroupRide

            venue = Location.objects.filter(pk=draft.get("location") or 0).first()
            start = GroupRide.objects.filter(pk=ride).values_list("start_at", flat=True).first()
            if start is not None:
                draft["date_start"] = timezone.localtime(start, timezone_of(venue)).date().isoformat()
        picture = drafts.picture(request.POST, get_language() or settings.LANGUAGE_CODE)
        if picture:
            draft["picture"] = picture
        _draft_repeat(request, draft)
        draft["key"] = drafts.new_key()
        request.session[EVENT_DRAFT] = draft
        return redirect(reverse("calendar_submit") + "?draft=1")


def _draft_repeat(request, draft: dict) -> None:
    """A virtual ride's draft that repeats an event tied to a ride (issue #613, calendar_app.repeat): the event named,
    while the member may repeat it, with its registration settings and categories in place of the page's -- the words,
    the track, the picture and the venue stay the page's, written for the new ride."""
    pk = request.POST.get("repeat", "")
    if not pk.isdecimal():
        return
    source = _draft_source({"repeat": int(pk)}, request.user)
    if source is None:
        return
    try:
        day = datetime.date.fromisoformat(draft.get("date_start", ""))
    except ValueError:
        day = repeat.next_day(source)
    if repeat.too_far(day):  # a day no repeat takes moved its deadline off the calendar: a 500 (the review, 2026-12-11)
        day = repeat.next_day(source)
    registration = {**_registration_initial(source), **repeat.registration_changes(source, request.user, day)}
    deadline = registration["registration_deadline"]
    registration["registration_deadline"] = deadline.strftime("%Y-%m-%dT%H:%M") if deadline else None  # for the session
    draft.update(repeat=source.pk, registration=registration, categories=_new_category_rows(source))


def _draft_source(draft: dict | None, user):
    """The event a draft repeats, while it is within the member's reach and theirs to repeat; None for any other
    draft."""
    pk = (draft or {}).get("repeat")
    if not isinstance(pk, int):
        return None
    source = Competition.objects.select_related("submitted_by").filter(pk=pk, is_deleted=False).first()
    ok = source is not None and repeat.within_reach(user, source) and repeat.may_repeat(user, source)
    return source if ok else None


def _posted_draft(request) -> dict:
    """The draft the posted form was opened from, by the key it sends back; none for a form opened otherwise."""
    draft = request.session.get(EVENT_DRAFT) or {}
    key = request.POST.get("draft_key", "")
    return draft if key and key == draft.get("key") else {}


def _draft_context(draft: dict | None) -> dict:
    """What the form says of its draft: its key, sent back with the form, whether a track comes with it, its ride, and
    the address of its picture."""
    draft = draft or {}
    return {
        "draft_key": draft.get("key", ""),
        "draft_track": bool(draft.get("track")),
        "draft_ride": draft.get("virtual_ride"),
        "draft_picture": reverse("calendar_draft_picture", args=[draft["key"]]) if draft.get("picture") else "",
    }


def _draft_when(draft: dict, language: str) -> str:
    """The day and time the draft's picture gives: its ride's start at its venue, on that place's clock (#614)."""
    from locations.models import Location, timezone_of
    from trainer.models import GroupRide

    start = GroupRide.objects.filter(pk=draft.get("virtual_ride") or 0).values_list("start_at", flat=True).first()
    if start is None:
        return ""
    venue = Location.objects.filter(pk=draft.get("location") or 0).first()
    return ride_picture.when_words(start, timezone_of(venue), language)


def _draft_lines(draft: dict) -> dict | None:
    """The lines the draft's picture is drawn with, its day and time among them; None without a picture."""
    picture = draft.get("picture")
    if not picture:
        return None
    language = picture.get("language") or settings.LANGUAGE_CODE
    return {**picture, "language": language, "when": _draft_when(draft, language)}


def _draft_picture(draft: dict) -> bytes | None:
    lines = _draft_lines(draft)
    if lines is None:
        return None
    return ride_picture.draw(lines["route"], lines["when"], lines.get("title", ""), lines.get("facts", ""))


class DraftPictureView(ParticipantRequiredMixin, View):
    """The picture the event made from the member's draft will carry, for its form to show: from the draft kept in
    their own session, by its key."""

    def get(self, request, key):
        draft = request.session.get(EVENT_DRAFT) or {}
        data = _draft_picture(draft) if key == draft.get("key") else None
        if data is None:
            raise Http404
        return HttpResponse(data, content_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


def _to_the_rides_event(request, held):
    """The event a draft's ride already has, in place of a second (specs/716-invite-only-virtual-rides); the virtual
    ride's page for its author when they may not open it -- one an admin hid --, saying the same."""
    messages.info(request, _("This ride already has its event."))
    return redirect(held.get_absolute_url() if can_open(request.user, held) else reverse("virtual_ride"))


def _race_not_held(comp) -> str:
    """Why an organizer's event does not hold their race, in the words the form tells them: it is over -- no review
    changes that --, it waits for review, or it registers nobody or the race has started (_apply_draft). An
    invite-only event holds it, shown to whom it is open (specs/716-invite-only-virtual-rides); the form makes no
    hidden one."""
    if (comp.date_end or comp.date_start) < timezone.localdate():
        return _("The race is not held by this event: the event is over, and only one still to come holds a race.")
    if comp.status != Competition.Status.APPROVED:
        return _("The race is not held by this event: it awaits review, and only a published event holds a race.")
    return _(
        "The race is not held by this event: only an event with registration on the site holds a race, before it "
        "starts."
    )


def _apply_draft(draft: dict, comp, user, is_organizer: bool) -> str | None:
    """The draft's track, picture and ride for the event made from it (calendar_app.draft): the track and the picture
    unless the member chose a file of their own; the ride or race -- their own, not cancelled -- as the one the event
    is ridden in, and a race, still to come, held by an organizer's event, which registers its riders. When an
    organizer's race could not be held, why (_race_not_held); else None."""
    from trainer import race as races
    from trainer.models import GroupRide

    track = draft.get("track")
    if track and not comp.file_route:  # the file, and its name on the event: not the whole event saved again
        comp.file_route.save(track["name"], ContentFile(track["gpx"].encode()), save=False)
        Competition.objects.filter(pk=comp.pk).update(file_route=comp.file_route.name)
    picture = None if comp.preview_image else _draft_picture(draft)
    if picture:
        comp.preview_image.save(f"ride-{comp.pk}.jpg", ContentFile(picture), save=False)
        # its lines kept, for the site to draw it again when its rides' start moves (issue #614)
        comp.picture_lines = _draft_lines(draft) or {}
        Competition.objects.filter(pk=comp.pk).update(
            preview_image=comp.preview_image.name, picture_lines=comp.picture_lines
        )
    # shortcut: read unlocked, so its host cancelling the ride in another tab at this very moment leaves this event
    # opening a cancelled ride, which the cancel did not see to ask about (review, cycle 11); the event is theirs to
    # delete then -- make the two wait on one lock if it is ever met
    ride = GroupRide.objects.filter(pk=draft.get("virtual_ride") or 0, host=user, cancelled=False).first()
    if ride is None:
        return None
    comp.virtual_ride = ride.pk
    Competition.objects.filter(pk=comp.pk).update(virtual_ride=ride.pk)
    # held only by an event that registers riders and may hold it -- published, not hidden, not over -- so that it
    # can be joined
    held = 0
    if is_organizer and ride.kind == GroupRide.Kind.RACE and races.can_tie(user, comp):
        held = GroupRide.objects.filter(pk=ride.pk, competition__isnull=True, start_at__gt=timezone.now()).update(
            competition=comp
        )
        if held:
            # who gathered in it before the event held it has no registration for it, nor a bib: they join again
            # once registered, as everyone else does, and the start list is written for those who are left
            race = GroupRide.objects.get(pk=ride.pk)
            race.memberships.filter(registration__isnull=True).delete()
            races.write_start(race)
    # its days are its ride's from now on (issue #614): once the race is tied, its categories' starts among them
    comp.follow_rides()
    if not is_organizer or ride.kind != GroupRide.Kind.RACE:
        return None
    return None if held else _race_not_held(comp)


def _repeatable(request, pk) -> Competition:
    """The event ``pk`` the member is to repeat (issue #613): a 404 for one that is not there or that they may neither
    open nor edit -- an author edits and repeats their event an admin hid, as the API lets them --, a 403 for one they
    open but may not repeat (calendar_app.repeat)."""
    event = get_object_or_404(Competition.objects.select_related("submitted_by", "location"), pk=pk, is_deleted=False)
    if not repeat.within_reach(request.user, event):
        raise Http404
    if repeat.refusal(request.user, event):
        raise PermissionDenied
    return event


def _asked_day(value) -> datetime.date | None:
    """The day the address asks a repeat for, if it names one a repeat can take: else the repeat's own
    (calendar_app.repeat.next_day)."""
    try:
        day = datetime.date.fromisoformat(value or "")
    except ValueError:
        return None
    return None if repeat.too_far(day) else day


def _asked_start(value) -> datetime.time | None:
    """The start time the address asks a repeat for (the card's, issue #613), to the minute; None for none."""
    try:
        return datetime.time.fromisoformat(value or "").replace(second=0, microsecond=0)
    except ValueError:
        return None


def _repeat_box(user, event=None, source=None) -> bool:
    """Whether the event form offers the box against repeats by others (issue #613) -- for whoever fills it in --, or
    says in its place why there is none: the event, or the event repeated, is a copy of someone else's event, or its
    author's profile forbids others to repeat all their events."""
    if source is not None and not repeat.edits(user, source):
        return False
    if event is not None:
        return not event.repeated_from_id and not (event.submitted_by is not None and event.submitted_by.forbid_repeats)
    return not (source is not None and source.repeated_from_id) and not user.forbid_repeats


def _named_files(event, fields) -> list[dict]:
    """``event``'s files among ``fields`` that a copy of it keeps, as the card and the full form name them: each with
    its field, the file, its label, its name and whether it is still on the disk -- one that is not, a copy cannot
    keep (calendar_app.repeat.kept_files)."""
    labels = {
        "preview_image": _("Link preview image"),
        "file_route": _("Route"),
        "file_announcement": _("Announcement"),
        "file_regulations": _("Regulations"),
    }
    return [
        {
            "field": field,
            "file": getattr(event, field),
            "label": labels[field],
            "name": getattr(event, field).name.rsplit("/", 1)[-1],
            "kept": default_storage.exists(getattr(event, field).name),
        }
        for field in fields
        if getattr(event, field)
    ]


def _lost_files_text() -> str:
    """What the new event's page says when the copy could not keep some of the original's files, gone from the disk."""
    return _("Some of the original's files were no longer on the site and were not copied: add them on the form.")


def _box_on_save(form, user, source) -> bool:
    """The new event's box against repeats by others: as left on the form, or -- where the form has none, the member's
    profile forbidding them for all their events -- as their own event repeated has it, as the card copies it."""
    if "repeat_forbidden" in form.fields:
        return form.cleaned_data.get("repeat_forbidden", False)
    return source is not None and repeat.edits(user, source) and source.repeat_forbidden


def _draft_ride_start(draft: dict, location, user):
    """When the ride of the draft the posted form's event will be ridden in starts (``_apply_draft``), on the clock at
    the event's place; None without such a ride."""
    from locations.models import timezone_of
    from trainer.models import GroupRide

    ride = GroupRide.objects.filter(pk=draft.get("virtual_ride") or 0, host=user, cancelled=False)
    start = ride.values_list("start_at", flat=True).first()
    return timezone.localtime(start, timezone_of(location)) if start is not None else None


def _posted_start(formset, ridden):
    """The start time of the event the posted form makes, on the clock at its place, to the minute: its draft's ride's
    when the event will be ridden in it (``ridden``, ``_draft_ride_start``), else the row marked as the start; None
    without one."""
    if ridden is not None:
        return ridden.time().replace(second=0, microsecond=0)
    if not formset.is_bound:
        return None
    for form in formset.forms:
        if form.prefix == formset.start_prefix and form not in formset.deleted_forms and form.cleaned_data:
            time = form.cleaned_data.get("time")
            return time.replace(second=0, microsecond=0) if time else None
    return None


def _repeat_row(event) -> dict:
    """One row of the add page's "Repeat" list: the event, its weekday, its start time and its place, and where its
    repeat is made."""
    return {
        "event": event,
        "weekday": calendar_date_words()["weekdays"][event.date_start.weekday()],
        "start": repeat.start_clock(event),  # a training at 07:00 and one at 19:00 are two rows
        "place": place_words(event),  # as the event's text for a chat names it (calendar_app.share)
        "url": reverse("competition_repeat", args=[event.pk]),
    }


class SubmitCompetitionView(ParticipantRequiredMixin, View):
    template_name = "calendar_app/submit.html"

    def _discipline_context(self, user, form):
        return {
            **_discipline_picker_context(form),
            "own_places": own_places(user),
        }

    def _repeat_source(self, data, refused: bool = True):
        """The event this form repeats (issue #613): ``?repeat=`` from the repeat card, ``?clone=`` from an old link, or
        the ``repeat`` the form sends back (``refused=False``) -- whatever became of that event since the form was
        opened, deleted, hidden or closed to repeats, its save says beside what the member typed
        (``_checked_repeat``), rather than a 404 or a 403 that loses it. One deleted or out of their reach is no
        event to them: none is returned, nothing of it is shown, and its number goes back with the form
        (``repeat_gone``), so that every save of it says it is gone."""
        pk = data.get("repeat") or data.get("clone")
        if not pk or not str(pk).isdecimal():
            return None
        if refused:
            return _repeatable(self.request, int(pk))
        events = Competition.objects.select_related("submitted_by", "location")
        event = events.filter(pk=int(pk), is_deleted=False).first()
        if event is not None and repeat.within_reach(self.request.user, event):
            return event
        self.repeat_gone = int(pk)
        return None

    def _repeat_context(self, source, ride: bool = False) -> dict:
        """What the form says of the event it repeats: the event, whether it is the member's own to copy whole, and its
        files the copy keeps unless they are taken away or replaced on the form -- from a virtual ride's draft
        (``ride``), not the route's file and the picture, which the new ride's draft brings."""
        if source is None:
            return {}
        own = repeat.edits(self.request.user, source)
        files = _named_files(source, (() if ride else repeat.FILES) + (repeat.OWN_FILES if own else ()))
        return {
            "repeat_source": source,
            "repeat_own": own,
            "repeat_ride": ride,  # from the new ride's draft: its words and picture are the ride page's
            # a copy of someone else's event, or of the member's own copy of one: nobody else repeats it
            "copy_of_another": not own or bool(source.repeated_from_id),
            "repeat_files": {file["field"]: file["file"] for file in files if file["kept"]},
            "repeat_missing": [file for file in files if not file["kept"]],  # said, as the card says them
        }

    def _checked_repeat(self, source, cd, location, start, day):
        """The event the posted form repeats, read again under its lock -- so the files the copy keeps are its files
        still --, once the rules of a repeat let the save go on (calendar_app.repeat): who may repeat it, the member's
        day of copies, one copy on the ``day`` the event is saved on at its ``start`` time (``_posted_start``). None
        for a form that repeats nothing. Inside the save's transaction."""
        if source is None:
            if getattr(self, "repeat_gone", None):
                raise repeat.gone()
            return None
        user = self.request.user
        source = repeat.lock_source(source)
        if not repeat.within_reach(user, source):
            raise repeat.gone()  # hidden from them since: no event to them, as its page says (_repeatable)
        if repeat.ride_of(source) is not None and _posted_draft(self.request).get("repeat") != source.pk:
            # an event tied to a virtual ride is repeated with a ride of its own: only the draft its page hands over
            raise repeat.RepeatRefusedError(repeat.RepeatRefusedError.VIRTUAL_RIDE, repeat.ride_text())
        repeat.check(
            source,
            user,
            titles=repeat.title_key((cd["title_ru"], cd.get("title_kk"), cd.get("title_en"))),
            location_id=location.pk if location is not None else None,
            day=day,
            names_original=repeat.original_of(source, user) is not None,
            start=start,
        )
        return source

    def _as_repeat(self, comp, source, cd, reg_form, ride: bool = False) -> list[str]:
        """What a repeat writes on the new event beside the form's fields: the original's registration settings for a
        member who runs registration, to be switched on in one tap where the copy waits; its review, the original it
        names and whether its author is told (calendar_app.repeat); and the original's files left on the form, neither
        taken away nor replaced, kept as the original's -- nothing is written (calendar_app.files). Returns the fields
        whose file the copy could not keep, gone from the disk."""
        if source is None:
            return []
        user = self.request.user
        if roles.at_least(user, roles.PUBLISH_EVENTS):
            _apply_registration_settings(comp, reg_form, True)
        repeat.status_for(comp, source, user)
        repeat.stamp(comp, source, user)
        untouched = [field for field in event_files.UPLOADS if cd.get(field) is None]
        if ride:  # the new ride's draft brings the route's file and the picture (_apply_draft)
            untouched = [field for field in untouched if field not in repeat.FILES]
        kept, missing = repeat.kept_files(source, user, untouched)
        for field, name in kept.items():
            setattr(comp, field, name)
        return missing

    def _saved(self, request, comp, not_held, lost):
        """The new event's own page (issue #611) once the form is saved -- a published one is shared from there
        straight away, one waiting for review opens for its author alone, as after an edit, with no share button --,
        saying what did not go as asked: the draft's race not held, the original's files gone from the disk."""
        if _posted_draft(request):  # the draft became an event; one opened in another tab stays
            request.session.pop(EVENT_DRAFT, None)
        if not_held:
            messages.warning(request, not_held)
        if lost:
            messages.warning(request, _lost_files_text())
        # "Back" and "Save" again made a second event, and nothing said so (the maintainer, 2026-12-24); a virtual ride
        # has one event at most, so its own is no double
        own = Competition.objects.filter(submitted_by=request.user, date_start=comp.date_start, is_deleted=False)
        twin = own.exclude(pk=comp.pk).order_by("-pk").first()
        if twin is not None and not comp.virtual_ride:
            link = format_html('<a class="alert-link" href="{}">{}</a>', twin.get_absolute_url(), twin.title)
            words = _("You already have an event on that day: {event}. Check it, and delete one if it is a double.")
            messages.warning(request, format_html(words, event=link))
        return redirect("competition_detail", pk=comp.pk)

    def _ride_has_event(self, request, held, clash: IntegrityError | None = None):
        """The event the draft's ride already has, in place of a second (specs/716-invite-only-virtual-rides): the
        draft is spent, as one made into an event is. ``clash``: the database refused the save, raised again when no
        such event explains it."""
        if held is None and clash is not None:
            raise clash
        request.session.pop(EVENT_DRAFT, None)
        return _to_the_rides_event(request, held)

    def _publishes(self, source) -> bool:
        """Whether the form's save publishes the event at once: an organizer's own, not a copy of someone else's nor
        a repeat of their copy of one still waiting (calendar_app.repeat.as_own)."""
        user = self.request.user
        return roles.at_least(user, roles.PUBLISH_EVENTS) and (source is None or repeat.as_own(user, source))

    def _error_context(
        self, request, form, reg_form, is_organizer: bool, schedule_formset, material_formset, source=None
    ) -> dict:
        """The page as the organizer left it, when their submission did not go through.

        The categories go back as they were posted: they live in a hidden field the JavaScript
        editor owns, so a re-render that forgets them silently empties the list -- which is a whole
        set of categories to retype after repeating an event that had eight of them.
        """
        return {
            "form": form,
            "reg_form": reg_form,
            "schedule_formset": schedule_formset,
            "material_formset": material_formset,
            "is_organizer_plus": is_organizer,
            "publishes": self._publishes(source),
            "repeat_existing": getattr(self, "repeat_existing", None),
            "repeat_gone": getattr(self, "repeat_gone", None),
            "categories_json": request.POST.get("categories_json") or "[]",
            "initial_location_id": form["location"].value() or "",
            **self._repeat_context(source, ride=bool(_posted_draft(request).get("repeat"))),
            **_draft_context(_posted_draft(request)),
            **self._discipline_context(request.user, form),
        }

    def get(self, request):
        source = self._repeat_source(request.GET)
        draft = None
        start = None
        if source is not None:
            start = _asked_start(request.GET.get("start"))
            asked = _asked_day(request.GET.get("day"))
            ride = repeat.ride_of(source)
            if ride is not None:  # repeated on the virtual ride page, where its own ride is made (issue #613)
                return redirect(repeat.ride_url(source, ride, asked))
            day = asked or repeat.next_day(source)
            # As the repeat card would publish it, for anything more to change: the dates set, the parts of the
            # edition repeated left out, and of someone else's event what is the member's to give (calendar_app.repeat)
            form = SubmitCompetitionForm(
                initial=repeat.form_initial(source, request.user, day),
                user=request.user,
                repeat_box=_repeat_box(request.user, source=source),
            )
            reg_form = RegistrationSettingsForm(
                initial={**_registration_initial(source), **repeat.registration_changes(source, request.user, day)}
            )
            categories_json = json.dumps(_new_category_rows(source))
        else:
            if not request.GET.get("draft") and not request.GET.get("new"):
                # the member's regular events first, each repeated in two taps; "New event" opens the empty form
                rows = repeat.choices(request.user)
                attach_places(rows)
                if rows:
                    return render(request, "calendar_app/add.html", {"rows": [_repeat_row(row) for row in rows]})
            # a draft another page handed over (SubmitDraftView), when the address asks for it; one of a virtual ride
            # that repeats an event (issue #613) is made by the rules of a repeat, as the full form's repeat is
            draft = request.session.get(EVENT_DRAFT) if request.GET.get("draft") else None
            source = _draft_source(draft, request.user)
            initial = dict(draft or {})
            if source is not None and repeat.edits(request.user, source):  # its links and box, as from its card
                initial.update({name: getattr(source, name) for name in repeat.OWN_LINKS})
                initial["repeat_forbidden"] = source.repeat_forbidden
            form = SubmitCompetitionForm(
                initial=initial or None,
                user=request.user,
                fixed=_fixed_fields(draft=draft),
                repeat_box=_repeat_box(request.user, source=source),
            )
            # a race's registration as its draft set it, else none
            registers = (draft or {}).get("registration")
            reg_form = RegistrationSettingsForm(initial=registers if isinstance(registers, dict) else {})
            categories_json = json.dumps((draft or {}).get("categories") or [])
        # a repeat on this form starts with the original's own rows -- from the virtual ride page, their days counted
        # from its ride's day, as the new event begins on its new ride's (issue #614; the review, 2026-12-10)
        copied = None
        if source is not None:
            copied = repeat.own_rows(source, first=repeat.ride_day(source) if draft is not None else None)
            copied = repeat.with_start(copied, start)  # the start the card held, when it sent the member here
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "reg_form": reg_form,
                "schedule_formset": _schedule_formset(
                    request, None, form, initial=copied, rides=_schedule_rides(draft=draft), draft=draft
                ),
                "material_formset": _material_formset(request, None),
                "is_organizer_plus": roles.at_least(request.user, roles.PUBLISH_EVENTS),
                "publishes": self._publishes(source),
                "categories_json": categories_json,
                "initial_location_id": (source.location_id or "") if source and not draft else "",
                **self._repeat_context(source, ride=draft is not None),
                **_draft_context(draft),
                **self._discipline_context(request.user, form),
            },
        )

    def post(self, request):
        source = self._repeat_source(request.POST, refused=False)
        attached, missing = picked_uploads.attach(request)  # files uploaded as they were picked, as though sent
        posted = _posted_draft(request)
        form = SubmitCompetitionForm(
            request.POST,
            request.FILES,
            user=request.user,
            fixed=_fixed_fields(draft=posted),
            repeat_box=_repeat_box(request.user, source=source),
        )
        reg_form = RegistrationSettingsForm(request.POST)
        schedule_formset = _schedule_formset(request, None, form, rides=_schedule_rides(draft=posted), draft=posted)
        material_formset = _material_formset(request, None)
        is_organizer = roles.at_least(request.user, roles.PUBLISH_EVENTS)
        if (
            _uploads_found(form, missing)
            and form.is_valid()
            and (not is_organizer or reg_form.is_valid())
            and _schedule_is_valid(schedule_formset)
            and _materials_are_valid(material_formset)
            and _within_files_cap(form, request.user, None, material_formset)
            and _schedule_fits(schedule_formset, form.cleaned_data)
        ):
            cd = form.cleaned_data
            if is_organizer and not _validate_deadline(reg_form, cd["date_start"], cd.get("date_end")):
                return render(
                    request,
                    self.template_name,
                    self._error_context(
                        request, form, reg_form, is_organizer, schedule_formset, material_formset, source
                    ),
                )
            # a ride has one event at most: one made for the draft's ride meanwhile, in another tab, opens instead
            if (held := drafts.event_of(posted.get("virtual_ride"))) is not None:
                return self._ride_has_event(request, held)
            not_held = None  # the draft's race held, or none to hold
            lost: list[str] = []  # the original's files gone from the disk, which the copy could not keep
            try:
                # Resolve, lock and re-validate the location, then save the competition in one
                # transaction so a concurrent delete/level-change of the venue can't bind this
                # competition to a removed node or a non-venue (review: competition-create vs delete).
                with transaction.atomic():
                    location = _resolve_competition_location(cd, request.user, approved=is_organizer)
                    location = lock_competition_location(
                        location, request.user, is_admin=roles.at_least(request.user, roles.APPROVE_PLACES)
                    )
                    ridden = _draft_ride_start(posted, location, request.user)
                    start = _posted_start(schedule_formset, ridden)
                    # the day the event is saved on: its ride's at its place (``follow_rides``), which the draft's day
                    # is not when the draft named another place, or none
                    day = ridden.date() if ridden is not None else cd["date_start"]
                    source = self._checked_repeat(source, cd, location, start, day)
                    comp = Competition(
                        location=location,
                        submitted_by=request.user,
                        invite_only=is_organizer and cd.get("invite_only", False),
                        is_top=cd.get("is_top", False),
                        repeat_forbidden=_box_on_save(form, request.user, source),
                    )
                    _fill_from_form(comp, form)
                    # An organizer's own submission is published straight away -- but not onto
                    # geography still awaiting review: that would put the pending city's name on a
                    # public page and leave the branch holding an approved event, which is what
                    # makes it impossible to reject afterwards.
                    # Only ancestors matter, as everywhere else: an organizer's own start-point
                    # venue under an approved city is fine and stays published.
                    if is_organizer and geography_above_is_approved(comp.location):
                        comp.status = Competition.Status.APPROVED
                        comp.approved_by = request.user
                        comp.approved_at = timezone.now()
                        _apply_registration_settings(comp, reg_form, True)
                    else:
                        comp.status = Competition.Status.PENDING_APPROVAL
                        comp.registration_enabled = False
                    lost = self._as_repeat(comp, source, cd, reg_form, ride=bool(_posted_draft(request).get("repeat")))
                    comp.save()
                    event_files.record_uploads(request.user, request.FILES)  # for the participants' daily cap
                    picked_uploads.consume_on_commit(attached)
                    comp.disciplines.set(cd.get("disciplines") or [])
                    comp.event_types.set(cd.get("event_types") or [])
                    if is_organizer:
                        _save_categories(comp, reg_form, True)
                        _save_tracking(comp, reg_form)
                    # its own rows before its ride: following the ride, its days reach a row past the ride's day
                    changes.save_rows(comp, None, _rows_given(schedule_formset, comp))
                    _save_materials(material_formset, comp)
                    not_held = _apply_draft(_posted_draft(request), comp, request.user, is_organizer)
                    # The event assistant's conversation that filled the form goes on from the
                    # event's edit page (issue #353).
                    link_conversation(request.POST.get("assistant_conversation"), comp, request.user)
            except LocationConflictError:
                form.add_error("location", _("This location is not available."))
            except repeat.RepeatRefusedError as refused:
                form.add_error(None, refused.message)
                self.repeat_existing = refused.existing  # the event already on that day, linked beside the refusal
            except IntegrityError as clash:
                # the same, made in another tab between that look and this save (competition_one_event_a_ride).
                # shortcut: the refused save has written its files already (the uploads, the draft's track and
                # picture), left on the disk; lock the ride's row before the event is saved if two tabs saving one
                # draft in the same moment are ever more than a rarity
                return self._ride_has_event(request, drafts.event_of(posted.get("virtual_ride")), clash)
            else:
                return self._saved(request, comp, not_held, lost)
        return render(
            request,
            self.template_name,
            self._error_context(request, form, reg_form, is_organizer, schedule_formset, material_formset, source),
        )


def _keep_over_event_over(user, was_over: bool, comp) -> None:
    """Refuse an edit below an admin that made an event that was over one ahead again (FR-015)."""
    if moves_over_event_ahead(user, was_over, comp):
        raise OverEventMovedAheadError


def _keep_unheld_event_over(user, was_over: bool, comp) -> None:
    """``_keep_over_event_over`` before the save, for an event whose days are its form's: one held in virtual rides
    takes its days from them at its new place only as it is saved, and is asked then (review, cycle 12: moved west, it
    was refused by its old days read at its new place)."""
    if not comp.held_in_rides:
        _keep_over_event_over(user, was_over, comp)


def _edit_refusal(refused: Exception) -> tuple[str, str]:
    """The field an edit's refused save names, and what it says there."""
    if isinstance(refused, OverEventMovedAheadError):
        return "date_start", _("An event that is over stays over: only an administrator moves it ahead.")
    return "location", _("This location is not available.")


class EditCompetitionView(LoginRequiredMixin, View):
    template_name = "calendar_app/edit.html"

    def get(self, request, pk):
        comp = _competition_or_403(request, pk)
        reviewed = changes.reviewed(comp, request.user) is not None
        changes.overlay(comp, request.user)
        rows = changes.waiting_rows(comp, request.user)
        # The top mark is the edition's, set by an admin: editing shows it, a repeat starts without it.
        form = SubmitCompetitionForm(
            initial={**_competition_initial(comp), "is_top": comp.is_top, "repeat_forbidden": comp.repeat_forbidden},
            user=request.user,
            fixed=_fixed_fields(comp),
            repeat_box=_repeat_box(request.user, event=comp),
        )
        reg_form = RegistrationSettingsForm(initial=_registration_initial(comp))
        categories = _category_rows(comp)
        disc_ctx = {
            **_discipline_picker_context(form),
            "own_places": own_places(request.user, comp.location),
            "initial_location_id": comp.location_id or "",
        }
        return render(
            request,
            self.template_name,
            {
                "competition": comp,
                "form": form,
                "reg_form": reg_form,
                "material_formset": _material_formset(request, comp),
                "schedule_formset": _schedule_formset(request, comp, form, initial=rows, rides=_schedule_rides(comp)),
                "categories_json": json.dumps(categories),
                "mode_locked": comp.registration_mode_locked,
                "is_organizer_plus": roles.at_least(request.user, roles.PUBLISH_EVENTS),
                "changes_reviewed": reviewed,
                **disc_ctx,
            },
        )

    def post(self, request, pk):
        comp = _competition_or_403(request, pk)
        reviewed = changes.reviewed(comp, request.user)
        was_over = comp.is_over  # before the form's days and place (moves_over_event_ahead)
        placed = comp.location
        attached, missing = picked_uploads.attach(request)  # files uploaded as they were picked, as though sent
        form = SubmitCompetitionForm(
            request.POST,
            request.FILES,
            user=request.user,
            place=placed,
            fixed=_fixed_fields(comp),
            repeat_box=_repeat_box(request.user, event=comp),
        )
        reg_form = RegistrationSettingsForm(request.POST)
        # The coverage links are editable by whoever may edit the event at all -- the same permission
        # that got past _competition_or_403 above, with no separate organizer check.
        material_formset = _material_formset(request, comp)
        schedule_formset = _schedule_formset(request, comp, form, rides=_schedule_rides(comp))
        if (
            _uploads_found(form, missing)
            and form.is_valid()
            and reg_form.is_valid()
            and _materials_are_valid(material_formset)
            and _schedule_is_valid(schedule_formset)
            and _within_files_cap(form, request.user, comp, material_formset)
            and _schedule_fits(schedule_formset, form.cleaned_data)
        ):
            cd = form.cleaned_data
            if not _validate_deadline(reg_form, cd["date_start"], cd.get("date_end")):
                categories = _posted_categories(request, comp, reg_form.cleaned_data.get("birth_date_mode"))
                return render(
                    request,
                    self.template_name,
                    {
                        "competition": comp,
                        "form": form,
                        "reg_form": reg_form,
                        "material_formset": material_formset,
                        "schedule_formset": schedule_formset,
                        "categories_json": categories,
                        "mode_locked": comp.registration_mode_locked,
                        "is_organizer_plus": roles.at_least(request.user, roles.PUBLISH_EVENTS),
                        "changes_reviewed": reviewed is not None,
                        **_discipline_picker_context(form),
                        "own_places": own_places(request.user, placed),
                        "initial_location_id": form["location"].value() or "",
                    },
                )
            replaced = event_files.replaced(comp, cd)
            placed_at = comp.location_id
            _fill_from_form(comp, form)
            # Registration config (enable, categories, ...) stays organizer-only even when the author
            # editing their own submission is a participant (#200) -- mirror the submit view.
            is_org = roles.at_least(request.user, roles.PUBLISH_EVENTS)
            if is_org:
                comp.invite_only = cd.get("invite_only", False)
            if "is_top" in form.fields:  # an admin's form only; an author's edit leaves the mark alone
                comp.is_top = cd.get("is_top", False)
            if "repeat_forbidden" in form.fields:  # a line stands in its place where the box is not the form's to set
                comp.repeat_forbidden = cd.get("repeat_forbidden", False)
            try:
                # Resolve, lock and re-validate the location, then save in one transaction so a
                # concurrent delete/level-change of the venue can't bind this competition to a
                # removed node or a non-venue (review: competition-update vs delete).
                with transaction.atomic():
                    location = _resolve_competition_location(cd, request.user, approved=is_org)
                    may_stand_there = roles.at_least(request.user, roles.APPROVE_PLACES) or location == placed
                    comp.location = lock_competition_location(location, request.user, is_admin=may_stand_there)
                    # its days and place moved by the form decide most refusals before a file is written
                    _keep_unheld_event_over(request.user, was_over, comp)
                    # After the location: the deadline is read in the zone of the event's place.
                    _apply_registration_settings(comp, reg_form, is_org)
                    asked = changes.put_back(comp, reviewed)  # what waits for a moderator (calendar_app.changes)
                    comp.unpublish_if_geography_is_pending(request.user)
                    comp.save()
                    event_files.forget_on_commit(replaced)  # a file given up for another leaves the disk
                    event_files.record_uploads(request.user, request.FILES)  # for the participants' daily cap
                    picked_uploads.consume_on_commit(attached)
                    comp.disciplines.set(cd.get("disciplines") or [])
                    comp.event_types.set(cd.get("event_types") or [])
                    _save_materials(material_formset, comp)
                    held_by = _rows_and_races(comp) if schedule_formset.held else None
                    _save_schedule_and_change(schedule_formset, comp, request.user, asked)
                    _save_categories(comp, reg_form, is_org)
                    if is_org:
                        _save_tracking(comp, reg_form)
                    if comp.location_id != placed_at or (held_by is not None and _rows_and_races(comp) != held_by):
                        # moved, an event held in virtual rides takes its rides' days at its new place; its own rows
                        # changed, it reaches the last of them; a category added or taken away, its race's last
                        # start, categories starting apart, may move past midnight (issue #614). An edit of anything
                        # else leaves its days -- those made before the change are the one-off catch-up's (FR-014)
                        comp.follow_rides()
                    # last: its days as its fields, its place, its own rows and its rides now make them.
                    # shortcut: refused here alone -- its own rows, its race or its new place stretching the days its
                    # rides give it --, a file uploaded with the edit and a picture its rides' start drew again stay on
                    # the disk, named by no row; drop such files on this refusal if one is ever seen
                    _keep_over_event_over(request.user, was_over, comp)
            except (LocationConflictError, OverEventMovedAheadError) as refused:
                form.add_error(*_edit_refusal(refused))
            else:
                # an author who may not open their event's page -- one an admin hid -- goes to their list of events
                return redirect(comp.get_absolute_url() if can_open(request.user, comp) else reverse("account_profile"))
        # The event's own in the shape the editor reads, for the birth date mode just submitted: a YEAR event's
        # bounds as raw dates fit no number field, and the next save would drop them.
        categories = _posted_categories(request, comp, reg_form["birth_date_mode"].value())
        disc_ctx = {
            **_discipline_picker_context(form),
            "own_places": own_places(request.user, placed),
            "initial_location_id": _place_shown_again(form, comp),
        }
        return render(
            request,
            self.template_name,
            {
                "competition": comp,
                "form": form,
                "reg_form": reg_form,
                "material_formset": material_formset,
                "schedule_formset": schedule_formset,
                "categories_json": categories,
                "mode_locked": comp.registration_mode_locked,
                "is_organizer_plus": roles.at_least(request.user, roles.PUBLISH_EVENTS),
                "changes_reviewed": reviewed is not None,
                **disc_ctx,
            },
        )


class ModerationView(ModeratorRequiredMixin, TemplateView):
    template_name = "calendar_app/moderate.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["competitions"] = awaiting_review(
            self.request.user,
            Competition.objects.filter(status=Competition.Status.PENDING_APPROVAL, is_deleted=False)
            .select_related("submitted_by", "location", "repeated_from__submitted_by")
            .prefetch_related("event_types")
            .prefetch_related("disciplines__category")
            .prefetch_related("schedule")
            .order_by("date_start", "pk"),  # one order on every load: events of a day in the order they were sent
        )
        # which of them gives no start: the queue marks it "No start time" (issue #614, FR-019)
        schedule.attach_rides(context["competitions"])
        for comp in context["competitions"]:
            comp.no_start = comp.start_moment(datetime.UTC) is None  # whether there is one is the same in any zone
        context["reject_form"] = RejectCompetitionForm()
        context["changes"] = changes.awaiting_review(self.request.user)
        context["waiting"] = len(context["competitions"]) + len(context["changes"])
        if roles.at_least(self.request.user, roles.APPROVE_PLACES):
            pending = list(
                Location.objects.filter(proposal__status=LocationProposal.Status.PENDING_APPROVAL, is_deleted=False)
                .select_related("proposal__submitted_by")
                .order_by("path")
            )
            above = places_above(pending)
            for place in pending:  # a proposed "Almaty" is told apart from another one by the places it is in
                place.above = ", ".join(node.name for node in above[place.path])
            context["pending_locations"] = pending
            # Reported events (issue #233): already-public events a user flagged. They have no
            # "approve" step -- an admin edits, deletes, comments, or dismisses the report. Only
            # admins+ handle these, mirroring the proposed-locations queue above.
            context["reported_competitions"] = (
                Competition.objects.filter(
                    status=Competition.Status.APPROVED, is_deleted=False, reports__resolved=False
                )
                .distinct()
                .select_related("location", "submitted_by", "repeated_from__submitted_by")
                .prefetch_related("event_types")
                .prefetch_related(
                    "disciplines__category",
                    Prefetch(
                        "reports",
                        queryset=CompetitionReport.objects.filter(resolved=False).select_related("reported_by"),
                        to_attr="open_reports",
                    ),
                )
                .order_by("date_start", "pk")
            )
        return context


def _safe_next(request, default: str) -> str:
    """Return the POSTed ``next`` URL when it is a safe same-host path, else ``default``: a view's name or an address.

    Approve/reject can be triggered from the moderation queue or from a competition's own page, so
    each form posts where to return to; an unsafe/foreign ``next`` falls back to the default.
    """
    nxt = request.POST.get("next", "")
    if nxt and url_has_allowed_host_and_scheme(
        nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return nxt
    return resolve_url(default)


class ApproveCompetitionView(ModeratorRequiredMixin, View):
    def post(self, request, pk):
        comp = get_object_or_404(Competition, pk=pk, status=Competition.Status.PENDING_APPROVAL, is_deleted=False)
        if not moderates(request.user, comp):
            raise Http404  # an invite-only event is an admin's to review; a copy of someone else's, not its maker's
        try:
            comp.approve(reviewer=request.user)
        except LocationPendingError:
            messages.error(
                request,
                _("This event's location is still awaiting review; an administrator must approve it first."),
            )
        except ValueError:
            pass  # another moderator reviewed it meanwhile, as the reject view allows
        return redirect(_safe_next(request, "calendar_moderate"))


class RejectCompetitionView(ModeratorRequiredMixin, View):
    def post(self, request, pk):
        comp = get_object_or_404(Competition, pk=pk, status=Competition.Status.PENDING_APPROVAL, is_deleted=False)
        if not moderates(request.user, comp):
            raise Http404
        form = RejectCompetitionForm(request.POST)
        if not form.is_valid():
            # A rejection reason is required, so an empty one is refused rather than silently
            # rejecting without an explanation the author would then see.
            messages.error(request, _("Please provide a reason for rejection."))
            return redirect(_safe_next(request, "calendar_moderate"))
        try:
            comp.reject(reviewer=request.user, reason=form.cleaned_data["rejection_reason"])
        except ValueError:
            pass
        return redirect(_safe_next(request, "calendar_moderate"))


class RepeatCompetitionView(ParticipantRequiredMixin, View):
    """The repeat card (issue #613): the event as its copy will be published, the day filled in, one button.

    A page of its own rather than a dialog: it works without the script, can be linked to, and its button sends an
    ordinary form. Every rule is calendar_app.repeat's, as for the full form and the API.
    """

    template_name = "calendar_app/repeat.html"

    def _card(self, request, event, form, refused=None, status=200):
        user = request.user
        own = repeat.edits(user, event)
        # a repeat of the member's own event; of their copy of someone else's still waiting, it waits and is told of too
        as_own = repeat.as_own(user, event)
        original = repeat.original_of(event, user)
        told = original.submitted_by if original is not None else None
        day = form.cleaned_data["date_start"] if form.is_bound and form.is_valid() else form.initial["date_start"]
        # the files the copy keeps, and those it cannot: no longer on the disk (calendar_app.repeat.kept_files)
        files = _named_files(event, repeat.FILES + (repeat.OWN_FILES if own else ()))
        return render(
            request,
            self.template_name,
            {
                "competition": event,
                "form": form,
                "own": own,
                "end": repeat.end_for(event, day),
                # what the button does to the copy: an organizer's own published at once, unless its place awaits
                # approval; a participant's, anyone's copy of someone else's event and a repeat of one's copy still
                # waiting wait for review
                "as_own": as_own,
                "publishes": as_own
                and roles.at_least(user, roles.PUBLISH_EVENTS)
                and geography_above_is_approved(event.location),
                "runs_registration": roles.at_least(user, roles.PUBLISH_EVENTS),
                "place": place_words(event),
                "has_schedule": event.schedule.exists(),  # its own rows, which the copy takes
                "files": files,
                "author_told": not as_own and told is not None and told.pk != user.pk and not told.is_service_account,
                "refused": refused,
            },
            status=status,
        )

    def get(self, request, pk):
        event = _repeatable(request, pk)
        ride = repeat.ride_of(event)
        if ride is not None:  # repeated on the virtual ride page, where its own ride is made
            return redirect(repeat.ride_url(event, ride))
        return self._card(request, event, RepeatDayForm(initial=self._initial(event)))

    @staticmethod
    def _initial(event) -> dict:
        """The card's day and start time as filled in: the repeat's own day, the original's start (#614)."""
        return {"date_start": repeat.next_day(event), "start_time": repeat.start_clock(event)}

    def post(self, request, pk):
        event = _repeatable(request, pk)
        form = RepeatDayForm(request.POST, initial=self._initial(event))
        if not form.is_valid():
            return self._card(request, event, form)
        if request.POST.get("full"):
            # "Open the full form": with the day and the start the card holds -- a link drawn with the card's first day
            # left what the member typed behind (the review, 2026-12-11)
            query = {"repeat": event.pk, "day": form.cleaned_data["date_start"]}
            if form.cleaned_data.get("start_time") is not None:
                query["start"] = form.cleaned_data["start_time"].strftime("%H:%M")
            return redirect(f"{reverse('calendar_submit')}?{query_string(query)}")
        try:
            comp = repeat.copy(
                event, request.user, day=form.cleaned_data["date_start"], start=form.cleaned_data.get("start_time")
            )
        except repeat.RepeatRefusedError as refused:
            if refused.kind == repeat.RepeatRefusedError.VIRTUAL_RIDE:
                return redirect(refused.url)
            if refused.kind == repeat.RepeatRefusedError.GONE:
                raise Http404 from None
            return self._card(request, event, form, refused=refused, status=409)
        if comp.missing_files:
            messages.warning(request, _lost_files_text())
        return redirect("competition_detail", pk=comp.pk)


class RepeatNoticeView(LoginRequiredMixin, View):
    """The original's author answers the notice of a copy of their event (issue #613): "Hide" only hides it; "Forbid
    others to repeat" also ticks the box on their event. Anyone else gets a 404: the notice is theirs alone -- and so
    does a copy they are not told of (repeat.notice_copies), one still waiting among them."""

    def post(self, request, pk):
        copy_event = get_object_or_404(repeat.notice_copies(request.user).select_related("repeated_from"), pk=pk)
        repeat.answer(copy_event, forbid=bool(request.POST.get("forbid")))
        return redirect(_safe_next(request, "calendar"))


class RepeatRuleView(LoginRequiredMixin, View):
    """A member answers the reminder that other members may repeat their public events (issue #613): told once, and
    with "Forbid for all my events" the profile's setting turned on, with "Let them repeat" nothing more."""

    def post(self, request):
        repeat.answer_rule(request.user, forbid=bool(request.POST.get("forbid")))
        return redirect(_safe_next(request, "calendar"))


class AddCompetitionCommentView(ParticipantRequiredMixin, View):
    def post(self, request, competition_pk):
        competition = get_object_or_404(
            Competition, pk=competition_pk, status=Competition.Status.APPROVED, is_deleted=False
        )
        if not can_see(request.user, competition):
            raise Http404
        save_comment(request, AddCompetitionCommentForm(request.POST), competition=competition)
        return redirect("competition_detail", pk=competition_pk)


class ReportCompetitionView(ParticipantRequiredMixin, View):
    """A confirmed user flags a public event as inaccurate (issue #233).

    The event stays visible to everyone; the report surfaces it in the moderation queue for admins to
    edit, delete, comment, or dismiss. One open report per user -- a duplicate is answered with a
    friendly message rather than a second row (the DB constraint is the backstop for a race).
    """

    def post(self, request, pk):
        competition = get_object_or_404(public_events(), pk=pk)
        form = ReportCompetitionForm(request.POST)
        if not form.is_valid():
            flash_first_error(request, form)
            return redirect(_safe_next(request, competition.get_absolute_url()))
        already = CompetitionReport.objects.filter(
            competition=competition, reported_by=request.user, resolved=False
        ).exists()
        if not already:
            try:
                # atomic() so a lost race (the partial-unique constraint firing) is a contained
                # savepoint rollback, not a broken request transaction / 500.
                with transaction.atomic():
                    CompetitionReport.objects.create(
                        competition=competition,
                        reported_by=request.user,
                        reason=form.cleaned_data["reason"],
                    )
            except IntegrityError:
                already = True  # a concurrent request already filed this user's open report
        if already:
            messages.info(request, _("You have already reported this event; a moderator will review it."))
        else:
            messages.success(request, _("Thank you. Your report has been sent to the moderators."))
        return redirect(_safe_next(request, competition.get_absolute_url()))


class DismissReportsView(ModeratorRequiredMixin, View):
    """Dismiss ("mark as fine") every open report on an event -- admins+ only (issue #233).

    Clears the event from the moderation queue. Editing or deleting the event stay separate manual
    actions available on the event's own page; dismissing just says "nothing to fix here".
    """

    def post(self, request, pk):
        if not roles.at_least(request.user, roles.MANAGE_ALL_EVENTS):
            raise PermissionDenied
        competition = get_object_or_404(Competition, pk=pk, is_deleted=False)
        updated = competition.reports.filter(resolved=False).update(
            resolved=True, resolved_at=timezone.now(), resolved_by=request.user
        )
        if updated:
            messages.success(request, _("Report dismissed; the event was cleared from the moderation queue."))
        return redirect(_safe_next(request, "calendar_moderate"))


class ToggleFavoriteView(LoginRequiredMixin, View):
    """Toggle the signed-in user's favorite mark on a competition (issue #183).

    Progressive enhancement: the star on the detail page posts here. A fetch() request (sending the
    ``X-Requested-With`` header) gets JSON ``{"favorited": bool, "count": int}`` back -- the count is
    how many members have the event in favorites now -- so the star and the number under it can
    update in place; a plain form submit (no JS) toggles and redirects to the detail page.
    """

    def post(self, request, pk):
        competition = get_object_or_404(Competition, pk=pk, status=Competition.Status.APPROVED, is_deleted=False)
        if not can_see(request.user, competition):
            raise Http404
        favorite, created = CompetitionFavorite.objects.get_or_create(user=request.user, competition=competition)
        if not created:
            favorite.delete()
        if request.headers.get("x-requested-with") == "XMLHttpRequest":
            return JsonResponse({"favorited": created, "count": competition.favorited_by.count()})
        return redirect("competition_detail", pk=pk)


class DeleteCompetitionCommentView(LoginRequiredMixin, View):
    def post(self, request, pk):
        comment = get_object_or_404(CompetitionComment.objects.select_related("competition__submitted_by"), pk=pk)
        if not manages(request.user, comment.competition):
            raise refusal(request.user, comment.competition)
        competition_pk = comment.competition_id
        comment.delete()
        return redirect("competition_detail", pk=competition_pk)


class ReviewChangeView(ModeratorRequiredMixin, View):
    """Approve or reject what a participant changed in their published event (calendar_app.changes)."""

    def post(self, request, pk):
        change = changes.waiting().select_related("competition").filter(competition=pk).first()
        if change is None:
            messages.warning(
                request,
                _(
                    "This change no longer waits for a review: it has been answered already, or its author has "
                    "taken it back."
                ),
            )
        elif not moderates(request.user, change.competition):
            raise Http404
        elif request.POST.get("read") == change.submitted_at.isoformat():
            self.review(request, change)
        else:
            messages.warning(
                request, _("The author has changed it again while the page was open: read it anew before you decide.")
            )
        return redirect(_safe_next(request, "calendar_moderate"))


class ApproveChangeView(ReviewChangeView):
    def review(self, request, change):
        try:
            changes.approve(change, request.user)
        except LocationPendingError:
            messages.error(
                request,
                _("This event's location is still awaiting review; an administrator must approve it first."),
            )
        except changes.DaysMovedMeanwhileError:
            messages.error(
                request,
                _(
                    "The event's dates have been changed since, and this change does not fit them any more. Reject it: "
                    "the author will make it anew."
                ),
            )
        except (LocationConflictError, OverEventMovedAheadError) as refused:
            messages.error(request, _edit_refusal(refused)[1])


class RejectChangeView(ReviewChangeView):
    def review(self, request, change):
        form = RejectCompetitionForm(request.POST)
        if form.is_valid():
            changes.reject(change, form.cleaned_data["rejection_reason"])
        else:
            messages.error(request, _("Please provide a reason for rejection."))


class CompetitionDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        competition = _competition_or_403(request, pk, may=can_delete)
        event_files.delete_event(competition)  # its files leave the disk at once (calendar_app.files)
        return redirect(last_view.url(request))


class ResubmitCompetitionView(LoginRequiredMixin, View):
    """The author sends a rejected competition back for a fresh review (#200)."""

    def post(self, request, pk):
        competition = _competition_or_403(request, pk)
        try:
            competition.resubmit()
        except ValueError:
            messages.error(request, _("Only a rejected event can be resubmitted."))
        else:
            messages.success(request, _("Your event was sent for review again."))
        return redirect("competition_detail", pk=pk)


class CompetitionHideView(LoginRequiredMixin, View):
    def post(self, request, pk):
        competition = _competition_or_403(request, pk, may=manages)
        competition.is_hidden = not competition.is_hidden
        competition.save(update_fields=["is_hidden"])
        return redirect("competition_detail", pk=pk)


class AcceptInviteView(View):
    """The invitation link of an invite-only event (issue #313).

    Accepting it takes signing in, because the invitation is kept against the account, which is what
    makes the event show up for that person everywhere afterwards. The link then sends them on to the
    event's own address, so the key does not linger in the address bar to be copied, shown or
    forwarded.

    Before that, a visitor who is not signed in -- a person, or a messenger fetching a preview of the
    pasted link -- is shown the event's name, line and picture and asked to sign in, so a chat shows
    the event rather than the login form (issue #351). Only for an event its invitees can open, the
    one "Share" hands this link out for: anyone holding the key sees it once signed in anyway.
    """

    def get(self, request, pk, key):
        competition = get_object_or_404(Competition, pk=pk, is_deleted=False)
        if competition.invite_only and competition.invite_key != key:
            # A stale or mistyped link says nothing about whether the event exists.
            raise Http404
        if not competition.invite_only and not can_open(request.user, competition):
            raise Http404
        if not request.user.is_authenticated:
            if not competition.invite_only:
                return redirect("competition_detail", pk=pk)
            if competition.status != Competition.Status.APPROVED or competition.is_hidden:
                return redirect_to_login(request.get_full_path())
            context = {
                "competition": competition,
                "login_url": sign_in_url(request),
                **_link_preview_tags(request, competition),
            }
            response = render(request, "calendar_app/invite_preview.html", context)
            response["X-Robots-Tag"] = "noindex"
            return response
        if competition.invite_only:
            CompetitionInvite.objects.get_or_create(competition=competition, user=request.user)
        return redirect("competition_detail", pk=pk)


class RegenerateInviteKeyView(LoginRequiredMixin, View):
    def post(self, request, pk):
        competition = get_object_or_404(Competition, pk=pk, is_deleted=False, invite_only=True)
        if not manages(request.user, competition):
            raise refusal(request.user, competition)
        competition.regenerate_invite_key()
        messages.success(
            request, _("Invitation link replaced. The old link no longer works; people already invited keep access.")
        )
        return redirect("competition_detail", pk=pk)


class RegenerateUploadTokenView(LoginRequiredMixin, View):
    def post(self, request, pk):
        competition = _competition_or_403(request, pk)
        competition.upload_token = uuid.uuid4()
        competition.save(update_fields=["upload_token"])
        messages.success(request, _("Timing token regenerated. The previous token no longer works."))
        return redirect("competition_detail", pk=pk)


class FpgConfigView(LoginRequiredMixin, View):
    """The event's FinishProtocolGenerator config (protocols.fpg), to an organizer or above who sees its token."""

    def get(self, request, pk):
        competition = _competition_or_403(request, pk, may=fpg.may_download)
        if not fpg.offered(competition):
            raise Http404
        body = fpg.config(competition, request.build_absolute_uri("/").rstrip("/"), translation.get_language())
        response = HttpResponse(body, content_type="text/plain; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{fpg.FILE_NAME}"'
        patch_cache_control(response, private=True, no_store=True)  # it holds the token
        return response


class DeleteUploadTokenView(LoginRequiredMixin, View):
    def post(self, request, pk):
        competition = _competition_or_403(request, pk)
        competition.upload_token = None
        competition.save(update_fields=["upload_token"])
        messages.success(request, _("Timing token deleted. Timing tools can no longer access this event."))
        return redirect("competition_detail", pk=pk)
