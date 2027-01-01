"""Virtual ride data kept on the site: finished rides (the member's records) and group rides.

The trainer page itself owns the routes (static/trainer/virtual-ride/maps/, a folder per map); the site stores a
route only as the key and name the page sent, so a new route or city needs no change here.
"""

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from event_photos.models import BIB_MAX_LENGTH


class VirtualRide(models.Model):
    """One finished ride, saved to the member's profile. Personal records are derived from these."""

    class Kind(models.TextChoices):
        RACE = "race", _("Race")
        PLAN = "plan", _("Workout")
        FREE = "free", _("Free ride")

    class PowerSource(models.TextChoices):
        # Measured by a smart trainer or power meter; estimated from speed or cadence; set by hand.
        MEASURED = "measured", _("Measured power")
        ESTIMATED = "estimated", _("Estimated power")
        DEMO = "demo", _("Demo mode")

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="virtual_rides")
    route = models.CharField(max_length=40, db_index=True)
    route_name = models.CharField(max_length=120, blank=True, default="")
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.RACE)
    group = models.ForeignKey("GroupRide", null=True, blank=True, on_delete=models.SET_NULL, related_name="rides")
    finished_at = models.DateTimeField(default=timezone.now, db_index=True)
    # the desktop app's own id for the ride, so a retried upload never makes a second one (issue #618); one per member
    client_id = models.CharField(max_length=64, blank=True, default="", db_default="")
    duration_s = models.FloatField()
    distance_m = models.FloatField()
    elevation_gain_m = models.FloatField(default=0)
    avg_speed_kmh = models.FloatField(default=0)
    max_speed_kmh = models.FloatField(default=0)
    avg_power_w = models.PositiveIntegerField(null=True, blank=True)
    avg_cadence_rpm = models.PositiveIntegerField(null=True, blank=True)
    avg_hr_bpm = models.PositiveIntegerField(null=True, blank=True)
    max_hr_bpm = models.PositiveIntegerField(null=True, blank=True)
    power_source = models.CharField(max_length=10, choices=PowerSource.choices, default=PowerSource.ESTIMATED)
    place = models.PositiveIntegerField(null=True, blank=True)
    field_size = models.PositiveIntegerField(null=True, blank=True)
    peak_5s_w = models.PositiveIntegerField(null=True, blank=True)
    peak_10s_w = models.PositiveIntegerField(null=True, blank=True)
    peak_30s_w = models.PositiveIntegerField(null=True, blank=True)
    peak_1m_w = models.PositiveIntegerField(null=True, blank=True)
    peak_2m_w = models.PositiveIntegerField(null=True, blank=True)
    peak_3m_w = models.PositiveIntegerField(null=True, blank=True)
    peak_4m_w = models.PositiveIntegerField(null=True, blank=True)
    peak_5m_w = models.PositiveIntegerField(null=True, blank=True)
    peak_8m_w = models.PositiveIntegerField(null=True, blank=True)
    peak_10m_w = models.PositiveIntegerField(null=True, blank=True)
    peak_15m_w = models.PositiveIntegerField(null=True, blank=True)
    peak_20m_w = models.PositiveIntegerField(null=True, blank=True)
    peak_30m_w = models.PositiveIntegerField(null=True, blank=True)
    peak_60m_w = models.PositiveIntegerField(null=True, blank=True)
    # The wind the ride was ridden in (0: none) and the bearing it blew from: a wind behind the rider is no record
    # of theirs, so a ride with wind sets no top speed, and a time on its route only in a wind of up to
    # records.ROUTE_TIME_WIND_MS (trainer/records.py).
    wind_ms = models.FloatField(default=0)
    wind_from_deg = models.PositiveSmallIntegerField(default=0)
    # Where along its route the ride started, metres past the route's own start line (0: there): a ride from further on
    # rode less of the route, and sets no time on it (trainer/records.py)
    start_m = models.PositiveIntegerField(default=0)
    # where it finished, metres past that line, when not at the route's own finish: such a race sets no route time
    finish_m = models.PositiveIntegerField(null=True, blank=True)
    # How long the route took, once, from its own start line to where a race on it finishes: the best of the whole
    # laps the ride rode -- a race's own time when it is one lap from the line, else its fastest lap, wherever the
    # ride itself began (the maintainer, 2026-12-13: a route ridden in free rides alone read "not ridden yet";
    # 2026-12-14: every whole lap counts, not the first pass alone). None for a ride with no whole lap. The route's
    # best time is the least of these ridden in a wind of up to records.ROUTE_TIME_WIND_MS
    # (trainer/records.py).
    route_time_s = models.FloatField(null=True, blank=True)
    # How many whole laps of its route the ride rode, each one that could set that time: a route's attempts are its
    # passes, not its rides (the maintainer, 2026-12-14: two laps in one ride read as one attempt). 0: not told --
    # a ride from before laps were counted, which counts for one when it has a time (records.route_bests).
    route_laps = models.PositiveSmallIntegerField(default=0, db_default=0)
    # the language of the page it was saved from: the words it takes to Strava and intervals.icu when the site sends it
    # later, in the background (trainer.sending), as they would have been then -- a profile's own choice still first
    language = models.CharField(max_length=8, blank=True, default="", db_default="")
    # What training reads of the ride (issue #712, specs/712-training): the workout it rode -- the member's own, or a
    # ready one --, kept as a link a deleted workout lets go; the mean heart rate over its best 20 minutes of power (the
    # threshold heart rate's source); its start in UTC (its finish less its track's whole span, pauses included) and
    # its rider's own date of that start, as the page posts it; and its work on the pedals, summed from its track as
    # trainer.strava sums it for the services, so the calories never read the track again. Null on rides saved before.
    workout = models.ForeignKey(
        "training.Workout", null=True, blank=True, on_delete=models.SET_NULL, related_name="rides"
    )
    ready_workout = models.ForeignKey(
        "training.ReadyWorkout", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    peak_20m_hr = models.PositiveSmallIntegerField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    ridden_on = models.DateField(null=True, blank=True)
    work_kj = models.FloatField(null=True, blank=True)
    # What a race's rider rode on after its line, cooling down: the seconds ridden, the metres and the climb, read off
    # its track (trainer/cooldown.py). They count wherever a ride does -- the week, the totals, the files the services
    # get -- but in the race's result, which the ride's own time and distance are (the maintainer, 2026-12-31).
    cooldown_s = models.FloatField(default=0, db_default=0)
    cooldown_m = models.FloatField(default=0, db_default=0)
    cooldown_climb_m = models.FloatField(default=0, db_default=0)
    # Whether its power counts in the peaks, the curves and the FTP: no, once its rider or their mentor saw the meter
    # lied (issue #813). Its time, metres and climb count all the same.
    power_counts = models.BooleanField(default=True, db_default=True)

    class Meta:
        ordering = ("-finished_at",)
        indexes = (models.Index(fields=("user", "route", "kind")),)
        constraints = (
            models.UniqueConstraint(
                fields=("user", "client_id"), condition=~models.Q(client_id=""), name="virtual_ride_one_per_client_id"
            ),
        )

    def __str__(self) -> str:
        return f"{self.user_id} {self.route} {self.kind} {self.duration_s:.0f}s"

    @property
    def has_file(self) -> bool:
        """Whether a file of the ride can be had: its track kept, and not ridden in demo mode -- the rides the
        services take (trainer.services.sendable), read off the ride as a list of them loads it, its track with it."""
        return self.power_source != self.PowerSource.DEMO and hasattr(self, "track")

    @property
    def kind_label(self) -> str:
        """What the ride was, as its group's card named it -- a ride or a workout together, a group race, a time
        trial -- or, ridden without a group, its mode."""
        if self.group is None:
            return str(self.get_kind_display())
        if self.group.kind != GroupRide.Kind.RACE:
            return str(self.group.get_kind_display())
        return str(self.group.get_mode_display())


class GroupRide(models.Model):
    """A ride or a race that several members start together: one host, a route and a start time.

    A race may belong to an event (specs/495-virtual-race): its registered riders join with bibs, ride their
    category's laps, and the site writes the race's timing into the event's timing streams (``trainer.race``).
    """

    class Kind(models.TextChoices):
        # what the page that gathered it was set to: a free ride's ride together, a race, or a workout's workout
        # together -- everyone on their own workout (specs/723-group-workouts)
        RIDE = "ride", _("Ride together")
        RACE = "race", _("Race")
        PLAN = "plan", _("Workout together")

    class Mode(models.TextChoices):
        GROUP = "group", _("Group race")
        ITT = "itt", _("Individual time trial")

    route = models.CharField(max_length=40)
    route_name = models.CharField(max_length=120, blank=True, default="")
    # a ride starts everyone at once and has no event; a race may be a time trial or an event's
    kind = models.CharField(max_length=4, choices=Kind.choices, default=Kind.RACE)
    # none once its host's account is deleted and no event's author took it on: it stays, run by no member
    # (trainer/pairs.py, specs/716-invite-only-virtual-rides)
    host = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="hosted_group_rides"
    )
    start_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    cancelled = models.BooleanField(default=False)
    # The host's wind (0: none) and the bearing it blows from: every member rides the race in it.
    wind_ms = models.FloatField(default=0)
    wind_from_deg = models.PositiveSmallIntegerField(default=0)
    # The host's start, metres past the route's own start line (0: there): every member starts there, under its arch.
    start_m = models.PositiveIntegerField(default=0)
    # The host's finish (the maintainer, 2026-11-30), metres past that line -- null: the lap's line -- and the
    # checkpoints its riders are timed at, metres past it each, a small arch over each
    finish_m = models.PositiveIntegerField(null=True, blank=True)
    controls = models.JSONField(default=list, blank=True)
    # the route's shape version it was gathered on (issue #618, FR-DSK-016): only to tell its host the route changed
    # since -- never to refuse anyone; null for a ride gathered before shapes were kept
    shape_v = models.PositiveIntegerField(null=True, blank=True)
    members: models.ManyToManyField = models.ManyToManyField(
        settings.AUTH_USER_MODEL, through="GroupRideMember", related_name="group_rides"
    )
    # A race with protocols: its event, how it starts, and whether categories draft each other
    competition = models.ForeignKey(
        "calendar_app.Competition", null=True, blank=True, on_delete=models.SET_NULL, related_name="virtual_races"
    )
    mode = models.CharField(max_length=5, choices=Mode.choices, default=Mode.GROUP)
    group_gap_s = models.PositiveIntegerField(default=0)  # between the categories' starts in a group race
    itt_interval_s = models.PositiveIntegerField(default=30)  # between the riders' starts in a time trial
    draft_between_groups = models.BooleanField(default=True)
    # the bibs of riders who left, kept for them by their registration: {registration id: bib}
    kept_bibs = models.JSONField(default=dict, blank=True)
    # the last rider's own start, after the gaps between categories or the intervals of a time trial: the lobby lists
    # the race until a little after it, so every rider's page is there to start them
    last_start_at = models.DateTimeField(null=True, blank=True)
    # the last time one of its riders rode it (trainer.live): a ride or race takes riders after its start until none of
    # them has ridden it for a while
    last_active_at = models.DateTimeField(null=True, blank=True)
    # a time trial whose riders see the others as ghosts -- see-through, never drafting -- rather than not at all
    show_ghosts = models.BooleanField(default=False)
    # a workout together's one workout for all, copied as its creator gathered it -- {"name": its name, a ready
    # workout's in each language, "steps": its steps as Training keeps them, shares of FTP as shares} -- each rider
    # riding it by their own FTP; none: each rides their own (specs/723-group-workouts)
    workout = models.JSONField(null=True, blank=True)
    # its Discord room, when its host asked for one (trainer.discord): the voice channel and its invitation
    discord_channel_id = models.CharField(max_length=30, blank=True, default="", editable=False)
    discord_invite_url = models.URLField(blank=True, default="", editable=False)

    class Meta:
        ordering = ("start_at",)

    def __str__(self) -> str:
        return f"{self.route} at {self.start_at:%Y-%m-%d %H:%M}"


