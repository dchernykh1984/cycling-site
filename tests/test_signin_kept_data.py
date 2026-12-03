"""A linked Strava sign-in keeps only the athlete's id and name of the public profile Strava sends, as the privacy page
says (the maintainer, 2026-12-03): every save keeps it so (accounts.signals), and migration 0033 trimmed the links made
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

    def test_a_provider_the_setting_does_not_name_keeps_allauth_s_answer(self):
        answer = {"sub": "g", "email": "other@example.com", "name": "Other Rider"}
        account = SocialAccount.objects.create(user=_member("c"), provider="google", uid="g", extra_data=answer)
        account.refresh_from_db()
        self.assertEqual(account.extra_data, answer)

    def test_the_privacy_page_says_what_is_kept(self):
        with translation_override("ru"):
            said = gettext(
                "<strong>Sign-in through Google, GitHub or Strava.</strong> If you use one of these buttons, we "
                "receive only your identifier with that service and your name, which we use to create or sign in to "
                "your account. Strava sends us your public profile, of which we keep your athlete identifier and name "
                "only: we do not request access to your activities, routes, segments or any training data, and we "
                "never see them."
            )
        self.assertIn("Strava", said)
        self.assertNotIn("Sign-in through", said)  # translated, not the English fallback
        self.assertContains(self.client.get("/ru/privacy/"), said, html=True)


class TrimmingMigrationTests(TransactionTestCase):
    """The links made before: trimmed to the id and the name, Google's and GitHub's left as they were."""

    def migrate(self, target):
        executor = MigrationExecutor(db)
        executor.migrate(target)
        return executor.loader.project_state(target).apps.get_model("socialaccount", "SocialAccount")

    def migrate_to_latest(self):
        """Every app at its latest migration again: a later test on this worker meets the whole schema."""
        executor = MigrationExecutor(db)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_a_strava_link_made_before_keeps_the_id_and_the_name_only(self):
        try:
            accounts = self.migrate(BEFORE)
            user = _member("d")
            accounts.objects.create(user_id=user.pk, provider="strava", uid="777", extra_data=PROFILE)
            github = {"id": 5, "login": "other", "bio": "codes"}
            accounts.objects.create(user_id=user.pk, provider="github", uid="5", extra_data=github)
            accounts = self.migrate(TRIMMED)
            self.assertEqual(accounts.objects.get(provider="strava").extra_data, KEPT)
            self.assertEqual(accounts.objects.get(provider="github").extra_data, github)
        finally:
            self.migrate_to_latest()
