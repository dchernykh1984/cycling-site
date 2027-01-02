'use strict';
/* What stands and who lives on the shores of the Sea of Monsters and on its water (js/fairy.js addPlant, addAnimal;
   #814): the beach's, the wrecked town's, the rocks'. A kind that "lives" at "sea" floats on it, no more than the land's
   own stand in it; what is under it is fairy/undersea.js's. */
const SH_BRIGHT = [0xff5a5f, 0x2f9be0, 0xffc928, 0x3fbf7f, 0xff8a3c, 0xb06cf0], SH_SAND = 0xd9bb80, SH_WOOD = 0x9a7650, SH_BONE = 0xe4dcc4, SH_STONE = 0xa39786, SH_DARK = 0x2a2622;
// a boat's hull l metres long, w wide and d deep from its gunwale to its keel, its ends drawn up, its bow along +z;
// colours from the keel up
function shHull(k, l, w, d, colours, y = 0, z = 0) {
  k.skin(Array.from({ length: 9 }, (_, i) => {
    const u = i / 4 - 1, half = w / 2 * (u < 0 ? 1 - .45 * u ** 4 : Math.max(.03, 1 - u ** 2.4)), up = d * .3 * u * u, deep = d * (1 - .3 * Math.abs(u) ** 3);
    return [[-1, 0], [-.94, .4], [-.62, .8], [0, 1], [.62, .8], [.94, .4], [1, 0]].map(([a, b]) => [a * half, y + up - b * deep, z + u * l / 2, (1 - b) * (colours.length - 1)]);
  }), colours);
  k.disc(1, SH_WOOD, 0, y + .03, z - l * .04, 14, 0, 0, w * .44, l * .42);
}

// ---- the beach ----
addPlant('umbrella', { room: 1.6, size: [1, 1.3], tint: SH_BRIGHT, far: 400, lean: .2, build: k => {
  k.cyl(.045, .04, 2.6, 0xf4efe2); k.ball(.07, 0xffffff, 0, 2.62, 0);
  for (let i = 0; i < 8; i++) k.slab([[0, 0], [-.58, -1.5], [.58, -1.5]], 0, i % 2 ? 0xffffff : null, 0, 2.6, 0, i * Math.PI / 4, -1.19);
  k.box(.75, .03, 1.7, null, 1, 0, .3, .4); k.box(.2, .034, 1.72, 0xffffff, 1, 0, .3, .4); // a towel by it
} });
addPlant('deckchair', { room: .8, size: [1, 1.25], tint: SH_BRIGHT, far: 250, build: k => {
  k.box(.58, 1.25, .03, null, 0, .26, .45, 0, -.95); [-.17, .17].forEach(x => k.box(.1, 1.26, .034, 0xffffff, x, .26, .45, 0, -.95));
  [-.32, .32].forEach(x => { k.bar([x, 0, .62], [x, 1.02, -.6], .05, .05, SH_WOOD); k.bar([x, 0, -.5], [x, .62, .12], .05, .05, SH_WOOD); });
} });
addPlant('sandcastle', { room: 1.5, size: [.9, 1.7], tint: SH_BRIGHT, far: 300, build: k => {
  k.cyl(1.35, 1.2, .3, 0xcbab6d, 0, 0, 0, 14); k.cyl(.85, .8, .65, SH_SAND, 0, .25, 0, 8);
  [[.72, .72], [-.72, .72], [.72, -.72], [-.72, -.72]].forEach(([x, z]) => { k.cyl(.26, .23, .75, SH_SAND, x, .2, z, 8); k.cone(.3, .38, 0xcfae70, x, .95, z, 8); });
  k.cyl(.36, .3, 1.15, SH_SAND, 0, .5, 0, 8); k.cone(.4, .55, 0xcfae70, 0, 1.65, 0, 8);
  k.cyl(.015, .015, .6, SH_WOOD, 0, 2.15, 0, 4); k.slab([[0, 0], [.42, .14], [0, .28]], 0, null, 0, 2.45, 0);
  k.box(.3, .4, .06, 0x8f7443, 0, .25, .84); k.disc(.16, 0xfff1d8, .5, .8, .5, 7, .9);
} });
addPlant('beachhut', { face: true, room: 2, size: [.95, 1.15], tint: SH_BRIGHT, far: 1100, build: k => {
  k.box(2.4, 2.1, 2.4, null); k.box(2.4, 2.5, 2.4, 0x9c8a6a, 0, -2.5);
  for (let i = 0; i < 4; i++) k.box(.28, 2.1, 2.44, 0xffffff, -.95 + i * .63, 0, 0);
  k.slab([[-1.2, 0], [1.2, 0], [0, 1]], 2.4, null, 0, 2.1, 0);
  [-1, 1].forEach(s => k.box(1.75, .1, 2.8, 0xffffff, s * .66, 2.52, 0, 0, 0, -s * .69));
  k.box(.85, 1.7, .08, 0xffffff, 0, 0, 1.2); k.box(.66, 1.5, .1, 0x4aa8d8, 0, 0, 1.21); k.ball(.05, 0xffd23f, .22, .8, 1.29);
  k.box(1.5, .2, .8, SH_WOOD, 0, 0, 1.6); k.torus(.26, .08, 0xff5a5f, 0, 2.45, 1.24, Math.PI * 2, 0, 0, 0, 10);
} });
addPlant('beachball', { room: .4, size: [1, 1.7], tint: SH_BRIGHT, far: 200, build: k => {
  k.ball(.36, null, 0, .36, 0, 1, 1, 1, 9); [0, 1, 2].forEach(i => k.torus(.335, .045, 0xffffff, 0, .36, 0, Math.PI * 2, 0, i * Math.PI / 3, 0, 14));
} });
addPlant('surfboard', { room: .5, size: [1, 1.3], tint: SH_BRIGHT, far: 320, lean: .35, clump: 3, build: k => {
  k.ball(1.1, null, 0, .95, 0, .3, 1, .05, 10); k.box(.07, 1.9, .125, 0xffffff, 0, 0, 0);
} });
addPlant('scallop', { room: .4, size: [.5, 1.2], tint: [0xffc9b8, 0xffe0a8, 0xf7b2d9, 0xfff1dc, 0xd9c2f0], far: 150, lean: .5, build: k => {
  for (let i = -3; i <= 3; i++) { const a = i * .33, x = Math.sin(a) * .8, y = .08 + Math.cos(a) * .8; k.cone(.17, .84, null, x, y, 0, 4, 0, Math.PI - a); k.ball(.15, null, x, y, 0, 1, .8, 1, 4); }
  k.box(.36, .16, .14, 0xe8b89a, 0, 0, 0);
} });
addPlant('conch', { room: .4, size: [.6, 1.3], tint: [0xffb48a, 0xf2d6b0, 0xe59ab0], far: 140, build: k => {
  [[.3, 0], [.25, .2], [.19, .37], [.13, .5], [.07, .61]].forEach(([r, x]) => k.ball(r, null, x, .28, 0, .72, 1, 1, 5));
  k.leaf(.34, .55, 0xff9a9a, -.1, .12, .1, .5, .5); k.cone(.05, .2, null, .66, .26, 0, 5, 0, -1.5);
} });
const shStar = { room: .4, size: [.9, 1.9], tint: [0xff7043, 0xe53935, 0xffb02e, 0xb06cf0], far: 160, build: k => {
  k.ball(.13, null, 0, .07, 0, 1, .6, 1, 6);
  for (let i = 0; i < 5; i++) { const a = i * Math.PI * .4; k.cone(.1, .42, null, Math.sin(a) * .04, .06, Math.cos(a) * .04, 5, Math.PI / 2, -a); k.ball(.035, 0xfff1d8, Math.sin(a) * .2, .1, Math.cos(a) * .2, 1, 1, 1, 3); }
} };
addPlant('starfish', shStar);
addPlant('driftwood', { room: 1.5, size: [.8, 1.4], far: 260, build: k => {
  k.cyl(.17, .1, 2.8, 0xb7aa95, -1.3, .15, 0, 7, 0, -1.5); k.cyl(.08, .03, 1.1, 0xb7aa95, .1, .25, 0, 5, .5, -.7); k.cyl(.07, .03, .9, 0xa89a84, -.5, .2, 0, 5, -.9, .5); k.cyl(.1, .07, 1.6, 0xa89a84, .3, .08, -.7, 6, 1.5, .5);
} });
addPlant('dunegrass', { size: [.9, 1.7], tint: [0x9db062, 0xb8b56a, 0x86a05a], far: 150, clump: 4, build: k => { for (let i = 0; i < 8; i++) k.blade(.05, .75 + (i % 3) * .17, null, Math.cos(i * 2.4) * .1, Math.sin(i * 2.4) * .1, .6, i * .8); } });
addPlant('rowboat', { room: 2.2, size: [.9, 1.2], far: 500, lean: .12, build: k => {
  shHull(k, 4.2, 1.7, .75, [0xc0392b, 0xe9e1cf, 0xffffff], .78); [-.7, .5].forEach(z => k.box(1.3, .07, .32, 0xc79a62, 0, .76, z));
  [-1, 1].forEach(s => k.bar([s * .5, .86, -1.2], [s * 1.5, .1, .8], .06, .06, SH_WOOD));
} });
// a watchman's tower of the beach
addPlant('lifeguard', { face: true, room: 2, size: [1, 1.15], far: 900, build: k => {
  [[-.9, -.9], [.9, -.9], [-.9, .9], [.9, .9]].forEach(([x, z]) => k.bar([x * 1.21, -2.5, z * 1.21], [x * .9, 2.6, z * .9], .14, .14, 0xf4efe2));
  k.box(2.4, .14, 2.4, SH_WOOD, 0, 2.6); k.box(1.7, 1.5, 1.5, 0xff5a5f, 0, 2.74, -.2); k.box(1.2, .7, .06, 0xbfe6ff, 0, 3.3, .56); k.slab([[-1.2, 0], [1.2, 0], [0, .6]], 2.3, 0xffffff, 0, 4.24, 0);
  k.bar([0, 0, 2.5], [0, 2.6, 1.2], .7, .08, SH_WOOD); k.cyl(.03, .03, 1.5, 0xf4efe2, .8, 4.3, -.8, 5); k.box(.7, .4, .03, 0xffc928, 1.15, 5.35, -.8); k.torus(.28, .08, 0xffffff, -.9, 3, .25, Math.PI * 2, 0, Math.PI / 2, 0, 10);
} });

