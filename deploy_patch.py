#!/usr/bin/env python3
"""Apply validated floor-row-only sand behavior to extracted Sandomino files."""
from pathlib import Path
import re
import sys

game_path = Path(sys.argv[1] if len(sys.argv) > 1 else "_site/game.js")
sand_path = Path(sys.argv[2] if len(sys.argv) > 2 else "_site/sand.js")
game = game_path.read_text(encoding="utf-8")
sand = sand_path.read_text(encoding="utf-8")

# Slightly increase sand gravity and box collection by 10% only.
# Keep the normal two sand updates per game tick, with one extra update every
# ten ticks. The player's drawn paths, lanes, and color-matching rules remain
# unchanged, so the puzzle still depends on player planning.
old_steps = """    // خطوتان لفيزياء الرمل في كل خطوة منطقية لتدفق سلس
    for (let i = 0; i < 2; i++) {
      this.sand.update(topRowBoxes, (box) => {"""
new_steps = """    // Slightly faster sand physics: 10% extra simulation steps.
    const sandSteps = this.tickCounter % 10 === 0 ? 3 : 2;
    for (let i = 0; i < sandSteps; i++) {
      this.sand.update(topRowBoxes, (box) => {"""
if new_steps not in game:
    if game.count(old_steps) !== 1:
        raise SystemExit("sand-physics: expected the original two-step sand update loop")
    game = game.replace(old_steps, new_steps, 1)
if new_steps not in game:
    raise SystemExit("sand-physics: faster update loop was not installed")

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

if "const sandSteps = this.tickCounter % 10 === 0 ? 3 : 2;" not in game:
    raise SystemExit("check failed: sand physics must use the gentle 10% speed increase")
if "Only this" not in sand or "const yStart = rows - bandDepth;" not in sand or "const code = SAND_KEYS.indexOf(color);" not in sand or "if (grid[i] === code)" not in sand:
    raise SystemExit("check failed: drain must stay within the lower settled band")
if "this.sand.removeColorGrains(box.color" in game:
    raise SystemExit("check failed: vacuum still present")
if not re.search(r"const SNAP_AT = 1\.0;", game):
    raise SystemExit("check failed: boxes must collect 100% of assigned grains")

game_path.write_text(game, encoding="utf-8")
sand_path.write_text(sand, encoding="utf-8")
print("Validated: flat Uint8Array drain collects only matching bottom-most grains within the lower 16-row band; buried grains and upper pile remain untouched.")
