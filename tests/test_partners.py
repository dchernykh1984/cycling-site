"""The partners' logos at the foot of every page: the owner's alone to set, on the site and through the API; nothing of
them on any page while there are none."""

import io
import uuid
from unittest import mock

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import User
from api.tests import ApiTestMixin
from cycling_site import skins
from home.models import CACHE_SECONDS, Partner, partners_shown
from tests.language_urls import in_language

LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
STRIP = 'id="partners-heading"'


def _picture(size=(300, 120), mode="RGBA", fmt="PNG") -> bytes:
    out = io.BytesIO()
    Image.new(mode, size, (10, 90, 160, 0) if mode == "RGBA" else (10, 90, 160)).save(out, fmt)
    return out.getvalue()


def _logo(name="logo.png", **picture) -> SimpleUploadedFile:
    return SimpleUploadedFile(name, _picture(**picture), content_type="image/png")


def _partner(name="Federation", **fields) -> Partner:
    partner = Partner(position=Partner.next_position(), name_ru=name, **{"url": "https://example.org/", **fields})
    partner.logo.save("logo.png", _logo(), save=False)
    partner.save()
    return partner


def _member(role, name=None):
    name = name or role
    user = User.objects.create_user(username=name, email=f"{name}@test.local", password="pw", role=role)
    user.api_token = uuid.uuid4()
    user.save(update_fields=["api_token"])
    return user


class StripTests(TestCase):
    def test_no_page_shows_anything_without_partners(self):
        for skin in skins.registry():
            self.client.cookies[skins.COOKIE] = skin
            for page in (reverse("news_index"), reverse("calendar"), "/ru/"):
                with self.subTest(skin=skin, page=page):
                    body = self.client.get(in_language(page, "en"), follow=True).content.decode()
                    self.assertNotIn("partners-", body)

    def test_every_skin_s_pages_show_them_in_order_in_the_page_s_language(self):
        _partner("\u0424\u0435\u0434\u0435\u0440\u0430\u0446\u0438\u044f", name_en="Federation")
        _partner("Giant", url="https://example.org/giant")
        for skin in skins.registry():
            for page in (reverse("news_index"), reverse("calendar"), reverse("privacy_policy")):
                with self.subTest(skin=skin, page=page):
                    self.client.cookies[skins.COOKIE] = skin
                    body = self.client.get(in_language(page, "en")).content.decode()
                    self.assertIn(STRIP, body)
                    self.assertLess(body.index('alt="Federation"'), body.index('alt="Giant"'))
                    self.assertIn('href="https://example.org/giant" target="_blank" rel="sponsored noopener"', body)
                    self.assertIn('width="300" height="120"', body)

    def test_a_page_stands_without_them_when_the_database_cannot_be_asked(self):
        with mock.patch("home.models.partners_shown", side_effect=DatabaseError("gone")):
            page = self.client.get(in_language(reverse("privacy_policy"), "en"))
        self.assertEqual(page.status_code, 200)
        self.assertNotIn("partners-", page.content.decode())

    @override_settings(CACHES=LOCMEM)
    def test_every_page_asks_the_database_once_and_a_change_shows_at_once(self):
        cache.clear()
        self.addCleanup(cache.clear)
        partner = _partner()
        with self.assertNumQueries(1):
            partners_shown("en")
            self.assertEqual([p["name"] for p in partners_shown("en")], ["Federation"])
        partner.name_en = "Renamed"
        partner.save()
        self.assertEqual(partners_shown("en")[0]["name"], "Renamed")
        other = _partner("Giant")
        other.place(0)
        self.assertEqual([p["name"] for p in partners_shown("en")], ["Giant", "Renamed"])
        other.delete()
        self.assertEqual([p["name"] for p in partners_shown("en")], ["Renamed"])
        self.assertGreater(CACHE_SECONDS, 0)


