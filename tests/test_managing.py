"""Managing another member's registrations and photos (issue #315): the link, the requests, the rights."""

import datetime
import uuid

from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext

from accounts import managing
from accounts.models import ManagedMember, ManagerInvite, User


def _user(name):
    return _user_with_role(name, User.Role.PARTICIPANT)


def _user_with_role(name, role):
    return User.objects.create_user(username=name, email=f"{name}@example.com", password="pw", role=role)


class InviteTests(TestCase):
    def setUp(self):
        self.coach = _user("coach")

    def test_a_new_link_shuts_the_old_one(self):
        old = managing.issue_invite(self.coach).key
        new = managing.issue_invite(self.coach).key
        self.assertNotEqual(old, new)
        self.assertIsNone(managing.find_invite(old))
        self.assertEqual(managing.find_invite(new).manager, self.coach)

    def test_a_link_lasts_a_month(self):
        invite = managing.issue_invite(self.coach)
        ManagerInvite.objects.filter(pk=invite.pk).update(created_at=timezone.now() - datetime.timedelta(days=31))
        self.assertIsNone(managing.find_invite(invite.key))
        ManagerInvite.objects.filter(pk=invite.pk).update(created_at=timezone.now() - datetime.timedelta(days=29))
        self.assertIsNotNone(managing.find_invite(invite.key))

    def test_a_deleted_link_works_no_more(self):
        key = managing.issue_invite(self.coach).key
        managing.delete_invite(self.coach)
        self.assertIsNone(managing.find_invite(key))
        self.assertIsNone(managing.invite_of(self.coach))

    def test_neither_a_new_link_nor_its_end_rejects_anyone_waiting(self):
        anna = _user("anna")
        managing.ask(anna, managing.issue_invite(self.coach).key)
        managing.issue_invite(self.coach)
        managing.delete_invite(self.coach)
        self.assertEqual([r.member for r in managing.waiting(self.coach)], [anna])


class AskingTests(TestCase):
    def setUp(self):
        self.coach, self.anna = _user("coach"), _user("anna")
        self.key = managing.issue_invite(self.coach).key

    def test_asking_makes_a_request_that_waits_for_the_manager(self):
        self.assertEqual(managing.ask(self.anna, self.key), managing.ASKED)
        self.assertEqual([r.member for r in managing.waiting(self.coach)], [self.anna])
        self.assertFalse(managing.acts_for(self.coach, self.anna.pk))

    def test_each_reason_not_to_ask_is_told_apart(self):
        self.assertEqual(managing.ask(self.anna, uuid.uuid4()), managing.INVALID)
        self.assertEqual(managing.ask(self.coach, self.key), managing.OWN)
        managing.ask(self.anna, self.key)
        self.assertEqual(managing.ask(self.anna, self.key), managing.WAITING)
        managing.accept(self.coach, self.anna.pk)
        self.assertEqual(managing.ask(self.anna, self.key), managing.MANAGED)
        self.assertEqual(ManagedMember.objects.count(), 1)

    def test_nobody_manages_themselves(self):
        with self.assertRaises(IntegrityError):
            ManagedMember.objects.create(manager=self.coach, member=self.coach)


class DecidingTests(TestCase):
    def setUp(self):
        self.coach = _user("coach")
        self.anna, self.boris, self.carl = _user("anna"), _user("boris"), _user("carl")
        key = managing.issue_invite(self.coach).key
        for member in (self.anna, self.boris, self.carl):
            managing.ask(member, key)

    def test_accepting_one_gives_the_right_for_that_one(self):
        self.assertTrue(managing.accept(self.coach, self.anna.pk))
        self.assertTrue(managing.acts_for(self.coach, self.anna.pk))
        self.assertFalse(managing.acts_for(self.coach, self.boris.pk))
        self.assertEqual(managing.member_ids(self.coach), {self.anna.pk})

    def test_a_rejected_request_disappears_and_may_come_again(self):
        self.assertTrue(managing.reject(self.coach, self.anna.pk))
        self.assertFalse(ManagedMember.objects.filter(member=self.anna).exists())
        self.assertEqual(managing.ask(self.anna, managing.invite_of(self.coach).key), managing.ASKED)

    def test_all_at_once(self):
        self.assertEqual(managing.accept_all(self.coach), 3)
        self.assertEqual(managing.member_ids(self.coach), {self.anna.pk, self.boris.pk, self.carl.pk})
        managing.drop(self.coach, self.carl.pk)
        managing.ask(self.carl, managing.invite_of(self.coach).key)
        self.assertEqual(managing.reject_all(self.coach), 1)
        self.assertEqual(managing.member_ids(self.coach), {self.anna.pk, self.boris.pk})

    def test_either_side_ends_it_and_nothing_is_left(self):
        managing.accept_all(self.coach)
        self.assertTrue(managing.drop(self.coach, self.anna.pk))
        self.assertTrue(managing.leave(self.boris, self.coach.pk))
        self.assertEqual(managing.member_ids(self.coach), {self.carl.pk})
        self.assertFalse(ManagedMember.objects.filter(member__in=[self.anna, self.boris]).exists())

    def test_the_member_withdraws_a_waiting_request(self):
        self.assertTrue(managing.leave(self.anna, self.coach.pk))
        self.assertNotIn(self.anna, [r.member for r in managing.waiting(self.coach)])


