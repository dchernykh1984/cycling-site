"""The "Virtual ride" tab: the trainer page in the site's frame, linked from the navbar in every skin."""

import json
import os
import re
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs

from django.conf import settings
from django.contrib.staticfiles import finders
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.translation import gettext
from django.utils.translation import override as translation_override

from accounts.models import User
from cycling_site import skins
from registrations.tests import make_user
from tests import trainer_page
from trainer.views import GATHER_MAX_LENGTH


class VirtualRideTests(TestCase):
    def test_the_page_frames_the_trainer_in_every_language(self):
        for lang in ("ru", "kk", "en"):
            with translation_override(lang):
                url = reverse("virtual_ride")
                title = gettext("Virtual ride")
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, lang)
            self.assertContains(response, '<iframe class="virtual-ride-frame"')
            self.assertContains(response, "trainer/virtual-ride.html")
            self.assertContains(response, title)

    def test_the_page_is_described_by_what_it_is_not_by_a_city(self):
        # (the maintainer, 2026-12-15) "Ride Almaty's routes" was said of a page whose maps go beyond one city
        english = "Ride virtual routes on an indoor trainer."
        for lang in ("ru", "kk", "en"):
            with translation_override(lang):
                url = reverse("virtual_ride")
                said = gettext(english)
            self.assertEqual(self.client.get(url).context["meta_description"], said, lang)
            self.assertEqual(said == english, lang == "en", said)  # translated
            for city in ("Almaty", "\u0410\u043b\u043c\u0430\u0442"):  # the Cyrillic spelling's stem
                self.assertNotIn(city, said, lang)

    def test_the_trainer_is_told_the_language_of_the_page(self):
        for lang in ("ru", "kk", "en"):
            with translation_override(lang):
                url = reverse("virtual_ride")
            # the frame and the full-screen link both open the trainer in the reader's language
            self.assertContains(self.client.get(url), f"trainer/virtual-ride.html?lang={lang}", count=2)

    def test_a_link_to_a_group_race_reaches_the_trainer(self):
        with translation_override("kk"):
            url = reverse("virtual_ride")
        self.assertContains(self.client.get(url, {"group": "12"}), "virtual-ride.html?lang=kk&amp;group=12", count=2)
        for junk in ("abc", "12x", "\u00b2", "1" * 13):
            self.assertContains(self.client.get(url, {"group": junk}), 'virtual-ride.html?lang=kk"', count=2)

    def test_a_gather_form_the_desktop_app_hands_over_reaches_the_trainer(self):
        # what the member typed in the app's gather form, to gather here with the site's session (issue #618)
        with translation_override("en"):
            url = reverse("virtual_ride")
        typed = json.dumps({"route": "center", "kind": "race", "start_at": "2026-12-20T19:00:00+05:00"})
        query = self.client.get(url, {"gather": typed}).context["trainer_query"]
        self.assertEqual(parse_qs(query)["gather"], [typed])
        # nothing, or more than a form's values, is not passed on
        for junk in ("", "x" * (GATHER_MAX_LENGTH + 1)):
            self.assertNotIn("gather", parse_qs(self.client.get(url, {"gather": junk}).context["trainer_query"]))

    def test_the_frame_may_use_bluetooth_and_usb_keep_the_screen_on_and_share_a_link(self):
        self.assertContains(
            self.client.get(reverse("virtual_ride")),
            'allow="bluetooth; usb; screen-wake-lock; fullscreen; clipboard-write; web-share"',
        )

    def test_the_trainer_file_ships_with_the_site(self):
        self.assertIn("<!doctype html>", trainer_page.PAGE.read_text(encoding="utf-8")[:100].lower())

    def test_every_text_of_the_trainer_exists_in_every_language(self):
        source = trainer_page.source()
        texts = trainer_page.texts()
        self.assertEqual(set(texts), {"ru", "kk", "en"})
        self.assertEqual(set(texts["kk"]), set(texts["ru"]))
        self.assertEqual(set(texts["en"]), set(texts["ru"]))
        # the desktop app's own part of the page asks for the page's words too (desktop/page/*.js)
        app = "\n".join(
            p.read_text(encoding="utf-8") for p in sorted((settings.BASE_DIR / "desktop" / "page").glob("*.js"))
        )
        used = set(re.findall(r"\bt[rn]?\('([\w.]+)'", source + app)) | set(
            re.findall(r'data-t(?:-label|-alt)?="([\w.]+)"', source)
        )
        self.assertEqual(used - set(texts["ru"]), set(), "a text the page asks for is missing")
        self.assertEqual(set(texts["ru"]) - used, set(), "a text nothing asks for")

    def test_every_file_the_trainer_loads_ships_with_the_site(self):
        files = trainer_page.local_files()
        self.assertTrue(files)
        for path in files:
            name = path.relative_to(trainer_page.PAGE.parent.parent).as_posix()
            self.assertIsNotNone(finders.find(name), name)

    def test_the_three_js_the_page_imports_ships_with_the_site(self):
        # js/boot.js imports three.js by its path, and the module its core: neither is in the page's list of files
        boot = trainer_page.PAGE.parent / "virtual-ride" / "js" / "boot.js"
        module = (
            boot.parent / re.search(r"^import \* as THREE from '([^']+)';$", boot.read_text(encoding="utf-8"), re.M)[1]
        )
        core = re.findall(r'from"\./([^"]+)"', module.read_text(encoding="utf-8"))
        self.assertEqual(set(core), {"three.core.min.js"})
        for path in (module, module.parent / core[0]):
            name = path.resolve().relative_to(trainer_page.PAGE.parent.parent.resolve()).as_posix()
            self.assertIsNotNone(finders.find(name), name)

    def test_no_two_files_of_the_trainer_declare_one_name(self):
        # the page's files share one scope: a second "const segDist" stopped the page before its menu
        declared = re.compile(r"^(?:async )?(?:function\*?|const|let|var|class) ([A-Za-z_$][\w$]*)", re.MULTILINE)
        names = Counter(
            name
            for path in trainer_page.local_files()
            if path.suffix == ".js"
            for name in declared.findall(path.read_text(encoding="utf-8"))
        )
        self.assertEqual([name for name, count in names.items() if count > 1], [])

    def test_the_trainer_talks_to_the_site_in_one_place(self):
        # a ride is ridden in the browser: what reaches the site goes through Site.req, to the trainer's API; the one
        # other fetch is the sound's, of the page's own files or the desktop app's pack (audio/sound.js soundUrl)
        code = "\n".join(trainer_page.scripts())
        self.assertEqual(re.findall(r"\bfetch\(([^,)]+)", code), ["API_BASE + path", "url"])
        loader = re.search(r"\nfunction soundLoad\(.*?\n}\n", code, re.DOTALL)[0]
        self.assertIn("soundUrl(name)", loader)  # the sound's own address: its folder, or the app's pack
        self.assertIsNone(re.search(r"sendBeacon|XMLHttpRequest|WebSocket|EventSource", code))
        self.assertIn("const API_BASE = '/api/v1/virtual-ride';", code)

    def test_the_ride_is_stepped_apart_from_its_drawing(self):
        files = {path.name: path.read_text(encoding="utf-8") for path in trainer_page.local_files()}
        # the physics and the ride's step touch neither the page, the scene nor the devices: what happened in a step
        # reaches the page through rideHooks
        page_or_scene = re.compile(
            r"\$\(|\b(?:document|window|navigator|THREE|scene|camera|renderer|riderModels|Sensors|Trainer)\."
            r"|\.(?:innerHTML|textContent|classList)\b|\b(?:t|tr|toast|updateModeUI)\("
        )
        for name in ("physics.js", "ride.js"):
            self.assertEqual(page_or_scene.findall(files[name]), [], name)
        # and nothing but the ride steps the physics
        stepping = {name for name, code in files.items() if re.search(r"\b(?:stepRider|directStep)\(", code)}
        self.assertEqual(stepping, {"physics.js", "ride.js"})

    def test_the_page_hears_every_event_of_the_ride(self):
        files = {path.name: path.read_text(encoding="utf-8") for path in trainer_page.local_files()}
        sent = set(re.findall(r"\brideEvent\('(\w+)'", files["ride.js"] + files["turn-round.js"]))
        hooks = re.search(r"^Object\.assign\(rideHooks, \{\n(.*?)^\}\);", files["loop.js"], re.DOTALL | re.MULTILINE)
        self.assertIsNotNone(hooks)
        heard = set(re.findall(r"^  (\w+):", hooks.group(1), re.MULTILINE))
        # the ride does not know the page is there: an event nothing hears would pass unseen
        self.assertTrue(sent)
        self.assertEqual(sent, heard)

    def test_the_page_is_in_the_sections_sitemap(self):
        self.assertIn(reverse("virtual_ride"), self.client.get("/sitemap-sections.xml").content.decode())


