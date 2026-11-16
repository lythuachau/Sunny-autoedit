(() => {
  'use strict';

  const $ = id => document.getElementById(id);
  const escape = value => escHtml(value);
  const localExecution = () => document.documentElement.dataset.studioMode === 'editor-local';
  const finished = new Set(['success', 'partial', 'failed', 'interrupted']);
  const labels = {queued: 'Chờ xử lý', planning: 'Lập kế hoạch', planned: 'Đã chốt kế hoạch', building: 'Đóng gói draft', success: 'Đã tạo draft', blocked: 'Thiếu điều kiện', failed: 'Chưa hoàn tất', running: 'Đang dựng', partial: 'Hoàn tất một phần', interrupted: 'Đã gián đoạn'};
  let quote = null;
  let quoteSignature = '';
  let checkedAt = 0;
  let checking = false;
  let checkSequence = 0;
  let checkError = '';
  let debounce;
  let pollTimer;
  let pollSequence = 0;
  let task = null;
  let taskRoot = '';
  let refreshedTask = '';
  let transferBusy = false;
  let zipJob = '';
  let modalBusy = false;
  let readinessRenderKey = '';
  let taskRenderKey = '';
  let pendingRequest = null;
  try { pendingRequest = JSON.parse(sessionStorage.getItem('sunny.pendingBuild') || 'null'); } catch { pendingRequest = null; }

  function context() {
    return {project_root: $('editorProjectRoot').value.trim(), production_date: $('shootDateInput').value};
  }

  function command() {
    return {
      ...context(),
      content_ids: [...document.querySelectorAll('.real-content-chk:checked:not(:disabled)')].map(el => el.value),
      strict_sku_match: $('strictSkuMatchChk').checked,
      smart_audio_trim: $('smartAudioTrimChk').checked,
      override_pacing: !!window._userEditedBuildPacing,
      override_transitions: !!window._userEditedTransitionChips,
      min_shot_sec: Number($('buildMinShotInput').value),
      target_shot_sec: Number($('buildTargetShotInput').value),
      max_shot_sec: Number($('buildMaxShotInput').value),
      selected_transitions: [...document.querySelectorAll('#transitionPoolGrid .chip-3d.selected')].map(el => el.dataset.planName),
      fallback_confirmed: false
    };
  }

  function signature() {
    return JSON.stringify([command(), currentLiveState?.settings_summary?.fingerprint, currentLiveState?.metadata_index, currentLiveState?.taxonomy, currentLiveState?.contents, currentLiveState?.product_scope]);
  }

  async function api(path, data) {
    const response = await fetch(path, data === undefined ? {cache: 'no-store'} : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)});
    const result = await response.json();
    if (!response.ok || !result.ok) throw new Error(result.error || 'Thao tác chưa hoàn tất. Giữ nguyên bản đang có và thử lại.');
    return result;
  }

  function requestId() {
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    return Array.from(bytes, value => value.toString(16).padStart(2, '0')).join('');
  }

  function source(content) {
    if (content.has_audio === false) return {state: 'audio', label: 'Chờ audio', detail: 'Gắn audio tại Content.', count: 0};
    const row = quote && quoteSignature === signature() ? quote.items.find(item => item.content_id === content.content_id) : null;
    if (!row) return {state: 'unscanned', label: 'Chưa kiểm tra nguồn', detail: 'Đối chiếu SKU, thuộc tính và ngày quay trên máy chạy Editor.', count: 0};
    return {state: row.state === 'ready' ? 'available' : row.state === 'warning' ? 'short' : 'missing', label: row.state === 'ready' ? 'Có nguồn khớp' : row.state === 'needs_confirmation' ? 'Chờ xác nhận sản phẩm' : row.state === 'review_draft' ? 'Dựng nháp · có khung chờ' : 'Chưa đủ điều kiện', detail: [row.sku_id, ...Object.values(row.required_attributes || {}), row.detail].filter(Boolean).join(' · '), count: row.count || 0};
  }

  function updateSourceLabels() {
    document.querySelectorAll('.real-content-chk').forEach(input => {
      const content = (currentLiveState?.contents || []).find(item => item.content_id === input.value) || {};
      const value = source(content);
      const text = input.closest('.atelier-record').querySelector('.atelier-record-source');
      text.dataset.state = value.state;
      text.innerHTML = `<b>${escape(value.label)}</b> · ${escape(value.detail)}`;
    });
  }

  function renderReadiness() {
    const box = $('atelierBuildReadiness');
    const button = $('btnBuildRealCapcut');
    const selected = command().content_ids.length;
    const ready = $('atelierConnection').dataset.state === 'ready';
    const active = taskRoot === context().project_root && task && !finished.has(task.status);
    const valid = quote && quoteSignature === signature();
    button.disabled = !ready || !selected || checking || active || (valid && !quote.ready_count);
    button.textContent = active ? 'Đang dựng · xem tiến độ bên dưới' : !ready ? 'Chờ tải dữ liệu hồ sơ' : checking ? 'Đang kiểm tra nguồn…' : valid ? quote.ready_count ? `Dựng ${quote.ready_count} hồ sơ${quote.blocked_count ? ' · bỏ qua ' + quote.blocked_count : ''} →` : 'Kiểm tra audio / hồ sơ trước khi dựng' : selected ? `Kiểm tra ${selected} hồ sơ →` : 'Chọn hồ sơ có audio';
    box.dataset.warning = String(!!checkError || !!(valid && quote.blocked_count));
    const renderKey = JSON.stringify([ready, selected, active, valid, quote?.revision, checking, checkError]);
    if (readinessRenderKey === renderKey) return;
    readinessRenderKey = renderKey;
    const detailsOpen = !!box.querySelector('details')?.open;
    if (!selected || !ready) {
      box.innerHTML = '<h3>Đối chiếu trước khi dựng</h3><p>Chọn hồ sơ có audio để kiểm tra nguồn đúng SKU, thuộc tính và ngày quay.</p>';
      return;
    }
    if (!valid) {
      const configurationBlocked = checkError.startsWith('Cấu hình Studio chưa sẵn sàng:');
      box.innerHTML = `<h3>${configurationBlocked ? 'Cấu hình cần kiểm tra trước khi dựng' : `Kiểm tra nguồn trên ${localExecution() ? 'PC này' : 'máy chủ'}`}</h3><p>${checking ? 'Đang đối chiếu cấu hình và nguồn B-roll…' : escape(checkError || 'Lựa chọn đã thay đổi; cần kiểm tra lại trước khi dựng.')}</p>${configurationBlocked ? '<button type="button" class="atelier-text-action" onclick="openSettingsModal(\'auto\')">Mở Cấu hình Studio</button>' : ''}<button type="button" class="atelier-text-action" data-workflow-check ${checking ? 'disabled' : ''}>Kiểm tra lại</button>`;
      return;
    }
    box.innerHTML = `<h3>Đối chiếu trước khi dựng</h3><div class="atelier-readiness-counts"><span><strong>${quote.production_ready_count || 0}/${quote.items.length}</strong> có nguồn đúng</span><span><strong>${quote.blocked_count}</strong> bị chặn</span></div><p>${quote.review_draft_count || 0} hồ sơ sẽ dựng nháp với khung chờ khi thiếu nguồn đúng hoặc chưa xác nhận sản phẩm. Giữ audio/phụ đề; không mượn video sản phẩm khác. Chỉ hồ sơ thiếu audio/bị lỗi mới bỏ qua.</p>${quote.fallback_count ? `<p class="workflow-warning">${quote.fallback_count} hồ sơ đề xuất SKU khác: chỉ dựng sau khi anh xác nhận trong bước tiếp theo.</p>` : ''}<details class="atelier-flow-details"><summary>Xem từng hồ sơ · ${quote.items.length}</summary><ul class="workflow-preflight-list">${quote.items.map(row => `<li data-status="${row.state}"><b>${escape(row.title)}</b><span>${escape(row.sku_id || 'Chưa xác định SKU')}${row.fallback ? ' · SKU dự phòng' : ''}</span><small>${escape(row.detail)}</small><button type="button" class="atelier-text-action" data-product-intent="${escape(row.content_id)}">Xác nhận / chỉnh sản phẩm</button></li>`).join('')}</ul></details><div class="atelier-readiness-links"><button type="button" class="atelier-text-action" data-workflow-check>Kiểm tra lại</button><button type="button" class="atelier-text-action" onclick="openAtelierBrollLibrary()">Mở kho B-roll →</button></div>`;
    if (detailsOpen) box.querySelector('details').open = true;
  }

  function scheduleCheck() {
    clearTimeout(debounce);
    const next = signature();
    if (next !== quoteSignature) {
      quote = null;
      checkError = '';
      checkSequence += 1;
      checking = false;
    }
    renderReadiness();
    if ($('atelierConnection').dataset.state === 'ready' && currentLiveState?.production_date === context().production_date && command().content_ids.length && !quote) debounce = setTimeout(() => checkSources().catch(() => {}), 650);
  }

  async function checkSources() {
    const data = command();
    if (!data.content_ids.length) return;
    const expected = signature();
    const sequence = ++checkSequence;
    checking = true;
    checkError = '';
    renderReadiness();
    try {
      const result = await api('/api/editor/build/preflight', data);
      if (sequence !== checkSequence || signature() !== expected) return;
      quote = result;
      quoteSignature = expected;
      checkedAt = Date.now();
    } catch (error) {
      if (sequence === checkSequence) checkError = error.message;
      throw error;
    } finally {
      if (sequence === checkSequence) {
        checking = false;
        updateSourceLabels();
        renderReadiness();
      }
    }
  }

  async function confirmAction({title, body, label, run}) {
    const dialog = $('workflowDialog');
    if (dialog.open) return false;
    $('workflowDialogTitle').textContent = title;
    $('workflowDialogBody').innerHTML = body;
    $('workflowDialogStatus').textContent = '';
    const confirm = $('workflowDialogConfirm');
    const cancel = $('workflowDialogCancel');
    confirm.textContent = label;
    confirm.disabled = !run;
    cancel.disabled = false;
    modalBusy = false;
    dialog.returnValue = "";
    dialog.showModal();
    cancel.focus({preventScroll: true});
    dialog.scrollTop = 0;
    $('workflowDialogBody').scrollTop = 0;
    return new Promise(resolve => {
      cancel.onclick = () => dialog.close('cancel');
      confirm.onclick = async () => {
        modalBusy = true;
        confirm.disabled = true;
        cancel.disabled = true;
        $('workflowDialogStatus').textContent = 'Đang xử lý…';
        try {
          await run($('workflowDialogStatus'));
          dialog.close('confirmed');
        } catch (error) {
          $('workflowDialogStatus').textContent = error.message;
        } finally {
          modalBusy = false;
          confirm.disabled = false;
          cancel.disabled = false;
        }
      };
      dialog.addEventListener('close', () => resolve(dialog.returnValue === 'confirmed'), {once: true});
    });
  }

  async function start() {
    try {
      if (!quote || quoteSignature !== signature() || Date.now() - checkedAt > 240000) {
        await checkSources();
        showToast('Đã kiểm tra nguồn. Xem kết quả rồi bấm Dựng để xác nhận.');
        return;
      }
      if (!quote.ready_count) return;
      const data = command();
      const expected = signature();
      const quoted = quote;
      const alternatives = [];
      const reviewDrafts = quoted.items.filter(row => ['needs_confirmation','review_draft'].includes(row.state));
      await confirmAction({
        title: `Dựng ${quoted.ready_count} hồ sơ đã kiểm tra?`,
        body: `<p>Ngày ${escape(data.production_date)} · ${quoted.blocked_count} hồ sơ thiếu điều kiện được bỏ qua. Bản cũ chỉ đổi trạng thái sau khi bản thay thế dựng thành công; các thư mục cũ vẫn được giữ.</p>${alternatives.length ? `<h3>Xác nhận dùng SKU dự phòng</h3><ul>${alternatives.map(row => `<li><b>${escape(row.title)}</b> → ${escape(row.sku_id)}${row.script_product_hint ? ' · kịch bản: ' + escape(row.script_product_hint) : ''}</li>`).join('')}</ul><p class="workflow-warning">Nguồn khác sản phẩm cần được kiểm tra thủ công trước khi xuất video.</p>` : ''}${reviewDrafts.length ? `<p class="workflow-warning">${reviewDrafts.length} bản nháp cần kiểm tra: ${reviewDrafts.map(r => escape(r.title)).join(", ")}. Những cảnh chưa có nguồn đúng sẽ có khung chờ và marker SUNNY · CHỜ NGUỒN. Chưa coi đây là bản bàn giao hoàn thiện.</p>` : ""}<p>Dự án được tạo trên NAS. PC LAN tải gói draft về CapCut riêng, chỉnh xong gửi lại ZIP.</p>`,
        label: alternatives.length ? 'Đồng ý SKU dự phòng & dựng' : `Bắt đầu dựng ${quoted.ready_count} hồ sơ`,
        run: async () => {
          if (expected !== signature()) throw new Error('Lựa chọn đã đổi. Đóng hộp thoại và kiểm tra nguồn lại.');
          const payload = {...data, fallback_confirmed: alternatives.length > 0};
          const digest = JSON.stringify(payload);
          const id = pendingRequest?.digest === digest ? pendingRequest.request_id : requestId();
          pendingRequest = {digest, request_id: id};
          try { sessionStorage.setItem('sunny.pendingBuild', JSON.stringify(pendingRequest)); } catch {}
          const result = await api('/api/editor/build/start', {...payload, request_id: id, confirmation_key: quoted.confirmation_key});
          pendingRequest = null;
          try { sessionStorage.removeItem('sunny.pendingBuild'); } catch {}
          task = result.task;
          taskRoot = context().project_root;
          renderTask();
          renderReadiness();
          $('workflowTaskPanel').scrollIntoView({behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth', block: 'start'});
          pollTasks();
        }
      });
    } catch (error) { showToast(error.message); }
  }

  function lifecycleMarkup(workflow) {
    if (!workflow) return '';
    return `<div class="workflow-stages" aria-label="Trạng thái từng bước">${workflow.stages.map(stage => `<span class="workflow-stage" data-ready="${stage.ready}">${escape(stage.label)}</span>`).join('')}</div>`;
  }

  function renderTask() {
    const panel = $('workflowTaskPanel');
    panel.hidden = !task;
    if (!task) { taskRenderKey = ''; return; }
    const renderKey = [task.task_id, task.updated_at, task.status, task.lifecycle_revision, context().production_date].join('|');
    if (taskRenderKey === renderKey) return;
    taskRenderKey = renderKey;
    const logsOpen = !!panel.querySelector('details')?.open;
    const logScroll = panel.querySelector('pre')?.scrollTop || 0;
    const rows = task.items || [];
    const done = rows.filter(row => ['success', 'blocked', 'failed'].includes(row.state)).length;
    const successes = rows.filter(row => row.state === 'success').length;
    const incomplete = rows.some(row => ['failed', 'blocked'].includes(row.state));
    const terminal = finished.has(task.status);
    panel.innerHTML = `<div class="atelier-flow-subheading"><div><p class="atelier-eyebrow">Tiến độ thật · lưu trên ${localExecution() ? 'PC này' : 'máy chủ'}</p><h2>${escape(labels[task.status] || task.status)}</h2><p class="atelier-caption">Ngày ${escape(task.production_date)} · ${successes}/${rows.length} draft đã tạo${rows.some(row => row.workflow?.snapshot_only) ? " · NAS / PC: đối chiếu tại mục bàn giao" : ` · ${rows.filter(row => row.workflow?.nas_synced).length} bản trên NAS`}${terminal ? '' : ' · tải lại trang vẫn theo dõi được'}</p></div><span class="badge-3d ${task.status === 'success' ? 'badge-stock' : 'badge-need'}" role="status">${done}/${rows.length} đã xử lý</span></div><progress class="workflow-progress" max="${Math.max(1, rows.length)}" value="${done}" aria-label="Số hồ sơ đã xử lý"></progress>${task.error ? `<p class="workflow-warning">${escape(task.error)}</p>` : ''}<ol class="workflow-task-list">${rows.map(row => `<li data-status="${escape(row.state)}"><span><b>${escape(row.title || row.content_id)}</b><small>${escape(row.message || (row.state === 'blocked' ? row.detail : row.state === 'success' ? 'Draft sẵn sàng để kiểm tra trong CapCut; chưa xác nhận xuất video.' : ''))}</small>${lifecycleMarkup(row.workflow)}</span><span class="workflow-state">${escape(labels[row.state] || row.state)}</span></li>`).join('')}</ol>${terminal && incomplete ? '<button type="button" class="btn-3d" data-workflow-retry>Chọn các hồ sơ chưa hoàn tất để thử lại</button>' : ''}<details class="atelier-flow-details workflow-task-log"><summary>Nhật ký · ${(task.logs || []).length} bước</summary><pre>${escape((task.logs || []).join('\n') || 'Đang chờ máy chủ nhận việc…')}</pre></details><p class="atelier-caption">Lượt ${escape(task.task_id.slice(0, 8))} · ${escape(atelierDisplayDate(task.updated_at, true))}${task.production_date !== context().production_date ? ' · khác ngày đang mở' : ''}</p>`;
    if (logsOpen) panel.querySelector('details').open = true;
    panel.querySelector('pre').scrollTop = logScroll;
  }

  async function pollTasks() {
    clearTimeout(pollTimer);
    if (!currentLiveState) return;
    const root = context().project_root;
    const sequence = ++pollSequence;
    try {
      const data = await api('/api/editor/build/tasks?project_root=' + encodeURIComponent(root));
      if (sequence !== pollSequence || root !== context().project_root) return;
      const active = data.tasks.find(item => !finished.has(item.status));
      task = active || data.tasks.find(item => item.production_date === context().production_date) || null;
      taskRoot = root;
      if (pendingRequest && data.tasks.some(item => item.request_id === pendingRequest.request_id)) {
        pendingRequest = null;
        try { sessionStorage.removeItem('sunny.pendingBuild'); } catch {}
      }
      renderTask();
      renderReadiness();
      if (task && finished.has(task.status) && refreshedTask !== task.task_id) {
        refreshedTask = task.task_id;
        await refreshBuildLogsOnly();
      }
      $('workflowConnectionStatus').textContent = '';
    } catch (error) {
      $('workflowConnectionStatus').textContent = 'Mất kết nối tiến độ. Lượt đã nhận vẫn chạy trên ' + (localExecution() ? 'PC này' : 'máy chủ') + '; đang thử kết nối lại.';
    } finally {
      if (sequence === pollSequence) pollTimer = setTimeout(pollTasks, task && !finished.has(task.status) ? 2000 : 10000);
    }
  }

  function retrySelection() {
    if (!task || task.production_date !== context().production_date) {
      showToast('Chọn đúng ngày của lượt dựng trước khi thử lại.');
      return;
    }
    const retry = new Set(task.items.filter(row => ['failed', 'blocked'].includes(row.state)).map(row => row.content_id));
    document.querySelectorAll('.real-content-chk').forEach(input => { input.checked = !input.disabled && retry.has(input.value); });
    quote = null;
    updateAtelierSelectionSummary();
    scheduleCheck();
    $('realBuildPacketsBox').scrollIntoView({block: 'center', behavior: 'smooth'});
  }

  async function reviewVisual(jobId) {
    try {
      showToast('Đang lấy bộ ảnh bằng chứng đúng phạm vi từng cảnh…');
      const data = await api('/api/editor/review/visual-context', {...context(), job_id: jobId});
      await confirmAction({title: 'Duyệt hình nguồn từng cảnh', body: `<p>Metadata chỉ xác nhận nhãn nguồn. Xem ảnh đầu/giữa/cuối và tự chọn kết luận từng cảnh; bước này không thay thế xem preview chuyển động trong CapCut.</p><div class="workflow-visual-grid">${data.items.map(item => `<article class="workflow-review-difference"><b>Cảnh ${item.shot_index} · ${item.placeholder ? "KHUNG CHỜ · cần thay nguồn" : escape(item.sku_id)}</b><p>${escape(item.file_name)} · ${(item.source_start_us / 1000000).toFixed(2)}s → ${((item.source_start_us + item.duration_us) / 1000000).toFixed(2)}s</p><img src="${escape(item.image_url)}" alt="Ảnh bằng chứng đầu, giữa và cuối cảnh ${item.shot_index}" loading="lazy" data-review-image="${item.shot_index}"><label>Kết luận hình ảnh<select data-visual-decision="${item.shot_index}"><option value="">Chọn sau khi xem bộ ảnh</option><option value="match">Khớp sản phẩm và nội dung cần quay</option><option value="reject">Chưa khớp, cần chọn lại nguồn</option></select></label></article>`).join('')}</div><label>Ghi nhận khi duyệt<textarea id="workflowVisualNote" maxlength="4000" placeholder="Nhận xét về sản phẩm, góc quay và các cảnh cần xử lý…"></textarea></label>`, label: 'Lưu kết luận từng cảnh', run: async () => {
        const note = $('workflowVisualNote').value.trim();
        if (!note) throw new Error('Điền ghi nhận khi duyệt hình.');
        const decisions = data.items.map(item => {
          const image = $('workflowDialogBody').querySelector(`[data-review-image="${item.shot_index}"]`);
          if (!image.complete || !image.naturalWidth) throw new Error(`Ảnh cảnh ${item.shot_index} chưa tải xong; cuộn xem đủ bộ ảnh trước khi duyệt.`);
          const choice = $('workflowDialogBody').querySelector(`[data-visual-decision="${item.shot_index}"]`).value;
          if (!choice) throw new Error(`Chọn kết luận cho cảnh ${item.shot_index}.`);
          return {shot_index: item.shot_index, matches_product: choice === 'match'};
        });
        const result = await api('/api/editor/review/visual', {...context(), job_id: jobId, expected_revision: data.revision, evidence_fingerprint: data.evidence_fingerprint, confirmed: true, note, decisions});
        await refreshBuildLogsOnly(); await pollTasks(); showToast(result.message);
      }});
    } catch (error) { showToast(error.message); }
  }

  function subtitleReviewMarkup(subtitles) {
    if (!subtitles?.manual_count) return '';
    const time = value => {
      const seconds = Math.max(0, Number(value) || 0) / 1000000;
      return `${Math.floor(seconds / 60)}:${(seconds % 60).toFixed(2).padStart(5, '0')}`;
    };
    return `<details class="workflow-review-difference"><summary>⚠ ${escape(subtitles.manual_count)} cụm phụ đề cần sửa tay · draft đã tạo</summary><p>Mở draft trong CapCut, tìm marker “SUNNY · PHỤ ĐỀ CẦN SỬA” trên timeline và chỉnh clip chữ tại mốc tương ứng. Marker không xuất hiện trong video; audio và mốc từ gốc giữ nguyên.</p>${(subtitles.review_items || []).map(item => `<article class="workflow-review-difference"><b>${time(item.start_us)} → ${time(item.start_us + item.duration_us)}</b><p>${escape(item.text || 'Thiếu chữ hoặc mốc phụ đề')}</p><small>${escape((item.reasons || []).join(' · '))}</small></article>`).join('')}</details>`;
  }

  function projectActions(project) {
    const args = atelierInlineArgs(project.job_id, project.draft_name);
    const local = localExecution();
    const direct = currentLiveState?.client_on_server && project.can_handoff && project.local_available && project.can_server_handoff;
    const note = project.handoff_pending ? 'Đang đối chiếu biên nhận. Giữ bản NAS và tải lại kết quả trước khi thao tác tiếp.'
      : project.foreign_device ? 'Bản dựng từ PC khác: ' + (project.device_name || 'xem thông tin máy ở lịch sử') + '. Draft cục bộ của máy đó không nằm trên PC này.'
      : project.can_retry_nas ? 'Draft đã có trên CapCut PC này. NAS chưa đồng bộ; lưu và đóng dự án rồi bấm Gửi lại NAS.'
      : project.job_state === 'excluded' ? 'Bản cũ đã được thay thế; giữ lịch sử để đối chiếu.'
      : !project.can_download ? 'Chưa tìm thấy draft NAS. Kiểm tra kết nối và tải lại kết quả.'
      : project.last_handoff_at ? 'Đã nhận bản sửa ' + atelierDisplayDate(project.last_handoff_at, true) + ' · bản trước giữ trong _VERSIONS. Bản sửa vẫn cần duyệt trước khi xuất.'
      : local ? 'Mở draft trong CapCut PC này để chỉnh. Lưu và đóng dự án rồi gửi bản sửa lên NAS; không cần gửi ZIP vòng lại chính PC này.'
      : 'Tải về PC riêng → chỉnh trong CapCut → gom đủ media và gửi ZIP. Draft sẵn sàng chưa đồng nghĩa đã duyệt hoặc đã xuất video.';
    return `${lifecycleMarkup(project.workflow)}${subtitleReviewMarkup(project.workflow?.subtitles)}${project.workflow?.subtitles?.warning ? `<p class="atelier-handoff-note">${escape(project.workflow.subtitles.warning)}</p>` : ''}<div class="atelier-handoff-actions">${project.can_handoff ? `<button type="button" class="btn-3d" onclick="SunnyWorkflow.reviewVisual(${atelierInlineArgs(project.job_id)})">Duyệt hình từng cảnh</button>` : ''}${window.SunnyWorkstation?.projectActions?.(project) || ''}<button type="button" class="btn-3d btn-secondary-3d" ${project.can_download ? '' : 'disabled'} onclick="SunnyWorkflow.download(${args})">${local ? 'Tải ZIP dự phòng' : 'Tải gói draft'}</button>${!local ? `<button type="button" class="btn-3d btn-primary-3d" ${project.can_handoff ? '' : 'disabled'} onclick="SunnyWorkflow.pickZip(${args})">Gửi ZIP bản sửa từ PC này</button>` : ''}${direct ? `<button type="button" class="btn-3d btn-primary-3d" onclick="syncPcDraftToNasUI(${args})">${local ? 'Gửi bản sửa từ CapCut PC này' : 'Bản CapCut trên máy chủ…'}</button>` : ''}</div><p class="atelier-handoff-note">${escape(note)}</p>${project.nas_sync_error && project.can_retry_nas ? `<p class="workflow-warning">${escape(project.nas_sync_error)}</p>` : ''}${project.local_sync_status === 'failed' ? `<p class="workflow-warning">Bản cục bộ chưa đồng bộ; draft NAS vẫn còn để tải về. ${escape(project.local_sync_error || '')}</p>` : ''}`;
  }

  async function download(jobId, draftName) {
    const data = {...context(), job_id: jobId};
    await confirmAction({title: 'Lấy draft về PC của anh', body: `<p><b>${escape(draftName || 'Dự án CapCut')}</b></p><ol><li>Tải ZIP, giải nén và chép thư mục draft vào <code>%LOCALAPPDATA%\\CapCut\\User Data\\Projects\\com.lveditor.draft</code> trên PC của anh; mở lại CapCut.</li><li>Giữ tệp <code>SUNNY_HANDOFF.json</code>. Khi chỉnh xong, lưu và đóng dự án; gom các media đã thêm vào thư mục draft rồi nén lại toàn bộ thư mục.</li><li>Chọn “Gửi ZIP bản sửa từ PC này” để kiểm tra và bàn giao lên NAS. Gói cũ sẽ bị chặn nếu NAS đã có bản mới hơn.</li></ol><p>Nút này chuẩn bị gói có media để tải về; không mở CapCut hay ghi vào ổ đĩa của máy LAN.</p>`, label: 'Chuẩn bị & tải gói ZIP', run: async status => {
      status.textContent = 'Đang đóng gói draft và media. Thời gian tùy dung lượng nguồn…';
      const result = await api('/api/editor/handoff/package', data);
      const link = document.createElement('a');
      link.href = result.download_url;
      link.download = (draftName || 'SunnyGems-draft') + '.zip';
      document.body.append(link);
      link.click();
      link.remove();
      showToast('Gói đã sẵn sàng. Theo dõi tải xuống trong trình duyệt rồi giải nén trên PC của anh.');
    }});
  }

  function pickZip(jobId) {
    if (transferBusy) { showToast('Đang kiểm tra một gói draft. Chờ xong trước khi gửi gói khác.'); return; }
    zipJob = jobId;
    $('workflowZipInput').value = '';
    $('workflowZipInput').click();
  }

  function uploadZip(file, status) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', '/api/editor/handoff/upload');
      xhr.setRequestHeader('Content-Type', 'application/zip');
      xhr.setRequestHeader('X-File-Name', encodeURIComponent(file.name));
      xhr.timeout = 0;
      xhr.upload.onprogress = event => {
        if (event.lengthComputable) status.textContent = `Đang tải ZIP ${Math.round(event.loaded * 100 / event.total)}% · chưa thay đổi NAS`;
      };
      xhr.onload = () => {
        try {
          const data = JSON.parse(xhr.responseText);
          if (xhr.status >= 400 || !data.ok) throw new Error(data.error || 'Gói ZIP chưa được nhận đủ.');
          resolve(data);
        } catch (error) { reject(error); }
      };
      xhr.onerror = () => reject(new Error('Kết nối tải ZIP bị gián đoạn; bản NAS chưa thay đổi. Chọn ZIP và thử lại.'));
      xhr.onabort = () => reject(new Error('Đã hủy tải gói. Bản NAS giữ nguyên.'));
      $('workflowTransferCancel').onclick = () => xhr.abort();
      xhr.send(file);
    });
  }

  async function receiveZip() {
    const file = $('workflowZipInput').files[0];
    if (!file) return;
    if (!file.name.toLowerCase().endsWith('.zip') || file.size > 8 * 1024 ** 3) { showToast('Chọn ZIP dự án tối đa 8 GB.'); return; }
    const data = {...context(), job_id: zipJob};
    transferBusy = true;
    $('workflowTransfer').hidden = false;
    $('workflowTransferCancel').hidden = false;
    const status = $('workflowTransferStatus');
    status.textContent = 'Đang gửi gói draft · chưa thay đổi NAS';
    try {
      const upload = await uploadZip(file, status);
      $('workflowTransferCancel').hidden = true;
      status.textContent = 'Đang kiểm tra ZIP, media, đúng dự án và phiên bản NAS…';
      const preview = await api('/api/editor/handoff/preview', {...data, upload_id: upload.upload_id});
      status.textContent = 'Kiểm tra gói hoàn tất; đang chờ xác nhận bàn giao.';
      const applied = await confirmHandoff(data, preview);
      status.textContent = applied ? 'Đã nhận bản sửa trên NAS; phiên bản trước được giữ lại.' : 'Chưa xác nhận bàn giao. Bản NAS giữ nguyên.';
    } catch (error) { status.textContent = error.message; }
    finally { transferBusy = false; $('workflowTransferCancel').hidden = true; }
  }

  async function confirmHandoff(data, preview) {
    return confirmAction({title: 'Xác nhận nhận bản sửa lên NAS', body: `<p><b>${escape(preview.draft_name)}</b></p><dl class="atelier-file-properties"><dt>Bản gửi</dt><dd>${escape(preview.source_label)}</dd><dt>Đã kiểm tra</dt><dd>${preview.file_count} tệp · ${preview.duration_seconds} giây timeline</dd></dl><p>${escape(preview.message)}</p><p>Lưu và đóng dự án CapCut trước khi xác nhận. Nếu nguồn hoặc NAS đổi, thao tác sẽ dừng để kiểm tra lại.</p>`, label: 'Nhận bản sửa & giữ phiên bản trước', run: async () => {
      const result = await api('/api/editor/handoff/apply', {...data, confirmation_key: preview.confirmation_key});
      await refreshBuildLogsOnly();
      showToast(result.message);
    }});
  }

  async function serverHandoff(jobId) {
    try {
      const data = {...context(), job_id: jobId};
      const preview = await api('/api/editor/handoff/server-preview', data);
      await confirmHandoff(data, preview);
    } catch (error) { showToast(error.message); }
  }

  async function cleanup() {
    try {
      const data = context();
      const preview = await api('/api/editor/cleanup/preview', data);
      await confirmAction({title: `Cất ${preview.count} nháp máy chủ chưa sửa`, body: `<p>${escape(preview.message)}</p>${preview.count ? `<ul>${preview.items.map(item => `<li>${escape(item.name)}</li>`).join('')}</ul>` : '<p>Không có nháp phù hợp để cất. Nháp không rõ nguồn hoặc đã chỉnh sửa được giữ nguyên.</p>'}<p>Lịch sử dựng được giữ lại để đối chiếu. Đây không phải thao tác trên CapCut riêng của các máy LAN.</p>`, label: 'Xác nhận cất vào kho dự phòng', run: preview.count ? async () => {
        const result = await api('/api/editor/cleanup/apply', {...data, confirmation_key: preview.confirmation_key});
        await refreshBuildLogsOnly();
        showToast(result.message);
      } : null});
    } catch (error) { showToast(error.message); }
  }

  function stateChanged() {
    document.querySelectorAll('[onclick="openDraftsDirLive()"], [onclick="checkCapCutEnvLive()"]').forEach(button => {
      button.disabled = !currentLiveState?.client_on_server;
      button.title = currentLiveState?.client_on_server ? 'Thao tác trên máy chủ đang chạy tool' : 'PC LAN dùng Tải gói draft để chỉnh trong CapCut riêng.';
    });
    scheduleCheck();
    pollTasks();
  }

  window.SunnyWorkflow = {reviewVisual, confirmAction, start, source, renderReadiness, scheduleCheck, stateChanged, projectActions, download, pickZip, serverHandoff, cleanup, isBusy: () => transferBusy || modalBusy};
  document.addEventListener('change', event => {
    if (event.target.matches('#workflowZipInput')) receiveZip();
    if (event.target.matches('.real-content-chk, #atelierSelectAll, #strictSkuMatchChk, #smartAudioTrimChk, #shootDateInput, #editorProjectRoot')) scheduleCheck();
  });
  document.addEventListener('input', event => {
    if (event.target.matches('#buildMinShotInput, #buildTargetShotInput, #buildMaxShotInput')) scheduleCheck();
  });
  document.addEventListener('click', event => {
    if (event.target.closest('[data-workflow-check]')) checkSources().catch(error => showToast(error.message));
    if (event.target.closest('[data-workflow-retry]')) retrySelection();
    if (event.target.closest('#transitionPoolGrid .chip-3d, [onclick="applyQuick3to5sBuildInputs()"]')) scheduleCheck();
  });
  $('workflowDialog').addEventListener('cancel', event => { if (modalBusy) event.preventDefault(); });
})();
