import { AuraClash } from '/ui/vendor/aura-clash-ui/src/bundle.js';

const STORAGE = {
  uiTheme: 'capcut_jewelry_3d_theme_editor',
  element: 'sunny.aura.element',
  vfxMode: 'sunny.aura.vfx',
  motion: 'sunny.aura.motion',
  sound: 'sunny.aura.sound',
};

const VALID_ELEMENTS = ['arcane', 'thunder', 'solar', 'sunny'];
const ELEMENT_META = [
  { id: 'arcane', label: 'Arcane' },
  { id: 'thunder', label: 'Thunder' },
  { id: 'solar', label: 'Solar' },
  { id: 'sunny', label: 'Sunny Gold' },
];

const SHADOW_RESPONSIVE_CSS = `
:host,
.ac-body,
.cell {
  max-width: 100%;
  min-width: 0;
  box-sizing: border-box;
}
:host {
  overflow: visible;
}
:host(:hover) {
  z-index: 12;
}
.cell {
  overflow: visible;
  contain: layout;
}
.stage,
.tabs {
  overflow: visible;
}
:host([compact]) .ac-body .stage,
:host([compact]) .ac-body .tabs-wrap,
:host([compact]) .ac-body .ki,
:host([compact]) .ac-body .radio-wrap,
:host([compact]) .ac-body .tp-wrap,
:host([compact]) .ac-body .meter-wrap,
:host([compact]) .ac-body .drop-wrap,
:host([compact]) .ac-body .copy-wrap {
  max-width: 100%;
  min-width: 0;
}
:host([compact]) .ac-body .radio label {
  min-width: 0;
}
:host([compact]) .ac-body .clash-wrap {
  min-width: 0;
  width: 100%;
  max-width: 240px;
}
:host([compact]) .ac-body .tabs button {
  min-width: 0;
}
:host([compact]) .ac-body .tabs .tab-slider {
  transition: left 200ms cubic-bezier(0.22, 1, 0.36, 1), width 200ms cubic-bezier(0.22, 1, 0.36, 1), box-shadow 180ms ease;
}
:host([compact]) .ac-body .tabs .tab-ghost {
  display: none;
}
@media (max-width: 640px) {
  :host([compact]) .ac-body .tabs-wrap {
    padding: 10px 4px 6px;
    width: 100%;
  }
  :host([compact]) .ac-body .tabs {
    width: 100%;
    max-width: 100%;
    transform: none;
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  :host([compact]) .ac-body .tabs button {
    min-width: 0;
    padding: 8px 6px;
    font-size: 11px;
    letter-spacing: 0.02em;
    white-space: normal;
    line-height: 1.22;
    text-align: center;
  }
  :host([compact]) .ac-body .tabs .tab-slider {
    transition: left 180ms ease-out, width 180ms ease-out, box-shadow 180ms ease;
  }
  :host([compact]) .ac-body .tabs .tab-ghost {
    display: none;
  }
  :host([compact]) .ac-body .radio {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 6px;
  }
  :host([compact]) .ac-body .radio label {
    height: auto;
    min-height: 40px;
    padding: 6px 10px;
    font-size: 12.5px;
    white-space: normal;
    line-height: 1.2;
  }
  :host([compact]) .ac-body .tp-row {
    padding: 7px 10px;
    gap: 8px;
  }
  :host([compact]) .ac-body .tp-cap {
    font-size: 11.5px;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  :host([compact]) .ac-body .clash-wrap {
    max-width: 100%;
  }
  :host([compact]) .ac-body .seal-wrap,
  :host([compact]) .ac-body .seal-btn {
    min-width: 0;
    max-width: 100%;
  }
}
@media (max-width: 420px) {
  :host([compact]) .ac-body .radio {
    grid-template-columns: minmax(0, 1fr);
  }
}
@media (prefers-reduced-motion: reduce) {
  .ac-body *,
  .ac-body *::before,
  .ac-body *::after {
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important;
  }
}
`;

let shadowResponsiveSheet = null;
function getShadowResponsiveSheet() {
  if (shadowResponsiveSheet) return shadowResponsiveSheet;
  if (typeof CSSStyleSheet === 'function' && 'replaceSync' in CSSStyleSheet.prototype) {
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(SHADOW_RESPONSIVE_CSS);
    shadowResponsiveSheet = sheet;
  }
  return shadowResponsiveSheet;
}

function injectShadowResponsiveStyle(rootOrEl) {
  if (!rootOrEl) return;
  const targets = rootOrEl.shadowRoot
    ? [rootOrEl]
    : Array.from(
        rootOrEl.querySelectorAll?.(
          'aura-tabs, aura-input, aura-radio, aura-toggle, aura-slider, aura-meter, aura-dropzone, aura-copy, aura-hold, aura-button, aura-toast'
        ) || []
      );
  for (const el of targets) {
    const sr = el?.shadowRoot;
    if (!sr) continue;
    const sheet = sr.adoptedStyleSheets !== undefined ? getShadowResponsiveSheet() : null;
    if (sheet) {
      if (!sr.adoptedStyleSheets.includes(sheet)) {
        sr.adoptedStyleSheets = [...sr.adoptedStyleSheets, sheet];
      }
      sr.querySelector('style[data-ac-bridge-responsive="1"]')?.remove();
    } else {
      let st = sr.querySelector('style[data-ac-bridge-responsive="1"]');
      if (!st) {
        st = document.createElement('style');
        st.dataset.acBridgeResponsive = '1';
        st.textContent = SHADOW_RESPONSIVE_CSS;
        sr.appendChild(st);
      }
    }
  }
}

let shadowObserverInstalled = false;
function installShadowResponsiveObserver() {
  if (shadowObserverInstalled) return;
  shadowObserverInstalled = true;
  injectShadowResponsiveStyle(document);
  if (typeof MutationObserver === 'function' && document.body) {
    const mo = new MutationObserver((mutations) => {
      for (const m of mutations) {
        for (const node of m.addedNodes) {
          if (node.nodeType !== 1) continue;
          if (node.tagName?.startsWith('AURA-')) {
            injectShadowResponsiveStyle(node);
          } else if (node.querySelector?.('aura-tabs, aura-input, aura-radio, aura-toggle, aura-slider, aura-meter, aura-dropzone, aura-copy, aura-hold, aura-button, aura-toast')) {
            injectShadowResponsiveStyle(node);
          }
        }
      }
    });
    mo.observe(document.body, { childList: true, subtree: true });
  }
}

function safeRead(key, fallback) {
  try {
    const val = localStorage.getItem(key);
    return val || fallback;
  } catch {
    return fallback;
  }
}

function safeWrite(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {}
}

const VALID_UI_THEMES = ['aura-clash', 'rubber-hose', 'atelier'];
function normalizeUiTheme(raw) {
  return VALID_UI_THEMES.includes(raw) ? raw : 'aura-clash';
}

function getPrefs() {
  const uiTheme = safeRead(STORAGE.uiTheme, 'aura-clash');
  const rawEl = safeRead(STORAGE.element, 'arcane');
  const element = VALID_ELEMENTS.includes(rawEl) ? rawEl : 'arcane';
  const soundOn = safeRead(STORAGE.sound, 'on') !== 'off';
  return {
    uiTheme: normalizeUiTheme(uiTheme),
    element,
    vfxMode: 'full',
    motion: 'smooth',
    soundOn,
  };
}

let state = getPrefs();
let toastWrapInstalled = false;
let toastAutoHideTimer = 0;

function syncControlBarDom() {
  const bar = document.getElementById('auraClashControlBar');
  const isAura = state.uiTheme === 'aura-clash';
  const isHose = state.uiTheme === 'rubber-hose';
  const isAtelier = state.uiTheme === 'atelier';
  if (bar) bar.hidden = false;

  bar?.querySelectorAll('[data-ui-theme]').forEach((btn) => {
    const on = btn.dataset.uiTheme === state.uiTheme;
    btn.classList.toggle('is-active', on);
    btn.setAttribute('aria-checked', String(on));
  });

  const acLeftSub = document.getElementById('acThemeSubControls');
  const acRightSub = document.getElementById('acRightControls');
  const rhRightSub = document.getElementById('rhRightControls');
  const atRightSub = document.getElementById('atRightControls');
  if (acLeftSub) acLeftSub.hidden = !isAura;
  if (acRightSub) acRightSub.hidden = !isAura;
  if (rhRightSub) rhRightSub.hidden = !isHose;
  if (atRightSub) atRightSub.hidden = !isAtelier;

  bar?.querySelectorAll('[data-el]').forEach((btn) => {
    const on = btn.dataset.el === state.element;
    btn.classList.toggle('is-active', on);
    btn.setAttribute('aria-checked', String(on));
  });

  const soundBtn = document.getElementById('acBtnSound');
  if (soundBtn) {
    soundBtn.classList.toggle('is-active', state.soundOn);
    soundBtn.setAttribute('aria-pressed', String(state.soundOn));
    soundBtn.textContent = state.soundOn ? '🔊 Sound: Bật' : '🔇 Sound: Tắt';
  }
}

function applyRuntimeState({ wave = false } = {}) {
  const isAura = state.uiTheme === 'aura-clash';
  document.documentElement.dataset.auraTheme = 'dark';
  document.documentElement.dataset.auraElement = state.element;

  if (typeof window.setTheme3D === 'function') {
    window.setTheme3D(state.uiTheme);
  } else {
    document.body.setAttribute('data-theme', state.uiTheme);
  }

  try {
    AuraClash.setTheme('dark');
    AuraClash.setElement(state.element, { wave });
    AuraClash.setMotion('smooth');
    AuraClash.muted = !state.soundOn || !isAura;
    AuraClash.field(isAura);
    document.querySelectorAll('.ac-step2-vfx-canvas, .ac-srt-vfx-canvas').forEach((cv) => {
      cv.hidden = !isAura;
      cv.style.display = isAura ? '' : 'none';
    });
    const srtWs = document.getElementById('elevenLabsSttWorkspace');
    if (srtWs) {
      srtWs.dispatchEvent(new CustomEvent('ac:theme-sync', { detail: { isAura, element: state.element } }));
    }
    if (isAura) {
      const swRoot = document.getElementById('sourceWorkspaceRoot');
      if (swRoot) swRoot.querySelector('.sw-canvas') && swRoot.dispatchEvent(new CustomEvent('ac:theme-restored'));
      if (srtWs && !srtWs.closest('[hidden]')) srtWs.dispatchEvent(new CustomEvent('ac:theme-restored'));
    }
  } catch (err) {
    console.warn('[SunnyAuraClash] WebGL/runtime sync fallback:', err);
  }

  syncControlBarDom();
}

function ensureControlBar() {
  if (document.getElementById('auraClashControlBar')) return;
  const topbar = document.querySelector('.atelier-topbar');
  if (!topbar) return;

  const bar = document.createElement('div');
  bar.id = 'auraClashControlBar';
  bar.setAttribute('aria-label', 'Bộ chuyển đổi giao diện Studio (Aura Clash · Rubber Hose · Atelier)');
  bar.innerHTML = `
    <div class="ac-bar-left">
      <div class="sunny-ui-switcher" role="radiogroup" aria-label="Chọn giao diện Studio">
        <button type="button" class="sunny-ui-tab" id="acBtnRestoreAura" role="radio" data-ui-theme="aura-clash" aria-checked="true" title="Giao diện Aura Clash (Anime Võ Đạo WebGL2)">⚡ Aura Clash</button>
        <button type="button" class="sunny-ui-tab" id="rhBtnSelectTheme" role="radio" data-ui-theme="rubber-hose" aria-checked="false" title="Giao diện Rubber Hose (Hoạt hình cổ điển thập niên 1930)">🎬 Rubber Hose</button>
        <button type="button" class="sunny-ui-tab" id="acBtnBackupTheme" role="radio" data-ui-theme="atelier" aria-checked="false" title="Giao diện Atelier cổ điển">🏛️ Atelier</button>
      </div>
      <div class="ac-theme-subbar" id="acThemeSubControls">
        <div class="ac-el-group" role="radiogroup" aria-label="Chọn hệ màu năng lượng">
          ${ELEMENT_META.map(
            (el) =>
              `<button type="button" class="ac-el-btn" role="radio" data-el="${el.id}" aria-checked="false"><span class="ac-el-dot"></span><span>${el.label}</span></button>`
          ).join('')}
        </div>
      </div>
    </div>
    <div class="ac-bar-right">
      <div class="ac-theme-subbar" id="acRightControls">
        <button type="button" class="ac-pill" id="acBtnSound" title="Bật/tắt âm thanh hiệu ứng Aura Clash">🔊 Sound: Bật</button>
      </div>
      <div class="ac-theme-subbar" id="rhRightControls" hidden>
        <span class="rh-bar-badge">✒️ 1930s Ink &amp; Cel</span>
        <button type="button" class="rh-pill-btn is-active" id="rhBtnFilm" aria-pressed="true" title="Bật/tắt lớp hạt phim nhựa, bụi máy chiếu & viền sepia 1930s (không ảnh hưởng màu khung video)">🎞️ Phim cổ 1930s: Bật</button>
        <button type="button" class="rh-pill-btn is-active" id="rhBtnSound" aria-pressed="true" title="Bật/tắt âm thanh hoạt hình cổ điển 1930s">🔊 Sound: Bật</button>
      </div>
      <div class="ac-theme-subbar" id="atRightControls" hidden>
        <span class="ac-atelier-tag">🏛️ Studio Cổ điển</span>
      </div>
    </div>
  `;
  topbar.insertAdjacentElement('afterend', bar);

  bar.addEventListener('click', (ev) => {
    const uiBtn = ev.target.closest('[data-ui-theme]');
    if (uiBtn) {
      SunnyAura.setUiTheme(uiBtn.dataset.uiTheme);
      return;
    }
    const elBtn = ev.target.closest('[data-el]');
    if (elBtn) {
      SunnyAura.setElement(elBtn.dataset.el);
      return;
    }
    if (ev.target.closest('#acBtnSound')) {
      SunnyAura.setMuted(state.soundOn);
    }
  });
}

function wireMainTabs() {
  const modeBar = document.querySelector('#editorStudioMain .atelier-mode-bar');
  const nativeCreate = document.getElementById('modeTab_create');
  const nativeTimeline = document.getElementById('modeTab_timeline');
  const nativeSrt = document.getElementById('modeTab_srt');
  if (!modeBar || !nativeCreate || !nativeTimeline) return;
  if (document.getElementById('acTabsSlot')) return;

  const shell = document.createElement('div');
  shell.id = 'acTabsShell';
  shell.className = 'ac-tabs-shell';
  modeBar.insertAdjacentElement('beforebegin', shell);

  const slot = document.createElement('div');
  slot.id = 'acTabsSlot';
  slot.className = 'ac-slot';
  slot.innerHTML = `<aura-tabs id="acMainTabs" compact tabs="🎬 1 · Tạo & Dựng clip|✂️ 2 · Timeline & Chỉnh sửa|🎙️ 3 · Tạo srt"></aura-tabs>`;
  shell.append(slot, modeBar);

  const auraTabs = document.getElementById('acMainTabs');
  if (!auraTabs) return;
  injectShadowResponsiveStyle(auraTabs);

  let syncingFromNative = false;
  auraTabs.addEventListener('change', (ev) => {
    if (syncingFromNative) return;
    const idx = Number(ev.detail);
    const mode = idx === 1 ? 'timeline' : (idx === 2 ? 'srt' : 'create');
    window.SunnyModes?.switchMode?.(mode);
    if (AuraClash.glass) AuraClash.glass.rectsDirty = true;
  });

  const syncTabHighlight = () => {
    const srtActive = nativeSrt?.getAttribute('aria-selected') === 'true';
    const tlActive = nativeTimeline.getAttribute('aria-selected') === 'true';
    const want = srtActive ? 2 : (tlActive ? 1 : 0);
    if (AuraClash.glass) AuraClash.glass.rectsDirty = true;
    if (auraTabs.selected !== want && typeof auraTabs.select === 'function') {
      syncingFromNative = true;
      try {
        auraTabs.select(want);
      } finally {
        syncingFromNative = false;
      }
    }
  };

  const tabObserver = new MutationObserver(syncTabHighlight);
  tabObserver.observe(nativeCreate, { attributes: true, attributeFilter: ['aria-selected'] });
  tabObserver.observe(nativeTimeline, { attributes: true, attributeFilter: ['aria-selected'] });
  if (nativeSrt) {
    tabObserver.observe(nativeSrt, { attributes: true, attributeFilter: ['aria-selected'] });
  }
}