class SignedInBesideTheRideTests(TestCase):
    """Where a guest's signing in ends on a tab of its own, beside the page that holds their ride (js/guest.js)."""

    def test_it_sends_them_back_to_the_tab_with_their_ride_in_their_language(self):
        self.client.force_login(make_user("beside"))
        said = "Go back to the tab with your ride."
        for lang in ("ru", "kk", "en"):
            with translation_override(lang):
                url, words = reverse("virtual_ride_signed_in"), gettext(said)
            self.assertContains(self.client.get(url), words)
            self.assertEqual(words == said, lang == "en", words)  # translated

    def test_one_whose_address_is_not_confirmed_goes_on_to_confirm_it(self):
        self.client.force_login(make_user("beside", role=User.Role.GUEST))
        self.assertRedirects(self.client.get(reverse("virtual_ride_signed_in")), reverse("account_profile"))

    def test_the_trainer_page_is_told_of_it_while_its_rider_is_a_guest(self):
        url = reverse("virtual_ride_signed_in")
        self.assertIn(reverse("account_login"), self.client.get(url)["Location"])
        for user, told in ((None, url), (make_user("waits", role=User.Role.GUEST), url), (make_user("member"), "")):
            if user:
                self.client.force_login(user)
            self.assertEqual(self.client.get("/api/v1/virtual-ride/me").json()["signed_in_url"], told, user)

    def test_the_trainer_page_names_its_member_by_their_address_where_they_gave_no_name(self):
        member = make_user("nameless")
        self.client.force_login(member)
        self.assertEqual(self.client.get("/api/v1/virtual-ride/me").json()["signed_in_as"], member.email)
        User.objects.filter(pk=member.pk).update(first_name="Aida", last_name="Example")
        self.assertEqual(self.client.get("/api/v1/virtual-ride/me").json()["signed_in_as"], "Aida Example")


