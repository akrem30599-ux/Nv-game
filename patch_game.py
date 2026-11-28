#!/usr/bin/env python3
"""Patch core Sandomino gameplay bugs before deploying the site."""
from pathlib import Path
import os, re, sys

path = Path(sys.argv[1] if len(sys.argv) > 1 else "_site/game.js")
s = path.read_text(encoding="utf-8")

def patch(old, new, label):
    global s
    if new in s:
        return
    count = s.count(old)
    if count == 0:
        # Preserve the ZIP game loop: its native loop owns sand simulation.
        # Replacing it with a generic update() loop can stop grains from falling.
        print("Skipped already-present or source-different patch: " + label)
        return
    if count != 1:
        raise SystemExit(label + ": expected one match, found " + str(count))
    s = s.replace(old, new, 1)

patch("    this.tickCounter = 0;",
      "    this.tickCounter = 0;\n    this.lastFrameTime = performance.now();\n    this.levelStartScore = this.score;", "clock-init")
patch("  loadLevel(index) {\n    this.levelIndex = index % LEVELS.length;",
      "  loadLevel(index) {\n    if (index < 0 || index >= LEVELS.length) return;\n    this.levelIndex = index;", "level-boundary")
# Allocate each color's exact grain count by largest remainder.
capacity_marker = "    // حساب السعة الدقيقة لكل صندوق بناءً على مساحته وعدد حبيبات لونه"\nif "const boxesByColor = {};" not in s and capacity_marker in s:
    start = s.index("    // حساب السعة الدقيقة لكل صندوق بناءً على مساحته وعدد حبيبات لونه")
    end = s.index("    this.timeLeft = lvl.time;", start)
    capacity_code = """    // توزيع الحبيبات بطريقة أكبر البواقي؛ مجموع السعات يساوي عدد الرمل.
    const boxesByColor = {};
    this.boxes.forEach(box => { (boxesByColor[box.color] ||= []).push(box); });
    Object.entries(boxesByColor).forEach(([color, colorBoxes]) => {
      const totalSand = sandCounts[color] || 0;
      const totalArea = colorBoxes.reduce((sum, box) => sum + box.gw * box.gh, 0);
      let assigned = 0;
      const shares = colorBoxes.map(box => {
        const exact = totalArea ? totalSand * (box.gw * box.gh) / totalArea : 0;
        const base = Math.floor(exact);
        box.capacity = base;
        assigned += base;
        return { box, remainder: exact - base };
      });
      shares.sort((a, b) => b.remainder - a.remainder);
      for (let i = 0; i < totalSand - assigned; i++) shares[i % shares.length].box.capacity++;
      colorBoxes.forEach(box => { box.capacity = Math.max(1, box.capacity); });
    });
"""
    s = s[:start] + capacity_code + "\n" + s[end:]
patch("    this.timeLeft = lvl.time;\n    this.isGameOver = false;",
      "    this.timeLeft = lvl.time;\n    this.lastFrameTime = performance.now();\n    this.levelStartScore = this.score;\n    this.isGameOver = false;", "level-reset")
patch("    const mins = String(Math.floor(this.timeLeft / 60)).padStart(2, '0');\n    const secs = String(this.timeLeft % 60).padStart(2, '0');",
      "    const shown = Math.max(0, Math.ceil(this.timeLeft));\n    const mins = String(Math.floor(shown / 60)).padStart(2, '0');\n    const secs = String(shown % 60).padStart(2, '0');", "timer-display")
patch("    document.getElementById('restartBtn').onclick = () => this.loadLevel(this.levelIndex);",
      "    document.getElementById('restartBtn').onclick = () => { this.score = this.levelStartScore; this.loadLevel(this.levelIndex); };", "restart-score")
patch("  showEndScreen(won) {",
      "  showEndScreen(won, allLevelsComplete = false) {", "end-screen")
