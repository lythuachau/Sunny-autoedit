/* Sunny Studio — Toggleable Hidden-UI Inspector, Safe Preview Hooks & Guardrails */
(() => {
  'use strict';

  const PREVIEW_BLOCK_MSG = 'Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.';

  const _xmlEsc = s => String(s ?? '').replace(/[&<>"']/g, c => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&apos;'
  }[c]));

  const SVG_DATA_URI = (title, subtitle, width = 720, height = 1280) =>
    'data:image/svg+xml;utf8,' + encodeURIComponent(
      `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">` +
      `<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0d2638"/><stop offset="1" stop-color="#07111c"/></linearGradient></defs>` +
      `<rect width="${width}" height="${height}" fill="url(#bg)"/>` +
      `<rect x="36" y="36" width="${width - 72}" height="${height - 72}" rx="28" fill="none" stroke="#00c1cd" stroke-opacity="0.45" stroke-width="4" stroke-dasharray="14 10"/>` +
      `<text x="${width / 2}" y="${height / 2 - 20}" fill="#f7efe0" font-family="sans-serif" font-size="34" font-weight="700" text-anchor="middle">${_xmlEsc(title)}</text>` +
      `<text x="${width / 2}" y="${height / 2 + 28}" fill="#7ee8f0" font-family="sans-serif" font-size="22" text-anchor="middle">${_xmlEsc(subtitle)}</text>` +
      `</svg>`
    );

  const GROUP_META = {
    global: { id: 'global', label: 'Toàn cục (Header · Máy trạm · Tiến độ)' },
    tab1: { id: 'tab1', label: 'Tab 1 · Tạo & Dựng clip' },
    tab2: { id: 'tab2', label: 'Tab 2 · Timeline & Chỉnh sửa' },
    tab3: { id: 'tab3', label: 'Tab 3 · Tạo SRT ElevenLabs' },
    modal: { id: 'modal', label: 'Hộp thoại & Modal hệ thống' }
  };

  const activeTargets = new Set();
  const autoPrerequisites = new Set();
  const snapshotMap = new Map();
  const markedPreviewEls = new Map();
  const ephemeralLocalStorage = new Map();
  const ephemeralSessionStorage = new Map();

  let drawerOpen = false;
  let searchQuery = '';
  let filterGroup = 'all';
  let initialActiveTab = '';
  let isTearingDown = false;
  let guardsInstalled = false;

  const $ = id => document.getElementById(id);

  const esc = s => String(s ?? '').replace(/[&<>"']/g, m => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;'
  }[m]));

  function isPreviewMode() {
    return activeTargets.size > 0;
  }

  function currentStudioTab() {
    const tTimeline = $('modeTab_timeline');
    const tSrt = $('modeTab_srt');
    if (tTimeline?.getAttribute('aria-selected') === 'true') return 'timeline';
    if (tSrt?.getAttribute('aria-selected') === 'true') return 'srt';
    return 'create';
  }

  function switchStudioTab(tab, opts) {
    if (!tab || opts?.switchTab === false) return;
    if (currentStudioTab() !== tab && typeof window.SunnyModes?.switchMode === 'function') {
      window.SunnyModes.switchMode(tab);
    }
  }

  function syncGlassField() {
    try {
      const glass = window.AuraClash?.glass;
      if (!glass) return;
      glass.rectsDirty = true;
      requestAnimationFrame(() => {
        try {
          window.AuraClash?.glass?._syncPills?.();
        } catch (_) {}
      });
    } catch (_) {}
  }

  function markPreviewElements(targetId, els) {
    const arr = (Array.isArray(els) ? els : [els]).filter(Boolean);
    if (!arr.length) return;
    const prev = markedPreviewEls.get(targetId) || [];
    for (const el of arr) {
      if (el instanceof Element) {
        el.setAttribute('data-uii-preview', targetId);
        if (!prev.includes(el)) prev.push(el);
      }
    }
    markedPreviewEls.set(targetId, prev);
  }

  function unmarkPreviewElements(targetId) {
    const prev = markedPreviewEls.get(targetId);
    if (prev) {
      for (const el of prev) {
        try {
          if (el?.getAttribute?.('data-uii-preview') === targetId) {
            el.removeAttribute('data-uii-preview');
          }
        } catch (_) {}
      }
      markedPreviewEls.delete(targetId);
    }
    try {
      document.querySelectorAll(`[data-uii-preview="${CSS.escape(targetId)}"]`).forEach(el => {
        el.removeAttribute('data-uii-preview');
      });
    } catch (_) {}
  }

  function saveSnap(key, captureFn) {
    if (!snapshotMap.has(key)) {
      snapshotMap.set(key, captureFn());
    }
  }

  function popSnap(key) {
    if (!snapshotMap.has(key)) return undefined;
    const val = snapshotMap.get(key);
    snapshotMap.delete(key);
    return val;
  }

  function isApiMutation(method, rawUrl) {
    const upper = String(method || 'GET').toUpperCase();
    if (upper === 'GET' || upper === 'HEAD' || upper === 'OPTIONS') return false;
    let pathname = '';
    try {
      pathname = new URL(String(rawUrl || ''), window.location.href).pathname;
    } catch (_) {
      pathname = String(rawUrl || '');
    }
    return pathname.startsWith('/api/');
  }

  function installGlobalGuardrails() {
    if (guardsInstalled) return;
    guardsInstalled = true;

    // 1. Global non-destructive mutation guardrail on window.fetch
    if (typeof window.fetch === 'function') {
      const nativeFetch = window.fetch.bind(window);
      window.fetch = function guardedInspectorFetch(input, init) {
        if (isPreviewMode()) {
          const rawUrl = typeof input === 'string'
            ? input
            : (input && typeof input.url === 'string' ? input.url : String(input || ''));
          let method = 'GET';
          if (input && typeof input === 'object' && input.method) {
            method = String(input.method);
          }
          if (init && init.method) {
            method = String(init.method);
          }
          if (isApiMutation(method, rawUrl)) {
            window.showToast?.(PREVIEW_BLOCK_MSG);
            return Promise.resolve(new Response(
              JSON.stringify({ ok: false, preview_blocked: true, error: PREVIEW_BLOCK_MSG }),
              { status: 200, headers: { 'Content-Type': 'application/json' } }
            ));
          }
        }
        return nativeFetch(input, init);
      };
    }

    // 2. Global non-destructive mutation guardrail on XMLHttpRequest
    try {
      const xhrProto = window.XMLHttpRequest && window.XMLHttpRequest.prototype;
      if (xhrProto && !xhrProto.__sunnyInspectorWrapped) {
        xhrProto.__sunnyInspectorWrapped = true;
        const origOpen = xhrProto.open;
        const origSend = xhrProto.send;

        xhrProto.open = function openGuarded(method, url, ...rest) {
          this.__uiiMethod = String(method || 'GET').toUpperCase();
          this.__uiiUrl = String(url || '');
          return origOpen.call(this, method, url, ...rest);
        };

        xhrProto.send = function sendGuarded(body) {
          if (isPreviewMode() && isApiMutation(this.__uiiMethod, this.__uiiUrl)) {
            window.showToast?.(PREVIEW_BLOCK_MSG);
            const payload = JSON.stringify({ ok: false, preview_blocked: true, error: PREVIEW_BLOCK_MSG });
            try {
              Object.defineProperty(this, 'readyState', { configurable: true, get: () => 4 });
              Object.defineProperty(this, 'status', { configurable: true, get: () => 200 });
              Object.defineProperty(this, 'responseText', { configurable: true, get: () => payload });
              Object.defineProperty(this, 'response', { configurable: true, get: () => payload });
            } catch (_) {}
            queueMicrotask(() => {
              try { this.dispatchEvent(new Event('readystatechange')); } catch (_) {}
              try { this.dispatchEvent(new Event('load')); } catch (_) {}
              try { this.dispatchEvent(new Event('loadend')); } catch (_) {}
            });
            return;
          }
          return origSend.call(this, body);
        };
      }
    } catch (_) {}

    // 3. Storage isolation while previewMode is active
    try {
      const proto = window.Storage && window.Storage.prototype;
      if (proto && !proto.__sunnyInspectorWrapped) {
        proto.__sunnyInspectorWrapped = true;
        const origGet = proto.getItem;
        const origSet = proto.setItem;
        const origRemove = proto.removeItem;
        const origClear = proto.clear;

        const mapFor = target => {
          try {
            if (target === window.localStorage) return ephemeralLocalStorage;
            if (target === window.sessionStorage) return ephemeralSessionStorage;
          } catch (_) {}
          return null;
        };

        proto.getItem = function getItemGuarded(key) {
          const m = isPreviewMode() ? mapFor(this) : null;
          if (m && m.has(String(key))) {
            return m.get(String(key));
          }
          return origGet.call(this, key);
        };
        proto.setItem = function setItemGuarded(key, val) {
          const m = isPreviewMode() ? mapFor(this) : null;
          if (m) {
            m.set(String(key), String(val));
            return;
          }
          return origSet.call(this, key, val);
        };
        proto.removeItem = function removeItemGuarded(key) {
          const m = isPreviewMode() ? mapFor(this) : null;
          if (m) {
            m.set(String(key), null);
            return;
          }
          return origRemove.call(this, key);
        };
        proto.clear = function clearGuarded() {
          if (isPreviewMode() && mapFor(this)) return;
          return origClear.call(this);
        };
      }
    } catch (_) {}

    // 4. Native dialog/overlay close sync
    const syncMap = [
      ['sourceLibraryDialog', 'modal.source_library'],
      ['workflowDialog', 'modal.workflow_dialog'],
      ['atelierSkuDialog', 'modal.sku_dialog']
    ];
    syncMap.forEach(([dlgId, targetId]) => {
      const dlg = $(dlgId);
      if (dlg && !dlg.dataset.uiiCloseBound) {
        dlg.dataset.uiiCloseBound = '1';
        const onNativeClose = () => {
          if (!dlg.open && !isTearingDown && activeTargets.has(targetId)) {
            syncModalClosed(targetId);
          }
        };
        dlg.addEventListener('close', onNativeClose);
        if (typeof MutationObserver === 'function') {
          const dlgMo = new MutationObserver(onNativeClose);
          dlgMo.observe(dlg, { attributes: true, attributeFilter: ['open'] });
        }
      }
    });

    const zoomOverlay = $('importZoomOverlay');
    if (zoomOverlay && !zoomOverlay.dataset.uiiObsBound && typeof MutationObserver === 'function') {
      zoomOverlay.dataset.uiiObsBound = '1';
      const mo = new MutationObserver(() => {
        if (!isTearingDown && activeTargets.has('modal.import_zoom') && !zoomOverlay.classList.contains('open')) {
          syncModalClosed('modal.import_zoom');
        }
      });
      mo.observe(zoomOverlay, { attributes: true, attributeFilter: ['class'] });
    }
  }

  function hasActiveTab2Subtargets(excludingId = '') {
    return ['tab2.timeline_populated', 'tab2.inspector_drawer', 'tab2.lint_drawer', 'tab2.popover_add', 'tab2.inline_text_ctx', 'tab2.swap_modal']
      .some(id => id !== excludingId && activeTargets.has(id));
  }

  function hasActiveTab3Targets(excludingId = '') {
    return ['tab3.quota_and_drafts', 'tab3.tracks_lanes', 'tab3.running_progress', 'tab3.waveform_cues', 'tab3.advanced_raw_srt']
      .some(id => id !== excludingId && activeTargets.has(id));
  }

  function hasActiveSourceTargets(excludingId = '') {
    return ['tab1.broll_basket', 'tab1.nas_drawer', 'modal.source_library']
      .some(id => id !== excludingId && activeTargets.has(id));
  }

  // =========================================================================
  // 29 INSPECTOR TARGET DEFINITIONS (SPEC §6.2)
  // =========================================================================
  const TARGETS = [
    // --- GLOBAL (4) ---
    {
      id: 'global.env_panel',
      group: 'global',
      tab: 'global',
      label: 'Bảng Máy trạm · Pairing & Admin',
      description: 'Mở card Máy trạm (#atelierEnvironmentBody) cùng khối Ghép đôi (#wsPairing) và Nguồn cập nhật nâng cao (#wsAdmin).',
      apply() {
        const toggle = $('atelierEnvironmentToggle');
        const body = $('atelierEnvironmentBody');
        const pair = $('wsPairing');
        const admin = $('wsAdmin');
        const badge = $('wsBadge');
        const msg = $('wsMessage');
        const srv = $('wsServerUpdate');
        saveSnap('global.env_panel', () => ({
          expanded: toggle?.getAttribute('aria-expanded') || 'false',
          bodyHidden: body ? body.hidden : true,
          bodyInert: body ? body.inert : true,
          bodyMotion: body?.dataset.motionState || 'closed',
          pairHidden: pair ? pair.hidden : true,
          pairHtml: pair ? pair.innerHTML : '',
          adminHidden: admin ? admin.hidden : true,
          adminOpen: admin ? admin.open : false,
          badgeText: badge ? badge.textContent : '',
          msgText: msg ? msg.textContent : '',
          srvHtml: srv ? srv.innerHTML : ''
        }));
        if (toggle) toggle.setAttribute('aria-expanded', 'true');
        if (body) {
          body.hidden = false;
          body.inert = false;
          body.dataset.motionState = 'open';
          body.style.height = '';
        }
        if (badge) badge.textContent = '● Sẵn sàng · Preview PC';
        if (msg) msg.textContent = 'Đang xem trước trạng thái Máy trạm, Ghép đôi & Cấu hình máy chủ.';
        if (pair) {
          pair.hidden = false;
          pair.innerHTML = '<p><b>PC-STUDIO-02</b> đang yêu cầu liên kết (Xem trước).</p><label for="wsPairCodePreview">Mã ghép đôi dùng một lần:</label><input id="wsPairCodePreview" class="input-3d mono" readonly value="SNY-4829-PRV">';
        }
        if (admin) {
          admin.hidden = false;
          admin.open = true;
        }
        if (srv) {
          srv.innerHTML = '<p class="atelier-caption">Máy chủ Preview · Sẵn sàng kiểm tra bản phát hành nội bộ.</p>';
        }
        markPreviewElements('global.env_panel', [body, pair, admin]);
      },
      teardown() {
        const snap = popSnap('global.env_panel');
        if (snap) {
          const toggle = $('atelierEnvironmentToggle');
          const body = $('atelierEnvironmentBody');
          const pair = $('wsPairing');
          const admin = $('wsAdmin');
          const badge = $('wsBadge');
          const msg = $('wsMessage');
          const srv = $('wsServerUpdate');
          if (toggle) toggle.setAttribute('aria-expanded', snap.expanded);
          if (body) {
            body.hidden = snap.bodyHidden;
            body.inert = snap.bodyInert;
            body.dataset.motionState = snap.bodyMotion;
            body.style.height = '';
          }
          if (pair) { pair.hidden = snap.pairHidden; pair.innerHTML = snap.pairHtml; }
          if (admin) { admin.hidden = snap.adminHidden; admin.open = snap.adminOpen; }
          if (badge) badge.textContent = snap.badgeText;
          if (msg) msg.textContent = snap.msgText;
          if (srv) srv.innerHTML = snap.srvHtml;
        }
        unmarkPreviewElements('global.env_panel');
      }
    },
    {
      id: 'global.handoff_tasks',
      group: 'global',
      tab: 'global',
      label: 'Thông báo & Tác vụ Máy trạm',
      description: 'Hiện băng thông báo #wsHandoffNotice và danh sách tác vụ #wsTasks / #wsTaskList.',
      apply() {
        const notice = $('wsHandoffNotice');
        const tasks = $('wsTasks');
        const list = $('wsTaskList');
        saveSnap('global.handoff_tasks', () => ({
          noticeHidden: notice ? notice.hidden : true,
          noticeText: notice ? notice.textContent : '',
          tasksHidden: tasks ? tasks.hidden : true,
          listHtml: list ? list.innerHTML : ''
        }));
        if (notice) {
          notice.hidden = false;
          notice.textContent = 'PC đã gửi bản sửa · xem tác vụ máy trạm để xác nhận bàn giao NAS (Preview)';
        }
        if (tasks) tasks.hidden = false;
        if (list) {
          list.innerHTML =
            '<li data-state="running"><div class="ws-task-title"><strong>Gửi bản sửa từ PC</strong><span>Đang xử lý · 64%</span></div><p>Đang đối chiếu media &amp; revision draft trên máy trạm (Preview).</p></li>' +
            '<li data-state="success"><div class="ws-task-title"><strong>Nhận draft về PC</strong><span>Hoàn tất</span></div><p>Đã đồng bộ an toàn về PC Studio (Preview).</p></li>';
        }
        markPreviewElements('global.handoff_tasks', [notice, tasks]);
      },
      teardown() {
        const snap = popSnap('global.handoff_tasks');
        if (snap) {
          const notice = $('wsHandoffNotice');
          const tasks = $('wsTasks');
          const list = $('wsTaskList');
          if (notice) { notice.hidden = snap.noticeHidden; notice.textContent = snap.noticeText; }
          if (tasks) tasks.hidden = snap.tasksHidden;
          if (list) list.innerHTML = snap.listHtml;
        }
        unmarkPreviewElements('global.handoff_tasks');
      }
    },
    {
      id: 'global.workflow_progress',
      group: 'global',
      tab: 'global',
      label: 'Tiến độ Dựng & Truyền gói ZIP',
      description: 'Hiện #workflowTaskPanel, thanh tiến độ #acWorkflowProgressSlot và trạng thái truyền #workflowTransfer.',
      apply() {
        window.SunnyWorkflow?.previewSample?.('workflow_progress');
        markPreviewElements('global.workflow_progress', [$('workflowTaskPanel'), $('workflowTransfer')]);
      },
      teardown() {
        if (!activeTargets.has('modal.workflow_dialog')) {
          window.SunnyWorkflow?.restoreLiveSnapshot?.();
        } else {
          const panel = $('workflowTaskPanel');
          const transfer = $('workflowTransfer');
          if (panel) panel.hidden = true;
          if (transfer) transfer.hidden = true;
          window.dispatchEvent(new CustomEvent('sunny:workflow-progress', { detail: { active: false, pct: 0, stageLabel: '' } }));
        }
        unmarkPreviewElements('global.workflow_progress');
      }
    },
    {
      id: 'global.nas_sync_pill',
      group: 'global',
      tab: 'global',
      label: 'Huy hiệu Đồng bộ NAS nổi (#nasAsyncSyncPill)',
      description: 'Hiện pill trạng thái đồng bộ NAS nền #nasAsyncSyncPill ở góc màn hình.',
      apply() {
        let pill = $('nasAsyncSyncPill');
        saveSnap('global.nas_sync_pill', () => ({
          existed: !!pill,
          hidden: pill ? pill.hidden : true,
          html: pill ? pill.innerHTML : ''
        }));
        if (!pill) {
          pill = document.createElement('div');
          pill.id = 'nasAsyncSyncPill';
          pill.className = 'fi-nas-pill card-3d';
          document.body.append(pill);
        }
        pill.hidden = false;
        pill.innerHTML = '<span>🔄 Preview đồng bộ NAS nền (2/3 tệp)…</span><button type="button" onclick="this.parentElement.hidden=true" aria-label="Đóng">✕</button>';
        markPreviewElements('global.nas_sync_pill', [pill]);
      },
      teardown() {
        const snap = popSnap('global.nas_sync_pill');
        const pill = $('nasAsyncSyncPill');
        unmarkPreviewElements('global.nas_sync_pill');
        if (!pill || !snap) return;
        if (activeTargets.has('tab1.folder_storyboard')) return;
        if (!snap.existed) {
          pill.remove();
        } else {
          pill.hidden = snap.hidden;
          pill.innerHTML = snap.html;
        }
      }
    },

    // --- TAB 1 (8) ---
    {
      id: 'tab1.batch_drawer',
      group: 'tab1',
      tab: 'create',
      label: 'Drawer Dựng hàng loạt & Readiness',
      description: 'Mở #m2BatchDrawer ở thanh bên Tab 1 và hiện trạng thái sẵn sàng #atelierBuildReadiness.',
      apply(opts) {
        switchStudioTab('create', opts);
        const drawer = $('m2BatchDrawer');
        const readyBox = $('atelierBuildReadiness');
        const selCount = $('atelierSelectedCount');
        const selDur = $('atelierSelectedDuration');
        saveSnap('tab1.batch_drawer', () => ({
          open: drawer ? drawer.open : false,
          readyHtml: readyBox ? readyBox.innerHTML : '',
          selCountText: selCount ? selCount.textContent : '',
          selDurText: selDur ? selDur.textContent : ''
        }));
        if (drawer) drawer.open = true;
        if (selCount) selCount.textContent = 'Đã chọn 2/3 bài (Preview)';
        if (selDur) selDur.textContent = 'Tổng audio: 36.2s';
        if (readyBox) {
          readyBox.innerHTML =
            '<div class="workflow-readiness-summary"><span class="badge-3d badge-stock">✓ 2 bài sẵn sàng dựng</span><span class="badge-3d badge-need">⚠ 1 bài chờ thêm B-roll</span></div>';
        }
        markPreviewElements('tab1.batch_drawer', [drawer, $('m2BatchBuildFooter'), readyBox]);
      },
      teardown() {
        const snap = popSnap('tab1.batch_drawer');
        if (snap) {
          const drawer = $('m2BatchDrawer');
          const readyBox = $('atelierBuildReadiness');
          const selCount = $('atelierSelectedCount');
          const selDur = $('atelierSelectedDuration');
          if (drawer) drawer.open = snap.open;
          if (readyBox) readyBox.innerHTML = snap.readyHtml;
          if (selCount) selCount.textContent = snap.selCountText;
          if (selDur) selDur.textContent = snap.selDurText;
        }
        unmarkPreviewElements('tab1.batch_drawer');
      }
    },
    {
      id: 'tab1.folder_scan',
      group: 'tab1',
      tab: 'create',
      exclusiveGroup: 'folder_intake',
      label: 'Nạp thư mục · Bước 1 Quét & Ghép Audio',
      description: 'Mở #folderIntakeDetails và hiện giao diện chọn giọng đọc / ảnh mẫu sau khi quét thư mục thô.',
      apply(opts) {
        switchStudioTab('create', opts);
        window.SunnyFolderIntake?.previewSample?.('scan');
        markPreviewElements('tab1.folder_scan', [$('folderIntakeDetails'), $('folderIntakeWorkspace')]);
      },
      teardown() {
        window.SunnyFolderIntake?.restoreLiveSnapshot?.();
        unmarkPreviewElements('tab1.folder_scan');
      }
    },
    {
      id: 'tab1.folder_analyzing',
      group: 'tab1',
      tab: 'create',
      exclusiveGroup: 'folder_intake',
      label: 'Nạp thư mục · Đang phân tích AI',
      description: 'Mở #folderIntakeDetails và hiện thanh tiến độ .fi-progress-box & #acFolderIntakeProgressSlot.',
      apply(opts) {
        switchStudioTab('create', opts);
        window.SunnyFolderIntake?.previewSample?.('analyzing');
        markPreviewElements('tab1.folder_analyzing', [$('folderIntakeDetails'), $('folderIntakeWorkspace')]);
      },
      teardown() {
        window.SunnyFolderIntake?.restoreLiveSnapshot?.();
        unmarkPreviewElements('tab1.folder_analyzing');
      }
    },
    {
      id: 'tab1.folder_storyboard',
      group: 'tab1',
      tab: 'create',
      exclusiveGroup: 'folder_intake',
      label: 'Nạp thư mục · Storyboard 15s & NAS Pill',
      description: 'Hiện Storyboard 15s, danh sách clip bị loại đã mở và huy hiệu đồng bộ nền #nasAsyncSyncPill.',
      apply(opts) {
        switchStudioTab('create', opts);
        window.SunnyFolderIntake?.previewSample?.('storyboard');
        markPreviewElements('tab1.folder_storyboard', [$('folderIntakeDetails'), $('folderIntakeWorkspace'), $('nasAsyncSyncPill')]);
      },
      teardown() {
        window.SunnyFolderIntake?.restoreLiveSnapshot?.();
        if (activeTargets.has('global.nas_sync_pill')) {
          const pill = $('nasAsyncSyncPill');
          if (pill) {
            pill.hidden = false;
            pill.innerHTML = '<span>🔄 Preview đồng bộ NAS nền (2/3 tệp)…</span><button type="button" onclick="this.parentElement.hidden=true" aria-label="Đóng">✕</button>';
          }
        }
        unmarkPreviewElements('tab1.folder_storyboard');
      }
    },
    {
      id: 'tab1.editing_vibi',
      group: 'tab1',
      tab: 'create',
      label: 'Banner Đang sửa bài & Drawer Vibi TTS',
      description: 'Hiện #srcEditingBanner, mở drawer Vibi TTS ở Bước 1 cùng #srcVibiProgressWrap & #acVibiProgressSlot.',
      apply(opts) {
        switchStudioTab('create', opts);
        const banner = $('srcEditingBanner');
        const text = $('srcEditingBannerText');
        const drawer = document.querySelector('#modePane_create .step1-audio-col > details.create-advanced-drawer');
        const wrap = $('srcVibiProgressWrap');
        const bar = $('srcVibiProgressBar');
        const st = $('srcVibiStatusText');
        const badge = $('srcVibiCreditBadge');
        const est = $('srcVibiEstimate');
        saveSnap('tab1.editing_vibi', () => ({
          bannerHidden: banner ? banner.hidden : true,
          textHtml: text ? text.innerHTML : '',
          drawerOpen: drawer ? drawer.open : false,
          wrapHidden: wrap ? wrap.hidden : true,
          barVal: bar ? bar.value : 0,
          stText: st ? st.textContent : '',
          badgeText: badge ? badge.textContent : '',
          estText: est ? est.textContent : ''
        }));
        if (banner) banner.hidden = false;
        if (text) text.innerHTML = '✏️ Đang sửa: <b>Nhẫn Moissanite 18K (Preview)</b> (giữ nguyên 4 B-roll đã gắn)';
        if (drawer) drawer.open = true;
        if (badge) badge.textContent = '🟢 Vibi PC-local · 12,400 credits (Preview)';
        if (est) est.textContent = 'Ước tính: ~18 credits';
        if (wrap) wrap.hidden = false;
        if (bar) bar.value = 65;
        if (st) st.textContent = 'Đang tạo giọng Vibi ElevenLabs v3 (Preview · 65%)…';
        window.dispatchEvent(new CustomEvent('sunny:vibi-progress', {
          detail: { pct: 65, text: 'Đang tạo giọng Vibi · 65%', active: true }
        }));
        markPreviewElements('tab1.editing_vibi', [banner, drawer, wrap]);
      },
      teardown() {
        const snap = popSnap('tab1.editing_vibi');
        if (snap) {
          const banner = $('srcEditingBanner');
          const text = $('srcEditingBannerText');
          const drawer = document.querySelector('#modePane_create .step1-audio-col > details.create-advanced-drawer');
          const wrap = $('srcVibiProgressWrap');
          const bar = $('srcVibiProgressBar');
          const st = $('srcVibiStatusText');
          const badge = $('srcVibiCreditBadge');
          const est = $('srcVibiEstimate');
          if (banner) banner.hidden = snap.bannerHidden;
          if (text) text.innerHTML = snap.textHtml;
          if (drawer) drawer.open = snap.drawerOpen;
          if (wrap) wrap.hidden = snap.wrapHidden;
          if (bar) bar.value = snap.barVal;
          if (st) st.textContent = snap.stText;
          if (badge) badge.textContent = snap.badgeText;
          if (est) est.textContent = snap.estText;
          window.dispatchEvent(new CustomEvent('sunny:vibi-progress', { detail: { pct: 0, text: '', active: false } }));
        }
        unmarkPreviewElements('tab1.editing_vibi');
      }
    },
    {
      id: 'tab1.advanced_compliance',
      group: 'tab1',
      tab: 'create',
      label: 'Tùy chọn nâng cao (TikTok Check · Nhập lô)',
      description: 'Mở #createAdvancedDrawer, cảnh báo vi phạm #srcViolationBox, #srcBatchListBox và #srcDailyListBox.',
      apply(opts) {
        switchStudioTab('create', opts);
        const drawer = $('createAdvancedDrawer');
        const vbox = $('srcViolationBox');
        const batchBox = $('srcBatchListBox');
        const dailyBox = $('srcDailyListBox');
        saveSnap('tab1.advanced_compliance', () => ({
          drawerOpen: drawer ? drawer.open : false,
          vboxHidden: vbox ? vbox.hidden : true,
          vboxHtml: vbox ? vbox.innerHTML : '',
          batchHtml: batchBox ? batchBox.innerHTML : '',
          dailyHtml: dailyBox ? dailyBox.innerHTML : ''
        }));
        if (drawer) drawer.open = true;
        if (vbox) {
          vbox.hidden = false;
          vbox.innerHTML =
            '<div class="sw-between" style="flex-wrap:wrap;gap:8px;"><b style="color:#fde68a;">⚠ Phát hiện 1 cụm từ nhạy cảm TikTok · Điểm an toàn 78/100 (Preview)</b></div>' +
            '<ul style="margin:6px 0 0 18px;font-size:12px;"><li><b>Chữa dứt điểm</b> (Cam kết tuyệt đối) → <i>Gợi ý: Hỗ trợ nổi bật vẻ đẹp tự nhiên</i></li></ul>';
        }
        if (batchBox) {
          batchBox.innerHTML =
            '<div class="storyboard-row"><span class="badge-3d badge-stock">TXT + Audio</span><div><strong>01_Nhan_Moissanite_18K</strong><div class="atelier-caption">script_01.txt · voice_01.wav</div></div><span class="badge-3d">Audio + B-roll</span></div>';
        }
        if (dailyBox) {
          dailyBox.innerHTML =
            '<div class="storyboard-row"><span class="badge-3d badge-stock">18.4s Audio</span><div><strong>Nhẫn Kim Cương Moissanite 18K (Preview)</strong><div class="atelier-caption">Đã gắn 4 B-roll chuẩn SKU</div></div><span class="badge-3d">Audio 100%</span></div>';
        }
        markPreviewElements('tab1.advanced_compliance', [drawer, vbox, $('srcSubPane_batch'), $('srcSubPane_list')]);
      },
      teardown() {
        const snap = popSnap('tab1.advanced_compliance');
        if (snap) {
          const drawer = $('createAdvancedDrawer');
          const vbox = $('srcViolationBox');
          const batchBox = $('srcBatchListBox');
          const dailyBox = $('srcDailyListBox');
          if (drawer) drawer.open = snap.drawerOpen;
          if (vbox) { vbox.hidden = snap.vboxHidden; vbox.innerHTML = snap.vboxHtml; }
          if (batchBox) batchBox.innerHTML = snap.batchHtml;
          if (dailyBox) dailyBox.innerHTML = snap.dailyHtml;
        }
        unmarkPreviewElements('tab1.advanced_compliance');
      }
    },
    {
      id: 'tab1.broll_basket',
      group: 'tab1',
      tab: 'create',
      label: 'Giỏ B-roll · Thanh phân loại & Tiến độ',
      description: 'Nạp giỏ B-roll mẫu vào #sourceWorkspaceRoot cùng #swUnifiedBar, #swBulkDrawer, .sw-progress và #acStep2ProgressSlot.',
      apply(opts) {
        switchStudioTab('create', opts);
        window.SunnySources?.previewSample?.('basket');
        markPreviewElements('tab1.broll_basket', [$('sourceWorkspaceRoot'), $('swUnifiedBar'), $('swBulkDrawer')]);
      },
      teardown() {
        if (!hasActiveSourceTargets('tab1.broll_basket')) {
          window.SunnySources?.restoreLiveSnapshot?.();
        } else {
          const root = $('sourceWorkspaceRoot');
          if (root) {
            root.querySelectorAll('.sw-unified-bar, .sw-selection, #swBulkDrawer, .sw-progress').forEach(el => {
              el.hidden = true;
            });
          }
          window.dispatchEvent(new CustomEvent('sunny:sw-progress', { detail: { progress: 0, text: '', kind: '' } }));
        }
        unmarkPreviewElements('tab1.broll_basket');
      }
    },
    {
      id: 'tab1.nas_drawer',
      group: 'tab1',
      tab: 'create',
      requires: ['tab1.broll_basket'],
      label: 'Ngăn kéo Chọn video trên NAS (#swNasDrawer)',
      description: 'Mở #swNasDrawer kèm thẻ video NAS mẫu (tự động bật kèm Giỏ B-roll).',
      apply(opts) {
        switchStudioTab('create', opts);
        window.SunnySources?.previewSample?.('nas_drawer');
        markPreviewElements('tab1.nas_drawer', [$('swNasDrawer')]);
      },
      teardown() {
        if (activeTargets.has('tab1.broll_basket') || activeTargets.has('modal.source_library')) {
          window.SunnySources?.previewSample?.('nas_drawer_off');
        } else {
          window.SunnySources?.restoreLiveSnapshot?.();
        }
        unmarkPreviewElements('tab1.nas_drawer');
      }
    },

    // --- TAB 2 (7) ---
    {
      id: 'tab2.timeline_populated',
      group: 'tab2',
      tab: 'timeline',
      label: 'Timeline · Bản dựng mẫu & Huy hiệu ẩn/nhạc',
      description: 'Nạp bản dựng mẫu 4 track vào #embeddedTimelineWorkbench cùng #ccWbActiveHiddenPill và #ccWbRemixAlertBtn.',
      apply(opts) {
        switchStudioTab('timeline', opts);
        window.SunnyEmbeddedTimeline?.previewSample?.('timeline_populated');
        markPreviewElements('tab2.timeline_populated', [$('embeddedTimelineWorkbench'), $('ccWbActiveHiddenPill'), $('ccWbRemixAlertBtn')]);
      },
      teardown() {
        if (!hasActiveTab2Subtargets('tab2.timeline_populated')) {
          window.SunnyEmbeddedTimeline?.restoreLiveSnapshot?.();
        } else {
          const hp = $('ccWbActiveHiddenPill');
          const rb = $('ccWbRemixAlertBtn');
          if (hp) hp.hidden = true;
          if (rb) rb.hidden = true;
        }
        unmarkPreviewElements('tab2.timeline_populated');
      }
    },
    {
      id: 'tab2.inspector_drawer',
      group: 'tab2',
      tab: 'timeline',
      requires: ['tab2.timeline_populated'],
      label: 'Timeline · Bảng Thông số Clip (#ccWbInspectorDrawer)',
      description: 'Mở bảng thông số clip bên phải (.is-open) cho clip đang chọn.',
      apply(opts) {
        switchStudioTab('timeline', opts);
        window.SunnyEmbeddedTimeline?.previewSample?.('inspector_drawer');
        markPreviewElements('tab2.inspector_drawer', [$('ccWbInspectorDrawer')]);
      },
      teardown() {
        if (hasActiveTab2Subtargets('tab2.inspector_drawer')) {
          window.SunnyEmbeddedTimeline?.previewSample?.('inspector_drawer_off');
        } else {
          window.SunnyEmbeddedTimeline?.restoreLiveSnapshot?.();
        }
        unmarkPreviewElements('tab2.inspector_drawer');
      }
    },
    {
      id: 'tab2.lint_drawer',
      group: 'tab2',
      tab: 'timeline',
      requires: ['tab2.timeline_populated'],
      label: 'Timeline · Bảng Kiểm tra chất lượng (#ccWbLintDrawer)',
      description: 'Mở #ccWbLintDrawer hiển thị 4 thẻ kiểm toán Timeline trước khi xuất CapCut.',
      apply(opts) {
        switchStudioTab('timeline', opts);
        window.SunnyEmbeddedTimeline?.previewSample?.('lint_drawer');
        markPreviewElements('tab2.lint_drawer', [$('ccWbLintDrawer')]);
      },
      teardown() {
        if (hasActiveTab2Subtargets('tab2.lint_drawer')) {
          window.SunnyEmbeddedTimeline?.previewSample?.('lint_drawer_off');
        } else {
          window.SunnyEmbeddedTimeline?.restoreLiveSnapshot?.();
        }
        unmarkPreviewElements('tab2.lint_drawer');
      }
    },
    {
      id: 'tab2.popover_add',
      group: 'tab2',
      tab: 'timeline',
      label: 'Timeline · Popover + Thêm lớp (#ccWbPopoverHost)',
      description: 'Mở #ccWbPopoverHost với lưới thêm Video phủ, Chữ, Hiệu ứng, Sticker, Chỉnh màu & SFX.',
      apply(opts) {
        switchStudioTab('timeline', opts);
        window.SunnyEmbeddedTimeline?.previewSample?.('popover_add');
        markPreviewElements('tab2.popover_add', [$('ccWbPopoverHost')]);
      },
      teardown() {
        if (hasActiveTab2Subtargets('tab2.popover_add')) {
          window.SunnyEmbeddedTimeline?.previewSample?.('popover_add_off');
        } else {
          window.SunnyEmbeddedTimeline?.restoreLiveSnapshot?.();
        }
        unmarkPreviewElements('tab2.popover_add');
      }
    },
    {
      id: 'tab2.inline_text_ctx',
      group: 'tab2',
      tab: 'timeline',
      requires: ['tab2.timeline_populated'],
      label: 'Timeline · Sửa chữ trực tiếp & Context Menu',
      description: 'Mở #ccWbInlineTextEditor trên khung 9:16 và menu chuột phải #ccWbContextMenu (tự bám khung hình).',
      apply(opts) {
        switchStudioTab('timeline', opts);
        window.SunnyEmbeddedTimeline?.previewSample?.('inline_text_ctx');
        markPreviewElements('tab2.inline_text_ctx', [$('ccWbInlineTextEditor'), $('ccWbContextMenu')]);
      },
      teardown() {
        if (hasActiveTab2Subtargets('tab2.inline_text_ctx')) {
          window.SunnyEmbeddedTimeline?.previewSample?.('inline_text_ctx_off');
        } else {
          window.SunnyEmbeddedTimeline?.restoreLiveSnapshot?.();
        }
        unmarkPreviewElements('tab2.inline_text_ctx');
      }
    },
    {
      id: 'tab2.swap_modal',
      group: 'tab2',
      tab: 'timeline',
      requires: ['tab2.timeline_populated'],
      label: 'Timeline · Modal Đổi video B-roll (#ccWbSwapVideoModal)',
      description: 'Mở modal đổi clip B-roll từ kho NAS hoặc thư mục PC với ảnh SVG mẫu an toàn.',
      apply(opts) {
        switchStudioTab('timeline', opts);
        window.SunnyEmbeddedTimeline?.previewSample?.('swap_modal');
        markPreviewElements('tab2.swap_modal', [$('ccWbSwapVideoModal')]);
      },
      teardown() {
        if (hasActiveTab2Subtargets('tab2.swap_modal')) {
          window.SunnyEmbeddedTimeline?.previewSample?.('swap_modal_off');
        } else {
          window.SunnyEmbeddedTimeline?.restoreLiveSnapshot?.();
        }
        unmarkPreviewElements('tab2.swap_modal');
      }
    },
    {
      id: 'tab2.build_history',
      group: 'tab2',
      tab: 'timeline',
      label: 'Lịch sử dựng & Bàn giao (#editorBuildHistory)',
      description: 'Mở #editorBuildHistory và hiển thị lượt dựng mẫu trong #buildAuditHistoryBox.',
      apply(opts) {
        switchStudioTab('timeline', opts);
        const det = $('editorBuildHistory');
        const box = $('buildAuditHistoryBox');
        const latest = $('editorLatestDrafts') || $('latestDraftsHost');
        saveSnap('tab2.build_history', () => ({
          open: det ? det.open : false,
          boxHtml: box ? box.innerHTML : '',
          latestHidden: latest ? latest.hidden : true,
          latestHtml: latest ? latest.innerHTML : '',
          latestMarkup: latest ? latest._markup : undefined,
          renderedKeys: Array.isArray(window._renderedBuildBatchKeys) ? [...window._renderedBuildBatchKeys] : [],
          openKeys: window._openBuildBatchKeys ? new Set(window._openBuildBatchKeys) : new Set()
        }));
        if (det) det.open = true;
        const sampleHistory = [{
          batch_id: 'prev_batch_01',
          timestamp: '2026-12-06T10:15:00Z',
          production_date: '2026-12-06',
          status: 'success',
          built_count: 1,
          requested_count: 1,
          elapsed_sec: 4.2,
          step_logs: ['[1/3] Ghép B-roll SKU-NHAN-18K', '[2/3] Tạo phụ đề nổi bật', '[3/3] Xuất draft thành công (Preview)'],
          projects: [{
            job_id: 'preview_job_hist_01',
            content_id: 'prev_c1',
            draft_name: 'Nhẫn Moissanite 18K (Preview)',
            can_download: false,
            can_handoff: false,
            summary: { sku_warning: false, overlapping_source_frames_sec: 0 }
          }]
        }];
        if (typeof window.renderBuildAuditHistory === 'function') {
          window._openBuildBatchKeys = new Set(['prev_batch_01_2026-12-06T10:15:00Z']);
          window.renderBuildAuditHistory(sampleHistory);
        } else if (box) {
          box.innerHTML = '<div class="audit-batch-tab is-open"><div class="audit-batch-body"><b>Lượt dựng mẫu (Preview)</b></div></div>';
        }
        markPreviewElements('tab2.build_history', [det, box]);
      },
      teardown() {
        const snap = popSnap('tab2.build_history');
        if (snap) {
          const det = $('editorBuildHistory');
          const box = $('buildAuditHistoryBox');
          const latest = $('editorLatestDrafts') || $('latestDraftsHost');
          if (det) det.open = snap.open;
          if (box) box.innerHTML = snap.boxHtml;
          if (latest) {
            latest.hidden = snap.latestHidden;
            latest.innerHTML = snap.latestHtml;
            latest._markup = snap.latestMarkup;
          }
          window._renderedBuildBatchKeys = snap.renderedKeys;
          window._openBuildBatchKeys = snap.openKeys;
          if (typeof window.syncToggleAllAuditBtnLabel === 'function') {
            try { window.syncToggleAllAuditBtnLabel(); } catch (_) {}
          }
        }
        unmarkPreviewElements('tab2.build_history');
      }
    },

    // --- TAB 3 (5) ---
    {
      id: 'tab3.quota_and_drafts',
      group: 'tab3',
      tab: 'srt',
      label: 'ElevenLabs · Quota & Danh sách Draft',
      description: 'Hiện #elsttQuotaPanel và nạp 3 Draft mẫu (kể cả tên dài & cảnh báo) vào #elsttDraftList.',
      apply(opts) {
        switchStudioTab('srt', opts);
        window.SunnyElevenLabsStt?.previewSample?.('quota_and_drafts');
        markPreviewElements('tab3.quota_and_drafts', [$('elsttQuotaPanel'), $('elsttDraftList')]);
      },
      teardown() {
        if (hasActiveTab3Targets('tab3.quota_and_drafts')) {
          window.SunnyElevenLabsStt?.previewSample?.('quota_and_drafts_off');
        } else {
          window.SunnyElevenLabsStt?.restoreLiveSnapshot?.();
        }
        unmarkPreviewElements('tab3.quota_and_drafts');
      }
    },
    {
      id: 'tab3.tracks_lanes',
      group: 'tab3',
      tab: 'srt',
      label: 'ElevenLabs · Track Audio/Video & Lane Strip',
      description: 'Hiện #elsttInspectedDraftName và danh sách track kèm dải sóng phân đoạn #elsttTrackList.',
      apply(opts) {
        switchStudioTab('srt', opts);
        window.SunnyElevenLabsStt?.previewSample?.('tracks_lanes');
        markPreviewElements('tab3.tracks_lanes', [$('elsttInspectedDraftName'), $('elsttTrackList')]);
      },
      teardown() {
        if (hasActiveTab3Targets('tab3.tracks_lanes')) {
          window.SunnyElevenLabsStt?.previewSample?.('tracks_lanes_off');
        } else {
          window.SunnyElevenLabsStt?.restoreLiveSnapshot?.();
        }
        unmarkPreviewElements('tab3.tracks_lanes');
      }
    },
    {
      id: 'tab3.running_progress',
      group: 'tab3',
      tab: 'srt',
      label: 'ElevenLabs · Tiến độ chạy STT & Đường dẫn SRT',
      description: 'Hiện #elsttProgressBox, #acSrtProgressSlot, #elsttResultPaths và #elsttMonitorSafetyPill.',
      apply(opts) {
        switchStudioTab('srt', opts);
        window.SunnyElevenLabsStt?.previewSample?.('running_progress');
        markPreviewElements('tab3.running_progress', [$('elsttProgressBox'), $('elsttResultPaths'), $('elsttMonitorSafetyPill')]);
      },
      teardown() {
        if (hasActiveTab3Targets('tab3.running_progress')) {
          window.SunnyElevenLabsStt?.previewSample?.('running_progress_off');
        } else {
          window.SunnyElevenLabsStt?.restoreLiveSnapshot?.();
        }
        unmarkPreviewElements('tab3.running_progress');
      }
    },
    {
      id: 'tab3.waveform_cues',
      group: 'tab3',
      tab: 'srt',
      exclusiveGroup: 'tab3_editor_view',
      label: 'ElevenLabs · Timeline Sóng âm & Khối SRT',
      description: 'Vẽ sóng âm mẫu trên #elsttWaveformCanvas, khối câu #elsttTimelineCueBlocks và #elsttSafetyGateBar.',
      apply(opts) {
        switchStudioTab('srt', opts);
        window.SunnyElevenLabsStt?.previewSample?.('waveform_cues');
        markPreviewElements('tab3.waveform_cues', [$('elsttTimelineView'), $('elsttWaveformCanvas'), $('elsttTimelineCueBlocks'), $('elsttSafetyGateBar')]);
      },
      teardown() {
        if (hasActiveTab3Targets('tab3.waveform_cues')) {
          window.SunnyElevenLabsStt?.previewSample?.('waveform_cues_off');
        } else {
          window.SunnyElevenLabsStt?.restoreLiveSnapshot?.();
        }
        unmarkPreviewElements('tab3.waveform_cues');
      }
    },
    {
      id: 'tab3.advanced_raw_srt',
      group: 'tab3',
      tab: 'srt',
      exclusiveGroup: 'tab3_editor_view',
      label: 'ElevenLabs · Thông số chung & SRT thô',
      description: 'Mở #elsttAdvancedParamsDetails (Thông số chung) và chuyển trình sửa phụ đề sang #elsttRawSrtView.',
      apply(opts) {
        switchStudioTab('srt', opts);
        window.SunnyElevenLabsStt?.previewSample?.('advanced_raw_srt');
        markPreviewElements('tab3.advanced_raw_srt', [$('elsttAdvancedParamsDetails'), $('elsttRawSrtView')]);
      },
      teardown() {
        if (hasActiveTab3Targets('tab3.advanced_raw_srt')) {
          window.SunnyElevenLabsStt?.previewSample?.('advanced_raw_srt_off');
        } else {
          window.SunnyElevenLabsStt?.restoreLiveSnapshot?.();
        }
        unmarkPreviewElements('tab3.advanced_raw_srt');
      }
    },

    // --- MODALS (5) ---
    {
      id: 'modal.settings_auto',
      group: 'modal',
      tab: 'modal',
      exclusiveGroup: 'modal',
      label: 'Modal · Cài đặt Studio (Chế độ Nâng cao)',
      description: 'Mở #settingsModalOverlay tab Trình bày (9:16 Preview) ở chế độ Nâng cao mà không ghi localStorage.',
      apply() {
        window.openSettingsModal?.('presentation');
        markPreviewElements('modal.settings_auto', [$('settingsModalOverlay')]);
      },
      teardown() {
        const overlay = $('settingsModalOverlay');
        if (overlay?.classList.contains('open')) {
          window.closeSettingsModal?.();
        }
        unmarkPreviewElements('modal.settings_auto');
      }
    },
    {
      id: 'modal.source_library',
      group: 'modal',
      tab: 'modal',
      exclusiveGroup: 'modal',
      label: 'Modal · Kho B-roll dùng chung (#sourceLibraryDialog)',
      description: 'Mở #sourceLibraryDialog với thẻ thống kê SKU, bộ lọc thuộc tính và lưới video mẫu.',
      apply() {
        window.SunnySources?.previewSample?.('library');
        markPreviewElements('modal.source_library', [$('sourceLibraryDialog')]);
      },
      teardown() {
        if (hasActiveSourceTargets('modal.source_library')) {
          window.SunnySources?.previewSample?.('library_off');
        } else {
          window.SunnySources?.restoreLiveSnapshot?.();
        }
        unmarkPreviewElements('modal.source_library');
      }
    },
    {
      id: 'modal.workflow_dialog',
      group: 'modal',
      tab: 'modal',
      exclusiveGroup: 'modal',
      label: 'Modal · Hộp thoại Xác nhận (#workflowDialog)',
      description: 'Mở #workflowDialog mẫu (nút xác nhận ghi thật bị khóa an toàn).',
      apply() {
        window.SunnyWorkflow?.previewSample?.('workflow_dialog');
        markPreviewElements('modal.workflow_dialog', [$('workflowDialog')]);
      },
      teardown() {
        if (activeTargets.has('global.workflow_progress')) {
          window.SunnyWorkflow?.previewSample?.('workflow_dialog_off');
        } else {
          window.SunnyWorkflow?.restoreLiveSnapshot?.();
        }
        unmarkPreviewElements('modal.workflow_dialog');
      }
    },
    {
      id: 'modal.sku_dialog',
      group: 'modal',
      tab: 'modal',
      exclusiveGroup: 'modal',
      label: 'Modal · Xác nhận trạng thái SKU (#atelierSkuDialog)',
      description: 'Mở #atelierSkuDialog mẫu cho phép kiểm tra bố cục xác nhận ngừng/khôi phục SKU.',
      apply() {
        const dlg = $('atelierSkuDialog');
        if (!dlg) return;
        const title = $('atelierSkuDialogTitle');
        const name = $('atelierSkuDialogName');
        const desc = $('atelierSkuDialogDescription');
        const vCnt = $('atelierSkuVideoCount');
        const fCnt = $('atelierSkuFileCount');
        const sz = $('atelierSkuSize');
        const bCnt = $('atelierSkuBatchCount');
        const inp = $('atelierSkuConfirmCode');
        const err = $('atelierSkuDialogError');
        const applyBtn = $('atelierSkuApply');
        saveSnap('modal.sku_dialog', () => ({
          title: title ? title.textContent : '',
          name: name ? name.textContent : '',
          desc: desc ? desc.textContent : '',
          vCnt: vCnt ? vCnt.textContent : '—',
          fCnt: fCnt ? fCnt.textContent : '—',
          sz: sz ? sz.textContent : '—',
          bCnt: bCnt ? bCnt.textContent : '—',
          inpVal: inp ? inp.value : '',
          err: err ? err.textContent : '',
          applyDisabled: applyBtn ? applyBtn.disabled : true
        }));
        if (title) title.textContent = 'Ngừng sử dụng SKU? (Preview)';
        if (name) name.textContent = 'SKU-NHAN-18K · Nhẫn Kim Cương 18K';
        if (desc) desc.textContent = 'Ẩn SKU khỏi gợi ý mới, vẫn giữ nguyên toàn bộ tệp gốc và lịch sử dựng trên NAS.';
        if (vCnt) vCnt.textContent = '12 video';
        if (fCnt) fCnt.textContent = '24 tệp';
        if (sz) sz.textContent = '482.6 MB';
        if (bCnt) bCnt.textContent = '3 lô';
        if (inp) inp.value = '';
        if (err) err.textContent = '';
        if (applyBtn) applyBtn.disabled = true;
        if (!dlg.open) dlg.showModal();
        markPreviewElements('modal.sku_dialog', [dlg]);
      },
      teardown() {
        const dlg = $('atelierSkuDialog');
        if (dlg?.open) dlg.close();
        const snap = popSnap('modal.sku_dialog');
        if (snap) {
          if ($('atelierSkuDialogTitle')) $('atelierSkuDialogTitle').textContent = snap.title;
          if ($('atelierSkuDialogName')) $('atelierSkuDialogName').textContent = snap.name;
          if ($('atelierSkuDialogDescription')) $('atelierSkuDialogDescription').textContent = snap.desc;
          if ($('atelierSkuVideoCount')) $('atelierSkuVideoCount').textContent = snap.vCnt;
          if ($('atelierSkuFileCount')) $('atelierSkuFileCount').textContent = snap.fCnt;
          if ($('atelierSkuSize')) $('atelierSkuSize').textContent = snap.sz;
          if ($('atelierSkuBatchCount')) $('atelierSkuBatchCount').textContent = snap.bCnt;
          if ($('atelierSkuConfirmCode')) $('atelierSkuConfirmCode').value = snap.inpVal;
          if ($('atelierSkuDialogError')) $('atelierSkuDialogError').textContent = snap.err;
          if ($('atelierSkuApply')) $('atelierSkuApply').disabled = snap.applyDisabled;
        }
        unmarkPreviewElements('modal.sku_dialog');
      }
    },
    {
      id: 'modal.import_zoom',
      group: 'modal',
      tab: 'modal',
      exclusiveGroup: 'modal',
      label: 'Modal · Lightbox Phóng to ảnh (#importZoomOverlay)',
      description: 'Mở #importZoomOverlay với ảnh đối chiếu SVG 9:16 mẫu an toàn.',
      apply() {
        const overlay = $('importZoomOverlay');
        const title = $('importZoomTitle');
        const img = $('importZoomImg');
        if (!overlay) return;
        saveSnap('modal.import_zoom', () => ({
          open: overlay.classList.contains('open'),
          title: title ? title.textContent : '',
          src: img ? img.getAttribute('src') || '' : ''
        }));
        if (title) title.textContent = 'Ảnh đối chiếu thông số CapCut (Preview)';
        if (img) img.src = SVG_DATA_URI('CapCut 9:16 Reference', 'Preview Zoom Overlay · 1080×1920');
        overlay.classList.add('open');
        markPreviewElements('modal.import_zoom', [overlay]);
      },
      teardown() {
        const overlay = $('importZoomOverlay');
        const title = $('importZoomTitle');
        const img = $('importZoomImg');
        if (overlay) overlay.classList.remove('open');
        const snap = popSnap('modal.import_zoom');
        if (snap) {
          if (title) title.textContent = snap.title;
          if (img) img.setAttribute('src', snap.src);
        }
        unmarkPreviewElements('modal.import_zoom');
      }
    }
  ];

  const TARGET_BY_ID = new Map(TARGETS.map(t => [t.id, t]));

  function findTarget(id) {
    return TARGET_BY_ID.get(id) || null;
  }

  function disableDependentsOf(targetId) {
    for (const activeId of [...activeTargets]) {
      const t = findTarget(activeId);
      if (t && Array.isArray(t.requires) && t.requires.includes(targetId)) {
        disableTargetInternal(activeId);
      }
    }
  }

  function cleanupOrphanAutoPrerequisites() {
    for (const prereqId of [...autoPrerequisites]) {
      if (!activeTargets.has(prereqId)) {
        autoPrerequisites.delete(prereqId);
        continue;
      }
      const stillNeeded = [...activeTargets].some(otherId => {
        if (otherId === prereqId) return false;
        const t = findTarget(otherId);
        return t && Array.isArray(t.requires) && t.requires.includes(prereqId);
      });
      if (!stillNeeded) {
        disableTargetInternal(prereqId);
      }
    }
  }

  function disableTargetInternal(targetId) {
    const target = findTarget(targetId);
    if (!target || !activeTargets.has(targetId)) return false;

    disableDependentsOf(targetId);

    isTearingDown = true;
    try {
      target.teardown();
    } catch (_) {}
    isTearingDown = false;

    activeTargets.delete(targetId);
    autoPrerequisites.delete(targetId);
    cleanupOrphanAutoPrerequisites();

    return true;
  }

  function enableTargetInternal(targetId, isPrereq = false, opts = {}) {
    const target = findTarget(targetId);
    if (!target) return false;

    const wasPreview = isPreviewMode();
    if (!wasPreview) {
      initialActiveTab = currentStudioTab();
    }

    if (activeTargets.has(targetId)) {
      if (!isPrereq) autoPrerequisites.delete(targetId);
      return true;
    }

    if (target.exclusiveGroup) {
      for (const otherId of [...activeTargets]) {
        if (otherId === targetId) continue;
        const other = findTarget(otherId);
        if (other && other.exclusiveGroup === target.exclusiveGroup) {
          disableTargetInternal(otherId);
        }
      }
    }

    if (Array.isArray(target.requires)) {
      for (const reqId of target.requires) {
        if (!activeTargets.has(reqId)) {
          enableTargetInternal(reqId, true, opts);
          autoPrerequisites.add(reqId);
        }
      }
    }

    activeTargets.add(targetId);
    if (!isPrereq) {
      autoPrerequisites.delete(targetId);
    }
    try {
      target.apply(opts);
    } catch (_) {}

    return true;
  }

  function syncModalClosed(targetId) {
    if (!activeTargets.has(targetId)) return false;
    disableTargetInternal(targetId);
    if (!isPreviewMode()) {
      cleanupAfterExitPreview();
    } else {
      syncUi();
      syncGlassField();
    }
    return true;
  }

  function cleanupAfterExitPreview() {
    ephemeralLocalStorage.clear();
    ephemeralSessionStorage.clear();
    if (initialActiveTab && currentStudioTab() !== initialActiveTab) {
      switchStudioTab(initialActiveTab);
    }
    initialActiveTab = '';
    syncUi();
    syncGlassField();
  }

  // =========================================================================
  // UI INJECTION & RENDERING
  // =========================================================================
  function ensureDomMounts() {
    const triggerHost = $('uiInspectorTriggerHost');
    if (triggerHost && !$('uiInspectorToggleBtn')) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.id = 'uiInspectorToggleBtn';
      btn.className = 'uii-trigger-btn';
      btn.setAttribute('aria-expanded', 'false');
      btn.setAttribute('aria-controls', 'uiInspectorDrawer');
      btn.title = 'Mở/đóng thanh soi & xem trước các vùng UI ẩn (Safe Preview)';
      btn.innerHTML =
        '<span class="uii-trigger-icon" aria-hidden="true">👁</span>' +
        '<span class="uii-btn-label">Soi UI ẩn</span>' +
        '<span id="uiInspectorBadge" hidden>0</span>';
      btn.addEventListener('click', () => api.toggleDrawer());
      triggerHost.appendChild(btn);
    }

    const mount = $('uiInspectorMount');
    if (mount && !$('uiInspectorBanner')) {
      mount.innerHTML =
        '<div id="uiInspectorBanner" role="status" hidden>' +
          '<div class="uii-banner-copy">' +
            '<span class="uii-banner-pill">SAFE PREVIEW</span>' +
            '<span id="uiInspectorBannerText">Đang xem trước 0 vùng UI ẩn — thao tác ghi thật đã được chặn an toàn.</span>' +
          '</div>' +
          '<div class="uii-banner-actions">' +
            '<button type="button" id="uiInspectorBannerOpenBtn" class="uii-action-btn" data-uii-act="open-drawer">Chọn mục…</button>' +
            '<button type="button" id="uiInspectorBannerResetBtn" class="uii-action-btn is-danger" data-uii-act="reset-all">↺ Reset về trạng thái thực</button>' +
          '</div>' +
        '</div>' +
        '<section id="uiInspectorDrawer" aria-label="Thanh công cụ soi và xem trước vùng UI ẩn" hidden>' +
          '<div class="uii-drawer-head">' +
            '<div>' +
              '<h2 class="uii-drawer-title">👁 Trình soi &amp; Xem trước UI ẩn (Safe Preview)</h2>' +
              '<p class="uii-drawer-sub">Bật tắt từng vùng ẩn, drawer, tiến độ và hộp thoại mà không ghi vào NAS hay CapCut.</p>' +
            '</div>' +
            '<button type="button" class="uii-action-btn" data-uii-act="close-drawer" aria-label="Đóng bảng soi UI">✕ Đóng</button>' +
          '</div>' +
          '<div class="uii-toolbar">' +
            '<input type="search" id="uiInspectorSearch" placeholder="🔎 Tìm vùng UI ẩn (VD: timeline, vibi, swap, modal)…" aria-label="Tìm vùng UI ẩn">' +
            '<div class="uii-toolbar-actions">' +
              '<button type="button" id="uiInspectorEnableTabBtn" class="uii-action-btn is-primary">⚡ Bật toàn bộ Tab đang xem</button>' +
              '<button type="button" id="uiInspectorResetBtn" class="uii-action-btn is-danger">↺ Đặt lại tất cả</button>' +
            '</div>' +
          '</div>' +
          '<div class="uii-filters" id="uiInspectorFilters" role="group" aria-label="Lọc theo nhóm UI"></div>' +
          '<div class="uii-groups" id="uiInspectorGroupsHost"></div>' +
        '</section>';

      mount.addEventListener('click', ev => {
        const actEl = ev.target.closest('[data-uii-act]');
        if (actEl) {
          const act = actEl.dataset.uiiAct;
          if (act === 'open-drawer') api.open();
          else if (act === 'close-drawer') api.close();
          else if (act === 'reset-all') api.resetAll();
          else if (act === 'enable-group') api.enableGroup(actEl.dataset.group);
          else if (act === 'disable-group') api.disableGroup(actEl.dataset.group);
          return;
        }
        const pill = ev.target.closest('[data-uii-filter]');
        if (pill) {
          filterGroup = pill.dataset.uiiFilter || 'all';
          renderDrawerBody();
        }
      });

      mount.addEventListener('change', ev => {
        const chk = ev.target.closest('input.uii-toggle-input[data-uii-target]');
        if (!chk) return;
        const tid = chk.dataset.uiiTarget;
        if (chk.checked) api.enable(tid);
        else api.disable(tid);
      });

      const searchEl = $('uiInspectorSearch');
      if (searchEl) {
        searchEl.addEventListener('input', () => {
          searchQuery = searchEl.value || '';
          renderDrawerBody();
        });
      }

      const enableTabBtn = $('uiInspectorEnableTabBtn');
      if (enableTabBtn) {
        enableTabBtn.addEventListener('click', () => {
          const tab = currentStudioTab();
          const grp = tab === 'timeline' ? 'tab2' : (tab === 'srt' ? 'tab3' : 'tab1');
          api.enableGroup(grp);
        });
      }

      const resetBtn = $('uiInspectorResetBtn');
      if (resetBtn) {
        resetBtn.addEventListener('click', () => api.resetAll());
      }
    }
  }

  function renderDrawerBody() {
    const filtersHost = $('uiInspectorFilters');
    const groupsHost = $('uiInspectorGroupsHost');
    if (!filtersHost || !groupsHost) return;

    const filterDefs = [
      ['all', `Tất cả (${TARGETS.length})`],
      ['global', 'Toàn cục (4)'],
      ['tab1', 'Tab 1 (8)'],
      ['tab2', 'Tab 2 (7)'],
      ['tab3', 'Tab 3 (5)'],
      ['modal', 'Modal (5)']
    ];

    filtersHost.innerHTML = filterDefs.map(([id, label]) =>
      `<button type="button" class="uii-pill ${filterGroup === id ? 'is-active' : ''}" data-uii-filter="${id}" aria-pressed="${filterGroup === id}">${esc(label)}</button>`
    ).join('');

    const q = searchQuery.trim().toLowerCase();
    const visibleGroups = Object.values(GROUP_META).filter(g => filterGroup === 'all' || filterGroup === g.id);

    const blocks = visibleGroups.map(g => {
      const items = TARGETS.filter(t => {
        if (t.group !== g.id) return false;
        if (!q) return true;
        return `${t.id} ${t.label} ${t.description}`.toLowerCase().includes(q);
      });
      if (!items.length) return '';
      const rowsHtml = items.map(t => {
        const on = activeTargets.has(t.id);
        const reqNote = Array.isArray(t.requires) && t.requires.length
          ? `<span class="uii-req-tag">Yêu cầu: ${esc(t.requires.join(', '))}</span>`
          : '';
        return (
          `<div class="uii-row ${on ? 'is-active' : ''}" data-target-id="${esc(t.id)}">` +
            `<div class="uii-row-copy">` +
              `<div class="uii-row-title"><span>${esc(t.label)}</span><span class="uii-row-id">${esc(t.id)}</span></div>` +
              `<p class="uii-row-desc">${esc(t.description)}</p>` +
              reqNote +
            `</div>` +
            `<label class="uii-switch" title="Bật/tắt xem trước ${esc(t.label)}">` +
              `<input type="checkbox" role="switch" class="uii-toggle-input" data-uii-target="${esc(t.id)}" ${on ? 'checked' : ''} aria-label="${esc(t.label)}">` +
              `<span class="uii-switch-track" aria-hidden="true"></span>` +
            `</label>` +
          `</div>`
        );
      }).join('');

      return (
        `<section class="uii-group" data-group-id="${esc(g.id)}">` +
          `<div class="uii-group-head">` +
            `<h3>${esc(g.label)}</h3>` +
            `<div class="uii-group-actions">` +
              `<button type="button" class="uii-mini-link" data-uii-act="enable-group" data-group="${esc(g.id)}">Bật nhóm</button>` +
              `<button type="button" class="uii-mini-link" data-uii-act="disable-group" data-group="${esc(g.id)}">Tắt</button>` +
            `</div>` +
          `</div>` +
          `<div class="uii-list">${rowsHtml}</div>` +
        `</section>`
      );
    }).filter(Boolean).join('');

    groupsHost.innerHTML = blocks || '<div class="uii-empty">Không tìm thấy vùng UI ẩn nào khớp bộ lọc.</div>';
  }

  function syncUi() {
    ensureDomMounts();
    const count = activeTargets.size;
    if (document.body) {
      document.body.dataset.uiInspectorActive = count > 0 ? 'true' : 'false';
      document.body.dataset.uiInspectorCount = String(count);
    }

    const toggleBtn = $('uiInspectorToggleBtn');
    const badge = $('uiInspectorBadge');
    const mount = $('uiInspectorMount');
    const banner = $('uiInspectorBanner');
    const bannerText = $('uiInspectorBannerText');
    const drawer = $('uiInspectorDrawer');

    if (toggleBtn) {
      toggleBtn.setAttribute('aria-expanded', String(drawerOpen));
      toggleBtn.classList.toggle('is-active', drawerOpen || count > 0);
    }
    if (badge) {
      badge.textContent = String(count);
      badge.hidden = count === 0;
    }
    if (banner) {
      banner.hidden = count === 0;
    }
    if (bannerText) {
      bannerText.textContent = `Đang xem trước ${count} vùng UI ẩn — thao tác ghi thật đã được chặn an toàn.`;
    }
    if (drawer) {
      drawer.hidden = !drawerOpen;
    }
    if (mount) {
      mount.classList.toggle('is-mounted', drawerOpen || count > 0);
    }
    if (drawerOpen) {
      renderDrawerBody();
    }
  }

  // =========================================================================
  // PUBLIC API (window.SunnyUiInspector)
  // =========================================================================
  const api = {
    open() {
      drawerOpen = true;
      syncUi();
      syncGlassField();
      return this.getState();
    },

    close() {
      drawerOpen = false;
      syncUi();
      syncGlassField();
      return this.getState();
    },

    toggleDrawer() {
      return drawerOpen ? this.close() : this.open();
    },

    enable(targetId, opts = {}) {
      if (!findTarget(targetId)) return false;
      const ok = enableTargetInternal(targetId, false, opts);
      syncUi();
      syncGlassField();
      return ok;
    },

    disable(targetId) {
      if (!activeTargets.has(targetId)) return false;
      const ok = disableTargetInternal(targetId);
      if (!isPreviewMode()) {
        cleanupAfterExitPreview();
      } else {
        syncUi();
        syncGlassField();
      }
      return ok;
    },

    toggle(targetId, opts = {}) {
      if (activeTargets.has(targetId)) {
        this.disable(targetId);
        return false;
      }
      this.enable(targetId, opts);
      return activeTargets.has(targetId);
    },

    isTargetActive(targetId) {
      return activeTargets.has(targetId);
    },

    enableGroup(groupId, opts = {}) {
      const groupTargets = TARGETS.filter(t => t.group === groupId);
      if (!groupTargets.length) return [];

      const skipIds = new Set();
      if (groupId === 'tab1') {
        skipIds.add('tab1.folder_scan');
        skipIds.add('tab1.folder_analyzing');
      } else if (groupId === 'tab3') {
        skipIds.add('tab3.advanced_raw_srt');
      } else if (groupId === 'modal') {
        groupTargets.forEach(t => {
          if (t.id !== 'modal.settings_auto') skipIds.add(t.id);
        });
      }

      const activated = [];
      for (const t of groupTargets) {
        if (skipIds.has(t.id)) continue;
        if (enableTargetInternal(t.id, false, opts)) {
          activated.push(t.id);
        }
      }
      syncUi();
      syncGlassField();
      return activated;
    },

    disableGroup(groupId) {
      const groupTargets = TARGETS.filter(t => t.group === groupId);
      for (const t of [...groupTargets].reverse()) {
        if (activeTargets.has(t.id)) {
          disableTargetInternal(t.id);
        }
      }
      if (!isPreviewMode()) {
        cleanupAfterExitPreview();
      } else {
        syncUi();
        syncGlassField();
      }
      return this.getState();
    },

    resetAll() {
      isTearingDown = true;
      try {
        for (const tid of [...activeTargets].reverse()) {
          if (activeTargets.has(tid)) {
            disableTargetInternal(tid);
          }
        }
        activeTargets.clear();
        autoPrerequisites.clear();
        snapshotMap.clear();
        for (const tid of [...markedPreviewEls.keys()]) {
          unmarkPreviewElements(tid);
        }

        try { window.SunnyFolderIntake?.restoreLiveSnapshot?.(); } catch (_) {}
        try { window.SunnyWorkflow?.restoreLiveSnapshot?.(); } catch (_) {}
        try { window.SunnySources?.restoreLiveSnapshot?.(); } catch (_) {}
        try { window.SunnyEmbeddedTimeline?.restoreLiveSnapshot?.(); } catch (_) {}
        try { window.SunnyElevenLabsStt?.restoreLiveSnapshot?.(); } catch (_) {}
        try { window.SunnySettingsWorkspace?.restorePreviewMode?.(); } catch (_) {}

        const overlay = $('settingsModalOverlay');
        if (overlay?.classList.contains('open')) {
          try { window.closeSettingsModal?.(); } catch (_) {}
        }
        const zoomOverlay = $('importZoomOverlay');
        if (zoomOverlay) zoomOverlay.classList.remove('open');
        ['sourceLibraryDialog', 'workflowDialog', 'atelierSkuDialog'].forEach(id => {
          const dlg = $(id);
          if (dlg?.open) {
            try { dlg.close('preview-reset'); } catch (_) {}
          }
        });
      } finally {
        isTearingDown = false;
      }

      cleanupAfterExitPreview();
      return { ok: true, activeCount: activeTargets.size };
    },

    getState() {
      return {
        open: drawerOpen,
        previewMode: isPreviewMode(),
        activeMode: currentStudioTab(),
        activeCount: activeTargets.size,
        activeTargets: Array.from(activeTargets),
        filterGroup,
        searchQuery
      };
    },

    listTargets() {
      return TARGETS.map(t => ({
        id: t.id,
        group: t.group,
        tab: t.tab,
        label: t.label,
        description: t.description,
        exclusiveGroup: t.exclusiveGroup || null,
        requires: t.requires ? [...t.requires] : [],
        active: activeTargets.has(t.id)
      }));
    },

    syncModalClosed
  };

  window.SunnyUiInspector = Object.freeze(api);

  function init() {
    installGlobalGuardrails();
    syncUi();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
})();
