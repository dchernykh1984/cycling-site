'use strict';
/* What grows on the kids' maps (js/fairy.js addPlant): each plant a few shapes, its foot at 0, in metres at its usual
   size -- a giant one, Thumbelina's grass, as tall as the rider sees it. A colour of null is the instance's own, one of
   its tint at random. A tree's trunk [height, width] is drawn with the scenery's trees, inside its own. */
const PL_GREENS = [0x5fae36, 0x6dbb3c, 0x7cc94a, 0x8fd35a, 0x58a53a];
const PL_PETALS = [0xff6fa8, 0xff4f6d, 0xb06cf0, 0xffffff, 0xffd23f, 0xff9a3c, 0x6fa8ff, 0xf75cd3];

// ---- grass, flowers, bushes ----
addPlant('grass', { size: [1.1, 1.9], tint: PL_GREENS, far: 160, build: k => { for (let i = 0; i < 6; i++) k.blade(.07, .35 + (i % 3) * .1, null, Math.cos(i * 2.4) * .08, Math.sin(i * 2.4) * .08, .5, i * 1.05); } });
// the small ones drawn within 160 m, where they are more than specks: a frame of Flower Meadow drew 1.02 M triangles
// (review, 2026-12-06)
addPlant('flower', { bloom: true, size: [2.2, 3.2], tint: PL_PETALS, far: 160, lean: .2, clump: 9, build: k => {
  k.cyl(.015, .012, .3, 0x4c9a2a, 0, 0, 0, 3); k.leaf(.08, .16, 0x5fae36, 0, .08, 0, .7, .5); k.leaf(.08, .15, 0x5fae36, 0, .14, 0, .7, 3.4);
  for (let i = 0; i < 6; i++) { const a = i * Math.PI / 3; k.ball(.07, null, Math.sin(a) * .075, .32, Math.cos(a) * .075, 1, .3, 1.5, 4); }
  k.ball(.045, 0xffcf2e, 0, .335, 0, 1, .6, 1, 4);
} });
addPlant('tulip', { bloom: true, size: [2, 3], tint: [0xff3b5c, 0xff7ab2, 0xffd23f, 0xff8a3c, 0xc04de0, 0xffffff], far: 160, clump: 8, build: k => {
  k.cyl(.012, .01, .38, 0x4c9a2a, 0, 0, 0, 3); k.leaf(.07, .22, 0x5fae36, 0, .02, 0, 1.1, 0); k.leaf(.07, .2, 0x5fae36, 0, .02, 0, 1.1, Math.PI);
  for (let i = 0; i < 5; i++) { const a = i * Math.PI * 2 / 5; k.ball(.045, null, Math.sin(a) * .03, .43, Math.cos(a) * .03, .8, 1.6, .8, 4); }
} });
addPlant('sunflower', { bloom: true, size: [.8, 1.2], far: 200, build: k => {
  k.cyl(.035, .025, 1.7, 0x4c9a2a); k.leaf(.2, .3, 0x5fae36, 0, .7, 0, .5, .4); k.leaf(.2, .28, 0x5fae36, 0, 1.1, 0, .5, 3.6);
  for (let i = 0; i < 12; i++) { const a = i * Math.PI / 6; k.ball(.09, 0xffc928, Math.sin(a) * .2, 1.75 + Math.cos(a) * .2, .03, .5, .5, .15, 4); }
  k.ball(.14, 0x6b3f1f, 0, 1.75, .05, 1, 1, .4, 6);
} });
addPlant('bush', { room: 0.8, size: [.7, 1.4], tint: PL_GREENS, far: 320, build: k => { k.ball(.55, null, 0, .45, 0, 1, .8, 1); k.ball(.4, null, .35, .4, .2); k.ball(.42, null, -.3, .38, -.15); } });
// a bush of berries: raspberries, blueberries, currants -- each bush its own
addPlant('berries', { bloom: true, room: 0.8, size: [1.2, 1.8], tint: [0xe0244f, 0x3f51d8, 0x8e1538, 0xff5a5f], far: 300, build: k => {
  k.ball(.5, 0x3f8f2e, 0, .45, 0, 1, .85, 1, 6); k.ball(.36, 0x4c9a35, .32, .4, .18, 1, 1, 1, 6); k.ball(.38, 0x468f30, -.28, .38, -.16, 1, 1, 1, 6);
  for (let i = 0; i < 16; i++) { const a = i * 2.4, h = .25 + (i % 5) * .13, r = .5 - Math.abs(h - .45) * .4; k.ball(.075, null, Math.sin(a) * r, h, Math.cos(a) * r, 1, 1, 1, 4); }
} });
addPlant('strawberry', { size: [1.3, 2], far: 140, clump: 5, build: k => {
  for (let i = 0; i < 3; i++) k.leaf(.12, .16, 0x4c9a2a, 0, .03, 0, .4, i * 2.1);
  [[.12, .04], [-.08, .1], [.02, -.13]].forEach(([x, z]) => { k.cone(.045, .09, 0xe8243c, x, .02, z, 7, Math.PI); k.cone(.03, .03, 0x3e8a24, x, .1, z, 5); });
} });
addPlant('fern', { room: 0.7, size: [.8, 1.4], tint: PL_GREENS, far: 200, build: k => { for (let i = 0; i < 7; i++) k.blade(.16, .8, null, 0, 0, 1, i * .9, 0); } });
addPlant('reed', { room: 0.3, size: [.8, 1.3], far: 220, build: k => {
  for (let i = 0; i < 5; i++) { const x = Math.cos(i * 2.3) * .15, z = Math.sin(i * 2.3) * .15, h = 1.2 + (i % 3) * .25; k.cyl(.012, .01, h, 0x6f9a3a, x, 0, z, 4); k.cyl(.035, .035, .25, 0x6a3f22, x, h - .3, z, 6); }
  for (let i = 0; i < 4; i++) k.blade(.05, 1.1, 0x7aa83f, 0, 0, .4, i * 1.6);
} });
addPlant('mushroom', { size: [1.2, 2.2], tint: [0xe53935, 0xe53935, 0xc8762c, 0x9b5a2a], far: 160, clump: 4, build: k => {
  k.cyl(.035, .03, .16, 0xf4efe2); k.lathe([[0, 0], [.12, 0], [.11, .05], [.06, .09], [0, .1]], null, 0, .15, 0, 9);
  [[.05, .02], [-.04, .05], [0, -.06], [.06, -.04]].forEach(([x, z]) => k.ball(.012, 0xffffff, x, .225, z, 1, 1, 1, 4));
} });
addPlant('rock', { room: 0.7, size: [.6, 1.8], tint: [0x9a9a96, 0x8a8478, 0xa8a196, 0x7e7c78], far: 300, sink: .2, build: k => { k.ball(.55, null, 0, .25, 0, 1.2, .7, 1, 6); } });

