"""A member's FTP kept (FR-712-031, FR-712-040..043): estimates, tests, one waiting proposal, accepting."""

import datetime

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import User
from trainer.models import VirtualRide
from trainer.records import peak_field
from training import ftp
from training.estimates import CP_SECONDS
from training.models import FtpTestRule, FtpValue, ThresholdHr, WeightEntry

DAY = datetime.date(2026, 12, 22)


def _member():
    member = User.objects.create_user(username="rider", email="rider@example.com", password="x")
    WeightEntry.objects.create(user=member, day=DAY - datetime.timedelta(days=30), kg="75.0", where="training")
    return member


def _ride(member, cp=250, w_prime=20000, day=DAY, measured=True, **peaks):
    fields = {peak_field(t): round(cp + w_prime / t) for t in CP_SECONDS}
    fields.update({peak_field(t): w for t, w in ((int(k[1:]), v) for k, v in peaks.items())})
    return VirtualRide.objects.create(
        user=member,
        route="center",
        duration_s=3600,
        distance_m=30000,
        finished_at=timezone.now(),
        ridden_on=day,
        power_source=VirtualRide.PowerSource.MEASURED if measured else VirtualRide.PowerSource.ESTIMATED,
        **fields,
    )


def _accepted(member, watts):
    return FtpValue.objects.create(user=member, day=DAY, watts=watts, kind=FtpValue.Kind.ACCEPTED)


@pytest.mark.django_db
def test_a_newcomer_gets_no_estimate_and_starts_from_a_test():
    member = _member()
    assert ftp.estimate(member, DAY, fed_by=_ride(member)) is None


@pytest.mark.django_db
def test_a_hard_ride_makes_an_estimate_proposed_and_a_recomputation_proposes_nothing():
    member = _member()
    _accepted(member, 240)
    value = ftp.estimate(member, DAY, fed_by=_ride(member))
    assert value.watts == 250 and value.proposed
    FtpValue.objects.filter(pk=value.pk).update(proposed=False)
    again = ftp.estimate(member, DAY)  # opening Training: no new ride fed it
    assert again.pk == value.pk and not FtpValue.objects.filter(user=member, proposed=True).exists()
    assert again.ride_id == value.ride_id is not None  # the ride that fed it stays linked


@pytest.mark.django_db
def test_easy_rides_and_an_implausible_fit_make_no_estimate():
    member = _member()
    _accepted(member, 300)
    assert ftp.estimate(member, DAY, fed_by=_ride(member, cp=180, w_prime=8000)) is None  # never 85% of 300
    WeightEntry.objects.create(user=member, day=DAY, kg="20.0", where="training")  # 20 kJ is 1000 J/kg for 20 kg
    assert ftp.estimate(member, DAY, fed_by=_ride(member, cp=300, w_prime=20000)) is None


@pytest.mark.django_db
def test_a_ramp_test_is_proposed_and_stands_until_a_later_ride_changes_the_estimate():
    member = _member()
    test = _ride(member, p60=400)
    proposed = ftp.test_ridden(member, test, FtpTestRule.RAMP)
    assert proposed.watts == 300 and proposed.proposed  # no FTP yet: proposed whatever it is
    ftp.estimate(member, DAY, fed_by=test)
    assert FtpValue.objects.get(proposed=True).pk == proposed.pk  # the test's own ride does not replace it
    later = ftp.estimate(
        member, DAY + datetime.timedelta(days=1), fed_by=_ride(member, cp=310, day=DAY + datetime.timedelta(days=1))
    )
    assert later is None  # nothing accepted nor started yet: an estimate needs an FTP to measure hard rides against
    assert FtpValue.objects.get(proposed=True).kind == FtpValue.Kind.TEST


@pytest.mark.django_db
def test_with_intervals_icu_s_ftp_alone_a_test_is_proposed_whatever_it_is():
    # FR-712-041 (review of the articles): the starting value is no accepted FTP -- a test within 1% of it is proposed
    member = _member()
    ftp.service_ftp(member, 300, DAY)
    proposed = ftp.test_ridden(member, _ride(member, p60=401), FtpTestRule.RAMP)
    assert proposed.watts == 301 and proposed.proposed


@pytest.mark.django_db
def test_accepting_the_waiting_proposal_makes_it_the_ftp():
    member = _member()
    proposal = ftp.test_ridden(member, _ride(member, p60=400), FtpTestRule.RAMP)
    accepted = ftp.accept(proposal, by=member)
    assert accepted.kind == FtpValue.Kind.ACCEPTED and ftp.reference(member) == 300
    assert not FtpValue.objects.filter(user=member, proposed=True).exists()
    with pytest.raises(ValueError):
        ftp.accept(proposal, by=member)


@pytest.mark.django_db
def test_intervals_icu_s_ftp_is_the_starting_value_kept_only_when_it_changes():
    member = _member()
    assert ftp.service_ftp(member, 230, DAY) is not None and ftp.service_ftp(member, 230, DAY) is None
    assert ftp.reference(member) == 230
    _accepted(member, 245)
    assert ftp.reference(member) == 245


@pytest.mark.django_db
def test_a_hard_ride_with_a_pulse_gives_the_threshold_heart_rate():
    member = _member()
    _accepted(member, 250)
    ride = _ride(member, p1200=230)
    ride.peak_20m_hr = 170
    assert ftp.threshold_from(ride).bpm == 162


@pytest.mark.django_db
def test_a_day_s_estimate_sees_only_the_rides_up_to_it_and_an_earlier_ride_leaves_a_waiting_test_alone():
    """Reading the whole history must not write today's best into a past day, nor put an earlier ride's estimate over a
    test that waits (review, cycle 1)."""
    member = _member()
    _accepted(member, 240)
    _ride(member, cp=300, w_prime=20000, day=DAY)  # today's strong ride
    old_day = DAY - datetime.timedelta(days=400)
    assert ftp.estimate(member, old_day) is None  # nothing ridden by then: no estimate a year back
    test = ftp.test_ridden(member, _ride(member, p60=400, day=DAY), FtpTestRule.RAMP)
    assert test.proposed
    earlier = _ride(member, cp=260, w_prime=20000, day=DAY - datetime.timedelta(days=3))
    ftp.estimate(member, DAY - datetime.timedelta(days=3), fed_by=earlier)
    assert FtpValue.objects.get(proposed=True) == test  # a ride before the test leaves it waiting
    later = _ride(member, cp=320, w_prime=20000, day=DAY + datetime.timedelta(days=1))
    replaced = ftp.estimate(member, DAY + datetime.timedelta(days=1), fed_by=later)
    assert FtpValue.objects.get(proposed=True) == replaced


@pytest.mark.django_db
def test_a_day_keeps_one_estimate_and_one_threshold_heart_rate():
    # (review) two made at once -- a ride saved as Training opens -- made every later one of that day fail
    member = _member()
    FtpValue.objects.create(user=member, day=DAY, watts=250, kind="estimate")
    with pytest.raises(IntegrityError), transaction.atomic():
        FtpValue.objects.create(user=member, day=DAY, watts=251, kind="estimate")
    FtpValue.objects.create(user=member, day=DAY, watts=252, kind="test")  # tests and the rest: as many as come
    ThresholdHr.objects.create(user=member, day=DAY, bpm=170)
    with pytest.raises(IntegrityError), transaction.atomic():
        ThresholdHr.objects.create(user=member, day=DAY, bpm=171)
