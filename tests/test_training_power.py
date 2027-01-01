"""A ride whose power does not count (issue #813, FR-712-083): marked by the member or their mentor, it leaves the
peaks, the curves, the new records' comparison and the FTP, stays in the volume, and comes back whole."""

import datetime
import itertools
import random
import uuid

import pytest
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import ManagedMember, User
from trainer.models import VirtualRide
from trainer.records import new_records, peak_field, route_bests, summary
from training import dedup, ftp, progress, saving, sync
from training.estimates import CP_SECONDS
from training.models import FtpTestRule, FtpValue, ReadyWorkout, ServiceRide, ThresholdHr, WeightEntry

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
    ridden = {
        "duration_s": 3600, "distance_m": 30000, "power_source": VirtualRide.PowerSource.MEASURED, **_efforts(cp),
        "peak_20m_hr": 160,
    }  # fmt: skip
    return VirtualRide.objects.create(
        user=member, route="center", elevation_gain_m=200, avg_power_w=cp, ridden_on=DAY + datetime.timedelta(days=off),
        finished_at=NOON + datetime.timedelta(days=off, hours=hours), **{**ridden, **fields},
    )  # fmt: skip


def _service(member, cp, off=0, external_id="1", **fields):
    days = datetime.timedelta(days=off)
    read = {
        "started_at": NOON - datetime.timedelta(hours=8) + days, "ridden_on": DAY + days, "elapsed_s": 3600,
        "duration_s": 3600, "distance_m": 40000, "climb_m": 100, "measured_power": True, **_efforts(cp),
    }  # fmt: skip
    return ServiceRide.objects.create(user=member, service="intervals", external_id=external_id, **{**read, **fields})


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


def _estimates(member):
    return FtpValue.objects.filter(user=member, kind=FtpValue.Kind.ESTIMATE)


def _curves(member) -> dict:
    return {(value.day - DAY).days: (value.watts, value.w_prime_j) for value in _estimates(member)}


def _curves_without(member, ride) -> dict:
    """Each day's estimate as one made afresh would come out had the ride no power meter at all."""
    days = [value.day for value in _estimates(member)]
    with transaction.atomic():
        if isinstance(ride, VirtualRide):
            VirtualRide.objects.filter(pk=ride.pk).update(power_source=VirtualRide.PowerSource.ESTIMATED)
        else:
            ServiceRide.objects.filter(pk=ride.pk).update(measured_power=False)
        _estimates(member).delete()
        for day in days:
            ftp.estimate(member, day)
        found = _curves(member)
        transaction.set_rollback(True)
    return found


def _no_curve_is_plausible_any_more(member) -> None:
    """A weight logged since, too heavy for any curve here: what is made anew now is not made at all."""
    WeightEntry.objects.filter(user=member).update(kg="600.0")


@pytest.mark.django_db
def test_a_ride_left_out_hides_the_numbers_its_efforts_are_in_and_no_others_and_all_are_back_as_they_were():
    """Every set of six rides -- two whose curves cross, so that an estimate is made of both, a hard one with no best
    effort, one read from intervals.icu, one not hard, one 105 days on -- gone through one mark at a time, a different
    way each: at each the estimates seen are those that would have come out the same had any one of the rides left out
    had no power meter, the threshold heart rates those of the other rides, and with every ride back all is as it was
    before the first."""
    member = _member()
    long, short = _site(member, 250, **_efforts(250, 30000)), _site(member, 275, off=10, **_efforts(275, 10000))
    hard = _site(member, 262, off=10, hours=3)
    read = _service(member, 281, off=30, pk=hard.pk)  # as numbered as one of the site's own
    rides = [long, short, hard, read, _site(member, 120, off=40), _site(member, 255, off=105)]
    for ride in rides:
        if isinstance(ride, VirtualRide):
            saving.after_save(ride)
        else:
            ftp.estimate(member, ride.ridden_on, fed_by=ride)
    before, whole = _state(member), _curves(member)
    assert before["waits"] and [day for day, _, _ in before["threshold"]] == [rides[i].ridden_on for i in (0, 2, 5)]
    without = [_curves_without(member, ride) for ride in rides]
    hidden_with = [{day for day in whole if found.get(day) != whole[day]} for found in without]
    assert hidden_with == [{0, 10, 30, 40}, {10}, set(), {30, 40, 105}, set(), set()]
    _no_curve_is_plausible_any_more(member)
    everyone, gone = set(range(len(rides))), set()
    order = random.Random(813)  # noqa: S311 -- the same way through them every run
    sets = [set(some) for size in everyone for some in itertools.combinations(sorted(everyone), size + 1)]
    order.shuffle(sets)
    for wanted in [*sets, set()]:
        moves = list(wanted ^ gone)
        order.shuffle(moves)
        for at in moves:
            ftp.count_power(rides[at], at in gone)
            gone ^= {at}
            hidden = set().union(*(hidden_with[i] for i in gone))
            seen = {(v.day - DAY).days: v.watts for v in _shown(member).filter(kind=FtpValue.Kind.ESTIMATE)}
            assert seen == {day: watts for day, (watts, _) in whole.items() if day not in hidden}, sorted(gone)
            thresholds = {v.ride_id for v in ftp.standing(ThresholdHr.objects.filter(user=member))}
            assert thresholds == {rides[i].pk for i in {0, 2, 5} - gone}, sorted(gone)
    assert len(sets) == 63 and not gone
    assert _state(member) == before


