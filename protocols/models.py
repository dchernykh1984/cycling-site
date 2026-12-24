from __future__ import annotations

from typing import ClassVar

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Now

from calendar_app.models import Competition

# Where an upload's HTML is kept. A protocol is HTML somebody else wrote: only the protocol's own views
# serve it, framed in a sandbox -- never /media/ as a page of the site (cycling_site.urls.serve_media).
PROTOCOL_DIR = "protocols/"
VERSION_DIR = "protocol_versions/"
SANDBOXED_ONLY = (PROTOCOL_DIR, VERSION_DIR)

# A timing stream's priority: how far its marks are trusted where the sources timing a point disagree --
# the smaller, the more. A program that names none has the timing programs' default (#447, FR-030).
PRIORITY_MOST_TRUSTED = 1
PRIORITY_LEAST_TRUSTED = 99
PRIORITY_DEFAULT = 50
# The device the site's own online judge writes its crossings as; no program may upload under it.
ONLINE_JUDGE_DEVICE = "online-judge"


class Protocol(models.Model):
    objects: ClassVar[models.Manager[Protocol]]

    class ProtocolType(models.TextChoices):
        ABSOLUTE = "absolute", "Absolute"
        GROUP = "group", "Group"

    competition = models.ForeignKey(
        Competition,
        on_delete=models.CASCADE,
        related_name="protocols",
    )
    protocol_type = models.CharField(max_length=20, choices=ProtocolType.choices)
    # A protocol is the HTML file the timing software wrote, its structured document
    # (protocols/document.py), or both from one run -- whatever the last upload carried.
    html_file = models.FileField(upload_to=PROTOCOL_DIR, blank=True)
    document = models.JSONField(null=True, blank=True)
    last_updated = models.DateTimeField(auto_now=True)
    is_live = models.BooleanField(default=True)
    stage_label = models.CharField(max_length=200, blank=True)
    file_hash = models.CharField(max_length=64, blank=True)
    # The section of the event's page it is shown in (issue #452): the timing software names one by its
    # number, and software that names none publishes into the first, every event's own. The database
    # holds the default too: code that does not know sections yet -- the release still serving while
    # this one migrates -- saves a protocol without one.
    section = models.PositiveIntegerField(default=1, db_default=1)

    class Meta:
        unique_together: ClassVar[list] = [("competition", "section", "protocol_type")]

    def __str__(self) -> str:
        return f"{self.competition} - {self.section} - {self.protocol_type}"


class ProtocolAddress(models.Model):
    """The number a protocol had when the timing software took it back: sent again, it has the same address, so
    the links already shared and the pages still open come back to life (the maintainer, 2026-12-24)."""

    objects: ClassVar[models.Manager[ProtocolAddress]]

    competition = models.ForeignKey(Competition, on_delete=models.CASCADE, related_name="+")
    section = models.PositiveIntegerField()
    protocol_type = models.CharField(max_length=20, choices=Protocol.ProtocolType.choices)
    number = models.BigIntegerField()

    class Meta:
        unique_together: ClassVar[list] = [("competition", "section", "protocol_type")]

    def __str__(self) -> str:
        return f"{self.competition} - {self.section} - {self.protocol_type}: {self.number}"


