"""A ride whose power does not count (issue #813, FR-712-083): marked by the member or their mentor, it leaves the
peaks, the curves, the new records' comparison and the FTP, stays in the volume, and comes back whole."""

import datetime
import itertools
import random
import uuid

import pytest
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from accounts.models import ManagedMember, User
from trainer.models import VirtualRide
from trainer.records import new_records, peak_field, route_bests, summary
from training import dedup, ftp, progress, saving, sync
from training.estimates import CP_SECONDS
from training.models import FtpTestRule, FtpValue, ServiceRide, ThresholdHr, WeightEntry

API = "/api/v1/training"
DAY = datetime.date(2026, 9, 1)
NOON = datetime.datetime(2026, 9, 1, 12, tzinfo=datetime.UTC)


def _member(name="rider"):
    member = User.objects.create_user(username=name, email=f"{name}@example.com", password="x", api_token=uuid.uuid4())
    WeightEntry.objects.create(user=member, day=DAY - datetime.timedelta(days=30), kg="75.0", where="training")
    # chosen before every ride here, by the day and by the clock: what each day's estimate is measured against
    FtpValue.objects.create(
        user=member, day=DAY - datetime.timedelta(days=30), at=NOON - datetime.timedelta(days=30), watts=240,
        kind=FtpValue.Kind.ACCEPTED,
    )  # fmt: skip
    return member


def _efforts(cp, w_prime=20000):
    return {peak_field(seconds): round(cp + w_prime / seconds) for seconds in CP_SECONDS}


def _site(member, cp, off=0, hours=0, **fields):
    return VirtualRide.objects.create(
        user=member, route="center", duration_s=3600, distance_m=30000, elevation_gain_m=200, avg_power_w=cp,
        finished_at=NOON + datetime.timedelta(days=off, hours=hours), ridden_on=DAY + datetime.timedelta(days=off),
        **{"power_source": VirtualRide.PowerSource.MEASURED, **_efforts(cp), "peak_20m_hr": 160, **fields},
    )  # fmt: skip


def _service(member, cp, off=0, external_id="1"):
    day = DAY + datetime.timedelta(days=off)
    return ServiceRide.objects.create(
        user=member, service="intervals", external_id=external_id, ridden_on=day, measured_power=True,
        started_at=NOON - datetime.timedelta(hours=8) + datetime.timedelta(days=off), elapsed_s=3600, duration_s=3600,
        distance_m=40000, climb_m=100, **_efforts(cp),
    )  # fmt: skip


def _state(member) -> dict:
    """All that is made of the rides' power, as its readers see it."""
    waits = ftp.waiting(member)
    records = progress.records(member)
    return {
        "ftp": [(v.day, v.kind, v.watts, v.ride_id, v.service_ride_id) for v in _shown(member)],
        "threshold": [(v.day, v.bpm, v.ride_id) for v in ftp.standing(ThresholdHr.objects.filter(user=member))],
        "waits": waits and (waits.day, waits.kind, waits.watts),
        "peaks": {seconds: (watts, ride.pk) for seconds, (watts, ride) in records["peaks"].items()},
        "years": {y: {s: (w, r.pk) for s, (w, r) in curve.items()} for y, curve in records["years"].items()},
        "summary": summary(member),
    }


def _shown(member):
    return ftp.standing(FtpValue.objects.filter(user=member))


def _days(member):
    return [v.day for v in FtpValue.objects.filter(user=member, kind=FtpValue.Kind.ESTIMATE)]


def _estimates_without(member, gone, days=None) -> dict:
    """Each day's estimate as one made afresh would come out had the rides ``gone`` no power meter at all."""
    days = days or _days(member)
    found = {}
    with transaction.atomic():
        for ride in gone:
            meter = (
                {"power_source": VirtualRide.PowerSource.ESTIMATED}
                if isinstance(ride, VirtualRide)
                else {"measured_power": False}
            )
            type(ride).objects.filter(pk=ride.pk).update(**meter, power_counts=True)
        FtpValue.objects.filter(user=member, kind=FtpValue.Kind.ESTIMATE).delete()
        for day in days:
            value = ftp.estimate(member, day)
            if value:
                found[day] = value.watts
        transaction.set_rollback(True)
    return found


