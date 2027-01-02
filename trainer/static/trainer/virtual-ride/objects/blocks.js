'use strict';
/* A small thing by the road put together of plain blocks -- a fountain, a tank-house, a shrine, a bench under its roof --, in
   metres, x along it and +z to its front, which lm.rot turns to the road: blocks [[w, h, d, x, y, z, colour, tip], ...], each
   standing on y, its top tipped `tip` radians to the front, or built of stones, [their colours..., the joints'] in place of its
   colour; rounds [[r, r at its top, h, x, y, z, colour], ...], its posts and tubs; and slabs [[how thick, x, y, z, colour,
   [[x, y], ...]], ...], a gable or a niche by its outline. What stands on the ground (y 0) goes as deep as that falls away */
addObject('blocks', (G, lm, T, { figure, stone, sink }) => {
  const low = y => (y ? 0 : sink), built = lm.blocks.filter(b => Array.isArray(b[6]));
  built.forEach(([w, h, d, x, y, z, c]) => stone(w, h + low(y), d, c.slice(0, -1), c[c.length - 1], x, y - low(y), z));
  figure(k => {
    lm.blocks.filter(b => !built.includes(b)).forEach(([w, h, d, x, y, z, c, tip = 0]) => k.box(w, h + low(y), d, c, x, y - low(y), z, 0, tip));
    (lm.rounds || []).forEach(([r, top, h, x, y, z, c]) => k.cyl(r, top, h + low(y), c, x, y - low(y), z, 8));
    (lm.slabs || []).forEach(([d, x, y, z, c, pts]) => k.slab(pts, d, c, x, y, z));
  });
});
