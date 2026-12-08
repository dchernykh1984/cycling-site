"""The model's answer checked into form values: what passes, what is dropped, and the notes."""

from django.test import TestCase, override_settings
from django.utils import translation

from assistant import fields
from assistant.tests.helpers import city, user, venue
from calendar_app.models import Discipline, DisciplineCategory, EventType
from calendar_app.views import _get_locations_data


def _check(answer, current=None, texts=(), rows=(), point=None):
    with translation.override("en"):
        return fields.check(answer, current=current or {}, texts=list(texts), rows=list(rows), point=point)


class TextTests(TestCase):
    def test_the_three_languages_are_kept_and_the_description_is_made_safe(self):
        checked = _check(
            {
                "title": {"ru": " Kofe-raid ", "kk": "Kofe-raid", "en": "Coffee ride", "de": "Kaffee"},
                "description": {"ru": "<p>Start</p><script>alert(1)</script>", "kk": "", "en": "<p>Start</p>"},
                "preview_text": "not three languages",
            }
        )
        self.assertEqual(checked.form["title_ru"], "Kofe-raid")
        self.assertNotIn("title_de", checked.form)
        self.assertEqual(checked.form["description_ru"], "<p>Start</p>")
        self.assertEqual(checked.form["description_kk"], "")
        self.assertNotIn("preview_text_ru", checked.form)
        self.assertEqual(checked.set["title"], {"ru": "Kofe-raid", "kk": "Kofe-raid", "en": "Coffee ride"})

    def test_a_text_is_cut_to_its_column(self):
        checked = _check({"title": {"ru": "x" * 300}, "preview_text": {"en": "y" * 300}})
        self.assertEqual(len(checked.form["title_ru"]), 255)
        self.assertEqual(len(checked.form["preview_text_en"]), 200)


class DateTests(TestCase):
    def test_dates_are_kept_when_they_are_dates(self):
        checked = _check({"date_start": "2026-10-31", "date_end": "31 October"})
        self.assertEqual(checked.form, {"date_start": "2026-10-31"})

    def test_an_end_before_the_start_is_emptied(self):
        self.assertEqual(_check({"date_start": "2026-11-02", "date_end": "2026-11-01"}).form["date_end"], "")
        moved = _check({"date_start": "2026-11-05"}, current={"date_start": "2026-10-31", "date_end": "2026-11-01"})
        self.assertEqual(moved.form, {"date_start": "2026-11-05", "date_end": ""})


class IdTests(TestCase):
    def test_only_ids_the_site_has_are_kept(self):
        ride = EventType.objects.create(name="Ride")
        gravel = Discipline.objects.create(name="Gravel", category=DisciplineCategory.objects.create(name="Road"))
        checked = _check({"event_type_ids": [ride.pk, 99999, "x"], "discipline_ids": [str(gravel.pk)]})
        self.assertEqual(checked.form["event_types"], [ride.pk])
        self.assertEqual(checked.form["disciplines"], [gravel.pk])


