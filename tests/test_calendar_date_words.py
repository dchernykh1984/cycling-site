"""The month and weekday names the calendar script writes dates with (issue #330)."""

from django.test import SimpleTestCase
from django.utils.translation import override as translation_override

from calendar_app.views import calendar_date_words


class CalendarDateWordsTests(SimpleTestCase):
    def test_every_month_and_weekday_is_there(self):
        words = calendar_date_words()
        self.assertEqual(len(words["months"]), 12)
        self.assertEqual(len(words["weekdays"]), 7)
        self.assertEqual(len(words["weekday_short"]), 7)

    def test_the_week_starts_on_monday(self):
        with translation_override("en"):
            words = calendar_date_words()
        self.assertEqual(words["weekdays"][0], "Monday")
        self.assertEqual(words["weekdays"][6], "Sunday")

    def test_months_take_the_form_a_date_takes(self):
        """Russian writes a date with the genitive month, which ends in 'ya' -- not the bare name."""
        # Built from its code point: source files stay ASCII (see the pre-commit hook).
        genitive_ending = "\u044f"
        with translation_override("ru"):
            october = calendar_date_words()["months"][9]
        self.assertTrue(october.endswith(genitive_ending), october)

    def test_kazakh_comes_from_the_catalogue_not_the_browser(self):
        with translation_override("kk"):
            words = calendar_date_words()
        with translation_override("en"):
            english = calendar_date_words()
        self.assertNotEqual(words["months"], english["months"])
        self.assertNotEqual(words["weekdays"], english["weekdays"])
        self.assertNotEqual(words["weekday_short"], english["weekday_short"])

    def test_kazakh_calls_each_day_by_its_own_short_name(self):
        """Django's own catalogue heads Tuesday's column with Saturday's (the review of pull request 743)."""
        with translation_override("kk"):
            short = calendar_date_words()["weekday_short"]
        self.assertEqual(
            short, "\u0414\u0441 \u0421\u0441 \u0421\u0440 \u0411\u0441 \u0416\u043c \u0421\u0431 \u0416\u0441".split()
        )

    def test_kazakh_spells_friday_with_its_own_letter(self):
        """Django's own catalogue has a plain "u" there (the review of pull request 743)."""
        with translation_override("kk"):
            self.assertEqual(calendar_date_words()["weekdays"][4], "\u0436\u04b1\u043c\u0430")

    def test_inside_a_date_russian_and_kazakh_write_lower_case(self):
        for language in ("ru", "kk"):
            with translation_override(language):
                words = calendar_date_words()
            for word in words["months"] + words["weekdays"]:
                self.assertEqual(word, word.lower(), (language, word))

    def test_english_keeps_its_capitals(self):
        with translation_override("en"):
            words = calendar_date_words()
        self.assertEqual(words["months"][9], "October")
        self.assertEqual(words["weekdays"][1], "Tuesday")

    def test_only_kazakh_places_the_year_first(self):
        for language in ("ru", "kk", "en"):
            with translation_override(language):
                self.assertEqual(calendar_date_words()["year_first"], language == "kk")
