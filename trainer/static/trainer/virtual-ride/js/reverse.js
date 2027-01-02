'use strict';
/* ---------------- A ring ridden the other way round ---------------- */
// A loop whose map says "both_ways" (js/maps.js) is two routes to the page: its own, and the same ring from the same start
// line the other way, its id with REVERSE after it and "of" the first one's (the maintainer, 2026-12-27). The second has no
// data of its own: it is worked out of the first here -- its points from the last to the first, and what is told by them
// (streets, marks, widths, shoulders, bridges, rails, what grows) with its sides changed over -- so that the page lays it,
// rides it and keeps its records as any route's, and a mistake here touches no route but it. What is told by metres -- the
// points a ride starts at, lamps, the land's colours, a kids' map's lands -- waits for its track's length (layReversed).
const REVERSE = '-reverse';
// its first point: as far past the first route's start line as that one's first point is before it, so that both have
// one line (COURSE_S0, js/track.js)
const REVERSE_FROM_M = 40;
// the route its sights, its sounds, its file and its seeds are kept under
const baseId = r => r.of || r.id;
const reverseOf = r => ROUTES.find(x => x.of === r.id);

// A ring turned round, its places counted in points or in metres: at(v) where the place v is on the turned one, mark the
// place that one begins at, whole the ring's end and end the turned one's.
// stretch: a stretch from a to b, in two where the turned ring begins inside it. steps: rows that each hold from their
// first value on to the next row's.
function turnedRing(at, mark, whole, end) {
  const stretch = (a, b) => (a < mark && mark < b ? [[0, at(a)], [at(b), end]] : [[at(b), at(a)]]);
  const steps = rows => rows.flatMap((row, i) => stretch(row[0], i + 1 < rows.length ? rows[i + 1][0] : whole).map(([from]) => [from, ...row.slice(1)])).sort((p, q) => p[0] - q[0]);
  return { at, stretch, steps };
}
const turnedMetres = L => turnedRing(m => (m <= REVERSE_FROM_M ? REVERSE_FROM_M - m : REVERSE_FROM_M + L - m), REVERSE_FROM_M, L, L);

// what stands by the road, met from its other side; a bend's board ("way") faces the riders it faced, and a band of two widths
// (js/roadside.js "paint") begins with its second
const otherSide = e => ({ ...e, ...(e.side && { side: -e.side }), ...(e.way && { way: -e.way }), ...(Array.isArray(e.w) && { w: e.w.slice().reverse() }) });

// The route r the other way round, all of it but what is told by metres
function reversedRoute(r) {
  const P = r.pts.map(p => p.slice(0, 3)), n = P.length, // a corner's apex is the first way's
     far = (a, b) => Math.hypot(a[0] - b[0], (a[1] - b[1]) * Math.cos(a[0] * Math.PI / 180)) * 111195;
  let k = 0, left = REVERSE_FROM_M;
  for (let d; left > (d = far(P[k], P[k + 1])); k++) left -= d;
  const share = left / far(P[k], P[k + 1]), mark = k + share, first = P[k].map((v, j) => v + (P[k + 1][j] - v) * share);
  // that new point, then the first route's from the one before it down to its first, and from its last down to the one after it
  const pts = [first, ...P.slice(0, k + 1).reverse(), ...P.slice(k + 1).reverse()];
  const at = i => (i <= k ? k + 1 - i : i <= mark ? (mark - i) / share : i < k + 1 ? n + (k + 1 - i) / (1 - share) : n + k + 1 - i);
  const ring = turnedRing(at, mark, n, n + .9999); // a place's number has its point below it: the ring's end is just short of the next
  // what runs along the road; one with a line of its own (js/roadside.js "pts") stays as it is
  const along = rows => rows.flatMap(e => (e.pts ? [e] : ring.stretch(e.from, e.to).map(([from, to]) => ({ ...otherSide(e), from, to }))));
  const names = Object.fromEntries(Object.entries(r.names).map(([lang, name]) => [lang, name + ' (' + t('way.name', null, lang) + ')'])), other = r.other_way || {};
  const back = { ...r, id: r.id + REVERSE, of: r.id, both_ways: false, names, name: L(names), desc: other.desc ? L(other.desc) : r.desc, event: r.event && { ...r.event, ...other.event }, pts, points: null };
  if (r.streets) back.streets = ring.steps(r.streets);
  if (r.marks) back.marks = ring.steps(r.marks).map(([i, m]) => [i, Array.isArray(m.edge) ? { ...m, edge: m.edge.slice().reverse() } : m]);
  if (r.sides) back.sides = ring.steps(r.sides).map(([i, l, right, ...more]) => [i, right, l, ...more]);
  if (r.narrow) back.narrow = r.narrow.flatMap(([a, b, ...more]) => ring.stretch(a, b === n - 1 ? n : b).map(s => [...s, ...more])); // to the last point: to the line itself (js/track.js)
  if (r.bridges) back.bridges = r.bridges.flatMap(([a, b]) => ring.stretch(a, b)).map(([a, b]) => [Math.round(a), Math.min(n, Math.round(b))]);
  if (r.edges) back.edges = along(r.edges);
  if (r.plants) back.plants = along(r.plants);
  return back;
}

