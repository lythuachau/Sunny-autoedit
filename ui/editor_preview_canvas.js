(() => {
  'use strict';
  const M = window.SunnyPreviewModel;

  function drawImage(ctx, image, box, cover = false) {
    const ratio = cover ? Math.max(box.width / image.width, box.height / image.height) : Math.min(box.width / image.width, box.height / image.height);
    const width = image.width * ratio, height = image.height * ratio;
    ctx.drawImage(image, box.x + (box.width - width) / 2, box.y + (box.height - height) / 2, width, height);
  }

  function textLayer(ctx, kind, text, app, family) {
    const layout = M.layoutText(ctx, text, app, family, kind !== 'captions'), center = M.point(app.x_percent, app.y_percent);
    const box = {kind, x: center.x - layout.width / 2, y: center.y - layout.height / 2, width: layout.width, height: layout.height};
    ctx.save();
    ctx.globalAlpha = M.clamp(app.opacity_percent ?? 100, 0, 100) / 100;
    const bg = app.background;
    if (bg?.enabled) {
      const paddingScale = bg.style === 2 ? 1.25 : 2.5;
      const px = layout.size * M.number(bg.width_percent, 14) / 100 * paddingScale, py = layout.size * M.number(bg.height_percent, 14) / 100 * paddingScale;
      const height = Math.max(layout.height, layout.size * 1.125);
      ctx.save();
      ctx.globalAlpha *= M.clamp(bg.opacity_percent ?? 70, 0, 100) / 100;
      ctx.fillStyle = M.color(bg.color, '#000000');
      ctx.beginPath();
      ctx.roundRect(box.x - px + layout.size * M.number(bg.x_percent) / 100, center.y - height / 2 - py - layout.size * M.number(bg.y_percent) / 100,
        box.width + 2 * px, height + 2 * py, Math.min(layout.size * M.clamp(bg.corner_percent, 0, 100) / 100, (height + 2 * py) / 2));
      ctx.fill(); ctx.restore();
    }
    ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic'; ctx.lineJoin = 'round';
    ctx.lineWidth = layout.size * M.clamp(app.border_width, 0, 100) / 100 * .4;
    ctx.strokeStyle = M.color(app.border_color, '#000000');
    for (let index = 0; index < layout.rows.length; index++) {
      const line = layout.rows[index];
      let x = center.x - line.width / 2;
      const y = box.y + index * layout.lineHeight + layout.ascent;
      if (app.shadow) {
        const shadow = app.shadow_settings || {opacity_percent:100, blur:15, distance:5, angle:-45};
        const angle = M.clamp(shadow.angle, -180, 180) * Math.PI / 180;
        const color = M.color(shadow.color, '#000000');
        const rgb = [1, 3, 5].map(index => parseInt(color.slice(index, index + 2), 16));
        ctx.shadowColor = `rgba(${rgb.join(',')},${M.clamp(shadow.opacity_percent, 0, 100) / 100})`;
        ctx.shadowBlur = layout.size * M.clamp(shadow.blur, 0, 100) / 100;
        ctx.shadowOffsetX = Math.cos(angle) * M.clamp(shadow.distance, 0, 100);
        ctx.shadowOffsetY = -Math.sin(angle) * M.clamp(shadow.distance, 0, 100);
      }
      if (M.number(app.border_width) > 0) {
        for (const run of line.runs) { ctx.font = run.font; ctx.strokeText(run.text, x, y); x += run.width; }
        ctx.shadowColor = 'transparent';
      }
      x = center.x - line.width / 2;
      for (const run of line.runs) {
        ctx.font = run.font;
        ctx.fillStyle = M.color(run.highlighted ? app.highlight.color : app.color);
        ctx.fillText(run.text, x, y); x += run.width;
      }
      ctx.shadowColor = 'transparent'; ctx.shadowBlur = 0; ctx.shadowOffsetX = 0; ctx.shadowOffsetY = 0;
    }
    ctx.restore();
    return box;
  }

  function logoLayer(ctx, logo, image) {
    const center = M.point(logo.x_percent, logo.y_percent);
    const ratio = image ? Math.min(M.WIDTH / image.width, M.HEIGHT / image.height) : 1;
    const scale = M.clamp(logo.scale_percent ?? 15, 1, 200) / 100;
    const width = (image ? image.width * ratio : M.WIDTH) * scale, height = (image ? image.height * ratio : M.WIDTH / 2) * scale;
    const box = {kind: 'logo', x: center.x - width / 2, y: center.y - height / 2, width, height};
    ctx.save(); ctx.globalAlpha = M.clamp(logo.opacity_percent ?? 100, 0, 100) / 100;
    if (image) ctx.drawImage(image, box.x, box.y, box.width, box.height);
    else {
      ctx.strokeStyle = '#e7ca96'; ctx.lineWidth = 3; ctx.setLineDash([12, 8]); ctx.strokeRect(box.x, box.y, box.width, box.height);
      ctx.fillStyle = '#e7ca96'; ctx.font = '26px Arial'; ctx.textAlign = 'center'; ctx.fillText('Ảnh logo', center.x, center.y + 8);
    }
    ctx.restore(); return box;
  }

  function paint(canvas, state) {
    const ctx = canvas.getContext('2d');
    if (!ctx) return {bounds: [], warnings: ['Trình duyệt chưa hỗ trợ khung vẽ preview.']};
    ctx.clearRect(0, 0, M.WIDTH, M.HEIGHT);
    ctx.fillStyle = state.background === 'light' ? '#e8e6e0' : '#101c28'; ctx.fillRect(0, 0, M.WIDTH, M.HEIGHT);
    if (state.image) drawImage(ctx, state.image, {x: 0, y: 0, width: M.WIDTH, height: M.HEIGHT}, true);
    if (state.guides) {
      ctx.save(); ctx.strokeStyle = '#e7ca9680'; ctx.lineWidth = 2; ctx.setLineDash([12, 12]);
      ctx.strokeRect(M.WIDTH * .08, M.HEIGHT * .1, M.WIDTH * .84, M.HEIGHT * .7);
      ctx.beginPath(); ctx.moveTo(M.WIDTH / 2, 0); ctx.lineTo(M.WIDTH / 2, M.HEIGHT); ctx.moveTo(0, M.HEIGHT / 2); ctx.lineTo(M.WIDTH, M.HEIGHT / 2); ctx.stroke(); ctx.restore();
    }
    const bounds = [], warnings = [];
    for (const kind of ['logo', 'captions']) {
      const layer = state.presentation[kind];
      if (!layer || (state.all ? !layer.enabled : state.selected !== kind)) continue;
      const box = kind === 'logo' ? logoLayer(ctx, layer, state.logo) : textLayer(ctx, kind, state.text[kind], layer.appearance, state.families[kind] || 'Arial');
      bounds.push(box);
      if (box.x < 0 || box.y < 0 || box.x + box.width > M.WIDTH || box.y + box.height > M.HEIGHT) warnings.push(`${kind === 'title' ? 'Tiêu đề' : kind === 'captions' ? 'Phụ đề' : 'Logo'} chạm hoặc vượt mép khung.`);
    }
    const selected = bounds.find(box => box.kind === state.selected);
    if (selected) {
      ctx.save(); ctx.strokeStyle = '#f3ce73'; ctx.lineWidth = 4; ctx.setLineDash([12, 8]);
      ctx.strokeRect(selected.x - 10, selected.y - 10, selected.width + 20, selected.height + 20); ctx.restore();
    }
    return {bounds, warnings};
  }

  const hitTest = (bounds, point) => [...bounds].reverse().find(box => point.x >= box.x - 12 && point.x <= box.x + box.width + 12 && point.y >= box.y - 12 && point.y <= box.y + box.height + 12);
  window.SunnyPreviewCanvas = Object.freeze({paint, hitTest, drawImage, textLayer, logoLayer});
})();
