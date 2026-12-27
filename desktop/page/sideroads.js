// The roads beside the route on medium and high (issue #618; the maintainer, 2026-12-13: the roads that meet the route
// and run beside it looked poor, and hung in the air in places). The web lays each as a flat grey band on the land,
// raised over the land's folds, tilted as the land is: across a slope its lower edge stands metres over the land with
// nothing under it. Here each keeps its band where the web laid it and gets what a road has: asphalt's grain, edge
// lines and a centre line where it is wide enough for them, a gravel verge, and a bank from its edge down to the land.
// The page keeps where each band's points are (js/surroundings.js addRoads: userData.strips); the land as drawn under
// a point is read off the land's own grid (desktop/page/rocks.js). On low the roads are the web's.
import { drawnLand, landGrid } from './rocks.js';

const TILE_M = 3; // the asphalt photo's side on the road, metres -- as the route's own (desktop/page/surfaces.js)
export const VERGE_M = 0.45, VERGE_DROP_M = 0.04, BANK_SLOPE = 1.6, BANK_MIN_M = 0.3, BANK_MAX_M = 14, BANK_UNDER_M = 0.25;
// markings by the road's width, metres: none on a lane, edge lines from EDGES_FROM_M, a centre line from CENTRE_FROM_M
export const EDGES_FROM_M = 5.5, CENTRE_FROM_M = 6.5;
const ASPHALT = 0x5c5e61, RUT_M = 0.75; // a rut's middle from an unpaved road's own

// A bank from a road's edge down to the land: the verge's outer point, level with the edge but for a hand's breadth,
// then the bank's foot -- as far out as the verge stands over the land there times BANK_SLOPE, found in a few steps
// since the land falls or rises on the way out -- a little under the land, so no line shows where they meet.
// edge is { x, y, z }, out the unit way [x, z] from the road's middle, ground (x, z) => the land's height. No bank, both
// at the edge itself, where it would lie over a cutting (hole (x, z) => whether the land is left out there): down
// Central loop's tunnel ramps one stood out through the wall as a ledge (audit, 2026-12-24).
export function bankOf(edge, out, ground, hole = () => false) {
  const verge = { x: edge.x + out[0] * VERGE_M, y: edge.y - VERGE_DROP_M, z: edge.z + out[1] * VERGE_M };
  let run = BANK_MIN_M;
  for (let step = 0; step < 4; step++) {
    const over = verge.y - ground(verge.x + out[0] * run, verge.z + out[1] * run);
    run = Math.min(BANK_MAX_M, Math.max(BANK_MIN_M, over * BANK_SLOPE));
  }
  const fx = verge.x + out[0] * run, fz = verge.z + out[1] * run;
  if (hole(verge.x, verge.z) || hole(fx, fz)) return { verge: edge, foot: edge };
  return { verge, foot: { x: fx, y: Math.min(verge.y, ground(fx, fz) - BANK_UNDER_M), z: fz } };
}

// A strip's two ends closed, from edge to edge down to the land: a road stopping over the land was a tube to look into,
// black inside (audit, 2026-12-24). The strip's points P (their colours C) go by sections of eight -- the edge, the verge
// twice, the foot, on one side and then on the other --, first and last the first points of its end sections. The ends
// stand on points of their own, added to P and C: shared, they would be lit as the banks are. Gives their triangles.
export function endsOf(P, C, first, last) {
  const I = [];
  for (const [a, turn] of [[first, false], [last, true]]) {
    const b = P.length / 3, cap = [0, 1, 4, 0, 4, 3, 1, 2, 5, 1, 5, 4].map(k => b + k);
    for (const k of [0, 2, 3, 4, 6, 7]) for (const v of [P, C]) v.push(...v.slice(3 * (a + k), 3 * (a + k) + 3));
    I.push(...(turn ? cap.reverse() : cap));
  }
  return I;
}

