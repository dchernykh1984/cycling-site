"""Virtual ride: a member's saved rides and records, group races, and riding together.

The trainer page (trainer/static/trainer/virtual-ride.html) calls these from the member's browser with
their session; API clients use the personal Bearer token like everywhere else in /api/v1/.
"""

import json
import logging
import math
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from http import HTTPStatus
from typing import Annotated, Any

from django.conf import settings as site_settings
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.cache import patch_cache_control
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from ninja import Field, Path, Query, Router, Schema, Status
from ninja.errors import HttpError
from pydantic import SecretStr, ValidationError, field_validator

from accounts import roles
from accounts.access import needs_email_confirmation
from accounts.adapters import user_display
from accounts.models import User
from api.auth import AppTokenAuth, OptionalApiTokenAuth, virtual_ride_auth
from api.schemas import LocalizedStr, localize_field
from calendar_app import files as event_files
from calendar_app import schedule
from calendar_app.models import Competition
from calendar_app.visibility import can_delete, can_see
from trainer import (
    app_tokens,
    cooldown,
    discord,
    intervals,
    limits,
    live,
    pairs,
    protocol,
    race,
    records,
    services,
    shapes,
    strava,
    tracks,
)
from trainer.models import (
    AppToken,
    GroupRide,
    GroupRideMember,
    IntervalsConnection,
    IntervalsUpload,
    LiveRider,
    Service,
    StravaConnection,
    StravaUpload,
    TrainerSettings,
    VirtualRide,
)
from training import ftp, saving, weight
from training import steps as workout_steps
from training.models import ReadyWorkout, Workout

logger = logging.getLogger(__name__)
router = Router(tags=["virtual-ride"])


_ROUTE = r"^[a-z0-9][a-z0-9_-]{0,39}$"
# The strongest wind a ride or a group race is ridden in, m/s: the most a smart trainer can be told against its
# rider (FTMS's wind speed, at most 32.767 m/s)
_MAX_WIND_MS = 30
# The furthest a ride or a group race may start along its route, metres: the longest ride the site takes (distance_m)
_MAX_START_M = 1_000_000
# the most whole laps of its route a ride names: more than a week of the shortest route's
_MAX_ROUTE_LAPS = 1000
# the checkpoints a host may set on a ride or race together (the page's MAX_CONTROLS)
MAX_CONTROLS = 10
_MAX_HISTORY = 100
# the most rides a call to list them may skip: far more than a member rides, and an offset the database takes
_MAX_OFFSET = 1_000_000
# The trainer page's settings, as JSON: a long own plan is a few kilobytes
_MAX_SETTINGS = 64 * 1024
# The fastest the trainer lets a rider go (js/physics.js MAX_SPEED_KMH), the speed the page sends rounded up to the
# whole metre a second: cut at 30 m/s since the trainer's first version, the page never sent more, and past 40 m/s now a
# rider's presence was refused and they stood still on every other member's page; a ride saved, and sent to Strava, at
# 150 km/h at most, its track at 40 m/s (review, 2026-12-04)
MAX_SPEED_KMH = 500
_MAX_SPEED_MS = math.ceil(MAX_SPEED_KMH / 3.6)
# One point a second for six hours; each point is
# [t_s, lat, lon, ele_m, distance_m, speed_ms, power_w, cadence_rpm, hr_bpm] within these bounds.
_MAX_TRACK = 6 * 3600
# The RR intervals of six hours at 220 beats a minute, each from 220 to 2500 ms: a heart at 27 to 270 beats a minute
_MAX_RR = 6 * 3600 * 220 // 60
_RR_MS = (220, 2500)
# a track point's seconds are the real time from the ride's start, its pauses in (js/ride.js trackPoint): a ride paused
# overnight and saved the next day runs past a day (review, 2026-12-05)
_TRACK_BOUNDS = (
    (0, 7 * 24 * 3600),
    (-90, 90),
    (-180, 180),
    (-500, 9000),
    (0, 1_000_000),
    (0, _MAX_SPEED_MS),
    (0, 3000),
    (0, 250),
    (0, 260),
)
# A point's gear after those nine, every point of a track with it or none (js/ride.js trackPoint): the front gear and
# its teeth, the rear gear and its teeth, whole numbers, 0 where unknown -- an ANT+ shifter tells seven front gears and
# thirty-one rear ones at most, the first the smallest chainring and the largest sprocket; teeth as FIT holds them
_GEAR_BOUNDS = ((0, 7), (0, 254), (0, 31), (0, 254))


# -- Schemas ---------------------------------------------------------------


# A group's kind under a name of its own in the API's description: a ride's VirtualRide.Kind is "Kind" too, and the
# description keeps one schema of a name -- a group's kinds were told as a ride's (race, plan, free), and the protocol's
# pin (trainer/protocol.py) missed a kind added. GroupRide.Kind's values: tests/test_group_workouts.py holds them alike.
class GroupKind(StrEnum):
    """A ride together, a race, or a workout together."""

    RIDE = GroupRide.Kind.RIDE.value
    RACE = GroupRide.Kind.RACE.value
    PLAN = GroupRide.Kind.PLAN.value


# LiveRider.Status likewise: an event's and a draft's were told as a rider's. tests/test_services_api.py holds it alike.
class LiveStatus(StrEnum):
    """Setting up a ride, or riding."""

    LOBBY = LiveRider.Status.LOBBY.value
    RIDE = LiveRider.Status.RIDE.value


class MeOut(Schema):
    authenticated: bool
    # signed in, but the address is not confirmed: a guest here until it is, sent to confirm it rather than to sign in
    unconfirmed: bool = False
    user_id: int | None = None
    name: str = ""
    # how the member is named to themselves, by their address where the profile gives no name: the page asks whose a
    # guest's ride is, on a computer that may be shared
    signed_in_as: str = ""
    # the language the account speaks, "" while it follows the page's: the desktop app speaks it too (issue #618)
    language: str = ""
    profile_url: str = ""
    # Training's records (issue #712, FR-712-082): the ride's records window leads there
    training_url: str = ""
    # where the profile is edited, and the team it names: the page writes the team on the back of a bot's kit and,
    # where there is none, sends the member to fill it in there (the maintainer, 2026-11-30)
    profile_edit_url: str = ""
    team: str = ""
    login_url: str = ""
    # where a guest's signing in ends when it is opened on a tab of its own, beside the page that holds their ride
    signed_in_url: str = ""
    # the site's page that frames the trainer: where a shared link to a group race should lead
    page_url: str = ""
    # where the page sends a group race's event to fill the event form with (calendar's draft)
    event_draft_url: str = ""
    # whether the member may make a race an event with its registration, as the event form lets an organizer
    organizes: bool = False
    # whether the profile says the member is a woman: the page then says "gonshchitsa" in Russian and draws a woman
    # on the bike
    female: bool = False
    # whether it says a man: the page offers the kits on a man's figure alone, a woman's on a woman's; a profile that
    # says neither is offered both, and the member's choice of figure is theirs (the maintainer, 2026-11-29)
    male: bool = False
    # whether the member may gather a race with a Discord room: the site has a bot, and they are an organizer or up
    discord_rooms: bool = False
    # Strava's one connection -- signing in, the rides sent there, the live segments: whether the site offers it,
    # whether this member has it, and where to connect it
    strava_available: bool = False
    strava_connected: bool = False
    strava_athlete: str = ""
    strava_connect_url: str = ""
    # the live segments: whether the member allowed reading their starred segments and their own efforts on them, and
    # where to allow it (Strava's connection again, asking for that too)
    strava_segments: bool = False
    strava_segments_url: str = ""
    # what the site offers the desktop app beyond the page's own (trainer/protocol.py): an app newer than its site
    # hides the rest, with a line saying so
    features: list[str] = Field(default_factory=list)
    # the protocol the site speaks, [oldest, current] (trainer/protocol.py): an app whose range does not overlap it
    # keeps out of rides together and races, saying which side has to be updated
    protocol: dict[str, int] = Field(default_factory=dict)
    # the site's own shapes of its routes, route to {"v", "fp"} (trainer.shapes): the page says when its copy differs
    shapes: dict[str, dict] = Field(default_factory=dict)
    intervals_available: bool = False
    intervals_connected: bool = False
    intervals_athlete: str = ""


class TrainerSettingsIn(Schema):
    # the page's own object, kept as it comes; base is the account's stamp of the copy the page last had (0: none)
    settings: dict[str, Any]
    base: int = Field(ge=0, le=10**15)
    # the rider's own day, for a weight changed in the settings (Training's weight log, FR-712-050)
    day: date | None = None
    # the log's weight the page took with the account's own state, when it kept none: a weight it sends otherwise is the
    # member's own change there (FR-712-050)
    adopted_kg: float | None = Field(None, ge=0, le=1000)


class TrainerSettingsOut(Schema):
    settings: dict[str, Any]
    # the site's clock, in ms, when the copy kept was saved; 0 while nothing is kept
    saved_at: int
    # the weight log's latest (Training, FR-712-050): a page with no settings of its own rides with it
    weight_kg: float | None = None


class TrainerSettingsKeptOut(TrainerSettingsOut):
    # whether the page's copy was kept, or another device's later one stands and comes back instead
    accepted: bool


class RideIn(Schema):
    route: str = Field(..., pattern=_ROUTE, max_length=40)
    route_name: str = Field("", max_length=120)
    kind: VirtualRide.Kind = VirtualRide.Kind.RACE
    group_id: int | None = None
    duration_s: float = Field(..., gt=0, le=24 * 3600)
    distance_m: float = Field(..., ge=0, le=1_000_000)
    elevation_gain_m: float = Field(0, ge=0, le=20_000)
    avg_speed_kmh: float = Field(0, ge=0, le=MAX_SPEED_KMH)
    max_speed_kmh: float = Field(0, ge=0, le=MAX_SPEED_KMH)
    avg_power_w: int | None = Field(None, ge=0, le=3000)
    avg_cadence_rpm: int | None = Field(None, ge=0, le=250)
    avg_hr_bpm: int | None = Field(None, ge=0, le=260)
    max_hr_bpm: int | None = Field(None, ge=0, le=260)
    power_source: VirtualRide.PowerSource = VirtualRide.PowerSource.ESTIMATED
    place: int | None = Field(None, ge=1, le=10_000)
    field_size: int | None = Field(None, ge=1, le=10_000)
    peak_5s_w: int | None = Field(None, ge=0, le=3000)
    peak_10s_w: int | None = Field(None, ge=0, le=3000)
    peak_30s_w: int | None = Field(None, ge=0, le=3000)
    peak_1m_w: int | None = Field(None, ge=0, le=3000)
    peak_2m_w: int | None = Field(None, ge=0, le=3000)
    peak_3m_w: int | None = Field(None, ge=0, le=3000)
    peak_4m_w: int | None = Field(None, ge=0, le=3000)
    peak_5m_w: int | None = Field(None, ge=0, le=3000)
    peak_8m_w: int | None = Field(None, ge=0, le=3000)
    peak_10m_w: int | None = Field(None, ge=0, le=3000)
    peak_15m_w: int | None = Field(None, ge=0, le=3000)
    peak_20m_w: int | None = Field(None, ge=0, le=3000)
    peak_30m_w: int | None = Field(None, ge=0, le=3000)
    peak_60m_w: int | None = Field(None, ge=0, le=3000)
    track: list[list[float]] | None = Field(None, max_length=_MAX_TRACK)
    # the rider's RR intervals, ms, when their page wrote them ("Record HRV"); kept with the track only
    rr: list[int] | None = Field(None, max_length=_MAX_RR)
    wind_ms: float = Field(0, ge=0, le=_MAX_WIND_MS)
    wind_from_deg: int = Field(0, ge=0, le=359)
    # where along its route the ride started, metres past the route's own start line, and where it finished when not
    # at the route's own finish (null): such a ride sets no time on the route
    start_m: int = Field(0, ge=0, le=_MAX_START_M)
    finish_m: int | None = Field(None, ge=0, le=_MAX_START_M)
    # how long the route took, once, from its own start to where a race on it finishes: the best of the whole laps
    # the ride rode -- a race of one lap's own time --; null: the ride has none, its page's
    # word -- no whole lap, or demo mode in its lap --; left out: no word of its page's (one from before the time was
    # sent, a ride another browser began), and a whole race then has its own time
    route_time_s: float | None = Field(None, gt=0, le=24 * 3600)
    # how many whole laps of its route the ride rode, each one that could set that time: a route's attempts are these
    # (0: not told, and a ride with a time counts for one)
    route_laps: int = Field(0, ge=0, le=_MAX_ROUTE_LAPS)
    # the desktop app's own id for the ride (a retried upload answers with the ride already saved) and when it was
    # ridden, sent later from a computer that was offline (issue #618, FR-DSK-013): both optional
    client_id: str = Field("", pattern=r"^$|^[A-Za-z0-9-]{8,64}$", max_length=64)
    finished_at: datetime | None = None
    # Training (issue #712): the workout ridden -- the member's own, or a ready one; an id not the member's, or gone,
    # is dropped and the ride still saved -- and the rider's own day of its start (FR-712-013)
    workout_id: int | None = Field(None, ge=1)
    ready_id: int | None = Field(None, ge=1)
    ridden_on: date | None = None

    @field_validator("track")
    @classmethod
    def _track_points(cls, track):
        width = len(track[0]) if track else 0
        bounds = _TRACK_BOUNDS if width == len(_TRACK_BOUNDS) else (*_TRACK_BOUNDS, *_GEAR_BOUNDS)
        for point in track or []:
            if (
                len(point) != width
                or width != len(bounds)
                or not all(lo <= v <= hi for v, (lo, hi) in zip(point, bounds, strict=True))
                or not all(float(v).is_integer() for v in point[len(_TRACK_BOUNDS) :])
            ):
                raise ValueError(
                    "each track point is [t_s, lat, lon, ele_m, distance_m, speed_ms, power_w, cadence_rpm, hr_bpm]"
                    " within their bounds, every point of a track followed by whole [front_gear, front_teeth,"
                    " rear_gear, rear_teeth] or none"
                )
        return track

    @field_validator("rr")
    @classmethod
    def _rr_intervals(cls, rr):
        if rr and not all(_RR_MS[0] <= ms <= _RR_MS[1] for ms in rr):
            raise ValueError(f"each RR interval is {_RR_MS[0]} to {_RR_MS[1]} ms")
        return rr