class GroupRideMember(models.Model):
    group = models.ForeignKey(GroupRide, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="group_ride_memberships")
    joined_at = models.DateTimeField(auto_now_add=True)
    # in a race with protocols: the rider's registration for its event and the bib they ride with
    registration = models.ForeignKey(
        "registrations.CompetitionRegistration",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="virtual_race_members",
    )
    bib = models.CharField(max_length=BIB_MAX_LENGTH, blank=True, default="")
    # where the rider last was on its course, in the page's metres (js/ride.js me.s), and when, while riding it: a page
    # that goes off -- a power cut, a crash -- comes back there, the clock having run on, and the others see the rider
    # stood there meanwhile (trainer.live.left_off, away_beside; the maintainer, 2026-12-03)
    distance_m = models.FloatField(null=True, blank=True)
    seen_at = models.DateTimeField(null=True, blank=True)
    # the rider's time at its line, seconds, once their page passed it: they cool down on its road before saving the
    # ride (the maintainer, 2026-12-05), so a page that goes off meanwhile comes back with the race's result, not
    # finishing anew, and the others see it in the meantime
    finished_s = models.FloatField(null=True, blank=True)
    # when the rider left the race by hand after their own start -- saved or not, not a page gone off (the
    # maintainer, 2026-12-07): as telling its judges "I'm done", it is over for them -- did not finish in its protocol,
    # their bib and crossings kept, no way back into it (trainer.live.abandons)
    left_at = models.DateTimeField(null=True, blank=True)
    # a ride of this race saved in demo mode, its power set by hand: kept here, where deleting the ride leaves it, for
    # the participants' rating to count the race's row for nothing (ratings/results.py); the entry takes it on when
    # this row goes (trainer/pairs.py)
    rode_demo = models.BooleanField(default=False, db_default=False)

    class Meta:
        constraints = (models.UniqueConstraint(fields=("group", "user"), name="unique_group_ride_member"),)

    def __str__(self) -> str:
        return f"{self.user_id} in {self.group_id}"


