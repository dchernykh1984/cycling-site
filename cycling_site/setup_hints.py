"""The one setup hint a reader sees at the top of the page (issue #319).

A visitor who never signs in sees the calendar as everybody sees it -- every sport, every country --
and many leave right there, never learning that the site can be fitted to them. So the page says
so, once, in a single line under the menu:

* not signed in -- sign in, on every page, and it cannot be closed;
* email not confirmed -- until it is, entering races, adding events and commenting are closed, so
  this one cannot be closed either;
* an entry an organizer refused -- no reminder but news, told until "Got it" (the maintainer, 2026-12-24);
* no calendar preferences -- only on the calendar, list and map, where they change what is shown;
* intervals.icu not connected -- only on one's own plan and progress in Training, which it fills (the maintainer,
  2026-12-26);
* no name, gender or date of birth -- what a race entry needs;
* only one way to sign in -- losing it locks the member out;
* no Strava link -- races that collect one take it from the entry.

The first that applies is shown, never two. A signed-in member may turn each reminder off for good,
one by one; it takes a deliberate click and a confirmation, because a hint closed by reflex is how
someone in Almaty ends up wondering why the calendar is full of races in Spain.

Keep this list in step with the site: a feature that starts depending on something the member sets
up gets a hint here, and one that stops depending on it loses its hint (see the shipping-changes
skill, "Setup hints stay current").
"""

from __future__ import annotations

from urllib.parse import urlencode

from django.conf import settings
from django.urls import reverse
from django.utils.html import format_html

from accounts.cabinet import Section

REFUSED_ENTRY = "refused_entry"
PREFERENCES = "preferences"
INTERVALS = "intervals"
REGISTRATION_DATA = "registration_data"
SIGNIN_METHODS = "signin_methods"
STRAVA = "strava"
#: Hints a member may turn off, in the order they are offered.
DISMISSIBLE = (PREFERENCES, INTERVALS, REGISTRATION_DATA, SIGNIN_METHODS, STRAVA)

# Where calendar preferences change what is shown.
_CALENDAR_PAGES = {"calendar", "calendar_list", "calendar_map"}
# Where the workouts and the rides intervals.icu gives are used.
_INTERVALS_PAGES = {"training_plan", "training_progress", "training_records"}
# Where the site hands the reader over to one of its apps, or back to the trainer's page on another tab.
_APP_PAGES = {
    "tracking_ride",
    "tracker_sign_in",
    "tracker_open",
    "virtual_ride_app_allow",
    "virtual_ride_app_open",
    "virtual_ride_signed_in",
}


def _url_name(request) -> str:
    match = getattr(request, "resolver_match", None)
    return (match.url_name or "") if match else ""


def on_account_page(request) -> bool:
    """Whether the page is under accounts/ -- sign-in, sign-up, the profile, a password reset, and the
    "continue with Google" step of each sign-in service.

    Matched by path rather than by route names, because allauth names the service pages after the
    service (google_login, strava_login...) and a new service must not slip past.
    """
    match = getattr(request, "resolver_match", None)
    if match is None:
        return False
    first, _, rest = (match.route or "").partition("/")
    route = rest if first in {code for code, _ in settings.LANGUAGES} else match.route or ""
    return route.startswith("accounts/")


def _coming_back(request, name: str) -> str:
    """The account page ``name``, sending the reader back to this page afterwards, filters and all; from an account
    page, where that one was to send them -- mostly nowhere. Its form sent back with a mistake holds the way in what
    was sent, no more in its address."""
    there = request.POST.get("next") or request.GET.get("next", "")
    page = there if on_account_page(request) else request.get_full_path()
    return f"{reverse(name)}?{urlencode({'next': page})}" if page else reverse(name)


def sign_in_url(request) -> str:
    return _coming_back(request, "account_login")


def sign_up_url(request) -> str:
    return _coming_back(request, "account_signup")


