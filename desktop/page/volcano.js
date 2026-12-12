// The kids' maps' volcano on medium and high (issue #618): the web's smooth cone (objects/volcano.js) as a mountain of
// rock -- ribs and gullies down its sides, a broken rim round its crater, lava running down the deepest gullies and
// lying in the crater, glowing by day and lighting the rim at night. The web's smoke stays. Its shape is the web's own
// outline (VOLCANO_KNEE, VOLCANO_CONE), cut by a seed of the volcano's size: the same for every rider.
const AROUND = 120, ROWS = 46, STREAMS = 6;
const ROCK_LOW = 0x5e4d3e, ROCK_HIGH = 0x2a2321, ASH = 0x4a2c24, LAVA = 0xff6a10, LAVA_HOT = 0xffc23a;

// the cone's outline from its foot to its rim: [radius, height] pairs in metres, the web's own
export function outline(r, h, sink, knee, cone) {
  return [[r * 1.02, -sink - 4], [r, 0], [r * 0.72, h * 0.12], [knee[0] * r, knee[1] * h], [cone[0][0] * r, cone[0][1] * h], [cone[1][0] * r, cone[1][1] * h]];
}
// a point of the outline, f from 0 (foot) to 1 (rim), by its length
export function along(line, f) {
  const lengths = line.slice(1).map((p, i) => Math.hypot(p[0] - line[i][0], p[1] - line[i][1])), total = lengths.reduce((a, b) => a + b, 0);
  let left = Math.min(1, Math.max(0, f)) * total;
  for (let i = 0; i < lengths.length; i++) {
    if (left <= lengths[i] || i === lengths.length - 1) { const k = lengths[i] ? Math.min(1, left / lengths[i]) : 0; return [line[i][0] + (line[i + 1][0] - line[i][0]) * k, line[i][1] + (line[i + 1][1] - line[i][1]) * k]; }
    left -= lengths[i];
  }
  return line[line.length - 1];
}
// how far the side stands out (+) or is cut in (-) at an angle, -1 to 1: ribs and gullies running down it
export function ribAt(angle, phases) {
  return 0.5 * Math.sin(angle * 7 + phases[0]) + 0.3 * Math.sin(angle * 13 + phases[1]) + 0.2 * Math.sin(angle * 29 + phases[2]);
}
// how deep the ribs cut at f up the side, in parts of the radius there: little at the foot, most half-way, less at the rim
export const ribDepth = f => 0.05 + 0.13 * Math.sin(Math.PI * Math.min(1, Math.max(0, f)) ** 0.8) ** 1.5;
// the angles of the deepest gullies, one in each sector round the cone: where the lava runs
export function gullies(phases, count) {
  return Array.from({ length: count }, (_, k) => {
    let best = 0, low = Infinity;
    for (let i = 0; i < 60; i++) { const a = (k + i / 60) * 2 * Math.PI / count, v = ribAt(a, phases); if (v < low) { low = v; best = a; } }
    return best;
  });
}

