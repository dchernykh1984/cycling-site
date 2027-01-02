'use strict';
/* What grows, lies and swims under the Sea of Monsters, seen through its tunnel of glass (js/fairy.js addPlant, addAnimal;
   #814): kinds that "live" on its "bed", and in the "deep" over it. */
const UD_CORAL = [0xff7a8a, 0xff9a3c, 0xffd23f, 0xd06cf0, 0xff5a5f, 0x5fd0c0], UD_SOFT = [0xffb0c8, 0xffc98a, 0xe0b0ff, 0xa8e8d8], UD_WEED = [0x4f9a4a, 0x6aae3c, 0x8a9a3a, 0x3f8a5a], UD_CLAY = 0xb5673c, UD_MARBLE = 0xd9d4c4;

// ---- corals and weed ----
addPlant('coralbranch', { lives: 'bed', tall: 2, room: .9, size: [.8, 2.4], tint: UD_CORAL, far: 150, build: k => {
  for (let i = 0; i < 6; i++) {
    const a = i * 1.05, l = .4 + (i % 3) * .18, h = .8 + (i % 2) * .35, x = Math.sin(l) * Math.sin(a) * h, z = Math.sin(l) * Math.cos(a) * h, y = Math.cos(l) * h;
    k.bar([0, 0, 0], [x, y, z], .15, .15, null);
    [[.3, .5], [-.35, .42]].forEach(([d, u]) => { const p = [x + Math.cos(a) * d, y + u, z - Math.sin(a) * d]; k.bar([x, y - .05, z], p, .1, .1, null); k.ball(.085, 0xfff4ea, ...p, 1, 1, 1, 4); });
  }
} });
addPlant('coralfan', { lives: 'bed', tall: 2.2, room: .9, size: [.8, 2.1], tint: [0xd06cf0, 0xff5a8a, 0xff9a3c, 0xe8c33a], far: 150, lean: .3, build: k => {
  k.ball(1, null, 0, 1.25, 0, 1.05, 1, .045, 10); k.cyl(.09, .07, .5, null, 0, 0, 0, 5);
  for (let i = -3; i <= 3; i++) k.bar([0, .3, 0], [Math.sin(i * .36) * 1.02, 1.1 + Math.cos(i * .36) * 1.02, 0], .05, .13, 0xfff0e0);
} });
addPlant('coraltable', { lives: 'bed', tall: 1.6, room: 1.3, size: [.8, 2], tint: [0x5fd0c0, 0xc9a06a, 0xff9a8a, 0x9ab0f0], far: 160, build: k => {
  k.cyl(.3, .2, .9, 0xb09a80, 0, 0, 0, 7); k.lathe([[.15, .8], [1.25, 1.05], [1.32, 1.14], [1.1, 1.14], [0, 1.02]], null, 0, 0, 0, 12); k.lathe([[.1, .35], [.75, .52], [.78, .59], [0, .55]], null, .5, 0, .35, 10);
  for (let i = 0; i < 12; i++) k.ball(.06, 0xfff4ea, Math.sin(i * 2.4) * (.3 + (i % 4) * .25), 1.13, Math.cos(i * 2.4) * (.3 + (i % 4) * .25), 1, .8, 1, 4);
} });
addPlant('coralbrain', { lives: 'bed', tall: 1, room: .9, size: [.7, 2], tint: [0xe8b04a, 0x8fc45a, 0xff9ab0, 0xc9a0e8], far: 140, sink: .1, build: k => {
  k.ball(.75, null, 0, .25, 0, 1, .8, 1, 10); for (let i = 0; i < 5; i++) k.torus(.73, .035, 0xfff0d8, 0, .25, 0, Math.PI, 0, i * Math.PI / 5, 0, 12);
} });
addPlant('coraltube', { lives: 'bed', tall: 1.8, room: .7, size: [.8, 2], tint: [0xffc928, 0xff6f91, 0xb06cf0, 0x45b8e8], far: 150, build: k => {
  [[0, 0, 1.6, 0], [.34, .12, 1.15, -.16], [-.3, .2, 1.3, .14], [.1, -.33, .95, .05], [-.25, -.25, .7, .2]].forEach(([x, z, h, rz]) => { k.cyl(.13, .2, h, null, x, 0, z, 8, 0, rz); k.disc(.14, 0x33202a, x - Math.sin(rz) * h, Math.cos(rz) * h + .012, z, 8, 0, rz); });
} });
addPlant('anemone', { lives: 'bed', tall: .9, room: .6, size: [.9, 2], tint: UD_SOFT, far: 130, build: k => {
  k.cyl(.3, .36, .35, 0xc96a8a, 0, 0, 0, 9); for (let i = 0; i < 16; i++) { const a = i * 2.4, d = .06 + (i % 4) * .08; k.blade(.09, .62, null, Math.sin(a) * d, Math.cos(a) * d, .5 + (i % 4) * .25, a, 0, .3); }
  [[.28, .72, .1, .4], [-.2, .8, -.15, 2.5]].forEach(([x, y, z, r]) => { k.ball(.09, 0xff8a2a, x, y, z, .6, .9, 1.5, 6); k.torus(.075, .018, 0xffffff, x, y, z + .03, Math.PI * 2, 0, 0, 0, 8); k.slab([[0, 0], [-.1, .08], [-.1, -.08]], 0, 0xff8a2a, x, y, z - .1, -Math.PI / 2); }); // two clownfish at home in it
} });
addPlant('kelp', { lives: 'bed', tall: 9.5, room: .5, size: [.45, 1], tint: UD_WEED, far: 170, lean: .16, build: k => {
  for (let i = 0; i < 4; i++) { k.blade(.5, 8.6 - i * .9, null, Math.sin(i * 1.7) * .2, Math.cos(i * 1.7) * .2, .45 + i * .12, i * 1.7); k.blade(.34, 4.5, null, Math.sin(i * 1.7) * .25, Math.cos(i * 1.7) * .25, .9, i * 1.7 + .6); }
} });
addPlant('seagrass', { lives: 'bed', tall: 1, size: [.9, 1.8], tint: UD_WEED, far: 90, clump: 5, build: k => { for (let i = 0; i < 6; i++) k.blade(.07, .75 + (i % 3) * .2, null, Math.cos(i * 2.4) * .12, Math.sin(i * 2.4) * .12, .55, i * 1.1); } });
addPlant('glowweed', { lives: 'bed', tall: 1.9, room: .3, size: [.8, 1.7], far: 200, build: k => {
  for (let i = 0; i < 5; i++) { const a = i * 1.26, x = Math.sin(a) * .35, z = Math.cos(a) * .35, h = 1.1 + (i % 3) * .3; k.bar([0, 0, 0], [x, h, z], .045, .045, 0x2f6a6a); k.glow(() => k.ball(.11, [0x7cf0ff, 0xb0ff9a, 0xff9af0][i % 3], x, h, z, 1, 1.2, 1, 6)); }
} });
addPlant('seaurchin', { lives: 'bed', tall: .6, size: [.8, 1.6], tint: [0x3a2a4a, 0x6a2a5a, 0x2a3a5a], far: 90, build: k => { k.ball(.17, null, 0, .15, 0, 1, .85, 1, 6); for (let i = 0; i < 18; i++) { const a = i * 2.4, b = .15 + i * .078; k.cone(.018, .42, null, 0, .15, 0, 3, Math.cos(a) * b, -Math.sin(a) * b); } } });
addPlant('seastar', { ...shStar, lives: 'bed', far: 110 });
addPlant('bedrock', { lives: 'bed', tall: 2, room: 1.7, size: [.7, 2.6], tint: [0x6f7d78, 0x7d8478, 0x5f6f74], far: 220, sink: .5, build: k => {
  k.ball(1.25, null, 0, .45, 0, 1.2, .8, 1, 7); k.ball(.75, null, .95, .35, .4, 1, .85, 1, 6);
  [[-.5, 1.3, .3, .26], [.5, 1.2, -.2, .2], [1, .95, .5, .17], [-1, .8, -.2, .2], [.2, 1.1, .8, .16]].forEach(([x, y, z, r], i) => k.ball(r, UD_CORAL[i], x, y, z, 1.2, .8, 1.2, 5));
} });
addPlant('bedarch', { lives: 'bed', tall: 9, room: 5.5, size: [.7, 1.1], far: 260, sink: 1, build: k => {
  k.skin(Array.from({ length: 9 }, (_, i) => { const a = Math.PI * i / 8, R = 5.2, r = 1.5 + Math.abs(Math.cos(a)) * 1.1; return Array.from({ length: 7 }, (_, j) => { const b = j * Math.PI * 2 / 7, q = r * (1 + .18 * Math.sin(i * 2.1 + j * 1.7)); return [Math.cos(a) * (R + Math.cos(b) * q), Math.sin(a) * (R * 1.2 + Math.cos(b) * q), Math.sin(b) * q, (i + j) % 3 / 2]; }); }), [0x66757a, 0x7c8a80], true);
  UD_CORAL.forEach((c, i) => { const a = .5 + i * .42; k.ball(.55, c, Math.cos(a) * 6.6, Math.sin(a) * 7.6, (i % 3 - 1) * .8, 1.2, .8, 1.2, 6); });
} });
addPlant('giantclam', { lives: 'bed', tall: 1.3, room: 1.1, size: [.8, 1.7], tint: [0x8a5ad0, 0x2f9bc0, 0xe06a9a], far: 150, build: k => {
  const half = (tip, y) => { for (let i = -3; i <= 3; i++) k.ball(.3, 0xe2d6c0, Math.sin(i * .38) * .72, y, Math.cos(i * .38) * .6 - .25, .75, tip, 1.5, 6); };
  half(.55, .22); k.leaf(1.9, 1.35, null, 0, .44, -.45, .12); k.ball(.9, 0xe2d6c0, 0, .98, -.62, 1.05, 1, .3, 9); k.glow(() => k.ball(.17, 0xfff6ff, 0, .62, .1, 1, 1, 1, 8));
} });