#: The memberships whose rider rode the race in demo mode: marked so, or told by a ride saved before the mark was kept
RODE_DEMO = models.Q(rode_demo=True) | models.Q(
    group__rides__user=models.F("user"), group__rides__power_source=VirtualRide.PowerSource.DEMO
)


class LiveRider(models.Model):
    """What a member is doing on the trainer page right now: one row each, refreshed every second or so.

    Riders poll the site with their own position and get the others back; a row that has not been
    refreshed for ``trainer.live.ONLINE_SECONDS`` is treated as gone.
    """

    class Status(models.TextChoices):
        LOBBY = "lobby", _("Setting up a ride")
        RIDE = "ride", _("Riding")

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="live_ride")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.LOBBY)
    route = models.CharField(max_length=40, blank=True, default="")
    mode = models.CharField(max_length=10, choices=VirtualRide.Kind.choices, default=VirtualRide.Kind.RACE)
    group = models.ForeignKey(GroupRide, null=True, blank=True, on_delete=models.SET_NULL, related_name="live_riders")
    distance_m = models.FloatField(default=0)
    speed_ms = models.FloatField(default=0)
    cadence_rpm = models.PositiveIntegerField(default=0, null=True, blank=True)  # none: no cadence read (#714)
    power_w = models.PositiveIntegerField(default=0)
    # the power over the rider's own weight, as their page reckons it -- never the weight -- and the heart rate it
    # reads: the riders table's figures (specs/714-board-fields), each given to a reader as live.figures_for says
    w_per_kg = models.FloatField(null=True, blank=True)
    heart_rate_bpm = models.PositiveSmallIntegerField(null=True, blank=True)
    # the metres ridden from the rider's own start: another rider's start is not the reader's (review)
    ridden_m = models.FloatField(null=True, blank=True)
    # what the rider's HUD shows beyond those figures -- the time, the climbing, the pulse's zone, the gear, the lock,
    # the average, a workout's step -- for a member who may watch them alone (specs/715-watching-riders;
    # live.figures_for)
    watch = models.JSONField(null=True, blank=True)
    lane_m = models.FloatField(default=2)
    finished_s = models.FloatField(null=True, blank=True)
    # the rider's drag area, m2, as their page reckons it: the wake they leave others depends on it
    cda = models.FloatField(default=0.32)
    # the rider's height, cm: the others' pages draw them at it (the maintainer, 2026-11-29)
    height_cm = models.PositiveSmallIntegerField(default=178)
    # the kit they wear, by the page's id, and the figure chosen by a member whose profile names no gender
    kit = models.CharField(max_length=16, blank=True, default="")
    figure_female = models.BooleanField(default=False)
    # the bike's, the helmet's, the glasses' (the maintainer, 2026-12-25) and the gloves' (#803) colours they chose, by
    # the page's ids; empty, the kit's own, the glasses and the gloves dark
    bike_colour = models.CharField(max_length=16, blank=True, default="", db_default="")
    helmet_colour = models.CharField(max_length=16, blank=True, default="", db_default="")
    glasses_colour = models.CharField(max_length=16, blank=True, default="", db_default="")
    gloves_colour = models.CharField(max_length=16, blank=True, default="", db_default="")
    # the desktop app's headlight, "on" or "off" (issue #618); unknown -- a web page's rider -- the others' apps draw
    # on auto
    headlight = models.CharField(max_length=3, blank=True, default="", db_default="")
    # the rider's page's copy of the route (trainer.shapes): riders on different copies do not see one another riding
    # free or together (issue #618, FR-DSK-016); empty from a page that does not say
    shape_fp = models.CharField(max_length=64, blank=True, default="", db_default="")
    # the line the rider entered (POST /groups/{id}/enter), when, and the copy of the route and protocol they brought:
    # what the next rider onto that line is compared with; a lobby presence leaves it as it is
    line_group = models.ForeignKey(GroupRide, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    line_at = models.DateTimeField(null=True, blank=True)
    line_shape_v = models.PositiveIntegerField(null=True, blank=True)
    line_shape_fp = models.CharField(max_length=64, blank=True, default="", db_default="")
    line_protocol_oldest = models.PositiveSmallIntegerField(null=True, blank=True)
    line_protocol_current = models.PositiveSmallIntegerField(null=True, blank=True)
    updated_at = models.DateTimeField(default=timezone.now, db_index=True)
    # when the rider's page read the state it sent, by the site's clock as the page reckons it (live.sample_time): the
    # others' pages carry the rider on from it; the moment it came from a page that did not say; none in a row no call
    # has written since the column came (migration 0026)
    sampled_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"{self.user_id} {self.status} {self.route}"


class RideTrack(models.Model):
    """Where a ride went and how, one sample a second: what its Strava activity is built from.

    Each point is ``[t_s, lat, lon, ele_m, distance_m, speed_ms, power_w, cadence_rpm, hr_bpm]``. The
    position is the trainer page's route at the rider's distance -- a place on the map, not a GPS fix.

    The points, and the RR intervals of the rider's heart when their page wrote them ("Record HRV": a ride that has them
    goes to Strava and intervals.icu as a FIT file, which has a place for them, trainer.fit), are kept packed in a file
    on the media disk (``trainer.tracks``): the row says the ride has one.
    """

    ride = models.OneToOneField(VirtualRide, on_delete=models.CASCADE, primary_key=True, related_name="track")

    def __str__(self) -> str:
        return f"track of {self.ride_id}"


class StravaConnection(models.Model):
    """A member's Strava connection: one grant for everything the site does with Strava (the maintainer,
    2026-12-05) -- the sign-in that brought it, uploading their virtual rides (``activity:write``) and their
    live segments.

    Kept as allauth brings a Strava sign-in or connection back (``trainer.strava.keep``), only while it
    allows uploading; a connected member's rides all go there. Disconnecting Strava revokes it at Strava
    and deletes the row. Both tokens are kept sealed (``trainer.secret_box``): a copy of the database or a
    backup holds nothing that uploads to Strava.
    """

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="strava_connection")
    athlete_id = models.BigIntegerField()
    athlete_name = models.CharField(max_length=120, blank=True, default="")
    access_token = models.TextField()  # sealed
    refresh_token = models.TextField()  # sealed
    expires_at = models.DateTimeField()
    connected_at = models.DateTimeField(auto_now_add=True)
    # what the member allowed at Strava, as its answer named it: uploading, and reading their starred segments and
    # their own efforts on them for the virtual ride's live segments (``activity:read_all``) where they allowed that
    scope = models.CharField(max_length=200, default="read,activity:write")
    # not stored: set before deleting a grant Strava itself refused, which leaves nothing to revoke there
    revoked = False

    def __str__(self) -> str:
        return f"{self.user_id} -> strava {self.athlete_id}"

    @property
    def athlete_url(self) -> str:
        """The athlete's page on Strava: the profile names whose account the rides go to."""
        from accounts.adapters import strava_athlete_url

        return strava_athlete_url(self.athlete_id)


