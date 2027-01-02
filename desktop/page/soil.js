// The ground of a route with a land in its own colours (js/land.js landColour) on medium and high (issue #741): its colour
// is smooth from corner to corner, and a slope was one flat tone. Here it keeps that colour and gets the grain of a photo
// by what it is -- withered grass where it lies, broken rock where it stands steep, its cuttings' faces too --, laid by the
// ground's own metres, each photo twice: small for its grain, large so that no pattern shows. The photos' brightness alone,
// their mean DETAIL_MEAN (scripts/virtual_ride/shoulder_details.py), fading out where they would only shimmer.
import { DETAIL_MEAN } from './surfaces.js';

const PICTURES = { soilGrass: { file: 'soil_grass.jpg' }, soilRock: { file: 'soil_rock.jpg' } };
export const GROUNDS = new Set(['land', 'land near', 'fills', 'cut', 'lawn']);
// A route that says where its snow lies (js/maps.js "snow") has its mountains seen from afar as they stand over Big Almaty
// Lake in the maintainer's films: ribs and gullies -- the rock's photo laid hundreds of metres across, as light and as
// height --, the snow down the gullies with a sharp edge, lower on the sides that look north. The web paints it corner by
// corner, a hundred metres apart, and it lay in soft waves. By the road it begins at the land's fourth number, and what shows
// through it there is the road's own ground, not the range's bare stone: a corner's "snowed" (js/land.js own.at) says how near
// the road it is and how much of the web's snow its colour has, which is taken off it here
const CRAGS = [[900, 0.6], [330, 0.4]], CRAG_HIGH = 0.16, CRAG_LONG = 0.4; // metres across and its share; metres up for one across by its share; longer down the slope
// nothing finer than so many metres, nor than so much of the way to it: the photo's own grain stood on near slopes as scales
const CRAG_FINE_M = 14, CRAG_FINE_FAR = 0.004, PHOTO_PX = 1024;
const CRAG_FROM_M = 500; // the ribs begin so far under the snow
function crags(fragment, [from, whole, colour, road = from], bare) {
  const main = 'void main() {', n = '#include <normal_fragment_begin>', f = v => v.toFixed(4);
  const rgb = c => `vec3(${[16, 8, 0].map(b => f((parseInt(c.slice(1), 16) >> b & 255) / 255)).join(', ')})`;
  const photo = size => ['zy', 'xy'].map((plane, i) => `textureLod(soilRock, p.${plane} * vec2(1.0, ${CRAG_LONG}) / ${f(size)}, log2(fine * ${f(PHOTO_PX / size)})).r * facing.${'xy'[i]}`).join(' + ');
  return fragment.replace(main, [
    'vec3 cragTilt = vec3(0.0);',
    'vec2 cragAt(vec3 p, vec2 facing, float fine) {', // the photo there: lighter or darker than its mean, and as metres up
    `  return ${CRAGS.map(([size, share]) => `((${photo(size)}) / ${f(DETAIL_MEAN)} - 1.0) * vec2(${f(share)}, ${f(size * share * CRAG_HIGH)})`).join('\n    + ')};`,
    '}', main].join('\n')).replace('    diffuseColor.rgb *= grain;\n  }', [
    `    diffuseColor.rgb = mix(max(diffuseColor.rgb - ${rgb(colour)} * vSnowed.y, 0.0) / max(1.0 - vSnowed.y, 0.05), ${rgb(bare)}, smoothstep(0.8, 0.95, vSnowed.y));`,
    '    diffuseColor.rgb *= grain;',
    `    float snowFrom = ${f(from)} + ${f(road - from)} * vSnowed.x, high = clamp((vSoilAt.y - snowFrom) / (${f(whole)} - snowFrom), 0.0, 1.0), cragFar = smoothstep(200.0, 900.0, soilFar) * smoothstep(${f(from - CRAG_FROM_M)}, ${f(from)}, vSoilAt.y);`,
    '    if (high + cragFar > 0.0) {',
    `      float fine = max(${f(CRAG_FINE_M)}, soilFar * ${CRAG_FINE_FAR}); vec3 over = vec3(fine, fine / ${CRAG_LONG}, 0.0);`,
    '      vec2 facing = (side.xz + 0.001) / (side.x + side.z + 0.002), crag = cragAt(vSoilAt, facing, fine);',
    '      cragTilt = (vec3(cragAt(vSoilAt + over.xzz, facing, fine).y, cragAt(vSoilAt + over.zyz, facing, fine).y, cragAt(vSoilAt + over.zzx, facing, fine).y) - crag.y) / over.xyx * cragFar;',
    `      vec3 stone = mix(diffuseColor.rgb, ${rgb(bare)} * grain, smoothstep(0.0, 0.15, high) * (1.0 - vSnowed.x)) * (1.0 + crag.x * 1.3 * cragFar);`,
    '      float lies = high * mix(1.7, 1.0, vSnowed.x * (1.0 - high * high)) - soilUp.z * 0.9 - clamp((length(soilUp.xz) / max(soilUp.y, 0.1) - 0.3) / 0.5, 0.0, 1.0) * 0.8 - crag.x * 2.4 - (grain - 1.0) * 1.6 * (1.0 - cragFar);', // its edge broken by the ground's own grain near by
    `      diffuseColor.rgb = mix(stone, ${rgb(colour)}, smoothstep(0.38, 0.58, lies) * step(0.0001, high));`,
    '    }',
    '  }'].join('\n')).replace(n, `${n}\n  cragTilt = (viewMatrix * vec4(cragTilt, 0.0)).xyz; normal = normalize(normal - cragTilt + normal * dot(normal, cragTilt));`);
}
// Woods and scrub seen from afar, where a land says what covers it (js/maps.js "cover"): its dark colours are crowns and the
// shade between them, a photo's light and dark laid CROWNS metres across, twice and crosswise so that none of it is seen to
// come again, past CROWNS_FROM_M, where no tree could be told from its neighbour. Smooth, a hill of pines was a green dune
const CROWNS = [[130, 'xz', 0.6], [310, 'zx', 0.4]], CROWNS_FROM_M = [150, 450], CROWNS_DARK = [0.42, 0.33]; // as light as this none, as dark as that whole
const crowns = ['    {',
  `      float wooded = smoothstep(${CROWNS_DARK.join(', ')}, dot(diffuseColor.rgb, vec3(0.3, 0.59, 0.11))) * smoothstep(${CROWNS_FROM_M.map(v => v.toFixed(1)).join(', ')}, soilFar);`,
  `      float crown = ${CROWNS.map(([size, way, share]) => `texture2D(soilRock, vSoilAt.${way} / ${size.toFixed(1)}).r * ${share}`).join(' + ')};`,
  `      grain *= mix(1.0, clamp(1.0 + (crown / ${DETAIL_MEAN.toFixed(3)} - 1.0) * 2.6, 0.35, 2.0), wooded);`, '    }'].join('\n');
