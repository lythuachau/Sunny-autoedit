(() => {
  const theme = document.body.dataset.studioCursor;
  if (!['content', 'editor'].includes(theme)) return;

  const root = document.documentElement;
  const capable = matchMedia('(hover: hover) and (pointer: fine) and (forced-colors: none)');
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
  let pack = null;
  let frame = 0;
  let timer = 0;
  let inside = false;
  let target = null;
  let suspended = false;

  function stop() {
    clearTimeout(timer);
    timer = 0;
  }

  function cursorValue(asset, index, fallback) {
    return `url("${asset.frames[index]}") ${asset.hotspot.join(' ')}, ${fallback}`;
  }

  function canAnimate() {
    if (!pack || !capable.matches || reducedMotion.matches || suspended || document.hidden || !inside || document.body.dataset.uiMotion === 'still') return false;
    if (!target?.isConnected) return false;
    const cursor = getComputedStyle(target).cursor;
    return cursor === 'auto' || cursor === 'default' || cursor.endsWith(', auto');
  }

  function tick() {
    timer = 0;
    if (!canAnimate()) return;
    frame = (frame + 1) % pack.cursor.frames.length;
    root.style.setProperty('--studio-cursor', cursorValue(pack.cursor, frame, 'auto'));
    wake();
  }

  function wake() {
    if (!canAnimate()) { stop(); return; }
    if (!timer) timer = setTimeout(tick, pack.durationMs / pack.cursor.frames.length);
  }

  function configure() {
    stop();
    if (!pack || !capable.matches || suspended) {
      delete root.dataset.studioCursorReady;
      root.style.removeProperty('--studio-cursor');
      root.style.removeProperty('--studio-pointer');
      return;
    }
    if (reducedMotion.matches || document.body.dataset.uiMotion === 'still') frame = 0;
    root.style.setProperty('--studio-cursor', cursorValue(pack.cursor, frame, 'auto'));
    root.style.setProperty('--studio-pointer', cursorValue(pack.pointer, 0, 'pointer'));
    root.dataset.studioCursorReady = theme;
    wake();
  }

  function track(event) {
    if (event.pointerType !== 'mouse') { inside = false; stop(); return; }
    inside = true;
    target = event.target.closest ? event.target : document.body;
    wake();
  }

  function leave() {
    inside = false;
    stop();
  }

  function preload(url) {
    return new Promise((resolve, reject) => {
      const image = new Image();
      image.onload = resolve;
      image.onerror = reject;
      image.src = url;
    });
  }

  document.addEventListener('pointerover', track, {passive: true});
  document.addEventListener('pointermove', track, {passive: true});
  document.addEventListener('pointerout', event => { if (!event.relatedTarget) leave(); }, {passive: true});
  document.addEventListener('pointerleave', leave, {passive: true});
  document.addEventListener('visibilitychange', () => { if (document.hidden) leave(); else configure(); });
  window.addEventListener('blur', leave);
  window.addEventListener('pagehide', () => { suspended = true; leave(); configure(); });
  window.addEventListener('pageshow', () => { suspended = false; configure(); });
  capable.addEventListener('change', configure);
  reducedMotion.addEventListener('change', configure);
  new MutationObserver(configure).observe(document.body, {attributes: true, attributeFilter: ['data-ui-motion']});

  fetch(`/ui/${theme}_cursor.json`)
    .then(response => {
      if (!response.ok) throw new Error('Cursor asset unavailable');
      return response.json();
    })
    .then(async data => {
      await Promise.all([...data.cursor.frames, ...data.pointer.frames].map(preload));
      pack = data;
      configure();
    })
    .catch(() => { pack = null; configure(); });
})();
