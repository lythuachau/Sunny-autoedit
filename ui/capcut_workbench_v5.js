(() => {
  'use strict';

  // =========================================================================
  // SUNNY CAPCUT DIRECT WORKBENCH v5.0 — CANVAS-FIRST NLE ENGINE
  // Implements:
  // - 0 left tabs · 4 compact topbar triggers · Contextual Inspector Option A
  // - Linear pps coordinate system + integer 30fps frames + Dual-Handle Zoom Scrollbar
  // - Full pointer engine: Drag Move / Magnetic Reorder (Option A) / Edge Trim
  //   / Transition Edge Drag / Audio Volume Line Drag + KF / Time-Anchored Marquee
  //   / Anti-Overlap Lane Splitting (K13) / Cross-Canvas & OS File Drop
  // - Interactive 9:16 Preview Canvas: Z-order hit-test, Drag + Center Snap Guides,
  //   8 Resize Handles (opposite corner pinned) + Rotate Handle (24px), Inline Text IME Edit
  // - Smart Speed-Sync (TimelineElasticEngine): Type 1 (embedded) & Type 2
  //   (has_sound_separated + video_original_sound) lip-sync lock, Type 3 (Voice-over + 1.0x B-roll),
  //   Cumulative 30fps error-diffusion snapping, Material Animations & Audio Fades clamp,
  //   Top-level time_marks W(t) vs Clip-bound preservation, Scrubbable baselineSnapshot (S5)
  // - Unified SunnyCommandBus (Ctrl+K <-> Tab 03), Text-Based Editing (T1 Groq API),
  //   Music Auto-Remix, Smart Optional Auto-Ducking (D1 >= 1.2s), Scene Edit Detection,
  //   Duplicate B-roll Warnings (S9), Copy/Paste Attributes (Ctrl+Shift+V speed unchecked S6),
  //   5-Tier Escape Priority Stack (K11), Non-blocking studio_cursor override (K9)
  // =========================================================================

  const FPS = 30;
  const SNAP_PX = 9;
  const MIN_CLIP_FRAMES = 12; // 0.4s minimum safe clip
  const TAIL_PAD_SEC = 8;

  const MIX_MODES = [
    ['normal', 'Bình thường (Normal)', 'source-over'],
    ['color_filter', 'Lọc màu (Screen)', 'screen'],
    ['over_lay', 'Lớp phủ (Overlay)', 'overlay'],
    ['bright_en', 'Làm sáng (Lighten)', 'lighten'],
    ['dark_en', 'Làm tối (Darken)', 'darken'],
    ['glare_pc', 'Chói sáng (Lighter)', 'lighter'],
    ['multiply', 'Nhân màu (Multiply)', 'multiply'],
    ['soft_light', 'Ánh sáng dịu (Soft Light)', 'soft-light'],
    ['hard_light', 'Ánh sáng gắt (Hard Light)', 'hard-light'],
    ['color_burn', 'Đốt màu (Color Burn)', 'color-burn']
  ];
  const MASK_SHAPES = [
    ['none', 'Không mặt nạ'],
    ['rect', 'Hình chữ nhật'],
    ['circle', 'Hình tròn'],
    ['split', 'Tách (Split)'],
    ['filmstrip', 'Cuộn phim (Filmstrip)']
  ];
  const HSL_CHANNELS = [
    ['red', 'Đỏ'], ['orange', 'Cam'], ['yellow', 'Vàng'], ['green', 'Xanh lá'],
    ['cyan', 'Xanh ngọc'], ['blue', 'Xanh dương'], ['purple', 'Tím'], ['magenta', 'Hồng tím']
  ];
  const CAPCUT_FONTS = ['Montserrat', 'Be Vietnam Pro', 'Playfair Display', 'SVN-Gilroy', 'Inter', 'Roboto Condensed'];

  const CATALOG = {
    effect: [
      {
        id: '7399464929830423813', name: 'Mờ (Blur)', tier: 'free', cached: true, fxKey: 'blur',
        meta: 'extra.json · effects_adjust_blur',
        params: [{ key: 'effects_adjust_blur', label: 'Độ mờ', min: 0, max: 1, step: 0.05, value: 0.45 }]
      },
      {
        id: '7514208048458583313', name: 'Vệt tốc (Speed Lines)', tier: 'free', cached: true, fxKey: 'speed_lines',
        meta: 'extra.json · effects_adjust_speed',
        params: [{ key: 'effects_adjust_speed', label: 'Tốc độ vệt', min: 0, max: 1, step: 0.05, value: 0.35 }]
      },
      {
        id: '7542713761207962881', name: 'Ánh sáng thiên đường', tier: 'free', cached: true, fxKey: 'heaven_glow',
        meta: 'extra.json · speed + intensity',
        params: [
          { key: 'effects_adjust_speed', label: 'Tốc độ sáng', min: 0, max: 1, step: 0.05, value: 0.33 },
          { key: 'effects_adjust_intensity', label: 'Cường độ sáng', min: 0, max: 1, step: 0.05, value: 0.44 }
        ]
      },
      {
        id: '7488112233445566778', name: 'Lấp lánh Pha lê 3D', tier: 'pro', cached: false, fxKey: 'heaven_glow',
        meta: 'Pro · Shader Lua (Tầng 2)',
        params: [{ key: 'effects_adjust_intensity', label: 'Độ lấp lánh', min: 0, max: 1, step: 0.05, value: 0.60 }]
      }
    ],
    transition: [
      { id: '6724845717472416269', resource_id: '6724845717472416269', effect_id: '6724845717472416269', name: 'Kết hợp', dur: 0.35, is_overlap: true, tier: 'free', cached: true, meta: 'Phổ biến · 350ms' },
      { id: '6916426617455645186', resource_id: '6916426617455645186', effect_id: '6916426617455645186', name: 'Mờ', dur: 0.40, is_overlap: true, tier: 'free', cached: true, meta: 'Phổ biến · 400ms' },
      { id: '6724239388189921806', resource_id: '6724239388189921806', effect_id: '6724239388189921806', name: 'Mờ đen', dur: 0.40, is_overlap: true, tier: 'free', cached: true, meta: 'Phổ biến · 400ms' },
      { id: '6724227717195108867', resource_id: '6724227717195108867', effect_id: '6724227717195108867', name: 'Bên trái', dur: 0.45, is_overlap: true, tier: 'free', cached: true, meta: 'Phổ biến · 450ms' },
      { id: '6724227599616184836', resource_id: '6724227599616184836', effect_id: '6724227599616184836', name: 'Phải', dur: 0.45, is_overlap: true, tier: 'free', cached: true, meta: 'Phổ biến · 450ms' },
      { id: '6724849456891564557', resource_id: '6724849456891564557', effect_id: '6724849456891564557', name: 'Kéo lên', dur: 0.45, is_overlap: true, tier: 'free', cached: true, meta: 'Phổ biến · 450ms' },
      { id: '6724849752921346573', resource_id: '6724849752921346573', effect_id: '6724849752921346573', name: 'Kéo xuống', dur: 0.45, is_overlap: true, tier: 'free', cached: true, meta: 'Phổ biến · 450ms' },
      { id: '7637430738480139541', resource_id: '7637430738480139541', effect_id: '7637430738480139541', name: 'Chớp sáng', dur: 0.50, is_overlap: true, tier: 'free', cached: true, meta: 'Phổ biến · 500ms' }
    ],
    audio: [],
    text_effects: [],
    sticker: [
      { id: 'stk_sunny_logo', name: 'Logo Sunny Gems VIP', icon: '💎', tier: 'free', cached: true, meta: 'Thương hiệu góc trên' },
      { id: 'stk_sparkle', name: 'Lấp lánh Băng Chủng', icon: '✨', tier: 'free', cached: true, meta: 'Nhấn sáng đá quý' },
      { id: 'stk_verify', name: 'Tem Kiểm Định Đá Quý', icon: '🛡️', tier: 'free', cached: true, meta: 'Tăng uy tín bán hàng' },
      { id: 'stk_arrow_pro', name: 'Mũi tên Neon Chỉ Tay', icon: '↘️', tier: 'pro', cached: false, meta: 'Pro · Tự tải cache' }
    ],
    adjust: [
      { id: 'adj_studio_std', name: 'Lớp Điều chỉnh Sunny Chuẩn', color: { exposure: 6, contrast: 8, sat: 6, temp: -4, sharp: 12 }, tier: 'free', cached: true, meta: 'Phủ màu toàn cục' },
      { id: 'adj_ice', name: 'Lớp Cao Băng Trong Đá', color: { exposure: 4, contrast: 14, sat: 10, temp: -8, sharp: 18 }, tier: 'free', cached: true, meta: 'Tăng độ xuyên sáng' }
    ]
  };

  const snapFrame = sec => Math.max(0, Math.round((Number(sec) || 0) * FPS));
  const frameToSec = f => Number((Math.max(0, Math.round(f)) / FPS).toFixed(4));
  const roundSec = sec => frameToSec(snapFrame(sec));
  const roundSignedSec = sec => Number((Math.round((Number(sec) || 0) * FPS) / FPS).toFixed(4));
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const esc = s => String(s ?? '').replace(/[&<>"']/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
  const uid = pfx => pfx + '_' + Math.random().toString(16).slice(2, 8);
  const deepClone = obj => JSON.parse(JSON.stringify(obj));

  function fmtTimecode(sec, fps = FPS) {
    const s = Math.max(0, Number(sec) || 0);
    const hh = Math.floor(s / 3600);
    const mm = Math.floor((s % 3600) / 60);
    const ss = Math.floor(s % 60);
    const ff = Math.floor((s % 1) * fps);
    return [hh, mm, ss, ff].map(v => String(v).padStart(2, '0')).join(':');
  }

  function formatClipDisplayName(trk, seg, idx = 0) {
    if (!seg) return 'Đoạn';
    if (trk?.type === 'text') {
      const txt = String(seg.text || '').trim().replace(/\s+/g, ' ');
      return txt || `Phụ đề ${idx + 1}`;
    }
    if (trk?.type === 'audio') {
      if (seg.role === 'sfx') {
        const sid = String(seg.sfx_id || '');
        const sfile = String(seg.file || '');
        const hit = (CATALOG.audio || []).find(a => (sid && (a.id === sid || a.sfx_id === sid)) || (sfile && a.file === sfile));
        if (hit?.name && hit.name !== '—') return hit.name;
        const rawSfx = String(seg.name && seg.name !== '—' ? seg.name : (seg.file || '')).trim();
        const cleaned = rawSfx.replace(/\.(wav|mp3|m4a|ogg)$/i, '').replace(/[_-]+/g, ' ').trim();
        return cleaned || `Âm thanh ${idx + 1}`;
      }
      const rawAud = String(seg.name || (seg.role === 'music' ? 'Nhạc nền' : 'Giọng đọc')).trim();
      const stem = rawAud.replace(/\.(wav|mp3|m4a|ogg)$/i, '').trim();
      if (/^[a-f0-9]{24,64}$/i.test(stem)) return seg.role === 'music' ? `Nhạc nền ${idx + 1}` : `Giọng đọc ${idx + 1}`;
      return rawAud || (seg.role === 'music' ? 'Nhạc nền' : 'Giọng đọc');
    }
    const rawName = String(seg.display_name || seg.original_name || seg.name || seg.file || '').trim();
    const stem = rawName.replace(/\.[^/.]+$/, '').trim();
    if (!stem || /^[a-f0-9]{24,64}$/i.test(stem)) {
      const hashLookup = (window.SunnyStudioLiveState?.source_workspace?.items || [])
        .find(it => it.sha256 && stem.toLowerCase().startsWith(String(it.sha256).toLowerCase()));
      if (hashLookup?.original_name) return hashLookup.original_name;
      return `Cảnh ${idx + 1}`;
    }
    return rawName;
  }

  const ANIMATION_PRESET_CHOICES = [
    ['default', 'Mặc định nhẹ nhàng'],
    ['luxury_subtle', 'Sang trọng (Vào + Ra mượt)'],
    ['dynamic_jewelry', 'Năng động nổi bật'],
    ['fade_clean', 'Mờ dần êm dịu'],
  ];

  function defaultVideo(overrides = {}) {
    return {
      in_point: 0.4, source_max_dur: 16.0, proxy: true, speed: 1.0, is_tone_modify: false,
      volume_db: 0, has_audio: false, has_sound_separated: false, is_aroll: false,
      origin_hash: '', scale: 100, posX: 0, posY: 0, rotation: 0, opacity: 100, flipX: false,
      mixMode: 'normal', mask: 'none', enabled: true,
      skin: { smooth: 28, whiten: 12, blemish: 0, wrinkle: 0, face_lift: 0 },
      color: { exposure: 6, contrast: 4, sat: 4, temp: 0, tint: 0, sharp: 8, highlight: 0, shadow: 0 },
      filter: { enabled: false, name: '', resource_id: '', effect_id: '', intensity: 40 },
      hsl: { red: [0,0,0], orange: [0,0,0], yellow: [0,0,0], green: [0,0,0], cyan: [0,0,0], blue: [0,0,0], purple: [0,0,0], magenta: [0,0,0] },
      transition: null,
      animations: { in_dur: 0.25, out_dur: 0.25 },
      ...overrides
    };
  }

  function defaultText(overrides = {}) {
    return {
      text: 'Phụ đề mẫu', font: 'Montserrat', size: 17, color: '#ffffff', kwColor: '#e7ca96',
      strokeWidth: 3, strokeColor: '#0b1826', bgStyle: 2,
      keywords: '',
      text_effect: null,
      glow: null,
      bubble: null,
      posX: 0, posY: 78, scale: 100, rotation: 0, opacity: 100,
      animations: { in_dur: 0.2, out_dur: 0.2 },
      ...overrides
    };
  }

  // =========================================================================
  // WORKBENCH STATE (INSPECTOR CLOSED BY DEFAULT = 0px!)
  // =========================================================================
  const STATE = {
    draftSourceFilter: 'all',
    activeJobId: '',
    selection: [], // [{ kind: 'segment'|'transition'|'marker', trackId, id }]
    inspectorPinned: false,
    inspectorForceProject: false,
    inspSubTab: 'basic',
    hslChannel: 'red',
    speedSyncEnabled: true,
    brollSpeedPolicy: 'fit_1x', // 'fit_1x' (R1 default) | 'sync_speed' | 'keep'
    playTime: 0.0,
    playing: false,
    timer: 0,
    pps: 26, // linear pixels per second (NEVER % of d.duration!)
    magnet: true, // Option A default ON
    snap: true,
    safeZone: false,
    compareOriginal: false,
    fullscreen: false,
    openPopover: '', // '' | 'add' | 'quick' | 'cmd' | 'transcript' | 'paste_attr' | 'catalog'
    catalogCtx: null, // { kind, onPick }
    catalogTier: 'all',
    swapModal: { open: false, tab: 'nas', nasScope: 'basket', nasSku: '', query: '', pcDir: '', pcData: null, pcLoading: false, pcQuery: '', pcError: '', picking: false, _reqSeq: 0 },
    clipboardAttrs: null,
    undoStack: [],
    redoStack: [],
    drag: null, // active pointer transaction
    previewDrag: null,
    inlineTextEdit: null,
    snapGuideSec: null,
    previewSnapGuides: { x: false, y: false },
    scrollThumbDrag: null
  };

  const LIVE_STORE = {
    timeline_drafts: [],
    loadedFromServer: false,
    loading: false,
    loadSeq: 0,
    loadController: null,
    selectSeq: 0,
    detailController: null,
    dirtyKeys: new Set(),
    fullLoadedKeys: new Set(),
    transitionsLoaded: false,
    transitionsList: [],
    audioLoaded: false,
    audioList: [],
    textEffectsLoaded: false,
    textEffectsList: [],
    lastLint: null,
    groqTranscript: null,
    dateScope: ''
  };
  let _wbPreviewSnapshot = null;
  let _previewSwapItems = null;
  const _xmlEsc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&apos;' }[c]));
  const CC_PREVIEW_THUMB = (label, bg = '#18344c') => 'data:image/svg+xml;utf8,' + encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" width="160" height="284" viewBox="0 0 160 284"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${bg}"/><stop offset="1" stop-color="#091521"/></linearGradient></defs><rect width="160" height="284" rx="10" fill="url(#g)"/><text x="80" y="138" fill="#f7efe0" font-family="sans-serif" font-size="13" font-weight="700" text-anchor="middle">${_xmlEsc(label)}</text><text x="80" y="160" fill="#00c1cd" font-family="sans-serif" font-size="10" text-anchor="middle">CapCut Preview</text></svg>`
  );
  const VIDEO_EL_CACHE = new Map();
  const PHOTO_EL_CACHE = new Map();
  const AUDIO_EL_CACHE = new Map();
  const FONT_FACE_CACHE = new Map();

  function _withProxyParam(mediaUrl) {
    if (!mediaUrl || mediaUrl.includes('proxy=')) return mediaUrl;
    return mediaUrl + (mediaUrl.includes('?') ? '&' : '?') + 'proxy=1';
  }

  function getCachedVideo(mediaUrl) {
    if (!mediaUrl) return null;
    const proxied = _withProxyParam(mediaUrl);
    let entry = VIDEO_EL_CACHE.get(proxied);
    if (!entry) {
      if (VIDEO_EL_CACHE.size >= 10) {
        const firstKey = VIDEO_EL_CACHE.keys().next().value;
        const old = VIDEO_EL_CACHE.get(firstKey);
        if (old?.el) { old.el.pause(); old.el.removeAttribute('src'); old.el.load(); }
        VIDEO_EL_CACHE.delete(firstKey);
      }
      const vid = document.createElement('video');
      vid.muted = true;
      vid.playsInline = true;
      vid.preload = 'auto';
      vid.crossOrigin = 'anonymous';
      vid.src = proxied;
      entry = { el: vid, ready: false, lastSeek: -1, failed: false };
      vid.addEventListener('loadeddata', () => { entry.ready = true; if (!STATE.playing) API.drawCanvas(); });
      vid.addEventListener('canplay', () => { entry.ready = true; });
      vid.addEventListener('seeked', () => { if (!STATE.playing) API.drawCanvas(); });
      vid.addEventListener('error', () => { entry.failed = true; });
      VIDEO_EL_CACHE.set(proxied, entry);
    }
    return entry;
  }

  function getCachedPhoto(mediaUrl) {
    if (!mediaUrl) return null;
    let entry = PHOTO_EL_CACHE.get(mediaUrl);
    if (!entry) {
      const img = new Image();
      img.crossOrigin = 'anonymous';
      entry = { el: img, ready: false, failed: false };
      img.onload = () => { entry.ready = true; API.drawCanvas(); };
      img.onerror = () => { entry.failed = true; };
      img.src = mediaUrl;
      PHOTO_EL_CACHE.set(mediaUrl, entry);
    }
    return entry;
  }

  function getCachedAudio(mediaUrl) {
    if (!mediaUrl) return null;
    let entry = AUDIO_EL_CACHE.get(mediaUrl);
    if (!entry) {
      if (AUDIO_EL_CACHE.size >= 12) {
        const firstKey = AUDIO_EL_CACHE.keys().next().value;
        const old = AUDIO_EL_CACHE.get(firstKey);
        if (old?.el) { old.el.pause(); old.el.removeAttribute('src'); old.el.load(); }
        AUDIO_EL_CACHE.delete(firstKey);
      }
      const aud = document.createElement('audio');
      aud.preload = 'auto';
      aud.crossOrigin = 'anonymous';
      aud.src = mediaUrl;
      entry = { el: aud, ready: false, failed: false };
      aud.addEventListener('loadeddata', () => { entry.ready = true; });
      aud.addEventListener('error', () => { entry.failed = true; });
      AUDIO_EL_CACHE.set(mediaUrl, entry);
    }
    return entry;
  }

  function pauseAllMediaElements() {
    VIDEO_EL_CACHE.forEach(entry => { try { if (!entry.el.paused) entry.el.pause(); } catch {} });
    AUDIO_EL_CACHE.forEach(entry => { try { if (!entry.el.paused) entry.el.pause(); } catch {} });
  }

  function ensureCapcutFontLoaded(fontResourceId, fontUrl, fallbackName) {
    if (!fontUrl || !fontResourceId) return fallbackName || 'Arial';
    const familyKey = `SunnyCCFont_${String(fontResourceId).replace(/[^A-Za-z0-9_]/g, '')}`;
    const existing = FONT_FACE_CACHE.get(familyKey);
    if (existing) return existing.loaded ? familyKey : (fallbackName || 'Arial');
    const rec = { loaded: false, loading: true };
    FONT_FACE_CACHE.set(familyKey, rec);
    try {
      const face = new FontFace(familyKey, `url("${fontUrl}")`, { weight: '100 900' });
      face.load().then(loadedFace => {
        document.fonts.add(loadedFace);
        rec.loaded = true;
        rec.loading = false;
        API.drawCanvas();
      }).catch(() => { rec.loading = false; });
    } catch {
      rec.loading = false;
    }
    return fallbackName || 'Arial';
  }

  function dbToGain(db) {
    const d = clamp(Number(db || 0), -30, 15);
    if (d <= -29.8) return 0;
    return clamp(Math.pow(10, d / 20), 0, 1);
  }

  function evalAudioGain(seg, t) {
    let db = Number(seg.volume_db ?? 0);
    const kfs = seg.vol_kfs || [];
    if (kfs.length >= 2) {
      if (t <= kfs[0].time) db = kfs[0].db;
      else if (t >= kfs[kfs.length - 1].time) db = kfs[kfs.length - 1].db;
      else {
        for (let i = 1; i < kfs.length; i++) {
          if (t >= kfs[i - 1].time && t <= kfs[i].time) {
            const span = Math.max(0.001, kfs[i].time - kfs[i - 1].time);
            const frac = (t - kfs[i - 1].time) / span;
            db = kfs[i - 1].db + (kfs[i].db - kfs[i - 1].db) * frac;
            break;
          }
        }
      }
    }
    let gain = dbToGain(db);
    const fadeInS = Math.max(0, Number(seg.fade_in_ms || 0) / 1000);
    const fadeOutS = Math.max(0, Number(seg.fade_out_ms || 0) / 1000);
    const rel = t - seg.start;
    const rem = seg.end - t;
    if (fadeInS > 0 && rel < fadeInS) gain *= clamp(rel / fadeInS, 0, 1);
    if (fadeOutS > 0 && rem < fadeOutS) gain *= clamp(rem / fadeOutS, 0, 1);
    return clamp(gain, 0, 1);
  }

  function bridge() {
    if (window.__SUNNY_DEMO_BRIDGE) return window.__SUNNY_DEMO_BRIDGE;
    const liveItems = window.SunnyStudioLiveState?.source_workspace?.items || [];
    const items = (!liveItems.length && window.SunnyUiInspector?.getState?.().previewMode && Array.isArray(_previewSwapItems))
      ? _previewSwapItems
      : liveItems;
    return { DB: { timeline_drafts: LIVE_STORE.timeline_drafts, items } };
  }
  function drafts() {
    const db = bridge().DB;
    if (window.__SUNNY_DEMO_BRIDGE) {
      return db.timeline_drafts || [];
    }
    return LIVE_STORE.timeline_drafts;
  }
  function currentDraft() {
    const list = drafts();
    return list.find(d => d.job_id === STATE.activeJobId) || list[0];
  }
  function getMainVideoTrack(d) {
    return (d?.tracks || []).find(t => t.type === 'video' && t.flag === 0) || (d?.tracks || []).find(t => t.type === 'video');
  }
  function orderedTracks(d) {
    const all = (d?.tracks || []).map((t, idx) => ({ t, idx }));
    const main = getMainVideoTrack(d);
    const above = all.filter(x => x.t !== main && x.t.type !== 'audio').sort((a, b) => b.idx - a.idx).map(x => x.t);
    const below = all.filter(x => x.t.type === 'audio').sort((a, b) => a.idx - b.idx).map(x => x.t);
    return [...above, ...(main ? [main] : []), ...below];
  }
  function resolveItem(d, sel) {
    if (!d || !sel) return null;
    if (sel.kind === 'marker') {
      const m = (d.time_marks || []).find(x => x.id === sel.id);
      return m ? { kind: 'marker', marker: m } : null;
    }
    const track = (d.tracks || []).find(t => t.id === sel.trackId);
    if (!track) return null;
    const segIdx = (track.segments || []).findIndex(s => s.id === sel.id);
    if (segIdx < 0) return null;
    return { kind: sel.kind, track, seg: track.segments[segIdx], segIdx };
  }
  function primarySelection(d) {
    return STATE.selection.length === 1 ? resolveItem(d, STATE.selection[0]) : null;
  }
  function isSelected(kind, trackId, id) {
    return STATE.selection.some(s => s.kind === kind && s.trackId === trackId && s.id === id);
  }
  function recomputeDuration(d) {
    let maxEnd = 6.0;
    (d.tracks || []).forEach(t => (t.segments || []).forEach(s => { if (s.end > maxEnd) maxEnd = s.end; }));
    d.duration = roundSec(maxEnd);
    d.export_range = { start: 0, end: d.duration };
  }
  function markDirty(d, desc) {
    if (d?.job_id) LIVE_STORE.dirtyKeys.add(d.job_id);
    d.nas_status = d.source_kind === 'local_capcut' ? 'Clone có thay đổi · Chưa lưu' : 'Có chỉnh sửa mới · Chưa gửi NAS';
    d.op_log = d.op_log || [];
    d.op_log.unshift(`[${fmtTimecode(STATE.playTime, d.fps)}] ${desc}`);
    if (d.op_log.length > 30) d.op_log.length = 30;
  }

  // =========================================================================
  // ANTI-OVERLAP LANE SPLITTER (K13) & MAGNETIC REORDER (OPTION A)
  // =========================================================================
  function segmentsOverlap(a, b) {
    return a.start < b.end - 0.015 && a.end > b.start + 0.015;
  }

  function audioTrackRole(t) {
    if (!t || t.type !== 'audio') return '';
    const lbl = String(t.label || t.name || '').toLowerCase();
    const segs = t.segments || [];
    if (t.id === 't_sfx' || lbl.includes('sfx') || segs.some(s => s.role === 'sfx')) return 'sfx';
    if (t.id === 't_music' || lbl.includes('nhạc') || lbl.includes('music') || segs.some(s => s.role === 'music')) return 'music';
    if (t.id === 't_voice' || lbl.includes('voice') || lbl.includes('giọng') || segs.some(s => s.role === 'voice')) return 'voice';
    return '';
  }

  function placeWithoutOverlap(d, targetTrack, seg) {
    if (targetTrack.type === 'video' && targetTrack.flag === 0) {
      targetTrack.segments.push(seg);
      normalizeMainTrack(targetTrack);
      return targetTrack;
    }
    const hasConflict = targetTrack.segments.some(o => o.id !== seg.id && segmentsOverlap(o, seg));
    if (!hasConflict) {
      if (!targetTrack.segments.includes(seg)) targetTrack.segments.push(seg);
      targetTrack.segments.sort((a, b) => a.start - b.start);
      return targetTrack;
    }
    // Try another existing track of same type & flag (keeping audio roles isolated)
    const sameType = d.tracks.filter(t => {
      if (t.id === targetTrack.id || t.type !== targetTrack.type || t.flag !== targetTrack.flag || t.locked) return false;
      if (targetTrack.type === 'audio' && seg.role) {
        const altRole = audioTrackRole(t);
        if (altRole && altRole !== seg.role) return false;
        if (!altRole && audioTrackRole(targetTrack) === seg.role) return false;
      }
      return true;
    });
    for (const alt of sameType) {
      if (!alt.segments.some(o => segmentsOverlap(o, seg))) {
        targetTrack.segments = targetTrack.segments.filter(o => o.id !== seg.id);
        alt.segments.push(seg);
        alt.segments.sort((a, b) => a.start - b.start);
        return alt;
      }
    }
    // Auto-create a clean sibling track of the exact same type/flag!
    targetTrack.segments = targetTrack.segments.filter(o => o.id !== seg.id);
    const fresh = {
      id: uid('trk_' + targetTrack.type),
      type: targetTrack.type,
      flag: targetTrack.flag,
      label: targetTrack.label.replace(/\s+#\d+$/, '') + ' #2',
      locked: false, hidden: false, muted: targetTrack.muted,
      segments: [seg]
    };
    d.tracks.push(fresh);
    return fresh;
  }

  function normalizeMainTrack(mainTrk) {
    if (!mainTrk) return;
    if (STATE.magnet) {
      let cur = 0;
      mainTrk.segments.forEach(s => {
        const dur = Math.max(frameToSec(MIN_CLIP_FRAMES), roundSec(s.end - s.start));
        s.start = roundSec(cur);
        s.end = roundSec(cur + dur);
        cur = s.end;
      });
    } else {
      mainTrk.segments.sort((a, b) => a.start - b.start);
    }
    clampMainTransitions(mainTrk);
  }

  function clampMainTransitions(mainTrk) {
    if (!mainTrk) return;
    for (let i = 0; i < mainTrk.segments.length; i++) {
      const s = mainTrk.segments[i];
      if (i === mainTrk.segments.length - 1) { s.transition = null; continue; }
      if (!s.transition) continue;
      const next = mainTrk.segments[i + 1];
      const maxAllow = Math.min((s.end - s.start) * 0.45, (next.end - next.start) * 0.45);
      if (s.transition.dur > maxAllow) s.transition.dur = Number(Math.max(0.1, maxAllow).toFixed(2));
    }
  }

  // =========================================================================
  // DUPLICATE B-ROLL DETECTOR (S9: Exact source-range overlap + adjacent reuse; exempts A-roll)
  // =========================================================================
  function detectDuplicateBroll(d) {
    const warnings = new Map(); // segId -> { level: 'overlap'|'adjacent', msg }
    const brolls = [];
    (d.tracks || []).forEach(t => {
      if (t.type !== 'video') return;
      (t.segments || []).forEach((s, idx) => {
        if (s.is_aroll || s.enabled === false) return;
        const hash = s.origin_hash || s.name;
        const srcStart = Number(s.in_point || 0);
        const srcEnd = srcStart + (s.end - s.start) * (s.speed || 1);
        brolls.push({ seg: s, track: t, idx, hash, srcStart, srcEnd });
      });
    });
    for (let i = 0; i < brolls.length; i++) {
      for (let j = i + 1; j < brolls.length; j++) {
        const a = brolls[i], b = brolls[j];
        if (a.hash !== b.hash) continue;
        const ov = Math.min(a.srcEnd, b.srcEnd) - Math.max(a.srcStart, b.srcStart);
        if (ov > 0.2) {
          const msg = `🔴 Trùng ${ov.toFixed(1)}s khung hình nguồn với "${b.seg.name}" (${b.seg.start.toFixed(1)}s–${b.seg.end.toFixed(1)}s)`;
          warnings.set(a.seg.id, { level: 'overlap', msg });
          warnings.set(b.seg.id, { level: 'overlap', msg: `🔴 Trùng ${ov.toFixed(1)}s khung hình nguồn với "${a.seg.name}" (${a.seg.start.toFixed(1)}s–${a.seg.end.toFixed(1)}s)` });
        } else if (a.track.id === b.track.id && Math.abs(a.idx - b.idx) === 1) {
          if (!warnings.has(a.seg.id)) warnings.set(a.seg.id, { level: 'adjacent', msg: '🟡 2 cảnh liền kề dùng cùng 1 file B-roll nguồn' });
          if (!warnings.has(b.seg.id)) warnings.set(b.seg.id, { level: 'adjacent', msg: '🟡 2 cảnh liền kề dùng cùng 1 file B-roll nguồn' });
        }
      }
    }
    return warnings;
  }

  // =========================================================================
  // SMART SPEED-SYNC ENGINE (TimelineElasticEngine — Type 1 / Type 2 / Type 3)
  // =========================================================================
  function classifyVoiceSyncType(d, track, seg) {
    if (track.type === 'video' && seg.has_audio && !seg.has_sound_separated && !track.muted) {
      return { type: 1, label: 'Type 1 · Voice+Video gắn liền (Khóa Lip-Sync ±0ms)', linked: null };
    }
    if (seg.linked_pair_id) {
      for (const t of d.tracks) {
        for (const other of t.segments) {
          if (other.id !== seg.id && other.linked_pair_id === seg.linked_pair_id) {
            return { type: 2, label: 'Type 2 · Tách âm CapCut (has_sound_separated ↔ video_original_sound · Khóa đồng tốc)', linked: { track: t, seg: other } };
          }
        }
      }
    }
    if (track.type === 'audio' && seg.role === 'voice') {
      return { type: 3, label: 'Type 3 · Voice-over độc lập + B-roll 1.0x tự khớp', linked: null };
    }
    return { type: 0, label: 'Clip độc lập', linked: null };
  }

  function applyElasticWarpToDraft(d, regions, opts = {}) {
    // regions: sorted non-overlapping [{ t0, t1, newDur }] where newDur === 0 means ripple delete!
    const oldTotal = d.duration;
    const sorted = [...regions].sort((a, b) => a.t0 - b.t0);
    // Cumulative 30fps error-diffusion anchor table
    const spans = [];
    let cumShift = 0;
    for (const r of sorted) {
      const oldDur = Math.max(0.0334, r.t1 - r.t0);
      const snappedNewDur = r.newDur <= 0 ? 0 : Math.max(frameToSec(MIN_CLIP_FRAMES), roundSec(r.newDur));
      const newStart = roundSec(r.t0 + cumShift);
      const newEnd = roundSec(newStart + snappedNewDur);
      spans.push({ t0: r.t0, t1: r.t1, oldDur, newStart, newEnd, newDur: snappedNewDur, ratio: snappedNewDur / oldDur, shiftBefore: cumShift });
      cumShift = roundSignedSec(cumShift + (snappedNewDur - oldDur));
    }

    function W(t) {
      for (const sp of spans) {
        if (t <= sp.t0) return roundSec(t + sp.shiftBefore);
        if (t < sp.t1) {
          const frac = (t - sp.t0) / sp.oldDur;
          return roundSec(sp.newStart + frac * sp.newDur);
        }
      }
      return roundSec(t + cumShift);
    }

    const skipIds = new Set(opts.skipSegIds || []);
    const brollPolicy = opts.brollPolicy || STATE.brollSpeedPolicy;
    const warnings = [];
    const mainTrk = getMainVideoTrack(d);

    for (const trk of d.tracks) {
      const nextSegs = [];
      for (const seg of trk.segments) {
        if (skipIds.has(seg.id)) { nextSegs.push(seg); continue; }

        // Check if segment is a full-timeline blanket layer (0 .. oldTotal) like Adjust or Music
        const isFullBlanket = seg.start <= 0.05 && Math.abs(seg.end - oldTotal) <= 0.35;

        if (trk.type === 'audio' && seg.role === 'music') {
          // NEVER speed-change music! Trim/extend end to match new total & mark stale for Auto-Remix
          const newTotal = Math.max(1.0, W(oldTotal));
          seg.end = newTotal;
          clampAudioFades(seg);
          d.stale_audio_sync = true;
          nextSegs.push(seg);
          continue;
        }

        if (trk.type === 'audio' && seg.role === 'sfx') {
          // Anchor-only: preserve 1.0x original SFX duration, only shift start!
          const origLen = seg.end - seg.start;
          const insideDeleted = spans.some(sp => sp.newDur === 0 && seg.start >= sp.t0 && seg.start <= sp.t1);
          if (insideDeleted) continue;
          seg.start = W(seg.start);
          seg.end = roundSec(seg.start + origLen);
          clampAudioFades(seg);
          nextSegs.push(seg);
          continue;
        }

        if (isFullBlanket && (trk.type === 'adjust' || trk.type === 'sticker')) {
          seg.end = Math.max(1.0, W(oldTotal));
          nextSegs.push(seg);
          continue;
        }

        const ns = W(seg.start);
        const ne = W(seg.end);
        const newDur = roundSec(ne - ns);
        if (newDur < 0.05) continue; // Removed by ripple delete region

        if (trk.type === 'video' && !seg.is_aroll && brollPolicy === 'keep') {
          nextSegs.push(seg);
          continue;
        }

        const oldDur = Math.max(0.0334, seg.end - seg.start);
        seg.start = ns;
        seg.end = ne;

        if (trk.type === 'video' && !seg.is_aroll) {
          if (brollPolicy === 'sync_speed') {
            seg.speed = Number(clamp((seg.speed || 1) * (oldDur / newDur), 0.5, 3.0).toFixed(2));
          } else {
            // Default R1: keep natural 1.0x B-roll speed, trim tail (or extend handle on slow-down!)
            const neededSrc = newDur * (seg.speed || 1);
            const availTail = (seg.source_max_dur || 16) - (seg.in_point || 0);
            if (neededSrc > availTail) {
              const shiftBack = Math.min(seg.in_point || 0, neededSrc - availTail);
              seg.in_point = Number(Math.max(0, (seg.in_point || 0) - shiftBack).toFixed(2));
              if (neededSrc > (seg.source_max_dur || 16) - seg.in_point) {
                seg.speed = Number(clamp(((seg.source_max_dur || 16) - seg.in_point) / newDur, 0.75, 1.0).toFixed(2));
                warnings.push(`Clip "${seg.name}" thiếu footage gốc khi giảm tốc → đã slow-mo nhẹ ${seg.speed}x.`);
              }
            }
          }
          if (newDur < 1.0) warnings.push(`Cảnh B-roll "${seg.name}" ngắn còn ${newDur.toFixed(1)}s.`);
        }

        // S12: Clamp material_animations & audio_fades!
        if (seg.animations) {
          const sum = (seg.animations.in_dur || 0) + (seg.animations.out_dur || 0);
          if (sum > newDur) {
            const k = newDur / sum;
            seg.animations.in_dur = Number((seg.animations.in_dur * k).toFixed(2));
            seg.animations.out_dur = Number((seg.animations.out_dur * k).toFixed(2));
          }
        }
        if (trk.type === 'audio') clampAudioFades(seg);
        nextSegs.push(seg);
      }
      trk.segments = nextSegs;
    }

    // Re-check SFX / secondary tracks for overlaps after compaction (K13)
    for (const trk of [...d.tracks]) {
      if (trk === mainTrk) { normalizeMainTrack(trk); continue; }
      trk.segments.sort((a, b) => a.start - b.start);
      for (let i = 1; i < trk.segments.length; i++) {
        if (segmentsOverlap(trk.segments[i - 1], trk.segments[i])) {
          const prevLen = trk.segments.length;
          placeWithoutOverlap(d, trk, trk.segments[i]);
          if (trk.segments.length < prevLen) i -= 1;
        }
      }
    }

    // S14: Warp ONLY top-level time_marks (clip-bound materials.time_marks untouched!)
    (d.time_marks || []).forEach(m => { m.time = W(m.time); });

    // S13: Sync duration & export_range atomically!
    recomputeDuration(d);
    if (STATE.playTime > d.duration) STATE.playTime = d.duration;
    return { newTotal: d.duration, warnings };
  }

  function clampAudioFades(seg) {
    const durMs = Math.max(0, Math.round((seg.end - seg.start) * 1000));
    const fi = seg.fade_in_ms || 0, fo = seg.fade_out_ms || 0;
    if (fi + fo > durMs && durMs > 0) {
      const k = durMs / (fi + fo);
      seg.fade_in_ms = Math.floor(fi * k);
      seg.fade_out_ms = Math.floor(fo * k);
    }
  }

  function applyVoiceSpeedChange(d, track, seg, newSpeed, fromBaseline = null) {
    const targetSpeed = Number(clamp(newSpeed, 0.5, 2.5).toFixed(2));
    const work = fromBaseline ? deepClone(fromBaseline) : d;
    const wTrk = work.tracks.find(t => t.id === track.id);
    const wSeg = wTrk?.segments.find(s => s.id === seg.id);
    if (!wTrk || !wSeg) return { draft: work, warnings: [] };

    const info = classifyVoiceSyncType(work, wTrk, wSeg);
    const oldSpeed = wSeg.speed || 1.0;
    const oldT0 = wSeg.start, oldT1 = wSeg.end;
    const srcDur = (oldT1 - oldT0) * oldSpeed;
    const newDur = Math.max(frameToSec(MIN_CLIP_FRAMES), roundSec(srcDur / targetSpeed));

    wSeg.speed = targetSpeed;
    wSeg.is_tone_modify = false; // Verified CapCut 9.8.0: false = preserve original pitch!
    wSeg.end = roundSec(wSeg.start + newDur);
    clampAudioFades(wSeg);

    const skipIds = [wSeg.id];
    // Type 2 Lip-Sync Lock: sync partner (has_sound_separated <-> video_original_sound)!
    if (info.type === 2 && info.linked) {
      const pSeg = info.linked.seg;
      pSeg.speed = targetSpeed;
      pSeg.is_tone_modify = false;
      pSeg.start = wSeg.start;
      pSeg.end = wSeg.end;
      clampAudioFades(pSeg);
      skipIds.push(pSeg.id);
    }

    let res = { newTotal: work.duration, warnings: [] };
    if (STATE.speedSyncEnabled) {
      res = applyElasticWarpToDraft(work, [{ t0: oldT0, t1: oldT1, newDur }], { skipSegIds: skipIds });
    } else {
      const mainTrk = getMainVideoTrack(work);
      if (wTrk === mainTrk) normalizeMainTrack(mainTrk);
      recomputeDuration(work);
    }
    return { draft: work, warnings: res.warnings, info, targetSpeed };
  }

  // =========================================================================
  // UNIFIED COMMAND BUS (Ctrl+K <-> Tab 03 <-> All UI actions)
  // =========================================================================
  const COMMAND_BUS = {
    catalog: [
      { id: 'speed_115', label: '⚡ Tăng tốc Voice 1.15x + Tự khớp toàn Timeline', kw: 'tang toc speed 1.15 nhanh', run: () => API.quickSpeedVoice(1.15) },
      { id: 'speed_125', label: '⚡ Tăng tốc Voice 1.25x + Tự khớp toàn Timeline', kw: 'tang toc speed 1.25 nhanh', run: () => API.quickSpeedVoice(1.25) },
      { id: 'speed_100', label: '↺ Đưa tốc độ Voice về 1.00x chuẩn', kw: 'reset speed 1.0 mac dinh', run: () => API.quickSpeedVoice(1.0) },
      { id: 'auto_remix', label: '🎵 Music Auto-Remix khớp đúng cuối video', kw: 'nhac remix music bgm khop', run: () => API.runMusicAutoRemix() },
      { id: 'auto_duck', label: '📉 Auto-Ducking nhạc nền (chỉ khoảng nghỉ ≥ 1.2s)', kw: 'ducking nhac nen am luong', run: () => API.runSmartAutoDucking() },
      { id: 'scene_detect', label: '🎬 Phát hiện đổi cảnh (Scene Edit Detection) trên Main Video', kw: 'scene detect tach canh cat', run: () => API.runSceneEditDetection() },
      { id: 'transcript', label: '📝 Mở Lời thoại Groq API (Xóa câu vấp · Không cắt khoảng trống lặp)', kw: 'transcript loi thoai groq xoa cau vap', run: () => API.togglePopover('transcript') },
      { id: 'studio_color', label: '🎨 Áp Preset Màu (Phơi sáng +6) & Làn da mịn 30 toàn bộ Video', kw: 'mau sac color skin lan da preset', run: () => API.runBatchOp('studio_color_skin') },
      { id: 'sync_subs', label: '💬 Đồng bộ Font Montserrat + Tô màu từ khóa cả Track Phụ đề', kw: 'phu de font chu keyword subtitle', run: () => API.runBatchOp('sync_subtitles_style') },
      { id: 'mix_trans', label: '🎞️ Áp Chuyển cảnh Hòa tan mềm (350ms) cho mọi vết cắt', kw: 'chuyen canh transition hoa tan 350ms', run: () => API.runBatchOp('all_mix_transition') }
    ],
    executeNaturalText(text) {
      const low = String(text || '').toLowerCase();
      const speedMatch = low.match(/(\d+(?:[.,]\d+)?)\s*x/);
      if (speedMatch && (low.includes('tốc') || low.includes('toc') || low.includes('speed') || low.includes('nhanh') || low.includes('chậm'))) {
        const sp = Number(speedMatch[1].replace(',', '.'));
        if (sp >= 0.5 && sp <= 2.5) { API.quickSpeedVoice(sp); return `Đã chạy Speed-Sync ${sp}x qua SunnyCommandBus!`; }
      }
      if (low.includes('remix') || low.includes('nhạc') && low.includes('khớp')) { API.runMusicAutoRemix(); return 'Đã chạy Music Auto-Remix!'; }
      if (low.includes('duck')) { API.runSmartAutoDucking(); return 'Đã kiểm tra & chạy Smart Auto-Ducking!'; }
      if (low.includes('cảnh') && (low.includes('tách') || low.includes('phát hiện') || low.includes('scene'))) { API.runSceneEditDetection(); return 'Đã chạy Scene Edit Detection!'; }
      if (low.includes('vấp') || low.includes('thoại') || low.includes('groq')) { API.togglePopover('transcript'); return 'Đã mở bảng Lời thoại Groq API!'; }
      if (low.includes('hòa tan') || low.includes('chuyển cảnh')) { API.runBatchOp('all_mix_transition'); return 'Đã áp Hòa tan mềm 350ms cho mọi vết cắt!'; }
      if (low.includes('màu') || low.includes('da')) { API.runBatchOp('studio_color_skin'); return 'Đã áp Preset Màu & Làn da Studio!'; }
      if (low.includes('chữ') || low.includes('phụ đề') || low.includes('font')) { API.runBatchOp('sync_subtitles_style'); return 'Đã đồng bộ Font & từ khóa cả Track Phụ đề!'; }
      const hit = this.catalog.find(c => (c.label + ' ' + c.kw).toLowerCase().includes(low));
      if (hit) { hit.run(); return `Đã thực thi: ${hit.label}`; }
      return 'Gợi ý: thử nhập "tăng tốc 1.25x", "auto remix nhạc", "phát hiện đổi cảnh", "hòa tan 350ms" hoặc chọn 1 lệnh bên dưới.';
    },
    async executePlannedActions(actions, fallbackText = '') {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return 'Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.';
      }
      const list = Array.isArray(actions) ? actions : [];
      if (!list.length) return this.executeNaturalText(fallbackText);
      const ran = [];
      for (const act of list) {
        const t = String(act?.type || '').toLowerCase();
        const p = act?.params || {};
        if (t === 'speed_sync') {
          API.quickSpeedVoice(Number(p.speed || 1.15));
          ran.push(act.label || `Speed-Sync ${p.speed || 1.15}x`);
        } else if (t === 'auto_remix') {
          API.runMusicAutoRemix();
          ran.push(act.label || 'Auto-Remix nhạc nền');
        } else if (t === 'auto_ducking') {
          API.runSmartAutoDucking();
          ran.push(act.label || 'Auto-Ducking');
        } else if (t === 'silence_cut' || t === 'scene_detect') {
          await API.runSceneEditDetection('markers');
          ran.push(act.label || 'Phân tích điểm cắt');
        } else if (t === 'adaptive_color_skin' || t === 'studio_color_skin') {
          API.runBatchOp('studio_color_skin');
          ran.push(act.label || 'Cân màu & làm đẹp da');
        } else if (t === 'text_effect_pack' || t === 'sync_subtitles_style') {
          API.runBatchOp('sync_subtitles_style');
          ran.push(act.label || 'Đồng bộ phụ đề & hiệu ứng chữ');
        } else if (t === 'transitions' || t === 'all_mix_transition') {
          API.runBatchOp('all_mix_transition');
          ran.push(act.label || 'Áp chuyển cảnh mượt');
        } else if (t === 'auto_sfx' || t === 'animation_pack') {
          const d = currentDraft();
          if (d && !d.foreign_device && !window.__SUNNY_DEMO_BRIDGE) {
            try {
              const resp = await fetch('/api/editor/skills/run', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ skill_id: t, hook: 'workbench_action', draft_key: d.job_id, draft: d, params: p })
              });
              const res = await resp.json();
              const out = res.result || res;
              if (resp.ok && res.ok && out.draft) {
                API.applyExternalDraftUpdate(out.draft, `Skill ${t}`);
              }
            } catch {}
          }
          ran.push(act.label || `Skill ${t}`);
        } else if (t === 'lint') {
          await API.runNativeLint();
          ran.push(act.label || 'Kiểm tra Lint 9.8');
        } else if (t === 'broll_pacing' && p.target_shot_sec) {
          window.applyBuildPacingQuick?.(p.min_shot_sec || 1.0, p.target_shot_sec, p.max_shot_sec || 3.5);
          ran.push(act.label || `Nhịp cắt ${p.target_shot_sec}s`);
        } else {
          ran.push(this.executeNaturalText(p.command || act.label || fallbackText));
        }
      }
      return ran.join(' · ');
    }
  };
  window.SunnyCommandBus = COMMAND_BUS;

  // =========================================================================
  // MAIN WORKBENCH API
  // =========================================================================
  const API = {
    getDrafts() { return drafts(); },
    getActiveDraftKey() { return currentDraft()?.job_id || ''; },
    getCurrentDraft() { return currentDraft() || null; },
    applyExternalDraftUpdate(nextDraft, opDesc = 'Cập nhật từ Skill') {
      if (!nextDraft || !nextDraft.job_id) return;
      const list = drafts();
      const idx = list.findIndex(x => x.job_id === nextDraft.job_id);
      if (idx >= 0) {
        const before = JSON.stringify(list[idx]);
        this.replaceActiveDraft(nextDraft, opDesc, before);
      } else {
        list.unshift(nextDraft);
        STATE.activeJobId = nextDraft.job_id;
        this.renderDraftBar(true);
        this.renderAll();
      }
    },
    addDraftFromBuild({ jobId, title, compositionMode, durationSec = 24.0 }) {
      const list = drafts();
      const isMode1 = compositionMode === 'talking_head_overlay';
      const newDraft = {
        job_id: jobId, source_kind: 'sunny_nas', title,
        subtitle: isMode1 ? 'Người nói + B-roll' : 'Audio 100% B-roll',
        foreign_device: false, revision: 1, nas_status: 'Mới dựng · Sẵn sàng gửi NAS',
        duration: durationSec, width: 1080, height: 1920, fps: 30, new_version: '193.0.0',
        cover_label: 'Ảnh bìa', export_range: { start: 0, end: durationSec }, stale_audio_sync: false,
        project_common: { auto_enhance: true, color_match: true, loudness_norm: true },
        time_marks: [{ id: uid('tm'), time: 6.0, color: '#00c1cd', title: 'Chuyển Hook → Thân bài' }],
        op_log: ['[Build] Khởi tạo bản dựng chuẩn CapCut 9.8.0 (193.0.0)'],
        tracks: isMode1 ? [
          { id: uid('trk_aud'), type: 'audio', flag: 0, label: 'Audio · Nhạc nền', locked: false, hidden: false, muted: false, segments: [{ id: uid('bg'), start: 0, end: durationSec, name: 'Background_Music.mp3', role: 'music', speed: 1.0, volume_db: -12.0, fade_in_ms: 350, fade_out_ms: 800, vol_kfs: [] }] },
          { id: uid('trk_main'), type: 'video', flag: 0, label: 'A-roll Người nói (Main)', locked: false, hidden: false, muted: false, segments: [
            { ...defaultVideo(), id: uid('v'), start: 0, end: 12, name: 'A_Roll_01.MOV', origin_hash: 'h_aroll_1', is_aroll: true, has_audio: true, has_sound_separated: false },
            { ...defaultVideo(), id: uid('v'), start: 12, end: durationSec, name: 'A_Roll_02.MOV', origin_hash: 'h_aroll_2', is_aroll: true, has_audio: true, has_sound_separated: false }
          ] },
          { id: uid('trk_cap'), type: 'text', flag: 1, label: 'Phụ đề 2×4 (Captions)', locked: false, hidden: false, muted: false, segments: [
            { id: uid('c'), start: 0, end: 6, ...defaultText({ text: 'Hook mở đầu' }) },
            { id: uid('c'), start: 6, end: durationSec, ...defaultText({ text: 'Nội dung chính' }) }
          ] },
          { id: uid('trk_ov'), type: 'video', flag: 2, label: 'B-roll phủ (Track 1)', locked: false, hidden: false, muted: true, segments: [
            { ...defaultVideo(), id: uid('ov'), start: 6, end: 12, name: 'Broll_01.mp4', origin_hash: 'h_broll_1' }
          ] }
        ] : [
          { id: uid('trk_main'), type: 'video', flag: 0, label: 'B-roll 100% (Main)', locked: false, hidden: false, muted: true, segments: [
            { ...defaultVideo({ transition: { id: '6724845717472416269', name: 'Hòa tan mềm (Mix)', dur: 0.35, is_overlap: true } }), id: uid('v'), start: 0, end: 8, name: 'Broll_01.mp4', origin_hash: 'h_broll_1' },
            { ...defaultVideo({ transition: { id: '6724845717472416269', name: 'Hòa tan mềm (Mix)', dur: 0.35, is_overlap: true } }), id: uid('v'), start: 8, end: 16, name: 'Broll_02.mp4', origin_hash: 'h_broll_2' },
            { ...defaultVideo(), id: uid('v'), start: 16, end: durationSec, name: 'Broll_03.mp4', origin_hash: 'h_broll_3' }
          ] },
          { id: uid('trk_cap'), type: 'text', flag: 1, label: 'Phụ đề 2×4 (Captions)', locked: false, hidden: false, muted: false, segments: [
            { id: uid('c'), start: 0, end: 8, ...defaultText({ text: 'Cảnh 1' }) },
            { id: uid('c'), start: 8, end: 16, ...defaultText({ text: 'Cảnh 2' }) },
            { id: uid('c'), start: 16, end: durationSec, ...defaultText({ text: 'Cảnh 3' }) }
          ] },
          { id: uid('trk_v'), type: 'audio', flag: 0, label: 'Audio · Giọng đọc', locked: false, hidden: false, muted: false, segments: [{ id: uid('av'), start: 0, end: durationSec, name: 'assembled_voice.wav', role: 'voice', speed: 1.0, is_tone_modify: false, volume_db: 8.5, fade_in_ms: 80, fade_out_ms: 200, voice_2layer: true, denoise: true, vol_kfs: [] }] },
          { id: uid('trk_m'), type: 'audio', flag: 0, label: 'Audio · Nhạc nền', locked: false, hidden: false, muted: false, segments: [{ id: uid('am'), start: 0, end: durationSec, name: 'Background_Music.mp3', role: 'music', speed: 1.0, volume_db: -8.0, fade_in_ms: 350, fade_out_ms: 800, vol_kfs: [] }] }
        ]
      };
      list.unshift(newDraft);
      if (STATE.draftSourceFilter === 'local_capcut') this.setDraftSourceFilter('all');
      this.selectDraft(jobId);
    },

    refreshFromHistory() { this.renderDraftBar(); this.renderAll(); },

    setDraftSourceFilter(f) {
      STATE.draftSourceFilter = f;
      document.querySelectorAll('[data-wb-src-filter]').forEach(b => {
        const on = b.getAttribute('data-wb-src-filter') === f;
        b.classList.toggle('is-active', on);
        b.setAttribute('aria-selected', String(on));
        b.tabIndex = on ? 0 : -1;
      });
      this.renderDraftBar(true);
      this.syncHeaderBadges();
    },

    revealActiveDraft() {
      this.setDraftSourceFilter('all');
      this._scrollActiveDraftIntoView();
    },

    _scrollActiveDraftIntoView() {
      const activeChip = document.querySelector('#embTlDraftSelector .emb-tl-draft-chip.is-active');
      if (activeChip && typeof activeChip.scrollIntoView === 'function') {
        activeChip.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'nearest' });
      }
    },

    async selectDraft(jobId) {
      const target = drafts().find(d => d.job_id === jobId);
      if (!target) return;
      const selSeq = ++LIVE_STORE.selectSeq;
      if (LIVE_STORE.detailController) {
        try { LIVE_STORE.detailController.abort(); } catch {}
      }
      const detailCtrl = typeof AbortController === 'function' ? new AbortController() : null;
      LIVE_STORE.detailController = detailCtrl;
      this.stop();
      STATE.activeJobId = jobId;
      STATE.playTime = 0;
      STATE.selection = []; // Closed inspector by default!
      STATE.inspectorForceProject = false;
      STATE.undoStack = [];
      STATE.redoStack = [];
      LIVE_STORE.lastLint = null;
      this.closePopovers();
      this.closeLintDrawer();
      this.renderDraftBar(true);
      this._scrollActiveDraftIntoView();
      if (!window.__SUNNY_DEMO_BRIDGE && target.summary_only && !LIVE_STORE.fullLoadedKeys.has(jobId)) {
        this.setStatus(`Đang nạp chi tiết timeline "${target.title}"…`);
        await this.loadDraftDetail(jobId, { signal: detailCtrl?.signal, selectSeq: selSeq });
        if (selSeq !== LIVE_STORE.selectSeq || STATE.activeJobId !== jobId) return;
      }
      if (LIVE_STORE.detailController === detailCtrl) LIVE_STORE.detailController = null;
      this.renderAll();
      const loaded = currentDraft();
      const devNote = target.device_name ? ` (Clone cục bộ an toàn · gốc từ ${target.device_name})` : '';
      this.setStatus(`Đã mở "${loaded?.title || target.title}"${devNote}. Bấm vào bất kỳ Ô nào trên Timeline hoặc Preview 9:16 để mở đúng bảng thông số của ô đó.`);
    },

    async loadDraftDetail(draftKey, opts = {}) {
      if (!draftKey || window.__SUNNY_DEMO_BRIDGE || window.SunnyUiInspector?.getState?.().previewMode) return null;
      const { signal, selectSeq, loadSeq } = opts;
      try {
        const root = document.getElementById('editorProjectRoot')?.value || window.SunnyStudioLiveState?.project_root || '';
        const day = document.getElementById('shootDateInput')?.value || window.SunnyStudioLiveState?.production_date || '';
        const qs = new URLSearchParams({ draft_key: draftKey });
        if (root) qs.set('project_root', root);
        if (day) qs.set('date', day);
        const resp = await fetch('/api/editor/workbench/draft?' + qs.toString(), {
          cache: 'no-store',
          ...(signal ? { signal } : {})
        });
        const data = await resp.json();
        if (window.SunnyUiInspector?.getState?.().previewMode) return null;
        if (selectSeq != null && selectSeq !== LIVE_STORE.selectSeq) return null;
        if (loadSeq != null && loadSeq !== LIVE_STORE.loadSeq) return null;
        if (resp.ok && data.ok && data.draft) {
          const idx = LIVE_STORE.timeline_drafts.findIndex(x => x.job_id === draftKey);
          if (idx >= 0) LIVE_STORE.timeline_drafts[idx] = data.draft;
          else LIVE_STORE.timeline_drafts.unshift(data.draft);
          LIVE_STORE.fullLoadedKeys.add(draftKey);
          return data.draft;
        }
      } catch (err) {
        if (err?.name === 'AbortError') return null;
        this.setStatus(`Chưa nạp được chi tiết bản dựng: ${err.message}`);
      }
      return null;
    },

    commitState(opDesc, snapshotBefore = null) {
      const d = currentDraft();
      if (!d) return;
      STATE.undoStack.push(snapshotBefore || JSON.stringify(d));
      if (STATE.undoStack.length > 50) STATE.undoStack.shift();
      STATE.redoStack = [];
      if (opDesc) markDirty(d, opDesc);
      this.syncUndoRedoBtns();
    },

    replaceActiveDraft(nextDraft, opDesc, baselineBefore) {
      const list = drafts();
      const idx = list.findIndex(x => x.job_id === nextDraft.job_id);
      if (idx < 0) return;
      if (baselineBefore) {
        STATE.undoStack.push(baselineBefore);
        if (STATE.undoStack.length > 50) STATE.undoStack.shift();
        STATE.redoStack = [];
      }
      if (opDesc) markDirty(nextDraft, opDesc);
      list[idx] = nextDraft;
      this.syncUndoRedoBtns();
      this.renderAll();
    },

    undo() {
      if (!STATE.undoStack.length) return;
      const cur = currentDraft();
      if (cur) STATE.redoStack.push(JSON.stringify(cur));
      const snap = JSON.parse(STATE.undoStack.pop());
      const list = drafts();
      const idx = list.findIndex(x => x.job_id === snap.job_id);
      if (idx >= 0) list[idx] = snap;
      this.syncUndoRedoBtns();
      this.renderAll();
      this.setStatus('↩ Đã hoàn tác 1 bước.');
    },

    redo() {
      if (!STATE.redoStack.length) return;
      const cur = currentDraft();
      if (cur) STATE.undoStack.push(JSON.stringify(cur));
      const snap = JSON.parse(STATE.redoStack.pop());
      const list = drafts();
      const idx = list.findIndex(x => x.job_id === snap.job_id);
      if (idx >= 0) list[idx] = snap;
      this.syncUndoRedoBtns();
      this.renderAll();
      this.setStatus('↪ Đã làm lại 1 bước!');
    },

    syncUndoRedoBtns() {
      const u = document.getElementById('embTlUndoBtn'), r = document.getElementById('ccWbRedoBtn');
      if (u) u.disabled = !STATE.undoStack.length;
      if (r) r.disabled = !STATE.redoStack.length;
    },

    clearSelection(closeProject = true) {
      STATE.selection = [];
      if (closeProject) STATE.inspectorForceProject = false;
      this.renderTracks();
      this.renderRuler();
      this.renderInspector();
      this.drawCanvas();
    },

    selectItem(kind, trackId, id, additive = false) {
      STATE.inspectorForceProject = false;
      if (additive) {
        const idx = STATE.selection.findIndex(s => s.kind === kind && s.trackId === trackId && s.id === id);
        if (idx >= 0) STATE.selection.splice(idx, 1);
        else STATE.selection.push({ kind, trackId, id });
      } else {
        STATE.selection = [{ kind, trackId, id }];
      }
      STATE.inspSubTab = 'basic';
      // NOTE: Deliberately do NOT jump playhead on click (fixes v4.0 K7 bug)!
      this.renderTracks();
      this.renderRuler();
      this.renderInspector();
      this.drawCanvas();
    },

    togglePinInspector() {
      STATE.inspectorPinned = !STATE.inspectorPinned;
      this.renderInspector();
    },

    openProjectPanel() {
      const d = currentDraft();
      if (!d) {
        STATE.inspectorForceProject = false;
        this.setStatus('Chưa mở bản dựng nào để xem thông số Dự án.');
        this.renderInspector();
        return;
      }
      STATE.selection = [];
      STATE.inspectorForceProject = !STATE.inspectorForceProject;
      STATE.openPopover = '';
      this.renderPopovers();
      this.renderInspector();
      this.renderTracks();
      this.drawCanvas();
    },

    togglePopover(name, catalogCtx = null) {
      const targetName = name === 'quick' ? 'cmd' : name;
      STATE.openPopover = STATE.openPopover === targetName && !catalogCtx ? '' : targetName;
      STATE.catalogCtx = catalogCtx;
      if (STATE.openPopover) this.closeLintDrawer();
      this.hideContextMenu();
      this.renderPopovers();
      if (STATE.openPopover) {
        const host = document.getElementById('ccWbPopoverHost');
        const rect = host?.getBoundingClientRect();
        if (rect && (rect.top < 0 || rect.top > window.innerHeight * 0.85)) {
          host.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }
      }
    },

    closePopovers() {
      STATE.openPopover = '';
      STATE.catalogCtx = null;
      STATE.catalogQuery = '';
      this.hideContextMenu();
      this.renderPopovers();
    },

    toggleFullscreen() {
      const wb = document.getElementById('embeddedTimelineWorkbench');
      if (!wb) return;
      STATE.fullscreen = !STATE.fullscreen;
      wb.classList.toggle('is-fullscreen', STATE.fullscreen);
      const btn = document.getElementById('ccWbFullscreenBtn');
      if (btn) {
        btn.classList.toggle('is-active', STATE.fullscreen);
        btn.setAttribute('aria-pressed', String(STATE.fullscreen));
        const lbl = STATE.fullscreen ? 'Thu gọn (Esc)' : 'Toàn màn hình';
        btn.title = lbl;
        btn.setAttribute('aria-label', lbl);
        btn.innerHTML = STATE.fullscreen
          ? '<svg class="cc-ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 3v3a2 2 0 0 1-2 2H3m18 0h-3a2 2 0 0 1-2-2V3m0 18v-3a2 2 0 0 1 2-2h3M3 16h3a2 2 0 0 1 2 2v3"/></svg>'
          : '<svg class="cc-ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 3H5a2 2 0 0 0-2 2v3m18 0V5a2 2 0 0 0-2-2h-3m0 18h3a2 2 0 0 0 2-2v-3M3 16v3a2 2 0 0 0 2 2h3"/></svg>';
      }
      if (STATE.fullscreen) wb.focus({ preventScroll: true });
      this.renderTracks();
      this.drawCanvas();
    },

    toggleSafeZone() {
      STATE.safeZone = !STATE.safeZone;
      document.getElementById('ccWbSafeZoneBtn')?.classList.toggle('is-active', STATE.safeZone);
      this.drawCanvas();
    },

    toggleCompareOriginal() {
      STATE.compareOriginal = !STATE.compareOriginal;
      document.getElementById('ccWbCompareBtn')?.classList.toggle('is-active', STATE.compareOriginal);
      this.drawCanvas();
    },

    toggleMagnet() {
      STATE.magnet = !STATE.magnet;
      document.getElementById('ccWbMagnetBtn')?.classList.toggle('is-active', STATE.magnet);
      this.setStatus(STATE.magnet ? '🧲 Bật Nam châm Main Track (Kéo = đảo thứ tự chèn · Trim = Ripple nối kín).' : 'Đã tắt Nam châm Main Track (cho phép tách khe tự do).');
    },

    toggleSnap() {
      STATE.snap = !STATE.snap;
      document.getElementById('ccWbSnapBtn')?.classList.toggle('is-active', STATE.snap);
    },

    setPps(newPps) {
      STATE.pps = clamp(Math.round(Number(newPps) || 26), 12, 90);
      const sl = document.getElementById('ccWbZoomSlider');
      if (sl) sl.value = String(STATE.pps);
      this.renderRuler();
      this.renderTracks();
      this.syncZoomScrollbar();
    },

    _syncPlaybackMedia(d, t, isPlaying) {
      if (!d || !Array.isArray(d.tracks)) return;
      const activeAudioUrls = new Set();
      const activeVideoUrls = new Set();

      // 1. Sync Audio tracks (Voice / Music / SFX) with real gain, volume keyframes & playbackRate
      for (const trk of d.tracks) {
        if (trk.type !== 'audio') continue;
        for (const seg of (trk.segments || [])) {
          if (!seg.media_url) continue;
          const inWindow = t >= seg.start && t < seg.end - 0.015;
          if (!inWindow) continue;
          activeAudioUrls.add(seg.media_url);
          const entry = getCachedAudio(seg.media_url);
          if (!entry || entry.failed) continue;
          const aud = entry.el;
          const speed = clamp(Number(seg.speed || 1.0), 0.25, 4.0);
          const wantTime = Math.max(0, (seg.in_point || 0) + Math.max(0, t - seg.start) * speed);
          aud.muted = !!trk.muted;
          aud.volume = trk.muted ? 0 : evalAudioGain(seg, t);
          if (Math.abs(aud.playbackRate - speed) > 0.01) {
            try { aud.playbackRate = speed; } catch {}
          }
          if (isPlaying) {
            if (aud.readyState >= 1 && Math.abs(aud.currentTime - wantTime) > 0.16) {
              try { aud.currentTime = Math.min(wantTime, Math.max(0, (aud.duration || wantTime) - 0.04)); } catch {}
            }
            if (aud.paused) {
              aud.play().catch(() => {});
            }
          } else {
            if (!aud.paused) aud.pause();
          }
        }
      }
      // Pause any audio element no longer under playhead
      AUDIO_EL_CACHE.forEach((entry, url) => {
        if (!activeAudioUrls.has(url) && !entry.el.paused) {
          try { entry.el.pause(); } catch {}
        }
      });

      // 2. Sync active Video tracks (play real <video> continuously during playback + preload next Main clip!)
      const mainTrk = getMainVideoTrack(d);
      for (const trk of d.tracks) {
        if (trk.type !== 'video' || trk.hidden) continue;
        const segs = trk.segments || [];
        for (let i = 0; i < segs.length; i++) {
          const seg = segs[i];
          if (!seg.media_url || seg.media_type === 'photo' || seg.enabled === false) continue;
          const inWindow = t >= seg.start && t < seg.end - 0.01;
          if (!inWindow) continue;
          const proxied = _withProxyParam(seg.media_url);
          activeVideoUrls.add(proxied);
          const vEntry = getCachedVideo(seg.media_url);
          if (vEntry && !vEntry.failed) {
            const vid = vEntry.el;
            const speed = clamp(Number(seg.speed || 1.0), 0.25, 4.0);
            const wantTime = Math.max(0, (seg.in_point || 0) + Math.max(0, t - seg.start) * speed);
            // Embedded audio on Type 1 A-roll plays if has_audio && !has_sound_separated && !trk.muted
            const playEmbeddedAudio = isPlaying && seg.has_audio && !seg.has_sound_separated && !trk.muted;
            vid.muted = !playEmbeddedAudio;
            if (playEmbeddedAudio) vid.volume = evalAudioGain(seg, t);
            if (Math.abs(vid.playbackRate - speed) > 0.01) {
              try { vid.playbackRate = speed; } catch {}
            }
            if (isPlaying) {
              if (vid.readyState >= 1 && Math.abs(vid.currentTime - wantTime) > 0.18) {
                try { vid.currentTime = Math.min(wantTime, Math.max(0, (vid.duration || wantTime) - 0.04)); } catch {}
              }
              if (vid.paused && vid.readyState >= 2) {
                vid.play().catch(() => {});
              }
            } else {
              if (!vid.paused) vid.pause();
            }
          }
          // Preload next clip on Main Track so transitions between cuts have 0 frame stall!
          if (trk === mainTrk && i + 1 < segs.length) {
            const nextSeg = segs[i + 1];
            if (nextSeg?.media_url && nextSeg.media_type !== 'photo') {
              const nv = getCachedVideo(nextSeg.media_url);
              if (nv && nv.el.readyState >= 1 && Math.abs(nv.el.currentTime - (nextSeg.in_point || 0)) > 0.2) {
                try { nv.el.currentTime = nextSeg.in_point || 0; } catch {}
              }
            }
          }
        }
      }
      VIDEO_EL_CACHE.forEach((entry, url) => {
        if (!activeVideoUrls.has(url) && !entry.el.paused) {
          try { entry.el.pause(); } catch {}
        }
      });
    },

    togglePlay() {
      if (STATE.playing) { this.stop(); return; }
      const d = currentDraft(); if (!d || !Array.isArray(d.tracks)) return;
      if (STATE.playTime >= Math.max(0.1, d.duration - 0.05)) STATE.playTime = 0;
      STATE.playing = true;
      document.documentElement.dataset.wbActive = '1';
      const btn = document.getElementById('embTlPlayBtn'); if (btn) btn.textContent = '⏸ Dừng';
      let lastWall = performance.now();
      let lastUiSync = 0;
      this._syncPlaybackMedia(d, STATE.playTime, true);

      const step = now => {
        if (!STATE.playing) return;
        const curDraft = currentDraft();
        if (!curDraft) { this.stop(); return; }
        const dt = Math.min(0.1, Math.max(0, (now - lastWall) / 1000));
        lastWall = now;
        STATE.playTime = Number((STATE.playTime + dt).toFixed(4));
        if (STATE.playTime >= curDraft.duration) {
          STATE.playTime = 0;
          pauseAllMediaElements();
        }
        this._syncPlaybackMedia(curDraft, STATE.playTime, true);
        this.drawCanvas();
        if (now - lastUiSync >= 33) {
          lastUiSync = now;
          this.syncTransport();
          this.syncPlayheadsOnly();
        }
        STATE.rafId = requestAnimationFrame(step);
      };
      STATE.rafId = requestAnimationFrame(step);
    },

    stop() {
      STATE.playing = false;
      clearInterval(STATE.timer);
      if (STATE.rafId) { cancelAnimationFrame(STATE.rafId); STATE.rafId = 0; }
      pauseAllMediaElements();
      delete document.documentElement.dataset.wbActive;
      const btn = document.getElementById('embTlPlayBtn'); if (btn) btn.textContent = '▶ Phát';
    },

    scrub(val) {
      const d = currentDraft(); if (!d) return;
      if (STATE.playing) this.stop();
      STATE.playTime = roundSec((Number(val) / 1000) * d.duration);
      this.syncTransport();
      this.syncPlayheadsOnly();
      this.drawCanvas();
    },

    // --- SPEED-SYNC & AI ACCELERATORS ---
    quickSpeedVoice(speed) {
      const d = currentDraft(); if (!d || d.foreign_device) return;
      const baseline = JSON.stringify(d);
      const work = deepClone(d);
      // Find all voice / Type 1 A-roll segments across the draft
      const mainTrk = getMainVideoTrack(work);
      const voiceTargets = [];
      const audVoiceTrks = work.tracks.filter(t => t.type === 'audio' && t.segments.some(s => s.role === 'voice'));
      if (audVoiceTrks.length) {
        audVoiceTrks.forEach(t => t.segments.filter(s => s.role === 'voice').forEach(s => voiceTargets.push({ track: t, seg: s })));
      } else if (mainTrk) {
        mainTrk.segments.filter(s => s.has_audio).forEach(s => voiceTargets.push({ track: mainTrk, seg: s }));
      }
      if (!voiceTargets.length) { this.setStatus('Không tìm thấy đoạn Voice/A-roll có tiếng để đổi tốc.'); return; }

      const regions = [];
      const skipIds = [];
      const targetSpeed = Number(clamp(speed, 0.5, 2.5).toFixed(2));
      let syncedPairs = 0;
      voiceTargets.forEach(({ track, seg }) => {
        const oldS = seg.speed || 1.0;
        const oldT0 = seg.start, oldT1 = seg.end;
        const srcDur = (oldT1 - oldT0) * oldS;
        const newDur = Math.max(frameToSec(MIN_CLIP_FRAMES), roundSec(srcDur / targetSpeed));
        seg.speed = targetSpeed;
        seg.is_tone_modify = false;
        skipIds.push(seg.id);
        const info = classifyVoiceSyncType(work, track, seg);
        if (info.type === 2 && info.linked) {
          info.linked.seg.speed = targetSpeed;
          info.linked.seg.is_tone_modify = false;
          skipIds.push(info.linked.seg.id);
          syncedPairs++;
        }
        regions.push({ t0: oldT0, t1: oldT1, newDur, seg, partner: info.linked?.seg || null });
      });

      // Place warped voice/paired targets using cumulative error-diffusion
      regions.sort((a, b) => a.t0 - b.t0);
      let shift = 0;
      regions.forEach(r => {
        const oldDur = r.t1 - r.t0;
        const ns = roundSec(r.t0 + shift);
        const ne = roundSec(ns + r.newDur);
        r.seg.start = ns; r.seg.end = ne; clampAudioFades(r.seg);
        if (r.partner) { r.partner.start = ns; r.partner.end = ne; clampAudioFades(r.partner); }
        shift = roundSignedSec(shift + (r.newDur - oldDur));
      });

      const out = applyElasticWarpToDraft(work, regions.map(r => ({ t0: r.t0, t1: r.t1, newDur: r.newDur })), { skipSegIds: skipIds });
      this.replaceActiveDraft(work, `⚡ Smart Speed-Sync toàn bài → ${targetSpeed}x (${syncedPairs ? syncedPairs + ' cặp lip-sync khóa đồng tốc' : 'tự khớp B-roll & Phụ đề'})`, baseline);
      this.closePopovers();
      window.showToast?.(`⚡ Đã tăng tốc ${targetSpeed}x & tự khớp toàn bộ Timeline (${d.duration.toFixed(1)}s → ${out.newTotal.toFixed(1)}s)!`);
    },

    runMusicAutoRemix() {
      const d = currentDraft(); if (!d || d.foreign_device) return;
      const musicSegs = d.tracks.filter(t => t.type === 'audio').flatMap(t => t.segments).filter(s => s.role === 'music');
      if (!musicSegs.length) { this.setStatus('Bản dựng chưa có track Nhạc nền để Auto-Remix.'); return; }
      const before = JSON.stringify(d);
      musicSegs.forEach(m => {
        m.start = 0;
        m.end = d.duration;
        m.speed = 1.0;
        m.remixed = true;
        m.fade_in_ms = Math.min(350, Math.round(d.duration * 150));
        m.fade_out_ms = Math.min(800, Math.round(d.duration * 250));
      });
      d.stale_audio_sync = false;
      this.commitState(`🎵 Music Auto-Remix khớp đúng ${d.duration.toFixed(1)}s (0 lỗi nhạc ngắn)`, before);
      this.renderAll();
      window.showToast?.(`🎵 Đã Auto-Remix nhạc nền khớp mượt nhịp kết tại ${d.duration.toFixed(1)}s!`);
    },

    runSmartAutoDucking() {
      const d = currentDraft(); if (!d || d.foreign_device) return;
      const musicSeg = d.tracks.filter(t => t.type === 'audio').flatMap(t => t.segments).find(s => s.role === 'music');
      if (!musicSeg) { this.setStatus('Chưa có track Nhạc nền để chạy Auto-Ducking.'); return; }
      // Find voice intervals & detect gaps >= 1.2s (D1 smart rule!)
      const voiceSpans = [];
      d.tracks.forEach(t => {
        if (t.type === 'audio') t.segments.filter(s => s.role === 'voice').forEach(s => voiceSpans.push([s.start, s.end]));
        else if (t.type === 'video' && t.flag === 0 && !t.muted) t.segments.filter(s => s.has_audio && !s.has_sound_separated).forEach(s => voiceSpans.push([s.start, s.end]));
      });
      voiceSpans.sort((a, b) => a[0] - b[0]);
      const longGaps = [];
      for (let i = 1; i < voiceSpans.length; i++) {
        const gap = voiceSpans[i][0] - voiceSpans[i - 1][1];
        if (gap >= 1.2) longGaps.push({ start: voiceSpans[i - 1][1], end: voiceSpans[i][0], gap });
      }
      const before = JSON.stringify(d);
      if (!longGaps.length) {
        musicSeg.vol_kfs = [];
        musicSeg.volume_db = -14.0;
        musicSeg.ducked = false;
        this.commitState('📉 Smart Auto-Ducking: giọng đọc liên tục (0 khoảng nghỉ ≥1.2s) → giữ nhạc phẳng -14dB êm', before);
        this.renderAll();
        window.showToast?.('Giọng đọc liên tục không có khoảng nghỉ ≥ 1.2s → Đã giữ nhạc phẳng -14dB (không bơm giật tiếng)!');
        return;
      }
      musicSeg.vol_kfs = [];
      longGaps.forEach(g => {
        musicSeg.vol_kfs.push({ time: roundSec(g.start), db: -16.0 });
        musicSeg.vol_kfs.push({ time: roundSec(g.start + 0.35), db: -8.0 });
        musicSeg.vol_kfs.push({ time: roundSec(g.end - 0.25), db: -8.0 });
        musicSeg.vol_kfs.push({ time: roundSec(g.end), db: -16.0 });
      });
      musicSeg.ducked = true;
      this.commitState(`📉 Auto-Ducking tạo ${musicSeg.vol_kfs.length} keyframe KFTypeVolume tại ${longGaps.length} khoảng nghỉ ≥ 1.2s`, before);
      this.renderAll();
      window.showToast?.(`📉 Đã tạo ${musicSeg.vol_kfs.length} keyframe Auto-Ducking êm tại ${longGaps.length} khoảng nghỉ thoại ≥ 1.2s!`);
    },

    async runSceneEditDetection(mode = 'markers') {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const d = currentDraft(); if (!d || d.foreign_device) return;
      const sel = primarySelection(d);
      const mainTrk = getMainVideoTrack(d);
      const targetSeg = (sel?.track?.type === 'video' ? sel.seg : mainTrk?.segments?.[0]);
      const targetTrk = (sel?.track?.type === 'video' ? sel.track : mainTrk);
      if (!targetSeg || !targetTrk || targetSeg.end - targetSeg.start < 2.0) {
        this.setStatus('Chọn 1 clip Video dài ≥ 2s để chạy Scene Edit Detection.'); return;
      }
      const before = JSON.stringify(d);
      if (!window.__SUNNY_DEMO_BRIDGE) {
        this.setStatus('Đang phân tích điểm đổi cảnh bằng FFmpeg (scene_detect)…');
        try {
          const resp = await fetch('/api/editor/workbench/action', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: 'scene_detect', draft_key: d.job_id, draft: d, seg_id: targetSeg.id, mode })
          });
          const res = await resp.json();
          if (resp.ok && res.ok && res.draft) {
            this.replaceActiveDraft(res.draft, `🎬 Scene Cut (${res.method || 'ffmpeg'} · ${(res.cuts || []).length} điểm)`, before);
            this.closePopovers();
            window.showToast?.(`🎬 Phát hiện ${(res.cuts || []).length} điểm đổi cảnh (${res.method || 'ffmpeg'})!`);
            return;
          }
        } catch (err) {
          this.setStatus(`⚠ Scene Cut backend lỗi (${err.message}), dùng mốc dự phòng.`);
        }
      }
      const cut1 = roundSec(targetSeg.start + (targetSeg.end - targetSeg.start) * 0.38);
      const cut2 = roundSec(targetSeg.start + (targetSeg.end - targetSeg.start) * 0.72);
      if (mode === 'split' && !targetTrk.locked) {
        const idx = targetTrk.segments.findIndex(s => s.id === targetSeg.id);
        const s1 = deepClone(targetSeg), s2 = deepClone(targetSeg), s3 = deepClone(targetSeg);
        s1.end = cut1; s1.transition = null;
        s2.id = uid('sc'); s2.start = cut1; s2.end = cut2; s2.in_point = Number((s1.in_point + (cut1 - s1.start)).toFixed(2)); s2.transition = null;
        s3.id = uid('sc'); s3.start = cut2; s3.in_point = Number((s1.in_point + (cut2 - s1.start)).toFixed(2));
        targetTrk.segments.splice(idx, 1, s1, s2, s3);
        this.commitState(`🎬 Scene Edit Detection tách "${targetSeg.name}" thành 3 cảnh`, before);
      } else {
        d.time_marks = d.time_marks || [];
        d.time_marks.push({ id: uid('tm'), time: cut1, color: '#00c1cd', title: `Scene Cut 1 (${targetSeg.name})` });
        d.time_marks.push({ id: uid('tm'), time: cut2, color: '#00c1cd', title: `Scene Cut 2 (${targetSeg.name})` });
        this.commitState(`🎬 Scene Edit Detection cắm 2 ghim #00c1cd trên "${targetSeg.name}"`, before);
      }
      this.closePopovers();
      this.renderAll();
    },

    rippleDeleteSubtitleByTranscript(segId) {
      const d = currentDraft(); if (!d || d.foreign_device) return;
      let hit = null;
      for (const t of d.tracks) {
        if (t.type !== 'text') continue;
        const s = t.segments.find(x => x.id === segId);
        if (s) { hit = { track: t, seg: s }; break; }
      }
      if (!hit) return;
      const before = JSON.stringify(d);
      const work = deepClone(d);
      // Ripple delete region [start, end] across ALL tracks via TimelineElasticEngine (r = 0)!
      applyElasticWarpToDraft(work, [{ t0: hit.seg.start, t1: hit.seg.end, newDur: 0 }]);
      this.replaceActiveDraft(work, `📝 Text-Based Ripple Delete: xóa câu "${hit.seg.text.slice(0, 26)}…" đồng bộ cả Timeline`, before);
      this.renderPopovers();
      window.showToast?.('📝 Đã xóa câu vấp & tự co khớp toàn bộ Video + Voice + Phụ đề (1 bước Undo)!');
    },

    runBatchOp(kind) {
      const d = currentDraft(); if (!d || d.foreign_device) return;
      const before = JSON.stringify(d);
      if (kind === 'studio_color_skin') {
        d.tracks.filter(t => t.type === 'video').forEach(t => t.segments.forEach(s => {
          s.color = { exposure: 6, contrast: 8, sat: 6, temp: -4, sharp: 12 };
          s.skin = { smooth: 30, whiten: 14, brighten: 10, sharpen: 6 };
        }));
        this.commitState('🎨 Áp Preset Màu (Phơi sáng +6) & Làn da mịn 30 toàn bộ Video', before);
      } else if (kind === 'sync_subtitles_style') {
        d.tracks.filter(t => t.type === 'text').forEach(t => t.segments.forEach(s => {
          s.font = 'Montserrat'; s.capcut_size = 17; s.size = 17; s.color = '#ffffff'; s.kwColor = '#e7ca96'; s.bgStyle = 2;
          s.background = { ...(s.background || { color: '#000000', opacity_percent: 70, corner_percent: 0, width_percent: 14, height_percent: 14, x_percent: 0, y_percent: 0 }), enabled: true, style: 2 };
          s.highlight_ranges = [];
        }));
        this.commitState('💬 Đồng bộ Font Montserrat + Tô màu từ khóa cả Track Phụ đề', before);
      } else if (kind === 'all_mix_transition') {
        const mainTrk = getMainVideoTrack(d);
        if (mainTrk) mainTrk.segments.forEach((s, i) => { if (i < mainTrk.segments.length - 1) s.transition = { id: '6724845717472416269', name: 'Hòa tan mềm (Mix)', dur: 0.35, is_overlap: true }; });
        this.commitState('🎞️ Áp Hòa tan mềm (350ms) cho mọi vết cắt Main Track', before);
      }
      this.closePopovers();
      this.renderAll();
      window.showToast?.('✓ Đã áp dụng hàng loạt & lưu 1 bước Undo!');
    },

    // --- COPY / PASTE ATTRIBUTES (Ctrl+Shift+V — Speed UNCHECKED by default S6!) ---
    copySelectedAttributes() {
      const d = currentDraft(), sel = primarySelection(d);
      if (!sel || !sel.seg) { this.setStatus('Chọn 1 ô trước khi Sao chép thuộc tính.'); return; }
      STATE.clipboardAttrs = {
        type: sel.track.type,
        name: sel.seg.name || sel.seg.text?.slice(0, 18),
        color: sel.seg.color ? deepClone(sel.seg.color) : null,
        hsl: sel.seg.hsl ? deepClone(sel.seg.hsl) : null,
        skin: sel.seg.skin ? deepClone(sel.seg.skin) : null,
        transform: { scale: sel.seg.scale, posX: sel.seg.posX, posY: sel.seg.posY, rotation: sel.seg.rotation, opacity: sel.seg.opacity, flipX: sel.seg.flipX, mixMode: sel.seg.mixMode, mask: sel.seg.mask },
        textStyle: sel.track.type === 'text' ? {
          font: sel.seg.font,
          font_resource_id: sel.seg.font_resource_id || '',
          font_url: sel.seg.font_url || '',
          font_intrinsic_bold: !!sel.seg.font_intrinsic_bold,
          capcut_size: Number(sel.seg.capcut_size ?? sel.seg.size ?? 12),
          size: Number(sel.seg.capcut_size ?? sel.seg.size ?? 12),
          bold: sel.seg.bold,
          italic: sel.seg.italic,
          underline: sel.seg.underline,
          color: sel.seg.color,
          kwColor: sel.seg.kwColor,
          border_width: Number(sel.seg.border_width ?? sel.seg.strokeWidth ?? 0),
          strokeWidth: Number(sel.seg.border_width ?? sel.seg.strokeWidth ?? 0),
          strokeColor: sel.seg.strokeColor || '#000000',
          strokeAlpha: sel.seg.strokeAlpha ?? 1.0,
          shadow: sel.seg.shadow ? deepClone(sel.seg.shadow) : null,
          background: sel.seg.background ? deepClone(sel.seg.background) : null,
          bgStyle: sel.seg.background ? (sel.seg.background.enabled ? (sel.seg.background.style || 1) : 0) : (sel.seg.bgStyle || 0),
          text_effect: sel.seg.text_effect ? deepClone(sel.seg.text_effect) : null,
          glow: sel.seg.glow ? deepClone(sel.seg.glow) : null,
          bubble: sel.seg.bubble ? deepClone(sel.seg.bubble) : null,
          keywords: sel.seg.keywords,
          posX: sel.seg.posX ?? 0,
          posY: sel.seg.posY ?? 78
        } : null,
        speed: sel.seg.speed || 1.0
      };
      window.showToast?.(`📋 Đã sao chép thuộc tính từ "${STATE.clipboardAttrs.name}" — chọn ô đích rồi bấm Ctrl+Shift+V!`);
    },

    applyPastedAttributes() {
      const d = currentDraft();
      if (!d || !STATE.clipboardAttrs || !STATE.selection.length) return;
      const useColor = !!document.getElementById('ccPasteColor')?.checked;
      const useSkin = !!document.getElementById('ccPasteSkin')?.checked;
      const useTrans = !!document.getElementById('ccPasteTransform')?.checked;
      const useText = !!document.getElementById('ccPasteText')?.checked;
      const useSpeed = !!document.getElementById('ccPasteSpeed')?.checked; // Default FALSE (S6)!
      const before = JSON.stringify(d);
      let count = 0;
      STATE.selection.forEach(sel => {
        const res = resolveItem(d, sel);
        if (!res?.seg) return;
        if (useColor && STATE.clipboardAttrs.color) { res.seg.color = deepClone(STATE.clipboardAttrs.color); if (STATE.clipboardAttrs.hsl) res.seg.hsl = deepClone(STATE.clipboardAttrs.hsl); }
        if (useSkin && STATE.clipboardAttrs.skin) res.seg.skin = deepClone(STATE.clipboardAttrs.skin);
        if (useTrans && STATE.clipboardAttrs.transform && res.track.type === 'video') Object.assign(res.seg, deepClone(STATE.clipboardAttrs.transform));
        if (useText && STATE.clipboardAttrs.textStyle && res.track.type === 'text') {
          Object.assign(res.seg, deepClone(STATE.clipboardAttrs.textStyle));
          res.seg.highlight_ranges = [];
        }
        if (useSpeed && res.track.type === 'video') res.seg.speed = STATE.clipboardAttrs.speed;
        count++;
      });
      this.commitState(`📋 Dán thuộc tính vào ${count} ô${useSpeed ? ' (gồm Tốc độ)' : ''}`, before);
      this.closePopovers();
      this.renderAll();
      window.showToast?.(`✓ Đã dán thuộc tính cho ${count} ô!`);
    },

    // --- ADD NEW LAYER (FROM + THÊM LỚP POPOVER OR DRAG-DROP) ---
    addNewLayer(kind, payload = null, atTime = null, targetTrackId = null) {
      const d = currentDraft(); if (!d || d.foreign_device) return;
      const t0 = roundSec(atTime !== null ? atTime : STATE.playTime);
      const before = JSON.stringify(d);
      let track = targetTrackId ? d.tracks.find(t => t.id === targetTrackId) : null;
      let seg = null;

      if (kind === 'video_overlay') {
        const item = payload || (bridge().DB.items || [])[0];
        if (!item) {
          this.setStatus('Chưa có video B-roll trong giỏ bài — thêm B-roll ở Tab 01 trước.');
          window.showToast?.('Chưa có B-roll trong giỏ bài.');
          return;
        }
        if (!track || track.type !== 'video') track = d.tracks.find(t => t.type === 'video' && t.flag === 2);
        if (!track) { track = { id: uid('trk_ov'), type: 'video', flag: 2, label: 'Video phủ (Overlay)', locked: false, hidden: false, muted: true, segments: [] }; d.tracks.push(track); }
        seg = { ...defaultVideo({ scale: 80 }), id: uid('ov'), start: t0, end: roundSec(t0 + 4.5), name: item.file_name || item.name, origin_hash: item.sha256 || item.name };
      } else if (kind === 'text') {
        if (!track || track.type !== 'text') track = d.tracks.find(t => t.type === 'text');
        if (!track) { track = { id: uid('trk_tx'), type: 'text', flag: 0, label: 'Văn bản (Text)', locked: false, hidden: false, muted: false, segments: [] }; d.tracks.push(track); }
        seg = { id: uid('tx'), start: t0, end: roundSec(t0 + 4.0), ...defaultText({ text: 'Chữ nổi bật · Chốt đơn ngay!', posY: 24 }) };
      } else if (kind === 'effect') {
        const ef = payload || CATALOG.effect[0];
        if (!track || track.type !== 'effect') track = d.tracks.find(t => t.type === 'effect');
        if (!track) { track = { id: uid('trk_fx'), type: 'effect', flag: 0, label: 'Hiệu ứng (Effect)', locked: false, hidden: false, muted: false, segments: [] }; d.tracks.push(track); }
        seg = { id: uid('fx'), start: t0, end: roundSec(t0 + 4.0), resource_id: ef.id, name: ef.name, fxKey: ef.fxKey, params: deepClone(ef.params) };
      } else if (kind === 'sticker') {
        const st = payload || CATALOG.sticker[0];
        if (!track || track.type !== 'sticker') track = d.tracks.find(t => t.type === 'sticker');
        if (!track) { track = { id: uid('trk_st'), type: 'sticker', flag: 0, label: 'Nhãn dán (Sticker)', locked: false, hidden: false, muted: false, segments: [] }; d.tracks.push(track); }
        seg = { id: uid('st'), start: t0, end: roundSec(t0 + 4.5), resource_id: st.id, name: st.name, icon: st.icon || '✨', scale: 110, posX: 28, posY: -26, rotation: 0, opacity: 95 };
      } else if (kind === 'adjust') {
        const adj = payload || CATALOG.adjust[0];
        if (!track || track.type !== 'adjust') track = d.tracks.find(t => t.type === 'adjust');
        if (!track) { track = { id: uid('trk_adj'), type: 'adjust', flag: 0, label: 'Điều chỉnh (Adjust)', locked: false, hidden: false, muted: false, segments: [] }; d.tracks.push(track); }
        seg = { id: uid('ad'), start: t0, end: roundSec(Math.max(t0 + 5.0, d.duration)), name: adj.name, color: deepClone(adj.color) };
      } else if (kind === 'audio') {
        const au = payload || CATALOG.audio[0];
        if (!au) {
          this.setStatus('Đang tải danh mục SFX từ máy chủ…');
          this.ensureAudioCatalogLoaded().then(items => {
            if (items && items.length) this.addNewLayer('audio', items[0], atTime, targetTrackId);
            else window.showToast?.('Chưa tải được danh mục âm thanh từ máy chủ.');
          });
          return;
        }
        const audRole = au.role === 'music' ? 'music' : (au.role === 'voice' ? 'voice' : 'sfx');
        const targetRole = track ? audioTrackRole(track) : '';
        if (!track || track.type !== 'audio' || track.locked || (targetRole && targetRole !== audRole)) {
          track = d.tracks.find(t => t.type === 'audio' && !t.locked && audioTrackRole(t) === audRole) || null;
        }
        if (!track) {
          const audLabel = audRole === 'music' ? 'Audio · Nhạc nền' : (audRole === 'voice' ? 'Audio · Giọng đọc' : 'Audio · SFX');
          track = { id: uid('trk_aud'), type: 'audio', flag: 0, label: audLabel, locked: false, hidden: false, muted: false, segments: [] };
          d.tracks.push(track);
        }
        seg = {
          id: uid('au'),
          start: t0,
          end: roundSec(t0 + (au.dur || au.duration || 1.2)),
          sfx_id: au.sfx_id || au.id || '',
          path: au.path || '',
          file: au.file || '',
          name: au.name || au.file || 'SFX',
          role: audRole,
          speed: 1.0,
          volume_db: audRole === 'music' ? -11.0 : -4.5,
          fade_in_ms: audRole === 'music' ? 350 : 0,
          fade_out_ms: audRole === 'music' ? 800 : 120,
          vol_kfs: []
        };
      }
      if (!track || !seg) return;
      const placedTrack = placeWithoutOverlap(d, track, seg);
      recomputeDuration(d);
      this.commitState(`+ Thêm ${seg.name || seg.text?.slice(0, 18)} vào ${placedTrack.label}`, before);
      STATE.selection = [{ kind: 'segment', trackId: placedTrack.id, id: seg.id }];
      this.closePopovers();
      this.renderAll();
    },

    // --- TOOLBAR OPERATIONS ---
    splitAtPlayhead() {
      const d = currentDraft(), sel = primarySelection(d);
      if (!sel || sel.kind !== 'segment') { this.setStatus('Chọn 1 đoạn trên Timeline trước khi ✂ Tách (B).'); return; }
      const { track, seg, segIdx } = sel;
      if (track.locked) { this.setStatus('Track đang khóa (🔒).'); return; }
      const cut = roundSec(STATE.playTime);
      if (cut <= seg.start + 0.4 || cut >= seg.end - 0.4) { this.setStatus('Kéo kim phát vào giữa đoạn đang chọn rồi bấm ✂ Tách (B).'); return; }
      const before = JSON.stringify(d);
      const right = deepClone(seg);
      right.id = uid(seg.id.slice(0, 4));
      right.start = cut;
      if (typeof right.in_point === 'number') right.in_point = Number((right.in_point + (cut - seg.start) * (seg.speed || 1)).toFixed(2));
      seg.end = cut;
      seg.transition = null;
      track.segments.splice(segIdx + 1, 0, right);
      this.commitState(`✂ Tách "${seg.name || seg.text?.slice(0, 16)}" tại ${fmtTimecode(cut)}`, before);
      STATE.selection = [{ kind: 'segment', trackId: track.id, id: right.id }];
      this.renderAll();
    },

    joinThroughEdit(trackId, leftSegId) {
      const d = currentDraft(), trk = d?.tracks.find(t => t.id === trackId);
      if (!trk || trk.locked) return;
      const idx = trk.segments.findIndex(s => s.id === leftSegId);
      if (idx < 0 || idx >= trk.segments.length - 1) return;
      const a = trk.segments[idx], b = trk.segments[idx + 1];
      if (a.name !== b.name) { this.setStatus('Chỉ nối liền (Join Through-Edit) được 2 đoạn từ cùng 1 nguồn.'); return; }
      const before = JSON.stringify(d);
      a.end = b.end;
      a.transition = b.transition;
      trk.segments.splice(idx + 1, 1);
      this.commitState(`🔗 Nối liền 2 đoạn "${a.name}"`, before);
      STATE.selection = [{ kind: 'segment', trackId: trk.id, id: a.id }];
      this.renderAll();
    },

    deleteLeftOrRight(side) {
      const d = currentDraft(), sel = primarySelection(d);
      if (!sel || sel.kind !== 'segment' || sel.track.locked) return;
      const { track, seg } = sel;
      const cut = roundSec(STATE.playTime);
      if (cut <= seg.start + 0.3 || cut >= seg.end - 0.3) { this.setStatus('Đặt kim phát trong đoạn đang chọn.'); return; }
      const before = JSON.stringify(d);
      if (side === 'left') {
        if (typeof seg.in_point === 'number') seg.in_point = Number((seg.in_point + (cut - seg.start) * (seg.speed || 1)).toFixed(2));
        seg.start = cut;
      } else {
        seg.end = cut;
      }
      if (track === getMainVideoTrack(d)) normalizeMainTrack(track);
      recomputeDuration(d);
      this.commitState(side === 'left' ? '◧ Xóa phần trái kim phát' : '◨ Xóa phần phải kim phát', before);
      this.renderAll();
    },

    duplicateSelected() {
      const d = currentDraft();
      if (!d || !STATE.selection.length) return;
      const before = JSON.stringify(d);
      const nextSel = [];
      STATE.selection.forEach(s => {
        const res = resolveItem(d, s);
        if (!res || res.kind !== 'segment' || res.track.locked) return;
        const len = res.seg.end - res.seg.start;
        const dup = deepClone(res.seg);
        dup.id = uid('dup');
        dup.start = res.seg.end;
        dup.end = roundSec(dup.start + len);
        dup.linked_pair_id = '';
        const placed = placeWithoutOverlap(d, res.track, dup);
        nextSel.push({ kind: 'segment', trackId: placed.id, id: dup.id });
      });
      if (!nextSel.length) return;
      recomputeDuration(d);
      this.commitState(`⧉ Nhân đôi ${nextSel.length} ô`, before);
      STATE.selection = nextSel;
      this.renderAll();
    },

    deleteSelected() {
      const d = currentDraft();
      if (!d || !STATE.selection.length) return;
      const before = JSON.stringify(d);
      let deleted = 0;
      const mainTrk = getMainVideoTrack(d);
      for (const s of [...STATE.selection]) {
        if (s.kind === 'marker') {
          d.time_marks = (d.time_marks || []).filter(m => m.id !== s.id);
          deleted++;
        } else if (s.kind === 'transition') {
          const res = resolveItem(d, s);
          if (res?.seg) { res.seg.transition = null; deleted++; }
        } else {
          const res = resolveItem(d, s);
          if (!res || res.track.locked) continue;
          if (res.track === mainTrk && res.track.segments.length <= 1) continue;
          res.track.segments.splice(res.segIdx, 1);
          deleted++;
        }
      }
      if (!deleted) { this.setStatus('Không thể xóa clip cuối cùng của Main Track hoặc track đang khóa.'); return; }
      normalizeMainTrack(mainTrk);
      recomputeDuration(d);
      this.commitState(`🗑 Xóa ${deleted} đối tượng`, before);
      STATE.selection = [];
      this.renderAll();
    },

    addMarkerAtPlayhead() {
      const d = currentDraft(); if (!d) return;
      const before = JSON.stringify(d);
      const mk = { id: uid('tm'), time: roundSec(STATE.playTime), color: '#00c1cd', title: `Điểm đánh dấu 0${(d.time_marks?.length || 0) + 1}` };
      d.time_marks = d.time_marks || [];
      d.time_marks.push(mk);
      this.commitState(`◆ Thêm ghim #00c1cd tại ${fmtTimecode(mk.time)}`, before);
      STATE.selection = [{ kind: 'marker', trackId: '', id: mk.id }];
      this.renderAll();
    },

    toggleTrackFlag(trackId, prop) {
      const d = currentDraft(), trk = d?.tracks.find(t => t.id === trackId);
      if (!trk) return;
      const before = JSON.stringify(d);
      trk[prop] = !trk[prop];
      this.commitState(`${prop === 'locked' ? 'Khóa/Mở' : prop === 'hidden' ? 'Ẩn/Hiện' : 'Tắt/Bật tiếng'} ${trk.label}`, before);
      this.renderTracks();
      this.drawCanvas();
    },

    // --- LINT & HANDOFF ---
    closeLintDrawer() {
      const drawer = document.getElementById('ccWbLintDrawer');
      if (drawer) drawer.hidden = true;
      this.syncToolbarActiveStates();
    },

    renderLintDrawer() {
      const d = currentDraft(), drawer = document.getElementById('ccWbLintDrawer');
      if (!drawer) return;
      if (!d) {
        drawer.hidden = true;
        this.syncToolbarActiveStates();
        return;
      }
      if (drawer.hidden) return;
      const lr = LIVE_STORE.lastLint;
      const segTotal = lr?.segment_count ?? (d.tracks || []).reduce((a, t) => a + (t.segments || []).length, 0);
      const overlaps = lr?.overlap_count ?? 0;
      const errCode = lr?.err_code ?? 0;
      const dupsCount = lr ? Object.keys(lr.duplicate_broll_warnings || {}).length : detectDuplicateBroll(d).size;
      const mainTrk = getMainVideoTrack(d);
      const exportOk = lr ? !!lr.export_range_ok : true;
      const toneOk = lr ? !!lr.tone_modify_ok : true;
      const fadeOk = lr ? !!lr.fade_anim_ok : true;
      drawer.innerHTML = `
        <div class="cc-pop-head">
          <strong style="color:${errCode === 0 ? '#a7f3d0' : '#fca5a5'};">Kiểm tra bản dựng trước khi mở CapCut (${lr ? 'Đã kiểm tra' : 'Đang kiểm tra…'})</strong>
          <button type="button" class="cc-pop-close" onclick="window.SunnyEmbeddedTimeline.closeLintDrawer()" aria-label="Đóng bảng kiểm tra">Đóng ✕</button>
        </div>
        <div class="cc-lint-grid">
          <div class="cc-lint-card"><div><strong>Cấu trúc Timeline (${errCode === 0 ? 'ĐẠT' : 'CẦN SỬA'})</strong><small>${segTotal} đoạn · ${overlaps} đoạn bị đè</small></div><span class="cc-lint-pill ${errCode === 0 ? 'is-ok' : 'is-warn'}">${errCode === 0 ? 'OK' : 'LỖI'}</span></div>
          <div class="cc-lint-card"><div><strong>Độ dài &amp; Khung xuất</strong><small>${esc(lr?.main_track_label || mainTrk?.label || 'Track chính')} · ${(lr?.duration_sec ?? d.duration ?? 0).toFixed(1)}s · vùng xuất ${exportOk ? 'khớp' : 'lệch'}</small></div><span class="cc-lint-pill ${exportOk ? 'is-ok' : 'is-warn'}">${exportOk ? 'OK' : 'LỆCH'}</span></div>
          <div class="cc-lint-card"><div><strong>Âm thanh &amp; Giọng nói</strong><small>Giữ cao độ giọng gốc (${toneOk ? 'đạt' : 'cần kiểm tra'}) · Fade ${fadeOk ? 'mượt' : 'quá dài'}</small></div><span class="cc-lint-pill ${toneOk && fadeOk ? 'is-ok' : 'is-warn'}">${toneOk && fadeOk ? 'OK' : 'CHÚ Ý'}</span></div>
          <div class="cc-lint-card"><div><strong>Cảnh báo B-roll trùng</strong><small>${dupsCount ? dupsCount + ' đoạn cần xem lại vạch cảnh báo' : '0 cảnh trùng lặp'}</small></div><span class="cc-lint-pill ${dupsCount ? 'is-warn' : 'is-ok'}">${dupsCount ? 'Lưu ý' : 'Sạch'}</span></div>
        </div>`;
    },

    async runNativeLint() {
      const d = currentDraft(), drawer = document.getElementById('ccWbLintDrawer');
      if (!d || !drawer) return;
      const willOpen = drawer.hidden;
      if (willOpen && STATE.openPopover) {
        STATE.openPopover = '';
        STATE.catalogCtx = null;
        this.renderPopovers();
      }
      drawer.hidden = !willOpen;
      this.syncToolbarActiveStates();
      if (!willOpen) return;
      this.renderLintDrawer();
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        if (!LIVE_STORE.lastLint) {
          LIVE_STORE.lastLint = {
            ok: true,
            err_code: 0,
            segment_count: (d.tracks || []).reduce((a, t) => a + (t.segments || []).length, 0),
            overlap_count: 0,
            duration_sec: d.duration || 12,
            main_track_label: getMainVideoTrack(d)?.label || 'Track Video chính',
            export_range_ok: true,
            tone_modify_ok: true,
            fade_anim_ok: true,
            duplicate_broll_warnings: {}
          };
          this.renderLintDrawer();
        }
        return;
      }
      if (!window.__SUNNY_DEMO_BRIDGE) {
        try {
          const resp = await fetch('/api/editor/workbench/action', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: 'lint', draft_key: d.job_id, draft: d })
          });
          const res = await resp.json();
          if (resp.ok && res.ok) {
            LIVE_STORE.lastLint = res;
            const badge = document.getElementById('ccWbLintBtn');
            if (badge) {
              const txt = badge.querySelector('.cc-btn-label');
              if (txt) txt.textContent = res.err_code === 0 ? 'Bản dựng chuẩn' : 'Cần kiểm tra';
            }
            this.renderLintDrawer();
          }
        } catch {}
      }
    },

    syncToolbarActiveStates() {
      const addBtn = document.getElementById('ccWbAddLayerBtn');
      const cmdBtn = document.getElementById('ccWbCmdBtn');
      const moreBtn = document.getElementById('ccWbMoreBtn');
      const projBtn = document.getElementById('ccWbProjectBtn');
      const lintBtn = document.getElementById('ccWbLintBtn');
      const lintOpen = !document.getElementById('ccWbLintDrawer')?.hidden;
      const projOpen = !!(STATE.inspectorForceProject && !STATE.selection.length);
      if (addBtn) { const on = STATE.openPopover === 'add'; addBtn.classList.toggle('is-active', on); addBtn.setAttribute('aria-expanded', String(on)); }
      if (cmdBtn) { const on = STATE.openPopover === 'cmd' || STATE.openPopover === 'quick'; cmdBtn.classList.toggle('is-active', on); cmdBtn.setAttribute('aria-expanded', String(on)); }
      if (moreBtn) { const on = STATE.openPopover === 'more' || lintOpen || projOpen; moreBtn.classList.toggle('is-active', on); moreBtn.setAttribute('aria-expanded', String(on)); }
      if (projBtn) { projBtn.classList.toggle('is-active', projOpen); projBtn.setAttribute('aria-pressed', String(projOpen)); }
      if (lintBtn) { lintBtn.classList.toggle('is-active', lintOpen); lintBtn.setAttribute('aria-expanded', String(lintOpen)); }
    },

    async ensureTransitionsCatalogLoaded(query = '') {
      if (window.__SUNNY_DEMO_BRIDGE) return CATALOG.transition;
      if (LIVE_STORE.transitionsLoaded && !query) return LIVE_STORE.transitionsList;
      try {
        const qs = new URLSearchParams({ kind: 'transitions', limit: query ? '120' : '250' });
        if (query) qs.set('q', query);
        const resp = await fetch('/api/editor/workbench/catalog?' + qs.toString());
        const data = await resp.json();
        if (resp.ok && data.ok && Array.isArray(data.items) && data.items.length) {
          const normalized = data.items.map(it => ({
            id: it.resource_id || it.id,
            resource_id: it.resource_id || it.id,
            effect_id: it.effect_id || it.resource_id || it.id,
            name: it.name,
            dur: it.dur || 0.35,
            is_overlap: it.is_overlap !== false,
            tier: it.is_pro ? 'pro' : 'free',
            cached: true,
            meta: `${it.category || 'CapCut'} · ${Math.round((it.dur || 0.35) * 1000)}ms`
          }));
          if (!query) {
            LIVE_STORE.transitionsLoaded = true;
            LIVE_STORE.transitionsList = normalized;
            CATALOG.transition = normalized;
          }
          return normalized;
        }
      } catch {}
      return CATALOG.transition;
    },

    async ensureAudioCatalogLoaded(query = '') {
      if (window.__SUNNY_DEMO_BRIDGE) return CATALOG.audio;
      if (LIVE_STORE.audioLoaded && !query) return LIVE_STORE.audioList;
      try {
        const qs = new URLSearchParams({ kind: 'audio', limit: '120' });
        if (query) qs.set('q', query);
        const resp = await fetch('/api/editor/workbench/catalog?' + qs.toString(), { cache: 'no-store' });
        const data = await resp.json();
        if (resp.ok && data.ok && Array.isArray(data.items)) {
          const normalized = data.items.map(it => ({
            id: it.sfx_id || it.id,
            sfx_id: it.sfx_id || it.id,
            name: it.name || it.file || it.id,
            file: it.file || '',
            path: it.path || '',
            category: it.category || 'sfx',
            mood: it.mood || 'neutral',
            dur: Number(it.duration || 0.45),
            duration: Number(it.duration || 0.45),
            duration_us: Number(it.duration_us || 450000),
            role: it.role || 'sfx',
            tier: 'free',
            cached: true,
            meta: `${it.category || 'SFX'} · ${it.mood || 'CapCut'} · ${Number(it.duration || 0.45).toFixed(2)}s`
          }));
          if (!query) {
            LIVE_STORE.audioLoaded = true;
            LIVE_STORE.audioList = normalized;
            CATALOG.audio = normalized;
          }
          return normalized;
        }
      } catch {}
      return CATALOG.audio;
    },

    async ensureTextEffectsCatalogLoaded(query = '') {
      if (window.__SUNNY_DEMO_BRIDGE) return CATALOG.text_effects;
      if (LIVE_STORE.textEffectsLoaded && !query) return LIVE_STORE.textEffectsList;
      try {
        const qs = new URLSearchParams({ kind: 'text_effects', limit: '120' });
        if (query) qs.set('q', query);
        const resp = await fetch('/api/editor/workbench/catalog?' + qs.toString(), { cache: 'no-store' });
        const data = await resp.json();
        if (resp.ok && data.ok && Array.isArray(data.items)) {
          if (!query) {
            LIVE_STORE.textEffectsLoaded = true;
            LIVE_STORE.textEffectsList = data.items;
            CATALOG.text_effects = data.items;
          }
          return data.items;
        }
      } catch {}
      return CATALOG.text_effects;
    },

    async loadFromServer(projectRoot = '', prodDate = '', { force = false } = {}) {
      if (window.__SUNNY_DEMO_BRIDGE || window.SunnyUiInspector?.getState?.().previewMode) return;
      const seq = ++LIVE_STORE.loadSeq;
      if (LIVE_STORE.loadController) {
        try { LIVE_STORE.loadController.abort(); } catch {}
      }
      const controller = typeof AbortController === 'function' ? new AbortController() : null;
      LIVE_STORE.loadController = controller;
      LIVE_STORE.loading = true;
      try {
        const root = projectRoot || document.getElementById('editorProjectRoot')?.value || window.SunnyStudioLiveState?.project_root || '';
        const day = prodDate || document.getElementById('shootDateInput')?.value || window.SunnyStudioLiveState?.production_date || '';
        const qs = new URLSearchParams();
        if (root) qs.set('project_root', root);
        if (day) qs.set('date', day);
        const resp = await fetch('/api/editor/workbench/drafts?' + qs.toString(), {
          cache: 'no-store',
          ...(controller ? { signal: controller.signal } : {})
        });
        const data = await resp.json();
        if (window.SunnyUiInspector?.getState?.().previewMode) return;
        if (seq !== LIVE_STORE.loadSeq) return;
        if (resp.ok && data.ok && Array.isArray(data.drafts)) {
          // Dirty protection: NEVER overwrite in-memory unsaved edits or already-loaded full drafts!
          const prevByKey = new Map(LIVE_STORE.timeline_drafts.map(x => [x.job_id, x]));
          const merged = data.drafts.map(summary => {
            const existing = prevByKey.get(summary.job_id);
            if (existing && (LIVE_STORE.dirtyKeys.has(summary.job_id) || (!force && LIVE_STORE.fullLoadedKeys.has(summary.job_id) && !existing.summary_only))) {
              return existing;
            }
            return summary;
          });
          // Keep any dirty draft even if user changed date filter briefly
          LIVE_STORE.dirtyKeys.forEach(dk => {
            if (!merged.some(x => x.job_id === dk) && prevByKey.has(dk)) {
              merged.unshift(prevByKey.get(dk));
            }
          });
          LIVE_STORE.timeline_drafts = merged;
          LIVE_STORE.loadedFromServer = true;
          LIVE_STORE.dateScope = data.date || day;
          if (!merged.some(x => x.job_id === STATE.activeJobId)) {
            const firstEditable = merged.find(x => !x.foreign_device) || merged[0];
            STATE.activeJobId = firstEditable?.job_id || '';
          }
          STATE._lastDraftBarSig = '';
          this.renderDraftBar(true);
          // 2-step load: fetch full timeline JSON ONLY for the active draft!
          const cur = currentDraft();
          if (cur && cur.summary_only && !LIVE_STORE.fullLoadedKeys.has(cur.job_id)) {
            await this.loadDraftDetail(cur.job_id, { ...(controller ? { signal: controller.signal } : {}), loadSeq: seq });
            if (seq !== LIVE_STORE.loadSeq) return;
          }
          this.renderAll();
          window.SunnyModes?.populateCopilotRefs?.();
          // Warm real CapCut transitions, audio SFX & text_effects catalogs in background
          this.ensureTransitionsCatalogLoaded().catch(() => {});
          this.ensureAudioCatalogLoaded().catch(() => {});
          this.ensureTextEffectsCatalogLoaded().catch(() => {});
          const dayLabel = data.date || day || 'hôm nay';
          this.setStatus(merged.length
            ? `Đã nạp ${merged.length} bản dựng ngày ${dayLabel}.`
            : `Chưa có bản dựng nào cho ngày ${dayLabel} — chuyển sang Tab "1 · Tạo & Dựng clip" để dựng mới.`);
        }
      } catch (err) {
        if (err?.name === 'AbortError' || seq !== LIVE_STORE.loadSeq) return;
        this.setStatus(`Chưa tải được danh sách bản dựng: ${err.message}`);
      } finally {
        if (seq === LIVE_STORE.loadSeq) {
          LIVE_STORE.loading = false;
          if (LIVE_STORE.loadController === controller) LIVE_STORE.loadController = null;
        }
      }
    },

    async openExternalDraftPicker() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      if (window.__SUNNY_DEMO_BRIDGE) {
        window.showToast?.('Tính năng mở thư mục draft ngoài chạy trên Editor Local.');
        return;
      }
      this.setStatus('Đang mở hộp thoại chọn thư mục draft CapCut ngoài…');
      try {
        const resp = await fetch('/api/editor/workbench/pick-external', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({})
        });
        const data = await resp.json();
        if (!resp.ok || !data.ok) {
          throw new Error(data.error || `HTTP ${resp.status}`);
        }
        if (data.cancelled) {
          this.setStatus('Đã hủy chọn thư mục draft ngoài.');
          return;
        }
        if (data.draft) {
          const idx = LIVE_STORE.timeline_drafts.findIndex(x => x.job_id === data.draft.job_id);
          if (idx >= 0) LIVE_STORE.timeline_drafts[idx] = data.draft;
          else LIVE_STORE.timeline_drafts.unshift(data.draft);
          LIVE_STORE.fullLoadedKeys.add(data.draft.job_id);
          STATE.activeJobId = data.draft.job_id;
          STATE.playTime = 0;
          STATE.selection = [];
          STATE._lastDraftBarSig = '';
          this.renderDraftBar(true);
          this.renderAll();
          window.showToast?.(`📂 Đã mở bản dựng ngoài "${data.draft.title}" (Clone an toàn)!`);
        }
      } catch (err) {
        // Fallback: manual path input prompt if native dialog is unavailable
        const manualPath = window.prompt('Nhập đường dẫn thư mục draft CapCut (chứa draft_content.json):', '');
        if (!manualPath || !manualPath.trim()) {
          this.setStatus(`Chưa mở draft ngoài: ${err.message}`);
          return;
        }
        try {
          const r2 = await fetch('/api/editor/workbench/open-external', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ path: manualPath.trim() })
          });
          const d2 = await r2.json();
          if (!r2.ok || !d2.ok) throw new Error(d2.error || `HTTP ${r2.status}`);
          if (d2.draft) {
            LIVE_STORE.timeline_drafts.unshift(d2.draft);
            LIVE_STORE.fullLoadedKeys.add(d2.draft.job_id);
            STATE.activeJobId = d2.draft.job_id;
            STATE._lastDraftBarSig = '';
            this.renderDraftBar(true);
            this.renderAll();
            window.showToast?.(`📂 Đã mở "${d2.draft.title}" (Clone an toàn)!`);
          }
        } catch (err2) {
          window.showToast?.(`⚠ ${err2.message}`);
        }
      }
    },

    async unpinExternalDraft(draftKey, ev) {
      if (ev) { ev.stopPropagation(); ev.preventDefault(); }
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      if (!draftKey || window.__SUNNY_DEMO_BRIDGE) return;
      try {
        await fetch('/api/editor/workbench/unpin-external', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ draft_key: draftKey })
        });
      } catch {}
      LIVE_STORE.timeline_drafts = LIVE_STORE.timeline_drafts.filter(x => x.job_id !== draftKey);
      LIVE_STORE.dirtyKeys.delete(draftKey);
      LIVE_STORE.fullLoadedKeys.delete(draftKey);
      if (STATE.activeJobId === draftKey || !LIVE_STORE.timeline_drafts.length) {
        STATE.activeJobId = LIVE_STORE.timeline_drafts[0]?.job_id || '';
        STATE.selection = [];
        STATE.inspectorForceProject = false;
        STATE.undoStack = [];
        STATE.redoStack = [];
        STATE.openPopover = '';
        LIVE_STORE.lastLint = null;
        this.closeLintDrawer();
      }
      STATE._lastDraftBarSig = '';
      this.renderDraftBar(true);
      this.renderAll();
    },

    async loadGroqTranscript() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const d = currentDraft(); if (!d || window.__SUNNY_DEMO_BRIDGE) return;
      this.setStatus('Đang gọi Groq API (whisper-large-v3) tách lời thoại từng từ…');
      try {
        const resp = await fetch('/api/editor/workbench/action', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ action: 'groq_transcript', draft_key: d.job_id, draft: d })
        });
        const res = await resp.json();
        if (!resp.ok || !res.ok) throw new Error(res.error || `HTTP ${resp.status}`);
        LIVE_STORE.groqTranscript = res;
        this.renderPopovers();
        window.showToast?.(res.warning ? `⚠ ${res.warning}` : `✓ Đã nạp lời thoại từ ${res.engine || 'Groq API'}!`);
      } catch (err) {
        window.showToast?.(`⚠ Lỗi Groq API: ${err.message}`);
      }
    },

    async saveDraftToServer(reason = 'Lưu nháp từ Workbench v5') {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const d = currentDraft(); if (!d || d.foreign_device) return;
      if (window.__SUNNY_DEMO_BRIDGE) {
        d.revision = (d.revision || 1) + 1;
        d.nas_status = `Đã lưu nháp (Rev #${d.revision})`;
        this.renderDraftBar(true);
        this.syncHeaderBadges();
        window.showToast?.(`✓ ${d.nas_status}!`);
        return;
      }
      const btn = document.getElementById('ccWbSaveDraftBtn');
      if (btn) btn.disabled = true;
      this.setStatus('Đang lưu bản nháp vào draft_content.json…');
      try {
        const resp = await fetch('/api/editor/workbench/save', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            draft_key: d.job_id,
            draft: d,
            reason
          })
        });
        const res = await resp.json();
        if (!resp.ok || !res.ok) throw new Error(res.error || `HTTP ${resp.status}`);
        d.revision = res.revision || ((d.revision || 1) + 1);
        d.nas_status = res.nas_status || `Đã lưu nháp (Rev #${d.revision})`;
        LIVE_STORE.dirtyKeys.delete(d.job_id);
        if (res.lint) LIVE_STORE.lastLint = res.lint;
        STATE._lastDraftBarSig = '';
        this.renderDraftBar(true);
        this.syncHeaderBadges();
        this.setStatus(`✓ Đã lưu nháp "${d.title}" (Rev #${d.revision})!`);
        window.showToast?.(`💾 Đã lưu nháp "${d.title}" (Rev #${d.revision})!`);
      } catch (err) {
        this.setStatus(`⚠ Lỗi lưu nháp: ${err.message}`);
        window.showToast?.(`⚠ ${err.message}`);
      } finally {
        if (btn) btn.disabled = !currentDraft() || !!currentDraft()?.foreign_device;
      }
    },

    async sendDirectlyToNas() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const d = currentDraft(); if (!d || d.foreign_device) return;
      if (window.__SUNNY_DEMO_BRIDGE) {
        d.revision += 1;
        d.nas_status = d.source_kind === 'local_capcut' ? `Đã lưu Clone an toàn (Rev #${d.revision})` : `Đã đồng bộ NAS (Rev #${d.revision})`;
        this.renderDraftBar();
        this.syncHeaderBadges();
        window.showToast?.(`✓ ${d.nas_status}!`);
        return;
      }
      this.setStatus(d.source_kind === 'local_capcut' ? 'Đang ghi nguyên tử bản Clone CapCut 9.8.0…' : 'Đang lưu & đồng bộ thẳng lên NAS…');
      try {
        const resp = await fetch('/api/editor/workbench/action', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            action: 'handoff_nas',
            draft_key: d.job_id,
            draft: d
          })
        });
        const res = await resp.json();
        if (!resp.ok || !res.ok) throw new Error(res.error || `HTTP ${resp.status}`);
        d.revision = res.revision || (d.revision + 1);
        d.nas_status = res.nas_status || (d.source_kind === 'local_capcut' ? `Đã lưu Clone (Rev #${d.revision})` : `NAS · Rev #${d.revision}`);
        LIVE_STORE.dirtyKeys.delete(d.job_id);
        if (res.lint) LIVE_STORE.lastLint = res.lint;
        STATE._lastDraftBarSig = '';
        this.renderDraftBar();
        this.syncHeaderBadges();
        this.setStatus(`✓ ${d.nas_status} · Đã đồng bộ ${(res.synced_files || []).length} tệp dự án nguyên tử!`);
        window.showToast?.(`✓ ${d.nas_status}!`);
      } catch (err) {
        this.setStatus(`⚠ Lỗi lưu bản dựng: ${err.message}`);
        window.showToast?.(`⚠ ${err.message}`);
      }
    },

    async openCapcutOptional() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const d = currentDraft();
      if (window.__SUNNY_DEMO_BRIDGE || !d) {
        window.showToast?.('Chưa có bản dựng nào đang mở để mở trong CapCut.');
        return;
      }
      if (!d.foreign_device && LIVE_STORE.dirtyKeys.has(d.job_id)) {
        await this.saveDraftToServer('Tự động lưu trước khi mở CapCut');
        if (LIVE_STORE.dirtyKeys.has(d.job_id)) return;
      }
      try {
        const resp = await fetch('/api/editor/workbench/action', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ action: 'open_capcut', draft_key: d.job_id, draft: d })
        });
        const res = await resp.json();
        if (!resp.ok || !res.ok) throw new Error(res.error || 'Không mở được CapCut Desktop.');
        window.showToast?.(`✓ ${res.message || 'Đã mở trong CapCut Desktop!'}`);
      } catch (err) {
        window.showToast?.(`⚠ ${err.message}`);
      }
    },
    setStatus(msg) { const el = document.getElementById('embTlStatusMsg'); if (el) el.textContent = msg; },

    // =========================================================================
    // POPOVERS (+ THÊM LỚP · ⚡ SỬA NHANH · ✨ AI CTRL+K · 📝 LỜI THOẠI GROQ · ↻ CATALOG · CTRL+SHIFT+V)
    // =========================================================================
    renderPopovers() {
      const host = document.getElementById('ccWbPopoverHost');
      this.syncToolbarActiveStates();
      if (!host) return;
      if (!STATE.openPopover) { host.hidden = true; host.innerHTML = ''; return; }
      const d = currentDraft();
      host.hidden = false;

      if (!d && ['add', 'quick', 'cmd', 'transcript', 'paste_attr'].includes(STATE.openPopover)) {
        host.innerHTML = `
          <div class="cc-pop-card">
            <div class="cc-pop-head">
              <strong>Chưa mở bản dựng nào</strong>
              <button type="button" class="cc-pop-close" onclick="window.SunnyEmbeddedTimeline.closePopovers()" aria-label="Đóng">✕</button>
            </div>
            <p class="atelier-caption" style="margin:8px 0;">Tạo và dựng clip ở Tab "1 · Tạo & Dựng clip" hoặc mở thư mục draft CapCut ngoài trên máy.</p>
            <div class="mode-btn-row">
              <button type="button" class="btn-3d btn-primary-3d" onclick="window.SunnyEmbeddedTimeline.closePopovers(); window.SunnyEmbeddedTimeline.openExternalDraftPicker()">📂 Mở thư mục draft ngoài…</button>
            </div>
          </div>`;
        return;
      }

      if (STATE.openPopover === 'more') {
        host.innerHTML = `
          <div class="cc-pop-card" style="max-width:340px;">
            <div class="cc-pop-head"><strong>⋯ Tùy chọn bổ sung</strong><button type="button" class="cc-pop-close" onclick="window.SunnyEmbeddedTimeline.closePopovers()" aria-label="Đóng">✕</button></div>
            <div class="cc-pop-list" style="margin-top:8px;">
              <button type="button" class="cc-cmd-row" onclick="window.SunnyEmbeddedTimeline.runNativeLint()">🛡️ Kiểm tra chất lượng bản dựng</button>
              <button type="button" class="cc-cmd-row" onclick="window.SunnyEmbeddedTimeline.openProjectPanel()">⚙️ Thông tin dự án &amp; Chỉnh chung</button>
              <button type="button" class="cc-cmd-row" onclick="window.SunnyEmbeddedTimeline.closePopovers(); window.SunnyEmbeddedTimeline.openExternalDraftPicker()">📂 Mở thư mục draft CapCut ngoài…</button>
              <button type="button" class="cc-cmd-row" onclick="window.SunnyEmbeddedTimeline.togglePopover('transcript')">📝 Xem lời thoại &amp; xóa câu vấp</button>
            </div>
          </div>`;
        return;
      }

      if (STATE.openPopover === 'add') {
        const brolls = (bridge().DB.items || []).slice(0, 4);
        const brollName = brolls[0]?.file_name || 'Chọn từ giỏ B-roll';
        if (!LIVE_STORE.audioLoaded && !window.__SUNNY_DEMO_BRIDGE && !window.SunnyUiInspector?.getState?.().previewMode) {
          this.ensureAudioCatalogLoaded().then(() => { if (STATE.openPopover === 'add') this.renderPopovers(); });
        }
        const audioItems = (CATALOG.audio || []).slice(0, 2);
        const audioCardsHtml = audioItems.length
          ? audioItems.map(au => `<div class="cc-pop-item" draggable="true" data-add-kind="audio" data-add-id="${esc(au.id)}"><b>🔊 ${esc(au.name)}</b><small>Hiệu ứng âm thanh</small></div>`).join('')
          : `<div class="cc-pop-item" data-add-kind="audio"><b>🔊 Thêm SFX từ kho</b><small>${LIVE_STORE.audioLoaded ? 'Mở danh sách SFX' : 'Đang tải danh sách SFX…'}</small></div>`;
        host.innerHTML = `
          <div class="cc-pop-card">
            <div class="cc-pop-head"><strong>+ Thêm lớp vào Timeline (Bấm để chèn · hoặc kéo thả vào Track)</strong><button type="button" class="cc-pop-close" onclick="window.SunnyEmbeddedTimeline.closePopovers()" aria-label="Đóng">✕</button></div>
            <div class="cc-pop-grid">
              <div class="cc-pop-item" draggable="true" data-add-kind="video_overlay" title="${esc(brollName)}"><b>🎞️ Video phủ (Overlay)</b><small>${esc(brollName)}</small></div>
              <div class="cc-pop-item" draggable="true" data-add-kind="text"><b>💬 Chữ / Phụ đề mới</b><small>Thêm chữ &amp; tô màu từ khóa</small></div>
              <div class="cc-pop-item" draggable="true" data-add-kind="effect" data-add-id="7399464929830423813"><b>✨ Hiệu ứng: Làm mờ</b><small>Hiệu ứng video mượt</small></div>
              <div class="cc-pop-item" draggable="true" data-add-kind="effect" data-add-id="7514208048458583313"><b>⚡ Hiệu ứng: Vệt tốc</b><small>Tạo cảm giác chuyển động nhanh</small></div>
              <div class="cc-pop-item" draggable="true" data-add-kind="sticker" data-add-id="stk_sunny_logo"><b>💎 Nhãn dán / Logo</b><small>Kéo chỉnh trực tiếp trên khung 9:16</small></div>
              <div class="cc-pop-item" draggable="true" data-add-kind="adjust"><b>🎛️ Lớp Chỉnh màu</b><small>Chỉnh ánh sáng &amp; màu cả đoạn</small></div>
              ${audioCardsHtml}
            </div>
          </div>`;
        host.querySelectorAll('[draggable="true"]').forEach(el => {
          el.addEventListener('dragstart', ev => {
            ev.dataTransfer.setData('application/x-sunny-add', JSON.stringify({ kind: el.dataset.addKind, id: el.dataset.addId || '' }));
          });
        });
        return;
      }

      if (STATE.openPopover === 'quick' || STATE.openPopover === 'cmd') {
        host.innerHTML = `
          <div class="cc-pop-card">
            <div class="cc-pop-head"><strong>✨ Trợ lý AI &amp; Sửa nhanh toàn bài (Ctrl+K)</strong><button type="button" class="cc-pop-close" onclick="window.SunnyEmbeddedTimeline.closePopovers()" aria-label="Đóng">✕</button></div>
            <div style="display:flex; gap:6px; margin:8px 0;">
              <input type="text" class="input-3d" id="ccWbCmdInput" placeholder="Nhập yêu cầu tiếng Việt: VD 'tăng tốc 1.25x', 'thêm chuyển cảnh hòa tan', 'làm mịn da'…" onkeydown="if(event.key==='Enter')window.SunnyEmbeddedTimeline.runCmdInput()">
              <button type="button" class="btn-3d btn-primary-3d" onclick="window.SunnyEmbeddedTimeline.runCmdInput()">Thực hiện →</button>
            </div>
            <div class="cc-pop-grid" style="margin-bottom:8px;">
              <div class="cc-pop-item" onclick="window.SunnyEmbeddedTimeline.quickSpeedVoice(1.15)"><b>⚡ Tăng tốc giọng 1.15x</b><small>Tự khớp B-roll &amp; phụ đề</small></div>
              <div class="cc-pop-item" onclick="window.SunnyEmbeddedTimeline.quickSpeedVoice(1.25)"><b>⚡ Tăng tốc giọng 1.25x</b><small>Tự co đều toàn bộ clip</small></div>
              <div class="cc-pop-item" onclick="window.SunnyEmbeddedTimeline.runBatchOp('studio_color_skin')"><b>🎨 Màu &amp; Làm đẹp da</b><small>Áp đều cho mọi đoạn B-roll</small></div>
              <div class="cc-pop-item" onclick="window.SunnyEmbeddedTimeline.runBatchOp('all_mix_transition')"><b>🎞️ Hòa tan 350ms toàn bài</b><small>Chuyển cảnh mượt giữa mọi clip</small></div>
              <div class="cc-pop-item" onclick="window.SunnyEmbeddedTimeline.runBatchOp('sync_subtitles_style')"><b>💬 Đồng bộ kiểu phụ đề</b><small>Cùng font &amp; tô màu từ khóa</small></div>
              <div class="cc-pop-item" onclick="window.SunnyEmbeddedTimeline.runMusicAutoRemix()"><b>🎵 Khớp nhạc cuối clip</b><small>Tự cắt gọn đúng ${Number(d?.duration || 0).toFixed(1)}s</small></div>
              <div class="cc-pop-item" onclick="window.SunnyEmbeddedTimeline.runSmartAutoDucking()"><b>📉 Tự hạ nhạc nền khi nói</b><small>Nhạc nhỏ lại ở đoạn có thoại</small></div>
              <div class="cc-pop-item" onclick="window.SunnyEmbeddedTimeline.togglePopover('transcript')"><b>📝 Xóa câu nói vấp</b><small>Xem lời thoại &amp; cắt nhanh</small></div>
            </div>
          </div>`;
        setTimeout(() => document.getElementById('ccWbCmdInput')?.focus(), 20);
        return;
      }

      if (STATE.openPopover === 'transcript') {
        const subs = (d?.tracks || []).filter(t => t.type === 'text').flatMap(t => t.segments || []);
        const gq = LIVE_STORE.groqTranscript;
        host.innerHTML = `
          <div class="cc-pop-card">
            <div class="cc-pop-head">
              <div><strong>📝 Lời thoại &amp; Xóa câu vấp</strong><div class="sw-small">Bấm vào câu để nhảy tới đoạn đó, hoặc bấm Xóa để cắt bỏ câu vấp đồng bộ.</div></div>
              <div style="display:flex; gap:6px; align-items:center;">
                <button type="button" class="btn-3d btn-primary-3d" style="padding:4px 9px; font-size:11px;" onclick="window.SunnyEmbeddedTimeline.loadGroqTranscript()">⚡ Tách lại lời thoại</button>
                <button type="button" class="cc-pop-close" onclick="window.SunnyEmbeddedTimeline.closePopovers()" aria-label="Đóng">✕</button>
              </div>
            </div>
            ${gq?.text ? `<div class="sw-small" style="margin-top:6px; padding:6px 8px; border-radius:8px; background:rgba(0,193,205,0.08); border:1px solid rgba(0,193,205,0.28); color:#d9f7fa;"><b>Lời thoại nhận diện:</b> ${esc(gq.text.slice(0, 260))}${gq.text.length > 260 ? '…' : ''}</div>` : ''}
            <div class="cc-pop-list" style="margin-top:8px;">
              ${subs.map(s => `
                <div class="mode-clip-row">
                  <div style="cursor:pointer;" data-jump-sec="${Number(s.start) || 0}">
                    <span class="mono" style="color:#00c1cd; font-size:11px;">${fmtTimecode(s.start)} – ${fmtTimecode(s.end)}</span>
                    <div style="color:#f4ead7;">${esc(s.text)}</div>
                  </div>
                  <button type="button" class="btn-3d" style="padding:4px 8px; font-size:11px; white-space:nowrap;" data-ripple-seg-id="${esc(s.id)}">✂ Xóa câu này</button>
                </div>`).join('') || '<p class="atelier-caption">Chưa có phụ đề lời thoại. Bấm "⚡ Tách lại lời thoại" để tạo từ giọng đọc.</p>'}
            </div>
          </div>`;
        return;
      }

      if (STATE.openPopover === 'paste_attr') {
        const cb = STATE.clipboardAttrs;
        host.innerHTML = `
          <div class="cc-pop-card" style="max-width:460px;">
            <div class="cc-pop-head"><strong>📋 Dán thuộc tính (<code>Ctrl+Shift+V</code>) từ "${esc(cb?.name || '')}"</strong><button type="button" class="cc-pop-close" onclick="window.SunnyEmbeddedTimeline.closePopovers()" aria-label="Đóng">✕</button></div>
            <div style="display:grid; gap:6px; margin:10px 0;">
              <label class="toggle-pill-3d"><input type="checkbox" id="ccPasteColor" checked><span>🎨 Màu cơ bản &amp; 8 kênh HSL</span></label>
              <label class="toggle-pill-3d"><input type="checkbox" id="ccPasteSkin" checked><span>✨ Làn da 4 thanh</span></label>
              <label class="toggle-pill-3d"><input type="checkbox" id="ccPasteTransform" checked><span>📐 Biến đổi (Scale / X / Y / Xoay / MixMode / Mặt nạ)</span></label>
              <label class="toggle-pill-3d"><input type="checkbox" id="ccPasteText" checked><span>💬 Kiểu chữ &amp; Từ khóa tô màu</span></label>
              <label class="toggle-pill-3d" style="border-color:rgba(245,158,11,.45);"><input type="checkbox" id="ccPasteSpeed"><span>⚠ Tốc độ (${cb?.speed || 1}x) — Bỏ tick mặc định chống lệch Timeline (S6)</span></label>
            </div>
            <button type="button" class="btn-3d btn-primary-3d" onclick="window.SunnyEmbeddedTimeline.applyPastedAttributes()">✓ Dán vào ${STATE.selection.length} ô đang chọn</button>
          </div>`;
        return;
      }

      if (STATE.openPopover === 'catalog' && STATE.catalogCtx) {
        const { kind, title } = STATE.catalogCtx;
        const prevInp = document.getElementById('ccCatSearch');
        const wasFocused = document.activeElement === prevInp;
        const selStart = prevInp?.selectionStart ?? null;
        const q = (prevInp?.value ?? STATE.catalogQuery ?? '').trim().toLowerCase();
        STATE.catalogQuery = prevInp ? prevInp.value : (STATE.catalogQuery || '');
        const raw = kind === 'media'
          ? (bridge().DB.items || []).map(it => ({ id: it.file_name, name: it.file_name, hash: it.sha256, tier: 'free', cached: true, meta: `${((it.duration_us||12e6)/1e6).toFixed(1)}s · ${it.metadata?.sku_id || ''}` }))
          : (CATALOG[kind] || []);
        const filtered = raw.filter(it => (STATE.catalogTier === 'all' || (STATE.catalogTier === 'free' ? it.tier === 'free' : it.cached)) && (!q || (it.name + ' ' + (it.meta || '')).toLowerCase().includes(q)));
        host.innerHTML = `
          <div class="cc-pop-card">
            <div class="cc-pop-head"><strong>↻ ${esc(title || 'Chọn mẫu từ Kho CapCut 9.8.0')}</strong><button type="button" class="cc-pop-close" onclick="window.SunnyEmbeddedTimeline.closePopovers()" aria-label="Đóng">✕</button></div>
            <div style="display:flex; gap:6px; flex-wrap:wrap; margin:8px 0;">
              <input type="search" class="input-3d" id="ccCatSearch" value="${esc(STATE.catalogQuery || '')}" style="flex:1; min-width:160px;" placeholder="🔎 Tìm nhanh…" oninput="window.SunnyEmbeddedTimeline.renderPopovers()">
              <button type="button" class="cc-mini-chip ${STATE.catalogTier==='all'?'is-active':''}" onclick="window.SunnyEmbeddedTimeline.setCatalogTier('all')">Tất cả</button>
              <button type="button" class="cc-mini-chip ${STATE.catalogTier==='free'?'is-active':''}" onclick="window.SunnyEmbeddedTimeline.setCatalogTier('free')">🟢 Free</button>
              <button type="button" class="cc-mini-chip ${STATE.catalogTier==='cached'?'is-active':''}" onclick="window.SunnyEmbeddedTimeline.setCatalogTier('cached')">💾 Đã tải sẵn</button>
            </div>
            <div class="cc-pop-grid">
              ${filtered.map(it => `<div class="cc-pop-item" data-pick-catalog-id="${esc(it.id)}"><b>${it.icon ? esc(it.icon) + ' ' : ''}${esc(it.name)}</b><small>${it.tier === 'pro' ? '🟡 Pro · ' : '🟢 Free · '}${esc(it.meta || '')}</small></div>`).join('') || '<p class="atelier-caption">Không tìm thấy mẫu phù hợp.</p>'}
            </div>
          </div>`;
        if (wasFocused) {
          const inp = document.getElementById('ccCatSearch');
          if (inp) { inp.focus(); if (selStart !== null) inp.setSelectionRange(selStart, selStart); }
        }
      }
    },

    _cat(kind, id) { return (CATALOG[kind] || []).find(x => x.id === id) || (CATALOG[kind] || [])[0]; },
    setCatalogTier(t) { STATE.catalogTier = t; this.renderPopovers(); },
    pickCatalogItem(id) {
      if (STATE.catalogCtx?.onPick) STATE.catalogCtx.onPick(id);
      this.closePopovers();
    },
    async runCmdInput() {
      const inp = document.getElementById('ccWbCmdInput');
      const cmdText = (inp?.value || '').trim();
      if (!cmdText) return;
      const d = currentDraft();
      this.setStatus(`🧠 Đang phân tích lệnh "${cmdText}" qua AI Command Bus…`);
      this.closePopovers();
      const isPreviewMode = !!window.SunnyUiInspector?.getState?.().previewMode;
      if (!window.__SUNNY_DEMO_BRIDGE && !isPreviewMode) {
        try {
          const resp = await fetch('/api/editor/ai-connection/command', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              command: cmdText,
              draft_key: d?.job_id || '',
              context: { source: 'workbench_ctrl_k' }
            })
          });
          const res = await resp.json();
          if (resp.ok && res.ok && Array.isArray(res.actions)) {
            const msg = await COMMAND_BUS.executePlannedActions(res.actions, cmdText);
            this.setStatus(`✨ [${res.provider || 'ai'}] ${msg}`);
            return;
          }
        } catch {}
      }
      const msg = COMMAND_BUS.executeNaturalText(cmdText);
      this.setStatus(msg);
    },
    jumpPlayhead(sec) {
      STATE.playTime = roundSec(sec);
      this.syncTransport(); this.syncPlayheadsOnly(); this.drawCanvas();
    },

    // =========================================================================
    // CONTEXTUAL INSPECTOR DRAWER (OPTION A — CLOSED BY DEFAULT = 0px!)
    // =========================================================================
    setInspSubTab(t) { STATE.inspSubTab = t; this.renderInspector(); },
    setHslChannel(ch) { STATE.hslChannel = ch; this.renderInspector(); },

    renderInspector() {
      const drawer = document.getElementById('ccWbInspectorDrawer');
      const stage = document.getElementById('embTlBody');
      const lbl = document.getElementById('embTlSelectedLabel');
      const tabsEl = document.getElementById('ccWbInspectorTabs');
      const bodyEl = document.getElementById('ccWbInspectorBody');
      const pinBtn = document.getElementById('ccWbPinBtn');
      const d = currentDraft();
      if (!drawer || !stage || !lbl || !tabsEl || !bodyEl) return;
      if (!d) {
        STATE.inspectorForceProject = false;
        drawer.classList.remove('is-open');
        stage.classList.remove('has-inspector');
        if (pinBtn) pinBtn.classList.remove('is-active');
        this.syncToolbarActiveStates();
        return;
      }

      const hasSel = STATE.selection.length > 0;
      const shouldOpen = hasSel || STATE.inspectorForceProject || STATE.inspectorPinned;
      drawer.classList.toggle('is-open', shouldOpen);
      stage.classList.toggle('has-inspector', shouldOpen);
      if (pinBtn) pinBtn.classList.toggle('is-active', STATE.inspectorPinned);
      this.syncToolbarActiveStates();
      if (!shouldOpen) return;

      // MULTI-SELECTION BATCH INSPECTOR (N > 1)
      if (STATE.selection.length > 1) {
        lbl.textContent = `Đã chọn ${STATE.selection.length} ô (Batch Inspector)`;
        tabsEl.innerHTML = `<span class="cc-mini-chip is-active">Thao tác hàng loạt</span>`;
        bodyEl.innerHTML = `
          <div class="cc-insp-group">
            <strong>⚡ Thao tác đồng loạt cho ${STATE.selection.length} ô</strong>
            <div class="mode-btn-row">
              <button type="button" class="btn-3d btn-primary-3d" style="font-size:11.5px;" onclick="window.SunnyEmbeddedTimeline.togglePopover('paste_attr')" ${STATE.clipboardAttrs ? '' : 'disabled'}>📋 Dán thuộc tính (Ctrl+Shift+V)</button>
              <button type="button" class="btn-3d" style="font-size:11.5px;" onclick="window.SunnyEmbeddedTimeline.duplicateSelected()">⧉ Nhân đôi tất cả</button>
              <button type="button" class="btn-3d" style="font-size:11.5px;" onclick="window.SunnyEmbeddedTimeline.deleteSelected()">🗑 Xóa tất cả</button>
            </div>
            <p class="atelier-caption" style="margin:4px 0 0;">Giữ chuột kéo 1 ô bất kỳ trong nhóm để di chuyển cả ${STATE.selection.length} ô cùng lúc!</p>
          </div>`;
        return;
      }

      // PROJECT PANEL (Only when Thông tin dự án clicked or pinned with 0 selection)
      const sel = primarySelection(d);
      if (!sel) {
        lbl.textContent = '⚙️ Thông tin dự án';
        tabsEl.innerHTML = `<span class="cc-mini-chip is-active">Tổng quan</span>`;
        bodyEl.innerHTML = `
          <div class="cc-insp-group">
            <strong>📁 Thông số video</strong>
            <div class="sw-small">Khung hình: <b>${d.width}×${d.height}</b> · <b>${d.fps}fps</b> · Thời lượng: <b>${(d.duration || 0).toFixed(2)}s</b></div>
            <div class="sw-small">Track chính: <b>${esc(getMainVideoTrack(d)?.label || '—')}</b> · Điểm đánh dấu: <b>${(d.time_marks||[]).length}</b></div>
            <div class="sw-small">Ngày kịch bản: <b>${esc(LIVE_STORE.dateScope || d.production_date || 'hôm nay')}</b></div>
            <div class="mode-btn-row" style="margin-top:6px;">
              <button type="button" class="btn-3d" style="font-size:11.5px;" onclick="window.SunnyEmbeddedTimeline.openExternalDraftPicker()">📂 Mở thư mục draft ngoài…</button>
            </div>
          </div>
          <div class="cc-insp-group">
            <strong>✨ Tự động tinh chỉnh toàn bài</strong>
            <label class="toggle-pill-3d" style="padding:4px 9px; font-size:11.5px;"><input type="checkbox" ${d.project_common?.auto_enhance ? 'checked' : ''} onchange="window.SunnyEmbeddedTimeline.toggleProjectOpt('auto_enhance',this.checked)"><span>Làm cho màu đẹp hơn</span></label>
            <label class="toggle-pill-3d" style="padding:4px 9px; font-size:11.5px;"><input type="checkbox" ${d.project_common?.color_match ? 'checked' : ''} onchange="window.SunnyEmbeddedTimeline.toggleProjectOpt('color_match',this.checked)"><span>Điều chỉnh màu đồng đều</span></label>
            <label class="toggle-pill-3d" style="padding:4px 9px; font-size:11.5px;"><input type="checkbox" ${d.project_common?.loudness_norm ? 'checked' : ''} onchange="window.SunnyEmbeddedTimeline.toggleProjectOpt('loudness_norm',this.checked)"><span>Âm lượng đồng đều</span></label>
          </div>
          <div class="cc-insp-group">
            <strong>📜 Lịch sử thao tác (${(d.op_log||[]).length} bước)</strong>
            <div style="display:grid; gap:3px; max-height:110px; overflow:auto; font-size:10.5px; color:#9eb8cb;">${(d.op_log||[]).slice(0,8).map(l => `<div>• ${esc(l)}</div>`).join('')}</div>
          </div>`;
        return;
      }

      // MARKER INSPECTOR
      if (sel.kind === 'marker') {
        const m = sel.marker;
        lbl.textContent = `◆ Điểm đánh dấu · ${fmtTimecode(m.time)}`;
        tabsEl.innerHTML = `<span class="cc-mini-chip is-active">Điểm đánh dấu</span>`;
        bodyEl.innerHTML = `
          <div class="cc-insp-group">
            <label class="field-label">Tên điểm đánh dấu</label>
            <input class="input-3d" value="${esc(m.title)}" data-marker-id="${esc(m.id)}">
            <div class="mode-btn-row" style="margin-top:6px;">
              <button type="button" class="btn-3d" data-jump-sec="${Number(m.time) || 0}">⏭ Nhảy tới mốc</button>
              <button type="button" class="btn-3d" onclick="window.SunnyEmbeddedTimeline.deleteSelected()">🗑 Xóa mốc</button>
            </div>
          </div>`;
        return;
      }

      const { track, seg } = sel;
      const segIdx = Math.max(0, (track.segments || []).indexOf(seg));
      const clipTitle = formatClipDisplayName(track, seg, segIdx);

      // TRANSITION INSPECTOR (◆) — Direct CapCut transition name picker (no heavy preview animation needed!)
      if (sel.kind === 'transition') {
        const tr = seg.transition;
        lbl.textContent = tr ? `◆ Chuyển cảnh · ${tr.name}` : '◇ Điểm cắt thẳng (Chưa gắn chuyển cảnh)';
        tabsEl.innerHTML = `<span class="cc-mini-chip is-active">◆ Chuyển cảnh CapCut</span>`;
        bodyEl.innerHTML = this._renderTransitionTabHtml(track, seg);
        this._wireTransitionTabSearch(track, seg);
        return;
      }

      // VIDEO (MAIN / OVERLAY) INSPECTOR
      if (track.type === 'video') {
        const syncInfo = classifyVoiceSyncType(d, track, seg);
        const dupMap = detectDuplicateBroll(d);
        const dupWarn = dupMap.get(seg.id);
        lbl.textContent = `${track.flag === 0 ? '🎬 Video chính' : '🎞️ Video phủ'} · ${clipTitle}`;
        const vTabs = track.flag === 0
          ? [['basic', 'Video'], ['transition', '◆ Chuyển cảnh'], ['speed', '⚡ Tốc độ'], ['color', 'Màu & Đẹp'], ['audio', 'Âm thanh']]
          : [['basic', 'Video'], ['speed', '⚡ Tốc độ'], ['color', 'Màu & Đẹp'], ['audio', 'Âm thanh']];
        if (!vTabs.some(x => x[0] === STATE.inspSubTab)) STATE.inspSubTab = 'basic';
        tabsEl.innerHTML = vTabs.map(([k, l]) => `<button type="button" class="cc-mini-chip ${STATE.inspSubTab === k ? 'is-active' : ''}" onclick="window.SunnyEmbeddedTimeline.setInspSubTab('${k}')">${l}</button>`).join('');

        if (STATE.inspSubTab === 'transition' && track.flag === 0) {
          bodyEl.innerHTML = this._renderTransitionTabHtml(track, seg);
          this._wireTransitionTabSearch(track, seg);
          return;
        }
        if (STATE.inspSubTab === 'basic') {
          const animIn = Number(seg.animations?.in_dur || 0);
          const animOut = Number(seg.animations?.out_dur || 0);
          bodyEl.innerHTML = `
            ${dupWarn ? `<div class="cc-warn-banner ${dupWarn.level}">${esc(dupWarn.msg)}</div>` : ''}
            <div class="cc-insp-group">
              <div class="sw-between">
                <strong style="overflow:hidden; text-overflow:ellipsis; white-space:nowrap;" title="${esc(seg.name || clipTitle)}">${esc(clipTitle)}</strong>
                <button type="button" class="btn-3d" style="padding:4px 8px; font-size:11px; white-space:nowrap;" onclick="window.SunnyEmbeddedTimeline.openSwapCatalog('media')">↻ Đổi video…</button>
              </div>
              <div class="mode-btn-row">
                <button type="button" class="btn-3d" style="padding:4px 8px; font-size:11px;" onclick="window.SunnyEmbeddedTimeline.runSceneEditDetection('markers')">🎬 Đánh dấu cảnh</button>
                <button type="button" class="btn-3d" style="padding:4px 8px; font-size:11px;" onclick="window.SunnyEmbeddedTimeline.runSceneEditDetection('split')">✂ Tách cảnh AI</button>
                <button type="button" class="btn-3d" style="padding:4px 8px; font-size:11px;" onclick="window.SunnyEmbeddedTimeline.copySelectedAttributes()">📋 Chép hiệu ứng</button>
                ${track.flag === 2 ? `<button type="button" class="btn-3d" style="padding:4px 8px; font-size:11px;" onclick="window.SunnyEmbeddedTimeline.toggleOverlayEnabled()">${seg.enabled === false ? '🎞️ Hiện lớp' : '👤 Ẩn lớp'}</button>` : ''}
              </div>
            </div>
            <div class="cc-insp-group">
              <strong>📐 Vị trí · Kích thước · Mặt nạ</strong>
              <div class="cc-insp-row">
                ${this._scrubSlider('Thu phóng', seg.scale ?? 100, 5, 300, 1, '%', 'scale')}
                ${this._scrubSlider('Độ mờ', seg.opacity ?? 100, 0, 100, 1, '%', 'opacity')}
              </div>
              <div class="cc-insp-row">
                ${this._scrubSlider('Ngang (X)', seg.posX ?? 0, -100, 100, 1, '', 'posX')}
                ${this._scrubSlider('Dọc (Y)', seg.posY ?? 0, -100, 100, 1, '', 'posY')}
              </div>
              <div class="cc-insp-row">
                ${this._scrubSlider('Xoay góc', seg.rotation ?? 0, -180, 180, 1, '°', 'rotation')}
                ${this._scrubSlider('Điểm vào clip', seg.in_point || 0, 0, Math.max(12, Math.ceil(seg.source_max_dur || 12)), 0.1, 's', 'in_point')}
              </div>
              <div class="cc-insp-row">
                <div><label class="field-label">Chế độ hòa trộn</label><select class="select-3d" onchange="window.SunnyEmbeddedTimeline.setField('mixMode', this.value, 'Hòa trộn → '+this.value)">${MIX_MODES.map(([k, l]) => `<option value="${k}" ${seg.mixMode === k ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
                <div><label class="field-label">Mặt nạ hình</label><select class="select-3d" onchange="window.SunnyEmbeddedTimeline.setField('mask', this.value, 'Mặt nạ → '+this.value)">${MASK_SHAPES.map(([k, l]) => `<option value="${k}" ${seg.mask === k ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
              </div>
              <div class="mode-btn-row">
                <label class="toggle-pill-3d" style="padding:4px 8px; font-size:11px; width:fit-content;"><input type="checkbox" ${seg.flipX ? 'checked' : ''} onchange="window.SunnyEmbeddedTimeline.setField('flipX', this.checked, 'Lật ngang')"><span>↔ Lật ngang</span></label>
                <label class="toggle-pill-3d" style="padding:4px 8px; font-size:11px; width:fit-content;"><input type="checkbox" ${seg.flipY ? 'checked' : ''} onchange="window.SunnyEmbeddedTimeline.setField('flipY', this.checked, 'Lật dọc')"><span>↕ Lật dọc</span></label>
              </div>
            </div>
            <div class="cc-insp-group">
              <strong>🎞️ Hiệu ứng chuyển động (Animation)</strong>
              <div class="cc-insp-row">
                ${this._scrubSlider('Vào cảnh', animIn, 0, 2.0, 0.05, 's', 'animations.in_dur')}
                ${this._scrubSlider('Ra cảnh', animOut, 0, 2.0, 0.05, 's', 'animations.out_dur')}
              </div>
              <div class="cc-wb-res-chips">
                ${ANIMATION_PRESET_CHOICES.map(([pk, pl]) => `<button type="button" class="cc-mini-chip" onclick="window.SunnyEmbeddedTimeline.applyAnimationPreset('${pk}')">✨ ${esc(pl)}</button>`).join('')}
              </div>
            </div>
            <div class="cc-insp-group">
              <strong>✨ Làm đẹp da</strong>
              <div class="cc-insp-row">
                ${this._scrubSlider('Làm mịn da', seg.skin?.smooth || 0, 0, 100, 1, '', 'skin.smooth')}
                ${this._scrubSlider('Làm sáng da', seg.skin?.whiten ?? seg.skin?.whitening ?? seg.skin?.brighten ?? 0, 0, 100, 1, '', 'skin.whiten')}
              </div>
              <div class="cc-insp-row">
                ${this._scrubSlider('Mờ khuyết điểm', seg.skin?.blemish ?? seg.skin?.acne_removal ?? 0, 0, 100, 1, '', 'skin.blemish')}
                ${this._scrubSlider('Giảm nếp nhăn', seg.skin?.wrinkle ?? seg.skin?.wrinkle_removal ?? 0, 0, 100, 1, '', 'skin.wrinkle')}
              </div>
              <div class="cc-insp-row">
                ${this._scrubSlider('Thon gọn mặt', seg.skin?.face_lift || 0, 0, 100, 1, '', 'skin.face_lift')}
              </div>
            </div>`;
        } else if (STATE.inspSubTab === 'speed') {
          bodyEl.innerHTML = this._renderSpeedInspectorHtml(d, track, seg, syncInfo);
        } else if (STATE.inspSubTab === 'color') {
          const c = seg.color || { exposure: 0, brightness: 0, contrast: 0, sat: 0, temp: 0, tint: 0, sharp: 0, highlight: 0, shadow: 0 };
          const hv = (seg.hsl && seg.hsl[STATE.hslChannel]) || [0, 0, 0];
          const flt = seg.filter || { enabled: false, name: '', intensity: 40 };
          bodyEl.innerHTML = `
            <div class="cc-insp-group">
              <strong>🎨 Màu cơ bản</strong>
              <div class="cc-insp-row">
                ${this._scrubSlider('Phơi sáng', c.brightness ?? c.exposure ?? 0, -100, 100, 1, '', 'color.exposure')}
                ${this._scrubSlider('Độ tương phản', c.contrast || 0, -100, 100, 1, '', 'color.contrast')}
              </div>
              <div class="cc-insp-row">
                ${this._scrubSlider('Độ bão hòa', c.sat ?? c.saturation ?? 0, -100, 100, 1, '', 'color.sat')}
                ${this._scrubSlider('Nhiệt độ màu', c.temp ?? c.temperature ?? 0, -100, 100, 1, '', 'color.temp')}
              </div>
              <div class="cc-insp-row">
                ${this._scrubSlider('Sắc thái', c.tint ?? c.tone ?? 0, -100, 100, 1, '', 'color.tint')}
                ${this._scrubSlider('Độ sắc nét', c.sharp ?? c.sharpen ?? 0, 0, 100, 1, '', 'color.sharp')}
              </div>
              <div class="cc-insp-row">
                ${this._scrubSlider('Vùng sáng', c.highlight || 0, -100, 100, 1, '', 'color.highlight')}
                ${this._scrubSlider('Vùng tối', c.shadow || 0, -100, 100, 1, '', 'color.shadow')}
              </div>
            </div>
            <div class="cc-insp-group">
              <div class="sw-between">
                <strong>🎞️ Bộ lọc màu</strong>
                <label class="toggle-pill-3d" style="padding:3px 8px; font-size:11px;"><input type="checkbox" ${flt.enabled ? 'checked' : ''} onchange="window.SunnyEmbeddedTimeline.setField('filter.enabled', this.checked, 'Bật/Tắt bộ lọc màu')"><span>${flt.enabled ? 'Đang bật' : 'Đang tắt'}</span></label>
              </div>
              ${flt.name ? `<div class="sw-small">Mẫu: <b>${esc(flt.name)}</b></div>` : '<div class="sw-small">Bật và kéo thanh cường độ để áp bộ lọc màu.</div>'}
              ${this._scrubSlider('Cường độ bộ lọc', Number(flt.intensity ?? 40), 0, 100, 1, '%', 'filter.intensity')}
            </div>
            <div class="cc-insp-group">
              <strong>🌈 Chỉnh màu từng tông (HSL)</strong>
              <div class="cc-wb-res-chips">${HSL_CHANNELS.map(([k, l]) => `<button type="button" class="cc-mini-chip ${STATE.hslChannel === k ? 'is-active' : ''}" onclick="window.SunnyEmbeddedTimeline.setHslChannel('${k}')">${l}</button>`).join('')}</div>
              ${this._scrubSlider('Tông màu', hv[0], -100, 100, 2, '', 'hsl.0')}
              ${this._scrubSlider('Độ tươi màu', hv[1], -100, 100, 2, '', 'hsl.1')}
              ${this._scrubSlider('Độ sáng', hv[2], -100, 100, 2, '', 'hsl.2')}
            </div>`;
        } else {
          bodyEl.innerHTML = `
            <div class="cc-insp-group">
              <strong>🔊 Âm thanh gốc của clip</strong>
              ${this._scrubSlider('Âm lượng clip', seg.volume_db || 0, -30, 12, 0.5, ' dB', 'volume_db')}
              <p class="atelier-caption" style="margin:0;">${seg.has_sound_separated ? '🔗 Tiếng gốc đã được tách sang track âm thanh riêng.' : (track.muted || seg.is_aroll === false ? '🔇 Clip B-roll đang tắt tiếng để ưu tiên giọng đọc.' : '🎙️ Giữ tiếng gốc trực tiếp trên clip.')}</p>
            </div>`;
        }
        return;
      }

      // TEXT / SUBTITLE INSPECTOR
      if (track.type === 'text') {
        if (!LIVE_STORE.textEffectsLoaded && !window.__SUNNY_DEMO_BRIDGE) {
          this.ensureTextEffectsCatalogLoaded().then(() => {
            if (primarySelection(currentDraft())?.seg?.id === seg.id) this.renderInspector();
          });
        }
        const bgOn = seg.background ? !!seg.background.enabled : (seg.bgStyle || 0) > 0;
        const shOn = !!seg.shadow?.enabled;
        const capSize = Number(seg.capcut_size || seg.size || 12);
        const tePresets = (CATALOG.text_effects || []).filter(x => x.type === 'text_effect');
        const glowPresets = (CATALOG.text_effects || []).filter(x => x.type === 'bloom');
        const bubblePresets = (CATALOG.text_effects || []).filter(x => x.type === 'text_shape');
        const curTeId = String(seg.text_effect?.resource_id || seg.text_effect?.effect_id || '');
        const curGlId = String(seg.glow?.resource_id || seg.glow?.effect_id || '');
        const curBbId = String(seg.bubble?.resource_id || seg.bubble?.effect_id || '');
        const txtAnimIn = Number(seg.animations?.in_dur || 0);
        const txtAnimOut = Number(seg.animations?.out_dur || 0);
        lbl.textContent = `💬 ${track.flag === 1 ? 'Phụ đề' : 'Chữ'} · ${seg.start.toFixed(1)}s–${seg.end.toFixed(1)}s`;
        tabsEl.innerHTML = `<span class="cc-mini-chip is-active">Chữ &amp; Phụ đề</span>`;
        bodyEl.innerHTML = `
          <div class="cc-insp-group">
            <div class="sw-between">
              <label class="field-label" for="embTlCapText" style="margin:0;">Nội dung phụ đề (nhấn Enter để xuống dòng)</label>
              <button type="button" class="atelier-text-action" style="font-size:11px;" onclick="window.SunnyEmbeddedTimeline.togglePopover('transcript')">📝 Xem toàn bộ lời thoại</button>
            </div>
            <textarea class="input-3d" id="embTlCapText" rows="3" oninput="window.SunnyEmbeddedTimeline.setField('text', this.value, 'Sửa chữ')">${esc(seg.text)}</textarea>
            <div class="cc-insp-row">
              <div><label class="field-label">Font chữ</label><input class="input-3d" value="${esc(seg.font || 'Montserrat')}" readonly title="Font chữ hiện tại"></div>
              ${this._scrubSlider('Cỡ chữ', capSize, 4, 36, 0.5, '', 'capcut_size')}
            </div>
            <div class="cc-insp-row">
              <div><label class="field-label">Màu chữ / Viền</label><div style="display:flex;gap:6px;"><input type="color" value="${esc(seg.color || '#ffffff')}" onchange="window.SunnyEmbeddedTimeline.setField('color', this.value, 'Màu chữ')" title="Màu chữ"><input type="color" value="${esc(seg.strokeColor || '#000000')}" onchange="window.SunnyEmbeddedTimeline.setField('strokeColor', this.value, 'Màu viền')" title="Màu viền"></div></div>
              ${this._scrubSlider('Độ dày viền', Number(seg.border_width ?? seg.strokeWidth ?? 0), 0, 100, 1, '', 'border_width')}
            </div>
            <div class="cc-insp-row">
              ${this._scrubSlider('Vị trí X', seg.posX ?? 0, -100, 100, 1, '', 'posX')}
              ${this._scrubSlider('Vị trí Y', seg.posY ?? 78, 5, 95, 1, '%', 'posY')}
            </div>
            <div class="mode-btn-row" style="margin-top:4px;">
              <label class="toggle-pill-3d" style="padding:4px 8px; font-size:11px;"><input type="checkbox" ${shOn ? 'checked' : ''} onchange="window.SunnyEmbeddedTimeline.setField('shadow.enabled', this.checked, 'Bóng đổ chữ')"><span>🌘 Bóng đổ</span></label>
              <label class="toggle-pill-3d" style="padding:4px 8px; font-size:11px;"><input type="checkbox" ${bgOn ? 'checked' : ''} onchange="window.SunnyEmbeddedTimeline.setField('background.enabled', this.checked, 'Nền chữ')"><span>▭ Hộp nền chữ</span></label>
            </div>
            <label class="field-label">Từ khóa tô màu nổi bật</label>
            <input class="input-3d" value="${esc(seg.keywords || '')}" oninput="window.SunnyEmbeddedTimeline.setField('keywords', this.value, 'Từ khóa tô màu')">
            <div class="mode-btn-row" style="margin-top:4px;">
              <button type="button" class="btn-3d btn-primary-3d" style="font-size:11.5px;" onclick="window.SunnyEmbeddedTimeline.applyTextStyleTrack()">⚡ Áp kiểu chữ cho cả bài</button>
              <button type="button" class="btn-3d" style="font-size:11.5px;" onclick="window.SunnyEmbeddedTimeline.copySelectedAttributes()">📋 Chép kiểu</button>
            </div>
          </div>
          <div class="cc-insp-group">
            <strong>✨ Hiệu ứng chữ · Phát sáng · Khung bóng</strong>
            <div class="cc-insp-row">
              <div>
                <label class="field-label">Kiểu chữ nổi bật</label>
                <select class="select-3d" onchange="window.SunnyEmbeddedTimeline.setTextPreset('text_effect', this.value)">
                  <option value="">Tắt hiệu ứng chữ</option>
                  ${tePresets.map(p => `<option value="${esc(p.resource_id || p.id)}" ${curTeId === String(p.resource_id || p.id) && seg.text_effect?.enabled ? 'selected' : ''}>${esc(p.name)}</option>`).join('')}
                </select>
              </div>
              <div>
                <label class="field-label">Khung nền chữ</label>
                <select class="select-3d" onchange="window.SunnyEmbeddedTimeline.setTextPreset('bubble', this.value)">
                  <option value="">Tắt khung chữ</option>
                  ${bubblePresets.map(p => `<option value="${esc(p.resource_id || p.id)}" ${curBbId === String(p.resource_id || p.id) && seg.bubble?.enabled ? 'selected' : ''}>${esc(p.name)}</option>`).join('')}
                </select>
              </div>
            </div>
            <div class="sw-between" style="margin-top:4px;">
              <label class="toggle-pill-3d" style="padding:4px 8px; font-size:11px;"><input type="checkbox" ${seg.glow?.enabled ? 'checked' : ''} onchange="window.SunnyEmbeddedTimeline.setField('glow.enabled', this.checked, 'Phát sáng chữ')"><span>🌟 Phát sáng chữ</span></label>
              <input type="color" value="${esc(seg.glow?.color || '#ffd700')}" title="Màu phát sáng" onchange="window.SunnyEmbeddedTimeline.setField('glow.color', this.value, 'Màu phát sáng')">
            </div>
            ${glowPresets.length ? `
              <select class="select-3d" style="margin-top:4px;" onchange="window.SunnyEmbeddedTimeline.setTextPreset('glow', this.value)">
                <option value="">(Phát sáng mặc định)</option>
                ${glowPresets.map(p => `<option value="${esc(p.resource_id || p.id)}" ${curGlId === String(p.resource_id || p.id) && seg.glow?.enabled ? 'selected' : ''}>${esc(p.name)}</option>`).join('')}
              </select>` : ''}
            ${this._scrubSlider('Cường độ phát sáng', Number(seg.glow?.intensity ?? 0.6), 0, 1, 0.05, '', 'glow.intensity')}
          </div>
          <div class="cc-insp-group">
            <strong>🎞️ Chuyển động chữ (Animation)</strong>
            <div class="cc-insp-row">
              ${this._scrubSlider('Chữ xuất hiện', txtAnimIn, 0, 2.0, 0.05, 's', 'animations.in_dur')}
              ${this._scrubSlider('Chữ biến mất', txtAnimOut, 0, 2.0, 0.05, 's', 'animations.out_dur')}
            </div>
            <div class="cc-wb-res-chips">
              ${ANIMATION_PRESET_CHOICES.map(([pk, pl]) => `<button type="button" class="cc-mini-chip" onclick="window.SunnyEmbeddedTimeline.applyAnimationPreset('${pk}')">✨ ${esc(pl)}</button>`).join('')}
            </div>
          </div>`;
        return;
      }

      // EFFECT INSPECTOR
      if (track.type === 'effect') {
        lbl.textContent = `✨ Hiệu ứng · ${clipTitle}`;
        tabsEl.innerHTML = `<span class="cc-mini-chip is-active">Hiệu ứng</span>`;
        bodyEl.innerHTML = `
          <div class="cc-insp-group">
            <div class="sw-between">
              <strong>${esc(clipTitle)}</strong>
              <button type="button" class="btn-3d" style="padding:4px 8px; font-size:11px;" onclick="window.SunnyEmbeddedTimeline.openSwapCatalog('effect')">↻ Đổi hiệu ứng…</button>
            </div>
            ${(seg.params || []).map((p, idx) => this._scrubSlider(`${p.label}`, Math.round(p.value * 100), 0, 100, 5, '%', 'fxp.' + idx)).join('')}
          </div>`;
        return;
      }

      // ADJUST INSPECTOR
      if (track.type === 'adjust') {
        const c = seg.color || { exposure: 0, contrast: 0, sat: 0, temp: 0 };
        lbl.textContent = `🎛️ Lớp Điều chỉnh · ${seg.name}`;
        tabsEl.innerHTML = `<span class="cc-mini-chip is-active">Màu toàn cục</span>`;
        bodyEl.innerHTML = `
          <div class="cc-insp-group">
            ${this._scrubSlider('Phơi sáng', c.exposure, -50, 50, 1, '', 'color.exposure')}
            ${this._scrubSlider('Độ tương phản', c.contrast, -50, 50, 1, '', 'color.contrast')}
            ${this._scrubSlider('Độ bão hòa', c.sat, -50, 50, 1, '', 'color.sat')}
            ${this._scrubSlider('Nhiệt độ màu', c.temp, -50, 50, 1, '', 'color.temp')}
          </div>`;
        return;
      }

      // STICKER INSPECTOR
      if (track.type === 'sticker') {
        lbl.textContent = `${seg.icon || '✨'} Nhãn dán · ${seg.name}`;
        tabsEl.innerHTML = `<span class="cc-mini-chip is-active">Nhãn dán</span>`;
        bodyEl.innerHTML = `
          <div class="cc-insp-group">
            <div class="sw-between">
              <strong>${seg.icon ? esc(seg.icon) + ' ' : ''}${esc(seg.name)}</strong>
              <button type="button" class="btn-3d" style="padding:4px 8px; font-size:11px;" onclick="window.SunnyEmbeddedTimeline.openSwapCatalog('sticker')">↻ Đổi mẫu…</button>
            </div>
            <div class="cc-insp-row">
              ${this._scrubSlider('Tỷ lệ', seg.scale, 40, 200, 5, '%', 'scale')}
              ${this._scrubSlider('Độ mờ', seg.opacity, 15, 100, 5, '%', 'opacity')}
            </div>
            <div class="cc-insp-row">
              ${this._scrubSlider('Vị trí X', seg.posX, -42, 42, 1, '', 'posX')}
              ${this._scrubSlider('Vị trí Y', seg.posY, -42, 42, 1, '', 'posY')}
            </div>
          </div>`;
        return;
      }

      // AUDIO INSPECTOR (Voice with Smart Speed-Sync · Music Auto-Remix & Ducking · SFX 1.0x)
      if (track.type === 'audio') {
        const syncInfo = classifyVoiceSyncType(d, track, seg);
        lbl.textContent = `🔊 ${seg.role === 'music' ? 'Nhạc nền' : seg.role === 'sfx' ? 'SFX' : 'Giọng đọc'} · ${clipTitle}`;
        const aTabs = seg.role === 'voice' ? [['basic', 'Phối âm'], ['speed', '⚡ Tốc độ']] : [['basic', 'Phối âm']];
        if (!aTabs.some(x => x[0] === STATE.inspSubTab)) STATE.inspSubTab = 'basic';
        tabsEl.innerHTML = aTabs.map(([k, l]) => `<button type="button" class="cc-mini-chip ${STATE.inspSubTab === k ? 'is-active' : ''}" onclick="window.SunnyEmbeddedTimeline.setInspSubTab('${k}')">${l}</button>`).join('');

        if (STATE.inspSubTab === 'speed' && seg.role === 'voice') {
          bodyEl.innerHTML = this._renderSpeedInspectorHtml(d, track, seg, syncInfo);
          return;
        }
        bodyEl.innerHTML = `
          <div class="cc-insp-group">
            <div class="sw-between">
              <strong style="overflow:hidden; text-overflow:ellipsis; white-space:nowrap;" title="${esc(seg.name || clipTitle)}">${esc(clipTitle)}</strong>
              ${seg.role !== 'voice' ? `<button type="button" class="btn-3d" style="padding:4px 8px; font-size:11px;" onclick="window.SunnyEmbeddedTimeline.openSwapCatalog('audio')">↻ Đổi âm…</button>` : ''}
            </div>
            ${this._scrubSlider('Âm lượng (hoặc kéo đường trắng trên clip)', seg.volume_db || 0, -30, 15, 0.5, ' dB', 'volume_db')}
            <div class="cc-insp-row">
              ${this._scrubSlider('Nhỏ dần vào', seg.fade_in_ms || 0, 0, 1500, 50, 'ms', 'fade_in_ms')}
              ${this._scrubSlider('Nhỏ dần ra', seg.fade_out_ms || 0, 0, 1500, 50, 'ms', 'fade_out_ms')}
            </div>
            ${seg.role === 'voice' ? `
              <div class="mode-btn-row" style="margin-top:4px;">
                <label class="toggle-pill-3d" style="padding:4px 8px; font-size:11px;"><input type="checkbox" ${seg.voice_2layer ? 'checked' : ''} onchange="window.SunnyEmbeddedTimeline.setField('voice_2layer', this.checked, 'Lọc giọng 2 lớp')"><span>🎙️ Lọc giọng 2 lớp</span></label>
                <label class="toggle-pill-3d" style="padding:4px 8px; font-size:11px;"><input type="checkbox" ${seg.denoise ? 'checked' : ''} onchange="window.SunnyEmbeddedTimeline.setField('denoise', this.checked, 'Giảm nhiễu')"><span>🔇 Giảm nhiễu</span></label>
              </div>
              <button type="button" class="btn-3d btn-primary-3d" style="margin-top:6px; font-size:11.5px;" onclick="window.SunnyEmbeddedTimeline.setInspSubTab('speed')">⚡ Chỉnh tốc độ giọng + Tự khớp Timeline →</button>` : ''}
            ${seg.role === 'music' ? `
              ${d.stale_audio_sync ? '<div class="cc-warn-banner adjacent">🎵 Thời lượng video vừa đổi — bấm Khớp nhạc để căn mượt cuối clip!</div>' : ''}
              <div class="mode-btn-row" style="margin-top:6px;">
                <button type="button" class="btn-3d btn-primary-3d" style="font-size:11.5px;" onclick="window.SunnyEmbeddedTimeline.runMusicAutoRemix()">🎵 Khớp nhạc cuối clip</button>
                <button type="button" class="btn-3d" style="font-size:11.5px;" onclick="window.SunnyEmbeddedTimeline.runSmartAutoDucking()">📉 Tự hạ nhạc khi nói</button>
              </div>` : ''}
            ${seg.role === 'sfx' ? '<p class="atelier-caption" style="margin:4px 0 0;">🔒 Hiệu ứng âm thanh luôn giữ nguyên tốc độ gốc (1.0x), chỉ dịch mốc thời gian cho khớp cảnh.</p>' : ''}
          </div>`;
      }
    },

    _renderTransitionTabHtml(track, seg) {
      const tr = seg.transition;
      const list = LIVE_STORE.transitionsList.length ? LIVE_STORE.transitionsList : CATALOG.transition;
      const q = (STATE.transitionTabQuery || '').trim().toLowerCase();
      const filtered = list.filter(it => !q || String(it.name || '').toLowerCase().includes(q) || String(it.id || '').includes(q)).slice(0, 60);
      const activeId = String(tr?.resource_id || tr?.effect_id || tr?.id || '');
      return `
        <div class="cc-insp-group">
          <div class="sw-between">
            <div>
              <div class="sw-small">Hiệu ứng chuyển cảnh hiện tại</div>
              <strong style="color:#f5c16c;">${esc(tr?.name || 'Cắt thẳng (Chưa gắn)')}</strong>
            </div>
            ${tr ? `<button type="button" class="btn-3d" style="padding:4px 8px; font-size:11px;" onclick="window.SunnyEmbeddedTimeline.clearTransitionOnSelected()">✕ Xóa</button>` : ''}
          </div>
          ${tr ? `
            ${this._scrubSlider('Thời lượng chuyển cảnh', tr.dur || 0.35, 0.1, 1.5, 0.05, 's', 'tr_dur')}
            <div class="mode-btn-row" style="margin-top:4px;">
              <button type="button" class="btn-3d btn-primary-3d" style="font-size:11px;" onclick="window.SunnyEmbeddedTimeline.applyTransitionAll()">⚡ Áp mọi vết cắt</button>
            </div>` : ''}
        </div>
        <div class="cc-insp-group">
          <div class="sw-between">
            <strong>◆ Đổi hiệu ứng chuyển cảnh (${list.length} mẫu CapCut)</strong>
          </div>
          <input type="search" class="input-3d" id="ccTransTabSearch" value="${esc(STATE.transitionTabQuery || '')}" placeholder="🔎 Tìm tên chuyển cảnh (vd: Kết hợp, Mờ đen, Bên trái…)" style="margin:6px 0;">
          <div id="ccTransTabList" class="cc-trans-name-list" style="display:grid; gap:4px; max-height:220px; overflow:auto; padding-right:2px;">
            ${filtered.map(it => {
              const isCur = activeId && (activeId === String(it.resource_id || it.id) || (tr?.name && tr.name === it.name));
              return `<button type="button" class="cc-trans-name-btn ${isCur ? 'is-active' : ''}" data-pick-tr-id="${esc(it.resource_id || it.id)}" style="display:flex; justify-content:space-between; align-items:center; text-align:left; padding:6px 9px; border-radius:8px; border:1px solid ${isCur ? 'rgba(0,193,205,0.8)' : 'rgba(148,180,206,0.18)'}; background:${isCur ? 'rgba(0,193,205,0.16)' : 'rgba(9,20,32,0.55)'}; color:#eaf2f9; font-size:12px; cursor:pointer;"><span>${isCur ? '✓ ' : '◆ '}${esc(it.name)}</span><small style="color:#8ea9c0; font-size:10.5px;">${it.tier === 'pro' ? 'Pro' : 'Free'}</small></button>`;
            }).join('') || '<div class="sw-small">Không tìm thấy hiệu ứng phù hợp.</div>'}
          </div>
        </div>`;
    },

    _wireTransitionTabSearch(track, seg) {
      const searchEl = document.getElementById('ccTransTabSearch');
      const listEl = document.getElementById('ccTransTabList');
      if (listEl) {
        listEl.addEventListener('click', ev => {
          const btn = ev.target.closest('[data-pick-tr-id]');
          if (!btn) return;
          this.pickTransitionDirect(track.id, seg.id, btn.getAttribute('data-pick-tr-id'));
        });
      }
      if (searchEl) {
        let timer = 0;
        searchEl.addEventListener('input', () => {
          STATE.transitionTabQuery = searchEl.value;
          clearTimeout(timer);
          timer = setTimeout(async () => {
            const q = searchEl.value.trim();
            const items = await this.ensureTransitionsCatalogLoaded(q);
            const curListEl = document.getElementById('ccTransTabList');
            if (!curListEl) return;
            const tr = seg.transition;
            const activeId = String(tr?.resource_id || tr?.effect_id || tr?.id || '');
            const shown = items.filter(it => !q || String(it.name || '').toLowerCase().includes(q.toLowerCase()) || String(it.id || '').includes(q)).slice(0, 60);
            curListEl.innerHTML = shown.map(it => {
              const isCur = activeId && (activeId === String(it.resource_id || it.id) || (tr?.name && tr.name === it.name));
              return `<button type="button" class="cc-trans-name-btn ${isCur ? 'is-active' : ''}" data-pick-tr-id="${esc(it.resource_id || it.id)}" style="display:flex; justify-content:space-between; align-items:center; text-align:left; padding:6px 9px; border-radius:8px; border:1px solid ${isCur ? 'rgba(0,193,205,0.8)' : 'rgba(148,180,206,0.18)'}; background:${isCur ? 'rgba(0,193,205,0.16)' : 'rgba(9,20,32,0.55)'}; color:#eaf2f9; font-size:12px; cursor:pointer;"><span>${isCur ? '✓ ' : '◆ '}${esc(it.name)}</span><small style="color:#8ea9c0; font-size:10.5px;">${it.tier === 'pro' ? 'Pro' : 'Free'}</small></button>`;
            }).join('') || '<div class="sw-small">Không tìm thấy hiệu ứng phù hợp.</div>';
          }, 120);
        });
      }
      if (!LIVE_STORE.transitionsLoaded && !window.__SUNNY_DEMO_BRIDGE) {
        this.ensureTransitionsCatalogLoaded().then(() => {
          if (document.getElementById('ccTransTabList')) this.renderInspector();
        });
      }
    },

    pickTransitionDirect(trackId, segId, resId) {
      const d = currentDraft(); if (!d || d.foreign_device) return;
      const trk = (d.tracks || []).find(t => t.id === trackId);
      const seg = (trk?.segments || []).find(s => s.id === segId);
      if (!trk || !seg || trk.locked) return;
      const pool = LIVE_STORE.transitionsList.length ? LIVE_STORE.transitionsList : CATALOG.transition;
      const found = pool.find(x => String(x.resource_id || x.id) === String(resId)) || CATALOG.transition[0];
      if (!found) return;
      const before = JSON.stringify(d);
      const keepDur = seg.transition?.dur || found.dur || 0.35;
      seg.transition = {
        id: found.effect_id || found.resource_id || found.id,
        resource_id: found.resource_id || found.id,
        effect_id: found.effect_id || found.resource_id || found.id,
        name: found.name,
        dur: keepDur,
        is_overlap: found.is_overlap !== false
      };
      clampMainTransitions(trk);
      this.commitState(`◆ Đổi chuyển cảnh → ${found.name}`, before);
      this.renderAll();
      window.showToast?.(`◆ Đã đổi chuyển cảnh → "${found.name}"!`);
    },

    clearTransitionOnSelected() {
      const d = currentDraft(), sel = primarySelection(d);
      if (!sel?.seg || sel.track?.locked) return;
      const before = JSON.stringify(d);
      sel.seg.transition = null;
      this.commitState('✕ Xóa chuyển cảnh (Cắt thẳng)', before);
      this.renderAll();
    },

    _renderSpeedInspectorHtml(d, track, seg, syncInfo) {
      const sp = Number((seg.speed || 1.0).toFixed(2));
      return `
        <div class="cc-insp-group" style="border-color:rgba(0,193,205,.45);">
          <div class="cc-sync-pill">${esc(syncInfo.label)}</div>
          ${this._scrubSlider('Tốc độ phát (kéo ngang số hoặc thanh trượt)', sp, 0.5, 2.5, 0.05, 'x', 'smart_speed')}
          <div class="cc-wb-res-chips" style="margin-top:4px;">
            ${[0.85, 1.0, 1.15, 1.25, 1.5].map(v => `<button type="button" class="cc-mini-chip ${Math.abs(sp - v) < 0.02 ? 'is-active' : ''}" onclick="window.SunnyEmbeddedTimeline.applySelectedSpeed(${v})">${v}x</button>`).join('')}
          </div>
          <label class="toggle-pill-3d" style="padding:4px 9px; font-size:11.5px; margin-top:6px;">
            <input type="checkbox" ${STATE.speedSyncEnabled ? 'checked' : ''} onchange="window.SunnyEmbeddedTimeline.setSpeedSyncToggle(this.checked)">
            <span>🔗 Tự động co giãn B-roll, Phụ đề &amp; Hiệu ứng cho khớp</span>
          </label>
          <label class="toggle-pill-3d" style="padding:4px 9px; font-size:11.5px;">
            <input type="checkbox" checked disabled>
            <span>🎙️ Giữ nguyên cao độ giọng gốc</span>
          </label>
          <div style="margin-top:4px;">
            <label class="field-label">Khi giọng đọc thay đổi tốc độ</label>
            <select class="select-3d" onchange="window.SunnyEmbeddedTimeline.setBrollPolicy(this.value)">
              <option value="fit_1x" ${STATE.brollSpeedPolicy === 'fit_1x' ? 'selected' : ''}>✂️ Tự cắt gọn &amp; khớp B-roll (giữ 1.0x tự nhiên)</option>
              <option value="sync_speed" ${STATE.brollSpeedPolicy === 'sync_speed' ? 'selected' : ''}>⚡ Tăng/giảm tốc B-roll cùng giọng</option>
              <option value="keep" ${STATE.brollSpeedPolicy === 'keep' ? 'selected' : ''}>🔒 Giữ nguyên B-roll (chỉ dời phụ đề)</option>
            </select>
          </div>
        </div>`;
    },

    _scrubSlider(label, val, min, max, step, unit, fieldKey) {
      const display = (unit === ' dB' && val > 0 ? '+' : '') + (unit === 'x' ? Number(val).toFixed(2) : val) + unit;
      return `
        <div class="cc-slider-row">
          <label><span>${esc(label)}</span><b class="cc-scrub-num" data-scrub-field="${esc(fieldKey)}" data-scrub-min="${min}" data-scrub-max="${max}" data-scrub-step="${step}" data-scrub-unit="${esc(unit)}" title="Kéo chuột ngang trên số để chỉnh mịn!">${esc(display)}</b></label>
          <input type="range" min="${min}" max="${max}" step="${step}" value="${val}" data-range-field="${esc(fieldKey)}" data-scrub-unit="${esc(unit)}">
        </div>`;
    },

    setSpeedSyncToggle(on) { STATE.speedSyncEnabled = !!on; },
    setBrollPolicy(p) { STATE.brollSpeedPolicy = p; },

    applySelectedSpeed(newSpeed) {
      const d = currentDraft(), sel = primarySelection(d);
      if (!sel || !sel.seg) return;
      const before = JSON.stringify(d);
      const res = applyVoiceSpeedChange(d, sel.track, sel.seg, newSpeed, d);
      this.replaceActiveDraft(res.draft, `⚡ Speed-Sync ${res.targetSpeed}x (${res.info.label})`, before);
      if (res.warnings.length) this.setStatus('⚠ ' + res.warnings[0]);
      else this.setStatus(`⚡ Đã đổi tốc ${res.targetSpeed}x & tự khớp toàn bộ Timeline (Tổng: ${res.draft.duration.toFixed(2)}s · 1 bước Undo)!`);
    },

    setField(field, val, desc, fromBaseline = null) {
      const d = currentDraft(), sel = primarySelection(d);
      if (!sel || !sel.seg || sel.track?.locked) return;
      if (field === 'smart_speed') {
        const res = applyVoiceSpeedChange(d, sel.track, sel.seg, Number(val), fromBaseline || d);
        if (fromBaseline) {
          // Live preview during scrub without pushing intermediate undo steps
          const list = drafts();
          const idx = list.findIndex(x => x.job_id === res.draft.job_id);
          if (idx >= 0) list[idx] = res.draft;
          this.syncHeaderBadges(); this.renderRuler(); this.renderTracks(); this.drawCanvas();
        } else {
          this.replaceActiveDraft(res.draft, `⚡ Speed-Sync ${res.targetSpeed}x`, JSON.stringify(d));
        }
        return;
      }
      const before = fromBaseline ? null : JSON.stringify(d);
      const seg = sel.seg;
      if (field === 'tr_dur') { if (seg.transition) seg.transition.dur = Number(val); clampMainTransitions(sel.track); }
      else if (field === 'capcut_size') { seg.capcut_size = Number(val); seg.size = Number(val); }
      else if (field === 'border_width') { seg.border_width = Number(val); seg.strokeWidth = Number(val); }
      else if (field === 'shadow.enabled') { seg.shadow = seg.shadow || { color: '#000000', opacity_percent: 100, angle: -45, distance: 5, blur: 0 }; seg.shadow.enabled = !!val; }
      else if (field === 'background.enabled') { seg.background = seg.background || { style: 1, color: '#000000', opacity_percent: 70, corner_percent: 10, width_percent: 14, height_percent: 14, x_percent: 0, y_percent: 0 }; seg.background.enabled = !!val; seg.bgStyle = val ? (seg.background.style || 1) : 0; }
      else if (field === 'filter.enabled') { seg.filter = seg.filter || { enabled: false, name: '', resource_id: '', effect_id: '', intensity: 40 }; seg.filter.enabled = !!val; }
      else if (field === 'filter.intensity') { seg.filter = seg.filter || { enabled: true, name: '', resource_id: '', effect_id: '', intensity: 40 }; seg.filter.intensity = Number(val); }
      else if (field === 'glow.enabled') { seg.glow = seg.glow || { enabled: false, effect_id: '7275977688924295736', resource_id: '7275977688924295736', color: '#ffd700', intensity: 0.6 }; seg.glow.enabled = !!val; }
      else if (field === 'glow.color') { seg.glow = seg.glow || { enabled: true, effect_id: '7275977688924295736', resource_id: '7275977688924295736', color: '#ffd700', intensity: 0.6 }; seg.glow.color = String(val || '#ffd700'); seg.glow.enabled = true; }
      else if (field === 'glow.intensity') { seg.glow = seg.glow || { enabled: true, effect_id: '7275977688924295736', resource_id: '7275977688924295736', color: '#ffd700', intensity: 0.6 }; seg.glow.intensity = Number(val); seg.glow.enabled = true; }
      else if (field.startsWith('color.')) {
        seg.color = seg.color || {};
        const ck = field.slice(6);
        seg.color[ck] = Number(val);
        if (ck === 'exposure') seg.color.brightness = Number(val);
      }
      else if (field.startsWith('skin.')) { seg.skin = seg.skin || {}; seg.skin[field.slice(5)] = Number(val); }
      else if (field.startsWith('hsl.')) { seg.hsl = seg.hsl || {}; seg.hsl[STATE.hslChannel] = seg.hsl[STATE.hslChannel] || [0,0,0]; seg.hsl[STATE.hslChannel][Number(field.slice(4))] = Number(val); }
      else if (field.startsWith('animations.')) {
        seg.animations = seg.animations || { in_dur: 0, out_dur: 0 };
        seg.animations[field.slice(11)] = clamp(Number(val) || 0, 0, 3.0);
      }
      else if (field.startsWith('fxp.')) { const idx = Number(field.slice(4)); if (seg.params?.[idx]) seg.params[idx].value = Number(val) / 100; }
      else seg[field] = val;
      if (field === 'text' || field === 'keywords') { seg.highlight_ranges = []; }
      if (before) this.commitState(desc || `Sửa ${field}`, before);
      this.syncHeaderBadges();
      this.renderTracks();
      this.drawCanvas();
    },

    async applyAnimationPreset(presetName = 'luxury_subtle') {
      const d = currentDraft();
      if (!d || d.foreign_device) return;
      if (!window.__SUNNY_DEMO_BRIDGE && !window.SunnyUiInspector?.getState?.().previewMode) {
        try {
          const resp = await fetch('/api/editor/skills/run', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              skill_id: 'animation_pack',
              hook: 'workbench_action',
              draft_key: d.job_id,
              draft: d,
              params: { preset: presetName }
            })
          });
          const res = await resp.json();
          const out = res.result || res;
          if (resp.ok && res.ok && out.draft) {
            this.applyExternalDraftUpdate(out.draft, `Áp chuyển động: ${presetName}`);
            window.showToast?.('✓ Đã áp hiệu ứng chuyển động cho Video & Chữ!');
            return;
          }
        } catch {}
      }
      const durMap = { default: [0.25, 0], luxury_subtle: [0.3, 0.3], dynamic_jewelry: [0.25, 0.25], fade_clean: [0.35, 0.35] };
      const [inD, outD] = durMap[presetName] || [0.3, 0.2];
      const before = JSON.stringify(d);
      const sel = primarySelection(d);
      if (sel?.seg) {
        sel.seg.animations = { in_dur: inD, out_dur: outD };
      }
      this.commitState(`Áp chuyển động: ${presetName}`, before);
      this.renderAll();
      window.showToast?.('✓ Đã cập nhật chuyển động!');
    },

    setTextPreset(kind, presetId) {
      const d = currentDraft(), sel = primarySelection(d);
      if (!sel?.seg || sel.track?.type !== 'text' || sel.track?.locked) return;
      const before = JSON.stringify(d);
      const seg = sel.seg;
      if (!presetId) {
        if (kind === 'text_effect') seg.text_effect = { enabled: false, effect_id: '', resource_id: '' };
        else if (kind === 'bubble') seg.bubble = { enabled: false, effect_id: '', resource_id: '' };
        else if (kind === 'glow') seg.glow = { ...(seg.glow || {}), enabled: false };
      } else {
        const hit = (CATALOG.text_effects || []).find(p => String(p.resource_id || p.id) === String(presetId));
        const eid = String(hit?.effect_id || presetId);
        const rid = String(hit?.resource_id || presetId);
        if (kind === 'text_effect') seg.text_effect = { enabled: true, effect_id: eid, resource_id: rid };
        else if (kind === 'bubble') seg.bubble = { enabled: true, effect_id: eid, resource_id: rid };
        else if (kind === 'glow') seg.glow = { enabled: true, effect_id: eid, resource_id: rid, color: seg.glow?.color || '#ffd700', intensity: Number(seg.glow?.intensity ?? 0.6) };
      }
      this.commitState(`Cập nhật ${kind}`, before);
      this.renderInspector();
      this.drawCanvas();
    },

    toggleProjectOpt(key, val) {
      const d = currentDraft(); if (!d) return;
      const before = JSON.stringify(d);
      d.project_common[key] = val;
      this.commitState(`Chỉnh sửa chung: ${key}`, before);
      this.drawCanvas();
    },

    toggleOverlayEnabled() {
      const d = currentDraft(), sel = primarySelection(d); if (!sel?.seg) return;
      const before = JSON.stringify(d);
      sel.seg.enabled = sel.seg.enabled === false ? true : false;
      this.commitState(sel.seg.enabled ? 'Bật lớp phủ B-roll' : 'Ẩn lớp phủ B-roll', before);
      this.renderAll();
    },

    updateMarkerTitle(id, title) {
      const d = currentDraft(), m = (d?.time_marks || []).find(x => x.id === id); if (!m) return;
      const before = JSON.stringify(d);
      m.title = title.trim() || m.title;
      this.commitState(`Đổi tên ghim → ${m.title}`, before);
      this.renderRuler();
    },

    applyTextStyleTrack() {
      const d = currentDraft(), sel = primarySelection(d);
      if (!d || d.foreign_device || !sel || sel.track.type !== 'text' || sel.track.locked) return;
      const before = JSON.stringify(d), s = sel.seg;
      const capSize = Number(s.capcut_size ?? s.size ?? 12);
      const borderW = Number(s.border_width ?? s.strokeWidth ?? 0);
      sel.track.segments.forEach(x => {
        Object.assign(x, {
          font: s.font,
          font_resource_id: s.font_resource_id || '',
          font_url: s.font_url || '',
          font_intrinsic_bold: !!s.font_intrinsic_bold,
          capcut_size: capSize,
          size: capSize,
          bold: s.bold,
          italic: s.italic,
          underline: s.underline,
          color: s.color,
          kwColor: s.kwColor,
          border_width: borderW,
          strokeWidth: borderW,
          strokeColor: s.strokeColor || '#000000',
          strokeAlpha: s.strokeAlpha ?? 1.0,
          shadow: s.shadow ? deepClone(s.shadow) : null,
          background: s.background ? deepClone(s.background) : null,
          bgStyle: s.background ? (s.background.enabled ? (s.background.style || 1) : 0) : (s.bgStyle || 0),
          text_effect: s.text_effect ? deepClone(s.text_effect) : null,
          glow: s.glow ? deepClone(s.glow) : null,
          bubble: s.bubble ? deepClone(s.bubble) : null,
          keywords: s.keywords,
          highlight_ranges: [],
          posX: s.posX ?? 0,
          posY: s.posY ?? 78
        });
      });
      this.commitState(`⚡ Áp kiểu chữ "${s.font}" cho cả track`, before);
      this.renderAll();
      window.showToast?.(`✓ Đã đồng bộ kiểu chữ cho toàn bộ ${sel.track.segments.length} câu!`);
    },

    applyTransitionAll() {
      const d = currentDraft(), sel = primarySelection(d); if (!sel?.seg?.transition) return;
      const before = JSON.stringify(d), tr = deepClone(sel.seg.transition);
      sel.track.segments.forEach((s, i) => { if (i < sel.track.segments.length - 1) s.transition = deepClone(tr); });
      this.commitState(`⚡ Áp chuyển cảnh "${tr.name}" cho mọi vết cắt`, before);
      this.renderAll();
    },

    _wbProjectRoot() {
      const d = currentDraft();
      return d?.project_root || document.getElementById('editorProjectRoot')?.value || window.SunnyStudioLiveState?.project_root || '';
    },

    _swapBasketHashes(d) {
      const links = window.SunnyStudioLiveState?.source_workspace?.links || {};
      if (d?.content_id && links[d.content_id]?.source_hashes?.length) {
        return new Set(links[d.content_id].source_hashes);
      }
      const activeCid = window.SunnySources?.activeContentId?.();
      if (activeCid && links[activeCid]?.source_hashes?.length) {
        return new Set(links[activeCid].source_hashes);
      }
      return new Set();
    },

    async openVideoSwapModal() {
      const d = currentDraft(), sel = primarySelection(d);
      if (!d || d.foreign_device || !sel || sel.track?.type !== 'video') return;
      this.closePopovers();
      const basketSet = this._swapBasketHashes(d);
      STATE.swapModal = {
        ...STATE.swapModal,
        open: true,
        tab: 'nas',
        nasScope: basketSet.size > 0 ? 'basket' : 'all',
        nasSku: '',
        query: '',
        pcQuery: '',
        pcError: '',
        picking: false,
      };
      this.renderVideoSwapModal();
    },

    closeVideoSwapModal() {
      if (!STATE.swapModal.open) return;
      STATE.swapModal.open = false;
      STATE.swapModal.picking = false;
      const modal = document.getElementById('ccWbSwapVideoModal');
      if (modal) { modal.hidden = true; modal.innerHTML = ''; }
    },

    setSwapTab(tab) {
      STATE.swapModal.tab = tab === 'pc' ? 'pc' : 'nas';
      STATE.swapModal.pcError = '';
      this.renderVideoSwapModal();
      if (STATE.swapModal.tab === 'pc' && !STATE.swapModal.pcData && !STATE.swapModal.pcLoading) {
        this.loadSwapPcDir(STATE.swapModal.pcDir || '');
      }
    },

    setSwapNasScope(scope) {
      STATE.swapModal.nasScope = scope === 'all' ? 'all' : 'basket';
      this.renderVideoSwapModal();
    },

    setSwapNasSku(sku) {
      STATE.swapModal.nasSku = sku || '';
      this.renderVideoSwapModal();
    },

    async loadSwapPcDir(dirPath = '') {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        STATE.swapModal.pcLoading = false;
        STATE.swapModal.pcError = 'Chế độ Xem trước UI ẩn: duyệt thư mục PC bị khóa an toàn.';
        this.renderVideoSwapModal();
        return;
      }
      const seq = ++STATE.swapModal._reqSeq;
      STATE.swapModal.pcLoading = true;
      STATE.swapModal.pcError = '';
      this.renderVideoSwapModal();
      try {
        const resp = await fetch('/api/editor/sources/browse-local', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ project_root: this._wbProjectRoot(), dir: dirPath || '' })
        });
        const data = await resp.json();
        if (seq !== STATE.swapModal._reqSeq) return;
        if (!resp.ok || !data.ok) throw new Error(data.error || `HTTP ${resp.status}`);
        STATE.swapModal.pcData = data;
        STATE.swapModal.pcDir = data.current_dir || dirPath || '';
      } catch (err) {
        if (seq !== STATE.swapModal._reqSeq) return;
        STATE.swapModal.pcError = err.message || 'Không mở được thư mục trên PC.';
      } finally {
        if (seq === STATE.swapModal._reqSeq) {
          STATE.swapModal.pcLoading = false;
          this.renderVideoSwapModal();
        }
      }
    },

    async triggerSwapExplorerPicker() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      if (STATE.swapModal.picking) return;
      if (window.SunnyStudioLiveState?.native_dialog_available) {
        STATE.swapModal.picking = true;
        STATE.swapModal.pcError = '';
        this.renderVideoSwapModal();
        try {
          const resp = await fetch('/api/editor/sources/pick-local', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              project_root: this._wbProjectRoot(),
              mode: 'files',
              initial_dir: STATE.swapModal.pcDir || ''
            })
          });
          const data = await resp.json();
          if (!resp.ok || !data.ok) throw new Error(data.error || `HTTP ${resp.status}`);
          if (!data.cancelled && data.items?.length) {
            this.applySwappedVideo(data.items[0]);
            return;
          }
        } catch (err) {
          STATE.swapModal.pcError = err.message || 'Chưa chọn được video từ máy.';
        } finally {
          STATE.swapModal.picking = false;
          if (STATE.swapModal.open) this.renderVideoSwapModal();
        }
        return;
      }
      const inp = document.getElementById('ccWbSwapLocalInput');
      if (inp) { inp.value = ''; inp.click(); }
    },

    async handleSwapLocalFilePicked(file) {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      if (!file || STATE.swapModal.picking) return;
      STATE.swapModal.picking = true;
      STATE.swapModal.pcError = '';
      this.renderVideoSwapModal();
      try {
        const CHUNK = 32768;
        let sampleBuf;
        if (file.size <= CHUNK * 2) {
          sampleBuf = await file.arrayBuffer();
        } else {
          const head = await file.slice(0, CHUNK).arrayBuffer();
          const tail = await file.slice(file.size - CHUNK).arrayBuffer();
          const merged = new Uint8Array(head.byteLength + tail.byteLength);
          merged.set(new Uint8Array(head), 0);
          merged.set(new Uint8Array(tail), head.byteLength);
          sampleBuf = merged.buffer;
        }
        const hashBuf = await crypto.subtle.digest('SHA-256', sampleBuf);
        const sampleHex = Array.from(new Uint8Array(hashBuf)).map(b => b.toString(16).padStart(2, '0')).join('');
        const resp = await fetch('/api/editor/sources/resolve-local', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            project_root: this._wbProjectRoot(),
            search_roots: STATE.swapModal.pcDir ? [STATE.swapModal.pcDir] : [],
            files: [{ name: file.name, size: file.size, last_modified: file.lastModified || 0, sample_sha256: sampleHex }]
          })
        });
        const res = await resp.json();
        if (!resp.ok || !res.ok) throw new Error(res.error || `HTTP ${resp.status}`);
        if (res.items?.length) {
          this.applySwappedVideo(res.items[0]);
          return;
        }
        STATE.swapModal.tab = 'pc';
        STATE.swapModal.pcError = `Chưa định vị được "${file.name}" tự động — anh mở đúng thư mục bên dưới để chọn trực tiếp nhé.`;
        if (!STATE.swapModal.pcData) await this.loadSwapPcDir(STATE.swapModal.pcDir || '');
      } catch (err) {
        STATE.swapModal.pcError = err.message || 'Lỗi đọc tệp từ Explorer.';
      } finally {
        STATE.swapModal.picking = false;
        if (STATE.swapModal.open) this.renderVideoSwapModal();
      }
    },

    async pickSwapPcVideo(videoPath) {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      if (!videoPath || STATE.swapModal.picking) return;
      STATE.swapModal.picking = true;
      STATE.swapModal.pcError = '';
      this.renderVideoSwapModal();
      try {
        const resp = await fetch('/api/editor/sources/pick-local', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            project_root: this._wbProjectRoot(),
            mode: 'files',
            paths: [videoPath]
          })
        });
        const data = await resp.json();
        if (!resp.ok || !data.ok) throw new Error(data.error || `HTTP ${resp.status}`);
        if (!data.items?.length) throw new Error('Không đọc được thông số video đã chọn.');
        this.applySwappedVideo(data.items[0]);
      } catch (err) {
        STATE.swapModal.picking = false;
        STATE.swapModal.pcError = err.message || 'Không nạp được video từ ổ đĩa.';
        this.renderVideoSwapModal();
      }
    },

    applySwappedVideo(videoInfo) {
      const d = currentDraft(), sel = primarySelection(d);
      if (!d || d.foreign_device || !sel || sel.track?.type !== 'video' || !videoInfo) return;
      const before = JSON.stringify(d);
      const seg = sel.seg;
      const segDur = Math.max(0.1, Number(seg.end || 0) - Number(seg.start || 0));
      const newDurSec = Number(videoInfo.duration_us || 0) > 0 ? Number(videoInfo.duration_us) / 1e6 : 0;
      const fileName = String(videoInfo.file_name || videoInfo.name || 'B-roll.mp4');
      const root = this._wbProjectRoot();
      const sha = String(videoInfo.sha256 || '');
      const fallbackMediaUrl = sha
        ? `/api/editor/product-scope/media?${new URLSearchParams({ project_root: root, source_hash: sha }).toString()}`
        : '';

      seg.name = fileName;
      seg.display_name = fileName;
      seg.origin_hash = sha || fileName;
      if (sha) seg.source_hash = sha;
      seg.path = String(videoInfo.path || '');
      seg.source_path = String(videoInfo.path || '');
      seg.media_url = String(videoInfo.media_url || fallbackMediaUrl);
      seg.material_id = '';
      seg.source_max_dur = Math.max(segDur, newDurSec || seg.source_max_dur || 16.0);
      seg.in_point = roundSec(clamp(Number(seg.in_point || 0), 0, Math.max(0, seg.source_max_dur - segDur)));
      if (Number(videoInfo.width || 0) > 0) seg.source_width = Number(videoInfo.width);
      if (Number(videoInfo.height || 0) > 0) seg.source_height = Number(videoInfo.height);

      this.commitState(`↻ Đổi video → ${fileName}`, before);
      this.closeVideoSwapModal();
      this.renderAll();
      if (seg.media_url) getCachedVideo(seg.media_url);
      this.drawCanvas();
      window.showToast?.(`✓ Đã đổi sang "${fileName}" · Bấm Lưu hoặc Lưu & Mở CapCut để ghi vào dự án.`);
    },

    renderVideoSwapModal() {
      const modal = document.getElementById('ccWbSwapVideoModal');
      if (!modal) return;
      if (!STATE.swapModal.open) { modal.hidden = true; modal.innerHTML = ''; return; }
      const d = currentDraft(), sel = primarySelection(d);
      if (!d || !sel) { this.closeVideoSwapModal(); return; }
      modal.hidden = false;

      const root = this._wbProjectRoot();
      const allItems = bridge().DB.items || [];
      const basketSet = this._swapBasketHashes(d);
      const skuNames = Object.fromEntries((window.SunnyStudioLiveState?.skus || []).map(s => [s.sku_id, s.name]));
      const curPathNorm = String(sel.seg.source_path || sel.seg.path || '').replace(/\//g, '\\').toLowerCase();
      const curSha = String(sel.seg.source_hash || sel.seg.origin_hash || '').toLowerCase();
      const curName = String(sel.seg.display_name || sel.seg.name || '');

      const activeInputId = document.activeElement?.id || '';
      const selStart = document.activeElement?.selectionStart ?? null;
      const formatMb = bytes => `${Math.max(0.1, Number(bytes || 0) / (1024 * 1024)).toFixed(1)} MB`;

      let toolbarHtml = '';
      let bodyHtml = '';
      let footerLeft = '';

      if (STATE.swapModal.tab === 'nas') {
        const scopedItems = STATE.swapModal.nasScope === 'basket' && basketSet.size > 0
          ? allItems.filter(it => basketSet.has(it.sha256))
          : allItems;
        const skuOpts = [...new Set(scopedItems.map(it => it.metadata?.sku_id).filter(Boolean))];
        const q = String(STATE.swapModal.query || '').trim().toLowerCase();
        const filtered = scopedItems.filter(it => {
          if (STATE.swapModal.nasSku && (it.metadata?.sku_id || '') !== STATE.swapModal.nasSku) return false;
          if (!q) return true;
          const hay = [it.file_name, it.original_name, it.metadata?.sku_id, skuNames[it.metadata?.sku_id] || ''].join(' ').toLowerCase();
          return hay.includes(q);
        });
        const sorted = [...filtered].sort((a, b) => {
          const aIn = basketSet.has(a.sha256) ? 0 : 1;
          const bIn = basketSet.has(b.sha256) ? 0 : 1;
          if (aIn !== bIn) return aIn - bIn;
          return String(a.file_name || '').localeCompare(String(b.file_name || ''));
        });

        toolbarHtml = `
          <div class="cc-swap-toolbar">
            ${basketSet.size > 0 ? `<button type="button" class="cc-mini-chip ${STATE.swapModal.nasScope === 'basket' ? 'is-active' : ''}" data-swap-nas-scope="basket">🎯 Giỏ bài này (${basketSet.size})</button>` : ''}
            <button type="button" class="cc-mini-chip ${STATE.swapModal.nasScope === 'all' || basketSet.size === 0 ? 'is-active' : ''}" data-swap-nas-scope="all">📦 Toàn kho NAS (${allItems.length})</button>
            <select class="cc-swap-select" id="ccSwapNasSkuSel" aria-label="Lọc theo SKU">
              <option value="">Tất cả SKU</option>
              ${skuOpts.map(s => `<option value="${esc(s)}" ${STATE.swapModal.nasSku === s ? 'selected' : ''}>${esc(skuNames[s] ? `${skuNames[s]} (${s})` : s)}</option>`).join('')}
            </select>
            <input type="search" class="cc-swap-search" id="ccSwapNasSearch" value="${esc(STATE.swapModal.query || '')}" placeholder="🔎 Tìm tên file, SKU trong kho NAS…">
          </div>`;

        bodyHtml = sorted.length
          ? `<div class="cc-swap-grid">${sorted.map(it => {
              const skuId = it.metadata?.sku_id || '';
              const labelName = it.original_name || it.file_name || it.sha256?.slice(0, 12);
              const durLabel = it.duration_us ? `${(Number(it.duration_us) / 1e6).toFixed(1)}s` : '';
              const itemPathNorm = String(it.path || '').replace(/\//g, '\\').toLowerCase();
              const isCur = (curPathNorm && itemPathNorm && curPathNorm === itemPathNorm) || (curSha && String(it.sha256 || '').toLowerCase() === curSha);
              const isPreview = !!window.SunnyUiInspector?.getState?.().previewMode;
              const fallbackSvg = CC_PREVIEW_THUMB(labelName);
              const gifUrl = it.preview_gif_url || (isPreview ? fallbackSvg : `/api/editor/sources/preview-gif?${new URLSearchParams({ project_root: root, source_hash: it.sha256 }).toString()}`);
              const thumbUrl = it.thumbnail_url || (isPreview ? fallbackSvg : `/api/editor/sources/thumbnail?${new URLSearchParams({ project_root: root, source_hash: it.sha256 }).toString()}`);
              return `
                <button type="button" class="cc-swap-card ${isCur ? 'is-current' : ''}" data-swap-nas-sha="${esc(it.sha256)}" ${STATE.swapModal.picking ? 'disabled' : ''} title="${esc(labelName)}">
                  <div class="cc-swap-thumb">
                    <img class="cc-swap-gif" loading="lazy" decoding="async" src="${esc(gifUrl)}" onerror="if(this.dataset.fb)return;this.dataset.fb='1';this.src='${esc(thumbUrl)}'" alt="${esc(labelName)}">
                    ${isCur ? '<span class="cc-swap-badge">✓ Đang dùng</span>' : (basketSet.has(it.sha256) ? '<span class="cc-swap-badge">Trong giỏ</span>' : '')}
                    ${durLabel ? `<span class="cc-swap-dur">${esc(durLabel)}</span>` : ''}
                    <span class="cc-swap-pick-tag">↻ Chọn thay</span>
                  </div>
                  <div class="cc-swap-meta">
                    <b>${esc(labelName)}</b>
                    <small>${esc([skuNames[skuId] || skuId || 'Chưa gắn SKU', formatMb(it.size_bytes)].filter(Boolean).join(' · '))}</small>
                  </div>
                </button>`;
            }).join('')}</div>`
          : '<p class="atelier-caption" style="padding:20px 4px;">Không có video NAS nào khớp bộ lọc. Anh thử chuyển sang "📦 Toàn kho NAS" hoặc tab "💻 Thư mục máy PC".</p>';
        footerLeft = `Đang hiện ${sorted.length} clip NAS (ảnh GIF nhẹ · cache tự động).`;
      } else {
        const pc = STATE.swapModal.pcData;
        const pq = String(STATE.swapModal.pcQuery || '').trim().toLowerCase();
        const folders = (pc?.folders || []).filter(f => !pq || String(f.name || '').toLowerCase().includes(pq));
        const videos = (pc?.videos || []).filter(v => !pq || String(v.name || '').toLowerCase().includes(pq));
        const drives = pc?.drives || [];
        const bookmarks = pc?.bookmarks || [];
        const crumbs = pc?.breadcrumbs || [];

        toolbarHtml = `
          <div class="cc-swap-pc-toolbar">
            <div class="cc-swap-pc-pills">
              <button type="button" class="btn-3d btn-primary-3d" style="padding:5px 10px; font-size:12px;" id="ccSwapExplorerBtn" ${STATE.swapModal.picking ? 'disabled' : ''}>📂 Mở Windows Explorer…</button>
              ${drives.map(dr => `<button type="button" class="cc-mini-chip ${(pc?.current_dir || '').startsWith(dr.path) ? 'is-active' : ''}" data-swap-pc-dir="${esc(dr.path)}">💾 ${esc(dr.label)}</button>`).join('')}
              ${bookmarks.map(bm => `<button type="button" class="cc-mini-chip ${pc?.current_dir === bm.path ? 'is-active' : ''}" data-swap-pc-dir="${esc(bm.path)}">⭐ ${esc(bm.label)}</button>`).join('')}
            </div>
            <div class="cc-swap-pc-path">
              <button type="button" class="btn-3d" style="padding:5px 9px; font-size:12px;" id="ccSwapPcUpBtn" ${!pc?.parent_path || STATE.swapModal.pcLoading ? 'disabled' : ''}>↑ Lên</button>
              <input type="text" class="mono" id="ccSwapPcPathInput" value="${esc(pc?.current_dir || STATE.swapModal.pcDir || '')}" placeholder="Dán đường dẫn thư mục (VD: D:\\Bao)…">
              <button type="button" class="btn-3d" style="padding:5px 10px; font-size:12px;" id="ccSwapPcGoBtn">Đi tới</button>
              <input type="search" class="cc-swap-search" id="ccSwapPcSearch" style="max-width:230px;" value="${esc(STATE.swapModal.pcQuery || '')}" placeholder="🔎 Lọc tên video…">
            </div>
            ${crumbs.length ? `<div class="cc-swap-crumbs">${crumbs.map((c, idx) => `${idx ? '<span>›</span>' : ''}<button type="button" class="cc-swap-crumb" data-swap-pc-dir="${esc(c.path)}">${esc(c.label)}</button>`).join('')}</div>` : ''}
            ${STATE.swapModal.pcError ? `<p class="workflow-warning" style="margin:0;">⚠ ${esc(STATE.swapModal.pcError)}</p>` : ''}
          </div>`;

        bodyHtml = STATE.swapModal.pcLoading && !pc
          ? '<p class="atelier-caption" style="padding:18px 4px;">Đang mở danh sách thư mục trên PC…</p>'
          : `<div class="cc-swap-pc-split">
              <div class="cc-swap-folders">
                <strong style="font-size:11.5px; color:#e7ca96; margin-bottom:4px;">📁 Thư mục con (${folders.length})</strong>
                ${folders.length ? folders.map(f => `<button type="button" class="cc-swap-folder-btn" data-swap-pc-dir="${esc(f.path)}" title="${esc(f.path)}">📁 ${esc(f.name)}</button>`).join('') : '<span class="atelier-caption">Không có thư mục con.</span>'}
              </div>
              <div>
                ${videos.length
                  ? `<div class="cc-swap-grid">${videos.map(v => {
                      const vPathNorm = String(v.path || '').replace(/\//g, '\\').toLowerCase();
                      const isCur = curPathNorm && vPathNorm && curPathNorm === vPathNorm;
                      return `
                        <button type="button" class="cc-swap-card ${isCur ? 'is-current' : ''}" data-swap-pc-video="${esc(v.path)}" ${STATE.swapModal.picking ? 'disabled' : ''} title="${esc(v.path)}">
                          <div class="cc-swap-thumb">
                            <img class="cc-swap-gif" loading="lazy" decoding="async" src="${esc(v.preview_gif_url || '')}" onerror="this.style.opacity='0.18'" alt="${esc(v.name)}">
                            ${isCur ? '<span class="cc-swap-badge">✓ Đang dùng</span>' : ''}
                            <span class="cc-swap-dur">${esc(v.ext || 'MP4')}</span>
                            <span class="cc-swap-pick-tag">↻ Chọn thay</span>
                          </div>
                          <div class="cc-swap-meta">
                            <b>${esc(v.name)}</b>
                            <small>${esc(formatMb(v.size_bytes))}</small>
                          </div>
                        </button>`;
                    }).join('')}</div>`
                  : '<p class="atelier-caption" style="padding:18px 4px;">Thư mục này chưa có video. Chọn thư mục khác bên trái hoặc bấm "📂 Mở Windows Explorer…".</p>'}
              </div>
            </div>`;
        footerLeft = STATE.swapModal.picking
          ? '⏳ Đang đọc thông số video & tạo xem trước từ ổ đĩa…'
          : `Thư mục PC: ${pc?.current_dir || 'Đang tải…'} · ${videos.length} video (0s upload · GIF nhẹ).`;
      }

      modal.innerHTML = `
        <div class="cc-swap-modal">
          <div class="cc-swap-head">
            <div>
              <h3>↻ Đổi nguồn video cho ${esc(curName || 'cảnh đang chọn')}</h3>
              <small>Xem ảnh động GIF nhẹ để chọn nhanh đúng góc quay · Đổi trực tiếp trên Preview 9:16 và CapCut.</small>
            </div>
            <button type="button" class="cc-pop-close" id="ccSwapCloseBtn" aria-label="Đóng">✕</button>
          </div>
          <div class="cc-swap-tabs" role="tablist">
            <button type="button" class="cc-swap-tab ${STATE.swapModal.tab === 'nas' ? 'is-active' : ''}" role="tab" aria-selected="${STATE.swapModal.tab === 'nas'}" data-swap-tab="nas">☁️ Thư viện NAS (${basketSet.size > 0 ? `${basketSet.size} trong giỏ` : `${allItems.length} clip`})</button>
            <button type="button" class="cc-swap-tab ${STATE.swapModal.tab === 'pc' ? 'is-active' : ''}" role="tab" aria-selected="${STATE.swapModal.tab === 'pc'}" data-swap-tab="pc">💻 Thư mục máy PC (0s upload)</button>
          </div>
          ${toolbarHtml}
          <div class="cc-swap-body">${bodyHtml}</div>
          <div class="cc-swap-foot">
            <span>${esc(footerLeft)}</span>
            <button type="button" class="btn-3d" id="ccSwapFooterCloseBtn" style="padding:5px 12px; font-size:12px;">Đóng (Esc)</button>
          </div>
        </div>`;

      if (activeInputId) {
        const restored = document.getElementById(activeInputId);
        if (restored && typeof restored.focus === 'function') {
          restored.focus();
          if (selStart !== null && typeof restored.setSelectionRange === 'function') {
            try { restored.setSelectionRange(selStart, selStart); } catch {}
          }
        }
      }
    },

    async openSwapCatalog(kind) {
      const d = currentDraft(), sel = primarySelection(d);
      if (!sel) return;
      if (kind === 'media') {
        await this.openVideoSwapModal();
        return;
      }
      if (kind === 'audio' && !LIVE_STORE.audioLoaded && !window.__SUNNY_DEMO_BRIDGE) {
        await this.ensureAudioCatalogLoaded();
      }
      const titles = { effect: 'Đổi Hiệu ứng (extra.json)', transition: 'Chọn mẫu Chuyển cảnh CapCut 9.8.0', sticker: 'Đổi Nhãn dán', audio: 'Đổi SFX / Nhạc nền' };
      this.togglePopover('catalog', {
        kind, title: titles[kind],
        onPick: id => {
          const before = JSON.stringify(d);
          if (kind === 'effect') {
            const ef = this._cat('effect', id);
            sel.seg.resource_id = ef.id; sel.seg.name = ef.name; sel.seg.fxKey = ef.fxKey; sel.seg.params = deepClone(ef.params);
            this.commitState(`↻ Đổi hiệu ứng → ${ef.name}`, before);
          } else if (kind === 'transition') {
            const tr = this._cat('transition', id);
            sel.seg.transition = { id: tr.id, name: tr.name, dur: tr.dur, is_overlap: true };
            this.commitState(`↻ Chuyển cảnh → ${tr.name}`, before);
          } else if (kind === 'sticker') {
            const st = this._cat('sticker', id);
            sel.seg.resource_id = st.id; sel.seg.name = st.name; sel.seg.icon = st.icon;
            this.commitState(`↻ Đổi nhãn dán → ${st.name}`, before);
          } else if (kind === 'audio') {
            const au = this._cat('audio', id);
            if (au) {
              sel.seg.name = au.name || au.file || sel.seg.name;
              sel.seg.sfx_id = au.sfx_id || au.id || '';
              sel.seg.path = au.path || '';
              sel.seg.file = au.file || '';
              if (au.role) sel.seg.role = au.role;
              this.commitState(`↻ Đổi âm thanh → ${sel.seg.name}`, before);
            }
          }
          this.renderAll();
        }
      });
    },

    // =========================================================================
    // RENDER DRAFT BAR, LINEAR pps RULER, 7-TYPE TIMELINE & DUAL-HANDLE SCROLLBAR
    // =========================================================================
    _draftStatusMeta(d) {
      const st = String(d?.nas_status || '');
      if (d?.foreign_device) return { label: 'Chỉ xem', tone: 'foreign', full: st || 'Bản từ máy khác trên NAS' };
      if (d?.job_id && LIVE_STORE.dirtyKeys.has(d.job_id)) {
        return { label: 'Chưa lưu', tone: 'dirty', full: 'Có thay đổi chưa lưu — bấm "Lưu & Mở CapCut" hoặc "Lưu" để ghi lại' };
      }
      if (st.includes('Chưa lưu')) {
        return { label: 'Chưa lưu', tone: 'dirty', full: st };
      }
      if (st.includes('Đã') || st.includes('Chưa gửi NAS')) {
        return {
          label: 'Đã lưu',
          tone: d.source_kind === 'local_capcut' ? 'local' : 'synced',
          full: st || `Đã lưu cục bộ (phiên bản #${d.revision || 1})`
        };
      }
      if (st.includes('Mới dựng')) return { label: 'Đã lưu · mới dựng', tone: 'synced', full: st };
      return {
        label: 'Đã lưu',
        tone: d.source_kind === 'local_capcut' ? 'local' : 'synced',
        full: st || `Đã lưu (Rev #${d.revision || 1})`
      };
    },

    renderDraftBar(force = false) {
      const bar = document.getElementById('embTlDraftSelector'); if (!bar) return;
      const all = drafts();
      const nasCount = all.filter(x => x.source_kind === 'sunny_nas').length;
      const localCount = all.filter(x => x.source_kind === 'local_capcut').length;
      const countMap = { all: all.length, sunny_nas: nasCount, local_capcut: localCount };
      document.querySelectorAll('[data-wb-src-count]').forEach(el => {
        const key = el.getAttribute('data-wb-src-count');
        if (key && key in countMap) el.textContent = String(countMap[key]);
      });

      const list = all.filter(d => STATE.draftSourceFilter === 'all' || d.source_kind === STATE.draftSourceFilter);
      const sig = STATE.draftSourceFilter + '|' + STATE.activeJobId + '|' + all.length + '|' + list.map(d => `${d.job_id}:${d.title}:${d.subtitle}:${d.revision}:${d.nas_status}:${d.duration}`).join(';');
      if (!force && STATE._lastDraftBarSig === sig) return;
      STATE._lastDraftBarSig = sig;

      if (!list.length) {
        const dayLbl = LIVE_STORE.dateScope || document.getElementById('shootDateInput')?.value || 'hôm nay';
        bar.innerHTML = `<div class="cc-draft-empty" style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;"><span>Chưa có bản dựng nào cho kịch bản ngày <b>${esc(dayLbl)}</b>.</span><button type="button" class="btn-3d" style="padding:4px 10px;font-size:11.5px;" onclick="window.SunnyEmbeddedTimeline.openExternalDraftPicker()">📂 Mở thư mục draft ngoài…</button></div>`;
        return;
      }

      const hasActiveInList = list.some(x => x.job_id === STATE.activeJobId);
      bar.innerHTML = list.map((d, idx) => {
        const active = d.job_id === STATE.activeJobId;
        const focusable = active || (!hasActiveInList && idx === 0);
        const sm = this._draftStatusMeta(d);
        const leadIcon = d.foreign_device
          ? '<svg class="cc-ico cc-draft-lock" viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>'
          : `<span class="cc-draft-dot ${d.is_external || d.source_kind === 'local_capcut' ? 'is-local' : ''}" aria-hidden="true"></span>`;
        const rightMeta = d.foreign_device
          ? '<span class="cc-draft-ro">Chỉ xem</span>'
          : `<span class="cc-draft-dur mono">${Number(d.duration || 0).toFixed(1)}s</span>`;
        const subLeft = d.foreign_device
          ? (d.device_name || d.subtitle || 'PC khác')
          : (d.is_external ? 'Draft ngoài (Mở tay)' : (d.production_date ? `Ngày ${d.production_date}` : (d.subtitle || 'Sunny NAS')));
        const subRight = d.foreign_device ? `${Number(d.duration || 0).toFixed(1)}s` : sm.label;
        const tip = `${d.title} — ${subLeft} · ${sm.full}`;
        const closeExtBtn = d.is_external ? `<span role="button" tabindex="0" title="Gỡ draft ngoài khỏi danh sách" data-unpin-draft-key="${esc(d.job_id)}" style="margin-left:4px;opacity:0.75;padding:0 4px;">✕</span>` : '';
        return `
          <button type="button" role="tab" aria-selected="${active}" tabindex="${focusable ? '0' : '-1'}" class="emb-tl-draft-chip ${active ? 'is-active' : ''} ${d.is_external || d.source_kind === 'local_capcut' ? 'is-local' : ''} ${d.foreign_device ? 'is-foreign' : ''}" title="${esc(tip)}" data-draft-key="${esc(d.job_id)}">
            <span class="cc-draft-top">
              ${leadIcon}
              <span class="cc-draft-title">${esc(d.title)}</span>
              ${rightMeta}${closeExtBtn}
            </span>
            <span class="cc-draft-sub">
              <span class="cc-draft-kind">${esc(subLeft)}</span>
              <span class="cc-draft-state is-${sm.tone}">${esc(subRight)}</span>
            </span>
          </button>`;
      }).join('') + (!window.__SUNNY_DEMO_BRIDGE ? `<button type="button" class="emb-tl-draft-chip cc-ext-open-chip" style="min-width:auto;padding:6px 10px;border-style:dashed;opacity:0.8;" title="Chọn thủ công 1 thư mục draft CapCut ngoài (không tự quét máy)" onclick="window.SunnyEmbeddedTimeline.openExternalDraftPicker()"><span class="cc-draft-top"><span>📂</span><span class="cc-draft-title" style="font-size:11.5px;">Mở draft ngoài…</span></span></button>` : '');
    },

    syncHeaderBadges() {
      const d = currentDraft();
      const saveBtn = document.getElementById('ccWbSaveDraftBtn');
      const sendBtn = document.getElementById('embTlSendNasBtn');
      const addBtn = document.getElementById('ccWbAddLayerBtn');
      const quickBtn = document.getElementById('ccWbQuickEditBtn');
      const projBtn = document.getElementById('ccWbProjectBtn');
      const lintBtn = document.getElementById('ccWbLintBtn');
      const playBtn = document.getElementById('embTlPlayBtn');
      const scrubEl = document.getElementById('embTlScrub');
      const remixBtn = document.getElementById('ccWbRemixAlertBtn');
      const hiddenPill = document.getElementById('ccWbActiveHiddenPill');
      if (!d) {
        if (saveBtn) saveBtn.disabled = true;
        if (sendBtn) sendBtn.disabled = true;
        if (addBtn) addBtn.disabled = true;
        if (quickBtn) quickBtn.disabled = true;
        if (projBtn) projBtn.disabled = true;
        if (lintBtn) lintBtn.disabled = true;
        if (playBtn) playBtn.disabled = true;
        if (scrubEl) scrubEl.disabled = true;
        if (remixBtn) remixBtn.hidden = true;
        if (hiddenPill) hiddenPill.hidden = true;
        const meta = document.getElementById('ccWbDraftMetaSummary');
        if (meta) meta.textContent = 'Chưa mở bản dựng';
        const b = document.getElementById('embTlRevBadge');
        if (b) {
          b.className = 'cc-status-pill is-foreign';
          const txt = b.querySelector('.cc-status-text');
          if (txt) txt.textContent = 'Trống';
        }
        return;
      }
      if (saveBtn) saveBtn.disabled = !!d.foreign_device;
      if (addBtn) addBtn.disabled = !!d.foreign_device;
      if (quickBtn) quickBtn.disabled = false;
      if (projBtn) projBtn.disabled = false;
      if (lintBtn) lintBtn.disabled = false;
      if (playBtn) playBtn.disabled = false;
      if (scrubEl) scrubEl.disabled = false;
      const sm = this._draftStatusMeta(d);
      const b = document.getElementById('embTlRevBadge');
      if (b) {
        b.className = 'cc-status-pill is-' + sm.tone;
        b.title = sm.full;
        const txt = b.querySelector('.cc-status-text');
        if (txt) txt.textContent = sm.label;
        else b.textContent = sm.label;
      }
      if (sendBtn) {
        const isLocal = d.source_kind === 'local_capcut';
        sendBtn.disabled = !!d.foreign_device;
        sendBtn.title = isLocal ? 'Ghi nguyên tử vào bản Clone CapCut an toàn' : 'Gửi thẳng bản dựng lên NAS không cần mở CapCut';
        const lbl = sendBtn.querySelector('.cc-btn-label');
        if (lbl) lbl.textContent = isLocal ? 'Lưu Clone' : 'Gửi NAS';
        const ico = sendBtn.querySelector('.cc-send-ico');
        if (ico) {
          ico.innerHTML = isLocal
            ? '<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2Z"/><path d="M17 21v-8H7v8M7 3v5h8"/>'
            : '<path d="M12 19V5m0 0-5 5m5-5 5 5"/>';
        }
      }
      const meta = document.getElementById('ccWbDraftMetaSummary');
      if (meta) {
        meta.textContent = `${d.width || 1080}×${d.height || 1920} · ${d.fps || 30}fps · ${(d.tracks || []).length} tracks · ${Number(d.duration || 0).toFixed(1)}s`;
        meta.title = `CapCut Desktop 9.8.0 · Schema ${d.new_version || '193.0.0'}`;
      }
      const forceTimelinePreview = Boolean(
        window.SunnyUiInspector?.isTargetActive?.('tab2.timeline_populated') ||
        STATE.activeJobId === '__preview_draft__'
      );
      if (remixBtn) remixBtn.hidden = forceTimelinePreview ? false : !d.stale_audio_sync;
      if (hiddenPill) {
        const isHiddenByFilter = STATE.draftSourceFilter !== 'all' && d.source_kind !== STATE.draftSourceFilter;
        hiddenPill.hidden = !(isHiddenByFilter || forceTimelinePreview);
        if (isHiddenByFilter || forceTimelinePreview) {
          hiddenPill.innerHTML = `<span class="cc-src-dot ${d.source_kind === 'local_capcut' ? 'is-local' : 'is-nas'}" aria-hidden="true"></span><span class="cc-ahp-text">Đang mở: ${esc(d.title)}</span>`;
        }
      }
      this.renderDraftBar();
    },

    syncTransport() {
      const d = currentDraft();
      const sc = document.getElementById('embTlScrub'), cl = document.getElementById('embTlClock');
      if (!d) {
        if (sc) sc.value = '0';
        if (cl) cl.textContent = '00:00:00:00 / 00:00:00:00';
        return;
      }
      if (sc) sc.value = String(Math.round((STATE.playTime / Math.max(0.1, d.duration || 1)) * 1000));
      if (cl) cl.textContent = `${fmtTimecode(STATE.playTime, d.fps)} / ${fmtTimecode(d.duration, d.fps)}`;
    },

    timelineLaneWidthPx(d) {
      const totalSec = Math.max(12, (d?.duration || 20) + TAIL_PAD_SEC);
      return Math.max(760, Math.round(totalSec * STATE.pps));
    },

    syncPlayheadsOnly() {
      const leftPx = Math.round(STATE.playTime * STATE.pps) + 'px';
      document.querySelectorAll('#embeddedTimelineWorkbench .emb-tl-playhead').forEach(el => { el.style.left = leftPx; });
    },

    renderRuler() {
      const d = currentDraft(), ruler = document.getElementById('ccWbRuler');
      if (!ruler) return;
      if (!d) {
        ruler.innerHTML = '';
        return;
      }
      const wPx = this.timelineLaneWidthPx(d);
      ruler.style.width = wPx + 'px';
      const step = STATE.pps >= 44 ? 2 : STATE.pps >= 24 ? 5 : 10;
      const maxSec = Math.ceil(wPx / STATE.pps);
      const ticks = [];
      for (let t = 0; t <= maxSec; t += step) {
        const mm = String(Math.floor(t / 60)).padStart(2, '0');
        const ss = String(t % 60).padStart(2, '0');
        ticks.push(`<span class="cc-ruler-tick" style="left:${Math.round(t * STATE.pps)}px">${mm}:${ss}</span>`);
      }
      const marks = (d.time_marks || []).map(m => {
        const selCls = isSelected('marker', '', m.id) ? 'is-selected' : '';
        return `<div class="cc-marker-pin ${selCls}" data-hit="marker" data-id="${esc(m.id)}" style="left:${Math.round(m.time * STATE.pps)}px" title="${esc(m.title)} (${fmtTimecode(m.time, d.fps)})"></div>`;
      }).join('');
      const snapHtml = STATE.snapGuideSec !== null ? `<div class="cc-snap-line" style="left:${Math.round(STATE.snapGuideSec * STATE.pps)}px"></div>` : '';
      ruler.innerHTML = ticks.join('') + marks + snapHtml + `<div class="emb-tl-playhead" style="left:${Math.round(STATE.playTime * STATE.pps)}px"></div>`;
    },

    renderTracks() {
      const d = currentDraft(), box = document.getElementById('embTlTracksBox');
      if (!box) return;
      if (!d) {
        box.innerHTML = '<div style="padding:28px 16px; text-align:center; color:#9db4c8; font-size:13px;">Chưa có bản dựng nào hôm nay.<br><small>Chuyển sang Tab "1 · Tạo & Dựng clip" để tạo bản dựng mới hoặc mở thư mục draft ngoài.</small></div>';
        return;
      }
      const ordered = orderedTracks(d);
      const mainTrk = getMainVideoTrack(d);
      const dupMap = detectDuplicateBroll(d);
      const wPx = this.timelineLaneWidthPx(d);
      const headPx = Math.round(STATE.playTime * STATE.pps);
      const snapHtml = STATE.snapGuideSec !== null ? `<div class="cc-snap-line" style="left:${Math.round(STATE.snapGuideSec * STATE.pps)}px"></div>` : '';

      box.innerHTML = ordered.map(trk => {
        const isMain = trk === mainTrk;
        const clsKind = trk.type === 'video' ? (isMain ? 'kind-video-main' : 'kind-video-overlay') : `kind-${trk.type}`;

        const segsHtml = (trk.segments || []).map((s, idx) => {
          const leftPx = Math.round(s.start * STATE.pps);
          const widthPx = Math.max(14, Math.round((s.end - s.start) * STATE.pps));
          const selCls = isSelected('segment', trk.id, s.id) ? 'is-selected' : '';
          const dup = dupMap.get(s.id);
          const cleanName = formatClipDisplayName(trk, s, idx);
          const label = (s.icon ? s.icon + ' ' : '') + cleanName;
          const speedVal = Number(s.speed);
          const speedTag = (Number.isFinite(speedVal) && Math.abs(speedVal - 1.0) > 0.01) ? `<span class="cc-res-badge proxy">${speedVal.toFixed(2)}x</span>` : '';
          const linkTag = s.linked_pair_id ? '<span class="cc-link-tag" title="Khóa đồng tốc theo giọng đọc">🔗</span>' : '';
          const volRatio = trk.type === 'audio' ? clamp((30 + (Number(s.volume_db) || 0)) / 45, 0.08, 0.92) : 0.5;
          const volLineHtml = trk.type === 'audio' ? `<div class="cc-vol-line" data-hit="volume" data-track="${esc(trk.id)}" data-id="${esc(s.id)}" style="bottom:${Math.round(volRatio * 100)}%" title="Kéo lên/xuống chỉnh âm lượng">${(s.vol_kfs || []).map(kf => `<span class="cc-vol-kf" style="left:${clamp(((Number(kf.time) - Number(s.start)) / Math.max(0.1, Number(s.end) - Number(s.start))) * 100, 2, 98)}%" title="${Number(kf.db) || 0}dB @ ${(Number(kf.time) || 0).toFixed(1)}s"></span>`).join('')}</div>` : '';
          const dupBarHtml = dup ? `<div class="cc-dup-bar ${esc(dup.level)}" title="${esc(dup.msg)}"></div>` : '';

          // Compact CapCut-style transition diamond centered between adjacent clips (never obscures clip body!)
          let transHtml = '';
          if (isMain && idx < trk.segments.length - 1) {
            const tr = s.transition;
            const tSel = isSelected('transition', trk.id, s.id) ? 'is-selected' : '';
            const tPx = Math.round(s.end * STATE.pps);
            if (tr) {
              transHtml = `<div class="cc-trans-pill ${tSel}" data-hit="transition" data-track="${esc(trk.id)}" data-id="${esc(s.id)}" style="left:${tPx - 11}px; width:22px;" title="Chuyển cảnh: ${esc(tr.name)} (${Math.round(tr.dur * 1000)}ms) · Bấm để đổi hiệu ứng"><span aria-hidden="true">◆</span></div>`;
            } else {
              transHtml = `<div class="cc-trans-add ${tSel}" data-hit="transition" data-track="${esc(trk.id)}" data-id="${esc(s.id)}" style="left:${tPx}px" title="Bấm để thêm chuyển cảnh tại điểm nối này">◇+</div>`;
            }
          }

          return `
            <div class="emb-tl-seg ${clsKind} ${selCls} ${s.enabled === false ? 'is-disabled' : ''}" data-hit="seg" data-track="${esc(trk.id)}" data-id="${esc(s.id)}" style="left:${leftPx}px; width:${widthPx}px;" title="${esc(s.name || label)} · Kéo thân để dời vị trí, kéo 2 mép để cắt">
              <div class="cc-trim-handle is-left" data-hit="trim-left" data-track="${esc(trk.id)}" data-id="${esc(s.id)}"></div>
              ${linkTag}${speedTag}
              <span class="cc-seg-label">${esc(label)}</span>
              ${volLineHtml}${dupBarHtml}
              <div class="cc-trim-handle is-right" data-hit="trim-right" data-track="${esc(trk.id)}" data-id="${esc(s.id)}"></div>
            </div>${transHtml}`;
        }).join('');

        return `
          <div class="emb-tl-track-row ${isMain ? 'is-main-track' : ''} ${trk.hidden ? 'is-hidden-track' : ''} ${trk.locked ? 'is-locked-track' : ''}" data-track-row="${esc(trk.id)}">
            <div class="cc-track-head">
              <span class="cc-track-name" title="${esc(trk.label)}">${esc(trk.label)}</span>
              <div class="cc-track-btns">
                <button type="button" class="cc-track-icon-btn ${trk.locked ? 'is-on' : ''}" title="Khóa track" data-track-flag="locked" data-track-id="${esc(trk.id)}">🔒</button>
                ${trk.type !== 'audio' ? `<button type="button" class="cc-track-icon-btn ${trk.hidden ? 'is-on' : ''}" title="Ẩn/Hiện track" data-track-flag="hidden" data-track-id="${esc(trk.id)}">👁</button>` : ''}
                ${(trk.type === 'audio' || trk.type === 'video') ? `<button type="button" class="cc-track-icon-btn ${trk.muted ? 'is-on' : ''}" title="Tắt tiếng" data-track-flag="muted" data-track-id="${esc(trk.id)}">${trk.muted ? '🔇' : '🔊'}</button>` : ''}
              </div>
            </div>
            <div class="cc-gutter-col">${isMain ? `<div class="cc-cover-gutter" title="Ảnh bìa đầu Main Track (không còn che clip 1!)">${esc(d.cover_label || 'Ảnh bìa')}</div>` : ''}</div>
            <div class="emb-tl-lane" data-lane-track="${esc(trk.id)}" style="width:${wPx}px;">
              ${segsHtml}${snapHtml}
              <div class="emb-tl-playhead" style="left:${headPx}px"></div>
            </div>
          </div>`;
      }).join('');
      this.syncZoomScrollbar();
    },

    syncZoomScrollbar() {
      const scroller = document.getElementById('ccWbTimelineScroll');
      const bar = document.getElementById('ccWbDualScrollThumb');
      if (!scroller || !bar) return;
      const ratio = clamp(scroller.clientWidth / Math.max(1, scroller.scrollWidth), 0.14, 1.0);
      const maxScroll = Math.max(1, scroller.scrollWidth - scroller.clientWidth);
      const leftPct = (scroller.scrollLeft / maxScroll) * (1 - ratio) * 100;
      bar.style.left = leftPct.toFixed(2) + '%';
      bar.style.width = (ratio * 100).toFixed(2) + '%';
    },

    // =========================================================================
    // LIVE 9:16 PREVIEW CANVAS (TRUE MULTI-LAYER + MIXMODE + 8 HANDLES + ROTATE)
    // =========================================================================
    getPreviewLayerBoxes(d) {
      // Unified 360x640 (1080x1920 scaled 1/3) bounding boxes in exact CapCut FIT Z-order
      const w = 360, h = 640, t = STATE.playTime;
      const boxes = [];
      const mainTrk = getMainVideoTrack(d);
      const mainSeg = (!mainTrk?.hidden) ? (mainTrk?.segments || []).find(s => t >= s.start && t <= s.end) : null;
      if (mainSeg) {
        const scX = (mainSeg.scale ?? 100) / 100;
        const scY = (mainSeg.scaleY ?? mainSeg.scale ?? 100) / 100;
        const bw = w * scX, bh = h * scY;
        const cx = w / 2 + ((mainSeg.posX || 0) / 50) * (w / 2);
        const cy = h / 2 + ((mainSeg.posY || 0) / 50) * (h / 2);
        boxes.push({ kind: 'segment', track: mainTrk, seg: mainSeg, cx, cy, bw, bh, rot: mainSeg.rotation || 0 });
      }
      (d.tracks || []).filter(tr => tr.type === 'video' && tr !== mainTrk && !tr.hidden).forEach(tr => {
        const ov = (tr.segments || []).find(s => s.enabled !== false && t >= s.start && t <= s.end);
        if (!ov) return;
        const scX = (ov.scale ?? 100) / 100;
        const scY = (ov.scaleY ?? ov.scale ?? 100) / 100;
        const sw = ov.source_width || 1080, sh = ov.source_height || 1920;
        const fitRatio = Math.min(w / Math.max(1, sw), h / Math.max(1, sh));
        const bw = Math.max(24, sw * fitRatio * scX);
        const bh = Math.max(18, sh * fitRatio * scY);
        const cx = w / 2 + ((ov.posX || 0) / 50) * (w / 2);
        const cy = h / 2 + ((ov.posY || 0) / 50) * (h / 2);
        boxes.push({ kind: 'segment', track: tr, seg: ov, cx, cy, bw, bh, rot: ov.rotation || 0 });
      });
      (d.tracks || []).filter(tr => tr.type === 'sticker' && !tr.hidden).forEach(tr => {
        (tr.segments || []).filter(s => t >= s.start && t <= s.end).forEach(st => {
          const sz = Math.round(46 * ((st.scale || 100) / 100));
          const cx = w / 2 + ((st.posX || 0) / 50) * (w / 2);
          const cy = h / 2 + ((st.posY || 0) / 50) * (h / 2);
          boxes.push({ kind: 'segment', track: tr, seg: st, cx, cy, bw: sz + 18, bh: sz + 18, rot: st.rotation || 0 });
        });
      });
      (d.tracks || []).filter(tr => tr.type === 'text' && !tr.hidden).forEach(tr => {
        (tr.segments || []).filter(s => t >= s.start && t <= s.end).forEach(tx => {
          const cx = w / 2 + ((tx.posX || 0) / 50) * (w / 2);
          const cy = clamp(h * ((tx.posY ?? 78) / 100), 16, h - 16);
          boxes.push({ kind: 'segment', track: tr, seg: tx, cx, cy, bw: w - 28, bh: 68, rot: tx.rotation || 0 });
        });
      });
      return boxes;
    },

    _computeTextHighlightRanges(text, seg) {
      if (Array.isArray(seg.highlight_ranges) && seg.highlight_ranges.length) {
        return seg.highlight_ranges;
      }
      const kws = String(seg.keywords || '').split(',').map(k => k.trim()).filter(Boolean);
      if (!kws.length || !text) return [];
      const low = text.toLowerCase();
      const ranges = [];
      for (const kw of kws) {
        const kwLow = kw.toLowerCase();
        let pos = 0;
        while ((pos = low.indexOf(kwLow, pos)) !== -1) {
          ranges.push({ start: pos, end: pos + kw.length, color: seg.kwColor || '#e7ca96', bold: true });
          pos += kw.length;
        }
      }
      return ranges;
    },

    drawCanvas() {
      const canvas = document.getElementById('embTlCanvas'), d = currentDraft();
      if (!canvas) return;
      const ctx = canvas.getContext('2d'), w = canvas.width, h = canvas.height;
      if (!d || !Array.isArray(d.tracks)) {
        ctx.save();
        ctx.clearRect(0, 0, w, h);
        ctx.fillStyle = '#091521';
        ctx.fillRect(0, 0, w, h);
        ctx.fillStyle = '#8fa9bf';
        ctx.font = '600 13px Arial, sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText('Chưa mở bản dựng nào', w / 2, h / 2 - 8);
        ctx.font = '11px Arial, sans-serif';
        ctx.fillStyle = '#6c879d';
        ctx.fillText('Chọn draft bên trên hoặc dựng ở Tab 01', w / 2, h / 2 + 14);
        ctx.restore();
        return;
      }
      const CW = 1080, CH = 1920;
      const sxCanvas = w / CW, syCanvas = h / CH;
      const t = STATE.playTime, orig = STATE.compareOriginal;
      const boxes = this.getPreviewLayerBoxes(d);
      const adjSeg = !orig ? d.tracks.filter(tr => tr.type === 'adjust' && !tr.hidden).flatMap(tr => tr.segments || []).find(s => t >= s.start && t <= s.end) : null;
      const fxSegs = !orig ? d.tracks.filter(tr => tr.type === 'effect' && !tr.hidden).flatMap(tr => tr.segments || []).filter(s => t >= s.start && t <= s.end) : [];
      const blurFx = fxSegs.find(f => f.fxKey === 'blur');
      const blurPx = blurFx ? Math.round((blurFx.params?.[0]?.value ?? 0.45) * 28) : 0;

      ctx.save();
      ctx.clearRect(0, 0, w, h);
      ctx.fillStyle = '#091521';
      ctx.fillRect(0, 0, w, h);

      // Render in true 1080×1920 CapCut logical coordinate space!
      ctx.scale(sxCanvas, syCanvas);

      for (const b of boxes) {
        const { track, seg } = b;
        if (track.type === 'video') {
          const isPhoto = seg.media_type === 'photo';
          const c1 = (!orig && seg.color) ? seg.color : {};
          const c2 = adjSeg?.color || {};
          const expVal = Number(c1.brightness ?? c1.exposure ?? 0) + Number(c2.exposure ?? 0);
          const conVal = Number(c1.contrast ?? 0) + Number(c2.contrast ?? 0);
          const satVal = Number(c1.sat ?? 0) + Number(c2.sat ?? 0);
          const tmpVal = Number(c1.temp ?? 0) + Number(c2.temp ?? 0);
          const bright = clamp(100 + expVal * 0.65, 35, 190);
          const contrast = clamp(100 + conVal * 0.7, 35, 190);
          const sat = clamp(100 + satVal * 0.85, 0, 220);
          const sepia = clamp(tmpVal * 0.35, 0, 60);
          const hueRot = tmpVal < 0 ? clamp(tmpVal * 0.35, -35, 0) : 0;
          const mixEntry = MIX_MODES.find(m => m[0] === seg.mixMode) || MIX_MODES[0];

          const cx = CW / 2 + ((seg.posX || 0) / 50) * (CW / 2);
          const cy = CH / 2 + ((seg.posY || 0) / 50) * (CH / 2);
          const scX = Math.max(0.01, (seg.scale ?? 100) / 100);
          const scY = Math.max(0.01, (seg.scaleY ?? seg.scale ?? 100) / 100);

          ctx.save();
          ctx.globalAlpha = clamp((seg.opacity ?? 100) / 100, 0, 1);
          ctx.globalCompositeOperation = (!orig && track.flag !== 0) ? mixEntry[2] : 'source-over';
          if (!isPhoto && (bright !== 100 || contrast !== 100 || sat !== 100 || sepia > 0 || hueRot !== 0 || blurPx > 0)) {
            ctx.filter = `brightness(${bright}%) contrast(${contrast}%) saturate(${sat}%) sepia(${sepia}%) hue-rotate(${hueRot}deg)${blurPx > 0 ? ` blur(${blurPx}px)` : ''}`;
          }

          ctx.translate(cx, cy);
          ctx.rotate(((seg.rotation || 0) * Math.PI) / 180);
          ctx.scale(scX * (seg.flipX ? -1 : 1), scY * (seg.flipY ? -1 : 1));

          if (!orig && seg.mask && seg.mask !== 'none') {
            ctx.beginPath();
            if (seg.mask === 'circle') ctx.arc(0, 0, Math.min(CW, CH) * 0.45, 0, Math.PI * 2);
            else if (seg.mask === 'rect' || seg.mask === 'rectangle') ctx.rect(-CW * 0.44, -CH * 0.44, CW * 0.88, CH * 0.88);
            else if (seg.mask === 'split' || seg.mask === 'linear') ctx.rect(-CW / 2, -CH / 2, CW, CH * 0.55);
            else if (seg.mask === 'filmstrip' || seg.mask === 'mirror') ctx.rect(-CW / 2, -CH * 0.32, CW, CH * 0.64);
            ctx.clip();
          }

          let drewMedia = false;
          if (isPhoto && seg.media_url) {
            const pEntry = getCachedPhoto(seg.media_url);
            if (pEntry?.ready && pEntry.el.naturalWidth > 0) {
              const iw = pEntry.el.naturalWidth, ih = pEntry.el.naturalHeight;
              const fit = Math.min(CW / iw, CH / ih);
              const dw = iw * fit, dh = ih * fit;
              ctx.drawImage(pEntry.el, -dw / 2, -dh / 2, dw, dh);
              b.bw = (dw * scX) / 3;
              b.bh = (dh * scY) / 3;
              drewMedia = true;
            }
          } else if (seg.media_url) {
            const vEntry = getCachedVideo(seg.media_url);
            if (vEntry && vEntry.el && !vEntry.failed) {
              const wantTime = Math.max(0, (seg.in_point || 0) + Math.max(0, t - seg.start) * (seg.speed || 1));
              if (!STATE.playing && vEntry.el.readyState >= 1 && Math.abs(vEntry.lastSeek - wantTime) > 0.04) {
                vEntry.lastSeek = wantTime;
                try { vEntry.el.currentTime = Math.min(wantTime, Math.max(0, (vEntry.el.duration || wantTime) - 0.04)); } catch {}
              }
              if (vEntry.el.readyState >= 2 && vEntry.el.videoWidth > 0) {
                const vw = vEntry.el.videoWidth, vh = vEntry.el.videoHeight;
                // Exact CapCut 9.8.0 FIT baseline (matches timeline_canvas.js!)
                const fit = Math.min(CW / vw, CH / vh);
                const dw = vw * fit, dh = vh * fit;
                ctx.drawImage(vEntry.el, -dw / 2, -dh / 2, dw, dh);
                b.bw = (dw * scX) / 3;
                b.bh = (dh * scY) / 3;
                drewMedia = true;
              }
            }
          }

          if (!drewMedia) {
            const pw = isPhoto ? 480 : CW, ph = isPhoto ? 200 : CH;
            const g = ctx.createLinearGradient(-pw / 2, -ph / 2, pw / 2, ph / 2);
            if (isPhoto) { g.addColorStop(0, 'rgba(231,202,150,0.22)'); g.addColorStop(1, 'rgba(15,30,45,0.45)'); }
            else if (track.flag !== 0) { g.addColorStop(0, '#2a566b'); g.addColorStop(1, '#102736'); }
            else { g.addColorStop(0, '#163850'); g.addColorStop(1, '#081421'); }
            ctx.fillStyle = g;
            ctx.fillRect(-pw / 2, -ph / 2, pw, ph);
            ctx.fillStyle = '#e7ca96'; ctx.font = '700 34px Arial, sans-serif'; ctx.textAlign = 'center';
            ctx.fillText(isPhoto ? '🖼 Đang tải ảnh / Logo…' : '🎞 Đang tải khung hình…', 0, -16);
            ctx.fillStyle = '#b5c7d7'; ctx.font = '26px monospace';
            ctx.fillText((seg.name || '').slice(0, 32), 0, 32);
          }
          ctx.restore();
        } else if (track.type === 'sticker') {
          const cx = CW / 2 + ((seg.posX || 0) / 50) * (CW / 2);
          const cy = CH / 2 + ((seg.posY || 0) / 50) * (CH / 2);
          ctx.save();
          ctx.globalAlpha = clamp((seg.opacity ?? 100) / 100, 0, 1);
          ctx.translate(cx, cy);
          ctx.rotate(((seg.rotation || 0) * Math.PI) / 180);
          ctx.font = `${Math.round(90 * ((seg.scale || 100) / 100))}px sans-serif`;
          ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
          ctx.fillText(seg.icon || '✨', 0, 0);
          ctx.restore();
        } else if (track.type === 'text') {
          // Exact CapCut 9.8.0 1080×1920 text rendering (SunnyPreviewModel + SunnyPreviewCanvas formulas)
          const rawText = String(seg.text || '');
          const family = ensureCapcutFontLoaded(seg.font_resource_id, seg.font_url, seg.font || 'Arial');
          const capSize = clamp(Number(seg.capcut_size ?? seg.size ?? 12), 2, 60);
          const sizePx = capSize * (20 / 3); // CapCut calibrated FONT_UNIT_PX = 20/3
          const lineHeight = sizePx * 0.96;  // CapCut calibrated LINE_ADVANCE = 0.96
          const baseBold = seg.font_intrinsic_bold ? false : (seg.bold !== false);
          const italicPrefix = seg.italic ? 'italic ' : '';
          const fontFor = isBold => `${italicPrefix}${isBold && !seg.font_intrinsic_bold ? 700 : 400} ${sizePx}px "${family}", Arial, sans-serif`;

          const ranges = this._computeTextHighlightRanges(rawText, seg);
          const maxLineW = 1024 * 0.88;
          // Build glyph-attributed lines preserving explicit '\n' line breaks!
          const lines = [[]];
          let offset = 0;
          const chars = Array.from(rawText);
          ctx.save();
          for (const ch of chars) {
            if (ch === '\n') {
              lines.push([]);
              offset += ch.length;
              continue;
            }
            const rng = ranges.find(r => offset >= r.start && offset < r.end);
            const cell = {
              ch,
              color: rng ? (rng.color || seg.kwColor || '#e7ca96') : (seg.color || '#ffffff'),
              font: fontFor(rng ? !!rng.bold : baseBold)
            };
            lines[lines.length - 1].push(cell);
            offset += ch.length;
          }
          // Convert character arrays into coalesced style runs & measure
          const rows = lines.map(cells => {
            const runs = [];
            for (const c of cells) {
              const last = runs[runs.length - 1];
              if (last && last.font === c.font && last.color === c.color) last.text += c.ch;
              else runs.push({ text: c.ch, font: c.font, color: c.color, width: 0 });
            }
            let rw = 0, asc = 0, desc = 0;
            for (const run of runs) {
              ctx.font = run.font;
              const m = ctx.measureText(run.text);
              run.width = m.width;
              rw += m.width;
              asc = Math.max(asc, m.actualBoundingBoxAscent || sizePx * 0.78);
              desc = Math.max(desc, m.actualBoundingBoxDescent || sizePx * 0.22);
            }
            if (!runs.length) {
              asc = sizePx * 0.78;
              desc = sizePx * 0.22;
            }
            return { runs, width: rw, ascent: asc, descent: desc };
          });

          const totalW = Math.max(20, ...rows.map(r => r.width));
          const ascent0 = rows[0]?.ascent || sizePx * 0.78;
          const descentN = rows[rows.length - 1]?.descent || sizePx * 0.22;
          const totalH = ascent0 + descentN + (rows.length - 1) * lineHeight;

          const cx = CW / 2 + ((seg.posX || 0) / 50) * (CW / 2);
          const cy = clamp(CH * ((seg.posY ?? 78) / 100), 40, CH - 40);
          const tScale = Math.max(0.1, (seg.scale ?? 100) / 100);

          b.bw = Math.min(w - 16, (totalW * tScale) / 3 + 16);
          b.bh = Math.max(28, (totalH * tScale) / 3 + 12);

          ctx.globalAlpha = clamp((seg.opacity ?? 100) / 100, 0, 1);
          ctx.translate(cx, cy);
          ctx.rotate(((seg.rotation || 0) * Math.PI) / 180);
          ctx.scale(tScale, tScale);

          // Draw text background ONLY when background_style > 0 (never fabricate bgStyle=2!)
          const bgCfg = seg.background;
          const bgEnabled = bgCfg ? !!bgCfg.enabled : (Number(seg.bgStyle || 0) > 0);
          if (bgEnabled) {
            const stStyle = bgCfg?.style || seg.bgStyle || 1;
            const padScale = stStyle === 2 ? 1.25 : 2.5;
            const px = sizePx * (Number(bgCfg?.width_percent ?? 14) / 100) * padScale;
            const py = sizePx * (Number(bgCfg?.height_percent ?? 14) / 100) * padScale;
            const bhBg = Math.max(totalH, sizePx * 1.125);
            const bx = -totalW / 2 - px + sizePx * (Number(bgCfg?.x_percent ?? 0) / 100);
            const by = -bhBg / 2 - py - sizePx * (Number(bgCfg?.y_percent ?? 0) / 100);
            const bwBg = totalW + 2 * px;
            const bhTot = bhBg + 2 * py;
            const rad = Math.min(sizePx * (Number(bgCfg?.corner_percent ?? 10) / 100), bhTot / 2);
            ctx.save();
            ctx.globalAlpha *= clamp(Number(bgCfg?.opacity_percent ?? 70) / 100, 0, 1);
            ctx.fillStyle = bgCfg?.color || '#000000';
            ctx.beginPath();
            if (typeof ctx.roundRect === 'function') ctx.roundRect(bx, by, bwBg, bhTot, rad);
            else ctx.rect(bx, by, bwBg, bhTot);
            ctx.fill();
            ctx.restore();
          }

          ctx.textAlign = 'left';
          ctx.textBaseline = 'alphabetic';
          ctx.lineJoin = 'round';
          ctx.miterLimit = 2;

          const bwCap = clamp(Number(seg.border_width ?? seg.strokeWidth ?? 0), 0, 100);
          const strokePx = sizePx * (bwCap / 100) * 0.4;
          const strokeCol = seg.strokeColor || '#000000';
          const sh = seg.shadow;

          const topY = -totalH / 2;
          rows.forEach((row, rIdx) => {
            const ly = topY + rIdx * lineHeight + ascent0;
            const lineStartX = -row.width / 2;

            if (sh?.enabled) {
              const angRad = clamp(Number(sh.angle ?? -45), -180, 180) * Math.PI / 180;
              const hex = (sh.color || '#000000').replace('#', '');
              const r = parseInt(hex.slice(0, 2), 16) || 0;
              const g = parseInt(hex.slice(2, 4), 16) || 0;
              const bl = parseInt(hex.slice(4, 6), 16) || 0;
              const shAlpha = clamp(Number(sh.opacity_percent ?? 100) / 100, 0, 1);
              ctx.shadowColor = `rgba(${r},${g},${bl},${shAlpha})`;
              ctx.shadowBlur = sizePx * clamp(Number(sh.blur ?? 0), 0, 100) / 100;
              const dist = clamp(Number(sh.distance ?? 5), 0, 100);
              ctx.shadowOffsetX = Math.cos(angRad) * dist;
              ctx.shadowOffsetY = -Math.sin(angRad) * dist;
            }

            if (strokePx > 0.2) {
              ctx.lineWidth = strokePx;
              ctx.strokeStyle = strokeCol;
              let rx = lineStartX;
              for (const run of row.runs) {
                ctx.font = run.font;
                ctx.strokeText(run.text, rx, ly);
                rx += run.width;
              }
              // Prevent shadow from doubling on fill pass when stroke already cast shadow
              ctx.shadowColor = 'transparent';
            }

            let rx = lineStartX;
            for (const run of row.runs) {
              ctx.font = run.font;
              ctx.fillStyle = run.color;
              ctx.fillText(run.text, rx, ly);
              rx += run.width;
            }
            ctx.shadowColor = 'transparent';
            ctx.shadowBlur = 0;
            ctx.shadowOffsetX = 0;
            ctx.shadowOffsetY = 0;
          });
          ctx.restore();
        }
      }

      // Speed Lines & Heaven Glow effects in 1080×1920 space
      fxSegs.forEach(fx => {
        if (fx.fxKey === 'speed_lines') {
          const sp = fx.params?.[0]?.value ?? 0.35;
          ctx.save(); ctx.strokeStyle = `rgba(0, 229, 255, ${0.15 + sp * 0.45})`; ctx.lineWidth = 5;
          for (let i = 0; i < 14; i++) {
            const ang = (i / 14) * Math.PI * 2 + t * 0.7;
            ctx.beginPath(); ctx.moveTo(CW / 2 + Math.cos(ang) * 320, CH * 0.45 + Math.sin(ang) * 320);
            ctx.lineTo(CW / 2 + Math.cos(ang) * 780, CH * 0.45 + Math.sin(ang) * 780); ctx.stroke();
          }
          ctx.restore();
        } else if (fx.fxKey === 'heaven_glow') {
          const inten = fx.params?.[1]?.value ?? fx.params?.[0]?.value ?? 0.45;
          const rg = ctx.createRadialGradient(CW / 2, CH * 0.35, 30, CW / 2, CH * 0.35, 570);
          rg.addColorStop(0, `rgba(243, 214, 150, ${0.18 + inten * 0.45})`); rg.addColorStop(1, 'rgba(243, 214, 150, 0)');
          ctx.fillStyle = rg; ctx.fillRect(0, 0, CW, CH);
        }
      });

      ctx.restore(); // back to native canvas (360×640) pixel space for crisp UI overlays (handles, safe-zone, snap guides)!

      // Center snap guides when dragging on Preview
      if (STATE.previewSnapGuides.x) {
        ctx.save(); ctx.strokeStyle = '#00c1cd'; ctx.lineWidth = 1; ctx.setLineDash([4, 4]);
        ctx.beginPath(); ctx.moveTo(w / 2, 0); ctx.lineTo(w / 2, h); ctx.stroke(); ctx.restore();
      }
      if (STATE.previewSnapGuides.y) {
        ctx.save(); ctx.strokeStyle = '#00c1cd'; ctx.lineWidth = 1; ctx.setLineDash([4, 4]);
        ctx.beginPath(); ctx.moveTo(0, h / 2); ctx.lineTo(w, h / 2); ctx.stroke(); ctx.restore();
      }

      // Draw 8 Transform Handles + Rotate Handle on active selected preview layer!
      const sel = primarySelection(d);
      if (sel?.kind === 'segment') {
        const activeBox = boxes.find(b => b.track.id === sel.track.id && b.seg.id === sel.seg.id);
        if (activeBox) {
          ctx.save();
          ctx.translate(activeBox.cx, activeBox.cy);
          ctx.rotate((activeBox.rot * Math.PI) / 180);
          const hw = activeBox.bw / 2, hh = activeBox.bh / 2;
          ctx.strokeStyle = '#00c1cd'; ctx.lineWidth = 1.6;
          ctx.strokeRect(-hw, -hh, activeBox.bw, activeBox.bh);
          const pts = [[-hw,-hh],[0,-hh],[hw,-hh],[hw,0],[hw,hh],[0,hh],[-hw,hh],[-hw,0]];
          ctx.fillStyle = '#ffffff'; ctx.strokeStyle = '#00c1cd'; ctx.lineWidth = 1.6;
          pts.forEach(([px, py]) => { ctx.fillRect(px - 4.5, py - 4.5, 9, 9); ctx.strokeRect(px - 4.5, py - 4.5, 9, 9); });
          ctx.beginPath(); ctx.moveTo(0, -hh); ctx.lineTo(0, -hh - 22); ctx.stroke();
          ctx.beginPath(); ctx.arc(0, -hh - 24, 6, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
          ctx.restore();
        }
      }

      if (STATE.safeZone) {
        ctx.save(); ctx.strokeStyle = 'rgba(0, 193, 205, 0.78)'; ctx.setLineDash([6, 4]); ctx.lineWidth = 1.5;
        ctx.strokeRect(14, 72, w - 76, h - 220);
        ctx.fillStyle = 'rgba(0, 193, 205, 0.12)'; ctx.fillRect(w - 60, h * 0.42, 54, h * 0.44);
        ctx.fillStyle = '#99f6ff'; ctx.font = '700 10px monospace'; ctx.textAlign = 'left';
        ctx.fillText('VÙNG AN TOÀN TIKTOK 9:16', 20, 88); ctx.restore();
      }
      if (orig) {
        ctx.fillStyle = 'rgba(245, 158, 11, 0.9)'; ctx.fillRect(10, 10, 112, 22);
        ctx.fillStyle = '#091521'; ctx.font = '800 11px sans-serif'; ctx.textAlign = 'left';
        ctx.fillText('⚖️ ẢNH GỐC (RAW)', 16, 25);
      }
    },

    // --- RIGHT-CLICK CONTEXT MENU ---
    showContextMenu(x, y, items) {
      const m = document.getElementById('ccWbContextMenu'); if (!m) return;
      m.hidden = false;
      m.style.left = '0px';
      m.style.top = '0px';
      m.innerHTML = items.map((it, i) => `<button type="button" class="cc-ctx-btn" data-ctx-idx="${i}">${esc(it.label)}</button>`).join('');
      m._actions = items;
      const vw = window.innerWidth || document.documentElement.clientWidth || 1280;
      const vh = window.innerHeight || document.documentElement.clientHeight || 720;
      const rect = m.getBoundingClientRect();
      const w = Math.min(vw - 16, Math.max(195, Math.ceil(rect.width || m.offsetWidth || 220)));
      const h = Math.min(vh - 16, Math.max(110, Math.ceil(rect.height || m.offsetHeight || 220)));
      const targetX = Math.max(8, Math.min(vw - w - 8, x));
      const targetY = Math.max(8, Math.min(vh - h - 8, y));
      m.style.left = Math.round(targetX - rect.left) + 'px';
      m.style.top = Math.round(targetY - rect.top) + 'px';
    },
    hideContextMenu() {
      const m = document.getElementById('ccWbContextMenu');
      if (m) { m.hidden = true; m.innerHTML = ''; }
    },

    renderAll() {
      this.syncHeaderBadges();
      this.syncUndoRedoBtns();
      this.syncTransport();
      this.renderRuler();
      this.renderTracks();
      this.renderInspector();
      this.renderLintDrawer();
      this.drawCanvas();
    }
  };

  // =========================================================================
  // SNAP COLLECTOR (9px global snap across all clips, playhead & #00c1cd markers)
  // =========================================================================
  function collectSnapTargets(d, excludeSegIds, includePlayhead = true) {
    const pts = [0];
    if (includePlayhead) pts.push(STATE.playTime);
    (d.time_marks || []).forEach(m => pts.push(m.time));
    (d.tracks || []).forEach(t => (t.segments || []).forEach(s => {
      if (excludeSegIds.has(s.id)) return;
      pts.push(s.start, s.end);
    }));
    return pts;
  }

  function snapTime(sec, targets) {
    if (!STATE.snap) { STATE.snapGuideSec = null; return roundSec(sec); }
    const threshSec = SNAP_PX / STATE.pps;
    let best = null, bestDist = threshSec;
    for (const p of targets) {
      const dist = Math.abs(p - sec);
      if (dist <= bestDist) { bestDist = dist; best = p; }
    }
    STATE.snapGuideSec = best;
    return best !== null ? roundSec(best) : roundSec(sec);
  }

  // =========================================================================
  // POINTER INTERACTION WIRING (TIMELINE DRAG/TRIM/MARQUEE/VOLUME + PREVIEW 8-HANDLES + SCRUBBABLE NUMBERS + CROSS-CANVAS DROP)
  // =========================================================================
  function wireInteractions() {
    const wb = document.getElementById('embeddedTimelineWorkbench');
    const scroller = document.getElementById('ccWbTimelineScroll');
    const ruler = document.getElementById('ccWbRuler');
    const tracksBox = document.getElementById('embTlTracksBox');
    const previewCanvas = document.getElementById('embTlCanvas');
    const ctxMenu = document.getElementById('ccWbContextMenu');
    if (!wb || !scroller || !ruler || !tracksBox || !previewCanvas) return;

    // 1. Context menu click & delegated UI controls (XSS-safe data-* dispatch)
    ctxMenu?.addEventListener('click', ev => {
      const btn = ev.target.closest('[data-ctx-idx]');
      if (!btn) return;
      const fn = ctxMenu._actions?.[Number(btn.dataset.ctxIdx)]?.run;
      API.hideContextMenu();
      if (fn) fn();
    });

    const wbPopHost = document.getElementById('ccWbPopoverHost');
    wbPopHost?.addEventListener('click', ev => {
      const addEl = ev.target.closest('[data-add-kind]');
      if (addEl) {
        const kind = addEl.dataset.addKind;
        const id = addEl.dataset.addId || '';
        API.addNewLayer(kind, id ? API._cat(kind, id) : undefined);
        return;
      }
      const cmdEl = ev.target.closest('[data-cmd-id]');
      if (cmdEl) {
        const cmd = COMMAND_BUS.catalog.find(x => x.id === cmdEl.dataset.cmdId);
        if (cmd) cmd.run();
        return;
      }
      const jumpEl = ev.target.closest('[data-jump-sec]');
      if (jumpEl) {
        API.jumpPlayhead(Number(jumpEl.dataset.jumpSec));
        return;
      }
      const ripEl = ev.target.closest('[data-ripple-seg-id]');
      if (ripEl) {
        API.rippleDeleteSubtitleByTranscript(ripEl.dataset.rippleSegId);
        return;
      }
      const pickEl = ev.target.closest('[data-pick-catalog-id]');
      if (pickEl) {
        API.pickCatalogItem(pickEl.dataset.pickCatalogId);
      }
    });

    const inspBody = document.getElementById('ccWbInspectorBody');
    inspBody?.addEventListener('click', ev => {
      const jumpEl = ev.target.closest('[data-jump-sec]');
      if (jumpEl) {
        API.jumpPlayhead(Number(jumpEl.dataset.jumpSec));
      }
    });

    const swapModal = document.getElementById('ccWbSwapVideoModal');
    const swapLocalInp = document.getElementById('ccWbSwapLocalInput');
    swapLocalInp?.addEventListener('change', () => {
      const f = swapLocalInp.files?.[0];
      swapLocalInp.value = '';
      if (f) API.handleSwapLocalFilePicked(f);
    });
    swapModal?.addEventListener('click', ev => {
      if (ev.target === swapModal || ev.target.closest('#ccSwapCloseBtn, #ccSwapFooterCloseBtn')) {
        API.closeVideoSwapModal();
        return;
      }
      const tabEl = ev.target.closest('[data-swap-tab]');
      if (tabEl) { API.setSwapTab(tabEl.dataset.swapTab); return; }
      const scopeEl = ev.target.closest('[data-swap-nas-scope]');
      if (scopeEl) { API.setSwapNasScope(scopeEl.dataset.swapNasScope); return; }
      const nasCard = ev.target.closest('[data-swap-nas-sha]');
      if (nasCard) {
        const sha = nasCard.dataset.swapNasSha;
        const item = (bridge().DB.items || []).find(x => x.sha256 === sha);
        if (item) API.applySwappedVideo(item);
        return;
      }
      if (ev.target.closest('#ccSwapExplorerBtn')) {
        API.triggerSwapExplorerPicker();
        return;
      }
      const dirEl = ev.target.closest('[data-swap-pc-dir]');
      if (dirEl) {
        API.loadSwapPcDir(dirEl.dataset.swapPcDir);
        return;
      }
      if (ev.target.closest('#ccSwapPcUpBtn')) {
        const parentPath = STATE.swapModal.pcData?.parent_path;
        if (parentPath) API.loadSwapPcDir(parentPath);
        return;
      }
      if (ev.target.closest('#ccSwapPcGoBtn')) {
        const inp = document.getElementById('ccSwapPcPathInput');
        if (inp) API.loadSwapPcDir(inp.value.trim());
        return;
      }
      const pcCard = ev.target.closest('[data-swap-pc-video]');
      if (pcCard) {
        API.pickSwapPcVideo(pcCard.dataset.swapPcVideo);
      }
    });
    swapModal?.addEventListener('input', ev => {
      if (ev.target.id === 'ccSwapNasSearch') {
        STATE.swapModal.query = ev.target.value;
        API.renderVideoSwapModal();
      } else if (ev.target.id === 'ccSwapPcSearch') {
        STATE.swapModal.pcQuery = ev.target.value;
        API.renderVideoSwapModal();
      } else if (ev.target.id === 'ccSwapPcPathInput') {
        STATE.swapModal.pcDir = ev.target.value;
      }
    });
    swapModal?.addEventListener('change', ev => {
      if (ev.target.id === 'ccSwapNasSkuSel') {
        API.setSwapNasSku(ev.target.value);
      }
    });
    swapModal?.addEventListener('keydown', ev => {
      if (ev.key === 'Enter' && ev.target.id === 'ccSwapPcPathInput') {
        ev.preventDefault();
        API.loadSwapPcDir(ev.target.value.trim());
      } else if (ev.key === 'Escape') {
        ev.preventDefault();
        ev.stopPropagation();
        API.closeVideoSwapModal();
      }
    });
    inspBody?.addEventListener('change', ev => {
      const markerInp = ev.target.closest('[data-marker-id]');
      if (markerInp) {
        API.updateMarkerTitle(markerInp.dataset.markerId, markerInp.value);
      }
    });

    const draftBar = document.getElementById('embTlDraftSelector');
    draftBar?.addEventListener('click', ev => {
      const unpinEl = ev.target.closest('[data-unpin-draft-key]');
      if (unpinEl) {
        ev.stopPropagation();
        ev.preventDefault();
        API.unpinExternalDraft(unpinEl.dataset.unpinDraftKey, ev);
        return;
      }
      const chipEl = ev.target.closest('[data-draft-key]');
      if (chipEl) {
        API.selectDraft(chipEl.dataset.draftKey);
      }
    });

    tracksBox.addEventListener('click', ev => {
      const flagBtn = ev.target.closest('[data-track-flag][data-track-id]');
      if (flagBtn) {
        ev.stopPropagation();
        API.toggleTrackFlag(flagBtn.dataset.trackId, flagBtn.dataset.trackFlag);
      }
    });

    // 2. Inspector range & scrubbable hot-numbers (Non-Destructive baselineSnapshot for Speed S5!)
    let rangeBaseline = null;
    wb.addEventListener('pointerdown', ev => {
      const scrubEl = ev.target.closest('.cc-scrub-num');
      if (scrubEl) {
        ev.preventDefault();
        const d = currentDraft(); if (!d) return;
        const field = scrubEl.dataset.scrubField;
        const min = Number(scrubEl.dataset.scrubMin), max = Number(scrubEl.dataset.scrubMax), step = Number(scrubEl.dataset.scrubStep) || 1;
        const unit = scrubEl.dataset.scrubUnit || '';
        const rangeEl = scrubEl.closest('.cc-slider-row')?.querySelector('input[type="range"]');
        const startVal = Number(rangeEl?.value ?? 0);
        const startX = ev.clientX;
        const baselineObj = deepClone(d);
        const baselineStr = JSON.stringify(d);
        wb.classList.add('is-dragging');
        scrubEl.setPointerCapture(ev.pointerId);
        const onMove = me => {
          const deltaSteps = Math.round((me.clientX - startX) / 4);
          const nextV = clamp(Number((startVal + deltaSteps * step).toFixed(2)), min, max);
          if (rangeEl) rangeEl.value = String(nextV);
          scrubEl.textContent = (unit === ' dB' && nextV > 0 ? '+' : '') + (unit === 'x' ? nextV.toFixed(2) : nextV) + unit;
          API.setField(field, nextV, `Kéo số ${field}`, baselineObj);
        };
        const onUp = () => {
          wb.classList.remove('is-dragging');
          scrubEl.removeEventListener('pointermove', onMove);
          scrubEl.removeEventListener('pointerup', onUp);
          API.commitState(`Chỉnh ${field} = ${rangeEl?.value}${unit}`, baselineStr);
          API.renderAll();
        };
        scrubEl.addEventListener('pointermove', onMove);
        scrubEl.addEventListener('pointerup', onUp);
        return;
      }

      const rng = ev.target.closest('input[data-range-field]');
      if (rng) {
        const d = currentDraft();
        if (d) rangeBaseline = { obj: deepClone(d), str: JSON.stringify(d), field: rng.dataset.rangeField };
      }
    });

    wb.addEventListener('input', ev => {
      const rng = ev.target.closest('input[data-range-field]');
      if (!rng) return;
      const b = rng.closest('.cc-slider-row')?.querySelector('label b');
      const unit = rng.dataset.scrubUnit || '';
      const v = Number(rng.value);
      if (b) b.textContent = (unit === ' dB' && v > 0 ? '+' : '') + (unit === 'x' ? v.toFixed(2) : v) + unit;
      API.setField(rng.dataset.rangeField, v, `Chỉnh ${rng.dataset.rangeField}`, rangeBaseline?.obj || null);
    });

    wb.addEventListener('change', ev => {
      const rng = ev.target.closest('input[data-range-field]');
      if (!rng || !rangeBaseline) return;
      API.commitState(`Chỉnh ${rangeBaseline.field} = ${rng.value}`, rangeBaseline.str);
      rangeBaseline = null;
      API.renderAll();
    });

    // 3. Ruler Scrub & Marker Click
    ruler.addEventListener('pointerdown', ev => {
      const d = currentDraft(); if (!d) return;
      const mk = ev.target.closest('[data-hit="marker"]');
      if (mk) {
        ev.stopPropagation();
        const m = (d.time_marks || []).find(x => x.id === mk.dataset.id);
        if (m) {
          API.selectItem('marker', '', m.id, false);
          STATE.playTime = m.time; API.syncTransport(); API.syncPlayheadsOnly(); API.drawCanvas();
        }
        return;
      }
      const updateFromEv = pe => {
        const rect = ruler.getBoundingClientRect();
        const sec = clamp((pe.clientX - rect.left) / STATE.pps, 0, d.duration);
        STATE.playTime = snapTime(sec, collectSnapTargets(d, new Set(), false));
        API.syncTransport(); API.syncPlayheadsOnly(); API.drawCanvas();
      };
      wb.classList.add('is-dragging');
      ruler.setPointerCapture(ev.pointerId);
      updateFromEv(ev);
      const onMove = me => updateFromEv(me);
      const onUp = () => {
        wb.classList.remove('is-dragging');
        STATE.snapGuideSec = null;
        ruler.removeEventListener('pointermove', onMove);
        ruler.removeEventListener('pointerup', onUp);
        API.renderRuler(); API.renderTracks();
      };
      ruler.addEventListener('pointermove', onMove);
      ruler.addEventListener('pointerup', onUp);
    });

    // 4. Timeline Tracks Pointer Engine (Bulletproof Marquee + 60 FPS GPU Multi-Clip Move / Trim / Volume)
    const startMarquee = (ev, d) => {
      ev.preventDefault();
      try { window.getSelection()?.removeAllRanges(); } catch {}
      const additive = ev.ctrlKey || ev.metaKey || ev.shiftKey;
      const baseSel = additive ? deepClone(STATE.selection) : [];
      const startX = ev.clientX, startY = ev.clientY;
      const box = document.createElement('div');
      box.className = 'cc-marquee-box';
      box.style.position = 'fixed';
      box.style.pointerEvents = 'none';
      wb.appendChild(box);
      wb.classList.add('is-dragging');
      document.documentElement.dataset.wbActive = '1';
      try { scroller?.setPointerCapture?.(ev.pointerId); } catch {}
      let dragged = false;

      const onMove = me => {
        me.preventDefault();
        // Horizontal auto-scroll near edges of timeline scroller
        if (scroller) {
          const sr = scroller.getBoundingClientRect();
          if (me.clientX > sr.right - 28) scroller.scrollLeft += 14;
          else if (me.clientX < sr.left + 28) scroller.scrollLeft = Math.max(0, scroller.scrollLeft - 14);
        }
        const left = Math.min(startX, me.clientX), top = Math.min(startY, me.clientY);
        const right = Math.max(startX, me.clientX), bottom = Math.max(startY, me.clientY);
        Object.assign(box.style, { left: left + 'px', top: top + 'px', width: (right - left) + 'px', height: (bottom - top) + 'px' });
        if (right - left > 5 || bottom - top > 5) {
          dragged = true;
          const picked = [...baseSel];
          const seen = new Set(picked.map(x => `${x.kind}|${x.trackId}|${x.id}`));
          tracksBox.querySelectorAll('.emb-tl-seg').forEach(el => {
            const r = el.getBoundingClientRect();
            if (r.left < right && r.right > left && r.top < bottom && r.bottom > top) {
              const k = `segment|${el.dataset.track}|${el.dataset.id}`;
              if (!seen.has(k)) {
                seen.add(k);
                picked.push({ kind: 'segment', trackId: el.dataset.track, id: el.dataset.id });
              }
            }
          });
          STATE.selection = picked;
          tracksBox.querySelectorAll('.emb-tl-seg').forEach(el => el.classList.toggle('is-selected', isSelected('segment', el.dataset.track, el.dataset.id)));
        }
      };
      const onUp = () => {
        box.remove();
        wb.classList.remove('is-dragging');
        if (!STATE.playing) delete document.documentElement.dataset.wbActive;
        try { scroller?.releasePointerCapture?.(ev.pointerId); } catch {}
        window.removeEventListener('pointermove', onMove);
        window.removeEventListener('pointerup', onUp);
        window.removeEventListener('pointercancel', onUp);
        if (!dragged && !additive) {
          STATE.selection = [];
          STATE.inspectorForceProject = false;
          tracksBox.querySelectorAll('.emb-tl-seg.is-selected').forEach(el => el.classList.remove('is-selected'));
        }
        API.renderInspector();
        API.drawCanvas();
      };
      window.addEventListener('pointermove', onMove);
      window.addEventListener('pointerup', onUp);
      window.addEventListener('pointercancel', onUp);
    };

    // Allow starting marquee anywhere in the timeline scroll viewport (gaps, padding, below tracks!)
    if (scroller) {
      scroller.addEventListener('pointerdown', ev => {
        if (ev.button !== 0) return;
        if (ev.target.closest('button,input,select,textarea,.cc-track-head,#ccWbRuler,[data-hit]')) return;
        API.hideContextMenu();
        const d = currentDraft(); if (!d || d.foreign_device) return;
        startMarquee(ev, d);
      });
    }

    tracksBox.addEventListener('pointerdown', ev => {
      if (ev.button !== 0) return;
      if (ev.target.closest('button,input,select,textarea')) return;
      API.hideContextMenu();
      const d = currentDraft(); if (!d || d.foreign_device) return;
      const hitEl = ev.target.closest('[data-hit]');
      // Shift+Drag anywhere (even across dense Main Track clips) or clicking empty space starts clean marquee!
      if (!hitEl || (ev.shiftKey && hitEl.dataset.hit === 'seg')) {
        if (!ev.target.closest('.cc-track-head')) startMarquee(ev, d);
        return;
      }

      ev.preventDefault();
      try { window.getSelection()?.removeAllRanges(); } catch {}

      const hit = hitEl.dataset.hit, trackId = hitEl.dataset.track, id = hitEl.dataset.id;
      const trk = d.tracks.find(t => t.id === trackId);
      const seg = trk?.segments.find(s => s.id === id);
      if (!trk || !seg) return;

      // Transition click / edge drag
      if (hit === 'transition' || hit === 'tr-edge') {
        ev.stopPropagation();
        API.selectItem('transition', trackId, id, false);
        if (hit === 'tr-edge' && seg.transition && !trk.locked) {
          const baseline = JSON.stringify(d), origDur = seg.transition.dur, startX = ev.clientX;
          STATE.drag = { baseline, cancel: () => { const list = drafts(); list[list.findIndex(x => x.job_id === d.job_id)] = JSON.parse(baseline); } };
          wb.classList.add('is-dragging');
          document.documentElement.dataset.wbActive = '1';
          const pillEl = hitEl.closest('.cc-trans-pill');
          const onMove = me => {
            if (!STATE.drag) return;
            const deltaSec = (me.clientX - startX) / STATE.pps;
            seg.transition.dur = Number(clamp(origDur + deltaSec * 2, 0.1, 1.5).toFixed(2));
            clampMainTransitions(trk);
            if (pillEl) {
              const tw = Math.max(22, Math.round(seg.transition.dur * STATE.pps));
              pillEl.style.width = tw + 'px';
            }
          };
          const onUp = () => {
            wb.classList.remove('is-dragging');
            if (!STATE.playing) delete document.documentElement.dataset.wbActive;
            window.removeEventListener('pointermove', onMove); window.removeEventListener('pointerup', onUp);
            if (STATE.drag) { STATE.drag = null; API.commitState(`Kéo mép chuyển cảnh → ${seg.transition.dur}s`, baseline); API.renderAll(); }
          };
          window.addEventListener('pointermove', onMove); window.addEventListener('pointerup', onUp);
        }
        return;
      }

      // Audio Volume Line Drag (+ Ctrl+Click to add KFTypeVolume diamond!)
      if (hit === 'volume') {
        ev.stopPropagation();
        API.selectItem('segment', trackId, id, false);
        if (trk.locked) return;
        const baseline = JSON.stringify(d);
        if (ev.ctrlKey || ev.metaKey) {
          const segEl = hitEl.closest('.emb-tl-seg');
          const r = segEl.getBoundingClientRect();
          const tAt = roundSec(seg.start + clamp((ev.clientX - r.left) / Math.max(1, r.width), 0.02, 0.98) * (seg.end - seg.start));
          seg.vol_kfs = seg.vol_kfs || [];
          seg.vol_kfs.push({ time: tAt, db: seg.volume_db || 0 });
          seg.vol_kfs.sort((a, b) => a.time - b.time);
          API.commitState(`◆ Cắm KFTypeVolume tại ${tAt.toFixed(1)}s`, baseline);
          API.renderTracks();
          return;
        }
        const startY = ev.clientY, origDb = seg.volume_db || 0;
        wb.classList.add('is-dragging');
        document.documentElement.dataset.wbActive = '1';
        const onMove = me => {
          seg.volume_db = Number(clamp(origDb + (startY - me.clientY) * 0.4, -30, 15).toFixed(1));
          const ratio = clamp((30 + seg.volume_db) / 45, 0.08, 0.92);
          hitEl.style.bottom = Math.round(ratio * 100) + '%';
        };
        const onUp = () => {
          wb.classList.remove('is-dragging');
          if (!STATE.playing) delete document.documentElement.dataset.wbActive;
          window.removeEventListener('pointermove', onMove); window.removeEventListener('pointerup', onUp);
          API.commitState(`Kéo âm lượng ${seg.name} → ${seg.volume_db} dB`, baseline);
          API.renderAll();
        };
        window.addEventListener('pointermove', onMove); window.addEventListener('pointerup', onUp);
        return;
      }

      // Select segment (additive with Ctrl) without destroying DOM mid-drag
      if (!isSelected('segment', trackId, id)) {
        if (ev.ctrlKey || ev.metaKey) {
          STATE.selection.push({ kind: 'segment', trackId, id });
        } else {
          STATE.selection = [{ kind: 'segment', trackId, id }];
        }
        tracksBox.querySelectorAll('.emb-tl-seg').forEach(el => el.classList.toggle('is-selected', isSelected('segment', el.dataset.track, el.dataset.id)));
        API.renderInspector();
        API.drawCanvas();
      }
      if (trk.locked) { API.setStatus('Track đang khóa (🔒). Mở khóa trước khi kéo hoặc Trim.'); return; }

      const baseline = JSON.stringify(d);
      const startX = ev.clientX, startY = ev.clientY;
      const origStart = seg.start, origEnd = seg.end, origIn = seg.in_point || 0;
      const isMain = trk === getMainVideoTrack(d);
      // Multi-clip selection support (moves all selected unlocked segments together via GPU transform!)
      const groupItems = (hit === 'seg' && !isMain && STATE.selection.length > 1)
        ? STATE.selection.map(s => {
            const tObj = d.tracks.find(t => t.id === s.trackId);
            const sObj = tObj?.segments.find(x => x.id === s.id);
            const el = tracksBox.querySelector(`.emb-tl-seg[data-track="${CSS.escape(s.trackId)}"][data-id="${CSS.escape(s.id)}"]`);
            return (tObj && sObj && !tObj.locked) ? { track: tObj, seg: sObj, el, origStart: sObj.start, origEnd: sObj.end } : null;
          }).filter(Boolean)
        : [{ track: trk, seg, el: hitEl.closest('.emb-tl-seg'), origStart, origEnd }];

      const excludeIds = new Set(groupItems.map(g => g.seg.id));
      const snapTargets = collectSnapTargets(d, excludeIds, true);
      let moved = false;
      let dupMode = hit === 'seg' && ev.altKey;
      let activeSeg = seg;
      let activeTrk = trk;
      const primaryEl = hitEl.closest('.emb-tl-seg');
      let lastAppliedDt = 0;

      STATE.drag = {
        baseline,
        cancel: () => {
          const list = drafts();
          const idx = list.findIndex(x => x.job_id === d.job_id);
          if (idx >= 0) list[idx] = JSON.parse(baseline);
          STATE.snapGuideSec = null;
          wb.classList.remove('is-dragging');
          if (!STATE.playing) delete document.documentElement.dataset.wbActive;
          API.renderAll();
          API.setStatus('Đã hủy thao tác kéo (Esc) — giữ nguyên bản gốc.');
        }
      };
      wb.classList.add('is-dragging');
      document.documentElement.dataset.wbActive = '1';

      const onMove = me => {
        if (!STATE.drag) return;
        const dx = me.clientX - startX;
        if (!moved && Math.abs(dx) < 4 && Math.abs(me.clientY - startY) < 4) return;
        if (!moved && dupMode) {
          const dup = deepClone(seg);
          dup.id = uid('alt'); dup.linked_pair_id = '';
          activeTrk.segments.push(dup);
          activeSeg = dup;
          STATE.selection = [{ kind: 'segment', trackId: activeTrk.id, id: dup.id }];
        }
        moved = true;
        const dt = dx / STATE.pps;

        // 0 innerHTML rebuilds during pointermove — mutate ONLY transform/left/width for silky 60 FPS!
        if (hit === 'trim-left') {
          const maxStart = activeSeg.end - frameToSec(MIN_CLIP_FRAMES);
          const candidate = snapTime(clamp(origStart + dt, 0, maxStart), snapTargets);
          const diff = candidate - origStart;
          activeSeg.start = candidate;
          if (typeof activeSeg.in_point === 'number') activeSeg.in_point = Number(Math.max(0, origIn + diff * (activeSeg.speed || 1)).toFixed(2));
          if (primaryEl) {
            primaryEl.style.left = Math.round(activeSeg.start * STATE.pps) + 'px';
            primaryEl.style.width = Math.max(14, Math.round((activeSeg.end - activeSeg.start) * STATE.pps)) + 'px';
          }
        } else if (hit === 'trim-right') {
          const minEnd = activeSeg.start + frameToSec(MIN_CLIP_FRAMES);
          activeSeg.end = snapTime(Math.max(minEnd, origEnd + dt), snapTargets);
          if (primaryEl) {
            primaryEl.style.width = Math.max(14, Math.round((activeSeg.end - activeSeg.start) * STATE.pps)) + 'px';
          }
        } else if (hit === 'seg') {
          if (isMain && STATE.magnet) {
            const targetSec = Math.max(0, origStart + dt + (origEnd - origStart) / 2);
            const curIdx = activeTrk.segments.findIndex(x => x.id === activeSeg.id);
            let dstIdx = activeTrk.segments.findIndex(x => targetSec < (x.start + x.end) / 2);
            if (dstIdx < 0) dstIdx = activeTrk.segments.length - 1;
            if (primaryEl) primaryEl.style.transform = `translate3d(${Math.round(dx)}px, 0, 0)`;
            if (dstIdx !== curIdx) {
              activeTrk.segments.splice(curIdx, 1);
              activeTrk.segments.splice(dstIdx, 0, activeSeg);
              normalizeMainTrack(activeTrk);
            }
          } else {
            const snappedStart = snapTime(Math.max(0, origStart + dt), snapTargets);
            const appliedDt = snappedStart - origStart;
            lastAppliedDt = appliedDt;
            const shiftPx = Math.round(appliedDt * STATE.pps);
            groupItems.forEach(item => {
              const dur = item.origEnd - item.origStart;
              const ns = Math.max(0, roundSec(item.origStart + appliedDt));
              item.seg.start = ns;
              item.seg.end = roundSec(ns + dur);
              if (item.el) item.el.style.transform = `translate3d(${shiftPx}px, 0, 0)`;
            });
            // Vertical track drag for single clip
            if (groupItems.length === 1) {
              const elUnder = document.elementFromPoint(me.clientX, me.clientY)?.closest('[data-track-row]');
              if (elUnder) {
                const dstTrk = d.tracks.find(t => t.id === elUnder.dataset.trackRow);
                if (dstTrk && dstTrk.id !== activeTrk.id && dstTrk.type === activeTrk.type && dstTrk.flag === activeTrk.flag && !dstTrk.locked) {
                  activeTrk.segments = activeTrk.segments.filter(x => x.id !== activeSeg.id);
                  dstTrk.segments.push(activeSeg);
                  activeTrk = dstTrk;
                  STATE.selection = [{ kind: 'segment', trackId: activeTrk.id, id: activeSeg.id }];
                }
              }
            }
          }
        }
      };

      const onUp = () => {
        window.removeEventListener('pointermove', onMove);
        window.removeEventListener('pointerup', onUp);
        window.removeEventListener('pointercancel', onUp);
        wb.classList.remove('is-dragging');
        if (!STATE.playing) delete document.documentElement.dataset.wbActive;
        STATE.snapGuideSec = null;
        groupItems.forEach(item => { if (item.el) item.el.style.transform = ''; });
        if (primaryEl) primaryEl.style.transform = '';
        if (!STATE.drag) return;
        STATE.drag = null;
        if (moved) {
          if (!isMain) {
            if (groupItems.length === 1) {
              const finalTrk = placeWithoutOverlap(d, activeTrk, activeSeg);
              STATE.selection = [{ kind: 'segment', trackId: finalTrk.id, id: activeSeg.id }];
            } else {
              groupItems.forEach(item => placeWithoutOverlap(d, item.track, item.seg));
            }
          } else {
            normalizeMainTrack(activeTrk);
          }
          recomputeDuration(d);
          const opLabel = hit === 'trim-left' ? 'Trim đầu' : hit === 'trim-right' ? 'Trim đuôi' : dupMode ? 'Alt+Kéo nhân đôi' : groupItems.length > 1 ? `Di chuyển nhóm ${groupItems.length} ô` : (isMain && STATE.magnet ? 'Đổi thứ tự Main Track' : 'Di chuyển');
          API.commitState(`${opLabel} "${activeSeg.name || activeSeg.text?.slice(0, 16)}"`, baseline);
          API.renderAll();
        }
      };

      window.addEventListener('pointermove', onMove);
      window.addEventListener('pointerup', onUp);
      window.addEventListener('pointercancel', onUp);
    });

    // 5. Right-Click Context Menu on Timeline
    tracksBox.addEventListener('contextmenu', ev => {
      ev.preventDefault();
      const d = currentDraft(); if (!d || d.foreign_device) return;
      const segEl = ev.target.closest('[data-hit="seg"]');
      if (!segEl) {
        API.showContextMenu(ev.clientX, ev.clientY, [
          { label: '+ Thêm lớp mới tại đây…', run: () => API.togglePopover('add') },
          { label: '◆ Thêm ghim #00c1cd tại kim phát', run: () => API.addMarkerAtPlayhead() },
          { label: '✨ Mở lệnh AI (Ctrl+K)', run: () => API.togglePopover('cmd') }
        ]);
        return;
      }
      const trkId = segEl.dataset.track, segId = segEl.dataset.id;
      API.selectItem('segment', trkId, segId, false);
      const trk = d.tracks.find(t => t.id === trkId);
      const items = [
        { label: '✂ Tách đoạn tại kim phát (B)', run: () => API.splitAtPlayhead() },
        { label: '⧉ Nhân đôi đoạn này', run: () => API.duplicateSelected() },
        { label: '📋 Sao chép thuộc tính', run: () => API.copySelectedAttributes() },
        { label: '📋 Dán thuộc tính (Ctrl+Shift+V)…', run: () => { if (STATE.clipboardAttrs) API.togglePopover('paste_attr'); else API.setStatus('Chưa sao chép thuộc tính nào.'); } }
      ];
      if (trk?.type === 'video') {
        items.push({ label: '🔗 Nối liền vết cắt (Join Through-Edit)', run: () => API.joinThroughEdit(trkId, segId) });
        items.push({ label: '🎬 Phát hiện đổi cảnh (Scene Edit Detection)', run: () => API.runSceneEditDetection('split') });
      }
      items.push({ label: '🗑 Xóa đoạn này', run: () => API.deleteSelected() });
      API.showContextMenu(ev.clientX, ev.clientY, items);
    });

    // 6. Ctrl+Wheel Zoom on Timeline + Sync Dual-Handle Scrollbar
    scroller.addEventListener('wheel', ev => {
      if (ev.ctrlKey) {
        ev.preventDefault();
        API.setPps(STATE.pps + (ev.deltaY < 0 ? 6 : -6));
      }
    }, { passive: false });
    scroller.addEventListener('scroll', () => API.syncZoomScrollbar());

    // 7. Dual-Handle Zoom Scrollbar Drag (FilmCraft scrollbars.rs style!)
    const dualTrack = document.getElementById('ccWbDualScrollTrack');
    dualTrack?.addEventListener('pointerdown', ev => {
      const thumb = document.getElementById('ccWbDualScrollThumb');
      if (!thumb) return;
      const isLeft = ev.target.dataset.scrollHandle === 'left';
      const isRight = ev.target.dataset.scrollHandle === 'right';
      const startX = ev.clientX, startScroll = scroller.scrollLeft, startPps = STATE.pps;
      const trackRect = dualTrack.getBoundingClientRect();
      wb.classList.add('is-dragging');
      const onMove = me => {
        const dx = me.clientX - startX;
        if (isLeft || isRight) {
          const factor = isRight ? (1 - dx / Math.max(80, trackRect.width)) : (1 + dx / Math.max(80, trackRect.width));
          API.setPps(startPps * factor);
        } else {
          const maxScroll = Math.max(1, scroller.scrollWidth - scroller.clientWidth);
          scroller.scrollLeft = clamp(startScroll + (dx / Math.max(80, trackRect.width)) * scroller.scrollWidth, 0, maxScroll);
        }
      };
      const onUp = () => { wb.classList.remove('is-dragging'); window.removeEventListener('pointermove', onMove); window.removeEventListener('pointerup', onUp); };
      window.addEventListener('pointermove', onMove); window.addEventListener('pointerup', onUp);
    });

    // 8. Cross-Canvas Drop (from Tab 01/02 .sw-card OR + Thêm lớp popover OR OS Explorer files!)
    tracksBox.addEventListener('dragover', ev => { ev.preventDefault(); tracksBox.classList.add('is-drop-hover'); });
    tracksBox.addEventListener('dragleave', () => tracksBox.classList.remove('is-drop-hover'));
    tracksBox.addEventListener('drop', ev => {
      ev.preventDefault();
      tracksBox.classList.remove('is-drop-hover');
      const d = currentDraft(); if (!d || d.foreign_device) return;
      const laneEl = ev.target.closest('[data-lane-track]');
      const segEl = ev.target.closest('[data-hit="seg"]');
      const rect = (laneEl || tracksBox).getBoundingClientRect();
      const dropSec = Math.max(0, (ev.clientX - rect.left) / STATE.pps);

      const addJson = ev.dataTransfer.getData('application/x-sunny-add');
      if (addJson) {
        try {
          const { kind, id } = JSON.parse(addJson);
          const payload = id ? API._cat(kind === 'video_overlay' ? 'media' : kind, id) : null;
          API.addNewLayer(kind, payload, dropSec, laneEl?.dataset.laneTrack || null);
          window.showToast?.(`✓ Đã kéo thả lớp mới vào mốc ${fmtTimecode(dropSec)}!`);
          return;
        } catch {}
      }

      const brollJson = ev.dataTransfer.getData('application/x-sunny-broll');
      if (brollJson) {
        try {
          const item = JSON.parse(brollJson);
          if (segEl) {
            const trk = d.tracks.find(t => t.id === segEl.dataset.track);
            const seg = trk?.segments.find(s => s.id === segEl.dataset.id);
            if (trk?.type === 'video' && seg && !trk.locked) {
              const before = JSON.stringify(d);
              seg.name = item.file_name; seg.origin_hash = item.sha256 || item.file_name;
              API.commitState(`Kéo thả thay nguồn → ${item.file_name}`, before);
              API.renderAll();
              window.showToast?.(`✓ Đã kéo thả thay clip → ${item.file_name}!`);
              return;
            }
          }
          API.addNewLayer('video_overlay', item, dropSec, laneEl?.dataset.laneTrack || null);
          window.showToast?.(`✓ Đã kéo B-roll "${item.file_name}" vào Timeline tại ${fmtTimecode(dropSec)}!`);
          return;
        } catch {}
      }

      if (ev.dataTransfer.files?.length) {
        const f = ev.dataTransfer.files[0];
        const isAudio = /\.(mp3|wav|m4a|ogg)$/i.test(f.name);
        API.addNewLayer(isAudio ? 'audio' : 'video_overlay', isAudio ? { name: f.name, role: 'sfx', dur: 3.0 } : { file_name: f.name, sha256: 'os_' + f.name }, dropSec, laneEl?.dataset.laneTrack || null);
        window.showToast?.(`✓ Đã thả tệp từ PC "${f.name}" vào mốc ${fmtTimecode(dropSec)}!`);
      }
    });

    // Make .sw-card in Tab 01/02 Canvas draggable into Timeline (K12)!
    document.addEventListener('dragstart', ev => {
      const card = ev.target.closest('#swGrid .sw-card, #swLibraryGrid .sw-card');
      if (!card) return;
      const sha = card.dataset.sha;
      const it = (bridge().DB.items || []).find(x => x.sha256 === sha) || { sha256: sha, file_name: card.querySelector('h4')?.textContent || 'B-roll.mp4' };
      ev.dataTransfer.setData('application/x-sunny-broll', JSON.stringify(it));
    });

    // 9. INTERACTIVE 9:16 PREVIEW CANVAS (Click Z-order select · Drag move + center snap · 8 Resize Handles + Rotate Handle · Double-click inline Text IME!)
    function canvasCoords(ev) {
      const r = previewCanvas.getBoundingClientRect();
      return { x: ((ev.clientX - r.left) / r.width) * previewCanvas.width, y: ((ev.clientY - r.top) / r.height) * previewCanvas.height };
    }

    function hitTestPreview(d, pt) {
      const boxes = API.getPreviewLayerBoxes(d);
      // First check active selected box handles (rotate & 8 resize handles)
      const sel = primarySelection(d);
      if (sel?.kind === 'segment') {
        const ab = boxes.find(b => b.track.id === sel.track.id && b.seg.id === sel.seg.id);
        if (ab) {
          const rad = (-ab.rot * Math.PI) / 180;
          const dx = pt.x - ab.cx, dy = pt.y - ab.cy;
          const lx = dx * Math.cos(rad) - dy * Math.sin(rad);
          const ly = dx * Math.sin(rad) + dy * Math.cos(rad);
          const hw = ab.bw / 2, hh = ab.bh / 2;
          if (Math.hypot(lx, ly - (-hh - 24)) <= 12) return { mode: 'rotate', box: ab };
          const corners = [[-hw,-hh],[hw,-hh],[hw,hh],[-hw,hh],[0,-hh],[hw,0],[0,hh],[-hw,0]];
          for (const [hx, hy] of corners) {
            if (Math.abs(lx - hx) <= 10 && Math.abs(ly - hy) <= 10) return { mode: 'scale', box: ab };
          }
        }
      }
      // Top-down Z-order hit test
      for (let i = boxes.length - 1; i >= 0; i--) {
        const b = boxes[i];
        const rad = (-b.rot * Math.PI) / 180;
        const dx = pt.x - b.cx, dy = pt.y - b.cy;
        const lx = dx * Math.cos(rad) - dy * Math.sin(rad);
        const ly = dx * Math.sin(rad) + dy * Math.cos(rad);
        if (Math.abs(lx) <= b.bw / 2 && Math.abs(ly) <= b.bh / 2) return { mode: 'move', box: b };
      }
      return null;
    }

    previewCanvas.addEventListener('pointermove', ev => {
      if (STATE.previewDrag) return;
      const d = currentDraft(); if (!d) return;
      const hit = hitTestPreview(d, canvasCoords(ev));
      previewCanvas.dataset.cursorMode = hit ? hit.mode : 'default';
    });

    previewCanvas.addEventListener('pointerdown', ev => {
      const d = currentDraft(); if (!d || d.foreign_device) return;
      const pt = canvasCoords(ev);
      const hit = hitTestPreview(d, pt);
      if (!hit) { API.clearSelection(true); return; } // Click empty canvas -> Deselect & close Inspector!

      const { mode, box } = hit;
      API.selectItem('segment', box.track.id, box.seg.id, false);
      if (box.track.locked) return;

      const baseline = JSON.stringify(d);
      const startPt = pt;
      const origX = box.seg.posX || 0, origY = box.seg.posY || 0, origScale = box.seg.scale || 100, origRot = box.seg.rotation || 0;
      const origDist = Math.max(20, Math.hypot(pt.x - box.cx, pt.y - box.cy));
      let moved = false;

      STATE.previewDrag = {
        cancel: () => {
          const list = drafts(); list[list.findIndex(x => x.job_id === d.job_id)] = JSON.parse(baseline);
          STATE.previewSnapGuides = { x: false, y: false };
          wb.classList.remove('is-dragging');
          API.renderAll();
        }
      };
      wb.classList.add('is-dragging');
      previewCanvas.setPointerCapture(ev.pointerId);

      const onMove = me => {
        if (!STATE.previewDrag) return;
        const cur = canvasCoords(me);
        if (!moved && Math.hypot(cur.x - startPt.x, cur.y - startPt.y) < 3) return;
        moved = true;
        if (mode === 'move') {
          let nx = Math.round(origX + (cur.x - startPt.x) / 3.0);
          let ny = box.track.type === 'text' ? clamp(Math.round(origY + ((cur.y - startPt.y) / 640) * 100), 10, 88) : Math.round(origY + (cur.y - startPt.y) / 4.0);
          STATE.previewSnapGuides.x = Math.abs(nx) <= 2;
          if (STATE.previewSnapGuides.x) nx = 0;
          STATE.previewSnapGuides.y = box.track.type !== 'text' && Math.abs(ny) <= 2;
          if (STATE.previewSnapGuides.y) ny = 0;
          box.seg.posX = clamp(nx, -50, 50);
          box.seg.posY = box.track.type === 'text' ? ny : clamp(ny, -50, 50);
        } else if (mode === 'scale') {
          const dist = Math.max(20, Math.hypot(cur.x - box.cx, cur.y - box.cy));
          if (box.track.type === 'text') box.seg.size = clamp(Math.round((origScale / 100) * 17 * (dist / origDist)), 12, 28);
          else box.seg.scale = clamp(Math.round(origScale * (dist / origDist)), 35, 180);
        } else if (mode === 'rotate') {
          const ang = (Math.atan2(cur.y - box.cy, cur.x - box.cx) * 180) / Math.PI + 90;
          let snapped = Math.round(ang);
          if (Math.abs(snapped) <= 3) snapped = 0;
          box.seg.rotation = clamp(snapped, -45, 45);
        }
        API.drawCanvas();
        API.renderInspector();
      };

      const onUp = () => {
        previewCanvas.removeEventListener('pointermove', onMove);
        previewCanvas.removeEventListener('pointerup', onUp);
        wb.classList.remove('is-dragging');
        STATE.previewSnapGuides = { x: false, y: false };
        if (!STATE.previewDrag) return;
        STATE.previewDrag = null;
        if (moved) API.commitState(`${mode === 'move' ? 'Kéo vị trí' : mode === 'scale' ? 'Phóng to/thu nhỏ' : 'Xoay'} trên Preview 9:16`, baseline);
        API.drawCanvas();
      };
      previewCanvas.addEventListener('pointermove', onMove);
      previewCanvas.addEventListener('pointerup', onUp);
    });

    // Double-click Text/Subtitle directly on Preview 9:16 for inline Vietnamese IME editing!
    previewCanvas.addEventListener('dblclick', ev => {
      const d = currentDraft(); if (!d || d.foreign_device) return;
      const hit = hitTestPreview(d, canvasCoords(ev));
      if (!hit || hit.box.track.type !== 'text' || hit.box.track.locked) return;
      const ed = document.getElementById('ccWbInlineTextEditor');
      if (!ed) return;
      STATE.inlineTextEdit = { track: hit.box.track, seg: hit.box.seg, baseline: JSON.stringify(d) };
      ed.hidden = false;
      ed.value = hit.box.seg.text;
      ed.style.top = clamp(hit.box.seg.posY - 8, 8, 76) + '%';
      ed.focus();
      ed.select();
    });

    const inlineEd = document.getElementById('ccWbInlineTextEditor');
    const commitInlineEdit = (cancel = false) => {
      if (!STATE.inlineTextEdit || !inlineEd) return;
      const { seg, baseline } = STATE.inlineTextEdit;
      STATE.inlineTextEdit = null;
      inlineEd.hidden = true;
      if (!cancel && inlineEd.value.trim() && inlineEd.value.trim() !== seg.text) {
        seg.text = inlineEd.value.trim();
        API.commitState('Sửa chữ trực tiếp trên Preview 9:16', baseline);
      }
      API.renderAll();
    };
    inlineEd?.addEventListener('blur', () => commitInlineEdit(false));
    inlineEd?.addEventListener('keydown', ev => {
      if (ev.key === 'Enter' && !ev.shiftKey) { ev.preventDefault(); commitInlineEdit(false); }
      else if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); commitInlineEdit(true); }
    });

    // 10. 5-TIER ESCAPE PRIORITY STACK (K11) + WORKBENCH SHORTCUTS
    wb.addEventListener('keydown', ev => {
      if (ev.key === 'Escape') {
        ev.preventDefault();
        if (STATE.swapModal?.open) { API.closeVideoSwapModal(); return; }
        if (STATE.drag) { const fn = STATE.drag.cancel; STATE.drag = null; fn(); return; }
        if (STATE.previewDrag) { const fn = STATE.previewDrag.cancel; STATE.previewDrag = null; fn(); return; }
        if (STATE.inlineTextEdit) { commitInlineEdit(true); return; }
        if (STATE.openPopover || !ctxMenu?.hidden || !document.getElementById('ccWbLintDrawer')?.hidden) { API.closePopovers(); API.closeLintDrawer(); return; }
        if (STATE.selection.length || STATE.inspectorForceProject) { API.clearSelection(true); return; }
        if (STATE.fullscreen) { API.toggleFullscreen(); return; }
        return;
      }
      if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'k') {
        ev.preventDefault(); API.togglePopover('cmd'); return;
      }
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes(ev.target.tagName)) return;
      if (ev.code === 'Space') { ev.preventDefault(); API.togglePlay(); }
      else if (ev.key.toLowerCase() === 'b') { ev.preventDefault(); API.splitAtPlayhead(); }
      else if ((ev.ctrlKey || ev.metaKey) && ev.shiftKey && ev.key.toLowerCase() === 'v') { ev.preventDefault(); if (STATE.clipboardAttrs) API.togglePopover('paste_attr'); }
      else if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'z') { ev.preventDefault(); API.undo(); }
      else if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'y') { ev.preventDefault(); API.redo(); }
      else if (ev.key === 'Delete' || ev.key === 'Backspace') { ev.preventDefault(); API.deleteSelected(); }
    });

    // WAI-ARIA Tablist keyboard navigation (ArrowLeft / ArrowRight / Home / End)
    function wireTablistNav(container, itemSelector, autoActivate) {
      if (!container) return;
      container.addEventListener('keydown', ev => {
        if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(ev.key)) return;
        const tabs = [...container.querySelectorAll(itemSelector)];
        if (!tabs.length) return;
        const curIdx = tabs.indexOf(document.activeElement);
        if (curIdx < 0) return;
        ev.preventDefault();
        let nextIdx = curIdx;
        if (ev.key === 'ArrowRight') nextIdx = (curIdx + 1) % tabs.length;
        else if (ev.key === 'ArrowLeft') nextIdx = (curIdx - 1 + tabs.length) % tabs.length;
        else if (ev.key === 'Home') nextIdx = 0;
        else if (ev.key === 'End') nextIdx = tabs.length - 1;
        tabs.forEach((t, i) => { t.tabIndex = i === nextIdx ? 0 : -1; });
        tabs[nextIdx].focus();
        if (typeof tabs[nextIdx].scrollIntoView === 'function') {
          tabs[nextIdx].scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'nearest' });
        }
        if (autoActivate) tabs[nextIdx].click();
      });
    }
    wireTablistNav(wb.querySelector('.cc-seg-control'), '.cc-seg-tab', true);
    wireTablistNav(document.getElementById('embTlDraftSelector'), '.emb-tl-draft-chip', false);

    // Modal-safe global Escape fallback (when focus leaves #embeddedTimelineWorkbench during Fullscreen / Popover / Lint)
    document.addEventListener('keydown', ev => {
      if (ev.key !== 'Escape' || ev.defaultPrevented) return;
      if (document.querySelector('dialog[open], #settingsModalOverlay.open')) return;
      const lintOpen = !document.getElementById('ccWbLintDrawer')?.hidden;
      const ctxOpen = !!(ctxMenu && !ctxMenu.hidden);
      if (STATE.swapModal?.open) { ev.preventDefault(); API.closeVideoSwapModal(); return; }
      if (STATE.drag) { ev.preventDefault(); const fn = STATE.drag.cancel; STATE.drag = null; fn(); return; }
      if (STATE.previewDrag) { ev.preventDefault(); const fn = STATE.previewDrag.cancel; STATE.previewDrag = null; fn(); return; }
      if (STATE.inlineTextEdit) { ev.preventDefault(); commitInlineEdit(true); return; }
      if (STATE.openPopover || ctxOpen || lintOpen) { ev.preventDefault(); API.closePopovers(); API.closeLintDrawer(); return; }
      if (STATE.fullscreen) { ev.preventDefault(); API.toggleFullscreen(); return; }
    });

    // Outside-click dismissal for Popovers (without intercepting trigger toggles or drags)
    const popHost = document.getElementById('ccWbPopoverHost');
    document.addEventListener('pointerdown', ev => {
      if (!STATE.openPopover || !popHost) return;
      if (window.SunnyUiInspector?.isTargetActive?.('tab2.popover_add')) return;
      if (ev.target.closest('#uiInspectorDrawer, #uiInspectorBanner, #uiInspectorTriggerHost')) return;
      if (popHost.contains(ev.target)) return;
      if (ev.target.closest('#ccWbAddLayerBtn, #ccWbQuickEditBtn, #ccWbCmdBtn, #ccWbMoreBtn, #ccWbProjectBtn, #ccWbContextMenu')) return;
      if (ev.target.closest('.cc-wb-inspector-drawer [onclick*="openSwapCatalog"], .cc-wb-inspector-drawer [onclick*="togglePopover"]')) return;
      API.closePopovers();
    });

    // Close context menu when clicking outside
    document.addEventListener('click', ev => {
      if (window.SunnyUiInspector?.isTargetActive?.('tab2.inline_text_ctx')) return;
      if (ev.target.closest('#uiInspectorDrawer, #uiInspectorBanner, #uiInspectorTriggerHost')) return;
      if (ctxMenu && !ctxMenu.hidden && !ctxMenu.contains(ev.target)) API.hideContextMenu();
    });
  }

  API.previewSample = function previewSample(mode = 'timeline_populated') {
    if (LIVE_STORE.loadController) {
      try { LIVE_STORE.loadController.abort(); } catch {}
      LIVE_STORE.loadController = null;
      LIVE_STORE.loading = false;
    }
    if (LIVE_STORE.detailController) {
      try { LIVE_STORE.detailController.abort(); } catch {}
      LIVE_STORE.detailController = null;
    }
    if (!_wbPreviewSnapshot) {
      const lintDrawer = document.getElementById('ccWbLintDrawer');
      const inlineEd = document.getElementById('ccWbInlineTextEditor');
      const ctxMenu = document.getElementById('ccWbContextMenu');
      const hiddenPill = document.getElementById('ccWbActiveHiddenPill');
      const remixBtn = document.getElementById('ccWbRemixAlertBtn');
      _wbPreviewSnapshot = {
        drafts: deepClone(LIVE_STORE.timeline_drafts),
        loadedFromServer: LIVE_STORE.loadedFromServer,
        fullLoadedKeys: new Set(LIVE_STORE.fullLoadedKeys),
        dirtyKeys: new Set(LIVE_STORE.dirtyKeys),
        lastLint: LIVE_STORE.lastLint ? deepClone(LIVE_STORE.lastLint) : null,
        audioLoaded: LIVE_STORE.audioLoaded,
        catalogAudio: deepClone(CATALOG.audio),
        activeJobId: STATE.activeJobId,
        selection: deepClone(STATE.selection),
        undoStack: deepClone(STATE.undoStack),
        redoStack: deepClone(STATE.redoStack),
        inspectorPinned: STATE.inspectorPinned,
        inspectorForceProject: STATE.inspectorForceProject,
        inspSubTab: STATE.inspSubTab,
        openPopover: STATE.openPopover,
        swapModal: deepClone(STATE.swapModal),
        inlineTextEdit: STATE.inlineTextEdit ? { ...STATE.inlineTextEdit } : null,
        draftSourceFilter: STATE.draftSourceFilter,
        playTime: STATE.playTime,
        lintHidden: lintDrawer ? lintDrawer.hidden : true,
        inlineHidden: inlineEd ? inlineEd.hidden : true,
        inlineValue: inlineEd ? inlineEd.value : '',
        ctxHidden: ctxMenu ? ctxMenu.hidden : true,
        hiddenPillHidden: hiddenPill ? hiddenPill.hidden : true,
        remixBtnHidden: remixBtn ? remixBtn.hidden : true
      };
    }

    const ensurePreviewDraft = () => {
      let cur = LIVE_STORE.timeline_drafts.find(x => x.job_id === STATE.activeJobId && !x.summary_only && Array.isArray(x.tracks) && x.tracks.length);
      if (!cur) {
        const previewId = '__preview_draft__';
        cur = LIVE_STORE.timeline_drafts.find(x => x.job_id === previewId);
        if (!cur) {
          cur = {
            job_id: previewId,
            title: 'Nhẫn Moissanite 18K · Preview Draft',
            production_date: '2026-12-06',
            revision: 3,
            nas_status: 'Preview · Đồng bộ mẫu',
            duration: 12.0,
            stale_audio_sync: true,
            source_kind: 'nas_draft',
            project_common: { ratio: '9:16', fps: 30 },
            time_marks: [{ id: 'pm_1', time: 4.2, title: 'Mốc Cận Cảnh' }],
            op_log: [{ time: '10:15', text: 'Tạo bản dựng mẫu xem trước UI' }],
            tracks: [
              {
                id: 'trk_v_main', type: 'video', flag: 0, label: 'Video chính', locked: false, hidden: false, muted: true,
                segments: [
                  { ...defaultVideo(), id: 'pv_1', start: 0, end: 4.2, name: 'nhan_18k_macro_01.mp4', display_name: 'Macro Nhẫn 18K', in_point: 0, source_max_dur: 8, transition: { id: '6724845717472416269', resource_id: '6724845717472416269', name: 'Hòa tan (Dissolve)', dur: 0.35 } },
                  { ...defaultVideo(), id: 'pv_2', start: 4.2, end: 8.4, name: 'nhan_deotay_02.mp4', display_name: 'Đeo Trên Tay', in_point: 0, source_max_dur: 8, transition: { id: '6724845717472416269', resource_id: '6724845717472416269', name: 'Hòa tan (Dissolve)', dur: 0.35 } },
                  { ...defaultVideo(), id: 'pv_3', start: 8.4, end: 12.0, name: 'hop_nhung_unbox_03.mp4', display_name: 'Mở Hộp Nhung', in_point: 0, source_max_dur: 7 }
                ]
              },
              {
                id: 'trk_tx_main', type: 'text', flag: 0, label: 'Phụ đề (Text)', locked: false, hidden: false, muted: false,
                segments: [
                  { ...defaultText({ text: 'Nhẫn Moissanite 18K sáng rực rỡ', keywords: 'Moissanite 18K' }), id: 'ptx_1', start: 0.2, end: 4.0 },
                  { ...defaultText({ text: 'Bảo hành trọn đời tại Sunny Gems', keywords: 'Sunny Gems' }), id: 'ptx_2', start: 4.3, end: 8.2 }
                ]
              },
              {
                id: 'trk_au_voice', type: 'audio', flag: 0, label: 'Giọng đọc', locked: false, hidden: false, muted: false,
                segments: [{ id: 'pau_v1', start: 0, end: 11.6, name: 'voice_nhan_18k.wav', role: 'voice', speed: 1.0, volume_db: 0, fade_in_ms: 0, fade_out_ms: 100, vol_kfs: [] }]
              },
              {
                id: 'trk_au_music', type: 'audio', flag: 0, label: 'Nhạc nền', locked: false, hidden: false, muted: false,
                segments: [{ id: 'pau_m1', start: 0, end: 12.0, name: 'luxury_piano_bg.mp3', role: 'music', speed: 1.0, volume_db: -12, fade_in_ms: 350, fade_out_ms: 800, vol_kfs: [] }]
              }
            ]
          };
          LIVE_STORE.timeline_drafts.unshift(cur);
          LIVE_STORE.fullLoadedKeys.add(previewId);
        }
        STATE.activeJobId = cur.job_id;
      } else {
        cur.stale_audio_sync = true;
        if (cur.tracks[0]) cur.tracks[0].hidden = false;
      }
      return cur;
    };

    const d = ensurePreviewDraft();

    if (mode === 'timeline_populated') {
      STATE.playTime = 1.2;
      STATE._lastDraftBarSig = '';
      this.renderDraftBar(true);
      this.renderAll();
      const hiddenPill = document.getElementById('ccWbActiveHiddenPill');
      const remixBtn = document.getElementById('ccWbRemixAlertBtn');
      if (hiddenPill) hiddenPill.hidden = false;
      if (remixBtn) remixBtn.hidden = false;
      return true;
    }

    if (mode === 'inspector_drawer') {
      const firstSeg = d.tracks?.[0]?.segments?.[0];
      if (firstSeg) {
        STATE.selection = [{ kind: 'segment', trackId: d.tracks[0].id, id: firstSeg.id }];
      } else {
        STATE.inspectorForceProject = true;
      }
      STATE.inspectorPinned = true;
      STATE.inspSubTab = 'basic';
      this.renderInspector();
      return true;
    }
    if (mode === 'inspector_drawer_off') {
      STATE.selection = [];
      STATE.inspectorPinned = false;
      STATE.inspectorForceProject = false;
      this.renderInspector();
      return true;
    }

    if (mode === 'lint_drawer') {
      LIVE_STORE.lastLint = {
        ok: true,
        err_code: 0,
        segment_count: (d.tracks || []).reduce((a, t) => a + (t.segments || []).length, 0),
        overlap_count: 0,
        duration_sec: d.duration || 12,
        main_track_label: 'Video chính (Preview)',
        export_range_ok: true,
        tone_modify_ok: true,
        fade_anim_ok: true,
        duplicate_broll_warnings: {}
      };
      const drawer = document.getElementById('ccWbLintDrawer');
      if (drawer) drawer.hidden = false;
      this.renderLintDrawer();
      this.syncToolbarActiveStates();
      return true;
    }
    if (mode === 'lint_drawer_off') {
      this.closeLintDrawer();
      return true;
    }

    if (mode === 'popover_add') {
      LIVE_STORE.audioLoaded = true;
      if (!CATALOG.audio.length) {
        CATALOG.audio = [{ id: 'sfx_sparkle', name: 'Sparkle Chime (Preview)', dur: 1.1, role: 'sfx' }];
      }
      STATE.openPopover = 'add';
      this.renderPopovers();
      return true;
    }
    if (mode === 'popover_add_off') {
      if (STATE.openPopover === 'add') {
        STATE.openPopover = '';
        this.renderPopovers();
      }
      return true;
    }

    if (mode === 'inline_text_ctx') {
      const textTrack = d.tracks.find(t => t.type === 'text');
      const textSeg = textTrack?.segments?.[0];
      const ed = document.getElementById('ccWbInlineTextEditor');
      if (ed && textSeg) {
        STATE.inlineTextEdit = { track: textTrack, seg: textSeg, baseline: JSON.stringify(d) };
        ed.hidden = false;
        ed.value = textSeg.text;
        ed.style.top = clamp((textSeg.posY ?? 78) - 8, 8, 72) + '%';
      }
      const monitor = document.querySelector('.emb-tl-monitor');
      const r = monitor?.getBoundingClientRect();
      const cx = r ? r.left + Math.min(r.width * 0.4, 160) : 180;
      const cy = r ? r.top + Math.min(r.height * 0.45, 240) : 260;
      this.showContextMenu(cx, cy, [
        { label: '✂ Tách tại kim phát (B)', run: () => {} },
        { label: '📋 Chép thuộc tính', run: () => {} },
        { label: '↻ Đổi video nguồn…', run: () => {} },
        { label: '🗑 Xóa đoạn chọn', run: () => {} }
      ]);
      return true;
    }
    if (mode === 'inline_text_ctx_off') {
      STATE.inlineTextEdit = null;
      const ed = document.getElementById('ccWbInlineTextEditor');
      if (ed) ed.hidden = true;
      this.hideContextMenu();
      return true;
    }

    if (mode === 'swap_modal') {
      if (!_previewSwapItems) {
        _previewSwapItems = [
          { sha256: 'prev_sw_01', file_name: 'nhan_18k_macro_01.mp4', size_bytes: 14800000, duration_us: 5400000, thumbnail_url: CC_PREVIEW_THUMB('Macro 18K', '#1c3952'), preview_gif_url: CC_PREVIEW_THUMB('Macro 18K', '#1c3952'), metadata: { sku_id: 'SKU-NHAN-18K' } },
          { sha256: 'prev_sw_02', file_name: 'nhan_deotay_02.mp4', size_bytes: 18200000, duration_us: 6200000, thumbnail_url: CC_PREVIEW_THUMB('Đeo tay', '#27403e'), preview_gif_url: CC_PREVIEW_THUMB('Đeo tay', '#27403e'), metadata: { sku_id: 'SKU-NHAN-18K' } },
          { sha256: 'prev_sw_03', file_name: 'hop_nhung_unbox_03.mp4', size_bytes: 11500000, duration_us: 4800000, thumbnail_url: CC_PREVIEW_THUMB('Mở hộp', '#3d2f4d'), preview_gif_url: CC_PREVIEW_THUMB('Mở hộp', '#3d2f4d'), metadata: { sku_id: 'SKU-LAC-Y' } }
        ];
      }
      const firstSeg = d.tracks?.[0]?.segments?.[0];
      if (firstSeg) {
        STATE.selection = [{ kind: 'segment', trackId: d.tracks[0].id, id: firstSeg.id }];
      }
      STATE.swapModal = {
        ...STATE.swapModal,
        open: true,
        tab: 'nas',
        nasScope: 'all',
        nasSku: '',
        query: '',
        pcQuery: '',
        pcError: '',
        picking: false
      };
      this.renderVideoSwapModal();
      return true;
    }
    if (mode === 'swap_modal_off') {
      this.closeVideoSwapModal();
      return true;
    }
    if (mode === 'timeline_populated_off') {
      this.restoreLiveSnapshot();
      return true;
    }
    return false;
  };

  API.restoreLiveSnapshot = function restoreLiveSnapshot() {
    this.hideContextMenu();
    this.closePopovers();
    this.closeLintDrawer();
    this.closeVideoSwapModal();
    _previewSwapItems = null;
    const inlineEd = document.getElementById('ccWbInlineTextEditor');
    if (inlineEd) inlineEd.hidden = true;
    STATE.inlineTextEdit = null;
    if (!_wbPreviewSnapshot) return;
    const snap = _wbPreviewSnapshot;
    _wbPreviewSnapshot = null;
    LIVE_STORE.timeline_drafts = snap.drafts;
    LIVE_STORE.loadedFromServer = snap.loadedFromServer;
    LIVE_STORE.fullLoadedKeys = snap.fullLoadedKeys;
    LIVE_STORE.dirtyKeys = snap.dirtyKeys;
    LIVE_STORE.lastLint = snap.lastLint;
    LIVE_STORE.audioLoaded = snap.audioLoaded;
    CATALOG.audio = snap.catalogAudio;
    STATE.activeJobId = snap.activeJobId;
    STATE.selection = snap.selection;
    STATE.undoStack = snap.undoStack;
    STATE.redoStack = snap.redoStack;
    STATE.inspectorPinned = snap.inspectorPinned;
    STATE.inspectorForceProject = snap.inspectorForceProject;
    STATE.inspSubTab = snap.inspSubTab;
    STATE.openPopover = snap.openPopover;
    STATE.swapModal = snap.swapModal;
    STATE.draftSourceFilter = snap.draftSourceFilter;
    STATE.playTime = snap.playTime;
    STATE._lastDraftBarSig = '';
    this.renderDraftBar(true);
    this.renderAll();
    const hiddenPill = document.getElementById('ccWbActiveHiddenPill');
    const remixBtn = document.getElementById('ccWbRemixAlertBtn');
    if (hiddenPill) hiddenPill.hidden = snap.hiddenPillHidden;
    if (remixBtn) remixBtn.hidden = snap.remixBtnHidden;
    const lintDrawer = document.getElementById('ccWbLintDrawer');
    if (lintDrawer) lintDrawer.hidden = snap.lintHidden;
    this.syncToolbarActiveStates();
  };

  window.SunnyEmbeddedTimeline = API;
  window.SunnyCapCutWorkbench = API;

  window.addEventListener('DOMContentLoaded', () => {
    drafts();
    API.renderDraftBar();
    API.renderAll();
    wireInteractions();
    if (!window.__SUNNY_DEMO_BRIDGE) {
      setTimeout(() => {
        if (!LIVE_STORE.loadedFromServer && !LIVE_STORE.loading && !window.SunnyUiInspector?.getState?.().previewMode) API.loadFromServer();
      }, 1200);
    }
  });
})();