// a shader's source with the ground's grain, or null where three's shader has no place for it: the land then keeps the
// web's colour rather than the frame failing. rock: a face of rock whichever way it stands
export function withSoil(vertex, fragment, rock, land) {
  const v = '#include <begin_vertex>', f = '#include <color_fragment>';
  if (!vertex.includes(v) || !fragment.includes(f)) return null;
  const soil = {
    vertex: 'varying vec3 vSoilAt;\nvarying vec3 vSoilUp;\n' + vertex.replace(v, [
      `${v}\n  vSoilAt = (modelMatrix * vec4(transformed, 1.0)).xyz;\n  vSoilUp = mat3(modelMatrix) * vec3(normal);`,
      '  #ifdef USE_INSTANCING', // a planted rock, one of many (trees.js)
      '  vSoilAt = (modelMatrix * instanceMatrix * vec4(transformed, 1.0)).xyz; vSoilUp = mat3(modelMatrix) * mat3(instanceMatrix) * vec3(normal);',
      '  #endif'].join('\n')),
    fragment: 'uniform sampler2D soilGrass;\nuniform sampler2D soilRock;\nvarying vec3 vSoilAt;\nvarying vec3 vSoilUp;\n' + fragment.replace(f, [f,
      '  {',
      '    float soilFar = length(vViewPosition);',
      '    vec3 soilUp = normalize(vSoilUp), side = abs(soilUp); side /= side.x + side.y + side.z;',
      `    float rock = ${rock ? '1.0' : 'smoothstep(0.76, 0.6, abs(soilUp.y))'};`,
      '    float grass = texture2D(soilGrass, vSoilAt.xz / 2.6).r * 0.6 + texture2D(soilGrass, vSoilAt.xz / 17.0).r * 0.4;',
      '    float face = 0.0;',
      '    for (int k = 0; k < 2; k++) {',
      '      float size = k == 0 ? 3.4 : 15.0;',
      '      face += (k == 0 ? 0.5 : 0.5) * (texture2D(soilRock, vSoilAt.zy / size).r * side.x + texture2D(soilRock, vSoilAt.xz / size).r * side.y + texture2D(soilRock, vSoilAt.xy / size).r * side.z);',
      '    }',
      `    float grain = mix(1.0 + (grass / ${DETAIL_MEAN.toFixed(3)} - 1.0) * (1.0 - 0.75 * smoothstep(60.0, 420.0, soilFar)), 1.0 + (face / ${DETAIL_MEAN.toFixed(3)} - 1.0) * (1.25 - 0.7 * smoothstep(120.0, 900.0, soilFar)), rock);`,
      ...(land && land.cover && !rock ? [crowns] : []),
      '    diffuseColor.rgb *= grain;',
      '  }'].join('\n')),
  };
  if (land && land.snow && !rock) {
    soil.vertex = 'attribute vec2 snowed;\nvarying vec2 vSnowed;\n' + soil.vertex.replace(v, `${v}\n  vSnowed = snowed;`);
    soil.fragment = 'varying vec2 vSnowed;\n' + crags(soil.fragment, land.snow, land.tones[land.tones.length - 1][1]);
  }
  return soil;
}

