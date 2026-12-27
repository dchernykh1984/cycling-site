'use strict';
/* A field where paragliders land: a windsock on its mast at the sight's place, a wing laid out on the grass to dry
   (lm.laid, its place) and wings in the air over it or on their way there: lm.air, [latitude, longitude, metres over the
   land there, the bearing it flies to, its two colours] each -- a wing WING.span wide arched over its pilot, no one's own.
   A wing circles as one in lift does, WING.speed metres a second round WING.round metres of its place, banked into the turn
   and rising and sinking a little; the sock swings with the wind (G.userData.tick, js/loop.js). */
const WING = { span: 10.5, chord: 2.3, cells: 9, arc: 1.15, lines: 6.2, speed: 10, round: 45, rise: 8, rises: 90 };
addObject('landing', (G, lm, T, { land }) => {
  const { at, part } = sightParts(G, lm, T, land), p = at([lm.lat, lm.lon]);
  part('windsock', p, 0, (k, root) => { k.cyl(.07, .05, 5.5 + root, 0xd9dbd8, 0, -root, 0, 6); k.ball(.09, 0xd9dbd8, 0, 5.5, 0); });
  // orange and white, the wind in it
  const sock = part('sock', { ...p, y: p.y + 5.35 }, 0, k => [0, 1, 2, 3, 4].forEach(i => k.cyl(.36 - i * .05, .31 - i * .05, .52, i % 2 ? 0xeeeeea : 0xe5641e, -.1 - i * .5, -i * i * .035, 0, 8, 0, Math.PI / 2 + i * .07)), false);
  const cells = (k, colours, put) => { for (let i = 0; i < WING.cells; i++) put(i / (WING.cells - 1) - .5, colours[Math.abs(i - (WING.cells - 1) / 2) % 2 ? 1 : 0]); };
  if (lm.laid) {
    const q = at(lm.laid.at);
    part('laid', { ...q, y: 0 }, 0, k => cells(k, lm.laid.c, (f, c) => { const x = f * WING.span, z = f * f * 5; k.box(WING.span / WING.cells + .06, .16, WING.chord * (1 - f * f * 1.6), c, x, land(lm.x + q.x + x, lm.z + q.z + z) + .02, z, f * 1.1); }), false);
  }
  const wings = (lm.air || []).map(([lat, lon, up, bearing, ...c]) => {
    const q = at([lat, lon]), R = WING.span / (2 * WING.arc);
    const f = part('paraglider', q, 0, k => {
      const cell = f => [R * Math.sin(f * 2 * WING.arc), WING.lines + 1.4 - R + R * Math.cos(f * 2 * WING.arc)];
      cells(k, c, (f, colour) => { const [x, y] = cell(f); k.box(WING.span / WING.cells * 1.04, .26, WING.chord * (1 - f * f * 1.7), colour, x, y, 0, 0, .08, -f * 2 * WING.arc); });
      [-.42, -.2, .2, .42].forEach(f => { const [x, y] = cell(f); k.bar([Math.sign(f) * .22, 1.35, 0], [x, y, 0], .02, .02, 0xb9bcbc); });
      k.ball(.24, 0x2c3440, 0, .75, .05, 1, 1.5, 1); k.ball(.13, 0xe8e6df, 0, 1.3, .1); k.bar([-.1, .55, .2], [-.12, .35, .95], .13, .13, 0x2c3440); k.bar([.1, .55, .2], [.12, .35, .95], .13, .13, 0x2c3440); // in his harness, his feet forward
    }, false);
    f.rotation.order = 'YXZ';
    return { f, ...q, up, from: bearing * Math.PI / 180 };
  });
  const bank = Math.atan(WING.speed ** 2 / (PHYS.g * WING.round));
  G.userData.tick = t => {
    sock.rotation.set(0, .3 * Math.sin(t * .37) + .12 * Math.sin(t * 1.9), .08 * Math.sin(t * 2.3));
    wings.forEach(w => { // to the right: its bearing at the time nought, the circle's middle on its right hand
      const a = w.from + t * WING.speed / WING.round;
      w.f.position.set(w.x - Math.cos(a) * WING.round, w.y + w.up + WING.rise * Math.sin(t * 2 * Math.PI / WING.rises + w.from), w.z - Math.sin(a) * WING.round);
      w.f.rotation.set(0, Math.PI - a, bank);
    });
  };
  G.userData.tick(0);
});
