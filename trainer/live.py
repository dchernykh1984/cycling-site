"""Riding together: who is on the trainer page now, open group races, and the riders next to you.

The page polls the site about once a second while riding and every few seconds while setting up,
sending its own state and getting the others back. Nothing here needs a socket server or a shared
cache: the rows live in the database and go stale on their own.
"""

from datetime import UTC, datetime, timedelta

from django.db.models import Q
from django.utils import timezone

from accounts import roles
from calendar_app.models import Competition

from . import race
from .models import GroupRide, GroupRideMember, LiveRider, VirtualRide

# A row not refreshed for this long belongs to someone who closed the page.
ONLINE_SECONDS = 15
# A ride or race takes riders -- latecomers too -- until none of its riders has ridden it for OPEN_IDLE, and never
# after the day of its start and the DAYS_KEPT after it, the days its Discord room lasts (is_over): a page closed by a
# power cut stops sending and its rider counts as gone, so no ride stays open for ever. A rider's riding marks it at
# most every ACTIVE_EVERY.
OPEN_IDLE = timedelta(hours=2)
DAYS_KEPT = 1
ACTIVE_EVERY = timedelta(seconds=60)
# In any zone the days kept end a day after the start at least and two days after it at most.
# shortcut: a day of a clock change is an hour short or long, so is_over may say so an hour late; count the zone's
# hours if a race's end ever has to be exact.
KEPT_AT_LEAST = timedelta(days=DAYS_KEPT)
KEPT_AT_MOST = timedelta(days=DAYS_KEPT + 1)
MIN_START_DELAY_S = 20
MAX_START_DELAY_S = 3600
# A race gathered for a date and time may start up to a year ahead: an event on the calendar announces it.
MAX_AHEAD = timedelta(days=365)
# One host's races start at least this far apart: a rider rides one at a time.
RACE_GAP = timedelta(hours=1)
# How many races one host may have waiting: every member's lobby lists them all, every few seconds.
MAX_WAITING = 10
# How long before its coming a page may say it read the state it sends (js/group-ride.js): its way to the site and its
# reckoning of the site's clock. Said further back, or after it came, it is a page whose clock is not set by the
# site's yet, or set wrong.
SAMPLE_SLACK = timedelta(seconds=5)


def sample_time(at_ms: int | None, now: datetime) -> datetime:
    """When a rider's page read the state it sends, by the site's clock: the page's own word, Unix milliseconds,
    within SAMPLE_SLACK before ``now``, the moment it came; else that moment, as before pages said (tmp/tasks.txt
    task 7: counted from the coming, the others drew a rider the way to the site behind, and jerking with it)."""
    if at_ms is None:
        return now
    try:
        at = datetime.fromtimestamp(at_ms / 1000, tz=UTC)
    except (OverflowError, OSError, ValueError):
        return now
    return at if now - SAMPLE_SLACK <= at <= now else now


def online(now=None):
    """Who is on the page, in a steady order: each poll rewrites a row, and an unordered list reshuffles."""
    now = now or timezone.now()
    recent = LiveRider.objects.filter(updated_at__gte=now - timedelta(seconds=ONLINE_SECONDS))
    return recent.select_related("user", "group__competition").order_by("user_id")


def events_of(group: GroupRide):
    """The events the race is ridden in: the one it holds the timing of, and those made from it on the page."""
    return Competition.objects.filter(Q(virtual_races=group) | Q(virtual_ride=group.pk)).distinct()


def _held_by(events) -> Q:
    """The rides and races ``events`` hold: the one each is raced for, and the one each one's page opens."""
    return Q(competition__in=events) | Q(pk__in=events.filter(virtual_ride__isnull=False).values("virtual_ride"))


def closed_rides():
    """The rides and races an invite-only or hidden event holds -- a ride has one event at most -- theirs alone whom
    that event is open to (specs/716-invite-only-virtual-rides, FR-001). Asked each time, so an event closed or opened
    changes the next answer."""
    closing = Competition.objects.filter(Q(invite_only=True) | Q(is_hidden=True), is_deleted=False)
    return GroupRide.objects.filter(_held_by(closing))


def is_closed(group: GroupRide) -> bool:
    return closed_rides().filter(pk=group.pk).exists()


def zone_of(group: GroupRide, default=None):
    """The zone of the race's event's place; else ``default``, else the site's -- the zone its days are counted in."""
    event = events_of(group).select_related("location").first()
    return event.timezone if event is not None else default or timezone.get_default_timezone()


def is_over(group: GroupRide, now=None) -> bool:
    """The race is cancelled, or its start's day and the DAYS_KEPT after it are over: it takes nobody, its room goes."""
    if group.cancelled:
        return True
    now = now or timezone.now()
    if group.start_at > now - KEPT_AT_LEAST:
        return False
    zone = zone_of(group)
    started = timezone.localtime(group.start_at, zone).date()
    return timezone.localtime(now, zone).date() > started + timedelta(days=DAYS_KEPT)