@pytest.mark.django_db
def test_rides_marked_and_returned_in_any_order_leave_the_ftp_as_without_them_and_come_back_whole():
    """Every set of six rides -- two of one day, one read from intervals.icu, one no effort counts in, one 95 days on --
    gone through one mark at a time, a different way each: at each the estimates are those made with none of the marked
    rides' power, one that nothing makes is out of sight, and with every ride back all is as it was before the first."""
    member = _member()
    rides = [
        _site(member, 250), _site(member, 270, off=10), _site(member, 262, off=10, hours=3),
        _service(member, 281, off=30), _site(member, 120, off=40), _site(member, 255, off=105),
    ]  # fmt: skip
    for ride in rides:
        if isinstance(ride, VirtualRide):
            saving.after_save(ride)
        else:
            ftp.estimate(member, ride.ridden_on, fed_by=ride)
    before = _state(member)
    assert len([v for v in before["ftp"] if v[1] == "estimate"]) == 5 and before["waits"] and before["threshold"]
    everyone, gone = set(range(len(rides))), set()
    order = random.Random(813)  # noqa: S311 -- the same way through them every run
    sets = [set(some) for size in everyone for some in itertools.combinations(sorted(everyone), size + 1)]
    order.shuffle(sets)
    checked = 0
    for wanted in [*sets, set()]:
        moves = list(wanted ^ gone)
        order.shuffle(moves)
        for at in moves:
            ftp.count_power(rides[at], at in gone)
            gone ^= {at}
        shown = {v.day: v.watts for v in _shown(member).filter(kind=FtpValue.Kind.ESTIMATE)}
        assert shown == _estimates_without(member, [rides[i] for i in gone]), sorted(gone)
        marked = {rides[i].pk for i in gone if isinstance(rides[i], VirtualRide)}
        assert not marked & {v.ride_id for v in _shown(member)}, sorted(gone)
        assert not marked & {v.ride_id for v in ftp.standing(ThresholdHr.objects.filter(user=member))}, sorted(gone)
        checked += 1
    assert checked == 64 and not gone
    assert _state(member) == before


def _some(of):
    """Every set of them but the empty one."""
    return [some for size in range(1, len(of) + 1) for some in itertools.combinations(of, size)]


@pytest.mark.django_db
def test_rides_left_out_bring_nothing_back_by_being_deleted_in_any_order_or_at_once():
    """Two hard rides, the first an FTP test with a copy in intervals.icu, one no effort of which counts, one read from
    there: whichever of them are left out and whichever of the site's of those deleted -- one after another either way
    round, or together, as the admin's list deletes them --, nothing comes into sight by it. Once those left count
    again, the copy as well, each day's estimate is as they make it, and the test's result is there with its ride or
    its copy; no day's estimate is missed but one that hung on a ride deleted (the known limit in ``ride_deleted``)."""
    member = _member()
    rides = [
        _site(member, 250, hours=-7), _site(member, 270, off=10), _site(member, 120, off=40),
        _service(member, 281, off=30, external_id="2"),
    ]  # fmt: skip
    tested, copy = rides[0], _service(member, 250)
    for ride in rides[:3]:
        saving.after_save(ride)
    ftp.estimate(member, rides[3].ridden_on, fed_by=rides[3])
    dedup.service_ride_read(copy)
    ftp.test_ridden(member, tested, FtpTestRule.TWENTY)
    assert len(_days(member)) == 4

    def seen():
        return {name: of for name, of in _state(member).items() if name != "summary"}  # its kilometres go with a ride

    def one_by_one(pks):
        for pk in pks:
            VirtualRide.objects.get(pk=pk).delete()

    ways = {
        "one by one": one_by_one,
        "the last first": lambda pks: one_by_one(pks[::-1]),
        "together": lambda pks: VirtualRide.objects.filter(pk__in=pks).delete(),
    }
    checked = 0
    for marked in _some(rides):
        for deleted in _some([ride for ride in marked if isinstance(ride, VirtualRide)]):
            for way in ways if len(deleted) > 1 else ["together"]:
                case = [ride.pk for ride in marked], [ride.pk for ride in deleted], way
                with transaction.atomic():
                    for ride in marked:
                        ftp.count_power(ride, False)
                    before, days = seen(), _days(member)
                    hung = FtpValue.objects.filter(ride__in=[ride for ride in deleted if ride != tested])
                    missed = {value.day for value in hung}
                    ways[way]([ride.pk for ride in deleted])
                    assert seen() == before, case
                    for ride in [r for r in marked if r not in deleted] + [copy] * (tested in deleted):
                        ftp.count_power(ride, True)
                    made = {v.day: v.watts for v in _shown(member).filter(kind=FtpValue.Kind.ESTIMATE)}
                    afresh = _estimates_without(member, [], days)
                    assert {day: afresh.get(day) for day in made} == made and {*afresh} - {*made} <= missed, case
                    assert _shown(member).filter(kind=FtpValue.Kind.TEST).count() == 1, case
                    thresholds = {v.day for v in ftp.standing(ThresholdHr.objects.filter(user=member))}
                    assert thresholds == {ride.ridden_on for ride in rides[:2] if ride not in deleted}, case
                    checked += 1
                    transaction.set_rollback(True)
    assert checked == 66


