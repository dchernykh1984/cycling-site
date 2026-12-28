"""Riders drawn apart: a start's grid in the order they came in, a pass drawn out to the side, a thousand on the road
on their own half of it -- and the physics left as it was."""

import itertools

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _trainer_in_its_menu

# a thousand riders on one metre, in the order they came in, packed for a road of `width` metres
_PACKED = """([width, oneway, n]) => {
    const T = { route: { width, oneway } }, lanes = packLanes(T);
    const riders = Array.from({ length: n }, (_, i) => ({ r: { lane: keepLane(width), name: i }, s: 500, rank: i }));
    const placed = packRiders(riders, lanes), at = riders.map(p => placed.get(p.r));
    let clash = 0;
    const near = (p, q) => Math.abs(p.s - q.s) < PACK.row - 1e-6 && Math.abs(p.lane - q.lane) < PACK.lat - 1e-6;
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) if (near(at[i], at[j])) clash++;
    // told from the lane they keep, 1.5 m in from the road's edge: metres right of its middle
    const lane = at.map(p => p.lane - keepLane(width) + width / 2 - KEEP_EDGE_M);
    const rows = at.map(p => Math.round((500 - p.s) / PACK.row));
    return { lanes: lanes.length, clash, lo: Math.min(...lane), hi: Math.max(...lane), first: rows[0],
        last: rows[n - 1], inOrder: rows.every((r, i) => i === 0 || r >= rows[i - 1]),
        back: 500 - Math.min(...at.map(p => p.s)) };
}"""


@pytest.mark.django_db(transaction=True)
def test_a_thousand_riders_on_one_line_stand_apart_on_their_half_of_the_road_in_the_order_they_came(
    page: Page, live_server
):
    _trainer_in_its_menu(page, live_server)
    two_way = page.evaluate(_PACKED, [14, False, 1000])
    # none drawn within a bike and a shoulder of another; all on the right half, clear of the middle and the edge
    assert two_way["clash"] == 0, two_way
    assert (
        two_way["lo"] >= page.evaluate("PACK.centre") - 1e-6 and two_way["hi"] <= 7 - page.evaluate("PACK.edge") + 1e-6
    )
    # rows across the half, the first to come in front, a thousand within a few hundred metres
    assert two_way["lanes"] >= 8 and two_way["first"] == 0 and two_way["inOrder"], two_way
    assert two_way["back"] < 1000 / two_way["lanes"] * page.evaluate("PACK.row") + 2, two_way
    # a one-way road -- a racetrack -- takes the whole of its width, still clear of the edges
    one_way = page.evaluate(_PACKED, [10, True, 300])
    assert one_way["clash"] == 0 and one_way["lo"] < 0 < one_way["hi"], one_way
    assert (
        one_way["lo"] >= -5 + page.evaluate("PACK.edge") - 1e-6
        and one_way["hi"] <= 5 - page.evaluate("PACK.edge") + 1e-6
    )
    # a narrow lane holds them one behind another
    narrow = page.evaluate(_PACKED, [3, False, 20])
    assert narrow["clash"] == 0 and narrow["lanes"] == 1, narrow


@pytest.mark.django_db(transaction=True)
def test_a_lone_rider_keeps_their_lane_and_one_who_comes_up_on_another_is_drawn_passing_on_the_left(
    page: Page, live_server
):
    _trainer_in_its_menu(page, live_server)
    drawn = page.evaluate(
        """() => {
            const T = { route: { width: 14 } }, lanes = packLanes(T), own = keepLane(14);
            const a = { lane: own }, b = { lane: own };
            const alone = packRiders([{ r: a, s: 100, rank: 0 }, { r: b, s: 60, rank: 1 }], lanes);
            const close = packRiders([{ r: a, s: 100, rank: 0 }, { r: b, s: 99.2, rank: 1 }], lanes);
            return [alone.get(a).lane, alone.get(b).lane, alone.get(b).s, close.get(a).lane, close.get(b).lane,
                close.get(b).s, own];
        }"""
    )
    own = drawn[6]
    # apart, each on their own lane and metres
    assert drawn[:3] == [own, own, 60], drawn
    # one come up within a bike's length of another: alongside, a shoulder towards the middle -- passing on the left
    assert drawn[3] == own and own - drawn[4] == pytest.approx(page.evaluate("PACK.lat")) and drawn[5] == 99.2, drawn


