"""Record labels render independently of WebGL and external trainer sensors."""

import datetime
import json
import math
import re
from typing import Literal

import pytest
from playwright.sync_api import Frame, Locator, Page, ViewportSize, expect
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from accounts.models import User
from api.endpoints.virtual_ride import PresenceIn
from calendar_app.models import Discipline, DisciplineCategory, EventType
from locations.models import Location
from tests import trainer_page
from tests.e2e import contrast
from tests.e2e.conftest import inject_session
from tests.e2e.test_interface_rules import _REACH
from trainer import protocol
from trainer.models import GroupRide


def _language_block(source: str) -> str:
    """The page's words and t(), to run the renderers below in the page's own words (Russian here)."""
    start = source.index("const TEXT_RU = ")
    return source[start : source.index("const fmt1 = ", start)]


@pytest.mark.parametrize("demo", [False, True])
def test_a_route_record_keeps_its_date_and_demo_label(page: Page, demo: bool):
    source = _trainer_source()
    function = re.search(r"function renderRecords\(\) \{.*?^\}", source, re.DOTALL | re.MULTILINE)
    assert function is not None
    # Exercise the shipped DOM renderer without depending on a GPU, CDN or Bluetooth.
    page.set_content(
        '<div id="recSync"></div><div id="recTotals"></div><div id="recPeaks"></div>'
        '<div id="recRoutes"></div><div id="recHist"></div><button id="btnRecReset"></button>'
    )
    page.evaluate(
        """({words, render, demo}) => {
            const $ = s => document.querySelector(s);
            const ROUTES = [{id: 'center', name: 'Center'}], PEAKS = [];
            const fmtDate = () => 'DATE', fmtTime = String, fmt1 = String, routeName = String;
            const Site = {guestWords: words => words}, Guest = {here: () => false};
            const Records = {synced: false, data: {
                routes: {center: {time: 120, date: 1, attempts: 2, demo}},
                peaks: {}, totals: {rides: 2, dist: 4, gain: 1, time: 240}, history: []
            }};
            eval(words + render + '; renderRecords();');
        }""",
        {"words": _language_block(source), "render": function.group(), "demo": demo},
    )
    label = "DATE" + (", \u0434\u0435\u043c\u043e" if demo else "") + ", \u043f\u043e\u043f\u044b\u0442\u043e\u043a: 2"
    expect(page.locator("#recRoutes small")).to_have_text(label)


def _cut(source: str, pattern: str) -> str:
    found = re.search(pattern, source, re.DOTALL | re.MULTILINE)
    assert found is not None, pattern
    return found.group()


def _trainer_source() -> str:
    return trainer_page.source()


def test_riding_again_after_a_group_race_rides_alone(page: Page):
    handler = re.search(r"^\$\('#btnAgain'\)\.onclick = .*$", _trainer_source(), re.MULTILINE)
    assert handler is not None
    page.set_content('<div id="resM"></div><button id="btnAgain"></button>')
    page.evaluate(
        """handler => {
            const $ = s => document.querySelector(s);
            let groupRide = {gid: 7, startAt: 0};
            const startRace = () => { window.rodeIn = groupRide; };
            eval(handler);
        }""",
        handler.group(),
    )
    page.click("#btnAgain")
    # The race is over: riding again must not report a second finish into it.
    assert page.evaluate("window.rodeIn") is None


def test_a_group_race_card_keeps_its_button_while_the_lobby_ticks(page: Page):
    source = _trainer_source()
    function = re.search(r"^function renderMP\(\) \{.*?^\}", source, re.DOTALL | re.MULTILINE)
    assert function is not None
    page.set_content(
        '<p id="mpStatus"></p><div id="mpOnline"></div><div id="mpGroups"></div>'
        '<select id="mpDelay"><option value="60"></option></select><button id="mpCreate"></button>'
        '<button id="mpEvent"></button>'
    )
    page.evaluate(
        """({words, render}) => {
            const $ = s => document.querySelector(s);
            const host = {user_id: 1, name: 'Anna'};
            window.MP = {status: 'on', online: [], groups: [
                {id: 7, route: 'center', route_name: 'Center', host, members: [host], is_host: false, is_member: false}
            ]};
            const Records = {me: {user_id: 2}}, mpStartLocal = () => Date.now() + 60000, LINKED = null;
            const fmtTime = String, routeName = String, routeTitle = g => g.route_name, hexs = String, mpColor = String;
            const groupWind = () => null; // a race in still air
            const mpKind = () => 'race', mpPlanForOn = () => false; // the page set to race, no workout for all
            const mpNoSite = () => false; // the site answers
            const mpClash = () => false, MP_HOUR = 3600e3, LOCALE = 'en-GB'; // starting within the hour
            const mpRegistered = () => false; // no event holds these races
            const mpStartOf = g => mpStartLocal(g); // nobody's own start apart from the race's
            const mpMyGroup = () => null, renderStartSum = () => {}, inPlace = draw => draw();
            const mpAction = path => { window.asked = path; };
            eval(words + render);
            window.renderMP = renderMP;
            renderMP();
        }""",
        {"words": _language_block(source), "render": function.group()},
    )
    button = page.locator("#mpGroups button.act").element_handle()
    page.evaluate("renderMP()")  # the lobby's countdown redraws every second
    # A tap that lands between two redraws reaches the same button.
    assert button.evaluate("b => b.isConnected")
    button.click()
    assert page.evaluate("window.asked") == "/groups/7/join"
    page.evaluate("MP.groups = []; renderMP()")
    expect(page.locator("#mpGroups > *")).to_have_count(0)