// ---- the wrecked town: a fairy tale's, towers and small houses ----
const SH_PLASTER = [0xd9c4a0, 0xc9a98a, 0xb9c0b4, 0xd0b0a8, 0xc2b59a], SH_TILE = 0xa8452f;
// a house with its one side and half its roof gone
addPlant('brokenhouse', { face: true, room: 3.1, size: [.95, 1.3], tint: SH_PLASTER, far: 1300, build: k => {
  k.box(4.4, 2.6, 3.8, 0x8a7f72, 0, -2.5); k.box(4.5, .25, 3.9, 0x7a7066, 0, 0);
  k.slab([[-2.2, 0], [2.2, 0], [2.2, 1], [1.7, 1.5], [1.9, 2.1], [1.1, 2.9], [.7, 3.5], [0, 4.4], [-2.2, 2.7]], .28, null, 0, .2, -1.75); // its back wall, its gable broken
  k.slab([[-2.2, 0], [1.5, 0], [1.3, .8], [.8, 1.2], [.9, 1.9], [.1, 2.4], [-.4, 2.3], [-2.2, 2.7]], .28, null, 0, .2, 1.75, 0, 0, 0, [[[-1.1, 0], [-.3, 0], [-.3, 1.5], [-1.1, 1.5]]]);
  k.box(.28, 2.7, 3.6, null, -2.07, .2, 0); k.box(.28, .9, 1.5, null, 2.07, .2, -.9); k.box(.3, .7, .8, 0x3a3029, -2.08, 1.3, .2);
  k.box(1.9, .18, 4.1, SH_TILE, -1.55, 3.3, 0, 0, 0, .66); k.bar([-2.3, 2.9, 1.2], [0, 4.5, 1.2], .14, .14, 0x5d4330); k.bar([0, 4.5, -1.6], [1.5, 3.3, -1.4], .14, .14, 0x5d4330); k.bar([0, 4.55, -1.8], [0, 4.5, 1.4], .15, .15, 0x5d4330);
  k.box(.5, 1.3, .5, 0x8d6e63, -1.5, 3.6, -1); k.slab([[-.5, 0], [.5, 0], [.45, 1.5], [-.5, 1.5]], .07, 0x7a4b2a, -.5, .1, 2.35, .5, -.35); // its door hanging open
  [[1.6, 0, 2.6, .5], [2.8, 0, .8, .7], [2.6, 0, 1.9, .4], [.9, 0, 3, .35]].forEach(([x, y, z, r], i) => k.box(r, r * .7, r * .9, null, x, y, z, i, .2, .3));
} });
// a round tower bitten off, its pointed roof knocked askew on it
addPlant('brokentower', { tall: 12, room: 4.6, size: [.85, 1.25], tint: SH_PLASTER, far: 2200, sink: .6, build: k => {
  k.cyl(2, 1.75, 6.5, null, 0, 0, 0, 12);
  [[0, 2.6], [.55, 2.1], [1.1, 1.2], [1.65, .5], [4.9, .9], [5.5, 1.9]].forEach(([a, h]) => k.box(.95, h, .4, null, Math.sin(a) * 1.6, 6.3, Math.cos(a) * 1.6, a));
  k.disc(1.5, SH_DARK, 0, 6.52, 0, 12); k.torus(1.84, .14, 0x8a7f72, 0, 4.4, 0, Math.PI * 2, Math.PI / 2, 0, 0, 14);
  k.box(1, 1.9, .2, SH_DARK, 0, .3, 1.88); [[.8, 3.2], [3.6, 5]].forEach(([a, y]) => k.box(.5, .9, .2, SH_DARK, Math.sin(a) * 1.78, y, Math.cos(a) * 1.78, a));
  k.cone(2.35, 3.9, SH_TILE, .75, 7.1, .2, 10, .12, -.38); k.cyl(.05, .05, 1.3, SH_WOOD, 2.2, 10.7, .65, 4, .12, -.38); k.slab([[0, 0], [.9, .2], [0, .5]], 0, 0xf2c14e, 2.55, 11.4, .8); // its hat knocked askew
  [[2.5, 2.8, .8], [-2.4, 2, .6], [-2.8, -1, .9], [1, 3.4, .5]].forEach(([x, z, r], i) => k.box(r, r * .7, r, null, x, .4, z, i * .8, .2));
} });
addPlant('rubble', { room: 1.2, size: [.7, 1.8], tint: [...SH_PLASTER, 0xa8452f], far: 280, sink: .1, build: k => {
  for (let i = 0; i < 8; i++) { const a = i * 2.4, d = .25 + (i % 4) * .25; k.box(.42 - i * .025, .3, .34, i % 3 ? null : 0x8a7f72, Math.sin(a) * d, i < 3 ? .2 : 0, Math.cos(a) * d, a, (i % 3 - 1) * .4, (i % 2) * .4); }
  k.bar([-.6, 0, -.4], [.5, .8, .3], .1, .1, 0x5d4330);
} });
addPlant('bentlamp', { room: .5, size: [.9, 1.15], far: 420, lean: .3, build: k => {
  k.cyl(.16, .1, .5, 0x3a3f44, 0, 0, 0, 8); k.bar([0, .4, 0], [.15, 2.2, 0], .1, .1, 0x3a3f44); k.bar([.15, 2.2, 0], [1.05, 3, .1], .09, .09, 0x3a3f44); k.bar([1.05, 3, .1], [1.5, 2.5, .15], .08, .08, 0x3a3f44);
  k.cyl(.2, .13, .4, 0x50575e, 1.5, 2.08, .15, 6); k.glow(() => k.ball(.15, 0xffc46a, 1.5, 2.02, .15));
} });
// a town wall's stretch, its battlements half gone
addPlant('townwall', { room: 3.6, size: [.9, 1.2], far: 1100, sink: .7, build: k => {
  k.slab([[-3.5, 0], [3.5, 0], [3.5, 1.4], [2.6, 1.9], [2.2, 3], [1, 3.4], [-3.5, 3.8]], .9, SH_STONE);
  [-3.2, -2, -.8].forEach(x => k.box(.7, .8, .9, SH_STONE, x, 3.55, 0)); [[2.8, 1.3, .7], [1.6, -1.2, .8], [3.3, -.6, .5]].forEach(([x, z, r], i) => k.box(r, r * .8, r, 0x8f8475, x, .6, z, i, .2));
} });
// the bones of a beast of long ago: its ribs, as high as a house, out of the sand, and its skull
addPlant('giantribs', { room: 6, size: [.8, 1.3], far: 1400, sink: .8, build: k => {
  for (let i = 0; i < 6; i++) { const r = 3.6 - Math.abs(i - 2) * .45, z = -5 + i * 2; [0, 1].forEach(s => k.torus(r, .22 - i * .012, SH_BONE, 0, .2, z, Math.PI * .44, 0, s * Math.PI, 0, 9)); k.ball(.42, 0xd6ccb0, 0, r + .15, z, .8, .7, 1.5, 6); }
} });
addPlant('dragonskull', { room: 3, size: [.9, 1.4], far: 900, sink: .5, build: k => {
  k.ball(1.25, SH_BONE, 0, 1.35, -.5, 1, .85, 1.15, 9); k.ball(.85, SH_BONE, 0, 1.05, 1.2, .85, .6, 1.6, 8);
  [-1, 1].forEach(s => { k.ball(.36, SH_DARK, s * .62, 1.6, .38, .7, 1, .6); k.ball(.13, SH_DARK, s * .25, 1.35, 2.4); k.cone(.24, 2, 0xcfc3a0, s * .7, 2, -1, 6, -.9, -s * .5); for (let i = 0; i < 4; i++) k.cone(.1, .5, 0xfff8e4, s * (.55 - i * .06), .95, .7 + i * .45, 5, Math.PI); });
  k.ball(.7, 0xd6ccb0, 0, .5, 1, 1, .35, 1.9, 8);
} });
// where the land eater went down: a ring of earth thrown up round a hole
addPlant('burrowhole', { room: 4.4, size: [.7, 1.4], far: 800, sink: .35, build: k => {
  k.lathe([[4.3, 0], [3.3, .9], [2.5, 1.35], [1.9, 1.1], [1.5, .35]], 0x96704c, 0, 0, 0, 14); k.disc(1.75, 0x1d1512, 0, .45, 0, 14);
  for (let i = 0; i < 9; i++) { const a = i * .71, d = 3 + (i % 3) * .6; k.ball(.3 + (i % 3) * .14, 0x86633f, Math.sin(a) * d, .7 - (i % 3) * .2, Math.cos(a) * d, 1, .8, 1, 5); }
} });
addPlant('thornbush', { room: .7, size: [.8, 1.6], tint: [0x7a5a40, 0x8a6a48, 0x6b4c38], far: 260, build: k => {
  for (let i = 0; i < 9; i++) { const a = i * 2.4, lean = .35 + (i % 3) * .3; k.cyl(.03, .008, 1 + (i % 3) * .2, null, 0, 0, 0, 3, Math.cos(a) * lean, Math.sin(a) * lean); }
} });
// cracked ground that still glows a little
addPlant('embercrack', { room: 1.6, size: [.8, 1.8], far: 420, sink: -.03, build: k => {
  const bolt = (w, c, y) => k.slab([[-1.6, -.2], [-.7, .15 * w], [-.2, -.1], [.5, .25 * w], [1.5, .05], [.6, -.05 * w], [-.1, -.35 * w], [-.8, -.12 * w]], 0, c, 0, y, 0, 0, -Math.PI / 2);
  bolt(1.9, 0x2b201b, 0); k.glow(() => bolt(.8, 0xff8a2a, .012));
} });

