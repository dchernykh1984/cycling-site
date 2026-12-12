// Street lamps at night in the app (issue #618, FR-DSK-032): where the map has them (OpenStreetMap's, the map's
// "lamps"), and lanterns along a kids' route. Lit by themselves at night, or always, or never, as the setup says before
// a ride (the maintainer, 2026-12-12). Drawn on medium and high; low is the web's scenery.
export const LAMP_MODES = ['auto', 'on', 'off'];
// how brightly the lamps glow, 0 to 1: by the night on auto, full when on, none when off
export const lampGlow = (mode, night) => (mode === 'on' ? 1 : mode === 'off' ? 0 : night);
const LAMP = { pole: 8.5, sunk: 1.5, arm: 1.6, pool: 9, near: 6, light: 26, every: 1000 };
const LANTERN = { pole: 3.2, sunk: 0.6, step: 45, side: 2.5 };
const HEAD_DAY = 0x8a8f94, HEAD_NIGHT = 0xffe0a8;

// where a kids' route's lanterns stand: every LANTERN.step metres, side to side, just off the road
export function lanternsAlong(length, step = LANTERN.step) {
  const out = [];
  for (let s = step / 2, side = 1; s < length; s += step, side = -side) out.push({ s, side });
  return out;
}

// a soft round pool of light on the road, brightest under the lamp
function poolTexture(THREE) {
  const c = document.createElement('canvas'); c.width = c.height = 128;
  const g = c.getContext('2d'), r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  r.addColorStop(0, 'rgba(255,214,160,0.9)'); r.addColorStop(0.45, 'rgba(255,200,140,0.35)'); r.addColorStop(1, 'rgba(255,190,130,0)');
  g.fillStyle = r; g.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(c);
}

// the lamps' places in the scene: { x, y (the road's), z, tx, tz (towards the road), base (the ground's), kid } -- a
// kids' route's lanterns, else the map's own lamps beside the ridden route (the page's sampleAt, nearest, terrainH,
// mapOf and proj)
export function lampPlaces(w) {
  const T = w.T, o = {}, out = [];
  if (w.fair) {
    for (const { s, side } of lanternsAlong(T.L)) {
      sampleAt(T, s, o);
      const off = T.route.width / 2 + LANTERN.side, x = o.x + o.rx * off * side, z = o.z + o.rz * off * side;
      out.push({ x, z, y: o.y, base: terrainH(T, x, z), tx: -o.rx * side, tz: -o.rz * side, kid: true });
    }
    return out;
  }
  for (const [lat, lon] of mapOf(T.route).lamps || []) {
    const p = proj(lat, lon, T.origin), n = nearest(T, p.x, p.z);
    if (n.d > 70) continue; // a lamp by another route of the map
    sampleAt(T, n.s, o);
    const dx = o.x - p.x, dz = o.z - p.z, d = Math.hypot(dx, dz) || 1;
    out.push({ x: p.x, z: p.z, y: o.y, base: terrainH(T, p.x, p.z), tx: dx / d, tz: dz / d, kid: false });
  }
  return out;
}

