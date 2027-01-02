'use strict';
/* A small house by the road: its plan, four corners (lm.outline, [[latitude, longitude], ...]), the first side its front,
   and how it looks (houseShapes, below); a porch (lm.porch) before it; lm.up, its floor so many metres over its land, on
   the top of a bank's face (js/roadside.js edgeCut); and what else of its yard is seen from the road, lm.rails, low fences
   of rails, each { pts, h, c: its pieces' colours by turns } */
addObject('house', (G, lm, T, { land }) => {
  const { at, part } = sightParts(G, lm, T, land), plan = planOf(lm.outline.map(at));
  plan.y += lm.up || 0;
  part('house', plan, plan.turn, (k, root) => houseShapes(k, plan, root, lm));
  // the rails: a post at each place, a rail between two
  (lm.rails || []).forEach(({ pts, h, c }) => part('yard', { x: 0, y: 0, z: 0 }, 0, k => pts.map(at).forEach((p, i, all) => {
    const colour = c[i % c.length], q = all[i - 1]; k.box(.09, h + SIGHT_ROOT_M, .09, colour, p.x, p.y - SIGHT_ROOT_M, p.z);
    if (q) k.bar([q.x, q.y + h - .08, q.z], [p.x, p.y + h - .08, p.z], .05, .14, colour);
  }), false));
});
// A house's shapes, its front along +z, on plan's length and depth (js/landmarks.js planOf), foot metres down. How it looks: h its
// walls' height, c their colour, base [height, colour] a foot of another, lip [height, colour] a strip of tin round them;
// roofs [front slope's, rear one's] over them, their ridge along the front, pitch metres up a metre in, eaves metres out,
// attic the gables' colour -- or flat [thickness, colour, metres its rear stands lower], a slab for a roof; windows and
// doors on its sides, each [side, metres from the side's middle to its right, metres over the floor, width, height,
// colour], a barred one with one more, the bars'; porch { at, w, d, h, c: its frame's colour, glass, roof }
function houseShapes(k, { L, W }, foot, { h, c, base, lip, roofs, pitch = .42, eaves = .45, attic = c, flat, windows = [], porch }) {
  k.box(L, h + foot, W, c, 0, -foot, 0);
  if (base) k.box(L + .06, base[0] + foot, W + .06, base[1], 0, -foot, 0);
  if (lip) k.box(L + .7, .05, W + .7, lip[1], 0, lip[0], 0);
  if (roofs) {
    const rise = W / 2 * pitch, slope = Math.atan(pitch), long = (W / 2 + eaves) / Math.cos(slope);
    [[1, roofs[0]], [-1, roofs[1] || roofs[0]]].forEach(([s, colour]) => k.box(L + 2 * eaves, .1, long, colour, 0, h + rise - Math.sin(slope) * long / 2, s * Math.cos(slope) * long / 2, 0, s * slope));
    k.slab([[-W / 2, 0], [W / 2, 0], [0, rise]], L - .02, attic, 0, h, 0, Math.PI / 2);
  }
  if (flat) { const tip = Math.atan2(flat[2], W); k.box(L + 2 * eaves, flat[0], (W + 2 * eaves) / Math.cos(tip), flat[1], 0, h + .05, 0, 0, -tip); }
  // what a side has on it, drawn a little proud of its wall
  const turns = { front: 0, right: Math.PI / 2, rear: Math.PI, left: -Math.PI / 2 };
  windows.forEach(([side, x, y, w, tall, colour, bars]) => {
    const a = turns[side], out = (side === 'front' || side === 'rear' ? W : L) / 2, on = (u, o) => [u * Math.cos(a) + (out + o) * Math.sin(a), -u * Math.sin(a) + (out + o) * Math.cos(a)];
    const [bx, bz] = on(x, 0); k.box(w, tall, .08, colour, bx, y, bz, a);
    if (bars) for (let u = -w / 2; u <= w / 2 + .01; u += w / 5) { const [px, pz] = on(x + u, .07); k.box(.03, tall + .1, .03, bars, px, y - .05, pz, a); }
  });
  if (porch) {
    const { at, w, d, h: ph, c: frame, glass, roof } = porch, z = W / 2 + d / 2;
    k.box(w - .08, ph + foot, d - .04, glass, at, -foot, z - .02);
    for (let n = 0; n <= 4; n++) k.box(.07, ph, .07, frame, at - w / 2 + w * n / 4, 0, W / 2 + d);
    [0, .9, ph - .07].forEach(y => k.box(w + .07, .07, d + .07, frame, at, y, z));
    k.box(w + .5, .06, d + .4, roof, at, ph, z, 0, .12);
  }
}
