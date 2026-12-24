"""The events list offers registration that runs on this site, not only an external link.

An event taking entries here has no registration URL to copy into the row -- the URL field is
for registration somewhere else -- so the row used to show nothing at all, and a reader scanning
the list had no idea they could sign up in one click.
"""

import datetime

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from calendar_app.models import Competition
from tests.language_urls import in_language

LIST_URL = reverse("calendar_list")


def _event(title, **kwargs):
    defaults = {
        "title_ru": title,
        # Exercise registration links inside the list's current-month window.
        "date_start": timezone.localdate(),
        "status": Competition.Status.APPROVED,
    }
    defaults.update(kwargs)
    comp = Competition.objects.create(**defaults)
    if comp.registration_enabled:
        comp.registration_categories.create(name="All")
    return comp


def _register_url(comp):
    return reverse("registrations:register", args=[comp.pk])


class ListSiteRegistrationTests(TestCase):
    def test_open_registration_here_is_linked_from_the_list(self):
        comp = _event("Signs up here", registration_enabled=True)
        self.assertContains(self.client.get(LIST_URL), f'href="{_register_url(comp)}"')

    def test_closed_registration_here_is_not_linked(self):
        comp = _event(
            "Closed here",
            registration_enabled=True,
            registration_deadline=timezone.now() - datetime.timedelta(days=1),
        )
        self.assertNotContains(self.client.get(LIST_URL), _register_url(comp))

    def test_a_full_event_is_not_linked(self):
        """An open window is not enough: a full event would not take the entry."""
        comp = _event("Full here", registration_enabled=True, max_participants=0)
        self.assertNotContains(self.client.get(LIST_URL), _register_url(comp))

    def test_registration_here_wins_over_an_external_link(self):
        """One Register button per row, and it is the one the organizer switched on."""
        comp = _event("Both", registration_enabled=True, url_registration="https://example.com/signup")
        response = self.client.get(LIST_URL)
        self.assertContains(response, f'href="{_register_url(comp)}"')
        self.assertNotContains(response, "https://example.com/signup")

    def test_the_event_s_page_and_the_list_offer_one_button_ours_wherever_it_is_on(self):
        # a link beside the site's own registration, or once it had closed, was a second way in (2026-12-24)
        elsewhere = "https://example.com/signup"
        yesterday = timezone.now() - datetime.timedelta(days=1)
        for ours, closed, link, offered in (
            (True, False, True, "ours"),
            (True, True, True, None),
            (False, False, True, elsewhere),
            (False, False, False, None),
        ):
            with self.subTest(ours=ours, closed=closed, link=link):
                comp = _event(
                    "One button",
                    registration_enabled=ours,
                    registration_deadline=yesterday if closed else None,
                    url_registration=elsewhere if link else "",
                )
                comp.registration_categories.create(name="Everyone")
                for address in (LIST_URL, comp.get_absolute_url()):
                    page = self.client.get(address)
                    self.assertEqual(f'href="{_register_url(comp)}"' in page.content.decode(), offered == "ours")
                    self.assertEqual(f'href="{elsewhere}"' in page.content.decode(), offered == elsewhere)
                comp.delete()

    def test_an_external_link_is_still_offered(self):
        _event("Elsewhere", url_registration="https://example.com/signup")
        self.assertContains(self.client.get(LIST_URL), 'href="https://example.com/signup"')

    def test_the_link_keeps_the_reader_in_their_language(self):
        comp = _event("Signs up here", registration_enabled=True)
        response = self.client.get(in_language(LIST_URL, "kk"))
        self.assertContains(response, f'href="{in_language(_register_url(comp), "kk")}"')

    def test_rows_without_a_limit_cost_no_extra_queries(self):
        """Asking an event whether it is open must not become one query per row."""
        _event("First", registration_enabled=True)
        self.client.get(LIST_URL)  # warm the per-process caches
        with CaptureQueriesContext(connection) as one:
            self.client.get(LIST_URL)
        for i in range(5):
            _event(f"More {i}", registration_enabled=True)
        with CaptureQueriesContext(connection) as six:
            self.client.get(LIST_URL)
        self.assertEqual(len(six.captured_queries), len(one.captured_queries))

    def test_the_entries_that_fill_a_limit_are_counted_once_for_the_page(self):
        """(review) An event with a limit, its own or one on every category, asked for its count by itself."""

        def limited(name, places):
            by_itself = _event(f"{name}, its own", registration_enabled=True, max_participants=places)
            by_category = _event(f"{name}, its category's", registration_enabled=True)
            by_category.registration_categories.update(max_participants=places)
            return by_itself, by_category

        full = limited("Full", 1)
        for comp in full:
            comp.registrations.create(
                category=comp.registration_categories.get(),
                first_name="A",
                last_name="B",
                gender="M",
                birth_date=datetime.date(1990, 1, 1),
            )
        self.client.get(LIST_URL)  # warm the per-process caches
        with CaptureQueriesContext(connection) as two:
            self.client.get(LIST_URL)
        roomy = [comp for i in range(3) for comp in limited(f"With room {i}", 2)]
        with CaptureQueriesContext(connection) as eight:
            page = self.client.get(LIST_URL)
        self.assertEqual(len(eight.captured_queries), len(two.captured_queries))
        self.assertEqual(page.context["registration_open_ids"], {comp.pk for comp in roomy})
        self.assertNotContains(page, _register_url(full[0]))
