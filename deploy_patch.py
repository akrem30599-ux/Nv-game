#!/usr/bin/env python3
"""Apply validated floor-row-only sand behavior to extracted Sandomino files."""
from pathlib import Path
import re
import sys

game_path = Path(sys.argv[1] if len(sys.argv) > 1 else "_site/game.js")
sand_path = Path(sys.argv[2] if len(sys.argv) > 2 else "_site/sand.js")
game = game_path.read_text(encoding="utf-8")
sand = sand_path.read_text(encoding="utf-8")

# Force exact-capacity completion (support any older threshold value).
game, n = re.subn(r"const SNAP_AT = [0-9.]+;", "const SNAP_AT = 1.0;", game, count=1)
if n != 1 and "const SNAP_AT = 1.0;" not in game:
    raise SystemExit("full-box-fill: SNAP_AT declaration not found")

# Prevent completeBox from finishing a partially filled box.
game, n = re.subn(
    r"(completeBox\(box\)\s*\{\s*)if\s*\(box\.popping\)\s*return;",
    r"\1if (box.popping || box.fill < box.capacity) return;",
    game, count=1
)
if n != 1 and "box.fill < box.capacity" not in game:
    raise SystemExit("complete-only-when-full: function guard not found")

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
new_drain = """  // Collect matching grains from the floor row only.
  drain(col, color, limit, onGrain) {
    const code = SAND_KEYS.indexOf(color);
    if (code <= 0 || limit <= 0 || col < 0 || col >= 4) return 0;
    const width = this.cols / 4;
    const y = this.rows - 1;
    const base = y * this.cols + col * width;
    const start = Math.random() * width | 0;
    let taken = 0;
    for (let n = 0; n < width && taken < limit; n++) {
      const x = (start + n * 7) % width;
      const i = base + x;
      if (this.grid[i] !== code) continue;
      this.grid[i] = 0;
      if (this.columnCounts?.[col]?.[code] != null) this.columnCounts[col][code]--;
      taken++;
      if (onGrain) onGrain(col * width + x);
    }
    return taken;
  }
"""
sand = sand[:drain_start] + new_drain + sand[drain_end:]

# Stable alternating diagonal preference when the source uses random direction.
random_dir = "        const dir = Math.random() < 0.5 ? -1 : 1;"
stable_dir = "        const dir = ((x + y + (this.flip ? 1 : 0)) % 2) === 0 ? -1 : 1;"
if random_dir in sand:
    sand = sand.replace(random_dir, stable_dir, 1)

if "const y = this.rows - 1;" not in sand or "const base = y * this.cols + col * width;" not in sand:
    raise SystemExit("check failed: drain not floor-row restricted")
if "this.sand.removeColorGrains(box.color" in game:
    raise SystemExit("check failed: vacuum still present")
if "box.fill < box.capacity" not in game:
    raise SystemExit("check failed: full-capacity completion guard missing")

game_path.write_text(game, encoding="utf-8")
sand_path.write_text(sand, encoding="utf-8")
print("Validated: floor-row-only drain, no vacuum, exact box capacity.")
