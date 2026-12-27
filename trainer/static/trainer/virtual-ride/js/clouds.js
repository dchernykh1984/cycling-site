'use strict';
/* A real map's sky (map.sky; the maintainer, 2026-12-06: clouds on Almaty's routes and its region's, as real ones are,
   ridden past on the mountain roads): cumulus, altocumulus and cirrus at the heights they keep, over the map's land,
   the same on every ride of a route on one day and another the next, as a kids' map's world (js/fairy.js rideSeed;
   the maintainer, 2026-12-08) -- a ride together's riders see one sky.
   What Almaty's sky holds, by its climate table (pogodaiklimat.ru, station 36870: the share of observations, June to
   August): cirrus 27-37 %, altocumulus 33-40 %, cumulus 25-28 %, cumulonimbus 25-35 %, altostratus 7-10 %,
   nimbostratus 7-8 %, stratocumulus 3-5 %, stratus 4-5 %. Drawn are cumulus, altocumulus and cirrus, and cumulonimbus,
   as common as cumulus, only as the towers it grows from, no anvil and no rain -- a ride has no weather --; not the grey
   sheets of an overcast or a rainy day (altostratus, nimbostratus, stratus): the sky is a fair summer afternoon's.
   Their heights: WMO's Cloud Atlas puts the high level (cirrus) at 5-13 km and the middle one (altocumulus) at 2-7 km in
   temperate latitudes; a cumulus's flat base lies where the rising air reaches its dew point, about 125 m over the
   ground for each degree the air is warmer than its dew point -- in Almaty's July (24.4 C on average, 30.5 C at the
   day's warmest, 46 % humidity, the same table: a dew point near 12 C) 1.55-2.31 km over the city's 850 m, 2.40-3.16
   km over the sea. So the range's slopes stand in them in the afternoon, as its peaks do, and the Cosmostation road's
   top rises among them. How many of each there are, and the heights within each level, are the model's own choice. */
// how far round the route the sky's clouds lie; none nearer its road than SKY_ROAD_M: it is ridden past, not through --
// 90-400 m off, from the saddle they were grey faceted boulders (review, 2026-12-06)
const SKY_REACH_M = 40000, SKY_ROAD_M = 800, SKY_NEAR_M = 3000, SKY_CHUNK_M = 20000;
// what else no cloud may cover, on any day (the maintainer, 2026-12-08): a sight, whole, by as much as the road; and the
// rider's view down the road ahead -- the line from SKY_EYE_M over the road to the road up to SKY_VIEW_M on, a cloud
// SKY_VIEW_PAD_M clear of it: across a serpentine's bend that line leaves the road's own zone
const SKY_SIGHT_M = SKY_ROAD_M, SKY_VIEW_M = 2000, SKY_VIEW_STEP_M = 100, SKY_VIEW_PAD_M = 100, SKY_EYE_M = 3;
const SKY_SUN = new THREE.Vector3(-.55, .48, .38).normalize(); // the scene's sun (js/render.js initGL)
const SKY_LIT = new THREE.Color(0xffffff), SKY_SHADE = new THREE.Color(0xb6c0cc), SKY_BASE = new THREE.Color(0x8e98a5);

// a route's id as a number: the seed of a sky built for no ride (a route's picture, a test)
function skySeed(id) { let h = 2166136261; for (const c of String(id)) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return h >>> 0; }