def _in_sight(member) -> dict:
    """Every estimate, test's result and threshold heart rate that is seen, by its kind and its days from ``DAY``."""
    values = [(v.kind, v.day, v.watts) for v in _shown(member).exclude(kind=FtpValue.Kind.ACCEPTED)]
    values += [("threshold", v["day"], v["bpm"]) for v in progress.series(member)["threshold_hr"]]
    return {(kind, (day - DAY).days): of for kind, day, of in values}


@pytest.mark.django_db
@pytest.mark.parametrize(("own", "copied"), [(420, None), (420, 150), (420, 260), (420, 421), (150, 421)])
def test_no_number_of_a_ride_left_out_is_seen_whatever_is_marked_returned_and_deleted_in_whatever_order(own, copied):
    """The site's own ride, an FTP test, its copy from intervals.icu -- read first, on the day before by its own clock,
    without a meter or with a power of its own, hard or not -- and a good ride: an estimate tells its ride by its watts.
    Walked at random through marks, returns and deletions, of one ride or of all left out at once, as the admin's list
    deletes them. Seen is every number but those of a ride left out, or left out when it was deleted; the copy of a ride
    deleted stands for it from then on. So a deletion changes nothing that is seen."""
    member, day_before = _member(), DAY - datetime.timedelta(days=1)
    copy = _service(member, copied or 1, measured_power=copied is not None, ridden_on=day_before)
    dedup.service_ride_read(copy)
    ftp.estimate(member, day_before, fed_by=copy)
    rides = {"copy": copy, "own": _site(member, own, hours=-7), "good": _site(member, 270, off=10)}
    saving.after_save(rides["own"])
    saving.after_save(rides["good"])
    ftp.test_ridden(member, rides["own"], FtpTestRule.TWENTY)
    ftp.estimate(member, DAY + datetime.timedelta(days=20))
    whole, named = _in_sight(member), {own: "own", copied: "copy", 270: "good"}
    made_of = {
        (kind, day): named[of] if kind == "estimate" else "good" if day == 10 else "own"
        for (kind, day), of in whole.items()
    }
    assert ("estimate", 20) in whole and ("test", 0) in whole and ("threshold", 10) in whole
    assert ("copy" in made_of.values()) == (copied in (260, 421))
    _no_curve_is_plausible_any_more(member)

    way = random.Random(813)  # noqa: S311 -- the same walks every run
    for _ in range(60):
        with transaction.atomic():
            there, left_out, steps = {"own", "good"}, set(), []
            for _ in range(8):
                sites = sorted(there - {"copy"})
                together = [name for name in sites if name in left_out]
                gone = way.choice([[], [], [], [], together, *([name] for name in sites)])
                if gone:
                    VirtualRide.objects.filter(pk__in=[rides[name].pk for name in gone]).delete()
                    there = there - {*gone} | ({"copy"} if "own" in gone else set())
                else:
                    turned = way.choice(sorted(there))
                    ftp.count_power(rides[turned], turned in left_out)
                    left_out ^= {"own", "copy"} if turned == "own" else {turned}
                steps.append(f"{'+'.join(gone)} deleted" if gone else f"{turned} turned")
                hiding = left_out | ({"own"} if "own" not in there and "copy" in left_out else set())
                assert _in_sight(member) == {n: of for n, of in whole.items() if made_of[n] not in hiding}, steps
            transaction.set_rollback(True)