export function startVolcano(sky) {
  const THREE = window.THREE;
  if (quality() === 'low') return { count: () => 0 };
  let built = null, mine = [];
  appHooks.frame.push(() => {
    if (built !== world) {
      built = world; mine = [];
      if (world && world.fair && scenery) scenery.traverse(o => { if (o.userData && o.userData.volcano && !o.userData.rock) mine.push(dress(o)); });
    }
    if (!mine.length) return;
    const light = sky.light(), night = light ? 1 - Math.max(light.day, light.dusk * 0.4) : 0, beat = 0.5 + 0.5 * Math.sin(performance.now() / 900);
    for (const v of mine) {
      v.lava.set(LAVA).lerp(v.hot, 0.25 + 0.5 * beat); // the lava's slow pulse
      v.lamp.intensity = night * (22 + 8 * beat) * v.reach * v.reach; // its glow on the rim and the smoke, at night
    }
  });

  function dress(G) {
    const { r, h, sink } = G.userData.volcano, line = outline(r, h, sink, VOLCANO_KNEE, VOLCANO_CONE);
    const next = rng(Math.round(r * 7 + h)), phases = [next() * 6.28, next() * 6.28, next() * 6.28];
    // the web's cone and its lava put away, its smoke kept
    G.children.forEach(c => { if (!c.isMesh) c.visible = false; });
    const at = (f, a, lift = 0) => {
      const [rad, y] = along(line, f), out = rad * (1 + ribDepth(f) * ribAt(a, phases)) + lift;
      // the rim broken: teeth up and down round the crater
      const tooth = f > 0.93 ? h * 0.035 * (f - 0.93) / 0.07 * Math.sin(a * 17 + phases[1]) : 0;
      return [Math.sin(a) * out, y + tooth, Math.cos(a) * out];
    };
    const P = [], C = [], I = [], low = new THREE.Color(ROCK_LOW), high = new THREE.Color(ROCK_HIGH), ash = new THREE.Color(ASH), c = new THREE.Color();
    for (let j = 0; j <= ROWS; j++) {
      const shades = Array.from({ length: AROUND }, () => next()); // the ring closes on its first point: one shade there
      for (let i = 0; i <= AROUND; i++) {
        const f = j / ROWS, a = i / AROUND * Math.PI * 2, rib = ribAt(a, phases);
        P.push(...at(f, a));
        // darker up the cone and in its gullies, a burnt red under the rim, each point a shade of its own
        c.copy(low).lerp(high, Math.min(1, f * 1.25)).lerp(ash, f > 0.8 ? (f - 0.8) * 2.2 : 0).multiplyScalar(0.82 + 0.16 * rib + 0.1 * shades[i % AROUND]);
        C.push(c.r, c.g, c.b);
      }
    }
    const w = AROUND + 1;
    for (let j = 0; j < ROWS; j++) for (let i = 0; i < AROUND; i++) { const a = j * w + i; I.push(a, a + 1, a + w, a + 1, a + w + 1, a + w); }
    const cone = new THREE.BufferGeometry();
    cone.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); cone.setAttribute('color', new THREE.Float32BufferAttribute(C, 3)); cone.setIndex(I);
    const rock = new THREE.Mesh(cone.toNonIndexed(), new THREE.MeshLambertMaterial({ vertexColors: true, flatShading: true }));
    rock.geometry.computeVertexNormals(); rock.name = 'volcano'; rock.castShadow = rock.receiveShadow = quality() === 'high';
    // the crater: a bowl inside the rim, lava on its floor
    const [rimR, rimY] = along(line, 1), floorY = VOLCANO_CONE[3][1] * h, bowl = new THREE.Mesh(new THREE.CylinderGeometry(rimR * 0.98, rimR * 0.62, rimY - floorY, 40, 1, true), new THREE.MeshLambertMaterial({ color: 0x1c1716, side: THREE.BackSide }));
    bowl.position.y = (rimY + floorY) / 2;
    const lava = new THREE.MeshBasicMaterial({ color: LAVA }), pool = new THREE.Mesh(new THREE.CircleGeometry(rimR * 0.66, 32), lava);
    pool.rotation.x = -Math.PI / 2; pool.position.y = floorY + 1;
    // lava down the deepest gullies, lying on the rock: widest at the rim, thinning to its end part of the way down
    const flows = [];
    gullies(phases, STREAMS).forEach((a, k) => {
      const reach = 0.42 + 0.22 * ((k * 5) % 3) / 2, steps = 22, half = r * 0.016;
      for (let j = 0; j < steps; j++) {
        const f0 = 1 - reach * j / steps, f1 = 1 - reach * (j + 1) / steps, w0 = half * (1 - 0.6 * j / steps), w1 = half * (1 - 0.6 * (j + 1) / steps);
        const da0 = w0 / Math.max(1, along(line, f0)[0]), da1 = w1 / Math.max(1, along(line, f1)[0]);
        const q = [at(f0, a - da0, 1.6), at(f0, a + da0, 1.6), at(f1, a + da1, 1.6), at(f1, a - da1, 1.6)];
        flows.push(...q[0], ...q[1], ...q[2], ...q[0], ...q[2], ...q[3]);
      }
    });
    const streams = new THREE.BufferGeometry(); streams.setAttribute('position', new THREE.Float32BufferAttribute(flows, 3));
    const run = new THREE.Mesh(streams, lava); lava.side = THREE.DoubleSide;
    const lamp = new THREE.PointLight(0xff7a2a, 0, r * 1.2, 2); lamp.position.y = rimY + h * 0.04;
    G.add(rock, bowl, pool, run, lamp); G.userData.rock = true;
    return { lava: lava.color, hot: new THREE.Color(LAVA_HOT), lamp, reach: r / 100 };
  }
  return { count: () => mine.length };
}
