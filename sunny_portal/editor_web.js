'use strict';
(() => {
  const launcher = 'http://127.0.0.1:8784';
  const editor = 'http://127.0.0.1:8782';
  const $ = id => document.getElementById(id);
  let connecting = false, sequence = 0, frame = null, nonce = '', readyTimer = 0;
  const shell = $('sunnyEditorShell');
  const panel = $('atelierEnvironmentBody');
  const toggle = $('atelierEnvironmentToggle');
  const primary = $('wsPrimary');
  const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

  function expand(open = true) {
    panel.hidden = !open;
    panel.inert = !open;
    panel.dataset.motionState = open ? 'open' : 'closed';
    panel.style.height = open ? 'auto' : '';
    toggle.setAttribute('aria-expanded', String(open));
  }
  function state(title, text, open = true) {
    $('wsBadge').textContent = title;
    $('wsSubtitle').textContent = 'Editor trên PC đang sử dụng';
    $('wsMessage').textContent = text;
    if (open) expand();
  }
  function returnToShell(title, text) {
    clearTimeout(readyTimer);
    if (frame) { frame.remove(); frame = null; }
    shell.style.display = '';
    document.body.classList.remove('sunny-editor-connected');
    state(title, text);
  }
  async function local(path, data) {
    const response = await fetch(launcher + path, {
      method: data === undefined ? 'GET' : 'POST', mode: 'cors', credentials: 'omit',
      cache: 'no-store', redirect: 'error', targetAddressSpace: 'loopback',
      headers: data === undefined ? {} : {'Content-Type': 'application/json'},
      body: data === undefined ? undefined : JSON.stringify(data),
      signal: AbortSignal.timeout(7000)
    });
    const value = await response.json();
    if (!response.ok) throw new Error(value.error || 'PC chưa phản hồi yêu cầu.');
    return value;
  }
  async function permission() {
    try { return (await navigator.permissions.query({name: 'loopback-network'})).state; }
    catch (_) { return 'prompt'; }
  }
  async function prompt(kind) {
    try {
      const response = await fetch('/sunnytool/prompts.json', {cache: 'no-store'});
      if (!response.ok) throw new Error('Chưa tải được hướng dẫn. Kiểm tra kết nối máy host.');
      const value = await response.json();
      const item = value[kind];
      if (!item || typeof item.text !== 'string') throw new Error('Chưa có hướng dẫn cho thao tác này.');
      const dialog = document.createElement('dialog'); dialog.className = 'sunny-web-dialog';
      const title = document.createElement('h2'); title.textContent = item.title || 'Dán hướng dẫn vào AI trên PC này';
      const text = document.createElement('textarea'); text.value = item.text; text.readOnly = true; text.setAttribute('aria-label', 'Hướng dẫn Sunny Editor');
      const copy = document.createElement('button'); copy.type = 'button'; copy.className = 'btn-3d'; copy.textContent = 'Sao chép prompt';
      copy.onclick = async () => {try {await navigator.clipboard.writeText(text.value); copy.textContent = 'Đã sao chép';} catch (_) {text.focus(); text.select(); copy.textContent = 'Nhấn Ctrl+C';}};
      const close = document.createElement('button'); close.type = 'button'; close.className = 'btn-3d'; close.textContent = 'Đóng'; close.onclick = () => dialog.close();
      dialog.addEventListener('close', () => dialog.remove(), {once: true});
      dialog.append(title, text, copy, close); document.body.append(dialog); dialog.showModal();
    } catch (error) {state('Chờ hướng dẫn', error.message);}
  }
  function mount(capability) {
    if (!new RegExp('^' + nonce + '\\.[a-f0-9]{64}$').test(capability)) throw new Error('Xác nhận PC chưa hợp lệ.');
    if (frame) frame.remove();
    frame = document.createElement('iframe'); frame.id = 'sunnyEditorFrame';
    frame.name = 'sunny-editor-' + nonce; frame.title = 'Sunny Editor · dựng trên PC này';
    frame.allow = "loopback-network http://127.0.0.1:8782; clipboard-write http://127.0.0.1:8782; autoplay http://127.0.0.1:8782";
    frame.referrerPolicy = 'origin'; frame.style.visibility = 'hidden';
    document.body.append(frame);
    const form = document.createElement('form'); form.method = 'POST'; form.action = editor + '/editor/embed'; form.target = frame.name; form.hidden = true;
    const field = document.createElement('input'); field.type = 'hidden'; field.name = 'grant'; field.value = capability;
    form.append(field); document.body.append(form); form.submit(); field.value = ''; form.remove();
    capability = '';
    state('Đang mở Editor', 'Đã xác nhận đúng PC. Đang mở UI và kết nối hồ sơ của máy này.');
    clearTimeout(readyTimer);
    readyTimer = setTimeout(() => returnToShell('Chưa mở được khung Editor', 'Kiểm tra quyền kết nối mạng cục bộ của trình duyệt, cập nhật tool rồi bấm Kiểm tra PC này. Không có tác vụ nào được chuyển sang máy host.'), 25000);
  }
  async function authorize() {
    nonce = Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('');
    await local('/bridge/authorize', {nonce});
    state('Chờ xác nhận trên PC', 'Nếu Windows hiện hộp thoại SunnyTool, chọn Có để cho phép giao diện web kết nối PC này. Không gửi khóa hay token vào chat.');
    const current = sequence, deadline = Date.now() + 125000;
    while (current === sequence && Date.now() < deadline) {
      const value = await local('/bridge/session?nonce=' + nonce);
      if (value.state === 'ready') {mount(value.capability); return;}
      if (value.state === 'denied') throw new Error('PC chưa cho phép kết nối. Anh có thể thử lại khi sẵn sàng.');
      if (value.state === 'error' || value.state === 'expired') throw new Error(value.error || 'Phiên xác nhận đã hết hạn. Kiểm tra PC này để thử lại.');
      await wait(1000);
    }
    if (current === sequence) throw new Error('Chưa nhận được xác nhận trên PC. Đóng hộp thoại cũ và kiểm tra lại.');
  }
  async function check(automatic = false) {
    if (connecting) return;
    connecting = true; sequence++; primary.disabled = true;
    try {
      state('Đang kiểm tra PC', 'Đang kiểm tra Sunny Launcher của chính PC đang mở trình duyệt.', !automatic);
      const health = await local('/health');
      if (health.application !== 'SunnyTool' || health.mode !== 'editor-local' || health.launcher !== true || health.runtime_schema !== 1) throw new Error('Cổng localhost đang trả dịch vụ khác. Dùng Sửa lỗi bằng AI để kiểm tra, không ghi đè dịch vụ đó.');
      if (health.web_bridge?.schema !== 1) {
        state('Tool cần cập nhật', 'Đã nhận diện Sunny Editor trên PC này. Bản hiện tại chưa hỗ trợ UI web; dùng Prompt cập nhật hoặc mở cập nhật bên dưới. Không cần cài lại dữ liệu.');
        $('sunnyStartLocal').href = 'sunny-editor://update'; $('sunnyStartLocal').textContent = 'Mở cập nhật trên PC';
        return;
      }
      if (automatic && health.web_bridge.can_resume !== true) {
        state('PC sẵn sàng kết nối', 'Bấm Kiểm tra PC này để xác nhận mở Editor trong web. Lượt dựng vẫn chạy trên PC này.', false);
        return;
      }
      await authorize();
    } catch (error) {
      const denied = await permission() === 'denied';
      state(denied ? 'Cần cấp quyền trình duyệt' : 'Chưa xác minh kết nối', denied ? 'Cho phép truy cập mạng cục bộ / localhost cho tên miền này trong quyền của trình duyệt rồi thử lại. Trạng thái này không có nghĩa tool chưa cài.' : (error.name === 'TypeError' || error.name === 'TimeoutError' ? 'Có thể Sunny Launcher chưa chạy hoặc trình duyệt chưa cấp quyền. Bấm Khởi động Editor, rồi Kiểm tra PC này; PC mới dùng Cài đặt bằng AI.' : error.message));
    } finally {connecting = false; primary.disabled = false;}
  }
  function initialize() {
    document.documentElement.dataset.studioMode = 'web-shell';
    const realContentsBadge = $('realContentsBadge');
    if (realContentsBadge) realContentsBadge.textContent = 'Chờ kết nối PC';
    const atelierRecordCount = $('atelierRecordCount');
    if (atelierRecordCount) atelierRecordCount.textContent = 'Chờ PC';
    const realBuildPacketsBox = $('realBuildPacketsBox');
    if (realBuildPacketsBox) realBuildPacketsBox.replaceChildren(Object.assign(document.createElement('p'), {className:'atelier-caption',textContent:'Kết nối PC tại “Máy trạm của tôi” để tải hồ sơ và dựng tại máy này.'}));
    $('wsPrimary').textContent = 'Kiểm tra PC này';
    const details = $('wsDetails'); details.replaceChildren();
    const actions = document.createElement('div'); actions.className = 'sunny-web-actions';
    const start = document.createElement('a'); start.id = 'sunnyStartLocal'; start.className = 'btn-3d'; start.href = 'sunny-editor://connect'; start.textContent = 'Khởi động Editor'; actions.append(start);
    for (const [kind,label] of [['repair','Sửa lỗi bằng AI'],['install','Cài đặt bằng AI'],['update','Prompt cập nhật']]) {
      const button = document.createElement('button'); button.type='button';button.className='btn-3d';button.textContent=label;button.addEventListener('click',()=>prompt(kind));actions.append(button);
    }
    const note=document.createElement('p');note.className='sunny-web-note';note.textContent='Web chỉ hiển thị UI. Video, draft, khóa dịch vụ và tác vụ dựng nằm trên PC của anh. Chưa kết nối không đồng nghĩa chưa cài tool.';
    details.append(actions,note);
    document.querySelectorAll('.ws-updates,.ws-server-details,#wsAdmin,#wsPairing,#wsTasks').forEach(el=>el.hidden=true);
    primary.addEventListener('click',()=>check()); toggle.addEventListener('click',()=>expand(panel.hidden));
    start.addEventListener('click',()=>{state('Đã gửi yêu cầu khởi động', 'Xác nhận mở SunnyTool nếu trình duyệt hỏi. Chờ vài giây rồi bấm Kiểm tra PC này. PC dùng bản cũ cần cập nhật trước.');});
    state('Chưa kết nối PC', 'Bấm Kiểm tra PC này để cho phép web kết nối Sunny Editor cục bộ. PC mới dùng Cài đặt bằng AI.');
    $('tabBtn4')?.setAttribute('aria-selected','true');
    window.addEventListener('message', event => {
      if (!frame || event.origin !== editor || event.source !== frame.contentWindow || event.data?.nonce !== nonce) return;
      if (event.data.type === 'sunny-editor:ready') {
        const controls=document.querySelector('.sunny-neko-controls');if(controls)shell.after(controls);
        clearTimeout(readyTimer);shell.style.display='none';frame.style.visibility='visible';document.body.classList.add('sunny-editor-connected');
      } else if (event.data.type === 'sunny-editor:navigate' && event.data.route === 'content') {
        location.assign('/content');
      } else if (event.data.type === 'sunny-editor:support' && ['install','repair','update'].includes(event.data.kind)) {
        prompt(event.data.kind);
      } else if (event.data.type === 'sunny-editor:disconnect') {
        returnToShell('Đã đóng kết nối web', 'Editor và các lượt dựng trên PC vẫn giữ nguyên. Kiểm tra PC này khi muốn kết nối lại.');
      } else if (event.data.type === 'sunny-editor:reconnect') {
        returnToShell('Đang kết nối lại PC','Giữ nguyên lượt dựng; đang kiểm tra Sunny Launcher trên PC này.');check();
      } else if (event.data.type === 'sunny-editor:pointer' && Number.isFinite(event.data.x) && Number.isFinite(event.data.y) && event.data.x>=0 && event.data.y>=0 && event.data.x<=innerWidth && event.data.y<=innerHeight) {
        document.dispatchEvent(new MouseEvent('mousemove',{clientX:event.data.x,clientY:event.data.y,bubbles:true}));
      }
    });
    permission().then(value=>{if(value==='granted')check(true);});
  }
  initialize();
})();
