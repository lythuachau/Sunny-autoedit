'use strict';

const $ = id => document.getElementById(id);
const audioTypes = new Set(['wav', 'mp3', 'm4a', 'aac', 'flac', 'ogg', 'mp4', 'mov', 'mkv', 'webm']);
const studio = {
  root: '', day: '', state: null, tab: 'compose', busy: false, loading: false, loadVersion: 0,
  editingId: '', expectedUpdatedAt: '', savedAudio: '', audio: null, baseline: '', requestId: '',
  audit: null, auditScript: '', auditSource: '', undoScript: null, batch: [], ttsTaskId: ''
};
let draftTimer;
let toastTimer;

function newRequestId() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), value => value.toString(16).padStart(2, '0')).join('');
}
function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
}
function localToday() {
  const day = new Date();
  return [day.getFullYear(), String(day.getMonth() + 1).padStart(2, '0'), String(day.getDate()).padStart(2, '0')].join('-');
}
function normalizeName(value) {
  return value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replaceAll('đ', 'd').replace(/[^a-z0-9]+/g, ' ').trim();
}
function fileStem(name) { return name.replace(/\.[^.]+$/, ''); }
function snapshot() {
  return JSON.stringify({title: $('singleTitleInput').value, script: $('singleScriptTextarea').value, author: $('submittedByInput').value});
}
function isDirty() { return snapshot() !== studio.baseline || !!studio.audio; }
function contextPayload() {
  return {project_root: studio.root, production_date: studio.day, submitted_by: $('submittedByInput').value.trim() || 'Content Team', auto_scan: false};
}
function draftKey() { return 'sunny-content-draft-v2:' + JSON.stringify([studio.root, studio.day]); }
function readStorage(key, fallback = null) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
}
function writeStorage(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); return true; } catch { return false; }
}
function message(id, text, kind = '') {
  const element = $(id);
  element.textContent = text;
  element.className = 'notice' + (kind ? ' ' + kind : '');
  element.setAttribute('role', kind === 'error' ? 'alert' : 'status');
  element.hidden = !text;
  if (text) document.dispatchEvent(new CustomEvent('studio:feedback', {detail: {id}}));
}
function showToast(text) {
  $('toastBox').textContent = text;
  $('toastBox').hidden = false;
  document.dispatchEvent(new CustomEvent('studio:feedback', {detail: {id: 'toastBox'}}));
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $('toastBox').hidden = true; }, 5000);
}
async function request(path, body, timeout = 60000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const response = await fetch(path, {
      method: body ? 'POST' : 'GET', headers: body ? {'Content-Type': 'application/json'} : {},
      body: body ? JSON.stringify(body) : undefined, signal: controller.signal
    });
    const data = await response.json();
    if (!response.ok || data.ok === false) {
      const error = new Error(data.error || 'Yêu cầu chưa hoàn tất. Hãy thử lại.');
      error.code = data.code;
      throw error;
    }
    return data;
  } catch (error) {
    if (error.name === 'AbortError') throw new Error('Kết nối quá lâu. Nội dung vẫn được giữ lại; tải lại hồ sơ để kiểm tra trước khi gửi tiếp.');
    if (error.name === 'TypeError') throw new Error('Mất kết nối máy chủ. Kiểm tra dịch vụ localhost rồi thử lại.');
    throw error;
  } finally { clearTimeout(timer); }
}
async function uploadRawFile(file) {
  if (!file.size || file.size > 2 * 1024 ** 3) throw new Error('Audio cần có dữ liệu và không quá 2 GB.');
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 600000);
  try {
    const response = await fetch('/api/upload-file', {method: 'POST', headers: {'X-File-Name': encodeURIComponent(file.name)}, body: file, signal: controller.signal});
    const data = await response.json();
    if (!response.ok || !data.ok) throw new Error(data.error || 'Tải audio chưa hoàn tất.');
    return data.staged_path;
  } catch (error) {
    if (error.name === 'AbortError') throw new Error('Tải audio quá lâu. Tệp đã chọn vẫn được giữ lại để thử lại.');
    if (error.name === 'TypeError') throw new Error('Mất kết nối khi tải audio. Kiểm tra dịch vụ rồi thử lại.');
    throw error;
  } finally { clearTimeout(timer); }
}
function setBusy(value) {
  studio.busy = value;
  document.querySelectorAll('[data-tab],[data-open-tab],#btnSettings,#btnPreferences,#prodDateInput,#projectRootInput,#submittedByInput,#btnConnect,#btnRefresh,#btnRetry,#btnNewContent,#btnSaveDraft,#btnPickAudio,#btnClearSingleAudio,#btnImportTxt,#btnRunCodexScan,#btnBatchTxt,#btnBatchAudio,#btnClearBatch,#btnClearCompleted,#singleTitleInput,#singleScriptTextarea').forEach(el => { el.disabled = value; });
  $('composeForm').setAttribute('aria-busy', String(value));
  $('panel-batch').setAttribute('aria-busy', String(value));
  $('btnSubmitSingle').disabled = value;
  $('btnCheckDraftQuick').disabled = value;
  document.querySelectorAll('#batchQueueContainer input,#batchQueueContainer textarea,#batchQueueContainer select,#batchQueueContainer button,#nasDayContentsList button').forEach(el => { el.disabled = value || el.dataset.sent === 'true' || el.dataset.invalid === 'true'; });
  updateBatchSummary();
  document.dispatchEvent(new CustomEvent('studio:busychange'));
}
function switchTab(tab, focus = false) {
  studio.tab = tab;
  document.querySelectorAll('[data-tab]').forEach(el => {
    const active = el.dataset.tab === tab;
    el.setAttribute('aria-selected', String(active));
    el.tabIndex = active ? 0 : -1;
  });
  ['compose', 'records', 'batch'].forEach(name => { $('panel-' + name).hidden = name !== tab; });
  if (focus) $('tab-' + tab).focus();
  document.dispatchEvent(new CustomEvent('studio:tabchange', {detail: {tab}}));
}
function setTheme(name) {
  if (![...$('themeSelect').options].some(option => option.value === name)) name = 'navy-grainient';
  document.body.dataset.theme = name;
  $('themeSelect').value = name;
  writeStorage('capcut_content_theme_3d', name);
}
function saveDraft(notify = false) {
  clearTimeout(draftTimer);
  const value = {
    title: $('singleTitleInput').value, script: $('singleScriptTextarea').value, author: $('submittedByInput').value,
    editingId: studio.editingId, expectedUpdatedAt: studio.expectedUpdatedAt, savedAudio: studio.savedAudio,
    requestId: studio.requestId, baseline: studio.baseline, audioPending: !!studio.audio, ttsTaskId: studio.ttsTaskId, savedAt: new Date().toISOString()
  };
  const saved = writeStorage(draftKey(), value);
  $('draftSaveStatus').textContent = saved ? 'Đã lưu nháp trên trình duyệt · ' + new Date().toLocaleTimeString('vi-VN', {hour: '2-digit', minute: '2-digit'}) : 'Trình duyệt chưa lưu được bản nháp. Giữ trang mở và sao chép nội dung trước khi rời đi.';
  if (notify) message('formMessage', saved ? 'Đã lưu nháp trên trình duyệt này, chưa gửi lên NAS. Audio cần chọn lại nếu tải lại trang.' : 'Bộ nhớ trình duyệt chưa ghi được bản nháp. Hãy sao chép nội dung hoặc lưu lên NAS.', saved ? 'success' : 'error');
}
function onFormChange() {
  $('scriptCharCount').textContent = $('singleScriptTextarea').value.length.toLocaleString('vi-VN') + ' ký tự';
  $('singleModeBadge').textContent = isDirty() ? 'Chưa lưu NAS' : (studio.editingId ? 'Đã lưu NAS' : 'Bản nháp');
  $('draftSaveStatus').textContent = 'Đang lưu nháp…';
  clearTimeout(draftTimer);
  draftTimer = setTimeout(() => saveDraft(), 400);
  renderAudit();
  document.dispatchEvent(new CustomEvent('studio:scriptchange'));
}
function updateCompose() {
  $('editingNasScriptBanner').hidden = !studio.editingId;
  $('editingNasScriptName').textContent = studio.editingId ? 'Hồ sơ ' + studio.editingId : '';
  $('step1ATitleLabel').textContent = studio.editingId ? 'Chỉnh sửa kịch bản' : 'Kịch bản mới';
  $('singleModeBadge').textContent = isDirty() ? 'Chưa lưu NAS' : (studio.editingId ? 'Đã lưu NAS' : 'Bản nháp');
  $('btnSubmitSingle').textContent = studio.editingId ? (studio.audio ? 'Lưu thay đổi & gắn audio' : 'Lưu thay đổi lên NAS') : (studio.audio ? 'Lưu kịch bản & audio' : 'Lưu kịch bản lên NAS');
  $('singleAudioLabel').textContent = studio.audio ? studio.audio.name + ' · ' + (studio.audio.size / 1024 / 1024).toFixed(2) + ' MB' : (studio.savedAudio || 'Chưa gắn audio');
  $('audioHint').textContent = studio.audio ? (studio.savedAudio ? 'Audio mới sẽ thay audio hiện có khi bấm Lưu.' : 'File mới chọn, chưa tải lên NAS.') : (studio.savedAudio ? 'Đã có audio trên NAS. Có thể chọn tệp để thay thế.' : 'WAV, MP3, M4A, AAC, FLAC, OGG');
  $('btnPickAudio').textContent = studio.audio || studio.savedAudio ? 'Đổi audio' : 'Chọn audio';
  $('btnClearSingleAudio').hidden = !studio.audio;
  $('scriptCharCount').textContent = $('singleScriptTextarea').value.length.toLocaleString('vi-VN') + ' ký tự';
}
function clearCompose(restore = true) {
  clearTimeout(draftTimer);
  Object.assign(studio, {editingId: '', expectedUpdatedAt: '', savedAudio: '', audio: null, ttsTaskId: '', audit: null, auditScript: '', undoScript: null, requestId: newRequestId()});
  $('singleTitleInput').value = '';
  $('singleScriptTextarea').value = '';
  $('singleAudioInput').value = '';
  studio.baseline = snapshot();
  message('formMessage', '');
  const draft = restore ? readStorage(draftKey()) : null;
  if (draft) {
    $('singleTitleInput').value = draft.title || '';
    $('singleScriptTextarea').value = draft.script || '';
    $('submittedByInput').value = draft.author || $('submittedByInput').value;
    Object.assign(studio, {editingId: draft.editingId || '', expectedUpdatedAt: draft.expectedUpdatedAt || '', savedAudio: draft.savedAudio || '', ttsTaskId: /^[a-f0-9]{32}$/.test(draft.ttsTaskId || '') ? draft.ttsTaskId : '', requestId: draft.requestId || newRequestId(), baseline: draft.baseline || studio.baseline});
    $('draftSaveStatus').textContent = 'Đã khôi phục bản nháp trên trình duyệt.';
    if (draft.audioPending) message('formMessage', 'Đã khôi phục chữ. Hãy chọn lại audio vì trình duyệt không lưu tệp audio trong bản nháp.');
  } else { $('draftSaveStatus').textContent = 'Bản nháp chỉ lưu trên trình duyệt này.'; }
  updateCompose();
  renderAudit();
  document.dispatchEvent(new CustomEvent('studio:composechange'));
}
function confirmReplace() { return !isDirty() || confirm('Bài đang mở có thay đổi chưa lưu NAS. Thay thế nội dung đang soạn để tiếp tục?'); }
async function loadLiveState(notify = false) {
  const version = ++studio.loadVersion;
  studio.loading = true;
  $('btnRefresh').disabled = true;
  $('nasConnectionBadge').className = 'chip';
  $('nasConnectionBadge').innerHTML = '<span class="dot"></span> Đang kết nối';
  const params = new URLSearchParams({date: studio.day, auto_date: '0'});
  if (studio.root) params.set('project_root', studio.root);
  try {
    const state = await request('/api/state?' + params);
    if (version !== studio.loadVersion) return false;
    const rootChanged = studio.root !== state.project_root;
    studio.root = state.project_root;
    studio.state = state;
    $('projectRootInput').value = studio.root;
    $('nasConnectionBadge').className = 'chip good';
    $('nasConnectionBadge').innerHTML = '<span class="dot"></span> NAS đã kết nối';
    $('nasConnectionBadge').title = studio.root;
    $('rootSummary').textContent = '· ' + studio.root.split(/[\\/]/).filter(Boolean).slice(-1)[0];
    $('connectionError').hidden = true;
    writeStorage('sunny-content-connection', {root: studio.root, author: $('submittedByInput').value});
    if (rootChanged) {
      if (isDirty()) saveDraft();
      else clearCompose();
    }
    renderState();
    if (notify) showToast('Đã tải lại hồ sơ. Nội dung đang soạn được giữ nguyên.');
    return true;
  } catch (error) {
    if (version !== studio.loadVersion) return false;
    $('nasConnectionBadge').className = 'chip bad';
    $('nasConnectionBadge').innerHTML = '<span class="dot"></span> Chưa kết nối';
    $('connectionErrorText').textContent = error.message + ' Nội dung đang soạn được giữ lại. Hồ sơ đang hiển thị (nếu có) là dữ liệu lần tải trước.';
    $('connectionError').hidden = false;
    if (!studio.state) $('nasDayContentsList').innerHTML = '<div class="panel empty">Kết nối NAS để xem hồ sơ trong ngày.</div>';
    return false;
  } finally { if (version === studio.loadVersion) { studio.loading = false; $('btnRefresh').disabled = studio.busy; } }
}
function renderState() {
  $('nasDayContentsCount').textContent = (studio.state?.contents || []).length;
  $('pendingAudioCount').textContent = pendingRecords().length;
  renderRecords();
  renderDailySummary();
  window.SunnyProductScope?.render(studio.state);
}
function scanFor(record) {
  return (studio.state?.daily_scan?.items || []).find(item => item.content_id === record.content_id && item.script_text === record.script);
}
function recordStatus(record) {
  if (record.status === 'error') return {key: 'error', label: 'Hồ sơ lỗi', kind: 'bad'};
  const scan = scanFor(record);
  if (scan && (scan.tiktok_violations || []).length) return {key: 'flagged', label: 'Cần xem lại', kind: 'warn'};
  if (!record.has_audio) return {key: 'pending_audio', label: 'Chờ audio', kind: 'warn'};
  if (studio.state?.product_scope?.intents?.[record.content_id]?.state !== 'confirmed') return {key: 'unreviewed', label: 'Chờ xác nhận sản phẩm', kind: 'warn'};
  if (!scan) return {key: 'unreviewed', label: 'Chờ rà soát', kind: ''};
  return {key: 'ready', label: 'Sẵn sàng Editor', kind: 'good'};
}

