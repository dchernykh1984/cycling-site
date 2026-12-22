"""The virtual ride and Training (FR-712-030..036, FR-712-062): what the ride reads, a ride saved with its workout and
its sums, twins kept once, the ride's own plan moved into "My plan"."""

import datetime
import json
import uuid

from django.conf import settings
from django.test import Client, TestCase
from django.utils import timezone, translation
from django.utils.translation import gettext

from accounts.models import User
from tests.test_virtual_ride_api import _ride
from trainer.models import IntervalsUpload, TrainerSettings, VirtualRide
from training import dedup, own_plan
from training.models import FtpValue, OwnPlanMoved, ReadyWorkout, ServiceRide, WeightEntry, Workout

RIDE = "/api/v1/virtual-ride"
STEADY = [{"kind": "power", "min": 30, "pct": 80, "role": "interval", "name": "Steady"}]


def _user(name):
    return User.objects.create_user(
        username=name, email=f"{name}@example.com", password="pw", api_token=uuid.uuid4(), role=User.Role.PARTICIPANT
    )


def _track(seconds, power=200, pulse=150):
    """A point a second: [t, lat, lon, ele, distance, speed, power, cadence, pulse]."""
    return [[t, 43.24, 76.93, 830.0, t * 8.0, 8.0, power, 88, pulse] for t in range(seconds)]


class RideReadsTests(TestCase):
    def setUp(self):
        self.member = _user("member")
        self.client = Client(HTTP_AUTHORIZATION=f"Bearer {self.member.api_token}")
        today = timezone.localdate()
        for days in (-2, -1, 0, 8, 9):
            Workout.objects.create(owner=self.member, name=f"day {days}", date=today + datetime.timedelta(days=days),
                                   steps=STEADY)  # fmt: skip
        Workout.objects.create(owner=self.member, name="undated", steps=STEADY)

    def test_the_ride_lists_yesterday_to_eight_days_ahead_and_the_undated_in_watts_of_the_member_s_ftp(self):
        assert [w["name"] for w in self.client.get(f"{RIDE}/training/workouts").json()] == [
            "day -1", "day 0", "day 8", "undated",
        ]  # fmt: skip
        greyed = self.client.get(f"{RIDE}/training/workouts").json()[0]
        assert greyed["needs_ftp"] is True and greyed["steps"] == []  # a share and no FTP: take a test first
        assert greyed["duration_s"] == 30 * 60 and greyed["untimed"] is False  # its length listed all the same
        FtpValue.objects.create(user=self.member, day=timezone.localdate(), watts=250, kind="accepted")
        ridden = self.client.get(f"{RIDE}/training/workouts").json()[0]
        assert ridden["ftp_w"] == 250 and ridden["steps"][0]["w"] == 200 and ridden["steps"][0]["name"] == "Steady"
        assert self.client.get(f"{RIDE}/training/ftp").json() == {"ftp_w": 250}

    def test_a_guest_reads_the_ready_workouts_and_those_by_ftp_come_greyed(self):
        ReadyWorkout.objects.create(group="base", name="Sweet spot", steps=STEADY)
        ReadyWorkout.objects.create(group="ftp_test", name="Ramp", steps=[{"kind": "power", "min": 1, "w": 100}])
        read = {r["name"]["en"]: r for r in Client().get(f"{RIDE}/training/ready").json()}
        assert read["Sweet spot"]["needs_ftp"] is True and read["Ramp"]["steps"][0]["w"] == 100
        assert Client().get(f"{RIDE}/training/workouts").status_code == 401  # a member's own


