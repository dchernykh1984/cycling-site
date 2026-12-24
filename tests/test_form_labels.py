"""Every field a person fills in has its label: a screen reader says it, and a tap on the words sets the cursor."""

from html.parser import HTMLParser

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from calendar_app.models import Competition
from registrations.tests import make_competition, make_open_competition, make_registration, make_user


class _Fields(HTMLParser):
    """The fields inside a page's content without a label: neither `for` their id nor round them."""

    def __init__(self, page):
        super().__init__()
        self.labelled, self.fields, self.in_label = set(), [], False
        self.feed(page.split("<main", 1)[1].split("</main>", 1)[0])
        self.nameless = [name for field, name, inside in self.fields if not inside and field not in self.labelled]

    def handle_starttag(self, tag, attrs):
        given = dict(attrs)
        if tag == "label":
            self.in_label = True
            self.labelled.add(given.get("for"))
        elif tag in ("input", "select", "textarea") and given.get("type") not in ("hidden", "submit"):
            self.fields.append((given.get("id"), given.get("name"), self.in_label or "aria-label" in given))

    def handle_endtag(self, tag):
        if tag == "label":
            self.in_label = False


class FormLabelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organizer = make_user("label_organizer", role=User.Role.ORGANIZER)
        cls.admin = make_user("label_admin", role=User.Role.ADMIN)
        cls.rider = make_user("label_rider")
        cls.event = make_open_competition(title="Autumn Gorge Race", submitted_by=cls.organizer)
        cls.entry = make_registration(cls.event, user=cls.rider)
        cls.waiting = [
            make_competition(title=f"Waiting {n}", status=Competition.Status.PENDING_APPROVAL) for n in (1, 2)
        ]

    def _page(self, by, address):
        self.client.force_login(by)
        return self.client.get(address)

    def test_every_field_has_its_label(self):
        event, entry = self.event.pk, self.entry.pk
        for by, address in (
            (self.rider, reverse("registrations:edit_registration", args=[event, entry])),
            (self.organizer, reverse("registrations:edit_registration", args=[event, entry])),
            (self.organizer, reverse("registrations:manual_add", args=[event])),
            (self.rider, reverse("competition_detail", args=[event])),
            (self.admin, reverse("competition_detail", args=[self.waiting[0].pk])),
            (self.admin, reverse("calendar_moderate")),
            (self.admin, reverse("location_add")),
        ):
            with self.subTest(address=address, by=by.username):
                fields = _Fields(self._page(by, address).content.decode())
                self.assertTrue(fields.fields)
                self.assertEqual([name for name in fields.nameless if name != "body"], [])  # a comment's placeholder

    def test_the_pages_of_an_entry_name_its_event_and_lead_to_it(self):
        event = self.event.pk
        link = f'<a href="{reverse("competition_detail", args=[event])}">Autumn Gorge Race</a>'
        for name, args in (("edit_registration", [event, self.entry.pk]), ("manual_add", [event])):
            page = self._page(self.organizer, reverse(f"registrations:{name}", args=args))
            self.assertContains(page, link, html=True)
