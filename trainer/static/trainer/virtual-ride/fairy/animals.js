'use strict';
/* Who lives on the kids' maps (js/fairy.js addAnimal): each animal a few shapes, its foot at 0, its front along +z, in
   metres at its usual size -- kept large enough to be seen from a saddle; a giant one (Thumbelina's hedgehog) is the
   same animal scaled up by its map. A colour of null is the animal's own, one of its colours at random. Its moving
   parts turn about their pivots: wings (wingL, wingR), legs (leg0 to leg3, the odd ones in step with each other), a
   tail, a head, an arm (armR waves). */
const AN_DARK = 0x2a2a2a;
// four legs of length h under a body w wide and d long, pivoting at the hips
function anLegs(k, w, d, h, r, c) {
  [[w, d], [-w, d], [w, -d], [-w, -d]].forEach(([x, z], i) => { k.part('leg' + i, x, h, z); k.cyl(r, r * .85, h, c, x, 0, z, 5); });
  k.part('');
}
addAnimal('butterfly', { colours: [0xff9a1f, 0x3f8cff, 0xffd23f, 0xff6fd8, 0xa06bff, 0x2fd0c0], size: [2, 3], far: 160, flap: 14, build: k => {
  k.cyl(.018, .015, .26, AN_DARK, 0, 0, -.13, 5, Math.PI / 2);
  [['wingL', 1], ['wingR', -1]].forEach(([n, s]) => { k.part(n); k.leaf(.26, .3, null, s * .01, 0, .03, .05, s * (Math.PI / 2 - .35)); k.leaf(.18, .22, null, s * .01, 0, -.06, .05, s * (Math.PI / 2 + .7)); });
} });
addAnimal('bee', { colours: [0xffc928], size: [1.6, 2.2], far: 120, flap: 20, build: k => {
  k.ball(.09, null, 0, 0, 0, 1, 1, 1.5); [-.05, .05].forEach(z => k.torus(.088, .02, AN_DARK, 0, 0, z, Math.PI * 2)); k.ball(.06, AN_DARK, 0, .02, .14);
  [['wingL', 1], ['wingR', -1]].forEach(([n, s]) => { k.part(n); k.leaf(.12, .16, 0xdff3ff, s * .02, .08, 0, .2, s * Math.PI / 2); });
} });
addAnimal('bird', { colours: [0x5a6f9a, 0xd9573a, 0x8a6a4a, 0xf2c14e], size: [.9, 1.2], far: 400, flap: 11, fly: [8, 22], loop: [20, 55], speed: 7, build: k => {
  k.ball(.14, null, 0, 0, 0, 1, .9, 1.6); k.ball(.1, null, 0, .08, .2); k.cone(.03, .1, 0xffa31f, 0, .06, .29, 5, Math.PI / 2); k.cone(.07, .2, null, 0, 0, -.2, 4, -Math.PI / 2);
  [['wingL', 1], ['wingR', -1]].forEach(([n, s]) => { k.part(n); k.leaf(.18, .38, null, s * .05, .04, -.02, 0, s * Math.PI / 2); });
} });
addAnimal('swallow', { colours: [0x1f2f6a], size: [1.2, 1.6], far: 600, flap: 9, fly: [10, 28], loop: [25, 60], speed: 9, build: k => {
  k.ball(.13, null, 0, 0, 0, 1, .9, 1.9); k.ball(.1, 0xf4efe2, 0, -.04, .05, .9, .7, 1.5); k.ball(.08, 0xc0392b, 0, .03, .22);
  k.cone(.03, .2, null, .04, 0, -.24, 4, -Math.PI / 2 - .25); k.cone(.03, .2, null, -.04, 0, -.24, 4, -Math.PI / 2 + .25);
  [['wingL', 1], ['wingR', -1]].forEach(([n, s]) => { k.part(n); k.leaf(.14, .5, null, s * .05, .04, 0, 0, s * (Math.PI / 2 + .25)); });
} });
addAnimal('parrot', { colours: [0xe53935, 0x1e88e5, 0x43a047, 0xffb300], size: [1, 1.4], far: 450, flap: 9, fly: [6, 16], loop: [15, 40], speed: 6, build: k => {
  k.ball(.16, null, 0, 0, 0, 1, .9, 1.6); k.ball(.12, null, 0, .1, .22); k.cone(.05, .1, 0xf4e3c0, 0, .06, .32, 5, 2);
  k.blade(.12, .55, 0xffd23f, 0, -.18, -.2, Math.PI, Math.PI / 2 - .2);
  [['wingL', 1], ['wingR', -1]].forEach(([n, s]) => { k.part(n); k.leaf(.22, .42, null, s * .06, .05, 0, 0, s * Math.PI / 2); k.leaf(.14, .3, 0x1e5fd8, s * .3, .05, -.05, 0, s * Math.PI / 2); });
} });
addAnimal('eagle', { colours: [0x6b4a2a], size: [1.2, 1.6], far: 1500, flap: 3, fly: [40, 90], loop: [80, 200], speed: 9, build: k => {
  k.ball(.3, null, 0, 0, 0, 1, .9, 1.8); k.ball(.18, 0xd9b77a, 0, .12, .45); k.cone(.06, .16, 0xffc928, 0, .08, .62, 5, Math.PI / 2); k.blade(.4, .45, null, 0, -.5, 0, Math.PI, Math.PI / 2);
  [['wingL', 1], ['wingR', -1]].forEach(([n, s]) => { k.part(n); k.leaf(.6, 1.6, null, s * .15, .05, 0, 0, s * Math.PI / 2); });
} });
// a dragon: flies in loops, walks, or sleeps by its gold
addAnimal('dragon', { colours: [0x3fae4a, 0xd8382f, 0x7b4fd6, 0x2f7fd8, 0xe0a020], size: [1.4, 2.2], far: 2500, flap: 2.6, fly: [18, 45], loop: [45, 120], speed: 11, step: 3, build: k => {
  k.ball(1, null, 0, 2, 0, 1, .9, 1.8); k.ball(.85, 0xf2d27a, 0, 1.78, .15, .9, .7, 1.6);
  k.cyl(.45, .35, 1.8, null, 0, 2.4, 1.3, 7, .8);
  for (let i = 0; i < 6; i++) k.cone(.16, .45, 0xf2d27a, 0, 2.7 - Math.abs(i - 2) * .05, 1.2 - i * .55, 5);
  k.part('head', 0, 3.65, 2.6); k.ball(.55, null, 0, 3.85, 2.8, 1, .85, 1.3); k.ball(.4, null, 0, 3.62, 3.4, 1, .7, 1.2);
  [-1, 1].forEach(s => { k.cone(.1, .6, 0xf4efe2, s * .25, 4.15, 2.6, 5, -.7, s * .25); k.ball(.1, 0xffe14a, s * .3, 3.95, 3.15); k.ball(.05, AN_DARK, s * .12, 3.68, 3.85); });
  k.part('tail', 0, 1.9, -1.6); k.cyl(.36, .08, 3.2, null, 0, 1.9, -1.6, 6, -1.75); k.cone(.3, .6, 0xf2d27a, 0, 1.35, -4.75, 4, -1.75);
  [['wingL', 1], ['wingR', -1]].forEach(([n, s]) => { k.part(n, s * .6, 2.7, .4); k.leaf(2.6, 3.4, null, s * .6, 2.7, .4, 0, s * (Math.PI / 2 + .2)); k.cyl(.08, .05, 3.2, 0xf2d27a, s * .6, 2.7, .4, 4, 0, -s * 1.45); });
  k.part(''); anLegs(k, .6, .9, 1.4, .26, null);
} });
addAnimal('babydragon', { colours: [0x5bd15b, 0xff7a5a, 0xa86bff, 0x45c3ff], size: [.9, 1.2], far: 300, speed: 1, step: 6, build: k => {
  k.ball(.38, null, 0, .62, 0, 1, .95, 1.4); k.ball(.3, 0xf7e08a, 0, .55, .12, .9, .75, 1.2);
  k.part('head', 0, .85, .45); k.ball(.3, null, 0, 1.05, .55, 1, .95, 1.1); k.ball(.2, null, 0, .96, .82, 1, .8, 1);
  [-1, 1].forEach(s => { k.ball(.08, 0xffffff, s * .14, 1.15, .78); k.ball(.04, AN_DARK, s * .15, 1.16, .85); k.cone(.05, .2, 0xfff1c8, s * .12, 1.3, .5, 5); });
  k.part('tail', 0, .55, -.45); k.cyl(.14, .03, .9, null, 0, .55, -.45, 5, -1.9);
  [['wingL', 1], ['wingR', -1]].forEach(([n, s]) => { k.part(n, s * .25, .9, 0); k.leaf(.45, .5, null, s * .25, .9, 0, .5, s * Math.PI / 2); });
  k.part(''); anLegs(k, .2, .2, .35, .09, null);
} });
addAnimal('cat', { colours: [0xe8913a, 0x8a8a8a, 0x2f2f2f, 0xf2f2f2, 0xf0d9b5, 0xb5651d], size: [1.8, 2.4], far: 300, speed: 1.1, step: 9, build: k => {
  k.ball(.2, null, 0, .33, 0, 1, .9, 1.7);
  k.part('head', 0, .45, .3); k.ball(.16, null, 0, .52, .4);
  [-1, 1].forEach(s => { k.cone(.06, .13, null, s * .09, .62, .38, 4); k.ball(.03, 0x3fae4a, s * .065, .56, .53); k.ball(.012, AN_DARK, s * .065, .56, .555); });
  k.ball(.02, 0xff8fa0, 0, .51, .555);
  k.part('tail', 0, .38, -.3); k.cyl(.035, .025, .45, null, 0, .38, -.3, 5, -.9);
  k.part(''); anLegs(k, .1, .2, .23, .04, null);
} });
addAnimal('hedgehog', { colours: [0x7a5a3a, 0x8a6a48, 0x6b4c30], size: [1.3, 1.8], far: 200, speed: .4, step: 10, build: k => {
  k.ball(.2, 0xd9b98a, 0, .17, .05, 1, .8, 1.3);
  for (let i = 0; i < 30; i++) { const a = i * 2.39996, b = .25 + (i % 6) * .22, x = Math.sin(a) * Math.sin(b) * .2, y = Math.cos(b) * .2, z = Math.cos(a) * Math.sin(b) * .26 - .05; k.cone(.04, .16, null, x, .2 + y * .8, z, 4, Math.atan2(z, y) * .9, -Math.atan2(x, y) * .9); }
  k.ball(.22, null, 0, .22, -.04, 1, .85, 1.15);
  k.part('head', 0, .2, .25); k.cone(.09, .2, 0xd9b98a, 0, .16, .28, 6, Math.PI / 2); k.ball(.03, AN_DARK, 0, .16, .49);
  [-1, 1].forEach(s => k.ball(.022, AN_DARK, s * .06, .23, .34));
  k.part(''); anLegs(k, .1, .12, .08, .035, 0xd9b98a);
} });
addAnimal('bunny', { colours: [0xf4f4f4, 0x9a9a9a, 0xa87a4a], size: [1.3, 1.7], far: 220, speed: 2, hop: .35, build: k => {
  k.ball(.18, null, 0, .2, 0, 1, .95, 1.3); k.ball(.07, 0xffffff, 0, .25, -.24);
  k.part('head', 0, .3, .18); k.ball(.12, null, 0, .36, .22);
  [-1, 1].forEach(s => { k.ball(.04, null, s * .05, .55, .18, .8, 3, .6); k.ball(.018, AN_DARK, s * .06, .4, .32); });
  k.part('');
} });
addAnimal('mouse', { colours: [0x9a9a9a, 0xb09070], size: [1.3, 1.7], far: 160, speed: .9, step: 12, build: k => {
  k.ball(.12, null, 0, .12, 0, 1, .9, 1.6);
  k.part('head', 0, .14, .15); k.ball(.08, null, 0, .14, .2, 1, .9, 1.2); [-1, 1].forEach(s => { k.disc(.06, 0xffb3c6, s * .06, .22, .16, 10, Math.PI / 2); k.ball(.015, AN_DARK, s * .04, .16, .28); });
  k.part('tail', 0, .1, -.18); k.cyl(.012, .006, .35, 0xffb3c6, 0, .1, -.18, 4, -1.4);
  k.part(''); anLegs(k, .06, .08, .06, .02, 0xffb3c6);
} });
addAnimal('frog', { colours: [0x4caf50, 0x7cc94a], size: [1.3, 1.8], far: 150, speed: 1, hop: .3, build: k => {
  k.ball(.14, null, 0, .12, 0, 1.1, .7, 1.2); [-1, 1].forEach(s => { k.ball(.05, null, s * .07, .2, .1); k.ball(.025, AN_DARK, s * .075, .22, .14); k.ball(.07, null, s * .13, .05, -.08, 1, .6, 1.5); });
} });
addAnimal('duck', { colours: [0xffffff, 0xffe14a, 0x8a6a3a], size: [1.3, 1.7], far: 220, speed: .5, build: k => {
  k.ball(.2, null, 0, .12, 0, 1, .75, 1.4); k.cone(.1, .15, null, 0, .15, -.3, 4, -2.2);
  k.part('head', 0, .25, .2); k.ball(.11, null, 0, .32, .22); k.ball(.05, 0xff9a1f, 0, .3, .34, 1, .5, 1.4); [-1, 1].forEach(s => k.ball(.015, AN_DARK, s * .07, .35, .29));
  k.part('');
} });
addAnimal('ladybug', { colours: [0xe53935, 0xff7a1f], size: [1.5, 2], far: 220, speed: .3, step: 14, build: k => {
  k.lathe([[0, 0], [.3, 0], [.28, .12], [.18, .24], [0, .27]], null, 0, .05, 0, 12, 1, 1, 1.25);
  k.box(.01, .26, .62, AN_DARK, 0, .06, 0);
  [[.14, .1], [-.14, .1], [.16, -.12], [-.16, -.12], [.06, -.25], [-.06, -.25]].forEach(([x, z]) => k.ball(.05, AN_DARK, x, .25, z, 1, .5, 1));
  k.part('head', 0, .1, .33); k.ball(.12, AN_DARK, 0, .12, .36, 1, .8, .8); [-1, 1].forEach(s => k.ball(.03, 0xffffff, s * .06, .15, .45));
  k.part(''); anLegs(k, .2, .15, .06, .02, AN_DARK);
} });
addAnimal('snail', { colours: [0xc98a4a, 0xe0a85a, 0xb06cf0], size: [1.5, 2.2], far: 180, speed: .08, build: k => {
  k.ball(.12, 0xd9c7a0, 0, .06, .05, 1, .6, 2.6);
  [.24, .17, .11].forEach((r, i) => k.torus(r, .07 - i * .015, null, 0, .32 + i * .02, -.05 + i * .03, Math.PI * 2, 0, Math.PI / 2, 0, 12));
  [-1, 1].forEach(s => { k.cyl(.012, .01, .18, 0xd9c7a0, s * .04, .1, .32, 4, .3, s * .2); k.ball(.025, AN_DARK, s * .06, .27, .37); });
} });
addAnimal('giraffe', { colours: [0xe8b04a], size: [.9, 1.1], far: 1200, speed: 1.2, step: 3.5, build: k => {
  k.ball(.65, null, 0, 2.5, 0, 1, .85, 1.6);
  [[.35, 2.7, .5], [-.4, 2.6, -.3], [.3, 2.35, -.6], [-.3, 2.8, .4], [0, 3, -.1]].forEach(([x, y, z]) => k.ball(.18, 0x8a5a2a, x, y, z, 1, .6, 1));
  k.cyl(.3, .18, 2.6, null, 0, 2.7, .7, 7, .32); for (let i = 0; i < 5; i++) k.ball(.13, 0x8a5a2a, .15, 3.2 + i * .45, .95 + i * .15, .8, 1, .4);
  k.part('head', 0, 5.15, 1.5); k.ball(.28, null, 0, 5.25, 1.65, 1, .85, 1.5); [-1, 1].forEach(s => { k.cyl(.04, .04, .35, 0x8a5a2a, s * .1, 5.4, 1.5, 4); k.ball(.05, AN_DARK, s * .18, 5.35, 1.8); });
  k.part('tail', 0, 2.6, -.95); k.cyl(.04, .02, .9, null, 0, 2.6, -.95, 4, -2.6);
  k.part(''); anLegs(k, .35, .6, 2, .11, null);
} });
addAnimal('zebra', { colours: [0xf7f7f2], size: [.9, 1.1], far: 900, speed: 1.4, step: 4.5, build: k => {
  k.ball(.5, null, 0, 1.35, 0, 1, .95, 1.6); for (let i = 0; i < 6; i++) k.torus(.47, .045, AN_DARK, 0, 1.35, -.6 + i * .24, Math.PI * 2, 0, 0, 0, 14);
  k.cyl(.2, .14, .9, null, 0, 1.5, .55, 6, .7); k.box(.05, .3, .6, AN_DARK, 0, 1.75, .7, 0, .7);
  k.part('head', 0, 2.1, 1.1); k.ball(.18, null, 0, 2.05, 1.25, 1, .9, 1.9); k.ball(.12, AN_DARK, 0, 1.97, 1.55, 1, .9, 1.2); [-1, 1].forEach(s => k.cone(.06, .2, null, s * .1, 2.2, 1.12, 4));
  k.part('tail', 0, 1.5, -.75); k.cyl(.03, .02, .7, AN_DARK, 0, 1.5, -.75, 4, -2.7);
  k.part(''); anLegs(k, .25, .45, 1.05, .07, null);
} });
addAnimal('elephant', { colours: [0x9a9aa2], size: [.9, 1.1], far: 1200, speed: .9, step: 2.5, build: k => {
  k.ball(1.2, null, 0, 2.2, 0, 1, .9, 1.4);
  k.part('head', 0, 2.5, 1.4); k.ball(.75, null, 0, 2.6, 1.7); [-1, 1].forEach(s => { k.leaf(1, 1.1, 0xb0a0a8, s * .6, 2.7, 1.5, Math.PI / 2 - .2, s * (Math.PI / 2 + .3)); k.ball(.07, AN_DARK, s * .35, 2.85, 2.3); k.cone(.08, .7, 0xf4efe2, s * .3, 2.2, 2.2, 5, 1.3); });
  k.cyl(.25, .1, 1.8, null, 0, 2.4, 2.3, 6, 2.7);
  k.part('tail', 0, 2.3, -1.6); k.cyl(.05, .03, 1, null, 0, 2.3, -1.6, 4, -2.7);
  k.part(''); anLegs(k, .6, .8, 1.5, .28, null);
} });
addAnimal('camel', { colours: [0xd2a86a], size: [.9, 1.1], far: 1200, speed: 1, step: 3, build: k => {
  k.ball(.65, null, 0, 1.9, 0, 1, .8, 1.6); k.ball(.42, null, 0, 2.55, .45, 1, 1, 1.1); k.ball(.4, null, 0, 2.55, -.4, 1, 1, 1.1);
  k.cyl(.22, .16, 1.3, null, 0, 1.9, .9, 6, 1);
  k.part('head', 0, 2.55, 1.85); k.ball(.25, null, 0, 2.6, 2, 1, .85, 1.7); [-1, 1].forEach(s => k.ball(.05, AN_DARK, s * .16, 2.72, 2.15));
  k.part('tail', 0, 1.9, -1); k.cyl(.04, .02, .6, null, 0, 1.9, -1, 4, -2.6);
  k.part(''); anLegs(k, .3, .55, 1.5, .1, null);
} });
addAnimal('penguin', { colours: [0x1f2329], size: [1.1, 1.5], far: 250, speed: .45, step: 8, build: k => {
  k.ball(.3, null, 0, .55, 0, 1, 1.6, .95); k.ball(.24, 0xffffff, 0, .52, .08, .95, 1.5, .9); k.ball(.2, null, 0, 1.08, .03);
  k.cone(.06, .18, 0xffa31f, 0, 1.04, .2, 5, Math.PI / 2); [-1, 1].forEach(s => { k.ball(.03, 0xffffff, s * .08, 1.13, .16); k.box(.12, .03, .18, 0xffa31f, s * .1, 0, .08); });
  [['wingL', 1], ['wingR', -1]].forEach(([n, s]) => { k.part(n, s * .28, .8, 0); k.leaf(.14, .45, null, s * .28, .8, 0, -1.5, Math.PI); });
} });
addAnimal('polarbear', { colours: [0xf4f4ee], size: [.9, 1.1], far: 700, speed: 1, step: 3.5, build: k => {
  k.ball(.65, null, 0, 1.05, 0, 1, .85, 1.7);
  k.part('head', 0, 1.15, 1); k.ball(.33, null, 0, 1.15, 1.2, 1, .9, 1.2); k.ball(.08, AN_DARK, 0, 1.1, 1.55); [-1, 1].forEach(s => { k.ball(.1, null, s * .2, 1.42, 1.08); k.ball(.04, AN_DARK, s * .13, 1.28, 1.45); });
  k.part(''); anLegs(k, .35, .65, .7, .16, null);
} });
// Around the World's new lands' own (the maintainer, 2026-12-06): a panda in the bamboo grove, a brown bear in the taiga,
// a crab on the island's beach
addAnimal('panda', { colours: [0xf5f5f0], size: [.9, 1.15], far: 500, speed: .5, step: 3, build: k => {
  k.ball(.62, null, 0, .9, 0, 1, .9, 1.35); k.ball(.66, AN_DARK, 0, 1.0, .25, 1.02, .6, .55);
  k.part('head', 0, 1.15, .85); k.ball(.42, null, 0, 1.3, 1.05, 1.05, .95, 1);
  [-1, 1].forEach(s => { k.ball(.13, AN_DARK, s * .3, 1.68, .95); k.ball(.11, AN_DARK, s * .15, 1.36, 1.38, 1, 1.3, .6); k.ball(.04, 0xffffff, s * .14, 1.38, 1.45); });
  k.ball(.07, AN_DARK, 0, 1.2, 1.47);
  k.part(''); anLegs(k, .32, .55, .6, .17, AN_DARK);
} });
addAnimal('bear', { colours: [0x6d4c33, 0x5d3f2a, 0x7a5638], size: [.9, 1.15], far: 600, speed: 1, step: 3.5, build: k => {
  k.ball(.7, null, 0, 1.1, 0, 1, .85, 1.6);
  k.part('head', 0, 1.25, 1); k.ball(.36, null, 0, 1.3, 1.2, 1, .9, 1.1); k.ball(.16, 0xc49a6c, 0, 1.2, 1.5, 1, .8, 1); k.ball(.06, AN_DARK, 0, 1.25, 1.65);
  [-1, 1].forEach(s => { k.ball(.12, null, s * .25, 1.62, 1.1); k.ball(.045, AN_DARK, s * .14, 1.42, 1.5); });
  k.part(''); anLegs(k, .38, .7, .75, .18, null);
} });
addAnimal('crab', { colours: [0xe53935, 0xff7043], size: [1, 1.4], far: 200, speed: .8, step: 12, build: k => {
  k.ball(.3, null, 0, .22, 0, 1.3, .5, 1);
  [-1, 1].forEach(s => { k.cyl(.03, .03, .2, null, s * .12, .3, .2, 4); k.ball(.05, AN_DARK, s * .12, .52, .2); k.ball(.12, null, s * .45, .25, .35, 1, .7, 1.3); k.bar([s * .2, .22, .1], [s * .42, .25, .32], .05, .05); });
  k.part('leg0', .3, .2, 0); [-.2, 0, .2].forEach(z => k.cyl(.02, .025, .38, null, .56, .01, z, 3, 0, .95));
  k.part('leg1', -.3, .2, 0); [-.2, 0, .2].forEach(z => k.cyl(.02, .025, .38, null, -.56, .01, z, 3, 0, -.95));
} });
addAnimal('kangaroo', { colours: [0xb5713a, 0xa0623a], size: [.9, 1.2], far: 600, speed: 3, hop: .9, build: k => {
  k.ball(.4, null, 0, 1, 0, .9, 1.4, 1); k.ball(.3, 0xe2b98a, 0, .95, .15, .8, 1.2, .8);
  k.cyl(.2, .05, 1.4, null, 0, .7, -.25, 6, -2.2);
  k.part('head', 0, 1.6, .15); k.ball(.2, null, 0, 1.75, .25, 1, .9, 1.4); [-1, 1].forEach(s => { k.ball(.06, null, s * .1, 2.02, .15, .8, 2.2, .5); k.ball(.03, AN_DARK, s * .09, 1.82, .43); });
  k.part(''); [-1, 1].forEach(s => { k.ball(.15, null, s * .22, .45, 0, .8, 1.6, 1.1); k.box(.12, .08, .5, null, s * .22, 0, .15); k.cyl(.04, .03, .4, null, s * .15, 1.05, .35, 4, 1.5); });
} });
addAnimal('horse', { colours: [0x7a4a26, 0x3a2a20, 0xe8e2d6, 0xb08a5a], size: [.9, 1.1], far: 900, speed: 1.5, step: 4.5, build: k => {
  k.ball(.5, null, 0, 1.45, 0, 1, .95, 1.6); k.cyl(.22, .15, 1, null, 0, 1.6, .6, 6, .65); k.box(.06, .3, .75, 0x2a1e18, 0, 1.85, .75, 0, .65);
  k.part('head', 0, 2.25, 1.15); k.ball(.18, null, 0, 2.2, 1.3, 1, .9, 2); [-1, 1].forEach(s => { k.cone(.05, .18, null, s * .08, 2.35, 1.15, 4); k.ball(.03, AN_DARK, s * .13, 2.28, 1.42); });
  k.part('tail', 0, 1.6, -.8); k.cyl(.08, .04, .8, 0x2a1e18, 0, 1.6, -.8, 5, -2.5);
  k.part(''); anLegs(k, .25, .5, 1.1, .08, null);
} });
// a little elf, at home by its mushroom houses (Thumbelina's; the maintainer's daughter, 2026-12-06): a tunic of its
// colour, a round face with pointed ears, a pointed hat with a bobble
addAnimal('elf', { colours: [0x43a047, 0xe53935, 0x1e88e5, 0x8e24aa, 0xfb8c00], size: [.9, 1.1], far: 200, speed: .6, step: 8, build: k => {
  k.cone(.28, .72, null, 0, .26, 0, 8);
  k.ball(.2, 0xffd9b8, 0, 1.08, 0);
  [-1, 1].forEach(s => { k.ball(.03, AN_DARK, s * .07, 1.11, .18); k.cone(.05, .16, 0xffd9b8, s * .19, 1.08, 0, 4, 0, -s * 1.25); });
  k.ball(.04, 0xff8a80, 0, 1.03, .2);
  k.cone(.21, .6, null, 0, 1.2, -.02, 8, -.3); k.ball(.06, 0xffe14a, 0, 1.75, -.2);
  k.part('armL', .2, .8, 0); k.cyl(.05, .04, .38, 0xffd9b8, .27, .44, 0, 4);
  k.part('armR', -.2, .8, 0); k.cyl(.05, .04, .38, 0xffd9b8, -.27, .44, 0, 4);
  k.part('leg0', .1, .28, 0); k.cyl(.06, .06, .28, 0x5d4037, .1, 0, 0, 5);
  k.part('leg1', -.1, .28, 0); k.cyl(.06, .06, .28, 0x5d4037, -.1, 0, 0, 5);
} });
// a gummy bear lying in a donut on a lemonade pond as in a swim ring, its bottom sunk in the hole, its legs over the
// ring's front and its arms over its sides (the maintainer's daughter, 2026-12-06)
addAnimal('ringbear', { colours: [0xff3b6b, 0x45c3ff, 0x7be04a, 0xffb02e, 0xffe14a], size: [1, 1.3], far: 300, speed: .5, build: k => {
  k.torus(.85, .36, 0xd9a066, 0, .1, 0, Math.PI * 2, Math.PI / 2, 0, 0, 14); k.torus(.85, .3, 0xff7eb6, 0, .24, 0, Math.PI * 2, Math.PI / 2, 0, 0, 14);
  [0xff3b6b, 0x45c3ff, 0x7be04a, 0xffd23f, 0xffffff].forEach((c, i) => [0, 1].forEach(j => { const a = (i * 2 + j) * .63; k.box(.16, .05, .05, c, Math.sin(a) * .85, .55, Math.cos(a) * .85, a + j); }));
  k.ball(.34, null, 0, .25, -.1, 1, .9, 1.25);
  k.ball(.27, null, 0, .62, -.6); [-1, 1].forEach(s => { k.ball(.09, null, s * .19, .82, -.66); k.ball(.035, AN_DARK, s * .09, .72, -.38); });
  k.ball(.07, null, 0, .62, -.34);
  [-1, 1].forEach(s => { k.ball(.12, null, s * .2, .55, .75, .9, .9, 1.5); k.ball(.11, null, s * .78, .5, -.15, 1.5, .9, .9); });
} });
// a gummy bear, bright as its sweet; it waves to the rider
addAnimal('gummybear', { colours: [0xff3b6b, 0x45c3ff, 0x7be04a, 0xffb02e, 0xffe14a], size: [1, 1.5], far: 300, speed: .7, step: 6, build: k => {
  k.ball(.35, null, 0, .62, 0, 1, 1.15, .85); k.ball(.27, null, 0, 1.18, 0);
  [-1, 1].forEach(s => { k.ball(.09, null, s * .19, 1.4, -.02); k.ball(.035, AN_DARK, s * .09, 1.24, .24); });
  k.ball(.06, null, 0, 1.12, .26);
  k.part('armL', .32, .85, 0); k.ball(.11, null, .38, .72, 0, .9, 1.4, .9);
  k.part('armR', -.32, .85, 0); k.ball(.11, null, -.38, .72, 0, .9, 1.4, .9);
  k.part('leg0', .16, .3, 0); k.ball(.13, null, .16, .12, .05, 1, 1.2, 1);
  k.part('leg1', -.16, .3, 0); k.ball(.13, null, -.16, .12, .05, 1, 1.2, 1);
} });
