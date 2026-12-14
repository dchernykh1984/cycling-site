"""A ride's file from the cabinet (the maintainer, 2026-12-14): the rows link to the services, and to the file itself
too -- the one Strava and intervals.icu get, a FIT with the rider's RR intervals or the gears, else a TCX."""

from django.test import Client, TestCase
from django.urls import reverse

from tests.test_virtual_ride_api import API, MemberClientMixin, _ride, _user
from tests.test_virtual_ride_strava import _track
from trainer import strava, tracks
from trainer.models import VirtualRide


class RideFileTests(MemberClientMixin, TestCase):
    def setUp(self):
        self.user = _user("anna")
        self.anna = self.member(self.user)

    def saved(self, **overrides) -> VirtualRide:
        response = self.post(self.anna, "/rides", _ride(**overrides))
        # the answer to saving it says whether it has a file, as the list does
        self.assertEqual(response.json()["ride"]["has_file"], bool(overrides.get("track")) and not self.demo(overrides))
        return VirtualRide.objects.get(pk=response.json()["ride"]["id"])

    @staticmethod
    def demo(ride: dict) -> bool:
        return ride.get("power_source") == "demo"

    def test_a_member_downloads_their_ride_as_the_file_the_services_get(self):
        ride = self.saved(track=_track())
        answer = self.anna.get(f"{API}/rides/{ride.pk}/file")
        self.assertEqual(answer.status_code, 200)
        name, body, kind = strava.ride_file(ride, *tracks.of(ride), gzipped=False)
        self.assertEqual((name, answer["Content-Type"]), (f"virtual-ride-{ride.pk}.tcx", kind))
        self.assertEqual(answer["Content-Disposition"], f'attachment; filename="{name}"')
        self.assertEqual(answer.content, body)
        self.assertIn("no-store", answer["Cache-Control"])  # the member's own ride: kept by no cache between

    def test_the_list_of_rides_says_which_have_a_file_as_the_cabinet_s_rows_do(self):
        """(review, 2026-12-14) what the cabinet shows the API says: no asking for every ride's file to learn it."""
        with_track, demo, trackless = self.saved(track=_track()), self.saved(power_source="demo"), self.saved()
        listed = {ride["id"]: ride["has_file"] for ride in self.anna.get(f"{API}/rides").json()}
        self.assertEqual(listed, {with_track.pk: True, demo.pk: False, trackless.pk: False})
        # the session, the member, the rides with their tracks: no query a row
        with self.assertNumQueries(3):
            self.anna.get(f"{API}/rides")

    def test_the_desktop_app_s_token_reads_its_member_s_file_and_no_other_s(self):
        from tests.test_virtual_ride_app_tokens import BACK, INSTALLATION, _pkce
        from trainer import app_tokens

        verifier, challenge = _pkce()
        code = app_tokens.issue_code(self.user, redirect_uri=BACK, challenge=challenge, installation=INSTALLATION)
        token, _kept = app_tokens.exchange(code, verifier, BACK, INSTALLATION)
        ride = self.saved(track=_track())
        another = VirtualRide.objects.create(user=_user("boris"), route="center", duration_s=60, distance_m=400)
        tracks.keep(another, _track(), [])
        app = Client(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(app.get(f"{API}/rides/{ride.pk}/file").status_code, 200)
        self.assertEqual(app.get(f"{API}/rides/{another.pk}/file").status_code, 404)

    def test_a_ride_with_rr_intervals_comes_as_a_fit_file(self):
        ride = self.saved(track=_track(), rr=[800, 810, 790])
        answer = self.anna.get(f"{API}/rides/{ride.pk}/file")
        self.assertEqual(answer["Content-Disposition"], f'attachment; filename="virtual-ride-{ride.pk}.fit"')
        self.assertEqual(answer.content[8:12], b".FIT")

    def test_no_file_of_another_member_s_ride_of_a_ride_without_a_track_or_for_a_visitor(self):
        ride, trackless = self.saved(track=_track()), self.saved()
        other = self.member(_user("boris"))
        self.assertEqual(other.get(f"{API}/rides/{ride.pk}/file").status_code, 404)
        self.assertEqual(self.anna.get(f"{API}/rides/{trackless.pk}/file").status_code, 404)
        self.assertEqual(Client().get(f"{API}/rides/{ride.pk}/file").status_code, 401)

    def test_a_ride_in_demo_mode_has_no_file_though_a_track_came_with_it_nor_one_whose_file_is_lost(self):
        """(review, 2026-12-14) the page sends no track of a demo ride; a request made by hand may, and the services
        take no such ride either."""
        demo, lost = self.saved(track=_track(), power_source="demo"), self.saved(track=_track())
        tracks.path_of(lost.pk).unlink()
        for ride in (demo, lost):
            self.assertEqual(self.anna.get(f"{API}/rides/{ride.pk}/file").status_code, 404)
        self.assertNotContains(self.anna.get(reverse("account_virtual_rides") + "?demo=1"), f"/rides/{demo.pk}/file")

    def test_the_cabinet_links_the_file_of_a_ride_that_has_one_on_its_card_and_on_the_page_of_all_rides(self):
        ride, trackless = self.saved(track=_track()), self.saved()
        for page in (self.anna.get(reverse("account_profile")), self.anna.get(reverse("account_virtual_rides"))):
            self.assertContains(page, f'href="/api/v1/virtual-ride/rides/{ride.pk}/file"')
            self.assertNotContains(page, f"/rides/{trackless.pk}/file")
