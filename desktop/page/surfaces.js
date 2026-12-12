// The road on medium and high (issue #618, FR-DSK-005, T042): the web's own markings and colours, over real
// asphalt's grain and cracks -- Poly Haven's Asphalt 02 (CC0) in its normals -- so a low sun, the headlight and the
// street lamps show its texture. The picture is the app's own (textures/): medium needs no pack (FR-DSK-062). On low
// the road is the web's.
const TILE_M = 3; // the asphalt photo's side on the road, metres
const ROADS = new Set(['road', 'onward']), SHOULDERS = new Set(['shoulders', 'onward shoulders']);
const GRAVEL_PX = 256, GRAVEL_STONES = 1500;

// The shoulders' gravel: stones of many sizes as a height, 0 to 1, GRAVEL_PX square and meeting itself at its edges --
// made here by a seed, the same on every computer, no picture carried. next() gives 0 to 1.
export function gravelHeights(next, size = GRAVEL_PX, stones = GRAVEL_STONES) {
  const h = new Float32Array(size * size);
  for (let n = 0; n < stones; n++) {
    const cx = next() * size, cy = next() * size, r = 1.5 + next() ** 2 * 6, top = 0.35 + 0.65 * next();
    for (let y = Math.floor(cy - r); y <= cy + r; y++) for (let x = Math.floor(cx - r); x <= cx + r; x++) {
      const d = Math.hypot(x - cx, y - cy) / r;
      if (d >= 1) continue;
      const i = ((y % size) + size) % size * size + ((x % size) + size) % size;
      h[i] = Math.max(h[i], top * Math.sqrt(1 - d * d)); // a pebble's round back
    }
  }
  return h;
}
// its normals, as a picture's bytes (RGBA): which way each point of the gravel faces
export function normalsOf(h, size, depth = 2.2) {
  const px = new Uint8ClampedArray(size * size * 4), at = (x, y) => h[((y + size) % size) * size + (x + size) % size];
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
    const dx = (at(x - 1, y) - at(x + 1, y)) * depth, dy = (at(x, y - 1) - at(x, y + 1)) * depth, len = Math.hypot(dx, dy, 1), i = (y * size + x) * 4;
    px[i] = 127.5 + 127.5 * dx / len; px[i + 1] = 127.5 + 127.5 * dy / len; px[i + 2] = 127.5 + 127.5 / len; px[i + 3] = 255;
  }
  return px;
}

export function startSurfaces() {
  const THREE = window.THREE;
  if (quality() === 'low') return { on: () => false };
  const url = new URL('./textures/asphalt_nor.jpg', import.meta.url).href;
  // its copies made once it has loaded: a copy made before has no picture yet, and three said so on every frame
  let loaded = false;
  const normals = new THREE.TextureLoader().load(url, () => { loaded = true; });
  normals.wrapS = normals.wrapT = THREE.RepeatWrapping; normals.colorSpace = THREE.NoColorSpace; normals.anisotropy = 8;
  const done = new WeakSet();
  // the gravel of the shoulders: its stones lighter and darker over the shoulder's own colour
  const heights = gravelHeights(rng(5));
  const shade = new THREE.DataTexture(Uint8ClampedArray.from({ length: GRAVEL_PX * GRAVEL_PX * 4 }, (_, i) => (i % 4 === 3 ? 255 : 214 + 41 * heights[i >> 2])), GRAVEL_PX, GRAVEL_PX);
  for (const t of [shade]) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.NoColorSpace; t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearMipmapLinearFilter; t.generateMipmaps = true; t.anisotropy = renderer.capabilities.getMaxAnisotropy(); t.repeat.set(1.3, 4.3); t.needsUpdate = true; }
  let built = null, on = false;
  appHooks.frame.push(() => {
    if (built === world || !loaded) return;
    built = world; on = false;
    if (!world || !world.T || !scenery) return;
    // the ribbon's texture spans the road's width across and 9 m along (js/world.js ribbon)
    const across = (world.T.route.width || 8) / TILE_M, along = 9 / TILE_M;
    scenery.traverse(o => {
      if (!o.isMesh || !ROADS.has(o.name)) return;
      for (const m of Array.isArray(o.material) ? o.material : [o.material]) {
        if (done.has(m) || !m.isMeshLambertMaterial) continue;
        done.add(m);
        m.normalMap = normals.clone(); m.normalMap.repeat.set(across, along); m.normalScale.set(0.8, 0.8); m.needsUpdate = true;
        on = true;
      }
    });
    // gravel beside a mountain's or a steppe's road; a town's pavement and a racetrack's run-off are no gravel
    const gravelly = ['gorge', 'steppe'].includes(world.T.route.scenery), gravelled = new Map();
    scenery.traverse(o => {
      if (!gravelly || !o.isMesh || !SHOULDERS.has(o.name) || !o.geometry.attributes.uv) return;
      // on a copy of the shoulder's material: the web shares it with the shoulders of the roads going on, which have no
      // texture coordinates and would be drawn with one point of the gravel, a flat tone beside it
      if (Array.isArray(o.material) || !o.material.isMeshLambertMaterial || o.material.map) return;
      if (!gravelled.has(o.material)) {
        const copy = o.material.clone();
        // its pebbles as shades alone, no relief: lit along a long straight road at a low angle, their relief shimmered
        // and stood in bands as the rider moved (the maintainer on Kyrbaltabay, 2026-12-12)
        copy.map = shade;
        gravelled.set(o.material, copy);
      }
      o.material = gravelled.get(o.material);
    });
  });
  return { on: () => on };
}
