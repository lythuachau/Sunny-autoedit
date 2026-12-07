(() => {
  'use strict';
  const {drawImage, textLayer, logoLayer} = window.SunnyPreviewCanvas;
  const number = (value, fallback = 0) => Number.isFinite(value) ? value : fallback;
  function paint(canvas, model, us, video, logo) {
    const ctx = canvas.getContext('2d'), width = 1080, height = 1920;
    if (!ctx) throw new Error('Trình duyệt chưa hỗ trợ khung xem bản nháp.');
    ctx.fillStyle = '#091521'; ctx.fillRect(0, 0, width, height);
    const clip = model.at('video', Math.min(us, model.manifest.duration_frames * 1000000/30-1));
    const scene = model.scenes.get(clip?.scene_id);
    if (clip && !scene.placeholder && video?.readyState >= 2) {
      video.width = video.videoWidth; video.height = video.videoHeight;
      const geometry = model.preview.clips[clip.clip_id].geometry || {};
      ctx.save(); ctx.translate(width/2 + number(geometry.transform?.x)*width/2, height/2 - number(geometry.transform?.y)*height/2);
      ctx.rotate(number(geometry.rotation)*Math.PI/180);
      ctx.scale(number(geometry.scale?.x,1) * (geometry.flip?.horizontal ? -1 : 1), number(geometry.scale?.y,1) * (geometry.flip?.vertical ? -1 : 1));
      ctx.globalAlpha = Math.max(0, Math.min(1,number(geometry.alpha,1)));
      drawImage(ctx, video, {x:-width/2,y:-height/2,width,height}); ctx.restore();
    } else {
      ctx.strokeStyle = '#536d80'; ctx.lineWidth = 4; ctx.setLineDash([16,16]); ctx.strokeRect(90,510,900,660); ctx.setLineDash([]);
      ctx.fillStyle = '#e7ca96'; ctx.font = 'bold 60px Arial'; ctx.textAlign = 'center'; ctx.fillText(scene?.placeholder ? 'Chờ nguồn phù hợp' : 'Đang tải khung hình', width/2, height/2-25);
      ctx.fillStyle = '#b5c7d7'; ctx.font = '38px Arial'; ctx.fillText('Không tự lấy cảnh khác để lấp', width/2, height/2+55);
    }
    const caption = model.at('subtitle',us);
    const captionText = caption ? model.captionText?.(caption) ?? caption.text : '';
    if (caption) textLayer(ctx, 'captions', captionText, model.preview.captions, 'Arial');
    const logoDrawn = !!(model.at('logo',us) && logo?.complete && logo.naturalWidth);
    if (logoDrawn) logoLayer(ctx, model.preview.logo, logo);
    return {scene_id:clip?.scene_id || null, subtitle_id:caption?.clip_id || null, subtitle_text:captionText, videoDrawn:!!(clip && !scene?.placeholder && video?.readyState >= 2),logoDrawn};
  }
  window.SunnyTimelineCanvas = Object.freeze({paint});
})();
