/**
 * Rubber Hose UI Bridge for Sunny AutoEdit Studio
 * Integrates all 11 1930s cartoon <hose-*> custom elements across Tabs 1, 2 & 3,
 * 12fps 1930s cinema film grain/dust/vignette overlay (with 100% RGB monitor isolation),
 * synthesized WebAudio 1930s slapstick cartoon foley, and 0-rAF sleep outside rubber-hose.
 */
import { RubberHose } from '/ui/vendor/rubber-hose-ui/bundle.js';

const STORAGE = {
  uiTheme: 'capcut_jewelry_3d_theme_editor',
  film: 'sunny.hose.film',
  sound: 'sunny.hose.sound',
};

function safeRead(key, fallback) {
  try {
    const v = localStorage.getItem(key);
    return v || fallback;
  } catch {
    return fallback;
  }
}

function safeWrite(key, val) {
  try {
    localStorage.setItem(key, val);
  } catch {}
}

function isHoseThemeActive() {
  return document.body?.getAttribute('data-theme') === 'rubber-hose';
}

// Immediately freeze RubberHose 24fps clock if current theme is not rubber-hose (0.0% idle CPU)
RubberHose.paused = !(
  document.body?.getAttribute('data-theme') === 'rubber-hose' ||
  safeRead(STORAGE.uiTheme, 'aura-clash') === 'rubber-hose'
);

const state = {
  filmOn: safeRead(STORAGE.film, 'on') !== 'off',
  soundOn: safeRead(STORAGE.sound, 'on') !== 'off',
  lastFoleyKind: '',
  foleyPlayCount: 0,
};

/* =========================================================================
 * 1. SYNTHESIZED WEBAUDIO 1930s CARTOON FOLEY ENGINE
 * ========================================================================= */
let audioCtx = null;
let lastTootMs = 0;
let lastPenMs = 0;

function getAudioCtx() {
  if (audioCtx) {
    if (audioCtx.state === 'suspended') {
      audioCtx.resume().catch(() => {});
    }
    return audioCtx;
  }
  const Ctor = window.AudioContext || window.webkitAudioContext;
  if (!Ctor) return null;
  try {
    audioCtx = new Ctor();
    if (audioCtx.state === 'suspended') {
      audioCtx.resume().catch(() => {});
    }
    return audioCtx;
  } catch {
    return null;
  }
}

function playFoley(kind, extra = 0.5) {
  if (!isHoseThemeActive() || !state.soundOn) return false;
  const nowPerf = performance.now();
  if (kind === 'toot' && nowPerf - lastTootMs < 90) return false;
  if (kind === 'pen' && nowPerf - lastPenMs < 48) return false;
  if (kind === 'toot') lastTootMs = nowPerf;
  if (kind === 'pen') lastPenMs = nowPerf;

  state.lastFoleyKind = kind;
  state.foleyPlayCount += 1;

  const ctx = getAudioCtx();
  if (!ctx) return true;
  const t0 = ctx.currentTime;

  try {
    if (kind === 'bop') {
      // Timpani punch + cartoon spring boing
      const o1 = ctx.createOscillator();
      const g1 = ctx.createGain();
      o1.type = 'sine';
      o1.frequency.setValueAtTime(165, t0);
      o1.frequency.exponentialRampToValueAtTime(42, t0 + 0.14);
      g1.gain.setValueAtTime(0.24, t0);
      g1.gain.exponentialRampToValueAtTime(0.001, t0 + 0.16);
      o1.connect(g1).connect(ctx.destination);
      o1.start(t0);
      o1.stop(t0 + 0.17);

      const o2 = ctx.createOscillator();
      const g2 = ctx.createGain();
      o2.type = 'triangle';
      o2.frequency.setValueAtTime(190, t0 + 0.05);
      o2.frequency.exponentialRampToValueAtTime(540, t0 + 0.16);
      o2.frequency.exponentialRampToValueAtTime(320, t0 + 0.28);
      g2.gain.setValueAtTime(0.14, t0 + 0.05);
      g2.gain.exponentialRampToValueAtTime(0.001, t0 + 0.30);
      o2.connect(g2).connect(ctx.destination);
      o2.start(t0 + 0.05);
      o2.stop(t0 + 0.31);
    } else if (kind === 'click') {
      // Lightbulb taffy snap + filament ping
      const isOn = !!extra;
      const o = ctx.createOscillator();
      const g = ctx.createGain();
      o.type = 'triangle';
      o.frequency.setValueAtTime(isOn ? 520 : 620, t0);
      o.frequency.exponentialRampToValueAtTime(isOn ? 1040 : 300, t0 + 0.075);
      g.gain.setValueAtTime(0.16, t0);
      g.gain.exponentialRampToValueAtTime(0.001, t0 + 0.09);
      o.connect(g).connect(ctx.destination);
      o.start(t0);
      o.stop(t0 + 0.095);
    } else if (kind === 'toot') {
      // Brass trombone slide note
      const norm = Math.max(0, Math.min(1, Number(extra) || 0.5));
      const baseHz = 135 + norm * 210;
      const o = ctx.createOscillator();
      const flt = ctx.createBiquadFilter();
      const g = ctx.createGain();
      o.type = 'sawtooth';
      o.frequency.setValueAtTime(baseHz, t0);
      o.frequency.linearRampToValueAtTime(baseHz * 1.04, t0 + 0.08);
      flt.type = 'lowpass';
      flt.frequency.setValueAtTime(780 + norm * 420, t0);
      flt.Q.setValueAtTime(2.4, t0);
      g.gain.setValueAtTime(0.09, t0);
      g.gain.exponentialRampToValueAtTime(0.001, t0 + 0.11);
      o.connect(flt).connect(g).connect(ctx.destination);
      o.start(t0);
      o.stop(t0 + 0.12);
    } else if (kind === 'splat') {
      // Brush ink slap / wipe
      const isTick = !!extra;
      const o = ctx.createOscillator();
      const g = ctx.createGain();
      o.type = isTick ? 'square' : 'sine';
      o.frequency.setValueAtTime(isTick ? 240 : 440, t0);
      o.frequency.exponentialRampToValueAtTime(isTick ? 690 : 210, t0 + 0.085);
      g.gain.setValueAtTime(0.12, t0);
      g.gain.exponentialRampToValueAtTime(0.001, t0 + 0.095);
      o.connect(g).connect(ctx.destination);
      o.start(t0);
      o.stop(t0 + 0.1);
    } else if (kind === 'pop') {
      // Cork bubble POP! for radio & folder tabs
      const o = ctx.createOscillator();
      const g = ctx.createGain();
      o.type = 'sine';
      o.frequency.setValueAtTime(250, t0);
      o.frequency.exponentialRampToValueAtTime(820, t0 + 0.068);
      g.gain.setValueAtTime(0.18, t0);
      g.gain.exponentialRampToValueAtTime(0.001, t0 + 0.08);
      o.connect(g).connect(ctx.destination);
      o.start(t0);
      o.stop(t0 + 0.085);
    } else if (kind === 'pen') {
      // Fountain-pen ink hop tick
      const o = ctx.createOscillator();
      const g = ctx.createGain();
      o.type = 'triangle';
      o.frequency.setValueAtTime(1180, t0);
      o.frequency.exponentialRampToValueAtTime(680, t0 + 0.025);
      g.gain.setValueAtTime(0.075, t0);
      g.gain.exponentialRampToValueAtTime(0.001, t0 + 0.03);
      o.connect(g).connect(ctx.destination);
      o.start(t0);
      o.stop(t0 + 0.035);
    } else if (kind === 'phew') {
      // Slide-whistle relief at 100% thermometer progress
      const o = ctx.createOscillator();
      const g = ctx.createGain();
      o.type = 'sine';
      o.frequency.setValueAtTime(520, t0);
      o.frequency.exponentialRampToValueAtTime(980, t0 + 0.12);
      o.frequency.exponentialRampToValueAtTime(640, t0 + 0.28);
      g.gain.setValueAtTime(0.15, t0);
      g.gain.exponentialRampToValueAtTime(0.001, t0 + 0.30);
      o.connect(g).connect(ctx.destination);
      o.start(t0);
      o.stop(t0 + 0.31);
    } else if (kind === 'ding') {
      // Vintage chrome toaster bell DING!
      [1568, 2349].forEach((freq, idx) => {
        const o = ctx.createOscillator();
        const g = ctx.createGain();
        o.type = 'sine';
        o.frequency.setValueAtTime(freq, t0);
        g.gain.setValueAtTime(idx === 0 ? 0.16 : 0.07, t0);
        g.gain.exponentialRampToValueAtTime(0.001, t0 + (idx === 0 ? 0.38 : 0.22));
        o.connect(g).connect(ctx.destination);
        o.start(t0);
        o.stop(t0 + 0.4);
      });
    } else if (kind === 'tweet') {
      // Double bluebird chirp TWEET!
      [0, 0.09].forEach((offset, idx) => {
        const o = ctx.createOscillator();
        const g = ctx.createGain();
        o.type = 'sine';
        o.frequency.setValueAtTime(idx ? 1920 : 1740, t0 + offset);
        o.frequency.exponentialRampToValueAtTime(idx ? 2760 : 2480, t0 + offset + 0.065);
        g.gain.setValueAtTime(0.11, t0 + offset);
        g.gain.exponentialRampToValueAtTime(0.001, t0 + offset + 0.075);
        o.connect(g).connect(ctx.destination);
        o.start(t0 + offset);
        o.stop(t0 + offset + 0.08);
      });
    }
  } catch {}
  return true;
}

/* =========================================================================
 * 2. 1930s FILM PROJECTOR OVERLAY (12FPS GRAIN + DUST + HAIR + SCRATCHES)
 * ========================================================================= */
let filmRoot = null;
let filmGrainEl = null;
let filmDustCv = null;
let filmDustCtx = null;
let filmFlickEl = null;
let filmRafId = 0;
let filmLastFrame12 = -1;
let filmScratch = null;

function ensureFilmOverlay() {
  if (filmRoot) return;
  filmRoot = document.createElement('div');
  filmRoot.id = 'rhFilmOverlayRoot';
  filmRoot.className = 'rh-film-root';
  filmRoot.setAttribute('aria-hidden', 'true');
  filmRoot.innerHTML = `
    <div class="rh-film-layer rh-film-grain"></div>
    <canvas class="rh-film-layer rh-film-dust"></canvas>
    <div class="rh-film-layer rh-film-vig"></div>
    <div class="rh-film-layer rh-film-flick"></div>
  `;
  document.body.appendChild(filmRoot);

  filmGrainEl = filmRoot.querySelector('.rh-film-grain');
  filmDustCv = filmRoot.querySelector('.rh-film-dust');
  filmFlickEl = filmRoot.querySelector('.rh-film-flick');
  filmDustCtx = filmDustCv?.getContext('2d') || null;

  // Build reusable 200x200 warm sepia film grain tile once
  try {
    const tile = document.createElement('canvas');
    tile.width = 200;
    tile.height = 200;
    const tx = tile.getContext('2d');
    if (tx && filmGrainEl) {
      const img = tx.createImageData(200, 200);
      const a = img.data;
      for (let i = 0; i < a.length; i += 4) {
        const v = 198 + Math.random() * 57;
        a[i] = v;
        a[i + 1] = v * 0.98;
        a[i + 2] = v * 0.94;
        a[i + 3] = 255;
      }
      tx.putImageData(img, 0, 0);
      filmGrainEl.style.backgroundImage = `url(${tile.toDataURL('image/png')})`;
    }
  } catch {}

  const resizeDust = () => {
    if (!filmDustCv || !isHoseThemeActive()) return;
    const w = Math.max(1, window.innerWidth || 1280);
    const h = Math.max(1, window.innerHeight || 720);
    if (filmDustCv.width !== w || filmDustCv.height !== h) {
      filmDustCv.width = w;
      filmDustCv.height = h;
    }
  };
  resizeDust();
  window.addEventListener('resize', resizeDust, { passive: true });
}

