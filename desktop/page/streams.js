// A river on high (issue #618; the maintainer, 2026-12-13: the rivers read as pieces of something shiny, a kids' map's
// chocolate river as a band with square corners). Where the web lays a flat band of one colour, the app draws the river
// itself: its water running down its bed -- streaks of foam moving with it, more where it falls steeply, shallow and
// pale by its banks, its edge wandering in and out --, a bank of pebbles either side of it reaching under the water,
// and stones on the banks and in the stream. It lies on the land as the land is drawn, point by point, so no hill cuts
// it into pieces. A kids' map's river of chocolate runs the same way, slow and thick, cream on it, its corners rounded
// inside the band the web gives it, its banks of biscuit crumbs with lumps of chocolate. A river as wide as a sea
// (a kids' island's) stays the web's band, drawn as water (water.js). Below high every river is the web's.
import { FAR_SUN_UNIFORMS, FIELD_GLSL } from './farsun.js';
import { cellRandom } from './grass.js';
import { drawnLand, stoneShape, topOf } from './rocks.js';

const STEP_M = 2, WATER_UP_M = 0.09, BANK_UP_M = 0.04;
// across a river, from one edge to the other: where its points stand, the middle 0
const ACROSS = [-1, -0.6, -0.2, 0.2, 0.6, 1];
// what a river is made of: its colours deep and by the banks, its foam's, how fast it runs (m/s), how much of the sky
// it takes, how much foam it carries, how fine its streaks are (a thick river's are broad), how far its bank reaches
// beyond it (m), its bank's colours and its lumps'
export const LOOKS = {
  stream: { deep: 0x2c5660, shallow: 0x86a9a6, foam: 0xf4f8f8, speed: 1.7, gloss: 0.75, foamy: 0.6, grain: 1, bank: 1.3, ground: ['#8f8c85', '#a7a39a', '#77736c', '#bcb7ad', '#6a665f'], lumps: [0x9a968e, 0x857f76, 0xaaa59b, 0x8d8679] },
  chocolate: { deep: 0x5c3317, shallow: 0x8a5a2f, foam: 0xf6e8cf, speed: 0.45, gloss: 0.55, foamy: 0.7, grain: 0.42, bank: 0.9, ground: ['#c79a5c', '#b88648', '#d8b077', '#a8763c', '#e3c491'], lumps: [0x3a1f0e, 0x55301a, 0xf4e6cf, 0x6b3d1e] },
};
// A stream less than FULL_BANK_M wide has less of a bank and smaller stones, as much less as it is narrower: with a
// river's, a brook of half a metre lay in a strip of pebbles four metres wide and read as half a river (issue #807)
const FULL_BANK_M = 2.5;
export const bankShare = half => Math.min(1, 2 * half / FULL_BANK_M);
// a kids' river wider than this is a sea: left as the web lays it
export const SEA_FROM_M = 30;
// which look a kids' river has by its colour: brown is chocolate, anything else water
export const lookOf = hex => { const r = (hex >> 16) & 255, b = hex & 255; return r > b * 1.3 ? 'chocolate' : 'stream'; };

