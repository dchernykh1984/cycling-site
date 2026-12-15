"""Who sees the riders (issue #447, research R9): one module for the rule and its words."""

from django.utils.translation import gettext

from .models import Audience


def who_sees_words(audience: str) -> str:
    """What the app's agreement says of who will see the rider (constitution XIV), in the active language."""
    return {
        Audience.EVERYONE: gettext("Everyone who opens the event's page will see where you ride."),
        Audience.EDITORS: gettext("Only the event's organizers will see where you ride."),
        Audience.RIDERS: gettext("The event's riders and their mentors will see where you ride."),
        Audience.LINK: gettext("Those the organizer gave the event's secret link will see where you ride."),
    }[Audience(audience)]
