"""The rides saved before Training, given what a ride saved now gets, and each member the FTP history their rides make
(``manage.py training_from_rides``, the maintainer 2026-12-22): sums from the track, intervals.icu's FTP as the starting
value, an estimate for each day ridden, the threshold heart rate; today's estimate alone proposes."""

import datetime
import io
from unittest import mock

import pytest
from django.core.management import call_command
from django.utils import timezone

from accounts.models import User
from tests.test_training_ftp import _member, _ride
from tests.test_training_sync import _answer
from tests.test_virtual_ride_intervals import _connected
from trainer import tracks
from trainer.models import IntervalsConnection, VirtualRide
from training import ftp
from training.models import FtpValue, ThresholdHr

Kind = FtpValue.Kind
ATHLETE = {"sportSettings": [{"types": ["Run"], "ftp": 300}, {"types": ["Ride", "VirtualRide"], "ftp": 240}]}


def _run(*more) -> str:
    said = io.StringIO()
    call_command("training_from_rides", *more, stdout=said)
    return said.getvalue()


def _bare(member, finished, seconds, power_source=VirtualRide.PowerSource.MEASURED):
    return VirtualRide.objects.create(
        user=member, route="center", duration_s=seconds, distance_m=seconds * 8.0, finished_at=finished,
        power_source=power_source,
    )  # fmt: skip


@pytest.mark.django_db
def test_an_older_ride_gets_its_start_and_sums_from_its_track_one_without_a_track_its_start_and_a_demo_ride_none(
    settings, tmp_path
):
    settings.RIDE_TRACKS_DIR = str(tmp_path)
    member, finished = _member(), timezone.now().replace(microsecond=0)
    ride = _bare(member, finished, 1500)
    # five minutes at 150 W, then twenty at 250 W with the heart at 160: a point a second (trainer/tracks.py)
    beats = [(150, 120)] * 300 + [(250, 160)] * 1200
    tracks.keep(ride, [[i + 1, 43.0, 76.0, 0.0, i * 8.0, 8.0, w, 90, hr] for i, (w, hr) in enumerate(beats)], [])
    untracked, demo = _bare(member, finished, 600), _bare(member, finished, 600, VirtualRide.PowerSource.DEMO)
    assert "2 ride(s) given" in _run()
    ride.refresh_from_db()
    untracked.refresh_from_db()
    demo.refresh_from_db()
    assert (ride.started_at, ride.work_kj, ride.peak_20m_hr) == (
        finished - datetime.timedelta(seconds=1500),
        345.0,
        160,
    )
    assert (untracked.started_at, untracked.work_kj) == (finished - datetime.timedelta(seconds=600), None)
    assert demo.started_at is None  # a demo ride counts nowhere
    assert "0 ride(s) given" in _run()  # nothing left to give


@pytest.mark.django_db
@mock.patch("trainer.intervals.requests.request")
def test_intervals_icu_s_ftp_starts_the_history_an_estimate_a_day_ridden_and_only_today_s_proposed(request):
    request.return_value = _answer(ATHLETE)
    member, today = _member(), timezone.localdate()
    _connected(member)
    long_ago, lately = today - datetime.timedelta(days=200), today - datetime.timedelta(days=3)
    old = _ride(member, cp=250, day=long_ago)
    hard = _ride(member, cp=250, day=lately)
    VirtualRide.objects.filter(pk=hard.pk).update(peak_20m_hr=165)
    said = _run()
    assert (
        "FTP 240 W from intervals.icu" in said and "an estimate on 2 of 2 day(s) ridden, today 250 W proposed" in said
    )
    assert FtpValue.objects.get(user=member, kind=Kind.SERVICE).watts == 240  # the cycling FTP, not the run's
    estimates = FtpValue.objects.filter(user=member, kind=Kind.ESTIMATE)
    assert sorted(estimates.values_list("day", flat=True)) == [long_ago, lately, today]
    assert list(FtpValue.objects.filter(user=member, proposed=True).values_list("day", flat=True)) == [today]
    assert [e.ride_id for e in estimates.order_by("day")] == [old.pk, hard.pk, hard.pk]  # each day's own ride
    assert ThresholdHr.objects.get(user=member).day == lately
    rows = FtpValue.objects.filter(user=member).count()
    _run()
    assert FtpValue.objects.filter(user=member).count() == rows  # run again, it writes the same
    assert FtpValue.objects.filter(user=member, proposed=True).count() == 1