@pytest.mark.django_db
def test_the_admin_shows_a_ride_s_mark_and_leaves_it_to_training(client):
    """Unticked there, the peaks left with the ride's power and its FTP stayed."""
    ride = _site(_member(), 280)
    client.force_login(User.objects.create_superuser("boss", "boss@example.com", "x"))
    page = client.get(reverse("admin:trainer_virtualride_change", args=[ride.pk]))
    assert page.status_code == 200
    html = page.content.decode()
    assert "field-power_counts" in html and 'name="power_counts"' not in html and 'name="peak_5s_w"' in html


@pytest.mark.django_db
def test_an_account_goes_whole_with_a_ride_left_out_in_it():
    member = _member()
    ride = _site(member, 420, hours=-7)
    _service(member, 420)
    saving.after_save(ride)
    ftp.test_ridden(member, ride, FtpTestRule.TWENTY)
    ftp.count_power(ride, False)
    member.delete()
    assert not any(kept.objects.exists() for kept in (VirtualRide, ServiceRide, FtpValue, ThresholdHr))


@pytest.mark.django_db
def test_a_ride_s_power_not_counted_leaves_the_records_and_stays_in_the_volume():
    member = _member()
    broken = _site(member, 400, route_time_s=1500)
    good = _site(member, 260, off=1, route_time_s=1600)
    volume, best = progress.volume(member), route_bests(member)[0]
    assert best.duration_s == 1500 and best.best_avg_power_w == 400
    ftp.count_power(broken, False)
    found = progress.records(member)
    assert {ride.pk for _, ride in found["peaks"].values()} == {good.pk}
    assert {ride.pk for curve in found["years"].values() for _, ride in curve.values()} == {good.pk}
    assert summary(member)["peaks"]["peak_5s_w"] == good.peak_5s_w
    # its time on the route is the road's, not the meter's; its average power is the meter's
    best = route_bests(member)[0]
    assert best.duration_s == 1500 and best.best_avg_power_w == 260 and best.attempts == 2
    assert progress.volume(member) == volume
    # those named and those not counted, the latest first, each with its mark
    assert [(ride["id"], ride["power_counts"]) for ride in found["rides"]] == [(good.pk, True), (broken.pk, False)]
    # the next ride's records are measured against the rides whose power counts
    following = _site(member, 300, off=2)
    assert "peak_20m_w" in new_records(member, following)
    ftp.count_power(broken, True)
    assert "peak_20m_w" not in new_records(member, following)
    ftp.count_power(following, False)
    assert not [field for field in new_records(member, following) if field.startswith("peak_")]


