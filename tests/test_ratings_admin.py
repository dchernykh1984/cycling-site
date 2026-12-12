"""The participants' rating's data in the site's admin (issue #436): its forms keep the data whole."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from calendar_app.models import Discipline, DisciplineCategory
from ratings.models import AgeGroup, RatingGroup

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

    def test_a_discipline_rates_in_one_group_only(self):
        road = Discipline.objects.create(name="Road", category=DisciplineCategory.objects.create(name="Cycling"))
        RatingGroup.objects.create(name_en="Road", name_ru="Road", name_kk="Road").disciplines.set([road])
        self._add("ratinggroup", disciplines=[road.pk])
        self.assertEqual(RatingGroup.objects.count(), 1)
        self._add("ratinggroup")
        self.assertEqual(RatingGroup.objects.count(), 2)

    def test_an_age_group_cannot_end_before_it_begins(self):
        self._add("agegroup", age_from=20, age_to=10, half_life_months=12)
        self.assertFalse(AgeGroup.objects.exists())
        self._add("agegroup", age_from=10, age_to=20, half_life_months=12)
        self.assertTrue(AgeGroup.objects.exists())