class ChainTests(TestCase):
    def test_two_members_may_manage_each_other_and_rights_do_not_pass_along(self):
        a, b, c = _user("a"), _user("b"), _user("c")
        for manager, member in ((a, b), (b, a), (b, c)):
            managing.ask(member, managing.issue_invite(manager).key)
            managing.accept(manager, member.pk)
        self.assertTrue(managing.acts_for(a, b.pk) and managing.acts_for(b, a.pk))
        self.assertTrue(managing.acts_for(b, c.pk))
        self.assertFalse(managing.acts_for(a, c.pk))

    def test_a_member_may_have_several_managers_and_either_side_ends_one_link_alone(self):
        rider, coach, parent, mentor = _user("rider"), _user("coach2"), _user("parent"), _user("mentor")
        for manager in (coach, parent, mentor):
            managing.ask(rider, managing.issue_invite(manager).key)
            managing.accept(manager, rider.pk)
        self.assertEqual({row.manager for row in managing.managers(rider)}, {coach, parent, mentor})
        self.assertTrue(managing.leave(rider, coach.pk))  # the member ends one, without asking anybody
        self.assertTrue(managing.drop(parent, rider.pk))  # and a manager ends another, without asking the member
        self.assertEqual([row.manager for row in managing.managers(rider)], [mentor])
        self.assertTrue(managing.acts_for(mentor, rider.pk))
        self.assertFalse(managing.acts_for(coach, rider.pk) or managing.acts_for(parent, rider.pk))


