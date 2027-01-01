"""Personal records derived from a member's saved virtual rides.

Records are computed from the rides rather than stored, so deleting a ride can never leave a stale
record behind. Rides in demo mode (power set by hand) are kept in the history but never count; rides with wind
count for power, which is the rider's own, and set no top speed, which a wind behind them makes; a time on a route
they set in a wind of up to ROUTE_TIME_WIND_MS.
"""

import datetime
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from importlib import import_module
from pathlib import Path

from django.conf import settings
from django.db.models import Count, F, Max, Min, Q, Sum
from django.db.models.functions import Coalesce, Greatest, TruncDate

from cycling_site.text_search import search_words

from . import race
from .models import AppToken, GroupRide, GroupRideMember, VirtualRide

# The peak powers a ride keeps, in seconds (the maintainer, 2026-12-18: 10 s, 30 s, 10 and 30 min at least, and the
# lengths interval sessions are made of; 4 and 15 min, 2026-12-19): a sprint's, the short and the long, VO2max sets'
# 2 to 4 min (4 x 4), 5 min, the 8 min of 3 x 8 and 4 x 8, threshold's 10, 15 (2 x 15, 3 x 15) and 20, the half hour
# and the hour
PEAK_SECONDS = (5, 10, 30, 60, 120, 180, 240, 300, 480, 600, 900, 1200, 1800, 3600)


def peak_field(seconds: int) -> str:
    """A peak's field on the ride: ``peak_5s_w`` for 5 s, ``peak_1m_w`` for a minute."""
    return f"peak_{seconds}s_w" if seconds < 60 else f"peak_{seconds // 60}m_w"


PEAK_FIELDS = tuple(peak_field(seconds) for seconds in PEAK_SECONDS)


# the longest search for a route's name the page of all rides and the API take
QUERY_MAX = 100
# the trainer page's maps, a folder each: its map.js hands addMap() the map's data, its routes' names among it
MAPS = Path(__file__).resolve().parent / "static" / "trainer" / "virtual-ride" / "maps"
# a ring its map lets be ridden either way is two routes to the page and so in the rides kept: the second's id is the
# first's with this after it (js/reverse.js)
REVERSE = "-reverse"
# the names the climbs' routes bore till they were renamed (issue #827): an app not updated since still sends them
_RENAMED = import_module("trainer.migrations.0055_climbs_named_for_their_places").RENAMED


# The strongest wind a ride's time on its route counts in, m/s (the maintainer, 2026-12-13). Every route is a loop, and
# round a loop a wind mostly costs time: ridden with the page's own physics at 200 W, the best wind of any bearing
# takes 1.5% off the Central loop's and the Old centre's time at 3 m/s, about 1% off Medeu's and nothing off the flat
# ones', and at 10 m/s every route is slower than in still air. The page's own records keep the same limit
# (js/records.js ROUTE_TIME_WIND_MS; a test holds the two together).
ROUTE_TIME_WIND_MS = 10


def counted_rides():
    """Every member's rides that count -- not in demo mode: a demo ride's kilometres were not ridden."""
    return VirtualRide.objects.exclude(power_source=VirtualRide.PowerSource.DEMO)


def counted(user):
    """The rides that may set a record: the member's own, not in demo mode."""
    return counted_rides().filter(user=user)


def powered(user):
    """The counted rides whose power counts too: in the peaks, the curves and the FTP (issue #813)."""
    return counted(user).filter(power_counts=True)


def within(rides, since: datetime.date | None = None, until: datetime.date | None = None):
    """``rides`` of the days from ``since`` to ``until``, either end open: a ride's day is its rider's own, an older
    one's its finish's UTC date (training.ftp.day_of)."""
    if since or until:
        rides = rides.annotate(day=Coalesce("ridden_on", TruncDate("finished_at", tzinfo=datetime.UTC)))
    if since:
        rides = rides.filter(day__gte=since)
    return rides.filter(day__lte=until) if until else rides


def still_air(user):
    """The counted rides that may set a top speed: those ridden without wind."""
    return counted(user).filter(wind_ms=0)


def timed(user):
    """The rides that have a time on their route (``VirtualRide.route_time_s``), in a wind of ROUTE_TIME_WIND_MS at
    the most: a race, a free ride, a workout or a ride together alike, once it rode the whole route from its start
    (the maintainer, 2026-12-13)."""
    return counted(user).filter(wind_ms__lte=ROUTE_TIME_WIND_MS, route_time_s__isnull=False)