def test_a_race_far_ahead_names_its_day_and_wind_and_one_too_near_a_member_s_own_cannot_be_joined(page: Page):
    source = _trainer_source()
    pieces = [
        _cut(source, pattern)
        for pattern in (
            r"^const MP_HOUR = .*?;$",
            r"^const fmtCountdown = .*?;$",
            r"^const mpClash = .*?;$",
            r"^const groupWind = .*?;$",
            r"^const WIND_STEP_DEG = .*?;",
            r"^const mpRegistered = .*?;$",
            r"^const mpStartOf = .*?;$",
            r"^const windFrom = .*?;$",
            r"^function renderMP\(\) \{.*?^\}",
        )
    ]
    page.set_content(
        '<p id="mpStatus"></p><div id="mpOnline"></div><div id="mpGroups"></div>'
        '<select id="mpDelay"><option value="60"></option></select><button id="mpCreate"></button>'
        '<button id="mpEvent"></button><select id="windFrom"><option value="270"></option></select>'
    )
    page.evaluate(
        """({words, code}) => {
            const $ = s => document.querySelector(s);
            const host = {user_id: 1, name: 'Anna'}, me = {user_id: 2, name: 'Me'}, day = 864e5, hour = 3600e3;
            const at = ms => new Date(Date.now() + ms).toISOString();
            // mine in two days; one an hour and a half after it; one half an hour after it, in a west wind
            window.MP = {status: 'on', online: [], offset: 0, groups: [
                {id: 1, route: 'center', route_name: 'Center', host: me, members: [me], is_host: true, is_member: true,
                 start_at: at(2 * day)},
                {id: 2, route: 'center', route_name: 'Center', host, members: [host], is_host: false, is_member: false,
                 start_at: at(2 * day + 1.5 * hour)},
                {id: 3, route: 'center', route_name: 'Center', host, members: [host], is_host: false, is_member: false,
                 start_at: at(2 * day + .5 * hour), wind_ms: 6, wind_from_deg: 270}
            ]};
            const Records = {me: {user_id: 2}}, mpStartLocal = g => Date.parse(g.start_at), LINKED = null;
            const mpKind = () => 'race', mpPlanForOn = () => false; // the page set to race, no workout for all
            const mpNoSite = () => false; // the site answers
            const fmtTime = String, routeName = String, routeTitle = g => g.route_name, hexs = String, mpColor = String;
            const mpMyGroup = () => null, renderStartSum = () => {}, inPlace = draw => draw(), mpAction = () => {};
            eval(words + code + ';window.fmtCountdown = fmtCountdown;'); // a const in eval stays in it
            window.t = t;
            renderMP();
        }""",
        {"words": _language_block(source), "code": "\n".join(pieces)},
    )
    cards = page.locator("#mpGroups > div")
    expect(cards.nth(0).locator("small")).to_contain_text(page.evaluate("t('mp.startsOn', { when: '' })").strip())
    # the member's own counts down to its start, in days, hours, minutes and seconds; a race they are not in does not
    expect(cards.nth(0).locator(".mp-countdown")).to_contain_text(page.evaluate("t('mp.countdown', { t: '' })").strip())
    expect(cards.nth(0).locator(".mp-countdown")).to_contain_text(re.compile("^\\D*[12] "))
    expect(cards.nth(1).locator(".mp-countdown")).to_be_hidden()
    told = page.evaluate(
        """() => {
            const u = (k, v) => t(k, v);
            return [
                [fmtCountdown(3725),
                 [u('cd.hours', { h: 1 }), u('cd.minutes', { m: '02' }), u('cd.seconds', { s: '05' })]],
                [fmtCountdown(59), [u('cd.seconds', { s: 59 })]],
                [fmtCountdown(90061), [u('cd.days', { d: 1 }), u('cd.hours', { h: 1 }), u('cd.minutes', { m: '01' }),
                                       u('cd.seconds', { s: '01' })]],
            ];
        }"""
    )
    assert all(said == " ".join(parts) for said, parts in told), told
    expect(cards.nth(2).locator("small")).to_contain_text(page.evaluate("t('mp.wind', { ms: 6, from: t('wind.w') })"))
    # a race an hour and a half from the member's own may be joined; one half an hour from it may not
    expect(cards.nth(1).locator("button.act")).to_be_enabled()
    expect(cards.nth(2).locator("button.act")).to_be_disabled()


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
def test_the_profile_link_to_the_ride_is_big_enough_to_tap(page: Page, live_server):
    member = User.objects.create_user(
        username="e2e_vr", email="e2e_vr@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )
    inject_session(page, live_server, member)
    page.set_viewport_size({"width": 360, "height": 740})
    page.goto(f"{live_server.url}/kk/accounts/profile/")
    link = page.locator("#virtual-rides .virtual-ride-go")  # the section's first line, out of its folding header
    link.scroll_into_view_if_needed()  # a tap is measured where it can land: on screen
    wide, high = link.evaluate(_REACH)
    assert wide >= 44 and high >= 44, (wide, high)


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
def test_all_rides_open_from_the_cabinet_a_page_at_a_time_on_a_phone(page: Page, live_server):
    from django.utils import timezone

    from trainer.models import VirtualRide

    member = User.objects.create_user(
        username="e2e_vr_all", email="e2e_vr_all@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )
    now = timezone.now()
    VirtualRide.objects.bulk_create(
        VirtualRide(
            user=member,
            route="center",
            route_name=f"Loop {n}",
            duration_s=1500,
            distance_m=10600,
            finished_at=now - datetime.timedelta(days=n),
        )
        for n in range(45)
    )
    inject_session(page, live_server, member)
    page.set_viewport_size({"width": 360, "height": 740})
    page.goto(f"{live_server.url}/kk/accounts/profile/")
    link = page.locator("#virtual-rides .virtual-ride-all")  # under the card's latest five
    link.scroll_into_view_if_needed()
    wide, high = link.evaluate(_REACH)
    assert wide >= 44 and high >= 44, (wide, high)
    link.click()
    expect(page).to_have_url(re.compile(r"/kk/accounts/profile/virtual-rides/$"))
    rows = page.locator("main li", has_text=re.compile(r"Loop \d+,"))
    expect(rows).to_have_count(20)
    expect(rows.first).to_contain_text("Loop 0,")  # the newest first
    page.wait_for_load_state()  # measured with the page's styles, not before they arrive
    # nothing runs off a phone sideways: the page's own width, not the window's, which a phone may zoom out to
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    page.locator('a[rel="next"]').click()
    expect(page).to_have_url(re.compile(r"\?page=2$"))
    page.locator('a[rel="next"]').click()
    expect(page).to_have_url(re.compile(r"\?page=3$"))
    expect(rows).to_have_count(5)
    expect(rows.last).to_contain_text("Loop 44,")
    # on a desktop the page keeps the cabinet's column: a ride's row no wider than the card it was opened from
    page.set_viewport_size({"width": 1280, "height": 900})
    page.wait_for_load_state()  # measured with the page's styles, not before they arrive
    row_width = rows.first.evaluate("el => el.getBoundingClientRect().width")
    page.goto(f"{live_server.url}/kk/accounts/profile/")
    card_width = page.locator("#virtual-rides").evaluate("el => el.getBoundingClientRect().width")
    assert row_width <= card_width, (row_width, card_width)


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
def test_a_ride_s_file_is_downloaded_from_its_row_which_keeps_inside_a_phone(
    page: Page, live_server, settings, tmp_path
):
    """(the maintainer, 2026-12-14) beside the links to the services, a link to the ride's file itself."""
    from trainer import tracks
    from trainer.models import IntervalsUpload, StravaUpload, VirtualRide

    settings.RIDE_TRACKS_DIR = str(tmp_path)
    member = User.objects.create_user(
        username="e2e_vr_file", email="e2e_vr_file@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )
    ride = VirtualRide.objects.create(
        user=member, route="center", route_name="Loop", kind="free", duration_s=1500, distance_m=10600
    )
    tracks.keep(ride, [[i, 43.24 + i * 1e-4, 76.92, 832.0, i * 8.0, 8.0, 200, 88, 140] for i in range(1, 4)], [])
    # the widest row: on both services, with its file
    StravaUpload.objects.create(ride=ride, status=StravaUpload.Status.DONE, activity_id="77")
    IntervalsUpload.objects.create(ride=ride, status=IntervalsUpload.Status.DONE, activity_id="i77")
    inject_session(page, live_server, member)
    page.set_viewport_size({"width": 360, "height": 740})
    page.goto(f"{live_server.url}/kk/accounts/profile/virtual-rides/")
    page.wait_for_load_state()  # measured with the page's styles, not before they arrive
    link = page.locator(f'main li a[href$="/rides/{ride.pk}/file"]')
    expect(link).to_be_visible()
    row = page.locator("main li", has=page.locator(f'a[href$="/rides/{ride.pk}/file"]'))
    expect(row.locator("a")).to_have_count(3)  # Strava, intervals.icu, the file
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    # and every link of the row inside the row: none cut off at its edge
    inside = row.evaluate(
        """row => { const box = row.getBoundingClientRect();
                    return [...row.querySelectorAll('a')].every(a => {
                        const r = a.getBoundingClientRect();
                        return r.left >= box.left - 1 && r.right <= box.right + 1; }); }"""
    )
    assert inside
    with page.expect_download() as got:
        link.click()
    assert got.value.suggested_filename == f"virtual-ride-{ride.pk}.fit"


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
def test_the_page_of_all_rides_finds_a_route_and_shows_demo_rides_on_a_tap(page: Page, live_server):
    from trainer import records
    from trainer.models import VirtualRide

    member = User.objects.create_user(
        username="e2e_vr_find", email="e2e_vr_find@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )
    names = records.route_names()
    medeu = names["medeu"][0]  # saved from a Russian page: its name in Cyrillic
    VirtualRide.objects.create(user=member, route="medeu", route_name=medeu, duration_s=1500, distance_m=10600)
    VirtualRide.objects.create(
        user=member,
        route="oldtown",
        route_name=names["oldtown"][0],
        duration_s=1500,
        distance_m=10600,
        power_source=VirtualRide.PowerSource.DEMO,
    )
    inject_session(page, live_server, member)
    page.set_viewport_size({"width": 360, "height": 740})
    page.goto(f"{live_server.url}/kk/accounts/profile/virtual-rides/")
    page.wait_for_load_state()
    rows = page.locator("main li.border-bottom")
    expect(rows).to_have_count(1)  # the demo ride is not shown until asked for
    route, search, box = (
        page.locator(s) for s in ("#virtual-rides-route", ".virtual-rides-filters .btn", ".virtual-rides-demo")
    )
    for control in (route, search, box):
        wide, high = control.evaluate(_REACH)
        assert wide >= 44 and high >= 44, (wide, high)
    box.click()  # ticking the box sends the form
    expect(page).to_have_url(re.compile(r"demo=1"))
    expect(rows).to_have_count(2)
    expect(box.locator("input")).to_be_focused()  # where the reader was, not the top of the page
    # back where the box was not ticked, it is not ticked: the browser's memory of the tick does not stay over the list
    page.go_back()
    expect(page).not_to_have_url(re.compile(r"demo=1"))
    expect(rows).to_have_count(1)
    expect(box.locator("input")).not_to_be_checked()
    box.click()
    expect(page).to_have_url(re.compile(r"demo=1"))
    expect(rows).to_have_count(2)
    route.fill("med")
    # typed on a page just opened, before its last pictures came: kept when they do (a skin's fonts came late, CI)
    page.evaluate("() => window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: false }))")
    expect(route).to_have_value("med")
    route.press("Enter")
    expect(page).to_have_url(re.compile(r"q=med&demo=1"))  # the tick goes on with the search
    # reloaded, a word typed before the pictures came stays too
    page.reload()
    route.fill("old")
    page.evaluate("() => window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: false }))")
    expect(route).to_have_value("old")
    route.fill("med")
    expect(box.locator("input")).to_be_checked()
    expect(rows).to_have_count(1)
    expect(rows.first).to_contain_text(medeu)


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["kk", "en"])
def test_the_trainer_speaks_the_language_of_the_page(page: Page, live_server, lang: str):
    page.goto(f"{live_server.url}/{lang}/virtual-ride/")
    frame = page.frame_locator("iframe.virtual-ride-frame")
    expect(frame.locator("html")).to_have_attribute("lang", lang)
    words = frame.locator("html").evaluate("() => [TEXT[LANG].start, TEXT.ru.start, TEXT[LANG]['sec.route']]")
    assert words[0] != words[1]
    expect(frame.locator("#btnStart")).to_have_text(words[0])
    expect(frame.locator("#hRoute")).to_contain_text(words[2])


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
def test_the_wait_before_a_ride_names_the_route_being_built(page: Page, live_server):
    """Whatever map it lies on: a kids' map's ride waited under "Building Almaty", as every other did."""
    page.goto(f"{live_server.url}/en/virtual-ride/")
    frame = page.frame_locator("iframe.virtual-ride-frame").locator("html")
    expect(frame).to_have_attribute("lang", "en")
    said = frame.evaluate(
        """() => ROUTES.filter(r => r.biomes).slice(0, 1).concat(ROUTES[0]).map(r => {
            routeSel = r.id; showLoading(true);
            const line = document.querySelector('#loading').textContent; showLoading(false);
            return [r.name, line];
        })"""
    )
    assert len(said) == 2, said
    for name, line in said:
        assert name in line and "Almaty" not in line.replace(name, ""), said


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
def test_a_link_to_a_group_race_reaches_the_framed_trainer(page: Page, live_server):
    page.goto(f"{live_server.url}/en/virtual-ride/?group=5")
    frame = page.frame_locator("iframe.virtual-ride-frame").locator("html")
    expect(frame).to_have_attribute("lang", "en")
    linked, link, back = frame.evaluate(
        "() => [LINKED, groupLink(5), decodeURIComponent(Site.loginHref().split('next=')[1])]"
    )
    # the race the link named, a link to share that opens the site's page, and a sign-in that returns to it
    assert (linked, link, back) == (5, f"{live_server.url}/en/virtual-ride/?group=5", "/en/virtual-ride/?group=5")


@pytest.mark.django_db(transaction=True)
def test_every_route_runs_on_without_turning_back_or_knotting(page: Page, live_server):
    # a route's points come from a map's streets: a spur ridden out and back, or two points on top of each other,
    # would make the rider turn round or twitch where the street goes straight on -- but where a route turns back on
    # its road (its points carry the rider's share of their lane there), from edge to edge
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildTrack === 'function'")
    faults = page.evaluate(
        """() => ROUTES.flatMap(r => {
          const T = buildTrack(r), O = mapOf(r).origin, out = [];
          if ([...T.X, ...T.Y, ...T.Z].some(v => !Number.isFinite(v))) out.push(r.id + ': not a number');
          for (let i = 2; i < T.N; i++) {
            const a = Math.atan2(T.Z[i - 1] - T.Z[i - 2], T.X[i - 1] - T.X[i - 2]);
            const b = Math.atan2(T.Z[i] - T.Z[i - 1], T.X[i] - T.X[i - 1]);
            const turn = Math.abs(((b - a + 3 * Math.PI) % (2 * Math.PI)) - Math.PI) * 180 / Math.PI;
            if (T.share && T.share[i - 1] < .99) continue;
            if (turn > 60) {
              out.push(r.id + ': turns ' + Math.round(turn) + ' degrees at ' + Math.round(T.D[i]) + ' m');
              break;
            }
          }
          for (let i = 1; i < r.pts.length; i++) {
            const p = proj(r.pts[i - 1][0], r.pts[i - 1][1], O), q = proj(r.pts[i][0], r.pts[i][1], O);
            if (Math.hypot(q.x - p.x, q.z - p.z) < 0.3) { // a tight turn has points .34 m apart
              out.push(r.id + ': points ' + i + ' on top of each other');
              break;
            }
          }
          return out;
        })"""
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_every_object_file_loads_and_adds_its_object(page: Page, live_server):
    # two object files naming a constant alike at their top (DAM_STEP) stopped the second from loading: Medeu's dam
    # left the map, and no test saw it -- every file loads and adds the object it is named after
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof OBJECTS !== 'undefined' && typeof buildWorld === 'function'")
    files = sorted(path.stem for path in (trainer_page.PAGE.parent / "virtual-ride" / "objects").glob("*.js"))
    assert sorted(page.evaluate("Object.keys(OBJECTS)")) == files
    assert not [e for e in errors if "SyntaxError" in e or "already been declared" in e], errors


@pytest.mark.django_db(transaction=True)
def test_every_route_s_grade_rises_and_falls_without_steps(page: Page, live_server):
    # a route's points lie 4 m apart all along it, and its grade changes by under a point and a half in 10 m: spaced
    # by its map's points, from centimetres to twenty metres apart, it jumped by up to ten points in a few metres
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildTrack === 'function'")
    faults = page.evaluate(
        """() => ROUTES.flatMap(r => {
          const T = buildTrack(r), out = [], g = [];
          for (let i = 1; i < T.N; i++) {
            const step = T.D[i] - T.D[i - 1];
            if (step < 3.4 || step > 4.6) {
              out.push(r.id + ': points ' + step.toFixed(2) + ' m apart at ' + Math.round(T.D[i]) + ' m');
              break;
            }
          }
          for (let s = 0; s <= T.L; s += 2) g.push(gradeAt(T, s) * 100);
          for (let i = 5; i < g.length; i++) {
            const jump = Math.abs(g[i] - g[i - 5]);
            if (jump > 1.5) {
              out.push(r.id + ': grade jumps ' + jump.toFixed(1) + ' points at ' + i * 2 + ' m');
              break;
            }
          }
          return out;
        })"""
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_rider_turns_through_every_corner_smoothly(page: Page, live_server):
    # a rider keeping the right lane turns by at most 12 degrees in half a metre, and their turning grows and eases by
    # at most 5 degrees from one half metre to the next: drawn along straight lines between the route's points, their
    # lane jumped back at each point of a corner and the rider swung round in four or five jerks. A turn back on the
    # road -- the route reversing within 8 m either side -- turns as tight as its road is wide (the Cosmostation's 7 m,
    # 13.5 degrees on the track's 4 m samples): there only its turning's growth is held
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildCourse === 'function'")
    faults = page.evaluate(
        """() => ROUTES.flatMap(r => {
          world = buildCourse(r); // riderPos rides the course being ridden
          const T = world.T, R = { lane: keepLane(r.width) }, way = [], out = [], a = {}, b = {};
          const turningBack = s => {
            sampleAt(T, s - 8, a); sampleAt(T, s + 8, b);
            return a.tx * b.tx + a.tz * b.tz < -.87;
          };
          for (let s = 0; s < T.L - 1; s += .5) { R.s = s; way.push(riderHeading(R)); }
          let turning = 0;
          for (let i = 1; i < way.length; i++) {
            const turn = Math.abs(((way[i] - way[i - 1] + 3 * Math.PI) % (2 * Math.PI)) - Math.PI) * 180 / Math.PI;
            if ((turn > 12 && !turningBack(i / 2)) || Math.abs(turn - turning) > 5) {
              out.push(r.id + ': turns ' + turn.toFixed(1) + ' degrees in half a metre at ' + i / 2 + ' m');
              break;
            }
            turning = turn;
          }
          return out;
        })"""
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_a_road_ridden_again_lies_where_its_first_pass_drew_it(page: Page, live_server):
    # the asphalt is the first pass's: the Industrial Zone's lap left its avenue downhill the second time round, its
    # heights evened out over the corner, and the rider rode up to 1.2 m under the road (2026-12-27)
    _trainer_in_its_menu(page, live_server)
    off = page.evaluate(
        """() => ROUTES.flatMap(r => {
          const { T } = buildCourse(r), again = [...T.again.keys()].filter(i => T.again[i]);
          const [most, i] = again.map(i => [Math.abs(T.Y[i] - T.Y[T.first[i]]), i])
            .reduce((a, b) => (b[0] > a[0] ? b : a), [0, 0]);
          return most > .3 ? [r.id + ': ' + most.toFixed(2) + ' m apart at ' + Math.round(T.D[i])] : [];
        })"""
    )
    assert not off, off


@pytest.mark.django_db(transaction=True)
def test_a_route_out_and_back_turns_round_at_its_start_and_is_ridden_lap_after_lap(page: Page, live_server):
    """Kyrbaltabay-Tuganbay, out and back, turns round at its start as at Tuganbay and is ridden lap after lap."""
    _trainer_in_its_menu(page, live_server)
    turned = page.evaluate(
        """() => { const T = buildCourse(ROUTES.find(r => r.id === 'kyrbaltabay-tuganbay')).T, a = {}, b = {};
            sampleAt(T, T.L - 120, a); sampleAt(T, 60, b);
            return Math.round(Math.acos(a.tx * b.tx + a.tz * b.tz) * 180 / Math.PI); }"""
    )
    # back into its start one way, out of it the other
    assert turned > 170, turned
    finished = page.evaluate(
        """() => ['kyrbaltabay-tuganbay', 'granfondo'].map(id => {
            const c = buildCourse(ROUTES.find(r => r.id === id)), T = c.T, line = {}, at = {};
            sampleAt(T, c.S0, line); sampleAt(T, c.S0 + T.L - c.finBack, at);
            const there = Math.hypot(at.x - line.x, at.z - line.z) < 1;
            return [Math.round(c.finBack), there, at.tx * line.tx + at.tz * line.tz];
        })"""
    )
    # turned back at its start, it finishes a race on its way back past its line, before that turn, as in life: its
    # finish there, heading the other way; a loop that passes its line once a lap finishes a whole lap on
    (back, there, way), (whole, *_rest) = finished
    assert 60 < back < 120 and there and way < -0.98 and whole == 0, finished


@pytest.mark.django_db(transaction=True)
def test_a_sight_on_a_road_ridden_both_ways_is_told_on_the_side_it_is_passed(page: Page, live_server):
    """Flow Park was told on the right on Granfondo, where riders pass it left one way and right the other, and on the
    left at the end of the Cosmostation's lap, where they pass it on the right: on Granfondo, crossing the mountains'
    way, it is told on the mountains' side; on the Cosmostation, 44 m past its start, on the way back alone, on the
    right -- at the start the rider is by it already."""
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildCourse === 'function'")
    told = page.evaluate(
        """() => ['granfondo', 'kosmostantsiya'].map(id => {
            const c = buildCourse(ROUTES.find(r => r.id === id));
            return [id, c.lms.filter(x => x.text === 'FLOW PARK').map(l => [l.said, l.s > c.T.L / 2])];
        })"""
    )
    # Granfondo passes it near its far turn, past half its lap; the Cosmostation's way back is its lap's second half
    assert told == [["granfondo", [["mountains", True]]], ["kosmostantsiya", [["right", True]]]], told
    assert page.evaluate("t('sight.mountains', { name: 'Flow Park' })") == "Ahead, on the mountains' side: Flow Park"


@pytest.mark.django_db(transaction=True)
def test_a_sight_is_told_of_where_it_is_in_view_and_not_in_a_tunnel_s_cutting(page: Page, live_server):
    """Nurly Tau was told of on the Central loop and Granfondo while their riders were down Al-Farabi's tunnel,
    whose walls hid it: a sight is told of before such a cutting, ahead of it to one side, however slowly it is come
    to."""
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildCourse === 'function'")
    seen = page.evaluate(
        """() => ['center', 'granfondo'].flatMap(id => {
            const c = buildCourse(ROUTES.find(r => r.id === id)), T = c.T, l = c.lms.find(x => x.type === 'towers');
            return [2, 5, 12].map(v => {
                const cue = sightCue(T, l, v); return [id, v, Math.round(l.s - cue), !!cuttingAt(T, cue)]; });
        })"""
    )
    # out of every cutting, and at least the usual way before its nearest point
    assert all(not cut and before >= 220 for _id, _v, before, cut in seen), seen


# Two laps ridden at a speed told by its metres, `slow` and `fast` by turns, from the route's line -- or begun
# `inCut`, at the mouth of each cutting of its tunnels --: what is wrong with where each sight is told of, and [speed,
# how far off the road, metres ahead] of every one told by the rule alone
_TOLD = """([ids, speeds, inCut]) => {
  const was = [world, me, rideHooks.sight], STEP = 4, wrong = [], leads = [];
  try {
    const course = id => buildCourse(ROUTES.find(r => r.id === id));
    const begun = id => inCut ? tunnelZones(course(id).T).map(z => z.s0) : [course(id).S0];
    for (const id of ids) for (const S0 of begun(id)) for (const [slow, fast, every] of speeds) {
      const c = course(id), T = c.T, told = new Map(c.lms.map(l => [l, []]));
      world = c; c.FIN = S0 + T.L; me = { s: S0, v: 0 }; sightsFrom(T, S0);
      rideHooks.sight = l => told.get(l).push([me.s, me.v]);
      const end = S0 + 2 * T.L;
      for (; me.s < end; me.s += STEP) { me.v = Math.floor(me.s / every) % 2 ? fast : slow; tellSights(T); }
      for (const [l, all] of told) {
        const say = what => wrong.push([id, slow, fast, l.name, Math.round(l.s), what]);
        if (!sightTold(T, l)) { if (all.length) say('told though quiet'); continue; }
        for (const at of [l.s, l.s + T.L, l.s + 2 * T.L]) {
          if (at < S0 || at > end) continue;
          const its = all.filter(([s]) => s < at && s > at - T.L * .6);
          // the ride starts by it, or down in the cutting whose walls hide it till it is passed
          const by = at - S0 < sightAhead(l) - 60 || (inCut && at === l.s && cuttingAt(T, at) === cuttingAt(T, S0));
          if (by) { if (its.length) say('told though the ride starts by it'); continue; }
          if (its.length !== 1) { say(`told ${its.length} times`); continue; }
          const [[s, v]] = its, left = at - s, rule = Math.max(Math.min(220, 25 * v), l.dist * 1.2);
          const cut = cuttingAt(T, at - rule);  // it would be told in this cutting: it is right before it
          if (cuttingAt(T, s)) say('told in a cutting');
          if (cut && left > rule) { if (cuttingAt(T, s + 20 + 2 * STEP) !== cut) say(`told ${left} m off`); continue; }
          // begun past its place it is told of at once, or out of the cutting; the speed at once another, as soon as
          // the new one asks
          const late = at - rule <= S0 || (inCut && cuttingAt(T, s - STEP) === cuttingAt(T, S0));
          if (left > rule + 1 || (slow === fast && !late && left < rule - STEP))
            say(`told ${left} m ahead, not ${rule}`);
          leads.push([v, l.dist, left]);
        }
      }
    }
  } finally { [world, me, rideHooks.sight] = was; }
  return { wrong, leads };
}"""


@pytest.mark.django_db(transaction=True)
def test_a_sight_is_told_of_some_25_seconds_ahead_once_each_time_it_is_passed(page: Page, live_server):
    """(issue #805) Told of 220 m before it at any speed, a sight of the climb to the Big Almaty Lake came up a minute
    or two after its words: the slower the ride, the nearer it is told of -- 25 seconds of riding before it, 220 m at
    most --, but one that stands off the road early enough to be in view, 1.2 times as far ahead as it stands off.
    Once a pass, whatever the speed does meanwhile; a lap on, for one the ride starts by; never in a tunnel's cutting,
    where the ride may begin."""
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildCourse === 'function'")
    ids = ["center", "granfondo", "kosmostantsiya", "ushkonyr", "small-ring", "polis-reverse"]
    # at a climb's pace, on the flat and down a hill, and at a speed that changes every so many metres
    got = page.evaluate(_TOLD, [ids, [[2, 2, 1], [6, 6, 1], [14, 14, 1], [2, 14, 70], [14, 3, 150]], False])
    assert got["wrong"] == [], got["wrong"][:12]
    assert page.evaluate(_TOLD, [["center", "granfondo", "small-ring"], [[6, 6, 1]], True])["wrong"] == []
    by_the_road = [left / v for v, dist, left in got["leads"] if v == 2 and dist < 30]
    assert len(by_the_road) > 60 and max(by_the_road) <= 25, (len(by_the_road), max(by_the_road))


@pytest.mark.django_db(transaction=True)
def test_every_tree_house_and_sight_stands_in_the_ground(page: Page, live_server):
    # the ground as drawn is flat between the terrain's vertices, tens of metres apart: set on the shape those vertices
    # sample rather than on the ground itself, a tree or a house hangs in the air where the ground dips under it
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    _surroundings(page)
    faults = page.evaluate(
        """() => {
          if (!scene) { // a browser without 3D still builds the scene
            scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
          }
          const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0), m = new THREE.Matrix4();
          const p = new THREE.Vector3(), q = new THREE.Quaternion(), k = new THREE.Vector3();
          return ROUTES.flatMap(r => {
            buildWorld(r);
            // where everything stands: with no frame drawn, a sight's parts read their places off stale matrices, and a
            // ski jump's leg 6 cm over the land went unseen (2026-12-08)
            scenery.updateMatrixWorld(true);
            const out = [], kids = scenery.children;
            const land = kids.find(o => o.isMesh && o.geometry.type === 'PlaneGeometry' && o.material.vertexColors);
            // the ground as drawn: the land, or a road's bank over it
            const ground = [land, kids.find(o => o.name === 'fills')].filter(Boolean);
            const at = (x, z) => {
              ray.set(new THREE.Vector3(x, 1e5, z), down);
              const hit = ray.intersectObjects(ground, false)[0];
              return hit ? hit.point.y : null;
            };
            const high = (what, base, x, z) => {
              const g = at(x, z);
              if (g != null && base > g + 1e-3) out.push(r.id + ': ' + what + ' ' + (base - g).toFixed(2) + ' m up');
            };
            // by name: a power line's towers and arms are cylinders and boxes too
            const each = (name, n, f) => {
              const mesh = kids.find(o => o.isInstancedMesh && o.name === name);
              if (!mesh) return;
              const step = Math.max(1, Math.floor(mesh.count / n));
              for (let i = 0; i < mesh.count; i += step) { mesh.getMatrixAt(i, m); m.decompose(p, q, k); f(); }
            };
            each('trunks', 40, () => high('a tree', p.y, p.x, p.z));
            each('houses', 30, () => {
              for (const [a, b] of [[-.5, -.5], [-.5, .5], [.5, -.5], [.5, .5]]) {
                const c = new THREE.Vector3(a * k.x, 0, b * k.z).applyQuaternion(q).add(p);
                high('a house', p.y, c.x, c.z);
              }
            });
            // OpenStreetMap's buildings, one mesh: a sample of their walls, each wall's foot against the land under it
            // (they hung up to 9 m over Medeu's, where the land drawn between its vertices dips under a corner)
            const osm = kids.find(o => o.isMesh && o.material === osmMat);
            if (osm) {
                const wp = osm.geometry.attributes.position, wn = osm.geometry.attributes.normal;
                const walls = Math.floor(wp.count / 6), step = Math.max(1, Math.floor(walls / 60));
                for (let w = 0; w < walls; w += step) {
                    const i = w * 6;
                    if (Math.abs(wn.getY(i)) > .5) continue; // a roof's triangles
                    const foot = Math.min(wp.getY(i), wp.getY(i + 1));
                    high('a building', foot, wp.getX(i), wp.getZ(i));
                    high('a building', foot, wp.getX(i + 1), wp.getZ(i + 1));
                }
            }
            const placed = o => world.lms.some(l => l.x === o.position.x && l.z === o.position.z);
            const sights = kids.filter(o => o.isGroup && placed(o));
            // a sight that spreads over the land -- a cable car, ski jumps -- stands on each of the parts it marks (a
            // dam marks none: it is the land's own surface where it is not over it); any other on the lowest of its
            // floor plan
            const standing = G => G.userData.spread ? G.children.filter(m => m.userData.stands) : [G];
            sights.forEach(G => standing(G).forEach(part => {
              const box = new THREE.Box3().setFromObject(part), w = box.max.x - box.min.x, d = box.max.z - box.min.z;
              for (let i = 0; i <= 4; i++) for (let j = 0; j <= 4; j++) {
                high('a sight', box.min.y, box.min.x + w * i / 4, box.min.z + d * j / 4);
              }
            }));
            return out;
          });
        }"""
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_no_tree_is_buried_in_a_road_s_bank(page: Page, live_server):
    """(the maintainer, 2026-12-03) Trees planted on the land where a road's bank lay over it stood in the bank: up to
    26 m deep on the Cosmostation's serpentines, up to 2 m by the city's roads. One there stands on the bank, its trunk
    a little way into it as into the land."""
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    _surroundings(page)
    buried = page.evaluate(
        """async () => {
          if (!scene) { // a browser without 3D still builds the scene
            scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
          }
          const ray = new THREE.Ray(new THREE.Vector3(), new THREE.Vector3(0, -1, 0)), m = new THREE.Matrix4();
          const p = new THREE.Vector3(), q = new THREE.Quaternion(), k = new THREE.Vector3(), at = new THREE.Vector3();
          const buried = [], CELL = 8, cell = v => Math.floor(v / CELL);
          // a mesh's triangles by the cells they lie in: a ray through all of a bank's for every tree took minutes
          const inCells = ({ geometry: { index, attributes: { position } } }) => {
            const cells = new Map();
            for (let i = 0; i < index.count; i += 3) {
              const t = [0, 1, 2].map(j => new THREE.Vector3().fromBufferAttribute(position, index.getX(i + j)));
              const box = new THREE.Box3().setFromPoints(t);
              for (let x = cell(box.min.x); x <= cell(box.max.x); x++) {
                for (let z = cell(box.min.z); z <= cell(box.max.z); z++) {
                  const key = x + ',' + z; if (!cells.has(key)) cells.set(key, []); cells.get(key).push(t);
                }
              }
            }
            return cells;
          };
          for (const id of ['kosmostantsiya', 'center']) {
            const r = ROUTES.find(r => r.id === id); await surroundingsOf(r); buildWorld(r);
            const banks = inCells(scenery.children.find(o => o.name === 'fills')), trunks = [], out = [];
            scenery.traverse(o => { if (o.name === 'trunks') trunks.push(o); }); // a long route's stand in cells
            for (const mesh of trunks) for (let i = 0; i < mesh.count; i++) {
              mesh.getMatrixAt(i, m); m.decompose(p, q, k);
              if (routeGap(world.T, p.x, p.z) > world.T.route.width / 2 + 90) continue; // past any bank
              ray.origin.set(p.x, 1e5, p.z); let deep = 0;
              for (const t of banks.get(cell(p.x) + ',' + cell(p.z)) || []) {
                if (ray.intersectTriangle(...t, false, at)) deep = Math.max(deep, at.y - p.y - ROOT_M);
              }
              if (deep > .01) out.push(id + ': ' + deep.toFixed(2) + ' m into a bank');
            }
            buried.push(...out);
          }
          return buried;
        }"""
    )
    assert not buried, buried


@pytest.mark.django_db(transaction=True)
def test_no_tree_stands_on_a_road_or_its_shoulder(page: Page, live_server):
    # measured to the route itself: its coarse points are 32 m apart, and a bend between two of them looked far away
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    _surroundings(page)
    close = page.evaluate(
        """() => {
          if (!scene) { // a browser without 3D still builds the scene
            scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
          }
          const m = new THREE.Matrix4(), p = new THREE.Vector3();
          return ROUTES.flatMap(r => {
            const T = buildWorld(r).T, out = [], trunks = [], wide = r.sides && shouldersOf(T), O = otherOf(T);
            const ridden = medianOf(T); // between the route's own two ways, out and back
            scenery.traverse(o => { if (o.name === 'trunks') trunks.push(o); }); // a long route's stand in cells
            for (const mesh of trunks) for (let i = 0; i < mesh.count; i++) {
              mesh.getMatrixAt(i, m); p.setFromMatrixPosition(m);
              let gap = Infinity, j = 0;
              for (let q = 0; q < T.N; q++) {
                const d = (T.X[q] - p.x) ** 2 + (T.Z[q] - p.z) ** 2; if (d < gap) { gap = d; j = q; }
              }
              gap = Math.sqrt(gap);
              // off its shoulders, as wide as it says they are; a dual road's off both halves, or on the median between
              const k = (p.x - T.X[j]) * -T.TZ[j] + (p.z - T.Z[j]) * T.TX[j] >= 0 ? 1 : 0;
              const { lo, hi } = roadSpan(T, T.D[j]), own = k ? hi : -lo; // as drawn: a way back's the first way's
              const dual = !k && O && O.w[j], between = !k && ridden && ridden[j];
              const median = (dual || between) && gap > own + .4 && (between || gap < own + O.gap[j] - .4);
              const least = dual ? wholeEdge(T, 0, j) + O.by[j] : wide ? own + wide[k][j] : r.width / 2 + 2.5;
              if (gap > least - .05 || median) continue; // by its edge to five centimetres
              out.push(`${r.id}: a tree ${gap.toFixed(1)} m from the route at ${T.D[j]} m`);
            }
            return out;
          });
        }"""
    )
    assert not close, close


@pytest.mark.django_db(transaction=True)
def test_a_road_ridden_out_and_back_is_drawn_once_and_finishes_at_its_start(page: Page, live_server):
    # the way back runs on the road the way out drew: drawn again at the same height, the two would flicker
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    _surroundings(page)
    found = page.evaluate(
        """() => {
          if (!scene) { // a browser without 3D still builds the scene
            scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
          }
          const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0), o = {};
          return ROUTES.map(r => {
            const w = buildWorld(r), T = w.T, kids = scenery.children;
            const road = kids.filter(m => m.isMesh && m.geometry.type === 'BufferGeometry' && m.material.map);
            const atOne = s => { // two of them at one height there
              sampleAt(T, s, o); ray.set(new THREE.Vector3(o.x, o.y + 50, o.z), down);
              const ys = ray.intersectObjects(road, false).map(h => h.point.y).sort((a, b) => a - b);
              return ys.some((y, i) => i && y - ys[i - 1] < .005);
            };
            // where the route's road comes out from under an avenue it joins the two cross, and ten metres on are apart
            let twice = 0; for (let s = 50; s < T.L; s += 100) if (atOne(s) && atOne(s + 10)) twice++;
            const arches = kids.filter(g => g.isGroup && g.children.some(c => c.material && c.material.length)).length;
            return { id: r.id, twice, back: w.back, finish: w.FIN, end: T.L - w.S0, arches };
          });
        }"""
    )
    assert [route["twice"] for route in found] == [0] * len(found), found
    # one out and back that is not a loop finishes on its start's line, under one arch for both (Kyrbaltabay, ridden
    # out and back, turns round at its start too and is a loop: the maps have no such route now)
    back = [route for route in found if route["back"]]
    assert all(route["finish"] == pytest.approx(route["end"]) and route["arches"] == 1 for route in back), back


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
def test_open_full_screen_puts_the_trainer_on_the_whole_screen(page: Page, live_server):
    page.goto(f"{live_server.url}/en/virtual-ride/")
    if not page.evaluate("!!(document.fullscreenEnabled || document.webkitFullscreenEnabled)"):
        pytest.skip("this browser gives a frame no full screen")
    pages = len(page.context.pages)
    page.get_by_role("link", name="Open full screen").click()
    page.wait_for_function("() => document.fullscreenElement === document.querySelector('.virtual-ride-frame')")
    assert len(page.context.pages) == pages  # the trainer stays in the site's page, on the whole screen
    # the trainer's keys reach it
    assert page.evaluate("document.activeElement === document.querySelector('.virtual-ride-frame')")
    page.evaluate("document.exitFullscreen()")  # what Escape does
    page.wait_for_function("() => document.fullscreenElement === null")


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
def test_where_a_frame_cannot_go_full_screen_the_trainer_opens_on_a_page_of_its_own(page: Page, live_server):
    # an iPhone gives a frame no full screen
    page.add_init_script(
        "for (const name of ['fullscreenEnabled', 'webkitFullscreenEnabled'])"
        " Object.defineProperty(Document.prototype, name, { get: () => false, configurable: true });"
    )
    page.goto(f"{live_server.url}/en/virtual-ride/")
    with page.context.expect_page() as opened:
        page.get_by_role("link", name="Open full screen").click()
    assert "/static/trainer/virtual-ride.html?" in opened.value.url
    assert page.evaluate("document.fullscreenElement") is None


def test_a_linked_group_race_stands_out_and_its_link_can_be_copied(page: Page):
    source = _trainer_source()
    pieces = [
        _cut(source, pattern)
        for pattern in (
            r"^const fmtCountdown = .*?;$",
            r"^function renderMP\(\) \{.*?^\}",
            r"^function mpNote\(text\) \{.*?\}$",
            r"^async function mpShare\(g\) \{.*?^\}",
        )
    ]
    page.set_content(  # in the setup's scroller, as on the page: a linked card is shown in it
        '<div class="setup"><p id="mpStatus"></p><div id="mpOnline"></div><div id="mpGroups"></div>'
        '<select id="mpDelay"><option value="60"></option></select><button id="mpCreate"></button>'
        '<button id="mpEvent"></button>'
        '<p id="mpNote" class="hidden"></p></div>'
    )
    page.evaluate(
        """({words, code}) => {
            // a share sheet there: a touch screen opens it, a computer copies the link all the same (issue #613)
            const share = async d => { window.shared = d.url; };
            Object.defineProperty(navigator, 'share', {value: share, configurable: true});
            Object.defineProperty(navigator, 'clipboard', {value: {writeText: async url => { window.copied = url; }}});
            const $ = s => document.querySelector(s);
            const host = {user_id: 1, name: 'Anna'}, LINKED = 7;
            window.MP = {status: 'on', online: [], groups: [
                {id: 7, route: 'center', route_name: 'Center', host, members: [host], is_host: false, is_member: false},
                {id: 8, route: 'center', route_name: 'Center', host, members: [host], is_host: false, is_member: false}
            ]};
            const Records = {me: {user_id: 2}}, mpStartLocal = () => Date.now() + 60000, groupLink = id => 'LINK-' + id;
            const fmtTime = String, routeName = String, routeTitle = g => g.route_name, hexs = String, mpColor = String;
            const groupWind = () => null; // a race in still air
            const mpKind = () => 'race', mpPlanForOn = () => false; // the page set to race, no workout for all
            const mpNoSite = () => false; // the site answers
            const mpClash = () => false, MP_HOUR = 3600e3, LOCALE = 'en-GB'; // starting within the hour
            const mpRegistered = () => false; // no event holds these races
            const mpStartOf = g => mpStartLocal(g); // nobody's own start apart from the race's
            const mpMyGroup = () => null, renderStartSum = () => {}, inPlace = draw => draw(), mpAction = () => {};
            eval(words + code);
            window.t = t;
            renderMP();
        }""",
        {"words": _language_block(source), "code": "\n".join(pieces)},
    )
    linked = page.locator('#mpGroups [data-gid="7"]')
    expect(linked).to_have_class(re.compile(r"\blinked\b"))
    expect(page.locator('#mpGroups [data-gid="8"]')).not_to_have_class(re.compile(r"\blinked\b"))
    # the mark is said in words, not only by the frame's colour
    expect(linked.locator("small")).to_contain_text(page.evaluate("t('mp.byLink').trim()"))
    linked.get_by_role("button", name=page.evaluate("t('mp.share')")).click()
    if page.evaluate("matchMedia('(pointer: coarse)').matches"):
        page.wait_for_function("window.shared === 'LINK-7'")
        assert page.evaluate("window.copied") is None
    else:
        expect(page.locator("#mpNote")).to_have_text(page.evaluate("t('mp.copied', {url: 'LINK-7'})"))
        assert page.evaluate("window.copied") == "LINK-7"
        assert page.evaluate("window.shared") is None


@pytest.mark.parametrize("connected", [False, True])
def test_the_setup_page_offers_strava_or_says_the_rides_go_there(page: Page, connected: bool):
    """A connected member's rides all go to Strava -- no box (the maintainer, 2026-12-05) --, and Strava's row on the
    profile's card of connected services is where to manage it; one not connected is offered Strava's own button."""
    source = _trainer_source()
    note = _cut(source, r"^function renderStravaNote\(\) \{.*?^\}")
    page.set_content('<style>.hidden{display:none}</style><p id="stravaNote" class="hidden"></p>')
    page.evaluate(
        """({words, note, connected}) => {
            const $ = s => document.querySelector(s);
            const STRAVA_LOGO = '', topPath = () => '/ru/virtual-ride/?group=5';
            const Records = {accountUrl: '/kk/accounts/profile/', me: {authenticated: true, strava_available: true,
                strava_connected: connected, strava_connect_url: '/en/virtual-ride/strava/connect/'}};
            eval(words + note);
            window.t = t;
            renderStravaNote();
        }""",
        {"words": _language_block(source), "note": note, "connected": connected},
    )
    if connected:
        expect(page.locator("#stravaNote")).to_contain_text(page.evaluate("t('strava.on')"))
        manage = page.locator("#stravaNote a")
        expect(manage).to_have_text(page.evaluate("t('strava.manage')"))
        expect(manage).to_have_attribute("href", "/kk/accounts/profile/#service-strava")
        return
    expect(page.locator("#stravaNote")).to_contain_text(page.evaluate("t('strava.offer')"))
    # Strava's own button, in the page's language, and back to the very page the member came from
    link = page.locator("#stravaNote a")
    expect(link).to_have_text("Connect with Strava")
    expect(link).to_have_attribute("href", "/ru/virtual-ride/strava/connect/?next=%2Fru%2Fvirtual-ride%2F%3Fgroup%3D5")


@pytest.mark.parametrize("connected", [False, True])
def test_the_setup_page_offers_intervals_icu_or_says_where_the_rides_go(page: Page, connected: bool):
    """Issue #471: the note says rides go to intervals.icu once it is connected -- no box (the maintainer,
    2026-12-05) --; the profile is where to connect or manage it."""
    source = _trainer_source()
    note = _cut(source, r"^function renderIntervalsNote\(\) \{.*?^\}")
    page.set_content('<style>.hidden{display:none}</style><p id="intervalsNote" class="hidden"></p>')
    page.evaluate(
        """({words, note, connected}) => {
            const $ = s => document.querySelector(s);
            const Records = {accountUrl: '/kk/accounts/profile/', me: {authenticated: true, intervals_available: true,
                intervals_connected: connected}};
            eval(words + note);
            window.t = t;
            renderIntervalsNote();
        }""",
        {"words": _language_block(source), "note": note, "connected": connected},
    )
    said = "t('intervals.on')" if connected else "t('intervals.offer')"
    expect(page.locator("#intervalsNote")).to_contain_text(page.evaluate(said))
    link = page.locator("#intervalsNote a")
    expect(link).to_have_text(page.evaluate("t('intervals.manage')" if connected else "t('intervals.connect')"))
    expect(link).to_have_attribute("href", "/kk/accounts/profile/#service-intervals")


def test_the_track_puts_the_rider_back_on_the_map_where_the_route_is(page: Page):
    source = _trainer_source()
    code = "\n".join(
        _cut(source, pattern)
        for pattern in (r"^function unproj\(x, z, O\) \{.*?\}$", r"^function proj\(lat, lon, O\) \{.*?\}$")
    )
    back = page.evaluate(
        """code => {
            eval(code); const O = { lat: 43.238, lon: 76.945 };
            const q = proj(43.2402, 76.929, O), p = unproj(q.x, q.z, O); return [p.lat, p.lon];
        }""",
        code,
    )
    assert back == pytest.approx([43.2402, 76.929], abs=1e-9)


# The files a map is laid out with, apart from the scene and the page
_WORDS = ("text/ru.js", "text/kk.js", "text/en.js", "js/page.js", "js/i18n.js")
_MAP_ALONE = (*_WORDS, "js/maps.js", "js/reverse.js", "js/track.js")


def test_a_map_far_from_the_others_is_laid_out_from_its_own_origin(page: Page):
    """A kilometre's road east to west, a thousand kilometres north of the first map, is a kilometre on the scene --
    ridden there and back, two: laid out from the first map's origin it would come out 16 % longer, its latitude's
    degrees being shorter."""
    trainer_page.blank_page_with_three(page)
    for name in _MAP_ALONE:
        page.add_script_tag(path=trainer_page.PAGE.parent / "virtual-ride" / name)
    laid = page.evaluate(
        """() => {
            const named = { ru: 'n', kk: 'n', en: 'n' };
            const east = { id: 'east', name: named, desc: named, loop: true, width: 9, lanes: 2, scenery: 'city',
                           pts: [[51.17, 71.43, 350], [51.17, 71.4443, 350]] };
            addMap({ id: 'north', name: named, origin: { lat: 51.16, lon: 71.43 }, routes: [east] });
            const T = buildTrack(ROUTES.find(r => r.id === 'east'));
            const away = i => Math.hypot(T.X[i] - T.X[0], T.Z[i] - T.Z[0]);
            let far = 0; for (let i = 0; i < T.N; i++) if (away(i) > away(far)) far = i;
            const end = unproj(T.X[far], T.Z[far], T.origin); // its far end, half way round
            return { length: T.L, end: [end.lat, end.lon] };
        }"""
    )
    lat, (lon1, lon2) = math.radians(51.17), (math.radians(71.43), math.radians(71.4443))
    metres = 2 * 6371000 * math.asin(math.cos(lat) * math.sin((lon2 - lon1) / 2))  # the great circle between the ends
    assert laid["length"] == pytest.approx(2 * metres, rel=0.002), laid
    assert laid["end"] == pytest.approx([51.17, 71.4443], abs=5e-5), laid  # a sample 4 m apart at most


def test_a_route_passes_the_sights_of_its_own_map_only(page: Page):
    """Two maps may list one sight, each for its own routes: on either route it stands once, not twice."""
    trainer_page.blank_page_with_three(page)
    for name in _MAP_ALONE:
        page.add_script_tag(path=trainer_page.PAGE.parent / "virtual-ride" / name)
    passed = page.evaluate(
        """() => {
            const named = n => ({ ru: n, kk: n, en: n }), origin = { lat: 51.16, lon: 71.43 };
            const road = id => ({ id, name: named(id), desc: named('-'), loop: true, width: 9, lanes: 2,
                                  scenery: 'city', pts: [[51.17, 71.43, 350], [51.17, 71.4443, 350]] });
            const tower = { type: 'glass', name: named('Tower'), lat: 51.1705, lon: 71.437, h: 90, r: 30 };
            addMap({ id: 'one', name: named('One'), origin, routes: [road('a')], landmarks: [tower] });
            addMap({ id: 'two', name: named('Two'), origin, routes: [road('b')], landmarks: [tower] });
            const by = id => nearLandmarks(buildTrack(ROUTES.find(r => r.id === id))).map(l => l.name);
            return { a: by('a'), b: by('b') };
        }"""
    )
    assert passed == {"a": ["Tower"], "b": ["Tower"]}


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("connected", [False, True])
def test_the_profile_s_service_controls_are_big_enough_to_tap(page: Page, live_server, settings, connected: bool):
    """The card of connected services (the maintainer, 2026-12-05): every control answers a tap across 44 px, each
    button its own name; intervals.icu's button opens the field for the key."""
    from allauth.socialaccount.models import SocialAccount

    from trainer import secret_box
    from trainer.models import IntervalsConnection, StravaConnection

    settings.SOCIALACCOUNT_PROVIDERS = {
        **settings.SOCIALACCOUNT_PROVIDERS,
        "strava": {**settings.SOCIALACCOUNT_PROVIDERS["strava"], "APP": {"client_id": "1", "secret": "s"}},
    }
    member = User.objects.create_user(
        username="e2e_strava", email="e2e_strava@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )
    if connected:
        athlete = {"id": 1, "firstname": "Anna", "lastname": "R"}
        SocialAccount.objects.create(user=member, provider="strava", uid="1", extra_data=athlete)
        StravaConnection.objects.create(
            user=member,
            athlete_id=1,
            athlete_name="Anna R",
            access_token=secret_box.seal("a"),
            refresh_token=secret_box.seal("r"),
            expires_at="2099-01-01T00:00:00Z",
        )
        IntervalsConnection.objects.create(user=member, athlete_id="i1", api_key=secret_box.seal("k"))
    inject_session(page, live_server, member)
    page.set_viewport_size({"width": 360, "height": 740})
    page.goto(f"{live_server.url}/kk/accounts/profile/")
    if not connected:
        page.locator("#service-intervals [data-bs-toggle=collapse]").click()
        expect(page.locator("#intervals-key")).to_be_visible()
    # a link inside a line -- the athlete named after "Connected:" -- is exempt, as WCAG 2.5.8 has it
    controls = page.locator(
        "#services .btn:visible, #services .social-btn:visible, #services .form-control:visible, "
        ".profile-sign-in-buttons .btn:visible"
    )
    # Google's and GitHub's buttons, Strava's own or its Disconnect, intervals.icu's, and its field and button once
    # open; in the profile's own block the address's, the password's, "Edit profile" and "Delete account"
    assert controls.count() == (8 if connected else 10)
    for i in range(controls.count()):
        control = controls.nth(i)
        control.scroll_into_view_if_needed()
        wide, high = control.evaluate(_REACH)
        assert wide >= 44 and high >= 44, (i, wide, high)
    # two buttons that act on different services never share a name (the interface's rule 12)
    names = page.locator("#services .btn, #services .social-btn").evaluate_all(
        "els => els.map(e => e.textContent.replace(/\\s+/g, ' ').trim())"
    )
    assert len(names) == len(set(names)), names
    # and on the narrowest phone, in the longest words, the card scrolls nothing sideways
    page.set_viewport_size({"width": 320, "height": 740})
    wide = page.evaluate("() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert wide[0] <= wide[1], wide


@pytest.mark.site_pages
@pytest.mark.parametrize("width", [360, 320])
def test_a_recent_ride_on_both_services_fits_a_phone(page: Page, live_server, width: int):
    """Issue #471: a ride linked on Strava and on intervals.icu, in the longest words, scrolls nothing sideways."""
    from trainer.models import IntervalsUpload, StravaUpload, VirtualRide

    member = User.objects.create_user(
        username="e2e_both", email="e2e_both@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )
    ride = VirtualRide.objects.create(
        user=member, route="center", route_name="Center loop", duration_s=3725, distance_m=31400
    )
    StravaUpload.objects.create(ride=ride, status=StravaUpload.Status.DONE, activity_id="12345678901")
    IntervalsUpload.objects.create(ride=ride, status=IntervalsUpload.Status.DONE, activity_id="i98765432")
    inject_session(page, live_server, member)
    page.set_viewport_size({"width": width, "height": 740})
    page.goto(f"{live_server.url}/kk/accounts/profile/")
    expect(page.locator('a[href="https://intervals.icu/activities/i98765432"]')).to_be_visible()
    wide = page.evaluate("() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert wide[0] <= wide[1], wide


@pytest.mark.site_pages
@pytest.mark.parametrize("width", [360, 320])
def test_the_rides_waiting_for_a_service_and_its_send_again_fit_a_phone(page: Page, live_server, width: int):
    """What waits for a service on the card of connected services and its "Send again", in the longest words, scroll
    nothing sideways (the maintainer, 2026-12-05)."""
    from allauth.account.models import EmailAddress

    from trainer import secret_box, tracks
    from trainer.models import IntervalsConnection, IntervalsUpload, VirtualRide

    member = User.objects.create_user(
        username="e2e_waits", email="e2e_waits@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )
    EmailAddress.objects.create(user=member, email=member.email, verified=True, primary=True)
    IntervalsConnection.objects.create(
        user=member, athlete_id="i42", athlete_name="Anna R", api_key=secret_box.seal("k")
    )
    for given_up in (False, True):
        ride = VirtualRide.objects.create(
            user=member, route="center", route_name="Center loop", duration_s=600, distance_m=5000
        )
        tracks.keep(
            ride, [[0, 43.24, 76.93, 832, 0, 8, 200, 88, 140], [1, 43.2401, 76.9301, 832, 8, 8, 200, 88, 140]], []
        )
        if given_up:
            IntervalsUpload.objects.create(ride=ride, status=IntervalsUpload.Status.FAILED, retries=3)
    inject_session(page, live_server, member)
    page.set_viewport_size({"width": width, "height": 740})
    page.goto(f"{live_server.url}/kk/accounts/profile/")
    expect(page.locator('#service-intervals form[action$="/services/intervals/resend/"] button')).to_be_visible()
    wide = page.evaluate("() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert wide[0] <= wide[1], wide


def test_a_ride_strava_keeps_processing_is_asked_about_three_times_then_said_to_be_there_later(page: Page):
    """Every two seconds for half a minute the page asked Strava, spending the read limit signing in and the live
    segments share: it asks 5, 15 and 30 s after the save (the maintainer, 2026-12-05)."""
    source = _trainer_source()
    show = _cut(source, r"^let stravaFor = null;.*?^function stravaShow\(rideId, s, tries = 0\) \{.*?^\}")
    page.set_content('<p id="resStrava" class="hidden"></p>')
    page.evaluate(
        """({words, show}) => {
            const $ = s => document.querySelector(s);
            window.asked = 0; window.waits = [];
            const Site = {get: async () => { asked++; return {status: 'processing'}; }};
            const setTimeout = (later, ms) => { waits.push(ms); Promise.resolve().then(later); }; // at once
            const shotsStravaHint = () => {}; // the snapshots' words beside the line (js/shots.js), not on this page
            eval(words + show + '; window.stravaShow = stravaShow; window.t = t;');
            stravaShow(5, {status: 'processing'});
        }""",
        {"words": _language_block(source), "show": show},
    )
    expect(page.locator("#resStrava")).to_have_text(page.evaluate("t('strava.later')"))
    assert page.evaluate("[asked, waits]") == [3, [5000, 10000, 15000]]


def test_a_queued_ride_says_when_it_goes_to_strava_and_to_intervals_icu(page: Page):
    """Held back by a service's limits, a ride saved says when it goes there; with no time known, that it goes soon."""
    source = _trainer_source()
    show = _cut(source, r"^let stravaFor = null;.*?^function stravaShow\(rideId, s, tries = 0\) \{.*?^\}")
    icu = _cut(source, r"^let intervalsFor = null;.*?^function intervalsShow\(rideId, s\) \{.*?^\}")
    page.set_content('<p id="resStrava" class="hidden"></p><p id="resIntervals" class="hidden"></p>')
    page.evaluate(
        """({words, show, icu}) => {
            const $ = s => document.querySelector(s);
            const LOCALE = 'ru-RU';
            const shotsStravaHint = () => {}; // the snapshots' words beside the line (js/shots.js), not on this page
            eval(words + show + icu + '; Object.assign(window, {stravaShow, intervalsShow, t, clockOf});');
            stravaShow(5, {status: 'queued', resume_at: '2026-12-06T05:00:00Z'});
            intervalsShow(5, {status: 'queued', resume_at: null});
        }""",
        {"words": _language_block(source), "show": show, "icu": icu},
    )
    # a pause into another day names its day: a day's limit ends at midnight UTC (review, 2026-12-06)
    tomorrow = page.evaluate(
        "[clockOf(new Date(Date.now() + 864e5).toISOString()), new Date(Date.now() + 864e5).getDate()]"
    )
    assert str(tomorrow[1]) in tomorrow[0], tomorrow
    at = page.evaluate("clockOf('2026-12-06T05:00:00Z')")
    expect(page.locator("#resStrava")).to_have_text(page.evaluate(f"t('strava.queuedAt', {{ t: '{at}' }})"))
    expect(page.locator("#resIntervals")).to_have_text(page.evaluate("t('intervals.queued')"))


def test_a_ride_s_intervals_icu_result_links_it_or_offers_another_try(page: Page):
    """Issue #471: the results say the ride is on intervals.icu with a link, or why not with "Send again"."""
    source = _trainer_source()
    show = _cut(source, r"^let intervalsFor = null;.*?^function intervalsShow\(rideId, s\) \{.*?^\}")
    page.set_content('<p id="resIntervals" class="hidden"></p>')
    page.evaluate(
        """({words, show}) => {
            const $ = s => document.querySelector(s);
            window.sent = [];
            const done = {status: 'done', activity_url: 'https://intervals.icu/activities/i9'};
            // intervals.icu answers when the test says so: the try is still on its way until then
            const answered = new Promise(resolve => { window.answer = () => resolve(done); });
            const Site = {post: path => { window.sent.push(path); return answered; }};
            eval(words + show + '; window.intervalsShow = intervalsShow; window.t = t;');
            intervalsShow(5, {status: 'failed', error: 'slow'});
        }""",
        {"words": _language_block(source), "show": show},
    )
    result = page.locator("#resIntervals")
    expect(result).to_contain_text(page.evaluate("t('intervals.failed', {msg: 'slow'})"))
    again = result.locator("button")
    again.click()
    # a second tap while the first try is on its way sends nothing more
    expect(again).to_be_disabled()
    again.click(force=True)
    page.evaluate("window.answer()")
    expect(result.locator("a")).to_have_attribute("href", "https://intervals.icu/activities/i9")
    assert page.evaluate("window.sent") == ["/rides/5/intervals"]


def test_every_button_of_the_setup_page_is_big_enough_to_tap_on_a_phone(page: Page, live_server):
    page.set_viewport_size({"width": 360, "height": 740})
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=kk")
    # the words are in place before the 3D starts, and the buttons with them: a browser that cannot
    # draw 3D (a headless Firefox on CI) has them too
    expect(page.locator("#btnStart")).to_have_text(page.evaluate("TEXT.kk.start"))
    small = page.evaluate(
        """() => [...document.querySelectorAll('#menu .btn')].filter(b => b.offsetParent)
            .map(b => [b.id || b.textContent.trim(), b.getBoundingClientRect().height]).filter(([, h]) => h < 44)"""
    )
    assert small == [], small


def test_the_web_draws_as_it_always_has_with_no_choice_of_graphics(page: Page, live_server):
    # the graphics presets are the desktop app's (issue #618): the web stays on low, and offers no choice
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof quality === 'function'")
    assert page.evaluate("quality()") == "low"
    expect(page.locator("#qualityField")).to_be_hidden()
    # nor its graphics, the app's own (the maintainer, 2026-12-14): their section, Appearance since 2026-12-23, holds on
    # the web what the ride's screen shows
    expect(page.locator("#graphicsBox")).to_be_visible()
    expect(page.locator("#appLook")).to_be_hidden()


def test_a_device_without_3d_is_told_so_and_the_page_raises_nothing_more(page: Page, live_server):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    # a browser that cannot draw 3D, as a headless Firefox on CI cannot
    page.add_init_script(
        """(() => { const get = HTMLCanvasElement.prototype.getContext;
            HTMLCanvasElement.prototype.getContext = function (kind, ...rest) {
                return /webgl/.test(kind) ? null : get.call(this, kind, ...rest); }; })()"""
    )
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    # three.js draws with WebGL2 alone: the page names what the browser lacks
    expect(page.locator("#loading")).to_have_text(page.evaluate("TEXT.en['boot.noWebGL2']"))
    page.wait_for_timeout(1500)  # the fonts arrive after the failed start
    assert errors == [], errors


@pytest.mark.parametrize("old", [True, False])
def test_a_browser_too_old_for_three_js_is_told_so_and_one_that_lost_it_to_check_its_network(
    page: Page, live_server, old
):
    """three.js 0.187 is code read from Safari 16.4 on: an iPhone or an iPad left on iOS 15 could not read it, and was
    told to check its internet. A browser without the import maps that came in the same release is told it is too old;
    one with them whose three.js did not come, to check its network -- or, without WebGL2, what it lacks."""
    if old:
        page.add_init_script("delete HTMLScriptElement.supports")
    page.route("**/vendor/three/**", lambda route: route.abort())
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    told = "TEXT.en['boot.oldBrowser']" if old else "TEXT.en[webgl2() ? 'boot.noThree' : 'boot.noWebGL2']"
    expect(page.locator("#loading")).to_have_text(page.evaluate(told))


@pytest.mark.parametrize("why", ["taken", "lost"])
def test_a_page_that_could_not_start_names_the_script_that_did_not_run(page: Page, live_server, why):
    """A script the browser would not run, or did not get, leaves its names missing: the screen said which of them
    another script missed first, "Can't find variable: AVG_CHOICES", and a rider's letter told nothing more
    (2026-12-26). Another site's script broken before it, of which a page is told nothing, is not the one it names."""

    def with_theirs(route) -> None:
        came = route.fetch()
        theirs = '<script src="https://elsewhere.test/theirs.js"></script><script type="module"'
        route.fulfill(response=came, body=came.text().replace('<script type="module"', theirs, 1))

    page.route("**/virtual-ride.html*", with_theirs)
    page.route(
        "https://elsewhere.test/**", lambda route: route.fulfill(body="nothing.here", content_type="text/javascript")
    )
    if why == "taken":  # a name of the script's, as a browser's own script declares one
        page.add_init_script(
            "Object.defineProperty(window, 'boardAvg', { value: 1, writable: true, enumerable: true })"
        )
    else:
        page.route("**/js/board*.js", lambda route: route.abort())
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    if not page.evaluate("webgl2()"):
        pytest.skip("this browser cannot draw 3D, and the page says that")
    if why == "taken":
        expect(page.locator("#loading")).to_have_text(re.compile("^Could not start 3D: .*boardAvg.*; "))
    else:
        expect(page.locator("#loading")).to_have_text(page.evaluate("t('boot.noFile', { file: 'board.js' })"))


@pytest.mark.parametrize("lost", [["**/js/start*.js"], ["**/js/start*.js", "**/vendor/three/**"]], ids=["it", "both"])
def test_a_page_whose_last_script_did_not_come_does_not_load_for_ever(page: Page, live_server, lost: list[str]):
    # the one that starts the page and says why it could not: what is missing stands on the screen without it, told
    # before the page's own words are written there too, as the first script lost is, and in Firefox any
    for files in lost:
        page.route(files, lambda route: route.abort())
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    expect(page.locator("#loading")).to_have_text(re.compile(r"^(boot|start|start-at)\.js: not loaded$"))


# a guest's page asks who rides and the ready workouts (Training, issue #712); a member's, theirs too
_A_GUEST_ASKS = {"GET /api/v1/virtual-ride/me", "GET /api/v1/virtual-ride/training/ready"}
_A_MEMBER_ASKS = {
    *_A_GUEST_ASKS,
    "GET /api/v1/virtual-ride/records",
    "GET /api/v1/virtual-ride/rides?limit=30",
    "GET /api/v1/virtual-ride/settings",
    "GET /api/v1/virtual-ride/training/workouts",
    # the protocol the page speaks named, so a site leaves out of its answer what the page does not know (#723)
    f"POST /api/v1/virtual-ride/presence?protocol={protocol.CURRENT}",
}


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("member", [False, True])
def test_the_trainer_asks_the_site_only_what_a_ride_needs(page: Page, live_server, member: bool):
    if member:
        rider = User.objects.create_user(
            username="e2e_vr_asks", email="e2e_vr_asks@test.local", password="testpass123!", role=User.Role.PARTICIPANT
        )
        inject_session(page, live_server, rider)
    asked, sent = [], []

    def note(request):
        if (
            "/static/trainer/virtual-ride" in request.frame.url
            and request.url.startswith(live_server.url)
            and "/static/" not in request.url
        ):
            asked.append(f"{request.method} {request.url.removeprefix(live_server.url)}")
            if request.post_data:
                sent.append(json.loads(request.post_data))

    page.on("request", note)
    page.goto(f"{live_server.url}/en/virtual-ride/")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)  # the lobby reports itself once settled
    # the ride itself runs in the browser: a guest is only asked who they are, a member also gets their
    # records and settings and tells the lobby where they are -- in the fields the site takes, nothing more
    assert set(asked) <= (_A_MEMBER_ASKS if member else _A_GUEST_ASKS), asked
    assert all(set(body) <= set(PresenceIn.model_fields) for body in sent), sent
    ready = page.frame_locator("iframe.virtual-ride-frame").locator("html").evaluate("() => phase === 'menu'")
    if ready:  # a browser that draws 3D reaches the menu, and asks; one that cannot stops before asking
        assert "GET /api/v1/virtual-ride/me" in asked, asked


_RIDE_ALONE = ("text/ru.js", "text/kk.js", "text/en.js", "js/page.js", "js/track.js", "js/physics.js", "js/ride.js")


def _ride_alone(page: Page) -> list[str]:
    """The ride's own files in an empty page -- no scene, no HUD, no devices -- and a rider at a flat road's start."""
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_content("<!doctype html><title>ride</title>")
    for name in _RIDE_ALONE:
        page.add_script_tag(path=trainer_page.PAGE.parent / "virtual-ride" / name)
    page.evaluate(
        """() => {
            const L = 20000, origin = { lat: 0, lon: 0 };
            const T = { N: 2, X: [0, 0], Y: [800, 800], Z: [0, -L], D: [0, L], L, origin };
            T.TX = [0, 0]; T.TZ = [-1, -1]; // the way it runs at each point: north
            world = { T, S0: 20, FIN: L - 8, route: { id: 'flat' }, lms: [] };
            me = startRider(newRider('me', 0, 75, world.S0, 2)); Object.assign(me, { bike: 8, CdA: .3, Crr: .004 });
            phase = 'race';
        }"""
    )
    return errors


def test_the_ride_rides_without_the_page_the_scene_or_the_devices(page: Page):
    errors = _ride_alone(page)
    ridden = page.evaluate(
        """() => {
            const inp = { P: 200, cad: 85, mode: 'power', hr: 140, direct: false };
            for (let i = 1; i <= 3600; i++) stepRide(1 / 60, inp, i / 60);
            const st = me.stats;
            return { m: me.s - world.S0, t: st.t, points: me.track.length, beats: st.nHR, real: st.real };
        }"""
    )
    # a minute at 200 W: carried along the road, the track kept a point a second, the power meter counted as real
    assert ridden["m"] > 400 and ridden["t"] == pytest.approx(60) and ridden["points"] >= 59, ridden
    assert ridden["beats"] == 3600 and ridden["real"], ridden
    assert errors == [], errors


def test_a_rider_settles_where_the_power_meets_the_drag(page: Page):
    _ride_alone(page)
    v, rho, g = page.evaluate(
        """() => {
            const inp = { P: 200, cad: 85, mode: 'power', direct: false };
            for (let i = 1; i <= 240 * 60; i++) stepRide(1 / 60, inp, i / 60);
            return [me.v, me.rho, PHYS.g];
        }"""
    )
    # on the flat 200 W = v * (air rho * CdA * v^2 / 2 + rolling Crr * m * g): CdA .3, Crr .004, 75 + 8 kg
    assert v == pytest.approx(_settled(rho, 0.3, g), abs=0.01)


def _settled(rho: float, cda: float, g: float, tail: float = 0.0, power: float = 200.0) -> float:
    """The speed at which ``power`` W (200 unless said) meets the drag on the flat: rider and bike of 83 kg, Crr .004,
    the air dragging by the speed through it -- a wind of ``tail`` m/s behind the rider, ahead when below zero."""
    lo, hi = 0.0, 150.0
    for _ in range(60):
        mid, air = (lo + hi) / 2, (lo + hi) / 2 - tail
        lo, hi = (mid, hi) if mid * (rho * cda * air * abs(air) / 2 + 0.004 * 83 * g) < power else (lo, mid)
    return lo


def test_a_headwind_slows_the_rider_and_a_tailwind_carries_them(page: Page):
    """On the flat road north, 200 W in a wind of 5 m/s: from the north it is ahead of the rider, from the south
    behind them, from the east beside them, which the ride leaves out."""
    errors = _ride_alone(page)
    speeds, rho, g = page.evaluate(
        """() => {
            const inp = { P: 200, cad: 85, mode: 'power', direct: false };
            const speeds = [0, null, 180, 90].map(from => {
                rideWind = from === null ? null : { ms: 5, from }; me.v = 0; me.s = world.S0;
                for (let i = 1; i <= 240 * 60; i++) stepRide(1 / 60, inp, i / 60);
                return me.v;
            });
            return [speeds, me.rho, PHYS.g];
        }"""
    )
    ahead, still, behind, beside = speeds
    assert ahead == pytest.approx(_settled(rho, 0.3, g, tail=-5), abs=0.01)
    assert still == pytest.approx(_settled(rho, 0.3, g), abs=0.01)
    assert behind == pytest.approx(_settled(rho, 0.3, g, tail=5), abs=0.01)
    assert beside == pytest.approx(still, abs=0.01)
    assert errors == [], errors


def test_a_strong_tailwind_carries_the_rider_past_108_km_h_and_only_500_km_h_holds_them(page: Page):
    """(the maintainer, 2026-12-04) 5000 W in a tailwind of 30 m/s rode at 108 km/h, as without it: the speed was cut
    there since the trainer's first version. The drag holds a rider by itself; a safety net stays, at 500 km/h."""
    errors = _ride_alone(page)
    speeds, rho, g = page.evaluate(
        """() => {
            const inp = { P: 5000, cad: 85, mode: 'power', direct: false };
            const speeds = [[30, 240], [200, 30]].map(([ms, secs]) => {
                rideWind = { ms, from: 180 }; me.v = 0; me.s = world.S0;
                for (let i = 1; i <= secs * 60; i++) stepRide(1 / 60, inp, i / 60);
                return me.v;
            });
            return [speeds, me.rho, PHYS.g];
        }"""
    )
    strong, gale = speeds
    assert strong == pytest.approx(_settled(rho, 0.3, g, tail=30, power=5000), abs=0.01)
    assert strong * 3.6 > 150, strong
    assert gale * 3.6 == pytest.approx(500), gale
    assert errors == [], errors


def test_a_smart_trainer_is_told_the_wind_against_the_rider(page: Page):
    _ride_alone(page)
    winds = page.evaluate(
        f"""() => [0, 180].map(from => {{
            rideWind = {{ ms: 4, from }}; stepRide(1 / 60, {_STILL}, 0); return trainerDrag(me).wind;
        }})"""
    )
    # a headwind above zero, as ANT+ FE-C has it: on the road north the wind from the north is ahead
    assert winds == pytest.approx([4, -4])


_STILL = "{ P: 0, cad: 0, mode: 'power', direct: false }"


def test_the_air_thins_with_the_height_as_the_standard_atmosphere_has_it(page: Page):
    errors = _ride_alone(page)
    air = page.evaluate(
        f"""() => [0, 1000, 2000, 3000].map(h => {{
            world.T.Y = [h, h]; stepRide(1 / 60, {_STILL}, 0); return me.rho;
        }})"""
    )
    # the table of the International Standard Atmosphere (ISO 2533), kg/m3
    assert air == pytest.approx([1.2250, 1.1117, 1.0066, 0.9093], abs=5e-4)
    assert errors == [], errors


def test_a_rider_close_behind_another_rides_in_its_wake(page: Page):
    """As the on-site measurements have it (Spoelstra et al. 2020): 45 % of the drag saved in line 0.7 m behind the
    wheel, 1.3 points more for each 10 cm closer, 3.9 less for each 10 cm aside; nothing alongside, far behind,
    well aside, or for the one in front."""
    errors = _ride_alone(page)
    shares = page.evaluate(
        f"""() => {{
            globalThis.mpStepRemote = () => {{}};
            // riders of one size, as the measurements had them (another size: the test after the bot's below)
            const other = newRider('other', 0, 75, 0, 2); other.remote = true; other.CdA = me.CdA; bots = [other];
            // the bikes are 1.71 m long: their points 1.71 m apart leave no gap between the wheels
            const share = (gap, side) => {{
                other.s = me.s + 1.71 + gap; other.lane = me.lane + side;
                stepRide(1 / 60, {_STILL}, 0); return me.draft;
            }};
            return [share(.7, 0), share(.3, 0), share(.7, .1), share(-.5, 0),
                    share(4.5, 0), share(.7, 1.3), share(-4, 0)];
        }}"""
    )
    assert shares == pytest.approx([0.45, 0.502, 0.411, 0, 0, 0, 0], abs=1e-3)
    assert errors == [], errors


def test_in_a_wake_the_same_power_rides_faster(page: Page):
    errors = _ride_alone(page)
    v, rho, g = page.evaluate(
        """() => {
            // a live rider who keeps 0.7 m ahead of the wheel, in line: 45 % of the air drag saved
            globalThis.mpStepRemote = b => { b.s = me.s + 1.71 + .7; };
            const ahead = newRider('ahead', 0, 75, me.s + 2.41, me.lane); ahead.remote = true; ahead.CdA = me.CdA;
            bots = [ahead];
            const inp = { P: 200, cad: 85, mode: 'power', direct: false };
            for (let i = 1; i <= 240 * 60; i++) stepRide(1 / 60, inp, i / 60);
            return [me.v, me.rho, PHYS.g];
        }"""
    )
    assert v == pytest.approx(_settled(rho, 0.3 * 0.55, g), abs=0.01)
    assert v > _settled(rho, 0.3, g) + 1
    assert errors == [], errors


def test_a_bot_behind_the_rider_rides_in_the_riders_wake(page: Page):
    errors = _ride_alone(page)
    share = page.evaluate(
        f"""() => {{
            const bot = newRider('bot', 0, 70, me.s - 1.71 - .7, me.lane);
            Object.assign(bot, {{ ch: {{ style: 'rouleur' }}, wkg: 3, seed: 1, CdA: me.CdA }}); bots = [bot];
            stepRide(1 / 60, {_STILL}, 0); return bot.draft;
        }}"""
    )
    assert share == pytest.approx(0.45, abs=1e-3)
    assert errors == [], errors


def test_whom_a_rider_hides_behind_changes_the_wake(page: Page):
    """45 % of the drag saved 0.7 m behind a rider of one's own size; more behind a bigger one, less behind a
    smaller one, by the square root of their drag areas and within 0.8 to 1.2 of it."""
    errors = _ride_alone(page)
    shares = page.evaluate(
        f"""() => {{
            globalThis.mpStepRemote = () => {{}};
            me.CdA = .32;
            const ahead = newRider('ahead', 0, 75, me.s + 1.71 + .7, me.lane); ahead.remote = true; bots = [ahead];
            const behind = cda => {{ ahead.CdA = cda; stepRide(1 / 60, {_STILL}, 0); return me.draft; }};
            // one's own size; a small rider on a TT bike; a big one on an MTB; a tiny one and a huge one
            return [behind(.32), behind(.22), behind(.45), behind(.1), behind(1)];
        }}"""
    )
    assert shares == pytest.approx([0.45, 0.373, 0.534, 0.36, 0.54], abs=1e-3)
    assert errors == [], errors


def _trainer_answering(page: Page) -> None:
    """A smart trainer that takes every command, answered as FTMS answers; what it is sent is in `sent`."""
    for name in ("js/i18n.js", "js/bluetooth.js"):
        page.add_script_tag(path=trainer_page.PAGE.parent / "virtual-ride" / name)
    page.evaluate(
        """() => {
            globalThis.settings = { difficulty: 50, difficultyExact: 55 }; globalThis.sent = [];
            const trainer = new BLEDev({ name: 'trainer' });
            trainer.ctrl = true; trainer.roles.add('trainer'); trainer.status = 'online';
            trainer.write = async bytes => {
                sent.push(bytes);
                setTimeout(() => trainer.onCtrl(new DataView(new Uint8Array([0x80, bytes[0], 1]).buffer)), 0);
            };
            Sensors.devs.push(trainer);
        }"""
    )


def test_a_smart_trainer_is_set_to_the_riders_own_drag(page: Page):
    errors = _ride_alone(page)
    _trainer_answering(page)
    sent, rho = page.evaluate(
        f"""() => {{
            stepRide(1 / 60, {_STILL}, 0);
            Object.assign(me, {{ CdA: .35, Crr: .0058 }});
            Trainer.update(10, 6, me);
            return [sent, me.rho];
        }}"""
    )
    # 6 % at a difficulty of 55 % is 3.3 % (330 in 0.01 %); then the rider's own rolling resistance (in 0.0001)
    # and wind resistance CdA x the air's density at their height (in 0.01 kg/m), not a trainer's defaults
    assert sent == [[0x11, 0, 0, 330 & 255, 330 >> 8, 58, round(0.35 * rho * 100)]], sent
    assert errors == [], errors


def test_the_trainer_s_difficulty_leaves_the_speed_to_the_route_s_own_grade(page: Page):
    """The difficulty scales what a smart trainer puts in the legs (the test above: 6 % at 55 % of it is 3.3 %); the
    speed on the screen comes from the route's own grade and the power, whatever it is set to."""
    errors = _ride_alone(page)
    ridden = page.evaluate(
        """() => [0, 50, 100].map(difficulty => {
            globalThis.settings = { difficulty };
            // a 6 % climb, a minute at 250 W from a standstill
            world.T.Y = [800, 800 + .06 * world.T.L]; me.v = 0; me.s = world.S0;
            const inp = { P: 250, cad: 85, mode: 'power', direct: false };
            for (let i = 1; i <= 60 * 60; i++) stepRide(1 / 60, inp, i / 60);
            return [me.v, me.s - world.S0];
        })"""
    )
    assert ridden[0] == ridden[1] == ridden[2], ridden
    assert ridden[0][0] > 1, ridden  # carried up the climb, not stood still
    assert errors == [], errors


def test_a_smart_trainer_is_told_the_lighter_drag_of_a_wake_at_once(page: Page):
    errors = _ride_alone(page)
    _trainer_answering(page)
    sent, rho = page.evaluate(
        f"""async () => {{
            globalThis.mpStepRemote = () => {{}};
            const ahead = newRider('ahead', 0, 75, me.s + 1.71 + .7, me.lane); ahead.remote = true; bots = [ahead];
            Object.assign(me, {{ CdA: .35, Crr: .0058 }}); ahead.CdA = me.CdA;
            const at = async t => {{
                stepRide(1 / 60, {_STILL}, 0); Trainer.update(t, 6, me);
                await new Promise(done => setTimeout(done, 50));
            }};
            await at(10);                    // in the wake
            ahead.s += 10; await at(11.5);   // left behind: told within the second, the grade the same
            await at(13);                    // nothing changed: nothing sent
            return [sent, me.rho];
        }}"""
    )
    wake, alone = round(0.35 * (1 - 0.45) * rho * 100), round(0.35 * rho * 100)
    assert sent == [[0x11, 0, 0, 330 & 255, 330 >> 8, 58, cw] for cw in (wake, alone)], sent
    assert errors == [], errors


def test_a_cadence_sensor_alone_rides_by_the_physics_unless_the_gears_speed_is_chosen(page: Page):
    """Races and free rides take the physics by default; a step of the own plan by gears keeps the gear's speed."""
    errors = _ride_alone(page)
    page.add_script_tag(path=trainer_page.PAGE.parent / "virtual-ride" / "js" / "input.js")
    direct = page.evaluate(
        """() => {
            const none = () => null;
            globalThis.Sensors = { mode: () => 'cadence', crank: () => 90, power: none, wheel: none, hr: none };
            globalThis.gearTeeth = () => [50, 17]; globalThis.gearF = 2; globalThis.gearR = 6;
            globalThis.bikeF = () => [50, 34]; globalThis.bikeR = () => Array(10).fill(17); // as gearTeeth
            globalThis.gearOfPoint = none; // no shifter's gear: js/gears.js's, as gearTeeth is
            const by = cadSpeed => {
                globalThis.settings = { circ: 2105, trainer: 'fluid', cadSpeed }; return readInput().direct;
            };
            const ride = [by(undefined), by('physics'), by('direct')];
            Work.start([{ f: 2, r: 6, cad: 90, min: 5 }], null); Work.update(.1, 90, 'cadence', 0);
            return { ride, plan: [by(undefined), by('physics'), by('direct')] };
        }"""
    )
    assert direct == {"ride": [False, False, True], "plan": [True, True, True]}, direct
    assert errors == [], errors


def test_a_smart_trainer_that_answers_each_command_is_given_the_grade(page: Page):
    errors = _ride_alone(page)
    for name in ("js/i18n.js", "js/bluetooth.js"):
        page.add_script_tag(path=trainer_page.PAGE.parent / "virtual-ride" / name)
    written = page.evaluate(
        """async () => {
            globalThis.settings = { difficulty: 100 };
            globalThis.toast = () => {}; globalThis.updateModeUI = () => {};
            globalThis.saveSettings = () => {}; // the menu's: the devices keep what they give with the settings
            // as FTMS asks: each control point command is answered by an indication a moment later, and a
            // command written before the last one is answered is refused (Procedure Already In Progress)
            const written = [], point = { listeners: [], busy: false,
                addEventListener(name, fn) { this.listeners.push(fn); },
                async startNotifications() {},
                async writeValueWithResponse(data) {
                    const bytes = Array.from(data);
                    if (this.busy) {
                        written.push(['refused', ...bytes]);
                        throw new Error('Procedure Already In Progress');
                    }
                    written.push(bytes); this.busy = true;
                    setTimeout(() => {
                        this.busy = false;
                        const value = new DataView(new Uint8Array([0x80, bytes[0], 1]).buffer);
                        this.listeners.forEach(fn => fn({ target: { value } }));
                    }, 50);
                } };
            const bikeData = { addEventListener() {}, async startNotifications() {} };
            const ftms = { async getCharacteristic(uuid) { return parseInt(uuid, 16) === 0x2AD9 ? point : bikeData; } };
            const server = {
                async getPrimaryService(uuid) {
                    if (parseInt(uuid, 16) === 0x1826) return ftms; throw new Error('none'); }
            };
            const gatt = { async connect() { return server; } };
            const trainer = new BLEDev({ name: 'trainer', addEventListener() {}, gatt });
            Sensors.devs.push(trainer);
            await trainer.connect();
            Trainer.update(10, 4, me);
            await new Promise(done => setTimeout(done, 300));
            return { written, ctrl: trainer.ctrl, sent: Trainer.sent };
        }"""
    )
    # control is asked for, then the start, each after the last was answered; then the route's 4 % goes out
    assert [bytes[:5] for bytes in written["written"]] == [[0x00], [0x07], [0x11, 0, 0, 400 & 255, 400 >> 8]], written
    assert written["ctrl"] and written["sent"] == 4, written
    assert errors == [], errors


def test_a_smart_trainer_that_takes_back_control_is_asked_once_then_left_alone(page: Page):
    errors = _ride_alone(page)
    for name in ("js/i18n.js", "js/bluetooth.js"):
        page.add_script_tag(path=trainer_page.PAGE.parent / "virtual-ride" / name)
    asked = page.evaluate(
        """async () => {
            globalThis.settings = { difficulty: 100 };
            globalThis.toast = () => {}; globalThis.updateModeUI = () => {};
            globalThis.saveSettings = () => {}; // the menu's: the devices keep what they give with the settings
            // another app took the trainer: every command is answered "control not permitted" (5)
            const trainer = new BLEDev({ name: 'trainer' }), written = [];
            trainer.ctrl = true; trainer.roles.add('trainer'); trainer.status = 'online';
            trainer.write = async bytes => {
                written.push(bytes[0]);
                setTimeout(() => trainer.onCtrl(new DataView(new Uint8Array([0x80, bytes[0], 5]).buffer)), 10);
            };
            Sensors.devs.push(trainer);
            for (let t = 10; t < 15; t++) {
                Trainer.update(t, 4, me);
                await new Promise(done => setTimeout(done, 100));
            }
            return { written, ctrl: trainer.ctrl, sent: Trainer.sent };
        }"""
    )
    # the grade, refused; control asked for once, refused; then nothing more is written to that trainer
    assert asked == {"written": [0x11, 0x00], "ctrl": False, "sent": None}, asked
    assert errors == [], errors


def test_a_smart_trainer_that_never_answers_is_driven_all_the_same(page: Page):
    page.clock.install()
    errors = _ride_alone(page)
    for name in ("js/i18n.js", "js/bluetooth.js"):
        page.add_script_tag(path=trainer_page.PAGE.parent / "virtual-ride" / name)
    page.evaluate(
        """() => {
            globalThis.settings = { difficulty: 100 };
            globalThis.toast = () => {}; globalThis.updateModeUI = () => {};
            globalThis.saveSettings = () => {}; // the menu's: the devices keep what they give with the settings
            // a trainer that takes every command and never indicates an answer, as some do
            const written = [], point = { addEventListener() {}, async startNotifications() {},
                async writeValueWithResponse(data) { written.push(data[0]); } };
            const bikeData = { addEventListener() {}, async startNotifications() {} };
            const ftms = { async getCharacteristic(uuid) { return parseInt(uuid, 16) === 0x2AD9 ? point : bikeData; } };
            const server = {
                async getPrimaryService(uuid) { if (parseInt(uuid, 16) === 0x1826) return ftms; throw new Error('-'); }
            };
            const gatt = { async connect() { return server; } };
            const trainer = new BLEDev({ name: 'trainer', addEventListener() {}, gatt });
            Sensors.devs.push(trainer);
            globalThis.silent = { written, trainer };
            trainer.connect();
        }"""
    )
    wait = 2000  # how long a command is given its answer: js/bluetooth.js CONTROL_ANSWER_MS
    page.clock.run_for(wait // 2)
    assert page.evaluate("() => silent.written") == [0x00], "the start went out before the request was answered"
    # each unanswered command is given its time, then the next goes out: the start, then the route's grade
    page.clock.run_for(wait // 2 + 100)
    page.clock.run_for(wait + 100)
    page.evaluate("() => Trainer.update(10, 4, me)")
    page.clock.run_for(wait + 100)
    state = page.evaluate("() => ({ written: silent.written, ctrl: silent.trainer.ctrl, sent: Trainer.sent })")
    assert state == {"written": [0x00, 0x07, 0x11], "ctrl": True, "sent": 4}, state
    assert errors == [], errors


def test_a_trainer_that_does_not_ride_the_route_says_why(page: Page):
    errors = _ride_alone(page)
    for name in ("js/i18n.js", "js/bluetooth.js"):
        page.add_script_tag(path=trainer_page.PAGE.parent / "virtual-ride" / name)
    troubles = page.evaluate(
        """async () => {
            globalThis.settings = { difficulty: 100 };
            globalThis.toast = () => {}; globalThis.updateModeUI = () => {};
            globalThis.saveSettings = () => {}; // the menu's: the devices keep what they give with the settings
            // a trainer under control that answers the grade with `code`, as FTMS answers: 3 is Invalid Parameter
            let code = 3;
            const trainer = new BLEDev({ name: 'trainer' });
            trainer.ctrl = true; trainer.status = 'online'; trainer.roles.add('trainer'); trainer.cpt = {};
            trainer.write = async bytes => {
                setTimeout(() => trainer.onCtrl(new DataView(new Uint8Array([0x80, bytes[0], code]).buffer)), 0);
            };
            const settle = () => new Promise(done => setTimeout(done, 50)), troubles = [Trainer.trouble()];
            Sensors.devs.push(trainer);
            Trainer.update(10, 4, me); await settle(); troubles.push(Trainer.trouble());
            code = 1; Trainer.update(11, 4, me); await settle(); troubles.push(Trainer.trouble());
            trainer.ctrl = false; troubles.push(Trainer.trouble());
            trainer.status = 'reconnecting'; troubles.push(Trainer.trouble());
            return troubles;
        }"""
    )
    # none connected; the grade refused; taken; control gone to another app; away for a moment (said as lost)
    assert troubles == [None, "refused", None, "control", None], troubles
    assert errors == [], errors


def test_a_bike_that_only_sends_its_data_is_not_said_to_be_off_the_route(page: Page):
    errors = _ride_alone(page)
    for name in ("js/i18n.js", "js/bluetooth.js"):
        page.add_script_tag(path=trainer_page.PAGE.parent / "virtual-ride" / name)
    state = page.evaluate(
        """async () => {
            globalThis.settings = { difficulty: 100 };
            globalThis.toast = () => {}; globalThis.updateModeUI = () => {};
            globalThis.saveSettings = () => {}; // the menu's: the devices keep what they give with the settings
            // FTMS bike data and no control point: a spin bike whose resistance is a knob
            const bikeData = { addEventListener() {}, async startNotifications() {} };
            const ftms = {
                async getCharacteristic(uuid) {
                    if (parseInt(uuid, 16) === 0x2AD2) return bikeData; throw new Error('-'); } };
            const server = {
                async getPrimaryService(uuid) {
                    if (parseInt(uuid, 16) === 0x1826) return ftms; throw new Error('-'); } };
            const gatt = { async connect() { return server; } };
            const bike = new BLEDev({ name: 'bike', addEventListener() {}, gatt });
            Sensors.devs.push(bike); await bike.connect();
            return { trainer: bike.roles.has('trainer'), ctrl: bike.ctrl, trouble: Trainer.trouble() };
        }"""
    )
    # ridden by its power, not driven, and nothing to put right: no warning
    assert state == {"trainer": True, "ctrl": False, "trouble": None}, state
    assert errors == [], errors


def test_a_trainer_whose_control_point_is_missed_on_a_reconnect_is_still_warned(page: Page):
    errors = _ride_alone(page)
    for name in ("js/i18n.js", "js/bluetooth.js"):
        page.add_script_tag(path=trainer_page.PAGE.parent / "virtual-ride" / name)
    troubles = page.evaluate(
        """async () => {
            globalThis.settings = { difficulty: 100 };
            globalThis.toast = () => {}; globalThis.updateModeUI = () => {};
            globalThis.saveSettings = () => {}; // the menu's: the devices keep what they give with the settings
            // a trainer whose control point answers every command, until a connection misses it
            let found = true;
            const point = { listeners: [], addEventListener(name, fn) { this.listeners.push(fn); },
                async startNotifications() {},
                async writeValueWithResponse(data) {
                    const value = new DataView(new Uint8Array([0x80, data[0], 1]).buffer);
                    setTimeout(() => this.listeners.forEach(fn => fn({ target: { value } })), 0);
                } };
            const bikeData = { addEventListener() {}, async startNotifications() {} };
            const ftms = { async getCharacteristic(uuid) {
                if (parseInt(uuid, 16) === 0x2AD9 && found) return point;
                if (parseInt(uuid, 16) === 0x2AD2) return bikeData; throw new Error('-'); } };
            const server = {
                async getPrimaryService(uuid) {
                    if (parseInt(uuid, 16) === 0x1826) return ftms; throw new Error('-'); } };
            const gatt = { async connect() { return server; } };
            const trainer = new BLEDev({ name: 'trainer', addEventListener() {}, gatt });
            Sensors.devs.push(trainer); await trainer.connect();
            const troubles = [Trainer.trouble()];
            found = false; await trainer.connect(); troubles.push(Trainer.trouble());
            return troubles;
        }"""
    )
    # under control; then connected again without its control point: not driven, and said so
    assert troubles == [None, "control"], troubles
    assert errors == [], errors


def test_a_refusal_is_the_connection_s_that_made_it(page: Page):
    errors = _ride_alone(page)
    for name in ("js/i18n.js", "js/bluetooth.js"):
        page.add_script_tag(path=trainer_page.PAGE.parent / "virtual-ride" / name)
    troubles = page.evaluate(
        """async () => {
            globalThis.settings = { difficulty: 100 };
            globalThis.toast = () => {}; globalThis.updateModeUI = () => {};
            globalThis.saveSettings = () => {}; // the menu's: the devices keep what they give with the settings
            // a trainer that gives control and starts, and answers the grade with `code` (3: Invalid Parameter)
            const trainerAnswering = code => {
                const point = { listeners: [], addEventListener(name, fn) { this.listeners.push(fn); },
                    async startNotifications() {},
                    async writeValueWithResponse(data) {
                        const op = data[0], answer = op === 0x11 ? code : 1;
                        const value = new DataView(new Uint8Array([0x80, op, answer]).buffer);
                        setTimeout(() => this.listeners.forEach(fn => fn({ target: { value } })), 0);
                    } };
                const bikeData = { addEventListener() {}, async startNotifications() {} };
                const ftms = { async getCharacteristic(uuid) {
                    if (parseInt(uuid, 16) === 0x2AD9) return point;
                    if (parseInt(uuid, 16) === 0x2AD2) return bikeData; throw new Error('-'); } };
                const server = {
                    async getPrimaryService(uuid) {
                        if (parseInt(uuid, 16) === 0x1826) return ftms; throw new Error('-'); } };
                const gatt = { async connect() { return server; } };
                return new BLEDev({ name: 'trainer', addEventListener() {}, gatt });
            };
            const settle = () => new Promise(done => setTimeout(done, 50)), troubles = [];
            const first = trainerAnswering(3); Sensors.devs.push(first); await first.connect();
            Trainer.update(10, 4, me); await settle(); troubles.push(Trainer.trouble());
            await first.connect(); troubles.push(Trainer.trouble());
            Sensors.devs = [trainerAnswering(1)]; await Sensors.devs[0].connect(); troubles.push(Trainer.trouble());
            return troubles;
        }"""
    )
    # the grade refused; the same trainer connected again, and another one, have refused nothing yet
    assert troubles == ["refused", None, None], troubles
    assert errors == [], errors


def test_a_trainer_that_holds_a_workout_s_power_is_not_said_to_be_off_the_route(page: Page):
    errors = _ride_alone(page)
    for name in ("js/i18n.js", "js/bluetooth.js"):
        page.add_script_tag(path=trainer_page.PAGE.parent / "virtual-ride" / name)
    troubles = page.evaluate(
        """async () => {
            globalThis.settings = { difficulty: 100 };
            globalThis.toast = () => {}; globalThis.updateModeUI = () => {};
            globalThis.saveSettings = () => {}; // the menu's: the devices keep what they give with the settings
            // a trainer that holds a power (FTMS Set Target Power) and refuses the grade (Invalid Parameter)
            const trainer = new BLEDev({ name: 'trainer' });
            trainer.ctrl = true; trainer.status = 'online'; trainer.roles.add('trainer'); trainer.cpt = {};
            trainer.ergRange = [0, 2000];
            trainer.write = async bytes => {
                const code = bytes[0] === 0x05 ? 1 : 3;
                setTimeout(() => trainer.onCtrl(new DataView(new Uint8Array([0x80, bytes[0], code]).buffer)), 0);
            };
            Sensors.devs.push(trainer);
            const settle = () => new Promise(done => setTimeout(done, 50)), troubles = [];
            Trainer.update(10, 4, me, null); await settle(); troubles.push(Trainer.trouble());
            Trainer.update(11, 4, me, 200); await settle(); troubles.push(Trainer.trouble());
            Trainer.update(12, 4, me, null); await settle(); troubles.push(Trainer.trouble());
            return troubles;
        }"""
    )
    # the grade refused; a workout step's 200 W held, as the rider asked; the grade refused again
    assert troubles == ["refused", None, "refused"], troubles
    assert errors == [], errors


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_a_ride_on_a_trainer_that_gave_no_control_says_so_in_words(page: Page, live_server, lang: str):
    """The small "gradient" in place of "trainer 2 %" was all a rider was told, and they pedalled a resistance that
    was not the route's."""
    _trainer_in_its_menu(page, live_server, lang)
    page.evaluate(
        """() => {
            // a trainer that sends its power but gave its control to another app; a race alone, which has no
            // message of its own at the start (a free ride says how to end it 5 s in)
            const trainer = new BLEDev({ name: 'trainer' });
            trainer.status = 'online'; trainer.cpt = {}; trainer.roles.add('trainer'); trainer.roles.add('power');
            Sensors.devs.push(trainer); settings.mode = 'race'; $('#bots').value = '0'; startRace();
        }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("drawFrame(200)")  # the HUD is drawn every tenth of a second
    line, said = page.evaluate("[t('hud.trainerIdle'), t('bt.trainerNoCtrl')]")
    expect(page.locator("#hudTrainer")).to_be_visible()
    expect(page.locator("#hudTrainer")).to_have_text(line)
    expect(page.locator("#toast")).to_have_text(said)
    # within its card, in every language: nothing cut off or spilling over
    fits = page.evaluate(
        """() => { const el = document.querySelector('#hudTrainer'), box = el.getBoundingClientRect(),
            card = el.closest('.mapcard').getBoundingClientRect();
            return el.scrollWidth <= el.clientWidth && box.right <= card.right; }"""
    )
    assert fits
    # readable over the lightest sky: the scene is drawn on a canvas no contrast reading sees, so a white page stands
    # under the see-through card for it (amber letters on the card read at 2:1 there; dark ink on amber at 8:1)
    page.evaluate("() => { document.documentElement.style.background = document.body.style.background = '#fff'; }")
    assert contrast.legibility(page.locator("#hudTrainer")) >= 4.5
    # given control again and riding the route, the line goes
    page.evaluate("() => { Sensors.trainer().ctrl = true; Trainer.sent = 0; drawFrame(200); }")
    expect(page.locator("#hudTrainer")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_the_street_ridden_is_named_under_the_map(page: Page, live_server, lang: str):
    """The street a rider is on, under the map in the page's language: the Central loop starts on Seifullin Avenue
    and turns onto Abay, Dostyk, Al-Farabi and Seifullin again; where the map names no street, nothing is said."""
    _trainer_in_its_menu(page, live_server, lang)
    page.evaluate("() => { pickRoute('center'); settings.mode = 'race'; $('#bots').value = '0'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    shown = page.evaluate(
        """() => world.T.streets.map((st, k, all) => {
            phase = 'race'; me.s = (st.s + (k + 1 < all.length ? all[k + 1].s : world.T.L)) / 2; drawFrame(200);
            const el = document.querySelector('#hudStreet'), box = el.getBoundingClientRect();
            const card = el.closest('.mapcard').getBoundingClientRect();
            return [st.n[LANG], el.textContent, box.right <= card.right && box.bottom <= card.bottom];
        })"""
    )
    assert len(shown) == 5 and all(name and name == text and inside for name, text, inside in shown), shown
    hidden = page.evaluate(
        "() => { world.T.streets = [{ s: 0, n: null }]; drawFrame(200); return $('#hudStreet').matches('.hidden'); }"
    )
    assert hidden


@pytest.mark.django_db(transaction=True)
def test_each_ride_on_a_trainer_without_control_says_why_once(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => {
            // a race alone: no message of its own at the start to stand in for the one looked for
            const trainer = new BLEDev({ name: 'trainer' });
            trainer.status = 'online'; trainer.cpt = {}; trainer.roles.add('trainer'); trainer.roles.add('power');
            Sensors.devs.push(trainer); settings.mode = 'race'; $('#bots').value = '0'; startRace();
        }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    said = page.evaluate("t('bt.trainerNoCtrl')")
    page.evaluate("drawFrame(200)")
    expect(page.locator("#toast")).to_have_text(said)
    # once: the frames after it leave another message in its place
    page.evaluate("() => { toast('another', 3); drawFrame(200); }")
    expect(page.locator("#toast")).to_have_text("another")
    # the next ride says it again, once the message on screen is gone rather than over it
    page.evaluate("() => { startMenu(); startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { toast('another', 3); drawFrame(200); }")
    expect(page.locator("#toast")).to_have_text("another")
    page.evaluate("() => { for (let i = 0; i < 7; i++) drawFrame(500); }")
    expect(page.locator("#toast")).to_have_text(said)


@pytest.mark.django_db(transaction=True)
def test_a_trainer_whose_refusals_come_and_go_is_said_once_a_ride(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => {
            const trainer = new BLEDev({ name: 'trainer' });
            trainer.status = 'online'; trainer.ctrl = true; trainer.cpt = {};
            trainer.roles.add('trainer'); trainer.roles.add('power');
            Sensors.devs.push(trainer); settings.mode = 'free'; startRace();
        }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    said = page.evaluate(
        """() => {
            const said = [], trainer = Sensors.trainer(), was = toast;
            toast = (text, d) => { said.push(text); was(text, d); };
            // a trainer that refuses some grades and takes others: its refusal comes and goes
            for (const refused of [true, false, true, false, true]) {
                trainer.refused = refused;
                for (let i = 0; i < 20; i++) drawFrame(500); // ten seconds: any message on screen is gone
            }
            toast = was;
            return said.filter(text => text === t('dev.refusedGrade')).length;
        }"""
    )
    assert said == 1, said


def test_a_grade_sent_before_the_trainer_reconnected_is_not_counted_as_on_it(page: Page):
    errors = _ride_alone(page)
    for name in ("js/i18n.js", "js/bluetooth.js"):
        page.add_script_tag(path=trainer_page.PAGE.parent / "virtual-ride" / name)
    sent = page.evaluate(
        """async () => {
            globalThis.settings = { difficulty: 100 };
            globalThis.toast = () => {}; globalThis.updateModeUI = () => {};
            globalThis.saveSettings = () => {}; // the menu's: the devices keep what they give with the settings
            // the link drops while the trainer has not answered the grade; the device comes back and answers
            const point = { listeners: [], answers: false,
                addEventListener(name, fn) { this.listeners.push(fn); },
                async startNotifications() {},
                async writeValueWithResponse(data) {
                    if (!this.answers) return;
                    const value = new DataView(new Uint8Array([0x80, data[0], 1]).buffer);
                    setTimeout(() => this.listeners.forEach(fn => fn({ target: { value } })), 10);
                } };
            const bikeData = { addEventListener() {}, async startNotifications() {} };
            const ftms = { async getCharacteristic(uuid) { return parseInt(uuid, 16) === 0x2AD9 ? point : bikeData; } };
            const server = {
                async getPrimaryService(uuid) { if (parseInt(uuid, 16) === 0x1826) return ftms; throw new Error('-'); }
            };
            const gatt = { async connect() { return server; } };
            const trainer = new BLEDev({ name: 'trainer', addEventListener() {}, gatt });
            trainer.ctrl = true; trainer.cpt = point; trainer.roles.add('trainer'); trainer.status = 'online';
            Sensors.devs.push(trainer);
            Trainer.update(10, 4, me);
            point.answers = true;
            await trainer.connect(); Trainer.sent = null; // as the reconnection does
            await new Promise(done => setTimeout(done, 2300)); // past the 2 s a command waits for its answer
            return Trainer.sent;
        }"""
    )
    # the trainer that came back has not been told the 4 %, so the ride will tell it
    assert sent is None, sent
    assert errors == [], errors


def test_the_ride_keeps_real_time_on_a_device_that_draws_a_few_frames_a_second(page: Page):
    _ride_alone(page)
    ridden = page.evaluate(
        """() => {
            const inp = { P: 200, cad: 85, mode: 'power', direct: false }, ride = fps => {
                me = startRider(newRider('me', 0, 75, world.S0, 2)); Object.assign(me, { bike: 8, CdA: .3, Crr: .004 });
                raceT = 0;
                for (let i = 1; i <= 120 * fps; i++) advanceRide(1 / fps, inp, i / fps);
                return [me.s - world.S0, raceT];
            };
            return [ride(60), ride(4)];
        }"""
    )
    # two minutes at 200 W, drawn 60 times a second and 4: two minutes ridden either way, and the same road
    (fast, fast_time), (slow, slow_time) = ridden
    assert fast_time == pytest.approx(120) and slow_time == pytest.approx(120), ridden
    assert slow == pytest.approx(fast, rel=0.005), ridden


def test_an_hour_ridden_is_an_hour_of_seconds_however_its_page_draws(page: Page):
    """Each second of the power's log was begun anew after the frame that ran over the last one's end, by half a frame
    as a rule: 1:00:09 at 60 frames a second left some 3580 of them, and no best hour, which takes 3600 (issue #827).
    An hour to the second has 3600 too: its thirtieths add up a hair short of whole seconds (review)."""
    _ride_alone(page)
    kept = page.evaluate(
        """() => [[60.5, 3609], [7.5, 3609], [30, 3600]].map(([fps, lasts]) => {
            me = startRider(newRider('me', 0, 75, world.S0, 2)); Object.assign(me, { bike: 8, CdA: .3, Crr: .004 });
            raceT = 0;
            const inp = { cad: 85, mode: 'power', direct: false }, log = me.powerLog;
            for (let i = 1; i < lasts * fps + 1; i++) advanceRide(1 / fps, { ...inp, P: i % 2 ? 274 : 300 }, i / fps);
            return [log.length, me.track.length, Math.round(log.reduce((sum, w) => sum + w, 0) / log.length)];
        })"""
    )
    assert kept == [[3609, 3609, 287], [3609, 3609, 287], [3600, 3600, 287]], kept


# The page's clock and frames in the test's hands: drawFrame(ms) draws one frame ms later.
_FRAMES = """(() => {
    let now = 1000; const frames = [];
    performance.now = () => now;
    window.requestAnimationFrame = callback => frames.push(callback);
    window.drawFrame = ms => { now += ms; frames.splice(0).forEach(callback => callback(now)); };
    window.takeTime = ms => { now += ms; };
})()"""


# The trainer's frame on a 320 px phone: the site page's margins leave it 296 px.
_PHONE_FRAME: ViewportSize = {"width": 296, "height": 700}
# How far the setup scrolls sideways, and what sticks out of it, named for a failure's message.
_SIDEWAYS = """() => {
  const setup = document.querySelector('.setup'), edge = setup.getBoundingClientRect();
  const out = [...setup.querySelectorAll('*')].filter(e => {
    const r = e.getBoundingClientRect();
    return r.width > 0 && (r.right > edge.right + 0.5 || r.left < edge.left - 0.5);
  }).map(e => e.tagName + '#' + e.id + '.' + e.className + ' ' + Math.round(e.getBoundingClientRect().right));
  return [setup.scrollWidth, setup.clientWidth, out.slice(0, 5)];
}"""


# the gear steps the page's own plan offered before Training (training/own_plan.py EXAMPLE): a ride's steps by gears
GEAR_PLAN = [
    {"f": 1, "r": 1, "cad": 80, "min": 5}, {"f": 1, "r": 2, "cad": 80, "min": 5}, {"f": 1, "r": 3, "cad": 85, "min": 5},
    {"f": 1, "r": 4, "cad": 85, "min": 5}, {"f": 2, "r": 3, "cad": 90, "min": 3}, {"f": 1, "r": 1, "cad": 75, "min": 5},
]  # fmt: skip


def _ride_plan(page: Page, steps=None, name: str = "Plan") -> None:
    """A plan ride's workout picked as the plan screen picks one (Training, issue #712): a ready workout of these steps,
    the gear plan's by default -- the own plan by gears left the ride for Training."""
    page.evaluate(
        """({ steps, name }) => {
            Train.ready = [{ id: 1, group: 'base', order: 1, name: { ru: name, kk: name, en: name }, steps,
                             needs_ftp: false, ftp_w: null }];
            settings.planPick = { src: 'ready', id: 1 };
        }""",
        {"steps": steps if steps is not None else GEAR_PLAN, "name": name},
    )


def _surroundings(page: Page) -> None:
    """Every route's heavy surroundings there: some come in a file beside their map's, as their ride starts."""
    page.evaluate("() => Promise.all(ROUTES.map(surroundingsOf))")


@pytest.mark.django_db(transaction=True)
def test_this_browser_builds_the_world_of_every_route(page: Page, live_server):
    # what stands in each is checked in one browser alone (the tests marked scenes): here, that every one builds them
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    _surroundings(page)
    bare = page.evaluate("""() => {
      if (!scene) { // a browser without 3D builds them all the same
        scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
      }
      const landless = r => { buildWorld(r); return !scenery.children.some(m => m.name === 'land'); };
      return ROUTES.filter(landless).map(r => r.id);
    }""")
    assert not bare, bare


def came_to_its_menu(trainer: Page | Frame | Locator) -> None:
    """The trainer's page started. A browser that draws no 3D, as a headless Firefox on CI, is let off; in any other the
    test fails with the words the page left on the screen: let off too, a page that started nowhere passed every test
    of it unseen (review of a rider's Bluefy, 2026-12-26)."""
    if trainer.evaluate("() => typeof phase !== 'undefined' && phase === 'menu'"):
        return
    if not trainer.evaluate("() => !!document.createElement('canvas').getContext('webgl2')"):
        pytest.skip("this browser cannot draw 3D, so no ride starts in it")
    pytest.fail("the ride did not start: " + trainer.evaluate("() => document.getElementById('loading').textContent"))


def _trainer_in_its_menu(page: Page, live_server, lang: str = "en", query: str = "") -> None:
    page.add_init_script(_FRAMES)
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang={lang}{query}")
    # the page's clock is the test's: the real one runs on through the test's own waits, no sleep of the system
    page.evaluate("() => { asleepS = Infinity; drawFrame(16); }")
    came_to_its_menu(page)
    # the lobby's own start over -- the site asked who rides, the lobby set by it (mpInit) --: a test setting the lobby
    # itself first had it set again under its press, which then pressed nothing (CI, webkit on a phone, 2026-12-08);
    # and its lists of workouts answered (loadPlanLists): late, they let go the workout a test had set itself, and it
    # rode without one (CI, a phone's Chromium, 2026-12-30)
    try:
        page.wait_for_function(
            "MP.status !== 'connecting' && (!Records.me || [Train.ready, Train.list, Icu.list].every(Boolean))",
            polling=50,
            timeout=10000,
        )
    except PlaywrightTimeoutError:
        pass


# the letters only Kazakh has (U+0492, 049A, 04A2, 04AE, 04B0, 04BA, 04D8, 04E8 and their lower case)
KAZAKH_LETTERS = "[\\u0492\\u0493\\u049a\\u049b\\u04a2\\u04a3\\u04ae-\\u04b1\\u04ba\\u04bb\\u04d8\\u04d9\\u04e8\\u04e9]"


@pytest.mark.django_db(transaction=True)
def test_a_kazakh_word_stands_in_one_face_whole(page: Page, live_server):
    """The headings' face has none of the letters only Kazakh has: the browser drew them in another, thinner and
    narrower than the rest of their word. Kazakh words stand in the text's face, the arches' over the road too; the
    figures keep the face they have in the other languages."""
    page.add_init_script(
        """window.drawnWords = []; const fill = CanvasRenderingContext2D.prototype.fillText;
        CanvasRenderingContext2D.prototype.fillText = function (text, ...at) {
            drawnWords.push([String(text), this.font]); return fill.call(this, text, ...at); };"""
    )
    _trainer_in_its_menu(page, live_server, lang="kk")
    seen = page.evaluate(
        """letters => {
            const only = new RegExp(letters);
            const face = e => getComputedStyle(e).fontFamily.split(',')[0].replace(/["']/g, '');
            const said = [...document.querySelectorAll('body *')].filter(e => !['SCRIPT', 'STYLE'].includes(e.tagName)
                && [...e.childNodes].some(n => n.nodeType === 3 && only.test(n.data)));
            buildWorld(ROUTES[0]);
            const arches = drawnWords.filter(([text]) => only.test(text));
            const mixed = said.filter(e => face(e) === 'Unbounded').map(e => e.textContent.trim());
            return { words: said.length, mixed, arches: arches.length,
                     mixedArches: arches.filter(([, font]) => font.includes('Unbounded')),
                     figures: ['#vSpeed', '#vPower', '#vGrade', '#count'].map(s => face($(s))) };
        }""",
        KAZAKH_LETTERS,
    )
    assert seen["words"] > 50 and seen["mixed"] == [], seen
    assert seen["arches"] > 0 and seen["mixedArches"] == [], seen
    assert seen["figures"] == ["Unbounded"] * 4, seen


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("stored", "chosen"),
    [({}, "physics"), ({"cadSpeed": "direct"}, "physics"), ({"cadSpeed": "direct", "cadPhysics": True}, "direct")],
)
def test_the_physics_becomes_the_cadence_default_once_and_a_choice_after_it_is_kept(
    page: Page, live_server, stored, chosen
):
    # the gear's speed was the default, so a rider's stored settings carry it whether they chose it or not
    page.add_init_script(f"localStorage.setItem('virtual-ride:settings', {json.dumps(json.dumps(stored))})")
    _trainer_in_its_menu(page, live_server)
    assert page.evaluate("[settings.cadSpeed, $('#cadSpeed').value]") == [chosen, chosen]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("stored", "mode"),
    [
        ({}, "free"),
        ({"mode": "race"}, "free"),
        ({"mode": "plan"}, "plan"),
        ({"mode": "race", "freeFirst": True}, "race"),
    ],
)
def test_the_free_ride_is_the_first_mode_and_the_default_and_a_race_picked_after_it_is_kept(
    page: Page, live_server, stored, mode
):
    # the race was the default, so a rider's stored settings carry it whether they chose it or not
    page.add_init_script(f"localStorage.setItem('virtual-ride:settings', {json.dumps(json.dumps(stored))})")
    _trainer_in_its_menu(page, live_server)
    modes = page.locator("#modeSeg button")
    assert modes.evaluate_all("all => all.map(b => b.dataset.mode)") == ["free", "plan", "race"]
    assert page.locator("#modeSeg [aria-pressed='true']").evaluate_all("all => all.map(b => b.dataset.mode)") == [mode]
    page.click("#modeSeg [data-mode='race']")
    assert page.evaluate("[store.get('settings').mode, store.get('settings').freeFirst]") == ["race", True]


@pytest.mark.django_db(transaction=True)
def test_only_a_map_with_mountains_raises_a_range_beyond_its_routes(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    ranges = page.evaluate(
        """() => {
            const named = { ru: 'n', kk: 'n', en: 'n' };
            const flat = { id: 'flat', name: named, desc: named, loop: true, width: 9, lanes: 2, scenery: 'city',
                           pts: [[51.17, 71.43, 350], [51.17, 71.4443, 350]] };
            const high = Object.assign({}, flat, { id: 'high' });
            addMap({ id: 'steppe', name: named, origin: { lat: 51.16, lon: 71.43 }, routes: [flat] });
            addMap({ id: 'foothills', name: named, origin: { lat: 51.16, lon: 71.43 }, mountains: { south: 20000 },
                     routes: [high] });
            const wide = o => o.name === 'range'; // addMountains
            const range = id => {
                buildWorld(ROUTES.find(r => r.id === id));
                let n = 0; scenery.traverse(o => { if (wide(o)) n++; }); return n;
            };
            return { foothills: range('high'), steppe: range('flat') };
        }"""
    )
    assert ranges == {"foothills": 1, "steppe": 0}


@pytest.mark.django_db(transaction=True)
def test_a_range_runs_on_past_where_the_view_reaches(page: Page, live_server):
    """Ridden back towards Kyrbaltabay, the range ended in view on the left: 90 km long, it stopped 45 km east of the
    origin while the real one goes on. A map without its relief raises one 150 km either way now."""
    _trainer_in_its_menu(page, live_server)
    reach = page.evaluate(
        """() => {
            const named = { ru: 'n', kk: 'n', en: 'n' };
            const road = { id: 'road', name: named, desc: named, loop: true, width: 8, lanes: 2, scenery: 'steppe',
                           pts: [[43.6, 77.4, 550], [43.6, 77.4124, 550]] };
            addMap({ id: 'plain', name: named, origin: { lat: 43.6, lon: 77.4 }, mountains: { south: 30000 },
                     routes: [road] });
            buildWorld(ROUTES.find(r => r.id === 'road'));
            const range = scenery.children.find(o => o.name === 'range');
            range.geometry.computeBoundingBox();
            const box = range.geometry.boundingBox;
            return [Math.round(box.min.x / 1000), Math.round(box.max.x / 1000)];
        }"""
    )
    assert reach[0] <= -150 and reach[1] >= 150, reach


@pytest.mark.django_db(transaction=True)
def test_the_far_relief_is_left_out_over_the_scenery_s_own_ground(page: Page, live_server):
    """Its facets, a kilometre across, stood through the near ground where it dips between their corners: up to
    110 m out of Medeu's gorge. Drawn alone and looked at from straight above, the relief shows round the scenery's
    box and nothing over it."""
    _trainer_in_its_menu(page, live_server)
    seen = page.evaluate(
        """() => {
            const T = buildWorld(ROUTES.find(r => r.id === 'medeu')).T;
            const relief = scenery.children.find(o => o.name === 'relief');
            const alone = new THREE.Scene(), rt = new THREE.WebGLRenderTarget(32, 32), px = new Uint8Array(4);
            alone.add(new THREE.Mesh(relief.geometry, relief.material));
            alone.add(new THREE.AmbientLight(0xffffff, 1));
            const look = (x, z) => {
                const cam = new THREE.PerspectiveCamera(5, 1, 100, 60000);
                cam.position.set(x, 30000, z); cam.lookAt(x, 0, z);
                renderer.setRenderTarget(rt); renderer.setClearColor(0xff00ff, 1); renderer.clear();
                renderer.render(alone, cam);
                renderer.readRenderTargetPixels(rt, 16, 16, 1, 1, px); renderer.setRenderTarget(null);
                return px[0] === 255 && px[1] === 0 && px[2] === 255;
            };
            const cx = (T.minX + T.maxX) / 2, cz = (T.minZ + T.maxZ) / 2;
            return { over: look(cx, cz), beyond: look(T.maxX + 6000, cz) };
        }"""
    )
    # nothing drawn over the box's middle; the relief drawn well beyond it
    assert seen == {"over": True, "beyond": False}, seen


@pytest.mark.django_db(transaction=True)
def test_a_route_s_own_ground_is_read_before_its_map_s_coarser_details(page: Page, live_server):
    """Almaty's details take its roofs and crowns for the ground: a hill 15 m high stood at the corner of Abay and
    Dostyk, where the Central loop's own ground, evened, has none (2026-12-27)."""
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof reliefAt === 'function'")
    worst = page.evaluate(
        """() => {
            const worst = {}, step = g => Math.abs(g.lat[1]);
            for (const r of ROUTES.filter(r => r.relief && r.relief.evened)) {
                const g = r.relief, [la, dla, nr] = g.lat, [lo, dlo, nc] = g.lon, T = buildTrack(r);
                const details = (mapOf(r).relief || {}).detail || [], finer = details.filter(d => step(d) <= step(g));
                gridsOf(r); worst[r.id] = 0;
                for (let k = 0; k < nr * nc; k++) {
                    const i = Math.floor(k / nc), j = k % nc, lat = la + i * dla, lon = lo + j * dlo;
                    if (Math.min(i, j, nr - 1 - i, nc - 1 - j) < DETAIL_FADE) continue;
                    const q = proj(lat, lon, T.origin);
                    if (finer.concat(g.detail || []).some(d => gridAt(d, lat, lon) != null)) continue;
                    worst[r.id] = Math.max(worst[r.id], Math.abs(reliefAt(T, q.x, q.z) - g.h[i * nc + j]));
                }
            }
            return worst;
        }"""
    )
    assert {"center", "oldtown"} <= set(worst) and max(worst.values()) < 0.1, worst


@pytest.mark.django_db(transaction=True)
def test_a_detail_grid_of_the_relief_gives_way_to_the_grid_under_it_without_a_step(page: Page, live_server):
    """Medeu's fine grid ended inside four city sceneries in a step of up to 34 m: across every detail grid's edge
    the land now goes on within a metre."""
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof reliefAt === 'function'")
    worst = page.evaluate(
        """() => {
            let worst = 0, seen = 0;
            for (const c of CITIES.filter(c => c.relief && c.relief.detail)) {
                const T = buildTrack(ROUTES.find(r => r.city === c.id)), at = (lat, lon) => {
                    const q = proj(lat, lon, T.origin); return reliefAt(T, q.x, q.z);
                };
                for (const g of c.relief.detail) {
                    const [la0, dla, nr] = g.lat, [lo0, dlo, nc] = g.lon;
                    const la1 = la0 + dla * (nr - 1), lo1 = lo0 + dlo * (nc - 1);
                    for (let f = .05; f < 1; f += .1) {
                        const lat = la0 + (la1 - la0) * f, lon = lo0 + (lo1 - lo0) * f, e = 1e-6;
                        for (const [a, b] of [[[la0 + e * Math.sign(dla), lon], [la0 - e * Math.sign(dla), lon]],
                                              [[la1 - e * Math.sign(dla), lon], [la1 + e * Math.sign(dla), lon]],
                                              [[lat, lo0 + e], [lat, lo0 - e]], [[lat, lo1 - e], [lat, lo1 + e]]]) {
                            const hin = at(...a), hout = at(...b);
                            if (hin != null && hout != null) { worst = Math.max(worst, Math.abs(hin - hout)); seen++; }
                        }
                    }
                }
            }
            return [seen, worst];
        }"""
    )
    assert worst[0] > 0 and worst[1] < 1, worst


@pytest.mark.django_db(transaction=True)
def test_a_map_s_relief_stands_where_srtm_has_it(page: Page, live_server):
    """The land beyond the scenery is the map's SRTM relief: the snowy range where it really rises, south of
    Kyrbaltabay, lowered by the Earth's curve, going on past where the view reaches (over the scenery's own ground
    it is not drawn: test_the_far_relief_is_left_out_over_the_scenery_s_own_ground). The route's own finer relief, a
    dozen kilometres across, lies inside it."""
    _trainer_in_its_menu(page, live_server)
    seen = page.evaluate(
        """() => {
            buildWorld(ROUTES.find(r => r.id === 'kyrbaltabay-tuganbay'));
            let top = { y: -1e9, z: 0 }, minX = 1e9, maxX = -1e9;
            for (const { geometry } of scenery.children.filter(o => o.name === 'relief')) {
                const a = geometry.attributes.position;
                for (let i = 0; i < a.count; i++) {
                    const x = a.getX(i), y = a.getY(i), z = a.getZ(i);
                    if (y > top.y) top = { y, z };
                    minX = Math.min(minX, x); maxX = Math.max(maxX, x);
                }
            }
            const ranges = scenery.children.filter(o => o.name === 'range').length;
            return { top: Math.round(top.y), south: Math.round(top.z / 1000),
                     west: Math.round(minX / 1000), east: Math.round(maxX / 1000), ranges };
        }"""
    )
    assert seen["ranges"] == 0, seen
    assert seen["top"] > 3000 and seen["south"] > 20, seen
    assert seen["west"] < -100 and seen["east"] > 100, seen


@pytest.mark.django_db(transaction=True)
def test_the_far_relief_meets_the_scenery_s_ground_at_its_edge_without_a_wall(page: Page, live_server):
    """Medeu's start showed a mountain cut off: past its scenery's edge the relief had sunk under it, a gorge's wall
    met it there as a cliff, kilometres high. Along every edge of every route's scenery the two now meet."""
    _trainer_in_its_menu(page, live_server)
    _surroundings(page)
    steps = page.evaluate(
        """() => {
            if (!scene) {
                scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } };
                makeMaterials();
            }
            const out = {}, ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0);
            for (const r of ROUTES.filter(x => mapOf(x).relief)) {
                const T = buildWorld(r).T, relief = scenery.children.find(o => o.name === 'relief');
                const m = r.scenery === 'gorge' ? 2400 : 1600;
                const x0 = T.minX - m, x1 = T.maxX + m, z0 = T.minZ - m, z1 = T.maxZ + m;
                let worst = 0;
                const edges = [[x0, z0, x1, z0], [x1, z0, x1, z1], [x1, z1, x0, z1], [x0, z1, x0, z0]];
                for (const [ax, az, bx, bz] of edges) {
                    const L = Math.hypot(bx - ax, bz - az);
                    for (let s = 0; s <= L; s += 250) {
                        const x = ax + (bx - ax) * s / L, z = az + (bz - az) * s / L;
                        ray.set(new THREE.Vector3(x, 9000, z), down);
                        const hit = ray.intersectObject(relief)[0];
                        const ground = edgeLand(T, x, z, terrainH(T, x, z), x0, x1, z0, z1);
                        if (hit) worst = Math.max(worst, Math.abs(ground - hit.point.y));
                    }
                }
                out[r.id] = Math.round(worst);
            }
            return out;
        }"""
    )
    # the ground comes to the relief's own surface, on the triangles it is drawn as: within a metre all round
    assert steps and max(steps.values()) < 1, steps


@pytest.mark.django_db(transaction=True)
def test_the_medeu_gorge_s_walls_are_srtm_s(page: Page, live_server):
    """Its walls were drawn rising half a metre a metre off the road, to kilometres over any real peak: now they are
    the ground SRTM has there, a few metres off the road on."""
    _trainer_in_its_menu(page, live_server)
    seen = page.evaluate(
        """() => {
            if (!scene) {
                scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } };
                makeMaterials();
            }
            const r = ROUTES.find(x => x.id === 'medeu'), T = buildWorld(r).T, o = {};
            const land = scenery.children.find(
                m => m.isMesh && m.geometry.type === 'PlaneGeometry' && m.material.vertexColors
            );
            let off = 0;
            for (let s = 500; s < T.L; s += 500) {
                sampleAt(T, s, o);
                for (const k of [-1, 1]) {
                    const x = o.x + o.rx * k * 300, z = o.z + o.rz * k * 300;
                    if (nearest(T, x, z).d > 250) off = Math.max(off, Math.abs(terrainH(T, x, z) - reliefAt(T, x, z)));
                }
            }
            const a = land.geometry.attributes.position; let top = -1e9;
            for (let i = 0; i < a.count; i++) top = Math.max(top, a.getY(i));
            const peaks = mapOf(r).relief.detail.reduce((m, g) => Math.max(m, ...g.h), 0);
            return { off: Math.round(off), top: Math.round(top), peaks };
        }"""
    )
    # 300 m off its road the land is SRTM's but for the scenery's few metres of roughness; nowhere above its peaks
    assert seen["off"] < 6 and seen["top"] <= seen["peaks"] + 5, seen


_WHEELS_ROUND_GRANFONDO = """() => {
    if (!scene) {
        scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } };
        makeMaterials();
    }
    const w = buildWorld(ROUTES.find(r => r.id === 'granfondo'));
    return w.lms.filter(l => l.type === 'wheel').map(l => {
        const G = scenery.children.find(g => g.isGroup && g.position.x === l.x && g.position.z === l.z);
        const ring = G.children.find(m => m.geometry && m.geometry.type === 'TorusGeometry');
        return { name: l.name, dist: l.dist, h: l.h || 30, base: G.position.y, tube: ring.geometry.parameters.tube };
    });
}"""


@pytest.mark.django_db(transaction=True)
def test_a_ferris_wheel_s_rim_is_as_thick_as_a_rider_sees_it_from_the_route(page: Page, live_server):
    """Kok-Tobe's wheel, 1.4 km off Granfondo, had a rim under half a metre across: a ring thinner than a pixel from
    there. A wheel's rim grows with its distance from the route; one beside the road keeps its own."""
    _trainer_in_its_menu(page, live_server)
    wheels = {w["name"]: w for w in page.evaluate(_WHEELS_ROUND_GRANFONDO)}
    far, near = wheels["Kok-Tobe Ferris wheel"], wheels["Ferris wheel at MEGA Alma-Ata"]
    assert far["dist"] > 1000 and abs(far["tube"] - far["dist"] / 1500) < 0.01, far
    assert near["dist"] < far["dist"] and abs(near["tube"] - max(near["h"] / 60, near["dist"] / 1500)) < 0.01, near


@pytest.mark.django_db(transaction=True)
def test_kok_tobe_s_wheel_stands_on_the_hill_s_top_where_srtm_has_it(page: Page, live_server):
    """Between the coarser grid's points, about 150 m apart, the wheel stood in a dip 24 m under the hill's top, its
    lower two thirds behind the brow; the top's own grid, 30 m apart, puts it where SRTM 30 m has it: 1104 to 1108 m."""
    _trainer_in_its_menu(page, live_server)
    wheel = next(w for w in page.evaluate(_WHEELS_ROUND_GRANFONDO) if w["name"] == "Kok-Tobe Ferris wheel")
    assert 1102 < wheel["base"] < 1110, wheel


@pytest.mark.django_db(transaction=True)
def test_a_route_far_from_its_map_s_others_is_drawn_from_its_own_origin_and_range(page: Page, live_server):
    """A region's routes lie tens of kilometres apart: one far from the map's origin carries its own, and its own
    mountains, so its road starts near the scene's middle and its range rises south of it, not of the map's."""
    _trainer_in_its_menu(page, live_server)
    drawn = page.evaluate(
        """() => {
            const named = { ru: 'n', kk: 'n', en: 'n' };
            const road = (id, lon, extra) => Object.assign({ id, name: named, desc: named, loop: true, width: 9,
                lanes: 2, scenery: 'steppe', pts: [[43.6, lon, 600], [43.6, lon + 0.0124, 600]] }, extra);
            const far = { origin: { lat: 43.6, lon: 76.5 }, mountains: { south: 30000 } };
            addMap({ id: 'region', name: named, origin: { lat: 43.6, lon: 77.4 },
                     routes: [road('near', 77.4), road('far', 76.5, far)] });
            const wide = o => o.name === 'range'; // addMountains
            const drawnOn = id => {
                const T = buildWorld(ROUTES.find(r => r.id === id)).T;
                let ranges = 0; scenery.traverse(o => { if (wide(o)) ranges++; });
                return { origin: T.origin, start: Math.round(Math.hypot(T.X[0], T.Z[0])), ranges };
            };
            return { near: drawnOn('near'), far: drawnOn('far') };
        }"""
    )
    assert drawn["near"] == {"origin": {"lat": 43.6, "lon": 77.4}, "start": 0, "ranges": 0}
    assert drawn["far"] == {"origin": {"lat": 43.6, "lon": 76.5}, "start": 0, "ranges": 1}


@pytest.mark.django_db(transaction=True)
def test_a_racetrack_keeps_its_edges_clear_and_its_one_lane_has_no_centre_line(page: Page, live_server):
    """A racetrack lies in the steppe, its edges run-off: its trees stand out in the grass only, and a road
    of one lane, as a racetrack is, has no line down its middle."""
    _trainer_in_its_menu(page, live_server)
    seen = page.evaluate(
        """() => {
            const named = { ru: 'n', kk: 'n', en: 'n' }, ring = [];
            for (let i = 0; i < 40; i++) {
                const a = i / 40 * 2 * Math.PI;
                ring.push([43.6 + 0.006 * Math.sin(a), 76.5 + 0.008 * Math.cos(a), 650]);
            }
            const lap = (id, scenery) => ({ id, name: named, desc: named, loop: true, width: 12, lanes: 1, scenery,
                                           pts: ring });
            addMap({ id: 'circuit', name: named, origin: { lat: 43.6, lon: 76.5 },
                     routes: [lap('track', 'racetrack'), lap('road', 'steppe')] });
            const m = new THREE.Matrix4(), p = new THREE.Vector3();
            const nearestTree = id => {
                const T = buildWorld(ROUTES.find(r => r.id === id)).T;
                const trunks = scenery.children.find(o => o.isInstancedMesh && o.geometry.type === 'CylinderGeometry');
                let gap = Infinity;
                for (let i = 0; i < trunks.count; i++) {
                    trunks.getMatrixAt(i, m); p.setFromMatrixPosition(m);
                    for (let j = 0; j < T.N; j++) gap = Math.min(gap, Math.hypot(T.X[j] - p.x, T.Z[j] - p.z));
                }
                return Math.round(gap);
            };
            const middle = lanes => { // the texture's colour in the middle of the road, near its top
                const pixel = roadTexture(lanes).image.getContext('2d').getImageData(128, 10, 1, 1).data;
                return [...pixel].slice(0, 3);
            };
            return { track: nearestTree('track'), road: nearestTree('road'), one: middle(1), two: middle(2) };
        }"""
    )
    assert seen["track"] > 30 > seen["road"], seen
    assert max(seen["one"]) < 150 < min(seen["two"]), seen


@pytest.mark.django_db(transaction=True)
def test_a_city_s_button_lists_its_routes_and_picks_the_first_of_them(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => {
            const named = n => ({ ru: n, kk: n, en: n });
            const road = id => ({ id, name: named(id), desc: named('-'), loop: true, width: 9, lanes: 2,
                                  scenery: 'city', pts: [[51.17, 71.43, 350], [51.17, 71.4443, 350]] });
            const routes = [road('east'), road('west')];
            addMap({ id: 'steppe', name: named('Steppe'), origin: { lat: 51.16, lon: 71.43 }, routes });
            renderMenu();
        }"""
    )
    cities, routes = page.locator("#cities"), page.locator("#routes .route b")
    almaty = cities.get_by_role("button", name="Almaty", exact=True)  # not Almaty Region
    steppe = cities.get_by_role("button", name="Steppe")
    expect(almaty).to_have_attribute("aria-pressed", "true")
    assert page.evaluate("routeSel") == "center"  # a first visit's, wherever its tab has it
    steppe.click()
    expect(steppe).to_have_attribute("aria-pressed", "true")
    expect(almaty).to_have_attribute("aria-pressed", "false")
    expect(routes).to_have_text(["east", "west"])
    assert page.evaluate("routeSel") == "east"
    almaty.click()
    names = ["Medeu", "Cosmostation", "Granfondo 2026", "Granfondo 2026, the big lap", "Industrial Zone"]
    expect(routes).to_have_text([*names, "Central loop", "Old centre", "Shirokaya Shchel", "Almaty Small Ring"])
    assert page.evaluate("routeSel") == "medeu"  # in the order the maintainer gave, 2026-12-28
    cities.get_by_role("button", name="Almaty Region").click()
    expect(routes).to_have_text(["Sokol Racetrack", re.compile("Institute"), re.compile("Ushkonyr"), re.compile("Kyr")])


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [360, 320])
def test_a_city_s_button_is_big_enough_to_tap_on_a_phone(page: Page, live_server, width: int):
    """A slim pill, tapped across 44 px: its zone reaches past its frame, and the rows keep apart so two zones
    never meet (the interface rules, 9). Each city's is measured."""
    page.set_viewport_size({"width": width, "height": 740})
    _trainer_in_its_menu(page, live_server)
    cities = page.locator("#cities .city")
    expect(cities).to_have_count(len(trainer_page.maps()))
    for city in cities.all():
        city.scroll_into_view_if_needed()
        wide, high = city.evaluate(_REACH)
        assert wide >= 44 and high >= 44, (city.text_content(), wide, high)


# Each play() the page asks of a sound, counted
_PLAYS = """(() => { const play = HTMLMediaElement.prototype.play; window.plays = 0;
    HTMLMediaElement.prototype.play = function () { window.plays += 1; return play.call(this); }; })()"""
_SOUNDING = "() => { const m = document.querySelector('#music'); return !m.paused && m.currentTime > 0; }"


@pytest.mark.django_db(transaction=True)
def test_the_menu_s_music_starts_silent_plays_once_raised_and_waits_out_a_ride(
    page: Page, live_server, browser_name: str
):
    """Silent for a new member; raised on its slider -- a key or a tap, the touch a browser waits for before a page
    may sound -- it plays at half that volume (the maintainer, 2026-12-25), stops for a ride and plays again back in
    the menu. Chromium is seen to play the MP3; another browser here only to be asked."""
    page.add_init_script(_PLAYS)
    _trainer_in_its_menu(page, live_server)
    volume, music = page.locator("#musicVol"), page.locator("#music")
    expect(volume).to_have_value("0")
    assert music.evaluate("m => [m.paused, m.volume]") == [True, 0]
    assert page.evaluate("plays") == 0
    volume.press("ArrowRight")
    expect(volume).to_have_value("5")
    assert music.evaluate("m => m.volume") == pytest.approx(0.025)
    assert page.evaluate("plays") > 0
    if browser_name == "chromium":
        page.wait_for_function(_SOUNDING, polling=100)  # the page's frames are the test's: polled by the clock
    page.click("#modeSeg [data-mode='free']")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    assert music.evaluate("m => m.paused")
    expect(page.locator("#rideMusic")).to_have_count(0)  # a ride plays no music: its world sounds (audio/sound.js)
    asked = page.evaluate("plays")
    page.click("#btnPause")
    page.click("#btnQuit")
    expect(page.locator("#menu")).to_be_visible()
    assert page.evaluate("plays") > asked
    if browser_name == "chromium":
        page.wait_for_function(_SOUNDING, polling=100)


@pytest.mark.django_db(transaction=True)
def test_space_shuts_the_pause_window_of_a_ride_going_on(page: Page, live_server):
    # (review, 2026-12-19) a group ride's pause window opens with the ride going on, paused false: Space pressed the
    # pause button again and the window stayed open, the rider reaching for the mouse
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='free']")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.keyboard.press("Space")
    expect(page.locator("#pauseM")).to_be_visible()
    page.evaluate("paused = false")  # as a group ride leaves it: the window open, the ride going on
    page.keyboard.press("Space")
    expect(page.locator("#pauseM")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_the_ride_s_keys_work_with_the_demo_slider_in_hand(page: Page, live_server):
    # (review, 2026-12-19) dragged, the slider kept the focus and the ride's keys did nothing -- W and S written by it
    # among them --, its arrows moving it a thousandth instead of the ride's hundredth
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='free']")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    slider = page.locator("#demoP")
    slider.focus()
    before = int(slider.input_value())
    page.keyboard.press("w")
    assert int(slider.input_value()) == before + 10
    page.keyboard.press("ArrowUp")
    assert int(slider.input_value()) == before + 20
    page.keyboard.press("s")
    assert int(slider.input_value()) == before + 10


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_the_ride_s_keys_are_written_on_its_controls_where_a_mouse_is(
    page: Page, live_server, lang, browser_context_args
):
    # (the maintainer, 2026-12-19) the app's hints on the web too, where a mouse -- and a keyboard with it -- is; a
    # phone's or a tablet's finger has no keys to press, and its controls stay as they were. Which this run is, the
    # suite's device says -- its phones come with a touch screen --, not the page's own question (review)
    _trainer_in_its_menu(page, live_server, lang)
    page.click("#modeSeg [data-mode='free']")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    if browser_context_args.get("has_touch"):
        expect(page.locator(".key-hint")).to_have_count(0)
        assert page.locator("[aria-keyshortcuts]").count() == 0
        return
    for control, key in (("#btnView", "V"), ("#btnPhoto", "P"), ("#gDown", "["), ("#gUp", "]")):
        expect(page.locator(f"{control} .key-hint")).to_have_text(key)
        expect(page.locator(control)).to_have_attribute("aria-keyshortcuts", key)
    space = page.evaluate("t('keys.space')")
    expect(page.locator("#btnPause .key-hint")).to_have_text(space)
    # each hint inside its control, whole: the word for Space in one line across the pause button's top
    for hint in page.locator(".key-hint").all():
        if not hint.is_visible():
            continue  # the headlight's, in the app alone
        box, frame = hint.bounding_box(), hint.locator("xpath=..").bounding_box()
        assert box and frame, hint.inner_text()
        assert frame["x"] - 0.5 <= box["x"] and box["x"] + box["width"] <= frame["x"] + frame["width"] + 0.5, (
            hint.inner_text(),
            box,
            frame,
        )
        assert box["height"] < 14, hint.inner_text()


# keys as layouts send them: [key, code] -- a Russian layout's letters on W and the bracket, a Japanese [ typed where
# ] stands, a German + where ] stands and its [ by AltGr+8, Caps Lock's V (letters built from code points: ASCII)
_LAYOUT_KEYS = """([key, code]) => {
    gearR = 3; setDemo(500); // a gear either way, room for the power
    const before = [gearR, +document.getElementById('demoP').value, viewMode];
    window.dispatchEvent(new KeyboardEvent('keydown', { key, code, bubbles: true }));
    return [gearR - before[0], +document.getElementById('demoP').value - before[1], viewMode !== before[2]];
}"""


@pytest.mark.django_db(transaction=True)
def test_the_ride_s_keys_go_by_letter_and_on_another_alphabet_by_place(page: Page, live_server):
    # (review, 2026-12-19) by place alone a Japanese [ pressed both gears and a German + a gear; by letter alone a
    # Russian layout's W and brackets and Caps Lock's V did nothing
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='free']")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    for keys, moved in (
        ((chr(0x445), "BracketLeft"), [-1, 0, False]),
        (("[", "BracketRight"), [-1, 0, False]),
        (("+", "BracketRight"), [0, 0, False]),
        (("[", "Digit8"), [-1, 0, False]),
        ((chr(0x446), "KeyW"), [0, 10, False]),
        (("V", "KeyV"), [0, 0, True]),
    ):
        assert page.evaluate(_LAYOUT_KEYS, list(keys)) == moved, keys


@pytest.mark.django_db(transaction=True)
def test_space_presses_the_pause_window_s_button_in_hand(page: Page, live_server):
    # (review, 2026-12-19) Space on the window's Leave or Finish resumed the ride instead of pressing it
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='free']")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.keyboard.press("Space")
    expect(page.locator("#pauseM")).to_be_visible()
    page.focus("#btnQuit")
    page.keyboard.press("Space")
    expect(page.locator("#menu")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_a_child_rides_from_10_kg_and_70_cm(page: Page, live_server):
    # (the maintainer, 2026-11-29) their son weighs 27 kg: the weight stopped at 35 kg and the height at 120 cm
    _trainer_in_its_menu(page, live_server)
    for field, typed, kept in (("mass", "27", 27), ("height", "70", 70), ("mass", "5", 10), ("height", "60", 70)):
        page.fill(f"#{field}", typed)
        page.dispatch_event(f"#{field}", "change")
        expect(page.locator(f"#{field}")).to_have_value(str(kept))
        assert page.evaluate(f"settings.{field}") == kept, (field, typed)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("power", "cadence", "drawn"), [(200, None, 85), (200, 60, 60), (0, None, 0)])
def test_power_without_cadence_still_turns_the_pedals(page: Page, live_server, power, cadence, drawn):
    # (the maintainer, 2026-11-29) a trainer sending power and no cadence: the rider stood still on the pedals
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='free']")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate(
        f"readInput = () => ({{ P: {power}, cad: {json.dumps(cadence)}, mode: 'power', wheelKmh: 0, direct: false,"
        " hr: null, rr: [] })"
    )
    page.evaluate("drawFrame(16)")
    before = page.evaluate("me.phase")
    page.evaluate("drawFrame(40)")
    turned = page.evaluate("me.phase") - before
    assert turned == pytest.approx(drawn / 60 * 2 * math.pi * 0.04, abs=1e-6), (power, cadence)
    # only drawn: the HUD, past its tenth of a second, says no cadence for it
    page.evaluate("drawFrame(120)")
    expect(page.locator("#vCad")).to_have_text(str(cadence or 0))


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("view", ["fpv", "chase"])
def test_the_camera_is_at_the_rider_s_own_height(page: Page, live_server, view):
    # (the maintainer, 2026-11-29) a child of 130 cm saw the road from a grown-up's eyes, from behind as a drone would
    _trainer_in_its_menu(page, live_server)
    away = []
    for height in (178, 130):
        page.evaluate(
            f"() => {{ settings.height = {height}; setPlayerChar(settings.char); settings.mode = 'free';"
            f" settings.bots = 0; settings.view = '{'fpv' if view == 'fpv' else 'chase'}'; startRace(); }}"
        )
        page.wait_for_function("phase === 'countdown'", polling=100)
        page.evaluate("drawFrame(16)")
        # how far the camera is from where the rider's wheels touch the road
        away.append(
            page.evaluate(
                "(() => { const o = riderPos(me.vis || me, {});"
                " return camera.position.distanceTo(new THREE.Vector3(o.px, o.y, o.pz)); })()"
            )
        )
        page.evaluate("startMenu()")
    assert away[1] / away[0] == pytest.approx(130 / 178, rel=0.03), away


@pytest.mark.django_db(transaction=True)
def test_the_music_s_volume_is_kept_with_the_member_s_settings(page: Page, live_server):
    # as their height is: it came back at 0 on every visit, the member raising it each time
    _trainer_in_its_menu(page, live_server)
    volume = page.locator("#musicVol")
    for _ in range(3):
        volume.press("ArrowRight")
    expect(volume).to_have_value("15")
    assert page.evaluate("settings.musicVol") == 15
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#musicVol")).to_have_value("15")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["kk", "ru"])
def test_the_music_s_volume_sits_in_the_top_bar_s_corner_named_and_big_enough_to_tap(
    page: Page, live_server, lang: str
):
    """Where a screen has no room for it beside Start (test_virtual_ride_sounds.py), the slider is the top bar's
    rightmost control -- on a phone above My records, which leaves it no room beside -- named in the page's language,
    and it and My records each answer a tap across 44 px: neither covers the other, and the bar scrolls nowhere beside
    the heading -- in Kazakh, whose "My records" is the longest, and in Russian, whose heading's word is (the
    maintainer, 2026-12-15: "Virtual rides")."""
    page.set_viewport_size({"width": 320, "height": 740})
    _trainer_in_its_menu(page, live_server, lang)
    for width in (320, 342, 360, 412, 900):
        page.set_viewport_size({"width": width, "height": 740})
        volume = page.get_by_role("slider", name=page.evaluate(f"TEXT.{lang}['sound.name']"), exact=True)
        records = page.locator("#btnRecords")
        for control in (volume, records):
            wide, high = control.evaluate(_REACH)
            assert wide >= 44 and high >= 44, (width, control, wide, high)
        v, r = volume.bounding_box(), records.bounding_box()
        assert v is not None and r is not None
        assert v["x"] + v["width"] >= r["x"] + r["width"] - 0.5 and v["y"] <= r["y"] + 0.5, (width, v, r)
        assert page.locator(".topbar").evaluate("bar => bar.scrollWidth <= bar.clientWidth"), width


def _in_a_ride_paused(page: Page) -> None:
    page.click("#modeSeg [data-mode='free']")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.click("#btnPause")


# each of the pause's buttons: its words inside it, how many lines they take, and its top
_PAUSE_BUTTONS = """() => [...document.querySelectorAll('#pauseM .row2 .btn')].map(b => {
  const words = document.createRange(); words.selectNodeContents(b);
  const lines = new Set([...words.getClientRects()].map(r => Math.round(r.top))).size;
  return { fits: b.scrollWidth <= b.clientWidth, lines, top: Math.round(b.getBoundingClientRect().top) };
})"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("lang", "width"), [("ru", 360), ("kk", 360), ("en", 360), ("kk", 320), ("ru", 320)])
def test_the_pause_s_buttons_fit_a_phone(page: Page, live_server, lang: str, width: int):
    """(found 2026-12-03) "Back to the menu" was cut off at the pause card's edge on a 360 px phone: the three keep one
    row there in every language, two lines at most each, and on a 320 px one take two rows rather than cut a word."""
    page.set_viewport_size({"width": width, "height": 740})
    _trainer_in_its_menu(page, live_server, lang)
    _in_a_ride_paused(page)
    buttons = page.evaluate(_PAUSE_BUTTONS)
    assert len(buttons) == 3
    assert all(b["fits"] and b["lines"] <= 2 for b in buttons), buttons
    assert page.locator("#pauseM .row2").evaluate("r => r.scrollWidth <= r.clientWidth")
    if width >= 360:
        assert len({b["top"] for b in buttons}) == 1, buttons  # one row


@pytest.mark.django_db(transaction=True)
def test_the_pause_says_which_button_saves_the_ride_and_which_leaves_it_unsaved(page: Page, live_server):
    """(the maintainer, 2026-12-04) "Back to the menu" kept nothing of a free ride, and nothing said so: one button
    finishes the ride and saves it, the other leaves it unsaved, as their words say. On its start line, nothing ridden,
    there is nothing to save: the button is greyed out, and the pause says why. A ride of any length is kept (the
    maintainer, 2026-12-07: one under a minute was dropped, unsaid)."""
    _trainer_in_its_menu(page, live_server)
    # pressed in the page: on the test's frames, Playwright's own click waited for a frame never drawn
    press = "id => document.getElementById(id).click()"
    # twenty seconds ridden, 150 m: under the minute a ride once had to be to be kept
    ride = "() => { phase = 'race'; raceT = 20; me.stats.t = 20; me.stats.dist = 150; return [phase, raceT >= 20]; }"
    page.evaluate("() => { settings.mode = 'free'; settings.bots = 0; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate(press, "btnPause")
    expect(page.locator("#btnFinish")).to_be_disabled()
    expect(page.locator("#pauseNothing")).to_have_text(page.evaluate("t('pause.nothing')"))
    expect(page.locator("#btnQuit")).to_have_text("Leave unsaved")
    page.evaluate(press, "btnResume")
    assert page.evaluate(ride) == ["race", True]
    page.evaluate(press, "btnPause")
    expect(page.locator("#btnFinish")).to_have_text("Finish and save")
    expect(page.locator("#btnFinish")).to_be_enabled()
    expect(page.locator("#pauseNothing")).to_be_hidden()
    page.evaluate(press, "btnQuit")
    assert page.evaluate("[phase, Records.data.history.length]") == ["menu", 0]
    page.evaluate("() => { settings.mode = 'free'; settings.bots = 0; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    assert page.evaluate(ride) == ["race", True]
    page.evaluate(press, "btnPause")
    page.evaluate(press, "btnFinish")
    expect(page.locator("#resM")).to_be_visible()
    assert page.evaluate("[Records.data.history.length, Records.data.history[0].kind]") == [1, "free"]


@pytest.mark.django_db(transaction=True)
def test_the_view_chosen_last_in_a_ride_is_the_one_the_setup_page_and_the_next_ride_start_in(page: Page, live_server):
    """(the maintainer, 2026-12-04) a camera switched in a ride was forgotten: the next ride began in the setup page's
    view. The one chosen last, in a ride or on the setup page, is kept, a reload too."""
    _trainer_in_its_menu(page, live_server)
    page.select_option("#view", "fpv")
    page.evaluate("() => { settings.mode = 'free'; settings.bots = 0; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.click("#btnView")  # first person to its steady one
    page.click("#btnView")  # and on to the near camera
    kept = "[viewMode, settings.view, JSON.parse(localStorage.getItem('virtual-ride:settings')).view]"
    assert page.evaluate(kept) == ["near", "near", "near"]
    # back on the setup page its select says so, and another setting changed there keeps it (review, 2026-12-04: the
    # page reads the select whole, and one left on first person set the view back)
    page.evaluate("startMenu()")
    expect(page.locator("#view")).to_have_value("near")
    page.fill("#mass", "74")
    page.dispatch_event("#mass", "change")
    assert page.evaluate(kept) == ["near", "near", "near"]
    page.reload()
    page.evaluate("drawFrame(16)")
    page.wait_for_function("typeof phase !== 'undefined' && phase === 'menu'", polling=100)
    expect(page.locator("#view")).to_have_value("near")
    page.evaluate("() => { settings.mode = 'free'; settings.bots = 0; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    assert page.evaluate("viewMode") == "near"


@pytest.mark.django_db(transaction=True)
def test_v_on_the_setup_page_goes_on_from_the_view_another_copy_of_the_settings_brings(page: Page, live_server):
    """(review, 2026-12-04) a copy of the settings taking the browser's place -- a member's own, after a sign-in --
    set the setup page's view but not the page's: V went on from the old one, its first press changing nothing."""
    _trainer_in_its_menu(page, live_server)
    page.select_option("#view", "chase")
    page.evaluate("() => { replaceSettings({ ...settings, view: 'steady' }, {}); document.activeElement.blur(); }")
    page.keyboard.press("v")
    assert page.evaluate("[viewMode, settings.view]") == ["near", "near"]


@pytest.mark.django_db(transaction=True)
def test_the_view_cycles_first_person_steady_near_far_and_the_near_camera_is_half_as_far(page: Page, live_server):
    """(the maintainer, 2026-12-03) a camera close behind between first person and the far one; (2026-12-14) first
    person held steady after the swaying one: the button and V go first person, steady, near, far and round again,
    and the near camera is half as far from the rider's middle."""
    _trainer_in_its_menu(page, live_server)
    # the steady one named short, after the first: the setup page's select has room for no more
    expect(page.locator("#view option")).to_have_text(["First person", "No sway", "Near camera", "Far camera"])
    page.select_option("#view", "fpv")  # the ride starts as the setup page says
    page.evaluate("() => { settings.mode = 'free'; settings.bots = 0; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    seen = []
    for _ in range(4):
        page.click("#btnView")
        seen.append(page.evaluate("[viewMode, document.querySelector('#btnView').getAttribute('aria-label')]"))
    assert seen == [
        ["steady", "Near camera view"],
        ["near", "Far camera view"],
        ["chase", "First-person view"],
        ["fpv", "First-person view, no sway"],
    ], seen
    away = {}
    for view in ("chase", "near"):
        page.evaluate(f"() => {{ setView('{view}', true); drawFrame(16); }}")
        # from the rider's middle, 1.1 m over where the wheels touch the road
        away[view] = page.evaluate(
            "(() => { const o = riderPos(me.vis || me, {});"
            " return camera.position.distanceTo(new THREE.Vector3(o.px, o.py + 1.1, o.pz)); })()"
        )
    assert away["near"] / away["chase"] == pytest.approx(0.5, rel=0.05), away


def _road_lists() -> dict:
    """The type and disciplines an event from the trainer takes, as the migrations seed them -- laid again where a
    test before this one emptied the tables."""
    virtual, _ = EventType.objects.get_or_create(name_en="Virtual Ride", defaults={"name_ru": "Virtual", "order": 1})
    road, _ = DisciplineCategory.objects.get_or_create(name_en="Road Cycling", defaults={"name_ru": "Road", "order": 1})
    named = {
        name: Discipline.objects.get_or_create(name_en=name, category=road, defaults={"name_ru": name, "order": k})[0]
        for k, name in enumerate(("Coffee Ride", "Road Race", "Individual Time Trial"), start=1)
    }
    return {"virtual": virtual, **named}


def _add_event_tomorrow(page: Page, live_server, member: User, mode: str):
    """The member's trainer, in its frame on the site, set to `mode`: "Add event" for tomorrow at seven in the
    evening on their own clock; the event form it opens, and the day it names."""
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/en/virtual-ride/")
    frame = page.frame_locator("iframe.virtual-ride-frame")
    page.wait_for_load_state("networkidle")
    came_to_its_menu(frame.locator("html"))
    expect(frame.locator("#mpCreate")).to_be_enabled()  # the lobby answered: the member rides together
    frame.locator(f"#modeSeg [data-mode='{mode}']").click()
    frame.locator("#mpDelay").select_option("at")
    day = frame.locator("html").evaluate(
        "() => { const d = new Date(Date.now() + 864e5), p = n => String(n).padStart(2, '0');"
        " return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()); }"
    )
    frame.locator("#mpDate").fill(day)
    frame.locator("#mpTime").fill("19:00")
    start = frame.locator("html").evaluate("() => ROUTES.find(r => r.id === 'center').pts[0]")
    return frame, day, start


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
def test_add_event_gathers_a_ride_and_opens_the_event_form_filled_from_the_route(page: Page, live_server):
    rider = User.objects.create_user(
        username="e2e_vr_event", email="e2e_vr_event@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )
    lists = _road_lists()
    frame, day, _start = _add_event_tomorrow(page, live_server, rider, "free")
    expect(frame.locator("#mpRepeat")).to_be_hidden()  # an event of its own, repeating none (issue #613)
    with page.expect_navigation(url=re.compile(r"/en/calendar/submit/\?draft=1$")):
        frame.locator("#mpEvent").check()
        frame.locator("#mpCreate").click()
    ride = GroupRide.objects.get(host=rider)
    assert (ride.route, ride.kind) == ("center", GroupRide.Kind.RIDE)
    expect(page.locator("input[name=repeat]")).to_have_count(0)
    expect(page.locator("#id_title_en")).to_have_value("Virtual ride: Central loop")
    expect(page.locator("#id_title_ru")).to_have_value(re.compile(r"\S"))
    expect(page.locator("#id_date_start")).to_have_value(day)
    description = page.locator("#id_description_en").input_value()
    # the words name no start of their own (issue #614): the form's schedule shows the ride's, fixed, linking to it;
    # the form shows the link, made by the site, not typed
    assert "Abay, Dostyk" in description and "{" not in description, description
    assert f"?group={ride.pk}" not in description and "19:00 (UTC" not in description, description
    # the ride's row at the place's clock -- UTC here, no city lying near this test's route to place the event at
    start = ride.start_at.astimezone(datetime.UTC).strftime("%H:%M")
    expect(page.locator("#schedule-rides")).to_contain_text(f"{start} Central loop")
    expect(page.locator("#virtual-ride-field a")).to_have_attribute("href", f"/en/virtual-ride/?group={ride.pk}")
    expect(page.locator("#id_url_announcement")).to_have_value("")
    assert f"?group={ride.pk}" not in page.locator("#id_description_kk").input_value()
    types = page.locator("#id_event_types option:checked").evaluate_all("options => options.map(o => +o.value)")
    assert types == [lists["virtual"].pk], types
    chosen = page.evaluate("() => JSON.parse(document.getElementById('disc-selected-data').textContent)")
    assert chosen == [lists["Coffee Ride"].pk], chosen
    # the route's track goes with it; a ride has no registration of its own
    expect(page.locator("#route-draft-track")).to_be_visible()
    expect(page.locator("#reg_enabled")).to_have_count(0)  # a participant's form registers no one


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
def test_an_organizer_s_race_becomes_an_event_with_its_registration_track_start_and_race(
    page: Page, live_server, settings, tmp_path
):
    settings.MEDIA_ROOT = tmp_path  # the track the event keeps, kept out of the media of every other run
    organizer = User.objects.create_user(
        username="e2e_vr_race", email="e2e_vr_race@test.local", password="testpass123!", role=User.Role.ORGANIZER
    )
    lists = _road_lists()
    frame, _day, (lat, lng, *_rest) = _add_event_tomorrow(page, live_server, organizer, "race")
    # the city the route starts in: the event's venue is the route's start in the virtual world, made under it
    (
        Location.add_root(name_ru="KZ", name_en="KZ")
        .add_child(name_ru="Almaty Region", name_en="Almaty Region")
        .add_child(name_ru="Almaty", name_en="Almaty", lat=round(lat, 6) + 0.01, lng=round(lng, 6))
    )
    with page.expect_navigation(url=re.compile(r"/en/calendar/submit/\?draft=1$")):
        frame.locator("#mpEvent").check()
        frame.locator("#mpCreate").click()
    race = GroupRide.objects.get(host=organizer)
    assert (race.kind, race.mode, race.competition_id) == (GroupRide.Kind.RACE, GroupRide.Mode.GROUP, None)
    expect(page.locator("#id_title_en")).to_have_value("Virtual race: Central loop")
    description = page.locator("#id_description_en").input_value()
    assert "everyone starts at the same moment" in description and "register on this page" in description, description
    # read on the race's own page, the link names the virtual ride's, and the button there that takes a rider in
    assert "on the virtual ride page" in description and "the race's page" not in description, description
    assert "press \u201cGo to the start\u201d" in description, description
    # before its start: from then on the race takes no one, and a rider told to come at its time missed it
    assert "before its start sign in" in description and "at its time" not in description, description
    chosen = page.evaluate("() => JSON.parse(document.getElementById('disc-selected-data').textContent)")
    assert chosen == [lists["Road Race"].pk], chosen
    venue = Location.objects.get(name_en='Virtual world: start of the route "Central loop"')
    assert (round(float(venue.lat), 4), round(float(venue.lng), 4)) == (round(lat, 4), round(lng, 4))
    expect(page.locator("#id_location")).to_have_value(str(venue.pk))
    expect(page.locator("#reg_enabled")).to_be_checked()
    rows = json.loads(page.locator("#categories_json_input").input_value())
    year = str(datetime.date.today().year)
    keys = ("name", "male", "female", "birth_from", "birth_to", "laps", "bib_from", "bib_to", "max_participants")
    # women 1-99, men 100-999, each as many as its bibs, born from 1900 on, three laps of the loop
    assert [tuple(r[k] for k in keys) for r in rows] == [
        ("Men", True, False, "1900", year, 3, 100, 999, 900),
        ("Women", False, True, "1900", year, 3, 1, 99, 99),
    ], rows
    # the race all of them, a Strava link asked of each and shown in the list
    expect(page.locator("input[name=max_participants]")).to_have_value("999")
    expect(page.locator("select[name=additional_info_mode]")).to_have_value("strava")
    expect(page.locator("input[name=additional_info_label]")).to_have_value("Strava link")
    expect(page.locator("input[name=show_additional_info_in_list]")).to_be_checked()
    expect(page.locator("input[name=additional_info_required]")).to_be_checked()
    expect(page.locator("#route-draft-track")).to_be_visible()
    # the ride's picture for a chat's card, drawn from the route's view, the day and time and the title
    picture = page.locator("#ride-picture")
    expect(picture).to_be_visible()
    assert picture.evaluate("img => [img.complete, img.naturalWidth, img.naturalHeight]") == [True, 1200, 630]
    # saved: the event holds the race, and the route's track draws its map
    # pressed from the keyboard: a tap on an iPhone that landed while the page still scrolled was lost, and the
    # form never went (seen on CI), until pages jumped
    page.get_by_role("button", name="Save", exact=True).press("Enter")
    try:
        page.wait_for_url(lambda url: "/calendar/submit/" not in url, timeout=30_000)
    except PlaywrightTimeoutError:
        refused = page.locator(".text-danger, .alert-danger, .invalid-feedback").all_inner_texts()
        raise AssertionError(f"the form stayed: {refused}") from None  # off the form, to the new event's page
    race.refresh_from_db()
    event = race.competition
    assert event is not None and event.title_en == "Virtual race: Central loop"
    # every language's words filled in, none of a template's {placeholders} left
    words = [getattr(event, f"{field}_{lang}") for field in ("title", "description") for lang in ("ru", "kk", "en")]
    assert all(words) and not any("{" in w for w in words), words
    assert event.file_route.name == "competitions/routes/center.gpx", event.file_route.name
    assert event.registration_enabled and event.registration_categories.count() == 2
    assert event.virtual_ride == race.pk  # its page opens the race
    assert event.preview_image.name == f"competitions/preview/ride-{event.pk}.jpg", event.preview_image.name


@pytest.mark.django_db(transaction=True)
def test_the_wind_is_kept_with_the_settings_and_named_before_the_start(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#windOpts")).to_be_hidden()
    page.check("#windOn")
    expect(page.locator("#windOpts")).to_be_visible()
    page.select_option("#windFrom", "270")
    page.fill("#windMs", "7")
    page.locator("#windMs").dispatch_event("change")
    assert page.evaluate("store.get('settings', {}).wind") == {"on": True, "from": 270, "ms": 7}
    # kept for the next visit, as the other settings are (and with the account, for a member)
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#windOn")).to_be_checked()
    expect(page.locator("#windFrom")).to_have_value("270")
    expect(page.locator("#windMs")).to_have_value("7")
    expect(page.locator("#startSum")).to_contain_text("wind 7 m/s from the west")
    # 30 m/s at the most, as much as a smart trainer can be told
    page.fill("#windMs", "60")
    page.locator("#windMs").dispatch_event("change")
    assert page.evaluate("store.get('settings', {}).wind.ms") == 30


@pytest.mark.django_db(transaction=True)
def test_the_mini_map_shows_the_wind_as_an_arrow_the_way_it_blows_with_its_speed(page: Page, live_server):
    """The HUD said only how much of the wind was ahead or behind: the map, north up, shows where it blows."""
    _trainer_in_its_menu(page, live_server)
    page.check("#windOn")
    page.select_option("#windFrom", "270")
    page.fill("#windMs", "7")
    page.locator("#windMs").dispatch_event("change")
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    drawn = page.evaluate(
        """() => {
            const g = $('#mini').getContext('2d'), texts = [], was = g.fillText.bind(g);
            g.fillText = (text, x, y) => { texts.push(String(text)); was(text, x, y); };
            drawMini();
            return texts;
        }"""
    )
    assert "7 m/s" in drawn, drawn
    # a west wind blows east, to the map's right; a north wind south, down it
    east, south = page.evaluate("[windArrow(270), windArrow(0)].map(v => v.map(n => Math.round(n * 1000) / 1000))")
    assert east == [1, 0] and south == [0, 1], (east, south)


@pytest.mark.django_db(transaction=True)
def test_my_records_close_on_a_click_beside_them_and_stay_on_a_click_on_them(page: Page, live_server):
    """The records closed by their Close button alone: a click on the dimmed page round them closes them too -- not
    one on the card, nor one that began on the card and ended beside it."""
    _trainer_in_its_menu(page, live_server)
    page.click("#btnRecords")
    card = page.locator("#recM .card")
    expect(card).to_be_visible()
    card.locator("h3").click()
    expect(card).to_be_visible()
    box = card.bounding_box()
    assert box is not None
    page.mouse.move(box["x"] + 20, box["y"] + 20)
    page.mouse.down()
    page.mouse.move(5, 5)
    page.mouse.up()
    expect(card).to_be_visible()
    page.mouse.click(5, 5)
    expect(page.locator("#recM")).to_be_hidden()
    page.click("#btnRecords")
    page.click("#btnRecClose")
    expect(page.locator("#recM")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_the_mini_map_marks_the_start_and_the_finish_with_sticks_across_the_road_and_no_words(page: Page, live_server):
    """The map showed the route and the riders, not where the ride begins and ends: a stick across the road at each
    line -- one in both colours where the start's line is the finish's too --, with no word by it."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    drawn = page.evaluate(
        """() => {
            const g = $('#mini').getContext('2d'), strokes = [], texts = [];
            const stroke = g.stroke.bind(g), moveTo = g.moveTo.bind(g), fillText = g.fillText.bind(g);
            let at = null;
            g.moveTo = (x, y) => { at = [x, y]; moveTo(x, y); };
            g.stroke = () => { strokes.push([String(g.strokeStyle).toLowerCase(), at]); stroke(); };
            g.fillText = (text, x, y) => { texts.push(String(text)); fillText(text, x, y); };
            const colours = [MINI_START, MINI_FINISH].map(c => c.toLowerCase());
            const sticks = () => {
                strokes.length = 0; drawMini();
                return strokes.filter(s => colours.includes(s[0]));
            };
            const one = sticks();
            world.finishM = world.S0 - world.S00 + world.T.L / 2; // a finish half the route on
            const two = sticks();
            const words = [t('arch.start'), t('arch.finish'), t('arch.both')];
            return { one, two, colours, texts, words, finish: rideLines(world).finish, stick: MINI_STICK };
        }"""
    )
    start, finish = drawn["colours"]
    apart = lambda a, b: ((a[1][0] - b[1][0]) ** 2 + (a[1][1] - b[1][1]) ** 2) ** 0.5  # noqa: E731
    # one line for both: one stick, half in each colour
    assert [s[0] for s in drawn["one"]] == [start, finish], drawn["one"]
    assert apart(*drawn["one"]) <= drawn["stick"] + 1, drawn["one"]  # its second half begins at its middle
    # a finish elsewhere: a stick of its own colour there, the start's where it was
    assert [s[0] for s in drawn["two"]] == [start, finish], drawn["two"]
    assert drawn["finish"] is not None and apart(*drawn["two"]) > 3 * drawn["stick"], drawn
    assert apart(drawn["one"][0], drawn["two"][0]) < 1, (drawn["one"], drawn["two"])
    assert not set(drawn["words"]) & set(drawn["texts"]), drawn["texts"]


@pytest.mark.django_db(transaction=True)
def test_a_box_is_ticked_from_its_box_and_words_not_from_the_empty_row_beside_them(page: Page, live_server):
    """The wind's row stretched across the setup page: a click far from the word "Wind" turned it on, and a rider rode
    in a 5 m/s wind they never chose."""
    page.set_viewport_size({"width": 1512, "height": 945})  # a laptop's, where the row was 1082 px for 66 px of words
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='race']")  # the checkpoints' boxes stand in it alone
    # every box on the setup page ends where its words do
    overhang = page.evaluate(
        """() => [...document.querySelectorAll('#menu label.chk')].filter(l => l.offsetParent)
            .map(l => l.getBoundingClientRect().right - l.querySelector('span').getBoundingClientRect().right)"""
    )
    assert overhang and max(overhang) <= 1, overhang
    page.locator("#windOn").scroll_into_view_if_needed()
    beside, words = page.evaluate(
        """() => { const s = document.querySelector('#windOn + span').getBoundingClientRect(),
            row = document.querySelector('#windOn').closest('label').parentElement.getBoundingClientRect(),
            y = s.top + s.height / 2;
            return [[s.right + Math.min(200, (row.right - s.right) / 2), y], [s.left + s.width / 2, y]]; }"""
    )
    page.mouse.click(*beside)
    expect(page.locator("#windOn")).not_to_be_checked()
    page.mouse.click(*words)
    expect(page.locator("#windOn")).to_be_checked()


@pytest.mark.django_db(transaction=True)
def test_the_trainer_s_difficulty_says_the_legs_feel_it_and_the_speed_does_not(page: Page, live_server):
    """A rider new to virtual rides could not tell what the difficulty changes."""
    _trainer_in_its_menu(page, live_server)
    hint = page.locator("#difficultyHint")
    expect(hint).to_be_visible()
    expect(hint).to_have_text(page.evaluate("t('trainer.difficultyHint')"))
    # right under its control, and read with it by a screen reader
    expect(page.locator("#difficulty")).to_have_attribute("aria-describedby", "difficultyHint")
    after = page.evaluate("document.querySelector('#difficulty').closest('.field').nextElementSibling.id")
    assert after == "difficultyHint", after


@pytest.mark.django_db(transaction=True)
def test_the_trainer_s_difficulty_goes_by_five_per_cent(page: Page, live_server):
    """It was a menu of 0, 25, 50, 75 and 100 (the maintainer, 2026-12-29): a slider now, its number beside it, kept as
    set and told to the trainer as set."""
    _trainer_in_its_menu(page, live_server)
    slider, number = page.locator("#difficulty"), page.locator("#difficultyV")
    expect(number).to_have_text("50%")
    slider.focus()
    for shown in ("55%", "60%", "65%"):
        slider.press("ArrowRight")
        expect(number).to_have_text(shown)
        expect(slider).to_have_attribute("aria-valuetext", shown)
    slider.press("End")
    slider.press("ArrowLeft")
    expect(number).to_have_text("95%")
    _trainer_in_its_menu(page, live_server)
    expect(number).to_have_text("95%")
    expect(slider).to_have_value("95")
    assert page.evaluate("trainerGrade(6, difficultyOf(settings))") == 5.7


@pytest.mark.django_db(transaction=True)
def test_a_page_from_before_finds_a_difficulty_its_menu_has(page: Page, live_server):
    """The app and the site are of different days for a night, an app not updated for longer: a menu of quarters met
    with 95 showed nothing and wrote 0 as a ride began, into the account too, and no climb was felt from then on."""
    _trainer_in_its_menu(page, live_server)
    kept = page.evaluate(
        """() => Array.from({ length: 21 }, (_, i) => i * 5).map(v => {
            $('#difficulty').value = v; readSettings();
            return [v, settings.difficulty, difficultyOf(settings)];
        })"""
    )
    assert [now for _, _, now in kept] == [v for v, _, _ in kept] == list(range(0, 101, 5)), kept
    assert all(before in (0, 25, 50, 75, 100) and abs(before - v) <= 10 for v, before, _ in kept), kept
    # another picked on the page from before stands; and what was kept before there were any but quarters
    assert page.evaluate("difficultyOf({ difficulty: 75, difficultyExact: 95 })") == 75
    assert page.evaluate("[0, 25, 50, 75, 100].map(difficulty => difficultyOf({ difficulty }))") == [0, 25, 50, 75, 100]


@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
@pytest.mark.django_db(transaction=True)
def test_the_difficulty_s_slider_stays_under_the_finger(page: Page, live_server, lang: str):
    """Its number grows from two signs to four as it is dragged: its name wrapped then, the slider a line lower."""
    _trainer_in_its_menu(page, live_server, lang)
    for width in (320, 360, 1280):
        page.set_viewport_size({"width": width, "height": 740})
        seen = page.evaluate(
            """() => {
                const el = $('#difficulty'), field = el.closest('.field'), box = field.getBoundingClientRect();
                const at = [0, 5, 95, 100].map(v => {
                    el.value = v; renderDifficulty(); const r = el.getBoundingClientRect();
                    return [r.left, r.top - box.top, r.width].map(Math.round).join();
                });
                const parts = [...field.querySelectorAll('label, b, .ends span')].map(e => e.getBoundingClientRect());
                const out = parts.filter(r => r.left < box.left - 1 || r.right > box.right + 1).length;
                return { places: [...new Set(at)], out, tall: el.offsetHeight, wide: el.offsetWidth / box.width };
            }"""
        )
        assert len(seen["places"]) == 1 and seen["out"] == 0, (width, seen)
        assert seen["tall"] >= 44 and seen["wide"] > 0.98, (width, seen)


def _finger(page: Page):
    """A finger on the page, by Chromium's own protocol: ``finger("touchStart", x, y)``, ``finger("touchMove", x, y)``
    and ``finger("touchEnd")``, each answered once the page has taken it."""
    touch = page.context.new_cdp_session(page)

    def finger(kind: str, *place: float) -> None:
        points = [dict(zip("xy", place, strict=True))] if place else []
        touch.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

    return finger


@pytest.mark.parametrize(("which", "scrolls"), [("#difficulty", True), ("#musicVol", False)])  # the header stays
@pytest.mark.django_db(transaction=True)
def test_the_page_scrolled_by_a_finger_from_a_slider_leaves_it_as_it_stood(
    page: Page, live_server, browser_name: str, which: str, scrolls: bool
):
    """Chrome on a phone set the slider to where the finger landed, then scrolled the page, and the number stayed and
    was kept: 50 % of the trainer's difficulty became 80 on the way to Start."""
    if browser_name != "chromium":
        pytest.skip("a finger's touch is made by Chromium's own protocol")
    page.set_viewport_size({"width": 360, "height": 740})
    _trainer_in_its_menu(page, live_server)
    slider, finger = page.locator(which), _finger(page)
    slider.evaluate("el => { el.value = 50; el.dispatchEvent(new Event('change', { bubbles: true })); }")
    slider.evaluate("el => el.scrollIntoView({ block: 'center' })")

    def on_the_slider() -> tuple[float, float]:
        page.wait_for_timeout(200)  # the page at rest
        box = slider.bounding_box()
        assert box
        return box["x"] + box["width"] * 0.85, box["y"] + box["height"] / 2

    scrolled = "[...document.querySelectorAll('*')].reduce((sum, el) => sum + el.scrollTop, 0)"
    x, y = on_the_slider()
    before = page.evaluate(scrolled)
    finger("touchStart", x, y)
    for way in range(20, 201, 20):
        finger("touchMove", x, y - way if scrolls else y + way)
    page.wait_for_timeout(200)  # held still before it is lifted: on the move, it would leave the page rolling
    finger("touchEnd")
    expect(slider).to_have_value("50")
    assert page.evaluate("[settings.difficultyExact ?? 50, settings.musicVol]")[which == "#musicVol"] == 50
    if scrolls:
        page.wait_for_function(f"{scrolled} > {before + 100}", polling=50)
    # and a tap sets it still, the page at rest
    finger("touchStart", *on_the_slider())
    finger("touchEnd")
    assert int(slider.input_value()) > 70


@pytest.mark.django_db(transaction=True)
def test_a_finger_that_stops_the_page_still_rolling_leaves_the_slider_under_it_as_it_stood(
    page: Page, live_server, browser_name: str
):
    """Lifted where it stopped the page, it was a tap to Chrome: the trainer's difficulty went to where it landed."""
    if browser_name != "chromium":
        pytest.skip("a finger's touch is made by Chromium's own protocol")
    page.set_viewport_size({"width": 360, "height": 740})
    _trainer_in_its_menu(page, live_server)
    slider = page.locator("#difficulty")
    slider.scroll_into_view_if_needed()
    box, touch = slider.bounding_box(), _finger(page)
    assert box

    def finger(kind: str, *shares: float) -> None:
        for x in shares:
            touch(kind, box["x"] + box["width"] * x, box["y"] + box["height"] / 2)

    def lands_on_the_page_rolling() -> None:
        page.evaluate(
            """() => {
                let el = $('#difficulty'), by = 1;
                while (el.scrollHeight <= el.clientHeight + 100) el = el.parentElement;
                globalThis.rolling = setInterval(() => { el.scrollTop += by = -by; }, 10);
            }"""
        )
        page.wait_for_timeout(200)
        finger("touchStart", 0.85)
        page.evaluate("clearInterval(rolling)")

    def lifted() -> None:
        touch("touchEnd")

    lands_on_the_page_rolling()
    lifted()
    expect(slider).to_have_value("50")
    expect(page.locator("#difficultyV")).to_have_text("50%")
    assert page.evaluate("settings.difficultyExact ?? 50") == 50
    # drawn on along the slider, it sets it
    lands_on_the_page_rolling()
    finger("touchMove", 0.8, 0.7, 0.6, 0.5, 0.4, 0.3)
    lifted()
    assert 20 <= int(slider.input_value()) <= 35
    page.wait_for_timeout(200)  # and a tap does, the page at rest
    finger("touchStart", 0.85)
    lifted()
    assert int(slider.input_value()) > 70
    # and a key pressed after a finger that landed right on its thumb, which moved nothing
    slider.evaluate("el => { el.value = 85; }")
    lands_on_the_page_rolling()
    lifted()
    slider.press("ArrowRight")
    expect(slider).to_have_value("90")


@pytest.mark.django_db(transaction=True)
def test_a_smart_trainer_is_one_of_the_trainers_and_rides_by_its_own_power(page: Page, live_server):
    """A rider on a smart trainer found only fluid, magnetic and rollers to choose from."""
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#trainer option[value='smart']")).to_have_text(page.evaluate("t('trainer.smart')"))
    page.select_option("#trainer", "smart")
    assert page.evaluate("settings.trainer") == "smart"
    powers = page.evaluate(
        """() => {
            Sensors.power = () => 250; Sensors.wheel = () => 300;
            const by = mode => { Sensors.mode = () => mode; return Math.round(readInput().P); };
            const own = by('power'), wheel = by('speed');
            settings.trainer = 'fluid';
            return { own, wheel, fluid: by('speed') };
        }"""
    )
    # the trainer's own power; a wheel sensor alone on it counts as on a fluid trainer
    assert powers["own"] == 250 and powers["wheel"] == powers["fluid"] > 0, powers


@pytest.mark.django_db(transaction=True)
def test_the_trainer_s_type_says_it_counts_the_power_only_when_nothing_sends_it(page: Page, live_server):
    """A rider on a smart trainer could not tell what the trainer's type is for."""
    _trainer_in_its_menu(page, live_server)
    hint = page.locator("#trainerHint")
    expect(hint).to_be_visible()
    expect(hint).to_have_text(page.evaluate("t('trainer.hint')"))
    # right under its control, and read with it by a screen reader
    expect(page.locator("#trainer")).to_have_attribute("aria-describedby", "trainerHint")
    after = page.evaluate("document.querySelector('#trainer').closest('.field').nextElementSibling.id")
    assert after == "trainerHint", after


@pytest.mark.django_db(transaction=True)
def test_the_demo_power_goes_to_five_kilowatts_finer_where_riders_ride(page: Page, live_server):
    """Asked for up to 5 kW, a low power chosen more finely than a high one."""
    _trainer_in_its_menu(page, live_server)
    got = page.evaluate(
        """() => {
            const at = pos => { setDemo(pos); return demoP; };
            const ends = [at(0), at(1000)];
            const step = w => { const p = demoPos(w); return at(p + 20) - at(p); };
            const low = step(150), high = step(1200);
            setDemo(demoPos(150));
            const said = $('#demoP').getAttribute('aria-valuetext');
            return { ends, low, high, said, shown: $('#demoV').textContent };
        }"""
    )
    assert got["ends"] == [0, 5000], got
    # a fiftieth of the slider: some 20 W at 150 W, 130 at 1.2 kW
    assert 0 < got["low"] <= 25 and got["high"] >= 4 * got["low"], got
    # the power in watts, to the eye and to a screen reader, not the slider's place
    assert got["said"] == got["shown"] == page.evaluate("'150 ' + t('u.w')"), got
    page.keyboard.press("ArrowUp")
    assert 150 < page.evaluate("demoP") <= 160


@pytest.mark.django_db(transaction=True)
def test_a_plan_to_ride_draws_what_each_step_asks_for_under_it(page: Page, live_server):
    """A picked workout said how many steps and how long, not what each step asks for."""
    _trainer_in_its_menu(page, live_server)
    _ride_plan(page)
    page.evaluate("() => { settings.mode = 'plan'; renderPlanEditor(); }")
    # a workout by gears and cadence: its cadence, a bar a step
    expect(page.locator("#plChart")).to_be_visible()
    expect(page.locator("#plChartSvg polygon")).to_have_count(len(GEAR_PLAN))
    expect(page.locator("#plChartCap")).to_contain_text(page.evaluate("t('u.rpm')"))
    # a workout from intervals.icu: its power, a ramp a slope, a step without a target no bar
    got = page.evaluate(
        """() => {
            Records.me = { authenticated: true, intervals_connected: true };
            settings.planPick = { src: 'icu', id: 7 }; Icu.list = [{ id: 7, name: 'Ramps', date: '2026-11-27' }];
            const steps = [{ min: 10, w: 150 }, { min: 5, w: 200, w2: 250 }, { min: 2, w: null }];
            Icu.plan = { name: 'Ramps', steps };
            renderIcu();
            const bars = [...document.querySelectorAll('#plChartSvg polygon')];
            const width = b => { const p = b.getAttribute('points').split(' ').map(Number); return p[4] - p[0]; };
            const titles = bars.map(b => b.querySelector('title').textContent);
            return { titles, caption: $('#plChartCap').textContent, widths: bars.map(width) };
        }"""
    )
    # a middle dot between a step's time and its target, an en dash in a range
    assert got["titles"] == ["10:00 \u00b7 150 W", "5:00 \u00b7 200\u2013250 W"], got
    assert got["caption"] == "Power by step: 150\u2013250 W, 17:00 in all", got
    # as long as each step: 10 of the 17 minutes, then 5
    assert [round(w) for w in got["widths"]] == [353, 176], got
    expect(page.locator("#plChartSvg")).to_have_attribute("aria-labelledby", "plChartCap")


@pytest.mark.django_db(transaction=True)
def test_a_remembered_route_no_map_has_any_more_gives_way_to_the_first(page: Page, live_server):
    page.add_init_script("localStorage.setItem('virtual-ride:route', JSON.stringify('gone'))")
    _trainer_in_its_menu(page, live_server)
    assert page.evaluate("routeSel") == "center"
    page.evaluate("startRace()")
    page.wait_for_function("phase === 'countdown'", polling=100)


@pytest.mark.django_db(transaction=True)
def test_what_the_page_kept_under_its_old_name_moves_to_its_new_one(page: Page, live_server):
    # (the maintainer, 2026-12-15) the page's keys began with 'alatau:' until it took its general name: a member's
    # settings, devices and route move over once, and a key already under the new name keeps its own value (the old
    # route, another, is dropped; 2200 mm is no wheel's default). A key the storage has no room for -- a ride to
    # resume, here -- stays where it was for a later visit, and the others move all the same.
    page.add_init_script(
        "localStorage.setItem('alatau:resume', JSON.stringify({ gid: 9 }));"
        " localStorage.setItem('alatau:settings', JSON.stringify({ circ: 2200 }));"
        " localStorage.setItem('alatau:devices', JSON.stringify([{ id: 'hr-1', name: 'HRM Pro' }]));"
        " localStorage.setItem('alatau:route', JSON.stringify('oldtown'));"
        " localStorage.setItem('virtual-ride:route', JSON.stringify('center'));"
        " const set = Storage.prototype.setItem;"
        " Storage.prototype.setItem = function (k, v) {"
        "   if (k === 'virtual-ride:resume') throw new DOMException('full', 'QuotaExceededError');"
        "   return set.call(this, k, v); };"
    )
    _trainer_in_its_menu(page, live_server)
    got = page.evaluate(
        """() => ({
            circ: settings.circ, route: routeSel,
            devices: JSON.parse(localStorage.getItem('virtual-ride:devices')),
            old: Object.keys(localStorage).filter(k => k.startsWith('alatau:')),
            resume: localStorage.getItem('alatau:resume'),
        })"""
    )
    assert got == {
        "circ": 2200,
        "route": "center",
        "devices": [{"id": "hr-1", "name": "HRM Pro"}],
        "old": ["alatau:resume"],
        "resume": '{"gid":9}',
    }, got


@pytest.mark.django_db(transaction=True)
def test_the_countdown_does_not_count_the_time_the_course_took_to_build(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        "() => { const build = buildWorld; buildWorld = route => { build(route); takeTime(2000); }; startRace(); }"
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("drawFrame(16)")
    # a slow phone takes two seconds to build the course: none of them comes off the countdown, which a
    # group race starts at the server's time
    assert page.evaluate("cdT") > 3.9


@pytest.mark.django_db(transaction=True)
def test_the_heart_rate_s_unit_stands_as_the_cadence_s(page: Page, live_server):
    """(2026-11-05) the heart rate's unit stood under its figure, the cadence's beside its own. Each reading on a plate
    of its own (2026-12-05), one layout on every screen: a unit under its figure -- the pulse's as the cadence's."""
    _trainer_in_its_menu(page, live_server)
    # a strap connected, its pulse 142: the pulse's plate is there while a strap is
    page.evaluate(
        """() => { const strap = new BLEDev({ name: 'strap' }); strap.roles.add('hr'); strap.status = 'online';
            Sensors.devs.push(strap); globalThis.beat = () => strap.onHR(new DataView(new Uint8Array([0, 142]).buffer));
            settings.mode = 'free'; startRace(); }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("beat(), drawFrame(200)")  # the HUD is drawn every tenth of a second
    expect(page.locator("#vHR")).to_have_text("142")
    beside = []
    for figure, unit in (("#vHR", "#uHR"), ("#vCad", "#cadBox .rv span")):
        f, u = page.locator(figure).bounding_box(), page.locator(unit).bounding_box()
        assert f and u
        beside.append(u["x"] >= f["x"] + f["width"] and u["y"] < f["y"] + f["height"])
    assert beside == [False, False], beside
    # the figure in the HUD's own ink, readable over a light sky; the zone's colour is the heart's
    ink, figure, heart = page.evaluate(
        """() => [getComputedStyle(document.querySelector('#hudTop')).color,
            getComputedStyle(document.querySelector('#vHR')).color,
            getComputedStyle(document.querySelector('#vHR'), '::before').color]"""
    )
    assert figure == ink and heart != ink, (ink, figure, heart)


@pytest.mark.django_db(transaction=True)
def test_a_cadence_plan_shows_its_first_step_while_it_waits_for_the_pedals(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _ride_plan(page)
    page.evaluate("() => { setDemo(0); settings.mode = 'plan'; startRace(); }")  # the demo's rider not pedalling
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("drawFrame(200)")
    assert page.evaluate("phase") == "countdown"
    first = GEAR_PLAN[0]["cad"]
    expect(page.locator("#tVal")).to_have_text(str(first))
    expect(page.locator("#plItems li.cur")).to_have_count(1)


@pytest.mark.django_db(transaction=True)
def test_a_finished_plan_rides_on_freely_until_the_rider_ends_it(page: Page, live_server):
    """The plan done, nothing stops the ride, nor saves it or sends it to the services (the maintainer, 2026-11-26):
    it rides on freely, the trainer let go of the plan's power; End the ride saves the workout, its extra time in."""
    _trainer_in_its_menu(page, live_server)
    _ride_plan(page, [{"f": 2, "r": 6, "cad": 90, "min": 0.05}])
    page.evaluate("() => { settings.mode = 'plan'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    # the demo's rider pedals from the first frame, so the plan starts at once: its three seconds, then more
    page.evaluate("() => { for (let i = 0; i < 40; i++) drawFrame(250); }")
    riding = page.evaluate(
        """() => ({ phase, plan: Work.active, power: Work.target(), saved: Records.data.history.length,
                    left: $('#plLeft').textContent, toast: $('#toast').textContent })"""
    )
    words = page.evaluate("[TEXT.en['plan.overLeft'], TEXT.en['plan.over']]")
    assert riding == {"phase": "race", "plan": False, "power": None, "saved": 0, "left": words[0], "toast": words[1]}
    expect(page.locator("#resM")).to_be_hidden()
    page.click("#btnPause")
    page.click("#btnFinish")
    expect(page.locator("#resM")).to_be_visible()
    expect(page.locator("#resTitle")).to_have_text(page.evaluate("TEXT.en['res.workoutDone']"))
    kept = page.evaluate(
        "() => { const h = Records.data.history; return { saved: h.length, kind: h[0].kind, t: h[0].time }; }"
    )
    assert kept["saved"] == 1 and kept["kind"] == "plan" and kept["t"] > 5, kept


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("sensor", ["demo", "power", "cadence", "speed"])
def test_a_workout_waits_for_the_pedals_and_starts_with_their_first_turn(page: Page, live_server, sensor):
    """No seconds counted down: a workout starts when its rider starts pedalling, whatever the sensor says it with
    (the maintainer, 2026-11-29)."""
    _trainer_in_its_menu(page, live_server)
    _ride_plan(page)
    page.evaluate(
        """sensor => {
            // only the chosen sensor ever reports a turn: the others stay at 0, so it alone starts the workout
            window.turning = 0; setDemo(0);
            if (sensor !== 'demo') {
                const turns = (name, value) => () => (name === sensor ? turning * value : 0);
                Sensors.mode = () => sensor;
                Sensors.power = turns('power', 180); Sensors.crank = turns('cadence', 85);
                Sensors.wheel = turns('speed', 250);
            }
            settings.mode = 'plan'; startRace();
        }""",
        sensor,
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { for (let i = 0; i < 40; i++) drawFrame(250); }")  # ten seconds standing still
    assert page.evaluate("phase") == "countdown"
    expect(page.locator("#count")).to_have_text(page.evaluate("t('count.pedal')"))
    page.evaluate(
        "sensor => { if (sensor === 'demo') setDemo(demoPos(150)); else window.turning = 1; drawFrame(200); }", sensor
    )
    assert page.evaluate("phase") == "race"
    expect(page.locator("#count")).to_have_text(page.evaluate("t('count.go')"))
    assert page.evaluate("Work.t") < 1, "the workout's clock starts with the pedals, not with the page"


@pytest.mark.django_db(transaction=True)
def test_the_start_s_go_is_gone_whatever_the_countdown_lands_on(page: Page, live_server):
    """Counted on while over -0.8 and shown while at it or over, a countdown landing on -0.8 to the bit -- -0.75 less a
    step of .05 is -- stopped there, and its "go" stayed over the whole ride (the maintainer, 2026-12-08)."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { setDemo(demoPos(150)); settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    landed = page.evaluate("() => { phase = 'race'; cdT = -0.75; drawFrame(50); return cdT === -0.8; }")
    page.evaluate("() => { for (let i = 0; i < 5; i++) drawFrame(50); }")
    assert landed
    expect(page.locator("#count")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_ending_a_workout_still_waiting_for_the_pedals_leaves_with_nothing_saved(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _ride_plan(page)
    page.evaluate("() => { setDemo(0); settings.mode = 'plan'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("drawFrame(200)")
    page.click("#btnPause")
    # nothing ridden, nothing to save: the button greyed out, the pause saying why, and leaving keeps nothing
    expect(page.locator("#btnFinish")).to_be_disabled()
    expect(page.locator("#pauseNothing")).to_be_visible()
    page.click("#btnQuit")
    assert page.evaluate("phase") == "menu"
    assert page.evaluate("Records.data.history.length") == 0


@pytest.mark.django_db(transaction=True)
def test_a_free_ride_still_counts_its_seconds_down_without_waiting_for_the_pedals(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { setDemo(0); settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("drawFrame(200)")
    expect(page.locator("#count")).to_have_text("4")
    page.evaluate("() => { for (let i = 0; i < 20; i++) drawFrame(250); }")
    assert page.evaluate("phase") == "race"


@pytest.mark.django_db(transaction=True)
def test_the_words_asking_for_the_pedals_fit_a_320_px_phone(page: Page, live_server):
    page.set_viewport_size(_PHONE_FRAME)
    _trainer_in_its_menu(page, live_server, lang="kk")  # the longest words
    _ride_plan(page)
    page.evaluate("() => { setDemo(0); settings.mode = 'plan'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("drawFrame(200)")
    expect(page.locator("#count")).to_have_text(page.evaluate("t('count.pedal')"))
    fits = page.evaluate(
        """() => { const el = document.querySelector('#count'), r = el.getBoundingClientRect();
            return el.scrollWidth <= el.clientWidth && r.left >= 0 && r.right <= innerWidth; }"""
    )
    assert fits


# The HUD's blocks: none may cover another.
_OVERLAPS = """() => {
    // the step's target and each reading's plate, not the row holding them: the plates spilled out of it (review,
    // 2026-12-05); what is not shown is not measured
    const boxes = ['#planList', '#hudTop .tbar', '#target', '.reads > .panel', '#hudTR .mapcard']
        .flatMap(s => [...document.querySelectorAll(s)].filter(e => e.getClientRects().length)
            .map(e => [e.id || s, e.getBoundingClientRect()]));
    const hits = [];
    for (const [i, [a, p]] of boxes.entries()) for (const [b, q] of boxes.slice(i + 1)) {
        const wide = Math.min(p.right, q.right) - Math.max(p.left, q.left);
        const high = Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top);
        if (wide > 1 && high > 1) hits.push(a + ' / ' + b);
    }
    return hits;
}"""


@pytest.mark.parametrize("size", [(1024, 768), (900, 600), (768, 1024)])
@pytest.mark.django_db(transaction=True)
def test_on_a_tablet_the_hud_s_blocks_keep_apart_in_a_cadence_plan(page: Page, live_server, size):
    page.set_viewport_size({"width": size[0], "height": size[1]})
    _trainer_in_its_menu(page, live_server)
    _ride_plan(page)
    page.evaluate("() => { settings.mode = 'plan'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("drawFrame(200)")
    assert page.evaluate(_OVERLAPS) == []


@pytest.mark.django_db(transaction=True)
def test_the_hud_does_not_animate_for_a_reader_who_asked_for_less_motion(page: Page, live_server):
    page.emulate_media(reduced_motion="reduce")
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    durations = page.evaluate(
        "['#grade', '#vProg'].map(s => getComputedStyle(document.querySelector(s)).transitionDuration)"
    )
    assert durations == ["0s", "0s"]


@pytest.mark.django_db(transaction=True)
def test_a_cadence_plan_s_time_to_the_end_is_not_cut_off_on_a_phone_held_sideways(page: Page, live_server):
    page.set_viewport_size({"width": 844, "height": 390})
    page.add_init_script(_FRAMES)
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=kk")  # the longest words
    page.evaluate("() => { asleepS = Infinity; drawFrame(16); }")  # the page's clock is the test's
    came_to_its_menu(page)
    _ride_plan(page)
    page.evaluate("() => { settings.mode = 'plan'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("drawFrame(200)")
    left, edge = page.evaluate(
        "() => ['#plLeft', '#planList'].map(s => document.querySelector(s).getBoundingClientRect().right)"
    )
    assert left <= edge, (left, edge)


def _luminance(rgb: str) -> float:
    def linear(channel: int) -> float:
        c = channel / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (linear(int(v)) for v in re.findall(r"\d+", rgb)[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


@pytest.mark.parametrize("state", ["act-ok", "act-near", "act-off"])
@pytest.mark.django_db(transaction=True)
def test_the_cadence_against_the_target_reads_over_a_light_sky(page: Page, live_server, state):
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    colour, weight, size = page.evaluate(
        """state => { const cad = document.querySelector('#vCad'); cad.className = state;
            const c = getComputedStyle(cad); return [c.color, c.fontWeight, parseFloat(c.fontSize)]; }""",
        state,
    )
    # the HUD's panel, rgba(11,17,24,.58), over a light sky (170,205,235)
    panel = "rgb(78, 96, 113)"
    lighter, darker = sorted((_luminance(colour), _luminance(panel)), reverse=True)
    # bold from 18.66 px is large text, which WCAG asks 3:1 of
    assert int(weight) >= 700 and size >= 18.66, (weight, size)
    assert (lighter + 0.05) / (darker + 0.05) >= 3, colour


# Chrome on a computer, whatever the suite runs as: on an iPhone ("webkit, iPhone 15") no device opens by itself
_ON_A_COMPUTER = """for (const [name, value] of [['userAgent', 'Mozilla/5.0 (X11; Linux x86_64) Chrome/149.0.0.0'],
        ['maxTouchPoints', 0]]) Object.defineProperty(navigator, name, { value, configurable: true });"""


def _bluetooth(reopens: bool, stored: dict | None = None, found: bool = True, refuses: str = "") -> str:
    """A computer's Bluetooth with one heart rate monitor in reach; `reopens` gives it getDevices(), as Chrome
    has behind its permissions flag. What the chooser was asked is in `chooserAsked`. Not `found`, the browser has
    not searched since it started, as Chrome on a Mac: the monitor is out of its reach until the chooser searches,
    and the rider closes the chooser. `refuses` "link": the monitor never takes a connection; "services": it takes
    one and shows none of its services; "chooser": the browser opens no chooser for the site."""
    preset = "".join(
        f"localStorage.setItem('virtual-ride:{k}', {json.dumps(json.dumps(v))});" for k, v in (stored or {}).items()
    )
    return (
        """(() => {
        const characteristic = { addEventListener() {}, startNotifications: async () => {} };
        const server = { getPrimaryService: async uuid => {
            if (REFUSES === 'services' || parseInt(uuid, 16) !== 0x180D)
                throw new DOMException('No Services matching UUID ' + uuid + ' found in Device.', 'NotFoundError');
            return { getCharacteristic: async () => characteristic };
        } };
        const hrm = { id: 'hr-1', name: 'HRM Pro', watched: false, forgotten: false, addEventListener() {},
            gatt: { connect: async () => {
                if (!window.found) throw new DOMException('Bluetooth Device is no longer in range.', 'NetworkError');
                if (REFUSES === 'link') throw new DOMException('Connection attempt failed.', 'NetworkError');
                return server;
            }, disconnect() {} } };
        hrm.watchAdvertisements = async () => { hrm.watched = true; };
        hrm.forget = async () => { hrm.forgotten = true; };
        window.hrm = hrm; window.chooserAsked = []; window.found = FOUND;
        const bluetooth = { requestDevice: async options => {
            chooserAsked.push(options);
            if (REFUSES === 'chooser') throw new DOMException('Bluetooth is not allowed here.', 'SecurityError');
            if (window.found) return hrm;
            window.found = true; throw new DOMException('User cancelled the requestDevice() chooser.', 'NotFoundError');
        } };
        if (REOPENS) bluetooth.getDevices = async () => [hrm];
        Object.defineProperty(navigator, 'bluetooth', { value: bluetooth, configurable: true });
        ON_A_COMPUTER
        if (!sessionStorage.getItem('preset')) { sessionStorage.setItem('preset', '1'); PRESET }
    })()""".replace("REOPENS", str(reopens).lower())
        .replace("ON_A_COMPUTER", _ON_A_COMPUTER)
        .replace("PRESET", preset)
        .replace("FOUND", str(found).lower())
        .replace("REFUSES", json.dumps(refuses))
    )


def _listed(page: Page) -> list[str]:
    return page.locator("#devList li").evaluate_all(
        "items => items.map(li => li.innerText.replace(/\\s+/g, ' ').trim())"
    )


@pytest.mark.django_db(transaction=True)
def test_a_connected_device_is_listed_again_when_the_page_opens_next_time(page: Page, live_server):
    page.add_init_script(_bluetooth(reopens=False))
    _trainer_in_its_menu(page, live_server)
    # devices are kept for the rider the site names, once it has (review, 2026-12-06): what is read after waits for it
    page.wait_for_function("Sensors.known", polling=100)
    page.click("#btnConnect")
    expect(page.locator("#devList li")).to_have_count(1)
    assert json.loads(page.evaluate("localStorage.getItem('virtual-ride:devices')")) == [
        {"id": "hr-1", "name": "HRM Pro"}
    ]
    page.reload()
    page.evaluate("drawFrame(16)")
    # the devices come once the site says whose they are
    expect(page.locator("#devList li")).to_have_count(1)
    assert _listed(page) == ["Bluetooth: HRM Pro not connected Connect Forget"]
    expect(page.locator("#btAuto")).not_to_be_checked()


@pytest.mark.django_db(transaction=True)
def test_connect_opens_the_chooser_with_the_remembered_device_alone(page: Page, live_server):
    page.add_init_script(_bluetooth(reopens=False, stored={"devices": [{"id": "old-id", "name": "HRM Pro"}]}))
    _trainer_in_its_menu(page, live_server)
    page.locator("#devList li").get_by_role("button", name="Connect: Bluetooth: HRM Pro", exact=True).click()
    expect(page.locator("#devList li small")).to_have_text("connected")
    assert page.evaluate("chooserAsked.map(o => o.filters)") == [[{"name": "HRM Pro"}]]
    # the browser gave it another id: one entry for it still, under the new id
    assert json.loads(page.evaluate("localStorage.getItem('virtual-ride:devices')")) == [
        {"id": "hr-1", "name": "HRM Pro"}
    ]


@pytest.mark.django_db(transaction=True)
def test_with_the_box_on_remembered_devices_connect_as_the_page_opens(page: Page, live_server):
    stored = {"devices": [{"id": "hr-1", "name": "HRM Pro"}], "btAuto": True}
    page.add_init_script(_bluetooth(reopens=True, stored=stored))
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#devList li small")).to_have_text("connected")
    expect(page.locator("#btAuto")).to_be_checked()
    assert page.evaluate("[chooserAsked.length, hrm.watched]") == [0, True]


@pytest.mark.django_db(transaction=True)
def test_remembered_devices_the_browser_has_not_found_yet_come_in_once_its_chooser_searches(page: Page, live_server):
    """They connected only once the rider pressed Connect a device: Chrome reaches a device only after it searched. The
    page offers that search for them by name once they have had their time to come in (the maintainer, 2026-12-04)."""
    stored = {"devices": [{"id": "hr-1", "name": "HRM Pro"}], "btAuto": True}
    opened = datetime.datetime(2026, 12, 4, 9, 0, tzinfo=datetime.UTC)
    page.clock.install(time=opened)
    page.add_init_script(_bluetooth(reopens=True, stored=stored, found=False))
    _trainer_in_its_menu(page, live_server)
    # the first try as the page opened says why too, before any try again
    expect(page.locator("#devList li small")).to_have_text(
        "reconnecting, the browser said: NetworkError: Bluetooth Device is no longer in range."
    )
    # offered as the devices are listed, not 8 s later under the member's finger: nothing below it moves then, its
    # words only turn to a warning (review, 2026-12-04)
    expect(page.locator("#findBox")).to_be_visible()
    expect(page.locator("#findWhat")).to_have_text(page.evaluate("t('dev.findWhat', { names: 'HRM Pro' })"))
    expect(page.locator("#findWhat")).not_to_have_class(re.compile(r"\bwarn\b"))
    below = page.evaluate("JSON.stringify($('#btAuto').getBoundingClientRect())")
    page.evaluate("takeTime(9000)")
    page.clock.run_for(1100)
    expect(page.locator("#findWhat")).to_have_class(re.compile(r"\bwarn\b"))
    assert page.evaluate("JSON.stringify($('#btAuto').getBoundingClientRect())") == below
    # the chooser searches for it alone, the rider closes it, and the page connects the monitor at once: its own tries
    # stopped from here, only the search's wakes it
    page.clock.pause_at(opened + datetime.timedelta(minutes=1))
    page.click("#btnFind")
    expect(page.locator("#devList li small")).to_have_text("connected")
    assert page.evaluate("chooserAsked.map(o => o.filters)") == [[{"name": "HRM Pro"}]]
    expect(page.locator("#findBox")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_the_menu_offers_the_search_as_its_devices_are_listed(page: Page, live_server):
    # with "Connect automatically" off the box came on the page's next look, a second later, moving what is below it
    # (review, 2026-12-04): it comes with the list -- the page's looks each second held back here
    page.add_init_script("window.setInterval = () => 0")
    page.add_init_script(_bluetooth(reopens=True, stored={"devices": [{"id": "hr-1", "name": "HRM Pro"}]}))
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#devList li")).to_have_count(1)
    expect(page.locator("#findBox")).to_be_visible()
    expect(page.locator("#findWhat")).to_have_text(page.evaluate("t('dev.findPick', { names: 'HRM Pro' })"))


def _riding_without_the_strap(page: Page, live_server, lang: str = "en", waited: bool = True) -> None:
    """A free ride begun with the heart rate monitor remembered and out of the browser's reach, its time to come in
    by itself over where `waited`."""
    stored = {"devices": [{"id": "hr-1", "name": "HRM Pro"}], "btAuto": True}
    page.add_init_script(_bluetooth(reopens=True, stored=stored, found=False))
    _trainer_in_its_menu(page, live_server, lang)
    page.evaluate("() => { pickRoute('center'); settings.mode = 'free'; $('#bots').value = '0'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    if waited:
        page.evaluate("takeTime(9000)")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("button", ["#hudFind", "#btnFindPause"])
def test_a_device_woken_once_the_ride_has_begun_is_found_from_the_ride_and_its_pause(
    page: Page, live_server, button: str
):
    # (the maintainer, 2026-12-04) the trainer came in as the page opened; the strap put on and the pedals turned once
    # the ride had begun never did -- Chrome on a Mac reaches a device only while it searches, and a page searches only
    # through the chooser. Under the ride's figures and on its pause, the search for them
    _riding_without_the_strap(page, live_server)
    expect(page.locator("#hudFind")).to_be_visible()
    expect(page.locator("#hudFind")).to_have_text("Find devices")
    page.click("#btnPause")
    expect(page.locator("#pauseFind")).to_be_visible()
    expect(page.locator("#pauseFindWhat")).to_have_text(page.evaluate("t('dev.findWhat', { names: 'HRM Pro' })"))
    if button == "#hudFind":
        page.click("#btnResume")
    page.click(button)
    page.wait_for_function("Sensors.devs.some(d => d.status === 'online')", polling=100)
    assert page.evaluate("chooserAsked.map(o => o.filters)") == [[{"name": "HRM Pro"}]]
    expect(page.locator("#hudFind")).to_be_hidden()
    if button == "#hudFind":
        expect(page.locator("#pauseFind")).to_be_hidden()
        return
    # on the pause, in its card: the device in, the search gone (review, 2026-12-04)
    expect(page.locator("#pauseFindWhat")).to_have_text(page.evaluate("t('dev.back', { name: 'HRM Pro' })"))
    expect(page.locator("#btnFindPause")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("size", [{"width": 1280, "height": 800}, {"width": 360, "height": 740}])
def test_the_ride_s_search_and_banners_lie_over_none_of_the_ride_s_figures(page: Page, live_server, size):
    # the search under the ride's figures lay under a time trial's and a cool-down's banners, which stood at a fixed
    # height (review, 2026-12-04): all three follow one another in the figures' column
    page.set_viewport_size(size)
    _riding_without_the_strap(page, live_server)
    expect(page.locator("#hudFind")).to_be_visible()
    page.evaluate("['#coolBanner', '#ghostBanner', '#noSiteBanner'].forEach(s => $(s).classList.remove('hidden'))")
    hits = page.evaluate(
        """() => {
          const boxes = ['#hudTop .tbar', '#hudTop .prow', '#avgLine', '#coolBanner', '#ghostBanner', '#noSiteBanner',
                         '#hudFind']
            .map(s => [s, document.querySelector(s).getBoundingClientRect()]), out = [];
          for (const [i, [a, p]] of boxes.entries()) for (const [b, q] of boxes.slice(i + 1)) {
            const wide = Math.min(p.right, q.right) - Math.max(p.left, q.left);
            const high = Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top);
            if (wide > 1 && high > 1) out.push(a + ' / ' + b);
          }
          return out;
        }"""
    )
    assert hits == [], hits


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_search_s_warning_reads_on_the_pause_in_either_scheme(
    page: Page, live_server, scheme: Literal["light", "dark"]
):
    # its red words read 3.08:1 on the dark panel, where words of 13 px ask 4.5:1 (review, 2026-12-04)
    page.emulate_media(color_scheme=scheme)
    _riding_without_the_strap(page, live_server)
    page.click("#btnPause")
    expect(page.locator("#pauseFindWhat")).to_be_visible()
    assert contrast.legibility(page.locator("#pauseFindWhat")) >= 4.5


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("size", [{"width": 667, "height": 375}, _PHONE_FRAME])
def test_the_ride_s_banners_take_two_lines_rather_than_be_cut(page: Page, live_server, size):
    # in the column under the ride's figures, narrower than the screen, a Kazakh cool-down's words were cut on a phone
    # held sideways (review, 2026-12-04)
    page.set_viewport_size(size)
    _riding_without_the_strap(page, live_server, "kk")
    page.evaluate("['#coolBanner', '#ghostBanner', '#noSiteBanner'].forEach(s => $(s).classList.remove('hidden'))")
    cut = page.evaluate(
        """() => ['#coolBanner', '#ghostBanner', '#noSiteBanner'].filter(s => {
          const b = $(s), r = b.getBoundingClientRect();
          return !b.textContent.trim() || b.scrollWidth > b.clientWidth + 1 || r.left < 0 || r.right > innerWidth;
        })"""
    )
    assert cut == [], cut


@pytest.mark.django_db(transaction=True)
def test_the_pause_says_which_devices_are_not_connected_and_its_buttons_never_move(page: Page, live_server):
    # the member stopped to look: the devices not connected now, their 8 s over or not. The box neither comes nor goes
    # while the pause is open -- its buttons below shifted as it did (review, 2026-12-04): once the device is in, the
    # box is empty in its room
    _riding_without_the_strap(page, live_server, waited=False)
    page.click("#btnPause")
    expect(page.locator("#pauseFind")).to_be_visible()
    expect(page.locator("#pauseFindWhat")).to_have_text(page.evaluate("t('dev.findWhat', { names: 'HRM Pro' })"))
    resume = page.evaluate("JSON.stringify($('#btnResume').getBoundingClientRect())")
    page.evaluate("found = true; Sensors.devs.forEach(d => d.wakeUp())")  # the strap comes in by itself
    page.wait_for_function("Sensors.devs.some(d => d.status === 'online')", polling=100)
    # said in the card, not under it, the search gone, the box in its room (review, 2026-12-04)
    expect(page.locator("#pauseFindWhat")).to_have_text(page.evaluate("t('dev.back', { name: 'HRM Pro' })"))
    expect(page.locator("#pauseFindWhat")).not_to_have_class(re.compile(r"\bwarn\b"))
    expect(page.locator("#btnFindPause")).to_be_hidden()
    assert page.evaluate("JSON.stringify($('#btnResume').getBoundingClientRect())") == resume


@pytest.mark.django_db(transaction=True)
def test_the_pause_after_the_page_hid_names_the_devices_lost_meanwhile(page: Page, live_server):
    # the screen off mid-ride and the strap's link with it, and on a Mac the strap comes back only through a search
    # (review, 2026-12-04): the ride rides on while hidden (2026-12-05), and the pause its rider opens on the way back
    # offers the search, naming the strap
    stored = {"devices": [{"id": "hr-1", "name": "HRM Pro"}], "btAuto": True}
    page.add_init_script(_bluetooth(reopens=True, stored=stored))
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#devList li small")).to_have_text("connected")
    page.evaluate("() => { pickRoute('center'); settings.mode = 'free'; $('#bots').value = '0'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("phase = 'race'")
    shown = """hidden => { Object.defineProperty(document, 'hidden', { value: hidden, configurable: true });
        document.dispatchEvent(new Event('visibilitychange')); }"""
    page.evaluate(shown, True)
    expect(page.locator("#pauseM")).to_be_hidden()  # no pause: it rides on
    page.evaluate("found = false")  # out of the browser's reach once the screen was off
    page.evaluate(shown, False)
    page.click("#btnPause")
    expect(page.locator("#pauseFind")).to_be_visible()
    expect(page.locator("#pauseFindWhat")).to_have_text(page.evaluate("t('dev.findWhat', { names: 'HRM Pro' })"))


@pytest.mark.django_db(transaction=True)
def test_a_search_from_the_pause_moves_none_of_its_buttons_and_names_the_devices_still_out(page: Page, live_server):
    # a search's news in the pause's card, longer or shorter than the names it took the place of, moved its buttons 20
    # to 49 px: a second tap on the search landed on Resume, or on Leave without saving (review, 2026-12-04). Its news
    # read, the box names the devices still out again
    stored = {"devices": [{"id": "hr-1", "name": "HRM Pro"}], "btAuto": True}
    page.add_init_script(_bluetooth(reopens=True, stored=stored, found=False, refuses="chooser"))
    page.set_viewport_size({"width": 360, "height": 740})
    _trainer_in_its_menu(page, live_server, "ru")
    page.evaluate("() => { pickRoute('center'); settings.mode = 'free'; $('#bots').value = '0'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("takeTime(9000)")
    page.click("#btnPause")
    waiting = page.evaluate("t('dev.findWhat', { names: 'HRM Pro' })")
    expect(page.locator("#pauseFindWhat")).to_have_text(waiting)
    places = "JSON.stringify(['#btnResume', '#btnQuit'].map(s => $(s).getBoundingClientRect()))"
    before = page.evaluate(places)
    page.click("#btnFindPause")
    expect(page.locator("#pauseFindWhat")).to_have_text(page.evaluate("t('bt.blocked')"))
    assert page.evaluate(places) == before
    page.evaluate("takeTime(7000)")
    expect(page.locator("#pauseFindWhat")).to_have_text(waiting)
    assert page.evaluate(places) == before


@pytest.mark.django_db(transaction=True)
def test_the_ride_s_search_reads_over_the_lightest_sky(page: Page, live_server):
    # on the HUD's own panel its words read 4.3:1 over a white sky (review, 2026-12-04): the scene is drawn on a canvas
    # no contrast reading sees, so a white page stands under the see-through pill for it
    _riding_without_the_strap(page, live_server)
    expect(page.locator("#hudFind")).to_be_visible()
    page.evaluate("() => { document.documentElement.style.background = document.body.style.background = '#fff'; }")
    assert contrast.legibility(page.locator("#hudFind")) >= 4.5


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("size", [{"width": 375, "height": 667}, {"width": 360, "height": 640}])
def test_on_a_phone_held_upright_a_segment_s_window_lies_over_no_search(page: Page, live_server, size):
    # a Strava segment's window, drawn after the figures' column, lay over the search on a phone held upright,
    # "...evices" of it in sight (review, 2026-12-04): which is drawn on top, read where the two meet
    page.set_viewport_size(size)
    _riding_without_the_strap(page, live_server)
    expect(page.locator("#hudFind")).to_be_visible()
    seen = page.evaluate(
        """() => {
          $('#hud').classList.add('seg-on');
          const w = $('#segBox');
          w.classList.remove('hidden'); w.style.height = '260px'; w.style.pointerEvents = 'auto';
          const b = $('#hudFind'), r = b.getBoundingClientRect(), q = w.getBoundingClientRect();
          const meet = r.left < q.right && q.left < r.right && r.top < q.bottom && q.top < r.bottom;
          const top = document.elementFromPoint((Math.max(r.left, q.left) + Math.min(r.right, q.right)) / 2,
                                                (Math.max(r.top, q.top) + Math.min(r.bottom, q.bottom)) / 2);
          return { meet, search: !!top && (top === b || b.contains(top)) };
        }"""
    )
    assert seen == {"meet": True, "search": True}, seen


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("lang", "size"),
    [
        ("kk", {"width": 844, "height": 390}),
        ("en", {"width": 667, "height": 375}),
        ("kk", {"width": 667, "height": 375}),
    ],
)
def test_the_pause_s_search_leaves_its_buttons_in_sight_on_a_phone_held_sideways(page: Page, live_server, lang, size):
    # above the pause's buttons the search pushed them below its card on a phone held sideways, and under its words
    # its own button lay there, 5 px of it in sight (review, 2026-12-04): Resume and the search in sight, the card
    # not scrolled
    page.set_viewport_size(size)
    _riding_without_the_strap(page, live_server, lang)
    page.click("#btnPause")
    expect(page.locator("#pauseFind")).to_be_visible()
    seen = page.evaluate(
        """() => {
          const card = $('#pauseM .card').getBoundingClientRect(), seen = { scrolled: $('#pauseM .card').scrollTop };
          for (const s of ['#btnResume', '#btnFindPause']) {
            const b = $(s).getBoundingClientRect();
            seen[s] = b.top >= card.top && b.bottom <= card.bottom && b.top >= 0 && b.bottom <= innerHeight;
          }
          return seen;
        }"""
    )
    assert seen == {"scrolled": 0, "#btnResume": True, "#btnFindPause": True}, seen


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("button", ["#hudFind", "#btnFindPause"])
def test_a_search_from_the_ride_the_browser_refuses_says_so_where_it_is_seen(page: Page, live_server, button: str):
    # the devices' hint is the menu's, hidden in a ride: a search from the ride said nothing, and from the pause it said
    # it under the pause's card (review, 2026-12-04)
    stored = {"devices": [{"id": "hr-1", "name": "HRM Pro"}], "btAuto": True}
    page.add_init_script(_bluetooth(reopens=True, stored=stored, found=False, refuses="chooser"))
    _trainer_in_its_menu(page, live_server)
    # a race alone: a free ride's own word, said 5 s on, takes the toast from the one looked for on a slow runner
    page.evaluate("() => { pickRoute('center'); settings.mode = 'race'; $('#bots').value = '0'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("takeTime(9000)")
    # how long the ride's words are shown, each as it is said
    page.evaluate(
        """() => { window.toasts = []; const show = toast;
            toast = (words, s) => { toasts.push([words, s]); show(words, s); }; }"""
    )
    if button == "#btnFindPause":
        page.click("#btnPause")
    page.click(button)
    said = page.evaluate("t('bt.blocked')")
    if button == "#hudFind":  # the ride's words, shown, no card over them
        expect(page.locator("#toast")).to_have_text(said)
        expect(page.locator("#toast")).to_have_class(re.compile(r"\bshow\b"))
        expect(page.locator("#pauseM")).to_be_hidden()
        # a failure, and why: shown as long as the ride's other long words, not 4 s (review, 2026-12-04)
        assert [s for words, s in page.evaluate("toasts") if words == said] == [8]
        return
    expect(page.locator("#pauseFindWhat")).to_have_text(said)
    expect(page.locator("#pauseFindWhat")).to_have_class(re.compile(r"\bwarn\b"))
    # in the pause's card, in sight: nothing lies over the middle of its words
    assert page.evaluate(
        """() => { const e = $('#pauseFindWhat'), r = e.getBoundingClientRect();
                   const top = document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2);
                   return !!top && (top === e || e.contains(top)); }"""
    )


@pytest.mark.django_db(transaction=True)
def test_with_the_box_off_a_ride_offers_the_search_only_for_a_device_it_lost(page: Page, live_server):
    # a remembered device not used today -- a second bike's meter, "Connect automatically" off -- was offered under the
    # ride's figures and on every pause for the whole ride (the maintainer, 2026-12-04): in the menu only; one connected
    # on this visit and lost is searched for from the ride too
    stored = {"devices": [{"id": "hr-1", "name": "HRM Pro"}]}
    page.add_init_script(_bluetooth(reopens=False, stored=stored))
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#findBox")).to_be_visible()
    page.evaluate("() => { pickRoute('center'); settings.mode = 'free'; $('#bots').value = '0'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("takeTime(9000)")
    page.wait_for_timeout(1500)  # the page looks again each second
    expect(page.locator("#hudFind")).to_be_hidden()
    page.click("#btnPause")
    expect(page.locator("#pauseFind")).to_be_hidden()
    page.click("#btnResume")
    # connected on the way, then out of the browser's reach
    page.evaluate("Sensors.reopen(Sensors.saved[0])")
    page.wait_for_function("Sensors.devs.some(d => d.status === 'online')", polling=100)
    page.evaluate("found = false; Sensors.devs[0].onDisc(); takeTime(9000)")
    expect(page.locator("#hudFind")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_a_device_the_rider_disconnected_is_not_searched_for(page: Page, live_server):
    stored = {"devices": [{"id": "hr-1", "name": "HRM Pro"}], "btAuto": True}
    page.add_init_script(_bluetooth(reopens=True, stored=stored))
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#devList li small")).to_have_text("connected")
    page.get_by_role("button", name="Disconnect: Bluetooth: HRM Pro", exact=True).click()
    page.evaluate("takeTime(9000)")
    page.wait_for_timeout(1500)  # the page looks again each second
    expect(page.locator("#findBox")).to_be_hidden()
    # wanted again, and out of reach this time: searched for again
    page.evaluate("found = false")
    page.get_by_role("button", name="Connect: Bluetooth: HRM Pro", exact=True).click()
    page.evaluate("takeTime(9000)")
    expect(page.locator("#findBox")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_a_device_disconnected_while_a_try_brought_it_back_is_not_searched_for(page: Page, live_server):
    # the member disconnected the strap while a try to bring it back was under way: the try came in all the same, and
    # the search offered the strap again (review, 2026-12-04)
    stored = {"devices": [{"id": "hr-1", "name": "HRM Pro"}], "btAuto": True}
    page.add_init_script(_bluetooth(reopens=True, stored=stored))
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#devList li small")).to_have_text("connected")
    page.evaluate(
        """() => { const connect = hrm.gatt.connect, strap = window.strap = Sensors.devs[0];
            hrm.gatt.connect = () => new Promise(r => { window.release = () => r(connect()); });
            strap.onDisc(); strap.wakeUp(); }"""
    )
    page.wait_for_function("typeof release === 'function'", polling=100)
    page.get_by_role("button", name="Disconnect: Bluetooth: HRM Pro", exact=True).click()
    page.evaluate("release()")
    page.wait_for_function("strap.status === 'online'", polling=100)
    expect(page.locator("#findBox")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("reopens", "auto"), [(False, True), (True, False)])
def test_a_device_the_page_is_not_trying_is_chosen_in_the_search(page: Page, live_server, reopens: bool, auto: bool):
    # a browser that gives the site no remembered devices (getDevices: Chrome without its flag) connects none by
    # itself, nor does a page with "Connect automatically" off: the search's chooser lists them, and the one chosen
    # connects
    stored = {"devices": [{"id": "hr-1", "name": "HRM Pro"}], "btAuto": auto}
    page.add_init_script(_bluetooth(reopens=reopens, stored=stored))
    _trainer_in_its_menu(page, live_server)
    if auto:  # the box says which flag would let the page open it by itself, beside the search
        expect(page.locator("#btHint")).to_have_text(page.evaluate("t('bt.autoBlocked')"))
    page.evaluate("takeTime(9000)")
    expect(page.locator("#findBox")).to_be_visible()
    # chosen in the chooser, not waited for: the page is not trying it
    expect(page.locator("#findWhat")).to_have_text(page.evaluate("t('dev.findPick', { names: 'HRM Pro' })"))
    page.click("#btnFind")
    expect(page.locator("#devList li small")).to_have_text("connected")
    assert page.evaluate("chooserAsked.map(o => o.filters)") == [[{"name": "HRM Pro"}]]
    expect(page.locator("#findBox")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_the_desktop_app_searches_for_remembered_devices_itself_and_says_no_word_of_a_browser(page: Page, live_server):
    # in the app (the maintainer, 2026-12-13): under "Connect automatically" stood words about a browser and Chrome's
    # flag, and Bluetooth devices never came in by themselves. The app has no list of devices a site may open: it is
    # asked to search for the remembered ones by their names, and the one found comes in as one opened with the page
    stored = {"devices": [{"id": "account:hrm pro ", "name": "hrm pro "}], "btAuto": True}
    page.add_init_script(_bluetooth(reopens=False, stored=stored))
    page.add_init_script(
        """window.searched = []; window.desktop = { expectDevice() {}, asset: () => null, quality: 'low',
             searchDevices: async names => { searched.push(names); await Sensors.searched(names); return true; },
             stopSearch: async () => {} };"""
    )
    _trainer_in_its_menu(page, live_server)
    page.wait_for_function("searched.length > 0", polling=100)
    assert page.evaluate("searched[0]") == ["hrm pro "]
    # every device in reach is asked for: the app chooses among them by name, loosely, where a browser's own filter
    # would take the account's spelling letter for letter and find nothing
    assert page.evaluate("chooserAsked.map(o => [o.acceptAllDevices, o.filters === undefined])") == [[True, True]]
    expect(page.locator("#devList li small")).to_have_text("connected")
    # no word of a browser's flag, and the device known by the account's spelling of its name is the one connected:
    # one entry, not a second beside it (a space and a letter's case apart)
    expect(page.locator("#btHint")).not_to_have_text(page.evaluate("t('bt.autoBlocked')"))
    assert page.evaluate("Sensors.saved.map(s => [s.id, s.name])") == [["hr-1", "HRM Pro"]]
    assert page.evaluate("Sensors.wanted().length") == 0
    # gone to sleep, it is the page's own to wake, and asked for by its name too: the frame it was tried in may never
    # answer again, and the one found is taken in its place (issue #839)
    asked = page.evaluate(
        """async () => { searched.length = 0; const d = Sensors.devs[0]; let woken = 0;
             d.status = 'reconnecting'; d.wakeUp = () => { woken++; };
             const wait = () => new Promise(done => setTimeout(done, 2800));
             window.desktop.searchDevices = async names => { searched.push(names); await wait(); };
             await Sensors.appSearch(); return { names: searched[0], woken }; }"""
    )
    assert asked == {"names": ["HRM Pro"], "woken": 1}, asked
    # one that went away is waited for in the app's own words
    said = page.evaluate("t('dev.findApp', { names: 'HRM Pro' })")
    expect(page.locator("#findWhat")).to_have_text(said)
    assert said not in page.evaluate("['dev.findWhat', 'dev.findPick'].map(key => t(key, { names: 'HRM Pro' }))")


# where the ride's buttons, its profile and its figures stand, to tell that none of them moved
_RIDE_PLACES = """() => {
  return ['#profile', '#btnView', '#btnPhoto', '#btnPause', '.tbar', '.pbox', '#avgLine'].map(s => {
      const r = document.querySelector(s).getBoundingClientRect();
      return [s, Math.round(r.left), Math.round(r.top), Math.round(r.width)];
    }); }"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("lang", "width"), [("kk", 360), ("ru", 336), ("kk", 296), ("en", 296)])
def test_the_ride_s_search_fits_a_phone_and_moves_nothing_else(page: Page, live_server, lang: str, width: int):
    # among the ride's buttons it took the profile's room, down to none with ERG's button showing (gone since: the lock
    # under the plates holds a workout's power), and pushed Pause off a 296 px
    # frame in Kazakh (review, 2026-12-04): under the ride's figures it moves none of them
    page.set_viewport_size({"width": width, "height": 740})
    _riding_without_the_strap(page, live_server, lang, waited=False)
    expect(page.locator("#hudFind")).to_be_hidden()
    before = page.evaluate(_RIDE_PLACES)
    page.evaluate("takeTime(9000)")
    expect(page.locator("#hudFind")).to_be_visible()
    assert page.evaluate(_RIDE_PLACES) == before
    fit = page.evaluate(
        """() => {
          const b = $('#hudFind'), r = b.getBoundingClientRect();
          return { inside: b.scrollWidth <= b.clientWidth + 1 && b.scrollHeight <= b.clientHeight + 1,
                   onScreen: r.left >= 0 && r.right <= innerWidth, tall: r.height,
                   pause: $('#btnPause').getBoundingClientRect().right <= innerWidth };
        }"""
    )
    assert fit["inside"] and fit["onScreen"] and fit["tall"] >= 44 and fit["pause"], fit


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("refuses", ["link", "services"])
def test_a_device_that_would_not_connect_says_what_the_browser_answered(page: Page, live_server, refuses):
    # (the maintainer, 2026-11-29) a trainer seen but never connected on Windows: the page said only "try again"
    page.add_init_script(_bluetooth(reopens=False, refuses=refuses))
    _trainer_in_its_menu(page, live_server)
    page.click("#btnConnect")
    # a device with none of the services: the first refusal, the trainer's own service's
    said = (
        "NetworkError: Connection attempt failed."
        if refuses == "link"
        else "NotFoundError: No Services matching UUID 00001826-0000-1000-8000-00805f9b34fb found in Device."
    )
    expect(page.locator("#btHint")).to_have_text(page.evaluate("t('bt.failed')") + " The browser said: " + said)
    expect(page.locator("#devList li")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_a_device_lost_in_a_ride_says_once_why_it_did_not_connect_again(page: Page, live_server):
    page.add_init_script(_bluetooth(reopens=False))
    _trainer_in_its_menu(page, live_server)
    page.click("#btnConnect")
    expect(page.locator("#devList li small")).to_have_text("connected")
    page.evaluate(
        """() => {
            window.said = []; const shown = toast; toast = (m, d) => { said.push(m); shown(m, d); };
            phase = 'race'; window.found = false; Sensors.devs[0].onDisc();
        }"""
    )
    why = "NetworkError: Bluetooth Device is no longer in range."
    expect(page.locator("#devList li small")).to_have_text("reconnecting, the browser said: " + why)
    page.wait_for_function(
        "Sensors.devs[0].retries >= 2", polling=100, timeout=10000
    )  # a second try failed too, and said nothing
    assert page.evaluate("said") == [
        "Lost the connection to \u201cHRM Pro\u201d, reconnecting",
        "Could not reconnect \u201cHRM Pro\u201d, still trying. The browser said: " + why,
    ]


@pytest.mark.django_db(transaction=True)
def test_where_the_browser_cannot_reopen_a_device_the_box_says_what_to_turn_on(page: Page, live_server):
    stored = {"devices": [{"id": "hr-1", "name": "HRM Pro"}], "btAuto": True}
    page.add_init_script(_bluetooth(reopens=False, stored=stored))
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#btHint")).to_contain_text("chrome://flags/#enable-web-bluetooth-new-permissions-backend")
    assert _listed(page) == ["Bluetooth: HRM Pro not connected Connect Forget"]
    assert page.evaluate("chooserAsked.length") == 0


@pytest.mark.django_db(transaction=True)
def test_forget_drops_a_remembered_device_here_and_in_the_browser(page: Page, live_server):
    page.add_init_script(_bluetooth(reopens=True, stored={"devices": [{"id": "hr-1", "name": "HRM Pro"}]}))
    _trainer_in_its_menu(page, live_server)
    page.locator("#devList li").get_by_role("button", name="Forget: Bluetooth: HRM Pro", exact=True).click()
    expect(page.locator("#devList li")).to_have_count(0)
    assert page.evaluate("localStorage.getItem('virtual-ride:devices')") == "[]"
    page.wait_for_function("hrm.forgotten === true", polling=100)


def _browser_keeps(page: Page, stored: dict) -> None:
    """The settings this browser kept before: written once, ahead of the first page's own scripts, not on a reload."""
    page.add_init_script(
        "if (!sessionStorage.getItem('preset')) { sessionStorage.setItem('preset', '1');"
        f" localStorage.setItem('virtual-ride:settings', {json.dumps(json.dumps(stored))}); }}"
    )


def _member_on_the_trainer(page: Page, live_server, stored: dict | None = None) -> User:
    """A member signed in, the site's CSRF cookie fetched into the browser without opening a page of the site -- no
    page syncs on its own then, and the skin runs need none of these tests; `stored` is what this browser kept
    before."""
    member = User.objects.create_user(
        username="e2e_settings", email="e2e_settings@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )
    if stored is not None:
        _browser_keeps(page, stored)
    inject_session(page, live_server, member)
    page.request.get(f"{live_server.url}/en/accounts/profile/")
    return member


def _kept(member: User) -> tuple[dict, int] | None:
    from trainer.models import TrainerSettings

    kept = TrainerSettings.objects.filter(user=member).first()
    return (kept.data, kept.saved_at) if kept else None


@pytest.mark.django_db(transaction=True)
def test_a_member_s_settings_come_from_their_account_and_go_back_to_it(page: Page, live_server):
    from trainer.models import TrainerSettings

    member = _member_on_the_trainer(page, live_server)
    TrainerSettings.objects.create(user=member, data={"height": 191, "mass": 82, "circ": 2146}, saved_at=1000)
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#height")).to_have_value("191")
    expect(page.locator("#circ")).to_have_value("700\u00d730C")  # the tyre of the list its circumference names
    with page.expect_response(lambda r: r.url.endswith("/virtual-ride/settings") and r.request.method == "PUT"):
        page.fill("#mass", "77")
        page.dispatch_event("#mass", "change")
    kept = _kept(member)
    assert kept is not None, "nothing kept with the account"
    data, saved_at = kept
    assert (data["height"], data["mass"], data["circ"]) == (191, 77, 2146), data
    assert saved_at > 1000
    assert "synced" not in data and "unsent" not in data, "the browser's own marks stay with it"


@pytest.mark.django_db(transaction=True)
def test_the_rider_on_the_road_is_drawn_at_the_height_the_account_brings(page: Page, live_server):
    # (the maintainer, 2026-11-29) the preview took the account's height, the rider on the road kept the browser's
    from trainer.models import TrainerSettings

    member = _member_on_the_trainer(page, live_server, stored={"height": 182})
    TrainerSettings.objects.create(user=member, data={"height": 130, "mass": 27}, saved_at=1000)
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#height")).to_have_value("130")
    assert page.evaluate("[playerAvatar.g.scale.x, prev.model.g.scale.x]") == pytest.approx([130 / 178] * 2)


@pytest.mark.django_db(transaction=True)
def test_a_fresh_browser_never_sends_its_defaults_over_the_account(page: Page, live_server):
    member = _member_on_the_trainer(page, live_server)
    sent = []
    page.on("request", lambda r: sent.append(r.method) if r.url.endswith("/virtual-ride/settings") else None)
    _trainer_in_its_menu(page, live_server)
    page.wait_for_timeout(2500)  # past the pause a change waits before it is sent
    assert sent == ["GET"], sent
    assert _kept(member) is None


@pytest.mark.django_db(transaction=True)
def test_a_fresh_browser_rides_with_the_logged_weight_and_keeps_its_first_change_of_it(page: Page, live_server):
    # (review) the first change of the weight taken from Training's log was put back to the log's on its first push
    from training.models import WeightEntry

    member = _member_on_the_trainer(page, live_server)
    WeightEntry.objects.create(user=member, day=datetime.date(2026, 12, 20), kg="70", where=WeightEntry.Where.TRAINING)
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#mass")).to_have_value("70")
    with page.expect_response(lambda r: r.url.endswith("/virtual-ride/settings") and r.request.method == "PUT") as put:
        page.fill("#mass", "68")
        page.dispatch_event("#mass", "change")
    body, today = put.value.request.post_data_json or {}, page.evaluate("localDay(new Date())")
    assert body.get("adopted_kg") == 70 and body.get("day") == today, body
    page.wait_for_timeout(500)  # an answer that put the log's weight back would show by now
    expect(page.locator("#mass")).to_have_value("68")
    kept = _kept(member)
    assert kept is not None and kept[0]["mass"] == 68, kept
    logged = WeightEntry.objects.get(user=member, day=datetime.date.fromisoformat(today))
    assert float(logged.kg) == 68 and logged.where == WeightEntry.Where.RIDE


@pytest.mark.django_db(transaction=True)
def test_a_page_riding_with_the_logged_weight_takes_a_newer_one_typed_on_training(page: Page, live_server):
    # (review) the page that took 70 from the log rode with 70 after 72 was typed on Training
    from training.models import WeightEntry

    member = _member_on_the_trainer(page, live_server)
    WeightEntry.objects.create(user=member, day=datetime.date(2026, 12, 20), kg="70", where=WeightEntry.Where.TRAINING)
    WeightEntry.objects.create(user=member, day=datetime.date(2026, 12, 22), kg="72", where=WeightEntry.Where.TRAINING)
    _browser_keeps(page, {"mass": 70, "owner": member.pk, "synced": 0, "unsent": False, "adoptedKg": 70})
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#mass")).to_have_value("72")
    assert _kept(member) is None  # taken, not pushed: nothing changed here


@pytest.mark.django_db(transaction=True)
def test_settings_kept_in_this_browser_before_go_to_an_empty_account(page: Page, live_server):
    member = _member_on_the_trainer(page, live_server, stored={"height": 185, "mass": 70})
    with page.expect_response(lambda r: r.url.endswith("/virtual-ride/settings") and r.request.method == "PUT"):
        _trainer_in_its_menu(page, live_server)
    kept = _kept(member)
    assert kept is not None, "nothing kept with the account"
    assert (kept[0]["height"], kept[0]["mass"]) == (185, 70), kept


@pytest.mark.django_db(transaction=True)
def test_an_old_browser_s_settings_never_replace_the_account_s(page: Page, live_server):
    from trainer.models import TrainerSettings

    member = _member_on_the_trainer(page, live_server, stored={"height": 185, "mass": 70})
    TrainerSettings.objects.create(user=member, data={"height": 191, "mass": 82}, saved_at=1000)
    sent = []
    page.on("request", lambda r: sent.append(r.method) if r.url.endswith("/virtual-ride/settings") else None)
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#height")).to_have_value("191")
    page.wait_for_timeout(2500)  # past the pause a change waits before it is sent
    assert sent == ["GET"], sent
    assert _kept(member) == ({"height": 191, "mass": 82}, 1000)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("own_copy", [True, False])
def test_a_browser_another_member_used_never_sends_their_settings_into_this_one_s_account(
    page: Page, live_server, own_copy
):
    from trainer.models import TrainerSettings

    other = {
        "height": 185,
        "mass": 70,
        "hrmax": 200,
        "bikeKg": 12,
        "wind": {"on": True, "from": 90, "ms": 7},
        "start": {"from": "km", "km": 3},
        "owner": 987654,
        "synced": 5,
        "unsent": True,
    }
    member = _member_on_the_trainer(page, live_server, stored=other)
    if own_copy:
        TrainerSettings.objects.create(user=member, data={"height": 191, "mass": 82}, saved_at=1000)
    sent = []
    page.on("request", lambda r: sent.append(r.method) if r.url.endswith("/virtual-ride/settings") else None)
    _trainer_in_its_menu(page, live_server)
    page.wait_for_timeout(2500)  # past the pause a change waits before it is sent
    assert sent == ["GET"], sent
    # (the maintainer, 2026-11-29) nor shown: the account's copy takes the place of the other member's whole, and a
    # member who never rode here starts from the defaults: the maximum pulse, bike, wind and start were left on
    expect(page.locator("#height")).to_have_value("191" if own_copy else "178")
    expect(page.locator("#mass")).to_have_value("82" if own_copy else "75")
    expect(page.locator("#hrmax")).to_have_value("")  # nobody's own: the page rides from its placeholder's
    expect(page.locator("#bikeKg")).not_to_have_value("12")
    assert page.evaluate("[settings.wind.on, settings.start === undefined]") == [False, True]
    if own_copy:
        assert _kept(member) == ({"height": 191, "mass": 82}, 1000)
    else:
        assert _kept(member) is None


@pytest.mark.django_db(transaction=True)
def test_a_member_who_never_rode_here_sends_the_defaults_and_their_own_change_only(page: Page, live_server):
    other = {"height": 185, "mass": 70, "hrmax": 200, "bikeKg": 12, "owner": 987654, "synced": 5}
    member = _member_on_the_trainer(page, live_server, stored=other)
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#height")).to_have_value("178")
    with page.expect_response(lambda r: r.url.endswith("/virtual-ride/settings") and r.request.method == "PUT"):
        page.fill("#mass", "27")
        page.dispatch_event("#mass", "change")
    kept = _kept(member)
    assert kept is not None
    assert (kept[0]["mass"], kept[0]["height"], kept[0]["hrmax"]) == (27, 178, 185), kept
    assert kept[0]["bikeKg"] != 12, kept


@pytest.mark.django_db(transaction=True)
def test_a_change_not_sent_yet_goes_to_the_account_as_the_page_closes(page: Page, live_server):
    # (the maintainer, 2026-11-29) a change sent a moment and a half later stayed in the browser when the page closed
    member = _member_on_the_trainer(page, live_server)
    _trainer_in_its_menu(page, live_server)
    page.wait_for_function("Records.synced", polling=100)
    page.fill("#mass", "64")
    page.dispatch_event("#mass", "change")
    # the tests' own answers (conftest's routes) hold every request for a moment, and one held as its page goes is lost
    # with it on a busy computer (CI, 2026-12-24): a reader's browser holds none
    page.unroute_all()
    page.goto("about:blank")  # going elsewhere, or signing out, before the pause is over
    for _ in range(100):
        kept = _kept(member)
        if kept:
            break
        page.wait_for_timeout(200)
    assert kept is not None and kept[0]["mass"] == 64, kept


@pytest.mark.django_db(transaction=True)
def test_the_calendar_box_is_kept_with_the_member_s_settings(page: Page, live_server):
    member = _member_on_the_trainer(page, live_server)
    _trainer_in_its_menu(page, live_server)
    page.wait_for_function("Records.synced", polling=100)
    with page.expect_response(lambda r: r.url.endswith("/virtual-ride/settings") and r.request.method == "PUT"):
        page.evaluate(
            "() => { const box = $('#mpEvent'); box.checked = true; box.dispatchEvent(new Event('change')); }"
        )
    kept = _kept(member)
    assert kept is not None and kept[0]["mpEvent"] is True, kept


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [360, 1280])
def test_a_setup_section_folds_by_its_header_and_the_next_visit_finds_it_folded(page: Page, live_server, width: int):
    # as the cabinet's sections do (the maintainer, 2026-12-09): the whole header a finger's tap, the others left as
    # they were
    page.set_viewport_size({"width": width, "height": 740})
    _trainer_in_its_menu(page, live_server)
    header = page.locator("#hMode button")
    expect(header).to_have_attribute("aria-expanded", "true")
    header.scroll_into_view_if_needed()
    wide, high = header.evaluate(_REACH)
    assert wide >= 44 and high >= 44, (wide, high)
    header.click()
    expect(header).to_have_attribute("aria-expanded", "false")
    expect(page.locator("#modeSeg")).to_be_hidden()
    expect(page.locator("#cities")).to_be_visible()
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#hMode button")).to_have_attribute("aria-expanded", "false")
    expect(page.locator("#modeSeg")).to_be_hidden()
    page.locator("#hMode button").click()
    expect(page.locator("#modeSeg")).to_be_visible()
    assert page.evaluate("settings.folded") == []


@pytest.mark.django_db(transaction=True)
def test_the_sections_a_member_folds_are_kept_in_their_account(page: Page, live_server):
    from trainer.models import TrainerSettings

    member = _member_on_the_trainer(page, live_server)
    TrainerSettings.objects.create(user=member, data={"folded": ["friends"]}, saved_at=1000)  # on another device
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#hMp button")).to_have_attribute("aria-expanded", "false")
    expect(page.locator("#fMp")).to_be_hidden()
    with page.expect_response(lambda r: r.url.endswith("/virtual-ride/settings") and r.request.method == "PUT"):
        page.locator("#hRider button").click()
    kept = _kept(member)
    assert kept is not None and kept[0]["folded"] == ["friends", "rider"], kept


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("folded", ["friends", {"friends": True}])
def test_folds_an_account_keeps_as_anything_but_a_list_fold_nothing(page: Page, live_server, folded):
    # the settings can be written through the API: a word would fold by its letters, an object stop the menu
    from trainer.models import TrainerSettings

    member = _member_on_the_trainer(page, live_server)
    TrainerSettings.objects.create(user=member, data={"folded": folded, "height": 191}, saved_at=1000)
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#height")).to_have_value("191")  # the account's copy came
    expect(page.locator("#hMp button")).to_have_attribute("aria-expanded", "true")
    page.locator("#hMp button").click()
    expect(page.locator("#fMp")).to_be_hidden()
    assert page.evaluate("settings.folded") == ["friends"]


@pytest.mark.django_db(transaction=True)
def test_a_group_s_link_opens_the_folded_friends_section_for_that_visit_alone(page: Page, live_server):
    _browser_keeps(page, {"folded": ["friends"]})
    _trainer_in_its_menu(page, live_server, query="&group=7")
    # a guest is asked there to sign in to join what the link named
    expect(page.locator("#mpStatus")).to_contain_text(page.evaluate("t('mp.guestLinked')"))
    expect(page.locator("#hMp button")).to_have_attribute("aria-expanded", "true")
    assert page.evaluate("settings.folded") == ["friends"]
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#fMp")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_a_workout_that_waits_opens_its_folded_section_to_say_why(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='plan']")
    page.locator("#hMode button").click()
    expect(page.locator("#fMode")).to_be_hidden()
    # a workout from intervals.icu picked and not loaded
    page.evaluate(
        """() => {
            Records.me = { authenticated: true, intervals_connected: true };
            settings.planPick = { src: 'icu', id: 9 }; Icu.plan = null;
        }"""
    )
    page.click("#btnStart")
    expect(page.locator("#fMode")).to_be_visible()
    assert page.evaluate("[phase, settings.folded]") == ["menu", ["mode"]]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("whose", [987654, None])
def test_a_guest_sees_neither_settings_nor_records_a_member_left_in_the_browser(page: Page, live_server, whose):
    # a member signed out: a guest has never ridden; a guest's own settings, kept before, stay -- their records are the
    # open page's alone (js/guest.js)
    kept = {"height": 185, "mass": 70, "owner": whose, "synced": 5 if whose else 0}
    records = {
        "v": 1,
        "owner": whose,
        "routes": {},
        "peaks": {},
        "maxSpeed": None,
        "totals": {"rides": 3, "dist": 30000, "gain": 100, "time": 3600},
        "history": [{"date": "2026-11-01", "route": "sokol", "dist": 10000, "time": 1200}],
    }
    page.add_init_script(
        f"localStorage.setItem('virtual-ride:settings', {json.dumps(json.dumps(kept))});"
        f" localStorage.setItem('virtual-ride:records', {json.dumps(json.dumps(records))});"
    )
    _trainer_in_its_menu(page, live_server)
    page.wait_for_function("Records.rider === null", polling=100)
    expect(page.locator("#height")).to_have_value("178" if whose else "185")
    assert page.evaluate("[Records.data.totals.rides, Records.data.history.length]") == [0, 0]


@pytest.mark.django_db(transaction=True)
def test_a_guest_s_totals_leave_demo_rides_out_as_a_member_s_do(page: Page, live_server):
    # a demo ride's kilometres were not ridden (the maintainer, 2026-12-09): listed, never counted
    _trainer_in_its_menu(page, live_server)
    kept = page.evaluate(
        """() => {
            Records.data = Records.empty();
            const ride = { id: 'r', date: Date.now(), route: 'center', time: 600, dist: 5, avgSpeed: 30, avgPower: 200,
                           real: true, demo: false, maxSpeed: 40, gain: 20, place: 1, of: 1, char: settings.char };
            Records.add({ ...ride, demo: true }, []);
            Records.addWorkout({ ...ride, kind: 'plan', demo: true }, []);
            Records.add(ride, []);
            renderRecords();
            return [Records.data.totals, Records.data.history.length, $('#recTotals .v').textContent];
        }"""
    )
    assert kept == [{"rides": 1, "dist": 5, "gain": 20, "time": 600}, 3, "1"], kept


def _devices_of(page: Page, kept: dict) -> None:
    page.add_init_script(
        "".join(f"localStorage.setItem('virtual-ride:{k}', {json.dumps(json.dumps(v))});" for k, v in kept.items())
    )


@pytest.mark.django_db(transaction=True)
def test_each_rider_s_devices_are_their_own_in_one_browser(page: Page, live_server):
    # (the maintainer, 2026-11-29) the devices went from one member to the next as the settings did
    member = _member_on_the_trainer(page, live_server)
    _devices_of(
        page,
        {
            "devices": [{"id": "g", "name": "Guest strap"}],
            "btAuto": True,
            "devices:987654": [{"id": "o", "name": "Their trainer"}],
            "btAuto:987654": True,
            f"devices:{member.pk}": [{"id": "m", "name": "My trainer"}],
        },
    )
    page.add_init_script(_bluetooth(reopens=True))
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#devList li")).to_have_count(1)
    assert _listed(page) == ["Bluetooth: My trainer not connected Connect Forget"]
    expect(page.locator("#btAuto")).not_to_be_checked()


@pytest.mark.django_db(transaction=True)
def test_the_account_s_devices_are_listed_in_a_browser_that_never_knew_them_one_press_from_connected(
    page: Page, live_server
):
    # (the maintainer, 2026-12-13) signed in to the desktop app, the settings came from the account, the devices not
    from trainer.models import TrainerSettings

    member = _member_on_the_trainer(page, live_server)
    devices = {"bt": ["HRM Pro", "KICKR 1234"], "ant": [{"id": "ant:120:777", "type": 120, "number": 777}]}
    TrainerSettings.objects.create(user=member, data={"height": 191, "devices": devices}, saved_at=1000)
    page.add_init_script(_bluetooth(reopens=False))
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#devList li")).to_have_count(3)
    listed = _listed(page)
    assert listed[:2] == [
        "Bluetooth: HRM Pro not connected Connect Forget",
        "Bluetooth: KICKR 1234 not connected Connect Forget",
    ], listed
    assert "777" in listed[2] and "not connected" in listed[2], listed
    # one press: the browser's chooser is asked for the device by its name, and it is this browser's own from then on
    page.locator("#devList li", has_text="HRM Pro").get_by_role("button", name="Connect").click()
    expect(page.locator("#devList li", has_text="HRM Pro").locator("small")).to_have_text("connected")
    assert page.evaluate("chooserAsked.at(-1).filters") == [{"name": "HRM Pro"}]
    kept = json.loads(page.evaluate("localStorage.getItem('virtual-ride:devices:' + Records.rider)"))
    assert kept == [{"id": "hr-1", "name": "HRM Pro"}, {"id": "account:KICKR 1234", "name": "KICKR 1234"}], kept
    # forgotten here, a device leaves the account's list: another browser forgets it too
    page.locator("#devList li", has_text="KICKR 1234").get_by_role("button", name="Forget").click()
    expect(page.locator("#devList li")).to_have_count(2)
    page.wait_for_function("!settings.unsent", polling=100)
    assert TrainerSettings.objects.get(user=member).data["devices"]["bt"] == ["HRM Pro"]


@pytest.mark.django_db(transaction=True)
def test_the_devices_a_browser_keeps_go_to_an_account_that_keeps_none_and_a_guest_s_go_nowhere(page: Page, live_server):
    from trainer.models import TrainerSettings

    member = _member_on_the_trainer(page, live_server, {"owner": None, "height": 185})
    TrainerSettings.objects.create(user=member, data={"height": 191}, saved_at=1000)
    _devices_of(
        page,
        {"devices": [{"id": "g", "name": "Guest strap"}], f"devices:{member.pk}": [{"id": "m", "name": "My trainer"}]},
    )
    page.add_init_script(_bluetooth(reopens=True))
    _trainer_in_its_menu(page, live_server)
    page.wait_for_function("settings.devices && !settings.unsent", polling=100)
    kept = TrainerSettings.objects.get(user=member).data
    # the member's own, with the account's settings as they were: the guest's strap stays the guest's
    assert (kept["devices"], kept["height"]) == ({"bt": ["My trainer"], "ant": []}, 191), kept


@pytest.mark.django_db(transaction=True)
def test_a_site_that_does_not_answer_lets_nothing_go(page: Page, live_server):
    # a network down is no guest: the member's settings, records and devices kept here stay theirs
    kept = {"height": 185, "mass": 70, "owner": 987654, "synced": 5, "unsent": True}
    records = {
        "v": 1,
        "owner": 987654,
        "routes": {},
        "peaks": {},
        "maxSpeed": None,
        "history": [],
        "totals": {"rides": 3, "dist": 30000, "gain": 100, "time": 3600},
    }
    _devices_of(page, {"settings": kept, "records": records, "devices:987654": [{"id": "o", "name": "Their trainer"}]})
    page.route("**/api/v1/virtual-ride/me", lambda route: route.abort())
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#devList li")).to_have_count(1)
    assert _listed(page) == ["Bluetooth: Their trainer not connected Connect Forget"]
    expect(page.locator("#height")).to_have_value("185")
    assert page.evaluate("[Records.data.totals.rides, settings.unsent]") == [3, True]


@pytest.mark.django_db(transaction=True)
def test_devices_kept_before_they_were_each_rider_s_go_with_the_member_whose_settings_the_browser_kept(
    page: Page, live_server
):
    member = _member_on_the_trainer(page, live_server)
    page.add_init_script(
        "if (!sessionStorage.getItem('legacy')) { sessionStorage.setItem('legacy', '1');"
        f" localStorage.setItem('virtual-ride:settings', JSON.stringify({{ owner: {member.pk}, synced: 5 }}));"
        """ localStorage.setItem('virtual-ride:devices', '[{"id": "hr-1", "name": "HRM Pro"}]');"""
        " localStorage.setItem('virtual-ride:btAuto', 'true'); }"
    )
    page.add_init_script(_bluetooth(reopens=True))
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#devList li small")).to_have_text("connected")
    mine = page.evaluate("localStorage.getItem('virtual-ride:devices:' + Records.rider)")
    assert (json.loads(page.evaluate("localStorage.getItem('virtual-ride:devices')")), json.loads(mine)) == (
        [],
        [{"id": "hr-1", "name": "HRM Pro"}],
    )


@pytest.mark.django_db(transaction=True)
def test_a_browser_without_bluetooth_or_usb_for_sites_offers_no_auto_connect(page: Page, live_server):
    page.add_init_script("Object.defineProperty(navigator, 'bluetooth', { value: undefined, configurable: true })")
    page.add_init_script("Object.defineProperty(navigator, 'usb', { value: undefined, configurable: true })")
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#btAuto")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_a_device_s_long_name_never_pushes_the_setup_sideways_on_a_narrow_phone(page: Page, live_server, lang):
    devices = [{"id": "a", "name": "Wahoo KICKR CORE 5D91XXXXLONG"}, {"id": "b", "name": ""}]
    page.add_init_script(f"localStorage.setItem('virtual-ride:devices', {json.dumps(json.dumps(devices))})")
    page.set_viewport_size(_PHONE_FRAME)
    _trainer_in_its_menu(page, live_server, lang)
    wide, room, sticking_out = page.evaluate(_SIDEWAYS)
    assert wide <= room and not sticking_out, (wide, room, sticking_out)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_a_menu_s_longest_choice_never_pushes_the_setup_sideways_on_a_narrow_phone(page: Page, live_server, lang):
    page.set_viewport_size(_PHONE_FRAME)
    _trainer_in_its_menu(page, live_server, lang)
    page.click("#modeSeg [data-mode='race']")  # the opponents' menu and their level's stand in it alone
    page.evaluate(
        "document.querySelectorAll('.setup select').forEach(menu => {"
        " const longest = [...menu.options].sort((a, b) => b.text.length - a.text.length)[0];"
        " if (longest) menu.value = longest.value; })"
    )
    wide, room, sticking_out = page.evaluate(_SIDEWAYS)
    assert wide <= room and not sticking_out, (wide, room, sticking_out)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_a_route_s_card_and_its_profile_keep_inside_on_a_narrow_phone(page: Page, live_server, lang):
    page.set_viewport_size(_PHONE_FRAME)
    _trainer_in_its_menu(page, live_server, lang)
    # what stands past a card's padding edge, or a section's, named for a failure's message
    too_wide = page.evaluate("""() => {
      const out = [], routes = document.querySelector('#routes');
      if (routes.scrollWidth > routes.clientWidth)
        out.push('routes ' + routes.scrollWidth + ' > ' + routes.clientWidth);
      for (const card of routes.querySelectorAll('.route')) {
        const r = card.getBoundingClientRect(), cs = getComputedStyle(card);
        const edge = r.right - parseFloat(cs.paddingRight) - parseFloat(cs.borderRightWidth) + 0.5;
        for (const part of card.children) {
          const right = part.getBoundingClientRect().right;
          if (right > edge || part.scrollWidth > part.clientWidth)
            out.push(card.querySelector('b').textContent + ': ' + part.tagName
                     + ' ' + Math.round(right) + ' > ' + Math.round(edge));
        }
      }
      return out;
    }""")
    assert not too_wide, too_wide


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("size", [(390, 844), (1280, 720)], ids=["phone", "desktop"])
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_the_grade_a_trainer_is_given_is_read_whole_beside_the_road_s(page: Page, live_server, lang: str, size):
    """(audit, 2026-12-24) Of "trainer 4.3%" the card showed "trainer ..." or nothing: the per cent was cut off."""
    page.set_viewport_size({"width": size[0], "height": size[1]})
    _trainer_in_its_menu(page, live_server, lang)
    page.evaluate(
        """() => { const trainer = new BLEDev({ name: 'trainer' });
            trainer.status = 'online'; trainer.cpt = {}; trainer.ctrl = true;
            trainer.roles.add('trainer'); trainer.roles.add('power');
            Sensors.devs.push(trainer); settings.mode = 'race'; $('#bots').value = '0'; startRace(); }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    for sent in (4.3, -12.5):
        page.evaluate("sent => { Trainer.sent = sent; updateHUD(readInput(), 2 * sent / 100); }", sent)
        words, room, need = page.evaluate(
            "() => { const el = $('#uGrade'); return [el.textContent, el.clientWidth, el.scrollWidth]; }"
        )
        assert words == page.evaluate("sent => t('hud.onTrainer', { p: fmtPct(sent) })", sent)
        assert need <= room, (words, need, room)


@pytest.mark.django_db(transaction=True)
def test_kazakh_days_are_written_in_kazakh_whatever_the_browser_knows(page: Page, live_server):
    """(audit, 2026-12-24) Chrome has no Kazakh dates: a ride's card said "M12 24, Thu 07:00", the history "2026 M12
    24" and an event's distance "4.4"."""
    _trainer_in_its_menu(page, live_server, "kk")
    day, planned, wait, card = page.evaluate(
        """() => { const at = new Date(2026, 11, 24, 7, 5).getTime(), far = Date.now() + 40 * 864e5;
            MP.offset = 0; MP.status = 'on'; mpSchedule = () => {};
            Records.me = Object.assign({}, Records.me || {}, { authenticated: true, user_id: 1 });
            MP.groups = [{ id: 7, route: 'center', route_name: 'Center', host: { user_id: 2, name: 'Dana' },
                is_host: false, is_member: false, members: [], cancelled: false, kind: 'ride', wind_ms: 0,
                wind_from_deg: 0, start_at: new Date(far).toISOString(), loop: true, controls: [] }];
            renderMP();
            return [fmtDate(at), fmtDay('2026-12-24'), clockOf(new Date(far).toISOString()),
                    $('[data-gid="7"]').textContent]; }"""
    )
    assert re.fullmatch(r"2026 24 [^\W\d_]+\.", day), day  # the year first and bare, as the site's calendar writes it
    for words in (day, planned, wait):
        assert not re.search(r"[A-Za-z]", words), words
    assert not re.search(r"M\d\d", card), card
    assert page.evaluate("[numF(4.4, 1, 'kk'), numF(4.4, 1, 'en')]") == ["4,4", "4.4"]
