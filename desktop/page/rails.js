// A mountain road's rails on high (issue #618, T045): the web's white and black beam (js/world.js addRails) shaded as
// a W-beam's two ridges, with a red reflector every 4 m as the maintainer's photos of the Cosmostation's rails show,
// and its posts in the map's colour (rails.posts) where it gives one -- else the web's grey. A route's rails by its data
// ("edges", js/roadside.js) the same way: in the two colours they are painted, or bare steel, their posts their own.
const RAIL_TEX_M = 12, REFLECTOR_M = 4; // one texture across 12 m: turns of the paint, 3 m or 2 m each, and reflectors both come out whole

export function startRails() {
  if (quality() !== 'high') return;
  let built = null;
  const made = new Map(), beamOf = ({ rail, stripes, sky }, key = [...rail, ...stripes, !!sky].join()) => made.get(key) || made.set(key, sky ? litFromAbove(beamMaterial(rail, stripes)) : beamMaterial(rail, stripes)).get(key); // js/world.js
  // a beam lit by the sky has its normals up, and the shadows' normalBias (post.js) moves it along its own sheet, not off
  // it: with the sun near the road's line it shaded itself in teeth (review). Its shadow is cast from a little behind it
  const behind = new window.THREE.MeshDepthMaterial({ polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 4 });
  appHooks.frame.push(() => {
    if (built === world) return;
    built = world;
    const route = world && world.T.route, rails = route && (route.rails || (route.edges || []).some(e => e.k === 'rail') && {});
    if (!rails || !scenery) return;
    scenery.traverse(o => {
      if (o.isMesh && o.name === 'rails') { o.material = beamOf(o.userData); if (o.userData.sky) o.customDepthMaterial = behind; }
      if (o.isInstancedMesh && o.name === 'railPosts' && rails.posts) o.material = new window.THREE.MeshLambertMaterial({ color: rails.posts });
    });
  });
}

function beamMaterial(colours, stripes) {
  const THREE = window.THREE, turn = stripes[0] + stripes[1];
  const tex = canvasTex(1536, 64, (c, w, h) => {
    const m = w / RAIL_TEX_M;
    for (let x = 0; x < RAIL_TEX_M; x += turn) stripes.forEach((long, k) => { c.fillStyle = colours[k % colours.length]; c.fillRect((x + k * stripes[0]) * m, 0, long * m, h); });
    // the two ridges lit, the groove between them and the folded edges in shade
    const g = c.createLinearGradient(0, 0, 0, h);
    [[0, .45], [.12, .05], [.27, 0], [.42, .18], [.5, .32], [.58, .18], [.73, 0], [.88, .05], [1, .45]].forEach(([v, a]) => g.addColorStop(v, `rgba(0,0,0,${a})`));
    c.fillStyle = g; c.fillRect(0, 0, w, h);
    if (colours.length < 2) return; // bare steel has none
    c.fillStyle = '#d72f4d'; // the reflectors, on the groove
    for (let x = m / 2, y = h / 2; x < w; x += REFLECTOR_M * m) { c.beginPath(); c.moveTo(x, y - 9); c.lineTo(x + 7, y); c.lineTo(x, y + 9); c.lineTo(x - 7, y); c.fill(); }
  });
  tex.wrapS = THREE.RepeatWrapping; tex.repeat.x = turn / RAIL_TEX_M; // the web's u runs one per turn of the paint
  return new THREE.MeshPhongMaterial({ map: tex, side: THREE.DoubleSide, shininess: 30, specular: colours.length < 2 ? 0x5a5f63 : 0 }); // paint is matt: a low sun turned its black grey
}