// a little house of a kitty town, its walls one of its pastel colours, and a picket fence
// a house (face) stands at its door's ground on a plinth 2.5 m deep, seen where the land falls behind it (js/fairy.js)
addPlant('cottage', { face: true, room: 2.7, size: [.9, 1.15], tint: [0xffb74d, 0xff8a65, 0x81c784, 0x64b5f6, 0xfff176, 0xf06292], far: 1200, build: k => {
  // its roof's two halves meeting at the ridge -- they met at the eaves, the roof upside down (the maintainer, 2026-12-06) --
  // and its gables closed
  k.box(4, 2.6, 3.4, null); k.box(4, 2.5, 3.4, 0x9c9284, 0, -2.5); k.box(4.4, .2, 2.3, 0xc0392b, 0, 3.15, -.85, 0, -.72); k.box(4.4, .2, 2.3, 0xc0392b, 0, 3.15, .85, 0, .72);
  [-2, 2].forEach(x => k.blade(3.4, 1.3, null, x, 0, 0, Math.PI / 2, 0, 2.6));
  k.box(.5, 1.2, .5, 0x8d6e63, 1.1, 3, -.5); k.box(.9, 1.6, .08, 0x8d5a33, 0, 0, 1.72); k.ball(.05, 0xffd23f, .3, .8, 1.78);
  [-1.25, 1.25].forEach(x => { k.box(.8, .8, .08, 0xbfe6ff, x, 1.3, 1.72); k.box(.9, .2, .25, 0x6d4c33, x, 1.1, 1.8); [-.25, 0, .25].forEach((d, i) => k.ball(.1, [0xff4f6d, 0xffd23f, 0xb06cf0][i], x + d, 1.3, 1.85)); });
} });
addPlant('fence', { room: 2.2, size: [.9, 1.1], far: 400, build: k => {
  for (let i = 0; i < 9; i++) { k.box(.12, .9, .05, 0xffffff, -2 + i * .5, 0, 0); k.cone(.085, .15, 0xffffff, -2 + i * .5, .9, 0, 4); }
  k.box(4.3, .1, .05, 0xffffff, 0, .25, -.05); k.box(4.3, .1, .05, 0xffffff, 0, .65, -.05);
} });

// ---- trees ----
addPlant('birch', { size: [.85, 1.25], far: 1200, trunk: [3.6, .55], build: k => {
  k.cyl(.17, .12, 5.2, 0xf3f1ea);
  // three marks on its bark and its crown's balls a little coarser: a birch grove is seen a kilometre off, and a frame
  // drew a quarter of a million of their triangles (review, 2026-12-06)
  for (let i = 0; i < 3; i++) k.box(.18, .05, .18, 0x2c2a28, 0, .8 + i * 1.3, 0, i);
  [[0, 5.2, 0, 1.5], [.7, 4.3, .3, 1.05], [-.6, 4.5, -.2, 1.1], [.1, 6.1, -.2, 1]].forEach(([x, y, z, r]) => k.ball(r, 0x8ccf4d, x, y, z, 1, 1.15, 1, 6));
} });
addPlant('oak', { room: 2.2, size: [.85, 1.3], far: 1200, trunk: [2.8, .85], build: k => {
  k.cyl(.3, .22, 3.4, 0x6d4c33);
  [[0, 4.4, 0, 2.1], [1.4, 3.8, .4, 1.4], [-1.3, 3.9, -.3, 1.5], [.3, 3.7, 1.3, 1.4], [-.2, 5.4, -.4, 1.4]].forEach(([x, y, z, r]) => k.ball(r, 0x4f9a30, x, y, z));
} });
addPlant('apple', { size: [.85, 1.2], far: 1000, trunk: [2, .8], build: k => {
  k.cyl(.24, .18, 2.4, 0x6d4c33);
  [[0, 3.2, 0, 1.6], [1, 2.8, .3, 1.1], [-.9, 2.9, -.2, 1.15]].forEach(([x, y, z, r]) => k.ball(r, 0x5aa83a, x, y, z, 1, 1, 1, 7));
  for (let i = 0; i < 14; i++) { const a = i * 2.39, h = 2.3 + (i % 4) * .45; k.ball(.13, 0xe0302a, Math.sin(a) * 1.55, h, Math.cos(a) * 1.55, 1, 1, 1, 4); }
} });
// a cherry tree in blossom, pink all over
addPlant('sakura', { size: [.9, 1.3], tint: [0xff9ec8, 0xffb3d6, 0xff8cbf, 0xffc4e0, 0xf9a3cf], far: 1200, trunk: [2.4, .8], build: k => {
  k.cyl(.26, .17, 2.8, 0x5a3a2c); k.cyl(.12, .08, 1.6, 0x5a3a2c, 0, 2.2, 0, 5, 0, .6); k.cyl(.12, .08, 1.6, 0x5a3a2c, 0, 2.2, 0, 5, 0, -.65);
  [[0, 3.7, 0, 1.7], [1.3, 3.4, .3, 1.25], [-1.3, 3.4, -.2, 1.3], [.4, 3.2, 1.2, 1.1], [-.3, 4.4, -.6, 1.2], [.6, 4.3, -.9, 1]].forEach(([x, y, z, r]) => k.ball(r, null, x, y, z, 1, .85, 1));
} });
addPlant('fir', { size: [.8, 1.35], far: 1400, trunk: [1.2, .6], build: k => {
  k.cyl(.2, .15, 1.4, 0x4a3426); k.cone(1.9, 3.2, 0x2f6b3a, 0, 1, 0, 8); k.cone(1.5, 2.8, 0x2d6638, 0, 2.6, 0, 8); k.cone(1, 2.4, 0x2b5f35, 0, 4.1, 0, 8);
} });
// a dark forest's: a fir all but black, and a bare tree with crooked branches
addPlant('darkfir', { size: [.9, 1.5], far: 1400, trunk: [1.2, .6], build: k => {
  k.cyl(.2, .15, 1.4, 0x2e241e); k.cone(2.1, 3.6, 0x1d3a2a, 0, 1, 0, 7); k.cone(1.6, 3, 0x1b3527, 0, 2.9, 0, 7); k.cone(1.05, 2.6, 0x19301f, 0, 4.6, 0, 7);
} });
addPlant('deadtree', { size: [.8, 1.3], far: 900, trunk: [3, .7], build: k => {
  k.cyl(.25, .12, 4.2, 0x4b4038);
  [[2.2, .8, .3], [2.8, -.9, -.4], [3.4, .6, -1.2], [3.6, -.5, 1.1], [2.5, .2, 1.3]].forEach(([y, rz, rx]) => k.cyl(.08, .03, 1.8, 0x4b4038, 0, y, 0, 4, rx, rz));
} });
addPlant('palm', { size: [.85, 1.25], far: 1300, trunk: [2, .5], build: k => {
  for (let i = 0; i < 7; i++) k.cyl(.2 - i * .012, .19 - i * .012, 1.05, 0x8a6a44, i * i * .02, i * .98, 0, 6, 0, -i * .035);
  const tx = 36 * .02, ty = 6.9;
  for (let i = 0; i < 8; i++) k.blade(.55, 2.8, 0x3f9a3a, tx, 0, 1.7, i * Math.PI / 4, 0, ty);
  [[.2, .1], [-.15, .15], [0, -.2]].forEach(([x, z]) => k.ball(.17, 0x6b4a2a, tx + x, ty - .2, z));
} });
addPlant('acacia', { room: 2.6, size: [.85, 1.25], far: 1500, trunk: [2.2, .55], build: k => {
  k.cyl(.16, .1, 3, 0x5e4632); k.cyl(.08, .06, 1.6, 0x5e4632, 0, 2.6, 0, 5, 0, .8); k.cyl(.08, .06, 1.6, 0x5e4632, 0, 2.6, 0, 5, 0, -.8);
  k.ball(2.6, 0x6f8f2e, 0, 4.1, 0, 1, .25, 1); k.ball(1.6, 0x7a9a35, 1.6, 3.9, .3, 1, .25, 1); k.ball(1.7, 0x6a8a2c, -1.6, 3.95, -.2, 1, .25, 1);
} });
addPlant('eucalyptus', { size: [.85, 1.3], far: 1300, trunk: [3.5, .55], build: k => {
  k.cyl(.2, .13, 5.5, 0xd9cdb8);
  [[0, 6, 0, 1.4], [.9, 5.2, .3, 1], [-.8, 5.4, -.3, 1.05], [.2, 6.9, -.2, .9]].forEach(([x, y, z, r]) => k.ball(r, 0x8aa38a, x, y, z, 1, 1.3, 1));
} });
addPlant('lollipop', { size: [.8, 1.3], tint: [0xff3b6b, 0x45c3ff, 0x7be04a, 0xffb02e, 0xc46bff], far: 900, trunk: [2.2, .2], build: k => {
  // its stick white over the scenery's trunk inside it: at .3 wide, that one's brown showed round its foot
  k.cyl(.07, .07, 2.6, 0xffffff, 0, 0, 0, 6); k.disc(.95, null, 0, 3.25, .03, 18, Math.PI / 2); k.disc(.95, null, 0, 3.25, -.03, 18, Math.PI / 2);
  for (let i = 1; i < 3; i++) k.torus(i * .3, .05, 0xffffff, 0, 3.25, 0, Math.PI * 2, 0, 0, 0, 14); // its swirl: two rings, a frame's triangles kept down
} });

