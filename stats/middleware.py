"""Counting the pages robots and the team are sent (issue #184).

People count themselves: their browser runs the page's script, which tells the site it opened the
page (api.endpoints.stats). A robot can call itself a browser, but it seldom runs scripts. Robots are
counted here, by what their User-Agent says they are, and so are the owners' and admins' own pages.
"""

import logging
import time
from http import HTTPStatus

from django.db import DatabaseError

from calendar_app import uploads
from cycling_site.middleware import SiteLocaleMiddleware
from stats import counting, disk
from stats.models import Tally
from stats.robots import UNCOUNTED, robot

logger = logging.getLogger(__name__)


def _a_page(request, response) -> bool:
    """A page somebody opened: an HTML answer to GET, outside the API, the admin and the files."""
    return (
        request.method == "GET"
        and response.status_code == HTTPStatus.OK
        and not response.streaming
        and response.get("Content-Type", "").startswith("text/html")
        and not request.path_info.startswith(SiteLocaleMiddleware.LANGUAGE_FREE_PREFIXES)
    )


def count_page(request) -> None:
    user_agent = request.headers.get("User-Agent", "")
    # A request that names nothing is nobody we can say anything about.
    if not user_agent.strip() or user_agent.startswith(UNCOUNTED):
        return
    if counting.is_team(request.user):
        counting.add((Tally.Dimension.VIEWS, Tally.Audience.TEAM), (Tally.Dimension.TEAM, str(request.user.pk)))
        return
    found = robot(user_agent)
    if found:
        counting.add((Tally.Dimension.VIEWS, Tally.Audience.BOTS), (Tally.Dimension.BOT, ":".join(found)))


class CountingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if _a_page(request, response):
            try:
                count_page(request)
            except DatabaseError:  # statistics never cost anybody the page
                logger.exception("a page view could not be counted")
        return response


#: How often a web process looks at the media disk for its warning; the letter itself goes once a day (stats.disk).
DISK_LOOK_SECONDS = 3600


class DiskWarningMiddleware:
    """An hour of a process's requests apart, a look at the media disk, and below the warning mark the day's letter
    (stats.disk). The site is asked something every day -- the nightly deploy asks its version at least -- so the
    letter comes every day there is little room, whether anything is uploaded or not."""

    looked: float | None = None  # when this process last looked (time.monotonic)

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        now = time.monotonic()
        if DiskWarningMiddleware.looked is None or now - DiskWarningMiddleware.looked >= DISK_LOOK_SECONDS:
            DiskWarningMiddleware.looked = now
            # each on its own: neither costs a reader their page, nor keeps the other from being done
            try:
                uploads.prune()  # files picked on an event's form that no save took in a day leave the disk
            except Exception:
                logger.exception("Could not clear the uploads no save took")
            try:
                disk.warn_if_low()
            except Exception:
                logger.exception("Could not look at the media disk's room")
        return self.get_response(request)
