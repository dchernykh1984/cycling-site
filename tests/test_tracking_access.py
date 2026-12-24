"""Who sees the riders of an event, and how late (issue #447, research R9, FR-033, FR-034): the one rule, the secret
link and its replacement."""

import datetime
import uuid

from django.contrib.auth.models import AnonymousUser
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import override

from accounts.models import ManagedMember, User, VirtualMember
from api.tests import ApiTestMixin, _competition, _registration, _user
from tracking.access import Level, view
from tracking.models import Audience, EventTracking, TrackingInvite


class AccessTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.author = _user("author", role=User.Role.ORGANIZER)
        self.comp = _competition(submitted_by=self.author)
        self.tracking = EventTracking.objects.create(competition=self.comp, enabled=True, delay_s=600)
        self.rider = _user("rider")
        _registration(self.comp, user=self.rider)
        self.stranger = _user("stranger")

    def _audience(self, audience):
        self.tracking.audience = audience
        self.tracking.save(update_fields=["audience"])

    def test_its_editor_sees_everything_at_once(self):
        seen = view(self.author, self.comp)
        self.assertEqual((seen.level, seen.delay_s), (Level.EDITOR, 0))

    def test_everyone_reads_late_when_the_event_says_so(self):
        self._audience(Audience.EVERYONE)
        seen = view(AnonymousUser(), self.comp)
        self.assertEqual((seen.level, seen.delay_s), (Level.READER, 600))

    def test_by_default_only_its_editors_see_the_riders(self):
        self.assertEqual(view(self.rider, self.comp).level, Level.NONE)

    def test_its_riders_and_their_mentors(self):
        self._audience(Audience.RIDERS)
        mentor = _user("mentor")
        ManagedMember.objects.create(manager=mentor, member=self.rider, accepted_at=timezone.now())
        self.assertEqual(view(self.rider, self.comp).level, Level.READER)
        self.assertEqual(view(mentor, self.comp).level, Level.READER)
        self.assertEqual(view(self.stranger, self.comp).level, Level.NONE)
        # a parent whose child, without an account, is entered; the other parent, who added nobody, is a stranger yet
        named = {"first_name": "A", "last_name": "B", "birth_date": datetime.date(2015, 6, 7), "gender": "F"}
        child = VirtualMember.objects.create(owner=self.stranger, **named)
        entry = _registration(self.comp, virtual_member=child, registered_by=mentor, **named)
        self.assertEqual(view(self.stranger, self.comp).level, Level.READER)
        type(entry).objects.filter(pk=entry.pk).update(is_rejected=True)
        self.assertEqual(view(self.stranger, self.comp).level, Level.NONE)

    def test_those_who_came_by_the_link_until_it_is_replaced(self):
        self._audience(Audience.LINK)
        TrackingInvite.objects.create(tracking=self.tracking, user=self.stranger, key_version=self.tracking.key_version)
        self.assertEqual(view(self.stranger, self.comp).level, Level.READER)
        self.tracking.replace_key()
        self.assertEqual(view(self.stranger, self.comp).level, Level.NONE)

    def test_no_reader_where_the_event_is_not_shown_or_timing_by_tracks_is_off(self):
        self._audience(Audience.EVERYONE)
        self.comp.is_hidden = True
        self.comp.save(update_fields=["is_hidden"])
        self.assertEqual(view(self.stranger, self.comp).level, Level.NONE)
        self.comp.is_hidden = False
        self.comp.save(update_fields=["is_hidden"])
        self.tracking.enabled = False
        self.tracking.save(update_fields=["enabled"])
        self.assertEqual(view(self.stranger, self.comp).level, Level.NONE)
        self.comp.is_deleted = True
        self.assertEqual(view(self.author, self.comp).level, Level.NONE)

    def test_the_secret_link_lets_a_signed_in_reader_in_and_leaves_no_key_in_the_address(self):
        with override("en"):
            url = reverse("tracking_invite", args=[self.comp.pk, self.tracking.key])
            detail = reverse("competition_detail", args=[self.comp.pk])
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 302)
        self.assertIn("next=", resp["Location"])
        self.client.force_login(self.stranger)
        resp = self.client.get(url)
        self.assertRedirects(resp, detail, fetch_redirect_response=False)
        self.assertEqual((resp["Referrer-Policy"], resp["X-Robots-Tag"]), ("same-origin", "noindex"))
        self.assertTrue(TrackingInvite.objects.filter(user=self.stranger).exists())
        wrong = url.replace(str(self.tracking.key), str(uuid.uuid4()))
        self.assertEqual(self.client.get(wrong).status_code, 404)

    def test_on_an_invite_only_event_the_link_lets_in_only_those_it_lets_in(self):
        self.comp.invite_only = True
        self.comp.save()
        with override("en"):
            url = reverse("tracking_invite", args=[self.comp.pk, self.tracking.key])
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertFalse(TrackingInvite.objects.exists())

    def test_its_editor_replaces_the_link(self):
        self.author.api_token = uuid.uuid4()
        self.author.save(update_fields=["api_token"])
        old = self.get(f"/api/v1/competitions/{self.comp.pk}/tracking/", user=self.author).json()["link"]
        new = self.post(f"/api/v1/competitions/{self.comp.pk}/tracking/link", {}, user=self.author).json()["link"]
        self.assertNotEqual(old, new)
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(old.replace("http://testserver", "")).status_code, 404)