class ProtocolSection(models.Model):
    """A section of an event's protocols with a name of its own, in every language (issue #452).

    The first section is every event's and needs no row: without one it is called "Protocols". The
    organizer adds the others and the timing software publishes into one by its number. A number is
    given once: a deleted section keeps its row, so software still set to it is refused rather than
    filling a section added since.
    """

    objects: ClassVar[models.Manager[ProtocolSection]]

    competition = models.ForeignKey(Competition, on_delete=models.CASCADE, related_name="protocol_sections")
    number = models.PositiveIntegerField()
    name = models.CharField(max_length=200)
    is_deleted = models.BooleanField(default=False)
    # The discipline the section's results rate under (issue #436), for an event whose disciplines rate in more
    # than one of the participants' rating groups; an event of one group needs none.
    discipline = models.ForeignKey(
        "calendar_app.Discipline", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    updated_at = models.DateTimeField(auto_now=True, db_default=Now())

    class Meta:
        unique_together: ClassVar[list] = [("competition", "number")]
        ordering: ClassVar[list] = ["number"]

    def __str__(self) -> str:
        return f"{self.competition} - section {self.number}"


#: The uploads a protocol keeps -- the oldest goes when one more lands -- and its page and the API list.
VERSIONS_KEPT = 10


class ProtocolVersion(models.Model):
    objects: ClassVar[models.Manager[ProtocolVersion]]

    protocol = models.ForeignKey(
        Protocol,
        on_delete=models.CASCADE,
        related_name="versions",
    )
    html_file = models.FileField(upload_to=VERSION_DIR, blank=True)
    document = models.JSONField(null=True, blank=True)
    saved_at = models.DateTimeField(auto_now_add=True)
    file_hash = models.CharField(max_length=64)

    class Meta:
        ordering: ClassVar[list] = ["-saved_at"]

    def __str__(self) -> str:
        return f"v{self.pk} of {self.protocol_id}"


class StartListUpload(models.Model):
    """Start-list state pushed from a StartProtocolMaker instance, keyed by ``device_id``.

    Several referees register competitors on different machines; each pushes its own list under
    its own ``device_id`` (re-posting the same ``device_id`` overwrites it). FinishProtocolGenerator
    fetches every device's list for a competition and merges them into one start protocol.

    ``items`` are the raw ``#``-delimited competitor lines, stored opaquely (the site neither
    parses nor renders them).
    """

    objects: ClassVar[models.Manager[StartListUpload]]

    competition = models.ForeignKey(
        Competition,
        on_delete=models.CASCADE,
        related_name="start_list_uploads",
    )
    device_id = models.CharField(max_length=64)
    items = models.JSONField(default=list)
    # Strictly-increasing per-device revision supplied by the client; the upload endpoint rejects a
    # snapshot whose revision is older than (or conflicts at) the stored one, so a delayed/reordered
    # request can't roll the device's list back. The API requires a positive value; the column
    # default 0 only applies to rows created before this field existed.
    client_revision = models.BigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together: ClassVar[list] = [("competition", "device_id")]
        ordering: ClassVar[list] = ["device_id"]

    def __str__(self) -> str:
        return f"{self.competition} - {self.device_id} ({len(self.items)} items)"


class _TimingUploadBase(models.Model):
    """Shared base for the per-device timing streams pushed from WindowsChronometer.

    Mirrors :class:`StartListUpload`: each chronometer machine pushes its own snapshot under its
    own ``device_id`` (re-posting the same ``device_id`` overwrites it via a compare-and-set on
    ``client_revision``); FinishProtocolGenerator fetches every device's stream and merges them.
    ``items`` are the raw ``#``-delimited lines, stored opaquely (the site neither parses nor
    renders them).
    """

    device_id = models.CharField(max_length=64)
    items = models.JSONField(default=list)
    # Strictly-increasing per-device revision; the upload endpoint rejects a snapshot whose revision
    # is older than (or conflicts at) the stored one, so a delayed/reordered request can't roll the
    # device's data back. The API requires a positive value.
    client_revision = models.BigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)
    # The program's priority for this stream; FinishProtocolGenerator keeps the most trusted source's
    # mark of a crossing timed by several.
    priority = models.PositiveSmallIntegerField(
        default=PRIORITY_DEFAULT,
        validators=[MinValueValidator(PRIORITY_MOST_TRUSTED), MaxValueValidator(PRIORITY_LEAST_TRUSTED)],
    )

    class Meta:
        abstract = True


class GroupTimesUpload(_TimingUploadBase):
    """Group-start times (``group#time#`` lines) pushed per ``device_id``."""

    objects: ClassVar[models.Manager[GroupTimesUpload]]

    competition = models.ForeignKey(
        Competition,
        on_delete=models.CASCADE,
        related_name="group_times_uploads",
    )

    class Meta(_TimingUploadBase.Meta):
        unique_together: ClassVar[list] = [("competition", "device_id")]
        ordering: ClassVar[list] = ["device_id"]

    def __str__(self) -> str:
        return f"{self.competition} - group - {self.device_id} ({len(self.items)} items)"


class FinishTimesUpload(_TimingUploadBase):
    """Finish-line crossings (point 0) (``number#time#action#`` lines) pushed per ``device_id``."""

    objects: ClassVar[models.Manager[FinishTimesUpload]]

    competition = models.ForeignKey(
        Competition,
        on_delete=models.CASCADE,
        related_name="finish_times_uploads",
    )

    class Meta(_TimingUploadBase.Meta):
        unique_together: ClassVar[list] = [("competition", "device_id")]
        ordering: ClassVar[list] = ["device_id"]

    def __str__(self) -> str:
        return f"{self.competition} - finish - {self.device_id} ({len(self.items)} items)"


class RemotePointUpload(_TimingUploadBase):
    """Remote (intermediate) control-point crossings, keyed by ``device_id`` and ``point_number``.

    Point numbers are 1..N (point 0 is the finish, handled by :class:`FinishTimesUpload`). Several
    machines may time the same point; the generator merges every device's lines for a given
    ``point_number`` into one control-point stream.
    """

    objects: ClassVar[models.Manager[RemotePointUpload]]

    competition = models.ForeignKey(
        Competition,
        on_delete=models.CASCADE,
        related_name="remote_point_uploads",
    )
    point_number = models.PositiveIntegerField()

    class Meta(_TimingUploadBase.Meta):
        unique_together: ClassVar[list] = [("competition", "device_id", "point_number")]
        ordering: ClassVar[list] = ["point_number", "device_id"]

    def __str__(self) -> str:
        return f"{self.competition} - point {self.point_number} - {self.device_id} ({len(self.items)} items)"


class CompetitionLiveStats(models.Model):
    """Per-competitor live standings pushed by FinishProtocolGenerator for the Garmin data field.

    One row per competition. ``data`` maps a competitor's bib (str) to an opaque dict of
    string->string stats (``place_group``, ``gap_prev_abs``, ``laps``, ...). The site neither
    parses nor validates the individual keys, so new stats can be added without a site change --
    it only bounds sizes. The public GET serves one bib's dict for an approved, visible
    competition; the generator replaces the whole snapshot on each regeneration.
    """

    objects: ClassVar[models.Manager[CompetitionLiveStats]]

    competition = models.OneToOneField(
        Competition,
        on_delete=models.CASCADE,
        related_name="live_stats",
    )
    data = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Competition live stats"
        verbose_name_plural = "Competition live stats"

    def __str__(self) -> str:
        return f"{self.competition} - live stats ({len(self.data)} competitors)"
