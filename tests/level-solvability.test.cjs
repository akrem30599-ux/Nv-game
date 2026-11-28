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

  // Verify a real collision-free removal order: each box can be slid to the
  // top row while all remaining boxes stay in place, then that box is removed.
  const canReachTop = (boxIndex, remaining) => {
    const box = boxes[boxIndex];
    const queue = [[box.gx, box.gy]];
    const visited = new Set([box.gx + ',' + box.gy]);
    for (let head = 0; head < queue.length; head++) {
      const [x, y] = queue[head];
      if (y === 0) return true;
      for (const [dx, dy] of [[1,0],[-1,0],[0,1],[0,-1]]) {
        const nx = x + dx, ny = y + dy;
        const key = nx + ',' + ny;
        if (visited.has(key) || nx < 0 || ny < 0 || nx + box.gw > 4 || ny + box.gh > 4) continue;
        const blocked = remaining.some(otherIndex => {
          if (otherIndex === boxIndex) return false;
          const other = boxes[otherIndex];
          return nx < other.gx + other.gw && nx + box.gw > other.gx &&
            ny < other.gy + other.gh && ny + box.gh > other.gy;
        });
        if (!blocked) { visited.add(key); queue.push([nx, ny]); }
      }
    }
    return false;
  };
  const memo = new Map();
  const findRemovalOrder = remaining => {
    if (!remaining.length) return [];
    const key = remaining.join(',');
    if (memo.has(key)) return memo.get(key);
    for (const boxIndex of remaining) {
      if (!canReachTop(boxIndex, remaining)) continue;
      const next = remaining.filter(index => index !== boxIndex);
      const result = findRemovalOrder(next);
      if (result) { memo.set(key, [boxIndex, ...result]); return memo.get(key); }
    }
    memo.set(key, null);
    return null;
  };
  assert.ok(findRemovalOrder(boxes.map((_, index) => index)),
    `Level ${level.id}: no collision-free order can move every box to the top row`);
}
console.log(`Puzzle solvability checks passed (${context.LEVELS.length} levels): every sand color has matching boxes, every box has positive capacity, and total capacity equals the exact grain count.`);
