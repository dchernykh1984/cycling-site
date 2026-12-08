'use strict';
/* Through-type steel mudflow catchers across a valley -- the Malaya Almatinka's: "two rows of through-type metal
   mudflow catchers 6 m high" some 2 km above the Butakovka's mouth, put up after the mudflow of 1999 (the debris-flow
   conference's field trip guide, Almaty 2017; OpenStreetMap's "Противоселевая дамба" tags them 10 m). Each row (lm.rows, [[[latitude, longitude], ...], ...]) a line of steel
   posts CATCHER_STEP_M apart, lm.h metres over the land under each (6 unless given), joined at their tops and halfway
   up and braced across each bay: water and stones pass, a mudflow's boulders are held. Where a row meets the route's
   road it leaves the road open, both ways' carriageways. */
const CATCHER_STEP_M = 3, CATCHER_BAR_M = .22, CATCHER_ROAD_M = 2;
addObject('catcher', (G, lm, T, { land }) => {
  G.userData.spread = true; G.position.set(lm.x, 0, lm.z); // it stands each part on the land itself
  const h = lm.h || 6, clear = T.route.width / 2 + CATCHER_ROAD_M, bars = [];
  const at = (p, y) => new THREE.Vector3(p.x - lm.x, y, p.z - lm.z);
  lm.rows.forEach(row => {
    const line = along(row.map(q => { const v = proj(q[0], q[1], T.origin); return { x: v.x, z: v.z }; }), CATCHER_STEP_M);
    let last = null;
    line.forEach(p => {
      if (routeGap(T, p.x, p.z) < clear) { last = null; return; } // the road left open
      const y = land(p.x, p.z), post = { foot: at(p, y - .5), mid: at(p, y + h / 2), top: at(p, y + h) };
      bars.push([post.foot, post.top]);
      if (last) bars.push([last.top, post.top], [last.mid, post.mid], [last.foot, post.top]);
      last = post;
    });
  });
  // every post, rail and brace one bar of steel: a box from one end to the other, all of them drawn at once
  const im = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshLambertMaterial({ color: lm.c || 0x5d6267 }), bars.length);
  const M = new THREE.Matrix4(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0), d = new THREE.Vector3();
  bars.forEach(([a, b], i) => {
    d.subVectors(b, a); const L = d.length(); Q.setFromUnitVectors(up, d.normalize());
    M.compose(a.clone().add(b).multiplyScalar(.5), Q, S.set(CATCHER_BAR_M, L, CATCHER_BAR_M)); im.setMatrixAt(i, M);
  });
  im.name = 'catcher'; G.add(im);
});
ONE_BUILD.add('catcher');
