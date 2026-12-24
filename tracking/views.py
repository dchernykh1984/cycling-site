"""Timing by tracks (issue #447): the event's settings page, and the rider's way into the tracker app."""

import math
from urllib.parse import quote, urlencode

import segno
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.safestring import mark_safe
from django.utils.translation import get_language, gettext
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from accounts.access import needs_email_confirmation, redirect_to_profile_for_email_confirmation
from accounts.cabinet import Section
from calendar_app.models import Competition
from calendar_app.visibility import can_manage_or_own, refusal
from cycling_site.articles import public
from cycling_site.setup_hints import sign_in_url
from cycling_site.storage import NO_ROOM, has_room
from knowledge.models import KnowledgeArticle
from locations.maps import point_links, start_point
from registrations.models import CompetitionRegistration, RegistrationCategory
from trainer.app_tokens import CHALLENGE

from . import access, files, keys, shown, watch
from . import help as calls
from .forms import TrackingSettingsForm, gate_dict
from .models import (
    Audience,
    EventTracking,
    FileState,
    Gate,
    GateKind,
    HelpCall,
    SourceKind,
    Track,
    TrackerAccount,
    TrackerKey,
    TrackSource,
)


@login_required
def settings_page(request, pk: int):
    competition = get_object_or_404(Competition, pk=pk, is_deleted=False)
    if not can_manage_or_own(request.user, competition):
        raise refusal(request.user, competition)
    tracking = EventTracking.objects.filter(competition=competition).first() or EventTracking(competition=competition)
    if request.method == "POST":
        form = TrackingSettingsForm(request.POST, instance=tracking)
        if form.is_valid():
            with transaction.atomic():
                form.save()
            messages.success(request, gettext("Saved."))
            return redirect("tracking_settings", competition.pk)
    else:
        form = TrackingSettingsForm(instance=tracking)
    gates = Gate.objects.filter(tracking__competition=competition).prefetch_related("categories")
    riders = _watch_rows(tracking)
    entered, no_phone = watch.without_phone(tracking) if tracking.pk and tracking.enabled else (0, [])
    categories = RegistrationCategory.objects.filter(competition=competition).order_by("pk")
    return render(
        request,
        "tracking/settings.html",
        {
            "competition": competition,
            "form": form,
            "editors_only": Audience.EDITORS,
            "meta_title": gettext("Timing by tracks"),
            "guide": _guide(),
            "gates_data": {
                "api": f"/api/v1/competitions/{competition.pk}/tracking/gates",
                "centre": _centre(competition),
                "gates": [gate_dict(gate) for gate in gates],
            },
            "categories": categories,
            "gate_kinds": GateKind.choices,
            "link": link_of(request, tracking) if tracking.pk else "",
            "watch": riders,
            "entered": entered,
            "with_phone": entered - len(no_phone),
            "no_phone": no_phone,
            "without_bib": sum(rider["registration"] is not None and not rider["bib"] for rider in riders),
            "calls": _calls_with_links(tracking),
            "entries": CompetitionRegistration.objects.filter(
                competition=competition, is_rejected=False, user__isnull=False
            ).order_by("last_name", "first_name"),
        },
    )


def _guide() -> str:
    """The site's own article on timing by tracks in the page's language, where it is published."""
    slug = settings.TRACKING_GUIDES.get(get_language(), "")
    article = public(KnowledgeArticle.objects.filter(slug=slug)).first()
    return article.get_absolute_url() if article is not None else ""


def _centre(competition) -> list[float] | None:
    """Where the gates' map opens: the event's start, else its place; nothing else is assumed (principle VI)."""
    place = competition.location
    point = start_point(place)
    if point is None and place is not None and place.lat is not None and place.lng is not None:
        point = (place.lat, place.lng)
    return [float(point[0]), float(point[1])] if point is not None else None


def assetlinks(request):
    """Android's Digital Asset Links for the tracker app: the site's tracker links open it (R2)."""
    if not (settings.TRACKER_APP_PACKAGE and settings.TRACKER_APP_CERT_SHA256):
        raise Http404
    statement = {
        "relation": ["delegate_permission/common.handle_all_urls"],
        "target": {
            "namespace": "android_app",
            "package_name": settings.TRACKER_APP_PACKAGE,
            "sha256_cert_fingerprints": settings.TRACKER_APP_CERT_SHA256,
        },
    }
    return JsonResponse([statement], safe=False)


