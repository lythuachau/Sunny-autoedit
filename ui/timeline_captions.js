(() => {
  'use strict';
  const copy = value => structuredClone(value);
  const fault = (message, code = 'CAPTION_DRAFT_INVALID') => Object.assign(new Error(message), {code});
  function text(value) {
    if (typeof value !== 'string') throw fault('Phụ đề cần là nội dung chữ.');
    const result = value.replace(/\r\n?/g, '\n');
    if (!result.trim() || [...result].length > 500 || /[\u0000-\u0008\u000b-\u001f\u007f]/.test(result) || result.isWellFormed?.() === false) throw fault('Nhập phụ đề từ 1 đến 500 ký tự, không có ký tự điều khiển.');
    return result;
  }
  function baseFor(model) {
    return {job_id:model.manifest.job_id, job_revision:model.manifest.job_revision,
      manifest_fingerprint:model.payload.manifest_fingerprint, draft_fingerprint:model.manifest.draft_fingerprint,
      voice_hash:model.manifest.voice_hash, voice_duration_us:model.manifest.voice_duration_us,
      captions:(model.tracks.get('subtitle') || []).map(clip => ({clip_id:clip.clip_id, text:clip.text,
        start_us:model.preview.clips[clip.clip_id].start_us, end_us:model.preview.clips[clip.clip_id].end_us}))};
  }
  function empty(base) {
    return {schema:1, namespace:'sunny_caption_draft', key:`${base.job_id}:${base.manifest_fingerprint}`, base:copy(base), revision:0, edits:{}, history:[]};
  }
  function validate(record, base) {
    const expected = empty(base);
    if (!record || record.schema !== 1 || record.namespace !== expected.namespace || record.key !== expected.key || JSON.stringify(record.base) !== JSON.stringify(base) || !Number.isSafeInteger(record.revision) || record.revision < 0 || !Array.isArray(record.history) || record.history.length !== record.revision || record.history.length > 5000 || !record.edits || typeof record.edits !== 'object' || Array.isArray(record.edits)) throw fault('Nháp đã lưu không khớp bài này. Giữ nguyên bản dựng gốc.');
    const originals = new Map(base.captions.map(caption => [caption.clip_id, caption.text])), edits = {};
    for (const [index, change] of record.history.entries()) {
      if (!change || change.revision !== index + 1 || !originals.has(change.clip_id) || change.previous !== (edits[change.clip_id] ?? originals.get(change.clip_id)) || text(change.text) !== change.text || change.text === change.previous || typeof change.saved_at !== 'string' || !Number.isFinite(Date.parse(change.saved_at))) throw fault('Lịch sử phụ đề chưa hợp lệ. Giữ nguyên bản dựng gốc.');
      if (change.text === originals.get(change.clip_id)) delete edits[change.clip_id]; else edits[change.clip_id] = change.text;
    }
    const keys = Object.keys(record.edits);
    if (keys.length !== Object.keys(edits).length || keys.some(key => !originals.has(key) || record.edits[key] !== edits[key])) throw fault('Nội dung nháp không khớp lịch sử đã lưu.');
    return copy(record);
  }
  const timestamp = us => {
    const ms = Math.round(us / 1000), hours = Math.floor(ms / 3600000), minutes = Math.floor(ms / 60000) % 60, seconds = Math.floor(ms / 1000) % 60;
    return `${String(hours).padStart(2,'0')}:${String(minutes).padStart(2,'0')}:${String(seconds).padStart(2,'0')},${String(ms % 1000).padStart(3,'0')}`;
  };
  function srt(record) {
    validate(record, record.base);
    const escape = value => value.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/\n[\t ]*\n+/g,'\n');
    return '\uFEFF' + record.base.captions.map((caption, index) => `${index + 1}\n${timestamp(caption.start_us)} --> ${timestamp(caption.end_us)}\n${escape(record.edits[caption.clip_id] ?? caption.text)}\n`).join('\n');
  }
  async function open(model, database = window.indexedDB) {
    const base = baseFor(model), initial = empty(base);
    if (!base.captions.length || !database) throw fault('Trình duyệt chưa cho phép lưu nháp trên PC này.');
    const db = await new Promise((resolve, reject) => {
      let abandoned = false;
      const request = database.open('sunny-timeline-captions', 1);
      request.onupgradeneeded = () => request.result.createObjectStore('drafts', {keyPath:'key'});
      request.onsuccess = () => { if (abandoned) request.result.close(); else resolve(request.result); };
      request.onerror = () => reject(fault('Chưa mở được nơi lưu nháp trên PC này.'));
      request.onblocked = () => { abandoned = true; reject(fault('Đóng bản thử cũ rồi tải lại để mở nơi lưu nháp.')); };
    });
    db.onversionchange = () => db.close();
    function transaction(mode, update) {
      return new Promise((resolve, reject) => {
        let result, failure;
        const tx = db.transaction('drafts', mode), store = tx.objectStore('drafts'), request = store.get(initial.key);
        request.onsuccess = () => {
          try {
            const current = validate(request.result || initial, base);
            result = update ? update(current) : current;
            if (update && result.revision !== current.revision) store.put(result);
          } catch (error) { failure = error; tx.abort(); }
        };
        tx.oncomplete = () => resolve(copy(result));
        tx.onabort = () => reject(failure || fault('Chưa lưu được nháp trên PC. Nội dung đang nhập vẫn được giữ.'));
        tx.onerror = () => {};
      });
    }
    return Object.freeze({base:copy(base), load:() => transaction('readonly'),
      save(expectedRevision, clipId, value) {
        const nextText = text(value), original = base.captions.find(caption => caption.clip_id === clipId);
        if (!original || !Number.isSafeInteger(expectedRevision) || expectedRevision < 0) return Promise.reject(fault('Cụm phụ đề hoặc phiên bản nháp đã đổi.'));
        return transaction('readwrite', current => {
          if (current.revision !== expectedRevision) throw fault('Một tab khác đã lưu nháp mới. Bấm “Nạp nháp” rồi lưu lại; chữ đang nhập vẫn được giữ.', 'CAPTION_DRAFT_CONFLICT');
          const previous = current.edits[clipId] ?? original.text;
          if (previous === nextText) return current;
          if (current.history.length >= 5000) throw fault('Nháp đã đạt giới hạn lịch sử. Tải SRT để giữ các chỉnh sửa.');
          const next = copy(current); next.revision++;
          if (nextText === original.text) delete next.edits[clipId]; else next.edits[clipId] = nextText;
          next.history.push({revision:next.revision, clip_id:clipId, previous, text:nextText, saved_at:new Date().toISOString()});
          return validate(next, base);
        });
      }, close:() => db.close()});
  }
  window.SunnyTimelineCaptions = Object.freeze({open, text, baseFor, validate, srt});
})();