function wireStep1Controls() {
  const titleInput = document.getElementById('srcTitleInput');
  if (titleInput && !document.getElementById('acTitleInputSlot')) {
    const slot = document.createElement('div');
    slot.id = 'acTitleInputSlot';
    slot.className = 'ac-slot';
    slot.innerHTML = `<aura-input id="acTitleInput" compact label="Tiêu đề video" placeholder="Nhập tiêu đề video (tùy chọn — Enter để chốt)…"></aura-input>`;
    titleInput.insertAdjacentElement('afterend', slot);

    const auraInp = document.getElementById('acTitleInput');
    if (auraInp) {
      injectShadowResponsiveStyle(auraInp);
      auraInp.value = titleInput.value || '';
      auraInp.addEventListener('input', () => {
        if (titleInput.value !== auraInp.value) {
          titleInput.value = auraInp.value;
          titleInput.dispatchEvent(new Event('input', { bubbles: true }));
        }
      });
      auraInp.addEventListener('aura-submit', () => {
        window.SunnyScriptSource?.submitSingle?.();
      });
      titleInput.addEventListener('input', () => {
        if (auraInp.value !== titleInput.value) auraInp.value = titleInput.value;
      });
    }
  }

  const audioBtn = document.getElementById('srcModeBtn_audio');
  const talkBtn = document.getElementById('srcModeBtn_talking');
  const segGroup = audioBtn?.closest('.mode-seg-group');
  if (segGroup && !document.getElementById('acModeRadioSlot')) {
    const slot = document.createElement('div');
    slot.id = 'acModeRadioSlot';
    slot.className = 'ac-slot';
    slot.innerHTML = `<aura-radio id="acModeRadio" compact label="Kiểu dựng" options="🎙️ Audio + B-roll|🎬 Người nói + B-roll" value="🎙️ Audio + B-roll"></aura-radio>`;
    segGroup.insertAdjacentElement('afterend', slot);

    const radio = document.getElementById('acModeRadio');
    if (radio) {
      injectShadowResponsiveStyle(radio);
      let syncing = false;
      radio.addEventListener('change', (ev) => {
        if (syncing) return;
        const val = String(ev.detail || radio.value || '');
        const mode = val.includes('Người nói') ? 'talking_head_broll' : 'audio_full_broll';
        window.SunnyScriptSource?.setSingleMode?.(mode, true);
      });
      const syncFromButtons = () => {
        const isTalking = talkBtn?.classList.contains('is-active');
        const want = isTalking ? '🎬 Người nói + B-roll' : '🎙️ Audio + B-roll';
        if (radio.value !== want && typeof radio.pick === 'function') {
          syncing = true;
          try {
            radio.pick(want);
          } finally {
            syncing = false;
          }
        }
      };
      const obs = new MutationObserver(syncFromButtons);
      if (audioBtn) obs.observe(audioBtn, { attributes: true, attributeFilter: ['class'] });
      if (talkBtn) obs.observe(talkBtn, { attributes: true, attributeFilter: ['class'] });
    }
  }
}

function formatStep2ProgressLabel(pct, text, kind) {
  if (pct >= 100 || kind === 'success') return '✓ Đã lưu B-roll lên NAS · 100%';
  if (pct >= 80) return `☁️ Đang xác nhận trên NAS · ${pct}%`;
  if (pct >= 25) return `⬆️ Đang tải lên NAS · ${pct}%`;
  return `⚡ Đang chuẩn bị tệp · ${pct}%`;
}

function syncAuraMeterControl(meterEl, pct, stageText) {
  if (!meterEl) return;
  const clamped = Math.max(0, Math.min(100, Math.round(Number(pct) || 0)));
  const label = stageText ? String(stageText) : `${clamped}%`;
  if (typeof meterEl.setStatus === 'function') meterEl.setStatus(label);
  meterEl.status = label;
  if (typeof meterEl.set === 'function') meterEl.set(clamped / 100);
  else meterEl.value = clamped;
  if (window.AuraClash?.glass) window.AuraClash.glass.rectsDirty = true;
}

function mountStep2ProgressSlot(swRoot) {
  if (!swRoot) return null;
  const swProg = swRoot.querySelector('.sw-progress');
  if (!swProg) return null;
  let slot = document.getElementById('acStep2ProgressSlot');
  if (!slot) {
    slot = document.createElement('div');
    slot.id = 'acStep2ProgressSlot';
    slot.className = 'ac-slot ac-progress-meter-slot';
    slot.hidden = true;
    slot.innerHTML = `<aura-meter id="acStep2ProgressMeter" compact mode="progress" stages="1. Chuẩn bị|2. Tải lên NAS|3. Xác nhận" value="0" label="Tiến độ lưu B-roll lên NAS"></aura-meter>`;
    swProg.insertAdjacentElement('afterend', slot);
  }
  return slot;
}

function wireStep2Workspace() {
  const swRoot = document.getElementById('sourceWorkspaceRoot');
  if (!swRoot) return;

  let step2FxHost = null;
  let step2Fx = null;
  let step2Ro = null;

  const cleanupStep2Vfx = () => {
    step2Ro?.disconnect?.();
    step2Ro = null;
    step2Fx?.destroy?.();
    step2Fx = null;
    step2FxHost = null;
  };

  const getStep2Vfx = () => {
    if (document.body.getAttribute('data-theme') !== 'aura-clash') {
      if (step2Fx?.cv) {
        step2Fx.cv.hidden = true;
        step2Fx.cv.style.display = 'none';
      }
      return null;
    }
    const canvasHost = swRoot.querySelector('.sw-canvas');
    if (!canvasHost) {
      cleanupStep2Vfx();
      return null;
    }
    if (step2FxHost !== canvasHost || !step2Fx?.cv?.isConnected) {
      cleanupStep2Vfx();
      if (typeof AuraClash.VfxCanvas !== 'function') return null;
      const fx = new AuraClash.VfxCanvas(canvasHost, { z: 25, bleed: 12 });
      fx.dark = true;
      fx.cv.className = 'ac-step2-vfx-canvas';
      fx.size();
      if (typeof ResizeObserver === 'function') {
        step2Ro = new ResizeObserver(() => {
          if (canvasHost.isConnected) fx.size();
        });
        step2Ro.observe(canvasHost);
      }
      step2FxHost = canvasHost;
      step2Fx = fx;
    }
    step2Fx.cv.hidden = false;
    step2Fx.cv.style.display = '';
    return step2Fx;
  };

  const flashHudBadge = () => {
    const hud = swRoot.querySelector('[data-sw-selected]');
    if (!hud) return;
    hud.classList.remove('ac-hud-flash');
    void hud.offsetWidth;
    hud.classList.add('ac-hud-flash');
  };

  const fireStep2Fx = (targetEl, kind) => {
    if (document.body.getAttribute('data-theme') !== 'aura-clash' || !targetEl) return;
    const fx = getStep2Vfx();
    const canvasHost = swRoot.querySelector('.sw-canvas');
    if (!fx || !canvasHost) return;
    const hr = canvasHost.getBoundingClientRect();
    const tr = targetEl.getBoundingClientRect();
    if (!hr.width || !tr.width) return;
    const cx = tr.left - hr.left + tr.width * 0.5;
    const cy = tr.top - hr.top + tr.height * 0.5;
    const el = AuraClash.getElement?.() || AuraClash.ELEMENTS?.arcane;
    const hx = el?.hex;
    if (!hx) return;
    const sfx = AuraClash.sound;
    fx.size();

    if (kind === 'card-select') {
      fx.ring(cx, cy, { r0: 14, r1: 68, dur: 340, color: hx.ring, outerColor: hx.ringOut, width: 4 });
      fx.sparks(cx, cy, { n: 12, speed: 195, dur: 400, colors: hx.sparks, size: 3.4, gravity: 130 });
      sfx?.comboTick?.(Math.max(1, swRoot.querySelectorAll('#swGrid .sw-card.selected').length));
      flashHudBadge();
    } else if (kind === 'card-unselect') {
      fx.sparks(cx, cy, { n: 6, speed: 120, dur: 260, colors: hx.sparks, size: 2.6, gravity: 90 });
      sfx?.toggleOff?.();
    } else if (kind === 'pick-source') {
      fx.ring(cx, cy, { r0: 12, r1: 72, dur: 360, color: hx.ring, outerColor: hx.ringOut, width: 4.5 });
      fx.sparks(cx, cy, { n: 15, speed: 220, dur: 440, colors: hx.sparks, size: 3.8, gravity: 150 });
      sfx?.flashStep?.(true);
    } else if (kind === 'nas-toggle') {
      fx.compressRings(cx, cy, { hw: 76, hh: 24, dur: 340, pri: hx.pri, sec: hx.sec });
      fx.bolt(cx - 88, cy + 12, cx + 88, cy + 12, { dur: 240, color: hx.boltOut, midColor: hx.boltMid, outerColorDark: hx.boltDark });
      sfx?.beamSweep?.(1.08);
    } else if (kind === 'nas-add') {
      fx.ring(cx, cy, { r0: 10, r1: 58, dur: 320, color: hx.ring, outerColor: hx.ringOut, width: 3.8 });
      fx.sparks(cx, cy, { n: 14, speed: 205, dur: 400, colors: hx.sparks, size: 3.4, gravity: 120 });
      sfx?.parryClang?.();
      flashHudBadge();
    } else if (kind === 'nas-remove') {
      fx.sparks(cx, cy, { n: 7, speed: 130, dur: 280, colors: hx.sparks, size: 2.6, gravity: 100 });
      sfx?.toggleOff?.();
    } else if (kind === 'bulk-action') {
      fx.slash(cx - 72, cy + 10, cx + 72, cy - 10, { dur: 300, color: hx.slash, midColor: hx.slashMid });
      fx.sparks(cx, cy, { n: 16, speed: 215, dur: 420, colors: hx.sparks, size: 3.5, gravity: 140 });
      sfx?.slash?.(1.12);
    } else if (kind === 'submit') {
      fx.ring(cx, cy, { r0: 14, r1: 96, dur: 420, color: hx.ring, outerColor: hx.ringOut, width: 5.5 });
      fx.compressRings(cx, cy, { hw: 92, hh: 26, dur: 380, pri: hx.pri, sec: hx.sec });
      fx.sparks(cx, cy, { n: 20, speed: 250, dur: 500, colors: hx.sparks, size: 4, gravity: 160, debris: true });
      sfx?.dropImpact?.();
    }
  };

  if (!swRoot.dataset.acStep2VfxBound) {
    swRoot.dataset.acStep2VfxBound = '1';
    swRoot.addEventListener('ac:theme-restored', () => getStep2Vfx());
    swRoot.addEventListener('click', (ev) => {
      if (document.body.getAttribute('data-theme') !== 'aura-clash') return;
      const t = ev.target;
      if (!t || typeof t.closest !== 'function') return;

      const cardToggle = t.closest('[data-sw="select-source"], .sw-card-select');
      if (cardToggle) {
        const card = cardToggle.closest('.sw-card');
        if (card) {
          requestAnimationFrame(() => {
            fireStep2Fx(card, card.classList.contains('selected') ? 'card-select' : 'card-unselect');
          });
        }
        return;
      }

      const pickBtn = t.closest('[data-sw="toggle-classify"], [data-sw="pick-dropzone"], [data-sw="pick-local-files"], [data-sw="files"], [data-sw="pick-local-folder"], #swBasketExpandBar .sw-button');
      if (pickBtn) {
        fireStep2Fx(pickBtn, 'pick-source');
        return;
      }

      const nasToggle = t.closest('[data-sw="toggle-nas-drawer"]');
      if (nasToggle) {
        fireStep2Fx(nasToggle, 'nas-toggle');
        return;
      }

      const nasAdd = t.closest('[data-sw="nas-add"]');
      if (nasAdd) {
        fireStep2Fx(nasAdd.closest('.sw-mini-card') || nasAdd, 'nas-add');
        return;
      }

      const nasRemove = t.closest('[data-sw="nas-remove"]');
      if (nasRemove) {
        fireStep2Fx(nasRemove.closest('.sw-mini-card') || nasRemove, 'nas-remove');
        return;
      }

      const bulkBtn = t.closest('[data-sw="select-all"], [data-sw="apply"]');
      if (bulkBtn) {
        fireStep2Fx(bulkBtn, 'bulk-action');
        return;
      }

      const submitBtn = t.closest('[data-sw="submit"]:not(:disabled)');
      if (submitBtn) {
        fireStep2Fx(submitBtn, 'submit');
      }
    });
  }

  const enhanceStep2Dom = () => {
    const canvasBody = swRoot.querySelector('.sw-canvas-body');
    const grid = swRoot.querySelector('#swGrid');
    if (canvasBody && grid && !document.getElementById('acDropzoneSlot')) {
      const slot = document.createElement('div');
      slot.id = 'acDropzoneSlot';
      slot.className = 'ac-slot';
      slot.innerHTML = `<aura-dropzone id="acBrollDropzone" compact label="Kéo thả video / thư mục vào đây · hoặc bấm để mở thư mục chọn video (0s upload)" accept=".mp4,.mov,.mkv,.webm,.avi,.m4v" multiple></aura-dropzone>`;
      grid.insertAdjacentElement('beforebegin', slot);

      const dz = document.getElementById('acBrollDropzone');
      dz?.toggleAttribute('disabled', !!window.SunnySources?.isBusy?.());
      dz?.addEventListener('aura-files', (ev) => {
        const rawFiles = ev.detail || dz.files;
        const fileArr = rawFiles ? Array.from(rawFiles) : [];
        if (!fileArr.length) return;
        fireStep2Fx(slot, 'pick-source');
        if (typeof window.SunnySources?.resolveLocalFiles === 'function') {
          Promise.resolve(window.SunnySources.resolveLocalFiles(fileArr)).catch((err) => {
            console.warn('[SunnyAuraClash] Dropzone resolveLocalFiles failed:', err);
            window.showToast?.('⚠ ' + (err?.message || 'Không nạp được video từ khay kéo thả.'));
          });
        } else {
          const localInput = document.getElementById('swLocalFileInput') || document.getElementById('swFileInput');
          if (localInput && typeof DataTransfer === 'function') {
            try {
              const dt = new DataTransfer();
              for (const f of fileArr) dt.items.add(f);
              localInput.files = dt.files;
              localInput.dispatchEvent(new Event('change', { bubbles: true }));
            } catch (err) {
              console.warn('[SunnyAuraClash] Dropzone file handoff failed:', err);
            }
          }
        }
        setTimeout(() => {
          if (dz.isConnected && typeof dz.reset === 'function') dz.reset();
        }, 2400);
      });
    }

    const progSlot = mountStep2ProgressSlot(swRoot);
    if (progSlot) {
      const span = swRoot.querySelector('[data-sw-progress]');
      const stEl = swRoot.querySelector('[data-sw-status]');
      const rawPct = span ? (Number(span.dataset.pct) || parseFloat(span.style.width) || 0) : 0;
      const pct = Math.max(0, Math.min(100, Math.round(rawPct)));
      progSlot.hidden = !(pct > 0);
      if (pct > 0) {
        const kind = stEl?.classList?.contains('success') ? 'success' : '';
        syncAuraMeterControl(document.getElementById('acStep2ProgressMeter'), pct, formatStep2ProgressLabel(pct, stEl?.textContent || '', kind));
      }
    }

    getStep2Vfx();
  };

  enhanceStep2Dom();
  new MutationObserver(enhanceStep2Dom).observe(swRoot, { childList: true });
}

function wireStep3Controls() {
  const buildBtnNative = document.querySelector('[onclick*="buildSingleAudioModeDraft"]');
  const actionWrap = buildBtnNative?.closest('.mode-primary-actions');
  if (actionWrap && !document.getElementById('acStep3ActionDeck')) {
    const deck = document.createElement('div');
    deck.id = 'acStep3ActionDeck';
    deck.className = 'ac-slot';

    const row = document.createElement('div');
    row.id = 'acBuildActionRow';
    row.className = 'ac-slot';
    row.innerHTML = `<aura-button id="acBuildMainBtn" compact label="🚀 TỰ DỰNG 8 BƯỚC →"></aura-button>`;

    deck.append(row);
    actionWrap.insertAdjacentElement('afterend', deck);

    const acBuildBtn = document.getElementById('acBuildMainBtn');
    acBuildBtn?.addEventListener('click', () => {
      window.SunnyModes?.buildSingleAudioModeDraft?.();
    });
  }

  const inlineToggles = document.querySelector('.mode-toggles-inline');
  if (inlineToggles && !document.getElementById('acStep3TogglesSlot')) {
    const slot = document.createElement('div');
    slot.id = 'acStep3TogglesSlot';
    slot.className = 'ac-slot';
    const pairs = [
      { id: 'acTogTrim', chkId: 'm2SmartTrimChk', label: '🔇 Cắt khoảng lặng' },
      { id: 'acTogVoice', chkId: 'm2VoiceLayersChk', label: '🎙️ Giọng 2 lớp' },
      { id: 'acTogCap', chkId: 'm2HighlightCapChk', label: '💬 Phụ đề nổi bật' },
    ];
    slot.innerHTML = pairs
      .map((p) => {
        const chk = document.getElementById(p.chkId);
        return `<aura-toggle id="${p.id}" compact label="${p.label}" ${chk?.checked ? 'checked' : ''}></aura-toggle>`;
      })
      .join('');
    inlineToggles.insertAdjacentElement('afterend', slot);

    pairs.forEach(({ id, chkId }) => {
      const tog = document.getElementById(id);
      const chk = document.getElementById(chkId);
      if (!tog || !chk) return;
      let lock = false;
      tog.addEventListener('change', () => {
        if (lock) return;
        const want = !!tog.checked;
        if (chk.checked !== want) {
          lock = true;
          try {
            chk.checked = want;
            chk.dispatchEvent(new Event('change', { bubbles: true }));
          } finally {
            lock = false;
          }
        }
      });
      chk.addEventListener('change', () => {
        if (lock) return;
        if (!!tog.checked !== chk.checked) {
          lock = true;
          try {
            tog.checked = chk.checked;
          } finally {
            lock = false;
          }
        }
      });
    });
  }
}