@pytest.mark.django_db
def test_a_proposal_made_of_a_ride_s_power_waits_for_no_one_while_it_does_not_count():
    member = _member()
    ride = _site(member, 280)
    test = ftp.test_ridden(member, ride, FtpTestRule.TWENTY)
    assert ftp.waiting(member) == test
    ftp.count_power(ride, False)
    assert ftp.waiting(member) is None
    with pytest.raises(ValueError):
        ftp.accept(test, member)
    ftp.count_power(ride, True)
    assert ftp.waiting(member) == test
    accepted = ftp.accept(test, member)
    # an FTP accepted is its rider's word: it stays
    ftp.count_power(ride, False)
    assert ftp.reference(member) == accepted.watts and accepted in list(_shown(member))


@pytest.mark.django_db
def test_an_estimate_made_anew_without_the_ride_it_hung_on_is_seen_again():
    member = _member()
    broken = _site(member, 280)
    saving.after_save(broken)
    ftp.count_power(broken, False)
    assert not _shown(member).filter(kind=FtpValue.Kind.ESTIMATE).exists()
    assert ftp.estimate(member, DAY) is None  # Training opened again: nothing to make one of
    _site(member, 265)
    value = ftp.estimate(member, DAY)
    assert value.watts == 265 and value in list(_shown(member))


def _came(member, kind, external_id):
    """A copy of one ride arrived: sent by the site's own page, or read from intervals.icu."""
    if kind == "site":
        ride = _site(member, 400, hours=-7)
        saving.after_save(ride)
    else:
        ride = _service(member, 400, external_id=external_id)
        dedup.service_ride_read(ride)
    return ride


@pytest.mark.django_db
@pytest.mark.parametrize("before", [True, False])
@pytest.mark.parametrize("kinds", [("site", "service"), ("service", "site"), ("service", "service")])
def test_one_ride_has_one_mark_whichever_copy_of_it_came_first_and_whichever_is_left(kinds, before):
    """Marked before its other copy came or after: the two carry the mark together and lose it together, and the site's
    own deleted, the one read from intervals.icu, on its own again, is judged as they were."""
    member = _member()
    first = _came(member, kinds[0], "1")
    if before:
        ftp.count_power(first, False)
    copies = [first, _came(member, kinds[1], "2")]

    def marks():
        for ride in copies:
            ride.refresh_from_db()
        return [ride.power_counts for ride in copies]

    assert marks() == [not before] * 2
    kept = next(r for r in copies if isinstance(r, VirtualRide) or not (r.duplicate_of_id or r.duplicate_of_ride_id))
    if not before:
        ftp.count_power(kept, False)
    assert marks() == [False, False] and not progress.records(member)["peaks"]
    ftp.count_power(kept, True)
    assert marks() == [True, True] and progress.records(member)["peaks"]
    ftp.count_power(kept, False)
    if "site" in kinds:
        left = copies[kinds.index("service")]
        kept.delete()
        left.refresh_from_db()
        assert left.duplicate_of_ride is None and not left.power_counts and not progress.records(member)["peaks"]
        ftp.count_power(left, True)
        assert progress.records(member)["peaks"]


@pytest.mark.django_db
def test_a_test_s_result_on_a_copy_of_the_ride_is_back_with_the_ride_kept():
    member = _member()
    read = _service(member, 280)  # a head unit's ride of the test
    result = ftp.test_ridden(member, read, FtpTestRule.TWENTY)
    ftp.count_power(read, False)
    came = _site(member, 280, hours=-7)  # the site's own copy, sent late from an app that had no connection
    saving.after_save(came)
    assert not came.power_counts and ftp.waiting(member) is None
    ftp.count_power(came, True)
    assert ftp.waiting(member) == result
    ftp.count_power(came, False)
    assert ftp.waiting(member) is None and result not in _shown(member)


