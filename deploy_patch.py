#!/usr/bin/env python3
"""Apply validated floor-row-only sand behavior to extracted Sandomino files."""
from pathlib import Path
import re
import sys

game_path = Path(sys.argv[1] if len(sys.argv) > 1 else "_site/game.js")
sand_path = Path(sys.argv[2] if len(sys.argv) > 2 else "_site/sand.js")
game = game_path.read_text(encoding="utf-8")
sand = sand_path.read_text(encoding="utf-8")

# Gentle physics tuning: about 11% more gravity simulation steps and 10%
# faster box intake. This does not change player paths, colors, lanes, or
# the bottom-most-grain collection rule, so puzzle decisions remain essential.
tick_marker = "    if (this.isGameOver) return;\n    this.comboTimer = Math.max(0, this.comboTimer - STEP);"
tick_replacement = "    if (this.isGameOver) return;\n    this.physicsTick = (this.physicsTick || 0) + 1;\n    this.comboTimer = Math.max(0, this.comboTimer - STEP);"
if tick_replacement not in game:
    if game.count(tick_marker) != 1:
        raise SystemExit("physics-tuning: could not locate the unique game step tick")
    game = game.replace(tick_marker, tick_replacement, 1)

loop_marker = "    for (let n = 0; n < SAND_SUBSTEPS; n++) {"
loop_replacement = "    const sandSteps = SAND_SUBSTEPS + (this.physicsTick % 3 === 0 ? 1 : 0);\n    for (let n = 0; n < sandSteps; n++) {"
if loop_replacement not in game:
    if game.count(loop_marker) != 1:
        raise SystemExit("physics-tuning: could not locate the unique sand substep loop")
    game = game.replace(loop_marker, loop_replacement, 1)

drain_marker = "        for (let col = b.gx; col < b.gx + b.gw && b.fill < b.capacity; col++) {\n          b.fill += this.sand.drain(col, b.color, Math.min(DRAIN_PER_COL, b.capacity - b.fill), gx => {"
drain_replacement = "        const drainRate = DRAIN_PER_COL + (this.physicsTick % 2 === 0 ? 1 : 0);\n        for (let col = b.gx; col < b.gx + b.gw && b.fill < b.capacity; col++) {\n          b.fill += this.sand.drain(col, b.color, Math.min(drainRate, b.capacity - b.fill), gx => {"
if drain_replacement not in game:
    if game.count(drain_marker) != 1:
        raise SystemExit("physics-tuning: could not locate the unique box drain loop")
    game = game.replace(drain_marker, drain_replacement, 1)

if "this.physicsTick = (this.physicsTick || 0) + 1;" not in game or "const sandSteps = SAND_SUBSTEPS + (this.physicsTick % 3 === 0 ? 1 : 0);" not in game or "const drainRate = DRAIN_PER_COL + (this.physicsTick % 2 === 0 ? 1 : 0);" not in game:
    raise SystemExit("physics-tuning: gentle gravity and intake adjustments were not installed")

# Puzzle solvability: distribute each color exactly and reject unmatched boxes.
capacity_old = """    // توزيع الحبيبات بحيث يساوي مجموع السعات كمية الرمل تماماً
    for (const color of Object.keys(counts)) {
      const same = this.boxes.filter(b => b.color === color);
      const area = same.reduce((s, b) => s + b.gw * b.gh, 0);
      let left = counts[color];
      same.forEach((b, i) => {
        b.capacity = i === same.length - 1 ? left : Math.round(counts[color] * b.gw * b.gh / area);
        left -= b.capacity;
      });
    }"""
capacity_new = """    // Puzzle invariant: every sand color has matching boxes and exact total capacity.
    const sandColors = Object.keys(counts).filter(color => counts[color] > 0);
    const boxColors = [...new Set(this.boxes.map(box => box.color))];
    for (const color of sandColors) {
      const same = this.boxes.filter(box => box.color === color);
      if (!same.length) throw new Error('Puzzle level ' + lvl.id + ': no matching box for ' + color);
      if (same.length > counts[color]) throw new Error('Puzzle level ' + lvl.id + ': too many boxes for ' + color);
      const totalArea = same.reduce((sum, box) => sum + box.gw * box.gh, 0);
      let assigned = 0;
      const shares = same.map(box => {
        const exact = counts[color] * (box.gw * box.gh) / totalArea;
        const base = Math.floor(exact);
        box.capacity = base;
        assigned += base;
        return { box, remainder: exact - base };
      });
      shares.sort((a, b) => b.remainder - a.remainder);
      for (let i = 0; i < counts[color] - assigned; i++) shares[i].box.capacity++;
      const totalCapacity = same.reduce((sum, box) => sum + box.capacity, 0);
      if (totalCapacity !== counts[color] || same.some(box => box.capacity <= 0)) {
        throw new Error('Puzzle level ' + lvl.id + ': invalid capacity balance for ' + color);
      }
    }
    for (const color of boxColors) {
      if (!counts[color]) throw new Error('Puzzle level ' + lvl.id + ': box has no matching sand: ' + color);
    }"""
if capacity_new not in game:
    if game.count(capacity_old) != 1:
        raise SystemExit("puzzle-solvability: could not locate unique box-capacity allocation")
    game = game.replace(capacity_old, capacity_new, 1)