class OwnerPageTests(TestCase):
    def setUp(self):
        self.client.force_login(_member(User.Role.OWNER))

    def _post(self, page, **fields):
        return self.client.post(page, {"url": "https://example.org/", "name_ru": "Giant", **fields})

    def test_the_owner_adds_changes_orders_and_removes_partners(self):
        added = self._post(reverse("partner_add"), logo=_logo(size=(3000, 900)), name_en="Giant")
        self.assertRedirects(added, reverse("home_edit") + "#partners", fetch_redirect_response=False)
        first = Partner.objects.get()
        self.assertEqual((first.name, first.position, first.logo_width, first.logo_height), ("Giant", 0, 600, 180))
        self.assertTrue(first.logo.name.startswith("partners/logo"))
        second = _partner("Federation")
        page = self.client.get(reverse("home_edit")).content.decode()
        self.assertIn('id="partners"', page)
        self.assertIn(first.logo.url, page)
        self.client.post(reverse("partner_move", args=[second.pk]), {"position": "0"})
        self.assertEqual(list(Partner.objects.values_list("name", flat=True)), ["Federation", "Giant"])

        old = first.logo.name
        with self.captureOnCommitCallbacks(execute=True):
            self._post(reverse("partner_edit", args=[first.pk]), logo=_logo(), name_ru="Giant Almaty")
        first.refresh_from_db()
        self.assertEqual((first.name_ru, first.logo_width), ("Giant Almaty", 300))
        self.assertFalse(first.logo.storage.exists(old))
        kept = first.logo.name
        self._post(reverse("partner_edit", args=[first.pk]), name_ru="Giant")  # no new file: the logo stays
        first.refresh_from_db()
        self.assertEqual((first.name_ru, first.logo.name), ("Giant", kept))
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("partner_delete", args=[first.pk]))
        self.assertFalse(Partner.objects.filter(pk=first.pk).exists())
        self.assertFalse(second.logo.storage.exists(kept))
        self.assertEqual(list(Partner.objects.values_list("position", flat=True)), [0])

    def test_what_is_no_logo_no_name_or_no_web_address_is_refused_and_keeps_the_rest(self):
        for fields, said in (
            ({"logo": SimpleUploadedFile("logo.svg", b"<svg onload='x'/>")}, "logo"),
            ({"logo": _logo(size=(40, 20))}, "logo"),
            ({}, "logo"),
            ({"logo": _logo(), "url": "javascript:alert(1)"}, "url"),
            ({"logo": _logo(), "url": "ftp://example.org/"}, "url"),
            ({"logo": _logo(), "name_ru": " "}, "__all__"),
        ):
            with self.subTest(fields=list(fields)):
                page = self._post(reverse("partner_add"), **fields)
                self.assertEqual(page.status_code, 200)
                self.assertIn(said, page.context["form"].errors)
        self.assertFalse(Partner.objects.exists())

    def test_a_logo_past_the_size_is_refused_before_it_is_opened(self):
        with mock.patch("home.forms.LOGO_MAX_MB", 0), mock.patch("calendar_app.preview_image.normalise") as opened:
            page = self._post(reverse("partner_add"), logo=_logo())
        self.assertIn("logo", page.context["form"].errors)
        opened.assert_not_called()

    def test_nobody_else_reaches_the_pages(self):
        partner = _partner()
        pages = [reverse(f"partner_{do}", args=[partner.pk]) for do in ("edit", "move", "delete")]
        pages.append(reverse("partner_add"))
        for role, code in ((User.Role.ADMIN, 403), (User.Role.ORGANIZER, 403), (None, 302)):
            self.client.logout()
            if role:
                self.client.force_login(_member(role))
            for page in pages:
                with self.subTest(role=role, page=page):
                    self.assertEqual(self.client.post(page).status_code, code)
        self.assertTrue(Partner.objects.filter(pk=partner.pk).exists())


