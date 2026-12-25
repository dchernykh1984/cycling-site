"""Groups' starts read from a start gate (issue #447, research R7, FR-020, FR-021): the first crossing of the first
burst of the group's riders, written in the online judge's group times."""

import datetime
import uuid

from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from api.tests import ApiTestMixin, _competition, _registration, _user
from protocols.models import ONLINE_JUDGE_DEVICE, GroupTimesUpload
from registrations.models import RegistrationCategory
from tracking import streams
from tracking.forms import TrackingSettingsForm, settings_of
from tracking.models import (
    GROUP_STARTS_POINT,
    Crossing,
    EventTracking,
    Gate,
    GateKind,
    StreamChange,
    Track,
    TrackSource,
)
from tracking.starts import burst_start

T0 = datetime.datetime(2027, 7, 1, 8, 0, tzinfo=datetime.UTC)


def _at(seconds):
    return T0 + datetime.timedelta(seconds=seconds)


def test_a_burst_is_the_first_stretch_holding_enough_of_the_group_each_rider_once():
    # rider 1 warms up through the gate twice; riders 1-3 of 4 then pass within a minute
    passes = [(_at(0), 1), (_at(200), 1), (_at(600), 1), (_at(610), 2), (_at(640), 3), (_at(900), 4)]
    assert burst_start(passes, riders=4, window_s=60, percent=50) == _at(600)
    assert burst_start(passes[:3], riders=4, window_s=60, percent=50) is None  # one rider alone is no burst


class GroupStartsTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.author = _user("org", role=User.Role.ORGANIZER)
        self.comp = _competition(submitted_by=self.author, date_start=timezone.localdate())
        self.tracking = EventTracking.objects.create(competition=self.comp, enabled=True)
        self.gate = Gate.objects.create(
            tracking=self.tracking,
            kind=GateKind.CIRCLE,
            lat=43,
            lon=76,
            radius_m=30,
            is_start=True,
            starts_groups=True,
            burst_s=60,
            burst_percent=50,
        )
        # noon of the event's day, so a crossing a few seconds on never falls on the next day
        self.noon = timezone.now().astimezone(self.comp.timezone).replace(hour=12, minute=0, second=0, microsecond=0)

    def _rider(self, name, category, *passes, gate=None):
        entry = _registration(self.comp, user=_user(name), category=category)
        track = Track.objects.create(tracking=self.tracking, registration=entry, user=entry.user)
        source = TrackSource.objects.create(track=track, source=name[:12])
        for seconds in passes:
            Crossing.objects.create(
                track=track,
                source=source,
                gate=gate or self.gate,
                forward=False,  # out of the start's circle
                at=self.noon + datetime.timedelta(seconds=seconds),
                counted=True,
            )

    def _lines(self):
        StreamChange.objects.update_or_create(
            tracking=self.tracking, point=GROUP_STARTS_POINT, defaults={"asked_at": timezone.now()}
        )
        streams.write_marked(self.tracking)
        return GroupTimesUpload.objects.get(competition=self.comp, device_id=ONLINE_JUDGE_DEVICE).items

    def test_each_category_gets_its_start_in_time_order(self):
        men = RegistrationCategory.objects.create(competition=self.comp, name="Men")
        women = RegistrationCategory.objects.create(competition=self.comp, name="Women #1")
        self._rider("a", men, 300)
        self._rider("b", men, 310)
        self._rider("c", women, 100)
        self._rider("d", women, 900)
        lines = self._lines()
        self.assertEqual([line.split("#")[0] for line in lines], ["Women 1", "Men"])
        self.assertEqual(GroupTimesUpload.objects.get(device_id=ONLINE_JUDGE_DEVICE).priority, 90)

    def _stages(self, first=-1, last=0):
        """Every day a stage, of an event from ``first`` to ``last`` days off the crossings' day in its zone."""
        EventTracking.objects.filter(pk=self.tracking.pk).update(stages_by_day=True)
        day = self.noon.date()
        type(self.comp).objects.filter(pk=self.comp.pk).update(
            date_start=day + datetime.timedelta(days=first), date_end=day + datetime.timedelta(days=last)
        )
        self.tracking.refresh_from_db()

    def test_a_race_of_days_writes_each_group_once_with_the_latest_days_start(self):
        # the generator takes a group's first line and reads a group named twice as a slip
        self._stages()
        self._rider("a", None, -86400, 0)
        self._rider("b", None, -86390, 15)
        lines = self._lines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0], f"1#{streams.clock(self.noon, self.comp.timezone)}#")

    def test_a_new_stage_leaves_the_finishes_of_the_day_before_as_they_were(self):
        # that day's start is told no more: worked out again, a finish had no group's start to be counted from
        self._stages()
        self._rider("a", None, -86400)
        self._lines()
        Track.objects.update(finish_asked_at=None, shown_from=self.noon - datetime.timedelta(days=1))
        self._rider("b", None, 0)
        Track.objects.filter(shown_from=None).update(shown_from=self.noon)
        self.assertEqual(self._lines(), [f"1#{streams.clock(self.noon, self.comp.timezone)}#"])
        asked = Track.objects.filter(finish_asked_at__isnull=False).values_list("user__username", flat=True)
        self.assertEqual(list(asked), ["b"])

    def _second_start_gate(self):
        return Gate.objects.create(
            tracking=self.tracking,
            kind=GateKind.CIRCLE,
            lat=44,
            lon=77,
            radius_m=30,
            is_start=True,
            starts_groups=True,
            burst_s=60,
            burst_percent=50,
        )

    def test_one_race_keeps_its_groups_first_start_through_the_next_morning(self):
        # an event of days is one race unless every day is a stage: its riders setting off together the next morning,
        # after a night's stop, start nothing (the maintainer, 2026-12-19)
        self._rider("a", None, -82800, 0)
        self._rider("b", None, -82790, 15)
        start = self.noon - datetime.timedelta(seconds=82800)
        self.assertEqual(self._lines(), [f"1#{streams.clock(start, self.comp.timezone)}#"])

    def test_a_race_of_days_takes_no_start_from_a_margins_day(self):
        # the event's last stage today: a rider's phone still recording passes the start gate tomorrow, inside the
        # margin -- the group's start stays today's (review)
        self._stages(first=0, last=0)
        self._rider("a", None, 0)
        self._rider("b", None, 10, 86400 + 600)
        self.assertEqual(self._lines(), [f"1#{streams.clock(self.noon, self.comp.timezone)}#"])

    def test_the_event_s_days_changed_write_a_race_of_days_starts_anew(self):
        # the last day struck off after the race: its start is a margin's now, though no crossing moved (review)
        self._stages()
        self._rider("a", None, -86400)
        self._rider("b", None, 0)
        self.assertEqual(self._lines(), [f"1#{streams.clock(self.noon, self.comp.timezone)}#"])
        with self.captureOnCommitCallbacks(execute=True):
            self.comp.refresh_from_db()
            self.comp.date_end = self.comp.date_start
            self.comp.save()
        streams.write_marked(EventTracking.objects.get(pk=self.tracking.pk))  # as the thread reads it, its days new
        yesterday = self.noon - datetime.timedelta(seconds=86400)
        items = GroupTimesUpload.objects.get(competition=self.comp, device_id=ONLINE_JUDGE_DEVICE).items
        self.assertEqual(items, [f"1#{streams.clock(yesterday, self.comp.timezone)}#"])

    def test_switching_every_day_a_stage_writes_the_groups_starts_anew(self):
        # a start a day or the race's one: the switch moves no crossing, so the recount left the other way's start in
        # the stream (review)
        self._rider("a", None, -86400)
        self._rider("b", None, 0)
        yesterday = self.noon - datetime.timedelta(seconds=86400)
        self.assertEqual(self._lines(), [f"1#{streams.clock(yesterday, self.comp.timezone)}#"])  # one race: its first
        self._stages()  # the event's days yesterday and today, the setting still off on the form's instance
        EventTracking.objects.filter(pk=self.tracking.pk).update(stages_by_day=False)
        self.tracking.refresh_from_db()
        form = TrackingSettingsForm(settings_of(self.tracking) | {"stages_by_day": True}, instance=self.tracking)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        streams.write_marked(self.tracking)
        items = GroupTimesUpload.objects.get(competition=self.comp, device_id=ONLINE_JUDGE_DEVICE).items
        self.assertEqual(items, [f"1#{streams.clock(self.noon, self.comp.timezone)}#"])  # stages: the latest day's

    def test_a_stage_started_at_another_gate_gives_its_group_one_line_the_latest_days(self):
        # day one's burst at the first gate, day two's at the second (review)
        self._stages()
        second = self._second_start_gate()
        self._rider("a", None, -86400)
        self._rider("b", None, 0, gate=second)
        self.assertEqual(self._lines(), [f"1#{streams.clock(self.noon, self.comp.timezone)}#"])

    def test_two_start_gates_of_one_day_give_their_group_the_earlier_start(self):
        second = self._second_start_gate()
        self._rider("a", None, 0, gate=second)
        self._rider("b", None, -60)
        start = self.noon - datetime.timedelta(seconds=60)
        self.assertEqual(self._lines(), [f"1#{streams.clock(start, self.comp.timezone)}#"])

    def test_an_event_without_categories_has_one_group(self):
        self._rider("a", None, 100)
        self._rider("b", None, 120)
        self.assertEqual([line.split("#")[0] for line in self._lines()], ["1"])

    def test_a_category_renamed_marks_the_starts(self):
        men = RegistrationCategory.objects.create(competition=self.comp, name="Men")
        self._rider("a", men, 100)
        self._lines()
        with self.captureOnCommitCallbacks(execute=True):
            men.name = "Elite"
            men.save()
        self.assertTrue(StreamChange.objects.filter(point=GROUP_STARTS_POINT).exists())
        streams.write_marked(self.tracking)
        line = GroupTimesUpload.objects.get(device_id=ONLINE_JUDGE_DEVICE).items[0]
        self.assertTrue(line.startswith("Elite#"))

    def test_a_start_gates_burst_changed_marks_the_starts(self):
        self.author.api_token = uuid.uuid4()
        self.author.save(update_fields=["api_token"])
        url = f"/api/v1/competitions/{self.comp.pk}/tracking/gates/{self.gate.pk}"
        self.assertEqual(self.patch(url, {"burst_percent": 80}, user=self.author).status_code, 200)
        self.assertTrue(StreamChange.objects.filter(point=GROUP_STARTS_POINT).exists())