// ---- the rocks ----
// a stack standing in the sea, foam round its foot
addPlant('seastack', { lives: 'sea', room: 5, size: [.7, 2.2], tint: [0x8d7b6a, 0x7d6e60, 0x9a8874], far: 2600, sink: 6, build: k => {
  const turn = (r, h, x, z, s) => k.lathe([[r * 2.1, -20], [r * 1.5, -6], [r * 1.35, 0], [r * 1.2, 6], [r * .95, 6 + h * .35], [r * 1.02, 6 + h * .55], [r * .7, 6 + h * .85], [r * .35, 6 + h], [0, 6 + h * 1.02]], null, x, 0, z, 8, 1, 1, s);
  turn(2.6, 9, 0, 0, .85); turn(1.6, 5, 3, 1.4, 1); k.ball(1.1, 0x7f9a4a, 0, 14.8, 0, 1, .4, .9, 7);
  k.disc(4.6, 0xf2fbff, .8, 6.06, .4, 14, 0, 0, 1.1, .9); [[3.8, .8], [-3.4, 1.4], [1, 3.6]].forEach(([x, z]) => k.ball(.5, 0xffffff, x, 6.05, z, 1.3, .5, 1, 6));
} });
addPlant('cliffpine', { room: 1.6, size: [.8, 1.3], far: 1200, trunk: [2.4, .5], lean: .12, build: k => {
  k.cyl(.24, .17, 2.6, 0x6b4a34, 0, 0, 0, 6, 0, .22); k.cyl(.17, .1, 2.2, 0x6b4a34, -.57, 2.5, 0, 6, 0, .7); k.cyl(.08, .05, 1.3, 0x6b4a34, -.4, 2.2, 0, 5, .2, -.9);
  [[-2, 4.3, 0, 1.5], [-.9, 4.9, .5, 1.25], [.7, 3.2, .1, .9], [-1.4, 5.2, -.6, 1]].forEach(([x, y, z, r]) => k.ball(r, 0x3f7a48, x, y, z, 1.15, .42, 1, 7));
} });
addPlant('seamoss', { room: .35, size: [.7, 1.8], tint: [0x7fa04a, 0x96b052, 0x6a8f4a], far: 130, build: k => { k.ball(.42, null, 0, .05, 0, 1.2, .4, 1, 6); k.ball(.3, null, .4, .03, .2, 1.1, .4, 1, 6); for (let i = 0; i < 4; i++) k.ball(.06, 0xff8fc0, Math.sin(i * 1.7) * .25, .23, Math.cos(i * 1.7) * .22, 1, 1, 1, 3); } });
addPlant('thrift', { bloom: true, size: [.9, 1.6], tint: [0xff8fc0, 0xf06aa8, 0xffb7d6], far: 130, clump: 4, build: k => { k.ball(.22, 0x5f8a4a, 0, .05, 0, 1, .5, 1, 5); for (let i = 0; i < 5; i++) { const x = Math.sin(i * 1.3) * .17, z = Math.cos(i * 1.3) * .17; k.blade(.03, .32, 0x5f8a4a, x, z, .1, i, 0, .05); k.ball(.075, null, x, .38, z, 1, .8, 1, 4); } } });
addPlant('cairn', { room: .8, size: [.8, 1.5], tint: [0x9a9188, 0x857b70, 0xaaa094], far: 320, build: k => { [[.55, 0], [.44, .32], [.34, .6], [.24, .84], [.14, 1.02]].forEach(([r, y], i) => k.ball(r, null, (i % 2 - .5) * .1, y + .15, (i % 3 - 1) * .07, 1.1, .5, 1, 6)); } });
addPlant('seabirdnest', { room: .6, size: [1, 1.5], far: 220, build: k => { k.torus(.38, .14, 0x8d7350, 0, .13, 0, Math.PI * 2, Math.PI / 2, 0, 0, 12); k.torus(.34, .09, 0xa58a60, 0, .24, 0, Math.PI * 2, Math.PI / 2, 0, 0, 10); [[0, .12], [.13, -.06], [-.13, -.06]].forEach(([x, z]) => k.ball(.12, 0xbfe3e0, x, .2, z, .85, 1.1, .85, 6)); } });
addPlant('cragrock', { room: 2.4, size: [.7, 2], tint: [0x8d7b6a, 0x7d6e60, 0x9a8874, 0x6f6458], far: 900, sink: .7, build: k => {
  [[0, 0, 1.7, 3], [1.3, .7, 1.1, 2], [-1.2, .5, 1, 1.5]].forEach(([x, z, r, h], i) => k.lathe([[r, 0], [r * .95, h * .5], [r * .6, h * .9], [0, h]], null, x, 0, z, 6 + i, 1, 1, .8));
} });

