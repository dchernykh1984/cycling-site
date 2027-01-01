from http import HTTPStatus
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from allauth.account.adapter import get_adapter
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import SESSION_KEY
from django.contrib.auth.views import redirect_to_login
from django.http import Http404
from django.middleware.locale import LocaleMiddleware
from django.shortcuts import redirect, render, resolve_url
from django.utils import timezone, translation
from django.utils.cache import add_never_cache_headers
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import check_for_language, get_language_from_path

from cycling_site.storage import NoRoomOnDiskError


class LocaleFallbackMiddleware:
    """Activate the user's preferred language for every request.

    LocaleMiddleware reads the language from the LANGUAGE_COOKIE_NAME cookie
    (and Accept-Language) but knows nothing about our custom User.preferred_language
    field.  This middleware fills that gap: for authenticated users it overrides
    whatever LocaleMiddleware activated with the stored preference so the language
    stays consistent across devices and sessions.

    For anonymous users LocaleMiddleware already handles the cookie correctly, so
    no action is taken here.

    Additionally, when any view raises Http404, this middleware renders the
    custom 404.html template directly.  This bypasses Django's technical debug
    404 page so the real error page is shown in all environments including
    DEBUG=True.  Wagtail pages that do not exist in the active locale are
    intentionally left as 404: the knowledge index only lists articles in the
    current locale, so surfacing a foreign-locale article via fallback would
    show content the index page does not link to.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # A language prefix in the address is an explicit request for that language, and it wins:
        # /en/calendar/ has to be English even for a reader whose profile says Russian, or the
        # three addresses are not really three addresses and a crawler is served the wrong one.
        # The stored preference still decides which prefix an unprefixed URL redirects to.
        if hasattr(request, "user") and request.user.is_authenticated and not get_language_from_path(request.path_info):
            pref = request.user.preferred_language
            if pref and check_for_language(pref):
                translation.activate(pref)
                request.LANGUAGE_CODE = pref

        return self.get_response(request)

    def process_exception(self, request, exception):
        if not isinstance(exception, Http404):
            return None
        return render(request, "404.html", status=HTTPStatus.NOT_FOUND)


class SiteLocaleMiddleware(LocaleMiddleware):
    """LocaleMiddleware, minus the language redirect on addresses that have no language.

    With i18n_patterns in place, LocaleMiddleware answers any 404 by retrying the same path under
    a language prefix. That is what makes an unprefixed page redirect to the reader's own language,
    and it is exactly wrong for the API, the admin and uploaded files: a client asking for a
    competition that does not exist must be told 404, not sent to /ru/api/v1/... to be told the
    same thing one round trip later.
    """

    #: Addresses that are the same in every language, so a prefix means nothing there.
    LANGUAGE_FREE_PREFIXES = (
        "/api/v1/",
        "/admin/",
        "/django-admin/",
        "/documents/",
        "/media/",
        "/static/",
        "/i18n/",
    )

    def process_response(self, request, response):
        if request.path_info.startswith(self.LANGUAGE_FREE_PREFIXES):
            return response
        response = super().process_response(request, response)
        if self._is_language_redirect(request, response):
            # An address with no language of its own answers differently to every reader: the same
            # "/" sends one person to /ru/ and the next to /en/, off their cookie, their profile and
            # their Accept-Language. Carrying no cache directive at all, it is fair game for a
            # browser's heuristics -- and Safari keeps redirects and honours "Vary: Cookie" only in
            # part, so an iPhone that was sent to /en/ once goes on sending itself there long after
            # the reader has chosen Russian, until the cache is cleared by hand. Two readers have
            # reported exactly that. The choice is made per request; it must not be stored.
            #
            # Django's own never-cache headers rather than a hand-written "no-store": they say the
            # same thing in every dialect a cache might read -- no-cache, must-revalidate, private
            # and an Expires in the past alongside it -- and a browser this stubborn is exactly the
            # reader that needs to be told twice.
            add_never_cache_headers(response)
        return response

    @staticmethod
    def _is_language_redirect(request, response) -> bool:
        """Whether this response is the redirect that picks a language for an address without one."""
        if response.status_code not in (HTTPStatus.MOVED_PERMANENTLY, HTTPStatus.FOUND):
            return False
        if get_language_from_path(request.path_info):
            return False
        location = response.headers.get("Location", "")
        return bool(get_language_from_path(urlsplit(location).path))


class ReaderTimezoneMiddleware:
    """Show times in the reader's own zone (issue #344).

    The page's script stores the browser's IANA zone in a ``tz`` cookie; until it has (the very first
    page, a crawler) or when the value is not a zone, the site's ``TIME_ZONE`` stands.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            request.reader_timezone = ZoneInfo(request.COOKIES.get("tz", ""))
        except (ZoneInfoNotFoundError, ValueError):
            request.reader_timezone = None  # not known: a time is then shown once, where it happens
            timezone.deactivate()
        else:
            timezone.activate(request.reader_timezone)
        return self.get_response(request)


