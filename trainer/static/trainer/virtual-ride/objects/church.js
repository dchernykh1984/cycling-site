'use strict';
/* A village church as Cyprus's stand: one shape for them all, each by its data, in metres. Its nave lies along x with the
   altar at +x, so lm.rot is pi / 2 less the altar's bearing; +z is then on the right as one faces the altar.
     size [long, wide], h     its walls and their eaves' height; up: the ridge's over the eaves (CHURCH_PITCH unless given)
     c, roof, trim, glass, wood   the walls', the tiles', the windows' frames' and columns', the panes' and the door's colours
     stones [[c, ...], joint] its walls to their eaves of bare stones of these colours, and their joints'
     vault                    true: a barrel of the walls' stone in place of a gable of tiles; "tiles": that barrel under tiles,
                              with lm.band, a band of its own colour, round its gables
     nave [wide, h]           a higher nave between low aisles: size and h are then the aisles'
     cross [long, h, out, up, pane]          arms across it, so wide along the nave, reaching out past its walls, a window
                              `pane` metres wide in the end of each (.8 unless given)
     annex long               its west end so long, under tiles where the rest is a vault, a little lower
     dome { r, h, up, sides, c, wall }      a drum of `sides` (round unless given) up to h with a dome over it
     apse [r, h, up, sides]   the altar's half round at the east end under a roof of its own
     porch [wide, deep, h, up]              arches on columns before the door, under a gable of tiles; with no `up` three
                              pointed arches and one at each side under a flat roof, its edge of the band's colour
     south [[x, y, w, h, c, steps], ...]    what its south wall has, flat-topped: a door with so many steps before it, a
                              window (c its frame's colour, its panes the glass), a plaque
     canopy deep              a flat roof on thin posts along the south wall
     front [wide, out, h, up]               the middle of its west end standing out before the rest under a higher gable, two
                              niches one over the other on either side of it
     bells { w, top, arches, x }            a wall with arches for the bells over the ridge at x (the west end unless given)
     tower { at: [x, z], w, h, tiers, open, cap, c, roof, clock }  a square bell tower, its `open` top tiers arched
                              through, its cap a "dome" or a "pyramid" of its own tiles
     windows n                arched windows to a side, "pairs": true: two narrow ones in place of each; door "s", "n" or "w": the wall its door is in
     piers n                  flat buttresses to a side
     terrace [out, c]         a floor `out` metres wider than its walls, on the slope it stands on
     yard { pts: [[x, z], ...], c, bands: [pts, ...], ink }  its paved yard, laid level on the slope, and the bands laid in it */