export function startLamps(sky) {
  const THREE = window.THREE;
  // the setup's choice, before a ride; the kids' lanterns' earlier tick, switched off, stands as "off"
  const mode = () => (LAMP_MODES.includes(settings.lamps) ? settings.lamps : settings.kidsLamps === false ? 'off' : 'auto');
  $('#lampsField').classList.remove('hidden'); $('#lamps').value = mode();
  $('#lamps').addEventListener('change', e => { settings.lamps = e.target.value; saveSettings(); });
  const pool = poolTexture(THREE), head = new THREE.MeshBasicMaterial({ color: HEAD_DAY }), headNight = new THREE.Color(HEAD_NIGHT);
  // none on low, where no lamp is drawn (FR-DSK-032): three.js works every light into every lit pixel, at noon too
  const lights = quality() === 'low' ? [] : Array.from({ length: LAMP.near }, () => { const l = new THREE.PointLight(0xffd29a, 0, LAMP.light, 2); scene.add(l); return l; });
  let built = null, group = null, spots = [], at = 0;

  function build(w) {
    if (group) {
      group.parent && group.parent.remove(group);
      // another world's lamps in their stead: this build's geometries, buffers and materials freed (a new
      // world frees them with the rest of it)
      group.traverse(o => { if (o.isMesh) { o.geometry.dispose(); if (o.isInstancedMesh) o.dispose(); } });
      group.userData.own.forEach(m => m.dispose());
      group = null;
    }
    spots = [];
    if (!w || !w.T || quality() === 'low') return;
    const list = lampPlaces(w);
    if (!list.length) return;
    group = new THREE.Group(); group.name = 'lamps';
    const pole = new THREE.CylinderGeometry(0.07, 0.1, 1, 6), arm = new THREE.BoxGeometry(1, 0.1, 0.1), lampHead = new THREE.BoxGeometry(0.7, 0.16, 0.32);
    const metal = new THREE.MeshLambertMaterial({ color: 0x4a4f55 });
    const poles = new THREE.InstancedMesh(pole, metal, list.length), arms = new THREE.InstancedMesh(arm, metal, list.length);
    const heads = new THREE.InstancedMesh(lampHead, head, list.length);
    const pools = new THREE.InstancedMesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({
      map: pool, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0, polygonOffset: true, polygonOffsetFactor: -2,
    }), list.length);
    pools.name = 'lamps'; // light on the road, not a thing: post.js's shadows pass it by -- three's own ignore its opacity
    const M = new THREE.Matrix4(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), P = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0), flat = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), -Math.PI / 2);
    list.forEach((l, i) => {
      const tall = l.kid ? LANTERN.pole : LAMP.pole, sunk = l.kid ? LANTERN.sunk : LAMP.sunk, reach = l.kid ? 0.5 : LAMP.arm;
      const base = Math.min(l.base, l.y) - sunk, top = l.y + tall, turn = Math.atan2(l.tx, l.tz) - Math.PI / 2;
      poles.setMatrixAt(i, M.compose(P.set(l.x, (base + top) / 2, l.z), Q.identity(), S.set(1, top - base, 1)));
      Q.setFromAxisAngle(up, -turn);
      arms.setMatrixAt(i, M.compose(P.set(l.x + l.tx * reach / 2, top, l.z + l.tz * reach / 2), Q, S.set(reach, 1, 1)));
      const hx = l.x + l.tx * reach, hz = l.z + l.tz * reach;
      heads.setMatrixAt(i, M.compose(P.set(hx, top - 0.1, hz), Q, S.set(1, 1, 1)));
      pools.setMatrixAt(i, M.compose(P.set(hx, l.y + 0.06, hz), flat, S.setScalar(LAMP.pool * (l.kid ? 0.6 : 1) * 2)));
      // its light as strong on the ground under it as a street lamp's: a lantern's, lower, by its height squared
      spots.push(Object.assign(new THREE.Vector3(hx, top - 0.3, hz), { power: (tall / LAMP.pole) ** 2 }));
    });
    group.add(poles, arms, heads, pools); group.userData.pools = pools; group.userData.own = [metal, pools.material];
    (typeof scenery !== 'undefined' && scenery ? scenery : scene).add(group);
  }

  appHooks.frame.push(() => {
    if (built !== world) { built = world; build(world); }
    const light = sky.light(), night = lampGlow(mode(), light ? 1 - Math.max(light.day, light.dusk * 0.4) : 0);
    head.color.set(HEAD_DAY).lerp(headNight, night);
    if (group) group.userData.pools.material.opacity = 0.55 * night;
    // a few real lights, on the lamps nearest the camera, for what passes under them
    if (Date.now() - at < LAMP.every) return;
    at = Date.now();
    const near = spots.map(p => [p.distanceToSquared(camera.position), p]).sort((a, b) => a[0] - b[0]).slice(0, LAMP.near);
    lights.forEach((l, i) => { const s = near[i]; l.intensity = s && night > 0.05 ? 60 * night * s[1].power : 0; if (s) l.position.copy(s[1]); });
  });
  return { count: () => spots.length };
}
