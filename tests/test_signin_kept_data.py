"""A linked sign-in keeps only what the site uses of the profile its service sends, as the privacy page says (the
maintainer, 2026-12-03): Strava's athlete id and name, Google's identifier, address and name, GitHub's identifier,
login, name and page. Every save keeps it so (accounts.signals); migrations 0033 and 0034 trimmed the links made
before."""

from allauth.socialaccount.models import SocialAccount
from django.db import connection as db
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.utils.translation import gettext
from django.utils.translation import override as translation_override

from accounts.models import User

#: what Strava's /athlete answers with, a sign-in's whole public profile
PROFILE = {
    "id": 777,
    "firstname": "Other",
    "lastname": "Rider",
    "username": "other",
    "city": "Almaty",
    "country": "Kazakhstan",
    "sex": "M",
    "bio": "rides a lot",
    "profile": "https://example.com/large.jpg",
}
KEPT = {"id": 777, "firstname": "Other", "lastname": "Rider"}
SOCIAL = ("socialaccount", "0006_alter_socialaccount_extra_data")  # in the state too: no ancestor of accounts'
BEFORE = [("accounts", "0032_role_names"), SOCIAL]
TRIMMED = [("accounts", "0033_strava_signin_keeps_id_and_name"), SOCIAL]
ALL_TRIMMED = [("accounts", "0034_google_github_signin_keep_what_is_used"), SOCIAL]
GOOGLE = {
    "sub": "g1",
    "email": "other@example.com",
    "email_verified": True,
    "name": "Other Rider",
    "given_name": "Other",
    "family_name": "Rider",
    "picture": "https://example.com/photo.jpg",
    "iss": "https://accounts.google.com",
    "aud": "client",
    "exp": 1,
}
GOOGLE_KEPT = {"sub": "g1", "email": "other@example.com", "name": "Other Rider"}
GITHUB = {
    "id": 5,
    "login": "other",
    "name": "Other Rider",
    "html_url": "https://github.com/other",
    "bio": "codes",
    "company": "Somewhere",
    "location": "Almaty",
    "followers": 3,
    "avatar_url": "https://example.com/a.png",
}
GITHUB_KEPT = {"id": 5, "login": "other", "name": "Other Rider", "html_url": "https://github.com/other"}


def _member(name: str) -> User:
    return User.objects.create_user(username=name, email=f"{name}@example.com", password="pw")


class KeptOnSaveTests(TestCase):
    def test_a_strava_link_keeps_the_athlete_s_id_and_name_only(self):
        account = SocialAccount.objects.create(user=_member("a"), provider="strava", uid="777", extra_data=PROFILE)
        account.refresh_from_db()
        self.assertEqual(account.extra_data, KEPT)

    def test_a_sign_in_that_writes_the_whole_profile_again_keeps_only_them_too(self):
        # allauth writes the provider's answer over the link at every sign-in, and saves it
        account = SocialAccount.objects.create(user=_member("b"), provider="strava", uid="777", extra_data={})
        account.extra_data = dict(PROFILE)
        account.save()
        account.refresh_from_db()
        self.assertEqual(account.extra_data, KEPT)

    def test_google_and_github_keep_the_identifier_the_name_and_what_the_card_shows(self):
        member = _member("c")
        google = SocialAccount.objects.create(user=member, provider="google", uid="g1", extra_data=GOOGLE)
        github = SocialAccount.objects.create(user=member, provider="github", uid="5", extra_data=GITHUB)
        google.refresh_from_db()
        github.refresh_from_db()
        self.assertEqual((google.extra_data, github.extra_data), (GOOGLE_KEPT, GITHUB_KEPT))

    def test_a_provider_the_setting_does_not_name_keeps_allauth_s_answer(self):
        answer = {"id": "x", "bio": "kept as it came"}
        account = SocialAccount.objects.create(user=_member("e"), provider="made_up", uid="x", extra_data=answer)
        account.refresh_from_db()
        self.assertEqual(account.extra_data, answer)

    def test_the_privacy_page_says_what_is_kept(self):
        with translation_override("ru"):
            said = gettext(
                "<strong>Sign-in through Google, GitHub or Strava.</strong> If you use one of these buttons, the "
                "service sends us its profile of you, of which we keep only your identifier with it and your name -- "
                "from Google also your email address, from GitHub also your login and the address of your profile "
                "there -- to create or sign in to your account and to show in your profile which account is linked. "
                "From Strava we keep your athlete identifier and name; signing in with Strava is also its connection "
                "for your virtual rides, described under Virtual rides below."
            )
        self.assertIn("Strava", said)
        self.assertNotIn("Sign-in through", said)  # translated, not the English fallback
        self.assertContains(self.client.get("/ru/privacy/"), said, html=True)


class TrimmingMigrationTests(TransactionTestCase):
    """The links made before: trimmed to the id and the name, Google's and GitHub's left as they were."""

    def migrate(self, target):
        executor = MigrationExecutor(db)
        executor.migrate(target)
        self.apps = executor.loader.project_state(target).apps  # the models as the schema stands at the target
        return self.apps.get_model("socialaccount", "SocialAccount")

    def member(self, name):
        """A member as the schema stands at the target: a column a later migration adds is not there yet."""
        return self.apps.get_model("accounts", "User").objects.create(username=name, email=f"{name}@example.com")

    def migrate_to_latest(self):
        """Every app at its latest migration again: a later test on this worker meets the whole schema."""
        executor = MigrationExecutor(db)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_a_strava_link_made_before_keeps_the_id_and_the_name_only(self):
        try:
            accounts = self.migrate(BEFORE)
            user = self.member("d")
            accounts.objects.create(user_id=user.pk, provider="strava", uid="777", extra_data=PROFILE)
            github = {"id": 5, "login": "other", "bio": "codes"}
            accounts.objects.create(user_id=user.pk, provider="github", uid="5", extra_data=github)
            accounts = self.migrate(TRIMMED)
            self.assertEqual(accounts.objects.get(provider="strava").extra_data, KEPT)
            self.assertEqual(accounts.objects.get(provider="github").extra_data, github)
        finally:
            self.migrate_to_latest()

    def test_google_and_github_links_made_before_keep_what_the_site_uses(self):
        try:
            accounts = self.migrate(TRIMMED)
            user = self.member("f")
            accounts.objects.create(user_id=user.pk, provider="google", uid="g1", extra_data=GOOGLE)
            accounts.objects.create(user_id=user.pk, provider="github", uid="5", extra_data=GITHUB)
            accounts = self.migrate(ALL_TRIMMED)
            self.assertEqual(accounts.objects.get(provider="google").extra_data, GOOGLE_KEPT)
            self.assertEqual(accounts.objects.get(provider="github").extra_data, GITHUB_KEPT)
        finally:
            self.migrate_to_latest()
