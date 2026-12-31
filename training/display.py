"""How a member likes Training shown (issue #813, FR-712-074): the period of Progress and Records, the years' power
curves as lines or as a surface, the side it is seen from, the years left off the lines, the tables unfolded. Kept in
their account whatever they open Training on; a mentor's own is the same over everyone they coach.
"""

from __future__ import annotations

from django.db import models, transaction
from django.utils.translation import gettext_lazy as _

from accounts.models import User


class Period(models.TextChoices):
    """The days Progress and Records are of, up to the reader's own today; the page counts them (``span`` there)."""

    WEEK = "week", _("Week")
    MONTH = "month", _("Month")
    QUARTER = "quarter", _("3 months")
    YTD = "ytd", _("Since the start of the year")
    YEAR = "year", _("Year")
    ALL = "all", _("All time")
    CUSTOM = "custom", _("Chosen dates")  # the two days kept beside it, ``since`` and ``until``


class Curves(models.TextChoices):
    LINES = "lines"
    SURFACE = "surface"


class Table(models.TextChoices):
    """The tables folded under the charts until opened."""

    FTP = "ftp"
    W_PER_KG = "w_per_kg"
    THRESHOLD = "threshold"
    WEIGHT = "weight"
    WEIGHT_ENTRIES = "weight_entries"
    VOLUME = "volume"
    CURVES = "curves"


# how far the surface may be tilted, in degrees: from nearly its side to nearly its top
TILT = (5, 85)
DEFAULTS: dict = {
    "period": Period.QUARTER.value, "since": None, "until": None,
    "curves": Curves.LINES.value, "turn": 325, "tilt": 25, "hidden_years": [], "open_tables": [Table.VOLUME.value],
}  # fmt: skip


def kept(user) -> dict:
    return {**DEFAULTS, **(user.training_display or {})}


def keep(user, chosen: dict) -> dict:
    """``chosen`` kept over what was; two tabs choosing at once keep both."""
    with transaction.atomic():
        was = User.objects.select_for_update().values_list("training_display", flat=True).get(pk=user.pk) or {}
        user.training_display = {**was, **chosen}
        User.objects.filter(pk=user.pk).update(training_display=user.training_display)
    return kept(user)