def _open(now):
    """Still taking riders, as far as SQL tells (is_over narrows it): not cancelled, its days kept not past for sure,
    and started or ridden lately."""
    idle = now - OPEN_IDLE
    return Q(cancelled=False, start_at__gte=now - KEPT_AT_MOST) & (
        Q(start_at__gte=idle) | Q(last_active_at__gte=idle) | Q(last_start_at__gte=idle)
    )


def is_open(group: GroupRide, now=None) -> bool:
    now = now or timezone.now()
    return GroupRide.objects.filter(_open(now), pk=group.pk).exists() and not is_over(group, now)


def mark_ridden(group: GroupRide, now=None) -> None:
    """One of its riders rides it now: it stays open (at most one write a minute, whoever rides)."""
    now = now or timezone.now()
    GroupRide.objects.filter(pk=group.pk).filter(
        Q(last_active_at__isnull=True) | Q(last_active_at__lt=now - ACTIVE_EVERY)
    ).update(last_active_at=now)


def open_groups(now=None, pk=None) -> list[GroupRide]:
    """Rides and races taking riders -- those to come, and those started and still ridden (see _open) -- or the one
    ``pk`` names when it is one of them."""
    now = now or timezone.now()
    rows = GroupRide.objects.filter(_open(now))
    if pk is not None:
        rows = rows.filter(pk=pk)
    rows = (
        rows.select_related("host", "competition")
        .prefetch_related("memberships__user", "memberships__registration__category")
        .order_by("start_at")
    )
    return [g for g in rows if not is_over(g, now)]


# the kinds of group that ride with the free riders on their route: a ride together, and a workout together as one
# (specs/723-group-workouts); a race rides apart
SHARE_THE_ROAD = (GroupRide.Kind.RIDE, GroupRide.Kind.PLAN)


def riders_beside(me: LiveRider, now=None):
    """The others a rider sees on the road -- and rides with: the ones they do not see are not there, nor their wake.

    A ride together and the free riders on its route see one another; a race's riders see their race alone, and no
    one else sees them -- so does a closed ride together's (closed_rides: specs/716-invite-only-virtual-rides); a race
    alone with bots or a workout sees no one. Within a race the page leaves out what its
    rules keep apart: another category riding apart, a time trial's others unless shown as ghosts (js/group-ride.js).
    """
    if me.status != LiveRider.Status.RIDE or not me.route:
        return LiveRider.objects.none()
    others = online(now).filter(status=LiveRider.Status.RIDE, route=me.route).exclude(user=me.user)
    # riders on another copy of the route do not see one another (issue #618, FR-DSK-016); a page that does not say
    # which copy it has sees, and is seen by, everyone as before
    if me.shape_fp:
        others = others.filter(Q(shape_fp="") | Q(shape_fp=me.shape_fp))
    free = Q(group__isnull=True, mode=VirtualRide.Kind.FREE)
    group = me.group
    if group is not None:
        if group.kind in SHARE_THE_ROAD and not is_closed(group):
            return others.filter(Q(group_id=group.pk) | free)
        return others.filter(group_id=group.pk)
    if me.mode == VirtualRide.Kind.FREE:
        return others.filter(free | Q(group__kind__in=SHARE_THE_ROAD)).exclude(group__in=closed_rides())
    return LiveRider.objects.none()


def same_event(reader: LiveRider, rider: LiveRider, events: dict[int, frozenset[int]]) -> bool:
    """Whether two riders ride a ride or a race one event holds (specs/714-board-fields, FR-714-009): a free rider, or a
    ride no event holds, shares none with anyone. ``events`` keeps each ride's events for the request: asked once."""
    if reader.group is None or rider.group is None:
        return False

    def of(group: GroupRide) -> frozenset[int]:
        if group.pk not in events:  # a deleted event holds no ride any more (review)
            events[group.pk] = frozenset(events_of(group).filter(is_deleted=False).values_list("pk", flat=True))
        return events[group.pk]

    return bool(of(reader.group) & of(rider.group))


def figures_for(
    reader: LiveRider, rider: LiveRider, events: dict[int, frozenset[int]], may_watch: bool = False
) -> dict:
    """The one rule for which of a rider's own figures a reader gets beyond where they ride and how hard (FR-714-009;
    #715 takes it too): the W/kg and the distance ridden from the rider's own start to everyone, as the maintainer
    chose (no opt-out); the heart rate only to a rider of the same event -- never in a free ride without one, and a
    mentorship gives no more (2026-12-23). What the rider's HUD shows beyond these -- its time, climbing, gear, lock,
    average and a workout's step (specs/715-watching-riders) -- only to a reader who ``may_watch`` them now
    (``watchable_by``, and watching them: the presence names whom), the pulse's zone and whether a strap is on only
    where the pulse goes too (the maintainer, 2026-12-23)."""
    allowed = same_event(reader, rider, events)
    pulse = rider.heart_rate_bpm if allowed else None
    figures: dict[str, object] = {"w_per_kg": rider.w_per_kg, "heart_rate_bpm": pulse, "ridden_m": rider.ridden_m}
    if may_watch and rider.watch:
        hud = rider.watch
        figures["watch"] = {
            **hud,
            "hr_zone": hud.get("hr_zone") if pulse is not None else None,
            "hr_strap": bool(hud.get("hr_strap")) and allowed,
        }
    return figures


