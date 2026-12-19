"""E2E for the riders on the event's map (issue #447, research R11): on a phone, a reader the event lets see its riders
finds their marks with their words, opens a rider's track with a tap, and takes the map full screen and back; nothing
scrolls sideways and the controls take a tap; in every skin the words under the map read."""

import datetime
import re

import pytest
from django.utils import timezone
from django.utils.translation import override, pgettext
from playwright.sync_api import Page, expect

from accounts.models import User
from registrations.models import CompetitionRegistration
from tests.e2e.contrast import is_large, legibility
from tests.e2e.test_skin_contrast import NO_FADES, _in_state
from tracking.models import Audience, EventTracking, Gate, GateKind, LinePoint, ShownLevel, ShownMarks, Track


@pytest.fixture
def ridden(approved_competition):
    tracking = EventTracking.objects.create(competition=approved_competition, enabled=True, audience=Audience.EVERYONE)
    Gate.objects.create(  # the finish, across the riders' way: readers see it on the map
        tracking=tracking,
        kind=GateKind.LINE_EITHER,
        a_lat=43.204,
        a_lon=76.899,
        b_lat=43.204,
        b_lon=76.901,
        point=0,
        name_en="Finish",
    )
    rider = User.objects.create_user(username="e2e_map_rider", email="e2e_map_rider@test.local", password="pw12345!")
    entry = CompetitionRegistration.objects.create(
        competition=approved_competition,
        user=rider,
        first_name="Ivan",
        last_name="Petrov",
        birth_date=datetime.date(1990, 6, 15),
        gender="M",
    )
    track = Track.objects.create(tracking=tracking, registration=entry, user=rider)
    now = timezone.now()
    for i in range(5):
        LinePoint.objects.create(
            track=track, moment=now - datetime.timedelta(minutes=5 - i), lat=43.2 + i * 0.002, lon=76.9
        )
    ShownMarks.objects.create(
        tracking=tracking,
        level=ShownLevel.READER,
        built_at=now,
        riders=[{"registration": entry.pk, "fields": {"bib": "77"}, "lat": 43.208, "lon": 76.9, "finished": False}],
        shown_at={str(entry.pk): int(now.timestamp() * 1000)},
        opened_at={str(entry.pk): int((now - datetime.timedelta(minutes=6)).timestamp() * 1000)},  # the window opened
    )
    return approved_competition


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_on_a_phone_a_reader_sees_the_riders_opens_a_track_and_goes_full_screen(page: Page, live_server, ridden, lang):
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/{lang}/calendar/{ridden.pk}/")
    tooltip = page.locator(".leaflet-tooltip", has_text="77")
    expect(tooltip).to_be_visible()
    expect(page.locator("#competition-map path.tracking-gate-shape")).to_have_count(1)  # who sees riders sees gates
    paths = page.locator("#competition-map path.leaflet-interactive:not(.tracking-gate-shape)")
    drawn = page.locator("#competition-map path:not(.leaflet-interactive)")  # a track takes no tap
    lines_before = drawn.count()
    # a finger's tap beside the small mark, inside its 44 px, opens the track
    boxes = [box for box in (p.bounding_box() for p in paths.all()) if box]
    mark = min(boxes, key=lambda box: box["width"])
    page.mouse.click(mark["x"] + mark["width"] / 2, mark["y"] + mark["height"] / 2 + 17)
    expect(drawn).not_to_have_count(lines_before)
    button = page.locator("#tracking-full-screen")
    box = button.bounding_box()
    assert box and min(round(box["height"], 1), round(box["width"], 1)) >= 44, box
    button.press("Enter")
    expect(button).to_have_attribute("aria-pressed", "true")
    button.press("Enter")
    expect(button).to_have_attribute("aria-pressed", "false")
    assert page.evaluate("document.scrollingElement.scrollWidth <= document.scrollingElement.clientWidth")


def _mark_box(page: Page):
    # the rider's mark: the smallest of the riders' shapes, a reach around it a finger's 44 px -- in the map's own
    # place, whatever the page scrolled; a shape past Leaflet's renderer (the view and a tenth round it) is an empty
    # "M0 0", to which Chromium still gives a stroke's 3 px box: never a mark (review)
    paths = page.locator("#competition-map path.leaflet-interactive:not(.tracking-gate-shape):not([d='M0 0'])")
    boxes = [box for box in (p.bounding_box() for p in paths.all()) if box and box["width"]]
    assert boxes, "no rider's mark drawn on the map"
    box = min(boxes, key=lambda b: b["width"])
    frame = page.locator("#competition-map").bounding_box()
    assert frame
    return {**box, "x": box["x"] - frame["x"], "y": box["y"] - frame["y"]}


