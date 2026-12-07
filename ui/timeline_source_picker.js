(() => {
  'use strict';
  function create(host,model,sources,actions) {
    const pending = new Map(), events = new AbortController(), token = crypto.randomUUID();
    host.hidden = false;
    host.innerHTML = `<section class="tl-source-picker" aria-label="Thêm/Thay B-roll"><header><strong>Thêm/Thay B-roll</strong><span class="tl-video-action-label"></span></header><p class="tl-video-current"></p><div class="tl-video-actions"><button type="button" class="tl-video-file">Thêm video từ máy</button><button type="button" class="tl-video-library">Thư viện NAS</button><input type="file" accept="video/*,.mov,.m4v,.mkv,.avi" hidden></div><div class="tl-video-choice" hidden><strong class="tl-video-name"></strong><video controls playsinline muted preload="metadata" aria-label="Xem trước video đang chọn, chưa gắn vào cảnh"></video><div class="tl-video-choice-actions"><button type="button" class="tl-video-remove">Bỏ chọn</button><button type="button" class="tl-video-apply" disabled aria-describedby="video-status-${token}">Gắn vào cảnh</button></div></div><p class="tl-video-voice"></p><p id="video-status-${token}" class="tl-video-status" role="status" aria-live="polite"></p><p class="tl-video-note">Bản thử: chọn &amp; xem trước · Chưa gọi AI, gửi NAS hoặc gắn cảnh</p></section><dialog class="tl-library-dialog" aria-labelledby="library-title-${token}"><header><h2 id="library-title-${token}">Thư viện NAS</h2><button type="button" class="tl-library-close" aria-label="Đóng thư viện NAS">✕</button></header><p>Bộ nguồn mẫu T01 · Không phải thư viện NAS trực tiếp</p><input type="search" class="tl-library-search" aria-label="Tìm video trong bộ nguồn mẫu NAS" placeholder="Tìm theo tên video…"><p class="tl-library-hint">Rê hình để tua · Bấm để chọn</p><div class="tl-library-list"></div></dialog>`;
    const get = selector => host.querySelector(selector), input = get('input[type=file]'), preview = get('video'), dialog = get('dialog');
    const fileButton = get('.tl-video-file'), libraryButton = get('.tl-video-library'), status = get('.tl-video-status'), remove = get('.tl-video-remove');
    const listen = (node,event,fn) => node.addEventListener(event,fn,{signal:events.signal});
    let clip, chooserScene, controller, gallery, busy = false, closed = false, disabled = false, generation = 0;
    const dispose = item => { if (item?.origin === 'pc_file') URL.revokeObjectURL(item.preview.url); };
    const fresh = id => !closed && !disabled && clip?.scene_id === id;
    function message(value,error = false) { if (status.textContent !== value) status.textContent = value; status.classList.toggle('is-error',error); }
    function controls() { fileButton.disabled = libraryButton.disabled = input.disabled = disabled || busy || !clip; remove.disabled = disabled || busy; host.setAttribute('aria-busy',String(busy)); }
    function stopPreview() { preview.pause(); }
    function clearGallery() { gallery?.destroy(); gallery = null; }
    function closeLibrary() { clearGallery(); if (dialog.open) dialog.close(); }
    function render() {
      if (!clip) return;
      const scene = model.scenes.get(clip.scene_id), candidate = pending.get(clip.scene_id), current = sources.find(item => item.source_hash === clip.media.sha256);
      get('.tl-video-action-label').textContent = scene.placeholder ? 'Bổ sung' : 'Thay thế';
      get('.tl-video-current').textContent = scene.placeholder ? 'Cảnh này chưa có video phù hợp.' : `Đang dùng: ${current?.file_name || 'Video đã đăng ký'}`;
      fileButton.textContent = scene.placeholder ? 'Thêm video từ máy' : 'Thay video từ máy';
      get('.tl-video-choice').hidden = !candidate;
      if (candidate) {
        get('.tl-video-name').textContent = candidate.file_name;
        if (preview.getAttribute('src') !== candidate.preview.url) { stopPreview(); preview.src = candidate.preview.url; }
      } else { stopPreview(); preview.removeAttribute('src'); preview.load(); }
      get('.tl-video-voice').textContent = `Lời cần khớp: ${model.cueText(clip)}`;
      get('.tl-video-voice').title = model.cueText(clip);
      if (!busy && !disabled) message(candidate ? 'Đã chọn tạm · Chờ AI kiểm tra hình và độ khớp lời' : 'Chọn video cho cảnh này; giỏ nguồn tự động của bài không đổi.');
      controls();
    }
    function stage(item,origin,sceneId) {
      if (!fresh(sceneId)) { dispose({...item,origin}); return; }
      if (!model.scenes.get(clip.scene_id).placeholder && item.source_hash === clip.media.sha256) { dispose({...item,origin}); throw new Error('Đây là video hiện tại của cảnh. Chọn video khác để thay thế.'); }
      if (!pending.has(sceneId) && pending.size >= 8) { dispose({...item,origin}); throw new Error('Bản thử giữ tối đa 8 lựa chọn tạm. Bỏ bớt video đã chọn trước.'); }
      const bytes = [...pending].filter(([id]) => id !== sceneId).reduce((total,[,part]) => total + (part.origin === 'pc_file' ? part.size_bytes : 0),0);
      if (origin === 'pc_file' && bytes + item.size_bytes > 192 * 1024 * 1024) { dispose({...item,origin}); throw new Error('Các tệp tạm đã đạt 192 MB. Bỏ bớt lựa chọn trước khi thêm.'); }
      const timing = model.preview.clips[clip.clip_id];
      const candidate = {...item,origin,ai_state:'not_requested',can_apply:false,context:{job_id:model.manifest.job_id,manifest_fingerprint:model.payload.manifest_fingerprint,scene_id:sceneId,clip_id:clip.clip_id,voice_hash:model.manifest.voice_hash,voice_text:model.cueText(clip),target_start_us:timing.start_us,target_end_us:timing.end_us}};
      stopPreview(); dispose(pending.get(sceneId)); pending.set(sceneId,candidate); render();
    }
    function drawLibrary() {
      clearGallery();
      const query = get('.tl-library-search').value.trim().toLocaleLowerCase();
      gallery = SunnyTimelineSourceGallery.create(get('.tl-library-list'),sources.filter(item => item.file_name.toLocaleLowerCase().includes(query)),{
        currentHash:model.scenes.get(clip.scene_id).placeholder ? null : clip.media.sha256,
        selectedHash:pending.get(clip.scene_id)?.source_hash,
        onChoose:item => { closeLibrary(); try { stage(item,'nas_snapshot',chooserScene); } catch (error) { message(error.message,true); } },
      });
    }
    listen(fileButton,'click',() => { if (!clip || busy || disabled) return; actions.pause(); chooserScene = clip.scene_id; input.value = ''; input.click(); });
    listen(libraryButton,'click',() => { if (!clip || busy || disabled) return; actions.pause(); chooserScene = clip.scene_id; get('.tl-library-search').value = ''; drawLibrary(); dialog.showModal(); });
    listen(get('.tl-library-close'),'click',closeLibrary); listen(dialog,'close',() => { if (!dialog.open) clearGallery(); }); listen(get('.tl-library-search'),'input',drawLibrary);
    listen(input,'change',async () => {
      const file = input.files?.[0], sceneId = chooserScene;
      if (!file || !fresh(sceneId) || busy) return;
      const mine = ++generation; let staged = false; controller = new AbortController(); busy = true; controls(); stopPreview(); message('Đang đọc video trên máy, chưa gửi NAS…');
      try {
        const item = await SunnyTimelineSources.inspect(file,controller.signal);
        if (mine !== generation || !fresh(sceneId)) { dispose({...item,origin:'pc_file'}); return; }
        stage(item,'pc_file',sceneId); staged = true;
      } catch (error) { if (mine === generation && !closed && !disabled && error.name !== 'AbortError') message(error.message || 'Chưa đọc được video. Giữ nguyên lựa chọn cũ.',true); }
      finally { if (mine === generation) { busy = false; if (staged) render(); else controls(); } }
    });
    listen(remove,'click',() => { if (!clip || busy || disabled) return; stopPreview(); dispose(pending.get(clip.scene_id)); pending.delete(clip.scene_id); render(); });
    listen(preview,'play',() => { if (closed || disabled) stopPreview(); else actions.pause(); });
    listen(preview,'error',() => { if (preview.getAttribute('src') && !closed) message('Chưa phát được bản xem trước. Chưa gắn video vào cảnh.',true); });
    listen(window,'beforeunload',event => { if (pending.size) { event.preventDefault(); event.returnValue = ''; } });
    controls();
    return Object.freeze({
      update(us) {
        const next = model.at('video',Math.min(us,model.manifest.duration_frames*1000000/30-1));
        if (!next || next.clip_id === clip?.clip_id) return;
        generation++; controller?.abort(); busy = false; closeLibrary(); stopPreview(); clip = next; render();
      },
      pausePreview:stopPreview,
      disable() { disabled = true; generation++; controller?.abort(); busy = false; stopPreview(); preview.removeAttribute('src'); preview.load(); preview.controls = false; closeLibrary(); controls(); message('Bài hoặc quyền xem đã đổi. Tải lại trước khi chọn video.',true); },
      destroy() { closed = true; disabled = true; generation++; controller?.abort(); events.abort(); stopPreview(); preview.removeAttribute('src'); preview.load(); closeLibrary(); for (const item of pending.values()) dispose(item); pending.clear(); controls(); },
      get state() { const candidate = clip && pending.get(clip.scene_id); return {scene_id:clip?.scene_id ?? null,pending_count:pending.size,source_hash:candidate?.source_hash ?? null,file_name:candidate?.file_name ?? null,origin:candidate?.origin ?? null,ai_state:candidate?.ai_state ?? 'not_requested',can_apply:false,busy,disabled,library_kind:'nas_snapshot',library_live:false}; },
    });
  }
  window.SunnyTimelineSourcePicker = Object.freeze({create});
})();
