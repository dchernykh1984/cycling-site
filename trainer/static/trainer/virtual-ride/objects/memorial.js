'use strict';
/* What a village sets up in stone by the road -- a memorial, a welcome --, in metres, x along it and +z to its front, which
   lm.rot turns to the road:
     stones [[w, h, d, x, y, z, turn], ...]     blocks of rubble laid in mortar, a wall, a pillar, a step, a floor: stone,
                                                [colours], and joint, their stones' and their mortar's
     slabs [[w, h, d, x, y, z, lines], ...]     smooth stones, slab their colour, `lines` of writing cut in the front of each, too
                                                small to read, ink their colour
     flags [[x, z, { stripes, spot }], ...]     poles lm.pole metres tall, a flag on each that has one: its stripes' colours from
                                                the top down, the middle's spot
     bowl [x, y, z]                             a dark bowl for a fire
     board { text, w, h, x, y, z, c, ink }      an oval board with the village's greeting, as it is written there */
const MEMORIAL_FLAG = [1.5, .95], MEMORIAL_WAVE = .5;
addObject('memorial', (G, lm, T, { stone, figure, sink }) => {
  (lm.stones || []).forEach(([w, h, d, x, y, z, turn = 0]) => { stone(w, h, d, lm.stone, lm.joint, x, y, z).rotation.y = turn; });
  figure(k => {
    (lm.slabs || []).forEach(([w, h, d, x, y, z, lines = 0]) => {
      const low = y ? 0 : sink; k.box(w, h + low, d, lm.slab, x, y - low, z);
      for (let i = 0; i < lines; i++) k.slab([[-w * (.2 + .18 * hash2(i, lines)), 0], [w * (.2 + .18 * hash2(lines, i)), 0], [w * (.2 + .18 * hash2(lines, i)), h * .02], [-w * (.2 + .18 * hash2(i, lines)), h * .02]], 0, lm.ink, x, y + h * (.88 - .72 * i / lines), z + d / 2 + .01);
    });
    (lm.flags || []).forEach(([x, z, flag]) => {
      k.cyl(.06, .04, lm.pole + sink, '#e6e8ea', x, -sink, z, 6);
      if (!flag) return;
      const [w, h] = MEMORIAL_FLAG, each = h / flag.stripes.length, cloth = (pts, c, off) => k.slab(pts, 0, c, x, lm.pole - h - .15, z + off, -MEMORIAL_WAVE);
      flag.stripes.forEach((c, i) => cloth([[.05, h - each * (i + 1)], [w, h - each * (i + 1) - .25], [w, h - each * i - .25], [.05, h - each * i]], c, 0));
      if (flag.spot) [-1, 1].forEach(side => cloth([[w * .3, h * .42], [w * .5, h * .28], [w * .75, h * .5], [w * .5, h * .62]], flag.spot, side * .02));
    });
    if (lm.bowl) k.lathe([[.08, 0], [.22, .08], [.3, .22], [.26, .22]], '#2c2a28', ...lm.bowl, 10);
  });
  if (!lm.board) return;
  const { text, w, h, x, y, z, c, ink } = lm.board, tex = canvasTex(512, Math.round(512 * h / w), (g, cw, ch) => {
    g.fillStyle = c; g.fillRect(0, 0, cw, ch); g.strokeStyle = g.fillStyle = ink; g.lineWidth = ch * .05; g.beginPath(); g.ellipse(cw / 2, ch / 2, cw * .46, ch * .43, 0, 0, Math.PI * 2); g.stroke();
    g.font = '700 ' + Math.round(ch * .36) + 'px Golos Text, sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(text, cw / 2, ch * .52, cw * .78);
  });
  // the greeting on both its faces, neither read in a mirror
  const face = printed(new THREE.MeshBasicMaterial({ map: tex })), oval = new THREE.CircleGeometry(.5, 24).scale(w, h, 1);
  [0, Math.PI].forEach(turn => { const side = new THREE.Mesh(oval, face); side.position.set(x, y, z); side.rotation.y = turn; G.add(side); });
});
