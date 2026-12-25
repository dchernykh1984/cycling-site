'use strict';
/* An old pier out into the sea: a deck lm.wide metres wide and lm.up over the water along lm.line, [[latitude, longitude], ...]
   from its root on the shore, and across its end along lm.head, lm.headWide metres wide; under both pairs of piles every
   PIER_SPAN_M with a beam across, railings on both sides of the way out to the head. deck, beam, pile, rail: their
   colours; sheet, the steel wall that holds the shore at its root. */
const PIER_SPAN_M = 6.5, PIER_RAIL_M = 1.1, PIER_DEEP_M = 4, PIER_SHEET_M = 9;
addObject('pier', (G, lm, T, { figure }) => {
  G.userData.spread = true; G.position.set(lm.x, 0, lm.z); // on the sea's level, its piles down to the bed
  const bin = { P: [], C: [], U: [], I: [] }, rail = new THREE.Color(lm.rail);
  figure(k => {
    const stretch = (pts, wide) => pts.slice(1).forEach((p, i) => {
      const a = xzOf(T, pts[i]), b = xzOf(T, p), L = Math.hypot(b.x - a.x, b.z - a.z), ry = Math.atan2(b.x - a.x, b.z - a.z), n = Math.round(L / PIER_SPAN_M);
      const at = (s, off) => [a.x + (b.x - a.x) * s / L + Math.cos(ry) * off - lm.x, a.z + (b.z - a.z) * s / L - Math.sin(ry) * off - lm.z];
      const lay = (w, h, d, c, s, off, y) => { const [x, z] = at(s, off); k.box(w, h, d, c, x, y, z, ry); };
      lay(wide, .2, L, lm.deck, L / 2, 0, lm.up - .2);
      [-1, 1].forEach(side => lay(.3, .45, L, lm.beam, L / 2, side * (wide / 2 - .3), lm.up - .65));
      for (let j = 0; j <= n; j++) {
        lay(wide + .3, .4, .4, lm.beam, L * j / n, 0, lm.up - 1.05);
        [-1, 1].forEach(side => { const [x, z] = at(L * j / n, side * (wide / 2 - .25)); k.box(.42, lm.up + PIER_DEEP_M - 1, .42, lm.pile, x, -PIER_DEEP_M, z, ry); });
      }
    });
    stretch(lm.line, lm.wide); stretch(lm.head, lm.headWide);
    const a = xzOf(T, lm.line[0]), b = xzOf(T, lm.line[1]), ry = Math.atan2(b.x - a.x, b.z - a.z);
    k.box(PIER_SHEET_M, lm.up + PIER_DEEP_M - .3, .5, lm.sheet, a.x - lm.x, -PIER_DEEP_M, a.z - lm.z, ry);
  });
  const run = lineRun(T, lm.line, () => lm.up, EDGE_STEP_M);
  [-1, 1].forEach(side => edgeBand(bin, run, [[side * (lm.wide / 2 - .1), 0], [side * (lm.wide / 2 - .1), PIER_RAIL_M]], rail, .5, PIER_RAIL_M));
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(bin.P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(bin.C, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(bin.U, 2)); g.setIndex(bin.I); g.computeVertexNormals(); g.translate(-lm.x, 0, -lm.z);
  G.add(new THREE.Mesh(g, FENCES.bars()));
});
