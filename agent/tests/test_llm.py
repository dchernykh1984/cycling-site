from agent.llm import _KIND_GUIDANCE, _SYSTEM, _prompt
from agent.models import KnownEvents, Source, Taxonomy


def _prompt_for(source: Source) -> str:
    return _prompt("body text", source, guidance="", known=KnownEvents(), taxonomy=Taxonomy())


def test_prompt_includes_aggregator_framing_and_hint():
    src = Source("aggregator", "ref", "https://battistrada.com/cal/", hint="use each race's own page")
    out = _prompt_for(src)
    assert "Source type (aggregator)" in out
    assert "AGGREGATOR" in out  # the aggregator-specific instruction
    assert "Source-specific hint: use each race's own page" in out


def test_prompt_pushes_full_calendar_extraction():
    # Aggregator framing tells the model to enumerate every row; the system prompt explains that a
    # month heading + a row's day number is a real date (the fix for terse calendars like bike-events).
    assert "row by row" in _prompt_for(Source("aggregator", "r", "https://cal.kz/"))
    assert "heading" in _SYSTEM


def test_prompt_organizer_and_public_channel_have_distinct_framing():
    organizer = _prompt_for(Source("organizer", "r", "https://athletex.kz/"))
    channel = _prompt_for(Source("tg_public", "r", "https://t.me/s/kztime"))
    assert "ORGANIZER" in organizer and "TELEGRAM" not in organizer
    assert "TELEGRAM" in channel and "ORGANIZER" not in channel


def test_prompt_without_hint_omits_the_hint_line():
    assert "Source-specific hint:" not in _prompt_for(Source("organizer", "r", "https://x.kz/"))


def test_kind_guidance_covers_exactly_the_fetchable_kinds():
    assert set(_KIND_GUIDANCE) == {"aggregator", "organizer", "tg_public"}


def test_system_prompts_do_not_narrow_the_brief_to_cycling():
    """guidance.md widened the brief to running, triathlon, skiing, orienteering, adventure and obstacle races;
    the system turn must agree.

    The guidance and the per-source hints ride in the user turn. A system prompt asking for cycling
    only contradicts them -- with a running calendar as the source, that conflict resolves to an
    empty extraction.
    """
    from agent.llm import _ENRICH_SYSTEM, _SYSTEM

    for prompt in (_SYSTEM, _ENRICH_SYSTEM):
        assert "cycling competitions from" not in prompt
        assert "ONE cycling event" not in prompt
    assert "running" in _SYSTEM and "triathlon" in _SYSTEM
    # (the maintainer, 2026-11-30) and the three sports added as directions
    for sport in ("orienteering", "adventure racing", "obstacle course racing"):
        assert sport in _SYSTEM, sport


def test_system_prompt_explains_that_links_are_listed_under_their_name():
    # The names are what let a race be matched to its own page; without saying they are there,
    # the model has no reason to look for them.
    assert '"name - url"' in _SYSTEM
    assert "which race a link belongs to" in _SYSTEM


def test_aggregator_guidance_asks_only_for_a_link_that_can_exist():
    # A calendar's listing page links each race's own entry, but not the organizer's site, so
    # demanding the organizer's page outright left the model with nothing to pick and it gave up.
    guidance = _KIND_GUIDANCE["aggregator"]
    assert "otherwise the race's own entry page on this calendar" in guidance
    assert "leave source_url" in guidance  # empty beats pointing at the listing


def test_aggregator_guidance_still_forbids_the_listing_url():
    assert "NEVER" in _KIND_GUIDANCE["aggregator"]
    assert "listing URL" in _KIND_GUIDANCE["aggregator"]


def test_enrichment_moves_a_calendar_entry_to_the_organizers_page():
    from agent.llm import _ENRICH_SYSTEM

    assert "organizer's own page for this race" in _ENRICH_SYSTEM
    assert "second-hand copy" in _ENRICH_SYSTEM  # says why, so the rule is not cargo-culted