export function startSideRoads() {
  const THREE = window.THREE;
  if (quality() === 'low') return { count: () => 0 };
  let loaded = false, built = null, banks = null, drawn = 0;
  const normals = new THREE.TextureLoader().load(new URL('./textures/asphalt_nor.jpg', import.meta.url).href, () => { loaded = true; });
  normals.wrapS = normals.wrapT = THREE.RepeatWrapping; normals.colorSpace = THREE.NoColorSpace; normals.anisotropy = 8;
  // the road: the web's grey a little worn, the asphalt's grain, its lines painted by where a point is across and
  // along it -- no lines over a road's first and last metres, where it runs into another
  // -- an unpaved one of its own colour, its width told below nought: no lines, two ruts worn along it; an old asphalt of
  // its own colour ("a"): its lines worn off, told as all end
  const asphalt = new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide, normalMap: normals });
  asphalt.normalScale.set(0.7, 0.7);
  asphalt.customProgramCacheKey = () => 'side-road';
  asphalt.onBeforeCompile = shader => {
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nattribute vec3 lane;\nvarying vec3 vLane;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\n\tvLane = lane;');
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vLane;')
      // vLane: metres from the road's middle, its width there (an unpaved one's below nought), metres to its nearer end.
      // Over the points' own colours: painted before them, a white line came out as grey as the asphalt
      .replace('#include <color_fragment>', [
        '#include <color_fragment>',
        '\tfloat sideLine = step(' + EDGES_FROM_M.toFixed(1) + ', vLane.y) * (1.0 - smoothstep(0.05, 0.085, abs(abs(vLane.x) - (vLane.y * 0.5 - 0.3))));',
        '\tfloat midLine = step(' + CENTRE_FROM_M.toFixed(1) + ', vLane.y) * (1.0 - smoothstep(0.05, 0.085, abs(vLane.x))) * step(0.5, fract(vNormalMapUv.y * ' + (TILE_M / 9).toFixed(4) + '));',
        '\tdiffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.84, 0.84, 0.82), max(sideLine, midLine) * smoothstep(8.0, 14.0, vLane.z) * 0.85);',
        // worn lighter along its middle, darker at its edges: not one flat tone from kerb to kerb
        '\tdiffuseColor.rgb *= vLane.y < 0.0 ? 0.86 + 0.18 * (1.0 - smoothstep(0.2, 0.5, abs(abs(vLane.x) - ' + RUT_M.toFixed(2) + '))) : 0.94 + 0.1 * (1.0 - smoothstep(0.0, 1.0, abs(vLane.x) / max(vLane.y * 0.5, 0.5)));',
      ].join('\n'));
  };
  // on a land in its route's own colours a bank has the ground's grain (soil.js) as the land beside it: a flat tone stood
  // out by the way to the Cosmostation (review, 2026-12-27)
  const [earth, grained] = [0, 1].map(() => litFromAbove(new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide }))); // js/world.js
  window.appSoil.ground(grained);
  const GRAVEL = [0.56, 0.54, 0.49], EARTH = [0.36, 0.32, 0.25];
  const EARTHY = 0.5; // a bank's top is half bare earth, half the land's own colour, which its foot is

  function dress(roads, ground, toneAt, walled) {
    const g = roads.geometry, p = g.attributes.position, uv = new Float32Array(p.count * 2), lane = new Float32Array(p.count * 3);
    const P = [], C = [], I = [], ends = [];
    for (const strip of roads.userData.strips) {
      let along = 0;
      const total = (() => { let sum = 0; for (let i = 1; i < strip.n; i++) sum += mid(p, strip.at + 2 * i).distanceTo(mid(p, strip.at + 2 * i - 2)); return sum; })();
      let before = null;
      const first = P.length / 3;
      for (let i = 0; i < strip.n; i++) {
        const l = strip.at + 2 * i, r = l + 1, m = mid(p, l);
        if (before) along += m.distanceTo(before);
        before = m;
        const wide = Math.hypot(p.getX(r) - p.getX(l), p.getZ(r) - p.getZ(l)), ends = strip.a ? 0 : Math.min(along, total - along);
        uv.set([0, along / TILE_M], 2 * l); uv.set([wide / TILE_M, along / TILE_M], 2 * r);
        const told = strip.c ? -wide : wide;
        lane.set([-wide / 2, told, ends], 3 * l); lane.set([wide / 2, told, ends], 3 * r);
        // its banks, either side: none on a town's ramp up to a bridge, which stands between walls, nor where the
        // edge lies on the route's own road
        for (const [e, o] of [[l, r], [r, l]]) {
          const edge = { x: p.getX(e), y: p.getY(e), z: p.getZ(e) }, out = [(edge.x - p.getX(o)) / (wide || 1), (edge.z - p.getZ(o)) / (wide || 1)];
          const own = routeNearest(world.T, edge.x, edge.z), plain = (walled && strip.ramp) || own.d < wideHalf(world.T, own.s) + 0.3;
          const { verge, foot } = plain ? { verge: edge, foot: edge } : bankOf(edge, out, ground, (x, z) => overHole(world.T, x, z));
          // the verge gravel; the bank earth under it, turning into the land's own colour by its foot
          const tone = toneAt(foot.x, foot.z) || EARTH, top = tone.map((v, k) => v * (1 - EARTHY) + EARTH[k] * EARTHY);
          const at = P.length / 3;
          P.push(edge.x, edge.y - 0.01, edge.z, verge.x, verge.y, verge.z, verge.x, verge.y, verge.z, foot.x, foot.y, foot.z);
          C.push(...GRAVEL, ...GRAVEL, ...top, ...tone);
          if (i) { const was = at - 8; I.push(was, at, was + 1, at, at + 1, was + 1, was + 2, at + 2, was + 3, at + 2, at + 3, was + 3); }
        }
      }
      ends.push(...endsOf(P, C, first, P.length / 3 - 8));
    }
    g.setAttribute('uv', new THREE.BufferAttribute(uv, 2)); g.setAttribute('lane', new THREE.BufferAttribute(lane, 3));
    g.setAttribute('color', new THREE.Float32BufferAttribute(roadColours(roads.userData.strips, ASPHALT), 3)); // js/surroundings.js
    roads.material.dispose(); roads.material = asphalt;
    const shape = new THREE.BufferGeometry();
    shape.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); shape.setAttribute('color', new THREE.Float32BufferAttribute(C, 3));
    faceUp(P, I); shape.setIndex([...I, ...ends]); shape.computeVertexNormals(); // js/world.js
    banks = new THREE.Mesh(shape, world.T.route.land ? grained : earth); banks.name = 'roadBanks'; banks.receiveShadow = true;
    roads.parent.add(banks);
    drawn = roads.userData.strips.length;
  }
  const point = new THREE.Vector3(), other = new THREE.Vector3();
  // the middle of a band's pair of points, a new vector
  function mid(p, left) { return point.fromBufferAttribute(p, left).add(other.fromBufferAttribute(p, left + 1)).multiplyScalar(0.5).clone(); }

  appHooks.frame.push(() => {
    if (built === world || !loaded) return;
    built = world; banks = null; drawn = 0; // a world's own: the page frees them with the rest of its scenery
    if (!world || !world.T || !scenery) return;
    const land = scenery.getObjectByName('land'), ground = land && drawnLand(land), grid = land && landGrid(land), tones = land && land.geometry.attributes.color;
    if (!ground) return;
    // the land's own colour at a point, between its grid's corners as the land itself is painted
    const toneAt = (x, z) => {
      if (!grid || !tones) return null;
      const fx = (x - grid.x0) / (grid.x1 - grid.x0) * grid.nx, fz = (z - grid.z0) / (grid.z1 - grid.z0) * grid.nz;
      if (!(fx >= 0 && fz >= 0 && fx <= grid.nx && fz <= grid.nz)) return null;
      const i = Math.min(grid.nx - 1, Math.floor(fx)), j = Math.min(grid.nz - 1, Math.floor(fz)), u = fx - i, v = fz - j, w = grid.nx + 1;
      const at = (n, k) => tones.array[3 * n + k];
      return [0, 1, 2].map(k => (at(i + w * j, k) * (1 - u) + at(i + 1 + w * j, k) * u) * (1 - v) + (at(i + w * (j + 1), k) * (1 - u) + at(i + 1 + w * (j + 1), k) * u) * v);
    };
    const found = []; scenery.traverse(o => { if (o.isMesh && o.name === 'roads' && o.userData.strips && !o.geometry.attributes.lane) found.push(o); });
    // out of town a road up to a bridge climbs on an earth bank, as any road over the land here: the web's concrete
    // walls with their parapets, right for a city's flyover, stood metres tall beside a track in a mountain meadow
    const walled = !['gorge', 'steppe'].includes(world.T.route.scenery);
    if (!walled) scenery.traverse(o => { if (o.isMesh && o.name === 'ramps') o.visible = false; });
    found.forEach(o => dress(o, ground, toneAt, walled));
  });
  return { count: () => drawn };
}
