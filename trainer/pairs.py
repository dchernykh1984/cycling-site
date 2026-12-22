"""A virtual ride and its calendar event are one pair (specs/716-invite-only-virtual-rides): an event deleted -- marked
so by the site, the admin or Wagtail, or removed for good -- takes its rides with it, whatever path deleted it."""

from django.db.models import Q
from django.db.models.signals import post_delete, post_save, pre_delete, pre_save
from django.dispatch import receiver

from calendar_app.models import Competition

from .models import GroupRide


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
def _removed_ride_takes_its_event(sender, instance, **kwargs):
    """A ride removed for good -- the admin's delete, its host's account deleted -- takes the event whose last ride
    still on it was, as a cancel does (the maintainer, 2026-12-22: the admin obeys the pair). After its row is gone, so
    that an event's rides removed at once see one another gone."""
    from calendar_app.files import delete_event

    held = Q(virtual_ride=instance.pk)
    if instance.competition_id:
        held |= Q(pk=instance.competition_id)
    for event in Competition.objects.filter(held, is_deleted=False):
        if not still_on_besides(event, instance.pk):
            delete_event(event)
