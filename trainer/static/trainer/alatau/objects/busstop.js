'use strict';
/* A bus stop by the road where OpenStreetMap has its platforms (lm.stops, [[latitude, longitude, shelter], ...]; the
   maintainer, 2026-12-08: the Medeu road's above the Royal Tulip hotel): a shelter -- a roof on four posts, glass at
   its back and sides, a bench -- where the platform has one (OpenStreetMap's shelter=yes), and beside it, or alone where
   there is none, a pole with the bus stop's sign; each beside the road, its edge BUSSTOP_OFF_M off, open to the road. */
const BUSSTOP_W = 3.2, BUSSTOP_D = 1.5, BUSSTOP_H = 2.4, BUSSTOP_OFF_M = .8, BUSSTOP_POLE_M = 2.7, BUSSTOP_ROOT_M = .6;
let busstopSign = null;
addObject('busstop', (G, lm, T, { land }) => {
  G.userData.spread = true; G.position.set(lm.x, 0, lm.z); // it stands each platform on the land itself
  const W = T.route.width, lam = c => new THREE.MeshLambertMaterial({ color: c }), metal = lam(0x6b7480), roof = lam(0x2f5d8a);
  const glass = new THREE.MeshLambertMaterial({ color: 0xbcd6e6, transparent: true, opacity: .45, depthWrite: false }), seat = lam(0x8a6a4a);
  // the sign: a blue square, a white bus on it -- the stop's sign as the road's rules draw it -- made once for every stop
  if (!busstopSign) busstopSign = new THREE.MeshBasicMaterial({ map: canvasTex(128, 128, (g, w, h) => {
    g.fillStyle = '#ffffff'; g.fillRect(0, 0, w, h); g.fillStyle = '#1f5fae'; g.fillRect(6, 6, w - 12, h - 12);
    g.fillStyle = '#ffffff'; g.fillRect(28, 38, 72, 44); g.fillStyle = '#1f5fae'; [34, 54, 74].forEach(x => g.fillRect(x, 44, 14, 16));
    g.fillStyle = '#ffffff'; [42, 86].forEach(x => { g.beginPath(); g.arc(x, 86, 8, 0, 7); g.fill(); });
  }) });
  const part = (S, geo, mat, x, y, z) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); S.add(m); return m; };
  lm.stops.forEach(([la, lo, shelter]) => {
    let { x, z } = proj(la, lo, T.origin);
    // off the road -- both its ways --, its edge BUSSTOP_OFF_M away: where the platform stands too near, the nearest
    // place clear of them out across the road, either side, further out where the other way lies there (two of the
    // Forestry's, between the carriageways, came onto the road)
    const keep = W / 2 + BUSSTOP_OFF_M + (shelter ? BUSSTOP_D / 2 : 0);
    if (routeGap(T, x, z) < keep) {
      const o = sampleAt(T, routeNearest(T, x, z).s, {});
      let best = null;
      for (let k = 0; k < 8 && !best; k++) for (const side of [1, -1]) {
        const out = (keep + k * 3) * side, cx = o.x - o.tz * out, cz = o.z + o.tx * out;
        if (routeGap(T, cx, cz) >= keep - .01) { const dd = Math.hypot(cx - x, cz - z); if (!best || dd < best.dd) best = { x: cx, z: cz, dd }; }
      }
      if (best) { x = best.x; z = best.z; }
    }
    // its open side to the road nearest it
    const o = sampleAt(T, routeNearest(T, x, z).s, {});
    let nx = x - o.x, nz = z - o.z; const d = Math.hypot(nx, nz) || 1; nx /= d; nz /= d;
    // its floor at the road's level or the land's highest under its corners -- the gravel shoulder lies at the road's,
    // the land under it lower: on the land, a stop stood sunk to its bench --, its posts down into the land
    const rot = Math.atan2(nx, nz), cr = Math.cos(rot), sr = Math.sin(rot), fw = shelter ? BUSSTOP_W / 2 : .3, fd = shelter ? BUSSTOP_D / 2 : .3;
    let base = o.y;
    [[-1, -1], [-1, 1], [1, -1], [1, 1]].forEach(([a, b]) => { base = Math.max(base, land(x + a * fw * cr + b * fd * sr, z - a * fw * sr + b * fd * cr)); });
    const S = new THREE.Group(); S.name = 'busstop'; S.position.set(x - lm.x, base, z - lm.z); S.rotation.y = rot; G.add(S);
    if (shelter) {
      const hw = BUSSTOP_W / 2, hd = BUSSTOP_D / 2, post = new THREE.BoxGeometry(.08, BUSSTOP_H + BUSSTOP_ROOT_M, .08), pane = BUSSTOP_H - .3;
      [-1, 1].forEach(a => [-1, 1].forEach(b => part(S, post, metal, a * (hw - .05), (BUSSTOP_H - BUSSTOP_ROOT_M) / 2, b * (hd - .05))));
      part(S, new THREE.BoxGeometry(BUSSTOP_W + .3, .1, BUSSTOP_D + .3), roof, 0, BUSSTOP_H + .05, 0);
      part(S, new THREE.BoxGeometry(BUSSTOP_W, pane, .04), glass, 0, .3 + pane / 2, hd - .03); // the back, away from the road
      [-1, 1].forEach(a => part(S, new THREE.BoxGeometry(.04, pane, BUSSTOP_D * .7), glass, a * (hw - .03), .3 + pane / 2, hd - BUSSTOP_D * .35));
      part(S, new THREE.BoxGeometry(BUSSTOP_W * .6, .06, .4), seat, 0, .45, hd - .3);
    }
    // the sign at the shelter's downhill end, or alone by the road
    const px = shelter ? BUSSTOP_W / 2 + .5 : 0, pz = shelter ? -BUSSTOP_D / 2 : 0;
    part(S, new THREE.BoxGeometry(.07, BUSSTOP_POLE_M + BUSSTOP_ROOT_M, .07), metal, px, (BUSSTOP_POLE_M - BUSSTOP_ROOT_M) / 2, pz);
    const sign = part(S, new THREE.PlaneGeometry(.5, .5), busstopSign, px, BUSSTOP_POLE_M - .2, pz - .05);
    sign.rotation.y = Math.PI; // facing the road
  });
});