class RideOut(Schema):
    id: int
    route: str
    route_name: str
    kind: str
    group_id: int | None
    finished_at: datetime
    duration_s: float
    distance_m: float
    elevation_gain_m: float
    avg_speed_kmh: float
    max_speed_kmh: float
    avg_power_w: int | None
    avg_cadence_rpm: int | None
    avg_hr_bpm: int | None
    max_hr_bpm: int | None
    power_source: str
    place: int | None
    field_size: int | None
    peak_5s_w: int | None
    peak_10s_w: int | None
    peak_30s_w: int | None
    peak_1m_w: int | None
    peak_2m_w: int | None
    peak_3m_w: int | None
    peak_4m_w: int | None
    peak_5m_w: int | None
    peak_8m_w: int | None
    peak_10m_w: int | None
    peak_15m_w: int | None
    peak_20m_w: int | None
    peak_30m_w: int | None
    peak_60m_w: int | None
    wind_ms: float
    wind_from_deg: int
    start_m: int
    finish_m: int | None = None
    # its time on its route, when it rode the whole of it from its start (RideIn.route_time_s)
    route_time_s: float | None = None
    # the whole laps of its route it rode (RideIn.route_laps); 0: not told
    route_laps: int = 0
    # the desktop app's id for it, when the app sent it (RideIn.client_id)
    client_id: str = ""
    # the group it was ridden in, as its card named it -- a ride or a workout together or a race, a group race or a
    # time trial -- and a race's event
    group_kind: GroupKind | None = None
    group_mode: GroupRide.Mode | None = None
    event_id: int | None = None
    # whether its file can be had (GET /rides/{id}/file): its track kept, and not ridden in demo mode
    # (VirtualRide.has_file)
    has_file: bool = False
    # a race's cool-down, ridden on after its line: beside its time, distance and climb, which are the race's result
    # (VirtualRide.cooldown_s)
    cooldown_s: float = 0
    cooldown_m: float = 0
    cooldown_climb_m: float = 0

    @staticmethod
    def resolve_group_kind(ride: VirtualRide):
        return ride.group.kind if ride.group else None

    @staticmethod
    def resolve_group_mode(ride: VirtualRide):
        return ride.group.mode if ride.group else None

    @staticmethod
    def resolve_event_id(ride: VirtualRide):
        return ride.group.competition_id if ride.group else None


class StravaOut(Schema):
    # "queued": the ride waits for Strava, which takes it at ``resume_at`` -- its limits' end -- or, none given, at the
    # site's next round of sending (trainer.sending)
    status: str
    activity_url: str = ""
    error: str = ""
    resume_at: datetime | None = None


class StarredSegmentOut(Schema):
    id: int
    name: str
    distance_m: float
    average_grade: float
    start: list[float]  # [latitude, longitude]
    end: list[float]
    pr_s: float | None = None  # the member's best time on it, where Strava gives it
    pr_date: str | None = None  # the day of that best, YYYY-MM-DD
    effort_count: int | None = None  # how many times the member rode it
    maximum_grade: float | None = None
    climb_category: int | None = None  # Strava's 1-5, 5 the hardest (HC); none for a climb without one


class BestEffortOut(Schema):
    elapsed_s: float
    date: str
    # how far into the segment the effort was at each of its seconds: [[metres, seconds], ...] from its start
    times: list[list[float]]


class SegmentOut(Schema):
    id: int
    distance_m: float
    points: list[list[float]]  # [[latitude, longitude, height m, metres from its start], ...]
    efforts: list[float] | None = None  # the member's own times on it, fastest first; None without the subscription
    best: BestEffortOut | None = None


class IntervalsOut(Schema):
    status: str  # "queued" as a Strava upload's
    activity_url: str = ""
    error: str = ""
    resume_at: datetime | None = None


class FtpTestOut(Schema):
    # what an FTP test ridden came to (FR-712-031): its proposal's watts, or why none -- "estimated" or "demo" power,
    # or "no_result" (no minute of the ramp ridden whole, say); none told of a ride whose power does not count
    watts: int | None
    proposed: bool
    why: str | None


class SavedRideOut(Schema):
    ride: RideOut
    records: list[str]
    strava: StravaOut | None = None
    intervals: IntervalsOut | None = None
    ftp_test: FtpTestOut | None = None


class ServiceOut(Schema):
    # a connected service gets every ride the member saves (the maintainer, 2026-12-05), those saved before it was
    # connected too: the site sends them itself (trainer.sending)
    available: bool
    connected: bool
    athlete: str = ""
    on_connect: int = 0  # not connected: the rides that go there once it is
    waiting: int = 0  # connected: the rides on their way there
    failed: int = 0  # connected: the rides it refused again and again, sent only by "Send again"
    paused_until: datetime | None = None  # connected: the service's limits hold the rides back until then


class ServicesOut(Schema):
    strava: ServiceOut
    intervals: ServiceOut
    # where a browser starts the Strava round trip; intervals.icu is connected with a key instead
    strava_connect_url: str = ""


class IntervalsConnectIn(Schema):
    # secret: shown as stars wherever the payload is printed, an error report's frames too
    api_key: SecretStr = Field(..., min_length=1, max_length=200)


class PlannedWorkoutOut(Schema):
    id: int
    # the day it is planned for, in the member's own calendar at intervals.icu (YYYY-MM-DD)
    date: str
    name: str
    duration_s: int | None = None


class WorkoutStepOut(Schema):
    duration_s: int
    # the power at the step's start and at its end, in watts: equal for a steady step, none for a free one
    power_w: int | None = None
    power_end_w: int | None = None
    cadence_rpm: int | None = None


class WorkoutCueOut(Schema):
    # seconds from the workout's start
    at_s: int
    text: str


class WorkoutOut(PlannedWorkoutOut):
    # the FTP intervals.icu gives the workout, which its shares of FTP were turned into watts with
    ftp_w: int | None = None
    steps: list[WorkoutStepOut]
    cues: list[WorkoutCueOut]


class RouteBestOut(Schema):
    route: str
    route_name: str
    duration_s: float
    finished_at: datetime
    attempts: int
    best_avg_power_w: int | None


class RecordsOut(Schema):
    rides: int
    distance_km: float
    elevation_m: int
    time_s: int
    max_speed_kmh: float | None
    peaks: dict[str, int | None]
    routes: list[RouteBestOut]


class GroupMemberOut(Schema):
    user_id: int
    name: str
    # in a race with protocols: the bib the rider rides with and their group (category)
    bib: str = ""
    group: str = ""


class RaceEventOut(Schema):
    id: int
    title: LocalizedStr  # in ru, kk and en: the page names it in its own language
    url: str
    # whether the asking member holds a registration for it, which joining its race takes; where to register, and
    # where its registered riders are listed
    registered: bool = False
    register_url: str = ""
    participants_url: str = ""


class RaceMeOut(Schema):
    """What the asking member rides in a race with protocols or a time trial: their bib, group, laps and own start."""

    bib: str
    group: str
    laps: int
    start_offset_s: int


class GroupWorkoutOut(Schema):
    """A workout together's one workout for all, as the asking member rides it: its steps in watts with their own FTP
    (training.steps.expand); with none, one in shares of FTP says so and rides nothing (``needs_ftp``)."""

    name: str
    steps: list[dict[str, Any]]
    needs_ftp: bool
    ftp_w: int | None
    # a step's power in watts: everyone rides the same watts, not a share of their own FTP
    in_watts: bool
    # what it was copied from, for a page repeating the group to pick it again: its creator's own workout (theirs alone
    # to pick) or a ready one
    workout_id: int | None = None
    ready_id: int | None = None


class GroupOut(Schema):
    id: int
    route: str
    route_name: str
    start_at: datetime
    host: GroupMemberOut
    members: list[GroupMemberOut]
    is_member: bool
    is_host: bool
    cancelled: bool = False
    wind_ms: float = 0
    wind_from_deg: int = 0
    # where its riders start, metres past the route's own start line, under the arch moved there; where they finish
    # (null: the route's own finish), and the checkpoints they are timed at
    start_m: int = 0
    finish_m: int | None = None
    controls: list[int] = Field(default_factory=list)
    kind: GroupKind = GroupKind.RACE
    # a race with protocols (specs/495-virtual-race): its event, how it starts and who drafts whom
    event: RaceEventOut | None = None
    mode: GroupRide.Mode = GroupRide.Mode.GROUP
    group_gap_s: int = 0
    itt_interval_s: int = 30
    draft_between_groups: bool = True
    me: RaceMeOut | None = None
    # a time trial's others seen as ghosts, see-through and never drafting, rather than not at all
    show_ghosts: bool = False
    # its Discord room's invitation, and after gathering it why the room asked for is not there
    discord_invite_url: str = ""
    discord_note: str = ""
    # where the asking member comes back to a ride or race their page went off in the middle of: their last place on its
    # course, the page's metres (live.left_off); null: they join from its start
    resume_m: float | None = None
    # and their time at its line when they had passed it, cooling down then: null, not finished yet
    resume_finished_s: float | None = None
    # the asking member left this race by hand after their own start (live.abandons): it takes them no more
    left: bool = False
    # and whether leaving it now would be that: ridden past their own start, not finished -- the page asks first
    abandons: bool = False
    # to its host: the route's shape changed since it was gathered (FR-DSK-016) -- cancel and gather it again
    route_changed: bool = False
    # a workout together's one workout for all, as the asking member rides it; none: each rides their own
    workout: GroupWorkoutOut | None = None


class GroupWindIn(Schema):
    """The wind a group race's riders ride in, as its host changes it before the start."""

    wind_ms: float = Field(..., ge=0, le=_MAX_WIND_MS)
    wind_from_deg: int = Field(..., ge=0, le=359)


class GroupIn(Schema):
    route: str = Field(..., pattern=_ROUTE, max_length=40)
    route_name: str = Field("", max_length=120)
    # the start: so many seconds from now, or at a moment with its time zone, up to a year ahead
    start_in_s: int = Field(60, ge=live.MIN_START_DELAY_S, le=live.MAX_START_DELAY_S)
    start_at: datetime | None = None
    wind_ms: float = Field(0, ge=0, le=_MAX_WIND_MS)
    wind_from_deg: int = Field(0, ge=0, le=359)
    # where everyone starts, metres past the route's own start line: the host's choice, as their page placed it; where
    # everyone finishes (null: the route's own finish), and the checkpoints they are timed at, at most MAX_CONTROLS --
    # a race's protocol numbers them after the route's turns, its points (race.MAX_POINTS) at most twenty
    start_m: int = Field(0, ge=0, le=_MAX_START_M)
    finish_m: int | None = Field(None, ge=0, le=_MAX_START_M)
    controls: list[Annotated[int, Field(ge=0, le=_MAX_START_M)]] = Field(default_factory=list, max_length=MAX_CONTROLS)
    # a ride or a workout together starts everyone at once and has no event; a race may be a time trial, its riders
    # starting in the order they joined, or an event's
    kind: GroupKind = GroupKind.RACE
    # a race with protocols: one of the maker's own events (any for an admin), its registration's riders with bibs
    competition_id: int | None = None
    mode: GroupRide.Mode = GroupRide.Mode.GROUP
    group_gap_s: int = Field(0, ge=0, le=3600)
    itt_interval_s: int = Field(30, ge=5, le=600)
    draft_between_groups: bool = True
    # a time trial whose riders see the others as ghosts, never drafting
    show_ghosts: bool = False
    # a voice room for it on the club's Discord server (trainer.discord): an organizer's or up
    discord_room: bool = False
    # a workout together's one workout for all (specs/723-group-workouts): one of its creator's own workouts, or a
    # ready one -- copied as it is now; neither: each rides their own
    workout_id: int | None = None
    ready_id: int | None = None


class RaceEventChoiceOut(RaceEventOut):
    date_start: date


