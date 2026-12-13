// The kids' maps' volcano on medium and high (issue #618): the web's smooth cone (objects/volcano.js) as a mountain --
// ribs and gullies down its sides, shoulders and hollows, a rim broken and higher on one side than the other, its rock
// in bands from the brown of its foot to the burnt red and the sulphur's yellow under its rim; lava running down the
// deepest gullies and lying in the crater, flowing and glowing by day and lighting the rim at night. On high its smoke
// is smoke (puffs.js): a column that rises, swells and drifts, the lava's glow under it at night -- where the web
// stacks grey balls. Its small vents, the fields' fumaroles, are cones of rock with smoke of their own. Its shape is
// the web's own outline (VOLCANO_KNEE, VOLCANO_CONE), cut by a seed of the volcano's size: the same for every rider.
const AROUND = 220, ROWS = 96, STREAMS = 7;
const ROCK_LOW = 0x5e4d3e, ROCK_HIGH = 0x2a2321, ASH = 0x4a2c24, SCORIA = 0x6b2f22, SULPHUR = 0xb8a23a, PALE = 0x7c746c, LAVA = 0xff6a10, LAVA_HOT = 0xffc23a;

// the cone's outline from its foot to its rim: [radius, height] pairs in metres, the web's own
export function outline(r, h, sink, knee, cone) {
  return [[r * 1.02, -sink - 4], [r, 0], [r * 0.72, h * 0.12], [knee[0] * r, knee[1] * h], [cone[0][0] * r, cone[0][1] * h], [cone[1][0] * r, cone[1][1] * h]];
}
// a point of the outline, f from 0 (foot) to 1 (rim), by its length
export function along(line, f) {
  const lengths = line.slice(1).map((p, i) => Math.hypot(p[0] - line[i][0], p[1] - line[i][1])), total = lengths.reduce((a, b) => a + b, 0);
  let left = Math.min(1, Math.max(0, f)) * total;
  for (let i = 0; i < lengths.length; i++) {
    if (left <= lengths[i] || i === lengths.length - 1) { const k = lengths[i] ? Math.min(1, left / lengths[i]) : 0; return [line[i][0] + (line[i + 1][0] - line[i][0]) * k, line[i][1] + (line[i + 1][1] - line[i][1]) * k]; }
    left -= lengths[i];
  }
  return line[line.length - 1];
}
// how far the side stands out (+) or is cut in (-) at an angle, -1 to 1: ribs and gullies running down it
export function ribAt(angle, phases) {
  return 0.5 * Math.sin(angle * 7 + phases[0]) + 0.3 * Math.sin(angle * 13 + phases[1]) + 0.2 * Math.sin(angle * 29 + phases[2]);
}
// how deep the ribs cut at f up the side, in parts of the radius there: little at the foot, most half-way, less at the rim
export const ribDepth = f => 0.05 + 0.13 * Math.sin(Math.PI * Math.min(1, Math.max(0, f)) ** 0.8) ** 1.5;
// what else stands out of the side or is hollowed into it at an angle and a height, -1 to 1: shoulders and hollows
// broad and slow, crags small and quick -- closing round the cone as the ribs do
export function cragAt(angle, f, phases) {
  const broad = 0.55 * Math.sin(angle * 3 + phases[0] + f * 2.1) + 0.45 * Math.sin(angle * 5 + phases[1] - f * 3.3);
  const quick = Math.sin(angle * 17 + phases[2] + f * 9) * Math.sin(f * 34 + phases[0]) * 0.6 + Math.sin(angle * 41 + phases[1]) * Math.sin(f * 71 + phases[2]) * 0.4;
  return 0.7 * broad + 0.3 * quick;
}
// how much higher the rim stands at an angle, in parts of the volcano's height: one side up, the other fallen in
export const rimLift = (angle, phases) => 0.09 * Math.sin(angle - phases[0]) + 0.03 * Math.sin(angle * 3 + phases[1]);
// a shoulder on its flank, a smaller cone grown out of it part of the way up: how much of it is at an angle and a
// height, 0 to 1
export function shoulderAt(angle, f, phases) {
  const round = Math.atan2(Math.sin(angle - phases[2]), Math.cos(angle - phases[2]));
  return Math.exp(-((round / 0.3) ** 2)) * Math.exp(-(((f - 0.4) / 0.13) ** 2));
}
// the angles of the deepest gullies, one in each sector round the cone: where the lava runs
export function gullies(phases, count) {
  return Array.from({ length: count }, (_, k) => {
    let best = 0, low = Infinity;
    for (let i = 0; i < 60; i++) { const a = (k + i / 60) * 2 * Math.PI / count, v = ribAt(a, phases); if (v < low) { low = v; best = a; } }
    return best;
  });
}

