"""Changing the address a member signs in with (allauth's change mode, ACCOUNT_CHANGE_EMAIL).

The new address replaces the old one only once it is confirmed through the link sent to it. Until
then a confirmed old address still signs in, so a typo never locks anybody out, and an address
another account has confirmed is never taken over. An unconfirmed old address, a guest's, is
dropped as soon as another is asked for: nothing showed it was theirs.
"""

import re
from importlib import import_module
from unittest.mock import patch

from allauth.account.models import EmailAddress
from django.apps import apps
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.translation import gettext

from accounts.models import User
from tests.language_urls import in_language

PASSWORD = "Strong-pass-2026"
# allauth counts the letters to an address in the cache, which the tests' settings leave out
COUNTED = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "letters"}}


class ChangeEmailTests(TestCase):
    def setUp(self):
        self.member = self._member("mover", "old@example.com", verified=True, role=User.Role.PARTICIPANT)
        self.client.force_login(self.member)

    @staticmethod
    def _member(username, address, verified, role=User.Role.GUEST):
        user = User.objects.create_user(username=username, email=address, password=PASSWORD, role=role)
        EmailAddress.objects.create(user=user, email=address, verified=verified, primary=True)
        return user

    def _ask_for(self, address):
        self.client.post(reverse("account_email"), {"action_add": "", "email": address})
        self.assertEqual(mail.outbox[-1].to, [address])

    def _open_the_link(self, message=None):
        key = re.search(r"/accounts/confirm-email/([^/\s]+)/", (message or mail.outbox[-1]).body).group(1)
        return self.client.post(reverse("account_confirm_email", args=[key]), follow=True)

    def _addresses(self, user):
        rows = EmailAddress.objects.filter(user=user).order_by("email")
        return list(rows.values_list("email", "primary", "verified"))

    def _signs_in(self, address):
        self.client.logout()
        response = self.client.post(reverse("account_login"), {"login": address, "password": PASSWORD})
        return response.status_code == 302

    def test_until_the_new_address_is_confirmed_the_old_one_stays(self):
        self._ask_for("new@example.com")
        self.member.refresh_from_db()
        self.assertEqual(self.member.email, "old@example.com")
        self.assertIn(("old@example.com", True, True), self._addresses(self.member))
        self.assertTrue(self._signs_in("old@example.com"))

    def test_once_confirmed_the_new_address_replaces_the_old_one(self):
        self._ask_for("new@example.com")
        self._open_the_link()
        self.member.refresh_from_db()
        self.assertEqual(self.member.email, "new@example.com")
        self.assertEqual(self._addresses(self.member), [("new@example.com", True, True)])
        self.assertTrue(self._signs_in("new@example.com"))
        self.assertFalse(self._signs_in("old@example.com"))

    def test_a_link_sent_for_a_change_asked_for_again_confirms_nothing(self):
        self._ask_for("first@example.com")
        first = mail.outbox[-1]
        self._ask_for("second@example.com")
        self._open_the_link(first)
        self.member.refresh_from_db()
        self.assertEqual(self.member.email, "old@example.com")
        self.assertIn(("second@example.com", False, False), self._addresses(self.member))

    def test_a_change_cancelled_before_it_is_confirmed_leaves_the_old_address(self):
        self._ask_for("new@example.com")
        link = mail.outbox[-1]
        self.client.post(reverse("account_email"), {"action_remove": "", "email": "new@example.com"})
        self._open_the_link(link)
        self.member.refresh_from_db()
        self.assertEqual(self.member.email, "old@example.com")
        self.assertEqual(self._addresses(self.member), [("old@example.com", True, True)])

    def test_a_guest_who_mistyped_the_address_puts_it_right_and_becomes_a_participant(self):
        guest = self._member("typist", "typo@exampel.com", verified=False)
        self.client.force_login(guest)
        self._ask_for("right@example.com")
        self._open_the_link()
        guest.refresh_from_db()
        self.assertEqual(guest.email, "right@example.com")
        self.assertEqual(self._addresses(guest), [("right@example.com", True, True)])
        self.assertEqual(guest.role, User.Role.PARTICIPANT)

    def test_a_guest_waiting_for_the_new_address_sees_it_and_can_still_change_it_from_the_profile(self):
        # allauth clears an unconfirmed address as soon as another is asked for, so user.email is empty.
        guest = self._member("waiting", "typo@exampel.com", verified=False)
        self.client.force_login(guest)
        self._ask_for("rihgt@example.com")
        page = self.client.get(reverse("account_profile")).content.decode()
        self.assertIn("rihgt@example.com", page)
        self.assertIn(gettext("Waiting for confirmation"), page)
        url, label = re.escape(reverse("account_email")), re.escape(gettext("Change email"))
        self.assertRegex(page, rf'href="{url}"[^>]*>\s*{label}\s*</a>')

    def test_a_guest_a_service_gave_several_addresses_waits_for_the_one_asked_for_alone(self):
        """(#771 review) allauth dropped one: the profile, and the letter asked for again, went on with another."""
        for shown in ("first@example.com", "second@example.com"):
            with self.subTest(shown=shown):
                guest = User.objects.create_user(username=shown, email=shown, role=User.Role.GUEST)
                for address in ("first@example.com", "second@example.com"):
                    EmailAddress.objects.create(user=guest, email=address, primary=address == shown)
                self.client.force_login(guest)
                self._ask_for("third@example.com")
                guest.refresh_from_db()
                self.assertEqual((guest.email, self._addresses(guest)), ("", [("third@example.com", False, False)]))
                self.assertNotContains(self.client.get(reverse("account_profile")), shown)
                User.objects.filter(pk=guest.pk).update(last_mail_action_at=None)  # a minute later
                self.client.post(reverse("account_resend_confirmation"))
                self.assertEqual([letter.to for letter in mail.outbox[-2:]], [["third@example.com"]] * 2)

    def test_of_two_addresses_asked_for_at_once_the_later_one_waits(self):
        """(#773 review) Each request dropped the other's address, and none was left."""
        guest = self._member("twice", "typo@exampel.com", verified=False)
        self.client.force_login(guest)
        send = EmailAddress.send_confirmation

        def meanwhile(address, *args, **kwargs):
            with patch.object(EmailAddress, "send_confirmation", send):
                self._ask_for("later@example.com")  # as the first one's letter goes
            return send(address, *args, **kwargs)

        with patch.object(EmailAddress, "send_confirmation", meanwhile):
            self._ask_for("new@example.com")
        self.assertEqual(self._addresses(guest), [("later@example.com", False, False)])

    def test_a_guest_with_no_address_is_asked_for_one_where_a_letter_would_be_sent_again(self):
        """(#771 review) The button sent nothing, said nothing and left an empty address on file."""
        guest = User.objects.create_user(username="strava-7", role=User.Role.GUEST)
        self.client.force_login(guest)
        add, send = f'<a href="{reverse("account_email")}" class="btn btn-sm btn-danger">', "resend-btn"
        page = self.client.get(reverse("account_profile"))
        self.assertContains(page, add)
        self.assertNotContains(page, f'id="{send}"')
        self.assertRedirects(self.client.post(reverse("account_resend_confirmation")), reverse("account_email"))
        self.assertEqual((mail.outbox, self._addresses(guest)), ([], []))
        EmailAddress.objects.create(user=guest, email="", primary=True)  # left by the button before
        import_module("accounts.migrations.0038_empty_addresses").drop_empty_addresses(apps, None)
        self.assertContains(self.client.get(reverse("account_profile")), add)
        self._ask_for("new@example.com")
        self.assertEqual(self._addresses(guest), [("new@example.com", False, False)])

    def test_the_page_names_the_waiting_address_apart_from_the_field_for_another(self):
        EmailAddress.objects.create(user=self.member, email="new@example.com", verified=False, primary=False)
        for language in ("ru", "kk", "en"):
            with self.subTest(language=language):
                page = self.client.get(f"/{language}/accounts/email/").content.decode()
                labels = [" ".join(label.split()) for label in re.findall(r"<label[^>]*>(.*?)</label>", page, re.S)]
                self.assertEqual(len(labels), len(set(labels)), labels)

    def test_the_change_page_has_one_main_action(self):
        EmailAddress.objects.create(user=self.member, email="new@example.com", verified=False, primary=False)
        page = self.client.get(reverse("account_email")).content.decode()
        actions = [tag for tag in re.findall(r"<button\b[^>]*>", page) if 'name="action_' in tag]
        self.assertEqual(sum("btn-primary" in tag for tag in actions), 1, actions)

    def test_an_address_written_without_allauth_shows_and_changes_like_any_other(self):
        # createsuperuser and the admin keep no allauth record of the address (the owner's account is one);
        # allauth makes it, unconfirmed, as the page opens.
        owner = User.objects.create_user(
            username="boss", email="Boss@example.com", password=PASSWORD, role=User.Role.OWNER
        )
        self.client.force_login(owner)
        page = self.client.get(reverse("account_email")).content.decode()
        self.assertIn('value="boss@example.com"', page)
        self.assertNotIn(gettext("Warning:"), page)
        self._ask_for("new@example.com")
        self._open_the_link()
        owner.refresh_from_db()
        self.assertEqual(owner.email, "new@example.com")
        self.assertEqual(self._addresses(owner), [("new@example.com", True, True)])

    def _with_no_mail(self, act):
        """(#770 review) With the mail server down each step of a change answered with an error page."""
        down = patch("django.core.mail.backends.locmem.EmailBackend.send_messages", side_effect=OSError("no mail"))
        with down, self.assertLogs("accounts.adapters", "ERROR"):
            return act()

    @override_settings(CACHES=COUNTED)
    def test_a_letter_that_cannot_be_sent_is_said_not_to_have_gone_and_goes_when_asked_for_again(self):
        cache.clear()
        page = in_language(reverse("account_email"), "en")
        for asked in ("action_add", "action_send"):  # another address, and its letter again
            with self.subTest(asked):
                form = {asked: "", "email": "new@example.com"}
                answer = self._with_no_mail(lambda form=form: self.client.post(page, form, follow=True))
                self.assertContains(
                    answer, "Sorry, we could not send the confirmation email right now. Please try again later."
                )
                self.assertNotContains(answer, "Confirmation email sent to")
                self.assertIn(("new@example.com", False, False), self._addresses(self.member))
        self.client.post(page, {"action_send": "", "email": "new@example.com"})  # the mail server is back
        self.assertEqual([letter.to for letter in mail.outbox], [["new@example.com"]])

    def test_a_notice_that_cannot_be_sent_does_not_stop_the_change(self):
        self._ask_for("new@example.com")
        self._with_no_mail(self._open_the_link)
        self.assertEqual(self._addresses(self.member), [("new@example.com", True, True)])

    def test_nor_does_it_stop_a_change_being_cancelled(self):
        self._ask_for("new@example.com")
        cancel = {"action_remove": "", "email": "new@example.com"}
        self._with_no_mail(lambda: self.client.post(reverse("account_email"), cancel))
        self.assertEqual(self._addresses(self.member), [("old@example.com", True, True)])

    def test_an_address_another_account_confirmed_is_not_taken_over(self):
        other = self._member("owner-of-it", "taken@example.com", verified=True, role=User.Role.PARTICIPANT)
        self._ask_for("taken@example.com")
        self._open_the_link()
        self.member.refresh_from_db()
        self.assertEqual(self.member.email, "old@example.com")
        self.assertEqual(self._addresses(other), [("taken@example.com", True, True)])
