"""The cabinet's sections fold by their headers, and the member's account keeps each fold (the maintainer,
2026-12-07): every section open until folded, the filters of the people one handles folded until opened -- on the
page and through the API (accounts.cabinet, api/endpoints/cabinet.py), a guest's folds too."""

import datetime
import pathlib
import re
import threading
import uuid

from bs4 import BeautifulSoup
from django.conf import settings
from django.db import connection, transaction
from django.template import Context, Template
from django.test import Client, SimpleTestCase, TestCase, TransactionTestCase
from django.urls import reverse

from accounts import cabinet, virtual_members
from accounts.cabinet import Section
from accounts.models import User, VirtualMember
from tests.language_urls import in_language

SECTIONS_URL = "/api/v1/cabinet/sections"
PROFILE = in_language(reverse("account_profile"), "en")


def _member(username, role=User.Role.PARTICIPANT):
    member = User.objects.create_user(username=username, email=f"{username}@x.kz", password="pw", role=role)
    member.api_token = uuid.uuid4()
    member.save(update_fields=["api_token"])
    return member


def _token(member) -> dict:
    return {"HTTP_AUTHORIZATION": f"Bearer {member.api_token}"}


class PageTests(TestCase):
    def setUp(self):
        self.coach = _member("coach")
        virtual_members.consent(self.coach)  # a person added: the card lists people, and so has its filters
        VirtualMember.objects.create(
            owner=self.coach, last_name="Pak", first_name="Timur", gender="M", birth_date=datetime.date(2012, 7, 7)
        )
        self.client.force_login(self.coach)

    def _folds(self) -> dict[str, bool]:
        page = BeautifulSoup(self.client.get(PROFILE).content, "html.parser")
        sections = page.select("details[data-section]")
        return {str(details["data-section"]): details.has_attr("open") for details in sections}

    def test_every_section_is_open_and_the_filters_folded_until_the_member_folds_them(self):
        folds = self._folds()
        self.assertIs(folds.pop(Section.PEOPLE_FILTERS.value), False)
        self.assertIn(Section.MANAGING.value, folds)
        self.assertTrue(all(folds.values()), folds)

    def test_the_page_shows_each_section_as_the_account_keeps_it(self):
        cabinet.keep(self.coach, Section.ROLE, False)
        cabinet.keep(self.coach, Section.PEOPLE_FILTERS, True)
        folds = self._folds()
        self.assertIs(folds[Section.ROLE.value], False)
        self.assertIs(folds[Section.PEOPLE_FILTERS.value], True)
        self.assertIs(folds[Section.MANAGING.value], True)

    def test_a_person_sent_back_with_mistakes_or_asked_for_opens_the_folded_card(self):
        cabinet.keep(self.coach, Section.MANAGING, False)
        refused = self.client.post(reverse("account_virtual_add"), {"last_name": "", "first_name": "Dana"})
        page = BeautifulSoup(refused.content, "html.parser")
        self.assertTrue(page.select("[data-error-for]"))  # its reasons beside the fields, inside the card
        self.assertTrue(page.select_one("#managing").has_attr("open"))
        asked = BeautifulSoup(self.client.get(f"{PROFILE}?add=1").content, "html.parser")  # the consent's way back
        self.assertTrue(asked.select_one("#managing").has_attr("open"))
        self.assertFalse(self._folds()[Section.MANAGING.value])  # the fold kept, otherwise

    def test_the_contact_button_is_named_apart_from_its_section(self):
        # two controls of one screen never share a name (the interface's rule 12): the header folds, the button writes
        page = BeautifulSoup(self.client.get(PROFILE).content, "html.parser")
        header = page.select_one(f"#{Section.CONTACT.value} > summary").get_text(strip=True)
        self.assertNotEqual(header, page.select_one("#contact-btn").get_text(strip=True))

    def test_a_section_the_enum_lacks_is_an_error_not_a_fold(self):
        # a key mistyped in a template reads as "": it fails the page rather than folding a section silently
        template = Template("{% load cabinet %}{% section_open SECTIONS.MANAGIN as open %}")
        with self.assertRaises(ValueError):
            template.render(Context({"user": self.coach, "SECTIONS": Section}))


