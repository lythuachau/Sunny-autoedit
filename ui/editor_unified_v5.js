/* Sunny Gems Unified Studio v5.1 — Live Production Controllers
 * Connects:
 * - window.SunnyCodexQuick (Multi-Model AI switcher: codex, claude, gemini, openai + Groq STT lock)
 * - window.SunnyScriptSource (Tab 00: Nguồn kịch bản · Content + Vibi TTS + TikTok Audit + Batch)
 * - window.SunnySkillsManager (Tab 02: Open Skill Manager · /api/editor/skills*)
 * - window.SunnyModes (4-Tab balanced switcher: scripts | audio | skills | copilot)
 */
(() => {
  'use strict';

  const DEFAULT_CODEX_MODELS = [
    'gpt-6.2-sol', 'gpt-6.2-astra', 'gpt-6.1-terra', 'gpt-6.1-sol',
    'gpt-6-astra', 'gpt-6-sol', 'gpt-6-luna', 'gpt-5.6-sol', 'gpt-5.6-terra', 'gpt-5.6-luna'
  ];

  const PROVIDER_MODEL_FIELD = {
    codex: 'codex_model',
    claude: 'claude_model',
    gemini: 'gemini_model',
    openai: 'api_model'
  };

  const LIVE = {
    ai: {
      provider: 'codex',
      active_model: 'gpt-6.2-sol',
      providers: {},
      api: { credential_accepted: false, details: {} },
      settings: {
        provider: 'codex',
        model: '',
        api_model: '',
        codex_model: '',
        claude_model: '',
        gemini_model: '',
        codex_reasoning_effort: 'medium',
        reasoning_effort: 'medium',
        stt_engine: 'groq',
        stt_model: 'whisper-large-v3'
      },
      codex: {
        state: 'unchecked',
        model: 'gpt-6.2-sol',
        reasoning_effort: 'medium',
        available_models: [...DEFAULT_CODEX_MODELS]
      }
    },
    state: null
  };

  const esc = s => String(s ?? '').replace(/[&<>"']/g, m => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[m]));

  function liveContents() {
    return (LIVE.state && Array.isArray(LIVE.state.contents)) ? LIVE.state.contents : [];
  }

  function currentProjectRoot() {
    return (
      document.getElementById('editorProjectRoot')?.value ||
      LIVE.state?.project_root ||
      ''
    ).trim();
  }

  function todayLocalDate() {
    if (typeof window.editorToday === 'function') return window.editorToday();
    const parts = Object.fromEntries(
      new Intl.DateTimeFormat('en', {
        timeZone: 'Asia/Ho_Chi_Minh', year: 'numeric', month: '2-digit', day: '2-digit'
      }).formatToParts(new Date()).map(p => [p.type, p.value])
    );
    return `${parts.year}-${parts.month}-${parts.day}`;
  }

  function isPastIsoDate(day) {
    return /^\d{4}-\d{2}-\d{2}$/.test(String(day || '')) && String(day) < todayLocalDate();
  }

  function isViewingPastDate() {
    return isPastIsoDate(currentProdDate());
  }

  function currentProdDate() {
    const inp = document.getElementById('shootDateInput');
    if (inp?.value) return inp.value;
    if (LIVE.state?.production_date) return LIVE.state.production_date;
    return todayLocalDate();
  }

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

  // =========================================================================
  // 1. MULTI-MODEL AI + GROQ STT QUICK CONTROLLER (/api/editor/ai-connection/*)
  // =========================================================================
  window.SunnyCodexQuick = {
    currentProvider() {
      return String(LIVE.ai.settings.provider || LIVE.ai.provider || 'codex').toLowerCase();
    },
    currentModel() {
      const p = this.currentProvider();
      const field = PROVIDER_MODEL_FIELD[p] || 'model';
      return (
        LIVE.ai.settings[field] ||
        LIVE.ai.providers?.[p]?.active_model ||
        (p === 'codex' ? LIVE.ai.codex?.model : '') ||
        LIVE.ai.active_model ||
        'gpt-6.2-sol'
      );
    },
    currentEffort() {
      return LIVE.ai.settings.codex_reasoning_effort || LIVE.ai.settings.reasoning_effort || LIVE.ai.codex?.reasoning_effort || 'medium';
    },
    modelsForProvider(p) {
      const prov = LIVE.ai.providers?.[p];
      if (prov && Array.isArray(prov.available_models) && prov.available_models.length) {
        return prov.available_models;
      }
      if (p === 'codex' && LIVE.ai.codex?.available_models?.length) {
        return LIVE.ai.codex.available_models;
      }
      return p === 'codex' ? DEFAULT_CODEX_MODELS : [];
    },
    async refresh() {
      try {
        if (window.SunnyUiInspector?.getState?.().previewMode) return;
        const res = await apiJson('/api/editor/ai-connection/status');
        if (window.SunnyUiInspector?.getState?.().previewMode) return;
        this.syncFromBackend(res);
      } catch (_err) {
        if (window.SunnyUiInspector?.getState?.().previewMode) return;
        this.render();
      }
    },
    render() {
      const prov = this.currentProvider();
      const provSel = document.getElementById('quickAiProviderSel');
      if (provSel) provSel.value = prov;

      const sel = document.getElementById('quickCodexModelPreset');
      const eff = document.getElementById('quickCodexEffort');
      const cur = this.currentModel();
      if (sel) {
        const models = this.modelsForProvider(prov);
        const opts = (!cur || models.includes(cur)) ? models : [cur, ...models];
        sel.innerHTML = (opts.length
          ? opts.map(m => `<option value="${esc(m)}" ${m === cur ? 'selected' : ''}>${esc(m)}</option>`).join('')
          : `<option value="${esc(cur)}">${esc(cur || '(Mặc định)')}</option>`) +
          '<option value="__custom__">✏️ Nhập model tùy chỉnh…</option>';
      }
      if (eff) {
        eff.value = this.currentEffort() || 'medium';
        eff.disabled = prov !== 'codex';
      }
      const pState = LIVE.ai.providers?.[prov]?.state || (prov === 'codex' ? LIVE.ai.codex?.state : 'unchecked');
      const isReady = ['connected', 'configured', 'ready'].includes(pState);
      const okDot = isReady ? '🟢' : '🟡';
      const badge = document.getElementById('quickCodexStatusBadge');
      if (badge) badge.textContent = `${okDot} ${prov} · ${cur}`;

      const sttModel = LIVE.ai.settings.stt_model || 'whisper-large-v3';
      const sttSel = document.getElementById('quickSttEngine');
      if (sttSel) {
        sttSel.value = sttModel === 'whisper-large-v3-turbo' ? 'groq_turbo' : 'groq';
      }
      const sum = document.getElementById('quickCodexActiveSummary');
      if (sum) {
        const effTxt = prov === 'codex' ? ` · ${this.currentEffort()}` : '';
        sum.textContent = `${prov} · ${cur}${effTxt} · STT ${sttModel}`;
      }
      const stripName = document.getElementById('mainSummaryCodexState');
      if (stripName) {
        stripName.textContent = `${okDot} ${prov.toUpperCase()} · ${isReady ? 'Sẵn sàng' : 'Chưa kiểm tra'}`;
      }
      window.syncMainBuildSummaryCard?.();
    },
    async saveSettings(patch) {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      try {
        const targetProv = String(patch.provider || this.currentProvider()).toLowerCase();
        const field = PROVIDER_MODEL_FIELD[targetProv] || 'model';
        const fallbackModel = (targetProv === 'openai' && !LIVE.ai.api?.credential_accepted)
          ? ''
          : (LIVE.ai.providers?.[targetProv]?.active_model || '');
        const targetModel = patch.model !== undefined
          ? patch.model
          : (patch[field] !== undefined ? patch[field] : (LIVE.ai.settings[field] || fallbackModel));
        const payload = {
          provider: targetProv,
          model: targetModel || '',
          api_model: LIVE.ai.settings.api_model || '',
          codex_model: LIVE.ai.settings.codex_model || '',
          claude_model: LIVE.ai.settings.claude_model || '',
          gemini_model: LIVE.ai.settings.gemini_model || '',
          codex_reasoning_effort: LIVE.ai.settings.codex_reasoning_effort || '',
          reasoning_effort: LIVE.ai.settings.reasoning_effort || LIVE.ai.settings.codex_reasoning_effort || '',
          stt_engine: LIVE.ai.settings.stt_engine || 'groq',
          stt_model: LIVE.ai.settings.stt_model || 'whisper-large-v3',
          ...patch
        };
        if (targetModel && payload[field] === undefined) payload[field] = targetModel;
        const res = await apiJson('/api/editor/ai-connection/settings', {
          method: 'POST',
          body: JSON.stringify(payload)
        });
        this.syncFromBackend(res);
        window.showToast?.(`✓ Đã lưu cấu hình AI (${targetProv} · ${this.currentModel()}) trên PC này!`);
      } catch (err) {
        this.render();
        window.showToast?.(`⚠ ${err.message}`);
      }
    },
    onProviderChange(prov) {
      const nextProv = String(prov || 'codex').toLowerCase();
      const field = PROVIDER_MODEL_FIELD[nextProv] || 'model';
      let nextModel = LIVE.ai.settings[field] || '';
      if (!nextModel) {
        if (nextProv === 'openai') {
          nextModel = LIVE.ai.api?.credential_accepted ? (LIVE.ai.api?.details?.models?.[0] || '') : '';
        } else {
          nextModel = LIVE.ai.providers?.[nextProv]?.active_model || this.modelsForProvider(nextProv)[0] || '';
        }
      }
      const patch = { provider: nextProv, model: nextModel };
      patch[field] = nextModel;
      this.saveSettings(patch);
    },
    onPresetChange(val) {
      const wrap = document.getElementById('quickCodexCustomWrap');
      if (val === '__custom__') {
        if (wrap) wrap.hidden = false;
        return;
      }
      if (wrap) wrap.hidden = true;
      const prov = this.currentProvider();
      const field = PROVIDER_MODEL_FIELD[prov] || 'model';
      this.saveSettings({ provider: prov, model: val, [field]: val });
    },
    onEffortChange(eff) {
      this.saveSettings({ codex_reasoning_effort: eff, reasoning_effort: eff });
    },
    onSttChange() {
      const sttSel = document.getElementById('quickSttEngine')?.value || 'groq';
      const sttModel = sttSel === 'groq_turbo' ? 'whisper-large-v3-turbo' : 'whisper-large-v3';
      this.saveSettings({ stt_engine: 'groq', stt_model: sttModel });
    },
    applyCustomModel() {
      const val = (document.getElementById('quickCodexCustomInput')?.value || '').trim();
      if (!val) return;
      const wrap = document.getElementById('quickCodexCustomWrap');
      if (wrap) wrap.hidden = true;
      const prov = this.currentProvider();
      const field = PROVIDER_MODEL_FIELD[prov] || 'model';
      this.saveSettings({ provider: prov, model: val, [field]: val });
    },
    async probeModel() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const prov = this.currentProvider();
      const model = this.currentModel();
      try {
        const body = { provider: prov, model };
        if (prov === 'codex') body.reasoning_effort = this.currentEffort();
        const res = await apiJson('/api/editor/ai-connection/probe-model', {
          method: 'POST',
          body: JSON.stringify(body)
        });
        this.syncFromBackend(res);
        const ms = res.latency_ms != null ? ` (${Math.round(Number(res.latency_ms))}ms)` : '';
        window.showToast?.(`✓ Probe ${res.provider || prov}/${res.model || model} OK${ms}: ${res.response_preview || res.codex?.message || 'Sẵn sàng'}`);
      } catch (err) {
        window.showToast?.(`⚠ ${err.message}`);
      }
    },
    syncFromBackend(res) {
      if (!res || typeof res !== 'object') return;
      if (res.provider) LIVE.ai.provider = res.provider;
      if (res.active_model) LIVE.ai.active_model = res.active_model;
      if (res.providers) LIVE.ai.providers = res.providers;
      if (res.settings) LIVE.ai.settings = { ...LIVE.ai.settings, ...res.settings };
      if (res.api) LIVE.ai.api = { ...LIVE.ai.api, ...res.api };
      if (res.codex) LIVE.ai.codex = { ...LIVE.ai.codex, ...res.codex };
      this.render();
    }
  };

  // =========================================================================
  // 2. TAB 00 CONTROLLER: NGUỒN KỊCH BẢN (LIVE /api/content/* & /api/content/tts/*)
  // =========================================================================
  const SRC_STATE = {
    subTab: 'single',
    singleMode: 'audio_full_broll',
    manualModePicked: false,
    attachedFile: null,
    attachedAudioName: '',
    attachedAudioUrl: '',
    attachedAudioBase64: '',
    editingId: '',
    expectedUpdatedAt: '',
    saving: false,
    vibiBusy: false,
    vibiConfigured: false,
    vibiVoices: [],
    vibiModelsByProvider: {},
    vibiLangsByProvider: {},
    requestId: '',
    prevScriptBeforeFix: '',
    listFilter: 'all',
    batchItems: []
  };

  function makeReqId() {
    if (typeof crypto !== 'undefined' && crypto.randomUUID) {
      return crypto.randomUUID().replace(/-/g, '').toLowerCase();
    }
    let hex = '';
    while (hex.length < 32) hex += Math.floor(Math.random() * 16).toString(16);
    return hex.slice(0, 32);
  }

  async function uploadRawAudioFile(file) {
    if (!file) return '';
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 120000);
    try {
      const resp = await fetch('/api/upload-file', {
        method: 'POST',
        headers: { 'X-File-Name': encodeURIComponent(file.name || 'voice.mp3') },
        body: file,
        signal: controller.signal
      });
      const data = await resp.json().catch(() => ({ ok: false, error: `HTTP ${resp.status}` }));
      if (!resp.ok || !data.ok || !data.staged_path) {
        throw new Error(data.error || `Tải tệp audio thất bại (HTTP ${resp.status}).`);
      }
      return data.staged_path;
    } catch (err) {
      if (err?.name === 'AbortError') {
        throw new Error('Tải tệp audio quá thời gian chờ (120s). Thử lại nhé!');
      }
      throw err;
    } finally {
      clearTimeout(timer);
    }
  }

  function fileToBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const s = String(reader.result || '');
        const idx = s.indexOf(',');
        resolve(idx >= 0 ? s.slice(idx + 1) : s);
      };
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
  }

  window.SunnyScriptSource = {
    setSubTab(tab) {
      SRC_STATE.subTab = tab;
      ['single', 'batch', 'list'].forEach(k => {
        document.getElementById('srcSubBtn_' + k)?.classList.toggle('btn-primary-3d', k === tab);
        const p = document.getElementById('srcSubPane_' + k);
        if (p) p.hidden = k !== tab;
      });
      if (tab === 'list') this.renderDailyList();
      if (tab === 'batch') this.renderBatchList();
    },
    onStateUpdated(data) {
      LIVE.state = data;
      window.SunnyStudioLiveState = data;
      const sel = document.getElementById('srcSkuSelect');
      if (sel) {
        const prev = sel.value;
        sel.innerHTML = '<option value="">(Chọn sản phẩm chính)</option>' +
          (data.skus || []).map(s => `<option value="${esc(s.sku_id)}">${esc(s.name)} · ${esc(s.sku_id)}</option>`).join('');
        if (prev) sel.value = prev;
      }
      const pill = document.getElementById('srcDailyCountPill');
      if (pill) pill.textContent = String((data.contents || []).length);
      this.renderDailyList();
    },
    setSingleMode(mode, userPicked = false) {
      SRC_STATE.singleMode = mode;
      if (userPicked) SRC_STATE.manualModePicked = true;
      document.querySelectorAll('[data-src-mode]').forEach(b =>
        b.classList.toggle('is-active', b.getAttribute('data-src-mode') === mode)
      );
    },
    runSmartHint() {
      const txt = (document.getElementById('srcScriptTextarea')?.value || '');
      const words = txt.trim().split(/\s+/).filter(Boolean).length;
      const est = document.getElementById('srcVibiEstimate');
      if (est) est.textContent = `Ước tính Vibi: ~${Math.round(words * 1.4)} credits (${words} từ)`;
      const suggested = 'audio_full_broll';
      const badge = document.getElementById('srcSmartSuggestBadge');
      if (badge) {
        badge.textContent = '✨ Gợi ý: 🎙️ Audio + 100% B-roll (dựng tự động ngay)';
      }
      if (!SRC_STATE.editingId && !SRC_STATE.saving) {
        const sb = document.getElementById('btnSaveSingleNas');
        if (sb) {
          sb.textContent = isViewingPastDate()
            ? `💾 Lưu bài mới (→ hôm nay ${todayLocalDate()})`
            : '💾 Lưu bài & gắn Audio';
        }
      }
      if (!SRC_STATE.manualModePicked) this.setSingleMode(suggested, false);
    },
    importTxtFile(file) {
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => {
        const s = document.getElementById('srcScriptTextarea');
        const t = document.getElementById('srcTitleInput');
        if (s) s.value = String(reader.result || '');
        if (t && !t.value.trim()) t.value = file.name.replace(/\.txt$/i, '');
        this.runSmartHint();
      };
      reader.readAsText(file, 'utf-8');
    },
    async attachLocalAudio(file) {
      if (!file) return;
      SRC_STATE.attachedFile = file;
      SRC_STATE.attachedAudioName = file.name;
      if (SRC_STATE.attachedAudioUrl) URL.revokeObjectURL(SRC_STATE.attachedAudioUrl);
      SRC_STATE.attachedAudioUrl = URL.createObjectURL(file);
      if (file.size <= 12 * 1024 * 1024) {
        try {
          SRC_STATE.attachedAudioBase64 = await fileToBase64(file);
        } catch (_err) {
          SRC_STATE.attachedAudioBase64 = '';
        }
      } else {
        SRC_STATE.attachedAudioBase64 = '';
      }
      const isVideoVoice = /\.(mov|mp4|m4v|mkv|webm)$/i.test(file.name);
      const box = document.getElementById('srcAttachedAudioBox');
      if (box) {
        const badge = isVideoVoice ? ' <span class="badge-3d badge-stock" style="font-size:10.5px;">🎬 Video ghi âm · tự tách tiếng</span>' : '';
        const pastNote = (!SRC_STATE.editingId && isViewingPastDate())
          ? `<p class="atelier-caption" style="margin:6px 0 0; color:#e7ca96;">📅 Đang xem ngày cũ (${esc(currentProdDate())}) — khi bấm Lưu sẽ tự chuyển sang hôm nay (${esc(todayLocalDate())}).</p>`
          : '';
        const player = isVideoVoice
          ? `<video controls playsinline src="${SRC_STATE.attachedAudioUrl}" style="width:100%; max-height:110px; margin-top:6px; border-radius:8px;"></video>`
          : `<audio controls src="${SRC_STATE.attachedAudioUrl}" style="width:100%; height:34px; margin-top:6px;"></audio>`;
        box.innerHTML = `<div class="sw-between" style="flex-wrap:wrap; gap:6px;"><span><b>${isVideoVoice ? '🎬' : '🎵'} ${esc(file.name)}</b>${badge}</span><button type="button" class="atelier-text-action" onclick="window.SunnyScriptSource.clearAudio()">Gỡ</button></div>${player}${pastNote}`;
      }
      this.runSmartHint();
    },
    clearAudio() {
      SRC_STATE.attachedFile = null;
      SRC_STATE.attachedAudioName = '';
      SRC_STATE.attachedAudioBase64 = '';
      if (SRC_STATE.attachedAudioUrl) {
        URL.revokeObjectURL(SRC_STATE.attachedAudioUrl);
        SRC_STATE.attachedAudioUrl = '';
      }
      const box = document.getElementById('srcAttachedAudioBox');
      if (box) box.innerHTML = '<span class="atelier-caption">Chưa gắn file audio.</span>';
      this.runSmartHint();
    },
    async loadVibiStatus() {
      if (window.SunnyUiInspector?.getState?.().previewMode) return;
      const badge = document.getElementById('srcVibiCreditBadge');
      try {
        const st = await apiJson('/api/content/tts/status');
        if (window.SunnyUiInspector?.getState?.().previewMode) return;
        SRC_STATE.vibiConfigured = st.configured === true || st.connected === true;
        if (badge) {
          const credits = st.credit_balance ?? st.credits ?? st.remaining_credits;
          badge.textContent = SRC_STATE.vibiConfigured
            ? `🟢 Vibi PC-local · Đã kết nối${credits != null ? ' · ' + Number(credits).toLocaleString('en') + ' credits' : ''}`
            : '🟡 Vibi TTS · Chưa kết nối khóa';
        }
        await this.updateVibiVoices();
      } catch (_err) {
        if (window.SunnyUiInspector?.getState?.().previewMode) return;
        SRC_STATE.vibiConfigured = false;
        if (badge) badge.textContent = '🟡 Vibi TTS · Chưa kết nối';
        await this.updateVibiVoices();
      }
    },
    async _ensureVibiCatalog(provider) {
      if (!SRC_STATE.vibiConfigured) return { models: [], languages: [] };
      if (SRC_STATE.vibiModelsByProvider[provider]?.length) {
        return {
          models: SRC_STATE.vibiModelsByProvider[provider],
          languages: SRC_STATE.vibiLangsByProvider[provider] || []
        };
      }
      try {
        const cat = await apiJson(`/api/content/tts/catalog?provider=${encodeURIComponent(provider)}`);
        const models = cat.models || [];
        const languages = cat.languages || [];
        SRC_STATE.vibiModelsByProvider[provider] = models;
        SRC_STATE.vibiLangsByProvider[provider] = languages;
        return { models, languages };
      } catch (_err) {
        return { models: [], languages: [] };
      }
    },
    async updateVibiVoices() {
      const provider = document.getElementById('vibiProviderSel')?.value || 'elevenlabs';
      const sel = document.getElementById('vibiVoiceSel');
      if (!sel) return;
      if (!SRC_STATE.vibiConfigured) {
        SRC_STATE.vibiVoices = [];
        sel.innerHTML = '<option value="" disabled selected>Nhập Vibi API key để tải giọng…</option>';
        return;
      }
      try {
        const [res] = await Promise.all([
          apiJson(`/api/content/tts/voices?provider=${encodeURIComponent(provider)}`),
          this._ensureVibiCatalog(provider)
        ]);
        const items = res.voices || res.items || [];
        if (items.length) {
          SRC_STATE.vibiVoices = items;
          sel.innerHTML = items.map(v => `<option value="${esc(v.id || v.voice_id || '')}">${esc(v.name || v.label || v.id || '')}</option>`).join('');
          return;
        }
      } catch (_err) {
        // Handled cleanly below without hardcoded mock voices
      }
      SRC_STATE.vibiVoices = [];
      sel.innerHTML = '<option value="">(Chưa tải được danh sách giọng từ Vibi)</option>';
    },
    async previewVibiVoice() {
      const voiceId = document.getElementById('vibiVoiceSel')?.value || '';
      if (!voiceId) {
        window.showToast?.('Chưa có giọng đọc từ Vibi để nghe thử.');
        return;
      }
      const found = (SRC_STATE.vibiVoices || []).find(v => String(v.id || v.voice_id) === String(voiceId));
      const previewUrl = (found?.preview_url && found.preview_url.startsWith('/api/content/tts/preview/'))
        ? found.preview_url
        : `/api/content/tts/preview/${encodeURIComponent(voiceId)}`;
      try {
        if (window._sunnyVibiPreviewAudio) {
          window._sunnyVibiPreviewAudio.pause();
        }
        const audio = new Audio(previewUrl);
        window._sunnyVibiPreviewAudio = audio;
        await audio.play();
      } catch (_err) {
        window.showToast?.('Giọng đọc này chưa có file nghe thử mẫu trên Vibi.');
      }
    },
    async generateVibiAudio() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      if (SRC_STATE.vibiBusy) return;
      const txt = (document.getElementById('srcScriptTextarea')?.value || '').trim();
      if (!txt) { window.showToast?.('Nhập nội dung kịch bản trước khi tạo giọng Vibi!'); return; }
      const wrap = document.getElementById('srcVibiProgressWrap');
      const bar = document.getElementById('srcVibiProgressBar');
      const st = document.getElementById('srcVibiStatusText');
      const runBtn = document.getElementById('btnRunVibiTts');
      const emitVibiProgress = (pct, text, active = true) => {
        window.dispatchEvent(new CustomEvent('sunny:vibi-progress', {
          detail: { pct: Math.max(0, Math.min(100, Math.round(pct))), text: text || '', active: !!active }
        }));
      };
      let vibiSucceeded = false;
      SRC_STATE.vibiBusy = true;
      if (runBtn) runBtn.disabled = true;
      if (wrap) wrap.hidden = false;
      if (bar) bar.value = 15;
      if (st) st.textContent = 'Đang lấy báo giá (Quote) từ Vibi TTS…';
      emitVibiProgress(15, 'Báo giá Vibi TTS · 15%', true);
      try {
        const provider = document.getElementById('vibiProviderSel')?.value || 'elevenlabs';
        const voice_id = document.getElementById('vibiVoiceSel')?.value || '';
        if (!voice_id) throw new Error('Hãy kết nối Vibi và chọn một giọng đọc trước.');
        const { models, languages } = await this._ensureVibiCatalog(provider);
        const preferredModelId = provider === 'elevenlabs' ? 'eleven_v3' : (provider === 'minimax' ? 'speech-2.8-hd' : 'capcut');
        const modelObj = models.find(m => m.id === preferredModelId) || models[0];
        const model_id = modelObj?.id || preferredModelId;
        let language_code = 'vi';
        const modelLangs = Array.isArray(modelObj?.languages) ? modelObj.languages : [];
        if (modelLangs.length) {
          language_code = modelLangs.includes('vi') ? 'vi' : (modelLangs.includes('Vietnamese') ? 'Vietnamese' : modelLangs[0]);
        } else if (languages.length) {
          const viObj = languages.find(l => l.id === 'vi' || l.code === 'vi' || /viet/i.test(l.name || ''));
          language_code = viObj?.id || viObj?.code || languages[0]?.id || languages[0]?.code || 'vi';
        }
        const quote = await apiJson('/api/content/tts/quote', {
          method: 'POST',
          body: JSON.stringify({
            provider,
            model_id,
            voice_id,
            language_code,
            text: txt,
            speed: 1,
            stability: 0.5,
            pitch: 0
          })
        });
        const quoteId = quote.id || quote.quote_id;
        if (!quoteId) throw new Error('Vibi chưa trả về mã báo giá (quote_id).');
        if (bar) bar.value = 35;
        if (st) st.textContent = `Đã báo giá (~${quote.estimated_credits ?? '?'} credits) · Đang tạo giọng đọc…`;
        emitVibiProgress(35, 'Đang tạo giọng Vibi · 35%', true);

        const created = await apiJson('/api/content/tts/create', {
          method: 'POST',
          body: JSON.stringify({ quote_id: quoteId, confirmed: true })
        });
        const taskId = created.id || created.task_id || quoteId;
        if (bar) bar.value = 55;
        emitVibiProgress(55, 'Đang tổng hợp giọng · 55%', true);

        for (let tries = 0; tries < 60; tries++) {
          await new Promise(r => setTimeout(r, 1500));
          const poll = await apiJson(`/api/content/tts/tasks/${encodeURIComponent(taskId)}`);
          const t = poll.task || poll;
          const pct = Math.min(92, 55 + Math.round(tries * 1.2));
          if (bar) bar.value = pct;
          emitVibiProgress(pct, `Đang tổng hợp giọng · ${pct}%`, true);
          if (t.status === 'completed' || t.status === 'succeeded') {
            const url = t.audio_url || `/api/content/tts/audio/${encodeURIComponent(taskId)}`;
            const audioResp = await fetch(url);
            if (!audioResp.ok) throw new Error('Tạo xong nhưng chưa tải được tệp audio Vibi.');
            const blob = await audioResp.blob();
            if (!blob.size) throw new Error('Tệp audio Vibi rỗng.');
            const fname = t.file_name || t.audio_name || `Vibi_${String(taskId).slice(0, 8)}.mp3`;
            const audioFile = new File([blob], fname, { type: blob.type || 'audio/mpeg' });
            await this.attachLocalAudio(audioFile);
            if (bar) bar.value = 100;
            if (st) st.textContent = `✓ Đã tạo & đính kèm "${fname}"! Bấm Lưu vào NAS để ghi nhận.`;
            vibiSucceeded = true;
            emitVibiProgress(100, '✓ Đã tạo & gắn audio · 100%', true);
            this.setSingleMode('audio_full_broll', false);
            window.showToast?.(`✓ Đã tạo giọng Vibi TTS (${fname}) và gắn sẵn vào bài!`);
            return;
          }
          if (t.status === 'failed' || t.status === 'error') {
            throw new Error(t.error || t.message || 'Tạo giọng Vibi TTS thất bại.');
          }
        }
        throw new Error('Vibi TTS đang xử lý lâu hơn dự kiến — kiểm tra lại sau vài giây.');
      } catch (err) {
        if (st) st.textContent = `⚠ ${err.message}`;
        window.showToast?.(`⚠ ${err.message}`);
      } finally {
        SRC_STATE.vibiBusy = false;
        if (runBtn) runBtn.disabled = false;
        if (!vibiSucceeded) emitVibiProgress(0, st?.textContent || '', false);
      }
    },
    async checkTikTokViolation() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const txt = (document.getElementById('srcScriptTextarea')?.value || '').trim();
      if (!txt) { window.showToast?.('Nhập lời kịch bản trước khi kiểm tra vi phạm!'); return; }
      const box = document.getElementById('srcViolationBox');
      if (!box) return;
      box.hidden = false;
      box.innerHTML = '<span class="atelier-caption">Đang kiểm toán chính sách TikTok qua máy chủ…</span>';
      try {
        const res = await apiJson('/api/content/check-tiktok-draft', {
          method: 'POST',
          body: JSON.stringify({
            project_root: currentProjectRoot(),
            title: (document.getElementById('srcTitleInput')?.value || '').trim(),
            script: txt
          })
        });
        const audit = res.audit || res.result || res;
        const vList = audit.tiktok_violations || audit.violations || audit.issues || audit.hits || [];
        const safeRewrite = audit.tiktok_safe_script_suggestion || audit.safe_script || res.safe_script || '';
        const statusLabel = audit.tiktok_status_label || audit.risk_level || '';
        const safetyScore = audit.tiktok_safety_score != null ? ` · Điểm an toàn ${audit.tiktok_safety_score}/100` : '';
        if (!vList.length) {
          box.innerHTML = `<b style="color:#c5f0e2;">🛡️ ${esc(statusLabel || 'An toàn TikTok (0 cụm từ vi phạm chính sách)')}${esc(safetyScore)}</b>`;
          return;
        }
        SRC_STATE.prevScriptBeforeFix = txt;
        box.dataset.fixedText = safeRewrite || txt;
        box.innerHTML = `
          <div class="sw-between" style="flex-wrap:wrap; gap:8px;">
            <b style="color:#fde68a;">⚠ ${esc(statusLabel || ('Phát hiện ' + vList.length + ' điểm dễ bóp tương tác TikTok'))}${esc(safetyScore)}</b>
            <div class="mode-btn-row">
              ${safeRewrite ? '<button type="button" class="btn-3d btn-primary-3d" style="padding:4px 10px; font-size:11.5px;" onclick="window.SunnyScriptSource.applyFix()">✓ Áp dụng bản sửa an toàn</button>' : ''}
              <button type="button" class="btn-3d" style="padding:4px 10px; font-size:11.5px;" onclick="window.SunnyScriptSource.undoFix()">↩ Hoàn tác</button>
            </div>
          </div>
          <ul style="margin:6px 0 0 18px; font-size:12px; color:#dce8f2;">
            ${vList.map(v => `<li><b>${esc(v.matched_phrase || v.term || v.category_label || v.category)}</b> (${esc(v.severity_label || v.category_label || '')}): ${esc(v.policy_reason || v.reason || v.detail || '')}${v.safe_rewrite || v.suggestion ? ` → <i>${esc(v.safe_rewrite || v.suggestion)}</i>` : ''}</li>`).join('')}
          </ul>`;
      } catch (err) {
        box.innerHTML = `<span style="color:#fca5a5;">⚠ ${esc(err.message)}</span>`;
      }
    },
    applyFix() {
      const fixed = document.getElementById('srcViolationBox')?.dataset.fixedText;
      if (fixed) {
        const el = document.getElementById('srcScriptTextarea');
        if (el) el.value = fixed;
        window.showToast?.('✓ Đã áp dụng bản kịch bản an toàn TikTok!');
      }
    },
    undoFix() {
      if (SRC_STATE.prevScriptBeforeFix) {
        const el = document.getElementById('srcScriptTextarea');
        if (el) el.value = SRC_STATE.prevScriptBeforeFix;
        window.showToast?.('Đã hoàn tác về lời gốc!');
      }
    },
    async runDailyComplianceScan() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      try {
        window.showToast?.('🔍 Đang chạy quét phân tích toàn bộ kịch bản hôm nay…');
        await apiJson('/api/content/run-daily-scan', {
          method: 'POST',
          body: JSON.stringify({
            project_root: currentProjectRoot(),
            production_date: currentProdDate()
          })
        });
        await window.loadEditorLiveState?.(false);
        window.showToast?.('✓ Đã rà soát toàn bộ kịch bản hôm nay!');
      } catch (err) {
        window.showToast?.(`⚠ ${err.message}`);
      }
    },
    async resetSingleForm(switchToToday = false) {
      SRC_STATE.editingId = '';
      SRC_STATE.expectedUpdatedAt = '';
      SRC_STATE.requestId = '';
      SRC_STATE.manualModePicked = false;
      const t = document.getElementById('srcTitleInput');
      const s = document.getElementById('srcScriptTextarea');
      const v = document.getElementById('srcViolationBox');
      const eb = document.getElementById('srcEditingBanner');
      const sb = document.getElementById('btnSaveSingleNas');
      if (t) t.value = '';
      if (s) s.value = '';
      if (v) v.hidden = true;
      if (eb) eb.hidden = true;
      this.clearAudio();
      if (switchToToday && isViewingPastDate()) {
        const today = todayLocalDate();
        MODE_STATE.audio.activeCid = '';
        const inp = document.getElementById('shootDateInput');
        if (inp) inp.value = today;
        window.updateEditorDateMode?.();
        const activeTitle = document.getElementById('m2ActiveScriptTitle');
        if (activeTitle) activeTitle.textContent = 'Tạo bài mới';
        if (sb) sb.textContent = '💾 Lưu bài & gắn Audio';
        await window.loadEditorLiveState?.(false);
        window.showToast?.(`📅 Đã chuyển sang hôm nay (${today}) để tạo bài mới.`);
      } else {
        const activeTitle = document.getElementById('m2ActiveScriptTitle');
        if (activeTitle && !MODE_STATE?.audio?.activeCid) activeTitle.textContent = 'Tạo bài mới';
        if (sb) {
          sb.textContent = isViewingPastDate()
            ? `💾 Lưu bài mới (→ hôm nay ${todayLocalDate()})`
            : '💾 Lưu bài & gắn Audio';
        }
      }
    },
    editContentItem(cid) {
      const c = liveContents().find(x => x.content_id === cid);
      if (!c) return;
      SRC_STATE.editingId = c.content_id;
      SRC_STATE.expectedUpdatedAt = c.updated_at || c.created_at || '';
      SRC_STATE.requestId = makeReqId();
      SRC_STATE.manualModePicked = true;
      this.clearAudio();
      const t = document.getElementById('srcTitleInput');
      const s = document.getElementById('srcScriptTextarea');
      const eb = document.getElementById('srcEditingBanner');
      const ebt = document.getElementById('srcEditingBannerText');
      const sb = document.getElementById('btnSaveSingleNas');
      if (t) t.value = c.title || c.audio_name || '';
      if (s) s.value = c.script || '';
      if (eb) eb.hidden = false;
      const linkObj = LIVE.state?.source_workspace?.links?.[cid];
      const brollCnt = (Array.isArray(linkObj) ? linkObj : (linkObj?.source_hashes || c.source_hashes || [])).length;
      if (ebt) ebt.innerHTML = `✏️ Đang sửa: <b>${esc(c.title || cid)}</b> (giữ nguyên ${brollCnt} B-roll đã gắn)`;
      if (sb) sb.textContent = '💾 Cập nhật bài & gắn Audio';
      this.setSingleMode(c.production_mode || 'audio_full_broll', true);
      window.SunnyModes?.selectScript?.('create', cid);
      document.getElementById('srcTitleInput')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      window.showToast?.(`Đang mở "${c.title || cid}" — chỉnh lời thoại, tải Audio hoặc chọn B-roll bên dưới!`);
    },
    async deleteContentItem(cid) {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const c = liveContents().find(x => x.content_id === cid);
      const label = c?.title || cid;
      if (!window.confirm(`Xóa kịch bản "${label}" (${cid.slice(0, 12)}) khỏi NAS? Thao tác này không xóa video B-roll gốc trong kho.`)) return;
      try {
        await apiJson('/api/content/delete', {
          method: 'POST',
          body: JSON.stringify({
            project_root: currentProjectRoot(),
            production_date: currentProdDate(),
            content_id: cid
          })
        });
        if (SRC_STATE.editingId === cid) this.resetSingleForm();
        await window.loadEditorLiveState?.(false);
        this.renderDailyList();
        window.showToast?.(`🗑️ Đã xóa bài "${label}" khỏi danh sách ngày.`);
      } catch (err) {
        window.showToast?.(`⚠ ${err.message}`);
      }
    },
    async saveSingleToNas() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      if (SRC_STATE.saving) return;
      const title = (document.getElementById('srcTitleInput')?.value || '').trim();
      const script = (document.getElementById('srcScriptTextarea')?.value || '').trim();
      const hasLocalAudio = Boolean(SRC_STATE.attachedFile);
      if (!script && !hasLocalAudio && !SRC_STATE.editingId) {
        window.showToast?.('Chọn file Audio / .MOV hoặc nhập Kịch bản trước khi lưu!');
        return;
      }
      if (SRC_STATE.editingId && !script && !hasLocalAudio) {
        window.showToast?.('Nhập nội dung Kịch bản mới hoặc chọn file Audio để cập nhật!');
        return;
      }
      const saveBtn = document.getElementById('btnSaveSingleNas');
      const prevBtnText = saveBtn ? saveBtn.textContent : '';
      SRC_STATE.saving = true;
      if (saveBtn) {
        saveBtn.disabled = true;
        saveBtn.textContent = SRC_STATE.attachedFile ? '⏳ Đang tải Audio & lưu NAS…' : '⏳ Đang lưu lên NAS…';
      }
      try {
        if (!SRC_STATE.requestId) SRC_STATE.requestId = makeReqId();
        let stagedAudioPath = '';
        if (SRC_STATE.attachedFile) {
          stagedAudioPath = await uploadRawAudioFile(SRC_STATE.attachedFile);
        }
        const isEdit = !!SRC_STATE.editingId;
        const today = todayLocalDate();
        const viewedDate = currentProdDate();
        const targetDate = isEdit ? viewedDate : today;
        const switchedToToday = !isEdit && isPastIsoDate(viewedDate);
        const endpoint = isEdit
          ? (stagedAudioPath ? '/api/content/attach-audio' : '/api/content/update-script')
          : '/api/content/submit-single';
        const payload = {
          project_root: currentProjectRoot(),
          production_date: targetDate,
          title,
          script,
          sku_id: document.getElementById('srcSkuSelect')?.value || '',
          audio_path: stagedAudioPath,
          audio_name: SRC_STATE.attachedAudioName || '',
          content_id: SRC_STATE.editingId || '',
          expected_updated_at: SRC_STATE.expectedUpdatedAt || '',
          request_id: SRC_STATE.requestId
        };
        const res = await apiJson(endpoint, {
          method: 'POST',
          body: JSON.stringify(payload)
        });
        const savedTitle = res.result?.title || title || SRC_STATE.attachedAudioName || 'Bài mới';
        const autoPending = Boolean(res.result?.title_auto_pending);
        const cid = res.result?.content_id || SRC_STATE.editingId || res.content_id || res.packet?.content_id;
        const modeToSave = stagedAudioPath ? 'audio_full_broll' : SRC_STATE.singleMode;
        if (cid) {
          await apiJson('/api/content/set-production-mode', {
            method: 'POST',
            body: JSON.stringify({
              project_root: currentProjectRoot(),
              content_id: cid,
              production_mode: modeToSave
            })
          }).catch(() => {});
        }
        if (switchedToToday) {
          const inp = document.getElementById('shootDateInput');
          if (inp) inp.value = today;
          MODE_STATE.audio.activeCid = '';
          window.updateEditorDateMode?.();
        }
        await this.resetSingleForm(false);
        await window.loadEditorLiveState?.(false);
        if (cid) window.SunnyModes?.selectScript?.('create', cid);
        const dateTag = switchedToToday ? ` (đã chuyển sang hôm nay ${today})` : '';
        if (autoPending) {
          window.showToast?.(`✓ Đã lưu "${savedTitle}"${dateTag} — sẽ tự đặt tiêu đề sau khi nghe xong audio!`);
          setTimeout(() => { window.loadEditorLiveState?.(false); }, 4500);
        } else {
          window.showToast?.(isEdit
            ? `✓ Đã cập nhật "${savedTitle}"${stagedAudioPath ? ' kèm Audio' : ''} — chọn B-roll & bấm Dựng 8 bước bên dưới!`
            : `✓ Đã lưu "${savedTitle}"${stagedAudioPath ? ' kèm Audio' : ''}${dateTag} — chọn B-roll & bấm Dựng 8 bước bên dưới!`);
        }
      } catch (err) {
        window.showToast?.(`⚠ ${err.message}`);
      } finally {
        SRC_STATE.saving = false;
        if (saveBtn) {
          saveBtn.disabled = false;
          if (!SRC_STATE.editingId) {
            saveBtn.textContent = isViewingPastDate()
              ? `💾 Lưu bài mới (→ hôm nay ${todayLocalDate()})`
              : '💾 Lưu bài & gắn Audio';
          } else if (prevBtnText) saveBtn.textContent = prevBtnText;
        }
      }
    },
    addBatchFiles(files) {
      [...files].forEach((f, i) => {
        const isAudio = /\.(wav|mp3|m4a|aac|flac|ogg|mov|mp4|m4v|mkv|webm)$/i.test(f.name);
        const base = f.name.replace(/\.[^.]+$/, '');
        let row = SRC_STATE.batchItems.find(x => x.base === base);
        if (!row) {
          row = {
            id: 'bf_' + Date.now() + '_' + i,
            base,
            title: base,
            txtFile: null,
            audioFile: null,
            txt: '',
            audio: '',
            mode: 'audio_full_broll',
            hint: 'Tự ghép cặp theo tên'
          };
          SRC_STATE.batchItems.push(row);
        }
        if (isAudio) {
          row.audioFile = f;
          row.audio = f.name;
          row.mode = 'audio_full_broll';
          row.hint = 'Khớp file Audio → Audio 100% B-roll';
        } else {
          row.txtFile = f;
          row.txt = f.name;
        }
      });
      this.renderBatchList();
    },
    toggleBatchMode(id) {
      const r = SRC_STATE.batchItems.find(x => x.id === id);
      if (r) {
        r.mode = r.mode === 'talking_head_broll' ? 'audio_full_broll' : 'talking_head_broll';
        this.renderBatchList();
      }
    },
    renderBatchList() {
      const box = document.getElementById('srcBatchListBox');
      const btn = document.getElementById('btnSubmitBatchNas');
      if (btn) btn.disabled = !SRC_STATE.batchItems.length;
      if (!box) return;
      if (!box.dataset.delegatedBound) {
        box.dataset.delegatedBound = '1';
        box.addEventListener('click', ev => {
          const targetBtn = ev.target.closest('button[data-batch-action="toggle-mode"]');
          if (!targetBtn || !box.contains(targetBtn)) return;
          const id = targetBtn.dataset.batchId || '';
          if (id) window.SunnyScriptSource.toggleBatchMode(id);
        });
      }
      box.innerHTML = SRC_STATE.batchItems.length
        ? SRC_STATE.batchItems.map(r => `
            <div class="storyboard-row">
              <div><span class="badge-3d ${r.audio ? 'badge-stock' : 'badge-need'}">${r.audio ? 'TXT + Audio' : 'Chỉ TXT'}</span></div>
              <div><strong>${esc(r.title)}</strong><div class="atelier-caption" style="margin:2px 0 0;">${esc(r.txt || '—')} · ${esc(r.audio || 'Chưa có Audio')} · <i>${esc(r.hint)}</i></div></div>
              <button type="button" class="storyboard-role-btn" data-role="${r.mode === 'talking_head_broll' ? 'broll_overlay' : 'speaker_showing_product'}" data-batch-action="toggle-mode" data-batch-id="${esc(r.id)}">${r.mode === 'talking_head_broll' ? '🎬 Người nói + B-roll' : '🎙️ Audio + 100% B-roll'}</button>
            </div>`).join('')
        : '<p class="atelier-caption">Chưa chọn tệp lô. Bấm <b>+ Chọn nhiều file (.txt + audio)</b> để tự động ghép cặp theo tên.</p>';
    },
    async submitBatchToNas() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      if (!SRC_STATE.batchItems.length || SRC_STATE.saving) return;
      const btn = document.getElementById('btnSubmitBatchNas');
      SRC_STATE.saving = true;
      if (btn) btn.disabled = true;
      let okCount = 0;
      const targetToday = todayLocalDate();
      const switchedBatch = isPastIsoDate(currentProdDate());
      try {
        for (const r of SRC_STATE.batchItems) {
          const scriptText = r.txtFile ? await r.txtFile.text() : '';
          const stagedAudioPath = r.audioFile ? await uploadRawAudioFile(r.audioFile) : '';
          const res = await apiJson('/api/content/submit-single', {
            method: 'POST',
            body: JSON.stringify({
              project_root: currentProjectRoot(),
              production_date: targetToday,
              title: r.title,
              script: scriptText || r.title,
              audio_path: stagedAudioPath,
              audio_name: r.audio || '',
              request_id: r.requestId || (r.requestId = makeReqId())
            })
          });
          const cid = res.result?.content_id || res.content_id || res.packet?.content_id;
          if (cid) {
            await apiJson('/api/content/set-production-mode', {
              method: 'POST',
              body: JSON.stringify({
                project_root: currentProjectRoot(),
                content_id: cid,
                production_mode: stagedAudioPath ? 'audio_full_broll' : r.mode
              })
            }).catch(() => {});
          }
          okCount += 1;
        }
        SRC_STATE.batchItems = [];
        if (switchedBatch) {
          const inp = document.getElementById('shootDateInput');
          if (inp) inp.value = targetToday;
          window.updateEditorDateMode?.();
        }
        await window.loadEditorLiveState?.(false);
        this.setSubTab('list');
        window.showToast?.(`✓ Đã gửi hàng loạt ${okCount} bài vào ngày ${targetToday}!`);
      } catch (err) {
        window.showToast?.(`⚠ Đã gửi ${okCount} bài, lỗi: ${err.message}`);
      } finally {
        SRC_STATE.saving = false;
        if (btn) btn.disabled = !SRC_STATE.batchItems.length;
      }
    },
    setListFilter(f) {
      SRC_STATE.listFilter = f;
      document.querySelectorAll('[data-src-filter]').forEach(b =>
        b.classList.toggle('is-active', b.getAttribute('data-src-filter') === f)
      );
      this.renderDailyList();
    },
    async toggleContentMode(cid) {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const c = liveContents().find(x => x.content_id === cid);
      if (!c) return;
      const next = c.production_mode === 'talking_head_broll' ? 'audio_full_broll' : 'talking_head_broll';
      try {
        await apiJson('/api/content/set-production-mode', {
          method: 'POST',
          body: JSON.stringify({
            project_root: currentProjectRoot(),
            content_id: cid,
            production_mode: next
          })
        });
        c.production_mode = next;
        window.SunnyModes?.onStateUpdated?.(LIVE.state);
        this.renderDailyList();
        window.showToast?.(`✓ Đã đổi dạng dựng → ${next === 'talking_head_broll' ? '🎬 Người nói + B-roll' : '🎙️ Audio + 100% B-roll'} (giữ nguyên script_hash)!`);
      } catch (err) {
        window.showToast?.(`⚠ ${err.message}`);
      }
    },
    jumpToBuildTab(cid) {
      const c = liveContents().find(x => x.content_id === cid);
      if (!c) return;
      const advDrawer = document.getElementById('createAdvancedDrawer');
      if (advDrawer) advDrawer.open = false;
      window.SunnyModes?.switchMode('create', cid);
    },
    renderDailyList() {
      const box = document.getElementById('srcDailyListBox');
      if (!box) return;
      if (!box.dataset.delegatedBound) {
        box.dataset.delegatedBound = '1';
        box.addEventListener('click', ev => {
          const btn = ev.target.closest('button[data-daily-action]');
          if (!btn || !box.contains(btn)) return;
          const cid = btn.dataset.cid || '';
          const act = btn.dataset.dailyAction || '';
          if (!cid) return;
          if (act === 'edit') window.SunnyScriptSource.editContentItem(cid);
          else if (act === 'toggle-mode') window.SunnyScriptSource.toggleContentMode(cid);
          else if (act === 'jump') window.SunnyScriptSource.jumpToBuildTab(cid);
          else if (act === 'delete') window.SunnyScriptSource.deleteContentItem(cid);
        });
      }
      const q = (document.getElementById('srcListSearch')?.value || '').trim().toLowerCase();
      const rows = liveContents().filter(c => {
        const pm = c.production_mode || (c.has_audio ? 'audio_full_broll' : 'talking_head_broll');
        return (SRC_STATE.listFilter === 'all' || pm === SRC_STATE.listFilter) &&
          (!q || (String(c.title || '') + ' ' + String(c.script_preview || '')).toLowerCase().includes(q));
      });
      const linksMap = LIVE.state?.source_workspace?.links || {};
      box.innerHTML = rows.map(c => {
        const pm = c.production_mode || 'audio_full_broll';
        const hasAudio = c.has_audio !== false && !!c.audio_name;
        const linkObj = linksMap[c.content_id];
        const linkedCnt = (Array.isArray(linkObj) ? linkObj : (linkObj?.source_hashes || c.source_hashes || [])).length;
        return `
          <div class="storyboard-row">
            <div style="display:flex; flex-direction:column; gap:4px; align-items:flex-start;">
              <span class="badge-3d ${hasAudio ? 'badge-stock' : 'badge-need'}">${hasAudio ? ((Number(c.duration_us || 0) / 1e6).toFixed(1) + 's Audio') : 'Chờ Audio'}</span>
              <span class="atelier-caption" style="margin:0; font-size:11px; color:${linkedCnt ? '#8be8d5' : '#8da5bc'};">🎞️ ${linkedCnt} B-roll</span>
            </div>
            <div>
              <strong style="color:#f7efe0;">${esc(c.title || c.audio_name || c.content_id)}</strong>
              <span class="mono" style="font-size:10.5px; color:#7f9ab3; margin-left:6px;">${esc(c.content_id.slice(0, 12))}</span>
              <div class="atelier-caption" style="margin:3px 0 0;">${esc((c.script_preview || '').slice(0, 120))}</div>
            </div>
            <div class="mode-btn-row" style="flex-wrap:wrap; justify-content:flex-end;">
              <button type="button" class="btn-3d" style="padding:5px 9px; font-size:11.5px;" data-daily-action="edit" data-cid="${esc(c.content_id)}" title="Sửa lời hoặc gắn/tạo giọng Vibi cho bài này">${hasAudio ? '✏️ Sửa / Đổi Audio' : '🎙️ Gắn Audio'}</button>
              <button type="button" class="storyboard-role-btn" data-role="${pm === 'talking_head_broll' ? 'broll_overlay' : 'speaker_showing_product'}" data-daily-action="toggle-mode" data-cid="${esc(c.content_id)}" title="Bấm để đổi nhanh dạng dựng">${pm === 'talking_head_broll' ? '🎬 Người nói + B-roll' : '🎙️ Audio + 100% B-roll'}</button>
              <button type="button" class="btn-3d btn-primary-3d" style="padding:5px 10px; font-size:11.5px;" data-daily-action="jump" data-cid="${esc(c.content_id)}">Mở dựng →</button>
              <button type="button" class="btn-3d" style="padding:5px 8px; font-size:11px; color:#fca5a5;" data-daily-action="delete" data-cid="${esc(c.content_id)}" title="Xóa bài này khỏi NAS">🗑️</button>
            </div>
          </div>`;
      }).join('') || '<p class="atelier-caption">Chưa có kịch bản nào cho ngày đang chọn.</p>';
    }
  };

  // =========================================================================
  // 3. OPEN SKILL MANAGER CONTROLLER (/api/editor/skills*)
  // =========================================================================
  const SKILLS_STATE = {
    skills: [],
    loading: false,
    busy: false,
    lastOutput: ''
  };

  window.SunnySkillsManager = {
    async refresh() {
      if (window.SunnyUiInspector?.getState?.().previewMode) return;
      const box = document.getElementById('skillsRegistryList');
      if (!box) return;
      SKILLS_STATE.loading = true;
      try {
        const res = await apiJson('/api/editor/skills');
        if (window.SunnyUiInspector?.getState?.().previewMode) {
          SKILLS_STATE.loading = false;
          return;
        }
        SKILLS_STATE.skills = Array.isArray(res.skills) ? res.skills : [];
      } catch (err) {
        if (window.SunnyUiInspector?.getState?.().previewMode) {
          SKILLS_STATE.loading = false;
          return;
        }
        box.innerHTML = `<p class="atelier-caption" style="color:#fca5a5;">⚠ ${esc(err.message)}</p>`;
        SKILLS_STATE.loading = false;
        return;
      }
      SKILLS_STATE.loading = false;
      this.render();
    },
    render() {
      const box = document.getElementById('skillsRegistryList');
      const badge = document.getElementById('skillsCountBadge');
      const outEl = document.getElementById('skillsRunOutput');
      if (badge) {
        const enabledCnt = SKILLS_STATE.skills.filter(s => s.enabled).length;
        badge.textContent = `${enabledCnt}/${SKILLS_STATE.skills.length} đang bật`;
      }
      if (outEl) {
        outEl.hidden = !SKILLS_STATE.lastOutput;
        outEl.textContent = SKILLS_STATE.lastOutput;
      }
      if (!box) return;
      if (!box.dataset.delegatedBound) {
        box.dataset.delegatedBound = '1';
        box.addEventListener('change', ev => {
          const chk = ev.target.closest('input.skill-toggle-chk[data-skill-id]');
          if (!chk || !box.contains(chk)) return;
          const sid = chk.dataset.skillId || '';
          if (sid) window.SunnySkillsManager.toggle(sid, chk.checked);
        });
        box.addEventListener('click', ev => {
          const btn = ev.target.closest('button[data-skill-action][data-skill-id]');
          if (!btn || !box.contains(btn)) return;
          const sid = btn.dataset.skillId || '';
          const act = btn.dataset.skillAction || '';
          if (!sid) return;
          if (act === 'unregister') window.SunnySkillsManager.unregister(sid);
          else if (act === 'run') window.SunnySkillsManager.run(sid);
        });
      }
      if (!SKILLS_STATE.skills.length) {
        box.innerHTML = '<p class="atelier-caption">Chưa có kỹ năng nào được nạp từ SkillRegistry.</p>';
        return;
      }
      const activeDraftKey = window.SunnyEmbeddedTimeline?.getActiveDraftKey?.() || '';
      const friendlySkillMeta = {
        silence_trim: { name: 'Cắt khoảng lặng thông minh', badge: 'Bước 2 · Giọng đọc', desc: 'Tự động cắt bỏ đoạn im lặng và hơi thừa để nhịp nói gọn, không bị khựng.' },
        auto_captions: { name: 'Tạo phụ đề tự động', badge: 'Bước 3 · Phụ đề', desc: 'Tách câu từ giọng đọc và căn khớp từng nhịp xuất hiện trên khung 9:16.' },
        broll_smart_cut: { name: 'Ghép B-roll theo nhịp thoại', badge: 'Bước 4 · Video B-roll', desc: 'Chọn đoạn B-roll phù hợp nhất với từng câu nói, tránh lặp góc quay.' },
        skin_retouch_lut: { name: 'Chỉnh màu da & ánh sáng trang sức', badge: 'Bước 5 · Màu sắc & Da', desc: 'Làm mịn da tự nhiên và giữ ánh kim cương/vàng không bị bệt màu.' },
        dynamic_transitions: { name: 'Chuyển cảnh tự động', badge: 'Bước 6 · Chuyển cảnh', desc: 'Chèn chuyển cảnh mượt giữa các đoạn B-roll theo nhịp video.' },
        sfx_auto_layer: { name: 'Thêm hiệu ứng âm thanh (SFX)', badge: 'Bước 7 · Âm thanh', desc: 'Đặt tiếng whoosh, chime nhấn điểm sản phẩm đúng khớp chuyển cảnh.' },
        animation_pack: { name: 'Hiệu ứng chữ & chuyển động ảnh', badge: 'Bước 8 · Hiệu ứng chữ', desc: 'Tạo chuyển động mở/đóng mượt cho chữ tiêu đề, phụ đề và video.' }
      };
      box.innerHTML = SKILLS_STATE.skills.map(sk => {
        const hooks = Array.isArray(sk.hooks) && sk.hooks.length ? sk.hooks : ['workbench_action'];
        const sid = esc(sk.id);
        const meta = friendlySkillMeta[sk.id] || {};
        const displayName = meta.name || sk.name || sk.id;
        const displayDesc = meta.desc || sk.description || sk.id;
        const badgeText = meta.badge || (sk.builtin ? 'Tự động 8 bước' : 'Kỹ năng ngoài');
        return `
          <article class="skill-card ${sk.enabled ? 'is-enabled' : ''}" data-skill-id="${sid}">
            <div class="skill-card-head">
              <div>
                <div class="skill-card-badges">
                  <strong style="color:#f6efe0;">${esc(displayName)}</strong>
                  <span class="badge-3d ${sk.builtin ? 'badge-stock' : 'badge-need'}" style="font-size:10.5px; padding:1px 7px;">${esc(badgeText)}</span>
                  ${sk.requires_ai ? '<span class="skill-hook-pill">✨ Dùng AI</span>' : ''}
                </div>
                <p class="atelier-caption" style="margin:4px 0 0;">${esc(displayDesc)}</p>
              </div>
              <div class="mode-btn-row">
                <label class="toggle-pill-3d" style="padding:4px 9px; font-size:11.5px;">
                  <input type="checkbox" class="skill-toggle-chk" data-skill-id="${sid}" ${sk.enabled ? 'checked' : ''} ${SKILLS_STATE.busy ? 'disabled' : ''}>
                  <span>${sk.enabled ? 'Đang bật' : 'Đang tắt'}</span>
                </label>
                ${!sk.builtin ? `<button type="button" class="btn-3d" style="padding:4px 9px; font-size:11px; color:#fca5a5;" ${SKILLS_STATE.busy ? 'disabled' : ''} data-skill-action="unregister" data-skill-id="${sid}">Gỡ</button>` : ''}
              </div>
            </div>
            <details class="skill-tech-details">
              <summary>Tùy chọn chạy riêng kỹ năng (${esc(sk.id)} · v${esc(sk.version || '1.0.0')})</summary>
              <div class="skill-run-row" style="margin-top:8px;">
                <select class="select-3d mono skill-hook-select" id="skillHook_${sid}" style="max-width:170px; font-size:11.5px;">
                  ${hooks.map(h => `<option value="${esc(h)}">${esc(h)}</option>`).join('')}
                </select>
                <input type="text" class="input-3d mono skill-params-input" id="skillParams_${sid}" placeholder='Tham số nâng cao JSON (tùy chọn)' style="flex:1; min-width:140px; font-size:11.5px;">
                <button type="button" class="btn-3d btn-secondary-3d" style="padding:5px 10px; font-size:11.5px;" ${SKILLS_STATE.busy || !sk.enabled ? 'disabled' : ''} data-skill-action="run" data-skill-id="${sid}">▶ Chạy${activeDraftKey ? ' trên Timeline đang mở' : ''}</button>
              </div>
            </details>
          </article>`;
      }).join('');
    },
    async toggle(skillId, enabled) {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      SKILLS_STATE.busy = true;
      try {
        const res = await apiJson('/api/editor/skills/toggle', {
          method: 'POST',
          body: JSON.stringify({ skill_id: skillId, enabled: !!enabled })
        });
        const idx = SKILLS_STATE.skills.findIndex(s => s.id === skillId);
        if (idx >= 0 && res.skill) SKILLS_STATE.skills[idx] = res.skill;
        else await this.refresh();
        window.showToast?.(`✓ Skill ${skillId}: ${enabled ? 'Đã bật' : 'Đã tắt'}.`);
      } catch (err) {
        window.showToast?.(`⚠ ${err.message}`);
      } finally {
        SKILLS_STATE.busy = false;
        this.render();
      }
    },
    async register() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const inp = document.getElementById('skillRegisterPath');
      const chk = document.getElementById('skillRegisterEnable');
      const path = (inp?.value || '').trim();
      if (!path) {
        window.showToast?.('Nhập đường dẫn thư mục hoặc repo skill chứa skill.json!');
        return;
      }
      SKILLS_STATE.busy = true;
      this.render();
      try {
        const res = await apiJson('/api/editor/skills/register', {
          method: 'POST',
          body: JSON.stringify({ path, enable: chk ? !!chk.checked : true })
        });
        if (inp) inp.value = '';
        await this.refresh();
        window.showToast?.(`✓ Đã nạp skill "${res.skill?.name || res.skill?.id || path}"!`);
      } catch (err) {
        window.showToast?.(`⚠ ${err.message}`);
      } finally {
        SKILLS_STATE.busy = false;
        this.render();
      }
    },
    async unregister(skillId) {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      if (!window.confirm(`Gỡ skill mở rộng "${skillId}" khỏi danh sách? (Tệp trên ổ đĩa vẫn giữ nguyên.)`)) return;
      SKILLS_STATE.busy = true;
      this.render();
      try {
        await apiJson('/api/editor/skills/unregister', {
          method: 'POST',
          body: JSON.stringify({ skill_id: skillId })
        });
        await this.refresh();
        window.showToast?.(`✓ Đã gỡ skill "${skillId}" khỏi registry.`);
      } catch (err) {
        window.showToast?.(`⚠ ${err.message}`);
      } finally {
        SKILLS_STATE.busy = false;
        this.render();
      }
    },
    async run(skillId) {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const listBox = document.getElementById('skillsRegistryList');
      const card = listBox
        ? Array.from(listBox.querySelectorAll('.skill-card')).find(el => el.dataset.skillId === skillId)
        : null;
      const hook = card?.querySelector('.skill-hook-select')?.value || document.getElementById(`skillHook_${skillId}`)?.value || 'workbench_action';
      const rawParams = (card?.querySelector('.skill-params-input')?.value || document.getElementById(`skillParams_${skillId}`)?.value || '').trim();
      let params = {};
      if (rawParams) {
        try {
          params = JSON.parse(rawParams);
        } catch (_e) {
          window.showToast?.('⚠ Params JSON chưa hợp lệ.');
          return;
        }
      }
      const draftKey = window.SunnyEmbeddedTimeline?.getActiveDraftKey?.() || '';
      const activeDraft = window.SunnyEmbeddedTimeline?.getCurrentDraft?.() || null;
      const body = { skill_id: skillId, hook, params };
      if (draftKey) body.draft_key = draftKey;
      if (activeDraft) body.draft = activeDraft;

      SKILLS_STATE.busy = true;
      this.render();
      try {
        const res = await apiJson('/api/editor/skills/run', {
          method: 'POST',
          body: JSON.stringify(body)
        });
        const out = res.result || res;
        SKILLS_STATE.lastOutput = JSON.stringify(out, null, 2).slice(0, 1400);
        if (out.draft && draftKey && window.SunnyEmbeddedTimeline?.applyExternalDraftUpdate) {
          window.SunnyEmbeddedTimeline.applyExternalDraftUpdate(out.draft, `Skill ${skillId} (${hook})`);
        } else if (draftKey && window.SunnyEmbeddedTimeline?.loadDraftDetail) {
          await window.SunnyEmbeddedTimeline.loadDraftDetail(draftKey);
          window.SunnyEmbeddedTimeline.renderAll?.();
        }
        window.showToast?.(`✓ Đã chạy skill ${skillId} [${hook}]!`);
      } catch (err) {
        SKILLS_STATE.lastOutput = `Lỗi chạy ${skillId}: ${err.message}`;
        window.showToast?.(`⚠ ${err.message}`);
      } finally {
        SKILLS_STATE.busy = false;
        this.render();
      }
    }
  };

  // =========================================================================
  // 4. UNIFIED 2-TAB CONTROLLER (create | timeline) + Compat Aliases
  // =========================================================================
  const MODE_STATE = {
    active: 'create',
    audio: { activeCid: '', cuts: [] },
    copilot: { files: [], plan: null }
  };

  let _quickSaveQueue = Promise.resolve();

  async function ensureSettingsDraftLoaded(forceFresh = false) {
    if (!forceFresh) {
      const cached = window.getCachedSettingsDraftCopy?.();
      if (cached) return cached;
    }
    const data = await apiJson('/api/settings/full');
    window.syncExternalSettingsSave?.(data, null);
    return JSON.parse(JSON.stringify(data.configuration));
  }

  async function saveSettingsDraftDirect(cfg) {
    const payloadCfg = JSON.parse(JSON.stringify(cfg));
    if (payloadCfg.automation?.presentation) {
      if (!payloadCfg.automation.presentation.stickers || !payloadCfg.automation.presentation.stickers.length) {
        payloadCfg.automation.presentation.stickers = null;
      }
      if (payloadCfg.automation.presentation.captions && 'highlight' in payloadCfg.automation.presentation.captions) {
        delete payloadCfg.automation.presentation.captions.highlight;
      }
    }
    const res = await apiJson('/api/settings/save', {
      method: 'POST',
      body: JSON.stringify({
        expected_version: cfg.version,
        configuration: payloadCfg
      })
    });
    if (res.settings) {
      window.syncExternalSettingsSave?.(res.settings, res.curated_transitions || null);
    }
    return res;
  }

  window.SunnyModes = {
    onStateUpdated(data) {
      LIVE.state = data;
      window.SunnyStudioLiveState = data;
      const contents = data.contents || [];
      const cEl = document.getElementById('modeTabCreateCount') || document.getElementById('modeTabAudioCount');
      if (cEl) cEl.textContent = contents.length ? `${contents.length} bài hôm nay · B-roll · Dựng 8 bước` : 'Audio · Kịch bản · B-roll · Dựng 8 bước';
      const tEl = document.getElementById('modeTabTimelineCount');
      const drafts = window.SunnyEmbeddedTimeline?.getDrafts?.() || [];
      if (tEl && drafts.length) tEl.textContent = `${drafts.length} bản dựng · Xem trước 9:16 · Mở CapCut`;
      this.renderModeScriptList('create');
      const isOldDate = isPastIsoDate(data?.production_date);
      if (MODE_STATE.active === 'create') {
        const list = liveContents();
        const currentExists = MODE_STATE.audio.activeCid && list.some(c => c.content_id === MODE_STATE.audio.activeCid);
        if (!currentExists) {
          if (!isOldDate && list.length) {
            const wanted = list.find(c => c.has_audio !== false)?.content_id || list[0]?.content_id;
            if (wanted) this.selectScript('create', wanted);
          } else {
            MODE_STATE.audio.activeCid = '';
            const titleEl = document.getElementById('m2ActiveScriptTitle');
            if (titleEl) {
              titleEl.textContent = isOldDate
                ? `Đang xem ngày cũ (${data.production_date}) — chọn 1 bài cũ trong Danh sách bài để gắn B-roll`
                : 'Tạo bài mới';
            }
          }
        }
      }
      window.SunnyScriptSource?.runSmartHint?.();
      this.populateCopilotRefs();
    },
    syncBasketHashes(cid, hashes) {
      const pkt = liveContents().find(c => c.content_id === cid);
      if (pkt && Array.isArray(hashes)) pkt.source_hashes = [...hashes];
      this.renderModeScriptList('create');
    },
    mountCanvasInto() {
      const pod = document.getElementById('sharedSourceCanvasPod');
      const host = document.getElementById('m2CanvasMount');
      if (pod && host && pod.parentElement !== host) host.append(pod);
    },
    switchMode(mode, selectCid = '', opts = {}) {
      if (mode === 'skills') {
        window.openSettingsModal?.('skills');
        return;
      }
      if (mode === 'copilot') {
        this.switchMode('timeline', selectCid);
        window.SunnyEmbeddedTimeline?.togglePopover?.('cmd');
        return;
      }
      const normalized = (mode === 'timeline' || mode === 'review')
        ? 'timeline'
        : ((mode === 'srt' || mode === 'elevenlabs') ? 'srt' : 'create');
      MODE_STATE.active = normalized;
      if (!opts.silent && window.SunnyWorkspacePrefs?.isHydrated?.()) {
        window.SunnyWorkspacePrefs.save({ active_mode: normalized });
      }
      ['create', 'timeline', 'srt'].forEach(k => {
        const tab = document.getElementById('modeTab_' + k);
        const pane = document.getElementById('modePane_' + k);
        const on = k === normalized;
        if (tab) { tab.setAttribute('aria-selected', String(on)); tab.classList.toggle('btn-primary-3d', on); }
        if (pane) { pane.hidden = !on; pane.classList.toggle('active', on); }
      });
      if (normalized === 'create') {
        this.mountCanvasInto();
        const list = liveContents();
        const wanted = selectCid || MODE_STATE.audio.activeCid ||
          list.find(c => c.has_audio !== false)?.content_id ||
          list[0]?.content_id;
        if (wanted) {
          this.selectScript('create', wanted);
        } else {
          const titleEl = document.getElementById('m2ActiveScriptTitle');
          if (titleEl) titleEl.textContent = 'Tạo bài mới';
        }
      } else if (normalized === 'timeline') {
        window.SunnyEmbeddedTimeline?.renderAll?.();
        requestAnimationFrame(() => window.SunnyEmbeddedTimeline?.syncZoomScrollbar?.());
      } else if (normalized === 'srt') {
        window.SunnyElevenLabsStt?.onTabShown?.();
      }
      if (window.AuraClash?.glass) {
        window.AuraClash.glass.rectsDirty = true;
        requestAnimationFrame(() => window.AuraClash?.glass?._syncPills?.());
      }
    },
    selectScript(_mode, cid) {
      MODE_STATE.audio.activeCid = cid;
      const pkt = liveContents().find(c => c.content_id === cid);
      const titleEl = document.getElementById('m2ActiveScriptTitle');
      if (titleEl) {
        if (!pkt) titleEl.textContent = 'Tạo bài mới';
        else {
          const base = pkt.title || pkt.audio_name || cid;
          titleEl.textContent = isPastIsoDate(pkt.production_date)
            ? `${base} · Bài ngày cũ (${pkt.production_date})`
            : base;
        }
      }
      this.mountCanvasInto();
      window.SunnySources?.openContent?.(cid);
      this.renderModeScriptList('create');
    },
    renderModeScriptList() {
      const box = document.getElementById('m2ScriptListBox');
      if (!box) return;
      if (!box.dataset.delegatedBound) {
        box.dataset.delegatedBound = '1';
        box.addEventListener('click', ev => {
          const btn = ev.target.closest('button.unified-profile-btn[data-select-cid]');
          if (!btn || !box.contains(btn)) return;
          const cid = btn.dataset.selectCid || '';
          if (cid) window.SunnyModes.selectScript('create', cid);
        });
      }
      const showAll = !!document.getElementById('m2ShowAllChk')?.checked;
      const rows = liveContents().filter(c => showAll || (c.production_mode || 'audio_full_broll') === 'audio_full_broll');
      const badge = document.getElementById('m2ListCountBadge');
      if (badge) badge.textContent = rows.length + ' bài';
      const checkedSet = window._unifiedSelectedSet || new Set();
      const linksMap = LIVE.state?.source_workspace?.links || {};
      box.innerHTML = rows.map(c => {
        const active = MODE_STATE.audio.activeCid === c.content_id;
        const hasAudio = c.has_audio !== false && !!c.audio_name;
        const checked = hasAudio && checkedSet.has(c.content_id);
        const linkObj = linksMap[c.content_id];
        const brollCnt = (Array.isArray(linkObj) ? linkObj : (linkObj?.source_hashes || c.source_hashes || [])).length;
        return `<div class="atelier-pixel-card sw-profile-row unified-profile-item ${active ? 'is-active' : ''} ${checked ? 'is-build-checked' : ''}">
          <label class="unified-chk-wrap" onclick="event.stopPropagation()"><input type="checkbox" class="real-content-chk" value="${esc(c.content_id)}" data-duration-us="${Number(c.duration_us) || 0}" ${checked ? 'checked' : ''} ${hasAudio ? '' : 'disabled'}></label>
          <button type="button" class="unified-profile-btn" data-select-cid="${esc(c.content_id)}">
            <span class="sw-profile-row-top">
              <span>${c.production_mode === 'talking_head_broll' ? '🎬 Người nói' : '🎙️ Audio 100%'}</span>
              <span class="sw-profile-audio ${hasAudio ? '' : 'pending'}">${hasAudio ? ((Number(c.duration_us || 0) / 1e6).toFixed(1) + 's · ' + brollCnt + ' B-roll') : ('Chờ audio' + (brollCnt ? ' · ' + brollCnt + ' B-roll' : ''))}</span>
            </span>
            <strong>${esc(c.title || c.audio_name || c.content_id)}</strong>
          </button>
        </div>`;
      }).join('') || '<div class="sw-profile-empty">Chưa có bài nào trong ngày. Nhập tên bài &amp; audio ở Bước 1!</div>';
      if (typeof window.updateAtelierSelectionSummary === 'function') {
        window.updateAtelierSelectionSummary();
      }
    },
    applyM2Pacing(csv) {
      const [a, b, c] = String(csv || '').split(',').map(Number);
      if (a && b && c) window.applyBuildPacingQuick?.(a, b, c);
    },
    applyM2QuickSetting(kind, value) {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return Promise.resolve();
      }
      const run = async () => {
        try {
          if (kind === 'smartTrim') {
            const c = document.getElementById('smartAudioTrimChk');
            if (c) c.checked = !!value;
            window.syncMainBuildSummaryCard?.();
            window.SunnyWorkflow?.scheduleCheck?.();
            return;
          }

          const cfg = await ensureSettingsDraftLoaded(true);
          if (!cfg) return;
          const auto = (cfg.automation ||= window.defaultAutomationObj?.() || {
            transitions: { resource_ids: ['6724845717472416269'], mode: 'semantic', duration_ms: 350, avoid_adjacent_repeat: true },
            pacing: { minimum_seconds: 2.8, target_seconds: 3.8, maximum_seconds: 5.0 },
            voice: { layers: [] },
            music_fade_in_ms: 350,
            music_fade_out_ms: 800,
            backend_mode: 'prefer_request',
            creative: null,
            presentation: null
          });

          if (kind === 'transMode') {
            auto.transitions ||= { resource_ids: ['6724845717472416269'], mode: 'semantic', duration_ms: 350, avoid_adjacent_repeat: true };
            if (value === 'dissolve_only') {
              auto.transitions.mode = 'balanced';
              auto.transitions.resource_ids = ['6724845717472416269'];
              auto.transitions.duration_ms = 350;
            } else {
              auto.transitions.mode = value === 'balanced' ? 'balanced' : 'semantic';
              let poolIds = (LIVE.state?.transitions || []).map(t => String(t.resource_id || '')).filter(id => /^\d+$/.test(id));
              if (poolIds.length < 2) {
                const cat = await apiJson('/api/settings/catalog?panel=transitions&filter_mode=mapped&page=1&page_size=14').catch(() => null);
                const catIds = (cat?.items || []).map(it => String(it.resource_id || '')).filter(id => /^\d+$/.test(id));
                if (catIds.length >= 2) poolIds = catIds;
              }
              if (poolIds.length >= 2) {
                auto.transitions.resource_ids = [...new Set(poolIds)];
              } else if (!Array.isArray(auto.transitions.resource_ids) || !auto.transitions.resource_ids.length) {
                auto.transitions.resource_ids = ['6724845717472416269'];
              }
            }
            await saveSettingsDraftDirect(cfg);
            window.showToast?.(`✓ Đã cập nhật kiểu chuyển cảnh: ${value}`);
          } else if (kind === 'motion') {
            auto.creative ||= window.defaultCreativeObj?.() || {
              color_filter: { enabled: false, resource_id: '', intensity: 30, scope: { mode: 'all', edge_shots: 1 } },
              effects: { enabled: false, resource_ids: [], every_n_shots: 3, parameter_overrides: null, parameter_schema_bindings: null },
              framing: { enabled: false, mode: null, scale_percent: 100, x_percent: 0, y_percent: 0, rotation: 0, opacity_percent: 100 },
              motion: { mode: 'none', amount_percent: 5 },
              mask: { enabled: false, shape: 'circle', width_percent: 80, height_percent: 80, x_percent: 0, y_percent: 0, feather: 10, rotation: 0, invert: false },
              animations: { enabled: false, intro_id: '', outro_id: '', duration_ms: 300, scope: 'edges' }
            };
            auto.creative.motion ||= { mode: 'none', amount_percent: 5 };
            auto.creative.motion.mode = value === 'gentle_zoom' ? 'zoom_in' : 'none';
            if (!auto.creative.motion.amount_percent) auto.creative.motion.amount_percent = 5;

            auto.creative.color_filter ||= { enabled: false, resource_id: '', intensity: 30, scope: { mode: 'all', edge_shots: 1 } };
            if (value === 'raw') {
              auto.creative.color_filter.enabled = false;
            } else {
              if (!auto.creative.color_filter.resource_id) {
                let cat = await apiJson('/api/settings/catalog?panel=filter&filter_mode=free&page=1&page_size=5').catch(() => null);
                let firstFilterId = String((cat?.items || []).find(it => /^\d+$/.test(String(it.resource_id || '')))?.resource_id || '');
                if (!firstFilterId) {
                  cat = await apiJson('/api/settings/catalog?panel=filter&filter_mode=all&page=1&page_size=5').catch(() => null);
                  firstFilterId = String((cat?.items || []).find(it => /^\d+$/.test(String(it.resource_id || '')))?.resource_id || '');
                }
                if (firstFilterId) auto.creative.color_filter.resource_id = firstFilterId;
              }
              if (auto.creative.color_filter.intensity == null) auto.creative.color_filter.intensity = 30;
              auto.creative.color_filter.enabled = !!auto.creative.color_filter.resource_id;
            }
            await saveSettingsDraftDirect(cfg);
            await apiJson('/api/editor/skills/toggle', {
              method: 'POST',
              body: JSON.stringify({ skill_id: 'adaptive_color_skin', enabled: value !== 'raw' })
            }).catch(() => {});
            window.showToast?.(`✓ Đã cập nhật chuyển động & màu: ${value}`);
          } else if (kind === 'voiceLayers') {
            const on = !!value;
            auto.voice ||= { layers: [] };
            if (on) {
              if (!auto.voice.layers.length) {
                if (Array.isArray(window._stashedVoiceLayers) && window._stashedVoiceLayers.length) {
                  auto.voice.layers = [...window._stashedVoiceLayers];
                } else {
                  const cat = await apiJson('/api/settings/catalog?panel=voice-change&filter_mode=all&page=1&page_size=5').catch(() => null);
                  const firstId = String((cat?.items || []).find(it => /^\d+$/.test(String(it.resource_id || '')))?.resource_id || '');
                  if (firstId) auto.voice.layers = [firstId];
                }
              }
            } else {
              if (auto.voice.layers.length) window._stashedVoiceLayers = [...auto.voice.layers];
              auto.voice.layers = [];
            }
            await saveSettingsDraftDirect(cfg);
            window.showToast?.(`✓ Bộ lọc giọng: ${on ? 'Bật' : 'Tắt'}`);
          } else if (kind === 'highlightCap') {
            const on = !!value;
            auto.presentation ||= window.defaultPresentationObj?.() || {
              title: { enabled: false, text: '', start_seconds: 0, duration_seconds: 3 },
              captions: { enabled: false, max_words: 6, max_characters: 45, first_line_words: 4 },
              logo: { enabled: false, path: '', sha256: '', scale_percent: 15, x_percent: 35, y_percent: 35, opacity_percent: 100, start_seconds: 0, duration_seconds: null },
              stickers: null
            };
            auto.presentation.captions ||= { enabled: false, max_words: 6, max_characters: 45 };
            if ('highlight' in auto.presentation.captions) delete auto.presentation.captions.highlight;
            auto.presentation.captions.enabled = on;
            if (on && auto.presentation.captions.first_line_words == null) {
              auto.presentation.captions.first_line_words = 4;
            }
            auto.presentation.captions.appearance ||= window.defaultAppearanceObj?.(false) || {
              font_resource_id: '', size: 8, color: '#FFFFFF', bold: false, opacity_percent: 100,
              x_percent: 0, y_percent: -35, border_width: 0, border_color: '#000000', shadow: false,
              highlight: { enabled: false, terms: '', color: '#F3CE73', bold: true }
            };
            auto.presentation.captions.appearance.highlight ||= { enabled: false, terms: '', color: '#F3CE73', bold: true };
            const hl = auto.presentation.captions.appearance.highlight;
            if (on) {
              if (!String(hl.terms || '').trim() && Array.isArray(LIVE.state?.skus) && LIVE.state.skus.length) {
                const lines = [];
                let totalLen = 0;
                for (const sku of LIVE.state.skus) {
                  const nm = String(sku?.name || '').trim();
                  if (!nm || lines.length >= 50 || totalLen + nm.length + 1 > 1900) continue;
                  lines.push(nm);
                  totalLen += nm.length + 1;
                }
                if (lines.length) hl.terms = lines.join('\n');
              }
              hl.enabled = !!String(hl.terms || '').trim();
            } else {
              hl.enabled = false;
            }
            await saveSettingsDraftDirect(cfg);
            await apiJson('/api/editor/skills/toggle', {
              method: 'POST',
              body: JSON.stringify({ skill_id: 'text_effect_pack', enabled: on })
            }).catch(() => {});
            window.showToast?.(`✓ Phụ đề 2×4 & từ khóa: ${on ? 'Bật' : 'Tắt'}`);
          }
          window.SunnyWorkflow?.scheduleCheck?.();
        } catch (err) {
          window.showToast?.(`⚠ ${err.message}`);
        }
      };
      _quickSaveQueue = _quickSaveQueue.then(run, run);
      return _quickSaveQueue;
    },
    buildSingleAudioModeDraft(explicitCid = '') {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const cid = explicitCid || MODE_STATE.audio.activeCid;
      if (!cid) { window.showToast?.('Chọn hoặc lưu một bài ở Bước 1 trước khi dựng!'); return; }
      window._autoOpenTimelineOnBuildDone = true;
      window._unifiedSelectedSet = new Set([cid]);
      this.renderModeScriptList('create');
      if (window.SunnyWorkflow?.start) {
        window.SunnyWorkflow.start();
      } else {
        document.getElementById('btnBuildRealCapcut')?.click();
      }
    },
    // MODE 3 COPILOT (Live AI Command Bus + Dynamic Refs)
    populateCopilotRefs() {
      const sel = document.getElementById('copilotContextRefSel');
      if (!sel) return;
      const prev = sel.value;
      const items = [];
      const draftsList = window.SunnyEmbeddedTimeline?.getDrafts?.() || [];
      draftsList.forEach(d => {
        if (d?.job_id) {
          items.push({ value: `draft:${d.job_id}`, label: `🎞️ Draft: ${d.title || d.job_id}` });
        }
      });
      liveContents().forEach(c => {
        if (c?.content_id) {
          items.push({ value: `content:${c.content_id}`, label: `📝 Kịch bản: ${c.title || c.audio_name || c.content_id}` });
        }
      });
      sel.innerHTML = '<option value="">(Dùng bản dựng đang mở trên Timeline Canvas)</option>' +
        items.map(it => `<option value="${esc(it.value)}">${esc(it.label)}</option>`).join('');
      if (prev && items.some(it => it.value === prev)) sel.value = prev;
    },
    addCopilotFiles(files) {
      [...files].forEach((f, i) => MODE_STATE.copilot.files.push({
        id: 'cf_' + Date.now() + i,
        name: f.name,
        size: (f.size / 1048576).toFixed(1) + ' MB'
      }));
      this.renderCopilotFiles();
    },
    renderCopilotFiles() {
      const b = document.getElementById('m3FileList');
      if (!b) return;
      b.innerHTML = MODE_STATE.copilot.files.map(f =>
        `<div class="mode-clip-row"><strong>${esc(f.name)}</strong><small>${esc(f.size)}</small></div>`
      ).join('') || '<p class="atelier-caption">Chưa nạp file.</p>';
    },
    usePromptPreset(k) {
      const m = {
        srt_audit: 'Tách lời thoại bằng Groq Whisper API trên Timeline Canvas hiện tại.',
        clean_audio: 'Tăng tốc Voice 1.25x & tự khớp B-roll, Phụ đề, Anim, Markers trên Timeline Canvas.',
        custom_build: 'Phát hiện đổi cảnh (Scene Edit Detection) & áp chuyển cảnh Hòa tan 350ms trên Timeline Canvas.',
        fix_caption: 'Auto-Remix nhạc nền khớp cuối bài trên Timeline Canvas hiện tại.'
      };
      const inp = document.getElementById('m3PromptInput');
      if (inp) inp.value = m[k] || '';
      this.planCopilot();
    },
    async planCopilot() {
      const p = (document.getElementById('m3PromptInput')?.value || '').trim();
      if (!p) {
        window.showToast?.('Nhập lệnh trước khi phân tích kế hoạch.');
        return;
      }
      const refVal = document.getElementById('copilotContextRefSel')?.value || '';
      const activeDraftKey = window.SunnyEmbeddedTimeline?.getActiveDraftKey?.() || '';
      const draftKey = refVal.startsWith('draft:') ? refVal.slice(6) : activeDraftKey;
      const host = document.getElementById('m3PlanHost');
      if (host) {
        host.hidden = false;
        host.innerHTML = '<span class="atelier-caption">🧠 Đang gọi AI Command Planner…</span>';
      }
      let planData = null;
      try {
        planData = await apiJson('/api/editor/ai-connection/command', {
          method: 'POST',
          body: JSON.stringify({
            command: p,
            draft_key: draftKey,
            context: {
              selected_ref: refVal,
              files: MODE_STATE.copilot.files.map(f => f.name)
            }
          })
        });
      } catch (err) {
        planData = {
          ok: true,
          provider: window.SunnyCodexQuick?.currentProvider?.() || 'codex',
          model: window.SunnyCodexQuick?.currentModel?.() || 'offline',
          fallback_used: true,
          summary: `Kế hoạch cục bộ cho: ${p}`,
          actions: [{ type: 'natural_text', label: p, params: { command: p } }],
          note: err.message
        };
      }
      MODE_STATE.copilot.plan = {
        command: p,
        draft_key: draftKey,
        provider: planData.provider || 'codex',
        model: planData.model || '',
        fallback_used: !!planData.fallback_used,
        summary: planData.summary || p,
        actions: Array.isArray(planData.actions) ? planData.actions : []
      };
      if (host) {
        host.hidden = false;
        const pills = MODE_STATE.copilot.plan.actions.map(a => `<span class="badge-3d badge-stock">${esc(a.label || a.type)}</span>`).join('');
        host.innerHTML = `
          <div class="sw-between">
            <b>🧠 Kế hoạch (${esc(MODE_STATE.copilot.plan.provider)} · ${esc(MODE_STATE.copilot.plan.model || 'default')}${MODE_STATE.copilot.plan.fallback_used ? ' · deterministic' : ''})</b>
            <button type="button" class="btn-3d btn-primary-3d" onclick="window.SunnyModes.executeCopilot()">▶ Thực thi →</button>
          </div>
          <p class="atelier-caption" style="margin:6px 0 4px;">${esc(MODE_STATE.copilot.plan.summary)}</p>
          <div class="copilot-tool-pills">${pills}</div>`;
      }
      const btn = document.getElementById('btnM3Run');
      if (btn) btn.disabled = false;
    },
    async executeCopilot() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const plan = MODE_STATE.copilot.plan;
      if (!plan) return;
      const out = document.getElementById('m3OutputHost');
      if (window.SunnyCommandBus?.executePlannedActions) {
        const msg = await window.SunnyCommandBus.executePlannedActions(plan.actions, plan.command);
        if (out) {
          out.hidden = false;
          out.innerHTML = `<b>✨ Đã thực thi kế hoạch qua SunnyCommandBus (${esc(plan.provider)}):</b><div class="subcard-3d" style="margin-top:6px; font-size:12.5px;">${esc(msg)}</div>`;
        }
        document.getElementById('embeddedTimelineWorkbench')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      } else if (window.SunnyCommandBus?.executeNaturalText) {
        const msg = window.SunnyCommandBus.executeNaturalText(plan.command);
        if (out) {
          out.hidden = false;
          out.innerHTML = `<b>✨ Đã thực thi:</b><div class="subcard-3d" style="margin-top:6px; font-size:12.5px;">${esc(msg)}</div>`;
        }
      }
    }
  };

  window.addEventListener('DOMContentLoaded', () => {
    window.SunnyCodexQuick.refresh();
    window.SunnyScriptSource.loadVibiStatus();
    window.SunnySkillsManager.refresh();
    window.SunnyModes.switchMode('create');
  });
})();
