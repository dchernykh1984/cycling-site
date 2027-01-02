'use strict';
/* A house gone to its walls, told wall by wall, in metres east and south of the sight's place: walls [{ pts: [[x, z], [x, z]],
   tops: [h, ...] what is left of its height, at even steps from the one end to the other, gaps: [[metres from the first end, y,
   w, h], ...] its doors and windows, c: the plaster on it, rubble alone without }, ...], all over the sight's floor, lm.up over
   the land at its place. A house of a map's outlines is js/homes.js's */
addObject('ruin', (G, lm, T, { sink }) => G.add(ruinFigure(k => lm.walls.forEach(({ pts, tops, gaps, c }) => {
  const at = f => { const i = Math.min(tops.length - 2, Math.floor(f * (tops.length - 1))), g = f * (tops.length - 1) - i; return lm.up + tops[i] + (tops[i + 1] - tops[i]) * g; };
  ruinWall(k, pts[0], pts[1], -sink - .3, at, c, gaps, lm.up);
}))));
