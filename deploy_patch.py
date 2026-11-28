#!/usr/bin/env python3
"""Apply small, source-checked Sandomino deployment fixes to extracted files."""
from pathlib import Path
import sys

game_path = Path(sys.argv[1] if len(sys.argv) > 1 else "_site/game.js")
sand_path = Path(sys.argv[2] if len(sys.argv) > 2 else "_site/sand.js")
game = game_path.read_text(encoding="utf-8")
sand = sand_path.read_text(encoding="utf-8")

def replace_once(source, old, new, label):
    count = source.count(old)
    if count == 0 and new in source:
        return source
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one source match, got {count}")
    return source.replace(old, new, 1)

# Do not auto-complete at 95% and vacuum the remaining grains from upper rows.
game = replace_once(game, "const SNAP_AT = 0.95;", "const SNAP_AT = 1.0;", "full-box-fill")
game = replace_once(
    game,
    "  completeBox(box) {\n    if (box.popping) return;",
    "  completeBox(box) {\n    if (box.popping || box.fill < box.capacity) return;",
    "complete-only-when-full",
)
old_vacuum = """    // شفط الحبيبات المتبقية من حصة هذا الصندوق مع تطايرها نحوه
    const rest = this.sand.removeColorGrains(box.color, box.capacity - box.fill);
    const sx = this.sandArea.w / this.sand.cols, sy = this.sandArea.h / this.sand.rows;
    rest.filter((_, i) => i % Math.ceil(rest.length / 60) === 0).forEach(g => {
      const x = this.sandArea.x + g.x * sx, y = this.sandArea.y + g.y * sy;
      this.particles.push({ x, y, vx: (cx - x) / 22, vy: (cy - y) / 22, g: 0, size: 3.5, color: COLORS[box.color].light, life: 22 });
    });
    box.fill = box.capacity;"""
new_vacuum = """    // No vacuum: grains are collected only by the floor-row drain.
    // The box reaches this function only after its exact capacity is filled.
    box.fill = box.capacity;"""
game = replace_once(game, old_vacuum, new_vacuum, "remove-box-vacuum")

# The drain may collect matching grains only from the bottom-most row.
drain_start = sand.find("  drain(col, color, limit, onGrain) {")
drain_end = sand.find("\n  // يزيل حبيبات من لون", drain_start)
if drain_start < 0 or drain_end < 0:
    raise SystemExit("floor-row-drain: drain method boundaries not found")
new_drain = """  // Collect matching grains from the floor row only.
  drain(col, color, limit, onGrain) {
    const code = SAND_KEYS.indexOf(color);
    if (code <= 0 || !this.columnCounts[col]?.[code] || limit <= 0) return 0;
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
      this.columnCounts[col][code]--;
      taken++;
      if (onGrain) onGrain(col * width + x);
    }
    return taken;
  }
"""
sand = sand[:drain_start] + new_drain + sand[drain_end:]

# Alternate diagonal preference deterministically to reduce grain jitter.
old_dir = "        const dir = Math.random() < 0.5 ? -1 : 1;"
new_dir = "        const dir = ((x + y + (this.flip ? 1 : 0)) % 2) === 0 ? -1 : 1;"
sand = replace_once(sand, old_dir, new_dir, "stable-diagonal-flow")

if "const SNAP_AT = 1.0;" not in game:
    raise SystemExit("check failed: boxes must require 100% fill")
if "removeColorGrains(box.color" in game:
    raise SystemExit("check failed: box completion still vacuums grains")
if "const y = this.rows - 1;" not in sand or "const base = y * this.cols + col * width;" not in sand:
    raise SystemExit("check failed: drain is not restricted to floor row")

game_path.write_text(game, encoding="utf-8")
sand_path.write_text(sand, encoding="utf-8")
print("Deployment patch passed: floor-row-only drain, no vacuum, exact box fill, stable diagonal flow.")
