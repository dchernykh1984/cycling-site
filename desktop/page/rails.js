// A mountain road's rails on high (issue #618, T045): the web's black and white beam (js/world.js addRails) shaded as
// a W-beam's two ridges, with a red reflector every 4 m as the maintainer's photos of the Cosmostation's rails show,
// and its posts in the map's colour (rails.posts) where it gives one -- else the web's grey. A route's rails by its data
// ("edges", js/roadside.js) the same way: in the two colours they are painted, or bare steel, their posts their own.
const PAINTED = ['#f2f2ee', '#1d1f22']; // a mountain road's, js/world.js addRails
const RAIL_TEX_M = 4; // one texture across 4 m: the web's 1 m stripes twice, one reflector

export function startRails() {
  if (quality() !== 'high') return;
  let built = null;
  const made = new Map(), beamOf = (c, sky, key = c.join() + (sky || '')) => made.get(key) || made.set(key, sky ? litFromAbove(beamMaterial(c)) : beamMaterial(c)).get(key); // js/world.js
  appHooks.frame.push(() => {
    if (built === world) return;
    built = world;
    const route = world && world.T.route, rails = route && (route.rails || (route.edges || []).some(e => e.k === 'rail') && {});
    if (!rails || !scenery) return;
    scenery.traverse(o => {
      if (o.isMesh && o.name === 'rails') o.material = beamOf(o.userData.rail || PAINTED, o.userData.sky);
      if (o.isInstancedMesh && o.name === 'railPosts' && rails.posts) o.material = new window.THREE.MeshLambertMaterial({ color: rails.posts });
    });
  });
}

function beamMaterial(colours) {
  const THREE = window.THREE;
  const tex = canvasTex(512, 64, (c, w, h) => {
    for (let k = 0; k < 4; k++) { c.fillStyle = colours[k % colours.length]; c.fillRect(k * w / 4, 0, w / 4, h); }
    // the two ridges lit, the groove between them and the folded edges in shade
    const g = c.createLinearGradient(0, 0, 0, h);
    [[0, .45], [.12, .05], [.27, 0], [.42, .18], [.5, .32], [.58, .18], [.73, 0], [.88, .05], [1, .45]].forEach(([v, a]) => g.addColorStop(v, `rgba(0,0,0,${a})`));
    c.fillStyle = g; c.fillRect(0, 0, w, h);
    if (colours.length < 2) return; // bare steel has none
    c.fillStyle = '#d72f4d'; c.beginPath(); // a reflector on the black stripe, on the groove
    const x = w * 3 / 8, y = h / 2; c.moveTo(x, y - 9); c.lineTo(x + 7, y); c.lineTo(x, y + 9); c.lineTo(x - 7, y); c.fill();
  });
  tex.wrapS = THREE.RepeatWrapping; tex.repeat.x = 2 / RAIL_TEX_M; // the web's u runs one per 2 m
  return new THREE.MeshPhongMaterial({ map: tex, side: THREE.DoubleSide, shininess: 30, specular: colours.length < 2 ? 0x5a5f63 : 0x2a2a2a });
}