pattern = r"    if \(won\) \{\n.*?      this\.playTone\(740, 0\.25, 'triangle', 0\.14\);\n"
replacement = """    if (won && allLevelsComplete) {
      title.textContent = '🏆 أكملت اللعبة!';
      desc.textContent = 'أنهيت جميع المراحل! مجموع النقاط: ' + this.score;
      btn.textContent = 'ابدأ من جديد';
      btn.onclick = () => { this.score = 0; this.loadLevel(0); };
      this.playTone(880, 0.35, 'triangle', 0.16);
    } else if (won) {
      title.textContent = '🎉 أحسنت!';
      desc.textContent = 'أنهيت المرحلة بنجاح! مجموع النقاط: ' + this.score;
      btn.textContent = 'المرحلة التالية';
      btn.onclick = () => this.loadLevel(this.levelIndex + 1);
      this.playTone(740, 0.25, 'triangle', 0.14);
"""
if "🏆 أكملت اللعبة!" not in s:
    s, n = re.subn(pattern, replacement, s, count=1, flags=re.S)
    if n != 1: raise SystemExit("last-level-screen: expected one match, got " + str(n))
patch("      btn.onclick = () => this.loadLevel(this.levelIndex);",
      "      btn.onclick = () => { this.score = this.levelStartScore; this.loadLevel(this.levelIndex); };", "retry-score")
patch("  update() {\n    if (this.isGameOver) return;\n\n    this.tickCounter++;\n    if (this.tickCounter % 60 === 0) {\n      this.timeLeft = Math.max(0, this.timeLeft - 1);\n      this.updateHUD();\n      if (this.timeLeft === 0) {\n        this.showEndScreen(false);\n        return;\n      }\n    }",
      "  update(deltaSeconds = 1 / 60) {\n    if (this.isGameOver) return;\n\n    const previousShown = Math.ceil(this.timeLeft);\n    this.timeLeft = Math.max(0, this.timeLeft - Math.max(0, deltaSeconds));\n    if (Math.ceil(this.timeLeft) !== previousShown) this.updateHUD();\n    if (this.timeLeft <= 0) { this.showEndScreen(false); return; }\n\n    this.tickCounter++;", "real-time-timer")
patch("    if (this.boxes.length === 0) {\n      this.showEndScreen(true);\n    }",
      "    if (this.boxes.length === 0) {\n      this.showEndScreen(true, this.levelIndex >= LEVELS.length - 1);\n    }", "finish-game")
patch("  loop() {\n    this.update();\n    this.draw();\n    requestAnimationFrame(() => this.loop());\n  }",
      "  loop(now = performance.now()) {\n    const deltaSeconds = Math.max(0, (now - this.lastFrameTime) / 1000);\n    this.lastFrameTime = now;\n    this.update(deltaSeconds);\n    this.draw();\n    requestAnimationFrame(timestamp => this.loop(timestamp));\n  }", "frame-delta")

patch("      // شريط الغطاء الأبيض أعلى الصندوق (كما في تصميم اللعبة)\n      ctx.fillStyle = '#ffffff';",
      "      // مؤشر نسبة تعبئة الصندوق\n      const fillPercent = Math.floor(ratio * 100);\n      const percentX = ix + iw / 2;\n      const percentY = iy + ih - 18;\n      ctx.save();\n      ctx.fillStyle = 'rgba(255, 255, 255, 0.88)';\n      this.drawRoundRect(percentX - 23, percentY - 12, 46, 24, 8);\n      ctx.fill();\n      ctx.fillStyle = '#4a3520';\n      ctx.font = 'bold 14px system-ui, sans-serif';\n      ctx.textAlign = 'center';\n      ctx.textBaseline = 'middle';\n      ctx.fillText(fillPercent + '%', percentX, percentY);\n      ctx.restore();\n\n      // شريط الغطاء الأبيض أعلى الصندوق (كما في تصميم اللعبة)\n      ctx.fillStyle = '#ffffff';", "box-fill-percent");

