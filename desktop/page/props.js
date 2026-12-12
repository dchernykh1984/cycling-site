// The kids' maps' things on high (issue #618, FR-DSK-040): where the creatures pack has a model of a thing the web
// draws from a few shapes -- a cupcake, a doughnut, an ice cream, a cactus, a palm, a mushroom (Quaternius's, CC0, as
// Poly Pizza gives them) -- that model stands where the web's figure stood, as large and turned as the web has it,
// shown and hidden with its stretch of the road as the web's are. What the web paints each one its own colour -- an
// icing, a scoop, a cap -- keeps that colour. Without the pack, and below high, the web's own.
export const PROPS = {
  cupcake: [{ file: 'cupcake.glb', tint: 'Pink' }],
  donut: [{ file: 'donut.glb', tint: 'PalePink' }],
  icecream: [{ file: 'icecream.glb', tint: 'White' }],
  cactus: [{ file: 'cactus.glb' }, { file: 'cactus-flowers.glb' }],
  palm: [{ file: 'palm.glb' }],
  mushroom: [{ file: 'mushroom.glb', tint: 'LightRed' }],
};
// How a model is set in the place of the web's figure: as large as the figure's largest measure, its middle over the
// figure's, standing on what the figure stood on. Boxes are { min: [x, y, z], max: [x, y, z] }; returns the scale and
// the shift to give the model's points (scaled first).
export function fitOf(figure, model) {
  const span = b => [0, 1, 2].map(k => b.max[k] - b.min[k]), scale = Math.max(...span(figure)) / Math.max(...span(model), 1e-9);
  const mid = (b, k) => (b.min[k] + b.max[k]) / 2;
  return { scale, shift: [mid(figure, 0) - mid(model, 0) * scale, figure.min[1] - model.min[1] * scale, mid(figure, 2) - mid(model, 2) * scale] };
}
// a model's colour as the page's unmanaged colours read it: the file's are linear light
export const shown = c => c.map(v => Math.pow(Math.max(v, 0), 1 / 2.2));
const GAIN = 1.3; // and a little lighter still: among the web's bright figures the models' colours stood dark

const ASK_EVERY = 20; // of the looks taken every 30 frames: one asking in about ten seconds

