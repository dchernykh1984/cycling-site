"""The page where a member lets the desktop app ride for them (issue #618, FR-DSK-010): the app opens it in the system
browser with its loopback address, a PKCE challenge and its installation; "Allow" sends the app a one-time code."""

import re
from functools import wraps
from urllib.parse import urlencode

from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import reverse, translate_url
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from accounts.access import (
    confirm_email_context,
    needs_email_confirmation,
    redirect_to_profile_for_email_confirmation,
)
from accounts.cabinet import Section
from stats.robots import is_phone
from trainer import app_tokens
from trainer.models import AppToken

# link: the app has an address of its own (app_tokens.APP_SCHEME); the apps before 2027 name none
FIELDS = ("redirect_uri", "state", "code_challenge", "code_challenge_method", "installation", "name", "link")
STATE_MAX_LENGTH = 200


def _asked(params) -> dict | None:
    """What the app asks, checked strictly: its loopback address, an S256 challenge, its installation; else None."""
    asked = {key: params.get(key, "") for key in FIELDS}
    good = (
        app_tokens.loopback(asked["redirect_uri"])
        and asked["code_challenge_method"] == "S256"
        and app_tokens.CHALLENGE.fullmatch(asked["code_challenge"])
        and app_tokens.INSTALLATION.fullmatch(asked["installation"])
        and len(asked["state"]) <= STATE_MAX_LENGTH
    )
    return asked if good else None


def _in_safari(request) -> bool:
    """Safari on a Mac, and the browsers that are it inside: they alone name a Version beside Safari."""
    agent = request.headers.get("User-Agent", "")
    return all(mark in agent for mark in ("Macintosh", "Version/", "Safari/"))


def _in_the_readers_language(view):
    """The app opens its page in its own language, the computer's until somebody has signed in there (#822): the page
    goes on in the reader's -- the one a member keeps on the site, else the one picked in this browser, else the
    browser's own. Kept in no cache, as the site's other choices of a language: Safari holds on to such a redirect."""

    @never_cache
    @wraps(view)
    def shown(request):
        tried = [getattr(request.user, "preferred_language", ""), request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME)]
        tried += re.findall(r"(?:^|,)\s*([a-z]+)", request.headers.get("Accept-Language", "").lower())
        language = next((code for code in tried if code in dict(settings.LANGUAGES)), get_language())
        here = request.get_full_path()
        theirs = translate_url(here, language)
        return redirect(theirs) if request.method == "GET" and theirs != here else view(request)

    return shown


@_in_the_readers_language
@login_required
def app_allow(request):
    asked = _asked(request.POST if request.method == "POST" else request.GET)
    if asked is None:
        return render(request, "trainer/app_allow.html", {"meta_title": _("Desktop app"), "refused": True}, status=400)
    here = request.get_full_path()
    page = {
        "meta_title": _("Desktop app"),
        "asked": asked,
        # signing out, then in as another member, back to this very page
        "switch_url": f"{reverse('account_login')}?{urlencode({'next': here})}",
    }
    if needs_email_confirmation(request.user):
        if EmailAddress.objects.filter(user=request.user, verified=True).exists():
            return redirect_to_profile_for_email_confirmation(request)  # a guest whose address is not what is missing
        # asked for here: in the profile nothing spoke of the app, and the way back to it was lost
        page |= confirm_email_context(request.user) | {"confirm": True, "back": here}
        return render(request, "trainer/app_allow.html", page)
    if request.method == "POST":  # the site's CSRF middleware has checked the form
        back = asked["redirect_uri"]
        # the app answers this browser with a page of its own, in the language of this one
        known = {"state": asked["state"], "lang": get_language()}
        if "allow" not in request.POST:
            return HttpResponseRedirect(f"{back}?{urlencode({'error': 'access_denied', **known})}")
        code = app_tokens.issue_code(
            request.user,
            redirect_uri=back,
            challenge=asked["code_challenge"],
            installation=asked["installation"],
            name=asked["name"][:80],
        )
        answer = urlencode({"code": code, **known})
        if not (asked["link"] and _in_safari(request)):
            return HttpResponseRedirect(f"{back}?{answer}")
        # by the app's own address, from a page that stays and offers the loopback one too
        page |= {"link": f"{app_tokens.APP_SCHEME}:/callback?{answer}", "loopback": f"{back}?{answer}"}
        return render(request, "trainer/app_back.html", page)
    # a letter's link read on a phone or a tablet leads here too, and they have no way to the app on a computer
    # shortcut: an iPad's Safari names itself a Mac's and is offered "Allow"; a script counting its touch points, once
    # somebody meets it
    agent = request.headers.get("User-Agent", "")
    page |= {"handheld": is_phone(agent) or "Android" in agent, "safari": _in_safari(request)}
    return render(request, "trainer/app_allow.html", page)


@login_required
@require_POST
def app_revoke(request, token_id: int):
    """The cabinet's "Revoke" by a desktop app: that computer's app stops riding for the member at once."""
    if AppToken.objects.filter(user=request.user, pk=token_id).delete()[0]:
        messages.success(request, _("The app on that computer no longer rides for you."))
    return redirect(f"{reverse('account_profile')}#{Section.VIRTUAL_RIDES}")


def _site_path(path: str) -> bool:
    """A path of this site and nothing else: no scheme or host, no protocol-relative or backslashed start."""
    return path.startswith("/") and not path.startswith(("//", "/\\")) and "\\" not in path and "\n" not in path


@login_required
def app_open(request):
    """A link the desktop app opens as its member (FR-DSK-008): on when the browser's session is that member's;
    otherwise the page says whose session it is, with a way to sign in as the app's member. ``next`` is a path of this
    site alone -- a full address, ``//host`` or ``/\\host`` goes to the cabinet instead."""
    target, member = request.GET.get("next", ""), request.GET.get("member", "")
    if not _site_path(target) or not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        target = reverse("account_profile")
    # a member's id in plain digits: str.isdigit takes a superscript two, and int() refuses it -- a 500 (review)
    if not re.fullmatch(r"[0-9]{1,12}", member) or int(member) == request.user.pk:
        return redirect(target)
    return render(
        request,
        "trainer/app_open.html",
        {
            "meta_title": _("Desktop app"),
            "member": member,
            # signing out, then in as the app's member, back to this very link
            "switch_url": f"{reverse('account_login')}?{urlencode({'next': request.get_full_path()})}",
            "target": target,
        },
    )
