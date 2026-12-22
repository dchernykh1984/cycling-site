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
