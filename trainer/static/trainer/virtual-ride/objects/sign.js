'use strict';
/* A sign by the road: lm.text as the place writes it -- or { ru, kk, en } in the page's language, a sign of the ride's
   own such as a U-turn's -- lm.ink on a board of lm.c, lm.w metres wide (from the text when not given), on two posts
   with its lower edge lm.up metres over the ground (2.2 unless given) -- its face turned by lm.rot, else to the route
   SIGN_FACE_M before its nearest point. A place's sign gives its turn and has its words on both faces: a road ridden out
   and back passes it twice. The ride's own, a U-turn's, is for those coming to it alone. Words of several lines ("\n") stand one under another, with no frame, the
   lines after the first in lm.inks by turns; and a billboard has a landscape for words, lm.picture: { sky, far, near, water:
   the colours of its sky, its two rows of hills and the lake under them, strip: a band along its foot, if any }. */
const SIGN_FACE_M = 30, SIGN_BOARD_H = 1.3;
function signLandscape(c, w, h, { sky, far, near, water, strip }) {
  const foot = strip ? h * .84 : h, hills = (colour, base, tall, waves) => { c.fillStyle = colour; c.beginPath(); c.moveTo(0, foot); for (let i = 0; i <= 40; i++) c.lineTo(w * i / 40, base - tall * Math.abs(Math.sin(i * waves + 1) * .7 + Math.sin(i * waves * 2.3) * .3)); c.lineTo(w, foot); c.fill(); };
  c.fillStyle = sky; c.fillRect(0, 0, w, h);
  c.fillStyle = 'rgba(255,255,255,.75)'; [[.2, .16, .12], [.3, .13, .09], [.7, .2, .14], [.8, .17, .08]].forEach(([x, y, r]) => { c.beginPath(); c.ellipse(w * x, h * y, w * r, h * .045, 0, 0, 7); c.fill(); });
  hills(far, h * .56, h * .32, .23); hills(near, h * .62, h * .16, .41);
  c.fillStyle = water; c.fillRect(0, h * .6, w, foot - h * .6); c.fillStyle = 'rgba(255,255,255,.35)'; [.67, .74, .8].forEach((y, i) => c.fillRect(w * (.12 + i * .2), h * y, w * .34, h * .012));
  if (strip) { c.fillStyle = strip; c.fillRect(0, foot, w, h - foot); }
}
addObject('sign', (G, lm, T, { lam, box, cyl }) => {
  const text = lm.picture ? '' : written(lm.text), rows = text.split('\n'), up = lm.up != null ? lm.up : 2.2, w = lm.w || Math.max(3, text.length * .62), h = lm.board || SIGN_BOARD_H;
  const tex = canvasTex(1024, Math.round(1024 * h / w), (c, cw, ch) => {
    c.fillStyle = lm.c || '#1f4e8c'; c.fillRect(0, 0, cw, ch);
    if (lm.picture) { signLandscape(c, cw, ch, lm.picture); return; }
    if (rows.length > 1) {
      c.textAlign = 'center'; c.textBaseline = 'middle'; const inks = [lm.ink || '#ffffff', ...(lm.inks || [])];
      rows.forEach((row, i) => {
        let size = ch / rows.length * .62; c.font = '700 ' + size + 'px Golos Text, sans-serif'; size *= Math.min(1, cw * .88 / c.measureText(row).width); c.font = '700 ' + size + 'px Golos Text, sans-serif';
        c.fillStyle = inks[i % inks.length]; c.fillText(row, cw / 2, ch * (i + .5) / rows.length);
      });
      return;
    }
    c.strokeStyle = lm.ink || '#ffffff'; c.lineWidth = ch * .06; c.strokeRect(c.lineWidth, c.lineWidth, cw - 2 * c.lineWidth, ch - 2 * c.lineWidth);
    c.fillStyle = lm.ink || '#ffffff'; c.textAlign = 'center'; c.textBaseline = 'middle';
    let size = ch * .62; c.font = '700 ' + size + 'px Golos Text, sans-serif';
    while (c.measureText(text).width > cw * .9 && size > 8) { size *= .92; c.font = '700 ' + size + 'px Golos Text, sans-serif'; }
    c.fillText(text, cw / 2, ch / 2 + size * .04);
  });
  const edge = lam(lm.c || 0x1f4e8c), face = printed(new THREE.MeshBasicMaterial({ map: tex }));
  const board = new THREE.Mesh(new THREE.BoxGeometry(w, h, .12), [edge, edge, edge, edge, face, lm.rot != null ? face : edge]);
  board.position.y = up + h / 2; G.add(board);
  // its posts end under it, off both its faces, one in its middle where it is small enough (lm.posts)
  if (lm.posts === 1) cyl(.12, .14, up, 0x8d9296, 0, 0, 0, 8);
  else [-1, 1].forEach(k => cyl(.07, .07, up, 0x8d9296, k * (w / 2 - .25), 0, 0, 8));
  // turned to the riders coming to it: its face towards the route SIGN_FACE_M back along the way there
  if (lm.rot != null) return;
  const o = sampleAt(T, Math.max(0, lm.s - SIGN_FACE_M), {});
  G.rotation.y = Math.atan2(o.x - lm.x, o.z - lm.z);
});
