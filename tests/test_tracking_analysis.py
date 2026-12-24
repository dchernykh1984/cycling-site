"""What the thread works out of a track for the maps (issue #447, research R10, R14): stays, the window, the rider's
start and finish, and the set-backs."""

import datetime
import zoneinfo
from unittest import mock

import pytest
from django.utils import timezone

from event_photos.bindings import parse_line, shift_seconds
from event_photos.models import IssuedBib
from protocols.models import GroupTimesUpload, StartListUpload
from registrations.models import RegistrationCategory
from tests.test_tracking_crossings import LINE_LAT, LON, OTHER_PHONE, PHONE, TrackedRiderCase, _piece
from tracking import analysis, recount, signals, streams
from tracking.analysis import _line_moment, stays_step
from tracking.crossings import Point
from tracking.models import (
    Crossing,
    EventTracking,
    Gate,
    GateKind,
    GroupStart,
    Piece,
    PieceState,
    SourceKind,
    Track,
    TrackSource,
)
from tracking.pieces import FLAG_AFTER_BREAK


def _still(seconds, lat=43.0):
    return [Point(1_000_000 + 1000 * s, lat, 76.0, 0) for s in seconds]


def test_a_stay_is_five_minutes_within_100_metres():
    stays, _candidate = stays_step([], None, _still(range(0, 400, 10)))
    assert stays == [[1_000_000, 1_000_000 + 390_000, 43_000_000, 76_000_000]]
    moving = [Point(1_000_000 + 1000 * s, 43.0 + s * 0.0001, 76.0, 0) for s in range(0, 400, 10)]
    assert stays_step([], None, moving)[0] == []


def test_a_stay_is_carried_on_from_where_it_was_left():
    stays, candidate = stays_step([], None, _still(range(0, 200, 10)))
    assert stays == []
    stays, candidate = stays_step(stays, candidate, _still(range(200, 400, 10)))
    assert len(stays) == 1 and stays[0][1] == 1_000_000 + 390_000


def test_a_start_delay_and_laps_as_the_generator_reads_them():
    assert shift_seconds("0 0:01:30.000") == 90
    assert shift_seconds("1:30") == 5400
    assert shift_seconds("0") == 0 and shift_seconds("soon") == 0
    line = parse_line("7#Petrov Ivan#Men#3#1#1990#Team#City##0:00:30#r12#", max_stages=1)[0]
    assert (line.group, line.laps, line.shift_s, line.refs) == ("Men", 3, 30, (12,))
    assert parse_line("7#Petrov#Men#x#1#", max_stages=1)[0].laps == 1


def test_a_group_line_is_wall_time_for_the_sites_devices_and_standard_time_for_others():
    berlin = zoneinfo.ZoneInfo("Europe/Berlin")
    day = (datetime.date(2027, 7, 1) - datetime.date(1970, 1, 1)).days
    wall = _line_moment(f"{day} 10:00:00.000", berlin, wall=True)
    standard = _line_moment(f"{day} 10:00:00.000", berlin, wall=False)
    assert wall == datetime.datetime(2027, 7, 1, 8, 0, tzinfo=datetime.UTC)  # summer: UTC+2
    assert standard == datetime.datetime(2027, 7, 1, 9, 0, tzinfo=datetime.UTC)  # the zone's standard UTC+1


def _after_a_night(rows):
    """A morning's positions: the first after a break, so no step is drawn across the night from the day before."""
    return [(s, lat, flags | FLAG_AFTER_BREAK if index == 0 else flags) for index, (s, lat, flags) in enumerate(rows)]


