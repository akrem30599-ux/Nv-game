#!/usr/bin/env python3
"""Patch core Sandomino gameplay bugs before deploying the site."""
from pathlib import Path
import re, sys

path = Path(sys.argv[1] if len(sys.argv) > 1 else "_site/game.js")
s = path.read_text(encoding="utf-8")

def patch(old, new, label):
    global s
    if new in s:
        return
    count = s.count(old)
    if count != 1:
        raise SystemExit(label + ": expected one match, found " + str(count))
    s = s.replace(old, new, 1)

patch("    this.tickCounter = 0;\n\n    this.bindEvents();",
      "    this.tickCounter = 0;\n    this.lastFrameTime = performance.now();\n    this.levelStartScore = this.score;\n\n    this.bindEvents();", "clock-init")
patch("  loadLevel(index) {\n    this.levelIndex = index % LEVELS.length;",
      "  loadLevel(index) {\n    if (index < 0 || index >= LEVELS.length) return;\n    this.levelIndex = index;", "level-boundary")
# Allocate each color's exact grain count by largest remainder.
if "const boxesByColor = {};" not in s:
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

path.write_text(s, encoding="utf-8")
print("Patched " + str(path))
