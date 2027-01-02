// The kids' maps' creatures on the higher presets (issue #618, FR-DSK-040, T040): the web's own animals, dragons and
// plants, their round shapes cut finer (appHooks.detail: medium twice, high three times the web's) and, on high, lit with
// a soft sheen; their behaviour -- the leader's fire included -- is the page's own.
const DETAIL = { low: 1, medium: 2, high: 3 };

// The land itself takes no sheen: glossed with the creatures, the fire fields' bare ground shone like a wet floor
// (the maintainer, 2026-12-13). Its surface is desktop/page/ground.js's.
export const MATTE = new Set(['land', 'relief', 'fills', 'shoulders', 'onward shoulders', 'roadBanks', 'side banks']);
export function startCreatures() {
  const THREE = window.THREE;
  appHooks.detail = DETAIL[quality()] || 1;
  if (quality() !== 'high') return;
  const sheen = new WeakMap(); // a lit material of the kids' world, and its glossier twin -- gone with its world
  let built = null;
  appHooks.frame.push(() => {
    if (built === world) return;
    built = world;
    if (!world || !world.fair || !scenery) return;
    scenery.traverse(o => {
      if (!o.isMesh || MATTE.has(o.name) || !o.material || !o.material.isMeshLambertMaterial || !o.material.vertexColors) return;
      if (!sheen.has(o.material)) {
        sheen.set(o.material, new THREE.MeshPhongMaterial({ vertexColors: true, side: o.material.side, shininess: 22, specular: new THREE.Color(0x2a2a2a) }));
      }
      o.material = sheen.get(o.material);
    });
  });
}
