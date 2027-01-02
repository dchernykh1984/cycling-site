"""Turning round on a road ridden there and back (issue #816): a press of the ride's button, or U, brakes the rider and
takes them over to the road's other side, at once or as soon as the road allows; none in a race, none round a loop."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu

# a rider on a route at `metre` of it, at `kmh`, nothing drawn; ridden on by `ride(seconds, until)`, a step of it noted
# each time: where they are, which way they face, where the camera stands and looks
_RIDE = """([route, metre, kmh, view]) => {
  phase = 'race'; cdT = -1; look.sway = 0; renderer.render = () => {}; setView(view, true);
  me.s = world.S0 + metre; me.v = kmh / 3.6;
  const at = new THREE.Vector3(); let t = 0;
  window.turnSteps = [];
  window.ride = (seconds, until = () => false) => {
    for (const end = t + seconds; t < end && !until();) {
      stepRide(.05, { P: 220, cad: 85, mode: 'power' }, t); t += .05;
      drawRidersApart(.05, false); updateCamera(.05, 85, me.v);
      const p = riderPos(me, {}); camera.getWorldDirection(at);
      turnSteps.push({ s: me.s, v: me.v, x: p.px, z: p.pz, dist: me.stats.dist, round: !!me.round,
        head: Math.atan2(p.tx, p.tz), look: Math.atan2(at.x, at.z),
        camera: Math.hypot(camera.position.x - p.px, camera.position.z - p.pz) });
    }
  };
  window.turned = (a, b) => Math.atan2(Math.sin(a - b), Math.cos(a - b)) * 180 / Math.PI;
}"""


def _riding(page: Page, live_server, route: str, metre: float, kmh: float = 30, view: str = "chase") -> None:
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        "id => { settings.mode = 'free'; settings.bots = 0; $('#bots').value = '0'; pickRoute(id); startRace(); }",
        route,
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate(_RIDE, [route, metre, kmh, view])


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("view", ["fpv", "steady", "near", "chase"])
def test_a_press_turns_the_rider_round_over_the_road_and_they_ride_back(page: Page, live_server, view: str):
    _riding(page, live_server, "medeu", 3000, view=view)
    page.evaluate("showTurn()")
    button = page.locator("#btnTurn")
    expect(button).to_be_visible()
    page.evaluate("ride(1)")
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#toast")).to_have_text(page.evaluate("t('turn.now')"))
    page.evaluate("ride(40, () => me.round && me.round.back && roundAt(me.round, me.s) > me.round.len + 3)")
    expect(button).to_have_attribute("aria-pressed", "false")
    page.evaluate("ride(8)")
    went = page.evaluate(
        """() => { const steps = turnSteps.slice(1).map((b, i) => [turnSteps[i], b]);
          const last = turnSteps[turnSteps.length - 1];
          return {
            leapt: Math.max(...steps.map(([a, b]) => Math.hypot(a.x - b.x, a.z - b.z) - Math.max(a.v, b.v) / 20)),
            swung: Math.max(...steps.map(([a, b]) => Math.abs(turned(a.head, b.head)))),
            looked: Math.max(...steps.map(([a, b]) => Math.abs(turned(a.look, b.look)))),
            about: Math.abs(turned(turnSteps[0].head, last.head)), alongside: Math.abs(turned(last.look, last.head)),
            far: Math.max(...turnSteps.map(r => r.camera)),
            slowest: Math.min(...turnSteps.map(r => r.v)) * 3.6, back: last.s - world.S0, onTop: world.T.L - 3000,
            rode: last.dist, lap: me.lap, timed: me.stats.routeLap, held: me.round,
          }; }"""
    )
    # no leap on the ground, no jerk of the rider or of the camera, which ends up looking along their way again
    assert went["leapt"] < 0.05 and went["swung"] < 3 and went["looked"] < 4, went
    assert went["about"] > 170 and went["alongside"] < 8 and went["far"] < 9, went
    assert 8 < went["slowest"] < 12, went
    # on the other way's metres now, which run on to the finish; the metres ridden their own; no lap, no time of one
    assert went["back"] == pytest.approx(went["onTop"], abs=60), went
    assert 30 < went["rode"] < 120 and went["lap"] == 0 and went["timed"] == -1 and went["held"] is None, went


@pytest.mark.django_db(transaction=True)
def test_where_the_two_ways_are_apart_the_turn_waits_and_a_second_press_takes_it_back(page: Page, live_server):
    # Medeu's two carriageways part from 8.30 to 8.94 km
    _riding(page, live_server, "medeu", 8500)
    page.evaluate("showTurn()")
    button = page.locator("#btnTurn")
    page.keyboard.press("u")  # by its key too
    expect(button).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#toast")).to_have_text(page.evaluate("t('turn.soon')"))
    page.evaluate("ride(20)")
    expect(button).to_have_attribute("aria-pressed", "true")
    assert page.evaluate("!me.round && me.s - world.S0 > 8550")
    button.click()
    expect(button).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#toast")).to_have_text(page.evaluate("t('turn.off')"))
    # asked for again, it comes once the ways are one road
    button.click()
    page.evaluate("me.s = world.S0 + 8900; turnSteps.length = 0; ride(60, () => me.round && me.round.back)")
    last = page.evaluate("turnSteps.filter(r => r.s - world.S0 < 12000).pop().s - world.S0")
    assert 8940 < last < 9020, last
    # and braking for it, a press takes it back too: they ride on
    page.evaluate("me.round = null; me.s = world.S0 + 3000; me.v = 9; askTurn(); ride(.5); askTurn(); ride(10)")
    assert page.evaluate("me.round === null && !me.turnAsked && me.s - world.S0 > 3040 && me.s - world.S0 < 4000")


@pytest.mark.django_db(transaction=True)
def test_where_traffic_keeps_left_the_rider_turns_to_the_right(page: Page, live_server):
    _riding(page, live_server, "olympus", 20000)
    sides = page.evaluate(
        """() => { askTurn(); ride(40, () => me.round && me.round.back);
          const arc = turnSteps.filter(r => r.round && r.v < 3), a = arc[0], b = arc[arc.length - 1];
          const right = { x: -Math.cos(a.head), z: Math.sin(a.head) };
          return { toRight: right.x * (b.x - a.x) + right.z * (b.z - a.z), lean: leanOf(me.vis) }; }"""
    )
    assert sides["toRight"] > 0 and sides["lean"] > 0, sides


@pytest.mark.django_db(transaction=True)
def test_a_route_has_the_button_where_its_road_is_ridden_both_ways_and_no_race_has_it(page: Page, live_server):
    _riding(page, live_server, "industrialka", 1000)
    # 1.48 to 3.98 km and back, the rest of it once
    can = page.evaluate("[1000, 2500, 5000, 7500, 9000].map(m => twinAt(world.T, world.S0 + m) != null)")
    assert can == [False, True, False, True, False]
    shown = page.evaluate(
        """() => { const here = () => { showTurn(); return !$('#btnTurn').classList.contains('hidden'); };
          const out = [here()];
          rideMode = 'plan'; out.push(here()); rideMode = 'race'; out.push(here());
          world.endless = true; out.push(here()); world.endless = false;
          askTurn(); out.push(!!me.turnAsked); return out; }"""
    )
    assert shown == [True, True, False, True, False]  # a ride together is a race without an end to the page
    both_ways = page.evaluate(
        "ROUTES.filter(r => { world = buildCourse(r); return turnable(world.T); }).map(r => r.id)"
    )
    assert both_ways == ["medeu", "kosmostantsiya", "industrialka", "ushkonyr", "kyrbaltabay-tuganbay", "olympus"]


@pytest.mark.django_db(transaction=True)
def test_a_lap_turned_on_is_no_lap_of_the_route_and_the_next_whole_one_is(page: Page, live_server):
    _riding(page, live_server, "industrialka", 0, kmh=40)
    told = page.evaluate(
        """() => { window.laps = []; const say = rideHooks.lap; rideHooks.lap = n => { laps.push(n); say(n); };
          me.s = world.S0; me.v = 11; me.stats.routeFrom = raceT; world.onceFromM = 0;
          ride(700, () => me.s - world.S0 > 3000); askTurn(); ride(1400, () => laps.length === 1);
          const st = me.stats;
          const first = { s: me.s - world.S0, dist: st.dist, time: st.routeT ?? null, laps: st.routeLaps || 0 };
          ride(1400, () => laps.length === 2);
          return { first, L: world.T.L, time: st.routeT, laps: st.routeLaps, said: laps }; }"""
    )
    first = told["first"]
    # round at 3.0 km, back on the metres from 7.2 km on: their lap's line after 4.9 km ridden, and no time for it
    assert first["s"] == pytest.approx(told["L"], abs=20) and first["dist"] < told["L"] * 0.6, told
    assert first["time"] is None and first["laps"] == 0, told
    assert told["laps"] == 1 and told["time"] > 300 and told["said"] == [2, 3], told


@pytest.mark.django_db(transaction=True)
def test_a_turn_is_kept_for_a_page_come_back_and_told_to_the_site_at_once(page: Page, live_server):
    _riding(page, live_server, "kosmostantsiya", 15000)
    asked = page.evaluate(
        """() => { let polls = 0; window.mpPoll = () => { polls++; }; MP.status = 'on'; clearTimeout(MP.timer);
          groupRide = { gid: 7, kind: 'ride' }; keptRideAt = Date.now(); localStorage.removeItem(RESUME_KEY);
          askTurn(); ride(30, () => me.round && me.round.back); mpKeepRide();
          const kept = JSON.parse(localStorage.getItem(RESUME_KEY));
          const told = () => ({ kept: kept.s, now: me.s, dist: kept.stats.dist, polls });
          return new Promise(done => setTimeout(() => done(told()), 50)); }"""
    )
    assert asked["kept"] == pytest.approx(asked["now"], abs=3) and asked["now"] > 40000 and asked["dist"] < 100, asked
    assert asked["polls"] == 1, asked
