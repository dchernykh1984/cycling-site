'use strict';
/* A checkpoint's lift gate on the route: its arm raised -- open, a ride does not stop for it -- on a post beyond the road's
   edge, on the side of the riders on its first pass, the way up, that lm.side gives; with lm.both an arm on either side,
   each over its own half of the road, the left one with a sign to stop; lm.c the arm's colour between its white. Where
   lm.booth has its plan, four corners, its first side to the road, the guard's white booth stands, under a roof of four
   slopes of the colour lm.roof. */
const GATE = { stripe: 1, lean: .08, high: 1.1, walls: 2.5, over: .75, up: 1.05, white: 0xe8e6df, glass: 0x2f3f4a, board: .025, stop: .34 };
addObject('gate', (G, lm, T, { land }) => {
  const { at, part } = sightParts(G, lm, T, land), g = GATE, stripe = new THREE.Color(lm.c || 0xc3323b).getHex();
  // its first pass, and the side it is told on there: built from its way back alone -- a checkpoint nearer the start
  // than it is told ahead -- it stood across the road (review, 2026-12-08)
  const s0 = T.D[firstPassAt(T, lm.x, lm.z)], o = sampleAt(T, s0, {}), half = halfAt(T, s0), side = (lm.of || lm).side === 'left' ? -1 : 1, turn = Math.atan2(o.tx, o.tz);
  (lm.both ? [-1, 1] : [side]).forEach(s => {
    const x = o.x + o.rx * s * (half + .8), z = o.z + o.rz * s * (half + .8), n = Math.ceil((lm.both ? half : 2 * half) + .5) / g.stripe;
    const along = h => [-s * g.lean * h, g.high + h, 0]; // a little back from the road; its own x is to the riders' left
    const arm = part('arm', { x: x - lm.x, y: land(x, z), z: z - lm.z }, turn, (k, root) => {
      k.box(.35, 1.4 + root, .35, g.white, 0, -root, 0); k.bar(along(-.7), along(0), .3, .16, g.white);
      for (let i = 0; i < n; i++) k.bar(along(i * g.stripe), along((i + 1) * g.stripe), .12, .08, i % 2 ? g.white : stripe);
    });
    if (!lm.both || s > 0) return;
    const red = printed(new THREE.MeshBasicMaterial({ map: canvasTex(128, 128, (c, w, h) => {
      c.fillStyle = '#c3323b'; c.fillRect(0, 0, w, h); c.fillStyle = '#ffffff'; c.font = '700 44px Golos Text, sans-serif'; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText('STOP', w / 2, h / 2 + 3);
    }) }));
    [1, -1].forEach(f => { const m = new THREE.Mesh(new THREE.CircleGeometry(g.stop, 8, Math.PI / 8), red); m.position.set(along(n - 1.2)[0], along(n - 1.2)[1], f * .05); if (f < 0) m.rotation.y = Math.PI; arm.add(m); });
  });
  if (!lm.booth) return;
  const p = planOf(lm.booth.map(at));
  part('booth', p, p.turn, (k, root) => {
    k.box(p.L, g.walls + root, p.W, g.white, 0, -root, 0);
    for (let y = .3; y < g.walls; y += .28) k.box(p.L + g.board, .02, p.W + g.board, 0xbfbdb5, 0, y, 0); // its boards' joints
    [[0, p.W / 2, 0, p.L], [p.L / 2, 0, Math.PI / 2, p.W], [-p.L / 2, 0, Math.PI / 2, p.W]].forEach(([x, z, ry, w]) => k.box(w * .45, .9, .06, g.glass, x, 1.05, z, ry));
    for (let n = 0; n < 4; n++) {
      const a = n * Math.PI / 2, wide = (n % 2 ? p.W : p.L) / 2 + g.over, out = (n % 2 ? p.L : p.W) / 2 + g.over;
      k.slab([[-wide, 0], [wide, 0], [0, Math.hypot(out, g.up)]], .06, new THREE.Color(lm.roof).getHex(), Math.sin(a) * out, g.walls, Math.cos(a) * out, a, -Math.asin(out / Math.hypot(out, g.up)));
    }
  });
});
