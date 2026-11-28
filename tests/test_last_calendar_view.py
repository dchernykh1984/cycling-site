"""The calendar's view a reader chose last is the one they come back to from elsewhere on the site."""

import datetime

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from calendar_app import last_view
from calendar_app.models import Competition
from cycling_site import skins
from tests.language_urls import in_language


def _ru(name, *args):
    return in_language(reverse(name, args=args), "ru")


class LastCalendarViewTests(TestCase):
    def menu_link(self):
        """The calendar's link in the menu of a page elsewhere on the site."""
        page = self.client.get(_ru("news_index")).content.decode()
        return next(
            href for href in (_ru(name) for name in last_view.VIEWS) if f'class="nav-link" href="{href}"' in page
        )

    def test_a_reader_who_never_chose_is_led_to_the_month(self):
        self.assertEqual(self.menu_link(), _ru("calendar"))

    def test_each_view_opened_is_the_one_the_menu_leads_back_to_in_every_skin(self):
        for key in skins.registry():
            for name in ("calendar_list", "calendar_map", "calendar"):
                with self.subTest(skin=key, view=name):
                    self.client.cookies[skins.COOKIE] = key
                    opened = self.client.get(_ru(name))
                    self.assertEqual(opened.cookies[last_view.COOKIE].value, name)
                    self.assertEqual(self.menu_link(), _ru(name))

    def test_a_cookie_that_names_no_view_leads_to_the_month(self):
        self.client.cookies[last_view.COOKIE] = "competition_delete"
        self.assertEqual(self.menu_link(), _ru("calendar"))

    def test_an_event_deleted_comes_back_to_the_view_left_last_and_its_page_leads_there(self):
        author = User.objects.create_user(
            username="a@example.com", email="a@example.com", password="pw", role=User.Role.ORGANIZER
        )
        event = Competition.objects.create(
            title_ru="Race", date_start=datetime.date.today(), submitted_by=author, status=Competition.Status.APPROVED
        )
        self.client.force_login(author)
        self.client.get(_ru("calendar_map"))
        page = self.client.get(_ru("competition_detail", event.pk)).content.decode()
        self.assertIn(f'<li class="breadcrumb-item"><a href="{_ru("calendar_map")}">', page)
        deleted = self.client.post(_ru("competition_delete", event.pk))
        self.assertRedirects(deleted, _ru("calendar_map"), fetch_redirect_response=False)
