// The land of a kids' map on medium and high (issue #618; the maintainer, 2026-12-13: on the fire fields the ground
// was one smooth tone, shining -- a biome's land wants a surface). The web paints the land a colour a point, smooth
// between them. Here that colour is kept and given a surface by what it is: every land a fine grain and larger
// patches of lighter and darker; burnt land -- dark -- cracked, embers in some of its cracks; sand -- pale and warm --
// rippled by the wind; snow and sugar -- near white -- left smooth but for their sparkle of grain. The surface is one
// small picture made here from a seed, laid by where a point is in the world, fading out with distance where it
// would only shimmer. On low the land is the web's.
export const TILE = 256;

// The picture: TILE x TILE points of [grain, patches, cracks, 255], each 0 to 255, meeting itself at its edges.
// next() gives 0 to 1. Grain: fine, a point's own. Patches: a few octaves of a lattice wrapped round. Cracks: bright
// along the lines between the cells of scattered points, as dried mud breaks.
export function surface(next, size = TILE, cells = 46) {
  const out = new Uint8ClampedArray(size * size * 4);
  const soft = new Float32Array(size * size);
  for (let grid = 4, gain = 0.5; grid <= 32; grid *= 2, gain *= 0.5) {
    const lattice = Float32Array.from({ length: grid * grid }, next), at = (i, j) => lattice[(j % grid) * grid + (i % grid)];
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
      const u = x / size * grid, v = y / size * grid, i = Math.floor(u), j = Math.floor(v), fu = u - i, fv = v - j, su = fu * fu * (3 - 2 * fu), sv = fv * fv * (3 - 2 * fv);
      soft[y * size + x] += gain * ((at(i, j) * (1 - su) + at(i + 1, j) * su) * (1 - sv) + (at(i, j + 1) * (1 - su) + at(i + 1, j + 1) * su) * sv);
    }
  }
  const seeds = Array.from({ length: cells }, () => [next() * size, next() * size]);
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
    // the nearest two of the scattered points, the picture wrapped round: a crack runs where they are as near
    let first = Infinity, second = Infinity;
    for (const [sx, sy] of seeds) {
      let dx = Math.abs(x - sx), dy = Math.abs(y - sy);
      if (dx > size / 2) dx = size - dx;
      if (dy > size / 2) dy = size - dy;
      const d = Math.hypot(dx, dy);
      if (d < first) { second = first; first = d; } else if (d < second) second = d;
    }
    const i = (y * size + x) * 4, edge = second - first;
    out[i] = 255 * next(); out[i + 1] = 255 * Math.min(1, soft[y * size + x] / 0.94); out[i + 2] = 255 * Math.max(0, 1 - edge / 2.2); out[i + 3] = 255;
  }
  return out;
}

export function startGround() {
  const THREE = window.THREE;
  if (quality() === 'low') return { on: () => false };
  const picture = new THREE.DataTexture(surface(rng(23)), TILE, TILE);
  picture.wrapS = picture.wrapT = THREE.RepeatWrapping; picture.colorSpace = THREE.NoColorSpace;
  picture.magFilter = THREE.LinearFilter; picture.minFilter = THREE.LinearMipmapLinearFilter; picture.generateMipmaps = true; picture.needsUpdate = true;
  let built = null, on = false;
  const dressed = new WeakSet();
  const dress = material => {
    if (dressed.has(material)) return;
    dressed.add(material);
    const before = material.onBeforeCompile, key = material.customProgramCacheKey ? material.customProgramCacheKey() : '';
    material.onBeforeCompile = (shader, renderer) => {
      if (before) before.call(material, shader, renderer);
      shader.uniforms.groundPicture = { value: picture };
      shader.vertexShader = `varying vec3 vGroundAt;\n${shader.vertexShader}`.replace('#include <begin_vertex>', '#include <begin_vertex>\n  vGroundAt = (modelMatrix * vec4(transformed, 1.0)).xyz;');
      shader.fragmentShader = `uniform sampler2D groundPicture;\nvarying vec3 vGroundAt;\n${shader.fragmentShader}`.replace('#include <color_fragment>', [
        '#include <color_fragment>',
        '  {',
        '    float groundFar = 1.0 - smoothstep(110.0, 320.0, length(vViewPosition));',
        '    float grain = texture2D(groundPicture, vGroundAt.xz / 2.7).r, blot = texture2D(groundPicture, vGroundAt.xz / 41.0).g, crack = texture2D(groundPicture, vGroundAt.xz / 9.0).b;',
        '    float light = dot(diffuseColor.rgb, vec3(0.3, 0.59, 0.11));',
        // what the land is, by its colour: burnt (dark), sand (pale, warm), snow or sugar (near white)
        '    float burnt = 1.0 - smoothstep(0.1, 0.24, light);',
        '    float white = smoothstep(0.8, 0.95, light);',
        '    float sand = smoothstep(0.5, 0.7, light) * smoothstep(0.03, 0.12, diffuseColor.r - diffuseColor.b) * (1.0 - white);',
        '    vec3 land = diffuseColor.rgb * (0.9 + 0.2 * blot) * (0.94 + 0.12 * (grain - 0.5) * (1.0 - white * 0.6));',
        // dried and cracked where it is burnt, embers down some of its cracks
        '    land = mix(land, vec3(0.34, 0.31, 0.29), burnt * 0.6 * smoothstep(0.3, 0.75, blot));', // ash lying grey in patches
        '    land = mix(land, land * 0.2 + vec3(0.55, 0.14, 0.01) * smoothstep(0.5, 0.78, blot), smoothstep(0.42, 0.9, crack) * burnt);',
        '    land *= 1.0 - 0.18 * burnt * (grain - 0.3);',
        // the wind\'s ripples across sand, bent by its patches
        '    land *= 1.0 + sand * 0.07 * sin((vGroundAt.x * 0.8 + vGroundAt.z * 0.6) * 5.0 + blot * 9.0);',
        '    diffuseColor.rgb = mix(diffuseColor.rgb, land, groundFar);',
        '  }',
      ].join('\n'));
    };
    material.customProgramCacheKey = () => `${key}-ground`;
    material.needsUpdate = true;
  };
  appHooks.frame.push(() => {
    if (built === world) return;
    built = world; on = false;
    if (!world || !world.fair || !scenery) return;
    scenery.traverse(o => { if (o.isMesh && o.name === 'land' && o.material && o.material.isMeshLambertMaterial) { dress(o.material); on = true; } });
  });
  return { on: () => on };
}
