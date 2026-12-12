// The road on medium and high (issue #618, FR-DSK-005, T042): the web's own markings and colours, over real
// asphalt's grain and cracks -- Poly Haven's Asphalt 02 (CC0) in its normals -- so a low sun, the headlight and the
// street lamps show its texture. The picture is the app's own (textures/): medium needs no pack (FR-DSK-062). On low
// the road is the web's.
const TILE_M = 3; // the asphalt photo's side on the road, metres
const ROADS = new Set(['road', 'onward']);

export function startSurfaces() {
  const THREE = window.THREE;
  if (quality() === 'low') return { on: () => false };
  const url = new URL('./textures/asphalt_nor.jpg', import.meta.url).href;
  // its copies made once it has loaded: a copy made before has no picture yet, and three said so on every frame
  let loaded = false;
  const normals = new THREE.TextureLoader().load(url, () => { loaded = true; });
  normals.wrapS = normals.wrapT = THREE.RepeatWrapping; normals.colorSpace = THREE.NoColorSpace; normals.anisotropy = 8;
  const done = new WeakSet();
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
  });
  return { on: () => on };
}
