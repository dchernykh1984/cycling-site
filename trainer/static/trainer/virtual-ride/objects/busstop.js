'use strict';
/* A bus stop by the road where OpenStreetMap has its platforms (lm.stops, [[latitude, longitude, shelter], ...]; the
   maintainer, 2026-12-08: the Medeu road's above the Royal Tulip hotel): a shelter -- a roof on four posts, glass at
   its back and sides, a bench -- where the platform has one (OpenStreetMap's shelter=yes), and beside it, or alone where
   there is none, a pole with the bus stop's sign; each beside the road, its edge BUSSTOP_OFF_M off, open to the road. */
const BUSSTOP_W = 3.2, BUSSTOP_D = 1.5, BUSSTOP_H = 2.4, BUSSTOP_OFF_M = .8, BUSSTOP_POLE_M = 2.7, BUSSTOP_ROOT_M = .6;
// the map's roads round the route as drawn (T.route.roads: { w, pts }), in metres: a stop keeps off them as off the route's
// own -- Muztau's second shelter stood on its bus bay's road
function busstopRoads(T) {
  if (!T.busstopRoads) T.busstopRoads = (T.route.roads || []).map(r => ({ h: (r.w || 6) / 2, p: r.pts.map(q => proj(q[0], q[1], T.origin)) }));
  return T.busstopRoads;
}
// whether a stop's middle at (x, z) keeps `room` metres -- its half depth and BUSSTOP_OFF_M -- off every road's edge, a dual
// road's other half's too: Al-Farabi's and Abay's stops across the median stood on it (2026-12-27)
function busstopClear(T, x, z, room) {
  if (routeGap(T, x, z) < wideHalf(T, routeNearest(T, x, z).s) + room - .01 || onOther(T, x, z, room - .01)) return false;
  return busstopRoads(T).every(r => r.p.every((a, i) => {
    const b = r.p[i + 1]; if (!b) return true;
    const dx = b.x - a.x, dz = b.z - a.z, f = clamp(((x - a.x) * dx + (z - a.z) * dz) / (dx * dx + dz * dz || 1), 0, 1);
    return Math.hypot(a.x + dx * f - x, a.z + dz * f - z) >= r.h + room - .01;
  }));
}
// where each of a sight's platforms stands: [[x, z, shelter], ...], worked out once: trees keep off them too (js/world.js)
function busstopPlaces(T, lm) {
  if (!lm.places) lm.places = lm.stops.map(([la, lo, shelter]) => {
    let { x, z } = proj(la, lo, T.origin);
    // off the road -- both its ways -- and the roads round it, its edge BUSSTOP_OFF_M away: where the platform stands
    // too near, the nearest place clear of them out across the road, either side, further out where the other way or
    // another road lies there (two of the Forestry's, between the carriageways, came onto the road)
    const room = BUSSTOP_OFF_M + (shelter ? BUSSTOP_D / 2 : 0);
    if (!busstopClear(T, x, z, room)) {
      const { s } = routeNearest(T, x, z), o = sampleAt(T, s, {}), keep = wideHalf(T, s) + room;
      let best = null;
      for (let k = 0; k < 8 && !best; k++) for (const side of [1, -1]) {
        const out = (keep + k * 3) * side, cx = o.x - o.tz * out, cz = o.z + o.tx * out;
        if (busstopClear(T, cx, cz, room)) { const dd = Math.hypot(cx - x, cz - z); if (!best || dd < best.dd) best = { x: cx, z: cz, dd }; }
      }
      if (best) { x = best.x; z = best.z; }
    }
    return [x, z, shelter];
  });
  return lm.places;
}
// the parts every stop shares, made once, each kind drawn for a stop as one instanced mesh: one mesh a part, the Medeu
// road's stops were 176 draws, 42 of them see-through panes sorted every frame (review, 2026-12-08)
let busstopKit = null;
function busstopParts() {
  if (busstopKit) return busstopKit;
  const lam = c => new THREE.MeshLambertMaterial({ color: c }), metal = lam(0x6b7480), pane = BUSSTOP_H - .3;
  const glass = new THREE.MeshLambertMaterial({ color: 0xbcd6e6, transparent: true, opacity: .45, depthWrite: false });
  // the sign: a blue square, a white bus on it -- the stop's sign as the road's rules draw it
  const sign = printed(new THREE.MeshBasicMaterial({ map: canvasTex(128, 128, (g, w, h) => {
    g.fillStyle = '#ffffff'; g.fillRect(0, 0, w, h); g.fillStyle = '#1f5fae'; g.fillRect(6, 6, w - 12, h - 12);
    g.fillStyle = '#ffffff'; g.fillRect(28, 38, 72, 44); g.fillStyle = '#1f5fae'; [34, 54, 74].forEach(x => g.fillRect(x, 44, 14, 16));
    g.fillStyle = '#ffffff'; [42, 86].forEach(x => { g.beginPath(); g.arc(x, 86, 8, 0, 7); g.fill(); });
  }) }));
  busstopKit = {
    post: [new THREE.BoxGeometry(.08, BUSSTOP_H + BUSSTOP_ROOT_M, .08), metal],
    roof: [new THREE.BoxGeometry(BUSSTOP_W + .3, .1, BUSSTOP_D + .3), lam(0x2f5d8a)],
    back: [new THREE.BoxGeometry(BUSSTOP_W, pane, .04), glass],
    side: [new THREE.BoxGeometry(.04, pane, BUSSTOP_D * .7), glass],
    bench: [new THREE.BoxGeometry(BUSSTOP_W * .6, .06, .4), lam(0x8a6a4a)],
    // a shelter's concrete platform and a pole, each as deep as the land under it asks (a stop's own scale)
    slab: [new THREE.BoxGeometry(BUSSTOP_W + .6, 1, BUSSTOP_D + .6), lam(0x9c9a94)],
    pole: [new THREE.BoxGeometry(.07, 1, .07), metal],
    sign: [new THREE.PlaneGeometry(.5, .5), sign]
  };
  return busstopKit;
}
addObject('busstop', (G, lm, T, { land }) => {
  G.userData.spread = true; G.position.set(lm.x, 0, lm.z); // it stands each platform on the land itself
  const kit = busstopParts(), parts = {}, P = new THREE.Matrix4(), L = new THREE.Matrix4(), turn = new THREE.Matrix4().makeRotationY(Math.PI), S = new THREE.Vector3();
  const put = (kind, x, y, z, back, tall = 1) => {
    L.makeTranslation(x, y, z); if (back) L.multiply(turn); if (tall !== 1) L.scale(S.set(1, tall, 1));
    (parts[kind] = parts[kind] || []).push(P.clone().multiply(L));
  };
  G.userData.platforms = []; // where each stands, as built: { x, z, rot }
  busstopPlaces(T, lm).forEach(([x, z, shelter]) => {
    // its open side to the road nearest it
    const o = sampleAt(T, routeNearest(T, x, z).s, {});
    let nx = x - o.x, nz = z - o.z; const d = Math.hypot(nx, nz) || 1; nx /= d; nz /= d;
    // its floor at the road's level or the land's highest under its corners -- the gravel shoulder lies at the road's,
    // the land under it lower: on the land, a stop stood sunk to its bench
    const rot = Math.atan2(nx, nz), cr = Math.cos(rot), sr = Math.sin(rot), fw = shelter ? BUSSTOP_W / 2 : .3, fd = shelter ? BUSSTOP_D / 2 : .3;
    const under = (a, b) => land(x + a * cr + b * sr, z - a * sr + b * cr), corners = [[-1, -1], [-1, 1], [1, -1], [1, 1]];
    let base = o.y;
    corners.forEach(([a, b]) => { base = Math.max(base, under(a * fw, b * fd)); });
    // down into the land from the floor: past the shoulder the land falls away under the road's fill, and a shelter
    // stood on its posts 1.35 m over it (review, 2026-12-08) -- it stands on a concrete platform now, a pole alone down
    const deep = (a, b) => Math.max(BUSSTOP_ROOT_M, base - under(a, b) + BUSSTOP_ROOT_M);
    P.makeRotationY(rot).setPosition(x - lm.x, base, z - lm.z); G.userData.platforms.push({ x, z, rot });
    if (shelter) {
      const hw = BUSSTOP_W / 2, hd = BUSSTOP_D / 2, pane = BUSSTOP_H - .3;
      const slab = Math.max(...corners.map(([a, b]) => deep(a * (hw + .3), b * (hd + .3)))) + .02; // its top 2 cm over the floor
      put('slab', 0, .02 - slab / 2, 0, false, slab);
      [-1, 1].forEach(a => [-1, 1].forEach(b => put('post', a * (hw - .05), (BUSSTOP_H - BUSSTOP_ROOT_M) / 2, b * (hd - .05))));
      put('roof', 0, BUSSTOP_H + .05, 0);
      put('back', 0, .3 + pane / 2, hd - .03); // the back, away from the road
      [-1, 1].forEach(a => put('side', a * (hw - .03), .3 + pane / 2, hd - BUSSTOP_D * .35));
      put('bench', 0, .45, hd - .3);
    }
    // the sign at the shelter's end ahead of the traffic on its side of the road, or alone by the road
    const px = shelter ? BUSSTOP_W / 2 + .5 : 0, pz = shelter ? -BUSSTOP_D / 2 : 0;
    const pole = deep(px, pz); put('pole', px, (BUSSTOP_POLE_M - pole) / 2, pz, false, BUSSTOP_POLE_M + pole);
    put('sign', px, BUSSTOP_POLE_M - .2, pz - .05, true); // facing the road
  });
  Object.entries(parts).forEach(([kind, ms]) => {
    const [geo, mat] = kit[kind], im = new THREE.InstancedMesh(geo, mat, ms.length);
    ms.forEach((m, i) => im.setMatrixAt(i, m)); im.name = 'busstop'; im.userData.kind = kind; G.add(im);
  });
});