// ---- what stands in a place of its own (js/fairy.js a route's "things") ----
addPlant('lighthouse', { tall: 31, room: 5, size: [1, 1], far: 4000, sink: 1, build: k => {
  k.cyl(5.4, 4.8, 2.4, SH_STONE, 0, 0, 0, 14); k.cyl(3.3, 3, 4, 0xf7f4ea, 0, 2, 0, 16);
  for (let i = 0; i < 5; i++) k.cyl(3 - i * .24, 2.76 - i * .24, 4, i % 2 ? 0xf7f4ea : 0xd8352a, 0, 6 + i * 4, 0, 16);
  k.cyl(2.5, 2.5, .3, 0x3a3f44, 0, 26, 0, 16); k.torus(2.45, .05, 0x3a3f44, 0, 27.2, 0, Math.PI * 2, Math.PI / 2, 0, 0, 16); for (let i = 0; i < 12; i++) k.cyl(.04, .04, 1, 0x3a3f44, Math.sin(i * .5236) * 2.45, 26.2, Math.cos(i * .5236) * 2.45, 4);
  k.glow(() => k.cyl(1.05, 1.05, 2.2, 0xffe9a0, 0, 26.5, 0, 10)); for (let i = 0; i < 8; i++) k.cyl(.07, .07, 2.5, 0x3a3f44, Math.sin(i * .7854) * 1.35, 26.3, Math.cos(i * .7854) * 1.35, 4);
  k.cone(1.9, 1.7, 0xd8352a, 0, 28.8, 0, 14); k.ball(.25, 0xf2c14e, 0, 30.6, 0);
  k.box(1.5, 2.4, .5, 0x4aa8d8, 0, 2.4, 3.05); k.box(1.9, .3, .9, 0xffffff, 0, 4.8, 3.1); [[.5, 9], [-.6, 14], [.4, 19]].forEach(([a, y]) => k.box(.8, 1.2, .3, 0x2c3e50, Math.sin(a) * 2.75, y, Math.cos(a) * (3.05 - y * .045), a));
  k.box(4.4, 2.8, 3.6, 0xf7f4ea, -6, .6, -1); k.slab([[-2.6, 0], [2.6, 0], [0, 1.9]], 4, 0xd8352a, -6, 3.4, -1); k.box(.9, 1.8, .1, 0x4aa8d8, -6, 1, .85); [-7.5, -4.6].forEach(x => k.box(.8, .8, .1, 0xbfe6ff, x, 1.8, .85));
} });
// a landing of planks out into the sea, its root on the shore
addPlant('jetty', { lives: 'sea', room: 3, size: [1, 1], far: 1200, build: k => {
  k.box(3, .22, 46, 0xa9835a, 0, 1.5, 17); for (let i = 0; i < 12; i++) k.box(3.04, .03, .25, 0x86643f, 0, 1.72, -4 + i * 4);
  for (let i = 0; i < 9; i++) [-1, 1].forEach(s => { k.cyl(.17, .15, 9.4, 0x6f5236, s * 1.4, -7, -4 + i * 5.4, 6); if (i > 2) k.ball(.2, 0xf7f4ea, s * 1.4, 2.42, -4 + i * 5.4, 1, .6, 1, 6); });
  [-1, 1].forEach(s => k.bar([s * 1.4, 2.15, 7], [s * 1.4, 2.15, 39], .05, .05, 0xe8dcc0)); k.box(8, .22, 4, 0xa9835a, 0, 1.5, 41); [[-3.6, 42.6], [3.6, 42.6]].forEach(([x, z]) => { k.cyl(.07, .07, 2.6, 0x3a3f44, x, 1.7, z, 6); k.glow(() => k.ball(.24, 0xffe9a0, x, 4.4, z)); });
  [[-3.1, 20, 0xe53935], [3.2, 30, 0x2f9be0], [-3.1, 34, 0xffb300]].forEach(([x, z, c]) => { const at = k.parts['']; shHull(k, 4.6, 1.8, .8, [c, 0xffffff, c], .35, z); const g = at.lit.slice(-2); g.forEach(m => m.translate(x, 0, 0)); });
} });
// the town's clock, stopped at the minute the land eater came: its tower cracked and leaning
addPlant('clocktower', { tall: 28, face: true, room: 4, size: [1, 1], far: 2600, sink: .8, build: k => {
  k.box(7.6, 4.1, 7.6, SH_STONE, 0, -2.5); k.box(5.6, 13, 5.6, 0xd9c4a0, .2, 1.4, 0, 0, 0, -.035); k.box(6.3, .5, 6.3, SH_STONE, .7, 14.2, 0, 0, 0, -.035); k.box(5.6, 5.4, 5.6, 0xcbb088, .72, 14.7, 0, 0, 0, -.035);
  k.cyl(1.95, 1.95, .2, 0xf7f1dc, .85, 17.4, 2.72, 20, Math.PI / 2); k.torus(1.95, .16, 0x5d4330, .85, 17.4, 2.92, Math.PI * 2, 0, 0, 0, 20); for (let i = 0; i < 12; i++) k.box(.12, .34, .1, 0x3a3029, .85 + Math.sin(i * .5236) * 1.6, 17.23 + Math.cos(i * .5236) * 1.6, 2.95);
  k.bar([.85, 17.4, 3], [.2, 18.1, 3], .16, .08, 0x1d1b1a); k.bar([.85, 17.4, 3], [1.9, 18.2, 3], .1, .08, 0x1d1b1a);
  k.cone(4.5, 6.4, SH_TILE, .9, 20.1, 0, 4, 0, -.05); k.box(1.5, 1.7, .3, SH_DARK, 1.9, 21.2, 1.6, 0, -.9); k.cyl(.05, .05, 2, SH_WOOD, 1.2, 26, 0, 4); k.slab([[0, 0], [1.3, .3], [0, .7]], 0, 0xf2c14e, 1.2, 27.2, 0);
  k.box(1.7, 3, .3, 0x5d4330, 0, 1.4, 2.8); k.torus(.85, .2, SH_STONE, 0, 4.4, 2.8, Math.PI, 0, 0, 0, 9); [[-1.5, 7], [1.6, 8.4], [-1.2, 11]].forEach(([x, y]) => k.box(.8, 1.5, .2, SH_DARK, x + y * .035, y, 2.8));
  [[0, 0, 5], [.25, 1.1, 2], [-.3, 2, 2.5]].forEach(([x, y, h]) => k.bar([2.1 + x, 4 + y * 2, 2.84], [1.6 + x * 2, 4 + y * 2 + h * .5, 2.84], .12, .06, SH_DARK)); // its cracks
  [[4.6, 2, 1], [-4.9, 1, .8], [4.2, -3, .9], [-3.8, 3.6, .6]].forEach(([x, z, r], i) => k.box(r, r * .7, r * 1.1, 0xcbb088, x, .7, z, i, .2));
} });
// a dry fountain broken in its square
addPlant('brokenfountain', { room: 3.4, size: [1, 1], far: 700, sink: .25, build: k => {
  k.lathe([[3.4, 0], [3.4, .8], [3, .85], [2.9, .3], [0, .3]], SH_STONE, 0, 0, 0, 16); k.cyl(.55, .4, 1.9, 0xb9ad9b, 0, .3, 0, 10); k.lathe([[.3, 2.1], [1.5, 2.6], [1.6, 2.75], [.2, 2.45]], 0xb9ad9b, 0, 0, 0, 12);
  k.cyl(.22, .16, 1, 0xb9ad9b, .9, .35, 1.3, 8, 1.1, .7); k.ball(.35, 0xb9ad9b, 1.9, .55, 1.9); k.box(1.4, .5, .6, SH_STONE, 3.5, 0, 1.2, .6, .3); k.box(.7, .4, .6, SH_STONE, -3.7, 0, -1, 1.4, .2); k.disc(1.2, 0x5f7f5a, -1, .36, .8, 9);
} });
// a rock worn through by the waves, its foot in the sea
addPlant('seaarch', { lives: 'sea', room: 12, size: [1, 1], far: 3000, build: k => {
  k.skin(Array.from({ length: 13 }, (_, i) => { const a = Math.PI * (i / 12 * 1.3 - .15), R = 11, r = 3.6 + Math.abs(Math.cos(a)) * 2.2; return Array.from({ length: 9 }, (_, j) => { const b = j * Math.PI * 2 / 9, q = r * (1 + .14 * Math.sin(i * 1.9 + j * 2.3)); return [Math.cos(a) * (R + Math.cos(b) * q), Math.sin(a) * (R * 1.35 + Math.cos(b) * q) - (i < 2 || i > 10 ? 9 : 0), Math.sin(b) * q * 1.15, (i * 2 + j * 3) % 5 / 4]; }); }), [0x7d6e60, 0x9a8874, 0x8d7b6a], true);
  [[-3, 18.2, 2.6], [3.4, 18, 2.2], [.3, 18.7, 3]].forEach(([x, y, r]) => k.ball(r, 0x7f9a4a, x, y, 0, 1.3, .3, 1, 7)); [-13, 13].forEach(x => { k.disc(8, 0xf2fbff, x, .07, 0, 14, 0, 0, 1, 1.05); });
} });
// a cave by the road with a lantern in it, a flag over it and what pirates hid there
addPlant('piratecave', { face: true, room: 4.6, size: [1, 1], far: 600, sink: 1, build: k => {
  k.skin(Array.from({ length: 11 }, (_, i) => { const a = Math.PI * i / 10; return Array.from({ length: 8 }, (_, j) => { const b = j * Math.PI / 4, q = 1.9 * (1 + .2 * Math.sin(i * 2.3 + j * 1.9)); return [Math.cos(a) * (4.2 + Math.cos(b) * q), Math.sin(a) * (4.6 + Math.cos(b) * q), Math.sin(b) * q * 1.5 - 1, (i * 2 + j * 3) % 5 / 4]; }); }), [0x6f6458, 0x8d7b6a, 0x7d6e60], true);
  k.ball(5, 0x6f6458, 0, .5, -4.6, 1.15, 1.25, .8, 9); k.slab(Array.from({ length: 9 }, (_, i) => [Math.cos(Math.PI * i / 8) * 3.4, Math.sin(Math.PI * i / 8) * 3.9]), 0, 0x17120f, 0, .6, -1.3);
  k.box(1.7, .8, 1, 0x7a4b2a, .2, 1, .2, .25); k.box(1.72, .12, 1.02, 0xd9a93a, .2, 1.2, .2, .25); k.box(1.7, .5, 1, 0x6d4226, .05, 1.75, -.4, .25, -1); k.glow(() => { k.ball(.72, 0xffcf3a, .2, 1.72, .25, 1, .42, .62, 8); k.ball(.24, 0xffc46a, -1.9, 3.1, .6); }); k.bar([-1.9, 3.3, .6], [-1.9, 4.4, .2], .05, .05, 0x3a3029);
  [[-1.1, .9], [1.7, .9], [1.2, 1.5], [-.6, 1.6]].forEach(([x, z]) => k.cyl(.17, .17, .06, 0xf5cf3a, x, 1.02, z, 8)); k.cyl(.6, .55, 1.2, 0x8a5a34, -2.1, 1, -.3, 9); k.torus(.6, .05, 0x3a3f44, -2.1, 1.35, -.3, Math.PI * 2, Math.PI / 2, 0, 0, 10);
  k.cyl(.07, .05, 4, SH_WOOD, 2.6, 5.4, 0, 5); k.box(1.9, 1.2, .04, 0x1d1b1a, 3.6, 8, 0); k.ball(.26, 0xf4f0e0, 3.6, 8.72, .04, 1, 1, .3, 7); [-.7, .7].forEach(a => k.box(.08, 1, .07, 0xf4f0e0, 3.6 - Math.sin(a) * .5, 8.05, 0, 0, 0, a)); [-.09, .09].forEach(x => k.ball(.06, 0x1d1b1a, 3.6 + x, 8.74, .11));
} });
// a spring that falls down a rock of its own into a pool: its water runs (js/fairy.js fairyPose "fall")
addAnimal('waterfall', { move: 'rest', room: 5, colours: [0x8d7b6a], size: [1, 1], far: 900, build: k => {
  [[-3.6, -1.6, 2.6, 11.5], [3.7, -1.5, 2.5, 12.4], [-5.6, -.6, 1.8, 6.5], [5.8, -.4, 1.9, 7.4], [0, -3.4, 3.4, 11.9]].forEach(([x, z, r, h], i) => k.lathe([[r * 1.15, -3], [r, h * .4], [r * .92, h * .75], [r * .5, h * .96], [0, h]], i % 2 ? 0x7d6e60 : null, x, 0, z, 7));
  k.lathe([[4.4, -1], [4.3, .75], [3.7, .85], [3.5, .4]], 0x8d8378, 0, 0, 2.6, 13); k.disc(3.9, 0x6fc4e0, 0, .5, 2.6, 16); [[-4, 11.4], [4.2, 12.2], [0, 11.8]].forEach(([x, y]) => k.ball(1.5, 0x6f9a4a, x, y, -1.6, 1.2, .45, 1, 7));
  k.skin([[10.9, -2.2], [10.9, -.4], [10, .25], [6, .6], [.4, .9]].map(([y, z], i) => [-1.5, -.7, 0, .7, 1.5, 0].map((x, j) => [x * (1 + i * .06), y, z - (j === 5 ? .5 : Math.abs(x) * .18), j % 2])), [0x9fdcf2, 0xd8f3fc]);
  for (let p = 0; p < 2; p++) { k.part('fall' + p); for (let i = 0; i < 12; i++) k.ball(.2, 0xffffff, ((i * 7 + p * 3) % 11 / 10 - .5) * 2.7, .9 + (i + p * .5) * .78, .95 - Math.max(0, i - 8) * .12, .55, 2.1, .4, 5); } k.part('');
  for (let p = 0; p < 2; p++) { k.part('foam' + p, 0, .5, 1.6); for (let i = 0; i < 7; i++) k.ball(.42, 0xffffff, Math.sin(i * .9 + p) * 1.7, .55, 1.3 + Math.cos(i * 2.1 + p) * .8, 1.2, .55, 1, 6); } k.part('');
} });

