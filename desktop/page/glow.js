// What glows in the frame on high (post.js; the maintainer, 2026-12-14): a light, as it says so itself, and only once
// the day and the sunset's glow have gone -- a lit surface never, however bright. The frame is drawn to eight bits,
// where a road's line lit white and a lamp are the same white: brightness cannot tell them apart, so a light marks itself.

// the bloom's pass over the frame: what of each pixel glows -- the share its light marked, 1 - its alpha; nothing else
export const GLOW_PASS = `uniform sampler2D tDiffuse; varying vec2 vUv;
void main() { vec4 texel = texture2D(tDiffuse, vUv); gl_FragColor = vec4(texel.rgb * (1.0 - texel.a), 1.0); }`;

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
// A light added to what lies behind it -- the moon, a flame: its colour added as before, and as much of the pixel
// marked a light as the light's own alpha covers. Returns the material.
export function asAddedLight(material) {
  const T = window.THREE;
  return Object.assign(material, {
    blending: T.CustomBlending, blendEquation: T.AddEquation, blendSrc: T.SrcAlphaFactor, blendDst: T.OneFactor, // three's AdditiveBlending
    blendEquationAlpha: T.AddEquation, blendSrcAlpha: T.ZeroFactor, blendDstAlpha: T.OneMinusSrcAlphaFactor,
  });
}