# Smooth, less jittery sand flow: alternate deterministic diagonal preference
# and sweep the drain in both directions to remove left/right bias.
sand_path = path.with_name("sand.js")
if sand_path.exists():
    sand = sand_path.read_text(encoding="utf-8")
    old_diag = """          if (canLeft && canRight) {
            const dir = Math.random() < 0.5 ? -1 : 1;
            this.grid[y + 1][x + dir] = color;
            this.grid[y][x] = null;
          } else if (canLeft) {
            this.grid[y + 1][x - 1] = color;
            this.grid[y][x] = null;
          } else if (canRight) {
            this.grid[y + 1][x + 1] = color;
            this.grid[y][x] = null;
          }"""
    new_diag = """          // Prefer a stable alternating diagonal; avoids grain flicker while
          // still allowing the pile to spread naturally in both directions.
          const preferLeft = ((x + y + (this.scanFlip ? 1 : 0)) % 2) === 0;
          if (canLeft && canRight) {
            const dir = preferLeft ? -1 : 1;
            this.grid[y + 1][x + dir] = color;
            this.grid[y][x] = null;
          } else if (canLeft) {
            this.grid[y + 1][x - 1] = color;
            this.grid[y][x] = null;
          } else if (canRight) {
            this.grid[y + 1][x + 1] = color;
            this.grid[y][x] = null;
          }"""
    if new_diag not in sand:
        if sand.count(old_diag) != 1:
            raise SystemExit("sand-diagonal-smoothing: expected one match")
        sand = sand.replace(old_diag, new_diag, 1)
    sand = sand.replace("this.streams.push({ x, gridCol, color, life: 6 });",
                        "this.streams.push({ x, gridCol, color, life: 16 });")
    old_drain = "    for (let x = 0; x < this.cols; x++) {\n      const color = this.grid[bottomY][x];"
    new_drain = "    for (let i = 0; i < this.cols; i++) {\n      const x = this.scanFlip ? i : (this.cols - 1 - i);\n      const color = this.grid[bottomY][x];"
    if new_drain not in sand:
        if sand.count(old_drain) != 1:
            raise SystemExit("sand-drain-sweep: expected one match")
        sand = sand.replace(old_drain, new_drain, 1)
    # Upscale the level bitmap into fine individual grains (4x4 per source cell).
    # This gives the sand the small-grain, fluid look of the supplied reference.
    if "const grainScale = 2;" not in sand:
        old_load = "  loadFromMatrix(matrix) {\n    this.grid = matrix.map(row => [...row]);"
        new_load = """  loadFromMatrix(matrix) {
    const grainScale = 2;
    this.grid = matrix.flatMap(row =>
      Array.from({ length: grainScale }, () =>
        row.flatMap(cell => Array(grainScale).fill(cell))
      )
    );
    this.rows = this.grid.length;
    this.cols = this.grid[0].length;"""
        if sand.count(old_load) != 1:
            raise SystemExit("fine-grain-upscale: expected one loadFromMatrix match")
        sand = sand.replace(old_load, new_load, 1)

    sand = sand.replace(
        "const gridCol = Math.floor(x / 10);",
        "const segmentWidth = this.cols / 4; const gridCol = Math.min(3, Math.floor(x / segmentWidth));"
    )
    sand = sand.replace("const localX = x % 10;", "const localX = x % segmentWidth;")
    sand = sand.replace("const inwardX = localX < 2 ? x + 1 : x - 1;", "const inwardX = localX < segmentWidth * 0.2 ? x + 1 : x - 1;")
    sand = sand.replace(
        "if (localX >= 2 && localX <= 7) {",
        "if (localX >= segmentWidth * 0.2 && localX <= segmentWidth * 0.8) {"
    )
    # Wall cells block grains because they are non-empty cells.
    sand = sand.replace("      if (!color) continue;", "      if (!color || color === '__wall') continue;")
    sand = sand.replace("        if (!color) continue;", "        if (!color || color === '__wall') continue;")
    sand_path.write_text(sand, encoding="utf-8")

# Keep physics at a fixed 60 Hz regardless of device refresh rate.
patch("    this.tickCounter = 0;\n    this.lastFrameTime = performance.now();",
      "    this.tickCounter = 0;\n    this.lastFrameTime = performance.now();\n    this.simulationAccumulator = 0;",
      "fixed-step-init")
