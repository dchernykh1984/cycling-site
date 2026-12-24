"""The page of a form the site refused for its token (settings.CSRF_FAILURE_VIEW)."""

from http import HTTPStatus

from django.middleware.csrf import REASON_NO_CSRF_COOKIE
from django.shortcuts import render
from django.utils.http import url_has_allowed_host_and_scheme


def refused(request, reason=""):
    """Signing in gives the browser a new token, so a form opened before it, in another tab, is refused: the page says
    so, or that the browser keeps no cookies, and leads back to the page the form stood on, opened anew."""
    page = request.headers.get("Referer", "")
    ours = url_has_allowed_host_and_scheme(page, {request.get_host()}, require_https=request.is_secure())
    context = {"no_cookies": reason == REASON_NO_CSRF_COOKIE, "page": page if ours else ""}
    return render(request, "403_csrf.html", context, status=HTTPStatus.FORBIDDEN)
