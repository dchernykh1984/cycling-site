"""The training app's data (issue #712): what each table holds once, and the peaks a service ride keeps."""

import datetime

import pytest
from django.db import IntegrityError, transaction

from accounts.models import User
from trainer.records import PEAK_FIELDS
from training.models import ServiceRide, WeightEntry, Workout


def _member(name="rider"):
    return User.objects.create_user(username=name, email=f"{name}@example.com", password="x")


def test_a_service_ride_keeps_the_peaks_the_site_s_rides_keep():
    """The same 14 lengths on both kinds of ride, so a curve reads them alike (trainer.records.PEAK_SECONDS)."""
    fields = {f.name for f in ServiceRide._meta.get_fields()}
    assert set(PEAK_FIELDS) <= fields


@pytest.mark.django_db
def test_a_member_has_one_own_plan_and_one_workout_an_event():
    member = _member()
    Workout.objects.create(owner=member, name="My plan", source=Workout.Source.OWN_PLAN)
    with pytest.raises(IntegrityError), transaction.atomic():
        Workout.objects.create(owner=member, name="My plan again", source=Workout.Source.OWN_PLAN)
    Workout.objects.create(owner=member, name="Sent", intervals_event_id=7)
    with pytest.raises(IntegrityError), transaction.atomic():
        Workout.objects.create(owner=member, name="Sent twice", intervals_event_id=7)
    # another member may have the same event id: their own calendar's
    Workout.objects.create(owner=_member("other"), name="Theirs", intervals_event_id=7)


@pytest.mark.django_db
def test_one_weight_a_day():
    member, day = _member(), datetime.date(2026, 12, 22)
    WeightEntry.objects.create(user=member, day=day, kg="62.5", where=WeightEntry.Where.TRAINING)
    with pytest.raises(IntegrityError), transaction.atomic():
        WeightEntry.objects.create(user=member, day=day, kg="63.0", where=WeightEntry.Where.RIDE)


def test_the_release_finds_every_mentorship_untold_and_a_later_one_is_told():
    """FR-712-004: the migration adds the flag false for every row there is -- waiting requests too -- and new rows
    default to true, their consent page naming training."""
    import importlib

    from accounts.models import ManagedMember

    migration = importlib.import_module("accounts.migrations.0037_managedmember_training_told").Migration
    added, altered = migration.operations
    assert added.field.default is False and altered.field.default is True
    assert ManagedMember._meta.get_field("training_told").default is True


@pytest.mark.django_db
def test_a_ride_lets_go_of_a_deleted_workout_and_keeps_its_sums():
    """FR-712-010: a workout is erased; the rides done with it keep their sums and lose only the link."""
    from django.utils import timezone

    from trainer.models import VirtualRide

    member = _member()
    workout = Workout.objects.create(owner=member, name="5 x 3 min")
    ride = VirtualRide.objects.create(
        user=member,
        route="center",
        duration_s=3600,
        distance_m=30000,
        workout=workout,
        work_kj=700,
        finished_at=timezone.now(),
    )
    workout.delete()
    ride.refresh_from_db()
    assert ride.workout is None and ride.work_kj == 700
