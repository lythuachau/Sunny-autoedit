(() => {
  'use strict';
  function mount(root, payload, options = {}) {
    const model = window.SunnyTimelineModel.decode(payload,options);
    const captionStore = typeof options.captionStore === 'function' ? options.captionStore : null;
    const sceneControl = typeof options.sceneControl === 'function' ? options.sceneControl : null;
    const editingEnabled = !!captionStore || (options.captionEditing === true && options.fixture === true && location.protocol === 'file:');
    const pickingEnabled = options.sourcePicking === true && options.fixture === true && location.protocol === 'file:';
    const sourceLibrary = pickingEnabled ? window.SunnyTimelineSources.library(options.sourceLibrary,model,options.baseUrl) : null;
    const view = window.SunnyTimelineView.create(root,model,{seek:target => seek(target,wantPlay), scrubStart:beginScrub, scrubMove:previewScrub, scrubEnd:finishScrub, selectCaption:editingEnabled ? selectCaption : null,selectVideo:pickingEnabled || sceneControl ? selectVideo : null,onToolChange:kind => { if (kind !== 'video') sourcePicker?.pausePreview(); }});
    const resources = new window.SunnyTimelineResources.Resources(model,view.bin);
    const events = new AbortController(), lifetime = new AbortController();
    const initial = model.tracks.get('video').find(c => c.scene_id === options.initialScene);
    let us = initial ? model.preview.clips[initial.clip_id].start_us : 0;
    let playing = false, wantPlay = false, busy = false, closed = false, stale = false, sequence = 0, frameId = 0, controller;
    let voiceClip, videoClip, musicClip, logoClip, voice, video, music, logo, rendered, lastFrame = -1;
    let verifiedAt = 0, verification;
    let scrubbing = false, scrubOrigin = 0, scrubResume = false, captionEditor, sourcePicker;
    const metrics = {paint_count:0,max_paint_ms:0,video_samples:0,max_video_drift_ms:0};
    const issuedAt = performance.now(), duration = model.durationUs;
    const gainScale = Math.max(1,...[...model.tracks.values()].flat().map(c => model.preview.clips[c.clip_id].gain));
    const listen = (node,event,fn) => node.addEventListener(event,fn,{signal:events.signal});
    const clamp = value => Math.max(0,Math.min(duration,value));
    const voiceAt = value => model.at('voice',value) || model.tracks.get('voice').find(c => { const t = model.preview.clips[c.clip_id]; return t.start_us >= value && t.start_us-value <= 33334; });
    function clock() { return voice && voiceClip ? clamp(model.preview.clips[voiceClip.clip_id].start_us + voice.currentTime * 1000000 - voiceClip.source_range.start_us) : us; }
    function paint() {
      const began = performance.now();
      rendered = window.SunnyTimelineCanvas.paint(view.canvas,model,us,video,logo); view.update(us); captionEditor?.update(us); sourcePicker?.update(us);
      metrics.paint_count++; metrics.max_paint_ms = Math.max(metrics.max_paint_ms,performance.now()-began);
    }
    function stopPending() { sequence++; controller?.abort(); resources.pause(); cancelAnimationFrame(frameId); busy = false; view.playback(false,false); }
    function pause() {
      if (playing) us = clock(); playing = false; wantPlay = false; stopPending(); paint();
      if (!stale) view.status('Đã tạm dừng · Bản dựng được giữ nguyên');
    }
    function beginScrub() {
      if (closed || stale) return false;
      scrubOrigin = playing ? clock() : us; scrubResume = wantPlay;
      captionEditor?.follow();
      scrubbing = true; playing = false; wantPlay = false; stopPending();
      view.scrubbing(true); view.status('Đang tua · Thả để xem, Esc để hủy');
      return true;
    }
    function previewScrub(target) { if (scrubbing) { us = clamp(target); view.update(us); captionEditor?.update(us); sourcePicker?.update(us); } }
    function finishScrub(target, cancelled, captionId, videoId) {
      if (!scrubbing) return;
      scrubbing = false; view.scrubbing(false);
      if (!closed && !stale) {
        seek(cancelled ? scrubOrigin : target, !cancelled && scrubResume && !(captionEditor && captionId) && !(sourcePicker && videoId));
        if (!cancelled && captionId && captionEditor) { view.showTool('caption'); captionEditor.select(captionId); }
        if (!cancelled && videoId && sourcePicker) view.showTool('video');
      }
    }
    function selectCaption(clipId) {
      if (closed || stale || !captionEditor) return;
      const clip = model.tracks.get('subtitle')?.find(item => item.clip_id === clipId);
      if (clip) { seek(model.preview.clips[clipId].start_us,false); view.showTool('caption'); captionEditor.select(clipId); }
    }
    function selectVideo(clipId) { if (!closed && !stale && sourcePicker && model.tracks.get('video').some(clip => clip.clip_id === clipId)) { seek(model.preview.clips[clipId].start_us,false); view.showTool('video'); } }
    function fail(error) {
      if (closed) return;
      pause(); stale = !!error.stale;
      view.canvas.setAttribute('aria-disabled',String(stale)); view.range.disabled = stale; view.mute.disabled = stale;
      if (stale) { for (const button of root.querySelectorAll('button')) button.disabled = true; captionEditor?.disable(); sourcePicker?.disable(); resources.destroy(); }
      view.status(error.message || 'Chưa xem được media. Tải lại bản xem.',true);
    }
    async function verify() {
      if (options.fixture && location.protocol === 'file:' && !options.validate) return;
      if (performance.now() - verifiedAt < 15000 && verifiedAt) return;
      if (verification) return verification;
      verification = (async () => {
        const check = new AbortController(), abort = () => check.abort();
        const timer = setTimeout(abort,8000); lifetime.signal.addEventListener('abort',abort,{once:true});
        try {
          if (performance.now() - issuedAt >= payload.expires_in_seconds * 1000) throw new Error('Phiên xem hết hạn. Tải lại bản xem.');
          const url = new URL([...model.media.values()][0].url); url.pathname = url.pathname.split('/media/')[0] + '/status';
          const result = options.validate ? await options.validate(check.signal) : await fetch(url,{credentials:'same-origin',cache:'no-store',redirect:'error',signal:check.signal}).then(async r => { if (!r.ok) throw new Error('Bài hoặc quyền xem đã đổi. Tải lại bản xem.'); return r.json(); });
          if (!result.ok || result.manifest_fingerprint !== payload.manifest_fingerprint || result.device_id !== payload.device_id || result.instance !== payload.instance) throw new Error('Bài hoặc PC đã đổi. Tải lại bản xem.');
          verifiedAt = performance.now();
        } catch (error) { error.stale = true; throw error; }
        finally { clearTimeout(timer); lifetime.signal.removeEventListener('abort',abort); }
      })().finally(() => {verification = null;});
      return verification;
    }
    async function seek(target, resume = false) {
      if (closed || stale || scrubbing) return;
      wantPlay = resume;
      stopPending(); const mine = sequence; controller = new AbortController(); const {signal} = controller;
      playing = false; busy = true; us = clamp(target); view.playback(false,true); view.status('Đang tải khung hình và lời đọc…'); view.update(us);
      captionEditor?.update(us); sourcePicker?.update(us);
      try {
        await verify(); if (mine !== sequence || closed) return;
        const nearEnd = Math.min(us,duration-1), videoAt = Math.min(nearEnd,model.manifest.duration_frames * 1000000/30-1);
        const nextVoice = voiceAt(nearEnd), nextVideo = model.at('video',videoAt), nextMusic = model.at('music',nearEnd), nextLogo = model.at('logo',nearEnd);
        if (!nextVoice) throw new Error('Mốc voice chưa có dữ liệu. Giữ nguyên bản dựng.');
        const actualVideo = nextVideo && !model.scenes.get(nextVideo.scene_id).placeholder ? nextVideo : null;
        voice = video = music = logo = null; paint();
        const prepared = await Promise.all([
          resources.prepare('voice',nextVoice,nearEnd,signal), resources.prepare('video',actualVideo,videoAt,signal),
          resources.prepare('music',nextMusic,nearEnd,signal), resources.prepare('logo',nextLogo,nearEnd,signal),
        ]);
        if (mine !== sequence || closed || signal.aborted) return;
        [voice,video,music,logo] = prepared; voiceClip = nextVoice; videoClip = nextVideo; musicClip = nextMusic; logoClip = nextLogo;
        for (const [element,clip] of [[voice,voiceClip],[music,musicClip]]) if (element) {
          element.volume = Math.min(1,model.preview.clips[clip.clip_id].gain/gainScale); element.muted = view.mute.checked;
          element.onended = () => { if (playing && element === voice) finishVoice(); };
          element.onerror = () => fail(new Error('Media bị gián đoạn. Tải lại bản xem.'));
        }
        paint();
        if (resume && us < duration) {
          const media = [video,music,voice].filter(Boolean);
          await Promise.all(media.map(element => element.play()));
          if (mine !== sequence || closed) return;
          for (const [element,clip] of [[video,videoClip],[music,musicClip]]) if (element) {
            const target = model.sourceUs(clip,clock())/1000000;
            if (Math.abs(element.currentTime-target) > .025) {
              element.pause(); await window.SunnyTimelineMedia.waitMedia(element,target,signal); await element.play();
            }
          }
          if (mine !== sequence || closed) return;
          busy = false; playing = true; view.playback(true,false); view.status('Đang phát · Voice giữ mốc thời gian'); frameId = requestAnimationFrame(tick);
        } else { busy = false; view.playback(false,false); view.status('Sẵn sàng · Nhấn Space hoặc bấm khung hình để phát'); }
      } catch (error) {
        if (mine === sequence && !closed && error.name !== 'AbortError') fail(error.name === 'NotAllowedError' ? new Error('Nhấn Space hoặc bấm khung hình lần nữa để cho phép âm thanh.') : error);
      }
    }
    function finishVoice() {
      const voices = model.tracks.get('voice'), next = voices[voices.indexOf(voiceClip)+1];
      if (next) { seek(model.preview.clips[next.clip_id].start_us,true); return; }
      playing = false; wantPlay = false; resources.pause(); cancelAnimationFrame(frameId); view.playback(false,false); us = duration; paint(); view.status('Đã xem hết · Chưa phải xác nhận duyệt bản xuất');
    }
    function tick() {
      if (!playing || closed) return;
      us = clock();
      if (us >= model.preview.clips[voiceClip.clip_id].end_us) { finishVoice(); return; }
      const nextVideo = model.at('video',Math.min(us,model.manifest.duration_frames * 1000000/30-1)), nextMusic = model.at('music',us);
      const nextVoice = model.at('voice',Math.min(us,duration-1)), nextLogo = model.at('logo',us);
      if (nextVoice?.clip_id !== voiceClip?.clip_id || nextVideo?.clip_id !== videoClip?.clip_id || nextMusic?.clip_id !== musicClip?.clip_id || nextLogo?.clip_id !== logoClip?.clip_id || (voice.readyState < 2 || (video && video.readyState < 2))) { seek(us,true); return; }
      if (video && Math.abs(video.currentTime - model.sourceUs(videoClip,us)/1000000) > .12) { seek(us,true); return; }
      if (music && Math.abs(music.currentTime - model.sourceUs(musicClip,us)/1000000) > .12) { seek(us,true); return; }
      if (video) { metrics.video_samples++; metrics.max_video_drift_ms = Math.max(metrics.max_video_drift_ms,Math.abs(video.currentTime-model.sourceUs(videoClip,us)/1000000)*1000); }
      if ((!options.fixture || options.validate) && performance.now() - verifiedAt > 15000) verify().catch(fail);
      const currentFrame = Math.floor(us * 30/1000000);
      if (lastFrame !== currentFrame) { paint(); lastFrame = currentFrame; }
      frameId = requestAnimationFrame(tick);
    }
    const togglePlayback = () => { if (!scrubbing) { captionEditor?.follow(); sourcePicker?.pausePreview(); playing || busy ? pause() : seek(us >= duration-1 ? 0 : us,true); } };
    listen(view.canvas,'click',togglePlayback);
    listen(view.range,'input',() => seek(window.SunnyTimelineModel.frameUs(Number(view.range.value)),wantPlay));
    listen(view.mute,'change',() => { for (const element of [voice,music]) if (element) element.muted = view.mute.checked; });
    listen(document,'keydown',event => {
      if (closed || stale || document.hidden || !root.isConnected || event.defaultPrevented || event.isComposing || event.ctrlKey || event.altKey || event.metaKey || event.shiftKey || (event.code !== 'Space' && event.key !== ' ' && !(event.key === 'Enter' && event.target === view.canvas))) return;
      const target = event.target;
      if (!(target instanceof Element) || (target !== document.body && target !== document.documentElement && !root.contains(target))) return;
      if (target.closest('[contenteditable]:not([contenteditable="false"]),textarea,select,summary,a,video,audio,[role="textbox"],[role="combobox"],[role="switch"],[role="checkbox"]') || (target.closest('input') && !target.matches('input[type="range"]')) || (target.closest('button') && !target.closest('.tl-chip'))) return;
      const blocked = root.closest('[inert],[aria-hidden="true"]') || [...document.querySelectorAll('dialog[open],[aria-modal="true"]')].some(dialog => !dialog.hidden && dialog.getAttribute('aria-hidden') !== 'true' && dialog.getClientRects().length && !dialog.contains(root));
      if (blocked) return;
      event.preventDefault();
      if (!event.repeat) togglePlayback();
    });
    listen(document,'visibilitychange',() => { if (document.hidden && playing) pause(); });
    listen(window,'focus',() => { if (!options.fixture) verify().catch(fail); });
    if (editingEnabled) {
      view.captionEditing(); captionEditor = window.SunnyTimelineCaptionEditor.create(view.captionHost,model,{pause:() => { if (playing || (busy && wantPlay)) pause(); },repaint:paint,open:captionStore});
      model.captionText = clip => captionEditor.text(clip);
    }
    if (pickingEnabled) { sourcePicker = window.SunnyTimelineSourcePicker.create(view.sourceHost,model,sourceLibrary,{pause:() => { if (playing || (busy && wantPlay)) pause(); }}); view.sourcePicking(); }
    if (sceneControl) { sourcePicker = sceneControl(view.sourceHost,model,{pause,repaint:paint,canChangeVideo:() => !captionEditor?.state.unsaved_count && !captionEditor?.state.busy}); view.sourcePicking(true); }
    const ready = Promise.all([seek(us),captionEditor?.ready]).then(() => undefined);
    return Object.freeze({ready, pause, destroy() { if (closed) return; closed = true; playing = false; stopPending(); view.canvas.setAttribute('aria-disabled','true'); events.abort(); lifetime.abort(); captionEditor?.destroy(); sourcePicker?.destroy(); resources.destroy(); view.destroy(); },
      get state() { return {time_us:us,clock_us:clock(),playing,busy,scrubbing,stale,rendered,video_time:video?.currentTime ?? null,voice_time:voice?.currentTime ?? null,video_ready:video?.readyState ?? null,cached_bytes:resources.cache.bytes,metrics:{...metrics},manifest_fingerprint:payload.manifest_fingerprint,caption_draft:captionEditor?.state ?? null,source_picker:sourcePicker?.state ?? null}; },
    });
  }
  window.SunnyTimeline = Object.freeze({mount});
})();
