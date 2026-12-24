"""Who sees the riders of an event, and how late (issue #447, research R9): one module for the rule and its words.

Every page and operation that shows a position, a track, a gate or a call asks ``view`` and nothing else. Editors --
those the site lets edit the event, `can_manage_or_own` -- see everything at once. Anyone else must be let open the
event's page by its own rule, `can_open`, so a rider's place is never shown where the event itself is not; then the
event's setting decides: everyone, its riders and their mentors, those who came by its secret link, or no one.
"""

import enum
from dataclasses import dataclass

from django.utils.translation import gettext

from calendar_app.visibility import can_manage_or_own, can_open
from event_photos.permissions import looked_after
from registrations.models import CompetitionRegistration

from .models import Audience, EventTracking, TrackingInvite


class Level(enum.Enum):
    EDITOR = "editor"
    READER = "reader"
    NONE = "none"


@dataclass(frozen=True)
class View:
    level: Level
    delay_s: int = 0
    moving_only: bool = False


NOTHING = View(Level.NONE)


def _rider_or_mentor(user, competition_id: int) -> bool:
    """Entered here themselves, or looking after somebody who is, with an account or without one."""
    entries = CompetitionRegistration.objects.filter(competition_id=competition_id, is_rejected=False)
    return entries.filter(looked_after(user)).exists()


def view(user, competition) -> View:
    """What ``user`` is given of the event's riders."""
    if competition.is_deleted:
        return NOTHING
    if can_manage_or_own(user, competition):
        return View(Level.EDITOR)
    tracking = EventTracking.objects.filter(competition=competition, enabled=True).first()
    if tracking is None or not can_open(user, competition):
        return NOTHING
    reader = View(Level.READER, tracking.delay_s, tracking.delay_moving_only)
    if tracking.audience == Audience.EVERYONE:
        return reader
    if not user.is_authenticated or tracking.audience == Audience.EDITORS:
        return NOTHING
    if tracking.audience == Audience.RIDERS and _rider_or_mentor(user, competition.pk):
        return reader
    if (
        tracking.audience == Audience.LINK
        and TrackingInvite.objects.filter(tracking=tracking, user=user, key_version=tracking.key_version).exists()
    ):
        return reader
    return NOTHING


def let_in(user, tracking: EventTracking) -> bool:
    """The secret link's reader let in from now on; an invite-only event lets in only those it already lets in."""
    if not can_open(user, tracking.competition):
        return False
    TrackingInvite.objects.update_or_create(
        tracking=tracking, user=user, defaults={"key_version": tracking.key_version}
    )
    return True


def who_sees_words(audience: str) -> str:
    """What the app's agreement says of who will see the rider (constitution XIV), in the active language -- and that
    it may change: the organizer can open the map to more people after the phone agreed (audit, 2026-12-24)."""
    seen = {
        Audience.EVERYONE: gettext("Everyone who opens the event's page will see where you ride."),
        Audience.EDITORS: gettext("Only the event's organizers will see where you ride."),
        Audience.RIDERS: gettext("The event's riders and their mentors will see where you ride."),
        Audience.LINK: gettext("Those the organizer gave the event's secret link will see where you ride."),
    }[Audience(audience)]
    return f"{seen} {gettext('The organizer may change this.')}"
