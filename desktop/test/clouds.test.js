import assert from 'node:assert/strict';
import test from 'node:test';
import { farFirst, noiseTile, TILE } from '../page/clouds.js';

test('the noise fills its range and repeats without a seam', () => {
  const tile = noiseTile();
  assert.equal(tile.length, TILE * TILE);
  assert.equal(Math.min(...tile), 0);
  assert.equal(Math.max(...tile), 255);
  // across its edge a value differs from its neighbour no more than inside the tile
  let inside = 0, across = 0;
  for (let y = 0; y < TILE; y++) {
    for (let x = 0; x + 1 < TILE; x++) inside = Math.max(inside, Math.abs(tile[y * TILE + x] - tile[y * TILE + x + 1]));
    across = Math.max(across, Math.abs(tile[y * TILE + TILE - 1] - tile[y * TILE]));
  }
  assert.ok(across <= inside, `${across} across the edge, ${inside} inside`);
  assert.deepEqual(noiseTile(), tile, 'the same every time');
});

test('the puffs are drawn from the furthest to the nearest', () => {
  const centres = [0, 0, 10, 9, 0, 0, 500, 9, 0, 0, 100, 9];
  assert.deepEqual([...farFirst(centres, 4, { x: 0, y: 0, z: 0 })], [1, 2, 0]);
  assert.deepEqual([...farFirst(centres, 4, { x: 0, y: 0, z: 400 })], [0, 2, 1]);
});
