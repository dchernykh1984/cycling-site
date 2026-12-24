"""The site's own statistics over the API (issue #184): a person's browser saying it opened a page,
and the owners reading what the statistics page shows, the server's resources included."""

import datetime
import logging
from http import HTTPStatus
from urllib.parse import urlsplit

from django.db import DatabaseError
from ninja import Field, Router, Schema, Status
from ninja.errors import HttpError

from accounts import roles
from api.auth import ApiTokenAuth
from cycling_site import system
from stats import counting, disk_usage, report
from stats.robots import robot

logger = logging.getLogger(__name__)
auth = ApiTokenAuth()
router = Router(tags=["stats"])


class HitIn(Schema):
    # A tally keeps a key's first characters (stats.counting.add): a long address is cut, not refused.
    path: str = Field(max_length=2000)
    referrer: str = Field("", max_length=2000)


class ChartPointOut(Schema):
    """What a line does not count is left out."""

    at: datetime.date | str  # its bucket's first day, or an hour of one day: "14:00"
    views: int
    visits: int = 0
    actions: int = 0


class NamedVisitsOut(Schema):
    name: str
    visits: int


class NamedViewsOut(Schema):
    name: str
    views: int


class PageViewsOut(Schema):
    path: str
    title: str  # of an event, an article or a news item; else empty
    views: int


class PeopleStatisticsOut(Schema):
    views: int
    visits: int
    views_per_visit: float | None
    series: list[ChartPointOut]
    pages: list[PageViewsOut]
    sources: list[NamedVisitsOut]
    devices: list[NamedVisitsOut]
    languages: list[NamedViewsOut]


class RobotKindOut(Schema):
    kind: str
    views: int


class RobotOut(RobotKindOut):
    name: str


class RobotStatisticsOut(Schema):
    views: int
    series: list[ChartPointOut]
    kinds: list[RobotKindOut]
    names: list[RobotOut]


class TeamMemberOut(Schema):
    name: str
    views: int
    actions: int


class TeamStatisticsOut(Schema):
    views: int
    actions: int
    series: list[ChartPointOut]
    members: list[TeamMemberOut]


class NewcomerOut(Schema):
    name: str
    joined: datetime.datetime


class LongestRiderOut(Schema):
    name: str
    seconds: int
    rides: int


class SiteStatisticsOut(Schema):
    members: int
    new_members: int
    signed_in: int
    strava: int
    new_strava: int
    events_added: int
    events_approved: int
    events_pending: int
    registrations: int
    rides: int
    newcomers: list[NewcomerOut]
    riders: list[LongestRiderOut]


class DiskSpaceOut(Schema):
    total: int
    used: int
    free: int
    percent: float | None


class DatabaseSizeOut(Schema):
    size: int | None


class ServerShareOut(Schema):
    """Bytes of memory, or processors."""

    used: float | int | None
    limit: float | int | None
    percent: float | None


class ServerOut(Schema):
    disk: DiskSpaceOut
    database: DatabaseSizeOut
    memory: ServerShareOut
    cpu: ServerShareOut


class EventFilesOut(Schema):
    id: int
    title: str
    deleted: bool
    bytes: int


class MemberFilesOut(Schema):
    id: int
    name: str
    bytes: int


class LargestFilesOut(Schema):
    events: list[EventFilesOut]
    people: list[MemberFilesOut]


class StatisticsOut(Schema):
    period: str
    start: datetime.date
    end: datetime.date
    bucket: str  # what a chart's point stands for: "hour", "day", "week" or "month"
    people: PeopleStatisticsOut
    bots: RobotStatisticsOut
    team: TeamStatisticsOut
    site: SiteStatisticsOut
    system: ServerOut
    disk: LargestFilesOut


def _from_our_page(request) -> bool:
    """Sent by a page of this site, as browsers mark it: never by another site's page."""
    if request.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
        return False
    origin = request.headers.get("Origin")
    return origin is None or urlsplit(origin).netloc == request.get_host()


@router.post("/hit", auth=None, response={HTTPStatus.NO_CONTENT: None}, summary="A browser opened a page")
def hit(request, payload: HitIn):
    """How people are counted: the page's own script (static/js/cycling_site.js) says it was opened. A
    robot can call itself a browser, but seldom runs scripts. Whatever does not look like a person on one
    of our pages is dropped without a word -- the browser does not wait for the answer."""
    user_agent = request.headers.get("User-Agent", "")
    if (
        _from_our_page(request)
        and user_agent.strip()
        and robot(user_agent) is None
        and not counting.is_team(request.user)
    ):
        try:
            counting.count_person(payload.path, payload.referrer, user_agent, request.get_host())
        except DatabaseError:  # logged, not answered with a 500 that mails the maintainer for every page
            logger.exception("a page view could not be counted")
    return Status(HTTPStatus.NO_CONTENT, None)


@router.get(
    "/", response=StatisticsOut, exclude_unset=True, auth=auth, summary="What the owners' statistics page shows"
)
def statistics(request, period: str = report.DEFAULT_PERIOD):
    """The numbers of the statistics page for a period: today, week, month, quarter, ytd, year or all; and
    under ``system`` the server's disk, database, memory and processor as they are now, whatever the
    period (bytes and processors, null where the system does not say); under ``disk`` the events whose files
    take the most of the media disk and the members who take the most -- their events' files, their gallery photos,
    their virtual rides' tracks -- largest first (bytes, stats.disk_usage). Under ``site.riders`` the members who rode
    the virtual ride the longest in the period: their rides' time (seconds) and how many, the longest first."""
    if not roles.at_least(request.auth, roles.SEE_SITE_STATS):
        raise HttpError(HTTPStatus.FORBIDDEN, "Only the site's owners read its statistics")
    return {**report.build(period), "system": system.read(), "disk": disk_usage.tops()}
