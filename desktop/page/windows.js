// The buildings' fronts on medium and high (issue #618, FR-DSK-005, T043), over the page's own window pattern
// (js/render.js makeMaterials). A building is a house, not a box with a grid: a cap of stone along its roof's edge and a
// darker plinth at its foot, no window cut by either; each window with its bars, its sill and the wall's shade at its
// top, curtains drawn in some, the day's sky in its glass; and each building of its own make by a number of its own --
// a panel block with its seams and balconies, a brick house, a plastered one, a tower of glass -- under a roof of
// bitumen or iron. At night a light behind about a third of the windows, warm as the sky darkens. The web's buildings
// stay as they are.
const SHARE_LIT = 0.3, WARM = 'vec3(1.0, 0.78, 0.45)', GLOW = 0.95;
// where a building's cap begins under its roof's edge and its plinth ends over its foot (which the page sinks 1.5 to
// 2 m into the land), metres; a tower: taller than this, its walls glass, unless the route tells it a wall redder than blue
export const CAP_M = 1.1, PLINTH_M = 2.7, TOWER_M = 47, STOREY_M = 2.4; // the last: a storey's least height
// What each point of the page's buildings knows of its building, for the shader: [foot, roof's edge, 1 + a number of
// its own under 1, by its place: one house has one front on every route that passes it; 2 + it for one of the houses "told", by
// their first points, whose colour the route gives] -- 0 for a point of none. The page packs a map's buildings in one mesh (js/osm.js addOSMBuildings):
// a wall is six points (two at its foot, then its top), a roof's are three with their normals up; a building's walls
// come before its roof, so a wall after a roof begins the next building.
export function buildingsOf(position, normal, told) {
  const n = position.length / 3, out = new Float32Array(n * 3), own = i => 1 + (Math.abs(Math.sin(Math.round(position[i * 3]) * 12.9898 + Math.round(position[i * 3 + 2]) * 78.233 + 4.1) * 43758.5453) % 1) * 0.999;
  let building = 1, roofed = true;
  for (let i = 0; i < n;) {
    const wall = i + 5 < n && [0, 1, 2, 3, 4, 5].every(k => normal[(i + k) * 3 + 1] === 0) && position[i * 3 + 1] === position[(i + 1) * 3 + 1] && position[(i + 2) * 3 + 1] > position[i * 3 + 1];
    if (wall) {
      if (roofed) { building = own(i) + (told && told.has(i) ? 1 : 0); roofed = false; }
      for (let k = 0; k < 6; k++) out.set([position[i * 3 + 1], position[(i + 2) * 3 + 1], building], (i + k) * 3);
      i += 6;
    } else if (i + 2 < n && normal[i * 3 + 1] > 0.5) {
      roofed = true;
      for (let k = 0; k < 3; k++) out.set([position[i * 3 + 1], position[i * 3 + 1], building], (i + k) * 3);
      i += 3;
    } else i++; // not the page's building: left unknown, drawn as before
  }
  return out;
}
// the front's detail, in the page's own measures (u: metres along the wall, fl: up a floor, cl: along a window's bay,
// win: 1 in a window); vBuild as buildingsOf gives it. Fine lines fade with distance: far off they would only shimmer.
export const FRONT = `
  vec3 wall = diffuseColor.rgb;
  float bKnown = step(1.0, vBuild.z), bTold = step(2.0, vBuild.z), bh = fract((vBuild.z - bTold) * 7.31), dist = length(cameraPosition - vWP);
  float fine = 1.0 - smoothstep(70.0, 220.0, dist), finest = 1.0 - smoothstep(25.0, 70.0, dist);
  // one told a wall's warm colour has that wall and its windows: Al-Farabi's cream blocks of flats stood as blue glass (2026-12-27)
  float tower = bKnown * step(${TOWER_M.toFixed(1)}, vBuild.y - vBuild.x) * (1.0 - bTold * step(wall.b + .004, wall.r)), panels = bKnown * step(bh, .45) * (1.0 - tower), brick = bKnown * (1.0 - bTold) * step(.45, bh) * step(bh, .7) * (1.0 - tower);
  // a brick house: its colour, its courses seen from near -- never one whose colour the route tells
  wall = mix(wall, mix(vec3(.6, .36, .28), vec3(.76, .64, .46), step(.58, bh)), brick * .7);
  float course = floor(vWP.y / .3), mortar = max(step(fract(vWP.y / .3), .1), step(fract(u / .62 + .5 * mod(course, 2.0)), .05));
  wall = mix(wall, wall * 1.22 + .03, brick * mortar * finest * .6);
  // plaster's and concrete's uneven tone
  wall *= 1.0 + .045 * sin(u * .9 + bh * 30.0) * sin(vWP.y * .7 + bh * 12.0);
  // a panel block's seams between its bays
  wall *= 1.0 - .2 * panels * max(step(cl, .012), step(.988, cl)) * fine;
  // its floors stand between its plinth and its roof's cap, as many as fit and all as tall: none is cut by either
  // of one low storey it has less of both, by slack: between a tall one's its windows were cut to slits (issue #802)
  float slack = clamp(.5 * (${(CAP_M + PLINTH_M + STOREY_M).toFixed(1)} - vBuild.y + vBuild.x), 0.0, 1.0);
  float cap = bKnown * step(vBuild.y - ${CAP_M.toFixed(1)} + slack, vWP.y), plinth = bKnown * step(vWP.y, vBuild.x + ${PLINTH_M.toFixed(1)} - slack);
  float usable = max(vBuild.y - vBuild.x - ${(CAP_M + PLINTH_M).toFixed(1)} + 2.0 * slack, ${STOREY_M.toFixed(1)});
  float fh = mix(3.0, usable / max(1.0, floor(usable / 3.0 + .35)), bKnown), y0 = vWP.y - (vBuild.x + ${PLINTH_M.toFixed(1)} - slack) * bKnown;
  float storey = floor(y0 / fh);
  fl = fract(y0 / fh);
  win = step(.2, fl) * step(fl, .7) * step(.18, cl) * step(cl, .74);
  // a tower's wall is glass from floor to floor
  win = mix(win, step(.06, fl) * step(fl, .94) * step(.03, cl) * step(cl, .97), tower) * (1.0 - cap) * (1.0 - plinth);
  diffuseColor.rgb = mix(wall, glass, win * .88);
  // the frame round a window, the line where one floor meets the next, the sky in the glass
  float frame = (step(.15, fl) * step(fl, .75) * step(.13, cl) * step(cl, .79) - step(.2, fl) * step(fl, .7) * step(.18, cl) * step(cl, .74)) * sign(win) * (1.0 - tower);
  diffuseColor.rgb = mix(diffuseColor.rgb, min(wall * 1.2 + .04, vec3(1.0)), frame * .85);
  diffuseColor.rgb *= 1.0 - .15 * step(fl, .045) * (1.0 - cap) * (1.0 - plinth);
  diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.44, .58, .76), win * mix(.32, .5, tower) * (1.0 - uNight) * smoothstep(.2, .7, fl));
  // in the window: bars across it, the wall's shade at its top, curtains drawn part of the way in some
  float wx = (cl - .18) / .56, wy = (fl - .2) / .5, house = win * (1.0 - tower);
  float wn = fract(sin(dot(vec2(floor(u / 3.3), storey), vec2(41.7, 289.3)) + bh * 17.0) * 3758.5453);
  float bars = house * max(step(abs(wx - .5), .04), step(abs(wy - .7), .045)) * fine;
  float curtain = house * step(.5, wn) * step(wx, .22 + .35 * fract(wn * 9.7)) * (1.0 - bars) * fine;
  diffuseColor.rgb = mix(diffuseColor.rgb, mix(vec3(.84, .82, .76), vec3(.72, .6, .52), fract(wn * 5.3)), curtain * .5 * (1.0 - uNight * .4));
  diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.87, .87, .85), bars * .8);
  diffuseColor.rgb *= 1.0 - .32 * house * smoothstep(.84, 1.0, wy);
  // its sill, light, and the sill's shadow under it
  float under = step(.15, cl) * step(cl, .77) * (1.0 - tower) * (1.0 - cap) * (1.0 - plinth) * fine;
  diffuseColor.rgb = mix(diffuseColor.rgb, min(wall * 1.25 + .05, vec3(1.0)), under * step(.16, fl) * step(fl, .2));
  diffuseColor.rgb *= 1.0 - .2 * under * step(.125, fl) * step(fl, .16);
  // a panel block's balconies, on some of its bays' columns: a front under the window, its rail's light line, the
  // shade under its floor
  float bc = fract(sin(floor(u / 3.3) * 12.3 + bh * 40.0) * 437.5);
  float balcony = panels * step(.45, bc) * step(.07, cl) * step(cl, .85) * step(1.0, storey) * (1.0 - cap);
  float front = balcony * step(fl, .36);
  diffuseColor.rgb = mix(diffuseColor.rgb, mix(wall * .86, vec3(.52, .6, .66), step(.8, bc) * .55), front);
  diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.9), front * step(.33, fl) * fine * .7);
  diffuseColor.rgb *= 1.0 - .3 * balcony * step(.95, fl);
  win *= 1.0 - front;
  // the roof's cap: a band of lighter stone, the shade it casts under it; the plinth: darker, to the ground
  diffuseColor.rgb = mix(diffuseColor.rgb, min(wall * 1.1 + .03, vec3(1.0)), cap);
  diffuseColor.rgb *= 1.0 - .28 * bKnown * step(vBuild.y - ${(CAP_M + 0.22).toFixed(2)} + slack, vWP.y) * (1.0 - cap);
  diffuseColor.rgb = mix(diffuseColor.rgb, wall * .7, plinth);
`.replace(/\n\s*\/\/[^\n]*/g, '').replace(/\s+/g, ' ');
// a roof: bitumen's grey or iron's red brown by the building's number, its sheets' seams seen from near
const ROOF = `
  float rh = fract((vBuild.z - step(2.0, vBuild.z)) * 7.31);
  float seams = step(fract(dot(vWP.xz, vec2(.8, .6)) / .7), .06) * (1.0 - smoothstep(40.0, 120.0, length(cameraPosition - vWP)));
  diffuseColor.rgb = mix(diffuseColor.rgb * .7, mix(vec3(.37, .36, .36), vec3(.46, .28, .23), step(.6, rh)), step(1.0, vBuild.z) * .8) * (1.0 - .22 * seams * step(.6, rh));
`.replace(/\n\s*\/\/[^\n]*/g, '').replace(/\s+/g, ' ');

