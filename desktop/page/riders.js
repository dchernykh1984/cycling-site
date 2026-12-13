// The riders on high (issue #618, FR-DSK-040, T049): near the camera a rider is a figure on a road bike -- a man's or a
// woman's, in the kit the page paints (js/riders.js: the jersey's, sleeves', shorts' and shins' pictures, laid on the
// figure as the page lays them on its own), its legs turning the cranks, its wheels rolling. The models are
// desktop/page/models/ (scripts/virtual_ride/build_bike.py and build_rider.py; their makers in CREDITS.txt). Further
// off, and below high, a rider is the page's own figure: a pack of many is drawn as light as before. So is a ghost
// or a rider away made before the models came, and a kit's thumbnail.
export const NEAR_M = 90, GEAR = 2.7;
// a race's number: how far up the back from its small to the neck's foot, how far out of it
const BIB_UP = 0.42, BIB_OUT = 0.1;
// The page's turn of the cranks (poseRider: at 0 the right foot is at the top) as the share of the figure's one turn
export const turnOf = phase => ((phase / (2 * Math.PI)) % 1 + 1) % 1;
// the cranks' angle about the bike's axle for a phase: the model's stand with the right pedal forward, a quarter on
export const crankAt = phase => phase - Math.PI / 2;
// what each of the models' materials is in a rider's colours (ch, js/kits.js): a colour, or the page's picture of it
export function paints(ch) {
  const skin = ch.skin, top = ch.sleeve || ch.a;
  return {
    frame: ch.bike, dark: 0x1c1f23, metal: 0xb9bec4, rim: ch.rim || 0xb9bec4, tyre: 0x151618,
    skin, jersey: 'jerseyTex', sleeve: ch.sleeveTex ? 'sleeveTex' : top, forearm: ch.longSleeve ? top : skin, glove: 0x1c1f23,
    thigh: ch.legBand || ch.legStripe || ch.legText || ch.lace ? 'legTex' : ch.bib || 0x16191d, shin: ch.sock ? 'shinTex' : skin, shoe: ch.shoe,
    helmet: ch.helmet, glass: ch.glass || 0x0d0f12, hair: ch.hairC || 0x3a2416,
  };
}
// what the code asks of the models by name (a model built anew with other names fails the test, not a ride): the
// bike's parts that turn, the bones a race's number is hung between
export const BIKE_PARTS = { crank: 'crank', pedals: ['pedalL', 'pedalR'], wheels: ['wheelRear', 'wheelFront'], seat: 'seat' }, BACK_BONES = ['lumbar1', 'neck1'];
// a figure's file says how far up its tube the bike's saddle goes for its legs (build_rider.py: a longer post comes with it)
export const SADDLE = 'saddle';
export const LIMB_TURN = 0.5; // how far round a limb its picture is turned on the model (see dressed)
const KIT_SCALE = 2; // the kit's pictures as fine as kits.js paints them
// The bike and the seat by the kind of bike a rider chose (the page's BIKE_TYPES; the maintainer, 2026-12-13: a bike
// for each type, the rider seated for it): [the bike's file, the seat]. A road bike's rider holds the hoods, an aero
// road bike's the drops, a time trial's lies on its bars, a flat bar's sits up. One who chose none -- every other
// rider of a ride, whose bike the page does not say -- rides the road bike.
// The third: how far its tyres stand taller than the road bike's, metres -- the bike and its rider lifted by as much,
// or a fat tyre ran sunk in the road (scripts/virtual_ride/build_bike.py KINDS: a tenth of the wheel by its tyre's share).
export const BIKES = {
  road: ['bike', 'hoods', 0], aero: ['bike_aero', 'drops', 0], tt: ['bike_tt', 'aero', 0], gravel: ['bike_gravel', 'hoods', 0.0085],
  hybrid: ['bike_hybrid', 'flat', 0.005], mtb: ['bike_mtb', 'flat', 0.024], fs: ['bike_fs', 'flat', 0.027],
};
export const looksOf = kind => BIKES[kind] || BIKES.road;
// a figure's file: the man's or the woman's, in a seat (the drops' are the first ones made, under their plain names)
export const figureFile = (female, seat) => `rider_${female ? 'f' : 'm'}${seat === 'drops' ? '' : `_${seat}`}`;

