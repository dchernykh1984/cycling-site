"""Below MEDIA_DISK_WARN_MB free, the address the site sends its mail from gets a letter a day, in every language
(stats.disk); uploads stop at MEDIA_DISK_RESERVE_MB (cycling_site.storage). The two marks sit side by side in the
settings (the maintainer, 2026-12-02)."""

import datetime
from unittest import mock

from django.core import checks, mail
from django.test import TestCase, override_settings
from django.utils import timezone, translation
from django.utils.translation import gettext

from cycling_site.settings import base
from stats import disk
from stats.checks import the_disk_warning_comes_before_uploads_stop
from stats.middleware import DISK_LOOK_SECONDS, DiskWarningMiddleware
from stats.models import DiskWarning

MB = 1024 * 1024


def _disk(free_mb: int, total_mb: int = 2048):
    return mock.patch("cycling_site.system.media_disk", return_value=mock.Mock(free=free_mb * MB, total=total_mb * MB))


@override_settings(DEFAULT_FROM_EMAIL="team@example.com", MEDIA_DISK_WARN_MB=1024, MEDIA_DISK_RESERVE_MB=500)
class DiskWarningTests(TestCase):
    def test_the_two_marks_are_the_maintainer_s_and_sit_together(self):
        self.assertEqual((base.MEDIA_DISK_RESERVE_MB, base.MEDIA_DISK_WARN_MB), (500, 1024))

    def test_below_the_mark_the_sending_address_gets_a_letter_in_every_language(self):
        with _disk(800):
            self.assertTrue(disk.warn_if_low())
        self.assertEqual(len(mail.outbox), 1)
        letter = mail.outbox[0]
        self.assertEqual((letter.from_email, letter.to), ("team@example.com", ["team@example.com"]))
        for code in ("ru", "kk", "en"):
            with translation.override(code):
                self.assertIn(gettext("The site's disk is running out of room"), letter.subject)
                numbers = {"free": 800, "total": 2048, "reserve": 500, "warn": 1024}
                self.assertIn(
                    gettext(
                        "%(free)s MB of the site's %(total)s MB disk are free. Uploads stop once a file would "
                        "leave less than %(reserve)s MB."
                    )
                    % numbers,
                    letter.body,
                )
                self.assertIn(
                    gettext("This letter comes once a day while less than %(warn)s MB are free.") % numbers,
                    letter.body,
                )

    def test_one_letter_a_day(self):
        with _disk(800):
            disk.warn_if_low()
            self.assertFalse(disk.warn_if_low())
        self.assertEqual(len(mail.outbox), 1)
        DiskWarning.objects.update(day=timezone.localdate() - datetime.timedelta(days=1))
        with _disk(800):
            self.assertTrue(disk.warn_if_low())
        self.assertEqual(len(mail.outbox), 2)

    def test_room_enough_sends_nothing(self):
        with _disk(1024):
            self.assertFalse(disk.warn_if_low())
        self.assertEqual(mail.outbox, [])
        self.assertFalse(DiskWarning.objects.exists())

    def test_zero_sends_none(self):
        with override_settings(MEDIA_DISK_WARN_MB=0), _disk(0):
            self.assertFalse(disk.warn_if_low())
        self.assertEqual(mail.outbox, [])

    def test_a_letter_the_mail_server_refuses_is_tried_again(self):
        with _disk(800), mock.patch("stats.disk.send_mail", side_effect=OSError("smtp down")):
            self.assertFalse(disk.warn_if_low())
        self.assertFalse(DiskWarning.objects.exists())
        with _disk(800):
            self.assertTrue(disk.warn_if_low())
        self.assertEqual(len(mail.outbox), 1)

    def test_the_letter_comes_with_no_upload_once_an_hour_of_requests_is_looked_at(self):
        DiskWarningMiddleware.looked = None
        with _disk(800) as measured:
            self.client.get("/api/v1/version/")  # what the nightly deploy asks every day
            self.client.get("/api/v1/version/")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(measured.call_count, 1)  # an hour has not gone by: the second request did not look
        # a second past the hour: a monotonic clock of days, as on a CI machine, would lose a whole hour's last digits
        later = DiskWarningMiddleware.looked + DISK_LOOK_SECONDS + 1
        with _disk(800) as measured_again, mock.patch("stats.middleware.time.monotonic", return_value=later):
            self.client.get("/api/v1/version/")
        self.assertEqual(measured_again.call_count, 1)  # an hour on, it looked again
        self.assertEqual(len(mail.outbox), 1)  # and today's letter had gone already

    def test_a_disk_that_cannot_be_looked_at_never_costs_a_page(self):
        DiskWarningMiddleware.looked = None
        with mock.patch("stats.disk.warn_if_low", side_effect=RuntimeError("no disk")):
            response = self.client.get("/api/v1/version/")
        self.assertEqual(response.status_code, 200)

    def test_the_letter_goes_even_when_the_uploads_left_over_cannot_be_cleared(self):
        DiskWarningMiddleware.looked = None
        with _disk(800), mock.patch("calendar_app.uploads.prune", side_effect=RuntimeError("database away")):
            response = self.client.get("/api/v1/version/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)


class DiskMarksCheckTests(TestCase):
    def test_a_warning_at_or_below_the_reserve_is_reported(self):
        with override_settings(MEDIA_DISK_WARN_MB=500, MEDIA_DISK_RESERVE_MB=500):
            found = the_disk_warning_comes_before_uploads_stop(None)
        self.assertEqual([warning.id for warning in found], ["stats.W001"])
        self.assertIsInstance(found[0], checks.Warning)

    def test_a_warning_above_the_reserve_or_none_at_all_is_fine(self):
        for warn in (1024, 0):
            with self.subTest(warn=warn), override_settings(MEDIA_DISK_WARN_MB=warn, MEDIA_DISK_RESERVE_MB=500):
                self.assertEqual(the_disk_warning_comes_before_uploads_stop(None), [])
