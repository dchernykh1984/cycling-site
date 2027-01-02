"""Progress and records (FR-712-070, FR-712-071, FR-712-080, FR-712-081): the volume by weeks and months, kilocalories,
FTP per kilogram, the period's records and the year curves, over the site's counted rides and the service rides, a twin
left out."""

import datetime
import uuid

import pytest
from django.utils import timezone

from accounts.models import User
from trainer.models import IntervalsUpload, VirtualRide
from training import progress
from training.models import FtpValue, ServiceRide, ThresholdHr, WeightEntry

MONDAY = datetime.date(2026, 12, 21)


def _member(**fields):
    return User.objects.create_user(
        username="rider", email="rider@example.com", password="x", api_token=uuid.uuid4(), **fields
    )


def _ride(member, day, power_source=VirtualRide.PowerSource.MEASURED, **fields):
    return VirtualRide.objects.create(
        user=member, route="center", duration_s=3600, distance_m=30000, elevation_gain_m=200,
        ridden_on=day, power_source=power_source, **{"finished_at": timezone.now(), **fields},
    )  # fmt: skip


def _outdoor(member, day, external_id="1", **fields):
    started = timezone.make_aware(datetime.datetime.combine(day, datetime.time(8)))
    return ServiceRide.objects.create(
        user=member, service="intervals", external_id=external_id, started_at=started, ridden_on=day,
        elapsed_s=7400, duration_s=7200, distance_m=60000, climb_m=500, **fields,
    )  # fmt: skip


@pytest.mark.django_db
def test_a_week_sums_the_site_s_rides_and_the_service_s_a_demo_ride_and_a_twin_left_out():
    member = _member()
    _ride(member, MONDAY, work_kj=700)
    _ride(member, MONDAY + datetime.timedelta(days=6), power_source=VirtualRide.PowerSource.DEMO, work_kj=900)
    kept = _outdoor(member, MONDAY + datetime.timedelta(days=2), work_kj=1500, measured_power=True)
    _outdoor(member, MONDAY + datetime.timedelta(days=2), external_id="2", work_kj=1500, duplicate_of=kept)
    _ride(member, MONDAY + datetime.timedelta(days=7), work_kj=500)  # the next week's Monday
    this, following = progress.volume(member)["weeks"]
    assert this == {
        "week": MONDAY,
        "rides": 2,
        "hours": 3.0,
        "km": 90.0,
        "climb_m": 700,
        "kcal": 2200,
        "estimate": False,
    }
    assert following["week"] == MONDAY + datetime.timedelta(days=7) and following["kcal"] == 500
    assert progress.volume(member)["months"] == [
        {"month": MONDAY.replace(day=1), "rides": 3, "hours": 4.0, "km": 120.0, "climb_m": 900, "kcal": 2700,
         "estimate": False},
    ]  # fmt: skip


@pytest.mark.django_db
def test_a_period_has_the_rides_and_the_values_of_its_own_days_both_ends_in():
    member = _member()
    WeightEntry.objects.create(user=member, day=MONDAY - datetime.timedelta(days=30), kg="80.0", where="training")
    noon = datetime.datetime(2026, 12, 21, 12, tzinfo=datetime.UTC)
    for off, watts in ((-1, 500), (0, 300), (3, 310), (4, 600)):
        day = MONDAY + datetime.timedelta(days=off)
        _ride(member, day, finished_at=noon + datetime.timedelta(days=off), peak_5s_w=watts, route_time_s=1000 + watts)
        FtpValue.objects.create(user=member, day=day, watts=watts, kind="estimate")
        WeightEntry.objects.create(user=member, day=day, kg=f"{70 + off}.0", where="training")
        ThresholdHr.objects.create(user=member, day=day, bpm=150 + off)
    period = MONDAY, MONDAY + datetime.timedelta(days=3)
    assert [week["rides"] for week in progress.volume(member, *period)["weeks"]] == [2]
    assert [month["rides"] for month in progress.volume(member, *period)["months"]] == [2]
    shown = progress.series(member, *period)
    assert [v["watts"] for v in shown["ftp"]] == [300, 310] and [v["bpm"] for v in shown["threshold_hr"]] == [150, 153]
    assert [v["kg"] for v in shown["weight"]] == [70.0, 73.0]
    found = progress.records(member, *period)
    assert (
        found["peaks"][5][0] == 310 and found["routes"][0]["duration_s"] == 1300 and found["routes"][0]["attempts"] == 2
    )
    assert found["years"][2026][5][0] == 600  # a year's curve is the whole year's, whatever the period
    # an end left open
    assert progress.records(member, since=period[1])["peaks"][5][0] == 600
    assert progress.records(member, until=period[1])["peaks"][5][0] == 500
    # an older ride keeps no day of its rider's own: its finish's in UTC
    VirtualRide.objects.update(ridden_on=None)
    assert progress.records(member, *period)["peaks"][5][0] == 310
    assert progress.records(member, *period)["routes"][0]["attempts"] == 2


