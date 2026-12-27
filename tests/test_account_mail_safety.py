"""The site's mail about signing in: a copy of a reset link is worth nothing after an hour, and a
change of the password or the address is told to the member, so a change they did not make is noticed.
A service connected or disconnected is not mailed (the maintainer, 2026-12-05)."""

import re
from datetime import datetime, timedelta
from unittest import mock

from allauth.account.models import EmailAddress
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core import mail
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from tests.language_urls import in_language

ADDRESS = "member@example.com"


class ResetLinkTests(TestCase):
    def setUp(self):
        self.member = User.objects.create_user(username="member", email=ADDRESS, password="Strong-pass-2026")
        EmailAddress.objects.create(user=self.member, email=ADDRESS, verified=True, primary=True)

    def reset_link(self):
        self.client.post(reverse("account_reset_password"), {"email": ADDRESS})
        return re.search(r"https?://[^/\s]+(/\S*/password/reset/key/\S+/)", mail.outbox[-1].body).group(1)

    def opens(self, link, minutes_later):
        later = datetime.now() + timedelta(minutes=minutes_later)
        with mock.patch.object(PasswordResetTokenGenerator, "_now", return_value=later):
            # allauth names a link that no longer works; one that works opens the new password form
            return not self.client.get(link, follow=True).context.get("token_fail")

    def test_a_reset_link_lasts_an_hour(self):
        link = self.reset_link()
        self.assertTrue(self.opens(link, 59))
        self.assertFalse(self.opens(link, 61))

    def test_a_letter_that_cannot_be_sent_is_said_and_the_page_stays(self):
        """With the mail server down it was an error page; an address without an account is told the same."""
        page = in_language(reverse("account_reset_password"), "en")
        down = mock.patch("django.core.mail.backends.locmem.EmailBackend.send_messages", side_effect=OSError("no mail"))
        for address in (ADDRESS, "nobody@example.com"):
            with self.subTest(address), down, self.assertLogs("accounts.views", "ERROR"):
                answer = self.client.post(page, {"email": address})
                self.assertContains(answer, "Sorry, we could not send the email right now. Please try again later.")
                self.assertContains(answer, f'value="{address}"')
        self.assertRedirects(  # the mail server is back
            self.client.post(page, {"email": ADDRESS}), in_language(reverse("account_reset_password_done"), "en")
        )
        self.assertEqual([letter.to for letter in mail.outbox], [[ADDRESS]])


class ChangeNoticeTests(TestCase):
    def setUp(self):
        self.member = User.objects.create_user(username="member", email=ADDRESS, password="Strong-pass-2026")
        EmailAddress.objects.create(user=self.member, email=ADDRESS, verified=True, primary=True)
        self.client.force_login(self.member)

    def test_a_changed_password_is_told(self):
        self.client.post(
            in_language(reverse("account_change_password"), "en"),
            {"oldpassword": "Strong-pass-2026", "password1": "Another-pass-2026", "password2": "Another-pass-2026"},
        )
        notice = mail.outbox[-1]
        self.assertEqual((notice.to, notice.subject), ([ADDRESS], "Password Changed"))
        self.assertIn("Your password has been changed.", notice.body)

    def test_a_changed_address_is_told_at_the_old_one(self):
        self.client.post(in_language(reverse("account_email"), "en"), {"action_add": "", "email": "new@example.com"})
        key = re.search(r"/accounts/confirm-email/([^/\s]+)/", mail.outbox[-1].body).group(1)
        self.client.post(in_language(reverse("account_confirm_email", args=[key]), "en"))
        notice = mail.outbox[-1]
        self.assertEqual((notice.to, notice.subject), ([ADDRESS], "Email Changed"))
        self.assertIn(f"from {ADDRESS} to new@example.com", notice.body)

    def test_a_service_connected_or_disconnected_is_not_mailed(self):
        from allauth.socialaccount.adapter import get_adapter
        from allauth.socialaccount.models import SocialAccount

        account = SocialAccount.objects.create(user=self.member, provider="github", uid="5")
        get_adapter().send_notification_mail("socialaccount/email/account_connected", self.member, {"account": account})
        self.client.post(in_language(reverse("account_signin_disconnect"), "en"), {"account": account.pk})
        self.assertFalse(SocialAccount.objects.filter(pk=account.pk).exists())
        self.assertEqual(mail.outbox, [])