class Service(models.TextChoices):
    """The services a member's rides go to, once connected (``trainer.services``)."""

    STRAVA = "strava", "Strava"
    INTERVALS = "intervals", "intervals.icu"


class StravaUpload(models.Model):
    """One ride sent to Strava: the upload Strava is processing, then the activity it became."""

    class Status(models.TextChoices):
        PROCESSING = "processing", _("Processing at Strava")
        DONE = "done", _("On Strava")
        FAILED = "failed", _("Not uploaded")

    ride = models.OneToOneField(VirtualRide, on_delete=models.CASCADE, primary_key=True, related_name="strava")
    status = models.CharField(max_length=12, choices=Status.choices)
    upload_id = models.CharField(max_length=30, blank=True, default="")
    activity_id = models.CharField(max_length=30, blank=True, default="")
    error = models.CharField(max_length=300, blank=True, default="")
    # the site's own tries again after a refusal (``trainer.sending``), SERVICES_SEND_RETRIES at most; connecting the
    # service or the member's "Send again" starts them anew
    retries = models.PositiveSmallIntegerField(default=0, db_default=0)
    # the athlete it went to: asked about with that athlete's grant only -- one of an athlete the member had before
    # is theirs, never sent on to the next (review, 2026-12-06)
    athlete_id = models.BigIntegerField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.ride_id} {self.status}"

    @property
    def activity_url(self) -> str:
        return f"https://www.strava.com/activities/{self.activity_id}" if self.activity_id else ""


