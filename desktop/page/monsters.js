// The two giants of the Sea of Monsters on high (ticket 814): models of their own (models/, made by
// scripts/virtual_ride/build_monsters.py from the web's own table of their shapes) in place of the web's lighter figures
// (trainer/static/trainer/virtual-ride/fairy/monsters.js). The web moves the figure's parts by the ride's time; each of
// the model's meshes hangs in the part of its name, so it swims, crawls and leaps as the web's does.

export const MODELS = { sea: { file: 'sea_monster.glb', shine: 45, gloss: 0x3a4a50 }, land: { file: 'land_eater.glb', shine: 8, gloss: 0x1c1610 } };

// A figure dressed in its model: the web's own shapes out of sight, the model's in their places, the right leg the left
// one mirrored; what it throws up round it and its lights stay as they are
export function dressed(THREE, figure, model, { shine, gloss }) {
  const { parts } = figure.userData, material = new THREE.MeshPhongMaterial({ vertexColors: true, shininess: shine, specular: gloss });
  for (const part of Object.values(parts)) part.children.forEach(o => { if (o.isMesh && !o.material.isMeshBasicMaterial) o.visible = false; });
  const meshes = [];
  model.traverse(o => { if (o.isMesh) meshes.push(o); });
  for (const { name, geometry } of meshes) {
    for (const to of name === 'legL' ? ['legL', 'legR'] : [name]) {
      const mesh = new THREE.Mesh(geometry, material);
      if (to === 'legR') mesh.scale.x = -1;
      mesh.castShadow = mesh.receiveShadow = true;
      parts[to].add(mesh);
    }
  }
  return figure;
}

// On high, the models worn by a route's monsters, the web's figures until they have come: each file asked for with the
// first route that has its monster
export function startMonsters() {
  const THREE = window.THREE;
  if (quality() !== 'high') return;
  const models = {};
  const model = kind => (models[kind] ||= import('./vendor/three-addons/0.187.0/loaders/GLTFLoader.js')
    .then(({ GLTFLoader }) => new GLTFLoader().loadAsync(new URL(`./models/${MODELS[kind].file}`, import.meta.url).href))
    .then(gltf => gltf.scene).catch(e => { console.warn(`the ${kind} monster's model:`, e); return null; }));
  // the bridge's flags are lit by the sky, their normals up, and shaded themselves in teeth, as a rail's beam did
  // (rails.js); so did the serpentine's cliffs where the sun only skims them, the wider the soft edge of a shadow (review)
  const behind = f => new THREE.MeshDepthMaterial({ polygonOffset: true, polygonOffsetFactor: f, polygonOffsetUnits: 4 });
  const cast = { bridge: behind(1), land: behind(4), 'land near': behind(4) };
  let built = null;
  appHooks.frame.push(() => {
    if (built === world) return;
    const here = built = world;
    if (!here || !here.fair || !here.fair.monsters) return;
    scenery.traverse(o => { if (o.isMesh && cast[o.name]) o.customDepthMaterial = cast[o.name]; });
    for (const kind of Object.keys(MODELS)) {
      const figure = scenery.getObjectByName(`${kind} monster`);
      if (figure) model(kind).then(scene => { if (scene && built === here) dressed(THREE, figure, scene, MODELS[kind]); });
    }
  });
}
