'use strict';
/* The two giants of the Sea of Monsters (ticket 814): a whale-like eater of the sea, its mouth never shut, two legs hung
   from arms like bells, a fish's tail; and an eater of the land, toothed and plated, pulling itself along on two clawed
   legs. Both are 30 m high in the body, stiff parts on ball joints, and each goes its rounds by the time alone: any
   moment asked for is the same on every page.
   Their shapes are written here once. The web skins them as they stand (js/fairy.js fairyKit's skin); the app's finer
   models are made of the same pieces, cut finer and grown together, by scripts/virtual_ride/build_monsters.py, which
   reads them from here. Metres: x to the left, y up from the belly's line, z forward from the joint behind the body. */

// ---- their shapes ----
// colours: the back's, the belly's, the mouth's. form: of a section of the trunk -- how high its widest place is, how
// square it is above it and below (1 an ellipse, less squarer), and how much of a roof its back makes.
// joints: [height, z] from a place in the mouth back to one in the tail, a stiff part between each two.
// trunk: each part's rows [z at the bottom, z at the top, half the width, bottom, top, colour where not by height] from
// its tail end forward, a throat's going on from its lip back inside.
// balls: [x, y, z, radius] of the joints. limbs: [x, y, z, radius] one after another, of the left side; the right has the same.
// hip: where the leg hangs, a ball. light: of the spots on its left flank, [z, height, radius], the right has the same -- or in the slits of its gills --, lit by nothing.
const MONSTERS = {
  sea: {
    colours: [0x2d5468, 0xb9cdc8, 0x8a3140], joint: 0x223f50, form: [.49, .9, .69, .3],
    joints: [[5.8, 40.2], [5.8, 0], [4.5, -17.9], [3.3, -33.3], [3.3, -69.7]],
    trunk: {
      body: [[3.1, 3.1, 0, 5.8, 5.8], [5.3, 1.5, 5, 1, 10.5], [6, 1.9, 6, .2, 11.5], [8.8, 4.4, 6.5, 0, 13.2], [13.2, 8.8, 7.3, 0, 15.9], [18.2, 13.5, 8.8, 0, 19.8],
        [23.8, 19.1, 10.2, 0, 24.1], [30.1, 25.4, 11.1, 0, 27.1], [36.4, 31.7, 11, .5, 28.8], [41.1, 36.4, 10.8, 1.3, 29.9], [44.2, 39.5, 10.4, 2, 29.8], [45.6, 40.9, 9.9, 2.6, 28.9],
        [46.1, 41.6, 9.1, 3.5, 27.4], [45.6, 41.2, 8.3, 4.6, 26, 1.4], [43.9, 39.7, 7.7, 5.3, 25.1, 2], [41.4, 37.7, 7.6, 4.8, 25.2, 2], [38.9, 35.5, 6.8, 5.6, 24.2, 2], [36.7, 33.3, 7.2, 5.1, 24, 2],
        [34.2, 31.1, 6.3, 6.3, 22.9, 2], [32, 29.2, 6.9, 5.6, 23.2, 2], [29.5, 27, 6, 6.3, 21.8, 2], [27, 24.8, 6.3, 5, 22, 2], [24.5, 22.6, 5.4, 5.1, 20.3, 2], [22, 20.4, 5.8, 4.1, 20, 2],
        [18.8, 17.6, 4.8, 4.5, 17.3, 2], [15.7, 14.7, 3.6, 5.6, 14.4, 2], [13.2, 12.9, 2.3, 7.2, 12.6, 2], [11.9, 11.9, 0, 9.7, 9.7, 2]],
      seg1: [[-15.1, -15.1, 0, 4.4, 4.4], [-14.8, -15.6, 3.8, 1, 7.5], [-14.2, -15.2, 4.6, .1, 8.5], [-11.9, -13.4, 4.8, 0, 9.3], [-9.4, -11, 5, 0, 10.1], [-6.6, -8.5, 5.5, 0, 10.9], [-3.8, -5.9, 5.7, 0, 11.6],
        [-2.9, -5, 5.6, .2, 11.6], [-3, -5, 4.9, .9, 10.8], [-5, -6.3, 3.5, 2.5, 8.8], [-6, -6, 0, 5.6, 5.6]],
      seg2: [[-31.1, -31.1, 0, 3.1, 3.1], [-31, -31.1, 2.3, 1.8, 4.4], [-30.4, -30.6, 2.9, 1.3, 5], [-28.2, -28.9, 3.3, .9, 5.8], [-25.1, -25.7, 3.8, .5, 6.8], [-22, -22.6, 4, .3, 7.8], [-20.1, -20.7, 4.1, .2, 8.3],
        [-19.6, -20.2, 4, .4, 8.2], [-19.8, -20.3, 3.4, .9, 7.5], [-21.3, -21.7, 2.4, 2.2, 6.3], [-22, -22, 0, 4.4, 4.4]],
      tail: [[-64, -64, 0, 3.2, 3.2], [-60, -60, .7, 1.2, 5.6], [-54, -54, 1.2, .2, 6.9], [-49, -49, 1.6, 0, 5.9], [-45.2, -45.2, 1.9, 0, 5.3], [-41.4, -41.4, 2.4, 0, 5.5], [-38.3, -38.3, 2.8, 0, 5.9], [-35.7, -35.7, 2.5, .3, 5.7],
        [-35.1, -35.1, 1.9, 1, 5], [-35.1, -35.1, 0, 3.1, 3.1]],
    },
    balls: { body: [0, 5.6, 0, 5], seg1: [0, 4.3, -17.9, 3.7], seg2: [0, 3.2, -33.3, 2.5] },
    limbs: [[[9.4, 15.3, 33.5, 4.9], [12.4, 16.5, 33.8, 3.9], [15, 18, 33.9, 3.2], [18.4, 20, 33.9, 2.7], [22.8, 22.6, 33.9, 2.4], [27.9, 25.4, 33.9, 2.5]]],
    hip: [27.9, 25.4, 33.9, 4], light: 0x8ff2ff,
    spots: { body: [[38, 19, .8], [34, 17.5, .95], [29.5, 16.5, 1], [25, 15, 1], [20.5, 13.5, .95], [16, 11.5, .9], [11.5, 9.5, .8], [36, 12.5, .5], [31.5, 11, .6], [27, 10, .6], [22.5, 9, .6], [18, 8, .55]],
      seg1: [[-6, 7, .7], [-9.3, 6.3, .65], [-12.6, 5.7, .6]], seg2: [[-22.5, 5, .55], [-25.5, 4.5, .5], [-28.6, 3.9, .5]], tail: [[-38.5, 4, .45], [-42, 3.7, .42], [-46, 3.6, .4], [-50.5, 3.8, .36]] },
    // the fin's two lobes, rows [z, y of its edge ahead; z, y of its edge behind; half its thickness] out to the tip
    fin: [[[-46.4, 5, -64, 2.8, 1], [-52.7, 8.2, -65, 5.3, .9], [-58.4, 11, -66.8, 7.3, .75], [-63.4, 13.5, -69.3, 8.9, .6], [-68.7, 15, -71.8, 11.2, .45], [-72.2, 15.4, -73, 13.6, .25], [-73.9, 15.4, -73.9, 15.4, 0]],
      [[-47.7, .6, -64, 3.8, .9], [-55.9, .4, -64.6, 2.4, .7], [-61.5, .3, -65.6, 1.4, .5], [-65, .3, -66.6, .8, .3], [-67, .4, -67, .4, 0]]],
    // the left leg from under its hood down to its hem, rows [height over the hip, its middle out from it, half its width, half its depth, how deep its pleats are]
    bell: [[4.6, 4.6, 0, 0, 0], [4.5, 4.6, 2.2, 2, 0], [3.7, 4.9, 3.4, 3.2, 0], [1.9, 5.4, 3.9, 3.7, 0], [-.6, 5.7, 4, 3.4, 0], [-2.8, 5.9, 3.1, 2.7, 0], [-5, 5.9, 2.4, 2.1, .04], [-8.8, 5.8, 1.9, 1.7, .08], [-12.6, 5.8, 1.9, 1.75, .14],
      [-15.7, 5.8, 2.3, 2.1, .2], [-18.2, 5.8, 2.9, 2.6, .3], [-20.1, 5.8, 3.6, 3.2, .42], [-21.7, 5.8, 4.7, 4.2, .6], [-22.5, 5.8, 5.6, 5.1, .7], [-23, 5.8, 5.3, 4.8, .7], [-23.2, 5.8, 4.5, 4, .6], [-23.2, 5.8, 0, 0, 0]],
  },
  land: {
    colours: [0x8f6540, 0xd6b380, 0x842c2c], joint: 0x6b4630, form: [.45, 1, .8, 0],
    joints: [[7.5, 20.9], [7.5, 0], [6.4, -6.7], [5.1, -15.4], [.9, -40]],
    trunk: {
      body: [[2, 2, 0, 8.2, 8.2], [1.2, 1, 4, 4.1, 13.7], [1, .2, 6.4, 1.6, 16.9], [1.3, .4, 7.7, .4, 18.3], [2.4, 1.9, 8.5, 0, 19.2], [4.9, 4.9, 9, 0, 20.2], [8.6, 8.6, 9.3, 0, 20.7], [12.3, 12.3, 9.5, 0, 21.3],
        [16.1, 16.1, 9.5, 0, 21.3], [18.9, 18.3, 9.2, 0, 21.3], [20.4, 19.4, 8.7, .3, 20.9], [20.8, 20, 8.2, .7, 20.4], [21, 20.2, 7.8, 1.3, 19.8], [20.7, 19.9, 7.3, 2, 19.2, 1.4], [19.4, 18.7, 7.2, 3, 18.9, 2],
        [17.6, 17.2, 7.3, 3.5, 18.7, 2], [13.8, 13.8, 6.5, 3.9, 17.7, 2], [10.1, 10.5, 5.4, 4, 16.4, 2], [8.2, 8.6, 3.5, 4.7, 13.4, 2], [7.1, 7.3, 1.7, 6, 9.7, 2], [6.7, 6.7, 0, 7.7, 7.7, 2]],
      seg1: [[-4.4, -4.4, 0, 6.8, 6.8], [-5.1, -5.1, 3.2, 3.2, 11.6], [-5.6, -5.9, 5.2, 1.1, 14.6], [-5.3, -5.7, 6.4, .2, 15.9], [-4.4, -4.8, 7.2, 0, 16.7], [-2.6, -2.6, 7.5, 0, 17.1], [-1.3, -1.3, 7.1, 0, 17.2],
        [-.8, -.8, 6.6, .4, 16.8], [-1, -1, 6, 1.2, 15.9], [-2.1, -2.1, 4.5, 3, 13.8], [-2.6, -2.6, 0, 7.8, 7.8]],
      seg2: [[-12.9, -12.9, 0, 5.6, 5.6], [-13.7, -13.7, 2.2, 2.6, 9], [-14.5, -14.3, 3.5, .8, 11.4], [-14.5, -14.2, 4.2, .1, 12.5], [-13.5, -13.2, 4.7, 0, 13.7], [-12, -12, 4.9, 0, 14.8], [-9.9, -9.9, 5.5, 0, 15.3], [-8.8, -8.8, 5.3, 0, 15.5],
        [-8.3, -8.3, 4.9, .4, 15.1], [-8.6, -8.6, 4.3, 1.3, 14.2], [-10.1, -10.1, 3, 3, 12], [-10.8, -10.8, 0, 6.7, 6.7]],
      tail: [[-41.1, -41.1, 0, .9, .9], [-40.6, -40.6, .9, .1, 1.6], [-39.6, -39.6, 1.3, 0, 2], [-38.1, -38.1, 1.8, 0, 2.6], [-35.9, -35.9, 2.1, 0, 3.7], [-32.9, -32.9, 2.7, 0, 4.9], [-29.9, -29.9, 3.1, 0, 6.3], [-26.9, -26.9, 3.4, 0, 7.4],
        [-23.9, -23.9, 3.8, 0, 8.9], [-21.3, -21.3, 4.3, 0, 9.9], [-18.7, -18.7, 4.3, 0, 10.5], [-17.2, -17.2, 3.9, 0, 10.6], [-16.7, -16.7, 3.4, .4, 10.2], [-16.9, -16.9, 2.8, 1.1, 9.5], [-18.3, -18.3, 1.7, 3, 7.8], [-19.1, -19.1, 0, 5.4, 5.4]],
    },
    balls: { body: [0, 7.5, -.4, 3.2], seg1: [0, 6.4, -6.7, 2.9], seg2: [0, 5.1, -15.4, 2.4] },
    // its arm, a web cut along the flank, rows [x, its middle's y and z, half its height, half its depth, how far it leans ahead a metre up] out to the hip
    web: [[7.8, 9.2, 14, 6.4, 3.2, 0], [9.6, 10.2, 14.2, 5.7, 3.9, 0], [11, 11.7, 15.1, 4.9, 3.5, .25], [12.5, 13.7, 16.5, 4.2, 3.2, .45], [14, 15.6, 18.1, 3.7, 2.9, .5], [15.4, 17.5, 19.8, 2.9, 2.5, .5], [16.6, 18.6, 20.8, 1.9, 1.8, .5], [17.2, 18.8, 21, 0, 0, 0]],
    hip: [16.3, 18.9, 20.9, 2.55],
    // the left leg: its shank from the cup the ball lies in, the plates that stand off it (as those of the back, below), and the tips of its foot's four toes, [x, z]
    shank: [[16.3, 18.4, 21, 2.7], [16.4, 17.2, 21.1, 2.95], [16.5, 15.9, 21.3, 2.7], [16.8, 14.4, 21.7, 2.15], [17.1, 12.8, 22.1, 1.8], [17.5, 10.6, 22.5, 1.75], [17.7, 8.4, 22.9, 2], [17.9, 6.2, 23.3, 2.3], [18.2, 4.4, 23.6, 2.7], [18.4, 3, 23.8, 2.9]],
    guards: [[18.5, 25, 21, 2.8, 20.6, 22, 14.7, 1.6], [16.9, 25.3, 21, 2, 14.5, 23, 9.2, 1.6], [18.4, 27, 24.6, 2.2, 18.8, 25.9, 6.6, 1.2], [17.3, 22.2, 19.8, 2.4, 16.9, 20.3, 6.4, 1.2]],
    foot: [18.5, 23.9], toes: [[14.3, 32.8], [24.1, 32.2], [27.4, 23.4], [13.2, 17.6]],
    // plates of the back, blades of stone: [x, z of the foot's front, of its back, its height; x, z, height of the tip; half the thickness], those off the middle on both sides
    plates: {
      body: [[0, 17.8, 10.6, 20.2, 0, 11.4, 28.3, 2.5], [0, 10.8, 2.4, 18.6, 0, 2.9, 25.8, 2.6], [0, 2.9, -1, 16.4, 0, -1.4, 21.4, 2.1], [4.5, 18.9, 13.6, 18.2, 5.1, 12.8, 28.6, 2.5], [4.9, 14.9, 6.8, 17.9, 5, 5.7, 30, 2.7],
        [4.4, 7.6, 0, 16.2, 4, -1.1, 28.4, 2.7], [7.2, 16.4, 10.2, 14, 15.3, 12.2, 22.6, 2], [7.4, 8.6, 1.3, 10.6, 11.6, 2.8, 23.2, 2]],
      seg1: [[0, -1.4, -7.2, 14.4, 0, -9, 24.5, 2.7], [4.6, -1.9, -7, 11.4, 6, -6.6, 17.8, 1.9], [5.7, -2.5, -7, 6.8, 8.1, -5.8, 14, 1.7]],
    },
    // and its tail's, blunt horns
    horns: { seg2: [[0, -9.6, -14.6, 12.6, 0, -16.7, 20.2, 2.3], [0, -7.9, -9.8, 13.4, 0, -8.2, 16.2, 1.3], [3.9, -7.8, -11.6, 8, 8.2, -14.1, 14.2, 2.2]],
      tail: [[0, -18, -25.9, 7.4, 0, -25.8, 13.7, 2.2], [0, -30.8, -35, 3.6, 0, -35, 9.3, 1.6], [2.8, -19, -22.8, 5, 5.9, -25, 9.8, 1.7], [1.7, -25.6, -29, 4.4, 2.6, -30, 9.4, 1.4], [1.7, -30.8, -33.4, 2.4, 3, -34.3, 5.6, 1.1]] },
    plate: [0x3d3230, 0x5f4538, 0xdb9a50],
    // its inner lips, a trough below and its like above, cut along the mouth's middle: rows [x, its middle's y and z, half its height, half its length, 0] out to one side
    trough: [[0, 4.4, 10.5, 1, 5.7, 0], [2, 4.6, 11.1, 1.1, 5.8, 0], [4, 5.4, 13.1, 1.2, 6.2, 0], [5.4, 7.2, 15, 1.2, 5.3, 0], [6, 8.9, 15.4, .9, 3, 0], [6.3, 10, 15.2, 0, 0, 0]], gum: 0xa9554c,
    // rows of teeth, below and above: [z, how long, how far from the middle on each side ...], on the lips and on the troughs
    teeth: { lip: [[19.5, 1.2, 0, 1.9], [18.6, 1.7, .9, 2.8, 4.6], [17.6, 1.5, 0, 1.8, 3.6, 5.2]], trough: [[14.9, 1.6, 2, 4.7], [12.9, 1.8, 1.6, 2.8, 3.8], [11, 1.7, 1.3, 2.4], [9, 1.5, 1.5, 2.4]] }, tooth: 0xf0e5ca,
    // the slits of its gills, jagged, bent on each flank: through places [z, y]
    gills: [[[9.2, 10.6], [12.1, 7.8], [7.9, 2.6]], [[7, 10.3], [9.2, 7.6], [4, 2.9]], [[5.6, 9], [6, 7.2], [2.4, 4.6]]], slit: 0x3a2a22, light: 0xff9a3c,
  },
};

