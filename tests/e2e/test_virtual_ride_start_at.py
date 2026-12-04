"""Where a ride starts along its route (the maintainer, 2026-11-29): from its start, from a kilometre, or where the
member finished last time -- and a ride or race together from its host's start -- with the start's arch moved there."""

import json

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _PHONE_FRAME, _SIDEWAYS, _trainer_in_its_menu

# the ride started on the chosen route, its countdown on
_START = "() => { startRace(); }"
_STARTED = "phase === 'countdown'"
# where the rider stands, the ride's start line and the route's own, and where each arch stands and whether it shows
_WHERE = """() => {
    const at = s => sampleAt(world.T, s, {});
    const near = (g, s) => { const o = at(s); return Math.hypot(g.position.x - o.x, g.position.z - o.z) < 1; };
    const a = world.arches;
    return { s: me.s, S0: world.S0, S00: world.S00, L: world.T.L, loop: world.T.loop,
             both: a.both ? { shown: a.both.visible, atStart: near(a.both, world.S0 + 8) } : null,
             start: a.start ? { shown: a.start.visible, atStart: near(a.start, world.S0 + 8) } : null,
             finish: a.finish ? { shown: a.finish.visible, atFinish: near(a.finish, world.FIN1) } : null };
}"""


def _choose(page: Page, route: str, start_from: str, km: str = "") -> None:
    page.evaluate(f"pickRoute('{route}')")
    page.select_option("#startFrom", start_from)
    if km:
        page.fill("#startKm", km)
        page.locator("#startKm").blur()  # as the rider moves on, to a route card or the start


def _ride_from(page: Page) -> dict:
    page.evaluate("() => { settings.mode = 'free'; }")
    page.evaluate(_START)
    page.wait_for_function(_STARTED, polling=100)
    return page.evaluate(_WHERE)


