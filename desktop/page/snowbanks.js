// Snow banks on high (issue #618, T045): where a route's road climbs over the web's snow line (js/world.js SNOW_FROM_M),
// ploughed walls of snow stand on its roadsides and the road itself is dry, as the maintainer's photos of the
// Cosmostation's top show them. None where the land drops away beside the road (the web's rails stand there,
// RAIL_DROP_M) nor along a rail the route's "edges" tell, which one buried, across a road meeting it or round a turning
// circle, and one bank for a road ridden twice. Their heights
// along the road are a guess: the photos show walls of about half a metre to two.
import { drawnGround } from './rocks.js';

export const BANK_STEP_M = 2, BANK_TAPER = 4, BANK_LOW_M = .5, BANK_HIGH_M = 1.9, BANK_OUT_M = 3.2, PASS_CHECK_M = 10, PASS_SLACK_M = 30;
// a run of banks whose crest stays under a hand's height is no bank but a sheet of white lying on the shoulder: none
// (the maintainer, 2026-12-19: banks hung off the shoulder; the flat ones lay on it as white rectangles)
export const BANK_SEEN_M = .3;
// a grey line of the road's dirt at its foot, then white; the sky's blue in its shade (the material's emissive)
const DIRTY = 0xc9c6bf, SNOW = 0xf4f6f8, SHADE = 0xe8eef4, SKY_FILL = 0x46505e;

export function startSnowBanks() {
  if (quality() !== 'high') return;
  let built = null;
  appHooks.frame.push(() => {
    if (built === world) return;
    built = world;
    if (!world || !scenery) return;
    const banks = banksOf(world.T);
    if (banks) scenery.add(banks);
  });
}

// how high a bank stands at s on a side, before the snow line's share: a smooth wave, the same for every rider
const bankHeight = (s, side) => {
  const wave = .6 * Math.sin(s / 23 + side * 1.7) + .4 * Math.sin(s / 7.3 + side * .4);
  return BANK_LOW_M + (BANK_HIGH_M - BANK_LOW_M) * (.5 + .5 * wave);
};

// how high a bank stands for its place in its run, 0 to 1: its ends taper to nothing over BANK_TAPER spots
export const taperAt = (fromFirst, toLast) => Math.min(1, fromFirst / BANK_TAPER, toLast / BANK_TAPER);

// The runs of spots banks stand on, each [first, last]: a spot alone is none, nor a run whose crest -- its spots'
// heights as they taper -- stays under BANK_SEEN_M. spots: { h } where a bank may stand, null where none may.
export function bankRuns(spots) {
  const runs = [];
  for (let i = 0; i < spots.length; i++) {
    if (!spots[i]) continue;
    let j = i; while (j + 1 < spots.length && spots[j + 1]) j++;
    let crest = 0; for (let k = i; k <= j; k++) crest = Math.max(crest, spots[k].h * taperAt(k - i, j - k));
    if (j > i && crest >= BANK_SEEN_M) runs.push([i, j]);
    i = j;
  }
  return runs;
}

// A bank's profile across its roadside, [metres from the road's middle, height], from its foot by the road out: the
// ploughed face, its crest, its back, and its outer foot under the ground drawn there (land, the ground under it) --
// past a shoulder an embankment's fill falls away, and a foot kept at the road's height hung a white slab over it (the
// maintainer, 2026-12-19) --; the others no lower than the road's foot, where a run's ends taper to nothing.
// half: the road's half width, y: the road's height, h: the bank's, face: where its face stands.
export function bankProfile(half, y, h, face, land) {
  const profile = [[half + .15, y - .25], [face, y + h * .92], [face + .55, y + h], [half + 2, y + h * .8], [half + BANK_OUT_M, Math.min(land - .4, y + h * .8)]];
  return profile.map(([d, at], n) => [d, n === profile.length - 1 ? at : Math.max(at, y - .25)]);
}