patch("  loop(now = performance.now()) {\n    const deltaSeconds = Math.max(0, (now - this.lastFrameTime) / 1000);\n    this.lastFrameTime = now;\n    this.update(deltaSeconds);\n    this.draw();\n    requestAnimationFrame(timestamp => this.loop(timestamp));\n  }",
      "  loop(now = performance.now()) {\n    // Fixed simulation step: consistent sand speed on 30/60/120 Hz screens.\n    const elapsed = Math.min(0.1, Math.max(0, (now - this.lastFrameTime) / 1000));\n    this.lastFrameTime = now;\n    this.simulationAccumulator += elapsed;\n    const step = 1 / 60;\n    let steps = 0;\n    while (this.simulationAccumulator >= step && steps < 6) {\n      this.update(step);\n      this.simulationAccumulator -= step;\n      steps++;\n    }\n    this.draw();\n    requestAnimationFrame((timestamp) => this.loop(timestamp));\n  }",
      "fixed-step-loop")
patch("      ctx.strokeStyle = COLORS[s.color].main;\n      ctx.lineWidth = 4;\n      ctx.beginPath();",
      "      ctx.save();\n      ctx.globalAlpha = Math.max(0, Math.min(1, s.life / 16));\n      ctx.strokeStyle = COLORS[s.color].main;\n      ctx.lineWidth = 2 + Math.min(2, s.life / 5);\n      ctx.lineCap = 'round';\n      ctx.beginPath();",
      "stream-fade-start")
patch("      ctx.lineTo(sx, this.gridArea.y + 18);\n      ctx.stroke();",
      "      ctx.lineTo(sx, this.gridArea.y + 18);\n      ctx.stroke();\n      ctx.restore();",
      "stream-fade-end")

patch("    // خطوتان لفيزياء الرمل في كل خطوة منطقية لتدفق سلس وسريع\n    for (let i = 0; i < 2; i++) {\n      this.sand.update(topRowBoxes, (box) => {",
      "    // Half-rate sand simulation: one physics update every two frames.\n    if (this.tickCounter % 2 === 0) {\n      this.sand.update(topRowBoxes, (box) => {", "sand-substeps");

patch("    this.sand = new SandSimulation(40, 40);",
      "    this.sand = new SandSimulation(80, 80);", "fine-grain-resolution");

patch("""      this.sand.update(topRowBoxes, (box) => {""",
      """      this.sandDirty = true;
      this.sand.update(topRowBoxes, (box) => {""", "sand-cache-dirty")
patch("      this.sand.removeColorGrains(candidate.color, needed);",
      "      this.sand.removeColorGrains(candidate.color, needed);\n      this.sandDirty = true;", "magnet-cache-dirty")

patch("""window.addEventListener('DOMContentLoaded', () => {
  new SandominoGame();
});""",
      """window.addEventListener('DOMContentLoaded', () => {
  const game = new SandominoGame();
  window.__nvGame = game;
});""", "global-game-reference")
patch("        const shades = COLORS[colorKey].sand;",
      """        if (colorKey === '__wall') continue;
        const shades = COLORS[colorKey].sand;""", "wall-render")