// ---- who lives on the shore ----
// a seal lying at (x, y, z) turned `turn`, its head raised, the head a part of its own
function shSeal(k, x, y, z, turn, c, head) {
  const q = 1.6, at = (a, h, d) => [x + (Math.cos(turn) * a + Math.sin(turn) * d) * q, y + h * q, z + (Math.cos(turn) * d - Math.sin(turn) * a) * q], ball = (r, colour, p, ...as) => k.ball(r * q, colour, ...at(...p), ...as);
  k.skin([[-1.35, .14, .05, 0], [-1, .2, .17, 0], [-.4, .33, .34, 0], [.15, .4, .42, .1], [.55, .55, .36, .5], [.75, .85, .24, .9], [.82, 1, .2, 1.1]].map(([d, h, r, lean]) =>
    Array.from({ length: 8 }, (_, i) => { const a = i * Math.PI / 4; return [...at(Math.sin(a) * r, h + Math.cos(a) * r * Math.cos(lean), d - Math.cos(a) * r * Math.sin(lean)), Math.cos(a) < -.5 ? 1 : 0]; })), [c, 0xb9bec4]);
  [-1, 1].forEach(s => { k.leaf(.28 * q, .6 * q, c, ...at(s * .3, .12, .3), -.1, turn + s * 1.9); k.leaf(.22 * q, .45 * q, c, ...at(s * .05, .14, -1.3), 0, turn + Math.PI - s * .4); });
  k.part(head, ...at(0, 1, .8)); ball(.25, c, [0, 1.12, .88], 1, .95, 1.15, 8); ball(.13, 0xb9bec4, [0, 1.06, 1.1], 1.1, .8, 1, 6); ball(.04, AN_DARK, [0, 1.12, 1.22]); [-1, 1].forEach(s => ball(.04, AN_DARK, [s * .13, 1.2, 1.06])); k.part('');
}
const SH_GULL = 0xf7f7f4;
// no speed of its own told: in the air it goes at a flier's, on its feet at a walker's
addAnimal('gull', { flock: true, colours: [SH_GULL], size: [1.6, 2.3], far: 320, flap: 5, fly: [6, 13], loop: [14, 42], build: k => {
  k.ball(.15, null, 0, .14, 0, 1, .9, 1.9); k.ball(.1, null, 0, .25, .27); k.cone(.03, .13, 0xffa31f, 0, .23, .34, 5, Math.PI / 2); [-1, 1].forEach(s => k.ball(.018, AN_DARK, s * .07, .28, .31)); k.blade(.16, .28, 0xdfe5ea, 0, -.22, 0, Math.PI, Math.PI / 2 - .05, .14);
  [['wingL', 1], ['wingR', -1]].forEach(([n, s]) => { k.part(n, s * .08, .2, 0); k.leaf(.24, .62, 0xaab6c2, s * .08, .2, 0, .06, s * Math.PI / 2); k.leaf(.12, .2, 0x2f3438, s * .58, .22, 0, .1, s * Math.PI / 2); });
} });
addAnimal('turtle', { colours: [0x4f9a5a, 0x6f8f3e, 0x3f8a7a], size: [1.3, 2], far: 150, speed: .22, step: 3, build: k => {
  k.lathe([[0, 0], [.5, 0], [.47, .1], [.33, .24], [.15, .3], [0, .31]], null, 0, .12, 0, 9, 1, 1, 1.2); k.ball(.4, 0xe8d9a0, 0, .13, 0, 1.15, .2, 1.4, 8);
  for (let i = 0; i < 6; i++) k.disc(.12, 0x8a6a3a, Math.sin(i * 1.05) * .26, .34, Math.cos(i * 1.05) * .31, 6, Math.cos(i * 1.05) * .5, -Math.sin(i * 1.05) * .5);
  k.part('head', 0, .2, .55); k.ball(.15, 0x9fc07a, 0, .24, .7, 1, .9, 1.2); [-1, 1].forEach(s => k.ball(.025, AN_DARK, s * .09, .3, .79)); k.part('');
  [[.5, .4, 1], [-.5, .4, -1], [.42, -.42, 1], [-.42, -.42, -1]].forEach(([x, z, s], i) => { k.part('leg' + i, x * .8, .14, z); k.ball(.2, 0x9fc07a, x * 1.15, .09, z * 1.05, 1.5, .3, .8, 6); }); k.part('');
} });
addAnimal('hermitcrab', { colours: [0xff8a5a, 0xe86a3c], size: [1.3, 2], far: 110, speed: .5, step: 11, build: k => {
  [[.24, 0], [.19, -.17], [.13, -.31], [.07, -.42]].forEach(([r, z], i) => k.ball(r, [0xf2d6b0, 0xd9a07a][i % 2], 0, .3 + i * .05, z, 1, 1, .8)); k.ball(.15, null, 0, .15, .2, 1.2, .7, 1);
  [-1, 1].forEach(s => { k.cyl(.015, .015, .17, null, s * .06, .22, .26, 4); k.ball(.035, AN_DARK, s * .06, .4, .26); k.ball(.09, null, s * .24, .12, .36, 1, .7, 1.3); });
  [['leg0', 1], ['leg1', -1]].forEach(([n, s]) => { k.part(n, s * .12, .14, .15); [-.06, .08].forEach(z => k.cyl(.02, .015, .24, null, s * .3, .01, .2 + z, 3, 0, s * 1)); });
} });
addAnimal('pelican', { colours: [0xfbf4ea], size: [1.3, 1.7], far: 240, step: 4, speed: .5, build: k => {
  k.ball(.3, null, 0, .75, 0, 1, 1, 1.5); k.blade(.3, .35, 0x8f979d, 0, -.35, 0, Math.PI, Math.PI / 2 - .2, .8);
  k.part('head', 0, 1, .3); k.cyl(.1, .08, .55, null, 0, .95, .32, 6, .15); k.ball(.15, null, 0, 1.55, .45); k.cone(.09, .6, 0xffa62b, 0, 1.52, .55, 5, 1.75); k.ball(.13, 0xffc46a, 0, 1.38, .82, .7, .6, 1.7); [-1, 1].forEach(s => k.ball(.025, AN_DARK, s * .11, 1.62, .55));
  k.part(''); [['leg0', .13], ['leg1', -.13]].forEach(([n, x]) => { k.part(n, x, .5, 0); k.cyl(.03, .03, .5, 0xff8a3c, x, 0, 0, 4); k.box(.16, .03, .22, 0xff8a3c, x, 0, .06); });
} });
// a kite at the end of its line, which is held by a stone on the sand
addAnimal('kite', { colours: SH_BRIGHT, size: [1, 1.5], far: 560, build: k => {
  k.ball(.25, 0x9a9188, 0, .08, 0, 1, .6, 1, 5); k.bar([0, .1, 0], [0, 15, 8], .025, .025, 0xf4f4ee);
  k.slab([[0, 1.5], [.95, .3], [0, -1.4], [-.95, .3]], 0, null, 0, 15.6, 8, Math.PI, -.5); k.slab([[0, 1.5], [.95, .3], [0, .3]], 0, 0xffffff, 0, 15.62, 8.03, Math.PI, -.5); k.slab([[0, .3], [0, -1.4], [-.95, .3]], 0, 0xffffff, 0, 15.62, 8.03, Math.PI, -.5);
  for (let i = 0; i < 6; i++) { k.part(i < 3 ? 'tail0' : 'tail1', 0, i < 3 ? 14.4 : 12.6, i < 3 ? 8.6 : 9); k.slab([[-.28, .16], [.28, -.16], [.28, .16], [-.28, -.16]], 0, i % 2 ? 0xffffff : 0xffc928, Math.sin(i) * .25, 14.1 - i * .6, 8.7 + i * .15); } k.part('');
} });
addAnimal('puffin', { flock: true, colours: [0x23262b], size: [1.6, 2.3], far: 170, flap: 12, build: k => {
  k.ball(.19, null, 0, .32, 0, 1, 1.35, .95); k.ball(.165, 0xffffff, 0, .29, .06, .95, 1.3, .9); [-1, 1].forEach(s => { k.box(.08, .03, .14, 0xff7a1f, s * .07, 0, .05); k.cyl(.025, .025, .12, 0xff7a1f, s * .07, 0, .02, 4); });
  k.part('head', 0, .55, .02); k.ball(.145, null, 0, .64, .03); k.ball(.125, 0xfafafa, 0, .63, .07, .98, .8, .8); k.cone(.07, .17, 0xff6a2a, 0, .61, .15, 6, Math.PI / 2); k.cone(.073, .06, 0x4a6a9a, 0, .61, .14, 6, Math.PI / 2); [-1, 1].forEach(s => k.ball(.02, AN_DARK, s * .09, .67, .14)); k.part('');
  [['wingL', 1], ['wingR', -1]].forEach(([n, s]) => { k.part(n, s * .17, .42, 0); k.leaf(.12, .3, null, s * .17, .42, 0, -1.4, s * Math.PI * .9); });
} });
// one in the air: it lies along its way, its feet behind it, its short wings beating fast
addAnimal('flyingpuffin', { flock: true, colours: [0x23262b], size: [1.6, 2.3], far: 260, flap: 14, fly: [6, 13], loop: [14, 42], build: k => {
  k.ball(.18, null, 0, .2, 0, 1, .95, 1.6); k.ball(.165, 0xffffff, 0, .165, .03, .95, .9, 1.5); [-1, 1].forEach(s => k.box(.07, .03, .15, 0xff7a1f, s * .06, .15, -.33));
  k.ball(.14, null, 0, .27, .29); k.ball(.12, 0xfafafa, 0, .26, .33, 1.02, .8, .8); k.cone(.068, .17, 0xff6a2a, 0, .24, .42, 6, Math.PI / 2); k.cone(.071, .06, 0x4a6a9a, 0, .24, .41, 6, Math.PI / 2); [-1, 1].forEach(s => k.ball(.02, AN_DARK, s * .09, .3, .41));
  [['wingL', 1], ['wingR', -1]].forEach(([n, s]) => { k.part(n, s * .1, .26, 0); k.leaf(.13, .46, null, s * .1, .26, 0, .05, s * Math.PI / 2); });
} });
addAnimal('goat', { flock: true, colours: [0xf0ebe0, 0xb9a890, 0x8a7360], size: [1, 1.35], far: 200, speed: .9, step: 5, build: k => {
  k.ball(.36, null, 0, .95, 0, 1, .95, 1.55); k.cyl(.16, .12, .5, null, 0, 1.05, .4, 6, .5);
  k.part('head', 0, 1.45, .6); k.ball(.15, null, 0, 1.5, .75, 1, .95, 1.6); k.cone(.06, .22, 0xf7f3ea, 0, 1.36, .8, 5, Math.PI); [-1, 1].forEach(s => { k.torus(.24, .04, 0x6d5a44, s * .08, 1.46, .5, Math.PI * .8, 0, Math.PI / 2, 0, 9); k.ball(.022, AN_DARK, s * .11, 1.56, .86); k.leaf(.07, .18, null, s * .1, 1.55, .62, .2, s * 1.4); });
  k.part('tail', 0, 1.1, -.5); k.cone(.06, .2, null, 0, 1.1, -.52, 5, -.7); k.part(''); anLegs(k, .18, .35, .72, .055, 0x5d4c3e);
} });
// a rock with two seals on it, one raising its head now and then
addAnimal('sealrock', { lives: 'sea', colours: [0x8d7b6a, 0x7d6e60], size: [.9, 1.5], far: 700, build: k => {
  k.ball(3, null, 0, -.8, 0, 1.2, .65, 1, 9); k.ball(1.5, null, 1.9, -.2, -1.2, 1, .8, 1, 7); k.disc(4.1, 0xf2fbff, 0, .05, 0, 16, 0, 0, 1.1, .95);
  shSeal(k, .5, 1.05, .5, .7, 0x6f7680, 'head'); shSeal(k, -1.3, .95, -.6, 3.6, 0x59606a, 'head2');
} });
addAnimal('buoy', { lives: 'sea', colours: [0xe53935, 0xffb300, 0x43a047], size: [1, 1.5], far: 700, build: k => {
  k.cyl(.95, .95, .65, null, 0, -.3, 0, 12); k.torus(.96, .09, 0xffffff, 0, .2, 0, Math.PI * 2, Math.PI / 2, 0, 0, 14); k.cyl(.5, .2, 1.5, null, 0, .35, 0, 8); k.cyl(.43, .33, .4, 0xffffff, 0, .75, 0, 8);
  k.cyl(.32, .32, .07, 0x3a3f44, 0, 1.85, 0, 8); k.glow(() => k.ball(.2, 0xfff3b0, 0, 2.06, 0)); k.cone(.3, .25, 0x3a3f44, 0, 2.25, 0, 8);
} });
addAnimal('sailship', { lives: 'sea', clear: 70, colours: [0xffffff], size: [.9, 1.5], far: 3500, speed: 2.4, loop: [70, 190], build: k => {
  shHull(k, 22, 6, 4, [0x6b3f24, 0x8d5a33, 0xc0392b, 0xe9c46a], 2.4); k.box(4.6, 1.8, 4, 0x8d5a33, 0, 3, -8.3); k.box(4.8, .2, 4.3, 0xe9c46a, 0, 4.8, -8.3); [-1, 1].forEach(s => k.glow(() => k.box(.06, .6, .7, 0xffd98a, s * 2.33, 3.6, -8.3)));
  k.bar([0, 3.4, 9.5], [0, 5.6, 15], .22, .22, SH_WOOD);
  [[5, 15, 1], [-.6, 19, 1.2], [-6.5, 14, .9]].forEach(([z, h, w], i) => {
    k.cyl(.28, .14, h, SH_WOOD, 0, 2, z, 7);
    [[.33, 3.5], [.63, 2.9], [.87, 2]].forEach(([f, q], j) => { const y = 2 + h * f, s = q * w; k.bar([-s, y + 1.9, z + .2], [s, y + 1.9, z + .2], .14, .14, SH_WOOD); k.skin([0, 1, 2, 3].map(r => [-1, -.5, 0, .5, 1, .5, 0, -.5].map((x, n) => [x * s * (1 - r * .04), y + 1.85 - r * .95 * (1 - j * .18), z + .3 + Math.sin(r * 1.05) * (1.1 - x * x * .5) + (n > 4 ? -.02 : 0), (r + i + j) % 2])), [0xfffaf0, j === 1 ? 0xff5a5f : 0xf4e6cc]); });
    k.slab([[0, 0], [1.7, .35], [0, .8]], 0, SH_BRIGHT[i], 0, 2 + h, z, Math.PI / 2);
  });
  k.disc(1, 0xf2fbff, 0, .06, -1, 18, 0, 0, 4.2, 13);
} });
// out of the water in an arc and in again, its own round
addAnimal('dolphin', { lives: 'sea', colours: [0x5f7f9a, 0x6f8fa8], size: [1, 1.4], far: 620, speed: 5, loop: [16, 40], leap: [2.6, 1.5, 2.6], build: k => {
  k.ball(.42, null, 0, 0, 0, .8, .85, 2.7, 9); k.ball(.34, 0xe6edf2, 0, -.13, .15, .75, .6, 2.6, 8); k.cone(.12, .3, null, 0, -.05, 1.02, 6, Math.PI / 2); k.slab([[-.25, 0], [.3, 0], [-.2, .5]], .05, null, 0, .3, -.1, -Math.PI / 2);
  [-1, 1].forEach(s => { k.ball(.03, AN_DARK, s * .26, .06, .78); k.leaf(.22, .5, null, s * .28, -.12, .35, -.5, s * 1.9); }); k.part('tail', 0, 0, -1); k.leaf(.3, .55, null, .02, 0, -1.05, 0, 2.2); k.leaf(.3, .55, null, -.02, 0, -1.05, 0, -2.2);
} });
addAnimal('flyingfish', { lives: 'sea', colours: [0x3f9be0, 0x57c0d8], size: [1.2, 1.8], far: 300, flap: 16, speed: 6, loop: [10, 26], leap: [1.1, 1.5, 1.6], build: k => {
  k.ball(.14, null, 0, 0, 0, .8, .9, 2.6, 7); k.ball(.11, 0xf0f6fa, 0, -.04, .03, .75, .7, 2.4, 6); k.slab([[0, 0], [-.3, .22], [-.2, 0], [-.3, -.2]], .02, null, 0, 0, -.3, -Math.PI / 2); [['wingL', 1], ['wingR', -1]].forEach(([n, s]) => { k.part(n); k.leaf(.16, .5, 0xcfeaf7, s * .05, .03, .1, .15, s * 1.75); });
} });
const shWhale = k => {
  k.skin([[-7.2, .1, .1, .4], [-6, .55, .5, .25], [-3.6, 1.35, 1.25, .1], [-.5, 2, 1.85, 0], [2.6, 2.1, 1.95, -.05], [5, 1.75, 1.6, -.1], [6.6, 1, .95, -.2], [7.2, .2, .2, -.3]].map(([z, rx, ry, y]) => Array.from({ length: 12 }, (_, i) => { const a = i * Math.PI / 6; return [Math.sin(a) * rx, y + Math.cos(a) * ry, z, Math.cos(a) > -.35 ? 0 : 1]; })), [0x3f6f9a, 0xe9eff3]);
  [-1, 1].forEach(s => { k.ball(.16, AN_DARK, s * 1.62, -.1, 4.9); k.ball(.05, 0xffffff, s * 1.72, -.03, 5); k.part('fin' + s, s * 1.6, -.7, 2.4); k.leaf(1.1, 2.6, 0x35608a, s * 1.6, -.8, 2.4, -.35, s * 1.9); k.part(''); });
  k.part('tail', 0, .3, -6.4); k.leaf(1.5, 2.6, 0x35608a, .1, .35, -6.5, 0, 2.15); k.leaf(1.5, 2.6, 0x35608a, -.1, .35, -6.5, 0, -2.15); k.part('');
};
addAnimal('whale', { lives: 'sea', clear: 30, colours: [0x3f6f9a], size: [.9, 1.25], far: 1800, speed: 1.6, loop: [30, 80], build: k => {
  shWhale(k); k.part('spout', 0, 1.7, 3.9); k.cyl(.12, .3, 2.6, 0xeaf7ff, 0, 1.7, 3.9, 7); [[.7, 4.2, 0], [-.7, 4.2, .1], [0, 4.5, .6], [0, 4.5, -.6], [0, 4.7, 0]].forEach(([x, y, z]) => k.ball(.5, 0xffffff, x, y, 3.9 + z, 1, .8, 1, 6)); k.part('');
} });
addAnimal('raven', { colours: [0x26262c], size: [1.6, 2.2], far: 340, flap: 6, fly: [7, 20], loop: [15, 45], speed: 6, build: k => {
  k.ball(.15, null, 0, .2, 0, 1, .95, 1.8); k.part('head', 0, .3, .22); k.ball(.105, null, 0, .33, .27); k.cone(.04, .18, 0x4a4a50, 0, .31, .35, 5, Math.PI / 2); [-1, 1].forEach(s => k.ball(.018, 0xffe14a, s * .07, .37, .33)); k.part(''); k.blade(.2, .34, null, 0, -.2, 0, Math.PI, Math.PI / 2 - .05, .2); [-1, 1].forEach(s => k.cyl(.015, .015, .12, 0x4a4a50, s * .05, 0, 0, 3));
  [['wingL', 1], ['wingR', -1]].forEach(([n, s]) => { k.part(n, s * .08, .26, 0); k.leaf(.27, .56, null, s * .08, .26, 0, .05, s * Math.PI / 2); });
} });
addAnimal('lizard', { colours: [0x6f9a4a, 0xc98a3c, 0x4f9a8a], size: [1.5, 2.4], far: 120, speed: 1.8, step: 14, build: k => {
  k.ball(.11, null, 0, .15, 0, 1.1, .8, 2.3); for (let i = 0; i < 5; i++) k.cone(.03, .1, 0xf2c14e, 0, .22, .18 - i * .1, 4);
  k.part('head', 0, .17, .25); k.ball(.1, null, 0, .19, .34, 1, .75, 1.4); [-1, 1].forEach(s => { k.ball(.03, 0xffe14a, s * .07, .25, .38); k.ball(.014, AN_DARK, s * .085, .26, .4); }); k.part('tail', 0, .14, -.22); k.cyl(.07, .01, .7, null, 0, .14, -.22, 5, -1.5); k.part(''); anLegs(k, .11, .15, .11, .028, null);
} });
addAnimal('scarab', { colours: [0x1fa8a0, 0x2f7fd8, 0x8e5ad0], size: [1.2, 1.9], far: 100, speed: .5, step: 14, build: k => {
  k.lathe([[0, 0], [.27, 0], [.26, .1], [.17, .21], [0, .24]], null, 0, .06, -.03, 10, 1, 1, 1.35); k.box(.012, .2, .5, 0x15323a, 0, .1, -.1); k.ball(.16, null, 0, .15, .32, 1.1, .7, .7); k.part('head', 0, .13, .42); k.ball(.1, 0x15323a, 0, .14, .46); k.cone(.035, .22, 0xf2c14e, 0, .18, .5, 5, .5); k.part(''); anLegs(k, .2, .16, .1, .025, 0x15323a);
} });
addAnimal('tumbleweed', { colours: [0xa88a5a, 0x96784a], size: [.7, 1.3], far: 300, speed: 2.6, long: 3, build: k => {
  for (let i = 0; i < 7; i++) k.torus(.5 + (i % 3) * .05, .022, null, 0, 0, 0, Math.PI * 2, i * .9, i * 1.3, 0, 11); k.ball(.22, 0x86683c, 0, 0, 0, 1, 1, 1, 5);
} });
addAnimal('dustdevil', { colours: [0xd9b080], size: [.9, 1.8], far: 1100, build: k => {
  for (let i = 0; i < 15; i++) { const f = i / 14, r = .3 + f * f * 1.7; k.torus(r, .035 + f * .05, null, Math.sin(i * 1.3) * .2 * f, .2 + f * 6.2, Math.cos(i * 1.3) * .2 * f, Math.PI * (.55 + (i % 4) * .25), Math.PI / 2 + .12, 0, i * 2.1, 9); }
  for (let i = 0; i < 14; i++) { const f = i / 13, r = .4 + f * 1.9; k.ball(.07 + (i % 3) * .05, i % 2 ? null : 0xb98f60, Math.sin(i * 2.2) * r, .2 + f * 6, Math.cos(i * 2.2) * r, 1, 1, 1, 4); }
} });

