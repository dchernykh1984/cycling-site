"""A member's weight (FR-712-050, FR-712-051): one value -- the virtual ride's "mass" setting -- logged on every change
the member makes, one entry a day of their own, a later change that day replacing it. Training writes the ride's kept
copy of its settings with a newer stamp, so an open ride page takes it -- only where a copy is kept: a copy holding the
mass alone would make the ride page, meeting the account first, replace every setting it keeps locally with it.
"""

from __future__ import annotations

import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from trainer.models import TrainerSettings

from .models import WeightEntry

#: The kilograms the ride's mass field takes (trainer/static/trainer/virtual-ride.html, #mass)
BOUNDS = (Decimal(10), Decimal(160))


class WeightError(ValueError):
    """A weight the site does not keep, saying why."""


def kilograms(value) -> Decimal:
    """A weight to a tenth of a kilogram, within the ride's bounds."""
    try:
        kg = Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        raise WeightError("kg: a number of kilograms is needed") from None
    if not BOUNDS[0] <= kg <= BOUNDS[1]:
        raise WeightError(f"kg: from {BOUNDS[0]} to {BOUNDS[1]}")
    return kg


def latest(user) -> WeightEntry | None:
    return WeightEntry.objects.filter(user=user).order_by("-day", "-pk").first()


def log(user, kg, day: datetime.date, where: str) -> WeightEntry:
    """The day's entry, a later one that day replacing it; no later than tomorrow -- a member's own today may be the
    site's tomorrow --, as an entry ahead would stand for the latest weight until deleted (review)."""
    if day > timezone.localdate() + datetime.timedelta(days=1):
        raise WeightError("day: not later than today")
    entry, _ = WeightEntry.objects.update_or_create(
        user=user, day=day, defaults={"kg": kilograms(kg), "where": where, "at": timezone.now()}
    )
    return entry


def _write_ride_copy(user, kg: Decimal) -> bool:
    """The ride's kept settings take the weight, with a newer stamp -- only where a copy is kept."""
    with transaction.atomic():
        kept = TrainerSettings.objects.select_for_update().filter(user=user, saved_at__gt=0).first()
        if kept is None:
            return False
        kept.data = {**kept.data, "mass": float(kg)}
        kept.saved_at = max(int(timezone.now().timestamp() * 1000), kept.saved_at + 1)
        kept.save(update_fields=["data", "saved_at", "updated_at"])
    return True


def kept_on_ride(user) -> float | None:
    """The weight the virtual ride keeps with the account, None while it keeps no copy (its default is no one's word):
    Training offers it for one press while the log is empty (FR-712-051)."""
    kept = TrainerSettings.objects.filter(user=user, saved_at__gt=0).first()
    mass = (kept.data or {}).get("mass") if kept else None
    return float(mass) if isinstance(mass, int | float) and not isinstance(mass, bool) else None


def set_on_training(user, kg, day: datetime.date, where: str = WeightEntry.Where.TRAINING) -> WeightEntry:
    """A weight the member typed on Training, or one sent through the API, by them or their mentor: logged, and the
    ride's kept copy written."""
    entry = log(user, kg, day, where)
    if entry == latest(user):
        _write_ride_copy(user, entry.kg)
    return entry


def from_ride(
    user, settings: dict, kept_mass, first: bool, day: datetime.date, adopted_kg: float | None = None
) -> tuple[dict, bool]:
    """The ride's settings as an account keeps them (FR-712-050): the page's first push to an account with no copy
    kept takes the log's latest weight, logging nothing, and is answered as not accepted so the page adopts it -- unless
    the page changed the weight it took from the log (``adopted_kg``): that is the member's own, kept and logged, as a
    later accepted push's change is. The settings to keep, and whether the push stands as it came."""
    mass = settings.get("mass")
    if first:
        entry = latest(user)
        if entry is None:
            return settings, True  # nothing logged yet: the page's default is no weight the member gave
        if adopted_kg is None or mass == adopted_kg:
            # no change of the page's own: the log's latest stands -- one typed on Training since the page took one
            return {**settings, "mass": float(entry.kg)}, mass == float(entry.kg)
        kept_mass = adopted_kg  # the member changed the weight the page took: theirs, logged
    if mass is not None and mass != kept_mass:
        try:
            log(user, mass, day, WeightEntry.Where.RIDE)
        except WeightError:
            pass  # a weight past the log's bounds is kept in the ride's settings alone
    return settings, True


def delete(entry: WeightEntry) -> None:
    """A mistaken entry deleted: deleting the latest writes the ride's kept copy from the latest one left; with none
    left the ride's value stays as it is."""
    user, was_latest = entry.user, entry == latest(entry.user)
    entry.delete()
    left = latest(user) if was_latest else None
    if left is not None:
        _write_ride_copy(user, left.kg)