@pytest.mark.django_db(transaction=True)
def test_a_ride_starts_at_the_kilometre_chosen_under_the_start_s_arch_moved_there(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _choose(page, "center", "km", "2")
    expect(page.locator("#startKmField")).to_be_visible()
    expect(page.locator("#startHint")).to_contain_text(page.evaluate("kmWords(2000)"))
    where = _ride_from(page)
    assert where["S0"] == pytest.approx(where["S00"] + 2000) and where["s"] == pytest.approx(where["S0"]), where
    # a loop's one arch of both, moved: none left at the route's own start
    assert where["both"] == {"shown": True, "atStart": True}, where


@pytest.mark.django_db(transaction=True)
def test_a_kilometre_past_a_loop_s_end_is_held_at_its_limit(page: Page, live_server):
    # (the maintainer, 2026-11-29) the field takes no kilometre past the route's: a loop's, short of its line again
    _trainer_in_its_menu(page, live_server)
    length, limit = page.evaluate(
        "(() => { const r = ROUTES.find(r => r.id === 'center'); return [startSpan(r).L, startLimitKm(r)]; })()"
    )
    assert limit * 1000 < length
    _choose(page, "center", "km", str(round(length / 1000 + 1.5, 1)))
    expect(page.locator("#startKm")).to_have_value(str(limit))
    expect(page.locator("#startHint")).to_have_text(
        page.evaluate(f"t('start.loopMax', {{ len: kmWords({length}), km: kmWords({limit * 1000}) }})")
    )
    where = _ride_from(page)
    assert where["S0"] - where["S00"] == pytest.approx(limit * 1000, abs=0.5), where


@pytest.mark.django_db(transaction=True)
def test_a_kilometre_past_a_route_s_finish_is_held_short_of_it_and_the_finish_keeps_its_arch(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    span, limit = page.evaluate(
        "(() => { const r = ROUTES.find(r => r.id === 'farabi'); return [startSpan(r), startLimitKm(r)]; })()"
    )
    assert not span["loop"] and limit * 1000 <= span["max"]
    _choose(page, "farabi", "km", "50")
    expect(page.locator("#startKm")).to_have_value(str(limit))
    expect(page.locator("#startHint")).to_have_text(
        page.evaluate(
            f"t('start.clamped', {{ len: kmWords({span['L']}), km: kmWords({limit * 1000}),"
            " left: kmWords(START_LEFT_M) })"
        )
    )
    where = _ride_from(page)
    assert where["S0"] - where["S00"] == pytest.approx(limit * 1000), where
    assert where["start"] == {"shown": True, "atStart": True}, where
    assert where["finish"] == {"shown": True, "atFinish": True}, where


@pytest.mark.django_db(transaction=True)
def test_each_route_keeps_its_own_kilometre(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _choose(page, "center", "km", "2")
    _choose(page, "medeu", "km")
    expect(page.locator("#startKm")).to_have_value("")
    page.fill("#startKm", "5")
    page.locator("#startKm").blur()
    _choose(page, "center", "km")
    expect(page.locator("#startKm")).to_have_value("2")
    assert page.evaluate("settings.startKm") == {"center": 2, "medeu": 5}


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("route", ["center", "medeu"])
def test_a_kilometre_kept_past_the_route_s_limit_starts_where_the_field_says(page: Page, live_server, route):
    # (the maintainer, 2026-11-30) 56 kept from before on a 6.9 km loop said 6.8 km and started at 0.8, round the loop
    kept = {"route": route, "start": {"from": "km"}, "startKm": {route: 56}}
    page.add_init_script(f"localStorage.setItem('alatau:settings', {json.dumps(json.dumps(kept))})")
    _trainer_in_its_menu(page, live_server)
    limit = page.evaluate(f"startLimitKm(ROUTES.find(r => r.id === '{route}'))")
    expect(page.locator("#startKm")).to_have_value(str(limit))
    where = _ride_from(page)
    assert where["S0"] - where["S00"] == pytest.approx(limit * 1000, abs=0.5), where


@pytest.mark.django_db(transaction=True)
def test_the_kilometre_every_route_once_shared_goes_to_the_route_chosen(page: Page, live_server):
    kept = {"route": "medeu", "start": {"from": "km", "km": 56}}
    page.add_init_script(f"localStorage.setItem('alatau:settings', {json.dumps(json.dumps(kept))})")
    _trainer_in_its_menu(page, live_server)
    assert page.evaluate("[settings.startKm, settings.start]") == [{"medeu": 56}, {"from": "km"}]
    # shown at the route's limit, which is where the ride starts
    expect(page.locator("#startKm")).to_have_value(
        str(page.evaluate("startLimitKm(ROUTES.find(r => r.id === 'medeu'))"))
    )


@pytest.mark.django_db(transaction=True)
def test_the_next_ride_starts_where_the_last_one_on_the_route_ended(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _choose(page, "center", "begin")
    _ride_from(page)
    page.evaluate("() => { me.s = world.S00 + 3456.4; me.stats.dist = 3436; startMenu(); }")
    assert page.evaluate("settings.resume.center") == 3456
    # a ride from the start left on its line before riding: the last one ridden stays where it ended
    page.select_option("#startFrom", "begin")
    _ride_from(page)
    page.evaluate("startMenu()")
    assert page.evaluate("settings.resume.center") == 3456
    page.select_option("#startFrom", "last")
    expect(page.locator("#startHint")).to_have_text(page.evaluate("t('start.lastAt', { km: kmWords(3456) })"))
    where = _ride_from(page)
    assert where["S0"] - where["S00"] == 3456, where


@pytest.mark.django_db(transaction=True)
def test_a_route_from_one_place_to_another_ridden_to_its_finish_starts_from_its_beginning_next_time(
    page: Page, live_server
):
    _trainer_in_its_menu(page, live_server)
    _choose(page, "farabi", "last")
    _ride_from(page)
    page.evaluate("() => { me.s = world.FIN1; me.stats.dist = world.FIN1 - world.S0; startMenu(); }")
    assert page.evaluate("settings.resume.farabi") == 0
    expect(page.locator("#startHint")).to_have_text(page.evaluate("t('start.lastNone')"))
    where = _ride_from(page)
    assert where["S0"] == where["S00"], where


@pytest.mark.django_db(transaction=True)
def test_a_ride_together_starts_everyone_at_its_host_s_start_under_its_arch(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _choose(page, "center", "km", "4")  # the member's own choice gives way to the room's
    page.evaluate(
        """() => { groupRide = { gid: 7, startAt: Date.now() + 60000, raceAt: Date.now() + 60000, wind: null,
                                 race: null, kind: 'ride', startM: 1500, order: {} }; }"""
    )
    page.evaluate(_START)
    page.wait_for_function(_STARTED, polling=100)
    where = page.evaluate(_WHERE)
    assert where["S0"] - where["S00"] == 1500 and where["both"] == {"shown": True, "atStart": True}, where


@pytest.mark.django_db(transaction=True)
def test_the_room_s_start_is_said_on_its_card_and_sent_when_it_is_gathered(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _choose(page, "center", "km", "2.5")
    body = page.evaluate("mpRace({ start_in_s: 60 })")
    assert body["start_m"] == 2500, body


@pytest.mark.django_db(transaction=True)
def test_a_ride_from_further_on_sets_no_time_on_its_route(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    kept = page.evaluate(
        """() => {
            Records.data.routes = {};
            Records.add({ route: 'center', time: 600, dist: 3, avgSpeed: 30, maxSpeed: 40, startM: 3000 }, []);
            const partial = Records.data.routes.center ? Records.data.routes.center.time || null : null;
            Records.add({ route: 'center', time: 900, dist: 6.9, avgSpeed: 27, maxSpeed: 40, startM: 0 }, []);
            return [partial, Records.data.routes.center.time];
        }"""
    )
    assert kept == [None, 900], kept


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["kk"])
def test_the_start_s_choice_fits_a_320_px_phone(page: Page, live_server, lang):
    page.set_viewport_size(_PHONE_FRAME)
    _trainer_in_its_menu(page, live_server, lang=lang)  # the longest words
    _choose(page, "farabi", "km", "50")
    expect(page.locator("#startHint")).to_be_visible()
    wide, room, sticking_out = page.evaluate(_SIDEWAYS)
    assert wide <= room and not sticking_out, (wide, room, sticking_out)


@pytest.mark.django_db(transaction=True)
def test_a_route_out_and_back_started_further_on_gets_a_start_and_a_finish_of_its_own(page: Page, live_server):
    """No route is out and back today (each loops or goes from one place to another): Al-Farabi's line stands in."""
    _trainer_in_its_menu(page, live_server)
    _choose(page, "farabi", "begin")
    _ride_from(page)
    arches = page.evaluate(
        """() => {
            const T = world.T;
            const near = (g, s) => {
                const o = sampleAt(T, s, {}); return Math.hypot(g.position.x - o.x, g.position.z - o.z) < 1;
            };
            const w = { arches: { both: addArch(scenery, T, world.S00 + 8, 'both') }, T, back: true,
                        S00: world.S00, S0: world.S00 + 1000, FIN1: world.FIN1, route: world.route };
            placeArches(w);
            const moved = [w.arches.both.visible, w.arches.start.visible && near(w.arches.start, w.S0 + 8),
                           w.arches.finish.visible && near(w.arches.finish, w.FIN1)];
            w.S0 = w.S00; placeArches(w);  // from its start again: the one arch of both, the others gone
            return [moved, [w.arches.both.visible, w.arches.start.visible, w.arches.finish.visible]];
        }"""
    )
    assert arches == [[False, True, True], [True, False, False]], arches


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_every_start_choice_fits_its_menu_on_a_320_px_phone(page: Page, live_server, lang):
    """A select cuts the words it shows at its edge: each choice of the start and of the finish, measured in the
    select's own font, fits inside it."""
    page.set_viewport_size(_PHONE_FRAME)
    _trainer_in_its_menu(page, live_server, lang=lang)
    cut = page.evaluate(
        """() => ['#startFrom', '#finishAt'].flatMap(id => {
            const sel = document.querySelector(id), c = getComputedStyle(sel);
            const room = sel.clientWidth - parseFloat(c.paddingLeft) - parseFloat(c.paddingRight) - 16;  // the arrow's
            const g = document.createElement('canvas').getContext('2d');
            g.font = c.fontWeight + ' ' + c.fontSize + ' ' + c.fontFamily;
            return [...sel.options].filter(o => g.measureText(o.textContent).width > room).map(o => o.textContent);
        })"""
    )
    assert cut == [], cut


@pytest.mark.django_db(transaction=True)
def test_a_device_opening_on_the_account_s_settings_takes_the_ride_on_where_it_ended(page: Page, live_server):
    """The route, the start's choice and each route's end go with the account (the maintainer, 2026-11-29): another
    device, nothing changed on it, opens on the same route and starts where the member finished."""
    _trainer_in_its_menu(page, live_server)
    _choose(page, "farabi", "last")
    assert page.evaluate("[settings.route, settings.start.from, settings.unsent]") == ["farabi", "last", True]
    # the account's copy, as another device left it, arrives on a page still on the first route
    page.evaluate(
        """() => {
            const kept = { ...settings, route: 'medeu', start: { from: 'last', km: 0 }, resume: { medeu: 4321 } };
            routeSel = 'center'; takeSettings(kept, Date.now());
        }"""
    )
    assert page.evaluate("routeSel") == "medeu"
    expect(page.locator("#startHint")).to_have_text(page.evaluate("t('start.lastAt', { km: kmWords(4321) })"))
    where = _ride_from(page)
    assert where["S0"] - where["S00"] == 4321, where


@pytest.mark.django_db(transaction=True)
def test_a_ride_ended_on_its_results_keeps_where_it_ended_without_going_back_to_the_menu(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _choose(page, "center", "begin")
    _ride_from(page)
    page.evaluate("() => { phase = 'race'; raceT = 120; me.stats.dist = 2200; me.s = world.S00 + 2222; finishFree(); }")
    assert page.evaluate("[phase, settings.resume.center]") == ["done", 2222]


@pytest.mark.django_db(transaction=True)
def test_a_page_closed_in_the_middle_of_a_ride_keeps_where_it_was(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _choose(page, "center", "begin")
    _ride_from(page)
    page.evaluate(
        "() => { phase = 'race'; me.stats.dist = 1000; me.s = world.S00 + 1111; dispatchEvent(new Event('pagehide')); }"
    )
    assert page.evaluate("JSON.parse(localStorage.getItem('alatau:settings')).resume.center") == 1111


@pytest.mark.django_db(transaction=True)
def test_a_ride_started_at_the_u_turn_has_its_arch_across_the_road_at_its_middle(page: Page, live_server):
    # (the maintainer, 2026-12-04) started at Kyrbaltabay's U-turn, the start's arch stood askew: at the turn's line,
    # which leaves the road's middle there for the rider's turn from edge to edge. It stands across the road going on
    # past the turn, at its middle
    _trainer_in_its_menu(page, live_server)
    page.evaluate("pickRoute('kyrbaltabay-tuganbay')")
    page.select_option("#startFrom", "point")
    page.select_option("#startPoint", "u-turn")
    _ride_from(page)
    arch = page.evaluate(
        """() => {
          const a = world.arches, g = [a.both, a.start].find(x => x && x.visible), T = world.T;
          const ax = Math.sin(g.rotation.y), az = Math.cos(g.rotation.y), o = sampleAt(T, world.S0 + 8, {});
          let best = null;
          T.route.roads.filter(r => r.onward).forEach(r => {
            const q = onwardUnder(T, T.route.width, r).q; // the road as drawn
            for (let j = 0; j + 1 < q.length; j++) {
              const dx = q[j + 1].x - q[j].x, dz = q[j + 1].z - q[j].z, L = Math.hypot(dx, dz);
              const f = ((g.position.x - q[j].x) * dx + (g.position.z - q[j].z) * dz) / (L * L);
              if (f < 0 || f > 1) continue;
              const d = Math.hypot(g.position.x - q[j].x - dx * f, g.position.z - q[j].z - dz * f);
              if (!best || d < best.d) best = { d, along: Math.abs(ax * dx + az * dz) / L };
            }
          });
          return { off: best.d, along: best.along, line: Math.hypot(o.x - g.position.x, o.z - g.position.z) };
        }"""
    )
    # the turn's line a metre and more off the road's middle there, the arch on the middle, facing along the road
    assert arch["line"] > 1 and arch["off"] < 0.2 and arch["along"] > 0.999, arch


@pytest.mark.django_db(transaction=True)
def test_an_arch_inside_a_turn_on_the_road_stands_at_the_middle_of_the_road_as_drawn(page: Page, live_server):
    # the road going on past Kyrbaltabay's start runs straight under its turn, 3 m off its OpenStreetMap way, and an
    # arch inside the turn, at the way's middle, stood a post in the rider's lane (review, 2026-12-04). Every 2 m of
    # each turn on the road: the arch's middle on the road's as drawn, within ARCH_OFF_M (the route's line there)
    _trainer_in_its_menu(page, live_server)
    found = page.evaluate(
        """() => ROUTES.flatMap(r => {
          const onward = (r.roads || []).filter(x => x.onward && !x.ahead);
          if (!onward.length) return [];
          const T = buildTrack(r), out = ['seen:' + r.id], lines = onward.map(x => onwardUnder(T, r.width, x).q);
          const cov = onwardCover(T, onward, r.width);
          for (let s = 0; s < T.L; s += 2) {
            if (!cov[sampleOf(T, s)]) continue;
            const a = archAt(T, s), to = q => q.slice(1).map((p, j) => segDist(a.x, a.z, q[j].x, q[j].z, p.x, p.z));
            const off = Math.min(...lines.flatMap(to));
            if (off > ARCH_OFF_M + .01) {
              out.push(r.id + ': an arch ' + off.toFixed(1) + ' m off at ' + Math.round(s));
              break;
            }
          }
          return out;
        })"""
    )
    assert any(line.startswith("seen:") for line in found), "no route turns round on the road"
    faults = [line for line in found if not line.startswith("seen:")]
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_no_arch_on_a_lane_split_off_stands_a_post_on_either_way_s_asphalt(page: Page, live_server):
    # an arch over its own lane alone stood a post on the other way's asphalt where the two touch or part, about 290 m
    # of Medeu, a start at 8.3 or 12.6 km among them (review, 2026-12-04). Every 5 m along its lanes, the inner face
    # and the middle of each post off the road
    _trainer_in_its_menu(page, live_server)
    found = page.evaluate(
        """() => ROUTES.flatMap(r => {
          const T = buildTrack(r);
          if (!T.lane || !T.lane.includes(1)) return [];
          world = { T };
          const out = ['seen:' + r.id];
          for (let s = 0; s < T.L; s += 5) {
            if (!T.lane[sampleOf(T, s)]) continue;
            const a = archAt(T, s);
            for (const k of [-1, 1]) for (const d of [.6, 1]) {
              const at = k * (a.w / 2 + d);
              if (!onRoadOf(T, a.x + a.rx * at, a.z + a.rz * at)) continue;
              out.push(r.id + ': a post on the road at ' + s + ' m'); break;
            }
          }
          return out;
        })"""
    )
    assert any(line.startswith("seen:") for line in found), "no route has a lane split off"
    faults = [line for line in found if not line.startswith("seen:")]
    assert not faults, faults[:10]


@pytest.mark.django_db(transaction=True)
def test_a_checkpoint_kept_by_its_metre_finds_its_point_a_few_metres_off(page: Page, live_server):
    # Medeu's points laid again moved its cable car from 11854 to 11850 m: matched exactly, a member's tick was dropped
    # and a ride's checkpoint named by its kilometre (review, 2026-12-04)
    _trainer_in_its_menu(page, live_server)
    seen = page.evaluate(
        """() => {
          const r = ROUTES.find(r => r.id === 'medeu'), pts = routePoints(r), p = pts[Math.floor(pts.length / 2)];
          settings.controls = { medeu: [p.m + 4] };
          return { near: (pointNear(r, p.m + 4) || {}).m === p.m, kept: ownControls(r, 0, null).includes(p.m) };
        }"""
    )
    assert seen == {"near": True, "kept": True}, seen


@pytest.mark.django_db(transaction=True)
def test_a_ride_started_on_a_carriageway_has_its_arch_over_that_carriageway(page: Page, live_server):
    # (the maintainer, 2026-12-04) started at Medeu's rink, on the carriageway down from the island, the start's arch
    # spanned the route's whole width from the carriageway's line and stood a post on the island beside it: it spans
    # its own lane, posts a metre past each edge
    _trainer_in_its_menu(page, live_server)
    page.evaluate("pickRoute('medeu')")
    page.select_option("#startFrom", "point")
    page.select_option("#startPoint", "medeu-high-mountain-skating-rink")
    _ride_from(page)
    arch = page.evaluate(
        """() => {
          const a = world.arches, g = [a.both, a.start].find(x => x && x.visible), T = world.T;
          const i = sampleOf(T, world.S0 + 8), o = sampleAt(T, world.S0 + 8, {});
          g.updateWorldMatrix(true, true);
          const posts = g.children.filter(c => !Array.isArray(c.material))
            .map(c => c.localToWorld(new THREE.Vector3()));
          const lat = p => (p.x - o.x) * o.rx + (p.z - o.z) * o.rz;
          return { lane: T.lane[i], lo: T.mid[i] - T.half[i], hi: T.mid[i] + T.half[i],
                   posts: posts.map(lat).sort((x, y) => x - y) };
        }"""
    )
    assert arch["lane"] == 1, arch
    left, right = arch["posts"]
    assert left == pytest.approx(arch["lo"] - 1, abs=0.1) and right == pytest.approx(arch["hi"] + 1, abs=0.1), arch


@pytest.mark.django_db(transaction=True)
def test_a_ride_started_where_its_route_crosses_over_a_road_going_on_keeps_its_arch_on_its_own_road(
    page: Page, live_server
):
    # Granfondo's U-turn crosses over Al-Farabi, the avenue going on below in its cutting: the arch took the avenue for
    # the route's road, turned 77 degrees, a post in the rider's way (review, 2026-12-04). It stands across the route
    _trainer_in_its_menu(page, live_server)
    page.evaluate("pickRoute('granfondo')")
    page.select_option("#startFrom", "point")
    page.select_option("#startPoint", "u-turn-on-al-farabi-avenue")
    _ride_from(page)
    arch = page.evaluate(
        """() => {
          const a = world.arches, g = [a.both, a.start].find(x => x && x.visible);
          const o = sampleAt(world.T, world.S0 + 8, {});
          return { off: Math.hypot(g.position.x - o.x, g.position.z - o.z),
                   along: Math.abs(Math.sin(g.rotation.y) * o.tx + Math.cos(g.rotation.y) * o.tz) };
        }"""
    )
    assert arch["off"] < 0.01 and arch["along"] > 0.999, arch


@pytest.mark.django_db(transaction=True)
def test_an_arch_s_words_keep_their_shape_on_any_road(page: Page, live_server):
    # a wide road's checkpoint arch held its banner's canvas at 2048 px and drew its words a fifth wider (review,
    # 2026-12-04): each banner's canvas is as long for its height as the banner
    _trainer_in_its_menu(page, live_server)
    shapes = page.evaluate(
        """() => {
          if (!scene) {
            scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
          }
          return ROUTES.flatMap(r => {
            const T = buildTrack(r);
            return [ARCH, CONTROL_ARCH].map(size => {
              const g = addArch(new THREE.Group(), T, 100, 'START', size);
              const ban = g.children.find(c => Array.isArray(c.material));
              const img = ban.material[4].map.image, box = ban.geometry.parameters;
              return [r.id, +(img.width / img.height / (box.width / box.height)).toFixed(3)];
            });
          });
        }"""
    )
    assert shapes and all(abs(ratio - 1) < 0.01 for _, ratio in shapes), shapes