class CrossingIn(Schema):
    """A crossing of the start-finish line (point 0) or a control point (1..N), as the rider's page saw it."""

    point: int = Field(..., ge=0, le=race.MAX_POINTS)
    # the moment, Unix milliseconds; one past the year 2286 is none a page could see, and past any date an error
    at_ms: int = Field(..., ge=0, le=10**13)
    last: bool = False  # the finish: point 0 after the rider's last lap


class GroupResultOut(Schema):
    user_id: int
    name: str
    duration_s: float
    finished_at: datetime
    group: str = ""  # in a race with protocols the rider's category: a place is among its riders
    female: bool = False  # the rider's profile says a woman: the results call her so


class GroupResultsOut(Schema):
    group: GroupOut
    finished: list[GroupResultOut]


_WATTS = Annotated[int, Field(ge=0, le=3000)]


class WatchedStep(Schema):
    """A workout's step as the rider's page holds it (js/ride.js Work.steps): its length -- minutes, metres, or open --,
    its power, a ramp's end or a range, its gear with the teeth of the rider's own bike, the cadence and the pulse it
    asks, its own name and its part."""

    min: float | None = Field(None, ge=0, le=24 * 60)
    dist_m: float | None = Field(None, ge=0, le=1_000_000)
    w: _WATTS | None = None
    w2: _WATTS | None = None
    w_lo: _WATTS | None = None
    w_hi: _WATTS | None = None
    f: int | None = Field(None, ge=1, le=9)
    r: int | None = Field(None, ge=1, le=20)
    teeth: list[Annotated[int, Field(ge=1, le=99)]] | None = Field(None, min_length=2, max_length=2)
    cad: int | None = Field(None, ge=0, le=250)
    cad_hi: int | None = Field(None, ge=0, le=250)
    hr: int | None = Field(None, ge=20, le=250)
    hr_hi: int | None = Field(None, ge=20, le=250)
    name: str = Field("", max_length=80)
    role: str = Field("", pattern=r"^(|warmup|interval|rest|cooldown)$", max_length=10)


class WatchedPlan(Schema):
    """Where a rider is in their workout (js/workout.js drawPlan): the dozen steps its list shows -- from three before
    the one ridden on -- and how far into the step and the workout they are."""

    named: bool = False  # a workout of its own name, not one built on the page: its list's foot says so
    over: bool = False  # ridden to its end: its list kept as it ended, no target
    i: int = Field(0, ge=0, le=10_000)  # the step ridden, from 0
    n: int = Field(1, ge=1, le=10_000)  # the workout's steps
    base: int = Field(0, ge=0, le=10_000)  # the place in the workout of the first of the steps sent
    steps: list[WatchedStep] = Field(default_factory=list, max_length=12)
    target_w: _WATTS | None = None  # the power the step asks for this second, a ramp's as it climbs
    left_s: float | None = Field(None, ge=0, le=24 * 3600)  # what is left of a step of minutes
    sd: float = Field(0, ge=0, le=1_000_000)  # the metres ridden of the step
    st: float = Field(0, ge=0, le=24 * 3600)  # its seconds
    started: bool = False  # under way, not the countdown's first step
    erg: bool = False  # a trainer holds the step's power
    remaining_s: float = Field(0, ge=0, le=7 * 24 * 3600)  # the timed steps' time ahead
    more: bool = False  # a step of metres or an open one still to come
    progress: float = Field(0, ge=0, le=1)
    zone_pct: int = Field(0, ge=0, le=100)  # the time on target, of the time with one
    aims: bool = False  # some step sets a target
    asks: bool = False  # some step asks for a cadence or a pulse beside its power
    avg_cad: int | None = Field(None, ge=0, le=250)  # the step's average cadence


class Watched(Schema):
    """What a rider's HUD shows beyond the riders table's figures (specs/715-watching-riders), as their page sends it
    and as a member who may watch them alone gets it back (trainer.live.figures_for): the ride's time and climbing, the
    pulse's zone -- where the pulse goes --, the gear ridden, the lock, the ride's average power and
    a workout's step."""

    ride_s: float = Field(0, ge=0, le=7 * 24 * 3600)
    gain_m: float = Field(0, ge=0, le=100_000)
    hr_zone: int | None = Field(None, ge=1, le=5)
    # a strap on them, whether it reads now or not: their pulse's plate stays, a dash while it is silent, as one's own
    hr_strap: bool = False
    # [front, its teeth, rear, its teeth], from 1, 0 where unknown: a shifter's, or the page's own where the trainer
    # rides by its gears
    gear: list[Annotated[int, Field(ge=0, le=99)]] | None = Field(None, min_length=4, max_length=4)
    # the lock as the rider's plate shows it: its room kept, open or shut, none; the power a ride's lock holds, and how
    # the trainer keeps the power it holds (the plate's colour, js/lock.js)
    lock: str = Field("", pattern=r"^(|room|open|shut)$", max_length=4)
    lock_w: _WATTS | None = None
    hold: str = Field("", pattern=r"^(|act-ok|act-near|act-off)$", max_length=8)
    avg_w: _WATTS | None = None  # the ride's average power, from its tenth second
    plan: WatchedPlan | None = None


class PresenceIn(Schema):
    status: LiveStatus = LiveStatus.LOBBY
    route: str = Field("", pattern=r"^$|" + _ROUTE, max_length=40)
    # the desktop app's headlight, lit or not (issue #618); a web page says nothing
    headlight: str = Field("", pattern=r"^(|on|off)$", max_length=3)
    # the page's copy of the route (trainer.shapes): riders on another copy are left out of the others
    shape_fp: str = Field("", pattern=r"^$|^[0-9a-f]{64}$", max_length=64)
    mode: VirtualRide.Kind = VirtualRide.Kind.RACE
    group_id: int | None = None
    distance_m: float = Field(0, ge=-1000, le=1_000_000)
    speed_ms: float = Field(0, ge=0, le=_MAX_SPEED_MS)
    cadence_rpm: int | None = Field(0, ge=0, le=250)  # none: the rider's page reads no cadence (#714)
    power_w: int = Field(0, ge=0, le=3000)
    # the riders table's figures (specs/714-board-fields): the power over the rider's own weight -- never the weight --
    # and the heart rate the page reads, if any; whom each goes to, live.figures_for decides
    w_per_kg: float | None = Field(None, ge=0, le=40)
    heart_rate_bpm: int | None = Field(None, ge=20, le=250)
    ridden_m: float | None = Field(None, ge=0, le=10_000_000)  # from the rider's own start, as their page counts it
    lane_m: float = Field(2, ge=0, le=15)
    finished_s: float | None = Field(None, ge=0, le=24 * 3600)
    cda: float = Field(0.32, ge=0.1, le=1.2)  # the rider's drag area, m2: the wake they leave depends on it
    # the rider's height, cm, within the page's own field (virtual-ride.html #height): the others draw them at it
    height_cm: int = Field(178, ge=70, le=220)
    # the kit the rider wears (the page's own ids: a team's, "ubt" among them, or a bot's), and the figure a member
    # whose profile names no gender chose: the others draw them so
    kit: str = Field("", pattern=r"^[a-z]{0,16}$", max_length=16)
    figure_female: bool = False
    # the bike's, the helmet's, the glasses' and the gloves' colours the rider chose (the page's own ids); empty, the
    # kit's own, the glasses and the gloves dark
    bike_colour: str = Field("", pattern=r"^[a-z]{0,16}$", max_length=16)
    helmet_colour: str = Field("", pattern=r"^[a-z]{0,16}$", max_length=16)
    glasses_colour: str = Field("", pattern=r"^[a-z]{0,16}$", max_length=16)
    gloves_colour: str = Field("", pattern=r"^[a-z]{0,16}$", max_length=16)
    crossings: list[CrossingIn] = Field(default_factory=list, max_length=50)
    # when the page read the state it sends, Unix milliseconds by the site's clock as the page reckons it from the
    # answers' server_now: the others' pages carry the rider on from it (trainer.live.sample_time); none, as it came
    at_ms: int | None = Field(None, ge=0)
    # what the rider's HUD shows beyond the figures above, for a member who may watch them (specs/715-watching-riders):
    # dropped, not refused, where the page sends what the site cannot take -- the rest of the presence still counts
    watch: Watched | None = None
    # the rider the member watches now, if any (js/watch.js): their HUD comes with them alone -- a coach of twenty
    # riders, watching one at most, got all twenty each second (review); the site keeps no record of it
    watching: int | None = Field(None, ge=1)

    @field_validator("watch", mode="wrap")
    @classmethod
    def _watch_or_none(cls, value, handler):
        try:
            return handler(value)
        except ValidationError:
            return None


class OnlineOut(Schema):
    user_id: int
    name: str
    status: str
    route: str
    mode: str
    group_id: int | None
    # what the group is, as its card names it: a ride or a workout together or a race, a group race or a time trial
    group_kind: GroupKind | None = None
    group_mode: GroupRide.Mode | None = None


class RiderOut(OnlineOut):
    distance_m: float
    speed_ms: float
    cadence_rpm: int | None
    power_w: int
    # as trainer.live.figures_for gives them to this reader: none when the rider sent none, or the reader may not
    w_per_kg: float | None = None
    heart_rate_bpm: int | None = None
    ridden_m: float | None = None
    # the rider's HUD, to a member who may watch them alone (live.figures_for, specs/715-watching-riders)
    watch: Watched | None = None
    lane_m: float
    finished_s: float | None
    # how long before the answer's server_now the rider's page read this state: their way to the site counted when
    # their page said when it read it (PresenceIn.at_ms)
    age_s: float
    cda: float = 0.32
    height_cm: int = 178
    kit: str = ""
    bike_colour: str = ""  # over the kit's, where the rider chose one
    helmet_colour: str = ""
    glasses_colour: str = ""
    gloves_colour: str = ""
    headlight: str = ""
    bib: str = ""
    group: str = ""
    female: bool = False  # the rider's profile says a woman: the others' pages draw a woman on the bike
    team: str = ""  # the team the rider's profile names: the others' pages write it on the back of a bot's kit
    # a member of the ride or race whose page went off on its road: stood grey where they last were (live.away_beside)
    away: bool = False
    # whether the asking member may watch the rider through their eyes (live.watchable_by, specs/715-watching-riders):
    # never one stood grey
    watchable: bool = False


class PresenceOut(Schema):
    server_now: datetime
    online: list[OnlineOut]
    groups: list[GroupOut]
    riders: list[RiderOut]


# -- Helpers ---------------------------------------------------------------


def _member(user, membership: GroupRideMember | None = None) -> GroupMemberOut:
    if membership is None or not membership.bib:
        return GroupMemberOut(user_id=user.pk, name=user.public_display_name)
    return GroupMemberOut(
        user_id=user.pk, name=user.public_display_name, bib=membership.bib, group=race.group_of(membership)
    )


def _sees_event(user, competition: Competition) -> bool:
    """Whether the member may open the event a race is held by: published -- approved, not deleted -- and theirs."""
    return (
        competition.status == Competition.Status.APPROVED and not competition.is_deleted and can_see(user, competition)
    )


def _shown(group: GroupRide, user, closed: bool | None = None, member: bool | None = None) -> bool:
    """A cancelled ride or race is nobody's. One an event holds is the business of whoever may open the event, its host
    and its riders; any other is everybody's. The event that holds it -- one at most -- is the one it is raced for,
    else the one whose page opens it: an invite-only event made from a ride gathered on the page kept it in every lobby
    (specs/716-invite-only-virtual-rides). A closed ride (live.closed_rides; ``closed`` and ``member`` when the caller
    asked for many at once) is shown to whoever may open its event, a race with protocols to whoever may open the event
    it is raced for. A lobby lists, a link opens and joining takes only a race shown to the member: one whose event they
    cannot open would send them to register on a page that does not open for them."""
    if group.cancelled:
        return False  # nobody's any more, its host's neither (the maintainer, 2026-12-22)
    if group.host_id == user.pk:
        return True
    event = group.competition
    if event is None and not (live.is_closed(group) if closed is None else closed):
        return True
    if member is None:
        member = any(m.user_id == user.pk for m in group.memberships.all())
    if member:
        return True
    # a race with protocols follows the event it is raced for: its riders register through it.
    # shortcut: each closed ride or race someone rides costs a presence call a query or two (its event, the reader's
    # invitation); judge can_see for many events at once if many closed ones are ever ridden at a time
    if event is not None:
        return _sees_event(user, event)
    return any(_sees_event(user, held) for held in live.events_of(group))


def _shown_among(groups: list[GroupRide], user, members: set[int] | None = None) -> list[GroupRide]:
    """The rides and races of ``groups`` shown to the member (_shown): which are closed asked once for them all;
    ``members``, the ones of them the member is in, when the groups do not bring their memberships along."""
    closed = set(live.closed_rides().filter(pk__in=[g.pk for g in groups]).values_list("pk", flat=True))
    return [g for g in groups if _shown(g, user, g.pk in closed, None if members is None else g.pk in members)]


def _event_out(competition: Competition, registered: bool) -> RaceEventOut:
    return RaceEventOut(
        id=competition.pk,
        title=localize_field(competition, "title"),
        url=competition.get_absolute_url(),
        registered=registered,
        register_url=reverse("registrations:register", kwargs={"pk": competition.pk}),
        participants_url=reverse("registrations:participant_list", kwargs={"pk": competition.pk}),
    )


