(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = value => escHtml(String(value ?? ''));
  const actions = {check: 'Kiểm tra máy trạm', repair: 'Bổ sung thành phần', open_capcut: 'Mở CapCut trên PC', open_drafts: 'Mở thư mục draft', receive_draft: 'Nhận draft về PC', send_draft: 'Gửi bản sửa từ PC', update: 'Cập nhật máy trạm'};
  const states = {queued: 'Chờ PC nhận việc', running: 'Đang xử lý', success: 'Hoàn tất', failed: 'Cần kiểm tra', interrupted: 'Đã gián đoạn', cancelled: 'Đã hủy'};
  let state = null;
  let pairingCode = '';
  let timer;
  let renderKey = '';
  let loaded = false;

  async function api(action, data) {
    const response = await fetch('/api/editor/workstation/' + action, data === undefined ? {cache: 'no-store'} : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)});
    const result = await response.json();
    if (!response.ok || !result.ok) throw new Error(result.error || 'Thao tác máy trạm chưa hoàn tất.');
    return result;
  }

  function ready() { return !!state?.device?.online; }
  function id() { return [...crypto.getRandomValues(new Uint8Array(16))].map(x => x.toString(16).padStart(2, '0')).join(''); }
  function context() { return {project_root: $('editorProjectRoot').value.trim()}; }
  function open() { if ($('atelierEnvironmentToggle').getAttribute('aria-expanded') !== 'true') $('atelierEnvironmentToggle').click(); }
  function error(message) { $('wsMessage').textContent = message; open(); }

  async function refresh() {
    clearTimeout(timer);
    if (window.SunnyUiInspector?.getState?.().previewMode) {
      timer = setTimeout(refresh, document.hidden ? 15000 : 4000);
      return;
    }
    try {
      const previous = ready();
      const fetched = await api('status');
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        timer = setTimeout(refresh, document.hidden ? 15000 : 4000);
        return;
      }
      state = fetched;
      render();
      if (previous !== ready() && loaded && typeof refreshBuildLogsOnly === 'function') refreshBuildLogsOnly().catch(() => {});
      loaded = true;
    } catch (cause) {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        timer = setTimeout(refresh, document.hidden ? 15000 : 4000);
        return;
      }
      state = null;
      $('wsBadge').textContent = 'Chưa kết nối máy chủ';
      $('wsMessage').textContent = cause.message;
      $('wsPrimary').disabled = false;
    }
    timer = setTimeout(refresh, document.hidden ? 15000 : 4000);
  }

  function render() {
    const device = state.device;
    $('wsBadge').textContent = device ? `${device.online ? '● Sẵn sàng' : '○ Chưa kết nối'} · PC này` : 'Chưa kết nối máy trạm';
    $('wsSubtitle').textContent = device ? `CapCut máy trạm ${device.version || ''}`.trim() : 'Kiểm tra · Cài đặt · Cập nhật';
    $('wsPrimary').textContent = ready() ? 'Kiểm tra PC này' : 'Cài đặt / liên kết PC';
    $('wsPrimary').disabled = !state.transport_ready;
    const key = JSON.stringify([device && [device.id, device.online, device.version, device.environment, device.progress], state.pairing, state.tasks, state.release, state.admin, state.transport_error, state.server_update]);
    if (key === renderKey) return;
    renderKey = key;
    const checks = device?.environment?.checks || [];
    $('wsDetails').innerHTML = `${state.transport_error ? `<p class="workflow-warning">${esc(state.transport_error)}</p>` : ''}${device ? `<p class="ws-identity"><strong>${esc(device.name)}</strong><span>Kết nối cục bộ · Sẵn sàng dựng</span></p>${!device.online ? '<p class="workflow-warning">Mở shortcut “Sunny Gems Máy trạm” trên PC này rồi chọn Khởi động / kết nối lại. Bản cài có thể vẫn còn dù đang ngoại tuyến.</p>' : ''}<ul class="ws-checks">${checks.map(c => `<li data-status="${esc(c.status)}"><span aria-hidden="true">${c.status === 'ok' ? '✓' : '!'}</span><div><b>${esc(c.label)}</b><small>${esc(c.detail)}</small></div></li>`).join('')}</ul><div class="ws-actions">${['open_capcut', 'open_drafts', 'repair'].map(a => `<button type="button" class="btn-3d" data-ws-action="${a}" ${ready() ? '' : 'disabled'}>${esc(actions[a])}</button>`).join('')}</div><button type="button" class="atelier-text-action" data-ws-revoke="${esc(device.id)}">Ngắt liên kết PC này</button>` : '<p class="atelier-caption">Liên kết bộ chạy trên PC để kiểm tra CapCut, nhận draft và gửi bản sửa. Website vẫn dùng được khi chưa cài; tải/gửi ZIP vẫn giữ nguyên.</p>'}`;
    const pair = state.pairing;
    $('wsPairing').hidden = !pair;
    if (pair) {
      $('wsPairing').innerHTML = pair.status === 'proposed' ? `<p><b>${esc(pair.name)}</b> đang yêu cầu liên kết với phiên Editor này.</p><button type="button" class="btn-3d btn-primary-3d" data-ws-approve="${esc(pair.id)}">Xác nhận đúng PC của tôi</button><p class="atelier-caption">Chỉ xác nhận khi tên máy trùng PC anh vừa cài/ghép đôi.</p>` : `<p><b>Hoàn tất cài & ghép đôi</b></p><ol><li><a href="/api/editor/workstation/installer/${esc(pair.id)}" download>Tải SunnyGems-Setup.zip</a>, giải nén rồi mở <code>Install-Sunny.cmd</code>.</li><li>Trong cửa sổ Máy trạm, xác nhận ghép đôi.</li><li>Quay lại đây và xác nhận đúng tên PC.</li></ol>${pairingCode ? `<label for="wsPairCode">Đã cài rồi? Dán mã này vào shortcut Máy trạm:</label><input id="wsPairCode" class="input-3d mono" readonly value="${esc(pairingCode)}" aria-label="Mã ghép đôi dùng một lần">` : ''}<p class="atelier-caption">Mã có hạn 10 phút. Không cần extension. Lần đầu có thể cần cài Python; không thay đổi draft cũ.</p>`;
    }
    const release = state.release;
    $('wsVersionText').textContent = release.available ? `GitHub ${release.version} · PC ${device?.version || 'chưa liên kết'}` : release.message;
    $('wsUpdate').disabled = !ready() || !release.available || !isNewer(release.version, device.version);
    $('wsAdmin').hidden = !state.admin;
    if (state.admin && !$('wsRepo').matches(':focus')) $('wsRepo').value = release.repository;
    if (state.admin) {
      const update = state.server_update || {};
      $('wsServerUpdate').innerHTML = `<p class="atelier-caption">Máy chủ ${esc(state.server_version)} · ${esc(update.message || '')}</p><div class="ws-actions"><button type="button" class="btn-3d" data-ws-server="server-prepare" ${['preparing','activating'].includes(update.state) ? 'disabled' : ''}>Kiểm tra & chuẩn bị bản máy chủ</button>${update.state === 'ready' ? '<button type="button" class="btn-3d btn-primary-3d" data-ws-server="server-apply">Chuyển phiên bản máy chủ…</button>' : ''}</div>${state.devices.length ? `<details><summary>Các PC đã liên kết · ${state.devices.length}</summary>${state.devices.map(d => `<p class="atelier-caption">${esc(d.name)} · ${esc(d.version)} <button class="atelier-text-action" type="button" data-ws-revoke="${esc(d.id)}">Thu hồi</button></p>`).join('')}</details>` : ''}`;
    }
    const tasks = state.tasks || [];
    $('wsTasks').hidden = !tasks.length;
    const existingOpen = new Set([...$('wsTaskList').querySelectorAll('details[open]')].map(el => el.dataset.task));
    $('wsTaskList').innerHTML = tasks.slice(0, 6).map(task => {
      const preview = task.result.preview;
      const progress = device?.progress?.task_id === task.id ? device.progress.percent : null;
      return `<li data-state="${esc(task.state)}"><div class="ws-task-title"><strong>${esc(actions[task.action] || task.action)}</strong><span>${esc(states[task.state] || task.state)}${progress !== null ? ' · ' + esc(progress) + '%' : ''}</span></div><p>${esc(task.result.message || (task.state === 'queued' ? 'Chờ bộ chạy trên PC đã ghép đôi.' : 'Giữ kết nối máy trạm; tải lại web vẫn theo dõi được.'))}</p>${preview && !task.result.applied ? `<button type="button" class="btn-3d btn-primary-3d" data-ws-handoff="${esc(task.id)}">Xem trước & xác nhận nhận lên NAS</button>` : ''}${task.result.applied ? '<span class="badge-3d badge-stock">Đã nhận · giữ phiên bản trước</span>' : ''}${task.result.path ? `<details data-task="${esc(task.id)}" ${existingOpen.has(task.id) ? 'open' : ''}><summary>Đường dẫn trên PC</summary><code>${esc(task.result.path)}</code></details>` : ''}</li>`;
    }).join('');
    const unconfirmed = tasks.find(t => t.result.preview && !t.result.applied && ['running', 'success'].includes(t.state));
    $('wsHandoffNotice').hidden = !unconfirmed;
    if (unconfirmed) $('wsHandoffNotice').textContent = 'PC đã gửi bản sửa · xem tác vụ máy trạm để xác nhận bàn giao NAS';
  }

  function isNewer(a, b) { const x = String(a).split('.').map(Number), y = String(b).split('.').map(Number); for (let n = 0; n < 3; n++) { if (x[n] !== y[n]) return x[n] > y[n]; } return false; }

  async function pair() {
    const result = await api('pair', {});
    pairingCode = result.pairing_code;
    await refresh();
    open();
  }

  async function queue(action, jobId = '') {
    if (window.SunnyUiInspector?.getState?.().previewMode) {
      window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
      return;
    }
    const request = {...context(), action, request_id: id(), ...(jobId ? {job_id: jobId} : {})};
    const name = state?.device?.name || 'PC đã ghép đôi';
    const body = action === 'receive_draft' ? `<p>Nhận draft cùng media vào CapCut trên <b>${esc(name)}</b>. Lưu và đóng CapCut trước khi nhận. Bản cũ trên PC được giữ nguyên.</p>` : action === 'send_draft' ? `<p>Lưu và đóng CapCut trên <b>${esc(name)}</b> trước khi gửi. Bộ chạy sẽ gom media của đúng draft đã nhận, gửi để kiểm tra; NAS chỉ thay đổi sau bước xác nhận tiếp theo.</p>` : action === 'update' ? `<p>Cập nhật bộ chạy trên <b>${esc(name)}</b> từ GitHub lên ${esc(state.release.version)}. Kiểm tra gói trước khi chuyển bản; quay lại bản cũ nếu khởi động lỗi. Draft, NAS và CapCut được giữ nguyên.</p>` : action === 'repair' ? `<p>Bổ sung FFmpeg vào môi trường riêng của Sunny Gems trên <b>${esc(name)}</b>. Không cài lại CapCut hoặc thay Python của ứng dụng khác.</p>` : `<p>Thực hiện trên <b>${esc(name)}</b>, không phải máy chủ.</p>`;
    if (action === 'check') await api('action', request);
    else await SunnyWorkflow.confirmAction({title: actions[action], body, label: 'Xác nhận trên PC này', run: () => api('action', request)});
    await refresh();
  }

  async function handoff(taskId) {
    if (window.SunnyUiInspector?.getState?.().previewMode) {
      window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
      return;
    }
    const task = state.tasks.find(t => t.id === taskId);
    if (!task?.result.preview) return;
    const p = (await api('preview-handoff', {task_id: taskId})).preview;
    await SunnyWorkflow.confirmAction({title: 'Nhận bản sửa từ máy trạm', body: `<p><b>${esc(p.draft_name)}</b></p><p>${esc(p.file_count)} tệp · ${esc(p.duration_seconds)} giây timeline.</p><p>${esc(p.message)}</p><p>Bản đang mở trên PC đã lưu và đóng. Bản NAS cũ sẽ được giữ trong _VERSIONS; xung đột phiên bản sẽ dừng thao tác.</p>`, label: 'Nhận bản sửa & giữ phiên bản trước', run: async () => { await api('apply-handoff', {task_id: taskId, confirmation_key: p.confirmation_key}); await refreshBuildLogsOnly(); }});
    await refresh();
  }

  function projectActions(project) {
    if (!ready()) return '';
    const argument = atelierInlineArgs(project.job_id);
    return `<button type="button" class="btn-3d" ${project.can_download ? '' : 'disabled'} onclick="SunnyWorkstation.queue('receive_draft',${argument})">Nhận vào CapCut PC này</button><button type="button" class="btn-3d btn-primary-3d" ${project.can_handoff ? '' : 'disabled'} onclick="SunnyWorkstation.queue('send_draft',${argument})">Gửi bản sửa từ PC</button>`;
  }

  async function guard(run) {
    if (window.SunnyUiInspector?.getState?.().previewMode) {
      window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
      return;
    }
    try { await run(); } catch (cause) { error(cause.message); }
  }
  $('wsPrimary').addEventListener('click', () => guard(() => ready() ? queue('check') : pair()));
  $('wsReleaseCheck').addEventListener('click', () => guard(async () => { $('wsVersionText').textContent = 'Đang đối chiếu GitHub…'; await api('check-release', {}); await refresh(); }));
  $('wsUpdate').addEventListener('click', () => guard(() => queue('update')));
  $('wsRepoSave').addEventListener('click', () => guard(async () => { await api('repository', {repository: $('wsRepo').value}); await refresh(); }));
  $('wsHandoffNotice').addEventListener('click', () => $('wsTasks').scrollIntoView({block: 'center', behavior: 'smooth'}));
  document.addEventListener('click', event => {
    const action = event.target.closest('[data-ws-action]');
    if (action) guard(() => queue(action.dataset.wsAction));
    const approve = event.target.closest('[data-ws-approve]');
    if (approve) guard(async () => { await api('approve', {pairing_id: approve.dataset.wsApprove}); pairingCode = ''; await refresh(); });
    const revoke = event.target.closest('[data-ws-revoke]');
    if (revoke) guard(async () => { await SunnyWorkflow.confirmAction({title: 'Ngắt liên kết máy trạm', body: '<p>Thu hồi quyền điều khiển PC này từ Editor. Giữ nguyên ứng dụng và mọi draft.</p>', label: 'Ngắt liên kết', run: () => api('revoke', {device_id: revoke.dataset.wsRevoke})}); await refresh(); });
    const transfer = event.target.closest('[data-ws-handoff]');
    if (transfer) guard(() => handoff(transfer.dataset.wsHandoff));
    const server = event.target.closest('[data-ws-server]');
    if (server) guard(async () => {
      if (server.dataset.wsServer === 'server-prepare') await api('server-prepare', {});
      else await SunnyWorkflow.confirmAction({title: 'Chuyển phiên bản máy chủ', body: '<p>Thao tác ảnh hưởng cả nhóm. Báo mọi người tạm dừng làm việc. Máy chủ sẽ kiểm tra tác vụ đang chạy, chuyển sang bản đã chuẩn bị và khôi phục bản trước nếu khởi động lỗi. NAS và các phiên bản draft được giữ nguyên.</p>', label: 'Xác nhận bảo trì & chuyển bản', run: () => api('server-apply', {})});
      await refresh();
    });
  });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
  window.SunnyWorkstation = {ready, open, projectActions, queue: (...args) => guard(() => queue(...args))};
  refresh();
})();
