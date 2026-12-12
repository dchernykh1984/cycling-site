// The kids' maps' crystals glow (issue #618; the maintainer's daughter's idea, 2026-12-12): each in its own colour, all
// day and all night alike -- faintly enough that the sun hides it, so that as night falls a field of them comes out as
// lights of many colours. The web's crystals are lit by the sky alone.
export const GLOWING = new Set(['crystal']);
// how much of its own colour a crystal gives off, by the night (0 day, 1 night): a trace by day, most of it by night
const DAY_GLOW = 0.08, NIGHT_GLOW = 0.9;
export const crystalGlow = night => DAY_GLOW + (NIGHT_GLOW - DAY_GLOW) * Math.min(1, Math.max(0, night));

export function startCrystals(sky) {
  const glow = { value: DAY_GLOW }, twins = new WeakMap();
  // a crystal's material: the plants' own, giving off each plant's colour as well (the colour an instance is tinted)
  const twin = material => {
    if (!twins.has(material)) {
      const lit = material.clone();
      lit.onBeforeCompile = shader => {
        shader.uniforms.crystalGlow = glow;
        shader.fragmentShader = 'uniform float crystalGlow;\n' + shader.fragmentShader.replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n\ttotalEmissiveRadiance += vColor.rgb * crystalGlow;');
      };
      lit.customProgramCacheKey = () => 'crystal-glow';
      twins.set(material, lit);
    }
    return twins.get(material);
  };
  let built = null;
  appHooks.frame.push(() => {
    const light = sky.light();
    glow.value = crystalGlow(light ? 1 - Math.max(light.day, light.dusk * 0.4) : 0);
    if (built === world) return;
    built = world;
    if (!world || !world.fair || !scenery) return;
    scenery.traverse(o => { if (o.isInstancedMesh && o.name === 'plants' && GLOWING.has(o.userData.kind) && o.instanceColor) o.material = twin(o.material); });
  });
  return { glow: () => glow.value };
}
