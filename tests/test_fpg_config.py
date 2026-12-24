"""The FinishProtocolGenerator config of an event with registration on the site (protocols.fpg; the maintainer,
2026-12-03): beside the event's timing token, to an organizer or above who sees the token, on the page and through the
API. It names the event, sets the options every race takes and the column headers in the page's language, and
publishes the protocols here; a virtual race's reads its timing from the site, another event's data files stay on the
referee's disk."""

import datetime
import uuid

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext, pgettext
from django.utils.translation import override as translation_override

from accounts.models import User
from calendar_app.models import Competition
from locations.models import add_location_child
from protocols import fpg
from tracking.models import EventTracking
from trainer.models import GroupRide

TOKEN = uuid.UUID("12345678-1234-5678-1234-567812345678")
#: the hints under the button: a virtual race's, and another event's
VIRTUAL_HINT = (
    "For the virtual race: open it in the latest FinishProtocolGenerator with Load Race Info from file. It reads the "
    "start list and the times from the site and publishes its protocols here."
)
LOCAL_HINT = (
    "Open it in the latest FinishProtocolGenerator with Load Race Info from file: the event's name and date, the "
    "token, the options and the column headers in this page's language. It reads the data files from your computer "
    "and publishes the protocols here."
)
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


def _fields(text: str) -> dict[str, str]:
    lines = text.splitlines()
    assert (lines[0], lines[-1]) == (fpg.HEADER, fpg.END), lines
    return dict(line.split("=", 1) for line in lines[1:-1])


class ConfigTextTests(FpgConfigTestCase):
    def test_a_virtual_race_s_config_reads_the_race_from_the_site_and_publishes_there(self):
        fields = _fields(fpg.config(self.event, "https://example.com", "en"))
        self.assertEqual(
            {key: fields[key] for key in (*fpg.SOURCES, "RaceName", "RaceDate", "RacePlace", "RaceType")},
            {
                "RaceName": "Virtual race",
                "RaceDate": "20.12.2026",
                "RacePlace": "Granfondo 2026",
                "RaceType": "Mass/Splitted",
                "StartListSource": "Get data from site",
                "GroupTimesSource": "Get data from site",
                "FinishTimesSource": "Get data from site",
                "RemotePointsSource": "Get data from site",
            },
        )
        self.assertEqual(fields["NRemotePoints"], "2")

    def test_it_publishes_the_protocols_here_live_with_the_event_s_token(self):
        fields = _fields(fpg.config(self.event, "https://example.com", "en"))
        self.assertEqual(
            {key: value for key, value in fields.items() if key.startswith("Http") or key == "ProtocolLanguage"},
            {
                "HttpSiteUrl": "https://example.com",
                "HttpUploadToken": str(TOKEN),
                "HttpIsLive": "1",
                "HttpGroupsAction": "Upload",
                "HttpAbsoluteAction": "Upload",
                "HttpProtocolFormat": "HTML + Data",
                "ProtocolLanguage": "en",
            },
        )

    def test_its_options_count_and_print_every_dnf_dns_and_dsq_and_refresh_every_30_seconds(self):
        fields = _fields(fpg.config(self.event, "https://example.com", "en"))
        options = {
            "MinimalTimeForLap": "3",
            "TimeLimit": "0",
            "PrintDNF": "1",
            "PrintDNS": "1",
            "PrintDSQ": "1",
            "DisableDNF": "0",
            "DisableDNS": "0",
            "DisableDSQ": "0",
            "AutoRefreshEnabled": "1",
            "AutoRefreshInterval": "30",
            "CheckLapsDifference": "0",
        }
        self.assertEqual({key: fields[key] for key in options}, options)

    def test_the_column_headers_come_in_the_language_asked_for(self):
        fields = _fields(fpg.config(self.event, "https://example.com", "kk"))
        with translation_override("kk"):
            self.assertEqual(
                (fields["PlaceLabel"], fields["IdLabel"], fields["NameLabel"], fields["GroupLabel"], fields["LapName"]),
                (
                    pgettext("protocol", "Place"),
                    gettext("Bib"),
                    gettext("Full name"),
                    gettext("Category"),
                    pgettext("protocol", "Lap"),
                ),
            )
            self.assertNotEqual(fields["PlaceLabel"], "Place")
            self.assertEqual(fields["AdditionalInfoLabel"], gettext("Additional info"))
        self.event.additional_info_label = "Bike"
        self.assertEqual(_fields(fpg.config(self.event, "https://example.com", "kk"))["AdditionalInfoLabel"], "Bike")

    def test_it_leaves_the_race_s_modes_and_files_to_the_referee(self):
        fields = _fields(fpg.config(self.event, "https://example.com", "en"))
        for key in ("StartProtocol", "FinishTime", "GroupProtocol", "AbsoluteProtocol", "ShowPlace", "ShowLapTimes"):
            self.assertNotIn(key, fields)

    def test_the_name_comes_in_the_language_asked_for_and_on_one_line(self):
        self.assertIn(f"RaceName={RU_NAME}\n", fpg.config(self.event, "https://example.com", "ru"))
        self.event.title_en = "Virtual\nrace"
        self.assertIn("RaceName=Virtual race\n", fpg.config(self.event, "https://example.com", "en"))

    def test_offered_only_for_an_event_with_a_token_and_a_virtual_race_or_registration(self):
        self.assertTrue(fpg.offered(self.event))
        GroupRide.objects.filter(pk=self.race.pk).update(cancelled=True)
        self.assertFalse(fpg.offered(self.event))
        GroupRide.objects.filter(pk=self.race.pk).update(cancelled=False, kind=GroupRide.Kind.RIDE)
        self.assertFalse(fpg.offered(self.event))
        self.event.registration_enabled = True
        self.assertTrue(fpg.offered(self.event))
        # registration closed again: the event took its riders' entries here all the same
        self.event.registration_enabled, self.event.registration_mode_locked = False, True
        self.assertTrue(fpg.offered(self.event))
        GroupRide.objects.filter(pk=self.race.pk).update(kind=GroupRide.Kind.RACE)
        self.event.upload_token = None
        self.assertFalse(fpg.offered(self.event))