// ---- what has sunk ----
addPlant('amphora', { lives: 'bed', tall: 1, room: .6, size: [.8, 1.5], tint: [UD_CLAY, 0xa35a34, 0xc98a5a], far: 130, lean: 2.2, clump: 3, build: k => { k.lathe([[0, 0], [.1, .05], [.32, .5], [.34, .75], [.13, 1.05], [.12, 1.25], [.19, 1.32]], null, 0, 0, 0, 9); [-1, 1].forEach(s => k.torus(.15, .03, null, s * .22, 1.02, 0, Math.PI * 1.3, 0, 0, s > 0 ? -1.2 : 1.6, 7)); } });
addPlant('sunkcolumn', { lives: 'bed', tall: 6.2, room: 1.7, size: [.7, 1.15], far: 230, sink: .3, lean: .16, build: k => {
  k.box(1.7, .4, 1.7, UD_MARBLE); for (let i = 0; i < 4; i++) k.cyl(.62 - i * .03, .59 - i * .03, 1.25, i % 2 ? 0xcfc9b6 : UD_MARBLE, 0, .4 + i * 1.25, 0, 10); k.cyl(.55, .85, .4, UD_MARBLE, 0, 5.4, 0, 10); k.box(1.7, .25, 1.7, UD_MARBLE, 0, 5.8, 0);
  k.cyl(.6, .6, 1.2, 0xcfc9b6, 1.7, .5, 1, 10, 0, 1.45); [[.5, 2.2, .4], [-.55, 3.9, .2], [.3, 5.9, -.4]].forEach(([x, y, z], i) => k.ball(.28, UD_CORAL[i + 1], x, y, z, 1, .7, 1, 5)); k.ball(.4, 0x5f9a5a, -.3, 1.4, .5, 1, 1.3, .5, 5);
} });
addPlant('anchor', { lives: 'bed', tall: 3.2, room: 1.6, size: [.8, 1.3], far: 200, lean: .9, build: k => {
  k.cyl(.13, .1, 3.4, 0x6a5a52, 0, 0, 0, 7); k.torus(1.15, .13, 0x6a5a52, 0, 1.15, 0, Math.PI, 0, 0, Math.PI, 12); [-1, 1].forEach(s => k.cone(.3, .6, 0x6a5a52, s * 1.15, 1.05, 0, 4)); k.bar([-.9, 2.8, 0], [.9, 2.8, 0], .16, .16, 0x8a6a48); k.torus(.25, .06, 0x6a5a52, 0, 3.6, 0);
} });
addPlant('sunkchest', { lives: 'bed', tall: 1.3, room: 1, size: [1, 1.5], far: 200, build: k => {
  k.box(1.5, .75, .95, 0x7a4b2a); [-.6, .6].forEach(x => k.box(.12, .77, .98, 0xd9a93a, x)); k.box(1.5, .5, .95, 0x6d4226, 0, .75, -.55, 0, -1.1);
  k.glow(() => { k.ball(.62, 0xffcf3a, 0, .62, .02, 1.1, .4, .65, 8); [[.3, .88, .15, 0xff4f8a], [-.3, .9, .05, 0x45e0ff], [0, .92, -.15, 0x8aff7a]].forEach(([x, y, z, c]) => k.ball(.1, c, x, y, z, 1, 1, 1, 5)); }); [[.95, .5], [-.9, .7], [.5, .9], [1.15, 0]].forEach(([x, z]) => k.cyl(.11, .11, .04, 0xf5cf3a, x, 0, z, 8));
} });
// hot springs of the deep by the rift: chimneys that glow and smoke
addPlant('deepvent', { lives: 'bed', tall: 9, room: 2, size: [.7, 1.3], far: 260, sink: .2, build: k => {
  [[0, 0, 3.2, .7], [1.1, .5, 2.1, .5], [-.9, .7, 1.6, .45]].forEach(([x, z, h, r], i) => { k.lathe([[r, 0], [r * .75, h * .5], [r * .8, h * .7], [r * .45, h]], 0x3a3434, x, 0, z, 7); k.glow(() => k.disc(r * .44, 0xff9a3a, x, h + .01, z, 7)); if (i < 2) for (let j = 0; j < 4; j++) k.ball(.3 + j * .17, 0x59606a, x + j * .16, h + .5 + j * (.75 + j * .1), z - j * .1, 1, .9, 1, 5); });
} });
// a galleon on her side, her ribs bare on one flank and a lantern still alight in her
addPlant('shipwreck', { lives: 'bed', tall: 12, room: 13, size: [.9, 1.3], far: 320, sink: .8, build: k => {
  const turn = .32, tip = (x, y, z) => [x * Math.cos(turn) - y * Math.sin(turn), x * Math.sin(turn) + y * Math.cos(turn) + 1.6, z], at = (g, ...p) => g(...tip(...p));
  k.skin(Array.from({ length: 9 }, (_, i) => { const u = i / 4 - 1, half = 3.6 * (u < 0 ? 1 - .35 * u ** 4 : Math.max(.05, 1 - u ** 2.4)), up = 1.4 * u * u; return [[-1, 4.6], [-1, 2.6], [-.66, .7], [0, -.4], [.66, .7], [.96, 2.2], [.72, 2.1], [0, 1.7]].map(([a, b], j) => [...tip(a * half, b + up * (b > 2 ? 1 : .3), u * 12), (i * 3 + j * 5) % 4 / 3]); }), [0x5d4634, 0x6f5540, 0x4f5a48]);
  for (let i = 0; i < 9; i++) k.bar(tip(3.3 - Math.abs(i - 3.5) * .14, 2, -8 + i * 2), tip(3.7 - Math.abs(i - 3.5) * .16, 5 + (i % 3) * .5, -8 + i * 2), .24, .24, 0x5d4634);
  k.bar(tip(0, 1.5, 2), tip(.4, 11.5, 2.4), .5, .5, 0x6a5038); k.bar(tip(-2.8, 7.8, 2.2), tip(3.2, 8.4, 2.2), .25, .25, 0x6a5038); k.bar(tip(0, 1.5, -5), tip(-.3, 6, -4.6), .5, .5, 0x6a5038); k.bar([3.5, .4, -9], [8, .9, -2], .42, .42, 0x6a5038);
  k.slab([[-2.6, 0], [2.9, .5], [2.2, -2.9], [.9, -2.2], [.1, -3.6], [-1.4, -2.3], [-2.2, -3]], 0, 0xb9b39a, ...tip(.2, 7.9, 2.45), 0, 0, turn); [[-3.3, 3.6, 4], [-3.4, 3.4, -4], [1, 1.9, 7]].forEach((p, i) => k.ball(.8, UD_CORAL[i + 1], ...tip(...p), .6, 1, 1.2, 6));
  [[-3.66, 2.6, -2], [-3.66, 2.6, 1], [-3.5, 2.6, 4]].forEach(p => k.ball(.42, 0x241c18, ...tip(...p), .4, 1, 1, 7)); k.glow(() => at((x, y, z) => k.ball(.42, 0xffc46a, x, y, z), 2.2, 3.2, -9.5));
} });
// a temple under the water: its front's columns, a gable broken over them, steps
addPlant('sunktemple', { lives: 'bed', tall: 11, room: 10, size: [.9, 1.2], far: 320, sink: .6, build: k => {
  [0, 1, 2].forEach(i => k.box(17 - i * 1.2, .5, 9 - i * 1.2, i % 2 ? 0xcfc9b6 : UD_MARBLE, 0, i * .5, 0));
  [-6.4, -3.8, -1.3, 1.3, 3.8, 6.4].forEach((x, i) => [-2.6, 2.6].forEach((z, j) => { const h = [6, 6, 6, 6, 3.1, 4.4][i] - (j ? 0 : (i % 3) * 1.4); k.cyl(.55, .46, h, i % 2 ? 0xcfc9b6 : UD_MARBLE, x, 1.5, z, 9); if (h === 6) k.box(1.3, .35, 1.3, UD_MARBLE, x, 7.5, z); }));
  k.box(9.4, .7, 1.4, UD_MARBLE, -2.6, 7.85, 2.6); k.slab([[-7.2, 0], [1.9, 0], [1.3, 1.4], [.2, 1.7], [-.4, 2.6], [-2.2, 2]], .9, 0xcfc9b6, 0, 8.55, 2.6); k.cyl(.5, .5, 3.4, UD_MARBLE, 5.5, .6, 5.8, 9, 0, 1.5); k.ball(1, 0xe3dfd2, 0, 2.9, -.6, .8, 1.3, .7, 9); k.ball(.55, 0xe3dfd2, 0, 4.5, -.5, .85, 1.1, .9, 9); k.cone(.5, .5, 0xe3c33a, 0, 4.95, -.5, 7);
  UD_CORAL.forEach((c, i) => k.ball(.5, c, -6 + i * 2.5, 1.5, (i % 2) * 2 + 2.2, 1.2, .8, 1, 5)); [-6.4, 1.3].forEach(x => k.ball(.7, 0x4f8a55, x, 4, 2.7, .8, 1.6, .8, 5));
} });

