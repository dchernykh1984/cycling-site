"""The FinishProtocolGenerator config of an event's virtual race (trainer.fpg; the maintainer, 2026-12-03): beside the
event's timing token, to those who see the token, on the page and through the API; set to read the race's timing from
the site with the token and to publish its protocols there."""

import datetime
import uuid

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import override as translation_override

from accounts.models import User
from calendar_app.models import Competition
from trainer import fpg
from trainer.models import GroupRide

TOKEN = uuid.UUID("12345678-1234-5678-1234-567812345678")
#: the event's Russian name
RU_NAME = "\u0412\u0438\u0440\u0442\u0443\u0430\u043b\u044c\u043d\u0430\u044f \u0433\u043e\u043d\u043a\u0430"


def _member(name: str, role: str = User.Role.ORGANIZER) -> User:
    user = User.objects.create_user(username=name, email=f"{name}@example.com", password="pw", role=role)
    user.api_token = uuid.uuid4()
    user.save(update_fields=["api_token"])
    return user


class FpgConfigTestCase(TestCase):
    def setUp(self):
        self.owner = _member("fpg-owner")
        self.event = Competition.objects.create(
            title_ru=RU_NAME,
            title_en="Virtual race",
            date_start=datetime.date(2026, 12, 20),
            status=Competition.Status.APPROVED,
            submitted_by=self.owner,
            upload_token=TOKEN,
        )
        self.race = GroupRide.objects.create(
            route="granfondo",
            route_name="Granfondo 2026",
            host=self.owner,
            start_at=timezone.now() + datetime.timedelta(days=1),
            competition=self.event,
            controls=[1200, 5400],
        )


class ConfigTextTests(FpgConfigTestCase):
    def test_the_config_reads_the_race_from_the_site_and_publishes_there(self):
        text = fpg.config(self.event, "https://example.com", "en")
        lines = text.splitlines()
        self.assertEqual((lines[0], lines[-1]), (fpg.HEADER, fpg.END))
        fields = dict(line.split("=", 1) for line in lines[1:-1])
        self.assertEqual(
            fields,
            {
                "RaceName": "Virtual race",
                "RaceDate": "20.12.2026",
                "RacePlace": "Granfondo 2026",
                "RaceType": "Mass/Splitted",
                "StartListSource": "Get data from site",
                "GroupTimesSource": "Get data from site",
                "FinishTimesSource": "Get data from site",
                "RemotePointsSource": "Get data from site",
                "NRemotePoints": "2",
                "HttpSiteUrl": "https://example.com",
                "HttpUploadToken": str(TOKEN),
                "HttpIsLive": "1",
                "HttpGroupsAction": "Upload",
                "HttpAbsoluteAction": "Upload",
                "HttpProtocolFormat": "HTML + Data",
                "ProtocolLanguage": "en",
            },
        )

    def test_the_name_comes_in_the_language_asked_for_and_on_one_line(self):
        self.assertIn(f"RaceName={RU_NAME}\n", fpg.config(self.event, "https://example.com", "ru"))
        self.event.title_en = "Virtual\nrace"
        self.assertIn("RaceName=Virtual race\n", fpg.config(self.event, "https://example.com", "en"))

    def test_offered_only_for_an_event_with_a_token_and_a_race(self):
        self.assertTrue(fpg.offered(self.event))
        GroupRide.objects.filter(pk=self.race.pk).update(cancelled=True)
        self.assertFalse(fpg.offered(self.event))
        GroupRide.objects.filter(pk=self.race.pk).update(cancelled=False, kind=GroupRide.Kind.RIDE)
        self.assertFalse(fpg.offered(self.event))
        GroupRide.objects.filter(pk=self.race.pk).update(kind=GroupRide.Kind.RACE)
        self.event.upload_token = None
        self.assertFalse(fpg.offered(self.event))


class PageTests(FpgConfigTestCase):
    def test_the_owner_downloads_it_beside_the_token(self):
        self.client.force_login(self.owner)
        url = reverse("competition_fpg_config", args=[self.event.pk])
        page = self.client.get(reverse("competition_detail", args=[self.event.pk]))
        self.assertContains(page, f'href="{url}"')
        self.assertContains(page, gettext("Download the FinishProtocolGenerator config"))
        answer = self.client.get(url)
        self.assertEqual(answer.status_code, 200)
        self.assertEqual(answer["Content-Type"], "text/plain; charset=utf-8")
        self.assertIn('filename="fpg_info.txt"', answer["Content-Disposition"])
        self.assertIn("no-store", answer["Cache-Control"])
        self.assertIn(f"HttpUploadToken={TOKEN}", answer.content.decode())

    def test_others_neither_see_nor_get_it(self):
        self.client.force_login(_member("fpg-stranger", User.Role.PARTICIPANT))
        page = self.client.get(reverse("competition_detail", args=[self.event.pk]))
        self.assertNotContains(page, reverse("competition_fpg_config", args=[self.event.pk]))
        self.assertEqual(self.client.get(reverse("competition_fpg_config", args=[self.event.pk])).status_code, 403)

    def test_an_event_without_a_virtual_race_offers_none(self):
        GroupRide.objects.filter(pk=self.race.pk).update(competition=None)
        self.client.force_login(self.owner)
        page = self.client.get(reverse("competition_detail", args=[self.event.pk]))
        self.assertNotContains(page, reverse("competition_fpg_config", args=[self.event.pk]))
        self.assertEqual(self.client.get(reverse("competition_fpg_config", args=[self.event.pk])).status_code, 404)

    def test_the_page_s_language_names_the_event(self):
        self.client.force_login(self.owner)
        with translation_override("ru"):
            url = reverse("competition_fpg_config", args=[self.event.pk])
        self.assertIn(f"RaceName={RU_NAME}", self.client.get(url).content.decode())


class ApiTests(FpgConfigTestCase):
    def _get(self, user, lang="en"):
        headers = {"Authorization": f"Bearer {user.api_token}"} if user else {}
        return self.client.get(f"/api/v1/competitions/{self.event.pk}/fpg-config", {"lang": lang}, headers=headers)

    def test_the_owner_gets_the_same_config_through_the_api(self):
        answer = self._get(self.owner)
        self.assertEqual(answer.status_code, 200)
        self.assertEqual(answer.content.decode(), fpg.config(self.event, "http://testserver", "en"))

    def test_others_and_the_signed_out_do_not(self):
        self.assertEqual(self._get(_member("fpg-api-stranger", User.Role.PARTICIPANT)).status_code, 403)
        self.assertEqual(self._get(None).status_code, 401)

    def test_an_event_without_a_token_has_none(self):
        Competition.objects.filter(pk=self.event.pk).update(upload_token=None)
        self.assertEqual(self._get(self.owner).status_code, 404)
