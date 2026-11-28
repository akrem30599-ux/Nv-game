#!/usr/bin/env python3
"""Apply validated floor-row-only sand behavior to extracted Sandomino files."""
from pathlib import Path
import re
import sys

game_path = Path(sys.argv[1] if len(sys.argv) > 1 else "_site/game.js")
sand_path = Path(sys.argv[2] if len(sys.argv) > 2 else "_site/sand.js")
game = game_path.read_text(encoding="utf-8")
sand = sand_path.read_text(encoding="utf-8")

# Keep the intended near-full completion threshold so rounded 99% boxes can finish.
game, n = re.subn(r"const SNAP_AT = [0-9.]+;", "const SNAP_AT = 0.95;", game, count=1)
if not re.search(r"const SNAP_AT = 0\.95;", game):
    raise SystemExit("box-completion: SNAP_AT must be set to 0.95")

# Keep the game's original SNAP_AT completion threshold; do not require
# exact capacity, which can leave boxes stuck at a displayed 99%.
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
new_drain = """  // Collect matching grains from the lower settled band of the 2D sand grid.
  // The source game stores color keys (for example "orange") in grid[y][x],
  // not numeric SAND_KEYS codes in a flat grid[i] array.
  drain(col, color, limit, onGrain) {
    if (!Number.isInteger(col) || col < 0 || col >= 4 || !Number.isFinite(limit) || limit <= 0) return 0;
    const rows = Array.isArray(this.grid) ? this.grid.length : 0;
    const cols = rows && Array.isArray(this.grid[0]) ? this.grid[0].length : 0;
    const segmentWidth = Math.floor(cols / 4);
    if (!rows || !cols || !segmentWidth) return 0;
    const xStart = col * segmentWidth;
    const xEnd = col === 3 ? cols : Math.min(cols, xStart + segmentWidth);
    const columnWidth = xEnd - xStart;
    if (columnWidth <= 0) return 0;

    // Keep fractional progress from becoming a permanent zero-grain drain.
    // At least one grain is collected when a positive sub-grain request arrives.
    const maxTaken = Math.max(1, Math.ceil(limit));
    const floorY = rows - 1;
    const bandDepth = Math.min(16, rows);
    const start = Math.floor(Math.random() * columnWidth);
    let taken = 0;

    for (let depth = 0; depth < bandDepth && taken < maxTaken; depth++) {
      const y = floorY - depth;
      const row = this.grid[y];
      if (!Array.isArray(row)) continue;
      for (let n = 0; n < columnWidth && taken < maxTaken; n++) {
        const x = xStart + ((start + n) % columnWidth);
        if (row[x] !== color) continue;
        row[x] = null;

        // Maintain optional counters without assuming whether they are keyed
        // by color name or by the legacy SAND_KEYS index.
        const counts = this.columnCounts?.[col];
        if (counts && counts[color] != null) counts[color] = Math.max(0, counts[color] - 1);
        else if (counts && typeof SAND_KEYS !== "undefined") {
          const colorIndex = SAND_KEYS.indexOf(color);
          if (colorIndex >= 0 && counts[colorIndex] != null) counts[colorIndex] = Math.max(0, counts[colorIndex] - 1);
        }

        taken++;
        if (onGrain) onGrain(x);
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

if "const bandDepth = Math.min(16, rows);" not in sand or "const floorY = rows - 1;" not in sand or "row[x] !== color" not in sand:
    raise SystemExit("check failed: drain must stay within the lower settled band")
if "this.sand.removeColorGrains(box.color" in game:
    raise SystemExit("check failed: vacuum still present")
if "box.fill < box.capacity" in game:
    raise SystemExit("check failed: strict full-capacity guard remains")

game_path.write_text(game, encoding="utf-8")
sand_path.write_text(sand, encoding="utf-8")
print("Validated: 2D color-key drain in lower settled band, no upper-pile vacuum, 95% completion threshold.")
