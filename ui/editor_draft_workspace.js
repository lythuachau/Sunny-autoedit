(() => {
  'use strict';
  const root = document.getElementById('timeline');
  const message = document.getElementById('draft-workspace-message');
  const jobId = location.pathname.split('/').at(-1);
  let player;

  function draftClient(context) {
    let state;
    const listeners = new Set();
    function accept(action,ok,result) {
      if (!ok || !result?.ok) throw Object.assign(new Error(result?.error || 'Chưa xác minh được bản nháp. Kiểm tra lịch sử trước khi thử lại.'),{usage:result?.usage});
      if (action === 'capcut') return result;
      if (!state || state.revision <= result.revision) {
        state = result;
        for (const listener of listeners) listener(state);
      }
      return ['replace','undo'].includes(action) ? result : state;
    }
    async function request(action, change) {
      const endpoint = `/api/editor/draft/${jobId}/${action}`;
      const response = await fetch(change ? endpoint : `${endpoint}?context=${context}`, {
        cache:'no-store', redirect:'error',
        ...(change && {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({context,...change})}),
      });
      return accept(action,response.ok,await response.json());
    }
    return {
      get state() { return state; },
      load:() => request('captions'), save:data => request('captions',data), review:data => request('scenes',data),
      replace:data => request('replace',data), undo:data => request('undo',data),
      prepareCapCut:revision => request('capcut',{revision,open_application:true}),
      async nasRequest(action, revision, key) {
        const disposition = action === 'preview' ? 'server-preview' : 'apply';
        const response = await fetch('/api/editor/handoff/' + disposition, {
          method:'POST',cache:'no-store',redirect:'error',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({job_id:jobId,workspace_context:context,workspace_revision:revision,
            ...(key && {confirmation_key:key})}),
        });
        const result = await response.json();
        if (!response.ok || !result?.ok) throw new Error(result?.error || 'Chưa xác nhận được trạng thái NAS. Kiểm tra lại trước khi gửi.');
        return result;
      },
      async localScope(clip_id) {
        const url = `/api/editor/draft/${jobId}/local-source?${new URLSearchParams({context,clip_id})}`;
        const response = await fetch(url,{cache:'no-store'});
        const result = await response.json();
        if (!response.ok || !result.ok) throw new Error(result.error || 'Chưa lấy được yêu cầu của cảnh.');
        return result;
      },
      replaceLocal(data,file,progress) {
        return new Promise((resolve,reject)=>{
          const url = `/api/editor/draft/${jobId}/local-source?${new URLSearchParams({context,...data,name:file.name})}`;
          const xhr = new XMLHttpRequest();
          xhr.open('POST',url);
          xhr.responseType = 'json';
          xhr.setRequestHeader('Content-Type','application/octet-stream');
          xhr.upload.onprogress = event => progress(event.lengthComputable ? event.loaded / event.total : null);
          xhr.upload.onload = () => progress(1);
          xhr.onload = () => {try { resolve(accept('replace',xhr.status>=200 && xhr.status<300,xhr.response)); } catch(error) { reject(error); }};
          xhr.onerror = () => reject(new Error('Mất kết nối. Nạp lịch sử để kiểm tra kết quả; không tự gửi lại video.'));
          xhr.send(file);
        });
      },
      async sources(q,page) {
        const query = new URLSearchParams({context,q,page});
        const response = await fetch(`/api/editor/draft/${jobId}/sources?${query}`,{cache:'no-store'});
        const result = await response.json();
        if (!response.ok || !result.ok) throw new Error(result.error || 'Chưa đọc được kho video.');
        return result;
      },
      subscribe(listener) { listeners.add(listener); return () => listeners.delete(listener); },
    };
  }

  function usageText(usage) {
    if (!usage) return '';
    const token = n => Number.isInteger(n) ? new Intl.NumberFormat('vi-VN').format(n) : 'chưa có số';
    return ` · ${usage.model} ${usage.effort} · ${usage.calls} lượt / ${usage.images} ảnh · Token: ${token(usage.input_tokens)} vào, ${token(usage.output_tokens)} ra.`;
  }

  function sourcePeek(fields, target, ratio, signal) {
    const endpoint = '/api/editor/sources/preview';
    const query = new URLSearchParams(fields);
    async function read(enqueue) {
      const response = await fetch(enqueue ? endpoint : endpoint+'?'+query, enqueue
        ? {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(fields),signal}
        : {cache:'no-store',signal});
      const result = await response.json();
      if (!response.ok || !result.ok) throw new Error('Preview chưa sẵn sàng.');
      return result;
    }
    let video;
    signal.addEventListener('abort',() => {
      if (!video) return;
      video.removeAttribute('src'); video.load(); video.remove();
    },{once:true});
    return (async () => {
      await new Promise(resolve=>setTimeout(resolve,275));
      if (signal.aborted) return;
      let result = await read(true);
      for (let i=0;i<18 && ['queued','waiting','encoding'].includes(result.status);i++) {
        await new Promise(resolve=>setTimeout(resolve,result.retry_after_ms || 650));
        if (signal.aborted) return;
        result = await read(false);
      }
      if (signal.aborted || result.status !== 'ready') return;
      const url = new URL(result.preview_url,location.origin);
      if (url.origin !== location.origin || url.pathname !== '/api/editor/sources/preview-media') return;
      video = document.createElement('video'); video.muted = true; video.playsInline = true; video.preload = 'auto';
      video.addEventListener('loadedmetadata', () => seek());
      video.addEventListener('seeked', () => { if (!signal.aborted) video.classList.add('is-ready'); });
      video.src = url.href; target.append(video);
    })().catch(()=>{});
    function seek() {
      if (signal.aborted || !video || !Number.isFinite(video.duration) || video.seeking) return;
      const at = Math.max(0,Math.min(Math.max(0,video.duration-.08),video.duration*ratio()));
      if (Math.abs(video.currentTime-at)>.04) video.currentTime = at;
      else if (video.readyState>=2) video.classList.add('is-ready');
    }
  }

  function bindCapCutCopy(client) {
    const button = document.getElementById('draft-capcut-copy');
    const send = document.getElementById('draft-send-nas');
    const detail = document.getElementById('draft-capcut-status');
    const dialog = document.getElementById('draft-nas-confirmation');
    let busy = false;
    let preparedRevision = null;
    let sent = false;
    let preview = null;
    const updateButtons = () => {
      button.disabled = busy || sent || !client.state;
      send.disabled = button.disabled || preparedRevision !== client.state?.revision;
    };
    button.hidden = false;
    send.hidden = false;
    button.disabled = true;
    button.title = 'Tạo bản riêng từ phiên bản đang xem, rồi mở CapCut trên PC';
    client.subscribe(state => {
      updateButtons();
      if (preparedRevision !== null && state.revision !== preparedRevision) {
        detail.hidden = false;
        detail.textContent = 'Có bản nháp mới hơn. Bấm Mở CapCut để chuyển đúng bản đang xem; chưa đồng bộ NAS.';
      }
    });
    button.addEventListener('click',async () => {
      if (button.disabled) return;
      busy = true;
      updateButtons();
      detail.hidden = false;
      detail.textContent = 'Đang chép đúng phiên bản đã lưu vào thư mục CapCut trên PC…';
      try {
        const revision = client.state.revision;
        const result = await client.prepareCapCut(revision);
        preparedRevision = revision;
        const appStatus = result.application_opened ? 'Đã gửi lệnh mở CapCut.' : 'Mở CapCut trên PC bằng shortcut.';
        const copyStatus = result.copy_changed ? 'Bản trên CapCut đã thay đổi, Editor giữ nguyên và không ghi đè.' : 'Đã lưu bản đang xem trên PC.';
        detail.textContent = `${copyStatus} ${appStatus} Chọn ${result.name} trong CapCut. Chưa xuất video hay đồng bộ NAS.`;
      } catch (error) { detail.textContent = error.message; }
      finally { busy = false; updateButtons(); }
    });
    send.addEventListener('click', async () => {
      if (send.disabled || dialog.open || preview) return;
      busy = true;
      updateButtons();
      const revision = preparedRevision;
      detail.hidden = false;
      detail.textContent = 'Đang đối chiếu bản trong CapCut với NAS…';
      try {
        const quote = await client.nasRequest('preview',revision);
        if (revision !== client.state?.revision) throw new Error('Bản nháp đã đổi. Mở CapCut và kiểm tra lại trước khi gửi.');
        document.getElementById('draft-nas-version').textContent = quote.source_label + ' → ' + quote.draft_name;
        preview = {revision,key:quote.confirmation_key};
        dialog.returnValue = '';
        dialog.showModal();
        detail.textContent = 'Đang chờ xác nhận. Chưa ghi NAS.';
      } catch (error) {
        detail.textContent = error.message;
      } finally {
        busy = false;
        updateButtons();
      }
    });
    dialog.addEventListener('close', async () => {
      const pending = preview;
      preview = null;
      if (!pending) return;
      if (dialog.returnValue !== 'send') {
        detail.textContent = 'Đã hủy gửi. Chưa ghi NAS.';
        return;
      }
      if (pending.revision !== client.state?.revision) {
        detail.textContent = 'Bản nháp đã đổi. Chưa ghi NAS; hãy mở lại trong CapCut.';
        return;
      }
      busy = true;
      updateButtons();
      detail.textContent = 'Đang gửi đúng bản đã xác nhận…';
      try {
        const result = await client.nasRequest('apply',pending.revision,pending.key);
        sent = true;
        detail.textContent = result.message + ' Chưa xuất video.';
      } catch (error) {
        detail.textContent = error.message;
      } finally {
        busy = false;
        updateButtons();
      }
    });
  }

  const captionEvents = state => state.history.filter(row => !row.kind || row.kind === 'caption');
  function openCaptionStore(client, model) {
    const api = window.SunnyTimelineCaptions, base = api.baseFor(model);
    let loaded;
    function captionRecord(result) {
      loaded = result;
      const history = captionEvents(result).map((row,index) => ({...row,revision:index+1}));
      const edits = {};
      for (const row of history) {
        if (base.captions.find(clip => clip.clip_id === row.clip_id)?.text === row.text) delete edits[row.clip_id];
        else edits[row.clip_id] = row.text;
      }
      return api.validate({schema:1,namespace:'sunny_caption_draft',key:`${jobId}:${base.manifest_fingerprint}`,
        base,revision:history.length,history,edits},base);
    }
    return {
      load:async () => captionRecord(await client.load()),
      async save(revision,clip_id,text) {
        const latest = client.state;
        const expected = latest && captionEvents(latest).length === revision ? latest : loaded;
        return captionRecord(await client.save({revision:expected.revision,clip_id,text}));
      },
      close() {},
    };
  }

  function scenePanel(client, host, model, actions) {
    host.innerHTML = '<section class="tl-source-picker" aria-label="Duyệt cảnh"><div class="tl-caption-actions"><button type="button" class="tl-open-library">Thêm/Thay B-roll</button><button type="button" class="tl-undo-scene" hidden>Hoàn tác thay</button><button type="button" class="tl-keep-scene">Giữ cảnh</button><button type="button" class="tl-refresh-history">Nạp lịch sử</button></div><p class="tl-video-status" role="status"></p><details><summary>Lịch sử bản nháp</summary><ol class="tl-evidence"></ol></details><dialog class="tl-browse-source"><h2>Thư viện NAS</h2><form class="tl-caption-actions"><input type="search" placeholder="Tên, SKU, màu, biến thể…" aria-label="Tìm video NAS" maxlength="120"><button>Tìm</button><button type="button" class="tl-switch-local">Chọn video từ máy</button></form><p class="tl-catalog-status" role="status"></p><div class="tl-broll-grid"></div><div class="tl-caption-actions"><button type="button" data-page="-1">Trang trước</button><button type="button" data-page="1">Trang sau</button><button type="button" class="tl-replace-submit" disabled>Duyệt &amp; thay</button><button type="button" class="tl-browse-close">Đóng</button></div><p class="tl-video-note">AI kiểm tra câu voice và bố cục trước khi thay.</p></dialog><dialog class="tl-browse-source tl-local-source"><h2>Chọn video từ máy</h2><p class="tl-local-requirements" role="status"></p><label>Video MP4, MOV hoặc WebM · tối đa 512 MB <input type="file" accept=".mp4,.mov,.webm" disabled></label><video playsinline controls preload="metadata" hidden></video><label class="tl-local-confirm"><input type="checkbox" disabled> Tôi xác nhận đoạn video đúng sản phẩm và yêu cầu của cảnh.</label><div class="tl-caption-actions"><button type="button" class="tl-local-submit" disabled>Kiểm tra &amp; thay</button><button type="button" class="tl-local-close">Đóng</button></div><p class="tl-video-note">AI chỉ đọc ảnh mẫu. Tệp video không được ghi lên NAS.</p></dialog></section>';
    const keep = host.querySelector('.tl-keep-scene'), refresh = host.querySelector('.tl-refresh-history');
    const browse = host.querySelector('.tl-open-library'), undo = host.querySelector('.tl-undo-scene');
    const dialog = host.querySelector('dialog'), grid = dialog.querySelector('.tl-broll-grid');
    const local = host.querySelector('.tl-local-source'), localInfo = local.querySelector('.tl-local-requirements');
    const fileInput = local.querySelector('input[type=file]'), localClip = local.querySelector('video');
    const confirmLocal = local.querySelector('input[type=checkbox]'), localSubmit = local.querySelector('.tl-local-submit');
    const catalogStatus = dialog.querySelector('.tl-catalog-status'), choose = dialog.querySelector('.tl-replace-submit');
    const search = dialog.querySelector('input'), previous = dialog.querySelector('[data-page="-1"]'), next = dialog.querySelector('[data-page="1"]');
    const status = host.querySelector('[role=status]'), list = host.querySelector('ol');
    const events = new AbortController();
    let selected, pending = false, disabled = false;
    let pick, page = 0, term = '', searchToken = 0, chosenScene, hover;
    let attestation, localRead = 0, localUrl;
    const stopHover = () => {hover?.abort(); hover = null;};
    const kept = id => client.state?.kept.includes(id) === true;
    model.sceneKept = clip => kept(clip.clip_id);
    const show = (text,error = false) => {
      status.textContent = text;
      status.classList.toggle('is-error',error);
    };
    function controls() {
      const saved = selected && kept(selected.clip_id);
      keep.textContent = saved ? 'Bỏ giữ cảnh' : 'Giữ cảnh';
      keep.disabled = disabled || pending || !client.state || !selected || model.scenes.get(selected.scene_id).placeholder;
      refresh.disabled = disabled || pending;
      browse.disabled = disabled || pending || !client.state || !selected;
      undo.hidden = !selected || !client.state?.can_undo.includes(selected.clip_id);
      undo.disabled = disabled || pending;
    }
    const unsubscribe = client.subscribe(state => {
      const labels = {caption:'Sửa phụ đề',keep:'Giữ cảnh',unkeep:'Bỏ giữ cảnh',replace:'Thay B-roll',undo:'Hoàn tác B-roll'};
      list.replaceChildren(...state.history.slice(-20).reverse().map(row => {
        const item = document.createElement('li');
        const index = Number(row.clip_id.split('_')[1]);
        item.textContent = `#${row.revision} · ${labels[row.kind || 'caption']} ${index}`;
        return item;
      }));
      controls();
      actions.repaint();
    });
    async function run(task, waiting, done) {
      if (disabled || pending) return;
      pending = true; controls(); show(waiting);
      try { await task(); if (!disabled) show(done); }
      catch (error) { if (!disabled) show(error.message,true); }
      finally { pending = false; controls(); }
    }
    const listen = (node,event,fn) => node.addEventListener(event,fn,{signal:events.signal});
    function resetLocal() {
      localRead++; attestation = null; fileInput.value = ''; confirmLocal.checked = false;
      fileInput.disabled = confirmLocal.disabled = localSubmit.disabled = true;
      if (localUrl) {
        localClip.pause(); localClip.removeAttribute('src'); localClip.load(); localClip.hidden = true;
        URL.revokeObjectURL(localUrl); localUrl = null;
      }
    }
    listen(dialog.querySelector('.tl-switch-local'),'click',async () => {
      dialog.close(); resetLocal(); local.showModal();
      localInfo.textContent = 'Đang kiểm tra yêu cầu của cảnh…';
      const token = localRead;
      try {
        const result = await client.localScope(chosenScene.clip_id);
        if (token !== localRead || !local.open) return;
        attestation = result;
        const names = {quality:'Hạng',color:'Màu',condition:'Tình trạng',clarity:'Độ trong',size:'Kích thước'};
        const attrs = Object.entries(result.attributes).map(([key,value])=>`${names[key] || key}: ${value.join(' / ')}`);
        localInfo.textContent = [result.label,...attrs,result.action].filter(Boolean).join(' · ');
        fileInput.disabled = false;
      } catch(error) { if(token===localRead) localInfo.textContent = error.message; }
    });
    listen(fileInput,'change',() => {
      if (localUrl) { URL.revokeObjectURL(localUrl); localUrl = null; }
      const file = fileInput.files[0];
      const valid = !!file && file.size>0 && file.size<=512*1024*1024 && /\.(mp4|mov|webm)$/i.test(file.name);
      localClip.hidden = !valid; confirmLocal.checked = false; confirmLocal.disabled = !valid || !attestation;
      localSubmit.disabled = true;
      if (valid) { localUrl = URL.createObjectURL(file); localClip.src = localUrl; }
      else { localClip.removeAttribute('src'); localClip.load(); }
    });
    listen(confirmLocal,'change',() => { localSubmit.disabled = !confirmLocal.checked || !attestation || confirmLocal.disabled; });
    listen(local.querySelector('.tl-local-close'),'click',() => local.close());
    listen(local,'close',resetLocal);
    listen(localSubmit,'click',() => {
      const file = fileInput.files[0];
      if(!file || !attestation || !confirmLocal.checked || !chosenScene) return;
      const data = {...chosenScene,scope_hash:attestation.fingerprint,confirmed:true,request_id:crypto.randomUUID().replaceAll('-','')};
      local.close();
      changeScene(()=>client.replaceLocal(data,file,ratio=>show(ratio===1 ? 'Đã gửi tệp, đang kiểm tra hình với voice…' : ratio===null ? 'Đang gửi video vào bản thử cục bộ…' : `Đang gửi video vào PC · ${Math.round(ratio*100)}%`)),data.clip_id);
    });
    async function showLibrary() {
      const token = ++searchToken;
      stopHover();
      pick = null; choose.disabled = previous.disabled = next.disabled = true;
      grid.replaceChildren(); catalogStatus.textContent = 'Đang đọc kho…';
      try {
        const result = await client.sources(term,page);
        if (token !== searchToken || !dialog.open) return;
        catalogStatus.textContent = result.total ? `${result.total} video` : 'Không thấy video khớp bộ lọc.';
        previous.disabled = page === 0; next.disabled = !result.has_next;
        for (const row of result.items) {
          const button = document.createElement('button'); button.type = 'button'; button.setAttribute('aria-pressed','false');
          const image = document.createElement('img'); image.loading = 'lazy'; image.src = row.thumbnail; image.alt = '';
          const name = document.createElement('strong'); name.textContent = row.name;
          const label = document.createElement('small'); label.textContent = row.label;
          const thumb = document.createElement('span'); thumb.className = 'tl-broll-thumb';
          thumb.append(image); button.append(thumb,name,label); grid.append(button);
          let ratio = .35;
          const move = event => {
            const area = thumb.getBoundingClientRect();
            ratio = Math.min(.97,Math.max(.03,(event.clientX-area.left)/Math.max(1,area.width)));
            const video = thumb.querySelector('video');
            if (video && !video.seeking && Number.isFinite(video.duration)) {
              const at = Math.min(Math.max(0,video.duration-.08),video.duration*ratio);
              if (Math.abs(video.currentTime-at)>.04) video.currentTime = at;
            }
          };
          listen(thumb,'pointerenter',event=>{
            if (event.pointerType==='touch') return;
            stopHover(); move(event); hover = new AbortController();
            sourcePeek(row.preview_fields,thumb,()=>ratio,hover.signal);
          });
          listen(thumb,'pointermove',move);
          listen(thumb,'pointerleave',stopHover);
          listen(button,'click',() => {
            pick = row; choose.disabled = false;
            for (const child of grid.children) child.setAttribute('aria-pressed',String(child===button));
          });
        }
      } catch(error) { if (token === searchToken) catalogStatus.textContent = error.message; }
    }
    function reloadResult(result, id) {
      const note = (result.message || '') + usageText(result.usage);
      try { sessionStorage.setItem(`sunny.broll.${jobId}`,note); } catch {}
      const url = new URL(location.href); url.hash = id.replace('video_','scene_'); history.replaceState(null,'',url);
      location.reload();
    }
    async function changeScene(task,id) {
      if (disabled || pending) return;
      if (!actions.canChangeVideo()) { show('Lưu hoặc hủy chữ phụ đề đang sửa trước.',true); return; }
      pending = true; actions.pause(); controls(); show('Đang xử lý cảnh…');
      try {
        const result = await task();
        if (result.changed) { reloadResult(result,id); return; }
        show('Giữ cảnh hiện tại. ' + result.message + usageText(result.usage));
      } catch (error) { show(error.message + usageText(error.usage),true); }
      finally { pending = false; controls(); }
    }
    listen(browse,'click',() => {
      if (!selected) return;
      actions.pause();
      chosenScene = {clip_id:selected.clip_id,revision:client.state.revision};
      page = 0; term = search.value.trim(); dialog.showModal(); showLibrary();
    });
    listen(dialog.querySelector('form'),'submit',event=>{event.preventDefault(); term=search.value.trim(); page=0; showLibrary();});
    listen(previous,'click',()=>{if(page>0){page--;showLibrary();}});
    listen(next,'click',()=>{page++;showLibrary();});
    listen(dialog.querySelector('.tl-browse-close'),'click',()=>dialog.close());
    listen(dialog,'close',()=>{searchToken++;stopHover();grid.replaceChildren();});
    listen(choose,'click',() => {
      if (!pick || !chosenScene) return;
      const data = {...chosenScene,source_hash:pick.source_hash,request_id:crypto.randomUUID().replaceAll('-','')};
      dialog.close(); changeScene(()=>client.replace(data),data.clip_id);
    });
    listen(undo,'click',() => {
      const data = {clip_id:selected.clip_id,revision:client.state.revision};
      changeScene(()=>client.undo(data),data.clip_id);
    });
    keep.addEventListener('click',() => {
      if (keep.disabled) return;
      actions.pause();
      const id = selected.clip_id, save = !kept(id);
      run(() => client.review({revision:client.state.revision,clip_id:id,keep:save}),
        'Đang lưu cảnh…',save ? 'Đã giữ cảnh · Chưa duyệt bàn giao.' : 'Đã bỏ giữ cảnh · Lịch sử vẫn còn.');
    },{signal:events.signal});
    refresh.addEventListener('click',() => run(() => client.load(),'Đang nạp lịch sử…','Đã nạp lịch sử bản nháp.'),{signal:events.signal});
    controls();
    return {
      update(us) {
        const clip = model.at('video',Math.min(us,model.durationUs-1));
        if (clip === selected) return;
        selected = clip;
        if (!pending) show(selected && kept(selected.clip_id) ? 'Đã giữ cảnh · Chưa duyệt bàn giao.' : '');
        controls();
      },
      pausePreview() {},
      disable() { disabled = true; controls(); },
      destroy() { disabled = true; searchToken++; stopHover(); resetLocal(); events.abort(); unsubscribe(); controls(); },
    };
  }

  async function open() {
    if (!/^[a-f0-9]{32}$/.test(jobId)) throw new Error('Mã bài dựng không hợp lệ.');
    const response = await fetch(`/api/editor/timeline/jobs/${jobId}`, {cache:'no-store', redirect:'error'});
    const payload = await response.json();
    if (!response.ok || !payload.ok) throw new Error(payload.error || 'Chưa mở được timeline. Draft gốc giữ nguyên.');
    const client = /^[a-f0-9]{64}$/.test(payload.context_fingerprint || '') ? draftClient(payload.context_fingerprint) : null;
    const canEdit = client && payload.manifest.tracks.some(track => track.kind === 'subtitle' && track.clips.length);
    if (client) bindCapCutCopy(client);
    player = window.SunnyTimeline.mount(root, payload, {
      captionStore:canEdit ? model => openCaptionStore(client,model) : null,
      sceneControl:client ? (host,model,actions) => scenePanel(client,host,model,actions) : null,
      initialScene:location.hash.slice(1),
    });
    if (client && !canEdit) await client.load();
    await player.ready;
    const extras = [payload.preview.omits_stickers && 'nhãn dán',payload.preview.omits_voice_filters && 'lọc giọng ghép'].filter(Boolean);
    const fallback = extras.length
      ? `Xem nguồn trên PC này · Xem ${extras.join(' và ')} trong CapCut.`
      : 'Bản dựng trên PC này · Hiệu ứng và xuất video chốt trong CapCut.';
    try {
      const key = `sunny.broll.${jobId}`;
      message.textContent = sessionStorage.getItem(key) || fallback;
      sessionStorage.removeItem(key);
    } catch { message.textContent = fallback; }
  }

  open().catch(error => { message.textContent = error.message; }).finally(() => root.removeAttribute('aria-busy'));
  window.addEventListener('pagehide', () => player?.destroy(), {once:true});
})();