# -- The rider's way into the app (R2, FR-011) -------------------------------------------------------------------------


def _private(response):
    """A page carrying a code: kept by no cache, named to no other site, listed by no search engine. The site itself is
    told where a form came from: with no referrer at all a browser sends a form's ``Origin`` as ``null``, and the CSRF
    check refused the app's sign-in (the maintainer's phone, 2026-12-20)."""
    response["Referrer-Policy"] = "same-origin"
    response["X-Robots-Tag"] = "noindex"
    return response


def _links(request, code: str, state: str = "") -> dict:
    """The tracker's link for a code -- with the app's own sign-in, its ``state`` too --, and the way to hand it to the
    app on an explicit tap: an Android intent address naming the app, with the link itself where the app is not
    installed (contracts/tracker-api.md)."""
    path = reverse("tracker_open") + "?" + urlencode({"code": code} | ({"state": state} if state else {}))
    link = request.build_absolute_uri(path)
    app = link
    if settings.TRACKER_APP_PACKAGE:
        app = (
            f"intent://{request.get_host()}{path}#Intent;scheme=https;package={settings.TRACKER_APP_PACKAGE};"
            f"S.browser_fallback_url={quote(link, safe='')};end"
        )
    return {"link": link, "app_link": app, "download": settings.TRACKER_APP_DOWNLOAD_URL}


def _qr(link: str):
    """The address as a QR code a phone's camera reads from the screen: an inline SVG, black on white whatever the
    skin, its quiet zone around it, as a scanner needs (FR-011)."""
    svg = segno.make_qr(link).svg_inline(scale=1, border=4, dark="#000", light="#fff", omitsize=True)
    return mark_safe(svg)  # noqa: S308 -- segno's own markup: the address is only in its squares


def _entry(request, entries: list[CompetitionRegistration]) -> CompetitionRegistration | None:
    chosen = request.POST.get("entry", "")
    return next((entry for entry in entries if str(entry.pk) == chosen), None)


@never_cache
@login_required
@require_POST
def ride(request, pk: int):
    """The event page's "Link the phone to the entry": a code for the member's chosen entry, handed to the app."""
    competition = get_object_or_404(Competition, pk=pk)
    entry = _entry(request, keys.sending_entries(request.user, competition))
    if entry is None:
        raise refusal(request.user, competition)
    code = keys.issue_code(request.user, entry)
    links = _links(request, code)
    context = {"entry": entry, "another_phone": True, "meta_title": gettext("Link the phone to the entry")}
    context |= links | {"qr": _qr(links["link"])}
    return _private(render(request, "tracking/hand_over.html", context))


@never_cache
@login_required
def sign_in(request):
    """The app's own sign-in (R2): the member chooses one of their entries, and the app gets its code by PKCE."""
    challenge = request.GET.get("challenge", "")
    installation = request.GET.get("installation", "")
    state = request.GET.get("state", "")
    if not (
        CHALLENGE.fullmatch(challenge) and keys.INSTALLATION.fullmatch(installation) and keys.STATE.fullmatch(state)
    ):
        return HttpResponseBadRequest(gettext("This sign-in was not begun by the tracker app."))
    if request.GET.get(keys.ACCOUNT_SIGN_IN) == "1":
        return _account_sign_in(request, challenge, state)
    entries = keys.sending_entries(request.user)
    title = gettext("Link the phone to the entry")
    if request.method == "POST":
        entry = _entry(request, entries)
        if entry is not None:
            code = keys.issue_code(request.user, entry, challenge=challenge)
            context = {"entry": entry, "another_phone": False, "meta_title": title}
            return _private(render(request, "tracking/hand_over.html", context | _links(request, code, state)))
    return _private(render(request, "tracking/sign_in.html", {"entries": entries, "meta_title": title}))


def _account_sign_in(request, challenge: str, state: str):
    """The app's sign-in to the member's account (the maintainer, 2026-12-20): what it will do, and its code on the
    member's "Allow" alone -- a page another site opens in the member's browser gets none. A member whose address
    is not confirmed is sent to confirm it first, as the desktop app's sign-in does (review)."""
    if needs_email_confirmation(request.user):
        return redirect_to_profile_for_email_confirmation(request)
    title = gettext("The tracker app")
    if request.method == "POST":
        code = keys.issue_account_code(request.user, challenge)
        context = {"entry": None, "another_phone": False, "meta_title": title}
        return _private(render(request, "tracking/hand_over.html", context | _links(request, code, state)))
    # "Not you?" signs out, then asks the other member to sign in and brings them back to this very request
    context = {"meta_title": title, "switch_url": sign_in_url(request)}
    return _private(render(request, "tracking/sign_in_account.html", context))