// a line's points every `step` metres along it, its ends kept: [[a, b], ...]
export function resample(line, step) {
  const out = [line[0]];
  let left = step;
  for (let i = 1; i < line.length; i++) {
    let [ax, ay] = line[i - 1];
    const [bx, by] = line[i];
    let d = Math.hypot(bx - ax, by - ay);
    while (d >= left) {
      const t = left / d; ax += (bx - ax) * t; ay += (by - ay) * t; out.push([ax, ay]);
      d -= left; left = step;
    }
    left -= d;
  }
  const last = line[line.length - 1], end = out[out.length - 1];
  if (Math.hypot(last[0] - end[0], last[1] - end[1]) > step * 0.25) out.push(last);
  return out;
}
// a line with each corner rounded: left `r` before the corner, come back to `r` after it, bending between
export function rounded(line, r, steps = 10) {
  const out = [line[0]];
  for (let i = 1; i + 1 < line.length; i++) {
    const [ax, ay] = line[i - 1], [bx, by] = line[i], [cx, cy] = line[i + 1];
    const la = Math.hypot(ax - bx, ay - by), lc = Math.hypot(cx - bx, cy - by), t = Math.min(r, la / 2, lc / 2);
    if (!(t > 0)) { out.push(line[i]); continue; }
    const p = [bx + (ax - bx) / la * t, by + (ay - by) / la * t], q = [bx + (cx - bx) / lc * t, by + (cy - by) / lc * t];
    for (let k = 0; k <= steps; k++) {
      const u = k / steps, v = 1 - u;
      out.push([v * v * p[0] + 2 * u * v * bx + u * u * q[0], v * v * p[1] + 2 * u * v * by + u * u * q[1]]);
    }
  }
  out.push(line[line.length - 1]);
  return out;
}
// a line's kinks eased: each point the mean of itself and its `reach` neighbours either side, its ends kept
export function eased(line, reach = 2) {
  return line.map((p, i) => {
    if (i === 0 || i === line.length - 1) return p;
    const from = Math.max(0, i - reach), to = Math.min(line.length - 1, i + reach);
    let x = 0, y = 0;
    for (let k = from; k <= to; k++) { x += line[k][0]; y += line[k][1]; }
    return [x / (to - from + 1), y / (to - from + 1)];
  });
}
// The heights of a stream's points in its channel, null on the land: one coming down the road's own bank goes on down it
// to its foot. At its channel's height under the bank it broke off half way (the Cosmostation's bridge at 20.2 km)
export function bedsOf(pts, banks) {
  const beds = pts.map(p => p.bed);
  pts.forEach((p, i) => { if (i && beds[i] != null && beds[i - 1] == null && banks.some(top => (top(p.x, p.z) ?? -Infinity) > beds[i])) beds[i] = null; });
  return beds;
}
// The stones of a river's bed that keep off the road and off the shoulder or path beside it (`beside`, how wide it is
// there): each whole past them, by its own size and a hand more, or under a bridge. A stream comes up to its pipe under the
// road's shoulder (js/surroundings.js): some lay on the asphalt, and one in the middle of a pavement
export const offRoad = (stones, inside, beside, level) => stones.filter(s => inside(s.x, s.z) + beside(s.x, s.z) < -s.size - 0.3 || s.y < level(s.x, s.z) - 1);
// A kids' river's middle in the road's own measure -- [metres along the route, metres right of the road's middle] --
// as the web lays its band (js/fairy.js fairyWater): beside the road from `from` to `to`, or, crossing it `at`, beside
// it, square across under the bridge and on along its other side -- the two corners rounded inside the band
export function kidsLine(river, from, to, at) {
  if (at == null) return [[from, river.off], [to, river.off]];
  return rounded([[from, river.off], [at, river.off], [at, -river.off], [to, -river.off]], river.w / 2);
}

