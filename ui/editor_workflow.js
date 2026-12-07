(() => {
  'use strict';

  const $ = id => document.getElementById(id);
  const escape = value => escHtml(value);
  const localExecution = () => document.documentElement.dataset.studioMode === 'editor-local';
  const finished = new Set(['success', 'partial', 'failed', 'interrupted']);
  const previewable = new Set(['pc_review', 'ready_wait_export', 'export_requested', 'exported']);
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
  let previewSnapshot = null;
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
    const st = currentLiveState || {};
    const swRev = st.source_workspace?.revision ?? st.product_scope?.inventory?.revision ?? 0;
    const links = st.source_workspace?.links || {};
    const intents = st.product_scope?.intents || {};
    const contentsSig = (st.contents || []).map(c => {
      const cid = c.content_id;
      const lnk = links[cid];
      const intent = intents[cid];
      const linkSig = lnk ? `${lnk.revision || 0}:${(lnk.source_hashes || []).length}:${lnk.payload_fingerprint || ''}` : '0';
      const intentSig = intent ? `${intent.state || ''}:${intent.revision || 0}:${(intent.record?.intent?.source_hashes || []).length}:${intent.record?.intent?.primary_sku_id || ''}` : '0';
      return `${cid}:${c.updated_at || ''}:${c.has_audio ? 1 : 0}:${linkSig}:${intentSig}`;
    }).join('|');
    const intentCount = Object.keys(intents).length;
    return JSON.stringify([command(), st.settings_summary?.fingerprint || '', swRev, (st.metadata_index?.items || []).length, (st.skus || []).length, intentCount, contentsSig]);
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

  function source(content, precomputedSig = null) {
    if (content.has_audio === false) return {state: 'audio', label: 'Chờ audio', detail: 'Gắn audio tại Content.', count: 0};
    const sig = precomputedSig !== null ? precomputedSig : signature();
    const row = quote && quoteSignature === sig ? quote.items.find(item => item.content_id === content.content_id) : null;
    if (!row) return {state: 'unscanned', label: 'Chưa kiểm tra nguồn', detail: 'Đối chiếu SKU, thuộc tính và ngày quay trên máy chạy Editor.', count: 0};
    return {state: row.state === 'ready' ? 'available' : row.state === 'warning' ? 'short' : 'missing', label: row.state === 'ready' ? 'Có nguồn khớp' : row.state === 'needs_confirmation' ? 'Chờ xác nhận sản phẩm' : row.state === 'review_draft' ? 'Dựng nháp · xem lại B-roll' : 'Chưa đủ điều kiện', detail: [row.sku_id, ...Object.values(row.required_attributes || {}), row.detail].filter(Boolean).join(' · '), count: row.count || 0};
  }

  function updateSourceLabels() {
    const currentSig = signature();
    const byId = new Map((currentLiveState?.contents || []).map(item => [item.content_id, item]));
    document.querySelectorAll('.real-content-chk').forEach(input => {
      const content = byId.get(input.value) || {};
      const value = source(content, currentSig);
      const text = input.closest('.sw-profile-row, .atelier-record')?.querySelector('.atelier-record-source');
      if (text) { text.dataset.state = value.state; text.innerHTML = `<b>${escape(value.label)}</b> · ${escape(value.detail)}`; }
    });
  }

  function renderReadiness() {
    if (window.SunnyUiInspector?.getState?.().previewMode) return;
    const box = $('atelierBuildReadiness');
    const button = $('btnBuildRealCapcut');
    const selected = command().content_ids.length;
    const ready = $('atelierConnection').dataset.state === 'ready';
    const active = taskRoot === context().project_root && task && !finished.has(task.status);
    const valid = quote && quoteSignature === signature();
    if (button) {
      button.disabled = !ready || !selected || checking || active || (valid && !quote.ready_count);
      button.textContent = active ? 'Đang dựng · xem tiến độ bên dưới ↓' : !ready ? 'Chờ tải dữ liệu' : checking ? 'Đang đối chiếu ngầm…' : selected ? `🚀 Dựng lô ${selected} bài Audio 100% →` : 'Chọn bài có audio để dựng lô';
    }
    if (!box) return;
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
    box.innerHTML = `<h3>Đối chiếu trước khi dựng</h3><div class="atelier-readiness-counts"><span><strong>${quote.production_ready_count || 0}/${quote.items.length}</strong> có nguồn đúng</span><span><strong>${quote.blocked_count}</strong> bị chặn</span></div><p>${quote.review_draft_count || 0} hồ sơ sẽ dựng bằng video trong giỏ và đánh dấu cảnh minh họa cần xem lại. Giữ audio/phụ đề; không mượn video sản phẩm khác. Chỉ hồ sơ thiếu audio/bị lỗi mới bỏ qua.</p>${quote.fallback_count ? `<p class="workflow-warning">${quote.fallback_count} hồ sơ đề xuất SKU khác: chỉ dựng sau khi anh xác nhận trong bước tiếp theo.</p>` : ''}<details class="atelier-flow-details"><summary>Xem từng hồ sơ · ${quote.items.length}</summary><ul class="workflow-preflight-list">${quote.items.map(row => `<li data-status="${row.state}"><b>${escape(row.title)}</b><span>${escape(row.sku_id || 'Chưa xác định SKU')}${row.fallback ? ' · SKU dự phòng' : ''}</span><small>${escape(row.detail)}</small><button type="button" class="atelier-text-action" data-product-intent="${escape(row.content_id)}">Xác nhận / chỉnh sản phẩm</button></li>`).join('')}</ul></details><div class="atelier-readiness-links"><button type="button" class="atelier-text-action" data-workflow-check>Kiểm tra lại</button><button type="button" class="atelier-text-action" onclick="openAtelierBrollLibrary()">Mở kho B-roll →</button></div>`;
    if (detailsOpen) box.querySelector('details').open = true;
  }

  function scheduleCheck() {
    clearTimeout(debounce);
    if (window.SunnyUiInspector?.getState?.().previewMode) return;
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

  function invalidate(opts = {}) {
    clearTimeout(debounce);
    quote = null;
    quoteSignature = '';
    checkedAt = 0;
    checkError = '';
    checkSequence += 1;
    checking = false;
    renderReadiness();
    if (opts.checkNow && $('atelierConnection')?.dataset.state === 'ready' && command().content_ids.length) {
      return checkSources().catch(() => {});
    }
    scheduleCheck();
    return Promise.resolve();
  }

  async function checkSources() {
    clearTimeout(debounce);
    if (window.SunnyUiInspector?.getState?.().previewMode) return;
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
    if (window.SunnyUiInspector?.getState?.().previewMode) {
      showToast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
      return;
    }
    try {
      if (!quote || !quote.ready_count || quote.blocked_count > 0 || quoteSignature !== signature() || Date.now() - checkedAt > 240000) await checkSources();
      if (!quote || !quote.ready_count) {
        const firstBlocked = (quote?.items || []).find(r => r && r.state === 'blocked');
        let reason;
        if (firstBlocked) {
          const bStatus = window.SunnySources?.basketStatus?.(firstBlocked.content_id);
          if (bStatus?.hasUncommitted) {
            reason = `Chưa dựng được "${firstBlocked.title || firstBlocked.content_id}": Đang có ${bStatus.draftCount} video trong nháp trình duyệt nhưng chưa lưu lên NAS. Hãy bấm "✓ Xác nhận dùng B-roll này" → "Xác nhận & bắt đầu" trước khi dựng.`;
          } else if (firstBlocked.detail) {
            reason = `Chưa dựng được "${firstBlocked.title || firstBlocked.content_id}": ${firstBlocked.detail}`;
          } else {
            reason = 'Chưa có bài đủ điều kiện để dựng lô.';
          }
        } else {
          reason = !quote?.items?.length ? 'Chưa có bài có audio nào được chọn trong Danh sách bài để dựng.' : 'Chưa có bài đủ điều kiện để dựng lô.';
        }
        showToast(reason);
        return;
      }
      const data = command(), quoted = quote;
      const result = await api('/api/editor/build/start', {...data, fallback_confirmed: false, request_id: requestId(), confirmation_key: quoted.confirmation_key});
      task = result.task; taskRoot = context().project_root; renderTask(); renderReadiness();
      $('workflowTaskPanel').scrollIntoView({behavior: 'smooth', block: 'nearest'}); pollTasks();
    } catch (error) { showToast(error.message); }
  }

  function lifecycleMarkup(workflow) {
    if (!workflow) return '';
    return `<div class="workflow-stages" aria-label="Trạng thái từng bước">${workflow.stages.map(stage => `<span class="workflow-stage" data-ready="${stage.ready}">${escape(stage.label)}</span>`).join('')}</div>`;
  }

  function computeTaskProgress(t) {
    const rows = t?.items || [];
    const logCount = (t?.logs || []).length;
    if (!rows.length) {
      const doneState = finished.has(t?.status);
      return {
        pct: doneState ? 100 : 18,
        stageLabel: labels[t?.status] || t?.status || 'Chờ xử lý',
      };
    }
    const perRow = rows.map(row => {
      if (row.state === 'success' || row.state === 'blocked' || row.state === 'failed') return 100;
      if (row.state === 'building') return Math.min(92, 66 + Math.min(26, logCount * 2));
      if (row.state === 'planned') return 48;
      if (row.state === 'planning') return Math.min(40, 26 + Math.min(14, logCount * 2));
      return 12;
    });
    const avg = Math.round(perRow.reduce((a, b) => a + b, 0) / rows.length);
    const pct = t.status === 'success' ? 100 : Math.max(8, Math.min(100, avg));
    const activeRow = rows.find(row => !['success', 'blocked', 'failed'].includes(row.state));
    const stageLabel = activeRow
      ? (labels[activeRow.state] || activeRow.state)
      : (labels[t.status] || t.status);
    return { pct, stageLabel };
  }

  function renderTask() {
    const panel = $('workflowTaskPanel');
    panel.hidden = !task;
    if (!task) {
      taskRenderKey = '';
      panel.removeAttribute('data-task-id');
      window.dispatchEvent(new CustomEvent('sunny:workflow-progress', { detail: { active: false, pct: 0, stageLabel: '' } }));
      return;
    }
    const rows = task.items || [];
    const done = rows.filter(row => ['success', 'blocked', 'failed'].includes(row.state)).length;
    const { pct, stageLabel } = computeTaskProgress(task);
    const renderKey = [task.task_id, task.updated_at, task.status, task.lifecycle_revision, context().production_date, pct, stageLabel].join('|');
    if (taskRenderKey === renderKey) return;
    taskRenderKey = renderKey;
    const logsOpen = !!panel.querySelector('details')?.open;
    const logScroll = panel.querySelector('pre')?.scrollTop || 0;
    const successes = rows.filter(row => row.state === 'success').length;
    const incomplete = rows.some(row => ['failed', 'blocked'].includes(row.state));
    const terminal = finished.has(task.status);
    const headHtml = `<div class="atelier-flow-subheading"><div><p class="atelier-eyebrow">Tiến độ thật · lưu trên ${localExecution() ? 'PC này' : 'máy chủ'}</p><h2>${escape(labels[task.status] || task.status)}</h2><p class="atelier-caption">Ngày ${escape(task.production_date)} · ${successes}/${rows.length} draft đã tạo${rows.some(row => row.workflow?.snapshot_only) ? " · NAS / PC: đối chiếu tại mục bàn giao" : ` · ${rows.filter(row => row.workflow?.nas_synced).length} bản trên NAS`}${terminal ? '' : ' · tải lại trang vẫn theo dõi được'}</p></div><span class="badge-3d ${task.status === 'success' ? 'badge-stock' : 'badge-need'}" role="status">${done}/${rows.length} đã xử lý · ${pct}%</span></div>`;
    const bodyHtml = `${task.error ? `<p class="workflow-warning">${escape(task.error)}</p>` : ''}<ol class="workflow-task-list">${rows.map(row => `<li data-status="${escape(row.state)}"><span><b>${escape(row.title || row.content_id)}</b><small>${escape(row.message || (row.state === 'blocked' ? row.detail : row.state === 'success' ? 'Draft sẵn sàng để kiểm tra trong CapCut; chưa xác nhận xuất video.' : ''))}</small>${lifecycleMarkup(row.workflow)}</span><span class="workflow-state">${escape(labels[row.state] || row.state)}</span></li>`).join('')}</ol>${terminal && incomplete ? '<button type="button" class="btn-3d" data-workflow-retry>Chọn các hồ sơ chưa hoàn tất để thử lại</button>' : ''}<details class="atelier-flow-details workflow-task-log"><summary>Nhật ký · ${(task.logs || []).length} bước</summary><pre>${escape((task.logs || []).join('\n') || 'Đang chờ máy chủ nhận việc…')}</pre></details><p class="atelier-caption">Lượt ${escape(task.task_id.slice(0, 8))} · ${escape(atelierDisplayDate(task.updated_at, true))}${task.production_date !== context().production_date ? ' · khác ngày đang mở' : ''}</p>`;

    const existingHead = panel.dataset.taskId === task.task_id ? panel.querySelector('.wf-task-head') : null;
    const existingProgWrap = panel.dataset.taskId === task.task_id ? panel.querySelector('.wf-progress-wrap') : null;
    const existingBody = panel.dataset.taskId === task.task_id ? panel.querySelector('.wf-task-body') : null;
    if (existingHead && existingProgWrap && existingBody) {
      existingHead.innerHTML = headHtml;
      const prog = existingProgWrap.querySelector('progress.workflow-progress');
      if (prog) {
        prog.max = 100;
        prog.value = pct;
        prog.dataset.stageLabel = stageLabel;
        prog.dataset.taskStatus = task.status;
        prog.setAttribute('aria-label', `Tiến độ dựng video (${pct}%)`);
      }
      existingBody.innerHTML = bodyHtml;
    } else {
      panel.dataset.taskId = task.task_id;
      panel.innerHTML = `<div class="wf-task-head">${headHtml}</div><div class="wf-progress-wrap"><progress class="workflow-progress" max="100" value="${pct}" data-stage-label="${escape(stageLabel)}" data-task-status="${escape(task.status)}" aria-label="Tiến độ dựng video (${pct}%)"></progress></div><div class="wf-task-body">${bodyHtml}</div>`;
    }
    if (logsOpen && panel.querySelector('details')) panel.querySelector('details').open = true;
    const preEl = panel.querySelector('pre');
    if (preEl) preEl.scrollTop = logScroll;
    window.dispatchEvent(new CustomEvent('sunny:workflow-progress', {
      detail: { active: true, taskId: task.task_id, pct, stageLabel, status: task.status, done, total: rows.length }
    }));
  }

  async function pollTasks() {
    clearTimeout(pollTimer);
    if (window.SunnyUiInspector?.getState?.().previewMode) {
      return;
    }
    if (!currentLiveState) return;
    const root = context().project_root;
    const sequence = ++pollSequence;
    try {
      const data = await api('/api/editor/build/tasks?project_root=' + encodeURIComponent(root));
      if (window.SunnyUiInspector?.getState?.().previewMode) return;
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
        if (window.SunnyUiInspector?.getState?.().previewMode) return;
        await window.SunnyEmbeddedTimeline?.loadFromServer?.();
        if (window.SunnyUiInspector?.getState?.().previewMode) return;
        if (window._autoOpenTimelineOnBuildDone) {
          window._autoOpenTimelineOnBuildDone = false;
          if (task.status === 'completed' || (task.items || []).some(row => row.state === 'done' || row.state === 'completed')) {
            window.SunnyModes?.switchMode?.('timeline');
          }
        }
      }
      $('workflowConnectionStatus').textContent = '';
    } catch (error) {
      if (window.SunnyUiInspector?.getState?.().previewMode) return;
      $('workflowConnectionStatus').textContent = 'Mất kết nối tiến độ. Lượt đã nhận vẫn chạy trên ' + (localExecution() ? 'PC này' : 'máy chủ') + '; đang thử kết nối lại.';
    } finally {
      if (window.SunnyUiInspector?.getState?.().previewMode) return;
      const hasActiveTask = !!(task && !finished.has(task.status));
      if (sequence === pollSequence && hasActiveTask && !document.hidden) {
        pollTimer = setTimeout(pollTasks, 2000);
      }
    }
  }
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && task && !finished.has(task.status)) pollTasks();
  });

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
    ($('m2ScriptListBox') || $('realBuildPacketsBox'))?.scrollIntoView({block: 'center', behavior: 'smooth'});
  }

  async function reviewVisual(jobId) {
    if (window.SunnyUiInspector?.getState?.().previewMode) {
      showToast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
      return;
    }
    try {
      showToast('Đang lấy bộ ảnh bằng chứng đúng phạm vi từng cảnh…');
      const data = await api('/api/editor/review/visual-context', {...context(), job_id: jobId});
      await confirmAction({title: 'Duyệt hình nguồn từng cảnh', body: `<p>Metadata chỉ xác nhận nhãn nguồn. Xem ảnh đầu/giữa/cuối và tự chọn kết luận từng cảnh; bước này không thay thế xem preview chuyển động trong CapCut.</p><div class="workflow-visual-grid">${data.items.map(item => `<article class="workflow-review-difference"><b>Cảnh ${item.shot_index} · ${item.placeholder ? "KHUNG CHỜ · cần thay nguồn" : item.source_fit === "nearest" ? "XEM LẠI B-ROLL · cảnh gần nhất" : escape(item.sku_id)}</b><p>${escape(item.file_name)} · ${(item.source_start_us / 1000000).toFixed(2)}s → ${((item.source_start_us + item.duration_us) / 1000000).toFixed(2)}s</p><img src="${escape(item.image_url)}" alt="Ảnh bằng chứng đầu, giữa và cuối cảnh ${item.shot_index}" loading="lazy" data-review-image="${item.shot_index}"><label>Kết luận hình ảnh<select data-visual-decision="${item.shot_index}"><option value="">Chọn sau khi xem bộ ảnh</option><option value="match">Khớp sản phẩm và nội dung cần quay</option><option value="reject">Chưa khớp, cần chọn lại nguồn</option></select></label></article>`).join('')}</div><label>Ghi nhận khi duyệt<textarea id="workflowVisualNote" maxlength="4000" placeholder="Nhận xét về sản phẩm, góc quay và các cảnh cần xử lý…"></textarea></label>`, label: 'Lưu kết luận từng cảnh', run: async () => {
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

  function previewUrl(project) {
    return localExecution() && document.documentElement.dataset.draftWorkspace === 'enabled'
      && !project.foreign_device && !project.handoff_pending
      && project.local_sync_status !== 'stale' && previewable.has(project.job_state)
      && /^[a-f0-9]{32}$/.test(project.job_id)
      ? `/editor/draft/${project.job_id}` : '';
  }

  function projectActions(project) {
    const args = atelierInlineArgs(project.job_id, project.draft_name);
    const local = localExecution();
    const href = previewUrl(project);
    const preview = href ? `<a class="btn-3d" href="${href}">Xem bài dựng</a>` : '';
    const handedOff = project.handoff_source === 'workbench' && Number.isInteger(project.handoff_workspace_revision)
      ? `Đã gửi NAS bản nháp #${project.handoff_workspace_revision}${project.handoff_source_name ? ' · ' + project.handoff_source_name : ''}` : '';
    const direct = currentLiveState?.client_on_server && project.can_handoff && project.local_available
      && project.can_server_handoff && project.local_sync_status !== 'stale' && !href;
    const note = project.handoff_pending ? 'Đang đối chiếu biên nhận. Giữ bản NAS và tải lại kết quả trước khi thao tác tiếp.'
      : project.foreign_device ? 'Bản dựng từ PC khác: ' + (project.device_name || 'xem thông tin máy ở lịch sử') + '. Draft cục bộ của máy đó không nằm trên PC này.'
      : project.local_sync_status === 'stale' ? [handedOff, 'Bản NAS mới hơn bản làm việc cũ. Mở bản CapCut vừa gửi hoặc tải bản mới từ NAS.'].filter(Boolean).join('. ')
      : project.can_retry_nas ? 'Draft đã có trên CapCut PC này. NAS chưa đồng bộ; lưu và đóng dự án rồi bấm Gửi lại NAS.'
      : project.job_state === 'excluded' ? 'Bản cũ đã được thay thế; giữ lịch sử để đối chiếu.'
      : !project.can_download ? 'Chưa tìm thấy draft NAS. Kiểm tra kết nối và tải lại kết quả.'
      : project.last_handoff_at ? 'Đã nhận bản sửa ' + atelierDisplayDate(project.last_handoff_at, true) + ' · bản trước giữ trong _VERSIONS. Bản sửa vẫn cần duyệt trước khi xuất.'
      : local ? 'Lưu và đóng dự án CapCut, rồi dùng Gửi NAS trong Bài dựng để chọn đúng bản đã sửa.'
      : 'Tải về PC riêng → chỉnh trong CapCut → gom đủ media và gửi ZIP. Draft sẵn sàng chưa đồng nghĩa đã duyệt hoặc đã xuất video.';
    return `${lifecycleMarkup(project.workflow)}${subtitleReviewMarkup(project.workflow?.subtitles)}${project.workflow?.subtitles?.warning ? `<p class="atelier-handoff-note">${escape(project.workflow.subtitles.warning)}</p>` : ''}<div class="atelier-handoff-actions">${preview}${project.can_handoff ? `<button type="button" class="btn-3d" onclick="SunnyWorkflow.reviewVisual(${atelierInlineArgs(project.job_id)})">Duyệt hình từng cảnh</button>` : ''}${window.SunnyWorkstation?.projectActions?.(project) || ''}<button type="button" class="btn-3d btn-secondary-3d" ${project.can_download ? '' : 'disabled'} onclick="SunnyWorkflow.download(${args})">${local ? 'Tải ZIP dự phòng' : 'Tải gói draft'}</button>${!local ? `<button type="button" class="btn-3d btn-primary-3d" ${project.can_handoff ? '' : 'disabled'} onclick="SunnyWorkflow.pickZip(${args})">Gửi ZIP bản sửa từ PC này</button>` : ''}${direct ? `<button type="button" class="btn-3d btn-primary-3d" onclick="syncPcDraftToNasUI(${args})">${local ? 'Gửi bản sửa từ CapCut PC này' : 'Bản CapCut trên máy chủ…'}</button>` : ''}</div><p class="atelier-handoff-note">${escape(note)}</p>${project.nas_sync_error && project.can_retry_nas ? `<p class="workflow-warning">${escape(project.nas_sync_error)}</p>` : ''}${project.local_sync_status === 'failed' ? `<p class="workflow-warning">Bản cục bộ chưa đồng bộ; draft NAS vẫn còn để tải về. ${escape(project.local_sync_error || '')}</p>` : ''}`;
  }

  async function download(jobId, draftName) {
    if (window.SunnyUiInspector?.getState?.().previewMode) {
      showToast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
      return;
    }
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
    if (window.SunnyUiInspector?.getState?.().previewMode) {
      showToast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
      return;
    }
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
    if (window.SunnyUiInspector?.getState?.().previewMode) {
      showToast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
      return;
    }
    try {
      const data = {...context(), job_id: jobId};
      const preview = await api('/api/editor/handoff/server-preview', data);
      await confirmHandoff(data, preview);
    } catch (error) { showToast(error.message); }
  }

  async function cleanup() {
    if (window.SunnyUiInspector?.getState?.().previewMode) {
      showToast('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
      return;
    }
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

  function capturePreviewSnapshot() {
    if (previewSnapshot) return;
    const panel = $('workflowTaskPanel');
    const transfer = $('workflowTransfer');
    const transferStatus = $('workflowTransferStatus');
    const transferCancel = $('workflowTransferCancel');
    const connStatus = $('workflowConnectionStatus');
    previewSnapshot = {
      task: task ? JSON.parse(JSON.stringify(task)) : null,
      taskRoot,
      taskRenderKey,
      panelHidden: panel ? panel.hidden : true,
      panelTaskId: panel ? (panel.getAttribute('data-task-id') || '') : '',
      panelHtml: panel ? panel.innerHTML : '',
      transferHidden: transfer ? transfer.hidden : true,
      transferStatusText: transferStatus ? transferStatus.textContent : '',
      transferCancelHidden: transferCancel ? transferCancel.hidden : true,
      connStatusText: connStatus ? connStatus.textContent : ''
    };
  }

  function previewSample(kind) {
    capturePreviewSnapshot();
    if (kind === 'workflow_progress') {
      const today = typeof editorToday === 'function' ? editorToday() : '2026-12-06';
      task = {
        task_id: 'preview_batch_01',
        status: 'running',
        production_date: today,
        updated_at: new Date().toISOString(),
        lifecycle_revision: 1,
        items: [
          { content_id: 'prev_c1', title: 'Nhẫn Kim Cương Moissanite 18K', state: 'success', message: 'Draft sẵn sàng kiểm tra trong CapCut.', workflow: { snapshot_only: false, nas_synced: true, stages: [{ label: 'Kịch bản', ready: true }, { label: 'B-roll', ready: true }, { label: 'Draft', ready: true }] } },
          { content_id: 'prev_c2', title: 'Lắc Tay Vàng Ý Luxury', state: 'building', message: 'Đang đóng gói chuyển cảnh & phụ đề…', workflow: { snapshot_only: false, nas_synced: false, stages: [{ label: 'Kịch bản', ready: true }, { label: 'B-roll', ready: true }, { label: 'Draft', ready: false }] } },
          { content_id: 'prev_c3', title: 'Bông Tai Ngọc Trai Classic', state: 'planned', message: 'Chờ bước đóng gói kế tiếp.', workflow: { snapshot_only: false, nas_synced: false, stages: [{ label: 'Kịch bản', ready: true }, { label: 'B-roll', ready: false }, { label: 'Draft', ready: false }] } }
        ],
        logs: [
          '[01] Phân tích audio & cắt khoảng lặng (Silero VAD)',
          '[02] Ghép 8 cảnh B-roll đạt chuẩn SKU + cân màu Studio',
          '[03] Chèn phụ đề nổi bật từ khóa & chuyển cảnh 350ms'
        ]
      };
      taskRenderKey = '';
      renderTask();
      const transfer = $('workflowTransfer');
      const transferStatus = $('workflowTransferStatus');
      const transferCancel = $('workflowTransferCancel');
      if (transfer) transfer.hidden = false;
      if (transferStatus) transferStatus.textContent = 'Đang xem trước trạng thái truyền/kiểm tra gói ZIP · chưa thay đổi NAS';
      if (transferCancel) transferCancel.hidden = true;
      return true;
    }
    if (kind === 'workflow_dialog') {
      const dialog = $('workflowDialog');
      if (!dialog) return false;
      if (!dialog.open) {
        $('workflowDialogTitle').textContent = 'Xác nhận bàn giao mẫu (Preview)';
        $('workflowDialogBody').innerHTML = '<p><b>Preview_Ring_18K_Draft</b></p><p class="atelier-caption">Đây là hộp thoại xem trước các trạng thái xác nhận quan trọng (nút xác nhận ghi thật đã được vô hiệu hóa an toàn trong chế độ Xem trước).</p>';
        $('workflowDialogStatus').textContent = 'Chế độ Xem trước UI ẩn — không thực hiện ghi NAS.';
        const confirm = $('workflowDialogConfirm');
        const cancel = $('workflowDialogCancel');
        if (confirm) { confirm.textContent = 'Xác nhận (Bị khóa ở Preview)'; confirm.disabled = true; }
        if (cancel) { cancel.disabled = false; cancel.onclick = () => dialog.close('cancel'); }
        dialog.returnValue = '';
        dialog.showModal();
      }
      return true;
    }
    if (kind === 'workflow_dialog_off') {
      const dialog = $('workflowDialog');
      if (dialog && dialog.open) {
        modalBusy = false;
        dialog.close('preview-reset');
      }
      return true;
    }
    return false;
  }

  function restoreLiveSnapshot() {
    const dialog = $('workflowDialog');
    if (dialog && dialog.open) {
      modalBusy = false;
      dialog.close('preview-reset');
    }
    if (!previewSnapshot) return;
    const snap = previewSnapshot;
    previewSnapshot = null;
    task = snap.task;
    taskRoot = snap.taskRoot;
    taskRenderKey = snap.taskRenderKey;
    const panel = $('workflowTaskPanel');
    if (panel) {
      panel.hidden = snap.panelHidden;
      if (snap.panelTaskId) panel.setAttribute('data-task-id', snap.panelTaskId);
      else panel.removeAttribute('data-task-id');
      panel.innerHTML = snap.panelHtml;
    }
    if (!task) {
      window.dispatchEvent(new CustomEvent('sunny:workflow-progress', { detail: { active: false, pct: 0, stageLabel: '' } }));
    } else {
      taskRenderKey = '';
      renderTask();
    }
    const transfer = $('workflowTransfer');
    const transferStatus = $('workflowTransferStatus');
    const transferCancel = $('workflowTransferCancel');
    const connStatus = $('workflowConnectionStatus');
    if (transfer) transfer.hidden = snap.transferHidden;
    if (transferStatus) transferStatus.textContent = snap.transferStatusText;
    if (transferCancel) transferCancel.hidden = snap.transferCancelHidden;
    if (connStatus) connStatus.textContent = snap.connStatusText;
  }

  window.SunnyWorkflow = {reviewVisual, confirmAction, start, pollTasks, source, renderReadiness, scheduleCheck, invalidate, stateChanged, previewUrl, projectActions, download, pickZip, serverHandoff, cleanup, previewSample, restoreLiveSnapshot, isBusy: () => transferBusy || modalBusy};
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