export function startSoil() {
  const THREE = window.THREE;
  if (quality() === 'low') return { on: () => false, rock: () => {}, ground: () => {} };
  let waiting = Object.keys(PICTURES).length, built = null, on = false;
  const maps = Object.fromEntries(Object.entries(PICTURES).map(([key, { file }]) => {
    const t = new THREE.TextureLoader().load(new URL(`./textures/${file}`, import.meta.url).href, () => { waiting--; });
    t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.NoColorSpace; t.anisotropy = 8;
    return [key, t];
  }));
  const dressed = new WeakSet();
  const dress = (material, rock, land) => {
    if (dressed.has(material)) return;
    dressed.add(material);
    const before = material.onBeforeCompile, key = material.customProgramCacheKey ? material.customProgramCacheKey() : '';
    material.onBeforeCompile = (shader, gl) => {
      if (before) before.call(material, shader, gl);
      const soil = withSoil(shader.vertexShader, shader.fragmentShader, rock, land);
      if (!soil) return;
      for (const [name, map] of Object.entries(maps)) shader.uniforms[name] = { value: map };
      shader.vertexShader = soil.vertex; shader.fragmentShader = soil.fragment;
    };
    material.customProgramCacheKey = () => `${key}-soil-${rock}-${land && land.snow ? land.snow.join() : ''}-${!!(land && land.cover)}`;
    material.needsUpdate = true;
  };
  const given = []; // materials of rocks that stand on the land (trees.js) and of the side roads' banks (sideroads.js), their grain given once the photos have come
  appHooks.frame.push(() => {
    if (waiting) return;
    given.splice(0).forEach(([material, rock]) => dress(material, rock));
    if (built === world) return;
    built = world; on = false;
    if (!world || !world.T || !world.T.route.land || !scenery) return;
    const land = world.T.route.land;
    scenery.traverse(o => { if (o.isMesh && (GROUNDS.has(o.name) || o.userData?.of === 'lawn' || (land.snow && o.name === 'relief')) && o.material.isMeshLambertMaterial) { dress(o.material, o.name === 'cut', land); on = true; } });
  });
  return { on: () => on, rock: material => { given.push([material, true]); }, ground: material => { given.push([material, false]); } };
}