// ---- how they move (js/fairy.js FAIRY_MOVES) ----
// a round trip's moment: t seconds into a period of them, its own start
const shIn = (t, ph, period) => ((t + ph) % period + period) % period;
Object.assign(FAIRY_MOVES, {
  // still, facing one way (seals on their rock)
  rest: a => ({ x: a.x, z: a.z, up: 0, head: a.dir, gait: 0 }),
  // at the end of its line in the wind (a kite)
  sway: (a, t) => ({ x: a.x, z: a.z, up: 0, head: a.dir + Math.sin(t * .35 + a.ph) * .45, bank: Math.sin(t * .8 + a.ph) * .13, pitch: Math.sin(t * .55 + a.ph) * .08, gait: 0 }),
  // afloat, rocked by the waves (a buoy)
  bob: (a, t) => ({ x: a.x, z: a.z, up: Math.sin(t * 1.1 + a.ph) * .16, head: a.dir, bank: Math.sin(t * .9 + a.ph) * .12, pitch: Math.cos(t * .7 + a.ph) * .1, gait: 0 }),
  // under sail, round and round
  sail: (a, t) => ({ ...FAIRY_MOVES.circle(a, t), up: Math.sin(t * .8 + a.ph) * .18, bank: -.05 + Math.sin(t * .6 + a.ph) * .05, pitch: Math.sin(t * .8 + a.ph + 1) * .03 }),
  // out of the water in an arc and in again, all along its round; def.leap: [metres high, seconds in the air, under water]
  leap: (a, t) => {
    const p = FAIRY_MOVES.circle(a, t), [high, air, under] = a.def.leap, u = shIn(t, a.ph * 3, air + under), f = u / air, g = (u - air) / under, deep = 4 * high * under / (air * Math.PI);
    const up = f < 1 ? 4 * high * f * (1 - f) : -deep * Math.sin(Math.PI * g), rise = f < 1 ? 4 * high * (1 - 2 * f) / air : -4 * high / air * Math.cos(Math.PI * g);
    return { ...p, up: (up - .25) * a.sc, pitch: -Math.atan2(rise, a.def.speed) };
  },
  // up to breathe, its back over the water, then down, its tail last (a whale)
  breach: (a, t) => {
    const u = shIn(t, a.ph, 42), k = clamp(Math.min(u / 5, (17 - u) / 4), -1, 1), e = k < 0 ? k : smooth(k);
    return { ...FAIRY_MOVES.circle(a, t), up: a.sc * (k < 0 ? -9 : -9 + 8.3 * e), pitch: u < 5 ? -.28 * (1 - e) : u > 12 ? .5 * (1 - e) : Math.sin(t * .9) * .03, spout: u > 6 && u < 9.5 ? Math.sin(Math.PI * (u - 6) / 3.5) : 0 };
  },
  // rolling before the wind, to and fro, in little jumps
  roll: (a, t) => {
    const p = fairyToAndFro(a, t, a.def.speed, 0), d = (p.x - a.x) * Math.sin(a.dir) + (p.z - a.z) * Math.cos(a.dir), r = .55 * a.sc;
    return { ...p, up: r + Math.abs(Math.sin(d * .9)) * .35 * a.sc, head: a.dir, pitch: d / r };
  },
  // a whirl of dust wandering about its place
  whirl: (a, t) => ({ x: a.x + Math.sin(t * .11 + a.ph) * a.r, z: a.z + Math.cos(t * .083 + a.ph * 2) * a.r, up: 0, head: -t * 3.5, bank: Math.sin(t * .7 + a.ph) * .07, gait: 1 })
});
