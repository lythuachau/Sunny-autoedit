(() => {
  'use strict';
  const hash = value => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value);
  const integer = value => Number.isSafeInteger(value) && value >= 0;
  const kinds = ['video', 'voice', 'subtitle', 'logo', 'music'];
  const fail = () => { throw new Error('Dữ liệu preview đã đổi hoặc chưa hợp lệ. Tải lại bài dựng.'); };
  const frameUs = frame => Math.round(frame * 1000000 / 30);

  function decode(payload, options = {}) {
    const m = payload?.manifest, preview = payload?.preview;
    if (!payload?.ok || !hash(payload.manifest_fingerprint) || m?.fps !== 30 || preview?.schema !== 1 || preview.width !== 1080 || preview.height !== 1920 || !integer(m.duration_frames) || m.duration_frames < 1 || !integer(m.voice_duration_us) || !integer(payload.expires_in_seconds) || !payload.expires_in_seconds) fail();
    if (!Array.isArray(m.tracks) || m.tracks.length > 5 || !Array.isArray(m.cues) || m.cues.length < 1 || m.cues.length > 3000 || !Array.isArray(payload.media) || payload.media.length > 6000 || Math.abs(m.voice_duration_us-frameUs(m.duration_frames)) > 33334) fail();
    if (options.expected && (options.expected.device_id !== payload.device_id || options.expected.instance !== payload.instance)) fail();
    const tracks = new Map(), cues = new Map(), media = new Map(), clipIds = new Set(), hashes = new Map();
    for (const cue of m.cues) {
      if (cues.has(cue.cue_id) || cue.audio_hash !== m.voice_hash || typeof cue.text !== 'string' || !integer(cue.range?.start_us) || !integer(cue.range?.end_us) || cue.range.end_us <= cue.range.start_us || cue.range.end_us > m.voice_duration_us) fail();
      cues.set(cue.cue_id, cue);
    }
    for (const item of payload.media) {
      if (media.has(item.media_id) || typeof item.media_id !== 'string' || !/^[A-Za-z0-9_-]{1,80}$/.test(item.media_id) || typeof item.url !== 'string' || !integer(item.size_bytes) || !item.size_bytes) fail();
      const url = new URL(item.url, options.baseUrl || location.href);
      const fixtureRoot = new URL('./media/',options.baseUrl || location.href).href;
      const fixture = options.fixture === true && url.protocol === 'file:' && (options.baseUrl || location.href).startsWith('file:') && url.href.startsWith(fixtureRoot) && /^[A-Za-z0-9_.-]+$/.test(url.href.slice(fixtureRoot.length)) && !url.search && !url.hash;
      if (!fixture && (!['http:','https:'].includes(url.protocol) || url.origin !== new URL(options.baseUrl || location.href).origin || !/^\/api\/editor\/timeline\/[a-f0-9]{32}\/media\/[A-Za-z0-9_-]+$/.test(url.pathname) || url.pathname.split('/').at(-1) !== item.media_id || url.search || url.hash || url.username || url.password)) fail();
      media.set(item.media_id, {...item, url:url.href, fixture});
    }
    for (const track of m.tracks) {
      if (!kinds.includes(track.kind) || tracks.has(track.kind) || !Array.isArray(track.clips) || track.clips.length < 1 || track.clips.length > 3000) fail();
      let previous = 0;
      const primary = ['video','voice'].includes(track.kind);
      for (const clip of track.clips) {
        const timing = preview.clips?.[clip.clip_id];
        if (clipIds.has(clip.clip_id) || !integer(clip.start_frame) || !integer(clip.frame_count) || !clip.frame_count || clip.start_frame < previous || clip.start_frame + clip.frame_count > m.duration_frames || !integer(timing?.start_us) || !integer(timing?.end_us) || timing.end_us <= timing.start_us || Math.abs(timing.start_us - frameUs(clip.start_frame)) > 33334 || Math.abs(timing.end_us - frameUs(clip.start_frame + clip.frame_count)) > 33334) fail();
        if (!Array.isArray(clip.voice_cue_ids) || clip.voice_cue_ids.some(id => !cues.has(id))) fail();
        if (clip.kind !== (['voice','music'].includes(track.kind) ? 'audio' : track.kind) || (primary && clip.start_frame !== previous) || (clip.kind !== 'subtitle' && !clip.media)) fail();
        if (clip.media && (!media.has(clip.media.media_id) || !hash(clip.media.sha256))) fail();
        if (clip.media) {
          const expectedKind = ['voice','music'].includes(track.kind) ? 'audio' : track.kind === 'logo' ? 'image' : 'video';
          if (clip.media.kind !== expectedKind || (hashes.has(clip.media.media_id) && hashes.get(clip.media.media_id) !== clip.media.sha256)) fail();
          hashes.set(clip.media.media_id, clip.media.sha256);
        }
        if (typeof timing.gain !== 'number' || !Number.isFinite(timing.gain) || timing.gain < 0 || timing.gain > 16) fail();
        if (clip.kind === 'subtitle' && typeof clip.text !== 'string') fail();
        if (clip.source_range && (!integer(clip.source_range.start_us) || !integer(clip.source_range.end_us) || clip.source_range.end_us <= clip.source_range.start_us || clip.source_range.end_us > clip.media.duration_us)) fail();
        clipIds.add(clip.clip_id); previous = clip.start_frame + clip.frame_count;
      }
      if (['video', 'voice'].includes(track.kind) && (track.clips[0].start_frame !== 0 || previous !== m.duration_frames)) fail();
      tracks.set(track.kind, track.clips);
    }
    if (!tracks.has('video') || !tracks.has('voice')) fail();
    const scenes = new Map();
    for (const scene of preview.scenes || []) {
      if (scenes.has(scene.scene_id) || typeof scene.placeholder !== 'boolean') fail();
      scenes.set(scene.scene_id, scene);
    }
    if (tracks.get('video').some(c => !scenes.has(c.scene_id))) fail();
    return {payload, manifest:m, preview, tracks, cues, media, scenes,
      durationUs:Math.max(frameUs(m.duration_frames), m.voice_duration_us),
      at(kind, us) { return (tracks.get(kind) || []).find(c => preview.clips[c.clip_id].start_us <= us && us < preview.clips[c.clip_id].end_us) || null; },
      sourceUs(clip, us) { return Math.max(clip.source_range.start_us, Math.min(clip.source_range.end_us - 1, clip.source_range.start_us + us - preview.clips[clip.clip_id].start_us)); },
      cueText(clip) { const t = preview.clips[clip.clip_id]; return clip.voice_cue_ids.map(id => cues.get(id)).filter(c => c.range.end_us > t.start_us && c.range.start_us < t.end_us).map(c => c.text).join(' '); },
    };
  }
  const formatTime = us => { const seconds = Math.max(0, us / 1000000); return `${Math.floor(seconds / 60).toString().padStart(2,'0')}:${Math.floor(seconds % 60).toString().padStart(2,'0')}.${Math.floor(seconds * 10 % 10)}`; };
  window.SunnyTimelineModel = Object.freeze({decode, frameUs, formatTime});
})();
