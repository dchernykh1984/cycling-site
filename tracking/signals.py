"""What else changes the online judge's lines (issue #447, research R6, R14): an entry or an account deleted, a rider
moved to another category, the event's bibs, its days or its place. Each marks the event's points, or asks its
recount, after its commit, so the thread works from what is then held."""

from django.db import transaction
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from calendar_app.models import Competition
from registrations.models import CompetitionRegistration, RegistrationCategory, Team

from . import analysis, crossings, files, shown, store, streams
from .models import GROUP_STARTS_POINT, EventTracking, SourceKind, Track, TrackSource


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
    """A track gone with its rider's account or its event: its crossings went with it, its file goes from the disk
    once the deletion holds (FR-012), and readers are given the rider no more -- after the event's days too, as when an
    entry is deleted."""
    mark_event(instance.tracking.competition_id)
    shown.ask(instance.tracking.competition_id)
    path = store.path_of(instance)
    transaction.on_commit(lambda: path.unlink(missing_ok=True))


@receiver(post_delete, sender=TrackSource, dispatch_uid="tracking_file_deleted")
def file_deleted(sender, instance, **kwargs):
    """A rider's uploaded track file goes from the disk with its row -- its account's, its event's or the organizer's
    deletion --, once the deletion holds (FR-012)."""
    if instance.kind == SourceKind.FILE:
        path = files.path_of(instance)
        transaction.on_commit(lambda: path.unlink(missing_ok=True))


# an entry's own fields a rider's mark shows (FR-035); its group is worked out by the category's signals
_ON_A_MARK = frozenset({"last_name", "first_name", "participant_names", "city", "team", "team_id"})


@receiver(post_save, sender=CompetitionRegistration, dispatch_uid="tracking_entry_saved")
def entry_saved(sender, instance, created, update_fields=None, **kwargs):
    """What a rider's mark says -- the entry's name, city or team -- may have been put right: the marks built again,
    after the event's days too, as the protocol shows it (FR-035). A new entry has no track on the map yet, and a save
    of fields no mark shows asks nothing: hundreds of entries added at once ask no build each."""
    if created or (update_fields is not None and not _ON_A_MARK & set(update_fields)):
        return
    competition_id = instance.competition_id
    transaction.on_commit(lambda: shown.ask(competition_id))


@receiver(post_save, sender=Team, dispatch_uid="tracking_team_saved")
def team_saved(sender, instance, created, **kwargs):
    """A team renamed is on the marks of every event its riders are in: those built again, after the days too."""
    if created:
        return
    entries = CompetitionRegistration.objects.filter(team_id=instance.pk).values("competition_id")
    transaction.on_commit(
        lambda: EventTracking.objects.filter(competition_id__in=entries).update(shown_asked_at=timezone.now())
    )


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


@receiver(pre_save, sender=CompetitionRegistration, dispatch_uid="tracking_rejected_before")
def rejected_before(sender, instance, **kwargs):
    if instance.pk:
        instance._tracking_rejected_was = (
            CompetitionRegistration.objects.filter(pk=instance.pk).values_list("is_rejected", flat=True).first()
        )


@receiver(post_save, sender=CompetitionRegistration, dispatch_uid="tracking_rejected_after")
def rejected_after(sender, instance, created, **kwargs):
    """An entry rejected or let in again: readers' marks built again, also after the event's days, and every stream
    of the online judge -- its points' crossings and the groups' starts -- written again: riders are the entries not
    rejected (R7, R9)."""
    was = instance.__dict__.pop("_tracking_rejected_was", instance.is_rejected)
    if created or was == instance.is_rejected:
        return
    competition_id = instance.competition_id

    def after():
        shown.ask(competition_id)
        tracking = EventTracking.objects.filter(competition_id=competition_id).first()
        if tracking is not None:
            crossings.mark_changed(tracking, streams.all_points(tracking) | {GROUP_STARTS_POINT})

    transaction.on_commit(after)


@receiver(pre_save, sender=Competition, dispatch_uid="tracking_event_window_before")
def event_window_before(sender, instance, **kwargs):
    if instance.pk:
        instance._tracking_window_was = (
            Competition.objects.filter(pk=instance.pk).values_list("date_start", "date_end", "location_id").first()
        )


@receiver(post_save, sender=Competition, dispatch_uid="tracking_event_window_after")
def event_window_after(sender, instance, created, **kwargs):
    """The event's days or its place -- whose zone the days are in -- changed: its window moved, so its tracks are
    counted again, positions now in or out of it (R14), as a new margin does. A new place also writes every line
    anew: their clock is its zone's, the crossings unchanged."""
    now = (instance.date_start, instance.date_end, instance.location_id)
    was = instance.__dict__.pop("_tracking_window_was", now)
    if created or was == now:
        return
    competition_id = instance.pk
    place_moved = was[2] != now[2]

    def after():
        EventTracking.objects.filter(competition_id=competition_id).update(recount_asked_at=timezone.now())
        tracking = EventTracking.objects.filter(competition_id=competition_id).first()
        if place_moved and tracking is not None:
            crossings.mark_changed(tracking, streams.all_points(tracking) | {GROUP_STARTS_POINT})
        elif tracking is not None:
            # the groups' starts worked out anew: a race of days takes them from the event's own days alone, and new
            # days move no crossing a margin still holds (review)
            crossings.mark_changed(tracking, streams.all_points(tracking) & {GROUP_STARTS_POINT})

    transaction.on_commit(after)


@receiver(pre_save, sender=RegistrationCategory, dispatch_uid="tracking_category_name_before")
def category_name_before(sender, instance, **kwargs):
    if instance.pk:
        instance._tracking_category_was = (
            RegistrationCategory.objects.filter(pk=instance.pk).values_list("name", "laps").first()
        )


@receiver(post_save, sender=RegistrationCategory, dispatch_uid="tracking_category_name_after")
def category_name_after(sender, instance, created, **kwargs):
    """A category renamed: its name is in its group's start line (R7) and on its riders' marks (FR-035). Its laps
    changed: its riders' finishes and windows' ends worked out again -- where no start-list line names their laps,
    the category's count (R14)."""
    was = instance.__dict__.pop("_tracking_category_was", None)
    if created or was is None:
        return
    renamed, laps_moved = was[0] != instance.name, was[1] != instance.laps
    competition_id, category_id = instance.competition_id, instance.pk

    def mark():
        tracking = EventTracking.objects.filter(competition_id=competition_id).first()
        if tracking is None:
            return
        if renamed:  # the group's start line, and its riders' marks where they say the group
            crossings.mark_changed(tracking, {GROUP_STARTS_POINT})
            shown.ask(competition_id)
        if laps_moved:
            analysis.ask_finish(Track.objects.filter(tracking=tracking, registration__category_id=category_id))

    transaction.on_commit(mark)