def _known_with(*dates: str):
    from agent.models import KnownEvents

    known = KnownEvents()
    for date in dates:
        known.existing.append({"title": f"Race {date}", "titles": [f"Race {date}"], "date_start": date})
    return known


def _prompt_with_known(known, today: str) -> str:
    from agent.llm import _prompt
    from agent.models import Source, Taxonomy

    source = Source(ref="s", kind="organizer", fetch_url="https://example.test/")
    return _prompt("text", source, "", known, Taxonomy(), today=today)


def test_the_known_events_shown_to_the_model_are_the_upcoming_ones():
    """A run only ever proposes future events, so past ones must not crowd them out of the list.

    The site had 374 approved events and room for 200; filling from the top spent most of the room
    on races that had already happened, so a real upcoming duplicate went unmentioned.
    """
    from agent.llm import _MAX_EXISTING, upcoming_first

    past = [f"2020-01-{day:02d}" for day in range(1, 29)] * 10  # 280 past events
    upcoming = ["2026-09-26", "2026-10-04"]
    known = _known_with(*past, *upcoming)
    shown = upcoming_first(known.existing, _MAX_EXISTING, "2026-07-26")

    assert len(shown) == _MAX_EXISTING
    assert [item["date_start"] for item in shown[:2]] == upcoming


def test_an_upcoming_event_reaches_the_prompt_even_from_the_end_of_a_long_list():
    known = _known_with(*[f"2020-01-{day:02d}" for day in range(1, 29)] * 10, "2026-09-26")
    assert "Race 2026-09-26 (2026-09-26)" in _prompt_with_known(known, "2026-07-26")


def test_past_events_still_fill_the_room_that_is_left():
    # They are cheap dedup hints while there is room -- most recent first, as those recur soonest.
    known = _known_with("2020-01-01", "2026-01-01", "2026-09-26")
    from agent.llm import _MAX_EXISTING, upcoming_first

    shown = [item["date_start"] for item in upcoming_first(known.existing, _MAX_EXISTING, "2026-07-26")]
    assert shown == ["2026-09-26", "2026-01-01", "2020-01-01"]


def test_an_event_with_no_date_does_not_crowd_out_a_real_one():
    known = _known_with("", "2026-09-26")
    from agent.llm import upcoming_first

    shown = [item["date_start"] for item in upcoming_first(known.existing, 1, "2026-07-26")]
    assert shown == ["2026-09-26"]


def test_each_discipline_comes_with_its_direction():
    """Several directions have their "Relay", "Sprint" or "Other": a bare name leaves the model to guess the sport."""
    from agent.llm import opening

    taxonomy = Taxonomy(
        disciplines=[
            {"id": 8, "name": "Relay", "category": "Road Cycling"},
            {"id": 98, "name": "Relay", "category": "Orienteering"},
            {"id": 5, "name": "Brevet"},
        ]
    )
    text = opening("", taxonomy)
    assert "8=Road Cycling: Relay, 98=Orienteering: Relay, 5=Brevet" in text
    assert "Disciplines (id=direction: name):" in text


def test_both_prompts_ask_for_the_times_the_text_states_and_the_event_given_back_carries_its_schedule():
    """The schedule (issue #614): asked for in the extraction's shape, and refined with the event it came with."""
    from agent.llm import _ENRICH_SYSTEM, _event_json
    from agent.models import Candidate

    assert '"schedule": [{"day": int, "time": "HH:MM"' in _SYSTEM
    assert "a time is never guessed" in _SYSTEM
    assert "same schema as the extraction" in _ENRICH_SYSTEM
    rows = [{"day": 1, "time": "07:00", "text": {"ru": "Start", "kk": "", "en": ""}, "start": True}]
    assert '"schedule": [{"day": 1, "time": "07:00"' in _event_json(
        Candidate(title="Race", date_start="2027-05-01", schedule=rows)
    )
