"""What moves over and over in life moves in the ride, by the site's time, the same for every rider (the maintainer,
2026-12-26 and 2026-12-27; G.userData.tick, js/loop.js): a wind farm's rotors, a fountain's water, the wings over a
landing field and its windsock, flags, a spring. A lift, a Ferris wheel, a chimney's smoke: test_virtual_ride_sights.py.
"""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride_sights import _check

pytestmark = pytest.mark.scenes

# the sight's own moving parts: all of a name, one's instance i at a place, everything of it at a time
PARTS = """
  const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z), M = new THREE.Matrix4(), tick = G.userData.tick;
  const all = name => { const f = []; G.traverse(o => { if (o.name === name) f.push(o); }); return f; };
  const spot = (m, i, p = V()) => { m.getMatrixAt(i, M); return p.applyMatrix4(M); };
  const drops = (m, t) => { tick(t); return Array.from({ length: m.count }, (_, i) => spot(m, i)); };
  const apart = (a, b) => a.map((p, i) => p.distanceTo(b[i]));
  const lies = (x, z) => reliefAt(T, x, z) ?? terrainH(T, x, z);
  const flows = m => { // its drops on their way, and where they were at the same moment of the site's time
    const a = drops(m, 5000), went = apart(a, drops(m, 5000.05)), back = apart(a, drops(m, 5000));
    if (went.filter(d => d > .004).length < a.length * .9) out.push('its drops hang still');
    if (Math.max(...back) > 1e-4) out.push('not the same at the same moment');
    return a;
  };
"""

ROTORS = """
  const [rotor] = all('rotor'), a = lm.wind * Math.PI / 180, wind = V(Math.sin(a), 0, -Math.cos(a)), once = 60 / lm.rpm;
  if (rotor.count !== lm.stands.length) out.push('rotors ' + rotor.count);
  for (let i = 0; i < rotor.count; i++) {
    const tip = t => { tick(t); return spot(rotor, i, V(0, lm.span / 2, 0)).sub(spot(rotor, i)); };
    const p = tip(5000), q = tip(5001), hub = spot(rotor, i), axis = p.clone().cross(q).normalize();
    if (Math.abs(p.angleTo(q) - 2 * Math.PI / once) > .01) out.push(i + ' turned ' + p.angleTo(q));
    if (axis.dot(wind) > -.999) out.push(i + ' turned about ' + axis.toArray()); // clockwise to who stands in the wind
    if (p.distanceTo(tip(5000 + once)) > .1) out.push(i + ' not round in ' + once + ' s');
    const up = hub.y - lies(lm.x + hub.x, lm.z + hub.z);
    if (Math.abs(up - lm.h) > 6) out.push(i + ' its hub ' + up.toFixed(1) + ' m up');
  }
  const far = { x: lm.x + 5000, z: lm.z };
  const blade = t => { moveSights([tick], t, far); return spot(rotor, 0, V(0, lm.span / 2, 0)); };
  if (blade(5000).distanceTo(blade(5000 + once / 4)) < lm.span / 2) out.push('still when seen from 5 km');
"""

FOUNTAINS = """
  const xz = p => { const q = xzOf(T, p); return [q.x, q.z]; }, ring = (lm.ring || []).map(xz);
  const [jets] = all('jets'), [streams] = all('streams'), wet = flows(jets), n = wet.length / lm.jets.length;
  const ground = Math.max(...ring.map(([x, z]) => terrainH(T, x, z)));
  if (streams.count !== lm.jets.length) out.push('jets ' + streams.count);
  lm.jets.forEach((jet, k) => {
    const own = wet.slice(k * n, k * n + n), ys = own.map(p => p.y), low = Math.min(...ys);
    if (Math.max(...ys) - low > jet[2] + .1) out.push('higher than it throws');
    if (ring.length && own.some(p => !insideRing(ring, lm.x + p.x, lm.z + p.z))) out.push('falls out of its basin');
    const over = low - (ring.length ? ground : terrainH(T, ...xz(jet))); // a dry one's each straight out of the paving
    if (over < -.5 || over > 1.5) out.push('its water ' + over.toFixed(1) + ' m over its ground');
  });
  const hangs = lowOver(T, G); if (hangs) out.push('on the road: ' + hangs);
  const seen = off => { // half a second of it as a ride moves it, the camera so far off
    tick(5000); moveSights([tick], 5000.5, { x: lm.x + off, z: lm.z });
    return Math.max(...apart(wet, wet.map((_, i) => spot(jets, i))));
  };
  if (seen(300) < .05 || seen(400) > 0) out.push('played ' + seen(300) + ' m near by, ' + seen(400) + ' from afar');
"""

WINGS = """
  const wings = all('paraglider'), [sock] = all('sock'), sockAt = t => { tick(t); return sock.quaternion.clone(); };
  if (wings.length !== lm.air.length) out.push('wings ' + wings.length);
  if (sockAt(5000).angleTo(sockAt(5002)) < .02) out.push('the windsock hangs still');
  const now = (w, t) => {
    tick(t); G.updateMatrixWorld(true);
    return { at: w.getWorldPosition(V()), to: w.getWorldDirection(V()), up: V(0, 1).transformDirection(w.matrixWorld) };
  };
  wings.forEach((w, i) => {
    const way = Array.from({ length: 180 }, (_, t) => now(w, t).at);
    const low = Math.min(...way.map(p => p.y - lies(p.x, p.z)));
    const middle = way.reduce((m, p) => m.add(p), V()).divideScalar(way.length);
    if (low < 40) out.push(i + ' ' + low.toFixed(0) + ' m over the hill');
    const a = now(w, 5000), on = now(w, 5000.5).at.sub(a.at), fast = on.length() / .5;
    if (fast < 9 || fast > 11) out.push(i + ' flies at ' + fast.toFixed(1) + ' m/s');
    if (on.normalize().dot(a.to) < .97) out.push(i + ' flies aside');
    if (a.up.dot(middle.sub(a.at).setY(0).normalize()) < .1) out.push(i + ' not leant into its turn');
  });
"""

