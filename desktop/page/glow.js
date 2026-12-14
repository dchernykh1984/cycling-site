// What glows in the frame on high (post.js; the maintainer, 2026-12-14): a light, as it says so itself, and only once
// the day and the sunset's glow have gone -- a lit surface never, however bright.

// how dark it is for the glow, 0 to 1, by the sky's light (sky.js lightOf): none while the sun is up or its glow is
// still in the sky
export const glowNight = light => (light ? 1 - Math.max(light.day, light.dusk) : 0);
// A light: its material marks how much it glows, amount.value from 0 to 1, in the frame's alpha -- which nothing else
// draws in, an opaque material writing 1 there. Returns the material.
export function asLight(material, amount) {
  const before = material.onBeforeCompile;
  material.onBeforeCompile = (shader, renderer) => {
    if (before) before.call(material, shader, renderer);
    shader.uniforms.glowShare = amount;
    shader.fragmentShader = 'uniform float glowShare;\n' + shader.fragmentShader.replace('#include <dithering_fragment>', '#include <dithering_fragment>\n\tgl_FragColor.a = 1.0 - glowShare;');
  };
  // its program told apart by what its material did to its shader before, as three.js tells them apart by default
  material.customProgramCacheKey = () => `a light: ${before ? before.toString() : ''}`;
  return material;
}
