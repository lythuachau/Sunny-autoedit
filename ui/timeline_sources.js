(() => {
  'use strict';
  const maximumBytes = 96 * 1024 * 1024;
  const hash = value => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value);
  const invalid = () => { throw new Error('Bộ nguồn mẫu chưa khớp bài đang xem. Giữ nguyên video gốc.'); };
  function library(data, model, baseUrl = location.href) {
    if (!data || data.schema !== 1 || data.kind !== 'nas_snapshot' || data.live !== false || data.baseline_manifest_fingerprint !== model.payload.manifest_fingerprint || !Array.isArray(data.items) || data.items.length > 12) invalid();
    const root = new URL('./media/',baseUrl).href, seen = new Set();
    return data.items.map(item => {
      const preview = item.preview, url = new URL(preview?.url || '',baseUrl);
      if (!hash(item.source_hash) || seen.has(item.source_hash) || typeof item.file_name !== 'string' || !item.file_name || item.file_name.length > 255 || /[\\/\u0000-\u001f]/.test(item.file_name) || !Number.isSafeInteger(item.duration_us) || item.duration_us < 1 || !hash(preview?.sha256) || !Number.isSafeInteger(preview.size_bytes) || preview.size_bytes < 1 || preview.size_bytes > maximumBytes || preview.representation !== 'preview_proxy' || url.protocol !== 'file:' || !root.startsWith('file:') || !url.href.startsWith(root) || !/^[A-Za-z0-9_.-]+$/.test(url.href.slice(root.length)) || url.search || url.hash || typeof item.identity_note !== 'string' || item.identity_note.length > 500) invalid();
      seen.add(item.source_hash);
      return {...structuredClone(item), preview:{...preview,url:url.href}};
    });
  }
  const aborted = () => new DOMException('Đã dừng đọc video.','AbortError');
  function read(file, signal) {
    return new Promise((resolve,reject) => {
      const reader = new FileReader(), stop = () => { reader.abort(); reject(aborted()); };
      const done = callback => { signal.removeEventListener('abort',stop); callback(); };
      reader.onload = () => done(() => resolve(reader.result));
      reader.onerror = () => done(() => reject(new Error('Chưa đọc được tệp. Giữ tệp gốc trên máy rồi chọn lại.')));
      reader.onabort = () => done(() => reject(aborted()));
      if (signal.aborted) { reject(aborted()); return; }
      signal.addEventListener('abort',stop,{once:true}); reader.readAsArrayBuffer(file);
    });
  }
  function probe(url, signal) {
    return new Promise((resolve,reject) => {
      const video = document.createElement('video'); video.preload = 'metadata'; video.muted = true;
      const finish = (error,result) => { signal.removeEventListener('abort',stop); video.onloadedmetadata = video.onerror = null; video.removeAttribute('src'); video.load(); error ? reject(error) : resolve(result); };
      const stop = () => finish(aborted());
      video.onloadedmetadata = () => {
        if (!Number.isFinite(video.duration) || video.duration <= 0 || video.duration > 86400 || !video.videoWidth || !video.videoHeight) { finish(new Error('Video chưa có thời lượng hoặc khung hình hợp lệ.')); return; }
        finish(null,{duration_us:Math.round(video.duration * 1000000),width:video.videoWidth,height:video.videoHeight});
      };
      video.onerror = () => finish(new Error('Trình duyệt chưa xem được định dạng video này. Thử bản MP4 H.264.'));
      if (signal.aborted) { finish(aborted()); return; }
      signal.addEventListener('abort',stop,{once:true}); video.src = url;
    });
  }
  async function inspect(file, signal) {
    if (!(file instanceof File) || !/\.(mp4|mov|m4v|webm|mkv|avi)$/i.test(file.name) || file.size < 1 || file.size > maximumBytes) throw new Error('Chọn một video MP4/MOV/WEBM, tối đa 96 MB trong bản thử.');
    const controller = new AbortController(), stop = () => controller.abort();
    if (signal?.aborted) throw aborted();
    signal?.addEventListener('abort',stop,{once:true});
    let url, timedOut = false;
    const timer = setTimeout(() => { timedOut = true; controller.abort(); },20000);
    try {
      const bytes = await read(file,controller.signal), digest = await crypto.subtle.digest('SHA-256',bytes);
      if (controller.signal.aborted) throw aborted();
      url = URL.createObjectURL(file); const metadata = await probe(url,controller.signal);
      if (controller.signal.aborted) throw aborted();
      return {source_hash:[...new Uint8Array(digest)].map(value => value.toString(16).padStart(2,'0')).join(''),file_name:file.name,size_bytes:file.size,...metadata,preview:{url,representation:'selected_local_file'},file};
    } catch (error) { if (url) URL.revokeObjectURL(url); if (timedOut) throw new Error('Đọc video quá lâu. Giữ nguyên lựa chọn cũ và thử tệp trên ổ cục bộ.'); throw error; }
    finally { clearTimeout(timer); signal?.removeEventListener('abort',stop); }
  }
  window.SunnyTimelineSources = Object.freeze({library,inspect,maximumBytes});
})();
