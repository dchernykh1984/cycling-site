"""The cabinet's sections come in the order the maintainer set (2026-12-06), the theme inside the profile's card,
and every one of them looks alike: a card that folds by its header (2026-12-07)."""

import datetime
import itertools
import re

from bs4 import BeautifulSoup
from django.urls import reverse
from django.utils import timezone

from accounts import managing, virtual_members
from accounts.cabinet import Section
from accounts.models import User, VirtualMember
from calendar_app.models import Competition, Discipline, DisciplineCategory
from protocols.models import Protocol
from ratings.models import RatingGroup
from registrations.models import CompetitionRegistration
from tests.language_urls import in_language
from tests.test_event_photos import EventPhotosTestCase, _index, _photo

# Each section by a mark only it carries, in the order the page shows them.
from tracking.models import EventTracking, TrackerKey

ORDER = [
    "<strong>Email:</strong>",  # the member's details
    'class="skin-name"',  # the theme, the details' last line
    ">Edit profile</a>",  # the details' footer
    'id="contact"',
    'id="active-registrations"',
    'id="race-photos"',
    'id="registrations"',
    'id="ratings"',  # the member's places in the participants' rating, after their registrations
    'id="virtual-rides"',
    'id="tracker-phones"',  # the phones sending the member's tracks (issue #447), after their rides
    'id="managing"',  # the people whose registrations and photos the member handles, of both kinds in one card
    'id="virtual-members"',  # inside it: the form to add a person without an account
    'id="services"',
    'id="role"',
    'id="added-by-me"',  # the events, articles and news sent, in one table
    'id="api"',
    'id="service-accounts"',
]


