from dataclasses import replace

import pytest

from agent.enrich import details_address, merge_candidate, should_enrich
from agent.models import Candidate, Source


def _cand(**kw):
    return replace(Candidate(title="Race", date_start="2026-08-01"), **kw)


def test_should_enrich_true_for_a_specific_page():
    assert should_enrich(_cand(source_url="https://athletex.kz/competitions/aqb6")) is True


def test_should_enrich_false_for_homepage_or_bad_url():
    assert should_enrich(_cand(source_url="https://athletex.kz/")) is False  # bare homepage
    assert should_enrich(_cand(source_url="https://athletex.kz")) is False  # no path
    assert should_enrich(_cand(source_url="")) is False
    assert should_enrich(_cand(source_url="ftp://host/x")) is False  # not http(s)
    assert should_enrich(_cand(source_url="not a url")) is False


def test_merge_prefers_refined_nonempty_and_keeps_base_otherwise():
    base = _cand(source_url="https://x.kz/e/1", description="short", url_route="", title_en="Race EN")
    refined = _cand(
        source_url="https://echo/ignored",
        description="<p>full</p>",
        url_route="https://strava.com/routes/1",
        title_en="",  # empty -> base's value is kept
    )
    merged = merge_candidate(base, refined)
    assert merged.description == "<p>full</p>"  # refined wins
    assert merged.url_route == "https://strava.com/routes/1"  # refined fills an empty base field
    assert merged.title_en == "Race EN"  # base kept where refined is empty
    assert merged.source_url == "https://x.kz/e/1"  # the announcement page is preserved


def test_merge_keeps_base_when_refinement_is_empty():
    base = _cand(source_url="https://x.kz/e/1", description="keep me", city="Almaty")
    refined = Candidate(title="", date_start="")  # nothing useful came back
    merged = merge_candidate(base, refined)
    assert merged.title == "Race"
    assert merged.description == "keep me"
    assert merged.city == "Almaty"


def test_merge_keeps_only_the_schedule_s_rows_within_the_merged_days():
    """Issue #614: a row past the refined event's days would make the site refuse the whole event."""
    rows = [
        {"day": 1, "time": "07:00", "text": {"ru": "Start", "kk": "", "en": ""}, "start": True},
        {"day": 3, "time": "12:00", "text": {"ru": "Awards", "kk": "", "en": ""}, "start": False},
    ]
    base = _cand(date_end="2026-08-03", schedule=rows)
    merged = merge_candidate(base, _cand(date_end="2026-08-02"))  # the page gives two days, and no schedule
    assert (merged.date_end, [r["day"] for r in merged.schedule]) == ("2026-08-02", [1])
    assert merge_candidate(base, _cand()).schedule == rows  # nothing refined: the base's days and rows


# -- an event page drawn in the browser, its details read where its source says (events_sources.yaml `details`)

_DETAILED = [
    Source(
        "organizer",
        "https://orient.example/",
        "https://orient.example/api?action=calendar",
        details="https://orient.example/api?action=event_details&slug={page}",
    ),
    Source("organizer", "https://club.example/", "https://club.example/"),
]


@pytest.mark.parametrize(
    ("page", "read"),
    [
        (
            "https://orient.example/event/new-year-2026",
            "https://orient.example/api?action=event_details&slug=new-year-2026",
        ),
        (
            "https://www.orient.example/event/new-year-2026/",
            "https://orient.example/api?action=event_details&slug=new-year-2026",
        ),
        ("https://orient.example/event/a b?lang=ru", "https://orient.example/api?action=event_details&slug=a%20b"),
        ("https://orient.example/", ""),  # no page of an event
        ("https://club.example/events/night-sprint/", ""),  # its own page, read as it is
        ("https://elsewhere.example/event/new-year-2026", ""),  # another site's: never this source's API
        ("", ""),
    ],
)
def test_an_event_s_details_come_from_its_own_site_s_details_address(page, read):
    assert details_address(page, _DETAILED) == read
