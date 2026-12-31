"""A member's training (issue #712, specs/712-training): the workouts they and their mentor compose, the site's ready
workouts, the FTP and threshold heart rate values the site works out or a service gives, the weight log, and the sums
of the rides read from services -- never a ride's track.

A member's training is theirs and their mentor's alone (``training.access``): no role reads another member's.
"""

from __future__ import annotations

import uuid
from typing import ClassVar

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

#: A workout's or a ready workout's name, the author's own words
NAME_LENGTH = 120
DESCRIPTION_LENGTH = 5000


class FtpTestRule(models.TextChoices):
    """How an FTP test's ride becomes an FTP (FR-712-031), from the ride's own peaks."""

    NONE = "", _("Not a test")
    RAMP = "ramp_1m_75", _("Ramp test: 75% of the best minute")
    TWENTY = "twenty_95", _("20 minutes: 95% of the 20 minutes")
    TWO_BY_EIGHT = "two_by_eight_90", _("2 x 8 minutes: 90% of the better 8 minutes")


class ReadyWorkout(models.Model):
    """One of the site's own workouts, read-only to members; the site owner edits them. Its name and description per
    language (modeltranslation), its cues' texts per language inside its steps (``text_ru``, ``text_kk``, ``text_en``).
    A removed one is hidden (``active``), not erased."""

    class Group(models.TextChoices):
        FTP_TEST = "ftp_test", _("FTP tests")
        BASE = "base", _("Base")
        CADENCE_GEARS = "cadence_gears", _("By cadence and gears")

    group = models.CharField(max_length=16, choices=Group.choices)
    name = models.CharField(max_length=NAME_LENGTH)
    description = models.TextField(max_length=2000, blank=True, default="")
    steps = models.JSONField(default=list)
    test_rule = models.CharField(max_length=16, choices=FtpTestRule.choices, blank=True, default="")
    order = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)

    class Meta:
        ordering: ClassVar[list[str]] = ["group", "order", "pk"]

    def __str__(self) -> str:
        return self.name