def _answer(group: GroupRide, user, language: str | None = None) -> GroupOut:
    """One race's card, read again with its members, their registrations and categories at once, as the lobby reads
    its races: read member by member, a race with a hundred riders cost three hundred queries an answer."""
    fresh = (
        GroupRide.objects.select_related("host", "competition")
        .prefetch_related("memberships__user", "memberships__registration__category")
        .get(pk=group.pk)
    )
    return _group_out(fresh, user, language=language)


def _workout_out(group: GroupRide, user, language: str | None) -> GroupWorkoutOut | None:
    """The group's workout for all as ``user`` rides it -- its cues and a ready workout's name in ``language``, the
    page's -- or None when each rides their own."""
    if not group.workout:
        return None
    language = language or translation.get_language()
    name, kept = group.workout["name"], group.workout["steps"]
    # a few queries, for a group that sets a workout alone: a lobby lists few at a time
    ridden = workout_steps.expand(kept, ftp.reference(user), language)
    return GroupWorkoutOut(
        name=(name.get(language) or next(iter(name.values()), "")) if isinstance(name, dict) else name,
        steps=ridden["steps"],
        needs_ftp=ridden["needs_ftp"],
        ftp_w=ridden["ftp_w"],
        in_watts=workout_steps.in_watts(kept),
        workout_id=group.workout.get("workout_id"),
        ready_id=group.workout.get("ready_id"),
    )


def _group_out(group: GroupRide, user, registered: set[int] | None = None, language: str | None = None) -> GroupOut:
    """A race's card for the member; ``registered``: the events of a lobby's races they hold a registration for,
    found for all of them at once (race.registered_for), else asked for this race's own."""
    # the lobby's races come with their members, their registrations and categories (live.open_groups)
    # in the order they came in: the page lines them up on its start's grid so (js/pack.js)
    memberships = sorted(group.memberships.all(), key=lambda m: (m.joined_at, m.pk))
    mine = next((m for m in memberships if m.user_id == user.pk), None)
    back = live.left_off(group, mine)
    me = None
    # a rider of a race with protocols once given their bib, of a time trial without one as they joined
    if mine and (mine.bib if group.competition_id else group.mode == GroupRide.Mode.ITT):
        me = RaceMeOut(
            bib=mine.bib,
            group=race.group_of(mine) if group.competition_id else "",
            laps=race.laps_of(mine),
            start_offset_s=race.start_offset_s(group, mine),
        )
    return GroupOut(
        id=group.pk,
        route=group.route,
        route_name=group.route_name,
        start_at=group.start_at,
        # none when its host's account was deleted and no event's author took it on (trainer/pairs.py): the page
        # names it so itself
        host=_member(group.host) if group.host is not None else GroupMemberOut(user_id=0, name=""),
        members=[_member(m.user, m) for m in memberships],
        is_member=mine is not None,
        is_host=group.host_id == user.pk,
        left=mine is not None and mine.left_at is not None,
        abandons=live.abandons(group, mine),
        route_changed=group.host_id == user.pk
        and group.shape_v is not None
        and group.shape_v != shapes.site_shapes().get(group.route, {}).get("v"),
        cancelled=group.cancelled,
        wind_ms=group.wind_ms,
        wind_from_deg=group.wind_from_deg,
        start_m=group.start_m,
        finish_m=group.finish_m,
        controls=group.controls or [],
        kind=GroupKind(group.kind),
        # its event named to whoever may open it (_shown: the lobby lists it to them, its host and its riders)
        event=_event_out(
            group.competition,
            group.competition_id
            in (registered if registered is not None else race.registered_for(user, {group.competition_id})),
        )
        if group.competition and _sees_event(user, group.competition)
        else None,
        mode=GroupRide.Mode(group.mode),
        group_gap_s=group.group_gap_s,
        itt_interval_s=group.itt_interval_s,
        draft_between_groups=group.draft_between_groups,
        me=me,
        show_ghosts=group.show_ghosts,
        discord_invite_url=group.discord_invite_url,
        resume_m=back,
        resume_finished_s=mine.finished_s if mine is not None and back is not None else None,
        workout=_workout_out(group, user, language),
    )


def _runs(group: GroupRide, user) -> bool:
    """Whether the member runs the race -- cancels it, changes its wind: its host, or an admin."""
    return group.host_id == user.pk or roles.at_least(user, roles.Role.ADMIN)


def _open_group(group_id: int, user) -> GroupRide:
    """A race still on, for the member to act on: one they may not see -- a cancelled one too -- answers 404."""
    group = get_object_or_404(GroupRide.objects.select_related("host", "competition"), pk=group_id)
    if not _shown(group, user):
        raise Http404
    return group


def _online_out(row: LiveRider, speaks: int) -> dict:
    """A rider on the page as the asking page or app is told of them: to one before a workout together (``speaks``),
    a rider of one rides their workout, with no group it would take for a race (specs/723-group-workouts)."""
    group = row.group if row.group and _known_to([row.group], speaks) else None
    return {
        "user_id": row.user_id,
        "name": row.user.public_display_name,
        "status": row.status,
        "route": row.route,
        "mode": row.mode,
        "group_id": group.pk if group else None,
        "group_kind": group.kind if group else None,
        "group_mode": group.mode if group else None,
    }


def _page_language(request) -> str:
    """The language of the page the trainer runs in, which it names on every call (X-Page-Language), for what a
    ride takes out in words: the invitation on Strava and intervals.icu. A profile's own choice still comes first
    (trainer/invitation.py); without the header, the request's language stands."""
    code = request.headers.get("X-Page-Language", "")
    try:
        return translation.get_supported_language_variant(code) if code else translation.get_language()
    except LookupError:
        return translation.get_language()


def _in_page_language(request):
    return translation.override(_page_language(request))


def _away_out(member: GroupRideMember, group: GroupRide, now) -> RiderOut:
    """A member whose page went off on the ride's road, as the others draw them: stood where they last were, in what
    they rode in when the site last saw their page."""
    user = member.user
    row = getattr(user, "live_ride", None)  # read with the members (live.away_beside); none: no page since
    return RiderOut(
        user_id=user.pk,
        name=user.public_display_name,
        status=LiveRider.Status.RIDE,
        route=group.route,
        mode=row.mode if row else VirtualRide.Kind.RACE,
        group_id=group.pk,
        group_kind=GroupKind(group.kind),
        group_mode=GroupRide.Mode(group.mode),
        distance_m=member.distance_m or 0.0,
        speed_ms=0,
        cadence_rpm=0,
        power_w=0,
        lane_m=row.lane_m if row else 2,
        finished_s=member.finished_s,
        age_s=max(0.0, (now - member.seen_at).total_seconds()),
        # to a hundredth on the way out too: a row last written before the drag area came rounded holds it to a
        # thousandth, of the exact weight, while its rider stays away (review of #714)
        cda=round(row.cda, 2) if row else 0.32,
        height_cm=row.height_cm if row else 178,
        kit=row.kit if row else "",
        bike_colour=row.bike_colour if row else "",
        helmet_colour=row.helmet_colour if row else "",
        glasses_colour=row.glasses_colour if row else "",
        gloves_colour=row.gloves_colour if row else "",
        bib=member.bib if group.competition_id else "",
        group=race.group_of(member) if group.competition_id and member.bib else "",
        female=_drawn_female(row) if row else user.gender == User.Gender.FEMALE,
        team=user.team,
        away=True,
    )


def _drawn_female(row: LiveRider) -> bool:
    """Whether the others draw a woman: as the profile says, else as the member chose their figure."""
    if row.user.gender in (User.Gender.FEMALE, User.Gender.MALE):
        return row.user.gender == User.Gender.FEMALE
    return row.figure_female


# -- The desktop app's sign-in (issue #618) -----------------------------------


class AppTokenIn(Schema):
    code: str = Field(max_length=200)
    code_verifier: str = Field(max_length=128)
    redirect_uri: str = Field(max_length=100)
    installation: str = Field(max_length=64)


class AppTokenOut(Schema):
    token: str
    id: int
    user_id: int
    name: str
    # the language the account speaks, "" while it follows the page's: the app takes it as it signs in
    language: str = ""


class AppTokenListOut(Schema):
    id: int
    name: str
    created_at: datetime
    last_used_at: datetime | None
    # the token this request came with (through an app token, the only one listed)
    this: bool


@router.post("/app/token", response=AppTokenOut, auth=None, summary="Exchange the desktop app's code for its token")
def app_token(request, payload: AppTokenIn):
    """The code the allow page sent the app, with the verifier of its PKCE challenge, the loopback address and the
    installation it was given to: once, within five minutes. The member's earlier token of that installation goes."""
    made = app_tokens.exchange(payload.code, payload.code_verifier, payload.redirect_uri, payload.installation)
    if made is None:
        raise HttpError(HTTPStatus.BAD_REQUEST, _("The code is not valid any more: sign in from the app again"))
    token, row = made
    return AppTokenOut(
        token=token,
        id=row.pk,
        user_id=row.user_id,
        name=row.user.public_display_name,
        language=row.user.preferred_language,
    )


class LanguageIn(Schema):
    language: str = Field(max_length=10)


@router.put(
    "/me/language", response={204: None}, auth=virtual_ride_auth, summary="The language the member's account speaks"
)
def set_language(request, payload: LanguageIn):
    """The account's language, as the site's own switch sets it: the desktop app's menu changes it here, so the app,
    the site and the account's mails speak one language (issue #618). One of the site's languages."""
    if payload.language not in dict(site_settings.LANGUAGES):
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, _("Not one of the site's languages"))
    # the member's own row: through the app's token the request's user is a copy with a member's powers, never saved
    User.objects.filter(pk=request.user.pk).update(preferred_language=payload.language)
    return Status(HTTPStatus.NO_CONTENT, None)


@router.get("/app/tokens", response=list[AppTokenListOut], auth=virtual_ride_auth, summary="My desktop apps' tokens")
def app_token_list(request):
    """The member's app tokens; through an app token, that token alone (the others are managed in the cabinet)."""
    through = getattr(request, "app_token", None)
    mine = AppToken.objects.filter(user=request.user)
    if through is not None:
        mine = mine.filter(pk=through.pk)
    return [
        AppTokenListOut(
            id=t.pk,
            name=t.name,
            created_at=t.created_at,
            last_used_at=t.last_used_at,
            this=through is not None and t.pk == through.pk,
        )
        for t in mine
    ]


@router.delete(
    "/app/tokens/{token_id}",
    response={HTTPStatus.NO_CONTENT: None},
    auth=virtual_ride_auth,
    summary="Revoke one of my desktop apps' tokens",
)
def app_token_revoke(request, token_id: int):
    """Through an app token only that token itself goes -- the app signing out; the member's session or personal
    token revokes any of theirs."""
    through = getattr(request, "app_token", None)
    if through is not None and through.pk != token_id:
        raise HttpError(HTTPStatus.NOT_FOUND, _("No such app token"))
    if not AppToken.objects.filter(user=request.user, pk=token_id).delete()[0]:
        raise HttpError(HTTPStatus.NOT_FOUND, _("No such app token"))
    return HTTPStatus.NO_CONTENT, None


# -- Who is asking ---------------------------------------------------------


@router.get(
    "/me", response=MeOut, auth=[AppTokenAuth(), OptionalApiTokenAuth()], summary="Who the trainer page is riding for"
)
def me(request):
    user = request.auth if request.auth.is_authenticated else request.user
    if not user.is_authenticated or needs_email_confirmation(user):
        return MeOut(
            authenticated=False,
            unconfirmed=user.is_authenticated,
            profile_url=reverse("account_profile") if user.is_authenticated else "",
            login_url=reverse("account_login"),
            signed_in_url=reverse("virtual_ride_signed_in"),
            page_url=reverse("virtual_ride"),
            features=list(protocol.APP_FEATURES),
            protocol={"oldest": protocol.OLDEST, "current": protocol.CURRENT},
            shapes=shapes.site_shapes(),
        )
    connection = StravaConnection.objects.filter(user=user).first()
    sent = services.state(user)
    return MeOut(
        authenticated=True,
        user_id=user.pk,
        name=user.public_display_name,
        signed_in_as=user_display(user),
        language=request.user.preferred_language,
        profile_url=reverse("account_profile"),
        training_url=reverse("training_records"),
        profile_edit_url=reverse("account_profile_edit"),
        team=user.team,
        page_url=reverse("virtual_ride"),
        event_draft_url=reverse("calendar_submit_draft"),
        # the member's own role: through the desktop app's token "Add it to the calendar" opens the site, which asks
        organizes=roles.at_least(request.user, roles.PUBLISH_EVENTS),
        female=user.gender == User.Gender.FEMALE,
        male=user.gender == User.Gender.MALE,
        discord_rooms=discord.configured() and roles.at_least(user, roles.OPEN_DISCORD_ROOMS),
        strava_available=strava.available(),
        strava_connected=connection is not None,
        strava_athlete=connection.athlete_name if connection else "",
        strava_connect_url=reverse("virtual_ride_strava_connect") if strava.available() else "",
        strava_segments=strava.available() and strava.reads_segments(connection),
        strava_segments_url=reverse("virtual_ride_strava_connect") + "?segments=1" if strava.available() else "",
        intervals_available=sent[services.INTERVALS]["available"],
        intervals_connected=sent[services.INTERVALS]["connected"],
        intervals_athlete=sent[services.INTERVALS]["athlete"],
        features=list(protocol.APP_FEATURES),
        protocol={"oldest": protocol.OLDEST, "current": protocol.CURRENT},
        shapes=shapes.site_shapes(),
    )


