// The road on medium and high (issue #618, FR-DSK-005, T042): the web's own markings and colours, over real
// asphalt's grain and cracks -- Poly Haven's Asphalt 02 (CC0) in its normals -- so a low sun, the headlight and the
// street lamps show its texture. The picture is the app's own (textures/): medium needs no pack (FR-DSK-062). On low
// the road is the web's.
const TILE_M = 3; // the asphalt photo's side on the road, metres
const ROADS = new Set(['road', 'onward']), SHOULDERS = new Set(['shoulders', 'onward shoulders']);
// what has a shoulder's grain: a racetrack's grounds too (js/racetrack.js "grounds"), but for what is painted there
const grained = o => SHOULDERS.has(o.name) || (o.name === 'grounds' && !['green', 'blue', 'lawn'].includes(o.userData.of));
// The shoulders on medium and high: a photo's grain over the web's own colour -- a town's pavement paving stones,
// every other road's gravel, a kids' map's in each biome's colour (the maintainer, 2026-12-18: a shoulder was a strip
// of one colour) -- laid by the ground's own metres, so the shoulders of the roads going on, which have no texture
// coordinates, have it too. The photo's brightness alone, its mean DETAIL_MEAN: the shoulder keeps the web's colour,
// and no relief -- a pebble's shimmered on a long straight road at a low sun (the maintainer on Kyrbaltabay,
// 2026-12-12). Poly Haven's (CC0, desktop/CREDITS.txt), carried by the app; side: the photo's side on the ground; deep:
// how much of its shade is taken, all of it where not told.
export const DETAILS = { gravel: { file: 'shoulder_gravel.jpg', side: 2 }, pavers: { file: 'shoulder_pavers.jpg', side: 1.8 }, fine: { file: 'shoulder_gravel.jpg', side: 2, deep: .3 } };
export const DETAIL_MEAN = 0.8;
// which a route's shoulders have: a town's its pavement's, every other road's -- a mountain's, a steppe's, a kids'
// path's -- gravel (js/world.js: a town is no gorge and no steppe, a racetrack a steppe); a racetrack's are smooth
// asphalt's, a fine grain, and so is all its ground (`of`) but the pebbles and the yards
export const detailOf = (scenery, of) => (of === 'tarmac' || (scenery === 'racetrack' && !['gravel', 'paving'].includes(of)) ? 'fine' : of !== 'slabs' && ['gorge', 'steppe', 'racetrack'].includes(scenery) ? 'gravel' : 'pavers');
// how deep the asphalt's grain and cracks: an old road's, and a racetrack's, laid even and kept so
const ROUGH = 0.8, SMOOTH = 0.2;
// a shader's source with the detail: each point's place on the ground in the photo's sides, its colour -- vertex
// colours too, a biome's verge -- times the photo's shade there over its mean; null where three's shader has no place
// for it (its chunks renamed): the shoulder then keeps the web's colour rather than the frame failing
export function withDetail(vertex, fragment, side, deep = 1) {
  const v = '#include <begin_vertex>', f = '#include <color_fragment>';
  if (!vertex.includes(v) || !fragment.includes(f)) return null;
  return {
    vertex: 'varying vec2 vDetailAt;\n' + vertex.replace(v, `${v}\n  vDetailAt = (modelMatrix * vec4(transformed, 1.0)).xz / ${side.toFixed(3)};`),
    fragment: 'uniform sampler2D detailMap;\nvarying vec2 vDetailAt;\n' + fragment.replace(f, `${f}\n  diffuseColor.rgb *= mix(1.0, texture2D(detailMap, vDetailAt).r / ${DETAIL_MEAN.toFixed(3)}, ${deep.toFixed(3)});`),
  };
}

export function startSurfaces() {
  const THREE = window.THREE;
  if (quality() === 'low') return { on: () => false };
  const url = new URL('./textures/asphalt_nor.jpg', import.meta.url).href;
  // its copies made once it has loaded, and the shoulders' pictures with it: a copy made before has no picture yet --
  // three said so on every frame, and a shoulder drew black till its picture came (review, 2026-12-19)
  let waiting = 1 + Object.keys(DETAILS).length;
  const arrived = () => { waiting--; };
  const normals = new THREE.TextureLoader().load(url, arrived);
  normals.wrapS = normals.wrapT = THREE.RepeatWrapping; normals.colorSpace = THREE.NoColorSpace; normals.anisotropy = 8;
  const done = new WeakSet();
  const details = Object.fromEntries(Object.entries(DETAILS).map(([kind, { file }]) => {
    const t = new THREE.TextureLoader().load(new URL(`./textures/${file}`, import.meta.url).href, arrived);
    t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.NoColorSpace; t.anisotropy = renderer.capabilities.getMaxAnisotropy();
    return [kind, t];
  }));
  let built = null, on = false;
  appHooks.frame.push(() => {
    if (built === world || waiting) return;
    built = world; on = false;
    if (!world || !world.T || !scenery) return;
    // the ribbon's texture spans the road's width across and 9 m along (js/world.js ribbon)
    const across = (world.T.route.width || 8) / TILE_M, along = 9 / TILE_M;
    scenery.traverse(o => {
      if (!o.isMesh || !ROADS.has(o.name)) return;
      for (const m of Array.isArray(o.material) ? o.material : [o.material]) {
        if (done.has(m) || !m.isMeshLambertMaterial) continue;
        done.add(m);
        m.normalMap = normals.clone(); m.normalMap.repeat.set(across, along); m.normalScale.setScalar(world.T.route.scenery === 'racetrack' ? SMOOTH : ROUGH); m.needsUpdate = true;
        on = true;
      }
    });
    // every shoulder, the roads' going on too, on a copy of its material: the web shares one among its worlds' roads
    const detailed = new Map();
    scenery.traverse(o => {
      if (!o.isMesh || !grained(o) || Array.isArray(o.material) || !o.material.isMeshLambertMaterial || o.material.map) return;
      if (!detailed.has(o.material)) {
        const kind = detailOf(world.T.route.scenery, o.userData.of), { side, deep } = DETAILS[kind], copy = o.material.clone();
        copy.onBeforeCompile = shader => {
          const detail = withDetail(shader.vertexShader, shader.fragmentShader, side, deep);
          if (!detail) return;
          shader.uniforms.detailMap = { value: details[kind] };
          shader.vertexShader = detail.vertex; shader.fragmentShader = detail.fragment;
        };
        copy.customProgramCacheKey = () => `shoulder:${kind}`;
        detailed.set(o.material, copy);
      }
      o.material = detailed.get(o.material);
    });
  });
  return { on: () => on };
}