class IntervalsConnection(models.Model):
    """A member's intervals.icu, connected with their own API key (issue #471).

    The key is the member's to give and to regenerate at intervals.icu; it is kept sealed
    (``trainer.secret_box``), used only from the server and never shown again. Disconnecting deletes
    the row: there is nothing to revoke at intervals.icu. Connected, it gets every ride the member saves
    -- no box to turn it off (the maintainer, 2026-12-05): the member connects it when and as they need it.
    """

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="intervals_connection")
    athlete_id = models.CharField(max_length=40)
    athlete_name = models.CharField(max_length=120, blank=True, default="")
    api_key = models.TextField()  # sealed
    connected_at = models.DateTimeField(auto_now_add=True)
    # when Training read the last year of their rides there is: till then its button stands over the parts (issue #834)
    history_read_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"{self.user_id} -> intervals.icu {self.athlete_id}"


class IntervalsUpload(models.Model):
    """One ride sent to intervals.icu: the activity it became, or why there is none."""

    class Status(models.TextChoices):
        DONE = "done", _("On intervals.icu")
        FAILED = "failed", _("Not uploaded")
        # taken by one sender while it sends: no other sends it meanwhile (review, 2026-12-06)
        SENDING = "sending", _("Being sent to intervals.icu")

    ride = models.OneToOneField(VirtualRide, on_delete=models.CASCADE, primary_key=True, related_name="intervals")
    status = models.CharField(max_length=12, choices=Status.choices)
    activity_id = models.CharField(max_length=40, blank=True, default="")
    error = models.CharField(max_length=300, blank=True, default="")
    retries = models.PositiveSmallIntegerField(default=0, db_default=0)  # as a Strava upload's
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.ride_id} {self.status}"

    @property
    def activity_url(self) -> str:
        return f"https://intervals.icu/activities/{self.activity_id}" if self.activity_id else ""


