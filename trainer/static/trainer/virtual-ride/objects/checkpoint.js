'use strict';
/* A checkpoint where the route turns back and the road goes on without it, each part where the map gives it: a lift gate
   shut across that road (lm.gate, its two ends, the last the booth's), the guard's booth beside it (lm.booth), a mesh
   fence (lm.fence, lines of posts), the house behind (lm.house, as objects/house.js has one) and the walk to it (lm.walk). And, for a joke, an old devil by
   the booth (lm.devil, his place, and lm.looks, the place he looks to): horns, a tail, a pitchfork, leaning out from under
   his palm to see who has come. */
const CHECKPOINT = { arm: 1.02, stripe: .75, booth: 2, tall: 2.45, fence: 2.2, post: 2.4, red: 0xc3323b, white: 0xeeeeea, green: 0x1f3a30 };
const DEVIL = { tall: 1.9, skin: 0x9c1f18, fur: 0x43110f, horn: 0xe6d8b4, hair: 0xb9b4ab, dark: 0x1c0a08, eye: 0xffd23f, steel: 0x8f9499, wood: 0x7a5a38, forward: .34, aside: .24 };
addObject('checkpoint', (G, lm, T, { land }) => {
  const { at, part } = sightParts(G, lm, T, land), C = CHECKPOINT;
  // the gate: along x from the far end to the booth's, its front (+z) to the riders
  const [far, near] = lm.gate.map(at), ux = near.x - far.x, uz = near.z - far.z, span = Math.hypot(ux, uz), turn = Math.atan2(-uz, ux);
  const level = Math.max(far.y, near.y);
  part('gate', { x: near.x, y: level, z: near.z }, turn, (k, root) => {
    k.box(.42, 1.15 + root, .42, C.white, .35, -root, 0); k.box(.46, .12, .46, C.green, .35, 1.15, 0); // its machine
    for (let n = 0, x = 0; x < span; n++, x += C.stripe) { const w = Math.min(C.stripe, span - x); k.box(w, .12, .08, n % 2 ? C.white : C.red, -x - w / 2, C.arm - .06, .02); }
    k.box(.1, C.arm - .06 + root, .1, C.green, -span - .06, -root, 0); [-1, 1].forEach(s => k.box(.1, .3, .04, C.green, -span - .06, C.arm - .06, .02 + s * .07)); // the rest its end lies in
    k.cyl(.27, .27, .03, C.red, -span / 2, C.arm, .08, 16, Math.PI / 2); k.box(.4, .1, .02, C.white, -span / 2, C.arm - .05, .12); // no way through
  });
  // the booth: windows all round over a panelled foot, a flat roof wider than it
  const b = at(lm.booth);
  part('booth', b, turn, (k, root) => {
    const w = C.booth, h = C.tall;
    k.box(w, h + root, w, 0xe4e2d8, 0, -root, 0); k.box(w + .04, .75, w + .04, C.green, 0, 0, 0); k.box(w + .6, .16, w + .6, C.green, 0, h, 0);
    k.box(w * .8, .95, w + .06, 0x2b3a44, 0, 1.05, 0); k.box(w + .06, .95, w * .8, 0x2b3a44, 0, 1.05, 0);
  });
  // the fence: square posts, wires between them
  const wires = [], posts = [];
  lm.fence.forEach(line => line.map(at).forEach((p, i, q) => {
    if (!i) { posts.push(p); return; }
    const a = q[i - 1], L = Math.hypot(p.x - a.x, p.z - a.z), n = Math.max(1, Math.round(L / C.post));
    for (let k = 1; k <= n; k++) { const f = k / n, x = a.x + (p.x - a.x) * f, z = a.z + (p.z - a.z) * f, e = { x, z, y: land(lm.x + x, lm.z + z) }; wires.push([posts[posts.length - 1], e]); posts.push(e); }
  }));
  part('fence', { x: 0, y: 0, z: 0 }, 0, k => posts.forEach(p => k.box(.08, C.fence + .1 + SIGHT_ROOT_M, .08, C.green, p.x, p.y - SIGHT_ROOT_M, p.z)), false);
  const P = [], U = [];
  wires.forEach(([a, e]) => {
    const w = Math.hypot(e.x - a.x, e.z - a.z) / FENCE_TILE.mesh[0], q = [[a, 0, 0], [e, w, 0], [a, 0, 1], [a, 0, 1], [e, w, 0], [e, w, 1]];
    q.forEach(([p, u, v]) => { P.push(p.x, p.y + v * C.fence, p.z); U.push(u, v); });
  });
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(U, 2)); g.computeVertexNormals();
  const mesh = FENCES.mesh(); mesh.vertexColors = false; mesh.color.set(C.green); G.add(new THREE.Mesh(g, mesh));
  // the walk to the house, and the house
  const [w0, w1] = lm.walk.map(at), wl = Math.hypot(w1.x - w0.x, w1.z - w0.z), slabs = Math.ceil(wl / 1.2);
  part('walk', { x: 0, y: 0, z: 0 }, 0, k => { for (let i = 0; i < slabs; i++) { const f = (i + .5) / slabs, x = w0.x + (w1.x - w0.x) * f, z = w0.z + (w1.z - w0.z) * f; k.box(wl / slabs - .04, .3, .8, 0xcfcac0, x, land(lm.x + x, lm.z + z) - .24, z, -Math.atan2(w1.z - w0.z, w1.x - w0.x)); } }, false);
  const plan = planOf(lm.house.outline.map(at)); part('house', plan, plan.turn, (k, root) => houseShapes(k, plan, root, lm.house));
  if (!lm.devil) return;
  const d = at(lm.devil), to = at(lm.looks);
  const old = part('devil', d, Math.atan2(to.x - d.x, to.z - d.z), devilShapes);
  // he leans out from the hips, forward and to the gate's side, his head held level
  const { trunk, head } = old.userData.parts; head.position.sub(trunk.position); trunk.add(head);
  trunk.rotation.set(DEVIL.forward, 0, -DEVIL.aside); head.rotation.set(-DEVIL.forward * .8, 0, DEVIL.aside * .4);
  old.updateMatrixWorld(true); old.scale.setScalar(DEVIL.tall / (new THREE.Box3().setFromObject(head).max.y - d.y));
});
// The devil, 1.9 m to his horns' tips: an old goat of the fairy tales, no face of a man's -- a long muzzle, a beard and
// brows gone grey, one horn broken, bandy legs on hooves. His front along +z, his right hand over his eyes, the left on
// a pitchfork
function devilShapes(k) {
  const { skin, fur, horn, hair, dark, eye, steel, wood } = DEVIL;
  [-1, 1].forEach(s => { // a goat's legs: the thigh forward, the shank back, a hoof
    k.cyl(.12, .15, .46, fur, s * .17, .46, .12, 6, -.34, -s * .1); k.cyl(.07, .1, .42, fur, s * .19, .1, -.04, 6, .38); k.cyl(.1, .07, .13, dark, s * .19, 0, -.03, 6);
  });
  k.ball(.2, fur, 0, .88, 0, 1.05, .9, .9);
  // the tail, up behind him to one side, a barb at its end
  [[.02, .9, -.16, -2.1, .35], [.12, .72, -.42, -1.25, .5], [.28, .82, -.68, -.35, .45], [.42, 1.1, -.78, .25, .2]].forEach(([x, y, z, rx, rz], i) => k.cyl(.045 - i * .006, .04 - i * .006, .36, skin, x, y, z, 5, rx, -rz));
  k.cone(.1, .22, skin, .47, 1.42, -.69, 4, .2);
  k.part('trunk', 0, .9, 0);
  k.ball(.21, skin, 0, 1.06, .02, 1.05, 1.15, .9); k.ball(.17, 0xb8453a, 0, 1.03, .1, 1, 1, .8); k.ball(.23, skin, 0, 1.3, 0, 1.15, .85, .85); // belly and chest
  k.ball(.13, skin, 0, 1.42, -.1, 1.5, .8, 1); k.cyl(.09, .075, .2, skin, 0, 1.4, .04, 6, .5); // a hump, a neck
  k.cyl(.075, .06, .3, skin, -.23, 1.38, .02, 6, .9, .8); k.cyl(.06, .045, .36, skin, -.44, 1.56, .25, 6, .35, -1.15); k.box(.2, .035, .13, skin, -.1, 1.72, .36, 0, .1); // the right arm: elbow out, the palm over his eyes
  k.cyl(.075, .06, .3, skin, .23, 1.38, .02, 6, 2.2, -.5); k.cyl(.055, .045, .3, skin, .34, 1.2, .24, 6, 1.25, -.35); k.ball(.07, skin, .45, 1.29, .5, 1, 1, 1, 6); // the left, its fist on the shaft
  k.cyl(.02, .02, 2.05, wood, .46, -.05, .5, 5, 0); k.box(.36, .035, .035, steel, .46, 2, .5); [-.16, 0, .16].forEach(x => k.cone(.022, .34, steel, .46 + x, 2.02, .5, 4)); // the pitchfork
  k.part('head', 0, 1.55, .1);
  k.ball(.145, skin, 0, 1.62, .13, .95, 1.05, 1); k.ball(.1, skin, 0, 1.56, .26, .85, .75, 1.3); // the skull and a goat's muzzle
  k.cone(.045, .15, skin, 0, 1.6, .33, 5, 2.1); k.box(.12, .02, .03, dark, 0, 1.52, .36); k.cone(.018, .05, horn, .03, 1.525, .375, 4, Math.PI); // a hooked nose, a grin, a tooth left
  k.cone(.07, .3, hair, 0, 1.52, .29, 5, Math.PI - .15); [-1, 1].forEach(s => {
    k.ball(.036, eye, s * .065, 1.645, .235, 1, 1, .7, 6); k.ball(.016, dark, s * .063, 1.643, .262, 1, 1.4, .6, 5); // yellow eyes under grey brows
    k.box(.1, .03, .05, hair, s * .07, 1.69, .235, 0, 0, s * .35); k.cone(.045, .24, skin, s * .12, 1.62, .1, 4, 0, -s * 1.75); k.ball(.05, hair, s * .13, 1.67, .05, .7, 1, 1, 5);
  });
  // horns up and back in an arc; the left one broken
  const arc = [[.075, 1.72, .11, -.1, .55], [.125, 1.8, .1, -.45, .3], [.15, 1.88, .06, -.85, 0], [.15, 1.94, -.01, -1.3, -.3]];
  arc.forEach(([x, y, z, rx, rz], i) => { const r = .042 - i * .009; [-1, 1].forEach(s => { if (s > 0 && i > 1) return; k.cyl(r, r - .009, .1, horn, s * x, y, z, 6, rx, -s * rz); }); });
}
