/* Sunny Gems — Folder Intake, Context Card Filter & 15s Storyboard UI Controller */
(() => {
  'use strict';

  const STATE = {
    scan: null,
    sessionId: '',
    session: null,
    pollTimer: null,
    nasPollTimer: null,
    nasJobId: '',
    refs: [],
    audioOrder: [],
    selectedAudios: new Set(),
    audioMode: 'concat',
    stylePreset: 'jewelry_luxury',
    draftTitle: '',
    beatOverrides: new Map(),
    rescuedShas: new Set(),
    rejectedOpen: false,
    busy: false
  };
  let previewSnapshot = null;

  const PREVIEW_SVG = (label, bg) => 'data:image/svg+xml;utf8,' + encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" width="180" height="320" viewBox="0 0 180 320"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${bg}"/><stop offset="1" stop-color="#0b1623"/></linearGradient></defs><rect width="180" height="320" rx="12" fill="url(#g)"/><text x="90" y="156" fill="#f7efe0" font-family="sans-serif" font-size="14" font-weight="700" text-anchor="middle">${label}</text><text x="90" y="178" fill="#9eb3c5" font-family="sans-serif" font-size="11" text-anchor="middle">9:16 Preview</text></svg>`
  );

  const esc = s => String(s ?? '').replace(/[&<>"']/g, m => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[m]));

  function formatTime(us) {
    const s = Math.max(0, Number(us || 0) / 1e6);
    const m = Math.floor(s / 60);
    const r = Math.floor(s % 60);
    return `${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
  }

  async function apiJson(url, opts = {}) {
    const res = await fetch(url, {
      ...opts,
      headers: {
        ...(opts.body && typeof opts.body === 'string' ? { 'Content-Type': 'application/json' } : {}),
        ...(opts.headers || {})
      }
    });
    const data = await res.json().catch(() => ({ ok: false, error: `HTTP ${res.status}` }));
    if (!res.ok || data.ok === false) {
      throw new Error(data.error || data.message || `Lỗi máy chủ (HTTP ${res.status})`);
    }
    return data;
  }

  function hostEl() {
    return document.getElementById('folderIntakeWorkspace');
  }

  function currentProjectRoot() {
    return (
      document.getElementById('editorProjectRoot')?.value ||
      window.SunnyStudioLiveState?.project_root ||
      ''
    ).trim();
  }

  function skuOptionsHtml() {
    const skus = window.SunnyStudioLiveState?.skus || [];
    return '<option value="">(Không bắt buộc — dùng ảnh mẫu & mô tả ngắn)</option>' +
      skus.filter(s => s && s.sku_id && !s.archived).map(s =>
        `<option value="${esc(s.sku_id)}">${esc(s.sku_id)}${s.name ? ' · ' + esc(s.name) : ''}</option>`
      ).join('');
  }

  function render() {
    const host = hostEl();
    if (!host) return;
    const hadProgressBox = !!host.querySelector('.fi-progress-box');

    if (!STATE.scan && !STATE.session) {
      host.innerHTML = '';
      host.hidden = true;
      if (hadProgressBox) window.dispatchEvent(new CustomEvent('sunny:folder-intake-progress', { detail: { pct: 0, phase: '', active: false } }));
      return;
    }

    host.hidden = false;

    if (STATE.session && STATE.session.status === 'analyzing') {
      const pct = Math.max(5, Math.min(100, Number(STATE.session.progress || 10)));
      const phase = STATE.session.phase || 'Đang xử lý…';
      const existingBox = host.querySelector('.fi-progress-box');
      if (existingBox) {
        const pctEl = existingBox.querySelector('[data-fi-pct]');
        if (pctEl) pctEl.textContent = `${pct}%`;
        const progEl = existingBox.querySelector('progress.workflow-progress');
        if (progEl) progEl.value = pct;
        const phaseEl = existingBox.querySelector('[data-fi-phase]');
        if (phaseEl) phaseEl.textContent = phase;
      } else {
        host.innerHTML = `
          <div class="fi-progress-box subcard-3d">
            <div class="sw-between">
              <strong>⏳ Đang quét &amp; lọc B-roll thông minh…</strong>
              <span class="mono" data-fi-pct>${pct}%</span>
            </div>
            <progress class="workflow-progress" max="100" value="${pct}" style="margin:8px 0 4px;"></progress>
            <p class="atelier-caption" data-fi-phase style="margin:0;">${esc(phase)}</p>
          </div>
        `;
      }
      window.dispatchEvent(new CustomEvent('sunny:folder-intake-progress', { detail: { pct, phase, active: true } }));
      return;
    }

    if (hadProgressBox) window.dispatchEvent(new CustomEvent('sunny:folder-intake-progress', { detail: { pct: 0, phase: '', active: false } }));

    if (STATE.session && STATE.session.status === 'ready' && STATE.session.storyboard) {
      renderStoryboard(host);
      return;
    }

    if (STATE.session && STATE.session.status === 'failed') {
      host.innerHTML = `
        <div class="subcard-3d" style="border-color:rgba(248,113,113,.5);">
          <p style="color:#fecaca; margin:0 0 8px;">⚠ ${esc(STATE.session.error || 'Chưa hoàn tất phân tích thư mục.')}</p>
          <button type="button" class="btn-3d" data-fi-act="back-to-scan">← Quay lại bước chọn thư mục</button>
        </div>
      `;
      return;
    }

    renderScanConfig(host);
  }

  function renderScanConfig(host) {
    const scan = STATE.scan;
    if (!scan) return;
    const ms = scan.media_summary || {};
    const autoRunChecked = Boolean(window.STG?.serverData?.preferences?.folder_intake_auto_run);

    const audiosHtml = STATE.audioOrder.map((path, idx) => {
      const a = (scan.audios || []).find(x => x.path === path);
      if (!a) return '';
      const checked = STATE.selectedAudios.has(path);
      const badges = [];
      if (a.is_video_voice) badges.push(`<span class="fi-pill is-info">🎬 Video ghi âm · tự tách tiếng</span>`);
      if (a.is_exact_duplicate) badges.push(`<span class="fi-pill is-warn">Trùng MD5 với ${esc(a.duplicate_of)}</span>`);
      else if (!a.is_latest_version && a.superseded_by) badges.push(`<span class="fi-pill is-warn">Bản cũ (có ${esc(a.superseded_by)})</span>`);
      else if (a.recommended_selected) badges.push(`<span class="fi-pill is-ok">Khuyên dùng</span>`);
      if (a.short_clip_warning) badges.push(`<span class="fi-pill is-info">Đoạn ngắn ${a.duration_s}s</span>`);

      return `
        <div class="fi-audio-row ${checked ? 'is-selected' : ''}">
          <label class="fi-audio-check">
            <input type="checkbox" data-fi-audio="${esc(a.path)}" ${checked ? 'checked' : ''}>
            <span>
              <strong>${esc(a.name)}</strong>
              <small class="mono">${a.duration_s}s · ${esc(a.mtime_iso)}</small>
            </span>
          </label>
          <div class="fi-audio-badges">${badges.join('')}</div>
          <div class="fi-audio-order">
            <button type="button" class="btn-3d" data-fi-move="-1" data-fi-idx="${idx}" ${idx === 0 ? 'disabled' : ''} title="Đưa lên trước">↑</button>
            <button type="button" class="btn-3d" data-fi-move="1" data-fi-idx="${idx}" ${idx === STATE.audioOrder.length - 1 ? 'disabled' : ''} title="Đưa xuống sau">↓</button>
          </div>
        </div>
      `;
    }).join('') || '<p class="atelier-caption">Chưa tự thấy file thu âm (.mp3/.wav) — anh có thể chọn file <b>.MOV/.MP4 ghi âm</b> bên dưới.</p>';

    const existingVoicePaths = new Set((scan.audios || []).map(x => x.path));
    const promotableVideos = (scan.video_candidates || []).filter(v => !existingVoicePaths.has(v.path));
    const promoteVideoBar = promotableVideos.length ? `
      <select class="select-3d" id="fiPromoteVideoSel" style="flex:1; min-width:190px; font-size:12px;">
        <option value="">Chọn file .MOV/.MP4 trong thư mục để tách tiếng…</option>
        ${promotableVideos.map(v => `<option value="${esc(v.path)}">${esc(v.rel_path)} · ${v.size_mb} MB</option>`).join('')}
      </select>
      <button type="button" class="btn-3d" data-fi-act="promote-video-voice">+ Dùng làm giọng đọc</button>
    ` : '';

    const nonEmptyScript = (scan.scripts || []).find(s => !s.is_empty);
    const scriptHint = (scan.scripts || []).length
      ? ((scan.scripts || []).every(s => s.is_empty)
          ? `Phát hiện ${(scan.scripts || []).map(s => s.name).join(', ')} nhưng tệp đang rỗng (0 byte) — anh có thể dán lời kịch bản bên dưới (không bắt buộc).`
          : `Đã đọc gợi ý từ ${esc(nonEmptyScript?.name || '')}.`)
      : 'Chưa có tệp .txt kịch bản — hệ thống tự tách chữ từ giọng đọc + áp Từ điển STT.';

    const refsHtml = STATE.refs.map((r, idx) => `
      <span class="fi-ref-chip">
        <span>📎 ${esc(r.name)}</span>
        <button type="button" data-fi-remove-ref="${idx}" title="Bỏ ảnh mẫu này">✕</button>
      </span>
    `).join('');

    host.innerHTML = `
      <div class="fi-config-grid">
        <div class="subcard-3d fi-block">
          <div class="sw-between" style="margin-bottom:6px;">
            <b>1. Giọng đọc phát hiện được (${(scan.audios || []).length} file)</b>
            <select class="select-3d" id="fiAudioModeSel" style="max-width:210px; font-size:12px;">
              <option value="concat" ${STATE.audioMode === 'concat' ? 'selected' : ''}>Ghép các file đã tick thành 1 video</option>
              <option value="split" ${STATE.audioMode === 'split' ? 'selected' : ''}>Dựng file chính đầu tiên</option>
            </select>
          </div>
          <div class="fi-audio-list">${audiosHtml}</div>
          <div class="fi-voice-add-bar">
            <button type="button" class="btn-3d btn-secondary-3d" style="font-size:12px;" data-fi-act="pick-voice">+ Chọn file Voice / .MOV từ máy…</button>
            ${promoteVideoBar}
          </div>
          <label class="field-label" for="fiScriptOverrideInput" style="margin-top:8px;">Lời kịch bản đối chiếu (tùy chọn)</label>
          <p class="atelier-caption" style="margin:0 0 4px;">${scriptHint}</p>
          <textarea class="input-3d" id="fiScriptOverrideInput" rows="2" placeholder="Dán lời kịch bản gốc nếu muốn đảm bảo chính tả 100% tên riêng…">${esc(nonEmptyScript?.preview || '')}</textarea>
        </div>

        <div class="subcard-3d fi-block">
          <div class="sw-between" style="margin-bottom:6px;">
            <b>2. Lọc ${ms.videos || 0} video + ${ms.images || 0} ảnh (${ms.total_mb || 0} MB)</b>
            ${ms.likely_cached_count ? `<span class="fi-pill is-ok">Tái dùng ~${ms.likely_cached_count} clip đã phân tích</span>` : ''}
          </div>
          <p class="atelier-caption" style="margin:0 0 8px;">
            Gắn 1–3 ảnh mẫu hoặc 1 dòng mô tả để AI tự lọc sạch cảnh không liên quan, bỏ ảnh mờ/rung và giữ lại clip đẹp nhất.
          </p>
          <div class="mode-btn-row" style="flex-wrap:wrap; margin-bottom:6px;">
            <input type="file" id="fiRefFilesInput" accept="image/*,.mov,.mp4" multiple hidden>
            <button type="button" class="btn-3d btn-secondary-3d" data-fi-act="pick-refs">+ Gắn 1–3 ảnh mẫu chuẩn</button>
            <select class="select-3d" id="fiSkuSel" style="flex:1; min-width:170px;">${skuOptionsHtml()}</select>
          </div>
          <div class="fi-refs-wrap">${refsHtml}</div>
          <label class="field-label" for="fiSubjectNoteInput" style="margin-top:6px;">Mô tả nhanh đối tượng chính</label>
          <input class="input-3d" id="fiSubjectNoteInput" placeholder="VD: Vòng thạch anh tóc vàng 12ly + máy đo độ cứng">

          <div class="fi-preset-row" style="margin-top:8px;">
            <span class="field-label" style="margin:0 0 4px; display:block;">3. Phong cách &amp; Ghi chú riêng</span>
            <div class="mode-btn-row" style="flex-wrap:wrap;">
              ${Object.values({
                tiktok_fast: '⚡ Kiến thức TikTok nhanh',
                jewelry_luxury: '💎 Trang sức sang trọng',
                storytelling: '📖 Kể chuyện gần gũi'
              }).length ? ['tiktok_fast', 'jewelry_luxury', 'storytelling'].map(k => {
                const labels = {
                  tiktok_fast: '⚡ Kiến thức TikTok nhanh',
                  jewelry_luxury: '💎 Trang sức sang trọng',
                  storytelling: '📖 Kể chuyện'
                };
                return `<button type="button" class="btn-3d ${STATE.stylePreset === k ? 'btn-primary-3d' : ''}" style="font-size:12px; padding:5px 10px;" data-fi-preset="${k}">${labels[k]}</button>`;
              }).join('') : ''}
            </div>
            <input class="input-3d" id="fiCustomNoteInput" style="margin-top:6px;" placeholder="Ghi chú riêng 1 dòng cho bài này (tùy chọn, VD: Hook 3s đầu dồn dập)…">
          </div>
        </div>
      </div>

      <div class="fi-footer-actions">
        <label class="toggle-pill-3d"><input type="checkbox" id="fiSyncNasChk" checked><span>☁️ Tự đồng bộ các clip sạch lên NAS (chạy nền)</span></label>
        <label class="toggle-pill-3d"><input type="checkbox" id="fiAutoRunChk" ${autoRunChecked ? 'checked' : ''}><span>⏩ Tự dựng thẳng lần sau (bỏ qua Storyboard)</span></label>
        <button type="button" class="btn-3d btn-primary-3d" data-fi-act="analyze" style="margin-left:auto;">🧠 Quét lọc &amp; Xem Storyboard 15 giây →</button>
      </div>
    `;
  }

  function renderStoryboard(host) {
    const sb = STATE.session.storyboard;
    const stats = sb.stats || {};
    const cards = sb.cards || {};
    const beats = sb.beats || [];
    const rejectedShas = (sb.rejected_shas || []).filter(s => !STATE.rescuedShas.has(s));

    const beatRowsHtml = beats.map(b => {
      const ov = STATE.beatOverrides.get(b.beat_index) || {};
      const activeSha = ov.primary_sha || b.primary_sha;
      const activeText = ov.text !== undefined ? ov.text : b.text;
      const card = cards[activeSha] || {};
      const isSuggest = !ov.primary_sha && b.flag === 'suggest_replace';
      const flagClass = isSuggest ? 'is-warn' : 'is-ok';
      const flagText = ov.primary_sha ? '✓ Anh vừa đổi' : b.flag_label;
      const altsHtml = (b.alternatives || []).filter(s => s !== activeSha && cards[s]).map(s => {
        const ac = cards[s];
        return `<button type="button" class="btn-3d fi-alt-btn" data-fi-swap="${b.beat_index}" data-fi-sha="${esc(s)}" title="${esc(ac.scene_summary || ac.original_file_name)}">Đổi: ${esc(ac.original_file_name)}</button>`;
      }).join('');

      return `
        <article class="fi-beat-row ${isSuggest ? 'is-fallback' : ''}">
          <div class="fi-beat-thumb">
            ${card.sheet_url ? `<img src="${esc(card.sheet_url)}" alt="${esc(card.original_file_name || '')}" loading="lazy">` : '<div class="fi-no-thumb">Trống</div>'}
          </div>
          <div class="fi-beat-body">
            <div class="sw-between" style="gap:6px; flex-wrap:wrap; margin-bottom:4px;">
              <span class="mono fi-time-pill">${formatTime(b.start_us)} → ${formatTime(b.end_us)}</span>
              <span class="fi-pill ${flagClass}">${esc(flagText)}</span>
              ${card.media_type === 'image' ? '<span class="fi-pill is-info">🖼 Ảnh + Zoom</span>' : ''}
              ${card.orientation === 'landscape' ? '<span class="fi-pill is-info">↔ Tự căn 9:16</span>' : ''}
            </div>
            <input type="text" class="input-3d fi-beat-text" value="${esc(activeText)}" data-fi-beat-text="${b.beat_index}" aria-label="Sửa phụ đề câu ${b.beat_index + 1}">
            <div class="fi-beat-meta">
              <span><b>${esc(card.original_file_name || '(Chưa có)')}</b> — ${esc(card.scene_summary || '')}</span>
            </div>
            ${altsHtml ? `<div class="fi-beat-alts">${altsHtml}</div>` : ''}
          </div>
        </article>
      `;
    }).join('');

    const rejectedHtml = rejectedShas.slice(0, 36).map(sha => {
      const c = cards[sha];
      if (!c) return '';
      return `
        <div class="fi-rejected-card">
          ${c.sheet_url ? `<img src="${esc(c.sheet_url)}" alt="${esc(c.original_file_name)}" loading="lazy">` : ''}
          <div class="fi-rejected-info">
            <strong title="${esc(c.original_file_name)}">${esc(c.original_file_name)}</strong>
            <small>${esc(c.reject_reason || 'Không liên quan')}</small>
            <button type="button" class="btn-3d" style="padding:2px 8px; font-size:11px; margin-top:4px;" data-fi-rescue="${esc(sha)}">↩ Cứu lại</button>
          </div>
        </div>
      `;
    }).join('');

    host.innerHTML = `
      <div class="fi-sb-header subcard-3d">
        <div style="flex:1; min-width:240px;">
          <strong>🎞️ Storyboard duyệt nhanh 15 giây · ${esc(STATE.session.folder_name)}</strong>
          <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap; margin-top:6px;">
            <input type="text" class="input-3d" id="fiDraftTitleInput" style="flex:1; min-width:210px; padding:4px 8px; font-size:12.5px;" value="${esc(STATE.draftTitle || sb.auto_title || STATE.session.folder_name || '')}" placeholder="Tiêu đề bài (tự tạo từ kịch bản / audio)">
            <span class="fi-pill is-info">${sb.title_source === 'script' ? '📝 Từ kịch bản' : (sb.title_source === 'auto_from_audio' ? '🎙️ Tự tạo sau khi nghe audio' : '📁 Theo thư mục')}</span>
          </div>
          <div class="fi-sb-stats">
            <span class="fi-pill is-ok">Giữ ${stats.kept_count || 0} clip sạch</span>
            ${stats.reused_from_cache ? `<span class="fi-pill is-info">Tái dùng ${stats.reused_from_cache} từ cache</span>` : ''}
            <span class="fi-pill is-warn">Loại ${rejectedShas.length} clip rác/khác sản phẩm</span>
            <span class="fi-pill is-info">Tiết kiệm ~${stats.estimated_mb_saved || 0} MB NAS</span>
          </div>
        </div>
        <div class="mode-btn-row">
          <button type="button" class="btn-3d" data-fi-act="back-to-scan">← Chọn lại</button>
          <button type="button" class="btn-3d btn-primary-3d" data-fi-act="build" ${STATE.busy ? 'disabled' : ''}>${STATE.busy ? '⏳ Đang dựng Draft…' : '🚀 Dựng ngay & Mở Timeline →'}</button>
        </div>
      </div>

      <div class="fi-beats-list">${beatRowsHtml}</div>

      ${rejectedShas.length ? `
        <details class="create-advanced-drawer" style="margin-top:10px;" ${STATE.rejectedOpen ? 'open' : ''}>
          <summary>🗑 Xem ${rejectedShas.length} clip đã lọc bỏ (bấm ↩ Cứu lại nếu cần)</summary>
          <div class="fi-rejected-grid" style="margin-top:8px;">${rejectedHtml}</div>
        </details>
      ` : ''}
    `;
  }

  function startPollSession(sessionId) {
    clearTimeout(STATE.pollTimer);
    const tick = async () => {
      if (window.SunnyUiInspector?.getState?.().previewMode) return;
      try {
        const res = await apiJson(`/api/editor/folder-intake/session?id=${encodeURIComponent(sessionId)}`);
        if (window.SunnyUiInspector?.getState?.().previewMode) return;
        STATE.session = res.session;
        render();
        if (STATE.session.status === 'analyzing') {
          STATE.pollTimer = setTimeout(tick, 900);
        } else if (STATE.session.status === 'ready' && STATE.session.build_result) {
          onBuildFinished(STATE.session.build_result);
        }
      } catch (err) {
        window.showToast?.(`⚠ ${err.message}`);
      }
    };
    tick();
  }

  function startNasSyncPill(jobId) {
    if (!jobId || window.SunnyUiInspector?.getState?.().previewMode) return;
    STATE.nasJobId = jobId;
    clearTimeout(STATE.nasPollTimer);
    let badge = document.getElementById('nasAsyncSyncPill');
    if (!badge) {
      badge = document.createElement('div');
      badge.id = 'nasAsyncSyncPill';
      badge.className = 'fi-nas-pill card-3d';
      document.body.append(badge);
    }
    badge.hidden = false;
    const poll = async () => {
      if (window.SunnyUiInspector?.getState?.().previewMode) return;
      try {
        const res = await apiJson(`/api/editor/folder-intake/nas-sync?id=${encodeURIComponent(jobId)}`);
        if (window.SunnyUiInspector?.getState?.().previewMode) return;
        const job = res.job;
        badge.innerHTML = `<span>${esc(job.phase || 'Đang đồng bộ NAS…')}</span>` +
          (job.status === 'done' || job.status === 'partial' || job.status === 'failed'
            ? `<button type="button" onclick="this.parentElement.hidden=true">✕</button>`
            : '');
        if (job.status === 'queued' || job.status === 'syncing') {
          STATE.nasPollTimer = setTimeout(poll, 1200);
        } else if (job.status === 'done') {
          setTimeout(() => { if (badge) badge.hidden = true; }, 7000);
        }
      } catch {
        STATE.nasPollTimer = setTimeout(poll, 2500);
      }
    };
    poll();
  }

  async function onBuildFinished(res) {
    window.showToast?.(`✓ Đã dựng xong "${res.draft_name}" (${res.beats_count} câu)!`);
    if (res.nas_sync_job_id) startNasSyncPill(res.nas_sync_job_id);
    if (window.SunnyEmbeddedTimeline?.loadFromServer) {
      await window.SunnyEmbeddedTimeline.loadFromServer();
      if (res.draft_key && window.SunnyEmbeddedTimeline.selectDraft) {
        await window.SunnyEmbeddedTimeline.selectDraft(res.draft_key);
      }
    }
    window.SunnyModes?.switchMode?.('timeline');
  }

  window.SunnyFolderIntake = {
    async pickFolder() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const input = document.getElementById('fiFolderPathInput');
      try {
        const res = await apiJson('/api/editor/folder-intake/pick-folder', {
          method: 'POST',
          body: JSON.stringify({ initial: input?.value || '' })
        });
        if (res.folder_path && input) {
          input.value = res.folder_path;
          await this.scanFolder(res.folder_path);
        }
      } catch (err) {
        window.showToast?.(`⚠ ${err.message}`);
      }
    },

    async scanFolder(explicitPath = '') {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const input = document.getElementById('fiFolderPathInput');
      const folderPath = (explicitPath || input?.value || '').trim();
      if (!folderPath) {
        window.showToast?.('Nhập đường dẫn thư mục trước (VD: D:\\Bao\\111926)!');
        return;
      }
      const btn = document.getElementById('fiScanBtn');
      if (btn) { btn.disabled = true; btn.textContent = '⏳ Đang quét…'; }
      try {
        const res = await apiJson('/api/editor/folder-intake/scan', {
          method: 'POST',
          body: JSON.stringify({ folder_path: folderPath, project_root: currentProjectRoot() })
        });
        STATE.scan = res;
        STATE.session = null;
        STATE.sessionId = '';
        STATE.draftTitle = '';
        STATE.beatOverrides.clear();
        STATE.rescuedShas.clear();
        STATE.audioOrder = (res.audios || []).map(a => a.path);
        STATE.selectedAudios = new Set(
          (res.audios || []).filter(a => a.recommended_selected).map(a => a.path)
        );
        const det = document.getElementById('folderIntakeDetails');
        if (det) det.open = true;
        render();
        window.showToast?.(`✓ Quét xong ${res.folder_name}: ${res.audios.length} audio, ${res.media_summary.total_media} B-roll/ảnh.`);
      } catch (err) {
        window.showToast?.(`⚠ ${err.message}`);
      } finally {
        if (btn) { btn.disabled = false; btn.textContent = '🔎 Quét thư mục'; }
      }
    },

    async pickVoiceFiles() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      if (!STATE.scan) return;
      try {
        const res = await apiJson('/api/editor/folder-intake/pick-voice', {
          method: 'POST',
          body: JSON.stringify({ initial: STATE.scan.folder_path || '' })
        });
        if (res.cancelled) return;
        const added = res.items || [];
        added.forEach(item => {
          if (!STATE.scan.audios.some(x => x.path === item.path)) {
            STATE.scan.audios.push(item);
          }
          if (!STATE.audioOrder.includes(item.path)) {
            STATE.audioOrder.push(item.path);
          }
          STATE.selectedAudios.add(item.path);
        });
        if (res.warnings?.length) {
          window.showToast?.(`⚠ ${res.warnings[0]}`);
        } else if (added.length) {
          const hasVid = added.some(x => x.is_video_voice);
          window.showToast?.(`✓ Đã thêm ${added.length} tệp giọng đọc${hasVid ? ' (.MOV/.MP4 tự tách tiếng)' : ''}.`);
        }
        render();
      } catch (err) {
        window.showToast?.(`⚠ ${err.message}`);
      }
    },

    async promoteVideoAsVoice() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const sel = document.getElementById('fiPromoteVideoSel');
      const vpath = (sel?.value || '').trim();
      if (!vpath || !STATE.scan) {
        window.showToast?.('Chọn một file .MOV/.MP4 trong danh sách trước!');
        return;
      }
      try {
        const res = await apiJson('/api/editor/folder-intake/inspect-voice', {
          method: 'POST',
          body: JSON.stringify({ paths: [vpath] })
        });
        const item = (res.items || [])[0];
        if (!item) return;
        if (!STATE.scan.audios.some(x => x.path === item.path)) {
          STATE.scan.audios.push(item);
        }
        if (!STATE.audioOrder.includes(item.path)) {
          STATE.audioOrder.push(item.path);
        }
        STATE.selectedAudios.add(item.path);
        render();
        window.showToast?.(`✓ Đã thêm video ghi âm "${item.name}" — tool sẽ tự tách tiếng & không ghép vào B-roll!`);
      } catch (err) {
        window.showToast?.(`⚠ ${err.message}`);
      }
    },

    async uploadRefs(fileList) {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      const files = Array.from(fileList || []).slice(0, 3);
      for (const file of files) {
        try {
          const buf = await file.arrayBuffer();
          const res = await fetch('/api/editor/folder-intake/upload-ref', {
            method: 'POST',
            headers: { 'X-File-Name': encodeURIComponent(file.name) },
            body: buf
          });
          const data = await res.json();
          if (!res.ok || data.ok === false) throw new Error(data.error || 'Lỗi tải ảnh mẫu');
          STATE.refs.push({ path: data.path, name: data.name });
        } catch (err) {
          window.showToast?.(`⚠ ${err.message}`);
        }
      }
      STATE.refs = STATE.refs.slice(0, 3);
      render();
    },

    async startAnalyze() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      if (!STATE.scan) return;
      const orderedSelected = STATE.audioOrder.filter(p => STATE.selectedAudios.has(p));
      if (!orderedSelected.length) {
        window.showToast?.('Hãy tick chọn ít nhất 1 file audio!');
        return;
      }
      const scriptOverride = document.getElementById('fiScriptOverrideInput')?.value || '';
      const skuId = document.getElementById('fiSkuSel')?.value || '';
      const subjectNote = document.getElementById('fiSubjectNoteInput')?.value || '';
      const customNote = document.getElementById('fiCustomNoteInput')?.value || '';
      const syncNas = document.getElementById('fiSyncNasChk')?.checked !== false;
      const autoRun = Boolean(document.getElementById('fiAutoRunChk')?.checked);

      // Persist auto-run preference if changed
      if (window.STG?.serverData?.preferences && Boolean(window.STG.serverData.preferences.folder_intake_auto_run) !== autoRun) {
        fetch('/api/settings/preferences', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ folder_intake_auto_run: autoRun })
        }).then(r => r.json()).then(d => {
          if (d.preferences && window.STG?.serverData) window.STG.serverData.preferences = d.preferences;
        }).catch(() => {});
      }

      try {
        const res = await apiJson('/api/editor/folder-intake/analyze', {
          method: 'POST',
          body: JSON.stringify({
            folder_path: STATE.scan.folder_path,
            project_root: currentProjectRoot(),
            selected_audios: orderedSelected,
            audio_mode: STATE.audioMode,
            script_override: scriptOverride,
            reference_paths: STATE.refs.map(r => r.path),
            sku_id: skuId,
            subject_note: subjectNote,
            style_preset: STATE.stylePreset,
            custom_note: customNote,
            auto_build: autoRun,
            sync_to_nas: syncNas
          })
        });
        STATE.sessionId = res.session.id;
        STATE.session = res.session;
        STATE.draftTitle = '';
        render();
        startPollSession(STATE.sessionId);
      } catch (err) {
        window.showToast?.(`⚠ ${err.message}`);
      }
    },

    async buildDraft() {
      if (window.SunnyUiInspector?.getState?.().previewMode) {
        window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');
        return;
      }
      if (!STATE.sessionId || STATE.busy) return;
      STATE.busy = true;
      render();
      try {
        const beatOverrides = [];
        STATE.beatOverrides.forEach((ov, idx) => {
          beatOverrides.push({ beat_index: idx, ...ov });
        });
        const res = await apiJson('/api/editor/folder-intake/build', {
          method: 'POST',
          body: JSON.stringify({
            session_id: STATE.sessionId,
            draft_title: (document.getElementById('fiDraftTitleInput')?.value || STATE.draftTitle || '').trim(),
            beat_overrides: beatOverrides,
            rescued_shas: Array.from(STATE.rescuedShas),
            sync_to_nas: Boolean(STATE.session?.sync_to_nas ?? true)
          })
        });
        await onBuildFinished(res);
      } catch (err) {
        window.showToast?.(`⚠ ${err.message}`);
      } finally {
        STATE.busy = false;
        render();
      }
    },

    previewSample(mode = 'scan') {
      const det = document.getElementById('folderIntakeDetails');
      const pathInp = document.getElementById('fiFolderPathInput');
      const existingPill = document.getElementById('nasAsyncSyncPill');
      if (!previewSnapshot) {
        previewSnapshot = {
          scan: STATE.scan ? JSON.parse(JSON.stringify(STATE.scan)) : null,
          sessionId: STATE.sessionId,
          session: STATE.session ? JSON.parse(JSON.stringify(STATE.session)) : null,
          refs: STATE.refs.map(r => ({ ...r })),
          audioOrder: [...STATE.audioOrder],
          selectedAudios: new Set(STATE.selectedAudios),
          audioMode: STATE.audioMode,
          stylePreset: STATE.stylePreset,
          draftTitle: STATE.draftTitle,
          beatOverrides: new Map(STATE.beatOverrides),
          rescuedShas: new Set(STATE.rescuedShas),
          rejectedOpen: STATE.rejectedOpen,
          detailsOpen: det ? det.open : false,
          pathValue: pathInp ? pathInp.value : '',
          pillExisted: !!existingPill,
          pillHidden: existingPill ? existingPill.hidden : true,
          pillHtml: existingPill ? existingPill.innerHTML : ''
        };
      }
      clearTimeout(STATE.pollTimer);
      clearTimeout(STATE.nasPollTimer);
      if (det) det.open = true;
      if (pathInp && !pathInp.value) pathInp.value = 'C:\\Sample\\Preview_Jewelry_Folder';

      const sampleAudios = [
        { path: 'C:\\Sample\\Preview_Jewelry_Folder\\voice_main_v2.wav', name: 'voice_main_v2.wav', duration_s: 18.4, mtime_iso: '2026-12-06 10:15', recommended_selected: true, is_latest_version: true },
        { path: 'C:\\Sample\\Preview_Jewelry_Folder\\voice_main_v1.wav', name: 'voice_main_v1.wav', duration_s: 17.9, mtime_iso: '2026-12-06 09:50', recommended_selected: false, is_latest_version: false, superseded_by: 'voice_main_v2.wav' }
      ];
      STATE.scan = {
        folder_path: 'C:\\Sample\\Preview_Jewelry_Folder',
        folder_name: 'Preview_Jewelry_Folder',
        audios: sampleAudios,
        video_candidates: [{ path: 'C:\\Sample\\Preview_Jewelry_Folder\\clip_closeup_01.mp4', rel_path: 'clip_closeup_01.mp4', size_mb: 24.6 }],
        scripts: [{ name: 'script.txt', is_empty: false, preview: 'Nhẫn kim cương Moissanite 18K tỏa sáng từng góc cạnh dưới ánh studio.' }],
        media_summary: { videos: 6, images: 2, total_media: 8, total_mb: 142.5, likely_cached_count: 3 }
      };
      STATE.audioOrder = sampleAudios.map(a => a.path);
      STATE.selectedAudios = new Set([sampleAudios[0].path]);
      STATE.refs = [{ path: 'ref_01.jpg', name: 'ref_nhan_18k.jpg' }];
      STATE.draftTitle = 'Nhẫn Moissanite 18K (Preview)';

      if (mode === 'scan') {
        STATE.session = null;
        STATE.sessionId = '';
        if (existingPill) existingPill.hidden = true;
        render();
        return true;
      }

      if (mode === 'analyzing') {
        STATE.sessionId = 'preview_fi_analyzing';
        STATE.session = {
          id: 'preview_fi_analyzing',
          status: 'analyzing',
          progress: 58,
          phase: 'Đang đối chiếu 8 B-roll với ảnh mẫu & giọng đọc (Preview)…',
          folder_name: 'Preview_Jewelry_Folder'
        };
        if (existingPill) existingPill.hidden = true;
        render();
        return true;
      }

      STATE.sessionId = 'preview_fi_sb';
      STATE.rejectedOpen = true;
      STATE.session = {
        id: 'preview_fi_sb',
        status: 'ready',
        folder_name: 'Preview_Jewelry_Folder',
        storyboard: {
          auto_title: 'Nhẫn Moissanite 18K · Preview Storyboard',
          title_source: 'script',
          stats: { kept_count: 3, reused_from_cache: 2, estimated_mb_saved: 86 },
          kept_shas: ['prev_sha_1', 'prev_sha_2', 'prev_sha_3'],
          rejected_shas: ['prev_rej_1'],
          cards: {
            prev_sha_1: { original_file_name: 'nhan_closeup_01.mp4', scene_summary: 'Cận cảnh nhẫn xoay 45° ánh sáng ấm', sheet_url: PREVIEW_SVG('Clip 01', '#1a3852'), media_type: 'video', orientation: 'portrait' },
            prev_sha_2: { original_file_name: 'nhan_onhand_02.mp4', scene_summary: 'Đeo trên tay tự nhiên, nét rõ mặt đá', sheet_url: PREVIEW_SVG('Clip 02', '#263f4a'), media_type: 'video', orientation: 'landscape' },
            prev_sha_3: { original_file_name: 'box_macro_03.jpg', scene_summary: 'Ảnh macro hộp nhung sang trọng', sheet_url: PREVIEW_SVG('Ảnh 03', '#3a2d4a'), media_type: 'image', orientation: 'portrait' },
            prev_rej_1: { original_file_name: 'out_focus_blur.mp4', reject_reason: 'Rung/mờ khung hình', sheet_url: PREVIEW_SVG('Đã lọc', '#402229') }
          },
          beats: [
            { beat_index: 0, start_us: 0, end_us: 4200000, primary_sha: 'prev_sha_1', text: 'Nhẫn kim cương Moissanite 18K sáng rực rỡ mọi góc nhìn.', flag: 'ok', flag_label: '✓ Khớp chuẩn 96%', alternatives: ['prev_sha_2'] },
            { beat_index: 1, start_us: 4200000, end_us: 8900000, primary_sha: 'prev_sha_2', text: 'Chế tác tỉ mỉ tôn dáng tay thon gọn tự nhiên.', flag: 'suggest_replace', flag_label: '💡 Gợi ý xem lại góc', alternatives: ['prev_sha_3'] }
          ]
        }
      };
      render();
      let pill = document.getElementById('nasAsyncSyncPill');
      if (!pill) {
        pill = document.createElement('div');
        pill.id = 'nasAsyncSyncPill';
        pill.className = 'fi-nas-pill card-3d';
        document.body.append(pill);
      }
      pill.hidden = false;
      pill.innerHTML = '<span>🔄 Preview đồng bộ NAS nền (2/3 tệp)…</span><button type="button" onclick="this.parentElement.hidden=true">✕</button>';
      return true;
    },

    restoreLiveSnapshot() {
      clearTimeout(STATE.pollTimer);
      clearTimeout(STATE.nasPollTimer);
      if (!previewSnapshot) return;
      const snap = previewSnapshot;
      previewSnapshot = null;
      STATE.scan = snap.scan;
      STATE.sessionId = snap.sessionId;
      STATE.session = snap.session;
      STATE.refs = snap.refs;
      STATE.audioOrder = snap.audioOrder;
      STATE.selectedAudios = snap.selectedAudios;
      STATE.audioMode = snap.audioMode;
      STATE.stylePreset = snap.stylePreset;
      STATE.draftTitle = snap.draftTitle;
      STATE.beatOverrides = snap.beatOverrides;
      STATE.rescuedShas = snap.rescuedShas;
      STATE.rejectedOpen = snap.rejectedOpen;
      const det = document.getElementById('folderIntakeDetails');
      if (det) det.open = snap.detailsOpen;
      const pathInp = document.getElementById('fiFolderPathInput');
      if (pathInp) pathInp.value = snap.pathValue;
      const pill = document.getElementById('nasAsyncSyncPill');
      if (pill) {
        if (!snap.pillExisted) {
          pill.remove();
        } else {
          pill.hidden = snap.pillHidden;
          pill.innerHTML = snap.pillHtml;
        }
      }
      render();
    }
  };

  document.addEventListener('DOMContentLoaded', () => {
    const host = hostEl();
    if (!host) return;
    host.addEventListener('click', ev => {
      const actBtn = ev.target.closest('[data-fi-act]');
      if (actBtn) {
        const act = actBtn.dataset.fiAct;
        if (act === 'pick-refs') document.getElementById('fiRefFilesInput')?.click();
        else if (act === 'pick-voice') window.SunnyFolderIntake.pickVoiceFiles();
        else if (act === 'promote-video-voice') window.SunnyFolderIntake.promoteVideoAsVoice();
        else if (act === 'analyze') window.SunnyFolderIntake.startAnalyze();
        else if (act === 'build') window.SunnyFolderIntake.buildDraft();
        else if (act === 'back-to-scan') {
          STATE.session = null;
          STATE.sessionId = '';
          render();
        }
        return;
      }
      const presetBtn = ev.target.closest('[data-fi-preset]');
      if (presetBtn) {
        STATE.stylePreset = presetBtn.dataset.fiPreset;
        render();
        return;
      }
      const moveBtn = ev.target.closest('[data-fi-move]');
      if (moveBtn) {
        const idx = Number(moveBtn.dataset.fiIdx);
        const delta = Number(moveBtn.dataset.fiMove);
        const nextIdx = idx + delta;
        if (nextIdx >= 0 && nextIdx < STATE.audioOrder.length) {
          const arr = [...STATE.audioOrder];
          const [moved] = arr.splice(idx, 1);
          arr.splice(nextIdx, 0, moved);
          STATE.audioOrder = arr;
          render();
        }
        return;
      }
      const remRef = ev.target.closest('[data-fi-remove-ref]');
      if (remRef) {
        STATE.refs.splice(Number(remRef.dataset.fiRemoveRef), 1);
        render();
        return;
      }
      const swapBtn = ev.target.closest('[data-fi-swap]');
      if (swapBtn) {
        const idx = Number(swapBtn.dataset.fiSwap);
        const sha = swapBtn.dataset.fiSha;
        const cur = STATE.beatOverrides.get(idx) || {};
        STATE.beatOverrides.set(idx, { ...cur, primary_sha: sha });
        render();
        return;
      }
      const rescueBtn = ev.target.closest('[data-fi-rescue]');
      if (rescueBtn) {
        const sha = rescueBtn.dataset.fiRescue;
        STATE.rescuedShas.add(sha);
        if (STATE.session?.storyboard?.kept_shas && !STATE.session.storyboard.kept_shas.includes(sha)) {
          STATE.session.storyboard.kept_shas.push(sha);
          const stats = STATE.session.storyboard.stats;
          if (stats) stats.kept_count = STATE.session.storyboard.kept_shas.length;
        }
        render();
      }
    });

    host.addEventListener('change', ev => {
      if (ev.target.matches('[data-fi-audio]')) {
        const p = ev.target.dataset.fiAudio;
        if (ev.target.checked) STATE.selectedAudios.add(p);
        else STATE.selectedAudios.delete(p);
        render();
      } else if (ev.target.id === 'fiAudioModeSel') {
        STATE.audioMode = ev.target.value;
      } else if (ev.target.id === 'fiRefFilesInput') {
        window.SunnyFolderIntake.uploadRefs(ev.target.files);
      } else if (ev.target.matches('[data-fi-beat-text]')) {
        const idx = Number(ev.target.dataset.fiBeatText);
        const cur = STATE.beatOverrides.get(idx) || {};
        STATE.beatOverrides.set(idx, { ...cur, text: ev.target.value });
      } else if (ev.target.id === 'fiDraftTitleInput') {
        STATE.draftTitle = ev.target.value;
      }
    });
  });
})();
