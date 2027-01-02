import assert from 'node:assert/strict';
import { test } from 'node:test';

import { WAYS, wayKept } from '../lib/card.js';
import { byProcessor, cardName } from '../page/card.js';

test('what draws is named without the engine\'s words round it, and the processor is told from a card', () => {
  const named = {
    'ANGLE (Apple, ANGLE Metal Renderer: Apple M1 Pro, Unspecified Version)': 'Apple M1 Pro',
    'ANGLE (Intel Inc., Intel HD Graphics 4000 OpenGL Engine, OpenGL 4.1)': 'Intel HD Graphics 4000 OpenGL Engine',
    'ANGLE (Intel Inc., ANGLE Metal Renderer: Intel(R) Iris(TM) Plus Graphics 655, Unspecified Version)': 'Intel(R) Iris(TM) Plus Graphics 655',
    'ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 (0x00002504) Direct3D11 vs_5_0 ps_5_0, D3D11)': 'NVIDIA GeForce RTX 3060',
    'ANGLE (Intel, Mesa Intel(R) UHD Graphics 620 (KBL GT2), OpenGL 4.6)': 'Mesa Intel(R) UHD Graphics 620 (KBL GT2)',
    'Some Card No Engine Wrapped': 'Some Card No Engine Wrapped',
  };
  for (const [said, name] of Object.entries(named)) assert.deepEqual([cardName(said), byProcessor(said)], [name, false], said);
  for (const said of ['ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (LLVM 10.0.0) (0x0000C0DE)), SwiftShader driver-5.0.0)', 'ANGLE (Apple, Apple Software Renderer, OpenGL 4.1)',
    'ANGLE (Mesa, llvmpipe (LLVM 15.0.7, 256 bits), OpenGL 4.5)', 'ANGLE (Microsoft, Microsoft Basic Render Driver (0x0000008C) Direct3D11 vs_5_0 ps_5_0, D3D11)']) assert.equal(byProcessor(said), true, said);
});

test('a way to a Mac\'s card is kept for the engine it was found with, and the last is the engine\'s own', () => {
  assert.equal(wayKept(undefined, '128'), 0);
  assert.equal(wayKept({ engine: '128', way: 1 }, '128'), 1);
  assert.equal(wayKept({ engine: '128', way: 2 }, '156'), 0); // a new engine may take the card by itself
  assert.equal(wayKept({ engine: '128', way: 9 }, '128'), 0); // kept by an app that had more ways
  assert.deepEqual([WAYS[0], WAYS.at(-1)], [{}, {}]);
});
