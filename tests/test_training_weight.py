"""A member's weight (FR-712-050, FR-712-051): one a day, the ride's kept copy written only where one is kept."""

import datetime
from decimal import Decimal

import pytest

from accounts.models import User
from trainer.models import TrainerSettings
from training import weight
from training.models import WeightEntry

DAY = datetime.date(2026, 12, 22)


def _member():
    return User.objects.create_user(username="m", email="m@example.com", password="x")


@pytest.mark.django_db
def test_one_entry_a_day_to_a_tenth_within_the_ride_s_bounds():
    member = _member()
    weight.log(member, "62.46", DAY, "training")
    weight.log(member, 62.5, DAY, "ride")
    assert list(WeightEntry.objects.values_list("kg", "where")) == [(Decimal("62.5"), "ride")]
    for wrong in (9.9, 160.1, "heavy"):
        with pytest.raises(weight.WeightError):
            weight.log(member, wrong, DAY, "training")


@pytest.mark.django_db
def test_training_writes_the_ride_s_kept_copy_with_a_newer_stamp():
    member = _member()
    kept = TrainerSettings.objects.create(user=member, data={"mass": 75, "bikeType": "road"}, saved_at=1000)
    weight.set_on_training(member, "61.0", DAY)
    kept.refresh_from_db()
    assert kept.data == {"mass": 61.0, "bikeType": "road"} and kept.saved_at > 1000


@pytest.mark.django_db
def test_with_no_kept_copy_training_logs_the_weight_alone():
    member = _member()
    weight.set_on_training(member, "61.0", DAY)
    assert not TrainerSettings.objects.filter(user=member, saved_at__gt=0).exists()
    assert weight.latest(member).kg == Decimal("61.0")


@pytest.mark.django_db
def test_deleting_the_latest_writes_the_copy_from_the_one_left():
    member = _member()
    kept = TrainerSettings.objects.create(user=member, data={"mass": 75}, saved_at=1000)
    weight.set_on_training(member, "63.0", DAY - datetime.timedelta(days=1))
    mistake = weight.set_on_training(member, "36.0", DAY)
    weight.delete(mistake)
    kept.refresh_from_db()
    assert kept.data["mass"] == 63.0
    weight.delete(weight.latest(member))
    kept.refresh_from_db()
    assert kept.data["mass"] == 63.0  # none left: the ride keeps its value
