// The frame on high (issue #618, FR-DSK-005, T047): the glow of the lights at night -- the lamps' heads, a kids'
// route's lanterns, the riders' headlights -- and the sun's shadows round the rider. Below high the frame is the page's
// own (js/loop.js).
// Only a light glows (the maintainer, 2026-12-14: white blots at night where the lamps and the headlight lit the road's
// lines and the pavement, half the sky blown at sunset): what marks itself a light in the frame's alpha (glow.js), never
// a lit surface, however bright -- and nothing until the glow of the sunset has gone.
import { GLOW_PASS, glowNight } from './glow.js';
import { UnrealBloomPass } from './vendor/three-addons/0.187.0/postprocessing/UnrealBloomPass.js';
import { SHADOW, between, casts, jumped, shadowMiddle } from './shadows.js';

const BLOOM = { strength: 0.6, radius: 0.4 };
export function startPost(sky) {
  const THREE = window.THREE;
  if (quality() !== 'high') return { on: () => false };
  const bloom = new UnrealBloomPass(new THREE.Vector2(rt.width, rt.height), 0, BLOOM.radius, 1); // its threshold unread: the lights mark themselves
  bloom.materialHighPassFilter = new THREE.ShaderMaterial({ uniforms: bloom.highPassUniforms, vertexShader: bloom.materialHighPassFilter.vertexShader, fragmentShader: GLOW_PASS });
  // the sun's shadows, cast within SHADOW.reach of the rider: the shadow's box follows them
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap; // three 0.187 has no soft one and drew this in its stead
  // three 0.187 takes what lies past one end of the shadows' box for lit (z > 1), not what lies past the other: with the depth
  // reversed (js/render.js) that is the far one, and at a low sun the land over 420 m behind the shadows' middle went black
  THREE.ShaderChunk.shadowmap_pars_fragment = THREE.ShaderChunk.shadowmap_pars_fragment.replaceAll('shadowCoord.z <= 1.0', 'shadowCoord.z >= 0.0 && shadowCoord.z <= 1.0');
  sun.castShadow = true; sun.shadow.mapSize.set(SHADOW.size, SHADOW.size); sun.shadow.bias = -0.0004 * 440 / (SHADOW.from * 2); sun.shadow.normalBias = 0.05; // as far off a caster, in metres, as when the light stood 220 m away
  Object.assign(sun.shadow.camera, { left: -SHADOW.reach, right: SHADOW.reach, top: SHADOW.reach, bottom: -SHADOW.reach, near: 1, far: SHADOW.from * 2 });
  sun.shadow.camera.updateProjectionMatrix(); scene.add(sun.target);
  let size = '', built = null, night = 0, prev = null, cur = null, setAt = 0, span = 1, anchor = null, anchoredAt = 0;
  const look = new THREE.Vector3(), lit = new THREE.Vector3();
  const shadowed = () => {
    if (!scenery) return;
    scenery.traverse(o => { if (o.isMesh && o.name !== 'sky' && o.name !== 'cirrus' && o.name !== 'lamps') { o.receiveShadow = true; o.castShadow = casts(o); } });
  };
  // and every rider's, as each figure is made -- the rider's own anew after a change of kit, the others as they come
  const cast = new WeakSet(), casting = g => {
    if (!g || cast.has(g)) return;
    cast.add(g); g.traverse(o => { if (o.isMesh) o.castShadow = true; });
  };
  appHooks.frame.push(() => {
    // a new scene, its own place's sun at once (review)
    if (built !== world) { built = world; shadowed(); cur = null; anchor = null; }
    casting(playerAvatar.g);
    bots.forEach(b => { const m = riderModels.get(b); if (m) casting(m.g); });
    const light = sky.light();
    night = glowNight(light);
    // the sun down, its shadows are not drawn at all: a whole shadow pass every frame of the night lit nothing
    sun.shadow.autoUpdate = !light || light.sun > 0;
    // the shadows' square ahead of the rider the way the camera looks, the sun's light going from the sky's last setting
    // to its newest a little a frame, one step behind it (shadows.js between): set in steps, the shadows jumped at each
    // round the rider in view: the one watched, else one's own (js/watch.js)
    const at = figureInView().g.position, sky1 = sky.sunDirection().toArray(), now = performance.now();
    const drawn = cur ? between(prev, cur, (now - setAt) / span) : null;
    if (!cur || jumped(cur, sky1)) { prev = cur = sky1; setAt = now; span = 1; }
    else if (sky1.some((v, k) => v !== cur[k])) { prev = drawn; cur = sky1; span = Math.max(250, now - setAt); setAt = now; }
    const from = between(prev, cur, (now - setAt) / span);
    // the grid counted from the rider a few seconds ago, put onto the grid as drawn: no edge moves at the change
    if (!anchor || drawn === null) { anchor = at.toArray(); anchoredAt = now; }
    // and at once when the rider is far from it -- started again further on, resumed mid-route: from kilometres off the
    // grid crept a fraction of a point every frame till the next move (review)
    else if (now - anchoredAt >= SHADOW.anchorMs || Math.hypot(at.x - anchor[0], at.z - anchor[2]) > SHADOW.reach) {
      anchor = shadowMiddle(at.toArray(), [0, 0, 1], from, SHADOW.reach, 0, SHADOW.size, anchor); anchoredAt = now;
    }
    const to = lit.fromArray(from);
    camera.getWorldDirection(look); look.y = 0; if (look.lengthSq() < 1e-6) look.set(0, 0, 1); look.normalize();
    sun.target.position.fromArray(shadowMiddle(at.toArray(), look.toArray(), from, SHADOW.reach, SHADOW.ahead, SHADOW.size, anchor));
    sun.position.copy(sun.target.position).addScaledVector(to, SHADOW.from);
  });
  appHooks.render = u => {
    if (`${rt.width}x${rt.height}` !== size) { size = `${rt.width}x${rt.height}`; bloom.setSize(rt.width, rt.height); }
    renderer.setRenderTarget(rt); renderer.render(scene, camera);
    if (night > 0.05) { bloom.strength = BLOOM.strength * night; bloom.render(renderer, null, rt, 0, false); }
    u.tD.value = rt.texture; renderer.setRenderTarget(null); renderer.render(postScene, postCam);
  };
  return { on: () => true, pass: () => bloom.materialHighPassFilter.fragmentShader };
}