@pytest.mark.django_db
def test_kilocalories_without_a_power_meter_are_an_estimate():
    member = _member(birth_date=datetime.date(1984, 5, 1), gender=User.Gender.MALE)
    WeightEntry.objects.create(user=member, day=MONDAY, kg="75.0", where="training")
    estimated = _ride(member, MONDAY, power_source=VirtualRide.PowerSource.ESTIMATED, avg_power_w=150)
    assert progress.kcal(estimated, member, progress._Weights(member)) == (540, True)  # 150 W x 3600 s, no work kept
    by_heart = _outdoor(member, MONDAY, avg_hr=140)
    found, estimate = progress.kcal(by_heart, member, progress._Weights(member))
    assert estimate is True and 1500 < found < 2500  # Keytel: two hours at 140 bpm
    # a race by the heart rate alone: its cool-down's minutes are ridden too
    race = _ride(member, MONDAY, power_source=VirtualRide.PowerSource.ESTIMATED, avg_hr_bpm=140)
    alone, _ = progress.kcal(race, member, progress._Weights(member))
    race.cooldown_s = race.duration_s
    assert progress.kcal(race, member, progress._Weights(member)) == (pytest.approx(2 * alone, abs=1), True)
    assert progress.kcal(
        _outdoor(member, MONDAY, external_id="3", calories=1234), member, progress._Weights(member)
    ) == (
        1234,
        False,
    )
    # (review) a service's work on estimated power came before its own count
    estimated_work = _outdoor(member, MONDAY, external_id="4", calories=1234, work_kj=900, measured_power=False)
    assert progress.kcal(estimated_work, member, progress._Weights(member)) == (1234, False)


@pytest.mark.django_db
def test_ftp_comes_per_kilogram_by_the_weight_logged_by_its_day():
    member = _member()
    WeightEntry.objects.create(user=member, day=MONDAY, kg="80.0", where="training")
    FtpValue.objects.create(user=member, day=MONDAY - datetime.timedelta(days=1), watts=240, kind="estimate")
    FtpValue.objects.create(user=member, day=MONDAY + datetime.timedelta(days=1), watts=260, kind="accepted")
    before, after = progress.series(member)["ftp"]
    assert before["w_per_kg"] is None and after["w_per_kg"] == 3.25


@pytest.mark.django_db
def test_each_year_has_its_own_curve_and_the_records_their_best_and_when_it_was_set():
    member = _member()
    first = datetime.datetime(2025, 6, 1, 9, tzinfo=datetime.UTC)
    _ride(member, datetime.date(2025, 6, 1), finished_at=first, peak_5s_w=900, peak_20m_w=240)
    _ride(member, datetime.date(2026, 6, 1), finished_at=first.replace(year=2026), peak_5s_w=850, peak_20m_w=260)
    outdoor = _outdoor(member, datetime.date(2026, 7, 1), peak_20m_w=270)
    # as strong a year later: no new record
    _ride(member, datetime.date(2026, 8, 1), finished_at=first.replace(year=2026, month=8), peak_5s_w=900)
    found = progress.records(member)
    watts = {year: {seconds: best for seconds, (best, _) in curve.items()} for year, curve in found["years"].items()}
    assert watts == {2025: {5: 900, 1200: 240}, 2026: {5: 900, 1200: 270}}
    ended = outdoor.started_at + datetime.timedelta(seconds=outdoor.elapsed_s)
    set_on = {seconds: (best, progress.ended(ride)) for seconds, (best, ride) in found["peaks"].items()}
    assert set_on == {5: (900, first), 1200: (270, ended)}


