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
def browser_context_args(browser_context_args):
    """Every reader here at noon of their own clock. Within twenty minutes of their midnight the riders' newest place
    falls on the next day, the slider stands there, and a moment a test slides it to is out of its reach (CI)."""
    # at noon in UTC they are at one o'clock: Firefox knows no zone named "Etc/GMT+0"
    east = (12 - datetime.datetime.now(datetime.UTC).hour) or 1
    return {**browser_context_args, "timezone_id": f"Etc/GMT{-east:+d}"}  # Etc/GMT's sign runs the other way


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


def _whole_map(page: Page) -> None:
    # the map brought whole into view before a mark's place is read: a press gives the map the focus, and WebKit brings
    # what is focused into view at once -- the mark gone from under the pointer before the button is up (CI, 2026-12-24)
    page.locator("#competition-map").scroll_into_view_if_needed()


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
    _whole_map(page)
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


def _slider_ready(page: Page):
    # the ways come by themselves once there are riders to show: no button opens the slider (the maintainer, 2026-12-20)
    expect(page.locator("#tracking-time-range")).to_be_enabled()
    expect(page.locator(".leaflet-tooltip", has_text="77")).to_have_count(1)


_SLIDE = (
    "(at) => { const r = document.getElementById('tracking-time-range');"
    " r.value = String(at); r.dispatchEvent(new Event('input')); return +r.value; }"
)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_on_a_phone_a_reader_moves_the_riders_back_in_time_and_back_to_now(page: Page, live_server, ridden, lang):
    """Issue #679, no button (the maintainer, 2026-12-20): at the slider's right end the map is live -- a call for help
    is said --; left of it the mark stands where the rider was at the moment picked; back at its right end, live."""
    entry = CompetitionRegistration.objects.get(competition=ridden).pk
    live_answer = {
        "riders": [{"registration": entry, "fields": {"bib": "77"}, "lat": 43.208, "lon": 76.9, "help": True}],
        "late_s": 0,
        "silent_after_s": 1800,
    }
    page.route("**/tracking/positions", lambda route: route.fulfill(json=live_answer))
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/{lang}/calendar/{ridden.pk}/")
    page.add_style_tag(content=NO_FADES)
    help_words = page.locator("#tracking-riders-note").get_attribute("data-help") or ""
    assert help_words
    # a mark drawn anew leaves its old words fading for Leaflet's 200 ms: counted, never read in that while
    tooltip = page.locator(".leaflet-tooltip")
    expect(page.locator(".leaflet-tooltip", has_text=help_words)).to_have_count(1)
    _slider_ready(page)
    live = _settled_mark(page)
    expect(page.locator("#tracking-time")).to_have_count(0)  # no button to open it
    # the moment goes on with the polls every minute of a race: no status a screen reader says each time (review)
    expect(page.locator("#tracking-time-panel").get_by_role("status")).to_have_count(0)
    slider = page.locator("#tracking-time-range")
    expect(page.locator("#tracking-time-said")).not_to_be_empty()
    # it stands at the riders' last moment, reached by whole minutes back from it: the live map
    assert page.evaluate(
        "(() => { const r = document.getElementById('tracking-time-range');"
        " return +r.value === +r.max && (r.max - r.min) % 60000 === 0; })()"
    )
    page.evaluate(
        "() => { const r = document.getElementById('tracking-time-range');"
        " r.value = String(+r.max - 60000); r.dispatchEvent(new Event('input')); }"
    )
    expect(tooltip).to_have_count(1)
    expect(tooltip).to_have_text("77")  # the moment picked: where the rider was, no live words
    earlier = _mark_box(page)
    assert earlier["y"] > live["y"] + 5, (earlier, live)  # a minute before, further south
    box = slider.bounding_box()
    assert box and round(box["height"], 1) >= 44, box
    assert page.evaluate("document.scrollingElement.scrollWidth <= document.scrollingElement.clientWidth")
    page.evaluate(
        "() => { const r = document.getElementById('tracking-time-range');"
        " r.value = r.max; r.dispatchEvent(new Event('input')); }"
    )
    expect(tooltip).to_have_count(1)
    expect(page.locator(".leaflet-tooltip", has_text=help_words)).to_have_count(1)  # live again
    back = _settled_mark(page)  # measured as the live mark was: a help mark's wide stroke and all
    assert abs(back["y"] - live["y"]) < 2, (back, live)


