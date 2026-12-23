"""The trainer page's calls go only as the member it rides as (issue #730): the session is the browser's, and once it is
another member's -- signed out on another page, another signed in there -- the page's calls are refused as unsigned."""

import json

from django.test import Client, TestCase

from registrations.tests import make_user
from tests.test_virtual_ride_api import _ride

RIDES = "/api/v1/virtual-ride/rides"


def _member(name):
    return make_user(name)  # a member who confirmed their address: the API takes no other


class PageMemberTests(TestCase):
    def setUp(self):
        self.anna, self.boris = _member("anna"), _member("boris")
        self.client = Client()
        self.client.force_login(self.boris)  # the browser's session: Boris signed in on another page

    def save(self, **headers):
        return self.client.post(RIDES, json.dumps(_ride()), content_type="application/json", **headers)

    def test_a_page_riding_as_another_member_is_refused_as_unsigned(self):
        self.assertEqual(self.save(HTTP_X_PAGE_MEMBER=str(self.anna.pk)).status_code, 401)
        self.assertFalse(self.boris.virtual_rides.exists())

    def test_a_page_riding_as_the_session_s_member_and_a_call_naming_none_go_as_before(self):
        self.assertEqual(self.save(HTTP_X_PAGE_MEMBER=str(self.boris.pk)).status_code, 201)
        self.assertEqual(self.save().status_code, 201)
