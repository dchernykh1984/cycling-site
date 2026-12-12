"""The ratings (issue #436): the participants' rating's groups of disciplines and age groups, which the admins
keep, and the reviews of an event by the participants who took part in it, kept apart from who wrote them.

An account keeps one mark for each event it answered -- with a review or with a refusal, which cannot be
told apart -- and no time. A review keeps a random id, its event, the version of the form it answered and
the answers: nothing that names its author or tells when it came. Neither is in the audit log, and no
page shows a review as it was written.
"""

from __future__ import annotations

import uuid
from typing import ClassVar

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

#: The longest a result may take to weigh half as much, in months
LONGEST_HALF_LIFE_MONTHS = 120
#: The oldest age an age group may name
OLDEST_AGE = 150


class ReviewMark(models.Model):
    """That an account answered the request to review an event: with a review, or with a refusal."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="review_marks")
    competition = models.ForeignKey("calendar_app.Competition", on_delete=models.CASCADE, related_name="review_marks")

    class Meta:
        constraints: ClassVar[list] = [
            models.UniqueConstraint(fields=["user", "competition"], name="review_mark_once"),
        ]

    def __str__(self) -> str:
        return f"u{self.user_id} answered c{self.competition_id}"


class Review(models.Model):
    """One participant's review of an event: a random id, so that no order tells when it came."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    competition = models.ForeignKey("calendar_app.Competition", on_delete=models.CASCADE, related_name="reviews")
    # The version of ratings.form the answers follow, and the answers by question key
    form = models.PositiveSmallIntegerField()
    answers = models.JSONField()

    def __str__(self) -> str:
        return f"review of c{self.competition_id}"


class ReviewSummary(models.Model):
    """The digest of an event's reviews the language model wrote, in one language, for the people who edit
    the event; written again only once more reviews came than it was written from."""

    competition = models.ForeignKey(
        "calendar_app.Competition", on_delete=models.CASCADE, related_name="review_summaries"
    )
    language = models.CharField(max_length=8)
    reviews = models.PositiveIntegerField()  # how many reviews it was written from
    text = models.TextField()
    written_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints: ClassVar[list] = [
            models.UniqueConstraint(fields=["competition", "language"], name="review_summary_per_language"),
        ]

    def __str__(self) -> str:
        return f"digest of c{self.competition_id} ({self.language})"


class RatingGroup(models.Model):
    """One rating of the participants (issue #436): the disciplines whose results make it, and the kinds of event
    that make it whatever their discipline -- a virtual race is a group of its own though it is run as a road race.

    The groups are data an admin keeps (the maintainer, 2026-12-12): which disciplines rate together, and which
    rate at all, is never written in the code. A discipline or a kind of event in two groups counts for the first.
    """

    objects: ClassVar[models.Manager[RatingGroup]]

    name = models.CharField(max_length=100)
    order = models.PositiveIntegerField(default=0)
    disciplines = models.ManyToManyField("calendar_app.Discipline", blank=True, related_name="rating_groups")
    event_types = models.ManyToManyField("calendar_app.EventType", blank=True, related_name="rating_groups")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering: ClassVar[list] = ["order", "pk"]

    def __str__(self) -> str:
        return self.name or f"RatingGroup #{self.pk}"


class AgeGroup(models.Model):
    """An age group of the participants' lists: from ``age_from`` to ``age_to`` years, either end open, the age
    being the year of the list less the year of birth (as a race's categories count it). Together the groups cover
    every age once. A child grows, so a child's old results weigh less sooner: ``half_life_months``."""

    objects: ClassVar[models.Manager[AgeGroup]]

    name = models.CharField(max_length=100)
    age_from = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MaxValueValidator(OLDEST_AGE)])
    age_to = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MaxValueValidator(OLDEST_AGE)])
    half_life_months = models.PositiveSmallIntegerField(
        default=12, validators=[MinValueValidator(1), MaxValueValidator(LONGEST_HALF_LIFE_MONTHS)]
    )
    order = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering: ClassVar[list] = ["order", "pk"]

    def __str__(self) -> str:
        return self.name or f"AgeGroup #{self.pk}"

    def holds(self, age: int) -> bool:
        return (self.age_from is None or age >= self.age_from) and (self.age_to is None or age <= self.age_to)
