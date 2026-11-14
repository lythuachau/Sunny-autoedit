(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const shell = document.querySelector('.settings-shell-3d');
  if (!shell) return;
  const tools = [
    {id:'video', label:'Video', icon:'M4 5h12v14H4zM16 10l5-3v10l-5-3', sections:[['framing','Cơ bản','creative'],['motion','Chuyển động','creative'],['animations','Hiệu ứng động','creative'],['mask','Mặt nạ','creative'],['skin','Làm mịn','image']]},
    {id:'text', label:'Văn bản', icon:'M4 5h16M12 5v15M8 20h8', sections:[['title','Tiêu đề','presentation'],['captions','Phụ đề','presentation']]},
    {id:'stickers', label:'Nhãn dán', icon:'M4 4h16v10l-6 6H4zM14 20v-6h6', sections:[['logo','Logo','presentation'],['stickers','Nhãn dán','presentation']]},
    {id:'effects', label:'Hiệu ứng', icon:'m12 3 2.7 5.5 6.1.9-4.4 4.3 1 6.1-5.4-2.9-5.4 2.9 1-6.1-4.4-4.3 6.1-.9Z', sections:[['effects','Hiệu ứng video','creative']]},
    {id:'transitions', label:'Chuyển tiếp', icon:'M4 5v14l8-7Zm16 0v14l-8-7Z', sections:[['transitions','Chuyển tiếp','transitions']]},
    {id:'filters', label:'Bộ lọc', icon:'M8 15a5 5 0 1 1 8 0M6 13a5 5 0 1 0 6 8M18 13a5 5 0 1 1-6 8', sections:[['color_filter','Bộ lọc màu','creative']]},
    {id:'adjust', label:'Điều chỉnh', icon:'M3 6h18M3 12h18M3 18h18M8 3v6M16 9v6M10 15v6', sections:[['basic','Cơ bản','image'],['hsl','HSL','image']]},
    {id:'setup', label:'Thiết lập', icon:'M12 3v3m0 12v3M3 12h3m12 0h3M6 6l2 2m8 8 2 2M6 18l2-2m8-8 2-2M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0', sections:[['auto','Preset & AUTO','auto'],['voice','Giọng đọc','voice'],['audio','Phối âm','audio'],['import','Nhập từ ảnh','import'],['system','Hệ thống','system']]}
  ];
  const remembered = Object.fromEntries(tools.map(tool => [tool.id, tool.sections[0][0]]));
  const toolbar = document.createElement('nav');
  toolbar.className = 'studio-settings-tools';
  toolbar.setAttribute('role','tablist');
  toolbar.setAttribute('aria-label','Nhóm công cụ cấu hình');
  toolbar.innerHTML = tools.map(tool => `<button type="button" id="studioTool_${tool.id}" class="studio-tool" role="tab" aria-controls="settingsMainBody" aria-selected="false" tabindex="-1" data-studio-tool="${tool.id}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${tool.icon}"/></svg><span>${tool.label}</span></button>`).join('');
  shell.classList.add('studio-settings-layout');
  shell.querySelector('.settings-header-3d').after(toolbar);
  const workspace = shell.querySelector('.settings-workspace-3d');
  workspace.querySelector('.settings-sidebar-3d').hidden = true;
  const inspector = document.createElement('section');
  inspector.className = 'studio-settings-inspector';
  inspector.innerHTML = '<header class="studio-inspector-head"><div class="studio-inspector-title"><h3 id="studioInspectorTitle">Thiết lập</h3><span>CẤU HÌNH LÔ MỚI</span></div><nav id="studioInspectorTabs" role="tablist" aria-label="Thông số đang chỉnh"></nav></header><p id="studioSettingsLoading" role="status">Đang tải cấu hình…</p>';
  inspector.append($('settingsMainBody'));
  workspace.append(inspector);
  const preview = $('stgPresentationPreview');
  workspace.prepend(preview);
  const context = document.createElement('p');
  context.id = 'studioPreviewContext';
  context.className = 'studio-preview-context';
  preview.querySelector('.settings-preview-head').after(context);
  const details = document.createElement('details');
  details.className = 'studio-preview-options';
  details.innerHTML = '<summary>Căn chỉnh & nội dung mẫu</summary>';
  const fields = preview.querySelector('.settings-preview-fields');
  const backgroundLabel = preview.querySelector('label[for="stgPreviewBackground"]');
  fields.before(details);
  let node = fields;
  while (node && node !== backgroundLabel) {
    const next = node.nextSibling;
    details.append(node);
    node = next;
  }
  preview.querySelector('details:not(.studio-preview-options)').append(preview.querySelector('.preview-disclaimer'));
  $('settingsMainBody').setAttribute('role','tabpanel');

  function current() {
    const tab = STG.activeTab;
    const section = tab === 'presentation' ? STG.presSubTab : tab === 'creative' ? STG.creativeSubTab : tab === 'image' ? STG.imageSubTab : tab;
    const tool = tools.find(tool => tool.sections.some(item => item[0] === section && item[2] === tab)) || tools[7];
    return {tool, section};
  }

  function sync() {
    const {tool, section} = current();
    remembered[tool.id] = section;
    shell.dataset.studioTool = tool.id;
    shell.dataset.studioSection = section;
    toolbar.querySelectorAll('[data-studio-tool]').forEach(button => {
      const active = button.dataset.studioTool === tool.id;
      button.setAttribute('aria-selected',String(active));
      button.tabIndex = active ? 0 : -1;
      button.disabled = !STG.draft;
    });
    $('studioInspectorTitle').textContent = tool.label;
    const tabs = $('studioInspectorTabs');
    if (tabs.dataset.tool !== tool.id) {
      tabs.dataset.tool = tool.id;
      tabs.innerHTML = tool.sections.map(([key,label]) => `<button type="button" id="studioSection_${key}" role="tab" aria-controls="settingsMainBody" aria-selected="false" tabindex="-1" data-studio-section="${key}">${label}</button>`).join('');
    }
    tabs.querySelectorAll('[data-studio-section]').forEach(button => {
      const active = button.dataset.studioSection === section;
      button.setAttribute('aria-selected',String(active));
      button.tabIndex = active ? 0 : -1;
    });
    $('settingsMainBody').setAttribute('aria-labelledby','studioSection_'+section);
    $('studioSettingsLoading').hidden = Boolean(STG.draft);
    const notes = {
      text:'Chữ, màu, viền và vị trí theo bản nháp. Bóng và hoạt ảnh cần đối chiếu trong CapCut.',
      stickers:'Logo xem theo ảnh đã xác minh. Nhãn dán native được hiển thị khi mở draft trong CapCut.',
      setup:'Khung tham chiếu bố cục · mọi thay đổi chỉ áp dụng sau khi lưu và dựng lượt mới.',
      video:'Xem bố cục chữ/logo trên ảnh gốc. Khung hình, mặt nạ, làm mịn và chuyển động áp dụng khi dựng.',
      effects:'Ảnh gốc chưa áp hiệu ứng native. Thông số đã chọn được ghi vào draft CapCut.',
      transitions:'Khung tham chiếu tĩnh. Chuyển tiếp và nhịp chuyển cảnh được kiểm tra trên draft CapCut.',
      filters:'Ảnh gốc chưa áp bộ lọc màu. Cường độ và phạm vi được áp dụng khi dựng.',
      adjust:'Ảnh gốc chưa áp điều chỉnh màu/HSL. Giá trị tại bảng bên phải được ghi vào draft.'
    };
    context.textContent = notes[tool.id];
  }

  function select(toolId, sectionId) {
    const tool = tools.find(tool => tool.id === toolId);
    if (!tool) return;
    if (shell.classList.contains('preview-expanded')) $('stgPreviewExpand').click();
    const section = tool.sections.find(item => item[0] === (sectionId || remembered[toolId])) || tool.sections[0];
    if (section[2] === 'presentation') STG.presSubTab = section[0];
    if (section[2] === 'creative') STG.creativeSubTab = section[0];
    if (section[2] === 'image') STG.imageSubTab = section[0];
    switchSettingsTab(section[2]);
    $('settingsMainBody').scrollTop = 0;
    sync();
  }

  toolbar.addEventListener('click',event => {
    const button = event.target.closest('[data-studio-tool]');
    if (button) select(button.dataset.studioTool);
  });
  $('studioInspectorTabs').addEventListener('click',event => {
    const button = event.target.closest('[data-studio-section]');
    if (button) select(current().tool.id,button.dataset.studioSection);
  });
  for (const nav of [toolbar,$('studioInspectorTabs')]) nav.addEventListener('keydown',event => {
    if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key) || event.target.getAttribute('role') !== 'tab') return;
    const buttons = [...nav.querySelectorAll('[role="tab"]')];
    const index = buttons.indexOf(event.target);
    const next = event.key === 'Home' ? 0 : event.key === 'End' ? buttons.length-1 : (index+(event.key==='ArrowRight'?1:-1)+buttons.length)%buttons.length;
    event.preventDefault();
    buttons[next].click();
    buttons[next].focus({preventScroll:true});
    buttons[next].scrollIntoView({block:'nearest',inline:'nearest'});
  });
  window.SunnySettingsWorkspace = Object.freeze({sync,select});
  sync();
})();
