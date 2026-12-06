"""The cabinet's sections come in the order the maintainer set (2026-12-06), the theme inside the profile's card."""

import datetime

from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from calendar_app.models import Competition
from registrations.models import CompetitionRegistration
from tests.language_urls import in_language
from tests.test_event_photos import EventPhotosTestCase, _index, _photo

# Each section by a mark only it carries, in the order the page shows them.
ORDER = [
    "<strong>Email:</strong>",  # the profile's data
    'class="skin-name"',  # the theme, the data's last line
    ">Edit profile</a>",  # the profile card's footer
    ">Contact site owners</div>",
    ">Active registrations</h2>",
    ">My race photos</h2>",
    ">My registrations</h2>",
    'id="virtual-rides"',
    'id="managing"',  # the people whose registrations and photos the member handles, of both kinds in one card
    'id="virtual-members"',  # inside it: the form to add a person without an account
    'id="services"',
    'id="role"',
    ">My submissions</h2>",  # the events, articles and news sent, in one table
    ">API access</div>",
    'id="service-accounts"',
]


class CabinetOrderTests(EventPhotosTestCase):
    def test_every_section_comes_in_the_maintainers_order(self):
        # an owner sees every section: the service accounts are theirs alone
        owner = User.objects.create_user(username="o@x.kz", email="o@x.kz", password="pw", role=User.Role.OWNER)
        ridden = self._registration()  # a race ridden, with a photo of its bib: the race photos
        ridden.user = owner
        ridden.save(update_fields=["user"])
        self._bib(ridden, "12")
        self._publish(_index([_photo(1, [("12", "accepted", "ocr")])]))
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
        self.client.force_login(owner)

        page = self.client.get(in_language(reverse("account_profile"), "en")).content.decode()

        at = {mark: page.find(mark) for mark in ORDER}
        self.assertNotIn(-1, at.values(), at)
        self.assertEqual(sorted(ORDER, key=at.__getitem__), ORDER)
        self.assertLess(at[ORDER[-1]], page.rindex('href="/en/accounts/logout/"'))  # Log out stays last

    def test_a_guest_sees_the_profile_without_the_theme_the_services_and_the_role(self):
        guest = User.objects.create_user(username="g@x.kz", email="g@x.kz", password="pw", role=User.Role.GUEST)
        self.client.force_login(guest)

        page = self.client.get(in_language(reverse("account_profile"), "en")).content.decode()

        shown = [mark for mark in ORDER if mark in page]
        self.assertEqual(shown, ["<strong>Email:</strong>", ">Edit profile</a>", 'id="services"', 'id="role"'])