// A run of banks as a body closed all round: the profiles' strip, its floor from the land behind back to the road's
// foot, and a cap at either end -- a strip alone was hollow, seen under from a turn below or from far off past a bend
// (the maintainer, 2026-12-18). rings: the run's profiles, each the same number of points [x, y, z], first at the
// road's foot. Gives the points, the triangles over them and, for each point, the profile point it is (its colour);
// the floor and the caps have points of their own, their light their own.
export function closedRun(rings) {
  const P = [], I = [], from = [], m = rings[0].length;
  const put = (p, n) => { P.push(p[0], p[1], p[2]); from.push(n); return P.length / 3 - 1; };
  const strip = rings.map(r => r.map((p, n) => put(p, n)));
  for (let k = 1; k < rings.length; k++) for (let n = 0; n < m - 1; n++) {
    const a = strip[k - 1][n], c = strip[k][n];
    I.push(a, c, a + 1, a + 1, c, c + 1);
  }
  const floor = rings.map(r => [put(r[m - 1], m - 1), put(r[0], 0)]);
  for (let k = 1; k < rings.length; k++) { const [a, b] = floor[k - 1], [c, d] = floor[k]; I.push(a, c, b, b, c, d); }
  [[rings[0], true], [rings[rings.length - 1], false]].forEach(([r, first]) => {
    const cap = r.map((p, n) => put(p, n));
    for (let n = 1; n < m - 1; n++) I.push(...(first ? [cap[0], cap[n + 1], cap[n]] : [cap[0], cap[n], cap[n + 1]]));
  });
  return { P, I, from };
}

// A world's snow banks as one mesh, or null where none stands. given: the ground as drawn, (x, z) => its height -- made
// from the world's land and fills when not given (a test gives its own).
export function banksOf(T, given = null) {
  const THREE = window.THREE, route = T.route, W = route.width;
  // the ground as drawn, made once a bank stands: a world with none -- a kids' map, a road under the snow line -- makes
  // no index over its fills (review)
  let drawn = given;
  const ground = (x, z) => (drawn || (drawn = drawnGround(T)))(x, z);
  const meets = roadsNear(T, route.roads), circles = turningCircles(T, route), o = {};
  const P = [], C = [], I = [], colour = new THREE.Color(), cols = [DIRTY, SNOW, SNOW, SNOW, SHADE];
  // whether s is the road's first pass where it stands: a road ridden out and back gets its banks once
  let passAt = -Infinity, first = true;
  const firstPass = s => {
    if (s - passAt >= PASS_CHECK_M) { passAt = s; first = Math.abs(T.D[firstPassAt(T, o.x, o.z)] - s) < PASS_SLACK_M; }
    return first;
  };
  const rails = (route.edges || []).filter(e => e.k === 'rail' && e.side).map(e => [e.side, routeAt(T, e.from), routeAt(T, e.to)]);
  const free = (x, z) => !meets(x, z, 2) && !circles.some(c => Math.hypot(x - c.x, z - c.z) < c.r + 4);
  for (const side of [-1, 1]) {
    // where a bank stands on this side, then each run of them built with its ends tapering to nothing
    const spots = [];
    for (let s = 0; s < T.L; s += BANK_STEP_M) {
      sampleAt(T, s, o);
      const snowy = clamp((o.y - SNOW_FROM_M) / (SNOW_WHOLE_M - SNOW_FROM_M), 0, 1), h = bankHeight(s, side) * snowy;
      const at = d => ({ x: o.x + o.rx * d * side, z: o.z + o.rz * d * side });
      const look = at(W / 2 + RAIL_LOOK_M), edge = at(W / 2 + .35), out = at(W / 2 + BANK_OUT_M);
      const stands = h > .15 && terrainH(T, look.x, look.z) >= o.y - RAIL_DROP_M && free(edge.x, edge.z) && free(out.x, out.z) && firstPass(s)
        && !rails.some(([on, from, to]) => on === side && s >= from && s <= to);
      // the ground as drawn under its outer foot: an embankment's fill past the shoulder, a cutting's slope
      spots.push(stands ? { s, h, y: o.y, x: o.x, z: o.z, rx: o.rx * side, rz: o.rz * side, land: ground(out.x, out.z) } : null);
    }
    for (const [i, j] of bankRuns(spots)) {
      const rings = [];
      for (let k = i; k <= j; k++) {
        const b = spots[k], h = b.h * taperAt(k - i, j - k);
        // the ploughed face a little uneven, as a blade leaves it
        const face = W / 2 + .35 + .12 * Math.sin(b.s / 3.1 + side), at = d => [b.x + b.rx * d, b.z + b.rz * d];
        rings.push(bankProfile(W / 2, b.y, h, face, b.land).map(([d, y]) => { const [x, z] = at(d); return [x, y, z]; }));
      }
      const run = closedRun(rings), base = P.length / 3;
      P.push(...run.P); run.I.forEach(n => I.push(base + n));
      run.from.forEach(n => { colour.setHex(cols[n]); C.push(colour.r, colour.g, colour.b); });
    }
  }
  if (!I.length) return null;
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3)); g.setIndex(I); g.computeVertexNormals();
  const mesh = new THREE.Mesh(g, new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide, emissive: SKY_FILL }));
  mesh.name = 'snowBanks'; mesh.receiveShadow = true; mesh.castShadow = true;
  return mesh;
}
