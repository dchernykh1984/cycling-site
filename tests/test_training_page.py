"""The Training page (FR-712-001..004, decision 18): signed-in members only, three parts each its own address, a
member's own or one their reader mentors, the mentor notice once."""

import datetime
import uuid

from allauth.account.models import EmailAddress
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts import managing
from accounts.models import ManagedMember, User, VirtualMember
from tests.test_virtual_ride_intervals import _connected
from training.models import OwnPlanMoved


def _user(name, confirmed=True):
    user = User.objects.create_user(
        username=name, email=f"{name}@example.com", password="pw", api_token=uuid.uuid4(), role=User.Role.PARTICIPANT
    )
    EmailAddress.objects.create(user=user, email=user.email, verified=confirmed, primary=True)
    return user


class TrainingPageTests(TestCase):
    def setUp(self):
        self.member, self.mentor = _user("member"), _user("mentor")
        self.link = ManagedMember.objects.create(manager=self.mentor, member=self.member, accepted_at=timezone.now())

    def test_a_visitor_is_sent_to_sign_in_and_the_menu_names_training_to_members_alone(self):
        url = reverse("training_plan")
        answer = self.client.get(url)
        assert answer.status_code == 302 and reverse("account_login") in answer["Location"]
        # the menu of any page of the site's own layout: the sign-in page's for a visitor, the profile's for a member
        assert f'href="{url}"' not in self.client.get(reverse("account_login")).content.decode()
        self.client.force_login(self.member)
        assert f'href="{url}"' in self.client.get(reverse("account_profile")).content.decode()

    def test_each_part_is_its_own_address_the_one_on_screen_marked(self):
        self.client.force_login(self.member)
        for name in ("training_plan", "training_progress", "training_records"):
            page = self.client.get(reverse(name)).content.decode()
            assert f'href="{reverse(name)}" class="btn btn-outline-secondary active" aria-current="page"' in page, name

    def test_the_history_s_button_is_over_every_part_until_it_is_read_then_at_the_foot_of_progress(self):
        """(the maintainer, issue #834) At the foot of Progress nobody found it; read, it waits there for rides put into
        intervals.icu later."""
        block = '<div id="training-history" class="mb-3"'

        def pages():
            names = ("training_plan", "training_progress", "training_records")
            return [self.client.get(reverse(name)).content.decode() for name in names]

        self.client.force_login(self.member)
        assert not any("training-history" in page for page in pages())
        connection = _connected(self.member)
        assert all(0 < page.index(f"{block}>") < page.index("training-parts") for page in pages())
        connection.history_read_at = timezone.now()
        connection.save()
        plan, progress, records = pages()
        assert f"{block} hidden>" in progress and "training-history" not in plan + records

    def test_a_mentor_opens_their_member_s_training_and_nobody_else_s(self):
        self.client.force_login(self.mentor)
        page = self.client.get(reverse("training_progress") + f"?member={self.member.pk}")
        assert page.status_code == 200 and self.member.public_display_name in page.content.decode()
        assert f'"member": {self.member.pk}' in page.content.decode()
        stranger = _user("stranger")
        self.client.force_login(stranger)
        assert self.client.get(reverse("training_plan") + f"?member={self.member.pk}").status_code == 404

    def test_one_who_may_coach_is_told_how_their_people_come_here_until_somebody_did(self):
        coach = _user("coach")
        self.client.force_login(coach)
        told = lambda url: 'id="training-offer-people"' in self.client.get(url).content.decode()  # noqa: E731
        plan = reverse("training_plan")
        assert not told(plan)  # neither people nor a link: nothing shows that they coach
        managing.issue_invite(coach)
        assert told(plan) and not told(reverse("training_progress"))
        managing.delete_invite(coach)
        VirtualMember.objects.create(
            owner=coach, last_name="Kim", first_name="Oleg", gender="M", birth_date=datetime.date(2012, 5, 1)
        )
        assert told(plan)
        ManagedMember.objects.create(manager=coach, member=self.member)
        assert told(plan)  # asked and not accepted yet
        ManagedMember.objects.filter(manager=coach).update(accepted_at=timezone.now())
        assert not told(plan) and not told(f"{plan}?member={self.member.pk}")

    def test_the_notice_shows_to_the_member_until_closed_and_never_to_the_mentor(self):
        ManagedMember.objects.update(training_told=False)
        self.client.force_login(self.member)
        assert "training-notice" in self.client.get(reverse("training_plan")).content.decode()
        self.link.training_told = True
        self.link.save(update_fields=["training_told"])
        assert "training-notice" not in self.client.get(reverse("training_plan")).content.decode()

    def test_an_address_not_yet_confirmed_is_sent_to_confirm_it(self):
        waiting = _user("waiting", confirmed=False)
        waiting.role = User.Role.GUEST
        waiting.save(update_fields=["role"])
        self.client.force_login(waiting)
        assert self.client.get(reverse("training_plan")).status_code == 302

    def test_a_plan_that_could_not_be_read_is_told_in_words_that_fit_the_mentor_too(self):
        # (review) the mentor reading their member's page was told of "your" virtual ride's settings
        OwnPlanMoved.objects.create(user=self.member, unreadable=True)
        self.client.force_login(self.mentor)
        page = self.client.get("/en" + reverse("training_plan")[3:] + f"?member={self.member.pk}").content.decode()
        assert "The plan kept in the virtual ride" in page and "settings could not be read" in page
        assert "your virtual ride" not in page

    def test_opening_training_moves_the_ride_s_own_plan_once(self):
        self.client.force_login(self.member)
        self.client.get(reverse("training_plan"))
        assert OwnPlanMoved.objects.filter(user=self.member).exists()


class ProfileNoticeTests(TestCase):
    def test_the_profile_tells_the_member_once_beside_their_mentor_and_closes_it_there(self):
        member, mentor = _user("member"), _user("mentor")
        ManagedMember.objects.create(manager=mentor, member=member, accepted_at=timezone.now(), training_told=False)
        self.client.force_login(member)
        profile = reverse("account_profile")
        assert reverse("training_notice_seen") in self.client.get(profile).content.decode()
        answer = self.client.post(reverse("training_notice_seen"))
        assert answer.status_code == 302 and answer["Location"].endswith("#my-managers")
        assert reverse("training_notice_seen") not in self.client.get(profile).content.decode()


def test_the_page_s_units_come_in_its_language():
    # (review) "5 s", "152 bpm" and "W" stood in English beside "FTP now: 250 W" in Russian; an effort's lengths are
    # said as the ride page says them
    from django.utils import translation

    from training.words import words

    with translation.override("en"):
        en = words()
    with translation.override("ru"):
        ru = words()
    assert (en["w"], en["bpm"], en["len_s"], en["len_min"], en["len_h"]) == (
        "W", "bpm", "%(seconds)s s", "%(minutes)s min", "%(hours)s h",
    )  # fmt: skip
    # Russian from code points: the source stays ASCII
    watts, beats = "\u0412\u0442", "\u0443\u0434/\u043c\u0438\u043d"
    assert (ru["w"], ru["bpm"], ru["len_s"]) == (watts, beats, "%(seconds)s \u0441")