def _settled_mark(page: Page):
    # the mark once the map stands still: the first poll's fit may still be zooming when its words show
    before = None
    for _ in range(20):
        now = _mark_box(page)
        if before and abs(now["x"] - before["x"]) < 0.5 and abs(now["y"] - before["y"]) < 0.5:
            return now
        before = now
        page.wait_for_timeout(300)
    return before


def _open_the_slider(page: Page):
    page.locator("#tracking-time").press("Enter")
    expect(page.locator("#tracking-time-range")).to_be_enabled()
    expect(page.locator(".leaflet-tooltip", has_text="77")).to_have_count(1)


_SLIDE = (
    "(at) => { const r = document.getElementById('tracking-time-range');"
    " r.value = String(at); r.dispatchEvent(new Event('input')); return +r.value; }"
)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_on_a_phone_a_reader_moves_the_riders_back_in_time_and_back_to_now(page: Page, live_server, ridden, lang):
    """Issue #679: the slider sets the mark where the rider was at the moment picked; closed, the live mark is back."""
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/{lang}/calendar/{ridden.pk}/")
    page.add_style_tag(content=NO_FADES)
    expect(page.locator(".leaflet-tooltip", has_text="77")).to_be_visible()
    live = _settled_mark(page)
    button = page.locator("#tracking-time")
    _open_the_slider(page)
    expect(button).to_have_attribute("aria-expanded", "true")
    slider = page.locator("#tracking-time-range")
    expect(page.locator("#tracking-time-said")).not_to_be_empty()
    # it opens at the riders' last moment, reached by whole minutes back from it: on their live place
    assert page.evaluate(
        "(() => { const r = document.getElementById('tracking-time-range');"
        " return +r.value === +r.max && (r.max - r.min) % 60000 === 0; })()"
    )
    last = _settled_mark(page)
    assert abs(last["y"] - live["y"]) < 2, (last, live)
    page.evaluate(
        "() => { const r = document.getElementById('tracking-time-range');"
        " r.value = String(+r.max - 60000); r.dispatchEvent(new Event('input')); }"
    )
    earlier = _mark_box(page)
    assert earlier["y"] > last["y"] + 5, (earlier, last)  # a minute before, further south
    for control in (button, slider):
        box = control.bounding_box()
        assert box and round(box["height"], 1) >= 44, box
    assert page.evaluate("document.scrollingElement.scrollWidth <= document.scrollingElement.clientWidth")
    button.press("Enter")
    expect(button).to_have_attribute("aria-expanded", "false")
    expect(slider).to_be_hidden()
    # the live mark back in its place
    page.wait_for_function(
        "(y) => { const top = document.getElementById('competition-map').getBoundingClientRect().top;"
        " return [...document.querySelectorAll('#competition-map path.leaflet-interactive:not(.tracking-gate-shape)')]"
        ".some(p => { const r = p.getBoundingClientRect(); return r.width < 40 && Math.abs(r.top - top - y) < 2; }); }",
        arg=live["y"],
    )


