"""Give the rides saved before Training (issue #712) what a ride saved now gets (training/saving.py), and each member
the FTP history their rides make -- run after the deploy that brings Training (the maintainer, 2026-12-22):

- the FTP intervals.icu gives a member's rides, for every member who connected it: the starting value (FR-712-042,
  decision 57), read as opening Training reads it; a key the site can no longer open is told and left as it is;
- a ride's start, from its finish less its track's span, else less its time; its work on the pedals and its heart rate
  over its best 20 minutes, from its track;
- for a member with a starting value, an estimate for every day they rode with measured power (FR-712-040) and the
  threshold heart rate from each hard ride with a pulse (FR-712-043), oldest first. A day gone by proposes nothing;
  today's estimate, fed by the newest ride of the 90 days it counts, proposes as a ride saved now would -- with the
  member's first history only: run again, it is a recomputation, which proposes nothing (FR-712-041).

A ride in demo mode counts nowhere. An older ride's own day is unknown: its finish's UTC date stands in for it
(``ftp.day_of``). A member who gets a starting value later gets their history when this runs again: it writes the same
twice.

    manage.py training_from_rides [--dry-run]
"""

from __future__ import annotations

import datetime

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import User
from trainer import intervals, secret_box, tracks
from trainer.models import IntervalsConnection, VirtualRide
from trainer.records import counted
from training import ftp, saving
from training.models import FtpValue


def _last(ride) -> tuple:
    """A day's last ride: a site ride before a service's, as only a site ride's save estimates its own day."""
    return (isinstance(ride, VirtualRide), ride.finished_at if isinstance(ride, VirtualRide) else ride.started_at)


class Command(BaseCommand):
    help = "Give the rides saved before Training their sums, and each member the FTP history their rides make."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Say what would be written, write nothing.")

    def handle(self, *args, dry_run=False, **options):
        if not dry_run:  # each write commits as it is made, as a ride saved now does: no row waits on the run (review)
            self.everything()
            return
        # a dry run does it all and takes it back: what it says is what a run would write. Meeting intervals.icu's
        # "wait", it holds that pause until it ends -- seconds -- and then takes it back too
        with transaction.atomic():
            self.everything()
            transaction.set_rollback(True)
        self.stdout.write("a dry run: nothing written")

    def everything(self) -> None:
        self.starting_values()  # the network first: in a dry run no ride's row is held while intervals.icu answers
        self.sums()
        self.histories()

    def sums(self) -> None:
        rides = (
            VirtualRide.objects.filter(Q(started_at__isnull=True) | Q(work_kj__isnull=True, track__isnull=False))
            .exclude(power_source=VirtualRide.PowerSource.DEMO)
            .select_related("track")
            .order_by("pk")
        )
        given = 0
        for ride in rides.iterator():
            points = None
            if hasattr(ride, "track"):
                read = tracks.read(ride.track)
                if read is None:
                    self.stdout.write(f"ride {ride.pk}: its track file cannot be read")
                points = read[0] if read else None
            found: dict = {}
            if ride.started_at is None:
                found["started_at"] = saving.started_at(ride.finished_at, points, ride.duration_s)
            if ride.work_kj is None and points:
                found.update(saving.track_sums(points))
            if found:
                VirtualRide.objects.filter(pk=ride.pk).update(**found)
                given += 1
        self.stdout.write(f"{given} ride(s) given their start and sums")

    def starting_values(self) -> None:
        today = timezone.localdate()
        for connection in IntervalsConnection.objects.select_related("user").order_by("pk"):
            key = secret_box.open_sealed(connection.api_key)
            if key is None:
                self.stdout.write(f"member {connection.user_id}: their intervals.icu key can no longer be opened")
                continue
            try:
                watts = intervals._ride_ftp(connection, key)
            except intervals.AskedToWaitError:  # asking on would only be refused: a later run reads the rest (review)
                self.stdout.write(f"member {connection.user_id}: intervals.icu asks to wait; run this again later")
                break
            except intervals.IntervalsError as exc:
                self.stdout.write(f"member {connection.user_id}: intervals.icu: {exc}")
                continue
            if watts and ftp.service_ftp(connection.user, watts, today):
                self.stdout.write(f"member {connection.user_id}: FTP {watts} W from intervals.icu")

    def histories(self) -> None:
        today = timezone.localdate()
        started = FtpValue.objects.filter(kind__in=(FtpValue.Kind.ACCEPTED, FtpValue.Kind.SERVICE)).values("user")
        for user in User.objects.filter(pk__in=started).order_by("pk"):
            # a run again is a recomputation: today's proposes with a member's first history only (FR-712-041). A
            # history is the estimates a ride fed, each linked to it: opening Training writes its own unlinked (review)
            made = FtpValue.objects.filter(user=user, kind=FtpValue.Kind.ESTIMATE).exclude(ride=None, service_ride=None)
            first = not made.exists()
            rides = ftp._measured_rides(user, datetime.date.min, today)
            by_day: dict[datetime.date, list] = {}
            for ride in rides:
                by_day.setdefault(ftp.day_of(ride), []).append(ride)
            days = sorted(by_day)
            # each day's estimate linked to its last ride, as a ride saved that day links it (review)
            fed = [ftp.estimate(user, day, max(by_day[day], key=_last), proposes=False) for day in days]
            estimated = [value for value in fed if value]
            hard = counted(user).filter(power_source=VirtualRide.PowerSource.MEASURED, peak_20m_hr__isnull=False)
            thresholds = [value for value in map(ftp.threshold_from, hard.order_by("finished_at")) if value]
            newest = max(rides, key=ftp.day_of, default=None)
            today_s = None
            if newest is not None and ftp.day_of(newest) >= today - datetime.timedelta(days=ftp.rules.WINDOW_DAYS):
                today_s = ftp.estimate(user, today, fed_by=newest, proposes=first)
            self.stdout.write(
                f"member {user.pk}: an estimate on {len(estimated)} of {len(days)} day(s) ridden"
                + (f", today {today_s.watts} W{' proposed' if today_s.proposed else ''}" if today_s else "")
                + f"; the threshold heart rate from {len(thresholds)} ride(s)"
            )