// A kids' map's sign stands where its land begins as it is ridden: on the way round the other way at the land's other end,
// on the right again, as scripts/virtual_ride/fairyland.py puts the first way's (SIGN_M, SIGN_OFF_M) -- past a bridge,
// clear of its turrets, which hid the Sunny Beach's (review, 2027-01-02). landOf: the land a sight is the sign of on such
// a route, null for any other sight
const LAND_SIGN = { in: 10, first: 30, off: 8, bridge: 40 };
const landOf = (r, lm) => (r.of && lm.type === 'signpost' ? r.biomes.find(b => b.name.en === lm.names.en) : null);
const landSignM = (r, land) => Math.max(land.m + ((r.through || []).some(p => p.k === 'bridge' && Math.abs(p.to - land.m) < 1) ? LAND_SIGN.bridge : LAND_SIGN.in), LAND_SIGN.first);

// What route r, the other way round, tells by metres, its track L metres long: worked out of the first route's anew each time
function layReversed(r, L) {
  const R = ROUTES.find(x => x.id === r.of), ring = turnedMetres(L);
  if (R.land && R.land.by) r.land = { ...R.land, by: ring.steps(R.land.by) };
  if (R.hung) r.hung = R.hung.flatMap(([a, b]) => ring.stretch(a, b));
  if (R.monsters) r.monsters = R.monsters.flatMap(m => ring.stretch(m.from, m.to).map(([from, to]) => ({ ...m, from, to })));
  if (R.through) r.through = R.through.flatMap(e => ring.stretch(e.from, e.to).map(([from, to]) => ({ ...e, from, to,
    ...(e.towers && { towers: e.towers.map(m => to - from - m).reverse() }), ...(e.tube && { tube: ring.stretch(...e.tube)[0] }) })));
  if (R.lit) {
    let from = 0;
    const metres = to => (to == null ? L : typeof to === 'number' ? to : R.points.find(p => p.id === to).m);
    const rows = R.lit.map(row => [from, from = Math.min(L, metres(row.to)), row]);
    if (from < L) rows.push([from, L, {}]); // dark past the last one, and so before the first
    r.lit = rows.flatMap(([a, b, row]) => ring.stretch(a, b).map(([, to]) => ({ ...otherSide(row), to, ...(Array.isArray(row.every) && { every: row.every.slice().reverse() }) }))).sort((p, q) => p.to - q.to);
  }
  if (R.biomes) r.biomes = R.biomes.map((b, i) => {
    // the first route's last land is met first, from the ring's very beginning: its other end, 40 m on, would leave a
    // scrap of the first one there
    const from = i + 1 < R.biomes.length ? ring.at(R.biomes[i + 1].m) : 0, into = m => ring.at(b.m + m) - from, land = { ...b, m: from };
    // its boards are read as it is ridden, and stay as far into it; its ponds and bridges stay where they are
    if (b.ponds) land.ponds = b.ponds.map(p => ({ ...p, m: into(p.m), off: -p.off }));
    if (b.bridges) land.bridges = b.bridges.map(p => ({ ...p, m: into(p.m) }));
    // one that crosses the road runs on its other side past the crossing: on the side it is met on, either way
    if (b.river) land.river = b.river.cross == null ? { ...b.river, off: -b.river.off } : { ...b.river, cross: into(b.river.cross) };
    return land;
  }).reverse();
  r.points = (R.points || []).map(p => {
    const land = landOf(r, LANDMARKS.find(l => l.city === r.city && l.id === p.id) || {});
    return { ...p, m: Math.round(land ? landSignM(r, land) - COURSE_S0 : (L - p.m) % L) };
  }).sort((p, q) => p.m - q.m);
}
