"""The participants' rating's data as one whole (issue #436): its groups of disciplines and its age groups, which an
admin replaces at once through the API -- the defaults after a deploy (`specs/436-ratings/rating-defaults.json`),
an edit later. The site's admin edits them one by one too (``ratings.wagtail_hooks``).
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.db import transaction

from calendar_app.models import Discipline, EventType
from ratings.models import AgeGroup, RatingGroup

#: The longest a result may take to weigh half as much, in months
LONGEST_HALF_LIFE_MONTHS = 120


class ConfigRefusedError(ValueError):
    """The data cannot be taken; the message says why, in English (the API's language)."""


def _names(given: dict, where: str, model) -> dict[str, str]:
    names = {code: (given.get(code) or "").strip() for code, _language in settings.LANGUAGES}
    if not all(names.values()):
        raise ConfigRefusedError(f"{where}: a name is needed in every language")
    limit = model._meta.get_field("name").max_length
    if any(len(name) > limit for name in names.values()):
        raise ConfigRefusedError(f"{where}: a name is at most {limit} characters")
    return names


def _check_ages(ages: list[dict]) -> None:
    """The age groups, the youngest first, cover every age once: each starts the year after the one before ends,
    and only the last has no upper age."""
    expected = 0
    for index, age in enumerate(ages):
        where = f"age_groups[{index}]"
        low = age.get("age_from") or 0
        if low != expected:
            raise ConfigRefusedError(f"{where}: starts at {low}, but the ages from {expected} are not covered")
        if not 1 <= age.get("half_life_months", 0) <= LONGEST_HALF_LIFE_MONTHS:
            raise ConfigRefusedError(f"{where}: half_life_months is from 1 to {LONGEST_HALF_LIFE_MONTHS}")
        high = age.get("age_to")
        if high is None:
            if index != len(ages) - 1:
                raise ConfigRefusedError(f"{where}: only the last age group may have no upper age")
            return
        if high < low:
            raise ConfigRefusedError(f"{where}: age_to is under age_from")
        expected = high + 1
    if ages:
        raise ConfigRefusedError("the last age group needs no upper age, so that every age is covered")


def _check_groups(groups: list[dict]) -> None:
    for field, model in (("discipline_ids", Discipline), ("event_type_ids", EventType)):
        seen: dict[int, int] = {}
        for index, group in enumerate(groups):
            for item in group.get(field) or []:
                if item in seen:
                    raise ConfigRefusedError(f"groups[{index}]: {field} {item} is in groups[{seen[item]}] already")
                seen[item] = index
        missing = set(seen) - set(model.objects.filter(pk__in=seen).values_list("pk", flat=True))
        if missing:
            raise ConfigRefusedError(f"{field}: no such ids {sorted(missing)}")


def _kept(model, given: list[dict], where: str) -> dict[int, Any]:
    ids = [item["id"] for item in given if item.get("id") is not None]
    if len(ids) != len(set(ids)):
        raise ConfigRefusedError(f"{where}: an id is given twice")
    found = model.objects.in_bulk(ids)
    unknown = sorted(set(ids) - set(found))
    if unknown:
        raise ConfigRefusedError(f"{where}: no such ids {unknown}")
    return found


def replace_config(data: dict) -> None:
    """Replace every group and age group with ``data`` ({"groups": [...], "age_groups": [...]}), in its order; one
    given with its id keeps it, so that links to it stay."""
    groups, ages = data.get("groups") or [], data.get("age_groups") or []
    _check_groups(groups)
    _check_ages(ages)
    names = [_names(group.get("name") or {}, f"groups[{i}]", RatingGroup) for i, group in enumerate(groups)]
    age_names = [_names(age.get("name") or {}, f"age_groups[{i}]", AgeGroup) for i, age in enumerate(ages)]
    with transaction.atomic():
        kept_groups = _kept(RatingGroup, groups, "groups")
        kept_ages = _kept(AgeGroup, ages, "age_groups")
        RatingGroup.objects.exclude(pk__in=kept_groups).delete()
        AgeGroup.objects.exclude(pk__in=kept_ages).delete()
        for order, (given, name) in enumerate(zip(groups, names, strict=True)):
            group = kept_groups.get(given.get("id")) or RatingGroup()
            for code, value in name.items():
                setattr(group, f"name_{code}", value)
            group.order = order
            group.save()
            group.disciplines.set(given.get("discipline_ids") or [])
            group.event_types.set(given.get("event_type_ids") or [])
        for order, (given, name) in enumerate(zip(ages, age_names, strict=True)):
            age = kept_ages.get(given.get("id")) or AgeGroup()
            for code, value in name.items():
                setattr(age, f"name_{code}", value)
            age.age_from = given.get("age_from")
            age.age_to = given.get("age_to")
            age.half_life_months = given["half_life_months"]
            age.order = order
            age.save()