function renderRecords() {
  const all = studio.state?.contents || [];
  const search = normalizeName($('recordsSearch').value);
  const filter = $('recordsFilter').value;
  const records = all.filter(record => (!search || normalizeName([record.title, record.content_id, record.submitted_by, record.script_preview].join(' ')).includes(search)) && (filter === 'all' || (filter === 'pending_audio' ? !record.has_audio : recordStatus(record).key === filter)));
  $('recordsSummary').textContent = records.length + ' / ' + all.length + ' hồ sơ · ' + studio.day;
  $('nasDayContentsList').innerHTML = records.length ? records.map(record => {
    const status = recordStatus(record);
    const id = escapeHtml(record.content_id);
    const invalid = record.status === 'error' ? 'disabled data-invalid="true"' : '';
    return `<article class="panel record"><span class="gem-thumb" aria-hidden="true"><svg class="icon"><use href="#i-gem"/></svg></span><div class="record-info"><div class="row between"><h3 class="record-title">${escapeHtml(record.title || record.audio_name || 'Kịch bản')}</h3><span class="chip ${status.kind}">${status.label}</span></div><div class="record-meta break">${id} · ${escapeHtml(record.submitted_by || 'Chưa ghi người gửi')}</div><p class="record-preview">${escapeHtml(record.script_preview || 'Chưa đọc được kịch bản.')}</p><div class="row small"><span class="chip ${record.has_audio ? 'good' : ''}">${record.has_audio ? '♫ Đã có audio' : 'Chưa có audio'}</span><span class="muted">${record.duration_us ? (record.duration_us / 1000000).toFixed(1) + ' giây · ' : ''}Đã lưu NAS</span></div></div><div class="record-actions"><button type="button" class="btn" data-product-intent="${id}" ${invalid}>Sản phẩm của bài</button><button type="button" class="btn" data-open="${id}" ${invalid}>Mở / sửa</button><button type="button" class="btn ${record.has_audio ? '' : 'primary'}" data-audio="${id}" ${invalid}>${record.has_audio ? 'Đổi audio' : 'Gắn audio'}</button></div></article>`;
  }).join('') : `<div class="panel empty"><h3>${all.length ? 'Chưa có hồ sơ khớp bộ lọc' : 'Ngày này chưa có hồ sơ'}</h3><p class="small" style="margin-top:6px">${all.length ? 'Thử đổi từ khóa hoặc trạng thái.' : 'Tạo bài ở tab Soạn bài hoặc thêm TXT ở tab Nhập lô.'}</p></div>`;
}
function renderDailySummary() {
  const scan = studio.state?.daily_scan;
  $('dailySummaryBox').hidden = !scan;
  if (!scan) return;
  const source = scan.scanned_by === 'local-rules' ? 'Bộ quy tắc cục bộ' : scan.scanned_by === 'codex-login' ? 'Codex Login' : 'Nguồn ' + (scan.scanned_by || 'chưa xác định');
  const lines = [...(scan.tiktok_summary || []), ...(scan.daily_shooting_summary || [])];
  $('dailySummaryContent').innerHTML = `<p class="small muted" style="margin-top:10px">${escapeHtml(source)} · ${escapeHtml(scan.scanned_at || '')} · ${scan.total_scripts || 0} bài. Kết quả chỉ để tham khảo.</p><ul>${lines.map(line => `<li>${escapeHtml(line)}</li>`).join('')}</ul>`;
}
function openRecord(id, pickAudio = false) {
  if (studio.busy || !confirmReplace()) return;
  const record = (studio.state?.contents || []).find(content => content.content_id === id);
  if (!record) return;
  Object.assign(studio, {editingId: id, expectedUpdatedAt: record.updated_at || record.created_at, savedAudio: record.has_audio ? (record.audio_name || record.audio_file_name) : '', audio: null, ttsTaskId: '', undoScript: null, requestId: newRequestId()});
  $('singleTitleInput').value = record.title || '';
  $('singleScriptTextarea').value = record.script || '';
  $('submittedByInput').value = record.submitted_by || $('submittedByInput').value;
  studio.baseline = snapshot();
  studio.audit = scanFor(record) || null;
  studio.auditScript = studio.audit ? record.script : '';
  studio.auditSource = 'Rà soát trong ngày';
  message('formMessage', '');
  updateCompose();
  renderAudit(true);
  saveDraft();
  switchTab('compose');
  document.dispatchEvent(new CustomEvent('studio:composechange'));
  $('singleTitleInput').focus();
  if (pickAudio) $('singleAudioInput').click();
}
async function submitSingleContentToNas(event) {
  event.preventDefault();
  if (studio.busy) return;
  const script = $('singleScriptTextarea').value;
  if (!script.trim()) {
    message('formMessage', 'Hãy nhập kịch bản trước khi lưu.', 'error');
    $('singleScriptTextarea').focus();
    return;
  }
  if (!studio.day || !studio.root) { message('formMessage', 'Chọn ngày làm việc và kết nối Project T trước khi lưu.', 'error'); return; }
  saveDraft();
  setBusy(true);
  message('formMessage', studio.audio ? 'Đang tải audio và lưu hồ sơ…' : 'Đang lưu kịch bản…');
  $('btnSubmitSingle').textContent = 'Đang lưu…';
  try {
    const audio_path = studio.audio ? await uploadRawFile(studio.audio) : '';
    const path = studio.editingId ? (audio_path ? '/api/content/attach-audio' : '/api/content/update-script') : '/api/content/submit-single';
    const data = await request(path, {...contextPayload(), title: $('singleTitleInput').value.trim(), script, audio_path, content_id: studio.editingId, expected_updated_at: studio.expectedUpdatedAt, request_id: studio.requestId});
    const record = data.result;
    Object.assign(studio, {editingId: record.content_id, expectedUpdatedAt: record.updated_at || record.created_at, savedAudio: record.has_audio ? record.audio_name : '', audio: null, state: data.state});
    $('singleAudioInput').value = '';
    $('singleTitleInput').value = record.title || '';
    $('singleScriptTextarea').value = record.script || script;
    studio.baseline = snapshot();
    studio.audit = data.audit || scanFor(record) || null;
    studio.auditScript = studio.audit ? $('singleScriptTextarea').value : '';
    studio.auditSource = data.audit ? 'Bộ quy tắc cục bộ · lúc lưu' : 'Rà soát trong ngày';
    renderState();
    updateCompose();
    renderAudit(true);
    saveDraft();
    message('formMessage', record.has_audio ? 'Đã lưu đúng hồ sơ ' + record.content_id + ' cùng audio.' : 'Đã lưu kịch bản. Hồ sơ đang chờ audio; có thể tiếp tục sửa tại đây.', 'success');
  } catch (error) { message('formMessage', error.message + ' Nội dung và audio đã chọn vẫn được giữ lại.', 'error'); }
  finally { setBusy(false); updateCompose(); }
}
async function checkDraftScriptTikTok() {
  if (studio.busy) return;
  const script = $('singleScriptTextarea').value;
  if (!script.trim()) { message('formMessage', 'Nhập kịch bản cần rà soát.', 'error'); $('singleScriptTextarea').focus(); return; }
  setBusy(true);
  $('btnCheckDraftQuick').textContent = 'Đang kiểm tra…';
  try {
    const data = await request('/api/content/check-tiktok-draft', {script, title: $('singleTitleInput').value.trim() || 'Bài đang soạn'});
    studio.audit = data.audit;
    studio.auditScript = $('singleScriptTextarea').value;
    studio.auditSource = 'Bộ quy tắc cục bộ · ' + new Date().toLocaleTimeString('vi-VN', {hour: '2-digit', minute: '2-digit'});
    renderAudit(true);
    showToast('Đã rà soát riêng bài đang mở. Chưa ghi nội dung lên NAS.');
  } catch (error) { message('formMessage', error.message, 'error'); }
  finally { setBusy(false); $('btnCheckDraftQuick').textContent = 'Check sơ vi phạm'; }
}
function renderAudit(reveal = false) {
  if (!studio.audit) {
    $('draftQuickCheckBox').innerHTML = '<div class="risk-empty"><div class="glyph" aria-hidden="true"><svg class="icon"><use href="#i-gem"/></svg></div><h3>Chỉ quét sơ tham khảo vi phạm</h3><p class="small muted" style="margin-top:8px">Nhập kịch bản rồi chọn “Check sơ vi phạm” để xem từ ngữ cần cân nhắc.</p></div>';
    document.dispatchEvent(new CustomEvent('studio:auditrender'));
    return;
  }
  const audit = studio.audit;
  const stale = studio.auditScript !== $('singleScriptTextarea').value;
  const violations = audit.tiktok_violations || [];
  $('draftQuickCheckBox').innerHTML = `${stale ? '<div class="notice">Kịch bản đã thay đổi. Rà soát lại để cập nhật kết quả.</div>' : ''}<div class="row between" style="margin-top:12px"><span class="chip ${stale ? '' : violations.length ? 'warn' : 'good'}">${stale ? 'Kết quả cũ' : violations.length ? violations.length + ' điểm cần xem lại' : 'Chưa phát hiện rủi ro'}</span><span class="small muted">${audit.tiktok_safety_score ?? '—'}/100</span></div><p class="field-hint">${escapeHtml(studio.auditSource)}</p>${violations.map(violation => `<article class="violation"><div class="row between"><h3 class="small">${escapeHtml(violation.category_label)}</h3><span class="chip ${violation.severity === 'critical' ? 'bad' : 'warn'}">${violation.severity === 'critical' ? 'Ưu tiên cao' : 'Lưu ý'}</span></div><blockquote>“${escapeHtml(violation.matched_phrase)}”</blockquote><p class="muted">${escapeHtml(violation.policy_reason)}</p><p><strong>Gợi ý:</strong> ${escapeHtml(violation.safe_rewrite)}</p><p class="field-hint">Câu ${Number(violation.sentence_index) || 1} · ${escapeHtml(violation.time_range || 'Thời gian ước tính')}</p></article>`).join('')}${audit.tiktok_safe_script_suggestion && violations.length ? `<details class="suggestion"><summary>Xem bản chỉnh câu chữ gợi ý</summary><label for="safeSuggestion" class="sr-only">Kịch bản gợi ý</label><textarea id="safeSuggestion" readonly>${escapeHtml(audit.tiktok_safe_script_suggestion)}</textarea><div class="row"><button type="button" class="btn" id="btnApplySuggestion" ${stale ? 'disabled' : ''}>Đưa vào bản đang soạn</button><button type="button" class="btn quiet" id="btnCopySuggestion">Sao chép</button></div></details>` : ''}${studio.undoScript !== null ? '<button type="button" class="btn quiet" id="btnUndoSuggestion" style="margin-top:12px">Hoàn tác gợi ý vừa áp dụng</button>' : ''}`;
  document.dispatchEvent(new CustomEvent('studio:auditrender', {detail: {reveal: reveal && !stale && violations.length > 0}}));
}
async function runCodexDailyScan() {
  if (studio.busy) return;
  if (!(studio.state?.contents || []).length) { message('recordsMessage', 'Ngày này chưa có hồ sơ để rà soát.'); return; }
  setBusy(true);
  $('btnRunCodexScan').textContent = 'Đang rà soát…';
  message('recordsMessage', 'Đang rà soát hồ sơ đã lưu trong ngày. Bản đang soạn chưa lưu không nằm trong lượt này.');
  try {
    const data = await request('/api/content/run-daily-scan', contextPayload(), 240000);
    studio.state = data.state;
    renderState();
    const local = data.result.scanned_by === 'local-rules';
    message('recordsMessage', 'Đã rà soát ' + data.result.total_scripts + ' hồ sơ bằng ' + (local ? 'bộ quy tắc cục bộ.' : 'Codex Login. Kết quả từ khóa dùng bộ quy tắc cục bộ.') + ' Hãy mở từng hồ sơ để đọc kết quả.', 'success');
  } catch (error) { message('recordsMessage', error.message, 'error'); }
  finally { setBusy(false); $('btnRunCodexScan').textContent = 'Rà soát cả ngày'; }
}
function pendingRecords() { return (studio.state?.contents || []).filter(content => !content.has_audio && content.status !== 'error'); }
function batchIssue(item) {
  if (!item.script.trim()) return 'Chưa có kịch bản. Nhập TXT, dán nội dung hoặc chọn hồ sơ cần gắn.';
  if (item.script.length > 100000) return 'Kịch bản vượt 100.000 ký tự.';
  if (item.targetId && studio.batch.some(other => other !== item && other.targetId === item.targetId && !other.sent)) return 'Hai dòng đang trỏ vào cùng một hồ sơ. Kiểm tra lại đích lưu.';
  if (item.ambiguous && !item.targetChosen) return 'Trùng tên nhiều hồ sơ đang chờ. Chọn đích lưu cụ thể.';
  return '';
}
function updateBatchSummary() {
  const pending = studio.batch.filter(item => !item.sent);
  const saved = studio.batch.length - pending.length;
  const invalid = pending.filter(batchIssue).length;
  $('batchCountBadge').textContent = pending.length;
  $('btnSubmitBatch').disabled = studio.busy || !pending.length || invalid > 0;
  $('btnSubmitBatch').textContent = studio.busy && studio.tab === 'batch' ? 'Đang lưu lô…' : 'Lưu ' + pending.length + ' hồ sơ lên NAS';
  $('batchQueueSummary').textContent = studio.batch.length ? `${studio.batch.length} bài · ${saved} đã lưu · ${pending.length} chưa lưu${invalid ? ' · ' + invalid + ' cần kiểm tra' : ''}` : 'Chưa có bài trong hàng đợi.';
  $('btnClearCompleted').hidden = !saved;
}
function suggestBatchTarget(item) {
  if (!item.file || item.targetChosen || item.sent) return;
  const matches = pendingRecords().filter(content => normalizeName(content.title || fileStem(content.audio_name)) === item.stem);
  item.ambiguous = matches.length > 1;
  if (matches.length === 1) {
    item.targetId = matches[0].content_id;
    item.expectedUpdatedAt = matches[0].updated_at || matches[0].created_at;
    if (!item.txtName && !item.scriptEdited) item.script = matches[0].script || '';
  }
}
function batchBadge(item) {
  if (item.sent) return {label: 'Đã lưu NAS', kind: 'good'};
  if (item.error) return {label: 'Lưu chưa thành công', kind: 'bad'};
  if (batchIssue(item)) return {label: 'Cần kiểm tra', kind: 'warn'};
  return {label: item.targetId ? 'Gắn hồ sơ cũ' : 'Tạo hồ sơ mới', kind: 'accent'};
}
function refreshBatchRow(item) {
  const badge = batchBadge(item);
  const element = $('batch-badge-' + item.id);
  element.className = 'chip ' + badge.kind;
  element.textContent = badge.label;
  $('batch-status-' + item.id).textContent = item.error || batchIssue(item) || 'Sẵn sàng lưu.';
}
function batchAudioControl(item) {
  return item.file && !item.sent ? `<button type="button" class="btn quiet small" data-clear-audio="${item.id}">Bỏ audio đã chọn</button>` : '';
}
function renderBatchQueue() {
  $('batchQueueContainer').innerHTML = studio.batch.length ? studio.batch.map((item, index) => {
    const issue = item.sent ? '' : (item.error || batchIssue(item));
    const badge = batchBadge(item);
    const disabled = item.sent ? 'disabled data-sent="true"' : '';
    const options = pendingRecords();
    if (item.targetId && !options.some(content => content.content_id === item.targetId)) {
      const old = studio.state?.contents?.find(content => content.content_id === item.targetId);
      if (old) options.push(old);
    }
    return `<article class="panel batch-item"><div class="row between"><h3>${index + 1}. ${escapeHtml(item.title)}</h3><div class="row"><span id="batch-badge-${item.id}" class="chip ${badge.kind}">${badge.label}</span><button class="btn quiet danger" type="button" data-remove="${item.id}" aria-label="Bỏ ${escapeHtml(item.title)}" ${studio.busy ? 'disabled' : ''}>×</button></div></div><p class="field-hint break">TXT: ${escapeHtml(item.txtName || (item.targetId ? 'Từ hồ sơ NAS' : 'Nhập trực tiếp'))} · Audio: ${escapeHtml(item.file?.name || 'Bổ sung sau')}</p>${batchAudioControl(item)}<div class="batch-fields"><div><label for="batch-title-${item.id}">Tên bài</label><input id="batch-title-${item.id}" data-item="${item.id}" data-field="title" value="${escapeHtml(item.title)}" maxlength="200" ${disabled}></div><div><label for="batch-target-${item.id}">Đích lưu ${item.ambiguous ? '· chọn thủ công' : ''}</label><select id="batch-target-${item.id}" data-item="${item.id}" data-field="targetId" ${disabled}>${item.ambiguous && !item.targetChosen ? '<option value="__choose__" selected disabled>Chọn đích lưu…</option>' : ''}<option value="">Tạo hồ sơ mới</option>${options.map(content => `<option value="${escapeHtml(content.content_id)}" ${content.content_id === item.targetId ? 'selected' : ''}>${escapeHtml(content.title || content.audio_name)} · ${escapeHtml(content.content_id.slice(-6))}</option>`).join('')}</select></div><div class="full"><label for="batch-script-${item.id}">Kịch bản ${item.targetId ? '· sẽ cập nhật hồ sơ đã chọn' : ''}</label><textarea id="batch-script-${item.id}" data-item="${item.id}" data-field="script" ${disabled}>${escapeHtml(item.script)}</textarea></div></div><p id="batch-status-${item.id}" class="batch-status ${issue ? 'muted' : ''}" role="status">${escapeHtml(item.sent ? 'Đã lưu · ' + item.resultId : item.error || issue || 'Sẵn sàng lưu. Kiểm tra lại nội dung và đích lưu trước khi gửi.')}</p></article>`;
  }).join('') : '<div class="panel empty">Chưa có tệp. Chọn TXT hoặc audio để bắt đầu.</div>';
  updateBatchSummary();
}
async function addBatchFiles(input, type) {
  if (studio.busy) return;
  const files = [...input.files];
  $('batchProgress').hidden = true;
  input.value = '';
  const warnings = [];
  setBusy(true);
  try {
    for (const file of files) {
      const ext = file.name.split('.').pop().toLowerCase();
      if (type === 'txt' ? ext !== 'txt' : !audioTypes.has(ext)) { warnings.push(file.name + ': sai định dạng.'); continue; }
      if (file.size > (type === 'txt' ? 1024 * 1024 : 2 * 1024 ** 3) || !file.size) { warnings.push(file.name + ': tệp rỗng hoặc quá lớn.'); continue; }
      const stem = normalizeName(fileStem(file.name));
      let item = studio.batch.find(entry => entry.stem === stem);
      if (item && (item.sent || (type === 'txt' ? item.txtName : item.file))) { warnings.push(file.name + ': trùng tên trong hàng đợi; dữ liệu cũ được giữ lại.'); continue; }
      if (!item) {
        if (studio.batch.length >= 100) { warnings.push('Đã đạt giới hạn 100 bài.'); break; }
        item = {id: newRequestId(), requestId: newRequestId(), stem, title: fileStem(file.name).slice(0, 200), script: '', file: null, txtName: '', targetId: '', targetChosen: false, ambiguous: false, expectedUpdatedAt: '', sent: false, error: ''};
        studio.batch.push(item);
      }
      if (type === 'txt') { item.script = (await file.text()).replace(/^\uFEFF/, ''); item.txtName = file.name; }
      else { item.file = file; item.stagedPath = ''; }
      suggestBatchTarget(item);
    }
    message('batchMessage', warnings.length ? warnings.join(' ') : 'Đã nhập tệp. Hãy kiểm tra từng bài và đích lưu.', warnings.length ? 'error' : '');
  } catch (error) { message('batchMessage', 'Đọc tệp chưa hoàn tất: ' + error.message, 'error'); }
  finally { setBusy(false); renderBatchQueue(); }
}
async function submitBatchContentToNas() {
  if (studio.busy) return;
  const pending = studio.batch.filter(item => !item.sent);
  if (!pending.length || pending.some(batchIssue)) return;
  if (!studio.root || !studio.day) { message('batchMessage', 'Kết nối Project T và chọn ngày trước khi lưu.', 'error'); return; }
  setBusy(true);
  $('batchProgress').hidden = false;
  $('batchProgress').max = pending.length;
  $('batchProgress').value = 0;
  let success = 0;
  for (const [index, item] of pending.entries()) {
    message('batchMessage', `Đang lưu ${index + 1}/${pending.length}: ${item.title}`);
    $('batch-status-' + item.id).textContent = 'Đang lưu…';
    try {
      if (item.file && !item.stagedPath) item.stagedPath = await uploadRawFile(item.file);
      const path = item.targetId ? (item.file ? '/api/content/attach-audio' : '/api/content/update-script') : '/api/content/submit-single';
      const data = await request(path, {...contextPayload(), request_id: item.requestId, content_id: item.targetId, expected_updated_at: item.expectedUpdatedAt, title: item.title, script: item.script, audio_path: item.stagedPath || ''});
      item.sent = true;
      item.resultId = data.result.content_id;
      item.error = '';
      studio.state = data.state;
      success++;
    } catch (error) { item.error = error.message; }
    $('batchProgress').value++;
    renderBatchQueue();
    setBusy(true);
  }
  renderState();
  setBusy(false);
  renderBatchQueue();
  const failed = pending.length - success;
  message('batchMessage', `Đã lưu ${success}/${pending.length} hồ sơ.${failed ? ' ' + failed + ' bài còn lỗi; các bài đã lưu sẽ được bỏ qua khi thử lại.' : ' Kịch bản không có audio đang chờ bổ sung.'}`, failed ? 'error' : 'success');
}
async function changeContext(root, day) {
  if (studio.busy) return;
  if (!day) { $('prodDateInput').value = studio.day; showToast('Hãy chọn ngày hợp lệ.'); return; }
  if (studio.batch.some(item => !item.sent) && !confirm('Đổi ngày hoặc thư mục sẽ xóa hàng đợi chưa gửi. Bản đang soạn được giữ theo ngày. Tiếp tục?')) {
    $('projectRootInput').value = studio.root;
    $('prodDateInput').value = studio.day;
    return;
  }
  saveDraft();
  studio.root = root;
  studio.day = day;
  studio.state = null;
  studio.batch = [];
  clearCompose();
  renderBatchQueue();
  renderState();
  await loadLiveState();
}
function bindEvents() {
  ['btnSettings', 'btnPreferences'].forEach(id => $(id).addEventListener('click', () => {
    if (!studio.busy) $('settingsDialog').showModal();
  }));
  $('btnCloseSettings').addEventListener('click', () => $('settingsDialog').close());
  document.querySelectorAll('[data-open-tab]').forEach(element => element.addEventListener('click', () => {
    if (studio.busy) return;
    if (element.dataset.recordFilter) {
      $('recordsFilter').value = element.dataset.recordFilter;
      $('recordsSearch').value = '';
      renderRecords();
    }
    switchTab(element.dataset.openTab, true);
  }));
  document.querySelectorAll('[data-tab]').forEach(element => element.addEventListener('click', () => switchTab(element.dataset.tab)));
  document.querySelector('[role=tablist]').addEventListener('keydown', event => {
    const tabs = [...document.querySelectorAll('[data-tab]')];
    let index = tabs.indexOf(document.activeElement);
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    index = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : (index + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length;
    switchTab(tabs[index].dataset.tab, true);
  });
  $('composeForm').addEventListener('submit', submitSingleContentToNas);
  $('singleTitleInput').addEventListener('input', onFormChange);
  $('singleScriptTextarea').addEventListener('input', onFormChange);
  $('submittedByInput').addEventListener('input', onFormChange);
  $('btnSaveDraft').addEventListener('click', () => saveDraft(true));
  $('btnCheckDraftQuick').addEventListener('click', checkDraftScriptTikTok);
  $('btnRunCodexScan').addEventListener('click', runCodexDailyScan);
  $('btnNewContent').addEventListener('click', () => { if (!confirmReplace()) return; clearCompose(false); saveDraft(); switchTab('compose'); $('singleTitleInput').focus(); });
  $('btnImportTxt').addEventListener('click', () => $('singleTxtInput').click());
  $('btnPickAudio').addEventListener('click', () => $('singleAudioInput').click());
  $('singleTxtInput').addEventListener('change', async event => {
    const file = event.target.files[0];
    event.target.value = '';
    if (!file) return;
    if (file.size > 1024 * 1024) { message('formMessage', 'TXT cần nhỏ hơn 1 MB.', 'error'); return; }
    if ($('singleScriptTextarea').value && !confirm('Thay kịch bản đang soạn bằng nội dung TXT đã chọn?')) return;
    try {
      const text = (await file.text()).replace(/^\uFEFF/, '');
      if (text.length > 100000) throw new Error('Kịch bản vượt 100.000 ký tự.');
      $('singleScriptTextarea').value = text;
      if (!$('singleTitleInput').value) $('singleTitleInput').value = fileStem(file.name).slice(0, 200);
      onFormChange();
      showToast('Đã nhập TXT, chưa gửi lên NAS.');
    } catch (error) { message('formMessage', error.message, 'error'); }
  });
  $('singleAudioInput').addEventListener('change', event => {
    const file = event.target.files[0];
    event.target.value = '';
    if (!file) return;
    if (!audioTypes.has(file.name.split('.').pop().toLowerCase()) || !file.size || file.size > 2 * 1024 ** 3) {
      message('formMessage', 'Chọn audio đúng định dạng, có dữ liệu và không quá 2 GB.', 'error');
      return;
    }
    studio.audio = file;
    updateCompose();
    saveDraft();
  });
  $('btnClearSingleAudio').addEventListener('click', () => { studio.audio = null; updateCompose(); saveDraft(); });
  $('btnRefresh').addEventListener('click', () => loadLiveState(true));
  $('btnRetry').addEventListener('click', () => loadLiveState(true));
  $('btnConnect').addEventListener('click', () => {
    $('settingsDialog').close();
    changeContext($('projectRootInput').value.trim(), studio.day);
  });
  $('prodDateInput').addEventListener('change', () => changeContext(studio.root, $('prodDateInput').value));
  $('themeSelect').addEventListener('change', event => setTheme(event.target.value));
  $('recordsSearch').addEventListener('input', renderRecords);
  $('recordsFilter').addEventListener('change', renderRecords);
  $('nasDayContentsList').addEventListener('click', event => {
    const button = event.target.closest('[data-open],[data-audio]');
    if (button) openRecord(button.dataset.open || button.dataset.audio, !!button.dataset.audio);
  });
  $('draftQuickCheckBox').addEventListener('click', async event => {
    const id = event.target.closest('button')?.id;
    if (id === 'btnApplySuggestion') {
      studio.undoScript = $('singleScriptTextarea').value;
      $('singleScriptTextarea').value = studio.audit.tiktok_safe_script_suggestion;
      onFormChange();
      showToast('Đã đưa gợi ý vào bản đang soạn. Cần đọc lại và bấm Lưu để cập nhật NAS.');
    }
    if (id === 'btnUndoSuggestion') {
      const previous = studio.undoScript;
      studio.undoScript = null;
      $('singleScriptTextarea').value = previous;
      onFormChange();
    }
    if (id === 'btnCopySuggestion') {
      try { await navigator.clipboard.writeText(studio.audit.tiktok_safe_script_suggestion); showToast('Đã sao chép gợi ý.'); }
      catch { message('formMessage', 'Trình duyệt chưa cấp quyền sao chép. Chọn chữ trong ô gợi ý và nhấn Ctrl+C.', 'error'); }
    }
  });
  $('btnBatchTxt').addEventListener('click', () => $('batchTxtInput').click());
  $('btnBatchAudio').addEventListener('click', () => $('batchAudioInput').click());
  $('batchTxtInput').addEventListener('change', event => addBatchFiles(event.target, 'txt'));
  $('batchAudioInput').addEventListener('change', event => addBatchFiles(event.target, 'audio'));
  $('btnClearBatch').addEventListener('click', () => {
    if (studio.batch.length && !confirm('Xóa hàng đợi trên trang? Hồ sơ đã lưu NAS không bị xóa.')) return;
    studio.batch = [];
    renderBatchQueue();
    message('batchMessage', '');
    $('batchProgress').hidden = true;
  });
  $('btnClearCompleted').addEventListener('click', () => { studio.batch = studio.batch.filter(item => !item.sent); $('batchProgress').hidden = true; renderBatchQueue(); });
  $('btnSubmitBatch').addEventListener('click', submitBatchContentToNas);
  $('batchQueueContainer').addEventListener('click', event => {
    const button = event.target.closest('[data-remove],[data-clear-audio]');
    if (!button || studio.busy) return;
    if (button.dataset.clearAudio) {
      const item = studio.batch.find(entry => entry.id === button.dataset.clearAudio);
      item.file = null;
      item.stagedPath = '';
      item.error = '';
    } else { studio.batch = studio.batch.filter(item => item.id !== button.dataset.remove); }
    renderBatchQueue();
  });
  $('batchQueueContainer').addEventListener('input', event => {
    const element = event.target;
    if (!element.dataset.field || element.tagName === 'SELECT') return;
    const item = studio.batch.find(entry => entry.id === element.dataset.item);
    if (!item || item.sent) return;
    item[element.dataset.field] = element.value;
    if (element.dataset.field === 'script') item.scriptEdited = true;
    item.error = '';
    studio.batch.filter(entry => !entry.sent).forEach(refreshBatchRow);
    updateBatchSummary();
  });
  $('batchQueueContainer').addEventListener('change', event => {
    const element = event.target;
    if (element.dataset.field !== 'targetId') return;
    const item = studio.batch.find(entry => entry.id === element.dataset.item);
    if (!item || item.sent) return;
    item.targetId = element.value;
    item.targetChosen = true;
    const record = pendingRecords().find(content => content.content_id === element.value);
    item.expectedUpdatedAt = record?.updated_at || record?.created_at || '';
    if (record && !item.txtName && !item.scriptEdited) item.script = record.script;
    if (!record && !item.txtName && !item.scriptEdited) item.script = '';
    renderBatchQueue();
  });
  window.addEventListener('beforeunload', event => {
    saveDraft();
    if (studio.busy || isDirty() || studio.batch.some(item => !item.sent)) { event.preventDefault(); event.returnValue = ''; }
  });
  document.addEventListener('visibilitychange', () => { if (document.hidden) saveDraft(); });
}
document.addEventListener('DOMContentLoaded', () => {
  const connection = readStorage('sunny-content-connection', {});
  studio.root = connection.root || '';
  studio.day = localToday();
  $('prodDateInput').value = studio.day;
  $('projectRootInput').value = studio.root;
  $('submittedByInput').value = connection.author || 'Content Team';
  let theme = readStorage('capcut_content_theme_3d');
  try { if (!theme) theme = localStorage.getItem('capcut_content_theme_3d'); } catch {}
  setTheme(theme);
  bindEvents();
  clearCompose();
  renderBatchQueue();
  loadLiveState();
});
