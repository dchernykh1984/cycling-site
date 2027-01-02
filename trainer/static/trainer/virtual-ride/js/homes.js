'use strict';
/* ---------------- A village's houses and a farm's greenhouses ---------------- */
// js/osm.js draws a building as a block under one pattern of windows, a floor every three metres from the sea up
// (js/render.js): a village's low house had its windows cut by its roof. One of "kind": "home" (js/maps.js), or "stone", its
// walls of blocks with their joints seen, has its own on each floor, and a door, as pictures set on its walls; a slab out over
// the walls for a roof, or tiles pitched where "roof" gives their colour; by the road a porch or a balcony before its front; on
// a flat roof the sun's water heaters, as Cyprus's stand. A "greenhouse" is its bays of film side by side, "bows" one with no
// film over them; a "ruin" the walls left of a house without its roof. What a house has goes by its place: it is the same on
// every route and every day. Each cell of a route (js/roadside.js inCells) has one mesh to a kind of thing, the small ones instanced.
const HOME_FLOOR_M = 3, HOME_UP_M = .35, HOME_BAY_M = 3.1, HOME_SHED_M2 = 25, HOME_SLAB = { out: .45, thick: .28 }; // HOME_UP_M: its floor over its ground
const HOME_PORCH_M = 90, HOME_HEATER_M = 250, HOME_HEATER_IN_M = .9; // none of them on a house farther from the road; a heater whole on its roof
const HOME_STEP_M = .9; // no door higher over the ground before it, where the land goes down there: a window
const HOME_WALLS = ['#e9e6de', '#e9e6de', '#e9e6de', '#e5decd', '#e5decd', '#ddd0b8', '#d9bfae'], HOME_PLINTH = '#b5ad9e', HOME_TOP = '#c4c0b5', HOME_WHITE = '#ece8df';
// what is set on its walls: metres wide, tall and over the floor, and its picture, HOME_PX to a metre
const HOME_PX = 60;
function homePane(g, x, y, w, h, leaves) { // panes in a white frame, the sky in their upper part
  const sky = g.createLinearGradient(0, y, 0, y + h); sky.addColorStop(0, '#71899a'); sky.addColorStop(1, '#2c363d');
  g.fillStyle = '#f1eee6'; g.fillRect(x, y, w, h); g.fillStyle = sky;
  for (let k = 0; k < leaves; k++) g.fillRect(x + 5 + k * (w - 5) / leaves, y + 5, (w - 5) / leaves - 5, h - 10);
}
function homeSlats(g, x, y, w, h, c = '#75523a') { // a shutter's or a door's wood
  g.fillStyle = c; g.fillRect(x, y, w, h); g.fillStyle = 'rgba(0,0,0,.28)';
  for (let k = y + 6; k < y + h - 4; k += 6) g.fillRect(x + 4, k, w - 8, 2);
}
const HOME_OPENINGS = {
  pane: [1.3, 1.3, .95, (g, w, h) => homePane(g, 0, 0, w, h, 2)], // it and "glass" the app lights at night (desktop/page/windows.js)
  shut: [2.3, 1.3, .95, (g, w, h) => { homePane(g, w / 4, 0, w / 2, h, 2); homeSlats(g, 0, 0, w / 4, h); homeSlats(g, w * .75, 0, w / 4, h); }],
  glass: [1.8, 2.2, 0, (g, w, h) => homePane(g, 0, 0, w, h, 2)],
  door: [1.05, 2.2, 0, (g, w, h) => { homeSlats(g, 0, 0, w, h, '#6b452c'); homePane(g, 6, 5, w - 12, h * .2, 1); }],
};
// a pale wall in its own shade is lit by the bright ground round it, which the sky's light alone leaves out: white houses stood
// dark grey at noon, and a greenhouse's film, which lets the day through, black
const HOME_BOUNCE = 1.6, FILM_BOUNCE = 2.2;
const bounced = (mat, times) => { mat.onBeforeCompile = s => { s.fragmentShader = s.fragmentShader.replace('#include <lights_fragment_end>', `#include <lights_fragment_end>\n reflectedLight.indirectDiffuse *= ${times.toFixed(1)};`); }; mat.customProgramCacheKey = () => 'bounced' + times; return mat; };
function homeLooks() {
  const flat = more => new THREE.MeshLambertMaterial(more), openings = {};
  for (const [k, [w, h, up, draw]] of Object.entries(HOME_OPENINGS)) {
    const geo = new THREE.PlaneGeometry(w, h); geo.translate(0, up + h / 2, .03);
    openings[k] = [geo, bounced(flat({ map: canvasTex(w * HOME_PX, h * HOME_PX, draw) }), HOME_BOUNCE)];
  }
  const hoops = canvasTex(64, 8, (g, w, h) => { g.fillStyle = '#fff'; g.fillRect(0, 0, w, h); g.fillStyle = '#b9c0ba'; g.fillRect(0, 0, 3, h); }); hoops.wrapS = THREE.RepeatWrapping;
  // a dark panel leaning to the south, which is +z, and a white barrel over its upper edge
  const heater = fairyModel(k => { k.box(1.9, .07, 1.5, '#2b3440', 0, .55, .1, 0, .65); k.cyl(.27, .27, 1.7, '#f2f0ea', .85, 1.25, -.6, 8, 0, Math.PI / 2); [-.8, .8].forEach(x => k.box(.06, 1.1, .06, '#9aa0a2', x, 0, -.6)); })[0].lit;
  const cube = new THREE.BoxGeometry(1, 1, 1); cube.translate(0, .5, 0);
  return { openings, walls: bounced(flat({ vertexColors: true }), HOME_BOUNCE), stones: bounced(flat({ vertexColors: true, map: WALL_FACES.ashlar() }), HOME_BOUNCE), tiles: flat({ vertexColors: true, side: THREE.DoubleSide }), film: bounced(flat({ vertexColors: true, map: hoops }), FILM_BOUNCE), heaters: [heater, flat({ vertexColors: true })], boxes: [cube, bounced(flat({}), HOME_BOUNCE)] };
}
// the points of one mesh, a material's: position, normal, colour and, where its picture needs them, its places there
const laidBin = () => ({ P: [], N: [], C: [], U: [] });
function laid(bin, mat, name) {
  const g = new THREE.BufferGeometry(), m = new THREE.Mesh(g, mat); m.name = name;
  [['position', 'P', 3], ['normal', 'N', 3], ['color', 'C', 3], ['uv', 'U', 2]].forEach(([k, of, n]) => { if (bin[of].length) g.setAttribute(k, new THREE.Float32BufferAttribute(bin[of], n)); });
  return m;
}
// homes: js/osm.js's, each with its ring so turned that its walls' ways out are wallsOut(ring, -1); onPaved(x, z, m): within m
// metres of the road or its pavement; onLane(x, z, m): of a road round it
function addHomes(cell, T, homes, ground, looks, onPaved, onLane) {
  const walls = laidBin(), stones = laidBin(), film = laidBin(), tiles = laidBin(), things = { heaters: [], boxes: [], ...Object.fromEntries(Object.keys(HOME_OPENINGS).map(k => [k, []])) }, c = new THREE.Color(), o = {};
  const tri = (bin, n, colour, ...pts) => { c.set(colour); pts.forEach(p => { bin.P.push(...p); bin.N.push(...n); bin.C.push(c.r, c.g, c.b); }); };
  const quad = (bin, n, colour, a, b, d, e) => tri(bin, n, colour, a, b, d, a, d, e); // round its face, seen from n
  const stand = (p, q, low, high, n, colour, bin = walls) => quad(bin, [n[0], 0, n[1]], colour, [p[0], low, p[1]], [q[0], low, q[1]], [q[0], high, q[1]], [p[0], high, p[1]]);
  const level = (ring, y, colour) => THREE.ShapeUtils.triangulateShape(ring.map(p => new THREE.Vector2(p[0], p[1])), []).forEach(t => {
    const [a, b, d] = t.map(i => ring[i]), turn = (b[0] - a[0]) * (d[1] - a[1]) - (b[1] - a[1]) * (d[0] - a[0]) > 0;
    tri(walls, [0, 1, 0], colour, ...(turn ? [a, d, b] : [a, b, d]).map(p => [p[0], y, p[1]]));
  });
  const canopies = homes.filter(b => b.kind === 'canopy'), ruins = homes.filter(b => b.kind === 'ruin');
  if (canopies.length) { const m = new THREE.Mesh(fairyModel(k => canopies.forEach(b => layCanopy(k, b, ground)))[0].lit, looks.walls); m.name = 'canopies'; cell.add(m); }
  if (ruins.length) cell.add(ruinFigure(k => ruins.forEach(b => layRuin(k, b, ground))));
  homes.forEach(b => {
    if (b.kind === 'ruin' || b.kind === 'canopy') return;
    const R = b.ring, n = R.length, next = i => R[(i + 1) % n], out = wallsOut(R, -1), own = k => hash2(b.cx + k * 1.7, b.cz - k * 2.3), way = routeNearest(T, b.cx, b.cz);
    const mid = ground(b.cx, b.cz), base = Math.min(mid, footOf(R, ground)) - 1;
    if (b.kind === 'greenhouse' || b.kind === 'bows') { layFilm(film, boxRound(R), mid, base, b.h, tri, quad, b.kind === 'bows'); return; }
    const shed = b.area < HOME_SHED_M2, floor = mid + (shed ? .1 : HOME_UP_M), top = mid + b.h, floors = Math.max(1, Math.round((b.h - HOME_UP_M) / HOME_FLOOR_M));
    const wall = b.c != null ? b.c : HOME_WALLS[Math.floor(own(1) * HOME_WALLS.length)], len = i => Math.hypot(next(i)[0] - R[i][0], next(i)[1] - R[i][1]);
    R.forEach((p, i) => {
      stand(p, next(i), base, floor, out[i], HOME_PLINTH); stand(p, next(i), floor, top, out[i], wall, b.kind === 'stone' ? stones : walls);
      if (b.kind === 'stone') { const u = len(i) / FACE_M, [v, w] = [floor / FACE_M, top / FACE_M]; stones.U.push(0, v, u, v, u, w, 0, v, u, w, 0, w); }
    });
    // a gable is of its wall, its blocks and its light
    if (!b.roof || !pitchedRoof(R, b.area, top, (p, k) => {
      const up = gableWall(k), bin = !up ? tiles : b.kind === 'stone' ? stones : walls; bin.P.push(...p); bin.N.push(...k); c.set(up ? wall : b.roof); bin.C.push(c.r, c.g, c.b);
      if (bin === stones) stones.U.push((p[0] * k[2] - p[2] * k[0]) / FACE_M, p[1] / FACE_M);
    })) {
      const edge = grownBy(R, out, shed ? .1 : HOME_SLAB.out), high = top + (shed ? .1 : HOME_SLAB.thick), at = (p, y) => [p[0], y, p[1]];
      level(edge, high, b.roof || HOME_TOP);
      edge.forEach((p, i) => { const q = edge[(i + 1) % n]; stand(p, q, top, high, out[i], HOME_WHITE); quad(walls, [0, -1, 0], HOME_WHITE, at(p, top), at(R[i], top), at(next(i), top), at(q, top)); });
      if (!shed && way.d < HOME_HEATER_M) for (let k = 0; k < (b.area > 110 ? 2 : 1); k++) { const p = R[Math.floor(own(20 + k) * n)], f = .35 + .2 * own(30 + k), x = b.cx + (p[0] - b.cx) * f, z = b.cz + (p[1] - b.cz) * f; if (insideRing(R, x, z) && ringGap(R, x, z) > HOME_HEATER_IN_M) things.heaters.push([x, high, z, 0]); } // the middle of a house with a wing is not on its roof
    }
    // its front: the long wall that looks to the road
    sampleAt(T, way.s, o); const to = Math.hypot(o.x - b.cx, o.z - b.cz) || 1, looksOn = i => len(i) * (.3 + Math.max(0, (out[i][0] * (o.x - b.cx) + out[i][1] * (o.z - b.cz)) / to));
    const front = R.reduce((best, _, i) => (looksOn(i) > looksOn(best) ? i : best), 0), bays = i => Math.max(1, Math.floor(len(i) / HOME_BAY_M)), doorAt = Math.floor(own(3) * bays(front));
    R.forEach((p, i) => {
      const m = bays(i), q = next(i), turn = Math.atan2(out[i][0], out[i][1]), room = len(i) / m - .3;
      for (let f = 0; f < floors; f++) for (let k = 0; k < m; k++) {
        const r = hash2(b.cx + i * 7 + k * 1.7, b.cz + f * 3.1), x = p[0] + (q[0] - p[0]) * (k + .5) / m, z = p[1] + (q[1] - p[1]) * (k + .5) / m, y = floor + f * HOME_FLOOR_M, before = ground(x + out[i][0], z + out[i][1]);
        let kind = i === front && !f && k === doorAt ? 'door' : shed ? (r < .5 ? null : 'pane') : i === front ? (r < .35 ? 'glass' : r < .65 ? 'shut' : 'pane') : r < .25 ? null : r < .55 ? 'shut' : 'pane';
        if (kind === 'door' && before < y - HOME_STEP_M) kind = 'pane';
        if (kind && HOME_OPENINGS[kind][0] > room) kind = kind !== 'door' && HOME_OPENINGS.pane[0] < room ? 'pane' : null;
        // none in the ground where the land goes up behind it
        if (kind && before < y + HOME_OPENINGS[kind][2] + .2) things[kind].push([x, y, z, turn]);
      }
    });
    // a porch before a low house's front, a balcony on posts before a taller one's, on a land near level there and off the road
    const L = len(front), w = Math.min(6.5, L * .6), deep = 2;
    if (shed || way.d > HOME_PORCH_M || L < 6 || own(5) < .3) return;
    const [nx, nz] = out[front], p = R[front], q = next(front), turn = Math.atan2(nx, nz), side = (w / 2 + .3) / L, f = clamp((doorAt + .5) / bays(front), side, 1 - side);
    const at = (u, v) => [p[0] + (q[0] - p[0]) * f + Math.cos(turn) * u + nx * v, p[1] + (q[1] - p[1]) * f - Math.sin(turn) * u + nz * v], [ox, oz] = at(0, deep), low = ground(ox, oz);
    if (onPaved(ox, oz, 1 + w / 2) || [-w / 2, 0, w / 2].some(u => onLane(...at(u, deep), .3)) || low > floor + .1 || low < floor - 1.6) return;
    const put = (u, v, y, sx, sy, sz, colour) => { const [x, z] = at(u, v); things.boxes.push([x, y, z, turn, sx, sy, sz, colour]); };
    const roof = floor + (floors > 1 ? HOME_FLOOR_M : Math.min(2.7, b.h - HOME_UP_M - .3)) - .2;
    put(0, deep / 2, low - .5, w, floor - low + .47, deep, HOME_PLINTH); put(0, deep / 2, roof, w + .2, .2, deep + .2, HOME_WHITE);
    [-1, 1].forEach(s => put(s * (w / 2 - .15), deep - .15, floor - .05, .2, roof - floor + .05, .2, HOME_WHITE));
    const rail = floors > 1 ? roof + .2 : floor - .03, tall = floors > 1 ? .9 : .7;
    if (floors > 1 || own(6) < .5) { put(0, deep - .05, rail, w, tall, .1, HOME_WHITE); [-1, 1].forEach(s => put(s * (w / 2 - .05), deep / 2, rail, .1, tall, deep - .1, HOME_WHITE)); }
  });
  if (walls.P.length) cell.add(laid(walls, looks.walls, 'homes'));
  if (stones.P.length) cell.add(laid(stones, looks.stones, 'homes'));
  if (film.P.length) cell.add(laid(film, looks.film, 'film'));
  if (tiles.P.length) cell.add(laid(tiles, looks.tiles, 'roofs'));
  const M = new THREE.Matrix4(), Q = new THREE.Quaternion(), P = new THREE.Vector3(), S = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0);
  Object.entries(things).forEach(([k, list]) => {
    if (!list.length) return;
    const [geo, mat] = looks.openings[k] || looks[k], im = new THREE.InstancedMesh(geo, mat, list.length);
    list.forEach(([x, y, z, turn, sx = 1, sy = 1, sz = 1, colour], i) => { im.setMatrixAt(i, M.compose(P.set(x, y, z), Q.setFromAxisAngle(up, turn), S.set(sx, sy, sz))); if (colour) im.setColorAt(i, c.set(colour)); });
    im.name = k; im.userData.small = true; cell.add(im);
  });
}
// What is left of houses: walls of rubble with its joints seen (js/landmarks.js stoneWall), worn plaster on some of them
const RUIN = { thick: .45, step: .6, rough: .28, patch: [.25, .5], stone: ['#a39479', '#8f7f66', '#b3a58b', '#7f715b'], joint: '#5b5040' };
function ruinFigure(build) {
  const k = fairyKit(), g = new THREE.Group(); k.part('stones'); k.part(''); build(k); g.name = 'ruins';
  [[k.parts[''].lit, 0, () => fairyMaterials().lit], [k.parts.stones.lit, STONE_TILE_M, () => stoneWall(RUIN.stone, RUIN.joint)]].forEach(([list, tile, mat]) => { const geo = fairyMerge(list, tile); if (geo) g.add(new THREE.Mesh(geo, bounced(mat(), HOME_BOUNCE))); });
  return g;
}
// A wall left of a house, from a to b, [x, z] each: a slab RUIN.thick thick from low up to tops(f), the height left at the part f
// of its way, its edge broken every RUIN.step metres; gaps [[metres from a, y, w, h], ...] its doors and windows, the sky through
// them, y over `floor`; plaster, if any: its colour, worn to the stones' own in patches on both its faces
function ruinWall(k, a, b, low, tops, plaster, gaps = [], floor = low) {
  const L = Math.hypot(b[0] - a[0], b[1] - a[1]), n = Math.max(2, Math.round(L / RUIN.step)), own = i => hash2(a[0] * 3.1 + b[1] + i * 1.7, a[1] * 2.3 - b[0] + i * 2.9);
  const x = (a[0] + b[0]) / 2, z = (a[1] + b[1]) / 2, turn = Math.atan2(a[1] - b[1], b[0] - a[0]), half = L / 2 + RUIN.thick / 2 - .02, edge = [];
  for (let i = 0; i < n; i++) { const y = Math.max(low + .1, tops((i + .5) / n) + (own(i) - .5) * RUIN.rough); edge.push([-half + 2 * half * i / n, y], [-half + 2 * half * (i + 1) / n, y]); }
  const holes = gaps.map(([at, y, w, h]) => [[at - L / 2 - w / 2, floor + y], [at - L / 2 + w / 2, floor + y], [at - L / 2 + w / 2, floor + y + h], [at - L / 2 - w / 2, floor + y + h]]);
  k.part(plaster ? '' : 'stones'); k.slab([[half, low], ...edge.reverse(), [-half, low]], RUIN.thick, plaster || '#fff', x, 0, z, turn, 0, 0, holes); k.part('');
  if (!plaster) return;
  for (const s of [-1, 1]) for (let i = 0, N = Math.round(L * 1.6); i < N; i++) { // patches, more of them by its foot, none over a gap or its top
    const r = RUIN.patch[0] + RUIN.patch[1] * own(i + 40 * s), f = own(i + 9 * s), u = -L / 2 + r + (L - 2 * r) * f, v = floor + r * .6 + (tops(.5 + u / L) - floor - 2 * r) * own(i + 77) ** 2;
    if (gaps.some(([at, y, w, h]) => Math.abs(u - at + L / 2) < w / 2 + r && v > floor + y - r && v < floor + y + h + r)) continue;
    const d = s * (RUIN.thick / 2 + .012);
    k.slab(Array.from({ length: 7 }, (_, j) => { const q = r * (.6 + .5 * own(i * 7 + j + 200)), t = j * Math.PI * 2 / 7; return [s * u + Math.cos(t) * q * 1.3, v + Math.sin(t) * q * .8]; }), 0, RUIN.stone[1], x + Math.sin(turn) * d, 0, z + Math.cos(turn) * d, s > 0 ? turn : turn + Math.PI, 0, 0);
  }
}
// a house of a map's outlines gone to its walls: each side's as the land goes under it, its corners higher than its middle,
// a doorway through one of them
function layRuin(k, b, ground) {
  const R = b.ring, own = i => hash2(b.cx + i * 1.3, b.cz - i * 2.1), door = Math.floor(own(1) * R.length);
  R.forEach((p, i) => {
    const q = R[(i + 1) % R.length], at = f => ground(p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f), low = Math.min(at(0), at(.5), at(1)) - ROOT_M, high = b.h * (.35 + .75 * own(i + 2)), dip = .25 + .5 * own(i + 9);
    if (Math.hypot(q[0] - p[0], q[1] - p[1]) < RUIN.thick) return;
    ruinWall(k, p, q, low, f => at(f) + (i === door && Math.abs(f - .5) < .16 ? .1 : high * (1 - dip * Math.sin(Math.PI * f))));
  });
}
// A roof alone over the smallest rectangle round its outline, an old bus stop's: a thick slab out over two rows of round posts, red
// at the foot, on a floor of concrete; on a slope it stands in the bank, its floor at most CANOPY.bank over the lowest land under it
const CANOPY = { thick: .55, out: .5, step: 5, in: .6, r: .22, foot: .9, bank: .6, white: '#e9e7df', red: '#a8453f', floor: '#9c9a94' };
function layCanopy(k, b, ground) {
  const C = CANOPY, r = boxRound(b.ring), a = r.a1 - r.a0, e = r.b1 - r.b0, [w, d] = a < e ? [e, a] : [a, e], U = a < e ? [-r.uz, r.ux] : [r.ux, r.uz], turn = Math.atan2(-U[1], U[0]);
  const ca = (r.a0 + r.a1) / 2, cb = (r.b0 + r.b1) / 2, at = (u, v) => [ca * r.ux - cb * r.uz + U[0] * u - U[1] * v, ca * r.uz + cb * r.ux + U[1] * u + U[0] * v], [x, z] = at(0, 0);
  const lies = b.ring.map(p => ground(...p)), low = Math.min(...lies) - ROOT_M, floor = Math.min(Math.max(...lies), low + ROOT_M + C.bank) + .1, up = b.h - C.thick, n = Math.max(1, Math.round(w / C.step));
  k.box(w, floor - low, d, C.floor, x, low, z, turn); k.box(w + 2 * C.out, C.thick, d + 2 * C.out, b.c || C.white, x, floor + up, z, turn);
  for (let i = 0; i <= n; i++) for (const s of [-1, 1]) {
    const [px, pz] = at((i / n - .5) * (w - 2 * C.in), s * (d / 2 - C.in));
    k.cyl(C.r, C.r, up, C.white, px, floor, pz, 10); k.cyl(C.r * 1.08, C.r * 1.08, C.foot, C.red, px, floor, pz, 10);
  }
}
// A greenhouse over the smallest rectangle round its outline (r, js/osm.js boxRound): bays of film FILM_BAY_M wide side by side along
// its longer side, each an arch up to h over its eaves, the ends closed
const FILM_BAY_M = 8, FILM_EAVES = .5, FILM_ARC = 7, FILM = '#dfe6e0', FILM_SIDE = '#c6cec7', FILM_HOOP_M = 2.5, FILM_BOW = ['#9aa09c', .07];
function layFilm(film, r, mid, base, h, tri, quad, bare) {
  const long = r.a1 - r.a0 >= r.b1 - r.b0, hu = (long ? r.a1 - r.a0 : r.b1 - r.b0) / 2, hv = (long ? r.b1 - r.b0 : r.a1 - r.a0) / 2;
  const ca = (r.a0 + r.a1) / 2, cb = (r.b0 + r.b1) / 2, cx = ca * r.ux - cb * r.uz, cz = ca * r.uz + cb * r.ux, U = long ? [r.ux, r.uz] : [-r.uz, r.ux], V = [-U[1], U[0]];
  const at = ([v, y], u) => [cx + U[0] * u + V[0] * v, y, cz + U[1] * u + V[1] * v], across = (a, b) => [V[0] * a, b, V[1] * a], eaves = mid + h * FILM_EAVES, bays = Math.max(1, Math.round(2 * hv / FILM_BAY_M)), w = 2 * hv / bays;
  const hoops = (...us) => us.forEach(u => film.U.push(u / FILM_HOOP_M, 0)), sheet = (a, b, n, colour) => { quad(film, n, colour, at(b, -hu), at(a, -hu), at(a, hu), at(b, hu)); hoops(-hu, -hu, hu, -hu, hu, hu); };
  if (!bare) { sheet([-hv, eaves], [-hv, base], across(-1, 0), FILM_SIDE); sheet([hv, base], [hv, eaves], across(1, 0), FILM_SIDE); }
  for (let k = 0; k < bays; k++) {
    const v0 = -hv + k * w, arc = Array.from({ length: FILM_ARC + 1 }, (_, i) => { const a = Math.PI * i / FILM_ARC; return [v0 + w / 2 - Math.cos(a) * w / 2, eaves + Math.sin(a) * (mid + h - eaves)]; });
    const end = [[v0, base], ...arc, [v0 + w, base]];
    if (bare) { // its bows alone, up from the ground, a strip to each of their faces, and the earth seen through them
      const inner = ([v, y]) => { const a = v0 + w / 2 - v, b = Math.min(0, eaves - y), f = FILM_BOW[1] / Math.hypot(a, b); return [v + a * f, y + b * f]; };
      for (let u = -hu, i; u < hu + .1; u += FILM_HOOP_M) for (i = 0; i + 1 < end.length; i++) for (const s of [-1, 1]) {
        const [p, q] = s > 0 ? [end[i + 1], end[i]] : [end[i], end[i + 1]];
        quad(film, [U[0] * s, 0, U[1] * s], FILM_BOW[0], at(inner(p), u), at(inner(q), u), at(q, u), at(p, u)); hoops(1, 1, 1, 1, 1, 1);
      }
      continue;
    }
    for (let i = 0; i < FILM_ARC; i++) { const a = Math.PI * (i + .5) / FILM_ARC; sheet(arc[i + 1], arc[i], across(-Math.cos(a), Math.sin(a)), FILM); }
    [-1, 1].forEach(s => { for (let i = 1; i + 1 < end.length; i++) { const t = [end[0], end[i], end[i + 1]]; tri(film, [U[0] * s, 0, U[1] * s], FILM_SIDE, ...(s > 0 ? t : t.slice().reverse()).map(p => at(p, s * hu))); hoops(...(s > 0 ? t : t.slice().reverse()).map(p => p[0])); } });
  }
}
