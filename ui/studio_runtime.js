(() => {
  'use strict';
  async function initialize() {
    try {
      const response = await fetch('/api/runtime', {cache: 'no-store'});
      if (!response.ok) return;
      const runtime = await response.json();
      window.sunnyRuntime = runtime;
      if (runtime.mode === 'content-host') {
        document.querySelectorAll('a[href="/editor"]').forEach(link => {link.href = '/sunnytool/#editor';});
      }
      if (runtime.mode === 'editor-local') {
        document.querySelectorAll('a[href="/content"]').forEach(link => {link.href = runtime.content_url || runtime.portal_url + '/#content'; link.target = '_blank'; link.rel = 'noopener';});
        const panel = document.getElementById('atelierBuildReadiness');
        if (panel && !document.getElementById('sunnyExecutionTarget')) {
          const target = document.createElement('p'); target.id = 'sunnyExecutionTarget'; target.className = 'atelier-caption';
          target.textContent = 'Dựng trên PC này: ' + runtime.device_name + ' · Editor ' + runtime.version;
          panel.prepend(target);
        }
      }
      window.dispatchEvent(new CustomEvent('sunny-runtime-ready', {detail: runtime}));
    } catch (_) { /* Existing Studio remains usable while the runtime reconnects. */ }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initialize, {once: true}); else initialize();
})();