export function startProps() {
  const THREE = window.THREE;
  if (quality() !== 'high') return { on: () => false };
  let addons = null, built = null, made = [], frame = 0, done = new WeakSet(), have = false, waited = 0;
  const loader = () => (addons ||= Promise.all([import('./vendor/three-addons/0.187.0/loaders/GLTFLoader.js'), import('./vendor/three-addons/0.187.0/utils/BufferGeometryUtils.js')])
    .then(([gltf, utils]) => ({ gltf: new gltf.GLTFLoader(), merge: utils.mergeGeometries })));
  // a model as shapes by material, in its own frame: [{ geometry, material, tinted }] and its box
  const models = new Map(), fitted = new Map();
  const model = spec => {
    if (!models.has(spec.file)) {
      const url = window.desktop.asset('creatures', spec.file);
      if (!url) return Promise.resolve(null); // not kept: a pack fetched during this ride has it for the next
      models.set(spec.file, loader().then(({ gltf, merge }) => gltf.loadAsync(url).then(got => {
        got.scene.updateMatrixWorld(true);
        const by = new Map();
        got.scene.traverse(o => {
          if (!o.isMesh) return;
          const g = o.geometry.clone().applyMatrix4(o.matrixWorld);
          for (const name of Object.keys(g.attributes)) if (!['position', 'normal', 'uv'].includes(name)) g.deleteAttribute(name);
          if (!by.has(o.material)) by.set(o.material, []);
          by.get(o.material).push(g);
        });
        const box = new THREE.Box3(), parts = [...by].map(([m, shapes]) => {
          const geometry = shapes.length > 1 ? merge(shapes) : shapes[0], tinted = !!spec.tint && m.name === spec.tint;
          geometry.computeBoundingBox(); box.union(geometry.boundingBox);
          if (m.map) m.map.colorSpace = THREE.NoColorSpace;
          const [r, g, b] = tinted || m.map ? [1, 1, 1] : shown([m.color.r, m.color.g, m.color.b]).map(v => Math.min(1, v * GAIN));
          return { geometry, tinted, material: new THREE.MeshLambertMaterial({ color: new THREE.Color(r, g, b), map: m.map || null }) };
        });
        return { parts, box: { min: box.min.toArray(), max: box.max.toArray() } };
      })).catch(e => { console.warn(`props: ${spec.file}:`, e); return null; }));
    }
    return models.get(spec.file);
  };
  // the web's figures of a kind in one stretch: its meshes share their places; the one the web paints carries the colours
  function swap(w, chunk, kind) {
    const own = chunk.meshes.filter(m => m.isInstancedMesh && m.userData.kind === kind);
    if (!own.length) return;
    const specs = PROPS[kind], figure = new THREE.Box3();
    own.forEach(m => { m.geometry.computeBoundingBox(); figure.union(m.geometry.boundingBox); });
    const places = own[0], painted = own.find(m => m.instanceColor), shownNow = own[0].visible;
    Promise.all(specs.map(model)).then(got => {
      if (built !== w || got.some(g => !g) || !places.parent) return;
      const stands = [];
      got.forEach((one, which) => {
        const fit = fitOf({ min: figure.min.toArray(), max: figure.max.toArray() }, one.box), count = Math.ceil((places.count - which) / got.length);
        if (count <= 0) return;
        one.parts.forEach((part, k) => {
          // a kind's figure is one shape wherever it stands: its model fitted to it once, for every stretch of the road
          const key = `${kind}:${specs[which].file}:${k}`;
          if (!fitted.has(key)) fitted.set(key, part.geometry.clone().scale(fit.scale, fit.scale, fit.scale).translate(...fit.shift));
          const mesh = new THREE.InstancedMesh(fitted.get(key), part.material, count);
          for (let i = which, n = 0; i < places.count; i += got.length, n++) {
            mesh.instanceMatrix.array.set(places.instanceMatrix.array.subarray(16 * i, 16 * i + 16), 16 * n);
            if (part.tinted && painted) mesh.setColorAt(n, new THREE.Color().fromArray(painted.instanceColor.array, 3 * i));
          }
          mesh.name = 'kidsProps'; mesh.frustumCulled = false; mesh.castShadow = mesh.receiveShadow = true; mesh.visible = shownNow;
          places.parent.add(mesh); stands.push(mesh); made.push(mesh);
        });
      });
      chunk.meshes = chunk.meshes.filter(m => !own.includes(m)).concat(stands);
      own.forEach(m => { m.visible = false; });
    });
  }
  appHooks.frame.push(() => {
    if (built !== world) { built = world; made.splice(0).forEach(m => m.dispose()); done = new WeakSet(); }
    if (!world || !world.fair || frame++ % 30) return;
    const fresh = world.fair.chunks.filter(chunk => !done.has(chunk));
    if (!fresh.length) return;
    // the pack asked for as the dragons ask (desktop/page/dragons.js); without it the web's figures stay. Each asking
    // reads the pack's list from the disk: asked every ten seconds or so while a stretch waits -- a pack the dragons'
    // asking has fetched during the ride is taken up then, on the same world too -- and no more once it is there
    if (!have) { if (waited++ % ASK_EVERY) return; have = !!window.desktop.asset('creatures', PROPS.cupcake[0].file); if (!have) return; }
    for (const chunk of fresh) {
      done.add(chunk);
      for (const kind of new Set(chunk.meshes.map(m => m.userData.kind))) if (PROPS[kind]) swap(world, chunk, kind);
    }
  });
  return { on: () => true, count: () => made.length };
}
