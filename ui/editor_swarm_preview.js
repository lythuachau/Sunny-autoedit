(() => {
  'use strict';
  if (location.pathname !== '/editor/swarm-preview') return;
  document.title = 'Sunny Gems · Swarm Atelier — Bản mẫu';

  const phaseNames = ['Lập kế hoạch', 'Chốt cảnh', 'Đóng gói', 'Kết quả'];
  const terminalStates = new Set(['success', 'partial', 'failed', 'interrupted']);
  const demoEnds = [3.2, 8, 12.8, 15.6];

  function describeSnapshot(snapshot) {
    const task = snapshot?.task;
    const idle = {phase: -1, title: 'Xưởng dựng đang sẵn sàng', detail: 'Chưa có job cho ngày đang mở. Anh có thể xem minh họa mà không chạy dựng.', tone: 'idle', moving: false, total: 0, created: 0, nas: 0, date: snapshot?.selected_date || '', item: 'Chờ kịch bản & audio', id: ''};
    if (!snapshot?.ready) return {...idle, title: 'Đang chờ dữ liệu Editor', detail: 'Bản mẫu sử dụng trạng thái tải dữ liệu của giao diện hiện tại.'};
    if (!task || snapshot.project_root !== snapshot.selected_root || (terminalStates.has(task.status) && task.production_date !== snapshot.selected_date)) return idle;
    const rows = task.items || [];
    const created = rows.filter(row => row.workflow?.draft_created === true).length;
    const nas = rows.filter(row => row.workflow?.nas_synced === true).length;
    const current = rows.find(row => ['planning', 'building'].includes(row.state));
    let phase = rows.some(row => row.state === 'building') ? 2 : rows.some(row => row.state === 'planning') ? 0 : rows.some(row => row.state === 'planned') ? 1 : created ? 3 : -1;
    if (task.status === 'success') phase = 3;
    const error = ['failed', 'partial', 'interrupted'].includes(task.status) || !!snapshot.connection_error;
    const moving = !error && ['planning', 'planned', 'building'].some(state => rows.some(row => row.state === state));
    const title = snapshot.connection_error ? 'Tạm dừng · mất kết nối tiến độ' : task.status === 'success' ? (created === rows.length && created ? 'Draft đã được xác nhận' : 'Chờ xác nhận cấu trúc draft') : error ? 'Có hồ sơ chưa hoàn tất' : phase === 2 ? 'Đang đóng gói dự án CapCut' : phase === 1 ? 'Đã chốt kế hoạch cảnh' : phase === 0 ? 'Đang phân tích & lập kế hoạch' : 'Job đã nhận · chờ xử lý';
    const dayNote = task.production_date !== snapshot.selected_date ? `Job ngày ${task.production_date}, khác ngày đang mở. ` : '';
    const detail = dayNote + (snapshot.connection_error ? 'Đang giữ dữ liệu lần gần nhất. Hoạt cảnh dừng cho tới khi kết nối lại.' : task.error || current?.message || (task.status === 'success' ? 'Tạo draft không đồng nghĩa đã duyệt hình hoặc xuất video. Anh vẫn kiểm tra trong CapCut như luồng hiện tại.' : 'Cursor chỉ minh họa bước máy chủ đang báo; không tự tăng phần trăm hoặc tạo thêm tác vụ.'));
    return {phase, title, detail, tone: error ? 'error' : task.status === 'success' && created > 0 && created === rows.length ? 'success' : moving ? 'active' : 'idle', moving, total: rows.length, created, nas, date: task.production_date, item: current?.title || rows[0]?.title || 'Hồ sơ đang dựng', id: task.task_id};
  }

  function describeDemo(seconds) {
    const phase = Math.min(3, Math.max(0, demoEnds.findIndex(end => seconds < end)));
    const complete = seconds >= demoEnds[3];
    return {phase: complete ? 3 : phase, title: ['Đọc nhịp câu & tạo bản thiết kế', 'Các cursor sắp thẻ cảnh', 'Căn nhịp & ghép khung dựng', 'Hoàn tất phần minh họa'][complete ? 3 : phase], detail: 'Minh họa chuyển động cục bộ. Không chạy AI, không dựng video và không tạo hay sửa tệp NAS.', tone: complete ? 'success' : 'active', moving: !complete, total: 0, created: 0, nas: 0, date: '', item: 'Một câu chuyện của Sunny Gems', id: ''};
  }

  const host = document.createElement('section');
  host.className = 'card-3d swarm-preview';
  host.id = 'swarmStudio';
  host.setAttribute('aria-labelledby', 'swarmPreviewTitle');
  host.innerHTML = `
    <header class="swarm-preview-header">
      <div><p class="atelier-eyebrow">Bản mẫu riêng · Swarm Atelier</p><h2 id="swarmPreviewTitle">Một xưởng dựng. Nhiều chuyển động.</h2><p>Nhìn các bước dựng thành hình, trong khi công việc thật vẫn ở đúng luồng của anh.</p></div>
      <a class="atelier-text-action" href="/editor">Về bản đang dùng ↗</a>
    </header>
    <div class="swarm-preview-toolbar">
      <div class="swarm-preview-modes" role="group" aria-label="Nguồn trạng thái"><button type="button" data-swarm-live aria-pressed="true">Job thật</button><button type="button" data-swarm-demo aria-pressed="false">▶ Xem minh họa</button></div>
      <div class="swarm-preview-options"><label>Nhịp hiệu ứng <select data-swarm-speed aria-label="Nhịp hiệu ứng, không đổi tốc độ dựng"><option value="0.75">Chậm</option><option value="1" selected>Vừa</option><option value="1.5">Nhanh</option></select></label><button type="button" data-swarm-pause>Tạm dừng</button></div>
    </div>
    <div class="swarm-preview-board"><canvas aria-hidden="true"></canvas><span class="swarm-preview-stamp" data-swarm-stamp>JOB THẬT · CHỈ ĐỌC TRẠNG THÁI</span><span class="swarm-preview-board-note">Timeline biểu trưng · không phải preview video</span></div>
    <div class="swarm-preview-status" role="status" aria-live="polite" aria-atomic="true"><div><span class="swarm-preview-dot"></span><strong data-swarm-title></strong><p data-swarm-detail></p></div><span data-swarm-counts></span></div>
    <ol class="swarm-preview-phases" aria-label="Các bước minh họa">${phaseNames.map((name, index) => `<li><span>0${index + 1}</span><b>${name}</b><small data-swarm-step-state>Chờ</small></li>`).join('')}</ol>
    <footer class="swarm-preview-footer"><span data-swarm-source></span><span>Cursor phụ là hoạt cảnh, không phải PC hay AI thao tác thật.</span></footer>`;
  const tab = document.getElementById('editorTab4');
  tab.prepend(host);
  switchEditorTab(4);
  const find = selector => host.querySelector(selector);
  const board = find('.swarm-preview-board');
  const canvas = find('canvas');
  const context = canvas.getContext('2d');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const forcedColors = matchMedia('(forced-colors: active)');
  const liveButton = find('[data-swarm-live]');
  const demoButton = find('[data-swarm-demo]');
  const pauseButton = find('[data-swarm-pause]');
  let mode = 'live';
  let model = describeSnapshot(null);
  let liveModel = model;
  let paused = false;
  let visible = false;
  let suspended = false;
  let frame = 0;
  let poll = 0;
  let previous = null;
  let clock = 0;
  let demoClock = 0;
  let settleUntil = 0;
  let speed = 1;
  let width = 0;
  let height = 0;
  let ratio = 1;
  let renderKey = '';
  let pointer = null;
  let boardRect = null;
  const agents = [{name: 'Nhịp', color: '#9acbdf', x: null, y: null}, {name: 'Nguồn', color: '#e7ca96', x: null, y: null}, {name: 'Khung dựng', color: '#a4d2bc', x: null, y: null}];

  function layout() {
    const compact = width < 680;
    const gap = 18;
    return compact ? {
      source: {x: gap, y: 64, w: (width - 3 * gap) / 2, h: 136},
      output: {x: (width + gap) / 2, y: 64, w: (width - 3 * gap) / 2, h: 136},
      timeline: {x: gap, y: 236, w: width - 2 * gap, h: 222}
    } : {
      source: {x: 24, y: 91, w: 164, h: 164},
      output: {x: width - 188, y: 112, w: 164, h: 164},
      timeline: {x: 220, y: 58, w: width - 440, h: 242}
    };
  }

  function stop() {
    if (frame) cancelAnimationFrame(frame);
    frame = 0;
    previous = null;
  }

  function canMove() {
    return !!context && visible && !suspended && !document.hidden && !paused && !reduced.matches && !forcedColors.matches && (model.moving || clock < settleUntil);
  }

  function wake() {
    if (canMove() && !frame) frame = requestAnimationFrame(tick);
  }

  function renderStatus() {
    const nextKey = JSON.stringify([mode, model.phase, model.title, model.detail, model.tone, model.total, model.created, model.nas, model.date, model.id, paused]);
    if (nextKey === renderKey) return;
    renderKey = nextKey;
    host.dataset.mode = mode;
    host.dataset.tone = model.tone;
    find('[data-swarm-title]').textContent = model.title;
    find('[data-swarm-detail]').textContent = model.detail;
    find('[data-swarm-counts]').textContent = mode === 'demo' ? 'Minh họa cục bộ · không tạo tệp' : model.total ? `${model.created}/${model.total} draft đã xác nhận · ${model.nas} trên NAS` : 'Chưa có dữ liệu dựng';
    find('[data-swarm-stamp]').textContent = mode === 'demo' ? 'MINH HỌA · KHÔNG CHẠY DỰNG / GHI NAS' : 'JOB THẬT · CHỈ ĐỌC TRẠNG THÁI';
    find('[data-swarm-source]').textContent = mode === 'demo' ? 'Bản diễn 15,6 giây · dùng dữ liệu biểu trưng.' : `${model.date ? (model.id ? 'Ngày job ' : 'Ngày đang mở ') + model.date + ' · ' : ''}${model.id ? 'Lượt ' + model.id.slice(0, 8) : 'Theo ngày đang mở trong Editor'}`;
    liveButton.setAttribute('aria-pressed', String(mode === 'live'));
    demoButton.setAttribute('aria-pressed', String(mode === 'demo'));
    demoButton.textContent = mode === 'demo' ? '↻ Chạy lại minh họa' : '▶ Xem minh họa';
    pauseButton.disabled = !model.moving || reduced.matches || forcedColors.matches;
    pauseButton.textContent = paused ? 'Tiếp tục' : 'Tạm dừng';
    host.querySelectorAll('.swarm-preview-phases li').forEach((item, index) => {
      const state = index < model.phase ? 'done' : index === model.phase ? (model.tone === 'error' ? 'error' : model.tone === 'success' ? 'done' : 'active') : 'waiting';
      item.dataset.state = state;
      item.querySelector('small').textContent = state === 'done' ? 'Đã tới bước' : state === 'active' ? 'Đang hiển thị' : state === 'error' ? 'Cần xem nhật ký' : 'Chờ';
    });
  }

  function updateModel(next) {
    if (next.phase !== model.phase || next.tone !== model.tone) settleUntil = clock + (next.tone === 'error' || (mode === 'demo' && !next.moving) ? 0 : 1.5);
    model = next;
    renderStatus();
    if (!canMove()) stop();
    draw(0);
    wake();
  }

  function readLive() {
    clearTimeout(poll);
    if (suspended || document.hidden || !visible) return;
    liveModel = describeSnapshot(window.SunnyWorkflow?.previewSnapshot?.());
    if (mode === 'live') updateModel(liveModel);
    poll = setTimeout(readLive, 1000);
  }

  function resize() {
    boardRect = board.getBoundingClientRect();
    width = boardRect.width;
    height = boardRect.height;
    ratio = Math.min(devicePixelRatio || 1, 2);
    canvas.width = Math.max(1, Math.round(width * ratio));
    canvas.height = Math.max(1, Math.round(height * ratio));
    agents.forEach(agent => { agent.x = null; agent.y = null; });
    draw(0);
    wake();
  }

  function tick(now) {
    frame = 0;
    if (!canMove()) { previous = null; return; }
    const dt = previous === null ? 0 : Math.min(40, Math.max(0, now - previous)) / 1000;
    previous = now;
    clock += dt * speed;
    if (mode === 'demo') {
      demoClock += dt * speed;
      const next = describeDemo(demoClock);
      if (next.phase !== model.phase || next.moving !== model.moving) updateModel(next);
    }
    draw(dt);
    wake();
  }

  function box(rect, fill = '#0c213280', stroke = '#acc8d330', radius = 11) {
    context.beginPath();
    context.roundRect(rect.x, rect.y, rect.w, rect.h, radius);
    if (fill) { context.fillStyle = fill; context.fill(); }
    if (stroke) { context.strokeStyle = stroke; context.lineWidth = 1; context.stroke(); }
  }

  function text(value, x, y, color = '#c7dbe4', size = 11, maxWidth = width) {
    context.font = `500 ${size}px "Segoe UI", sans-serif`;
    context.fillStyle = color;
    let label = String(value);
    while (label.length && context.measureText(label).width > maxWidth) label = label.slice(0, -1);
    if (label !== String(value)) label = label.slice(0, -1) + '…';
    context.fillText(label, x, y);
  }

  function pointOnBox(rect, progress) {
    const distance = ((progress % 1 + 1) % 1) * (rect.w + rect.h) * 2;
    if (distance < rect.w) return {x: rect.x + distance, y: rect.y};
    if (distance < rect.w + rect.h) return {x: rect.x + rect.w, y: rect.y + distance - rect.w};
    if (distance < rect.w * 2 + rect.h) return {x: rect.x + rect.w * 2 + rect.h - distance, y: rect.y + rect.h};
    return {x: rect.x, y: rect.y + (rect.w + rect.h) * 2 - distance};
  }

  function curve(start, end, t, bend = 42) {
    const inverse = 1 - t;
    return {x: inverse * inverse * start.x + 2 * inverse * t * ((start.x + end.x) / 2) + t * t * end.x, y: inverse * inverse * start.y + 2 * inverse * t * (Math.min(start.y, end.y) - bend) + t * t * end.y};
  }

  function line(start, end, alpha = 0.2) {
    context.beginPath();
    context.moveTo(start.x, start.y);
    context.quadraticCurveTo((start.x + end.x) / 2, Math.min(start.y, end.y) - 30, end.x, end.y);
    context.strokeStyle = `rgba(174,206,221,${alpha})`;
    context.setLineDash([3, 7]);
    context.stroke();
    context.setLineDash([]);
  }

  function trace(rect, progress, color) {
    const perimeter = (rect.w + rect.h) * 2;
    context.save();
    context.beginPath(); context.roundRect(rect.x, rect.y, rect.w, rect.h, 11);
    context.setLineDash([perimeter]); context.lineDashOffset = perimeter * (1 - progress);
    context.strokeStyle = color + 'b0'; context.shadowColor = color + '60'; context.shadowBlur = 7;
    context.stroke(); context.restore();
  }

  function reveal(phase) {
    if (model.phase > phase) return 1;
    if (model.phase < phase) return 0;
    if (mode !== 'demo') return .72;
    const start = phase ? demoEnds[phase - 1] : 0;
    return Math.max(0, Math.min(1, (demoClock - start) / (demoEnds[phase] - start)));
  }

  function gem(x, y, size, color) {
    context.beginPath();
    context.moveTo(x, y - size);
    context.lineTo(x + size, y - size * .3);
    context.lineTo(x + size * .6, y + size * .55);
    context.lineTo(x, y + size);
    context.lineTo(x - size * .65, y + size * .35);
    context.lineTo(x - size, y - size * .35);
    context.closePath();
    context.fillStyle = color + '24'; context.fill();
    context.strokeStyle = color; context.stroke();
    context.beginPath();
    context.moveTo(x - size, y - size * .35); context.lineTo(x + size, y - size * .3);
    context.moveTo(x, y - size); context.lineTo(x - size * .28, y - size * .32); context.lineTo(x, y + size);
    context.moveTo(x + size * .3, y - size * .32); context.lineTo(x, y + size);
    context.globalAlpha *= .5; context.stroke();
  }

  function drawAgent(agent, destination, index, dt) {
    let {x, y} = destination;
    if (pointer && model.moving) {
      const dx = x - pointer.x, dy = y - pointer.y;
      const distance = Math.hypot(dx, dy);
      if (distance < 65) { const force = (65 - distance) * .65; x += (dx || 1) / Math.max(distance, 1) * force; y += dy / Math.max(distance, 1) * force; }
    }
    x = Math.max(12, Math.min(width - 96, x));
    y = Math.max(44, Math.min(height - 48, y));
    if (agent.x === null) { agent.x = x; agent.y = y; }
    const blend = dt ? 1 - Math.exp(-dt * 9) : canMove() ? 0 : 1;
    agent.x += (x - agent.x) * blend;
    agent.y += (y - agent.y) * blend;
    context.save();
    context.translate(agent.x, agent.y);
    context.shadowColor = agent.color + '45'; context.shadowBlur = 9;
    context.beginPath();
    if (model.phase === 1 && index === 2) {
      context.moveTo(-7, 0); context.lineTo(7, 0); context.moveTo(0, -7); context.lineTo(0, 7);
      context.strokeStyle = '#061523'; context.lineWidth = 4; context.stroke(); context.strokeStyle = agent.color; context.lineWidth = 1.5; context.stroke();
    } else {
      context.moveTo(0, 0); context.lineTo(1, 18); context.lineTo(6, 13); context.lineTo(10, 22); context.lineTo(14, 20); context.lineTo(10, 12); context.lineTo(19, 12); context.closePath();
      context.fillStyle = agent.color; context.fill(); context.strokeStyle = '#061523'; context.lineWidth = 2; context.stroke();
    }
    context.shadowBlur = 0;
    box({x: 13, y: 24, w: index === 2 ? 76 : 54, h: 23}, '#0a2031ed', agent.color + '70', 6);
    text(agent.name, 20, 39, agent.color, 10);
    if (model.moving && Math.sin(clock * 4 + index * 2) > .85) {
      context.beginPath(); context.arc(0, 0, 6 + (Math.sin(clock * 4 + index * 2) - .85) * 25, 0, Math.PI * 2); context.strokeStyle = agent.color + '50'; context.lineWidth = 1; context.stroke();
    }
    context.restore();
  }

  function draw(dt = 0) {
    if (!context || !width || !height || forcedColors.matches) return;
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.clearRect(0, 0, width, height);
    context.lineWidth = 1;
    const {source, timeline, output} = layout();
    const compact = width < 680;
    const start = {x: source.x + source.w, y: source.y + source.h * .65};
    const end = {x: timeline.x + 8, y: timeline.y + 78};
    line(start, end);
    line({x: timeline.x + timeline.w - 10, y: timeline.y + timeline.h / 2}, {x: output.x + 12, y: output.y + 60});
    box(source, '#0b2435b3', '#9acbdf40');
    text('KỊCH BẢN / VOICE', source.x + 13, source.y + 24, '#95bdce', 9, source.w - 24);
    text(model.item, source.x + 13, source.y + 48, '#d8e5ec', 12, source.w - 26);
    for (let i = 0; i < 3; i++) box({x: source.x + 13, y: source.y + 64 + i * 8, w: (source.w - 30) * [1, .87, .58][i], h: 2}, '#b3c9d54a', null, 1);
    for (let i = 0; i < 24; i++) {
      const h = 4 + Math.abs(Math.sin(i * .8 + (model.phase === 0 && model.moving ? clock * .7 : 0))) * 18;
      box({x: source.x + 13 + i * (source.w - 28) / 24, y: source.y + source.h - 32 - h / 2, w: 2, h}, '#9acbdf80', null, 1);
    }
    box(timeline, '#0d2537c9', model.tone === 'error' ? '#d8a3aa70' : '#e7ca965e');
    text('KHUNG DỰNG', timeline.x + 14, timeline.y + 24, '#e7ca96', 10);
    text('SƠ ĐỒ', timeline.x + timeline.w - 49, timeline.y + 24, '#96b5c5', 8);
    const cardWidth = (timeline.w - 40) / 5;
    const cardY = timeline.y + 51;
    const cardHeight = compact ? 70 : 77;
    const progress = reveal(1);
    for (let i = 0; i < 5; i++) {
      const arrival = Math.max(0, Math.min(1, progress * 1.7 - i * .16));
      const destination = {x: timeline.x + 14 + i * (cardWidth + 3), y: cardY};
      const point = curve({x: source.x + source.w / 2 - cardWidth / 2, y: source.y + 44}, destination, arrival, 55);
      const position = arrival ? point : destination;
      context.save();
      context.globalAlpha = .14 + arrival * .86;
      box({x: position.x, y: position.y, w: cardWidth, h: cardHeight}, ['#153b50', '#3b3a31', '#1d4145', '#31364a', '#3c343d'][i], '#d6d3be55', 7);
      gem(position.x + cardWidth / 2, position.y + 28, Math.min(12, cardWidth * .3), ['#9acbdf', '#e7ca96', '#a4d2bc', '#b5bddf', '#d5b3b7'][i]);
      context.globalAlpha = .32 + arrival * .68;
      text(String(i + 1).padStart(2, '0'), position.x + 7, position.y + cardHeight - 11, '#c7d9e2', 9, cardWidth - 10);
      context.restore();
    }
    const audioY = timeline.y + (compact ? 139 : 149);
    context.save();
    context.globalAlpha = .35 + reveal(2) * .65;
    box({x: timeline.x + 14, y: audioY, w: timeline.w - 28, h: 27}, '#1c414459', '#a4d2bc42', 5);
    for (let i = 0; i < 42; i++) {
      const bar = 3 + Math.abs(Math.sin(i * 1.1) * Math.cos(i * .4)) * 15;
      context.fillStyle = '#a4d2bc80'; context.fillRect(timeline.x + 20 + i * (timeline.w - 40) / 42, audioY + 13 - bar / 2, 2, bar);
    }
    const subtitle = 'Phụ đề theo kịch bản';
    text(subtitle.slice(0, mode === 'demo' ? Math.ceil(subtitle.length * reveal(2)) : subtitle.length), timeline.x + 20, audioY + 50, '#d9c59f', 10, timeline.w - 40);
    context.restore();
    box(output, '#0b2435aa', model.phase >= 3 ? '#a4d2bc70' : '#a4d2bc28');
    const documentX = output.x + output.w / 2 - 24;
    const documentY = output.y + 26;
    context.save(); context.globalAlpha = .3 + reveal(3) * .7;
    box({x: documentX + 6, y: documentY - 4, w: 43, h: 52}, '#0e2b3c', '#a4d2bc45', 6);
    box({x: documentX, y: documentY, w: 43, h: 52}, '#173c42', '#b2d7c4b0', 6);
    text('DRAFT', documentX + 5, documentY + 30, '#baddca', 9);
    context.restore();
    text(mode === 'demo' ? 'Gói minh họa' : model.created ? `${model.created} draft xác nhận` : 'Chưa có draft mới', output.x + 12, output.y + output.h - 35, '#c0d6dc', 11, output.w - 24);
    text(mode === 'demo' ? 'Không ghi NAS' : model.total ? `${model.nas} bản trên NAS` : 'Theo job đang mở', output.x + 12, output.y + output.h - 17, '#93b6ad', 10, output.w - 24);
    const active = Math.max(0, model.phase);
    const selected = Math.min(4, Math.floor((mode === 'demo' ? reveal(1) : (clock * .16) % 1) * 5));
    const selection = {x: timeline.x + 14 + selected * (cardWidth + 3), y: cardY, w: cardWidth, h: cardHeight};
    if (model.phase === 0 && model.moving) [source, timeline, output].forEach((rect, index) => trace(rect, (clock * .13 + index * .29) % 1, agents[index].color));
    if (model.phase === 1) {
      context.save();
      box(selection, null, '#a4d2bcac', 7);
      for (const dx of [0, selection.w]) for (const dy of [0, selection.h]) box({x: selection.x + dx - 2, y: selection.y + dy - 2, w: 4, h: 4}, '#c5e6d6', '#102c3b', 1);
      const badgeX = Math.min(timeline.x + timeline.w - 86, selection.x);
      box({x: badgeX, y: selection.y - 22, w: 78, h: 18}, '#102d3f', '#a4d2bc40', 4);
      text(`${Math.round(cardWidth)} × ${cardHeight}`, badgeX + 7, selection.y - 9, '#b7dfcc', 9);
      context.restore();
    }
    const scan = timeline.x + 16 + (timeline.w - 32) * (mode === 'demo' ? reveal(2) : (Math.sin(clock * .65) + 1) / 2);
    if (model.phase === 2) {
      context.save(); context.beginPath(); context.moveTo(scan, timeline.y + 37); context.lineTo(scan, audioY + 56); context.strokeStyle = '#9acbdf8c'; context.setLineDash([3, 4]); context.stroke();
      context.beginPath(); context.arc(scan, timeline.y + 37, 3, 0, Math.PI * 2); context.fillStyle = '#9acbdf'; context.fill(); context.restore();
    }
    agents.forEach((agent, index) => {
      const t = ((clock * .13 + index * .29) % 1 + 1) % 1;
      let destination;
      if (active === 0) destination = pointOnBox(index === 0 ? source : index === 1 ? timeline : output, t);
      else if (active === 1) destination = index === 2 ? {x: selection.x + selection.w, y: selection.y + selection.h} : curve({x: source.x + 25, y: source.y + 35 + index * 15}, {x: timeline.x + 20 + (index * 2) * (cardWidth + 3), y: cardY + 12}, (1 - Math.cos(t * Math.PI * 2)) / 2, 45);
      else if (active === 2) destination = {x: index === 0 ? scan : timeline.x + 16 + (timeline.w - 100) * (.5 + Math.sin(clock * .8 + index * 2) * .45), y: timeline.y + [42, 132, 190][index]};
      else destination = {x: (compact ? timeline.x + 20 : output.x - 55) + index * (compact ? (timeline.w - 90) / 3 : 44), y: compact ? timeline.y + timeline.h - 13 : output.y + output.h + 14 + index % 2 * 12};
      drawAgent(agent, destination, index, dt);
    });
  }

  liveButton.addEventListener('click', () => { mode = 'live'; paused = false; updateModel(liveModel); });
  demoButton.addEventListener('click', () => { mode = 'demo'; demoClock = reduced.matches || forcedColors.matches ? demoEnds[3] : 0; paused = false; updateModel(describeDemo(demoClock)); });
  pauseButton.addEventListener('click', () => { paused = !paused; renderStatus(); if (paused) stop(); else wake(); });
  find('[data-swarm-speed]').addEventListener('change', event => { speed = Number(event.target.value); });
  board.addEventListener('pointermove', event => {
    if (event.pointerType !== 'mouse') return;
    boardRect = board.getBoundingClientRect();
    pointer = {x: event.clientX - boardRect.left, y: event.clientY - boardRect.top};
  }, {passive: true});
  board.addEventListener('pointerleave', () => { pointer = null; }, {passive: true});
  new ResizeObserver(resize).observe(board);
  new IntersectionObserver(entries => { visible = entries[0].isIntersecting; if (!visible) { stop(); clearTimeout(poll); } else { resize(); readLive(); wake(); } }, {threshold: 0.05}).observe(board);
  function syncVisibility() {
    stop();
    clearTimeout(poll);
    if (!document.hidden && !suspended) { readLive(); renderKey = ''; renderStatus(); draw(0); wake(); }
  }
  reduced.addEventListener('change', syncVisibility);
  forcedColors.addEventListener('change', syncVisibility);
  document.addEventListener('visibilitychange', syncVisibility);
  window.addEventListener('pagehide', () => { suspended = true; stop(); clearTimeout(poll); });
  window.addEventListener('pageshow', () => { suspended = false; syncVisibility(); });
  window.addEventListener('scroll', () => { boardRect = null; }, {passive: true});
  renderStatus();
  resize();
  readLive();
  host.scrollIntoView({block: 'start', behavior: 'instant'});
})();
