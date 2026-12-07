"""The calendar's view a reader chose last -- the month or days, the list, the map -- and its address.

Each view keeps its URL's name in a cookie of the browser's own as it is drawn (``remember``); the links that lead to
the calendar from elsewhere on the site (its menu, its footer, the way back from an event) and the page after an event
is deleted take the reader to that view (``url``), the month's for one who never chose. A link straight to one view
still opens that view. A new event, once saved, opens its own page instead (issue #611).
"""

from django.urls import reverse

COOKIE = "cal_view"
VIEWS = ("calendar", "calendar_list", "calendar_map")
_DAYS = 365


def url(request) -> str:
    chosen = request.COOKIES.get(COOKIE)
    return reverse(chosen if chosen in VIEWS else VIEWS[0])


def remember(response, view: str):
    response.set_cookie(COOKIE, view, max_age=_DAYS * 86400, samesite="Lax")
    return response
