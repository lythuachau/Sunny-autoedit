(() => {
  'use strict';
  class MediaCache {
    constructor({fetcher = (...args) => window.fetch(...args), limit = 128 * 1024 ** 2, perFile = 96 * 1024 ** 2, timeout = 45000} = {}) {
      this.fetcher = fetcher; this.limit = limit; this.perFile = perFile; this.timeout = timeout;
      this.entries = new Map(); this.pending = new Map(); this.bytes = 0; this.reserved = 0; this.closed = false;
    }
    async source(item, digest, signal) {
      if (this.closed || signal?.aborted) throw new DOMException('Cancelled','AbortError');
      if (item.fixture || item.size_bytes > this.perFile || !globalThis.crypto?.subtle) return item.url;
      const key = item.media_id + ':' + digest;
      if (this.entries.has(key)) return this.entries.get(key).url;
      if (this.pending.has(key)) return item.url;
      if (this.bytes + this.reserved + item.size_bytes > this.limit) return item.url;
      const controller = new AbortController();
      let timedOut = false;
      const timer = setTimeout(() => { timedOut = true; controller.abort(); },this.timeout);
      const abort = () => controller.abort();
      signal?.addEventListener('abort', abort, {once:true});
      this.pending.set(key, controller); this.reserved += item.size_bytes;
      try { return await this.download(item, digest, key, controller.signal); }
      catch (error) { if (timedOut) throw new Error('Tải media quá lâu. Giữ bản dựng và thử lại.'); throw error; }
      finally {
        clearTimeout(timer);
        signal?.removeEventListener('abort', abort);
        this.pending.delete(key); this.reserved -= item.size_bytes;
      }
    }
    async download(item, digest, key, signal) {
      const response = await this.fetcher(item.url, {method:'GET', credentials:'same-origin', cache:'no-store', redirect:'error', signal});
      if (!response.ok) {
        await response.body?.cancel();
        const error = new Error([403,409,410].includes(response.status) ? 'Bài hoặc quyền xem đã đổi. Tải lại bản xem.' : 'Chưa tải được media. Giữ bản dựng và thử lại.');
        error.stale = [403,409,410].includes(response.status); throw error;
      }
      if (Number(response.headers.get('content-length')) !== item.size_bytes || !response.body) {
        await response.body?.cancel();
        throw new Error('Kích thước media đã đổi. Tải lại bản xem.');
      }
      const reader = response.body.getReader(), chunks = [];
      let count = 0;
      try {
        for (;;) {
          const {done, value} = await reader.read();
          if (done) break;
          count += value.byteLength;
          if (count > item.size_bytes || signal?.aborted || this.closed) throw new Error('Media tải dở hoặc vượt giới hạn.');
          chunks.push(value);
        }
      } catch (error) { await reader.cancel(); throw error; }
      if (count !== item.size_bytes) throw new Error('Media chưa tải đủ. Thử lại bản xem.');
      const blob = new Blob(chunks, {type:item.content_type});
      const actual = [...new Uint8Array(await globalThis.crypto.subtle.digest('SHA-256', await blob.arrayBuffer()))].map(n=>n.toString(16).padStart(2,'0')).join('');
      if (actual !== digest || signal?.aborted || this.closed) throw new Error('Nội dung media đã đổi. Tải lại bản xem.');
      const url = URL.createObjectURL(blob);
      this.entries.set(key, {url, size:count}); this.bytes += count;
      return url;
    }
    destroy() {
      this.closed = true;
      for (const controller of this.pending.values()) controller.abort();
      for (const entry of this.entries.values()) URL.revokeObjectURL(entry.url);
      this.entries.clear(); this.bytes = 0;
    }
  }
  function waitMedia(element, target, signal, timeout = 12000) {
    return new Promise((resolve, reject) => {
      let timer;
      const clean = () => { clearTimeout(timer); for (const event of ['loadedmetadata','loadeddata','canplay','seeked','error']) element.removeEventListener(event, update); signal?.removeEventListener('abort', cancel); };
      const done = error => { clean(); error ? reject(error) : resolve(element); };
      const cancel = () => done(new DOMException('Cancelled','AbortError'));
      function update() {
        if (element.error) { done(new Error('Media chưa phát được trong trình duyệt này. Bản CapCut được giữ nguyên.')); return; }
        if (element.readyState < 1) return;
        if (Math.abs(element.currentTime - target) > .025 && !element.seeking) { element.currentTime = target; return; }
        if (element.readyState >= 2 && !element.seeking && Math.abs(element.currentTime-target) <= .04) done();
      }
      if (signal?.aborted) { cancel(); return; }
      for (const event of ['loadedmetadata','loadeddata','canplay','seeked','error']) element.addEventListener(event, update);
      signal?.addEventListener('abort', cancel, {once:true});
      timer = setTimeout(()=>done(new Error('Media đang tải quá lâu. Thử lại bản xem.')), timeout);
      update();
    });
  }
  window.SunnyTimelineMedia = Object.freeze({MediaCache, waitMedia});
})();
