"""Reviews of an event by the members who took part in it (issue #436): who is asked and when, what a
review keeps -- nothing of its author -- and that rating or refusing is the one answer."""

import datetime
from http import HTTPStatus

from django.contrib.messages import get_messages
from django.core.cache import cache
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone, translation

from accounts.models import User, VirtualMember
from audit.models import AuditLog
from event_photos.models import IssuedBib
from protocols.models import Protocol
from ratings import rules
from ratings.models import Review, ReviewMark
from registrations.tests import make_competition, make_registration, make_user
from tests.test_virtual_members import _bearer

# The events below have no place, so their days are counted in UTC
TODAY = datetime.datetime.now(datetime.UTC).date()


def _url(name, **kwargs):
    with translation.override("en"):
        return reverse(name, kwargs=kwargs)


def _protocol(competition, rows, document=True):
    """A protocol the timing programs sent: the data with a bib column, or the HTML alone."""
    columns = [{"id": "bib", "label": "Bib", "role": "bib"}, {"id": "name", "label": "Name", "role": "name"}]
    data = {"schema": 1, "sections": [{"type": "table", "columns": columns, "rows": rows}]} if document else None
    return Protocol.objects.create(competition=competition, protocol_type="absolute", document=data)


def _row(bib, status=None):
    row = {"cells": {"bib": bib, "name": "A rider"}}
    if status:
        row["status"] = status
    return row


LOCAL_CACHE = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "ratings-tests"}}


