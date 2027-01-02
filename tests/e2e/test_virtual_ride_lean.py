"""A rider leans into a bend and into another lane (issue #783; the maintainer, 2026-12-30): seen from outside the bike
leans, in first person the world does, by half the bike's angle, held steady the bars alone; and what turned a rider
sharply is smoothed."""

import itertools

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _trainer_in_its_menu

# what a test asks of a route: its course laid, nothing of it drawn; which way a rider keeping their line heads there;
# how sharply they turn over `m` metres either side, radians a metre, to the right above nought; their lean, degrees
_ASK = """window.lay = r => { world = buildCourse(r); window.kept = keepLane(r.width); };
window.route = id => ROUTES.find(r => r.id === id);
window.wayOf = s => riderHeading({ s, lane: kept });
window.turnAt = (s, m) => [s - m, s].reduce((sum, at) => { // by halves: round a turn on the road it is half a circle
  const by = wayOf(at) - wayOf(at + m);
  return sum + Math.atan2(Math.sin(by), Math.cos(by)) / 2 / m;
}, 0);
window.leans = (s, kmh) => leanOf({ s, v: kmh / 3.6 }) * 180 / Math.PI;
// the sharpest bend to the right of the course and the sharpest to the left
window.bends = () => {
  let right = 0, left = 0;
  for (let s = 0; s < world.T.L; s += 2) {
    if (turnAt(s, 8) > turnAt(right, 8)) right = s;
    if (turnAt(s, 8) < turnAt(left, 8)) left = s;
  }
  return [right, left];
};
// another rider put into the ride, one the test moves itself
window.another = (name, s, rank) => {
  const b = newRider(name, 0x3377cc, 75, s, me.lane);
  b.ch = charById('aybar'); b.rank = rank; addRiderModel(b, b.ch); bots.push(b);
  return b;
};"""


def _asked(page: Page, live_server) -> None:
    _trainer_in_its_menu(page, live_server)
    page.add_script_tag(content=_ASK)