@pytest.mark.django_db
def test_an_estimate_made_before_it_kept_its_rides_is_given_them_by_its_number():
    """A member's history mostly comes from intervals.icu after their first estimates: a ride read later is none of
    theirs. One whose number neither the site's own rides nor all of them come to may be of any hard one of its days."""
    member = _member()
    own = _site(member, 280)
    saving.after_save(own)  # day 0: of the site's own
    read, weak = _service(member, 300, off=-5), _service(member, 120, off=-3, external_id="2")
    ftp.estimate(member, DAY + datetime.timedelta(days=5))  # of all
    ftp.estimate(member, DAY + datetime.timedelta(days=10))  # of all but one of these, which is read after it
    late = _service(member, 310, off=8, external_id="3")
    FtpValue.objects.filter(user=member).update(made_of=[])
    whole = {day: watts for (kind, day), watts in _in_sight(member).items() if kind == "estimate"}
    assert whole == {0: 280, 5: 300, 10: 300}
    for ride, hidden in ((weak, set()), (read, {5, 10}), (own, {0, 10}), (late, {10})):
        ftp.count_power(ride, False)
        assert {day for kind, day in _in_sight(member) if kind == "estimate"} == {0, 5, 10} - hidden, ride
        ftp.count_power(ride, True)
        assert {day for kind, day in _in_sight(member) if kind == "estimate"} == {0, 5, 10}


@pytest.mark.django_db
def test_an_estimate_is_given_its_rides_by_the_ftp_of_its_time_not_by_one_accepted_since():
    member = _member()
    ride = _site(member, 250)
    saving.after_save(ride)
    FtpValue.objects.filter(user=member, kind=FtpValue.Kind.ESTIMATE).update(at=NOON, made_of=[], watts=249)
    later = datetime.timedelta(days=30)  # an FTP against which the ride is no hard one
    FtpValue.objects.create(user=member, day=DAY + later, at=NOON + later, watts=400, kind=FtpValue.Kind.ACCEPTED)
    ftp.count_power(ride, False)
    assert [value.kind for value in _shown(member)] == [FtpValue.Kind.ACCEPTED] * 2


@pytest.mark.django_db
def test_a_long_history_s_estimates_are_given_their_rides_by_no_more_queries_than_a_short_one_s():
    """A thousand days of them, read from a service, took five thousand queries, twelve seconds, at the first ride whose
    power a member took out of count (review)."""
    asked = []
    for name, days in (("short", 2), ("long", 20)):
        member = _member(name)
        _site(member, 262)
        easy = _site(member, 100)
        for off in range(days):
            ftp.estimate(member, DAY + datetime.timedelta(days=off))
        _estimates(member).update(made_of=[])
        with CaptureQueriesContext(connection) as queries:
            ftp.count_power(easy, False)
        assert _estimates(member).exclude(made_of=[]).count() == days
        asked.append(len(queries))
    assert asked[0] == asked[1]


@pytest.mark.django_db
def test_an_estimate_made_after_a_service_s_ride_is_left_out_is_made_without_it():
    member = _member()
    _site(member, 262)
    read = _service(member, 320, off=1)
    day = DAY + datetime.timedelta(days=2)
    assert ftp.estimate(member, day).watts == 320
    ftp.count_power(read, False)
    assert ftp.estimate(member, day).watts == 262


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
def test_a_proposal_made_anew_without_the_ride_waits_only_where_it_moves_the_ftp():
    member = _member()
    saving.after_save(_site(member, 241))  # at the FTP in use, 240
    broken = _site(member, 280, hours=1)
    saving.after_save(broken)
    assert ftp.waiting(member).watts == 280
    ftp.count_power(broken, False)
    value = ftp.estimate(member, DAY)  # Training opened that day
    assert value.watts == 241 and value in list(_shown(member)) and ftp.waiting(member) is None


@pytest.mark.django_db
def test_a_number_made_anew_without_the_ride_is_seen_again_and_is_none_of_the_ride_s():
    member = _member()
    broken = _site(member, 280)
    saving.after_save(broken)
    ftp.count_power(broken, False)
    assert not _in_sight(member)
    assert ftp.estimate(member, DAY) is None  # Training opened again: nothing to make one of
    other = _site(member, 265, hours=1, peak_20m_hr=150)
    value = ftp.estimate(member, DAY)
    assert value.watts == 265 and value.ride is None and value in list(_shown(member))
    ftp.threshold_from(other)
    seen = _in_sight(member)
    assert seen == {("estimate", 0): 265, ("threshold", 0): 142}
    ftp.count_power(broken, True)
    assert _in_sight(member) == seen
    ftp.count_power(other, False)
    assert not _in_sight(member)


