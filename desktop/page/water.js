// Water on high (issue #618, FR-DSK-040, T044): the maps' rivers, lakes and ponds where the web draws them, as water --
// ripples running over it, the sky's own colours in it by the angle it is seen at, the sun's glint and, when the sun is
// low, its long warm road across the water -- the sky's uniforms shared, so a dusk's water is dusky and a night's dark.
// A lake keeps its own colour in its depth (Big Almaty Lake's turquoise), a kids' map's river its own (chocolate stays
// chocolate, and shines), and a kids' pond gets the sky's mirror laid over what floats in it. Below high it is the web's.
import { FAR_SUN_UNIFORMS, FIELD_GLSL } from './farsun.js';
export const DEEP = 0x1c333d, THICK_GLOSS = 0.45;
// a river's own colour: the mean of its painted points, 0 to 1 each
export function meanColour(colours) {
  const sum = [0, 0, 0], n = colours.length / 3;
  for (let i = 0; i < colours.length; i += 3) for (let k = 0; k < 3; k++) sum[k] += colours[i + k];
  return n ? sum.map(v => v / n) : [0, 0, 0];
}
export function startWater(appSky) {
  const THREE = window.THREE;
  if (quality() !== 'high') return { on: () => false };
  const shared = {
    top: sky.material.uniforms.top, hor: sky.material.uniforms.hor, sunDir: { value: new THREE.Vector3() }, sunCol: { value: new THREE.Color(1, 0.95, 0.82) },
    sunUp: { value: 1 }, dayLight: { value: 1 }, time: { value: 0 }, fogCol: { value: scene.fog.color }, fogDensity: { value: scene.fog.density },
  };
  // a water of its own depth's colour; mirror: the sky's reflection alone, see-through, laid over a pond
  // gloss: how much of the sky it takes -- water all of it, a kids' river of chocolate or lava under half
  // sea: its mesh's own colours by its depth ('near', js/land.js addSea), or the open sea past them, seen through the far
  // range's haze ('far')
  const made = new Map(), surface = (deep, mirror = false, gloss = 1, sea = '') => {
    const key = (mirror ? 'm' : 'w') + deep + '/' + gloss + sea;
    if (!made.has(key)) made.set(key, new THREE.ShaderMaterial({
    uniforms: { ...shared, ...FAR_SUN_UNIFORMS, deep: { value: new THREE.Color(deep) }, mirror: { value: mirror ? 1 : 0 }, gloss: { value: gloss } }, side: THREE.DoubleSide, transparent: mirror, depthWrite: !mirror, vertexColors: sea === 'near',
    // where the page's depth is logarithmic (js/render.js) a shader writes its own: without these chunks the land hides the water everywhere there
    vertexShader: [
      '#include <common>', '#include <logdepthbuf_pars_vertex>', 'varying vec3 vWP, vDeep;',
      'void main(){',
      '#ifdef USE_COLOR\n vDeep = color;\n#endif',
      'vec4 w = modelMatrix * vec4(position, 1.0); vWP = w.xyz; gl_Position = projectionMatrix * viewMatrix * w;', '#include <logdepthbuf_vertex>', '}',
    ].join('\n'),
    fragmentShader: [
      '#include <logdepthbuf_pars_fragment>', FIELD_GLSL, 'uniform vec3 top, hor, sunDir, sunCol, fogCol, deep; uniform float sunUp, dayLight, time, fogDensity, mirror, gloss; varying vec3 vWP, vDeep;',
      'vec2 wave(vec2 p, vec2 d, float k, float s){ float a = dot(p, d) * k + time * s; return d * cos(a) * k; }',
      'void main(){',
      '#include <logdepthbuf_fragment>',
      '  vec2 p = vWP.xz; float d = length(cameraPosition - vWP);',
      // the ripples fade with distance: far off they would only stripe the water
      '  vec2 g = (wave(p, vec2(.8,.6), .9, 1.3) * .05 + wave(p, vec2(-.5,.86), 1.7, 1.9) * .03 + wave(p, vec2(.2,-.98), 3.1, 2.6) * .015) / (1.0 + d / 40.0);',
      '  vec3 n = normalize(vec3(-g.x, 1.0, -g.y));',
      '  vec3 V = normalize(cameraPosition - vWP);',
      '  float fres = pow(1.0 - max(dot(n, V), 0.0), 4.0);',
      '  vec3 R = reflect(-V, n);',
      '  vec3 skyCol = mix(hor, top, clamp(R.y * 1.6, 0.0, 1.0));',
      '  vec3 depth = ' + (sea === 'near' ? 'vDeep' : 'deep') + ' * (.25 + .75 * dayLight);',
      '  float shine = (.32 + .62 * fres) * gloss;',
      '  vec3 col = mix(depth, skyCol, shine);',
      '  vec3 S = normalize(sunDir);',
      '  float glint = pow(max(dot(R, S), 0.0), 220.0) * sunUp;',
      // the low sun's road: a narrow column of its colour across the water towards it, broken by the ripples into
      // glitter, warmer and longer as the sun nears the horizon -- never a white sheet
      '  float low = 1.0 - smoothstep(0.03, 0.42, S.y);',
      '  vec2 rh = normalize(R.xz + vec2(1e-5)), sh = normalize(S.xz + vec2(1e-5));',
      '  float column = pow(max(dot(rh, sh), 0.0), 90.0) * (1.0 - smoothstep(0.0, 0.75, abs(R.y - S.y)));',
      '  float glitter = .55 + .45 * sin(p.x * 2.3 + time * 1.7) * sin(p.y * 1.9 - time * 1.3);',
      '  float road = column * glitter * low * smoothstep(-0.1, 0.03, S.y);',
      '  vec3 warm = mix(sunCol, vec3(1.0, .56, .26), low * .6);',
      // in a far ridge's shade no glint and no road of the sun (farsun.js)
      '  float seen = farSunAt(vWP.xz); glint *= seen; road *= seen;',
      '  col += sunCol * glint * 1.6 + warm * road * .62;',
      ...(sea === 'far' ? [`  if (d > ${RANGE_CLEAR_M.toFixed(1)}) d = ${RANGE_CLEAR_M.toFixed(1)} + (d - ${RANGE_CLEAR_M.toFixed(1)}) * ${RANGE_HAZE.toFixed(2)};`] : []),
      '  float f = 1.0 - exp(-fogDensity * fogDensity * d * d);',
      '  col = mix(col, fogCol, clamp(f, 0.0, 1.0));',
      // over a pond the mirror alone: what lies under it shows where the water is looked straight into
      '  gl_FragColor = vec4(col, mix(1.0, clamp(shine * .85 + glint + road, 0.0, 1.0), mirror));',
      '}',
    ].join('\n'),
    }));
    return made.get(key);
  };
  let built = null, start = performance.now();
  appHooks.frame.push(() => {
    const light = appSky.light();
    shared.time.value = (performance.now() - start) / 1000;
    shared.sunDir.value.copy(appSky.sunDirection());
    shared.sunUp.value = light ? light.sun : 1; shared.dayLight.value = light ? Math.max(light.day, .15) : 1;
    shared.sunCol.value.copy(sun.color); // the sun's own colour now: white at noon, gold low
    if (built === world) return;
    built = world;
    if (!scenery) return;
    scenery.traverse(o => {
      if (!o.isMesh) return;
      if (o.name === 'water') o.material = surface(o.userData.deep != null ? o.userData.deep : DEEP, false, 1, o.userData.sea);
      // a kids' map's river: its own colour's water
      else if (o.name === 'river' && o.geometry.attributes.color) { const [r, g, b] = meanColour(o.geometry.attributes.color.array); o.material = surface(new THREE.Color(r * 0.85, g * 0.85, b * 0.85).getHex(), false, THICK_GLOSS); }
    });
    // a kids' map's ponds: the sky's mirror over each, just above what floats in it
    if (world && world.fair) (world.fair.ponds || []).filter(p => !p.nohome && p.r > 1).forEach(p => {
      const lid = new THREE.Mesh(new THREE.CircleGeometry(p.r * 0.97, 40), surface(DEEP, true));
      lid.rotation.x = -Math.PI / 2; lid.position.set(p.x, p.water + 0.13, p.z); lid.name = 'pondMirror'; lid.renderOrder = 2;
      scenery.add(lid);
    });
  });
  return { on: () => true };
}
