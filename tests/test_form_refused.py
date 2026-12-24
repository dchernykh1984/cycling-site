"""A form the site refused for its token (cycling_site.csrf): signing in, in another tab, gives the browser a new one,
and a form opened before it was answered with a bare "403 Forbidden" (audit, 2026-12-24)."""

import re

from django.test import Client, TestCase

ADDRESS = "/en/accounts/login/"
FORM = {"login": "a@example.com", "password": "x"}


class RefusedFormTests(TestCase):
    def setUp(self):
        self.browser = Client(enforce_csrf_checks=True)

    def _refused(self, **headers):
        answer = self.browser.post(ADDRESS, FORM | {"csrfmiddlewaretoken": "a" * 64}, headers=headers)
        self.assertEqual(answer.status_code, 403)
        self.assertContains(answer, "The form was not sent", status_code=403)
        self.assertContains(answer, 'class="navbar', status_code=403)  # the site's own page, its menu on it
        return re.sub(r"\s+", " ", answer.text)

    def test_a_form_older_than_the_sign_in_says_so_and_leads_back_to_its_page(self):
        self.browser.get(ADDRESS)
        page = self._refused(referer="http://testserver/en/calendar/submit/?date=2027-01-01")
        self.assertIn("Most likely you have signed in again since this page was opened.", page)
        self.assertIn('<a href="http://testserver/en/calendar/submit/?date=2027-01-01" class="btn btn-primary">', page)

    def test_a_browser_that_keeps_no_cookies_is_told_so(self):
        page = self._refused()
        self.assertIn("Your browser keeps no cookies of this site", page)
        self.assertNotIn("signed in again", page)

    def test_another_site_s_page_is_not_led_back_to(self):
        self.browser.get(ADDRESS)
        self.assertNotIn("elsewhere.example", self._refused(referer="https://elsewhere.example/form"))
