'use strict';
/* A wind farm: a turbine at each of lm.stands, [latitude, longitude], its hub lm.h metres up, its three blades lm.span
   metres across, all faced into the wind (lm.wind, the bearing it blows from) and turning lm.rpm times a minute, each from
   an angle of its own, by the site's time (G.userData.tick, js/loop.js; the maintainer, 2026-12-27). Its tower, house and
   hub as a machine of 90 m has them, metres. */
const TURBINE = { c: 0xdfe3e0, foot: 2.1, top: 1.2, root: 4, house: [3.4, 4, 10.4], ahead: 4, hub: 1.65, blade: [.9, 1.7, .25], thick: .35 };
addObject('windfarm', (G, lm, T, { land, lam }) => {
  const { at } = sightParts(G, lm, T, land), B = TURBINE, stands = lm.stands.map(at), face = Math.PI - lm.wind * Math.PI / 180;
  const M = new THREE.Matrix4(), turn = new THREE.Matrix4().makeRotationY(face), c = lam(B.c);
  const each = (name, geometry, place) => {
    const m = new THREE.InstancedMesh(geometry, c, stands.length), lay = t => { stands.forEach((p, i) => m.setMatrixAt(i, place(p, i, t))); m.instanceMatrix.needsUpdate = true; };
    m.name = name; lay(0); G.add(m); return lay;
  };
  each('tower', new THREE.CylinderGeometry(B.top, B.foot, lm.h + B.root, 14).translate(0, (lm.h - B.root) / 2, 0), p => M.makeTranslation(p.x, p.y, p.z));
  each('house', new THREE.BoxGeometry(...B.house).translate(0, 0, B.ahead - B.hub - B.house[2] / 2), p => M.copy(turn).setPosition(p.x, p.y + lm.h, p.z));
  // the rotor before the house, its axis along z: a round hub and three blades, each widest a fifth of the way out
  const R = lm.span / 2, [foot, wide, tip] = B.blade, k = fairyKit();
  k.ball(B.hub, B.c, 0, 0, 0, 1, 1, 1.3, 10);
  [0, 1, 2].forEach(i => k.slab([[-foot, 0], [-wide * 1.5, R * .2], [-tip, R], [tip, R], [wide * .5, R * .2], [foot, 0]], B.thick, B.c, 0, 0, 0, 0, 0, i * 2 * Math.PI / 3));
  G.userData.tick = each('rotor', fairyMerge(k.parts[''].lit), (p, i, t) => M.makeRotationZ(-((t * lm.rpm / 60 + hash2(i, 3)) % 1) * 2 * Math.PI).premultiply(turn)
    .setPosition(p.x + Math.sin(face) * B.ahead, p.y + lm.h, p.z + Math.cos(face) * B.ahead));
});
