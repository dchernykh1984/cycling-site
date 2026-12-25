'use strict';
/* A wall of icons by the road: rubble (stone, [colours], joint) lm.wide metres long and lm.h high on a plinth, x along it and
   +z to its front; left and right of a little shrine of tiles on white columns its arched niches, lm.niches, [how many to
   the left, to the right], each a saint's: blue over dark in a rim, a robe and a halo in plain colours, no face. */
const ICONWALL_NICHE = [1.35, 2.1], ICONWALL_PLINTH = .45, ICONWALL_SHRINE = 2.6, ICONWALL_THICK = .5;
addObject('iconwall', (G, lm, T, { stone, figure, sink }) => {
  const [left, right] = lm.niches, each = (lm.wide - ICONWALL_SHRINE) / (left + right), [w, h] = ICONWALL_NICHE, front = ICONWALL_THICK / 2;
  const middle = -lm.wide / 2 + each * left + ICONWALL_SHRINE / 2; // the shrine's
  stone(lm.wide, ICONWALL_PLINTH, ICONWALL_THICK + .5, lm.stone, lm.joint, 0, 0, .25);
  stone(each * left, lm.h - ICONWALL_PLINTH, ICONWALL_THICK, lm.stone, lm.joint, -lm.wide / 2 + each * left / 2, ICONWALL_PLINTH, 0);
  stone(each * right, lm.h - ICONWALL_PLINTH - .3, ICONWALL_THICK, lm.stone, lm.joint, lm.wide / 2 - each * right / 2, ICONWALL_PLINTH, 0);
  stone(ICONWALL_SHRINE, lm.h - ICONWALL_PLINTH - .8, ICONWALL_THICK, lm.stone, lm.joint, middle, ICONWALL_PLINTH, 0);
  stone(ICONWALL_SHRINE - .7, .55, .5, lm.stone, lm.joint, middle, ICONWALL_PLINTH, .5); // its trough
  figure(k => {
    const arch = (g, y0, y1, n = 8) => { const r = w / 2 + g, spring = h - w / 2; return [[-r, y0], [r, y0], ...(y1 ? [[r, y1], [-r, y1]] : Array.from({ length: n + 1 }, (_, i) => [r * Math.cos(i * Math.PI / n), spring + r * Math.sin(i * Math.PI / n)]))]; };
    for (let i = 0; i < left + right; i++) {
      const x = i < left ? -lm.wide / 2 + each * (i + .5) : lm.wide / 2 - each * (left + right - i - .5), robe = lm.robes[i % lm.robes.length];
      const lay = (pts, c, off) => k.slab(pts, 0, c, x, ICONWALL_PLINTH + .1, front + off);
      lay(arch(.12, -.1), lm.rim, .02); lay(arch(0, 0), lm.blue, .04); lay(arch(0, 0, .5), lm.dark, .06);
      lay([[-.3, .12], [.3, .12], [.24, 1.05], [.16, 1.35], [-.16, 1.35], [-.24, 1.05]], robe[0], .08);
      lay([[-.09, .12], [.09, .12], [.12, 1.3], [-.12, 1.3]], robe[1], .1);
      lay(Array.from({ length: 10 }, (_, j) => [.2 * Math.cos(j * Math.PI / 5), 1.52 + .2 * Math.sin(j * Math.PI / 5)]), '#e0b04a', .08);
    }
    const eave = lm.h - .75, half = ICONWALL_SHRINE / 2;
    [-1, 1].forEach(s => k.cyl(.11, .1, eave - ICONWALL_PLINTH, '#f2efe8', middle + s * (half - .35), ICONWALL_PLINTH, .85, 8));
    k.box(ICONWALL_SHRINE - .3, .16, .25, '#f2efe8', middle, eave - .16, .85);
    k.box(ICONWALL_SHRINE - .8, .9, .04, '#cfd3d0', middle, 1.15, front + .02); // the pale plaster behind it
    k.box(ICONWALL_SHRINE + .2, .12, 1.6, lm.tile, middle, eave + .2, .45, 0, .32);
  });
});
