// Water on high (issue #618, FR-DSK-040, T044): the maps' rivers, lakes and ponds where the web draws them, as water --
// ripples running over it, the sky's own colours in it by the angle it is seen at, the sun's glint -- the sky's
// uniforms shared, so a dusk's water is dusky and a night's dark. Below high it is the web's.
export function startWater(appSky) {
  const THREE = window.THREE;
  if (quality() !== 'high') return { on: () => false };
  const uniforms = {
    top: sky.material.uniforms.top, hor: sky.material.uniforms.hor, sunDir: { value: new THREE.Vector3() },
    sunUp: { value: 1 }, dayLight: { value: 1 }, time: { value: 0 }, fogCol: { value: scene.fog.color }, fogDensity: { value: scene.fog.density },
  };
  const material = new THREE.ShaderMaterial({
    uniforms, side: THREE.DoubleSide,
    // the page draws with a logarithmic depth buffer (js/render.js): without its chunks the land hides the water everywhere
    vertexShader: [
      '#include <common>', '#include <logdepthbuf_pars_vertex>', 'varying vec3 vWP;',
      'void main(){ vec4 w = modelMatrix * vec4(position, 1.0); vWP = w.xyz; gl_Position = projectionMatrix * viewMatrix * w;', '#include <logdepthbuf_vertex>', '}',
    ].join('\n'),
    fragmentShader: [
      '#include <logdepthbuf_pars_fragment>', 'uniform vec3 top, hor, sunDir, fogCol; uniform float sunUp, dayLight, time, fogDensity; varying vec3 vWP;',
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
      '  vec3 deep = vec3(.11, .2, .24) * (.25 + .75 * dayLight);',
      '  vec3 col = mix(deep, skyCol, .25 + .65 * fres);',
      '  float glint = pow(max(dot(R, normalize(sunDir)), 0.0), 220.0) * sunUp;',
      '  col += vec3(1.0, .95, .82) * glint * 2.0;',
      '  float f = 1.0 - exp(-fogDensity * fogDensity * d * d);',
      '  gl_FragColor = vec4(mix(col, fogCol, clamp(f, 0.0, 1.0)), 1.0);',
      '}',
    ].join('\n'),
  });
  let built = null, start = performance.now();
  appHooks.frame.push(() => {
    const light = appSky.light();
    uniforms.time.value = (performance.now() - start) / 1000;
    uniforms.sunDir.value.copy(appSky.sunDirection());
    uniforms.sunUp.value = light ? light.sun : 1; uniforms.dayLight.value = light ? Math.max(light.day, .15) : 1;
    if (built === world) return;
    built = world;
    if (scenery) scenery.traverse(o => { if (o.isMesh && o.name === 'water') o.material = material; });
  });
  return { on: () => true };
}
