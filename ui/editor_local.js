(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  let status;
  let polling;
  let acting = false;
  function openUpdatePanel() {
    if (location.hash !== '#sunny-update') return;
    const toggle = $('atelierEnvironmentToggle');
    if (toggle?.getAttribute('aria-expanded') !== 'true') toggle?.click();
    $('wsReleaseCheck').focus({preventScroll: true});
    message('Kiểm tra bản phát hành NAS ở đây, không cần đăng nhập GitHub. Chỉ áp dụng khi anh xác nhận và máy đã hết tác vụ.');
  }
  async function api(action, data) {
    const response = await fetch('/api/editor/local/' + action, data === undefined ? {cache: 'no-store'} : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)});
    const result = await response.json();
    if (!response.ok || !result.ok) throw new Error(result.error || 'Chưa hoàn tất. Dữ liệu được giữ nguyên.');
    return result;
  }
  function message(text) {if ($('wsMessage')) $('wsMessage').textContent = text; window.SunnyEditorEmbed?.reveal();}
  function render() {
    $('wsSubtitle').textContent = 'Editor cục bộ ' + status.version;
    document.querySelector('.ws-updates h3').textContent = 'Phiên bản Editor trên PC này';
    document.querySelector('.ws-server-details > summary').textContent = 'CapCut trên PC này';
    document.querySelector('.ws-server-details > p').textContent = 'Ứng dụng và đường dẫn thuộc chính PC đang mở Editor Local.';
    $('wsBadge').textContent = '● Sẵn sàng dựng';
    $('wsBadge').title = status.device_name || 'PC này';
    $('wsPrimary').textContent = 'Kiểm tra PC này';
    const update = status.update || {};
    $('wsVersionText').textContent = update.message || 'Editor và CapCut chạy trên chính PC này.';
    $('wsReleaseCheck').textContent = 'Kiểm tra / tải bản mới';
    $('wsReleaseCheck').disabled = acting || ['preparing', 'activating'].includes(update.state);
    $('wsUpdate').disabled = acting || update.state !== 'ready' || status.active_builds > 0;
    $('wsUpdate').textContent = update.state === 'activating' ? 'Đang chuyển phiên bản…' : 'Áp dụng khi máy rảnh';
    ['wsPairing', 'wsAdmin', 'wsTasks', 'wsHandoffNotice'].forEach(id => {if ($(id)) $(id).hidden = true;});
    if (!$('sunnyLocalSupport')) {
      const box = document.createElement('div'); box.id = 'sunnyLocalSupport'; box.className = 'ws-actions';
      for (const [kind, label] of [['repair', 'Sửa lỗi bằng AI'], ['install', 'Cài đặt bằng AI'], ['update', 'Gợi ý cập nhật']]) {
        const button = document.createElement('button'); button.type = 'button'; button.className = 'btn-3d'; button.textContent = label; button.addEventListener('click', () => prompt(kind)); box.append(button);
      }
      $('wsDetails').append(box);
      const connections = document.createElement('button'); connections.type = 'button'; connections.className = 'btn-3d'; connections.textContent = 'Kết nối Content / NAS'; connections.addEventListener('click', preferences); box.prepend(connections);
      const caption = document.createElement('p'); caption.className = 'atelier-caption'; caption.textContent = 'Bản cập nhật lấy qua máy chủ nội bộ. Dự án và cấu hình của bạn luôn được giữ an toàn.'; $('wsDetails').append(caption);
    }
  }
  async function refresh() {
    clearTimeout(polling);
    if (window.SunnyUiInspector?.getState?.().previewMode) {
      polling = setTimeout(refresh, document.hidden ? 15000 : 5000);
      return;
    }
    try {
      const firstLoad = !status;
      const fetched = await api('status');
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        polling = setTimeout(refresh, document.hidden ? 15000 : 5000);
        return;
      }
      status = fetched;
      render();
      if (firstLoad) openUpdatePanel();
    } catch (error) {
      if (!window.SunnyUiInspector?.getState?.().previewMode) message(error.message);
    }
    polling = setTimeout(refresh, document.hidden ? 15000 : 5000);
  }
  function environmentMessage(result) {
    const missing = ['ffmpeg', 'ffprobe'].filter(name => result.dependencies?.[name] !== true);
    const dependencies = missing.length ? 'Thiếu công cụ bắt buộc: ' + missing.join(', ') + '. Cài từ nhà phát hành đã xác minh rồi kiểm tra lại.' : 'Đã tìm thấy ffmpeg và ffprobe trên máy.';
    const capcut = result.environment.installed ? 'Đã tìm thấy CapCut trên PC này.' : 'Chưa tìm thấy CapCut; dùng luồng cài CapCut riêng khi cần, không tự cài.';
    return dependencies + ' ' + capcut;
  }
  async function action(path) {
    if (window.SunnyUiInspector?.getState?.().previewMode) {
      message('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
      window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
      return;
    }
    if (acting) return;
    acting = true;
    try {
      const result = await api(path, {});
      message(result.environment ? environmentMessage(result) : result.message || result.update?.message || 'Đã tiếp nhận yêu cầu.');
    } catch (error) {message(error.message);} finally {acting = false; refresh();}
  }
  async function prompt(kind) {
    if (window.SunnyEditorEmbed) { window.SunnyEditorEmbed.prompt(kind); return; }
    try {
      const result = await api('prompt', {kind});
      const dialog = document.createElement('dialog'); dialog.className = 'workflow-dialog';
      const title = document.createElement('h2'); title.textContent = 'Dán prompt vào AI có quyền thao tác PC này';
      const text = document.createElement('textarea'); text.value = result.text; text.readOnly = true; text.rows = 16; text.style.cssText = 'width:100%;box-sizing:border-box'; text.setAttribute('aria-label', 'Prompt Sunny Editor');
      const copy = document.createElement('button'); copy.type = 'button'; copy.className = 'btn-3d'; copy.textContent = 'Sao chép prompt';
      copy.onclick = async () => {try {await navigator.clipboard.writeText(text.value); copy.textContent = 'Đã sao chép';} catch (_) {text.focus(); text.select(); copy.textContent = 'Nhấn Ctrl+C để sao chép';}};
      const close = document.createElement('button'); close.type = 'button'; close.className = 'btn-3d'; close.textContent = 'Đóng'; close.onclick = () => dialog.close(); dialog.addEventListener('close', () => dialog.remove(), {once: true});
      dialog.append(title, text, copy, close); document.body.append(dialog); dialog.showModal();
    } catch (error) {message(error.message);}
  }
  function preferences() {
    const dialog = document.createElement('dialog'); dialog.className = 'workflow-dialog';
    const title = document.createElement('h2'); title.textContent = 'Kết nối riêng trên PC này';
    const form = document.createElement('form');
    for (const [name, label] of [['content_url', 'Địa chỉ Content trên máy chủ (IP LAN, không dùng localhost)'], ['project_root', 'Thư mục Project trên NAS']]) {
      const field = document.createElement('label'); field.textContent = label;
      const input = document.createElement('input'); input.name = name; input.className = 'input-3d'; input.value = status?.preferences?.[name] || ''; if (name === 'content_url') input.type = 'url';
      field.append(input); form.append(field);
    }
    const note = document.createElement('p'); note.className = 'atelier-caption'; note.textContent = 'Chỉ đổi kết nối của PC này; không di chuyển hoặc xóa tệp NAS. Khóa dịch vụ nhập riêng trong Cấu hình.';
    const save = document.createElement('button'); save.type = 'submit'; save.className = 'btn-3d'; save.textContent = 'Lưu kết nối';
    const close = document.createElement('button'); close.type = 'button'; close.className = 'btn-3d'; close.textContent = 'Đóng'; close.onclick = () => dialog.close();
    form.onsubmit = async event => {event.preventDefault(); save.disabled = true; try {const result = await api('preferences', Object.fromEntries(new FormData(form))); note.textContent = result.message + ' Tải lại Editor để mở đúng Project.'; await refresh();} catch (error) {note.textContent = error.message;} finally {save.disabled = false;}};
    form.append(note, save, close); dialog.append(title, form); document.body.append(dialog); dialog.addEventListener('close', () => dialog.remove(), {once: true}); dialog.showModal();
  }
  async function retryPublish(button) {
    if (window.SunnyUiInspector?.getState?.().previewMode) {
      message('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
      window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
      return;
    }
    if (!confirm('Anh lưu và đóng dự án trong CapCut trước khi gửi lại NAS nhé. Tiếp tục gửi bản trên PC này?')) return;
    button.disabled = true;
    try {const result = await api('retry-publish', {job_id: button.dataset.localRetry, expected_revision: Number(button.dataset.revision)}); message(result.message); await window.loadEditorLiveState?.(true);}
    catch (error) {message(error.message); button.disabled = false;}
  }
  document.addEventListener('click', event => {const button = event.target.closest('[data-local-retry]'); if (button) retryPublish(button);});
  $('wsPrimary')?.addEventListener('click', () => action('check'));
  $('wsReleaseCheck')?.addEventListener('click', () => action('update/prepare'));
  $('wsUpdate')?.addEventListener('click', () => {if (confirm('Chuyển Editor sang bản đã kiểm tra? Draft và cấu hình giữ nguyên; chỉ thực hiện khi máy rảnh.')) action('update/apply');});
  window.addEventListener('hashchange', openUpdatePanel);
  window.SunnyWorkstation = {ready: () => false, buttons: () => '', projectActions: project => project.can_retry_nas && /^[a-f0-9]{32}$/.test(project.job_id) ? `<button type="button" class="btn-3d" data-local-retry="${project.job_id}" data-revision="${Number(project.workflow?.job_revision || 0)}">Gửi lại NAS · draft PC vẫn còn</button>` : '', refresh};
  refresh();
})();
