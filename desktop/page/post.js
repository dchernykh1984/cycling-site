// The frame on high (issue #618, FR-DSK-005, T047): the glow of the lights at night -- the lamps' heads, a kids'
// route's lanterns, what burns near white -- and the sun's shadows round the rider. Below high the frame is the page's
// own (js/loop.js).
// Only a light glows (the maintainer, 2026-12-14: white blots at night where the lamps and the headlight lit the road's
// lines and the pavement, half the sky blown at sunset): what marks itself a light in the frame's alpha (glow.js), or
// what is near white; a lit surface does not, however bright -- and nothing glows until the glow of the sunset has gone.
import { glowNight } from './glow.js';
import { UnrealBloomPass } from './vendor/three-addons/0.187.0/postprocessing/UnrealBloomPass.js';
import { SHADOW, shadowMiddle } from './shadows.js';

const BLOOM = { strength: 0.6, radius: 0.4, threshold: 0.92, soft: 0.08 };
// what of a pixel glows: the share its light marked (1 - its alpha), or its share of being near white
const GLOW_PASS = `uniform sampler2D tDiffuse; uniform float luminosityThreshold, smoothWidth; varying vec2 vUv;
void main() {
  vec4 texel = texture2D(tDiffuse, vUv);
  float white = smoothstep(luminosityThreshold, luminosityThreshold + smoothWidth, dot(texel.rgb, vec3(0.2126, 0.7152, 0.0722)));
  gl_FragColor = vec4(texel.rgb * max(1.0 - texel.a, white), 1.0);
}`;
export function startPost(sky) {
  const THREE = window.THREE;
  if (quality() !== 'high') return { on: () => false };
  const bloom = new UnrealBloomPass(new THREE.Vector2(rt.width, rt.height), 0, BLOOM.radius, BLOOM.threshold);
  bloom.highPassUniforms.smoothWidth.value = BLOOM.soft;
  bloom.materialHighPassFilter = new THREE.ShaderMaterial({ uniforms: bloom.highPassUniforms, vertexShader: bloom.materialHighPassFilter.vertexShader, fragmentShader: GLOW_PASS });
  // the sun's shadows, cast within SHADOW.reach of the rider: the shadow's box follows them
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap; // three 0.187 has no soft one and drew this in its stead
  sun.castShadow = true; sun.shadow.mapSize.set(SHADOW.size, SHADOW.size); sun.shadow.bias = -0.0004 * 440 / (SHADOW.from * 2); sun.shadow.normalBias = 0.05; // as far off a caster, in metres, as when the light stood 220 m away
  Object.assign(sun.shadow.camera, { left: -SHADOW.reach, right: SHADOW.reach, top: SHADOW.reach, bottom: -SHADOW.reach, near: 1, far: SHADOW.from * 2 });
  sun.shadow.camera.updateProjectionMatrix(); scene.add(sun.target);
  let size = '', built = null, night = 0;
  const look = new THREE.Vector3();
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
    if (built !== world) { built = world; shadowed(); }
    casting(playerAvatar.g);
    bots.forEach(b => { const m = riderModels.get(b); if (m) casting(m.g); });
    const light = sky.light();
    night = glowNight(light);
    // the sun down, its shadows are not drawn at all: a whole shadow pass every frame of the night lit nothing
    sun.shadow.autoUpdate = !light || light.sun > 0;
    // the shadows' square ahead of the rider the way the camera looks, the sun's light from where it truly is
    const at = playerAvatar.g.position, to = sky.sunDirection();
    camera.getWorldDirection(look); look.y = 0; if (look.lengthSq() < 1e-6) look.set(0, 0, 1); look.normalize();
    sun.target.position.fromArray(shadowMiddle(at.toArray(), look.toArray(), to.toArray()));
    sun.position.copy(sun.target.position).addScaledVector(to, SHADOW.from);
  });
  appHooks.render = u => {
    if (`${rt.width}x${rt.height}` !== size) { size = `${rt.width}x${rt.height}`; bloom.setSize(rt.width, rt.height); }
    renderer.setRenderTarget(rt); renderer.render(scene, camera);
    if (night > 0.05) { bloom.strength = BLOOM.strength * night; bloom.render(renderer, null, rt, 0, false); }
    u.tD.value = rt.texture; renderer.setRenderTarget(null); renderer.render(postScene, postCam);
  };
  return { on: () => true };
}