@pytest.mark.django_db
def test_a_day_s_threshold_of_a_later_ride_does_not_go_with_the_copy_of_the_one_before():
    member = _member()
    first, copy = _came(member, "site"), _came(member, "service")
    first.delete()  # its copy stands for it in the day's numbers
    saving.after_save(_site(member, 280, peak_20m_hr=150))
    assert _in_sight(member) == {("estimate", 0): 400, ("threshold", 0): 142}
    ftp.count_power(copy, False)
    assert _in_sight(member) == {("threshold", 0): 142}


def _came(member, kind, number=0):
    """A copy of one ride arrived, sent by the site's own page or read from intervals.icu: each a twelfth longer than
    the last, so one ride with it, and by its length no more with the one before that."""
    length = 3600 * (13 / 12) ** number
    if kind == "site":
        ride = _site(member, 400, hours=length / 3600 - 8, duration_s=length)
        saving.after_save(ride)
    else:
        ride = _service(member, 400, external_id=str(number), elapsed_s=round(length))
        dedup.service_ride_read(ride)
    ride.refresh_from_db()
    return ride


@pytest.mark.django_db
@pytest.mark.parametrize("before", [True, False])
@pytest.mark.parametrize(
    "kinds",
    [
        ("site", "service"),
        ("service", "site"),
        ("service", "service"),
        ("service", "service", "service"),
        ("service", "service", "service", "site"),
    ],
)
def test_one_ride_has_one_mark_whichever_copy_of_it_came_first_and_whichever_is_left(kinds, before):
    """Marked before its other copies came or after: they carry the mark together and lose it together, the FTP numbers
    of each with it, however they hang on one another; and the site's own deleted, the one read from intervals.icu, on
    its own again, is judged as they were."""
    member, copies = _member(), []
    for number, kind in enumerate(kinds):
        copies.append(_came(member, kind, number))
        ftp.test_ridden(member, copies[number], FtpTestRule.TWENTY)
        if before and not number:
            ftp.count_power(copies[0], False)

    def marks():
        for ride in copies:
            ride.refresh_from_db()
        return {ride.power_counts for ride in copies}

    def seen():
        return len(_shown(member).filter(kind=FtpValue.Kind.TEST))

    assert marks() == {not before} and seen() == (0 if before else len(kinds))
    (kept,) = [r for r in copies if isinstance(r, VirtualRide) or not (r.duplicate_of_id or r.duplicate_of_ride_id)]
    if not before:
        ftp.count_power(kept, False)
    assert marks() == {False} and not seen() and not progress.records(member)["peaks"]
    ftp.count_power(kept, True)
    assert marks() == {True} and seen() == len(kinds) and progress.records(member)["peaks"]
    ftp.count_power(kept, False)
    if "site" in kinds:
        copies.remove(kept)
        kept.delete()
        assert marks() == {False} and not seen() and not progress.records(member)["peaks"]
        (left,) = [ride for ride in copies if not (ride.duplicate_of_id or ride.duplicate_of_ride_id)]
        ftp.count_power(left, True)
        assert marks() == {True} and seen() == len(copies) and progress.records(member)["peaks"]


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
    result = ftp.test_ridden(member, longer, FtpTestRule.TWENTY)
    assert ftp.waiting(member) == waits and result not in _shown(member)
    ftp.count_power(longer, True)
    assert ftp.waiting(member) == waits and result in _shown(member)


@pytest.mark.django_db
def test_a_ride_left_out_before_the_site_s_own_copy_came_is_told_no_records_and_no_test_of_its_power(client):
    """Sent late, from an app that had no connection; its head unit's copy was read and left out before. The same answer
    to one sent again."""
    member, now = _member(), timezone.now()
    _site(member, 250, off=(now.date() - DAY).days - 3)
    ridden = {"started_at": now - datetime.timedelta(seconds=1500), "elapsed_s": 1500, "duration_s": 1500}
    read = _service(member, 400, ridden_on=now.date(), **ridden)
    ftp.count_power(read, False)
    test = ReadyWorkout.objects.create(
        group="ftp_test", name="Twenty", test_rule=FtpTestRule.TWENTY, steps=[{"kind": "power", "min": 20, "w": 250}]
    )
    ride = {"route": "center", "duration_s": 1500, "distance_m": 10600, "power_source": "measured", **_efforts(400)}
    for status in (201, 200):
        saved = client.post(
            "/api/v1/virtual-ride/rides",
            {**ride, "ready_id": test.pk, "client_id": "sent-late-and-again"},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {member.api_token}",
        )
        read.refresh_from_db()
        assert saved.status_code == status and read.duplicate_of_ride, saved.content
        assert not [record for record in saved.json()["records"] if record.startswith("peak_")]
        assert saved.json()["ftp_test"] is None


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
