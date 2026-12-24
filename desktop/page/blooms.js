// Flowers made in the app, where no model fits (issue #618; the maintainer, 2026-12-13: the figures of a few balls and
// cones made anew): a tulip's cup of petals, a meadow flower's ray of them, lavender's spikes, a dandelion's clock,
// a bamboo's jointed stalks.
// A kids' map grows thousands of them near the rider, each its own colour: a model of a thousand triangles, or one
// with a picture, cannot be either. Each maker gives the pieces of one flower, its foot at 0, the colour of each --
// null for the piece the web paints each flower's own -- as desktop/page/props.js sets a model's parts.
const STEM = 0x4c9a2a, LEAF = 0x5fae36;

// a petal: a shallow shell, pointed, long by wide by deep, standing on its foot
function petal(THREE, long, wide, deep) {
  return new THREE.SphereGeometry(1, 5, 6, -Math.PI / 4, Math.PI / 2, 0, Math.PI).scale(wide, long / 2, deep).translate(0, long / 2, -deep * 0.72);
}
// a long leaf from the ground, bent over: a ribbon of a few stretches
function blade(THREE, long, wide, lean) {
  const g = new THREE.PlaneGeometry(wide, long, 1, 4).translate(0, long / 2, 0), at = g.attributes.position;
  for (let i = 0; i < at.count; i++) { const f = at.getY(i) / long; at.setXYZ(i, at.getX(i) * (1 - f * f * 0.85), at.getY(i) * Math.cos(lean * f), Math.sin(lean * f) * at.getY(i)); }
  return g;
}
// a narrow leaf of two triangles, widest at a third of its length
function leaf(THREE, long, wide) {
  const g = new THREE.PlaneGeometry(1, 1);
  g.attributes.position.copyArray([-wide / 2, long * 0.35, 0, 0, long, 0, 0, 0, 0, wide / 2, long * 0.35, 0]);
  return g;
}
const turned = (g, about, tilt = 0) => g.rotateX(tilt).rotateY(about);

