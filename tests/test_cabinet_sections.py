"""The member's account keeps how the cabinet's sections were left (the maintainer, 2026-12-07): every section open
until folded, the filters of the people one handles folded until opened, read and kept through the API
(accounts.cabinet, api/endpoints/cabinet.py), a guest's folds too."""

import re
import uuid

from django.test import Client, TestCase
from django.urls import reverse

from accounts.cabinet import Section
from accounts.models import User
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
        self.assertIs(kept.json()["sections"][Section.ROLE.value], False)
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

    def test_a_guest_keeps_folds_through_the_page_s_session_and_nothing_else_of_the_api(self):
        guest = User.objects.create_user(username="g@x.kz", email="g@x.kz", password="pw", role=User.Role.GUEST)
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(guest)
        page = browser.get(PROFILE).content.decode()
        csrf = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page).group(1)

        def put(section, **headers):
            return browser.put(f"{SECTIONS_URL}/{section}", {"open": False}, content_type="application/json", **headers)

        self.assertEqual(put(Section.SERVICES, HTTP_X_CSRFTOKEN=csrf).status_code, 200)
        self.assertEqual(put(Section.ROLE).status_code, 403)  # the session alone, without the page's token
        guest.refresh_from_db()
        self.assertEqual(guest.cabinet_sections, {"services": False})
        self.assertEqual(browser.get("/api/v1/virtual-ride/settings").status_code, 401)  # the rest: confirmed only
