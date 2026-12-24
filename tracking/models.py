"""Timing by the riders' phone tracks (issue #447): an event's settings and the phones' keys.

specs/447-online-judge/data-model.md. Times are UTC.
"""

from __future__ import annotations

import datetime
import uuid
from typing import ClassVar

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

from protocols.models import PRIORITY_LEAST_TRUSTED, PRIORITY_MOST_TRUSTED

#: The online judge's priority unless the event changes it: below the chronometers' 50 (FR-029).
TRACKS_PRIORITY_DEFAULT = 90
#: A stay's least length: a delay "by movement" needs a delay at least this long (R10).
STAY_LEAST_S = 300
DELAY_MAX_S = 24 * 3600
SILENT_MIN_S = 60
SILENT_MAX_S = 24 * 3600
SILENT_DEFAULT_S = 1800
MARGIN_MAX_H = 72
MARGIN_DEFAULT_H = 24


class Audience(models.TextChoices):
    """Who sees the riders on the event's map (FR-033)."""

    EVERYONE = "everyone", pgettext_lazy("who sees the riders", "Everyone")
    EDITORS = "editors", _("Only those who may edit the event")
    RIDERS = "riders", _("The event's riders and their mentors")
    LINK = "link", _("Those who came by the event's secret link")


class MarkField(models.TextChoices):
    """What a rider's mark on the map says (FR-035)."""

    NAME = "name", _("Name")
    BIB = "bib", _("Bib")
    GROUP = "group", pgettext_lazy("a rider's mark", "Group")
    TEAM = "team", _("Team")
    CITY = "city", _("City")


def default_mark_fields() -> list[str]:
    return [MarkField.BIB.value]


class EventTracking(models.Model):
    """Timing by tracks of one event: one row an event that ever had it on (FR-001, FR-002)."""

    objects: ClassVar[models.Manager[EventTracking]]

    competition = models.OneToOneField("calendar_app.Competition", on_delete=models.CASCADE, related_name="tracking")
    enabled = models.BooleanField(_("Timing by tracks"), default=False)
    priority = models.PositiveSmallIntegerField(
        _("Priority of the tracks' marks"),
        default=TRACKS_PRIORITY_DEFAULT,
        validators=[MinValueValidator(PRIORITY_MOST_TRUSTED), MaxValueValidator(PRIORITY_LEAST_TRUSTED)],
    )
    audience = models.CharField(
        _("Who sees the riders on the map"), max_length=16, choices=Audience.choices, default=Audience.EDITORS
    )
    # the secret link's key; replaced, with key_version raised, to shut out those who came by the old one (FR-034)
    key = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    key_version = models.PositiveIntegerField(default=1)
    mark_fields = models.JSONField(_("A rider's mark on the map shows"), default=default_mark_fields)
    delay_s = models.PositiveIntegerField(
        _("Delay for readers, seconds"), default=0, validators=[MaxValueValidator(DELAY_MAX_S)]
    )
    delay_moving_only = models.BooleanField(_("Delay by movement"), default=False)
    silent_after_s = models.PositiveIntegerField(
        _("A rider is silent after, seconds"),
        default=SILENT_DEFAULT_S,
        validators=[MinValueValidator(SILENT_MIN_S), MaxValueValidator(SILENT_MAX_S)],
    )
    margin_h = models.PositiveSmallIntegerField(
        _("Hours before the first day and after the last"),
        default=MARGIN_DEFAULT_H,
        validators=[MaxValueValidator(MARGIN_MAX_H)],
    )
    # each of the event's days its own start, window for readers and finish (stages); off, the event is one race,
    # through midnight too -- a brevet, a race of 24 hours (the maintainer, 2026-12-19: the site cannot tell the two
    # from the dates)
    stages_by_day = models.BooleanField(_("Every day is a stage"), default=False)
    # the recount's queue (R14): set by a change that moves what counts, cleared by the thread only if unchanged
    # since it began
    recount_asked_at = models.DateTimeField(null=True, blank=True)
    # what readers are shown, to be built again however long the event is over: anything that changes what they say
    # (a setting, a rider hidden, an entry or an account gone, a name put right, the thread's work, a call)
    shown_asked_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"{self.competition_id}: {'on' if self.enabled else 'off'}"

    def replace_key(self) -> None:
        """A new secret link: those who came by the old one see the riders no more (FR-034)."""
        EventTracking.objects.filter(pk=self.pk).update(key=uuid.uuid4(), key_version=models.F("key_version") + 1)
        self.refresh_from_db(fields=["key", "key_version"])

    def window(self, zone=None) -> tuple[datetime.datetime, datetime.datetime]:
        """When tracks are taken (FR-003): from the first day's start to the last day's end in the event's zone, and
        the margin round them; worked out from the event's dates on each use, so a postponed event moves it.
        ``zone``, the event's own, where the caller has it already: finding it walks the event's place."""
        event = self.competition
        zone = zone or event.timezone
        margin = datetime.timedelta(hours=self.margin_h)
        first = datetime.datetime.combine(event.date_start, datetime.time(), tzinfo=zone)
        after_last = datetime.datetime.combine(
            (event.date_end or event.date_start) + datetime.timedelta(days=1), datetime.time(), tzinfo=zone
        )
        return (first - margin).astimezone(datetime.UTC), (after_last + margin).astimezone(datetime.UTC)