@never_cache
def tracker_open(request):
    """Where the tracker's link lands when the app did not take it: what to do, and the app's way once more."""
    code = request.GET.get("code", "")
    state = request.GET.get("state", "")
    state = state if keys.STATE.fullmatch(state) else ""
    context = {
        "meta_title": gettext("The tracker app"),
        "download": settings.TRACKER_APP_DOWNLOAD_URL,
        "from_app": bool(state),
    }
    context |= _links(request, code, state) if code else {}
    return _private(render(request, "tracking/open.html", context))


@login_required
@require_POST
def revoke_key(request, key_id: int):
    """The cabinet's "Revoke" by a tracker phone: it sends for the member no more."""
    key = TrackerKey.objects.filter(user=request.user, pk=key_id, revoked_at__isnull=True).first()
    if key is not None:
        keys.revoke(key)
        messages.success(request, gettext("That phone no longer sends your tracks."))
    return redirect(f"{reverse('account_profile')}#{Section.TRACKER_PHONES}")


@login_required
@require_POST
def revoke_account(request, account_id: int):
    """The cabinet's "Revoke" by a phone signed in to the account: it lists the member's entries and gets their keys
    no more; the keys it got stay, each listed and taken back by itself."""
    found = TrackerAccount.objects.filter(user=request.user, pk=account_id).first()
    if found is not None:
        found.delete()
        messages.success(request, gettext("That phone is signed out of your account."))
    return redirect(f"{reverse('account_profile')}#{Section.TRACKER_PHONES}")


@never_cache
def invite(request, pk: int, key):
    """The event's secret link (FR-034): a signed-in reader let in from now on and sent to the event's page, the key
    gone from the address; one not signed in sent to sign in and back. Asks not to be indexed, names itself to no other
    site."""
    tracking = get_object_or_404(EventTracking, competition_id=pk, key=key, competition__is_deleted=False)
    if not request.user.is_authenticated:
        return _private(redirect(f"{reverse('account_login')}?{urlencode({'next': request.path})}"))
    if not access.let_in(request.user, tracking):
        raise Http404
    return _private(redirect("competition_detail", pk))


@login_required
@require_POST
def new_link(request, pk: int):
    """A new secret link: the old one opens nothing, and those who came by it see the riders no more."""
    competition = get_object_or_404(Competition, pk=pk, is_deleted=False)
    if not can_manage_or_own(request.user, competition):
        raise refusal(request.user, competition)
    tracking, _ = EventTracking.objects.get_or_create(competition=competition)
    tracking.replace_key()
    return redirect(f"{reverse('tracking_settings', args=[pk])}#tracking-link")


def link_of(request, tracking: EventTracking) -> str:
    return request.build_absolute_uri(reverse("tracking_invite", args=[tracking.competition_id, tracking.key]))


def riders_map(request, competition) -> dict | None:
    """What the event page's map needs for its riders' layer, or None where the asker sees no rider (R9, R11)."""
    tracking = EventTracking.objects.filter(competition=competition, enabled=True).first()
    if tracking is None:
        return None  # every event's page asks: the one query first
    seen = access.view(request.user, competition)
    if seen.level == access.Level.NONE:
        return None
    base = f"/api/v1/competitions/{competition.pk}/tracking"
    return {
        "positions": f"{base}/positions",
        "tracks": f"{base}/tracks/",
        "history": f"{base}/history",
        "gates": f"{base}/gates",
        "late_min": math.ceil(seen.delay_s / 60),  # half a minute late is late: never told as "as they ride"
        "moving_only": seen.moving_only,
        "silent_after_s": tracking.silent_after_s,
    }


def _edited(request, pk: int) -> Competition:
    competition = get_object_or_404(Competition, pk=pk, is_deleted=False)
    if not can_manage_or_own(request.user, competition):
        raise refusal(request.user, competition)
    return competition