// ---- a dragon's land ----
addPlant('boulder', { room: 1.4, size: [.8, 2.6], tint: [0x8a5a44, 0x7a4c3a, 0x9a6a50, 0x6e5a50], far: 900, sink: .5, build: k => { k.ball(1, null, 0, .55, 0, 1.3, .8, 1); k.ball(.6, null, .7, .4, .3, 1, .9, 1.1); } });
addPlant('crystal', { room: 0.4, size: [.6, 1.6], tint: [0xb06cf0, 0x45d6ff, 0xff6fd8, 0x7cf0c0], far: 500, lean: .3, build: k => {
  [[0, 0, 0, 1.5], [.25, .1, .5, 1], [-.22, -.15, -.4, 1.1], [.1, -.25, .35, .8]].forEach(([x, z, rz, h]) => { k.cyl(.12, .12, h, null, x, 0, z, 6, 0, rz); k.cone(.12, .3, null, x + Math.sin(-rz) * h, Math.cos(rz) * h, z, 6, 0, rz); });
} });
addPlant('lavarock', { room: 1.1, size: [.7, 1.8], far: 600, sink: .3, build: k => {
  k.ball(.8, 0x2a2624, 0, .4, 0, 1.3, .7, 1); k.ball(.5, 0x312b28, .6, .3, .2);
  k.glow(() => { k.box(1.2, .06, .1, 0xff6a00, 0, .62, 0, .4); k.box(.7, .06, .1, 0xff9a1f, .3, .5, .3, 1.9); });
} });
addPlant('lavapool', { room: 1.7, size: [.8, 2], far: 700, sink: -.03, build: k => {
  k.disc(1.6, 0x1f1b1a, 0, 0, 0, 14); k.glow(() => { k.disc(1.25, 0xff5a00, 0, .02, 0, 14); k.disc(.7, 0xffb21f, .2, .04, -.1, 12); });
} });
// Dragon Volcano's land less empty (the maintainer's daughter, 2026-12-06): knights' tents and banners on the meadow,
// ruined towers on the slopes, smoking vents in the fire fields, a dragon's bones there and by its lair -- each one's room as far as
// its model reaches: the bones' and a ruin's fallen blocks lay on the shoulder (review, 2026-12-06)
addPlant('tent', { room: 2.4, size: [.9, 1.2], tint: [0xc0392b, 0x2a5ab0, 0xe0a020, 0x3f8f45], far: 900, build: k => {
  k.cyl(1.8, 1.8, 2, null, 0, 0, 0, 12); k.cone(2.15, 1.9, 0xf4efe2, 0, 2, 0, 12);
  [0, 1, 2, 3, 4, 5].forEach(i => k.box(.18, 1.95, .05, 0xf4efe2, Math.sin(i * 1.047) * 1.81, 0, Math.cos(i * 1.047) * 1.81, i * 1.047));
  k.box(.8, 1.4, .06, 0x3a2a1a, 0, 0, 1.8); k.cyl(.05, .05, 1.3, 0x6d4c33, 0, 3.6, 0, 5); k.box(.75, .38, .03, 0xffd23f, .4, 4.45, 0);
} });
addPlant('banner', { room: 0.9, size: [.9, 1.2], tint: [0xc0392b, 0x2a5ab0, 0x7b4fd6, 0x3f8f45], far: 700, build: k => {
  k.cyl(.08, .06, 5.2, 0x6d4c33, 0, 0, 0, 6); k.box(1.5, .09, .09, 0x6d4c33, 0, 4.75, 0); k.cone(.12, .3, 0xffd23f, 0, 5.2, 0, 6);
  k.box(1.25, 2, .04, null, 0, 2.75, .06); k.cone(.63, .5, null, 0, 2.75, .06, 3, Math.PI, 0); k.box(.45, .45, .05, 0xffd23f, 0, 3.6, .09, .785);
} });
addPlant('ruin', { room: 4.5, size: [.8, 1.4], far: 2500, sink: .3, build: k => {
  k.cyl(2.3, 2, 6.5, 0x8a8178, 0, 0, 0, 10); k.cyl(2.05, 1.95, .5, 0x7a7168, 0, 6.5, 0, 10);
  [[0, 1.4], [1.2, .7], [2.4, 1.1], [3.6, .4], [4.8, 1.6]].forEach(([a, h]) => k.box(.9, h, .6, 0x8a8178, Math.sin(a) * 1.75, 7, Math.cos(a) * 1.75, a));
  k.box(.7, 1.3, .2, 0x2a2622, 0, 3.2, 1.95); k.box(1, 1.9, .2, 0x2a2622, 0, 0, 2.05);
  [[1.6, 2, .8], [-1.3, 4.5, 1.2], [.4, 1.2, -2.1], [-1.9, .6, -.6]].forEach(([x, y, z]) => k.ball(.55, 0x5f8a3a, x, y, z, 1, .45, 1, 6));
  [[3.2, 1.6], [-3, -2.4], [2.5, -3]].forEach(([x, z], i) => k.box(.9, .6, .7, 0x8a8178, x, 0, z, i));
} });
addPlant('fumarole', { room: 2.4, size: [.8, 1.4], far: 900, sink: .1, build: k => {
  k.cone(1.7, 1.1, 0x3a3330, 0, 0, 0, 9); k.glow(() => k.disc(.5, 0xff7a1a, 0, 1.02, 0, 9));
  [[0, 1.6, 0, .55], [.2, 2.6, .1, .8], [-.1, 3.8, .3, 1.05], [.3, 5.2, .5, 1.3], [.6, 6.8, .8, 1.5]].forEach(([x, y, z, r]) => k.ball(r, 0xb9b4ad, x, y, z, 1, .85, 1, 7));
} });
addPlant('bones', { room: 4.4, size: [.8, 1.3], far: 600, build: k => {
  k.cyl(.14, .1, 4.6, 0xe8e0c8, 0, .25, -2.3, 6, Math.PI / 2);
  for (let i = 0; i < 5; i++) k.torus(1 - i * .12, .07, 0xe8e0c8, 0, .25, -1.7 + i * .7 - 1.6, Math.PI, 0, Math.PI / 2, 0, 10);
  k.ball(.6, 0xe8e0c8, 0, .55, 2.5, 1, .8, 1.2); k.cone(.4, 1, 0xe8e0c8, 0, .45, 3.1, 6, Math.PI / 2);
  [-1, 1].forEach(s => { k.cone(.12, .8, 0xd8ceb0, s * .35, .9, 2.3, 5, -.6, s * .4); k.ball(.13, 0x2a2622, s * .25, .7, 2.95); });
} });
addPlant('egg', { room: 0.5, size: [.8, 1.4], tint: [0x5bd15b, 0xa86bff, 0xffc928, 0xff5a5a, 0x45c3ff], far: 400, build: k => {
  k.ball(.45, null, 0, .55, 0, 1, 1.35, 1);
  [[.3, .7, .2], [-.25, .45, .3], [.05, .9, -.33], [-.3, .8, -.15]].forEach(([x, y, z]) => k.ball(.09, 0xffffff, x, y, z, 1, 1, .4));
} });
addPlant('gold', { room: 1.3, size: [.8, 1.5], far: 500, build: k => {
  k.cone(1.1, .8, 0xe8b923, 0, 0, 0, 12);
  for (let i = 0; i < 8; i++) { const a = i * .8; k.cyl(.16, .16, .04, 0xf5cf3a, Math.sin(a) * 1.1, 0, Math.cos(a) * 1.1, 10); }
  k.ball(.18, 0xe0244f, .2, .78, .1, 1, .8, 1); k.ball(.15, 0x2fb7ff, -.25, .62, .25, 1, .8, 1);
} });