@pytest.mark.django_db
@mock.patch("trainer.intervals.requests.request")
def test_a_run_again_proposes_nothing_with_no_ride_since(request):
    request.return_value = _answer(ATHLETE)
    member, today = _member(), timezone.localdate()
    _connected(member)
    _ride(member, cp=250, day=today - datetime.timedelta(days=3))
    _run()
    # the member decides otherwise: a ramp test of 300 W accepted, nothing waiting
    FtpValue.objects.filter(user=member, proposed=True).update(proposed=False)
    FtpValue.objects.create(user=member, day=today, watts=300, kind=Kind.ACCEPTED)
    _run()
    assert not FtpValue.objects.filter(user=member, proposed=True).exists()  # no ride since: a recomputation


@pytest.mark.django_db
@mock.patch("trainer.intervals.requests.request")
def test_training_opened_before_the_run_leaves_the_member_s_first_history_its_proposal(request):
    # (review) opening Training writes today's estimate, unproposed: the first history still proposes it
    request.return_value = _answer(ATHLETE)
    member, today = _member(), timezone.localdate()
    _connected(member)
    _ride(member, cp=250, day=today - datetime.timedelta(days=3))
    FtpValue.objects.create(user=member, day=today, watts=240, kind=Kind.SERVICE)
    ftp.estimate(member, today - datetime.timedelta(days=1))  # the page's own, as it opened the day before the run
    ftp.estimate(member, today)  # and as it opens today
    _run()
    assert list(FtpValue.objects.filter(user=member, proposed=True).values_list("day", "watts")) == [(today, 250)]


@pytest.mark.django_db
@mock.patch("trainer.intervals.requests.request")
def test_a_member_who_rode_only_today_gets_no_proposal_again_after_accepting_another_ftp(request):
    # (review) with no estimate before today, every run again counted as the first history and proposed once more
    request.return_value = _answer(ATHLETE)
    member, today = _member(), timezone.localdate()
    _connected(member)
    _ride(member, cp=250, day=today)
    _run()
    FtpValue.objects.filter(user=member, proposed=True).update(proposed=False)
    FtpValue.objects.create(user=member, day=today, watts=300, kind=Kind.ACCEPTED)
    _run()
    assert not FtpValue.objects.filter(user=member, proposed=True).exists()


@pytest.mark.django_db
def test_a_member_without_a_starting_value_gets_no_estimate_and_a_key_that_no_longer_opens_is_told_and_kept():
    member = _member()
    _ride(member, cp=250, day=timezone.localdate())
    connection = _connected(member)
    IntervalsConnection.objects.filter(pk=connection.pk).update(api_key="sealed with another site's key")
    said = _run()
    assert f"member {member.pk}: their intervals.icu key can no longer be opened" in said
    assert IntervalsConnection.objects.filter(pk=connection.pk).exists()
    assert not FtpValue.objects.filter(user=member).exists()  # a newcomer starts from a test (decision 57)


@pytest.mark.django_db
@mock.patch("trainer.intervals.requests.request")
def test_intervals_icu_asking_to_wait_stops_the_reads_for_a_later_run(request):
    request.return_value = _answer({}, 429)
    first, second = _member(), User.objects.create_user(username="other", email="other@example.com", password="x")
    _connected(first)
    _connected(second, athlete_id="i43")
    said = _run()
    assert request.call_count == 1 and "intervals.icu asks to wait; run this again later" in said
    assert not FtpValue.objects.exists()


@pytest.mark.django_db
@mock.patch("trainer.intervals.requests.request")
def test_a_dry_run_says_what_it_would_write_and_writes_nothing(request):
    request.return_value = _answer(ATHLETE)
    member = _member()
    _connected(member)
    ride = _ride(member, cp=250, day=timezone.localdate())
    said = _run("--dry-run")
    assert "FTP 240 W from intervals.icu" in said and "a dry run: nothing written" in said
    ride.refresh_from_db()
    assert ride.started_at is None and not FtpValue.objects.filter(user=member).exists()
