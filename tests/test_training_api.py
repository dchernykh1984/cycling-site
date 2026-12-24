"""/api/v1/training/ (issue #712, FR-712-090): a member's workouts, the ready workouts, FTP, threshold heart rate,
weight and the mentor notice -- the member's and their mentor's alone, the ready workouts the owner's to change."""

import datetime
import uuid

from django.test import TestCase
from django.utils import timezone, translation
from django.utils.translation import gettext

from accounts.models import ManagedMember, User
from api.tests import ApiTestMixin
from trainer.models import TrainerSettings
from training.models import FtpValue, ReadyWorkout, ThresholdHr, WeightEntry, Workout

API = "/api/v1/training"
STEPS = [
    {"kind": "power", "min": 10, "w": 130, "w_hi": 170, "role": "warmup", "name": "Easy spin"},
    {"kind": "repeat", "times": 3, "steps": [{"kind": "power", "min": 8, "pct": 105}, {"kind": "free", "min": 4}]},
]


def _user(name, role=User.Role.PARTICIPANT):
    return User.objects.create_user(
        username=name, email=f"{name}@example.com", password="pw", api_token=uuid.uuid4(), role=role
    )


class TrainingApiTests(ApiTestMixin, TestCase):
    def setUp(self):
        self.member, self.mentor, self.stranger = _user("member"), _user("mentor"), _user("stranger")
        ManagedMember.objects.create(manager=self.mentor, member=self.member, accepted_at=timezone.now())

    def put(self, url, data, user):
        return self.client.put(url, data, content_type="application/json", **self.auth(user))

    def _make(self, user=None, **fields):
        body = {"name": "3x8", "steps": STEPS, **fields}
        return self.post(f"{API}/workouts", body, user=user or self.member)

    def test_a_member_makes_reads_changes_and_deletes_a_workout(self):
        made = self._make(description="Ride it easy at first", date=timezone.localdate().isoformat())
        assert made.status_code == 201, made.content
        body = made.json()
        assert body["description"] == "Ride it easy at first" and body["status"] == "planned"
        assert body["needs_ftp"] is True and body["tss"] is None  # a warm-up in watts: nothing to measure it against
        FtpValue.objects.create(user=self.member, day=datetime.date(2026, 12, 1), watts=250, kind="accepted")
        # 10 min at 150 W of 250 and 24 min at 105%, the free minutes the rider's own: (600 x 0.36 + 1440 x 1.1025) / 36
        assert self.get(f"{API}/workouts/{body['id']}", user=self.member).json()["tss"] == 50
        url = f"{API}/workouts/{body['id']}"
        changed = self.put(url, {"name": "3x8 easy", "date": None}, self.member).json()
        assert changed["name"] == "3x8 easy" and changed["date"] is None and changed["steps"] == STEPS
        assert [w["id"] for w in self.get(f"{API}/workouts", user=self.member).json()] == [body["id"]]
        assert self.delete(url, user=self.member).status_code == 204
        assert not Workout.objects.exists()

    def test_steps_the_site_cannot_keep_are_refused_naming_their_field(self):
        refused = self._make(steps=[{"kind": "power", "min": 3, "w": 200, "w_hi": 150}])
        assert refused.status_code == 422 and "steps[0].w_hi" in refused.json()["detail"]

    def test_a_mentor_works_on_their_member_s_training_and_a_stranger_finds_nothing(self):
        made = self._make(user=self.mentor, date="2026-12-24")
        assert made.status_code == 201  # their own, no member named
        given = self.post(f"{API}/workouts?member={self.member.pk}", {"name": "For you", "steps": STEPS}, self.mentor)
        assert given.status_code == 201 and given.json()["owner_id"] == self.member.pk
        assert Workout.objects.get(pk=given.json()["id"]).author == self.mentor
        assert self.get(f"{API}/workouts?member={self.member.pk}", user=self.stranger).status_code == 404
        url = f"{API}/workouts/{given.json()['id']}"
        assert self.get(url, user=self.stranger).status_code == 404  # another's workout as one's own: not there
        assert self.get(f"{url}?member={self.member.pk}", user=self.mentor).status_code == 200

    def test_a_mentor_gives_a_dated_copy_of_their_own_workout_to_a_member_they_mentor(self):
        own = self._make(user=self.mentor).json()
        copy = self.post(f"{API}/workouts/{own['id']}/copy-to/{self.member.pk}?date=2026-12-25", {}, self.mentor)
        assert (
            copy.status_code == 201
            and copy.json()["owner_id"] == self.member.pk
            and copy.json()["date"] == "2026-12-25"
        )
        assert self.post(f"{API}/workouts/{own['id']}/copy-to/{self.mentor.pk}", {}, self.mentor).status_code == 422
        assert self.post(f"{API}/workouts/{own['id']}/copy-to/{self.stranger.pk}", {}, self.mentor).status_code == 404

    def test_whole_numbers_sent_as_decimals_are_kept_whole_and_its_files_made(self):
        # (review) a cadence sent as 90.0 was kept so, and the workout's FIT answered 500
        made = self._make(steps=[{"kind": "power", "min": 5.0, "w": 200.0, "cad": 90.0}]).json()
        assert Workout.objects.get(pk=made["id"]).steps == [{"kind": "power", "min": 5, "w": 200, "cad": 90}]
        assert self.get(f"{API}/workouts/{made['id']}/file.fit", user=self.member).status_code == 200

    def _refused(self, path: str, body: dict, lang: str) -> str:
        return self.client.post(
            f"{API}{path}",
            body,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.member.api_token}",
            HTTP_ACCEPT_LANGUAGE=lang,
        ).json()["detail"]

    def test_a_refusal_comes_in_the_asking_page_s_language_whatever_the_member_keeps(self):
        User.objects.filter(pk=self.member.pk).update(preferred_language="kk")
        unnamed = [{"kind": "free", "min": 5, "name": "  "}]
        gone = FtpValue.objects.create(user=self.member, day=timezone.localdate(), watts=250, kind=FtpValue.Kind.TEST)
        for lang in ("ru", "en"):
            with self.subTest(lang=lang), translation.override(lang):
                empty = self._refused("/workouts", {"name": "Empty", "steps": []}, lang)
                assert empty == "steps: " + gettext("at least one step is needed")
                spaces = self._refused("/workouts", {"name": "Spaces", "steps": unnamed}, lang)
                words = gettext("words of 1 to %(limit)s characters") % {"limit": 80}
                assert spaces == "steps[0].name: " + words
                accepted = self._refused(f"/ftp/{gone.pk}/accept", {}, lang)
                assert accepted == gettext("Only the waiting proposal can be accepted")

    def test_a_workout_downloads_as_zwo_and_fit_and_a_zwo_without_an_ftp_for_its_mix_says_why(self):
        mixed = self._make(steps=[{"kind": "power", "min": 5, "w": 150}, {"kind": "power", "min": 3, "pct": 90}]).json()
        url = f"{API}/workouts/{mixed['id']}/file"
        refused = self.client.get(
            f"{url}.zwo", HTTP_AUTHORIZATION=f"Bearer {self.member.api_token}", HTTP_ACCEPT_LANGUAGE="en"
        )
        assert refused.status_code == 422 and "no FTP" in refused.json()["detail"]
        fit = self.get(f"{url}.fit", user=self.member)
        assert fit.status_code == 200 and fit.content[8:12] == b".FIT" and "attachment" in fit["Content-Disposition"]
        FtpValue.objects.create(user=self.member, day=datetime.date(2026, 12, 1), watts=250, kind="accepted")
        assert b"<ftpOverride>250</ftpOverride>" in self.get(f"{url}.zwo", user=self.member).content

    def test_ready_workouts_are_read_by_members_changed_by_the_owner_and_taken_in_a_language(self):
        owner = _user("owner", role=User.Role.OWNER)
        body = {
            "group": "base",
            "name": {"ru": "Ru", "kk": "Kk", "en": "En"},
            "description": {"ru": "ru d", "kk": "kk d", "en": "en d"},
            "steps": [{"kind": "free", "min": 5, "name_ru": "r", "name_kk": "k", "name_en": "e"}],
        }
        assert self.post(f"{API}/ready", body, user=self.member).status_code == 403
        made = self.post(f"{API}/ready", body, user=owner)
        assert made.status_code == 201, made.content
        ready_id = made.json()["id"]
        assert made.json()["name"] == {"ru": "Ru", "kk": "Kk", "en": "En"}
        taken = self.post(f"{API}/ready/{ready_id}/take?lang=kk&date=2026-12-26", {}, self.member).json()
        assert (taken["name"], taken["description"], taken["steps"][0]["name"]) == ("Kk", "kk d", "k")
        mine = self.post(f"{API}/ready/{ready_id}/take?member={self.member.pk}", {}, self.mentor)
        assert mine.status_code == 201 and mine.json()["owner_id"] == self.member.pk
        assert self.delete(f"{API}/ready/{ready_id}", user=owner).status_code == 204
        assert ready_id not in [r["id"] for r in self.get(f"{API}/ready", user=self.member).json()]
        assert ReadyWorkout.objects.filter(pk=ready_id, active=False).exists()  # hidden, not erased
        assert self.get(f"{API}/ready/{ready_id}", user=self.member).status_code == 404
        assert self.post(f"{API}/ready/{ready_id}/show", {}, self.member).status_code == 403
        assert self.post(f"{API}/ready/{ready_id}/show", {}, owner).status_code == 204  # shown again (T031b)
        assert self.get(f"{API}/ready/{ready_id}", user=self.member).status_code == 200

    def test_the_mentor_or_the_member_accepts_the_waiting_ftp_proposal(self):
        waiting = FtpValue.objects.create(
            user=self.member, day=datetime.date(2026, 12, 20), watts=262, kind="estimate", proposed=True
        )
        read = self.get(f"{API}/ftp?member={self.member.pk}", user=self.mentor).json()
        assert read["reference"] is None and read["waiting"]["watts"] == 262
        accepted = self.post(f"{API}/ftp/{waiting.pk}/accept?member={self.member.pk}", {}, self.mentor)
        assert accepted.status_code == 200 and accepted.json()["kind"] == "accepted"
        assert self.get(f"{API}/ftp", user=self.member).json()["reference"] == 262
        assert self.post(f"{API}/ftp/{waiting.pk}/accept", {}, self.member).status_code == 409  # no longer waiting
        assert self.post(f"{API}/ftp/{waiting.pk}/accept", {}, self.stranger).status_code == 404

    def test_threshold_heart_rate_comes_with_its_five_zones(self):
        ThresholdHr.objects.create(user=self.member, day=datetime.date(2026, 12, 20), bpm=170)
        (read,) = self.get(f"{API}/threshold-hr", user=self.member).json()
        assert read["bpm"] == 170 and len(read["zones"]) == 5 and read["zones"][0][0] is None

    def test_a_member_logs_and_deletes_their_weight_and_their_mentor_reads_it(self):
        logged = self.post(f"{API}/weight", {"kg": 71.4, "day": "2026-12-22"}, user=self.member)
        assert logged.status_code == 201 and logged.json()["kg"] == 71.4
        assert self.post(f"{API}/weight", {"kg": 9}, user=self.member).status_code == 422
        ahead = (timezone.localdate() + datetime.timedelta(days=5)).isoformat()
        assert self.post(f"{API}/weight", {"kg": 70, "day": ahead}, user=self.member).status_code == 422
        assert [e["kg"] for e in self.get(f"{API}/weight?member={self.member.pk}", user=self.mentor).json()] == [71.4]
        assert self.delete(f"{API}/weight/{logged.json()['id']}", user=self.mentor).status_code == 404  # not theirs
        assert self.delete(f"{API}/weight/{logged.json()['id']}", user=self.member).status_code == 204
        assert not WeightEntry.objects.exists()

    def test_a_mentor_logs_and_deletes_a_member_s_weight_by_their_id(self):
        # it went into the mentor's own log, and answered 201 (audit, 2026-12-24)
        sent = self.post(f"{API}/weight?member={self.member.pk}", {"kg": 61.5}, user=self.mentor)
        assert sent.status_code == 201
        assert [(entry.user, float(entry.kg)) for entry in WeightEntry.objects.all()] == [(self.member, 61.5)]
        entry = f"{API}/weight/{sent.json()['id']}"
        for theirs in ("", "?member=999999"):  # an entry of the mentor's own, or of somebody they do not mentor: none
            assert self.delete(f"{entry}{theirs}", user=self.mentor).status_code == 404
        assert self.post(f"{API}/weight?member=999999", {"kg": 61.5}, user=self.mentor).status_code == 404
        assert self.delete(f"{entry}?member={self.member.pk}", user=self.mentor).status_code == 204
        assert not WeightEntry.objects.exists()

    def test_progress_offers_the_ride_s_kept_weight_for_one_press(self):
        # FR-712-051 (review): with nothing logged, the ride's kept weight is offered; its default is no one's word
        assert self.get(f"{API}/progress", user=self.member).json()["ride_kg"] is None
        TrainerSettings.objects.create(user=self.member, data={"mass": 68.5}, saved_at=1000)
        assert self.get(f"{API}/progress", user=self.member).json()["ride_kg"] == 68.5

    def test_closing_the_mentor_notice_leaves_a_request_still_waiting_to_be_told_once_accepted(self):
        ManagedMember.objects.update(training_told=False)
        waiting = ManagedMember.objects.create(manager=self.stranger, member=self.member, training_told=False)
        assert self.post(f"{API}/notice/seen", {}, user=self.member).status_code == 204
        assert ManagedMember.objects.get(manager=self.mentor).training_told is True
        waiting.refresh_from_db()
        assert waiting.training_told is False

    def test_a_visitor_without_an_account_is_turned_away(self):
        assert self.client.get(f"{API}/workouts").status_code == 401
        assert self.client.get(f"{API}/ready").status_code == 401