// ---- Thumbelina's land, where the rider is as small as she was ----
addPlant('giantgrass', { size: [.7, 1.4], tint: PL_GREENS, far: 900, build: k => {
  k.blade(.55, 6, null, 0, 0, .7, 0); k.blade(.45, 4.6, null, .3, .2, .5, 2.2); k.blade(.5, 5.4, null, -.3, -.1, .9, 4.1);
} });
addPlant('clover', { size: [.8, 1.4], far: 700, build: k => {
  k.cyl(.07, .06, 2, 0x5c9e34, 0, 0, 0, 5, .1, 0);
  for (let i = 0; i < 3; i++) k.leaf(.9, 1, 0x6cbf3f, 0, 2, 0, .15, i * Math.PI * 2 / 3);
} });
addPlant('clovertop', { bloom: true, size: [.8, 1.3], tint: [0xffffff, 0xf7b2d9, 0xe58fd0], far: 600, build: k => {
  k.cyl(.06, .05, 2.6, 0x5c9e34); for (let i = 0; i < 14; i++) { const a = i * 2.4, h = (i % 4) * .1; k.cone(.06, .3, null, Math.sin(a) * .18, 2.5 + h, Math.cos(a) * .18, 4, Math.cos(a) * .9, -Math.sin(a) * .9); }
  k.ball(.25, null, 0, 2.75, 0);
} });
addPlant('dandelion', { bloom: true, size: [.8, 1.3], far: 800, build: k => {
  k.cyl(.07, .06, 4, 0x6aaf3a); for (let i = 0; i < 16; i++) { const a = i * Math.PI / 8; k.ball(.22, 0xffd21f, Math.sin(a) * .45, 4.05 + Math.cos(a) * .1, Math.cos(a) * .45, .6, .6, 1.3, 4); }
  k.ball(.4, 0xffc400, 0, 4.1, 0, 1, .6, 1);
} });
addPlant('puff', { size: [.8, 1.3], far: 800, build: k => { k.cyl(.07, .06, 4.2, 0x6aaf3a); k.ball(.95, 0xf8f8f2, 0, 4.9, 0, 1, 1, 1, 10); k.ball(.2, 0xd8d2c0, 0, 4.9, 0); } });
addPlant('daisy', { bloom: true, size: [.8, 1.4], far: 900, lean: .15, build: k => {
  k.cyl(.08, .07, 3.6, 0x5c9e34); k.leaf(.5, 1.2, 0x5fae36, 0, .8, 0, .5, 1); k.leaf(.5, 1.1, 0x5fae36, 0, 1.6, 0, .5, 4);
  for (let i = 0; i < 16; i++) { const a = i * Math.PI / 8; k.leaf(.32, .95, 0xffffff, Math.sin(a) * .3, 3.65, Math.cos(a) * .3, -.15, a); }
  k.ball(.38, 0xffcf1f, 0, 3.7, 0, 1, .45, 1);
} });
// Thumbelina's trees: their stems the scenery's trunks, inside them
addPlant('giantmushroom', { room: 2.2, size: [.7, 1.6], tint: [0xe53935, 0xff7043, 0xc8762c, 0xb06cf0, 0x45a3ff], far: 1000, trunk: [2.6, 1.3], build: k => {
  k.cyl(.5, .38, 3.2, 0xf4efe2, 0, 0, 0, 10); k.lathe([[0, 0], [2.2, 0], [2.1, .6], [1.4, 1.3], [0, 1.6]], null, 0, 3, 0, 14);
  [[.9, .6], [-.7, .9], [.2, -1.1], [-1, -.5], [1.2, -.6]].forEach(([x, z]) => k.ball(.22, 0xffffff, x, 3.95, z, 1, .5, 1));
} });
// an elf's house in a big mushroom (the maintainer's daughter, 2026-12-06): its stem the walls, a round-topped door and
// two round windows lit warm, a lantern by the door, stepping stones to it; its cap the roof, dotted white, a chimney
addPlant('elfhouse', { face: true, room: 3, size: [.85, 1.15], tint: [0xe53935, 0xff7043, 0xb06cf0, 0x45a3ff, 0xffb02e], far: 1000, trunk: [3.2, 2.6], build: k => {
  k.cyl(1.35, 1.15, 3.4, 0xf4efe2, 0, 0, 0, 12); k.cyl(1.35, 1.35, 2.5, 0xf4efe2, 0, -2.5, 0, 12);
  k.lathe([[0, 0], [3, 0], [2.9, .7], [2.1, 1.6], [1, 2.1], [0, 2.2]], null, 0, 3.2, 0, 16);
  [[1.5, .9, 4], [-1.3, 1.2, 4], [.4, -1.8, 4], [-1.7, -.6, 4], [1.8, -.8, 4], [-.3, 1.95, 3.9], [.5, .3, 5.3], [-.7, -.5, 5.2]].forEach(([x, z, y]) => k.ball(.3, 0xffffff, x, y, z, 1, .45, 1));
  k.cyl(.16, .16, .8, 0x8d6e63, 1.1, 4.6, -.7, 6);
  k.box(.9, 1.3, .14, 0x8d5a33, 0, 0, 1.3); k.disc(.45, 0x8d5a33, 0, 1.3, 1.31, 12, Math.PI / 2); k.ball(.06, 0xffd23f, .26, .72, 1.4);
  [-.82, .82].forEach(x => k.ball(.34, 0x8d5a33, x, 1.85, 1.02, 1, 1, .3));
  k.glow(() => {
    [-.82, .82].forEach(x => k.ball(.26, 0xffd98a, x, 1.85, 1.08, 1, 1, .3));
    k.ball(.15, 0xffd23f, 1.05, 1.32, 1.75);
  });
  k.cyl(.05, .05, 1.25, 0x5a3a20, 1.05, 0, 1.75, 5);
  // stepping stones set deep: where the land falls before the door, half a metre left one 0.2 m over it (review)
  [[0, 1.95, .38], [.25, 2.6, .32], [-.1, 3.2, .3]].forEach(([x, z, r]) => k.cyl(r, r, .9, 0xb8ad9a, x, -.87, z, 9));
} });
addPlant('wheat', { room: 0.7, size: [.8, 1.3], far: 900, lean: .2, build: k => {
  for (let i = 0; i < 3; i++) {
    const x = (i - 1) * .5, h = 5 + i * .6; k.cyl(.07, .05, h, 0xd9b44a, x, 0, i * .2, 5);
    for (let j = 0; j < 8; j++) { const a = j * 1.57; k.ball(.17, 0xe9c35a, x + Math.sin(a) * .12, h + j * .16, i * .2 + Math.cos(a) * .12, .8, 1.5, .8, 4); }
  }
} });
addPlant('bigapple', { room: 1.3, size: [.8, 1.3], far: 600, sink: .2, build: k => { k.ball(1.2, 0xd8302a, 0, 1.1, 0, 1, .9, 1, 12); k.cyl(.07, .05, .6, 0x5a3a20, 0, 2.05, 0); k.leaf(.4, .7, 0x4c9a2a, .05, 2.4, 0, .3, .5); } });
addPlant('bigleaf', { room: 1.7, size: [.8, 1.4], tint: [0xe6a33a, 0xd8742a, 0xc9452c, 0x9fbf3a], far: 500, sink: -.02, build: k => { k.leaf(1.6, 3, null, 0, .05, -1.5, .02, 0); k.cyl(.05, .05, 3, 0x7a5a2a, 0, .06, -1.5, 4, Math.PI / 2, 0); } });
// a field mouse's home: a hill with a round door and two windows
addPlant('burrow', { face: true, room: 4.3, size: [.9, 1.2], far: 700, sink: .4, build: k => {
  k.ball(3, 0x7a9a3a, 0, 0, 0, 1.4, .75, 1.2); k.disc(.8, 0x7a4a2a, 0, 1, 3.15, 14, -1.25); k.ball(.08, 0xffd23f, .45, 1.05, 3.2);
  [-1.6, 1.6].forEach(x => k.disc(.35, 0xfff1b8, x, 1.3, 2.85, 10, -1.1));
} });