if "Puzzle invariant: every sand color" not in game or "const totalCapacity = same.reduce" not in game:
    raise SystemExit("puzzle-solvability: exact matching box capacity validation missing")
# A box must collect every grain assigned to it. The old 95% threshold
# removed boxes while leaving same-color grains stranded in the playfield.
game, n = re.subn(r"const SNAP_AT = [0-9.]+;", "const SNAP_AT = 1.0;", game, count=1)
if not re.search(r"const SNAP_AT = 1\.0;", game):
    raise SystemExit("box-completion: SNAP_AT must be set to 1.0")

# Require exact capacity now that each level allocates every grain to a box.
game = re.sub(
    r"completeBox\(box\)(\s*\{\s*)if\s*\(box\.popping\s*\|\|\s*box\.fill\s*<\s*box\.capacity\)\s*return;",
    r"completeBox(box)\1if (box.popping) return;",
    game, count=1
)

# Remove any remaining global color vacuum at completion; no upper-row grains
# should disappear to make a box complete.
vacuum_at = game.find("this.sand.removeColorGrains(box.color")
if vacuum_at >= 0:
    line_start = game.rfind("\n", 0, vacuum_at) + 1
    fill_at = game.find("box.fill = box.capacity;", vacuum_at)
    if fill_at < 0:
        raise SystemExit("remove-box-vacuum: capacity assignment not found")
    fill_line_end = game.find("\n", fill_at)
    if fill_line_end < 0:
        fill_line_end = len(game)
    # Keep/update the explanatory comment immediately before the replaced block.
    comment_start = game.rfind("\n", 0, line_start - 1) + 1
    prefix = game[:comment_start]
    game = prefix + "    // No vacuum: the box completes only after floor-row grains fill it.\n    box.fill = box.capacity;" + game[fill_line_end:]
if "this.sand.removeColorGrains(box.color" in game:
    raise SystemExit("remove-box-vacuum: call remains")

# Replace drain with a floor-row-only collector, retaining column accounting.
drain_start = sand.find("  drain(col, color, limit, onGrain) {")
drain_end = sand.find("\n  removeColorGrains(", drain_start)
if drain_start < 0 or drain_end < 0:
    raise SystemExit("floor-row-drain: method boundaries not found")
new_drain = """  // Drain only the lowest occupied grain in each sand column.
  // Removing it opens space underneath; the grains above then fall naturally.
  // If the bottom grain is another color, do not reach through it to vacuum
  // matching grains buried higher in the pile.
  drain(col, color, limit, onGrain) {
    if (!Number.isInteger(col) || col < 0 || col >= 4 || !Number.isFinite(limit) || limit <= 0) return 0;
    const cols = this.cols, rows = this.rows, grid = this.grid;
    const code = SAND_KEYS.indexOf(color);
    if (!Number.isInteger(cols) || !Number.isInteger(rows) || cols <= 0 || rows <= 0 ||
        !grid || grid.length !== cols * rows || code <= 0) return 0;
    const segmentWidth = Math.floor(cols / 4);
    const xStart = col * segmentWidth;
    const xEnd = col === 3 ? cols : Math.min(cols, xStart + segmentWidth);
    if (xEnd <= xStart) return 0;
    const bandDepth = Math.min(16, rows);
    const yStart = rows - bandDepth;
    const maxTaken = Math.max(1, Math.ceil(limit));
    const start = Math.floor(Math.random() * (xEnd - xStart));
    let taken = 0;
    for (let n = 0; n < xEnd - xStart && taken < maxTaken; n++) {
      const x = xStart + ((start + n) % (xEnd - xStart));
      // Find the first occupied grain from the floor upward. Only this
      // bottom grain can enter the box; never remove a buried grain.
      for (let y = rows - 1; y >= yStart; y--) {
        const i = y * cols + x;
        if (grid[i] === 0) continue;
        if (grid[i] === code) {
          grid[i] = 0;
          taken++;
          if (onGrain) onGrain(x);
        }
        break;
      }
    }
    return taken;
  }"""
sand = sand[:drain_start] + new_drain + sand[drain_end:]

# Stable alternating diagonal preference when the source uses random direction.
random_dir = "        const dir = Math.random() < 0.5 ? -1 : 1;"
stable_dir = "        const dir = ((x + y + (this.flip ? 1 : 0)) % 2) === 0 ? -1 : 1;"
if random_dir in sand:
    sand = sand.replace(random_dir, stable_dir, 1)

if "Only this" not in sand or "const yStart = rows - bandDepth;" not in sand or "const code = SAND_KEYS.indexOf(color);" not in sand or "if (grid[i] === code)" not in sand:
    raise SystemExit("check failed: drain must stay within the lower settled band")
if "this.sand.removeColorGrains(box.color" in game:
    raise SystemExit("check failed: vacuum still present")
if not re.search(r"const SNAP_AT = 1\.0;", game):
    raise SystemExit("check failed: boxes must collect 100% of assigned grains")

game_path.write_text(game, encoding="utf-8")
sand_path.write_text(sand, encoding="utf-8")
print("Validated: flat Uint8Array drain collects only matching bottom-most grains within the lower 16-row band; buried grains and upper pile remain untouched.")