class JoinPageTests(TestCase):
    """The link's page: it asks the member by a button and says plainly why it cannot."""

    def setUp(self):
        self.coach = User.objects.create_user(
            username="coach",
            email="coach@example.com",
            password="pw",
            role=User.Role.PARTICIPANT,
            first_name="Ivan",
            last_name="Petrov",
        )
        self.anna = _user("anna")
        self.key = managing.issue_invite(self.coach).key
        self.url = f"/en/accounts/managing/join/{self.key}/"

    def test_a_visitor_signs_in_first_and_comes_back(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])
        self.assertIn(f"next=/en/accounts/managing/join/{self.key}/", response["Location"])

    def test_an_account_not_confirmed_keeps_the_page_and_is_told_to_confirm_first(self):
        self.client.force_login(_user_with_role("guest", User.Role.GUEST))
        response = self.client.get(self.url)
        self.assertContains(response, "Ivan Petrov asks to manage your registrations, photos and training.")
        self.assertContains(response, "then open this link again")
        self.assertNotContains(response, 'class="btn btn-primary"')
        self.assertRedirects(self.client.post(self.url), "/en/accounts/profile/", fetch_redirect_response=False)
        self.assertFalse(ManagedMember.objects.exists())

    def test_opening_names_who_asks_and_grants_nothing(self):
        self.client.force_login(self.anna)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ivan Petrov")
        # What the manager will see, the Strava link a form may take among it, and never the e-mail
        self.assertContains(response, "city, team and Strava link, but not your email")
        self.assertContains(response, '<button type="submit" class="btn btn-primary">')
        self.assertEqual(response["X-Robots-Tag"], "noindex")
        self.assertFalse(ManagedMember.objects.exists())

    def test_the_button_asks_and_the_request_waits(self):
        self.client.force_login(self.anna)
        response = self.client.post(self.url)
        self.assertRedirects(response, "/en/accounts/profile/#my-managers", fetch_redirect_response=False)
        row = ManagedMember.objects.get()
        self.assertEqual((row.manager, row.member, row.accepted_at), (self.coach, self.anna, None))

    def test_each_reason_not_to_ask_is_said_plainly(self):
        stale_key = self.key
        self.key = managing.issue_invite(self.coach).key
        expired = _user("expired")
        run_out = managing.issue_invite(expired).key
        ManagerInvite.objects.filter(manager=expired).update(created_at=timezone.now() - ManagerInvite.LIFETIME)
        invalid = "This link is not valid or has probably expired. Ask whoever sent it for a new one."
        own = "This is your own link: send it to the people whose registrations, photos and training you will manage."
        cases = [
            ("a key never made", self.anna, uuid.uuid4(), 404, invalid),
            ("a key made new since", self.anna, stale_key, 404, invalid),
            ("a link run out", self.anna, run_out, 404, invalid),
            ("one's own", self.coach, self.key, 200, own),
        ]
        for label, user, key, status, text in cases:
            with self.subTest(label):
                self.client.force_login(user)
                url = f"/en/accounts/managing/join/{key}/"
                for response in (self.client.get(url), self.client.post(url)):
                    self.assertContains(response, text, status_code=status)
                    self.assertNotContains(response, 'class="btn btn-primary"', status_code=status)
        self.assertFalse(ManagedMember.objects.exists())

    def test_asking_twice_says_the_request_waits_and_then_that_it_was_accepted(self):
        self.client.force_login(self.anna)
        self.client.post(self.url)
        self.assertContains(self.client.get(self.url), "Your request to Ivan Petrov is already waiting to be accepted.")
        managing.accept(self.coach, self.anna.pk)
        response = self.client.post(self.url)
        self.assertContains(response, "Ivan Petrov already manages your registrations, photos and training.")
        self.assertEqual(ManagedMember.objects.count(), 1)

    def test_the_page_speaks_each_language(self):
        self.client.force_login(self.anna)
        for lang in ("ru", "kk"):
            with self.subTest(lang), translation.override(lang):
                response = self.client.get(f"/{lang}/accounts/managing/join/{self.key}/")
                self.assertContains(response, gettext("Allow"))
                self.assertNotEqual(gettext("Allow"), "Allow")


class WaitingBannerTests(TestCase):
    """The banner of requests waiting for the reader's answer: on every page until each is answered."""

    page = "/en/calendar/"
    line = "Requests to manage their registrations, photos and training"

    def setUp(self):
        self.coach = _user("coach")
        key = managing.issue_invite(self.coach).key
        self.anna, self.boris = _user("anna"), _user("boris")
        managing.ask(self.anna, key)
        managing.ask(self.boris, key)

    def _seen_by(self, user, page=None):
        self.client.force_login(user)
        return self.client.get(page or self.page)

    def test_it_counts_the_requests_and_leads_to_them_until_each_is_answered(self):
        response = self._seen_by(self.coach)
        self.assertContains(response, 'href="/en/accounts/profile/#managing-waiting"')
        self.assertContains(response, f"{self.line}: 2")
        managing.accept(self.coach, self.anna.pk)
        self.assertContains(self._seen_by(self.coach), f"{self.line}: 1")
        managing.reject(self.coach, self.boris.pk)
        self.assertNotContains(self._seen_by(self.coach), "#managing-waiting")

    def test_the_list_it_leads_to_is_on_the_profile(self):
        self.assertContains(self._seen_by(self.coach, "/en/accounts/profile/"), 'id="managing-waiting"')

    def test_the_members_who_asked_and_an_unconfirmed_member_do_not_see_it(self):
        self.assertNotContains(self._seen_by(self.anna), "#managing-waiting")
        self.coach.role = User.Role.GUEST
        self.coach.save()
        self.assertNotContains(self._seen_by(self.coach), "#managing-waiting")

    def test_it_speaks_each_language(self):
        for lang in ("ru", "kk"):
            with self.subTest(lang), translation.override(lang):
                response = self._seen_by(self.coach, f"/{lang}/calendar/")
                for text in (self.line, "Answer"):
                    self.assertContains(response, gettext(text))
                    self.assertNotEqual(gettext(text), text)


