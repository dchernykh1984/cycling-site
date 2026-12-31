"""The page's own rider and their bike, as a rider and a bike are (#803): the wheels go round by the road under them,
the chainring is on the rider's right, the frame passes its tyres, an arm and a leg thin toward the hand and the foot,
and the back is rounded a little."""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _trainer_in_its_menu

# A figure's round parts by their shapes, as three.js keeps what each was made of. turned: how far round its axle a
# wheel stands, radians, forward from where it was made.
_PARTS = """
    const rings = (g, one) => { const of = []; g.updateMatrixWorld(true); g.traverse(o => {
        if (o.isMesh && o.geometry.type === 'TorusGeometry' && one(o.geometry.parameters)) of.push(o); }); return of; };
    const tyres = g => { const wide = Math.max(...rings(g, p => true).map(o => o.geometry.parameters.radius));
        return rings(g, p => p.radius === wide); };
    const turned = (g, wheel) => { const at = y => g.worldToLocal(new THREE.Vector3(0, y, 0)
        .applyMatrix4(wheel.matrixWorld)), up = at(1).sub(at(0)); return Math.atan2(up.z, up.y); };
"""


@pytest.mark.django_db(transaction=True)
def test_a_wheel_goes_round_by_the_metres_ridden_a_child_s_smaller_one_faster(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    quarter = page.evaluate(
        f"""() => {{ {_PARTS}
            const after = (size, pedals, ...s) => {{
                const R = makeRider(Object.assign({{}}, PLAYER_CH, {{ size }}));
                poseRider(R, pedals, ...s); return tyres(R.g).map(o => turned(R.g, o)); }};
            const quarter = .34 * Math.PI / 2;
            return [after(1, 0, 0), after(1, 0, quarter), after(1, 2, quarter), after(.7, 0, .7 * quarter),
                after(1, .5)]; }}"""
    )
    # stood, a quarter of a turn on, the same however the pedals stand, a child's by its own size; in a picture, where
    # no road runs under it, by the pedals
    assert quarter == [
        pytest.approx([angle, angle], abs=1e-6) for angle in (0, 1.5707963, 1.5707963, 1.5707963, 1.35)
    ], quarter


@pytest.mark.django_db(transaction=True)
def test_the_wheels_of_every_rider_roll_on_down_a_hill_with_the_pedals_still(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { settings.mode = 'race'; settings.bots = 2; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    rolled = page.evaluate(
        f"""() => {{ {_PARTS}
            phase = 'race'; cdT = -1; demoP = 0; me.v = 10; bots.forEach(b => {{ b.v = 10; }});
            const riders = [[playerAvatar, () => me.s, () => me.phase],
                ...bots.map(b => [riderModels.get(b), () => b.vis.s, () => 0])];
            const now = () => riders.map(([R, s, pedals]) => [s(), turned(R.g, tyres(R.g)[0]), pedals()]);
            drawFrame(16); const was = now(); drawFrame(16); const is = now();
            return is.map(([s, angle, pedals], i) => {{ const round = 2 * Math.PI, R = riders[i][0].ch.size || 1;
                const road = (s - was[i][0]) / (.34 * R), wheel = angle - was[i][1];
                const slip = ((wheel - road) % round + 1.5 * round) % round - round / 2;
                return [road, slip, pedals - was[i][2]]; }}); }}"""
    )
    assert len(rolled) > 2, rolled  # the rider and the bots
    assert all(road > 0.1 for road, _, _ in rolled), rolled  # each of them rode on
    assert all(abs(slip) < 1e-6 for _, slip, _ in rolled), rolled
    assert rolled[0][2] == 0, rolled  # and nobody pressed the rider's own pedals


@pytest.mark.django_db(transaction=True)
def test_nothing_of_a_bike_goes_through_its_tyres_and_the_chainring_is_on_the_right(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    kinds = page.evaluate(
        f"""() => {{ {_PARTS}
            const STEP_M = .004, a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3();
            return Object.keys(BIKE_TYPES).map(kind => {{
                const R = makeRider(Object.assign({{}}, PLAYER_CH, {{ tire: BIKE_TYPES[kind].tire }}));
                let deepest = 0;
                for (const pedals of [0, 1.57, 3.14, 4.71]) {{
                    poseRider(R, pedals, 0);
                    const [front, rear] = tyres(R.g), {{ radius, tube }} = front.geometry.parameters;
                    const middles = [front, rear].map(o => new THREE.Vector3().setFromMatrixPosition(o.matrixWorld));
                    // what turns with a wheel, all of it round one axle, is the wheel's own
                    const own = new Set([front, rear, ...[front, rear].map(o => o.parent)]);
                    own.delete(R.g);
                    R.g.traverse(o => {{
                        if (!o.isMesh || own.has(o) || own.has(o.parent)) return;
                        const at = o.geometry.attributes.position, by = o.geometry.index;
                        for (let i = 0; i < by.count; i++) {{ // along each side of each triangle
                            a.fromBufferAttribute(at, by.getX(i)).applyMatrix4(o.matrixWorld);
                            b.fromBufferAttribute(at, by.getX(i % 3 === 2 ? i - 2 : i + 1)).applyMatrix4(o.matrixWorld);
                            const steps = Math.ceil(a.distanceTo(b) / STEP_M) || 1;
                            for (let k = 0; k <= steps; k++) {{
                                c.lerpVectors(a, b, k / steps);
                                for (const m of middles)
                                    deepest = Math.max(deepest,
                                        tube - Math.hypot(Math.hypot(c.y - m.y, c.z - m.z) - radius, c.x - m.x));
                            }}
                        }}
                    }});
                }}
                const ring = rings(R.g, p => p.radius === .1)[0];
                return [kind, deepest, ring.position.x]; }}); }}"""
    )
    assert len(kinds) == 7, kinds
    assert [kind for kind, deepest, _ in kinds if deepest > 0.001] == [], kinds
    assert [kind for kind, _, side in kinds if side >= 0] == [], kinds  # the rider looks along +z, their right is -x


@pytest.mark.django_db(transaction=True)
def test_an_arm_and_a_leg_thin_away_from_the_body(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    limbs = page.evaluate(
        """() => [false, true].map(female => {
            const R = makeRider(Object.assign({}, PLAYER_CH, { female })), found = [];
            poseRider(R, 1); R.g.updateMatrixWorld(true);
            const body = new THREE.Vector3(0, 1.16, .03); // between the hips and the shoulders
            R.g.traverse(o => { const p = o.geometry && o.geometry.parameters;
                if (!p || !p.radiusTop || p.radiusTop === p.radiusBottom || Math.abs(o.position.x) < .05) return;
                const off = y => new THREE.Vector3(0, y, 0).applyMatrix4(o.matrixWorld).distanceTo(body);
                found.push(off(-.5) < off(.5) ? [p.radiusBottom, p.radiusTop] : [p.radiusTop, p.radiusBottom]); });
            return found; })"""
    )
    assert [len(of_one) for of_one in limbs] == [8, 8], limbs  # a sleeve, a forearm, a thigh and a shin, two of each
    assert all(near > far for of_one in limbs for near, far in of_one), limbs


@pytest.mark.django_db(transaction=True)
def test_a_thigh_s_end_is_hidden_in_the_hips_and_the_shorts_hem_is_clear_of_the_shin(page: Page, live_server):
    # as thick as it is at the hip, a thigh set where a thinner one had been stood 18 mm out of a man's hips, a flat
    # facet on either side of them, and its hem met the shin in saw teeth (review of #803)
    _trainer_in_its_menu(page, live_server)
    legs = page.evaluate(
        """() => [false, true].flatMap(female => [.88, 1, 1.15].flatMap(build => {
            const R = makeRider(Object.assign({}, PLAYER_CH, { female, build })), at = new THREE.Vector3();
            const seat = R.g.getObjectByName('seat');
            return [0, 1, 2, 3, 4, 5].map(phase => { poseRider(R, phase); R.g.updateMatrixWorld(true);
                const into = seat.matrixWorld.clone().invert(), hips = seat.geometry.parameters.radius; let out = 0;
                R.legs.forEach(({ thigh }) => { const p = thigh.geometry.attributes.position;
                    for (let i = 0; i < p.count; i++) if (p.getY(i) === -.5) { // its end at the hip
                        at.fromBufferAttribute(p, i).applyMatrix4(thigh.matrixWorld).applyMatrix4(into);
                        out = Math.max(out, at.length() - hips); } });
                const [thigh, shin] = [R.legs[0].thigh, R.legs[0].shin].map(o => o.geometry.parameters);
                return [out, thigh.radiusTop / shin.radiusBottom]; }); }))"""
    )
    assert max(out for out, _ in legs) < 0.006, legs  # metres
    assert min(hem for _, hem in legs) > 1.2, legs


@pytest.mark.django_db(transaction=True)
def test_a_rider_s_back_is_rounded_a_little_and_a_race_s_number_is_off_it(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    backs = page.evaluate(
        """() => [false, true].flatMap(female => [1, 1.15].map(build => {
            const R = makeRider(Object.assign({}, PLAYER_CH, { female, build })); poseRider(R, .6); setBib(R, '27');
            R.g.updateMatrixWorld(true);
            // over the line from the hips to the shoulders, seen from behind and above
            const hip = new THREE.Vector3(0, 1, -.17), up = new THREE.Vector3(0, 1.36, .23).sub(hip);
            const long = up.length(), out = new THREE.Vector3(0, up.z, -up.y).divideScalar(long);
            const high = (what, t, x = 0) => { const from = hip.clone().addScaledVector(up, t).addScaledVector(out, .5);
                from.x = x; const seen = new THREE.Raycaster(from, out.clone().negate()).intersectObject(what);
                return .5 - seen[0].distance; };
            const torso = R.g.getObjectByName('torso'), plate = R.bibPlate, over = t => high(torso, t);
            const line = t => over(.05) + (over(.95) - over(.05)) * (t - .05) / .9, inner = [.2, .35, .5, .65, .8];
            // the number's middle and corners, over the back
            const room = [[.5, 0], [.35, .1], [.35, -.1], [.65, .1], [.65, -.1]].map(([t, x]) =>
                high(plate, t, x) - high(torso, t, x));
            return [inner.map(t => over(t) - line(t)), room]; }))"""
    )
    for rounded, room in backs:
        assert min(rounded) > 0.01 and 0.02 < max(rounded) < 0.04, backs  # metres
        assert min(room) > 0.005 and room[0] < 0.03, backs  # nowhere in the back, its middle close to it
