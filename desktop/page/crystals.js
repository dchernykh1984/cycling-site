// The kids' maps' crystals glow (issue #618; the maintainer's daughter's idea, 2026-12-12): each in its own colour, all
// day and all night alike -- faintly enough that the sun hides it, so that as night falls a field of them comes out as
// lights of many colours. The web's crystals are lit by the sky alone.
import { asLight } from './glow.js';

export const GLOWING = new Set(['crystal']);
// how much of its own colour a crystal gives off, by the night (0 day, 1 night): a trace by day, most of it by night
const DAY_GLOW = 0.08, NIGHT_GLOW = 0.9;
// a model's facets are lit by the sky as well: a little less of its own light, or a pale one near the camera burnt out white
const MODEL_GLOW = 0.7;
export const crystalGlow = night => DAY_GLOW + (NIGHT_GLOW - DAY_GLOW) * Math.min(1, Math.max(0, night));
// a crystal is a light at night, as a lamp is (glow.js): on high its glow spreads round it, this much of a lamp's
export const CRYSTAL_HALO = 0.6;

export function startCrystals(sky) {
  const glow = { value: DAY_GLOW }, shine = { value: 0 }, twins = new WeakMap();
  // a crystal's material: the plants' own, giving off each plant's colour as well (the colour an instance is tinted)
  const twin = material => {
    if (!twins.has(material)) {
      const lit = material.clone();
      lit.onBeforeCompile = shader => {
        shader.uniforms.crystalGlow = glow;
        shader.fragmentShader = 'uniform float crystalGlow;\n' + shader.fragmentShader.replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n\ttotalEmissiveRadiance += vColor.rgb * crystalGlow;');
      };
      lit.customProgramCacheKey = () => 'crystal-glow';
      twins.set(material, asLight(lit, shine));
    }
    return twins.get(material);
  };
  let built = null;
  appHooks.frame.push(() => {
    const light = sky.light();
    const night = light ? 1 - Math.max(light.day, light.dusk * 0.4) : 0;
    glow.value = crystalGlow(night); shine.value = CRYSTAL_HALO * Math.min(1, Math.max(0, night));
    if (built === world) return;
    built = world;
    if (!world || !world.fair || !scenery) return;
    scenery.traverse(o => { if (o.isInstancedMesh && o.name === 'plants' && GLOWING.has(o.userData.kind) && o.instanceColor) o.material = twin(o.material); });
  });
  // lit: the same glow for another material of a crystal's -- its model's (desktop/page/props.js), which stands in
  // the web's figure's place on high and gives off the colour its instance is painted
  return { glow: () => glow.value, lit: material => { const before = material.onBeforeCompile; material.onBeforeCompile = (shader, renderer) => { if (before) before.call(material, shader, renderer); shader.uniforms.crystalGlow = glow; shader.fragmentShader = 'uniform float crystalGlow;\n' + shader.fragmentShader.replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n#ifdef USE_COLOR\n\ttotalEmissiveRadiance += vColor.rgb * crystalGlow * ' + MODEL_GLOW.toFixed(2) + ';\n#endif'); }; material.customProgramCacheKey = () => 'crystal-glow-model'; return asLight(material, shine); } };
}
