"""Riding together: who is on the trainer page now, open group races, and the riders next to you.

The page polls the site about once a second while riding and every few seconds while setting up,
sending its own state and getting the others back. Nothing here needs a socket server or a shared
cache: the rows live in the database and go stale on their own.
"""

from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from .models import GroupRide, LiveRider, VirtualRide

# A row not refreshed for this long belongs to someone who closed the page.
ONLINE_SECONDS = 15
# A group race stays listed this long after its start, so late polls still find it.
GROUP_LISTED_AFTER_START = timedelta(minutes=5)
MIN_START_DELAY_S = 20
MAX_START_DELAY_S = 3600
# A race gathered for a date and time may start up to a year ahead: an event on the calendar announces it.
MAX_AHEAD = timedelta(days=365)
# One host's races start at least this far apart: a rider rides one at a time.
RACE_GAP = timedelta(hours=1)
# How many races one host may have waiting: every member's lobby lists them all, every few seconds.
MAX_WAITING = 10


def online(now=None):
    """Who is on the page, in a steady order: each poll rewrites a row, and an unordered list reshuffles."""
    now = now or timezone.now()
    recent = LiveRider.objects.filter(updated_at__gte=now - timedelta(seconds=ONLINE_SECONDS))
    return recent.select_related("user").order_by("user_id")


def open_groups(now=None):
    """Group races that have not started yet, or started only moments ago -- a race whose riders start one after
    another (race.last_start), until moments after its last rider's own start."""
    now = now or timezone.now()
    since = now - GROUP_LISTED_AFTER_START
    return (
        GroupRide.objects.filter(Q(start_at__gte=since) | Q(last_start_at__gte=since), cancelled=False)
        .select_related("host", "competition")
        .prefetch_related("memberships__user", "memberships__registration__category")
        .order_by("start_at")
    )


def riders_beside(me: LiveRider, now=None):
    """The others a rider sees on the road -- and rides with: the ones they do not see are not there, nor their wake.

    A ride together and the free riders on its route see one another; a race's riders see their race alone, and no
    one else sees them; a race alone with bots or a workout sees no one. Within a race the page leaves out what its
    rules keep apart: another category riding apart, a time trial's others unless shown as ghosts (js/group-ride.js).
    """
    if me.status != LiveRider.Status.RIDE or not me.route:
        return LiveRider.objects.none()
    others = online(now).filter(status=LiveRider.Status.RIDE, route=me.route).exclude(user=me.user)
    free = Q(group__isnull=True, mode=VirtualRide.Kind.FREE)
    group = me.group
    if group is not None:
        if group.kind == GroupRide.Kind.RIDE:
            return others.filter(Q(group_id=group.pk) | free)
        return others.filter(group_id=group.pk)
    if me.mode == VirtualRide.Kind.FREE:
        return others.filter(free | Q(group__kind=GroupRide.Kind.RIDE))
    return LiveRider.objects.none()
