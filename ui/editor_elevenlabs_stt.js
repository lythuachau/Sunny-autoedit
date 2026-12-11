/* Sunny Editor — Dedicated ElevenLabs Speech-to-Text (Draft -> Audio -> ElevenLabs -> SRT Timeline -> Draft) */
(() => {
  'use strict';

  const ZOOM_LEVELS = [0.25, 0.5, 0.75, 1.0, 1.5, 2.2, 3.2];
  const BASE_PX_PER_SEC = 56;
  const TIKTOK_CANVAS_W = 1080;
  const TIKTOK_CANVAS_H = 1920;
  const CAPCUT_FONT_UNIT_PX = 5.35;
  const CAPCUT_TEXT_LAYOUT_WIDTH_PX = 1024;
  const SAFE_LINE_MAX_WIDTH = 0.72;
  const DEFAULT_LINE_MAX_WIDTH = 0.82;
  const TIKTOK_SAFE_PRESETS = {
    tiktok_standard: { mode: 'tiktok_standard', label: 'TikTok chuẩn CapCut (đáy 14%)', bottomLabel: 'Dưới 14% · CapCut', topPct: 14, bottomPct: 14, rightPct: 14, rightTopPct: 42, leftPct: 3 },
    tiktok_shop: { mode: 'tiktok_shop', label: 'TikTok Shop (+Giỏ hàng · đáy 20%)', bottomLabel: 'Dưới 20% · Shop', topPct: 14, bottomPct: 20, rightPct: 14, rightTopPct: 42, leftPct: 3 }
  };
  const NARROW_CHARS = new Set("ilíìỉĩịjftr1.,:;!'\"`|()[]{}- ".split(''));
  const WIDE_CHARS = new Set('mwMWĐÔƠƯĂÂÊ@%#&'.split(''));
  const DEFAULT_SHADOW_SETTINGS = Object.freeze({
    color: '#000000',
    opacity_percent: 100,
    blur: 15,
    distance: 5,
    angle: -45
  });
  const SHADOW_PARAM_LIMITS = Object.freeze({
    opacity_percent: { min: 0, max: 100, def: 100, numId: 'elsttShadowOpacity', rangeId: 'elsttShadowOpacityRange' },
    blur: { min: 0, max: 100, def: 15, numId: 'elsttShadowBlur', rangeId: 'elsttShadowBlurRange' },
    distance: { min: 0, max: 100, def: 5, numId: 'elsttShadowDistance', rangeId: 'elsttShadowDistanceRange' },
    angle: { min: -180, max: 180, def: -45, numId: 'elsttShadowAngle', rangeId: 'elsttShadowAngleRange' }
  });

  const DEFAULT_GPT_MODEL = 'gpt-6-luna';
  const DEFAULT_GPT_MODELS = Object.freeze([
    { id: 'gpt-6-luna', label: 'gpt-6-luna · GPT-6 Nhanh & tiết kiệm (Khuyên dùng)' },
    { id: 'gpt-6.2-sol', label: 'gpt-6.2-sol · GPT-6.2 Mới nhất & cân bằng' },
    { id: 'gpt-6.1-terra', label: 'gpt-6.1-terra · GPT-6.1 Chuẩn xác cao' },
    { id: 'gpt-6.2-astra', label: 'gpt-6.2-astra · GPT-6.2 Cao cấp nhất' },
    { id: 'gpt-6.1-sol', label: 'gpt-6.1-sol · GPT-6.1 Nhanh & thông minh' },
    { id: 'gpt-6-sol', label: 'gpt-6-sol · GPT-6 Ổn định' },
    { id: 'gpt-6-astra', label: 'gpt-6-astra · GPT-6 Phân tích sâu' },
    { id: 'gpt-5.6-luna', label: 'gpt-5.6-luna · GPT-5.6 Tiết kiệm' },
    { id: 'gpt-4.1-mini', label: 'gpt-4.1-mini · Thế hệ cũ (Dự phòng)' }
  ]);
  const DEFAULT_AI_HIGHLIGHT_PROMPT = (
    'Tô màu các từ khóa đắt giá, con số, giá tiền, tên sản phẩm, '
    + 'chất liệu nổi bật hoặc điểm nhấn cảm xúc quan trọng nhất trong từng câu.'
  );
  const DEFAULT_AI_REVIEW = Object.freeze({
    enabled: false,
    gpt_model: DEFAULT_GPT_MODEL,
    violation_mode: 'off',
    violation_color: '#FF3B30',
    violation_rules: '',
    highlight_enabled: false,
    highlight_color: '#FFD84D',
    highlight_prompt: DEFAULT_AI_HIGHLIGHT_PROMPT
  });

  const STATE = {
    open: false,
    bootstrapped: false,
    bootstrapPromise: null,
    key: { configured_anywhere: false, configured_in_windows: false, prefix_hint: 'sk_...' },
    openaiKey: { configured_anywhere: false, configured_in_windows: false, prefix_hint: 'sk-...' },
    gptModels: [],
    workspacePrefs: {},
    suppressAutoSave: false,
    quota: null,
    quotaExpanded: false,
    quotaLoading: false,
    profiles: [],
    activeProfileId: '',
    fonts: [],
    loadedFonts: new Set(),
    defaultDraftsDir: '',
    drafts: [],
    selectedDraftDirs: new Set(),
    inspectedDraftDir: '',
    inspectedDraft: null,
    maxLines: 2,
    styleYPercent: -26,
    lastValidShadowColor: '#000000',
    lastValidAiHighlightColor: '#FFD84D',
    lastValidAiViolationColor: '#FF3B30',
    audioMode: 'audio_tracks',
    trackIdsByDraft: {},
    runningJobId: '',
    pollTimer: null,
    activeJob: null,
    resultsByDraft: {},
    draftSrtDrafts: {},
    srtEditedByDraft: {},
    cueSpansByDraft: {},
    aiReportByDraft: {},
    cachedWordsMetaByDraft: {},
    editorDraftDir: '',
    loadedEditorKey: '',
    boundAudioDraftDir: '',
    editorView: 'timeline',
    previewCueIndex: 0,
    previewAudioByDraft: {},
    previewLoadSeq: 0,
    timelineCues: [],
    selectedCueIdx: -1,
    playingCueIdx: -1,
    currentTimeS: 0,
    pendingSeekS: null,
    audioDurationS: 0,
    isPlaying: false,
    zoomIdx: 3,
    rafId: 0,
    scrubbing: false,
    draggingCue: null,
    previewDrag: null,
    lastMonitorSig: '',
    busy: false
  };
  let _elsttPreviewSnapshot = null;

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (m) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[m]));

  async function apiJson(url, opts = {}) {
    const res = await fetch(url, {
      ...opts,
      headers: {
        ...(opts.body && typeof opts.body === 'string' ? { 'Content-Type': 'application/json' } : {}),
        ...(opts.headers || {})
      }
    });
    const data = await res.json().catch(() => ({ ok: false, error: `HTTP ${res.status}` }));
    if (!res.ok || data.ok === false) {
      throw new Error(data.error || data.message || `Lỗi máy chủ (HTTP ${res.status})`);
    }
    return data;
  }

  function toast(msg) {
    if (typeof window.showToast === 'function') window.showToast(msg);
  }

  function $(id) {
    return document.getElementById(id);
  }

  function intOrNull(val) {
    const s = String(val ?? '').trim();
    if (!s) return null;
    const n = Number.parseInt(s, 10);
    return Number.isFinite(n) ? n : null;
  }

  function floatOrNull(val) {
    const s = String(val ?? '').trim();
    if (!s) return null;
    const n = Number.parseFloat(s);
    return Number.isFinite(n) ? n : null;
  }

  function clampNum(val, min, max, fallback) {
    const n = floatOrNull(val);
    if (n === null) return fallback;
    return Math.max(min, Math.min(max, n));
  }

  function normalizeHexColor(val, fallback = '#000000') {
    let s = String(val ?? '').trim();
    if (!s) return fallback;
    if (!s.startsWith('#')) s = `#${s}`;
    if (/^#[0-9A-Fa-f]{3}$/.test(s)) {
      s = `#${s[1]}${s[1]}${s[2]}${s[2]}${s[3]}${s[3]}`;
    }
    return /^#[0-9A-Fa-f]{6}$/.test(s) ? s.toUpperCase() : fallback;
  }

  function syncShadowDisabledUi() {
    const shadowOn = $('elsttShadowEnabled') ? !!$('elsttShadowEnabled').checked : true;
    const fs = $('elsttShadowFieldset');
    if (fs) {
      fs.disabled = !shadowOn;
      fs.hidden = !shadowOn;
      fs.classList.toggle('is-disabled', !shadowOn);
    }
    const colorWrap = document.querySelector('#elsttShadowPanel .elstt-shadow-inline-color');
    if (colorWrap) colorWrap.classList.toggle('is-disabled', !shadowOn);
    if ($('elsttShadowColorPicker')) $('elsttShadowColorPicker').disabled = !shadowOn;
    if ($('elsttShadowColorHex')) $('elsttShadowColorHex').disabled = !shadowOn;
  }

  function pad2(n) {
    return String(Math.max(0, Math.floor(n))).padStart(2, '0');
  }

  function pad3(n) {
    return String(Math.max(0, Math.floor(n))).padStart(3, '0');
  }

  function formatSrtTs(ms) {
    const safe = Math.max(0, Math.round(Number(ms) || 0));
    const h = Math.floor(safe / 3600000);
    const m = Math.floor((safe % 3600000) / 60000);
    const s = Math.floor((safe % 60000) / 1000);
    const rem = safe % 1000;
    return `${pad2(h)}:${pad2(m)}:${pad2(s)},${pad3(rem)}`;
  }

  function formatCompactTs(ms) {
    const safe = Math.max(0, Math.round(Number(ms) || 0));
    const h = Math.floor(safe / 3600000);
    const m = Math.floor((safe % 3600000) / 60000);
    const s = Math.floor((safe % 60000) / 1000);
    const rem = safe % 1000;
    if (h > 0) return `${pad2(h)}:${pad2(m)}:${pad2(s)},${pad3(rem)}`;
    return `${pad2(m)}:${pad2(s)},${pad3(rem)}`;
  }

  function formatReadoutTime(sec) {
    const safe = Math.max(0, Number(sec) || 0);
    const m = Math.floor(safe / 60);
    const s = Math.floor(safe % 60);
    const cs = Math.floor((safe - Math.floor(safe)) * 100);
    return `${pad2(m)}:${pad2(s)}.${pad2(cs)}`;
  }

  function parseTimestampMs(raw) {
    const s = String(raw || '').trim();
    if (!s) return null;
    let m = s.match(/^(\d{1,3}):(\d{1,2}):(\d{1,2})[,.](\d{1,3})$/);
    if (m) {
      const msPart = Number.parseInt(m[4].padEnd(3, '0'), 10);
      return ((Number(m[1]) * 3600 + Number(m[2]) * 60 + Number(m[3])) * 1000) + msPart;
    }
    m = s.match(/^(\d{1,3}):(\d{1,2})(?:[,.](\d{1,3}))?$/);
    if (m) {
      const msPart = m[3] ? Number.parseInt(m[3].padEnd(3, '0'), 10) : 0;
      return ((Number(m[1]) * 60 + Number(m[2])) * 1000) + msPart;
    }
    m = s.match(/^(\d+(?:[.,]\d+)?)$/);
    if (m) {
      const v = Number.parseFloat(m[1].replace(',', '.'));
      return Number.isFinite(v) ? Math.max(0, Math.round(v * 1000)) : null;
    }
    return null;
  }

  function parseSrtToCues(text) {
    const raw = String(text || '').replace(/\r\n/g, '\n').replace(/\r/g, '\n');
    const blocks = raw.split(/\n\s*\n+/);
    const cues = [];
    const tsRe = /^\s*(\d{1,3}:\d{2}:\d{2}[,.]\d{1,3})\s*-->\s*(\d{1,3}:\d{2}:\d{2}[,.]\d{1,3})/;
    for (const blk of blocks) {
      const lines = blk.split('\n').map((l) => l.trimEnd()).filter((l, i, arr) => l.trim() || (i > 0 && i < arr.length - 1));
      if (!lines.length) continue;
      let tsIdx = -1;
      let match = null;
      for (let i = 0; i < Math.min(3, lines.length); i++) {
        const m = lines[i].match(tsRe);
        if (m) {
          tsIdx = i;
          match = m;
          break;
        }
      }
      if (tsIdx < 0 || !match) continue;
      const startMs = parseTimestampMs(match[1]);
      const endMs = parseTimestampMs(match[2]);
      if (startMs === null || endMs === null) continue;
      const body = lines.slice(tsIdx + 1).join('\n').trim();
      if (!body) continue;
      cues.push({
        startMs,
        endMs: Math.max(startMs + 100, endMs),
        text: body
      });
    }
    return cues;
  }

  function serializeCuesToSrt(cues) {
    const clean = (cues || []).filter((c) => String(c.text || '').trim().length > 0);
    return clean.map((c, i) => (
      `${i + 1}\n${formatSrtTs(c.startMs)} --> ${formatSrtTs(Math.max(c.startMs + 100, c.endMs))}\n${String(c.text).trim()}`
    )).join('\n\n') + (clean.length ? '\n' : '');
  }

  function countSrtCues(text) {
    const raw = String(text || '').replace(/\r\n/g, '\n');
    const matches = raw.match(/\d{1,3}:\d{2}:\d{2}[,.]\d{1,3}\s*-->\s*\d{1,3}:\d{2}:\d{2}[,.]\d{1,3}/g);
    return matches ? matches.length : 0;
  }

  function wrapCaptionText(text, maxChars) {
    const limit = Math.max(8, Number(maxChars) || 32);
    const words = String(text || '').trim().split(/\s+/).filter(Boolean);
    if (!words.length) return '';
    const lines = [];
    let cur = '';
    for (const w of words) {
      const trial = cur ? `${cur} ${w}` : w;
      if (cur && !lineFitsLimitClient(trial, limit)) {
        lines.push(cur);
        cur = w;
      } else {
        cur = trial;
      }
    }
    if (cur) lines.push(cur);
    return lines.join('\n');
  }

  function stripTrailingPunct(text) {
    return String(text || '').split('\n').map((ln) => {
      const raw = ln.normalize('NFC').trim();
      if (!raw) return '';
      const spkMatch = raw.match(/^(\[(?:speaker|spk|s|channel|ch)[_\-\s]*\d+\])\s*/i);
      const spk = spkMatch ? `${spkMatch[1]} ` : '';
      const body = spkMatch ? raw.slice(spkMatch[0].length) : raw;
      const cleaned = body
        .replace(/(?<=\d)([.,])(?=\d)/g, '__DECSEP_$1__')
        .replace(/[^\p{L}\p{M}\p{N}\s]+/gu, ' ')
        .replace(/__DECSEP_([.,])__/g, '$1')
        .replace(/\s+/g, ' ')
        .trim();
      return cleaned ? `${spk}${cleaned}` : '';
    }).filter(Boolean).join('\n');
  }

  function cleanInnerPunct(text) {
    return String(text || '').split('\n').map((ln) => (
      ln.replace(/(?<!\d)[,;]+(?!\d)/g, '').replace(/\s*[-–—]+$/, '').replace(/\s+/g, ' ').trim()
    )).join('\n');
  }

  const UNICODE_UPPER_RE = /\p{Lu}/u;

  function lineFitsLimitClient(line, limit) {
    if (!limit) return true;
    return line.length <= limit && estimateVisualCharsClient(line) <= (limit + 0.8);
  }

  function wrapCaptionBalancedClient(text, maxChars) {
    const clean = String(text || '').trim().replace(/\s+/g, ' ');
    const limit = Math.max(8, Number(maxChars) || 28);
    if (!clean || lineFitsLimitClient(clean, limit)) return clean;
    const words = clean.split(' ');
    if (words.length < 2) return clean;
    let bestValid = null;
    for (let k = 1; k < words.length; k++) {
      const l1 = words.slice(0, k).join(' ');
      const l2 = words.slice(k).join(' ');
      if (lineFitsLimitClient(l1, limit) && lineFitsLimitClient(l2, limit)) {
        let score = Math.abs(l1.length - l2.length) * 1.6 + (l2.length > l1.length ? 0.4 : 0);
        if (words.length - k === 1 && l2.length <= 5) score += 50;
        if (k === 1 && l1.length <= 4 && words.length >= 4) score += 22;
        if (!bestValid || score < bestValid.score) {
          bestValid = { score, text: `${l1}\n${l2}` };
        }
      }
    }
    if (bestValid) return bestValid.text;
    const lines = [];
    let cur = '';
    for (const w of words) {
      const trial = cur ? `${cur} ${w}` : w;
      if (cur && !lineFitsLimitClient(trial, limit)) {
        lines.push(cur);
        cur = w;
      } else {
        cur = trial;
      }
    }
    if (cur) lines.push(cur);
    return lines.join('\n');
  }

  function getTikTokSafeSpec(mode) {
    return TIKTOK_SAFE_PRESETS[mode === 'tiktok_shop' ? 'tiktok_shop' : 'tiktok_standard'];
  }

  function effectiveLineMaxWidthClient(style) {
    if (!style) return SAFE_LINE_MAX_WIDTH;
    return style.safe_width_protect !== false ? SAFE_LINE_MAX_WIDTH : DEFAULT_LINE_MAX_WIDTH;
  }

  function estimateVisualCharsClient(line) {
    let total = 0;
    for (const ch of String(line || '')) {
      if (NARROW_CHARS.has(ch)) total += 0.62;
      else if (WIDE_CHARS.has(ch) || UNICODE_UPPER_RE.test(ch)) total += 1.22;
      else total += 1.0;
    }
    return total;
  }

  function avgCharWidthPxClient(style) {
    const size = Math.max(2, Math.min(40, Number(style?.size) || 8.0));
    const fontPx = size * CAPCUT_FONT_UNIT_PX;
    const boldFactor = style?.bold !== false ? 1.07 : 1.0;
    const borderW = Math.max(0, Number(style?.border_width ?? 12.0));
    const strokeFactor = 1.0 + Math.min(0.08, borderW * 0.0015);
    return fontPx * 0.505 * boldFactor * strokeFactor;
  }

  function computeSafeMaxCharsClient(style) {
    const widthRatio = effectiveLineMaxWidthClient(style);
    const usablePx = CAPCUT_TEXT_LAYOUT_WIDTH_PX * widthRatio;
    const avgPx = Math.max(4, avgCharWidthPxClient(style));
    return Math.max(8, Math.min(48, Math.floor(usablePx / avgPx)));
  }

  function computePositionAwareSafeCharsClient(style, maxLines = 2) {
    const base = computeSafeMaxCharsClient(style);
    const spec = getTikTokSafeSpec(style?.tiktok_safe_mode);
    const centerX = 50 + (Number(style?.x_percent) || 0);
    const centerY = 50 - (Number(style?.y_percent) || 0);
    const linesLim = Number(maxLines) === 1 ? 1 : 2;
    const size = Math.max(2, Math.min(40, Number(style?.size) || 8.0));
    const fontPx = size * CAPCUT_FONT_UNIT_PX;
    const halfHPct = ((linesLim * fontPx * 1.24) / TIKTOK_CANVAS_H) * 50.0;
    const rightRailActive = (centerY + halfHPct) > (spec.rightTopPct ?? 42);
    const effRightPct = rightRailActive ? spec.rightPct : spec.leftPct;
    const halfClearance = Math.min(centerX - spec.leftPct, (100 - effRightPct) - centerX);
    if (halfClearance <= 3) return base;
    const maxPosPx = ((halfClearance * 2) / 100) * TIKTOK_CANVAS_W;
    const avgPx = Math.max(4, avgCharWidthPxClient(style));
    const posChars = Math.floor((maxPosPx / avgPx) - 0.8);
    return Math.max(8, Math.min(base, posChars));
  }

  function computeTikTokMaxSegDurClient(maxLines = 2, maxLineChars = 28) {
    const linesLim = Number(maxLines) === 1 ? 1 : 2;
    const chars = Math.max(8, Math.min(48, Number(maxLineChars) || 28));
    if (linesLim === 1) {
      return Number(Math.max(2.0, Math.min(2.8, chars / 12.0)).toFixed(1));
    }
    return Number(Math.max(2.8, Math.min(3.5, (chars * 2.0) / 14.0)).toFixed(1));
  }

  function computeSafeYBoundsClient(style, lineCount = 2) {
    const spec = getTikTokSafeSpec(style?.tiktok_safe_mode);
    const size = Math.max(2, Math.min(40, Number(style?.size) || 8.0));
    const fontPx = size * CAPCUT_FONT_UNIT_PX;
    const halfHPct = ((Math.max(1, lineCount) * fontPx * 1.24) / TIKTOK_CANVAS_H) * 50.0;
    const maxY = Math.max(-50, Math.min(50, 50 - (spec.topPct + halfHPct)));
    const minY = Math.max(-50, Math.min(50, 50 - ((100 - spec.bottomPct) - halfHPct)));
    return { minY: Math.round(minY), maxY: Math.round(maxY) };
  }

  function evaluateCueSafetyClient(text, style, maxLines = 2) {
    const spec = getTikTokSafeSpec(style?.tiktok_safe_mode);
    const maxLinesLim = Number(maxLines) === 1 ? 1 : 2;
    const lines = String(text || '').split('\n').map((l) => l.trim()).filter(Boolean);
    const safeMaxChars = style?.safe_width_protect !== false
      ? computePositionAwareSafeCharsClient(style, maxLinesLim)
      : computeSafeMaxCharsClient(style);
    const charLimit = Math.max(8, safeMaxChars);
    if (!lines.length) {
      return {
        safe: true,
        widthSafe: true,
        positionSafe: true,
        xPositionDanger: false,
        yPositionDanger: false,
        lineCount: 0,
        maxLines: maxLinesLim,
        longestChars: 0,
        safeMaxChars,
        effectiveCharLimit: charLimit,
        reasons: [],
        dangerEdges: []
      };
    }

    const avgPx = avgCharWidthPxClient(style);
    const longestChars = Math.max(...lines.map((l) => l.length));
    const maxVisual = Math.max(...lines.map((l) => estimateVisualCharsClient(l)));
    const estWidthPct = Math.min(100, ((maxVisual * avgPx) / TIKTOK_CANVAS_W) * 100);
    const size = Math.max(2, Math.min(40, Number(style?.size) || 8.0));
    const fontPx = size * CAPCUT_FONT_UNIT_PX;
    const totalHeightPct = ((lines.length * fontPx * 1.24) / TIKTOK_CANVAS_H) * 100;

    const centerX = 50 + (Number(style?.x_percent) || 0);
    const centerY = 50 - (Number(style?.y_percent) || 0);
    const leftEdge = centerX - (estWidthPct / 2);
    const rightEdge = centerX + (estWidthPct / 2);
    const topEdge = centerY - (totalHeightPct / 2);
    const bottomEdge = centerY + (totalHeightPct / 2);
    const rightRailActive = bottomEdge > (spec.rightTopPct ?? 42);
    const effRightPct = rightRailActive ? spec.rightPct : spec.leftPct;

    const reasons = [];
    const dangerEdges = [];
    const charOverflow = longestChars > charLimit;
    const visualOverflow = maxVisual > (charLimit + 0.8);
    const widthOverflow = charOverflow || visualOverflow;
    const tooManyLines = lines.length > maxLinesLim;

    if (charOverflow) reasons.push(`Dài ${longestChars}/${charLimit}kt`);
    else if (visualOverflow) reasons.push(`Chữ rộng/in hoa (${Math.round(maxVisual)}/${charLimit})`);
    if (tooManyLines) reasons.push(`${lines.length} dòng (>${maxLinesLim})`);
    if (leftEdge < spec.leftPct) {
      dangerEdges.push('left');
      reasons.push(`Chạm trái (${spec.leftPct}%)`);
    }
    if (rightEdge > (100 - effRightPct)) {
      dangerEdges.push('right');
      reasons.push(rightRailActive ? `Đè phải (${spec.rightPct}%)` : `Chạm phải (${effRightPct}%)`);
    }
    if (topEdge < spec.topPct) {
      dangerEdges.push('top');
      reasons.push(`Đè trên (${spec.topPct}%)`);
    }
    if (bottomEdge > (100 - spec.bottomPct)) {
      dangerEdges.push('bottom');
      reasons.push(`Đè đáy (${spec.bottomPct}%)`);
    }

    const xPositionDanger = centerX < (spec.leftPct + 3) || centerX > (100 - effRightPct - 3);
    const yPositionDanger = dangerEdges.includes('top') || dangerEdges.includes('bottom');
    const positionSafe = !yPositionDanger && !xPositionDanger;
    const horizOverflow = !xPositionDanger && (dangerEdges.includes('left') || dangerEdges.includes('right'));
    const widthSafe = !widthOverflow && !tooManyLines && !horizOverflow;
    return {
      safe: widthSafe && positionSafe,
      widthSafe,
      positionSafe,
      xPositionDanger,
      yPositionDanger,
      lineCount: lines.length,
      maxLines: maxLinesLim,
      longestChars,
      safeMaxChars,
      effectiveCharLimit: charLimit,
      reasons,
      dangerEdges
    };
  }

  function fontFamilyNameForId(resourceId) {
    if (!resourceId) return '';
    return `elsttFont_${String(resourceId).replace(/[^a-zA-Z0-9_-]/g, '_')}`;
  }

  function ensureCapCutFontLoaded(resourceId) {
    if (!resourceId || STATE.loadedFonts.has(resourceId)) return;
    const fontMeta = STATE.fonts.find((f) => f.resource_id === resourceId);
    if (fontMeta && fontMeta.cached === false) {
      STATE.loadedFonts.add(resourceId);
      return;
    }
    STATE.loadedFonts.add(resourceId);
    if (typeof window.FontFace !== 'function' || !document.fonts) return;
    const fam = fontFamilyNameForId(resourceId);
    const url = `/api/editor/presentation/font?resource_id=${encodeURIComponent(resourceId)}`;
    try {
      const face = new FontFace(fam, `url("${url}")`);
      face.load().then((loaded) => {
        document.fonts.add(loaded);
        updateCapcutPreview();
        updateTimelineMonitorStyle();
      }).catch(() => {
        // Fallback to font label / sans-serif if font cache isn't downloaded locally
      });
    } catch (_err) {
      // ignore invalid font URL
    }
  }

  function onTabShown() {
    STATE.open = true;
    if (window.AuraClash?.glass) {
      window.AuraClash.glass.rectsDirty = true;
    }
    if (!STATE.bootstrapped) {
      window.SunnyElevenLabsStt.bootstrap();
    } else {
      if (STATE.key?.configured_anywhere && !STATE.quota && !STATE.quotaLoading && !window.SunnyUiInspector?.getState?.().previewMode) {
        window.SunnyElevenLabsStt.refreshQuotaSilent({ force: false });
      }
      requestAnimationFrame(() => {
        updateCapcutPreview();
        renderTimelineCueBlocks();
      });
    }
  }

  function renderKeyAndQuota() {
    const badge = $('elsttKeyBadge');
    const configured = !!STATE.key?.configured_anywhere;
    const res = STATE.quota;
    const d = res?.details || {};
    if (badge) {
      if (!configured && !res?.credential_accepted) {
        badge.className = 'badge-3d elstt-mini-badge badge-need';
        badge.textContent = '🟠 Chưa có khóa';
      } else if (res && (res.state === 'auth_rejected' || res.state === 'invalid_key_format')) {
        badge.className = 'badge-3d elstt-mini-badge badge-need';
        badge.textContent = '🔴 Sai khóa';
      } else if (res && res.state === 'quota_exhausted') {
        badge.className = 'badge-3d elstt-mini-badge badge-need';
        badge.textContent = '🔴 Hết điểm';
      } else {
        badge.className = 'badge-3d elstt-mini-badge badge-stock';
        badge.textContent = '🟢 Sẵn sàng';
      }
    }

    const pill = $('elsttCreditPill');
    const pillTxt = $('elsttCreditPillText');
    const miniTrack = $('elsttCreditMiniTrack');
    const miniFill = $('elsttCreditMiniFill');
    const refreshBtn = $('elsttRefreshQuotaBtn');
    if (refreshBtn) {
      refreshBtn.classList.toggle('is-spinning', !!STATE.quotaLoading);
    }

    const hasNumbers = Boolean(
      res && typeof d.character_limit === 'number' && typeof d.character_remaining === 'number' && d.character_limit > 0
    );

    if (pill && pillTxt) {
      let tone = 'is-empty';
      let label = configured ? 'KIỂM TRA ĐIỂM' : 'CHƯA CÓ KHÓA';
      let showTrack = false;
      let pctLeft = 0;

      if (STATE.quotaLoading) {
        tone = 'is-loading';
        label = 'ĐANG ĐO ĐIỂM…';
      } else if (hasNumbers) {
        pctLeft = Math.max(0, Math.min(100, Math.round((d.character_remaining / d.character_limit) * 100)));
        const remFmt = Number(d.character_remaining).toLocaleString();
        const limFmt = Number(d.character_limit).toLocaleString();
        showTrack = true;
        if (d.character_remaining <= 0 && !d.can_extend_character_limit) {
          tone = 'is-danger';
          label = `0 / ${limFmt} ĐIỂM`;
        } else if (pctLeft <= 20) {
          tone = 'is-warn';
          label = `${remFmt} / ${limFmt} ĐIỂM`;
        } else {
          tone = 'is-ok';
          label = `${remFmt} / ${limFmt} ĐIỂM`;
        }
      } else if (res && d.limited_scope) {
        tone = 'is-scoped';
        if (typeof d.credits_used_30d === 'number') {
          label = `${Number(d.credits_used_30d).toLocaleString()} ĐIỂM · 30D`;
        } else {
          label = 'KHÓA HỢP LỆ';
        }
      } else if (res && (res.state === 'auth_rejected' || res.state === 'invalid_key_format')) {
        tone = 'is-danger';
        label = 'SAI KHÓA API';
      } else if (res && !res.credential_accepted) {
        tone = 'is-warn';
        label = res.state === 'missing_key' ? 'CHƯA CÓ KHÓA' : 'THỬ LẠI';
      }

      const prevLabel = pillTxt.textContent;
      pill.className = `elstt-credit-pill ${tone}`;
      pill.removeAttribute('title');
      pillTxt.textContent = label;
      if (prevLabel && prevLabel !== label && !STATE.quotaLoading) {
        pill.classList.remove('is-popping');
        void pill.offsetWidth;
        pill.classList.add('is-popping');
      }
      if (miniTrack && miniFill) {
        miniTrack.hidden = !showTrack;
        miniFill.style.width = `${pctLeft}%`;
      }
    }

    const qBox = $('elsttQuotaPanel');
    if (qBox) {
      if (!res || !STATE.quotaExpanded) {
        qBox.hidden = true;
      } else {
        qBox.hidden = false;
        let innerHtml = '';
        if (hasNumbers) {
          const pctLeft = Math.max(0, Math.min(100, Math.round((d.character_remaining / d.character_limit) * 100)));
          const fillTone = (d.character_remaining <= 0 && !d.can_extend_character_limit)
            ? 'is-danger'
            : (pctLeft <= 20 ? 'is-warn' : '');
          innerHtml = `
            <div class="elstt-quota-stats-inline">
              <span class="elstt-quota-stat-chip is-primary">CÒN ${Number(d.character_remaining).toLocaleString()} / ${Number(d.character_limit).toLocaleString()} ĐIỂM (${pctLeft}%)</span>
              <span class="elstt-quota-stat-chip">ĐÃ DÙNG ${Number(d.character_count || 0).toLocaleString()}</span>
              <div class="elstt-quota-bar"><div class="elstt-quota-fill ${fillTone}" style="width:${pctLeft}%;"></div></div>
            </div>`;
        } else if (d.limited_scope && typeof d.credits_used_30d === 'number') {
          innerHtml = `
            <div class="elstt-quota-stats-inline">
              <span class="elstt-quota-stat-chip is-primary">30D: ${Number(d.credits_used_30d).toLocaleString()} ĐIỂM</span>
              <span class="elstt-quota-stat-chip">SRT: ${Number(d.stt_credits_30d || 0).toLocaleString()}</span>
              <span class="elstt-quota-stat-chip">TTS: ${Number(d.tts_credits_30d || 0).toLocaleString()}</span>
            </div>`;
        } else {
          innerHtml = `<div class="elstt-quota-stats-inline"><span class="elstt-quota-stat-chip is-primary">${res.credential_accepted ? 'KHÓA SẴN SÀNG' : 'KIỂM TRA LẠI KHÓA'}</span></div>`;
        }
        qBox.innerHTML = `
          ${innerHtml}
          <button type="button" class="elstt-quota-close" onclick="window.SunnyElevenLabsStt?.setQuotaExpanded(false)" aria-label="Đóng">✕</button>`;
      }
    }
    window.dispatchEvent(new CustomEvent('sunny:elstt-quota-sync'));
  }

  function renderFontSelect(selectedFontId = '') {
    const sel = $('elsttStyleFont');
    if (!sel) return;
    const winFonts = STATE.fonts.filter((f) => f.source === 'windows');
    const ccFonts = STATE.fonts.filter((f) => f.source !== 'windows');
    const renderOpt = (f) => (
      `<option value="${esc(f.resource_id)}" ${f.resource_id === selectedFontId ? 'selected' : ''}>${esc(f.name)}</option>`
    );
    const parts = ['<option value="">(Mặc định CapCut PC)</option>'];
    if (winFonts.length) {
      parts.push(`<optgroup label="💻 Font máy tính (Windows · ${winFonts.length})">${winFonts.map(renderOpt).join('')}</optgroup>`);
    }
    if (ccFonts.length) {
      parts.push(`<optgroup label="✨ Font CapCut (${ccFonts.length} · không trùng)">${ccFonts.map(renderOpt).join('')}</optgroup>`);
    }
    sel.innerHTML = parts.join('');
    if (selectedFontId) sel.value = selectedFontId;
  }

  function renderProfileDropdown() {
    const sel = $('elsttProfileSel');
    if (!sel) return;
    sel.innerHTML = STATE.profiles.map((p) =>
      `<option value="${esc(p.profile_id)}" ${p.profile_id === STATE.activeProfileId ? 'selected' : ''}>${esc(p.name)}</option>`
    ).join('');
  }

  function renderOpenAiKeyUi() {
    const badge = $('elsttOpenAiKeyBadge');
    const delBtn = $('elsttDeleteOpenAiKeyBtn');
    const keyInfo = STATE.openaiKey || {};
    const expired = !!keyInfo.expired;
    const verified = !!keyInfo.live_verified;
    const ok = !!keyInfo.configured_anywhere;
    if (badge) {
      if (expired) {
        badge.className = 'elstt-ai-key-badge is-expired';
        badge.textContent = '🔴 Khóa OpenAI đã hết hạn';
        badge.title = keyInfo.live_error || 'Khóa OpenAI API đã hết hạn — hãy tạo khóa mới và dán vào mục Khóa API.';
      } else if (ok && verified) {
        badge.className = 'elstt-ai-key-badge is-ready';
        badge.textContent = '🟢 OpenAI đã xác thực';
        badge.title = 'Khóa OpenAI API hợp lệ và đã đồng bộ danh sách model mới nhất.';
      } else if (ok) {
        badge.className = 'elstt-ai-key-badge is-ready';
        badge.textContent = '🟢 OpenAI sẵn sàng';
        badge.title = 'Đã có khóa OpenAI API — bấm 🔄 cạnh Model để đồng bộ danh sách model mới nhất & kiểm tra khóa.';
      } else {
        badge.className = 'elstt-ai-key-badge is-missing';
        badge.textContent = '⚪ Chưa có khóa OpenAI';
        badge.title = 'Dán OpenAI API Key (sk-...) vào mục 🔑 Khóa API.';
      }
    }
    if (delBtn) {
      delBtn.disabled = !keyInfo.configured_in_windows;
    }
  }

  function renderGptModelSelect(selectedModel = '') {
    const sel = $('elsttGptModelSel');
    if (!sel) return;
    const models = Array.isArray(STATE.gptModels) && STATE.gptModels.length
      ? STATE.gptModels
      : Array.from(DEFAULT_GPT_MODELS);
    const want = String(selectedModel || sel.value || DEFAULT_GPT_MODEL).trim() || DEFAULT_GPT_MODEL;
    const hasWant = models.some((m) => m.id === want);
    const list = hasWant ? models : [...models, { id: want, label: `${want} · Tùy chỉnh` }];
    sel.innerHTML = list.map((m) => (
      `<option value="${esc(m.id)}" ${m.id === want ? 'selected' : ''}>${esc(m.label || m.id)}</option>`
    )).join('');
    sel.value = want;
  }

  function syncAiPanelsUi() {
    const masterOn = !!$('elsttAiMasterEnabled')?.checked;
    const vMode = $('elsttAiViolationMode')?.value || 'off';
    const hiOn = !!$('elsttAiHighlightEnabled')?.checked;
    const card = $('elsttAiAgentCard');
    const masterSw = $('elsttAiMasterSwitch');
    const masterTxt = $('elsttAiMasterText');
    const hiPanel = $('elsttAiHighlightPanel');
    const violPanel = $('elsttAiViolationPanel');
    const violColorWrap = $('elsttAiViolationColorWrap');
    const block = $('elsttAiAgentBlock');
    const hiCol = normalizeHexColor($('elsttAiHighlightColorHex')?.value, STATE.lastValidAiHighlightColor || '#FFD84D');
    const vCol = normalizeHexColor($('elsttAiViolationColorHex')?.value, STATE.lastValidAiViolationColor || '#FF3B30');

    if (masterSw) {
      masterSw.classList.toggle('is-on', masterOn);
    }
    if (masterTxt) {
      masterTxt.textContent = masterOn ? 'Đang BẬT' : 'Đang TẮT';
    }
    if (card) {
      card.classList.toggle('is-ai-master-off', !masterOn);
      card.classList.toggle('is-ai-master-on', masterOn);
    }
    if (hiPanel) {
      hiPanel.classList.toggle('is-muted-panel', !masterOn || !hiOn);
      hiPanel.classList.toggle('is-active-panel', masterOn && hiOn);
    }
    if (violPanel) {
      violPanel.classList.toggle('is-muted-panel', !masterOn || vMode === 'off');
      violPanel.classList.toggle('is-active-panel', masterOn && vMode !== 'off');
    }
    if (violColorWrap) violColorWrap.style.opacity = (masterOn && vMode === 'highlight_red') ? '1' : '0.42';
    if (block) {
      block.classList.toggle('is-master-off', !masterOn);
      block.classList.toggle('is-active-ai', masterOn && (hiOn || vMode !== 'off'));
    }

    // Sync 3 quick 1-click violation mode pills
    ['off', 'highlight_red', 'mask_stars'].forEach((m) => {
      const btn = $(`elsttAiVModeBtn_${m}`);
      if (btn) {
        btn.classList.toggle('is-active', vMode === m);
        btn.setAttribute('aria-pressed', vMode === m ? 'true' : 'false');
      }
    });

    // Sync active dot on violation pane
    const vDot = $('elsttAiViolationDot');
    if (vDot) {
      vDot.className = `elstt-ai-pane-dot ${masterOn && vMode === 'highlight_red' ? 'is-red' : (masterOn && vMode === 'mask_stars' ? 'is-mask' : 'is-off')}`;
    }

    // Sync highlight preset color swatch ring
    document.querySelectorAll('#elsttAiHighlightPanel .elstt-ai-swatch-dot').forEach((btn) => {
      const sw = String(btn.dataset.swatch || '').toUpperCase();
      btn.classList.toggle('is-selected', sw === hiCol);
    });

    // Sync live summary pill in Card 5 header
    const pill = $('elsttAiCardModePill');
    if (pill) {
      if (!masterOn) {
        pill.textContent = '⏸️ Tắt (không tự chạy khi tạo SRT)';
        pill.classList.remove('is-on');
      } else {
        const parts = [];
        if (vMode === 'highlight_red') parts.push(`🔴 Tô đỏ (${vCol})`);
        else if (vMode === 'mask_stars') parts.push('✳️ Che ***');
        if (hiOn) parts.push(`✨ Tô màu (${hiCol})`);
        pill.textContent = parts.length ? parts.join(' · ') : '🟡 Đã bật · Chọn Vi phạm / Tô màu';
        pill.classList.toggle('is-on', parts.length > 0);
      }
    }
  }

  function renderColoredCaptionHtml(text, spans) {
    const raw = String(text ?? '');
    if (!raw || !Array.isArray(spans) || !spans.length) return esc(raw);
    const n = raw.length;
    const clean = spans
      .map((sp) => ({
        start: Math.max(0, Math.min(n, Number(sp?.start) || 0)),
        end: Math.max(0, Math.min(n, Number(sp?.end) || 0)),
        color: normalizeHexColor(sp?.color, sp?.kind === 'violation' ? '#FF3B30' : '#FFD84D'),
        kind: String(sp?.kind || 'highlight'),
        reason: String(sp?.reason || sp?.phrase || '')
      }))
      .filter((sp) => sp.end > sp.start)
      .sort((a, b) => a.start - b.start);
    if (!clean.length) return esc(raw);
    const out = [];
    let cursor = 0;
    for (const sp of clean) {
      if (sp.start < cursor) continue;
      if (sp.start > cursor) out.push(esc(raw.slice(cursor, sp.start)));
      const seg = raw.slice(sp.start, sp.end);
      const cls = sp.kind === 'violation' ? 'is-violation' : 'is-highlight';
      out.push(
        `<span class="elstt-span-token ${cls}" style="color:${esc(sp.color)}" title="${esc(sp.reason)}">${esc(seg)}</span>`
      );
      cursor = sp.end;
    }
    if (cursor < n) out.push(esc(raw.slice(cursor)));
    return out.join('');
  }

  function buildPreviewAiDisplay(rawText, aiReview) {
    let text = String(rawText ?? '');
    const spans = [];
    if (!aiReview || !aiReview.enabled || !text) return { text, spans };

    const violMatch = text.match(/cam kết|tốt nhất|100%|Zalo/i);
    if (violMatch && typeof violMatch.index === 'number') {
      const s = violMatch.index;
      const e = s + violMatch[0].length;
      if (aiReview.violation_mode === 'mask_stars') {
        text = `${text.slice(0, s)}***${text.slice(e)}`;
      } else if (aiReview.violation_mode === 'highlight_red') {
        spans.push({
          start: s,
          end: e,
          color: aiReview.violation_color || '#FF3B30',
          kind: 'violation',
          reason: 'Ví dụ từ vi phạm TikTok'
        });
      }
    }

    if (aiReview.highlight_enabled) {
      const hiMatch = text.match(/18K|Sunny Gems|12 chiếc|9\s*Mohs|vàng 18K|eighteen karat|12 pieces/i);
      if (hiMatch && typeof hiMatch.index === 'number') {
        const s = hiMatch.index;
        const e = s + hiMatch[0].length;
        const clashes = spans.some((sp) => s < sp.end && sp.start < e);
        if (!clashes) {
          spans.push({
            start: s,
            end: e,
            color: aiReview.highlight_color || '#FFD84D',
            kind: 'highlight',
            reason: 'Ví dụ AI tô màu câu từ'
          });
        }
      }
    }
    return { text, spans };
  }

  function scheduleAutoSavePrefs(extraPatch = {}, { immediate = false } = {}) {
    if (STATE.suppressAutoSave) return;
    if (window.SunnyUiInspector?.getState?.().previewMode) return;
    const cfg = readFormConfig();
    const patch = {
      active_profile_id: STATE.activeProfileId || '',
      working_config: cfg,
      bypass_cache: !!$('elsttBypassCacheChk')?.checked,
      always_new_track: !!$('elsttAlwaysNewTrackChk')?.checked,
      editor_view: STATE.editorView || 'timeline',
      playback_rate: Number.parseFloat($('elsttSpeedSel')?.value || '1') || 1,
      adv_open: $('elsttAdvancedParamsDetails') ? !!$('elsttAdvancedParamsDetails').open : true,
      auto_follow: $('elsttAutoFollowChk') ? !!$('elsttAutoFollowChk').checked : true,
      ...extraPatch
    };
    if ($('elsttFolderPathInput')?.value) {
      patch.folder_path = $('elsttFolderPathInput').value.trim();
    }
    try {
      localStorage.setItem('sunny.elstt.working_prefs.v1', JSON.stringify(patch));
    } catch (_err) {
      // ignore quota error
    }
    if (window.SunnyWorkspacePrefs?.save) {
      window.SunnyWorkspacePrefs.save(patch, { immediate });
    } else {
      fetch('/api/editor/elevenlabs/prefs/save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(patch)
      }).catch(() => {});
    }
  }

  function recolorActiveDraftSpansLive() {
    const dDir = STATE.editorDraftDir;
    if (!dDir) return;
    const map = STATE.cueSpansByDraft[dDir];
    if (!map || typeof map !== 'object') return;
    const hiColor = normalizeHexColor($('elsttAiHighlightColorHex')?.value, STATE.lastValidAiHighlightColor || '#FFD84D');
    const vColor = normalizeHexColor($('elsttAiViolationColorHex')?.value, STATE.lastValidAiViolationColor || '#FF3B30');
    Object.values(map).forEach((arr) => {
      if (!Array.isArray(arr)) return;
      arr.forEach((sp) => {
        if (!sp) return;
        sp.color = sp.kind === 'violation' ? vColor : hiColor;
      });
    });
    STATE.lastMonitorSig = '';
    renderCueList();
    updateMonitorDisplay({ forceStyle: true });
  }

  function renderMaxLinesBar() {
    const ml = STATE.maxLines === 1 ? 1 : 2;
    const bar = $('elsttMaxLinesBar');
    if (bar) bar.dataset.activeLines = String(ml);
    [1, 2].forEach((n) => {
      const btn = $(`elsttMaxLines_${n}`);
      if (!btn) return;
      const active = ml === n;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-checked', active ? 'true' : 'false');
    });
    const balChk = $('elsttPpBalancedWrap');
    const balChip = $('elsttPpBalancedWrapChip');
    if (balChk) balChk.disabled = ml === 1;
    if (balChip) {
      balChip.classList.toggle('is-dimmed', ml === 1);
      balChip.title = ml === 1
        ? 'Đang chọn chế độ 1 dòng — mọi câu sẽ tự chia gọn trong đúng 1 dòng an toàn'
        : 'Ưu tiên 1 dòng khi gọn; khi chọn 2 dòng thì chia cân đối, cấm dòng 2 lẻ 1 từ ngắn';
    }
    window.dispatchEvent(new CustomEvent('sunny:elstt-form-sync'));
  }

  function applyProfileToForm(profile, workingOverride = null) {
    if (!profile && !workingOverride) return;
    const base = profile || {};
    const ov = workingOverride && typeof workingOverride === 'object' ? workingOverride : {};
    const stt = { ...(base.stt || {}), ...(ov.stt || {}) };
    const pp = { ...(base.post_process || {}), ...(ov.post_process || {}) };
    const st = { ...(base.style || {}), ...(ov.style || {}) };
    const ae = { ...(base.audio_export || {}), ...(ov.audio_export || {}) };
    const ai = { ...DEFAULT_AI_REVIEW, ...(base.ai_review || {}), ...(ov.ai_review || {}) };

    const prevSuppress = STATE.suppressAutoSave;
    STATE.suppressAutoSave = true;
    try {
      if ($('elsttProfileName') && base.name !== undefined) $('elsttProfileName').value = base.name || '';
      if ($('elsttModelSel')) $('elsttModelSel').value = stt.model_id || 'scribe_v3';
      if ($('elsttNumbersFormat')) $('elsttNumbersFormat').value = stt.numbers_format || '';
      if ($('elsttLangInput')) $('elsttLangInput').value = stt.language_code ?? 'vi';
      if ($('elsttSecondaryLangs')) {
        $('elsttSecondaryLangs').value = Array.isArray(stt.secondary_language_codes)
          ? stt.secondary_language_codes.join(', ')
          : (stt.secondary_language_codes || '');
      }

      STATE.maxLines = Number(stt.max_lines) === 1 ? 1 : 2;
      renderMaxLinesBar();

      if ($('elsttNumSpeakers')) $('elsttNumSpeakers').value = stt.num_speakers ?? '';

      // AI Agent GPT fields (replaces ElevenLabs entity_detection & Sunny Dictionary)
      const masterOn = (ov.ai_review && typeof ov.ai_review.enabled === 'boolean')
        ? ov.ai_review.enabled
        : ((base.ai_review && typeof base.ai_review.enabled === 'boolean') ? base.ai_review.enabled : false);
      if ($('elsttAiMasterEnabled')) $('elsttAiMasterEnabled').checked = masterOn;
      renderGptModelSelect(ai.gpt_model || DEFAULT_GPT_MODEL);
      if ($('elsttAiViolationMode')) $('elsttAiViolationMode').value = ai.violation_mode || 'off';
      const vCol = normalizeHexColor(ai.violation_color, '#FF3B30');
      STATE.lastValidAiViolationColor = vCol;
      if ($('elsttAiViolationColorPicker')) $('elsttAiViolationColorPicker').value = vCol;
      if ($('elsttAiViolationColorHex')) $('elsttAiViolationColorHex').value = vCol;
      if ($('elsttAiViolationRules')) $('elsttAiViolationRules').value = ai.violation_rules || '';

      if ($('elsttAiHighlightEnabled')) $('elsttAiHighlightEnabled').checked = !!ai.highlight_enabled;
      const hiCol = normalizeHexColor(ai.highlight_color, '#FFD84D');
      STATE.lastValidAiHighlightColor = hiCol;
      if ($('elsttAiHighlightColorPicker')) $('elsttAiHighlightColorPicker').value = hiCol;
      if ($('elsttAiHighlightColorHex')) $('elsttAiHighlightColorHex').value = hiCol;
      if ($('elsttAiHighlightPrompt')) {
        $('elsttAiHighlightPrompt').value = ai.highlight_prompt || DEFAULT_AI_HIGHLIGHT_PROMPT;
      }
      syncAiPanelsUi();

      if ($('elsttPpStripPunct')) $('elsttPpStripPunct').checked = pp.strip_trailing_punctuation !== false;
      if ($('elsttPpSmartViSplit')) $('elsttPpSmartViSplit').checked = pp.smart_vi_split !== false;
      if ($('elsttPpBalancedWrap')) $('elsttPpBalancedWrap').checked = pp.balanced_two_line_wrap !== false;

      renderFontSelect(st.font_resource_id || '');
      if ($('elsttStyleSize')) $('elsttStyleSize').value = st.size ?? 8;
      if ($('elsttStyleColor')) $('elsttStyleColor').value = st.color || '#FFFFFF';
      if ($('elsttStyleBorderColor')) $('elsttStyleBorderColor').value = st.border_color || '#000000';
      if ($('elsttStyleBorderWidth')) $('elsttStyleBorderWidth').value = st.border_width ?? 12;
      STATE.styleYPercent = clampNum(st.y_percent, -50, 50, -26);

      if ($('elsttShadowEnabled')) $('elsttShadowEnabled').checked = st.shadow !== false;
      const ss = st.shadow_settings || DEFAULT_SHADOW_SETTINGS;
      const shColor = normalizeHexColor(ss.color, DEFAULT_SHADOW_SETTINGS.color);
      STATE.lastValidShadowColor = shColor;
      if ($('elsttShadowColorPicker')) $('elsttShadowColorPicker').value = shColor;
      if ($('elsttShadowColorHex')) $('elsttShadowColorHex').value = shColor;
      Object.entries(SHADOW_PARAM_LIMITS).forEach(([k, spec]) => {
        const v = Math.round(clampNum(ss[k], spec.min, spec.max, spec.def));
        if ($(spec.numId)) $(spec.numId).value = String(v);
        if ($(spec.rangeId)) $(spec.rangeId).value = String(v);
      });
      syncShadowDisabledUi();

      if ($('elsttTikTokSafeZone')) $('elsttTikTokSafeZone').checked = st.tiktok_safe_zone !== false;
      if ($('elsttTikTokSafeMode')) $('elsttTikTokSafeMode').value = st.tiktok_safe_mode || 'tiktok_standard';

      STATE.audioMode = ae.mode === 'video_tracks' ? 'video_tracks' : 'audio_tracks';
      renderAudioModeBar();
      syncConstraintStates();
      updateCapcutPreview();
      updateTimelineMonitorStyle();
      refreshTimelineSafetyMarkersInPlace();
      updateMonitorDisplay({ forceStyle: true });
      window.dispatchEvent(new CustomEvent('sunny:elstt-form-sync'));
    } finally {
      STATE.suppressAutoSave = prevSuppress;
    }
  }

  function readFormConfig() {
    const secLangsRaw = ($('elsttSecondaryLangs')?.value || '').split(/[\r\n,;\s]+/).map((s) => s.trim().toLowerCase()).filter(Boolean);
    const stt = {
      model_id: $('elsttModelSel')?.value || 'scribe_v3',
      language_code: ($('elsttLangInput')?.value || '').trim(),
      secondary_language_codes: secLangsRaw,
      numbers_format: $('elsttNumbersFormat')?.value || '',
      max_lines: STATE.maxLines === 1 ? 1 : 2,
      max_characters_per_line: null,
      max_segment_chars: null,
      max_segment_duration_s: null,
      segment_on_silence_longer_than_s: null,
      include_speakers: false,
      tag_audio_events: false,
      diarize: true,
      num_speakers: intOrNull($('elsttNumSpeakers')?.value),
      diarization_threshold: null,
      timestamps_granularity: 'character',
      temperature: null,
      seed: null,
      use_multi_channel: false,
      entity_detection: ''
    };
    const cleanPunct = !!$('elsttPpStripPunct')?.checked;
    const smartOn = $('elsttPpSmartViSplit') ? !!$('elsttPpSmartViSplit').checked : true;
    const post_process = {
      apply_sunny_glossary: false,
      strip_trailing_punctuation: cleanPunct,
      smart_vi_split: smartOn,
      balanced_two_line_wrap: $('elsttPpBalancedWrap') ? !!$('elsttPpBalancedWrap').checked : true,
      snap_short_gaps: smartOn,
      max_snap_gap_s: 0.20,
      clean_inner_punctuation: cleanPunct,
      collapse_colloquial_repeats: smartOn
    };
    const shadowColor = normalizeHexColor($('elsttShadowColorHex')?.value, STATE.lastValidShadowColor || '#000000');
    const style = {
      font_resource_id: $('elsttStyleFont')?.value || '',
      size: floatOrNull($('elsttStyleSize')?.value) ?? 8.0,
      color: ($('elsttStyleColor')?.value || '#FFFFFF').toUpperCase(),
      bold: false,
      border_color: ($('elsttStyleBorderColor')?.value || '#000000').toUpperCase(),
      border_width: floatOrNull($('elsttStyleBorderWidth')?.value) ?? 12.0,
      x_percent: 0.0,
      y_percent: clampNum(STATE.styleYPercent, -50, 50, -26),
      opacity_percent: 100.0,
      shadow: $('elsttShadowEnabled') ? !!$('elsttShadowEnabled').checked : true,
      shadow_settings: {
        color: shadowColor,
        opacity_percent: clampNum($('elsttShadowOpacity')?.value, 0, 100, DEFAULT_SHADOW_SETTINGS.opacity_percent),
        blur: clampNum($('elsttShadowBlur')?.value, 0, 100, DEFAULT_SHADOW_SETTINGS.blur),
        distance: clampNum($('elsttShadowDistance')?.value, 0, 100, DEFAULT_SHADOW_SETTINGS.distance),
        angle: clampNum($('elsttShadowAngle')?.value, -180, 180, DEFAULT_SHADOW_SETTINGS.angle)
      },
      tiktok_safe_zone: $('elsttTikTokSafeZone') ? !!$('elsttTikTokSafeZone').checked : true,
      tiktok_safe_mode: $('elsttTikTokSafeMode')?.value || 'tiktok_standard',
      safe_width_protect: true
    };
    const ai_review = {
      enabled: !!$('elsttAiMasterEnabled')?.checked,
      gpt_model: ($('elsttGptModelSel')?.value || DEFAULT_GPT_MODEL).trim() || DEFAULT_GPT_MODEL,
      violation_mode: ($('elsttAiViolationMode')?.value || 'off').trim() || 'off',
      violation_color: normalizeHexColor($('elsttAiViolationColorHex')?.value, STATE.lastValidAiViolationColor || '#FF3B30'),
      violation_rules: ($('elsttAiViolationRules')?.value || '').trim(),
      highlight_enabled: !!$('elsttAiHighlightEnabled')?.checked,
      highlight_color: normalizeHexColor($('elsttAiHighlightColorHex')?.value, STATE.lastValidAiHighlightColor || '#FFD84D'),
      highlight_prompt: ($('elsttAiHighlightPrompt')?.value || '').trim() || DEFAULT_AI_HIGHLIGHT_PROMPT
    };
    const byDraft = {};
    for (const d of (STATE.drafts || [])) {
      if (!d?.draft_dir || d.error) continue;
      ensureDraftTrackSelection(d);
      const setForMode = getActiveDraftTrackSet(d.draft_dir, STATE.audioMode);
      byDraft[d.draft_dir] = Array.from(setForMode);
    }
    if (STATE.inspectedDraftDir && !Object.prototype.hasOwnProperty.call(byDraft, STATE.inspectedDraftDir)) {
      byDraft[STATE.inspectedDraftDir] = Array.from(getActiveDraftTrackSet(STATE.inspectedDraftDir, STATE.audioMode));
    }
    const activeTrackIds = STATE.inspectedDraftDir
      ? Array.from(getActiveDraftTrackSet(STATE.inspectedDraftDir, STATE.audioMode))
      : [];
    const audio_export = {
      mode: STATE.audioMode === 'video_tracks' ? 'video_tracks' : 'audio_tracks',
      selected_track_ids: activeTrackIds,
      selected_track_ids_by_draft: byDraft
    };
    return { stt, post_process, style, audio_export, ai_review };
  }

  function syncConstraintStates() {
    const model = $('elsttModelSel')?.value || 'scribe_v3';
    const isV3 = model === 'scribe_v3';

    const numFmtEl = $('elsttNumbersFormat');
    if (numFmtEl) numFmtEl.disabled = !isV3;
    const secLangEl = $('elsttSecondaryLangs');
    if (secLangEl) secLangEl.disabled = !isV3;

    const numSpkEl = $('elsttNumSpeakers');
    if (numSpkEl) numSpkEl.disabled = false;
    syncAiPanelsUi();
  }

  /* ------------------------------------------------------------------
   * Live CapCut Preview Engine (ElevenLabs Settings + Subtitle Style)
   * ------------------------------------------------------------------ */

  function buildCapcutSimulationCues(cfg) {
    const { stt, post_process: pp } = cfg;
    const isV3 = stt.model_id === 'scribe_v3';
    const lang = (stt.language_code || '').toLowerCase();
    const isEn = lang.startsWith('en');
    const isZh = lang.startsWith('zh');
    const isJa = lang.startsWith('ja');
    const isKo = lang.startsWith('ko');
    const secLangs = isV3 ? (stt.secondary_language_codes || []).filter((c) => c && c !== lang) : [];
    const numFmt = isV3 ? (stt.numbers_format || '') : '';
    const brandTerm = 'Sunny Gems';

    const num18k = numFmt === 'words' ? (isEn ? 'eighteen karat' : 'mười tám ca') : '18K';
    const num9 = numFmt === 'words' ? (isEn ? 'nine' : 'chín') : '9';
    const num12 = numFmt === 'words' ? (isEn ? 'twelve' : 'mười hai') : '12';
    const mohsWord = 'Mohs';
    const bilingualBit = secLangs.length
      ? (isEn ? ' (Tinh hoa)' : (secLangs.includes('en') ? ' Ruby' : ` (${secLangs[0].toUpperCase()})`))
      : '';

    let rawSentences;
    if (isEn) {
      rawSentences = [
        `${brandTerm} ${num18k} ring${bilingualBit}, ${mohsWord} ${num9} brilliance.`,
        `Only ${num12} pieces crafted for this drop.`
      ];
    } else if (isZh) {
      rawSentences = [
        `${brandTerm} ${num18k} 宝石戒指${bilingualBit}, 硬度 ${mohsWord} ${num9}.`,
        `限量发售 ${num12} 件珍藏款式.`
      ];
    } else if (isJa) {
      rawSentences = [
        `${brandTerm} ${num18k} リング${bilingualBit}, 硬度 ${mohsWord} ${num9}.`,
        `限定 ${num12} 点のみの特別な仕上がり.`
      ];
    } else if (isKo) {
      rawSentences = [
        `${brandTerm} ${num18k} 반지${bilingualBit}, 경도 ${mohsWord} ${num9}.`,
        `단 ${num12}점만 제작된 리미티드 에디션.`
      ];
    } else {
      rawSentences = [
        `Nhẫn vàng ${num18k} ${brandTerm}${bilingualBit} cam kết sáng ${mohsWord} ${num9}.`,
        `Chỉ có ${num12} chiếc chế tác riêng hôm nay.`
      ];
    }

    if (stt.tag_audio_events) {
      rawSentences[1] = `${isEn ? '(laughter)' : '(tiếng cười)'} ${rawSentences[1]}`;
    }

    const maxLines = Number(stt.max_lines) === 1 ? 1 : 2;
    const maxCharsLine = cfg.style?.safe_width_protect !== false
      ? computePositionAwareSafeCharsClient(cfg.style, maxLines)
      : computeSafeMaxCharsClient(cfg.style);
    const maxSegDur = computeTikTokMaxSegDurClient(maxLines, maxCharsLine);
    const maxSegChars = maxCharsLine * maxLines;

    const effectiveDiarize = !!stt.diarize && !stt.use_multi_channel;
    const speakerTag = (idx) => {
      if (!stt.include_speakers) return '';
      if (stt.use_multi_channel) return `[channel_${idx % 2}] `;
      if (effectiveDiarize) return `[speaker_${idx % 2}] `;
      return '[speaker_0] ';
    };

    const cues = [];
    rawSentences.forEach((sentence, sIdx) => {
      const spk = speakerTag(sIdx);
      const words = sentence.split(/\s+/).filter(Boolean);
      const chunks = [];
      let buf = '';
      for (const w of words) {
        if (!buf) {
          buf = w;
        } else {
          const trial = `${buf} ${w}`;
          const fullTrial = `${spk}${trial}`;
          const fits = maxLines === 1
            ? lineFitsLimitClient(fullTrial, maxCharsLine)
            : (fullTrial.length <= maxSegChars && (pp.balanced_two_line_wrap !== false
              ? wrapCaptionBalancedClient(fullTrial, maxCharsLine)
              : wrapCaptionText(fullTrial, maxCharsLine)).split('\n').length <= 2);
          if (fits) {
            buf = trial;
          } else {
            chunks.push(buf);
            buf = w;
          }
        }
      }
      if (buf) chunks.push(buf);

      chunks.forEach((chunk) => {
        let text = `${spk}${chunk}`;
        if (pp.clean_inner_punctuation) {
          text = cleanInnerPunct(text);
        }
        if (maxLines === 1) {
          // Strict 1-line mode: never inject a line break inside a cue
          text = text.replace(/\s+/g, ' ').trim();
        } else if (pp.balanced_two_line_wrap !== false) {
          text = wrapCaptionBalancedClient(text, maxCharsLine);
        } else {
          text = wrapCaptionText(text, maxCharsLine);
        }
        if (pp.strip_trailing_punctuation) {
          text = stripTrailingPunct(text);
        }
        const estDur = Math.min(maxSegDur, Math.max(0.5, Number((chunk.length / 13.5).toFixed(1))));
        cues.push({
          text,
          speakerIdx: sIdx,
          durationS: estDur,
          charCount: text.replace(/\n/g, '').length,
          lineCount: text.split('\n').length
        });
      });
    });

    return cues.length ? cues : [{ text: 'Mẫu phụ đề CapCut', speakerIdx: 0, durationS: 2.0, charCount: 17, lineCount: 1 }];
  }

  function applySubtitleCssToElement(el, style, { scaleFactor = 1.65, minPx = 11, maxPx = 26, applyPosition = false, stageEl = null } = {}) {
    if (!el || !style) return;
    const size = Number(style.size) || 8.0;
    const color = style.color || '#FFFFFF';
    const bold = Boolean(style.bold);
    const bColor = style.border_color || '#000000';
    const bWidth = Number(style.border_width ?? 12.0);
    const yPct = Number(style.y_percent ?? -26.0);
    const shadow = style.shadow !== false;

    let px;
    let stageRatio;
    if (applyPosition && stageEl && stageEl.clientWidth > 60) {
      stageRatio = stageEl.clientWidth / TIKTOK_CANVAS_W;
      // Proportional 1:1 scale relative to CapCut 1080px canvas width
      const scaled = size * CAPCUT_FONT_UNIT_PX * stageRatio;
      px = Math.max(minPx, Math.min(maxPx, Number(scaled.toFixed(1))));
    } else {
      px = Math.max(minPx, Math.min(maxPx, Math.round(size * scaleFactor)));
      stageRatio = px / Math.max(8, size * CAPCUT_FONT_UNIT_PX);
    }
    const strokePx = bWidth > 0 ? Math.max(0.7, Math.min(3.0, bWidth / 13)) : 0;

    if (style.font_resource_id) {
      ensureCapCutFontLoaded(style.font_resource_id);
      const fam = fontFamilyNameForId(style.font_resource_id);
      const fontMeta = STATE.fonts.find((f) => f.resource_id === style.font_resource_id);
      const fallbackName = fontMeta?.name ? `"${fontMeta.name.replace(/"/g, '')}", ` : '';
      el.style.fontFamily = `"${fam}", ${fallbackName}system-ui, -apple-system, sans-serif`;
    } else {
      el.style.fontFamily = '';
    }

    el.style.fontSize = `${px}px`;
    el.style.color = color;
    el.style.fontWeight = bold ? '800' : '500';
    el.style.webkitTextStroke = strokePx > 0 ? `${strokePx.toFixed(1)}px ${bColor}` : '0px transparent';
    el.style.paintOrder = 'stroke fill';

    if (shadow) {
      const ss = style.shadow_settings || DEFAULT_SHADOW_SETTINGS;
      const shHex = normalizeHexColor(ss.color, '#000000');
      const r = Number.parseInt(shHex.slice(1, 3), 16);
      const g = Number.parseInt(shHex.slice(3, 5), 16);
      const b = Number.parseInt(shHex.slice(5, 7), 16);
      const alpha = clampNum(ss.opacity_percent, 0, 100, 100) / 100;
      const blurVal = clampNum(ss.blur, 0, 100, 15);
      const distVal = clampNum(ss.distance, 0, 100, 5);
      const deg = clampNum(ss.angle, -180, 180, -45);
      const rad = (deg * Math.PI) / 180;
      const distPx = distVal * 1.55 * Math.max(0.18, stageRatio);
      const offX = Number((Math.cos(rad) * distPx).toFixed(2));
      const offY = Number((-Math.sin(rad) * distPx).toFixed(2));
      const blurPx = Number(((px * blurVal) / 100).toFixed(2));
      el.style.textShadow = `${offX}px ${offY}px ${blurPx}px rgba(${r}, ${g}, ${b}, ${alpha.toFixed(3)})`;
    } else {
      el.style.textShadow = 'none';
    }

    if (applyPosition) {
      // Strictly centered horizontally (left = 50%), vertical-only movement (top = 50 - y_percent)
      const topPct = Math.max(2, Math.min(98, 50 - yPct));
      el.style.top = `${topPct.toFixed(2)}%`;
      el.style.left = '50.00%';
      el.style.transform = 'translate(-50%, -50%)';
    }
  }

  function updateCapcutPreview() {
    const pv = $('elsttStylePreviewText');
    if (!pv) return;
    const stage = $('elsttCapcutStage');
    const cfg = readFormConfig();
    const { stt, post_process: pp, style } = cfg;
    const simCues = buildCapcutSimulationCues(cfg);

    if (STATE.previewCueIndex >= simCues.length || STATE.previewCueIndex < 0) {
      STATE.previewCueIndex = 0;
    }
    const activeCue = simCues[STATE.previewCueIndex] || simCues[0];
    const pvAi = buildPreviewAiDisplay(activeCue.text, cfg.ai_review);
    if (pvAi.spans.length) {
      pv.innerHTML = renderColoredCaptionHtml(pvAi.text, pvAi.spans);
    } else {
      pv.textContent = pvAi.text;
    }
    applySubtitleCssToElement(pv, style, { scaleFactor: 1.32, minPx: 6, maxPx: 28, applyPosition: true, stageEl: stage });

    // Layer 1 & Layer 2: update 1:1 CapCut TikTok Safe Zone overlay, L-shaped safe polygon, width guide, and safe hints
    const maxLines = Number(stt.max_lines) === 1 ? 1 : 2;
    const safeSpec = getTikTokSafeSpec(style.tiktok_safe_mode);
    const widthRatio = effectiveLineMaxWidthClient(style);
    const autoLineChars = computePositionAwareSafeCharsClient(style, maxLines);
    const protectedSafeChars = computePositionAwareSafeCharsClient({ ...style, safe_width_protect: true }, maxLines);
    const autoSegDur = computeTikTokMaxSegDurClient(maxLines, autoLineChars);

    if (stage) {
      stage.dataset.safeMode = safeSpec.mode;
      stage.style.setProperty('--elstt-max-w-pct', `${Math.round(widthRatio * 100)}%`);
      stage.style.setProperty('--elstt-center-x', '50.00%');
    }
    const ttOverlay = $('elsttTikTokOverlay');
    if (ttOverlay) {
      ttOverlay.hidden = !style.tiktok_safe_zone;
    }
    const ttBottomLbl = $('elsttTtBottomLabel');
    if (ttBottomLbl) {
      ttBottomLbl.textContent = safeSpec.bottomLabel;
    }
    const ttSafePoly = $('elsttTtSafePolygon');
    if (ttSafePoly) {
      const l = safeSpec.leftPct;
      const t = safeSpec.topPct;
      const rFull = 100 - safeSpec.leftPct;
      const rRailTop = safeSpec.rightTopPct ?? 42;
      const rRail = 100 - safeSpec.rightPct;
      const b = 100 - safeSpec.bottomPct;
      ttSafePoly.setAttribute('points', `${l},${t} ${rFull},${t} ${rFull},${rRailTop} ${rRail},${rRailTop} ${rRail},${b} ${l},${b}`);
    }
    const safeHintEl = $('elsttSafeCharsHint');
    if (safeHintEl) {
      safeHintEl.textContent = `≤${autoLineChars}kt/dòng · ${maxLines} dòng · ≤${autoSegDur.toFixed(1)}s`;
      safeHintEl.style.color = '#86efac';
    }

    // Live TikTok safety check on the preview cue + understated studio status line
    const pvSafety = evaluateCueSafetyClient(activeCue.text, style, maxLines);
    pv.classList.toggle('is-danger', Boolean(style.tiktok_safe_zone && !pvSafety.safe));
    const banner = $('elsttPreviewSafetyBanner');
    if (banner) {
      if (!style.tiktok_safe_zone) {
        banner.className = 'elstt-pv-safety-banner is-warn';
        banner.textContent = `Lưới an toàn đang tắt · ≤${protectedSafeChars}kt`;
      } else if (pvSafety.safe) {
        banner.className = 'elstt-pv-safety-banner is-safe';
        banner.textContent = `Trong vùng an toàn ${safeSpec.mode === 'tiktok_shop' ? 'TikTok Shop' : 'TikTok'}`;
      } else {
        banner.className = `elstt-pv-safety-banner ${pvSafety.positionSafe ? 'is-warn' : 'is-danger'}`;
        banner.textContent = pvSafety.reasons.join(' · ');
      }
    }

    const modelPill = $('elsttPreviewModelPill');
    if (modelPill) {
      const yDisp = Math.round(style.y_percent);
      modelPill.textContent = `9:16 · Y ${yDisp > 0 ? '+' : ''}${yDisp}%`;
    }
    const cueHud = $('elsttPreviewCueHud');
    if (cueHud) {
      cueHud.textContent = `${STATE.previewCueIndex + 1}/${simCues.length} · ${activeCue.durationS.toFixed(1)}s`;
    }
    const fontHud = $('elsttPreviewFontHud');
    if (fontHud) {
      const fMeta = STATE.fonts.find((f) => f.resource_id === style.font_resource_id);
      fontHud.textContent = fMeta ? fMeta.name : 'Mặc định';
      fontHud.title = fMeta && fMeta.cached === false
        ? `${fMeta.name} (hiển thị gần đúng vì chưa tải cache CapCut cục bộ)`
        : (fMeta ? fMeta.name : 'Font mặc định CapCut PC');
    }

    // Minimal NLE segmented cue switcher (clean single bar, zero clutter)
    const tracksBox = $('elsttCapcutMiniTracks');
    if (tracksBox) {
      const cueBtns = simCues.map((c, idx) => (
        `<button type="button" class="elstt-cc-trk-cue ${idx === STATE.previewCueIndex ? 'is-active' : ''}" data-pv-cue="${idx}" title="Xem câu mẫu ${idx + 1} (${c.durationS.toFixed(1)}s)">Câu ${idx + 1}</button>`
      )).join('');
      tracksBox.innerHTML = `<div class="elstt-cc-trk-rail">${cueBtns}</div>`;
      if (!tracksBox.dataset.bound) {
        tracksBox.dataset.bound = '1';
        tracksBox.addEventListener('click', (ev) => {
          const btn = ev.target.closest('button[data-pv-cue]');
          if (!btn) return;
          STATE.previewCueIndex = Number.parseInt(btn.dataset.pvCue || '0', 10) || 0;
          updateCapcutPreview();
        });
      }
    }
  }

  function updateTimelineMonitorStyle() {
    const mon = $('elsttMonitorText');
    if (!mon) return;
    if (mon.classList.contains('is-empty')) return;
    const { style } = readFormConfig();
    applySubtitleCssToElement(mon, style, { scaleFactor: 1.85, minPx: 13, maxPx: 24, applyPosition: false });
  }

  /* ------------------------------------------------------------------
   * Draft & Track Lane Selection Rendering (Audio Tracks / Video Tracks)
   * ------------------------------------------------------------------ */

  function ensureDraftTrackSelection(draft) {
    const dir = draft?.draft_dir;
    if (!dir) return { audio_tracks: new Set(), video_tracks: new Set() };
    const tracks = Array.isArray(draft.tracks) ? draft.tracks : [];
    const audAudible = tracks.filter((t) => t.type === 'audio' && Number(t.audible_segment_count || 0) > 0);
    const vidAudible = tracks.filter((t) => t.type === 'video' && Number(t.audible_segment_count || 0) > 0);
    const validAudIds = new Set(audAudible.map((t) => t.track_id));
    const validVidIds = new Set(vidAudible.map((t) => t.track_id));

    let entry = STATE.trackIdsByDraft[dir];
    if (!entry) {
      const firstAud = audAudible[0];
      const mainVid = vidAudible.find((t) => t.is_main_video) || vidAudible[0];
      entry = {
        audio_tracks: new Set(firstAud ? [firstAud.track_id] : []),
        video_tracks: new Set(mainVid ? [mainVid.track_id] : [])
      };
      STATE.trackIdsByDraft[dir] = entry;
      return entry;
    }
    // Prune any stale track IDs if draft tracks were refreshed
    if (tracks.length) {
      entry.audio_tracks = new Set(Array.from(entry.audio_tracks).filter((id) => validAudIds.has(id)));
      entry.video_tracks = new Set(Array.from(entry.video_tracks).filter((id) => validVidIds.has(id)));
    }
    return entry;
  }

  function getActiveDraftTrackSet(draftDir, mode = STATE.audioMode) {
    if (!draftDir) return new Set();
    const draftObj = (STATE.inspectedDraft && STATE.inspectedDraft.draft_dir === draftDir)
      ? STATE.inspectedDraft
      : (STATE.drafts || []).find((d) => d.draft_dir === draftDir);
    const entry = draftObj
      ? ensureDraftTrackSelection(draftObj)
      : (STATE.trackIdsByDraft[draftDir] || { audio_tracks: new Set(), video_tracks: new Set() });
    return mode === 'video_tracks' ? entry.video_tracks : entry.audio_tracks;
  }

  function autoPickNonEmptyTabForDraft(draft) {
    if (!draft || !Array.isArray(draft.tracks)) return;
    const audCount = draft.tracks.filter((t) => t.type === 'audio' && Number(t.audible_segment_count || 0) > 0).length;
    const vidCount = draft.tracks.filter((t) => t.type === 'video' && Number(t.audible_segment_count || 0) > 0).length;
    if (STATE.audioMode === 'audio_tracks' && audCount === 0 && vidCount > 0) {
      STATE.audioMode = 'video_tracks';
    } else if (STATE.audioMode === 'video_tracks' && vidCount === 0 && audCount > 0) {
      STATE.audioMode = 'audio_tracks';
    }
  }

  function renderAudioModeBar() {
    const d = STATE.inspectedDraft;
    const audTotal = d && Array.isArray(d.tracks) ? d.tracks.filter((t) => t.type === 'audio').length : null;
    const vidTotal = d && Array.isArray(d.tracks) ? d.tracks.filter((t) => t.type === 'video').length : null;
    [
      { key: 'audio_tracks', base: '🎵 Chọn track Audio', cnt: audTotal },
      { key: 'video_tracks', base: '🎬 Chọn track Video', cnt: vidTotal }
    ].forEach(({ key, base, cnt }) => {
      const btn = $(`elsttAudioMode_${key}`);
      if (!btn) return;
      const active = STATE.audioMode === key;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
      btn.textContent = cnt !== null ? `${base} (${cnt})` : base;
    });
    renderTrackList();
  }

  function renderDraftList() {
    const box = $('elsttDraftList');
    const selCountEl = $('elsttSelectedDraftsCount');
    const runBtn = $('elsttRunBtn');
    const total = STATE.drafts.length;
    const selCount = STATE.selectedDraftDirs.size;

    if (selCountEl) selCountEl.textContent = `${selCount}/${total} Draft`;
    if (runBtn) {
      runBtn.disabled = STATE.busy || selCount === 0;
      runBtn.textContent = selCount > 1
        ? `🚀 Tạo & chèn SRT (${selCount} Draft)`
        : '🚀 Tạo & chèn SRT';
    }
    if (!box) return;
    if (!total) {
      box.innerHTML = '<p class="atelier-caption" style="margin:6px 10px;">Chưa có Draft</p>';
      return;
    }
    box.innerHTML = STATE.drafts.map((d) => {
      const checked = STATE.selectedDraftDirs.has(d.draft_dir);
      const active = STATE.inspectedDraftDir === d.draft_dir;
      const doneRes = STATE.resultsByDraft[d.draft_dir];
      const audCnt = d.audio_track_count ?? (Array.isArray(d.tracks) ? d.tracks.filter((t) => t.type === 'audio').length : 0);
      const vidCnt = d.video_track_count ?? (Array.isArray(d.tracks) ? d.tracks.filter((t) => t.type === 'video').length : 0);
      const statusPill = doneRes
        ? `<span class="badge-3d badge-stock" style="font-size:10.5px; padding:2px 7px;">✓ ${doneRes.cue_count} dòng${doneRes.cache_hit ? ' · Cache' : ''}</span>`
        : (d.error
          ? '<span class="badge-3d badge-need" style="font-size:10.5px; padding:2px 7px;">⚠ Lỗi đọc</span>'
          : `<span class="badge-3d" style="font-size:10.5px; padding:2px 7px;">🎵 ${audCnt} Audio · 🎬 ${vidCnt} Video · 📝 ${d.text_track_count || 0} chữ</span>`);
      return `
        <div class="elstt-draft-row ${active ? 'is-active' : ''}" data-draft-dir="${esc(d.draft_dir)}">
          <input type="checkbox" class="elstt-draft-chk" data-draft-dir="${esc(d.draft_dir)}" ${checked ? 'checked' : ''} aria-label="Chọn Draft ${esc(d.draft_name)}">
          <div class="elstt-draft-info">
            <strong>${esc(d.draft_name)}</strong>
            <small class="mono">${esc(d.draft_dir)} · ${Number(d.duration_s || 0).toFixed(1)}s</small>
          </div>
          <div>${statusPill}</div>
        </div>`;
    }).join('');

    if (!box.dataset.bound) {
      box.dataset.bound = '1';
      box.addEventListener('change', (ev) => {
        const chk = ev.target.closest('input.elstt-draft-chk');
        if (!chk) return;
        const dir = chk.dataset.draftDir || '';
        if (chk.checked) STATE.selectedDraftDirs.add(dir);
        else STATE.selectedDraftDirs.delete(dir);
        renderDraftList();
      });
      box.addEventListener('click', (ev) => {
        if (ev.target.closest('input.elstt-draft-chk')) return;
        const row = ev.target.closest('.elstt-draft-row');
        if (!row) return;
        const dir = row.dataset.draftDir || '';
        if (dir) window.SunnyElevenLabsStt.inspectDraft(dir);
      });
    }
  }

  function renderLaneStripHtml(track, draftDurS) {
    const dur = Math.max(1, Number(draftDurS || 0), Number(track.span_end_s || 0));
    const audSpans = Array.isArray(track.spans) ? track.spans : [];
    const mutedSpans = Array.isArray(track.muted_spans) ? track.muted_spans : [];
    const blocks = [];
    for (const sp of mutedSpans) {
      if (!Array.isArray(sp) || sp.length < 2) continue;
      const left = Math.max(0, Math.min(99.5, (Number(sp[0]) / dur) * 100));
      const width = Math.max(0.6, Math.min(100 - left, ((Number(sp[1]) - Number(sp[0])) / dur) * 100));
      blocks.push(`<span class="elstt-lane-seg is-muted" style="left:${left.toFixed(2)}%;width:${width.toFixed(2)}%;"></span>`);
    }
    for (const sp of audSpans) {
      if (!Array.isArray(sp) || sp.length < 2) continue;
      const left = Math.max(0, Math.min(99.5, (Number(sp[0]) / dur) * 100));
      const width = Math.max(0.8, Math.min(100 - left, ((Number(sp[1]) - Number(sp[0])) / dur) * 100));
      blocks.push(`<span class="elstt-lane-seg" style="left:${left.toFixed(2)}%;width:${width.toFixed(2)}%;"></span>`);
    }
    if (!blocks.length && Number(track.audible_segment_count || 0) > 0 && Number(track.total_duration_s || 0) > 0) {
      const width = Math.max(1.5, Math.min(100, (Number(track.total_duration_s) / dur) * 100));
      blocks.push(`<span class="elstt-lane-seg" style="left:0%;width:${width.toFixed(2)}%;"></span>`);
    }
    return `<div class="elstt-lane-strip" aria-hidden="true">${blocks.join('')}</div>`;
  }

  function renderTrackList() {
    const box = $('elsttTrackList');
    const titleEl = $('elsttInspectedDraftName');
    if (!box) return;
    const d = STATE.inspectedDraft;
    const targetType = STATE.audioMode === 'video_tracks' ? 'video' : 'audio';
    const tabTitle = targetType === 'video' ? 'Track Video' : 'Track Audio';
    const altMode = targetType === 'video' ? 'audio_tracks' : 'video_tracks';
    const altBtnLabel = targetType === 'video' ? '🎵 Chọn track Audio' : '🎬 Chọn track Video';

    if (titleEl) {
      if (d) {
        const audCnt = Array.isArray(d.tracks) ? d.tracks.filter((t) => t.type === 'audio').length : 0;
        const vidCnt = Array.isArray(d.tracks) ? d.tracks.filter((t) => t.type === 'video').length : 0;
        titleEl.hidden = false;
        titleEl.textContent = `${d.draft_name} · ${audCnt} Audio · ${vidCnt} Video`;
      } else {
        titleEl.hidden = true;
        titleEl.textContent = '';
      }
    }

    if (!d || !Array.isArray(d.tracks)) {
      box.innerHTML = '<p class="elstt-track-empty">Quét và chọn Draft để hiện các dãy track đang có</p>';
      return;
    }

    ensureDraftTrackSelection(d);
    const activeSet = getActiveDraftTrackSet(d.draft_dir, STATE.audioMode);
    const typeTracks = d.tracks.filter((t) => t.type === targetType);
    const otherTracks = d.tracks.filter((t) => t.type !== targetType);

    if (!typeTracks.length) {
      const switchHtml = otherTracks.length
        ? ` <button type="button" class="elstt-link-btn" data-switch-mode="${altMode}">Chuyển qua ${altBtnLabel} (${otherTracks.length}) →</button>`
        : '';
      box.innerHTML = `<div class="elstt-track-empty">Draft <b>${esc(d.draft_name)}</b> không có dãy ${tabTitle} nào.${switchHtml}</div>`;
    } else {
      const audibleInTab = typeTracks.filter((t) => Number(t.audible_segment_count || 0) > 0);
      const selectedCount = typeTracks.filter((t) => activeSet.has(t.track_id)).length;
      const toolbarHtml = `
        <div class="elstt-track-toolbar">
          <span>Có <b>${typeTracks.length}</b> dãy ${tabTitle} · Đã chọn <b>${selectedCount}</b> dãy để lấy SRT</span>
          ${audibleInTab.length >= 2 ? `<span class="elstt-track-quick-btns"><button type="button" class="elstt-link-btn" data-trk-bulk="all">Chọn tất cả</button><span>·</span><button type="button" class="elstt-link-btn" data-trk-bulk="none">Bỏ chọn</button></span>` : ''}
        </div>`;
      const draftDur = Math.max(
        1,
        Number(d.duration_s || 0),
        ...typeTracks.map((t) => Number(t.span_end_s || t.total_duration_s || 0))
      );
      const rowsHtml = typeTracks.map((t, idx) => {
        const hasAudio = Number(t.audible_segment_count || 0) > 0;
        const checked = hasAudio && activeSet.has(t.track_id);
        const icon = targetType === 'video' ? '🎬' : '🎵';
        const laneTitle = t.lane_label || (targetType === 'video' ? `Video ${idx + 1}` : `Audio ${idx + 1}`);
        const samples = Array.isArray(t.sample_materials) && t.sample_materials.length
          ? t.sample_materials.slice(0, 2).join(', ')
          : '';
        const rangeTxt = (Number(t.span_end_s || 0) > 0)
          ? `${fmtShortMmSs(t.span_start_s || 0)}–${fmtShortMmSs(t.span_end_s)}`
          : `${Number(t.total_duration_s || 0).toFixed(1)}s`;
        const metaTxt = hasAudio
          ? `${rangeTxt} · ${Number(t.total_duration_s || 0).toFixed(1)}s · vol ${Math.round((t.avg_volume || 0) * 100)}%`
          : `${t.segment_count || 0} đoạn`;
        const statusTxt = t.status_label || (hasAudio ? `Có tiếng · ${t.audible_segment_count} đoạn` : 'Không có tiếng');
        const tagCls = hasAudio ? 'is-voice' : 'is-muted';
        return `
          <label class="elstt-track-row ${checked ? 'is-selected' : ''} ${hasAudio ? '' : 'is-disabled'}" data-track-id="${esc(t.track_id)}">
            <div class="elstt-track-head">
              <div class="elstt-track-left">
                <input type="checkbox" class="elstt-trk-chk" data-track-id="${esc(t.track_id)}" ${checked ? 'checked' : ''} ${hasAudio ? '' : 'disabled'}>
                <div>
                  <b>${icon} ${esc(laneTitle)}</b>
                  ${samples ? `<span class="elstt-track-samples mono">${esc(samples)}</span>` : ''}
                </div>
              </div>
              <div class="elstt-track-right">
                <span class="elstt-track-meta mono">${esc(metaTxt)}</span>
                <span class="elstt-track-tag ${tagCls}">${esc(statusTxt)}</span>
              </div>
            </div>
            ${renderLaneStripHtml(t, draftDur)}
          </label>`;
      }).join('');
      box.innerHTML = toolbarHtml + rowsHtml;
    }

    if (!box.dataset.bound) {
      box.dataset.bound = '1';
      box.addEventListener('click', (ev) => {
        const swBtn = ev.target.closest('button[data-switch-mode]');
        if (swBtn) {
          const nextMode = swBtn.dataset.switchMode === 'video_tracks' ? 'video_tracks' : 'audio_tracks';
          window.SunnyElevenLabsStt?.setAudioMode?.(nextMode);
          return;
        }
        const bulkBtn = ev.target.closest('button[data-trk-bulk]');
        if (bulkBtn && STATE.inspectedDraft) {
          const curDraft = STATE.inspectedDraft;
          const curType = STATE.audioMode === 'video_tracks' ? 'video' : 'audio';
          const setRef = getActiveDraftTrackSet(curDraft.draft_dir, STATE.audioMode);
          setRef.clear();
          if (bulkBtn.dataset.trkBulk === 'all') {
            for (const trk of (curDraft.tracks || [])) {
              if (trk.type === curType && Number(trk.audible_segment_count || 0) > 0) {
                setRef.add(trk.track_id);
              }
            }
          }
          renderTrackList();
          updateCapcutPreview();
          if (STATE.editorDraftDir && STATE.editorDraftDir === curDraft.draft_dir) {
            if (setRef.size > 0) {
              window.SunnyElevenLabsStt.loadDraftPreviewAudio(false);
            } else {
              STATE.previewAudioByDraft[STATE.editorDraftDir] = {
                loading: false,
                error: 'Hãy tick chọn ít nhất 1 dãy track để nghe & lấy SRT.',
                mode: STATE.audioMode,
                sig: currentAudioConfigSig(STATE.editorDraftDir)
              };
              bindAudioElementFromPreview(null);
            }
          }
        }
      });
      box.addEventListener('change', (ev) => {
        const chk = ev.target.closest('input.elstt-trk-chk');
        if (!chk || !STATE.inspectedDraftDir) return;
        const tid = chk.dataset.trackId || '';
        const setRef = getActiveDraftTrackSet(STATE.inspectedDraftDir, STATE.audioMode);
        if (chk.checked) setRef.add(tid);
        else setRef.delete(tid);
        renderTrackList();
        updateCapcutPreview();
        if (STATE.editorDraftDir && STATE.editorDraftDir === STATE.inspectedDraftDir) {
          if (setRef.size > 0) {
            window.SunnyElevenLabsStt.loadDraftPreviewAudio(false);
          } else {
            STATE.previewAudioByDraft[STATE.editorDraftDir] = {
              loading: false,
              error: 'Hãy tick chọn ít nhất 1 dãy track để nghe & lấy SRT.',
              mode: STATE.audioMode,
              sig: currentAudioConfigSig(STATE.editorDraftDir)
            };
            bindAudioElementFromPreview(null);
          }
        }
      });
    }
  }

  function renderJobProgress() {
    const box = $('elsttProgressBox');
    const job = STATE.activeJob;
    if (!box) return;
    if (!job) {
      box.hidden = true;
      window.dispatchEvent(new CustomEvent('sunny:elstt-progress', { detail: { active: false, pct: 0, msg: '' } }));
      return;
    }
    box.hidden = false;
    const fill = $('elsttProgressFill');
    const msg = $('elsttProgressMsg');
    const list = $('elsttJobItems');
    const pctVal = Math.max(4, Math.min(100, Number(job.progress_percent || 0)));
    const msgStr = `${job.current_message || ''} (${job.completed}/${job.total})`;
    if (fill) fill.style.width = `${pctVal}%`;
    if (msg) msg.textContent = msgStr;
    window.dispatchEvent(new CustomEvent('sunny:elstt-progress', { detail: { active: true, pct: pctVal, msg: msgStr } }));
    if (list) {
      list.innerHTML = (job.items || []).map((it) => {
        const icon = it.status === 'done' ? '🟢' : (it.status === 'error' ? '🔴' : '⏳');
        return `<div class="elstt-job-item-row">
          <span class="elstt-job-item-name">${icon} <b>${esc(it.draft_name)}</b></span>
          <span class="elstt-job-item-status">${esc(it.step_message || it.status)}</span>
        </div>`;
      }).join('');
    }
  }

  /* ------------------------------------------------------------------
   * Interactive Audio + SRT Timeline Engine
   * ------------------------------------------------------------------ */

  function currentAudioConfigSig(draftDir) {
    const mode = STATE.audioMode === 'video_tracks' ? 'video_tracks' : 'audio_tracks';
    const idSet = getActiveDraftTrackSet(draftDir || STATE.inspectedDraftDir, mode);
    return `${mode}::${Array.from(idSet || []).sort().join(',')}`;
  }

  function normalizeTimelineCuesInPlace(focusCue = null) {
    STATE.timelineCues.sort((a, b) => (a.startMs - b.startMs) || (a.endMs - b.endMs));
    const MIN_DUR = 100;
    for (let i = 0; i < STATE.timelineCues.length; i++) {
      const cur = STATE.timelineCues[i];
      cur.startMs = Math.max(0, Math.round(cur.startMs));
      cur.endMs = Math.max(cur.startMs + MIN_DUR, Math.round(cur.endMs));
      if (i > 0) {
        const prev = STATE.timelineCues[i - 1];
        if (cur.startMs < prev.endMs) {
          if (cur.startMs >= prev.startMs + MIN_DUR) {
            prev.endMs = cur.startMs;
          } else {
            cur.startMs = prev.endMs;
            cur.endMs = Math.max(cur.endMs, cur.startMs + MIN_DUR);
          }
        }
      }
    }
    if (focusCue) {
      STATE.selectedCueIdx = STATE.timelineCues.indexOf(focusCue);
    }
  }

  function getTimelineDurationS() {
    const cueMaxS = STATE.timelineCues.reduce((mx, c) => Math.max(mx, (c.endMs || 0) / 1000), 0);
    const prevDur = Number(STATE.previewAudioByDraft[STATE.editorDraftDir]?.duration_s || 0);
    const draftDur = Number(STATE.drafts.find((d) => d.draft_dir === STATE.editorDraftDir)?.duration_s || 0);
    return Math.max(4, STATE.audioDurationS || 0, prevDur, cueMaxS + 0.5, draftDur);
  }

  function getPxPerSec() {
    const zoom = ZOOM_LEVELS[STATE.zoomIdx] || 1.0;
    const vp = $('elsttTimelineViewport');
    const dur = getTimelineDurationS();
    const minFit = vp ? Math.max(6, (vp.clientWidth - 4) / Math.max(4, dur)) : BASE_PX_PER_SEC;
    return Math.max(minFit, BASE_PX_PER_SEC * zoom);
  }

  function getTimelineWidthPx() {
    const vp = $('elsttTimelineViewport');
    const dur = getTimelineDurationS();
    const computed = Math.round(dur * getPxPerSec());
    return Math.max(vp?.clientWidth || 420, computed);
  }

  function findActiveCueIndexAt(sec) {
    const ms = Math.round((Number(sec) || 0) * 1000);
    for (let i = 0; i < STATE.timelineCues.length; i++) {
      const c = STATE.timelineCues[i];
      if (ms >= c.startMs && ms < c.endMs) return i;
    }
    // Exact end-of-cue fallback only when no subsequent cue starts at the same ms
    for (let i = STATE.timelineCues.length - 1; i >= 0; i--) {
      const c = STATE.timelineCues[i];
      if (ms === c.endMs) return i;
    }
    return -1;
  }

  function syncCuesToTextareaAndDraftCache() {
    const srt = serializeCuesToSrt(STATE.timelineCues);
    const ta = $('elsttSrtEditor');
    if (ta) {
      ta.value = srt;
    }
    if (STATE.editorDraftDir) {
      STATE.draftSrtDrafts[STATE.editorDraftDir] = srt;
    }
    updateCueCounter();
  }

  function renderTimelineRuler(widthPx, durS, pxPerSec) {
    const ruler = $('elsttTimelineRuler');
    if (!ruler) return;
    let stepS = 1;
    if (pxPerSec < 22) stepS = 10;
    else if (pxPerSec < 40) stepS = 5;
    else if (pxPerSec < 75) stepS = 2;
    else if (pxPerSec > 160) stepS = 0.5;

    const ticks = [];
    for (let t = 0; t <= durS + 0.001; t += stepS) {
      const left = Math.round(t * pxPerSec);
      if (left > widthPx - 8) break;
      const m = Math.floor(t / 60);
      const s = t % 60;
      const lbl = stepS < 1 ? `${m}:${s.toFixed(1).padStart(4, '0')}` : `${m}:${pad2(s)}`;
      ticks.push(`<div class="elstt-tl-tick" style="left:${left}px;">${lbl}</div>`);
    }
    ruler.innerHTML = ticks.join('');
  }

  function renderWaveformCanvas() {
    const cv = $('elsttWaveformCanvas');
    const stage = $('elsttTimelineStage');
    if (!cv || !stage) return;
    const widthPx = getTimelineWidthPx();
    const heightPx = Math.max(40, Math.round(cv.clientHeight || 56));
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    // Keep canvas buffer safely below Chromium's 32767px dimension limit even on >10-min drafts
    const maxCanvasBufW = 16000;
    const scaleX = Math.min(dpr, maxCanvasBufW / Math.max(1, widthPx));
    const bufW = Math.max(1, Math.round(widthPx * scaleX));
    const bufH = Math.max(1, Math.round(heightPx * dpr));
    if (cv.width !== bufW || cv.height !== bufH) {
      cv.width = bufW;
      cv.height = bufH;
    }
    const ctx = cv.getContext('2d');
    if (!ctx) return;
    ctx.save();
    ctx.scale(bufW / Math.max(1, widthPx), bufH / heightPx);
    ctx.clearRect(0, 0, widthPx, heightPx);

    const isAura = document.body.getAttribute('data-theme') === 'aura-clash';
    const meta = STATE.previewAudioByDraft[STATE.editorDraftDir];
    const peaks = Array.isArray(meta?.peaks) && meta.peaks.length ? meta.peaks : null;
    const durS = getTimelineDurationS();
    const playX = Math.max(0, Math.min(widthPx, (STATE.currentTimeS / durS) * widthPx));

    // Subtle centerline
    ctx.strokeStyle = 'rgba(187, 206, 219, 0.14)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(0, heightPx / 2);
    ctx.lineTo(widthPx, heightPx / 2);
    ctx.stroke();

    if (!peaks) {
      ctx.fillStyle = meta?.error ? 'rgba(251, 191, 36, 0.85)' : 'rgba(158, 179, 197, 0.5)';
      ctx.font = '11px system-ui, sans-serif';
      const label = meta?.loading
        ? 'Đang xuất sóng âm từ Draft…'
        : (meta?.error
          ? `⚠ ${String(meta.error).slice(0, 88)}`
          : 'Bấm "🔄 Audio" hoặc chọn Draft để nạp sóng âm');
      ctx.fillText(label, 66, heightPx / 2 + 4);
      ctx.restore();
      return;
    }

    const audioDur = Math.max(0.1, Number(meta.duration_s || STATE.audioDurationS || durS));
    const audioWidthPx = Math.min(widthPx, (audioDur / durS) * widthPx);
    const barGap = 1;
    const barW = Math.max(2, Math.floor(audioWidthPx / peaks.length) - barGap);
    const stepX = audioWidthPx / peaks.length;

    const cs = isAura ? getComputedStyle(document.body) : null;
    const acPri = isAura ? ((cs?.getPropertyValue('--ac-pri') || '').trim() || '#a84dff') : '';
    const acSec = isAura ? ((cs?.getPropertyValue('--ac-sec') || '').trim() || '#f056ff') : '';
    let activeFill = '#e7ca96';
    if (isAura) {
      const grad = ctx.createLinearGradient(0, 4, 0, heightPx - 4);
      grad.addColorStop(0, acSec);
      grad.addColorStop(0.5, acPri);
      grad.addColorStop(1, acSec);
      activeFill = grad;
    }
    const idleColor = isAura ? 'rgba(148, 163, 218, 0.36)' : 'rgba(158, 179, 197, 0.42)';
    const wDraw = Math.max(1.5, Math.min(barW, stepX - 0.5));

    for (let i = 0; i < peaks.length; i++) {
      const amp = Math.max(0.05, Math.min(1, Number(peaks[i]) || 0.05));
      const x = i * stepX;
      const barH = Math.max(3, amp * (heightPx - 10));
      const y = (heightPx - barH) / 2;
      const played = x <= playX;
      ctx.fillStyle = played ? activeFill : idleColor;
      ctx.fillRect(x, y, wDraw, barH);
      if (isAura && played && amp > 0.35) {
        ctx.fillStyle = 'rgba(255, 255, 255, 0.42)';
        ctx.fillRect(x, y, wDraw, 1.5);
      }
    }
    ctx.restore();
  }

  function renderTimelineCueBlocks() {
    const lane = $('elsttTimelineCueBlocks');
    const stage = $('elsttTimelineStage');
    if (!lane || !stage) return;
    const durS = getTimelineDurationS();
    const pxPerSec = getPxPerSec();
    const widthPx = getTimelineWidthPx();
    const cfg = readFormConfig();

    stage.style.width = `${widthPx}px`;
    renderTimelineRuler(widthPx, durS, pxPerSec);

    lane.innerHTML = STATE.timelineCues.map((c, idx) => {
      const leftPx = Math.max(0, Math.round((c.startMs / 1000) * pxPerSec));
      const rawW = Math.round(((c.endMs - c.startMs) / 1000) * pxPerSec);
      const wPx = Math.max(22, rawW);
      const safety = evaluateCueSafetyClient(c.text, cfg.style, cfg.stt.max_lines);
      const dangerCls = cfg.style.tiktok_safe_zone && !safety.safe
        ? (!safety.widthSafe ? 'is-danger' : 'is-warn')
        : '';
      const cls = [
        'elstt-tl-cue-block',
        idx === STATE.selectedCueIdx ? 'is-selected' : '',
        idx === STATE.playingCueIdx ? 'is-playing' : '',
        dangerCls
      ].filter(Boolean).join(' ');
      const oneLine = String(c.text || '').replace(/\s+/g, ' ').trim();
      const warnTitle = safety.reasons.length ? ` · ⚠ ${safety.reasons.join(', ')}` : '';
      const warnIco = dangerCls ? '<span class="elstt-tl-cue-warn-ico" aria-hidden="true">⚠</span>' : '';
      return `
        <div class="${cls}" data-cue-idx="${idx}" style="left:${leftPx}px; width:${wPx}px;" title="#${idx + 1} (${formatCompactTs(c.startMs)} → ${formatCompactTs(c.endMs)}): ${esc(oneLine)}${esc(warnTitle)}">
          <div class="elstt-tl-handle elstt-tl-handle-l" data-edge="l" data-cue-idx="${idx}"></div>
          ${warnIco}
          <span class="elstt-tl-cue-num">#${idx + 1}</span>
          <span class="elstt-tl-cue-txt">${esc(oneLine)}</span>
          <div class="elstt-tl-handle elstt-tl-handle-r" data-edge="r" data-cue-idx="${idx}"></div>
        </div>`;
    }).join('');

    renderWaveformCanvas();
    updatePlayheadUi();
    updateSafetyGateUi();
  }

  function renderCueList() {
    const box = $('elsttCueList');
    if (!box) return;
    if (!STATE.timelineCues.length) {
      box.innerHTML = '<div class="elstt-cue-empty">Chưa có câu SRT — bấm "🚀 Tạo & chèn SRT" hoặc "+ Câu".</div>';
      updateSafetyGateUi();
      return;
    }
    const cfg = readFormConfig();
    const spansMap = STATE.cueSpansByDraft[STATE.editorDraftDir] || {};
    box.innerHTML = STATE.timelineCues.map((c, idx) => {
      const cueSpans = Array.isArray(spansMap[String(idx + 1)]) ? spansMap[String(idx + 1)] : [];
      const durS = Math.max(0.1, (c.endMs - c.startMs) / 1000);
      const safety = evaluateCueSafetyClient(c.text, cfg.style, cfg.stt.max_lines);
      const statCls = !safety.widthSafe
        ? 'is-danger'
        : (!safety.positionSafe ? 'is-warn' : '');
      const statLabel = !safety.safe && cfg.style.tiktok_safe_zone
        ? `${durS.toFixed(1)}s · ⚠ ${safety.reasons[0] || `${safety.longestChars}kt`}`
        : `${durS.toFixed(1)}s · ${safety.longestChars}kt`;
      const hasViol = cueSpans.some((sp) => sp.kind === 'violation');
      const hasHi = cueSpans.some((sp) => sp.kind === 'highlight');
      const cls = [
        'elstt-cue-row',
        idx === STATE.selectedCueIdx ? 'is-selected' : '',
        idx === STATE.playingCueIdx ? 'is-playing' : '',
        hasViol ? 'has-ai-violation' : '',
        hasHi ? 'has-ai-highlight' : '',
        (cfg.style.tiktok_safe_zone && !safety.widthSafe) ? 'is-danger' : '',
        (cfg.style.tiktok_safe_zone && safety.widthSafe && !safety.positionSafe) ? 'is-warn' : ''
      ].filter(Boolean).join(' ');
      const aiTagsHtml = cueSpans.length
        ? `<div class="elstt-cue-ai-tags">${cueSpans.map((sp) => {
            const isV = sp.kind === 'violation';
            const dotColor = esc(sp.color || (isV ? '#FF3B30' : '#FFD84D'));
            const lbl = isV ? `🔴 ${esc(sp.phrase || '')}` : `✨ ${esc(sp.phrase || '')}`;
            const tip = sp.reason ? esc(sp.reason) : (isV ? 'Vi phạm TikTok' : 'AI tô màu nhấn mạnh');
            return `<span class="elstt-cue-ai-pill ${isV ? 'is-viol' : 'is-hi'}" style="--tag-col:${dotColor}" title="${tip}">${lbl}</span>`;
          }).join('')}</div>`
        : '';
      return `
        <div class="${cls}" data-cue-idx="${idx}">
          <div class="elstt-cue-row-top">
            <button type="button" class="elstt-cue-play-btn" data-cue-play="${idx}" title="Nghe câu #${idx + 1}">▶</button>
            <span class="mono elstt-cue-idx">#${idx + 1}</span>
            <input type="text" class="elstt-cue-time-inp" data-cue-time="start" data-cue-idx="${idx}" value="${esc(formatCompactTs(c.startMs))}" aria-label="Bắt đầu câu ${idx + 1}">
            <span class="elstt-muted" style="font-size:10px;">→</span>
            <input type="text" class="elstt-cue-time-inp" data-cue-time="end" data-cue-idx="${idx}" value="${esc(formatCompactTs(c.endMs))}" aria-label="Kết thúc câu ${idx + 1}">
            <span class="mono elstt-cue-stat ${statCls}" data-cue-stat="${idx}" title="${esc(safety.reasons.join(' · ') || 'An toàn TikTok')}">${esc(statLabel)}</span>
          </div>
          <textarea class="elstt-cue-text-inp" rows="1" data-cue-text="${idx}" aria-label="Nội dung phụ đề câu ${idx + 1}">${esc(c.text)}</textarea>
          ${aiTagsHtml}
          <div class="elstt-cue-row-actions">
            <button type="button" class="elstt-cue-act-btn" data-cue-insert="${idx}" title="Chèn câu sau câu này">+</button>
            <button type="button" class="elstt-cue-act-btn" data-cue-del="${idx}" title="Xóa câu này">×</button>
          </div>
        </div>`;
    }).join('');
    updateSafetyGateUi();
  }

  function applyCueSafetyToDom(idx, c, safety, zoneOn, blocksLane, cueList) {
    const isDanger = zoneOn && !safety.widthSafe;
    const isWarn = zoneOn && safety.widthSafe && !safety.positionSafe;

    if (blocksLane) {
      const blk = blocksLane.querySelector(`.elstt-tl-cue-block[data-cue-idx="${idx}"]`);
      if (blk) {
        blk.classList.toggle('is-danger', isDanger);
        blk.classList.toggle('is-warn', isWarn);
        const oneLine = String(c.text || '').replace(/\s+/g, ' ').trim();
        const warnTitle = safety.reasons.length ? ` · ⚠ ${safety.reasons.join(', ')}` : '';
        blk.title = `#${idx + 1} (${formatCompactTs(c.startMs)} → ${formatCompactTs(c.endMs)}): ${oneLine}${warnTitle}`;
        const ico = blk.querySelector('.elstt-tl-cue-warn-ico');
        if ((isDanger || isWarn) && !ico) {
          const span = document.createElement('span');
          span.className = 'elstt-tl-cue-warn-ico';
          span.setAttribute('aria-hidden', 'true');
          span.textContent = '⚠';
          const numEl = blk.querySelector('.elstt-tl-cue-num');
          if (numEl) blk.insertBefore(span, numEl);
        } else if (!isDanger && !isWarn && ico) {
          ico.remove();
        }
      }
    }

    if (cueList) {
      const row = cueList.querySelector(`.elstt-cue-row[data-cue-idx="${idx}"]`);
      if (row) {
        row.classList.toggle('is-danger', isDanger);
        row.classList.toggle('is-warn', isWarn);
      }
      const statEl = cueList.querySelector(`[data-cue-stat="${idx}"]`);
      if (statEl) {
        const durS = Math.max(0.1, (c.endMs - c.startMs) / 1000);
        statEl.textContent = !safety.safe && zoneOn
          ? `${durS.toFixed(1)}s · ⚠ ${safety.reasons[0] || `${safety.longestChars}kt`}`
          : `${durS.toFixed(1)}s · ${safety.longestChars}kt`;
        statEl.classList.toggle('is-danger', !safety.widthSafe);
        statEl.classList.toggle('is-warn', safety.widthSafe && !safety.positionSafe);
        statEl.title = safety.reasons.join(' · ') || 'An toàn TikTok';
      }
    }
  }

  function refreshTimelineSafetyMarkersInPlace() {
    const cfg = readFormConfig();
    const zoneOn = !!cfg.style.tiktok_safe_zone;
    const blocksLane = $('elsttTimelineCueBlocks');
    const cueList = $('elsttCueList');

    for (let idx = 0; idx < STATE.timelineCues.length; idx++) {
      const c = STATE.timelineCues[idx];
      const safety = evaluateCueSafetyClient(c.text, cfg.style, cfg.stt.max_lines);
      applyCueSafetyToDom(idx, c, safety, zoneOn, blocksLane, cueList);
    }
    updateSafetyGateUi();
  }

  function updateSafetyGateUi() {
    const badge = $('elsttSafetyGateBadge');
    const autoFitBtn = $('elsttAutoFitSafeBtn');
    const aiRerunBtn = $('elsttRunAiReviewBtn');
    const aiCardRunBtn = $('elsttAiCardRunBtn');
    const aiBadge = $('elsttAiSummaryBadge');
    const aiCardRep = $('elsttAiCardReportBadge');
    const total = STATE.timelineCues.length;
    const cfg = readFormConfig();
    const maxLines = Number(cfg.stt.max_lines) === 1 ? 1 : 2;
    const safeSpec = getTikTokSafeSpec(cfg.style.tiktok_safe_mode);
    const wordsMeta = STATE.cachedWordsMetaByDraft[STATE.editorDraftDir] || null;
    const hasWords = !!(wordsMeta?.hasWords || STATE.resultsByDraft[STATE.editorDraftDir]?.has_cached_words);

    if (autoFitBtn) {
      autoFitBtn.disabled = STATE.busy || (!total && !hasWords);
    }
    const aiMasterOn = !!cfg.ai_review.enabled;
    const aiSubOn = cfg.ai_review.violation_mode !== 'off' || !!cfg.ai_review.highlight_enabled;
    const aiActive = aiMasterOn && aiSubOn;
    const aiRunDisabled = STATE.busy || !total || !aiActive;
    const aiDisabledHint = !aiMasterOn
      ? 'Mục 5. AI Agent GPT đang TẮT — gạt công tắc Đang BẬT ở tiêu đề mục 5 để chạy'
      : (!aiSubOn ? 'Chọn Rà vi phạm hoặc bật ✨ AI Tô màu câu từ trước khi chạy' : '');
    if (aiRerunBtn) {
      aiRerunBtn.disabled = aiRunDisabled;
      if (aiDisabledHint) aiRerunBtn.title = aiDisabledHint;
    }
    if (aiCardRunBtn) {
      aiCardRunBtn.disabled = aiRunDisabled;
      if (aiDisabledHint) aiCardRunBtn.title = aiDisabledHint;
    }
    const rep = STATE.aiReportByDraft[STATE.editorDraftDir] || STATE.resultsByDraft[STATE.editorDraftDir]?.ai_review_report;
    if (aiBadge) {
      if (rep && rep.ran) {
        aiBadge.hidden = false;
        aiBadge.textContent = `🤖 ${rep.model || 'GPT'}: ${rep.violation_count || 0} vi phạm · ${rep.highlight_count || 0} tô màu`;
      } else {
        aiBadge.hidden = true;
      }
    }
    if (aiCardRep) {
      if (!aiMasterOn) {
        aiCardRep.textContent = '⏸️ AI Agent GPT đang TẮT — bấm Tạo & chèn SRT sẽ KHÔNG tự chạy GPT. Gạt công tắc BẬT phía trên khi cần.';
      } else if (rep && rep.ran) {
        aiCardRep.textContent = `✓ Đã quét (${rep.model || 'GPT'}): ${rep.violation_count || 0} vi phạm · ${rep.highlight_count || 0} cụm tô màu`;
      } else if (!total) {
        aiCardRep.textContent = '⚡ Tạo hoặc mở SRT ở mục 4 rồi bấm chạy AI GPT ngay tại đây (0 điểm ElevenLabs)';
      } else if (!aiSubOn) {
        aiCardRep.textContent = '💡 Chọn chế độ Rà vi phạm hoặc bật ✨ AI Tô màu câu từ để chạy AI GPT';
      } else {
        aiCardRep.textContent = `⚡ Sẵn sàng quét ${total} câu SRT hiện tại · 0 điểm ElevenLabs`;
      }
    }
    if (!badge) return;

    if (!total) {
      badge.className = 'elstt-safety-gate-badge is-idle';
      badge.textContent = '🛡️ Chưa có câu SRT';
      badge.title = '';
      return;
    }

    let safeCount = 0;
    let widthIssues = 0;
    let yPosIssues = 0;
    let xPosIssues = 0;
    let multiLineIssues = 0;
    let effectiveLimit = cfg.style.safe_width_protect !== false
      ? computePositionAwareSafeCharsClient(cfg.style, maxLines)
      : computeSafeMaxCharsClient(cfg.style);
    const flaggedNums = [];
    for (let i = 0; i < total; i++) {
      const rep = evaluateCueSafetyClient(STATE.timelineCues[i].text, cfg.style, maxLines);
      effectiveLimit = rep.effectiveCharLimit;
      if (rep.safe) {
        safeCount += 1;
      } else {
        flaggedNums.push(`#${i + 1}`);
        if (!rep.widthSafe) widthIssues += 1;
        if (rep.yPositionDanger) yPosIssues += 1;
        if (rep.xPositionDanger) xPosIssues += 1;
        if (rep.lineCount > maxLines) multiLineIssues += 1;
      }
    }

    const modeShort = safeSpec.mode === 'tiktok_shop' ? 'TikTok Shop' : 'TikTok CapCut';
    if (safeCount === total) {
      badge.className = 'elstt-safety-gate-badge is-safe';
      badge.textContent = `🛡️ ${safeCount}/${total} câu an toàn ${modeShort} (≤ ${effectiveLimit}kt/dòng · ${maxLines} dòng)`;
      badge.title = 'Tất cả phụ đề nằm gọn trong vùng an toàn TikTok!';
      return;
    }

    const unsafe = total - safeCount;
    const details = [];
    if (widthIssues > 0) details.push(`${widthIssues} câu vượt rộng`);
    if (multiLineIssues > 0) details.push(`${multiLineIssues} câu >${maxLines} dòng`);
    if (yPosIssues > 0) details.push(`vị trí Y (${Math.round(cfg.style.y_percent)}%) chạm vùng đỏ`);
    if (xPosIssues > 0) details.push(`vị trí X (${cfg.style.x_percent > 0 ? '+' : ''}${Math.round(cfg.style.x_percent)}%) chạm vùng đỏ`);
    badge.className = `elstt-safety-gate-badge ${widthIssues > 0 || multiLineIssues > 0 ? 'is-danger' : 'is-warn'}`;
    badge.textContent = `⚠️ ${safeCount}/${total} câu an toàn ${modeShort} · ${unsafe} câu cảnh báo (${details.join(' · ')})`;
    badge.title = `Các câu cần chú ý: ${flaggedNums.slice(0, 18).join(', ')}${flaggedNums.length > 18 ? '…' : ''}`;
  }

  function updateMonitorDisplay({ forceStyle = false } = {}) {
    const badge = $('elsttMonitorCueBadge');
    const safetyPill = $('elsttMonitorSafetyPill');
    const stateEl = $('elsttMonitorAudioState');
    const txtEl = $('elsttMonitorText');
    const audio = $('elsttAudioEl');
    const prevMeta = STATE.previewAudioByDraft[STATE.editorDraftDir];

    if (stateEl) {
      if (prevMeta?.loading) {
        stateEl.textContent = '⏳ Đang tải audio…';
        stateEl.title = '';
      } else if (prevMeta?.error) {
        const shortErr = String(prevMeta.error).length > 36
          ? `${String(prevMeta.error).slice(0, 35)}…`
          : String(prevMeta.error);
        stateEl.textContent = `⚠ ${shortErr}`;
        stateEl.title = String(prevMeta.error);
      } else if (prevMeta?.audio_url) {
        const modeLabel = prevMeta.mode === 'all_audio' ? 'Toàn bộ' : (prevMeta.mode === 'custom_tracks' ? 'Track chọn' : 'Giọng nói');
        stateEl.textContent = `${STATE.isPlaying ? '▶ Đang phát' : '⏸ Sẵn sàng'} · ${modeLabel}`;
        stateEl.title = '';
      } else if (audio?.src) {
        stateEl.textContent = STATE.isPlaying ? '▶ Đang phát' : '⏸ Sẵn sàng';
        stateEl.title = '';
      } else {
        stateEl.textContent = 'Chưa tải audio';
        stateEl.title = '';
      }
    }

    const activeIdx = STATE.playingCueIdx >= 0
      ? STATE.playingCueIdx
      : (STATE.selectedCueIdx >= 0 && !STATE.isPlaying ? STATE.selectedCueIdx : -1);
    const cue = activeIdx >= 0 ? STATE.timelineCues[activeIdx] : null;

    if (badge) {
      badge.textContent = cue
        ? `#${activeIdx + 1}/${STATE.timelineCues.length} · ${formatCompactTs(cue.startMs)} → ${formatCompactTs(cue.endMs)}`
        : (STATE.timelineCues.length ? `Khoảng lặng · ${formatReadoutTime(STATE.currentTimeS)}` : 'Chưa có câu SRT');
    }

    if (safetyPill) {
      if (cue) {
        const cfg = readFormConfig();
        const rep = evaluateCueSafetyClient(cue.text, cfg.style, cfg.stt.max_lines);
        safetyPill.hidden = false;
        if (rep.safe) {
          safetyPill.className = 'elstt-monitor-safety-pill is-safe';
          safetyPill.textContent = '🛡️ An toàn TikTok';
        } else {
          safetyPill.className = `elstt-monitor-safety-pill ${rep.widthSafe ? 'is-warn' : 'is-danger'}`;
          safetyPill.textContent = `⚠ ${rep.reasons.join(' · ')}`;
        }
      } else {
        safetyPill.hidden = true;
      }
    }

    if (txtEl) {
      const spansMap = STATE.cueSpansByDraft[STATE.editorDraftDir] || {};
      const cueSpans = cue ? (spansMap[String(activeIdx + 1)] || []) : [];
      const spansSig = cueSpans.map((sp) => `${sp.start}-${sp.end}:${sp.color}`).join(',');
      const nextSig = cue ? `cue:${activeIdx}:${cue.text}:${spansSig}` : `empty:${STATE.timelineCues.length}`;
      if (forceStyle || STATE.lastMonitorSig !== nextSig) {
        STATE.lastMonitorSig = nextSig;
        if (cue) {
          txtEl.classList.remove('is-empty');
          if (cueSpans.length) {
            txtEl.innerHTML = renderColoredCaptionHtml(cue.text, cueSpans);
          } else {
            txtEl.textContent = cue.text;
          }
          updateTimelineMonitorStyle();
        } else {
          txtEl.classList.add('is-empty');
          txtEl.textContent = STATE.timelineCues.length
            ? '— (Khoảng lặng giữa các câu) —'
            : 'Chọn Draft để nghe & đối chiếu';
        }
      }
    }
  }

  function updatePlayheadUi({ scrollIntoView = false } = {}) {
    const ph = $('elsttPlayhead');
    const readout = $('elsttTimeReadout');
    const durS = getTimelineDurationS();
    const pxPerSec = getPxPerSec();
    const leftPx = Math.max(0, Math.min(getTimelineWidthPx(), STATE.currentTimeS * pxPerSec));

    if (ph) ph.style.left = `${leftPx}px`;
    if (readout) {
      const showTotal = STATE.audioDurationS > 0 ? STATE.audioDurationS : durS;
      readout.textContent = `${formatReadoutTime(STATE.currentTimeS)} / ${formatReadoutTime(showTotal)}`;
    }

    const newPlayingIdx = findActiveCueIndexAt(STATE.currentTimeS);
    const changedPlaying = newPlayingIdx !== STATE.playingCueIdx;
    STATE.playingCueIdx = newPlayingIdx;

    if (changedPlaying) {
      const prevBlocks = document.querySelectorAll('#elsttTimelineCueBlocks .elstt-tl-cue-block.is-playing');
      prevBlocks.forEach((b) => b.classList.remove('is-playing'));
      const prevRows = document.querySelectorAll('#elsttCueList .elstt-cue-row.is-playing');
      prevRows.forEach((r) => r.classList.remove('is-playing'));

      if (newPlayingIdx >= 0) {
        const blk = document.querySelector(`#elsttTimelineCueBlocks .elstt-tl-cue-block[data-cue-idx="${newPlayingIdx}"]`);
        if (blk) blk.classList.add('is-playing');
        const row = document.querySelector(`#elsttCueList .elstt-cue-row[data-cue-idx="${newPlayingIdx}"]`);
        if (row) {
          row.classList.add('is-playing');
          if (STATE.isPlaying && $('elsttAutoFollowChk')?.checked && !row.contains(document.activeElement)) {
            row.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
          }
        }
      }
    }

    if ((scrollIntoView || (STATE.isPlaying && $('elsttAutoFollowChk')?.checked)) && $('elsttTimelineViewport')) {
      const vp = $('elsttTimelineViewport');
      const margin = Math.min(120, vp.clientWidth * 0.25);
      if (leftPx < vp.scrollLeft + 24 || leftPx > vp.scrollLeft + vp.clientWidth - margin) {
        vp.scrollLeft = Math.max(0, leftPx - vp.clientWidth * 0.3);
      }
    }

    updateMonitorDisplay();
    renderWaveformCanvas();
  }

  function startPlaybackLoop() {
    if (STATE.rafId) cancelAnimationFrame(STATE.rafId);
    const tick = () => {
      const audio = $('elsttAudioEl');
      if (!audio || audio.paused) {
        STATE.isPlaying = false;
        updatePlayButtonUi();
        updatePlayheadUi();
        return;
      }
      STATE.currentTimeS = audio.currentTime || 0;
      if (Number.isFinite(audio.duration) && audio.duration > 0) {
        STATE.audioDurationS = audio.duration;
      }
      updatePlayheadUi();
      STATE.rafId = requestAnimationFrame(tick);
    };
    STATE.rafId = requestAnimationFrame(tick);
  }

  function updatePlayButtonUi() {
    const btn = $('elsttPlayPauseBtn');
    if (btn) {
      btn.textContent = STATE.isPlaying ? '⏸️' : '▶️';
      btn.classList.toggle('is-playing', !!STATE.isPlaying);
    }
    const mon = $('elsttTimelineMonitor');
    if (mon) mon.classList.toggle('is-playing', !!STATE.isPlaying);
  }

  function seekToSeconds(sec, { andPlay = false, scroll = true } = {}) {
    const durS = getTimelineDurationS();
    const clamped = Math.max(0, Math.min(durS, Number(sec) || 0));
    STATE.currentTimeS = clamped;
    const audio = $('elsttAudioEl');
    if (audio && audio.src && audio.readyState >= 1) {
      STATE.pendingSeekS = null;
      try {
        audio.currentTime = Math.min(clamped, Number.isFinite(audio.duration) ? audio.duration : clamped);
      } catch (_err) {
        STATE.pendingSeekS = clamped;
      }
    } else {
      STATE.pendingSeekS = clamped;
    }
    updatePlayheadUi({ scrollIntoView: scroll });
    if (andPlay) {
      window.SunnyElevenLabsStt.playAudio();
    }
  }

  function highlightSelectedCueBlock(idx) {
    document.querySelectorAll('#elsttTimelineCueBlocks .elstt-tl-cue-block.is-selected').forEach((b) => b.classList.remove('is-selected'));
    if (idx >= 0) {
      const blk = document.querySelector(`#elsttTimelineCueBlocks .elstt-tl-cue-block[data-cue-idx="${idx}"]`);
      if (blk) blk.classList.add('is-selected');
    }
  }

  function bindPreviewDragOnce() {
    const pvStage = $('elsttCapcutStage');
    const pvText = $('elsttStylePreviewText');
    if (!pvStage || !pvText || pvStage.dataset.dragBound) return;
    pvStage.dataset.dragBound = '1';

    let dragRaf = 0;
    let pendingClientY = null;

    const applyYFromClientY = (clientY) => {
      const rect = pvStage.getBoundingClientRect();
      if (!rect.height) return;
      const topPct = Math.max(2, Math.min(98, ((clientY - rect.top) / rect.height) * 100));
      // Sub-pixel 0.1% vertical resolution for 60fps butter-smooth dragging
      const newY = Math.max(-48, Math.min(48, Number((50 - topPct).toFixed(1))));
      STATE.styleYPercent = newY;
      window.SunnyElevenLabsStt?.onStyleChange();
    };

    pvStage.addEventListener('pointerdown', (ev) => {
      if (ev.button !== 0) return;
      ev.preventDefault();
      try {
        pvStage.setPointerCapture(ev.pointerId);
      } catch (_err) {
        // Synthetic pointer events in headless tests may omit pointerId capture
      }
      STATE.previewDrag = { active: true, pointerId: ev.pointerId };
      pvStage.classList.add('is-dragging');
      pvText.classList.add('is-dragging');
      applyYFromClientY(ev.clientY);
    });
    window.addEventListener('pointermove', (ev) => {
      if (!STATE.previewDrag?.active) return;
      pendingClientY = ev.clientY;
      if (!dragRaf) {
        dragRaf = requestAnimationFrame(() => {
          dragRaf = 0;
          if (pendingClientY !== null && STATE.previewDrag?.active) {
            applyYFromClientY(pendingClientY);
          }
        });
      }
    });
    const endPvDrag = (ev) => {
      if (!STATE.previewDrag?.active) return;
      if (dragRaf) {
        cancelAnimationFrame(dragRaf);
        dragRaf = 0;
      }
      if (pendingClientY !== null) {
        applyYFromClientY(pendingClientY);
        pendingClientY = null;
      }
      try {
        if (ev?.pointerId !== undefined && pvStage.hasPointerCapture?.(ev.pointerId)) {
          pvStage.releasePointerCapture(ev.pointerId);
        }
      } catch (_err) {}
      STATE.previewDrag = null;
      pvStage.classList.remove('is-dragging');
      pvText.classList.remove('is-dragging');
    };
    window.addEventListener('pointerup', endPvDrag);
    window.addEventListener('pointercancel', endPvDrag);
  }

  function bindTimelineInteractionsOnce() {
    bindPreviewDragOnce();
    const folderInp = $('elsttFolderPathInput');
    if (folderInp && !folderInp.dataset.enterBound) {
      folderInp.dataset.enterBound = '1';
      folderInp.addEventListener('keydown', (ev) => {
        if (ev.key === 'Enter') {
          ev.preventDefault();
          window.SunnyElevenLabsStt.scanDraftFolder();
        }
      });
    }
    const stage = $('elsttTimelineStage');
    const vp = $('elsttTimelineViewport');
    const cueList = $('elsttCueList');
    const audio = $('elsttAudioEl');

    if (vp && !vp.dataset.roBound && typeof ResizeObserver === 'function') {
      vp.dataset.roBound = '1';
      let lastW = 0;
      let resizeRaf = 0;
      const ro = new ResizeObserver(() => {
        const w = Math.round(vp.clientWidth || 0);
        if (!w || w === lastW) return;
        lastW = w;
        if (resizeRaf) cancelAnimationFrame(resizeRaf);
        resizeRaf = requestAnimationFrame(() => {
          resizeRaf = 0;
          renderTimelineCueBlocks();
        });
      });
      ro.observe(vp);
    }

    if (!document.body.dataset.elsttThemeObs && typeof MutationObserver === 'function') {
      document.body.dataset.elsttThemeObs = '1';
      let themeRaf = 0;
      const mo = new MutationObserver(() => {
        const pane = $('modePane_srt');
        if (!pane || pane.hidden) return;
        if (themeRaf) cancelAnimationFrame(themeRaf);
        themeRaf = requestAnimationFrame(() => {
          themeRaf = 0;
          renderWaveformCanvas();
        });
      });
      mo.observe(document.body, { attributes: true, attributeFilter: ['data-theme', 'data-element'] });
      mo.observe(document.documentElement, { attributes: true, attributeFilter: ['data-aura-element'] });
    }

    if (audio && !audio.dataset.bound) {
      audio.dataset.bound = '1';
      audio.addEventListener('loadedmetadata', () => {
        const rate = Math.max(0.5, Math.min(2.0, Number.parseFloat($('elsttSpeedSel')?.value || '1') || 1));
        audio.defaultPlaybackRate = rate;
        audio.playbackRate = rate;
        if (Number.isFinite(audio.duration) && audio.duration > 0) {
          STATE.audioDurationS = audio.duration;
        }
        if (STATE.pendingSeekS !== null) {
          const target = Math.max(0, Math.min(STATE.pendingSeekS, Number.isFinite(audio.duration) ? audio.duration : STATE.pendingSeekS));
          STATE.pendingSeekS = null;
          STATE.currentTimeS = target;
          try {
            audio.currentTime = target;
          } catch (_err) {
            // ignore seek failure on unseekable stream
          }
        }
        renderTimelineCueBlocks();
      });
      audio.addEventListener('play', () => {
        STATE.isPlaying = true;
        updatePlayButtonUi();
        startPlaybackLoop();
      });
      audio.addEventListener('pause', () => {
        STATE.isPlaying = false;
        if (STATE.rafId) cancelAnimationFrame(STATE.rafId);
        STATE.rafId = 0;
        updatePlayButtonUi();
        updatePlayheadUi();
      });
      audio.addEventListener('ended', () => {
        STATE.isPlaying = false;
        if (STATE.rafId) cancelAnimationFrame(STATE.rafId);
        STATE.rafId = 0;
        updatePlayButtonUi();
        updatePlayheadUi();
      });
      audio.addEventListener('error', () => {
        STATE.isPlaying = false;
        updatePlayButtonUi();
        updateMonitorDisplay();
      });
    }

    if (stage && !stage.dataset.bound) {
      stage.dataset.bound = '1';

      const clientXToSec = (clientX) => {
        const rect = stage.getBoundingClientRect();
        const relX = Math.max(0, Math.min(rect.width, clientX - rect.left));
        return relX / getPxPerSec();
      };

      stage.addEventListener('pointerdown', (ev) => {
        const handle = ev.target.closest('.elstt-tl-handle');
        if (handle) {
          ev.preventDefault();
          const idx = Number.parseInt(handle.dataset.cueIdx || '-1', 10);
          const cue = STATE.timelineCues[idx];
          if (!cue) return;
          STATE.selectedCueIdx = idx;
          highlightSelectedCueBlock(idx);
          highlightSelectedCueRow(idx, false);
          STATE.draggingCue = {
            idx,
            edge: handle.dataset.edge || 'r',
            startX: ev.clientX,
            origStartMs: cue.startMs,
            origEndMs: cue.endMs
          };
          return;
        }

        const block = ev.target.closest('.elstt-tl-cue-block');
        if (block) {
          const idx = Number.parseInt(block.dataset.cueIdx || '-1', 10);
          const cue = STATE.timelineCues[idx];
          if (cue) {
            STATE.selectedCueIdx = idx;
            // Toggle selection in-place without rebuilding innerHTML so dblclick still fires cleanly!
            highlightSelectedCueBlock(idx);
            highlightSelectedCueRow(idx, true);
            seekToSeconds(cue.startMs / 1000, { scroll: false });
          }
          return;
        }

        if (ev.target.closest('#elsttTimelineRuler, #elsttWaveLane, #elsttSrtTrackLane')) {
          STATE.scrubbing = true;
          seekToSeconds(clientXToSec(ev.clientX), { scroll: false });
        }
      });

      stage.addEventListener('dblclick', (ev) => {
        const block = ev.target.closest('.elstt-tl-cue-block');
        if (!block) return;
        const idx = Number.parseInt(block.dataset.cueIdx || '-1', 10);
        const cue = STATE.timelineCues[idx];
        if (cue) {
          STATE.selectedCueIdx = idx;
          highlightSelectedCueBlock(idx);
          highlightSelectedCueRow(idx, false);
          seekToSeconds(cue.startMs / 1000, { andPlay: true, scroll: false });
        }
      });

      window.addEventListener('pointermove', (ev) => {
        if (STATE.scrubbing) {
          seekToSeconds(clientXToSec(ev.clientX), { scroll: false });
          return;
        }
        if (STATE.draggingCue) {
          const d = STATE.draggingCue;
          const cue = STATE.timelineCues[d.idx];
          if (!cue) return;
          const pxPerSec = getPxPerSec();
          const deltaMs = Math.round(((ev.clientX - d.startX) / pxPerSec) * 1000);
          if (d.edge === 'l') {
            const prev = d.idx > 0 ? STATE.timelineCues[d.idx - 1] : null;
            const minStart = prev ? Math.max(0, prev.endMs) : 0;
            const maxStart = Math.max(minStart, d.origEndMs - 100);
            cue.startMs = Math.max(minStart, Math.min(maxStart, d.origStartMs + deltaMs));
          } else {
            const next = d.idx < STATE.timelineCues.length - 1 ? STATE.timelineCues[d.idx + 1] : null;
            const maxEnd = next ? Math.max(d.origStartMs + 100, next.startMs) : Number.POSITIVE_INFINITY;
            cue.endMs = Math.min(maxEnd, Math.max(d.origStartMs + 100, d.origEndMs + deltaMs));
          }
          // Update dragged block geometry in-place smoothly and show live timestamps in monitor HUD
          const blk = document.querySelector(`#elsttTimelineCueBlocks .elstt-tl-cue-block[data-cue-idx="${d.idx}"]`);
          if (blk) {
            const leftPx = Math.max(0, Math.round((cue.startMs / 1000) * pxPerSec));
            const wPx = Math.max(22, Math.round(((cue.endMs - cue.startMs) / 1000) * pxPerSec));
            blk.style.left = `${leftPx}px`;
            blk.style.width = `${wPx}px`;
          }
          const badge = $('elsttMonitorCueBadge');
          if (badge) {
            badge.textContent = `#${d.idx + 1}/${STATE.timelineCues.length} · ${formatCompactTs(cue.startMs)} → ${formatCompactTs(cue.endMs)}`;
          }
        }
      });

      const finishPointerDrag = () => {
        if (STATE.scrubbing) {
          STATE.scrubbing = false;
        }
        if (STATE.draggingCue) {
          const dragged = STATE.timelineCues[STATE.draggingCue.idx] || null;
          STATE.draggingCue = null;
          if (STATE.editorDraftDir) STATE.srtEditedByDraft[STATE.editorDraftDir] = true;
          normalizeTimelineCuesInPlace(dragged);
          syncCuesToTextareaAndDraftCache();
          renderCueList();
          renderTimelineCueBlocks();
          updateMonitorDisplay();
        }
      };
      window.addEventListener('pointerup', finishPointerDrag);
      window.addEventListener('pointercancel', finishPointerDrag);
    }

    if (cueList && !cueList.dataset.bound) {
      cueList.dataset.bound = '1';

      cueList.addEventListener('click', (ev) => {
        const playBtn = ev.target.closest('button[data-cue-play]');
        if (playBtn) {
          const idx = Number.parseInt(playBtn.dataset.cuePlay || '-1', 10);
          window.SunnyElevenLabsStt.playCue(idx);
          return;
        }
        const insBtn = ev.target.closest('button[data-cue-insert]');
        if (insBtn) {
          const idx = Number.parseInt(insBtn.dataset.cueInsert || '-1', 10);
          window.SunnyElevenLabsStt.insertCueAfter(idx);
          return;
        }
        const delBtn = ev.target.closest('button[data-cue-del]');
        if (delBtn) {
          const idx = Number.parseInt(delBtn.dataset.cueDel || '-1', 10);
          window.SunnyElevenLabsStt.deleteCue(idx);
          return;
        }
        const row = ev.target.closest('.elstt-cue-row');
        if (row && !ev.target.closest('input, textarea, button')) {
          const idx = Number.parseInt(row.dataset.cueIdx || '-1', 10);
          const cue = STATE.timelineCues[idx];
          if (cue) {
            STATE.selectedCueIdx = idx;
            highlightSelectedCueRow(idx, false);
            highlightSelectedCueBlock(idx);
            seekToSeconds(cue.startMs / 1000, { scroll: true });
          }
        }
      });

      cueList.addEventListener('input', (ev) => {
        const ta = ev.target.closest('textarea[data-cue-text]');
        if (!ta) return;
        const idx = Number.parseInt(ta.dataset.cueText || '-1', 10);
        const cue = STATE.timelineCues[idx];
        if (!cue) return;
        cue.text = ta.value;
        STATE.selectedCueIdx = idx;
        if (STATE.editorDraftDir) STATE.srtEditedByDraft[STATE.editorDraftDir] = true;
        syncCuesToTextareaAndDraftCache();

        // Update block text, warn icon, tooltip, row & cue stat in-place without rebuilding DOM (preserves cursor!)
        const cfg = readFormConfig();
        const safety = evaluateCueSafetyClient(cue.text, cfg.style, cfg.stt.max_lines);
        const blocksLane = $('elsttTimelineCueBlocks');
        const blk = blocksLane?.querySelector(`.elstt-tl-cue-block[data-cue-idx="${idx}"]`);
        const blkTxt = blk?.querySelector('.elstt-tl-cue-txt');
        if (blkTxt) blkTxt.textContent = cue.text.replace(/\s+/g, ' ').trim();
        applyCueSafetyToDom(idx, cue, safety, !!cfg.style.tiktok_safe_zone, blocksLane, cueList);
        updateMonitorDisplay();
        updateSafetyGateUi();
      });

      cueList.addEventListener('change', (ev) => {
        const inp = ev.target.closest('input[data-cue-time]');
        if (!inp || !inp.isConnected || inp.dataset.handledChange === '1') return;
        const idx = Number.parseInt(inp.dataset.cueIdx || '-1', 10);
        const kind = inp.dataset.cueTime;
        const cue = STATE.timelineCues[idx];
        if (!cue) return;
        const parsed = parseTimestampMs(inp.value);
        if (parsed === null) {
          inp.value = formatCompactTs(kind === 'start' ? cue.startMs : cue.endMs);
          return;
        }
        inp.dataset.handledChange = '1';
        if (kind === 'start') {
          cue.startMs = Math.max(0, parsed);
          if (cue.endMs <= cue.startMs + 100) cue.endMs = cue.startMs + 500;
        } else {
          cue.endMs = Math.max(cue.startMs + 100, parsed);
        }
        normalizeTimelineCuesInPlace(cue);
        if (STATE.editorDraftDir) STATE.srtEditedByDraft[STATE.editorDraftDir] = true;
        syncCuesToTextareaAndDraftCache();
        renderTimelineCueBlocks();
        renderCueList();
        updateMonitorDisplay();
      });
    }

    if (!window.__elsttKeyBound) {
      window.__elsttKeyBound = true;
      window.addEventListener('keydown', (ev) => {
        if (!STATE.open || ev.code !== 'Space') return;
        const pane = $('modePane_srt');
        if (!pane || pane.hidden) return;
        const tag = (document.activeElement?.tagName || '').toLowerCase();
        if (tag === 'input' || tag === 'textarea' || tag === 'select' || document.activeElement?.isContentEditable) return;
        if (!STATE.editorDraftDir) return;
        ev.preventDefault();
        window.SunnyElevenLabsStt.togglePlay();
      });
    }
  }

  function highlightSelectedCueRow(idx, scrollIntoView = false) {
    document.querySelectorAll('#elsttCueList .elstt-cue-row.is-selected').forEach((r) => r.classList.remove('is-selected'));
    if (idx >= 0) {
      const row = document.querySelector(`#elsttCueList .elstt-cue-row[data-cue-idx="${idx}"]`);
      if (row) {
        row.classList.add('is-selected');
        if (scrollIntoView) row.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      }
    }
  }

  function bindAudioElementFromPreview(meta) {
    const audio = $('elsttAudioEl');
    if (!audio) return;
    const switchedDraft = STATE.boundAudioDraftDir !== STATE.editorDraftDir;
    STATE.boundAudioDraftDir = STATE.editorDraftDir;
    if (!meta || !meta.audio_url) {
      if (audio.src) {
        audio.pause();
        audio.removeAttribute('src');
        audio.load();
      }
      STATE.audioDurationS = 0;
      STATE.isPlaying = false;
      if (switchedDraft) {
        STATE.currentTimeS = 0;
        STATE.pendingSeekS = null;
        STATE.playingCueIdx = -1;
      }
      updatePlayButtonUi();
      renderTimelineCueBlocks();
      updateMonitorDisplay();
      return;
    }
    const wantUrl = new URL(meta.audio_url, window.location.origin).href;
    const rate = Math.max(0.5, Math.min(2.0, Number.parseFloat($('elsttSpeedSel')?.value || '1') || 1));
    if (audio.src !== wantUrl) {
      audio.pause();
      STATE.isPlaying = false;
      if (switchedDraft) {
        STATE.currentTimeS = 0;
        STATE.pendingSeekS = null;
        STATE.playingCueIdx = -1;
      }
      audio.defaultPlaybackRate = rate;
      audio.src = meta.audio_url;
      audio.load();
      audio.playbackRate = rate;
    }
    if (Number(meta.duration_s) > 0) {
      STATE.audioDurationS = Number(meta.duration_s);
    }
    updatePlayButtonUi();
    renderTimelineCueBlocks();
    updateMonitorDisplay();
  }

  function renderSrtEditor() {
    const sel = $('elsttResultDraftSel');
    const pills = $('elsttResultPills');
    const paths = $('elsttResultPaths');
    const ta = $('elsttSrtEditor');
    const applyBtn = $('elsttApplySrtBtn');
    const restoreBtn = $('elsttRestoreRawBtn');
    const loadAudioBtn = $('elsttLoadAudioBtn');

    // Combine completed results + scanned/inspected drafts so any draft can be listened to & compared
    const entryMap = new Map();
    for (const [k, r] of Object.entries(STATE.resultsByDraft)) {
      entryMap.set(k, { draft_dir: k, label: `${r.draft_name} (${r.cue_count} câu · SRT mới)` });
    }
    for (const d of STATE.drafts) {
      if (!entryMap.has(d.draft_dir) && !d.error) {
        entryMap.set(d.draft_dir, { draft_dir: d.draft_dir, label: `${d.draft_name} (${Number(d.duration_s || 0).toFixed(1)}s)` });
      }
    }
    if (STATE.inspectedDraftDir && !entryMap.has(STATE.inspectedDraftDir)) {
      const name = STATE.inspectedDraft?.draft_name || STATE.inspectedDraftDir.split(/[\\/]/).pop();
      entryMap.set(STATE.inspectedDraftDir, { draft_dir: STATE.inspectedDraftDir, label: name || STATE.inspectedDraftDir });
    }

    if (sel) {
      if (!entryMap.size) {
        sel.innerHTML = '<option value="">(Chọn Draft để nghe &amp; xem SRT)</option>';
      } else {
        sel.innerHTML = Array.from(entryMap.values()).map((e) => (
          `<option value="${esc(e.draft_dir)}" ${e.draft_dir === STATE.editorDraftDir ? 'selected' : ''}>${esc(e.label)}</option>`
        )).join('');
      }
    }

    const activeRes = STATE.resultsByDraft[STATE.editorDraftDir] || null;
    if (applyBtn) applyBtn.disabled = STATE.busy || !STATE.editorDraftDir || !STATE.timelineCues.length;
    if (restoreBtn) restoreBtn.disabled = !activeRes || !activeRes.raw_srt;
    if (loadAudioBtn) loadAudioBtn.disabled = !STATE.editorDraftDir;

    const hasDraftSrt = Boolean(STATE.editorDraftDir) && Object.prototype.hasOwnProperty.call(STATE.draftSrtDrafts, STATE.editorDraftDir);
    const draftSrtText = hasDraftSrt
      ? STATE.draftSrtDrafts[STATE.editorDraftDir]
      : (activeRes ? (activeRes.srt_text ?? '') : '');
    const resultKey = activeRes
      ? `${STATE.editorDraftDir}::res::${activeRes.inserted_track_id || ''}::${activeRes.cue_count || 0}`
      : `${STATE.editorDraftDir}::draft`;

    if (ta && STATE.loadedEditorKey !== resultKey) {
      ta.value = draftSrtText;
      STATE.loadedEditorKey = resultKey;
      STATE.timelineCues = parseSrtToCues(draftSrtText);
      STATE.selectedCueIdx = STATE.timelineCues.length ? 0 : -1;
      STATE.playingCueIdx = -1;
      STATE.lastMonitorSig = '';
      renderCueList();
      renderTimelineCueBlocks();
    }

    if (applyBtn) applyBtn.disabled = STATE.busy || !STATE.editorDraftDir || !STATE.timelineCues.length;

    if (pills) {
      if (activeRes) {
        pills.innerHTML = `
          <span class="badge-3d ${activeRes.cache_hit ? 'badge-stock' : 'badge-need'}" style="font-size:11px; padding:2px 8px;">
            ${activeRes.cache_hit ? '⚡ Cache HIT (0 credit)' : '☁️ ElevenLabs API mới'}
          </span>
          <span class="badge-3d" style="font-size:11px; padding:2px 8px;">🛡️ Giữ nguyên ${activeRes.existing_text_tracks_preserved ?? 0} track cũ</span>
          <span class="badge-3d" style="font-size:11px; padding:2px 8px;">✨ ${esc(activeRes.inserted_track_name || '')}</span>`;
      } else if (STATE.editorDraftDir) {
        const srcNote = STATE.previewAudioByDraft[STATE.editorDraftDir]?.existing_srt_source || '';
        pills.innerHTML = srcNote
          ? `<span class="badge-3d" style="font-size:11px; padding:2px 8px;">📂 Đang xem phụ đề sẵn có (${esc(srcNote)})</span>`
          : '';
      } else {
        pills.innerHTML = '';
      }
    }

    if (paths) {
      if (activeRes && (activeRes.srt_path || activeRes.backup_path)) {
        paths.hidden = false;
        paths.innerHTML = `
          <div><b>📄 File .srt:</b> <span class="mono">${esc(activeRes.srt_path || '')}</span></div>
          <div><b>🛡️ Backup:</b> <span class="mono">${esc(activeRes.backup_path || '')}</span></div>`;
      } else {
        paths.hidden = true;
      }
    }

    const prevMeta = STATE.previewAudioByDraft[STATE.editorDraftDir];
    bindAudioElementFromPreview(prevMeta || null);
    updateCueCounter();
    updateMonitorDisplay();
    updateSafetyGateUi();
  }

  function updateCueCounter() {
    const el = $('elsttCueCounter');
    const ta = $('elsttSrtEditor');
    const applyBtn = $('elsttApplySrtBtn');
    const cnt = STATE.timelineCues.length || (ta ? countSrtCues(ta.value) : 0);
    if (el) el.textContent = cnt > 0 ? `${cnt} câu` : '0 câu';
    if (applyBtn) applyBtn.disabled = STATE.busy || !STATE.editorDraftDir || cnt === 0;
  }

  function fmtShortMmSs(sec) {
    const s = Math.max(0, Math.round(Number(sec) || 0));
    const m = Math.floor(s / 60);
    const r = s % 60;
    return `${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
  }

  async function pollJob(jobId) {
    if (STATE.pollTimer) {
      clearTimeout(STATE.pollTimer);
      STATE.pollTimer = null;
    }
    if (window.SunnyUiInspector?.getState?.().previewMode) return;
    try {
      const res = await apiJson(`/api/editor/elevenlabs/job?job_id=${encodeURIComponent(jobId)}`);
      if (window.SunnyUiInspector?.getState?.().previewMode) return;
      const job = res.job;
      STATE.activeJob = job;
      for (const it of (job.items || [])) {
        if (it.status === 'done' && it.result) {
          STATE.resultsByDraft[it.draft_dir] = it.result;
          STATE.draftSrtDrafts[it.draft_dir] = it.result.srt_text || '';
          STATE.srtEditedByDraft[it.draft_dir] = false;
          STATE.cueSpansByDraft[it.draft_dir] = (it.result.cue_spans && typeof it.result.cue_spans === 'object') ? it.result.cue_spans : {};
          if (it.result.ai_review_report) {
            STATE.aiReportByDraft[it.draft_dir] = it.result.ai_review_report;
          }
          if (it.result.has_cached_words || it.result.cache_key) {
            STATE.cachedWordsMetaByDraft[it.draft_dir] = {
              hasWords: !!it.result.has_cached_words,
              cacheKey: it.result.cache_key || ''
            };
          }
          if (it.result.preview_audio) {
            STATE.previewAudioByDraft[it.draft_dir] = it.result.preview_audio;
          }
          if (!STATE.editorDraftDir || STATE.editorDraftDir === it.draft_dir) {
            STATE.editorDraftDir = it.draft_dir;
            STATE.loadedEditorKey = '';
          }
        }
      }
      renderJobProgress();
      renderDraftList();
      renderSrtEditor();

      if (job.status === 'running') {
        if (!window.SunnyUiInspector?.getState?.().previewMode) {
          STATE.pollTimer = setTimeout(() => pollJob(jobId), 800);
        }
      } else {
        STATE.busy = false;
        STATE.runningJobId = '';
        renderDraftList();
        renderSrtEditor();
        if (STATE.editorDraftDir && !STATE.previewAudioByDraft[STATE.editorDraftDir]?.audio_url) {
          window.SunnyElevenLabsStt.loadDraftPreviewAudio(false);
        }
        const usedLiveApi = (job.items || []).some((it) => it.status === 'done' && it.result && !it.result.cache_hit);
        if (usedLiveApi && STATE.key?.configured_anywhere) {
          window.SunnyElevenLabsStt.refreshQuotaSilent({ force: true });
        }
        toast(job.current_message || 'Đã hoàn tất chạy ElevenLabs STT!');
      }
    } catch (err) {
      STATE.busy = false;
      renderDraftList();
      toast(`⚠ ${err.message}`);
    }
  }

  window.SunnyElevenLabsStt = {
    open() {
      window.SunnyModes?.switchMode?.('srt');
    },
    close() {
      STATE.open = false;
      window.SunnyModes?.switchMode?.('create');
    },
    toggle() {
      const pane = $('modePane_srt');
      const isOn = pane ? !pane.hidden : STATE.open;
      window.SunnyModes?.switchMode?.(isOn ? 'create' : 'srt');
    },
    onTabShown() {
      onTabShown();
    },
    async bootstrap() {
      if (window.SunnyUiInspector?.getState?.().previewMode) return;
      if (STATE.bootstrapped) return;
      if (STATE.bootstrapPromise) return STATE.bootstrapPromise;
      bindTimelineInteractionsOnce();
      STATE.bootstrapPromise = (async () => {
        try {
          const res = await apiJson('/api/editor/elevenlabs/bootstrap');
          if (window.SunnyUiInspector?.getState?.().previewMode) return;
          STATE.bootstrapped = true;
          STATE.key = res.key || STATE.key;
          STATE.openaiKey = res.openai_key || STATE.openaiKey;
          STATE.gptModels = Array.isArray(res.gpt_models) ? res.gpt_models : [];
          STATE.profiles = Array.isArray(res.profiles) ? res.profiles : [];
          STATE.workspacePrefs = (res.workspace_prefs && typeof res.workspace_prefs === 'object') ? res.workspace_prefs : {};
          const savedPid = STATE.workspacePrefs.active_profile_id;
          STATE.activeProfileId = (savedPid && STATE.profiles.some((p) => p.profile_id === savedPid))
            ? savedPid
            : (res.active_profile_id || STATE.profiles[0]?.profile_id || '');
          STATE.fonts = Array.isArray(res.fonts) ? res.fonts : [];
          STATE.defaultDraftsDir = res.default_capcut_drafts_dir || '';
          const pathInp = $('elsttFolderPathInput');
          if (pathInp) {
            if (STATE.workspacePrefs.folder_path && !pathInp.value) {
              pathInp.value = STATE.workspacePrefs.folder_path;
            }
            if (!pathInp.value && STATE.defaultDraftsDir) {
              pathInp.placeholder = `VD: ${STATE.defaultDraftsDir}`;
            }
          }

          renderKeyAndQuota();
          renderOpenAiKeyUi();
          renderGptModelSelect();
          renderProfileDropdown();

          // Hydrate active profile + auto-persisted working_config from backend disk (fallback localStorage)
          let localBackup = null;
          try {
            const rawLoc = localStorage.getItem('sunny.elstt.working_prefs.v1');
            if (rawLoc) localBackup = JSON.parse(rawLoc);
          } catch (_e) {}
          const mergedPrefs = {
            ...(localBackup && typeof localBackup === 'object' ? localBackup : {}),
            ...(STATE.workspacePrefs || {})
          };
          const activeProf = STATE.profiles.find((p) => p.profile_id === STATE.activeProfileId);
          STATE.suppressAutoSave = true;
          try {
            if (activeProf || mergedPrefs.working_config) {
              applyProfileToForm(activeProf, mergedPrefs.working_config || null);
            }
            if ($('elsttBypassCacheChk') && typeof mergedPrefs.bypass_cache === 'boolean') {
              $('elsttBypassCacheChk').checked = mergedPrefs.bypass_cache;
            }
            if ($('elsttAlwaysNewTrackChk') && typeof mergedPrefs.always_new_track === 'boolean') {
              $('elsttAlwaysNewTrackChk').checked = mergedPrefs.always_new_track;
            }
            if ($('elsttAutoFollowChk') && typeof mergedPrefs.auto_follow === 'boolean') {
              $('elsttAutoFollowChk').checked = mergedPrefs.auto_follow;
            }
            if ($('elsttAdvancedParamsDetails') && typeof mergedPrefs.adv_open === 'boolean') {
              $('elsttAdvancedParamsDetails').open = mergedPrefs.adv_open;
            }
            if ($('elsttSpeedSel') && mergedPrefs.playback_rate) {
              const rateStr = String(mergedPrefs.playback_rate);
              if (Array.from($('elsttSpeedSel').options).some((o) => o.value === rateStr)) {
                $('elsttSpeedSel').value = rateStr;
              }
            }
            if (mergedPrefs.editor_view === 'raw' || mergedPrefs.editor_view === 'timeline') {
              this.setEditorView(mergedPrefs.editor_view);
            }
          } finally {
            STATE.suppressAutoSave = false;
          }

          const advEl = $('elsttAdvancedParamsDetails');
          if (advEl && !advEl.dataset.persistBound) {
            advEl.dataset.persistBound = '1';
            advEl.addEventListener('toggle', () => scheduleAutoSavePrefs());
          }
          const followEl = $('elsttAutoFollowChk');
          if (followEl && !followEl.dataset.persistBound) {
            followEl.dataset.persistBound = '1';
            followEl.addEventListener('change', () => scheduleAutoSavePrefs());
          }

          renderDraftList();
          renderSrtEditor();
          if (STATE.key?.configured_anywhere && !window.SunnyUiInspector?.getState?.().previewMode) {
            window.SunnyElevenLabsStt.refreshQuotaSilent({ force: false });
          }
          if (
            STATE.openaiKey?.configured_anywhere
            && !STATE.openaiKey.live_verified
            && !STATE.openaiKey.expired
            && !window.SunnyUiInspector?.getState?.().previewMode
          ) {
            window.SunnyElevenLabsStt.refreshGptModelsSilent();
          }
        } catch (err) {
          toast(`⚠ Không tải được ElevenLabs STT: ${err.message}`);
        } finally {
          STATE.bootstrapPromise = null;
        }
      })();
      return STATE.bootstrapPromise;
    },
    async refreshKeyStatus() {
      if (window.SunnyUiInspector?.getState?.().previewMode) return;
      try {
        const res = await apiJson('/api/editor/elevenlabs/bootstrap');
        if (window.SunnyUiInspector?.getState?.().previewMode) return;
        STATE.key = res.key || STATE.key;
        STATE.openaiKey = res.openai_key || STATE.openaiKey;
        if (Array.isArray(res.gpt_models) && res.gpt_models.length) {
          STATE.gptModels = res.gpt_models;
          renderGptModelSelect();
        }
        renderKeyAndQuota();
        renderOpenAiKeyUi();
      } catch (_err) {
        // silent sync
      }
    },
    async saveKey() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        toast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const inp = $('elsttApiKeyInput');
      const val = (inp?.value || '').trim();
      if (!val) {
        toast('Hãy dán khóa API ElevenLabs (sk_...) trước khi bấm Lưu.');
        return;
      }
      try {
        const res = await apiJson('/api/editor/elevenlabs/key/save', {
          method: 'POST',
          body: JSON.stringify({ value: val })
        });
        if (inp) inp.value = '';
        STATE.key = res.key;
        renderKeyAndQuota();
        if (typeof window.reloadSettingsFromServer === 'function') {
          window.reloadSettingsFromServer(true);
        }
        toast(res.message || 'Đã lưu khóa ElevenLabs!');
        await this.checkKeyAndQuota({ expand: false, force: true, silentStartToast: true });
      } catch (err) {
        toast(`⚠ ${err.message}`);
      }
    },
    async deleteKey() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        toast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      if (!window.confirm('Xóa khóa ELEVENLABS_API_KEY khỏi Windows Credential Manager?')) return;
      try {
        const res = await apiJson('/api/editor/elevenlabs/key/delete', {
          method: 'POST',
          body: JSON.stringify({})
        });
        STATE.key = res.key;
        STATE.quota = null;
        STATE.quotaExpanded = false;
        renderKeyAndQuota();
        if (typeof window.reloadSettingsFromServer === 'function') {
          window.reloadSettingsFromServer(true);
        }
        toast(res.message || 'Đã xóa khóa ElevenLabs.');
      } catch (err) {
        toast(`⚠ ${err.message}`);
      }
    },
    async saveOpenAiKey() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        toast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const inp = $('elsttOpenAiKeyInput');
      const val = (inp?.value || '').trim();
      if (!val) {
        toast('Hãy dán khóa OpenAI API (sk-...) trước khi bấm Lưu GPT Key.');
        return;
      }
      try {
        const res = await apiJson('/api/editor/elevenlabs/openai-key/save', {
          method: 'POST',
          body: JSON.stringify({ value: val })
        });
        if (inp) inp.value = '';
        STATE.openaiKey = res.openai_key || STATE.openaiKey;
        if (Array.isArray(res.gpt_models) && res.gpt_models.length) {
          STATE.gptModels = res.gpt_models;
          renderGptModelSelect();
        }
        renderOpenAiKeyUi();
        if (typeof window.reloadSettingsFromServer === 'function') {
          window.reloadSettingsFromServer(true);
        }
        toast(res.message || 'Đã lưu khóa OpenAI API!');
      } catch (err) {
        toast(`⚠ ${err.message}`);
      }
    },
    async deleteOpenAiKey() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        toast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      if (!window.confirm('Xóa khóa OPENAI_API_KEY (dùng chung toàn hệ thống) khỏi Windows Credential Manager?')) return;
      try {
        const res = await apiJson('/api/editor/elevenlabs/openai-key/delete', {
          method: 'POST',
          body: JSON.stringify({})
        });
        STATE.openaiKey = res.openai_key || STATE.openaiKey;
        if (Array.isArray(res.gpt_models) && res.gpt_models.length) {
          STATE.gptModels = res.gpt_models;
          renderGptModelSelect();
        }
        renderOpenAiKeyUi();
        if (typeof window.reloadSettingsFromServer === 'function') {
          window.reloadSettingsFromServer(true);
        }
        toast(res.message || 'Đã xóa khóa OpenAI API.');
      } catch (err) {
        toast(`⚠ ${err.message}`);
      }
    },
    async refreshGptModels() {
      const btn = $('elsttRefreshGptModelsBtn');
      const prevHtml = btn ? btn.innerHTML : '🔄';
      if (btn) {
        btn.disabled = true;
        btn.innerHTML = '⏳';
      }
      try {
        const unsavedKey = ($('elsttOpenAiKeyInput')?.value || '').trim();
        const res = await apiJson('/api/editor/elevenlabs/openai-models/refresh', {
          method: 'POST',
          body: JSON.stringify(unsavedKey ? { value: unsavedKey } : {})
        });
        STATE.openaiKey = res.openai_key || STATE.openaiKey;
        if (Array.isArray(res.gpt_models) && res.gpt_models.length) {
          STATE.gptModels = res.gpt_models;
          renderGptModelSelect();
        }
        renderOpenAiKeyUi();
        if (res.key_expired) {
          if (typeof this.setAiSubTab === 'function') this.setAiSubTab('key');
          $('elsttOpenAiKeyInput')?.focus();
        }
        toast(res.message || 'Đã cập nhật danh sách model GPT!');
      } catch (err) {
        toast(`⚠ ${err.message}`);
      } finally {
        if (btn) {
          btn.disabled = false;
          btn.innerHTML = prevHtml;
        }
      }
    },
    async refreshGptModelsSilent() {
      if (window.SunnyUiInspector?.getState?.().previewMode) return;
      try {
        const res = await apiJson('/api/editor/elevenlabs/openai-models/refresh', {
          method: 'POST',
          body: JSON.stringify({})
        });
        if (window.SunnyUiInspector?.getState?.().previewMode) return;
        STATE.openaiKey = res.openai_key || STATE.openaiKey;
        if (Array.isArray(res.gpt_models) && res.gpt_models.length) {
          STATE.gptModels = res.gpt_models;
          renderGptModelSelect();
        }
        renderOpenAiKeyUi();
      } catch (_err) {
        // silent sync
      }
    },
    setQuotaExpanded(expanded) {
      STATE.quotaExpanded = !!expanded;
      renderKeyAndQuota();
      if (window.AuraClash?.glass) {
        window.AuraClash.glass.rectsDirty = true;
      }
    },
    async toggleOrCheckQuota() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        this.setQuotaExpanded(!STATE.quotaExpanded);
        return;
      }
      const typedKey = ($('elsttApiKeyInput')?.value || '').trim();
      if (typedKey) {
        return this.checkKeyAndQuota({ expand: true, force: true });
      }
      if (STATE.quota) {
        this.setQuotaExpanded(!STATE.quotaExpanded);
        return;
      }
      return this.checkKeyAndQuota({ expand: true, force: true });
    },
    async refreshQuotaSilent(opts = {}) {
      if (window.SunnyUiInspector?.getState?.().previewMode) return;
      if (STATE.quotaLoading) return;
      const force = !!opts.force;
      STATE.quotaLoading = true;
      renderKeyAndQuota();
      try {
        const qs = force ? '?force=1' : '';
        const res = await apiJson(`/api/editor/elevenlabs/quota${qs}`);
        if (window.SunnyUiInspector?.getState?.().previewMode) return;
        STATE.key = res.key || STATE.key;
        STATE.quota = res.result || null;
      } catch (_err) {
        // silent background check
      } finally {
        STATE.quotaLoading = false;
        if (!window.SunnyUiInspector?.getState?.().previewMode) {
          renderKeyAndQuota();
        }
      }
    },
    async checkKeyAndQuota(opts = {}) {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        toast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const expand = opts.expand !== undefined ? !!opts.expand : false;
      const force = opts.force !== undefined ? !!opts.force : true;
      const typedKey = ($('elsttApiKeyInput')?.value || '').trim();
      STATE.quotaLoading = true;
      renderKeyAndQuota();
      try {
        const res = await apiJson('/api/editor/elevenlabs/key/check', {
          method: 'POST',
          body: JSON.stringify({ value: typedKey, force })
        });
        STATE.key = res.key || STATE.key;
        STATE.quota = res.result;
        if (expand) {
          STATE.quotaExpanded = true;
        }
        renderKeyAndQuota();
        window.dispatchEvent(new CustomEvent('sunny:elstt-quota-burst'));
        if (window.AuraClash?.glass) {
          window.AuraClash.glass.rectsDirty = true;
        }
        const d = res.result?.details || {};
        if (typeof d.character_remaining === 'number' && d.character_limit > 0) {
          toast(`💎 ${Number(d.character_remaining).toLocaleString()} / ${Number(d.character_limit).toLocaleString()} điểm`);
        } else if (typeof d.credits_used_30d === 'number') {
          toast(`⚡ ${Number(d.credits_used_30d).toLocaleString()} điểm (30D · SRT ${Number(d.stt_credits_30d || 0).toLocaleString()})`);
        } else {
          toast(res.result?.credential_accepted ? '🟢 Khóa API hợp lệ' : '⚠ Sai khóa API');
        }
      } catch (err) {
        toast(`⚠ ${err.message}`);
      } finally {
        STATE.quotaLoading = false;
        renderKeyAndQuota();
      }
    },
    async selectProfile(profileId) {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        toast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      try {
        const res = await apiJson('/api/editor/elevenlabs/profiles/select', {
          method: 'POST',
          body: JSON.stringify({ profile_id: profileId })
        });
        STATE.profiles = res.profiles || STATE.profiles;
        STATE.activeProfileId = res.active_profile_id || profileId;
        renderProfileDropdown();
        const cur = STATE.profiles.find((p) => p.profile_id === STATE.activeProfileId);
        if (cur) applyProfileToForm(cur);
        scheduleAutoSavePrefs({ active_profile_id: STATE.activeProfileId }, { immediate: true });
        toast(`✓ Đã chuyển sang Profile "${cur?.name || profileId}"`);
      } catch (err) {
        toast(`⚠ ${err.message}`);
      }
    },
    async saveProfile(asNew = false) {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        toast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const cfg = readFormConfig();
      let name = ($('elsttProfileName')?.value || '').trim();
      const profileId = asNew ? '' : STATE.activeProfileId;
      if (asNew) {
        const prompted = window.prompt('Đặt tên cho Profile cấu hình ElevenLabs mới:', name ? `${name} (Bản sao)` : 'Kênh mới · Scribe v3');
        if (!prompted || !prompted.trim()) return;
        name = prompted.trim();
      } else if (!name) {
        name = 'Profile ElevenLabs';
      }
      const existing = STATE.profiles.find((p) => p.profile_id === profileId);
      try {
        const res = await apiJson('/api/editor/elevenlabs/profiles/save', {
          method: 'POST',
          body: JSON.stringify({
            profile: {
              profile_id: profileId,
              name,
              description: existing?.description || 'Profile tùy chỉnh cho ElevenLabs STT',
              ...cfg
            },
            set_active: true
          })
        });
        STATE.profiles = res.profiles || STATE.profiles;
        STATE.activeProfileId = res.active_profile_id;
        renderProfileDropdown();
        const cur = STATE.profiles.find((p) => p.profile_id === STATE.activeProfileId);
        if (cur) applyProfileToForm(cur);
        scheduleAutoSavePrefs({ active_profile_id: STATE.activeProfileId }, { immediate: true });
        toast(res.message || 'Đã lưu Profile!');
      } catch (err) {
        toast(`⚠ ${err.message}`);
      }
    },
    async deleteProfile() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        toast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const cur = STATE.profiles.find((p) => p.profile_id === STATE.activeProfileId);
      if (!cur) return;
      if (!window.confirm(`Xóa Profile "${cur.name}"?`)) return;
      try {
        const res = await apiJson('/api/editor/elevenlabs/profiles/delete', {
          method: 'POST',
          body: JSON.stringify({ profile_id: cur.profile_id })
        });
        STATE.profiles = res.profiles || [];
        STATE.activeProfileId = res.active_profile_id || '';
        renderProfileDropdown();
        const next = STATE.profiles.find((p) => p.profile_id === STATE.activeProfileId);
        if (next) applyProfileToForm(next);
        toast(res.message || 'Đã xóa Profile.');
      } catch (err) {
        toast(`⚠ ${err.message}`);
      }
    },
    async pickDraftFolder() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        toast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      try {
        const res = await apiJson('/api/editor/elevenlabs/drafts/pick', {
          method: 'POST',
          body: JSON.stringify({})
        });
        if (res.cancelled) return;
        if ($('elsttFolderPathInput')) $('elsttFolderPathInput').value = res.folder_path || '';
        this._applyScannedDrafts(res.drafts || []);
        toast(`✓ Tìm thấy ${(res.drafts || []).length} Draft CapCut!`);
      } catch (err) {
        toast(`⚠ ${err.message}`);
      }
    },
    async scanDraftFolder(explicitPath = '') {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        toast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const folder = String(explicitPath || STATE.defaultDraftsDir || '').trim();
      if (!folder) {
        toast('Chưa phát hiện thư mục dự án CapCut PC mặc định trên máy này.');
        return;
      }
      const scanBtn = $('elsttCapCutPcScanBtn');
      if (scanBtn) scanBtn.disabled = true;
      window.dispatchEvent(new CustomEvent('sunny:elstt-draft-scan', {
        detail: { phase: 'start', folder }
      }));
      try {
        const res = await apiJson('/api/editor/elevenlabs/drafts/scan', {
          method: 'POST',
          body: JSON.stringify({ folder_path: folder })
        });
        const drafts = res.drafts || [];
        const count = Number(res.count ?? drafts.length) || 0;
        this._applyScannedDrafts(drafts);
        window.dispatchEvent(new CustomEvent('sunny:elstt-draft-scan', {
          detail: { phase: 'success', count, folder }
        }));
        toast(`✓ Đã rà soát ${count} Draft CapCut PC!`);
      } catch (err) {
        window.dispatchEvent(new CustomEvent('sunny:elstt-draft-scan', {
          detail: { phase: 'error', error: err?.message || String(err), folder }
        }));
        toast(`⚠ ${err.message}`);
      } finally {
        if (scanBtn) scanBtn.disabled = false;
      }
    },
    async scanDefaultCapCutDir() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        toast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      if (!STATE.bootstrapped && !STATE.defaultDraftsDir) {
        await this.bootstrap();
      }
      if (!STATE.defaultDraftsDir) {
        toast('Chưa phát hiện thư mục dự án CapCut mặc định trên máy này.');
        return;
      }
      await this.scanDraftFolder(STATE.defaultDraftsDir);
    },
    _applyScannedDrafts(drafts) {
      STATE.drafts = Array.isArray(drafts) ? drafts : [];
      STATE.selectedDraftDirs = new Set();
      STATE.trackIdsByDraft = {};
      for (const d of STATE.drafts) {
        if (!d?.draft_dir) continue;
        if (!d.error) ensureDraftTrackSelection(d);
        if (Object.prototype.hasOwnProperty.call(d, 'has_cached_words')) {
          STATE.cachedWordsMetaByDraft[d.draft_dir] = {
            hasWords: !!d.has_cached_words,
            cacheKey: d.cached_words_key || ''
          };
        }
      }
      if (STATE.drafts.length === 1 && !STATE.drafts[0].error) {
        STATE.selectedDraftDirs.add(STATE.drafts[0].draft_dir);
      }
      if (STATE.drafts.length) {
        const first = STATE.drafts[0];
        STATE.inspectedDraftDir = first.draft_dir;
        STATE.inspectedDraft = first;
        autoPickNonEmptyTabForDraft(first);
        if (!STATE.editorDraftDir && !first.error) {
          STATE.editorDraftDir = first.draft_dir;
          STATE.loadedEditorKey = '';
        }
      } else {
        STATE.inspectedDraftDir = '';
        STATE.inspectedDraft = null;
      }
      renderDraftList();
      renderAudioModeBar();
      renderSrtEditor();
      if (STATE.editorDraftDir && !STATE.drafts[0]?.error) {
        const setRef = getActiveDraftTrackSet(STATE.editorDraftDir, STATE.audioMode);
        if (setRef.size > 0) {
          this.loadDraftPreviewAudio(false);
        }
      }
    },
    toggleSelectAllDrafts(checked) {
      if (checked) {
        STATE.selectedDraftDirs = new Set(STATE.drafts.filter((d) => !d.error).map((d) => d.draft_dir));
      } else {
        STATE.selectedDraftDirs.clear();
      }
      renderDraftList();
    },
    async inspectDraft(draftDir) {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        const found = STATE.drafts.find(d => d.draft_dir === draftDir);
        if (found) {
          STATE.inspectedDraftDir = draftDir;
          STATE.inspectedDraft = found;
          STATE.editorDraftDir = draftDir;
          renderDraftList();
          renderAudioModeBar();
          renderSrtEditor();
        }
        return;
      }
      const switched = STATE.editorDraftDir !== draftDir;
      STATE.inspectedDraftDir = draftDir;
      STATE.editorDraftDir = draftDir;
      if (switched) {
        STATE.loadedEditorKey = '';
        STATE.currentTimeS = 0;
        STATE.pendingSeekS = null;
        STATE.playingCueIdx = -1;
      }
      renderDraftList();
      try {
        const res = await apiJson('/api/editor/elevenlabs/drafts/inspect', {
          method: 'POST',
          body: JSON.stringify({ draft_path: draftDir })
        });
        STATE.inspectedDraft = res.draft;
        const idxInList = STATE.drafts.findIndex((item) => item.draft_dir === draftDir);
        if (idxInList >= 0 && res.draft) {
          STATE.drafts[idxInList] = { ...STATE.drafts[idxInList], ...res.draft };
        }
        STATE.cachedWordsMetaByDraft[draftDir] = {
          hasWords: !!res.draft?.has_cached_words,
          cacheKey: res.draft?.cached_words_key || ''
        };
        ensureDraftTrackSelection(res.draft);
        autoPickNonEmptyTabForDraft(res.draft);
        const hasDraftSrt = Object.prototype.hasOwnProperty.call(STATE.draftSrtDrafts, draftDir);
        if (!STATE.resultsByDraft[draftDir] && !hasDraftSrt && res.draft?.existing_srt_text) {
          STATE.draftSrtDrafts[draftDir] = res.draft.existing_srt_text;
          STATE.srtEditedByDraft[draftDir] = false;
          STATE.loadedEditorKey = '';
        }
        renderDraftList();
        renderAudioModeBar();
        renderSrtEditor();
        const setRef = getActiveDraftTrackSet(draftDir, STATE.audioMode);
        if (setRef.size > 0) {
          this.loadDraftPreviewAudio(false);
        } else {
          STATE.previewAudioByDraft[draftDir] = {
            loading: false,
            error: 'Hãy tick chọn ít nhất 1 dãy track để nghe & lấy SRT.',
            mode: STATE.audioMode,
            sig: currentAudioConfigSig(draftDir)
          };
          bindAudioElementFromPreview(null);
        }
      } catch (err) {
        toast(`⚠ ${err.message}`);
      }
    },
    async loadDraftPreviewAudio(forceRefresh = false) {
      if (window.SunnyUiInspector?.getState?.().previewMode) return;
      const draftDir = STATE.editorDraftDir || STATE.inspectedDraftDir;
      if (!draftDir) {
        if (forceRefresh) toast('Hãy chọn 1 Draft CapCut trước để nghe audio.');
        return;
      }
      const wantSig = currentAudioConfigSig(draftDir);
      const existing = STATE.previewAudioByDraft[draftDir];
      if (!forceRefresh && existing?.audio_url && existing.sig === wantSig) {
        bindAudioElementFromPreview(existing);
        return;
      }
      const seq = ++STATE.previewLoadSeq;
      STATE.previewAudioByDraft[draftDir] = { ...(existing || {}), loading: true, error: '' };
      renderWaveformCanvas();
      updateMonitorDisplay();

      try {
        const cfg = readFormConfig();
        const res = await apiJson('/api/editor/elevenlabs/drafts/preview-audio', {
          method: 'POST',
          body: JSON.stringify({
            draft_path: draftDir,
            audio_export: cfg.audio_export
          })
        });
        if (seq !== STATE.previewLoadSeq && STATE.editorDraftDir !== draftDir) return;
        STATE.previewAudioByDraft[draftDir] = { ...res, sig: wantSig, loading: false, error: '' };
        const hasDraftSrt = Object.prototype.hasOwnProperty.call(STATE.draftSrtDrafts, draftDir);
        if (!STATE.resultsByDraft[draftDir] && !hasDraftSrt && res.existing_srt_text) {
          STATE.draftSrtDrafts[draftDir] = res.existing_srt_text;
          STATE.srtEditedByDraft[draftDir] = false;
          STATE.loadedEditorKey = '';
        }
        renderSrtEditor();
        if (forceRefresh) toast(`🔊 Đã nạp audio Draft "${res.draft_name}" (${Number(res.duration_s || 0).toFixed(1)}s)`);
      } catch (err) {
        STATE.previewAudioByDraft[draftDir] = {
          loading: false,
          error: err.message || 'Không xuất được audio Draft',
          mode: STATE.audioMode,
          sig: wantSig
        };
        bindAudioElementFromPreview(null);
        if (forceRefresh) toast(`⚠ ${err.message}`);
      }
    },
    setMaxLines(lines) {
      STATE.maxLines = Number(lines) === 1 ? 1 : 2;
      renderMaxLinesBar();
      this.onConfigOrStyleChange();
      window.dispatchEvent(new CustomEvent('sunny:elstt-max-lines', { detail: { lines: STATE.maxLines } }));
    },
    setAudioMode(mode) {
      STATE.audioMode = mode === 'video_tracks' ? 'video_tracks' : 'audio_tracks';
      renderAudioModeBar();
      updateCapcutPreview();
      scheduleAutoSavePrefs();
      if (STATE.editorDraftDir) {
        const setRef = getActiveDraftTrackSet(STATE.editorDraftDir, STATE.audioMode);
        if (setRef.size > 0) {
          this.loadDraftPreviewAudio(false);
        } else {
          STATE.previewAudioByDraft[STATE.editorDraftDir] = {
            loading: false,
            error: 'Chưa có dãy track bật tiếng được chọn ở tab này.',
            mode: STATE.audioMode,
            sig: currentAudioConfigSig(STATE.editorDraftDir)
          };
          bindAudioElementFromPreview(null);
        }
      }
    },
    onConstraintChange() {
      syncConstraintStates();
      updateCapcutPreview();
      refreshTimelineSafetyMarkersInPlace();
      updateMonitorDisplay({ forceStyle: true });
      scheduleAutoSavePrefs();
    },
    getFormConfig() {
      return readFormConfig();
    },
    onConfigOrStyleChange() {
      updateCapcutPreview();
      updateTimelineMonitorStyle();
      refreshTimelineSafetyMarkersInPlace();
      updateMonitorDisplay({ forceStyle: true });
      scheduleAutoSavePrefs();
    },
    onAuxiliarySettingChange() {
      scheduleAutoSavePrefs();
    },
    onAiConfigChange() {
      syncAiPanelsUi();
      updateCapcutPreview();
      updateSafetyGateUi();
      updateMonitorDisplay({ forceStyle: true });
      scheduleAutoSavePrefs();
    },
    setAiSubTab(tabName = 'all') {
      const valid = new Set(['all', 'violation', 'highlight', 'key']);
      const next = valid.has(String(tabName)) ? String(tabName) : 'all';
      const block = $('elsttAiAgentBlock');
      if (block) block.dataset.aiTab = next;
      ['all', 'violation', 'highlight', 'key'].forEach((t) => {
        const btn = $(`elsttAiSubTab_${t}`);
        if (btn) {
          btn.classList.toggle('is-active', t === next);
          btn.setAttribute('aria-selected', t === next ? 'true' : 'false');
        }
      });
    },
    setAiViolationMode(mode = 'off') {
      const sel = $('elsttAiViolationMode');
      if (!sel) return;
      const next = ['off', 'highlight_red', 'mask_stars'].includes(String(mode)) ? String(mode) : 'off';
      sel.value = next;
      this.onAiConfigChange();
    },
    setAiColorPreset(kind = 'highlight', hex = '#FFD84D') {
      const isViol = kind === 'violation';
      const picker = $(isViol ? 'elsttAiViolationColorPicker' : 'elsttAiHighlightColorPicker');
      const hexInp = $(isViol ? 'elsttAiViolationColorHex' : 'elsttAiHighlightColorHex');
      const clean = normalizeHexColor(hex, isViol ? '#FF3B30' : '#FFD84D');
      if (isViol) STATE.lastValidAiViolationColor = clean;
      else STATE.lastValidAiHighlightColor = clean;
      if (picker) picker.value = clean;
      if (hexInp) hexInp.value = clean;
      if (!isViol && $('elsttAiHighlightEnabled') && !$('elsttAiHighlightEnabled').checked) {
        $('elsttAiHighlightEnabled').checked = true;
        $('elsttAiHighlightEnabled').dispatchEvent(new Event('change', { bubbles: true }));
      }
      recolorActiveDraftSpansLive();
      syncAiPanelsUi();
      updateCapcutPreview();
      scheduleAutoSavePrefs();
    },
    appendAiViolationRule(ruleText) {
      const inp = $('elsttAiViolationRules');
      if (!inp || !ruleText) return;
      const cur = inp.value.trim();
      const piece = String(ruleText).trim();
      if (!cur.toLowerCase().includes(piece.toLowerCase())) {
        inp.value = cur ? `${cur}; ${piece}` : piece;
      }
      if ($('elsttAiViolationMode')?.value === 'off') {
        this.setAiViolationMode('highlight_red');
      } else {
        this.onAiConfigChange();
      }
    },
    setAiHighlightPreset(promptText) {
      const ta = $('elsttAiHighlightPrompt');
      if (!ta || !promptText) return;
      ta.value = String(promptText).trim();
      if ($('elsttAiHighlightEnabled') && !$('elsttAiHighlightEnabled').checked) {
        $('elsttAiHighlightEnabled').checked = true;
        $('elsttAiHighlightEnabled').dispatchEvent(new Event('change', { bubbles: true }));
      } else {
        this.onAiConfigChange();
      }
    },
    onAiColorChange(kind = 'highlight', fromPicker = false) {
      const isViol = kind === 'violation';
      const picker = $(isViol ? 'elsttAiViolationColorPicker' : 'elsttAiHighlightColorPicker');
      const hexInp = $(isViol ? 'elsttAiViolationColorHex' : 'elsttAiHighlightColorHex');
      const fallback = isViol ? (STATE.lastValidAiViolationColor || '#FF3B30') : (STATE.lastValidAiHighlightColor || '#FFD84D');
      if (fromPicker && picker) {
        const clean = normalizeHexColor(picker.value, fallback);
        if (isViol) STATE.lastValidAiViolationColor = clean;
        else STATE.lastValidAiHighlightColor = clean;
        if (hexInp) hexInp.value = clean;
      } else if (hexInp) {
        const raw = hexInp.value.trim();
        const cand = raw.startsWith('#') ? raw : `#${raw}`;
        if (/^#[0-9A-Fa-f]{6}$/.test(cand)) {
          const clean = cand.toUpperCase();
          if (isViol) STATE.lastValidAiViolationColor = clean;
          else STATE.lastValidAiHighlightColor = clean;
          if (picker) picker.value = clean;
        }
      }
      recolorActiveDraftSpansLive();
      syncAiPanelsUi();
      updateCapcutPreview();
      scheduleAutoSavePrefs();
    },
    onAiColorCommit(kind = 'highlight') {
      const isViol = kind === 'violation';
      const picker = $(isViol ? 'elsttAiViolationColorPicker' : 'elsttAiHighlightColorPicker');
      const hexInp = $(isViol ? 'elsttAiViolationColorHex' : 'elsttAiHighlightColorHex');
      const fallback = isViol ? (STATE.lastValidAiViolationColor || '#FF3B30') : (STATE.lastValidAiHighlightColor || '#FFD84D');
      const clean = normalizeHexColor(hexInp?.value, fallback);
      if (isViol) STATE.lastValidAiViolationColor = clean;
      else STATE.lastValidAiHighlightColor = clean;
      if (hexInp) hexInp.value = clean;
      if (picker) picker.value = clean;
      recolorActiveDraftSpansLive();
      syncAiPanelsUi();
      updateCapcutPreview();
      scheduleAutoSavePrefs();
    },
    onStyleChange() {
      syncShadowDisabledUi();
      updateCapcutPreview();
      updateTimelineMonitorStyle();
      refreshTimelineSafetyMarkersInPlace();
      updateMonitorDisplay({ forceStyle: true });
      scheduleAutoSavePrefs();
    },
    setStyleY(yVal) {
      STATE.styleYPercent = clampNum(yVal, -50, 50, STATE.styleYPercent);
      this.onStyleChange();
      return STATE.styleYPercent;
    },
    getStyleY() {
      return clampNum(STATE.styleYPercent, -50, 50, -26);
    },
    onShadowToggleChange() {
      syncShadowDisabledUi();
      this.onStyleChange();
    },
    onShadowColorChange(fromPicker = false) {
      const picker = $('elsttShadowColorPicker');
      const hexInp = $('elsttShadowColorHex');
      if (fromPicker && picker) {
        const clean = normalizeHexColor(picker.value, STATE.lastValidShadowColor);
        STATE.lastValidShadowColor = clean;
        if (hexInp) hexInp.value = clean;
      } else if (hexInp) {
        const raw = hexInp.value.trim();
        const candidate = raw.startsWith('#') ? raw : `#${raw}`;
        if (/^#[0-9A-Fa-f]{6}$/.test(candidate)) {
          const clean = candidate.toUpperCase();
          STATE.lastValidShadowColor = clean;
          if (picker) picker.value = clean;
        }
      }
      this.onStyleChange();
    },
    onShadowColorCommit() {
      const picker = $('elsttShadowColorPicker');
      const hexInp = $('elsttShadowColorHex');
      const clean = normalizeHexColor(hexInp?.value, STATE.lastValidShadowColor || '#000000');
      STATE.lastValidShadowColor = clean;
      if (hexInp) hexInp.value = clean;
      if (picker) picker.value = clean;
      this.onStyleChange();
    },
    onShadowParamChange(key, fromSlider = false) {
      const spec = SHADOW_PARAM_LIMITS[key];
      if (!spec) return;
      const rangeEl = $(spec.rangeId);
      const numEl = $(spec.numId);
      const srcEl = fromSlider ? rangeEl : numEl;
      if (!srcEl || srcEl.value === '') return;
      const clamped = Math.round(clampNum(srcEl.value, spec.min, spec.max, spec.def));
      if (fromSlider) {
        if (numEl) numEl.value = String(clamped);
      } else {
        if (rangeEl) rangeEl.value = String(clamped);
        if (Number(numEl.value) !== clamped) numEl.value = String(clamped);
      }
      this.onStyleChange();
    },
    resetShadowDefaults() {
      if ($('elsttShadowEnabled')) $('elsttShadowEnabled').checked = true;
      STATE.lastValidShadowColor = DEFAULT_SHADOW_SETTINGS.color;
      if ($('elsttShadowColorPicker')) $('elsttShadowColorPicker').value = DEFAULT_SHADOW_SETTINGS.color;
      if ($('elsttShadowColorHex')) $('elsttShadowColorHex').value = DEFAULT_SHADOW_SETTINGS.color;
      Object.entries(SHADOW_PARAM_LIMITS).forEach(([k, spec]) => {
        const v = DEFAULT_SHADOW_SETTINGS[k];
        if ($(spec.numId)) $(spec.numId).value = String(v);
        if ($(spec.rangeId)) $(spec.rangeId).value = String(v);
      });
      syncShadowDisabledUi();
      this.onStyleChange();
      window.dispatchEvent(new CustomEvent('sunny:elstt-form-sync'));
    },
    setEditorView(view) {
      STATE.editorView = view === 'raw' ? 'raw' : 'timeline';
      const tlPane = $('elsttTimelineView');
      const rawPane = $('elsttRawSrtView');
      const tlTab = $('elsttViewTab_timeline');
      const rawTab = $('elsttViewTab_raw');
      if (tlPane) tlPane.hidden = STATE.editorView !== 'timeline';
      if (rawPane) rawPane.hidden = STATE.editorView !== 'raw';
      if (tlTab) {
        tlTab.classList.toggle('is-active', STATE.editorView === 'timeline');
        tlTab.setAttribute('aria-selected', STATE.editorView === 'timeline' ? 'true' : 'false');
      }
      if (rawTab) {
        rawTab.classList.toggle('is-active', STATE.editorView === 'raw');
        rawTab.setAttribute('aria-selected', STATE.editorView === 'raw' ? 'true' : 'false');
      }
      if (STATE.editorView === 'timeline') {
        requestAnimationFrame(() => {
          renderTimelineCueBlocks();
        });
      }
      scheduleAutoSavePrefs({ editor_view: STATE.editorView });
    },
    async playAudio() {
      const audio = $('elsttAudioEl');
      if (!audio) return;
      const desiredSeek = STATE.pendingSeekS !== null ? STATE.pendingSeekS : STATE.currentTimeS;
      if (!audio.src) {
        if (!STATE.editorDraftDir) {
          toast('Hãy chọn 1 Draft CapCut để nghe audio.');
          return;
        }
        STATE.pendingSeekS = desiredSeek;
        await this.loadDraftPreviewAudio(true);
      }
      const freshAudio = $('elsttAudioEl');
      if (!freshAudio || !freshAudio.src) return;
      const rate = Math.max(0.5, Math.min(2.0, Number.parseFloat($('elsttSpeedSel')?.value || '1') || 1));
      freshAudio.defaultPlaybackRate = rate;
      freshAudio.playbackRate = rate;
      if (freshAudio.readyState >= 1 && STATE.pendingSeekS !== null) {
        const target = Math.max(0, Math.min(STATE.pendingSeekS, Number.isFinite(freshAudio.duration) ? freshAudio.duration : STATE.pendingSeekS));
        STATE.pendingSeekS = null;
        STATE.currentTimeS = target;
        try {
          freshAudio.currentTime = target;
        } catch (_err) {
          // ignore unseekable stream
        }
      }
      try {
        await freshAudio.play();
      } catch (err) {
        toast(`⚠ Không phát được audio: ${err.message}`);
      }
    },
    togglePlay() {
      const audio = $('elsttAudioEl');
      if (!audio) return;
      if (!audio.paused && STATE.isPlaying) {
        audio.pause();
      } else {
        this.playAudio();
      }
    },
    playCue(idx) {
      const cue = STATE.timelineCues[idx];
      if (!cue) return;
      const audio = $('elsttAudioEl');
      if (STATE.isPlaying && STATE.playingCueIdx === idx && audio && !audio.paused) {
        audio.pause();
        return;
      }
      STATE.selectedCueIdx = idx;
      highlightSelectedCueRow(idx, false);
      highlightSelectedCueBlock(idx);
      seekToSeconds(cue.startMs / 1000, { andPlay: true, scroll: true });
    },
    jumpCue(delta) {
      if (!STATE.timelineCues.length) {
        seekToSeconds(STATE.currentTimeS + (delta > 0 ? 2 : -2), { scroll: true });
        return;
      }
      const base = STATE.playingCueIdx >= 0 ? STATE.playingCueIdx : STATE.selectedCueIdx;
      const next = Math.max(0, Math.min(STATE.timelineCues.length - 1, base + delta));
      const cue = STATE.timelineCues[next];
      if (!cue) return;
      STATE.selectedCueIdx = next;
      highlightSelectedCueRow(next, true);
      highlightSelectedCueBlock(next);
      seekToSeconds(cue.startMs / 1000, { scroll: true });
    },
    setPlaybackRate(rate) {
      const r = Math.max(0.5, Math.min(2.0, Number.parseFloat(rate) || 1));
      const audio = $('elsttAudioEl');
      if (audio) {
        audio.defaultPlaybackRate = r;
        audio.playbackRate = r;
      }
      scheduleAutoSavePrefs({ playback_rate: r });
    },
    adjustZoom(delta) {
      STATE.zoomIdx = Math.max(0, Math.min(ZOOM_LEVELS.length - 1, STATE.zoomIdx + delta));
      const lbl = $('elsttZoomLabel');
      if (lbl) lbl.textContent = `${Math.round(ZOOM_LEVELS[STATE.zoomIdx] * 100)}%`;
      renderTimelineCueBlocks();
    },
    addCueAtPlayhead() {
      let startMs = Math.max(0, Math.round(STATE.currentTimeS * 1000));
      // If playhead sits inside an existing cue, place the new cue cleanly after it to prevent overlap
      const hit = STATE.timelineCues.find((c) => startMs >= c.startMs && startMs < c.endMs);
      if (hit) {
        startMs = hit.endMs;
      }
      const next = STATE.timelineCues.find((c) => c.startMs > startMs);
      const endMs = next && next.startMs >= startMs + 250
        ? Math.min(startMs + 2000, next.startMs)
        : startMs + 2000;
      const added = { startMs, endMs, text: 'Phụ đề mới' };
      STATE.timelineCues.push(added);
      if (STATE.editorDraftDir) STATE.srtEditedByDraft[STATE.editorDraftDir] = true;
      normalizeTimelineCuesInPlace(added);
      syncCuesToTextareaAndDraftCache();
      renderCueList();
      renderTimelineCueBlocks();
      updateMonitorDisplay();
    },
    insertCueAfter(idx) {
      const prev = STATE.timelineCues[idx];
      const next = STATE.timelineCues[idx + 1];
      const startMs = prev ? prev.endMs + 100 : Math.round(STATE.currentTimeS * 1000);
      const endMs = next && next.startMs > startMs + 400 ? Math.min(startMs + 1800, next.startMs - 50) : startMs + 1800;
      const added = { startMs, endMs, text: 'Câu mới' };
      STATE.timelineCues.splice(idx + 1, 0, added);
      if (STATE.editorDraftDir) STATE.srtEditedByDraft[STATE.editorDraftDir] = true;
      normalizeTimelineCuesInPlace(added);
      syncCuesToTextareaAndDraftCache();
      renderCueList();
      renderTimelineCueBlocks();
      updateMonitorDisplay();
    },
    deleteCue(idx) {
      if (idx < 0 || idx >= STATE.timelineCues.length) return;
      STATE.timelineCues.splice(idx, 1);
      STATE.selectedCueIdx = Math.min(idx, STATE.timelineCues.length - 1);
      if (STATE.editorDraftDir) STATE.srtEditedByDraft[STATE.editorDraftDir] = true;
      syncCuesToTextareaAndDraftCache();
      renderCueList();
      renderTimelineCueBlocks();
      updateMonitorDisplay();
    },
    async runOneClick() {
      window.dispatchEvent(new CustomEvent('sunny:elstt-run-seal'));
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        toast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const draftPaths = Array.from(STATE.selectedDraftDirs);
      if (!draftPaths.length) {
        toast('Hãy tick chọn ít nhất 1 Draft CapCut trong danh sách!');
        return;
      }
      const tabLabel = STATE.audioMode === 'video_tracks' ? '🎬 Chọn track Video' : '🎵 Chọn track Audio';
      const altLabel = STATE.audioMode === 'video_tracks' ? '🎵 Chọn track Audio' : '🎬 Chọn track Video';
      const byDir = new Map((STATE.drafts || []).map((d) => [d.draft_dir, d]));
      for (const dir of draftPaths) {
        const d = byDir.get(dir);
        if (!d || !Array.isArray(d.tracks) || !d.tracks.length) continue;
        ensureDraftTrackSelection(d);
        const selSet = getActiveDraftTrackSet(dir, STATE.audioMode);
        if (selSet.size === 0) {
          const targetType = STATE.audioMode === 'video_tracks' ? 'video' : 'audio';
          const hasAudibleInTab = d.tracks.some((t) => t.type === targetType && Number(t.audible_segment_count || 0) > 0);
          if (STATE.inspectedDraftDir !== dir) {
            this.inspectDraft(dir);
          }
          toast(
            hasAudibleInTab
              ? `⚠ Draft "${d.draft_name}": hãy tick chọn ít nhất 1 dãy trong tab "${tabLabel}" để lấy SRT!`
              : `⚠ Draft "${d.draft_name}" không có dãy nào bật tiếng ở "${tabLabel}" — hãy chuyển sang "${altLabel}"!`
          );
          return;
        }
      }
      const cfg = readFormConfig();
      const bypassCache = !!$('elsttBypassCacheChk')?.checked;
      STATE.busy = true;
      renderDraftList();
      try {
        const res = await apiJson('/api/editor/elevenlabs/run', {
          method: 'POST',
          body: JSON.stringify({
            draft_paths: draftPaths,
            profile_id: STATE.activeProfileId,
            ...cfg,
            bypass_cache: bypassCache,
            sync: false
          })
        });
        STATE.activeJob = res.job;
        STATE.runningJobId = res.job.job_id;
        renderJobProgress();
        pollJob(res.job.job_id);
      } catch (err) {
        STATE.busy = false;
        renderDraftList();
        toast(`⚠ ${err.message}`);
      }
    },
    selectResultDraft(draftDir) {
      const switched = STATE.editorDraftDir !== draftDir;
      STATE.editorDraftDir = draftDir;
      if (switched) {
        STATE.loadedEditorKey = '';
        STATE.currentTimeS = 0;
        STATE.pendingSeekS = null;
        STATE.playingCueIdx = -1;
      }
      renderSrtEditor();
      if (draftDir) {
        const wantSig = currentAudioConfigSig(draftDir);
        const existing = STATE.previewAudioByDraft[draftDir];
        if (!existing?.audio_url || existing.sig !== wantSig) {
          this.loadDraftPreviewAudio(false);
        }
      }
    },
    onSrtTextInput() {
      const ta = $('elsttSrtEditor');
      if (!ta) return;
      if (STATE.editorDraftDir) {
        STATE.draftSrtDrafts[STATE.editorDraftDir] = ta.value;
        STATE.srtEditedByDraft[STATE.editorDraftDir] = true;
      }
      STATE.timelineCues = parseSrtToCues(ta.value);
      if (STATE.selectedCueIdx >= STATE.timelineCues.length) {
        STATE.selectedCueIdx = STATE.timelineCues.length - 1;
      }
      renderCueList();
      renderTimelineCueBlocks();
      updateCueCounter();
      updateMonitorDisplay();
    },
    restoreRawSrt() {
      const activeRes = STATE.resultsByDraft[STATE.editorDraftDir];
      const ta = $('elsttSrtEditor');
      if (!activeRes || !ta) return;
      const raw = activeRes.raw_srt || activeRes.srt_text || '';
      ta.value = raw;
      if (STATE.editorDraftDir) {
        STATE.draftSrtDrafts[STATE.editorDraftDir] = raw;
        STATE.srtEditedByDraft[STATE.editorDraftDir] = false;
        STATE.cueSpansByDraft[STATE.editorDraftDir] = {};
        STATE.aiReportByDraft[STATE.editorDraftDir] = null;
      }
      STATE.timelineCues = parseSrtToCues(raw);
      STATE.selectedCueIdx = STATE.timelineCues.length ? 0 : -1;
      renderCueList();
      renderTimelineCueBlocks();
      updateCueCounter();
      updateMonitorDisplay();
      toast('Đã khôi phục nội dung SRT gốc từ ElevenLabs.');
    },
    async resplitOrAutoFit() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        toast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const draftDir = STATE.editorDraftDir;
      const srtText = (STATE.editorView === 'timeline'
        ? serializeCuesToSrt(STATE.timelineCues)
        : ($('elsttSrtEditor')?.value || '')
      ).trim();
      const wordsMeta = STATE.cachedWordsMetaByDraft[draftDir] || {};
      const prevRes = STATE.resultsByDraft[draftDir] || {};
      const cacheKey = prevRes.cache_key || wordsMeta.cacheKey || '';
      const hasWords = !!(wordsMeta.hasWords || prevRes.has_cached_words);
      const isEdited = !!(draftDir && STATE.srtEditedByDraft[draftDir]);
      if (!(hasWords && !isEdited) && !srtText) {
        toast('Chưa có nội dung SRT hoặc dữ liệu words[] để chia lại & căn an toàn.');
        return;
      }
      const useResplit = hasWords && !isEdited;
      const endpoint = useResplit
        ? '/api/editor/elevenlabs/resplit'
        : '/api/editor/elevenlabs/auto-fit';
      const cfg = readFormConfig();
      const payloadStyle = { ...cfg.style, safe_width_protect: true };
      STATE.busy = true;
      updateSafetyGateUi();
      try {
        const res = await apiJson(endpoint, {
          method: 'POST',
          body: JSON.stringify({
            draft_path: draftDir,
            cache_key: cacheKey,
            srt_text: srtText,
            prefer_words: useResplit,
            stt: cfg.stt,
            post_process: cfg.post_process,
            style: payloadStyle
          })
        });
        const nextSrt = res.srt_text || '';
        if (draftDir) {
          STATE.draftSrtDrafts[draftDir] = nextSrt;
          if (useResplit) {
            STATE.srtEditedByDraft[draftDir] = false;
            if (res.has_cached_words) {
              STATE.cachedWordsMetaByDraft[draftDir] = {
                hasWords: true,
                cacheKey: res.cache_key || cacheKey
              };
            }
          }
        }
        const ta = $('elsttSrtEditor');
        if (ta) ta.value = nextSrt;
        STATE.timelineCues = parseSrtToCues(nextSrt);
        STATE.selectedCueIdx = STATE.timelineCues.length ? 0 : -1;
        STATE.lastMonitorSig = '';
        renderCueList();
        renderTimelineCueBlocks();
        updateCueCounter();
        updateMonitorDisplay({ forceStyle: true });
        toast(res.message || (useResplit
          ? `Đã chia lại ${res.cue_count || STATE.timelineCues.length} câu & căn an toàn (0 credit)!`
          : 'Đã căn gọn phụ đề vào vùng an toàn TikTok!'));
      } catch (err) {
        toast(`⚠ ${err.message}`);
      } finally {
        STATE.busy = false;
        updateCueCounter();
        updateSafetyGateUi();
      }
    },
    async resplitCurrentSrt() {
      return this.resplitOrAutoFit();
    },
    async autoFitSafeZone() {
      return this.resplitOrAutoFit();
    },
    async runAiReviewOnly() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        toast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const draftDir = STATE.editorDraftDir;
      const srtText = (STATE.editorView === 'timeline'
        ? serializeCuesToSrt(STATE.timelineCues)
        : ($('elsttSrtEditor')?.value || '')
      ).trim();
      if (!srtText) {
        toast('Chưa có nội dung SRT để AI GPT rà soát / tô màu.');
        return;
      }
      const cfg = readFormConfig();
      if (!cfg.ai_review.enabled) {
        toast('⏸️ Mục 5. AI Agent GPT đang TẮT — hãy gạt công tắc Đang BẬT ở tiêu đề mục 5 trước khi chạy.');
        return;
      }
      if (cfg.ai_review.violation_mode === 'off' && !cfg.ai_review.highlight_enabled) {
        toast('Hãy bật "🤖 Rà vi phạm TikTok" hoặc "✨ AI Tô màu câu từ" trước khi chạy AI GPT.');
        return;
      }
      const prevRes = STATE.resultsByDraft[draftDir] || {};
      const alwaysNew = !!$('elsttAlwaysNewTrackChk')?.checked;
      STATE.busy = true;
      updateSafetyGateUi();
      const btn = $('elsttRunAiReviewBtn');
      const cardBtn = $('elsttAiCardRunBtn');
      const prevLabel = btn ? btn.textContent : '';
      const prevCardLabel = cardBtn ? cardBtn.textContent : '';
      if (btn) btn.textContent = '⏳ AI GPT đang quét…';
      if (cardBtn) cardBtn.textContent = '⏳ AI GPT đang quét…';
      try {
        const res = await apiJson('/api/editor/elevenlabs/ai-review', {
          method: 'POST',
          body: JSON.stringify({
            draft_path: draftDir,
            srt_text: srtText,
            ai_review: cfg.ai_review,
            style: cfg.style,
            max_lines: cfg.stt.max_lines,
            apply_to_draft: !!draftDir,
            replace_track_id: alwaysNew ? '' : (prevRes.inserted_track_id || ''),
            always_new_track: alwaysNew
          })
        });
        const nextSrt = res.srt_text || srtText;
        if (draftDir) {
          STATE.draftSrtDrafts[draftDir] = nextSrt;
          STATE.cueSpansByDraft[draftDir] = (res.cue_spans && typeof res.cue_spans === 'object') ? res.cue_spans : {};
          STATE.aiReportByDraft[draftDir] = res.ai_review_report || null;
          if (res.applied_to_draft) {
            STATE.resultsByDraft[draftDir] = { ...prevRes, ...res, cache_hit: prevRes.cache_hit ?? true };
          }
        }
        const ta = $('elsttSrtEditor');
        if (ta) ta.value = nextSrt;
        STATE.timelineCues = parseSrtToCues(nextSrt);
        STATE.selectedCueIdx = STATE.timelineCues.length ? Math.min(Math.max(0, STATE.selectedCueIdx), STATE.timelineCues.length - 1) : -1;
        STATE.lastMonitorSig = '';
        renderCueList();
        renderTimelineCueBlocks();
        updateCueCounter();
        updateMonitorDisplay({ forceStyle: true });
        toast(res.message || '🤖 AI GPT đã hoàn tất rà soát & tô màu SRT!');
      } catch (err) {
        toast(`⚠ ${err.message}`);
      } finally {
        STATE.busy = false;
        if (btn && prevLabel) btn.textContent = prevLabel;
        if (cardBtn && prevCardLabel) cardBtn.textContent = prevCardLabel;
        updateCueCounter();
        updateSafetyGateUi();
        renderSrtEditor();
      }
    },
    async applyEditedSrtToDraft() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        toast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const draftDir = STATE.editorDraftDir;
      if (!draftDir) {
        toast('Chưa có Draft nào đang mở trong Timeline SRT.');
        return;
      }
      const srtText = (STATE.editorView === 'timeline'
        ? serializeCuesToSrt(STATE.timelineCues)
        : ($('elsttSrtEditor')?.value || '')
      ).trim();
      if (!srtText) {
        toast('Nội dung SRT đang trống.');
        return;
      }
      const cfg = readFormConfig();
      const prevRes = STATE.resultsByDraft[draftDir] || {};
      const alwaysNew = !!$('elsttAlwaysNewTrackChk')?.checked;
      STATE.busy = true;
      renderSrtEditor();
      try {
        const res = await apiJson('/api/editor/elevenlabs/apply-srt', {
          method: 'POST',
          body: JSON.stringify({
            draft_path: draftDir,
            srt_text: srtText,
            style: cfg.style,
            max_lines: cfg.stt.max_lines,
            cue_spans: STATE.cueSpansByDraft[draftDir] || {},
            replace_track_id: alwaysNew ? '' : (prevRes.inserted_track_id || ''),
            always_new_track: alwaysNew
          })
        });
        STATE.resultsByDraft[draftDir] = {
          ...prevRes,
          ...res,
          cache_hit: prevRes.cache_hit ?? true
        };
        STATE.draftSrtDrafts[draftDir] = res.srt_text || srtText;
        const ta = $('elsttSrtEditor');
        if (ta) {
          ta.value = res.srt_text || srtText;
        }
        STATE.loadedEditorKey = `${draftDir}::res::${res.inserted_track_id || ''}::${res.cue_count || 0}`;
        STATE.timelineCues = parseSrtToCues(res.srt_text || srtText);
        renderCueList();
        renderTimelineCueBlocks();
        toast(res.message || 'Đã cập nhật SRT vào Draft (0 credit)!');
      } catch (err) {
        toast(`⚠ ${err.message}`);
      } finally {
        STATE.busy = false;
        renderDraftList();
        renderSrtEditor();
      }
    },
    async copySrt() {
      const text = (STATE.editorView === 'timeline'
        ? serializeCuesToSrt(STATE.timelineCues)
        : ($('elsttSrtEditor')?.value || '')
      );
      if (!text.trim()) {
        toast('Chưa có nội dung SRT để sao chép.');
        return;
      }
      try {
        await navigator.clipboard.writeText(text);
        toast('✓ Đã sao chép nội dung SRT vào Clipboard!');
      } catch (_err) {
        toast('Không sao chép được tự động — hãy chuyển sang "SRT thô" và Ctrl+C.');
      }
    },
    downloadSrt() {
      const text = (STATE.editorView === 'timeline'
        ? serializeCuesToSrt(STATE.timelineCues)
        : ($('elsttSrtEditor')?.value || '')
      );
      if (!text.trim()) {
        toast('Chưa có nội dung SRT để tải xuống.');
        return;
      }
      const activeRes = STATE.resultsByDraft[STATE.editorDraftDir];
      const activeDraft = STATE.drafts.find((d) => d.draft_dir === STATE.editorDraftDir);
      const fname = `${(activeRes?.draft_name || activeDraft?.draft_name || 'elevenlabs_subtitles').replace(/[<>:"/\\|?*]+/g, '_')}.srt`;
      const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = fname;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    },
    previewSample(mode = 'quota_and_drafts') {
      bindTimelineInteractionsOnce();
      if (!_elsttPreviewSnapshot) {
        const adv = $('elsttAdvancedParamsDetails');
        _elsttPreviewSnapshot = {
          bootstrapped: STATE.bootstrapped,
          key: { ...(STATE.key || {}) },
          quota: STATE.quota ? JSON.parse(JSON.stringify(STATE.quota)) : null,
          quotaExpanded: STATE.quotaExpanded,
          drafts: JSON.parse(JSON.stringify(STATE.drafts || [])),
          selectedDraftDirs: new Set(STATE.selectedDraftDirs),
          inspectedDraftDir: STATE.inspectedDraftDir,
          inspectedDraft: STATE.inspectedDraft ? JSON.parse(JSON.stringify(STATE.inspectedDraft)) : null,
          audioMode: STATE.audioMode,
          trackIdsByDraft: JSON.parse(JSON.stringify(STATE.trackIdsByDraft || {})),
          activeJob: STATE.activeJob ? JSON.parse(JSON.stringify(STATE.activeJob)) : null,
          resultsByDraft: JSON.parse(JSON.stringify(STATE.resultsByDraft || {})),
          draftSrtDrafts: { ...(STATE.draftSrtDrafts || {}) },
          srtEditedByDraft: { ...(STATE.srtEditedByDraft || {}) },
          cachedWordsMetaByDraft: JSON.parse(JSON.stringify(STATE.cachedWordsMetaByDraft || {})),
          editorDraftDir: STATE.editorDraftDir,
          loadedEditorKey: STATE.loadedEditorKey,
          editorView: STATE.editorView,
          timelineCues: JSON.parse(JSON.stringify(STATE.timelineCues || [])),
          selectedCueIdx: STATE.selectedCueIdx,
          previewAudioByDraft: JSON.parse(JSON.stringify(STATE.previewAudioByDraft || {})),
          audioDurationS: STATE.audioDurationS,
          currentTimeS: STATE.currentTimeS,
          lastMonitorSig: STATE.lastMonitorSig,
          advOpen: adv ? adv.open : false,
          tikTokSafeChecked: !!$('elsttTikTokSafeZone')?.checked,
          styleYPercent: STATE.styleYPercent
        };
      }

      const d1 = 'C:\\Sample\\Preview_Drafts\\Nhan_Kim_Cuong_Moissanite_18K';
      const d2 = 'C:\\Sample\\Preview_Drafts\\1205_Lac_Tay_Vang_Y_Ten_Dai_De_Kiem_Tra_Cat_Chu_Responsive_v2';
      const d3 = 'C:\\Sample\\Preview_Drafts\\Draft_Loi_Preview';
      const sampleDrafts = [
        {
          draft_dir: d1,
          draft_name: 'Nhan_Kim_Cuong_Moissanite_18K',
          duration_s: 16.5,
          audio_track_count: 2,
          video_track_count: 1,
          text_track_count: 1,
          tracks: [
            { track_id: 't_aud_1', index: 0, type: 'audio', lane_label: 'Giọng đọc chính', sample_materials: ['voice_nhan_18k.wav'], audible_segment_count: 2, muted_segment_count: 0, total_duration_s: 15.8, span_start_s: 0.2, span_end_s: 16.5, avg_volume: 0.92, spans: [[0.2, 7.6], [8.0, 15.8]], muted_spans: [] },
            { track_id: 't_aud_2', index: 1, type: 'audio', lane_label: 'Nhạc nền Studio', sample_materials: ['luxury_piano_bg.mp3'], audible_segment_count: 1, muted_segment_count: 1, total_duration_s: 16.5, span_start_s: 0.0, span_end_s: 16.5, avg_volume: 0.25, spans: [[0, 10.0]], muted_spans: [[10.0, 16.5]] },
            { track_id: 't_vid_1', index: 0, type: 'video', lane_label: 'Video chính (B-roll)', sample_materials: ['nhan_18k_macro_01.mp4'], audible_segment_count: 1, muted_segment_count: 2, total_duration_s: 16.5, span_start_s: 0.0, span_end_s: 16.5, avg_volume: 0.65, spans: [[0, 5.2]], muted_spans: [[5.2, 16.5]] }
          ]
        },
        {
          draft_dir: d2,
          draft_name: '1205_Lac_Tay_Vang_Y_Ten_Dai_De_Kiem_Tra_Cat_Chu_Responsive_v2',
          duration_s: 21.0,
          audio_track_count: 1,
          video_track_count: 1,
          text_track_count: 0,
          tracks: [{ track_id: 't_aud_b1', index: 0, type: 'audio', lane_label: 'Voice chính', sample_materials: ['voice_lactay.wav'], audible_segment_count: 1, total_duration_s: 20.1, span_start_s: 0.1, span_end_s: 21.0, avg_volume: 0.9, spans: [[0.1, 20.1]], muted_spans: [] }]
        },
        {
          draft_dir: d3,
          draft_name: 'Draft_Can_Kiem_Tra_Preview',
          duration_s: 0,
          error: 'Draft thiếu tệp cấu hình mẫu (Preview)'
        }
      ];

      const sampleSrt = [
        '1',
        '00:00:00,200 --> 00:00:03,400',
        'Nhẫn vàng 18K Sunny Gems sáng rực rỡ mọi góc',
        '',
        '2',
        '00:00:03,500 --> 00:00:07,200',
        'Chế tác tinh xảo từng đường nét sang trọng bảo hành trọn đời cho quý khách',
        '',
        '3',
        '00:00:07,400 --> 00:00:11,600',
        'Độ cứng 9 Mohs tôn nét sang trọng vượt thời gian'
      ].join('\n');

      const ensureSampleDrafts = () => {
        if (!STATE.drafts.length || !STATE.drafts.some(d => d.draft_dir === d1)) {
          STATE.drafts = sampleDrafts;
          STATE.selectedDraftDirs = new Set([d1, d2]);
          STATE.inspectedDraftDir = d1;
          STATE.inspectedDraft = sampleDrafts[0];
          STATE.trackIdsByDraft[d1] = { audio_tracks: ['t_aud_1'], video_tracks: ['t_vid_1'] };
        }
        if (!STATE.editorDraftDir) STATE.editorDraftDir = d1;
      };

      if (mode === 'quota_and_drafts') {
        ensureSampleDrafts();
        STATE.key = { configured_anywhere: true, configured_in_windows: true, prefix_hint: 'sk_prev...' };
        STATE.quota = {
          credential_accepted: true,
          details: { character_count: 28000, character_remaining: 72000, character_limit: 100000, percent_remaining: 72, tier: 'creator' },
          message: 'Đã kết nối khóa Preview · còn 72,000 điểm'
        };
        STATE.quotaExpanded = true;
        renderKeyAndQuota();
        renderDraftList();
        return true;
      }
      if (mode === 'quota_and_drafts_off') {
        STATE.key = { ...(_elsttPreviewSnapshot?.key || {}) };
        STATE.quota = _elsttPreviewSnapshot?.quota ? JSON.parse(JSON.stringify(_elsttPreviewSnapshot.quota)) : null;
        STATE.quotaExpanded = !!_elsttPreviewSnapshot?.quotaExpanded;
        if (!window.SunnyUiInspector?.isTargetActive?.('tab3.tracks_lanes')) {
          STATE.drafts = JSON.parse(JSON.stringify(_elsttPreviewSnapshot?.drafts || []));
          STATE.selectedDraftDirs = new Set(_elsttPreviewSnapshot?.selectedDraftDirs || []);
        }
        renderKeyAndQuota();
        renderDraftList();
        return true;
      }

      if (mode === 'tracks_lanes') {
        ensureSampleDrafts();
        STATE.inspectedDraftDir = d1;
        STATE.inspectedDraft = sampleDrafts[0];
        ensureDraftTrackSelection(sampleDrafts[0]);
        renderDraftList();
        renderAudioModeBar();
        renderTrackList();
        return true;
      }
      if (mode === 'tracks_lanes_off') {
        STATE.inspectedDraftDir = _elsttPreviewSnapshot?.inspectedDraftDir || '';
        STATE.inspectedDraft = _elsttPreviewSnapshot?.inspectedDraft ? JSON.parse(JSON.stringify(_elsttPreviewSnapshot.inspectedDraft)) : null;
        STATE.trackIdsByDraft = JSON.parse(JSON.stringify(_elsttPreviewSnapshot?.trackIdsByDraft || {}));
        renderAudioModeBar();
        renderTrackList();
        return true;
      }

      if (mode === 'running_progress') {
        ensureSampleDrafts();
        STATE.resultsByDraft[d1] = {
          draft_dir: d1,
          draft_name: 'Nhan_Kim_Cuong_Moissanite_18K',
          cue_count: 3,
          cache_hit: true,
          existing_text_tracks_preserved: 1,
          inserted_track_name: 'EL_STT_Preview',
          inserted_track_id: 'trk_el_prev',
          srt_text: sampleSrt,
          raw_srt: sampleSrt,
          srt_path: 'C:\\Sample\\Preview_Drafts\\Nhan_Kim_Cuong_Moissanite_18K\\subtitles.srt',
          backup_path: 'C:\\Sample\\Preview_Drafts\\_BACKUP\\draft_content.json.bak'
        };
        STATE.draftSrtDrafts[d1] = sampleSrt;
        STATE.activeJob = {
          job_id: 'prev_el_job_1',
          status: 'running',
          progress_percent: 72,
          completed: 1,
          total: 2,
          current_message: 'Đang tách lời thoại & căn vùng an toàn TikTok…',
          items: [
            { draft_dir: d1, draft_name: 'Nhan_Kim_Cuong_Moissanite_18K', status: 'done', step_message: 'Đã chèn 3 câu · Cache HIT' },
            { draft_dir: d2, draft_name: '1205_Lac_Tay_Vang_Y_Ten_Dai_De_Kiem_Tra_Cat_Chu_Responsive_v2', status: 'running', step_message: 'Đang đối chiếu từ điển trang sức…' }
          ]
        };
        STATE.loadedEditorKey = '';
        renderJobProgress();
        renderDraftList();
        renderSrtEditor();
        return true;
      }
      if (mode === 'running_progress_off') {
        STATE.activeJob = _elsttPreviewSnapshot?.activeJob ? JSON.parse(JSON.stringify(_elsttPreviewSnapshot.activeJob)) : null;
        if (!window.SunnyUiInspector?.isTargetActive?.('tab3.waveform_cues') && !window.SunnyUiInspector?.isTargetActive?.('tab3.advanced_raw_srt')) {
          STATE.resultsByDraft = JSON.parse(JSON.stringify(_elsttPreviewSnapshot?.resultsByDraft || {}));
          STATE.draftSrtDrafts = { ...(_elsttPreviewSnapshot?.draftSrtDrafts || {}) };
          STATE.loadedEditorKey = '';
        }
        renderJobProgress();
        renderSrtEditor();
        return true;
      }

      if (mode === 'waveform_cues') {
        ensureSampleDrafts();
        const peaks = Array.from({ length: 120 }, (_, i) => Number((0.18 + Math.abs(Math.sin(i * 0.45)) * 0.72).toFixed(2)));
        STATE.previewAudioByDraft[d1] = { duration_s: 16.5, peaks, loading: false, existing_srt_source: 'Preview' };
        STATE.audioDurationS = 16.5;
        STATE.draftSrtDrafts[d1] = sampleSrt;
        STATE.loadedEditorKey = '';
        if ($('elsttTikTokSafeZone')) $('elsttTikTokSafeZone').checked = true;
        this.setEditorView('timeline');
        renderSrtEditor();
        STATE.timelineCues = parseSrtToCues(sampleSrt);
        STATE.selectedCueIdx = 0;
        renderCueList();
        renderTimelineCueBlocks();
        updateMonitorDisplay({ forceStyle: true });
        return true;
      }
      if (mode === 'waveform_cues_off') {
        STATE.previewAudioByDraft = JSON.parse(JSON.stringify(_elsttPreviewSnapshot?.previewAudioByDraft || {}));
        STATE.audioDurationS = _elsttPreviewSnapshot?.audioDurationS || 0;
        if (!window.SunnyUiInspector?.isTargetActive?.('tab3.running_progress') && !window.SunnyUiInspector?.isTargetActive?.('tab3.advanced_raw_srt')) {
          STATE.timelineCues = JSON.parse(JSON.stringify(_elsttPreviewSnapshot?.timelineCues || []));
          STATE.draftSrtDrafts = { ...(_elsttPreviewSnapshot?.draftSrtDrafts || {}) };
          STATE.loadedEditorKey = '';
        }
        renderSrtEditor();
        renderCueList();
        renderTimelineCueBlocks();
        updateMonitorDisplay({ forceStyle: true });
        return true;
      }

      if (mode === 'advanced_raw_srt') {
        ensureSampleDrafts();
        const adv = $('elsttAdvancedParamsDetails');
        if (adv) adv.open = true;
        STATE.draftSrtDrafts[d1] = sampleSrt;
        STATE.loadedEditorKey = '';
        renderSrtEditor();
        this.setEditorView('raw');
        return true;
      }
      if (mode === 'advanced_raw_srt_off') {
        const adv = $('elsttAdvancedParamsDetails');
        if (adv) adv.open = _elsttPreviewSnapshot?.advOpen ?? true;
        this.setEditorView(_elsttPreviewSnapshot?.editorView || 'timeline');
        return true;
      }
      return false;
    },
    restoreLiveSnapshot() {
      if (STATE.pollTimer) {
        clearTimeout(STATE.pollTimer);
        STATE.pollTimer = null;
      }
      if (!_elsttPreviewSnapshot) return;
      const snap = _elsttPreviewSnapshot;
      _elsttPreviewSnapshot = null;
      STATE.bootstrapped = snap.bootstrapped;
      STATE.key = snap.key;
      STATE.quota = snap.quota;
      STATE.quotaExpanded = !!snap.quotaExpanded;
      STATE.quotaLoading = false;
      STATE.drafts = snap.drafts;
      STATE.selectedDraftDirs = snap.selectedDraftDirs;
      STATE.inspectedDraftDir = snap.inspectedDraftDir;
      STATE.inspectedDraft = snap.inspectedDraft;
      STATE.audioMode = snap.audioMode;
      STATE.trackIdsByDraft = snap.trackIdsByDraft;
      STATE.activeJob = snap.activeJob;
      STATE.resultsByDraft = snap.resultsByDraft;
      STATE.draftSrtDrafts = snap.draftSrtDrafts;
      STATE.srtEditedByDraft = snap.srtEditedByDraft || {};
      STATE.cachedWordsMetaByDraft = snap.cachedWordsMetaByDraft || {};
      STATE.editorDraftDir = snap.editorDraftDir;
      STATE.loadedEditorKey = '';
      STATE.editorView = snap.editorView;
      STATE.timelineCues = snap.timelineCues;
      STATE.selectedCueIdx = snap.selectedCueIdx;
      STATE.previewAudioByDraft = snap.previewAudioByDraft;
      STATE.audioDurationS = snap.audioDurationS;
      STATE.currentTimeS = snap.currentTimeS;
      STATE.lastMonitorSig = '';
      const adv = $('elsttAdvancedParamsDetails');
      if (adv) adv.open = snap.advOpen;
      if ($('elsttTikTokSafeZone')) $('elsttTikTokSafeZone').checked = snap.tikTokSafeChecked;
      if (typeof snap.styleYPercent === 'number') STATE.styleYPercent = snap.styleYPercent;
      renderKeyAndQuota();
      renderDraftList();
      renderAudioModeBar();
      renderJobProgress();
      renderSrtEditor();
      const hasLiveSrt = Boolean(
        STATE.editorDraftDir && (
          STATE.resultsByDraft[STATE.editorDraftDir]?.srt_text ||
          Object.prototype.hasOwnProperty.call(STATE.draftSrtDrafts, STATE.editorDraftDir)
        )
      );
      if (!hasLiveSrt) {
        const ta = $('elsttSrtEditor');
        if (ta) ta.value = '';
        STATE.timelineCues = [];
        STATE.selectedCueIdx = -1;
        STATE.loadedEditorKey = '';
        const cueList = $('elsttCueList');
        if (cueList) cueList.innerHTML = '';
        const counter = $('elsttCueCounter');
        if (counter) counter.textContent = '0 câu';
        renderTimelineCueBlocks();
        updateMonitorDisplay({ forceStyle: true });
      } else {
        renderCueList();
        renderTimelineCueBlocks();
      }
      this.setEditorView(STATE.editorView);
    }
  };
})();
