'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');

const sourcePath = process.argv[2] || 'sand.js';
const source = fs.readFileSync(sourcePath, 'utf8');
const context = { Uint8Array, Math: Object.create(Math) };
vm.createContext(context);
vm.runInContext(source + '\nthis.SandSimulation = SandSimulation;', context);
const SandSimulation = context.SandSimulation;

function simulation(cols = 8, rows = 8) {
  const sand = new SandSimulation();
  sand.cols = cols;
  sand.rows = rows;
  sand.grid = new Uint8Array(cols * rows);
  sand.shade = new Uint8Array(cols * rows);
  return sand;
}

function at(sand, x, y) { return y * sand.cols + x; }

// 1. Matching grain on the floor is collected and callback receives its x.
{
  const sand = simulation();
  sand.grid[at(sand, 0, 7)] = 2; // yellow
  let callbackX = -1;
  const taken = sand.drain(0, 'yellow', 1, x => { callbackX = x; });
  assert.equal(taken, 1);
  assert.equal(sand.grid[at(sand, 0, 7)], 0);
  assert.equal(callbackX, 0);
}

// 2. A different-color floor grain blocks a matching grain above it.
{
  const sand = simulation();
  sand.grid[at(sand, 0, 7)] = 3; // blue at floor
  sand.grid[at(sand, 0, 6)] = 2; // yellow buried above
  const taken = sand.drain(0, 'yellow', 1);
  assert.equal(taken, 0);
  assert.equal(sand.grid[at(sand, 0, 7)], 3);
  assert.equal(sand.grid[at(sand, 0, 6)], 2);
}

// 3. The selected sand lane does not modify neighboring lanes.
{
  const sand = simulation();
  sand.grid[at(sand, 0, 7)] = 2;
  sand.grid[at(sand, 2, 7)] = 2;
  sand.drain(0, 'yellow', 1);
  assert.equal(sand.grid[at(sand, 0, 7)], 0);
  assert.equal(sand.grid[at(sand, 2, 7)], 2);
}

// 4. Fractional positive requests still make progress.
{
  const sand = simulation();
  sand.grid[at(sand, 0, 7)] = 2;
  assert.equal(sand.drain(0, 'yellow', 0.2), 1);
}

// 5. Invalid columns and unknown colors are safe no-ops.
{
  const sand = simulation();
  sand.grid[at(sand, 0, 7)] = 2;
  assert.equal(sand.drain(-1, 'yellow', 1), 0);
  assert.equal(sand.drain(4, 'yellow', 1), 0);
  assert.equal(sand.drain(0, 'not-a-color', 1), 0);
  assert.equal(sand.grid[at(sand, 0, 7)], 2);
}

console.log('Sand drain regression tests passed (5 cases).');