@pytest.mark.django_db
def test_a_ride_that_comes_marked_feeds_no_estimate_and_takes_no_proposal_s_place():
    member, today = _member(), timezone.localdate()
    off = (today - DAY).days
    saving.after_save(_site(member, 262, off=off - 3))
    waits = ftp.waiting(member)
    assert waits
    short = _service(member, 400, off=off)
    ftp.count_power(short, False)
    longer = _service(member, 400, off=off, external_id="2")  # a second head unit's file of that ride, read later
    longer.elapsed_s += 60
    dedup.service_ride_read(longer)
    assert longer.duplicate_of is None and not longer.power_counts
    sync._estimate_after(member, [longer])
    ftp.test_ridden(member, longer, FtpTestRule.TWENTY)
    assert ftp.waiting(member) == waits


@pytest.mark.django_db
def test_of_two_head_units_the_one_with_a_power_meter_is_kept_and_judged_as_the_other_was():
    member = _member()
    other = _service(member, 380, external_id="2")
    ServiceRide.objects.filter(pk=other.pk).update(measured_power=False)
    ftp.count_power(other, False)
    better = _service(member, 380, external_id="3")
    dedup.service_ride_read(better)
    better.refresh_from_db()
    assert better.duplicate_of is None and not better.power_counts


@pytest.mark.django_db
def test_a_member_marks_their_ride_a_mentor_their_member_s_and_no_one_another_s(client):
    member, mentor, stranger = _member(), _member("mentor"), _member("stranger")
    ManagedMember.objects.create(manager=mentor, member=member, accepted_at=timezone.now())
    ride, read = _site(member, 280), _service(member, 300, off=3)
    demo = _site(member, 900, off=4, power_source=VirtualRide.PowerSource.DEMO)
    twin = _service(member, 281, external_id="2")
    ServiceRide.objects.filter(pk=twin.pk).update(duplicate_of_ride=ride)

    def put(who, source, pk, counts, **query):
        url = f"{API}/rides/{source}/{pk}/power"
        url += "".join(f"?{key}={value}" for key, value in query.items())
        return client.put(
            url, {"counts": counts}, content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {who.api_token}"
        )

    answer = put(member, "site", ride.pk, False)
    assert answer.status_code == 200, answer.content
    told = answer.json()
    assert (told["id"], told["source"], told["power_counts"], told["day"]) == (ride.pk, "site", False, "2026-09-01")
    assert put(mentor, "intervals", read.pk, False, member=member.pk).status_code == 200
    ride.refresh_from_db()
    read.refresh_from_db()
    assert not ride.power_counts and not read.power_counts
    assert put(mentor, "site", ride.pk, True, member=member.pk).json()["power_counts"] is True
    ride.refresh_from_db()
    assert ride.power_counts
    for who, source, pk, query in (
        (stranger, "site", ride.pk, {}), (stranger, "site", ride.pk, {"member": member.pk}),
        (mentor, "site", ride.pk, {}), (member, "site", demo.pk, {}), (member, "intervals", twin.pk, {}),
        (member, "intervals", ride.pk + 1000, {}),
    ):  # fmt: skip
        assert put(who, source, pk, False, **query).status_code == 404, (who.username, source, pk, query)
    assert put(member, "strava", ride.pk, False).status_code == 422
    ride.refresh_from_db()
    assert ride.power_counts and ride.finished_at <= timezone.now()


@pytest.mark.django_db
def test_the_api_shows_an_ftp_and_its_proposal_without_a_ride_that_does_not_count(client):
    member = _member()
    ride = _site(member, 280)
    saving.after_save(ride)
    headers = {"HTTP_AUTHORIZATION": f"Bearer {member.api_token}"}
    shown = client.get(f"{API}/ftp", **headers).json()
    assert [(v["kind"], v["proposed"]) for v in shown["history"]] == [("accepted", False), ("estimate", True)]
    assert shown["waiting"]["watts"] == 280
    assert client.get(f"{API}/threshold-hr", **headers).json()
    ftp.count_power(ride, False)
    gone = client.get(f"{API}/ftp", **headers).json()
    assert [v["kind"] for v in gone["history"]] == ["accepted"] and gone["waiting"] is None
    assert gone["reference"] == shown["reference"] == 240
    assert client.get(f"{API}/threshold-hr", **headers).json() == []
    assert client.post(f"{API}/ftp/{shown['waiting']['id']}/accept", **headers).status_code == 409