class RideSavedTests(TestCase):
    def setUp(self):
        self.member = _user("member")
        self.client = Client(HTTP_AUTHORIZATION=f"Bearer {self.member.api_token}")

    def save(self, **fields):
        answer = self.client.post(f"{RIDE}/rides", json.dumps(_ride(**fields)), content_type="application/json")
        assert answer.status_code == 201, answer.content
        return answer.json(), VirtualRide.objects.get(pk=answer.json()["ride"]["id"])

    def test_a_ride_keeps_its_workout_and_drops_one_not_the_member_s_or_gone(self):
        mine = Workout.objects.create(owner=self.member, name="Mine", steps=STEADY, date=timezone.localdate())
        theirs = Workout.objects.create(owner=_user("other"), name="Theirs", steps=STEADY)
        ready = ReadyWorkout.objects.create(group="base", name="Ready", steps=STEADY)
        assert self.save(workout_id=mine.pk)[1].workout == mine
        assert self.save(workout_id=theirs.pk)[1].workout is None
        assert self.save(workout_id=10**9)[1].workout is None
        assert self.save(ready_id=ready.pk)[1].ready_workout == ready

    def test_a_ride_keeps_its_start_its_rider_s_day_its_work_and_its_best_twenty_minutes_heart_rate(self):
        finished = timezone.now().replace(microsecond=0)
        track = _track(1300, power=200, pulse=150)
        _answer, ride = self.save(track=track, duration_s=1300, finished_at=finished.isoformat(),
                                  ridden_on=str(finished.date()))  # fmt: skip
        assert ride.started_at == finished - datetime.timedelta(seconds=1299)
        assert ride.ridden_on == finished.date() and ride.work_kj == 260.0 and ride.peak_20m_hr == 150
        _answer, far = self.save(ridden_on="2001-01-01")
        assert far.ridden_on is None  # not within a day of its start: the page's day not trusted

    def test_an_ftp_test_ridden_on_measured_power_proposes_and_on_estimated_power_says_why_not(self):
        ramp = ReadyWorkout.objects.create(group="ftp_test", name="Ramp", test_rule="ramp_1m_75",
                                           steps=[{"kind": "power", "min": 1, "w": 100}])  # fmt: skip
        answer, _ride_saved = self.save(ready_id=ramp.pk, peak_1m_w=380)
        assert answer["ftp_test"] == {"watts": 285, "proposed": True, "why": None}
        answer, _ride_saved = self.save(ready_id=ramp.pk, peak_1m_w=380, power_source="estimated")
        assert answer["ftp_test"] == {"watts": None, "proposed": False, "why": "estimated"}
        assert self.save()[0]["ftp_test"] is None  # no test ridden


class TwinsTests(TestCase):
    def setUp(self):
        self.member = _user("member")
        self.finish = timezone.now().replace(microsecond=0)

    def _site(self):
        return VirtualRide.objects.create(
            user=self.member, route="center", duration_s=3600, distance_m=30000, finished_at=self.finish,
            started_at=self.finish - datetime.timedelta(seconds=3600), power_source="measured",
        )  # fmt: skip

    def _outdoor(self, external_id, minutes_late=2, seconds=3500, measured=False):
        started = self.finish - datetime.timedelta(seconds=3600 - minutes_late * 60)
        return ServiceRide.objects.create(
            user=self.member, service="intervals", external_id=external_id, started_at=started,
            ridden_on=started.date(), elapsed_s=seconds, duration_s=seconds, measured_power=measured,
        )  # fmt: skip

    def test_a_head_unit_s_record_read_first_is_marked_when_the_site_s_ride_is_saved(self):
        twin, other = self._outdoor("1"), self._outdoor("2", minutes_late=30)
        site = self._site()
        assert dedup.site_ride_saved(site) == 1
        twin.refresh_from_db(), other.refresh_from_db()
        assert twin.duplicate_of_ride == site and other.duplicate_of_ride is None

    def test_a_demo_ride_is_no_one_s_twin_whichever_comes_first(self):
        # (review) a demo ride saved after a head unit's record marked it its twin, and the record counted nowhere
        record = self._outdoor("5")
        demo = self._site()
        demo.power_source = VirtualRide.PowerSource.DEMO
        demo.save(update_fields=["power_source"])
        assert dedup.site_ride_saved(demo) == 0
        record.refresh_from_db()
        assert record.duplicate_of_ride is None

    def test_a_record_read_later_is_marked_as_the_site_s_twin_or_its_own_upload(self):
        site = self._site()
        late = self._outdoor("3")
        dedup.service_ride_read(late)
        assert late.duplicate_of_ride == site
        IntervalsUpload.objects.create(ride=site, status="sent", activity_id="i42")
        uploaded = self._outdoor("i42", minutes_late=40)  # its own upload, whatever its times
        dedup.service_ride_read(uploaded)
        assert uploaded.duplicate_of_ride == site

    def test_of_two_records_from_services_the_one_with_measured_power_is_kept(self):
        plain = self._outdoor("a", minutes_late=200)
        dedup.service_ride_read(plain)
        powered = self._outdoor("b", minutes_late=201, measured=True)
        dedup.service_ride_read(powered)
        plain.refresh_from_db()
        assert plain.duplicate_of == powered and powered.duplicate_of is None


