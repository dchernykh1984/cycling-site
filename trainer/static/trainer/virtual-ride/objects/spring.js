'use strict';
/* A spring by the road, water running all the time from a pipe under a rock: at the sight's place a dark hollow among stones of
   lm.stone, the pipe over it (lm.pipe, its colour) and the pool under it; and what leads there -- a path from the road
   (lm.path: its places, the last by the water; lm.earth its colour, lm.wide its width), steps with handrails and a small
   bridge over a stream (lm.steps, lm.bridge: their two ends), a shelter (lm.shelter, its place), a dark post of a man's
   height with a pale tip (lm.post, its place) and a white board on a post (lm.board). */
const SPRING = { water: 0xa9c9d2, wet: 0x3c3a34, hollow: 0x14130f, wood: 0x7d6a52, rail: 1 };
addObject('spring', (G, lm, T, { land }) => {
  const { at, part } = sightParts(G, lm, T, land), S = SPRING, p = at([lm.lat, lm.lon]), path = lm.path.map(at), n = path.length, from = n > 1 ? path[n - 2] : { x: p.x, z: p.z + 1 };
  const turn = Math.atan2(from.x - p.x, from.z - p.z), over = { x: 0, y: 0, z: 0 }, ground = (x, z) => land(lm.x + x, lm.z + z);
  // the water: to whoever comes up the path
  const spring = part('spring', p, turn, (k, root) => {
    [[-1.05, -.25, 1, .95], [.95, -.3, 1.15, .8], [0, -.75, 1.5, 1.35], [-.6, -.7, 1, 1.15], [.65, -.8, 1.1, 1.1]].forEach(([x, z, d, h], i) => k.lathe([[d * .55, -root], [d * .6, h * .3], [d * .42, h * .8], [.02, h]], new THREE.Color(lm.stone).multiplyScalar(.85 + .08 * (i % 3)), x, 0, z, 6));
    k.box(1.1, .75, .3, S.hollow, 0, 0, -.12); k.cyl(.75, .75, .16, S.wet, 0, -.06, .45, 9); k.cyl(.55, .55, .04, S.water, 0, .1, .45, 9); // the hollow, the pool under it
    k.bar([0, .82, -.3], [0, .74, .42], .13, .1, lm.pipe); // the pipe
  });
  G.userData.tick = sightJets(spring, [-.03, 0, .03].map((x, i) => ({ x, y: .74, z: .42, up: 0, out: [x / 3, .3 + .04 * i], to: .12, wide: .03 })), S.water); // the water that runs from it into the pool
  G.userData.tick(0);
  if (n > 1) part('path', over, 0, k => along(path, 2).forEach((q, i, all) => { const e = all[i + 1]; if (e) k.bar([q.x, ground(q.x, q.z) - .02, q.z], [e.x, ground(e.x, e.z) - .02, e.z], lm.wide, .12, lm.earth); }), false);
  const flight = (ends, name, floor) => { // steps down a bank, a bridge over the stream: a run of boards with a rail each side
    const [a, b] = ends.map(at), run = Math.hypot(b.x - a.x, b.z - a.z), nx = -(b.z - a.z) / run * .75, nz = (b.x - a.x) / run * .75;
    part(name, over, 0, k => {
      k.bar([a.x, a.y + floor, a.z], [b.x, b.y + floor, b.z], 1.5, .18, S.wood);
      [-1, 1].forEach(s => { k.bar([a.x + nx * s, a.y + floor + S.rail, a.z + nz * s], [b.x + nx * s, b.y + floor + S.rail, b.z + nz * s], .06, .06, 0x8f9695); for (let f = 0; f <= 1.001; f += .25) k.box(.06, S.rail, .06, 0x8f9695, a.x + (b.x - a.x) * f + nx * s, a.y + (b.y - a.y) * f + floor, a.z + (b.z - a.z) * f + nz * s); });
    }, false);
  };
  if (lm.steps) flight(lm.steps, 'steps', .12);
  if (lm.bridge) flight(lm.bridge, 'bridge', .35);
  if (lm.shelter) { const q = at(lm.shelter); part('shelter', q, turn, (k, root) => { [-1, 1].forEach(x => [-1, 1].forEach(z => k.box(.14, 2.3 + root, .14, S.wood, x * 1.2, -root, z * 1.2))); k.cone(2.4, 1.1, 0x6b3b2a, 0, 2.25, 0, 4); [-1, 1].forEach(x => k.box(.4, .08, 2.2, S.wood, x * 1, .45, 0)); }); }
  if (lm.post) { const q = at(lm.post); part('post', q, turn, (k, root) => { k.cyl(.17, .13, 1.55 + root, 0x23221f, 0, -root, 0, 6); k.cone(.16, .32, 0xd9d6c8, 0, 1.55, 0, 6); }); }
  if (lm.board) { const q = at(lm.board); part('board', q, turn, (k, root) => { k.box(.07, 2.6 + root, .07, 0xb9a65c, 0, -root, 0); k.box(.75, .55, .05, 0xeeeeea, 0, 2.05, .06); [0, 1, 2].forEach(i => k.box(.55, .05, .01, 0x55585a, 0, 2.18 + i * .14, .09)); }); }
});
