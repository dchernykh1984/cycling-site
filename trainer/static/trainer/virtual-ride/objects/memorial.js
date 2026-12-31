'use strict';
/* What a village sets up in stone by the road -- a memorial, a welcome --, in metres, x along it and +z to its front, which
   lm.rot turns to the road:
     stones [[w, h, d, x, y, z, turn], ...]     blocks of rubble laid in mortar, a wall, a pillar, a step, a floor: stone,
                                                [colours], and joint, their stones' and their mortar's
     slabs [[w, h, d, x, y, z, lines], ...]     smooth stones, slab their colour, `lines` of writing cut in the front of each, too
                                                small to read, ink their colour
     flags [[x, z, { stripes, spot }], ...]     poles lm.pole metres tall, a flag waving on each that has one: its stripes' colours
                                                from the top down, the middle's spot
     bowl [x, y, z]                             a dark bowl for a fire
     board { text, w, h, x, y, z, c, ink }      an oval board with the village's greeting, { ru, kk, en }, on a line or two ("\n") */
const MEMORIAL_FLAG = [1.5, .95], MEMORIAL_WAVE = .5;
addObject('memorial', (G, lm, T, { stone, figure, sink }) => {
  (lm.stones || []).forEach(([w, h, d, x, y, z, turn = 0]) => { stone(w, h, d, lm.stone, lm.joint, x, y, z).rotation.y = turn; });
  const waves = [];
  figure(k => {
    (lm.slabs || []).forEach(([w, h, d, x, y, z, lines = 0]) => {
      const low = y ? 0 : sink; k.box(w, h + low, d, lm.slab, x, y - low, z);
      for (let i = 0; i < lines; i++) k.slab([[-w * (.2 + .18 * hash2(i, lines)), 0], [w * (.2 + .18 * hash2(lines, i)), 0], [w * (.2 + .18 * hash2(lines, i)), h * .02], [-w * (.2 + .18 * hash2(i, lines)), h * .02]], 0, lm.ink, x, y + h * (.88 - .72 * i / lines), z + d / 2 + .01);
    });
    (lm.flags || []).forEach(([x, z, flag]) => {
      k.cyl(.06, .04, lm.pole + sink, '#e6e8ea', x, -sink, z, 6);
      if (flag) waves.push(sightFlag(G, ...MEMORIAL_FLAG, x, lm.pole - MEMORIAL_FLAG[1] - .15, z, -MEMORIAL_WAVE, (g, w, h) => {
        flag.stripes.forEach((c, i, all) => { g.fillStyle = c; g.fillRect(0, Math.floor(h * i / all.length), w, Math.ceil(h / all.length)); });
        if (flag.spot) { g.fillStyle = flag.spot; g.beginPath(); [[.3, .55], [.5, .7], [.72, .42], [.5, .33]].forEach(([a, b]) => g.lineTo(w * a, h * b)); g.fill(); }
      }));
    });
    if (lm.bowl) k.lathe([[.08, 0], [.22, .08], [.3, .22], [.26, .22]], '#2c2a28', ...lm.bowl, 10);
  });
  if (waves.length) { G.userData.tick = t => waves.forEach(wave => wave(t)); G.userData.tick(0); }
  if (!lm.board) return;
  const { text, w, h, x, y, z, c, ink } = lm.board, tex = canvasTex(512, Math.round(512 * h / w), (g, cw, ch) => {
    g.fillStyle = c; g.fillRect(0, 0, cw, ch); g.strokeStyle = g.fillStyle = ink; g.lineWidth = ch * .05; g.beginPath(); g.ellipse(cw / 2, ch / 2, cw * .46, ch * .43, 0, 0, Math.PI * 2); g.stroke();
    const rows = written(text).split('\n'), down = i => (i - (rows.length - 1) / 2) * size * 1.1, type = () => { g.font = '700 ' + size + 'px Golos Text, sans-serif'; };
    let size = ch * .36; type(); g.textAlign = 'center'; g.textBaseline = 'middle';
    // two rows as large as they stand whole in the oval, their corners in it
    while (rows.length > 1 && rows.some((row, i) => Math.hypot(g.measureText(row).width / 2 / (cw * .43), (Math.abs(down(i)) + size * .45) / (ch * .39)) > 1)) { size *= .97; type(); }
    rows.forEach((row, i) => g.fillText(row, cw / 2, ch * .52 + down(i), cw * .78));
  });
  // the greeting on both its faces, neither read in a mirror
  const face = printed(new THREE.MeshBasicMaterial({ map: tex })), oval = new THREE.CircleGeometry(.5, 24).scale(w, h, 1);
  [0, Math.PI].forEach(turn => { const side = new THREE.Mesh(oval, face); side.position.set(x, y, z); side.rotation.y = turn; G.add(side); });
});
