// The kids' maps' dragons and other animals on high (issue #618, FR-DSK-040, T040): animated models from the creatures pack
// (scripts/virtual_ride/creatures_pack.py) in place of the web's figures. The web moves each figure as it always has --
// its loops, its sleep, its walks, its eggs; the model rides inside it, sized to it, its animation chosen by what it
// does. The volcano's leader breathes the web's own fire, moved to its model's mouth. Without the pack, the web's own.

// what plays for each part a dragon has: a model, its clip, a stretch of it played to and fro, how fast, and whether
// its own travel is taken out (the European's flight flies off, the figure already flies)
export const PARTS = {
  leader: [{ file: 'flint-maw.glb', clip: 'Take 001', range: [4.3, 8.3], pingpong: true, speed: 2.6, head: 'Head' }],
  flyer: [{ file: 'flying-dragon.glb', clip: 'Take 001' }, { file: 'european-dragon.glb', clip: 'Fly', inPlace: true }],
  // sitting, a lying figure's length made it a giant: smaller than its figure (size)
  sleeper: [{ file: 'european-dragon.glb', clip: 'Idle Sit', speed: 0.6, size: 0.6 }],
  baby: [{ file: 'baby-dragon.glb', clip: 'Take 001' }],
};
// The kids' maps' other animals that have a model in the pack (Quaternius's, CC0, as Poly Pizza gives them): each kind
// its own part, its walk or its hop played as the web moves its figure; where a kind has several, they take
// turns. The rest keep the web's figures.
export const ANIMALS = {
  frog: [{ file: 'frog.glb', clip: 'FrogArmature|Frog_Jump' }],
  horse: [{ file: 'horse.glb', clip: 'Walk' }, { file: 'white-horse.glb', clip: 'Walk' }],
  zebra: [{ file: 'zebra.glb', clip: 'Armature|Walk' }],
};
Object.assign(PARTS, ANIMALS);
// which part a web animal plays: by its kind and what it does; null for one that keeps the web's figure
export function partOf(kind, move, leader) {
  if (kind === 'babydragon') return 'baby';
  if (ANIMALS[kind]) return kind;
  if (kind !== 'dragon') return null;
  return leader ? 'leader' : move === 'sleep' ? 'sleeper' : 'flyer';
}
const BABY_HOP = 0.08, NEAR_M = 250, FAR_EVERY = 4, LOOK_EVERY = 30; // a walking baby's bob, of its size; far ones posed every few frames