def _quiet_here(request) -> bool:
    """Pages where a hint would only repeat the page.

    The account pages: the hint would ask to sign in someone who is signing in, or point at the page
    it is on. The race entry form: it already names what the profile is missing, right above its
    button. The way into an app: one step, "Allow" or "Open the app", and the hint's button led away from it.
    """
    match = getattr(request, "resolver_match", None)
    return (
        on_account_page(request)
        or getattr(match, "view_name", "") == "registrations:register"
        or _url_name(request) in _APP_PAGES
    )


def _has_preferences(user) -> bool:
    return (
        user.preferred_directions.exists()
        or user.preferred_disciplines.exists()
        or user.preferred_locations.exists()
        or user.preferred_event_types.exists()
    )


def _intervals_would_fill(request) -> bool:
    """Whether the page is a part of the member's own Training, and intervals.icu, which feeds each, not connected."""
    from trainer import intervals
    from trainer.models import IntervalsConnection

    user = request.user
    return (
        _url_name(request) in _INTERVALS_PAGES
        and request.GET.get("member", "") in ("", str(user.pk))  # a mentor reads another's training there
        and intervals.available()
        and not IntervalsConnection.objects.filter(user=user).exists()
    )


def _has_registration_data(user) -> bool:
    return bool(user.first_name and user.last_name and user.gender and user.birth_date)


def _has_a_second_way_in(user) -> bool:
    from accounts.views import signin_method_count

    return signin_method_count(user) > 1


def _refused_entry(user) -> dict | None:
    from calendar_app.visibility import can_see
    from registrations.registering import unread_rejections

    entry = unread_rejections(user).select_related("competition").order_by("-pk").first()
    if entry is None:
        return None
    event = entry.competition
    # an event since hidden, or one by invitation that a refused entry no longer opens, is named without a link
    if can_see(user, event):
        page = reverse("competition_detail", args=[event.pk])
        name = format_html('<a href="{}" class="alert-link">{}</a>', page, event.title)
    else:
        name = event.title
    # "Your entry" is one's own: an added person's, someone else's typed in and a relay team's go by their names
    own = entry.virtual_member_id is None and (
        entry.display_name.casefold() == f"{user.last_name} {user.first_name}".casefold()
    )
    return {"key": REFUSED_ENTRY, "entry": entry, "event": name, "own": own}


def current_hint(request) -> dict | None:
    """The hint to show on this page, or None."""
    if _quiet_here(request):
        return None
    user = request.user
    if not user.is_authenticated:
        return {
            "key": "sign_in",
            # On the virtual ride signing in is about the rides, not the calendar (the maintainer, 2026-12-26).
            "ride": _url_name(request) == "virtual_ride",
            # Back to the page they were reading, filters and all.
            "login_url": sign_in_url(request),
            "signup_url": sign_up_url(request),
        }
    from accounts.access import needs_email_confirmation

    if needs_email_confirmation(user):
        return {"key": "confirm_email", "url": reverse("account_profile")}
    if refused := _refused_entry(user):
        return refused
    dismissed = set(user.dismissed_hints or [])
    checks = (
        (
            PREFERENCES,
            lambda: _url_name(request) not in _CALENDAR_PAGES or _has_preferences(user),
            f"{reverse('account_profile_edit')}#calendar-defaults",
        ),
        (
            INTERVALS,
            lambda: not _intervals_would_fill(request),
            f"{reverse('account_profile')}#service-intervals",
        ),
        (REGISTRATION_DATA, lambda: _has_registration_data(user), reverse("account_profile_edit")),
        (SIGNIN_METHODS, lambda: _has_a_second_way_in(user), f"{reverse('account_profile')}#{Section.SERVICES.value}"),
        (STRAVA, lambda: bool(user.strava_link), f"{reverse('account_profile_edit')}#strava-link"),
    )
    for key, is_done, url in checks:
        # Checked in order and lazily: the sign-in check reads the database, and most members never
        # get that far down the list on a given page.
        if key in dismissed or is_done():
            continue
        return {"key": key, "url": url, "dismissible": True}
    return None