@pytest.mark.django_db(transaction=True)
def test_a_rider_the_site_gives_no_more_leaves_the_slider_too(page: Page, live_server, ridden):
    """Hidden or rejected while the slider is open, a rider left the live marks alone and stayed on it (review)."""
    page.goto(f"{live_server.url}/en/calendar/{ridden.pk}/")
    page.add_style_tag(content=NO_FADES)
    expect(page.locator(".leaflet-tooltip", has_text="77")).to_be_visible()
    _open_the_slider(page)
    page.route("**/tracking/positions", lambda route: route.fulfill(json={"riders": [], "late_s": 0}))
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")  # the poll, at once
    expect(page.locator(".leaflet-tooltip", has_text="77")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_the_slider_never_slides_a_rider_across_a_hole_in_the_coverage(page: Page, live_server, ridden):
    """An hour with no network: the rider stands at their last place before it, never on the straight line (review)."""
    # ten in the morning of the site's day: across a midnight the slider opens on the last day, both slides fall on its
    # first moment and the test passed unmeasured (review)
    start = int(timezone.localtime().replace(hour=10, minute=0, second=0, microsecond=0).timestamp() * 1000)
    entry = CompetitionRegistration.objects.get(competition=ridden).pk
    # near the live mark the map fits on at zoom 15 and keeps for the slider: 43.201 lay ~220 px below it, off the
    # 300 px map, where Leaflet draws an empty path (CI)
    way = {
        "line": [[43.2068, 76.9, start], [43.207, 76.9, start + 60_000], [43.209, 76.9, start + 3_660_000]],
        "points": [],
        "breaks": [],
    }
    page.route(
        "**/tracking/history",
        lambda route: route.fulfill(
            json={"moments": True, "riders": [{"registration": entry, "fields": {"bib": "77"}, **way}]}
        ),
    )
    page.goto(f"{live_server.url}/en/calendar/{ridden.pk}/")
    page.add_style_tag(content=NO_FADES)
    expect(page.locator(".leaflet-tooltip", has_text="77")).to_be_visible()
    _open_the_slider(page)
    assert page.evaluate(_SLIDE, start + 60_000) == start + 60_000  # a clamped slide would measure nothing (review)
    before_the_hole = _settled_mark(page)
    assert page.evaluate(_SLIDE, start + 1_860_000) == start + 1_860_000  # half an hour into the hole
    assert abs(_settled_mark(page)["y"] - before_the_hole["y"]) < 1


@pytest.mark.django_db(transaction=True)
def test_a_race_of_days_picks_its_day_by_numbers_in_kazakh_too(page: Page, live_server, ridden):
    """Chrome has no Kazakh month names: the day read "M12 15", its numbers month first (review): 17.12 by hand."""
    now = int(timezone.now().timestamp() * 1000)
    entry = CompetitionRegistration.objects.get(competition=ridden).pk
    way = {
        "line": [[43.20, 76.9, now - 86_400_000], [43.201, 76.9, now - 86_340_000], [43.208, 76.9, now]],
        "points": [],
        "breaks": [],
    }
    page.route(
        "**/tracking/history",
        lambda route: route.fulfill(
            json={"moments": True, "riders": [{"registration": entry, "fields": {"bib": "77"}, **way}]}
        ),
    )
    page.goto(f"{live_server.url}/kk/calendar/{ridden.pk}/")
    expect(page.locator(".leaflet-tooltip", has_text="77")).to_be_visible()
    _open_the_slider(page)
    days = page.locator("#tracking-time-day option").all_inner_texts()
    assert len(days) >= 2 and all(re.fullmatch(r"\d{2}\.\d{2}", day) for day in days), days
    assert not re.search(r"[A-Za-z]", page.locator("#tracking-time-said").inner_text())


@pytest.mark.django_db(transaction=True)
def test_a_riders_words_on_the_map_are_shown_as_text(page: Page, live_server, ridden):
    """A name a rider typed is text by their mark, never markup run in the reader's page."""
    name = '<img src=x onerror="window.__xss=1">'
    marks = ShownMarks.objects.get()
    marks.riders[0]["fields"] = {"name": name}
    marks.save(update_fields=["riders"])
    page.goto(f"{live_server.url}/en/calendar/{ridden.pk}/")
    tooltip = page.locator(".leaflet-tooltip", has_text="onerror")
    expect(tooltip).to_have_text(name)
    assert tooltip.locator("img").count() == 0
    assert page.evaluate("window.__xss") is None


@pytest.mark.django_db(transaction=True)
def test_the_words_under_the_map_read_in_this_skin(page: Page, live_server, ridden):
    page.goto(f"{live_server.url}/en/calendar/{ridden.pk}/")
    page.add_style_tag(content=NO_FADES)
    page.locator("#tracking-time").press("Enter")  # the time slider's words too (issue #679)
    expect(page.locator("#tracking-time-said")).not_to_be_empty()
    shortfalls = []
    for control in page.locator(".tracking-riders-controls .btn, .tracking-riders-controls .small").all():
        for state in ("rest", "hover", "focus"):
            _in_state(page, control, state)
            value = legibility(control)
            if value < (3 if is_large(control) else 4.5):
                shortfalls.append(f"{control.inner_text()!r} ({state}): {value:.2f}")
    assert not shortfalls, shortfalls


@pytest.mark.django_db(transaction=True)
def test_a_rider_calling_for_help_says_so_and_that_a_late_map_is_late(page: Page, live_server, ridden):
    tracking = EventTracking.objects.get(competition=ridden)
    tracking.delay_s = 600
    tracking.save(update_fields=["delay_s"])
    marks = ShownMarks.objects.get()
    marks.riders = [rider | {"help": True} for rider in marks.riders]
    marks.save(update_fields=["riders"])
    page.goto(f"{live_server.url}/en/calendar/{ridden.pk}/")
    tooltip = page.locator(".leaflet-tooltip", has_text="77")
    expect(tooltip).to_contain_text("A call for help")
    expect(tooltip).to_contain_text("tell the organizers")


@pytest.mark.django_db(transaction=True)
def test_a_tap_on_a_riders_own_mark_opens_their_track_whoever_rides_beside_them(page: Page, live_server, ridden):
    """Every reach is drawn under every mark: a neighbour's reach never takes a tap on a rider's own mark."""
    tracking = EventTracking.objects.get(competition=ridden)
    marks = ShownMarks.objects.get(tracking=tracking)
    first = marks.riders[0]
    other_user = User.objects.create_user(username="e2e_map_other", email="e2e_map_other@test.local", password="pw1!")
    other = CompetitionRegistration.objects.create(
        competition=ridden,
        user=other_user,
        first_name="Anna",
        last_name="Ivanova",
        birth_date=datetime.date(1991, 1, 1),
        gender="F",
    )
    Track.objects.create(tracking=tracking, registration=other, user=other_user)
    # some 25 px east at the map's closest zoom: the marks apart, the neighbour's reach over the first mark's edge
    beside = {"registration": other.pk, "fields": {"bib": "78"}, "lat": first["lat"], "lon": first["lon"] + 0.00107}
    marks.riders = [*marks.riders, beside | {"finished": False}]
    marks.shown_at = marks.shown_at | {str(other.pk): marks.shown_at[str(first["registration"])]}
    marks.opened_at = marks.opened_at | {str(other.pk): marks.opened_at[str(first["registration"])]}
    marks.save()
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/en/calendar/{ridden.pk}/")
    expect(page.locator(".leaflet-tooltip", has_text="78")).to_be_visible()
    shown = page.locator("#competition-map path.leaflet-interactive[stroke-width='3']")
    expect(shown).to_have_count(2)
    a, b = (m.bounding_box() for m in shown.all())
    assert a and b
    ax, ay, bx, by = (
        a["x"] + a["width"] / 2,
        a["y"] + a["height"] / 2,
        b["x"] + b["width"] / 2,
        b["y"] + b["height"] / 2,
    )
    apart = ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
    assert 21 < apart < 28, apart
    edge = 6 / apart  # on the first mark, six pixels from its middle towards the neighbour
    with page.expect_request(lambda request: "/tracking/tracks/" in request.url) as asked:
        page.mouse.click(ax + (bx - ax) * edge, ay + (by - ay) * edge)
    assert asked.value.url.endswith(f"/tracks/{first['registration']}"), asked.value.url


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_a_riders_mark_tells_how_long_ago_its_place_was(page: Page, live_server, ridden, lang):
    """FR-035: a phone gone quiet twelve minutes ago -- under the silent limit -- reads as twelve minutes old."""
    marks = ShownMarks.objects.get()
    marks.riders[0]["at"] = int((timezone.now() - datetime.timedelta(minutes=12)).timestamp() * 1000)
    marks.save(update_fields=["riders"])
    page.goto(f"{live_server.url}/{lang}/calendar/{ridden.pk}/")
    with override(lang):
        expect(page.locator(".leaflet-tooltip", has_text="77")).to_contain_text(
            f"12 {pgettext('a position', 'min ago')}"
        )


@pytest.mark.django_db(transaction=True)
def test_riders_no_longer_to_be_seen_leave_the_map(page: Page, live_server, ridden):
    """Once the event lets this reader see the riders no more, the next poll takes the marks and the open track off,
    never leaving them as if live."""
    page.goto(f"{live_server.url}/en/calendar/{ridden.pk}/")
    expect(page.locator(".leaflet-tooltip", has_text="77")).to_be_visible()
    marks = page.locator("#competition-map path.leaflet-interactive:not(.tracking-gate-shape)")
    boxes = [box for box in (m.bounding_box() for m in marks.all()) if box]
    box = min(boxes, key=lambda b: b["width"])
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    drawn = page.locator("#competition-map path:not(.leaflet-interactive)")
    expect(drawn).not_to_have_count(0)
    EventTracking.objects.filter(competition=ridden).update(audience=Audience.EDITORS)
    page.wait_for_timeout(5500)  # the process's copy of the marks, a few seconds old
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")  # the map asks again
    expect(page.locator(".leaflet-tooltip", has_text="77")).to_have_count(0)
    expect(drawn).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_a_passing_refusal_keeps_the_riders_and_the_open_track(page: Page, live_server, ridden):
    """A limit or a fault on one poll is no word that the reader may see the riders no more: what is drawn stays."""
    page.goto(f"{live_server.url}/en/calendar/{ridden.pk}/")
    expect(page.locator(".leaflet-tooltip", has_text="77")).to_be_visible()
    marks = page.locator("#competition-map path.leaflet-interactive:not(.tracking-gate-shape)")
    boxes = [box for box in (m.bounding_box() for m in marks.all()) if box]
    box = min(boxes, key=lambda b: b["width"])
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    drawn = page.locator("#competition-map path:not(.leaflet-interactive)")
    expect(drawn).not_to_have_count(0)
    refused = []

    def refuse(route):
        refused.append(route.request.url)
        route.fulfill(status=429)

    page.route("**/tracking/positions*", refuse)
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")  # the map asks again, and is refused
    page.wait_for_timeout(1000)
    expect(page.locator(".leaflet-tooltip", has_text="77")).to_be_visible()
    page.unroute("**/tracking/positions*")
    page.route("**/tracking/tracks/**", refuse)
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")  # the riders given, the open track refused
    page.wait_for_timeout(1000)
    assert any("/positions" in url for url in refused) and any("/tracks/" in url for url in refused)
    expect(drawn).not_to_have_count(0)