@pytest.mark.django_db(transaction=True)
def test_before_the_riders_set_off_the_slider_waits_and_nothing_shows_and_goes(
    page: Page, live_server, approved_competition
):
    """Pressed before the start, "By time" showed its slider for a second and took it away (the maintainer,
    2026-12-20): the slider stands from the first, disabled, and no ways are asked for while nobody rides."""
    EventTracking.objects.create(competition=approved_competition, enabled=True, audience=Audience.EVERYONE)
    asked = []

    def count(route):
        asked.append(route.request.url)
        route.continue_()

    page.route("**/tracking/history", count)
    page.goto(f"{live_server.url}/en/calendar/{approved_competition.pk}/")
    panel = page.locator("#tracking-time-panel")
    slider = page.locator("#tracking-time-range")
    expect(panel).to_be_visible()
    expect(slider).to_be_disabled()
    with override("en"):
        waiting = pgettext("the time slider", "nobody yet")
    expect(page.locator("#tracking-time-said")).to_have_text(waiting)  # what it waits for (review)
    page.wait_for_load_state("load")
    before = panel.bounding_box()
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")  # a poll at once
    page.wait_for_timeout(1500)
    expect(panel).to_be_visible()
    expect(slider).to_be_disabled()
    assert panel.bounding_box() == before
    assert not asked
    expect(page.locator("#tracking-time")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_the_slider_goes_on_with_the_live_places(page: Page, live_server, ridden):
    """The ways asked once, the places each poll brings go on their ends: the slider's right end with them, and a
    moment between the ways' last point and the newest place has the rider between them."""
    page.goto(f"{live_server.url}/en/calendar/{ridden.pk}/")
    page.add_style_tag(content=NO_FADES)
    _slider_ready(page)
    old = _settled_mark(page)
    entry = CompetitionRegistration.objects.get(competition=ridden).pk
    newest = int(timezone.now().timestamp() * 1000) + 60_000
    rider = {"registration": entry, "fields": {"bib": "77"}, "lat": 43.209, "lon": 76.9, "at": newest}
    page.route("**/tracking/positions", lambda route: route.fulfill(json={"riders": [rider], "late_s": 0}))
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")  # the poll, at once
    page.wait_for_function(f"+document.getElementById('tracking-time-range').max === {newest}")
    assert page.evaluate(
        "(() => { const r = document.getElementById('tracking-time-range'); return r.value === r.max; })()"
    )
    new = _settled_mark(page)
    assert new["y"] < old["y"] - 5, (new, old)  # live, on the newest place: further north
    assert page.evaluate(_SLIDE, newest - 60_000) == newest - 60_000
    between = _settled_mark(page)
    assert new["y"] + 3 < between["y"] < old["y"] - 3, (new, between, old)
    # looking back, a poll brings a newer place: the range stands still; back at its right end, the newest moment is
    # said at once, not a poll later (review)
    newer = newest + 120_000
    rider.update(lat=43.2095, at=newer, fields={"bib": "77", "team": "Z"})
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    # the poll taken -- waited for, never slept on: the rider's words, a team now among them, on the moment looked at
    expect(page.locator(".leaflet-tooltip", has_text="77 Z")).to_have_count(1)
    assert page.evaluate("+document.getElementById('tracking-time-range').max") == newest
    page.evaluate(
        "() => { const r = document.getElementById('tracking-time-range');"
        " r.value = r.max; r.dispatchEvent(new Event('input')); }"
    )
    assert page.evaluate("+document.getElementById('tracking-time-range').max") == newer
    said = page.evaluate(
        "(t) => new Intl.DateTimeFormat('en', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })"
        ".format(new Date(t))",
        newer,
    )
    expect(page.locator("#tracking-time-said")).to_have_text(said)


@pytest.mark.django_db(transaction=True)
def test_a_poll_moves_the_marks_it_has_and_makes_only_the_newcomers(page: Page, live_server, ridden):
    """Three hundred marks made anew at every poll and step of the slider held a phone for two thirds of a second (the
    maintainer, 2026-12-24): a rider's mark is one and the same while they are given, with their words and their call
    as they are now -- and whoever comes later, the gates too, is drawn under the marks already there."""
    a = CompetitionRegistration.objects.get(competition=ridden).pk
    first = {"registration": a, "fields": {"bib": "77"}, "lat": 43.208, "lon": 76.9}
    beside = {"registration": a + 1, "fields": {"bib": "88"}, "lat": 43.208, "lon": 76.9002}
    gone = {"registration": a + 2, "fields": {"bib": "99"}, "lat": 43.207, "lon": 76.9}
    riders = [first, gone]
    page.route("**/tracking/positions", lambda route: route.fulfill(json={"riders": list(riders), "late_s": 0}))
    page.route("**/tracking/history", lambda route: route.fulfill(json={"moments": False, "riders": []}))
    gates = []
    page.route(
        "**/tracking/gates", lambda route: gates.append(route)
    )  # the gates on their way till the riders are drawn
    page.goto(f"{live_server.url}/en/calendar/{ridden.pk}/")
    marks = page.locator("#competition-map path.leaflet-interactive[stroke-width]:not(.tracking-gate-shape)")
    expect(marks).to_have_count(2)
    page.evaluate("document.querySelectorAll('#competition-map path').forEach(p => { p.kept = p.getAttribute('d'); })")
    gates[0].continue_()
    expect(page.locator("#competition-map path.tracking-gate-shape")).to_have_count(1)
    first |= {"lat": 43.2085, "help": True, "fields": {"bib": "77", "team": "Z"}}
    riders[:] = [beside, first]
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")  # the poll, at once
    expect(page.locator(".leaflet-tooltip", has_text="88")).to_have_count(1)
    expect(page.locator(".leaflet-tooltip", has_text="77 Z")).to_have_count(1)
    expect(page.locator(".leaflet-tooltip")).to_have_count(2)
    expect(marks).to_have_count(2)
    kept = marks.evaluate_all(
        "ps => ps.map(p => [p.getAttribute('stroke-width'), !!p.kept, p.kept !== p.getAttribute('d')])"
    )
    assert sorted(kept) == [["3", False, True], ["5", True, True]], kept
    # the call answered: the mark small again, the same one
    first["help"] = False
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(page.locator("#competition-map path.leaflet-interactive[stroke-width='3']")).to_have_count(2)
    # over the finish line's own middle the tap is the rider's, not the gate's drawn after them
    first |= {"lat": 43.204, "lon": 76.9}
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    page.evaluate("window.competitionMap.setView([43.204, 76.9], 15, { animate: false })")
    _whole_map(page)
    box = page.locator("#competition-map").bounding_box()
    assert box
    with page.expect_request(lambda request: "/tracking/tracks/" in request.url) as asked:
        page.mouse.click(
            box["x"] + box["width"] / 2 + 15, box["y"] + box["height"] / 2
        )  # within the reach, off the mark
    assert asked.value.url.endswith(f"/tracks/{a}"), asked.value.url


@pytest.mark.django_db(transaction=True)
def test_a_gap_the_polls_left_is_filled_from_the_site(page: Page, live_server, ridden):
    """A phone locked ten minutes: the next live place lies past a gap the polls left. The ways are asked again, and a
    moment inside the gap has the rider where the site's way had them -- not standing where they were before it."""
    entry = CompetitionRegistration.objects.get(competition=ridden).pk
    t0 = int(timezone.now().timestamp() * 1000)
    asked = []

    def history(route):
        asked.append(route.request.url)
        line = [[43.206, 76.9, t0 - 120_000], [43.208, 76.9, t0 - 60_000]]
        if len(asked) > 1:
            line.append([43.2085, 76.9, t0 + 300_000])  # the way the phone sent once it had the network again
        rider = {"registration": entry, "fields": {"bib": "77"}, "line": line, "points": [], "breaks": []}
        route.fulfill(json={"moments": True, "riders": [rider]})

    place = {"registration": entry, "fields": {"bib": "77"}, "lat": 43.208, "lon": 76.9, "at": t0 - 60_000}
    page.route("**/tracking/history", history)
    page.route("**/tracking/positions", lambda route: route.fulfill(json={"riders": [place], "late_s": 0}))
    page.goto(f"{live_server.url}/en/calendar/{ridden.pk}/")
    page.add_style_tag(content=NO_FADES)
    _slider_ready(page)
    before_the_gap = _settled_mark(page)
    place.update(lat=43.209, at=t0 + 600_000)  # ten minutes on, the phone unlocked
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")  # the poll, at once
    page.wait_for_function(f"+document.getElementById('tracking-time-range').max === {t0 + 600_000}")
    for _ in range(50):
        if len(asked) > 1:
            break
        page.wait_for_timeout(100)
    assert len(asked) == 2, asked
    # the second answer taken when the rider stands inside the gap where it has them -- waited for, never slept on
    for _ in range(50):
        assert page.evaluate(_SLIDE, t0 + 300_000) == t0 + 300_000
        inside = _settled_mark(page)
        if inside["y"] < before_the_gap["y"] - 5:
            break
        page.wait_for_timeout(100)
    assert inside["y"] < before_the_gap["y"] - 5, (inside, before_the_gap)  # moved on, north, inside the gap


@pytest.mark.django_db(transaction=True)
def test_a_stretch_a_phone_is_still_sending_is_asked_for_until_it_has_come(page: Page, live_server, ridden):
    """(review) A phone back in the coverage tells its newest place first and sends the twenty minutes before it a piece
    at a time: the ways asked for at its first word lacked them, and the slider stood the rider still through them. The
    last minutes of the stretch, too short for a hole, are asked for as well."""
    entry = CompetitionRegistration.objects.get(competition=ridden).pk
    t0 = int(timezone.now().timestamp() * 1000)
    back = t0 + 1_200_000
    line = [[43.206, 76.9, t0 - 120_000], [43.208, 76.9, t0 - 60_000]]
    answer = {"registration": entry, "fields": {"bib": "77"}, "line": line, "points": [], "breaks": []}
    asked = []

    def history(route):
        asked.append(route.request.url)
        route.fulfill(json={"moments": True, "riders": [answer]})

    place = {"registration": entry, "fields": {"bib": "77"}, "lat": 43.208, "lon": 76.9, "at": t0 - 60_000}
    page.route("**/tracking/history", history)
    page.route("**/tracking/positions", lambda route: route.fulfill(json={"riders": [place], "late_s": 0}))
    page.clock.install()
    page.goto(f"{live_server.url}/en/calendar/{ridden.pk}/")
    page.add_style_tag(content=NO_FADES)
    _slider_ready(page)

    def poll():
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        page.wait_for_timeout(700)

    place.update(lat=43.212, at=back)
    answer["points"] = [[43.212, 76.9, back]]  # its first word: the place alone
    poll()
    assert len(asked) == 2, asked
    poll()
    assert len(asked) == 2, asked  # the site gives the same for a minute
    page.evaluate(_SLIDE, t0 + 600_000)
    before = _settled_mark(page)
    ridden_since = [[43.208 + i * 0.0002, 76.9, t0 + i * 60_000] for i in range(21)]
    answer["line"] = [*line, *ridden_since[:16]]  # four minutes of it still to come
    page.clock.fast_forward(61_000)
    poll()
    assert len(asked) == 3, asked
    answer["line"] = [*line, *ridden_since]
    page.clock.fast_forward(61_000)
    poll()
    assert len(asked) == 4, asked
    page.evaluate(_SLIDE, t0 + 600_000)
    inside = _settled_mark(page)
    assert inside["y"] < before["y"] - 5, (inside, before)  # on its way north, not standing before the stretch
    page.clock.fast_forward(61_000)
    poll()
    assert len(asked) == 4, asked  # all come: asked for no more, though the first word's place stays among the points


@pytest.mark.django_db(transaction=True)
def test_a_place_told_in_a_hole_the_line_has_gone_on_past_asks_for_nothing(page: Page, live_server, ridden):
    """(review) A phone that told its place in the gorge and died before it sent the way to it, its rider on with
    another: every page opened asked for all the riders' ways fifteen times over."""
    entry = CompetitionRegistration.objects.get(competition=ridden).pk
    t0 = int(timezone.now().timestamp() * 1000)
    line = [[43.206, 76.9, t0 - 3_600_000], [43.212, 76.9, t0 - 60_000]]
    told = [[43.209, 76.9, t0 - 1_800_000]]
    answer = {"registration": entry, "fields": {"bib": "77"}, "line": line, "points": told, "breaks": []}
    asked = []

    def history(route):
        asked.append(route.request.url)
        route.fulfill(json={"moments": True, "riders": [answer]})

    place = {"registration": entry, "fields": {"bib": "77"}, "lat": 43.212, "lon": 76.9, "at": t0 - 60_000}
    page.route("**/tracking/history", history)
    page.route("**/tracking/positions", lambda route: route.fulfill(json={"riders": [place], "late_s": 0}))
    page.clock.install()
    page.goto(f"{live_server.url}/en/calendar/{ridden.pk}/")
    _slider_ready(page)
    page.clock.fast_forward(61_000)
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_timeout(700)
    assert len(asked) == 1, asked


@pytest.mark.django_db(transaction=True)
def test_a_rider_come_since_asks_no_ways_again_and_one_come_back_does(page: Page, live_server, ridden):
    """Riders reach the start one by one: each asking every rider's whole way again, every open page asked the site
    for it at nearly every poll (review). A rider come since starts their way with their first place; one the site
    gave no more and gives again has their way while away asked for."""
    a = CompetitionRegistration.objects.get(competition=ridden).pk
    t0 = int(timezone.now().timestamp() * 1000)
    asked = []

    def history(route):
        asked.append(route.request.url)
        line = [[43.206, 76.9, t0 - 120_000], [43.208, 76.9, t0 - 60_000]]
        route.fulfill(
            json={
                "moments": True,
                "riders": [{"registration": a, "fields": {"bib": "77"}, "line": line, "points": [], "breaks": []}],
            }
        )

    first = {"registration": a, "fields": {"bib": "77"}, "lat": 43.208, "lon": 76.9, "at": t0 - 60_000}
    second = {"registration": a + 1000, "fields": {"bib": "88"}, "lat": 43.207, "lon": 76.9, "at": t0}
    riders = [first]
    page.route("**/tracking/history", history)
    page.route("**/tracking/positions", lambda route: route.fulfill(json={"riders": list(riders), "late_s": 0}))
    page.goto(f"{live_server.url}/en/calendar/{ridden.pk}/")
    _slider_ready(page)
    assert len(asked) == 1

    def poll_with(given):
        riders[:] = given
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        page.wait_for_timeout(700)

    poll_with([first, second])  # a rider come since
    expect(page.locator(".leaflet-tooltip", has_text="88")).to_have_count(1)
    assert len(asked) == 1, asked
    poll_with([first])  # the site gives them no more
    poll_with([first, second])  # and gives them again
    for _ in range(50):
        if len(asked) > 1:
            break
        page.wait_for_timeout(100)
    assert len(asked) == 2, asked


@pytest.mark.django_db(transaction=True)
def test_a_rider_back_while_the_ways_are_on_their_way_has_them_asked_again(page: Page, live_server, ridden):
    """A rider come back while an ask was on its way kept their newest place alone: the older answer cleared the word
    that their way was wanted (review). It is asked for again; a hole the site's ways leave is not, over and over."""
    a = CompetitionRegistration.objects.get(competition=ridden).pk
    b = a + 1000
    t0 = int(timezone.now().timestamp() * 1000)
    asked = []
    held = []
    holding: list[bool] = []

    def ways():
        line = [[43.206, 76.9, t0 - 120_000], [43.208, 76.9, t0 - 60_000]]
        return {
            "moments": True,
            "riders": [{"registration": a, "fields": {"bib": "77"}, "line": line, "points": [], "breaks": []}],
        }

    def history(route):
        asked.append(route.request.url)
        if holding:
            held.append(route)
        else:
            route.fulfill(json=ways())

    first = {"registration": a, "fields": {"bib": "77"}, "lat": 43.208, "lon": 76.9, "at": t0 - 60_000}
    second = {"registration": b, "fields": {"bib": "88"}, "lat": 43.207, "lon": 76.9, "at": t0}
    riders = [first]
    page.route("**/tracking/history", history)
    page.route("**/tracking/positions", lambda route: route.fulfill(json={"riders": list(riders), "late_s": 0}))
    page.goto(f"{live_server.url}/en/calendar/{ridden.pk}/")
    _slider_ready(page)

    def poll_with(given):
        riders[:] = given
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        page.wait_for_timeout(700)

    def asks(n):
        for _ in range(50):
            if len(asked) >= n:
                break
            page.wait_for_timeout(100)
        return len(asked)

    poll_with([first, second])  # come since
    poll_with([first])  # the site gives them no more
    holding.append(True)
    later = dict(first, lat=43.209, at=t0 + 600_000)  # a gap the polls left: the ways asked, the answer held
    poll_with([later])
    assert asks(2) == 2, asked
    poll_with([later, second])  # come back while the ask is on its way
    holding.clear()
    held[0].fulfill(json=ways())  # the older answer, without them -- and with the gap the site cannot fill
    page.wait_for_timeout(500)
    poll_with([later, second])
    assert asks(3) == 3, asked
    poll_with([later, second])
    poll_with([later, second])
    assert len(asked) == 3, asked  # the hole left in the ways just given asks nothing more


@pytest.mark.django_db(transaction=True)
def test_a_rider_the_site_gives_no_more_leaves_the_slider_too(page: Page, live_server, ridden):
    """Hidden or rejected while the reader looks back, a rider left the live marks alone and stayed on it (review)."""
    page.goto(f"{live_server.url}/en/calendar/{ridden.pk}/")
    page.add_style_tag(content=NO_FADES)
    expect(page.locator(".leaflet-tooltip", has_text="77")).to_be_visible()
    _slider_ready(page)
    page.evaluate(
        "() => { const r = document.getElementById('tracking-time-range');"
        " r.value = String(+r.max - 60000); r.dispatchEvent(new Event('input')); }"
    )  # looking back
    page.route("**/tracking/positions", lambda route: route.fulfill(json={"riders": [], "late_s": 0}))
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")  # the poll, at once
    expect(page.locator(".leaflet-tooltip", has_text="77")).to_have_count(0)
    expect(page.locator("#tracking-time-range")).to_be_disabled()  # nobody left on it: it waits again
    with override("en"):
        waiting = pgettext("the time slider", "nobody yet")
    expect(page.locator("#tracking-time-said")).to_have_text(waiting)


@pytest.mark.django_db(transaction=True)
def test_the_slider_never_slides_a_rider_across_a_hole_in_the_coverage(page: Page, live_server, ridden):
    """An hour with no network: the rider stands at their last place before it, never on the straight line (review)."""
    start = int(timezone.now().timestamp() * 1000) - 3_600_000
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
    _slider_ready(page)
    assert page.evaluate(_SLIDE, start + 60_000) == start + 60_000  # a clamped slide would measure nothing (review)
    before_the_hole = _settled_mark(page)
    assert page.evaluate(_SLIDE, start + 1_860_000) == start + 1_860_000  # half an hour into the hole
    assert abs(_settled_mark(page)["y"] - before_the_hole["y"]) < 1


# the widest of the day's choice's days, measured as the choice draws them (not as the page around it spaces its
# letters), against the room its frame leaves them: a day cut off reads as another
_DAY_FITS = (
    "() => { const s = document.getElementById('tracking-time-day'); const cs = getComputedStyle(s);"
    " const span = document.createElement('span'); span.style.font = cs.font; span.style.whiteSpace = 'nowrap';"
    " span.style.letterSpacing = cs.letterSpacing; span.style.textTransform = cs.textTransform;"
    " span.style.position = 'absolute'; span.style.visibility = 'hidden'; document.body.appendChild(span);"
    " let widest = 0; for (const o of s.options) { span.textContent = o.text;"
    " widest = Math.max(widest, span.getBoundingClientRect().width); } span.remove();"
    " return [widest, s.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)]; }"
)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("width", "lang"), [(320, "en"), (360, "en"), (360, "ru")])
def test_the_days_choice_comes_moving_nothing(page: Page, live_server, ridden, width, lang):
    """The day's choice came with ways of two days a second after the page and pushed the slider and the page down
    (review): beside the moment's words, in a row as tall as it, it comes moving nothing -- a one-day event's too,
    whose ways cross a midnight of the reader's clock."""
    now = int(timezone.now().timestamp() * 1000)
    entry = CompetitionRegistration.objects.get(competition=ridden).pk
    way = {
        "line": [[43.20, 76.9, now - 86_400_000], [43.201, 76.9, now - 86_340_000], [43.208, 76.9, now]],
        "points": [],
        "breaks": [],
    }
    held = []

    def hold(route):  # the ways kept back: the page as it is before they come
        held.append(route)

    page.route("**/tracking/history", hold)
    page.set_viewport_size({"width": width, "height": 800})
    page.goto(f"{live_server.url}/{lang}/calendar/{ridden.pk}/")
    day = page.locator("#tracking-time-day")
    slider = page.locator("#tracking-time-range")
    for _ in range(100):
        if held:
            break
        page.wait_for_timeout(100)
    assert held, "the ways were never asked for"
    expect(day).to_be_hidden()
    before = slider.bounding_box()
    held[0].fulfill(json={"moments": True, "riders": [{"registration": entry, "fields": {"bib": "77"}, **way}]})
    expect(slider).to_be_enabled()
    expect(day).to_be_visible()
    assert slider.bounding_box() == before
    assert page.evaluate("document.scrollingElement.scrollWidth <= document.scrollingElement.clientWidth")
    widest, room = page.evaluate(_DAY_FITS)
    assert widest <= room + 0.5, (widest, room)  # each day whole in its frame (review)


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
    _slider_ready(page)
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
    expect(page.locator("#tracking-time-said")).not_to_be_empty()  # the time slider's words too (issue #679)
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
    _whole_map(page)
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
    _whole_map(page)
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
    _whole_map(page)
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
