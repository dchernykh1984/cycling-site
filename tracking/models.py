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

    def __str__(self) -> str:
        return f"{self.competition_id}: {'on' if self.enabled else 'off'}"

    def window(self) -> tuple[datetime.datetime, datetime.datetime]:
        """When tracks are taken (FR-003): from the first day's start to the last day's end in the event's zone, and
        the margin round them; worked out from the event's dates on each use, so a postponed event moves it."""
        event = self.competition
        zone = event.timezone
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

    def __str__(self) -> str:
        return f"{self.user_id}: {self.registration_id} ({self.installation})"


class TrackerCode(models.Model):
    """A one-time code for a key, good once for five minutes (R2): from the event page's button (no challenge) or
    from the app's own sign-in (its PKCE challenge)."""

    objects: ClassVar[models.Manager[TrackerCode]]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    registration = models.ForeignKey(
        "registrations.CompetitionRegistration", on_delete=models.CASCADE, related_name="+"
    )
    digest = models.CharField(max_length=64, unique=True)
    challenge = models.CharField(max_length=128, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"{self.user_id}: {self.registration_id}"
