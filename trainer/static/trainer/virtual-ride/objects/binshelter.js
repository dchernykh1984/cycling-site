'use strict';
/* A shelter for a picnic place's waste bins beside the road, open to it, as the Cosmostation's gorge has them (the film of a
   ride down it, issue #802): a steel frame with a truss along its front, its back and one end of corrugated sheet, a white
   closed end that stands further out, a roof over it all and three grey bins. */
const BINSHELTER = { w: 8.5, d: 3, h: 2.9, open: 5.7, out: 1.3, truss: .45, bay: .36, rib: .4, steel: 0x4f97a8, sheet: 0x2fa3b3, fold: 0x2a8f9e, white: 0xe6e8e6, roof: 0x8f9699, floor: 0xa19d93, bin: 0x7f8689, lid: 0x5d6467 };
addObject('binshelter', (G, lm, T, { land }) => {
  const { at, part, facing, over } = sightParts(G, lm, T, land), { w, d, h, open, out, truss, bay, rib, ...C } = BINSHELTER, p = at([lm.lat, lm.lon]), x0 = -w / 2, shut = w - open;
  part('shelter', { ...p, y: over(p, w) }, facing(p), (k, root) => {
    const wall = h - truss, zig = (n, place) => { for (let i = 0; i < n; i++) k.bar(place(i, i % 2 ? h : wall), place(i + 1, i % 2 ? wall : h), .05, .05, C.steel); };
    k.box(w + .4, .1 + root, d + .4, C.floor, 0, -root, 0); k.box(shut + .4, .1 + root, out + .2, C.floor, w / 2 - shut / 2, -root, d / 2 + out / 2);
    [x0, x0 + open / 2, x0 + open, w / 2].forEach(x => [-1, 1].forEach(s => k.box(.09, h, .09, C.steel, x, 0, s * d / 2)));
    [wall, h].forEach(y => { k.box(w, .07, .07, C.steel, 0, y, d / 2); k.box(.07, .07, d, C.steel, x0, y, 0); });
    zig(Math.round(w / bay), (i, y) => [x0 + i * w / Math.round(w / bay), y, d / 2]); zig(Math.round(d / bay), (i, y) => [x0, y, d / 2 - i * d / Math.round(d / bay)]);
    k.box(open, wall, .05, C.sheet, x0 + open / 2, 0, -d / 2); k.box(.05, wall, d, C.sheet, x0, 0, 0);
    for (let x = x0 + rib; x < x0 + open; x += rib) k.box(.06, wall, .05, C.fold, x, 0, -d / 2 + .05);
    k.box(shut, wall, d + out, C.white, w / 2 - shut / 2, 0, out / 2);
    k.box(w + .5, .08, d + .5, C.roof, 0, h + .05, 0); k.box(shut + .3, .08, out + .3, C.roof, w / 2 - shut / 2, wall, d / 2 + out / 2);
    [0, 1, 2].forEach(i => { const x = x0 + .95 + i * 1.75; k.box(1.45, 1, 1.05, C.bin, x, .22, -.5); k.box(1.5, .1, 1.1, C.lid, x, 1.22, -.5); });
  });
});
