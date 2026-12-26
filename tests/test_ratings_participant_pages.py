"""The participants' rating's pages (issue #436): the Ratings tab's two parts, the list, a person's card, and the
cabinet's "My ratings"."""

import re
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
            self.assertIn(gettext("Where they raced"), page)
            # a choice shows its list at once: the button is there only for a browser without scripts
            self.assertIn('<noscript><div class="col-12"><button type="submit"', page)
            self.assertEqual(page.count(gettext("Show") + "</button>"), 1)
            self.assertIn("who is stronger, not who races more", page)

    def test_an_event_tells_whoever_may_edit_it_what_it_lacks_to_count(self):
        """(the maintainer, 2026-12-26) beside its timing token, each with its mark in words."""
        author = make_user("author")
        event = self._event(self.road, self.mtb, submitted_by=author)
        self._enter(event, self._rider("Ann Bell"), "1")
        url = _url("competition_detail", event.pk)

        def told():
            page = " ".join(self.client.get(url).content.decode().split())
            if 'id="rating-needs"' not in page:
                return None
            block = page.split('id="rating-needs"')[1]
            return [mark.split("</span>")[0] for mark in re.split(r'<span class="badge[^>]*>', block)[1:4]], block

        self.assertIsNone(told())  # a visitor
        self.client.force_login(self.riders["Ann Bell"])
        self.assertIsNone(told())
        self.client.force_login(author)
        with translation.override("en"):
            marks, block = told()
            self.assertEqual(marks, ["done", "missing", "missing"])
            self.assertIn(f'href="{_url("protocol_sections", event.pk)}"', block)
            event.disciplines.set([self.road])
            self._protocol(event, [("1", 1, None)])
            self.assertIn("the race has all it needs to count in it.", told()[1])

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

    def test_a_bare_visit_opens_on_the_readers_places_as_the_calendar_does(self):
        Location.objects.filter(pk=self.north.pk).update(lat="43.2", lng="76.9")
        self._race(["Ann Bell", "Bob Card"])
        self._race(["Cid Dale", "Dan Eve"], venue=self.south_venue)
        self._event(days_ago=-5)  # something still to come in the north: the calendar offers a guest that region
        near = {"HTTP_CF_IPLATITUDE": "43.21", "HTTP_CF_IPLONGITUDE": "76.91"}
        region = self.north.get_parent()
        bare = _url("ratings:participants")
        # a crawler reads the list whole; a guest is sent to their region once a visit, which no shared cache keeps
        self.assertEqual(self.client.get(bare, HTTP_USER_AGENT="Googlebot/2.1", **near).status_code, HTTPStatus.OK)
        guest = self.client.get(bare, HTTP_USER_AGENT=BROWSER, **near)
        self.assertRedirects(guest, f"{bare}?location={region.pk}", fetch_redirect_response=False)
        self.assertIn("no-store", guest["Cache-Control"])
        self.assertEqual(self.client.get(bare, HTTP_USER_AGENT=BROWSER, **near).status_code, HTTPStatus.OK)
        # a member opens on the places their cabinet keeps
        member = self.riders["Ann Bell"]
        member.preferred_locations.set([self.south])
        self.client.force_login(member)
        member.preferred_locations.add(self.north)
        asked = self.client.get(bare)
        self.assertEqual(asked.status_code, HTTPStatus.FOUND)
        # several places travel with plain commas, as the calendar's addresses do
        self.assertRegex(asked["Location"], r"location=\d+,\d+$")
        member.preferred_locations.set([self.south])
        asked = self.client.get(bare)
        names = [row.person.name for row in self.client.get(asked["Location"]).context["listing"].rows]
        self.assertEqual(names, ["Dale Cid", "Eve Dan"])

    def test_a_member_sent_on_to_their_places_still_opens_their_own_sport(self):
        self._race(["Ann Bell", "Bob Card", "Cid Dale"])
        mtb = self._event(self.mtb)
        member = self.riders["Ann Bell"]
        self._enter(mtb, member, "1")
        self._protocol(mtb, [("1", 1, None)])
        member.preferred_disciplines.set([self.mtb])
        member.preferred_locations.set([self.north])
        self.client.force_login(member)
        opened = self.client.get(_url("ratings:participants"), follow=True)
        self.assertEqual(opened.context["group"], self.mtb_group)
        self.assertEqual(opened.context["places"], [self.north])

    def test_the_deepest_of_the_places_ticked_narrow_the_list(self):
        self._race(["Ann Bell", "Bob Card"])
        self._race(["Cid Dale", "Ann Bell"], venue=self.south_venue)
        country = self.north.get_parent().get_parent()
        for ticked, names in (
            (f"{country.pk}", ["Bell Ann", "Card Bob", "Dale Cid"]),
            # a country and one of its cities mean the city
            (f"{country.pk},{self.south.pk}", ["Bell Ann", "Dale Cid"]),
            (f"{self.north_venue.pk}", ["Bell Ann", "Card Bob"]),
            (f"{self.north_venue.pk},{self.south_venue.pk}", ["Bell Ann", "Card Bob", "Dale Cid"]),
        ):
            page = self.client.get(_url("ratings:participants"), {"sex": "M", "location": ticked})
            self.assertCountEqual([row.person.name for row in page.context["listing"].rows], names, ticked)

    def test_the_cabinet_names_the_rating_in_points_and_a_provisional_one_in_a_word(self):
        self._race(["Ann Bell", "Bob Card"])
        self.client.force_login(self.riders["Ann Bell"])
        with translation.override("en"):
            page = self.client.get(_url("account_profile")).content.decode()
        mine = page[page.index('id="ratings"') :]
        self.assertRegex(mine, r"\d+ points</span> \(provisional\), 1 of 2 overall")

    def test_a_persons_card_lists_the_races_and_an_unknown_person_is_not_found(self):
        self._race(["Ann Bell", "Bob Card"])
        card = self.client.get(_url("ratings:person", f"u{self.riders['Ann Bell'].pk}"))
        self.assertEqual(card.status_code, HTTPStatus.OK)
        self.assertContains(card, "Race")
        self.assertEqual(self.client.get(_url("ratings:person", "u999999")).status_code, HTTPStatus.NOT_FOUND)

    def test_a_card_names_a_closed_event_s_race_only_to_whom_it_is_open(self):
        # it counts; a stranger reads "A closed event", no title, no link (specs/716-invite-only-virtual-rides, FR-008)
        event = self._race(["Ann Bell", "Bob Card"], invite_only=True, title_ru="Secret race")
        card = _url("ratings:person", f"u{self.riders['Ann Bell'].pk}")
        with translation.override("en"):
            closed = gettext("A closed event")
            url = event.get_absolute_url()
        page = self.client.get(card).content.decode()
        self.assertIn(closed, page)
        self.assertNotIn("Secret race", page)
        self.assertNotIn(url, page)
        # Bob raced it: his registration let him in
        self.client.force_login(self.riders["Bob Card"])
        page = self.client.get(card).content.decode()
        self.assertIn("Secret race", page)
        self.assertNotIn(closed, page)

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
