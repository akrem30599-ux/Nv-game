(() => {
  'use strict';
  const start = () => {
    const game = window.__nvGame;
    const canvas = document.getElementById('gameCanvas');
    const host = document.querySelector('.canvas-wrap');
    const tools = document.getElementById('sandTools');
    if (!game || !canvas || !host || !tools || tools.dataset.ready) return;
    tools.dataset.ready = '1';

    const modeButtons = Array.from(tools.querySelectorAll('[data-tool]'));
    const colorSelect = document.getElementById('sandColor');
    const sizeInput = document.getElementById('sandBrushSize');
    const sizeLabel = document.getElementById('sandBrushLabel');
    const pauseButton = document.getElementById('sandPause');
    const undoButton = document.getElementById('sandUndo');
    const progressText = document.getElementById('levelProgressText');
    const progressFill = document.getElementById('levelProgressFill');

    let mode = 'sand';
    let paused = false;
    let pointerDown = false;
    let lastCell = null;
    let undoGrid = null;
    let strokeSnapshot = null;
    let lastProgress = -1;
    let initialBoxCount = Math.max(1, game.boxes.length);

    const updateMode = () => {
      modeButtons.forEach(button => {
        const active = button.dataset.tool === mode;
        button.classList.toggle('active', active);
        button.setAttribute('aria-pressed', String(active));
      });
      canvas.style.cursor = mode === 'erase' ? 'cell' : mode === 'wall' ? 'crosshair' : 'copy';
    };
    const saveUndo = () => {
      undoGrid = game.sand.grid.map(row => row.slice());
      undoButton.disabled = false;
    };
    const updateProgress = () => {
      const done = Math.max(0, initialBoxCount - game.boxes.length);
      const pct = Math.max(0, Math.min(100, Math.round(done * 100 / initialBoxCount)));
      if (pct === lastProgress) return;
      lastProgress = pct;
      progressText.textContent = 'تقدم المرحلة: ' + pct + '%';
      progressFill.style.width = pct + '%';
      progressFill.setAttribute('aria-valuenow', String(pct));
    };

    modeButtons.forEach(button => button.addEventListener('click', () => {
      mode = button.dataset.tool;
      updateMode();
    }));
    sizeInput.addEventListener('input', () => {
      sizeLabel.textContent = sizeInput.value;
    });

    pauseButton.addEventListener('click', () => {
      paused = !paused;
      game.isPaused = paused;
      pauseButton.textContent = paused ? '▶ متابعة' : '⏸ إيقاف';
      pauseButton.setAttribute('aria-pressed', String(paused));
      pauseButton.classList.toggle('active', paused);
      if (!paused) game.lastTs = 0;
    });

    undoButton.addEventListener('click', () => {
      if (!undoGrid) return;
      game.sand.grid = undoGrid.map(row => row.slice());
      game.sandDirty = true;
      undoGrid = null;
      undoButton.disabled = true;
      game.playTone(380, 0.05, 'sine', 0.04);
    });

    const cellAt = event => {
      const pos = game.getCanvasPos(event);
      if (pos.x < game.sandArea.x || pos.x >= game.sandArea.x + game.sandArea.w ||
          pos.y < game.sandArea.y || pos.y >= game.sandArea.y + game.sandArea.h) return null;
      const cellW = game.sandArea.w / game.sand.cols;
      const cellH = game.sandArea.h / game.sand.rows;
      return {
        x: Math.floor((pos.x - game.sandArea.x) / cellW),
        y: Math.floor((pos.y - game.sandArea.y) / cellH)
      };
    };

    const paint = cell => {
      if (!cell || cell.x < 0 || cell.y < 0 || cell.x >= game.sand.cols || cell.y >= game.sand.rows) return;
      const radius = Math.max(0, Number(sizeInput.value) - 1);
      const value = mode === 'erase' ? null : mode === 'wall' ? '__wall' : colorSelect.value;
      for (let dy = -radius; dy <= radius; dy++) {
        for (let dx = -radius; dx <= radius; dx++) {
          if (dx * dx + dy * dy > radius * radius + 0.5) continue;
          const x = cell.x + dx;
          const y = cell.y + dy;
          if (x >= 0 && y >= 0 && x < game.sand.cols && y < game.sand.rows) {
            game.sand.grid[y][x] = value;
          }
        }
      }
      game.sandDirty = true;
    };

    const onPointerDown = event => {
      if (game.isGameOver || paused) return;
      const cell = cellAt(event);
      if (!cell) return;
      event.preventDefault();
      pointerDown = true;
      lastCell = cell;
      strokeSnapshot = game.sand.grid.map(row => row.slice());
      canvas.setPointerCapture?.(event.pointerId);
      paint(cell);
      game.playTone(mode === 'wall' ? 260 : 360, 0.035, 'sine', 0.025);
    };
    const onPointerMove = event => {
      if (!pointerDown || paused) return;
      const cell = cellAt(event);
      if (!cell) { lastCell = null; return; }
      event.preventDefault();
      if (!lastCell) paint(cell);
      else {
        const dx = cell.x - lastCell.x;
        const dy = cell.y - lastCell.y;
        const steps = Math.max(Math.abs(dx), Math.abs(dy), 1);
        for (let i = 1; i <= steps; i++) {
          paint({ x: Math.round(lastCell.x + dx * i / steps), y: Math.round(lastCell.y + dy * i / steps) });
        }
      }
      lastCell = cell;
    };
    const finishStroke = () => {
      if (!pointerDown) return;
      pointerDown = false;
      lastCell = null;
      if (strokeSnapshot) {
        undoGrid = strokeSnapshot;
        strokeSnapshot = null;
        undoButton.disabled = false;
      }
    };

    canvas.addEventListener('pointerdown', onPointerDown);
    canvas.addEventListener('pointermove', onPointerMove);
    canvas.addEventListener('pointerup', finishStroke);
    canvas.addEventListener('pointercancel', finishStroke);
    canvas.addEventListener('lostpointercapture', finishStroke);

    const originalLoadLevel = game.loadLevel.bind(game);
    game.loadLevel = function(index, restart) {
      const result = originalLoadLevel(index, restart);
      this.sandDirty = true;
      initialBoxCount = Math.max(1, this.boxes.length);
      undoGrid = null;
      undoButton.disabled = true;
      paused = false;
      this.isPaused = false;
      pauseButton.textContent = '⏸ إيقاف';
      pauseButton.classList.remove('active');
      updateProgress();
      return result;
    };

    const originalUpdate = game.update.bind(game);
    game.update = function(dt) {
      if (!this.isPaused) originalUpdate(dt);
      updateProgress();
    };

    const originalDraw = game.draw.bind(game);
    game.draw = function() {
      originalDraw();
      const ctx = this.ctx;
      const cw = this.sandArea.w / this.sand.cols;
      const ch = this.sandArea.h / this.sand.rows;
      ctx.save();
      for (let y = 0; y < this.sand.rows; y++) {
        for (let x = 0; x < this.sand.cols; x++) {
          if (this.sand.grid[y][x] !== '__wall') continue;
          const px = this.sandArea.x + x * cw;
          const py = this.sandArea.y + y * ch;
          ctx.fillStyle = '#786b5e';
          ctx.fillRect(px, py, cw + 0.2, ch + 0.2);
          ctx.fillStyle = 'rgba(255,255,255,.22)';
          ctx.fillRect(px, py, cw + 0.2, Math.max(1, ch * 0.22));
          ctx.fillStyle = 'rgba(35,25,18,.22)';
          ctx.fillRect(px, py + ch * 0.78, cw + 0.2, Math.max(1, ch * 0.22));
        }
      }
      ctx.restore();
    };

    // Respect the existing sound toggle and keep all game controls accessible.
    const soundButton = document.getElementById('soundBtn');
    if (soundButton) soundButton.setAttribute('aria-label', 'تشغيل أو كتم الصوت');
    updateMode();
    updateProgress();
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, { once: true });
  else start();
})();