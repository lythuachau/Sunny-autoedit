(() => {
  'use strict';
  function create(host, model, actions) {
    const api = window.SunnyTimelineCaptions, captions = model.tracks.get('subtitle') || [], drafts = new Map(), events = new AbortController();
    const id = `caption-${crypto.randomUUID()}`;
    host.hidden = false;
    host.innerHTML = `<section class="tl-caption-editor" aria-label="Chỉnh sửa phụ đề"><label for="${id}"><strong class="tl-caption-label">Phụ đề</strong><span class="tl-caption-time"></span></label><textarea id="${id}" rows="3" maxlength="1000" placeholder="Chọn một cụm phụ đề trên timeline" aria-describedby="${id}-note"></textarea><div class="tl-caption-actions"><button type="button" class="tl-caption-save">Lưu nháp</button><button type="button" class="tl-caption-cancel">Hủy</button><button type="button" class="tl-caption-reload" title="Nạp nháp đã lưu" aria-label="Nạp nháp đã lưu">↻</button><button type="button" class="tl-caption-export">Tải SRT</button></div><p id="${id}-note" class="tl-caption-note">${actions.open ? 'Lưu thành draft mới trên PC này' : 'Lưu riêng trong trình duyệt PC này'} · Giữ voice và thời gian</p><p class="tl-caption-status" role="status" aria-live="polite"></p></section>`;
    const get = selector => host.querySelector(selector), input = get('textarea'), status = get('.tl-caption-status');
    const save = get('.tl-caption-save'), cancel = get('.tl-caption-cancel'), reload = get('.tl-caption-reload'), download = get('.tl-caption-export');
    const listen = (node, event, fn) => node.addEventListener(event, fn, {signal:events.signal});
    let store, record, selected, pinned = false, busy = true, closed = false, disabled = false, latestUs = 0;
    const savedText = clip => record?.edits[clip.clip_id] ?? clip.text;
    const currentText = clip => drafts.get(clip.clip_id) ?? savedText(clip);
    function message(value, error = false) { if (status.textContent !== value) status.textContent = value; status.classList.toggle('is-error', error); }
    function controls() {
      input.readOnly = disabled || busy || !selected;
      save.disabled = disabled || busy || !store || !record || !selected || !drafts.has(selected.clip_id);
      cancel.disabled = disabled || busy || !selected || !drafts.has(selected.clip_id);
      reload.disabled = disabled || busy;
      download.disabled = disabled || busy || !record || drafts.size > 0;
      host.setAttribute('aria-busy', String(busy));
    }
    function show(clip) {
      if (selected?.clip_id === clip?.clip_id) return;
      selected = clip;
      input.value = clip ? currentText(clip) : '';
      get('.tl-caption-label').textContent = clip ? `Phụ đề ${captions.indexOf(clip) + 1} / ${captions.length}` : 'Phụ đề';
      const timing = clip && model.preview.clips[clip.clip_id];
      get('.tl-caption-time').textContent = timing ? `${SunnyTimelineModel.formatTime(timing.start_us)}–${SunnyTimelineModel.formatTime(timing.end_us)}` : '';
      if (!busy && record) message(drafts.size ? `${drafts.size} cụm chưa lưu` : 'Nháp riêng trên PC này · Chưa ghi NAS');
      controls();
    }
    async function load() {
      if (busy || closed || disabled) return;
      busy = true; controls(); message('Đang nạp nháp trên PC…');
      try {
        if (!store) store = await (actions.open ? actions.open(model) : api.open(model));
        const next = await store.load();
        if (closed || disabled) return;
        record = next;
        for (const [clipId, value] of drafts) if (value === (record.edits[clipId] ?? captions.find(clip => clip.clip_id === clipId).text)) drafts.delete(clipId);
        if (selected) input.value = currentText(selected);
        message(drafts.size ? 'Đã nạp nháp · Chữ đang nhập vẫn giữ, cần lưu lại' : 'Đã nạp nháp trên PC này · Chưa ghi NAS');
        actions.repaint();
      } catch (error) { if (!closed) message(error.message || 'Chưa nạp được nháp. Chữ đang nhập vẫn giữ.', true); }
      finally { busy = false; if (closed) store?.close(); else controls(); }
    }
    listen(input, 'focus', () => { pinned = true; actions.pause(); });
    listen(input, 'input', () => {
      if (!selected || disabled || busy) return;
      const value = input.value;
      if (value === savedText(selected)) drafts.delete(selected.clip_id); else drafts.set(selected.clip_id, value);
      try { api.text(value); if (!record) message('Chưa nạp được nơi lưu nháp. Bấm ↻ để thử lại; chữ đang nhập vẫn giữ.',true); else message(drafts.size ? `${drafts.size} cụm chưa lưu · ${[...value].length}/500 ký tự` : 'Không có thay đổi chưa lưu'); }
      catch (error) { message(error.message, true); }
      controls(); actions.repaint();
    });
    listen(cancel, 'click', () => {
      if (!selected || disabled || busy) return;
      drafts.delete(selected.clip_id); input.value = savedText(selected);
      message(drafts.size ? `${drafts.size} cụm chưa lưu` : 'Đã hủy phần đang sửa · Nháp đã lưu giữ nguyên');
      controls(); actions.repaint();
    });
    listen(save, 'click', async () => {
      if (!store || !record || !selected || disabled || busy) return;
      const clipId = selected.clip_id, value = input.value;
      busy = true; controls(); message('Đang lưu nháp trên PC…');
      try {
        const next = await store.save(record.revision, clipId, value);
        if (closed || disabled) return;
        record = next; drafts.delete(clipId);
        if (selected?.clip_id === clipId) input.value = savedText(selected);
        message(drafts.size ? `Đã lưu cụm phụ đề · Còn ${drafts.size} cụm chưa lưu` : 'Đã lưu nháp trên PC này · Chưa ghi NAS');
        actions.repaint();
      } catch (error) { if (!closed) message(error.message || 'Chưa lưu được nháp. Chữ đang nhập vẫn giữ.', true); }
      finally { busy = false; if (closed) store?.close(); else controls(); }
    });
    listen(reload, 'click', load);
    listen(download, 'click', () => {
      if (disabled || busy || !record || drafts.size) return;
      try {
        const blob = new Blob([api.srt(record)], {type:'application/x-subrip;charset=utf-8'}), url = URL.createObjectURL(blob);
        const link = document.createElement('a'); link.href = url; link.download = `sunny-${model.manifest.job_id.slice(0,8)}-phu-de.srt`; link.hidden = true; host.append(link); link.click(); link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 10000);
        message('Đã tạo SRT từ nháp đã lưu · Dùng tệp tải xuống trong CapCut');
      } catch { message('Chưa tạo được tệp SRT. Nháp đã lưu vẫn giữ nguyên.',true); }
    });
    listen(window, 'beforeunload', event => { if (drafts.size) { event.preventDefault(); event.returnValue = ''; } });
    busy = false; const ready = load();
    return Object.freeze({ready, text:currentText,
      update(us) { latestUs = us; if (!pinned) show(model.at('subtitle',us)); },
      select(clipId) { const clip = captions.find(item => item.clip_id === clipId); if (clip && !disabled) { pinned = true; show(clip); input.focus(); } },
      follow() { pinned = false; show(model.at('subtitle',latestUs)); },
      disable() { disabled = true; message('Bài hoặc quyền xem đã đổi. Tải lại trước khi sửa phụ đề.',true); controls(); },
      destroy() { closed = true; events.abort(); store?.close(); disabled = true; controls(); },
      get state() { return {selected_clip_id:selected?.clip_id ?? null, unsaved_count:drafts.size, revision:record?.revision ?? null, saved_count:Object.keys(record?.edits || {}).length, available:!!record, busy, disabled}; },
    });
  }
  window.SunnyTimelineCaptionEditor = Object.freeze({create});
})();