// The route's clouds, added to grp: [{ kind, x, y, z, w, h }] -- y a cloud's base, w its width, h its height; a
// cumulus's box round all its puffs and the puffs ([x, y, z, rx, ry, rz, base, core or bulge]). land(x, z) is the ground as drawn there.
// seed the ride's day's (js/fairy.js rideSeed), else the route's own; sights the boxes of the route's sights as built
// (THREE.Box3), which no cloud covers.
function skyClouds(T, sky, land, grp, seed, sights = []) {
  const rnd = rng(seed ?? skySeed(baseId(T.route))), list = [], puffs = [], o = {}, road = [];
  for (let s = 0; s < T.L; s += 40) { sampleAt(T, s, o); road.push(o.x, o.y, o.z); }
  // whether a cloud's box ({ x0, x1, y0, y1, z0, z1 }, all its puffs within) keeps SKY_ROAD_M off the road -- a rider
  // 3 m over it
  const clear = b => {
    for (let i = 0; i < road.length; i += 3) {
      if (road[i] > b.x0 - SKY_ROAD_M && road[i] < b.x1 + SKY_ROAD_M && road[i + 2] > b.z0 - SKY_ROAD_M && road[i + 2] < b.z1 + SKY_ROAD_M && road[i + 1] + 3 > b.y0 - SKY_ROAD_M && road[i + 1] < b.y1 + SKY_ROAD_M) return false;
    }
    return true;
  };
  // and off every sight, and out of the rider's view down the road ahead: where a cloud may be on any day -- of the
  // sights' boxes those a cloud's lowest level could come near, the city's hundreds left out
  const low = Math.min(...[sky.cumulus && sky.cumulus.base[0], sky.altocumulus && sky.altocumulus.h[0], sky.cirrus && sky.cirrus.h[0]].filter(v => v != null));
  sights = sights.filter(q => q.max.y > low - SKY_SIGHT_M);
  const view = skyView(T), apart = (b, q) => b.x1 + SKY_SIGHT_M < q.min.x || b.x0 - SKY_SIGHT_M > q.max.x
    || b.y1 + SKY_SIGHT_M < q.min.y || b.y0 - SKY_SIGHT_M > q.max.y || b.z1 + SKY_SIGHT_M < q.min.z || b.z0 - SKY_SIGHT_M > q.max.z;
  const free = b => clear(b) && sights.every(q => apart(b, q)) && !view(b);
  const mx = (T.minX + T.maxX) / 2, mz = (T.minZ + T.maxZ) / 2;
  const anywhere = () => { const a = rnd() * Math.PI * 2, d = Math.sqrt(rnd()) * SKY_REACH_M; return [mx + Math.sin(a) * d, mz + Math.cos(a) * d]; };
  const Cu = sky.cumulus, Ac = sky.altocumulus, Ci = sky.cirrus;
  // a cumulus: as wide as it is tall or wider, a tower over the range now and then; its flat base at the level
  const cumulus = (x, z, tower) => {
    const w = tower ? 1500 + rnd() * 1500 : 400 + rnd() * 1100, h = tower ? 2500 + rnd() * 3000 : w * (.35 + rnd() * .55);
    const y0 = Cu.base[0] + rnd() * (Cu.base[1] - Cu.base[0]);
    // drawn rounder within SKY_NEAR_M of the road, coarser further off, where its facets are not seen
    let near = false;
    for (let i = 0; i < road.length && !near; i += 3) near = Math.hypot(road[i] - x, road[i + 2] - z) < SKY_NEAR_M + w / 2;
    const first = puffs.length;
    const tall = skyCumulus(rnd, x, y0, z, w, h, puffs, tower, near ? [10, 7] : [7, 5]);
    // none on the road, by all its puffs, which bulge past its width; and none mostly inside a mountain: by its
    // middle alone, towers stood up to 1.7 km into the range (review, 2026-12-06) -- one in it to its waist is a cloud
    // on a ridge
    const box = { x0: Infinity, x1: -Infinity, y0: Infinity, y1: -Infinity, z0: Infinity, z1: -Infinity };
    for (let i = first; i < puffs.length; i++) {
      const [px, py, pz, rx, ry, rz] = puffs[i];
      box.x0 = Math.min(box.x0, px - rx); box.x1 = Math.max(box.x1, px + rx); box.y0 = Math.min(box.y0, py - ry); box.y1 = Math.max(box.y1, py + ry); box.z0 = Math.min(box.z0, pz - rz); box.z1 = Math.max(box.z1, pz + rz);
    }
    let under = 0;
    for (let i = first; i < puffs.length; i++) if (land(puffs[i][0], puffs[i][2]) > puffs[i][1]) under++;
    if (under * 2 > puffs.length - first || !free(box)) { puffs.length = first; return false; }
    list.push({ kind: 'cumulus', x, y: y0, z, w, h: tall, box, tower, puffs: puffs.slice(first).map(p => [...p.slice(0, 6), p[8]]) });
    return true;
  };
  // a sky may have no cumulus: their kinds each as the map gives them (with none, the build stopped, review 2026-12-06)
  if (Cu) {
    // more over the range, where the slopes' warm air rises: a place is taken by how high its land stands
    for (let i = 0, n = 0; n < Cu.n && i < Cu.n * 40; i++) {
      const [x, z] = anywhere();
      if (rnd() < .25 + Math.max(0, land(x, z) - 900) / 2000 && cumulus(x, z, false)) n++;
    }
    for (let i = 0, n = 0; n < (Cu.towers || 0) && i < 400; i++) { const [x, z] = anywhere(); if (land(x, z) > 2200 && cumulus(x, z, true)) n++; }
    // where the road climbs to their level, a few by it, 1.5-3 km off: ridden past on the slope
    const high = [];
    for (let i = 0; i < road.length; i += 3) if (road[i + 1] > Cu.base[0] - 300) high.push(i);
    for (let i = 0, n = 0; high.length && n < (Cu.byRoad || 0) && i < 400; i++) {
      const k = high[Math.floor(rnd() * high.length)], a = rnd() * Math.PI * 2, d = 1500 + rnd() * 1500;
      if (cumulus(road[k] + Math.sin(a) * d, road[k + 2] + Math.cos(a) * d, false)) n++;
    }
  }
  // altocumulus: patches of small cloudlets, in rows a few hundred metres apart; a patch's box round any turn of it, a
  // cloudlet reaching 147 m from its middle at most, its top 100 m over its level
  for (let i = 0, n = 0; Ac && n < Ac.n && i < Ac.n * 40; i++) {
    const [x, z] = anywhere(), y = Ac.h[0] + rnd() * (Ac.h[1] - Ac.h[0]), long = 2000 + rnd() * 3500, wide = 1200 + rnd() * 2000, turn = rnd() * Math.PI;
    const half = Math.hypot(long, wide) / 2 + 150, box = { x0: x - half, x1: x + half, y0: y - 60, y1: y + 120, z0: z - half, z1: z + half };
    if (!free(box)) continue;
    n++; list.push({ kind: 'altocumulus', x, y, z, w: long, h: 120, box });
    for (let u = -long / 2; u < long / 2; u += 160 + rnd() * 80) for (let v = -wide / 2; v < wide / 2; v += 140 + rnd() * 80) {
      if (rnd() < .35 || (u / long) ** 2 + (v / wide) ** 2 > .25) continue; // its gaps, and an oval patch
      const r = 45 + rnd() * 60, px = x + Math.cos(turn) * u - Math.sin(turn) * v, pz = z + Math.sin(turn) * u + Math.cos(turn) * v;
      puffs.push([px, y + rnd() * 60, pz, r * (1 + rnd() * .4), r * .38, r, 6, 4]);
    }
  }
  // in the haze the range behind them has (js/world.js farHaze): in the whole of it, at 30 km a cloud showed 80 % of its
  // colour and the range under it 31 % (review, 2026-12-06)
  // In pieces SKY_CHUNK_M square, each drawn only when in the camera's view: one mesh, all of it was drawn every frame,
  // 8-46 % of it in view (review, 2026-12-06)
  if (puffs.length) {
    const mat = new THREE.MeshBasicMaterial({ vertexColors: true }), chunks = new Map(); farHaze(mat);
    puffs.forEach(p => { const k = Math.floor(p[0] / SKY_CHUNK_M) + ',' + Math.floor(p[2] / SKY_CHUNK_M); if (!chunks.has(k)) chunks.set(k, []); chunks.get(k).push(p); });
    chunks.forEach(list => { const m = new THREE.Mesh(skyGeometry(list), mat); m.name = 'sky'; m.userData.puffs = list; grp.add(m); }); // its puffs kept: the desktop app draws them soft (desktop/page/clouds.js)
  }
  // cirrus: thin streaks high up, along the upper wind, the light through them
  if (Ci && Ci.n) {
    const tex = skyWisps(), wind = rnd() * Math.PI;
    for (let i = 0, n = 0; n < Ci.n && i < Ci.n * 40; i++) {
      const [x, z] = anywhere(), y = Ci.h[0] + rnd() * (Ci.h[1] - Ci.h[0]), long = 6000 + rnd() * 9000, wide = 900 + rnd() * 1800;
      const half = Math.hypot(long, wide) / 2, box = { x0: x - half, x1: x + half, y0: y - 1, y1: y + 1, z0: z - half, z1: z + half };
      if (!free(box)) continue;
      n++;
      const mat = new THREE.MeshBasicMaterial({ map: tex, transparent: true, opacity: .45 + rnd() * .35, depthWrite: false, side: THREE.DoubleSide });
      farHaze(mat); const m = new THREE.Mesh(new THREE.PlaneGeometry(long, wide), mat);
      m.rotation.set(-Math.PI / 2, 0, wind + (rnd() - .5) * .6); m.position.set(x, y, z); m.name = 'cirrus'; grp.add(m); // sorted by distance with the other see-through things: drawn last, it lay over a ghost rider and the racetrack's fence (review, 2026-12-06)
      list.push({ kind: 'cirrus', x, y, z, w: long, h: 0, box });
    }
  }
  return list;
}
// The rider's lines of sight down the road ahead: from SKY_EYE_M over the road every SKY_VIEW_STEP_M / 2 to the road
// each SKY_VIEW_STEP_M on, up to SKY_VIEW_M ahead -- on round a loop past its line --, found by the squares of a
// kilometre they cross. Answers whether a cloud's box comes within SKY_VIEW_PAD_M of any.
function skyView(T) {
  const K = 1000, cells = new Map(), lines = [], a = {}, b = {}, P = SKY_VIEW_PAD_M;
  for (let s = 0; s < T.L; s += SKY_VIEW_STEP_M / 2) {
    sampleAt(T, s, a);
    for (let d = SKY_VIEW_STEP_M; d <= SKY_VIEW_M; d += SKY_VIEW_STEP_M) {
      sampleAt(T, (s + d) % T.L, b);
      const i = lines.push([a.x, a.y + SKY_EYE_M, a.z, b.x, b.y, b.z]) - 1;
      for (let cx = Math.floor((Math.min(a.x, b.x) - P) / K); cx <= Math.floor((Math.max(a.x, b.x) + P) / K); cx++) {
        for (let cz = Math.floor((Math.min(a.z, b.z) - P) / K); cz <= Math.floor((Math.max(a.z, b.z) + P) / K); cz++) {
          const k = cx + ',' + cz; if (!cells.has(k)) cells.set(k, []); cells.get(k).push(i);
        }
      }
    }
  }
  // a line through a box grown by the pad: where along it it enters and leaves each axis's slab
  const through = (q, lo, hi) => {
    let t0 = 0, t1 = 1;
    for (let k = 0; k < 3; k++) {
      const p = q[k], d = q[k + 3] - p;
      if (Math.abs(d) < 1e-9) { if (p < lo[k] || p > hi[k]) return false; continue; }
      let u = (lo[k] - p) / d, v = (hi[k] - p) / d; if (u > v) [u, v] = [v, u];
      t0 = Math.max(t0, u); t1 = Math.min(t1, v); if (t0 > t1) return false;
    }
    return true;
  };
  return box => {
    const lo = [box.x0 - P, box.y0 - P, box.z0 - P], hi = [box.x1 + P, box.y1 + P, box.z1 + P], seen = new Set();
    for (let cx = Math.floor(lo[0] / K); cx <= Math.floor(hi[0] / K); cx++) {
      for (let cz = Math.floor(lo[2] / K); cz <= Math.floor(hi[2] / K); cz++) {
        for (const i of cells.get(cx + ',' + cz) || []) {
          if (seen.has(i)) continue;
          seen.add(i);
          if (through(lines[i], lo, hi)) return true;
        }
      }
    }
    return false;
  };
}
// a cumulus's puffs, [x, y, z, rx, ry, rz, segments, rings] each, and its height as built: a flat base of wide puffs side
// by side and a dome over it; a tower is domes stacked, each about as wide as it is tall and a little narrower up, its crown a cauliflower of
// bulges -- one core 5.5 times taller than wide, it stood as a cigar with balls stuck on it (review, 2026-12-06)
function skyCumulus(rnd, x, y0, z, w, h, puffs, tower, seg) {
  const n0 = 4 + Math.floor(rnd() * 4);
  for (let i = 0; i < n0; i++) {
    const a = rnd() * Math.PI * 2, d = Math.sqrt(rnd()) * w * .3, r = w * (.18 + rnd() * .08), ry = Math.min(r * .38, h * .3);
    puffs.push([x + Math.sin(a) * d, y0 + ry, z + Math.cos(a) * d * .85, r, ry, r * .85, seg[0], seg[1], 'base']);
  }
  if (!tower) { skyDome(rnd, x, y0, z, w, h, puffs, seg, 8 + Math.floor(rnd() * 8), 0); return h; }
  // whole domes up to about the height asked, the last its crown: cut to the height, the crown was a stub
  let crown = y0;
  for (let j = 0, yj = y0, wj = w; j < 12; j++) {
    const hj = wj * 1.05, last = yj + hj * .85 + wj * .92 * 1.05 > y0 + h;
    skyDome(rnd, x + (rnd() - .5) * w * .1, yj, z + (rnd() - .5) * w * .1, wj, hj, puffs, seg, last ? 16 + Math.floor(rnd() * 6) : 8 + Math.floor(rnd() * 4), last ? .4 : 0);
    crown = yj + hj;
    if (last) break;
    yj += hj * .85; wj *= .92;
  }
  return crown - y0; // its height as built
}
// a dome w wide and h tall on y0: a core filling it, its top under the bulges round its face -- reaching the dome's top,
// its smooth end showed among them --, the bulges from the height `from` up (0 its foot, 1 its crown), the low ones on
// its foot
function skyDome(rnd, x, y0, z, w, h, puffs, [seg, rings], n, from) {
  const ax = w * .42, az = w * .36;
  puffs.push([x, y0 + h * .46, z, ax * .8, h * .44, az * .8, seg, rings, 'core']);
  const r0 = Math.min(w, h) * .25; // and a bulge on its crown, over the core's top whatever the others' places
  puffs.push([x + (rnd() - .5) * w * .1, y0 + h - r0 * .9, z + (rnd() - .5) * w * .1, r0, r0 * .9, r0 * .95, seg, rings, 'bulge']);
  for (let i = 0; i < n; i++) {
    const a = rnd() * Math.PI * 2, up = from + rnd() * (1 - from), out = Math.sqrt(1 - up * up), r = Math.min(w, h) * (.18 + rnd() * .12) * (1 - up * .3);
    puffs.push([x + Math.sin(a) * out * (ax - r * .5), y0 + r * .9 + (h - r * 1.9) * up, z + Math.cos(a) * out * (az - r * .5), r, r * .9, r * .95, seg, rings, 'bulge']);
  }
}
// the puffs in one mesh, their light set in their colours: white where the sun is on them, a blue grey in their shade,
// a darker grey under their bases -- lit by the scene's lights, seen from below they were grey lumps (the kids' map's)
function skyGeometry(puffs) {
  const pos = [], col = [], idx = [], n = new THREE.Vector3(), c = new THREE.Color(), unit = {};
  puffs.forEach(([x, y, z, rx, ry, rz, seg, rings]) => {
    const g = unit[seg + ':' + rings] || (unit[seg + ':' + rings] = new THREE.SphereGeometry(1, seg, rings));
    const p = g.attributes.position, base = pos.length / 3;
    for (let i = 0; i < p.count; i++) {
      const ux = p.getX(i), uy = p.getY(i), uz = p.getZ(i);
      pos.push(x + ux * rx, y + uy * ry, z + uz * rz);
      n.set(ux / rx, uy / ry, uz / rz).normalize();
      c.copy(SKY_SHADE).lerp(SKY_LIT, Math.min(1, Math.max(0, n.dot(SKY_SUN) * .62 + .62)));
      if (n.y < 0) c.lerp(SKY_BASE, -n.y * .85);
      col.push(c.r, c.g, c.b);
    }
    g.index.array.forEach(k => idx.push(base + k));
  });
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); geo.setAttribute('color', new THREE.Float32BufferAttribute(col, 3)); geo.setIndex(idx);
  return geo;
}
// cirrus's texture: hair-like strands along it, thinning out to its ends and edges
function skyWisps() {
  return canvasTex(512, 128, (g, w, h) => {
    g.clearRect(0, 0, w, h); g.lineCap = 'round';
    const r = rng(7);
    for (let i = 0; i < 70; i++) {
      const y = h * (.2 + r() * .6), x0 = r() * w * .3, x1 = w * (.6 + r() * .4), bend = (r() - .5) * h * .5;
      g.strokeStyle = `rgba(255,255,255,${.05 + r() * .12})`; g.lineWidth = 1 + r() * 5;
      g.beginPath(); g.moveTo(x0, y); g.quadraticCurveTo((x0 + x1) / 2, y + bend, x1, y + bend * .3 + (r() - .5) * 10); g.stroke();
    }
    // its ends and edges fading, each over the whole canvas: what a fill leaves out, destination-in clears
    g.globalCompositeOperation = 'destination-in';
    const fade = (x1, y1, a, b) => { const f = g.createLinearGradient(0, 0, x1, y1); [[0, 0], [a, 1], [b, 1], [1, 0]].forEach(([t, o]) => f.addColorStop(t, `rgba(0,0,0,${o})`)); g.fillStyle = f; g.fillRect(0, 0, w, h); };
    fade(w, 0, .25, .75); fade(0, h, .35, .65);
    g.globalCompositeOperation = 'source-over';
  });
}