const CHURCH_PITCH = .5, CHURCH_EAVES_M = .4, CHURCH_TILE_M = .2, CHURCH_TRIM = '#f0ece2', CHURCH_GLASS = '#33292a', CHURCH_YARD_M = .12, CHURCH_YARD_STEP_M = 4, CHURCH_BANK = .4, CHURCH_CANOPY = '#c9c3b4', CHURCH_BAND_M = .3, CHURCH_PORCH_M = .38, CHURCH_STEP = [.17, .3]; // a step's height and depth
// half a turn from the right to the left over (x, y), r across and up high
const churchArc = (r, up, y, x = 0, n = 6) => Array.from({ length: n + 1 }, (_, i) => [x + r * Math.cos(Math.PI * i / n), y + up * Math.sin(Math.PI * i / n)]);
// a place of its own frame on the route's metres
const churchPlace = (lm, x, z) => { const c = Math.cos(lm.rot || 0), s = Math.sin(lm.rot || 0); return [lm.x + x * c + z * s, lm.z - x * s + z * c]; };
addObject('church', (G, lm, T, { figure, stone, land, sink }) => {
  const [L, W] = lm.size, H = lm.h, low = -sink - .3, wall = lm.c, tile = lm.roof || wall, trim = lm.trim || CHURCH_TRIM, glass = lm.glass || CHURCH_GLASS, E = CHURCH_EAVES_M, t = CHURCH_TILE_M;
  // the land's cells are tens of metres across: where they come up under its yard for all its pad, all of it stands higher
  if (lm.yard) {
    const edge = along([...lm.yard.pts, lm.yard.pts[0]].map(([x, z]) => ({ x, z })), CHURCH_YARD_STEP_M);
    G.position.y = Math.max(G.position.y, ...[0, .25, .5, .75, 1].flatMap(f => edge.map(p => land(...churchPlace(lm, p.x * f, p.z * f)))));
  }
  if (lm.stones) stone(L + .04, H + sink, W + .04, ...lm.stones, 0, -sink, 0);
  figure(k => {
    const quarter = Math.PI / 2;
    // walls and their roof over them, drawn out `long`: along z, turned ry
    const body = (x, z, long, w, h, up, ry, vault) => {
      const p = up / (w / 2), e = h - E * p;
      k.slab([[-w / 2, low], [w / 2, low], ...(vault ? churchArc(w / 2, up, h, 0, 8) : [[w / 2, h], [0, h + up], [-w / 2, h]])], long, wall, x, 0, z, ry);
      const shell = (over, under, deep, c, at) => k.slab([...churchArc(w / 2 + over, up + over, h, 0, 10), ...churchArc(w / 2 - under, up - under, h, 0, 10).reverse()], deep, c, x + Math.sin(ry) * at, 0, z + Math.cos(ry) * at, ry);
      if (vault === 'tiles') { shell(t, 0, long - .2, tile, 0); [-1, 1].forEach(s => shell(.22, .12, CHURCH_BAND_M, lm.band, s * long / 2)); }
      if (!vault) k.slab([[-w / 2 - E, e], [0, h + up], [w / 2 + E, e], [w / 2 + E, e + t], [0, h + up + t], [-w / 2 - E, e + t]], long + 2 * E, tile, x, 0, z, ry);
    };
    const cross = (x, y, z, s = 1) => { k.box(.12 * s, s, .12 * s, trim, x, y, z); k.box(.12 * s, .12 * s, .62 * s, trim, x, y + .55 * s, z); };
    // an arched opening w wide and h tall over y, its frame round it, on a wall that looks along ry
    const pane = (x, y, z, w, h, ry, c = glass) => {
      const out = (d, g, col) => k.slab([[-w / 2 - g, y - g], [w / 2 + g, y - g], ...churchArc(w / 2 + g, w / 2 + g, y + h - w / 2, 0, 4)], 0, col, x + Math.sin(ry) * d, 0, z + Math.cos(ry) * d, ry);
      out(.04, .16, trim); out(.07, 0, c);
    };
    const pitch = w => w / 2 * CHURCH_PITCH;
    // the nave, its aisles leaning on it
    const [nw, nh] = lm.nave || [W, H], up = lm.up ?? pitch(nw), ridge = nh + up, west = lm.annex || 0;
    if (lm.nave) {
      const lean = (W - nw) / 2, top = H + lean * CHURCH_PITCH * .7, p = (top - H) / lean;
      k.slab([[-W / 2, low], [W / 2, low], [W / 2, H], [nw / 2, top], [-nw / 2, top], [-W / 2, H]], L, wall, 0, 0, 0, quarter);
      [-1, 1].forEach(s => k.slab([[s * nw / 2, top], [s * (W / 2 + E), H - E * p], [s * (W / 2 + E), H - E * p + t], [s * nw / 2, top + t]], L + 2 * E, tile, 0, 0, 0, quarter));
    }
    body(west / 2, 0, L - west, nw, nh, up, quarter, lm.vault);
    if (west) body(west / 2 - L / 2, 0, west, nw, nh - .5, up, quarter);
    if (lm.cross) { const [long, h, out, rise, wide = .8] = lm.cross; body(0, 0, W + 2 * out, long, h, rise ?? pitch(long), 0, lm.vault); [-1, 1].forEach(s => pane(0, h - 1.4 - (wide - .8) * .7, s * (W / 2 + out), wide, 1.4 + wide / 2, s > 0 ? 0 : Math.PI)); }
    const front = lm.cross ? W / 2 + lm.cross[2] : W / 2;
    // a dome on its drum, a window in each of its eight sides
    if (lm.dome) {
      const { r, h, up: rise, sides = 0, c = tile } = lm.dome, seg = sides || 16;
      k.cyl(r, r, h - H, lm.dome.wall || wall, 0, H, 0, seg);
      for (let i = 0; i < 8; i++) { const a = (i + .5) * Math.PI / 4, d = r * Math.cos(Math.PI / seg); pane(Math.sin(a) * d, h - 1.7, Math.cos(a) * d, r * .2, 1.1, a); }
      k.lathe([[r + .25, h - .1], ...[0, 1, 2, 3, 4].map(i => [(r + .25) * Math.cos(i * Math.PI / 8), h + rise * Math.sin(i * Math.PI / 8)])], c, 0, 0, 0, seg);
      cross(0, h + rise, 0);
    }
    if (lm.apse) {
      const [r, h, rise, sides] = lm.apse, seg = sides ? sides * 2 : 14;
      k.cyl(r, r, h - low, wall, L / 2, low, 0, seg);
      k.lathe(sides ? [[r + .25, h], [0, h + rise]] : [0, 1, 2, 3, 4].map(i => [(r + .2) * Math.cos(i * Math.PI / 8), h + rise * Math.sin(i * Math.PI / 8)]), lm.vault && !lm.roof ? wall : tile, L / 2, 0, 0, seg);
      pane(L / 2 + r * Math.cos(Math.PI / seg), h * .4, 0, .5, 1.3, quarter);
    }
    // windows along each side, none where an arm, the porch or the door is; small ones in the higher nave's walls
    const doorAt = { s: 1, n: -1 }[lm.door], n = lm.windows || 0;
    for (let i = 0; i < n; i++) for (const s of [-1, 1]) {
      const x = -L / 2 + L * (i + .5) / n, ry = s > 0 ? 0 : Math.PI;
      if (doorAt === s && Math.abs(x) < 1.2) continue;
      for (const a of lm.pairs ? [-.45, .45] : [0]) pane(x + a, H * .36, s * W / 2, lm.pairs ? .45 : .7, Math.min(1.9, H * .42), ry);
      if (lm.nave) pane(x, nh - 1.1, s * nw / 2, .45, .8, ry);
    }
    for (let i = 0; i < (lm.piers || 0); i++) [-1, 1].forEach(s => k.box(.9, H - .5 - low, .7, wall, -L / 2 + L * (i + .5) / lm.piers, low, s * W / 2));
    const dw = Math.min(1.5, W * .2), dh = Math.min(2.7, H * .7);
    if (lm.front) {
      const [w, out, h, rise] = lm.front, x = -L / 2 - out;
      k.slab([[-w / 2, low], [w / 2, low], [w / 2, h], [0, h + rise], [-w / 2, h]], out + .6, wall, x + (out + .6) / 2, 0, 0, -quarter);
      k.slab([[-w / 2 - .15, h - .1], [0, h + rise], [w / 2 + .15, h - .1], [w / 2 + .15, h + .15], [0, h + rise + .25], [-w / 2 - .15, h + .15]], out + .9, CHURCH_TRIM, x + (out + .6) / 2, 0, 0, -quarter);
      pane(x, .1, 0, 1.9, 3.3, -quarter, lm.wood || glass); pane(x, 4, 0, .8, 1.5, -quarter); pane(x, h + .2, 0, .5, .5, -quarter);
      for (const s of [-1, 1]) for (const y of [1, H * .62]) pane(-L / 2, y, s * (W + w) / 4, .6, 1.3, -quarter, wall);
    } else {
      if (doorAt) pane(0, .1, doorAt * front, dw, dh, doorAt > 0 ? 0 : Math.PI, lm.wood || glass); else pane(-L / 2, .1, 0, dw, dh, -quarter, lm.wood || glass);
      if (lm.vault === 'tiles') k.box(.04, .45, .32, glass, -L / 2 - .02, nh + up * .5, 0); else pane(-L / 2, nh + up * .1, 0, .6, 1, -quarter);
    }
    (lm.south || []).forEach(([x, y, w, h, c, steps]) => {
      k.box(w, h, .08, c, x, y, W / 2);
      if (steps) for (let i = 0; i < steps; i++) k.box(w + .5, y - i * CHURCH_STEP[0] - low, (i + 1) * CHURCH_STEP[1] + .5, CHURCH_CANOPY, x, low, W / 2 + ((i + 1) * CHURCH_STEP[1] + .5) / 2);
      else if (c === lm.band) for (const [u, v] of [[-1, 0], [-1, 1], [-1, 2], [1, 0], [1, 1], [1, 2]]) k.box(w / 2 - .09, h / 3 - .08, .03, glass, x + u * w / 4, y + .05 + v * (h / 3 - .005), W / 2 + .04);
    });
    // the porch's arches: three, the middle one wider
    if (lm.porch && !lm.porch[3]) { // three arches abreast and one to a side, pointed, in walls of its own under a flat roof
      const [w, deep, h] = lm.porch, x = -L / 2 - deep, T = CHURCH_PORCH_M, top = h - .25;
      const arched = (wide, n) => { const r = wide / n / 2 - T / 2; return [[-wide / 2, top], [-wide / 2, low], ...Array.from({ length: n }, (_, i) => { const c = -wide / 2 + wide * (i + .5) / n; return [[c - r, low], ...churchArc(r, r * 1.35, top - .3 - r * 1.35, c, 8).reverse(), [c + r, low]]; }).flat(), [wide / 2, low], [wide / 2, top]]; };
      k.slab(arched(w, 3), T, wall, x + T / 2, 0, 0, -quarter);
      [-1, 1].forEach(s => k.slab(arched(deep - T, 1), T, wall, x + T + (deep - T) / 2, 0, s * (w / 2 - T / 2)));
      k.box(deep + .3, .25, w + .36, lm.band, x + deep / 2 - .1, top, 0); k.box(deep, .04, w, CHURCH_CANOPY, x + deep / 2, h, 0);
      k.box(deep, .1 - low, w, CHURCH_CANOPY, x + deep / 2, low, 0);
    } else if (lm.porch) {
      const [w, deep, h, rise] = lm.porch, ry = doorAt ? (doorAt > 0 ? 0 : Math.PI) : -quarter, from = doorAt ? front : L / 2, sin = Math.sin(ry), cos = Math.cos(ry);
      const at = (a, d) => [a * cos + d * sin, -a * sin + d * cos], big = w * .21, small = w * .125, foot = h - big - .35;
      const arches = [[-w / 2 + small + .2, small], [0, big], [w / 2 - small - .2, small]], [fx, fz] = at(0, from + deep), [mx, mz] = at(0, from + deep / 2);
      k.slab([[-w / 2, h], [-w / 2, foot], ...arches.flatMap(([c, r]) => churchArc(r, r, foot, c).reverse()), [w / 2, foot], [w / 2, h], [0, h + rise]], .35, wall, fx, 0, fz, ry);
      const p = rise / (w / 2), e = h - .3 * p;
      k.slab([[-w / 2 - .3, e], [0, h + rise], [w / 2 + .3, e], [w / 2 + .3, e + t], [0, h + rise + t], [-w / 2 - .3, e + t]], deep + .6, tile, mx, 0, mz, ry);
      [-w / 2 + .15, -big - .12, big + .12, w / 2 - .15].forEach(a => { const [x, z1] = at(a, from + deep); k.cyl(.2, .17, foot - low, trim, x, low, z1, 8); });
      [-1, 1].forEach(s => { const [x, z1] = at(s * (w / 2 - .15), from + deep / 2); k.box(.3, h - foot, deep, wall, x, foot, z1, ry); });
    }
    if (lm.canopy) {
      const z = W / 2 + lm.canopy / 2, y = H + up * .55;
      k.box(L + .8, .1, lm.canopy + .4, CHURCH_CANOPY, 0, y, z, 0, .06);
      [-1, 0, 1].forEach(i => k.cyl(.04, .04, y - low, '#8f979b', i * (L / 2 - .1), low, W / 2 + lm.canopy, 5));
    }
    // the wall the bells hang in: the sky seen through its arches
    if (lm.bells) {
      const { w, top, arches = 1, x = -L / 2 + .3 } = lm.bells, from = ridge - 1.2, each = w / arches, r = each * .3, foot = top - each * .55 - (top - from) * .5;
      k.slab([[-w / 2, from], [w / 2, from], [w / 2, top - w * .28], [0, top], [-w / 2, top - w * .28]], .5, wall, x, 0, 0, quarter, 0, 0,
        Array.from({ length: arches }, (_, i) => { const c = -w / 2 + each * (i + .5); return [[c - r, foot], [c + r, foot], ...churchArc(r, r, top - w * .28 - r - .25, c)]; }));
      for (let i = 0; i < arches; i++) k.cone(.24, .5, '#4a4238', x, foot + .35, w / 2 - each * (i + .5), 6);
      cross(x, top, 0, .7);
    }
    if (lm.tower) {
      const { at: [x, z], w, h, tiers = 3, open = 1, cap = 'dome', c = wall, clock } = lm.tower, each = h / tiers, sides = [0, 1, 2, 3].map(i => i * quarter);
      for (let i = 0; i < tiers; i++) {
        const y = i * each, half = w / 2, r = w * .24, sill = y + each * .22;
        if (i < tiers - open) { k.box(w, each - (i ? 0 : low), w, c, x, i ? y : low, z); sides.forEach(ry => pane(x + Math.sin(ry) * half, sill, z + Math.cos(ry) * half, r * 1.3, each * .5, ry)); }
        else {
          const hole = [[-r, sill], [r, sill], ...churchArc(r, r, y + each * .8 - r)];
          sides.forEach(ry => k.slab([[-half, y], [half, y], [half, y + each], [-half, y + each]], .3, c, x + Math.sin(ry) * (half - .15), 0, z + Math.cos(ry) * (half - .15), ry, 0, 0, [hole]));
          k.cone(r * .8, r * 1.5, '#8d8a80', x, y + each * .42, z, 8);
        }
        k.box(w + .3, .18, w + .3, c, x, y + each - .18, z); // the course between two tiers
      }
      if (clock) sides.forEach(ry => { for (const [r, col, d] of [[w * .2, '#2a2a2a', .05], [w * .165, '#f4f4f0', .08]]) k.slab(Array.from({ length: 10 }, (_, i) => [r * Math.cos(i * Math.PI / 5), r * Math.sin(i * Math.PI / 5)]), 0, col, x + Math.sin(ry) * (w / 2 + d), h - w * .28, z + Math.cos(ry) * (w / 2 + d), ry); });
      const high = cap === 'dome' ? w * .42 : w * .3, over = lm.tower.roof || tile;
      if (cap === 'dome') k.lathe([0, 1, 2, 3].map(i => [(w * .62) * Math.cos(i * Math.PI / 6), h + high * Math.sin(i * Math.PI / 6)]), over, x, 0, z, 8);
      else k.cyl(w * .85, 0, high, over, 0, h, 0, 4).rotateY(Math.PI / 4).translate(x, 0, z);
      cross(x, h + high, z);
    }
    // what it stands on: a terrace on a slope; a yard of paving
    if (lm.terrace) { const [out, c] = lm.terrace; k.box(L + 2 * out, .1 - low, W + 2 * out, c, 0, low, 0); }
    if (lm.yard) {
      const lie = (pts, y, d, c) => k.slab(pts.map(([x, z]) => [x, -z]), d, c, 0, y - d / 2, 0, 0, -quarter);
      lie(lm.yard.pts, CHURCH_YARD_M, CHURCH_YARD_M - low, lm.yard.c);
      (lm.yard.bands || []).forEach(pts => lie(pts, CHURCH_YARD_M + .02, 0, lm.yard.ink));
    }
  });
}, (lm, T) => {
  // the slope cut down to its yard's level along the yard's edge (a pad with a shore, js/world.js): laid level under it
  // alone, the land came up through the paving on the uphill side
  if (!lm.yard) return null;
  const level = lm.ele != null ? lm.ele : terrainH(T, lm.x, lm.z) + .4;
  return { ring: lm.yard.pts.map(([x, z]) => churchPlace(lm, x, z)), y: level - 4, level, slope: CHURCH_BANK, margin: 4 };
});
