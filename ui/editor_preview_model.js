(() => {
  'use strict';
  const WIDTH = 1080, HEIGHT = 1920;
  const number = (value, fallback = 0) => Number.isFinite(Number(value)) ? Number(value) : fallback;
  const clamp = (value, min, max) => Math.max(min, Math.min(max, number(value)));
  const point = (x, y) => ({x: WIDTH * (.5 + number(x) / 100), y: HEIGHT * (.5 - number(y) / 100)});
  const position = (x, y) => ({x_percent: Math.round(clamp((x / WIDTH - .5) * 100, -100, 100) * 10) / 10, y_percent: Math.round(clamp((.5 - y / HEIGHT) * 100, -100, 100) * 10) / 10});
  const color = (value, fallback = '#FFFFFF') => /^#[a-f\d]{6}$/i.test(value || '') ? value : fallback;
  const graphemes = text => Array.from(new Intl.Segmenter('vi', {granularity: 'grapheme'}).segment(text), part => part.segment);
  const fold = text => text.normalize('NFD').toLocaleLowerCase('vi').replace(/ß/g, 'ss');
  const word = char => /[\p{L}\p{N}\p{M}_]/u.test(char || '');

  function highlights(text, settings) {
    if (!settings?.enabled) return [];
    let normalized = '';
    const offsets = [];
    let cursor = 0;
    for (const part of graphemes(text)) {
      const value = fold(part);
      normalized += value;
      for (let i = 0; i < value.length; i++) offsets.push([cursor, cursor + part.length]);
      cursor += part.length;
    }
    const ranges = [];
    for (const term of String(settings.terms || '').split('\n')) {
      const parts = fold(term.trim()).split(/\s+/).filter(Boolean);
      if (!parts.length) continue;
      const escaped = parts.map(part => part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('\\s+');
      for (const match of normalized.matchAll(new RegExp(`(?=(${escaped}))`, 'gu'))) {
        const start = match.index, end = start + match[1].length;
        if (!word(normalized[start - 1]) && !word(normalized[end])) ranges.push([offsets[start][0], offsets[end - 1][1]]);
      }
    }
    const merged = [];
    for (const range of ranges.sort((a, b) => a[0] - b[0] || a[1] - b[1])) {
      const last = merged.at(-1);
      if (last && range[0] <= last[1]) last[1] = Math.max(last[1], range[1]);
      else merged.push([...range]);
    }
    return merged;
  }

  function captionSample(text, settings) {
    const rows = [], words = text.trim().split(/\s+/).filter(Boolean);
    let line = '';
    for (const value of words) {
      if (line && (line.split(/\s+/).length >= number(settings.max_words, 6) || [...line + ' ' + value].length > number(settings.max_characters, 45))) {
        rows.push(line); line = '';
      }
      line += (line ? ' ' : '') + value;
    }
    if (line) rows.push(line);
    return rows.length ? rows : ['Nhập nội dung xem thử'];
  }

  function layoutText(ctx, text, appearance, family = 'Arial', autoWrap = true) {
    const size = clamp(appearance.size ?? 8, 1, 100) * WIDTH / 100;
    const ranges = highlights(text, appearance.highlight);
    const glyphs = [];
    let offset = 0;
    for (const glyph of graphemes(text.slice(0, 2000))) {
      const highlighted = ranges.some(([a, b]) => a <= offset && offset < b);
      const bold = highlighted ? appearance.highlight.bold : appearance.bold;
      const font = `${bold ? 700 : 400} ${size}px "${family}", Arial, sans-serif`;
      ctx.font = font;
      glyphs.push({glyph, font, highlighted, width: glyph === '\n' ? 0 : ctx.measureText(glyph).width});
      offset += glyph.length;
    }
    const lines = [[]];
    let width = 0;
    for (const glyph of glyphs) {
      const line = lines.at(-1);
      if (glyph.glyph === '\n') { lines.push([]); width = 0; continue; }
      if (autoWrap && width + glyph.width > WIDTH * .82 && line.length) {
        const space = line.findLastIndex(item => /\s/u.test(item.glyph));
        const carry = space > 0 ? line.splice(space + 1) : [];
        if (space > 0) line.pop();
        lines.push(carry);
        width = carry.reduce((sum, item) => sum + item.width, 0);
      }
      if (!lines.at(-1).length && /\s/u.test(glyph.glyph)) continue;
      lines.at(-1).push(glyph); width += glyph.width;
    }
    const lineHeight = size * 1.2;
    return {size, lineHeight, lines, width: Math.max(1, ...lines.map(line => line.reduce((sum, item) => sum + item.width, 0))), height: lines.length * lineHeight};
  }

  window.SunnyPreviewModel = Object.freeze({WIDTH, HEIGHT, number, clamp, point, position, color, highlights, captionSample, layoutText});
})();
