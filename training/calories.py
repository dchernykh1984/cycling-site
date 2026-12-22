"""A ride's calories (FR-712-071), the first that applies: the work on the pedals where power was measured (1 kJ as
1 kcal: the body turns about a quarter of what it burns into work, and a kilocalorie is 4.184 kJ); a site ride's work
on its estimated power, an estimate -- the number the site already sends to Strava and intervals.icu with the ride; a
service ride's own count; Keytel's formula (2005) from heart rate, age, sex and weight, an estimate; else none.
"""

from __future__ import annotations

KJ_PER_KCAL = 4.184


def keytel_kcal(avg_hr: float, minutes: float, age: float, male: bool, weight_kg: float) -> float:
    """Keytel et al. (2005), energy expenditure from heart rate without VO2max, in kilocalories; never below zero."""
    if male:
        kj_per_min = -55.0969 + 0.6309 * avg_hr + 0.1988 * weight_kg + 0.2017 * age
    else:
        kj_per_min = -20.4022 + 0.4472 * avg_hr - 0.1263 * weight_kg + 0.074 * age
    return max(0.0, kj_per_min / KJ_PER_KCAL * minutes)


def calories(
    *,
    work_kj: float | None,
    measured: bool,
    source_kcal: float | None = None,
    avg_hr: float | None = None,
    minutes: float = 0,
    age: float | None = None,
    male: bool | None = None,
    weight_kg: float | None = None,
) -> tuple[int | None, bool]:
    """A ride's kilocalories and whether they are an estimate, by FR-712-071's order."""
    if work_kj is not None and measured:
        return round(work_kj), False
    if work_kj is not None:
        return round(work_kj), True
    if source_kcal is not None:
        return round(source_kcal), False
    if avg_hr and minutes and age is not None and male is not None and weight_kg:
        return round(keytel_kcal(avg_hr, minutes, age, male, weight_kg)), True
    return None, False