def whole_race(ride: VirtualRide) -> bool:
    """Whether the ride is a race from its route's start to its own finish, the whole of it ridden once -- not a ride
    together, which its riders end wherever they like, nor a race of an event's laps, more than one: its own time is
    its route's, when its page sent none (a page from before the route time was sent)."""
    if ride.kind != VirtualRide.Kind.RACE or ride.start_m or ride.finish_m is not None:
        return False
    group = ride.group
    if group is None:
        return True
    if group.kind == GroupRide.Kind.RIDE:
        return False
    return not GroupRideMember.objects.filter(
        group_id=group.pk, user_id=ride.user_id, registration__category__laps__gt=1
    ).exists()


def cools_down(ride: VirtualRide) -> bool:
    """Whether the ride is a race, over at its line and ridden on after it -- not a ride together, which its page
    sends as a race too and its riders end wherever they like."""
    return ride.kind == VirtualRide.Kind.RACE and (ride.group is None or ride.group.kind != GroupRide.Kind.RIDE)


def route_laps(ride: VirtualRide, said: int) -> int:
    """How many whole laps of its route the ride rode, as its page says, of a ride with a time on it (``route_time_s``
    set): one at the least, and no more than fit in the ride at that time, its best -- but in a race, ridden on after
    its own time. 0 for a ride that names none (a page from before laps were counted): not told, which counts for
    one (route_bests) and which the recount may count from its track."""
    if ride.route_time_s is None or not said:
        return 0
    fit = said if cools_down(ride) else min(said, int((ride.duration_s + 1) // ride.route_time_s))
    return max(1, fit)


def route_time(ride: VirtualRide, said: float | None) -> float | None:
    """The ride's time on its route: what its page said -- the best of the route's whole laps it rode, each from the
    route's own start line, wherever the ride itself began (the maintainer, 2026-12-14) -- when it fits in the ride;
    a whole race's own time when its page named no time at all; else none. A race's time is its race's alone, and
    its rider rides on, cooling down: a lap of that counts as any ridden, and may be longer than the race."""
    if said is not None:
        return said if cools_down(ride) or said <= ride.duration_s + 1 else None
    return ride.duration_s if whole_race(ride) else None


@dataclass
class RouteBest:
    route: str
    route_name: str
    duration_s: float
    finished_at: object
    attempts: int
    best_avg_power_w: int | None


def route_bests(user, since: datetime.date | None = None, until: datetime.date | None = None) -> list[RouteBest]:
    """The fastest time on each route the member has ridden whole from its start in a period, or ever, with how many
    times they did: every whole lap of every ride (the maintainer, 2026-12-14: two laps in a ride and three in another
    are five attempts, not two), a ride that names no laps counting for one; and their best average power on it, of the
    rides whose power counts."""
    rides = within(timed(user), since, until)
    stats = {
        row["route"]: row
        for row in rides.values("route").annotate(
            attempts=Sum(Greatest(F("route_laps"), 1)),
            best_power=Max("avg_power_w", filter=Q(power_counts=True)),
        )
    }
    bests: dict[str, VirtualRide] = {}
    for ride in rides.order_by("route", "route_time_s", "finished_at"):
        bests.setdefault(ride.route, ride)
    return [
        RouteBest(
            route=route,
            route_name=ride.route_name or route,
            duration_s=ride.route_time_s or 0.0,  # every timed ride has one
            finished_at=ride.finished_at,
            attempts=stats[route]["attempts"],
            best_avg_power_w=stats[route]["best_power"],
        )
        for route, ride in sorted(bests.items(), key=lambda item: item[1].route_name or item[0])
    ]


def totals(user) -> dict:
    """The counted rides' totals, a race's cool-down in them: a demo ride's kilometres were not ridden (the maintainer,
    2026-12-09)."""
    found = counted(user).aggregate(
        rides=Count("id"),
        distance_m=Sum(F("distance_m") + F("cooldown_m")),
        elevation_m=Sum(F("elevation_gain_m") + F("cooldown_climb_m")),
        time_s=Sum(F("duration_s") + F("cooldown_s")),
    )
    return {
        "rides": found["rides"] or 0,
        "distance_km": round((found["distance_m"] or 0) / 1000, 1),
        "elevation_m": round(found["elevation_m"] or 0),
        "time_s": round(found["time_s"] or 0),
    }


def summary(user) -> dict:
    """Totals, record peaks and top speed over the counted rides."""
    peaks = powered(user).aggregate(**{field: Max(field) for field in PEAK_FIELDS})
    peaks["max_speed_kmh"] = still_air(user).aggregate(top=Max("max_speed_kmh"))["top"]
    return {**totals(user), "max_speed_kmh": peaks.pop("max_speed_kmh"), "peaks": peaks, "routes": route_bests(user)}


def _new_peaks(before, ride: VirtualRide) -> list[str]:
    """The peaks ``ride`` raises over the rides ``before`` it whose power counts: none where there is none to beat."""
    earlier = before.filter(power_counts=True)
    if not ride.power_counts or not earlier.exists():
        return []
    best = earlier.aggregate(**{field: Max(field) for field in PEAK_FIELDS})
    return [field for field in PEAK_FIELDS if (getattr(ride, field) or 0) > (best[field] or 0)]


def new_records(user, ride: VirtualRide) -> list[str]:
    """Which records ``ride`` sets, compared with the member's rides saved before it.

    Keys, not sentences: the trainer page words them in its own language. ``route_first`` is the
    first time set on a route, ``route_best`` a faster one; peaks and top speed only count once
    an earlier ride exists to beat, so a first ride does not announce a dozen \"records\".
    """
    if ride.power_source == VirtualRide.PowerSource.DEMO:
        return []
    before = counted(user).exclude(pk=ride.pk).filter(finished_at__lte=ride.finished_at)
    found = []
    on_route = timed(user)
    if on_route.filter(pk=ride.pk).exists():
        best = (
            on_route.exclude(pk=ride.pk)
            .filter(route=ride.route, finished_at__lte=ride.finished_at)
            .aggregate(best=Min("route_time_s"))["best"]
        )
        if best is None:
            found.append("route_first")
        elif ride.route_time_s < best:
            found.append("route_best")
    found += _new_peaks(before, ride)
    # a top speed beats one ridden in still air, and none before it was
    top = before.filter(wind_ms=0).aggregate(top=Max("max_speed_kmh"))["top"]
    if not ride.wind_ms and top is not None and ride.max_speed_kmh > top:
        found.append("max_speed_kmh")
    return found


def rank_group(group) -> None:
    """Give every finished ride of a group race its place among the members, fastest first.

    Places come from the saved times, not from what each rider's page counted at its own finish line:
    a page that lost sight of the others for a moment would otherwise call itself the winner. A ride or a workout
    together names no winner: its riders have no places, whatever their pages claimed.
    """
    if group.kind != GroupRide.Kind.RACE:
        group.rides.exclude(place=None, field_size=None).update(place=None, field_size=None)
        return
    # a ride in demo mode had its power set by hand: it takes no place, whatever its page claimed
    group.rides.filter(power_source=VirtualRide.PowerSource.DEMO).exclude(place=None, field_size=None).update(
        place=None, field_size=None
    )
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
    """Riders of one time share the place, the next comes after them all: 1, 1, 3 (the maintainer, 2026-12-25)."""
    times = [ride.duration_s for ride in rides]
    for ride in rides:
        place = times.index(ride.duration_s) + 1
        if (ride.place, ride.field_size) != (place, field):
            ride.place, ride.field_size = place, field
            ride.save(update_fields=["place", "field_size"])


def categories_of(group) -> dict[int, str]:
    """Each rider of a race with protocols and their category (race.group_of), by user."""
    members = group.memberships.exclude(bib="").select_related("registration__category")
    return {m.user_id: race.group_of(m) for m in members}


def group_results(group) -> list[VirtualRide]:
    """The finished rides of a group race, fastest first; one per member (their first finish). None in demo mode: its
    power set by hand, it counts among the others no more than in the member's own records (the maintainer,
    2026-12-18)."""
    first: dict[int, VirtualRide] = {}
    rides = group.rides.filter(kind=VirtualRide.Kind.RACE).exclude(power_source=VirtualRide.PowerSource.DEMO)
    for ride in rides.select_related("user").order_by("finished_at"):
        first.setdefault(ride.user_id, ride)
    return sorted(first.values(), key=lambda r: r.duration_s)


def duration_label(seconds: float) -> str:
    """A ride time as the trainer page shows it: m:ss, or h:mm:ss from an hour on."""
    total = max(0, int(seconds))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def history(user):
    """Every ride of the member's, newest first -- by id among rides of one moment, so a page of them never repeats one
    -- with what a list of them names: its services' links, its track and its race's event."""
    return (
        VirtualRide.objects.filter(user=user)
        .select_related("strava", "intervals", "track", "group__competition")
        .order_by("-finished_at", "-pk")
    )


def _reverse_words() -> dict[str, str]:
    """What the page writes after a ring's name for the other way round, by language: its own words ("way.name")."""
    texts = {path.stem: path.read_text(encoding="utf-8") for path in (MAPS.parent / "text").glob("*.js")}
    found = {lang: re.search(r'"way\.name": ("[^"]*")', text) for lang, text in texts.items()}
    return {lang: json.loads(word.group(1)) for lang, word in found.items() if word}


@lru_cache(maxsize=1)
def route_names_by_language() -> dict[str, dict[str, str]]:
    """Each route's names by language, as its map gives them, by the route's id: an event's schedule names a ride's
    route in its reader's language (issue #614). A ring that may be ridden either way is there twice, as on the page."""
    names, reverse = {}, _reverse_words()
    for path in sorted(MAPS.glob("*/map.js")):
        data = re.search(r"addMap\((\{.*\})\);", path.read_text(encoding="utf-8"), re.DOTALL)
        for route in json.loads(data.group(1)).get("routes", []) if data else ():
            given = route.get("name", {})
            names[route["id"]] = {lang: name for lang, name in given.items() if isinstance(name, str)}
            if route.get("both_ways"):
                back = {lang: f"{name} ({reverse[lang]})" for lang, name in names[route["id"]].items()}
                names[route["id"] + REVERSE] = back
    return names


def route_names() -> dict[str, tuple[str, ...]]:
    """Each route's names in the languages its map gives them, by the route's id: a ride is found by them whatever
    language its page was in when it was saved."""
    return {route: tuple(names.values()) for route, names in route_names_by_language().items()}


def name_now(route: str, name: str) -> str:
    """The name a page gave ``route``, or the one it bears now where the page still calls it by its old one."""
    return _RENAMED.get(route, {}).get(name, name)


def named(rides, query: str):
    """The rides whose route every word of ``query`` names, in any of its languages and either script: each word found
    in its names folded as the site folds typed text, so "med" finds Medeu written in Cyrillic (the maintainer,
    2026-12-08)."""
    words = search_words(query)
    if not words:
        return rides
    names = route_names()
    fits = Q(pk__in=[])
    for route, name in rides.order_by().values_list("route", "route_name").distinct():
        # what its row shows -- the name it was saved with, else its route's id -- and the route's names in the maps
        text = " ".join(search_words(" ".join((name or route, *names.get(route, ())))))
        if all(word in text for word in words):
            fits |= Q(route=route, route_name=name)
    return rides.filter(fits)


def labelled(rides):
    """``rides`` with the time and the kilometres a list of them shows, a race's cool-down apart from its result."""
    for ride in rides:
        ride.time_label = duration_label(ride.duration_s)
        ride.distance_km = round(ride.distance_m / 1000, 1)
        ride.cooldown_km = round(ride.cooldown_m / 1000, 1)
        ride.start_km = round(ride.start_m / 1000, 1)
    return rides


def profile_context(user, recent: int = 5) -> dict:
    """What the profile's virtual ride card shows: the totals and the latest rides, times labelled -- its records are
    Training's now, and not worked out here for nothing (review)."""
    data = totals(user)
    data["time_label"] = duration_label(data["time_s"])
    data["recent"] = labelled(list(history(user)[:recent]))
    # every ride kept, demo ones too: the card lists them and offers the rest, though its totals leave them out
    data["saved"] = VirtualRide.objects.filter(user=user).count()
    # the desktop apps the member allowed, each revoked from the card (issue #618), and where the app is downloaded
    data["apps"] = list(AppToken.objects.filter(user=user))
    data["releases_url"] = settings.DESKTOP_RELEASES_URL
    return data