// ---- who swims there ----
// a shoal: n fish of l metres each in a ball of theirs, in four parts that sway apart (js/fairy.js fairyPose "swim"); fish(k, x, y, z, l)
// lays one, heading along +z
const udFish = (body, tail, stripe, tall = .75) => (k, x, y, z, l) => {
  k.ball(l * .36, body, x, y, z, .34, tall, 1.25, 6); k.slab([[0, 0], [-l * .3, l * .24], [-l * .2, 0], [-l * .3, -l * .24]], 0, tail, x, y, z - l * .38, -Math.PI / 2); if (stripe) k.ball(l * .365, stripe, x, y, z + l * .1, .345, tall, .28, 6); k.ball(l * .045, 0x14161a, x, y + l * .05, z + l * .36, 3.4, 1, 1, 4);
};
function udShoal(k, n, l, wide, fish) {
  for (let p = 0; p < 4; p++) {
    k.part('swim' + p, 0, 0, 0);
    for (let i = p; i < n; i += 4) { const a = i * 2.39996, d = Math.sqrt((i + .5) / n), y = ((i * 7) % n / n - .5) * 2; fish(k, Math.sin(a) * d * wide * .7, y * wide * .45 * Math.sqrt(1 - d * d * .6), Math.cos(a) * d * wide * 1.2, l * (.85 + (i % 5) * .07)); }
  }
  k.part('');
}
const UD_SHOAL = { lives: 'deep', colours: [null], size: [.8, 1.3], wide: 2.4, far: 130, loop: [6, 20] };
addAnimal('shoaltang', { ...UD_SHOAL, speed: 1.5, build: k => udShoal(k, 14, .6, 2.1, udFish(0xffd21f, 0xffe98a, null, 1)) });
addAnimal('shoalblue', { ...UD_SHOAL, speed: 1.8, build: k => udShoal(k, 18, .5, 2.3, udFish(0x2f7fe8, 0xffd21f, 0x15306a)) });
addAnimal('shoalclown', { ...UD_SHOAL, speed: 1.1, build: k => udShoal(k, 10, .6, 1.7, udFish(0xff7a1f, 0xff9a3c, 0xffffff)) });
addAnimal('shoalsilver', { ...UD_SHOAL, speed: 2.6, loop: [8, 26], wide: 3.2, build: k => udShoal(k, 30, .42, 3, udFish(0xc9dbe6, 0x9ab4c6, null, .5)) });
addAnimal('shoalred', { ...UD_SHOAL, speed: 1.3, build: k => udShoal(k, 12, .65, 2, udFish(0xe83a4a, 0xffb0a0, 0xfff0e0)) });
addAnimal('shoalviolet', { ...UD_SHOAL, speed: 1.6, build: k => udShoal(k, 16, .45, 2.1, udFish(0x9a5af0, 0xffc928)) });
addAnimal('reefturtle', { lives: 'deep', colours: [0x4f9a5a, 0x6f8f3e, 0x3f8a7a], size: [1.1, 1.9], wide: 1.1, far: 150, speed: 1, loop: [8, 22], flap: 1.5, build: k => {
  k.lathe([[0, 0], [.55, 0], [.5, .13], [.33, .27], [0, .33]], null, 0, 0, 0, 10, 1, 1, 1.25); k.ball(.5, 0xe8d9a0, 0, .01, 0, 1, .24, 1.2, 8); for (let i = 0; i < 6; i++) k.disc(.13, 0x8a6a3a, Math.sin(i * 1.05) * .28, .235, Math.cos(i * 1.05) * .35, 6, Math.cos(i * 1.05) * .5, -Math.sin(i * 1.05) * .5);
  k.part('head', 0, .08, .65); k.ball(.16, 0x9fc07a, 0, .1, .82, 1, .9, 1.3); [-1, 1].forEach(s => k.ball(.03, AN_DARK, s * .11, .15, .92)); k.part('');
  [['wingL', 1], ['wingR', -1]].forEach(([n, s]) => { k.part(n, s * .45, .05, .4); k.leaf(.38, .95, 0x9fc07a, s * .45, .05, .4, 0, s * 1.95); k.part(''); k.leaf(.26, .42, 0x9fc07a, s * .35, .03, -.6, -.1, s * 2.4); });
} });
addAnimal('manta', { lives: 'deep', colours: [0x2f4a6a, 0x3a3f55], size: [1, 2], wide: 2, far: 170, speed: 1.9, loop: [14, 34], flap: 1.1, build: k => {
  k.ball(.55, null, 0, 0, 0, 1, .3, 1.5, 9); k.ball(.5, 0xeef2f5, 0, -.05, .02, .95, .28, 1.45, 8); [-1, 1].forEach(s => { k.cone(.07, .4, null, s * .3, 0, .7, 5, Math.PI / 2); k.ball(.04, 0xffffff, s * .42, .05, .6); });
  [['wingL', 1], ['wingR', -1]].forEach(([n, s]) => { k.part(n, s * .3, 0, 0); k.slab([[0, .75], [s * 1.9, -.25], [s * 1.5, -.3], [0, -.7]], .03, null, s * .3, .02, 0, 0, Math.PI / 2); k.slab([[0, .7], [s * 1.8, -.22], [s * 1.4, -.27], [0, -.65]], .01, 0xe6ecf2, s * .3, -.02, 0, 0, Math.PI / 2); }); k.part('tail', 0, 0, -.75); k.cyl(.04, .01, 1.6, null, 0, 0, -.75, 4, -Math.PI / 2); k.part('');
} });
addAnimal('shark', { lives: 'deep', colours: [0x7c8fa0, 0x6a7f95], size: [.9, 1.4], wide: 2, far: 170, speed: 2.1, loop: [14, 32], build: k => {
  k.ball(.5, null, 0, 0, 0, .75, .85, 3.3, 10); k.ball(.42, 0xf0f3f5, 0, -.13, .1, .72, .7, 3.2, 9); k.slab([[-.45, 0], [.35, 0], [-.35, .7]], .06, null, 0, .36, -.1, -Math.PI / 2);
  [-1, 1].forEach(s => { k.ball(.055, AN_DARK, s * .29, .08, 1.1); k.ball(.02, 0xffffff, s * .33, .1, 1.13); k.leaf(.35, .85, null, s * .28, -.15, .45, -.35, s * 1.95); }); k.torus(.2, .022, 0x3a3034, 0, -.1, 1.3, Math.PI, .5, 0, Math.PI, 8); // it smiles
  k.part('tail', 0, 0, -1.4); k.slab([[0, .12], [-.75, .85], [-.5, 0], [-.65, -.5], [0, -.12]], .05, null, 0, 0, -1.45, -Math.PI / 2); k.part('');
} });
addAnimal('jellyfish', { lives: 'deep', colours: [0xff9af0, 0x8ae0ff, 0xffd08a, 0xb0a0ff], size: [.7, 1.7], wide: 1, far: 190, speed: .3, loop: [3, 8], build: k => {
  k.glow(() => { k.lathe([[.62, -.06], [.6, .14], [.44, .4], [.2, .52], [0, .55]], null, 0, 0, 0, 12); k.ball(.24, 0xffffff, 0, .12, 0, 1, .7, 1, 6); });
  k.part('tail', 0, 0, 0); k.glow(() => { for (let i = 0; i < 4; i++) { const a = i * Math.PI / 2; k.cone(.09, 1.25, null, Math.sin(a) * .3, 0, Math.cos(a) * .3, 5, Math.PI + Math.cos(a) * .15, -Math.sin(a) * .15); } }); k.part('');
  for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4; k.cyl(.012, .006, 1.7, 0xfff4ff, Math.sin(a) * .5, 0, Math.cos(a) * .5, 3, Math.PI + Math.cos(a) * .12, -Math.sin(a) * .12); }
} });
addAnimal('seahorse', { lives: 'deep', colours: [0xffb02e, 0xff7a8a, 0x8ad05a, 0xc08af0], size: [1.2, 2.1], wide: .9, far: 110, speed: .25, loop: [2, 5], build: k => {
  [[0, .55, 0, .2], [0, .32, .05, .23], [0, .08, .07, .22], [0, -.13, .03, .17], [0, -.3, -.04, .12], [0, -.44, -.06, .09], [0, -.55, 0, .07], [0, -.58, .09, .055], [0, -.52, .14, .045]].forEach(([x, y, z, r]) => k.ball(r, null, x, y, z, .75, 1, 1, 6));
  k.ball(.17, null, 0, .8, .07, .8, .9, 1, 7); k.cyl(.055, .04, .26, null, 0, .78, .16, 5, 1.75); [-1, 1].forEach(s => k.ball(.03, AN_DARK, s * .11, .84, .15)); for (let i = 0; i < 5; i++) k.cone(.04, .12, 0xfff0c0, 0, .93 - i * .17, -.06 - (i % 3) * .05, 4, -.9); k.part('tail', 0, .2, -.15); k.leaf(.3, .24, 0xfff0c0, 0, .2, -.13, .2, Math.PI); k.part('');
} });
addAnimal('octopus', { lives: 'bed', tall: 1.6, colours: [0xff6f61, 0xb06cf0, 0xff9a3c], size: [1.1, 1.8], far: 150, build: k => {
  k.ball(.5, null, 0, 1.05, -.1, 1, 1.15, 1, 9); k.ball(.36, null, 0, .55, 0, 1, .7, 1, 8); [-1, 1].forEach(s => { k.ball(.11, 0xffffff, s * .17, .95, .36); k.ball(.055, AN_DARK, s * .18, .95, .45); }); k.torus(.1, .02, 0x6a2a2a, 0, .78, .4, Math.PI, 0, 0, Math.PI, 7);
  // an arm out from under it, its tip curling up
  const arm = (a, l, up) => { const p = [0, 1, 2, 3, 4].map(j => { const d = .25 + j * l, b = a + Math.max(0, j - 2) * .28; return [Math.sin(b) * d, .36 + up * j - Math.sin(j * .8) * .2 + (j > 3 ? .14 : 0), Math.cos(b) * d]; }); p.slice(1).forEach((q, j) => { k.bar(p[j], q, .24 - j * .045, .2 - j * .04, null); k.ball(.115 - j * .02, null, ...q, 1, .9, 1, 5); }); };
  for (let i = 0; i < 7; i++) arm(.9 + i * .75, .26, 0); k.part('armR', -.3, .45, .2); arm(-1.35, .25, .03); k.part('');
} });
addAnimal('deepwhale', { lives: 'deep', colours: [0x3f6f9a], size: [.8, 1.05], wide: 3.6, far: 260, speed: 2.2, loop: [30, 60], build: k => shWhale(k) });
// a fish of the abyss with a lamp of its own
addAnimal('anglerfish', { lives: 'deep', colours: [0x4a3f5a, 0x3f4a55], size: [1.1, 1.9], wide: 1.1, far: 220, speed: .7, loop: [6, 15], build: k => {
  k.ball(.55, null, 0, 0, 0, .85, .95, 1.15, 9); k.ball(.42, 0x1d1620, 0, -.14, .36, .85, .55, .75, 8); for (let i = 0; i < 7; i++) { k.cone(.035, .2, 0xfff8e4, -.27 + i * .09, -.3, .63 - Math.abs(i - 3) * .03, 4); k.cone(.03, .15, 0xfff8e4, -.27 + i * .09, .1, .6 - Math.abs(i - 3) * .03, 4, Math.PI); }
  [-1, 1].forEach(s => { k.ball(.1, 0xf4f0d0, s * .27, .24, .42); k.ball(.045, AN_DARK, s * .29, .25, .5); k.leaf(.28, .4, null, s * .4, -.1, -.05, .1, s * 2); }); k.bar([0, .48, .25], [0, 1, .6], .04, .04, null); k.bar([0, 1, .6], [0, .95, .95], .035, .035, null); k.glow(() => k.ball(.13, 0xa8fff0, 0, .9, 1, 1, 1, 1, 7)); k.part('tail', 0, 0, -.55); k.slab([[0, .1], [-.45, .35], [-.35, 0], [-.45, -.35], [0, -.1]], .03, null, 0, 0, -.55, -Math.PI / 2); k.part('');
} });
Object.assign(FAIRY_MOVES, {
  // round and round in the deep, rising and falling a little (js/fairy.js fairyAfloat sets how high)
  cruise: (a, t) => ({ ...FAIRY_MOVES.fly(a, t), bank: -.08 }),
  // hanging in the water, borne up and sinking, turning slowly (jellyfish, sea horses)
  drift: (a, t) => { const p = FAIRY_MOVES.fly(a, t); return { ...p, up: a.h + Math.sin(t * .5 + a.ph) * .7, head: t * .12 + a.ph, bank: Math.sin(t * .6 + a.ph) * .08 }; }
});
