(() => {
  'use strict';
  const M = window.SunnyPreviewModel, renderer = window.SunnyPreviewCanvas;
  const $ = id => document.getElementById(id);
  const panel = $('stgPresentationPreview'), canvas = $('stgPreviewCanvas');
  if (!panel || !canvas || !M || !renderer) return;
  const shell = panel.closest('.settings-shell-3d');
  const state = {selected: 'title', background: 'dark', sample: {title: null, captions: 'Mỗi viên đá là một câu chuyện. Sunny Gems gửi trao vẻ đẹp dịu dàng.'}, captionIndex: 0, images: new Map(), fonts: new Map(), bounds: [], logoUrl: '', logoHash: '', frame: 0, drag: null, draft: null, initial: {}, localImage: null, localRequest: 0, lastTitle: ''};
  const fallbackPresentation = defaultPresentationObj();
  const presentation = () => STG.draft?.automation?.presentation || fallbackPresentation;
  const layoutState = {key:'', value:null, pending:'', timer:0, request:null, error:''};
  const active = () => !panel.hidden && !document.hidden && $('settingsModalOverlay').classList.contains('open');
  const target = () => state.selected === 'logo' ? presentation()?.logo : presentation()?.[state.selected]?.appearance;
  const setText = (id, text) => { if ($(id).textContent !== text) $(id).textContent = text; };

  function refresh() {
    if (active() && !state.frame) state.frame = requestAnimationFrame(() => { state.frame = 0; draw(); });
  }

  function textLayout(pr) {
    const products = [...new Set((currentLiveState?.taxonomy?.products || []).flatMap(row => [row.name, ...(row.aliases || [])]).filter(name => typeof name === 'string' && name.trim()))];
    const input = {text:state.sample.captions, title:state.sample.title ?? (pr.title.text || 'Sunny Gems\nVẻ đẹp từ thiên nhiên'), products,
      settings:{max_words:pr.captions.max_words, max_characters:pr.captions.max_characters, first_line_words:Math.min(pr.captions.first_line_words ?? 4,4)}, title_case:pr.product_title_case !== false};
    const key = JSON.stringify(input);
    if (layoutState.pending && layoutState.pending !== key) {
      clearTimeout(layoutState.timer); layoutState.request?.abort(); layoutState.pending = '';
    }
    if (layoutState.key !== key && layoutState.pending !== key) {
      clearTimeout(layoutState.timer); layoutState.request?.abort();
      layoutState.pending = key; layoutState.error = '';
      layoutState.timer = setTimeout(async () => {
        const request = new AbortController(); layoutState.request = request;
        let timedOut = false;
        const timeout = setTimeout(() => { timedOut = true; request.abort(); }, 8000);
        try {
          const response = await fetch('/api/editor/presentation/text-layout', {method:'POST', headers:{'Content-Type':'application/json'}, body:key, signal:request.signal});
          const data = await response.json();
          if (!response.ok || !data.ok) throw new Error(data.error || 'Lỗi bố cục');
          if (layoutState.pending !== key || request.signal.aborted) return;
          layoutState.value = data; layoutState.key = key; layoutState.pending = ''; refresh();
        } catch (error) {
          if ((!timedOut && request.signal.aborted) || layoutState.pending !== key) return;
          layoutState.key = key; layoutState.value = null; layoutState.pending = '';
          layoutState.error = 'Chưa lấy được bố cục dùng chung với draft; đang hiển thị chữ mẫu chưa chia dòng. Đóng/mở khung để thử lại.'; refresh();
        } finally {
          clearTimeout(timeout);
        }
      }, 150);
    }
    return layoutState.key === key && layoutState.value ? layoutState.value : {title:input.title, rows:[input.text], warnings:[]};
  }

  function readImage(url) {
    if (!url || !url.startsWith('/api/editor/presentation/image?token=')) return null;
    if (state.images.has(url)) return state.images.get(url);
    const entry = {image: null, status: 'loading'}, image = new Image();
    state.images.set(url, entry);
    while (state.images.size > 32) state.images.delete(state.images.keys().next().value);
    image.onload = () => { entry.image = image; entry.status = 'ready'; refresh(); };
    image.onerror = () => { entry.status = 'error'; refresh(); };
    image.src = url;
    return entry;
  }

  function readFont(kind) {
    const rid = presentation()?.[kind]?.appearance?.font_resource_id || '';
    if (!rid) return {family: 'Arial', status: 'Arial mô phỏng · font mặc định của CapCut có thể khác'};
    if (state.fonts.has(rid)) return state.fonts.get(rid);
    const option = (STG.serverData?.fonts || []).find(row => row.resource_id === rid);
    const entry = {family: 'Arial', status: `Chưa có font ${option?.name || rid} · đang dùng Arial`};
    state.fonts.set(rid, entry);
    if (!option || !/^\d+$/.test(rid) || typeof FontFace !== 'function') return entry;
    const family = `SunnyPreview_${rid}`;
    const name = option.name.replace(/["\\\n\r]/g, '');
    entry.status = `Đang nạp font ${option.name}…`;
    (async () => {
      for (const [source, label] of [[`url("/api/editor/presentation/font?resource_id=${rid}")`, 'cache CapCut'], [`local("${name}")`, 'PC này']]) {
        try {
          const font = await new FontFace(family, source).load();
          if (state.fonts.get(rid) !== entry) return;
          document.fonts.add(font); entry.family = family; entry.font = font; entry.status = `${option.name} · font từ ${label}`; refresh(); return;
        } catch {}
      }
      entry.status = `Thiếu tài nguyên ${option.name} · đang xem bằng Arial`;
      refresh();
    })();
    while (state.fonts.size > 24) {
      const key = state.fonts.keys().next().value, old = state.fonts.get(key);
      if (old.font) document.fonts.delete(old.font);
      state.fonts.delete(key);
    }
    return entry;
  }

  function backgrounds() {
    const select = $('stgPreviewBackground'), value = state.background;
    const items = currentLiveState?.metadata_index?.items || [];
    const signature = items.map(row => row.asset_id + row.preview_url).join('|') + Boolean(state.localImage);
    if (select.dataset.signature === signature) return;
    select.dataset.signature = signature;
    select.replaceChildren();
    for (const [key, label] of [['dark', 'Nền tối'], ['light', 'Nền sáng'], ...(state.localImage ? [['local', 'Ảnh từ máy · chỉ xem thử']] : [])]) select.add(new Option(label, key));
    const seen = new Set();
    for (const row of items) {
      if (!row.preview_url || seen.has(row.asset_id)) continue;
      seen.add(row.asset_id); select.add(new Option(`B-roll · ${row.file_name}`, 'broll:' + row.asset_id));
    }
    state.background = Array.from(select.options).some(option => option.value === value) ? value : 'dark';
    select.value = state.background;
  }

  function draw() {
    if (!active() || !presentation()) return;
    const pr = presentation(), selected = pr[state.selected], position = target();
    for (const control of panel.querySelectorAll('#stgPreviewX, #stgPreviewY, [data-preview-align]')) control.disabled = !STG.draft?.automation?.presentation;
    if (state.lastTitle !== pr.title.text) { state.lastTitle = pr.title.text; state.sample.title = null; }
    const sharedLayout = textLayout(pr), captions = sharedLayout.rows;
    state.captionIndex = Math.min(state.captionIndex, captions.length - 1);
    const text = {title: sharedLayout.title, captions: captions[state.captionIndex]};
    if (document.activeElement !== $('stgPreviewSample')) $('stgPreviewSample').value = state.selected === 'logo' ? '' : state.selected === 'captions' ? state.sample.captions : state.sample.title ?? (pr.title.text || 'Sunny Gems\nVẻ đẹp từ thiên nhiên');
    $('stgPreviewSample').disabled = state.selected === 'logo';
    $('stgPreviewSample').maxLength = state.selected === 'title' ? 500 : 2000;
    $('stgPreviewCaptionControls').hidden = state.selected !== 'captions';
    setText('stgPreviewCaptionIndex', `${state.captionIndex + 1}/${captions.length}`);
    $('stgPreviewPrevious').disabled = state.captionIndex === 0;
    $('stgPreviewNext').disabled = state.captionIndex >= captions.length - 1;
    for (const [id, key] of [['stgPreviewX', 'x_percent'], ['stgPreviewY', 'y_percent']]) if (document.activeElement !== $(id)) $(id).value = M.number(position?.[key]);
    if (STG.presSubTab === state.selected) for (const control of $('stgPane_presentation').querySelectorAll('[data-preview-color]')) {
      const value = control.dataset.previewColor.split('.').reduce((object, key) => object?.[key], position);
      if (document.activeElement !== control && /^#[a-f\d]{6}$/i.test(value || '')) control.value = value;
    }
    const titleFont = readFont('title'), captionFont = readFont('captions');
    const settingsLogo = STG.serverData?.configuration?.automation?.presentation?.logo;
    if (pr.logo.sha256 && pr.logo.sha256 === settingsLogo?.sha256 && state.logoHash !== pr.logo.sha256) { state.logoHash = pr.logo.sha256; state.logoUrl = STG.serverData.logo_preview_url || ''; }
    const logo = pr.logo.sha256 === state.logoHash ? readImage(state.logoUrl) : null;
    const row = state.background.startsWith('broll:') ? (currentLiveState?.metadata_index?.items || []).find(item => 'broll:' + item.asset_id === state.background) : null;
    const background = row ? readImage(row.preview_url) : null;
    const result = renderer.paint(canvas, {presentation: pr, selected: state.selected, all: $('stgPreviewAll').checked, guides: $('stgPreviewGuides').checked, text,
      families: {title: titleFont.family, captions: captionFont.family}, background: state.background, image: state.background === 'local' ? state.localImage : background?.image, logo: logo?.image});
    state.bounds = result.bounds;
    const warnings = [...result.warnings];
    warnings.push(...sharedLayout.warnings);
    if (layoutState.pending) warnings.push('Đang cập nhật bố cục chữ từ bộ chia phụ đề của draft…');
    if (layoutState.error) warnings.push(layoutState.error);
    if (position?.shadow) warnings.push('Bóng chữ dùng cùng 4 tham số; độ nhòe trên web là mô phỏng, cần kiểm tra hình cuối trong CapCut.');
    if (state.selected === 'logo' && !logo?.image) warnings.push(logo?.status === 'loading' ? 'Đang nạp ảnh logo…' : 'Chưa có ảnh logo xem trước. Chọn ảnh và xác minh trong cấu hình.');
    if (state.selected !== 'logo' && !/^#[a-f\d]{6}$/i.test(position.color || '')) warnings.push('Mã màu chưa đủ 6 ký tự HEX; preview tạm dùng trắng.');
    if (STG.presSubTab === 'stickers') warnings.push('Sticker được hiển thị bằng tài nguyên native trong CapCut; khung này xem bố cục chữ và logo.');
    if (position?.animations?.enabled) warnings.push('Hoạt ảnh đã chọn sẽ áp dụng khi dựng; preview hiện là bố cục tĩnh.');
    if (state.selected === 'captions') warnings.push('Tối đa 2 hàng × 4 từ; điểm ngắt và tên sản phẩm dùng chung bộ xử lý với draft. Thời gian mẫu là minh họa; nhóm phụ đề thật còn phụ thuộc mốc audio.');
    setText('stgPreviewLayerStatus', selected?.enabled ? (STG.dirty ? 'Lớp đang bật · có thay đổi chưa lưu' : 'Lớp đang bật · cấu hình đã lưu') : 'Đang xem thử lớp TẮT · bật lớp trong cấu hình để đưa vào bản dựng');
    setText('stgPreviewFontStatus', state.selected === 'logo' ? 'Logo giữ tỷ lệ ảnh gốc; kích thước và vị trí theo bản nháp.' : (state.selected === 'title' ? titleFont.status : captionFont.status));
    setText('stgPreviewWarnings', warnings.join(' '));
    setText('stgPreviewAssetStatus', background?.status === 'loading' ? 'Đang lấy một khung hình B-roll gốc…' : background?.status === 'error' ? 'Chưa đọc được ảnh B-roll. Chọn nền khác hoặc tải lại dữ liệu Editor.' : state.background === 'local' ? 'Ảnh chỉ nằm trong trình duyệt, không tải lên hoặc thay nguồn dựng.' : row ? 'Ảnh B-roll gốc · chưa áp bộ lọc/phơi sáng.' : '');
  }

  function updatePosition(x, y) {
    const layer = target();
    if (!layer || !STG.draft?.automation?.presentation) return;
    layer.x_percent = Math.round(M.clamp(x, -100, 100) * 10) / 10;
    layer.y_percent = Math.round(M.clamp(y, -100, 100) * 10) / 10;
    if (STG.presSubTab === state.selected) for (const control of $('stgPane_presentation').querySelectorAll('[data-preview-position]')) control.value = layer[control.dataset.previewPosition];
    markSettingsDirty();
  }

  function selectLayer(kind) {
    if (!['title', 'captions', 'logo'].includes(kind)) return;
    state.selected = kind; STG.presSubTab = kind;
    if (STG.activeTab === 'presentation') renderStgPresentation();
    else switchSettingsTab('presentation');
  }

  function sync() {
    const visible = $('settingsModalOverlay').classList.contains('open') && Boolean(STG.draft);
    panel.hidden = !visible; shell.classList.toggle('has-presentation-preview', visible);
    if (!visible) { pause(); return; }
    if (state.draft !== STG.draft) {
      state.draft = STG.draft;
      for (const [url, entry] of state.images) if (entry.status === 'error') state.images.delete(url);
      state.initial = Object.fromEntries(['title', 'captions', 'logo'].map(kind => { const layer = kind === 'logo' ? presentation().logo : presentation()[kind].appearance; return [kind, {x: layer.x_percent, y: layer.y_percent}]; }));
    }
    if (['title', 'captions', 'logo'].includes(STG.presSubTab)) state.selected = STG.presSubTab;
    $('stgPreviewLayer').value = state.selected;
    backgrounds(); refresh();
  }

  function pause() {
    clearTimeout(layoutState.timer); layoutState.request?.abort(); layoutState.pending = '';
    if (layoutState.error) { layoutState.key = ''; layoutState.error = ''; }
    if (state.frame) cancelAnimationFrame(state.frame);
    state.frame = 0;
    if (state.drag && canvas.hasPointerCapture(state.drag.id)) canvas.releasePointerCapture(state.drag.id);
    state.drag = null;
    shell.classList.remove('preview-expanded');
    $('stgPreviewExpand').textContent = 'Phóng lớn'; $('stgPreviewExpand').setAttribute('aria-expanded', 'false');
  }

  const pointer = event => { const rect = canvas.getBoundingClientRect(); return {x: (event.clientX - rect.left) * M.WIDTH / rect.width, y: (event.clientY - rect.top) * M.HEIGHT / rect.height}; };
  canvas.addEventListener('pointerdown', event => {
    if (event.button !== 0 || !active()) return;
    const point = pointer(event), hit = renderer.hitTest(state.bounds, point);
    if (!hit) return;
    selectLayer(hit.kind);
    const layer = target(), center = M.point(layer.x_percent, layer.y_percent);
    state.drag = {id: event.pointerId, x: point.x - center.x, y: point.y - center.y};
    canvas.setPointerCapture(event.pointerId); canvas.focus(); event.preventDefault();
  });
  canvas.addEventListener('pointermove', event => {
    if (!state.drag || state.drag.id !== event.pointerId) return;
    const point = pointer(event);
    let x = point.x - state.drag.x, y = point.y - state.drag.y;
    if ($('stgPreviewGuides').checked) { if (Math.abs(x - M.WIDTH / 2) < 12) x = M.WIDTH / 2; if (Math.abs(y - M.HEIGHT / 2) < 12) y = M.HEIGHT / 2; }
    const value = M.position(x, y); updatePosition(value.x_percent, value.y_percent);
  });
  for (const event of ['pointerup', 'pointercancel', 'lostpointercapture']) canvas.addEventListener(event, () => { state.drag = null; });
  canvas.addEventListener('keydown', event => {
    const layer = target(), step = event.shiftKey ? 5 : 1;
    const moves = {ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, step], ArrowDown: [0, -step]};
    if (!moves[event.key] || !layer) return;
    event.preventDefault(); updatePosition(M.number(layer.x_percent) + moves[event.key][0], M.number(layer.y_percent) + moves[event.key][1]);
  });
  $('stgPreviewLayer').addEventListener('change', event => selectLayer(event.target.value));
  for (const id of ['stgPreviewAll', 'stgPreviewGuides']) $(id).addEventListener('change', refresh);
  for (const id of ['stgPreviewX', 'stgPreviewY']) $(id).addEventListener('input', () => {
    if ($(id).value !== '' && $(id).validity.valid) updatePosition($('stgPreviewX').value, $('stgPreviewY').value);
  });
  for (const button of panel.querySelectorAll('[data-preview-align]')) button.addEventListener('click', () => {
    const layer = target(), mode = button.dataset.previewAlign;
    if (!layer) return;
    if (mode === 'reset') { const initial = state.initial[state.selected]; updatePosition(initial?.x ?? 0, initial?.y ?? 0); return; }
    updatePosition(['horizontal', 'middle'].includes(mode) ? 0 : layer.x_percent, ({top: 35, middle: 0, bottom: -35, vertical: 0})[mode] ?? layer.y_percent);
  });
  $('stgPreviewSample').addEventListener('input', event => { state.sample[state.selected] = event.target.value; state.captionIndex = 0; refresh(); });
  $('stgPreviewPrevious').addEventListener('click', () => { state.captionIndex = Math.max(0, state.captionIndex - 1); refresh(); });
  $('stgPreviewNext').addEventListener('click', () => { state.captionIndex++; refresh(); });
  $('stgPreviewBackground').addEventListener('change', event => { state.background = event.target.value; refresh(); });
  $('stgPreviewExpand').addEventListener('click', () => { const expanded = shell.classList.toggle('preview-expanded'); $('stgPreviewExpand').textContent = expanded ? 'Thu nhỏ' : 'Phóng lớn'; $('stgPreviewExpand').setAttribute('aria-expanded', String(expanded)); refresh(); });
  $('stgPreviewPickImage').addEventListener('click', () => $('stgPreviewImageFile').click());
  $('stgPreviewClearImage').addEventListener('click', () => { state.localRequest++; state.localImage = null; state.background = 'dark'; backgrounds(); refresh(); });
  $('stgPreviewImageFile').addEventListener('change', event => {
    const file = event.target.files?.[0], request = ++state.localRequest;
    event.target.value = '';
    if (!file) return;
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type) || file.size > 20 * 1024 ** 2) { showToast('Chọn ảnh PNG/JPG/WEBP không quá 20 MB để xem thử.'); return; }
    const url = URL.createObjectURL(file), image = new Image();
    image.onload = () => { URL.revokeObjectURL(url); if (request !== state.localRequest) return; state.localImage = image; state.background = 'local'; backgrounds(); refresh(); };
    image.onerror = () => { URL.revokeObjectURL(url); if (request === state.localRequest) showToast('Ảnh chưa đọc được, hãy chọn tệp khác.'); };
    image.src = url;
  });
  document.addEventListener('visibilitychange', () => { if (document.hidden) pause(); else refresh(); });
  window.addEventListener('pagehide', pause);
  window.SunnyPresentationPreview = Object.freeze({sync, refresh, pause, setLogo(url, hash) { state.logoUrl = url || ''; state.logoHash = hash; refresh(); }, searchFonts(input, kind) {
    const cursor = input.selectionStart;
    STG.fontSearch[kind] = input.value; renderStgPresentation();
    const replacement = $('stgPane_presentation').querySelector('[data-preview-font-search]');
    replacement?.focus(); replacement?.setSelectionRange(cursor, cursor);
  }});
})();