// ---- their shapes laid out as rings of points, [x, y, z, colour], one joined to the next (fairyKit's skin) ----
// the ring of a trunk's row, n points from its left side over its back
function mnRing([z0, z1, w, b, t, f], n, [at, up, down, roof]) {
  return Array.from({ length: n }, (_, i) => {
    const a = i / n * 2 * Math.PI, c = Math.cos(a), s = Math.sin(a), e = s > 0 ? up : down, x = Math.abs(c) ** e, mid = b + at * (t - b);
    const y = mid + (s > 0 ? (s ** e - (f === 2 ? 0 : roof * x * (1 - x))) * (t - mid) : -(Math.abs(s) ** e) * (mid - b));
    return [w * Math.sign(c) * x, y, z0 + (z1 - z0) * (t > b ? (y - b) / (t - b) : 0), f ?? clamp(.25 - s, 0, 1)];
  });
}
// a round limb through places [x, y, z, radius], its far end rounded; a ball where it is one place
function mnLimb(at, n) {
  const sub = (a, b) => a.slice(0, 3).map((v, i) => v - b[i]), cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], unit = v => v.map(c => c / (Math.hypot(...v) || 1));
  const last = at.length - 1, side = last && Math.abs(unit(sub(at[last], at[0]))[1]) > .8 ? [0, 0, 1] : [0, 1, 0];
  // a ring round the place i, `off` metres on from it, r wide
  const ring = (i, off, r) => {
    const d = last ? unit(sub(at[Math.min(last, i + 1)], at[Math.max(0, i - 1)])) : [0, 0, 1], u = unit(cross(side, d)), v = cross(d, u);
    return Array.from({ length: n }, (_, k) => { const a = k / n * 2 * Math.PI, q = u.map((c, j) => c * Math.cos(a) + v[j] * Math.sin(a)); return [...q.map((c, j) => at[i][j] + d[j] * off + c * r), clamp(-.1 - q[1], 0, 1)]; });
  };
  const cap = (i, way) => [1, .87, .5].map(s => ring(i, way * at[i][3] * s, at[i][3] * Math.sqrt(1 - s * s)));
  return [...(last ? [ring(0, 0, 0)] : cap(0, -1)), ...at.map((p, i) => ring(i, 0, p[3])), ...cap(last, 1).reverse()];
}
// a fin's lobe, thin, rounded at its edges
const mnLobe = (rows, n) => rows.map(([z0, y0, z1, y1, h]) => Array.from({ length: n }, (_, i) => { const a = i / n * 2 * Math.PI, f = (1 - Math.cos(a)) / 2; return [h * Math.sin(a), y0 + (y1 - y0) * f, z0 + (z1 - z0) * f, 0]; }));
// an arm's web out to its hip, upright, leaning forward
const mnWeb = (rows, n) => rows.map(([x, y, z, tall, deep, lean]) => Array.from({ length: n }, (_, i) => { const a = -i / n * 2 * Math.PI, up = Math.sin(a) * tall; return [x, y + up, z + Math.cos(a) * deep + up * lean, clamp(-.1 - Math.sin(a), 0, 1)]; }));
// a leg hung from its hip, ten pleats round its hem
const mnBell = (rows, [x, y, z], n) => rows.map(([h, out, w, d, p]) => Array.from({ length: n }, (_, i) => { const a = -i / n * 2 * Math.PI, r = 1 + (w ? p / w * Math.cos(10 * a) : 0); return [x + out + Math.cos(a) * w * r, y + h, z + Math.sin(a) * d * r, clamp(-h / 23 - .2, 0, 1)]; }));
// a toe from the foot's middle to its tip, a ridge along it
function mnToe([x, z], [tx, tz], n) {
  const far = Math.hypot(tx - x, tz - z), c = (tz - z) / far, s = (tx - x) / far;
  return [[0, 0, 2, 2], [0, 2.4, 0, 5], [.3, 2, 0, 4.9], [.45, 1.5, 0, 3.4], [.6, 1.6, 0, 3.8], [.8, 1.1, 0, 2.4], [.95, .6, 0, 1], [1, 0, .4, .4]]
    .map(([q, w, b, t]) => mnRing([q * far, q * far, w, b, t], n, [.08, 1.4, .8, 0]).map(([px, y, pz, f]) => [x + px * c + pz * s, y, z - px * s + pz * c, f * .5]));
}
// a blade of stone, n-sided, or, smooth, a horn: its back straight up to the tip, the rest slanting to it; a blade is
// fluted, every second of its edges standing out, and no two are alike. Rows up it: [how high, how long and how thick there]
const MN_BLADE = [[0, .85, .95], [.3, 1, 1], [.6, .93, .8], [.84, .6, .5], [1, .13, .14], [1, 0, 0]], MN_HORN = [[0, 1, 1], [.3, .88, .95], [.6, .75, .82], [.84, .58, .66], [.95, .4, .46], [.99, .2, .24], [1, 0, 0]];
function mnBlade([x, z0, z1, y, tx, tz, ty, half], n, seed, smooth) {
  const r = rng(seed), out = Array.from({ length: n }, (_, i) => (smooth ? 1 : 1 - .3 * (i % 2) + (r() - .5) * .24)), turn = smooth ? 0 : r() * .5;
  return (smooth ? MN_HORN : MN_BLADE).map(([q, long, thick]) => out.map((o, i) => {
    const a = turn + i / n * 2 * Math.PI, back = z1 + (tz - z1) * q;
    return [x + (tx - x) * q + Math.cos(a) * half * o * thick, y + (ty - y) * q * (q < 1 ? 1 + (o - 1) * .3 : 1), back + (z0 - z1) * long * (.5 + .5 * Math.sin(a) * o), smooth ? q : 2 * q];
  }));
}
// the points of its flank a slit runs over, its edges jagged
function mnSlit(M, places) {
  const many = 7 * (places.length - 1);
  return Array.from({ length: many + 1 }, (_, i) => {
    const s = i / 7, k = Math.min(places.length - 2, Math.floor(s)), [z, y] = places[k].map((v, c) => v + (places[k + 1][c] - v) * (s - k));
    return [mnFlank(M, 'body', z, y), y, z, (.25 + .55 * Math.sin(Math.PI * i / many)) * (i % 2 ? 1 : .6)];
  });
}
// how far out the flank of a part of its trunk is at z and y
function mnFlank(M, part, z, y) { return mnRing(mnRow(M.trunk[part], z), 360, M.form).filter(p => p[0] > 0).reduce((b, p) => (Math.abs(p[1] - y) < Math.abs(b[1] - y) ? p : b))[0]; }
// a spot of light on a flank, half a ball
const mnSpot = (x, y, z, r, n) => [[1.1, .01], [.85, .6], [.1, 1], [-.5, 1]].map(([out, w]) => Array.from({ length: n }, (_, i) => { const a = -i / n * 2 * Math.PI; return [x + .25 + out * r, y + Math.cos(a) * r * w, z + Math.sin(a) * r * w, 0]; }));
// the row of a trunk at z metres, from the outside or, inner, of its throat; of a trough at x
function mnRow(rows, z, inner) {
  const lip = rows.reduce((b, r, i) => (r[0] > rows[b][0] ? i : b), 0), i = inner ? rows.findIndex((r, k) => k > lip && r[0] <= z) : rows.findIndex((r, k) => k && r[0] >= z), a = rows[i - 1], b = rows[i], f = (z - a[0]) / (b[0] - a[0]);
  return a.slice(0, 5).map((v, k) => v + (b[k] - v) * f);
}
// more rings between each two, on smooth curves through them, d times as many
function mnFiner(rings, d) {
  const last = rings.length - 1, gap = rings.slice(1).map((r, i) => Math.max(1e-3, ...r.map((p, j) => Math.hypot(p[0] - rings[i][j][0], p[1] - rings[i][j][1], p[2] - rings[i][j][2])))), out = [];
  // the slope of a coordinate at the ring i, evened by how far off the rings on either side of it are
  const rise = (i, j, c) => (rings[i + 1][j][c] - rings[i][j][c]) / gap[i], slope = (i, j, c) => (!i ? rise(0, j, c) : i === last ? rise(i - 1, j, c) : (rise(i, j, c) * gap[i - 1] + rise(i - 1, j, c) * gap[i]) / (gap[i] + gap[i - 1]));
  for (let i = 0; i < last; i++) for (let k = 0; k < d; k++) {
    const t = k / d, a = t * t * (3 - 2 * t), b = t * (1 - t) ** 2 * gap[i], e = t * t * (t - 1) * gap[i];
    out.push(rings[i].map((p, j) => p.map((v, c) => v + (rings[i + 1][j][c] - v) * a + slope(i, j, c) * b + slope(i + 1, j, c) * e)));
  }
  return [...out, rings[last]];
}
// a piece's rings, turned so that its skin looks outward
function mnOutward(rings) {
  const all = rings.flat(), mid = [0, 1, 2].map(c => all.reduce((s, p) => s + p[c], 0) / all.length), n = rings[0].length;
  const inside = rings.slice(1).reduce((sum, r, i) => sum + r.reduce((s, _, k) => {
    const [a, b, c] = [rings[i][k], rings[i][(k + 1) % n], r[k]].map(p => mid.map((m, j) => p[j] - m));
    return s + a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2]) + a[2] * (b[0] * c[1] - b[1] * c[0]);
  }, 0), 0);
  return inside < 0 ? rings.map(r => [...r].reverse()) : rings;
}
// Every piece of a monster, { part, rings, colours }; `light`, one of its lights, is no part of the app's model. In the app's model they grow together, flowing into one another over
// `join` metres where said; `hard`, a tooth, stands in the flesh, `flat` is cut in facets, `cut` is a slit. d: how many times
// finer than the web's, whose plates are single blades, not bundles
function monsterPieces(kind, d = 1) {
  const M = MONSTERS[kind], out = [], n = 20 * d;
  const add = (part, rings, colours = M.colours, more) => out.push({ part, rings: mnOutward(d === 1 || more && more.hard ? rings : mnFiner(rings, d)), colours, ...more });
  const both = (part, rings, colours, more) => { add(part, rings, colours, more); add(part === 'legL' ? 'legR' : part, rings.map(r => r.map(([x, ...p]) => [-x, ...p])), colours, more); };
  for (const part in M.trunk) add(part, M.trunk[part].map(r => mnRing(r, n, M.form)));
  for (const part in M.balls) add(part, mnLimb([M.balls[part]], 12 * d), [M.joint]);
  (M.limbs || []).forEach(l => both('body', mnLimb(l, 8 * d), M.colours, { join: 2.4 }));
  if (M.web) both('body', mnWeb(M.web, 10 * d), M.colours, { join: 4 });
  both('body', mnLimb([M.hip], 10 * d), [M.joint]);
  (M.fin || []).forEach(l => add('tail', mnLobe(l, 8 * d)));
  if (M.bell) both('legL', mnBell(M.bell, M.hip, n));
  if (M.shank) both('legL', mnLimb(M.shank, 8 * d));
  (M.toes || []).forEach(t => both('legL', mnToe(M.foot, t, 8 * d)));
  let seed = 1;
  for (const part in M.plates) for (const p of M.plates[part]) {
    const [x, z0, z1, y, tx, tz, ty, half] = p, long = z0 - z1, tall = ty - y, blade = q => (p[0] || q !== p ? both : add)(part, mnBlade(q, 8, seed++), M.plate, { flat: true, join: .9 });
    blade(p);
    if (d > 1) [[.6, 0, .66], [.35, .55, .8]].forEach(([out, at, high]) => { const sx = x + half * out, z = z0 - long * at; blade([sx, z + long * .06, z - long * .42, y - tall * .05, sx + (tx - x) * high, z - long * .46 + (tz - z1) * high, y + tall * high, half * .6]); });
  }
  for (const part in M.horns) M.horns[part].forEach(p => (p[0] ? both : add)(part, mnBlade(p, 6 * d, seed++, true), [M.colours[0], M.plate[2]], { join: 1.4 }));
  (M.guards || []).forEach(p => both('legL', mnBlade(p, 6 * d, seed++, true), [M.colours[0], M.plate[2]], { join: .8 }));
  (M.gills || []).forEach(g => both('body', mnLimb(mnSlit(M, g), 4 * d), [M.slit], { cut: true }));
  if (d === 1) (M.gills || []).forEach(g => both('body', mnLimb(mnSlit(M, g).filter((_, i) => i % 3 === 1).map(([x, y, z, r]) => [x + .4 * r, y, z, .5 * r]), 3), [M.light], { light: true }));
  if (d === 1) for (const part in M.spots) M.spots[part].forEach(([z, y, r]) => both(part, mnSpot(mnFlank(M, part, z, y), y, z, r, 6), [M.light], { light: true }));
  // above, what there is below is turned over about the mouth's middle
  const MID = 11.05, over = (rings, up) => (up ? rings.map(r => r.map(([x, y, z, f]) => [x, 2 * MID - y, z, f])) : rings);
  if (M.trough) for (const up of [false, true]) {
    add('body', over(mnWeb([...M.trough.slice(1).reverse().map(([x, ...r]) => [-x, ...r]), ...M.trough], 8 * d), up), [M.gum]);
    for (const on in M.teeth) M.teeth[on].forEach(([z, long, ...xs], row) => xs.forEach((x, i) => {
      // on the trough, or on the throat's wall; no two next to each other as long
      const t = mnRow(M.trough, x), y = on === 'trough' ? t[1] + t[3] * Math.sqrt(1 - ((z - t[2]) / t[4]) ** 2) : mnRing(mnRow(M.trunk.body, z, true), 360, M.form).filter(p => p[1] < MID).reduce((b, p) => (Math.abs(p[0] - x) < Math.abs(b[0] - x) ? p : b))[1];
      const l = long * (.85 + .1 * ((2 * i + row) % 4)), n = d > 1 ? 6 : 4, tooth = [[0, .5], [.5, .42], [.88, .22], [1, 0]].filter(([q]) => d > 1 || q !== .88);
      (x ? both : add)('body', over(tooth.map(([q, r]) => Array.from({ length: n }, (_, k) => [x * (1 - .06 * q) + Math.cos(k / n * 2 * Math.PI) * r, y - .4 + (l + .4) * q, z + Math.sin(k / n * 2 * Math.PI) * r, 0])), up), [M.tooth], { hard: true });
    }));
  }
  return out;
}
// where each part turns: its joint's place at rest, a leg's its hip's
function monsterPivots(kind) {
  const { joints: J, hip: [x, y, z] } = MONSTERS[kind];
  return { body: [0, ...J[1]], seg1: [0, ...J[1]], seg2: [0, ...J[2]], tail: [0, ...J[3]], legL: [x, y, z], legR: [-x, y, z] };
}