class ServicePause(models.Model):
    """Rides wait to go to a service until ``until``: more than half of one of Strava's request limits used, the rest
    kept for signing in and the live segments (the maintainer, 2026-12-05); intervals.icu asking to wait."""

    service = models.CharField(max_length=12, choices=Service.choices, primary_key=True)
    until = models.DateTimeField()

    def __str__(self) -> str:
        return f"{self.service} until {self.until:%Y-%m-%d %H:%M}"


class TrainerSettings(models.Model):
    """A member's settings on the trainer page -- height, weight, bike, trainer, plan and the rest -- kept with
    their account, so the page shows the same on every device they sign in on.

    ``data`` is the page's own object, which only the page reads. ``saved_at`` is the site's clock, in
    milliseconds, when the copy was saved: a page replaces it only if it had this copy, so no device's own
    clock decides which copy is the latest.
    """

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="trainer_settings")
    data = models.JSONField(default=dict)
    saved_at = models.BigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.user_id} trainer settings"


class AppToken(models.Model):
    """The desktop app's token for one member on one computer (issue #618, FR-DSK-010, FR-DSK-011): good on the virtual
    ride's API alone, with a member's powers, never expiring until its member revokes it. Only its SHA-256 is kept. A
    new one for the same member and installation of the app takes its place when the app exchanges its code."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="app_tokens")
    # the app's own random id, the same on every sign-in from that computer
    installation = models.CharField(max_length=64)
    # what the app calls itself and its computer, for the member's list
    name = models.CharField(max_length=80, blank=True)
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # written at most every APP_TOKEN_USE_EVERY (api.auth.AppTokenAuth): a ride together reports every second
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.user_id}: {self.name or self.installation}"


class AppCode(models.Model):
    """A one-time code the allow page hands the desktop app on its loopback address: exchanged once, within
    APP_CODE_LIFETIME, with the PKCE verifier that matches its challenge, for an AppToken (issue #618)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    code_hash = models.CharField(max_length=64, unique=True)
    challenge = models.CharField(max_length=128)  # S256: base64url(SHA-256(verifier)), unpadded
    redirect_uri = models.CharField(max_length=100)
    installation = models.CharField(max_length=64)
    name = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user_id}: a code for {self.installation}"
