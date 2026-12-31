'use strict';
/* A city's jubilee arch: a pavilion of paired columns on pedestals, a gilded tree of scrolls with apples in its midst, and
   a wing from each of its ends, turned a little back, with a gilded openwork panel of green and red stones between its
   columns -- all on a low terrace of granite, the same from both its faces. lm.line: the middles of its first wing's far
   end, of the pavilion's two ends and of the last wing's; lm.deep, metres through the pavilion and through a wing;
   lm.h its height; lm.words, { ru, kk, en }, each the two gilded over the left wing and over the right one as whoever looks at a face has them. */
const PORTICO = { stone: 0xe2d7be, shade: 0xc9bb9b, granite: 0x7f4c42, gold: 0xcfa02f, bronze: 0x8f6c22, post: 0x9a5a33, terrace: .45, step: .15, pedestal: 1.1, beam: .95, wing: .84, hang: .35, stones: ['#1f7a58', '#8e2f2f'] };
addObject('portico', (G, lm, T, { land }) => {
  const { at, part } = sightParts(G, lm, T, land), C = PORTICO, pts = lm.line.map(at), [deep, thin] = lm.deep, floor = Math.max(...pts.map(p => p.y)) + C.terrace;
  const column = (k, x, z, foot, top, r) => { k.cyl(r, r * .84, top - foot - .45, C.stone, x, foot + .12, z, 8); k.box(r * 2.6, .14, r * 2.6, C.shade, x, foot, z); k.cyl(r * .9, r * 1.45, .34, C.shade, x, top - .36, z, 8); };
  const stretch = (a, b) => { const L = Math.hypot(b.x - a.x, b.z - a.z); return { L, p: { x: (a.x + b.x) / 2, y: floor, z: (a.z + b.z) / 2 }, turn: Math.atan2(a.z - b.z, b.x - a.x) }; }; // its own x from a to b
  const beam = (k, L, d, foot, tall) => { k.box(L, tall * .72, d, C.stone, 0, foot, 0); k.box(L + .24, tall * .1, d + .24, C.shade, 0, foot + tall * .72, 0); k.box(L + .55, tall * .18, d + .55, C.stone, 0, foot + tall * .82, 0); };
  const terrace = (k, root, L, d) => { k.box(L + .4, root, d + .9, C.granite, 0, -root, 0); [1, 2].forEach(i => k.box(L * .62, C.terrace - C.step * i + root - C.terrace, d + .9 + i * .7, C.granite, 0, -root, 0)); };
  const mid = stretch(pts[1], pts[2]);
  part('pavilion', mid.p, mid.turn, (k, root) => {
    const { L } = mid, top = lm.h - C.terrace - C.beam;
    terrace(k, root, L, deep); beam(k, L, deep, top, C.beam);
    [-1, 1].forEach(s => [-1, 1].forEach(q => { const x = s * (L / 2 - .85), z = q * (deep / 2 - .38); k.box(1.6, C.pedestal, .74, C.stone, x, 0, z); k.box(1.75, .12, .88, C.shade, x, C.pedestal, z); [-.42, .42].forEach(o => column(k, x + o, z, C.pedestal + .12, top, .27)); }));
    k.cyl(1.05, 1.05, .55, C.granite, 0, 0, 0, 12); k.cyl(.3, .12, 1.7, C.gold, 0, .55, 0, 8); // the tree: its trunk, then scrolls of it with an apple in each
    [[-.42, 1.75, .42, 3.7, 0], [.5, 1.95, .5, -.6, .5], [-.5, 2.75, .46, 2.9, .9], [.42, 2.95, .4, .2, -.5], [0, 3.35, .3, 1.4, 1.3], [-.36, 1.45, .26, 3.4, -.8]].forEach(([x, y, r, from, turn], i) => {
      k.torus(r, .12, i % 2 ? C.bronze : C.gold, x, y, 0, 4.6, 0, turn, from, 9); k.ball(.13, C.gold, x, y - r * .35, .1, 1, 1, 1, 5);
    });
  });
  const face = (w, h, draw, both) => new THREE.Mesh(new THREE.PlaneGeometry(w, h), Object.assign(new THREE.MeshLambertMaterial({ map: canvasTex(512, Math.round(512 * h / w), draw), alphaTest: .4 }), both ? { side: THREE.DoubleSide } : {}));
  [[pts[0], pts[1], 0], [pts[3], pts[2], 1]].forEach(([end, near, i]) => { // a wing, its far end first
    const w = i ? stretch(near, end) : stretch(end, near), out = i ? 1 : -1, { L } = w, top = lm.h * C.wing - C.terrace - C.beam;
    const wing = part('wing', w.p, w.turn, (k, root) => {
      terrace(k, root, L, thin); beam(k, L, thin * .62, top, C.beam);
      const x = out * (L / 2 - .45); k.box(.86, C.pedestal, .86, C.stone, x, 0, 0); k.box(1, .12, 1, C.shade, x, C.pedestal, 0); column(k, x, 0, C.pedestal + .12, top, .3);
      column(k, -out * (L / 2 - 1.1), 0, .1, top, .3);
      k.box(L - 2.4, .5, .5, C.stone, out * .3, 0, 0); [.5, top - C.hang].forEach(y => [-.36, -.12, .12, .36].forEach(f => k.box(.1, C.hang, .1, C.post, out * .3 + (L - 2.4) * f, y, 0))); // the parapet under the panel, the short posts under and over it
    });
    const pw = L - 2.6, ph = top - C.hang * 2 - .5, panel = face(pw, ph, (c, cw, ch) => { // the openwork: scrolls in a frame, stones set in them
      const r = rng(11 + i), bar = ch * .07; c.strokeStyle = '#c9982a'; c.lineCap = 'round';
      for (let n = 0; n < 46; n++) { const x = r() * cw, y = bar + r() * (ch - 2 * bar), q = ch * (.07 + r() * .1), a = r() * 6.3; c.lineWidth = ch * .045; c.strokeStyle = n % 3 ? '#c9982a' : '#8f6c22'; c.beginPath(); c.arc(x, y, q, a, a + 4); c.stroke(); }
      for (let n = 0; n < 16; n++) { c.fillStyle = C.stones[n % 2]; c.beginPath(); c.ellipse(cw * (n + .5) / 16, ch * (.2 + r() * .6), ch * .035, ch * .045, r() * 3, 0, 7); c.fill(); }
      c.fillStyle = '#c9982a'; c.fillRect(0, 0, cw, bar); c.fillRect(0, ch - bar, cw, bar); c.fillRect(0, 0, bar * .6, ch); c.fillRect(cw - bar * .6, 0, bar * .6, ch);
    }, true);
    panel.position.set(out * .3, .5 + C.hang + ph / 2, 0); wing.add(panel);
    [1, -1].forEach(s => { // the words over it on both its faces: from behind, its left wing is its right
      const said = face(L - 1, .5, (c, cw, ch) => { c.fillStyle = '#b98a2c'; c.textAlign = 'center'; c.textBaseline = 'middle'; let size = ch * 1.1; c.font = '700 ' + size + 'px Golos Text, sans-serif'; const word = written(lm.words)[s > 0 ? i : 1 - i]; size *= Math.min(1, cw * .96 / c.measureText(word).width); c.font = '700 ' + size + 'px Golos Text, sans-serif'; c.fillText(word, cw / 2, ch / 2); });
      said.position.set(0, top + C.beam * .36, s * (thin * .31 + .03)); if (s < 0) said.rotation.y = Math.PI; wing.add(said);
    });
  });
});
