import assert from 'node:assert/strict';
import { test } from 'node:test';

// the page's seeded numbers, which the module's tuft is cut with as it loads nothing of the page
import { LAYERS, asphaltOf, bandOf, cellRandom, coverOf, gapNear, greenOf, grownAt, growthOf, isGrass, tilesNear } from '../page/grass.js';

test('a place\'s tuft is the place\'s own: the same number for the same cell, spread evenly over the land', () => {
  assert.equal(cellRandom(12, -7), cellRandom(12, -7));
  assert.notEqual(cellRandom(12, -7), cellRandom(12, -7, 1));
  const seen = [];
  for (let i = -40; i < 40; i++) for (let j = -40; j < 40; j++) seen.push(cellRandom(i, j));
  assert.ok(seen.every(v => v >= 0 && v < 1));
  const mean = seen.reduce((a, b) => a + b, 0) / seen.length, low = seen.filter(v => v < 0.25).length / seen.length;
  assert.ok(Math.abs(mean - 0.5) < 0.03 && Math.abs(low - 0.25) < 0.03, `${mean} ${low}`);
});

test('grass grows as thick as the land is green: whole on a slope\'s green, thinner as it fades, none on rock, snow or sand', () => {
  assert.equal(greenOf(0.24, 0.33, 0.21), 1); // a gorge's slope
  assert.equal(greenOf(0.51, 0.48, 0.42), 0); // rock
  assert.equal(greenOf(0.93, 0.95, 0.96), 0); // snow
  assert.equal(greenOf(0.76, 0.7, 0.5), 0); // sand
  // half-way from the slope's green to rock: some, not all
  const fading = greenOf(0.375, 0.405, 0.315);
  assert.ok(fading > 0 && fading < 1, String(fading));
  assert.deepEqual([isGrass(0.24, 0.33, 0.21), isGrass(0.51, 0.48, 0.42)], [true, false]);
});

test('a kids\' map grows its own meadow, on land drawn in the route\'s own colours too, as the Sea of Monsters\' is; a real one by its land and its scenery', () => {
  const land = { colour: () => null };
  assert.deepEqual([growthOf({}, 'steppe'), growthOf({}, 'steppe', land)], ['fair', 'fair']);
  assert.deepEqual([growthOf(null, 'gorge'), growthOf(undefined, 'steppe', null), growthOf(null, 'gorge', land)], ['gorge', 'steppe', 'own']);
  assert.deepEqual([growthOf(null, 'racetrack'), growthOf(null, undefined, land)], [null, null]);
});

test('the road is by a place when one of its points lies within a cell of it; far from it nothing is walked', () => {
  const X = [0, 16, 32], Z = [0, 0, 0];
  assert.equal(gapNear([0, 1, 2], X, Z, 20, 3), 5);
  assert.equal(gapNear([], X, Z, 20, 300), Infinity);
});

test('each layer\'s tufts are wider and fewer than the one\'s before, and the far one reaches 150 m and more on high', () => {
  assert.ok(LAYERS.high[LAYERS.high.length - 1].to >= 400); // twice the 200 m its last tufts were seen coming up at
  for (const layers of Object.values(LAYERS)) layers.forEach((layer, n) => { if (n) assert.ok(layer.cell > layers[n - 1].cell && layer.size > layers[n - 1].size && layer.to > layers[n - 1].to); });
});

test('no tuft comes or goes at once: it grows out of the land at its layer\'s far edge and sinks where the nearer layer takes over', () => {
  for (const layers of Object.values(LAYERS)) layers.forEach((layer, n) => {
    const band = bandOf(layers, n);
    assert.equal(grownAt(band, band[3]), 0); // nothing at the layer's far edge
    assert.equal(grownAt(band, (band[1] + band[2]) / 2), 1); // whole in its middle
    if (n) {
      assert.equal(grownAt(band, band[0]), 0); // nothing where it begins, inside the nearer layer
      // the nearer layer sinks over the stretch this one rises over
      assert.deepEqual([band[0], band[1]], bandOf(layers, n - 1).slice(2));
    } else assert.equal(grownAt(band, 0), 1); // under the camera, whole
    // a step of a metre changes a tuft's height by a little, anywhere
    for (let far = 0; far < layer.to; far += 1) assert.ok(Math.abs(grownAt(band, far + 1) - grownAt(band, far)) < 0.3, `${n} ${far}`);
  });
});