class AnalysisTest(TrackedRiderCase):
    def setUp(self):
        super().setUp()
        # a start circle 222 m south of the finish line
        self.start = Gate.objects.create(
            tracking=self.tracking,
            kind=GateKind.CIRCLE,
            lat=(LINE_LAT - 2000) / 1e6,
            lon=LON / 1e6,
            radius_m=50,
            is_start=True,
        )

    def _ride(self):
        """From 333 m south of the line into the start circle, north over the finish line, back after its pause --
        all before now, as a phone's satellite fixes are."""
        rows = [
            (-200, LINE_LAT - 3000, 0),
            (-190, LINE_LAT - 2100, 0),
            (-180, LINE_LAT - 1000, 0),
            (-170, LINE_LAT + 500, 0),
            (-100, LINE_LAT + 500, 0),
            (-90, LINE_LAT - 500, 0),
        ]
        self._send(_piece(1, rows))

    def test_the_window_opens_near_the_start_and_closes_at_the_finish(self):
        self._ride()
        recount.run_once()
        track = Track.objects.get()
        self.assertIsNotNone(track.shown_from)
        self.assertIsNotNone(track.finished_at)  # one lap: the first crossing after the start
        self.assertEqual(track.shown_to, track.finished_at)
        self.assertIsNotNone(track.analysed_to)

    def test_riders_waiting_inside_a_start_circle_start_as_they_leave_it(self):
        # the app switched on at the start, inside the circle that is the finish as well: read as ways in alone, the
        # group's start was the return after the first lap (the maintainer, 2026-12-24)
        Gate.objects.exclude(pk=self.start.pk).delete()
        Gate.objects.filter(pk=self.start.pk).update(point=0, starts_groups=True)
        inside, away = LINE_LAT - 2000, LINE_LAT + 3000
        rows = [(-600, inside, 0), (-500, inside, 0), (-490, away, 0), (-200, away, 0), (-190, inside, 0)]
        self._send(_piece(1, rows))
        for _ in range(3):  # the starts written, then the rider's finish by them
            recount.run_once()
        left, entered = Crossing.objects.order_by("at")
        self.assertEqual((left.forward, entered.forward), (False, True))
        self.assertTrue(left.counted and entered.counted)
        self.assertEqual(GroupStart.objects.get().at, left.at)
        self.assertEqual(Track.objects.get().finished_at, entered.at)  # one lap, there and back
        IssuedBib.objects.create(competition=self.comp, registration=Track.objects.get().registration, bib="7")
        self.assertEqual(len(streams.lines(self.tracking, 0)), 1)  # the lap alone: a way out times no point

    def _stages(self):
        EventTracking.objects.filter(pk=self.tracking.pk).update(stages_by_day=True)

    def _through_midnight(self):
        """Into the start circle ten minutes before the event zone's midnight, over the finish line nine minutes
        after it: one race through midnight, as a brevet or a race of 24 hours is ridden."""
        zone = self.comp.timezone
        today = timezone.now().astimezone(zone).date()
        type(self.comp).objects.filter(pk=self.comp.pk).update(
            date_start=today - datetime.timedelta(days=1), date_end=today
        )
        midnight = datetime.datetime.combine(today, datetime.time(), tzinfo=zone)
        # after midnight 555 m off the start on either side of the line, so no day's start comes near
        rows = [
            (-1800, LINE_LAT - 3000, 0),
            (-1790, LINE_LAT - 2100, 0),
            (-720, LINE_LAT - 7000, 0),
            (-600, LINE_LAT + 3000, 0),
        ]
        with mock.patch("django.utils.timezone.now", return_value=midnight + datetime.timedelta(minutes=20)):
            self._send(_piece(1, rows))
            recount.run_once()
        return Track.objects.get(), midnight

    def test_one_race_runs_its_window_and_its_finish_on_through_midnight(self):
        # an event of days is one race unless every day is a stage (the maintainer, 2026-12-19)
        track, midnight = self._through_midnight()
        self.assertLess(track.shown_from, midnight)
        self.assertGreater(track.finished_at, midnight)
        self.assertEqual(track.shown_to, track.finished_at)

    def test_a_race_of_days_closes_a_days_window_at_its_midnight(self):
        self._stages()
        track, midnight = self._through_midnight()
        self.assertLess(track.shown_from, midnight)
        self.assertIsNone(track.finished_at)  # the line crossed after midnight finishes no stage of the day before
        self.assertEqual(track.shown_to, midnight)

    def test_a_race_of_days_opens_a_window_a_day_and_counts_each_days_finish_from_its_start(self):
        self._stages()
        noon = timezone.now().replace(hour=12, minute=0, second=0, microsecond=0)
        today = noon.date()
        type(self.comp).objects.filter(pk=self.comp.pk).update(
            date_start=today - datetime.timedelta(days=1), date_end=today
        )
        ride = [
            (-200, LINE_LAT - 3000, 0),
            (-190, LINE_LAT - 2100, 0),
            (-180, LINE_LAT - 1000, 0),
            (-170, LINE_LAT + 500, 0),
        ]
        with mock.patch("django.utils.timezone.now", return_value=noon):
            self._send(_piece(1, [(s - 86400, lat, flags) for s, lat, flags in ride]))  # the first day's stage
            self._send(_piece(2, _after_a_night(ride)))  # the second day's, the next morning
            recount.run_once()
        track = Track.objects.get()
        self.assertEqual(track.shown_from.date(), today)  # the second day's window, opened at its start
        self.assertEqual(track.finished_at.date(), today)  # its finish counted from that day's start
        self.assertEqual(track.shown_to, track.finished_at)

    def _days(self, first, last):
        type(self.comp).objects.filter(pk=self.comp.pk).update(date_start=first, date_end=last)

    def test_a_race_of_days_carries_its_window_into_the_next_day_between_rounds(self):
        # day one's stage worked out in one round, the next morning's in another: the window moves on to day two's,
        # and its finish worked out again from that day's start stays day two's (review)
        self._stages()
        noon = timezone.now().replace(hour=12, minute=0, second=0, microsecond=0)
        today = noon.date()
        self._days(today - datetime.timedelta(days=1), today)
        ride = [
            (-200, LINE_LAT - 3000, 0),
            (-190, LINE_LAT - 2100, 0),
            (-180, LINE_LAT - 1000, 0),
            (-170, LINE_LAT + 500, 0),
        ]
        with mock.patch("django.utils.timezone.now", return_value=noon):
            self._send(_piece(1, [(s - 86400, lat, flags) for s, lat, flags in ride]))
            recount.run_once()
            first = Track.objects.get()
            self.assertEqual(
                (first.shown_from.date(), first.finished_at.date()), (today - datetime.timedelta(days=1),) * 2
            )
            self._send(_piece(2, _after_a_night(ride)))
            recount.run_once()
            track = Track.objects.get()
            self.assertEqual((track.shown_from.date(), track.finished_at.date()), (today, today))
            analysis.ask_finish(Track.objects.all())
            recount.run_once()
        again = Track.objects.get()
        self.assertEqual((again.finished_at, again.shown_to), (track.finished_at, track.finished_at))

    def test_a_race_of_days_opens_no_window_past_its_last_day(self):
        # a phone left recording past the event's days -- by the start town's hotel the next morning, inside the
        # margin -- shows the rider to readers on no day of racing, their last stage's finish kept (review)
        self._stages()
        noon = timezone.now().replace(hour=12, minute=0, second=0, microsecond=0)
        today = noon.date()
        self._days(today - datetime.timedelta(days=1), today - datetime.timedelta(days=1))
        ride = [
            (-200, LINE_LAT - 3000, 0),
            (-190, LINE_LAT - 2100, 0),
            (-180, LINE_LAT - 1000, 0),
            (-170, LINE_LAT + 500, 0),
        ]
        morning = [(-200, LINE_LAT - 3000, 0), (-190, LINE_LAT - 2100, 0), (-100, LINE_LAT - 2500, 0)]
        with mock.patch("django.utils.timezone.now", return_value=noon):
            self._send(_piece(1, [(s - 86400, lat, flags) for s, lat, flags in ride]))  # the last stage, yesterday
            self._send(_piece(2, _after_a_night(morning)))  # near the start today, the event over
            recount.run_once()
        track = Track.objects.get()
        self.assertEqual(track.shown_from.date(), today - datetime.timedelta(days=1))
        self.assertIsNotNone(track.finished_at)
        self.assertEqual(track.shown_to, track.finished_at)

    def test_the_window_closes_where_the_phone_ended_its_recording_a_riders_file_beside_it(self):
        self._send(_piece(1, [(0, LINE_LAT - 3000, 0), (10, LINE_LAT - 2100, 0)]))  # into the start circle, no finish
        track = Track.objects.get()
        TrackSource.objects.filter(track=track).update(finished_pieces=1)
        TrackSource.objects.create(track=track, source="file-1", kind=SourceKind.FILE, rank=1000)
        recount.run_once()
        track.refresh_from_db()
        self.assertIsNotNone(track.shown_from)
        self.assertEqual(track.shown_to, Piece.objects.get().t_last)

    def test_a_track_is_analysed_once_with_a_worse_phones_piece_past_the_better_ones_and_one_waiting(self):
        self._send(_piece(1, [(0, LINE_LAT - 3000, 0), (60, LINE_LAT - 2900, 0)]))
        # the second phone's piece overlaps the first's and runs on past it: no run reads it
        self._send(_piece(1, [(30, LINE_LAT - 2950, 0), (120, LINE_LAT - 2800, 0)]), phone=OTHER_PHONE)
        track = Track.objects.get()
        source = TrackSource.objects.get(track=track, source=PHONE[:12])
        Piece.objects.create(  # a piece a year after the event: waiting, with its moments
            track=track,
            source=source,
            seq=2,
            state=PieceState.WAITING,
            t_first=timezone.now() + datetime.timedelta(days=365),
            t_last=timezone.now() + datetime.timedelta(days=365),
        )
        self.assertEqual(list(analysis.to_analyse()), [track])
        # asked every round: never by joining every piece of every event (audit, 2026-12-24)
        self.assertNotIn("GROUP BY", str(analysis.to_analyse().query))
        self.assertTrue(analysis.analyse(analysis.to_analyse().get()))
        self.assertEqual(list(analysis.to_analyse()), [])

    def test_a_lines_way_back_that_is_the_finish_closes_the_window(self):
        """A line passed either way as two points, its way back the finish (``point_back`` 0): the finish is found
        on the way back, so nothing after it is shown."""
        Gate.objects.filter(pk=self.gate.pk).update(point=1, point_back=0)
        self._ride()
        recount.run_once()
        recount.run_once()
        track = Track.objects.get()
        back = track.crossings.filter(gate=self.gate, counted=True, forward=False).get()
        self.assertEqual((track.finished_at, track.shown_to), (back.at, back.at))

    def test_a_categorys_laps_count_the_crossings_to_the_finish(self):
        two = RegistrationCategory.objects.create(competition=self.comp, name="Long", laps=2)
        self.entry.category = two
        self.entry.save()
        self._ride()
        recount.run_once()
        recount.run_once()
        track = Track.objects.get()
        first = track.crossings.filter(gate=self.gate, counted=True).order_by("at")
        self.assertEqual(track.finished_at, list(first)[1].at)

    def test_a_categorys_laps_changed_after_the_ride_work_out_the_finish_again(self):
        """The organizer corrects the category's laps: where no start list names them, the finish moves (R14)."""
        two = RegistrationCategory.objects.create(competition=self.comp, name="Long", laps=2)
        self.entry.category = two
        self.entry.save()
        self._ride()
        for _ in range(3):
            recount.run_once()
        passes = list(Track.objects.get().crossings.filter(gate=self.gate, counted=True).order_by("at"))
        self.assertEqual(Track.objects.get().finished_at, passes[1].at)
        with self.captureOnCommitCallbacks(execute=True):
            two.laps = 1
            two.save(update_fields=["laps"])
        for _ in range(3):
            recount.run_once()
        self.assertEqual(Track.objects.get().finished_at, passes[0].at)

    def test_a_new_start_list_works_out_the_finish_again_and_reads_no_file(self):
        self._ride()
        recount.run_once()
        recount.run_once()
        track = Track.objects.get()
        first = list(track.crossings.filter(gate=self.gate, counted=True).order_by("at"))
        self.assertEqual(track.finished_at, first[0].at)
        StartListUpload.objects.create(  # two laps for the rider now
            competition=self.comp, device_id="spm", items=[f"7#Petrov#1#2#1#1990####0:00:00#r{self.entry.pk}#"]
        )
        with self.captureOnCommitCallbacks(execute=True):
            signals.start_list_changed(self.comp.pk)
        with mock.patch("tracking.line.best_runs", side_effect=AssertionError("a file read")):
            recount.run_once()
        again = Track.objects.get()
        self.assertEqual((again.finished_at, again.shown_to), (first[1].at, first[1].at))
        self.assertEqual((again.analysed_to, again.analysis_version), (track.analysed_to, track.analysis_version))
        self.assertIsNone(again.finish_asked_at)

    def test_the_group_start_comes_from_the_most_trusted_stream_with_the_riders_delay(self):
        IssuedBib.objects.create(registration=self.entry, competition=self.comp, bib="7", state=IssuedBib.State.ACTIVE)
        day = (timezone.localdate() - datetime.date(1970, 1, 1)).days
        GroupTimesUpload.objects.create(
            competition=self.comp, device_id="chrono", items=[f"1#{day} 6:00:00.000#"], priority=10
        )
        GroupTimesUpload.objects.create(
            competition=self.comp, device_id="backup", items=[f"1#{day} 7:00:00.000#"], priority=20
        )
        StartListUpload.objects.create(
            competition=self.comp, device_id="spm", items=[f"7#Petrov#1#1#1#1990####0:01:00#r{self.entry.pk}#"]
        )
        track = Track.objects.create(tracking=self.tracking, registration=self.entry, user=self.rider)
        start = analysis.start_of(track)
        zone = self.comp.timezone
        local = start.astimezone(zone)
        standard = (local.utcoffset() or datetime.timedelta()) - (local.dst() or datetime.timedelta())
        self.assertEqual((start + standard).time(), datetime.time(6, 1))

    def test_a_group_start_comes_from_the_most_trusted_stream_that_gives_that_group(self):
        """Chosen a group at a time, as the generator chooses: a stream that gives other groups only does not hide
        the start a less trusted one gives this group."""
        day = (timezone.localdate() - datetime.date(1970, 1, 1)).days
        GroupTimesUpload.objects.create(
            competition=self.comp, device_id="chrono", items=[f"2#{day} 6:00:00.000#"], priority=10
        )
        GroupTimesUpload.objects.create(
            competition=self.comp, device_id="backup", items=[f"1#{day} 7:00:00.000#"], priority=20
        )
        track = Track.objects.create(tracking=self.tracking, registration=self.entry, user=self.rider)
        start = analysis.group_start(track)
        self.assertIsNotNone(start)
        local = start.astimezone(self.comp.timezone)
        standard = (local.utcoffset() or datetime.timedelta()) - (local.dst() or datetime.timedelta())
        self.assertEqual((start + standard).time(), datetime.time(7, 0))

    def test_a_set_back_meanwhile_wins_over_the_analysis(self):
        self._ride()
        track = Track.objects.get()
        analysis.set_back(Track.objects.filter(pk=track.pk))
        self.assertFalse(analysis.analyse(track))  # it read the version before the set-back
        self.assertTrue(analysis.analyse(Track.objects.get()))

    def test_a_piece_from_a_phones_clock_ahead_sets_no_true_piece_after_it_back(self):
        """Half an hour ahead of the site's clock, held: where the analysis was left stays on the true side, and the
        true pieces that follow are read on from there, not from the beginning each time."""
        self._send(_piece(1, [(-600, LINE_LAT - 3000, 0), (-300, LINE_LAT - 2900, 0)]))
        recount.run_once()
        self._send(_piece(2, [(1800, LINE_LAT + 9000, 0), (1810, LINE_LAT + 9100, 0)]))
        recount.run_once()
        self.assertLessEqual(Track.objects.get().analysed_to, timezone.now() + datetime.timedelta(minutes=1))
        self._send(_piece(3, [(-200, LINE_LAT - 2800, 0), (-100, LINE_LAT - 2700, 0)]))
        self.assertIsNotNone(Track.objects.get().analysed_to)  # not set back

    def test_a_worse_phones_piece_a_better_one_covers_sets_nothing_back_unless_it_crosses_a_gate(self):
        """A second phone's minute the first one already gave changes nothing the analysis read; one that crosses a
        gate may move the start or the finish."""
        self._send(_piece(1, [(-600, LINE_LAT - 3000, 0), (-300, LINE_LAT - 2950, 0), (-60, LINE_LAT - 2900, 0)]))
        recount.run_once()
        self.assertIsNotNone(Track.objects.get().analysed_to)
        self._send(_piece(1, [(-500, LINE_LAT - 2990, 0), (-400, LINE_LAT - 2970, 0)]), phone=OTHER_PHONE)
        self.assertIsNotNone(Track.objects.get().analysed_to)  # covered, no gate: not set back
        self._send(_piece(2, [(-250, LINE_LAT - 100, 0), (-240, LINE_LAT + 100, 0)]), phone=OTHER_PHONE)
        self.assertIsNone(Track.objects.get().analysed_to)  # over the finish line: worked out again

    def test_a_piece_behind_the_analysis_sets_it_back(self):
        self._send(_piece(2, [(-20, LINE_LAT - 3000, 0), (-10, LINE_LAT - 3100, 0)]))
        recount.run_once()
        self.assertIsNotNone(Track.objects.get().analysed_to)
        self._ride()  # piece 1, behind
        self.assertIsNone(Track.objects.get().analysed_to)


@pytest.mark.parametrize("text", ["", "x 10:00", "10:00:00", "1 ten:00:00"])
def test_a_group_line_that_cannot_be_placed_in_time_is_not_used(text):
    assert _line_moment(text, zoneinfo.ZoneInfo("UTC"), wall=True) is None


def test_a_start_line_across_the_antimeridian_opens_the_window_beside_it():
    """Its middle is where it is, not at longitude 0: a rider 100 m from it is near the start."""
    line = Gate(kind=GateKind.LINE_EITHER, a_lat=65.0, a_lon=179.999, b_lat=65.0, b_lon=-179.999, is_start=True)
    beside = Point(0, 65.0009, 180.0, 0)
    assert analysis._near_start([line], beside)