class ApiTests(TestCase):
    def setUp(self):
        self.member = _member("rider")

    def test_every_section_is_read_with_its_fold(self):
        sections = self.client.get(SECTIONS_URL, **_token(self.member)).json()["sections"]
        self.assertEqual(set(sections), set(Section.values))
        self.assertIs(sections[Section.PEOPLE_FILTERS.value], False)
        self.assertIs(sections[Section.ROLE.value], True)

    def test_a_fold_is_kept_and_opening_it_again_leaves_nothing_to_keep(self):
        def put(section, open_):
            body = {"open": open_}
            return self.client.put(
                f"{SECTIONS_URL}/{section}", body, content_type="application/json", **_token(self.member)
            )

        kept = put(Section.ROLE, False)
        self.assertEqual(kept.status_code, 200)
        self.assertEqual(kept.json(), {"section": Section.ROLE.value, "open": False})  # that one alone
        put(Section.PEOPLE_FILTERS, True)  # a second fold beside the first
        self.member.refresh_from_db()
        self.assertEqual(self.member.cabinet_sections, {"role": False, "people-filters": True})
        put(Section.ROLE, True)
        put(Section.PEOPLE_FILTERS, False)
        self.member.refresh_from_db()
        self.assertEqual(self.member.cabinet_sections, {})  # each one its default again

    def test_a_section_the_cabinet_has_not_is_refused(self):
        refused = self.client.put(
            f"{SECTIONS_URL}/nowhere", {"open": False}, content_type="application/json", **_token(self.member)
        )
        self.assertEqual(refused.status_code, 422)
        self.member.refresh_from_db()
        self.assertEqual(self.member.cabinet_sections, {})

    def test_a_visitor_has_no_folds(self):
        self.assertEqual(self.client.get(SECTIONS_URL).status_code, 401)
        self.assertEqual(
            self.client.put(f"{SECTIONS_URL}/role", {"open": False}, content_type="application/json").status_code, 401
        )

    def test_a_guest_keeps_folds_through_the_page_s_session_and_nothing_else_of_the_api_reads_it(self):
        guest = User.objects.create_user(username="g@x.kz", email="g@x.kz", password="pw", role=User.Role.GUEST)
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(guest)
        page = browser.get(PROFILE).content.decode()
        csrf = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page).group(1)

        def put(section, **headers):
            return browser.put(f"{SECTIONS_URL}/{section}", {"open": False}, content_type="application/json", **headers)

        kept = put(Section.SERVICES, HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(kept.json(), {"section": Section.SERVICES.value, "open": False})  # no other fold read through
        self.assertEqual(put(Section.ROLE).status_code, 403)  # the session alone, without the page's token
        guest.refresh_from_db()
        self.assertEqual(guest.cabinet_sections, {"services": False})
        self.assertEqual(browser.get(SECTIONS_URL).status_code, 401)  # reading them all is a confirmed member's
        self.assertEqual(browser.get("/api/v1/virtual-ride/settings").status_code, 401)  # as the rest of the API


class TwoTabsTests(TransactionTestCase):
    def test_two_tabs_folding_at_once_keep_both_folds(self):
        """keep reads the member's row under its lock: a second tab's fold waits for the first's and adds to it,
        never writing its stale copy over it."""
        member = _member("tabs")
        holding, release = threading.Event(), threading.Event()

        def first_tab():
            # a fold being kept: the row locked, its own fold written as the lock is let go
            try:
                with transaction.atomic():
                    User.objects.select_for_update().get(pk=member.pk)
                    holding.set()
                    release.wait(10)
                    User.objects.filter(pk=member.pk).update(cabinet_sections={Section.ROLE.value: False})
            finally:
                connection.close()

        tab = threading.Thread(target=first_tab)
        tab.start()
        self.assertTrue(holding.wait(10))
        threading.Timer(0.5, release.set).start()
        cabinet.keep(member, Section.API, False)  # waits for the first tab's lock, then adds its own fold
        tab.join(10)
        member.refresh_from_db()
        self.assertEqual(member.cabinet_sections, {Section.ROLE.value: False, Section.API.value: False})


class TrainerLinkTests(SimpleTestCase):
    def test_the_trainer_links_the_virtual_rides_section_by_its_key(self):
        # the trainer's own script cannot read the enum: a key renamed fails here, not a link landing at the page's top
        script = pathlib.Path(settings.BASE_DIR, "trainer/static/trainer/virtual-ride/js/records.js").read_text()
        self.assertIn(f"'#{Section.VIRTUAL_RIDES.value}'", script)
