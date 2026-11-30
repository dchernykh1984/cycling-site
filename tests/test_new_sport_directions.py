"""Orienteering, adventure racing and obstacle course racing are directions of their own (migration 0047).

The migration's functions are called against the real app registry rather than driven through
MigrationExecutor, for the reason HikingMigrationTests (calendar_app/tests.py) gives: rolling the
app back in-process truncates the seeded tables for every test that runs afterwards. A TestCase
rolls each write here back. Assertions use the English names, so this file stays ASCII.
"""

import datetime
import importlib

from django.apps import apps as registry
from django.test import TestCase
from django.utils import translation

from calendar_app.models import Competition, Discipline, DisciplineCategory

# each direction, in the order they come, with its kinds in theirs, the catch-all last
DIRECTIONS = {
    "Orienteering": [
        "Foot Orienteering",
        "Sprint and Urban Orienteering",
        "Mountain Bike Orienteering (MTB-O)",
        "Ski Orienteering (Ski-O)",
        "Trail Orienteering (Trail-O)",
        "Rogaining",
        "Bike Rogaining",
        "Relay",
        "Other (Orienteering)",
    ],
    "Adventure Racing": [
        "Sprint Adventure Race (up to 12 h)",
        "24-Hour Adventure Race (12\u201336 h)",
        "Expedition Race (multi-day)",
        "Other (Adventure Racing)",
    ],
    "Obstacle Course Racing (OCR)": [
        "Sprint OCR",
        "Classic Distance OCR",
        "Ultra OCR",
        "Relay and Team OCR",
        "Other (Obstacle Course Racing)",
    ],
}


def migration():
    return importlib.import_module("calendar_app.migrations.0047_add_orienteering_adventure_ocr_categories")


class NewSportDirectionsTests(TestCase):
    def test_each_direction_offers_its_kinds_in_order_the_catch_all_last(self):
        for direction, kinds in DIRECTIONS.items():
            listed = DisciplineCategory.objects.get(name_en=direction).disciplines.order_by("order")
            self.assertEqual(list(listed.values_list("name_en", flat=True)), kinds, direction)

    def test_they_come_after_the_directions_there_were_in_their_own_order(self):
        added = [DisciplineCategory.objects.get(name_en=name) for name in DIRECTIONS]
        earlier = DisciplineCategory.objects.exclude(name_en__in=DIRECTIONS).values_list("order", flat=True)
        self.assertTrue(earlier, "the directions seeded before them should be there")
        self.assertGreater(added[0].order, max(earlier))
        self.assertEqual([d.order for d in added], sorted({d.order for d in added}))

    def test_every_name_is_given_in_all_three_languages(self):
        for direction in DIRECTIONS:
            category = DisciplineCategory.objects.get(name_en=direction)
            for item in [category, *category.disciplines.all()]:
                self.assertTrue(item.name_ru and item.name_kk and item.name_en, f"{item.name_en} misses a locale")
                self.assertNotEqual(item.name_ru, item.name_en, f"{item.name_en} copies another language")

    def test_an_event_in_a_catch_all_reads_as_its_direction(self):
        for direction, kinds in DIRECTIONS.items():
            catch_all = Discipline.objects.get(category__name_en=direction, name_en=kinds[-1])
            event = Competition.objects.create(title=direction, date_start=datetime.date(2027, 5, 15))
            event.disciplines.add(catch_all)
            with translation.override("en"):
                self.assertIn(f"Disciplines: {direction}.", event.search_summary())

    def test_the_api_the_agents_read_lists_them_in_every_language(self):
        listed = {c["name"]["en"]: c for c in self.client.get("/api/v1/disciplines/").json()}
        for direction, kinds in DIRECTIONS.items():
            self.assertIn(direction, listed)
            self.assertTrue(listed[direction]["name"]["ru"] and listed[direction]["name"]["kk"])
            self.assertEqual([d["name"]["en"] for d in listed[direction]["disciplines"]], kinds)
            for discipline in listed[direction]["disciplines"]:
                for locale in ("ru", "kk", "en"):
                    self.assertTrue(discipline["name"][locale], f"{discipline['name']} misses {locale}")

    def test_seeding_again_duplicates_nothing(self):
        """Migrations get replayed on restored backups, so a second run must be a no-op."""
        orders = list(DisciplineCategory.objects.filter(name_en__in=DIRECTIONS).values_list("order", flat=True))
        migration().add_directions(registry, None)
        for direction, kinds in DIRECTIONS.items():
            self.assertEqual(DisciplineCategory.objects.filter(name_en=direction).count(), 1)
            self.assertEqual(Discipline.objects.filter(category__name_en=direction).count(), len(kinds))
        self.assertEqual(
            list(DisciplineCategory.objects.filter(name_en__in=DIRECTIONS).values_list("order", flat=True)), orders
        )

    def test_the_reverse_refuses_to_drop_a_discipline_an_event_uses(self):
        """This guard is the only thing between a rollback and an event losing its discipline."""
        rogaine = Discipline.objects.get(category__name_en="Orienteering", name_en="Rogaining")
        event = Competition.objects.create(title="Rogaine", date_start=datetime.date(2027, 5, 15))
        event.disciplines.add(rogaine)
        with self.assertRaises(RuntimeError):
            migration().remove_directions(registry, None)
        self.assertEqual(list(event.disciplines.values_list("pk", flat=True)), [rogaine.pk])
        for direction, kinds in DIRECTIONS.items():
            self.assertEqual(Discipline.objects.filter(category__name_en=direction).count(), len(kinds))

    def test_the_reverse_removes_the_directions_when_nothing_uses_them(self):
        migration().remove_directions(registry, None)
        self.assertFalse(DisciplineCategory.objects.filter(name_en__in=DIRECTIONS).exists())
        for direction in DIRECTIONS:
            self.assertFalse(Discipline.objects.filter(category__name_en=direction).exists())