# -- Rides and records -----------------------------------------------------


# A ride sent later keeps its own date, unless the date cannot be its own: ahead of the site's clock, or before the
# virtual ride was ridden anywhere (FR-DSK-013) -- then it is dated now, and the site's log says so
RIDES_FROM = datetime(2020, 1, 1, tzinfo=UTC)


def _ridden_at(said: datetime | None, user) -> datetime:
    now = timezone.now()
    if said is None:
        return now
    if said.tzinfo is None or said > now or said < RIDES_FROM:
        logger.warning("A ride of member %s said it finished at %s; dated now instead", user.pk, said.isoformat())
        return now
    return said


def _saved_twin(user, client_id: str):
    """The ride the desktop app saved before under the same client id (FR-DSK-013), or None: its retry, or two uploads
    at once -- a timeout during a slow track's write and the retry --, answered with it, never a second ride."""
    return VirtualRide.objects.filter(user=user, client_id=client_id).first() if client_id else None


def _save_once(request, group, data) -> tuple[VirtualRide, bool]:
    """The ride saved, and True; or the twin an upload of the same client id saved meanwhile, and False."""
    try:
        with transaction.atomic():  # a savepoint: the twin's insert is no error of the request's transaction
            ride = VirtualRide.objects.create(user=request.auth, group=group, language=_page_language(request), **data)
        return ride, True
    except IntegrityError:
        twin = _saved_twin(request.auth, data["client_id"])
        if twin is None:
            raise
        return twin, False


def _saved(ride: VirtualRide, found=(), strava_out=None, intervals_out=None, ftp_test=None) -> dict:
    """The answer to saving a ride, the ride itself in it for its schema to read once: made into its schema here, it
    was read again off the schema's own object, where what is resolved from the ride -- its group's kind and mode,
    its race's event -- found no ride and came out null (review, 2026-12-14)."""
    return {
        "ride": ride,
        "records": list(found),
        "strava": strava_out,
        "intervals": intervals_out,
        "ftp_test": ftp_test,
    }


def _held(ride: VirtualRide, rule: str) -> dict:
    """The answer to a ride saved before under the same client id -- the desktop app's retry, the web page's kept ride
    sent again when its first try's answer was lost (issue #730) --: its first save's, as the site knows it now: the
    records it set against the rides before it, its FTP test, where it stands with Strava and intervals.icu. The ride
    alone said it set none and went nowhere, and the results lost what its first save had done (review, cycle 5).
    ``rule``: a workout together's test rule for all, as its first save read it."""
    to_strava = StravaUpload.objects.filter(ride=ride).first() or services.queued(ride, services.STRAVA)
    to_intervals = IntervalsUpload.objects.filter(ride=ride).first() or services.queued(ride, services.INTERVALS)
    return _saved(
        ride,
        records.new_records(ride.user, ride),
        _strava_out(to_strava) if to_strava else None,
        _intervals_out(to_intervals) if to_intervals else None,
        saving.test_of(ride, rule),
    )


def _rule_named(user, group_id: int | None) -> str:
    """The test rule for all of the workout together a resent ride's page names, read as its first save read it
    (_ridden_for_all): a rider who left before the save keeps no group on the ride, nor the creator's own workout as
    theirs (review, cycle 6)."""
    group = GroupRide.objects.filter(pk=group_id, memberships__user=user).first() if group_id is not None else None
    if group is None or group.kind != GroupRide.Kind.PLAN or not group.workout:
        return ""
    return group.workout.get("test_rule", "")


def _time_on_its_route(ride: VirtualRide, said: float | None, named: bool, laps: int) -> None:
    """The ride's time on its route, kept once its start and its group are the site's own: what its page said, or a
    whole race's own time (trainer.records.route_time) -- of a ride that named no time at all: one that named none
    (null) has none, a whole race too, its one lap ridden with demo mode in it (review, 2026-12-14). With it, how
    many whole laps of the route the ride rode (``laps``, trainer.records.route_laps): the route's attempts."""
    if said is None and named:
        return
    ride.route_time_s = records.route_time(ride, said)
    if ride.route_time_s is not None:
        ride.route_laps = records.route_laps(ride, laps)
        ride.save(update_fields=["route_time_s", "route_laps"])


def _ridden_for_all(group: GroupRide, user, data: dict) -> str:
    """A workout together's one workout for all is the ride's workout, whatever a page says (spec 723: it counts where
    the workout ridden alone counts): the ready one it was copied from, the creator's own for the creator alone. Its
    FTP test's rule, as gathered, is returned: it counts for everyone who rode it."""
    if group.kind != GroupRide.Kind.PLAN or not group.workout:
        return ""
    data["workout"] = saving.workout_of(user, group.workout.get("workout_id"))
    data["ready_workout"] = saving.ready_of(group.workout.get("ready_id"))
    return group.workout.get("test_rule", "")


def _mark_demo(member: GroupRideMember, power_source: str) -> None:
    """A ride of a group race saved in demo mode, its power set by hand, marks the rider's membership: deleting the
    ride leaves the mark, by which the participants' rating counts the race's row for nothing (ratings/results.py)."""
    if power_source == VirtualRide.PowerSource.DEMO and not member.rode_demo:
        member.rode_demo = True
        member.save(update_fields=["rode_demo"])


@router.post(
    "/rides",
    response={HTTPStatus.CREATED: SavedRideOut, HTTPStatus.OK: SavedRideOut},
    auth=virtual_ride_auth,
    summary="Save a finished ride",
)
def save_ride(request, payload: RideIn):
    data = payload.dict()
    # a retried upload of the desktop app: the ride it sent before, saved once (FR-DSK-013)
    kept = _saved_twin(request.auth, data["client_id"])
    if kept is not None:
        return Status(HTTPStatus.OK, _held(kept, _rule_named(request.auth, data["group_id"])))
    data["finished_at"] = _ridden_at(data.pop("finished_at"), request.auth)
    data["route_name"] = records.name_now(data["route"], data["route_name"])
    group_id = data.pop("group_id")
    track = data.pop("track")
    rr = data.pop("rr") or []
    said_route_time, said_laps = data.pop("route_time_s"), data.pop("route_laps")
    data["workout"] = saving.workout_of(request.auth, data.pop("workout_id"))
    data["ready_workout"] = saving.ready_of(data.pop("ready_id"))
    data["started_at"] = saving.started_at(data["finished_at"], track, data["duration_s"])
    data["ridden_on"] = saving.ridden_on(data["ridden_on"], data["started_at"])
    data.update(saving.track_sums(track))
    data.update(cooldown.ridden(data["kind"], data["distance_m"], track))
    group = None
    test_rule = ""
    if group_id is not None:
        joined = get_object_or_404(GroupRide, pk=group_id)
        mine = joined.memberships.filter(user=request.auth).first()
        if mine is None:
            raise HttpError(HTTPStatus.FORBIDDEN, "You did not ride in this group race")
        test_rule = _ridden_for_all(joined, request.auth, data)
        # a group race is ridden in its host's wind and from its start, whatever a page says
        data.update(wind_ms=joined.wind_ms, wind_from_deg=joined.wind_from_deg, start_m=joined.start_m)
        _mark_demo(mine, data["power_source"])
        # and to its finish -- but by one who left it by hand: their ride is their own, out of its places, ended where
        # they left it
        if mine.left_at is None:
            group = joined
            data.update(finish_m=joined.finish_m)
    with transaction.atomic():
        if group is not None:
            # Members finishing together take turns, so each ranking sees the rides saved before it.
            group = GroupRide.objects.select_for_update().get(pk=group.pk)
        ride, new = _save_once(request, group, data)
        if not new:
            return Status(HTTPStatus.OK, _held(ride, test_rule))
        _time_on_its_route(ride, said_route_time, "route_time_s" in payload.model_fields_set, said_laps)
        if group is not None:
            records.rank_group(group)
            ride.refresh_from_db(fields=["place", "field_size"])
        trained = saving.after_save(ride, test_rule)
        found = records.new_records(request.auth, ride)  # its power counted no more where a copy of it was left out
        if track:
            # last, so a save that fails before it leaves no file behind; one whose file fails saves nothing
            try:
                tracks.keep(ride, track, rr)
            except tracks.NotWrittenError:
                with _in_page_language(request):
                    message = _(
                        "The ride was not saved: the site could not write its track file. "
                        "The site's administrators have been told."
                    )
                raise HttpError(HTTPStatus.SERVICE_UNAVAILABLE, message) from None
    # every service the member connected with its box on gets the ride; demo power is not a ride to show
    with _in_page_language(request):
        to_strava, to_intervals = services.send_saved(ride)
    strava_out = _strava_out(to_strava) if to_strava else None
    intervals_out = _intervals_out(to_intervals) if to_intervals else None
    return Status(HTTPStatus.CREATED, _saved(ride, found, strava_out, intervals_out, trained["ftp_test"]))


def _strava_on(user) -> bool:
    return strava.available() and StravaConnection.objects.filter(user=user).exists()


def _resume_at(upload) -> datetime | None:
    return upload.until if isinstance(upload, services.Queued) else None


def _strava_out(upload: StravaUpload | services.Queued) -> StravaOut:
    return StravaOut(
        status=upload.status, activity_url=upload.activity_url, error=upload.error, resume_at=_resume_at(upload)
    )


@router.post(
    "/rides/{ride_id}/strava", response=StravaOut, auth=virtual_ride_auth, summary="Send one of my rides to Strava"
)
def send_to_strava(request, ride_id: int):
    """Again after a failure, or a ride saved before Strava was connected: it goes as a Virtual Ride."""
    ride = get_object_or_404(VirtualRide, pk=ride_id, user=request.auth)
    sent = StravaUpload.objects.filter(ride=ride).first()
    if sent is not None and sent.status != StravaUpload.Status.FAILED:
        # on Strava already, or on its way: sending it again would only come back a duplicate
        return _strava_out(strava.refresh(sent))
    if not _strava_on(request.auth):
        raise HttpError(HTTPStatus.CONFLICT, _("Connect Strava in your profile first"))
    if not services.sendable(ride):
        raise HttpError(
            HTTPStatus.CONFLICT,
            _("This ride has no track to send: rides in demo mode and rides saved without one stay here"),
        )
    services.again_one(ride, services.STRAVA)
    with _in_page_language(request):
        sent = strava.upload(ride)
    return _strava_out(sent if sent is not None else services.Queued(limits.paused_until(services.STRAVA)))


@router.get(
    "/rides/{ride_id}/strava", response=StravaOut, auth=virtual_ride_auth, summary="How my ride's Strava upload went"
)
def strava_status(request, ride_id: int):
    """A ride not sent yet that Strava is to have answers "queued"; one that is not to, 404."""
    ride = get_object_or_404(VirtualRide, pk=ride_id, user=request.auth)
    upload = StravaUpload.objects.filter(ride=ride).first()
    if upload is not None:
        return _strava_out(strava.refresh(upload))
    waits = services.queued(ride, services.STRAVA)
    if waits is None:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found")
    return _strava_out(waits)


def _intervals_out(upload: IntervalsUpload | services.Queued) -> IntervalsOut:
    # a ride another sender is sending is on its way, as a queued one is
    status = services.QUEUED if upload.status == IntervalsUpload.Status.SENDING else upload.status
    return IntervalsOut(
        status=status, activity_url=upload.activity_url, error=upload.error, resume_at=_resume_at(upload)
    )


@router.post(
    "/rides/{ride_id}/intervals",
    response=IntervalsOut,
    auth=virtual_ride_auth,
    summary="Send one of my rides to intervals.icu",
)
def send_to_intervals(request, ride_id: int):
    """Again after a failure, or a ride saved before intervals.icu was connected or its box turned on."""
    ride = get_object_or_404(VirtualRide, pk=ride_id, user=request.auth)
    sent = IntervalsUpload.objects.filter(ride=ride).first()
    if sent is not None and sent.status == IntervalsUpload.Status.DONE:
        return _intervals_out(sent)  # there already: sending it again would only make a second activity
    if not (intervals.available() and IntervalsConnection.objects.filter(user=request.auth).exists()):
        raise HttpError(HTTPStatus.CONFLICT, _("Connect intervals.icu in your profile first"))
    if not services.sendable(ride):
        raise HttpError(
            HTTPStatus.CONFLICT,
            _("This ride has no track to send: rides in demo mode and rides saved without one stay here"),
        )
    services.again_one(ride, services.INTERVALS)
    with _in_page_language(request):
        sent = intervals.upload(ride)
    return _intervals_out(sent if sent is not None else services.Queued(limits.paused_until(services.INTERVALS)))