function wireProgressMeters() {
  // 1) Workflow Build Progress (#workflowTaskPanel)
  const panel = document.getElementById('workflowTaskPanel');
  const syncWorkflowMeter = (detail = null) => {
    const hostPanel = document.getElementById('workflowTaskPanel');
    const progWrap = hostPanel?.querySelector('.wf-progress-wrap');
    const nativeProg = progWrap?.querySelector('progress.workflow-progress');
    if (!progWrap || !nativeProg) return;
    let slot = document.getElementById('acWorkflowProgressSlot');
    if (!slot || !slot.isConnected || !progWrap.contains(slot)) {
      slot = document.createElement('div');
      slot.id = 'acWorkflowProgressSlot';
      slot.className = 'ac-slot ac-progress-meter-slot';
      slot.innerHTML = `<aura-meter id="acWorkflowProgressMeter" compact mode="progress" stages="1. Lập kế hoạch|2. Đóng gói Draft|3. Hoàn tất" value="0" label="Tiến độ dựng video"></aura-meter>`;
      nativeProg.insertAdjacentElement('afterend', slot);
    }
    const maxVal = Math.max(1, Number(nativeProg.max || 100));
    const val = Math.max(0, Number(nativeProg.value || 0));
    const domPct = maxVal === 100 ? Math.round(val) : Math.round((val / maxVal) * 100);
    const pct = detail && detail.pct !== undefined ? Math.max(0, Math.min(100, Math.round(detail.pct))) : domPct;
    const stageLabel = (detail && detail.stageLabel) || nativeProg.dataset.stageLabel || 'Đang xử lý';
    const taskStatus = (detail && detail.status) || nativeProg.dataset.taskStatus || '';
    const statusText = (pct >= 100 || taskStatus === 'success')
      ? `✓ ${stageLabel || 'Hoàn tất'} · 100%`
      : `⚡ ${stageLabel} · ${pct}%`;
    syncAuraMeterControl(document.getElementById('acWorkflowProgressMeter'), pct, statusText);
  };
  if (panel) {
    let wfRaf = 0;
    const scheduleWf = () => {
      if (wfRaf) return;
      wfRaf = requestAnimationFrame(() => { wfRaf = 0; syncWorkflowMeter(null); });
    };
    new MutationObserver(scheduleWf).observe(panel, { childList: true, attributes: true });
    syncWorkflowMeter(null);
  }
  window.addEventListener('sunny:workflow-progress', (ev) => {
    if (ev.detail?.active !== false) syncWorkflowMeter(ev.detail);
  });

  // 2) Step 2 B-roll Upload / NAS Commit Progress (#sourceWorkspaceRoot)
  window.addEventListener('sunny:sw-progress', (ev) => {
    const swRoot = document.getElementById('sourceWorkspaceRoot');
    const slot = mountStep2ProgressSlot(swRoot);
    if (!slot) return;
    const pct = Math.max(0, Math.min(100, Math.round(Number(ev.detail?.progress) || 0)));
    slot.hidden = !(pct > 0);
    const meterEl = document.getElementById('acStep2ProgressMeter');
    if (pct > 0) {
      syncAuraMeterControl(meterEl, pct, formatStep2ProgressLabel(pct, ev.detail?.text || '', ev.detail?.kind || ''));
    } else {
      syncAuraMeterControl(meterEl, 0, '');
    }
  });

  // 3) Vibi TTS Generation Progress (#srcVibiProgressWrap)
  const vibiWrap = document.getElementById('srcVibiProgressWrap');
  const vibiBar = document.getElementById('srcVibiProgressBar');
  if (vibiWrap && vibiBar && !document.getElementById('acVibiProgressSlot')) {
    const vSlot = document.createElement('div');
    vSlot.id = 'acVibiProgressSlot';
    vSlot.className = 'ac-slot ac-progress-meter-slot';
    vSlot.innerHTML = `<aura-meter id="acVibiProgressMeter" compact mode="progress" stages="1. Báo giá|2. Tạo giọng|3. Tải audio" value="0" label="Tiến độ tạo giọng đọc AI"></aura-meter>`;
    vibiBar.insertAdjacentElement('afterend', vSlot);
  }
  window.addEventListener('sunny:vibi-progress', (ev) => {
    const slot = document.getElementById('acVibiProgressSlot');
    const meterEl = document.getElementById('acVibiProgressMeter');
    if (!slot || !meterEl) return;
    if (!ev.detail || ev.detail.active === false) {
      slot.hidden = true;
      syncAuraMeterControl(meterEl, 0, '');
      return;
    }
    const pct = Math.max(0, Math.min(100, Math.round(Number(ev.detail.pct) || 0)));
    slot.hidden = false;
    const text = ev.detail.text || `Đang tạo giọng Vibi · ${pct}%`;
    const statusText = pct >= 100 ? text : `⚡ ${text}`;
    syncAuraMeterControl(meterEl, pct, statusText);
  });

  // 4) Folder Intake Analysis Progress (#folderIntakePanel)
  const fiPanel = document.getElementById('folderIntakePanel');
  const syncFolderIntakeMeter = (detail = null) => {
    const box = document.querySelector('#folderIntakePanel .fi-progress-box');
    const nativeProg = box?.querySelector('progress.workflow-progress');
    if (!box || !nativeProg) return;
    let slot = document.getElementById('acFolderIntakeProgressSlot');
    if (!slot || !slot.isConnected || !box.contains(slot)) {
      slot = document.createElement('div');
      slot.id = 'acFolderIntakeProgressSlot';
      slot.className = 'ac-slot ac-progress-meter-slot';
      slot.innerHTML = `<aura-meter id="acFolderIntakeMeter" compact mode="progress" stages="1. Quét thư mục|2. Phân tích|3. Nạp bài" value="0" label="Tiến độ nhập thư mục"></aura-meter>`;
      nativeProg.insertAdjacentElement('afterend', slot);
    }
    const domPct = Math.max(0, Math.min(100, Math.round(Number(nativeProg.value || 0))));
    const pct = detail && detail.pct !== undefined ? Math.max(0, Math.min(100, Math.round(detail.pct))) : domPct;
    const phase = (detail && detail.phase) || box.querySelector('[data-fi-phase]')?.textContent?.trim() || 'Đang phân tích…';
    const statusText = pct >= 100 ? '✓ Hoàn tất phân tích · 100%' : `⚡ ${phase} · ${pct}%`;
    syncAuraMeterControl(document.getElementById('acFolderIntakeMeter'), pct, statusText);
  };
  if (fiPanel) {
    let fiRaf = 0;
    const scheduleFi = () => {
      if (fiRaf) return;
      fiRaf = requestAnimationFrame(() => { fiRaf = 0; syncFolderIntakeMeter(null); });
    };
    new MutationObserver(scheduleFi).observe(fiPanel, { childList: true, attributes: true });
    syncFolderIntakeMeter(null);
  }
  window.addEventListener('sunny:folder-intake-progress', (ev) => {
    if (ev.detail?.active !== false) syncFolderIntakeMeter(ev.detail);
  });
}

function wireTimelineControls() {
  const zoomInp = document.getElementById('ccWbZoomSlider');
  const zoomWrap = zoomInp?.closest('.cc-wb-zoom-wrap');
  if (zoomInp && zoomWrap && !document.getElementById('acTimelineZoomSliderSlot')) {
    const slot = document.createElement('div');
    slot.id = 'acTimelineZoomSliderSlot';
    slot.className = 'ac-slot';
    const ppsToPct = (pps) => Math.max(0, Math.min(100, Math.round(((Number(pps) - 12) / (90 - 12)) * 100)));
    const pctToPps = (pct) => Math.max(12, Math.min(90, Math.round(12 + (Number(pct) / 100) * (90 - 12))));
    slot.innerHTML = `<span class="ac-zoom-lbl" aria-hidden="true">🔍</span><aura-slider id="acZoomSlider" compact value="${ppsToPct(zoomInp.value || 26)}" label="Zoom"></aura-slider>`;
    zoomWrap.insertAdjacentElement('afterend', slot);

    const auraSlider = document.getElementById('acZoomSlider');
    if (auraSlider) {
      injectShadowResponsiveStyle(auraSlider);
      let syncing = false;
      const pushZoom = (pct) => {
        if (syncing) return;
        const pps = pctToPps(pct);
        syncing = true;
        try {
          zoomInp.value = String(pps);
          window.SunnyEmbeddedTimeline?.setPps?.(pps);
        } finally {
          syncing = false;
        }
      };
      auraSlider.addEventListener('input', () => pushZoom(auraSlider.value));
      auraSlider.addEventListener('change', (ev) => pushZoom(ev.detail ?? auraSlider.value));
      zoomInp.addEventListener('input', () => {
        if (syncing) return;
        const pct = ppsToPct(zoomInp.value);
        if (Math.abs(auraSlider.value - pct) >= 2 && typeof auraSlider.set === 'function') {
          syncing = true;
          try {
            auraSlider.set(pct);
          } finally {
            syncing = false;
          }
        }
      });
    }
  }

  const sendNasBtn = document.getElementById('embTlSendNasBtn');
  const openCapcutBtn = document.getElementById('ccWbOpenCapcutBtn');
  const handoffGroup = sendNasBtn?.closest('.cc-handoff-group');
  if (handoffGroup && !document.getElementById('acTimelineHoldNasSlot')) {
    const holdSlot = document.createElement('div');
    holdSlot.id = 'acTimelineHoldNasSlot';
    holdSlot.className = 'ac-slot';
    holdSlot.innerHTML = `<aura-hold id="acHoldSendNas" compact label="☁️ GIỮ GỬI NAS"></aura-hold>`;
    sendNasBtn.insertAdjacentElement('afterend', holdSlot);

    const holdEl = document.getElementById('acHoldSendNas');
    holdEl?.addEventListener('aura-confirm', () => {
      window.SunnyEmbeddedTimeline?.sendDirectlyToNas?.();
      setTimeout(() => {
        if (typeof holdEl.reset === 'function') holdEl.reset();
      }, 1800);
    });

    if (openCapcutBtn && !document.getElementById('acTimelineCapcutBtnSlot')) {
      const btnSlot = document.createElement('div');
      btnSlot.id = 'acTimelineCapcutBtnSlot';
      btnSlot.className = 'ac-slot';
      btnSlot.innerHTML = `<aura-button id="acOpenCapcutBtn" compact label="🎬 MỞ CAPCUT"></aura-button>`;
      openCapcutBtn.insertAdjacentElement('afterend', btnSlot);
      document.getElementById('acOpenCapcutBtn')?.addEventListener('click', () => {
        window.SunnyEmbeddedTimeline?.openCapcutOptional?.();
      });
    }
  }

  const cleanBtn = document.querySelector('.atelier-history-maintenance button[onclick*="cleanupOldBuildsUI"]');
  if (cleanBtn && !document.getElementById('acCleanupHoldSlot')) {
    const cleanSlot = document.createElement('div');
    cleanSlot.id = 'acCleanupHoldSlot';
    cleanSlot.className = 'ac-slot';
    cleanSlot.innerHTML = `<aura-hold id="acHoldCleanup" compact label="🗑️ GIỮ ĐỂ DỌN NHÁP CŨ"></aura-hold>`;
    cleanBtn.insertAdjacentElement('afterend', cleanSlot);

    const holdClean = document.getElementById('acHoldCleanup');
    holdClean?.addEventListener('aura-confirm', () => {
      if (typeof window.cleanupOldBuildsUI === 'function') window.cleanupOldBuildsUI();
      setTimeout(() => {
        if (typeof holdClean.reset === 'function') holdClean.reset();
      }, 1800);
    });
  }
}

function wireCopyProjectPath() {
  const connControls = document.querySelector('.atelier-connection-controls');
  const rootInp = document.getElementById('editorProjectRoot');
  if (!connControls || !rootInp || document.getElementById('acCopyPathSlot')) return;

  const slot = document.createElement('div');
  slot.id = 'acCopyPathSlot';
  slot.className = 'ac-slot';
  const initText = rootInp.value?.trim() || '\\\\MYCLOUDPR4100\\editor\\Project T';
  slot.innerHTML = `<div class="ac-copy-hint">Sao chép nhanh đường dẫn dự án NAS</div><aura-copy id="acCopyProjectPath" compact text="${initText.replace(/"/g, '&quot;')}"></aura-copy>`;
  connControls.insertAdjacentElement('afterend', slot);

  const copyEl = document.getElementById('acCopyProjectPath');
  if (copyEl) {
    const syncText = () => {
      const next = rootInp.value?.trim();
      if (next && copyEl.text !== next) copyEl.text = next;
    };
    rootInp.addEventListener('input', syncText);
    rootInp.addEventListener('change', syncText);
    new MutationObserver(syncText).observe(rootInp, { attributes: true, attributeFilter: ['value'] });
  }
}

const CAPCUT_SCAN_DROPZONE_SHADOW_CSS = `
:host([data-scan-only="1"]) {
  display: block;
  width: 100%;
  pointer-events: none !important;
  user-select: none !important;
}
:host([data-scan-only="1"]) .ac-body,
:host([data-scan-only="1"]) .ac-body * {
  pointer-events: none !important;
}
:host([data-scan-only="1"]) .ac-body .cell {
  background: transparent !important;
  border: 0 !important;
  box-shadow: none !important;
  padding: 0 !important;
  min-height: 0 !important;
  overflow: visible !important;
}
:host([data-scan-only="1"]) .ac-body .cell::before,
:host([data-scan-only="1"]) .ac-body .cell::after,
:host([data-scan-only="1"]) .ac-body #l-dropzone,
:host([data-scan-only="1"]) .ac-body .line,
:host([data-scan-only="1"]) .ac-body .drop-file,
:host([data-scan-only="1"]) .ac-body .drop-cursor,
:host([data-scan-only="1"]) .ac-body .drop-chips,
:host([data-scan-only="1"]) .ac-body .drop-verified,
:host([data-scan-only="1"]) .ac-body .drop-zone > svg,
:host([data-scan-only="1"]) .ac-body input[type="file"] {
  display: none !important;
}
:host([data-scan-only="1"]) .ac-body .stage {
  min-height: 0 !important;
  padding: 0 !important;
  display: flex;
  justify-content: center;
  align-items: center;
  overflow: visible !important;
}
:host([data-scan-only="1"]) .ac-body .drop-wrap {
  width: 100% !important;
  max-width: 100% !important;
  padding: 96px 0 74px !important;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
}
:host([data-scan-only="1"]) .ac-body .drop-stage {
  width: 260px !important;
  height: 172px !important;
}
:host([data-scan-only="1"]) .ac-body .drop-zone {
  width: 236px !important;
  height: 144px !important;
  border-radius: 18px !important;
  padding: 12px 16px !important;
  gap: 6px !important;
  text-align: center;
  cursor: default !important;
}
:host([data-scan-only="1"]) .ac-body .dz-lbl,
:host([data-scan-only="1"]) .ac-body .drop-zone.hover .dz-lbl,
:host([data-scan-only="1"]) .ac-body .drop-zone.locking .dz-lbl {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 5px;
  line-height: 1.25;
  opacity: 1 !important;
}
:host([data-scan-only="1"]) .ac-body .ac-scan-core-kicker {
  font-size: 10px;
  font-weight: 900;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: var(--el-sec, #e9b8ff);
  padding: 2px 9px;
  border-radius: 999px;
  background: rgba(168, 72, 255, 0.18);
  border: 1px solid rgba(216, 168, 255, 0.38);
}
:host([data-scan-only="1"]) .ac-body .ac-scan-core-title {
  font-size: 14px;
  font-weight: 900;
  letter-spacing: 0.03em;
  color: #ffffff;
  text-shadow: 0 0 14px var(--el-glow, rgba(168, 72, 255, 0.75));
}
:host([data-scan-only="1"]) .ac-body .ac-scan-core-sub {
  font-size: 11.5px;
  font-weight: 600;
  color: rgba(226, 234, 255, 0.82);
}
`;

const capCutScanFxState = {
  phase: 'idle',
  seq: 0,
  lastCount: 0,
  runCount: 0,
};
let capCutScanDriver = null;

