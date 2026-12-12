// The road on high (issue #618, FR-DSK-040, T042): the web's own markings and colours, over real asphalt's grain and
// cracks -- Poly Haven's Asphalt 02 (CC0, the surfaces pack) in its normals -- so a low sun, the headlight and the
// street lamps show its texture. Without the pack, or below high, the road is the web's.
const TILE_M = 3; // the asphalt photo's side on the road, metres
const ROADS = new Set(['road', 'onward']);

export function startSurfaces() {
  const THREE = window.THREE, url = window.desktop.asset('surfaces', 'asphalt_nor.jpg');
  // without the pack: the road as the web draws it, and the pack fetched for the next ride (FR-DSK-062)
  if (!url) { if (quality() === 'high') window.desktop.fetchPacks(['surfaces']); return { on: () => false }; }
  const normals = new THREE.TextureLoader().load(url);
  normals.wrapS = normals.wrapT = THREE.RepeatWrapping; normals.colorSpace = THREE.NoColorSpace; normals.anisotropy = 8;
  const done = new WeakSet();
  let built = null, on = false;
  appHooks.frame.push(() => {
    if (built === world) return;
    built = world; on = false;
    if (!world || !world.T || quality() !== 'high' || !scenery) return;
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
