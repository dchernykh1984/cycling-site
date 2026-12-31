"""How a member likes Training shown (issue #813, FR-712-074): the period of Progress and Records, the years' power
curves as lines or as a surface, the side it is seen from, the years left off the lines, what is folded there. Kept in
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


class Fold(models.TextChoices):
    """What folds on Progress and Records: a section by its header, a table by the line over it."""

    FTP = "ftp"
    W_PER_KG = "w_per_kg"
    THRESHOLD = "threshold"
    WEIGHT = "weight"
    VOLUME = "volume"
    ROUTES = "routes"
    PEAKS = "peaks"
    CURVES = "curves"
    UNCOUNTED = "uncounted"  # the rides whose power does not count
    FTP_TABLE = "ftp_table"
    W_PER_KG_TABLE = "w_per_kg_table"
    THRESHOLD_TABLE = "threshold_table"
    WEIGHT_TABLE = "weight_table"
    WEIGHT_ENTRIES = "weight_entries"
    VOLUME_TABLE = "volume_table"
    CURVES_TABLE = "curves_table"


# folded until opened; everything else is open until folded
FOLDED_AT_FIRST = frozenset({
    Fold.UNCOUNTED, Fold.FTP_TABLE, Fold.W_PER_KG_TABLE, Fold.THRESHOLD_TABLE, Fold.WEIGHT_TABLE, Fold.WEIGHT_ENTRIES,
    Fold.CURVES_TABLE,
})  # fmt: skip
# how far the surface may be tilted, in degrees: from nearly its side to nearly its top
TILT = (5, 85)
DEFAULTS: dict = {
    "period": Period.QUARTER.value, "since": None, "until": None,
    "curves": Curves.LINES.value, "turn": 325, "tilt": 25, "hidden_years": [],
    "folds": {fold.value: fold not in FOLDED_AT_FIRST for fold in Fold},  # open or folded
}  # fmt: skip


def _over(was: dict, chosen: dict) -> dict:
    """``chosen`` over what was, each fold by itself: Progress and Records fold what the other does not show."""
    return {**was, **chosen, "folds": {**was.get("folds", {}), **chosen.get("folds", {})}}


def kept(user) -> dict:
    return _over(DEFAULTS, user.training_display or {})


def keep(user, chosen: dict) -> dict:
    """``chosen`` kept over what was; two tabs choosing at once keep both."""
    with transaction.atomic():
        was = User.objects.select_for_update().values_list("training_display", flat=True).get(pk=user.pk) or {}
        user.training_display = _over(was, chosen)
        User.objects.filter(pk=user.pk).update(training_display=user.training_display)
    return kept(user)
