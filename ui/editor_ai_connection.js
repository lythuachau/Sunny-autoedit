(() => {
  'use strict';
  const endpoint = '/api/editor/ai-connection/';
  const PROVIDERS = [
    { id: 'codex', title: 'Codex / ChatGPT', sub: 'Đăng nhập ChatGPT sẵn trên PC' },
    { id: 'claude', title: 'Claude', sub: 'Dùng Claude CLI hoặc khóa API' },
    { id: 'gemini', title: 'Gemini', sub: 'Dùng Gemini CLI hoặc khóa API' },
    { id: 'openai', title: 'OpenAI API', sub: 'Khóa OpenAI riêng' },
  ];
  const PROVIDER_MODEL_FIELD = {
    codex: 'codex_model',
    claude: 'claude_model',
    gemini: 'gemini_model',
    openai: 'api_model',
  };
  const activeLogin = login => ['starting', 'pending'].includes(login?.state);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[char]));
  const labels = {
    connected: 'Đã kết nối',
    configured: 'Đã cấu hình',
    ready: 'Sẵn sàng',
    unchecked: 'Chưa kiểm tra',
    signed_out: 'Chưa đăng nhập',
    missing_cli: 'Chưa có CLI',
    other_auth: 'Phiên xác thực khác',
    error: 'Chưa xác minh',
    missing_key: 'Chưa có khóa',
    auth_rejected: 'Kiểm tra quyền API',
    rate_limited: 'Đang giới hạn lượt',
    timeout: 'Hết thời gian chờ',
    network_error: 'Lỗi kết nối',
    credential_store_error: 'Lỗi kho khóa Windows',
    invalid_key_format: 'Định dạng khóa chưa đúng',
    redirect_blocked: 'Địa chỉ kiểm tra đã đổi',
    service_error: 'Dịch vụ chưa sẵn sàng',
    invalid_response: 'Phản hồi chưa hợp lệ',
  };

  const mountedHosts = new Set();
  const hostPrefixes = new WeakMap();
  const hostDrafts = new WeakMap();
  const usedPrefixes = new Set();
  let hostSeq = 0;
  let data = null;
  let previewProviderId = '';
  let busy = false;
  let error = '';
  let modelFeedback = null;
  let timer = 0;
  let generation = 0;
  let statusSequence = 0;
  let deferredRender = false;
  let pointerActive = false;
  let pointerResetTimer = 0;
  let deferredFlushTimer = 0;
  const boundTargets = new WeakSet();

  function getHostPrefix(host) {
    if (!host) return 'aiConn';
    let prefix = hostPrefixes.get(host);
    if (prefix) return prefix;
    const raw = String(host.id || '').trim().replace(/[^A-Za-z0-9_-]/g, '_');
    prefix = (raw && !usedPrefixes.has(raw)) ? raw : `${raw || 'aiConn'}_${++hostSeq}`;
    usedPrefixes.add(prefix);
    hostPrefixes.set(host, prefix);
    return prefix;
  }

  function savedProviderId() {
    return String(data?.settings?.provider || data?.provider || 'codex').toLowerCase();
  }

  function currentProviderId() {
    return previewProviderId || savedProviderId();
  }

  function getHostDraft(host, providerId = currentProviderId(), create = false) {
    if (!host) return null;
    const existing = hostDrafts.get(host);
    if (existing && existing.providerId === providerId) return existing;
    if (!create) return null;
    const next = {
      providerId,
      hasCustomModel: false,
      customModel: '',
      hasPreset: false,
      preset: '',
      hasEffort: false,
      effort: '',
      hasKey: false,
      key: '',
      hasKeyName: false,
      keyName: '',
    };
    hostDrafts.set(host, next);
    return next;
  }

  function clearHostDrafts(hosts = connectedHosts()) {
    for (const host of hosts) {
      if (host) hostDrafts.delete(host);
    }
  }

  function clearHostKeyDraft(host) {
    if (!host) return;
    const existing = hostDrafts.get(host);
    if (!existing) return;
    existing.hasKey = false;
    existing.key = '';
  }

  function stripTimestamps(value) {
    return JSON.stringify(value, (key, val) => (key === 'checked_at' ? undefined : val));
  }

  function hasActiveInput(hosts = connectedHosts()) {
    const active = document.activeElement;
    if (!active || !['INPUT', 'SELECT', 'TEXTAREA'].includes(active.tagName)) return false;
    return hosts.some(h => h.contains(active));
  }

  function captureFocusState(originHost = null, fallbackToVisibleHost = false) {
    const focused = document.activeElement;
    const hosts = connectedHosts();
    const focusHost = (originHost?.isConnected && originHost.contains(focused) ? originHost : null)
      || hosts.find(h => isHostVisible(h) && h.contains(focused))
      || (fallbackToVisibleHost ? ((originHost?.isConnected ? originHost : null) || hosts.find(isHostVisible) || null) : null);
    if (!focusHost || !isHostVisible(focusHost)) return null;
    const inside = Boolean(focused && focusHost.contains(focused));
    return {
      host: focusHost,
      action: inside ? (focused.dataset?.aiAction || '') : '',
      provider: inside ? (focused.dataset?.aiProvider || '') : '',
      field: inside ? (focused.dataset?.aiField || '') : '',
    };
  }

  function restoreFocusState(state) {
    if (!state?.host?.isConnected || !isHostVisible(state.host)) return;
    const { host, action, provider, field } = state;
    if (!action && !field) return;
    let target = null;
    if (action) {
      const buttons = [...host.querySelectorAll('[data-ai-action]:not(:disabled)')];
      target = buttons.find(btn => (btn.dataset.aiAction || '') === action && (btn.dataset.aiProvider || '') === (provider || ''))
        || buttons.find(btn => (btn.dataset.aiAction || '') === action)
        || null;
    } else if (field) {
      const fields = [...host.querySelectorAll('[data-ai-field]:not(:disabled)')];
      target = fields.find(el => (el.dataset.aiField || '') === field) || null;
    }
    if (!target) {
      target = host.querySelector('[data-ai-action]:not(:disabled), [data-ai-field]:not(:disabled)');
    }
    target?.focus({ preventScroll: true });
  }

  function flushDeferredRender() {
    if (!deferredRender || busy || pointerActive || hasActiveInput()) return;
    const focusState = captureFocusState();
    deferredRender = false;
    render();
    restoreFocusState(focusState);
  }

  function scheduleDeferredFlush() {
    if (!deferredRender || busy || pointerActive || hasActiveInput()) return;
    clearTimeout(deferredFlushTimer);
    deferredFlushTimer = setTimeout(flushDeferredRender, 0);
  }

  function beginPointerInteraction() {
    pointerActive = true;
    clearTimeout(pointerResetTimer);
    pointerResetTimer = setTimeout(() => {
      pointerActive = false;
      scheduleDeferredFlush();
    }, 2000);
  }

  function endPointerInteraction() {
    if (!pointerActive) return;
    clearTimeout(pointerResetTimer);
    clearTimeout(deferredFlushTimer);
    deferredFlushTimer = setTimeout(() => {
      pointerActive = false;
      flushDeferredRender();
    }, 0);
  }

  function pruneHosts() {
    for (const host of mountedHosts) {
      if (!host || !host.isConnected) mountedHosts.delete(host);
    }
  }

  function connectedHosts() {
    pruneHosts();
    return [...mountedHosts];
  }

  function isHostVisible(host) {
    return Boolean(host?.isConnected && host.getClientRects().length > 0 && !document.hidden);
  }

  function visible() {
    if (document.hidden) return false;
    return connectedHosts().some(isHostVisible);
  }

  function pause() {
    clearTimeout(timer);
    timer = 0;
    clearTimeout(pointerResetTimer);
    pointerResetTimer = 0;
    clearTimeout(deferredFlushTimer);
    deferredFlushTimer = 0;
    pointerActive = false;
    generation += 1;
  }

  async function request(action, body) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), action === 'probe-model' ? 60000 : 30000);
    try {
      const response = await fetch(endpoint + action, {
        method: body === undefined ? 'GET' : 'POST',
        headers: body === undefined ? {} : {'Content-Type':'application/json'},
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: controller.signal,
        cache: 'no-store',
      });
      const payload = await response.json();
      if (!response.ok || payload.ok === false) throw new Error(payload.error || 'Chưa xử lý được kết nối AI.');
      return payload;
    } catch (reason) {
      if (reason.name === 'AbortError') throw new Error('Kết nối phản hồi quá chậm. Chọn Tải lại trạng thái trước khi thao tác tiếp.');
      throw reason;
    } finally {
      clearTimeout(timeout);
    }
  }

  function schedule() {
    clearTimeout(timer);
    if (activeLogin(data?.codex?.login) && Date.now() >= data.codex.login.expires_at * 1000) {
      error = 'Luồng đăng nhập đã hết thời gian chờ. Tải lại trạng thái để lấy mã mới.';
      const focusState = captureFocusState();
      render();
      restoreFocusState(focusState);
      return;
    }
    if (visible() && activeLogin(data?.codex?.login) && !busy) timer = setTimeout(refresh, 2000);
  }

  async function refresh() {
    if (!visible() || busy) return;
    const version = generation;
    const sequence = ++statusSequence;
    const wasPending = activeLogin(data?.codex?.login);
    try {
      const next = await request('status');
      if (version !== generation || sequence !== statusSequence || busy) return;
      const changed = stripTimestamps(data) !== stripTimestamps(next) || Boolean(error);
      if (data?.settings?.provider !== next?.settings?.provider || data?.active_model !== next?.active_model) {
        modelFeedback = null;
      }
      data = next;
      error = '';
      window.SunnyCodexQuick?.syncFromBackend?.(next);
      if (changed) {
        if (hasActiveInput() || pointerActive) {
          deferredRender = true;
        } else {
          const focusState = captureFocusState();
          deferredRender = false;
          render();
          restoreFocusState(focusState);
        }
      }
      if (wasPending && data.codex?.login?.state === 'succeeded') {
        await perform('check-codex');
        return;
      }
    } catch (reason) {
      if (version !== generation || sequence !== statusSequence || busy) return;
      modelFeedback = null;
      error = reason.message || 'Chưa tải được kết nối AI của PC này.';
      if (hasActiveInput() || pointerActive) {
        deferredRender = true;
      } else {
        const focusState = captureFocusState();
        deferredRender = false;
        render();
        restoreFocusState(focusState);
      }
    }
    schedule();
  }

  function renderModelFeedback() {
    for (const host of connectedHosts()) {
      const message = host.querySelector('[data-ai-field="feedback"]');
      if (!message) continue;
      message.textContent = modelFeedback?.message || '';
      message.dataset.state = modelFeedback?.state || '';
    }
  }

  function activeProviderInfo() {
    const settings = data?.settings || { provider: 'codex' };
    const savedId = savedProviderId();
    const providerId = currentProviderId();
    const provStatus = data?.providers?.[providerId] || {};
    const codex = data?.codex || {};
    const api = data?.api || {};
    let models = [];
    if (providerId === 'openai') {
      const apiModels = api.credential_accepted ? (api.details?.models || []) : [];
      models = apiModels.length ? apiModels : (provStatus.available_models || []);
    } else if (providerId === 'codex') {
      models = provStatus.available_models?.length ? provStatus.available_models : (codex.available_models || []);
    } else {
      models = provStatus.available_models || [];
    }
    if (providerId === 'claude') {
      const claudeOnly = models.filter(m => String(m || '').toLowerCase().startsWith('claude-'));
      if (claudeOnly.length) models = claudeOnly;
    }
    const modelField = PROVIDER_MODEL_FIELD[providerId] || 'model';
    const statusProvider = String(data?.provider || '').toLowerCase();
    let candidateModel = settings[modelField]
      || provStatus.active_model
      || (providerId === 'codex' ? codex.model : '')
      || models[0]
      || (statusProvider === providerId ? data?.active_model : '')
      || '';
    if (providerId === 'claude' && candidateModel && !String(candidateModel).toLowerCase().startsWith('claude-') && models.length) {
      candidateModel = models[0];
    }
    return { providerId, savedId, isPreview: providerId !== savedId, provStatus, codex, api, models, currentModel: candidateModel, settings };
  }

  function renderKeyControls(providerId, disabled, prefix, draft = null) {
    if (providerId === 'codex') return '';
    const keyOpts = providerId === 'claude'
      ? [['ANTHROPIC_API_KEY', 'Khóa Anthropic API'], ['ANTHROPIC_AUTH_TOKEN', 'Token xác thực Claude']]
      : providerId === 'gemini'
        ? [['GEMINI_API_KEY', 'Khóa Google Gemini API']]
        : [['OPENAI_API_KEY', 'Khóa OpenAI API']];
    const p = esc(prefix);
    const selectedKeyName = draft?.hasKeyName ? draft.keyName : keyOpts[0][0];
    const draftKey = draft?.hasKey ? draft.key : '';
    return `
      <div style="margin-top:10px; padding-top:10px; border-top:1px dashed var(--border-3d);">
        <label class="field-label" for="${p}_key">Khóa API (lưu an toàn riêng trên PC này)</label>
        <div class="ai-connection-key">
          ${keyOpts.length > 1
            ? `<select class="select-3d" id="${p}_keyName" data-ai-field="key-name" style="max-width:210px;"${disabled}>${keyOpts.map(([k, lbl]) => `<option value="${esc(k)}"${k === selectedKeyName ? ' selected' : ''}>${esc(lbl)}</option>`).join('')}</select>`
            : `<input type="hidden" id="${p}_keyName" data-ai-field="key-name" value="${esc(keyOpts[0][0])}">`}
          <input class="input-3d mono" type="password" id="${p}_key" data-ai-field="key" value="${esc(draftKey)}" autocomplete="new-password" spellcheck="false" placeholder="Dán mã khóa API tại đây…"${disabled}>
          <button type="button" class="btn-3d btn-primary-3d" data-ai-action="save-key"${disabled}>Lưu khóa</button>
        </div>
        <div class="ai-connection-actions">
          ${providerId === 'openai' ? `<button type="button" class="btn-3d btn-secondary-3d" data-ai-action="check-api"${disabled}>Kiểm tra API &amp; nạp danh sách model</button>` : ''}
          <button type="button" class="btn-3d" data-ai-action="delete-key"${disabled}>Xóa khóa đã lưu</button>
        </div>
      </div>`;
  }

  function buildHostHtml(prefix, host = null) {
    const p = esc(prefix);
    const { providerId, savedId, isPreview, provStatus, codex, api, models, currentModel, settings } = activeProviderInfo();
    const draft = getHostDraft(host, providerId, false);
    const login = codex.login || {};
    const pending = activeLogin(login);
    const disabled = busy ? ' disabled' : '';
    const selectionDisabled = busy || pending || !data ? ' disabled' : '';
    const badge = state => {
      const okState = ['connected', 'configured', 'ready'].includes(state);
      return `<span class="badge-3d ${okState ? 'badge-stock' : 'badge-need'}">${esc(labels[state] || state || 'Chưa kiểm tra')}</span>`;
    };
    const pState = providerId === 'codex'
      ? (provStatus.state || codex.state || 'unchecked')
      : providerId === 'openai'
        ? (api.state && api.state !== 'unchecked' ? api.state : (provStatus.state || 'unchecked'))
        : (provStatus.state || (provStatus.configured ? 'connected' : 'missing_key'));
    const pMessage = providerId === 'codex'
      ? (codex.message || provStatus.message || 'Đang tải trạng thái Codex…')
      : providerId === 'openai'
        ? (api.message || provStatus.message || 'Chưa kiểm tra kết nối OpenAI API.')
        : (provStatus.message || (provStatus.configured ? 'Sẵn sàng sử dụng.' : 'Chưa phát hiện CLI hoặc khóa API cho nhà cung cấp này.'));
    const effort = settings.codex_reasoning_effort || settings.reasoning_effort || codex.reasoning_effort || 'medium';
    const effectiveEffort = draft?.hasEffort ? draft.effort : effort;
    const effectiveCustomModel = draft?.hasCustomModel ? draft.customModel : currentModel;
    const modelOptions = models.includes(currentModel) || !currentModel ? models : [currentModel, ...models];
    const effectivePreset = draft?.hasPreset
      ? draft.preset
      : (modelOptions.includes(effectiveCustomModel) ? effectiveCustomModel : (effectiveCustomModel ? '__custom__' : currentModel));
    const providerLabel = PROVIDERS.find(item => item.id === providerId)?.title || providerId;
    const savedLabel = PROVIDERS.find(item => item.id === savedId)?.title || savedId;

    return `
      <section class="card-3d ai-connection" aria-labelledby="${p}_title">
        <div class="sw-between" style="flex-wrap:wrap; gap:8px;">
          <h3 id="${p}_title" data-ai-field="title" style="margin:0;">Kết nối AI trên PC này</h3>
          <span class="badge-3d ${isPreview ? 'badge-need' : 'badge-stock'}">${isPreview ? `Đang xem ${esc(providerLabel)} · chưa lưu (hiện tại: ${esc(savedLabel)})` : `Đang dùng: ${esc(savedLabel)}`}</span>
        </div>
        <p>Chọn mô hình AI để lên kế hoạch dựng và chạy lệnh chỉnh sửa (<b>Codex</b> mặc định dùng tài khoản đã đăng nhập; hỗ trợ thêm <b>Claude</b>, <b>Gemini</b>, <b>OpenAI</b>). Bấm nút bên dưới để xem trước trước khi Lưu.</p>
        <div class="ai-connection-options" role="radiogroup" aria-label="Chọn nhà cung cấp AI">
          ${PROVIDERS.map(item => {
            const st = data?.providers?.[item.id];
            const dot = st?.configured || st?.state === 'connected' ? '🟢 ' : '';
            return `<button type="button" role="radio" aria-checked="${providerId === item.id}" class="btn-3d ${providerId === item.id ? 'btn-primary-3d' : 'btn-secondary-3d'}" data-ai-action="provider" data-ai-provider="${item.id}"${selectionDisabled}><span>${dot}${esc(item.title)}</span><small>${esc(item.sub)}</small></button>`;
          }).join('')}
        </div>

        <div class="ai-connection-panel">
          <div class="ai-connection-status">
            <b>${esc(providerLabel)}</b>
            ${badge(pState)}
            <span>${esc(providerId === 'codex' ? (codex.account_email || 'Phiên đăng nhập trên PC này') : (provStatus.configured ? 'Đã cấu hình sẵn' : 'Chờ cấu hình'))}</span>
          </div>
          <p role="status">${esc(pMessage)}</p>

          <div class="codex-settings-grid">
            <div>
              <label class="field-label" for="${p}_modelPreset">Chọn Model (${esc(providerLabel)})</label>
              <select class="select-3d mono" id="${p}_modelPreset" data-ai-field="preset"${disabled}>
                ${modelOptions.length
                  ? modelOptions.map(m => `<option value="${esc(m)}"${m === effectivePreset ? ' selected' : ''}>${esc(m)}</option>`).join('')
                  : '<option value="">(Chưa tải được danh sách model)</option>'}
                <option value="__custom__"${effectivePreset === '__custom__' ? ' selected' : ''}>✏️ Nhập tên model tùy chỉnh…</option>
              </select>
            </div>
            ${providerId === 'codex' ? `
              <div>
                <label class="field-label" for="${p}_codexEffort">Độ sâu phân tích</label>
                <select class="select-3d" id="${p}_codexEffort" data-ai-field="effort"${disabled}>
                  ${[['low','Nhanh (Khuyên dùng)'],['medium','Cân bằng'],['high','Suy nghĩ sâu'],['xhigh','Rất sâu'],['max','Cực đại']].map(([k,lbl]) => `<option value="${k}"${effectiveEffort === k ? ' selected' : ''}>${lbl}</option>`).join('')}
                </select>
              </div>
            ` : `
              <div>
                <label class="field-label" for="${p}_customModel">Tên Model</label>
                <input class="input-3d mono" type="text" id="${p}_customModel" data-ai-field="custom-model" value="${esc(effectiveCustomModel)}" placeholder="VD: claude-sonnet-4-5, gemini-2.5-pro…"${disabled}>
              </div>
            `}
          </div>

          ${providerId === 'codex' ? `
            <div class="ai-connection-key" style="margin-top:8px;">
              <input class="input-3d mono" type="text" id="${p}_customModel" data-ai-field="custom-model" value="${esc(effectiveCustomModel)}" placeholder="Model Codex (VD: gpt-6.2-sol)"${disabled}>
              <button type="button" class="btn-3d btn-primary-3d" data-ai-action="save-provider-model"${disabled}>💾 Lưu kết nối AI</button>
            </div>
          ` : `
            <div class="ai-connection-actions" style="margin-top:8px;">
              <button type="button" class="btn-3d btn-primary-3d" data-ai-action="save-provider-model"${disabled}>💾 Lưu kết nối AI</button>
            </div>
          `}

          <p id="${p}_modelFeedback" data-ai-field="feedback" class="ai-connection-feedback" role="status" aria-live="polite" aria-atomic="true"></p>

          <div class="ai-connection-actions" style="margin-top:8px;">
            <button type="button" class="btn-3d btn-secondary-3d" data-ai-action="probe-model"${disabled}>⚡ Kiểm tra kết nối AI</button>
            ${providerId === 'codex' ? `<button type="button" class="btn-3d" data-ai-action="check-codex"${disabled}>Kiểm tra Codex</button>` : ''}
          </div>

          ${renderKeyControls(providerId, disabled, prefix, draft)}
        </div>

        <p class="ai-connection-note">Khóa API và cấu hình AI được lưu an toàn riêng trên PC này, không đồng bộ lên NAS hay GitHub.</p>
        <p class="ai-connection-error" role="status">${esc(error)}</p>
        <div class="ai-connection-actions"><button type="button" class="btn-3d" data-ai-action="refresh"${disabled}>${busy ? 'Đang xử lý…' : 'Làm mới trạng thái'}</button></div>
      </section>`;
  }

  function render() {
    const hosts = connectedHosts();
    if (!hosts.length) return;
    deferredRender = false;
    for (const host of hosts) {
      host.innerHTML = buildHostHtml(getHostPrefix(host), host);
    }
    renderModelFeedback();
  }

  async function perform(action, body = {}, feedbackMode = '', originHost = null) {
    if (busy) return null;
    const focusState = captureFocusState(originHost, true);
    busy = true;
    statusSequence += 1;
    clearTimeout(timer);
    error = '';
    if (feedbackMode === 'saving') {
      modelFeedback = { state: 'saving', message: 'Đang lưu cấu hình AI…' };
    } else if (feedbackMode === 'probing') {
      modelFeedback = { state: 'saving', message: 'Đang kiểm tra phản hồi thật từ model (1-turn probe)…' };
    } else {
      modelFeedback = null;
    }
    const version = generation;
    render();
    let result = null;
    try {
      const next = await request(action, body);
      if (version !== generation) return null;
      result = next;
      data = next;
      if (['settings', 'save-key', 'delete-key'].includes(action)) {
        previewProviderId = '';
        clearHostDrafts();
      }
      window.SunnyCodexQuick?.syncFromBackend?.(next);
      if (feedbackMode === 'saving') {
        modelFeedback = { state: 'success', message: `✓ Đã lưu kết nối AI: ${next.provider || body.provider || ''} (${next.active_model || body.model || 'mặc định'}).` };
      } else if (feedbackMode === 'probing') {
        const ms = next.latency_ms != null ? ` (${Math.round(Number(next.latency_ms))}ms)` : '';
        const preview = next.response_preview ? `: ${next.response_preview}` : '';
        modelFeedback = { state: 'success', message: `✓ Kết nối thành công ${next.provider || ''} · ${next.model || ''}${ms}${preview}` };
      }
    } catch (reason) {
      if (version !== generation) return null;
      const message = reason.message || 'Chưa hoàn tất thao tác AI.';
      if (feedbackMode) modelFeedback = { state: 'error', message };
      else error = message;
    } finally {
      if (version === generation) {
        busy = false;
        render();
        schedule();
        restoreFocusState(focusState);
      }
    }
    return result;
  }

  function selectedFormValues(host) {
    const scope = host?.isConnected ? host : (connectedHosts().find(isHostVisible) || connectedHosts()[0] || null);
    const providerId = currentProviderId();
    const presetVal = scope?.querySelector('[data-ai-field="preset"]')?.value || '';
    const customVal = (scope?.querySelector('[data-ai-field="custom-model"]')?.value || '').trim();
    const model = (presetVal && presetVal !== '__custom__') ? (customVal || presetVal) : customVal;
    const effort = scope?.querySelector('[data-ai-field="effort"]')?.value || data?.settings?.codex_reasoning_effort || 'medium';
    return { providerId, model, effort };
  }

  async function onClick(event) {
    const host = event.currentTarget;
    const button = event.target.closest('[data-ai-action]');
    if (!button || button.disabled || busy) return;
    const action = button.dataset.aiAction;
    modelFeedback = null;
    renderModelFeedback();

    if (action === 'refresh') { previewProviderId = ''; await refresh(); return; }
    if (action === 'provider') {
      const nextProv = String(button.dataset.aiProvider || 'codex').toLowerCase();
      const focusState = captureFocusState(host, true);
      clearHostDrafts([host]);
      previewProviderId = nextProv === savedProviderId() ? '' : nextProv;
      const nextTitle = PROVIDERS.find(it => it.id === nextProv)?.title || nextProv;
      if (previewProviderId) {
        modelFeedback = { state: 'saving', message: `Đang xem ${nextTitle} — bấm "💾 Lưu kết nối AI" để áp dụng.` };
      } else {
        modelFeedback = null;
      }
      render();
      restoreFocusState(focusState);
      return;
    }
    if (action === 'save-key') {
      const input = host?.querySelector('[data-ai-field="key"]');
      const keyName = host?.querySelector('[data-ai-field="key-name"]')?.value || 'OPENAI_API_KEY';
      const value = (input?.value || '').trim();
      if (input) input.value = '';
      clearHostKeyDraft(host);
      if (!value) {
        const focusState = captureFocusState(host, false);
        error = 'Dán khóa API trước khi bấm Lưu.';
        render();
        restoreFocusState(focusState);
        return;
      }
      await perform('save-key', { value, key_name: keyName }, '', host);
      return;
    }
    if (action === 'delete-key') {
      const keyName = host?.querySelector('[data-ai-field="key-name"]')?.value || 'OPENAI_API_KEY';
      if (window.confirm(`Xóa khóa ${keyName} đã lưu trong Windows của PC này?`)) {
        await perform('delete-key', { key_name: keyName }, '', host);
      }
      return;
    }
    if (action === 'save-provider-model') {
      const { providerId, model, effort } = selectedFormValues(host);
      if (!model) {
        modelFeedback = { state: 'error', message: 'Chọn hoặc nhập tên model trước khi lưu.' };
        renderModelFeedback();
        return;
      }
      const modelField = PROVIDER_MODEL_FIELD[providerId] || 'model';
      const payload = {
        ...(data?.settings || {}),
        provider: providerId,
        model,
        [modelField]: model,
      };
      if (providerId === 'codex') {
        payload.codex_reasoning_effort = effort;
        payload.reasoning_effort = effort;
      }
      await perform('settings', payload, 'saving', host);
      return;
    }
    if (action === 'probe-model') {
      const { providerId, model, effort } = selectedFormValues(host);
      const body = { provider: providerId };
      if (model) body.model = model;
      if (providerId === 'codex' && effort) body.reasoning_effort = effort;
      await perform('probe-model', body, 'probing', host);
      return;
    }
    if (action === 'login') {
      await perform('login', { confirmed: true }, '', host);
      return;
    }
    if (action === 'cancel') {
      await perform('cancel', { login_id: data?.codex?.login?.id }, '', host);
      return;
    }
    await perform(action, {}, '', host);
  }

  function onInput(event) {
    const host = event.currentTarget;
    if (event.target.matches('[data-ai-field="custom-model"]')) {
      const draft = getHostDraft(host, currentProviderId(), true);
      if (draft) {
        draft.customModel = event.target.value;
        draft.hasCustomModel = true;
      }
    } else if (event.target.matches('[data-ai-field="key"]')) {
      const draft = getHostDraft(host, currentProviderId(), true);
      if (draft) {
        draft.key = event.target.value;
        draft.hasKey = true;
      }
    }
  }

  function onChange(event) {
    const host = event.currentTarget;
    if (event.target.matches('[data-ai-field="preset"]')) {
      const draft = getHostDraft(host, currentProviderId(), true);
      if (draft) {
        draft.preset = event.target.value;
        draft.hasPreset = true;
      }
      const inp = host?.querySelector('[data-ai-field="custom-model"]');
      if (inp) {
        if (event.target.value === '__custom__') inp.focus();
        else {
          inp.value = event.target.value;
          if (draft) {
            draft.customModel = inp.value;
            draft.hasCustomModel = true;
          }
        }
      }
      modelFeedback = null;
      renderModelFeedback();
    } else if (event.target.matches('[data-ai-field="effort"]')) {
      const draft = getHostDraft(host, currentProviderId(), true);
      if (draft) {
        draft.effort = event.target.value;
        draft.hasEffort = true;
      }
    } else if (event.target.matches('[data-ai-field="key-name"]')) {
      const draft = getHostDraft(host, currentProviderId(), true);
      if (draft) {
        draft.keyName = event.target.value;
        draft.hasKeyName = true;
      }
    } else if (event.target.matches('[data-ai-field="custom-model"], [data-ai-field="key"]')) {
      onInput(event);
    }
  }

  function mount(element) {
    if (!element) return;
    pause();
    pruneHosts();
    mountedHosts.add(element);
    getHostPrefix(element);
    error = '';
    modelFeedback = null;
    busy = false;
    deferredRender = false;
    if (!boundTargets.has(element)) {
      boundTargets.add(element);
      element.addEventListener('pointerdown', beginPointerInteraction);
      element.addEventListener('mousedown', beginPointerInteraction);
      element.addEventListener('input', onInput);
      element.addEventListener('click', onClick);
      element.addEventListener('change', onChange);
      element.addEventListener('focusout', () => {
        scheduleDeferredFlush();
      });
      element.addEventListener('keydown', event => {
        if (!event.target.matches('[role="radio"]') || !['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
        const choices = [...element.querySelectorAll('[role="radio"]:not(:disabled)')];
        if (!choices.length) return;
        event.preventDefault();
        const index = choices.indexOf(event.target);
        const next = event.key === 'Home' ? 0 : event.key === 'End' ? choices.length - 1 : (index + (event.key === 'ArrowRight' ? 1 : -1) + choices.length) % choices.length;
        choices[next].focus();
        choices[next].click();
      });
    }
    render();
    refresh();
  }

  window.addEventListener('pointerup', endPointerInteraction, true);
  window.addEventListener('pointercancel', endPointerInteraction, true);
  window.addEventListener('mouseup', endPointerInteraction, true);
  window.addEventListener('blur', endPointerInteraction);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) clearTimeout(timer);
    else if (visible()) refresh();
  });
  window.addEventListener('pagehide', pause);
  window.SunnyAIConnection = { mount, pause, refresh, getData: () => data };
})();
