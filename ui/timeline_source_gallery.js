(() => {
  'use strict';
  const time = seconds => { const ticks = Math.floor(Math.max(0,seconds) * 10); return `${String(Math.floor(ticks / 600)).padStart(2,'0')}:${((ticks % 600) / 10).toFixed(1).padStart(4,'0')}`; };
  function create(host,sources,{currentHash,selectedHash,onChoose}) {
    const events = new AbortController(), cleanups = [], loaders = new Map();
    const listen = (node,event,handler) => node.addEventListener(event,handler,{signal:events.signal});
    let closed = false;
    host.replaceChildren(); host.setAttribute('role','list'); host.setAttribute('aria-label','Video trong thư viện NAS');
    const observer = typeof IntersectionObserver === 'function' ? new IntersectionObserver(entries => {
      for (const entry of entries) if (entry.isIntersecting) { loaders.get(entry.target)?.(); observer.unobserve(entry.target); }
    },{rootMargin:'80px'}) : null;
    for (const item of sources) {
      const current = item.source_hash === currentHash, selected = item.source_hash === selectedHash;
      const card = document.createElement('article'); card.className = 'tl-library-card'; card.setAttribute('role','listitem'); card.dataset.sourceHash = item.source_hash;
      card.classList.toggle('is-current',current); card.classList.toggle('is-selected',selected);
      card.innerHTML = `<div class="tl-library-visual"><video muted playsinline preload="metadata" tabindex="-1" aria-hidden="true"></video><span class="tl-library-placeholder">Đang tải ảnh…</span><span class="tl-library-duration"></span><span class="tl-library-position" aria-hidden="true"></span><span class="tl-library-scanline" aria-hidden="true"></span><button type="button" class="tl-library-item"></button></div><input class="tl-library-scrub" type="range" min="0" max="1000" step="1" value="100" disabled><div class="tl-library-meta"><strong class="tl-library-name"></strong><span class="tl-library-state"></span><p class="tl-library-note"></p></div>`;
      const get = selector => card.querySelector(selector), video = get('video'), visual = get('.tl-library-visual'), range = get('input'), pick = get('button');
      const position = get('.tl-library-position'), placeholder = get('.tl-library-placeholder');
      get('.tl-library-name').textContent = item.file_name;
      get('.tl-library-name').title = item.file_name;
      get('.tl-library-duration').textContent = time(item.duration_us / 1000000);
      get('.tl-library-state').textContent = current ? 'Đang dùng' : selected ? 'Đã chọn tạm' : 'Chọn video';
      get('.tl-library-note').textContent = item.identity_note;
      pick.setAttribute('aria-label',`${current ? 'Đang dùng' : 'Chọn video'} ${item.file_name}`); pick.disabled = current;
      range.setAttribute('aria-label',`Tua nhanh ${item.file_name}`);
      let loaded = false, ready = false, frame = 0, wanted = null;
      function load() { if (!loaded && !closed) { loaded = true; video.src = item.preview.url; } }
      function unavailable() { if (!closed) { ready = false; range.disabled = true; visual.classList.add('is-error'); placeholder.hidden = false; placeholder.textContent = 'Chưa tải được hình'; } }
      function flush() {
        frame = 0;
        if (closed || !ready || video.seeking || wanted === null) return;
        const target = wanted; wanted = null;
        if (Math.abs(video.currentTime - target) > .04) video.currentTime = target;
      }
      function seek(fraction) {
        if (closed) return;
        load(); range.value = String(Math.round(Math.max(0,Math.min(1,fraction)) * 1000));
        visual.style.setProperty('--scan',`${Number(range.value) / 10}%`);
        if (!ready) return;
        wanted = Math.max(0,Math.min(video.duration - .05,video.duration * Number(range.value) / 1000));
        position.textContent = time(wanted); range.setAttribute('aria-valuetext',`${time(wanted)} / ${time(video.duration)}`);
        if (!frame) frame = requestAnimationFrame(flush);
      }
      listen(video,'loadedmetadata',() => {
        if (closed) return;
        if (!Number.isFinite(video.duration) || video.duration <= 0 || !video.videoWidth || !video.videoHeight) { unavailable(); return; }
        ready = true; range.disabled = false; seek(Number(range.value) / 1000);
      });
      const showFrame = () => { if (!closed && ready && video.readyState >= 2) { visual.classList.add('is-ready'); placeholder.hidden = true; } };
      listen(video,'loadeddata',showFrame); listen(video,'seeked',() => { showFrame(); flush(); });
      listen(video,'error',unavailable);
      listen(visual,'pointermove',event => {
        if (closed || event.pointerType === 'touch' || event.buttons) return;
        const rect = visual.getBoundingClientRect(); visual.classList.add('is-scrubbing'); seek((event.clientX - rect.left) / rect.width);
      });
      listen(visual,'pointerleave',() => visual.classList.remove('is-scrubbing'));
      listen(range,'focus',load); listen(range,'input',() => seek(Number(range.value) / 1000));
      listen(pick,'click',() => { if (!closed && !current) onChoose(item); });
      host.append(card); loaders.set(card,load); observer ? observer.observe(card) : load();
      cleanups.push(() => { cancelAnimationFrame(frame); video.pause(); video.removeAttribute('src'); video.load(); range.disabled = true; pick.disabled = true; });
    }
    if (!sources.length) { const empty = document.createElement('p'); empty.className = 'tl-library-empty'; empty.textContent = 'Chưa có video khớp tên trong bộ nguồn mẫu.'; host.append(empty); }
    return Object.freeze({destroy() { if (closed) return; closed = true; events.abort(); observer?.disconnect(); for (const cleanup of cleanups) cleanup(); loaders.clear(); host.replaceChildren(); }});
  }
  window.SunnyTimelineSourceGallery = Object.freeze({create});
})();
