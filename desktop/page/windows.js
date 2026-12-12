// The buildings' fronts on medium and high (issue #618, FR-DSK-005, T043), over the page's own window pattern
// (js/render.js makeMaterials): a pale frame round each window, a line where one floor meets the next, the day's sky in
// the glass -- and at night a light behind about a third of the windows, warm as the sky darkens. The web's buildings
// stay as they are.
const SHARE_LIT = 0.3, WARM = 'vec3(1.0, 0.78, 0.45)', GLOW = 0.95;
// the front's detail, in the page's own measures (fl: up a floor, cl: along a window's bay, win: 1 in a window)
const FRONT = [
  'float frame=step(.15,fl)*step(fl,.75)*step(.13,cl)*step(cl,.79)-win;',
  'diffuseColor.rgb=mix(diffuseColor.rgb,min(diffuseColor.rgb*1.2+.04,vec3(1.0)),frame*.85);',
  'diffuseColor.rgb*=1.0-.15*step(fl,.045);',
  'diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.44,.58,.76),win*.32*(1.0-uNight)*smoothstep(.2,.7,fl));',
].join(' ');

export function startWindows(sky) {
  if (quality() === 'low') return { on: () => false };
  const night = { value: 0 };
  for (const material of [buildingMat, osmMat]) {
    const page = material.onBeforeCompile;
    material.onBeforeCompile = (shader, renderer) => {
      page(shader, renderer);
      shader.uniforms.uNight = night;
      shader.fragmentShader = shader.fragmentShader
        .replace('void main() {', 'uniform float uNight;\nvoid main() {\n float winLit = 0.0;')
        .replace('diffuseColor.rgb=mix(diffuseColor.rgb,glass,win*.88);',
          `diffuseColor.rgb=mix(diffuseColor.rgb,glass,win*.88); ${FRONT} winLit=win*step(${(1 - SHARE_LIT).toFixed(2)},fract(sin(dot(floor(vec2(u/3.3,vWP.y/3.0)),vec2(39.346,11.135)))*24634.63));`)
        .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>\n totalEmissiveRadiance += ${WARM} * winLit * uNight * ${GLOW.toFixed(2)};`);
    };
    material.needsUpdate = true;
  }
  appHooks.frame.push(() => {
    const light = sky.light();
    night.value = light ? 1 - Math.max(light.day, light.dusk * 0.6) : 0;
  });
  return { on: () => true, night: () => night.value };
}
