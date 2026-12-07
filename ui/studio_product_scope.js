(() => {
  'use strict';
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const $ = id => document.getElementById(id);
  const names = {color:'Màu',quality:'Hạng',size:'Bản vòng',clarity:'Độ trong',condition:'Tình trạng'};
  let state = null, editing = null, busy = false, opener = null;
  const dialog = document.createElement('dialog');
  dialog.id = 'productScopeDialog';
  dialog.className = 'scope-dialog';
  dialog.setAttribute('aria-labelledby', 'scopeDialogTitle');
  document.body.append(dialog);

  function skuName(id) { return (state?.skus || []).find(s => s.sku_id === id)?.name || id; }
  function skuOptions(selected = '') { return '<option value="">Chọn sản phẩm</option>' + (state?.skus || []).map(s => `<option value="${esc(s.sku_id)}" ${selected === s.sku_id ? 'selected' : ''}>${esc(s.sku_id)} · ${esc(s.name)}</option>`).join(''); }
  function skuChecks(selected = [], cls = 'scope-allowed') { return `<div class="scope-options">${(state?.skus || []).map(s => `<label class="scope-check"><input type="checkbox" class="${cls}" value="${esc(s.sku_id)}" ${selected.includes(s.sku_id) ? 'checked' : ''}>${esc(s.sku_id)} · ${esc(s.name)}</label>`).join('')}</div>`; }
  function checked(root, selector) { return [...root.querySelectorAll(selector + ':checked')].map(e => e.value); }
  function list(value) { return value.split('|').map(v => v.trim()).filter(Boolean); }
  function button(label, action, value = '') { return `<button type="button" data-scope-${action}="${esc(value)}">${label}</button>`; }

  function attrsHTML(required = {}, preferred = {}, source = false) {
    const row = (key = 'size', values = [], required = false) => `<div class="scope-attr"><label>Thuộc tính<select data-attr-key>${Object.entries({...names, [key]:names[key] || key}).map(([k,n]) => `<option value="${esc(k)}" ${k === key ? 'selected' : ''}>${esc(n)}</option>`).join('')}</select></label><label>Giá trị, ngăn bằng |<input data-attr-values value="${esc(values.join(' | '))}" placeholder="Bản to | Bản vừa"></label><label>Mức yêu cầu<select data-attr-level><option value="prefer" ${required ? '' : 'selected'}>Ưu tiên</option><option value="require" ${required ? 'selected' : ''}>Bắt buộc</option></select></label>${button('Bỏ','remove')}</div>`;
    return `<div data-attrs>${Object.entries(required).map(([k,v]) => row(k,v,true)).join('')}${Object.entries(preferred).map(([k,v]) => row(k,v,false)).join('')}</div>${button('+ Thuộc tính','add-attr')}<small class="scope-hint">${source ? "Mỗi thuộc tính chỉ ghi một giá trị thực tế; phần chưa chắc chắn để trống." : "Các giá trị cùng thuộc tính là HOẶC; các thuộc tính khác nhau là VÀ. Chỉ Bắt buộc mới loại video. Mô tả đầm tay nên để ưu tiên hoặc hành động."}</small>`;
  }
  function parseAttrs(root) {
    const result = {required:{},preferred:{}};
    [...root.querySelector('[data-attrs]').children].forEach(row => {
      const key = row.querySelector('[data-attr-key]').value;
      const values = list(row.querySelector('[data-attr-values]').value);
      if (!values.length) throw new Error('Điền giá trị thuộc tính hoặc bỏ dòng trống.');
      const group = row.querySelector('[data-attr-level]').value === 'require' ? result.required : result.preferred;
      if (group[key]) throw new Error('Gộp các giá trị cùng thuộc tính vào một dòng, ngăn bằng |.');
      group[key] = values;
    });
    return result;
  }
  function ruleHTML(rule = {}) {
    return `<section class="scope-rule"><div class="scope-toolbar"><h3>Quy tắc cho một đoạn lời</h3>${button('Bỏ đoạn','remove')}</div><label>Trích nguyên văn từ kịch bản<textarea data-rule-quote>${esc(rule.quote || '')}</textarea></label><div class="scope-grid"><label>Lần xuất hiện của câu<input type="number" data-rule-occurrence min="1" max="100" value="${rule.occurrence || 1}"></label><label>Vai trò<select data-rule-kind>${[['product','Sản phẩm trong cảnh'],['comparison','Cảnh so sánh'],['neutral','Cảnh trung tính'],['metaphor','Ẩn dụ · giữ sản phẩm chính'],['negated','Phủ định · giữ sản phẩm chính']].map(([v,n]) => `<option value="${v}" ${rule.kind === v ? 'selected' : ''}>${n}</option>`).join('')}</select></label></div><small class="scope-hint">Chỉ cảnh sản phẩm/so sánh được đổi mã theo lựa chọn dưới. Ẩn dụ/phủ định không tự đổi mã. Đoạn phải nằm trong danh sách sản phẩm của bài.</small>${skuChecks(rule.sku_ids || [], 'scope-rule-sku')}<label>Hành động mong muốn<input data-rule-action value="${esc(rule.action || '')}" placeholder="đeo tay, xoay vòng, mở hộp…"></label><label class="scope-check"><input type="checkbox" data-rule-action-required ${rule.require_action ? 'checked' : ''}>Bắt buộc hành động đã được xác nhận trên video (thiếu sẽ dùng khung chờ)</label><details><summary>Thuộc tính riêng của đoạn</summary>${attrsHTML(rule.required_attributes || {}, rule.preferred_attributes || {})}</details></section>`;
  }
  function segmentHTML(segment = {}) {
    const attrs = segment.attributes || {};
    return `<section class="scope-segment"><div class="scope-toolbar"><h3>Nhãn theo đoạn video</h3>${button('Bỏ đoạn','remove')}</div><div class="scope-grid"><label>Từ giây<input type="number" data-seg-start min="0" step="0.001" value="${(segment.start_us || 0) / 1e6}"></label><label>Đến giây<input type="number" data-seg-end min="0.001" step="0.001" value="${segment.end_us ? segment.end_us / 1e6 : ''}"></label></div>${skuChecks(segment.sku_ids || [], 'scope-seg-sku')}<label class="scope-check"><input type="checkbox" data-seg-neutral ${segment.neutral ? 'checked' : ''}>Cảnh trung tính, không nhìn thấy sản phẩm nào</label><label>Hành động đã xem và xác nhận, ngăn bằng |<input data-seg-actions value="${esc((segment.actions || []).join(' | '))}" placeholder="đeo tay | xoay vòng"></label>${attrsHTML(Object.fromEntries(Object.entries(attrs).map(([k,v]) => [k,[v]])), {}, true)}</section>`;
  }

  function shell(title, body, saveLabel) {
    opener = document.activeElement;
    dialog.innerHTML = `<div class="scope-toolbar"><h2 id="scopeDialogTitle">${esc(title)}</h2>${button('Đóng','close')}</div><div id="scopeDialogBody">${body}</div><div class="scope-footer"><p id="scopeStatus" class="scope-status" role="status"></p><div class="scope-toolbar"><small class="scope-hint">Lưu nhãn riêng · giữ nguyên video, TXT và draft cũ</small>${saveLabel ? `<button type="button" class="scope-primary" data-scope-save>${esc(saveLabel)}</button>` : ''}</div></div>`;
    dialog.showModal();
  }
  function openIntent(id) {
    if (!state || dialog.open) return;
    const packet = state.contents.find(p => p.content_id === id);
    if (!packet) return;
    const status = state.product_scope?.intents?.[id] || {state:'unconfirmed',revision:0};
    const intent = status.record?.intent || {};
    editing = {type:'intent', id, status, packet, root:state.project_root};
    shell('Sản phẩm của bài · ' + (packet.title || id), `<p class="scope-hint">Xác nhận ý định nội dung, kể cả khi lời đọc không nêu tên vòng. Tên bài và gợi ý AI không tự trở thành khóa sản phẩm.</p>${status.state === 'stale' ? '<p class="scope-status">Kịch bản hoặc phạm vi sản phẩm đã đổi. Kiểm tra lại các lựa chọn trước khi xác nhận.</p>' : ''}<details><summary>Xem kịch bản đang lưu trên NAS</summary><div class="scope-script">${esc(packet.script || packet.script_preview)}</div></details><fieldset><legend>Phạm vi sản phẩm</legend><div class="scope-grid"><label>Loại bài<select id="scopeMode"><option value="single">Một sản phẩm</option><option value="multi">Nhiều sản phẩm / so sánh</option><option value="brand">Nội dung thương hiệu chung</option></select></label><label>Sản phẩm chính<select id="scopePrimary">${skuOptions(intent.primary_sku_id)}</select></label></div><div id="scopeAllowedBox"><b>Sản phẩm được phép xuất hiện</b>${skuChecks(intent.allowed_sku_ids || [])}</div><small class="scope-hint">Bài nhiều sản phẩm mặc định vẫn giữ sản phẩm chính; chỉ các đoạn lời được chỉ định bên dưới mới đổi mã. Bài thương hiệu chỉ lấy sản phẩm được chọn hoặc cảnh trung tính.</small></fieldset><fieldset><legend>Đặc điểm sản phẩm</legend>${attrsHTML(intent.required_attributes, intent.preferred_attributes)}</fieldset><fieldset><legend>Quy tắc từng cảnh</legend><div id="scopeRules">${(intent.scene_rules || []).map(ruleHTML).join('')}</div>${button('+ Đoạn lời riêng','add-rule')}<small class="scope-hint">Ví dụ câu “đeo lên tay”: chọn đúng mã của bài. Câu ví von “lốp dự phòng”: chọn Ẩn dụ, không tự suy ra sản phẩm.</small></fieldset><details><summary>Giỏ video được phép dùng</summary><label class="scope-check"><input type="checkbox" id="scopeReuseSources" ${intent.reuse_sources !== false ? 'checked' : ''}>Cho dùng lại video đúng sản phẩm giữa các bài trong lô</label><small class="scope-hint">Dùng lại không nới khóa sản phẩm; sổ sử dụng lưu cả đoạn thời gian đã dùng.</small><label class="scope-check"><input type="checkbox" id="scopeRestrictPool" ${(intent.source_hashes || []).length ? 'checked' : ''}>Chỉ dùng những video tôi chọn dưới đây</label><div class="scope-pool">${(state.product_scope?.inventory?.items || []).map(item => `<label class="scope-check"><input type="checkbox" class="scope-pool-source" value="${item.sha256}" ${(intent.source_hashes || []).includes(item.sha256) ? 'checked' : ''}>${esc(item.file_name)} · ${esc(item.catalog_sku_ids.join(', '))}</label>`).join('')}</div><small class="scope-hint">Chọn giỏ không ghi đè khóa sản phẩm; video nhãn sai hoặc xung đột vẫn bị loại.</small></details><label>Ghi nhận xác nhận<textarea id="scopeNote" maxlength="4000" placeholder="Ví dụ: Bài này nói về Bạch Nguyệt Quang, dù lời đọc không nêu tên.">${esc(intent.note || '')}</textarea></label><label class="scope-check"><input type="checkbox" id="scopeConfirmed">Tôi xác nhận sản phẩm và phạm vi theo kịch bản đang lưu</label>`, 'Xác nhận sản phẩm của bài');
    $('scopeMode').value = intent.mode || 'single';
    updateMode();
  }
  function updateMode() {
    const mode = $('scopeMode')?.value;
    if (!mode) return;
    $('scopePrimary').disabled = mode === 'brand';
    $('scopeAllowedBox').hidden = mode === 'single';
    if (mode === 'single') dialog.querySelectorAll('.scope-allowed').forEach(e => { e.checked = e.value === $('scopePrimary').value; });
    if (mode === 'multi') dialog.querySelectorAll('.scope-allowed').forEach(e => { if (e.value === $('scopePrimary').value) e.checked = true; });
  }
  function openIdentity(hash) {
    if (dialog.open) return;
    const item = state?.product_scope?.inventory?.items.find(i => i.sha256 === hash);
    if (!item) return;
    editing = {type:'identity', item, root:state.project_root};
    const duration = item.identity?.duration_us || item.duration_us;
    const segments = item.identity?.segments || [{start_us:0,end_us:duration,sku_ids:item.identity_state === 'conflict' ? [] : item.catalog_sku_ids,attributes:item.raw_attributes || {},actions:[]}];
    const url = '/api/editor/product-scope/media?' + new URLSearchParams({project_root:state.project_root,source_hash:hash});
    shell('Xác nhận video · ' + item.file_name, `<p class="scope-hint">Nhãn cũ: ${esc(item.catalog_sku_ids.map(id => id+' · '+skuName(id)).join(' / '))}. Video trùng mã băm dùng chung xác nhận này; tệp không di chuyển hoặc gộp SKU.</p>${item.identity_state === 'conflict' ? '<p class="scope-status">Một video có nhãn xung đột. Hãy xem video và chỉ chọn những sản phẩm thực sự nhìn thấy.</p>' : ''}<video controls preload="metadata" src="${esc(url)}"></video><small class="scope-hint">Thời lượng ghi nhận: ${(duration / 1e6).toFixed(3)} giây. Nhận dạng loại đá/hạng VIP cần chủ nguồn xác nhận, không tự suy từ hình. Với video lẫn nhiều sản phẩm, chia nhãn theo từng khoảng thời gian.</small><div id="scopeSegments">${segments.map(segmentHTML).join('')}</div>${button('+ Đoạn thời gian','add-segment')}<label>Ghi nhận nguồn<textarea id="scopeNote" maxlength="4000" placeholder="Ai xác nhận loại sản phẩm và đoạn nào có sản phẩm đó?">${esc(item.identity?.note || '')}</textarea></label><label class="scope-check"><input type="checkbox" id="scopeConfirmed">Tôi đã xem và xác nhận nhãn của từng đoạn video</label>`, 'Lưu nhãn video');
  }
  function openInventory() {
    if (!state || dialog.open) return;
    editing = {type:'inventory',root:state.project_root};
    const stock = state.product_scope?.inventory;
    shell('Đối soát nhãn B-roll', `<p class="scope-hint">${stock?.items.length || 0} video duy nhất · ${stock?.conflict_count || 0} video xung đột · ${stock?.missing_references?.length || 0} tham chiếu đường dẫn chưa còn tệp. Đây là trạng thái chỉ mục, không kết luận tệp đã bị xóa.</p><label>Lọc video<input type="search" id="scopeInventorySearch" placeholder="Tên file hoặc mã sản phẩm"></label><label class="scope-check"><input type="checkbox" id="scopeOnlyConflict">Chỉ hiện nhãn xung đột</label><div class="scope-inventory" id="scopeInventoryList"></div><details><summary>Tham chiếu đường dẫn cần kiểm tra · ${stock?.missing_references?.length || 0}</summary>${(stock?.missing_references || []).map(r => `<p class="scope-hint">${esc(r.relative_path)} · ${esc(r.source_batch_id)}</p>`).join('')}</details>`, '');
    renderInventory();
  }
  function renderInventory() {
    const query = $('scopeInventorySearch').value.toLocaleLowerCase('vi');
    const rows = (state.product_scope?.inventory?.items || []).filter(i => (!$('scopeOnlyConflict').checked || i.identity_state === 'conflict') && [i.file_name,...i.catalog_sku_ids,...(i.identity?.segments || []).flatMap(s => s.sku_ids)].join(' ').toLocaleLowerCase('vi').includes(query));
    $('scopeInventoryList').innerHTML = rows.map(i => `<article class="scope-item"><div class="scope-toolbar"><strong>${esc(i.file_name)}</strong>${button('Xem / xác nhận nhãn','identity',i.sha256)}</div><small class="scope-hint">${esc(i.catalog_sku_ids.map(id => id+' · '+skuName(id)).join(' / '))} · ${(i.duration_us / 1e6).toFixed(1)} giây · ${i.duplicate_paths.length} đường dẫn</small><span class="scope-badge" data-state="${i.identity ? 'confirmed' : ''}">${esc(({confirmed:'Đã xác nhận theo đoạn',catalog_confirmed:'Nhãn chủ nguồn · chưa duyệt hình',conflict:'Xung đột · tạm loại khi dựng',missing_file:'Thiếu tệp thật',inactive_product:'Mã đã ngừng sử dụng'})[i.identity_state] || i.identity_state)}</span>${i.identity ? `<small class="scope-hint">Nhãn đang dùng: ${esc(i.identity.segments.map(s => `${(s.start_us/1e6).toFixed(2)}–${(s.end_us/1e6).toFixed(2)}s: ${s.neutral ? 'Trung tính' : s.sku_ids.join('+')}`).join(' · '))}</small>` : ''}</article>`).join('') || '<p class="scope-empty">Chưa có video khớp bộ lọc.</p>';
  }
  async function api(path, body) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 90000);
    try {
      const response = await fetch(path,{...(body ? {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)} : {cache:'no-store'}),signal:controller.signal});
      const result = await response.json();
      if (!response.ok || result.ok === false) throw new Error(result.error || 'Thao tác chưa hoàn tất.');
      return result;
    } finally { clearTimeout(timer); }
  }
  async function save() {
    if (busy || !editing) return;
    try {
      if (!$('scopeConfirmed').checked) throw new Error('Đánh dấu xác nhận sau khi kiểm tra nội dung.');
      const note = $('scopeNote').value.trim();
      if (!note) throw new Error('Điền ghi nhận xác nhận.');
      let data, endpoint;
      if (editing.type === 'intent') {
        const mode = $('scopeMode').value;
        const primary = mode === 'brand' ? '' : $('scopePrimary').value;
        const attrs = parseAttrs(dialog.querySelector('fieldset:nth-of-type(2)'));
        const rules = [...$('scopeRules').children].map(root => ({quote:root.querySelector('[data-rule-quote]').value,occurrence:Number(root.querySelector('[data-rule-occurrence]').value),kind:root.querySelector('[data-rule-kind]').value,sku_ids:checked(root,'.scope-rule-sku'),required_attributes:parseAttrs(root).required,preferred_attributes:parseAttrs(root).preferred,action:root.querySelector('[data-rule-action]').value.trim(),require_action:root.querySelector('[data-rule-action-required]').checked}));
        const pool = $('scopeRestrictPool').checked ? checked(dialog,'.scope-pool-source') : [];
        if ($('scopeRestrictPool').checked && !pool.length) throw new Error('Chọn ít nhất một video trong giỏ hoặc bỏ giới hạn giỏ.');
        data = {project_root:editing.root,content_id:editing.id,script_hash:editing.packet.script_hash,expected_revision:editing.status.revision,confirmed:true,intent:{mode,primary_sku_id:primary,allowed_sku_ids:mode === 'single' ? (primary ? [primary] : []) : checked(dialog,'.scope-allowed'),required_attributes:attrs.required,preferred_attributes:attrs.preferred,source_hashes:pool,reuse_sources:$('scopeReuseSources').checked,scene_rules:rules,note}};
        endpoint = 'intent';
      } else {
        const segments = [...$('scopeSegments').children].map(root => {
          const values = parseAttrs(root);
          const attributes = {};
          Object.entries({...values.preferred,...values.required}).forEach(([k,v]) => { if (v.length !== 1) throw new Error('Nhãn video cần một giá trị thực tế cho mỗi thuộc tính.'); attributes[k] = v[0]; });
          return {start_us:Math.round(Number(root.querySelector('[data-seg-start]').value)*1e6),end_us:Math.round(Number(root.querySelector('[data-seg-end]').value)*1e6),sku_ids:checked(root,'.scope-seg-sku'),neutral:root.querySelector('[data-seg-neutral]').checked,attributes,actions:list(root.querySelector('[data-seg-actions]').value)};
        });
        data = {project_root:editing.root,source_hash:editing.item.sha256,expected_revision:editing.item.identity_revision,confirmed:true,segments,note};
        endpoint = 'identity';
      }
      busy = true;
      dialog.querySelectorAll('button').forEach(b => { b.disabled = true; });
      $('scopeStatus').textContent = 'Đang lưu nhãn có phiên bản…';
      await api('/api/editor/product-scope/' + endpoint,data);
      $('scopeStatus').textContent = 'Đã lưu. Đang tải lại dữ liệu…';
      try {
        if (typeof studio !== 'undefined' && studio?.state) await loadLiveState();
        else await loadEditorLiveState();
      } catch { $('scopeStatus').textContent = 'Nhãn đã lưu. Tải lại trang để lấy trạng thái mới.'; return; }
      close();
    } catch (error) { $('scopeStatus').textContent = error.name === 'AbortError' ? 'Kết nối quá lâu; tải lại để kiểm tra nhãn đã được lưu trước khi thử lại.' : error.message; }
    finally { busy = false; dialog.querySelectorAll('button').forEach(b => { b.disabled = false; }); }
  }
  function close() { dialog.querySelector('video')?.pause(); dialog.close(); editing = null; opener?.focus?.(); }
  function render(next) {
    state = next;
    if (!next?.product_scope) return;
    let panel = $('productScopePanel');
    const scopeMount = $('m2ProductScopeMount');
    const editorContainer = $('sharedSourceCanvasPod') || $('m2ScriptListBox');
    if (!panel && scopeMount) {
      panel = document.createElement('section'); panel.id = 'productScopePanel'; panel.className = 'sunny-scope';
      scopeMount.append(panel);
    } else if (!panel && editorContainer) {
      panel = document.createElement('section'); panel.id = 'productScopePanel'; panel.className = 'sunny-scope';
      editorContainer.before(panel);
    }
    if (panel) panel.innerHTML = `<details><summary>Sản phẩm của từng bài · ${(next.contents || []).filter(p => next.product_scope.intents[p.content_id]?.state !== 'confirmed').length} cần xác nhận</summary><p class="scope-hint">Khóa sản phẩm trước, chọn hành động/góc quay sau. Xác nhận ở đây cũng dùng chung với Content.</p><div class="scope-list">${(next.contents || []).map(p => { const s = next.product_scope.intents[p.content_id]; return `<article class="scope-item"><div class="scope-toolbar"><strong>${esc(p.title || p.audio_name || p.content_id)}</strong><button type="button" data-product-intent="${esc(p.content_id)}">${s?.state === 'confirmed' ? 'Xem / chỉnh' : 'Xác nhận sản phẩm'}</button></div><span class="scope-badge" data-state="${esc(s?.state)}">${s?.state === 'confirmed' ? 'Đã khóa: '+esc(s.record.intent.allowed_sku_ids.map(skuName).join(' / ') || 'Cảnh thương hiệu trung tính') : s?.state === 'stale' ? 'Phạm vi bài đã đổi · cần xác nhận lại' : 'Chưa xác nhận · không đoán từ câu chữ'}</span></article>`; }).join('')}</div></details>`;
    const library = $('sourceLibraryAuditHost') || $('sourceLibraryRoot');
    if (library) {
      let audit = $('productScopeAudit');
      if (!audit) {
        audit = document.createElement('div');
        audit.id = 'productScopeAudit';
        audit.className = 'sunny-scope scope-audit';
        if (library.id === 'sourceLibraryAuditHost') library.append(audit);
        else library.before(audit);
      }
      audit.innerHTML = `<div class="scope-toolbar"><span><b>${next.product_scope.inventory.conflict_count}</b> video nhãn xung đột · <b>${next.product_scope.inventory.items.length}</b> video duy nhất</span>${button('Đối soát nhãn & đoạn video','inventory')}</div><small class="scope-hint">Lọc đúng sản phẩm trước khi xếp hạng. Một file nhiều nhãn cần xác nhận; không tự gộp hoặc di chuyển tệp.</small>`;
    }
    const compose = $('composeForm');
    if (compose && !$('scopeComposeHint')) { const hint = document.createElement('p'); hint.id = 'scopeComposeHint'; hint.className = 'scope-hint'; hint.textContent = 'Sản phẩm của bài được xác nhận ở Hồ sơ sau khi lưu NAS, kể cả khi lời đọc không nêu tên vòng.'; compose.append(hint); }
  }
  document.addEventListener('click', event => {
    const target = event.target.closest('button');
    if (!target) return;
    if (target.hasAttribute('data-product-intent')) openIntent(target.dataset.productIntent);
    if (target.hasAttribute('data-scope-inventory')) openInventory();
    if (target.hasAttribute('data-scope-identity')) { const hash = target.dataset.scopeIdentity; close(); openIdentity(hash); }
    if (target.hasAttribute('data-scope-close') && !busy) close();
    if (target.hasAttribute('data-scope-save')) save();
    if (target.hasAttribute('data-scope-add-rule')) $('scopeRules').insertAdjacentHTML('beforeend',ruleHTML());
    if (target.hasAttribute('data-scope-add-segment')) $('scopeSegments').insertAdjacentHTML('beforeend',segmentHTML());
    if (target.hasAttribute('data-scope-add-attr')) {
      const container = target.previousElementSibling;
      const template = document.createElement('div'); template.innerHTML = attrsHTML({}, {size:['']});
      container.append(template.querySelector('.scope-attr'));
    }
    if (target.hasAttribute('data-scope-remove')) target.closest('.scope-attr,.scope-rule,.scope-segment')?.remove();
  });
  dialog.addEventListener('change', event => {
    if (event.target.matches('#scopeMode,#scopePrimary')) updateMode();
    if (event.target.matches('#scopeOnlyConflict')) renderInventory();
    if (event.target.matches('[data-rule-kind]') && ['metaphor','negated','neutral'].includes(event.target.value)) event.target.closest('.scope-rule').querySelectorAll('.scope-rule-sku').forEach(e => {e.checked = false;});
    if (event.target.matches('[data-seg-neutral]') && event.target.checked) event.target.closest('.scope-segment').querySelectorAll('.scope-seg-sku').forEach(e => {e.checked = false;});
  });
  dialog.addEventListener('input', event => { if (event.target.id === 'scopeInventorySearch') renderInventory(); });
  dialog.addEventListener('cancel', event => { event.preventDefault(); if (!busy) close(); });
  window.SunnyProductScope = {render, openIntent, openInventory};
  if (typeof currentLiveState !== 'undefined' && currentLiveState) render(currentLiveState);
  else if (typeof studio !== 'undefined' && studio?.state) render(studio.state);
})();
