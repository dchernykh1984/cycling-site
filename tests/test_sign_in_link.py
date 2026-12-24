"""The header's "Log in" leads back to the page it was pressed on.

It led to the home page, so a reader who signed in to enter a race had to find the race again.
"""

import datetime
from urllib.parse import quote

from allauth.account.models import EmailAddress
from django.test import TestCase

from accounts.models import User
from calendar_app.models import Competition


class SignInLinkTests(TestCase):
    def setUp(self):
        self.event = Competition.objects.create(
            title_ru="Race", date_start=datetime.date(2027, 5, 1), status=Competition.Status.APPROVED
        )

    def _link(self, page):
        return f'href="/ru/accounts/login/?next={quote(page, safe="")}"'

    def test_the_link_names_the_page_it_is_on_with_its_filters(self):
        for page in (f"/ru/calendar/{self.event.pk}/", "/ru/calendar/list/?period=weekend&location=1"):
            with self.subTest(page=page):
                html = self.client.get(page).content.decode()
                self.assertIn(self._link(page).replace("&", "&amp;"), html)

    def test_an_account_page_sends_no_page_back(self):
        html = self.client.get("/ru/accounts/signup/").content.decode()
        self.assertIn('href="/ru/accounts/login/"', html)
        self.assertNotIn("/ru/accounts/login/?next=", html)

    def test_signing_in_from_the_link_returns_to_the_page(self):
        user = User.objects.create_user(
            username="rider", email="rider@example.com", password="Pass-12345!", role=User.Role.PARTICIPANT
        )
        EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
        page = f"/ru/calendar/{self.event.pk}/"
        response = self.client.post(
            f"/ru/accounts/login/?next={quote(page, safe='')}", {"login": user.email, "password": "Pass-12345!"}
        )
        self.assertEqual(response["Location"], page)


class ButtonAfterTheSessionTests(TestCase):
    """A star, a comment or a form sent once the session had ended: its own address opens nothing."""

    def setUp(self):
        event = Competition.objects.create(
            title_ru="Race", date_start=datetime.date(2027, 5, 1), status=Competition.Status.APPROVED
        )
        self.page = f"/ru/calendar/{event.pk}/"

    def _sent_to(self, address, page=None):
        return self.client.post(address, headers={"referer": page} if page else {})["Location"]

    def _sign_in(self, page):
        return f"/ru/accounts/login/?next={quote(page)}"

    def test_it_leads_back_to_the_page_it_stood_on(self):
        for button in ("favorite/toggle/", "comments/add/", "report/"):
            with self.subTest(button=button):
                sent = self._sent_to(self.page + button, f"http://testserver{self.page}")
                self.assertEqual(sent, self._sign_in(self.page))
        form = "/ru/calendar/submit/?new=1&date=2027-05-01"
        self.assertEqual(self._sent_to("/ru/calendar/submit/", f"http://testserver{form}"), self._sign_in(form))

    def test_a_page_of_another_site_is_not_gone_back_to(self):
        button = self.page + "favorite/toggle/"
        for page in (
            None,
            "http://elsewhere.example/ru/",
            "javascript:alert(1)",
            "http://testserver@elsewhere.example/",
        ):
            with self.subTest(page=page):
                self.assertEqual(self._sent_to(button, page), self._sign_in(button))

    def test_the_page_opens_once_signed_in(self):
        user = User.objects.create_user("rider", "rider@example.com", "Pass-12345!", role=User.Role.PARTICIPANT)
        EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
        sign_in = self._sent_to(self.page + "favorite/toggle/", f"http://testserver{self.page}")
        response = self.client.post(sign_in, {"login": user.email, "password": "Pass-12345!"}, follow=True)
        self.assertEqual((response.status_code, response.request["PATH_INFO"]), (200, self.page))
