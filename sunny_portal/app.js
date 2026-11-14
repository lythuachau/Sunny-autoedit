(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const editorUrl = 'http://127.0.0.1:8782/editor';
  let prompts;
  let checking = false;
  let lastFailure = '';
  let launchSequence = 0;
  let launchTimer;
  function state(kind, title, detail) {
    $('statusDot').dataset.state = kind;
    $('editorStatus').textContent = title;
    $('editorDetail').textContent = detail;
    $('startEditor').href = kind === 'running' ? editorUrl : 'sunny-editor://open';
  }
  async function check(expectedLaunch = null) {
    if (checking) return;
    if (!window.isSecureContext) {
      state('unknown', 'Dùng Launcher để mở Editor', 'Bản web HTTP không kiểm tra localhost từ trình duyệt. Bấm Mở Editor; dùng HTTPS khi đã hoàn tất chứng chỉ. Chưa phản hồi không có nghĩa là chưa cài.');
      return;
    }
    checking = true;
    $('checkEditor').disabled = true;
    state('checking', 'Đang kiểm tra PC này…', 'Trình duyệt có thể hỏi quyền truy cập mạng cục bộ. Chỉ cấp quyền cho đúng trang SunnyTool.');
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 4500);
    try {
      const response = await fetch('http://127.0.0.1:8784/health', {signal: controller.signal, cache: 'no-store', credentials: 'omit', redirect: 'error'});
      if (!response.ok) throw new Error('HTTP_' + response.status);
      const result = await response.json();
      if (result.application !== 'SunnyTool' || result.launcher !== true || result.runtime_schema !== 1 || result.mode !== 'editor-local' || result.editor_url !== editorUrl || !['running', 'stopped'].includes(result.state) || typeof result.device_name !== 'string') throw new Error('UNEXPECTED_SERVICE');
      if (expectedLaunch !== null && expectedLaunch !== launchSequence) return;
      lastFailure = '';
      $('updateEditor').href = result.supported_uris?.includes('sunny-editor://update') ? 'sunny-editor://update' : 'sunny-editor://open';
      state(result.state, result.state === 'running' ? 'Editor đang chạy trên PC này' : 'Đã cài · Editor chưa khởi động', result.device_name + ' · Phiên bản ' + result.version + (result.state === 'running' ? ' · Bấm Mở Editor để tiếp tục.' : ' · Bấm Mở Editor để khởi động.'));
      return result;
    } catch (error) {
      if (expectedLaunch !== null && expectedLaunch !== launchSequence) return;
      lastFailure = error.name === 'AbortError' ? 'TIMEOUT' : error.message;
      state('unknown', 'Chưa xác minh được kết nối', 'Có thể Launcher chưa chạy, trình duyệt chưa cấp quyền hoặc cổng đang bận. Bấm Mở Editor nếu đã cài; dùng prompt cài đặt chỉ khi đây là PC mới/chưa có tool.');
    } finally {clearTimeout(timer); checking = false; $('checkEditor').disabled = false;}
  }
  function cancelLaunchVerification() {
    launchSequence += 1;
    clearTimeout(launchTimer);
  }
  function verifyLaunch(sequence, deadline) {
    launchTimer = setTimeout(async () => {
      if (sequence !== launchSequence || !window.isSecureContext) return;
      const result = await check(sequence);
      if (sequence !== launchSequence) return;
      if (result?.state === 'running') {
        window.location.assign(editorUrl);
        return;
      }
      if (Date.now() >= deadline) {
        state('unknown', 'Chưa xác nhận Editor đã mở', 'Chưa nhận được phản hồi khởi động. Nếu có hộp thoại mở ứng dụng, hãy xác nhận; hoặc mở SunnyTool Editor từ Desktop/Start Menu rồi bấm Kiểm tra PC này. Trạng thái này không xác định tool đã được cài hay chưa.');
        return;
      }
      verifyLaunch(sequence, deadline);
    }, 1500);
  }
  async function prompt(kind) {
    try {
      if (!prompts) {const response = await fetch('/sunnytool/prompts.json', {cache: 'no-store'}); if (!response.ok) throw new Error(); prompts = await response.json();}
      if (!prompts[kind]?.text) throw new Error();
      $('promptTitle').textContent = {install: 'Cài đặt Sunny Editor bằng AI', repair: 'Kiểm tra & sửa bằng AI', update: 'Cập nhật bằng AI — dự phòng'}[kind];
      $('promptText').value = prompts[kind].text + (kind === 'repair' && lastFailure ? '\nMã kết nối trên trình duyệt: ' + lastFailure.slice(0, 80) : '');
      $('copyStatus').textContent = '';
      $('promptDialog').showModal();
    } catch (_) {state('unknown', 'Chưa tải được prompt', 'Kiểm tra kết nối tới cổng SunnyTool rồi thử lại. Không có thay đổi nào trên PC.');}
  }
  $('checkEditor').addEventListener('click', () => check());
  $('startEditor').addEventListener('click', () => {
    cancelLaunchVerification();
    if ($('startEditor').href === editorUrl) return;
    state('unknown', 'Đã gửi yêu cầu mở Sunny Editor', 'Xác nhận mở ứng dụng nếu trình duyệt hỏi. Launcher sẽ khởi động rồi mở Editor trên PC này; chưa có phản hồi chưa phải là chưa cài.');
    if (window.isSecureContext) verifyLaunch(launchSequence, Date.now() + 90000);
  });
  $('updateEditor').addEventListener('click', () => {
    cancelLaunchVerification();
    state('unknown', 'Đã gửi yêu cầu mở phần cập nhật', 'Trong Editor, mở Máy trạm của tôi nếu phần cập nhật chưa hiện. Kiểm tra bản GitHub rồi xác nhận áp dụng khi máy rảnh; không tự cập nhật chỉ vì bấm liên kết này.');
  });
  document.querySelectorAll('[data-prompt]').forEach(button => button.addEventListener('click', () => prompt(button.dataset.prompt)));
  $('closePrompt').addEventListener('click', () => $('promptDialog').close());
  $('copyPrompt').addEventListener('click', async () => {
    try {await navigator.clipboard.writeText($('promptText').value); $('copyStatus').textContent = 'Đã sao chép. Dán vào AI trên PC này.';}
    catch (_) {$('promptText').focus(); $('promptText').select(); $('copyStatus').textContent = 'Nhấn Ctrl+C để sao chép phần đang chọn.';}
  });
  fetch('/sunnytool/config.json', {cache: 'no-store'}).then(response => response.ok ? response.json() : {}).then(config => {
    $('portalVersion').textContent = 'Sunny Editor ' + (config.version || '');
    $('releaseNotice').textContent = config.editor_release?.available === true ? 'Lấy bản phát hành ổn định qua hướng dẫn cài đặt. Repo private cần tài khoản GitHub có quyền đọc.' : 'Bản cài Launcher mới đang chờ phát hành GitHub đã xác minh. Web đã mở không có nghĩa bản cài đã sẵn sàng; hướng dẫn AI sẽ kiểm tra trước khi cài.';
  }).catch(() => {$('releaseNotice').textContent = 'Chưa xác minh được thông tin bản cài; kiểm tra GitHub theo hướng dẫn trước khi cài đặt.';});
})();
