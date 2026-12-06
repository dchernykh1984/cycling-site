'use strict';
/* A pond of a kids' map (maps/fairyland), lm.r metres across its water: a ring of sand round it, its water bright,
   and on it lm.lilies water lilies -- their leaves and flowers where the ride's seed puts them (js/fairy.js), anew each
   ride; Thumbelina's (lm.giant) as big as a raft. The water lies over the highest land under it, its bank going down
   below the lowest; the ducks of its biome swim on it at lm.water. */
const POND_SHORE_M = 1.6;
addObject('pond', (G, lm, T, { land, sink }) => {
  const r = lm.r, mats = fairyMaterials(), rnd = T.fair ? T.fair.rnd : rng(1);
  let hi = -Infinity, lo = Infinity;
  for (let i = 0; i <= 12; i++) for (const f of [0, .5, 1]) { const a = i / 12 * Math.PI * 2, y = land(lm.x + Math.sin(a) * (r + POND_SHORE_M) * f, lm.z + Math.cos(a) * (r + POND_SHORE_M) * f); hi = Math.max(hi, y); lo = Math.min(lo, y); }
  G.position.y = hi + .12;
  lm.water = G.position.y;
  const deep = G.position.y - lo + .6 + sink, fig = fairyFigure(k => {
    k.cyl(r + POND_SHORE_M, r + POND_SHORE_M + .3, deep, 0xd9c08a, 0, -deep, 0, 28); // the bank, down into the land
    k.disc(r + POND_SHORE_M, 0xe6cf98, 0, -.02, 0, 28);
    k.disc(r, 0x3fb5e0, 0, .01, 0, 28); k.disc(r * .6, 0x2fa0d0, 0, .015, 0, 24);
    const n = lm.lilies || 0, giant = lm.giant ? 3.2 : 1;
    for (let i = 0; i < n; i++) {
      const a = rnd() * Math.PI * 2, d = Math.sqrt(rnd()) * (r - 1.2 * giant), x = Math.sin(a) * d, z = Math.cos(a) * d, pr = (.45 + rnd() * .35) * giant;
      k.disc(pr, 0x3e9a3a, x, .04, z, 12); k.box(.02, .01, pr, 0x2f7a2c, x, .05, z + pr / 2, rnd() * 6);
      if (rnd() < .45) { const c = rnd() < .6 ? 0xffffff : 0xff9cc8; for (let j = 0; j < 6; j++) k.leaf(pr * .32, pr * .5, c, x, .06, z, .7, j * Math.PI / 3); k.ball(pr * .1, 0xffd23f, x, .1, z); }
    }
  }, null, mats);
  G.add(fig);
});