class LinkTests(TestCase):
    TEXTS = ("The track: https://www.strava.com/routes/3398 and the post t.me/ubt_club/812",)

    def test_a_link_the_user_wrote_is_kept_whatever_its_scheme(self):
        checked = _check(
            {"url_route": "https://strava.com/routes/3398/", "url_announcement": "https://t.me/ubt_club/812"},
            texts=self.TEXTS,
        )
        self.assertEqual(checked.form["url_route"], "https://strava.com/routes/3398/")
        self.assertEqual(checked.form["url_announcement"], "https://t.me/ubt_club/812")
        self.assertEqual(checked.notes, [])

    def test_a_link_nobody_wrote_is_dropped_with_a_note(self):
        checked = _check({"url_registration": "https://example.org/register"}, texts=self.TEXTS)
        self.assertNotIn("url_registration", checked.form)
        self.assertEqual(
            checked.notes,
            ["A link that is in neither your messages nor the form was left out: https://example.org/register"],
        )

    def test_a_link_counts_as_written_only_whole_never_as_the_start_of_a_longer_one(self):
        checked = _check(
            {"url_route": "https://strava.com/routes/339", "url_announcement": "t.me/ubt_club"}, texts=self.TEXTS
        )
        self.assertEqual(checked.form, {"url_announcement": "https://t.me/ubt_club"})
        self.assertEqual(
            checked.notes,
            ["A link that is in neither your messages nor the form was left out: https://strava.com/routes/339"],
        )

    @override_settings(SITE_BASE_URL="https://ubt.test")
    def test_a_page_of_the_site_is_one_page_in_every_language(self):
        texts = ["The whole race: https://ubt.test/ru/calendar/250/."]
        description = {
            "ru": '<p><a href="https://ubt.test/ru/calendar/250/">Spicy Ride</a></p>',
            "kk": '<p><a href="https://www.ubt.test/kk/calendar/250/">Spicy Ride</a></p>',
            "en": '<p><a href="/en/calendar/250/">Spicy Ride</a></p>',
        }
        checked = _check({"description": description}, texts=texts)
        self.assertEqual(checked.notes, [])
        self.assertIn('href="https://www.ubt.test/kk/calendar/250/"', checked.form["description_kk"])
        self.assertIn('href="/en/calendar/250/"', checked.form["description_en"])

    @override_settings(SITE_BASE_URL="https://ubt.test")
    def test_another_page_of_the_site_or_another_sites_page_in_another_language_is_not(self):
        texts = [
            "https://ubt.test/ru/calendar/250/, https://other.test/ru/calendar/250/, https://fakeubt.test/ru/news/7/"
        ]
        links = (
            "https://ubt.test/kk/calendar/25/",
            "https://other.test/kk/calendar/250/",
            "/kk/news/250/",
            "https://ubt.test/kk/news/7/",
        )
        description = {"kk": "<p>" + " ".join(f'<a href="{link}">x</a>' for link in links) + "</p>"}
        checked = _check({"description": description}, texts=texts)
        self.assertNotIn("href", checked.form["description_kk"])
        self.assertEqual(len(checked.notes), 4)

    def test_a_link_the_form_already_holds_is_kept(self):
        current = {
            "url_route": "https://strava.com/routes/9",
            "description": {"ru": '<p>Registration: <a href="https://reg.test/42">here</a></p>', "kk": "", "en": ""},
        }
        answer = {"url_route": "https://strava.com/routes/9", "url_registration": "https://reg.test/42"}
        checked = _check(answer, current=current)
        self.assertEqual(checked.form, answer)
        self.assertEqual(checked.notes, [])

    def test_a_link_inside_a_description_must_have_been_written_too(self):
        description = (
            '<p>Track: <a href="https://strava.com/routes/3398">Strava</a>, '
            '<a href="https://made.up/page">details</a>, <a href="mailto:club@example.org">mail</a></p>'
        )
        checked = _check({"description": {"ru": description}}, texts=[*self.TEXTS, "club@example.org"])
        shown = checked.form["description_ru"]
        self.assertIn('href="https://strava.com/routes/3398"', shown)
        self.assertIn('href="mailto:club@example.org"', shown)
        self.assertIn(", details, ", shown)
        self.assertNotIn("made.up", shown)
        self.assertEqual(
            checked.notes, ["A link that is in neither your messages nor the form was left out: https://made.up/page"]
        )

    def test_an_empty_link_empties_the_field(self):
        self.assertEqual(_check({"url_route": ""}).form, {"url_route": ""})


