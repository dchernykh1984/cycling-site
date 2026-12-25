'use strict';
/* A boiler house's chimneys: lm.stacks, [latitude, longitude, height, metres across at its foot] each, banded by turns in
   the colours of lm.bands, the first on top, lm.band metres each, over a shaft of lm.c. */
addObject('chimneys', (G, lm, T, { land }) => {
  const { at, part } = sightParts(G, lm, T, land);
  lm.stacks.forEach(([lat, lon, h, d]) => {
    const p = at([lat, lon]), wide = y => d / 2 * (1 - .42 * y / h); // narrower upwards
    part('chimney', p, 0, (k, root) => {
      const cuts = [h]; lm.bands.forEach(() => cuts.push(cuts[cuts.length - 1] - lm.band));
      const from = Math.max(0, cuts[cuts.length - 1]);
      k.cyl(wide(0), wide(from), from + root, lm.c, 0, -root, 0, 14);
      lm.bands.forEach((c, i) => { const y = Math.max(0, cuts[i + 1]); if (cuts[i] > y) k.cyl(wide(y), wide(cuts[i]), cuts[i] - y, c, 0, y, 0, 14); });
      cuts.slice(1).filter(y => y > 0).forEach(y => k.cyl(wide(y) + .9, wide(y) + .9, .25, 0x55585a, 0, y, 0, 14)); k.cyl(wide(h) + .15, wide(h) + .15, .8, 0x4c4644, 0, h - .5, 0, 14); // the galleries round it, its lip
    });
  });
});
