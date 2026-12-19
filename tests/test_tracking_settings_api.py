"""An event's timing-by-tracks settings through the API (issue #447, FR-001, FR-002; event-tracking-api.md)."""

from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from api.tests import ApiTestMixin, _competition, _user
from tracking.forms import TrackingSettingsForm, settings_of
from tracking.models import EventTracking


class SettingsKeepOthersChangesTest(TestCase):
    def test_saving_the_settings_leaves_a_secret_link_replaced_meanwhile_and_the_threads_queues(self):
        tracking = EventTracking.objects.create(competition=_competition(title_ru="Race"))
        stale = EventTracking.objects.get(pk=tracking.pk)  # another editor's form, opened before
        tracking.replace_key()
        EventTracking.objects.filter(pk=tracking.pk).update(shown_asked_at=timezone.now())
        form = TrackingSettingsForm(settings_of(stale) | {"priority": 80}, instance=stale)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        saved = EventTracking.objects.get()
        self.assertEqual((saved.priority, saved.key, saved.key_version), (80, tracking.key, 2))
        self.assertIsNotNone(saved.shown_asked_at)


class TrackingSettingsApiTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.author = _user("author", role=User.Role.ORGANIZER)
        self.comp = _competition(submitted_by=self.author)
        self.url = f"/api/v1/competitions/{self.comp.pk}/tracking/"

    def put(self, data, user):
        return self.client.put(self.url, data, content_type="application/json", **self.auth(user))

    def test_its_editor_reads_the_defaults_and_no_row_is_made(self):
        resp = self.get(self.url, user=self.author)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["enabled"], False)
        self.assertEqual(resp.json()["priority"], 90)
        self.assertFalse(EventTracking.objects.exists())

    def test_one_who_may_not_edit_the_event_finds_nothing(self):
        stranger = _user("stranger")
        self.assertEqual(self.get(self.url, user=stranger).status_code, 404)
        self.assertEqual(self.put({"enabled": True}, stranger).status_code, 404)
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.comp.is_deleted = True
        self.comp.save(update_fields=["is_deleted"])
        self.assertEqual(self.get(self.url, user=self.author).status_code, 404)

    def test_an_admin_edits_any_event(self):
        admin = _user("admin", role=User.Role.ADMIN)
        self.assertEqual(self.put({"enabled": True}, admin).status_code, 200)

    def test_a_put_changes_what_it_names_and_keeps_the_rest(self):
        self.assertEqual(self.put({"enabled": True, "priority": 70}, self.author).status_code, 200)
        resp = self.put({"silent_after_s": 600}, self.author)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual((data["enabled"], data["priority"], data["silent_after_s"]), (True, 70, 600))
        self.assertEqual(EventTracking.objects.get().priority, 70)

    def test_what_readers_are_shown_is_built_again_when_its_settings_change_after_the_days_too(self):
        self.put({"enabled": True}, self.author)
        EventTracking.objects.update(shown_asked_at=None)
        self.put({"silent_after_s": 900}, self.author)  # the watch's alone
        self.assertIsNone(EventTracking.objects.get().shown_asked_at)
        self.put({"mark_fields": ["name", "bib"]}, self.author)  # the name on the mark now
        self.assertIsNotNone(EventTracking.objects.get().shown_asked_at)

    def test_a_marks_fields_come_in_their_own_order_each_once(self):
        resp = self.put({"mark_fields": ["team", "name", "team"]}, self.author)
        self.assertEqual(resp.json()["mark_fields"], ["name", "team"])

    def test_settings_out_of_their_bounds_are_refused(self):
        for bad in (
            {"priority": 0},
            {"priority": 100},
            {"audience": "friends"},
            {"mark_fields": ["phone"]},
            {"delay_s": 86401},
            {"silent_after_s": 59},
            {"margin_h": 73},
            {"delay_s": 299, "delay_moving_only": True},
        ):
            with self.subTest(bad=bad):
                self.assertEqual(self.put(bad, self.author).status_code, 422)
        self.assertFalse(EventTracking.objects.exists())

    def test_every_day_a_stage_is_off_until_set_and_set_counts_the_tracks_again(self):
        # the site cannot tell a race of days from one race through midnight by the dates (the maintainer, 2026-12-19)
        self.assertEqual(self.get(self.url, user=self.author).json()["stages_by_day"], False)
        self.assertEqual(self.put({"enabled": True}, self.author).status_code, 200)
        EventTracking.objects.update(recount_asked_at=None)
        resp = self.put({"stages_by_day": True}, self.author)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual((resp.json()["stages_by_day"], resp.json()["recount"]), (True, "waiting"))
        self.assertTrue(EventTracking.objects.get().stages_by_day)

    def test_a_new_margin_answers_that_the_tracks_wait_to_be_counted_again(self):
        self.assertEqual(self.put({"enabled": True}, self.author).status_code, 200)
        EventTracking.objects.update(recount_asked_at=None)
        resp = self.put({"margin_h": 12}, self.author)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["recount"], "waiting")

    def test_a_delay_by_movement_needs_a_stays_length(self):
        resp = self.put({"delay_s": 300, "delay_moving_only": True}, self.author)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.put({"delay_s": 120}, self.author).status_code, 422)
