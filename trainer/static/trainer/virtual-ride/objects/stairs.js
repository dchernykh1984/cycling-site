'use strict';
/* An open stair of steel up a bank beside the road, as the two on the way up to the Cosmostation (issue #802): steps on two
   strings where it climbs, a gangway with a diagonal in each bay of its rails where it runs on along the hill, legs down to
   the ground. lm.line, from the foot up: [[latitude, longitude, metres over the road at the foot], ...]; lm.c its steps'
   colour, lm.rail its rails' and legs', white where not told. */
const STAIRS = { w: 1.1, rise: .2, steep: .35, bay: 1.5, rails: [.5, 1], thin: .05, string: .16, white: '#e6e8e6' };
addObject('stairs', (G, lm, T, { land }) => {
  const { at, part } = sightParts(G, lm, T, land), { w, rise, steep, bay, rails, thin, string, white } = STAIRS;
  const [step, steel] = [lm.c, lm.rail].map(c => new THREE.Color(c || white).getHex()), foot = sampleAt(T, routeNearest(T, lm.x, lm.z).s, {}).y;
  const line = lm.line.map(p => ({ ...at(p), h: foot + p[2] }));
  part('stairs', { x: 0, y: 0, z: 0 }, 0, k => line.slice(1).forEach((b, i) => {
    const a = line[i], far = Math.hypot(b.x - a.x, b.z - a.z), up = b.h - a.h, turn = Math.atan2(b.x - a.x, b.z - a.z), climbs = up / far > steep;
    const on = (u, side = 0, h = 0) => [a.x + (b.x - a.x) * u + Math.cos(turn) * side, a.h + up * u + h, a.z + (b.z - a.z) * u - Math.sin(turn) * side];
    if (climbs) for (let n = Math.ceil(up / rise), j = 0; j < n; j++) { const [x, , z] = on((j + .5) / n); k.box(w, thin, far / n + .04, step, x, a.h + up * (j + 1) / n - thin, z, turn); }
    else k.bar(on(0, 0, -thin / 2), on(1, 0, -thin / 2), w, thin, step);
    const bays = Math.max(1, Math.round(far / bay));
    [-1, 1].forEach(s => {
      const side = s * w / 2, top = rails[rails.length - 1];
      k.bar(on(0, side, -string / 2), on(1, side, -string / 2), thin, string, steel);
      rails.forEach(h => k.bar(on(0, side, h), on(1, side, h), thin, thin, steel));
      for (let j = 0; j <= bays; j++) {
        const [x, y, z] = on(j / bays, side), ground = Math.min(y, land(lm.x + x, lm.z + z) - .4);
        k.box(thin, y + top - ground, thin, steel, x, ground, z, turn);
        if (j && !climbs) k.bar(on((j - 1) / bays, side, j % 2 ? 0 : top), on(j / bays, side, j % 2 ? top : 0), thin, thin, steel);
      }
    });
  }), false);
});
