"""The page's own rider's bike, as a bike is (#803): its wheels go round by the road under them."""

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