@router.get(
    "/rides/{ride_id}/intervals",
    response=IntervalsOut,
    auth=virtual_ride_auth,
    summary="How my ride's intervals.icu upload went",
)
def intervals_status(request, ride_id: int):
    """A ride not sent yet that intervals.icu is to have answers "queued"; one that is not to, 404."""
    ride = get_object_or_404(VirtualRide, pk=ride_id, user=request.auth)
    upload = IntervalsUpload.objects.filter(ride=ride).first()
    if upload is not None:
        return _intervals_out(upload)
    waits = services.queued(ride, services.INTERVALS)
    if waits is None:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found")
    return _intervals_out(waits)


# -- Where my rides go -----------------------------------------------------


def _services_out(user) -> ServicesOut:
    sent, waits = services.state(user), services.sending(user)
    return ServicesOut(
        strava=ServiceOut(**sent[services.STRAVA], **waits[services.STRAVA]),
        intervals=ServiceOut(**sent[services.INTERVALS], **waits[services.INTERVALS]),
        strava_connect_url=reverse("virtual_ride_strava_connect") if strava.available() else "",
    )


@router.get("/services", response=ServicesOut, auth=virtual_ride_auth, summary="Where my rides go")
def my_services(request):
    return _services_out(request.auth)


@router.post(
    "/services/{service}/resend",
    response=ServicesOut,
    auth=virtual_ride_auth,
    summary="Send again my rides that wait for one of my services",
)
def resend_to_service(request, service: Service):
    """What the service refused gets the site's tries anew, and the site sends what waits at once, as its limits let
    it (the maintainer, 2026-12-05: "Send again" beside the service's line on the profile)."""
    done = services.again(request.auth, service)
    if done is services.Again.NOT_CONNECTED:
        raise HttpError(HTTPStatus.CONFLICT, _("Connect the service in your profile first"))
    if done is services.Again.TOO_SOON:
        raise HttpError(
            HTTPStatus.TOO_MANY_REQUESTS, _("Your rides are on their way already: send them again in a minute.")
        )
    return _services_out(request.auth)


@router.post(
    "/services/intervals",
    response={HTTPStatus.CREATED: ServicesOut},
    auth=virtual_ride_auth,
    summary="Connect my intervals.icu with my API key",
)
def connect_intervals(request, payload: IntervalsConnectIn):
    """The key is checked with intervals.icu, then kept sealed; it is never given back."""
    if not intervals.available():
        raise HttpError(HTTPStatus.CONFLICT, _("intervals.icu is not offered on this site"))
    try:
        intervals.connect(request.auth, payload.api_key.get_secret_value())
    except intervals.TooManyTriesError as exc:
        raise HttpError(HTTPStatus.TOO_MANY_REQUESTS, str(exc)) from None
    except intervals.IntervalsError as exc:
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, str(exc)) from None
    return Status(HTTPStatus.CREATED, _services_out(request.auth))


@router.delete(
    "/services/intervals",
    response={HTTPStatus.NO_CONTENT: None},
    auth=virtual_ride_auth,
    summary="Disconnect my intervals.icu",
)
def disconnect_intervals(request):
    connection = IntervalsConnection.objects.filter(user=request.auth).first()
    if connection is not None:
        intervals.disconnect(connection)
    return Status(HTTPStatus.NO_CONTENT, None)


def _from_intervals(read):
    """A read of the member's intervals.icu, its failures as the API answers them."""
    if not intervals.available():
        raise HttpError(HTTPStatus.CONFLICT, _("intervals.icu is not offered on this site"))
    try:
        return read()
    except intervals.NotConnectedError as exc:
        raise HttpError(HTTPStatus.CONFLICT, str(exc)) from None
    except intervals.NotFoundError as exc:
        raise HttpError(HTTPStatus.NOT_FOUND, str(exc)) from None
    except intervals.NotRideableError as exc:  # no steps, or power without an FTP: trying again changes nothing
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, str(exc)) from None
    except intervals.TooManyTriesError as exc:
        raise HttpError(HTTPStatus.TOO_MANY_REQUESTS, str(exc)) from None
    except intervals.IntervalsError as exc:
        raise HttpError(HTTPStatus.SERVICE_UNAVAILABLE, str(exc)) from None


@router.get(
    "/intervals/workouts",
    response=list[PlannedWorkoutOut],
    auth=virtual_ride_auth,
    summary="My cycling workouts planned in intervals.icu, for eight days",
)
def planned_workouts(request, oldest: date | None = None):
    """From ``oldest`` (the trainer page sends the rider's own today; the site's by default) for eight days."""
    first = oldest or timezone.localdate()
    return _from_intervals(lambda: intervals.planned_workouts(request.auth, first))


@router.get(
    "/intervals/workouts/{event_id}",
    response=WorkoutOut,
    auth=virtual_ride_auth,
    summary="One of my planned workouts: its steps, the power in watts",
)
def planned_workout(request, event_id: int = Path(..., ge=1, le=2**31 - 1)):  # intervals.icu's ids are int32
    """Read from intervals.icu each time: the site keeps neither the workout nor intervals.icu's FTP. It rides with the
    one FTP the site rides every workout with (Training, FR-712-034): the member's accepted, else intervals.icu's."""
    accepted = ftp.accepted(request.auth)
    return _from_intervals(lambda: intervals.planned_workout(request.auth, event_id, ftp=accepted))


@router.delete(
    "/strava",
    response={HTTPStatus.NO_CONTENT: None},
    auth=virtual_ride_auth,
    summary="Disconnect my Strava: signing in with it, my rides sent there, the live segments",
)
def disconnect_strava(request):
    """One connection, disconnected altogether (the maintainer, 2026-12-05): not when it is the member's only way in."""
    if not strava.forget(request.auth):
        raise HttpError(
            HTTPStatus.CONFLICT,
            _("Add an email address and a password first, otherwise you would have no way to sign in."),
        )
    return Status(HTTPStatus.NO_CONTENT, None)


def _segments_connection(user) -> StravaConnection:
    connection = StravaConnection.objects.filter(user=user).first()
    if connection is None or not strava.available() or not strava.reads_segments(connection):
        raise HttpError(HTTPStatus.CONFLICT, _("Allow Strava to read your segments first"))
    return connection


def _from_strava(read):
    try:
        return read()
    except strava.StravaError as exc:
        if exc.revoked:
            raise HttpError(
                HTTPStatus.CONFLICT, _("Strava no longer accepts this connection: connect it again")
            ) from None
        raise HttpError(HTTPStatus.SERVICE_UNAVAILABLE, str(exc)) from None


@router.get(
    "/strava/segments",
    response=list[StarredSegmentOut],
    auth=virtual_ride_auth,
    summary="My starred Strava segments, for the live segments",
)
def starred_segments(request):
    """Read from Strava each time, for the member's own ride: the site keeps nothing of it."""
    connection = _segments_connection(request.auth)
    return _from_strava(lambda: strava.starred_segments(connection))


@router.get(
    "/strava/segments/{segment_id}",
    response=SegmentOut,
    auth=virtual_ride_auth,
    summary="One of my Strava segments with my efforts on it",
)
def strava_segment(request, segment_id: int = Path(..., ge=1, le=2**53)):
    connection = _segments_connection(request.auth)
    return _from_strava(lambda: strava.segment(connection, segment_id))


@router.get("/rides/{ride_id}/file", auth=virtual_ride_auth, summary="One of my rides as a file")
def ride_as_file(request, ride_id: int):
    """The ride as the file Strava and intervals.icu get of it (the maintainer, 2026-12-14: the cabinet's rows link
    to the services, and to the file itself too): a FIT activity. 404 for another member's ride, and for one the
    services would not take either: ridden in demo mode, or with no track -- saved without one, or its file lost from
    the disk."""
    ride = get_object_or_404(VirtualRide, pk=ride_id, user=request.auth)
    kept = tracks.of(ride) if services.sendable(ride) else None
    if kept is None:
        raise HttpError(HTTPStatus.NOT_FOUND, _("This ride has no track: no file of it can be made"))
    name, body, kind = strava.ride_file(ride, *kept)
    response = HttpResponse(body, content_type=kind)
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    patch_cache_control(response, private=True, no_store=True)  # the member's own ride
    return response


@router.get("/rides", response=list[RideOut], auth=virtual_ride_auth, summary="My rides, newest first")
def list_rides(
    request,
    limit: int = Query(30, ge=1, le=_MAX_HISTORY),
    offset: int = Query(0, ge=0, le=_MAX_OFFSET),
    q: str = Query("", max_length=records.QUERY_MAX),
    demo: bool = True,
):
    """Up to ``limit`` rides a call, 1 to 100. ``offset`` skips that many of the newest: the whole history is read
    call after call, ``offset`` growing by ``limit``, until one brings fewer; ``rides`` of ``/records`` counts them all.
    A ride saved or deleted between two calls moves the rest by one: tell the rides apart by ``id``.

    ``q`` keeps the rides whose route every word of it names, in any of the route's languages and either script, as
    the cabinet's page of all rides finds them; ``demo=false`` leaves out the rides ridden in demo mode.
    """
    # a ride's group and its track alone: the services' uploads and the race's event a page's row names are not read
    rides = records.history(request.auth).select_related(None).select_related("group", "track")
    if not demo:
        rides = rides.exclude(power_source=VirtualRide.PowerSource.DEMO)
    return list(records.named(rides, q)[offset : offset + limit])


@router.delete(
    "/rides/{ride_id}", response={HTTPStatus.NO_CONTENT: None}, auth=virtual_ride_auth, summary="Delete one of my rides"
)
def delete_ride(request, ride_id: int):
    ride = get_object_or_404(VirtualRide, pk=ride_id, user=request.auth)
    with transaction.atomic():
        # a group race's places come from its saved rides: one gone, the others move up
        group = GroupRide.objects.select_for_update().get(pk=ride.group_id) if ride.group_id else None
        ride.delete()
        if group is not None:
            records.rank_group(group)
    return Status(HTTPStatus.NO_CONTENT, None)


@router.get("/records", response=RecordsOut, auth=virtual_ride_auth, summary="My personal records")
def my_records(request):
    return records.summary(request.auth)


# -- Settings --------------------------------------------------------------


@router.get("/settings", response=TrainerSettingsOut, auth=virtual_ride_auth, summary="My settings on the trainer page")
def my_settings(request):
    kept = TrainerSettings.objects.filter(user=request.auth).first()
    entry = weight.latest(request.auth)
    return TrainerSettingsOut(
        settings=kept.data if kept else {}, saved_at=kept.saved_at if kept else 0,
        weight_kg=float(entry.kg) if entry else None,
    )  # fmt: skip


@router.put(
    "/settings", response=TrainerSettingsKeptOut, auth=virtual_ride_auth, summary="Keep my settings on the trainer page"
)
def keep_settings(request, payload: TrainerSettingsIn):
    """The page's settings with the member's account, stamped by the site's clock, never a device's own.

    A page that had the latest copy (``base``) replaces it; one that was behind -- another device saved
    since -- is handed that copy instead, and takes it.
    """
    if len(json.dumps(payload.settings)) > _MAX_SETTINGS:
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, "The settings are too large to keep")
    with transaction.atomic():
        kept, _created = TrainerSettings.objects.select_for_update().get_or_create(user=request.auth)
        accepted = payload.base >= kept.saved_at
        if accepted:
            now = int(timezone.now().timestamp() * 1000)
            day = payload.day or timezone.localdate()
            data, accepted = weight.from_ride(
                request.auth,
                payload.settings,
                (kept.data or {}).get("mass"),
                kept.saved_at == 0,
                day,
                payload.adopted_kg,
            )
            kept.data, kept.saved_at = data, max(now, kept.saved_at + 1)
            kept.save(update_fields=["data", "saved_at", "updated_at"])
    return TrainerSettingsKeptOut(settings=kept.data, saved_at=kept.saved_at, accepted=accepted)


# -- Group races -----------------------------------------------------------


# the protocol the page or app asking speaks (js/protocol.js), named in the call: one that names none is taken for
# the first, the desktop app's before a workout together (specs/723-group-workouts)
SPEAKS = Query(1, alias="protocol", ge=1, le=32767)


def _known_to(groups, speaks: int) -> list[GroupRide]:
    """The groups a page or app speaking protocol ``speaks`` is given: one older than a workout together is not given
    one -- it would take it for a race."""
    if speaks >= protocol.WORKOUTS_TOGETHER:
        return list(groups)
    return [g for g in groups if g.kind != GroupRide.Kind.PLAN]


@router.get("/groups", response=list[GroupOut], auth=virtual_ride_auth, summary="Group races open to join")
def list_groups(request, speaks: int = SPEAKS):
    groups = _shown_among(_known_to(live.open_groups(), speaks), request.auth)
    registered = race.registered_for(request.auth, {g.competition_id for g in groups if g.competition_id})
    return [_group_out(g, request.auth, registered, _page_language(request)) for g in groups]


