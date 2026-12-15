'use strict';
/* The sports mosaic panel on the road up to Medeu (1975, Moldakhmet Kenbaev and Nikolai Chivchinsky: OpenStreetMap
   node 10120531179), as the maintainer's photo shows it (2026-11-30): its tesserae in a white frame on four posts,
   the plaque about it below them, on a low stone plinth, its face to the road. Its figures -- runners, gymnasts with
   hoops, basketball players, a skier with his skis, two cyclists, a climber in red and a speed skater -- are drawn
   simply, where the photo has them. Its sizes are read off the photo against a width of lm.w metres (3 unless given),
   itself a guess: the photo gives no measure. */
const MOSAIC_PLINTH_H = .33, MOSAIC_PLAQUE_LOW = .56, MOSAIC_PLAQUE_H = 1.15, MOSAIC_PANEL_H = 5;
addObject('mosaic', (G, lm, T, { lam, box }) => {
  const w = lm.w || 3, frame = lam(0xe6e3da), low = MOSAIC_PLAQUE_LOW + MOSAIC_PLAQUE_H + .1;
  box(w + .5, MOSAIC_PLINTH_H, 1.3, 0x55595e); // the plinth
  [-1, -.4, .4, 1].forEach(k => box(.16, low + .2 - MOSAIC_PLINTH_H, .16, 0xd8d4c8, k * (w / 2 - .35), MOSAIC_PLINTH_H, -.12));
  // the plaque: three columns of words, too small to read from the road
  const plaque = canvasTex(512, 192, (c, cw, ch) => {
    c.fillStyle = '#efeee9'; c.fillRect(0, 0, cw, ch); c.strokeStyle = '#b9b6ad'; c.lineWidth = 6; c.strokeRect(3, 3, cw - 6, ch - 6);
    c.fillStyle = '#8f8c86';
    for (let col = 0; col < 3; col++) for (let row = 0; row < 9; row++) if (row !== 4) c.fillRect(24 + col * 164, 26 + row * 16, 120 - (row * 37 % 40), 6);
  });
  const edge = lam(0xe9e8e2), board = new THREE.Mesh(new THREE.BoxGeometry(w + .3, MOSAIC_PLAQUE_H, .1), [edge, edge, edge, edge, printed(new THREE.MeshBasicMaterial({ map: plaque })), edge]);
  board.position.y = MOSAIC_PLAQUE_LOW + MOSAIC_PLAQUE_H / 2; G.add(board);
  // the panel: tesserae of the warm grey ground, the figures over them, the joints over all
  const face = canvasTex(512, Math.round(512 * MOSAIC_PANEL_H / w), (c, cw, ch) => {
    let seed = 1975; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647, cell = cw / 64;
    const ground = ['#cfc3ad', '#bfb29b', '#d9cfbb', '#b5a68c', '#c8b99d', '#a89a82'];
    for (let y = 0; y < ch; y += cell) for (let x = 0; x < cw; x += cell) { c.fillStyle = ground[Math.floor(rnd() * ground.length)]; c.fillRect(x, y, cell, cell); }
    const X = f => f * cw, Y = f => f * ch, limb = (col, wid, ...pts) => {
      c.strokeStyle = col; c.lineWidth = wid * cw; c.lineCap = 'round'; c.lineJoin = 'round'; c.beginPath();
      pts.forEach(([x, y], i) => (i ? c.lineTo(X(x), Y(y)) : c.moveTo(X(x), Y(y)))); c.stroke();
    };
    const head = (col, x, y, r = .028) => { c.fillStyle = col; c.beginPath(); c.arc(X(x), Y(y), r * cw, 0, 2 * Math.PI); c.fill(); };
    const ring = (col, x, y, r) => { c.strokeStyle = col; c.lineWidth = .012 * cw; c.beginPath(); c.arc(X(x), Y(y), r * cw, 0, 2 * Math.PI); c.stroke(); };
    // runners, top left
    [[.12, '#d8a52c'], [.22, '#b9772a'], [.32, '#e3c25a']].forEach(([x, col]) => {
      head('#7a4a26', x + .06, .06); limb(col, .05, [x + .06, .08], [x, .17]); limb(col, .035, [x, .17], [x - .07, .22], [x - .05, .27]);
      limb(col, .035, [x, .17], [x + .08, .23]); limb(col, .03, [x + .05, .1], [x + .14, .13]); limb(col, .03, [x + .05, .1], [x - .04, .08]);
    });
    // gymnasts with hoops, top right
    ring('#6b5a4f', .7, .08, .1); ring('#6b5a4f', .84, .1, .09);
    limb('#f2efe9', .045, [.72, .12], [.66, .2], [.58, .22]); head('#8a5b3a', .73, .11);
    limb('#3b2f3a', .045, [.88, .14], [.9, .24], [.88, .32]); head('#8a5b3a', .87, .13);
    // basketball players, left
    [[.16, '#c08a3a'], [.27, '#f1ede4'], [.2, '#a8682e']].forEach(([x, col], i) => {
      head('#6e4426', x, .33 + i * .02); limb(col, .055, [x, .36 + i * .02], [x + .02, .47]); limb(col, .035, [x + .02, .47], [x - .04, .56]);
      limb(col, .035, [x + .02, .47], [x + .07, .55]); limb(col, .028, [x, .37], [x + .03, .29]);
    });
    head('#d8a52c', .22, .26, .022); // the ball
    // the skier and his skis, right
    limb('#c99a3c', .02, [.66, .3], [.66, .78]); limb('#b07f2c', .02, [.7, .3], [.7, .78]);
    head('#8a5b3a', .76, .32); limb('#f1ede4', .06, [.77, .36], [.76, .5]); limb('#f1ede4', .03, [.75, .4], [.69, .44]);
    // the climber in red, lower right, her ice axe in her hand
    head('#6e4426', .82, .47); limb('#c7382c', .085, [.82, .51], [.81, .66]); limb('#2f2a2e', .05, [.8, .66], [.79, .8]); limb('#2f2a2e', .05, [.84, .66], [.85, .8]);
    limb('#5c5a58', .012, [.88, .58], [.86, .78]); limb('#c7382c', .03, [.86, .55], [.88, .62]);
    // two cyclists, lower left
    [[.12, '#f1ede4'], [.26, '#b9442f']].forEach(([x, col]) => {
      ring('#4c4a4a', x, .73, .085); ring('#4c4a4a', x + .21, .73, .085);
      limb('#4c4a4a', .012, [x, .73], [x + .09, .7], [x + .21, .73]); limb('#4c4a4a', .012, [x + .09, .7], [x + .16, .66]);
      head('#7a4a26', x + .2, .6); limb(col, .05, [x + .17, .63], [x + .07, .64]); limb(col, .035, [x + .07, .64], [x + .1, .71]);
    });
    // the speed skater, bottom
    head('#8a5b3a', .2, .86); limb('#c7382c', .07, [.24, .87], [.45, .86]); limb('#c7382c', .045, [.45, .86], [.62, .9], [.72, .95]);
    limb('#c99a3c', .04, [.42, .87], [.3, .92]);
    // the joints between the tesserae, over the figures as well
    c.strokeStyle = 'rgba(120, 110, 95, .35)'; c.lineWidth = 1;
    for (let v = 0; v < cw; v += cell) { c.beginPath(); c.moveTo(v, 0); c.lineTo(v, ch); c.stroke(); }
    for (let v = 0; v < ch; v += cell) { c.beginPath(); c.moveTo(0, v); c.lineTo(cw, v); c.stroke(); }
    c.strokeStyle = '#e6e3da'; c.lineWidth = cw * .03; c.strokeRect(0, 0, cw, ch); // the frame
  });
  const panel = new THREE.Mesh(new THREE.BoxGeometry(w, MOSAIC_PANEL_H, .2), [frame, frame, frame, frame, printed(new THREE.MeshBasicMaterial({ map: face })), frame]);
  panel.position.y = low + .2 + MOSAIC_PANEL_H / 2; G.add(panel);
  // its face to the road where the road comes closest
  if (lm.rot != null) return;
  const o = sampleAt(T, lm.s, {});
  G.rotation.y = Math.atan2(o.x - lm.x, o.z - lm.z);
});
