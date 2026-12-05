"""What a ride takes to Strava and intervals.icu: its name -- the event it was ridden in, else its route --, an
invitation to ride on this site, its address, and the wind the ride was ridden in.

The words are in the language of the member who rode -- their choice in the profile, else the language
of the page they rode on (api/endpoints/virtual_ride.py) -- and the address is the virtual ride's page in
that language, so whoever follows it lands on a page in the rider's language. The club is named as the
settings name it, never here.

Strava takes no weather with an activity: its API has no field for it, and the weather it shows it looks up
itself for the ride's place and time -- a watch whose FIT file carries none still gets cloud, humidity and
wind. The wind of a ride goes into the description instead, and intervals.icu gets the same description.
"""

import math

from django.conf import settings
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext, gettext_noop
from wagtail.models import Site

from calendar_app.visibility import listed_events

from .live import events_of

# The eight points a wind blows from, clockwise from the north, as the trainer names them (text/<lang>.js, "wind.*").
WIND_FROM = (
    gettext_noop("from the north"),
    gettext_noop("from the north-east"),
    gettext_noop("from the east"),
    gettext_noop("from the south-east"),
    gettext_noop("from the south"),
    gettext_noop("from the south-west"),
    gettext_noop("from the west"),
    gettext_noop("from the north-west"),
)
KMH_PER_MS = 3.6


def _half_up(value: float) -> int:
    """Rounded as the trainer rounds (JavaScript's Math.round): Python's round() takes 0.5 to the even neighbour."""
    return math.floor(value + 0.5)


def club_name() -> str:
    """The short name the settings give the club, else its full one, else the site's own name."""
    named = settings.ORGANIZATION_SHORT_NAME or settings.ORGANIZATION_NAME
    if named:
        return named
    site = Site.objects.filter(is_default_site=True).first()
    return (site.site_name or "") if site else ""


def _language(user) -> str:
    for code in (user.preferred_language, translation.get_language()):
        try:
            return translation.get_supported_language_variant(code or "")
        except LookupError:
            continue
    return settings.LANGUAGE_CODE


def ride_name(ride) -> str:
    """The name of the member's ride: the event it was ridden in, in the member's language -- the one its race holds
    the timing of, else one made from its ride or race on the page, a coffee ride say; a published one the member may
    see, so neither an unpublished event nor a hidden or invite-only one closed to them names it, whatever their
    role -- else its route's."""
    title = ""
    if ride.group_id:
        group = ride.group
        events = sorted(
            listed_events(ride.user).filter(pk__in=events_of(group).values("pk")),
            key=lambda event: event.pk != group.competition_id,
        )
        if events:
            with translation.override(_language(ride.user)):
                title = str(events[0].title)
    return title or ride.route_name or ride.route


def invitation(user) -> str:
    """The invitation, then the virtual ride page's address."""
    with translation.override(_language(user)):
        page = settings.SITE_BASE_URL.rstrip("/") + reverse("virtual_ride")
        club = club_name()
        return f"{gettext('Ride with %(club)s!') % {'club': club}}\n{page}" if club else page


def wind_words(ride) -> str:
    """The wind the ride was ridden in, in the active language -- whole m/s as the trainer sets it, km/h as Strava
    shows its own wind, and the point it blew from -- or nothing for a ride without wind."""
    if not ride.wind_ms:
        return ""
    return gettext("Virtual wind: %(ms)s m/s (%(kmh)s km/h), %(from)s") % {
        "ms": _half_up(ride.wind_ms),
        "kmh": _half_up(ride.wind_ms * KMH_PER_MS),
        "from": gettext(WIND_FROM[_half_up(ride.wind_from_deg / 45) % len(WIND_FROM)]),
    }


def ride_description(ride) -> str:
    """The description of the member's ride: the invitation and its address, then the wind it was ridden in, if any."""
    with translation.override(_language(ride.user)):
        wind = wind_words(ride)
    invite = invitation(ride.user)
    return f"{invite}\n{wind}" if wind else invite