class ApiTests(ApiTestMixin, TestCase):
    URL = "/api/v1/home/partners/"

    def setUp(self):
        self.owner = _member(User.Role.OWNER)

    def _auth(self, user=None):
        return {"HTTP_AUTHORIZATION": f"Bearer {(user or self.owner).api_token}"}

    def _add(self, user=None, **fields):
        data = {"url": "https://example.org/", "name_en": "Giant", "logo": _logo(), **fields}
        return self.client.post(self.URL, data, **self._auth(user))

    def test_the_owner_keeps_the_partners_through_the_api(self):
        first = self._add()
        self.assertEqual(first.status_code, 201, first.content)
        body = first.json()
        self.assertEqual(body["name"], {"ru": "Giant", "kk": "Giant", "en": "Giant"})
        self.assertTrue(body["logo_url"].startswith("http") and "/partners/logo" in body["logo_url"])
        second = self._add(name_en="Federation", position=0).json()
        listed = self.client.get(self.URL).json()  # open to all
        self.assertEqual([(p["name"]["en"], p["position"]) for p in listed], [("Federation", 0), ("Giant", 1)])

        one = f"{self.URL}{body['id']}"
        change = {"url": "https://example.org/new", "position": 0}
        patched = self.client.patch(one, change, "application/json", **self._auth())
        self.assertEqual((patched.status_code, patched.json()["url"]), (200, "https://example.org/new"))
        self.assertEqual(patched.json()["position"], 0)
        replaced = self.client.post(f"{one}/logo", {"logo": _logo(size=(200, 80))}, **self._auth())
        self.assertEqual(replaced.status_code, 200)
        self.assertEqual(Partner.objects.get(pk=body["id"]).logo_width, 200)
        self.assertEqual(self.client.delete(f"{self.URL}{second['id']}", **self._auth()).status_code, 204)
        self.assertEqual(self.client.get(f"{self.URL}").json()[0]["id"], body["id"])

    def test_what_the_owner_s_form_refuses_is_a_422(self):
        for fields in (
            {"logo": SimpleUploadedFile("logo.png", b"not a picture")},
            {"url": "javascript:alert(1)"},
            {"name_en": " "},
        ):
            with self.subTest(fields=list(fields)):
                self.assertEqual(self._add(**fields).status_code, 422)
        partner = _partner()
        blank = {"name_ru": "", "name_kk": "", "name_en": ""}
        one = f"{self.URL}{partner.pk}"
        self.assertEqual(self.client.patch(one, blank, "application/json", **self._auth()).status_code, 422)
        self.assertEqual(Partner.objects.count(), 1)

    def test_only_the_owner_writes(self):
        partner = _partner()
        one = f"{self.URL}{partner.pk}"
        for role in (User.Role.ADMIN, User.Role.ORGANIZER):
            user = _member(role)
            with self.subTest(role=role):
                self.assertEqual(self._add(user).status_code, 403)
                self.assertEqual(self.client.patch(one, {}, "application/json", **self._auth(user)).status_code, 403)
                replaced = self.client.post(f"{one}/logo", {"logo": _logo()}, **self._auth(user))
                self.assertEqual(replaced.status_code, 403)
                self.assertEqual(self.client.delete(one, **self._auth(user)).status_code, 403)
        self.assertEqual(self.client.post(self.URL, {}).status_code, 401)
        self.assertEqual(self.client.delete(f"{self.URL}999999", **self._auth()).status_code, 404)


class WithoutALinkTests(TestCase):
    """The link is not required: a partner without one shows its logo, which opens nothing."""

    def test_the_strip_shows_the_logo_as_it_is_without_a_link_and_the_owner_adds_one_so(self):
        owner = _member(User.Role.OWNER)
        self.client.force_login(owner)
        added = self.client.post(reverse("partner_add"), {"name_ru": "Giant", "logo": _logo()})
        self.assertRedirects(added, reverse("home_edit") + "#partners", fetch_redirect_response=False)
        self.assertEqual(Partner.objects.get().url, "")
        _partner("Federation", url="https://example.org/fed")
        cache.clear()
        body = self.client.get(in_language(reverse("news_index"), "en"), follow=True).content.decode()
        self.assertEqual(body.count('class="partner-logo"'), 2)
        self.assertEqual(body.count('class="partner-logo" href='), 1)
        self.assertIn("Giant", self.client.get(reverse("home_edit")).content.decode())

    def test_the_api_takes_a_partner_without_a_link(self):
        owner = _member(User.Role.OWNER)
        sent = self.client.post(
            "/api/v1/home/partners/",
            {"name_en": "Giant", "logo": _logo()},
            HTTP_AUTHORIZATION=f"Bearer {owner.api_token}",
        )
        self.assertEqual((sent.status_code, sent.json()["url"]), (201, ""))
