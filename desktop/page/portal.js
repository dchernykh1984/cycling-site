// A kids' map's start and finish, its old portal (js/landmarks.js portalParts), glows with a mysterious light round the
// clock (the maintainer, 2026-12-16): its runes alight in their own colour and its stones aglow with it, as a crystal
// glows (crystals.js) -- a trace by day that the sun hides, plain at night, breathing slowly; on high the glow spreads
// round it (glow.js). The web's portal keeps its runes as they are.
import { crystalGlow, CRYSTAL_HALO } from './crystals.js';

// the runes' glow, the colour carved down their grooves (landmarks.js portalRunes: rgba(140, 240, 220))
export const RUNES = [140 / 255, 240 / 255, 220 / 255];
// how much of it the stones give off to the runes' whole, a breath's seconds and how much of the glow it takes away
const STONES = 0.14, BREATH_S = 6, BREATH = 0.2;
// the light given off added, and its share of the pixel marked a light
const GIVEN = '\n\tgl_FragColor.rgb += given; gl_FragColor.a = 1.0 - portalShine * clamp(dot(given, vec3(1.0)) / max(dot(gl_FragColor.rgb, vec3(1.0)), 1e-4), 0.0, 1.0);';
// the glow by the night (0 day, 1 night) and the moment (seconds): the crystals' own, breathing
export const portalGlow = (night, seconds) => crystalGlow(night) * (1 - BREATH * (0.5 + 0.5 * Math.sin(seconds * 2 * Math.PI / BREATH_S)));

// A material of the portal's given the glow, { glow, shine } its amount and the share of it marked a light: the runes'
// face where its texture is a rune's colour -- their green over their red; the stone is grey --, the stones, moss and
// vines all of it, faintly. Only the light it gives off is marked, as its share of the pixel: a stone lit white by the
// headlight is a lit surface, which never glows (glow.js; review, 2026-12-16). Returns the material.
export function glowingPortal(material, runes, { glow, shine }) {
  const colour = RUNES.map(x => x.toFixed(4)).join(', ');
  // after what the app did to its shader before, as glow.js does
  const before = material.onBeforeCompile, key = material.customProgramCacheKey ? material.customProgramCacheKey() : '';
  material.onBeforeCompile = (shader, renderer) => {
    if (before) before.call(material, shader, renderer);
    Object.assign(shader.uniforms, { portalGlow: glow, portalShine: shine });
    shader.fragmentShader = 'uniform float portalGlow; uniform float portalShine;\n' + shader.fragmentShader.replace('#include <dithering_fragment>', runes
      ? `#include <dithering_fragment>\n\tvec4 carved = texture2D(map, vMapUv); vec3 given = vec3(${colour}) * clamp((carved.g - carved.r) * 3.0, 0.0, 1.0) * portalGlow;${GIVEN}`
      : `#include <dithering_fragment>\n\tvec3 given = vec3(${colour}) * ${STONES} * portalGlow;${GIVEN}`);
  };
  material.customProgramCacheKey = () => `${key} ${runes ? 'portal runes' : 'portal stones'}`;
  material.needsUpdate = true;
  return material;
}

export function startPortal(sky) {
  const glow = { value: 0 }, shine = { value: 0 }, glowing = (material, runes) => glowingPortal(material, runes, { glow, shine });
  appHooks.frame.push(() => {
    const light = sky.light(), night = light ? 1 - Math.max(light.day, light.dusk * 0.4) : 0;
    glow.value = portalGlow(night, performance.now() / 1000); shine.value = CRYSTAL_HALO * Math.min(1, Math.max(0, night));
    if (!world || !world.fair || !world.arches) return;
    // the portals of the ride, as they stand: an arch moved to another road's width is built anew (landmarks.js)
    Object.values(world.arches).flat().forEach(g => {
      const lintel = g && g.userData.portal && g.getObjectByName('lintel');
      if (!lintel || lintel.userData.glows) return;
      glowing(lintel.material[0], false); glowing(lintel.material[1], true);
      const stones = new Set(); g.traverse(o => { if (o.isMesh && o !== lintel) stones.add(o.material); });
      stones.forEach(m => glowing(m, false));
      lintel.userData.glows = true;
    });
  });
  return { glow: () => glow.value };
}