class ProfileSectionTests(TestCase):
    """The profile's two sections: the link, the requests waiting, the members, and both ways out."""

    profile = "/en/accounts/profile/"

    def setUp(self):
        self.coach = _user("coach")
        self.coach.first_name, self.coach.last_name = "Ivan", "Petrov"
        self.coach.save()
        self.anna = User.objects.create_user(
            username="anna",
            email="anna@example.com",
            password="pw",
            role=User.Role.PARTICIPANT,
            first_name="Anna",
            last_name="Ivanova",
            team="Snow Leopards",
            city="Taraz",
            gender=User.Gender.FEMALE,
            birth_date=datetime.date(2009, 4, 17),
        )
        self.client.force_login(self.coach)

    def _post(self, name, *args):
        with translation.override("en"):
            return self.client.post(reverse(name, args=args))

    def test_the_link_and_a_member_s_birthday_are_written_day_first_in_every_language(self):
        # "12/09/2026" was the Kazakh and English page's date: Django has no Kazakh format to fall back on
        invite = managing.issue_invite(self.coach)
        managing.ask(self.anna, invite.key)
        managing.accept(self.coach, self.anna.pk)
        for language in ("ru", "kk", "en"):
            with self.subTest(language=language):
                page = self.client.get(f"/{language}/accounts/profile/")
                self.assertContains(page, f"{timezone.localtime(invite.expires_at):%d.%m.%Y}")
                self.assertContains(page, "17.04.2009")

    def test_a_confirmed_member_sees_the_card_and_an_unconfirmed_one_does_not(self):
        response = self.client.get(self.profile)
        self.assertContains(response, 'id="managed-members"')
        self.assertNotContains(response, 'id="my-managers"')  # nobody manages the coach: no card of it
        self.client.force_login(_user_with_role("guest", User.Role.GUEST))
        response = self.client.get(self.profile)
        self.assertNotContains(response, 'id="managed-members"')

    def test_one_nobody_manages_is_told_that_the_link_comes_from_their_mentor(self):
        """(the maintainer, 2026-12-26) nothing said it: the card offers a member a link of their own to send."""
        self.assertContains(self.client.get(self.profile), "open the link they send you")
        managing.ask(self.coach, managing.issue_invite(self.anna).key)  # they opened one: they know
        self.assertNotContains(self.client.get(self.profile), "open the link they send you")

    def test_who_manages_the_member_is_a_card_of_its_own_after_theirs_between_the_rides_and_the_services(self):
        """The maintainer, 2026-12-06: the reverse list is a small card of its own, after the card of the people the
        member handles, and only while there is anybody in it."""
        managing.ask(self.coach, managing.issue_invite(self.anna).key)
        page = self.client.get(self.profile).content.decode()
        card = page.index('id="managing"')
        self.assertLess(page.index('id="virtual-rides"'), card)
        self.assertLess(card, page.index('id="managed-members"'))
        self.assertLess(page.index('id="managed-members"'), page.index('id="my-managers"'))
        self.assertLess(page.index('id="my-managers"'), page.index('id="services"'))
        self.assertIn(
            '<h2 class="cabinet-section-title">Who may manage my registrations, photos and training</h2>', page
        )

    def test_one_list_holds_both_kinds_the_requests_waiting_first_then_by_name(self):
        """The maintainer, 2026-12-06: one list of the people the member handles -- with an account or without, each
        marked so --, the requests waiting for an answer first, the rest by name; a request shows the year of birth
        alone, as its table did."""
        from accounts import virtual_members
        from accounts.models import VirtualMember

        invite = managing.issue_invite(self.coach)
        managing.ask(self.anna, invite.key)
        managing.accept(self.coach, self.anna.pk)
        zoe = _user("zoe")
        zoe.first_name, zoe.last_name, zoe.birth_date = "Zoe", "Zaitseva", datetime.date(2011, 5, 6)
        zoe.gender, zoe.city = User.Gender.FEMALE, "Shymkent"
        zoe.save()
        managing.ask(zoe, invite.key)
        virtual_members.consent(self.coach)
        boris = VirtualMember.objects.create(
            owner=self.coach, last_name="Abenov", first_name="Boris", gender="M", birth_date=datetime.date(2013, 2, 3)
        )
        page = self.client.get(self.profile).content.decode()
        rows = [
            page.index(f'id="member-{zoe.pk}"'),
            page.index(f'id="vm-{boris.pk}"'),
            page.index(f'id="member-{self.anna.pk}"'),
        ]
        self.assertEqual(rows, sorted(rows))  # Zaitseva waiting, then Abenov and Ivanova by name
        self.assertLess(page.index('id="managing-waiting"'), rows[0])
        self.assertEqual(page.count(">With an account</span>"), 2)
        self.assertEqual(page.count(">Without an account</span>"), 1)
        waiting = page[rows[0] : rows[1]]
        self.assertIn("2011", waiting)
        # a request waiting shows no more than its table did -- the year, the team -- not even in an attribute
        for hidden in ("06.05.2011", "2011-05-06", "Female", "Shymkent"):
            self.assertNotIn(hidden, waiting)
        self.assertIn("17.04.2009", page[rows[2] :])

    def test_the_link_is_made_shared_made_new_and_deleted(self):
        response = self._post("account_managing_issue")
        # back at the link: it sits above the list, which would scroll it out of sight (review, 2026-12-06)
        self.assertRedirects(response, f"{self.profile}#managing-link", fetch_redirect_response=False)
        first = f"http://testserver/en/accounts/managing/join/{managing.invite_of(self.coach).key}/"
        self.assertContains(self.client.get(self.profile), f'data-share-url="{first}"')
        self._post("account_managing_issue")
        page = self.client.get(self.profile)
        self.assertNotContains(page, first)
        self.assertContains(page, f"/en/accounts/managing/join/{managing.invite_of(self.coach).key}/")
        response = self._post("account_managing_delete")
        # back at the card's top, where "Create link" is again: the link's place holds only its words now
        self.assertRedirects(response, f"{self.profile}#managing", fetch_redirect_response=False)
        self.assertIsNone(managing.invite_of(self.coach))
        self.assertContains(self.client.get(self.profile), "Create link")

    def test_a_member_without_a_name_is_asked_for_one_before_a_link(self):
        """Whoever opens the link must see who asks: a nameless member would be shown as anybody."""
        nameless = _user("nameless")
        self.client.force_login(nameless)
        refusal = "Add your first and last name to your profile first: whoever opens your link must see who asks."
        page = self.client.get(self.profile)
        self.assertContains(page, refusal)
        self.assertNotContains(page, "Create link")
        response = self._post("account_managing_issue")
        # back at the link: it sits above the list, which would scroll it out of sight (review, 2026-12-06)
        self.assertRedirects(response, f"{self.profile}#managing-link", fetch_redirect_response=False)
        self.assertIsNone(managing.invite_of(nameless))
        self.assertContains(self.client.get(self.profile), refusal)
        nameless.first_name = "Ivan"
        nameless.save()
        self._post("account_managing_issue")
        self.assertIsNone(managing.invite_of(nameless), "a first name alone does not say who asks")

    def test_a_link_run_out_says_when_and_offers_a_new_one(self):
        managing.issue_invite(self.coach)
        ManagerInvite.objects.update(created_at=timezone.now() - ManagerInvite.LIFETIME)
        page = self.client.get(self.profile)
        self.assertContains(page, "Your link expired on")
        self.assertContains(page, "Create link")
        self.assertNotContains(page, "/accounts/managing/join/")

    def test_a_request_waits_with_what_tells_the_member_apart_and_is_accepted(self):
        managing.ask(self.anna, managing.issue_invite(self.coach).key)
        page = self.client.get(self.profile)
        self.assertContains(page, "Waiting for your answer")
        for text in ("Ivanova", "Anna", "Snow Leopards", "2009"):
            self.assertContains(page, text)
        self.assertNotContains(page, "17.04.2009")
        self.assertNotContains(page, "Accept all")
        self._post("account_managing_accept", self.anna.pk)
        self.assertTrue(managing.acts_for(self.coach, self.anna.pk))
        page = self.client.get(self.profile)
        self.assertNotContains(page, "Waiting for your answer")
        for text in ("Ivanova", "Anna", "17.04.2009", "Female", "Taraz", "Snow Leopards"):
            self.assertContains(page, text)
        self.assertNotContains(page, "anna@example.com")

    def test_each_persons_buttons_name_the_person_for_a_screen_reader(self):
        """Several "Remove" buttons in a row: each says whom, beginning with the word on screen."""
        managing.ask(self.anna, managing.issue_invite(self.coach).key)
        self.assertContains(self.client.get(self.profile), 'aria-label="Accept: Ivanova Anna"')
        managing.accept(self.coach, self.anna.pk)
        self.assertContains(self.client.get(self.profile), 'aria-label="Remove: Ivanova Anna"')
        self.client.force_login(self.anna)
        self.assertContains(self.client.get(self.profile), 'aria-label="Remove: Ivan Petrov"')

    def test_requests_are_rejected_one_by_one_or_answered_all_at_once(self):
        key = managing.issue_invite(self.coach).key
        boris, carl, dana = _user("boris"), _user("carl"), _user("dana")
        for member in (self.anna, boris):
            managing.ask(member, key)
        self.assertContains(self.client.get(self.profile), "Accept all")
        self._post("account_managing_reject", boris.pk)
        self.assertEqual([row.member for row in managing.waiting(self.coach)], [self.anna])
        for member in (boris, carl):
            managing.ask(member, key)
        self._post("account_managing_accept_all")
        self.assertEqual(managing.member_ids(self.coach), {self.anna.pk, boris.pk, carl.pk})
        managing.ask(dana, key)
        self._post("account_managing_reject_all")
        self.assertFalse(managing.waiting(self.coach).exists())

    def test_either_side_ends_it_from_its_own_section(self):
        managing.ask(self.anna, managing.issue_invite(self.coach).key)
        managing.accept(self.coach, self.anna.pk)
        self._post("account_managing_drop", self.anna.pk)
        self.assertFalse(ManagedMember.objects.exists())
        managing.ask(self.anna, managing.invite_of(self.coach).key)
        self.client.force_login(self.anna)
        page = self.client.get(self.profile)
        self.assertContains(page, "Waiting for confirmation")
        self.assertContains(page, "Withdraw")
        managing.accept(self.coach, self.anna.pk)
        self.assertContains(self.client.get(self.profile), "Remove")
        response = self._post("account_managing_leave", self.coach.pk)
        # the last one gone, so is their card: the page comes back to the card above it (review, 2026-12-06)
        self.assertRedirects(response, f"{self.profile}#managing", fetch_redirect_response=False)
        self.assertFalse(ManagedMember.objects.exists())

    def test_leaving_one_of_two_managers_comes_back_to_their_card(self):
        boris = _user("boris")
        for manager in (self.coach, boris):
            managing.ask(self.anna, managing.issue_invite(manager).key)
        self.client.force_login(self.anna)
        response = self._post("account_managing_leave", self.coach.pk)
        self.assertRedirects(response, f"{self.profile}#my-managers", fetch_redirect_response=False)

    def test_an_id_in_the_address_reaches_only_ones_own_rows(self):
        managing.ask(self.anna, managing.issue_invite(self.coach).key)
        stranger = _user("stranger")
        self.client.force_login(stranger)
        for name, args in (
            ("account_managing_accept", (self.anna.pk,)),
            ("account_managing_accept_all", ()),
            ("account_managing_drop", (self.anna.pk,)),
            ("account_managing_leave", (self.coach.pk,)),
            ("account_managing_delete", ()),
        ):
            self._post(name, *args)
        row = ManagedMember.objects.get()
        self.assertIsNone(row.accepted_at)
        self.assertIsNotNone(managing.invite_of(self.coach))

    def test_the_buttons_take_a_post_from_a_confirmed_member_only(self):
        self.assertEqual(self.client.get(reverse("account_managing_issue")).status_code, 405)
        self.client.logout()
        response = self._post("account_managing_issue")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])
        self.assertIsNone(managing.invite_of(self.coach))

    def test_a_members_gender_is_said_in_the_pages_language(self):
        managing.ask(self.anna, managing.issue_invite(self.coach).key)
        managing.accept(self.coach, self.anna.pk)
        with translation.override("ru"):
            self.assertContains(self.client.get("/ru/accounts/profile/"), gettext("Female"))
            self.assertNotEqual(gettext("Female"), "Female")

    def test_the_sections_speak_each_language(self):
        managing.ask(self.coach, managing.issue_invite(self.anna).key)
        managing.accept(self.anna, self.coach.pk)
        for lang in ("ru", "kk"):
            with self.subTest(lang), translation.override(lang):
                page = self.client.get(f"/{lang}/accounts/profile/")
                for text in (
                    gettext("Managing registrations, photos and training"),
                    gettext("Who may manage my registrations, photos and training"),
                    gettext("Add a person"),
                    translation.pgettext("a person from a list", "Remove"),
                ):
                    self.assertContains(page, text)
                for heading in (
                    "Managing registrations, photos and training",
                    "With an account",
                    "Without an account",
                    "For your coach or another mentor to manage your registrations, photos and training, open "
                    "the link they send you.",
                ):
                    self.assertNotEqual(gettext(heading), heading)