function wireSrtTabVfx() {
  const host = document.getElementById('elevenLabsSttWorkspace');
  if (!host || host.dataset.acSrtVfxBound === '1') return;
  host.dataset.acSrtVfxBound = '1';

  let srtFx = null;
  let srtRo = null;
  let runAura = null;
  let runAuraRo = null;

  const isAuraActive = () =>
    document.body.getAttribute('data-theme') === 'aura-clash' && !host.closest('[hidden]');

  // 0) Mount Loading-Only <aura-dropzone> (01 Pentagon Glyphs -> 02 Alchemy Forge) for 1-Click "⚡ CapCut PC" Scan
  const draftCard = document.getElementById('elsttDraftCard');
  const draftHead = draftCard?.querySelector('.elstt-card-head');
  if (draftCard && draftHead && !document.getElementById('acCapCutScanSlot')) {
    const scanSlot = document.createElement('div');
    scanSlot.id = 'acCapCutScanSlot';
    scanSlot.className = 'ac-slot ac-capcut-scan-slot';
    scanSlot.hidden = true;
    scanSlot.setAttribute('role', 'status');
    scanSlot.setAttribute('aria-live', 'polite');
    scanSlot.innerHTML = `
      <div class="ac-capcut-scan-arena">
        <aura-dropzone id="acCapCutScanDropzone" data-scan-only="1" disabled aria-hidden="true"></aura-dropzone>
      </div>
      <div class="ac-capcut-scan-hud" id="acCapCutScanHud">
        <div class="ac-capcut-scan-steps">
          <span class="ac-capcut-step-pill is-active" data-scan-step="1">01 · Pentagon Glyphs</span>
          <span class="ac-capcut-step-arrow" aria-hidden="true">→</span>
          <span class="ac-capcut-step-pill" data-scan-step="2">02 · Alchemy Forge</span>
        </div>
        <span class="ac-capcut-scan-status" id="acCapCutScanStatus">⚡ Đang rà soát dự án CapCut PC…</span>
      </div>
    `;
    draftHead.insertAdjacentElement('afterend', scanSlot);

    const dz = document.getElementById('acCapCutScanDropzone');
    const statusEl = document.getElementById('acCapCutScanStatus');
    const step1Pill = scanSlot.querySelector('[data-scan-step="1"]');
    const step2Pill = scanSlot.querySelector('[data-scan-step="2"]');

    const configureScanOnlyShadow = () => {
      const sr = dz?.shadowRoot;
      if (!sr) return;
      sr.querySelector('input[type="file"]')?.remove();
      if (!sr.querySelector('style[data-ac-capcut-scan="1"]')) {
        const st = document.createElement('style');
        st.dataset.acCapcutScan = '1';
        st.textContent = CAPCUT_SCAN_DROPZONE_SHADOW_CSS;
        sr.appendChild(st);
      }
      const lbl = sr.querySelector('.dz-lbl');
      if (lbl && !lbl.querySelector('#acScanCoreTitle')) {
        lbl.innerHTML = `
          <span class="ac-scan-core-kicker" id="acScanCoreKicker">01 · PENTAGON GLYPHS</span>
          <strong class="ac-scan-core-title" id="acScanCoreTitle">⚡ RÀ SOÁT CAPCUT PC</strong>
          <small class="ac-scan-core-sub" id="acScanCoreSub">Đang kích hoạt ấn ngũ giác…</small>
        `;
      }
    };
    configureScanOnlyShadow();
    requestAnimationFrame(configureScanOnlyShadow);

    const MIN_GLYPHS_MS = 840;
    const FORGE_HOLD_MS = 2050;
    const CLOSE_FADE_MS = 220;
    let phase1At = 0;
    let lockTimer = 0;
    let hideTimer = 0;
    let closeTimer = 0;

    const clearScanTimers = () => {
      clearTimeout(lockTimer);
      clearTimeout(hideTimer);
      clearTimeout(closeTimer);
      lockTimer = 0;
      hideTimer = 0;
      closeTimer = 0;
    };

    const updateCoreCopy = (stepNum, kickerTxt, subTxt, barTxt) => {
      const sr = dz?.shadowRoot;
      const kEl = sr?.getElementById?.('acScanCoreKicker') || sr?.querySelector('.ac-scan-core-kicker');
      const sEl = sr?.getElementById?.('acScanCoreSub') || sr?.querySelector('.ac-scan-core-sub');
      if (kEl) kEl.textContent = kickerTxt;
      if (sEl) sEl.textContent = subTxt;
      if (statusEl) statusEl.textContent = barTxt;
      step1Pill?.classList.toggle('is-active', stepNum === 1);
      step2Pill?.classList.toggle('is-active', stepNum === 2);
      scanSlot.dataset.scanPhase = stepNum === 2 ? 'alchemy-forge' : 'pentagon-glyphs';
    };

    const wakeDropzoneCanvases = () => {
      if (!dz) return;
      void scanSlot.offsetHeight;
      (dz._fxs || []).forEach((fx) => {
        fx.visible = true;
        fx.size?.();
      });
      (dz._layouts || []).forEach((fn) => {
        try {
          fn();
        } catch {}
      });
    };

    const startPentagonGlyphs = () => {
      if (document.body.getAttribute('data-theme') !== 'aura-clash' || !dz) return;
      clearScanTimers();
      const seq = ++capCutScanFxState.seq;
      capCutScanFxState.runCount += 1;
      capCutScanFxState.phase = 'pentagon-glyphs';
      configureScanOnlyShadow();
      scanSlot.classList.remove('is-closing');
      if (scanSlot.hidden) scanSlot.hidden = false;
      wakeDropzoneCanvases();
      dz.reset?.();
      configureScanOnlyShadow();
      updateCoreCopy(
        1,
        '01 · PENTAGON GLYPHS',
        'Đang quét danh sách dự án & Track…',
        '⚡ 01 Pentagon Glyphs · Đang rà soát dự án CapCut PC…'
      );
      dz.hover?.('CapCut PC');
      phase1At = performance.now();
      if (AuraClash.glass) AuraClash.glass.rectsDirty = true;
      return seq;
    };

    const enterAlchemyForge = (count = 0, explicitSeq = null) => {
      if (document.body.getAttribute('data-theme') !== 'aura-clash' || !dz) return;
      const activeSeq = explicitSeq ?? capCutScanFxState.seq;
      if (capCutScanFxState.phase === 'idle') {
        startPentagonGlyphs();
      }
      const elapsed = performance.now() - phase1At;
      const waitMs = Math.max(0, MIN_GLYPHS_MS - elapsed);
      clearTimeout(lockTimer);
      lockTimer = setTimeout(() => {
        if (activeSeq !== capCutScanFxState.seq) return;
        capCutScanFxState.phase = 'alchemy-forge';
        capCutScanFxState.lastCount = Number(count) || 0;
        wakeDropzoneCanvases();
        updateCoreCopy(
          2,
          '02 · ALCHEMY FORGE',
          `Đã kết tinh ${capCutScanFxState.lastCount} Draft!`,
          `✨ 02 Alchemy Forge · Đã rà soát ${capCutScanFxState.lastCount} Draft CapCut PC!`
        );
        // autoVerifyDelay = 0 ensures it stays strictly in 01 Pentagon Glyphs -> 02 Alchemy Forge (never showing 03 Verified file pill!)
        dz.lock?.('CapCut PC', `${capCutScanFxState.lastCount} Draft`, 0);

        hideTimer = setTimeout(() => {
          if (activeSeq !== capCutScanFxState.seq) return;
          scanSlot.classList.add('is-closing');
          closeTimer = setTimeout(() => {
            if (activeSeq !== capCutScanFxState.seq) return;
            scanSlot.hidden = true;
            scanSlot.classList.remove('is-closing');
            delete scanSlot.dataset.scanPhase;
            dz.reset?.();
            capCutScanFxState.phase = 'idle';
            if (AuraClash.glass) AuraClash.glass.rectsDirty = true;
          }, CLOSE_FADE_MS);
        }, FORGE_HOLD_MS);
      }, waitMs);
    };

    const abortScanFx = () => {
      clearScanTimers();
      capCutScanFxState.seq += 1;
      capCutScanFxState.phase = 'idle';
      if (!scanSlot.hidden) scanSlot.hidden = true;
      scanSlot.classList.remove('is-closing');
      delete scanSlot.dataset.scanPhase;
      dz?.reset?.();
      if (AuraClash.glass) AuraClash.glass.rectsDirty = true;
    };

    capCutScanDriver = {
      start: startPentagonGlyphs,
      complete: enterAlchemyForge,
      abort: abortScanFx,
    };

    window.addEventListener('sunny:elstt-draft-scan', (ev) => {
      if (document.body.getAttribute('data-theme') !== 'aura-clash') return;
      const ph = ev.detail?.phase;
      if (ph === 'start') {
        startPentagonGlyphs();
      } else if (ph === 'success') {
        enterAlchemyForge(ev.detail?.count ?? 0, capCutScanFxState.seq);
      } else if (ph === 'error') {
        abortScanFx();
      }
    });

    window.addEventListener('sunny:ui-theme-changed', () => {
      if (document.body.getAttribute('data-theme') !== 'aura-clash' && capCutScanFxState.phase !== 'idle') {
        abortScanFx();
      }
    });
  }

  // 1) Mount native <aura-radio> (beam-sweep selector, 2 equal columns on 1 horizontal row) for Audio Mode in Card 1
  const audioModeBar = host.querySelector('.elstt-audio-mode-bar');
  if (audioModeBar && !document.getElementById('acSrtAudioModeSlot')) {
    const modeToLabel = {
      audio_tracks: '🎵 Chọn track Audio',
      video_tracks: '🎬 Chọn track Video',
    };
    const labelToMode = {
      '🎵 Chọn track Audio': 'audio_tracks',
      '🎬 Chọn track Video': 'video_tracks',
    };
    const slot = document.createElement('div');
    slot.id = 'acSrtAudioModeSlot';
    slot.className = 'ac-slot ac-srt-audio-radio-slot';
    slot.innerHTML = `<aura-radio id="acSrtAudioModeRadio" compact options="🎵 Chọn track Audio|🎬 Chọn track Video" value="🎵 Chọn track Audio"></aura-radio>`;
    audioModeBar.insertAdjacentElement('afterend', slot);

    const radio = document.getElementById('acSrtAudioModeRadio');
    if (radio) {
      injectShadowResponsiveStyle(radio);
      let syncingRadio = false;
      radio.addEventListener('change', (ev) => {
        if (syncingRadio) return;
        const val = String(ev.detail || radio.value || '').trim();
        const mode = labelToMode[val] || 'audio_tracks';
        window.SunnyElevenLabsStt?.setAudioMode?.(mode);
      });
      const syncRadioFromBar = () => {
        const activePill = audioModeBar.querySelector('.elstt-mode-pill.is-active');
        const mode = activePill?.id?.replace(/^elsttAudioMode_/, '') || 'audio_tracks';
        const want = modeToLabel[mode] || '🎵 Chọn track Audio';
        if (radio.value !== want && typeof radio.pick === 'function') {
          syncingRadio = true;
          try {
            radio.pick(want);
          } finally {
            syncingRadio = false;
          }
        }
      };
      new MutationObserver(syncRadioFromBar).observe(audioModeBar, {
        subtree: true,
        attributes: true,
        attributeFilter: ['class'],
      });
      syncRadioFromBar();
    }
  }

  // 1b) Mount 3 native <aura-toggle compact> Flash-Step Sonic-Boom switches inside unified "🎛️ Thông số chung"
  const commonTogglesRow = document.getElementById('elsttCommonTogglesRow');
  if (commonTogglesRow && !document.getElementById('acSrtCommonTogglesShell')) {
    const srtTogglePairs = [
      { id: 'acElsttTogStripPunct', chkId: 'elsttPpStripPunct', label: '✂️ Dọn dấu câu' },
      { id: 'acElsttTogSmartSplit', chkId: 'elsttPpSmartViSplit', label: '🧠 Chia câu thông minh' },
      { id: 'acElsttTogBalancedWrap', chkId: 'elsttPpBalancedWrap', label: '⚖️ 2 dòng cân đối' },
    ];
    const shell = document.createElement('div');
    shell.id = 'acSrtCommonTogglesShell';
    shell.className = 'ac-srt-toggles-shell';
    commonTogglesRow.insertAdjacentElement('beforebegin', shell);

    const tSlot = document.createElement('div');
    tSlot.id = 'acSrtCommonTogglesSlot';
    tSlot.className = 'ac-slot ac-srt-common-toggles-slot';
    tSlot.innerHTML = srtTogglePairs
      .map((p) => {
        const chk = document.getElementById(p.chkId);
        return `<aura-toggle id="${p.id}" compact label="${p.label}" ${chk?.checked !== false ? 'checked' : ''}></aura-toggle>`;
      })
      .join('');
    shell.append(tSlot, commonTogglesRow);

    const syncAllSrtTogglesQuiet = () => {
      srtTogglePairs.forEach(({ id, chkId }) => {
        const tog = document.getElementById(id);
        const chk = document.getElementById(chkId);
        if (!tog || !chk) return;
        const disabled = !!chk.disabled;
        tog.classList.toggle('is-dimmed', disabled);
        tog.setAttribute('aria-disabled', disabled ? 'true' : 'false');
        if (!!tog.checked !== !!chk.checked && typeof tog.set === 'function') {
          tog.set(!!chk.checked, { quiet: true });
        }
      });
    };

    srtTogglePairs.forEach(({ id, chkId }) => {
      const tog = document.getElementById(id);
      const chk = document.getElementById(chkId);
      const chip = chk?.closest('.elstt-chip');
      if (!tog || !chk) return;
      injectShadowResponsiveStyle(tog);
      let lock = false;
      chk.addEventListener('change', () => {
        if (lock) return;
        if (!!tog.checked !== !!chk.checked) {
          lock = true;
          try {
            tog.checked = !!chk.checked;
          } finally {
            lock = false;
          }
        }
      });
      tog.addEventListener('change', () => {
        if (lock) return;
        const want = !!tog.checked;
        if (chk.checked !== want) {
          lock = true;
          try {
            chk.checked = want;
            chk.dispatchEvent(new Event('change', { bubbles: true }));
          } finally {
            lock = false;
          }
        }
      });
      if (chip) {
        chip.addEventListener('pointerenter', () => {
          if (!chk.disabled) {
            tog.shadowRoot?.querySelector('.tp-row')?.dispatchEvent(new PointerEvent('pointerenter'));
          }
        });
        chip.addEventListener('pointerleave', () => {
          tog.shadowRoot?.querySelector('.tp-row')?.dispatchEvent(new PointerEvent('pointerleave'));
        });
      }
    });

    window.addEventListener('sunny:elstt-form-sync', syncAllSrtTogglesQuiet);
    syncAllSrtTogglesQuiet();
  }

  // 1b-ai) Mount <aura-toggle compact> for ✨ AI Tô màu câu từ inside dedicated Card 5 (#elsttAiAgentCard)
  const aiHiToggleRow = document.getElementById('elsttAiHighlightToggleRow');
  if (aiHiToggleRow && !document.getElementById('acSrtAiHighlightShell')) {
    const chk = document.getElementById('elsttAiHighlightEnabled');
    const aShell = document.createElement('div');
    aShell.id = 'acSrtAiHighlightShell';
    aShell.className = 'ac-srt-toggles-shell';
    aiHiToggleRow.insertAdjacentElement('beforebegin', aShell);

    const aSlot = document.createElement('div');
    aSlot.id = 'acSrtAiHighlightSlot';
    aSlot.className = 'ac-slot ac-srt-common-toggles-slot';
    aSlot.innerHTML = `<aura-toggle id="acElsttTogAiHighlight" compact label="✨ AI Tô màu câu từ" ${chk?.checked ? 'checked' : ''}></aura-toggle>`;
    aShell.append(aSlot, aiHiToggleRow);

    const tog = document.getElementById('acElsttTogAiHighlight');
    if (tog && chk) {
      injectShadowResponsiveStyle(tog);
      let lock = false;
      const syncQuiet = () => {
        if (!!tog.checked !== !!chk.checked && typeof tog.set === 'function') {
          tog.set(!!chk.checked, { quiet: true });
        }
      };
      chk.addEventListener('change', () => {
        if (lock) return;
        if (!!tog.checked !== !!chk.checked) {
          lock = true;
          try {
            tog.checked = !!chk.checked;
          } finally {
            lock = false;
          }
        }
      });
      tog.addEventListener('change', () => {
        if (lock) return;
        const want = !!tog.checked;
        if (chk.checked !== want) {
          lock = true;
          try {
            chk.checked = want;
            chk.dispatchEvent(new Event('change', { bubbles: true }));
          } finally {
            lock = false;
          }
        }
      });
      window.addEventListener('sunny:elstt-form-sync', syncQuiet);
      syncQuiet();
    }
  }

  // 1c) Mount 2 native <aura-toggle compact> switches inside "🎨 Kiểu phụ đề CapCut" (Lưới an toàn + Đổ bóng phụ đề)
  const styleTogglesRow = document.getElementById('elsttStyleTogglesRow');
  if (styleTogglesRow && !document.getElementById('acSrtStyleTogglesShell')) {
    const styleTogglePairs = [
      { id: 'acElsttTogSafeZone', chkId: 'elsttTikTokSafeZone', label: 'Lưới an toàn' },
      { id: 'acElsttTogShadow', chkId: 'elsttShadowEnabled', label: 'Đổ bóng phụ đề' },
    ];
    const sShell = document.createElement('div');
    sShell.id = 'acSrtStyleTogglesShell';
    sShell.className = 'ac-srt-toggles-shell';
    styleTogglesRow.insertAdjacentElement('beforebegin', sShell);

    const sSlot = document.createElement('div');
    sSlot.id = 'acSrtStyleTogglesSlot';
    sSlot.className = 'ac-slot ac-srt-style-toggles-slot';
    sSlot.innerHTML = styleTogglePairs
      .map((p) => {
        const chk = document.getElementById(p.chkId);
        return `<aura-toggle id="${p.id}" compact label="${p.label}" ${chk?.checked !== false ? 'checked' : ''}></aura-toggle>`;
      })
      .join('');
    sShell.append(sSlot, styleTogglesRow);

    const syncStyleTogglesQuiet = () => {
      styleTogglePairs.forEach(({ id, chkId }) => {
        const tog = document.getElementById(id);
        const chk = document.getElementById(chkId);
        if (!tog || !chk) return;
        const disabled = !!chk.disabled;
        tog.classList.toggle('is-dimmed', disabled);
        tog.setAttribute('aria-disabled', disabled ? 'true' : 'false');
        if (!!tog.checked !== !!chk.checked && typeof tog.set === 'function') {
          tog.set(!!chk.checked, { quiet: true });
        }
      });
    };

    styleTogglePairs.forEach(({ id, chkId }) => {
      const tog = document.getElementById(id);
      const chk = document.getElementById(chkId);
      const chip = chk?.closest('.elstt-chip');
      if (!tog || !chk) return;
      injectShadowResponsiveStyle(tog);
      let lock = false;
      chk.addEventListener('change', () => {
        if (lock) return;
        if (!!tog.checked !== !!chk.checked) {
          lock = true;
          try {
            tog.checked = !!chk.checked;
          } finally {
            lock = false;
          }
        }
      });
      tog.addEventListener('change', () => {
        if (lock) return;
        const want = !!tog.checked;
        if (chk.checked !== want) {
          lock = true;
          try {
            chk.checked = want;
            chk.dispatchEvent(new Event('change', { bubbles: true }));
          } finally {
            lock = false;
          }
        }
      });
      if (chip) {
        chip.addEventListener('pointerenter', () => {
          if (!chk.disabled) {
            tog.shadowRoot?.querySelector('.tp-row')?.dispatchEvent(new PointerEvent('pointerenter'));
          }
        });
        chip.addEventListener('pointerleave', () => {
          tog.shadowRoot?.querySelector('.tp-row')?.dispatchEvent(new PointerEvent('pointerleave'));
        });
      }
    });

    window.addEventListener('sunny:elstt-form-sync', syncStyleTogglesQuiet);
    syncStyleTogglesQuiet();
  }

  // 2) Mount native <aura-meter mode="progress"> for live ElevenLabs STT batch/single jobs in Card 3
  const progBox = document.getElementById('elsttProgressBox');
  const progTrack = progBox?.querySelector('.track-3d');
  if (progBox && progTrack && !document.getElementById('acSrtProgressSlot')) {
    const pSlot = document.createElement('div');
    pSlot.id = 'acSrtProgressSlot';
    pSlot.className = 'ac-slot ac-progress-meter-slot';
    pSlot.innerHTML = `<aura-meter id="acSrtProgressMeter" compact mode="progress" stages="1. Xuất Audio|2. ElevenLabs|3. Chèn Chú thích" value="0" label="Tiến độ tạo phụ đề SRT"></aura-meter>`;
    progTrack.insertAdjacentElement('afterend', pSlot);
  }
  const syncSrtMeter = (pct, msg) => {
    const meterEl = document.getElementById('acSrtProgressMeter');
    if (!meterEl) return;
    const clamped = Math.max(0, Math.min(100, Math.round(Number(pct) || 0)));
    const text = clamped >= 100
      ? `✓ ${msg || 'Hoàn tất chèn SRT'} · 100%`
      : `⚡ ${msg || 'Đang xử lý ElevenLabs'} · ${clamped}%`;
    syncAuraMeterControl(meterEl, clamped, text);
  };
  window.addEventListener('sunny:elstt-progress', (ev) => {
    const d = ev.detail || {};
    if (!d.active) {
      syncSrtMeter(0, '');
      return;
    }
    syncSrtMeter(d.pct, d.msg);
  });

  // 3) [12 · Copy Button -> 01 Stance / 02 Flash-Cleave, ZERO copy] on 1 dòng / 2 dòng (#elsttMaxLinesStage)
  //    + [09 · Hold to Confirm -> Instant 1-Click Singularity Seal, ZERO hold] on #elsttRunBtn (#elsttRunSealStage)
  const safeLinesRowEl = document.getElementById('elsttSafeLinesRow');
  const mergedConfigCardEl = document.getElementById('elsttMergedConfigCard');
  const maxLinesStageEl = document.getElementById('elsttMaxLinesStage');
  const maxLinesBarEl = document.getElementById('elsttMaxLinesBar');
  const runCard = document.getElementById('elsttRunCard');
  const runSealStageEl = document.getElementById('elsttRunSealStage');
  const runBtnEl = document.getElementById('elsttRunBtn');

  const mkDeterministicRng = (seed) => {
    let s = (seed | 0) ^ 0x9e3779b9;
    return () => {
      s = (s + 0x6d2b79f5) | 0;
      let t = Math.imul(s ^ (s >>> 15), 1 | s);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  };

  const elevateHotCard = (els, ms = 1650) => {
    for (const el of els) {
      if (!el) continue;
      el.classList.add('ac-hot-elevated');
      clearTimeout(el._acHotTimer);
      el._acHotTimer = setTimeout(() => el.classList.remove('ac-hot-elevated'), ms);
    }
  };

  const shakeTarget = (target, px = 10, dur = 280) => {
    target?.animate?.(
      [
        { transform: `translate(${px}px, ${-px * 0.65}px)` },
        { transform: `translate(${-px * 0.85}px, ${px * 0.55}px)` },
        { transform: `translate(${px * 0.6}px, ${px * 0.35}px)` },
        { transform: `translate(${-px * 0.35}px, ${-px * 0.25}px)` },
        { transform: 'translate(0, 0)' },
      ],
      { duration: dur, easing: 'linear' }
    );
  };

  const attachVfxShadowOverlay = (stageHost, extraCss = '') => {
    if (!stageHost) return null;
    if (stageHost._acVfxOverlay) return stageHost._acVfxOverlay;
    const sr = stageHost.shadowRoot || stageHost.attachShadow({ mode: 'open' });
    sr.innerHTML = `<style>
      :host { position: relative; overflow: visible !important; contain: layout; }
      .ac-vfx-overlay { position: absolute; inset: 0; pointer-events: none; overflow: visible; z-index: 12; }
      ${extraCss}
    </style><slot></slot><div class="ac-vfx-overlay"></div>`;
    stageHost._acVfxOverlay = sr.querySelector('.ac-vfx-overlay');
    return stageHost._acVfxOverlay;
  };

  // --- 3a) 12 · Thunderclap Bar on 1 dòng (01 Stance) & 2 dòng (02 Flash-Cleave) ---
  let mlFocalEl = null;
  let mlGl = null;
  let mlFx = null;
  let mlRo = null;
  let mlRemovePersist = null;
  let mlMode = 'rest';
  let mlStanceAlpha = 0;
  let mlStanceHoldUntil = 0;
  let mlCleaveStart = -1;
  const mlCleaveDur = 1420;
  let mlStanceTimer = null;
  let mlCleaveTimer = null;

  const subdivideCurvedBolt = (x0, y0, x1, y1, bow, jag, depth, rng) => {
    const mx = (x0 + x1) * 0.5;
    const my = (y0 + y1) * 0.5;
    const dx = x1 - x0;
    const dy = y1 - y0;
    const len = Math.hypot(dx, dy) || 1;
    const nx = -dy / len;
    const ny = dx / len;
    let pts = [[x0, y0], [mx + nx * bow, my + ny * bow], [x1, y1]];
    for (let d = 0; d < depth; d++) {
      const next = [pts[0]];
      const amp = jag * Math.pow(0.56, d);
      for (let i = 0; i < pts.length - 1; i++) {
        const a = pts[i];
        const b = pts[i + 1];
        const tSplit = 0.32 + rng() * 0.36;
        const sx = a[0] + (b[0] - a[0]) * tSplit;
        const sy = a[1] + (b[1] - a[1]) * tSplit;
        const sdx = b[0] - a[0];
        const sdy = b[1] - a[1];
        const sl = Math.hypot(sdx, sdy) || 1;
        const off = (rng() - 0.5) * 2 * sl * amp;
        next.push([sx + (-sdy / sl) * off, sy + (sdx / sl) * off]);
        next.push(b);
      }
      pts = next;
    }
    return pts;
  };

  const pushBoltPolyline = (segs, pts, w0, w1, inten, layer) => {
    const n = pts.length - 1;
    for (let i = 0; i < n; i++) {
      if (segs.length >= 96) return;
      const u0 = i / n;
      const u1 = (i + 1) / n;
      segs.push({
        ax: pts[i][0],
        ay: pts[i][1],
        bx: pts[i + 1][0],
        by: pts[i + 1][1],
        wA: w0 + (w1 - w0) * u0,
        wB: w0 + (w1 - w0) * u1,
        inten,
        layer,
      });
    }
  };

  const buildStanceBolts = (T) => {
    const segs = [];
    const flares = [];
    const beat = Math.floor(T / 86);
    const rng = mkDeterministicRng(4109 + beat * 97);

    const topX = -20 + (rng() - 0.5) * 32;
    const midX = 96 + (rng() - 0.5) * 22;
    const midY = -2 + (rng() - 0.5) * 16;
    const ringX = -18 + (rng() - 0.5) * 16;
    const ringY = 86;

    const upper = subdivideCurvedBolt(topX, -128, midX, midY, -42 + (rng() - 0.5) * 22, 0.36, 3, rng);
    const lower = subdivideCurvedBolt(midX, midY, ringX, ringY, 30 + (rng() - 0.5) * 18, 0.34, 3, rng);
    pushBoltPolyline(segs, upper.slice(0, 3), 0.4, 7.0, 1.25, 0);
    pushBoltPolyline(segs, upper.slice(2), 7.0, 5.2, 1.25, 0);
    pushBoltPolyline(segs, lower, 5.6, 1.8, 1.25, 0);

    const sideStart = upper[Math.floor(upper.length * 0.45)];
    const sideBolt = subdivideCurvedBolt(sideStart[0], sideStart[1], 132 + (rng() - 0.5) * 20, -64 + (rng() - 0.5) * 22, -18, 0.38, 2, rng);
    pushBoltPolyline(segs, sideBolt, 4.2, 0.2, 1.1, 0);

    const lowFork = lower[Math.floor(lower.length * 0.52)];
    const floorArc = subdivideCurvedBolt(lowFork[0], lowFork[1], -84 + (rng() - 0.5) * 28, 80 + (rng() - 0.5) * 14, -20, 0.35, 2, rng);
    pushBoltPolyline(segs, floorArc, 4.6, 0.3, 1.05, 0);

    const g1A = upper[Math.floor(upper.length * 0.28)];
    pushBoltPolyline(segs, subdivideCurvedBolt(g1A[0], g1A[1], g1A[0] - 64, g1A[1] - 22, -16, 0.42, 2, rng), 2.8, 0.15, 1.25, 1);
    pushBoltPolyline(segs, subdivideCurvedBolt(54, -40, 144, 20, 26, 0.4, 2, rng), 3.0, 0.2, 1.2, 1);
    pushBoltPolyline(segs, subdivideCurvedBolt(38, 22, ringX, 86, -16, 0.38, 2, rng), 3.1, 0.2, 1.25, 1);
    pushBoltPolyline(segs, subdivideCurvedBolt(-44, 48, 44, 78, 16, 0.4, 2, rng), 2.4, 0.15, 1.15, 1);

    flares.push({ x: ringX, y: ringY, r: 14, inten: 1.25 });
    flares.push({ x: midX, y: midY, r: 10, inten: 1.05 });
    return { segs, flares };
  };

  const drawThunderCleave = (c, cx, cy, T, u) => {
    if (u < 0 || u >= 1) return;
    const env = u < 0.06 ? (u / 0.06) : (1 - Math.pow(Math.max(0, (u - 0.52) / 0.48), 1.55));
    if (env <= 0.01) return;
    const sweepEase = 1 - Math.pow(1 - Math.min(1, u * 3.8), 3);
    const zSc = 0.72 + 0.34 * sweepEase;
    const jit = Math.sin(T * 0.09) * 1.4;
    const curEl = AuraClash.getElement?.() || AuraClash.ELEMENTS?.thunder;
    const palEl = (curEl?.id === 'arcane' && AuraClash.ELEMENTS?.thunder) ? AuraClash.ELEMENTS.thunder : curEl;
    const zc = palEl?.zCleave || {
      glow: '#ffaa18',
      g0: '#ff8c12',
      g1: '#ffd838',
      g2: '#ff5c10',
      whipD: '#fff6ba',
    };

    const zOuter = [
      [-68, -44], [84, -82], [56, -42], [-26, 42],
      [66, 42], [-84, 82], [-56, 42], [26, -42],
    ];
    const zInner = [
      [-50, -46], [66, -70], [44, -44], [-40, 46],
      [48, 46], [-66, 70], [-44, 44], [40, -46],
    ];
    const tracePoly = (pts, ox = 0, oy = 0) => {
      c.beginPath();
      c.moveTo(pts[0][0] + ox, pts[0][1] + oy);
      for (let i = 1; i < pts.length; i++) c.lineTo(pts[i][0] + ox, pts[i][1] + oy);
      c.closePath();
    };

    c.save();
    c.translate(cx, cy);
    c.scale(zSc, zSc);
    c.globalAlpha = env;
    c.shadowColor = zc.glow;
    c.shadowBlur = 24;
    const zGrad = c.createLinearGradient(-70, -70, 70, 70);
    zGrad.addColorStop(0, zc.g0);
    zGrad.addColorStop(0.5, zc.g1);
    zGrad.addColorStop(1, zc.g2);
    tracePoly(zOuter, jit * 0.4, -jit * 0.3);
    c.fillStyle = zGrad;
    c.fill();
    c.shadowBlur = 0;

    tracePoly(zInner, jit * 0.2, 0);
    c.fillStyle = '#fffef2';
    c.fill();

    const beat = Math.floor(T / 68);
    const rng = mkDeterministicRng(9201 + beat * 47);
    c.strokeStyle = zc.whipD || '#7ef6ff';
    c.lineWidth = 2.0;
    c.lineCap = 'round';
    for (const [x0, y0, x1, y1] of [
      [88, -82, 118, -104],
      [-88, 84, -122, 102],
      [42, -30, 88, -22],
      [-40, 28, -86, 22],
    ]) {
      c.beginPath();
      c.moveTo(x0, y0);
      c.lineTo((x0 + x1) * 0.5 + (rng() - 0.5) * 18, (y0 + y1) * 0.5 + (rng() - 0.5) * 18);
      c.lineTo(x1, y1);
      c.stroke();
    }
    c.restore();
  };

  const alignFocalToPill = (pillId) => {
    if (!mlFocalEl || !maxLinesStageEl) return;
    const pill = document.getElementById(pillId);
    const sr = maxLinesStageEl.getBoundingClientRect();
    const pr = pill?.getBoundingClientRect();
    const fw = Math.min(360, Math.max(220, pr?.width || sr.width * 0.5 || 320));
    const fh = Math.max(44, sr.height || 46);
    const cx = (pr && sr.width > 0) ? (pr.left - sr.left + pr.width * 0.5) : (sr.width * 0.5 || 180);
    mlFocalEl.style.width = `${Math.round(fw)}px`;
    mlFocalEl.style.height = `${Math.round(fh)}px`;
    mlFocalEl.style.left = `${Math.round(cx - fw * 0.5)}px`;
    mlFocalEl.style.top = `${Math.round(((sr.height || fh) - fh) * 0.5)}px`;
    mlGl?.resize?.();
    if (mlFx) {
      mlFx.visible = true;
      mlFx.size();
    }
  };

  const ensureMaxLinesLayers = () => {
    if (!maxLinesStageEl) return false;
    if (!isAuraActive()) {
      if (mlGl?.cv) mlGl.cv.style.display = 'none';
      if (mlFx?.cv) mlFx.cv.style.display = 'none';
      return false;
    }
    if (!mlFx && typeof AuraClash.VfxCanvas === 'function') {
      const overlay = attachVfxShadowOverlay(
        maxLinesStageEl,
        '.ac-ml-focal { position: absolute; left: 0; top: 0; width: 340px; height: 46px; pointer-events: none; overflow: visible; }'
      );
      if (!overlay) return false;
      mlFocalEl = document.createElement('div');
      mlFocalEl.className = 'ac-ml-focal';
      overlay.appendChild(mlFocalEl);

      if (typeof AuraClash.ThunderCopyGL === 'function') {
        try {
          mlGl = new AuraClash.ThunderCopyGL(mlFocalEl, { z: 9, bleedX: 160, bleedY: 155 });
        } catch {
          mlGl = null;
        }
      }
      mlFx = new AuraClash.VfxCanvas(mlFocalEl, { z: 11, bleed: 170 });
      mlFx.dark = true;
      mlFx.visible = true;
      mlFx.size();
      if (typeof ResizeObserver === 'function') {
        mlRo = new ResizeObserver(() => {
          if (maxLinesStageEl.isConnected && !maxLinesStageEl.closest('[hidden]')) {
            mlGl?.resize?.();
            if (mlFx) {
              mlFx.visible = true;
              mlFx.size();
            }
          }
        });
        mlRo.observe(maxLinesStageEl);
      }
    }
    if (mlGl?.cv) mlGl.cv.style.display = '';
    if (mlFx) {
      mlFx.visible = true;
      if (mlFx.cv) mlFx.cv.style.display = '';
    }
    return true;
  };

  const wakeMaxLinesLoop = () => {
    if (!mlFx || mlRemovePersist) return;
    mlFx.visible = true;
    mlRemovePersist = mlFx.addPersistent((c, T) => {
      if (!isAuraActive() || !mlFocalEl) return;
      const w = mlFocalEl.clientWidth || 340;
      const h = mlFocalEl.clientHeight || 46;
      const nowTs = Math.max(T, performance.now());
      const wantStance = (mlMode === 'stance' && nowTs < mlStanceHoldUntil) ? 1 : 0;
      mlStanceAlpha += (wantStance - mlStanceAlpha) * 0.22;
      if (wantStance === 0 && mlStanceAlpha < 0.005) mlStanceAlpha = 0;

      let cleaveU = -1;
      if (mlCleaveStart >= 0) {
        const rawU = (nowTs - mlCleaveStart) / mlCleaveDur;
        cleaveU = Math.max(0.05, rawU);
        if (cleaveU >= 1) {
          mlCleaveStart = -1;
          cleaveU = -1;
          if (mlMode === 'cleave') mlMode = 'rest';
        }
      }

      const active = mlStanceAlpha > 0.005 || (cleaveU >= 0 && cleaveU < 1);
      if (mlGl?.ok) {
        let segs = [];
        let flares = [];
        if (mlStanceAlpha > 0.02) {
          ({ segs, flares } = buildStanceBolts(T));
        }
        const rawEl = AuraClash.getElement?.() || AuraClash.ELEMENTS?.thunder;
        const glEl = (rawEl?.id === 'arcane' && AuraClash.ELEMENTS?.thunder) ? AuraClash.ELEMENTS.thunder : rawEl;
        mlGl.render({
          timeSec: T * 0.001,
          dark: true,
          stanceA: active ? mlStanceAlpha : 0,
          cleaveU: active ? cleaveU : -1,
          copiedA: 0,
          segments: segs,
          flares,
          el: glEl,
        });
      }
      if (cleaveU >= 0 && cleaveU < 1) {
        drawThunderCleave(c, w * 0.5, h * 0.5, T, cleaveU);
      }
      if (!active && mlMode === 'rest') {
        const stop = mlRemovePersist;
        mlRemovePersist = null;
        stop?.();
      }
    });
  };

  const enterLinesStance = () => {
    if (!ensureMaxLinesLayers() || !mlFocalEl) return;
    alignFocalToPill('elsttMaxLines_1');
    clearTimeout(mlStanceTimer);
    clearTimeout(mlCleaveTimer);
    mlMode = 'stance';
    mlCleaveStart = -1;
    mlStanceAlpha = 0.94;
    mlStanceHoldUntil = performance.now() + 1480;
    wakeMaxLinesLoop();
    maxLinesBarEl?.classList.remove('cleaving');
    maxLinesBarEl?.classList.add('stance');
    elevateHotCard([safeLinesRowEl, mergedConfigCardEl], 1650);
    AuraClash.sound?.crackle?.(1.25);
    const cx = (mlFocalEl.clientWidth || 340) * 0.5;
    const cy = (mlFocalEl.clientHeight || 46) * 0.5;
    AuraClash.spawnSfx?.(mlFocalEl, 'ピキィン!', {
      x: cx + 74,
      y: cy - 64,
      palette: 'thunder',
      size: 25,
      tilt: -9,
      dur: 1150,
      zIndex: 24,
    });
    mlStanceTimer = setTimeout(() => {
      maxLinesBarEl?.classList.remove('stance');
      if (mlMode === 'stance') mlMode = 'rest';
    }, 1480);
  };

  const triggerLinesCleave = () => {
    if (!ensureMaxLinesLayers() || !mlFocalEl) return;
    alignFocalToPill('elsttMaxLines_2');
    clearTimeout(mlStanceTimer);
    clearTimeout(mlCleaveTimer);
    mlMode = 'cleave';
    mlStanceAlpha = 0;
    mlStanceHoldUntil = 0;
    mlCleaveStart = performance.now();
    wakeMaxLinesLoop();
    maxLinesBarEl?.classList.remove('stance');
    maxLinesBarEl?.classList.add('cleaving');
    elevateHotCard([safeLinesRowEl, mergedConfigCardEl], 1650);
    shakeTarget(maxLinesStageEl, 11, 290);
    AuraClash.sound?.flashStep?.(true);
    AuraClash.sound?.crackle?.(1.9);
    const rawEl = AuraClash.getElement?.() || AuraClash.ELEMENTS?.thunder;
    const palEl = (rawEl?.id === 'arcane' && AuraClash.ELEMENTS?.thunder) ? AuraClash.ELEMENTS.thunder : rawEl;
    const cx = (mlFocalEl.clientWidth || 340) * 0.5;
    const cy = (mlFocalEl.clientHeight || 46) * 0.5;
    mlFx?.impactFrame?.(cx, cy, {
      rMax: 126,
      spikes: 28,
      dur: 460,
      colors: [palEl.hex.pri, palEl.hex.sec, palEl.hex.light, '#ffffff'],
    });
    AuraClash.spawnSfx?.(mlFocalEl, '霹靂一閃!!', {
      x: cx + 8,
      y: cy - 72,
      palette: 'solar',
      size: 28,
      tilt: -7,
      dur: 1200,
      zIndex: 24,
    });
    AuraClash.spawnSfx?.(mlFocalEl, 'ズバッ!', {
      x: cx + 84,
      y: cy + 56,
      palette: 'solar',
      size: 24,
      tilt: -11,
      dur: 1120,
      zIndex: 24,
    });
    mlCleaveTimer = setTimeout(() => {
      maxLinesBarEl?.classList.remove('cleaving');
    }, mlCleaveDur);
  };

  window.addEventListener('sunny:elstt-max-lines', (ev) => {
    if (!isAuraActive()) return;
    const lines = Number(ev.detail?.lines);
    if (lines === 1) enterLinesStance();
    else if (lines === 2) triggerLinesCleave();
  });

  window.__acMaxLinesFx = {
    getState: () => ({
      mode: mlMode,
      stanceAlpha: mlStanceAlpha,
      cleaveActive: mlCleaveStart >= 0,
      glOk: !!mlGl?.ok,
    }),
    enterStance: enterLinesStance,
    triggerCleave: triggerLinesCleave,
  };

  // --- 3b) 09 · Singularity Seal (Instant 1-Click, ZERO Hold) on #elsttRunBtn ---
  let sealFxBack = null;
  let sealFxFront = null;
  let sealBackUnsub = null;
  let sealFrontUnsub = null;
  let sealRafId = 0;
  let sealMode = 'rest'; // 'rest' | 'charge' | 'blast' | 'cooldown'
  let sealProg = 0;
  let sealBlastT = 0;
  let sealCraterAlpha = 0;
  let sealStarburstAlpha = 0;
  let sealHovering = false;
  let sealHoverAlpha = 0;
  let sealBlastCount = 0;
  let lastSealTriggerTs = 0;
  const sealBlastCubes = [];
  const sealTiltRings = [];

  const sealFloorFissures = [
    { a: -2.92, len: 46, w: 4.0, kinks: [0.08, -0.1] },
    { a: -2.38, len: 38, w: 3.4, kinks: [-0.09, 0.08] },
    { a: -1.75, len: 28, w: 2.8, kinks: [0.07, -0.06] },
    { a: -0.72, len: 38, w: 3.4, kinks: [0.09, -0.08] },
    { a: -0.2, len: 48, w: 4.0, kinks: [-0.08, 0.1] },
    { a: 0.28, len: 46, w: 4.0, kinks: [0.09, -0.1] },
    { a: 0.88, len: 42, w: 3.6, kinks: [-0.08, 0.09] },
    { a: 1.58, len: 36, w: 3.4, kinks: [0.07, -0.08] },
    { a: 2.28, len: 42, w: 3.6, kinks: [0.08, -0.09] },
    { a: 2.86, len: 46, w: 4.0, kinks: [-0.09, 0.1] },
  ];
  const sealShearBlades = [...Array(12)].map((_, i) => ({
    a0: (i / 12) * Math.PI * 2 + (i % 2) * 0.14,
    phase: (i * 0.19) % 1,
    spd: 0.95 + (i % 4) * 0.2,
    span: 0.56 + (i % 3) * 0.22,
    w: 4.0 + (i % 3) * 1.4,
    kind: i % 3,
  }));

  const drawGoldenRuneRing = (c, cx, cy, alpha, T) => {
    if (alpha <= 0.01) return;
    const t = T * 0.001;
    const rOut = 66;
    const rIn = 50;
    c.save();
    c.translate(cx, cy);
    c.globalAlpha = alpha;
    const g = c.createRadialGradient(0, 0, rIn * 0.65, 0, 0, rOut + 22);
    g.addColorStop(0, 'rgba(255, 224, 96, 0.16)');
    g.addColorStop(0.65, 'rgba(255, 190, 46, 0.42)');
    g.addColorStop(1, 'rgba(255, 170, 20, 0)');
    c.fillStyle = g;
    c.beginPath();
    c.arc(0, 0, rOut + 22, 0, Math.PI * 2);
    c.fill();

    c.rotate(t * 0.65);
    c.fillStyle = 'rgba(255, 232, 130, 0.22)';
    c.beginPath();
    c.arc(0, 0, rOut, 0, Math.PI * 2);
    c.arc(0, 0, rIn, 0, Math.PI * 2, true);
    c.fill();

    c.strokeStyle = '#ffe680';
    c.lineWidth = 2.4;
    c.beginPath();
    c.arc(0, 0, rOut, 0, Math.PI * 2);
    c.stroke();
    c.lineWidth = 1.8;
    c.beginPath();
    c.arc(0, 0, rIn, 0, Math.PI * 2);
    c.stroke();

    c.strokeStyle = '#fff8cc';
    c.lineWidth = 1.5;
    for (let i = 0; i < 24; i++) {
      const a = (i / 24) * Math.PI * 2;
      const rMid = (rIn + rOut) * 0.5;
      c.save();
      c.rotate(a);
      c.beginPath();
      if (i % 3 === 0) {
        c.moveTo(rIn + 3, 0);
        c.lineTo(rOut - 3, 0);
        c.moveTo(rMid, -4);
        c.lineTo(rMid + 3.5, 0);
        c.lineTo(rMid, 4);
      } else if (i % 3 === 1) {
        c.moveTo(rIn + 4, -3);
        c.lineTo(rOut - 4, 3);
      } else {
        c.arc(rMid, 0, 2.8, 0, Math.PI * 2);
      }
      c.stroke();
      c.restore();
    }
    c.restore();
  };

  const drawVioletFloorDisc = (c, cx, cy, alpha, T) => {
    if (alpha <= 0.01) return;
    const discY = cy + 54;
    const rx = 86;
    const ry = 26;
    const t = T * 0.001;
    const pulse = 0.78 + 0.22 * Math.sin(T * 0.014);
    c.save();
    c.globalAlpha = alpha;
    for (const f of sealFloorFissures) {
      const ox = cx + Math.cos(f.a) * (rx * 0.88);
      const oy = discY + Math.sin(f.a) * (ry * 0.88);
      c.strokeStyle = '#ffcf38';
      c.lineWidth = 1.6;
      c.globalAlpha = alpha * pulse;
      c.beginPath();
      c.moveTo(ox, oy);
      let ang = f.a;
      for (let s = 0; s < f.kinks.length; s++) {
        ang += f.kinks[s];
        const r = (f.len * (s + 1)) / f.kinks.length;
        c.lineTo(ox + Math.cos(ang) * r, oy + Math.sin(ang) * r * 0.45);
      }
      c.stroke();
    }
    c.globalAlpha = alpha;
    c.translate(cx, discY);
    c.scale(1, ry / rx);
    const discGrad = c.createRadialGradient(0, 0, 8, 0, 0, rx + 16);
    discGrad.addColorStop(0, 'rgba(182, 92, 255, 0.72)');
    discGrad.addColorStop(0.72, 'rgba(138, 48, 232, 0.55)');
    discGrad.addColorStop(1, 'rgba(120, 42, 224, 0)');
    c.fillStyle = discGrad;
    c.beginPath();
    c.arc(0, 0, rx + 16, 0, Math.PI * 2);
    c.fill();

    c.rotate(t * 1.45);
    c.strokeStyle = '#ffe878';
    c.lineWidth = 3.0;
    c.beginPath();
    c.arc(0, 0, rx * 0.94, 0, Math.PI * 2);
    c.stroke();
    c.strokeStyle = '#fff3a8';
    c.lineWidth = 2.0;
    for (const rot of [0, Math.PI / 3]) {
      c.beginPath();
      for (let i = 0; i < 3; i++) {
        const a = rot + (i / 3) * Math.PI * 2;
        const px = Math.cos(a) * rx * 0.72;
        const py = Math.sin(a) * rx * 0.72;
        if (i === 0) c.moveTo(px, py);
        else c.lineTo(px, py);
      }
      c.closePath();
      c.stroke();
    }
    c.restore();
  };

  const drawSealCraterGlow = (c, cx, cy, alpha) => {
    if (alpha <= 0.01) return;
    const discY = cy + 56;
    const rx = 112;
    const ry = 36;
    c.save();
    c.globalAlpha = alpha;
    c.translate(cx, discY);
    c.scale(1, ry / rx);
    const cg = c.createRadialGradient(0, 0, 6, 0, 0, rx * 1.35);
    cg.addColorStop(0, 'rgba(255, 228, 128, 0.72)');
    cg.addColorStop(0.45, 'rgba(168, 85, 247, 0.48)');
    cg.addColorStop(1, 'rgba(16, 12, 32, 0)');
    c.fillStyle = cg;
    c.beginPath();
    c.arc(0, 0, rx * 1.35, 0, Math.PI * 2);
    c.fill();
    c.strokeStyle = '#ffe680';
    c.lineWidth = 2.4;
    c.beginPath();
    c.arc(0, 0, rx * 0.88, 0, Math.PI * 2);
    c.stroke();
    c.restore();
  };

  const spawnSealBlastGeometry = (cx, cy) => {
    sealBlastCubes.length = 0;
    const tNow = performance.now();
    for (let i = 0; i < 14; i++) {
      const a = (i / 14) * Math.PI * 2 + (Math.random() - 0.5) * 0.35;
      sealBlastCubes.push({
        cx,
        cy,
        a,
        dist: 68 + Math.random() * 68,
        sz: 5.5 + Math.random() * 6.2,
        rot0: Math.random() * 6.28,
        rv: (Math.random() - 0.5) * 7.5,
        t0: tNow,
        dur: 740 + Math.random() * 260,
        isBlue: i % 2 === 0,
      });
    }
    sealTiltRings.push(
      { cx: cx - 72, cy: cy + 8, tilt: -0.62, rx: 22, ry: 56, t0: tNow, dur: 740 },
      { cx: cx + 74, cy: cy - 10, tilt: 0.62, rx: 24, ry: 62, t0: tNow, dur: 800 },
      { cx, cy, tilt: 0.0, rx: 108, ry: 40, t0: tNow, dur: 620 }
    );
  };

  const syncRunAura = () => {
    if (!runSealStageEl || !runBtnEl) return;
    const active = isAuraActive();
    if (!active) {
      if (runAura) {
        runAura.snap(0);
        if (runAura.cv) runAura.cv.style.display = 'none';
      }
      if (sealFxBack?.cv) sealFxBack.cv.style.display = 'none';
      if (sealFxFront?.cv) sealFxFront.cv.style.display = 'none';
      return;
    }

    if (!runAura && typeof AuraClash.AuraLayer === 'function' && typeof AuraClash.registerAura === 'function') {
      try {
        const sealOverlay = attachVfxShadowOverlay(
          runSealStageEl,
          ':host { display: flex; flex: 1 1 220px; width: 100%; align-items: center; justify-content: center; }'
        );
        if (!sealOverlay) return;
        const layer = AuraClash.registerAura(
          new AuraClash.AuraLayer(sealOverlay, {
            mode: 'sealVortex',
            palette: 'arcane',
            speed: 1.25,
            z: 3,
          })
        );
        layer.dark = true;
        if (layer.cv) layer.cv.classList.add('ac-srt-aura-gl');
        runAura = layer;

        sealFxBack = new AuraClash.VfxCanvas(sealOverlay, { z: 2, bleed: 160 });
        sealFxBack.dark = true;
        sealFxBack.visible = true;
        sealFxFront = new AuraClash.VfxCanvas(sealOverlay, { z: 7, bleed: 180 });
        sealFxFront.dark = true;
        sealFxFront.visible = true;

        if (typeof ResizeObserver === 'function') {
          runAuraRo = new ResizeObserver(() => syncRunAura());
          runAuraRo.observe(runSealStageEl);
        }
      } catch {
        runAura = null;
      }
    }

    if (!runAura) return;
    if (runAura.cv) runAura.cv.style.display = '';
    if (sealFxBack?.cv) {
      sealFxBack.cv.style.display = '';
      sealFxBack.visible = true;
      sealFxBack.size();
    }
    if (sealFxFront?.cv) {
      sealFxFront.cv.style.display = '';
      sealFxFront.visible = true;
      sealFxFront.size();
    }

    const curEl = AuraClash.getElement?.() || AuraClash.ELEMENTS?.arcane;
    if (curEl?.aura) runAura.setPalette(curEl.aura);

    const sw = runSealStageEl.clientWidth || 240;
    const sh = runSealStageEl.clientHeight || 50;
    const size = 280;
    runAura.place(sw * 0.5 - size * 0.5, sh * 0.5 - size * 0.5, size, size, {
      cx: size * 0.5,
      cy: size * 0.5,
      hw: 64,
      hh: 64,
      r: 64,
    });
  };

  const detonateInstantSeal = () => {
    if (!runSealStageEl || !runBtnEl) return;
    sealMode = 'blast';
    sealBlastT = 0;
    sealStarburstAlpha = 1;
    sealBlastCount += 1;
    runBtnEl.classList.remove('seal-charging', 'seal-imploding');
    runBtnEl.classList.add('seal-done');
    runBtnEl.style.setProperty('--seal-prog', '100%');
    runBtnEl.style.transform = '';

    const cx = (runSealStageEl.clientWidth || 240) * 0.5;
    const cy = (runSealStageEl.clientHeight || 50) * 0.5;
    const curEl = AuraClash.getElement?.() || AuraClash.ELEMENTS?.arcane;

    AuraClash.sound?.sealDetonate?.();
    shakeTarget(runSealStageEl, 12, 360);
    sealFxFront?.impactFrame?.(cx, cy, {
      rMax: 158,
      spikes: 32,
      dur: 500,
      colors: [curEl.hex.pri, curEl.hex.sec, curEl.hex.light, '#ffffff'],
    });
    spawnSealBlastGeometry(cx, cy);
    sealFxFront?.sparks?.(cx, cy, {
      n: 36,
      speed: 290,
      dur: 620,
      colors: curEl.hex.sparks,
      debris: true,
      size: 4.6,
    });
    for (let i = 0; i < 6; i++) {
      const a = (i / 6) * Math.PI * 2 + 0.35;
      const r = 102 + Math.random() * 32;
      const gold = i % 2 === 0;
      sealFxFront?.bolt?.(cx, cy, cx + Math.cos(a) * r, cy + Math.sin(a) * r * 0.7, {
        dur: 290,
        width: 2.4,
        midColor: gold ? '#ffe878' : '#78f2ff',
        outerColor: gold ? '#e8194a' : '#1854ff',
        outerColorDark: gold ? '#ff9824' : '#38c0ff',
      });
    }
    sealFxFront?.smoke?.(cx, cy + 48, {
      n: 8,
      dur: 900,
      r: 18,
      spread: 58,
      rise: 40,
      tint: 'cool',
      delay: 90,
    });
    AuraClash.spawnSfx?.(runSealStageEl._acVfxOverlay || runSealStageEl, '破ァァッ!!', {
      x: cx,
      y: cy - 78,
      palette: 'impact',
      size: 32,
      tilt: -9,
      dur: 1050,
    });
  };

  const drawSealBackPersistent = (c, T) => {
    if (!isAuraActive() || !runSealStageEl) return;
    const cx = (runSealStageEl.clientWidth || 240) * 0.5;
    const cy = (runSealStageEl.clientHeight || 50) * 0.5;
    const runeA = sealMode === 'charge' ? Math.min(1, 0.45 + sealProg * 0.7) : sealHoverAlpha * 0.62;
    drawGoldenRuneRing(c, cx, cy, runeA, T);
    if (sealMode === 'charge') {
      drawVioletFloorDisc(c, cx, cy, Math.min(1, sealProg * 1.25), T);
    }
    if (sealCraterAlpha > 0.01) {
      drawSealCraterGlow(c, cx, cy, sealCraterAlpha);
    }
    if (sealStarburstAlpha > 0.01) {
      c.save();
      c.translate(cx, cy);
      c.globalAlpha = sealStarburstAlpha;
      const sg = c.createRadialGradient(0, 0, 4, 0, 0, 148);
      sg.addColorStop(0, '#ffffff');
      sg.addColorStop(0.35, 'rgba(120, 242, 255, 0.72)');
      sg.addColorStop(0.7, 'rgba(168, 85, 247, 0.35)');
      sg.addColorStop(1, 'rgba(168, 85, 247, 0)');
      c.fillStyle = sg;
      c.beginPath();
      c.arc(0, 0, 148, 0, Math.PI * 2);
      c.fill();
      c.restore();
    }
  };

  const drawSealFrontPersistent = (c, T) => {
    if (!isAuraActive() || !runSealStageEl) return;
    const cx = (runSealStageEl.clientWidth || 240) * 0.5;
    const cy = (runSealStageEl.clientHeight || 50) * 0.5;

    if (sealMode === 'charge' && sealProg > 0.15) {
      const tSec = T * 0.001;
      c.save();
      c.translate(cx, cy);
      c.lineCap = 'round';
      for (const sb of sealShearBlades) {
        const u = (tSec * sb.spd + sb.phase) % 1;
        const r = (1 - u) * 112 + 22;
        const a = sb.a0 + u * 1.15;
        c.strokeStyle = sb.kind === 0 ? '#78f2ff' : (sb.kind === 1 ? '#ffe878' : '#c084fc');
        c.globalAlpha = Math.sin(u * Math.PI) * Math.min(1, sealProg * 1.2);
        c.lineWidth = sb.w * (1 - u * 0.5);
        c.beginPath();
        c.arc(0, 0, r, a, a + sb.span * 0.45);
        c.stroke();
      }
      c.restore();
    }

    for (let i = sealTiltRings.length - 1; i >= 0; i--) {
      const tr = sealTiltRings[i];
      const u = (T - tr.t0) / tr.dur;
      if (u >= 1) {
        sealTiltRings.splice(i, 1);
        continue;
      }
      const ease = 1 - Math.pow(1 - u, 3);
      const scale = 0.45 + ease * 1.45;
      c.save();
      c.translate(tr.cx, tr.cy);
      c.rotate(tr.tilt);
      c.globalAlpha = 1 - Math.pow(u, 1.6);
      c.strokeStyle = i % 2 === 0 ? '#78f2ff' : '#ffe680';
      c.lineWidth = Math.max(1.2, 5.5 * (1 - u));
      c.beginPath();
      c.ellipse(0, 0, tr.rx * scale, tr.ry * scale, 0, 0, Math.PI * 2);
      c.stroke();
      c.restore();
    }

    for (let i = sealBlastCubes.length - 1; i >= 0; i--) {
      const cb = sealBlastCubes[i];
      const u = (T - cb.t0) / cb.dur;
      if (u >= 1) {
        sealBlastCubes.splice(i, 1);
        continue;
      }
      const ease = 1 - Math.pow(1 - u, 3);
      const px = cb.cx + Math.cos(cb.a) * cb.dist * ease;
      const py = cb.cy + Math.sin(cb.a) * cb.dist * 0.72 * ease - Math.sin(u * Math.PI) * 16;
      const s = cb.sz * (1 - u * 0.25);
      c.save();
      c.translate(px, py);
      c.rotate(cb.rot0 + cb.rv * u);
      c.globalAlpha = 1 - Math.pow(u, 2.2);
      c.fillStyle = cb.isBlue ? '#6ab8ff' : '#322b48';
      c.strokeStyle = '#d8fbff';
      c.lineWidth = 1.5;
      c.fillRect(-s * 0.5, -s * 0.5, s, s);
      c.strokeRect(-s * 0.5, -s * 0.5, s, s);
      c.fillStyle = cb.isBlue ? '#d4f3ff' : '#ffcf38';
      c.fillRect(-s * 0.5 + 1, -s * 0.5 + 1, s * 0.45, s * 0.35);
      c.restore();
    }
  };

  let sealPrevNow = performance.now();
  const wakeSealLoop = () => {
    if (sealFxBack && !sealBackUnsub) {
      sealFxBack.visible = true;
      sealBackUnsub = sealFxBack.addPersistent(drawSealBackPersistent);
    }
    if (sealFxFront && !sealFrontUnsub) {
      sealFxFront.visible = true;
      sealFrontUnsub = sealFxFront.addPersistent(drawSealFrontPersistent);
    }
    if (!sealRafId) {
      sealPrevNow = performance.now();
      sealRafId = requestAnimationFrame(runSealTick);
    }
  };

  const triggerInstantSeal = () => {
    if (!isAuraActive() || !runSealStageEl || !runBtnEl) return;
    const now = performance.now();
    if (now - lastSealTriggerTs < 180) return;
    lastSealTriggerTs = now;
    syncRunAura();
    elevateHotCard([runCard], 2100);
    sealMode = 'charge';
    sealProg = 0.08;
    sealBlastT = 0;
    runBtnEl.classList.remove('seal-done', 'seal-imploding');
    runBtnEl.classList.add('seal-charging');
    runBtnEl.style.setProperty('--seal-prog', '8%');
    AuraClash.sound?.sealAwake?.();
    wakeSealLoop();
  };

  if (runBtnEl) {
    new MutationObserver(syncRunAura).observe(runBtnEl, {
      attributes: true,
      attributeFilter: ['disabled'],
    });
    runBtnEl.addEventListener('pointerenter', () => {
      sealHovering = true;
      if (isAuraActive() && !runBtnEl.disabled) {
        syncRunAura();
        wakeSealLoop();
      }
    });
    runBtnEl.addEventListener('pointerleave', () => {
      sealHovering = false;
    });
    runBtnEl.addEventListener(
      'click',
      () => {
        if (!runBtnEl.disabled) triggerInstantSeal();
      },
      true
    );
  }
  window.addEventListener('sunny:elstt-run-seal', () => {
    triggerInstantSeal();
  });

  // Drive instant 1-click Singularity Seal state machine (160ms Awakening+Implode -> Domain Detonation -> clean cooldown -> sleep at 0% idle CPU)
  function runSealTick(now) {
    sealRafId = 0;
    const dt = Math.min(0.05, Math.max(0.001, (now - sealPrevNow) * 0.001));
    sealPrevNow = now;
    if (!isAuraActive() || !runAura || !runBtnEl) {
      sealBackUnsub?.();
      sealBackUnsub = null;
      sealFrontUnsub?.();
      sealFrontUnsub = null;
      return;
    }

    const wantHover = sealHovering && !runBtnEl.disabled && sealMode === 'rest' ? 1 : 0;
    sealHoverAlpha += (wantHover - sealHoverAlpha) * Math.min(1, dt * 10);
    if (wantHover === 0 && sealHoverAlpha < 0.005) sealHoverAlpha = 0;

    if (sealMode === 'charge') {
      const prevProg = sealProg;
      sealProg = Math.min(1, sealProg + dt / 0.16);
      runBtnEl.style.setProperty('--seal-prog', `${(sealProg * 100).toFixed(1)}%`);
      if (prevProg < 0.42 && sealProg >= 0.42) {
        runBtnEl.classList.add('seal-imploding');
        AuraClash.sound?.sealImplode?.();
      }
      const jit = sealProg * 3.2;
      runBtnEl.style.transform = `translate(${(Math.random() - 0.5) * jit}px, ${(Math.random() - 0.5) * jit}px) scale(${1 - sealProg * 0.025})`;
      runAura.level = 0.35 + sealProg * 0.85;
      runAura.p1 = 0;
      runAura.snap(1);
      if (sealProg >= 1) {
        detonateInstantSeal();
      }
    } else if (sealMode === 'blast') {
      sealBlastT += dt / 0.68;
      sealCraterAlpha = Math.min(1, sealBlastT * 2.1);
      sealStarburstAlpha = Math.max(0, 1 - Math.pow(sealBlastT, 1.35));
      runAura.p1 = Math.min(1, sealBlastT);
      runAura.snap(1);
      if (sealBlastT >= 1) {
        sealMode = 'cooldown';
        sealProg = 0;
        sealStarburstAlpha = 0;
        runAura.p1 = 0;
        runAura.snap(0);
      }
    } else if (sealMode === 'cooldown') {
      sealCraterAlpha = Math.max(0, sealCraterAlpha - dt * 1.1);
      if (sealCraterAlpha <= 0.01) {
        sealCraterAlpha = 0;
        sealMode = 'rest';
        runBtnEl.classList.remove('seal-done');
        runBtnEl.style.setProperty('--seal-prog', '0%');
      }
    } else {
      if (sealHoverAlpha > 0.02 && !runBtnEl.disabled) {
        runAura.level = 0.28 * sealHoverAlpha;
        runAura.p1 = 0;
        runAura.snap(sealHoverAlpha * 0.85);
      } else {
        runAura.snap(0);
      }
    }

    const keepAlive = (
      sealMode !== 'rest' ||
      sealHovering ||
      sealHoverAlpha > 0.005 ||
      sealCraterAlpha > 0.005 ||
      sealTiltRings.length > 0 ||
      sealBlastCubes.length > 0
    );
    if (keepAlive) {
      sealRafId = requestAnimationFrame(runSealTick);
    } else {
      sealBackUnsub?.();
      sealBackUnsub = null;
      sealFrontUnsub?.();
      sealFrontUnsub = null;
    }
  }

  window.__acRunSealFx = {
    getState: () => ({
      mode: sealMode,
      prog: sealProg,
      blastCount: sealBlastCount,
      auraReady: !!runAura,
    }),
    triggerInstantSeal,
  };

  // 3b) Live WebGL2 AuraLayer Ki-Flame Shroud on Top-Bar Credit Counter (#elsttCreditPill)
  const creditWrapEl = document.getElementById('elsttCreditAuraHost');
  const creditPillEl = document.getElementById('elsttCreditPill');
  let creditAura = null;
  let creditAuraRo = null;
  let creditHovering = false;

  const syncCreditAura = () => {
    if (!creditWrapEl || !creditPillEl) return;
    const active = isAuraActive() && !creditWrapEl.closest('[hidden]');
    const isEmpty = creditPillEl.classList.contains('is-empty');
    const isDanger = creditPillEl.classList.contains('is-danger');
    const isLoading = creditPillEl.classList.contains('is-loading');

    if (!active || isEmpty) {
      if (creditAura) {
        creditAura.snap(0);
        if (creditAura.cv) creditAura.cv.style.display = 'none';
      }
      return;
    }

    if (!creditAura && typeof AuraClash.AuraLayer === 'function' && typeof AuraClash.registerAura === 'function') {
      try {
        const creditOverlay = attachVfxShadowOverlay(
          creditWrapEl,
          ':host { display: inline-flex; align-items: center; } .ac-vfx-overlay { z-index: 1; }'
        );
        if (!creditOverlay) return;
        const layer = AuraClash.registerAura(
          new AuraClash.AuraLayer(creditOverlay, {
            mode: 'celKiFlame',
            palette: 'arcane',
            height: 22,
            speed: 1.15,
            z: 1,
          })
        );
        layer.dark = true;
        if (layer.cv) layer.cv.classList.add('ac-credit-aura-gl');
        creditAura = layer;
        if (typeof ResizeObserver === 'function') {
          creditAuraRo = new ResizeObserver(() => syncCreditAura());
          creditAuraRo.observe(creditPillEl);
        }
      } catch {
        creditAura = null;
      }
    }
    if (!creditAura) return;
    if (creditAura.cv) creditAura.cv.style.display = '';

    const bw = creditPillEl.offsetWidth || 150;
    const bh = creditPillEl.offsetHeight || 30;
    if (bw < 10 || bh < 10) {
      creditAura.snap(0);
      return;
    }
    const curEl = AuraClash.getElement?.() || AuraClash.ELEMENTS?.arcane;
    creditAura.setPalette(isDanger ? 'ember' : (curEl?.aura || 'arcane'));

    const fw = bw + 44;
    const fh = bh + 38;
    const cyOffset = 9;
    const fx0 = (bw - fw) * 0.5;
    const fy0 = (bh * 0.5) - fh + (bh * 0.5) + cyOffset;
    creditAura.place(fx0, fy0, fw, fh, {
      cx: fw * 0.5,
      cy: fh - (bh * 0.5) - cyOffset,
      hw: Math.max(12, bw * 0.5 - 2),
      hh: Math.max(8, bh * 0.5 - 2),
      r: 12,
    });
    creditAura.level = isLoading ? 1.18 : (creditHovering ? 1.08 : 0.56);
    creditAura.speed = isLoading ? 1.85 : (creditHovering ? 1.55 : 1.08);
    creditAura.snap(0.95);
  };

  if (creditPillEl) {
    creditPillEl.addEventListener('pointerenter', () => {
      creditHovering = true;
      syncCreditAura();
    });
    creditPillEl.addEventListener('pointerleave', () => {
      creditHovering = false;
      syncCreditAura();
    });
  }
  window.addEventListener('sunny:elstt-quota-sync', () => {
    requestAnimationFrame(syncCreditAura);
  });

  // 4) Shared Tab 3 VfxCanvas for high-craft anime VFX feedback
  const cleanupSrtVfx = () => {
    srtRo?.disconnect?.();
    srtRo = null;
    srtFx?.destroy?.();
    srtFx = null;
  };

  const getSrtVfx = () => {
    if (!isAuraActive()) {
      if (srtFx?.cv) {
        srtFx.cv.hidden = true;
        srtFx.cv.style.display = 'none';
      }
      return null;
    }
    if (!srtFx?.cv?.isConnected) {
      cleanupSrtVfx();
      if (typeof AuraClash.VfxCanvas !== 'function') return null;
      const fx = new AuraClash.VfxCanvas(host, { z: 25, bleed: 0 });
      fx.dark = true;
      fx.cv.className = 'ac-srt-vfx-canvas';
      fx.size();
      if (typeof ResizeObserver === 'function') {
        srtRo = new ResizeObserver(() => {
          if (host.isConnected && !host.closest('[hidden]')) {
            fx.size();
            syncRunAura();
          }
        });
        srtRo.observe(host);
      }
      srtFx = fx;
    }
    srtFx.cv.hidden = false;
    srtFx.cv.style.display = '';
    return srtFx;
  };

  const fireSrtFx = (targetEl, kind) => {
    if (!isAuraActive() || !targetEl) return;
    const fx = getSrtVfx();
    if (!fx) return;
    const hr = host.getBoundingClientRect();
    const tr = targetEl.getBoundingClientRect();
    if (!hr.width || !tr.width) return;
    const cx = tr.left - hr.left + tr.width * 0.5;
    const cy = tr.top - hr.top + tr.height * 0.5;
    const el = AuraClash.getElement?.() || AuraClash.ELEMENTS?.arcane;
    const hx = el?.hex;
    if (!hx) return;
    const sfx = AuraClash.sound;
    fx.size();

    if (kind === 'run') {
      // Official Aura Clash Finisher Burst: impactFrame + compressRings + twin bolts + sparks + manga SFX
      fx.impactFrame?.(cx, cy, { rMax: 120, spikes: 24, dur: 360, colors: hx.sparks });
      fx.ring(cx, cy, { r0: 16, r1: 108, dur: 420, color: hx.sec, outerColor: hx.pri, width: 7 });
      fx.compressRings(cx, cy, { hw: Math.min(180, tr.width * 0.48), hh: 24, dur: 360, pri: hx.pri, sec: hx.sec });
      fx.sparks(cx, cy, { n: 22, speed: 265, dur: 520, colors: hx.sparks, size: 4.2, gravity: 150, debris: true });
      fx.bolt(cx - 110, cy + 8, cx - 22, cy - 6, { dur: 220, width: 2.2, midColor: hx.boltMid, outerColor: hx.boltOut, outerColorDark: hx.boltDark });
      fx.bolt(cx + 110, cy - 8, cx + 22, cy + 6, { dur: 220, width: 2.2, midColor: hx.boltMid, outerColor: hx.boltOut, outerColorDark: hx.boltDark });
      AuraClash.spawnSfx?.(host, 'GO!', { x: cx + 44, y: Math.max(24, cy - 42), palette: el.sfx || 'arcane', size: 24, tilt: -10, dur: 680 });
      sfx?.unleash?.() || sfx?.dropImpact?.();
    } else if (kind === 'apply') {
      // CapCut Draft Sync Burst: slash + ring + homing glint + debris sparks + manga callout
      fx.slash(cx - 78, cy + 10, cx + 78, cy - 10, { dur: 300, color: hx.slash, midColor: hx.slashMid });
      fx.ring(cx, cy, { r0: 12, r1: 82, dur: 380, color: '#34d399', outerColor: hx.pri, width: 5 });
      fx.sparks(cx, cy, { n: 18, speed: 230, dur: 460, colors: ['#6ee7b7', ...hx.sparks], size: 3.6, gravity: 130, debris: true });
      fx.glint?.(cx, cy, { r: 28, dur: 260, color: '#6ee7b7' });
      AuraClash.spawnSfx?.(host, 'SYNC!', { x: cx - 18, y: Math.max(24, cy - 38), palette: el.sfx || 'sunny', size: 22, tilt: -9, dur: 650 });
      sfx?.sealDetonate?.() || sfx?.slash?.(1.1);
    } else if (kind === 'resplit') {
      // Smart Vietnamese Katana Slice (0-credit re-split)
      fx.slash(cx - 72, cy + 12, cx + 72, cy - 12, { dur: 280, color: hx.slash, midColor: hx.slashMid });
      fx.speedLines?.(cx - 56, cy, cx + 56, cy, { n: 8, spreadY: 18, dur: 220, color: hx.pri });
      fx.sparks(cx, cy, { n: 14, speed: 200, dur: 360, colors: hx.sparks, size: 3.3, gravity: 120 });
      sfx?.slash?.(1.16);
    } else if (kind === 'autofit') {
      // TikTok Safe-Zone Compress & Lock Snap
      fx.compressRings(cx, cy, { hw: Math.min(130, tr.width * 0.55), hh: 22, dur: 340, pri: '#34d399', sec: hx.sec });
      fx.glint?.(cx, cy, { r: 26, dur: 260, color: '#6ee7b7' });
      fx.sparks(cx, cy, { n: 14, speed: 190, dur: 380, colors: ['#34d399', '#6ee7b7', ...hx.sparks], size: 3.2, gravity: 110 });
      sfx?.parryClang?.() || sfx?.dropVerify?.();
    } else if (kind === 'jump') {
      // Flash-Step Cue Jump
      fx.speedLines?.(cx - 42, cy, cx + 42, cy, { n: 6, spreadY: 14, dur: 190, color: hx.pri });
      fx.glint?.(cx, cy, { r: 16, dur: 200, color: hx.sec });
      sfx?.flashStep?.(true);
    } else if (kind === 'credit-charge') {
      fx.compressRings(cx, cy, { hw: Math.min(110, tr.width * 0.54), hh: 18, dur: 320, pri: hx.pri, sec: hx.sec });
      fx.ring(cx, cy, { r0: 10, r1: 64, dur: 330, color: hx.sec, outerColor: hx.pri, width: 4.0 });
      fx.glint?.(cx, cy, { r: 22, dur: 240, color: hx.sec });
      fx.sparks(cx, cy, { n: 12, speed: 185, dur: 360, colors: hx.sparks, size: 3.1, gravity: 105 });
      sfx?.parryClang?.() || sfx?.flashStep?.(true);
    } else if (kind === 'common-drawer') {
      fx.compressRings(cx, cy, { hw: Math.min(140, tr.width * 0.45), hh: 18, dur: 320, pri: hx.pri, sec: hx.sec });
      fx.speedLines?.(cx - 64, cy, cx + 64, cy, { n: 8, spreadY: 14, dur: 220, color: hx.pri });
      fx.glint?.(cx, cy, { r: 22, dur: 240, color: hx.sec });
      sfx?.beamSweep?.(1.06) || sfx?.flashStep?.(true);
    } else if (kind === 'param-lock') {
      fx.ring(cx, cy, { r0: 10, r1: 52, dur: 290, color: hx.sec, outerColor: hx.pri, width: 3.4 });
      fx.glint?.(cx, cy, { r: 20, dur: 220, color: hx.sec });
      fx.sparks(cx, cy, { n: 10, speed: 165, dur: 320, colors: hx.sparks, size: 3.0, gravity: 105 });
      sfx?.toggleLock?.() || sfx?.flashStep?.(true);
    } else if (kind === 'toggle-on') {
      fx.glint?.(cx, cy, { r: 18, dur: 210, color: hx.sec });
      fx.sparks(cx, cy, { n: 8, speed: 140, dur: 270, colors: hx.sparks, size: 2.8, gravity: 95 });
      sfx?.toggleLock?.() || sfx?.flashStep?.(true);
    } else if (kind === 'toggle-off') {
      fx.sparks(cx, cy, { n: 5, speed: 100, dur: 210, colors: hx.sparks, size: 2.3, gravity: 80 });
      sfx?.toggleOff?.();
    } else if (kind === 'select-on') {
      fx.ring(cx, cy, { r0: 10, r1: 54, dur: 300, color: hx.ring, outerColor: hx.ringOut, width: 3.5 });
      fx.sparks(cx, cy, { n: 10, speed: 170, dur: 340, colors: hx.sparks, size: 3.1, gravity: 110 });
      sfx?.comboTick?.(Math.max(1, host.querySelectorAll('.elstt-draft-chk:checked').length));
    } else if (kind === 'select-off') {
      fx.sparks(cx, cy, { n: 6, speed: 115, dur: 240, colors: hx.sparks, size: 2.5, gravity: 90 });
      sfx?.toggleOff?.();
    } else {
      fx.ring(cx, cy, { r0: 10, r1: 56, dur: 300, color: hx.ring, outerColor: hx.ringOut, width: 3.6 });
      fx.sparks(cx, cy, { n: 11, speed: 180, dur: 340, colors: hx.sparks, size: 3.2, gravity: 120 });
      sfx?.flashStep?.(true);
    }
  };

  host.addEventListener('ac:theme-restored', () => {
    getSrtVfx();
    requestAnimationFrame(() => {
      ensureMaxLinesLayers();
      syncRunAura();
      syncCreditAura();
    });
  });
  host.addEventListener('ac:theme-sync', () => {
    requestAnimationFrame(() => {
      ensureMaxLinesLayers();
      syncRunAura();
      syncCreditAura();
    });
  });
  window.addEventListener('sunny:elstt-quota-burst', () => {
    if (creditPillEl && isAuraActive() && !creditPillEl.closest('[hidden]')) {
      fireSrtFx(creditPillEl, 'credit-charge');
    }
  });
  const modePaneSrt = document.getElementById('modePane_srt');
  if (modePaneSrt) {
    new MutationObserver(() => {
      requestAnimationFrame(() => {
        getSrtVfx();
        ensureMaxLinesLayers();
        syncRunAura();
        syncCreditAura();
      });
    }).observe(modePaneSrt, { attributes: true, attributeFilter: ['hidden'] });
  }

  host.addEventListener('click', (ev) => {
    if (!isAuraActive()) return;
    const t = ev.target;
    if (!t || typeof t.closest !== 'function') return;

    if (t.closest('#elsttRunBtn, #elsttMaxLines_1, #elsttMaxLines_2')) {
      return;
    }
    const applyBtn = t.closest('#elsttApplySrtBtn:not(:disabled)');
    if (applyBtn) {
      fireSrtFx(applyBtn, 'apply');
      return;
    }
    const autoFitBtn = t.closest('#elsttAutoFitSafeBtn:not(:disabled)');
    if (autoFitBtn) {
      fireSrtFx(autoFitBtn, 'autofit');
      return;
    }
    const jumpBtn = t.closest('#elsttPrevCueBtn, #elsttNextCueBtn');
    if (jumpBtn) {
      fireSrtFx(jumpBtn, 'jump');
      return;
    }
    const creditHit = t.closest('#elsttCreditPill, #elsttRefreshQuotaBtn, #elsttCheckKeyBtn');
    if (creditHit) {
      fireSrtFx(creditPillEl || creditHit, 'credit-charge');
      return;
    }
    const modeOrKeyBtn = t.closest('.elstt-mode-pill, .elstt-view-pill, #elsttSaveKeyBtn, #elsttLoadAudioBtn, #elsttPlayPauseBtn, #elsttShadowResetBtn, .elstt-compact-btn, .elstt-icon-btn');
    if (modeOrKeyBtn) {
      fireSrtFx(modeOrKeyBtn, 'action');
      return;
    }
    const pvCueBtn = t.closest('.elstt-cc-trk-cue');
    if (pvCueBtn) {
      fireSrtFx(pvCueBtn, 'select-on');
      return;
    }
    const commonSum = t.closest('#elsttAdvancedParamsDetails > summary');
    if (commonSum) {
      fireSrtFx(commonSum, 'common-drawer');
      return;
    }
    const draftRow = t.closest('.elstt-draft-row');
    if (draftRow && !t.closest('input.elstt-draft-chk')) {
      fireSrtFx(draftRow, 'select-on');
    }
  });

  host.addEventListener('change', (ev) => {
    if (!isAuraActive()) return;
    const chk = ev.target?.closest?.('input.elstt-draft-chk');
    if (chk) {
      fireSrtFx(chk.closest('.elstt-draft-row') || chk, chk.checked ? 'select-on' : 'select-off');
      return;
    }
    const trkChk = ev.target?.closest?.('input.elstt-trk-chk');
    if (trkChk) {
      fireSrtFx(trkChk.closest('.elstt-track-row') || trkChk, trkChk.checked ? 'toggle-on' : 'toggle-off');
      return;
    }
    const chipChk = ev.target?.closest?.('.elstt-chip input[type="checkbox"]');
    if (chipChk && !chipChk.closest('.ac-srt-toggles-shell')) {
      fireSrtFx(chipChk.closest('.elstt-chip') || chipChk, chipChk.checked ? 'toggle-on' : 'toggle-off');
      return;
    }
    const commonParamField = ev.target?.closest?.('#elsttNumSpeakers, #elsttEntityDetect, #elsttShadowColorPicker, #elsttShadowColorHex, #elsttShadowOpacity, #elsttShadowBlur, #elsttShadowDistance, #elsttShadowAngle');
    if (commonParamField) {
      fireSrtFx(commonParamField.closest('.elstt-aura-field') || commonParamField, 'param-lock');
      return;
    }
    const safeModeSel = ev.target?.closest?.('#elsttTikTokSafeMode');
    if (safeModeSel) {
      const stage = document.getElementById('elsttCapcutStage');
      fireSrtFx(stage || safeModeSel, 'autofit');
    }
  });

  requestAnimationFrame(() => {
    ensureMaxLinesLayers();
    syncRunAura();
    syncCreditAura();
  });
}

function wireToastCutIn() {
  if (!document.getElementById('auraToastDock')) {
    const dock = document.createElement('div');
    dock.id = 'auraToastDock';
    dock.innerHTML = `<aura-toast id="acGlobalToast" compact heading="SUNNY AURA STUDIO"></aura-toast>`;
    document.body.append(dock);
    const toastInit = document.getElementById('acGlobalToast');
    toastInit?.shadowRoot?.querySelector('.x')?.addEventListener('click', () => {
      delete toastInit.dataset.open;
    });
  }
  if (toastWrapInstalled) return;
  const origShowToast = window.showToast;
  if (typeof origShowToast !== 'function') return;
  toastWrapInstalled = true;
  window.showToast = function patchedAuraShowToast(msg) {
    origShowToast.apply(this, arguments);
    if (state.uiTheme !== 'aura-clash') return;
    const toastEl = document.getElementById('acGlobalToast');
    if (toastEl && typeof toastEl.arrive === 'function') {
      const clean = String(msg ?? '').trim();
      if (clean) {
        toastEl.dataset.open = 'true';
        toastEl.arrive(clean);
        clearTimeout(toastAutoHideTimer);
        toastAutoHideTimer = setTimeout(() => {
          if (toastEl.open && typeof toastEl.dismiss === 'function') toastEl.dismiss();
          delete toastEl.dataset.open;
        }, 4200);
      }
    }
  };
}

const SunnyAura = {
  getState: () => ({ ...state, vfxMode: 'full', motion: 'smooth' }),
  setUiTheme(themeKey) {
    state.uiTheme = normalizeUiTheme(themeKey);
    safeWrite(STORAGE.uiTheme, state.uiTheme);
    applyRuntimeState();
    window.dispatchEvent(
      new CustomEvent('sunny:ui-theme-changed', { detail: { uiTheme: state.uiTheme } })
    );
  },
  setElement(el) {
    if (!VALID_ELEMENTS.includes(el)) return;
    state.element = el;
    safeWrite(STORAGE.element, el);
    if (window.SunnyWorkspacePrefs?.isHydrated?.()) {
      window.SunnyWorkspacePrefs.save({ aura_element: el });
    }
    applyRuntimeState({ wave: true });
  },
  setVfxMode() {
    state.vfxMode = 'full';
    safeWrite(STORAGE.vfxMode, 'full');
    applyRuntimeState();
  },
  setMotion() {
    state.motion = 'smooth';
    safeWrite(STORAGE.motion, 'smooth');
    applyRuntimeState();
  },
  setMuted(muted) {
    state.soundOn = !muted;
    safeWrite(STORAGE.sound, state.soundOn ? 'on' : 'off');
    applyRuntimeState();
  },
  getCapCutScanState: () => ({
    ...capCutScanFxState,
    hidden: !!document.getElementById('acCapCutScanSlot')?.hidden,
  }),
  playCapCutScanFx(count = 12) {
    const seq = capCutScanDriver?.start?.();
    if (seq !== undefined) {
      capCutScanDriver?.complete?.(count, seq);
    }
  },
  resetCapCutScanFx() {
    capCutScanDriver?.abort?.();
  },
};

window.SunnyAuraClash = SunnyAura;

function boot() {
  try {
    AuraClash.sounds('/ui/vendor/aura-clash-ui/sounds/');
  } catch {}
  document.addEventListener(
    'toggle',
    () => {
      if (AuraClash.glass) AuraClash.glass.rectsDirty = true;
    },
    true
  );
  ensureControlBar();
  wireMainTabs();
  wireStep1Controls();
  wireStep2Workspace();
  wireStep3Controls();
  wireProgressMeters();
  wireTimelineControls();
  wireSrtTabVfx();
  wireCopyProjectPath();
  wireToastCutIn();
  installShadowResponsiveObserver();
  applyRuntimeState();
  if (window.__acBootTimer) {
    clearTimeout(window.__acBootTimer);
    window.__acBootTimer = 0;
  }
  document.documentElement.dataset.acReady = '1';
  delete document.documentElement.dataset.acBoot;
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', boot, { once: true });
} else {
  boot();
}