// A village's house has windows of its own, each a picture set on its wall (js/homes.js): at night a light in the glass of as
// many of them, which ones by their places
export const HOME_LIT = ['pane', 'glass'];
export function litHome(material, night) {
  const page = material.onBeforeCompile;
  material.onBeforeCompile = (shader, renderer) => {
    page(shader, renderer);
    shader.uniforms.uNight = night;
    shader.vertexShader = shader.vertexShader.replace('void main() {', `varying float vLit;\nvoid main() {\n vLit = step(${(1 - SHARE_LIT).toFixed(2)}, fract(sin(dot(instanceMatrix[3].xyz, vec3(12.9898, 39.346, 78.233))) * 43758.5453));`);
    shader.fragmentShader = shader.fragmentShader.replace('void main() {', 'uniform float uNight; varying float vLit;\nvoid main() {')
      .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>\n totalEmissiveRadiance += ${WARM} * vLit * step(sampledDiffuseColor.r, .5) * uNight * ${GLOW.toFixed(2)};`); // its frame is white
  };
  material.customProgramCacheKey = () => 'home-lit'; material.needsUpdate = true;
}

export function startWindows(sky) {
  const THREE = window.THREE;
  if (quality() === 'low') return { on: () => false };
  const night = { value: 0 }, ORIGIN = new THREE.Matrix4();
  for (const material of [buildingMat, osmMat]) {
    const page = material.onBeforeCompile;
    material.onBeforeCompile = (shader, renderer) => {
      page(shader, renderer);
      shader.uniforms.uNight = night;
      // what the fragment knows of its building: a box house's from its own place and size, a map's from its points
      shader.vertexShader = shader.vertexShader
        .replace('varying vec3 vWN;', 'varying vec3 vWN; varying vec3 vBuild; attribute vec3 aBuild;')
        .replace('vWP=(wm*vec4(transformed,1.0)).xyz;', 'vWP=(wm*vec4(transformed,1.0)).xyz;\n#ifdef USE_INSTANCING\n vBuild=vec3(instanceMatrix[3].y, instanceMatrix[3].y+length(instanceMatrix[1].xyz), 1.0+fract(sin(dot(instanceMatrix[3].xz, vec2(12.9898,78.233)))*43758.5453)*.999);\n#else\n vBuild=aBuild;\n#endif\n');
      shader.fragmentShader = shader.fragmentShader
        .replace('varying vec3 vWN;', 'varying vec3 vWN; varying vec3 vBuild;')
        .replace('void main() {', 'uniform float uNight;\nvoid main() {\n float winLit = 0.0;')
        .replace('diffuseColor.rgb=mix(diffuseColor.rgb,glass,win*.88);',
          `${FRONT} winLit=win*step(${(1 - SHARE_LIT).toFixed(2)},fract(sin(dot(vec2(floor(u/3.3),storey),vec2(39.346,11.135)))*24634.63));`)
        .replace('} else { diffuseColor.rgb*=.7; }', `} else { ${ROOF} }`)
        .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>\n totalEmissiveRadiance += ${WARM} * winLit * uNight * ${GLOW.toFixed(2)};`);
    };
    material.needsUpdate = true;
  }
  let built = null;
  appHooks.frame.push(() => {
    const light = sky.light();
    night.value = light ? 1 - Math.max(light.day, light.dusk * 0.6) : 0;
    if (built === world) return;
    built = world;
    // a map's buildings learn what each of their points is part of -- the mesh the page packs them in, which stands at
    // the world's own origin: a sight that is a building (objects/building.js) stands on its land under a group of its
    // own, its points' heights not the world's, and is left unknown, drawn as before (its windows were all lost)
    if (scenery) scenery.traverse(o => {
      // by its picture too: the ribs of a kids' tunnel of glass have the name alone, and the material of half their route
      if (HOME_LIT.includes(o.name) && o.isInstancedMesh && o.material.map && !o.material.userData.lit) { o.material.userData.lit = true; litHome(o.material, night); return; }
      if (!o.isMesh || o.isInstancedMesh || o.material !== osmMat || o.geometry.attributes.aBuild || o.geometry.index) return;
      o.updateWorldMatrix(true, false);
      if (!o.matrixWorld.equals(ORIGIN)) return;
      o.geometry.setAttribute('aBuild', new THREE.BufferAttribute(buildingsOf(o.geometry.attributes.position.array, o.geometry.attributes.normal.array, o.userData.told), 3));
    });
  });
  return { on: () => true, night: () => night.value };
}
