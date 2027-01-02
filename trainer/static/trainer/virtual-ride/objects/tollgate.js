'use strict';
/* A checkpoint over the road, an eco-post's or a toll's: a canopy across the route where it passes the sight's place, from
   lm.out[0] metres left of the road's middle, to the riders on their way there, to lm.out[1] right of it, lm.w metres along
   the road and TOLL.clear over it, on rows of square timber columns on stone feet, none on the road; along its fronts both
   ways a landscape (lm.picture, its colours: the sky, the snow, the woods, the grass) with the name on it (lm.sign, lm.ink); and a barrier's arm each side, raised. */
const TOLL = { clear: 5, thick: 1.5, post: .7, foot: 1.2, stone: 1, in: .9, off: 1.2, arm: 3.4, wood: 0xc8943c, rock: 0x6f5a49, under: 0xbcb9b0, top: 0xc5c8c6, white: 0xefeee9 };
addObject('tollgate', (G, lm, T, { lam, box }) => {
  const { s } = routeNearest(T, lm.x, lm.z), o = sampleAt(T, s, {}), half = halfAt(T, s), C = TOLL, [left, right] = lm.out, wide = left + right, deep = lm.w;
  // stand it on the road: the group at the road's middle and height, turned along it, its own x to the riders' left
  G.position.set(o.x, o.y, o.z); G.rotation.y = Math.atan2(o.tx, o.tz);
  const wood = lam(C.wood), rock = lam(C.rock), white = lam(C.white), edge = lam(lm.c || 0x5f8a4a);
  const face = printed(new THREE.MeshBasicMaterial({ map: canvasTex(2048, Math.round(2048 * C.thick / wide), (c, w, h) => {
    const [sky, snow, wood, grass] = lm.picture; c.fillStyle = sky; c.fillRect(0, 0, w, h);
    [[snow, .7, .55, .1], [wood, .8, .28, .23]].forEach(([colour, base, tall, each]) => { // peaks, and hills before them
      c.fillStyle = colour; c.beginPath(); c.moveTo(0, h); for (let i = 0; i <= 200; i++) c.lineTo(w * i / 200, h * (base - tall * (1 - Math.abs(Math.sin(i * each) * .7 + Math.sin(i * each * 2.3) * .3)))); c.lineTo(w, h); c.fill();
    });
    c.fillStyle = grass; c.fillRect(0, h * .8, w, h); c.fillStyle = lm.ink; c.textAlign = 'center'; c.textBaseline = 'middle'; c.font = '700 ' + h * .56 + 'px Golos Text, sans-serif'; c.fillText(written(lm.sign), w / 2, h * .42);
  }) }));
  box(wide, C.thick, deep, [edge, edge, lam(C.top), lam(C.under), face, face], (left - right) / 2, C.clear, 0);
  [left - C.in, half + C.off, -half - C.off, C.in - right].forEach(x => [-1, 1].forEach(k => {
    const z = k * (deep / 2 - C.in); box(C.foot, C.stone, C.foot, rock, x, 0, z); box(C.post, C.clear - C.stone, C.post, wood, x, C.stone, z);
  }));
  [-1, 1].forEach(k => { const x = k * (half + .4); box(.3, 1.2, .3, white, x, 0, 0); box(.1, C.arm, .1, white, x + k * .1, 1.2, 0).rotation.z = -k * .05; });
});