class TrackerKey(models.Model):
    """A phone's key (R2): sends one registration's positions, tracks and calls, and opens nothing else.

    Only its hash is kept. It ends a week after its event's last day and margin, worked out from the event's dates
    when it is used, so a postponed event keeps its keys; or when its member takes it back.
    """

    objects: ClassVar[models.Manager[TrackerKey]]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tracker_keys")
    registration = models.ForeignKey(
        "registrations.CompetitionRegistration", on_delete=models.CASCADE, related_name="tracker_keys"
    )
    digest = models.CharField(max_length=64, unique=True)
    # the phone's own id, the same on every key it gets
    installation = models.CharField(max_length=32)
    created_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)

    #: How many of the phone's id letters name it to its member: the cabinet and the API tell two phones apart so.
    NAME_LETTERS = 4

    def __str__(self) -> str:
        return f"{self.user_id}: {self.registration_id} ({self.installation})"

    @property
    def phone_name(self) -> str:
        return self.installation[: self.NAME_LETTERS]


class TrackerAccount(models.Model):
    """The tracker app signed in to its member's account (the maintainer, 2026-12-20): it lists the member's own
    entries in events with timing by tracks and gets the phone's key for one of them -- nothing else, no participant's
    powers. Only its hash is kept; one a phone, a new sign-in replacing it; taken back in the cabinet or by the app."""

    objects: ClassVar[models.Manager[TrackerAccount]]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tracker_accounts")
    digest = models.CharField(max_length=64, unique=True)
    # the phone's own id, as its keys carry it
    installation = models.CharField(max_length=32)
    created_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [  # noqa: RUF012 -- Django reads it as the class's
            # one a phone, whoever signed it in: a sign-in to another account replaces the earlier member's (review)
            models.UniqueConstraint(fields=("installation",), name="tracker_account_one_a_phone"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id}: account ({self.installation})"

    @property
    def phone_name(self) -> str:
        return self.installation[: TrackerKey.NAME_LETTERS]


class TrackerCode(models.Model):
    """A one-time code, good once for five minutes (R2): a key's, from the event page's button (no challenge) or from
    the app's own sign-in of an older version (its PKCE challenge); with no entry, the app's sign-in to the account
    (always its challenge)."""

    objects: ClassVar[models.Manager[TrackerCode]]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    registration = models.ForeignKey(
        "registrations.CompetitionRegistration", on_delete=models.CASCADE, related_name="+", null=True, blank=True
    )
    digest = models.CharField(max_length=64, unique=True)
    challenge = models.CharField(max_length=128, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"{self.user_id}: {self.registration_id}"


class Track(models.Model):
    """One rider's track in one event (R3): the positions are in an append-only file, ``tracking.store``; this row is
    its index's head and the lock (``FOR NO KEY UPDATE``) of everything that changes it. Kept when its entry is
    deleted; goes with its rider's account (FR-012)."""

    objects: ClassVar[models.Manager[Track]]

    tracking = models.ForeignKey(EventTracking, on_delete=models.CASCADE, related_name="tracks")
    registration = models.ForeignKey(
        "registrations.CompetitionRegistration", null=True, on_delete=models.SET_NULL, related_name="tracks"
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tracks")
    # the newest positions told that no piece covers yet, the newest last (FR-009)
    ahead = models.JSONField(default=list)
    newest_at = models.DateTimeField(null=True, blank=True)
    # the file's size, for the disk's rule
    bytes = models.PositiveBigIntegerField(default=0)
    # a recount of this track alone (its rider moved to another category, R14), cleared by the thread only if
    # unchanged since it began
    recount_asked_at = models.DateTimeField(null=True, blank=True)
    # its thinned line is to be built again by the thread: a piece came behind it, or a better phone's over a worse's
    line_dirty = models.BooleanField(default=False)
    # the analysis (R10, R14): up to where the stays and the window are worked out; every set-back raises the version,
    # and the thread writes what it worked out only if the version is still the one it read
    analysed_to = models.DateTimeField(null=True, blank=True)
    analysis_version = models.PositiveIntegerField(default=0)
    # the rider's finish and the window's end to be worked out again, from rows alone: their start list, a group's
    # start moved, their category's laps (R14); cleared by the thread only if unchanged since it began
    finish_asked_at = models.DateTimeField(null=True, blank=True)
    # stretches without movement, [from, to, lat, lon] in milliseconds and millionths of a degree
    stays = models.JSONField(default=list)
    # the stretch being looked at for a stay: its first position and the last within 100 m of it
    stay_candidate = models.JSONField(null=True, blank=True)
    # the window a reader sees the rider in, and the rider's finish
    shown_from = models.DateTimeField(null=True, blank=True)
    shown_to = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    # an editor took the rider out of what readers are given -- one who left the course and rides home (R10)
    hidden_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints: ClassVar[list] = [
            models.UniqueConstraint(fields=["tracking", "registration"], name="tracking_track_one_per_entry")
        ]

    def __str__(self) -> str:
        return f"{self.tracking_id}: {self.registration_id}"


class SourceKind(models.TextChoices):
    PHONE = "phone"
    FILE = "file"


class FileState(models.TextChoices):
    READING = "reading"
    ADDED = "added"
    DIFFERS = "differs"
    REFUSED = "refused"


class TrackSource(models.Model):
    """Where a track's pieces come from: a phone (its installation id shortened) or, later, a file."""

    objects: ClassVar[models.Manager[TrackSource]]

    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name="sources")
    source = models.CharField(max_length=32)
    kind = models.CharField(max_length=8, choices=SourceKind.choices, default=SourceKind.PHONE)
    key = models.ForeignKey(TrackerKey, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # which source a crossing timed by several is taken from (R5): the smaller, the first; fixed when first seen
    rank = models.IntegerField(default=0)
    # the phone's word that its recording is over and how many pieces it has; None while it records
    finished_pieces = models.PositiveIntegerField(null=True, blank=True)
    # a rider's file the organizer uploaded (R13): its name and kind, what became of it, and against the track held
    file_name = models.CharField(max_length=200, blank=True)
    file_kind = models.CharField(max_length=8, blank=True)
    file_state = models.CharField(max_length=8, choices=FileState.choices, blank=True)
    file_reason = models.CharField(max_length=32, blank=True)
    overlap_s = models.PositiveIntegerField(null=True, blank=True)
    median_m = models.PositiveIntegerField(null=True, blank=True)
    # the organizer's yes for a file that differs: it replaces the track for the time it covers (FR-016)
    replaces = models.BooleanField(default=False)
    covers_from = models.DateTimeField(null=True, blank=True)
    covers_to = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints: ClassVar[list] = [
            models.UniqueConstraint(fields=["track", "source"], name="tracking_source_unique_in_track")
        ]

    def __str__(self) -> str:
        return f"{self.track_id}: {self.source}"


class PieceState(models.TextChoices):
    HELD = "held"
    REFUSED = "refused"  # for good: no record in the file
    WAITING = "waiting"  # every position outside the event's days and margin, which may still move


class Piece(models.Model):
    """The index of a track's file (R3): a piece a row, where its record lies and what it covers."""

    objects: ClassVar[models.Manager[Piece]]

    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name="pieces")
    source = models.ForeignKey(TrackSource, on_delete=models.CASCADE, related_name="pieces")
    seq = models.PositiveIntegerField()
    state = models.CharField(max_length=8, choices=PieceState.choices)
    code = models.CharField(max_length=16, blank=True)
    offset = models.PositiveBigIntegerField(null=True, blank=True)
    length = models.PositiveIntegerField(default=0)
    # of the piece as sent, so a repeat after a lost answer is known for the same piece
    checksum = models.CharField(max_length=64, blank=True)
    count = models.PositiveIntegerField(default=0)
    t_first = models.DateTimeField(null=True, blank=True)
    t_last = models.DateTimeField(null=True, blank=True)
    mocked = models.PositiveIntegerField(default=0)
    first = models.JSONField(null=True, blank=True)
    last = models.JSONField(null=True, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)
    after_break = models.BooleanField(default=False)

    class Meta:
        constraints: ClassVar[list] = [
            models.UniqueConstraint(fields=["source", "seq"], name="tracking_piece_unique_in_source")
        ]
        indexes: ClassVar[list] = [
            models.Index(fields=["track", "t_first"], name="tracking_piece_moment"),
            models.Index(fields=["track", "t_last"], name="tracking_piece_last_moment"),
        ]

    def __str__(self) -> str:
        return f"{self.source_id}#{self.seq} {self.state}"


#: A gate's bounds (data-model.md): a circle's radius, the least pause between one rider's crossings, the burst.
RADIUS_MIN_M = 5
RADIUS_MAX_M = 5000
PAUSE_MIN_S = 10
PAUSE_MAX_S = 3600
PAUSE_DEFAULT_S = 60
BURST_MAX_S = 3600
#: W and P of FR-021 until the organizer sets them: the spec names none.
BURST_DEFAULT_S = 60
BURST_DEFAULT_PERCENT = 50


class GateKind(models.TextChoices):
    LINE_EITHER = "line_either", _("A line passed either way")
    LINE_ONE_WAY = "line_one_way", _("A line passed one way")
    CIRCLE = "circle", _("A circle")


class Gate(models.Model):
    """A place on the event's map where the tracks are timed (FR-017 - FR-019): a line or a circle, its timing point
    -- 0 the finish line, n a control point --, the groups it serves (none for all)."""

    objects: ClassVar[models.Manager[Gate]]

    tracking = models.ForeignKey(EventTracking, on_delete=models.CASCADE, related_name="gates")
    kind = models.CharField(max_length=16, choices=GateKind.choices)
    # a line's ends; a one-way line is passed from the left of a->b to its right
    a_lat = models.FloatField(null=True, blank=True)
    a_lon = models.FloatField(null=True, blank=True)
    b_lat = models.FloatField(null=True, blank=True)
    b_lon = models.FloatField(null=True, blank=True)
    # a circle
    lat = models.FloatField(null=True, blank=True)
    lon = models.FloatField(null=True, blank=True)
    radius_m = models.PositiveIntegerField(null=True, blank=True)
    name = models.CharField(max_length=100, blank=True)
    # the timing point; None for a gate that only starts groups
    point = models.PositiveIntegerField(null=True, blank=True)
    # a line passed either way as two points: the number of its b->a direction (FR-019)
    point_back = models.PositiveIntegerField(null=True, blank=True)
    categories = models.ManyToManyField("registrations.RegistrationCategory", blank=True, related_name="gates")
    pause_s = models.PositiveIntegerField(
        default=PAUSE_DEFAULT_S, validators=[MinValueValidator(PAUSE_MIN_S), MaxValueValidator(PAUSE_MAX_S)]
    )
    is_start = models.BooleanField(default=False)
    starts_groups = models.BooleanField(default=False)
    burst_s = models.PositiveIntegerField(
        default=BURST_DEFAULT_S, validators=[MinValueValidator(1), MaxValueValidator(BURST_MAX_S)]
    )
    burst_percent = models.PositiveSmallIntegerField(
        default=BURST_DEFAULT_PERCENT, validators=[MinValueValidator(1), MaxValueValidator(100)]
    )
    order = models.IntegerField(default=0)

    class Meta:
        ordering = ("order", "pk")

    def __str__(self) -> str:
        return f"{self.tracking_id}: {self.kind} {self.point}"

    def points(self) -> set[int]:
        return {p for p in (self.point, self.point_back) if p is not None}


#: The timing point of the groups' starts in a StreamChange (R6, R7).
GROUP_STARTS_POINT = -1
#: The timing point of the finish: its lines are the finish times' stream, the others a remote point's (R6).
FINISH_POINT = 0


class Crossing(models.Model):
    """A gate crossed between two positions that follow each other in one source (R5); one of a passing counts."""

    objects: ClassVar[models.Manager[Crossing]]

    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name="crossings")
    source = models.ForeignKey(TrackSource, on_delete=models.CASCADE, related_name="crossings")
    gate = models.ForeignKey(Gate, on_delete=models.CASCADE, related_name="crossings")
    # a line's from the left of a->b to its right; a circle's way in (its way out is kept of a start gate alone)
    forward = models.BooleanField(default=True)
    at = models.DateTimeField()
    counted = models.BooleanField(default=False)
    # either position it was found between was called mocked by the phone
    mocked = models.BooleanField(default=False)

    class Meta:
        constraints: ClassVar[list] = [
            models.UniqueConstraint(fields=["source", "gate", "forward", "at"], name="tracking_crossing_unique")
        ]
        indexes: ClassVar[list] = [models.Index(fields=["track", "gate", "at"], name="tracking_crossing_passing")]

    def __str__(self) -> str:
        return f"{self.track_id} {self.gate_id} {self.at}"


class StreamChange(models.Model):
    """A timing point whose lines are to be written anew (R6): a request moves ``asked_at`` on, the thread writes the
    point and removes the row only if ``asked_at`` is what it read."""

    objects: ClassVar[models.Manager[StreamChange]]

    tracking = models.ForeignKey(EventTracking, on_delete=models.CASCADE, related_name="stream_changes")
    point = models.IntegerField()
    asked_at = models.DateTimeField()

    class Meta:
        constraints: ClassVar[list] = [
            models.UniqueConstraint(fields=["tracking", "point"], name="tracking_stream_change_unique")
        ]

    def __str__(self) -> str:
        return f"{self.tracking_id}: {self.point}"


class GroupStart(models.Model):
    """A group's start read from a start gate (R7): the first crossing of the first burst of its riders."""

    objects: ClassVar[models.Manager[GroupStart]]

    gate = models.ForeignKey(Gate, on_delete=models.CASCADE, related_name="group_starts")
    # None for an event without categories: one group for all
    category = models.ForeignKey(
        "registrations.RegistrationCategory", null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    at = models.DateTimeField()

    class Meta:
        constraints: ClassVar[list] = [
            models.UniqueConstraint(fields=["gate", "category"], name="tracking_group_start_unique"),
            models.UniqueConstraint(
                fields=["gate"], condition=models.Q(category__isnull=True), name="tracking_group_start_one_group"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.gate_id}: {self.category_id} {self.at}"


class TrackingInvite(models.Model):
    """A reader let in by the event's secret link: counts only while its key version is the event's (FR-034)."""

    objects: ClassVar[models.Manager[TrackingInvite]]

    tracking = models.ForeignKey(EventTracking, on_delete=models.CASCADE, related_name="invites")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    key_version = models.PositiveIntegerField()

    class Meta:
        constraints: ClassVar[list] = [
            models.UniqueConstraint(fields=["tracking", "user"], name="tracking_invite_unique")
        ]

    def __str__(self) -> str:
        return f"{self.tracking_id}: {self.user_id}"


class LinePoint(models.Model):
    """A track thinned for the maps (R10): a point every 250 m or five minutes, and at each break or hole, where no
    line is drawn across; appended as the positions come."""

    objects: ClassVar[models.Manager[LinePoint]]

    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name="line")
    moment = models.DateTimeField()
    lat = models.FloatField()
    lon = models.FloatField()
    after_gap = models.BooleanField(default=False)

    class Meta:
        indexes: ClassVar[list] = [models.Index(fields=["track", "moment"], name="tracking_line_moment")]

    def __str__(self) -> str:
        return f"{self.track_id} {self.moment}"


class ShownLevel(models.TextChoices):
    EDITOR = "editor"
    READER = "reader"


class ShownMarks(models.Model):
    """What a level of reader is given of an event's riders, built by the thread (R10): a reader's poll reads it."""

    objects: ClassVar[models.Manager[ShownMarks]]

    tracking = models.ForeignKey(EventTracking, on_delete=models.CASCADE, related_name="shown")
    level = models.CharField(max_length=8, choices=ShownLevel.choices)
    built_at = models.DateTimeField()
    # every rider that level is given, as GET /positions gives them
    riders = models.JSONField(default=list)
    # each rider's shown moment for that level, by registration, never served: GET /tracks cuts the line at it
    shown_at = models.JSONField(default=dict)
    # each rider's window opening as built, by registration, never served: GET /tracks cuts the line from it -- a
    # track's own is cleared while its analysis is set back, and what came before it is never shown (R10)
    opened_at = models.JSONField(default=dict)

    class Meta:
        constraints: ClassVar[list] = [
            models.UniqueConstraint(fields=["tracking", "level"], name="tracking_shown_unique")
        ]

    def __str__(self) -> str:
        return f"{self.tracking_id}: {self.level}"


class HelpCall(models.Model):
    """A rider's call for help (R12, FR-041): made once for the phone's own id of the call, keeping the newest place
    its requests tell, with that place's own time; open until an editor answers it or its rider calls it off, and
    kept either way."""

    objects: ClassVar[models.Manager[HelpCall]]

    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name="calls")
    key = models.ForeignKey(TrackerKey, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # the phone it came from: /tracker/state answers the source's calls, whichever of its keys
    source = models.ForeignKey(TrackSource, on_delete=models.CASCADE, related_name="calls")
    call_id = models.CharField(max_length=64)
    at = models.DateTimeField()
    lat = models.FloatField(null=True, blank=True)
    lon = models.FloatField(null=True, blank=True)
    # the place's own time: a later request with a newer place replaces it
    place_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)
    called_off_at = models.DateTimeField(null=True, blank=True)
    answered_at = models.DateTimeField(null=True, blank=True)
    answered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    # the e-mail to the event's organizer went (FR-046), or there was no one to send it to
    mailed_at = models.DateTimeField(null=True, blank=True)
    # the time of the place that mail told, none when it told none
    mailed_place_at = models.DateTimeField(null=True, blank=True)
    # the one more mail a newer place sends, when the first told none or an old one, went (or was given up)
    remailed_at = models.DateTimeField(null=True, blank=True)
    # the mail that its rider called it off went -- or none was due: a call called off before its first mail raises
    # no alarm to stand down
    off_mailed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints: ClassVar[list] = [
            models.UniqueConstraint(fields=["track", "call_id"], name="tracking_help_call_unique")
        ]
        ordering = ("-at",)

    def __str__(self) -> str:
        return f"{self.track_id}: {self.call_id}"

    @property
    def open(self) -> bool:
        return self.called_off_at is None and self.answered_at is None
