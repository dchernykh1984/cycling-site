"""Where every day is a stage (issue #680), the protocol generator is given of a stage what an event of that one day
alone would give it (the maintainer, 2026-12-24): every way two days may be raced and timed, each against that event."""

import datetime

from django.test import TestCase

from accounts.models import User
from api.tests import _competition, _registration, _user
from event_photos.models import IssuedBib
from protocols.models import ONLINE_JUDGE_DEVICE, FinishTimesUpload, GroupTimesUpload, RemotePointUpload
from tracking import crossings, streams
from tracking.models import Crossing, EventTracking, Gate, GateKind, Track, TrackSource

DAY = datetime.timedelta(days=1)
FIRST = datetime.date(2027, 7, 3)

#: how a day's groups go: together or one by one, and the seconds in which their start is read over the start gate --
#: none where the riders start at will or the chronometer starts them; a gate left to start them with a mass start's
#: seconds, though they go one by one, reads the start late or not at all
WAYS = {
    "together": (False, 60),
    "together by the chronometer": (False, None),
    "one by one": (True, 3600),
    "one by one at will": (True, None),
    "one by one past a mass start's gate": (True, 60),
}
#: seconds after ten that each rider goes when the groups go together, by bib: one leaves early, one is late, one has
#: no category; the fifth rides the first day alone
TOGETHER = {"1": 0, "2": 2, "3": -1200, "4": 720, "5": 3, "50": 300, "51": 302, "90": 304}
CATEGORIES = {"50": "Women", "51": "Women", "90": None}


class Raced:
    """An event of the days, its riders and what each of them passes."""

    def __init__(self, organizer, users, *days):
        self.event = _competition(submitted_by=organizer, date_start=days[0], date_end=days[-1])
        names = {name: self.event.registration_categories.create(name=name) for name in ("Men", "Women")}
        self.tracking = EventTracking.objects.create(competition=self.event, enabled=True, stages_by_day=len(days) > 1)
        self.riders = {}
        for bib, user in users.items():
            entry = _registration(self.event, user=user, category=names.get(CATEGORIES.get(bib, "Men")))
            IssuedBib.objects.create(registration=entry, competition=self.event, bib=bib, state=IssuedBib.State.ACTIVE)
            track = Track.objects.create(tracking=self.tracking, registration=entry, user=user)
            self.riders[bib] = track, TrackSource.objects.create(track=track, source=bib)

    def begin(self):
        """Nothing passed yet and no gate set."""
        Crossing.objects.filter(gate__tracking=self.tracking).delete()
        Gate.objects.filter(tracking=self.tracking).delete()
        for stream in (FinishTimesUpload, GroupTimesUpload, RemotePointUpload):
            stream.objects.filter(competition=self.event).delete()

    def gates(self, place, way, second):
        """The gates as the organizer has them for a day: the finish, a control point and the start's."""
        burst = WAYS[way][1]
        starts = {
            "is_start": True,
            "starts_groups": burst is not None,
            "burst_s": burst or 60,
            "burst_percent": 40,  # two of the five men: the second day too, one of them at home
        }
        circle = {"kind": GateKind.CIRCLE} if "circle" in place else {}
        rows = {1: {}, 0: starts | circle if "the finish" in place else {}}
        if "the finish" not in place:
            rows[2] = starts | circle
        if place == "another town" and second:  # the first town's gate starts no groups any more
            rows |= {2: {"is_start": True, "starts_groups": False}, 3: starts}
        for point, given in rows.items():
            fields = {"kind": GateKind.LINE_ONE_WAY, "order": point} | given
            Gate.objects.update_or_create(tracking=self.tracking, point=point, defaults=fields)
        gates = {gate.point: gate for gate in Gate.objects.filter(tracking=self.tracking)}
        self.finish, self.control, self.start = gates[0], gates[1], gates[max(rows) if len(rows) > 2 else 0]

    def ride(self, way, day, until=None):
        """The day's crossings up to ``until`` seconds after ten; two riders come to the start through the control
        point and the finish. A circle is left at the start, and where it is the finish too, all come home in it
        leave it together in the end."""
        ten = datetime.datetime.combine(day, datetime.time(10), tzinfo=self.event.timezone)
        start, finish, control = self.start, self.finish, self.control
        circle = start.kind == GateKind.CIRCLE
        rows = []
        for number, (bib, (track, source)) in enumerate(self.riders.items()):
            if bib == "5" and day != FIRST:
                continue
            off = 120 * number if WAYS[way][0] else TOGETHER[bib]
            passed = [(control, -2400 - number, True), (finish, -2100 - number, True)] if bib in ("2", "51") else []
            passed.append((start, off, not circle))
            for lap in range(1 if CATEGORIES.get(bib) == "Women" else 2):
                passed += [(control, off + 1500 * lap + 500, True), (finish, off + 1500 * lap + 1500, True)]
            if circle and start == finish:
                passed.append((start, 5400 + number, False))
            rows += [
                Crossing(
                    track=track,
                    source=source,
                    gate=gate,
                    at=ten + datetime.timedelta(seconds=at),
                    forward=way_in,
                    counted=True,
                )
                for gate, at, way_in in passed
                if until is None or at <= until
            ]
        midnight = datetime.datetime.combine(day, datetime.time(), tzinfo=self.event.timezone)
        Crossing.objects.filter(gate__tracking=self.tracking, at__gte=midnight).delete()
        Crossing.objects.bulk_create(rows)

    def given(self):
        """What the generator is given: the groups' starts and each point's lines."""
        points = streams.all_points(self.tracking)
        crossings.mark_changed(self.tracking, {1} if self.tracking.stages_by_day else points)  # a stage's mark is all's
        streams.write_marked(self.tracking)
        ours = {"competition": self.event, "device_id": ONLINE_JUDGE_DEVICE}
        points = {row.point_number: row.items for row in RemotePointUpload.objects.filter(**ours)}
        for name, stream in (("starts", GroupTimesUpload), (0, FinishTimesUpload)):
            points[name] = next((row.items for row in stream.objects.filter(**ours)), [])
        return {point: items for point, items in points.items() if items}


class StagesAreEventsOfADayTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        organizer = _user("org", role=User.Role.ORGANIZER)
        users = {bib: _user(f"rider{bib}") for bib in TOGETHER}
        cls.race = Raced(organizer, users, FIRST, FIRST + DAY)
        cls.alone = {day: Raced(organizer, users, day) for day in (FIRST, FIRST + DAY)}

    def _days(self, place):
        """What an event of the first day alone gives, however it is raced, and one of the second at each moment."""
        first, second = (self.alone[day] for day in (FIRST, FIRST + DAY))
        ridden = {}
        for way in WAYS:
            first.begin()
            first.gates(place, way, second=False)
            first.ride(way, FIRST)
            ridden[FIRST, way] = [(None, first.given())]
            second.begin()
            second.gates(place, way, second=True)
            ridden[FIRST + DAY, way] = []
            for until in (-2000, 1000, None):  # riders come to the start; the first lap; the day over
                second.ride(way, FIRST + DAY, until)
                ridden[FIRST + DAY, way].append((until, second.given()))
        return ridden

    def _however_raced(self, place):
        alone = self._days(place)
        for first in WAYS:
            self.race.begin()
            for day, ways in ((FIRST, [first]), (FIRST + DAY, WAYS)):
                for way in ways:
                    self.race.gates(place, way, second=day != FIRST)
                    for until, expected in alone[day, way]:
                        with self.subTest(first=first, day=day, way=way, until=until):
                            self.race.ride(way, day, until)
                            self.assertEqual(self.race.given(), expected)

    def test_a_stage_from_the_finish_line_gives_the_generator_what_an_event_of_that_day_does(self):
        self._however_raced("the finish line")

    def test_a_stage_from_a_line_of_its_own_gives_the_generator_what_an_event_of_that_day_does(self):
        self._however_raced("a line")

    def test_a_stage_out_of_a_circle_gives_the_generator_what_an_event_of_that_day_does(self):
        self._however_raced("a circle")

    def test_a_stage_out_of_the_finish_circle_gives_the_generator_what_an_event_of_that_day_does(self):
        """(review) A time trial from it past a mass start's gate: its start is read as the riders leave the circle
        after the finish, and the laps before it were taken out as the way to the start."""
        self._however_raced("the finish circle")

    def test_a_stage_from_another_town_gives_the_generator_what_an_event_of_that_day_does(self):
        self._however_raced("another town")