// ---- around the world ----
addPlant('savannagrass', { size: [.8, 1.4], tint: [0xd8b84a, 0xc9a43c, 0xe0c35a], far: 300, build: k => { for (let i = 0; i < 7; i++) k.blade(.1, 1 + (i % 3) * .3, null, Math.cos(i * 2.4) * .12, Math.sin(i * 2.4) * .12, .45, i * .9); } });
addPlant('feathergrass', { size: [.8, 1.3], far: 260, build: k => { for (let i = 0; i < 6; i++) k.blade(.05, .9 + (i % 2) * .3, 0xd9dccb, Math.cos(i * 2.4) * .1, Math.sin(i * 2.4) * .1, .9, i * 1.1); } });
addPlant('jungleleaf', { room: 1.9, size: [.8, 1.5], tint: [0x2e8b3a, 0x3fa34a, 0x1f7a35], far: 400, build: k => { for (let i = 0; i < 6; i++) k.leaf(.9, 1.9, null, 0, .1 + (i % 2) * .3, 0, .7, i * 1.05); } });
addPlant('cactus', { room: 1.2, size: [.8, 1.4], far: 700, build: k => {
  k.cyl(.32, .3, 3.4, 0x3f8f45, 0, 0, 0, 8); k.ball(.3, 0x3f8f45, 0, 3.4, 0, 1, .6, 1);
  k.cyl(.2, .2, .7, 0x3f8f45, .3, 1.4, 0, 7, 0, -Math.PI / 2); k.cyl(.2, .19, 1.2, 0x3f8f45, .95, 1.4, 0, 7); k.ball(.2, 0x3f8f45, .95, 2.6, 0, 1, .6, 1);
  k.cyl(.18, .18, .6, 0x3f8f45, -.3, 1.9, 0, 7, 0, Math.PI / 2); k.cyl(.18, .17, .9, 0x3f8f45, -.85, 1.9, 0, 7); k.ball(.18, 0x3f8f45, -.85, 2.8, 0, 1, .6, 1);
  k.ball(.12, 0xff4f8a, 0, 3.62, 0); k.ball(.1, 0xffd23f, .95, 2.75, 0);
} });
addPlant('dune', { room: 16, size: [.7, 1.6], far: 1600, sink: 1, build: k => { k.ball(10, 0xe4c27a, 0, 0, 0, 1.6, .32, 1, 12); k.ball(6, 0xdcb86e, 6, 0, 3, 1.4, .3, 1, 10); } });
addPlant('pyramid', { room: 28, size: [.8, 1.2], far: 4000, sink: .5, build: k => { k.cone(28, 34, 0xdcbf7e, 0, 0, 0, 4); k.cone(5, 6, 0xf3dc8a, 0, 28, 0, 4); } });
addPlant('iceberg', { room: 4.5, size: [.6, 1.8], tint: [0xe8f6ff, 0xcfeeff, 0xb8e4ff], far: 1200, sink: .4, build: k => { k.cone(3, 5, null, 0, 0, 0, 5); k.cone(2.2, 3.4, null, 2, 0, 1, 5); k.cone(1.8, 2.6, null, -1.8, 0, -.8, 5); } });
addPlant('snowman', { room: 0.6, size: [.9, 1.2], far: 400, build: k => {
  k.ball(.6, 0xffffff, 0, .5, 0); k.ball(.42, 0xffffff, 0, 1.3, 0); k.ball(.3, 0xffffff, 0, 1.9, 0);
  k.cone(.06, .35, 0xff7a1f, 0, 1.92, .25, 6, Math.PI / 2); k.ball(.04, 0x222222, -.1, 2, .26); k.ball(.04, 0x222222, .1, 2, .26);
  k.cyl(.25, .25, .05, 0x2a2a2a, 0, 2.12, 0, 10); k.cyl(.17, .17, .3, 0x2a2a2a, 0, 2.15, 0, 10); k.torus(.43, .06, 0xe53935, 0, 1.55, 0, Math.PI * 2, Math.PI / 2);
} });
addPlant('igloo', { face: true, room: 3, size: [.9, 1.2], far: 900, sink: .1, build: k => {
  k.lathe([[2.4, 0], [2.3, .8], [2, 1.5], [1.4, 2.1], [.7, 2.4], [0, 2.5]], 0xf2f8ff, 0, 0, 0, 14); k.cyl(2.4, 2.4, 2.5, 0xf2f8ff, 0, -2.5, 0, 14);
  k.cyl(.75, .75, 1.2, 0xf2f8ff, 0, 0, 2.2, 10, Math.PI / 2); k.disc(.62, 0x3a4a5a, 0, .62, 2.83, 10, Math.PI / 2);
  for (let i = 1; i < 4; i++) k.torus(2.45 - i * .32, .02, 0xc5d8ea, 0, i * .6, 0, Math.PI * 2, Math.PI / 2);
} });
addPlant('redrock', { room: 7.5, size: [.7, 1.8], tint: [0xc4572e, 0xb04a28, 0xd06a3a], far: 1500, sink: .5, build: k => { k.ball(4, null, 0, 1, 0, 1.8, .6, 1, 10); k.ball(2.5, null, 3, .8, 1.2, 1.2, .7, 1); } });
// the Kazakh steppe of home: a yurt, white felt and a red door
addPlant('yurt', { face: true, room: 3.3, size: [.95, 1.1], far: 1200, build: k => {
  k.cyl(3, 3, 2.2, 0xf4efe2, 0, 0, 0, 16); k.cyl(3, 3, 2.5, 0x9c9284, 0, -2.5, 0, 16); k.cone(3.25, 1.7, 0xe9e1cf, 0, 2.2, 0, 16); k.cyl(.45, .45, .25, 0x8a5a33, 0, 3.75, 0, 10);
  k.torus(3.02, .07, 0xc0392b, 0, 1.3, 0, Math.PI * 2, Math.PI / 2, 0, 0, 24); k.torus(3.02, .07, 0x2a5ab0, 0, 1.7, 0, Math.PI * 2, Math.PI / 2, 0, 0, 24);
  k.box(1.1, 1.7, .12, 0xc0392b, 0, 0, 3);
} });