export function startStreams(appSky) {
  const THREE = window.THREE;
  if (quality() !== 'high') return { on: () => false, count: () => 0 };
  const shared = {
    top: sky.material.uniforms.top, hor: sky.material.uniforms.hor, sunDir: { value: new THREE.Vector3() }, sunCol: { value: new THREE.Color(1, 0.95, 0.82) },
    sunUp: { value: 1 }, dayLight: { value: 1 }, time: { value: 0 }, fogCol: { value: scene.fog.color }, fogDensity: { value: scene.fog.density },
  };
  const flowing = new Map(), water = name => {
    if (flowing.has(name)) return flowing.get(name);
    const look = LOOKS[name];
    const m = new THREE.ShaderMaterial({
      uniforms: { ...shared, ...FAR_SUN_UNIFORMS, deep: { value: new THREE.Color(look.deep) }, shallow: { value: new THREE.Color(look.shallow) }, foamCol: { value: new THREE.Color(look.foam) }, speed: { value: look.speed }, gloss: { value: look.gloss }, foamy: { value: look.foamy }, grain: { value: look.grain } },
      transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2,
      // the page draws with a logarithmic depth buffer (js/render.js): without its chunks the land hides the water
      vertexShader: [
        '#include <common>', '#include <logdepthbuf_pars_vertex>', 'attribute float across, along, fall, wide; varying vec3 vWP; varying float vAcross, vAlong, vFall, vWide;',
        'void main(){ vec4 w = modelMatrix * vec4(position, 1.0); vWP = w.xyz; vAcross = across; vAlong = along; vFall = fall; vWide = wide; gl_Position = projectionMatrix * viewMatrix * w;', '#include <logdepthbuf_vertex>', '}',
      ].join('\n'),
      fragmentShader: [
        '#include <logdepthbuf_pars_fragment>', FIELD_GLSL,
        'uniform vec3 top, hor, sunDir, sunCol, fogCol, deep, shallow, foamCol; uniform float sunUp, dayLight, time, fogDensity, speed, gloss, foamy, grain;',
        'varying vec3 vWP; varying float vAcross, vAlong, vFall, vWide;',
        'float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }',
        'float noise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(hash(i), hash(i + vec2(1., 0.)), f.x), mix(hash(i + vec2(0., 1.)), hash(i + vec2(1., 1.)), f.x), f.y); }',
        'float fbm(vec2 p){ return noise(p) * .55 + noise(p * 2.1 + 7.3) * .3 + noise(p * 4.3 + 1.7) * .15; }',
        'void main(){',
        '#include <logdepthbuf_fragment>',
        '  float off = abs(vAcross), side = sign(vAcross);',
        // the water's edge wanders in and out along the river, each bank its own way
        '  float shore = .74 + .24 * noise(vec2(vAlong * .11, side * 5.0 + 3.0)) - .06 * noise(vec2(vAlong * .6, side * 9.0));',
        '  float wet = 1.0 - smoothstep(shore - .1, shore, off);',
        '  if (wet < .01) discard;',
        // it runs down its bed, its middle the fastest: streaks drawn out along it, moving with it
        '  float run = vAlong - time * speed * (1.0 - .45 * off * off);',
        '  float streak = fbm(vec2(vAcross * vWide * .9, run * .32) * grain) * .65 + fbm(vec2(vAcross * vWide * 2.3 + 4.0, run * .9) * grain) * .35;',
        // foam: where it falls, round its banks, in its streaks -- and none on a calm stretch but a line at the edge
        '  float lip = smoothstep(shore - .26, shore - .04, off);',
        '  float foam = smoothstep(.62 - .34 * vFall, .86 - .3 * vFall, streak + lip * .22) * foamy + lip * .25 * foamy * (.5 + .5 * noise(vec2(run * 1.4, side * 3.0)));',
        '  vec3 body = mix(deep, shallow, smoothstep(.25, 1.0, off / shore));',
        '  body *= .78 + .3 * streak;',
        '  float d = length(cameraPosition - vWP);',
        '  vec3 V = normalize(cameraPosition - vWP);',
        // small ripples turn what it reflects: the sky by the angle it is seen at
        '  vec2 g = vec2(noise(vec2(vAcross * vWide * 3.0, run * 2.0)) - .5, noise(vec2(vAcross * vWide * 3.0 + 9.0, run * 2.0)) - .5) * .5 / (1.0 + d / 30.0);',
        '  vec3 n = normalize(vec3(g.x, 1.0, g.y));',
        '  float fres = pow(1.0 - max(dot(n, V), 0.0), 4.0);',
        '  vec3 R = reflect(-V, n);',
        '  vec3 skyCol = mix(hor, top, clamp(R.y * 1.6, 0.0, 1.0));',
        '  vec3 col = mix(body * (.22 + .78 * dayLight), skyCol, (.12 + .6 * fres) * gloss);',
        '  col = mix(col, foamCol * (.2 + .8 * dayLight), clamp(foam, 0.0, 1.0));',
        // in a far ridge's shade no glint of the sun (farsun.js)
        '  float glint = pow(max(dot(R, normalize(sunDir)), 0.0), 160.0) * sunUp * gloss * farSunAt(vWP.xz);',
        '  col += sunCol * glint;',
        '  float f = 1.0 - exp(-fogDensity * fogDensity * d * d);',
        '  col = mix(col, fogCol, clamp(f, 0.0, 1.0));',
        '  gl_FragColor = vec4(col, wet);',
        '}',
      ].join('\n'),
    });
    flowing.set(name, m);
    return m;
  };
  // a bank's ground: stones of its colours packed side by side, the gaps between them dark
  const grounds = new Map(), bank = name => {
    if (grounds.has(name)) return grounds.get(name);
    const look = LOOKS[name], next = rng(name === 'chocolate' ? 97 : 53);
    const map = canvasTex(256, 256, (c, w, h) => {
      c.fillStyle = name === 'chocolate' ? '#a67a44' : '#5e5b55'; c.fillRect(0, 0, w, h);
      for (let i = 0; i < 900; i++) {
        const x = next() * w, y = next() * h, rx = 3 + next() * 9, ry = rx * (0.55 + next() * 0.4), turn = next() * Math.PI;
        c.fillStyle = look.ground[Math.floor(next() * look.ground.length)];
        // drawn round the picture's edges too: it repeats along the river with no seam
        for (const dx of [-w, 0, w]) for (const dy of [-h, 0, h]) { c.beginPath(); c.ellipse(x + dx, y + dy, rx, ry, turn, 0, Math.PI * 2); c.fill(); }
      }
    });
    map.wrapS = map.wrapT = THREE.RepeatWrapping;
    const m = new THREE.MeshLambertMaterial({ map, vertexColors: true, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 });
    grounds.set(name, m);
    return m;
  };
  const lump = stoneShape(THREE, rng(71), 1), lumps = new THREE.MeshLambertMaterial({ flatShading: true });
  let built = null, made = [], count = 0;
  const start = performance.now(), M = new THREE.Matrix4(), P = new THREE.Vector3(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), E = new THREE.Euler(), tint = new THREE.Color();

  // One river along its middle's points [[x, z], ...], `half` metres to each side: its bank, its water and its lumps
  function lay(line, half, name, land, beds = [], keep = stones => stones) {
    const look = LOOKS[name], n = line.length, share = bankShare(half);
    if (n < 2) return;
    const wet = { at: [], across: [], along: [], fall: [], wide: [], index: [] }, dry = { at: [], uv: [], tone: [], index: [] }, lying = [];
    let run = 0, before = null;
    for (let i = 0; i < n; i++) {
      // in a channel of its own (js/world.js channelsOf) at its height there: laid on the land, which is left out over the
      // channel, it filled Granfondo's to the brim, level with Al-Farabi (audit, 2026-12-24)
      const ground = beds[i] != null ? () => beds[i] : land;
      const [x, z] = line[i], a = line[Math.max(0, i - 1)], b = line[Math.min(n - 1, i + 1)], l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
      const rx = -(b[1] - a[1]) / l, rz = (b[0] - a[0]) / l, y0 = ground(x, z);
      if (i) run += Math.hypot(x - line[i - 1][0], z - line[i - 1][1]);
      // how steeply it falls here, 0 to 1: a twelfth is white water
      const drop = before == null ? 0 : Math.max(0, before - y0) / Math.max(0.5, Math.hypot(x - line[i - 1][0], z - line[i - 1][1]));
      before = y0;
      const fall = Math.min(1, drop * 12);
      for (const k of ACROSS) {
        const px = x + rx * k * half, pz = z + rz * k * half;
        wet.at.push(px, ground(px, pz) + WATER_UP_M, pz); wet.across.push(k); wet.along.push(run); wet.fall.push(fall); wet.wide.push(half);
      }
      // the bank: from beyond the water on one side to beyond it on the other, its outer edge wandering and fading
      const out = [0, 1].map(side => half + look.bank * share * (0.55 + 0.9 * cellRandom(Math.round(x * 0.5), Math.round(z * 0.5), 20 + side)));
      [[-out[0], 0], [-half * 0.92, 1], [-half * 0.3, 1], [half * 0.3, 1], [half * 0.92, 1], [out[1], 0]].forEach(([k, seen]) => {
        const px = x + rx * k, pz = z + rz * k;
        dry.at.push(px, ground(px, pz) + BANK_UP_M, pz); dry.uv.push(k / 2.6, run / 2.6); dry.tone.push(1, 1, 1, seen);
      });
      if (i) {
        const across = ACROSS.length, w0 = (i - 1) * across, w1 = i * across;
        for (let k = 0; k + 1 < across; k++) wet.index.push(w0 + k, w0 + k + 1, w1 + k, w0 + k + 1, w1 + k + 1, w1 + k);
        const d0 = (i - 1) * 6, d1 = i * 6;
        for (let k = 0; k < 5; k++) dry.index.push(d0 + k, d0 + k + 1, d1 + k, d0 + k + 1, d1 + k + 1, d1 + k);
      }
      // lumps: on the banks here and there, a few in a wide river's stream; each by its place, the same on every pass
      const cx = Math.round(x), cz = Math.round(z);
      if (cellRandom(cx, cz, 31) < 0.3) {
        const side = cellRandom(cx, cz, 32) < 0.5 ? -1 : 1, k = side * half * (0.82 + 0.5 * cellRandom(cx, cz, 33)), size = (0.14 + 0.5 * cellRandom(cx, cz, 34) ** 2) * share;
        lying.push({ x: x + rx * k, y: ground(x + rx * k, z + rz * k), z: z + rz * k, size, turn: cellRandom(cx, cz, 35) * 6.283, tint: look.lumps[Math.floor(cellRandom(cx, cz, 36) * look.lumps.length)] });
      }
      if (half >= 2.5 && cellRandom(cx, cz, 37) < 0.07) {
        const k = half * (cellRandom(cx, cz, 38) - 0.5) * 1.2, size = 0.35 + 0.5 * cellRandom(cx, cz, 39);
        lying.push({ x: x + rx * k, y: ground(x + rx * k, z + rz * k), z: z + rz * k, size, turn: cellRandom(cx, cz, 40) * 6.283, tint: look.lumps[Math.floor(cellRandom(cx, cz, 41) * look.lumps.length)] });
      }
    }
    const shape = (at, index) => { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(at, 3)); g.setIndex(index); return g; };
    const bankG = shape(dry.at, dry.index);
    bankG.setAttribute('uv', new THREE.Float32BufferAttribute(dry.uv, 2)); bankG.setAttribute('color', new THREE.Float32BufferAttribute(dry.tone, 4)); bankG.computeVertexNormals();
    const banks = new THREE.Mesh(bankG, bank(name)); banks.name = 'riverBank'; banks.renderOrder = 1; banks.receiveShadow = true;
    const flowG = shape(wet.at, wet.index);
    for (const key of ['across', 'along', 'fall', 'wide']) flowG.setAttribute(key, new THREE.Float32BufferAttribute(wet[key], 1));
    const flow = new THREE.Mesh(flowG, water(name)); flow.name = 'riverFlow'; flow.renderOrder = 2;
    scenery.add(banks, flow); made.push(banks, flow); count++;
    const stones = keep(lying);
    if (!stones.length) return;
    const rocks = new THREE.InstancedMesh(lump, lumps, stones.length);
    rocks.name = 'riverStones'; rocks.castShadow = true; rocks.receiveShadow = true;
    stones.forEach((s, i) => {
      rocks.setMatrixAt(i, M.compose(P.set(s.x, s.y + s.size * 0.18, s.z), Q.setFromEuler(E.set(0, s.turn, 0)), S.set(s.size, s.size * 0.8, s.size)));
      rocks.setColorAt(i, tint.set(s.tint));
    });
    scenery.add(rocks); made.push(rocks);
  }

  appHooks.frame.push(() => {
    const light = appSky.light();
    shared.time.value = (performance.now() - start) / 1000;
    shared.sunDir.value.copy(appSky.sunDirection());
    shared.sunUp.value = light ? light.sun : 1; shared.dayLight.value = light ? Math.max(light.day, 0.15) : 1;
    shared.sunCol.value.copy(sun.color);
    if (built === world) return;
    // the last world's rivers: its scenery is thrown away by the page, their shapes freed here
    made.forEach(m => { if (m.isInstancedMesh) m.dispose(); else m.geometry.dispose(); });
    built = world; made = []; count = 0;
    if (!world || !world.T || !scenery) return;
    const T = world.T;
    if (world.fair) {
      const B = T.route.biomes || [], o = {};
      let web = null; scenery.traverse(m => { if (m.isMesh && m.name === 'river') web = web || m; });
      B.forEach((b, k) => {
        const R = b.river;
        if (!R || R.w >= SEA_FROM_M) return;
        const name = lookOf(new THREE.Color(R.c || '#5d3a1a').getHex()), s0 = b.m, s1 = k + 1 < B.length ? B[k + 1].m : T.L;
        const along = resample(kidsLine(R, s0 + 30, s1 - 30, R.cross == null ? null : b.m + R.cross), STEP_M);
        const line = along.map(([s, d]) => { sampleAt(T, s, o); return [o.x + o.rx * d, o.z + o.rz * d]; });
        // narrower than the web's band: its banks lie in the band too, and nothing the page planted stands in them
        lay(line, R.w / 2 - LOOKS[name].bank * 1.5, name, world.fair.stand);
      });
      // the web's bands, drawn in their place: every river of this map narrower than a sea is the app's own
      if (web && count && !B.some(b => b.river && b.river.w >= SEA_FROM_M)) web.visible = false;
      return;
    }
    let land = null, page = null; const over = [];
    scenery.traverse(m => { if (!m.isMesh) return; if (m.name === 'land') land = m; else if (m.name === 'fills') over.push(topOf(m)); else if (m.name === 'water' && m.userData.streams) page = m; });
    const drawn = land && drawnLand(land);
    if (!drawn || !page || !page.userData.streams.length) return;
    // the land as it is drawn, banks and cuttings over it
    const ground = (x, z) => { let y = drawn(x, z); for (const top of over) { const v = top(x, z); if (v != null && v > y) y = v; } return y; };
    const keep = stones => offRoad(stones, (x, z) => inRoad(T, x, z), (x, z) => besideAt(T, x, z, routeNearest(T, x, z).s), (x, z) => routeNearest(T, x, z).y);
    for (const stream of page.userData.streams) lay(eased(stream.pts.map(p => [p.x, p.z])), stream.half, 'stream', ground, bedsOf(stream.pts, over), keep);
    // the web's bands leave its mesh: its lakes and ponds stay
    const index = page.geometry.index.array, gone = page.userData.streams.map(s => s.index).sort((a, b) => a[0] - b[0]), kept = [];
    let from = 0;
    for (const [a, b] of gone) { for (let i = from; i < a; i++) kept.push(index[i]); from = b; }
    for (let i = from; i < index.length; i++) kept.push(index[i]);
    page.geometry.setIndex(kept); page.visible = kept.length > 0;
  });
  return { on: () => true, count: () => count };
}