class PlaceTests(TestCase):
    def setUp(self):
        self.town = city()
        self.shop = venue(self.town)
        self.rows = _get_locations_data(user())

    def test_a_known_venue_is_chosen_and_the_place_kept_in_the_contracts_words(self):
        answer = {"place": {"city": "Testville", "venue": {"en": "Giant shop, Abay 47"}, "junk": "x"}}
        checked = _check(answer, rows=self.rows)
        self.assertEqual(checked.form, {"location": self.shop.pk})
        self.assertEqual(
            checked.set["place"],
            {
                "country": "",
                "region": "",
                "city": "Testville",
                "venue": {"ru": "", "kk": "", "en": "Giant shop, Abay 47"},
                "lat": None,
                "lng": None,
            },
        )

    def test_typed_coordinates_count_only_when_the_user_wrote_them(self):
        answer = {"place": {"city": "Testville", "venue": {"ru": "Most"}, "lat": 43.21, "lng": 76.88}}
        typed = _check(answer, texts=["Start at the bridge, 43,21 76.88"], rows=self.rows)
        self.assertEqual((typed.form["new_venue"]["lat"], typed.form["new_venue"]["lng"]), (43.21, 76.88))
        made_up = _check(answer, texts=["Start at the bridge"], rows=self.rows)
        self.assertIsNone(made_up.form["new_venue"]["lat"])
        from_track = _check(answer, texts=["Start at the bridge"], rows=self.rows, point=(43.2, 76.9))
        self.assertEqual(from_track.form["new_venue"]["lat"], 43.2)

    def test_a_city_the_site_lacks_leaves_the_place_alone_with_a_note(self):
        checked = _check({"place": {"city": "Nowhereville", "venue": {"ru": "Stadion"}}}, rows=self.rows)
        self.assertEqual(checked.form, {})
        self.assertNotIn("place", checked.set)
        self.assertEqual(checked.notes, ["Nowhereville is not among the site's places: choose the place in the form."])

    def test_an_answer_that_is_not_an_object_changes_nothing(self):
        checked = _check(["not", "an", "object"])
        self.assertEqual((checked.set, checked.form, checked.notes), ({}, {}, []))


class NewsTests(TestCase):
    def test_a_news_answer_sets_its_texts_and_nothing_an_event_has(self):
        answer = {
            "title": {"kk": " Zhanalyq "},
            "intro": {"en": "x" * 600},
            "body": {"en": '<p>Text</p><img src="image:1"><script>x</script>'},
            "date_start": "2026-11-01",
            "url_route": "https://example.org/r",
        }
        checked = fields.check(
            answer, kind="news", current={}, texts=[], rows=[], images=['<img src="https://example.org/a.png">']
        )
        self.assertEqual(set(checked.form), {"title_kk", "intro_en", "body_en"})
        self.assertEqual(checked.form["title_kk"], "Zhanalyq")
        self.assertEqual(len(checked.form["intro_en"]), 500)
        self.assertIn('src="https://example.org/a.png"', checked.form["body_en"])
        self.assertNotIn("script", checked.form["body_en"])
        self.assertEqual(checked.notes, [])