test('the tiles a camera needs: those with a point in its layer\'s band, the nearest first, each a place of the land\'s own', () => {
  const near = tilesNear(5, 5, 10, -1, 28);
  assert.deepEqual(near[0].slice(0, 2), [0, 0]); // the one the camera stands on
  assert.ok(near.every(([, , d], k) => !k || d >= near[k - 1][2]));
  assert.ok(near.some(([i, j]) => i === 2 && j === 0) && !near.some(([i]) => i === 4)); // 15 m off: needed; 35 m off: not
  // a far layer's tiles wholly inside its empty middle are not needed
  assert.ok(!tilesNear(30, 30, 60, 100, 200).some(([i, j]) => i === 0 && j === 0));
  // the same tiles by name wherever the camera stands in them: moving on lays no tile twice
  const names = at => new Set(tilesNear(at, 0, 10, -1, 28).map(([i, j]) => i + ',' + j));
  const before = names(0), after = names(3);
  assert.ok([...before].filter(k => after.has(k)).length >= before.size - 8);
});

test('what grows by the land: a lawn with flowers on a mountain\'s green, low withered grass on the steppe, a wood\'s floor on a kids\' map', () => {
  const lawn = coverOf('gorge', [0.24, 0.33, 0.21]);
  assert.ok(lawn.grow > 0.8 && lawn.flowers > 0 && lawn.tall[0] >= 0.2);
  assert.equal(coverOf('gorge', [0.51, 0.48, 0.42]), null); // rock
  const steppe = coverOf('steppe', [0.62, 0.58, 0.39]);
  assert.ok(steppe.tall[1] < 0.2 && steppe.tint[0] < 0.62 && steppe.tint[1] < 0.58, JSON.stringify(steppe)); // low, darker than its land
  assert.equal(coverOf('steppe', [0.93, 0.95, 0.96]), null); // snow
  const meadow = coverOf('fair', [0.45, 0.8, 0.3]), wood = coverOf('fair', [0.16, 0.3, 0.14]);
  assert.ok(meadow.flowers > wood.flowers && meadow.tall[1] > wood.tall[1]);
  assert.equal(coverOf('fair', [0.95, 0.7, 0.8]), null); // a candy land's pink
  // burnt land: dark, with no green in it (the Fire Fields' two colours)
  assert.equal(coverOf('fair', [0.173, 0.149, 0.141]), null);
  assert.equal(coverOf('fair', [0.29, 0.227, 0.188]), null);
  // a land in a route's own colours: a lawn on its green, withered grass on its straw, none on its rock or its red earth
  const own = coverOf('own', [0.24, 0.33, 0.21]), straw = coverOf('own', [0.63, 0.59, 0.37]);
  assert.ok(own.grow > 0.8 && straw.grow > 0.3 && straw.grow < own.grow && straw.tint[0] > straw.tint[2], JSON.stringify(straw));
  assert.deepEqual([coverOf('own', [0.51, 0.48, 0.44]), coverOf('own', [0.62, 0.36, 0.25])], [null, null]);
});

test('grass keeps off all of the route\'s asphalt: a turn\'s circle at its end and a dual road\'s other half, and grows on the median', () => {
  // a road straight along x, 5 m between its points, its left to -z; the other half 9 m wide past a 4 m median from the 20th on
  const N = 60, along = Array.from({ length: N }, (_, i) => i), T = { N, X: along.map(i => i * 5), Z: along.map(() => 0), TX: along.map(() => 1), TZ: along.map(() => 0) };
  const O = { gap: along.map(() => 4), w: along.map(i => (i < 20 ? 0 : 9)) };
  // a slip road the page led on to the route: grass kept off its data alone, and stood through the asphalt led on (review)
  const street = { w: 8, pts: [[43, 77], [43.1, 77]] }, statue = { x: 40, z: 30, r: 6 }; T.route = { roads: [{ w: 8, pts: [[43, 77], [43.05, 77]] }] }; T.roadsDrawn = [street];
  const { roads: all, places } = asphaltOf(T, [{ x: 300, z: 6, r: 9 }], O, () => 3.5, [statue]), roads = all.filter(r => r.q);
  assert.deepEqual(all.slice(0, 2), [T.route.roads[0], street], 'and off the roads that meet it, told and drawn');
  const on = (x, z) => roads.some(({ w, q: [a, b] }) => x >= a.x && x <= b.x && Math.abs(z - a.z) < w / 2);
  assert.ok(on(150, -12) && on(150, -7.6) && on(150, -16.4), 'the other half, edge to edge');
  assert.ok(!on(150, -5) && !on(150, -17) && !on(150, 12), 'not the median, nor past it, nor on the right');
  assert.ok(!on(60, -12), 'nor where the road is one');
  assert.deepEqual(places, [statue, { x: 300, z: 6, r: 9.25 }]);
  assert.deepEqual(asphaltOf(T, [], null, () => 3.5, [statue]), { roads: [T.route.roads[0], street], places: [statue] });
  T.route.roads.push({ w: 3, c: '#8a7a5c', pts: [[43, 77], [43.02, 77]] }); // a dirt track left out on a slope (js/surroundings.js offSteep)
  assert.deepEqual(asphaltOf(T, [], null, () => 3.5, []).roads, [T.route.roads[0], street], 'and grows where no track is drawn');
});