// ---- the candy kingdom ----
addPlant('candycane', { room: 0.9, size: [.8, 1.3], far: 600, build: k => {
  for (let i = 0; i < 10; i++) k.cyl(.12, .12, .3, i % 2 ? 0xffffff : 0xe53935, 0, i * .3, 0, 6);
  k.torus(.42, .12, 0xe53935, -.42, 3, 0, Math.PI, 0, 0, 0, 10); k.torus(.42, .07, 0xffffff, -.42, 3, .06, Math.PI, 0, 0, 0, 10);
} });
addPlant('gumdrop', { room: 0.7, size: [.7, 1.6], tint: [0xff3b6b, 0x45c3ff, 0x7be04a, 0xffb02e, 0xc46bff, 0xffe14a], far: 400, build: k => { k.lathe([[0, 0], [.7, 0], [.68, .3], [.5, .65], [.25, .85], [0, .9]], null, 0, 0, 0, 12); } });
addPlant('cupcake', { room: 1, size: [.8, 1.5], tint: [0xffb3d1, 0xb3e5ff, 0xd7b3ff, 0xfff0b3], far: 500, build: k => {
  k.cyl(.75, 1, 1.1, null, 0, 0, 0, 12); k.ball(1.05, 0xfff4f8, 0, 1.25, 0, 1, .5, 1, 12); k.ball(.75, 0xffd1e3, 0, 1.6, 0, 1, .6, 1, 12); k.ball(.25, 0xe0244f, 0, 2.05, 0);
} });
addPlant('icecream', { room: 2, size: [.8, 1.6], tint: [0xffb3d1, 0xa8e6cf, 0xfff3b0, 0xc9a7ff, 0x8d5a3b], far: 1600, build: k => {
  k.cone(1.6, 6, 0xd9a35a, 0, 6, 0, 10, Math.PI); k.ball(1.9, null, 0, 6.6, 0, 1, .9, 1, 12); k.ball(1.5, 0xfff7f0, 0, 8.2, 0, 1, .9, 1, 12); k.ball(.4, 0xe0244f, 0, 9.6, 0);
} });
addPlant('marshmallow', { room: 0.7, size: [.7, 1.5], tint: [0xffffff, 0xffd1e3, 0xd7f0ff], far: 500, build: k => { k.cyl(.6, .6, .9, null, 0, 0, 0, 12); k.ball(.6, null, 0, .9, 0, 1, .25, 1, 12); } });
addPlant('donut', { room: 1.2, size: [.8, 1.5], tint: [0xff8fc7, 0x8d5a3b, 0xfff3b0, 0x9be7ff], far: 500, build: k => {
  k.torus(.75, .42, 0xd99a55, 0, 1.15, 0, Math.PI * 2, 0, 0, 0, 16); k.torus(.75, .38, null, 0, 1.15, .1, Math.PI * 2, 0, 0, 0, 16);
  [0xff3b6b, 0x45c3ff, 0x7be04a, 0xffe14a].forEach((c, i) => k.box(.18, .05, .05, c, Math.sin(i * 1.6) * .8, 1.15 + Math.cos(i * 1.6) * .8, .5, i));
} });
addPlant('gingerhouse', { face: true, room: 2.8, size: [.9, 1.2], far: 1000, build: k => {
  // its roof the right way up, its icing over it, its gables closed (as the cottage's)
  k.box(4, 3, 3.4, 0xb5733a); k.box(4, 2.5, 3.4, 0x9a5a2c, 0, -2.5); k.box(4.6, .25, 2.5, 0xffffff, 0, 3.6, -.85, 0, -.75); k.box(4.6, .25, 2.5, 0xffffff, 0, 3.6, .85, 0, .75);
  k.box(4.4, .4, 2.4, 0x9a5a2c, 0, 3.45, -.8, 0, -.75); k.box(4.4, .4, 2.4, 0x9a5a2c, 0, 3.45, .8, 0, .75);
  [-2, 2].forEach(x => k.blade(3.4, 1.3, 0xb5733a, x, 0, 0, Math.PI / 2, 0, 3));
  k.box(.9, 1.6, .1, 0xff6fa8, 0, 0, 1.72); [-1.2, 1.2].forEach(x => k.box(.8, .8, .1, 0xfff1b8, x, 1.4, 1.72));
  [0xff3b6b, 0x45c3ff, 0x7be04a, 0xffe14a].forEach((c, i) => k.ball(.16, c, -1.5 + i, 3.05, 1.75));
} });
// The Candy Kingdom's own, as the maintainer's daughter asked (2026-12-06): trees with pink leaves and sweets growing on
// them; chocolate bars; cotton candy on its stick and in low clouds; teapots and cups by the tea geysers; milkshakes
addPlant('candytree', { room: 2.2, size: [.85, 1.25], tint: [0xff8ac8, 0xffa6d6, 0xff6fb5, 0xf7a1e0], far: 900, trunk: [3.4, .5], build: k => {
  k.cyl(.26, .18, 3.6, 0x8a5a3a, 0, 0, 0, 7);
  [[0, 4.4, 0, 1.6], [.95, 3.9, .3, 1.15], [-.9, 4, -.25, 1.2], [.15, 5.3, -.3, 1.15]].forEach(([x, y, z, r]) => k.ball(r, null, x, y, z, 1, .9, 1, 7));
  const sweets = [0xff2d55, 0xffd23f, 0x3fa9ff, 0x4cd964, 0xb06cf0, 0xff9500];
  [[1.3, 4.2, .9], [-1.2, 4.6, .8], [.4, 5, 1.3], [1.6, 3.6, -.2], [-.6, 5.6, -.9], [.1, 4, -1.5]].forEach(([x, y, z], i) => {
    const c = sweets[i % sweets.length];
    k.ball(.24, c, x, y, z, 1.4, 1, 1, 5); k.cone(.13, .2, c, x + .36, y - .1, z, 4, 0, -Math.PI / 2); k.cone(.13, .2, c, x - .36, y - .1, z, 4, 0, Math.PI / 2);
  });
} });
addPlant('chocobar', { room: 0.9, size: [.8, 1.3], tint: [0xd32f2f, 0x1e88e5, 0x8e24aa, 0xf9a825, 0x43a047], far: 700, lean: .25, build: k => {
  k.box(1.1, 2.2, .3, 0x5d3a1a);
  for (let i = 0; i < 3; i++) for (let j = 0; j < 2; j++) k.box(.42, .48, .08, 0x6d4422, -.25 + j * .5, 1.12 + i * .55, .17);
  k.box(1.2, 1.05, .36, null); k.box(1.22, .12, .38, 0xd9d9d9, 0, 1.05);
  k.box(.5, .3, .05, 0xffffff, 0, .4, .19);
} });
addPlant('cottoncandy', { room: 0.8, size: [.85, 1.3], tint: [0xffa6d6, 0xff8ac8, 0xb8d8ff, 0xd8b8ff], far: 900, build: k => {
  k.cyl(.05, .04, 1.4, 0xf4efe2, 0, 0, 0, 5);
  [[0, 2.1, 0, .75], [.4, 2.3, .2, .5], [-.35, 2.4, -.15, .5], [.05, 2.6, -.3, .45], [-.1, 1.8, .35, .45]].forEach(([x, y, z, r]) => k.ball(r, null, x, y, z, 1, 1, 1, 6));
} });
// its room its whole spread: kept off the road by its middle alone, one in ten hung over the asphalt at head height
// (review, 2026-12-06)
// what it is built of kept, as the sky's clouds keep theirs (puffs: x, y, z, its three radii, its colour): the app
// draws each as a soft puff
const COTTON_CLOUD = [[0, 0, 0, 2.2], [1.9, -.3, .4, 1.6], [-1.8, -.2, -.3, 1.7], [.6, .9, -.5, 1.5], [-.7, .8, .6, 1.4], [2.9, -.6, -.2, 1.1], [-2.8, -.5, .4, 1.1]]
  .map(([x, y, z, r], i) => [x, y, z, r, r * .8, r, [0xffc8e6, 0xffb3dc, 0xffd6ec, 0xf5c8ff][i % 4]]);
