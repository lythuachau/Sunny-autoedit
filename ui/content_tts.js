'use strict';

(() => {
  const libraryNames = {shared: 'Giọng cộng đồng', default: 'Giọng có sẵn', system: 'Giọng hệ thống', cloned: 'Giọng riêng của tài khoản'};
  const libraries = {elevenlabs: ['shared', 'default'], minimax: ['system', 'cloned'], capcut: ['system']};
  const activeStates = new Set(['submitting', 'pending', 'processing', 'downloading']);
  const stateNames = {quoted: 'Đã có ước tính · chưa dùng credit', submitting: 'Đang gửi lượt tạo tới Vibi…', pending: 'Vibi đã nhận lượt tạo', processing: 'Vibi đang tạo giọng đọc…', downloading: 'Đang tải audio về máy Content…', completed: 'Audio đã sẵn sàng', failed: 'Lượt tạo chưa hoàn tất', unknown: 'Kết quả gửi chưa xác định', expired: 'Ước tính đã hết hạn'};
  const tts = {configured: false, canManageKey: false, loading: false, quoting: false, checking: false, attaching: false, voices: [], selected: null, models: [], languages: [], page: 1, hasMore: false, fetchVersion: 0, catalogVersion: 0, contextVersion: 0, task: null, quote: null, timer: 0, polls: 0};
  let searchTimer;

  function model() { return tts.models.find(item => item.id === $('ttsModel').value); }
  function countCharacters() { return Array.from($('singleScriptTextarea').value).length; }
  function credits(value) { return Number(value).toLocaleString('vi-VN', {maximumFractionDigits: 6}); }
  function options(select, rows, selected = '') {
    select.replaceChildren(...rows.map(row => {
      const option = document.createElement('option');
      option.value = row.value;
      option.textContent = row.label;
      option.selected = row.value === selected;
      return option;
    }));
  }
  function feedback(text, kind = '') { message('ttsMessage', text, kind); }
  function stopPolling() { clearTimeout(tts.timer); tts.timer = 0; }
  function stopPlayer(player) { player.pause(); player.removeAttribute('src'); player.load(); player.hidden = true; }
  async function scriptMatches(task) {
    const text = $('singleScriptTextarea').value;
    try {
      const result = await request('/api/content/tts/check-script', {task_id: task.id, text});
      return result.matches === true && $('singleScriptTextarea').value === text;
    } catch (error) {
      feedback(error.message + ' Kiểm tra lại kết nối với máy Content rồi thử lại.', 'error');
      return null;
    }
  }
  function sync() {
    const current = model();
    const length = countCharacters();
    const working = studio.busy || tts.loading || tts.quoting;
    $('ttsControls').disabled = working || !tts.configured;
    $('btnTtsConnect').disabled = working || !tts.canManageKey;
    $('ttsApiKey').disabled = working || !tts.canManageKey;
    $('btnTtsReload').disabled = working;
    $('btnTtsReload').textContent = tts.loading ? 'Đang tải giọng…' : 'Kết nối Vibi';
    $('btnTtsReload').setAttribute('aria-busy', String(tts.loading));
    $('btnTtsPrevious').disabled = working || tts.page <= 1;
    $('btnTtsNext').disabled = working || !tts.hasMore;
    $('btnTtsQuote').disabled = working || !tts.configured || !tts.selected || !current || current.credit_rate === null || !length || length > current.max_characters || !$('ttsLanguage').value || activeStates.has(tts.task?.status);
    $('btnTtsAttach').disabled = studio.busy || tts.attaching;
    $('btnTtsCheckTask').disabled = studio.busy || tts.checking || (!tts.configured && tts.task?.status !== 'completed');
    $('ttsSpeed').disabled = working || current?.supports_speed === false;
    if (current && Number.isFinite(current.credit_rate)) {
      $('ttsEstimate').textContent = `${length.toLocaleString('vi-VN')} ký tự · ước tính ${credits(Math.ceil(length * current.credit_rate))} credit${length > current.max_characters ? ' · vượt giới hạn model' : ''}.`;
    } else if (current && current.credit_rate === null) {
      $('ttsEstimate').textContent = 'Vibi chưa trả đơn giá của model này. Chọn model có đơn giá để xác nhận chi phí trước khi tạo.';
    } else {
      $('ttsEstimate').textContent = tts.configured ? 'Chọn model và giọng để xem ước tính credit.' : 'Nhập kịch bản và kết nối Vibi để xem ước tính credit.';
    }
  }
  function renderVoices() {
    const container = $('ttsVoiceList');
    if (!tts.voices.length) {
      container.innerHTML = '<p class="tts-empty">Chưa có giọng khớp bộ lọc. Thử đổi ngôn ngữ, thư viện hoặc từ khóa.</p>';
    } else {
      container.innerHTML = tts.voices.map((voice, index) => `<div class="tts-voice" data-selected="${voice.id === tts.selected?.id}"><label><input type="radio" name="ttsVoice" value="${index}" ${voice.id === tts.selected?.id ? 'checked' : ''}><span><strong>${escapeHtml(voice.name)}</strong></span></label><button class="btn" type="button" data-tts-preview="${index}" ${voice.preview_url ? '' : 'disabled'} aria-label="Nghe mẫu ${escapeHtml(voice.name)}">Nghe mẫu</button></div>`).join('');
    }
    $('ttsPagination').hidden = !tts.voices.length && tts.page === 1;
    $('ttsPageLabel').textContent = 'Trang ' + tts.page;
    sync();
  }
  function configureModel() {
    const current = model();
    const previous = $('ttsLanguage').value;
    const available = tts.languages.filter(item => !current?.languages?.length || current.languages.includes(item.code));
    const preferred = available.find(item => ['vi', 'vietnamese'].includes(item.code.toLowerCase()))?.code || available[0]?.code || '';
    options($('ttsLanguage'), available.map(item => ({value: item.code, label: ['vi', 'vietnamese'].includes(item.code.toLowerCase()) ? 'Tiếng Việt' : item.name || item.code})), available.some(item => item.code === previous) ? previous : preferred);
    const eleven = $('ttsProvider').value === 'elevenlabs';
    $('ttsSpeed').min = eleven ? '0.7' : '0.5';
    $('ttsSpeed').max = eleven ? '1.2' : '2';
    $('ttsSpeed').value = '1';
    $('ttsSpeedValue').textContent = '1,00×';
    $('ttsStabilityField').hidden = !eleven;
    $('ttsPitchField').hidden = eleven;
    const neutral = $('ttsGender').querySelector('option[value="neutral"]');
    neutral.hidden = $('ttsProvider').value === 'minimax';
    if (neutral.hidden && $('ttsGender').value === 'neutral') $('ttsGender').value = '';
    tts.selected = null;
    sync();
  }
  async function loadVoices(page = 1) {
    if (!tts.configured) return;
    const version = ++tts.fetchVersion;
    tts.loading = true;
    tts.selected = null;
    tts.voices = [];
    stopPlayer($('ttsSamplePlayer'));
    $('ttsSampleLabel').hidden = true;
    $('ttsVoiceList').setAttribute('aria-busy', 'true');
    $('ttsVoiceList').innerHTML = '<p class="tts-empty">Đang tải mẫu giọng từ Vibi…</p>';
    sync();
    const params = new URLSearchParams({provider: $('ttsProvider').value, library: $('ttsLibrary').value, language: $('ttsLanguage').value, gender: $('ttsGender').value, search: $('ttsVoiceSearch').value.trim(), page: String(page)});
    try {
      const data = await request('/api/content/tts/voices?' + params);
      if (version !== tts.fetchVersion) return;
      tts.voices = data.voices || [];
      tts.page = data.page;
      tts.hasMore = data.has_more === true;
      renderVoices();
    } catch (error) {
      if (version !== tts.fetchVersion) return;
      tts.voices = [];
      $('ttsVoiceList').innerHTML = '<p class="tts-empty">Chưa tải được thư viện giọng. Bấm Kết nối Vibi để thử lại.</p>';
      feedback(error.message, 'error');
    } finally {
      if (version === tts.fetchVersion) { tts.loading = false; $('ttsVoiceList').removeAttribute('aria-busy'); sync(); }
    }
  }
  async function loadCatalog() {
    clearTimeout(searchTimer);
    const provider = $('ttsProvider').value;
    const version = ++tts.catalogVersion;
    ++tts.fetchVersion;
    tts.loading = true;
    tts.selected = null;
    tts.models = [];
    tts.languages = [];
    tts.voices = [];
    options($('ttsModel'), [{value: '', label: 'Đang tải model…'}]);
    options($('ttsLanguage'), [{value: '', label: 'Đang tải ngôn ngữ…'}]);
    $('ttsVoiceList').innerHTML = '<p class="tts-empty">Đang tải model và ngôn ngữ từ Vibi…</p>';
    options($('ttsLibrary'), libraries[provider].map(value => ({value, label: libraryNames[value]})));
    sync();
    try {
      const data = await request('/api/content/tts/catalog?provider=' + encodeURIComponent(provider), null, 120000);
      if (version !== tts.catalogVersion) return;
      tts.models = data.models || [];
      tts.languages = data.languages || [];
      const preferred = tts.models.find(item => item.id === (provider === 'elevenlabs' ? 'eleven_v3' : provider === 'minimax' ? 'speech-2.8-hd' : 'capcut'))?.id || tts.models[0]?.id || '';
      options($('ttsModel'), tts.models.map(item => ({value: item.id, label: item.name})), preferred);
      configureModel();
      tts.loading = false;
      await loadVoices();
    } catch (error) {
      if (version === tts.catalogVersion) feedback(error.message, 'error');
    } finally {
      if (version === tts.catalogVersion) { tts.loading = false; sync(); }
    }
  }
  async function connect(saveKey = false) {
    if (studio.busy || tts.loading || tts.quoting) return;
    const secret = saveKey && tts.canManageKey ? $('ttsApiKey').value.trim() : '';
    if (!secret && !tts.configured) {
      feedback(tts.canManageKey ? 'Nhập API key Vibi trực tiếp trong ô kết nối.' : 'Cấu hình API key Vibi tại localhost trên máy Content trước khi dùng qua LAN.', 'error');
      if (tts.canManageKey) { $('ttsConnectionDetails').open = true; $('ttsApiKey').focus(); }
      return;
    }
    tts.loading = true;
    sync();
    try {
      const result = await request('/api/content/tts/connect', {api_key: secret});
      tts.configured = true;
      $('ttsConnectionBadge').textContent = credits(result.credit_balance) + ' credit';
      $('ttsConnectionDetails').open = false;
      feedback(secret ? 'Đã lưu khóa vào Windows và kết nối Vibi. Chưa dùng credit tạo audio.' : 'Đã cập nhật kết nối và thư viện Vibi.', 'success');
      await loadCatalog();
    } catch (error) {
      feedback(error.message, 'error');
      if (saveKey && tts.canManageKey) $('ttsConnectionDetails').open = true;
    } finally {
      if (saveKey) $('ttsApiKey').value = '';
      tts.loading = false;
      sync();
    }
  }
  function renderTask(task) {
    tts.task = task;
    $('ttsTaskPanel').hidden = !task;
    if (!task) { stopPlayer($('ttsGeneratedPlayer')); sync(); return; }
    $('ttsTaskStatus').textContent = stateNames[task.status] || 'Đang kiểm tra lượt tạo…';
    const cost = task.credits_deducted !== null && task.credits_deducted !== undefined ? 'Đã trừ ' + credits(task.credits_deducted) + ' credit' : 'Ước tính ' + credits(task.estimated_credits) + ' credit';
    $('ttsTaskMeta').textContent = [task.provider_name, task.voice_name, task.model_name, task.character_count.toLocaleString('vi-VN') + ' ký tự', cost].filter(Boolean).join(' · ');
    $('ttsTaskProgress').hidden = !activeStates.has(task.status);
    $('ttsTaskProgress').value = task.progress || 0;
    const complete = task.status === 'completed';
    if (!complete && $('ttsGeneratedPlayer').getAttribute('src')) stopPlayer($('ttsGeneratedPlayer'));
    $('ttsGeneratedPlayer').hidden = !complete;
    $('btnTtsAttach').hidden = !complete;
    $('ttsDownload').hidden = !complete;
    $('ttsAttachHint').hidden = !complete;
    $('btnTtsCheckTask').hidden = complete || ['expired', 'failed'].includes(task.status);
    $('btnTtsCheckTask').textContent = task.status === 'quoted' ? 'Xem lại xác nhận' : 'Kiểm tra tiến độ';
    if (complete && /^\/api\/content\/tts\/audio\/[a-f0-9]{32}$/.test(task.audio_url)) {
      if ($('ttsGeneratedPlayer').getAttribute('src') !== task.audio_url) $('ttsGeneratedPlayer').src = task.audio_url;
      $('ttsDownload').href = task.audio_url;
      $('ttsDownload').download = task.file_name;
    }
    if (task.error) feedback(task.error, 'error');
    else if (task.status === 'unknown') feedback('Giữ nguyên lượt này và kiểm tra lịch sử trên Vibi trước khi tạo lượt mới để tránh tính phí lặp.', 'error');
    sync();
  }
  function schedulePoll() {
    stopPolling();
    if (document.hidden || !activeStates.has(tts.task?.status)) return;
    if (tts.polls >= 100) { feedback('Vibi vẫn đang xử lý. Bấm Kiểm tra tiến độ để tiếp tục theo dõi lượt cũ, không tạo thêm lượt.'); return; }
    tts.timer = setTimeout(() => checkTask(true), 3000);
  }
  async function checkTask(automatic = false) {
    const identity = studio.ttsTaskId;
    const version = tts.contextVersion;
    if (!/^[a-f0-9]{32}$/.test(identity) || tts.checking) return;
    tts.checking = true;
    if (!automatic) tts.polls = 0;
    sync();
    try {
      const task = await request('/api/content/tts/tasks/' + identity, null, 180000);
      if (version !== tts.contextVersion || identity !== studio.ttsTaskId) return;
      renderTask(task);
      tts.polls++;
      if (task.status === 'completed') feedback('Audio đã sẵn sàng. ' + (task.credits_deducted == null ? 'Vibi chưa trả số credit thực tế.' : 'Vibi ghi nhận ' + credits(task.credits_deducted) + ' credit.') + ' Nghe thử rồi gắn vào bài; chưa tự lưu lên NAS.', 'success');
      schedulePoll();
    } catch (error) {
      if (version === tts.contextVersion) feedback(error.message + ' Lượt hiện tại được giữ lại; bấm Kiểm tra tiến độ, không cần gửi lại.', 'error');
    } finally {
      if (version === tts.contextVersion) { tts.checking = false; sync(); }
    }
  }
  async function openConfirmation(task) {
    const matches = await scriptMatches(task);
    if (matches === null) return;
    if (!matches) { feedback('Kịch bản đã thay đổi từ khi lấy ước tính. Bấm Tạo giọng đọc để chuẩn bị lượt theo nội dung mới.', 'error'); return; }
    tts.quote = task;
    $('ttsConfirmSummary').textContent = `${task.provider_name} · ${task.voice_name} · ${task.model_name}. ${task.character_count.toLocaleString('vi-VN')} ký tự, ước tính ${credits(task.estimated_credits)} credit. Số dư khi kiểm tra: ${credits(task.credit_balance)} credit.`;
    if (!$('ttsConfirmDialog').open) $('ttsConfirmDialog').showModal();
    $('btnTtsCancel').focus();
  }
  async function prepareQuote() {
    if ($('btnTtsQuote').disabled) return;
    if (tts.task?.status === 'unknown' && !confirm('Lượt trước chưa xác định kết quả. Tạo lượt mới có thể tính phí thêm nếu Vibi đã nhận lượt trước. Anh đã kiểm tra lịch sử Vibi và muốn chuẩn bị lượt mới?')) return;
    saveDraft();
    tts.quoting = true;
    setBusy(true);
    sync();
    try {
      const task = await request('/api/content/tts/quote', {provider: $('ttsProvider').value, model_id: $('ttsModel').value, voice_id: tts.selected.id, language_code: $('ttsLanguage').value, text: $('singleScriptTextarea').value, speed: Number($('ttsSpeed').value), stability: Number($('ttsStability').value), pitch: Number($('ttsPitch').value)}, 120000);
      studio.ttsTaskId = task.id;
      saveDraft();
      renderTask(task);
      feedback('Đã có ước tính. Chưa gửi lượt tạo và chưa dùng credit.');
      await openConfirmation(task);
    } catch (error) { feedback(error.message, 'error'); }
    finally { tts.quoting = false; setBusy(false); sync(); }
  }
  async function createAudio() {
    const quote = tts.quote;
    if (!quote || quote.id !== studio.ttsTaskId) return;
    const matches = await scriptMatches(quote);
    if (matches === null) return;
    if (!matches) { $('ttsConfirmDialog').close(); feedback('Kịch bản đã đổi. Lấy lại ước tính trước khi tạo audio.', 'error'); return; }
    $('ttsConfirmDialog').close();
    tts.quote = null;
    setBusy(true);
    renderTask({...quote, status: 'submitting'});
    try {
      const task = await request('/api/content/tts/create', {quote_id: quote.id, confirmed: true}, 70000);
      renderTask(task);
      feedback('Vibi đã nhận lượt tạo. Anh có thể tiếp tục soạn; tool sẽ cập nhật audio khi hoàn tất.');
      tts.polls = 0;
      schedulePoll();
    } catch (error) {
      feedback(error.message + ' Giữ nguyên mã lượt này và kiểm tra tiến độ trước khi tạo lượt mới.', 'error');
      await checkTask();
    } finally { setBusy(false); sync(); }
  }
  async function attachAudio() {
    const task = tts.task;
    const version = tts.contextVersion;
    if (studio.busy || task?.status !== 'completed' || tts.attaching) return;
    const matches = await scriptMatches(task);
    if (matches === null) return;
    if (!matches && !confirm('Audio này được tạo từ bản kịch bản trước khi sửa. Vẫn gắn audio đó vào bài hiện tại?')) return;
    if ((studio.audio || studio.savedAudio) && !confirm('Thay audio đang chọn/có trên bài bằng audio Vibi này khi anh bấm Lưu?')) return;
    tts.attaching = true;
    sync();
    try {
      const response = await fetch(task.audio_url);
      if (!response.ok) throw new Error('Chưa tải được audio trên máy Content. Kiểm tra lại tiến độ lượt này.');
      const blob = await response.blob();
      if (version !== tts.contextVersion || task.id !== studio.ttsTaskId) return;
      if (!blob.size || blob.size > 100 * 1024 * 1024) throw new Error('Tệp audio chưa có dữ liệu hợp lệ.');
      studio.audio = new File([blob], task.file_name, {type: blob.type || 'audio/mpeg'});
      updateCompose();
      saveDraft();
      feedback('Đã gắn audio Vibi vào bài đang mở. Bấm Lưu kịch bản & audio để ghi lên NAS.', 'success');
      showToast('Đã chuẩn bị audio Vibi cho bài này. Chưa ghi lên NAS.');
    } catch (error) { feedback(error.message, 'error'); }
    finally { tts.attaching = false; sync(); }
  }
  function restoreTask() {
    ++tts.contextVersion;
    stopPolling();
    tts.quote = null;
    tts.polls = 0;
    tts.checking = false;
    if ($('ttsConfirmDialog').open) $('ttsConfirmDialog').close();
    renderTask(null);
    if (studio.ttsTaskId) { $('ttsStudio').open = true; checkTask(); }
  }
  async function loadRecent() {
    $('btnTtsRestore').disabled = true;
    try {
      const data = await request('/api/content/tts/tasks');
      options($('ttsRecentTasks'), data.tasks.length ? data.tasks.map(task => ({value: task.id, label: new Date(task.created_at * 1000).toLocaleString('vi-VN') + ' · ' + task.voice_name + ' · ' + (stateNames[task.status] || task.status)})) : [{value: '', label: 'Chưa có lượt tạo trong tài khoản này'}]);
      $('btnTtsRestore').disabled = !data.tasks.length;
    } catch (error) { feedback(error.message, 'error'); }
  }
  function bind() {
    $('btnTtsConnect').addEventListener('click', () => connect(true));
    $('btnTtsReload').addEventListener('click', () => connect());
    $('ttsProvider').addEventListener('change', loadCatalog);
    $('ttsModel').addEventListener('change', () => { configureModel(); loadVoices(); });
    ['ttsLibrary', 'ttsLanguage', 'ttsGender'].forEach(id => $(id).addEventListener('change', () => loadVoices()));
    $('ttsVoiceSearch').addEventListener('input', () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => loadVoices(), 400); });
    $('ttsStudio').addEventListener('keydown', event => {
      if (event.key !== 'Enter' || event.target.tagName !== 'INPUT') return;
      event.preventDefault();
      if (event.target.id === 'ttsApiKey') connect(true);
      if (event.target.id === 'ttsVoiceSearch') { clearTimeout(searchTimer); loadVoices(); }
    });
    $('ttsVoiceList').addEventListener('change', event => {
      if (event.target.name !== 'ttsVoice') return;
      tts.selected = tts.voices[Number(event.target.value)] || null;
      $('ttsVoiceList').querySelectorAll('.tts-voice').forEach(row => { row.dataset.selected = String(row.querySelector('input').checked); });
      sync();
    });
    $('ttsVoiceList').addEventListener('click', async event => {
      const button = event.target.closest('[data-tts-preview]');
      if (!button) return;
      const voice = tts.voices[Number(button.dataset.ttsPreview)];
      if (!voice?.preview_url?.startsWith('/api/content/tts/preview/')) return;
      $('ttsSamplePlayer').src = voice.preview_url;
      $('ttsSamplePlayer').hidden = false;
      $('ttsSampleLabel').textContent = 'Mẫu có sẵn · ' + voice.name + ' · không tạo lượt TTS mới';
      $('ttsSampleLabel').hidden = false;
      try { await $('ttsSamplePlayer').play(); } catch { feedback('Bấm nút phát trên trình nghe mẫu để tiếp tục.'); }
    });
    $('ttsSamplePlayer').addEventListener('error', () => feedback('Chưa nghe được mẫu giọng này. Thử tải lại danh sách giọng.', 'error'));
    $('btnTtsPrevious').addEventListener('click', () => loadVoices(tts.page - 1));
    $('btnTtsNext').addEventListener('click', () => loadVoices(tts.page + 1));
    $('ttsSpeed').addEventListener('input', () => { $('ttsSpeedValue').textContent = Number($('ttsSpeed').value).toLocaleString('vi-VN', {minimumFractionDigits: 2}) + '×'; });
    $('btnTtsQuote').addEventListener('click', prepareQuote);
    $('btnTtsCancel').addEventListener('click', () => $('ttsConfirmDialog').close());
    $('btnTtsConfirm').addEventListener('click', createAudio);
    $('btnTtsCheckTask').addEventListener('click', () => tts.task?.status === 'quoted' ? openConfirmation(tts.task) : checkTask());
    $('btnTtsAttach').addEventListener('click', attachAudio);
    $('ttsRecentDetails').addEventListener('toggle', () => { if ($('ttsRecentDetails').open) loadRecent(); });
    $('btnTtsRestore').addEventListener('click', () => {
      const identity = $('ttsRecentTasks').value;
      if (studio.busy || !/^[a-f0-9]{32}$/.test(identity)) return;
      studio.ttsTaskId = identity;
      saveDraft();
      restoreTask();
    });
    document.addEventListener('studio:scriptchange', sync);
    document.addEventListener('studio:busychange', sync);
    document.addEventListener('studio:composechange', restoreTask);
    document.addEventListener('visibilitychange', () => { if (document.hidden) stopPolling(); else if (activeStates.has(tts.task?.status)) checkTask(); });
    window.addEventListener('pagehide', stopPolling);
  }
  document.addEventListener('DOMContentLoaded', async () => {
    if (!$('ttsStudio')) return;
    bind();
    restoreTask();
    try {
      const status = await request('/api/content/tts/status');
      tts.configured = status.configured === true;
      tts.canManageKey = status.can_manage_key === true;
      $('ttsConnectionDetails').hidden = !tts.canManageKey;
      $('ttsKeySettings').hidden = !tts.canManageKey;
      $('ttsLanConnectionHint').hidden = tts.canManageKey;
      $('ttsConnectionBadge').textContent = tts.configured ? 'Đã có khóa Vibi' : 'Chưa kết nối';
      $('ttsConnectionDetails').open = tts.canManageKey && !tts.configured;
      if (tts.configured) await loadCatalog();
    } catch (error) { $('ttsConnectionBadge').textContent = 'Chờ kết nối'; feedback(error.message, 'error'); }
    sync();
  });
})();