FLAGS = """
  const flags = all('flag'); if (!flags.length) return false;
  flags.forEach(f => {
    const p = f.geometry.attributes.position, corners = Array.from({ length: p.count }, (_, i) => i);
    const at = t => { tick(t); return corners.map(i => V().fromBufferAttribute(p, i)); }, a = at(5000);
    const later = [.2, .4, .6].map(t => apart(a, at(5000 + t))), went = i => Math.max(...later.map(l => l[i]));
    const xs = a.map(q => q.x), hoist = Math.min(...xs), fly = Math.max(...xs);
    if (corners.some(i => xs[i] === hoist && (a[i].z || went(i)))) out.push('off its pole');
    if (Math.max(...corners.filter(i => xs[i] === fly).map(went)) < .02) out.push('hangs still');
  });
"""

GREAT_FLAG = """
  const [cloth] = all('flag'), p = cloth.geometry.attributes.position, [w, h] = lm.cloth;
  const at = t => { tick(t); return Array.from({ length: p.count }, (_, i) => V().fromBufferAttribute(p, i)); };
  const still = at(5000), across = k => { const q = still.map(c => c[k]); return Math.max(...q) - Math.min(...q); };
  if (Math.max(...apart(still, at(5003))) > 0 || across('z') > 0) out.push('no plain rectangle on low');
  const laid = p.version; tick(5004); if (p.version > laid) out.push('laid anew on low, where it never changes');
  if (!(G.userData.tick.near < 5000)) out.push('flies wherever the rider is');
  if (Math.abs(across('x') - w) > 1e-3 || Math.abs(across('y') - h) > 1e-3) out.push('its cloth not ' + lm.cloth);
  window.desktop = { quality: 'high' };
  const a = at(5000), went = apart(a, at(5000.5)), again = Math.max(...apart(a, at(5000)));
  if (Math.max(...went.filter((_, i) => still[i].x === 0)) > 0) out.push('off its mast');
  if (Math.max(...went) < .3) out.push('hangs still: ' + Math.max(...went));
  if (again > 1e-4) out.push('not the same at the same moment');
  if (Array.from({ length: 60 }, (_, t) => at(5000 + t)).flat().some(q => q.x > w || q.y > .01)) out.push('stretched');
  delete window.desktop;
  tick(5000);
  const top = new THREE.Box3().setFromObject(G).max.y - terrainH(T, lm.x, lm.z);
  if (Math.abs(top - lm.tall) > 2) out.push('its mast ' + top.toFixed(1) + ' m high');
  // between the way up and the way down, seen from both
  const past = [0, 1].map(k => Math.min(...Array.from(T.X, (x, i) => [Math.hypot(x - lm.x, T.Z[i] - lm.z), T.D[i]])
    .filter(q => (q[1] > turnPoints(T)[0]) === !!k).map(q => q[0])));
  if (past.some(d => d > 60)) out.push('off the ways: ' + past.map(Math.round));
"""

SPRINGS = """
  const [jets] = all('jets'), ys = flows(jets).map(p => p.y), low = Math.min(...ys), top = Math.max(...ys);
  if (top > .75 || top < .65 || low < .1 || low > .3) out.push('from ' + top + ' to ' + low);
"""


@pytest.mark.django_db(transaction=True)
def test_a_wind_farm_s_rotors_turn_at_their_pace_faced_into_the_wind(page: Page, live_server):
    _check(page, live_server, "windfarm", PARTS + ROTORS)


@pytest.mark.django_db(transaction=True)
def test_a_fountain_plays_and_its_water_falls_back_into_its_basin(page: Page, live_server):
    _check(page, live_server, "fountain", PARTS + FOUNTAINS)


@pytest.mark.django_db(transaction=True)
def test_the_wings_over_a_landing_field_circle_and_its_windsock_swings(page: Page, live_server):
    """Three wings hung still in the sky by Ushkonyr's road. Each flies its circle at a wing's speed, the way it faces,
    leant into the turn and clear of the hills all the way round."""
    _check(page, live_server, "landing", PARTS + WINGS)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("type_", ["colonnade", "memorial"])
def test_a_flag_waves_on_its_pole(page: Page, live_server, type_):
    _check(page, live_server, type_, PARTS + FLAGS)


@pytest.mark.django_db(transaction=True)
def test_the_great_flag_flies_where_the_app_draws_more_and_is_a_plain_rectangle_on_low(page: Page, live_server):
    """Kazakhstan's flag on Medeu, seven metres by fourteen, its mast forty (the maintainer, 2026-12-28)."""
    _check(page, live_server, "flagpole", PARTS + GREAT_FLAG)


@pytest.mark.django_db(transaction=True)
def test_a_spring_s_water_runs_from_its_pipe_into_the_pool(page: Page, live_server):
    _check(page, live_server, "spring", PARTS + SPRINGS)
