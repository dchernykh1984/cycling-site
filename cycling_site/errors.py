"""The page of an address that is not there (handler404 in cycling_site.urls)."""

from django.core.exceptions import BadRequest, SuspiciousOperation
from django.http import QueryDict, UnreadablePostError
from django.http.multipartparser import MultiPartParserError
from django.views import defaults


def page_not_found(request, exception):
    """Django's, for a form that cannot be read too: the page looks in it for its token and for where signing in leads
    back to, and a scanner's broken post to no page was a server error with a letter to the admins (2026-12-26)."""
    try:
        request.POST  # noqa: B018
    except (BadRequest, MultiPartParserError, SuspiciousOperation, UnreadablePostError):
        request.POST = QueryDict()
    return defaults.page_not_found(request, exception)
