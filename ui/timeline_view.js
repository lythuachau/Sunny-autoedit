(() => {
  'use strict';
  const names = {logo:'Logo', subtitle:'Phụ đề', video:'Video', voice:'Voice', music:'Nhạc'};
  const {formatTime, frameUs} = window.SunnyTimelineModel;
  function create(root, model, actions) {
    const toolId = `tools-${crypto.randomUUID()}`;
    root.innerHTML = `<section class="tl-workbench" aria-label="Xem bài dựng" aria-keyshortcuts="Space">
      <header class="tl-header"><div><p class="tl-eyebrow">SUNNY GEMS / BÀI DỰNG THỬ</p><h1>Xem bản nháp</h1></div><span class="tl-badge">Preview cơ bản</span></header>
      <p class="tl-scope">Hiệu ứng và font chốt trong CapCut · Chỉ xem, chưa sửa bản dựng</p>
      <div class="tl-summary"></div><div class="tl-main"><div class="tl-monitor"><canvas width="1080" height="1920" role="button" tabindex="0" aria-label="Phát bản nháp" aria-description="Bấm khung hình hoặc nhấn Space để phát hay tạm dừng. Không thay đổi bản dựng." aria-pressed="false" aria-disabled="false" aria-keyshortcuts="Space Enter"></canvas><div class="tl-position-preview" aria-hidden="true"><strong></strong><span>Thả để xem tại đây</span></div></div>
      <aside class="tl-detail"><h2></h2><p class="tl-scene-state"></p><div class="tl-tool-tabs" role="tablist" aria-label="Chỉnh sửa cảnh đang chọn" hidden><button type="button" role="tab" id="${toolId}-video" data-tool="video" aria-selected="true" aria-controls="${toolId}-video-panel">Video</button><button type="button" role="tab" id="${toolId}-caption" data-tool="caption" aria-selected="false" aria-controls="${toolId}-caption-panel" tabindex="-1">Phụ đề</button></div><div id="${toolId}-video-panel" class="tl-source-controls" role="tabpanel" aria-labelledby="${toolId}-video" hidden></div><div id="${toolId}-caption-panel" class="tl-caption-controls" hidden></div><p class="tl-caption" aria-label="Phụ đề tại vị trí đang xem"></p><details><summary>Lời đọc &amp; bằng chứng</summary><h3>Lời đọc tại cảnh</h3><p class="tl-voice-text"></p><h3>Vì sao chọn cảnh</h3><p class="tl-reason"></p><p class="tl-source"></p><ul class="tl-evidence"></ul><p class="tl-warning"></p></details></aside></div>
      <section class="tl-dock" aria-label="Timeline bản nháp"><div class="tl-dock-top"><h2><span class="tl-play-indicator" aria-hidden="true"></span>Timeline</h2>
      <span class="tl-time" aria-label="Vị trí phát và tổng thời lượng" aria-live="off"></span><label class="tl-mute" title="Bật / tắt tiếng"><input type="checkbox" aria-label="Tắt tiếng bản nháp"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11 5 6 9H3v6h3l5 4V5Z"/><path class="tl-sound-on" d="M15 8a6 6 0 0 1 0 8m3-11a10 10 0 0 1 0 14"/><path class="tl-sound-off" d="m16 9 5 6m0-6-5 6"/></svg></label></div>
      <div class="tl-scroll" tabindex="0" aria-label="Các lớp timeline, cuộn ngang để xem"><div class="tl-timeline"><div class="tl-ruler"><input class="tl-scrub" type="range" min="0" step="1" value="0" aria-label="Vị trí phát trên timeline" aria-description="Bấm hoặc kéo trên timeline để tua. Dùng phím mũi tên để tua từng khung hình, Space để phát hoặc dừng."></div><div class="tl-rows"></div><div class="tl-playhead" aria-hidden="true"></div></div></div>
      <footer class="tl-dock-footer"><div class="tl-message" role="status" aria-live="polite"></div><p class="tl-footnote"><kbd>Space</kbd> Phát / dừng · Bấm / kéo để tua</p><p class="tl-legend">Vàng: cần xem · Nét đứt: chờ nguồn</p></footer></section>
      <div class="tl-media-bin" hidden></div></section>`;
    const get = selector => root.querySelector(selector);
    const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
    const detail = get('.tl-detail');
    let detailAnimation, scrubbing = false;
    const stopMotion = () => { if (motion.matches) detailAnimation?.cancel(); };
    motion.addEventListener('change',stopMotion);
    const elements = {root, canvas:get('canvas'), time:get('.tl-time'), mute:get('.tl-mute input'), range:get('.tl-scrub'), message:get('.tl-message'), bin:get('.tl-media-bin'), captionHost:get('.tl-caption-controls'), sourceHost:get('.tl-source-controls')};
    const toolEvents = new AbortController(), tabs = [...root.querySelectorAll('[data-tool]')];
    function showTool(kind) {
      const host = kind === 'video' ? elements.sourceHost : elements.captionHost;
      if (!host.childElementCount) return;
      elements.sourceHost.hidden = kind !== 'video'; elements.captionHost.hidden = kind !== 'caption';
      for (const tab of tabs) { tab.setAttribute('aria-selected',String(tab.dataset.tool === kind)); tab.tabIndex = tab.dataset.tool === kind ? 0 : -1; }
      actions.onToolChange?.(kind);
    }
    for (const [index,tab] of tabs.entries()) {
      tab.addEventListener('click',() => showTool(tab.dataset.tool),{signal:toolEvents.signal});
      tab.addEventListener('keydown',event => {
        if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return;
        event.preventDefault(); const next = event.key === 'Home' ? 0 : event.key === 'End' ? 1 : 1-index;
        if (!tabs[next].hidden && !tabs[next].disabled) { showTool(tabs[next].dataset.tool); tabs[next].focus(); }
      },{signal:toolEvents.signal});
    }
    elements.range.max = model.manifest.duration_frames - 1;
    const video = model.tracks.get('video'), missing = video.filter(c => model.scenes.get(c.scene_id).placeholder).length;
    const captionWarnings = new Set((model.payload.caption_review?.items || []).map(item => item.clip_id));
    get('.tl-summary').textContent = `${video.length} cảnh · ${model.tracks.get('subtitle')?.length || 0} cụm phụ đề · ${missing} chờ nguồn · ${captionWarnings.size} mốc phụ đề cần xem`;
    const rulerStep = Math.max(5,Math.ceil(model.durationUs / 1000000 / 24 / 5)*5);
    for (let seconds = 0; seconds < model.durationUs / 1000000; seconds += rulerStep) {
      const mark = document.createElement('span'); mark.style.left = `${seconds * 100000000 / model.durationUs}%`; mark.textContent = formatTime(seconds * 1000000); get('.tl-ruler').append(mark);
    }
    const buttons = new Map();
    for (const kind of ['logo','subtitle','video','voice','music']) {
      const row = document.createElement('div'); row.className = `tl-row tl-row-${kind}`;
      const label = document.createElement('span'); label.className = 'tl-row-name';
      const glyph = document.createElement('span'); glyph.className = 'tl-track-glyph'; glyph.setAttribute('aria-hidden','true'); glyph.textContent = {logo:'◈',subtitle:'CC',video:'▰',voice:'≈',music:'♪'}[kind];
      label.append(glyph,document.createTextNode(names[kind])); row.append(label);
      const lane = document.createElement('div'); lane.className = 'tl-lane'; row.append(lane);
      const clips = model.tracks.get(kind) || [];
      if (!clips.length) { const empty = document.createElement('span'); empty.className = 'tl-off'; empty.textContent = 'Đang tắt'; lane.append(empty); }
      for (const [index, clip] of clips.entries()) {
        const chip = document.createElement('button'); chip.type = 'button'; chip.className = 'tl-chip';
        if (kind === 'subtitle') chip.dataset.captionId = clip.clip_id;
        if (kind === 'video') chip.dataset.videoId = clip.clip_id;
        const scene = model.scenes.get(clip.scene_id), missing = scene?.placeholder;
        chip.classList.toggle('is-missing', !!missing); chip.classList.toggle('needs-review', kind === 'video' && clip.review_state === 'needs_review');
        chip.style.left = `${clip.start_frame / model.manifest.duration_frames * 100}%`; chip.style.width = `${clip.frame_count / model.manifest.duration_frames * 100}%`;
        chip.textContent = kind === 'video' ? `${index+1}${missing ? ' · Chờ' : ' · Có hình'}` : kind === 'subtitle' ? clip.text : names[kind];
        const status = missing ? 'chờ nguồn' : kind === 'video' || captionWarnings.has(clip.clip_id) ? 'cần xem lại' : '';
        chip.classList.toggle('needs-review',captionWarnings.has(clip.clip_id) || (kind === 'video' && !missing));
        chip.setAttribute('aria-label', `${kind === 'video' ? 'Cảnh ' + (index+1) : names[kind]} ${formatTime(frameUs(clip.start_frame))}${status ? ', ' + status : ''}`);
        chip.title = `${chip.getAttribute('aria-label')}\n${kind === 'subtitle' ? clip.text : kind === 'video' ? model.cueText(clip) : ''}`;
        chip.addEventListener('click', event => { if (event.detail === 0 && !elements.range.disabled) { if (kind === 'subtitle' && actions.selectCaption) actions.selectCaption(clip.clip_id); else if (kind === 'video' && actions.selectVideo) actions.selectVideo(clip.clip_id); else actions.seek(model.preview.clips[clip.clip_id].start_us); } }); lane.append(chip); buttons.set(clip.clip_id, chip);
      }
      get('.tl-rows').append(row);
    }
    let lastScene = '';
    function update(us) {
      const frame = Math.min(model.manifest.duration_frames-1, Math.floor((us+1) * 30 / 1000000));
      elements.range.value = frame; elements.range.setAttribute('aria-valuetext', formatTime(us));
      elements.time.textContent = `${formatTime(us)} / ${formatTime(model.durationUs)}`;
      get('.tl-position-preview strong').textContent = `Tua tới ${formatTime(us)}`;
      get('.tl-playhead').style.left = `calc(5.5rem + (100% - 5.5rem) * ${Math.min(1, us/model.durationUs)})`;
      const clip = model.at('video', Math.min(us, frameUs(model.manifest.duration_frames)-1));
      const caption = model.at('subtitle', us);
      const captionText = item => model.captionText?.(item) ?? item.text;
      get('.tl-caption').textContent = caption ? captionText(caption) : '';
      for (const item of model.tracks.get('subtitle') || []) {
        const button = buttons.get(item.clip_id), value = captionText(item);
        if (button.textContent !== value) { button.textContent = value; button.title = `${button.getAttribute('aria-label')}\n${value}`; }
      }
      if (model.sceneKept) {
        for (const item of video) {
          const button = buttons.get(item.clip_id), kept = model.sceneKept(item);
          button.classList.toggle('is-kept',kept);
          if (!model.scenes.get(item.scene_id).placeholder) button.classList.toggle('needs-review',!kept);
        }
      }
      for (const [id, button] of buttons) button.classList.toggle('is-current', id === clip?.clip_id || id === caption?.clip_id);
      const activeScene = clip && model.scenes.get(clip.scene_id);
      if (activeScene) {
        const status = model.sceneKept?.(clip) ? 'Đã giữ cảnh' : activeScene.placeholder ? 'Chờ nguồn phù hợp' : !model.sceneKept ? 'Đã duyệt minh họa · Kiểm vị trí ghép' : activeScene.nearest ? 'Xem lại B-roll · Cảnh gần nhất' : 'Có quan sát · Cần xem lại';
        const label = get('.tl-scene-state');
        if (label.textContent !== status) label.textContent = status;
      }
      if (!clip || clip.scene_id === lastScene) return;
      const changed = !!lastScene;
      lastScene = clip.scene_id;
      const index = video.indexOf(clip), scene = model.scenes.get(clip.scene_id);
      get('.tl-detail h2').textContent = `Cảnh ${index+1} / ${video.length}`;
      get('.tl-voice-text').textContent = model.cueText(clip);
      get('.tl-reason').textContent = scene.placeholder ? 'Chưa có cảnh đủ bằng chứng. Giữ khung chờ, không tự lấy video khác.' : scene.rationale;
      get('.tl-source').textContent = scene.placeholder ? 'Chưa gán video thật.' : `Nguồn ${formatTime(clip.source_range.start_us)}–${formatTime(clip.source_range.end_us)} · Lời ${formatTime(model.preview.clips[clip.clip_id].start_us)}–${formatTime(model.preview.clips[clip.clip_id].end_us)}`;
      const evidence = get('.tl-evidence'); evidence.replaceChildren();
      for (const observation of clip.observations) { const item = document.createElement('li'); item.textContent = `${observation.observation_id} · lần ${observation.revision}`; evidence.append(item); }
      if (scene.evidence.length) { const item = document.createElement('li'); item.textContent = `Ảnh mẫu đã duyệt: ${scene.evidence.map(e => e.frame_index).join(', ')}`; evidence.append(item); }
      get('.tl-warning').textContent = scene.warnings.join(' ');
      const scroll = get('.tl-scroll'), button = buttons.get(clip.clip_id);
      detailAnimation?.cancel();
      if (changed && !motion.matches && detail.animate) detailAnimation = detail.animate([{opacity:.6,transform:'translateY(6px)'},{opacity:1,transform:'translateY(0)'}],{duration:180,easing:'cubic-bezier(.2,.7,.2,1)'});
      if (button && !scrubbing) {
        const left = button.getBoundingClientRect().left-scroll.getBoundingClientRect().left+scroll.scrollLeft;
        const labelWidth = get('.tl-row-name').getBoundingClientRect().width;
        if (left < scroll.scrollLeft+labelWidth+12 || left+button.offsetWidth > scroll.scrollLeft+scroll.clientWidth-16) scroll.scrollTo({left:Math.max(0,left-labelWidth-24),behavior:changed && !motion.matches ? 'smooth' : 'auto'});
      }
    }
    const pointer = window.SunnyTimelinePointer.bind({timeline:get('.tl-timeline'), scroll:get('.tl-scroll'), ruler:get('.tl-ruler'), range:elements.range, model, start:actions.scrubStart, move:actions.scrubMove, finish:actions.scrubEnd});
    return {...elements, update,
      showTool,
      captionEditing() { get('.tl-header h1').textContent = 'Xem & sửa bản nháp'; get('.tl-caption').hidden = true; get('.tl-scope').textContent = 'Sửa phụ đề · Lưu riêng trên trình duyệt PC này · Hiệu ứng và font chốt trong CapCut'; },
      sourcePicking(editing = false) { get('.tl-tool-tabs').hidden = false; const caption = tabs.find(tab => tab.dataset.tool === 'caption'); caption.hidden = !elements.captionHost.childElementCount; elements.captionHost.setAttribute('role','tabpanel'); elements.captionHost.setAttribute('aria-labelledby',`${toolId}-caption`); get('.tl-header h1').textContent = editing ? 'Xem & sửa bản nháp' : get('.tl-header h1').textContent; get('.tl-scope').textContent = editing ? 'Duyệt cảnh và lưu nháp trên PC này · Chưa ghi NAS' : 'Chọn video chờ AI · Sửa phụ đề · Nháp cục bộ'; showTool('video'); },
      scrubbing(active) { scrubbing = active; root.classList.toggle('is-scrubbing',active); },
      playback(playing,busy) { root.classList.toggle('is-playing',playing); root.classList.toggle('is-loading',busy); elements.canvas.setAttribute('aria-pressed',String(playing)); elements.canvas.setAttribute('aria-label',busy ? 'Hủy tải bản xem' : playing ? 'Tạm dừng bản nháp' : 'Phát bản nháp'); },
      destroy() { pointer.destroy(); toolEvents.abort(); for (const tab of tabs) tab.disabled = true; detailAnimation?.cancel(); motion.removeEventListener('change',stopMotion); },
      status(text, error = false) { elements.message.textContent = text; elements.message.classList.toggle('is-error',error); elements.message.classList.toggle('is-notice',error || text.startsWith('Đang tải')); root.setAttribute('aria-busy',text.startsWith('Đang tải') ? 'true' : 'false'); },
    };
  }
  window.SunnyTimelineView = Object.freeze({create});
})();
