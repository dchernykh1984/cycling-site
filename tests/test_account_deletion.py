"""A member deletes their own account, on their own page or through the API (the maintainer, 2026-12-29)."""

import datetime
import tempfile
import uuid
from http import HTTPStatus

from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db.models import CASCADE
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation
from wagtail.users.models import UserProfile

from accounts.models import User, VirtualMember
from audit.models import AuditLog
from calendar_app.models import Competition
from knowledge.models import DraftSubmission
from registrations.models import CompetitionRegistration

PASSWORD = "a-pass-of-their-own"
API = "/api/v1/cabinet/account"
COUNTED = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "deletion"}}


class DeletionTestCase(TestCase):
    def setUp(self):
        self.member = User.objects.create_user("rider", "rider@example.com", PASSWORD, role=User.Role.PARTICIPANT)
        self.client.force_login(self.member)
        with translation.override("en"):
            self.page, self.profile = reverse("account_delete"), reverse("account_profile")
            self.sign_in = f"{reverse('account_login')}?next={self.page}"

    def assert_there(self, *members):
        self.assertEqual(User.objects.filter(pk__in=[m.pk for m in members]).count(), len(members))

    def assert_gone(self, member):
        self.assertFalse(User.objects.filter(pk=member.pk).exists())

    def without_a_password(self):
        """As one who signs in through Google, GitHub or Strava alone."""
        self.member.set_unusable_password()
        self.member.save()
        self.client.force_login(self.member)

    def entry(self, in_days: int, **who) -> CompetitionRegistration:
        day = timezone.localdate() + datetime.timedelta(days=in_days)
        event = Competition.objects.create(
            title="Race", date_start=day, date_end=day, submitted_by=self.member, status=Competition.Status.APPROVED
        )
        return CompetitionRegistration.objects.create(
            competition=event,
            first_name="Ann",
            last_name="Rider",
            birth_date=datetime.date(1990, 5, 1),
            gender="F",
            **(who or {"user": self.member}),
        )


class PageTests(DeletionTestCase):
    def test_the_member_s_details_lead_to_it_whether_their_address_is_confirmed_or_not(self):
        for role in (User.Role.PARTICIPANT, User.Role.GUEST):
            with self.subTest(role=role):
                User.objects.filter(pk=self.member.pk).update(role=role)
                self.assertContains(self.client.get(self.profile), f'href="{self.page}"')
                self.assertContains(self.client.get(self.page), 'name="password"')

    def test_the_right_password_deletes_the_account_and_signs_the_member_out(self):
        other = User.objects.create_user("other", "other@example.com", PASSWORD)
        response = self.client.post(self.page, {"password": PASSWORD}, follow=True)
        self.assert_gone(self.member)
        self.assert_there(other)
        self.assertContains(response, "Your account is deleted.")  # on the home page, in the page's own language
        self.assertEqual(response.redirect_chain[-1][0], "/en/")
        self.assertFalse(response.context["user"].is_authenticated)

    def test_nothing_else_deletes_it(self):
        for name, sent in {
            "a wrong password": {"password": "another"},
            "no password": {},
            "the box of those who have none": {"sure": "on"},
        }.items():
            with self.subTest(name):
                self.assertContains(self.client.post(self.page, sent), 'name="password"')
                self.assert_there(self.member)
        self.client.get(self.page)
        self.assert_there(self.member)

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp(prefix="deletion-"))
    def test_the_picture_put_up_in_the_admin_goes_from_the_disk(self):
        picture = UserProfile.objects.create(user=self.member, avatar=ContentFile(b"a face", "me.png")).avatar.name
        self.assertTrue(default_storage.exists(picture))
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(self.page, {"password": PASSWORD})
        self.assert_gone(self.member)
        self.assertFalse(default_storage.exists(picture))

    @override_settings(CACHES=COUNTED)
    def test_wrong_passwords_are_held_to_the_sign_in_s_limit(self):
        cache.clear()
        for _ in range(5):
            self.client.post(self.page, {"password": "another"})
        self.assertContains(self.client.post(self.page, {"password": PASSWORD}), "Too many failed login attempts")
        self.assert_there(self.member)

    def test_a_member_without_a_password_ticks_a_box(self):
        self.without_a_password()
        self.assertNotContains(self.client.get(self.page), 'name="password"')
        self.assertContains(self.client.post(self.page, {}), "This field is required.")
        self.assert_there(self.member)
        self.client.post(self.page, {"sure": "on"})
        self.assert_gone(self.member)

    def test_the_site_s_only_owner_cannot_leave_it_without_one(self):
        User.objects.exclude(pk=self.member.pk).delete()
        self.member.role = User.Role.OWNER
        self.member.save()
        for response in (self.client.get(self.page), self.client.post(self.page, {"password": PASSWORD})):
            self.assertContains(response, "make somebody else an owner first")
            self.assertNotContains(response, 'name="password"')
        self.assert_there(self.member)
        User.objects.create_user("next", "next@example.com", PASSWORD, role=User.Role.OWNER)
        self.client.post(self.page, {"password": PASSWORD})
        self.assert_gone(self.member)

    def test_a_superuser_the_server_made_before_there_was_an_owner_is_refused_too(self):
        User.objects.exclude(pk=self.member.pk).delete()
        User.objects.filter(pk=self.member.pk).update(is_superuser=True)
        self.assertContains(self.client.post(self.page, {"password": PASSWORD}), "make somebody else an owner first")
        self.assert_there(self.member)

    def test_a_visitor_is_asked_to_sign_in(self):
        self.client.logout()
        for response in (self.client.get(self.page), self.client.post(self.page, {"password": PASSWORD})):
            self.assertRedirects(response, self.sign_in, fetch_redirect_response=False)