class OwnPlanTests(TestCase):
    def setUp(self):
        self.member = _user("member")

    def keep(self, steps):
        TrainerSettings.objects.create(user=self.member, data={"plan": {"front": "50-34", "steps": steps}})

    def test_a_kept_plan_becomes_my_plan_once_its_values_held_to_the_editor_s_bounds(self):
        self.keep([{"f": 1, "r": 3, "cad": 200, "min": 5}, {"f": 2, "r": 1, "cad": 90, "min": 2}, "junk"])
        made = own_plan.convert(self.member)
        assert made.source == Workout.Source.OWN_PLAN and made.steps[0] == {"kind": "gear", "f": 1, "r": 3, "cad": 140,
                                                                            "min": 5}  # fmt: skip
        with translation.override(settings.LANGUAGE_CODE):  # the member named no language: the site's
            said = [
                gettext("Moved from the virtual ride's own plan."),
                gettext("Values held to the editor's bounds: %(n)s.") % {"n": 1},
                gettext("Steps left out (unreadable, or past the limits): %(n)s.") % {"n": 1},
            ]
        assert made.description == " ".join(said)
        made.delete()
        assert own_plan.convert(self.member) is None and not Workout.objects.exists()  # deleted stays deleted

    def test_the_page_s_example_is_not_moved_and_an_unreadable_plan_is_said(self):
        self.keep(own_plan.EXAMPLE)
        assert own_plan.convert(self.member) is None and OwnPlanMoved.objects.get(user=self.member).unreadable is False
        other = _user("other")
        TrainerSettings.objects.create(user=other, data={"plan": {"steps": [{"f": "x"}]}})
        assert own_plan.convert(other) is None and OwnPlanMoved.objects.get(user=other).unreadable is True


class RideWeightTests(TestCase):
    """The ride's settings and Training's weight log (FR-712-050)."""

    def setUp(self):
        self.member = _user("member")
        self.client = Client(HTTP_AUTHORIZATION=f"Bearer {self.member.api_token}")

    def put(self, settings, base, day=None, adopted_kg=None):
        body = {"settings": settings, "base": base, "adopted_kg": adopted_kg, **({"day": day} if day else {})}
        return self.client.put(f"{RIDE}/settings", json.dumps(body), content_type="application/json").json()

    def test_a_first_push_takes_the_logged_weight_and_a_later_change_is_logged(self):
        WeightEntry.objects.create(user=self.member, day=datetime.date(2026, 12, 20), kg="68.5", where="training")
        assert self.client.get(f"{RIDE}/settings").json()["weight_kg"] == 68.5
        first = self.put({"mass": 75, "bike": "road"}, 0)
        assert first["accepted"] is False and first["settings"] == {"mass": 68.5, "bike": "road"}
        assert WeightEntry.objects.count() == 1  # taking the log's weight logs nothing
        later = self.put({"mass": 69.2, "bike": "road"}, first["saved_at"], day="2026-12-22")
        assert later["accepted"] is True
        logged = WeightEntry.objects.get(day=datetime.date(2026, 12, 22))
        assert float(logged.kg) == 69.2 and logged.where == WeightEntry.Where.RIDE

    def test_a_page_riding_with_the_logged_weight_keeps_and_logs_its_first_change_of_it(self):
        WeightEntry.objects.create(user=self.member, day=datetime.date(2026, 12, 20), kg="70", where="training")
        first = self.put({"mass": 68, "bike": "road"}, 0, day="2026-12-22", adopted_kg=70)
        assert first["accepted"] is True and first["settings"] == {"mass": 68, "bike": "road"}
        logged = WeightEntry.objects.get(day=datetime.date(2026, 12, 22))
        assert float(logged.kg) == 68 and logged.where == WeightEntry.Where.RIDE

    def test_a_page_riding_with_the_logged_weight_logs_nothing_while_it_is_unchanged(self):
        WeightEntry.objects.create(user=self.member, day=datetime.date(2026, 12, 20), kg="70", where="training")
        assert self.put({"mass": 70, "bike": "gravel"}, 0, day="2026-12-22", adopted_kg=70)["accepted"] is True
        assert WeightEntry.objects.count() == 1

    def test_a_weight_typed_on_training_since_the_page_took_one_is_not_put_back(self):
        # (review) the page took 70, 72 was typed on Training later: the page's unchanged 70 was logged over it
        WeightEntry.objects.create(user=self.member, day=datetime.date(2026, 12, 20), kg="70", where="training")
        WeightEntry.objects.create(user=self.member, day=datetime.date(2026, 12, 22), kg="72", where="training")
        first = self.put({"mass": 70, "bike": "road"}, 0, day="2026-12-22", adopted_kg=70)
        assert first["accepted"] is False and first["settings"]["mass"] == 72  # the page takes the newer one
        assert float(WeightEntry.objects.get(day=datetime.date(2026, 12, 22)).kg) == 72

    def test_a_first_push_with_nothing_logged_logs_nothing_of_the_page_s_default(self):
        assert self.put({"mass": 75}, 0)["accepted"] is True
        assert not WeightEntry.objects.exists()