def _workout_for_all(payload: GroupIn, user) -> dict | None:
    """A workout together's one workout for all, copied as its creator gathers it (specs/723-group-workouts): one of
    their own workouts or an active ready one; neither asked for, each rides their own."""
    if payload.workout_id is None and payload.ready_id is None:
        return None
    if payload.kind != GroupRide.Kind.PLAN or (payload.workout_id is not None and payload.ready_id is not None):
        raise HttpError(
            HTTPStatus.UNPROCESSABLE_ENTITY, _("One workout for all is a workout together's, one at a time")
        )
    if payload.workout_id is not None:
        own = Workout.objects.filter(pk=payload.workout_id, owner=user).first()
        if own is None:
            raise HttpError(HTTPStatus.NOT_FOUND, _("No such workout"))
        return {"name": own.name, "steps": own.steps, "workout_id": own.pk, "test_rule": own.test_rule}
    ready = ReadyWorkout.objects.filter(pk=payload.ready_id or 0, active=True).first()
    if ready is None:
        raise HttpError(HTTPStatus.NOT_FOUND, _("No such workout"))
    names = {code: getattr(ready, f"name_{code}", "") or ready.name for code, _name in site_settings.LANGUAGES}
    return {"name": names, "steps": ready.steps, "ready_id": ready.pk, "test_rule": ready.test_rule}


def _together_starts_at_once(payload: GroupIn) -> None:
    """A ride or a workout together starts everyone at once and has no event of its own: a time trial and an event's
    timing are a race's. A workout together has no finish nor checkpoints either: each rider's workout ends it."""
    if payload.kind == GroupRide.Kind.PLAN and (payload.finish_m is not None or payload.controls):
        raise HttpError(
            HTTPStatus.UNPROCESSABLE_ENTITY,
            _("A workout together has no finish of its own: each rider's workout ends it"),
        )
    if payload.kind == GroupRide.Kind.RACE or (payload.competition_id is None and payload.mode == GroupRide.Mode.GROUP):
        return
    if payload.kind == GroupRide.Kind.RIDE:
        refusal = _("A ride together starts everyone at once and has no event: gather a race")
    else:
        refusal = _("A workout together starts everyone at once and has no event of its own: gather a race")
    raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, refusal)


def _site_shape(route: str) -> dict:
    """The site's shape of a route a ride is gathered on; a route only a newer app has is refused: nobody could ride it
    here until the site's next update (FR-DSK-016)."""
    shape = shapes.site_shapes().get(route)
    if shape is None:
        raise HttpError(
            HTTPStatus.CONFLICT, _("The site does not have this route yet: it comes with the site's next update.")
        )
    return shape


@router.post(
    "/groups",
    response={HTTPStatus.CREATED: GroupOut},
    auth=virtual_ride_auth,
    summary="Gather a ride or a race together",
)
def create_group(request, payload: GroupIn):
    """A ride or a race on a route: starting in so many seconds, or at a date and time up to a year ahead. A host's
    rides and races start an hour apart at least, as a rider rides one at a time."""
    _together_starts_at_once(payload)
    workout = _workout_for_all(payload, request.auth)
    shape = _site_shape(payload.route)
    now = timezone.now()
    start = payload.start_at or now + timedelta(seconds=payload.start_in_s)
    if timezone.is_naive(start):
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, _("A start needs its time zone"))
    if not now + timedelta(seconds=live.MIN_START_DELAY_S) <= start <= now + live.MAX_AHEAD:
        soonest = {"seconds": live.MIN_START_DELAY_S}
        raise HttpError(
            HTTPStatus.UNPROCESSABLE_ENTITY, _("A group race starts %(seconds)d seconds to a year from now") % soonest
        )
    mine = GroupRide.objects.filter(host=request.auth, cancelled=False, start_at__gt=now)
    if mine.count() >= live.MAX_WAITING:
        many = ngettext(
            "You already have %(n)d group race waiting to start",
            "You already have %(n)d group races waiting to start",
            live.MAX_WAITING,
        )
        raise HttpError(HTTPStatus.CONFLICT, many % {"n": live.MAX_WAITING})
    if mine.filter(start_at__gt=start - live.RACE_GAP, start_at__lt=start + live.RACE_GAP).exists():
        raise HttpError(HTTPStatus.CONFLICT, _("You already have a group race starting within an hour of that time"))
    if payload.discord_room and not roles.at_least(request.auth, roles.OPEN_DISCORD_ROOMS):
        raise HttpError(HTTPStatus.FORBIDDEN, _("Only organizers can open a Discord room"))
    event = _tied_event(payload.competition_id, request.auth)
    with transaction.atomic():
        if event is not None:
            # its row locked, as a cancel, a leave and a delete take it, and asked again: one deleted meanwhile takes no
            # new race, which its delete would have missed (FR-012)
            event = _tied_event(event.pk, request.auth, lock=True)
        group = GroupRide.objects.create(
            route=payload.route,
            route_name=records.name_now(payload.route, payload.route_name),
            kind=payload.kind,
            host=request.auth,
            start_at=start,
            wind_ms=payload.wind_ms,
            wind_from_deg=payload.wind_from_deg,
            start_m=payload.start_m,
            finish_m=payload.finish_m,
            controls=sorted(set(payload.controls)),
            competition=event,
            mode=payload.mode,
            # categories riding apart ride as on routes of their own: no gap between their starts to keep them apart
            group_gap_s=payload.group_gap_s if payload.draft_between_groups else 0,
            itt_interval_s=payload.itt_interval_s,
            draft_between_groups=payload.draft_between_groups,
            show_ghosts=payload.show_ghosts and payload.mode == GroupRide.Mode.ITT,  # a time trial's alone
            shape_v=shape["v"],
            workout=workout,
        )
        # a race with protocols takes its host as a rider only when they are registered for the event
        _enter(group, request.auth, quiet=True)
        if event is not None:
            _opened_by(event, group)
    # an event held in it now takes its days from its rides (issue #614)
    schedule.follow_ride(group)
    # after the race is saved and its transaction over: Discord is not waited for inside it
    note = discord.open_room(group) if payload.discord_room else ""
    answer = _answer(group, request.auth, _page_language(request))
    answer.discord_note = note
    return Status(HTTPStatus.CREATED, answer)


def _tied_event(competition_id: int | None, user, lock: bool = False) -> Competition | None:
    """The event a race is made for, when the member may tie one to it (``race.can_tie``); none asked for, none."""
    if competition_id is None:
        return None
    events = Competition.objects.select_for_update() if lock else Competition.objects
    event = events.filter(pk=competition_id).first()
    if event is None or not race.can_tie(user, event):
        raise HttpError(HTTPStatus.FORBIDDEN, _("Only the event's organizer can make a race for it"))
    return event


def _opened_by(event: Competition, group: GroupRide) -> None:
    """The race's event's page opens it, as an event made from the race on the page does (Competition.virtual_ride),
    when the event opens none yet: a ride and its event are one, their link set once and never moved -- moved, the
    ride left behind held no event (specs/716-invite-only-virtual-rides). Where the event's own ride is cancelled or a
    race it does not hold, its page opens the race it holds (calendar_app.schedule.page_ride)."""
    Competition.objects.filter(pk=event.pk, virtual_ride__isnull=True).update(virtual_ride=group.pk)


class ClosedRoomsOut(Schema):
    closed: int


@router.post(
    "/discord-rooms/close-due", response=ClosedRoomsOut, auth=None, summary="Close the Discord rooms of races over"
)
def close_discord_rooms(request):
    """The nightly cron's call (scripts/close_discord_rooms.py). Open to anyone: it closes only the rooms of races
    over by the site's own clock, or cancelled, so a call more or a call sooner changes nothing."""
    return ClosedRoomsOut(closed=discord.close_due_rooms())


@router.get(
    "/events",
    response=list[RaceEventChoiceOut],
    auth=virtual_ride_auth,
    summary="Events I may make a race with protocols for",
)
def race_events(request):
    """The member's own events that may hold a race (race.can_tie: published, not hidden -- an invite-only one too --,
    registering) and are not over -- every such event for an admin --, soonest first."""
    # from as far back as a place's day can be from the day here: an event's own place may still be on its day
    # (race.can_tie judges by the place)
    since = timezone.localdate() - race.DAYS_APART
    events = Competition.objects.filter(status=Competition.Status.APPROVED, is_deleted=False, is_hidden=False)
    events = events.exclude(date_end__lt=since)
    events = events.filter(date_start__gte=since) | events.filter(date_end__gte=since)
    if not roles.at_least(request.auth, roles.MANAGE_ALL_EVENTS):
        events = events.filter(submitted_by=request.auth)
    chosen = [e for e in events.distinct().order_by("date_start", "pk")[:100] if race.can_tie(request.auth, e)]
    registered = race.registered_for(request.auth, {e.pk for e in chosen})
    return [RaceEventChoiceOut(**_event_out(e, e.pk in registered).dict(), date_start=e.date_start) for e in chosen]


def _enter(group: GroupRide, user, quiet: bool = False) -> None:
    """A rider into a race; in a race with protocols only with a registration for its event, given a bib, the
    race's start list rewritten. ``quiet`` leaves out a rider without one instead of refusing them."""
    event = group.competition
    if event is None:
        # read again under the race's lock: an event taking it meanwhile holds that lock till it commits, and a rider
        # let in between had stayed in a race with protocols with no registration and no bib
        with transaction.atomic():
            locked = GroupRide.objects.select_for_update().filter(pk=group.pk)
            event_now = locked.values_list("competition_id", flat=True).first()
            if event_now is None:
                GroupRideMember.objects.get_or_create(group=group, user=user)
        if event_now is not None:
            _enter(GroupRide.objects.select_related("competition").get(pk=group.pk), user, quiet)
            return
        race.write_start(group)  # a time trial's riders start in the order they joined: its last start moves on
        return
    registration = race.registration_of(user, event)
    if registration is None:
        if quiet:
            return
        link = event.get_absolute_url()
        raise HttpError(HTTPStatus.FORBIDDEN, _("Register for the event first: %(link)s") % {"link": link})
    with transaction.atomic():
        Competition.objects.select_for_update().get(pk=event.pk)  # one bib at a time across all the event's races
        member, _created = GroupRideMember.objects.get_or_create(group=group, user=user)
        member.registration = registration
        try:
            member.bib = race.assign_bib(member)
        except race.NoBibError:
            raise HttpError(HTTPStatus.CONFLICT, _("Your category has no free bib left")) from None
        member.save(update_fields=["registration", "bib"])
    race.write_start(group)


@router.get(
    "/groups/{group_id}", response=GroupOut, auth=virtual_ride_auth, summary="One group race, as a link names it"
)
def get_group(request, group_id: int, speaks: int = SPEAKS):
    """What a shared link opens: the race even when it has started, so the page can say so; a cancelled one is
    nobody's (specs/716-invite-only-virtual-rides) and answers 404, as does a workout together to a page or app that
    does not know one (specs/723-group-workouts)."""
    group = get_object_or_404(GroupRide.objects.select_related("host", "competition"), pk=group_id)
    if not _shown(group, request.auth) or not _known_to([group], speaks):
        raise Http404
    return _answer(group, request.auth, _page_language(request))


@router.post("/groups/{group_id}/join", response=GroupOut, auth=virtual_ride_auth, summary="Join a group race")
def join_group(request, group_id: int):
    group = _open_group(group_id, request.auth)
    if GroupRideMember.objects.filter(group=group, user=request.auth, left_at__isnull=False).exists():
        raise HttpError(HTTPStatus.CONFLICT, _("You left this race: there is no way back into it"))
    # a latecomer joins until the ride is over (live.is_open): they start from its start, the time lost theirs
    if not live.is_open(group):
        raise HttpError(
            HTTPStatus.CONFLICT,
            _("This ride takes no more riders: nobody has ridden it for two hours, or the day after its start is over"),
        )
    _enter(group, request.auth)
    return _answer(group, request.auth, _page_language(request))


@router.post("/groups/{group_id}/leave", response=GroupOut, auth=virtual_ride_auth, summary="Leave a group race")
def leave_group(request, group_id: int):
    """A host who leaves hands the race to the rider who joined next; alone in it, they cancel it. A race with
    protocols, and a ride or race an event's page opens (Competition.virtual_ride), stay their maker's: the event
    announces them -- its host warming up alone an hour before cancelled the ride it announced. A race with protocols
    keeps the bib of a rider who leaves for them. A time trial under way keeps its order: a rider who left it would
    move every later rider's start.

    A race left after the rider's own start is over for them (live.abandons; the maintainer, 2026-12-07): their
    membership stays with its bib and crossings, marked left -- did not finish in its protocol, no way back -- and
    nobody's start moves."""
    opened = _open_group(group_id, request.auth)
    mine = GroupRideMember.objects.filter(group=opened, user=request.auth).first()
    if mine is not None and mine.left_at is not None:
        return _answer(opened, request.auth)  # left for good already: a second leave must not free them to join again
    if mine is not None and live.abandons(opened, mine):
        mine.left_at = timezone.now()
        mine.save(update_fields=["left_at"])
        # off the others' road at once, not with their page's next call
        LiveRider.objects.filter(user=request.auth, group=opened).update(group=None)
        return _answer(opened, request.auth)
    # a race with protocols keeps on its start list everyone who rode it past their start: one past its line has their
    # finish in its streams, which a start list without their bib would leave nobody's
    if mine is not None and opened.competition_id is not None and live.rode_past_start(opened, mine):
        raise HttpError(HTTPStatus.CONFLICT, _("This group race has already started"))
    if opened.mode == GroupRide.Mode.ITT and opened.start_at <= timezone.now():
        raise HttpError(HTTPStatus.CONFLICT, _("This group race has already started"))
    with transaction.atomic():
        # the event before the race, in the order a cancel and a join take them: the other way round, a leave and a
        # cancel at once each held what the other waited for (review, cycle 7)
        if opened.competition_id is not None:
            Competition.objects.select_for_update().filter(pk=opened.competition_id).first()
        group = GroupRide.objects.select_for_update().get(pk=group_id)
        gone = GroupRideMember.objects.filter(group=group, user=request.auth).first()
        if group.competition_id is not None and gone is not None and gone.bib and gone.registration_id:
            Competition.objects.select_for_update().get(pk=group.competition_id)  # the bib pool, as a join locks it
            group.kept_bibs[str(gone.registration_id)] = gone.bib
            group.save(update_fields=["kept_bibs"])
        GroupRideMember.objects.filter(group=group, user=request.auth).delete()
        announced = Competition.objects.filter(virtual_ride=group.pk, is_deleted=False).exists()
        if group.host_id == request.auth.pk and group.competition_id is None and not announced:
            # the next who joined and is still in it: one who left it for good runs it no more than they ride it
            heir = group.memberships.filter(left_at__isnull=True).order_by("joined_at", "pk").first()
            if heir is None:
                # alone, they take off one still to start: a started one keeps what was ridden in it (specs/716)
                group.cancelled = group.start_at > timezone.now()
            else:
                group.host_id = heir.user_id
            group.save(update_fields=["cancelled", "host"])
    left = GroupRide.objects.select_related("host", "competition").get(pk=group_id)
    race.write_start(left)
    if left.cancelled:
        schedule.follow_ride(left)  # an event held in it takes its days from the rides it has left (issue #614)
    return _answer(left, request.auth)


