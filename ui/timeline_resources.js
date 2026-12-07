(() => {
  'use strict';
  class Resources {
    constructor(model, bin) { this.model = model; this.bin = bin; this.cache = new window.SunnyTimelineMedia.MediaCache(); this.slots = new Map(); this.closed = false; }
    async prepare(kind, clip, us, signal) {
      if (!clip) { this.release(kind); return null; }
      const key = clip.media.media_id, item = this.model.media.get(key);
      let slot = this.slots.get(kind);
      if (!slot || slot.key !== key) {
        this.release(kind);
        const source = await this.cache.source(item, clip.media.sha256, signal);
        if (signal.aborted || this.closed) throw new DOMException('Cancelled','AbortError');
        const element = document.createElement(kind === 'video' ? 'video' : kind === 'logo' ? 'img' : 'audio');
        slot = {key, element}; this.slots.set(kind, slot); this.bin.append(element);
        if (kind !== 'logo') { element.preload = 'auto'; element.playsInline = true; element.muted = kind === 'video'; }
        element.src = source;
      }
      const element = slot.element;
      if (kind === 'logo') {
        if (!element.complete || !element.naturalWidth) await new Promise((resolve,reject) => {
          const finish = error => { clearTimeout(timer); element.removeEventListener('load',loaded); element.removeEventListener('error',failed); signal.removeEventListener('abort',cancel); error ? reject(error) : resolve(); };
          const loaded = () => finish(); const failed = () => finish(new Error('Chưa tải được ảnh logo.')); const cancel = () => finish(new DOMException('Cancelled','AbortError'));
          const timer = setTimeout(failed,12000); element.addEventListener('load',loaded,{once:true}); element.addEventListener('error',failed,{once:true}); signal.addEventListener('abort',cancel,{once:true});
          if (signal.aborted) cancel();
        });
      } else await window.SunnyTimelineMedia.waitMedia(element, this.model.sourceUs(clip,us)/1000000, signal);
      return element;
    }
    pause() { for (const {element} of this.slots.values()) if (element.pause) element.pause(); }
    release(kind) {
      const slot = this.slots.get(kind); if (!slot) return;
      slot.element.onended = slot.element.onerror = null;
      if (slot.element.pause) slot.element.pause();
      slot.element.removeAttribute('src'); if (slot.element.load) slot.element.load(); slot.element.remove(); this.slots.delete(kind);
    }
    destroy() { this.closed = true; this.pause(); for (const kind of [...this.slots.keys()]) this.release(kind); this.cache.destroy(); }
  }
  window.SunnyTimelineResources = Object.freeze({Resources});
})();
