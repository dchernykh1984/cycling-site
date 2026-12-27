'use strict';
/* A footbridge over the road as the city builds them, by lm.kind, from lm.pts' first place to its last, lm.w wide:
   'truss', a steel truss under its deck on concrete piers; 'arch', hung from two steel ribs between concrete towers;
   'bow', one span of a deep girder arched a little, clad in dark ribbed sheet, on splayed legs (the eastern ring
   road's, as a race's film of 2026 shows them); 'cable', hung by cables from a mast (lm.mast, how far along it, 0 to
   1) that opens upwards like a V, with hoops over the walkway; 'hanging', a thin deck on rods from two cables slung between
   lattice masts at its ends. Its stairs go down from both ends: straight on, or to the
   bearings of lm.stairs ([[the first end's], [the last's]], degrees; none where a list is empty); under a vault of the colour lm.cover, if any. A bridge of a route's own (route.over,
   js/surroundings.js) that gives a kind is drawn by the same footbridgeOver, and is no sight: nobody is told of it. */
// deep: how far its lowest part hangs under its deck's top; c its steel's colour, floor its deck's, leg its end posts'
// where they are not of concrete, rails its rails' where not its steel's; rise: an arch's, a share of its length, a bow's and
// a hanging one's, metres; ribs: its girders' ribs, their colour
const FOOTBRIDGES = {
  truss: { deep: 1.5, c: 0x9a9d9c, floor: 0x8f8d87 },
  arch: { deep: .6, c: 0x7f8584, floor: 0x77797a, rise: .19 },
  bow: { deep: 1.6, c: 0x5b5c60, floor: 0x8f8d87, leg: 0x5c6064, rise: 1.3, rails: 0xa6aaad, ribs: 0x7b7c80 },
  cable: { deep: .9, c: 0x6f7675, floor: 0x65605a },
  hanging: { deep: .3, c: 0x8d9096, floor: 0x857f74, rise: .5 }
};
const FOOTBRIDGE = { clear: 5, piece: 3, rail: 1.15, concrete: 0xb9b6ae, stair: 2.1, slope: .5, vault: 2.3, mast: 6.6, open: 3.4, leg: .3, stay: 11, lamp: 0xf3f1e6, rib: 1, head: 1.3 };
// the bridge b over the points q (js/surroundings.js overDecks), its deck's top at `deck`: its place on the route's metres,
// its turn and its shapes, for sightParts' part
function footbridgeOver(T, W, b, q, deck, ground) {
  const kind = FOOTBRIDGES[b.kind], F = FOOTBRIDGE, w = b.w, a = q[0], e = q[q.length - 1], L = Math.hypot(e.x - a.x, e.z - a.z), ux = (e.x - a.x) / L, uz = (e.z - a.z) / L;
  const steel = b.c ? new THREE.Color(b.c).getHex() : kind.c, { deep } = kind;
  // its own metres: x along it from its first end, z to the right of that, y over its deck; the land under a place there
  const low = (x, z = 0) => ground(a.x + ux * x - uz * z, a.z + uz * x + ux * z) - deck;
  const bowed = b.kind === 'bow' || b.kind === 'hanging', lift = x => bowed ? kind.rise * 4 * (x / L) * (1 - x / L) : 0;
  const rib = x => kind.rise * L * 4 * (x / L) * (1 - x / L);
  return [{ x: a.x, y: deck, z: a.z }, Math.atan2(-uz, ux), (k, root) => {
    const post = (x, z, thick, wide, top, c = F.concrete) => k.box(thick, top - low(x, z) + root, wide, c, x, low(x, z) - root, z);
    const n = Math.max(4, Math.round(L / F.piece)), X = i => L * i / n, zigzag = b.kind === 'truss' || b.kind === 'cable';
    // the deck, its rails, and under its edges a girder or a truss' lower chord: straight from end to end but on a bow
    (bowed ? Array.from({ length: n }, (_, i) => [X(i), X(i + 1)]) : [[0, L]]).forEach(([x0, x1]) => {
      const along = (y, z, wide, thick, c) => k.bar([x0, lift(x0) + y, z], [x1, lift(x1) + y, z], wide, thick, c);
      along(-.15, 0, w, .3, kind.floor);
      [-1, 1].forEach(s => {
        const z = s * (w / 2 - .06); [F.rail, F.rail / 2].forEach(h => along(h, z, .07, .07, kind.rails || steel));
        if (zigzag) along(.1 - deep, z, .18, .18, steel); else along(-deep / 2, z, .22, deep - .1, steel);
      });
    });
    for (let i = 0; i < n; i++) {
      const x0 = X(i), x1 = X(i + 1), mid = (x0 + x1) / 2;
      [-1, 1].forEach(s => {
        const z = s * (w / 2 - .06); k.box(.08, F.rail, .08, kind.rails || steel, x0, lift(x0), z);
        if (zigzag) { k.bar([x0, -.25, z], [mid, .1 - deep, z], .11, .11, steel); k.bar([mid, .1 - deep, z], [x1, -.25, z], .11, .11, steel); }
        if (b.kind === 'arch') {
          const out = s * (w / 2 + .3), r0 = rib(x0), r1 = rib(x1);
          k.bar([x0, r0, out], [x1, r1, out], .45, .65, steel); if (r0 > 1.2) k.box(.09, r0, .09, steel, x0, 0, out);
        }
      });
      if (b.kind === 'arch' && rib(x0) > 3.4 && i % 2 === 0) k.bar([x0, rib(x0), -w / 2 - .3], [x0, rib(x0), w / 2 + .3], .2, .2, steel);
      if (b.kind === 'cable') { // its hoops, a globe lamp by every other
        const hoop = [[-.5, 0], [-.5, 1.5], [-.38, 2.3], [-.15, 2.75], [.15, 2.75], [.38, 2.3], [.5, 1.5], [.5, 0]];
        hoop.slice(1).forEach(([z, y], j) => k.bar([mid, hoop[j][1], hoop[j][0] * w], [mid, y, z * w], .06, .06, steel));
        if (i % 2) k.ball(.2, F.lamp, x0, F.rail + .2, w / 2 - .06, 1, 1, 1, 6);
      }
    }
    if (kind.ribs) for (let x = F.rib / 2; x < L; x += F.rib) [-1, 1].forEach(s => k.box(.3, deep - .2, .06, kind.ribs, x, lift(x) - deep + .1, s * (w / 2 + .06)));
    // what carries it: a pier at each end -- a bow's a block on two legs that part as they rise --, and under a truss one either side of the road, of both halves of a dual one, and
    // on its median
    [0, L].forEach(x => {
      if (b.kind === 'arch') { post(x, 0, 1.5, w + 1.5, -.3); [-1, 1].forEach(s => k.box(1.1, 2, .6, F.concrete, x, -.3, s * (w / 2 + .35))); }
      else if (b.kind === 'bow') { k.box(2.6, F.head, w, kind.leg, x, -deep - F.head + .3, 0); [-1, 1].forEach(d => k.bar([x + d * .35, low(x) - root, 0], [x + d, -deep - F.head + .4, 0], w * .55, .7, kind.leg)); }
      else post(x, 0, 1, w * .75, -deep + .05, kind.leg);
    });
    if (b.kind === 'truss') {
      let was = null;
      q.forEach((p, i) => {
        const at = routeNearest(T, p.x, p.z), x = Math.hypot(p.x - a.x, p.z - a.z), past = pastRoad(T, p.x, p.z, at), by = ((past > 1.2 && past < 3.4) || inMedian(T, p.x, p.z, at)) && x > 4 && x < L - 4;
        if (by && (was == null || x - was > 5)) { was = x; post(x, 0, .8, w * .5, -deep - .5); k.box(1, .55, w * .9, F.concrete, x, -deep - .5, 0); }
      });
    }
    if (b.kind === 'cable') { // the mast: a trunk by the road, two arms either side of the walkway, cables from their tips
      const x = L * b.mast; post(x, 0, 1, 1, -deep - .4);
      [-1, 1].forEach(s => {
        const z = s * (w / 2 + .35), tips = [-1, 1].map(d => [x + d * F.open, F.mast, z]);
        tips.forEach((tip, i) => {
          k.bar([x, -deep - 1.4, s * .3], [x, -deep, z], .4, .4, steel); k.bar([x, -deep, z], tip, .34, .34, steel);
          [.3, .52, .74].forEach(f => k.bar(tip, i ? [x + (L - x) * f, .1, z] : [x - x * f, .1, z], .08, .08, steel));
        });
        [0, .8].forEach(d => k.bar([tips[0][0] + d * .4, F.mast - d, z], [tips[1][0] - d * .4, F.mast - d, z], .16, .16, steel));
      });
      [-1, 1].forEach(d => k.bar([x + d * F.open, F.mast, -w / 2 - .35], [x + d * F.open, F.mast, w / 2 + .35], .16, .16, steel));
    }
    if (b.kind === 'hanging') { // its cables, from the masts' tops down nearly to the rails and on to the land behind; its rods
      const sag = x => F.rail + .4 + (F.mast - F.rail - .4) * (2 * x / L - 1) ** 2;
      [-1, 1].forEach(s => {
        const z = s * (w / 2 + .3), line = (p, q, thick) => k.bar([...p, z], [...q, z], thick, thick, steel);
        for (let i = 0; i < n; i++) { line([X(i), sag(X(i))], [X(i + 1), sag(X(i + 1))], .1); if (i) line([X(i), lift(X(i))], [X(i), sag(X(i))], .05); }
        [[0, -1], [L, 1]].forEach(([x, away]) => { // a mast's leg here: two uprights, a lattice between them
          const y0 = low(x, z) - root, back = x + away * F.stay, to = d => x + d * F.leg;
          line([x, F.mast], [back, low(back, z)], .1); [-1, 1].forEach(d => k.box(.12, F.mast - y0, .12, steel, to(d), y0, z));
          for (let y = low(x, z), d = 1; y < F.mast - 1.2; y += 1.2, d = -d) line([to(d), y], [to(-d), y + 1.2], .07);
        });
      });
      [0, L].forEach(x => [F.mast, F.mast - .9].forEach(y => k.bar([x, y, -w / 2 - .3], [x, y, w / 2 + .3], .12, .12, steel)));
    }
    // the stairs, down to the land from a landing at each end
    [[0, -1], [L, 1]].forEach(([x, away], end) => (b.stairs ? b.stairs[end] : [null]).forEach(bearing => {
      const g = bearing == null ? null : bearing * Math.PI / 180, dx = g == null ? away : Math.sin(g) * ux - Math.cos(g) * uz, dz = g == null ? 0 : -Math.sin(g) * uz - Math.cos(g) * ux;
      const from = [x + away * (w / 2 + .2), 0], start = [from[0] + dx * F.stair / 2, from[1] + dz * F.stair / 2];
      k.box(F.stair + .4, .3, w + .3, F.concrete, from[0], -.3, from[1]);
      let run = 1; while (run < 40 && -run * F.slope > low(start[0] + dx * run, start[1] + dz * run)) run += .5;
      const P = r => [start[0] + dx * r, -r * F.slope, start[1] + dz * r], side = (p, o, up) => [p[0] - dz * o, p[1] + up, p[2] + dx * o], foot = P(run);
      k.bar([P(0)[0], -.15, P(0)[2]], [foot[0], foot[1] - .15, foot[2]], F.stair, .3, F.concrete);
      [-1, 1].forEach(s => k.bar(side(P(0), s * F.stair / 2, 1), side(foot, s * F.stair / 2, 1), .07, .07, kind.rails || steel));
      if (run > 7) { const [px, py, pz] = P(run / 2); post(px, pz, .5, .5, py - .3); }
      if (!b.cover) return;
      const arc = [[-1.15, 0], [-1.15, F.vault - .7], [-.6, F.vault], [.6, F.vault], [1.15, F.vault - .7], [1.15, 0]], hoops = Math.max(2, Math.round(run / 2.4)), roof = new THREE.Color(b.cover).getHex();
      for (let i = 0; i <= hoops; i++) {
        const p = P(run * i / hoops); arc.slice(1).forEach(([o, y], j) => k.bar(side(p, arc[j][0], arc[j][1]), side(p, o, y), .07, .07, steel));
        if (i) { const was = P(run * (i - 1) / hoops); [[0, F.vault, 1.25, .06], [-.88, F.vault - .17, .55, .38], [.88, F.vault - .17, .55, .38]].forEach(([o, y, wide, d]) => k.bar(side(was, o, y), side(p, o, y), wide, d, roof)); }
      }
    }));
  }];
}
// a route's own (route.over) of these kinds, as js/surroundings.js addOverpasses draws the plain ones
function addFootbridges(G, T, W, decks, ground) {
  const H = new THREE.Group(), { part } = sightParts(H, { x: 0, z: 0 }, T, ground); G.add(H);
  decks.forEach(({ b, q, deck }) => part('footbridge', ...footbridgeOver(T, W, b, q, deck, ground)));
}
addObject('footbridge', (G, lm, T, { land }) => {
  const { part } = sightParts(G, lm, T, land), b = { ...lm, foot: true }, over = overDecks(T, T.route.width, [b])[0], q = over ? over.q : along(lm.pts.map(p => xzOf(T, p)), 2);
  const [p, turn, build] = footbridgeOver(T, T.route.width, b, q, over ? over.deck : Math.max(...q.map(p => land(p.x, p.z))) + FOOTBRIDGE.clear + FOOTBRIDGES[lm.kind].deep, land);
  part('footbridge', { ...p, x: p.x - lm.x, z: p.z - lm.z }, turn, build);
});
