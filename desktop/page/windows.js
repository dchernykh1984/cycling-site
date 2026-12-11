// Windows lit at night (issue #618, FR-DSK-005, T043): on medium and high about a third of the buildings' windows glow
// warm as the sky darkens -- the page's own window pattern (js/render.js makeMaterials) with a light behind some of
// them. The web's buildings stay as they are.
const SHARE_LIT = 0.3, WARM = 'vec3(1.0, 0.78, 0.45)', GLOW = 0.95;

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
          `diffuseColor.rgb=mix(diffuseColor.rgb,glass,win*.88); winLit=win*step(${(1 - SHARE_LIT).toFixed(2)},fract(sin(dot(floor(vec2(u/3.3,vWP.y/3.0)),vec2(39.346,11.135)))*24634.63));`)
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