class WhatGoesTests(DeletionTestCase):
    def test_races_to_come_lose_the_member_and_their_people_and_past_ones_and_their_events_stay(self):
        person = VirtualMember.objects.create(
            owner=self.member, first_name="Bo", last_name="Rider", gender="M", birth_date=datetime.date(2012, 5, 1)
        )
        ahead, theirs = self.entry(7), self.entry(8, virtual_member=person)
        past = self.entry(-7)
        self.client.post(self.page, {"password": PASSWORD})
        self.assert_gone(self.member)
        self.assertFalse(VirtualMember.objects.filter(pk=person.pk).exists())
        self.assertFalse(CompetitionRegistration.objects.filter(pk__in=[ahead.pk, theirs.pk]).exists())
        past.refresh_from_db()
        self.assertEqual((past.user, past.last_name), (None, "Rider"))
        self.assertIsNone(Competition.objects.get(pk=past.competition_id).submitted_by)

    def test_the_upload_tokens_the_member_knew_open_their_events_no_more(self):
        """Each event has a new one of its own, but for one whose token was deleted; somebody else's keeps its own."""
        events = [self.entry(day).competition for day in (-7, 7, 8, 9)]
        Competition.objects.filter(pk=events[2].pk).update(upload_token=None)
        other = User.objects.create_user("other", "other@example.com", PASSWORD)
        Competition.objects.filter(pk=events[3].pk).update(submitted_by=other)
        known = [event.upload_token for event in events]

        def answers():
            asked = [self.client.get("/api/v1/participants/", {"competition_token": token}) for token in known]
            return [answer.status_code for answer in asked]

        opens, refused = HTTPStatus.OK, HTTPStatus.UNAUTHORIZED
        self.assertEqual(answers(), [opens, opens, refused, opens])
        self.client.post(self.page, {"password": PASSWORD})
        self.assert_gone(self.member)
        self.assertEqual(answers(), [refused, refused, refused, opens])
        past, ahead, without, theirs = (Competition.objects.get(pk=event.pk).upload_token for event in events)
        self.assertEqual((without, theirs), (None, known[3]))
        self.assertEqual(len({past, ahead, *known} - {None}), 6)

    def test_the_log_of_changes_stops_no_member_from_deleting_themselves(self):
        """What goes with the account is logged by the member who is going: their entries before the account's own rows
        go, their articles not yet published while they do."""
        entry = self.entry(7)
        kind = DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE
        draft = DraftSubmission.objects.create(
            author=self.member, submission_type=kind, locale="en", title="T", body="B"
        )
        self.client.post(self.page, {"password": PASSWORD})
        self.assert_gone(self.member)
        for thing in (("registrations.CompetitionRegistration", entry.pk), ("knowledge.DraftSubmission", draft.pk)):
            with self.subTest(thing=thing[0]):
                logged = AuditLog.objects.get(action=AuditLog.ACTION_DELETED, object_type=thing[0], object_id=thing[1])
                self.assertIsNone(logged.user)


