(() => {
  function mountBrandShine(brand) {
    const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
    const forcedColors = matchMedia('(forced-colors: active)');
    const halfCycleMs = 5200;
    const maxFrameMs = 40;
    let phase = 0;
    let frame = 0;
    let previousTime = null;
    const enabled = () => document.body.dataset.uiMotion !== 'still' && document.documentElement.dataset.wbActive !== '1' && !document.hidden && !reducedMotion.matches && !forcedColors.matches;
    const stop = () => {
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
      previousTime = null;
    };
    const paint = now => {
      frame = 0;
      if (!enabled()) { stop(); return; }
      if (previousTime !== null) {
        const elapsed = Math.min(maxFrameMs, Math.max(0, now - previousTime));
        phase = (phase + elapsed * Math.PI / halfCycleMs) % (2 * Math.PI);
      }
      previousTime = now;
      brand.style.setProperty('--brand-shine-position', (50 + 25 * Math.cos(phase)).toFixed(4) + '%');
      frame = requestAnimationFrame(paint);
    };
    const synchronize = () => {
      if (!enabled()) { stop(); return; }
      if (!frame) frame = requestAnimationFrame(paint);
    };
    new MutationObserver(synchronize).observe(document.body, { attributes: true, attributeFilter: ['data-ui-motion'] });
    new MutationObserver(synchronize).observe(document.documentElement, { attributes: true, attributeFilter: ['data-wb-active'] });
    document.addEventListener('visibilitychange', synchronize);
    reducedMotion.addEventListener('change', synchronize);
    forcedColors.addEventListener('change', synchronize);
    window.addEventListener('pagehide', stop);
    window.addEventListener('pageshow', synchronize);
    synchronize();
  }

  document.querySelectorAll('.studio-brand-shine').forEach(mountBrandShine);
})();
