'use strict';
/* A fountain that plays by the road, by the site's time (sightJets, js/landmarks.js; the maintainer, 2026-12-27): its basin
   along lm.ring, [latitude, longitude] each, a kerb of stone lm.c round the water, and its jets, lm.jets, [latitude,
   longitude, metres high] each; with lm.dry no basin, each jet straight out of the paving. */
const FOUNTAIN = { kerb: .45, wide: .35, water: 0x48707c, foam: 0xf4f9fb, level: .3, spray: .5, near: 350, stream: [[.05, 0], [.05, .45], [.09, .8], [.14, .95], [.08, 1.02], [.01, 1.04]] };
addObject('fountain', (G, lm, T, { land }) => {
  const { at, part } = sightParts(G, lm, T, land), F = FOUNTAIN, ring = lm.dry ? [] : lm.ring.map(at), y = Math.max(...ring.map(p => p.y)); // over the highest of its ground
  if (!lm.dry) part('basin', { x: 0, y, z: 0 }, 0, (k, root) => {
    const mid = (F.kerb - root) / 2;
    ring.forEach((p, i) => { const q = ring[(i + 1) % ring.length]; k.bar([p.x, mid, p.z], [q.x, mid, q.z], F.wide, F.kerb + root, lm.c); });
    k.slab(ring.map(p => [p.x, -p.z]), 0, F.water, 0, F.level, 0, 0, -Math.PI / 2);
  });
  // each jet a stream, white with air, that swells at its top and breaks into drops falling round it
  const jets = lm.jets.map(([lat, lon, high]) => { const p = at([lat, lon]), to = lm.dry ? p.y : y + F.level; return { x: p.x, y: to + .02, z: p.z, high, up: Math.sqrt(2 * PHYS.g * high), out: [0, 0], to, wide: F.spray }; });
  const M = new THREE.Matrix4(), stream = new THREE.InstancedMesh(new THREE.LatheGeometry(F.stream.map(([r, h]) => new THREE.Vector2(r, h)), 7), new THREE.MeshLambertMaterial({ color: F.foam, transparent: true, opacity: .6, depthWrite: false }), jets.length);
  stream.name = 'streams'; G.add(stream);
  const drops = sightJets(G, jets, F.foam);
  G.userData.tick = t => {
    jets.forEach((j, i) => stream.setMatrixAt(i, M.makeScale(1, j.high * (.97 + .05 * Math.sin(t * 5 + i * 1.7)), 1).setPosition(j.x, j.y, j.z)));
    stream.instanceMatrix.needsUpdate = true; drops(t);
  };
  G.userData.tick.near = F.near; G.userData.tick(0);
});