class ApiTests(DeletionTestCase):
    def send(self, sent: dict, **headers):
        return self.client.delete(API, sent, content_type="application/json", headers=headers)

    def test_a_token_deletes_its_member_s_account_with_the_password_alone(self):
        self.client.logout()
        User.objects.filter(pk=self.member.pk).update(api_token=(key := uuid.uuid4()))
        token = {"authorization": f"Bearer {key}"}
        for sent in ({}, {"password": "another"}, {"sure": True}):
            with self.subTest(sent=sent):
                self.assertEqual(self.send(sent, **token).status_code, HTTPStatus.UNPROCESSABLE_ENTITY)
        self.assert_there(self.member)
        self.assertEqual(self.send({"password": PASSWORD}, **token).status_code, HTTPStatus.NO_CONTENT)
        self.assert_gone(self.member)

    def test_a_token_ends_no_other_member_s_session(self):
        """A program's call may carry the browser's cookie of somebody else, who stays signed in."""
        other = User.objects.create_user("other", "other@example.com", PASSWORD, role=User.Role.PARTICIPANT)
        User.objects.filter(pk=other.pk).update(api_token=(key := uuid.uuid4()))
        sent = self.send({"password": PASSWORD}, authorization=f"Bearer {key}")
        self.assertEqual(sent.status_code, HTTPStatus.NO_CONTENT)
        self.assert_gone(other)
        self.assert_there(self.member)
        self.assertEqual(self.client.get(self.profile).status_code, HTTPStatus.OK)

    def test_a_member_without_a_password_says_they_are_sure(self):
        self.without_a_password()
        self.assertEqual(self.send({"password": PASSWORD}).status_code, HTTPStatus.UNPROCESSABLE_ENTITY)
        self.assert_there(self.member)
        self.assertEqual(self.send({"sure": True}).status_code, HTTPStatus.NO_CONTENT)
        self.assert_gone(self.member)

    def test_the_site_s_only_owner_is_refused(self):
        User.objects.exclude(pk=self.member.pk).delete()
        self.member.role = User.Role.OWNER
        self.member.save()
        self.assertEqual(self.send({"password": PASSWORD}).status_code, HTTPStatus.CONFLICT)
        self.assert_there(self.member)


#: What stays after an account, tied to nobody: the team's marks on its own work, and what a member made for others.
STAYS = {
    "assistant.Conversation.started_by",
    "assistant.Message.author",
    "audit.AuditLog.user",
    "calendar_app.Competition.approved_by",
    "calendar_app.Competition.submitted_by",
    "calendar_app.CompetitionChange.submitted_by",
    "calendar_app.CompetitionRejection.rejected_by",
    "calendar_app.CompetitionReport.reported_by",
    "calendar_app.CompetitionReport.resolved_by",
    "calendar_app.CompetitionStatusChange.changed_by",
    "event_photos.ExternalAlbum.created_by",
    "event_photos.ExternalAlbum.imported_by",
    "event_photos.PhotoDecisionEvent.actor",
    "gallery.Album.created_by",
    "gallery.Photo.uploaded_by",
    "knowledge.DraftSubmission.reviewed_by",
    "knowledge.KnowledgeArticle.published_by",
    "locations.LocationProposal.submitted_by",
    "news.NewsArticle.published_by",
    "news.NewsPage.published_by",
    "registrations.CompetitionRegistration.registered_by",
    "registrations.CompetitionRegistration.user",
    "tracking.HelpCall.answered_by",
    "trainer.GroupRide.host",
    "training.FtpValue.accepted_by",
    "training.Workout.author",
    "training.Workout.changed_by",
}


class PolicyTests(TestCase):
    def test_nothing_new_stays_after_an_account_unsaid(self):
        ties = [field for field in User._meta.get_fields(include_hidden=True) if field.one_to_many or field.one_to_one]
        stays = {f"{tie.related_model._meta.label}.{tie.field.name}" for tie in ties if tie.on_delete is not CASCADE}
        ours = {name for name in stays if not name.startswith("wagtail")}
        self.assertEqual(ours, STAYS, "say in the privacy policy that it stays, or let it go with the account")

    def test_the_policy_and_the_terms_say_a_member_deletes_their_account_themselves(self):
        deletes, stays = "You can delete your account yourself at any time", "What stays after that."
        for name, words in (
            ("privacy_policy", (deletes, stays, "the mark that you rode a virtual race in demo mode")),
            ("terms_of_use", ("You can delete your account yourself in your profile at any time",)),
        ):
            with translation.override("en"):
                page = self.client.get(reverse(name))
            for said in words:
                with self.subTest(page=name, words=said):
                    self.assertContains(page, said)
            self.assertNotContains(page, "ask us to delete your account")