class VirtualRideNavigationTests(TestCase):
    def test_every_skin_links_the_tab_in_its_navbar(self):
        for skin in ("light", "dark", "orange", "ubt-dark"):
            with override_settings(DEFAULT_SKIN=skin):
                html = self.client.get(reverse("calendar")).content.decode()
            self.assertIn(f'href="{reverse("virtual_ride")}"', html, skin)

    def test_wagtail_s_userbar_leaves_the_trainer_s_corner_free_in_every_skin(self):
        """Its button sat over the trainer's pause button (the maintainer, 2026-12-09); other pages keep it."""
        admin = User.objects.create_superuser(username="admin", email="admin@example.com", password="pw")
        self.client.force_login(admin)
        for skin in skins.registry():
            admin.theme = skin
            admin.save(update_fields=["theme"])
            self.assertContains(self.client.get(reverse("calendar")), "w-userbar", msg_prefix=skin)
            self.assertNotContains(self.client.get(reverse("virtual_ride")), "w-userbar", msg_prefix=skin)


class VirtualRideNameTests(TestCase):
    """(the maintainer, 2026-12-15) The ride was named after one range of mountains, alatau: it rides every map."""

    def test_no_file_of_the_ride_or_its_app_is_named_after_a_place(self):
        # the sources only: the app's packages and a build of it (dist/, a copy of an older page) are not walked
        desktop = Path(settings.BASE_DIR) / "desktop"
        for base in (trainer_page.PAGE.parent, desktop):
            for folder, folders, files in os.walk(base):
                folders[:] = [name for name in folders if name not in ("node_modules", "dist")]
                for name in folders + files:
                    self.assertNotIn("alatau", name.lower(), Path(folder) / name)

    def test_the_old_name_stays_only_where_what_was_kept_under_it_moves_or_goes(self):
        # the browser's keys move to the new name (js/helpers.js), the city file's old database is dropped (js/start.js)
        code = trainer_page.PAGE.parent / "virtual-ride" / "js"
        saying = sorted(path.name for path in code.glob("*.js") if "alatau" in path.read_text(encoding="utf-8").lower())
        self.assertEqual(saying, ["helpers.js", "start.js"])