export function startRiders() {
  const THREE = window.THREE;
  if (quality() !== 'high' || typeof window.makeRider !== 'function') return { on: () => false };
  let ready = null, clone = null, fetched = null;
  const asked = {}, models = {}, pageMake = window.makeRider, pagePose = window.poseRider, pageBib = window.setBib, pageRemove = window.removeRiderModel, pageChar = window.setPlayerChar, pageThumb = window.kitThumb;
  let thumb = false, failed = false;
  Promise.all([import('./vendor/three-addons/0.187.0/loaders/GLTFLoader.js'), import('./vendor/three-addons/0.187.0/utils/SkeletonUtils.js')]).then(([gltf, skeletons]) => {
    clone = skeletons.clone;
    const loader = new gltf.GLTFLoader();
    // a file of the models, fetched once: a figure's pictures are canvases on the page, their top at the top -- the
    // models' own layout is glTF's, upside down to that
    fetched = file => (asked[file] ||= loader.loadAsync(new URL(`./models/${file}.glb`, import.meta.url).href).then(got => {
      if (file.startsWith('rider_')) got.scene.traverse(o => { if (o.isSkinnedMesh && o.geometry.attributes.uv) { const uv = o.geometry.attributes.uv; for (let i = 0; i < uv.count; i++) uv.setY(i, 1 - uv.getY(i)); } });
      models[file] = got;
    }));
    // the road bike and its riders first: every rider's until another kind's files have come
    const [bike, seat] = looksOf();
    return Promise.all([bike, figureFile(false, seat), figureFile(true, seat)].map(fetched));
  }).then(() => {
    ready = true;
    if (typeof playerAvatar !== 'undefined' && playerAvatar) setPlayerChar(settings.char); // the rider's own figure, made before the models came; the others at their next pose
  }).catch(e => console.error('riders: the models did not load', e));

  const finer = make => {
    const plain = window.canvasTex;
    window.canvasTex = (w, h, draw) => plain(w * KIT_SCALE, h * KIT_SCALE, g => { g.scale(KIT_SCALE, KIT_SCALE); draw(g, w, h); });
    try { return make(); } finally { window.canvasTex = plain; }
  };
  const dressed = (ch, made) => {
    const of = paints(ch);
    return name => {
      if (!made.has(name)) {
        const paint = of[name];
        if (typeof paint === 'string') {
          const map = finer(() => window[paint](ch)); map.wrapS = THREE.RepeatWrapping;
          // round a limb the model's picture begins at its front, the page's at its back, where its seam is hidden:
          // turned half way round, as the jersey's own picture already is (js/riders.js jerseyTex)
          if (paint !== 'jerseyTex') map.offset.x = LIMB_TURN;
          made.set(name, new THREE.MeshLambertMaterial({ map }));
        }
        else made.set(name, new THREE.MeshLambertMaterial({ color: paint != null ? paint : 0x888888 }));
      }
      return made.get(name);
    };
  };
  // the figure and its bike for a rider's colours, in the page's frame of a rider
  const real = ch => {
    // its kind of bike and the seat for it, once their files are here: asked for now, the road bike's meanwhile, and
    // the rider's own figure made anew when they come
    let [bikeFile, sits, taller] = looksOf(ch.bikeKind);
    if (!models[bikeFile] || !models[figureFile(ch.female, sits)]) {
      Promise.all([bikeFile, figureFile(ch.female, sits)].map(fetched)).then(() => {
        if (typeof playerAvatar !== 'undefined' && playerAvatar && playerAvatar.ch === ch) setPlayerChar(settings.char);
        // and the menu's turning figure, made of a character of its own: it kept the road bike (review, 2026-12-13)
        if (typeof prev !== 'undefined' && prev && prev.model && prev.model.ch === ch) setPreview(settings.char);
      }).catch(e => console.error('riders: a bike\'s models did not load', e));
      [bikeFile, sits, taller] = looksOf();
    }
    const made = new Map(), g = new THREE.Group(), material = dressed(ch, made), bike = models[bikeFile].scene.clone(true), who = models[figureFile(ch.female, sits)], figure = clone(who.scene);
    for (const part of [bike, figure]) part.traverse(o => { if (o.isMesh) { o.material = material(o.material.name); o.frustumCulled = !o.isSkinnedMesh; } });
    g.add(bike, figure); g.position.y = taller;
    // the saddle as high as this figure's legs ask: the bike's own stands for a rider far shorter
    const lift = figure.getObjectByName(SADDLE), seat = bike.getObjectByName(BIKE_PARTS.seat);
    if (lift && seat) seat.position.add(lift.position);
    const mixer = new THREE.AnimationMixer(figure), clip = who.animations[0];
    mixer.clipAction(clip).play(); mixer.setTime(0); g.updateMatrixWorld(true);
    // the small of the back, and the way out of it: where a race's number hangs (the torso keeps still as the legs turn)
    const bones = {}; figure.traverse(o => { if (o.isBone) bones[o.name.replace(/_\d+$/, '')] = o; });
    const low = bones[BACK_BONES[0]].getWorldPosition(new THREE.Vector3()), high = bones[BACK_BONES[1]].getWorldPosition(new THREE.Vector3());
    const spine = high.clone().sub(low).normalize(), out = new THREE.Vector3(0, spine.z, -spine.y);
    const named = name => bike.getObjectByName(name);
    return { g, mixer, made, figure, long: clip.duration, crank: named(BIKE_PARTS.crank), pedals: BIKE_PARTS.pedals.map(named).filter(Boolean), wheels: BIKE_PARTS.wheels.map(named).filter(Boolean),
      back: { at: low.lerp(high, BIB_UP).addScaledVector(out, BIB_OUT), out }, plates: [] };
  };
  // what a rider's model took of the graphics card, given back when the rider goes: its kit's pictures and colours,
  // its skeleton's own picture of bones (the shapes are every rider's, kept)
  const free = m => {
    m.mixer.stopAllAction(); m.mixer.uncacheRoot(m.figure);
    m.made.forEach(material => { if (material.map) material.map.dispose(); material.dispose(); });
    m.figure.traverse(o => { if (o.isSkinnedMesh) o.skeleton.dispose(); });
  };
  // The model put beside the page's figure of a rider: the figure under a group of its own, one of the two shown by
  // how near the camera is. A model that cannot be made -- a file built anew without what the code asks of it --
  // leaves the page's figure, said once.
  const upgrade = R => {
    if (failed) return;
    let model;
    try { model = real(R.ch); } catch (e) { failed = true; console.error('riders: the model could not be made, the page\'s figures stay', e); return; }
    const far = new THREE.Group(); [...R.g.children].forEach(o => far.add(o));
    R.g.add(far, model.g); far.visible = false;
    R.real = Object.assign(model, { far });
    if (R.bibPlate) hang(R); // a number given before the model came
  };
  window.makeRider = function (ch) {
    const R = pageMake.call(this, ch);
    if (ready && !thumb) upgrade(R);
    return R;
  };
  // a kit's thumbnail keeps the page's figure: it is drawn once by a renderer of its own and thrown away with its
  // shapes, which are every model's
  if (typeof pageThumb === 'function') window.kitThumb = function (...args) { thumb = true; try { return pageThumb.apply(this, args); } finally { thumb = false; } };
  if (typeof pageRemove === 'function') window.removeRiderModel = function (b) {
    const R = riderModels.get(b);
    pageRemove.call(this, b);
    if (R && R.real) free(R.real);
  };
  // the menu's turning figure changes with the kit chosen: the last one's model goes with it
  const pagePreview = window.setPreview;
  if (typeof pagePreview === 'function') window.setPreview = function (id) {
    const was = typeof prev !== 'undefined' && prev ? prev.model : null;
    const out = pagePreview.call(this, id);
    if (was && was.real && was !== prev.model) free(was.real);
    return out;
  };
  if (typeof pageChar === 'function') window.setPlayerChar = function (id) {
    const was = typeof playerAvatar !== 'undefined' ? playerAvatar : null;
    const out = pageChar.call(this, id);
    if (was && was.real && was !== playerAvatar) free(was.real);
    return out;
  };
  // whether the page has changed a rider's own figure's look -- a ghost's see-through, one away and grey: such a
  // rider keeps the page's figure, whose look the page goes on changing
  const changed = R => { let yes = false; R.g.traverse(o => { if (o.isMesh && (o.userData.own || (o.material && o.material.opacity < 1))) yes = true; }); return yes; };
  const at = new THREE.Vector3();
  window.poseRider = function (R, phase) {
    // a rider made before the models came gets its model now, once
    if (R && !R.real && ready && !R.asked && !thumb) { R.asked = true; if (!changed(R)) upgrade(R); }
    const m = R && R.real;
    if (!m) return pagePose.call(this, R, phase);
    // in another picture than the ride's -- the menu's turning figure -- always the model
    const near = !R.g.parent || R.g.parent !== scene || R.g.getWorldPosition(at).distanceTo(camera.position) < NEAR_M;
    m.g.visible = near; m.far.visible = !near;
    if (!near) return pagePose.call(this, R, phase);
    m.mixer.setTime(turnOf(phase) * m.long * 0.9999);
    const turn = crankAt(phase);
    if (m.crank) m.crank.rotation.x = turn;
    m.pedals.forEach(p => { p.rotation.x = -turn; }); // a pedal stays level under its foot
    m.wheels.forEach(w => { w.rotation.x = phase * GEAR; });
  };
  // a race's number on the model's back as on the page's figure's: one plate with each of the two
  const hang = R => {
    const m = R.real, plate = R.bibPlate, own = plate.clone();
    m.far.add(plate); // the page's, where the page put it: with the page's figure
    own.position.copy(m.back.at); own.lookAt(m.back.at.clone().add(m.back.out));
    m.g.add(own); m.plates.push(own);
  };
  window.setBib = function (model, bib) {
    const m = model && model.real;
    if (m) { m.plates.splice(0).forEach(p => p.parent && p.parent.remove(p)); if (model.bibPlate) model.g.add(model.bibPlate); } // the last one back where the page takes it from
    pageBib.call(this, model, bib);
    if (m && model.bibPlate) hang(model);
  };
  return { on: () => !!ready };
}
