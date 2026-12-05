"""Personal records derived from a member's saved virtual rides.

Records are computed from the rides rather than stored, so deleting a ride can never leave a stale
record behind. Rides in demo mode (power set by hand) are kept in the history but never count; rides with wind
count for power, which is the rider's own, but set no route record or top speed, which a wind behind them makes.
"""

from dataclasses import dataclass

from django.db.models import Count, Exists, Max, Min, OuterRef, Sum

from . import race, services, strava
from .models import GroupRide, GroupRideMember, StravaConnection, VirtualRide

PEAK_FIELDS = ("peak_5s_w", "peak_1m_w", "peak_5m_w", "peak_20m_w")


def counted(user):
    """The rides that may set a record: the member's own, not in demo mode."""
    return VirtualRide.objects.filter(user=user).exclude(power_source=VirtualRide.PowerSource.DEMO)


def still_air(user):
    """The counted rides that may set a time or a speed: those ridden without wind."""
    return counted(user).filter(wind_ms=0)


def whole_route(user):
    """The rides in still air that may set a time on their route: those from its start to its own finish, the whole of
    it ridden once -- not a ride together on a loop, which its riders end wherever they like, nor a race of an event's
    laps, more than one. A ride or race gathered on a route from one place to another, before every route was a loop
    (GroupRide.loop False), rode the whole of it once, its category's laps or not.
    """
    laps = GroupRideMember.objects.filter(
        group=OuterRef("group"), user=OuterRef("user"), group__loop=True, registration__category__laps__gt=1
    )
    return (
        still_air(user)
        .filter(start_m=0, finish_m__isnull=True)
        .exclude(group__kind=GroupRide.Kind.RIDE, group__loop=True)
        .exclude(Exists(laps))
    )


@dataclass
class RouteBest:
    route: str
    route_name: str
    duration_s: float
    finished_at: object
    attempts: int
    best_avg_power_w: int | None


def route_bests(user) -> list[RouteBest]:
    """The fastest race on each route the member has raced, with how many times they raced it: whole ones alone."""
    races = whole_route(user).filter(kind=VirtualRide.Kind.RACE)
    stats = {
        row["route"]: row for row in races.values("route").annotate(attempts=Count("id"), best_power=Max("avg_power_w"))
    }
    bests: dict[str, VirtualRide] = {}
    for ride in races.order_by("route", "duration_s", "finished_at"):
        bests.setdefault(ride.route, ride)
    return [
        RouteBest(
            route=route,
            route_name=ride.route_name or route,
            duration_s=ride.duration_s,
            finished_at=ride.finished_at,
            attempts=stats[route]["attempts"],
            best_avg_power_w=stats[route]["best_power"],
        )
        for route, ride in sorted(bests.items(), key=lambda item: item[1].route_name or item[0])
    ]


def summary(user) -> dict:
    """Totals over every ride, record peaks and top speed over the counted ones."""
    rides = VirtualRide.objects.filter(user=user)
    totals = rides.aggregate(
        rides=Count("id"), distance_m=Sum("distance_m"), elevation_m=Sum("elevation_gain_m"), time_s=Sum("duration_s")
    )
    peaks = counted(user).aggregate(**{field: Max(field) for field in PEAK_FIELDS})
    peaks["max_speed_kmh"] = still_air(user).aggregate(top=Max("max_speed_kmh"))["top"]
    return {
        "rides": totals["rides"] or 0,
        "distance_km": round((totals["distance_m"] or 0) / 1000, 1),
        "elevation_m": round(totals["elevation_m"] or 0),
        "time_s": round(totals["time_s"] or 0),
        "max_speed_kmh": peaks.pop("max_speed_kmh"),
        "peaks": peaks,
        "routes": route_bests(user),
    }


