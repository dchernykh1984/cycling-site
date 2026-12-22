"""A virtual ride and its calendar event are one pair (specs/716-invite-only-virtual-rides): an event deleted -- marked
so by the site, the admin or Wagtail, or removed for good -- takes its rides with it, whatever path deleted it."""

from django.db.models import Q
from django.db.models.signals import post_save, pre_delete, pre_save
from django.dispatch import receiver

from calendar_app.models import Competition

from .models import GroupRide


def end_rides_of(event: Competition) -> None:
    """Cancel every ride of ``event`` still on: the one its page opens and the races it holds, past ones too (the
    maintainer, 2026-12-22)."""
    rides = Q(competition=event) | Q(pk=event.virtual_ride) if event.virtual_ride else Q(competition=event)
    GroupRide.objects.filter(rides, cancelled=False).update(cancelled=True)


@receiver(pre_save, sender=Competition)
def _note_whether_deleted(sender, instance, raw=False, **kwargs):
    if raw or instance.pk is None:
        return
    instance._was_deleted = Competition.objects.filter(pk=instance.pk).values_list("is_deleted", flat=True).first()


@receiver(post_save, sender=Competition)
def _deleted_takes_its_rides(sender, instance, raw=False, **kwargs):
    if not raw and instance.is_deleted and getattr(instance, "_was_deleted", None) is False:
        end_rides_of(instance)


@receiver(pre_delete, sender=Competition)
def _removed_takes_its_rides(sender, instance, **kwargs):
    end_rides_of(instance)
