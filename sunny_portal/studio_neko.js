/* GPL-3.0-or-later. Neko by Louis Abraham, David Harvey and Masayuki Koba.
   Original source and license: /sunnytool/neko_LICENSE.txt */
(() => {
  "use strict";

  if (document.getElementById("sunnyNekoToggle") || typeof window.createNeko !== "function") return;

  const preferenceKey = "sunny-neko-visible";
  const finePointer = window.matchMedia("(any-hover: hover) and (any-pointer: fine)");
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const controls = document.createElement("div");
  const toggle = document.createElement("button");
  const credit = document.createElement("a");
  let enabled = true;
  let cat = null;

  try {
    enabled = window.localStorage.getItem(preferenceKey) !== "off";
  } catch {}

  controls.className = "sunny-neko-controls";
  toggle.id = "sunnyNekoToggle";
  toggle.type = "button";
  credit.href = "/sunnytool/neko_LICENSE.txt";
  credit.target = "_blank";
  credit.rel = "noopener";
  credit.textContent = "Neko";
  credit.title = "Neko · Masayuki Koba, David Harvey và Louis Abraham";
  controls.append(credit, toggle);
  const footer = document.querySelector(".page-footer, footer");
  if (footer) footer.insertBefore(controls, footer.lastElementChild);

  function placeCat(x, y) {
    cat.boundsWidth = Math.max(0, document.documentElement.clientWidth - 32);
    cat.boundsHeight = Math.max(0, window.innerHeight - 32);
    cat.x = cat.logicX = cat.prevLogicX = Math.max(0, Math.min(cat.boundsWidth, x));
    cat.y = cat.logicY = cat.prevLogicY = Math.max(0, Math.min(cat.boundsHeight, y));
    cat.targetX = cat.oldTargetX = cat.x + 16;
    cat.targetY = cat.oldTargetY = cat.y + 31;
    cat.setState(window.NekoState.STOP);
    cat.updatePosition();
  }

  function syncMotion() {
    const supported = finePointer.matches && !reducedMotion.matches;
    controls.hidden = !supported;
    toggle.textContent = enabled ? "Ẩn mèo" : "Hiện mèo";
    toggle.setAttribute("aria-pressed", String(enabled));
    toggle.setAttribute("aria-label", enabled ? "Ẩn mèo Neko" : "Hiện mèo Neko");
    if (!enabled || !supported || document.hidden) {
      if (cat) {
        cat.stop();
        cat.element.hidden = true;
      }
      return;
    }
    if (!cat) {
      cat = window.createNeko({behaviorMode: 1, allowBehaviorChange: false, fps: 30, speed: 20});
      cat.element.id = "sunnyNeko";
      cat.element.classList.add("sunny-neko");
      cat.element.setAttribute("aria-hidden", "true");
      cat.element.inert = true;
      cat.element.style.zIndex = "12";
      const image = cat.element.querySelector("img");
      image.alt = "";
      image.draggable = false;
      placeCat(48, window.innerHeight - 104);
    }
    cat.element.hidden = false;
    cat.start();
  }

  toggle.addEventListener("click", () => {
    enabled = !enabled;
    try {
      window.localStorage.setItem(preferenceKey, enabled ? "on" : "off");
    } catch {}
    syncMotion();
  });
  document.addEventListener("visibilitychange", syncMotion);
  window.addEventListener("pagehide", () => {
    if (cat) {
      cat.stop();
      cat.element.hidden = true;
    }
  });
  window.addEventListener("pageshow", syncMotion);
  window.addEventListener("resize", () => {
    if (cat) placeCat(cat.x, cat.y);
    syncMotion();
  }, {passive: true});
  window.addEventListener("storage", event => {
    if (event.key === preferenceKey) {
      enabled = event.newValue !== "off";
      syncMotion();
    }
  });
  finePointer.addEventListener("change", syncMotion);
  reducedMotion.addEventListener("change", syncMotion);
  syncMotion();
})();
