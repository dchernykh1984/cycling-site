// The frame on high (issue #618, FR-DSK-005, T047): the glow of the lights at night -- the lamps' heads, a kids'
// route's lanterns, the riders' headlights -- and the sun's shadows round the rider. Below high the frame is the page's
// own (js/loop.js).
// Only a light glows (the maintainer, 2026-12-14: white blots at night where the lamps and the headlight lit the road's
// lines and the pavement, half the sky blown at sunset): what marks itself a light in the frame's alpha (glow.js), never
// a lit surface, however bright -- and nothing until the glow of the sunset has gone.
import { GLOW_PASS, glowNight } from './glow.js';
import { UnrealBloomPass } from './vendor/three-addons/0.187.0/postprocessing/UnrealBloomPass.js';
import { SHADOW, glide, heldSun, shadowMiddle } from './shadows.js';

const BLOOM = { strength: 0.6, radius: 0.4 };
export function startPost(sky) {
  const THREE = window.THREE;
  if (quality() !== 'high') return { on: () => false };
  const bloom = new UnrealBloomPass(new THREE.Vector2(rt.width, rt.height), 0, BLOOM.radius, 1); // its threshold unread: the lights mark themselves
  bloom.materialHighPassFilter = new THREE.ShaderMaterial({ uniforms: bloom.highPassUniforms, vertexShader: bloom.materialHighPassFilter.vertexShader, fragmentShader: GLOW_PASS });
  // the sun's shadows, cast within SHADOW.reach of the rider: the shadow's box follows them
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap; // three 0.187 has no soft one and drew this in its stead
  sun.castShadow = true; sun.shadow.mapSize.set(SHADOW.size, SHADOW.size); sun.shadow.bias = -0.0004 * 440 / (SHADOW.from * 2); sun.shadow.normalBias = 0.05; // as far off a caster, in metres, as when the light stood 220 m away
  Object.assign(sun.shadow.camera, { left: -SHADOW.reach, right: SHADOW.reach, top: SHADOW.reach, bottom: -SHADOW.reach, near: 1, far: SHADOW.from * 2 });
  sun.shadow.camera.updateProjectionMatrix(); scene.add(sun.target);
  let size = '', built = null, night = 0, held = null, gone = null, since = 0, anchor = [0, 0, 0];
  const look = new THREE.Vector3(), lit = new THREE.Vector3();
  // the world's: everything but the road casts -- the land too, on purpose: a hill's shade at a low sun
  const shadowed = () => {
    if (!scenery) return;
    scenery.traverse(o => { if (o.isMesh && o.name !== 'sky' && o.name !== 'cirrus' && o.name !== 'lamps') { o.receiveShadow = true; o.castShadow = o.name !== 'road'; } });
  };
  // and every rider's, as each figure is made -- the rider's own anew after a change of kit, the others as they come
  const cast = new WeakSet(), casting = g => {
    if (!g || cast.has(g)) return;
    cast.add(g); g.traverse(o => { if (o.isMesh) o.castShadow = true; });
  };
  appHooks.frame.push(() => {
    // a new scene, its own place's sun at once: no glide from the last ride's place (review)
    if (built !== world) { built = world; shadowed(); held = null; gone = null; }
    casting(playerAvatar.g);
    bots.forEach(b => { const m = riderModels.get(b); if (m) casting(m.g); });
    const light = sky.light();
    night = glowNight(light);
    // the sun down, its shadows are not drawn at all: a whole shadow pass every frame of the night lit nothing
    sun.shadow.autoUpdate = !light || light.sun > 0;
    // the shadows' square ahead of the rider the way the camera looks, the sun's light from where it stands -- held till
    // it has turned a degree, or the shadows jump each time the sky sets it (shadows.js heldSun)
    // and let go, the light glides to the new one over a few seconds from where it is drawn (shadows.js glide), the
    // shadows' grid counted from the rider where it was let go (shadowMiddle's anchor)
    const at = playerAvatar.g.position, next = heldSun(held, sky.sunDirection().toArray()), now = performance.now();
    if (next !== held) {
      const drawn = gone ? glide(gone, held, (now - since) / SHADOW.glideMs) : held;
      // the new anchor the rider put onto the grid drawn this frame: taken raw, it moved every edge once (review)
      anchor = drawn ? shadowMiddle(at.toArray(), [0, 0, 1], drawn, SHADOW.reach, 0, SHADOW.size, anchor) : at.toArray();
      gone = drawn; held = next; since = now;
    }
    const from = gone ? glide(gone, held, (now - since) / SHADOW.glideMs) : held;
    if (gone && now - since >= SHADOW.glideMs) gone = null;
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