export function startVolcano(sky) {
  const THREE = window.THREE;
  if (quality() === 'low') return { count: () => 0 };
  let built = null, mine = [];
  // The fields' fumaroles on high: the web stands five grey balls over each, still; here each smokes -- white steam
  // rising out of its throat, thinning as it goes. A stretch's fumaroles share one mesh of puffs, shown and hidden
  // with the stretch as the web's figures are; the web's balls are cut out of its figure's shape.
  const VENT_TOP_M = 1.12, STEAM = { life: 7, rise: [0.3, 1.25, 0.12], wander: 0.7, size: [0.4, 1.7], young: 0xcfcac4, old: 0xf2f0ec, under: 0xff7a1a, dense: 0.6, fade: 0.4 };
  let steamed = new WeakSet(), cut = new WeakSet(), looked = 0;
  function steam(chunk) {
    const kit = window.appPuffs, vents = chunk.meshes.filter(m => m.isInstancedMesh && m.userData.kind === 'fumarole');
    if (!kit || !vents.length) return;
    for (const mesh of vents) {
      // the web's still smoke: every face of its figure wholly over the vent's top
      const shape = mesh.geometry;
      if (cut.has(shape) || shape.index) continue;
      cut.add(shape);
      const at = shape.attributes.position, keep = [];
      for (let f = 0; f < at.count; f += 3) if (Math.min(at.getY(f), at.getY(f + 1), at.getY(f + 2)) < VENT_TOP_M) keep.push(f, f + 1, f + 2);
      shape.setIndex(keep);
    }
    const places = vents[0], origins = [], M = new THREE.Matrix4(), P = new THREE.Vector3(), Q = new THREE.Quaternion(), S = new THREE.Vector3();
    for (let i = 0; i < places.count; i++) { places.getMatrixAt(i, M); M.decompose(P, Q, S); origins.push(P.x, P.y + 1.05 * S.y, P.z); }
    const smoke = kit.puffs(origins, 7, STEAM, 5);
    smoke.visible = places.visible; places.parent.add(smoke); chunk.meshes.push(smoke);
  }
  // The fire fields' own things on high (the maintainer, 2026-12-13: a review of every model, the ones of a few balls
  // and cones made anew): a vent is a small cone of rock with a broken rim, sulphur round it and lava in its throat;
  // a lava pool lava that moves inside a rim of crust; a lava rock a block of basalt, matte and cracked. Each stands
  // where the web's figure stood, as large and turned as the web has it, shown and hidden with its stretch.
  const wobble = (a, f) => 0.12 * Math.sin(a * 3 + f * 4 + 0.7) + 0.07 * Math.sin(a * 7 - f * 9) + 0.04 * Math.sin(a * 13 + 2);
  const built3 = (P, C, I) => { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3)); if (I) g.setIndex(I); g.computeVertexNormals(); return g; };
  const shapes = {};
  const ventShape = () => {
    const P = [], C = [], I = [], AR = 26, UP = 9, c = new THREE.Color(), rock = new THREE.Color(0x2e2927), mid = new THREE.Color(0x4a403a), sulphur = new THREE.Color(0xa89236), hot = new THREE.Color(0x5a1a0c);
    // up its flank to the rim, then down into its throat
    const ring = (f, a) => {
      if (f <= 1) { const r = (0.52 + 1.33 * (1 - f) ** 1.6) * (1 + wobble(a, f) * (0.35 + 0.65 * (1 - f))); return [Math.sin(a) * r, 1.12 * f + (f > 0.86 ? 0.13 * (f - 0.86) / 0.14 * Math.sin(a * 5 + 1) : 0), Math.cos(a) * r]; }
      const r = 0.52 - 0.14 * (f - 1) * 4; return [Math.sin(a) * r, 1.12 - 0.3 * (f - 1) * 4, Math.cos(a) * r];
    };
    for (let j = 0; j <= UP + 1; j++) for (let i = 0; i <= AR; i++) {
      const f = j <= UP ? j / UP : 1.25, a = i / AR * Math.PI * 2;
      P.push(...ring(f, a));
      c.copy(rock).lerp(mid, Math.min(1, f) * 0.7);
      if (f > 0.6 && f <= 1) c.lerp(sulphur, Math.max(0, wobble(a * 1.7, f) * 5 + 0.25) * (f - 0.6) * 2);
      if (f > 1) c.copy(hot);
      c.multiplyScalar(0.85 + 0.3 * (0.5 + 0.5 * Math.sin(a * 11 + f * 23)));
      C.push(c.r, c.g, c.b);
    }
    for (let j = 0; j <= UP; j++) for (let i = 0; i < AR; i++) { const k = j * (AR + 1) + i; I.push(k, k + 1, k + AR + 1, k + 1, k + AR + 2, k + AR + 1); }
    return built3(P, C, I);
  };
  const rimShape = () => {
    // a ring of crust round a pool: its inner edge at the lava, a lumpy crest, its outer edge down on the land
    const P = [], C = [], I = [], AR = 28, c = new THREE.Color(), crust = new THREE.Color(0x231e1c), warm = new THREE.Color(0x5a1c0c);
    for (let i = 0; i <= AR; i++) {
      const a = i / AR * Math.PI * 2, lump = wobble(a, 0.3);
      [[1.22, 0.05, 1], [1.45 + lump * 0.5, 0.2 + Math.abs(lump) * 0.9, 0.25], [1.85 + lump * 1.2, -0.04, 0]].forEach(([r, y, heat]) => {
        P.push(Math.sin(a) * r, y, Math.cos(a) * r); c.copy(crust).lerp(warm, heat * 0.7).multiplyScalar(0.85 + 0.3 * (0.5 + 0.5 * Math.sin(a * 9))); C.push(c.r, c.g, c.b);
      });
    }
    for (let i = 0; i < AR; i++) for (let k = 0; k < 2; k++) { const p0 = i * 3 + k, p1 = p0 + 3; I.push(p0, p1, p0 + 1, p1, p1 + 1, p0 + 1); }
    return built3(P, C, I);
  };
  const rockShape = seed => {
    // a block of basalt: a ball knocked out of round, its faces flat, darker underneath
    const ball = new THREE.IcosahedronGeometry(1, 2), at = ball.attributes.position, C = [], next = rng(seed), bump = new Map();
    for (let i = 0; i < at.count; i++) {
      const key = [at.getX(i), at.getY(i), at.getZ(i)].map(v => v.toFixed(3)).join(',');
      if (!bump.has(key)) bump.set(key, 0.72 + 0.5 * next());
      const k = bump.get(key);
      at.setXYZ(i, at.getX(i) * k * 1.25, at.getY(i) * k * 0.62 + 0.38, at.getZ(i) * k);
    }
    for (let f = 0; f < at.count; f += 3) { const v = 0.11 + 0.07 * next() + 0.05 * Math.max(0, at.getY(f)); for (let k = 0; k < 3; k++) C.push(v * 1.06, v, v * 0.96); }
    ball.setAttribute('color', new THREE.Float32BufferAttribute(C, 3)); ball.computeVertexNormals();
    return ball;
  };
  const stone = new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide }), block = new THREE.MeshLambertMaterial({ vertexColors: true, flatShading: true });
  // lava lying still in a pool or a throat: molten in its middle, its crust in pieces drifting round, never still
  let poolLava = null;
  const lavaOf = () => poolLava || (poolLava = new THREE.ShaderMaterial({
    uniforms: { clock: flowing, hot: { value: new THREE.Color(LAVA_HOT) }, warm: { value: new THREE.Color(LAVA) }, crust: { value: new THREE.Color(0x3a0c04) } },
    vertexShader: ['#include <common>', '#include <logdepthbuf_pars_vertex>', 'varying vec2 vAt;', 'void main(){', '  vAt = uv * 2.0 - 1.0;', '#include <begin_vertex>', '#include <project_vertex>', '#include <logdepthbuf_vertex>', '}'].join('\n'),
    fragmentShader: [
      '#include <logdepthbuf_pars_fragment>', 'uniform float clock; uniform vec3 hot, warm, crust; varying vec2 vAt;',
      'float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }',
      'float noise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(hash(i), hash(i + vec2(1., 0.)), f.x), mix(hash(i + vec2(0., 1.)), hash(i + vec2(1., 1.)), f.x), f.y); }',
      'void main(){',
      '#include <logdepthbuf_fragment>',
      '  float r = length(vAt), turn = atan(vAt.y, vAt.x) + clock * .12 * (1.2 - r);',
      '  vec2 p = vec2(cos(turn), sin(turn)) * r * 3.2;',
      '  float skin = noise(p + clock * .05) * .6 + noise(p * 2.4 + 5.0 - clock * .08) * .4;',
      '  float molten = smoothstep(.36, .7, skin * .8 + (1.0 - r) * .45);',
      '  gl_FragColor = vec4(mix(crust, mix(warm, hot, smoothstep(.5, 1.0, skin + (1.0 - r) * .35)), molten), 1.0);',
      '}',
    ].join('\n'),
  }));
  const FIELD = {
    // kind: what stands in the web's figure's place -- [shape's name, its material (null: the lava), cast a shadow]
    fumarole: [['vent', stone, true], ['throat', null, false]],
    lavapool: [['rim', stone, false], ['pool', null, false]],
    lavarock: [['rock', block, true]],
  };
  function fields(chunk) {
    shapes.vent ||= ventShape(); shapes.rim ||= rimShape(); shapes.rock ||= rockShape(41);
    shapes.throat ||= new THREE.CircleGeometry(0.46, 18).rotateX(-Math.PI / 2).translate(0, 0.86, 0);
    shapes.pool ||= new THREE.CircleGeometry(1.3, 28).rotateX(-Math.PI / 2).translate(0, 0.07, 0);
    for (const [kind, parts] of Object.entries(FIELD)) {
      const own = chunk.meshes.filter(m => m.isInstancedMesh && m.userData.kind === kind);
      if (!own.length) continue;
      const places = own[0], stands = parts.map(([shape, material, casts]) => {
        const mesh = new THREE.InstancedMesh(shapes[shape], material || lavaOf(), places.count);
        mesh.instanceMatrix.array.set(places.instanceMatrix.array.subarray(0, 16 * places.count));
        mesh.name = 'fireField'; mesh.frustumCulled = false; mesh.castShadow = casts; mesh.receiveShadow = !!material; mesh.visible = places.visible;
        places.parent.add(mesh);
        return mesh;
      });
      chunk.meshes = chunk.meshes.filter(m => !own.includes(m)).concat(stands);
      own.forEach(m => { m.visible = false; });
    }
  }
  appHooks.frame.push(() => {
    if (built !== world) {
      built = world; mine = []; steamed = new WeakSet();
      if (world && world.fair && scenery) scenery.traverse(o => { if (o.userData && o.userData.volcano && !o.userData.rock) mine.push(dress(o)); });
    }
    // the stretches as they are built, looked over twice a second
    if (world && world.fair && quality() === 'high' && looked++ % 30 === 0) for (const chunk of world.fair.chunks) if (!steamed.has(chunk)) { steamed.add(chunk); steam(chunk); fields(chunk); }
    flowing.value = performance.now() / 1000; // the lava runs
    if (!mine.length) return;
    const light = sky.light(), night = light ? 1 - Math.max(light.day, light.dusk * 0.4) : 0, beat = 0.5 + 0.5 * Math.sin(performance.now() / 900);
    for (const v of mine) v.lamp.intensity = night * (22 + 8 * beat) * v.reach * v.reach; // its glow on the rim and the smoke, at night
  });

  // the lava's own light: molten in its middle, a dark crust in pieces riding down it, never still
  const flowing = { value: 0 }, lavaMaterial = () => new THREE.ShaderMaterial({
    uniforms: { clock: flowing, hot: { value: new THREE.Color(LAVA_HOT) }, warm: { value: new THREE.Color(LAVA) }, crust: { value: new THREE.Color(0x3a0c04) } },
    side: THREE.DoubleSide, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2,
    vertexShader: [
      '#include <common>', '#include <logdepthbuf_pars_vertex>', 'attribute float across, down; varying float vAcross, vDown;',
      'void main(){ vAcross = across; vDown = down; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);', '#include <logdepthbuf_vertex>', '}',
    ].join('\n'),
    fragmentShader: [
      '#include <logdepthbuf_pars_fragment>', 'uniform float clock; uniform vec3 hot, warm, crust; varying float vAcross, vDown;',
      'float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }',
      'float noise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(hash(i), hash(i + vec2(1., 0.)), f.x), mix(hash(i + vec2(0., 1.)), hash(i + vec2(1., 1.)), f.x), f.y); }',
      'void main(){',
      '#include <logdepthbuf_fragment>',
      '  float edge = 1.0 - abs(vAcross), run = vDown * .045 - clock * .22;',
      '  float skin = noise(vec2(vAcross * 2.6, run)) * .6 + noise(vec2(vAcross * 6.0 + 3.0, run * 2.3)) * .4;',
      // molten where the crust is torn and down its middle; the crust thicker towards its banks
      '  float molten = smoothstep(.38, .72, skin * .75 + edge * .55);',
      '  vec3 col = mix(crust, mix(warm, hot, smoothstep(.55, 1.0, skin + edge * .3)), molten);',
      '  gl_FragColor = vec4(col, smoothstep(0.0, .3, edge));',
      '}',
    ].join('\n'),
  });

  function dress(G) {
    const { r, h, sink } = G.userData.volcano, line = outline(r, h, sink, VOLCANO_KNEE, VOLCANO_CONE);
    const next = rng(Math.round(r * 7 + h)), phases = [next() * 6.28, next() * 6.28, next() * 6.28];
    // the web's cone and its lava put away, and its smoke where the app has its own (high): on medium the web's
    // balls of smoke stay -- with all of it put away the mountain stood without smoke (review, 2026-12-13)
    G.children.forEach(c => { c.visible = !!c.isMesh && !window.appPuffs; });
    const at = (f, a, lift = 0) => {
      const [rad, y] = along(line, f), swell = Math.sin(Math.PI * Math.min(1, f * 1.1)) ** 0.6;
      const shoulder = shoulderAt(a, f, phases);
      const out = rad * (1 + ribDepth(f) * ribAt(a, phases) + 0.15 * swell * cragAt(a, f, phases)) + r * 0.1 * shoulder + lift;
      // the rim broken, and tilted: teeth up and down round the crater, one side of it the higher
      const top = f > 0.72 ? (f - 0.72) / 0.28 : 0, tooth = f > 0.9 ? h * 0.06 * (f - 0.9) / 0.1 * (Math.sin(a * 17 + phases[1]) + 0.6 * Math.sin(a * 7 + phases[0])) : 0;
      return [Math.sin(a) * out, y + tooth + h * rimLift(a, phases) * top * top + h * 0.11 * shoulder, Math.cos(a) * out];
    };
    const P = [], C = [], I = [], c = new THREE.Color();
    const low = new THREE.Color(ROCK_LOW), high = new THREE.Color(ROCK_HIGH), ash = new THREE.Color(ASH), scoria = new THREE.Color(SCORIA), sulphur = new THREE.Color(SULPHUR), pale = new THREE.Color(PALE);
    const flows = gullies(phases, STREAMS);
    for (let j = 0; j <= ROWS; j++) {
      const shades = Array.from({ length: AROUND }, () => next()); // the ring closes on its first point: one shade there
      for (let i = 0; i <= AROUND; i++) {
        const f = j / ROWS, a = i / AROUND * Math.PI * 2, rib = ribAt(a, phases), crag = cragAt(a, f, phases);
        P.push(...at(f, a));
        // its rock in bands, each wandering up and down as it goes round: brown at the foot, dark up the cone, a burnt
        // red under the rim with the sulphur's yellow in patches; pale ash on the ribs' backs, dark in the gullies
        const band = f + 0.05 * crag;
        c.copy(low).lerp(high, Math.min(1, band * 1.35)).lerp(scoria, Math.max(0, Math.min(1, (band - 0.62) * 3)) * 0.7).lerp(ash, band > 0.85 ? (band - 0.85) * 3 : 0);
        if (band > 0.8 && crag > 0.35) c.lerp(sulphur, Math.min(0.55, (crag - 0.35) * 1.6) * Math.min(1, (band - 0.8) * 6));
        // ash lying pale in streaks on the ribs' backs
        if (rib > 0.3 && band < 0.8 && crag > 0) c.lerp(pale, (rib - 0.3) * crag * 0.6);
        // warmed by the lava beside it, a little
        const near = Math.min(...flows.map(g => Math.abs(Math.atan2(Math.sin(a - g), Math.cos(a - g))))), glow = f > 0.5 ? Math.max(0, 1 - near / 0.09) * 0.35 : 0;
        c.multiplyScalar(0.74 + 0.24 * rib + 0.1 * crag + 0.1 * shades[i % AROUND]); c.r = Math.min(1, c.r + glow * 0.35); c.g = Math.min(1, c.g + glow * 0.09);
        C.push(c.r, c.g, c.b);
      }
    }
    const w = AROUND + 1;
    for (let j = 0; j < ROWS; j++) for (let i = 0; i < AROUND; i++) { const k = j * w + i; I.push(k, k + 1, k + w, k + 1, k + w + 1, k + w); }
    const cone = new THREE.BufferGeometry();
    cone.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); cone.setAttribute('color', new THREE.Float32BufferAttribute(C, 3)); cone.setIndex(I);
    cone.computeVertexNormals();
    const rock = new THREE.Mesh(cone, new THREE.MeshLambertMaterial({ vertexColors: true }));
    rock.name = 'volcano'; rock.castShadow = rock.receiveShadow = quality() === 'high';
    // the crater: a bowl inside the rim, lava on its floor
    const [rimR, rimY] = along(line, 1), floorY = VOLCANO_CONE[3][1] * h, bowl = new THREE.Mesh(new THREE.CylinderGeometry(rimR * 0.98, rimR * 0.62, rimY - floorY + h * 0.08, 48, 1, true), new THREE.MeshLambertMaterial({ color: 0x1c1716, side: THREE.BackSide }));
    bowl.position.y = (rimY + floorY) / 2;
    const lava = lavaMaterial(), disc = [], discIn = [], discDown = [];
    for (let i = 0; i < 40; i++) {
      const a0 = i / 40 * Math.PI * 2, a1 = (i + 1) / 40 * Math.PI * 2, R = rimR * 0.66;
      disc.push(0, 0, 0, Math.sin(a0) * R, 0, Math.cos(a0) * R, Math.sin(a1) * R, 0, Math.cos(a1) * R);
      discIn.push(0, 0.72, 0.72); discDown.push(i * 9, i * 9 + 40, (i + 1) * 9 + 40); // a lake: molten all over, its crust drifting
    }
    const lake = new THREE.BufferGeometry();
    lake.setAttribute('position', new THREE.Float32BufferAttribute(disc, 3)); lake.setAttribute('across', new THREE.Float32BufferAttribute(discIn, 1)); lake.setAttribute('down', new THREE.Float32BufferAttribute(discDown, 1));
    const pool = new THREE.Mesh(lake, lava); pool.position.y = floorY + 1;
    // lava down the deepest gullies, lying on the rock: widest at the rim, thinning to its end part of the way down,
    // its points five across so its middle runs faster than its banks
    const run = { at: [], across: [], down: [], index: [] }, ACROSS = [-1, -0.5, 0, 0.5, 1];
    flows.forEach((a, k) => {
      const reach = 0.5 + 0.3 * ((k * 5) % 3) / 2, steps = 46, half = r * 0.02, base = run.at.length / 3;
      let far = 0, before = null;
      for (let j = 0; j <= steps; j++) {
        const f = 1 - reach * j / steps, wide = half * (1 - 0.55 * j / steps) * (0.85 + 0.3 * Math.sin(j * 0.9 + k)), da = wide / Math.max(1, along(line, f)[0]);
        // it wanders a little in its gully as it goes down
        const mid = a + 0.012 * Math.sin(j * 0.55 + k * 2), here = at(f, mid, 1.8);
        if (before) far += Math.hypot(here[0] - before[0], here[1] - before[1], here[2] - before[2]);
        before = here;
        for (const u of ACROSS) { run.at.push(...at(f, mid + da * u, 1.8)); run.across.push(j === steps ? Math.sign(u) || 1 : u); run.down.push(far); }
        if (j) for (let u = 0; u + 1 < ACROSS.length; u++) { const p0 = base + (j - 1) * ACROSS.length + u, p1 = base + j * ACROSS.length + u; run.index.push(p0, p0 + 1, p1, p0 + 1, p1 + 1, p1); }
      }
    });
    const streams = new THREE.BufferGeometry();
    streams.setAttribute('position', new THREE.Float32BufferAttribute(run.at, 3)); streams.setAttribute('across', new THREE.Float32BufferAttribute(run.across, 1)); streams.setAttribute('down', new THREE.Float32BufferAttribute(run.down, 1)); streams.setIndex(run.index);
    const rivers = new THREE.Mesh(streams, lava); rivers.renderOrder = 1;
    const lamp = new THREE.PointLight(0xff7a2a, 0, r * 1.2, 2); lamp.position.y = rimY + h * 0.04;
    G.add(rock, bowl, pool, rivers, lamp); G.userData.rock = true;
    // its smoke, on high: a column from the crater, leaning with the wind the web's smoke leans with, the lava's glow
    // under it at night
    const kit = window.appPuffs;
    if (kit) {
      const vents = []; for (let i = 0; i < 6; i++) { const a = i * 1.05, d = i ? rimR * 0.45 : 0; vents.push(Math.sin(a) * d, rimY - h * 0.03, Math.cos(a) * d); }
      G.add(kit.puffs(vents, 14, { life: 22, rise: [r * 0.016, h * 0.055, r * 0.004], wander: r * 0.07, size: [r * 0.05, r * 0.3], young: 0x4a4440, old: 0xb9b4ae, under: 0xff5a1a, dense: 0.9, fade: 0.5 }, Math.round(r)));
      // and sparks thrown up out of the crater, falling short
      G.add(kit.puffs(vents.slice(0, 9), 10, { life: 2.6, rise: [0, h * 0.09, 0], wander: rimR * 0.9, size: [r * 0.012, r * 0.004], young: 0xffd27a, old: 0xff4a10, dense: 0.9, fade: 0.3, flame: true }, Math.round(h)));
    }
    return { lamp, reach: r / 100 };
  }
  return { count: () => mine.length };
}