class RegistrationEventTests(TestCase):
    """An event that takes its riders' entries here and has no virtual race."""

    def setUp(self):
        self.owner = _member("fpg-organizer")
        country = add_location_child(None, name="Kazakhstan", name_ru="Kazakhstan")
        region = add_location_child(country, name="Almaty region", name_ru="Almaty region")
        city = add_location_child(region, name="Almaty", name_ru="Almaty")
        venue = add_location_child(city, name="Medeu", name_ru="Medeu")
        # a race over the whole region hangs on its stand-ins, which name nothing
        anywhere = add_location_child(region, name="Other city", name_ru="Other city", is_hidden=True)
        self.region_wide = add_location_child(anywhere, name="Other location", name_ru="Other location", is_hidden=True)
        self.event = Competition.objects.create(
            title_en="Medeu hill climb",
            date_start=datetime.date(2027, 5, 9),
            status=Competition.Status.APPROVED,
            submitted_by=self.owner,
            upload_token=TOKEN,
            location=venue,
            registration_enabled=True,
        )

    def test_its_data_files_stay_on_the_referee_s_disk_and_its_place_is_its_start(self):
        fields = _fields(fpg.config(self.event, "https://example.com", "en"))
        self.assertEqual({fields[key] for key in fpg.SOURCES}, {"Use local data"})
        self.assertEqual((fields["RaceName"], fields["RaceDate"]), ("Medeu hill climb", "09.05.2027"))
        self.assertEqual(fields["RacePlace"], "Medeu, Almaty")
        Competition.objects.filter(pk=self.event.pk).update(location=self.region_wide)
        region_wide = Competition.objects.get(pk=self.event.pk)
        self.assertEqual(_fields(fpg.config(region_wide, "", "en"))["RacePlace"], "Almaty region, Kazakhstan")
        self.assertEqual((fields["HttpUploadToken"], fields["HttpGroupsAction"]), (str(TOKEN), "Upload"))
        # the race's type and its control points are the referee's to set
        self.assertNotIn("RaceType", fields)
        self.assertNotIn("NRemotePoints", fields)

    def test_its_owner_downloads_it_with_its_own_hint(self):
        self.client.force_login(self.owner)
        page = self.client.get(reverse("competition_detail", args=[self.event.pk]))
        self.assertContains(page, reverse("competition_fpg_config", args=[self.event.pk]))
        self.assertContains(page, gettext(LOCAL_HINT))
        self.assertNotContains(page, gettext(VIRTUAL_HINT))
        answer = self.client.get(reverse("competition_fpg_config", args=[self.event.pk]))
        self.assertIn("StartListSource=Use local data", answer.content.decode())

    def test_timed_by_tracks_its_owner_is_reminded_to_set_the_race_s_own_minimal_lap(self):
        self.client.force_login(self.owner)
        url = reverse("competition_detail", args=[self.event.pk])
        self.assertNotContains(self.client.get(url), 'id="fpg-minimal-lap"')
        EventTracking.objects.create(competition=self.event, enabled=True)
        reminder = self.client.get(url).content.decode().partition('id="fpg-minimal-lap">')[2].partition("</div>")[0]
        self.assertIn("Minimal lap time", reminder)
        self.assertIn(f" {fpg.MINIMAL_LAP_S} ", reminder)

    def test_an_event_without_registration_here_offers_none(self):
        Competition.objects.filter(pk=self.event.pk).update(registration_enabled=False)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("competition_fpg_config", args=[self.event.pk])).status_code, 404)


class PageTests(FpgConfigTestCase):
    def test_the_owner_downloads_it_beside_the_token(self):
        self.client.force_login(self.owner)
        url = reverse("competition_fpg_config", args=[self.event.pk])
        page = self.client.get(reverse("competition_detail", args=[self.event.pk]))
        self.assertContains(page, f'href="{url}"')
        self.assertContains(page, gettext("Download the FinishProtocolGenerator config"))
        self.assertContains(page, gettext(VIRTUAL_HINT))
        self.assertNotContains(page, gettext(LOCAL_HINT))
        answer = self.client.get(url)
        self.assertEqual(answer.status_code, 200)
        self.assertEqual(answer["Content-Type"], "text/plain; charset=utf-8")
        self.assertIn('filename="fpg_info.txt"', answer["Content-Disposition"])
        self.assertIn("no-store", answer["Cache-Control"])
        self.assertIn(f"HttpUploadToken={TOKEN}", answer.content.decode())

    def test_a_participant_who_wrote_the_event_sees_the_token_but_gets_no_config(self):
        author = _member("fpg-participant", User.Role.PARTICIPANT)
        Competition.objects.filter(pk=self.event.pk).update(submitted_by=author)
        self.client.force_login(author)
        page = self.client.get(reverse("competition_detail", args=[self.event.pk]))
        self.assertContains(page, str(TOKEN))
        self.assertNotContains(page, reverse("competition_fpg_config", args=[self.event.pk]))
        self.assertEqual(self.client.get(reverse("competition_fpg_config", args=[self.event.pk])).status_code, 403)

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