class Workout(models.Model):
    """A member's workout: the member's own, whoever composed it -- they or their mentor. Erased when deleted; the
    rides done with it keep their sums (FR-712-010)."""

    class Source(models.TextChoices):
        COMPOSED = "composed", _("Composed")
        READY = "ready", _("A ready workout")
        INTERVALS = "intervals", _("intervals.icu")
        OWN_PLAN = "own_plan", _("The virtual ride's own plan")

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="workouts")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(default=timezone.now)
    changed_at = models.DateTimeField(default=timezone.now)
    name = models.CharField(max_length=NAME_LENGTH)
    # the author's words on how to ride it, as training_plan_generator's plans carry them (FR-712-010)
    description = models.TextField(max_length=DESCRIPTION_LENGTH, blank=True, default="")
    # a calendar day of the member's own, no time zone kept (FR-712-013)
    date = models.DateField(null=True, blank=True)
    # for runs and skis one day (decision 8): the sport as data, never in the code
    sport = models.ForeignKey(
        "calendar_app.DisciplineCategory", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    # the steps, their cues inside them (training.steps)
    steps = models.JSONField(default=list)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.COMPOSED)
    ready = models.ForeignKey(ReadyWorkout, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # a copy of an FTP test keeps its rule until its steps change (FR-712-022)
    test_rule = models.CharField(max_length=16, choices=FtpTestRule.choices, blank=True, default="")
    # the intervals.icu event it was sent to or brought from, and the uid that sends it again in place
    intervals_event_id = models.BigIntegerField(null=True, blank=True)
    uid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)

    class Meta:
        ordering: ClassVar[list[str]] = ["date", "-changed_at", "pk"]
        indexes: ClassVar[list] = [models.Index(fields=["owner", "date"], name="training_workout_day")]
        constraints: ClassVar[list] = [
            models.UniqueConstraint(
                fields=["owner"], condition=models.Q(source="own_plan"), name="training_one_own_plan"
            ),
            models.UniqueConstraint(
                fields=["owner", "intervals_event_id"],
                condition=models.Q(intervals_event_id__isnull=False),
                name="training_one_workout_an_event",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} (u{self.owner_id})"


class ServiceRide(models.Model):
    """The sums of a ride read from a service (FR-712-061): never its track. A duplicate is kept, marked, and left out
    of every sum and curve (FR-712-062)."""

    class Service(models.TextChoices):
        INTERVALS = "intervals", "intervals.icu"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="service_rides")
    service = models.CharField(max_length=12, choices=Service.choices)
    external_id = models.CharField(max_length=64)
    started_at = models.DateTimeField()
    ridden_on = models.DateField()
    elapsed_s = models.PositiveIntegerField(default=0)
    duration_s = models.PositiveIntegerField(default=0)
    distance_m = models.FloatField(default=0)
    climb_m = models.FloatField(default=0)
    work_kj = models.FloatField(null=True, blank=True)
    calories = models.PositiveIntegerField(null=True, blank=True)
    avg_hr = models.PositiveSmallIntegerField(null=True, blank=True)
    max_hr = models.PositiveSmallIntegerField(null=True, blank=True)
    measured_power = models.BooleanField(default=False)
    paired_event_id = models.BigIntegerField(null=True, blank=True)
    duplicate_of_ride = models.ForeignKey(
        "trainer.VirtualRide", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    duplicate_of = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # the peaks the site's rides keep, of the same lengths (trainer.records.PEAK_SECONDS; a test holds them together)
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
    # as the site's own rides have it (trainer.VirtualRide.power_counts); a ride read again keeps it
    power_counts = models.BooleanField(default=True, db_default=True)

    class Meta:
        ordering: ClassVar[list[str]] = ["-started_at", "pk"]
        constraints: ClassVar[list] = [
            models.UniqueConstraint(fields=["user", "service", "external_id"], name="training_one_service_ride"),
        ]

    def __str__(self) -> str:
        return f"{self.service} {self.external_id} (u{self.user_id})"

    @property
    def activity_url(self) -> str:
        return f"https://intervals.icu/activities/{self.external_id}"


class MadeOfRides(models.Model):
    """A number made of rides' efforts, by the names of those rides (``training.ftp``), kept once one is deleted; those
    whose power does not count hide it: it is seen while there are none (issue #813)."""

    made_of = models.JSONField(default=list, db_default=[], blank=True)
    hidden_by = models.JSONField(default=list, db_default=[], blank=True)

    class Meta:
        abstract = True


class FtpValue(MadeOfRides):
    """An FTP on a day: the site's estimate, a test's result, another service's value, or one accepted by the member
    or their mentor. One proposal waits at a time (FR-712-041)."""

    class Kind(models.TextChoices):
        ESTIMATE = "estimate", _("Estimate")
        TEST = "test", _("Test")
        SERVICE = "service", _("Another service")
        ACCEPTED = "accepted", _("Accepted")

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ftp_values")
    day = models.DateField()
    at = models.DateTimeField(default=timezone.now)
    watts = models.PositiveSmallIntegerField()
    kind = models.CharField(max_length=10, choices=Kind.choices)
    source = models.CharField(max_length=12, default="site")
    ride = models.ForeignKey("trainer.VirtualRide", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    service_ride = models.ForeignKey(ServiceRide, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # the critical power fit's W', for an estimate
    w_prime_j = models.PositiveIntegerField(null=True, blank=True)
    proposed = models.BooleanField(default=False)
    accepted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering: ClassVar[list[str]] = ["day", "at", "pk"]
        indexes: ClassVar[list] = [models.Index(fields=["user", "kind", "day"], name="training_ftp_day")]
        # one estimate a day: two made at once (a ride saved as Training opens) would make every later one fail (review)
        constraints: ClassVar[list] = [
            models.UniqueConstraint(
                fields=["user", "day"], condition=models.Q(kind="estimate"), name="training_one_estimate_a_day"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.watts} W on {self.day} (u{self.user_id})"


class ThresholdHr(MadeOfRides):
    """The threshold heart rate the site estimated from a hard ride of its own (FR-712-043)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="threshold_hrs")
    day = models.DateField()
    at = models.DateTimeField(default=timezone.now)
    bpm = models.PositiveSmallIntegerField()
    ride = models.ForeignKey("trainer.VirtualRide", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering: ClassVar[list[str]] = ["day", "at", "pk"]
        constraints: ClassVar[list] = [
            models.UniqueConstraint(fields=["user", "day"], name="training_one_threshold_hr_a_day"),
        ]

    def __str__(self) -> str:
        return f"{self.bpm} bpm on {self.day} (u{self.user_id})"


class WeightEntry(models.Model):
    """A member's weight on a day of their own (FR-712-050): one a day, a later change that day replacing it."""

    class Where(models.TextChoices):
        RIDE = "ride", _("The virtual ride's settings")
        TRAINING = "training", _("Training")
        API = "api", _("The API")

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="weight_entries")
    day = models.DateField()
    kg = models.DecimalField(max_digits=4, decimal_places=1)
    where = models.CharField(max_length=10, choices=Where.choices)
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering: ClassVar[list[str]] = ["day", "pk"]
        constraints: ClassVar[list] = [
            models.UniqueConstraint(fields=["user", "day"], name="training_one_weight_a_day"),
        ]

    def __str__(self) -> str:
        return f"{self.kg} kg on {self.day} (u{self.user_id})"


class OwnPlanMoved(models.Model):
    """That the virtual ride's own plan was turned into "My plan" for this member (FR-712-033): once, so a "My plan"
    deleted later never comes back."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="own_plan_moved")
    at = models.DateTimeField(default=timezone.now)
    # nothing in the kept plan could be read: Training says so, the plan never dropped unsaid (constitution IX)
    unreadable = models.BooleanField(default=False)

    def __str__(self) -> str:
        return f"own plan moved for u{self.user_id}"


class AssistantRequest(models.Model):
    """One request of the workout assistant the model was asked (FR-712-019): what a day's limits count, and all that is
    kept of it -- not the words, nor the answer. The first request a day later deletes it."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    at = models.DateTimeField(default=timezone.now, db_index=True)

    def __str__(self) -> str:
        return f"asked by u{self.user_id}"
