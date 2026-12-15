"""The cabinet's sections fold by their headers, and the member's account keeps how they left each (the maintainer,
2026-12-07): every section open until folded, the filters of the people one manages folded until opened. A guest --
an address not yet confirmed -- keeps theirs too."""

from django.db import models, transaction


class Section(models.TextChoices):
    """A section of the cabinet, or the filters inside one, by the key its fold is kept under: the id of its element
    on the page too."""

    DETAILS = "details"
    CONTACT = "contact"
    ACTIVE_REGISTRATIONS = "active-registrations"
    RACE_PHOTOS = "race-photos"
    REGISTRATIONS = "registrations"
    RATINGS = "ratings"
    VIRTUAL_RIDES = "virtual-rides"
    TRACKER_PHONES = "tracker-phones"
    MANAGING = "managing"
    PEOPLE_FILTERS = "people-filters"
    MY_MANAGERS = "my-managers"
    SERVICES = "services"
    ROLE = "role"
    ADDED_BY_ME = "added-by-me"
    API = "api"
    SERVICE_ACCOUNTS = "service-accounts"


#: Folded until the member opens them; everything else is open until folded.
FOLDED_AT_FIRST = frozenset({Section.PEOPLE_FILTERS})


def is_open(user, section: Section) -> bool:
    return (user.cabinet_sections or {}).get(section.value, section not in FOLDED_AT_FIRST)


def folds(user) -> dict[str, bool]:
    """Every section's fold for ``user``: as their account keeps it, else the section's default."""
    return {section.value: is_open(user, section) for section in Section}


def keep(user, section: Section, open_: bool) -> dict[str, bool]:
    """Keep one section open or folded in ``user``'s account; two tabs folding at once keep both."""
    from accounts.models import User

    with transaction.atomic():
        kept = User.objects.select_for_update().values_list("cabinet_sections", flat=True).get(pk=user.pk) or {}
        if open_ == (section not in FOLDED_AT_FIRST):
            kept.pop(section.value, None)  # the default again: nothing to keep
        else:
            kept[section.value] = open_
        User.objects.filter(pk=user.pk).update(cabinet_sections=kept)
    user.cabinet_sections = kept
    return folds(user)