addPlant('cottoncloud', { room: 3.6, size: [1.3, 2.6], far: 1500, float: 3.8, puffs: COTTON_CLOUD, build: k => {
  // lit by nothing, as the sky's clouds (fairyClouds): lit, it was a dark lump against the sky
  k.glow(() => COTTON_CLOUD.forEach(([x, y, z, r, , , c]) => k.ball(r, c, x, y, z, 1, .8, 1, 7)));
} });
addPlant('teapot', { face: true, room: 2.4, size: [.85, 1.2], tint: [0xffffff, 0xffe0f0, 0xd8ecff, 0xfff2c4], far: 1000, build: k => {
  k.ball(1.6, null, 0, 1.45, 0, 1, .9, 1, 12); k.cyl(1.05, 1.15, .25, null, 0, 0, 0, 12); k.cyl(1.05, 1.05, 2.5, null, 0, -2.5, 0, 12);
  k.ball(.85, null, 0, 2.7, 0, 1, .45, 1, 10); k.ball(.22, 0xff6fa8, 0, 3.15, 0);
  k.cyl(.3, .16, 1.8, null, 0, 1, 1.25, 7, .95); k.torus(.62, .16, null, 0, 1.6, -1.55, Math.PI * 1.3, 0, Math.PI / 2, Math.PI * .35, 10);
  [0, 1, 2, 3, 4].forEach(i => k.ball(.16, [0xff6fa8, 0x45c3ff, 0x7be04a, 0xffd23f, 0xb06cf0][i], Math.sin(i * 1.26) * 1.55, 1.5, Math.cos(i * 1.26) * 1.55));
} });
addPlant('teacup', { room: 1.4, size: [.8, 1.2], tint: [0xffffff, 0xffc8e0, 0xc8e4ff, 0xd8ffd0, 0xfff0b0], far: 800, build: k => {
  k.cyl(1.25, 1.25, .1, null, 0, 0, 0, 14); k.cyl(.55, .85, 1, null, 0, .1, 0, 12);
  k.disc(.8, 0x9a4f1f, 0, 1.0, 0, 14); k.torus(.32, .09, null, .9, .6, 0, Math.PI * 2, 0, 0, 0, 8);
  k.ball(.09, 0xffffff, 0, 1.25, 0, 1, 2.4, 1); k.ball(.08, 0xffffff, .2, 1.55, .1, 1, 2.2, 1);
} });
addPlant('milkshake', { room: 1, size: [.85, 1.3], tint: [0xff8ac8, 0x9a5a33, 0xfff176, 0x8ad8ff], far: 900, build: k => {
  k.cyl(.62, .78, 2.4, 0xe8f6ff, 0, 0, 0, 10); k.cyl(.56, .72, 2.1, null, 0, .15, 0, 10);
  [[0, 2.55, 0, .6], [.3, 2.75, .1, .4], [-.25, 2.8, -.1, .38]].forEach(([x, y, z, r]) => k.ball(r, 0xffffff, x, y, z));
  k.ball(.2, 0xd8172f, 0, 3.15, 0); k.cyl(.07, .07, 1.9, 0xff2d55, .2, 1.8, 0, 5, 0, -.35);
} });
// Around the World's new lands (the maintainer, 2026-12-06): a rainforest's tall trees with lianas, a bamboo grove's
// stalks, lavender in its rows
addPlant('jungletree', { room: 2.4, size: [.8, 1.35], tint: [0x2e7d32, 0x388e3c, 0x1b5e20, 0x43a047], far: 1300, trunk: [6, .7], build: k => {
  k.cyl(.45, .3, 7.5, 0x6d4c33, 0, 0, 0, 7);
  [[0, 8.2, 0, 2.6, .55], [1.8, 7.1, .5, 1.8, .5], [-1.7, 7.3, -.6, 1.9, .5], [.3, 9.3, -.9, 1.7, .5]].forEach(([x, y, z, r, f]) => k.ball(r, null, x, y, z, 1, f, 1, 7));
  [[.9, .4], [-.8, .6], [.2, -1]].forEach(([x, z]) => k.cyl(.05, .04, 5.5, 0x4c8a2a, x, 2, z, 4, (z > 0 ? .08 : -.08)));
  [[.5, 0], [-.5, .3], [0, -.5]].forEach(([x, z]) => k.box(.35, .9, .25, 0x5a3a20, x, 0, z, Math.atan2(x, z)));
} });
addPlant('bamboo', { room: 0.8, size: [.8, 1.3], far: 900, lean: .12, build: k => {
  [[0, 0, 8], [.45, .2, 7], [-.35, .3, 6.5], [.1, -.45, 7.5]].forEach(([x, z, h]) => {
    k.cyl(.11, .09, h, 0x7cb342, x, 0, z, 5); [.3, .62].forEach(f => k.cyl(.125, .125, .08, 0x558b2f, x, h * f, z, 5));
    [[.5, .3], [-.5, .4], [.4, -.4]].forEach(([dx, dz], i) => k.leaf(.18, .9, 0x689f38, x + dx * .6, h - .8 - i * 1.4, z + dz * .6, .9, Math.atan2(dx, dz)));
  });
} });
addPlant('lavender', { bloom: true, room: 0.6, size: [.8, 1.2], clump: 12, tint: [0x9575cd, 0x7e57c2, 0xb39ddb], far: 600, build: k => {
  k.ball(.55, 0x6f8f4a, 0, .3, 0, 1, .55, 1, 5);
  for (let i = 0; i < 5; i++) { const a = i * 1.26, d = i ? .28 : 0; k.cone(.08, .7, null, Math.sin(a) * d, .5, Math.cos(a) * d, 3); }
} });
addPlant('chocorock', { room: 0.9, size: [.7, 1.6], tint: [0x6b3f1f, 0x7a4a26, 0x5a3218], far: 600, sink: .2, build: k => { k.box(1.6, .7, 1, null, 0, 0, 0, .3); k.box(.7, .1, .45, 0x8a5a33, -.35, .7, 0, .3); k.box(.7, .1, .45, 0x8a5a33, .4, .7, .1, .3); } });
