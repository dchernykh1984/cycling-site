// The ground of a route with a land in its own colours (js/land.js landColour) on medium and high (issue #741): its colour
// is smooth from corner to corner, and a slope was one flat tone. Here it keeps that colour and gets the grain of a photo
// by what it is -- withered grass where it lies, broken rock where it stands steep, its cuttings' faces too --, laid by the
// ground's own metres, each photo twice: small for its grain, large so that no pattern shows. The photos' brightness alone,
// their mean DETAIL_MEAN (scripts/virtual_ride/shoulder_details.py), fading out where they would only shimmer.
import { DETAIL_MEAN } from './surfaces.js';

const PICTURES = { soilGrass: { file: 'soil_grass.jpg' }, soilRock: { file: 'soil_rock.jpg' } };
export const GROUNDS = new Set(['land', 'land near', 'fills', 'cut']);
// a shader's source with the ground's grain, or null where three's shader has no place for it: the land then keeps the
// web's colour rather than the frame failing. rock: a face of rock whichever way it stands
export function withSoil(vertex, fragment, rock) {
  const v = '#include <begin_vertex>', f = '#include <color_fragment>';
  if (!vertex.includes(v) || !fragment.includes(f)) return null;
  return {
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
      '    diffuseColor.rgb *= grain;',
      '  }'].join('\n')),
  };
}

export function startSoil() {
  const THREE = window.THREE;
  if (quality() === 'low') return { on: () => false, rock: () => {} };
  let waiting = Object.keys(PICTURES).length, built = null, on = false;
  const maps = Object.fromEntries(Object.entries(PICTURES).map(([key, { file }]) => {
    const t = new THREE.TextureLoader().load(new URL(`./textures/${file}`, import.meta.url).href, () => { waiting--; });
    t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.NoColorSpace; t.anisotropy = 8;
    return [key, t];
  }));
  const dressed = new WeakSet();
  const dress = (material, rock) => {
    if (dressed.has(material)) return;
    dressed.add(material);
    const before = material.onBeforeCompile, key = material.customProgramCacheKey ? material.customProgramCacheKey() : '';
    material.onBeforeCompile = (shader, gl) => {
      if (before) before.call(material, shader, gl);
      const soil = withSoil(shader.vertexShader, shader.fragmentShader, rock);
      if (!soil) return;
      for (const [name, map] of Object.entries(maps)) shader.uniforms[name] = { value: map };
      shader.vertexShader = soil.vertex; shader.fragmentShader = soil.fragment;
    };
    material.customProgramCacheKey = () => `${key}-soil-${rock}`;
    material.needsUpdate = true;
  };
  const rocks = []; // materials of rocks that stand on the land (trees.js), their grain given once the photos have come
  appHooks.frame.push(() => {
    if (waiting) return;
    rocks.splice(0).forEach(material => dress(material, true));
    if (built === world) return;
    built = world; on = false;
    if (!world || !world.T || !world.T.route.land || !scenery) return;
    scenery.traverse(o => { if (o.isMesh && GROUNDS.has(o.name) && o.material.isMeshLambertMaterial) { dress(o.material, o.name === 'cut'); on = true; } });
  });
  return { on: () => on, rock: material => { rocks.push(material); } };
}
