// Grass by the road on medium and high (issue #618, T042): tufts of blades round the rider on a real map's green land,
// swaying in the wind -- where the web's land is one flat green. They grow where the land is painted green (not on rock,
// snow, sand or a town's ground), off the road and its shoulders, each in its place by the place itself: the same tufts
// stand there for every rider and on every pass. Only those near the camera are drawn, laid again as it moves on.
import { drawnLand, landGrid, topOf } from './rocks.js';

const CELL_M = 0.5, REACH_M = { medium: 22, high: 36 }, MOVE_M = 4, CLEAR_M = 1.5, BLADES = 6;

// a number 0 to 1 that belongs to a cell of the land: the same on every computer
export function cellRandom(i, j, salt = 0) {
  let h = (Math.imul(i, 374761393) + Math.imul(j, 668265263) + Math.imul(salt + 1, 2147483647)) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}
// whether a colour of the land is grass: green leading red and blue, and not pale (snow, sand)
export const isGrass = (r, g, b) => g > r * 1.04 && g > b * 1.1 && r + g + b < 1.9;

export function startGrass() {
  const THREE = window.THREE, reach = REACH_M[quality()];
  if (!reach) return { count: () => 0 };
  const side = Math.ceil(reach * 2 / CELL_M), most = side * side;
  // a tuft: a few blades from one foot, each a narrow leaf leaning its own way, darker at the foot
  const tuft = (() => {
    const P = [], C = [], next = rng(11);
    for (let k = 0; k < BLADES; k++) {
      const a = k / BLADES * Math.PI + next() * 0.6, lean = 0.15 + next() * 0.35, tall = 0.65 + next() * 0.6, w = 0.07;
      const cx = Math.cos(a), cz = Math.sin(a), tip = [cz * lean, tall, -cx * lean];
      // each leaf twice, facing either way: drawn from both sides with one light on both (a two-sided material turns
      // the back's light away, and half the tufts stood black)
      P.push(-cx * w, 0, -cz * w, cx * w, 0, cz * w, tip[0], tip[1], tip[2], cx * w, 0, cz * w, -cx * w, 0, -cz * w, tip[0], tip[1], tip[2]);
      for (let face = 0; face < 2; face++) C.push(0.8, 0.84, 0.72, 0.8, 0.84, 0.72, 1.1, 1.16, 0.92);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3));
    // lit as the land under it is: its leaves' own faces, edge on to the sun, stood black on a bright slope
    g.setAttribute('normal', new THREE.Float32BufferAttribute(Array.from({ length: P.length / 3 }, () => [0, 1, 0]).flat(), 3));
    return g;
  })();
  const wind = { value: 0 }, blades = new THREE.MeshLambertMaterial({ vertexColors: true });
  blades.onBeforeCompile = shader => {
    shader.uniforms.grassWind = wind;
    // the blade's top swings with the wind, its foot stands: by its height in the tuft
    shader.vertexShader = 'uniform float grassWind;\n' + shader.vertexShader.replace('#include <begin_vertex>',
      '#include <begin_vertex>\n\t#ifdef USE_INSTANCING\n\tfloat sway = sin(grassWind + instanceMatrix[3][0] * 0.7 + instanceMatrix[3][2] * 0.9) * 0.16 * position.y;\n\ttransformed.x += sway; transformed.z += sway * 0.6;\n\t#endif');
  };
  blades.customProgramCacheKey = () => 'grass-wind';
  let built = null, mesh = null, ground = null, grid = null, colours = null, laidAt = null, count = 0;
  const M = new THREE.Matrix4(), P = new THREE.Vector3(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0), tint = new THREE.Color();

  // the land's own colour at a point: its grid's nearest corner
  const landColour = (x, z) => {
    const i = Math.round((x - grid.x0) / (grid.x1 - grid.x0) * grid.nx), j = Math.round((z - grid.z0) / (grid.z1 - grid.z0) * grid.nz);
    if (i < 0 || j < 0 || i > grid.nx || j > grid.nz) return null;
    const n = i + (grid.nx + 1) * j;
    return [colours.getX(n), colours.getY(n), colours.getZ(n)];
  };
  function lay(T) {
    const cx = Math.round(camera.position.x / CELL_M), cz = Math.round(camera.position.z / CELL_M), half = (T.route.width || 8) / 2;
    let n = 0;
    for (let i = cx - side / 2; i < cx + side / 2; i++) for (let j = cz - side / 2; j < cz + side / 2; j++) {
      if (cellRandom(i, j) > 0.85) continue;
      const x = (i + cellRandom(i, j, 1)) * CELL_M, z = (j + cellRandom(i, j, 2)) * CELL_M, far = Math.hypot(x - camera.position.x, z - camera.position.z);
      if (far > reach) continue;
      const c = landColour(x, z);
      if (!c || !isGrass(c[0], c[1], c[2]) || routeGap(T, x, z) < half + CLEAR_M) continue;
      // smaller towards the edge of what is drawn: none pops into being as the rider comes
      const tall = (0.2 + 0.3 * cellRandom(i, j, 3)) * Math.min(1, (reach - far) / (reach * 0.3));
      mesh.setMatrixAt(n, M.compose(P.set(x, ground(x, z) - 0.02, z), Q.setFromAxisAngle(up, cellRandom(i, j, 4) * 6.283), S.set(tall * 1.8, tall, tall * 1.8)));
      // the land's green, a little lighter and yellower here and there
      const k = 0.92 + 0.22 * cellRandom(i, j, 5);
      mesh.setColorAt(n, tint.setRGB(Math.min(1, c[0] * k * 1.08), Math.min(1, c[1] * k), Math.min(1, c[2] * k * 0.8)));
      if (++n >= most) break;
    }
    mesh.count = count = n; mesh.instanceMatrix.needsUpdate = true; if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
  }
  appHooks.placed.push(() => {
    if (built !== world) {
      built = world; mesh = null; laidAt = null; count = 0;
      if (!world || !world.T || world.fair || !scenery) return;
      let land = null, fills = null; scenery.traverse(o => { if (o.isMesh && o.name === 'land') land = o; if (o.isMesh && o.name === 'fills') fills = o; });
      grid = land && landGrid(land);
      if (!grid || !land.geometry.attributes.color) return;
      const drawn = drawnLand(land), slopes = fills && topOf(fills);
      ground = (x, z) => { const y = drawn(x, z), over = slopes ? slopes(x, z) : null; return over != null && over > y ? over : y; };
      colours = land.geometry.attributes.color;
      mesh = new THREE.InstancedMesh(tuft, blades, most);
      mesh.name = 'grass'; mesh.frustumCulled = false; mesh.receiveShadow = quality() === 'high'; mesh.count = 0;
      mesh.setColorAt(0, tint.set(0xffffff));
      scenery.add(mesh);
    }
    if (!mesh) return;
    wind.value = performance.now() / 700;
    if (!laidAt || Math.hypot(camera.position.x - laidAt.x, camera.position.z - laidAt.z) > MOVE_M) { laidAt = { x: camera.position.x, z: camera.position.z }; lay(world.T); }
  });
  return { count: () => count };
}
