"""Where every day is a stage (issue #680), the protocol generator is given of a stage what an event of that one day
alone would give it (the maintainer, 2026-12-24): every way two days may be raced and timed, each against that event."""

import datetime

from django.test import TestCase

from accounts.models import User
from api.tests import _competition, _registration, _user
from event_photos.models import IssuedBib
from protocols.models import ONLINE_JUDGE_DEVICE, FinishTimesUpload, GroupTimesUpload, RemotePointUpload
from protocols.streams import clock
from tracking import crossings, streams
from tracking.models import Crossing, EventTracking, Gate, GateKind, Track, TrackSource

DAY = datetime.timedelta(days=1)
FIRST = datetime.date(2027, 7, 3)

#: how a day's groups go: together or one by one, and the seconds in which their start is read over the start gate --
#: none where the riders start at will or the chronometer starts them
WAYS = {
    "together": (False, 60),
    "together by the chronometer": (False, None),
    "one by one": (True, 3600),
    "one by one at will": (True, None),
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
            "burst_percent": 50,
        }
        rows = {1: {}, 0: starts if place == "the finish line" else {}}
        if place != "the finish line":
            rows[2] = starts | ({"kind": GateKind.CIRCLE} if place == "a circle" else {})
        if place == "another town" and second:  # the first town's gate starts no groups any more
            rows |= {2: {"is_start": True, "starts_groups": False}, 3: starts}
        for point, given in rows.items():
            fields = {"kind": GateKind.LINE_ONE_WAY, "order": point} | given
            Gate.objects.update_or_create(tracking=self.tracking, point=point, defaults=fields)
        self.start = Gate.objects.get(tracking=self.tracking, point=max(rows) if len(rows) > 2 else 0)

    def ride(self, way, day, until=None):
        """The day's crossings up to ``until`` seconds after ten; two riders come to the start through the control
        point and the finish. Gives the lines the generator may be told less of, they time nobody: that way to the
        start, and what the one who left a circle early passed before their group's start."""
        ten = datetime.datetime.combine(day, datetime.time(10), tzinfo=self.event.timezone)
        gates = {gate.point: gate for gate in Gate.objects.filter(tracking=self.tracking)}
        circle = self.start.kind == GateKind.CIRCLE
        rows, spare = [], set()
        for number, (bib, (track, source)) in enumerate(self.riders.items()):
            if bib == "5" and day != FIRST:
                continue
            off = 120 * number if WAYS[way][0] else TOGETHER[bib]
            passed = [(self.start, off)]
            for lap in range(1 if CATEGORIES.get(bib) == "Women" else 2):
                passed += [(gates[1], off + 1500 * lap + 500), (gates[0], off + 1500 * lap + 1500)]
            way_there = [(gates[1], -2400 - number), (gates[0], -2100 - number)] if bib in ("2", "51") else []
            for gate, at in way_there + passed:
                moment = ten + datetime.timedelta(seconds=at)
                if until is None or at <= until:
                    out = circle and gate == self.start
                    rows.append(
                        Crossing(track=track, source=source, gate=gate, at=moment, forward=not out, counted=True)
                    )
                if (gate, at) in way_there or (circle and at < 0):
                    spare.add(f"{bib}#{clock(moment, self.event.timezone)}#nextLap#")
        midnight = datetime.datetime.combine(day, datetime.time(), tzinfo=self.event.timezone)
        Crossing.objects.filter(gate__tracking=self.tracking, at__gte=midnight).delete()
        Crossing.objects.bulk_create(rows)
        return spare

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

    def _same(self, stage, alone, spare):
        """All the day's marks and none of another's, but for those that time nobody: of them there may be less."""
        self.assertEqual(stage.get("starts"), alone.get("starts"))
        for point in (stage | alone).keys() - {"starts"}:
            told, expected = stage.get(point, []), alone.get(point, [])
            self.assertLessEqual(set(told), set(expected))
            self.assertEqual([x for x in told if x not in spare], [x for x in expected if x not in spare])

    def _days(self, place):
        """What an event of the first day alone gives, however it is raced, and one of the second at each moment."""
        first, second = (self.alone[day] for day in (FIRST, FIRST + DAY))
        ridden = {}
        for way in WAYS:
            first.begin()
            first.gates(place, way, second=False)
            spare = first.ride(way, FIRST)
            ridden[FIRST, way] = [(None, first.given(), spare)]
            second.begin()
            second.gates(place, way, second=True)
            ridden[FIRST + DAY, way] = []
            for until in (-2000, 1000, None):  # riders come to the start; the first lap; the day over
                spare = second.ride(way, FIRST + DAY, until)
                ridden[FIRST + DAY, way].append((until, second.given(), spare))
        return ridden

    def _however_raced(self, place):
        alone = self._days(place)
        for first in WAYS:
            self.race.begin()
            for day, ways in ((FIRST, [first]), (FIRST + DAY, WAYS)):
                for way in ways:
                    self.race.gates(place, way, second=day != FIRST)
                    for until, expected, spare in alone[day, way]:
                        with self.subTest(first=first, day=day, way=way, until=until):
                            self.race.ride(way, day, until)
                            self._same(self.race.given(), expected, spare)

    def test_a_stage_from_the_finish_line_gives_the_generator_what_an_event_of_that_day_does(self):
        self._however_raced("the finish line")

    def test_a_stage_from_a_line_of_its_own_gives_the_generator_what_an_event_of_that_day_does(self):
        self._however_raced("a line")

    def test_a_stage_out_of_a_circle_gives_the_generator_what_an_event_of_that_day_does(self):
        self._however_raced("a circle")

    def test_a_stage_from_another_town_gives_the_generator_what_an_event_of_that_day_does(self):
        self._however_raced("another town")
