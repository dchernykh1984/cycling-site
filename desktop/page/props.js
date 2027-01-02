// The kids' maps' things on high (issue #618, FR-DSK-040): where the creatures pack has a model of a thing the web
// draws from a few shapes -- a cupcake, a doughnut, an ice cream, a cactus, a palm, a mushroom (Quaternius's, CC0, as
// Poly Pizza gives them) -- that model stands where the web's figure stood, as large and turned as the web has it,
// shown and hidden with its stretch of the road as the web's are. What the web paints each one its own colour -- an
// icing, a scoop, a cap -- keeps that colour. Without the pack, and below high, the web's own.
// A thing's model: file; tint -- the material (or materials) that takes the colour the web paints each one; turn --
// [x, y, z] radians the model is turned by before it is set (one that lies in its file, or faces away); ground -- the
// web's figure measured from the ground up (one that is built into it: a teapot's foot, a house's); paint -- colours
// of its own for materials by name (a cottage as a gingerbread house); size -- how many times larger than the web's
// figure (a heap of small sweets in the place of one large one); sink -- the share of its height under the ground;
// plain -- its pictures left out, its shape alone; glow -- its painted part gives off its colour by night.
const QUARTER = Math.PI / 2;
import { BLOOMS } from './blooms.js';

export const PROPS = {
  cupcake: [{ file: 'cupcake.glb', tint: 'Pink' }],
  donut: [{ file: 'donut.glb', tint: 'PalePink' }],
  icecream: [{ file: 'icecream.glb', tint: 'White' }],
  cactus: [{ file: 'cactus.glb' }, { file: 'cactus-flowers.glb' }],
  palm: [{ file: 'palm.glb' }],
  mushroom: [{ file: 'mushroom.glb', tint: 'LightRed' }],
  giantmushroom: [{ file: 'mushroom.glb', tint: 'LightRed' }],
  // the Candy Kingdom's sweets (the maintainer, 2026-12-13: a model for each)
  lollipop: [{ file: 'lollipop-sprinkles.glb', tint: 'mat3' }, { file: 'lollipop-round.glb', tint: 'mat3' }],
  candycane: [{ file: 'candycane.glb' }],
  chocobar: [{ file: 'chocolate-bar.glb', tint: 'purple', turn: [0, 0, QUARTER] }],
  chocorock: [{ file: 'truffles.glb', size: 2 }],
  cottoncandy: [{ file: 'cottoncandy.glb', tint: '_crayfishdiffuse' }],
  marshmallow: [{ file: 'marshmallows.glb', size: 2.5 }],
  teapot: [{ file: 'teapot.glb', tint: '_crayfishdiffuse', ground: true }],
  teacup: [{ file: 'teacup.glb', tint: 'lambert5SG' }],
  milkshake: [{ file: 'milkshake.glb', tint: '02___Default' }],
  gingerhouse: [{ file: 'cottage.glb', ground: true, paint: { '02___Default': 0xb5733a, _crayfishdiffuse: 0xffffff, '03___Default': 0xfff1b8, '07___Default': 0xff6fa8 } }],
  // houses, and what stands by them
  cottage: [{ file: 'cottage.glb', tint: '02___Default', ground: true }],
  fence: [{ file: 'fence.glb' }],
  igloo: [{ file: 'igloo.glb' }],
  yurt: [{ file: 'hut.glb' }],
  pyramid: [{ file: 'pyramid.glb' }],
  tent: [{ file: 'tent.glb', tint: ['Green', 'LightGreen'] }],
  ruin: [{ file: 'tower.glb', ground: true, paint: { Tower: 0x8f877d, Tower_Dark: 0x6f675f } }], // its stone weathered light, as the web's ruin is
  banner: [{ file: 'banner.glb', tint: 'Main' }],
  snowman: [{ file: 'snowman.glb', turn: [-QUARTER, 0, 0] }],
  // stone, ice and what lies on the ground
  rock: [{ file: 'rock.glb', tint: 'Stone' }],
  redrock: [{ file: 'rock.glb', tint: 'Stone' }],
  boulder: [{ file: 'boulder.glb' }],
  // each its own colour, as the web paints them, and glowing by night (desktop/page/crystals.js): its file's picture
  // is one blue, so its shape alone is taken
  crystal: [{ file: 'crystal.glb', tint: 'Material.004', plain: true, glow: true }],
  iceberg: [{ file: 'iceberg-white.glb', size: 1.8, sink: 0.55 }], // its file has what is under the water too
  gold: [{ file: 'gold-ore.glb' }],
  egg: [{ file: 'egg.glb', tint: 'LightYellow' }],
  bones: [{ file: 'ribs.glb' }, { file: 'skull.glb' }],
  deadtree: [{ file: 'stump.glb' }, { file: 'stump-moss.glb' }],
  // what grows
  bush: [{ file: 'bush.glb' }],
  berries: [{ file: 'bush-berries.glb', tint: 'Berry' }],
  fern: [{ file: 'fern.glb' }],
  reed: [{ file: 'cattail.glb' }],
  wheat: [{ file: 'wheat.glb' }],
  jungleleaf: [{ file: 'leaf-plant.glb' }],
  sunflower: [{ file: 'sunflower.glb' }],
  dandelion: [{ file: 'dandelion.glb' }],
  daisy: [{ file: 'daisy.glb' }],
  clover: [{ file: 'clover.glb' }],
  // flowers made here, each its own colour (desktop/page/blooms.js): made: the maker's name
  tulip: [{ made: 'tulip' }],
  flower: [{ made: 'flower' }],
  lavender: [{ made: 'lavender' }],
  puff: [{ made: 'puff' }],
  bamboo: [{ made: 'bamboo' }],
  bigapple: [{ file: 'apple.glb' }],
};
// Of what the page's butterflies and bees fly over, the kinds whose model, set so (fitOf), stands taller than the web's
// figure, and how many times as tall: by the web's tops alone the Jungle's flew inside the leaves (review, 2027-01-02)
export const TALLER = { jungleleaf: 1.87, berries: 1.29, boulder: 1.6 };
// How a model is set in the place of the web's figure: as large as the figure's largest measure, its middle over the
// figure's, standing on what the figure stood on. Boxes are { min: [x, y, z], max: [x, y, z] }; returns the scale and
// the shift to give the model's points (scaled first).
export function fitOf(figure, model, size = 1) {
  const span = b => [0, 1, 2].map(k => b.max[k] - b.min[k]), scale = size * Math.max(...span(figure)) / Math.max(...span(model), 1e-9);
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
  appHooks.taller = TALLER;
  let addons = null, built = null, made = [], frame = 0, done = new WeakSet(), have = false, waited = 0;
  const loader = () => (addons ||= Promise.all([import('./vendor/three-addons/0.187.0/loaders/GLTFLoader.js'), import('./vendor/three-addons/0.187.0/utils/BufferGeometryUtils.js')])
    .then(([gltf, utils]) => ({ gltf: new gltf.GLTFLoader(), merge: utils.mergeGeometries })));
  // a model as shapes by material, in its own frame: [{ geometry, material, tinted }] and its box
  const models = new Map(), fitted = new Map();
  const model = spec => {
    const key = JSON.stringify(spec); // one file may be two things: a cottage, and a gingerbread house
    // a flower made here: its pieces joined by colour, the web's own colour on the pieces that have none
    if (spec.made && !models.has(key)) {
      models.set(key, loader().then(({ merge }) => {
        const by = new Map(), box = new THREE.Box3();
        for (const [g, colour] of BLOOMS[spec.made](THREE)) { if (!by.has(colour)) by.set(colour, []); by.get(colour).push(g.index ? g.toNonIndexed() : g); }
        const parts = [...by].map(([colour, shapes]) => {
          const geometry = merge(shapes); geometry.computeBoundingBox(); box.union(geometry.boundingBox);
          return { geometry, tinted: colour === null, material: new THREE.MeshLambertMaterial({ color: colour === null ? 0xffffff : colour, side: THREE.DoubleSide }) };
        });
        return { parts, box: { min: box.min.toArray(), max: box.max.toArray() } };
      }).catch(e => { console.warn(`props: ${spec.made}:`, e); return null; }));
    }
    if (!models.has(key)) {
      const url = window.desktop.asset('creatures', spec.file);
      if (!url) return Promise.resolve(null); // not kept: a pack fetched during this ride has it for the next
      models.set(key, loader().then(({ gltf, merge }) => gltf.loadAsync(url).then(got => {
        if (spec.turn) got.scene.rotation.set(...spec.turn);
        got.scene.updateMatrixWorld(true);
        const by = new Map();
        got.scene.traverse(o => {
          if (!o.isMesh) return;
          const g = o.geometry.clone().applyMatrix4(o.matrixWorld);
          for (const name of Object.keys(g.attributes)) if (!['position', 'normal', 'uv', 'color'].includes(name)) g.deleteAttribute(name);
          // a point's own colour is linear light too, three numbers of it kept
          if (g.attributes.color) { const c = g.attributes.color, own = new Float32Array(c.count * 3); for (let i = 0; i < c.count; i++) own.set(shown([c.getX(i), c.getY(i), c.getZ(i)]), 3 * i); g.setAttribute('color', new THREE.BufferAttribute(own, 3)); }
          if (!by.has(o.material)) by.set(o.material, []);
          by.get(o.material).push(g);
        });
        const box = new THREE.Box3(), parts = [...by].map(([m, shapes]) => {
          const geometry = shapes.length > 1 ? merge(shapes) : shapes[0], tinted = !!spec.tint && [].concat(spec.tint).includes(m.name);
          geometry.computeBoundingBox(); box.union(geometry.boundingBox);
          const map = spec.plain ? null : m.map;
          if (map) map.colorSpace = THREE.NoColorSpace;
          const painted = spec.paint && spec.paint[m.name];
          const colour = painted !== undefined ? new THREE.Color(painted) : new THREE.Color(...(tinted || map ? [1, 1, 1] : shown([m.color.r, m.color.g, m.color.b]).map(v => Math.min(1, v * GAIN))));
          // a leaf cut out of its picture stays cut out, seen from both its sides; a model without its own normals is faceted
          const cut = m.alphaTest || (m.transparent && map ? 0.5 : 0);
          const material = new THREE.MeshLambertMaterial({ color: colour, map: map || null, vertexColors: !!geometry.attributes.color, flatShading: !geometry.attributes.normal, alphaTest: cut, side: cut ? THREE.DoubleSide : THREE.FrontSide });
          // a crystal's own light, in the colour each one is painted: none by day, more as night falls
          if (spec.glow && tinted && window.appCrystals) window.appCrystals.lit(material);
          return { geometry, tinted, material };
        });
        return { parts, box: { min: box.min.toArray(), max: box.max.toArray() } };
      })).catch(e => { console.warn(`props: ${spec.file}:`, e); return null; }));
    }
    return models.get(key);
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
        const foot = figure.min.toArray();
        if (specs[which].ground) foot[1] = Math.max(foot[1], 0);
        const fit = fitOf({ min: foot, max: figure.max.toArray() }, one.box, specs[which].size);
        fit.shift[1] -= (specs[which].sink || 0) * (one.box.max[1] - one.box.min[1]) * fit.scale;
        const count = Math.ceil((places.count - which) / got.length);
        if (count <= 0) return;
        one.parts.forEach((part, k) => {
          // a kind's figure is one shape wherever it stands: its model fitted to it once, for every stretch of the road
          const key = `${kind}:${specs[which].file || specs[which].made}:${k}`;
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
