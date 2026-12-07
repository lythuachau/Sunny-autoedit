(() => {
  'use strict';
  function bind({timeline, scroll, ruler, range, model, start, move, finish}) {
    const events = new AbortController();
    let active = null, frameId = 0, lastTick = 0;
    const listen = (node, type, handler) => node.addEventListener(type, handler, {signal:events.signal});
    const bounds = () => {
      const rect = scroll.getBoundingClientRect();
      return {left:rect.left + scroll.clientLeft + timeline.querySelector('.tl-row-name').offsetWidth, right:rect.left + scroll.clientLeft + scroll.clientWidth};
    };
    function position(clientX) {
      const visible = bounds(), rect = ruler.getBoundingClientRect();
      const x = Math.max(visible.left, Math.min(visible.right, clientX));
      const frame = Math.max(0, Math.min(model.manifest.duration_frames - 1, Math.round((x - rect.left) / rect.width * model.durationUs * 30 / 1000000)));
      return window.SunnyTimelineModel.frameUs(frame);
    }
    function update() {
      if (!active?.started) return;
      const us = position(active.x);
      if (us !== active.us) { active.us = us; move(us); }
    }
    function tick(now) {
      frameId = 0;
      if (!active?.started) return;
      const visible = bounds(), dt = Math.min(40, now - lastTick); lastTick = now;
      const edge = active.x < visible.left + 24 ? -1 : active.x > visible.right - 24 ? 1 : 0;
      if (edge) scroll.scrollLeft += edge * dt * .36;
      update();
      frameId = requestAnimationFrame(tick);
    }
    function begin(capture = true) {
      if (start() === false) { active = null; return false; }
      active.started = true;
      scroll.scrollTo({left:scroll.scrollLeft, behavior:'instant'});
      range.focus({preventScroll:true});
      if (capture) timeline.setPointerCapture(active.id);
      lastTick = performance.now(); update(); frameId = requestAnimationFrame(tick);
      return true;
    }
    function end(cancelled = false) {
      if (!active) return;
      if (!cancelled) update();
      const ended = active; active = null;
      cancelAnimationFrame(frameId); frameId = 0;
      if (timeline.hasPointerCapture(ended.id)) timeline.releasePointerCapture(ended.id);
      const tapped = !cancelled && !ended.moved && Math.hypot(ended.x-ended.originX,ended.y-ended.originY) <= 8;
      if (ended.started) finish(ended.us, cancelled, tapped ? ended.captionId : null, tapped ? ended.videoId : null);
    }
    listen(timeline, 'pointerdown', event => {
      if (active || range.disabled || !event.isPrimary || event.button !== 0 || event.ctrlKey || event.altKey || event.metaKey || event.shiftKey) return;
      const visible = bounds();
      if (event.clientX < visible.left || event.clientX > visible.right || event.target.closest('.tl-row-name')) return;
      const chip = event.target.closest('[data-caption-id],[data-video-id]') || (event.target.closest('.tl-playhead') && document.elementsFromPoint(event.clientX,event.clientY).find(node => node.matches('[data-caption-id],[data-video-id]') && timeline.contains(node)));
      active = {id:event.pointerId, x:event.clientX, y:event.clientY, originX:event.clientX, originY:event.clientY, started:false, us:null, captionId:chip?.dataset.captionId,videoId:chip?.dataset.videoId};
      if (event.pointerType === 'touch' && !event.target.closest('.tl-ruler,.tl-playhead')) return;
      event.preventDefault(); begin();
    });
    listen(timeline, 'pointermove', event => {
      if (!active || event.pointerId !== active.id) return;
      active.x = event.clientX;
      active.y = event.clientY;
      if (Math.hypot(active.x-active.originX,active.y-active.originY) > 8) active.moved = true;
      if (!active.started && Math.hypot(event.clientX-active.originX, event.clientY-active.originY) > 8) end(true);
    });
    listen(timeline, 'pointerup', event => {
      if (!active || event.pointerId !== active.id) return;
      active.x = event.clientX;
      active.y = event.clientY;
      if (!active.started && !begin(false)) return;
      end();
    });
    listen(timeline, 'pointercancel', event => { if (event.pointerId === active?.id) end(true); });
    listen(timeline, 'lostpointercapture', event => { if (event.pointerId === active?.id) end(true); });
    listen(window, 'blur', () => end(true));
    listen(document, 'visibilitychange', () => { if (document.hidden) end(true); });
    listen(document, 'keydown', event => { if (active && event.key === 'Escape') { event.preventDefault(); end(true); } });
    return {destroy() { end(true); events.abort(); cancelAnimationFrame(frameId); }};
  }
  window.SunnyTimelinePointer = Object.freeze({bind});
})();