class SignedOutMiddleware:
    """Keep a reader who signs out on the page they were on, unless a guest may not open it.

    The header's sign-out form names its page as `next`. A page for members only -- the profile, an
    organizer's tools, their own event still under review -- would then meet the new guest with the
    sign-in form, a refusal or a "not found". So signing out leaves a mark for a minute, and the first
    page asked for with it, if it is shut to guests, gives way to the home page.
    """

    COOKIE = "signed_out"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        was_member = request.user.is_authenticated
        response = self.get_response(request)
        if was_member and not request.user.is_authenticated:
            response.set_cookie(self.COOKIE, "1", max_age=60, httponly=True, samesite="Lax")
        elif request.COOKIES.get(self.COOKIE):
            if request.method == "GET" and self._shut_to_guests(response):
                # A "not found" is drawn before it gives way: what it showed -- "You have signed out" --
                # is for the home page to show.
                messages.get_messages(request).used = False
                response = redirect(get_adapter(request).get_logout_redirect_url(request))
                # Made for this reader only: a browser that kept it would send the member, signed in
                # again, from their profile to the home page.
                add_never_cache_headers(response)
            elif request.method == "GET" and "Location" in response and not request.user.is_authenticated:
                return response  # sent on, to the same page in their language: the mark is for the one they arrive at
            response.delete_cookie(self.COOKIE, samesite="Lax")
        return response

    @staticmethod
    def _shut_to_guests(response) -> bool:
        if response.status_code in (HTTPStatus.FORBIDDEN, HTTPStatus.NOT_FOUND):
            return True
        return urlsplit(response.get("Location", "")).path == resolve_url(settings.LOGIN_URL)


class SignInReturnMiddleware:
    """A button pressed after the session ended: sign in, then back to the page the button stood on.

    The sign-in is told the address that asked for it. A button's own address opens nothing -- the reader
    signed in and met an empty page (405) --, so a form sent names its page instead.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.method == "POST" and self._asks_to_sign_in_for(request, response):
            page = request.headers.get("Referer", "")
            if url_has_allowed_host_and_scheme(page, {request.get_host()}, require_https=request.is_secure()):
                parts = urlsplit(page)
                return redirect_to_login(f"{parts.path}?{parts.query}" if parts.query else parts.path)
        return response

    @staticmethod
    def _asks_to_sign_in_for(request, response) -> bool:
        """A sign-in this very address asked for: not, say, the one a confirmed e-mail leads to."""
        to = urlsplit(response.get("Location", ""))
        return to.path == resolve_url(settings.LOGIN_URL) and parse_qs(to.query).get("next") == [
            request.get_full_path()
        ]


class KeptSignInMiddleware:
    """A sign-in lives SESSION_COOKIE_AGE from the member's last day here, not from the day they signed in: whoever came
    daily was signed out every fortnight all the same, and lost what they had typed (audit, 2026-12-24).

    Written once a day and by pages alone: a request of a page's script writes nothing, so two at once cannot undo each
    other's changes to the session.
    """

    KEY = "last_here"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        today = timezone.now().date().isoformat()
        if (
            response.get("Content-Type", "").startswith("text/html")
            and SESSION_KEY in request.session
            and request.session.get(self.KEY) != today
        ):
            request.session[self.KEY] = today  # a session changed is saved, and its cookie sent, for its whole age anew
        return response


class NoindexAccountPagesMiddleware:
    """Keep the account pages -- sign-in, sign-up, password reset, the profile -- out of search.

    They are the same few forms in three languages, with nothing a search should lead to, and an
    engine was filing /ru/accounts/signup/ among duplicates. Sent as a header, so it holds whatever
    template draws the page. A provider's own sign-in and its way back are named for the provider
    (``google_login``, ``strava_callback``), not ``account_``: told by their allauth view -- Google
    reached them from the sign-in page, ?next= and all, and filed them among duplicates (Search
    Console, 2026-12-23).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        match = getattr(request, "resolver_match", None)
        if match and (
            (match.url_name or "").startswith(("account_", "socialaccount_"))
            or getattr(match.func, "__module__", "").startswith("allauth.")
        ):
            response.setdefault("X-Robots-Tag", "noindex")
        return response


class NoRoomOnDiskMiddleware:
    """An upload the media disk refused (cycling_site.storage) answers with a page that says so, 507, not a
    server error: the site's own forms ask first and say it on the form; this is for the rest -- Wagtail's
    admin, its images and documents."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if isinstance(exception, NoRoomOnDiskError):
            return render(request, "507.html", {"reason": str(exception)}, status=HTTPStatus.INSUFFICIENT_STORAGE)
        return None