export function startDragons() {
  const THREE = window.THREE;
  if (quality() !== 'high') return;
  // the loader and the skeletons' copier fetched with the first model, on high alone, where the models are drawn
  let clone = null, addons = null;
  const loader = () => (addons ||= Promise.all([
    import('./vendor/three-addons/0.187.0/loaders/GLTFLoader.js'), import('./vendor/three-addons/0.187.0/utils/SkeletonUtils.js'),
  ]).then(([gltf, skeletons]) => { clone = skeletons.clone; return new gltf.GLTFLoader(); }));
  const loaded = new Map(), hidden = new THREE.MeshBasicMaterial({ visible: false });
  const load = file => {
    if (!loaded.has(file)) {
      const url = window.desktop.asset('creatures', file);
      // one the kept pack lacks is not remembered as missing: a newer pack fetched during this ride has it for the next
      if (!url) return Promise.resolve(null);
      // a file that fails leaves the web's figure, and says why
      loaded.set(file, loader().then(l => l.loadAsync(url)).then(lit).catch(e => { console.warn(`creatures: ${file}:`, e); return null; }));
    }
    return loaded.get(file);
  };
  // the scene's own lighting on them, as the page's creatures have it, and the page's colours read as they are
  const lit = gltf => {
    gltf.scene.updateMatrixWorld(true); // its bones where its file stands them: its bounds measured on them
    gltf.scene.traverse(o => {
      if (!o.isMesh) return;
      const m = o.material, keep = t => { if (t) t.colorSpace = THREE.NoColorSpace; return t || null; };
      o.material = new THREE.MeshPhongMaterial({
        map: keep(m.map), normalMap: keep(m.normalMap), emissiveMap: keep(m.emissiveMap), emissive: m.emissiveMap ? 0xffffff : 0x000000,
        color: m.color, side: m.side, shininess: 18, specular: new THREE.Color(0x222222), vertexColors: m.vertexColors, // a model painted point by point
        // a see-through part stays one: the baby's eyes' glass, made opaque, hid its eyes
        transparent: m.transparent, opacity: m.opacity, depthWrite: m.depthWrite, alphaTest: m.alphaTest,
      });
      o.castShadow = o.receiveShadow = true;
      // left out of a view, and of the shadows', it is not in: by a sphere twice its pose's in the file, since a moving
      // skin leaves those bounds -- drawn everywhere, the volcano's fell to 43 frames a second
      if (o.isSkinnedMesh) { o.computeBoundingSphere(); o.boundingSphere.radius *= 2; }
    });
    return gltf;
  };
  let built = null, riding = [], frame = 0, dressed = new WeakSet(), turns = {}, asked = false;
  appHooks.frame.push(dt => {
    if (built !== world) { built = world; riding = []; dressed = new WeakSet(); turns = {}; asked = false; }
    // the world's animals as they come: the web makes them through its first moments, a hatchling when its egg opens
    if (world && world.fair && frame % LOOK_EVERY === 0) dress(world);
    frame++;
    for (const r of riding) {
      if (!r.g.visible || !r.g.parent || (frame % FAR_EVERY && r.g.position.distanceTo(camera.position) > NEAR_M)) continue;
      if (r.baby) { // a baby walking bobs as it goes; standing, it looks round as its clip has it
        const moved = r.last ? Math.hypot(r.g.position.x - r.last.x, r.g.position.z - r.last.z) : 0;
        r.walk += moved; r.model.position.y = r.y0 + (moved > 1e-4 ? Math.abs(Math.sin(r.walk * 6)) * BABY_HOP * r.size : 0);
        r.last ||= {}; r.last.x = r.g.position.x; r.last.z = r.g.position.z;
      }
      r.mixer.update(dt * (frame % FAR_EVERY || r.g.position.distanceTo(camera.position) <= NEAR_M ? 1 : FAR_EVERY));
    }
  });

  // every dragon and animal of the world that has a model, and every baby its eggs hatch, each with its part's model
  // once it has loaded: those not yet dressed
  function dress(w) {
    const animals = w.fair.animals.map(a => ({ g: a.g, part: partOf(a.kind, a.move, a.leader), a }));
    const eggs = w.fair.eggs && w.fair.eggs.kind === 'babydragon' ? w.fair.eggs.babies.map(g => ({ g, part: 'baby', a: null })) : [];
    const cast = [...animals, ...eggs].filter(one => one.part && one.g && !dressed.has(one.g));
    if (!cast.length) return;
    // asked for on every ride here, as the surfaces' is: a computer without the pack, or with an older one, gets the
    // manifest's for the next ride; without one, this ride keeps the web's figures
    if (!asked) { asked = true; window.desktop.fetchPacks(['creatures']); }
    if (!window.desktop.asset('creatures', PARTS.baby[0].file)) return;
    for (const one of cast) {
      dressed.add(one.g);
      const choices = PARTS[one.part], spec = choices[(turns[one.part] = (turns[one.part] ?? -1) + 1) % choices.length]; // a part of several models: each of its animals the next one
      load(spec.file).then(gltf => { if (gltf && built === w) wear(one, spec, gltf); });
    }
  }

  function wear({ g, a }, spec, gltf) {
    const figure = box(g), model = clone(gltf.scene), wrap = new THREE.Group();
    wrap.add(model); model.updateMatrixWorld(true);
    const own = new THREE.Box3().setFromObject(model), size = own.getSize(new THREE.Vector3());
    const scale = (spec.size || 1) * (figure.max.z - figure.min.z) / Math.max(size.z, 1e-6); // as long as the web's figure, head to tail
    if (!(scale > 0 && Number.isFinite(scale))) return; // a model or a figure without a length: the web's figure stays
    wrap.scale.setScalar(scale);
    const mid = own.getCenter(new THREE.Vector3());
    model.position.set(-mid.x, -own.min.y, -mid.z); // its middle over the figure's, its feet on the figure's
    wrap.position.set((figure.min.x + figure.max.x) / 2, figure.min.y, (figure.min.z + figure.max.z) / 2);
    g.traverse(o => { if (o.isMesh && !o.userData.dragonModel && !inFire(o, a)) o.material = hidden; });
    model.traverse(o => { o.userData.dragonModel = true; });
    g.add(wrap); g.updateMatrixWorld(true);
    // its mouth found as it stands bound, before any clip moves its bones
    if (a && a.fire && spec.head) breathe(a, model, spec.head, g);
    const mixer = new THREE.AnimationMixer(model), clip = clipOf(gltf, spec), action = mixer.clipAction(clip);
    if (spec.pingpong) action.setLoop(THREE.LoopPingPong, Infinity);
    action.timeScale = spec.speed || 1; action.play();
    mixer.setTime(((a ? a.ph : 0) * 7.3) % clip.duration); // each its own moment: a flock flapped as one
    riding.push({ g, mixer, model, baby: !a || a.kind === 'babydragon', y0: model.position.y, walk: 0, last: null, size: size.y });
  }

  // the clip a part plays: its stretch to and fro, or its travel taken out
  function clipOf(gltf, spec) {
    let clip = gltf.animations.find(c => c.name === spec.clip) || gltf.animations[0];
    if (spec.range) clip = THREE.AnimationUtils.subclip(clip, `${clip.name}-${spec.range}`, Math.round(spec.range[0] * 30), Math.round(spec.range[1] * 30), 30);
    if (spec.inPlace) {
      const roots = new Set(); gltf.scene.traverse(o => { if (o.isBone && !(o.parent && o.parent.isBone)) roots.add(o.name); });
      clip = clip.clone(); clip.tracks = clip.tracks.filter(t => !(t.name.endsWith('.position') && roots.has(t.name.slice(0, -'.position'.length))));
    }
    return clip;
  }

  // the web's figure's bounds in its own frame: its meshes as they stand, the fire and the Zs left out
  function box(g) {
    const keep = { p: g.position.clone(), q: g.quaternion.clone(), s: g.scale.clone() };
    g.position.set(0, 0, 0); g.quaternion.identity(); g.scale.set(1, 1, 1); g.updateMatrixWorld(true);
    const b = new THREE.Box3();
    g.traverse(o => { if (o.isMesh && !o.isSprite && o.name !== 'fire' && !(o.parent && o.parent.name === 'fire')) b.expandByObject(o); });
    g.position.copy(keep.p); g.quaternion.copy(keep.q); g.scale.copy(keep.s); g.updateMatrixWorld(true);
    return b;
  }
  const inFire = (o, a) => { for (let p = o; p; p = p.parent) if (p.name === 'fire' || (a && p === a.fire)) return true; return false; };

  // the leader's fire out of its model's mouth: the foremost point of what its head bone carries, the flame along the
  // head's way and as long as the web's (its tick scales the fire; a group between keeps the model's scale off it)
  function breathe(a, model, headName, g) {
    // a bone whose name begins so: Flint Maw's file has an empty node named Head beside its bone Head_06
    let head = null; model.traverse(o => { if (!head && o.isBone && o.name.startsWith(headName)) head = o; });
    if (!head) return;
    model.updateMatrixWorld(true);
    const mouth = foremost(model, head) || head.getWorldPosition(new THREE.Vector3());
    const local = head.worldToLocal(mouth.clone()), hold = new THREE.Group();
    hold.position.copy(local);
    hold.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), local.clone().normalize());
    const headScale = head.getWorldScale(new THREE.Vector3()).x, figureScale = g.getWorldScale(new THREE.Vector3()).x;
    hold.scale.setScalar(figureScale / headScale);
    head.add(hold); hold.add(a.fire); a.fire.position.set(0, 0, 0);
  }
  // the vertex furthest forward (+z, the model's own front) of those mostly carried by the bone, where its skin puts
  // it now, in world space
  function foremost(model, bone) {
    let best = null, front = -Infinity; const v = new THREE.Vector3();
    model.traverse(o => {
      if (!o.isSkinnedMesh) return;
      const at = o.skeleton.bones.indexOf(bone), p = o.geometry.attributes.position, si = o.geometry.attributes.skinIndex, sw = o.geometry.attributes.skinWeight;
      if (at < 0 || !si) return;
      for (let i = 0; i < p.count; i++) {
        let w = 0; for (let k = 0; k < 4; k++) if (si.getComponent(i, k) === at) w += sw.getComponent(i, k);
        if (w < 0.5) continue;
        v.fromBufferAttribute(p, i); o.applyBoneTransform(i, v); v.applyMatrix4(o.matrixWorld);
        const z = model.worldToLocal(v.clone()).z;
        if (z > front) { front = z; best = v.clone(); }
      }
    });
    return best;
  }
}