def new_records(user, ride: VirtualRide) -> list[str]:
    """Which records ``ride`` sets, compared with the member's rides saved before it.

    Keys, not sentences: the trainer page words them in its own language. ``route_first`` is the
    first counted race on a route, ``route_best`` a faster one; peaks and top speed only count once
    an earlier ride exists to beat, so a first ride does not announce a dozen \"records\".
    """
    if ride.power_source == VirtualRide.PowerSource.DEMO:
        return []
    before = counted(user).exclude(pk=ride.pk).filter(finished_at__lte=ride.finished_at)
    found = []
    timed = whole_route(user).filter(kind=VirtualRide.Kind.RACE)
    if timed.filter(pk=ride.pk).exists():
        best = (
            timed.exclude(pk=ride.pk)
            .filter(route=ride.route, finished_at__lte=ride.finished_at)
            .aggregate(best=Min("duration_s"))["best"]
        )
        if best is None:
            found.append("route_first")
        elif ride.duration_s < best:
            found.append("route_best")
    if not before.exists():
        return found
    previous = before.aggregate(**{field: Max(field) for field in PEAK_FIELDS})
    previous["max_speed"] = before.filter(wind_ms=0).aggregate(top=Max("max_speed_kmh"))["top"]
    for field in PEAK_FIELDS:
        value = getattr(ride, field)
        if value and value > (previous[field] or 0):
            found.append(field)
    # a top speed beats one ridden in still air, and none before it was
    if not ride.wind_ms and previous["max_speed"] is not None and ride.max_speed_kmh > previous["max_speed"]:
        found.append("max_speed_kmh")
    return found


def rank_group(group) -> None:
    """Give every finished ride of a group race its place among the members, fastest first.

    Places come from the saved times, not from what each rider's page counted at its own finish line:
    a page that lost sight of the others for a moment would otherwise call itself the winner. A ride together names
    no winner: its riders have no places, whatever their pages claimed.
    """
    if group.kind == GroupRide.Kind.RIDE:
        group.rides.exclude(place=None, field_size=None).update(place=None, field_size=None)
        return
    finishers = group_results(group)
    if not group.competition_id:
        _place(finishers, max(group.memberships.count(), len(finishers)))
        return
    # a race with protocols: places within each category, whose riders ride its laps and start at its time
    groups = categories_of(group)
    for name in {*groups.values(), *(groups.get(r.user_id, "") for r in finishers)}:
        rides = [r for r in finishers if groups.get(r.user_id, "") == name]
        _place(rides, max(sum(1 for g in groups.values() if g == name), len(rides)))


def _place(rides, field) -> None:
    for place, ride in enumerate(rides, start=1):
        if (ride.place, ride.field_size) != (place, field):
            ride.place, ride.field_size = place, field
            ride.save(update_fields=["place", "field_size"])


def categories_of(group) -> dict[int, str]:
    """Each rider of a race with protocols and their category (race.group_of), by user."""
    members = group.memberships.exclude(bib="").select_related("registration__category")
    return {m.user_id: race.group_of(m) for m in members}


def group_results(group) -> list[VirtualRide]:
    """The finished rides of a group race, fastest first; one per member (their first finish)."""
    first: dict[int, VirtualRide] = {}
    for ride in group.rides.filter(kind=VirtualRide.Kind.RACE).select_related("user").order_by("finished_at"):
        first.setdefault(ride.user_id, ride)
    return sorted(first.values(), key=lambda r: r.duration_s)


def duration_label(seconds: float) -> str:
    """A ride time as the trainer page shows it: m:ss, or h:mm:ss from an hour on."""
    total = max(0, int(seconds))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def profile_context(user, recent: int = 5) -> dict:
    """What the profile's virtual ride card shows: the summary plus the latest rides, times labelled."""
    data = summary(user)
    for best in data["routes"]:
        best.time_label = duration_label(best.duration_s)  # type: ignore[attr-defined]
    data["time_label"] = duration_label(data["time_s"])
    data["recent"] = list(
        VirtualRide.objects.filter(user=user).select_related("strava", "intervals", "group__competition")[:recent]
    )
    for ride in data["recent"]:
        ride.time_label = duration_label(ride.duration_s)  # type: ignore[attr-defined]
        ride.distance_km = round(ride.distance_m / 1000, 1)  # type: ignore[attr-defined]
        ride.start_km = round(ride.start_m / 1000, 1)  # type: ignore[attr-defined]
    # Sending rides to Strava: offered when the site has a Strava application, on once the member allows it
    data["strava_available"] = strava.available()
    data["strava"] = StravaConnection.objects.filter(user=user).first()
    # Each service connected or not, with its box (issue #471): intervals.icu is offered when the site can
    # keep a member's key sealed
    data["services"] = services.state(user)
    data["intervals_available"] = data["services"][services.INTERVALS]["available"]
    return data
