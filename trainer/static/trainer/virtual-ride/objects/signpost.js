'use strict';
/* A kids' map's sign where a biome begins (maps/fairyland): a wooden post with a board of lm.c, the biome's name on it
   in the page's language, and on top a little figure of what lives there -- lm.icon, a plant or an animal of the map
   (js/fairy.js) --, turned to the riders coming to it as a sign by the road is (objects/sign.js). It is the biome's
   point: a ride may start, finish or be timed there. */
const SIGNPOST_UP_M = 1.4, SIGNPOST_BOARD_H = .95, SIGNPOST_FIGURE_M = 1;
addObject('signpost', (G, lm, T, { cyl, box }) => {
  const text = lm.name, w = Math.max(2.6, text.length * .27 + 1), h = SIGNPOST_BOARD_H, up = SIGNPOST_UP_M; // its name in the page's language (js/maps.js)
  const tex = canvasTex(1024, Math.round(1024 * h / w), (c, cw, ch) => {
    c.fillStyle = '#7a5230'; c.fillRect(0, 0, cw, ch);
    const m = ch * .08; c.fillStyle = lm.c || '#e8862a'; c.beginPath();
    if (c.roundRect) c.roundRect(m, m, cw - 2 * m, ch - 2 * m, ch * .2); else c.rect(m, m, cw - 2 * m, ch - 2 * m);
    c.fill();
    c.textAlign = 'center'; c.textBaseline = 'middle';
    let size = ch * .5; c.font = '800 ' + size + 'px Golos Text, sans-serif';
    while (c.measureText(text).width > cw * .84 && size > 8) { size *= .92; c.font = '800 ' + size + 'px Golos Text, sans-serif'; }
    c.lineWidth = size * .14; c.strokeStyle = 'rgba(0,0,0,.45)'; c.strokeText(text, cw / 2, ch / 2 + size * .05);
    c.fillStyle = lm.ink || '#ffffff'; c.fillText(text, cw / 2, ch / 2 + size * .05);
  });
  const wood = new THREE.MeshLambertMaterial({ color: 0x7a5230 }), face = printed(new THREE.MeshBasicMaterial({ map: tex }));
  const board = new THREE.Mesh(new THREE.BoxGeometry(w, h, .14), [wood, wood, wood, wood, face, face]);
  board.position.y = up + h / 2; G.add(board);
  [-1, 1].forEach(k => cyl(.09, .09, up + h + .15, 0x6a4526, k * (w / 2 - .3), 0, 0, 8));
  // the figure on top: what lives in the biome, a metre tall whatever its size
  const kind = lm.icon && (FAIRY_ANIMALS[lm.icon] || FAIRY_PLANTS[lm.icon]);
  if (kind) {
    const fig = fairyFigure(kind.build, (kind.colours || kind.tint || [null])[0], fairyMaterials()), b = new THREE.Box3().setFromObject(fig);
    const k = SIGNPOST_FIGURE_M / Math.max(.1, b.max.y - b.min.y, (b.max.x - b.min.x) * .8);
    fig.scale.setScalar(k); fig.position.y = up + h + .05 - b.min.y * k; G.add(fig);
  }
  if (lm.rot != null) return;
  const o = sampleAt(T, Math.max(0, lm.s - SIGN_FACE_M), {});
  G.rotation.y = Math.atan2(o.x - lm.x, o.z - lm.z);
});