export const BLOOMS = {
  // a tulip: a stem, two long leaves, a cup of six petals in two rings
  tulip(THREE) {
    const out = [[new THREE.CylinderGeometry(0.012, 0.016, 0.4, 5).translate(0, 0.2, 0), STEM]];
    [0.4, 3.5].forEach(a => out.push([turned(blade(THREE, 0.34, 0.075, 0.9), a), LEAF]));
    for (let i = 0; i < 6; i++) out.push([turned(petal(THREE, 0.13, 0.05, 0.022), i * Math.PI / 3 + (i % 2) * 0.2, i % 2 ? 0.2 : 0.08).translate(0, 0.38, 0), null]);
    return out;
  },
  // a meadow flower: a stem, a leaf or two, a ring of flat petals round a yellow middle, looking up and a little aside
  flower(THREE) {
    const head = [];
    for (let i = 0; i < 9; i++) head.push([turned(petal(THREE, 0.085, 0.03, 0.006).rotateX(1.25), i * Math.PI * 2 / 9), null]);
    head.push([new THREE.SphereGeometry(0.034, 8, 5, 0, Math.PI * 2, 0, Math.PI / 2).scale(1, 0.6, 1), 0xffcf2e]);
    const out = [[new THREE.CylinderGeometry(0.009, 0.012, 0.32, 5).translate(0, 0.16, 0), STEM]];
    [0.8, 3.6].forEach((a, k) => out.push([turned(blade(THREE, 0.16, 0.06, 1.1), a).translate(0, 0.03 + k * 0.05, 0), LEAF]));
    head.forEach(([g, colour]) => out.push([g.rotateX(0.35).translate(0, 0.32, 0), colour]));
    return out;
  },
  // lavender: a low grey-green bush, a dozen thin stalks out of it, each ending in a spike of small flowers
  lavender(THREE) {
    const out = [];
    for (let i = 0; i < 9; i++) out.push([turned(blade(THREE, 0.42, 0.05, 0.7), i * 0.7 + 0.2).translate(Math.sin(i * 2.4) * 0.08, 0, Math.cos(i * 2.4) * 0.08), 0x7f9a66]);
    for (let i = 0; i < 12; i++) {
      const a = i * 2.4, lean = 0.12 + (i % 4) * 0.09, tall = 0.62 + (i % 3) * 0.12, piece = g => turned(g, a, lean).translate(Math.sin(a) * 0.05, 0.05, Math.cos(a) * 0.05);
      out.push([piece(new THREE.CylinderGeometry(0.006, 0.008, tall, 4).translate(0, tall / 2, 0)), 0x6f8f4a]);
      for (let k = 0; k < 5; k++) out.push([piece(new THREE.OctahedronGeometry(0.03 - k * 0.003).scale(1, 1.5, 1).translate(0, tall + k * 0.05, 0)), null]);
    }
    return out;
  },
  // a clump of bamboo (the maintainer, 2026-12-24: the pack's model was square posts without a leaf): five jointed
  // stalks thinning to tips that bend over, tufts of narrow leaves hanging from their upper joints
  bamboo(THREE) {
    const out = [];
    [[0, 0, 8.2, 0.3], [0.5, 0.25, 7.1, 1.5], [-0.42, 0.36, 6.6, 2.8], [0.14, -0.5, 7.6, 4.2], [-0.5, -0.3, 5.7, 5.4]].forEach(([x, z, tall, way], stalk) => {
      const thick = y => 0.085 - 0.055 * y / tall, over = y => 1.1 * (y / tall) ** 3; // how far the stalk leans at a height
      const at = y => [x + Math.sin(way) * over(y), y, z + Math.cos(way) * over(y)];
      const culm = new THREE.CylinderGeometry(thick(tall), thick(0), tall, 5, 5, true).translate(0, tall / 2, 0), p = culm.attributes.position;
      for (let i = 0; i < p.count; i++) { const [dx, y, dz] = at(p.getY(i)); p.setXYZ(i, p.getX(i) + dx, y, p.getZ(i) + dz); }
      out.push([culm, 0x93bf45]);
      for (let joint = 0; joint < 8; joint++) {
        const y = tall * (0.06 + joint * 0.125), r = thick(y) * 1.3;
        out.push([new THREE.CylinderGeometry(r, r, 0.07, 5, 1, true).translate(...at(y)), 0x56772c]);
        if (joint < 2) continue;
        for (let k = 0; k < 7; k++) {
          const a = joint * 2.4 + stalk + (k % 2) * Math.PI + (k - 3) * 0.32, tilt = 1.25 + (k % 3) * 0.35, far = 0.12 + (k % 4) * 0.13, foot = at(y);
          out.push([turned(leaf(THREE, 0.62 + (k % 3) * 0.14, 0.13), a, tilt).translate(foot[0] + Math.sin(a) * far, foot[1] + 0.1 - far * 0.3, foot[2] + Math.cos(a) * far), 0x8cc84b]);
        }
      }
    });
    return out;
  },
  // a dandelion gone to seed, as tall as Thumbelina sees it: a hollow stem and a ball of seeds, each a spoke with a
  // tuft at its end -- seen through, not a white ball
  puff(THREE) {
    const out = [[new THREE.CylinderGeometry(0.05, 0.07, 4.2, 6).translate(0, 2.1, 0), 0x6aaf3a], [new THREE.SphereGeometry(0.2, 8, 6).translate(0, 4.9, 0), 0xd8d2c0]];
    const spoke = new THREE.Vector3();
    for (let i = 0; i < 70; i++) {
      // spread evenly over the ball (a spiral of points)
      const y = 1 - 2 * (i + 0.5) / 70, r = Math.sqrt(1 - y * y), a = i * 2.39996;
      spoke.set(Math.cos(a) * r, y, Math.sin(a) * r);
      const along = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), spoke);
      out.push([new THREE.CylinderGeometry(0.006, 0.006, 0.72, 3, 1, true).translate(0, 0.55, 0).applyQuaternion(along).translate(0, 4.9, 0), 0xf4f2ea]);
      // its tuft: three thin rays opened out like a little umbrella
      for (let k = 0; k < 3; k++) out.push([new THREE.PlaneGeometry(0.2, 0.014).rotateX(Math.PI / 2).rotateY(k * Math.PI / 3).translate(0, 0.93, 0).applyQuaternion(along).translate(0, 4.9, 0), 0xffffff]);
    }
    return out;
  },
};