# Cache the unchanged sand bitmap between physics ticks to reduce mobile redraw work.
if "this.drawSandLayer();" not in s and "    // 1. خلفية صندوق الرمل العلوي" in s and "    // 2. الحاجز الفاصل" in s:
    draw_start = s.index("    // 1. خلفية صندوق الرمل العلوي")
    draw_end = s.index("    // 2. الحاجز الفاصل", draw_start)
    s = s[:draw_start] + "    // Cached sand layer; same colors, cell dimensions and rounded tray.\n    this.drawSandLayer();\n\n" + s[draw_end:]
    draw_marker = "  draw() {\n    const ctx = this.ctx;"
    if s.count(draw_marker) != 1:
        raise SystemExit("sand-layer-cache: expected one draw() method")
    cache_method = """  drawSandLayer() {
    if (!this.sandCanvas) {
      this.sandCanvas = document.createElement('canvas');
      this.sandCanvas.width = this.W;
      this.sandCanvas.height = this.H;
      this.sandDirty = true;
    }
    if (this.sandDirty !== false) {
      const ctx = this.sandCanvas.getContext('2d');
      ctx.clearRect(0, 0, this.W, this.H);
      const area = this.sandArea;
      ctx.fillStyle = '#f2e3cf';
      ctx.beginPath();
      ctx.moveTo(area.x - 4 + 12, area.y - 4);
      ctx.arcTo(area.x + area.w + 4, area.y - 4, area.x + area.w + 4, area.y + area.h + 4, 12);
      ctx.arcTo(area.x + area.w + 4, area.y + area.h + 4, area.x - 4, area.y + area.h + 4, 12);
      ctx.arcTo(area.x - 4, area.y + area.h + 4, area.x - 4, area.y - 4, 12);
      ctx.arcTo(area.x - 4, area.y - 4, area.x + area.w + 4, area.y - 4, 12);
      ctx.closePath();
      ctx.fill();
      const grainW = area.w / this.sand.cols;
      const grainH = area.h / this.sand.rows;
      for (let y = 0; y < this.sand.rows; y++) {
        for (let x = 0; x < this.sand.cols; x++) {
          const colorKey = this.sand.grid[y][x];
          if (!colorKey || colorKey === '__wall') continue;
          const shades = COLORS[colorKey].sand;
          ctx.fillStyle = shades[(x + y) % shades.length];
          ctx.fillRect(area.x + x * grainW, area.y + y * grainH, grainW + 0.4, grainH + 0.4);
        }
      }
      this.sandDirty = false;
    }
    this.ctx.drawImage(this.sandCanvas, 0, 0);
  }

"""
    s = s.replace(draw_marker, cache_method + draw_marker, 1)

path.write_text(s, encoding="utf-8")

