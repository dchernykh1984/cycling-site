// Clouds on high (issue #618, FR-DSK-040): where the web draws a cloud as balls with facets, the app draws each ball as
// a soft puff -- see-through at its ragged edge, dense in its middle, lit on the sun's side, grey under, the low sun's
// light through its thin rim -- so a cloud is a cloud, not a set of shapes. The page keeps what it built each cloud of
// (js/clouds.js and js/fairy.js: userData.puffs); a kids' map's clouds keep their own colours, cotton candy pink too.
// The puffs are one mesh of squares turned to the camera, drawn from the furthest to the nearest. Below high it is the web's.
export const TILE = 128;
// A tile of soft noise, TILE x TILE values 0 to 255, the same on its opposite edges so it repeats without a seam: a few
// octaves of a lattice's values, each lattice wrapped round
export function noiseTile(size = TILE, seed = 7) {
  let h = seed >>> 0; const next = () => { h = Math.imul(h ^ (h >>> 15), 2246822507) + 0x9e3779b9 >>> 0; return h / 4294967296; };
  const out = new Float32Array(size * size);
  for (let cells = 4, gain = 0.5; cells <= 32; cells *= 2, gain *= 0.5) {
    const lattice = Float32Array.from({ length: cells * cells }, next), at = (i, j) => lattice[(j % cells) * cells + (i % cells)];
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
      const u = x / size * cells, v = y / size * cells, i = Math.floor(u), j = Math.floor(v), fu = u - i, fv = v - j;
      const su = fu * fu * (3 - 2 * fu), sv = fv * fv * (3 - 2 * fv);
      out[y * size + x] += gain * ((at(i, j) * (1 - su) + at(i + 1, j) * su) * (1 - sv) + (at(i, j + 1) * (1 - su) + at(i + 1, j + 1) * su) * sv);
    }
  }
  let lo = Infinity, hi = -Infinity; for (const v of out) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
  return Uint8Array.from(out, v => Math.round((v - lo) / (hi - lo) * 255));
}
// The puffs' order for drawing: the furthest from the eye first. centres [x, y, z, ...] every `stride`; returns indices.
export function farFirst(centres, stride, eye) {
  const n = centres.length / stride, far = new Float32Array(n), order = new Uint32Array(n);
  for (let i = 0; i < n; i++) { const dx = centres[i * stride] - eye.x, dy = centres[i * stride + 1] - eye.y, dz = centres[i * stride + 2] - eye.z; far[i] = dx * dx + dy * dy + dz * dz; order[i] = i; }
  return order.sort((a, b) => far[b] - far[a]);
}
// how far the eye moves before the puffs are put in order again: a real map's clouds stand 800 m off its road and more,
// a kids' map's hang right over it
export const SORT_REAL_M = 120, SORT_KIDS_M = 12;
const CLOUDLET_WIDER = 2.1;
const STRIDE = 10; // x, y, z, wide, tall, r, g, b, seed u, seed v
export function startClouds(appSky) {
  const THREE = window.THREE;
  if (quality() !== 'high') return { on: () => false };
  const noise = new THREE.DataTexture(noiseTile(), TILE, TILE, THREE.RedFormat);
  noise.wrapS = noise.wrapT = THREE.RepeatWrapping; noise.magFilter = noise.minFilter = THREE.LinearFilter; noise.needsUpdate = true;
  const uniforms = {
    noise: { value: noise }, tint: { value: new THREE.Color(1, 1, 1) }, sunDir: { value: new THREE.Vector3(0, 1, 0) }, sunCol: { value: new THREE.Color(1, 1, 1) },
    sunUp: { value: 1 }, fogCol: { value: scene.fog.color }, fogDensity: { value: scene.fog.density }, clear: { value: RANGE_CLEAR_M }, haze: { value: RANGE_HAZE },
  };
  const material = new THREE.ShaderMaterial({
    uniforms, transparent: true, depthWrite: false,
    vertexShader: [
      '#include <common>', '#include <logdepthbuf_pars_vertex>',
      'attribute vec3 centre; attribute vec2 size; attribute vec3 colour; attribute vec2 seed;',
      'varying vec2 vUv; varying vec3 vColour; varying vec2 vSeed; varying vec3 vView; varying float vDepth;',
      'void main(){',
      '  vUv = position.xy; vColour = colour; vSeed = seed;',
      '  vec4 mvPosition = viewMatrix * vec4(centre, 1.0);',
      '  vec2 up = normalize((viewMatrix * vec4(0.0, 1.0, 0.0, 0.0)).xy);',
      '  mvPosition.xy += mat2(up.y, -up.x, up) * (position.xy * size);', // a square turned to the eye, upright in the world: a rider's head leans in a bend
      '  vView = mvPosition.xyz; vDepth = -mvPosition.z;',
      '  gl_Position = projectionMatrix * mvPosition;',
      '#include <logdepthbuf_vertex>', '}',
    ].join('\n'),
    fragmentShader: [
      '#include <logdepthbuf_pars_fragment>',
      'uniform sampler2D noise; uniform vec3 tint, sunDir, sunCol, fogCol; uniform float sunUp, fogDensity, clear, haze;',
      'varying vec2 vUv; varying vec3 vColour; varying vec2 vSeed; varying vec3 vView; varying float vDepth;',
      'const vec3 LIT = vec3(1.0), SHADE = vec3(.714, .753, .8), BASE = vec3(.557, .596, .647);', // the web's cloud colours (js/clouds.js)
      'void main(){',
      '  float r = length(vUv); if (r > 1.0) discard;',
      '#include <logdepthbuf_fragment>',
      // its edge ragged by the noise, large billows and small: dense within, thinning to nothing
      '  float big = texture2D(noise, vUv * .32 + vSeed).r, fine = texture2D(noise, vUv * 1.15 + vSeed.yx * 1.7).r;',
      '  float body = 1.0 - r + (big - .5) * .62 + (fine - .5) * .24;',
      '  float a = smoothstep(.06, .58, body);',
      '  if (a < .004) discard;',
      // lit as a ball is, softly, its bumps the noise\'s: the sun\'s side white, the far side a blue grey, grey underneath
      '  vec3 L = normalize((viewMatrix * vec4(sunDir, 0.0)).xyz), U = normalize((viewMatrix * vec4(0.0, 1.0, 0.0, 0.0)).xyz); vec2 up = normalize(U.xy);',
      '  vec3 N = normalize(vec3(mat2(up.y, -up.x, up) * (vUv + (vec2(big, fine) - .5) * .5), sqrt(max(1.0 - r * r, 0.0)) + .25));',
      '  vec3 col = mix(SHADE, LIT, clamp(dot(N, L) * .62 + .62, 0.0, 1.0));',
      '  col = mix(col, BASE, max(-dot(N, U), 0.0) * .85);',
      '  col *= tint * vColour;',
      // the sun behind it: its light through the thin rim
      '  float through = pow(max(dot(normalize(vView), L), 0.0), 10.0) * (1.0 - a) * sunUp;',
      '  col += sunCol * through * .7;',
      // in the haze the far range has (js/world.js farHaze)
      '  float d = vDepth < clear ? vDepth : clear + (vDepth - clear) * haze;',
      '  col = mix(col, fogCol, 1.0 - exp(-fogDensity * fogDensity * d * d));',
      '  gl_FragColor = vec4(col, a);',
      '}',
    ].join('\n'),
  });
  const square = new THREE.PlaneGeometry(2, 2);
  let built = null, sky0 = null, mesh = null, data = null, sorted = null, at = new THREE.Vector3(), every = SORT_REAL_M, drift = null, like = null;
  let low = null; // a kids' map's low clouds of cotton candy (its plants that keep their puffs): where they stand, not drifting
  const attributes = () => {
    const g = mesh.geometry, n = data.length / STRIDE, order = farFirst(data, STRIDE, drift ? at.clone().sub(drift.position) : at);
    for (let k = 0; k < n; k++) sorted.set(data.subarray(order[k] * STRIDE, order[k] * STRIDE + STRIDE), k * STRIDE);
    g.attributes.centre.data.needsUpdate = true;
  };
  const clear = () => {
    for (const m of [mesh, low && low.mesh]) if (m) { m.parent && m.parent.remove(m); m.geometry.dispose(); }
    mesh = data = sorted = drift = like = low = null;
  };
  // puffs as one mesh of squares: its rows, and the same rows from the furthest to the nearest
  const puffsOf = (rows, name) => {
    const all = Float32Array.from(rows), order = new Float32Array(all.length);
    const g = new THREE.InstancedBufferGeometry(); g.index = square.index; g.setAttribute('position', square.attributes.position);
    const each = new THREE.InstancedInterleavedBuffer(order, STRIDE);
    g.setAttribute('centre', new THREE.InterleavedBufferAttribute(each, 3, 0)); g.setAttribute('size', new THREE.InterleavedBufferAttribute(each, 2, 3));
    g.setAttribute('colour', new THREE.InterleavedBufferAttribute(each, 3, 5)); g.setAttribute('seed', new THREE.InterleavedBufferAttribute(each, 2, 8));
    g.instanceCount = rows.length / STRIDE;
    const made = new THREE.Mesh(g, material); made.name = name; made.frustumCulled = false;
    scenery.add(made);
    return { mesh: made, data: all, sorted: order };
  };
  const nearLast = (cloud, eye) => {
    const order = farFirst(cloud.data, STRIDE, eye), n = cloud.data.length / STRIDE;
    for (let k = 0; k < n; k++) cloud.sorted.set(cloud.data.subarray(order[k] * STRIDE, order[k] * STRIDE + STRIDE), k * STRIDE);
    cloud.mesh.geometry.attributes.centre.data.needsUpdate = true;
  };
  appHooks.placed.push(() => {
    const light = appSky.light();
    if (light) { uniforms.sunDir.value.copy(appSky.sunDirection()); uniforms.sunUp.value = light.sun; uniforms.sunCol.value.copy(sun.color); }
    // a world's clouds, and a real map's sky drawn anew for another day under the same world (js/world.js newSky)
    const drawn = world ? world.sky : null;
    if (built !== world || sky0 !== drawn) {
      built = world; sky0 = drawn; clear();
      if (!scenery) return;
      const rows = [], white = [1, 1, 1], c = new THREE.Color();
      let h = 1;
      const seed = () => { h = Math.imul(h ^ (h >>> 13), 1597334677) + 12345 >>> 0; return h / 4294967296; };
      // wider than the ball it stands for: the noise eats its edge away
      const puff = (x, y, z, rx, ry, rz, [r, g, b]) => rows.push(x, y, z, (rx + rz) / 2 * 1.3, ry * 1.3, r, g, b, seed(), seed());
      // an altocumulus's cloudlets (the page's flat little balls, 6 by 4) wider still: side by side they run into a patch
      // of ripples with gaps, where balls 1.3 times wide read as a swarm of dots
      const wide = p => (p[6] === 6 && p[7] === 4 ? CLOUDLET_WIDER : 1);
      scenery.traverse(o => { if (o.isMesh && o.name === 'sky' && o.userData.puffs) { o.userData.puffs.forEach(p => puff(p[0], p[1], p[2], p[3] * wide(p), p[4] * wide(p) * 0.8, p[5] * wide(p), white)); o.visible = false; } });
      const kids = scenery.getObjectByName('clouds');
      if (kids && kids.userData.puffs) { kids.userData.puffs.forEach(p => { c.set(p[6]); puff(p[0], p[1], p[2], p[3], p[4], p[5], [c.r, c.g, c.b]); }); kids.visible = false; drift = kids; }
      // the low clouds: each of a plant's places its puffs, turned and as large as the plant stands; the web's balls hidden
      // for good, out of their stretch of the road's showing and hiding
      const cotton = [], M = new THREE.Matrix4(), P = new THREE.Vector3(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), V = new THREE.Vector3();
      scenery.traverse(o => {
        if (!o.isInstancedMesh || o.name !== 'plants' || !o.userData.puffs) return;
        for (let i = 0; i < o.count; i++) {
          o.getMatrixAt(i, M); M.decompose(P, Q, S);
          for (const p of o.userData.puffs) { V.set(p[0], p[1], p[2]).applyMatrix4(M); c.set(p[6]); cotton.push(V.x, V.y, V.z, p[3] * S.x * 1.3, p[4] * S.y * 1.3, c.r, c.g, c.b, seed(), seed()); }
        }
        if (world.fair) world.fair.chunks.forEach(chunk => { chunk.meshes = chunk.meshes.filter(m => m !== o); });
        o.visible = false;
      });
      if (cotton.length) { low = puffsOf(cotton, 'softCotton'); low.mesh.renderOrder = -1; nearLast(low, camera.position); }
      if (!rows.length) return;
      every = drift ? SORT_KIDS_M : SORT_REAL_M;
      data = Float32Array.from(rows); sorted = new Float32Array(data.length);
      const g = new THREE.InstancedBufferGeometry(); g.index = square.index; g.setAttribute('position', square.attributes.position);
      const each = new THREE.InstancedInterleavedBuffer(sorted, STRIDE);
      g.setAttribute('centre', new THREE.InterleavedBufferAttribute(each, 3, 0)); g.setAttribute('size', new THREE.InterleavedBufferAttribute(each, 2, 3));
      g.setAttribute('colour', new THREE.InterleavedBufferAttribute(each, 3, 5)); g.setAttribute('seed', new THREE.InterleavedBufferAttribute(each, 2, 8));
      g.instanceCount = rows.length / STRIDE;
      mesh = new THREE.Mesh(g, material); mesh.name = 'softClouds'; mesh.frustumCulled = false;
      mesh.renderOrder = -1; // before the other see-through things, which stand nearer: a ghost rider, a fence, a pond's mirror
      scenery.add(mesh);
      at.copy(camera.position); attributes();
      like = scenery.getObjectByName('sky') || (drift && drift.children[0]); // found once: no such name on a kids' map, and the whole scenery was walked for it every frame
      scenery.traverse(o => { if (o.name === 'cirrus') o.renderOrder = -2; }); // cirrus, far over them all, first
    }
    if (low && camera.position.distanceTo(low.at || (low.at = camera.position.clone())) > SORT_KIDS_M) { low.at.copy(camera.position); nearLast(low, camera.position); }
    if (!mesh) return;
    if (drift) mesh.position.copy(drift.position); // a kids' map's clouds drift to and fro in the wind
    const tint = uniforms.tint.value;
    if (like && like.material && like.material.color) tint.copy(like.material.color); // the sky's module dims the web's clouds: these as they are
    if (camera.position.distanceTo(at) > every) { at.copy(camera.position); attributes(); }
  });
  return { on: () => true, count: () => (mesh ? mesh.geometry.instanceCount : 0) };
}
