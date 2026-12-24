"""A forgotten password reset lets go whatever its member had connected: the desktop app, the tracker's phones and the
API token (the maintainer, 2026-12-24). A password changed by one who knows it leaves them."""

import uuid

from allauth.account.forms import default_token_generator
from allauth.account.utils import user_pk_to_url_str
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone, translation

from accounts.models import User
from registrations.tests import make_competition, make_registration, make_user
from tracking import keys
from tracking.models import EventTracking, TrackerAccount, TrackerCode, TrackerKey
from trainer import app_tokens
from trainer.models import AppCode, AppToken

SAID = "were disconnected with the old password"
NEW = "a-longer-password-2026"


class PasswordResetTests(TestCase):
    def setUp(self):
        self.rider = make_user("rider")
        event = make_competition(date_start=timezone.localdate())
        EventTracking.objects.create(competition=event, enabled=True)
        self.entry = make_registration(event, user=self.rider)

    def _connect(self, user):
        User.objects.filter(pk=user.pk).update(api_token=uuid.uuid4())
        AppToken.objects.create(user=user, installation="computer-1", token_hash=app_tokens.digest("app"))
        app_tokens.issue_code(user, redirect_uri="http://127.0.0.1:1/callback", challenge="c", installation="pc")
        TrackerAccount.objects.create(user=user, installation="a" * 32, digest=keys.digest("account"))
        keys.issue_account_code(user, "c")
        for phone, revoked in (("a" * 32, None), ("b" * 32, timezone.now())):
            TrackerKey.objects.create(
                user=user, registration=self.entry, installation=phone, digest=keys.digest(phone), revoked_at=revoked
            )

    def _reset(self):
        key = f"{user_pk_to_url_str(self.rider)}-{default_token_generator.make_token(self.rider)}"
        with translation.override("en"):
            form = self.client.get(reverse("account_reset_password_from_key", args=key.split("-", 1)))
        return self.client.post(form["Location"], {"password1": NEW, "password2": NEW}, follow=True)

    def test_a_reset_disconnects_everything_and_says_so(self):
        self._connect(self.rider)
        self.assertContains(self._reset(), SAID)
        self.rider.refresh_from_db()
        self.assertTrue(self.rider.check_password(NEW))
        self.assertIsNone(self.rider.api_token)
        for kind in (AppToken, AppCode, TrackerAccount, TrackerCode):
            self.assertFalse(kind.objects.filter(user=self.rider).exists(), kind)
        # the phone whose key was taken back by hand stays refused, the other one's is free to be given anew
        self.assertEqual([key.installation for key in TrackerKey.objects.all()], ["b" * 32])

    def test_nothing_is_said_to_a_member_who_had_nothing_connected(self):
        page = self._reset()
        self.assertContains(page, "Your password is now changed.")
        self.assertNotContains(page, SAID)

    def test_a_password_changed_by_its_member_leaves_them(self):
        self.rider.set_password("the-old-password-2026")
        self.rider.save()
        self._connect(self.rider)
        self.client.force_login(self.rider)
        with translation.override("en"):
            change = reverse("account_change_password")
        self.client.post(change, {"oldpassword": "the-old-password-2026", "password1": NEW, "password2": NEW})
        self.rider.refresh_from_db()
        self.assertTrue(self.rider.check_password(NEW))
        self.assertIsNotNone(self.rider.api_token)
        self.assertTrue(AppToken.objects.filter(user=self.rider).exists())
        self.assertEqual(TrackerKey.objects.filter(revoked_at__isnull=True).count(), 1)
