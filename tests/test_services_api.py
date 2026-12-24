"""The profile's card of connected services through the API (the maintainer, 2026-12-05): what each service is to the
member, whose account is linked, and taking a linked sign-in back as the card's button does."""

from unittest import mock

from allauth.socialaccount.models import SocialAccount
from bs4 import BeautifulSoup
from django.test import Client, TestCase, override_settings

from accounts.models import User
from api.endpoints.content import DraftStatus
from api.endpoints.virtual_ride import LiveStatus
from api.router import api
from knowledge.models import DraftSubmission
from tests.test_virtual_ride_api import MemberClientMixin, _user
from tests.test_virtual_ride_intervals import _connected
from tests.test_virtual_ride_strava import ATHLETE, STRAVA_ON, _connect, _linked
from trainer import strava
from trainer.models import LiveRider, StravaConnection

SERVICES = "/api/v1/services/"


@override_settings(SOCIALACCOUNT_PROVIDERS=STRAVA_ON)
class ServicesCardApiTests(MemberClientMixin, TestCase):
    def setUp(self):
        self.user = _user("anna")
        self.client_m = self.member(self.user)

    def test_the_card_as_the_profile_shows_it(self):
        google = SocialAccount.objects.create(
            user=self.user, provider="google", uid="g1", extra_data={"email": "anna@example.com"}
        )
        _linked(self.user)  # a sign-in from before Strava's one connection: no rides
        body = self.client_m.get(SERVICES).json()
        self.assertEqual([p["id"] for p in body["providers"]], ["google", "github", "strava"])
        self.assertEqual(body["providers"][0]["accounts"], [{"id": google.pk, "label": "anna@example.com", "url": ""}])
        self.assertEqual(body["providers"][1], {"id": "github", "name": "GitHub", "accounts": [], "rides": None})
        strava_row = body["providers"][2]
        self.assertEqual(
            (strava_row["accounts"][0]["label"], strava_row["accounts"][0]["url"], strava_row["rides"]),
            ("Anna R", "https://www.strava.com/athletes/7", False),
        )
        self.assertEqual(body["intervals"], {"offered": True, "connected": False, "athlete": ""})
        self.assertTrue(body["can_disconnect"])
        _connect(self.user)
        self.assertTrue(self.client_m.get(SERVICES).json()["providers"][2]["rides"])

    def test_the_card_s_header_counts_the_services_connected_and_the_api_says_the_same(self):
        """A service once, however many of its accounts are linked; intervals.icu among them (the maintainer,
        2026-12-09)."""

        def count():
            page = BeautifulSoup(self.client_m.get("/en/accounts/profile/").content, "html.parser")
            badge = page.select_one("#services > summary .badge")
            return badge and badge.get_text(strip=True), self.client_m.get(SERVICES).json()["connected"]

        self.assertEqual(count(), (None, 0))  # nothing connected: no count
        for uid in ("g1", "g2"):  # two Google accounts: one service
            SocialAccount.objects.create(user=self.user, provider="google", uid=uid, extra_data={"email": f"{uid}@x"})
        _linked(self.user)  # Strava
        _connected(self.user)  # intervals.icu
        self.assertEqual(count(), ("3", 3))

    @override_settings(INTEGRATIONS_ENCRYPTION_KEY="")
    def test_where_the_site_cannot_keep_strava_s_grant_strava_only_signs_in(self):
        _linked(self.user)
        self.assertIsNone(self.client_m.get(SERVICES).json()["providers"][2]["rides"])
        self.client.force_login(self.user)
        page = self.client.get("/en/accounts/profile/").content.decode()
        row = page[page.index('id="service-strava"') :]
        self.assertIn("Sign-in to this site.", row[: row.index("</strong>") + 200])

    def test_the_card_s_schemas_keep_names_of_their_own_in_the_published_contract(self):
        # ninja merges schemas of one name: the card's intervals.icu once stood for the virtual ride's upload answer
        schemas = Client().get("/api/v1/openapi.json").json()["components"]["schemas"]
        self.assertEqual(set(schemas["IntervalsCardOut"]["properties"]), {"offered", "connected", "athlete"})
        self.assertIn("activity_url", schemas["IntervalsOut"]["properties"])

    def test_a_personal_token_reads_it_too(self):
        token = Client(HTTP_AUTHORIZATION=f"Bearer {self.user.api_token}")
        self.assertEqual(token.get(SERVICES).status_code, 200)

    def test_a_linked_sign_in_is_taken_back(self):
        google = SocialAccount.objects.create(user=self.user, provider="google", uid="g1")
        self.assertEqual(self.client_m.delete(f"{SERVICES}accounts/{google.pk}").status_code, 204)
        self.assertFalse(SocialAccount.objects.exists())

    @mock.patch("trainer.strava.requests.post")
    def test_strava_s_sign_in_takes_its_grant_for_the_rides_with_it(self, post):
        account = _linked(self.user)
        _connect(self.user)
        self.assertEqual(self.client_m.delete(f"{SERVICES}accounts/{account.pk}").status_code, 204)
        self.assertFalse(StravaConnection.objects.exists())
        self.assertEqual(post.call_args.args, (strava.REVOKE_URL,))

    def test_the_only_way_in_stays(self):
        account = _linked(self.user, ATHLETE)
        User.objects.filter(pk=self.user.pk).update(email="")
        answer = self.client_m.delete(f"{SERVICES}accounts/{account.pk}")
        self.assertEqual(answer.status_code, 409)
        self.assertTrue(SocialAccount.objects.filter(pk=account.pk).exists())

    def test_another_member_s_sign_in_is_not_found(self):
        theirs = SocialAccount.objects.create(user=_user("boris"), provider="google", uid="g2")
        self.assertEqual(self.client_m.delete(f"{SERVICES}accounts/{theirs.pk}").status_code, 404)
        self.assertTrue(SocialAccount.objects.filter(pk=theirs.pk).exists())

    def test_a_guest_reaches_none_of_it(self):
        self.assertEqual(Client().get(SERVICES).status_code, 401)
        self.assertEqual(Client().delete(f"{SERVICES}accounts/1").status_code, 401)
        unconfirmed = self.member(_user("guest", role=User.Role.GUEST))
        self.assertEqual(unconfirmed.get(SERVICES).status_code, 401)


def test_no_two_schemas_of_the_api_share_a_name():
    # ninja merges schemas of one name in the published contract, so one stands for the other there (review, #712:
    # Training's workouts and records once stood for the virtual ride's, an event's photo album for the gallery's)
    told: dict[str, dict] = {}
    alike = set()
    for _prefix, router in api._routers:
        for view in router.path_operations.values():
            for operation in view.operations:
                for model in (*operation.models, *operation.response_models.values()):
                    if not hasattr(model, "model_json_schema"):
                        continue
                    for name, schema in model.model_json_schema().get("$defs", {}).items():
                        if told.setdefault(name, schema) != schema:
                            alike.add(name)
    assert not alike, f"schemas of one name: {sorted(alike)}"


def test_an_enum_the_api_names_apart_keeps_its_model_s_values():
    assert {status.value for status in LiveStatus} == set(LiveRider.Status.values)
    assert {status.value for status in DraftStatus} == set(DraftSubmission.Status.values)
