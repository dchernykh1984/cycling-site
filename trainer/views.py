import datetime
import re
from urllib.parse import parse_qsl, urlencode

from allauth.socialaccount.adapter import get_adapter
from allauth.socialaccount.providers.base import AuthProcess
from allauth.socialaccount.providers.strava.provider import StravaProvider
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_POST

from accounts.access import needs_email_confirmation, redirect_to_profile_for_email_confirmation

from . import intervals, services, strava
from .models import IntervalsConnection

# A gather form's values (js/group-ride.js mpRace) take a few hundred characters; anything longer is not one
GATHER_MAX_LENGTH = 4000  # trainer/protocol.py GATHER


@ensure_csrf_cookie
def virtual_ride(request):
    """The virtual ride: the trainer page (static/trainer/virtual-ride.html and its virtual-ride/ files) in a frame.

    The framed page saves rides and rides together through /api/v1/virtual-ride/ with the member's
    session, so it needs the CSRF cookie to send along -- set here even if nothing else on the page
    asked for it. The framed page is told the reader's language and, from a shared link, the group
    race to open.
    """
    query = {"lang": get_language()}
    group = request.GET.get("group", "")
    if re.fullmatch(r"[0-9]{1,12}", group):
        query["group"] = group
    query.update(_repeat_query(request))
    # a gather form the desktop app hands over (issue #618): the framed page reads and checks it, as it would the form
    gather = request.GET.get("gather", "")
    if 0 < len(gather) <= GATHER_MAX_LENGTH:
        query["gather"] = gather
    return render(
        request,
        "trainer/virtual_ride.html",
        {
            "meta_title": _("Virtual ride"),
            "meta_description": _("Ride virtual routes on an indoor trainer."),
            "trainer_query": urlencode(query),
            "releases_url": settings.DESKTOP_RELEASES_URL,
        },
    )


@login_required
def signed_in(request):
    """Where a guest's signing in ends, opened on a tab of its own by the trainer page that holds their ride
    (js/guest.js): the ride is on that page, which takes it from there once it is looked at again."""
    if needs_email_confirmation(request.user):
        return redirect_to_profile_for_email_confirmation(request)
    return render(request, "trainer/signed_in.html", {"meta_title": _("Virtual ride")})


def _repeat_query(request) -> dict[str, str]:
    """An event tied to a virtual ride, repeated here with a ride of its own (issue #613, calendar_app.repeat): for the
    framed page to fill its gather form from the original's ride, start it on the copy's day and name the event. Only
    an event within the reader's reach -- one they may open, or edit -- that they may repeat; the ride and the start as
    the event's "Repeat" gave them. A participant whose day of copies is used up is told so before gathering a ride
    for a copy the event's form would refuse (the review, 2026-12-10), and the page repeats nothing."""
    from calendar_app import repeat
    from calendar_app.models import Competition

    pk, ride, start = (request.GET.get(name, "") for name in ("repeat", "ride", "start"))
    if not request.user.is_authenticated or not re.fullmatch(r"[0-9]{1,12}", pk):
        return {}
    event = Competition.objects.select_related("submitted_by").filter(pk=int(pk), is_deleted=False).first()
    if event is None or not repeat.within_reach(request.user, event) or not repeat.may_repeat(request.user, event):
        return {}
    over = repeat.day_cap_refusal(request.user) if repeat.original_of(event, request.user) is not None else None
    if over:
        messages.error(request, over)
        return {}
    # and whose copy the member already has on the ride's day at its time: told before a second ride is gathered for a
    # copy the event's form would refuse (the review, 2026-12-11)
    at = _ride_start(start, event)
    existing = at and repeat.same_day(
        request.user, repeat.titles_of(event), event.location_id, at.date(), at.time().replace(second=0, microsecond=0)
    )
    if existing:
        messages.error(request, repeat.exists_text(existing))
        return {}
    query = {"repeat": str(event.pk), "repeat_title": event.title}
    if re.fullmatch(r"[0-9]{1,12}", ride):
        query["ride"] = ride
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(T[0-9:.]+([+-][0-9]{2}:[0-9]{2}|Z)?)?", start):
        query["start"] = start
    return query


def _ride_start(value: str, event) -> datetime.datetime | None:
    """The start a "Repeat" link names (calendar_app.repeat.ride_url), on the clock at the event's place; None for a
    day alone or none."""
    if "T" not in value:
        return None
    try:
        moment = datetime.datetime.fromisoformat(value)
    except ValueError:
        return None
    zone = event.timezone
    return moment.replace(tzinfo=zone) if moment.tzinfo is None else moment.astimezone(zone)


def _services_card(service: str) -> str:
    """The service's row on the profile's card of connected services."""
    return f"{reverse('account_profile')}#service-{service}"


@login_required
def strava_connect(request):
    """Send the member to Strava, through allauth, to connect it for everything the site does with Strava: signing
    in, uploading their virtual rides and the live segments -- one connection (the maintainer, 2026-12-05), the grant
    kept as allauth brings it back (``accounts.adapters``, ``strava.keep``). Strava's page is shown every time, its
    boxes too (``SOCIALACCOUNT_CONNECT_AUTH_PARAMS``): connecting again is how a member gives a permission added
    since, and they see whose Strava it is. The trainer page's links come here too, one still saying ``?segments=1``.
    """
    if not strava.available():
        raise Http404
    back = request.GET.get("next", "")
    if not url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        back = _services_card(StravaProvider.id)
    provider = get_adapter(request).get_provider(request, StravaProvider.id)
    asked = dict(parse_qsl(settings.SOCIALACCOUNT_CONNECT_AUTH_PARAMS.get(StravaProvider.id, "")))
    return provider.redirect(request, AuthProcess.CONNECT, next_url=back, auth_params=asked)


@sensitive_post_parameters("api_key")
@login_required
@require_POST
@sensitive_variables("key")
def intervals_connect(request):
    """The member's own API key: checked with intervals.icu, then kept sealed and never shown again."""
    if needs_email_confirmation(request.user) or not intervals.available():
        raise Http404
    key = request.POST.get("api_key", "")[:200]
    try:
        intervals.connect(request.user, key)
    except intervals.TooManyTriesError:
        messages.error(request, _("Too many keys tried in a row: wait a few minutes, then give yours again."))
    except intervals.IntervalsError as exc:
        # the reason itself is English, for the logs and the API: the member reads what to do next
        if exc.revoked or not key.strip():
            messages.error(request, _("intervals.icu does not accept this key. Check it and try again."))
        else:
            messages.error(request, _("intervals.icu could not check the key just now. Try connecting again later."))
    else:
        messages.success(request, _("intervals.icu is connected."))
    return redirect(_services_card("intervals"))


@login_required
@require_POST
def services_resend(request, service: str):
    """The member's "Send again" beside a service on the profile's card: what it refused gets the site's tries anew,
    and what waits goes now (``trainer.services``, ``trainer.sending``)."""
    if service not in services.SERVICES:
        raise Http404
    done = services.again(request.user, service)
    if done is services.Again.SENT:
        messages.success(request, _("Your rides that wait for it are being sent now."))
    elif done is services.Again.TOO_SOON:
        messages.info(request, _("Your rides are on their way already: send them again in a minute."))
    else:
        messages.error(request, _("Connect the service in your profile first"))
    return redirect(_services_card(service))


@login_required
@require_POST
def intervals_disconnect(request):
    connection = IntervalsConnection.objects.filter(user=request.user).first()
    if connection is not None:
        intervals.disconnect(connection)
    messages.success(request, _("intervals.icu is disconnected: the key is deleted from this site."))
    return redirect(_services_card("intervals"))