class CabinetOrderTests(EventPhotosTestCase):
    def _cabinet_with_every_section(self) -> str:
        # an owner sees every section: the service accounts are theirs alone
        owner = User.objects.create_user(username="o@x.kz", email="o@x.kz", password="pw", role=User.Role.OWNER)
        ridden = self._registration()  # a race ridden, with a photo of its bib: the race photos
        ridden.user = owner
        ridden.save(update_fields=["user"])
        self._bib(ridden, "12")
        self._publish(_index([_photo(1, [("12", "accepted", "ocr")])]))
        # a phone that sends the member's track for a race of today: the tracker phones (issue #447), which list only
        # the phones that still send
        today = Competition.objects.create(title_ru="Today", date_start=timezone.localdate())
        EventTracking.objects.create(competition=today, enabled=True)
        riding = CompetitionRegistration.objects.create(
            competition=today,
            user=owner,
            first_name="O",
            last_name="O",
            birth_date=datetime.date(1990, 1, 1),
            gender="M",
        )
        TrackerKey.objects.create(user=owner, registration=riding, digest="d" * 64, installation="a" * 32)
        # a result the participants' rating reads (issue #436): the race rated, its final protocol naming the bib
        xco = Discipline.objects.create(name="XCO", category=DisciplineCategory.objects.create(name="Cycling"))
        self.race.disciplines.set([xco])
        RatingGroup.objects.create(name_en="MTB").disciplines.set([xco])
        columns = [{"id": "place", "role": "place"}, {"id": "bib", "role": "bib"}, {"id": "name", "role": "name"}]
        rows = [{"cells": {"place": "1", "bib": "12", "name": "Ivanov Ivan"}}]
        Protocol.objects.create(
            competition=self.race,
            protocol_type="absolute",
            is_live=False,
            document={"schema": 1, "sections": [{"type": "table", "columns": columns, "rows": rows}]},
        )
        coming = Competition.objects.create(  # a race still taking entries: the active registrations
            title_ru="Coming race",
            date_start=timezone.localdate() + datetime.timedelta(days=30),
            status=Competition.Status.APPROVED,
            registration_enabled=True,
        )
        CompetitionRegistration.objects.create(
            competition=coming,
            user=owner,
            first_name="O",
            last_name="W",
            birth_date=datetime.date(1990, 1, 1),
            gender="M",
        )
        coach = User.objects.create_user(username="c@x.kz", email="c@x.kz", password="pw", role=User.Role.PARTICIPANT)
        managing.ask(owner, managing.issue_invite(coach).key)  # somebody asks to manage the owner's: who may manage
        self.client.force_login(owner)
        return self.client.get(in_language(reverse("account_profile"), "en")).content.decode()

    def test_every_section_comes_in_the_maintainers_order(self):
        page = self._cabinet_with_every_section()

        at = {mark: page.find(mark) for mark in ORDER}
        self.assertNotIn(-1, at.values(), at)
        self.assertEqual(sorted(ORDER, key=at.__getitem__), ORDER)
        self.assertLess(at[ORDER[-1]], page.rindex('href="/en/accounts/logout/"'))  # Log out stays last

    def test_the_race_photos_header_counts_the_photos(self):
        """The number beside "My race photos" is how many photos there are, not how many races (the maintainer,
        2026-12-07): one album of three reads 3."""
        member = User.objects.create_user(username="p@x.kz", email="p@x.kz", password="pw", role=User.Role.PARTICIPANT)
        ridden = self._registration()
        ridden.user = member
        ridden.save(update_fields=["user"])
        self._bib(ridden, "12")
        self._publish(_index([_photo(n, [("12", "accepted", "ocr")]) for n in (1, 2, 3)]))
        self.client.force_login(member)
        page = BeautifulSoup(self.client.get(in_language(reverse("account_profile"), "en")).content, "html.parser")
        self.assertEqual(page.select_one(f"#{Section.RACE_PHOTOS.value} > summary .badge").get_text(strip=True), "3")

    def test_a_photo_of_two_people_the_member_looks_after_counts_once(self):
        """A coach's group shot shows two of the people they look after: one photo, counted once (review,
        2026-12-07) -- the cards say each person's, the header how many photos there are."""
        member = User.objects.create_user(username="c@x.kz", email="c@x.kz", password="pw", role=User.Role.PARTICIPANT)
        own = self._registration()
        own.user = member
        own.save(update_fields=["user"])
        self._bib(own, "12")
        virtual_members.consent(member)
        born = datetime.date(2014, 1, 1)
        kid = VirtualMember.objects.create(owner=member, last_name="Kim", first_name="A", gender="F", birth_date=born)
        theirs = CompetitionRegistration.objects.create(
            competition=self.race, first_name="A", last_name="Kim", birth_date=born, gender="F", virtual_member=kid
        )
        self._bib(theirs, "13")
        both, alone = [("12", "accepted", "ocr"), ("13", "accepted", "ocr")], [("12", "accepted", "ocr")]
        self._publish(_index([_photo(1, both), _photo(2, alone), _photo(3, alone)]))
        self.client.force_login(member)
        page = BeautifulSoup(self.client.get(in_language(reverse("account_profile"), "en")).content, "html.parser")
        self.assertEqual(page.select_one(f"#{Section.RACE_PHOTOS.value} > summary .badge").get_text(strip=True), "3")

    def test_every_section_is_one_folding_card(self):
        """The cabinet's sections look alike (the maintainer, 2026-12-07): each block of the page's column is a card
        folding by its header, kept under its key -- never a list under a bare heading, never a card of another kind.
        A section added any other way, or left out of cabinet.Section, fails here."""
        page = BeautifulSoup(self._cabinet_with_every_section(), "html.parser")
        column = page.find("details", attrs={"data-section": Section.DETAILS.value}).parent
        blocks = [block for block in column.find_all(recursive=False) if block.name not in ("h1", "script", "hr", "a")]

        nested = {Section.PEOPLE_FILTERS}  # inside the card of the people the member handles
        self.assertEqual([block.get("data-section") for block in blocks], [s.value for s in Section if s not in nested])
        for block in blocks:
            with self.subTest(block.get("data-section")):
                self.assertEqual(block.name, "details")
                self.assertLessEqual({"card", "cabinet-section"}, set(block["class"]))
                header = block.find(recursive=False)
                self.assertEqual(header.name, "summary")
                self.assertIn("card-header", header["class"])
                self.assertIsNotNone(header.find("h2", class_="cabinet-section-title"))  # its title, a heading

    def test_the_headings_go_down_a_level_at_a_time(self):
        """A screen reader moves by headings: the page's h1, each section's title an h2, what is inside them h3 --
        a level skipped reads as a section missing (review, 2026-12-07)."""
        page = BeautifulSoup(self._cabinet_with_every_section(), "html.parser")
        column = page.find("details", attrs={"data-section": Section.DETAILS.value}).parent
        levels = [int(heading.name[1]) for heading in column.find_all(re.compile(r"^h[1-6]$"))]
        self.assertEqual(levels[0], 1)
        self.assertEqual([b for a, b in itertools.pairwise(levels) if b > a + 1], [], levels)
        self.assertEqual(levels.count(2), len([s for s in Section if s != Section.PEOPLE_FILTERS]))

    def test_a_guest_sees_the_profile_without_the_theme_the_services_and_the_role(self):
        guest = User.objects.create_user(username="g@x.kz", email="g@x.kz", password="pw", role=User.Role.GUEST)
        self.client.force_login(guest)

        page = self.client.get(in_language(reverse("account_profile"), "en")).content.decode()

        shown = [mark for mark in ORDER if mark in page]
        self.assertEqual(shown, ["<strong>Email:</strong>", ">Edit profile</a>", 'id="services"', 'id="role"'])
