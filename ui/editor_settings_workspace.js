(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const shell = document.querySelector('.settings-shell-3d');
  if (!shell) return;

  // 4-Tab Unified Settings Architecture (9:16 preview only shown on captions / logo / stickers)
  const tools = [
    {
      id: 'style',
      label: '1. Phong cách dựng',
      hasPreview: false,
      icon: 'M4 5v14l8-7Zm16 0v14l-8-7Z',
      sections: [
        ['auto', 'Nhịp & Chế độ dựng', 'auto', false],
        ['transitions', 'Chuyển cảnh', 'transitions', false],
        ['captions', 'Phụ đề & Chữ', 'presentation', false],
        ['logo', 'Logo thương hiệu', 'presentation', false],
        ['color_filter', 'Bộ lọc màu & Da', 'creative', false],
        ['audio', 'Âm thanh & Nhạc nền', 'audio', false]
      ]
    },
    {
      id: 'skills',
      label: '2. Kỹ năng dựng',
      hasPreview: false,
      icon: 'M13 2 3 14h9l-1 8 10-12h-9l1-8Z',
      sections: [
        ['skills', 'Kỹ năng tự động (Skills)', 'skills', false]
      ]
    },
    {
      id: 'ai',
      label: '3. Kết nối AI',
      hasPreview: false,
      icon: 'M12 2a4 4 0 0 1 4 4v1h1a3 3 0 0 1 0 6h-1v2a4 4 0 0 1-8 0v-2H7a3 3 0 0 1 0-6h1V6a4 4 0 0 1 4-4Z',
      sections: [
        ['ai', 'Codex · Claude · Gemini · OpenAI', 'ai', false]
      ]
    },
    {
      id: 'advanced',
      label: '4. Nâng cao / Kỹ thuật',
      hasPreview: false,
      icon: 'M12 3v3m0 12v3M3 12h3m12 0h3M6 6l2 2m8 8 2 2M6 18l2-2m8-8 2-2M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
      sections: [
        ['basic', 'Màu chi tiết (22)', 'image', false],
        ['skin', 'Làm đẹp (51)', 'image', false],
        ['hsl', 'HSL 8 kênh', 'image', true],
        ['framing', 'Khung hình & Mặt nạ', 'creative', true],
        ['effects', 'Hiệu ứng Scene/Body', 'creative', true],
        ['motion', 'Chuyển động', 'creative', true],
        ['animations', 'Hoạt ảnh Video', 'creative', true],
        ['mask', 'Mặt nạ (6 hình)', 'creative', true],
        ['voice', 'Bộ lọc giọng (403)', 'voice', true],
        ['stickers', 'Nhãn dán (Sticker)', 'presentation', true],
        ['system', 'Hệ thống & API Keys', 'system', false]
      ]
    }
  ];

  let uiMode = 'basic';
  try { uiMode = localStorage.getItem('sunny.stgUiMode') === 'advanced' ? 'advanced' : 'basic'; } catch {}
  const remembered = Object.fromEntries(tools.map(tool => [tool.id, tool.sections[0][0]]));
  let previewSnapshot = null;

  const toolbarWrap = document.createElement('div');
  toolbarWrap.className = 'studio-settings-topbar';

  const toolbar = document.createElement('nav');
  toolbar.className = 'studio-settings-tools';
  toolbar.setAttribute('role', 'tablist');
  toolbar.setAttribute('aria-label', '4 Mục Cài đặt & Mở rộng');
  toolbar.innerHTML = tools.map(tool =>
    `<button type="button" id="studioTool_${tool.id}" class="studio-tool" role="tab" aria-controls="settingsMainBody" aria-selected="false" tabindex="-1" data-studio-tool="${tool.id}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${tool.icon}"/></svg><span>${tool.label}</span></button>`
  ).join('');

  const modeSwitch = document.createElement('div');
  modeSwitch.className = 'studio-mode-switch';
  modeSwitch.setAttribute('role', 'group');
  modeSwitch.setAttribute('aria-label', 'Mức hiển thị Cấu hình Studio');
  modeSwitch.innerHTML = `
    <span class="studio-mode-label">Hiển thị:</span>
    <button type="button" data-stg-mode="basic" aria-pressed="${uiMode === 'basic'}">Cơ bản</button>
    <button type="button" data-stg-mode="advanced" aria-pressed="${uiMode === 'advanced'}">Nâng cao (100% CapCut)</button>
  `;

  toolbarWrap.append(toolbar, modeSwitch);
  shell.classList.add('studio-settings-layout');
  shell.querySelector('.settings-header-3d').after(toolbarWrap);

  const workspace = shell.querySelector('.settings-workspace-3d');
  const legacySidebar = workspace.querySelector('.settings-sidebar-3d');
  if (legacySidebar) legacySidebar.hidden = true;

  const inspector = document.createElement('section');
  inspector.className = 'studio-settings-inspector';
  inspector.innerHTML = `
    <header class="studio-inspector-head">
      <div class="studio-inspector-title">
        <h3 id="studioInspectorTitle">Cấu hình Studio</h3>
        <span id="studioInspectorScopeBadge">CẤU HÌNH LÔ MỚI · BẤM LƯU ĐỂ ÁP DỤNG</span>
      </div>
      <div id="studioSystemInstantBanner" class="studio-instant-banner" hidden>
        ⚡ <b>Lưu tức thì riêng cho PC này</b> — Mọi thay đổi API Key và thư mục tại đây có hiệu lực ngay lập tức, không cần bấm Lưu cấu hình chung.
      </div>
      <nav id="studioInspectorTabs" role="tablist" aria-label="Thông số đang chỉnh"></nav>
    </header>
    <p id="studioSettingsLoading" role="status">Đang tải cấu hình…</p>
  `;
  inspector.append($('settingsMainBody'));
  workspace.append(inspector);

  const preview = $('stgPresentationPreview');
  workspace.prepend(preview);
  const context = document.createElement('p');
  context.id = 'studioPreviewContext';
  context.className = 'studio-preview-context';
  preview.querySelector('.settings-preview-head')?.after(context);

  const details = document.createElement('details');
  details.className = 'studio-preview-options';
  details.innerHTML = '<summary>Căn chỉnh &amp; nội dung mẫu</summary>';
  const fields = preview.querySelector('.settings-preview-fields');
  const backgroundLabel = preview.querySelector('label[for="stgPreviewBackground"]');
  if (fields) {
    fields.before(details);
    let node = fields;
    while (node && node !== backgroundLabel) {
      const next = node.nextSibling;
      details.append(node);
      node = next;
    }
  }
  const disc = preview.querySelector('.preview-disclaimer');
  const otherDetails = preview.querySelector('details:not(.studio-preview-options)');
  if (disc && otherDetails) otherDetails.append(disc);
  $('settingsMainBody').setAttribute('role', 'tabpanel');

  function visibleSections(tool) {
    if (uiMode === 'advanced') return tool.sections;
    const base = tool.sections.filter(s => !s[3]);
    return base.length ? base : [tool.sections[0]];
  }

  function current() {
    const tab = STG.activeTab || 'auto';
    const section = tab === 'presentation' ? (STG.presSubTab || 'captions')
      : tab === 'creative' ? (STG.creativeSubTab || 'color_filter')
      : tab === 'image' ? (STG.imageSubTab || 'basic')
      : tab;
    const tool = tools.find(t => t.sections.some(item => item[0] === section && item[2] === tab)) || tools[0];
    return { tool, section };
  }

  function setMode(nextMode, opts = {}) {
    uiMode = nextMode === 'advanced' ? 'advanced' : 'basic';
    if (opts.persist !== false && !window.SunnyUiInspector?.getState?.().previewMode) {
      try { localStorage.setItem('sunny.stgUiMode', uiMode); } catch {}
    }
    shell.dataset.studioMode = uiMode;
    modeSwitch.querySelectorAll('[data-stg-mode]').forEach(btn => {
      btn.setAttribute('aria-pressed', String(btn.dataset.stgMode === uiMode));
    });
    const { tool, section } = current();
    const list = visibleSections(tool);
    if (list.length && !list.some(item => item[0] === section)) {
      const fallback = list[0];
      remembered[tool.id] = fallback[0];
      if (fallback[2] === 'presentation') STG.presSubTab = fallback[0];
      if (fallback[2] === 'creative') STG.creativeSubTab = fallback[0];
      if (fallback[2] === 'image') STG.imageSubTab = fallback[0];
      switchSettingsTab(fallback[2]);
    }
    // Force section tabs rebuild
    const tabs = $('studioInspectorTabs');
    if (tabs) tabs.dataset.tool = '';
    sync();
    if (typeof window.renderActiveSettingsPane === 'function' && STG.draft) {
      window.renderActiveSettingsPane();
    }
  }

  function sync() {
    let { tool, section } = current();
    const secList = visibleSections(tool);
    if (secList.length && !secList.some(item => item[0] === section)) {
      const fallback = secList[0];
      section = fallback[0];
      if (fallback[2] === 'presentation') STG.presSubTab = section;
      if (fallback[2] === 'creative') STG.creativeSubTab = section;
      if (fallback[2] === 'image') STG.imageSubTab = section;
    }
    remembered[tool.id] = section;
    shell.dataset.studioTool = tool.id;
    shell.dataset.studioSection = section;
    shell.dataset.studioMode = uiMode;
    const showPreview = ['captions', 'logo', 'stickers'].includes(section);
    shell.dataset.hasPreview = showPreview ? '1' : '0';
    preview.dataset.hasPreview = showPreview ? '1' : '0';
    preview.hidden = !showPreview;

    toolbar.querySelectorAll('[data-studio-tool]').forEach(button => {
      const active = button.dataset.studioTool === tool.id;
      button.setAttribute('aria-selected', String(active));
      button.tabIndex = active ? 0 : -1;
      button.disabled = !STG.draft && !['skills', 'ai'].includes(button.dataset.studioTool);
    });

    $('studioInspectorTitle').textContent = tool.label;
    const isSys = section === 'system';
    const scopeBadge = $('studioInspectorScopeBadge');
    if (scopeBadge) {
      if (section === 'skills') scopeBadge.textContent = 'BẬT / TẮT TỨC THÌ';
      else if (section === 'ai') scopeBadge.textContent = 'CHỌN XONG BẤM "LƯU KẾT NỐI AI"';
      else scopeBadge.textContent = isSys ? 'LƯU TỨC THÌ · RIÊNG PC NÀY' : 'CẤU HÌNH DỰNG MỚI · BẤM LƯU ĐỂ ÁP DỤNG';
    }
    const banner = $('studioSystemInstantBanner');
    if (banner) banner.hidden = !isSys;

    const tabs = $('studioInspectorTabs');
    const tabsKey = `${tool.id}:${uiMode}`;
    if (tabs.dataset.tool !== tabsKey) {
      tabs.dataset.tool = tabsKey;
      tabs.innerHTML = secList.map(([key, label]) =>
        `<button type="button" id="studioSection_${key}" role="tab" aria-controls="settingsMainBody" aria-selected="false" tabindex="-1" data-studio-section="${key}">${label}</button>`
      ).join('');
    }
    tabs.querySelectorAll('[data-studio-section]').forEach(button => {
      const active = button.dataset.studioSection === section;
      button.setAttribute('aria-selected', String(active));
      button.tabIndex = active ? 0 : -1;
    });
    $('settingsMainBody').setAttribute('aria-labelledby', 'studioSection_' + section);
    $('studioSettingsLoading').hidden = Boolean(STG.draft) || ['skills', 'ai'].includes(section);

    const notes = {
      captions: 'Xem trước trực tiếp bố cục 9:16. Phụ đề, font chữ, viền, bóng và hộp nền đồng bộ 100% với CapCut.',
      logo: 'Xem trước vị trí và độ trong suốt của Logo thương hiệu trên khung hình dọc 9:16.',
      stickers: 'Xem trước vị trí nhãn dán trang trí trên khung hình 9:16.'
    };
    context.textContent = notes[section] || '';
  }

  function select(toolId, sectionId) {
    const tool = tools.find(t => t.id === toolId);
    if (!tool) return;
    if (shell.classList.contains('preview-expanded') && $('stgPreviewExpand')) $('stgPreviewExpand').click();
    const list = visibleSections(tool);
    const targetSec = list.find(item => item[0] === (sectionId || remembered[toolId])) || list[0];
    if (targetSec[2] === 'presentation') STG.presSubTab = targetSec[0];
    if (targetSec[2] === 'creative') STG.creativeSubTab = targetSec[0];
    if (targetSec[2] === 'image') STG.imageSubTab = targetSec[0];
    switchSettingsTab(targetSec[2]);
    $('settingsMainBody').scrollTop = 0;
    sync();
  }

  toolbar.addEventListener('click', event => {
    const button = event.target.closest('[data-studio-tool]');
    if (button) select(button.dataset.studioTool);
  });
  modeSwitch.addEventListener('click', event => {
    const btn = event.target.closest('[data-stg-mode]');
    if (btn) setMode(btn.dataset.stgMode);
  });
  $('studioInspectorTabs').addEventListener('click', event => {
    const button = event.target.closest('[data-studio-section]');
    if (button) select(current().tool.id, button.dataset.studioSection);
  });
  for (const nav of [toolbar, $('studioInspectorTabs')]) nav.addEventListener('keydown', event => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key) || event.target.getAttribute('role') !== 'tab') return;
    const buttons = [...nav.querySelectorAll('[role="tab"]')];
    const index = buttons.indexOf(event.target);
    const next = event.key === 'Home' ? 0 : event.key === 'End' ? buttons.length - 1 : (index + (event.key === 'ArrowRight' ? 1 : -1) + buttons.length) % buttons.length;
    event.preventDefault();
    buttons[next].click();
    buttons[next].focus({ preventScroll: true });
    buttons[next].scrollIntoView({ block: 'nearest', inline: 'nearest' });
  });

  function previewMode(nextMode, sectionKey = 'captions') {
    if (!previewSnapshot) {
      previewSnapshot = {
        uiMode,
        remembered: { ...remembered },
        activeTab: typeof STG !== 'undefined' ? STG.activeTab : 'auto',
        presSubTab: typeof STG !== 'undefined' ? STG.presSubTab : 'captions'
      };
    }
    setMode(nextMode, { persist: false });
    if (sectionKey) {
      if (typeof STG !== 'undefined' && ['captions', 'logo', 'stickers'].includes(sectionKey)) {
        STG.presSubTab = sectionKey;
      }
      select('style', sectionKey);
    }
  }

  function restorePreviewMode() {
    if (!previewSnapshot) return;
    const snap = previewSnapshot;
    previewSnapshot = null;
    Object.assign(remembered, snap.remembered || {});
    if (typeof STG !== 'undefined') {
      STG.presSubTab = snap.presSubTab || 'captions';
      if (snap.activeTab) switchSettingsTab(snap.activeTab);
    }
    setMode(snap.uiMode, { persist: false });
  }

  window.SunnySettingsWorkspace = Object.freeze({
    sync,
    select,
    setMode,
    previewMode,
    restorePreviewMode,
    getMode: () => uiMode
  });
  sync();
})();
