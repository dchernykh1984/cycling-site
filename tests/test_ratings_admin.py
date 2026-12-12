"""The participants' rating's data in the site's admin (issue #436): its forms keep the data whole."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from ratings.models import AgeGroup

NAMES = {"name_ru": "a", "name_kk": "a", "name_en": "a", "order": 0}


class AdminFormsTest(TestCase):
    def setUp(self):
        owner = get_user_model().objects.create_superuser("owner@example.com", "owner@example.com", "password123")
        self.client.force_login(owner)

    def _add(self, model: str, **fields):
        return self.client.post(reverse(f"wagtailsnippets_ratings_{model}:add"), {**NAMES, **fields})

    def test_a_result_takes_a_month_at_least_and_ten_years_at_most_to_weigh_half(self):
        # A half-life of none would divide by nothing, and every page the rating is on would fail
        for months in (0, 121):
            self._add("agegroup", age_from=0, half_life_months=months)
        self.assertFalse(AgeGroup.objects.exists())
        self._add("agegroup", age_from=0, half_life_months=1)
        self.assertEqual(AgeGroup.objects.get().half_life_months, 1)