// the web's figure of a monster (js/fairy.js fairyFigure): its parts by name in userData.parts, each turning about its
// joint, a leg hung from the body
function monsterFigure(kind, mats) {
  const at = monsterPivots(kind), g = fairyFigure(k => monsterPieces(kind).forEach(p => { const lay = () => k.skin(p.rings, p.colours, p.flat); k.part(p.part, ...at[p.part]); if (p.light) k.glow(lay); else lay(); }), null, { ...mats, glow: mats.light });
  const { body, legL, legR } = g.userData.parts;
  [legL, legR].forEach(leg => { body.add(leg); leg.position.sub(body.position); });
  g.name = kind + ' monster';
  return g;
}

// ---- their rounds ----
// A monster at large goes one round after another, each from the top of a leap to the top of the next: it falls under
// gravity, goes a smooth way through places under the water, or along the ground and then under it, and rises to the
// next leap. The way is its belly's line; all its parts follow one another along it. A place to go round in:
// { seed, from, to: its leaps' stretch of the bridge or the road, metres along it; line(m): that place of it, { x, z, rx, rz },
// rx and rz to its right, as js/track.js sampleAt; top(m): how high the belly passes over it; ground(x, z): the land's
// height, or the water's; tube: the sea one's, { side: the bridge's the glass tunnel lies on, 1 its right, by(m): the place by
// the tunnel deep enough to pass it at, the nearest to m along the line, { m, off: metres from the line, h: its road over the
// water } }; rider(): the page's own rider, where it is theirs alone to see it near,
// { m, v }, metres along the line and metres a second, or null; air: the scene's fog }.
const MN_G = 9.81, MN_STEP_S = .1, MN_KEPT = 4;
const MN_ROUNDS = {
  // every: seconds from a leap to the next; fast: how fast it leaps across, metres a second; joins: how high over the
  // water or the ground the throw ends and begins; face: how high the surface it breaks is
  sea: {
    every: 120, fast: 28, joins: -12, face: 0,
    leap: (P, r) => ({ m: P.from + r() * (P.to - P.from), way: P.tube.side }),
    // down and out beside the glass tunnel, back under the bridge with its back out of the water, 200 m or more from either leap,
    // round in the bay, and a run up from the deep. b0, b1: how far over the bridge the throws end and begin
    way(P, A, B, b0, b1) {
      const a = A.m, b = B.m, mid = (P.from + P.to) / 2, [over, under] = [Math.max(a, b) + 200, Math.min(a, b) - 200];
      const back = Math.abs(a - b) >= 400 ? (a + b) / 2 : Math.abs(over - mid) < Math.abs(under - mid) ? over : under;
      const tube = P.tube.by((a + back) / 2);
      return [[a, b0 + 95, -62, 0, 1, 24], [tube.m, tube.off - 60, tube.h - 25, Math.sign(back - tube.m), 0, 14], [back, 0, -19, 0, -1, 15],
        [(b + back) / 2, -330, -45, Math.sign(b - back), 0, 14], [b, -b1 - 95, -70, 0, 1, 24]];
    },
    // it beats its tail from side to side under water, its legs trailing; out of it both are still
    mood(h, run, t) {
      const wet = clamp(-h / 20, 0, 1), beat = t * 2 * Math.PI / 5;
      return { sway: [2, 1, 3, 7, 17].map((a, k) => wet * a * Math.sin(beat - .75 * k)), bank: .8, walk: 0, legs: side => lerp(.6, 1.1, wet) + wet * .2 * Math.sin(beat + side) };
    },
  },
  land: {
    every: 70, fast: 22, joins: 7, face: -2,
    // to and fro along the road, some 220 m on each time, over it from one side and then from the other
    leap(P, r, n) {
      const long = P.to - P.from, k = Math.max(1, Math.round(long / 220)), i = (n % (2 * k) + 2 * k) % (2 * k);
      return { m: P.from + (i < k ? i : 2 * k - i) * long / k + (r() - .5) * 40, way: n % 2 ? -1 : 1 };
    },
    // it slides on as it lands, crawls off from the road and some way along it, digs in, tunnels to beside its next leap,
    // near or far, and runs up under the ground
    way(P, A, B, b0, b1) {
      const gap = B.m - A.m, far = Math.abs(gap), on = Math.sign(far > 90 ? gap : P.from + P.to - 2 * A.m) || 1, dig = clamp(far / 2, 45, 110), deep = [A.m + 1.71 * on * dig, 184, -32, .7 * on, -.7, 8];
      return [[A.m, b0 + 14, 0, 0, 1, 20], [A.m, b0 + 62, 0, 0, 1, 8], [A.m + on * dig, 207, 0, on, 0, 6.5],
        ...(far > 330 ? [[deep[0], 184, -32, on, 0, 8], [B.m - on * 75, b1 + 140, -32, on, 0, 13]] : [deep]), [B.m, b1 + 91, -32, 0, -1, 13]];
    },
    // on the ground it pulls itself along by one leg and then by the other (mnFoot); in the air its legs push off and
    // then reach ahead to land; under the ground they row. top: seconds since its leap's top, before it less than nought
    mood(h, run, t, top) {
      const low = clamp((Math.abs(top - 1) - 3.5) / 1.5, 0, 1), dug = clamp(-h / 8, 0, 1), walk = low * (1 - dug);
      return {
        sway: [.7, .6, 1, 1.6, 3].map((a, k) => walk * a * Math.sin(2 * Math.PI * run / MN_STRIDE - .6 * k)), bank: 0, walk,
        legs: side => lerp(-.6 * clamp(top / 1.6, -1, 1), .9 + .35 * Math.sin(t * 4 + side * Math.PI / 2), low),
      };
    },
  },
};
// how far past the road's line the land one's joints are let fall, metres; its stride, the share of it a foot stands, how high and how far out it is then swung, and where the left foot is from its hip
const MN_PAST = 10, MN_STRIDE = 22, MN_STANDS = .6, MN_LIFT = 2.2, MN_SWING = 4.5, MN_FOOT = [2.2, -18.9, 3];
// how many metres ahead of a rider it leaps, and how fast they ride at least, metres a second
const MN_AHEAD = [60, 160], MN_RIDES = 1;
// The leap n, chosen once, as the round before it begins: where over its line it is at its top, and the way it goes there,
// level. Near the place's rider, if there is one: MN_AHEAD metres ahead of where they come by then at their speed of now, as
// far as its stretch goes. With nobody near, a rider who stands, or others to see the same one, by the seed and n alone.
function mnLeap(M, n) {
  let L = M.leaps.get(n); if (L) return L;
  const { place: P } = M, K = MN_ROUNDS[M.kind], r = rng(P.seed ^ Math.imul(n, 0x9E3779B1)), rider = P.rider && P.rider(), secs = n * K.every - M.now;
  L = K.leap(P, r, n);
  if (rider && rider.v > MN_RIDES && secs > 0) { const [a, b] = MN_AHEAD.map(ahead => rider.m + rider.v * secs + ahead), lo = Math.max(a, P.from), hi = Math.min(b, P.to); if (lo < hi) L.m = lo + r() * (hi - lo); }
  const o = P.line(L.m); M.leaps.set(n, L); if (M.leaps.size > 2 * MN_KEPT) M.leaps.delete(M.leaps.keys().next().value);
  return Object.assign(L, { x: o.x, y: P.top(L.m), z: o.z, dx: o.rx * L.way, dz: o.rz * L.way });
}
// a throw's place t seconds after its top, or before it
const mnThrown = (K, L, t) => new THREE.Vector3(L.x + L.dx * K.fast * t, L.y - MN_G / 2 * t * t, L.z + L.dz * K.fast * t);
// where a throw ends (way 1) or begins (way -1), a knot of the way over the ground: { t: seconds from its top, b: metres, p, d, v }
function mnJoin(K, P, L, way) {
  let t = 0, p;
  for (let i = 0; i < 5; i++) { p = mnThrown(K, L, way * t); t = Math.sqrt(2 * (L.y - K.joins - P.ground(p.x, p.z)) / MN_G); }
  p = mnThrown(K, L, way * t); const q = mnThrown(K, L, way * t + .01), land = P.ground(p.x, p.z), d = q.clone().sub(p);
  d.y -= P.ground(q.x, q.z) - land; p.y -= land;
  return { t, b: K.fast * t, p, d: d.clone().normalize(), v: d.length() / .01 };
}
// A smooth way through knots { p, d: the unit it goes by there, v: how fast, deep: out of sight }, gone in `secs` seconds, a
// function of them: the speed changes evenly from one knot to the next, the deep ones as many times faster as that takes
function mnWay(knots, secs) {
  const legs = knots.slice(1).map((b, i) => {
    const a = knots[i], far = .39 * a.p.distanceTo(b.p), c = new THREE.CubicBezierCurve3(a.p, a.p.clone().addScaledVector(a.d, far), b.p.clone().addScaledVector(b.d, -far), b.p);
    return { c, long: c.getLength() };
  });
  const speed = (i, k) => knots[i].v * (knots[i].deep ? k : 1), took = k => legs.map((l, i) => 2 * l.long / (speed(i, k) + speed(i + 1, k)));
  let lo = .05, hi = 20;
  for (let i = 0; i < 40; i++) { const k = Math.sqrt(lo * hi); if (took(k).reduce((s, v) => s + v, 0) > secs) lo = k; else hi = k; }
  const T = took(hi);
  return t => {
    let i = 0;
    while (i < T.length - 1 && t > T[i]) t -= T[i++];
    const v = speed(i, hi), gone = t * (v + (speed(i + 1, hi) - v) * t / T[i] / 2);
    return legs[i].c.getPointAt(clamp(gone / legs[i].long, 0, 1));
  };
}
// The round n laid out, a place every MN_STEP_S seconds, five numbers each: x, y, z, how high that is over the water or the
// ground, the metres gone since the round's start. Laid once, in a few milliseconds, and read some hundred times each
// frame. cross: when and where it breaks the surface, up or down, and how fast; lands: the same of its mouth coming down;
// falls: when each joint falls to the ground after it, past the road by then.
function mnRound(M, n) {
  const { kind, place: P } = M, K = MN_ROUNDS[kind], A = mnLeap(M, n), B = mnLeap(M, n + 1), off = mnJoin(K, P, A, 1), on = mnJoin(K, P, B, -1);
  const knots = K.way(P, A, B, off.b, on.b).map(([m, b, h, dm, db, v]) => { const o = P.line(m), w = A.way; return { p: new THREE.Vector3(o.x + o.rx * b * w, h, o.z + o.rz * b * w), d: new THREE.Vector3(o.rz * dm + o.rx * db * w, 0, o.rz * db * w - o.rx * dm).normalize(), v, deep: h < 0 }; });
  const way = mnWay([off, ...knots, on], K.every - off.t - on.t), many = Math.round(K.every / MN_STEP_S), at = new Float32Array(5 * (many + 1)), cross = []; let lands;
  for (let i = 0, j = 0; i <= many; i++, j += 5) {
    const t = i * MN_STEP_S, left = K.every - t, thrown = t < off.t || left < on.t, p = !thrown ? way(t - off.t) : t < off.t ? mnThrown(K, A, t) : mnThrown(K, B, -left), land = P.ground(p.x, p.z);
    if (!thrown) p.y += land;
    at.set([p.x, p.y, p.z, p.y - land, i && at[j - 1] + Math.hypot(p.x - at[j - 5], p.y - at[j - 4], p.z - at[j - 3])], j);
    const met = { t: n * K.every + t, up: at[j + 3] > K.face, x: p.x, y: land, z: p.z, v: i && (at[j + 4] - at[j - 1]) / MN_STEP_S };
    if (i && met.up !== (at[j - 2] > K.face)) cross.push(met);
    if (at[j + 3] < .5) lands ||= met;
  }
  const past = at[5 * Math.ceil(MN_PAST / K.fast / MN_STEP_S) + 4], falls = MONSTERS[kind].joints.map((J, k, all) => { let i = 0; while (at[5 * i + 4] < past + all[0][1] - J[1]) i++; return Math.max(lands.t, n * K.every + i * MN_STEP_S); });
  return { at, cross, lands, falls };
}
// What is heard of it in the round it is in (audio/sound.js), [{ t, say, x, y, z }], reckoned once: "in" and "out" as it breaks
// the water or the ground, its "cry" when it is out in the air, and of the land one "lands" and a "step" as each foot comes
// down (mnFoot), from the end of its slide till it digs in
function mnSaid(M) {
  const { every } = MN_ROUNDS[M.kind], n = Math.floor(M.now / every), R = mnRoundAt(M, n), { at, cross: [down, up], lands } = R, half = MN_STRIDE / 2;
  if (R.said) return R.said;
  R.said = [{ ...down, say: 'in' }, { ...up, say: 'out' }, { ...up, t: up.t + .5, say: 'cry' }];
  if (M.kind === 'land') {
    R.said.push({ ...lands, say: 'lands' });
    for (let i = 5 / MN_STEP_S; at[5 * i + 3] > -.5; i++) if (Math.floor(at[5 * i + 4] / half) > Math.floor(at[5 * i - 1] / half)) R.said.push({ t: n * every + i * MN_STEP_S, say: 'step', x: at[5 * i], y: at[5 * i + 1], z: at[5 * i + 2] });
  }
  return R.said;
}
const mnRoundAt = (M, n) => { let R = M.rounds.get(n); if (!R) { M.rounds.set(n, R = mnRound(M, n)); if (M.rounds.size > MN_KEPT) M.rounds.delete(M.rounds.keys().next().value); } return R; };
// the five numbers of the way at the time t
function mnAt(M, t, out) {
  const { every } = MN_ROUNDS[M.kind], n = Math.floor(t / every), { at } = mnRoundAt(M, n), f = (t - n * every) / MN_STEP_S, i = Math.min(Math.floor(f), at.length / 5 - 2);
  for (let c = 0; c < 5; c++) out[c] = lerp(at[5 * i + c], at[5 * i + 5 + c], f - i);
  return out;
}
// the joint k, `up` metres over the belly's line and `aside` to its left, as it passes the place the line is at at the time u;
// what is still in the air behind the land one as it lands falls to the ground, not hanging on its way there
function mnJoint(M, u, up, aside, out, fell = 0) {
  const a = mnAt(M, u - MN_STEP_S, M.a), b = mnAt(M, u + MN_STEP_S, M.b), way = M.v[0].set(b[0] - a[0], b[1] - a[1], b[2] - a[2]).normalize(), left = M.v[1].set(way.z, 0, -way.x).normalize();
  const fallen = clamp((a[3] + b[3]) / 2, 0, fell);
  return out.set((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - fallen, (a[2] + b[2]) / 2).addScaledVector(M.v[2].crossVectors(way, left), up).addScaledVector(left, aside);
}
// Where the land one's foot on that side is, `run` metres on its round n: it stands still on the ground while the body goes
// over it, and is carried to the next place it stands at
function mnFoot(M, n, run, side, out) {
  const { at } = mnRoundAt(M, n), late = side > 0 ? 0 : .5, s = run / MN_STRIDE - late, f = clamp((s - Math.floor(s) - MN_STANDS) / (1 - MN_STANDS), 0, 1), up = Math.sin(Math.PI * f);
  const stood = (k, v) => {
    const gone = (k + late + MN_STANDS / 2) * MN_STRIDE; let lo = 0, hi = at.length / 5 - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (at[5 * m + 4] < gone) lo = m; else hi = m; }
    const dx = at[5 * hi] - at[5 * lo], dz = at[5 * hi + 2] - at[5 * lo + 2], far = Math.hypot(dx, dz) || 1, aside = side * (MONSTERS.land.hip[0] + MN_FOOT[0] + MN_SWING * up) / far, on = MN_FOOT[2] / far;
    v.set(at[5 * lo] + dz * aside + dx * on, 0, at[5 * lo + 2] - dx * aside + dz * on); v.y = M.place.ground(v.x, v.z);
    return v;
  };
  stood(Math.floor(s), out);
  if (f) { out.lerp(stood(Math.floor(s) + 1, M.v[0]), f * f * (3 - 2 * f)); out.y += MN_LIFT * up; }
  return out;
}
// Every part put where it is at the time t: the joints one after another from the mouth back, each where the way was
// a while before the last, so long before that the stiff part between the two fits; each part laid from joint to joint
function mnPose(M, parts, t) {
  const { joints: J } = MONSTERS[M.kind], K = MN_ROUNDS[M.kind], [, , , h, run] = mnAt(M, t, M.a), n = Math.floor(t / K.every), into = t - n * K.every, Q = M.joints, [, left, up] = M.v;
  const mood = K.mood(h, run, t, into < K.every / 2 ? into : into - K.every);
  const { lands, falls } = mnRoundAt(M, n), fell = k => M.kind === 'land' ? MN_G / 2 * Math.max(0, t - falls[k]) ** 2 : 0;
  mnJoint(M, t, J[0][0], mood.sway[0], Q[0]);
  for (let k = 1, u = t; k < J.length; k++) {
    const long = Math.hypot(J[k][0] - J[k - 1][0], J[k][1] - J[k - 1][1]), over = v => mnJoint(M, v, J[k][0], mood.sway[k], Q[k], v < lands.t ? fell(k) : 0).distanceTo(Q[k - 1]) - long;
    let lo = u, hi, a = -long, b;
    do { hi = lo; b = a; a = over(lo -= .5); } while (a < 0 && t - lo < K.every);
    for (let i = 0; i < 4; i++) { const v = lo + (hi - lo) * a / (a - b), c = over(v); if (c < 0) { hi = v; b = c; } else { lo = v; a = c; } }
    over(u = lo + (hi - lo) * a / (a - b));
  }
  let bend = 0;
  for (let k = J.length - 1; k > 0; k--) {
    const node = parts[['body', 'seg1', 'seg2', 'tail'][k - 1]], way = M.ways[k].subVectors(Q[k - 1], Q[k]).normalize(), after = M.ways[k + 1];
    if (after) bend = after.z * way.x - after.x * way.z; // how far it turns left of the part behind it
    up.set(0, 1, 0).addScaledVector(left.set(way.z, 0, -way.x).normalize(), mood.bank * bend);
    up.crossVectors(way, left.crossVectors(up, way).normalize());
    node.position.copy(Q[Math.max(1, k - 1)]);
    // at rest the line from joint to joint is not level: turned back by its slope
    node.quaternion.setFromRotationMatrix(M.m.makeBasis(left, up, way)).multiply(M.q.setFromAxisAngle(up.set(1, 0, 0), Math.atan2(J[k - 1][0] - J[k][0], J[k - 1][1] - J[k][1])));
  }
  for (const side of [1, -1]) {
    const leg = parts[side > 0 ? 'legL' : 'legR'], { body } = parts, rest = up.set(MN_FOOT[0] * side, MN_FOOT[1], MN_FOOT[2]), long = rest.length();
    leg.quaternion.setFromAxisAngle(left.set(1, 0, 0), mood.legs(side)); leg.scale.setScalar(1);
    if (!mood.walk) continue;
    // from its hip to its foot, the leg a little longer or shorter as that takes
    const to = mnFoot(M, n, run, side, left).sub(body.position).applyQuaternion(M.q.copy(body.quaternion).invert()).sub(leg.position), far = to.length();
    leg.quaternion.slerp(M.q.setFromUnitVectors(rest.normalize(), to.normalize()), mood.walk); leg.scale.setScalar(lerp(1, far / long, mood.walk));
  }
}
// ---- what they throw up ----
// Water and dust in the air, foam on the sea: soft little squares turned to the camera or lying on the water, each born at
// its own moment and moved from there by the graphics card, a round's in one mesh -- nothing is moved from here frame by
// frame, and a thousand cost what one does. Lit as the air is: as white as the day's haze, dark by night.
const MN_BITS = 3600;
function mnSquares(air, tint) {
  const g = new THREE.InstancedBufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute([-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, -1, 0, 1, 1, 0, -1, 1, 0], 3));
  [['from', 3], ['push', 4], ['life', 4]].forEach(([name, n]) => g.setAttribute(name, new THREE.InstancedBufferAttribute(new Float32Array(n * MN_BITS), n))); g.instanceCount = 0;
  const m = new THREE.Mesh(g, new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, side: THREE.DoubleSide, uniforms: { clock: { value: 0 }, air: { value: air.color }, thick: { value: air.density }, tint: { value: new THREE.Color(tint) } },
    // push: metres a second, and how much of it shows; life: born, lasts, half its size, its weight -- 1 falls as water does, -1 lies
    vertexShader: '#include <common>\n#include <logdepthbuf_pars_vertex>\nattribute vec3 from; attribute vec4 push, life; uniform float clock; varying vec3 vAt; varying float vShows, vFar;\nvoid main(){\n'
      + 'float age = clock - life.x, q = clamp(age / life.y, 0.0, 1.0), lies = step(life.w, -0.5), drop = step(0.75, life.w), size = life.z * mix(0.5 + 0.5 * q, 0.3 + 0.7 * sqrt(q), lies);\n'
      + 'vec3 fall = vec3(0.0, 9.81 * max(life.w, 0.0), 0.0), at = from + push.xyz * age - 0.5 * fall * age * age + lies * vec3(position.x, 0.0, position.y) * size;\n'
      // a drop is drawn out the way it flies
      + 'vec4 mvPosition = modelViewMatrix * vec4(at, 1.0); vec2 way = (modelViewMatrix * vec4(push.xyz - fall * age, 0.0)).xy; float fast = length(way); vec2 on = fast > 0.1 ? way / fast : vec2(0.0, 1.0);\n'
      + 'mvPosition.xy += (1.0 - lies) * size * (vec2(on.y, -on.x) * position.x + on * position.y * (1.0 + drop * 0.1 * fast));\n'
      + 'vAt = vec3(position.xy, life.x * 7.0 + life.z * 31.0); vFar = -mvPosition.z; vShows = push.w * smoothstep(0.0, 0.05, q) * (1.0 - smoothstep(0.5, 1.0, q) * (1.0 - drop));\n'
      + 'gl_Position = age < 0.0 || age > life.y ? vec4(0.0, 0.0, 2.0, 1.0) : projectionMatrix * mvPosition;\n#include <logdepthbuf_vertex>\n}',
    fragmentShader: '#include <common>\n#include <logdepthbuf_pars_fragment>\nuniform vec3 air, tint; uniform float thick; varying vec3 vAt; varying float vShows, vFar;\nvoid main(){\n'
      + 'float r = length(vAt.xy) + 0.16 * sin(vAt.x * 5.0 + vAt.z) * sin(vAt.y * 5.0 - vAt.z) + 0.1 * sin(vAt.y * 11.0 + vAt.z) * sin(vAt.x * 9.0), a = vShows * (1.0 - smoothstep(0.25, 0.95, r)); if (a < 0.01) discard;\n#include <logdepthbuf_fragment>\n'
      + 'float f = 1.0 - exp(-thick * thick * vFar * vFar); gl_FragColor = vec4(mix(tint * min(air * 1.2 + 0.03, vec3(1.0)), air, f), a);\n}',
  }));
  m.frustumCulled = false; m.renderOrder = 5; return m;
}
// The squares of the round n of a monster, a call of bit() each: where it is born, how it goes, when, how long, how large,
// how heavy and how much of it shows
function mnBits(M, n, bit) {
  const K = MN_ROUNDS[M.kind], t0 = n * K.every, R = mnRoundAt(M, n), r = rng(M.place.seed ^ Math.imul(n, 0x85EBCA6B)), J = MONSTERS[M.kind].joints, long = J[0][1] - J[4][1], sea = M.kind === 'sea', a = [], b = [];
  const times = (k, f) => { for (let i = 0; i < k; i++) f(i); }, falls = (up, h, g = MN_G) => (up + Math.sqrt(up * up + 2 * g * Math.max(h, 0))) / g;
  // as it breaks the surface at c, for as long as all of it passes there: drops, mist that hangs over them, and foam where they fell
  const thrown = c => {
    const passes = Math.min(long / Math.max(c.v, 1), 9), out = 1 + .2 * c.v, first = sea && c.up ? 24 / c.v : 0, born = () => c.t - first + r() ** 1.5 * (passes + first), way = f => { const on = r() * 2 * Math.PI, v = out * f; return [c.x + Math.cos(on) * 8, c.z + Math.sin(on) * 8, Math.cos(on) * v, Math.sin(on) * v]; };
    if (sea) times(800, () => { const far = .1 + .9 * r(), [x, z, vx, vz] = way(far), up = (4 + .36 * c.v + 10 * r()) * (1.1 - .3 * far); bit([x, c.y, z], [vx, up, vz], born(), falls(up, 0), .16 + .5 * r() ** 3, 1, .85); });
    times(sea ? 110 : 80, () => { const [x, z, vx, vz] = way(.6 * r()), up = sea ? 5 + 13 * r() : 2 + 5 * r(), weight = sea ? .55 : .12; bit([x, c.y + 1, z], [vx, up, vz], born(), Math.min(2.8 + 1.8 * r(), falls(up, 1, weight * MN_G)), sea ? 3 + 6 * r() : 4 + 7 * r(), weight, sea ? .34 : .42); });
    if (sea) times(120, () => { const far = r(), [x, z, vx, vz] = way(far), s = .4 + 2.4 * r(); bit([x + vx * s, c.y + .12, z + vz * s], [vx * .15, 0, vz * .15], born() + s, 9 + 7 * r(), 2.5 + 4.5 * r(), -1, .6); });
  };
  R.cross.forEach(thrown);
  if (!sea) { thrown(R.lands); return; }
  // water runs off it all the time it is in the air; u: when its line was there, never in the round after this one
  const [down, up] = R.cross, runs = (from, to) => times(230, () => {
    const u = Math.min(lerp(from, to, r()) - r() * long / K.fast, t0 + K.every - 2 * MN_STEP_S), [x, y, z] = mnAt(M, u, a); mnAt(M, u + MN_STEP_S, b); if (y < 1) return;
    const v = [0, 1, 2].map(i => (b[i] - a[i]) / MN_STEP_S * .8 + (r() - .5) * 3), side = (r() - .5) * 18, f = side / (Math.hypot(v[0], v[2]) || 1);
    bit([x + v[2] * f, y + 3 * r(), z - v[0] * f], v, u + (r() * 30) / K.fast, falls(v[1], y), .12 + .34 * r() ** 2, 1, .7);
  });
  runs(t0, down.t + 3); runs(up.t, t0 + K.every);
  // the foam it leaves where it swims with its back out
  for (let u = down.t + 12; u < up.t - 12; u += .07) {
    if (mnAt(M, u, a)[3] < -28) continue;
    const [x, y, z] = mnBeside(M, u, (r() < .5 ? -1 : 1) * (7 + 9 * r())), [x1, , z1] = mnBeside(M, u, r() < .5 ? -24 : 24); bit([x, y + .12, z], [(x1 - x) * .05, 0, (z1 - z) * .05], u, 7 + 6 * r(), 1.4 + 2.4 * r(), -1, .5);
    if (r() < .25) bit([x, y + .5, z], [0, 2 + 3 * r(), 0], u, 2.2, 1.5 + 2 * r(), .4, .25);
  }
}
// the place on the water or the ground `off` metres aside of where its line is at the time u
function mnBeside(M, u, off) { const [x, y, z, h] = mnAt(M, u, []), [x1, , z1] = mnAt(M, u + MN_STEP_S, []), dx = x1 - x, dz = z1 - z, f = off / (Math.hypot(dx, dz) || 1); return [x + dz * f, y - h, z - dx * f]; }
// both rounds whose squares may still be in the air, each in a mesh of its own, laid out as the round begins
function mnSpray(M) {
  const air = M.place.air || { color: new THREE.Color(0xdfeaf2), density: 0 }, two = [0, 1].map(() => mnSquares(air, M.kind === 'sea' ? 0xffffff : 0xd9b48c));
  const lay = (m, n) => {
    const { from, push, life } = m.geometry.attributes, t0 = n * MN_ROUNDS[M.kind].every; let i = 0;
    mnBits(M, n, (at, v, born, lasts, size, weight, shows) => { if (i === MN_BITS) return; from.set(at, 3 * i); push.set([...v, shows], 4 * i); life.set([born - t0, lasts, size, weight], 4 * i++); });
    [from, push, life].forEach(x => { x.needsUpdate = true; }); m.geometry.instanceCount = i; m.userData.round = n;
  };
  return { meshes: two, anew() { two.forEach(m => { m.userData.round = null; }); }, tick(t) { const { every } = MN_ROUNDS[M.kind], n = Math.floor(t / every); [n - 1, n].forEach(k => { const m = two[((k % 2) + 2) % 2]; if (m.userData.round !== k) lay(m, k); m.material.uniforms.clock.value = t - k * every; m.material.uniforms.thick.value = air.density; }); } };
}
// The clods of earth the land one throws up as it digs in, bursts out and lands, and the heaps that rise over its burrow as
// it tunnels and sink a minute later: by the time alone, as itself
const MN_CLODS = 140, MN_HEAP_S = .75, MN_HEAPS = 90;
function mnEarth(M, mats) {
  const r = rng(M.place.seed), dice = Array.from({ length: MN_CLODS }, () => [r(), r(), r(), r()]), J = MONSTERS.land.joints, long = J[0][1] - J[4][1], a = [];
  const many = (n, build) => { const im = new THREE.InstancedMesh(fairyModel(build)[0].lit, mats.inst, n); im.frustumCulled = false; im.count = 0; return im; };
  // an uneven lump of earth a metre in radius, in facets, darker where it was under the ground
  const lump = (n, rows) => k => k.skin(mnOutward(Array.from({ length: rows + 1 }, (_, i) => Array.from({ length: n }, (_, j) => {
    const up = Math.PI * i / rows, on = 2 * Math.PI * (j + i / 2) / n, q = i % rows ? .75 + .4 * r() : .9; return [q * Math.sin(up) * Math.cos(on), -q * Math.cos(up), q * Math.sin(up) * Math.sin(on), 2 * r()];
  }))), [0x6b4a2c, 0x8a6238, 0xa4784f], true);
  const clods = many(3 * MN_CLODS, lump(5, 3)), heaps = many(MN_HEAPS, lump(9, 6));
  const lay = (im, x, y, z, wide, tall, turn) => { if (im.count < im.instanceMatrix.count) im.setMatrixAt(im.count++, M.m.makeRotationY(turn).scale(M.v[0].set(wide, tall, wide)).setPosition(x, y, z)); };
  const thrown = (t, c) => t > c.t && t < c.t + 15 && dice.forEach(([when, up, far, side]) => {
    const q = t - c.t - when * Math.min(long / c.v, 9), on = side * 2 * Math.PI, fast = 4 + .3 * c.v + 9 * up; if (q < 0 || q > 2 * fast / MN_G) return;
    const out = 8 + (1 + .2 * c.v) * (.2 + far) * q, wide = .4 + 1.8 * (1 - far) ** 2; lay(clods, c.x + Math.cos(on) * out, c.y + fast * q - MN_G / 2 * q * q, c.z + Math.sin(on) * out, wide, wide, on + 2 * q);
  });
  // a round's heaps, reckoned once: beside the monster while its back is still out, over it once it is deep; u: when it passes them
  const burrow = ({ cross: [down, up] }) => Array.from({ length: Math.ceil((up.t - down.t) / MN_HEAP_S) }, (_, k) => {
    const u = down.t + k * MN_HEAP_S, [, , wide, tall] = dice[k % MN_CLODS], [x, y, z] = mnBeside(M, u, (k % 2 ? 1 : -1) * lerp(14, 2.5, clamp(-mnAt(M, u, a)[3] / 26, 0, 1)));
    return { u, x, y: y - .3, z, wide: 6 + 3 * wide, tall: 3 + 3 * tall };
  });
  return {
    meshes: [clods, heaps],
    tick(t) {
      const n = Math.floor(t / MN_ROUNDS.land.every); clods.count = heaps.count = 0;
      for (const R of [mnRoundAt(M, n - 1), mnRoundAt(M, n)]) {
        [...R.cross, R.lands].forEach(c => thrown(t, c));
        for (const h of R.heaps ??= burrow(R)) { const up = clamp((t - h.u + .4) / 1.5, 0, 1) * clamp((h.u + 62 - t) / 8, 0, 1); if (up) lay(heaps, h.x, h.y, h.z, h.wide, h.tall * up, h.u); }
      }
      clods.instanceMatrix.needsUpdate = heaps.instanceMatrix.needsUpdate = true;
    },
  };
}
// a monster at large in a place (above): its userData.tick(t) puts it where it is at the time t, seconds of the ride's day
function monsterAtLarge(kind, place, mats) {
  const g = monsterFigure(kind, mats), some = n => Array.from({ length: n }, () => new THREE.Vector3()), many = MONSTERS[kind].joints.length;
  // ways: from each joint to the one before it; a, b, v, m, q: room to reckon in
  const M = { kind, place, now: 0, rounds: new Map(), leaps: new Map(), joints: some(many), ways: some(many), a: [], b: [], v: some(3), m: new THREE.Matrix4(), q: new THREE.Quaternion() };
  const stirs = [mnSpray(M), ...(kind === 'land' ? [mnEarth(M, mats)] : [])]; stirs.forEach(s => g.add(...s.meshes));
  g.userData.monster = M;
  // a ride begun on the map of the one before: a leap chosen near that one's rider, alone on it, is not where this one's others see it
  M.anew = () => { M.rounds.clear(); M.leaps.clear(); stirs[0].anew(); };
  g.userData.tick = t => { M.now = t; mnPose(M, g.userData.parts, t); stirs.forEach(s => s.tick(t)); };
  return g;
}
