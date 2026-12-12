// The riders on high (issue #618, FR-DSK-040, T049): near the camera a rider is a figure on a road bike -- a man's or a
// woman's, in the kit the page paints (js/riders.js: the jersey's, sleeves', shorts' and shins' pictures, laid on the
// figure as the page lays them on its own), its legs turning the cranks, its wheels rolling. The models are
// desktop/page/models/ (scripts/virtual_ride/build_bike.py and build_rider.py; their makers in CREDITS.txt). Further
// off, and below high, a rider is the page's own figure: a pack of many is drawn as light as before.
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
const KIT_SCALE = 2; // the kit's pictures as fine as kits.js paints them
const FILES = { bike: 'bike', m: 'rider_m', f: 'rider_f' };

export function startRiders() {
  const THREE = window.THREE;
  if (quality() !== 'high' || typeof window.makeRider !== 'function') return { on: () => false };
  let ready = null, clone = null;
  const models = {}, pageMake = window.makeRider, pagePose = window.poseRider, pageBib = window.setBib;
  Promise.all([import('./vendor/three-addons/0.187.0/loaders/GLTFLoader.js'), import('./vendor/three-addons/0.187.0/utils/SkeletonUtils.js')]).then(([gltf, skeletons]) => {
    clone = skeletons.clone;
    const loader = new gltf.GLTFLoader();
    return Promise.all(Object.entries(FILES).map(([key, file]) => loader.loadAsync(new URL(`./models/${file}.glb`, import.meta.url).href).then(got => { models[key] = got; })));
  }).then(() => {
    // the page's pictures are canvases, their top at the top: the models' own layout is glTF's, upside down to that
    for (const key of ['m', 'f']) models[key].scene.traverse(o => { if (o.isSkinnedMesh && o.geometry.attributes.uv) { const uv = o.geometry.attributes.uv; for (let i = 0; i < uv.count; i++) uv.setY(i, 1 - uv.getY(i)); } });
    ready = true;
    if (typeof playerAvatar !== 'undefined' && playerAvatar) setPlayerChar(settings.char); // the rider's own figure, made before the models came
  }).catch(e => console.error('riders: the models did not load', e));

  const finer = make => {
    const plain = window.canvasTex;
    window.canvasTex = (w, h, draw) => plain(w * KIT_SCALE, h * KIT_SCALE, g => { g.scale(KIT_SCALE, KIT_SCALE); draw(g, w, h); });
    try { return make(); } finally { window.canvasTex = plain; }
  };
  const dressed = ch => {
    const made = new Map(), of = paints(ch);
    return name => {
      if (!made.has(name)) {
        const paint = of[name];
        if (typeof paint === 'string') { const map = finer(() => window[paint](ch)); map.wrapS = THREE.RepeatWrapping; made.set(name, new THREE.MeshLambertMaterial({ map })); }
        else made.set(name, new THREE.MeshLambertMaterial({ color: paint != null ? paint : 0x888888 }));
      }
      return made.get(name);
    };
  };
  // the figure and its bike for a rider's colours, in the page's frame of a rider
  const real = ch => {
    const g = new THREE.Group(), material = dressed(ch), bike = models.bike.scene.clone(true), who = models[ch.female ? 'f' : 'm'], figure = clone(who.scene);
    for (const part of [bike, figure]) part.traverse(o => { if (o.isMesh) { o.material = material(o.material.name); o.frustumCulled = !o.isSkinnedMesh; } });
    g.add(bike, figure);
    const mixer = new THREE.AnimationMixer(figure), clip = who.animations[0];
    mixer.clipAction(clip).play(); mixer.setTime(0); g.updateMatrixWorld(true);
    // the small of the back, and the way out of it: where a race's number hangs (the torso keeps still as the legs turn)
    const bones = {}; figure.traverse(o => { if (o.isBone) bones[o.name.replace(/_\d+$/, '')] = o; });
    const low = bones.lumbar1.getWorldPosition(new THREE.Vector3()), high = bones.neck1.getWorldPosition(new THREE.Vector3());
    const spine = high.clone().sub(low).normalize(), out = new THREE.Vector3(0, spine.z, -spine.y);
    const named = name => bike.getObjectByName(name);
    return { g, mixer, long: clip.duration, crank: named('crank'), pedals: [named('pedalL'), named('pedalR')].filter(Boolean), wheels: [named('wheelRear'), named('wheelFront')].filter(Boolean),
      back: { at: low.lerp(high, BIB_UP).addScaledVector(out, BIB_OUT), out }, plates: [] };
  };
  window.makeRider = function (ch) {
    const R = pageMake.call(this, ch);
    if (!ready) return R;
    // the page's figure under a group of its own, the model beside it: one of the two shown, by how near the camera is
    const far = new THREE.Group(); [...R.g.children].forEach(o => far.add(o));
    const model = real(ch);
    R.g.add(far, model.g); far.visible = false;
    R.real = Object.assign(model, { far });
    return R;
  };
  const at = new THREE.Vector3();
  window.poseRider = function (R, phase) {
    const m = R && R.real;
    if (!m) return pagePose.call(this, R, phase);
    // in another picture than the ride's -- the menu's turning figure, a kit's thumbnail -- always the model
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
  window.setBib = function (model, bib) {
    const m = model && model.real;
    if (m) { m.plates.splice(0).forEach(p => p.parent && p.parent.remove(p)); if (model.bibPlate) model.g.add(model.bibPlate); } // the last one back where the page takes it from
    pageBib.call(this, model, bib);
    const plate = model && model.bibPlate;
    if (!m || !plate) return;
    const own = plate.clone();
    m.far.add(plate); // the page's, where the page put it: with the page's figure
    own.position.copy(m.back.at); own.lookAt(m.back.at.clone().add(m.back.out));
    m.g.add(own); m.plates.push(own);
  };
  return { on: () => !!ready };
}