@pytest.mark.django_db
def test_progress_and_records_are_read_through_the_api(client):
    member = _member()
    WeightEntry.objects.create(user=member, day=MONDAY, kg="70.0", where="training")
    ended = datetime.datetime(2026, 12, 21, 13, 32, tzinfo=datetime.UTC)
    ride = _ride(member, MONDAY, finished_at=ended, work_kj=700, peak_5s_w=800, avg_power_w=200, cooldown_m=500)
    VirtualRide.objects.filter(pk=ride.pk).update(cooldown_s=400)  # 700 kJ over 4000 s: 175 W, its race's alone 200
    IntervalsUpload.objects.create(ride=ride, activity_id="i77", status=IntervalsUpload.Status.DONE)
    headers = {"HTTP_AUTHORIZATION": f"Bearer {member.api_token}"}
    read = client.get("/api/v1/training/progress", **headers).json()
    assert read["weeks"][0]["kcal"] == 700 and read["weight"] == [{"day": "2026-12-21", "value": 70.0}]
    assert read["months"][0]["month"] == "2026-12-01" and read["months"][0]["kcal"] == 700
    records = client.get("/api/v1/training/records", **headers).json()
    key = {"source": "site", "id": ride.pk}
    assert records["peaks"] == [{"seconds": 5, "watts": 800, "finished_at": "2026-12-21T13:32:00Z", "ride": key}]
    assert records["years"] == [{"year": 2026, "peaks": [{"seconds": 5, "watts": 800, "ride": key}]}]
    assert records["rides"] == [
        {
            **key, "day": "2026-12-21", "finished_at": "2026-12-21T13:32:00Z", "name": ride.route_name or "center",
            "kind": ride.kind_label, "duration_s": 4000, "distance_m": 30500, "climb_m": 200, "avg_power_w": 175,
            "measured": True, "peaks": [{"seconds": 5, "watts": 800}], "power_counts": True, "strava_url": "",
            "intervals_url": "https://intervals.icu/activities/i77",
        }
    ]  # fmt: skip
    # the same of a period; one that ends before it begins is refused in words
    for path in ("progress", "records"):
        url = f"/api/v1/training/{path}"
        later = client.get(url, {"since": "2026-12-22"}, **headers).json()
        assert not later.get("weeks") and not later.get("peaks")
        assert client.get(url, {"since": "2026-12-21", "until": "2026-12-21"}, **headers).json().keys() == later.keys()
        refused = client.get(url, {"since": "2026-12-22", "until": "2026-12-21"}, HTTP_ACCEPT_LANGUAGE="en", **headers)
        assert refused.status_code == 422 and "ends before it begins" in refused.json()["detail"]


@pytest.mark.django_db
def test_another_service_s_ftp_shows_only_within_a_tenth_of_the_estimate_before_it():
    member = _member()
    for day, watts, kind in ((1, 260, "service"), (2, 250, "estimate"), (3, 270, "service"), (4, 300, "service")):
        FtpValue.objects.create(user=member, day=MONDAY + datetime.timedelta(days=day), watts=watts, kind=kind)
    shown = [(v["kind"], v["watts"]) for v in progress.series(member)["ftp"]]
    # none before an estimate (the starting value then), 270 within 10% of 250, 300 further off
    assert shown == [("estimate", 250), ("service", 270)]