class ScheduleTests(TestCase):
    """The schedule's rows of an answer (issue #614): checked as the event form checks them."""

    def setUp(self):
        self.town = city()
        self.shop = venue(self.town)
        self.rows = _get_locations_data(user())

    def test_rows_come_with_their_day_time_three_texts_and_one_start(self):
        answer = {
            "schedule": [
                {"day": 1, "time": "06:45", "text": {"ru": "Sbor", "kk": "Zhinalu", "en": "Meeting"}},
                {"day": 1, "time": "07:00", "text": {"ru": ""}, "start": True},
                {"day": 2, "time": "01:30:00", "text": {"en": "Finish"}, "start": True},
                {"day": 1, "text": {"ru": "No time"}},
                {"day": "x", "time": "25:00"},
                {"day": 20261213, "time": "09:00", "text": {"ru": "A date for a day"}},
            ]
        }
        checked = _check(answer, rows=self.rows)
        self.assertEqual(
            [(r["day"], r["time"], r["text_ru"], r["text_en"], r["start"]) for r in checked.form["schedule"]],
            [(1, "06:45", "Sbor", "Meeting", False), (1, "07:00", "", "", True), (2, "01:30", "", "Finish", False)],
        )
        self.assertEqual([r["time"] for r in checked.set["schedule"]], ["06:45", "07:00", "01:30"])

    def test_an_hour_of_one_digit_reads_and_rows_none_of_which_read_leave_the_schedule_as_it_is(self):
        checked = _check({"schedule": [{"time": "7:00", "start": True}, {"time": "9:30:00"}]})
        self.assertEqual([r["time"] for r in checked.form["schedule"]], ["07:00", "09:30"])
        left = _check({"schedule": [{"time": "seven"}, {"text": {"ru": "Finish"}}]})
        self.assertNotIn("schedule", left.form)
        self.assertNotIn("schedule", left.set)
        self.assertEqual(left.notes, ["The schedule was left as it is: none of its times could be read."])

    def test_a_row_s_place_is_a_venue_of_the_site_s_or_the_numbers_the_user_wrote(self):
        shop = {"city": "Testville", "venue": {"en": "Giant shop, Abay 47"}}
        bridge = {"city": "Testville", "venue": {"ru": "Most"}, "lat": 43.21, "lng": 76.88}
        answer = {"schedule": [{"time": "07:00", "start": True, "place": shop}, {"time": "09:00", "place": bridge}]}
        checked = _check(answer, texts=["Start at the shop, then the bridge at 43.21 76.88"], rows=self.rows)
        shown = checked.form["schedule"]
        self.assertEqual(shown[0]["location"], self.shop.pk)
        self.assertEqual((shown[1]["lat"], shown[1]["lng"]), (43.21, 76.88))
        self.assertEqual(checked.notes, [])

    def test_a_point_pasted_with_many_decimals_is_kept_to_six(self):
        point = {"lat": 43.23894950561337, "lng": 76.88970912345}
        answer = {"schedule": [{"time": "07:00", "start": True, "place": point}]}
        checked = _check(answer, texts=["Start at 43.23894950561337, 76.88970912345"], rows=self.rows)
        shown = checked.form["schedule"][0]
        self.assertEqual((shown["lat"], shown["lng"]), (43.23895, 76.889709))

    def test_a_spot_the_site_lacks_or_a_city_alone_leaves_the_row_without_a_place_and_says_so(self):
        answer = {
            "schedule": [
                {"time": "07:00", "place": {"city": "Testville", "venue": {"ru": "Stadion"}}},
                {"time": "09:00", "place": {"city": "Testville"}},
            ]
        }
        checked = _check(answer, texts=["Start at the stadium"], rows=self.rows)
        self.assertEqual([set(r) & {"location", "lat"} for r in checked.form["schedule"]], [set(), set()])
        self.assertEqual(
            checked.notes,
            [
                "Choose the place of the 07:00 row in the form: Stadion is not one of the site's venues.",
                "Choose the place of the 09:00 row in the form: Testville is not one of the site's venues.",
            ],
        )

    def test_the_places_of_the_form_s_own_rows_given_back_are_kept(self):
        current = {
            "schedule": [
                {"day": 1, "time": "07:00", "start": True, "place": {"location_id": self.shop.pk, "name": "Giant"}},
                {"day": 1, "time": "09:00", "place": {"lat": "43.123456", "lng": "76.654321"}},
            ]
        }
        answer = {
            "schedule": [
                {"time": "07:00", "start": True, "place": {"location_id": self.shop.pk, "name": "Giant"}},
                {"time": "09:00", "place": {"lat": "43.123456", "lng": "76.654321"}},
                {"time": "14:00", "text": {"en": "Awards"}},
                {"time": "15:00", "place": {"location_id": self.shop.pk + 1000, "name": "Not the form's"}},
            ]
        }
        checked = _check(answer, current=current, rows=self.rows)
        shown = checked.form["schedule"]
        self.assertEqual(shown[0]["location"], self.shop.pk)
        self.assertEqual((shown[1]["lat"], shown[1]["lng"]), (43.123456, 76.654321))
        self.assertEqual([set(r) & {"location", "lat"} for r in shown[2:]], [set(), set()])

    def test_what_the_form_shows_fixed_is_left_as_it_is_and_said_so(self):
        current = {"fixed": ["date_end", "date_start", "preview_text"]}
        answer = {"date_start": "2026-12-19", "preview_text": {"en": "Saturday"}, "title": {"en": "Night ride"}}
        checked = _check(answer, current=current)
        self.assertEqual(set(checked.form) & {"date_start", "preview_text_en"}, set())
        self.assertEqual(checked.form["title_en"], "Night ride")
        self.assertEqual(
            checked.notes,
            ["The event's days and the line under its link follow its virtual rides: they were left as they are."],
        )

    def test_an_empty_list_empties_the_schedule_and_none_leaves_it(self):
        self.assertEqual(_check({"schedule": []}).form, {"schedule": []})
        self.assertNotIn("schedule", _check({"title": {"ru": "x"}}).form)
