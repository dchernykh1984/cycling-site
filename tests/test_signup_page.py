"""The sign-up page introduces the other ways in with a whole sentence, in every language."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext


class TheButtonsNameTests(TestCase):
    def test_an_account_is_created_and_a_race_entered_under_two_names(self):
        # both were "Register": a newcomer meant one and pressed the other (the maintainer, 2026-12-24)
        for language in ("ru", "kk", "en"):
            with self.subTest(language=language), translation.override(language):
                named = gettext("Create account")
                self.assertNotEqual(named, gettext("Register"))
                address = reverse("account_signup")
                self.assertContains(self.client.get(reverse("calendar_list")), f"{named}</a>", count=2)  # menu, hint
                page = self.client.get(address)
                self.assertContains(page, named, count=5)  # the menu, the title twice, the heading, the form's own
                if language != "en":
                    self.assertNotEqual(named, "Create account", "no translation")


class OtherWaysInTests(TestCase):
    def test_the_other_ways_in_are_introduced_by_a_whole_sentence_in_each_language(self):
        for language in ("ru", "kk", "en"):
            with self.subTest(language=language), translation.override(language):
                # allauth's own heading: half a sentence in Russian, English on the Kazakh page
                theirs = gettext("Or use a third-party")
                ours = gettext("Or sign in with another service")
                page = self.client.get(reverse("account_signup"))
                self.assertContains(page, ours)
                self.assertNotContains(page, theirs)
                if language != "en":
                    self.assertNotEqual(ours, "Or sign in with another service", "no translation")

    def test_a_browser_built_into_another_app_is_told_that_google_turns_it_away(self):
        # a link in a chat opens in the chat's own browser, where Google answers "disallowed_useragent"
        android, iphone = "Mozilla/5.0 (Linux; Android 10; K", "Mozilla/5.0 (iPhone; CPU iPhone OS 27_2 like Mac OS X)"
        chrome, webkit = "AppleWebKit/537.36 (KHTML, like Gecko)", "AppleWebKit/605.1.15 (KHTML, like Gecko)"
        agents = {
            f"{android}; wv) {chrome} Version/4.0 Chrome/159.0.0.0 Mobile Safari/537.36": True,
            f"{iphone} {webkit} Mobile/15E148": True,
            f"{android}) {chrome} Chrome/159.0.0.0 Mobile Safari/537.36": False,
            f"{iphone} {webkit} Version/27.2 Mobile/15E148 Safari/604.1": False,
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:150.0) Gecko/20100101 Firefox/150.0": False,
        }
        said = gettext(
            "Google lets nobody sign in from a browser built into another app, such as a chat. Open this page in "
            "Chrome or Safari, or sign in another way."
        )
        for agent, told in agents.items():
            for name in ("account_login", "account_signup"):
                with self.subTest(agent=agent, page=name):
                    page = self.client.get(reverse(name), headers={"user-agent": agent})
                    self.assertContains(page, said, count=int(told))

    def test_the_profile_says_it_too_beside_the_button_that_connects_google(self):
        self.client.force_login(get_user_model().objects.create_user(username="rider", email="rider@example.com"))
        said = gettext(
            "Google lets nobody sign in from a browser built into another app, such as a chat: open this page in "
            "Chrome or Safari."
        )
        built_in = "Mozilla/5.0 (iPhone; CPU iPhone OS 27_2 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148"
        for agent, told in ((built_in, 1), (f"{built_in} Safari/604.1", 0)):
            with self.subTest(agent=agent):
                page = self.client.get(reverse("account_profile"), headers={"user-agent": agent})
                self.assertContains(page, said, count=told)