class ReviewTests(TestCase):
    def setUp(self):
        self.organizer = make_user("org", role=User.Role.ORGANIZER, first_name="Pavel", last_name="Org")
        self.rider = make_user("rider", first_name="Dana", last_name="Kim")
        self.event = self._event(TODAY - datetime.timedelta(days=1))
        self.entry = self._enter(self.event, self.rider, "7")
        _protocol(self.event, [_row("7"), _row("8", "dns"), _row("9", "dnf")])

    def _event(self, day, organizer=None):
        return make_competition(title="Autumn Cup", date_start=day, submitted_by=organizer or self.organizer)

    def _enter(self, event, user, bib, **kwargs):
        entry = make_registration(event, user=user, **kwargs)
        IssuedBib.objects.create(competition=event, registration=entry, bib=bib)
        return entry

    def test_a_member_the_protocol_lists_is_asked_from_the_day_after_the_last_day(self):
        self.client.force_login(self.rider)
        self.assertContains(self.client.get(_url("news_index")), "review-requests")
        self.assertEqual(rules.reviewable(self.rider), [self.event])
        # today as it is now: TODAY is the day the run began on, over by now where midnight has passed since
        today = self._event(datetime.datetime.now(datetime.UTC).date())
        self._enter(today, self.rider, "7")
        _protocol(today, [_row("7")])
        self.assertEqual(rules.reviewable(self.rider), [self.event])  # not on the day itself

    def test_the_banner_asks_about_two_events_at_a_time_the_latest_first(self):
        """The rest wait their turn, none dropped: each answer brings the next one up."""
        for days, title in ((3, "Spring Cup"), (2, "Summer Cup")):
            event = make_competition(
                title=title, date_start=TODAY - datetime.timedelta(days=days), submitted_by=self.organizer
            )
            self._enter(event, self.rider, "7")
            _protocol(event, [_row("7")])
        self.client.force_login(self.rider)
        banner = self.client.get(_url("news_index")).content.decode()
        self.assertIn("Rate: Autumn Cup", banner)
        self.assertIn("Rate: Summer Cup", banner)
        self.assertNotIn("Rate: Spring Cup", banner)
        self.assertEqual(len(rules.reviewable(self.rider)), 3)
        rules.answer(self.rider, self.event)
        self.assertIn("Rate: Spring Cup", self.client.get(_url("news_index")).content.decode())

    @override_settings(CACHES=LOCAL_CACHE)
    def test_the_banner_reads_no_more_events_than_it_shows(self):
        """A member with many events left unanswered costs a page no more than one with two."""
        cache.clear()
        for days in range(2, 8):
            event = make_competition(
                title=f"Race {days}", date_start=TODAY - datetime.timedelta(days=days), submitted_by=self.organizer
            )
            self._enter(event, self.rider, "7")
            _protocol(event, [_row("7")])
        self.client.force_login(self.rider)
        with CaptureQueriesContext(connection) as queries:
            self.client.get(_url("news_index"))
        read = [q["sql"] for q in queries.captured_queries if 'FROM "protocols_protocol"' in q["sql"]]
        self.assertEqual(len(read), rules.ASKED_AT_ONCE * 2)  # each event's protocols: their state, then the bibs

    def test_nobody_is_asked_who_did_not_start_or_whose_event_the_agents_posted(self):
        cases = {
            "did not start": ("8", {}),
            "did not finish, but started": ("9", {}),
            "entry rejected": ("7", {"is_rejected": True}),
        }
        for name, (bib, extra) in cases.items():
            with self.subTest(name):
                member = make_user(f"m{bib}{len(extra)}")
                self._enter(self.event, member, bib, **extra)
                expected = [self.event] if name == "did not finish, but started" else []
                self.assertEqual(rules.reviewable(member), expected)
        agent = make_user("agent", is_service_account=True)
        agents_event = self._event(TODAY - datetime.timedelta(days=2), organizer=agent)
        self._enter(agents_event, self.rider, "3")
        _protocol(agents_event, [_row("3")])
        html_only = self._event(TODAY - datetime.timedelta(days=3))
        self._enter(html_only, self.rider, "5")
        _protocol(html_only, [], document=False)
        disputed = self._event(TODAY - datetime.timedelta(days=4))
        entry = self._enter(disputed, self.rider, "6")
        IssuedBib.objects.filter(registration=entry).update(state=IssuedBib.State.CONFLICT)
        _protocol(disputed, [_row("6")])
        self.assertEqual(rules.reviewable(self.rider), [self.event])

    def test_a_cups_standings_do_not_tell_who_started(self):
        """They list everybody of the stages without a mark, a rider who missed them all too."""
        absent = make_user("absent")
        self._enter(self.event, absent, "8")  # dns in the race itself
        cup = _protocol(make_competition(title="x"), [_row("7"), _row("8")]).document
        Protocol.objects.create(
            competition=self.event,
            section=2,
            protocol_type="absolute",
            document=cup | {"generator": {"name": "CupProtocolGenerator"}},
        )
        self.assertEqual(rules.reviewable(absent), [])
        self.assertEqual(rules.reviewable(self.rider), [self.event])

    def test_the_member_who_entered_people_without_an_account_is_asked_once_however_many(self):
        """Such a person has no account to answer with: a child, or one who never signed up. The member who
        added and entered them answers instead, and weighs as one participant whatever their number."""
        coach = make_user("coach")
        kids = [
            VirtualMember.objects.create(
                owner=coach, last_name="Lee", first_name=name, gender="F", birth_date=datetime.date(2012, 3, 4)
            )
            for name in ("Ann", "Bea")
        ]
        for kid, bib in zip(kids, ("12", "13"), strict=True):
            self._enter(self.event, None, bib, virtual_member=kid, registered_by=coach)
        Protocol.objects.filter(competition=self.event).update(
            document={
                "sections": [{"columns": [{"id": "bib", "role": "bib"}], "rows": [_row(b) for b in "7 12 13".split()]}]
            }
        )
        not_started = self._event(TODAY - datetime.timedelta(days=2))
        self._enter(not_started, None, "14", virtual_member=kids[0], registered_by=coach)
        _protocol(not_started, [_row("14", "dns")])
        self.assertEqual(rules.reviewable(coach), [self.event])
        self.assertTrue(rules.answer(coach, self.event, {"overall": 4}))
        self.assertEqual(Review.objects.count(), 1)
        self.assertEqual(rules.reviewable(coach), [])

    def test_an_event_by_invitation_asks_its_participants_as_any_other(self):
        private = make_competition(
            title="Private ride",
            date_start=TODAY - datetime.timedelta(days=2),
            submitted_by=self.organizer,
            invite_only=True,
        )
        self._enter(private, self.rider, "7")
        _protocol(private, [_row("7")])
        self.assertEqual(rules.reviewable(self.rider), [self.event, private])

    def test_an_organizer_who_started_in_their_own_event_rates_it_as_anyone(self):
        self.assertEqual(rules.reviewable(self._entered_in_own_event()), [self.event])

    def _entered_in_own_event(self):
        self._enter(self.event, self.organizer, "11")
        Protocol.objects.filter(competition=self.event).update(
            document={"sections": [{"columns": [{"id": "bib", "role": "bib"}], "rows": [_row("7"), _row("11")]}]}
        )
        return self.organizer

    def test_a_review_keeps_neither_its_author_nor_its_time_and_ends_the_asking(self):
        audited = AuditLog.objects.count()
        self.client.force_login(self.rider)
        sent = self.client.post(_url("ratings:review", pk=self.event.pk), {"overall": "4", "comment": "Clear course"})
        self.assertEqual(sent.status_code, HTTPStatus.FOUND)
        review = Review.objects.get()
        self.assertEqual({field.name for field in Review._meta.fields}, {"id", "competition", "form", "answers"})
        self.assertEqual(review.answers, {"overall": 4, "comment": "Clear course"})
        self.assertEqual(ReviewMark.objects.get().user, self.rider)
        self.assertEqual({field.name for field in ReviewMark._meta.fields}, {"id", "user", "competition"})
        self.assertEqual(AuditLog.objects.count(), audited)
        self.assertNotContains(self.client.get(_url("news_index")), "review-requests")
        self.client.post(_url("ratings:review", pk=self.event.pk), {"overall": "1"})
        self.assertEqual(Review.objects.count(), 1)

    def test_the_review_page_carries_no_banner_whose_answer_would_come_back_to_a_missing_page(self):
        self.client.force_login(self.rider)
        self.assertNotContains(self.client.get(_url("ratings:review", pk=self.event.pk)), "review-requests")
        self.assertContains(self.client.get(_url("news_index")), "review-requests")

    def test_refusing_is_as_final_as_a_review_and_leaves_the_same_mark(self):
        self.client.force_login(self.rider)
        self.client.post(_url("ratings:review", pk=self.event.pk), {"decline": "1"})
        self.assertTrue(ReviewMark.objects.filter(user=self.rider, competition=self.event).exists())
        self.assertFalse(Review.objects.exists())
        self.assertEqual(rules.reviewable(self.rider), [])
        self.client.post(_url("ratings:review", pk=self.event.pk), {"overall": "5"})
        self.assertFalse(Review.objects.exists())

    def test_a_page_opened_again_after_the_answer_says_so_on_the_event_s_page(self):
        """By Back, or in a tab kept open: a bare 404 read as a broken site (218)."""
        page = _url("ratings:review", pk=self.event.pk)
        self.client.force_login(self.organizer)
        self.assertEqual(self.client.get(page).status_code, HTTPStatus.NOT_FOUND)
        self.client.force_login(self.rider)
        self.client.post(page, {"overall": "4"})
        for again in (self.client.get(page), self.client.post(page, {"overall": "9"})):
            self.assertRedirects(again, self.event.get_absolute_url(), fetch_redirect_response=False)
            told = [str(message) for message in get_messages(again.wsgi_request)]
            self.assertEqual(told[-1], "You have already answered: an event is rated once.")
        self.assertEqual(Review.objects.get().answers, {"overall": 4})

    def test_the_score_is_required_from_one_to_five_and_the_comment_may_be_left_out(self):
        self.client.force_login(self.rider)
        for sent in ({"overall": "7"}, {"comment": "No score"}):
            with self.subTest(sent):
                page = self.client.post(_url("ratings:review", pk=self.event.pk), sent)
                self.assertContains(page, "Choose a score from 1 to 5.")
        self.client.post(_url("ratings:review", pk=self.event.pk), {"overall": "5", "comment": "  "})
        self.assertEqual(Review.objects.get().answers, {"overall": 5})

    @override_settings(CACHES=LOCAL_CACHE)
    def test_the_banner_reads_the_protocols_once_until_one_of_them_changes(self):
        cache.clear()
        rules.reviewable(self.rider)
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(rules.reviewable(self.rider), [self.event])
        read = [
            q["sql"] for q in queries.captured_queries if q["sql"].startswith('SELECT "protocols_protocol"."document"')
        ]
        self.assertEqual(read, [])
        Protocol.objects.filter(competition=self.event).update(
            document={"sections": [{"columns": [{"id": "bib", "role": "bib"}], "rows": [_row("7", "dns")]}]},
            last_updated=timezone.now() + datetime.timedelta(seconds=5),
        )
        self.assertEqual(rules.reviewable(self.rider), [])

    @override_settings(CACHES=LOCAL_CACHE)
    def test_a_protocol_taken_away_stops_the_asking_at_once(self):
        """A protocol uploaded to the wrong event and deleted: a review cannot be taken back, so nobody it
        listed is asked any more, even when a newer protocol of the event stays."""
        cache.clear()
        group = Protocol.objects.create(
            competition=self.event,
            protocol_type=Protocol.ProtocolType.GROUP,
            document={"sections": [{"columns": [{"id": "bib", "role": "bib"}], "rows": [_row("8")]}]},
        )
        Protocol.objects.filter(pk=group.pk).update(last_updated=timezone.now() + datetime.timedelta(seconds=5))
        self.assertEqual(rules.reviewable(self.rider), [self.event])
        Protocol.objects.filter(competition=self.event, protocol_type=Protocol.ProtocolType.ABSOLUTE).delete()
        self.assertEqual(rules.reviewable(self.rider), [])

    def test_through_the_api_as_on_the_page(self):
        auth = _bearer(self.rider)
        pending = self.client.get("/api/v1/ratings/pending", **auth).json()
        self.assertEqual([row["competition_id"] for row in pending], [self.event.pk])
        url = f"/api/v1/ratings/events/{self.event.pk}/review"
        wrong = self.client.post(url, {"answers": {"overall": 0}}, content_type="application/json", **auth)
        self.assertEqual(wrong.status_code, HTTPStatus.UNPROCESSABLE_ENTITY)
        sent = self.client.post(
            url, {"answers": {"overall": 3, "comment": "Fine"}}, content_type="application/json", **auth
        )
        self.assertEqual(sent.status_code, HTTPStatus.NO_CONTENT)
        again = self.client.post(url, {"answers": {"overall": 3}}, content_type="application/json", **auth)
        self.assertEqual(again.status_code, HTTPStatus.CONFLICT)
        other = _bearer(make_user("stranger"))
        refused = self.client.post(f"/api/v1/ratings/events/{self.event.pk}/decline", **other)
        self.assertEqual(refused.status_code, HTTPStatus.CONFLICT)
        self.assertEqual(Review.objects.count(), 1)