@pytest.mark.django_db(transaction=True)
def test_the_start_s_riders_stand_on_a_grid_and_ride_with_the_physics_they_had(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => { const at = Date.now() + 60e3, order = { 7: 0 };
            for (let i = 0; i < 40; i++) order[100 + i] = i + 1;
            groupRide = { gid: 9, startAt: at, raceAt: at, wind: null, race: null, kind: 'ride', order };
            Records.me = Object.assign({}, Records.me, { user_id: 7 });
            routeSel = 'center'; startRace(); }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    seen = page.evaluate(
        """() => {
            MP.riders = Array.from({ length: 40 }, (_, i) => ({ user_id: 100 + i, name: 'R' + i, route: world.route.id,
                distance_m: world.S0, lane_m: keepLane(world.route.width), speed_ms: 0, power_w: 0, cadence_rpm: 0,
                age_s: 0 }));
            mpSyncRemotes(); drawFrame(16);
            const all = [me].concat(bots), spot = r => r.vis.s.toFixed(1) + '/' + r.vis.lane.toFixed(2);
            const spots = new Set(all.map(spot));
            return { riders: all.length, spots: spots.size, lanes: new Set(all.map(r => r.lane)).size,
                metres: new Set(all.map(r => r.s)).size, front: me.vis.s === world.S0 };
        }"""
    )
    # each drawn on a spot of their own; the physics' lanes and metres the same for all, as before
    assert seen == {"riders": 41, "spots": 41, "lanes": 1, "metres": 1, "front": True}, seen
    # one who joined after the list the page had stands at the back, as the others' pages put them
    late = page.evaluate(
        """() => { me.rank = LATE_RANK; drawFrame(16);
            return [me.vis.s < world.S0, bots.every(b => b.vis.s >= me.vis.s)]; }"""
    )
    assert late == [True, True], late


@pytest.mark.django_db(transaction=True)
def test_among_a_crowd_only_the_nearest_are_drawn(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { $('#bots').value = '0'; settings.mode = 'race'; routeSel = 'center'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    shown = page.evaluate(
        """() => {
            for (let i = 0; i < 300; i++) { const b = newRider('B' + i, 0x888888, 75, me.s - (i % 50) * 3, me.lane);
                b.ch = charById('aybar'); b.rank = i + 1; addRiderModel(b, b.ch); bots.push(b); }
            drawFrame(16);
            return bots.filter(b => riderModels.get(b).g.visible).length;
        }"""
    )
    assert shown == page.evaluate("PACK.drawn"), shown


@pytest.mark.django_db(transaction=True)
def test_a_rider_on_the_way_back_meets_those_still_on_their_way_out(page: Page, live_server):
    """(the maintainer, 2026-11-30) Down from the Cosmostation, the bots still climbing were not drawn: near on the
    road, they were kilometres behind along the route. Granfondo's way out and back passes the Almaty Museum of Arts
    both ways, on either side of the avenue."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { $('#bots').value = '0'; settings.mode = 'race'; routeSel = 'granfondo'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    shown = page.evaluate(
        """() => {
            const r = world.route, at = k => world.S00 + routePoints(r).find(p => p.key === k).m;
            me.s = at('almaty-museum-of-arts@back');
            [at('almaty-museum-of-arts@there'), me.s + 4000].forEach((s, i) => {
                const b = newRider('B' + i, 0x888888, 75, s, me.lane); b.ch = charById('aybar'); b.rank = i + 1;
                addRiderModel(b, b.ch); bots.push(b); });
            drawFrame(16);
            return bots.map(b => riderModels.get(b).g.visible);
        }"""
    )
    # the one on the way out across the avenue drawn; the one far off along the road and on the ground not
    assert shown == [True, False], shown


@pytest.mark.django_db(transaction=True)
def test_a_member_on_the_way_back_meets_the_others_still_on_their_way_out(page: Page, live_server):
    """The riders beside, members on their own pages, are drawn as near as they stand, as bots are."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { settings.mode = 'free'; settings.bots = 0; routeSel = 'granfondo'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    shown = page.evaluate(
        """() => {
            const r = world.route, at = k => world.S00 + routePoints(r).find(p => p.key === k).m;
            me.s = at('almaty-museum-of-arts@back');
            MP.riders = [at('almaty-museum-of-arts@there'), me.s + 4000].map((s, i) => ({ user_id: 7 + i,
                name: 'R' + i, route: r.id, distance_m: s, lane_m: 2, speed_ms: 8, power_w: 200, cadence_rpm: 90,
                age_s: 0, kit: '', female: false }));
            mpSyncRemotes(); drawFrame(16);
            return [7, 8].map(uid => riderModels.get(bots.find(b => b.remote && b.uid === uid)).g.visible);
        }"""
    )
    assert shown == [True, False], shown


@pytest.mark.django_db(transaction=True)
def test_a_lane_drawn_where_the_road_narrows_stays_on_it(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    kept = page.evaluate(
        """() => {
            const T = { route: { width: 14 }, L: 100, N: 3, D: [0, 50, 100], half: [7, 2, 7] };
            return [onTheRoad(T, 0, 6), onTheRoad(T, 50, 6), onTheRoad(T, 50, .1), onTheRoad(T, 50, 1)];
        }"""
    )
    edge, centre = page.evaluate("[PACK.edge, PACK.centre]")
    # wide: as packed; narrow, 2 m a side: within its edge, right of its middle
    assert kept == [6, 2 - edge, centre, 1], kept


@pytest.mark.django_db(transaction=True)
def test_riders_abreast_fall_in_behind_where_the_road_is_too_narrow_for_them(page: Page, live_server):
    # packed on the lanes of a 7 m road and only then held to the real one, the third of three abreast was drawn inside
    # the first on the 5.5 m up to the Cosmostation, and the second's by the wall in the dam there (review, 2026-12-27)
    _trainer_in_its_menu(page, live_server)
    apart = page.evaluate(
        """() => {
            const T = buildTrack(ROUTES.find(r => r.id === 'kosmostantsiya')), wall = sampleAt(T, 6544, {});
            T.walls = [{ x: wall.x, z: wall.z, half: .7, reach: 25 }]; world = { T, route: T.route };
            return [2000, 6544, 17350, 47200].map(s => {
                const four = [0, 1, 2, 3].map(rank => Object.assign(
                    newRider('R' + rank, 0x888888, 75, s, keepLane(T.route.width)), { rank }));
                me = four[0]; bots = four.slice(1); drawRidersApart(0, true);
                const gaps = four.flatMap((a, i) => four.slice(i + 1).filter(b => Math.abs(a.vis.s - b.vis.s) < 1.8)
                    .map(b => Math.abs(a.vis.lane - b.vis.lane)));
                const o = sampleAt(T, s, {});
                return [gaps.length, Math.min(...gaps), Math.min(...four.map(r => laneOf(r.vis, o, s)))];
            });
        }"""
    )
    # all four abreast on the city's 7 m and beside the dam's wall, fewer on 5.5 m; none in another, none in the wall
    assert [pairs for pairs, *_ in apart[:2]] == [6, 6] and all(0 < pairs < 6 for pairs, *_ in apart[2:]), apart
    assert all(gap > 0.6 for _, gap, _ in apart) and apart[1][2] >= 0.7 + 0.59, apart


@pytest.mark.django_db(transaction=True)
def test_a_bunch_on_a_carriageway_lane_rides_on_that_lane_side_by_side(page: Page, live_server):
    # Medeu's one-lane carriageways (2026-12-04): the packing held its lanes where the road has its edges, and laneOf
    # moved them by the line's shift after -- the riders were drawn 1.35 m left of their line, on the island's side, all
    # in one another (review). On a lane apart, each drawn lane on that lane, the rider's own on its line, the others
    # apart
    _trainer_in_its_menu(page, live_server)
    drawn = page.evaluate(
        """() => {
          const T = buildTrack(ROUTES.find(r => r.id === 'medeu')); world = { T };
          const lanes = packLanes(T).slice(0, 4), out = [];
          for (let i = 0; i < T.N; i += 25) {
            if (!T.lane[i] || T.mid[i] !== 0) continue;  // a lane on its own carriageway
            const s = T.D[i], o = sampleAt(T, s, {}), sp = roadSpan(T, s);
            const at = lanes.map(l => laneOf({ lane: onTheRoad(T, s, l) }, o, s));
            out.push({ s, line: o.line, lo: sp.lo, hi: sp.hi, at });
          }
          return out;
        }"""
    )
    assert drawn, "Medeu has no lane apart"
    for p in drawn:
        assert p["at"][0] == pytest.approx(p["line"], abs=0.01), p
        assert all(p["lo"] + 0.59 <= x <= p["hi"] - 0.59 for x in p["at"]), p
        assert min(abs(a - b) for a, b in itertools.combinations(p["at"], 2)) > 0.3, p