@router.post("/groups/{group_id}/cancel", response=GroupOut, auth=virtual_ride_auth, summary="Cancel a group race")
def cancel_group(request, group_id: int, delete_event: bool = False):
    """A ride or race not started yet; one under way or over keeps what was ridden in it (the maintainer, 2026-12-22;
    specs/716-invite-only-virtual-rides). The last of an event's rides still on takes the event with it -- a ride and
    its event are one --, asked first: 428 naming the event, until ``delete_event`` says yes."""
    group = _open_group(group_id, request.auth)
    if not _runs(group, request.auth):
        raise HttpError(HTTPStatus.FORBIDDEN, _("Only the host can cancel this group race"))
    if group.start_at <= timezone.now():
        raise HttpError(HTTPStatus.CONFLICT, _("This group race has already started"))
    with transaction.atomic():
        ending = _ending_event(group)
        if ending is not None and not can_delete(request.auth, ending):
            raise HttpError(
                HTTPStatus.FORBIDDEN,
                _("Only who may delete the event can cancel its last ride: the event goes with it."),
            )
        if ending is not None and not delete_event:
            # the question the page puts to its host, in the page's language (X-Page-Language), the event named in it
            with _in_page_language(request):
                asked = _('Cancelling it deletes the event "%(title)s" from the calendar: it is its last ride.')
                raise HttpError(HTTPStatus.PRECONDITION_REQUIRED, asked % {"title": ending.title})
        group.cancelled = True
        group.save(update_fields=["cancelled"])
        if ending is not None:
            event_files.delete_event(ending)
        else:
            schedule.follow_ride(group)  # an event held in it takes its days from the rides it has left (issue #614)
    return _answer(group, request.auth)


def _ending_event(group: GroupRide) -> Competition | None:
    """The event, not deleted, whose last ride still on -- ridden or to come, not cancelled -- is this one: cancelled,
    it takes the event with it (specs/716-invite-only-virtual-rides). A ride has one event at most."""
    held = live.events_of(group).filter(is_deleted=False).values_list("pk", flat=True).first()
    # the event's row locked till the cancel is done: two cancels of its last two rides at once each saw the other
    # still on, and the event stayed with none (review, cycle 6)
    event = Competition.objects.select_for_update().filter(pk=held, is_deleted=False).first() if held else None
    if event is None:
        return None
    return None if pairs.still_on_besides(event, group.pk) else event


@router.patch("/groups/{group_id}", response=GroupOut, auth=virtual_ride_auth, summary="Change a group race's wind")
def change_group(request, group_id: int, payload: GroupWindIn):
    """Its host changes the wind its riders ride in until it starts; a page already on its line takes the new one with
    its next call (presence)."""
    group = _open_group(group_id, request.auth)
    if not _runs(group, request.auth):
        raise HttpError(HTTPStatus.FORBIDDEN, _("Only the host can change this group race's wind"))
    if group.start_at <= timezone.now():
        raise HttpError(HTTPStatus.CONFLICT, _("This group race has already started"))
    group.wind_ms, group.wind_from_deg = payload.wind_ms, payload.wind_from_deg
    group.save(update_fields=["wind_ms", "wind_from_deg"])
    return _answer(group, request.auth)


@router.get(
    "/groups/{group_id}/results", response=GroupResultsOut, auth=virtual_ride_auth, summary="Group race results"
)
def group_results(request, group_id: int):
    group = get_object_or_404(GroupRide.objects.select_related("host", "competition"), pk=group_id)
    if not _shown(group, request.auth):  # its riders and times are its event's, as the race itself is
        raise Http404
    groups = records.categories_of(group) if group.competition_id else {}
    finished = [
        GroupResultOut(
            user_id=r.user_id,
            name=r.user.public_display_name,
            duration_s=r.duration_s,
            finished_at=r.finished_at,
            group=groups.get(r.user_id, ""),
            female=r.user.gender == User.Gender.FEMALE,
        )
        for r in records.group_results(group)
    ]
    return GroupResultsOut(group=_answer(group, request.auth), finished=finished)


# -- Onto a line (issue #618) --------------------------------------------------


class EnterIn(Schema):
    # the page's copy of the route and the protocol it speaks (FR-DSK-016): all optional, a call without them admitted
    # bounded by their columns (LiveRider.line_shape_v, line_protocol_*): a number past them was a 500
    shape_v: int | None = Field(None, ge=1, le=2**31 - 1)
    shape_fp: str = Field("", pattern=r"^$|^[0-9a-f]{64}$", max_length=64)
    protocol_oldest: int | None = Field(None, ge=1, le=32767)
    protocol_current: int | None = Field(None, ge=1, le=32767)


@router.post(
    "/groups/{group_id}/enter",
    response={HTTPStatus.NO_CONTENT: None},
    auth=virtual_ride_auth,
    summary="Onto a ride's or race's start line",
)
def enter_line(request, group_id: int, payload: EnterIn):
    """Called and awaited by the page before its ride starts, and before a registered rider is joined to an event's
    race: under a lock on the ride's row, the rider's copy of the route and protocol are compared with the riders
    on its line -- online, and not gone from it -- or the site's own when nobody is there, and a race refuses a
    mismatch with the side that is behind. A ride together refuses nobody: its riders on another copy do not see each
    other (live.riders_beside; spec FR-DSK-016). The rider is then marked on the line."""
    mine = shapes.Card(payload.shape_v, payload.shape_fp, payload.protocol_oldest, payload.protocol_current)
    with transaction.atomic():
        group = GroupRide.objects.select_for_update().filter(pk=group_id, cancelled=False).first()
        if group is None or not _shown(group, request.auth):
            raise HttpError(HTTPStatus.NOT_FOUND, _("No such ride or race"))
        if group.kind == GroupRide.Kind.RACE:
            gone = GroupRideMember.objects.filter(group=group, left_at__isnull=False).values("user")
            on_line = [
                shapes.Card(r.line_shape_v, r.line_shape_fp, r.line_protocol_oldest, r.line_protocol_current)
                for r in live.online().filter(line_group=group).exclude(user=request.auth).exclude(user__in=gone)
            ]
            why = shapes.refusal(group.route, mine, on_line)
            if why:
                raise HttpError(HTTPStatus.CONFLICT, why)
        LiveRider.objects.update_or_create(
            user=request.auth,
            defaults={
                "line_group": group,
                "line_at": timezone.now(),
                "line_shape_v": payload.shape_v,
                "line_shape_fp": payload.shape_fp,
                "line_protocol_oldest": payload.protocol_oldest,
                "line_protocol_current": payload.protocol_current,
            },
        )
    return HTTPStatus.NO_CONTENT, None


# -- Riding together -------------------------------------------------------


@router.post("/presence", response=PresenceOut, auth=virtual_ride_auth, summary="Report my state, get the others back")
def presence(request, payload: PresenceIn, speaks: int = SPEAKS):
    """Called by the trainer page about once a second while riding, every few seconds while setting up."""
    now = timezone.now()
    data = payload.dict()
    # the drag area kept to a hundredth: to a thousandth, beside the height, it told the rider's weight to under a
    # kilogram (review of #714; the maintainer, 2026-12-23). An app older than the riders table's figures sends it of
    # the exact weight, which beside the W/kg the same rider's newer page sends narrowed their weight below its two
    # kilograms (review): the default is kept for it
    data["cda"] = round(data["cda"], 2) if speaks >= protocol.BOARD_FIGURES else PresenceIn.model_fields["cda"].default
    group_id = data.pop("group_id")
    watching = data.pop("watching")
    crossings = data.pop("crossings")
    sampled_at = live.sample_time(data.pop("at_ms"), now)
    member = None
    if group_id is not None:
        member = (
            GroupRideMember.objects.select_related("group__competition", "registration__category")
            .filter(group_id=group_id, group__cancelled=False, user=request.auth)
            .first()
        )
    # never a race the rider left: their place stays where they left it, the crossings they made till then still taken
    group = member.group if member is not None and member.left_at is None else None
    me_row, _created = LiveRider.objects.update_or_create(
        user=request.auth, defaults={**data, "group": group, "updated_at": now, "sampled_at": sampled_at}
    )
    if group is not None and data["status"] == LiveRider.Status.RIDE:
        live.mark_ridden(group, now)
        live.keep_place(group, request.auth, data["distance_m"], data["finished_s"], sampled_at)
    if member is not None and member.group.competition_id and crossings:
        for c in crossings:
            at = datetime.fromtimestamp(c["at_ms"] / 1000, tz=UTC)
            race.record_crossing(member.group, member, c["point"], at, c["last"])
    bibs = {}
    if group is not None and group.competition_id:
        for m in group.memberships.select_related("registration", "registration__category"):
            bibs[m.user_id] = (m.bib, race.group_of(m) if m.bib else "")
    events: dict[int, frozenset[int]] = {}  # each ride's events, asked once for the whole answer
    beside = list(live.riders_beside(me_row, now).select_related("user", "group"))
    watchable = live.watchable_by(request.auth, beside)
    riders = [
        RiderOut(
            **_online_out(row, speaks),
            distance_m=row.distance_m,
            speed_ms=row.speed_ms,
            cadence_rpm=row.cadence_rpm,
            power_w=row.power_w,
            **live.figures_for(me_row, row, events, row.user_id in watchable and row.user_id == watching),
            lane_m=row.lane_m,
            finished_s=row.finished_s,
            age_s=max(0.0, (now - (row.sampled_at or row.updated_at)).total_seconds()),
            cda=row.cda,
            height_cm=row.height_cm,
            kit=row.kit,
            bike_colour=row.bike_colour,
            helmet_colour=row.helmet_colour,
            glasses_colour=row.glasses_colour,
            gloves_colour=row.gloves_colour,
            headlight=row.headlight,
            bib=bibs.get(row.user_id, ("", ""))[0],
            group=bibs.get(row.user_id, ("", ""))[1],
            female=_drawn_female(row),
            team=row.user.team,
            watchable=row.user_id in watchable,
        )
        for row in beside
    ]
    if group is not None:
        riders += [_away_out(m, group, now) for m in live.away_beside(me_row, now)]
    online_rows = list(live.online(now).exclude(user=request.auth))
    riding = me_row.status == LiveRider.Status.RIDE
    # riding, the lobby is not drawn; on a race's line before its start, the race alone -- its host may change its wind
    listed = []
    if not riding:
        listed = _shown_among(_known_to(live.open_groups(now), speaks), request.auth)
    elif me_row.group_id is not None:
        listed = [g for g in _known_to(live.open_groups(now, pk=me_row.group_id), speaks) if g.start_at > now]
    registered = race.registered_for(request.auth, {g.competition_id for g in listed if g.competition_id})
    groups = [_group_out(g, request.auth, registered, _page_language(request)) for g in listed]
    # whose ride or race to name: a few queries, however many are ridden -- the page asks every second
    ridden = list({r.group_id: r.group for r in online_rows if r.group is not None}.values())
    member_of = set(
        GroupRideMember.objects.filter(user=request.auth, group__in=ridden).values_list("group_id", flat=True)
    )
    shown = {g.pk for g in _shown_among(ridden, request.auth, member_of)}
    # a rider of a ride or race not shown to the member is not on the page for them: a closed one's riders are its own
    # people's alone, as on its road (specs/716-invite-only-virtual-rides, FR-004)
    online_out = [OnlineOut(**_online_out(r, speaks)) for r in online_rows if r.group_id is None or r.group_id in shown]
    return PresenceOut(server_now=now, online=online_out, groups=groups, riders=riders)
