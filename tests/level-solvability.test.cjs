'use strict';
// Runs against the exact level and sand files that will be published.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');

const levelsSource = fs.readFileSync(process.argv[2] || '_site/levels.js', 'utf8');
const sandSource = fs.readFileSync(process.argv[3] || '_site/sand.js', 'utf8');
const context = { Uint8Array, Math: Object.create(Math) };
vm.createContext(context);
vm.runInContext(levelsSource + '\nthis.LEVELS = LEVELS;', context);
vm.runInContext(sandSource + '\nthis.SandSimulation = SandSimulation;', context);

const simulation = new context.SandSimulation();
assert.ok(context.LEVELS.length > 0, 'At least one puzzle level must exist');

for (const level of context.LEVELS) {
  const counts = simulation.loadFromMatrix(level.matrix);
  const boxes = level.boxes.map(box => ({ ...box, capacity: 0 }));
  const sandColors = Object.keys(counts).filter(color => counts[color] > 0);
  const boxColors = [...new Set(boxes.map(box => box.color))];

  for (const color of sandColors) {
    const matching = boxes.filter(box => box.color === color);
    assert.ok(matching.length > 0, `Level ${level.id}: missing matching box for ${color}`);
    assert.ok(matching.length <= counts[color], `Level ${level.id}: too many boxes for ${color}`);
    const totalArea = matching.reduce((sum, box) => sum + box.gw * box.gh, 0);
    let assigned = 0;
    const shares = matching.map(box => {
      const exact = counts[color] * (box.gw * box.gh) / totalArea;
      box.capacity = Math.floor(exact);
      assigned += box.capacity;
      return { box, remainder: exact - box.capacity };
    }).sort((a, b) => b.remainder - a.remainder);
    for (let i = 0; i < counts[color] - assigned; i++) shares[i].box.capacity++;
    assert.equal(matching.reduce((sum, box) => sum + box.capacity, 0), counts[color],
      `Level ${level.id}: capacities must consume every ${color} grain exactly`);
    assert.ok(matching.every(box => box.capacity > 0),
      `Level ${level.id}: every ${color} box must be fillable`);
  }

  for (const color of boxColors) {
    assert.ok(counts[color] > 0, `Level ${level.id}: ${color} box has no matching sand`);
  }

  for (const box of boxes) {
    assert.ok(box.gx >= 0 && box.gy >= 0 && box.gx + box.gw <= 4 && box.gy + box.gh <= 4,
      `Level ${level.id}: box must stay inside the 4x4 puzzle board`);
  }
}
console.log(`Puzzle solvability checks passed (${context.LEVELS.length} levels): every sand color has matching boxes, every box has positive capacity, and total capacity equals the exact grain count.`);