def watchable_by(viewer, rows) -> set[int]:
    """The members of ``rows`` (LiveRider) whom ``viewer`` may watch through their eyes (specs/715-watching-riders,
    FR-001): an admin and up any of them; anyone else the riders of a ride or race they host, or that an event of theirs
    holds -- the one it is raced for, or the one whose page opens it. Through the desktop app's token ``viewer`` has a
    participant's powers (roles.member_powers): the host's and the author's riders alone."""
    rows = list(rows)
    if roles.at_least(viewer, roles.WATCH_ANY_RIDER):
        return {r.user_id for r in rows}
    groups = {r.group_id for r in rows if r.group_id is not None}
    if not groups:
        return set()
    theirs = Competition.objects.filter(submitted_by_id=viewer.pk, is_deleted=False)
    own = set(
        GroupRide.objects.filter(Q(host_id=viewer.pk) | _held_by(theirs), pk__in=groups).values_list("pk", flat=True)
    )
    return {r.user_id for r in rows if r.group_id in own}


def keep_place(group: GroupRide, user, distance_m: float, finished_s: float | None, at: datetime) -> None:
    """Where a rider is on the ride's road, and at which moment they were (sample_time: dated by its coming, the word of
    one silent since just before the line left them too little time to have been home first; review), kept with their
    membership as they ride it: their page may go off (left_off). Once past its line, their time there is kept too, for
    the cool-down they ride on in before saving the ride (the maintainer, 2026-12-05): a page back meanwhile that does
    not know it yet says none, and takes nothing."""
    kept: dict[str, object] = {"distance_m": distance_m, "seen_at": at}
    if finished_s is not None:
        kept["finished_s"] = finished_s
    GroupRideMember.objects.filter(group=group, user=user).update(**kept)


def left_off(group: GroupRide, membership: GroupRideMember | None, now=None) -> float | None:
    """Where a member whose page went off in the middle of the ride comes back to it (the maintainer, 2026-12-03): their
    last place on its course, the page's metres, while the ride is open and they have saved no ride of it -- finished
    and saved, or ended it. None for one who never rode it: they join from its start, as a latecomer does; none for one
    who left the race by hand (abandons): there is no way back."""
    if membership is None or membership.seen_at is None or membership.distance_m is None or not is_open(group, now):
        return None
    if membership.left_at is not None:
        return None
    if group.rides.filter(user_id=membership.user_id).exists():
        return None
    return membership.distance_m


def rode_past_start(group: GroupRide, membership: GroupRideMember | None) -> bool:
    """Whether the member rode the race past their own start: their page seen on its road since then -- not one who
    stood on its line and went back to the menu before it."""
    if membership is None or group.kind != GroupRide.Kind.RACE or membership.seen_at is None:
        return False
    if membership.seen_at < group.start_at:  # no one's own start is before the race's: its order not asked for
        return False
    return membership.seen_at >= group.start_at + timedelta(seconds=race.start_offset_s(group, membership))


def finished(group: GroupRide, membership: GroupRideMember) -> bool:
    """Whether the member is past the race's line: their time there kept, or a ride of it saved."""
    return membership.finished_s is not None or group.rides.filter(user_id=membership.user_id).exists()


def abandons(group: GroupRide, membership: GroupRideMember | None) -> bool:
    """Whether a member leaving by hand now leaves for good (the maintainer, 2026-12-07): a race -- a ride together
    takes them back, from its start -- they rode past their own start and have not finished, as telling its judges
    "I'm done". Before their start, never ridden in it, or past its line, they leave as before."""
    return (
        membership is not None
        and membership.left_at is None
        and rode_past_start(group, membership)
        and not finished(group, membership)
    )


def away_beside(me: LiveRider, now=None) -> list[GroupRideMember]:
    """The members of the rider's ride or race whose page went off on its road: they stand grey where they last were on
    the others' pages until they come back, save a ride of it, or it closes (the maintainer, 2026-12-03)."""
    group = me.group
    if me.status != LiveRider.Status.RIDE or group is None or not is_open(group, now):
        return []
    riding = online(now).filter(status=LiveRider.Status.RIDE, group_id=group.pk).values_list("user_id", flat=True)
    return list(
        group.memberships.filter(seen_at__isnull=False, distance_m__isnull=False, left_at__isnull=True)
        .exclude(user_id=me.user_id)
        .exclude(user_id__in=riding)
        .exclude(user_id__in=group.rides.values_list("user_id", flat=True))
        # with the row their page last wrote (_away_out): asked for each by itself, a query a rider gone off for every
        # rider's call, each second
        .select_related("user__live_ride", "registration", "registration__category")
        .order_by("user_id")
    )
