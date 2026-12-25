'use strict';
/* Rocks a road passes between, or by: lm.rocks, [{ pts: [[latitude, longitude], ...], h, c }, ...], each its outline on the
   ground, how high it stands over it and its colour; lm.stain the streaks down their faces, lm.bush what grows on their
   ledges. A cliff nearly to its top, a rock is broken by the places its corners stand at, the same every time; none of its
   corners comes nearer the road than ROCKGATE_CLEAR_M past its edge. */
const ROCKGATE_CLEAR_M = 1.2, ROCKGATE_STEP_M = 3.4, ROCKGATE_FOOT_M = 1.5, ROCKGATE_BUMP_M = 3.4, ROCKGATE_JAG_M = 1.5, ROCKGATE_LEDGE = .5;
const ROCKGATE_ROWS = [[0, 1.02], [.14, 1], [.3, .97], [.46, .95], [.62, .92], [.78, .85], [.9, .7], [1, .42]]; // how high of its height, how wide of its outline
addObject('rockgate', (G, lm, T, { land }) => {
  G.userData.spread = true; // each stands on its own land
  const P = [], C = [], c = new THREE.Color(), stain = new THREE.Color(lm.stain), bush = new THREE.Color(lm.bush), y0 = G.position.y;
  const a = new THREE.Vector3(), b = new THREE.Vector3(), n = new THREE.Vector3();
  lm.rocks.forEach(rock => {
    const q = rock.pts.map(p => xzOf(T, p)), ring = along([...q, q[0]], ROCKGATE_STEP_M).slice(0, -1), N = ring.length, own = new THREE.Color(rock.c);
    const cx = ring.reduce((s, p) => s + p.x, 0) / N, cz = ring.reduce((s, p) => s + p.z, 0) / N, foot = land(cx, cz);
    const rows = ROCKGATE_ROWS.map(([up, wide], r) => ring.map((p, i) => {
      const from = Math.hypot(p.x - cx, p.z - cz) || 1, k = wide + ((vnoise(p.x * .14 + up * 6, p.z * .14) - .5) * ROCKGATE_BUMP_M + (hash2(i, r) - .5) * ROCKGATE_JAG_M) / from;
      let x = cx + (p.x - cx) * k, z = cz + (p.z - cz) * k;
      const near = routeNearest(T, x, z), half = halfAt(T, near.s) + ROCKGATE_CLEAR_M;
      if (near.d < half) { // back to that side of the road its middle is on
        const o = sampleAt(T, near.s, {}), side = (cx - o.x) * o.rx + (cz - o.z) * o.rz < 0 ? -half : half; x = o.x + o.rx * side; z = o.z + o.rz * side;
      }
      const y = up ? foot + rock.h * up * (.7 + .5 * vnoise(p.x * .08, p.z * .08)) + (hash2(r, i) - .5) * ROCKGATE_JAG_M : Math.min(foot, land(x, z)) - ROCKGATE_FOOT_M;
      return [x - lm.x, y - y0, z - lm.z];
    }));
    // a face in its own light, streaked down by the place it stands at; green where it lies flat enough for a bush
    const face = (p, u, v, w) => {
      a.set(v[0] - u[0], v[1] - u[1], v[2] - u[2]); b.set(w[0] - u[0], w[1] - u[1], w[2] - u[2]); n.crossVectors(a, b).normalize();
      const grows = Math.abs(n.y) > ROCKGATE_LEDGE && vnoise(u[0] * .3, u[2] * .3) > .55, streak = vnoise(p.x * .5, p.z * .5 + u[1] * .05) > .58;
      c.copy(own).multiplyScalar(.74 + .42 * hash2(u[0] + v[1], w[2])).lerp(stain, streak ? .6 : 0).lerp(bush, grows ? .8 : 0);
      [u, v, w].forEach(([x, y, z]) => { P.push(x, y, z); C.push(c.r, c.g, c.b); });
    };
    const top = [cx - lm.x, foot + rock.h * .98 - y0, cz - lm.z], last = rows[rows.length - 1];
    ring.forEach((p, i) => {
      const j = (i + 1) % N;
      for (let r = 0; r + 1 < rows.length; r++) { face(p, rows[r][i], rows[r + 1][i], rows[r][j]); face(p, rows[r + 1][i], rows[r + 1][j], rows[r][j]); }
      face(p, last[i], top, last[j]);
    });
  });
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3)); g.computeVertexNormals();
  G.add(new THREE.Mesh(g, new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide })));
});
