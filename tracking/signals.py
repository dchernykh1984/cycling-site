"""What else changes the online judge's lines (issue #447, research R6, R14): an entry or an account deleted, a rider
moved to another category, the event's bibs. Each marks the event's points after its commit, so the thread writes
them from what is then held."""

from django.db import transaction
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from registrations.models import CompetitionRegistration, RegistrationCategory

from . import analysis, crossings, shown, streams
from .models import GROUP_STARTS_POINT, EventTracking, Track


def mark_event(competition_id: int) -> None:
    """Every timing point of the event's online judge to be written anew, once the change has committed."""

    def mark():
        tracking = EventTracking.objects.filter(competition_id=competition_id).first()
        if tracking is not None:
            crossings.mark_changed(tracking, streams.all_points(tracking))

    transaction.on_commit(mark)


def start_list_changed(competition_id: int) -> None:
    """The event's start list or bibs changed: its points written again, its tracks' finishes and windows' ends
    worked out again (R6, R14), once the change has committed."""
    mark_event(competition_id)
    transaction.on_commit(lambda: analysis.ask_finish(Track.objects.filter(tracking__competition_id=competition_id)))


def group_times_changed(competition_id: int) -> None:
    """A group's start moved in a timing program's stream: the event's tracks' starts worked out again (R14)."""
    transaction.on_commit(lambda: analysis.ask_finish(Track.objects.filter(tracking__competition_id=competition_id)))


@receiver(post_delete, sender=CompetitionRegistration, dispatch_uid="tracking_entry_deleted")
def entry_deleted(sender, instance, **kwargs):
    """Its track stays with its rider (R3) but writes no line any more, and readers are given the rider no more."""
    mark_event(instance.competition_id)
    shown.ask(instance.competition_id)


@receiver(post_delete, sender=Track, dispatch_uid="tracking_track_deleted")
def track_deleted(sender, instance, **kwargs):
    """A track gone with its rider's account: its crossings went with it."""
    mark_event(instance.tracking.competition_id)


@receiver(pre_save, sender=CompetitionRegistration, dispatch_uid="tracking_category_before")
def category_before(sender, instance, **kwargs):
    if instance.pk:
        instance._tracking_category_was = (
            CompetitionRegistration.objects.filter(pk=instance.pk).values_list("category_id", flat=True).first()
        )


@receiver(post_save, sender=CompetitionRegistration, dispatch_uid="tracking_category_after")
def category_after(sender, instance, created, **kwargs):
    """A rider moved to another category: their track counted again against the gates serving them now (R14)."""
    was = instance.__dict__.pop("_tracking_category_was", instance.category_id)
    if created or was == instance.category_id:
        return
    if Track.objects.filter(registration=instance).update(recount_asked_at=timezone.now()):
        mark_event(instance.competition_id)


@receiver(pre_save, sender=RegistrationCategory, dispatch_uid="tracking_category_name_before")
def category_name_before(sender, instance, **kwargs):
    if instance.pk:
        instance._tracking_name_was = (
            RegistrationCategory.objects.filter(pk=instance.pk).values_list("name", flat=True).first()
        )


@receiver(post_save, sender=RegistrationCategory, dispatch_uid="tracking_category_name_after")
def category_name_after(sender, instance, created, **kwargs):
    """A category renamed: its name is in its group's start line (R7)."""
    was = instance.__dict__.pop("_tracking_name_was", instance.name)
    if created or was == instance.name:
        return
    competition_id = instance.competition_id

    def mark():
        tracking = EventTracking.objects.filter(competition_id=competition_id).first()
        if tracking is not None:
            crossings.mark_changed(tracking, {GROUP_STARTS_POINT})

    transaction.on_commit(mark)