@login_required
@require_POST
def watch_hide(request, pk: int, registration: int):
    """The watch's "Hide from readers" and "Show to readers" (R10)."""
    competition = _edited(request, pk)
    hidden = timezone.now() if request.POST.get("action") == "hide" else None
    Track.objects.filter(tracking__competition=competition, registration_id=registration).update(hidden_at=hidden)
    shown.ask(competition.pk)
    return redirect(f"{reverse('tracking_settings', args=[pk])}#tracking-watch")


@login_required
@require_POST
def watch_revoke(request, pk: int, key_id: int):
    """The watch's "Revoke" by a rider's phone: it sends for the rider no more."""
    competition = _edited(request, pk)
    key = TrackerKey.objects.filter(pk=key_id, registration__competition=competition, revoked_at__isnull=True).first()
    if key is not None:
        keys.revoke(key)
    return redirect(f"{reverse('tracking_settings', args=[pk])}#tracking-watch")


def _watch_rows(tracking: EventTracking) -> list[dict]:
    """The watch as the page shows it: the API's rows, with how long each rider has been silent in minutes."""
    rows = watch.riders(tracking) if tracking.pk else []
    for row in rows:
        row["silent_min"] = row["silent_s"] // 60 if row["silent_s"] is not None else None
        for file in row["files"]:
            file["reason_words"] = files.REASON_WORDS.get(file["reason"], "")
    return rows


@login_required
@require_POST
def help_answer(request, pk: int, call_id: int):
    """The settings page's "Mark answered" by a call for help (R12)."""
    competition = _edited(request, pk)
    call = HelpCall.objects.filter(pk=call_id, track__tracking__competition=competition).first()
    if call is not None:
        calls.answer(call, request.user)
    return redirect(f"{reverse('tracking_settings', args=[pk])}#tracking-help")


def _calls_with_links(tracking: EventTracking) -> list[dict]:
    """The event's calls as the page shows them: each place with its time, on the event's clock, and the map services
    the deployment offers."""
    rows = calls.of_event(tracking) if tracking.pk else []
    for row in rows:
        row["links"] = point_links(row["lat"], row["lon"], row["name"]) if row["lat"] is not None else []
        row["place_when"] = calls.clock(row["place_at"], tracking.competition.timezone, calls.PAGE_MOMENT)
        row["called_when"] = calls.clock(row["at"], tracking.competition.timezone, calls.PAGE_MOMENT)
    return rows


@login_required
@require_POST
def file_upload(request, pk: int):
    """The settings page's "Add a rider's track file" (FR-014): read in the background, as through the API."""
    competition = _edited(request, pk)
    chosen = request.POST.get("entry", "")
    entry = CompetitionRegistration.objects.filter(
        pk=int(chosen) if chosen.isascii() and chosen.isdigit() else 0,  # "\u00b2" is a digit int() refuses
        competition=competition,
        user__isnull=False,
        is_rejected=False,
    ).first()
    upload = request.FILES.get("file")
    back = redirect(f"{reverse('tracking_settings', args=[pk])}#tracking-watch")
    # every refusal says why: the page otherwise only comes back, with no row in the watch
    if entry is None or entry.user_id is None or upload is None:
        messages.warning(request, gettext("Choose a rider with an account and their file."))
        return back
    if upload.size is None or upload.size > files.MAX_BYTES:
        messages.warning(
            request, gettext("The file is over %(mb)d MB: it was not added.") % {"mb": files.MAX_BYTES // (1024 * 1024)}
        )
        return back
    if not has_room(upload.size):
        messages.warning(request, gettext(NO_ROOM))
        return back
    tracking, _ = EventTracking.objects.get_or_create(competition=competition)
    found, _ = Track.objects.get_or_create(tracking=tracking, registration=entry, defaults={"user_id": entry.user_id})
    files.take(found, upload, upload.name or "")
    return back


@login_required
@require_POST
def file_act(request, pk: int, file_id: int):
    """The watch's "Replace the track" (the organizer's yes for a file that differs) and "Drop the file"."""
    competition = _edited(request, pk)
    source = TrackSource.objects.filter(
        pk=file_id, kind=SourceKind.FILE, track__tracking__competition=competition
    ).first()
    if source is not None:
        if request.POST.get("action") == "replace" and source.file_state == FileState.DIFFERS:
            files.replace(source)
        elif request.POST.get("action") == "drop":
            files.drop(source)
    return redirect(f"{reverse('tracking_settings', args=[pk])}#tracking-watch")
