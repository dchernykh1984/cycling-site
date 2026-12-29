"""A virtual ride and its calendar event are one pair (specs/716-invite-only-virtual-rides): an event deleted -- marked
so by the site, the admin or Wagtail, or removed for good -- takes its rides with it, whatever path deleted it. A ride
removed for good takes no event: only its cancel, asked first, does (api.endpoints.virtual_ride.cancel_group). Nor
does a member's account deleted take the rides and races they hosted: the author of the event one is held in takes it
on, and the rest keep no host."""

from django.conf import settings
from django.db.models import Q
from django.db.models.signals import post_delete, post_save, pre_delete, pre_save
from django.dispatch import receiver

from calendar_app.models import Competition
from registrations.models import CompetitionRegistration

from . import live
from .models import RODE_DEMO, GroupRide, GroupRideMember


def end_rides_of(event: Competition) -> None:
    """Cancel every ride of ``event`` still on: the one its page opens and the races it holds, past ones too (the
    maintainer, 2026-12-22)."""
    rides = Q(competition=event) | Q(pk=event.virtual_ride) if event.virtual_ride else Q(competition=event)
    GroupRide.objects.filter(rides, cancelled=False).update(cancelled=True)


def still_on_besides(event: Competition, ride_pk: int) -> list:
    """The event's rides still on -- ridden or to come, not cancelled -- but ``ride_pk``: none left, that ride's end
    takes the event with it."""
    from calendar_app import schedule

    return [ride for ride in schedule.rides_of(event) if ride.pk != ride_pk and not ride.cancelled]


def _writes_deletion(raw: bool, update_fields) -> bool:
    """Whether a save may change ``is_deleted``: a fixture's raw save does not count, nor one naming other fields."""
    return not raw and (update_fields is None or "is_deleted" in update_fields)


@receiver(pre_save, sender=Competition)
def _note_whether_deleted(sender, instance, raw=False, update_fields=None, **kwargs):
    # asked only of a save that writes it: one naming other fields -- catch_up's, the schedule's -- asks nothing more
    instance._was_deleted = (
        Competition.objects.filter(pk=instance.pk).values_list("is_deleted", flat=True).first()
        if instance.pk is not None and _writes_deletion(raw, update_fields)
        else None
    )


@receiver(post_save, sender=Competition)
def _deleted_takes_its_rides(sender, instance, raw=False, update_fields=None, **kwargs):
    if _writes_deletion(raw, update_fields) and instance.is_deleted and instance._was_deleted is False:
        end_rides_of(instance)


@receiver(pre_delete, sender=Competition)
def _removed_takes_its_rides(sender, instance, **kwargs):
    end_rides_of(instance)


@receiver(post_delete, sender=GroupRide)
def _removed_ride_leaves_its_events(sender, instance, **kwargs):
    """A ride removed for good -- the admin's delete, its host's account deleted -- takes no event with it: what its
    riders had there, the event's protocols and photos, stays (the maintainer, 2026-12-22). The events it was held in
    take their other rides' days, as after a cancel; one left with none keeps its own. After its row is gone, so that
    an event's rides removed at once see one another gone."""
    from calendar_app import schedule

    schedule.follow_ride(instance)


@receiver(pre_delete, sender=GroupRideMember)
def _demo_mark_outlives_its_membership(sender, instance, **kwargs):
    """A race's row ridden in demo mode counts for nothing in the rating (ratings/results.py) once its rider's account
    is deleted too, or the race for good (the maintainer, 2026-12-30): its protocol stays, and so does the entry, which
    takes on the mark the membership kept."""
    if instance.registration_id and GroupRideMember.objects.filter(RODE_DEMO, pk=instance.pk).exists():
        CompetitionRegistration.objects.filter(pk=instance.registration_id).update(rode_demo=True)


@receiver(pre_delete, sender=settings.AUTH_USER_MODEL)
def _hosted_rides_outlive_their_host(sender, instance, **kwargs):
    """A member's account deleted leaves the rides and races they hosted, with their riders' places and results (the
    maintainer, 2026-12-22): each passes to the author of an event it is held in, when that is somebody else, and keeps
    no host else -- nobody runs it then but an admin."""
    for ride in GroupRide.objects.filter(host=instance):
        author = (
            live.events_of(ride)
            .filter(is_deleted=False, submitted_by__isnull=False)
            .exclude(submitted_by=instance)
            .values_list("submitted_by", flat=True)
            .first()
        )
        GroupRide.objects.filter(pk=ride.pk).update(host=author)