function runFilmTick() {
  filmRafId = 0;
  if (!isHoseThemeActive() || !state.filmOn || document.hidden) {
    if (filmDustCtx && filmDustCv) {
      filmDustCtx.clearRect(0, 0, filmDustCv.width, filmDustCv.height);
    }
    if (filmFlickEl) filmFlickEl.style.opacity = '0';
    return;
  }

  if (RubberHose.calm) {
    if (filmDustCtx && filmDustCv) {
      filmDustCtx.clearRect(0, 0, filmDustCv.width, filmDustCv.height);
    }
    if (filmFlickEl) filmFlickEl.style.opacity = '0';
    return;
  }

  const k = Math.floor(RubberHose.now * 12);
  if (k !== filmLastFrame12 && filmDustCtx && filmDustCv) {
    filmLastFrame12 = k;
    const hash = RubberHose.hash;
    if (filmGrainEl) {
      filmGrainEl.style.backgroundPosition = `${Math.floor(hash(k * 1.7) * 200)}px ${Math.floor(hash(k * 2.9) * 200)}px`;
    }
    if (filmFlickEl) {
      filmFlickEl.style.opacity = (hash(k * 8.7) < 0.16 ? 0.02 + hash(k * 3.3) * 0.035 : 0).toFixed(3);
    }
    const W = filmDustCv.width || window.innerWidth;
    const H = filmDustCv.height || window.innerHeight;
    if (filmDustCv.width !== W) filmDustCv.width = W;
    if (filmDustCv.height !== H) filmDustCv.height = H;
    filmDustCtx.clearRect(0, 0, W, H);

    if (!filmScratch && hash(k * 5.9) < 0.045) {
      filmScratch = {
        x: hash(k * 7.7) * W,
        life: 3 + Math.floor(hash(k) * 7),
        dark: hash(k * 2.2) < 0.6,
      };
    }
    if (filmScratch) {
      filmScratch.x += (hash(k * 9.9) - 0.5) * 4;
      filmDustCtx.strokeStyle = filmScratch.dark ? 'rgba(60,40,25,0.32)' : 'rgba(255,250,235,0.44)';
      filmDustCtx.lineWidth = 1;
      filmDustCtx.beginPath();
      filmDustCtx.moveTo(filmScratch.x, 0);
      filmDustCtx.lineTo(filmScratch.x + (hash(k * 1.3) - 0.5) * 5, H);
      filmDustCtx.stroke();
      if (--filmScratch.life <= 0) filmScratch = null;
    }

    const specks = hash(k * 3.9) < 0.42 ? 1 + Math.floor(hash(k * 6.1) * 2) : 0;
    filmDustCtx.fillStyle = 'rgba(50,34,20,0.48)';
    filmDustCtx.strokeStyle = 'rgba(50,34,20,0.44)';
    filmDustCtx.lineWidth = 1.1;
    for (let i = 0; i < specks; i++) {
      const px = hash(k * 2.3 + i * 7.1) * W;
      const py = hash(k * 5.1 + i * 3.3) * H;
      const r = 0.8 + hash(k + i * 9.7) * 2.0;
      if (hash(k * 1.1 + i) < 0.24) {
        filmDustCtx.beginPath();
        filmDustCtx.moveTo(px, py);
        filmDustCtx.quadraticCurveTo(
          px + 12 * (hash(i + k) - 0.5),
          py + 8,
          px + 16 * (hash(i * 2 + k) - 0.5),
          py + 20
        );
        filmDustCtx.stroke();
      } else {
        filmDustCtx.beginPath();
        filmDustCtx.ellipse(px, py, r, r * (0.6 + hash(i * 4 + k) * 0.7), hash(i + k * 2) * 3, 0, Math.PI * 2);
        filmDustCtx.fill();
      }
    }
  }

  filmRafId = requestAnimationFrame(runFilmTick);
}

function syncFilmLoop() {
  ensureFilmOverlay();
  const shouldRun = isHoseThemeActive() && state.filmOn && !RubberHose.calm && !document.hidden;
  if (filmRoot) {
    filmRoot.hidden = !(isHoseThemeActive() && state.filmOn);
  }
  if (shouldRun && !filmRafId) {
    filmRafId = requestAnimationFrame(runFilmTick);
  } else if (!shouldRun && filmRafId) {
    cancelAnimationFrame(filmRafId);
    filmRafId = 0;
    if (filmDustCtx && filmDustCv) {
      filmDustCtx.clearRect(0, 0, filmDustCv.width, filmDustCv.height);
    }
  }
}

/* =========================================================================
 * 3. CHARACTER DIALOGUE BANTER & VISIBLE RE-FIT HELPER
 * ========================================================================= */
let lineTypingTimer = 0;
function announceStudioLine(text) {
  const lineEl = document.getElementById('rhMainTabsLine');
  if (!lineEl || !text) return;
  clearInterval(lineTypingTimer);
  const full = String(text).trim();
  if (RubberHose.calm) {
    lineEl.textContent = full;
    return;
  }
  let idx = 0;
  lineEl.textContent = '';
  lineTypingTimer = setInterval(() => {
    idx += 2;
    lineEl.textContent = full.slice(0, idx);
    if (idx >= full.length) clearInterval(lineTypingTimer);
  }, 14);
}

const HOSE_SELECTOR =
  'hose-tabs, hose-input, hose-radio, hose-toggle, hose-checkbox, hose-slider, hose-progress, hose-button, hose-toast, hose-tooltip, hose-rating';

function fitVisibleHoseElements(root = document) {
  if (!isHoseThemeActive()) return;
  root.querySelectorAll(HOSE_SELECTOR).forEach((el) => {
    if (!el.ready || el.closest('[hidden]')) return;
    const r = el.getBoundingClientRect();
    if (r.width > 0 && r.height > 0) {
      el.fit?.();
      el.frame?.(RubberHose.now, 0);
    }
  });
}

/* =========================================================================
 * 4. CONTROL BAR BUTTONS (FILM & SOUND) + RUNTIME SYNC
 * ========================================================================= */
function syncHoseBarButtons() {
  const filmBtn = document.getElementById('rhBtnFilm');
  if (filmBtn) {
    filmBtn.classList.toggle('is-active', state.filmOn);
    filmBtn.setAttribute('aria-pressed', String(state.filmOn));
    filmBtn.textContent = state.filmOn ? '🎞️ Phim cổ 1930s: Bật' : '🎞️ Phim cổ 1930s: Tắt';
  }
  const soundBtn = document.getElementById('rhBtnSound');
  if (soundBtn) {
    soundBtn.classList.toggle('is-active', state.soundOn);
    soundBtn.setAttribute('aria-pressed', String(state.soundOn));
    soundBtn.textContent = state.soundOn ? '🔊 Sound: Bật' : '🔇 Sound: Tắt';
  }
}

function applyHoseRuntimeState() {
  const active = isHoseThemeActive();
  document.body.dataset.rhFilm = state.filmOn ? 'on' : 'off';
  RubberHose.paused = !active;
  syncHoseBarButtons();
  syncFilmLoop();
  if (active) {
    requestAnimationFrame(() => fitVisibleHoseElements(document));
  }
}

function wireControlBarActions() {
  const bar = document.getElementById('auraClashControlBar');
  if (!bar || bar.dataset.rhWired) return;
  bar.dataset.rhWired = '1';
  bar.addEventListener('click', (ev) => {
    if (ev.target.closest('#rhBtnFilm')) {
      SunnyHose.setFilm(!state.filmOn);
      playFoley('click', state.filmOn);
      return;
    }
    if (ev.target.closest('#rhBtnSound')) {
      const nextSound = !state.soundOn;
      SunnyHose.setMuted(!nextSound);
      if (nextSound) playFoley('ding');
    }
  });
}

/* =========================================================================
 * 5. MOUNT & 2-WAY BIND ALL <hose-*> CHARACTERS ACROSS TABS 1, 2 & 3
 * ========================================================================= */
const TAB_LINES = {
  create: '“1 · Tạo & Dựng clip” — Đèn trường quay đã bật, chọn bài và B-roll thôi anh ơi!',
  timeline: '“2 · Timeline & Chỉnh sửa” — Kéo kèn Trombone thu phóng và cắt phim mượt như lụa!',
  srt: '“3 · Tạo SRT ElevenLabs” — Biệt đội hoạt hình sẵn sàng tách chữ chuẩn vùng an toàn TikTok!',
};

function wireMainTabs() {
  const shell = document.getElementById('acTabsShell');
  const modeBar = document.querySelector('#editorStudioMain .atelier-mode-bar');
  const nativeCreate = document.getElementById('modeTab_create');
  const nativeTimeline = document.getElementById('modeTab_timeline');
  const nativeSrt = document.getElementById('modeTab_srt');
  if (!modeBar || !nativeCreate || !nativeTimeline) return;
  if (document.getElementById('rhTabsSlot')) return;

  const slot = document.createElement('div');
  slot.id = 'rhTabsSlot';
  slot.className = 'rh-slot rh-tabs-stage';
  slot.innerHTML = `
    <hose-tabs id="rhMainTabs" label="Quy trình tạo và chỉnh sửa video">
      <option value="create" selected>1 · Tạo clip</option>
      <option value="timeline">2 · Timeline</option>
      <option value="srt">3 · Tạo SRT</option>
    </hose-tabs>
    <div class="rh-tabs-dialogue">
      <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap;">
        <span class="rh-tabs-dialogue-kicker">🎬 XƯỞNG HOẠT HÌNH SUNNY · 1930s INK &amp; CEL</span>
        <hose-rating id="rhStudioRating" value="5" label="Độ hứng khởi xưởng phim" style="width:132px;"></hose-rating>
      </div>
      <div class="rh-tabs-dialogue-line" id="rhMainTabsLine">${TAB_LINES.create}</div>
      <div class="rh-tabs-quick-pills" role="group" aria-label="Lối tắt chuyển nhanh 3 Tab">
        <button type="button" class="rh-tab-quick-pill is-active" data-rh-tab="create">🎬 1 · Tạo &amp; Dựng clip</button>
        <button type="button" class="rh-tab-quick-pill" data-rh-tab="timeline">✂️ 2 · Timeline &amp; Chỉnh sửa</button>
        <button type="button" class="rh-tab-quick-pill" data-rh-tab="srt">🎙️ 3 · Tạo SRT</button>
      </div>
    </div>
  `;
  if (shell) {
    shell.insertBefore(slot, modeBar);
  } else {
    modeBar.insertAdjacentElement('beforebegin', slot);
  }

  const hoseTabs = document.getElementById('rhMainTabs');
  const ratingEl = document.getElementById('rhStudioRating');
  let syncing = false;

  ratingEl?.addEventListener('change', () => {
    playFoley('pop');
    announceStudioLine(`Dàn sao hợp xướng chấm ${ratingEl.value}/5 sao cho thước phim hôm nay!`);
  });

  hoseTabs?.addEventListener('change', (ev) => {
    if (syncing) return;
    const mode = ev.detail?.value || (ev.detail?.index === 1 ? 'timeline' : ev.detail?.index === 2 ? 'srt' : 'create');
    playFoley('pop');
    announceStudioLine(TAB_LINES[mode] || TAB_LINES.create);
    window.SunnyModes?.switchMode?.(mode);
  });

  slot.addEventListener('click', (ev) => {
    const quick = ev.target.closest('[data-rh-tab]');
    if (!quick) return;
    const mode = quick.dataset.rhTab;
    playFoley('pop');
    announceStudioLine(TAB_LINES[mode] || TAB_LINES.create);
    window.SunnyModes?.switchMode?.(mode);
  });

  const syncFromNative = () => {
    const srtOn = nativeSrt?.getAttribute('aria-selected') === 'true';
    const tlOn = nativeTimeline.getAttribute('aria-selected') === 'true';
    const wantIdx = srtOn ? 2 : tlOn ? 1 : 0;
    const wantMode = srtOn ? 'srt' : tlOn ? 'timeline' : 'create';
    if (hoseTabs && hoseTabs.selected !== wantIdx) {
      syncing = true;
      try {
        hoseTabs.selected = wantIdx;
      } finally {
        syncing = false;
      }
    }
    slot.querySelectorAll('[data-rh-tab]').forEach((btn) => {
      btn.classList.toggle('is-active', btn.dataset.rhTab === wantMode);
    });
    requestAnimationFrame(() => fitVisibleHoseElements(document));
  };

  const obs = new MutationObserver(syncFromNative);
  obs.observe(nativeCreate, { attributes: true, attributeFilter: ['aria-selected'] });
  obs.observe(nativeTimeline, { attributes: true, attributeFilter: ['aria-selected'] });
  if (nativeSrt) obs.observe(nativeSrt, { attributes: true, attributeFilter: ['aria-selected'] });
  syncFromNative();
}

function escAttr(val) {
  return String(val ?? '').replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
  ));
}