def _ride(page: Page, live_server, route: str) -> None:
    _asked(page, live_server)
    page.evaluate(
        """id => { settings.mode = 'free'; settings.bots = 0; $('#bots').value = '0'; pickRoute(id); startRace(); }""",
        route,
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    # no swaying at the pedals and a straight lens: what is left of a movement is the lean's. And no picture drawn: a
    # thousand of them kept the browser's graphics busy for minutes after the test, and the next page did not open
    page.evaluate(
        """() => { phase = 'race'; cdT = -1; look.sway = 0; look.dist = 0; kept = keepLane(world.route.width);
          window.draw = renderer.render; renderer.render = () => {}; }"""
    )


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("route", ["medeu", "polis"])  # traffic on the right, traffic on the left
def test_a_rider_leans_to_the_inside_of_a_bend_the_faster_the_further_and_never_onto_a_pedal(
    page: Page, live_server, route: str
):
    _asked(page, live_server)
    # how far over the head of a figure put in the bend is, to the side its way 5 m before and after lies on
    bends = page.evaluate(
        """id => { lay(route(id)); return bends().map(s => [0, 10, 20, 30, 45].map(kmh => {
          const { g } = makeRider(charById('aybar')), vis = { s, lane: kept, side: 0, pull: 0, v: kmh / 3.6 };
          placeFigure(g, vis); g.updateMatrixWorld();
          const o = g.position, a = riderPos(vis, {}, s - 5), b = riderPos(vis, {}, s + 5);
          const over = new THREE.Vector3(0, 1, 0).applyMatrix4(g.matrixWorld).sub(o);
          const right = new THREE.Vector3(-1, 0, 0).applyAxisAngle(camera.up, g.rotation.y);
          const inside = Math.sign((a.px + b.px - 2 * o.x) * right.x + (a.pz + b.pz - 2 * o.z) * right.z);
          return inside * Math.asin(over.dot(right)) * 180 / Math.PI;
        })); }""",
        route,
    )
    # the lean at which anything of a pedalling rider but the tyres comes down to the road
    down = page.evaluate(
        """() => {
          const m = makeRider(charById('aybar')), at = new THREE.Vector3(); let least = 90;
          for (let k = 0; k < 24; k++) {
            poseRider(m, k / 12 * Math.PI, 0); m.g.updateMatrixWorld(true);
            m.g.traverse(o => {
              const P = o.isMesh && o.visible && o.geometry.attributes.position;
              for (let i = 0; P && i < P.count; i++) {
                at.fromBufferAttribute(P, i).applyMatrix4(o.matrixWorld);
                if (Math.abs(at.x) > .05) least = Math.min(least, Math.atan2(at.y, Math.abs(at.x)) * 180 / Math.PI);
              }
            });
          }
          return least; }"""
    )
    for leans in bends:
        assert abs(leans[0]) < 0.1 and leans[1] > 1, bends  # upright standing, over to the inside riding
        assert leans[1] < leans[2] < leans[3] and leans[3] > 10 and max(leans) < down, (bends, down)


@pytest.mark.django_db(transaction=True)
def test_the_lean_is_the_one_the_pull_to_the_outside_asks_for(page: Page, live_server):
    """Round the racetrack's long bends at an even speed, where nothing changes along the way: as the speed squared by
    the bend's radius stands to a rider's weight. On its straights a rider sits upright."""
    _asked(page, live_server)
    seen = page.evaluate(
        """() => {
          lay(route('sokol')); const even = [], straight = [], v = 20 / 3.6;
          for (let s = 0; s < world.T.L; s += 5) {
            const turns = [-20, -15, -10, -5, 0, 5, 10, 15, 20].map(m => turnAt(s + m, 5));
            const lo = Math.min(...turns.map(Math.abs)), hi = Math.max(...turns.map(Math.abs));
            if (hi < 4e-4) straight.push(leans(s, 40));
            else if (hi < 1.15 * lo) even.push([leans(s, 20), Math.atan(v * v * turns[4] / PHYS.g) * 180 / Math.PI]);
          }
          return { even, straight }; }"""
    )
    assert len(seen["even"]) > 20 and len(seen["straight"]) > 20, seen
    assert all(lean == pytest.approx(due, rel=0.12) for lean, due in seen["even"]), seen["even"]
    assert max(map(abs, seen["straight"])) < 0.5, seen["straight"]


@pytest.mark.scenes
@pytest.mark.django_db(transaction=True)
def test_the_lean_comes_and_goes_evenly_along_every_route(page: Page, live_server):
    """At 30 and at 45 km/h: from upright to as far as a rider leans takes a third of a second at the least."""
    _asked(page, live_server)
    jerks = page.evaluate(
        """() => ROUTES.flatMap(r => { lay(r); return [30, 45].flatMap(kmh => {
          let was = leans(0, kmh), worst = 0, at = 0;
          for (let s = .5; s < world.T.L; s += .5) {
            const now = leans(s, kmh), rate = Math.abs(now - was) / .5 * kmh / 3.6; was = now;
            if (rate > worst) { worst = rate; at = s; }
          }
          return worst > 80 ? [`${r.id}, ${kmh} km/h: ${worst.toFixed(0)} degrees a second at ${at} m`] : [];
        }); })"""
    )
    assert not jerks, jerks


@pytest.mark.scenes
@pytest.mark.django_db(transaction=True)
def test_a_rider_s_line_does_not_swerve_where_the_road_runs_straight(page: Page, live_server):
    """Their line goes over to a corner's apex and back along a curve: on straight lines from point to point of the
    route it broke by 16 degrees within 5 m before a corner of the Institute's lap (#783). By a turn on the road itself
    they ride a line of its own."""
    _asked(page, live_server)
    swerves = page.evaluate(
        """() => ROUTES.flatMap(r => {
          lay(r); const T = world.T, a = {}, b = {}, out = [];
          const turned = (s, m) => {
            sampleAt(T, s - m, a); sampleAt(T, s + m, b);
            return Math.abs(Math.atan2(a.tx * b.tz - a.tz * b.tx, a.tx * b.tx + a.tz * b.tz));
          };
          for (let s = 0; s < T.L; s++) {
            const round = 1 / Math.abs(turnAt(s, .5)); // metres
            if (round > 14 || [-3, -2, -1, 0, 1, 2, 3].some(m => turned(s + m, 1.5) / 3 > 1 / 25)) continue;
            if ([-60, -40, -20, 0, 20, 40, 60].some(m => turned(s + m, 30) > 2)) continue; // a turn on the road
            out.push(`${r.id} at ${s} m: round ${round.toFixed(1)} m`); s += 20;
          }
          return out; })"""
    )
    assert not swerves, swerves


@pytest.mark.django_db(transaction=True)
def test_a_rider_steers_over_to_another_lane_leaning_into_it_then_out_of_it(page: Page, live_server):
    _asked(page, live_server)
    # 0.7 m to the left, a shoulder's width, told at frames of four lengths on a straight at 30 km/h: each tenth of a
    # second the metres gone over and the lean, degrees to the right above nought
    ways = page.evaluate(
        """() => { lay(route('center')); return [1, 2, 4, 12].map(ticks => {
          const vis = { s: 1500, lane: 3.2, side: 0, pull: 0, v: 30 / 3.6 }, out = [];
          for (let i = ticks; i <= 480; i += ticks) {
            steerTo(vis, 2.5, ticks / 120);
            if (i % 12 === 0) out.push([3.2 - vis.lane, leanOf(vis) * 180 / Math.PI].map(x => +x.toFixed(6)));
          }
          return out; }); }"""
    )
    assert all(way == ways[0] for way in ways[1:]), ways  # one way whatever a frame's length
    over, lean = zip(*ways[0], strict=True)
    # over evenly, never past the lane, on it at the end; to the left first, then back to the right, then upright
    assert all(a <= b for a, b in itertools.pairwise(over)) and over[-1] == pytest.approx(0.7, abs=0.01), over
    assert -8 < min(lean) < -4 and max(lean) > 1.5 and lean.index(min(lean)) < lean.index(max(lean)), lean
    assert abs(lean[-1]) < 0.5, lean
    # right across a wide road, no faster sideways than PACK.side
    far = page.evaluate(
        """() => { const vis = { s: 1500, lane: 9, side: 0, pull: 0, v: 8 }; let most = 0;
          for (let i = 0; i < 900; i++) { steerTo(vis, 0, 1 / 60); most = Math.max(most, -vis.side); }
          return [vis.lane, most, PACK.side]; }"""
    )
    assert far[0] == pytest.approx(0, abs=0.01) and far[2] * 0.9 < far[1] < far[2] + 1e-6, far


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("faster", [1, 2, 4, 6])  # m/s
@pytest.mark.parametrize("ahead", ["one", "two", "five"])
def test_one_who_comes_up_on_others_is_beside_them_before_their_wheels_meet(
    page: Page, live_server, faster: int, ahead: str
):
    """Steering over takes a second and more, sliding over took half: moving out as late as before, one 4 m/s faster was
    0.2 m from the other's line as their wheels met. Behind two, the second 3 m on and on the next lane, they moved out
    behind the second, changed their mind and swung back through the first. Behind five abreast, four lanes to cross,
    they moved out as late as for one and went through the fourth or the fifth."""
    _ride(page, live_server, "center")
    apart = page.evaluate(
        """([faster, ahead]) => {
          const others = [another('Child', 1500, 1)], out = []; me.rank = 2; me.s = 1470;
          const beside = (s, over) => {
            const b = another('Parent', s, 3); others.push(b);
            b.vis = { s, lane: me.lane - over * PACK.lat, back: 0, side: 0, pull: 0, v: 9 };
            return b;
          };
          if (ahead === 'two') beside(1503, 1);
          if (ahead === 'five') [-1, 1, 2, 3].forEach(over => { const b = beside(1500, over); b.lane = b.vis.lane; });
          for (let i = 0; i < 2400 && me.s < 1505 + 9 * i / 60; i++) {
            others.forEach(b => { b.v = 9; b.s += b.v / 60; }); me.v = 9 + faster; me.s += me.v / 60;
            drawRidersApart(1 / 60, false);
            others.forEach(b => { // the front wheel of one by the other's back one
              if (Math.abs(me.vis.s - b.vis.s) < PACK.row - .12) out.push(Math.abs(me.vis.lane - b.vis.lane));
            });
          }
          return [Math.min(...out), out.length]; }""",
        [faster, ahead],
    )
    assert apart[1] > 3 and 0.5 < apart[0] < 1, apart


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("route", ["dragon-volcano", "flower-kitties", "ushkonyr", "center"])  # 2, 3, 4 and more lanes
def test_with_somebody_ahead_on_every_lane_nobody_is_gone_through_where_there_is_room_to_go_round(
    page: Page, live_server, route: str
):
    """One right ahead, the others some metres further on, on every other lane: all the lanes were as good then and the
    rider's own the best. Already out beside the one they were passing, they swung back in through them, or they moved
    out only as the wheels met and went through them for more than a second (review of #783)."""
    _asked(page, live_server)
    seen = page.evaluate(
        """id => {
          lay(window.route(id)); const lanes = [], there = lane => onTheRoad(world.T, 1000, lane);
          packLanes(world.T).forEach(l => { // those the road has room for where they ride
            if (lanes.every(o => Math.abs(there(o) - there(l)) > .6)) lanes.push(l);
          });
          const rider = (rank, s, v, lane) => (
            { rank, s, v, lane, vis: { s, lane, back: 0, side: 0, pull: 0, v } });
          return [1, 2, 3, 4].flatMap(faster => [3, 5, 7, 9, 12].map(further => {
            me = rider(99, 970, 9 + faster, lanes[0]);
            bots = lanes.map((lane, i) => rider(i, i ? 1000 + further : 1000, 9, lane));
            const inside = bots.map(() => 0);
            while (me.s < bots[bots.length - 1].s + 5) {
              [me, ...bots].forEach(r => { r.s += r.v / 30; }); drawRidersApart(1 / 30, false);
              bots.forEach((b, i) => {
                const by = Math.abs(me.vis.s - b.vis.s), aside = Math.abs(me.vis.lane - b.vis.lane);
                if (by < 1.68 && aside < .45) inside[i] += 1 / 30;
              });
            }
            return { faster, further, first: inside[0], others: Math.max(...inside.slice(1)) };
          }));
        }""",
        route,
    )
    assert [go for go in seen if go["first"] > 0.05] == [], "through the one right ahead"
    roomy = [go for go in seen if go["further"] >= 3 + 2 * go["faster"]]
    assert len(roomy) >= 8 and [go for go in roomy if go["others"]] == [], "through one further on"


@pytest.mark.django_db(transaction=True)
def test_a_bunch_sorts_itself_out_with_nobody_ridden_through_and_nobody_thrown_about(page: Page, live_server):
    """Seven off the line at once, each to a speed of their own: pairs of them were drawn in one another for 10 to 18
    seconds of the first minute (#783)."""
    _ride(page, live_server, "center")
    seen = page.evaluate(
        """() => [
            [8.1, 9.4, 8.8, 10.2, 9, 9.9, 8.5], [8, 8.4, 9.9, 9.1, 8.7, 10.3, 9.5], [9, 8.2, 8.6, 8.4, 9.6, 9.3, 10]
          ].map(speeds => {
            bots.length = 0; me.vis = null; me.rank = 0;
            const all = [me, ...speeds.slice(1).map((_, i) => another(`Child ${i}`, 1500, i + 1))];
            all.forEach(r => { r.s = 1500; r.v = 0; }); drawRidersApart(0, true);
            let through = 0, moved = 0, most = 0;
            for (let t = 0; t < 60; t += 1 / 30) {
              all.forEach((r, i) => { r.v = speeds[i] * (1 - Math.exp(-t / 6)); r.s += r.v / 30; });
              drawRidersApart(1 / 30, false);
              all.forEach((a, i) => {
                moved = Math.max(moved, Math.abs(a.vis.side)); most = Math.max(most, Math.abs(a.vis.pull));
                all.slice(0, i).forEach(b => {
                  if (Math.abs(a.vis.s - b.vis.s) < 1.68 && Math.abs(a.vis.lane - b.vis.lane) < .45) through++;
                });
              });
            }
            return { through, moved, leant: Math.atan(most / PHYS.g) * 180 / Math.PI };
          })"""
    )
    assert all(go["moved"] > 0.3 for go in seen), seen  # they do pass one another
    assert all(go["through"] == 0 and go["leant"] < 9 for go in seen), seen


@pytest.mark.django_db(transaction=True)
def test_in_first_person_the_world_leans_by_half_and_held_steady_the_bars_alone(page: Page, live_server):
    _ride(page, live_server, "medeu")
    page.evaluate(
        """() => { window.seenAt = () => {
          const g = playerAvatar.g, head = new THREE.Vector3(0, look.h * playerAvatar.ch.size, 0), deg = 180 / Math.PI;
          g.updateMatrixWorld(); head.applyMatrix4(g.matrixWorld);
          const o = riderPos(me.vis, {}), e = new THREE.Euler().setFromQuaternion(camera.quaternion, 'YXZ');
          const over = p => (p.x - o.px) * o.rx + (p.z - o.pz) * o.rz; // metres beside the wheels
          return { bike: g.rotation.z * deg, world: -e.z * deg, bars: -bars.rotation.z * deg, head: over(head),
            eyes: over(camera.position), up: camera.position.y - o.py - look.h * playerAvatar.ch.size };
        }; }"""
    )
    seen = page.evaluate(
        """() => bends().map(at => {
          me.s = at; advanceRide = () => { me.s = at; me.v = 30 / 3.6; };
          const [swaying, steady] = ['fpv', 'steady'].map(view => {
            setView(view, true); for (let i = 0; i < 240; i++) drawFrame(16);
            return seenAt();
          });
          // the button pressed in the bend: how far the bars are off the bike's lean on the way to each view
          const flights = ['fpv', 'steady'].map(view => {
            setView(view); let off = 0;
            for (let i = 0; i < 60; i++) {
              drawFrame(16); const now = seenAt(); off = Math.max(off, Math.abs(now.world + now.bars - now.bike));
            }
            return off;
          });
          return { swaying, steady, flights };
        })"""
    )
    for swaying, steady, flights in ((bend["swaying"], bend["steady"], bend["flights"]) for bend in seen):
        # the world by half the bike's lean, the bars before the eyes by the other half; the eyes go over to the bend's
        # inside with the rider's head
        assert abs(swaying["bike"]) > 10 and abs(swaying["head"]) > 0.25, seen
        assert swaying["world"] == pytest.approx(swaying["bike"] / 2, abs=0.3), seen
        assert swaying["bars"] == pytest.approx(swaying["bike"] / 2, abs=0.3), seen
        assert swaying["eyes"] == pytest.approx(swaying["head"], abs=0.02), seen
        # held steady the camera leans not at all, neither its world nor its place: the bars alone, as far as the bike
        assert abs(steady["world"]) < 0.3 and abs(steady["eyes"]) < 0.001 and abs(steady["up"]) < 0.001, seen
        assert steady["bars"] == pytest.approx(steady["bike"], abs=0.01) and abs(steady["bike"]) > 10, seen
        assert max(flights) < 0.5, seen


@pytest.mark.django_db(transaction=True)
def test_the_others_lean_too_evenly_as_their_speed_is_told_anew_their_names_over_their_heads(page: Page, live_server):
    _ride(page, live_server, "medeu")
    seen = page.evaluate(
        """() => {
          const at = bends()[0], others = [another('Child', at, 1), another('Ghost', at, 2)]; let v = 3;
          others[1].ghost = true; me.rank = 0; me.s = at - 9;
          advanceRide = () => { me.s = at - 9; me.v = 3; others.forEach((b, i) => { b.s = at - 3 * i; b.v = v; }); };
          setView('near', true);
          const lean = () => others.map(b => riderModels.get(b).g.rotation.z * 180 / Math.PI);
          for (let i = 0; i < 120; i++) drawFrame(16);
          const slow = lean(); let was = slow, step = 0;
          v = 9; // an answer of the site: 20 km/h faster at once
          for (let i = 0; i < 240; i++) {
            drawFrame(16); const now = lean();
            step = Math.max(step, ...now.map((x, k) => Math.abs(x - was[k]))); was = now;
          }
          // how far a name stands on the screen from its rider's head, and from a spot upright over the wheels
          const g = riderModels.get(others[0]).g, el = tagEls.find(t => t.b === others[0]).el.getBoundingClientRect();
          const off = p => Math.abs((p.project(camera).x + 1) / 2 * innerWidth - el.left - el.width / 2);
          const over = () => new THREE.Vector3(0, 2.05, 0); g.updateMatrixWorld();
          const [head, wheels] = [over().applyMatrix4(g.matrixWorld), over().add(g.position)].map(off);
          // both left behind, the camera looking on: no name of theirs, by the way it is once a picture is drawn
          advanceRide = () => { me.s = at - 9; others.forEach(b => { b.s = at - 45; }); };
          for (let i = 0; i < 60; i++) drawFrame(16);
          draw.call(renderer, scene, camera); drawFrame(16);
          const behind = others.map(b => tagEls.find(t => t.b === b).el.style.display);
          return { slow, fast: was, step, head, wheels, behind };
        }"""
    )
    assert all(1 < slow < fast - 2 for slow, fast in zip(seen["slow"], seen["fast"], strict=True)), seen
    assert seen["step"] < 1, seen  # degrees a frame: told at once it was all of the difference
    assert seen["head"] < 3 < 10 < seen["wheels"], seen
    assert seen["behind"] == ["none", "none"], seen