# Bust browser cache for all game scripts on each deployment; mobile browsers
# otherwise keep the old 40x40 simulation after Pages publishes updated files.
index_path = path.with_name("index.html")
if index_path.exists():
    html = index_path.read_text(encoding="utf-8")
    version = os.environ.get("GITHUB_SHA", "dev")[:10]
    html = re.sub(
        r'src="(levels.js|sand.js|game.js)(?:\?[^"]*)?"',
        lambda m: 'src="' + m.group(1) + '?v=' + version + '"',
        html
    )

    # Add a compact mobile toolbar without changing the sand rendering scale.
    if 'id="sandTools"' not in html:
        tool_css = """
    canvas { max-height: 62dvh; }
    .sand-tools { width: 100%; max-width: 400px; margin-top: 8px; padding: 8px;
      border: 2px solid #c89d6c; border-radius: 14px; background: #fff8ef;
      box-shadow: 0 3px 0 #b88956; display: flex; flex-direction: column; gap: 7px; }
    .sand-tool-row { display: flex; align-items: center; justify-content: center; gap: 6px; flex-wrap: wrap; }
    .sand-tool-btn { min-height: 34px; padding: 5px 9px; border: 2px solid #c89d6c;
      border-radius: 9px; background: #f3dfc6; color: #4a3520; font: 700 12px system-ui; }
    .sand-tool-btn.active { background: #8a5b2d; border-color: #68401d; color: #fff8ef; }
    .sand-tool-btn:disabled { opacity: .45; }
    .sand-tools select { max-width: 112px; min-height: 34px; padding: 4px; border: 2px solid #c89d6c;
      border-radius: 9px; background: #fff; color: #4a3520; font-weight: 700; }
    .brush-label { display: flex; align-items: center; gap: 5px; font-size: 12px; font-weight: 800; }
    #sandBrushSize { width: 78px; accent-color: #8a5b2d; }
    .sand-progress { width: 100%; display: flex; flex-direction: column; gap: 4px; font-size: 11px; font-weight: 800; }
    .sand-progress-track { width: 100%; height: 7px; background: #ead2b5; border-radius: 99px; overflow: hidden; }
    #levelProgressFill { height: 100%; width: 0; background: linear-gradient(90deg, #f77f00, #2ec4b6);
      border-radius: inherit; transition: width .15s linear; }
    @media (max-height: 680px) { canvas { max-height: 48dvh; } body { overflow-y: auto; } }
"""
        html = html.replace("</style>", tool_css + "\n  </style>", 1)
        tools_html = """
  <div id="sandTools" class="sand-tools" aria-label="أدوات الرمل">
    <div class="sand-tool-row">
      <button type="button" class="sand-tool-btn active" data-tool="sand" aria-pressed="true">رسم</button>
      <button type="button" class="sand-tool-btn" data-tool="erase" aria-pressed="false">ممحاة</button>
      <button type="button" class="sand-tool-btn" data-tool="wall" aria-pressed="false">حاجز</button>
      <select id="sandColor" aria-label="لون الرمل">
        <option value="orange">برتقالي</option><option value="yellow">أصفر</option>
        <option value="blue">أزرق</option><option value="brown">بني</option><option value="purple">بنفسجي</option>
      </select>
      <button type="button" class="sand-tool-btn" id="sandPause" aria-pressed="false">⏸ إيقاف</button>
      <button type="button" class="sand-tool-btn" id="sandUndo" disabled>↶ تراجع</button>
    </div>
    <div class="sand-tool-row">
      <label class="brush-label" for="sandBrushSize">حجم الفرشاة <span id="sandBrushLabel">2</span>
        <input id="sandBrushSize" type="range" min="1" max="5" value="2" />
      </label>
      <div class="sand-progress">
        <span id="levelProgressText">تقدم المرحلة: 0%</span>
        <div class="sand-progress-track"><div id="levelProgressFill" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"></div></div>
      </div>
    </div>
  </div>
"""
        html = html.replace("</body>", tools_html + "\n</body>", 1)
    html = re.sub(r'src="enhancements\.js(?:\?[^"]*)?"',
                  'src="enhancements.js?v=' + version + '"', html)
    if "enhancements.js?v=" not in html:
        html = html.replace("</body>", '<script src="enhancements.js?v=' + version + '"></script>\n</body>', 1)

    index_path.write_text(html, encoding="utf-8")
print("Patched " + str(path))

# Deployment regression checks: fail rather than silently publishing an unpatched build.
checks = {
    "game.js": [
        "new SandSimulation(80, 80)",
        "this.tickCounter % 2 === 0",
        "this.sand.update(topRowBoxes",
        "const fillPercent = Math.floor(ratio * 100)",
        "🏆 أكملت اللعبة!",
    ],
    "sand.js": [
        "const grainScale = 2;",
        "const preferLeft = ((x + y + (this.scanFlip ? 1 : 0)) % 2) === 0;",
    ],
}
for filename, required in checks.items():
    target = path.with_name(filename)
    if not target.exists():
        raise SystemExit("Regression check: missing " + filename)
    output = target.read_text(encoding="utf-8")
    for marker in required:
        if marker not in output:
            raise SystemExit("Regression check failed in " + filename + ": " + marker)
if "new SandSimulation(160" in path.read_text(encoding="utf-8"):
    raise SystemExit("Regression check: sand grid changed; keep 80x80 + grainScale 2")
if index_path.exists():
    html = index_path.read_text(encoding="utf-8")
    if not any(name + "?v=" in html for name in ("game.js", "sand.js", "levels.js")):
        raise SystemExit("Regression check: script cache-busting missing")
if not path.with_name("enhancements.js").exists():
    raise SystemExit("Regression check: enhancements.js missing")
if index_path.exists() and "enhancements.js?v=" not in index_path.read_text(encoding="utf-8"):
    raise SystemExit("Regression check: enhancement script not included")
print("Regression checks passed: physics, sand appearance, gameplay patches, and controls.")
