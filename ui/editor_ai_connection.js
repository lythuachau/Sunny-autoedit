(() => {
  'use strict';
  const endpoint = '/api/editor/ai-connection/';
  const activeLogin = login => ['starting', 'pending'].includes(login?.state);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[char]));
  const labels = {connected:'Đã kết nối', unchecked:'Chưa kiểm tra', signed_out:'Chưa đăng nhập', missing_cli:'Chưa có Codex CLI', other_auth:'Phiên xác thực khác', error:'Chưa xác minh', missing_key:'Chưa có khóa', auth_rejected:'Kiểm tra quyền API', rate_limited:'Đang giới hạn lượt', timeout:'Hết thời gian chờ', network_error:'Lỗi kết nối', credential_store_error:'Lỗi kho khóa Windows', invalid_key_format:'Định dạng khóa chưa đúng', redirect_blocked:'Địa chỉ kiểm tra đã đổi', service_error:'Dịch vụ chưa sẵn sàng', invalid_response:'Phản hồi chưa hợp lệ'};
  let target = null;
  let data = null;
  let busy = false;
  let error = '';
  let modelFeedback = null;
  let timer = 0;
  let generation = 0;
  let statusSequence = 0;

  function visible() {
    return target?.isConnected && target.getClientRects().length > 0 && !document.hidden;
  }

  function pause() {
    clearTimeout(timer);
    timer = 0;
    generation += 1;
  }

  async function request(action, body) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 30000);
    try {
      const response = await fetch(endpoint + action, {
        method: body === undefined ? 'GET' : 'POST',
        headers: body === undefined ? {} : {'Content-Type':'application/json'},
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: controller.signal,
        cache: 'no-store',
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Chưa xử lý được kết nối AI.');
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
      render();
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
      const changed = JSON.stringify(data) !== JSON.stringify(next) || error;
      if (data?.settings.api_model !== next.settings.api_model) modelFeedback = null;
      data = next;
      error = '';
      if (changed) render();
      if (wasPending && data.codex.login.state === 'succeeded') {
        await perform('check-codex');
        return;
      }
    } catch (reason) {
      if (version !== generation || sequence !== statusSequence || busy) return;
      modelFeedback = null;
      error = reason.message || 'Chưa tải được kết nối AI của PC này.';
      render();
    }
    schedule();
  }

  function renderModelFeedback() {
    const message = target?.querySelector('#aiConnectionModelFeedback');
    if (!message) return;
    message.textContent = modelFeedback?.message || '';
    message.dataset.state = modelFeedback?.state || '';
  }

  function render() {
    if (!target?.isConnected) return;
    const settings = data?.settings || {provider:'codex', api_model:''};
    const codex = data?.codex || {};
    const api = data?.api || {};
    const models = api.credential_accepted ? api.details?.models || [] : [];
    const modelReady = api.credential_accepted && models.length > 0;
    const selectedModel = modelFeedback?.model ?? settings.api_model;
    const login = codex.login || {};
    const challengeURL = ['https://auth.openai.com/codex/device', 'https://chatgpt.com/codex/device'].includes(login.verification_url?.replace(/\/$/, '')) ? login.verification_url : '';
    const pending = activeLogin(login);
    const disabled = busy ? ' disabled' : '';
    const selectionDisabled = busy || pending || !data ? ' disabled' : '';
    const badge = state => `<span class="badge-3d ${state === 'connected' ? 'badge-stock' : 'badge-need'}">${esc(labels[state] || state || 'Chưa kiểm tra')}</span>`;
    target.innerHTML = `
      <section class="card-3d ai-connection" aria-labelledby="aiConnectionTitle">
        <h3 id="aiConnectionTitle">AI đọc hình video · Kết nối trên PC này</h3>
        <p>Chọn Codex đã đăng nhập hoặc OpenAI API. Lựa chọn này lưu riêng trên máy trạm, tách khỏi cấu hình dựng và không đổi phiên Codex khi chuyển sang API.</p>
        <div class="ai-connection-options" role="radiogroup" aria-label="Phương thức kết nối AI">
          <button type="button" role="radio" aria-checked="${settings.provider === 'codex'}" class="btn-3d ${settings.provider === 'codex' ? 'btn-primary-3d' : 'btn-secondary-3d'}" data-ai-action="provider" data-ai-provider="codex"${selectionDisabled}>Codex / ChatGPT<small>Dùng phiên Codex trên PC này</small></button>
          <button type="button" role="radio" aria-checked="${settings.provider === 'openai'}" class="btn-3d ${settings.provider === 'openai' ? 'btn-primary-3d' : 'btn-secondary-3d'}" data-ai-action="provider" data-ai-provider="openai"${selectionDisabled}>OpenAI API<small>Dùng khóa API riêng của người dùng</small></button>
        </div>
        ${settings.provider === 'codex' ? `
          <div class="ai-connection-panel">
            <div class="ai-connection-status"><b>Codex CLI</b>${badge(codex.state)}</div>
            <p role="status">${esc(codex.message || 'Đang tải trạng thái…')}</p>
            <div class="ai-connection-actions">
              <button type="button" class="btn-3d btn-secondary-3d" data-ai-action="check-codex"${disabled}>Kiểm tra Codex</button>
              ${codex.state !== 'connected' ? `<button type="button" class="btn-3d btn-primary-3d" data-ai-action="login"${busy || pending || !codex.installed || codex.state === 'other_auth' ? ' disabled' : ''}>Đăng nhập Codex</button>` : ''}
              ${pending ? `<button type="button" class="btn-3d" data-ai-action="cancel"${disabled}>Hủy chờ đăng nhập</button>` : ''}
              ${codex.state === 'missing_cli' ? `<a class="btn-3d btn-secondary-3d" href="https://developers.openai.com/codex/quickstart/" target="_blank" rel="noopener noreferrer">Hướng dẫn cài Codex ↗</a><button type="button" class="btn-3d" data-ai-action="copy-install">Chép lệnh cài Codex</button>` : ''}
            </div>
            ${pending ? `<div class="ai-connection-challenge"><p>${esc(login.message)}</p>${challengeURL && login.user_code ? `<a href="${esc(challengeURL)}" target="_blank" rel="noopener noreferrer">Mở trang đăng nhập OpenAI ↗</a><code class="ai-connection-code">${esc(login.user_code)}</code><p>Nhập mã trên trang OpenAI. Không gửi mã hoặc thông tin đăng nhập vào chat. Luồng chờ tối đa 15 phút.</p>` : '<p>Đang chờ mã thiết bị…</p>'}</div>` : login.message ? `<p role="status">${esc(login.message)}</p>` : ''}
          </div>
        ` : `
          <div class="ai-connection-panel">
            <div class="ai-connection-status"><b>OpenAI API</b>${badge(api.state)}<span>${api.stored_in_windows ? 'Khóa đã lưu Windows Vault' : api.configured_anywhere ? 'Có khóa từ môi trường Windows' : api.storage_error ? 'Chưa đọc được kho khóa' : 'Chưa có khóa trên PC này'}</span></div>
            <p role="status">${esc(api.message || 'Chưa kiểm tra kết nối API.')}</p>
            <label class="field-label" for="aiConnectionKey">Khóa OpenAI API mới</label>
            <div class="ai-connection-key">
              <input class="input-3d mono" type="password" id="aiConnectionKey" autocomplete="new-password" spellcheck="false" placeholder="Dán API key vào đây, không gửi vào chat"${disabled}>
              <button type="button" class="btn-3d btn-primary-3d" data-ai-action="save-key"${disabled}>Lưu khóa Windows</button>
            </div>
            <div class="ai-connection-actions">
              <button type="button" class="btn-3d btn-secondary-3d" data-ai-action="check-api"${disabled}>Kiểm tra API / Lấy danh sách model</button>
              <button type="button" class="btn-3d" data-ai-action="delete-key"${disabled}>Xóa khóa Windows</button>
            </div>
            <label class="field-label" for="aiConnectionModel">Model đọc ảnh</label>
            <div class="ai-connection-model">
              <select class="input-3d mono" id="aiConnectionModel"${busy || !modelReady ? ' disabled' : ''}>
                <option value="">${!api.credential_accepted ? 'Xác thực API để tải danh sách model' : !models.length ? 'Chưa có model đọc ảnh được hỗ trợ' : 'Chọn model đọc ảnh'}</option>
                ${models.map(model => `<option value="${esc(model)}"${model === selectedModel ? ' selected' : ''}>${esc(model)}</option>`).join('')}
              </select>
              <button type="button" class="btn-3d" data-ai-action="save-model" aria-describedby="aiConnectionModelFeedback"${busy || !modelReady ? ' disabled' : ''}>${modelFeedback?.state === 'saving' ? 'Đang lưu…' : 'Lưu model'}</button>
            </div>
            <p id="aiConnectionModelFeedback" class="ai-connection-feedback" role="status" aria-live="polite" aria-atomic="true"></p>
            ${settings.api_model && !models.includes(settings.api_model) ? `<p>Model đã lưu: ${esc(settings.api_model)}. Kiểm tra API và chọn lại nếu model này không còn trong danh sách.</p>` : ''}
            <p>Danh sách lấy từ API của tài khoản và lọc theo <a href="https://developers.openai.com/api/docs/guides/images-vision" target="_blank" rel="noopener noreferrer">danh mục đọc ảnh OpenAI</a>; không cần nhập tên model. Không hiện model âm thanh, embedding hoặc tạo ảnh. Chưa gửi ảnh kiểm thử hoặc xác minh hạn mức phân tích. Khi phân tích, API dùng cách tính phí riêng của OpenAI Platform.</p>
          </div>
        `}
        <p class="ai-connection-note">Lưu kết nối hoặc kiểm tra không gửi video/ảnh để phân tích. Khóa API nằm trong Windows Credential Manager; phiên Codex do Codex quản lý. Không đồng bộ khóa hoặc phiên đăng nhập lên NAS/GitHub.</p>
        <p class="ai-connection-error" role="status">${esc(error)}</p>
        <div class="ai-connection-actions"><button type="button" class="btn-3d" data-ai-action="refresh"${disabled}>${busy ? 'Đang xử lý…' : 'Tải lại trạng thái'}</button></div>
      </section>`;
    renderModelFeedback();
  }

  async function perform(action, body = {}, modelToSave = '') {
    if (busy) return;
    const focused = document.activeElement;
    const focusAction = focused?.dataset.aiAction;
    const focusProvider = focused?.dataset.aiProvider;
    busy = true;
    statusSequence += 1;
    clearTimeout(timer);
    error = '';
    modelFeedback = modelToSave ? {state:'saving', model:modelToSave, message:'Đang lưu model…'} : null;
    const version = generation;
    render();
    try {
      const next = await request(action, body);
      if (version !== generation) return;
      if (modelToSave && next.settings?.api_model !== modelToSave) throw new Error('Chưa xác nhận model đã lưu. Tải lại trạng thái để kiểm tra trước khi thử lại.');
      data = next;
      if (modelToSave) modelFeedback = {state:'success', model:modelToSave, message:`Đã lưu model ${modelToSave} trên PC này.`};
    } catch (reason) {
      if (version !== generation) return;
      const message = reason.message || 'Chưa hoàn tất thao tác AI.';
      if (modelToSave) modelFeedback = {state:'error', model:modelToSave, message};
      else error = message;
    } finally {
      if (version === generation) {
        busy = false;
        render();
        schedule();
        const candidates = [...target.querySelectorAll('[data-ai-action]:not(:disabled)')];
        candidates.find(button => button.dataset.aiAction === focusAction && button.dataset.aiProvider === focusProvider)?.focus({preventScroll:true});
      }
    }
  }

  async function onClick(event) {
    const button = event.target.closest('[data-ai-action]');
    if (!button || button.disabled || busy) return;
    const action = button.dataset.aiAction;
    modelFeedback = null;
    renderModelFeedback();
    if (action === 'refresh') { await refresh(); return; }
    if (action === 'copy-install') {
      try { await navigator.clipboard.writeText('npm install -g @openai/codex'); window.showToast?.('Đã chép lệnh cài Codex chính thức.'); }
      catch { error = 'Lệnh cài Codex: npm install -g @openai/codex'; render(); }
      return;
    }
    if (action === 'provider') {
      await perform('settings', {...data.settings, provider:button.dataset.aiProvider});
    } else if (action === 'save-key') {
      const input = document.getElementById('aiConnectionKey');
      const value = input.value.trim();
      input.value = '';
      if (!value) { error = 'Dán khóa API trước khi bấm Lưu.'; render(); return; }
      await perform(action, {value});
    } else if (action === 'delete-key') {
      if (window.confirm('Xóa khóa OpenAI đã lưu trong Windows của PC này? Khóa từ môi trường, nếu có, vẫn giữ nguyên.')) await perform(action);
    } else if (action === 'save-model') {
      const model = document.getElementById('aiConnectionModel').value;
      if (!model) {
        modelFeedback = {state:'error', model:'', message:'Chọn một model đọc ảnh trong danh sách trước khi lưu.'};
        renderModelFeedback();
        return;
      }
      await perform('settings', {...data.settings, api_model:model}, model);
    } else if (action === 'login') {
      await perform(action, {confirmed:true});
    } else if (action === 'cancel') {
      await perform(action, {login_id:data.codex.login.id});
    } else {
      await perform(action);
    }
  }

  function onChange(event) {
    if (event.target.id !== 'aiConnectionModel') return;
    modelFeedback = null;
    renderModelFeedback();
  }

  function mount(element) {
    pause();
    target = element;
    data = null;
    error = '';
    modelFeedback = null;
    busy = false;
    target.addEventListener('click', onClick);
    target.addEventListener('change', onChange);
    target.addEventListener('keydown', event => {
      if (!event.target.matches('[role="radio"]') || !['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
      const choices = [...target.querySelectorAll('[role="radio"]:not(:disabled)')];
      if (!choices.length) return;
      event.preventDefault();
      const index = choices.indexOf(event.target);
      const next = event.key === 'Home' ? 0 : event.key === 'End' ? choices.length - 1 : (index + (event.key === 'ArrowRight' ? 1 : -1) + choices.length) % choices.length;
      choices[next].focus();
      choices[next].click();
    });
    render();
    refresh();
  }

  document.addEventListener('visibilitychange', () => {
    if (document.hidden) clearTimeout(timer);
    else if (visible()) refresh();
  });
  window.addEventListener('pagehide', pause);
  window.SunnyAIConnection = {mount, pause};
})();