function splitKeytermsList(raw) {
  return String(raw ?? '')
    .split(/[\r\n,;，；]+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

/**
 * Reusable 2-way binding helper for <hose-input> (Fountain-Pen character).
 * Hooks native instance .value/.disabled/.placeholder descriptors so programmatic
 * updates (applyProfileToForm, pickDraftFolder, sliders, reset buttons, tests)
 * sync into <hose-input> in O(1) without polling.
 */
function mountHoseTextField({
  nativeId,
  hoseId,
  slotId,
  label,
  placeholder = '',
  type = 'text',
  maxlength = '',
  sizeClass = 'rh-field-md',
  insertInto = null,
  insertAfter = null,
  toHose = null,
  fromHose = null,
  onEnter = null,
  onAfterSync = null,
  onAfterPush = null,
  extraSyncTargets = [],
}) {
  const nativeEl = document.getElementById(nativeId);
  if (!nativeEl || document.getElementById(slotId)) return null;

  const initPlaceholder = nativeEl.getAttribute('placeholder') || placeholder || '';
  const slot = document.createElement('div');
  slot.id = slotId;
  slot.className = `rh-slot rh-field-stage ${sizeClass}`;
  const maxAttr = maxlength ? ` maxlength="${escAttr(maxlength)}"` : '';
  slot.innerHTML = `<hose-input id="${escAttr(hoseId)}" type="${escAttr(type)}" label="${escAttr(label)}" placeholder="${escAttr(initPlaceholder)}"${maxAttr}></hose-input>`;

  if (insertInto) {
    insertInto.appendChild(slot);
  } else if (insertAfter) {
    insertAfter.insertAdjacentElement('afterend', slot);
  } else {
    nativeEl.insertAdjacentElement('afterend', slot);
  }

  const hoseEl = slot.querySelector(`#${hoseId}`);
  if (!hoseEl) return null;

  let lock = false;
  const getInnerInput = () => hoseEl.shadowRoot?.querySelector('input') || null;
  const isHoseFocused = () => {
    const inner = getInnerInput();
    return document.activeElement === hoseEl || (!!inner && hoseEl.shadowRoot?.activeElement === inner);
  };

  const syncFromNative = (force = false) => {
    const fs = nativeEl.closest('fieldset');
    const isDis = !!(nativeEl.disabled || (fs && fs.disabled));
    if (hoseEl.disabled !== isDis) {
      hoseEl.disabled = isDis;
    }
    slot.classList.toggle('is-disabled', isDis);

    const ph = nativeEl.placeholder || nativeEl.getAttribute('placeholder') || placeholder || '';
    if (ph && hoseEl.getAttribute('placeholder') !== ph) {
      hoseEl.setAttribute('placeholder', ph);
    }

    if (!lock && (force || !isHoseFocused())) {
      const rawVal = nativeEl.value ?? '';
      const want = toHose ? toHose(rawVal) : String(rawVal);
      if (hoseEl.value !== want) {
        lock = true;
        try {
          hoseEl.value = want;
        } finally {
          lock = false;
        }
      }
    }
    onAfterSync?.(nativeEl.value ?? '');
  };

  const pushToNative = () => {
    if (lock) return;
    lock = true;
    try {
      playFoley('pen');
      const curHoseVal = hoseEl.value ?? '';
      const nextNativeVal = fromHose ? fromHose(curHoseVal) : curHoseVal;
      if (nativeEl.value !== nextNativeVal) {
        nativeEl.value = nextNativeVal;
        nativeEl.dispatchEvent(new Event('input', { bubbles: true }));
      }
      onAfterPush?.(nextNativeVal, curHoseVal);
    } finally {
      lock = false;
    }
  };

  const commitChange = () => {
    pushToNative();
    nativeEl.dispatchEvent(new Event('change', { bubbles: true }));
    syncFromNative(true);
  };

  hoseEl.addEventListener('input', pushToNative);
  hoseEl.addEventListener('change', commitChange);

  const wireShadowInput = () => {
    const inner = getInnerInput();
    if (!inner || inner.dataset.rhBound) return;
    inner.dataset.rhBound = '1';
    inner.addEventListener('input', pushToNative);
    inner.addEventListener('change', commitChange);
    inner.addEventListener('blur', () => syncFromNative(true));
    if (typeof onEnter === 'function') {
      inner.addEventListener('keydown', (ev) => {
        if (ev.key === 'Enter') {
          ev.preventDefault();
          pushToNative();
          onEnter(hoseEl.value);
        }
      });
    }
  };
  wireShadowInput();
  requestAnimationFrame(wireShadowInput);

  // Intercept programmatic .value / .disabled / .placeholder mutations on nativeEl
  const proto =
    nativeEl instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  ['value', 'disabled', 'placeholder'].forEach((prop) => {
    const hookFlag = `__rhHooked_${prop}`;
    const desc = Object.getOwnPropertyDescriptor(proto, prop);
    if (desc?.get && desc?.set && !nativeEl[hookFlag]) {
      nativeEl[hookFlag] = true;
      Object.defineProperty(nativeEl, prop, {
        configurable: true,
        enumerable: desc.enumerable,
        get() {
          return desc.get.call(this);
        },
        set(v) {
          const prev = desc.get.call(this);
          desc.set.call(this, v);
          if (!lock && prev !== desc.get.call(this)) {
            syncFromNative(prop !== 'value');
          }
        },
      });
    }
  });

  nativeEl.addEventListener('input', () => syncFromNative(false));
  nativeEl.addEventListener('change', () => syncFromNative(true));
  new MutationObserver(() => syncFromNative(false)).observe(nativeEl, {
    attributes: true,
    attributeFilter: ['disabled', 'placeholder', 'value'],
  });
  const parentFieldset = nativeEl.closest('fieldset');
  if (parentFieldset) {
    new MutationObserver(() => syncFromNative(false)).observe(parentFieldset, {
      attributes: true,
      attributeFilter: ['disabled', 'hidden'],
    });
  }
  window.addEventListener('sunny:elstt-form-sync', () => syncFromNative(true));
  extraSyncTargets.forEach(({ el, event }) => {
    const target = typeof el === 'string' ? document.getElementById(el) : el;
    target?.addEventListener(event || 'input', () => requestAnimationFrame(() => syncFromNative(true)));
  });

  syncFromNative(true);
  return { slot, hoseEl, syncFromNative };
}

function renderProgressCardInner({ thermoId, labelId, ariaLabel, kickerText, initialText, compact = false }) {
  return `
    <div class="rh-thermo-stage ${compact ? 'rh-thermo-stage--compact' : ''}">
      <hose-progress id="${escAttr(thermoId)}" label="${escAttr(ariaLabel)}"></hose-progress>
    </div>
    <div class="rh-progress-copy">
      <span class="rh-progress-kicker">${escAttr(kickerText)}</span>
      <span class="rh-progress-label" id="${escAttr(labelId)}">${escAttr(initialText)}</span>
    </div>
  `;
}

const activeLoaders = {};

function createAsyncHoseLoader({
  key,
  slotId,
  thermoId,
  labelId,
  ariaLabel,
  kickerText = '🎬 XƯỞNG PHIM ĐANG TẢI',
  defaultText = 'Đang xử lý…',
  compact = true,
  mountSlot,
}) {
  let climbTimer = 0;
  let hideTimer = 0;
  let running = false;
  let frac = 0;

  const ensureMounted = () => {
    let slot = document.getElementById(slotId);
    if (!slot || !slot.isConnected) {
      slot = document.createElement('div');
      slot.id = slotId;
      slot.className = 'rh-slot rh-progress-card';
      slot.hidden = true;
      slot.innerHTML = renderProgressCardInner({
        thermoId,
        labelId,
        ariaLabel: ariaLabel || defaultText,
        kickerText,
        initialText: defaultText,
        compact,
      });
      const ok = mountSlot(slot);
      if (ok === false || !slot.isConnected) return null;
      slot.querySelector(`#${thermoId}`)?.addEventListener('hose:done', () => playFoley('phew'));
    }
    return slot;
  };

  const start = (text = defaultText) => {
    const slot = ensureMounted();
    if (!slot) return;
    clearTimeout(hideTimer);
    hideTimer = 0;
    const thermo = document.getElementById(thermoId);
    const lbl = document.getElementById(labelId);
    if (lbl && lbl.textContent !== (text || defaultText)) {
      lbl.textContent = text || defaultText;
    }
    if (slot.hidden) slot.hidden = false;
    if (!running) {
      running = true;
      frac = 0.16;
      thermo?.reset?.();
      thermo?.set?.(frac);
      requestAnimationFrame(() => thermo?.fit?.());
      clearInterval(climbTimer);
      climbTimer = setInterval(() => {
        if (!running) return;
        frac = Math.min(0.92, frac + (0.94 - frac) * 0.18);
        const t = document.getElementById(thermoId);
        t?.set?.(frac);
      }, 150);
    }
  };

  const finish = (doneText = '') => {
    clearInterval(climbTimer);
    climbTimer = 0;
    const slot = document.getElementById(slotId);
    if (!running || !slot || slot.hidden) {
      running = false;
      return;
    }
    running = false;
    const thermo = document.getElementById(thermoId);
    const lbl = document.getElementById(labelId);
    thermo?.set?.(1);
    if (lbl && doneText && lbl.textContent !== doneText) lbl.textContent = doneText;
    clearTimeout(hideTimer);
    hideTimer = setTimeout(() => {
      if (!running) {
        if (!slot.hidden) slot.hidden = true;
        thermo?.reset?.();
      }
    }, 520);
  };

  const hideImmediate = () => {
    clearInterval(climbTimer);
    clearTimeout(hideTimer);
    climbTimer = 0;
    hideTimer = 0;
    running = false;
    const slot = document.getElementById(slotId);
    const thermo = document.getElementById(thermoId);
    if (slot && !slot.hidden) slot.hidden = true;
    thermo?.reset?.();
  };

  const api = { start, finish, hideImmediate, ensureMounted, isRunning: () => running };
  if (key) activeLoaders[key] = api;
  return api;
}

function bindHoseSwitchPair({ slotContainer, hoseId, hoseTag, nativeId, captionText, foleyKind }) {
  const nativeChk = document.getElementById(nativeId);
  const hoseEl = slotContainer.querySelector(`#${hoseId}`);
  const cardEl = hoseEl?.closest('.rh-char-card');
  const capBtn = cardEl?.querySelector('.rh-char-caption-btn');
  if (!nativeChk || !hoseEl) return;

  let lock = false;
  const syncVisual = () => {
    const isChecked = !!nativeChk.checked;
    const isDis = !!nativeChk.disabled;
    cardEl?.classList.toggle('is-on', isChecked);
    hoseEl.disabled = isDis;
    if (capBtn) capBtn.disabled = isDis;
    if (!!hoseEl.checked !== isChecked) {
      lock = true;
      try {
        hoseEl.checked = isChecked;
      } finally {
        lock = false;
      }
    }
  };

  const pushToNative = (want) => {
    if (lock || nativeChk.disabled) return;
    lock = true;
    try {
      if (!!hoseEl.checked !== want) {
        if (typeof hoseEl.set === 'function') hoseEl.set(want, false);
        else hoseEl.checked = want;
      }
      if (nativeChk.checked !== want) {
        nativeChk.checked = want;
        nativeChk.dispatchEvent(new Event('change', { bubbles: true }));
      }
      cardEl?.classList.toggle('is-on', want);
      playFoley(foleyKind, want);
      announceStudioLine(`${captionText}: ${want ? 'ĐÃ BẬT!' : 'ĐÃ TẮT!'}`);
    } finally {
      lock = false;
    }
  };

  hoseEl.addEventListener('change', () => pushToNative(!!hoseEl.checked));
  capBtn?.addEventListener('click', () => pushToNative(!nativeChk.checked));
  nativeChk.addEventListener('change', () => {
    if (!lock) syncVisual();
  });
  new MutationObserver(syncVisual).observe(nativeChk, {
    attributes: true,
    attributeFilter: ['disabled', 'checked'],
  });
  syncVisual();
  void hoseTag;
}

function wireTab1Controls() {
  // 1) Step 1 Title <hose-input> + <hose-tooltip>
  const titleInput = document.getElementById('srcTitleInput');
  if (titleInput && !document.getElementById('rhTitleInputSlot')) {
    const slot = document.createElement('div');
    slot.id = 'rhTitleInputSlot';
    slot.className = 'rh-slot rh-input-row';
    slot.innerHTML = `
      <hose-input id="rhTitleInput" label="Tiêu đề video" placeholder="Nhập tiêu đề video…"></hose-input>
      <hose-tooltip id="rhTitleTooltip" text="Đặt tên nháp CapCut!" label="Mẹo đặt tiêu đề">?</hose-tooltip>
    `;
    titleInput.insertAdjacentElement('afterend', slot);

    const rhInp = document.getElementById('rhTitleInput');
    const rhTip = document.getElementById('rhTitleTooltip');
    if (rhInp) {
      rhInp.value = titleInput.value || '';
      const pushTitleToNative = () => {
        playFoley('pen');
        if (titleInput.value !== rhInp.value) {
          titleInput.value = rhInp.value;
          titleInput.dispatchEvent(new Event('input', { bubbles: true }));
        }
      };
      rhInp.addEventListener('input', pushTitleToNative);
      rhInp.shadowRoot?.querySelector('input')?.addEventListener('input', pushTitleToNative);
      rhInp.addEventListener('change', () => {
        titleInput.dispatchEvent(new Event('change', { bubbles: true }));
      });
      rhInp.shadowRoot?.querySelector('input')?.addEventListener('keydown', (ev) => {
        if (ev.key === 'Enter') {
          window.SunnyScriptSource?.submitSingle?.();
        }
      });
      const syncTitleFromNative = () => {
        if (rhInp.value !== (titleInput.value || '')) {
          rhInp.value = titleInput.value || '';
        }
      };
      titleInput.addEventListener('input', syncTitleFromNative);
      document.getElementById('m2ScriptListBox')?.addEventListener('click', () => {
        requestAnimationFrame(syncTitleFromNative);
      });
    }
    rhTip?.addEventListener('hose:open', () => playFoley('tweet'));
  }

  // 2) Step 1 Mode <hose-radio>
  const audioBtn = document.getElementById('srcModeBtn_audio');
  const talkBtn = document.getElementById('srcModeBtn_talking');
  const segGroup = audioBtn?.closest('.mode-seg-group');
  if (segGroup && !document.getElementById('rhModeRadioSlot')) {
    const slot = document.createElement('div');
    slot.id = 'rhModeRadioSlot';
    slot.className = 'rh-slot rh-radio-slot';
    slot.innerHTML = `
      <hose-radio id="rhModeRadio" label="Kiểu dựng video">
        <option value="audio_full_broll" selected>Audio + B-roll</option>
        <option value="talking_head_broll">Người nói + B-roll</option>
      </hose-radio>
    `;
    segGroup.insertAdjacentElement('afterend', slot);

    const radio = document.getElementById('rhModeRadio');
    if (radio) {
      let syncing = false;
      radio.addEventListener('change', () => {
        if (syncing) return;
        const mode = radio.value === 'talking_head_broll' ? 'talking_head_broll' : 'audio_full_broll';
        playFoley('pop');
        announceStudioLine(
          mode === 'talking_head_broll'
            ? 'Đã chọn kiểu “Người nói + B-roll” — giữ hình MC xen cảnh sản phẩm!'
            : 'Đã chọn kiểu “Audio + B-roll” — phủ 100% cảnh quay sản phẩm!'
        );
        window.SunnyScriptSource?.setSingleMode?.(mode, true);
      });
      const syncRadio = () => {
        const want = talkBtn?.classList.contains('is-active') ? 'talking_head_broll' : 'audio_full_broll';
        if (radio.value !== want) {
          syncing = true;
          try {
            radio.value = want;
          } finally {
            syncing = false;
          }
        }
      };
      const obs = new MutationObserver(syncRadio);
      if (audioBtn) obs.observe(audioBtn, { attributes: true, attributeFilter: ['class'] });
      if (talkBtn) obs.observe(talkBtn, { attributes: true, attributeFilter: ['class'] });
      syncRadio();
    }
  }

  // 3) Step 3 Lightbulb <hose-toggle> Trio + Red Dome <hose-button> Action Plaque
  const inlineToggles = document.querySelector('.mode-toggles-inline');
  if (inlineToggles && !document.getElementById('rhStep3TogglesSlot')) {
    const pairs = [
      { hoseId: 'rhTogTrim', nativeId: 'm2SmartTrimChk', label: '🔇 Cắt khoảng lặng' },
      { hoseId: 'rhTogVoice', nativeId: 'm2VoiceLayersChk', label: '🎙️ Giọng 2 lớp' },
      { hoseId: 'rhTogCap', nativeId: 'm2HighlightCapChk', label: '💬 Phụ đề nổi bật' },
    ];
    const slot = document.createElement('div');
    slot.id = 'rhStep3TogglesSlot';
    slot.className = 'rh-slot rh-char-grid-3';
    slot.innerHTML = pairs
      .map((p) => {
        const chk = document.getElementById(p.nativeId);
        return `
          <div class="rh-char-card ${chk?.checked ? 'is-on' : ''}">
            <hose-toggle id="${p.hoseId}" label="${p.label}" ${chk?.checked ? 'checked' : ''}></hose-toggle>
            <button type="button" class="rh-char-caption-btn">${p.label}</button>
          </div>
        `;
      })
      .join('');
    inlineToggles.insertAdjacentElement('afterend', slot);
    pairs.forEach((p) =>
      bindHoseSwitchPair({
        slotContainer: slot,
        hoseId: p.hoseId,
        hoseTag: 'hose-toggle',
        nativeId: p.nativeId,
        captionText: p.label,
        foleyKind: 'click',
      })
    );
  }

  const buildBtnNative = document.querySelector('[onclick*="buildSingleAudioModeDraft"]');
  const actionWrap = buildBtnNative?.closest('.mode-primary-actions');
  if (actionWrap && !document.getElementById('rhStep3ActionDeck')) {
    const slot = document.createElement('div');
    slot.id = 'rhStep3ActionDeck';
    slot.className = 'rh-slot';
    slot.innerHTML = `
      <div class="rh-action-plaque" id="rhBuildPlaque">
        <hose-button id="rhBuildMainBtn">Tự dựng 8 bước & Mở Timeline</hose-button>
        <div class="rh-action-plaque-copy">
          <button type="button" class="rh-action-plaque-cta" id="rhBuildMainCta">🚀 Tự dựng 8 bước &amp; Mở Timeline →</button>
          <span class="rh-action-plaque-sub">Bấm chú nút đỏ hoặc bảng hiệu để vung nắm đấm dựng phim!</span>
        </div>
      </div>
    `;
    actionWrap.insertAdjacentElement('afterend', slot);

    const hoseBtn = document.getElementById('rhBuildMainBtn');
    const ctaBtn = document.getElementById('rhBuildMainCta');
    hoseBtn?.addEventListener('click', () => {
      playFoley('bop');
      announceStudioLine('BOP! Đã phát lệnh Tự dựng 8 bước — máy quay đang chạy hết tốc lực!');
      window.SunnyModes?.buildSingleAudioModeDraft?.();
    });
    ctaBtn?.addEventListener('click', () => {
      hoseBtn?.impact?.(0.28);
      playFoley('bop');
      announceStudioLine('BOP! Đã phát lệnh Tự dựng 8 bước — máy quay đang chạy hết tốc lực!');
      window.SunnyModes?.buildSingleAudioModeDraft?.();
    });
  }
}

function wireProgressThermometers() {
  // 1) Step 2 B-roll Upload Progress (#sourceWorkspaceRoot) — Event + DOM Observer
  const ensureStep2Thermo = () => {
    const swRoot = document.getElementById('sourceWorkspaceRoot');
    const swProg = swRoot?.querySelector('.sw-progress');
    if (!swProg) return null;
    let slot = document.getElementById('rhStep2ProgressSlot');
    if (!slot || !slot.isConnected) {
      slot = document.createElement('div');
      slot.id = 'rhStep2ProgressSlot';
      slot.className = 'rh-slot rh-progress-card';
      slot.hidden = true;
      slot.innerHTML = renderProgressCardInner({
        thermoId: 'rhStep2Progress',
        labelId: 'rhStep2ProgressLabel',
        ariaLabel: 'Tiến độ lưu B-roll lên NAS',
        kickerText: '📦 TẢI & ĐỒNG BỘ B-ROLL NAS',
        initialText: 'Đang chuẩn bị B-roll…',
      });
      swProg.insertAdjacentElement('afterend', slot);
      slot.querySelector('#rhStep2Progress')?.addEventListener('hose:done', () => playFoley('phew'));
    }
    return slot;
  };

  const isOnlyRhMutation = (mutations) =>
    Array.isArray(mutations) &&
    mutations.length > 0 &&
    mutations.every((m) => m.target instanceof Element && !!m.target.closest('.rh-slot'));

  const syncStep2FromDom = () => {
    const swRoot = document.getElementById('sourceWorkspaceRoot');
    const slot = ensureStep2Thermo();
    if (!swRoot || !slot) return;
    const span = swRoot.querySelector('[data-sw-progress]');
    const stEl = swRoot.querySelector('[data-sw-status]');
    const rawPct = span ? Number(span.dataset.pct) || parseFloat(span.style.width) || 0 : 0;
    const pct = Math.max(0, Math.min(100, Math.round(rawPct)));
    const wantHidden = !(pct > 0);
    if (slot.hidden !== wantHidden) slot.hidden = wantHidden;
    const thermo = document.getElementById('rhStep2Progress');
    const lbl = document.getElementById('rhStep2ProgressLabel');
    if (pct > 0) {
      thermo?.set?.(pct / 100);
      const nextTxt = `${stEl?.textContent?.trim() || 'Đang tải B-roll lên NAS…'} (${pct}%)`;
      if (lbl && lbl.textContent !== nextTxt) lbl.textContent = nextTxt;
      requestAnimationFrame(() => thermo?.fit?.());
    } else {
      thermo?.reset?.();
    }
  };

  const swRootHost = document.getElementById('sourceWorkspaceRoot');
  if (swRootHost) {
    new MutationObserver((muts) => {
      if (!isOnlyRhMutation(muts)) syncStep2FromDom();
    }).observe(swRootHost, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ['style', 'data-pct'],
    });
    syncStep2FromDom();
  }

  window.addEventListener('sunny:sw-progress', (ev) => {
    const slot = ensureStep2Thermo();
    if (!slot) return;
    const pct = Math.max(0, Math.min(100, Math.round(Number(ev.detail?.progress) || 0)));
    const wantHidden = !(pct > 0);
    if (slot.hidden !== wantHidden) slot.hidden = wantHidden;
    const thermo = document.getElementById('rhStep2Progress');
    const lbl = document.getElementById('rhStep2ProgressLabel');
    if (pct > 0) {
      thermo?.set?.(pct / 100);
      const nextTxt = `${ev.detail?.text || 'Đang tải video lên NAS…'} (${pct}%)`;
      if (lbl && lbl.textContent !== nextTxt) lbl.textContent = nextTxt;
      requestAnimationFrame(() => thermo?.fit?.());
    } else {
      thermo?.reset?.();
    }
  });

  // 2) Workflow 8-Step Build Progress (#workflowTaskPanel)
  const syncWorkflowThermo = (detail = null) => {
    const hostPanel = document.getElementById('workflowTaskPanel');
    const progWrap = hostPanel?.querySelector('.wf-progress-wrap');
    const nativeProg = progWrap?.querySelector('progress.workflow-progress');
    if (!progWrap || !nativeProg) return;
    let slot = document.getElementById('rhWorkflowProgressSlot');
    if (!slot || !slot.isConnected || !progWrap.contains(slot)) {
      slot = document.createElement('div');
      slot.id = 'rhWorkflowProgressSlot';
      slot.className = 'rh-slot rh-progress-card';
      slot.innerHTML = renderProgressCardInner({
        thermoId: 'rhWorkflowProgress',
        labelId: 'rhWorkflowProgressLabel',
        ariaLabel: 'Tiến độ dựng video 8 bước',
        kickerText: '🎞️ TỰ DỰNG VIDEO 8 BƯỚC',
        initialText: 'Đang dựng…',
      });
      nativeProg.insertAdjacentElement('afterend', slot);
      slot.querySelector('#rhWorkflowProgress')?.addEventListener('hose:done', () => playFoley('phew'));
    }
    const maxVal = Math.max(1, Number(nativeProg.max || 100));
    const domPct = Math.round((Math.max(0, Number(nativeProg.value || 0)) / maxVal) * 100);
    const pct = detail?.pct !== undefined ? Math.max(0, Math.min(100, Math.round(detail.pct))) : domPct;
    const stage = detail?.stageLabel || nativeProg.dataset.stageLabel || 'Đang xử lý';
    const thermo = document.getElementById('rhWorkflowProgress');
    const lbl = document.getElementById('rhWorkflowProgressLabel');
    thermo?.set?.(pct / 100);
    if (lbl) lbl.textContent = `${stage} · ${pct}%`;
    requestAnimationFrame(() => thermo?.fit?.());
  };

  const wfPanel = document.getElementById('workflowTaskPanel');
  if (wfPanel) {
    new MutationObserver(() => syncWorkflowThermo(null)).observe(wfPanel, { childList: true, attributes: true });
    syncWorkflowThermo(null);
  }
  window.addEventListener('sunny:workflow-progress', (ev) => {
    if (ev.detail?.active !== false) syncWorkflowThermo(ev.detail);
  });

  // 3) Tab 1 Vibi AI TTS Voice Generation Progress (#srcVibiProgressWrap)
  const vibiWrap = document.getElementById('srcVibiProgressWrap');
  const vibiBar = document.getElementById('srcVibiProgressBar');
  const vibiNativeLbl = document.getElementById('srcVibiProgressLabel');
  if (vibiWrap && vibiBar && !document.getElementById('rhVibiProgressSlot')) {
    const vSlot = document.createElement('div');
    vSlot.id = 'rhVibiProgressSlot';
    vSlot.className = 'rh-slot rh-progress-card';
    vSlot.innerHTML = renderProgressCardInner({
      thermoId: 'rhVibiProgress',
      labelId: 'rhVibiProgressLabel',
      ariaLabel: 'Tiến độ tạo giọng đọc AI Vibi',
      kickerText: '🎙️ TẠO GIỌNG ĐỌC AI VIBI',
      initialText: 'Đang chuẩn bị tạo giọng đọc…',
      compact: true,
    });
    vibiBar.insertAdjacentElement('afterend', vSlot);
    vSlot.querySelector('#rhVibiProgress')?.addEventListener('hose:done', () => playFoley('phew'));

    const syncVibiDom = (detail = null) => {
      const thermo = document.getElementById('rhVibiProgress');
      const lbl = document.getElementById('rhVibiProgressLabel');
      const hidden = detail ? detail.active === false : (vibiWrap.hidden || vibiWrap.style.display === 'none');
      if (hidden) {
        if (!vSlot.hidden) vSlot.hidden = true;
        thermo?.reset?.();
        return;
      }
      if (vSlot.hidden) vSlot.hidden = false;
      const domPct = Math.round(Number(vibiBar.value || 0));
      const pct = detail?.pct !== undefined ? Math.max(0, Math.min(100, Math.round(Number(detail.pct) || 0))) : domPct;
      const text = detail?.text || vibiNativeLbl?.textContent?.trim() || `Đang tạo giọng đọc · ${pct}%`;
      thermo?.set?.(pct / 100);
      const nextTxt = text.includes('%') ? text : `${text} (${pct}%)`;
      if (lbl && lbl.textContent !== nextTxt) lbl.textContent = nextTxt;
      requestAnimationFrame(() => thermo?.fit?.());
    };

    new MutationObserver((muts) => {
      if (!isOnlyRhMutation(muts)) syncVibiDom(null);
    }).observe(vibiWrap, {
      attributes: true,
      subtree: true,
      childList: true,
      attributeFilter: ['style', 'hidden', 'value'],
    });
    window.addEventListener('sunny:vibi-progress', (ev) => syncVibiDom(ev.detail || { active: false }));
    syncVibiDom(null);
  }

  // 4) Tab 1 Smart Folder Intake Analysis Progress (#folderIntakePanel)
  const fiPanel = document.getElementById('folderIntakePanel');
  const syncFolderIntakeThermo = (detail = null) => {
    const box = document.querySelector('#folderIntakePanel .fi-progress-box');
    const nativeProg = box?.querySelector('progress.workflow-progress');
    if (!box || !nativeProg) return;
    let slot = document.getElementById('rhFolderIntakeProgressSlot');
    if (!slot || !slot.isConnected || !box.contains(slot)) {
      slot = document.createElement('div');
      slot.id = 'rhFolderIntakeProgressSlot';
      slot.className = 'rh-slot rh-progress-card';
      slot.innerHTML = renderProgressCardInner({
        thermoId: 'rhFolderIntakeProgress',
        labelId: 'rhFolderIntakeProgressLabel',
        ariaLabel: 'Tiến độ quét và phân tích thư mục',
        kickerText: '📂 QUÉT & PHÂN LOẠI THƯ MỤC',
        initialText: 'Đang phân tích thư mục…',
        compact: true,
      });
      nativeProg.insertAdjacentElement('afterend', slot);
      slot.querySelector('#rhFolderIntakeProgress')?.addEventListener('hose:done', () => playFoley('phew'));
    }
    const domPct = Math.max(0, Math.min(100, Math.round(Number(nativeProg.value || 0))));
    const pct = detail?.pct !== undefined ? Math.max(0, Math.min(100, Math.round(Number(detail.pct) || 0))) : domPct;
    const phase = detail?.phase || box.querySelector('[data-fi-phase]')?.textContent?.trim() || 'Đang phân tích…';
    const thermo = document.getElementById('rhFolderIntakeProgress');
    const lbl = document.getElementById('rhFolderIntakeProgressLabel');
    thermo?.set?.(pct / 100);
    if (lbl) lbl.textContent = pct >= 100 ? '✓ Hoàn tất phân tích · 100%' : `${phase} · ${pct}%`;
    requestAnimationFrame(() => thermo?.fit?.());
  };
  if (fiPanel) {
    new MutationObserver(() => syncFolderIntakeThermo(null)).observe(fiPanel, { childList: true, attributes: true });
    syncFolderIntakeThermo(null);
  }
  window.addEventListener('sunny:folder-intake-progress', (ev) => {
    if (ev.detail?.active !== false) syncFolderIntakeThermo(ev.detail);
  });

  // 5) Tab 1 Step 1 Save Script / Audio to NAS Async Loader (#btnSaveSingleNas / #btnSubmitBatchNas)
  const step1SaveLoader = createAsyncHoseLoader({
    key: 'step1Save',
    slotId: 'rhStep1SaveLoaderSlot',
    thermoId: 'rhStep1SaveProgress',
    labelId: 'rhStep1SaveProgressLabel',
    ariaLabel: 'Đang lưu kịch bản và giọng đọc lên NAS',
    kickerText: '💾 ĐANG LƯU KỊCH BẢN & AUDIO LÊN NAS',
    defaultText: 'Đang tải dữ liệu lên NAS…',
    mountSlot(slot) {
      const singleBtn = document.getElementById('btnSaveSingleNas');
      const host = singleBtn?.parentElement || document.getElementById('btnSubmitBatchNas')?.parentElement;
      if (!host) return false;
      host.insertAdjacentElement('afterend', slot);
      return true;
    },
  });
  const syncStep1SaveBtns = () => {
    const b1 = document.getElementById('btnSaveSingleNas');
    const b2 = document.getElementById('btnSubmitBatchNas');
    const busyBtn = [b1, b2].find((b) => b && (b.disabled && /⏳|đang lưu|đang tải/i.test(b.textContent || '')));
    if (busyBtn) {
      step1SaveLoader.start((busyBtn.textContent || '').replace(/^⏳\s*/, '').trim() || 'Đang lưu lên NAS…');
    } else if (step1SaveLoader.isRunning()) {
      step1SaveLoader.finish('✓ Đã lưu lên NAS hoàn tất!');
    }
  };
  ['btnSaveSingleNas', 'btnSubmitBatchNas'].forEach((id) => {
    const btn = document.getElementById(id);
    if (btn) {
      new MutationObserver(syncStep1SaveBtns).observe(btn, {
        attributes: true,
        childList: true,
        characterData: true,
        subtree: true,
      });
    }
  });

  // 6) Global PC Transfer Package Loader (#workflowTransfer) & Workstation Active Task (#wsTasks)
  const wfTransfer = document.getElementById('workflowTransfer');
  const wfTransferStatus = document.getElementById('workflowTransferStatus');
  if (wfTransfer) {
    const transferLoader = createAsyncHoseLoader({
      key: 'transfer',
      slotId: 'rhTransferProgressSlot',
      thermoId: 'rhTransferProgress',
      labelId: 'rhTransferProgressLabel',
      ariaLabel: 'Đang truyền gói dự án với PC',
      kickerText: '📡 ĐỒNG BỘ GÓI DỰ ÁN PC',
      defaultText: 'Đang truyền gói dữ liệu…',
      mountSlot(slot) {
        wfTransfer.insertAdjacentElement('afterbegin', slot);
        return true;
      },
    });
    const syncTransfer = () => {
      if (!wfTransfer.hidden) {
        transferLoader.start(wfTransferStatus?.textContent?.trim() || 'Đang nhận bản sửa từ PC…');
      } else if (transferLoader.isRunning()) {
        transferLoader.hideImmediate();
      }
    };
    new MutationObserver((muts) => {
      if (!isOnlyRhMutation(muts)) syncTransfer();
    }).observe(wfTransfer, {
      attributes: true,
      childList: true,
      subtree: true,
      attributeFilter: ['hidden'],
    });
    syncTransfer();
  }

  const wsTasksHost = document.getElementById('wsTasks');
  if (wsTasksHost) {
    const wsTaskLoader = createAsyncHoseLoader({
      key: 'wsTask',
      slotId: 'rhWsTaskLoaderSlot',
      thermoId: 'rhWsTaskProgress',
      labelId: 'rhWsTaskProgressLabel',
      ariaLabel: 'Tiến độ tác vụ máy trạm',
      kickerText: '🖥️ MÁY TRẠM ĐANG XỬ LÝ',
      defaultText: 'Máy trạm đang chạy tác vụ…',
      mountSlot(slot) {
        wsTasksHost.insertAdjacentElement('afterbegin', slot);
        return true;
      },
    });
    const syncWsTasks = () => {
      const runningEl = wsTasksHost.querySelector(
        '[data-state="running"], [data-status="running"], .is-running, .ws-task-running'
      );
      const cloneTxt = Array.from(wsTasksHost.children)
        .filter((el) => !el.classList.contains('rh-slot'))
        .map((el) => el.textContent || '')
        .join(' ');
      const hasRunning = !!runningEl || /đang chạy|running|đang dựng/i.test(cloneTxt);
      if (!wsTasksHost.hidden && hasRunning) {
        wsTaskLoader.start('Máy trạm đang thực thi tác vụ dựng phim…');
      } else if (wsTaskLoader.isRunning()) {
        wsTaskLoader.finish('✓ Tác vụ máy trạm đã xong!');
      }
    };
    new MutationObserver((muts) => {
      if (!isOnlyRhMutation(muts)) syncWsTasks();
    }).observe(wsTasksHost, {
      attributes: true,
      childList: true,
      subtree: true,
    });
    syncWsTasks();
  }
}

function wireTab2Timeline() {
  const zoomInp = document.getElementById('ccWbZoomSlider');
  const zoomWrap = zoomInp?.closest('.cc-wb-zoom-wrap');
  if (!zoomInp || !zoomWrap || document.getElementById('rhTimelineZoomSliderSlot')) return;

  const slot = document.createElement('div');
  slot.id = 'rhTimelineZoomSliderSlot';
  slot.className = 'rh-slot rh-zoom-slot';
  slot.innerHTML = `
    <span class="rh-zoom-lbl">🎺 Thu phóng</span>
    <hose-slider id="rhZoomSlider" min="12" max="90" step="2" value="${Number(zoomInp.value) || 26}" label="Thu phóng Timeline"></hose-slider>
  `;
  zoomWrap.insertAdjacentElement('afterend', slot);

  const slider = document.getElementById('rhZoomSlider');
  if (!slider) return;
  let syncing = false;
  const pushPps = (rawVal) => {
    if (syncing) return;
    const pps = Math.max(12, Math.min(90, Math.round(Number(rawVal) || 26)));
    syncing = true;
    try {
      zoomInp.value = String(pps);
      window.SunnyEmbeddedTimeline?.setPps?.(pps);
      playFoley('toot', (pps - 12) / (90 - 12));
    } finally {
      syncing = false;
    }
  };
  slider.addEventListener('input', () => pushPps(slider.value));
  slider.addEventListener('change', () => pushPps(slider.value));
  zoomInp.addEventListener('input', () => {
    if (syncing) return;
    syncing = true;
    try {
      slider.value = Number(zoomInp.value) || 26;
    } finally {
      syncing = false;
    }
  });
}

function wireTab3Srt() {
  const ws = document.getElementById('elevenLabsSttWorkspace');
  if (!ws) return;

  // 1) Bluebird <hose-tooltip> beside API Credit Pill
  const refreshBtn = document.getElementById('elsttRefreshQuotaBtn');
  if (refreshBtn && !document.getElementById('rhCreditTooltipSlot')) {
    const tipSlot = document.createElement('span');
    tipSlot.id = 'rhCreditTooltipSlot';
    tipSlot.className = 'rh-slot rh-credit-tooltip-slot';
    tipSlot.innerHTML = `<hose-tooltip id="rhCreditTooltip" text="Số điểm ElevenLabs!" label="Giải thích điểm API">?</hose-tooltip>`;
    refreshBtn.insertAdjacentElement('afterend', tipSlot);
    document.getElementById('rhCreditTooltip')?.addEventListener('hose:open', () => playFoley('tweet'));
  }

  // 2) ALL Tab 3 Fountain-Pen <hose-input> Text Entry Fields
  mountHoseTextField({
    nativeId: 'elsttProfileName',
    hoseId: 'rhProfileNameInput',
    slotId: 'rhProfileNameSlot',
    label: 'Tên Profile ElevenLabs',
    placeholder: 'Tên profile...',
    sizeClass: 'rh-field-md',
    onEnter: () => window.SunnyElevenLabsStt?.saveProfile?.(false),
  });

  mountHoseTextField({
    nativeId: 'elsttApiKeyInput',
    hoseId: 'rhApiKeyInput',
    slotId: 'rhApiKeySlot',
    label: 'Khóa API ElevenLabs',
    placeholder: 'Khóa API (sk_...)',
    type: 'password',
    sizeClass: 'rh-field-md',
    onEnter: () => window.SunnyElevenLabsStt?.saveKey?.(),
  });

  document.getElementById('elsttCapCutPcScanBtn')?.addEventListener('click', () => {
    playFoley('bop');
    announceStudioLine('BOP! Đang tự động rà soát danh sách dự án CapCut PC chỉ với 1 click!');
  });

  mountHoseTextField({
    nativeId: 'elsttLangInput',
    hoseId: 'rhLangInput',
    slotId: 'rhLangSlot',
    label: 'Ngôn ngữ chính',
    placeholder: 'vi (trống = tự động)',
    sizeClass: 'rh-field-md',
    extraSyncTargets: [{ el: 'elsttModelSel', event: 'change' }],
  });

  mountHoseTextField({
    nativeId: 'elsttSecondaryLangs',
    hoseId: 'rhSecondaryLangsInput',
    slotId: 'rhSecondaryLangsSlot',
    label: 'Ngôn ngữ phụ (v3)',
    placeholder: 'VD: en, zh',
    sizeClass: 'rh-field-md',
    extraSyncTargets: [{ el: 'elsttModelSel', event: 'change' }],
  });

  // Priority Keyterms: Fountain-Pen <hose-input> + Live Interactive Tag Tray
  const keytermsTa = document.getElementById('elsttKeytermsInput');
  if (keytermsTa && !document.getElementById('rhKeytermsDeck')) {
    const deck = document.createElement('div');
    deck.id = 'rhKeytermsDeck';
    deck.className = 'rh-slot rh-keyterms-deck';
    const chipsBox = document.createElement('div');
    chipsBox.id = 'rhKeytermsChips';
    chipsBox.className = 'rh-keyterms-chips';
    keytermsTa.insertAdjacentElement('afterend', deck);

    const renderKeytermChips = (rawVal) => {
      const terms = splitKeytermsList(rawVal);
      if (!terms.length) {
        chipsBox.innerHTML = `<span class="rh-keyterms-empty">✨ Gõ tên SP / từ khóa (cách bằng dấu phẩy) để ưu tiên nhận diện chính xác</span>`;
        return;
      }
      chipsBox.innerHTML = terms
        .map(
          (t, idx) =>
            `<span class="rh-keyterm-chip"><span>${escAttr(t)}</span><button type="button" data-rh-rm-term="${idx}" aria-label="Xóa từ khóa ${escAttr(t)}">×</button></span>`
        )
        .join('');
    };

    const ktBinding = mountHoseTextField({
      nativeId: 'elsttKeytermsInput',
      hoseId: 'rhKeytermsInput',
      slotId: 'rhKeytermsSlot',
      label: 'Từ khóa ưu tiên',
      placeholder: 'VD: Sunny Gems, vàng 18K…',
      sizeClass: 'rh-field-lg',
      insertInto: deck,
      toHose: (v) => splitKeytermsList(v).join(', '),
      fromHose: (v) => splitKeytermsList(v).join('\n'),
      onAfterSync: renderKeytermChips,
      onAfterPush: renderKeytermChips,
    });
    deck.appendChild(chipsBox);
    renderKeytermChips(keytermsTa.value || '');

    chipsBox.addEventListener('click', (ev) => {
      const rmBtn = ev.target.closest('[data-rh-rm-term]');
      if (!rmBtn) return;
      const idx = Number(rmBtn.dataset.rhRmTerm);
      const terms = splitKeytermsList(keytermsTa.value);
      if (idx >= 0 && idx < terms.length) {
        terms.splice(idx, 1);
        keytermsTa.value = terms.join('\n');
        keytermsTa.dispatchEvent(new Event('input', { bubbles: true }));
        ktBinding?.syncFromNative?.(true);
        playFoley('pop');
      }
    });
  }

  mountHoseTextField({
    nativeId: 'elsttNumSpeakers',
    hoseId: 'rhNumSpeakersInput',
    slotId: 'rhNumSpeakersSlot',
    label: 'Số người nói (1–32)',
    placeholder: 'Trống = tự động (1–32)',
    sizeClass: 'rh-field-md',
    extraSyncTargets: [{ el: 'elsttModelSel', event: 'change' }],
  });

  mountHoseTextField({
    nativeId: 'elsttStyleSize',
    hoseId: 'rhStyleSizeInput',
    slotId: 'rhStyleSizeSlot',
    label: 'Cỡ chữ phụ đề CapCut',
    placeholder: '8',
    sizeClass: 'rh-field-sm',
  });

  mountHoseTextField({
    nativeId: 'elsttStyleBorderWidth',
    hoseId: 'rhStyleBorderWidthInput',
    slotId: 'rhStyleBorderWidthSlot',
    label: 'Độ dày viền chữ',
    placeholder: '12',
    sizeClass: 'rh-field-sm',
  });

  mountHoseTextField({
    nativeId: 'elsttShadowColorHex',
    hoseId: 'rhShadowHexInput',
    slotId: 'rhShadowHexSlot',
    label: 'Mã màu bóng (#HEX)',
    placeholder: '#000000',
    maxlength: '7',
    sizeClass: 'rh-field-sm',
    extraSyncTargets: [
      { el: 'elsttShadowColorPicker', event: 'input' },
      { el: 'elsttShadowResetBtn', event: 'click' },
      { el: 'elsttShadowEnabled', event: 'change' },
    ],
  });

  [
    {
      nativeId: 'elsttShadowOpacity',
      rangeId: 'elsttShadowOpacityRange',
      hoseId: 'rhShadowOpacityInput',
      slotId: 'rhShadowOpacitySlot',
      label: 'Độ mờ bóng (%)',
      placeholder: '100',
    },
    {
      nativeId: 'elsttShadowBlur',
      rangeId: 'elsttShadowBlurRange',
      hoseId: 'rhShadowBlurInput',
      slotId: 'rhShadowBlurSlot',
      label: 'Độ nhòe bóng (Blur)',
      placeholder: '15',
    },
    {
      nativeId: 'elsttShadowDistance',
      rangeId: 'elsttShadowDistanceRange',
      hoseId: 'rhShadowDistanceInput',
      slotId: 'rhShadowDistanceSlot',
      label: 'Khoảng cách bóng',
      placeholder: '5',
    },
    {
      nativeId: 'elsttShadowAngle',
      rangeId: 'elsttShadowAngleRange',
      hoseId: 'rhShadowAngleInput',
      slotId: 'rhShadowAngleSlot',
      label: 'Góc đổ bóng (°)',
      placeholder: '-45',
    },
  ].forEach((sp) => {
    mountHoseTextField({
      nativeId: sp.nativeId,
      hoseId: sp.hoseId,
      slotId: sp.slotId,
      label: sp.label,
      placeholder: sp.placeholder,
      sizeClass: 'rh-field-xs',
      extraSyncTargets: [
        { el: sp.rangeId, event: 'input' },
        { el: 'elsttShadowResetBtn', event: 'click' },
        { el: 'elsttShadowEnabled', event: 'change' },
      ],
    });
  });

  // Card 4 Timeline & SRT: Active Cue Fountain-Pen Quick Editor (#rhActiveCueBar)
  const cueListEl = document.getElementById('elsttCueList');
  if (cueListEl && !document.getElementById('rhActiveCueBar')) {
    const bar = document.createElement('div');
    bar.id = 'rhActiveCueBar';
    bar.className = 'rh-slot rh-active-cue-bar';
    bar.hidden = true;
    bar.innerHTML = `
      <div class="rh-active-cue-meta">
        <span class="rh-active-cue-badge" id="rhActiveCueBadge">✏️ Câu #1</span>
        <span class="rh-active-cue-hint">Bút máy sửa trực tiếp câu đang chọn</span>
      </div>
      <div class="rh-field-stage rh-field-lg" id="rhActiveCueSlot">
        <hose-input id="rhActiveCueInput" label="Sửa nhanh nội dung phụ đề câu đang chọn" placeholder="Nhập lời phụ đề câu đang chọn…"></hose-input>
      </div>
    `;
    cueListEl.insertAdjacentElement('beforebegin', bar);

    const rhCueInp = document.getElementById('rhActiveCueInput');
    const rhCueBadge = document.getElementById('rhActiveCueBadge');
    let activeCueIdx = 0;
    let cueLock = false;

    const getCueTa = (idx) => cueListEl.querySelector(`.elstt-cue-text-inp[data-cue-text="${idx}"]`);
    const syncCueBarFromList = (force = false) => {
      const rows = cueListEl.querySelectorAll('.elstt-cue-row');
      if (!rows.length) {
        if (!bar.hidden) bar.hidden = true;
        return;
      }
      if (bar.hidden) bar.hidden = false;
      const selRow = cueListEl.querySelector('.elstt-cue-row.is-selected') || rows[Math.min(activeCueIdx, rows.length - 1)] || rows[0];
      activeCueIdx = Math.max(0, Number(selRow?.dataset?.cueIdx || 0));
      if (rhCueBadge) rhCueBadge.textContent = `✏️ Câu #${activeCueIdx + 1}`;
      const ta = getCueTa(activeCueIdx);
      const inner = rhCueInp?.shadowRoot?.querySelector('input');
      const focused = document.activeElement === rhCueInp || (inner && rhCueInp.shadowRoot?.activeElement === inner);
      if (ta && rhCueInp && !cueLock && (force || !focused)) {
        const flat = String(ta.value || '').replace(/\r?\n/g, ' / ');
        if (rhCueInp.value !== flat) {
          cueLock = true;
          try {
            rhCueInp.value = flat;
          } finally {
            cueLock = false;
          }
        }
      }
    };

    const pushActiveCueToNative = () => {
      if (cueLock || !rhCueInp) return;
      const ta = getCueTa(activeCueIdx);
      if (!ta) return;
      cueLock = true;
      try {
        playFoley('pen');
        const nextText = String(rhCueInp.value || '').replace(/\s+\/\s+/g, '\n');
        if (ta.value !== nextText) {
          ta.value = nextText;
          ta.dispatchEvent(new Event('input', { bubbles: true }));
        }
      } finally {
        cueLock = false;
      }
    };

    rhCueInp?.addEventListener('input', pushActiveCueToNative);
    requestAnimationFrame(() => {
      rhCueInp?.shadowRoot?.querySelector('input')?.addEventListener('input', pushActiveCueToNative);
    });

    cueListEl.addEventListener('click', (ev) => {
      const row = ev.target.closest('.elstt-cue-row');
      if (row) {
        activeCueIdx = Math.max(0, Number(row.dataset.cueIdx || 0));
        requestAnimationFrame(() => syncCueBarFromList(true));
      }
    });
    cueListEl.addEventListener('input', (ev) => {
      if (ev.target.matches?.('.elstt-cue-text-inp')) {
        activeCueIdx = Math.max(0, Number(ev.target.dataset.cueText || 0));
        syncCueBarFromList(true);
      }
    });
    new MutationObserver(() => syncCueBarFromList(false)).observe(cueListEl, {
      childList: true,
      attributes: true,
      subtree: true,
      attributeFilter: ['class'],
    });
    syncCueBarFromList(true);
  }

  // 3) Max Lines <hose-radio> (1 dòng vs 2 dòng)
  const maxLinesStage = document.getElementById('elsttMaxLinesStage');
  const maxLinesBar = document.getElementById('elsttMaxLinesBar');
  const btn1 = document.getElementById('elsttMaxLines_1');
  const btn2 = document.getElementById('elsttMaxLines_2');
  if (maxLinesStage && maxLinesBar && !document.getElementById('rhMaxLinesRadioSlot')) {
    const slot = document.createElement('div');
    slot.id = 'rhMaxLinesRadioSlot';
    slot.className = 'rh-slot rh-radio-slot';
    const startLines = maxLinesBar.dataset.activeLines === '1' ? '1' : '2';
    slot.innerHTML = `
      <hose-radio id="rhMaxLinesRadio" label="Chọn số dòng phụ đề tối đa">
        <option value="1" ${startLines === '1' ? 'selected' : ''}>1 dòng · Nhịp nhanh</option>
        <option value="2" ${startLines === '2' ? 'selected' : ''}>2 dòng · Cân đối</option>
      </hose-radio>
    `;
    maxLinesStage.insertAdjacentElement('afterend', slot);

    const radio = document.getElementById('rhMaxLinesRadio');
    if (radio) {
      let syncing = false;
      radio.addEventListener('change', () => {
        if (syncing) return;
        const n = Number(radio.value) === 1 ? 1 : 2;
        playFoley('pop');
        announceStudioLine(
          n === 1
            ? 'POP! Đã khóa chế độ 1 dòng — phụ đề gọn sắc đúng nhịp TikTok!'
            : 'POP! Đã bật chế độ 2 dòng cân đối — dễ đọc, không lẻ chữ!'
        );
        window.SunnyElevenLabsStt?.setMaxLines?.(n);
      });
      const syncLines = () => {
        const want =
          maxLinesBar.dataset.activeLines === '1' || btn1?.classList.contains('is-active') ? '1' : '2';
        if (radio.value !== want) {
          syncing = true;
          try {
            radio.value = want;
          } finally {
            syncing = false;
          }
        }
      };
      const obs = new MutationObserver(syncLines);
      obs.observe(maxLinesBar, { attributes: true, attributeFilter: ['data-active-lines'] });
      if (btn1) obs.observe(btn1, { attributes: true, attributeFilter: ['class', 'aria-checked'] });
      if (btn2) obs.observe(btn2, { attributes: true, attributeFilter: ['class', 'aria-checked'] });
      syncLines();
    }
  }

  // 4) 4 Ink-Slapping <hose-checkbox> Fellows inside "🎛️ Thông số chung"
  const commonRow = document.getElementById('elsttCommonTogglesRow');
  if (commonRow && !document.getElementById('rhSrtCommonChecksSlot')) {
    const checks = [
      { hoseId: 'rhChkGlossary', nativeId: 'elsttPpGlossary', label: '📚 Từ điển Sunny' },
      { hoseId: 'rhChkStripPunct', nativeId: 'elsttPpStripPunct', label: '✂️ Dọn dấu câu' },
      { hoseId: 'rhChkSmartSplit', nativeId: 'elsttPpSmartViSplit', label: '🧠 Chia câu thông minh' },
      { hoseId: 'rhChkBalancedWrap', nativeId: 'elsttPpBalancedWrap', label: '⚖️ 2 dòng cân đối' },
    ];
    const slot = document.createElement('div');
    slot.id = 'rhSrtCommonChecksSlot';
    slot.className = 'rh-slot rh-char-grid-4';
    slot.innerHTML = checks
      .map((c) => {
        const chk = document.getElementById(c.nativeId);
        return `
          <div class="rh-char-card ${chk?.checked ? 'is-on' : ''}">
            <hose-checkbox id="${c.hoseId}" label="${c.label}" ${chk?.checked ? 'checked' : ''}>${c.label}</hose-checkbox>
            <button type="button" class="rh-char-caption-btn">${c.label}</button>
          </div>
        `;
      })
      .join('');
    commonRow.insertAdjacentElement('afterend', slot);
    checks.forEach((c) =>
      bindHoseSwitchPair({
        slotContainer: slot,
        hoseId: c.hoseId,
        hoseTag: 'hose-checkbox',
        nativeId: c.nativeId,
        captionText: c.label,
        foleyKind: 'splat',
      })
    );
  }

  // 5) 2 Lightbulb <hose-toggle> Switches inside "Kiểu phụ đề CapCut"
  const styleRow = document.getElementById('elsttStyleTogglesRow');
  if (styleRow && !document.getElementById('rhSrtStyleTogglesSlot')) {
    const toggles = [
      { hoseId: 'rhTogSafeZone', nativeId: 'elsttTikTokSafeZone', label: '🛡️ Lưới an toàn' },
      { hoseId: 'rhTogShadow', nativeId: 'elsttShadowEnabled', label: '🌑 Đổ bóng phụ đề' },
    ];
    const slot = document.createElement('div');
    slot.id = 'rhSrtStyleTogglesSlot';
    slot.className = 'rh-slot rh-char-grid-2';
    slot.innerHTML = toggles
      .map((t) => {
        const chk = document.getElementById(t.nativeId);
        return `
          <div class="rh-char-card ${chk?.checked ? 'is-on' : ''}">
            <hose-toggle id="${t.hoseId}" label="${t.label}" ${chk?.checked ? 'checked' : ''}></hose-toggle>
            <button type="button" class="rh-char-caption-btn">${t.label}</button>
          </div>
        `;
      })
      .join('');
    styleRow.insertAdjacentElement('afterend', slot);
    toggles.forEach((t) =>
      bindHoseSwitchPair({
        slotContainer: slot,
        hoseId: t.hoseId,
        hoseTag: 'hose-toggle',
        nativeId: t.nativeId,
        captionText: t.label,
        foleyKind: 'click',
      })
    );
  }

  // 6) Redesigned Compact Full-Width Clapperboard Launch Bar for "🚀 Tạo & chèn SRT"
  const runSealStage = document.getElementById('elsttRunSealStage');
  const nativeRunBtn = document.getElementById('elsttRunBtn');
  const nativeBypassChk = document.getElementById('elsttBypassCacheChk');
  if (runSealStage && nativeRunBtn && !document.getElementById('rhSrtRunActionSlot')) {
    const slot = document.createElement('div');
    slot.id = 'rhSrtRunActionSlot';
    slot.className = 'rh-slot';
    slot.innerHTML = `
      <div class="rh-srt-launch-bar ${nativeRunBtn.disabled ? 'is-disabled' : ''}" id="rhRunSrtPlaque">
        <div class="rh-bop-stage">
          <hose-button id="rhRunSrtBtn" ${nativeRunBtn.disabled ? 'disabled' : ''}>Tạo và chèn SRT</hose-button>
        </div>
        <div class="rh-srt-launch-main">
          <button type="button" class="rh-srt-launch-cta" id="rhRunSrtCta" ${nativeRunBtn.disabled ? 'disabled' : ''}>
            <span>🚀 Tạo &amp; chèn SRT</span>
            <span class="rh-srt-launch-badge" id="rhRunSrtDraftBadge">0/0 Draft</span>
          </button>
          <div class="rh-srt-launch-meta" id="rhRunSrtMetaRow">
            <span class="rh-srt-spec-pill" id="rhRunSpecModel">🎙️ Scribe v3</span>
            <span class="rh-srt-spec-pill" id="rhRunSpecLines">📏 2 dòng</span>
            <span class="rh-srt-spec-pill" id="rhRunSpecKey">🔑 Khóa API</span>
            <span class="rh-srt-launch-sub" id="rhRunSrtSub">Chọn Draft &amp; khóa API ElevenLabs để mở khóa!</span>
          </div>
        </div>
        <div class="rh-srt-cache-box rh-char-card ${nativeBypassChk?.checked ? 'is-on' : ''}" id="rhBypassCacheBox">
          <div class="rh-cache-chk-stage">
            <hose-checkbox id="rhBypassCacheChk" label="🔄 Bỏ qua cache" ${nativeBypassChk?.checked ? 'checked' : ''}>Bỏ qua cache</hose-checkbox>
          </div>
          <button type="button" class="rh-char-caption-btn" id="rhBypassCacheBtn" title="Gọi lại API ElevenLabs mới, bỏ qua cache">🔄 Bỏ qua cache</button>
        </div>
      </div>
    `;
    runSealStage.insertAdjacentElement('beforebegin', slot);

    if (nativeBypassChk) {
      bindHoseSwitchPair({
        slotContainer: slot,
        hoseId: 'rhBypassCacheChk',
        hoseTag: 'hose-checkbox',
        nativeId: 'elsttBypassCacheChk',
        captionText: '🔄 Bỏ qua cache',
        foleyKind: 'splat',
      });
    }

    const plaque = document.getElementById('rhRunSrtPlaque');
    const hoseRun = document.getElementById('rhRunSrtBtn');
    const ctaRun = document.getElementById('rhRunSrtCta');
    const subRun = document.getElementById('rhRunSrtSub');
    const draftBadge = document.getElementById('rhRunSrtDraftBadge');
    const specModel = document.getElementById('rhRunSpecModel');
    const specLines = document.getElementById('rhRunSpecLines');
    const specKey = document.getElementById('rhRunSpecKey');

    const syncRunLaunchBar = () => {
      const dis = !!nativeRunBtn.disabled;
      if (hoseRun) hoseRun.disabled = dis;
      if (ctaRun) ctaRun.disabled = dis;
      plaque?.classList.toggle('is-disabled', dis);

      const countTxt = document.getElementById('elsttSelectedDraftsCount')?.textContent?.trim() || '0/0 Draft';
      if (draftBadge) draftBadge.textContent = countTxt;

      const modelSel = document.getElementById('elsttModelSel');
      const modelTxt = modelSel?.selectedOptions?.[0]?.textContent?.trim() || 'Scribe v3';
      if (specModel) specModel.textContent = `🎙️ ${modelTxt}`;

      const linesVal = document.getElementById('elsttMaxLinesBar')?.dataset?.activeLines === '1' ? '1 dòng' : '2 dòng';
      if (specLines) specLines.textContent = `📏 ${linesVal}`;

      const keyTxt = document.getElementById('elsttKeyBadge')?.textContent?.trim() || 'Khóa API';
      if (specKey) {
        specKey.textContent = keyTxt;
        const ok = keyTxt.includes('Sẵn sàng') || keyTxt.includes('🟢');
        specKey.classList.toggle('is-ready', ok);
        specKey.classList.toggle('is-need', !ok);
      }

      if (subRun) {
        subRun.textContent = dis
          ? 'Tick chọn Draft CapCut & nhập khóa API ElevenLabs để chạy ngay!'
          : 'Sẵn sàng! Bấm 1 chạm để tách lời & chèn thẳng vào Draft CapCut!';
      }
    };

    const runObs = new MutationObserver(syncRunLaunchBar);
    runObs.observe(nativeRunBtn, { attributes: true, attributeFilter: ['disabled'] });
    ['elsttSelectedDraftsCount', 'elsttKeyBadge', 'elsttMaxLinesBar'].forEach((id) => {
      const el = document.getElementById(id);
      if (el) runObs.observe(el, { attributes: true, childList: true, characterData: true, subtree: true });
    });
    document.getElementById('elsttModelSel')?.addEventListener('change', syncRunLaunchBar);
    window.addEventListener('sunny:elstt-form-sync', syncRunLaunchBar);
    syncRunLaunchBar();

    const triggerRun = (fromCta) => {
      if (nativeRunBtn.disabled) return;
      if (fromCta) hoseRun?.impact?.(0.28);
      playFoley('bop');
      announceStudioLine('BOP! Đang tách lời thoại ElevenLabs & chèn thẳng vào Draft CapCut!');
      window.SunnyElevenLabsStt?.runOneClick?.();
    };
    hoseRun?.addEventListener('click', () => triggerRun(false));
    ctaRun?.addEventListener('click', () => triggerRun(true));
  }

  // 7) Tab 3 Loading Thermometers (<hose-progress>):
  // 7a) ElevenLabs STT Batch Job Progress (#elsttProgressBox)
  const progBox = document.getElementById('elsttProgressBox');
  const progFill = document.getElementById('elsttProgressFill');
  const progMsg = document.getElementById('elsttProgressMsg');
  const track3d = progBox?.querySelector('.track-3d');
  if (progBox && progFill && track3d && !document.getElementById('rhSrtProgressSlot')) {
    const slot = document.createElement('div');
    slot.id = 'rhSrtProgressSlot';
    slot.className = 'rh-slot rh-progress-card';
    slot.innerHTML = renderProgressCardInner({
      thermoId: 'rhSrtProgress',
      labelId: 'rhSrtProgressLabel',
      ariaLabel: 'Tiến độ tạo phụ đề ElevenLabs',
      kickerText: '🎙️ ĐANG TÁCH LỜI & CHÈN SRT ELEVENLABS',
      initialText: 'Đang tách phụ đề…',
    });
    track3d.insertAdjacentElement('afterend', slot);

    const thermo = document.getElementById('rhSrtProgress');
    const lbl = document.getElementById('rhSrtProgressLabel');
    thermo?.addEventListener('hose:done', () => playFoley('phew'));

    const syncSrtThermo = (detail = null) => {
      if (progBox.hidden && !detail?.active) {
        thermo?.reset?.();
        return;
      }
      const domPct = Math.max(0, Math.min(100, Math.round(parseFloat(progFill.style.width || '0') || 0)));
      const pct = detail?.pct !== undefined ? Math.max(0, Math.min(100, Math.round(Number(detail.pct) || 0))) : domPct;
      const msg = detail?.text || progMsg?.textContent?.trim() || 'Đang xử lý…';
      thermo?.set?.(pct / 100);
      if (lbl) lbl.textContent = `${msg} (${pct}%)`;
      requestAnimationFrame(() => thermo?.fit?.());
    };
    const obs = new MutationObserver(() => syncSrtThermo(null));
    obs.observe(progBox, { attributes: true, attributeFilter: ['hidden'] });
    obs.observe(progFill, { attributes: true, attributeFilter: ['style'] });
    if (progMsg) obs.observe(progMsg, { childList: true, characterData: true, subtree: true });
    window.addEventListener('sunny:elstt-progress', (ev) => syncSrtThermo(ev.detail || null));
    syncSrtThermo(null);
  }

  // 7b) Tab 3 API Key & Credit Quota Check Async Loader (.elstt-key-box)
  const keyBox = ws.querySelector('.elstt-key-box');
  const creditPill = document.getElementById('elsttCreditPill');
  if (keyBox && creditPill) {
    const quotaLoader = createAsyncHoseLoader({
      key: 'quota',
      slotId: 'rhQuotaLoaderSlot',
      thermoId: 'rhQuotaProgress',
      labelId: 'rhQuotaProgressLabel',
      ariaLabel: 'Đang kiểm tra điểm API ElevenLabs',
      kickerText: '🔑 KIỂM TRA KHÓA & ĐIỂM ELEVENLABS',
      defaultText: 'Đang kết nối ElevenLabs đo số điểm còn lại…',
      mountSlot(slot) {
        keyBox.appendChild(slot);
        return true;
      },
    });
    const syncQuotaLoading = () => {
      const loading =
        creditPill.classList.contains('is-loading') ||
        !!refreshBtn?.classList.contains('is-spinning');
      if (loading) {
        quotaLoader.start('Đang đo số điểm API ElevenLabs còn lại…');
      } else if (quotaLoader.isRunning()) {
        quotaLoader.finish('✓ Đã cập nhật số điểm API!');
      }
    };
    const qObs = new MutationObserver(syncQuotaLoading);
    qObs.observe(creditPill, { attributes: true, attributeFilter: ['class'] });
    if (refreshBtn) qObs.observe(refreshBtn, { attributes: true, attributeFilter: ['class'] });
    syncQuotaLoading();
  }

  // 7c) Tab 3 CapCut PC 1-Click Draft Scan / Track Inspection Async Loader (#elsttDraftCard)
  const draftScanLoader = createAsyncHoseLoader({
    key: 'draftScan',
    slotId: 'rhDraftScanLoaderSlot',
    thermoId: 'rhDraftScanProgress',
    labelId: 'rhDraftScanProgressLabel',
    ariaLabel: 'Đang rà soát dự án CapCut PC',
    kickerText: '⚡ TỰ RÀ SOÁT DRAFT & DÃY TRACK CAPCUT PC',
    defaultText: 'Đang đọc danh sách Draft & cấu trúc Track…',
    mountSlot(slot) {
      const head = document.querySelector('#elsttDraftCard .elstt-card-head');
      if (!head) return false;
      head.insertAdjacentElement('afterend', slot);
      return true;
    },
  });

  // 7d) Tab 3 Draft Preview Audio & Waveform Extraction Loader (#elsttTimelineCard)
  const audioLoadLoader = createAsyncHoseLoader({
    key: 'audioLoad',
    slotId: 'rhAudioLoaderSlot',
    thermoId: 'rhAudioLoadProgress',
    labelId: 'rhAudioLoadProgressLabel',
    ariaLabel: 'Đang xuất sóng âm và audio từ Draft CapCut',
    kickerText: '🔊 TRÍCH XUẤT SÓNG ÂM & AUDIO DRAFT',
    defaultText: 'Đang xuất sóng âm từ Draft CapCut…',
    mountSlot(slot) {
      const tlView = document.getElementById('elsttTimelineView');
      if (!tlView) return false;
      tlView.insertAdjacentElement('beforebegin', slot);
      return true;
    },
  });

  const audioStateEl = document.getElementById('elsttMonitorAudioState');
  if (audioStateEl) {
    const syncAudioStateDom = () => {
      const txt = audioStateEl.textContent?.trim() || '';
      if (/⏳|đang tải|đang xuất/i.test(txt)) {
        audioLoadLoader.start(txt.replace(/^⏳\s*/, '') || 'Đang tải audio từ Draft…');
      } else if (audioLoadLoader.isRunning()) {
        audioLoadLoader.finish('✓ Đã nạp sóng âm & audio Draft!');
      }
    };
    new MutationObserver(syncAudioStateDom).observe(audioStateEl, {
      childList: true,
      characterData: true,
      subtree: true,
    });
    syncAudioStateDom();
  }

  // 7e) Tab 3 Apply Edited SRT to CapCut Draft Loader (#elsttTimelineCard footer)
  const applySrtLoader = createAsyncHoseLoader({
    key: 'applySrt',
    slotId: 'rhApplySrtLoaderSlot',
    thermoId: 'rhApplySrtProgress',
    labelId: 'rhApplySrtProgressLabel',
    ariaLabel: 'Đang cập nhật phụ đề SRT vào Draft CapCut',
    kickerText: '✅ CẬP NHẬT PHỤ ĐỀ VÀO DRAFT CAPCUT',
    defaultText: 'Đang ghi track phụ đề mới vào dự án CapCut…',
    mountSlot(slot) {
      const footer = document.querySelector('#elsttTimelineCard .elstt-editor-footer');
      if (!footer) return false;
      footer.insertAdjacentElement('beforebegin', slot);
      return true;
    },
  });

  // Non-invasive async method wrappers on window.SunnyElevenLabsStt
  const hookSttAsyncLoaders = () => {
    const api = window.SunnyElevenLabsStt;
    if (!api || api.__rhLoadersHooked) return;
    api.__rhLoadersHooked = true;

    const wrapMethod = (methodName, loader, startMsg, doneMsg) => {
      const orig = api[methodName];
      if (typeof orig !== 'function') return;
      api[methodName] = async function wrappedHoseLoaderMethod(...args) {
        if (isHoseThemeActive() && !window.SunnyUiInspector?.getState?.().previewMode) {
          loader.start(startMsg);
        }
        try {
          return await orig.apply(this, args);
        } finally {
          loader.finish(doneMsg);
        }
      };
    };

    wrapMethod('scanDefaultCapCutDir', draftScanLoader, 'Đang tự rà soát dự án CapCut PC…', '✓ Đã nạp xong danh sách Draft CapCut PC!');
    wrapMethod('scanDraftFolder', draftScanLoader, 'Đang rà soát danh sách Draft CapCut…', '✓ Đã rà soát xong danh sách Draft!');
    wrapMethod('inspectDraft', draftScanLoader, 'Đang đọc các dãy Track của Draft…', '✓ Đã nạp cấu trúc Track!');
    wrapMethod('loadDraftPreviewAudio', audioLoadLoader, 'Đang trích xuất sóng âm & audio từ Draft…', '✓ Đã sẵn sàng phát sóng âm!');
    wrapMethod('applyEditedSrtToDraft', applySrtLoader, 'Đang ghi phụ đề SRT vào Draft CapCut…', '✓ Đã cập nhật phụ đề vào Draft!');
  };
  hookSttAsyncLoaders();
  window.addEventListener('load', hookSttAsyncLoaders, { once: true });
}

/* =========================================================================
 * 6. GLOBAL TOASTER CHARACTER (<hose-toast>) + SPEECH BALLOON
 * ========================================================================= */
let toastHooked = false;
let toastBubbleTimer = 0;

function pickSliceStamp(msg) {
  const s = String(msg || '').toLowerCase();
  if (msg.includes('⚠') || s.includes('lỗi') || s.includes('không') || s.includes('chưa')) return 'CHÚ Ý!';
  if (msg.includes('✓') || s.includes('đã lưu') || s.includes('xong') || s.includes('hoàn tất')) return 'XONG!';
  return 'TIN MỚI!';
}

function wireGlobalToaster() {
  if (!document.getElementById('rhToastDock')) {
    const dock = document.createElement('div');
    dock.id = 'rhToastDock';
    dock.innerHTML = `
      <div id="rhToastBubble" class="rh-toast-bubble" hidden role="status"></div>
      <hose-toast id="rhGlobalToast" duration="3.8"></hose-toast>
    `;
    document.body.appendChild(dock);
    dock.querySelector('#rhGlobalToast')?.addEventListener('click', () => {
      const b = document.getElementById('rhToastBubble');
      if (b) b.hidden = true;
    });
  }
  if (toastHooked) return;
  const prevShowToast = window.showToast;
  if (typeof prevShowToast !== 'function') return;
  toastHooked = true;

  window.showToast = function patchedRubberHoseShowToast(msg) {
    prevShowToast.apply(this, arguments);
    if (!isHoseThemeActive()) return;
    const clean = String(msg ?? '').trim();
    if (!clean) return;
    const toaster = document.getElementById('rhGlobalToast');
    const bubble = document.getElementById('rhToastBubble');
    if (bubble) {
      bubble.textContent = clean;
      bubble.hidden = false;
      clearTimeout(toastBubbleTimer);
      toastBubbleTimer = setTimeout(() => {
        bubble.hidden = true;
      }, 3900);
    }
    toaster?.fit?.();
    toaster?.show?.(clean, pickSliceStamp(clean));
    playFoley('ding');
  };
}

/* =========================================================================
 * 7. PUBLIC API (window.SunnyRubberHose) & BOOTSTRAP
 * ========================================================================= */
const SunnyHose = {
  getState: () => ({
    uiTheme: document.body?.getAttribute('data-theme') || 'aura-clash',
    active: isHoseThemeActive(),
    paused: RubberHose.paused,
    filmOn: state.filmOn,
    soundOn: state.soundOn,
    lastFoleyKind: state.lastFoleyKind,
    foleyPlayCount: state.foleyPlayCount,
  }),
  setUiTheme(themeKey) {
    if (window.SunnyAuraClash?.setUiTheme) {
      window.SunnyAuraClash.setUiTheme(themeKey);
    } else {
      window.setTheme3D?.(themeKey);
      applyHoseRuntimeState();
    }
  },
  setFilm(enabled) {
    state.filmOn = !!enabled;
    safeWrite(STORAGE.film, state.filmOn ? 'on' : 'off');
    applyHoseRuntimeState();
  },
  setMuted(muted) {
    state.soundOn = !muted;
    safeWrite(STORAGE.sound, state.soundOn ? 'on' : 'off');
    applyHoseRuntimeState();
  },
  playFoley,
  loaders: activeLoaders,
  fitAll: () => fitVisibleHoseElements(document),
};

window.SunnyRubberHose = SunnyHose;

function bootRubberHose() {
  ensureFilmOverlay();
  wireControlBarActions();
  wireMainTabs();
  wireTab1Controls();
  wireProgressThermometers();
  wireTab2Timeline();
  wireTab3Srt();
  wireGlobalToaster();

  window.addEventListener('sunny:ui-theme-changed', () => applyHoseRuntimeState());
  document.addEventListener('visibilitychange', () => syncFilmLoop());
  new MutationObserver(() => applyHoseRuntimeState()).observe(document.body, {
    attributes: true,
    attributeFilter: ['data-theme'],
  });

  document.documentElement.dataset.rhReady = '1';
  delete document.documentElement.dataset.bootTheme;
  applyHoseRuntimeState();
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', bootRubberHose, { once: true });
} else {
  bootRubberHose();
}
