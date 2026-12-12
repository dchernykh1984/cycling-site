"""The participants' rating's pages (issue #436): the Ratings tab's two parts, the list, a person's card, and the
cabinet's "My ratings"."""

from http import HTTPStatus

from django.utils import translation
from django.utils.translation import gettext

from accounts.models import User
from locations.models import Location
from ratings import participants
from registrations.tests import make_user
from tests.test_guest_region import BROWSER
from tests.test_ratings_participants import _url, _World


class PagesTest(_World):
    def test_the_tab_opens_on_the_organizers_and_links_the_participants(self):
        page = self.client.get(_url("ratings:index")).content.decode()
        self.assertIn(f'href="{_url("ratings:participants")}"', page)
        self.assertIn('aria-current="page">Organizers', page.replace("\n", "").replace("  ", ""))

    def test_the_participants_page_lists_them_and_says_what_the_rating_is(self):
        self._race(["Ann Bell", "Bob Card"])
        with translation.override("en"):
            page = self.client.get(_url("ratings:participants")).content.decode()
            self.assertIn("Bell Ann", page)
            self.assertIn(gettext("Everywhere"), page)
            self.assertIn("who is stronger, not who races more", page)

    def test_a_bare_visit_opens_the_group_of_a_preferred_discipline_and_a_link_what_it_names(self):
        self._race(["Ann Bell", "Bob Card", "Cid Dale"])
        mtb = self._event(self.mtb)
        self._enter(mtb, self.riders["Ann Bell"], "1")
        self._protocol(mtb, [("1", 1, None)])
        member = self.riders["Bob Card"]
        member.preferred_disciplines.set([self.mtb])
        self.client.force_login(member)
        bare = self.client.get(_url("ratings:participants"))
        self.assertEqual(bare.context["group"], self.mtb_group)
        named = self.client.get(_url("ratings:participants", group=self.road_group.pk))
        self.assertEqual(named.context["group"], self.road_group)
        self.assertEqual(named.context["you"].person.key, f"u{member.pk}")

    def test_a_guest_opens_on_their_region_a_crawler_on_every_place_and_no_shared_cache_keeps_it(self):
        Location.objects.filter(pk=self.north.pk).update(lat="43.2", lng="76.9")
        self._race(["Ann Bell", "Bob Card"])
        self._race(["Bob Card", "Ann Bell"], venue=self.south_venue)
        near = {"HTTP_CF_IPLATITUDE": "43.21", "HTTP_CF_IPLONGITUDE": "76.91"}
        guest = self.client.get(_url("ratings:participants"), HTTP_USER_AGENT=BROWSER, **near)
        self.assertEqual(guest.context["place"], self.north.get_parent())
        self.assertIn("no-store", guest["Cache-Control"])
        crawler = self.client.get(_url("ratings:participants"), HTTP_USER_AGENT="Googlebot/2.1", **near)
        self.assertIsNone(crawler.context["place"])

    def test_a_persons_card_lists_the_races_and_an_unknown_person_is_not_found(self):
        self._race(["Ann Bell", "Bob Card"])
        card = self.client.get(_url("ratings:person", f"u{self.riders['Ann Bell'].pk}"))
        self.assertEqual(card.status_code, HTTPStatus.OK)
        self.assertContains(card, "Race")
        self.assertEqual(self.client.get(_url("ratings:person", "u999999")).status_code, HTTPStatus.NOT_FOUND)

    def test_a_card_says_why_somebody_who_has_not_raced_for_long_holds_no_place(self):
        self._race(["Ann Bell", "Bob Card"], days_ago=participants.SHOWN_FOR_DAYS + 10)
        with translation.override("en"):
            card = self.client.get(_url("ratings:person", f"u{self.riders['Ann Bell'].pk}"))
            self.assertContains(card, gettext("Not in the lists now: the last race was too long ago."))

    def test_the_cabinet_lists_the_member_first_then_the_people_they_answer_for(self):
        parent, _child, _event = self._family()
        self.client.force_login(parent)
        page = self.client.get(_url("account_profile")).content.decode()
        mine = page[page.index('id="ratings"') :]
        self.assertLess(mine.index("Bell Ann"), mine.index("Bell Dan"))
        self.assertLess(mine.index("Bell Dan"), mine.index("Bell Kid"))

    def test_the_cabinet_says_why_somebody_who_has_not_raced_for_long_holds_no_place(self):
        self._race(["Ann Bell", "Bob Card"], days_ago=participants.SHOWN_FOR_DAYS + 10)
        self.client.force_login(self.riders["Ann Bell"])
        with translation.override("en"):
            page = self.client.get(_url("account_profile"))
            self.assertContains(page, gettext("Not in the lists now: the last race was too long ago."))

    def test_only_the_admins_see_whose_account_an_entry_in_another_name_was_made_under(self):
        parent, _child, _event = self._family()
        dan = next(person for person in self._snap().people.values() if person.flagged)
        with translation.override("en"):
            told = "Entered under the account of"
            self.assertNotContains(self.client.get(_url("ratings:person", dan.key)), told)
            self.client.force_login(parent)
            self.assertNotContains(self.client.get(_url("ratings:person", dan.key)), told)
            self.client.force_login(make_user("admin", role=User.Role.ADMIN))
            self.assertContains(self.client.get(_url("ratings:person", dan.key)), told)

    def test_the_cabinet_shows_the_members_ratings_and_their_peoples(self):
        self._race(["Ann Bell", "Bob Card"])
        self.client.force_login(self.riders["Ann Bell"])
        with translation.override("en"):
            self.assertContains(self.client.get(_url("account_profile")), gettext("My ratings"))
        self.client.force_login(make_user("nobody"))
        with translation.override("en"):
            self.assertNotContains(self.client.get(_url("account_profile")), gettext("My ratings"))
