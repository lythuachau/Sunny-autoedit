(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const swToday = () => {
    if (typeof window.editorToday === 'function') return window.editorToday();
    const parts = Object.fromEntries(new Intl.DateTimeFormat('en', {timeZone:'Asia/Ho_Chi_Minh',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date()).map(p=>[p.type,p.value]));
    return `${parts.year}-${parts.month}-${parts.day}`;
  };
  const swIsPastDate = d => /^\d{4}-\d{2}-\d{2}$/.test(String(d || '')) && String(d) < swToday();
  const clone = value => JSON.parse(JSON.stringify(value));
  const same = (a,b) => JSON.stringify(a) === JSON.stringify(b);
  const unique = values => [...new Set(values.filter(Boolean))];
  const paths = {plus:'M12 5v14M5 12h14',upload:'M12 16V3m-5 5 5-5 5 5M4 16v4h16v-4',folder:'M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z',film:'M4 3h16v18H4zM8 3v18M16 3v18M4 8h4m-4 8h4M16 8h4m-4 8h4',play:'m9 5 11 7-11 7Z',check:'m5 12 4 4L19 6',refresh:'M20 7v5h-5M4 17v-5h5M6 6a8 8 0 0 1 14 4M4 14a8 8 0 0 0 14 4',library:'M3 4h18v16H3zM3 9h18M9 9v11',close:'m6 6 12 12M18 6 6 18',link:'m10 14 4-4M8 16l-2 2a4 4 0 0 1-6-6l5-5a4 4 0 0 1 6 0m2 1 2-2a4 4 0 0 1 6 6l-5 5a4 4 0 0 1-6 0',undo:'M4 10h10a6 6 0 0 1 0 12M4 10l6-6M4 10l6 6',trash:'M3 6h18M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2m2 0v14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V6h12M10 11v6M14 11v6'};
  const icon = name => `<svg class="sw-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[name] || paths.film}"/></svg>`;
  const btn = (label,action,kind='',extra='') => `<button type="button" class="sw-button ${kind}" data-sw="${action}" ${extra}>${label}</button>`;
  const isLocalServerClient = () => (live && typeof live.client_on_server === 'boolean') ? live.client_on_server : ['127.0.0.1', 'localhost', '[::1]'].includes(location.hostname);
  const labels = {color:'Màu sắc',quality:'Hạng',condition:'Tình trạng',size:'Bản vòng',clarity:'Độ trong'};
  const states = {confirmed:'Đã phân loại',catalog_confirmed:'Nhãn từ kho cũ',conflict:'Cần đối soát',missing_file:'Thiếu tệp NAS',inactive_product:'Sản phẩm ngừng dùng'};
  const files = new Map(), urls = new Map();
  let live=null, source=null, draft=null, selected=new Set(), libSelected=new Set(), busy=false, adding=false, status='', statusKind='', progress=0;
  let workspaceFilter='all', search='', libFilter={}, libLimit=24, lastUndo=[], lastRemoved=null, basketExpanded=false;
  let dialogResolve=null, editingRows=[], dialogSegments=[], editingSegment=-1, appliedLabels=null;
  let profileSearch='', profileDetailKey='';
  let nasDrawerOpen=false, nasFilter={search:'',sku:'',limit:24};
  let syncing=false,submitting=false,syncPromise=null,syncMessage='Tự đồng bộ khi mở hồ sơ',syncKind='';
  let previewSnapshot=null;
  const SW_PREVIEW_THUMB=(label,bg)=>'data:image/svg+xml;utf8,'+encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="180" height="320" viewBox="0 0 180 320"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${bg}"/><stop offset="1" stop-color="#091521"/></linearGradient></defs><rect width="180" height="320" rx="10" fill="url(#g)"/><text x="90" y="152" fill="#f7efe0" font-family="sans-serif" font-size="14" font-weight="700" text-anchor="middle">${label}</text><text x="90" y="176" fill="#00c1cd" font-family="sans-serif" font-size="11" text-anchor="middle">NAS B-roll Preview</text></svg>`);
  const sourceLocked=()=>busy||adding||syncing||submitting;
  const dialog=document.createElement('dialog');dialog.className='sw-dialog source-app';dialog.setAttribute('aria-labelledby','swDialogTitle');document.body.append(dialog);

  async function request(action,body=null,query={}) {
    const params=new URLSearchParams({project_root:live.project_root,...query});
    try{
      const response=await fetch('/api/editor/sources/'+action+(body?'':'?'+params),body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({project_root:live.project_root,...body})}:{});
      const data=await response.json();if(!response.ok || data.ok===false)throw new Error(data.error || 'Chưa hoàn tất yêu cầu.');return data;
    }catch(error){
      if(!isSourceNetworkError(error))throw error;
      reportSourceTransfer({phase:action,name:error.name,message:error.message});
      throw new Error('Kết nối bị gián đoạn ở bước '+action+' [S-'+action.toUpperCase()+']. Bản nháp và phần đã nhận vẫn giữ nguyên.');
    }
  }
  function announce(text,kind='',amount=null){status=text;statusKind=kind;if(amount!==null)progress=Math.max(0,Math.min(100,Number(amount)||0));document.querySelectorAll('[data-sw-status]').forEach(e=>{e.textContent=text;e.className='sw-status '+kind;e.hidden=!text;});document.querySelectorAll('.sw-progress').forEach(wrap=>{wrap.hidden=!(progress>0);});document.querySelectorAll('[data-sw-progress]').forEach(e=>{e.style.width=progress+'%';e.dataset.pct=String(Math.round(progress));});window.dispatchEvent(new CustomEvent('sunny:sw-progress',{detail:{progress:Math.round(progress),text:text||'',kind:kind||''}}));}
  class SourceTransferError extends Error {
    constructor(message,retryable=false){super(message);this.retryable=retryable;}
  }
  function isSourceNetworkError(error){
    return error?.name==='TypeError'||error?.name==='NetworkError'||/failed to fetch|networkerror|load failed/i.test(error?.message || '');
  }
  function reportSourceTransfer(event){
    if(typeof window==='undefined')return;
    const data={build:'20261115-transfer-trace',client_origin:location.origin,client_path:location.pathname,browser:navigator.userAgent,import_id:event.import_id ?? draft?.import_id ?? '',...event};
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),3000);
    fetch('/api/editor/sources/diagnostic',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data),signal:controller.signal,cache:'no-store'}).catch(()=>{}).finally(()=>clearTimeout(timer));
  }
  function sourceChunkBytes(part){
    if(typeof FileReader==='undefined')return part.arrayBuffer();
    return new Promise((resolve,reject)=>{
      const reader=new FileReader();let settled=false;
      const finish=(error,value)=>{if(settled)return;settled=true;clearTimeout(timer);reader.onload=reader.onerror=reader.onabort=null;if(error)reject(error);else resolve(value);};
      const timer=setTimeout(()=>{finish(new DOMException('Đọc tệp quá thời gian.','TimeoutError'));reader.abort();},45000);
      reader.onload=()=>finish(null,reader.result);
      reader.onerror=()=>finish(reader.error || new DOMException('Đọc tệp bị gián đoạn.','NotReadableError'));
      reader.onabort=()=>finish(new DOMException('Đọc tệp bị gián đoạn.','AbortError'));
      try{reader.readAsArrayBuffer(part);}catch(error){finish(error);}
    });
  }
  async function sourceTransferRequest(url,options={},timeoutMs=45000){
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),timeoutMs);
    try{
      const response=await fetch(url,{...options,cache:'no-store',redirect:'error',signal:controller.signal});
      let result;
      try{result=await response.json();}
      catch(error){reportSourceTransfer({phase:url.split('?')[0].split('/').pop()+'_response',name:error.name,message:error.message});throw new SourceTransferError('Phản hồi truyền tệp bị gián đoạn.',response.ok||response.status>=500);}
      if(!result||typeof result!=='object')throw new SourceTransferError('Phản hồi truyền tệp chưa hợp lệ.');
      if(!response.ok||result.ok!==true)throw new SourceTransferError(result.error||'Chưa hoàn tất yêu cầu truyền tệp.',[408,409,429,500,502,503,504].includes(response.status));
      return result;
    }catch(error){
      if(error instanceof SourceTransferError)throw error;
      if(controller.signal.aborted||isSourceNetworkError(error)){
        const [path,query]=url.split('?'),params=new URLSearchParams(query || '');
        reportSourceTransfer({phase:path.split('/').pop(),name:error.name,message:error.message,import_id:params.get('import_id') || (typeof draft==='undefined'?'':draft?.import_id) || '',source_hash:params.get('source_hash') || '',offset:Number(params.get('offset') || 0),bytes:options.body?.byteLength || 0});
        throw new SourceTransferError('Kết nối truyền tệp bị gián đoạn.',true);
      }
      throw error;
    }finally{clearTimeout(timer);}
  }
  function sourceImportURL(projectRoot,importId){
    return '/api/editor/sources/import?'+new URLSearchParams({project_root:projectRoot,import_id:importId});
  }
  function verifySourceImport(state,importId){
    if(state.id!==importId||!['prepared','failed','committing','committed'].includes(state.status)||!Array.isArray(state.files))throw new SourceTransferError('Tiến độ không khớp lô đang chuyển. Giữ nguyên tệp và kiểm tra lại hồ sơ.');
    return state;
  }
  async function sourceImportRequest(projectRoot,importId,commit=false,onRetry=()=>{}){
    for(let attempt=0;attempt<4;attempt++){
      try{
        if(commit&&attempt){
          const state=verifySourceImport(await sourceTransferRequest(sourceImportURL(projectRoot,importId)),importId);
          if(['committing','committed'].includes(state.status))return state;
        }
        const result=commit?await sourceTransferRequest('/api/editor/sources/commit',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({project_root:projectRoot,import_id:importId})}):await sourceTransferRequest(sourceImportURL(projectRoot,importId));
        return verifySourceImport(result,importId);
      }catch(error){
        if(!error.retryable)throw error;
        if(attempt===3)throw new Error('Chưa kết nối lại được Editor. Tiến độ đã nhận vẫn giữ trên PC; bấm “Xác nhận & gửi lên NAS” để tiếp tục khi kết nối ổn định.');
        onRetry('Đang kết nối lại Editor · lần '+(attempt+1)+'/3. Giữ nguyên trang.');
        await new Promise(resolve=>setTimeout(resolve,500*2**attempt));
      }
    }
  }
  async function transferSourceFiles(imported,{projectRoot,getFile,fileName,onProgress=()=>{},onRetry=()=>{}}){
    const upload=imported.files.filter(item=>!item.existing).map(item=>({...item}));
    const total=upload.reduce((sum,item)=>sum+item.size_bytes,0);
    const report=(item,index)=>onProgress(upload.reduce((sum,row)=>sum+row.received,0),total,{sha256:item.sha256,index:index+1,count:upload.length});
    if(upload.length && upload.every(item=>item.received>=item.size_bytes)){
      report(upload[upload.length-1],upload.length-1);
      return imported;
    }
    for(let index=0;index<upload.length;index++){
      const item=upload[index],file=getFile(item.sha256);
      let failures=0,reconcile=false;
      while(item.received<item.size_bytes){
        if(!file)throw new Error('Chọn lại tệp trên máy để tiếp tục phần còn thiếu: '+fileName(item.sha256));
        if(file.size!==item.size_bytes)throw new Error('Kích thước tệp đã thay đổi: '+fileName(item.sha256)+'. Giữ tiến độ hiện tại và chọn lại đúng tệp gốc.');
        try{
          if(reconcile){
            const state=verifySourceImport(await sourceTransferRequest(sourceImportURL(projectRoot,imported.id)),imported.id);
            const received=new Map(state.files.map(row=>[row.sha256,row]));
            if(received.size!==state.files.length)throw new SourceTransferError('Tiến độ trả về có video trùng mã. Giữ nguyên lô để kiểm tra.');
            for(const row of upload){
              const current=received.get(row.sha256);
              if(!current||current.size_bytes!==row.size_bytes||!Number.isSafeInteger(current.received)||current.received<row.received||current.received>row.size_bytes)throw new SourceTransferError('Tiến độ video đã thay đổi ngoài dự kiến. Giữ nguyên tệp để kiểm tra.');
              if(row===item&&current.received>row.received)failures=0;
              row.received=current.received;
            }
            imported=state;report(item,index);reconcile=false;
            if(['committing','committed'].includes(state.status))return state;
            if(item.received===item.size_bytes)break;
          }
          const offset=item.received,part=file.slice(offset,Math.min(offset+4*1024*1024,item.size_bytes));
          let bytes;
          try{bytes=await sourceChunkBytes(part);}
          catch(error){
            reportSourceTransfer({phase:'read_file',name:error.name,message:error.message,import_id:imported.id,source_hash:item.sha256,offset,bytes:part.size});
            throw new SourceTransferError('Đọc tệp '+fileName(item.sha256)+' bị gián đoạn [S-READ]. Chọn lại đúng tệp gốc để đọc tiếp; phần đã nhận vẫn giữ nguyên.');
          }
          const query=new URLSearchParams({project_root:projectRoot,import_id:imported.id,source_hash:item.sha256,offset:String(offset)});
          const result=await sourceTransferRequest('/api/editor/sources/chunk?'+query,{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:bytes});
          if(!Number.isSafeInteger(result.received)||result.received!==offset+part.size)throw new SourceTransferError('Số byte xác nhận chưa khớp phần vừa gửi. Giữ nguyên lô để kiểm tra.');
          item.received=result.received;failures=0;report(item,index);
        }catch(error){
          if(!error.retryable)throw error;
          if(++failures>3)throw new Error('Tạm dừng chuyển '+fileName(item.sha256)+'. Phần đã nhận vẫn giữ trên PC; bấm “Xác nhận & gửi lên NAS” để tiếp tục khi kết nối ổn định.');
          reconcile=true;
          onRetry('Kết nối gián đoạn tại video '+(index+1)+'/'+upload.length+' · đang kiểm tra tiến độ và nối tiếp, lần '+failures+'/3. Giữ nguyên trang.');
          await new Promise(resolve=>setTimeout(resolve,500*2**(failures-1)));
        }
      }
    }
    return imported;
  }
  reportSourceTransfer({phase:'loaded'});
  function packet(){return live?.contents?.find(p=>p.content_id===draft?.content_id);}
  function skuName(id){return (source?.products || live?.skus)?.find(s=>s.sku_id===id)?.name || id || 'Chưa chọn sản phẩm';}
  function activeSkuIds(){return new Set((live?.skus || []).map(s=>s.sku_id).filter(Boolean));}
  function inferPrimarySku(rows=draft?.rows || []){
    const active=(live?.skus || []).map(s=>s.sku_id).filter(Boolean);
    if(!active.length)return '';
    const activeSet=new Set(active), counts=new Map();
    for(const row of (rows || [])){
      const sid=row?.metadata?.sku_id;
      if(sid && activeSet.has(sid))counts.set(sid,(counts.get(sid) || 0)+1);
    }
    if(counts.size)return [...counts.entries()].sort((a,b)=>b[1]-a[1])[0][0];
    return active[0];
  }
  function isBasketCommitted(id=draft?.content_id){
    if(!live || !id)return {draftCount:0,committedCount:0,hasUncommitted:false,committed:false,fullySynced:false};
    const localDraft=draft?.content_id===id?draft:storedDraft(id);
    const draftRows=localDraft?.rows || [];
    const remote=sourceSnapshot(live,id);
    const committedCount=remote.source_hashes.length;
    const draftHashes=draftRows.map(r=>r.sha256);
    const committed=committedCount>0 && same(draftHashes,remote.source_hashes) && (!draftRows.length || !draftRows.some(r=>!r.existing));
    const hasMetaOrSkuChanges=!!localDraft && ((remote.primary_sku_id && localDraft.primary_sku_id && localDraft.primary_sku_id!==remote.primary_sku_id) || draftRows.some(r=>!r.existing || (r.original && !same(r.metadata,r.original))));
    return {draftCount:draftRows.length,committedCount,hasUncommitted:draftRows.length>0 && !committed,committed,fullySynced:committed && !hasMetaOrSkuChanges};
  }
  function termName(id){return source?.terms?.find(t=>t.id===id)?.name || id;}
  function emptyMeta(sku=''){return {variant_ids:[],attributes:{},actions:[],sku_id:sku,segments:[],note:''};}
  function normalizeMeta(meta){
    if(!meta)return meta;const next=clone(meta),array=v=>Array.isArray(v)?v:v?[v]:[];
    const labels=m=>{m.variant_ids=array(m.variant_ids);m.actions=array(m.actions);m.attributes=Object.fromEntries(Object.entries(m.attributes || {}).map(([k,v])=>[k,array(v)]));};
    labels(next);next.segments ||= [];next.segments.forEach(labels);return next;
  }
  function key(id=draft?.content_id){return 'sunny.source.draft.v2:'+live.project_root+':'+id;}
  function storedDraft(id){try{const saved=JSON.parse(localStorage.getItem(key(id)) || 'null');return saved?.content_id===id&&Array.isArray(saved.rows)?saved:null;}catch{return null;}}
  function activeProfileKey(){return 'sunny.profile.active:'+live.project_root+':'+live.production_date;}
  function pauseProfileAudio(){document.querySelectorAll('#sourceProfileDetail audio').forEach(audio=>audio.pause());}
  function persist(){if(!draft)return true;try{const saved={...draft,rows:draft.rows.map(row=>({...row,thumbnail_url:row.thumbnail_url?.startsWith('data:')?'':row.thumbnail_url}))};localStorage.setItem(key(),JSON.stringify(saved));return true;}catch{announce('Bộ nhớ nháp đã đầy. Giữ trang mở cho đến khi gửi xong.','error');return false;}}
  function changed(){draft.import_id=null;persist();}
  function serverRow(item){return {sha256:item.sha256,file_name:item.file_name,size_bytes:item.size_bytes,duration_us:item.duration_us,existing:true,revision:item.revision,state:item.state,metadata:normalizeMeta(item.metadata),original:normalizeMeta(item.metadata),classified:['confirmed','catalog_confirmed'].includes(item.state),thumbnail_url:item.thumbnail_url,preview_gif_url:item.preview_gif_url || '',media_url:item.media_url,affected_contents:item.affected_contents || []};}
  function sourceSnapshot(state,id){
    const intent=state.product_scope?.intents?.[id], link=state.source_workspace.links?.[id];
    const hash=state.contents.find(item=>item.content_id===id)?.script_hash;
    const hashes=link ? (link.script_hash===hash ? link.source_hashes : []) : (intent?.record?.script_hash===hash ? intent.record?.intent?.source_hashes : []);
    return {primary_sku_id:intent?.record?.intent?.primary_sku_id || '',source_hashes:hashes || [],intent_revision:intent?.revision || 0,links_revision:link?.revision || 0};
  }
  function sourcePayload(value){return {script_hash:value.script_hash,primary_sku_id:value.primary_sku_id,expected_intent_revision:value.expected_intent_revision,expected_links_revision:value.expected_links_revision,rows:value.rows.map(row=>({sha256:row.sha256,revision:row.revision,existing:row.existing,metadata:row.metadata}))};}
  function sourceMetadataSummary(meta){
    const describe=value=>[...(value.variant_ids || []).map(termName),...Object.entries(value.attributes || {}).map(([key,values])=>(labels[key] || key)+': '+values.join(', ')),value.actions?.length?'Hành động: '+value.actions.join(', '):''].filter(Boolean).join(' · ');
    return [skuName(meta.sku_id),describe(meta),meta.note?'Ghi chú: '+meta.note:'',...(meta.segments || []).map(segment=>(segment.start_us/1e6).toFixed(2)+'–'+(segment.end_us/1e6).toFixed(2)+'s: '+describe(segment))].filter(Boolean).join('\n');
  }
  function planSourceSync(local,state,decisions={}){
    const next=clone(local),remote=sourceSnapshot(state,local.content_id),base=local.sync_base,conflicts=[],stock=new Map(state.source_workspace.items.map(item=>[item.sha256,item])),localRows=new Map(local.rows.map(row=>[row.sha256,row]));
    function choose(key,title,left,right,describe){
      if(same(left,right))return left;
      if(decisions[key])return decisions[key]==='local'?left:right;
      conflicts.push({key,title,local:describe(left),remote:describe(right)});return left;
    }
    const originalSku=base.primary_sku_id,leftSku=local.primary_sku_id,rightSku=remote.primary_sku_id;
    next.primary_sku_id=originalSku===null||(!same(leftSku,originalSku)&&!same(rightSku,originalSku))?choose('primary_sku_id','Sản phẩm chính của bài',leftSku,rightSku,skuName):same(leftSku,originalSku)?rightSku:leftSku;
    let hashes=local.rows.map(row=>row.sha256);
    if(base.source_hashes===null){
      const incoming=unique([...remote.source_hashes,...local.rows.filter(row=>!row.existing).map(row=>row.sha256)]);
      hashes=choose('basket','Giỏ nguồn đã đổi; bản nháp cũ chưa có mốc đối chiếu',hashes,incoming,items=>items.length+' video · '+items.map(sha=>localRows.get(sha)?.file_name || stock.get(sha)?.file_name || sha.slice(0,8)).join(', '));
    }else{
      const original=new Set(base.source_hashes),current=new Set(remote.source_hashes),removed=new Set(local.removed_hashes || []);
      hashes=hashes.filter(sha=>{
        if(!original.has(sha)||current.has(sha))return true;
        const row=localRows.get(sha);return !same(row.metadata,row.original)?choose('membership:'+sha,'Video đã được gỡ khỏi bài ở máy khác: '+row.file_name,true,false,value=>value?'Giữ video trong giỏ':'Gỡ khỏi giỏ, giữ tệp trong kho'):false;
      });
      remote.source_hashes.filter(sha=>!original.has(sha)&&!removed.has(sha)&&!hashes.includes(sha)).forEach(sha=>hashes.push(sha));
    }
    next.rows=hashes.map(sha=>{
      const row=localRows.get(sha),item=stock.get(sha);if(!item)return row;
      const fresh=serverRow(item);if(!row)return fresh;
      const dirty=row.existing?!same(row.metadata,row.original):row.classified;
      const remoteChanged=!row.existing||!same(fresh.metadata,row.original);
      if(!dirty)return fresh;
      const metadata=remoteChanged?choose('metadata:'+sha,'Nhãn video: '+row.file_name,row.metadata,fresh.metadata,sourceMetadataSummary):row.metadata;
      return {...fresh,metadata:clone(metadata),classified:same(metadata,fresh.metadata)?fresh.classified:row.classified};
    }).filter(Boolean);
    next.removed_hashes=(local.removed_hashes || []).filter(sha=>!hashes.includes(sha));
    next.expected_intent_revision=remote.intent_revision;next.expected_links_revision=remote.links_revision;next.sync_base=remote;
    next.script_hash=state.contents.find(p=>p.content_id===local.content_id)?.script_hash || local.script_hash;
    const changed=!same(sourcePayload(local),sourcePayload(next));if(changed)next.import_id=null;
    return {draft:next,conflicts,changed};
  }
  function loadDraft(id){
    selected.clear();workspaceFilter='all';search='';
    const saved=storedDraft(id);
    const p=live.contents.find(p=>p.content_id===id),remote=sourceSnapshot(live,id);
    draft=saved && saved.content_id===id?saved:{content_id:id,script_hash:p?.script_hash || '',primary_sku_id:remote.primary_sku_id,rows:remote.source_hashes.map(h=>source.items.find(i=>i.sha256===h)).filter(Boolean).map(serverRow),import_id:null};
    draft.rows.forEach(row=>{row.metadata=normalizeMeta(row.metadata);row.original=normalizeMeta(row.original);});
    draft.expected_intent_revision ??= remote.intent_revision;draft.expected_links_revision ??= remote.links_revision;
    if(!draft.sync_base){draft.sync_base={...remote,primary_sku_id:draft.expected_intent_revision===remote.intent_revision?remote.primary_sku_id:null,source_hashes:draft.expected_links_revision===remote.links_revision?remote.source_hashes:null};}
  }
  function mount(){
    // #sourceLibraryRoot is hosted directly inside #sourceLibraryDialog
  }
  function renderProfiles(){
    const list=$('realNasContentsContainer');if(!list || !live)return;
    const contents=live.contents || [],query=profileSearch.trim().toLocaleLowerCase('vi');
    const rows=contents.filter(p=>(p.title+' '+p.audio_name+' '+p.script_preview).toLocaleLowerCase('vi').includes(query));
    const badgeEl=$('realContentsBadge');if(badgeEl)badgeEl.textContent=contents.length+' bài';
    list.innerHTML=rows.map((p,index)=>{const saved=p.content_id===draft?.content_id?draft:storedDraft(p.content_id),links=source.links?.[p.content_id],count=saved?.rows.length ?? links?.source_hashes?.length ?? 0,active=p.content_id===draft?.content_id,hasAudio=p.has_audio!==false;
      return `<button type="button" id="sw-profile-${esc(p.content_id)}" class="atelier-pixel-card sw-profile-row ${active?'is-active':''}" data-sw="choose-profile" data-cid="${esc(p.content_id)}" aria-pressed="${active}" ${sourceLocked()?'disabled':''}><span class="sw-profile-row-top"><span>HỒ SƠ ${String(contents.indexOf(p)+1).padStart(2,'0')}</span><span class="sw-profile-audio ${hasAudio?'':'pending'}">${hasAudio?'Có audio':'Chờ audio'}</span></span><strong>${esc(p.title || p.audio_name || 'Kịch bản '+(index+1))}</strong><span class="sw-profile-excerpt">${esc(p.script_preview || 'Chưa có nội dung kịch bản.')}</span><span class="sw-profile-row-bottom"><span>${count} video trong giỏ</span><span>${hasAudio?(Number(p.duration_us || 0)/1e6).toFixed(1)+' giây':'Chờ bổ sung'}</span></span></button>`;
    }).join('') || `<div class="sw-profile-empty">${contents.length?'Không có hồ sơ khớp từ khóa.':'Chưa có hồ sơ trong ngày. Thêm kịch bản ở Content hoặc chọn ngày cũ.'}</div>`;
    const countEl=$('swProfileCount');if(countEl)countEl.textContent=rows.length+'/'+contents.length+' hồ sơ · '+contents.filter(p=>p.has_audio!==false).length+' có audio';
  }
  function renderProfileDetail(){
    const root=$('sourceProfileDetail');if(!root)return;
    pauseProfileAudio();
    root.innerHTML='';
    root.hidden=true;
    profileDetailKey='';
  }
  function showWorkspace(){const libDlg=$('sourceLibraryDialog');if(libDlg?.open)libDlg.close();window.SunnyModes?.switchMode?.('create');$('sourceWorkspaceRoot')?.scrollIntoView({block:'nearest',behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'instant':'smooth'});}
  async function openContent(id){
    if(window.SunnyUiInspector?.getState?.().previewMode){return;}
    if(!live?.contents.some(p=>p.content_id===id))return;
    if(sourceLocked()){announce('Đang xử lý nguồn của bài hiện tại; chờ hoàn tất trước khi đổi bài.','error');return;}
    if(draft?.content_id!==id){if(!persist())return;pauseProfileAudio();loadDraft(id);basketExpanded=false;status='';statusKind='';progress=0;}
    try{sessionStorage.setItem(activeProfileKey(),id);}catch{}
    renderWorkspace();
    await syncSources();
  }
  function skuOptions(value='',blank=true){return (blank?'<option value="">Chọn một sản phẩm</option>':'')+(live.skus || []).map(s=>`<option value="${esc(s.sku_id)}" ${s.sku_id===value?'selected':''}>${esc(s.name)} · ${esc(s.sku_id)}</option>`).join('');}
  function picker(title,options,chosen,type,group=''){
    return `<details class="sw-picker" name="sw-label-picker"><summary>${esc(title)}${chosen.length?' · '+chosen.length:''}</summary><div class="sw-picker-body">${options.length?options.map(o=>{const value=type==='variant'?o.id:o.name;return `<label><input type="checkbox" data-label-type="${type}" data-label-group="${esc(group)}" value="${esc(value)}" ${chosen.includes(value)?'checked':''}>${esc(o.name)}</label>`;}).join(''):'<p>Chưa có lựa chọn. Thêm nhãn phía trên.</p>'}</div></details>`;
  }
  function labelFields(meta,id){
    const active=source.terms.filter(t=>t.active),groups={};active.filter(t=>t.kind==='attribute'&&t.group!=='quality').forEach(t=>{(groups[t.group] ||= []).push(t);});
    Object.entries(meta.attributes || {}).filter(([group])=>group!=='quality').forEach(([group,choices])=>{(groups[group] ||= []);choices.forEach(name=>{if(!groups[group].some(t=>t.name===name))groups[group].push({name});});});
    const variants=active.filter(t=>t.kind==='variant' && t.sku_id===meta.sku_id);(meta.variant_ids || []).forEach(id=>{if(!variants.some(t=>t.id===id))variants.push({id,name:termName(id)});});
    const actions=active.filter(t=>t.kind==='action');(meta.actions || []).forEach(name=>{if(!actions.some(t=>t.name===name))actions.push({name});});
    return `<div class="sw-labels" id="${id}" data-legacy-quality="${esc(JSON.stringify(meta.attributes?.quality || []))}"><label class="sw-field"><select data-label-sku aria-label="Sản phẩm duy nhất của video">${skuOptions(meta.sku_id)}</select></label>${picker('Biến thể',variants,meta.variant_ids || [],'variant')}${Object.entries(groups).map(([k,v])=>picker(labels[k] || k,v,meta.attributes?.[k] || [],'attribute',k)).join('')}${picker('Hành động',actions,meta.actions || [],'action')}</div>`;
  }
  function readLabels(container){
    const meta=emptyMeta(container.querySelector('[data-label-sku]').value);
    const quality=JSON.parse(container.dataset.legacyQuality || '[]');if(quality.length)meta.attributes.quality=quality;
    container.querySelectorAll('[data-label-type]:checked').forEach(e=>{if(e.dataset.labelType==='variant')meta.variant_ids.push(e.value);else if(e.dataset.labelType==='action')meta.actions.push(e.value);else(meta.attributes[e.dataset.labelGroup] ||= []).push(e.value);});return meta;
  }
  function preserveLegacyQuality(attributes,previous){const next=clone(attributes || {});delete next.quality;if(previous?.quality?.length)next.quality=clone(previous.quality);return next;}
  function tagged(meta){return [meta.sku_id?skuName(meta.sku_id):'Chưa phân loại',...(meta.variant_ids || []).map(termName),...Object.values(meta.attributes || {}).flat(),...(meta.actions || [])].filter(Boolean);}
  function rowState(row){return !row.classified?'Chưa phân loại':row.existing?(same(row.metadata,row.original)?'Đã có · dùng lại':'Đã sửa nhãn · chờ xác nhận'):'Mới · đã phân loại';}
  function cards(rows,library=false){
    const selection=library?libSelected:selected;
    return rows.map(row=>{
      const url=urls.get(row.sha256),image=row.thumbnail_url;
      const selectButton=`<button type="button" class="sw-card-select" data-sw="${library?'select-library':'select-source'}" data-sha="${row.sha256}" data-library="${library}" aria-label="Chọn ${esc(row.file_name)}" aria-pressed="${selection.has(row.sha256)}" ${!library&&(sourceLocked())?'disabled':''}></button>`;
      const mediaActions=`<span class="sw-selection-mark" aria-hidden="true">${icon('check')}</span><span class="sw-drag-grip" draggable="true" data-drag-handle="1" data-sha="${row.sha256}" title="Kéo video vào Timeline" style="position:absolute;top:6px;right:6px;z-index:4;padding:2px 6px;border-radius:6px;background:rgba(9,16,26,0.72);color:#e7ca96;font-size:11px;cursor:grab;user-select:none;">⋮⋮</span><span class="sw-quick-state" hidden></span>`;
      return `<article class="sw-card ${selection.has(row.sha256)?'selected':''}" draggable="false" data-sha="${row.sha256}" data-gif-url="${esc(row.preview_gif_url || '')}" data-library="${library}">${selectButton}<div class="sw-thumb">${image?`<img loading="lazy" draggable="false" src="${esc(image)}" alt="Khung hình ${esc(row.file_name)}" onerror="this.hidden=true">`:`<span class="sw-thumb-fallback">${icon('film')}<span>${url?'VIDEO TRÊN MÁY':'VIDEO'}</span></span>`}${mediaActions}<span class="sw-duration">${row.duration_us?(row.duration_us/1e6).toFixed(1)+'s':'Chờ kiểm tra'}</span></div><div class="sw-card-copy"><span class="sw-badge ${!row.classified?'warn':row.existing?'':'new'}">${esc(library?(states[row.state] || row.state):rowState(row))}</span><h4 title="${esc(row.file_name)}">${esc(row.file_name)}</h4><div class="sw-tags">${tagged(row.metadata).slice(0,5).map(t=>`<span class="sw-tag">${esc(t)}</span>`).join('')}${row.metadata.segments?.length?`<span class="sw-tag">${row.metadata.segments.length} đoạn đã gán</span>`:''}</div><div class="sw-card-foot"><button type="button" data-sw="edit" data-sha="${row.sha256}" data-library="${library}">Phân loại / đoạn</button>${library?`<button type="button" data-sw="add-library-one" data-sha="${row.sha256}">+ Vào bài</button>`:`<button type="button" data-sw="remove" data-sha="${row.sha256}" aria-label="Gỡ ${esc(row.file_name)} khỏi giỏ bài">Gỡ khỏi bài</button>`}</div></div></article>`;
    }).join('');
  }
  function visibleRows(){return (draft?.rows || []).filter(r=>(workspaceFilter==='all' || workspaceFilter==='new'&&!r.existing || workspaceFilter==='existing'&&r.existing || workspaceFilter==='pending'&&!r.classified) && (!search || (r.file_name+' '+tagged(r.metadata).join(' ')).toLocaleLowerCase('vi').includes(search.toLocaleLowerCase('vi'))));}
  function renderBasketExpandBar(totalCount){
    const bar=$('swBasketExpandBar');
    if(!bar)return;
    if(totalCount<=8){bar.hidden=true;bar.innerHTML='';return;}
    bar.hidden=false;
    bar.innerHTML=`<button type="button" class="sw-button" data-sw="toggle-basket-expand">${basketExpanded?'▲ Thu gọn bớt video':`▼ Xem tất cả ${totalCount} video (đang hiện 8/${totalCount})`}</button>`;
  }
  function removeRowsFromBasket(hashes){
    if(window.SunnyUiInspector?.getState?.().previewMode){window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');return;}
    if(!draft || sourceLocked())return;
    const removeSet=new Set((hashes || []).filter(Boolean));
    if(!removeSet.size)return;
    const removedRows=draft.rows.filter(r=>removeSet.has(r.sha256));
    if(!removedRows.length)return;
    lastRemoved={content_id:draft.content_id,rows:clone(removedRows)};
    draft.rows=draft.rows.filter(r=>!removeSet.has(r.sha256));
    draft.removed_hashes=unique([...(draft.removed_hashes || []),...removedRows.map(r=>r.sha256)]);
    removedRows.forEach(r=>selected.delete(r.sha256));
    changed();
    window.SunnyModes?.syncBasketHashes?.(draft.content_id,draft.rows.map(r=>r.sha256));
    renderWorkspace();
    const msg=`Đã gỡ ${removedRows.length} video khỏi giỏ bài (tệp gốc trên máy/kho vẫn giữ nguyên · có thể bấm Khôi phục vừa gỡ nếu nhầm).`;
    announce(msg,'success');
    window.showToast?.('🗑 '+msg);
  }
  function restoreLastRemoved(){
    if(window.SunnyUiInspector?.getState?.().previewMode){window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');return;}
    if(!draft || sourceLocked() || !lastRemoved || lastRemoved.content_id!==draft.content_id || !lastRemoved.rows?.length)return;
    const existingSet=new Set(draft.rows.map(r=>r.sha256));
    const toRestore=lastRemoved.rows.filter(r=>!existingSet.has(r.sha256));
    const restoredHashes=toRestore.map(r=>r.sha256);
    draft.rows.push(...clone(toRestore));
    draft.removed_hashes=(draft.removed_hashes || []).filter(sha=>!restoredHashes.includes(sha));
    restoredHashes.forEach(sha=>selected.add(sha));
    lastRemoved=null;
    if(toRestore.length){
      changed();
      window.SunnyModes?.syncBasketHashes?.(draft.content_id,draft.rows.map(r=>r.sha256));
    }
    renderWorkspace();
    const msg=`Đã khôi phục ${toRestore.length} video vừa gỡ vào lại giỏ bài.`;
    announce(msg,'success');
    window.showToast?.('✓ '+msg);
  }
  function filteredNasItems(){
    if(!source?.items)return [];
    const terms=librarySearchKey(nasFilter.search).split(' ').filter(Boolean);
    return source.items.filter(row=>{
      const meta=row.metadata || {}, segments=meta.segments || [];
      if(nasFilter.sku && meta.sku_id!==nasFilter.sku)return false;
      if(!terms.length)return true;
      const segTags=segments.flatMap(s=>[...(s.variant_ids||[]).map(termName),...Object.values(s.attributes||{}).flat(),...(s.actions||[])]);
      const hay=librarySearchKey([row.file_name,meta.sku_id,...tagged(meta),...segTags].join(' '));
      return terms.every(t=>hay.includes(t));
    });
  }
  function renderNasGridOnly(){
    const grid=$('swNasGrid'), moreWrap=$('swNasMoreWrap'), metaEl=$('swNasMeta');
    if(!grid || !source)return;
    const prevTop=grid.scrollTop;
    const all=filteredNasItems(), shown=all.slice(0, nasFilter.limit);
    const inBasket=new Set((draft?.rows || []).map(r=>r.sha256));
    grid.innerHTML=shown.length ? shown.map(item=>{
      const added=inBasket.has(item.sha256);
      const tags=tagged(item.metadata || {}).slice(0,2);
      const dur=item.duration_us ? (item.duration_us/1e6).toFixed(1)+'s' : '—';
      const img=item.thumbnail_url || '';
      return `<article class="sw-mini-card ${added?'is-added':''}" data-sha="${esc(item.sha256)}" data-gif-url="${esc(item.preview_gif_url || '')}" data-library="true">
        <div class="sw-thumb sw-mini-thumb">
          ${img?`<img loading="lazy" draggable="false" src="${esc(img)}" alt="${esc(item.file_name)}" onerror="this.hidden=true">`:`<span class="sw-thumb-fallback">${icon('film')}</span>`}
          <span class="sw-quick-state" hidden></span>
          <span class="sw-duration">${esc(dur)}</span>
        </div>
        <div class="sw-mini-copy">
          <h4 title="${esc(item.file_name)}">${esc(item.file_name)}</h4>
          <div class="sw-mini-meta">${tags.map(t=>`<span class="sw-tag">${esc(t)}</span>`).join('')}</div>
          ${added
            ? `<button type="button" class="sw-mini-btn is-added" data-sw="nas-remove" data-sha="${esc(item.sha256)}" ${sourceLocked()?'disabled':''}>✓ Đã thêm · Bỏ</button>`
            : `<button type="button" class="sw-mini-btn is-add" data-sw="nas-add" data-sha="${esc(item.sha256)}" ${sourceLocked()?'disabled':''}>+ Thêm</button>`}
        </div>
      </article>`;
    }).join('') : `<div class="sw-empty-line">Không tìm thấy video phù hợp trên NAS.</div>`;
    grid.scrollTop=prevTop;
    if(metaEl)metaEl.textContent=`${all.length} video`;
    if(moreWrap){
      if(all.length>nasFilter.limit){moreWrap.hidden=false;moreWrap.innerHTML=btn(`Xem thêm (${all.length-nasFilter.limit} video)`,'nas-more','');}
      else{moreWrap.hidden=true;moreWrap.innerHTML='';}
    }
  }
  function renderNasDrawer(){
    const drawer=$('swNasDrawer'), btnNas=$('swToggleNasBtn');
    if(btnNas)btnNas.classList.toggle('is-active', !!nasDrawerOpen);
    if(!drawer)return;
    drawer.hidden=!nasDrawerOpen;
    if(!nasDrawerOpen){drawer.innerHTML='';return;}
    drawer.innerHTML=`<div class="sw-nas-head">
        <strong>🗄️ Video trên NAS</strong>
        <div class="sw-nas-filters">
          <input type="search" id="swNasSearch" value="${esc(nasFilter.search)}" placeholder="🔎 Tìm video trên NAS…" aria-label="Tìm video trên NAS">
          <select id="swNasSku" aria-label="Lọc theo sản phẩm (SKU)"><option value="">Tất cả SKU</option>${skuOptions(nasFilter.sku,false)}</select>
          <span class="sw-small" id="swNasMeta"></span>
          ${btn(icon('close')+' Đóng','toggle-nas-drawer','')}
        </div>
      </div>
      <div class="sw-nas-grid" id="swNasGrid"></div>
      <div id="swNasMoreWrap" class="sw-basket-expand-bar" hidden></div>`;
    renderNasGridOnly();
  }
  function addSingleNasToBasket(sha){
    if(!draft || sourceLocked())return;
    const item=source?.items?.find(i=>i.sha256===sha);
    if(!item || draft.rows.some(r=>r.sha256===sha))return;
    if(draft.rows.length>=500)throw new Error('Mỗi giỏ tối đa 500 video.');
    draft.rows.push(serverRow(item));
    if(!draft.primary_sku_id && item.metadata?.sku_id && activeSkuIds().has(item.metadata.sku_id)){
      draft.primary_sku_id=item.metadata.sku_id;
    }
    draft.removed_hashes=(draft.removed_hashes || []).filter(h=>h!==sha);
    changed();
    window.SunnyModes?.syncBasketHashes?.(draft.content_id, draft.rows.map(r=>r.sha256));
    renderGrid();
    renderNasGridOnly();
    announce(`✓ Đã thêm "${item.file_name}" từ NAS.`,'success');
  }
  function updateBasketSummaryAndFooter(){
    const root=$('sourceWorkspaceRoot');
    if(root && draft){
      const countEl=root.querySelector('[data-sw-selected]');
      if(countEl)countEl.textContent=draft.rows.length ? `${draft.rows.length} video${selected.size?' · '+selected.size+' đang chọn':''}` : '0 video';
      const selBar=root.querySelector('.sw-selection');
      const canRestoreRemoved=!!(lastRemoved && lastRemoved.content_id===draft.content_id && lastRemoved.rows?.length);
      if(selBar)selBar.hidden=!(draft.rows.length || canRestoreRemoved);
      const uBar=$('swUnifiedBar');
      if(uBar)uBar.hidden=!(draft.rows.length || canRestoreRemoved);
      const bulk=$('swBulkDrawer');
      if(bulk){
        bulk.hidden=!draft.rows.length;
        if(selected.size>0)bulk.open=true;
      }
      const clsBtn=$('swToggleClassifyBtn');
      if(clsBtn){
        clsBtn.hidden=!draft.rows.length;
        const isOpen=!!(bulk && bulk.open && !bulk.hidden);
        clsBtn.classList.toggle('is-active', isOpen);
        clsBtn.setAttribute('aria-expanded', String(isOpen));
        const lbl=clsBtn.querySelector('[data-sw-classify-label]');
        if(lbl)lbl.textContent=selected.size?`Phân loại (${selected.size})`:'Phân loại';
      }
    }
    const footer=$('swBasketFooter');
    if(!footer || !draft)return;
    const commitInfo=isBasketCommitted(draft.content_id);
    const footerCommitHtml = !draft.rows.length
      ? (commitInfo.committedCount > 0
          ? `<span class="sw-tag" style="border-color:rgba(246,196,112,.65);color:#ffdca0;">⏳ Đã gỡ hết · Chọn video mới rồi xác nhận</span>`
          : '')
      : commitInfo.committed
        ? `<span class="sw-tag" style="border-color:rgba(125,211,179,.55);color:#a8f0d4;">✓ Đã xác nhận ${commitInfo.committedCount} video lên NAS</span>`
        : `<span class="sw-tag" style="border-color:rgba(246,196,112,.65);color:#ffdca0;">⏳ ${draft.rows.length} video ở nháp trình duyệt · Chưa xác nhận</span>`;
    const submitDone = !busy && !syncing && !submitting && !draft.import_id && draft.rows.length > 0 && commitInfo.fullySynced;
    const submitLabel = busy ? ' Đang tải lên…' : syncing ? ' Đang đồng bộ…' : submitting ? ' Đang kiểm tra…' : draft.import_id ? ' Tiếp tục gửi B-roll' : submitDone ? ' Đã hoàn thành' : ' Xác nhận dùng B-roll này';
    const submitClass = submitDone ? 'done' : ('primary ' + (busy ? 'busy' : ''));
    const submitDisabled = sourceLocked() || !draft.rows.length || submitDone;
    const submitExtra = (submitDisabled ? 'disabled ' : '') + (submitDone ? 'title="B-roll đã lưu lên NAS."' : '');
    footer.innerHTML=`<div>${footerCommitHtml}</div><div class="sw-actions">${btn(icon('undo')+' Hoàn tác nhãn','undo','',lastUndo.length?'':'hidden')}${btn(icon(busy?'refresh':'check')+submitLabel,'submit',submitClass,submitExtra)}</div>`;
  }
  function renderWorkspace(){
    if(!draft || !$('sourceWorkspaceRoot'))return;const p=packet(),rows=visibleRows(),shownRows=basketExpanded?rows:rows.slice(0,8);
    window.SunnyQuickPreview?.stop();
    renderProfiles();renderProfileDetail();
    const oldDateNotice = (p && swIsPastDate(p.production_date)) ? `<p class="sw-notice" style="border-color:rgba(231,202,150,.45);">📂 Đang mở bài ngày cũ (<b>${esc(p.production_date)}</b>)</p>` : '';
    const canRestoreRemoved = !!(lastRemoved && lastRemoved.content_id === draft.content_id && lastRemoved.rows?.length);
    const nasCount = source?.items?.length || 0;
    const headActions = btn(icon('library') + ` Chọn video trên NAS (${nasCount})`, 'toggle-nas-drawer', nasDrawerOpen ? 'is-active' : 'primary', 'id="swToggleNasBtn"');
    const emptyGuide = 'Chưa có video nào — <b>kéo thả video hoặc thư mục vào khung trên</b>, bấm vào khung để mở thư mục máy, hoặc bấm <b>Chọn video trên NAS</b>.';
    const showSync = syncKind==='error' || syncKind==='warn';
    $('sourceWorkspaceRoot').innerHTML=`${!p?'<p class="sw-notice">Bài này không thuộc ngày đang xem. Chọn lại ngày hoặc kịch bản.</p>':oldDateNotice}<section class="sw-panel sw-canvas">
      <div class="sw-classifier">
        <div class="sw-classifier-head">
          <div class="sw-actions">${headActions}</div>
          <span class="sw-count" data-sw-selected>${draft.rows.length} video${selected.size?' · '+selected.size+' đang chọn':''}</span>
        </div>
        <div id="swNasDrawer" class="sw-nas-drawer" ${nasDrawerOpen?'':'hidden'}></div>
      </div>
      <div class="sw-canvas-body">
        <div class="sw-unified-bar" id="swUnifiedBar" ${(draft.rows.length || canRestoreRemoved)?'':'hidden'}>
          <div class="sw-selection" ${(draft.rows.length || canRestoreRemoved)?'':'hidden'}>
            <div class="sw-inline">
              ${btn('Chọn tất cả','select-all')}
              ${btn('Bỏ chọn','select-none')}
              ${btn(icon('trash')+'<span data-sw-remove-label>'+(selected.size?`Gỡ đã chọn (${selected.size})`:'Gỡ đã chọn')+'</span>','remove-selected','danger',(sourceLocked()||!selected.size)?'disabled':'')}
              ${canRestoreRemoved?btn(icon('undo')+` Khôi phục vừa gỡ (${lastRemoved.rows.length})`,'restore-removed','',sourceLocked()?'disabled':''):''}
              <button type="button" class="sw-button sw-classify-toggle ${selected.size?'is-active':''}" id="swToggleClassifyBtn" data-sw="toggle-classify" aria-expanded="${selected.size?'true':'false'}" ${draft.rows.length?'':'hidden'}>🏷️ <span data-sw-classify-label>${selected.size?`Phân loại (${selected.size})`:'Phân loại'}</span> <span class="sw-caret" aria-hidden="true">▾</span></button>
            </div>
            <div class="sw-filterbar"><input id="swSearch" type="search" value="${esc(search)}" placeholder="Tìm video đã chọn…" aria-label="Tìm video"><select id="swFilter" aria-label="Lọc trạng thái">${[['all','Tất cả'],['new','Video mới'],['existing','Từ NAS'],['pending','Chưa phân loại']].map(([v,n])=>`<option value="${v}" ${workspaceFilter===v?'selected':''}>${n}</option>`).join('')}</select></div>
          </div>
          <details id="swBulkDrawer" class="sw-bulk-drawer" ${selected.size?'open':''} ${draft.rows.length?'':'hidden'}>
            <summary class="sw-sr-summary">🏷️ Phân loại video đã chọn ${selected.size?'· Đang chọn '+selected.size+' video':'(tích chọn video bên dưới)'}</summary>
            <div class="sw-bulk-inline">
              ${labelFields(emptyMeta(draft.primary_sku_id),'swBulkLabels')}
              <div class="sw-bulk-actions">
                <select id="swApplyMode" aria-label="Cách áp dụng nhãn"><option value="add">Thêm nhãn</option><option value="replace">Thay nhãn</option></select>
                ${btn(icon('check')+' Áp dụng','apply','primary',busy?'disabled':'')}
                ${btn(icon('plus')+' Nhãn mới','term','',sourceLocked()?'disabled':'')}
              </div>
            </div>
          </details>
        </div>
        <div id="swDropzone" class="sw-dropzone" role="button" tabindex="0" data-sw="pick-dropzone" aria-label="Kéo thả video hoặc thư mục vào đây, hoặc bấm để mở thư mục chọn video">${icon('upload')}<span>Kéo thả video / thư mục vào đây · hoặc bấm để mở thư mục chọn video</span></div>
        <div class="sw-grid" id="swGrid" tabindex="0" aria-label="Video B-roll của bài">${shownRows.length?cards(shownRows):`<div class="sw-empty-line">${emptyGuide}</div>`}</div>
        <div id="swBasketExpandBar" class="sw-basket-expand-bar" ${rows.length<=8?'hidden':''}></div>
        <div class="sw-progress" aria-hidden="true" ${progress>0?'':'hidden'}><span data-sw-progress data-pct="${Math.round(progress)}" style="width:${progress}%"></span></div>
        <p class="sw-status ${statusKind}" data-sw-status role="status" ${status?'':'hidden'}>${esc(status)}</p>
        <p class="sw-sync-status ${syncKind}" data-sw-sync role="status" ${showSync?'':'hidden'}>${esc(syncMessage)}</p>
        <div class="sw-footer" id="swBasketFooter"></div>
      </div>
    </section><input id="swFileInput" type="file" accept="video/*,.mov,.mkv,.avi,.m4v" multiple hidden><input id="swLocalFileInput" type="file" accept="video/*,.mov,.mkv,.webm,.avi,.m4v" multiple hidden><input id="swLocalFolderInput" type="file" webkitdirectory multiple hidden>`;
    updateBasketSummaryAndFooter();
    renderNasDrawer();
    renderBasketExpandBar(rows.length);
    if(sourceLocked())$('sourceWorkspaceRoot').querySelectorAll('input,select,[data-sw="apply"],[data-sw="edit"],[data-sw="remove"],[data-sw="remove-selected"],[data-sw="restore-removed"]').forEach(input=>input.disabled=true);
    installMarquee();localThumbnails();animateNumbers($('sourceWorkspaceRoot'));
  }
  function updateSelection(library=false){
    const set=library?libSelected:selected,root=$(library?'sourceLibraryRoot':'sourceWorkspaceRoot');
    root.querySelectorAll('.sw-card').forEach(e=>{const yes=set.has(e.dataset.sha);e.classList.toggle('selected',yes);e.querySelector('.sw-card-select')?.setAttribute('aria-pressed',String(yes));});
    if(library){
      root.querySelectorAll('[data-sw-lib-selected]').forEach(e=>{e.textContent=set.size+' đang chọn';});
    }else if(draft){
      root.querySelectorAll('[data-sw-selected]').forEach(e=>{e.textContent=draft.rows.length?`${draft.rows.length} video${set.size?' · '+set.size+' đang chọn':''}`:'0 video';});
      const d=$('swBulkDrawer');
      if(d){const sm=d.querySelector('summary');if(sm)sm.textContent='🏷️ Phân loại video đã chọn '+(set.size?'· Đang chọn '+set.size+' video':'(tích chọn video bên dưới)');if(set.size>0)d.open=true;}
      const clsBtn=$('swToggleClassifyBtn');
      if(clsBtn){
        const isOpen=!!(d && d.open && !d.hidden);
        clsBtn.classList.toggle('is-active', isOpen);
        clsBtn.setAttribute('aria-expanded', String(isOpen));
        const lbl=clsBtn.querySelector('[data-sw-classify-label]');
        if(lbl)lbl.textContent=set.size?`Phân loại (${set.size})`:'Phân loại';
      }
      root.querySelectorAll('[data-sw="remove-selected"]').forEach(b=>{b.disabled=sourceLocked()||set.size===0;});
      root.querySelectorAll('[data-sw-remove-label]').forEach(el=>{el.textContent=set.size?`Gỡ đã chọn (${set.size})`:'Gỡ đã chọn';});
    }
  }
  function renderGrid(){window.SunnyQuickPreview?.stop();const rows=visibleRows(),shownRows=basketExpanded?rows:rows.slice(0,8);$('swGrid').innerHTML=cards(shownRows)||`<div class="sw-empty-line">${draft?.rows.length?'Không có video khớp bộ lọc.':'Chưa có video nào — <b>kéo thả video hoặc thư mục vào khung trên</b>, bấm vào khung để mở thư mục máy, hoặc bấm <b>Chọn video trên NAS</b>.'}</div>`;renderBasketExpandBar(rows.length);updateBasketSummaryAndFooter();if(nasDrawerOpen)renderNasGridOnly();installMarquee();localThumbnails();}
  const thumbnailQueue=new Map(), thumbnailPending=new Set();let thumbnailActive=0;
  function localThumbnails(){
    document.querySelectorAll('#swGrid .sw-card').forEach(card=>{const sha=card.dataset.sha;if(urls.has(sha)&&!card.querySelector('img')&&!thumbnailPending.has(sha))thumbnailQueue.set(sha,card);});
    pumpThumbnails();
  }
  function pumpThumbnails(){
    while(thumbnailActive<2 && thumbnailQueue.size){
      const [sha,card]=thumbnailQueue.entries().next().value;thumbnailQueue.delete(sha);if(!card.isConnected || !urls.has(sha))continue;
      thumbnailActive++;thumbnailPending.add(sha);const video=document.createElement('video');video.preload='metadata';video.muted=true;let stopped=false;
      const stop=()=>{if(stopped)return;stopped=true;clearTimeout(timer);video.onloadedmetadata=null;video.onseeked=null;video.onerror=null;video.removeAttribute('src');video.load();thumbnailActive--;thumbnailPending.delete(sha);pumpThumbnails();};
      const timer=setTimeout(stop,12000);video.src=urls.get(sha);video.onloadedmetadata=()=>{video.currentTime=Math.min(.3,video.duration/4);};
      video.onseeked=()=>{try{const canvas=document.createElement('canvas');canvas.width=400;canvas.height=Math.min(1200,Math.max(1,Math.round(400*video.videoHeight/video.videoWidth)));canvas.getContext('2d').drawImage(video,0,0,canvas.width,canvas.height);const row=draft?.rows.find(r=>r.sha256===sha);if(row){row.thumbnail_url=canvas.toDataURL('image/jpeg',.7);document.querySelectorAll('#swGrid .sw-card').forEach(current=>{if(current.dataset.sha!==sha || current.querySelector('img'))return;const image=document.createElement('img');image.src=row.thumbnail_url;image.alt='Khung hình '+row.file_name;current.querySelector('.sw-thumb').prepend(image);});}}catch{}stop();};video.onerror=stop;
    }
  }
  function installMarquee(){
    const bind=(gridId,isLib)=>{
      const grid=$(gridId);if(!grid || grid.dataset.marquee)return;grid.dataset.marquee='yes';
      grid.style.userSelect='none';grid.style.webkitUserSelect='none';
      grid.addEventListener('pointerdown',event=>{
        if(event.button!==0 || event.pointerType==='touch' || busy)return;
        if(event.target.closest('button:not(.sw-card-select),input,select,textarea,a,[data-drag-handle]'))return;
        const origin={x:event.clientX,y:event.clientY};
        const targetSet=isLib?libSelected:selected;
        const base=event.ctrlKey||event.metaKey||event.shiftKey?new Set(targetSet):new Set();
        let active=false,box=null;
        const move=e=>{
          const dist=Math.hypot(e.clientX-origin.x,e.clientY-origin.y);
          if(!active && dist<6)return;
          if(!active){
            active=true;
            try{window.getSelection()?.removeAllRanges();}catch{}
            box=document.createElement('div');
            box.className='sw-marquee';
            box.style.position='absolute';
            box.style.pointerEvents='none';
            grid.style.position='relative';
            grid.append(box);
            try{grid.setPointerCapture(event.pointerId);}catch{}
          }
          e.preventDefault();
          const g=grid.getBoundingClientRect();
          const left=Math.min(origin.x,e.clientX),top=Math.min(origin.y,e.clientY),right=Math.max(origin.x,e.clientX),bottom=Math.max(origin.y,e.clientY);
          Object.assign(box.style,{left:(left-g.left+grid.scrollLeft)+'px',top:(top-g.top+grid.scrollTop)+'px',width:(right-left)+'px',height:(bottom-top)+'px'});
          const next=new Set(base);
          grid.querySelectorAll('.sw-card').forEach(card=>{
            const r=card.getBoundingClientRect();
            if(r.left<right&&r.right>left&&r.top<bottom&&r.bottom>top)next.add(card.dataset.sha);
          });
          if(isLib)libSelected=next; else selected=next;
          updateSelection(isLib);
        };
        const end=()=>{
          if(active){
            box?.remove();
            try{grid.releasePointerCapture(event.pointerId);}catch{}
            // Suppress accidental click toggle immediately after marquee drag
            const swallow=ev=>{ev.stopPropagation();ev.preventDefault();};
            grid.addEventListener('click',swallow,{capture:true,once:true});
            setTimeout(()=>grid.removeEventListener('click',swallow,{capture:true}),60);
          }
          window.removeEventListener('pointermove',move);
          window.removeEventListener('pointerup',end);
          window.removeEventListener('pointercancel',end);
        };
        window.addEventListener('pointermove',move);
        window.addEventListener('pointerup',end);
        window.addEventListener('pointercancel',end);
      });
    };
    bind('swGrid',false);
    bind('swLibraryGrid',true);
  }
  function librarySearchKey(value){
    return String(value || '').toLocaleLowerCase('vi').normalize('NFD').replace(/\p{M}/gu,'').replace(/đ/g,'d').replace(/[^\p{L}\p{N}]+/gu,' ').trim();
  }
  function filteredLibrary(){
    const terms=librarySearchKey(libFilter.search).split(' ').filter(Boolean);
    return source.items.filter(row=>{
      const meta=row.metadata,segments=meta.segments || [];
      if(libFilter.sku && meta.sku_id!==libFilter.sku)return false;
      if(libFilter.variant && ![meta,...segments].some(item=>item.variant_ids?.includes(libFilter.variant)))return false;
      if(libFilter.group && ![meta,...segments].some(item=>item.attributes?.[libFilter.group]?.includes(libFilter.value)))return false;
      if(libFilter.pending && ['confirmed','catalog_confirmed'].includes(row.state))return false;
      if(!terms.length)return true;
      const segmentTags=segments.flatMap(segment=>[
        ...(segment.variant_ids || []).map(termName),...Object.values(segment.attributes || {}).flat(),...(segment.actions || []),
      ]);
      const text=librarySearchKey([row.file_name,meta.sku_id,...tagged(meta),...segmentTags].join(' '));
      return terms.every(term=>text.includes(term));
    });
  }
  function bar(name,count,total,attrs){return `<div class="sw-bar-row"><button class="sw-bar-button" type="button" data-sw="filter-library" ${attrs}>${esc(name)}<span class="sw-bar"><span style="width:${total?Math.max(1,100*count/total):0}%"></span></span></button><span class="sw-bar-count">${count}/${total}</span></div>`;}
  function renderLibrary(){
    if(!$('sourceLibraryRoot'))return;
    if(!source){
      $('sourceLibraryRoot').innerHTML=`<section class="sw-panel sw-empty"><div><strong>Đang nạp Kho B-roll dùng chung từ NAS…</strong><p>Danh sách video, nhóm SKU và thuộc tính sẽ hiển thị ngay khi tải xong.</p></div></section>`;
      return;
    }
    window.SunnyQuickPreview?.stop();const sum=source.summary,items=filteredLibrary();
    const groupsOpen=$('sourceLibraryRoot').querySelector('.sw-library-groups')?.open;
    $('sourceLibraryRoot').innerHTML=`<section class="sw-panel sw-library-header"><div class="sw-topline"><div><p class="sw-eyebrow">Thư viện video dùng chung</p><h2 class="sw-title"><span>Kho B-roll,</span> <span><em>chọn nhanh vào bài.</em></span></h2><p class="sw-caption">Chọn sẵn các video đã tải lên trước đó để tái sử dụng ngay mà không cần tải lại từ máy.</p></div><div class="sw-actions">${btn(icon('plus')+' Thêm lựa chọn phân loại','term')}${btn('← Quay lại bài đang dựng','workspace')}</div></div><div class="sw-metrics"><div class="sw-metric"><div><strong data-sw-number="${sum.total}" data-number-key="library-total">${sum.total}</strong><span>video duy nhất</span></div></div><div class="sw-metric"><div><strong data-sw-number="${sum.ready}" data-number-key="library-ready">${sum.ready}</strong><span>nguồn đã phân loại</span></div></div><div class="sw-metric"><div><strong data-sw-number="${sum.total-sum.ready}" data-number-key="library-pending">${sum.total-sum.ready}</strong><span>cần xử lý</span></div></div></div></section><div class="sw-sku-grid">${sum.skus.map(s=>`<section class="sw-panel sw-sku"><div class="sw-between"><div><p class="sw-eyebrow">${esc(s.sku_id)}</p><h3>${esc(s.name)}</h3></div><strong class="sw-sku-total">${s.total}<small class="sw-small"> video</small></strong></div><p class="sw-small">${s.variants.length} biến thể có nguồn · ${Object.keys(s.attributes).length} nhóm thuộc tính</p>${s.variants.length?s.variants.map(v=>bar(v.name,v.count,s.total,`data-sku="${s.sku_id}" data-variant="${esc(v.id)}"`)).join(''):'<p class="sw-small">Chưa gán biến thể riêng.</p>'}<details><summary>Thuộc tính & hành động</summary>${Object.entries(s.attributes).map(([k,v])=>`<p class="sw-small">${esc(labels[k] || k)}</p>${v.map(a=>bar(a.name,a.count,s.total,`data-sku="${s.sku_id}" data-group="${esc(k)}" data-value="${esc(a.name)}"`)).join('')}`).join('')}${s.actions.length?'<p class="sw-small">Hành động</p>'+s.actions.map(a=>`<span class="sw-tag">${esc(a.name)} · ${a.count}/${s.total}</span>`).join(' '):''}</details><div class="sw-actions" style="margin-top:14px">${btn('Xem '+s.total+' video','filter-library','',`data-sku="${s.sku_id}"`)}</div></section>`).join('')}</div><section class="sw-panel sw-library-results"><div class="sw-between"><h3 style="margin:0">Video trong kho <span class="sw-small" id="swLibCount">${items.length} kết quả</span></h3><div class="sw-actions">${btn('Cần xử lý','pending-library')}${btn('Xóa bộ lọc','reset-library')}</div></div><div class="sw-filterbar" style="margin:15px 0"><input type="search" id="swLibSearch" placeholder="Tìm video hoặc nhãn…" value="${esc(libFilter.search || '')}" aria-label="Tìm trong thư viện"><select id="swLibSku" aria-label="Lọc sản phẩm"><option value="">Tất cả sản phẩm</option>${skuOptions(libFilter.sku,false)}</select></div><div class="sw-between" style="margin:0 0 15px"><span class="sw-small" data-sw-lib-selected>${libSelected.size} đang chọn</span><div class="sw-actions">${btn('Chọn kết quả đang hiển thị','select-library-all')}${btn('Sửa nhãn đã chọn','edit-library-many')}${btn(icon('link')+' Đưa vào bài','add-library-selected','primary')}</div></div><div class="sw-grid" id="swLibraryGrid">${cards(items.slice(0,libLimit).map(serverRow),true)||'<div class="sw-empty">Chưa có video khớp bộ lọc.</div>'}</div>${items.length>libLimit?'<div class="sw-actions" style="margin-top:15px">'+btn('Xem thêm video','more-library')+'</div>':''}<details class="sw-management"><summary>Quản lý danh mục phân loại · ngừng dùng không xóa video</summary><div class="sw-between" style="margin:10px 0 6px;"><span class="sw-small">Thêm nhanh SKU, biến thể, màu sắc, kích cỡ hoặc hành động quay.</span>${btn(icon('plus')+' Thêm lựa chọn phân loại mới','term','primary')}</div><h4>Sản phẩm · SKU</h4><div class="sw-term-list">${(source.products || live.skus).map(p=>`<span class="sw-term">${esc(p.sku_id+' · '+p.name)}<button type="button" data-sw="sku-status" data-sku="${esc(p.sku_id)}" data-action="${live.skus.some(s=>s.sku_id===p.sku_id)?'archive':'restore'}">${live.skus.some(s=>s.sku_id===p.sku_id)?'Ngừng sử dụng':'Khôi phục'}</button></span>`).join('')}</div><h4>Biến thể · thuộc tính · hành động</h4><div class="sw-term-list">${source.terms.map(t=>`<span class="sw-term">${esc((t.kind==='variant'?skuName(t.sku_id)+' · ':t.kind==='attribute'?(labels[t.group]||t.group)+' · ':'')+t.name)}${t.active?`<button type="button" data-sw="retire-term" data-id="${esc(t.id)}" aria-label="Ngừng dùng ${esc(t.name)}">×</button>`:`<button type="button" data-sw="restore-term" data-id="${esc(t.id)}">Khôi phục</button>`}</span>`).join('')}</div></details></section>`;
    renderEditorLibraryLayout(groupsOpen);
    installMarquee();
  }

  function renderEditorLibraryLayout(open=false){
    const root=$('sourceLibraryRoot'),simple=document.documentElement.dataset.editorLayout==='simple';
    const skuGrid=root?.querySelector('.sw-sku-grid');
    if(!skuGrid)return;
    const groups=root.querySelector('.sw-library-groups');
    if(simple && !groups){
      const filter=document.createElement('details'),label=document.createElement('summary');
      filter.className='sw-panel sw-library-groups';
      filter.open=!!open;
      label.textContent='Lọc theo biến thể & thuộc tính';
      skuGrid.before(filter);
      filter.append(label,skuGrid);
    }else if(!simple && groups){
      groups.replaceWith(skuGrid);
    }
  }
  const numberValues=new Map();
  function animateNumbers(root){
    root.querySelectorAll('[data-sw-number]').forEach(element=>{
      const id=element.dataset.numberKey,target=Number(element.dataset.swNumber),before=numberValues.get(id) ?? target;numberValues.set(id,target);
      if(before===target || matchMedia('(prefers-reduced-motion:reduce)').matches)return;
      const start=performance.now();element.setAttribute('aria-label',String(target));
      const tick=now=>{if(!element.isConnected)return;const t=Math.min(1,(now-start)/450);element.textContent=Math.round(before+(target-before)*(1-(1-t)**3));if(t<1)requestAnimationFrame(tick);};requestAnimationFrame(tick);
    });
  }
  let dialogAction=null;
  function closeDialog(){window.SunnyQuickPreview?.stop();dialog.querySelectorAll('video').forEach(v=>v.pause());dialog.close();dialogAction=null;if(dialogResolve){const resolve=dialogResolve;dialogResolve=null;resolve(false);}}
  function showDialog(title,body,action=null,label='Lưu thay đổi'){
    if(dialog.open)closeDialog();dialogAction=action;
    dialog.innerHTML=`<div class="sw-between"><h2 id="swDialogTitle">${esc(title)}</h2>${btn(icon('close'),'dialog-close','sw-icon-only','aria-label="Đóng"')}</div>${body}<p id="swDialogStatus" class="sw-status" role="status"></p><div class="sw-actions">${btn('Quay lại','dialog-close')}${action?btn(icon('check')+' '+esc(label),'dialog-confirm','primary'):''}</div>`;dialog.showModal();
  }
  function ask(title,body,label='Xác nhận'){
    return new Promise(resolve=>{showDialog(title,body,()=>{dialogResolve=null;resolve(true);return true;},label);dialogResolve=resolve;});
  }
  function aggregate(meta){
    if(!meta.segments?.length)return meta;
    meta.variant_ids=unique(meta.segments.flatMap(s=>s.variant_ids || []));meta.actions=unique(meta.segments.flatMap(s=>s.actions || []));meta.attributes={};
    meta.segments.forEach(s=>Object.entries(s.attributes || {}).forEach(([k,v])=>{meta.attributes[k]=unique([...(meta.attributes[k] || []),...v]);}));return meta;
  }
  function mergeMeta(original,incoming,mode){
    if(!incoming.sku_id)throw new Error('Chọn đúng một sản phẩm trước khi áp dụng nhãn.');
    const replace=mode==='replace' || original.sku_id && original.sku_id!==incoming.sku_id;
    const merge=labels=>{
      if(replace)return {variant_ids:clone(incoming.variant_ids),attributes:original.sku_id===incoming.sku_id?preserveLegacyQuality(incoming.attributes,labels.attributes):clone(incoming.attributes),actions:clone(incoming.actions)};
      const next=clone(labels);next.variant_ids=unique([...(next.variant_ids || []),...incoming.variant_ids]);next.actions=unique([...(next.actions || []),...incoming.actions]);next.attributes ||= {};
      Object.entries(incoming.attributes).forEach(([k,v])=>{next.attributes[k]=unique([...(next.attributes[k] || []),...v]);});return next;
    };
    const segments=(original.segments || []).map(segment=>({...segment,...merge(segment)}));
    return aggregate({...clone(original),...merge(original),sku_id:incoming.sku_id,segments});
  }
  async function applyBulk(){
    if(window.SunnyUiInspector?.getState?.().previewMode){window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');return;}
    const rows=draft.rows.filter(r=>selected.has(r.sha256));if(!rows.length)throw new Error('Tích chọn video cần phân loại trước.');
    const meta=readLabels($('swBulkLabels')),mode=$('swApplyMode').value;
    const switching=rows.filter(r=>r.metadata.sku_id && r.metadata.sku_id!==meta.sku_id);
    if(switching.length && !await ask('Đổi sản phẩm của '+switching.length+' video?',`<p>Các biến thể và nhãn cũ của những video đổi sản phẩm sẽ được thay bằng bộ nhãn đang chọn.</p><p class="sw-notice">Đây mới là sửa bản nháp. Nhãn trong kho chỉ đổi sau khi anh xác nhận gửi.</p>`,'Đổi trong bản nháp'))return;
    rows.forEach(row=>{row.metadata=mergeMeta(row.metadata,meta,mode);row.classified=true;});changed();renderWorkspace();announce('Đã phân loại '+rows.length+' video trong bản nháp. Chưa gửi NAS.','success');
  }
  function segmentCard(segment,index){return `<div class="sw-interval" data-segment-index="${index}"><div class="sw-between"><strong>${(segment.start_us/1e6).toFixed(2)}s → ${(segment.end_us/1e6).toFixed(2)}s</strong><div class="sw-actions">${btn('Sửa đoạn','edit-segment','',`data-index="${index}"`)}${btn('Bỏ đoạn','remove-segment','',`data-index="${index}"`)}</div></div><p class="sw-small">${esc([...(segment.variant_ids || []).map(termName),...Object.values(segment.attributes || {}).flat(),...(segment.actions || [])].join(' · ') || 'Theo sản phẩm chính của video')}</p></div>`;}
  function edit(sha,library=false,many=false){
    const rows=many?source.items.filter(r=>libSelected.has(r.sha256)).map(serverRow):[library?serverRow(source.items.find(r=>r.sha256===sha)):draft.rows.find(r=>r.sha256===sha)].filter(Boolean);
    if(!rows.length)throw new Error('Chọn video cần sửa nhãn.');editingRows=rows;dialogSegments=many?[]:clone(rows[0].metadata.segments || []);editingSegment=-1;
    const meta=many?emptyMeta(draft?.primary_sku_id || ''):rows[0].metadata,url=!many?(urls.get(rows[0].sha256)||rows[0].media_url):'';
    showDialog(many?'Phân loại '+rows.length+' video trong kho':rows[0].file_name,`${url?`<video id="swEditPlayer" src="${esc(url)}" controls preload="metadata" playsinline></video>`:''}<p class="sw-caption">${library?'Sửa nhãn hiện hành dùng chung. Tệp video và draft đã dựng không đổi.':'Phân loại bản nháp. Chỉ gửi NAS sau khi anh xác nhận ở cuối canvas.'}</p>${labelFields(meta,'swEditLabels')}${many?'<p class="sw-notice">Bộ nhãn này sẽ thay bộ nhãn của các video đang chọn. Nhãn hiện tại được hiển thị ở bước xác nhận tiếp theo.</p>':`<details><summary>Phân loại theo đoạn · khi nhiều biến thể không cùng xuất hiện</summary><p class="sw-small">Chọn nhãn phía trên rồi thêm đoạn, hoặc bấm Sửa đoạn → Lưu đoạn đang sửa. Khi có đoạn riêng, bộ dựng chỉ dùng những khoảng đã xác nhận; thay nhãn phía trên cần áp vào đoạn trước khi lưu.</p><div class="sw-inline"><label class="sw-field"><span>Từ giây</span><input id="swSegStart" type="number" min="0" step=".001" value="0"></label><label class="sw-field"><span>Đến giây</span><input id="swSegEnd" type="number" min=".001" step=".001" value="${rows[0].duration_us?(rows[0].duration_us/1e6).toFixed(3):''}"></label>${btn('Lấy mốc đang phát','segment-time')}${btn('+ Đoạn với nhãn này','add-segment','','id="swSaveSegment"')}${btn('Áp nhãn cho tất cả đoạn','all-segments')}</div><div id="swSegments">${dialogSegments.map(segmentCard).join('')}</div></details>`}<label class="sw-field"><span>Ghi chú</span><textarea id="swMetaNote" rows="2" maxlength="2000">${esc(meta.note || '')}</textarea></label>`,async()=>{
      const next=readLabels($('swEditLabels'));if(dialogSegments.length && !same(next,appliedLabels))throw new Error('Nhãn phía trên vừa thay đổi. Bấm lưu đoạn đang sửa hoặc áp nhãn cho tất cả đoạn trước.');next.note=$('swMetaNote').value.trim();next.segments=clone(dialogSegments);
      if(!next.sku_id)throw new Error('Chọn một sản phẩm cho video.');
      aggregate(next);
      const changes=rows.map(r=>({row:r,metadata:many?{...mergeMeta(r.metadata,next,'replace'),note:next.note}:clone(next)}));
      if(!library){changes.forEach(({row,metadata})=>{row.metadata=metadata;row.classified=true;});changed();renderWorkspace();announce('Đã lưu phân loại vào bản nháp.','success');return true;}
      closeDialog();await saveGlobalChanges(changes);return false;
    },library?'Xem thay đổi trong kho':'Lưu vào bản nháp');appliedLabels=readLabels($('swEditLabels'));
    if(dialogSegments.length)dialog.querySelector('details:not(.sw-picker)').open=true;
  }
  async function saveGlobalChanges(changes){
    if(window.SunnyUiInspector?.getState?.().previewMode){window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');return;}
    const actual=changes.filter(c=>!same(c.row.metadata,c.metadata));if(!actual.length){announce('Nhãn không thay đổi.');return;}
    if(!await ask('Xác nhận sửa nhãn kho chung',diffHTML(actual)+'<p class="sw-notice">Kế hoạch chưa dựng liên quan cần được tính lại. Draft đã dựng và tệp NAS giữ nguyên.</p>','Cập nhật '+actual.length+' video'))return;
    busy=true;lastUndo=[];let count=0;
    try{for(const {row,metadata} of actual){const result=await request('metadata',{source_hash:row.sha256,expected_revision:row.revision,metadata,confirmed:true});lastUndo.push({sha256:row.sha256,revision:result.revision});count++;announce('Đã lưu nhãn '+count+'/'+actual.length);}}
    catch(error){throw new Error('Đã lưu '+count+'/'+actual.length+' video. '+error.message+' Có thể hoàn tác phần đã lưu.');}
    finally{busy=false;await refresh();renderWorkspace();renderLibrary();}
    announce('Đã cập nhật '+count+' video. Có thể hoàn tác nhãn vừa sửa.','success');
  }
  function diffHTML(changes){return '<div class="sw-diff">'+changes.map(c=>`<article><strong>${esc(c.row.file_name)}</strong><del>Cũ: ${esc(tagged(c.row.original || c.row.metadata).join(' · '))}</del><ins>Mới: ${esc(tagged(c.metadata).join(' · '))}${c.metadata.segments.length?' · '+c.metadata.segments.length+' đoạn':''}</ins><small class="sw-small">${c.row.affected_contents?.length || 0} bài đang liên kết</small></article>`).join('')+'</div>';}
  let fileHashSequence=0;
  async function hashFile(file,onProgress){
    return new Promise((resolve,reject)=>{
      let worker,timer,settled=false;
      const id='hash-'+Date.now()+'-'+(++fileHashSequence);
      const finish=(error,value)=>{if(settled)return;settled=true;clearTimeout(timer);worker?.terminate();if(error)reject(error);else resolve(value);};
      try{
        worker=new Worker('/ui/source_hash_worker.js');
        worker.onmessage=({data})=>{if(data.id!==id||settled)return;if(data.error)finish(new Error(data.error));else if(data.sha256)finish(null,data.sha256);else onProgress(data.progress);};
        worker.onerror=()=>finish(new Error('Chưa đọc được mã video. Chọn lại tệp để thử.'));
        timer=setTimeout(()=>finish(new Error('Kiểm tra video quá lâu. Các video đã nhận được giữ nguyên; chọn lại tệp này để thử.')),600000);
        worker.postMessage({id,file});
      }catch(error){finish(error);}
    });
  }
  async function addFiles(list){
    if(window.SunnyUiInspector?.getState?.().previewMode){window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');return;}
    if(!draft || sourceLocked())return;adding=true;const incoming=[...list],targetDraft=draft,targetRoot=live.project_root;let attached=0;renderWorkspace();
    try{
      const additions=[],fileErrors=[],results=new Array(incoming.length),fileProgress=new Array(incoming.length).fill(0);
      let nextIdx=0;
      const workerCount=Math.min(4,Math.max(1,incoming.length));
      const reportProgress=(label='')=>{const doneSum=fileProgress.reduce((a,b)=>a+b,0);announce((label||'Đang kiểm tra video…')+' ('+Math.round(100*doneSum/Math.max(1,incoming.length))+'%)','',100*doneSum/Math.max(1,incoming.length));};
      await Promise.all(Array.from({length:workerCount},async()=>{
        while(nextIdx<incoming.length){
          const idx=nextIdx++,file=incoming[idx];
          try{
            if(!/\.(mp4|mov|mkv|webm|avi|m4v)$/i.test(file.name) || !file.size || file.size>8*1024**3)throw new Error('Video cần hợp lệ và tối đa 8 GB.');
            const sha=await hashFile(file,n=>{fileProgress[idx]=n;reportProgress('Đang kiểm tra '+file.name);});
            fileProgress[idx]=1;
            results[idx]={sha,file};
          }catch(error){
            fileProgress[idx]=1;
            results[idx]={error:file.name+': '+error.message};
          }
        }
      }));
      if(draft!==targetDraft || live.project_root!==targetRoot)throw new Error('Ngữ cảnh bài đã đổi. Chọn lại video trong bài đúng.');
      for(const res of results){
        if(!res)continue;
        if(res.error){fileErrors.push(res.error);continue;}
        const {sha,file}=res;
        files.set(sha,file);if(!urls.has(sha))urls.set(sha,URL.createObjectURL(file));
        const existing=draft.rows.find(r=>r.sha256===sha);if(existing){selected.add(sha);attached++;continue;}
        if(additions.some(r=>r.sha256===sha))continue;
        if(draft.rows.length+additions.length>=500)throw new Error('Mỗi giỏ tối đa 500 video.');
        additions.push({sha256:sha,file_name:file.name,size_bytes:file.size,duration_us:0,existing:false,revision:0,state:'new',metadata:emptyMeta(),original:null,classified:false});
      }
      if(additions.length){const lookup=await request('lookup',{hashes:additions.map(r=>r.sha256)}),found=new Map(lookup.items.map(i=>[i.sha256,i]));additions.forEach(row=>{const known=found.get(row.sha256);draft.rows.push(known?serverRow(known):row);selected.add(row.sha256);});if(!draft.primary_sku_id){const active=activeSkuIds(),classifiedRows=draft.rows.filter(r=>r.metadata?.sku_id&&active.has(r.metadata.sku_id));if(classifiedRows.length)draft.primary_sku_id=inferPrimarySku(classifiedRows);}}
      if(additions.length)changed();else persist();announce((attached?'Đã nhận lại '+attached+' tệp trên máy; giữ nguyên tiến độ tải. ':'')+'Đã nhận '+additions.length+' video vào nháp. '+additions.filter(r=>draft.rows.find(i=>i.sha256===r.sha256)?.existing).length+' video đã có được điền nhãn từ kho. Chưa gửi tệp mới lên NAS.','success',0);
      if(fileErrors.length)announce('Đã giữ '+additions.length+' video nhận thành công. '+fileErrors.length+' tệp cần chọn lại: '+fileErrors.join(' · '),'error',0);
    }finally{adding=false;renderWorkspace();}
  }
  function openPasteLocalPathsDialog(){
    if(!draft || sourceLocked())return;
    showDialog('Dán nhanh đường dẫn thư mục hoặc file B-roll',`<p class="sw-caption">Dán 1 đường dẫn thư mục (VD: <code>D:\\Bao\\quay_ngay_28</code>) hoặc nhiều đường dẫn file từ Windows Explorer (<code>Ctrl+Shift+C · Copy as path</code>, mỗi dòng 1 đường dẫn). Máy chủ sẽ quét siêu tốc trên SSD với 0 byte upload.</p><label class="sw-field"><span>Đường dẫn thư mục hoặc tệp video</span><textarea id="swPastePathsInput" rows="5" placeholder="D:\\Bao\\112826&#10;&quot;D:\\Bao\\clip_01.mp4&quot;&#10;&quot;D:\\Bao\\clip_02.mp4&quot;"></textarea></label>`,async()=>{
      const lines=String($('swPastePathsInput')?.value || '').split(/[\r\n]+/).map(s=>s.trim().replace(/^["']+|["']+$/g,'')).filter(Boolean);
      if(!lines.length)throw new Error('Dán ít nhất 1 đường dẫn thư mục hoặc tệp video trước khi quét.');
      await pickLocalSources('files',lines);
      return true;
    },'Quét & nạp vào bài');
    requestAnimationFrame(()=>$('swPastePathsInput')?.focus());
  }
  async function openLocalDiskBrowser(mode='files'){
    if(!draft || sourceLocked())return;
    const isFolderMode=mode==='folder';
    let curData=null,selectedPaths=new Set(),lastIdx=-1,filterQuery='',sortBy='name';
    const formatMb=b=>b>=1024**3?(b/1024**3).toFixed(2)+' GB':(b/1024**2).toFixed(1)+' MB';
    const formatTime=ms=>{const d=new Date(ms);return `${String(d.getDate()).padStart(2,'0')}/${String(d.getMonth()+1).padStart(2,'0')} ${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`;};
    const filteredVideos=()=>{
      const q=filterQuery.trim().toLocaleLowerCase('vi');
      const list=(curData?.videos || []).filter(v=>!q || v.name.toLocaleLowerCase('vi').includes(q));
      if(sortBy==='newest')return [...list].sort((a,b)=>b.mtime_ms-a.mtime_ms);
      if(sortBy==='size')return [...list].sort((a,b)=>b.size_bytes-a.size_bytes);
      return list;
    };
    const filteredFolders=()=>{
      const q=filterQuery.trim().toLocaleLowerCase('vi');
      return (curData?.folders || []).filter(f=>!q || f.name.toLocaleLowerCase('vi').includes(q));
    };

    showDialog(
      isFolderMode?'Chọn cả thư mục B-roll trên ổ đĩa (0s upload)':'Chọn video B-roll trực tiếp từ ổ đĩa (0s upload)',
      `<div class="sw-disk-browser">
        <p class="sw-caption" style="margin:0;">Mở trực tiếp trên máy chủ PC này (không dùng popup Windows ẩn). Bấm thư mục để mở · giữ <code>Shift</code> để chọn dải nhiều video · hoặc bấm <b>Nạp cả thư mục đang mở</b>.</p>
        <div class="sw-disk-pills" id="swDiskBookmarks">Đang đọc danh sách ổ đĩa…</div>
        <div class="sw-disk-addr">
          <button type="button" class="sw-button" data-disk-act="up" id="swDiskUpBtn">⬆ Lên</button>
          <input type="text" id="swDiskPathInput" placeholder="Nhập hoặc dán đường dẫn thư mục rồi nhấn Enter…">
          <button type="button" class="sw-button" data-disk-act="go">Đi tới</button>
        </div>
        <div class="sw-disk-crumbs" id="swDiskCrumbs"></div>
        <div class="sw-disk-toolbar">
          <div class="sw-filterbar">
            <input type="search" id="swDiskSearch" placeholder="Lọc nhanh tên thư mục / video…">
            <select id="swDiskSort" aria-label="Sắp xếp video">
              <option value="name">Tên A → Z</option>
              <option value="newest">Mới nhất trước</option>
              <option value="size">Dung lượng lớn → nhỏ</option>
            </select>
          </div>
          <div class="sw-inline">
            <button type="button" class="sw-button" data-disk-act="select-all">Chọn tất cả video</button>
            <button type="button" class="sw-button" data-disk-act="select-none">Bỏ chọn</button>
            <button type="button" class="sw-button" data-disk-act="import-folder">📁 Nạp cả thư mục đang mở</button>
          </div>
        </div>
        <div class="sw-disk-split">
          <div class="sw-disk-pane">
            <div class="sw-disk-pane-head"><span>Thư mục con</span><span id="swDiskFolderCount">0</span></div>
            <div class="sw-disk-list" id="swDiskFolderList"><div class="sw-disk-empty">Đang tải…</div></div>
          </div>
          <div class="sw-disk-pane">
            <div class="sw-disk-pane-head"><span>Video B-roll (.mp4, .mov…)</span><span id="swDiskVideoCount">0</span></div>
            <div class="sw-disk-list" id="swDiskVideoList"><div class="sw-disk-empty">Đang tải…</div></div>
          </div>
        </div>
      </div>`,
      async()=>{
        if(selectedPaths.size>0){
          await pickLocalSources('files',[...selectedPaths]);
          return true;
        }
        if(isFolderMode && curData?.current_dir){
          await pickLocalSources('files',[curData.current_dir]);
          return true;
        }
        throw new Error('Chọn ít nhất 1 video bên phải, hoặc bấm "📁 Nạp cả thư mục đang mở".');
      },
      isFolderMode?'Nạp toàn bộ thư mục này':'Nạp video đã chọn'
    );

    const rootEl=dialog.querySelector('.sw-disk-browser');
    const confirmBtn=dialog.querySelector('[data-sw="dialog-confirm"]');
    const syncConfirm=()=>{
      const n=selectedPaths.size;
      if(confirmBtn){
        if(n>0){
          confirmBtn.disabled=false;
          confirmBtn.innerHTML=icon('check')+` Nạp ${n} video đã chọn`;
        }else if(isFolderMode && curData?.current_dir){
          confirmBtn.disabled=false;
          confirmBtn.innerHTML=icon('folder')+' Nạp toàn bộ thư mục đang mở';
        }else{
          confirmBtn.disabled=(curData?.videos?.length || 0)===0 && !curData?.current_dir;
          confirmBtn.innerHTML=icon('check')+' Nạp video đã chọn';
        }
      }
      if($('swDialogStatus')){
        const vidTotal=curData?.videos?.length || 0;
        $('swDialogStatus').textContent=n?`Đang chọn ${n}/${vidTotal} video (bấm "Nạp ${n} video đã chọn" để quét SSD).`:(vidTotal?`Thư mục có ${vidTotal} video. Tích chọn video hoặc bấm "📁 Nạp cả thư mục đang mở".`:'Chưa có video trong thư mục này — mở thư mục con bên trái hoặc chọn ổ đĩa phía trên.');
      }
    };
    const renderBrowserLists=()=>{
      const folders=filteredFolders(),videos=filteredVideos();
      $('swDiskFolderCount').textContent=String(folders.length);
      $('swDiskVideoCount').textContent=`${selectedPaths.size}/${videos.length} chọn`;
      $('swDiskFolderList').innerHTML=folders.length
        ?folders.map(f=>`<div class="sw-disk-folder-row"><button type="button" class="sw-disk-folder-btn" data-disk-open="${esc(f.path)}" title="${esc(f.path)}">📁 ${esc(f.name)}</button><button type="button" class="sw-disk-folder-add" data-disk-sub="${esc(f.path)}" title="Nạp tất cả video trong thư mục này">+ Nạp</button></div>`).join('')
        :'<div class="sw-disk-empty">Không có thư mục con.</div>';
      $('swDiskVideoList').innerHTML=videos.length
        ?videos.map((v,idx)=>{
          const sel=selectedPaths.has(v.path);
          return `<button type="button" class="sw-disk-video-row ${sel?'is-selected':''}" data-disk-video="${esc(v.path)}" data-disk-idx="${idx}" title="${esc(v.name)}"><span class="sw-disk-check">${sel?'✓':''}</span><span class="sw-disk-vname">${esc(v.name)}</span><span class="sw-tag">${esc(v.ext)}</span><span class="sw-disk-meta">${formatMb(v.size_bytes)} · ${formatTime(v.mtime_ms)}</span></button>`;
        }).join('')
        :'<div class="sw-disk-empty">Không có video nào trong thư mục này.</div>';
      syncConfirm();
    };
    const loadDir=async(dirPath='')=>{
      if($('swDialogStatus'))$('swDialogStatus').textContent='Đang mở thư mục…';
      try{
        const res=await request('browse-local',dirPath?{dir:dirPath}:{});
        curData=res;
        selectedPaths.clear();
        lastIdx=-1;
        if(res.preselect_file)selectedPaths.add(res.preselect_file);
        $('swDiskPathInput').value=res.current_dir || '';
        $('swDiskUpBtn').disabled=!res.parent_path;
        const pills=[
          ...(res.drives || []).map(d=>`<button type="button" class="sw-disk-pill ${(res.current_dir||'').startsWith(d.path)?'is-active':''}" data-disk-open="${esc(d.path)}">💾 ${esc(d.label)}</button>`),
          ...(res.bookmarks || []).map(b=>`<button type="button" class="sw-disk-pill ${res.current_dir===b.path?'is-active':''}" data-disk-open="${esc(b.path)}">⭐ ${esc(b.label)}</button>`),
        ];
        $('swDiskBookmarks').innerHTML=pills.join('');
        $('swDiskCrumbs').innerHTML=(res.breadcrumbs || []).map((c,i)=>`${i?'<span>›</span>':''}<button type="button" class="sw-disk-crumb" data-disk-open="${esc(c.path)}">${esc(c.label)}</button>`).join('');
        renderBrowserLists();
      }catch(error){
        if($('swDialogStatus'))$('swDialogStatus').textContent=error.message;
      }
    };

    rootEl.addEventListener('click',async event=>{
      const openBtn=event.target.closest('[data-disk-open]');
      if(openBtn){await loadDir(openBtn.dataset.diskOpen);return;}
      const subBtn=event.target.closest('[data-disk-sub]');
      if(subBtn){
        try{await pickLocalSources('files',[subBtn.dataset.diskSub]);closeDialog();}
        catch(error){if($('swDialogStatus'))$('swDialogStatus').textContent=error.message;}
        return;
      }
      const vidBtn=event.target.closest('[data-disk-video]');
      if(vidBtn){
        const p=vidBtn.dataset.diskVideo,idx=Number(vidBtn.dataset.diskIdx),videos=filteredVideos();
        if(event.shiftKey && lastIdx>=0 && idx>=0){
          const lo=Math.min(lastIdx,idx),hi=Math.max(lastIdx,idx);
          const targetVal=!selectedPaths.has(p);
          for(let k=lo;k<=hi;k++){if(targetVal)selectedPaths.add(videos[k].path);else selectedPaths.delete(videos[k].path);}
        }else{
          selectedPaths.has(p)?selectedPaths.delete(p):selectedPaths.add(p);
        }
        lastIdx=idx;
        renderBrowserLists();
        return;
      }
      const actBtn=event.target.closest('[data-disk-act]');
      if(!actBtn)return;
      const act=actBtn.dataset.diskAct;
      if(act==='up' && curData?.parent_path)await loadDir(curData.parent_path);
      else if(act==='go')await loadDir($('swDiskPathInput').value.trim());
      else if(act==='select-all'){filteredVideos().forEach(v=>selectedPaths.add(v.path));renderBrowserLists();}
      else if(act==='select-none'){selectedPaths.clear();lastIdx=-1;renderBrowserLists();}
      else if(act==='import-folder'){
        const targetDir=($('swDiskPathInput').value.trim() || curData?.current_dir || '');
        if(!targetDir)return;
        actBtn.disabled=true;
        try{await pickLocalSources('files',[targetDir]);closeDialog();}
        catch(error){if($('swDialogStatus'))$('swDialogStatus').textContent=error.message;}
        finally{actBtn.disabled=false;}
      }
    });
    $('swDiskPathInput').addEventListener('keydown',async e=>{if(e.key==='Enter'){e.preventDefault();await loadDir(e.target.value.trim());}});
    $('swDiskSearch').addEventListener('input',e=>{filterQuery=e.target.value;renderBrowserLists();});
    $('swDiskSort').addEventListener('change',e=>{sortBy=e.target.value;renderBrowserLists();});
    await loadDir();
  }
  function mergeScannedLocalItems(res,{extraSuffix=''}={}){
    const items=res.items || [];
    let addedCount=0,attachedCount=0,reusedCount=0;
    const addedHashes=[];
    for(const item of items){
      const existingRow=draft.rows.find(r=>r.sha256===item.sha256);
      if(existingRow){
        existingRow.local_ready=true;
        if(item.thumbnail_url && !existingRow.thumbnail_url)existingRow.thumbnail_url=item.thumbnail_url;
        if(item.preview_gif_url && !existingRow.preview_gif_url)existingRow.preview_gif_url=item.preview_gif_url;
        if(item.media_url && !existingRow.media_url)existingRow.media_url=item.media_url;
        if(item.duration_us && !existingRow.duration_us)existingRow.duration_us=item.duration_us;
        selected.add(item.sha256);
        attachedCount++;
        continue;
      }
      if(draft.rows.length>=500)throw new Error('Mỗi giỏ tối đa 500 video.');
      if(item.existing){
        draft.rows.push({...serverRow(item),local_ready:true});
        reusedCount++;
      }else{
        draft.rows.push({
          sha256:item.sha256,
          file_name:item.file_name,
          size_bytes:item.size_bytes,
          duration_us:item.duration_us || 0,
          existing:false,
          local_ready:true,
          revision:item.revision || 0,
          state:'new',
          metadata:normalizeMeta(item.metadata || emptyMeta()),
          original:null,
          classified:false,
          thumbnail_url:item.thumbnail_url || '',
          preview_gif_url:item.preview_gif_url || '',
          media_url:item.media_url || '',
          affected_contents:[],
        });
      }
      selected.add(item.sha256);
      addedHashes.push(item.sha256);
      addedCount++;
    }
    if(addedHashes.length){
      draft.removed_hashes=(draft.removed_hashes || []).filter(sha=>!addedHashes.includes(sha));
    }
    if(!draft.primary_sku_id){
      const active=activeSkuIds(),classifiedRows=draft.rows.filter(r=>r.metadata?.sku_id&&active.has(r.metadata.sku_id));
      if(classifiedRows.length)draft.primary_sku_id=inferPrimarySku(classifiedRows);
    }
    if(addedCount>0){
      changed();
      window.SunnyModes?.syncBasketHashes?.(draft.content_id,draft.rows.map(r=>r.sha256));
    }else{
      persist();
    }
    const scanSec=Number(res.scan_seconds ?? 0).toFixed(2);
    const parts=[];
    if(addedCount)parts.push(`Đã nhận ${addedCount} video trực tiếp từ ổ đĩa trong ${scanSec}s (0 byte qua trình duyệt)`);
    if(reusedCount)parts.push(`${reusedCount} video có sẵn tự điền nhãn từ kho`);
    if(attachedCount)parts.push(`${attachedCount} video đã có trong giỏ`);
    const msg=(parts.join(' · ')||'Đã đồng bộ video cục bộ.')+(extraSuffix || '. Anh có thể phân loại SKU/biến thể/đoạn bên dưới hoặc bấm Xác nhận dùng B-roll này ngay.');
    announce(msg,'success',100);
    window.showToast?.('✓ '+msg);
  }
  async function computeSampleHeadTailHash(file){
    const chunk=32768;
    let bytes;
    if(file.size<=chunk*2){
      bytes=new Uint8Array(await file.arrayBuffer());
    }else{
      const [headBuf,tailBuf]=await Promise.all([
        file.slice(0,chunk).arrayBuffer(),
        file.slice(file.size-chunk,file.size).arrayBuffer(),
      ]);
      bytes=new Uint8Array(headBuf.byteLength+tailBuf.byteLength);
      bytes.set(new Uint8Array(headBuf),0);
      bytes.set(new Uint8Array(tailBuf),headBuf.byteLength);
    }
    if(!window.crypto?.subtle?.digest)throw new Error('Trình duyệt thiếu WebCrypto SHA-256.');
    const digest=await window.crypto.subtle.digest('SHA-256',bytes);
    return Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');
  }
  async function ingestNativePickedFiles(fileList,searchRoots=null){
    if(!draft || sourceLocked())return;
    const validFiles=[...fileList].filter(f=>/\.(mp4|mov|mkv|webm|avi|m4v)$/i.test(f.name) && f.size>0 && f.size<=8*1024**3);
    if(!validFiles.length){announce('Không tìm thấy video hợp lệ (.mp4, .mov, .mkv, .webm, .avi, .m4v).','error',0);return;}
    if(validFiles.length>500)throw new Error('Mỗi lần chọn tối đa 500 video.');
    adding=true;
    const targetDraft=draft,targetRoot=live.project_root;
    renderWorkspace();
    announce(`Đang nhận diện ${validFiles.length} video từ cửa sổ Windows (0s upload)…`,'',25);
    let unmatchedFiles=[];
    try{
      const descriptors=await Promise.all(validFiles.map(async f=>({
        name:f.name,
        size_bytes:f.size,
        last_modified_ms:f.lastModified || 0,
        relative_path:f._relativePath || f.webkitRelativePath || '',
        sample_hash:await computeSampleHeadTailHash(f),
      })));
      const res=await request('resolve-local',{
        files:descriptors,
        ...(Array.isArray(searchRoots)&&searchRoots.length?{search_roots:searchRoots}:{}),
      });
      if(draft!==targetDraft || live.project_root!==targetRoot)throw new Error('Ngữ cảnh bài đã đổi. Chọn lại video trong bài đúng.');
      const unmatchedSet=new Set(res.unmatched_indices || []);
      unmatchedFiles=validFiles.filter((_,idx)=>unmatchedSet.has(idx));
      if((res.items || []).length){
        mergeScannedLocalItems(res,{extraSuffix:unmatchedFiles.length?` · Đang chuyển dự phòng ${unmatchedFiles.length} tệp ngoài danh mục`:undefined});
      }
    }finally{
      adding=false;
      renderWorkspace();
    }
    if(unmatchedFiles.length){
      await addFiles(unmatchedFiles);
    }
  }
  async function pickNativeFolderViaBrowser(){
    if(!draft || sourceLocked())return;
    if(typeof window.showDirectoryPicker!=='function'){
      $('swLocalFolderInput')?.click();
      return;
    }
    let dirHandle;
    try{
      dirHandle=await window.showDirectoryPicker({mode:'read'});
    }catch(error){
      if(error?.name==='AbortError')return;
      $('swLocalFolderInput')?.click();
      return;
    }
    const collected=[];
    async function walkDir(handle,prefix){
      for await(const entry of handle.values()){
        if(!entry?.name || entry.name.startsWith('.'))continue;
        const rel=prefix?`${prefix}/${entry.name}`:entry.name;
        if(entry.kind==='directory'){
          await walkDir(entry,rel);
        }else if(entry.kind==='file' && /\.(mp4|mov|mkv|webm|avi|m4v)$/i.test(entry.name)){
          const f=await entry.getFile();
          if(f.size>0 && f.size<=8*1024**3){
            try{Object.defineProperty(f,'_relativePath',{value:rel,configurable:true});}catch{f._relativePath=rel;}
            collected.push(f);
            if(collected.length>500)throw new Error('Thư mục có quá 500 video; hãy chọn thư mục con nhỏ hơn.');
          }
        }
      }
    }
    await walkDir(dirHandle,dirHandle.name || '');
    if(!collected.length){
      announce('Không tìm thấy video hợp lệ (.mp4, .mov, .mkv, .webm, .avi, .m4v) trong thư mục vừa chọn.','error',0);
      return;
    }
    await ingestNativePickedFiles(collected);
  }
  async function pickLocalSources(mode='files',explicitPaths=null){
    if(window.SunnyUiInspector?.getState?.().previewMode){window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');return;}
    if(!draft || sourceLocked())return;
    adding=true;
    const targetDraft=draft,targetRoot=live.project_root;
    renderWorkspace();
    announce(mode==='folder'?'Đang mở hộp thoại chọn thư mục & quét siêu tốc trên ổ đĩa…':'Đang mở hộp thoại chọn video & băm SHA-256 đa luồng trên ổ đĩa…','',20);
    try{
      const payload=Array.isArray(explicitPaths)?{mode,paths:explicitPaths}:{mode};
      const res=await request('pick-local',payload);
      if(res.cancelled){announce('Đã hủy chọn tệp.','',0);return;}
      if(draft!==targetDraft || live.project_root!==targetRoot)throw new Error('Ngữ cảnh bài đã đổi. Chọn lại video trong bài đúng.');
      mergeScannedLocalItems(res);
    }finally{
      adding=false;
      renderWorkspace();
    }
  }
  async function refresh(signal){
    const root=live.project_root,day=live.production_date;
    try{
      const response=await fetch('/api/state?'+new URLSearchParams({project_root:root,production_date:day}),{signal});const next=await response.json();if(!response.ok || !next.ok)throw new Error(next.error || 'Chưa tải được kho.');
      if(live.project_root!==root||live.production_date!==day||$('shootDateInput').value!==day||next.project_root!==root||next.production_date!==day)throw new Error('Ngày hoặc dự án đã đổi. Mở lại hồ sơ để đồng bộ đúng nguồn.');
      live=next;source=next.source_workspace;if(typeof renderLiveEditorState==='function')renderLiveEditorState(next);else render(next);
    }catch(error){
      if(!isSourceNetworkError(error))throw error;
      reportSourceTransfer({phase:'state',name:error.name,message:error.message});
      throw new Error('Kết nối tải hồ sơ bị gián đoạn [S-STATE]. Bản nháp và phần đã nhận vẫn giữ nguyên; kiểm tra lại kết nối Editor.');
    }
  }
  function resolveSourceConflicts(conflicts){
    return new Promise(resolve=>{
      showDialog('Nguồn đã thay đổi ở máy khác',`<p class="sw-caption">Chỉ các mục xung đột cần anh chọn. Các chỉnh sửa khác và video mới trên máy vẫn được giữ; chưa ghi gì lên NAS.</p><div class="sw-sync-conflicts">${conflicts.map((c,index)=>`<fieldset><legend>${esc(c.title)}</legend><label><input type="radio" name="swSync${index}" data-sync-choice="${index}" value="local"><span><strong>Giữ bản trên máy này</strong><small>${esc(c.local)}</small></span></label><label><input type="radio" name="swSync${index}" data-sync-choice="${index}" value="remote"><span><strong>Dùng bản mới từ NAS</strong><small>${esc(c.remote)}</small></span></label></fieldset>`).join('')}</div>`,()=>{
        const decisions={};conflicts.forEach((c,index)=>{const input=dialog.querySelector('[data-sync-choice="'+index+'"]:checked');if(!input)throw new Error('Chọn cách xử lý cho từng mục trước khi tiếp tục.');decisions[c.key]=input.value;});
        dialogResolve=null;resolve(decisions);return true;
      },'Áp dụng lựa chọn vào nháp');dialogResolve=resolve;
    });
  }
  function syncSources({fetchLatest=true,resume=false,notify=false}={}){
    if(window.SunnyUiInspector?.getState?.().previewMode)return Promise.resolve(false);
    if(syncPromise)return syncPromise;
    if(!draft||busy||adding)return Promise.resolve(false);
    if(draft.import_id&&!resume){syncMessage='Có lô đang dở · bấm Tiếp tục / kiểm tra lô để giữ tiến độ tải';syncKind='';renderWorkspace();return Promise.resolve(true);}
    const initial=draft,dateInput=$('shootDateInput'),wasDisabled=dateInput.disabled;
    syncing=true;dateInput.disabled=true;syncMessage='Đang đồng bộ nguồn từ NAS…';syncKind='';renderWorkspace();
    syncPromise=(async()=>{
      if(fetchLatest)await refresh(AbortSignal.timeout(45000));
      if(draft!==initial||!packet())throw new Error('Hồ sơ đã thay đổi hoặc bị gỡ ở máy khác. Bản nháp trên máy vẫn được giữ; chọn lại hồ sơ để tiếp tục.');
      if(packet().script_hash!==draft.script_hash&&!await ask('Kịch bản đã có bản mới', '<p>Dùng nội dung mới để kiểm tra nguồn trước khi gửi? Các video và nhãn đang chỉnh được giữ nguyên trong bản nháp.</p>','Dùng kịch bản mới')){syncMessage='Chưa nhận kịch bản mới · nháp được giữ nguyên';syncKind='warn';return false;}
      let plan=planSourceSync(draft,live);
      if(plan.conflicts.length){const decisions=await resolveSourceConflicts(plan.conflicts);if(!decisions){syncMessage='Còn xung đột chưa xử lý · nháp được giữ nguyên';syncKind='warn';return false;}plan=planSourceSync(draft,live,decisions);}
      if(plan.conflicts.length)throw new Error('Còn mục cần xác nhận trước khi gửi nguồn.');
      if(plan.draft.rows.length>500)throw new Error('Giỏ sau đồng bộ vượt 500 video. Giữ nguyên nháp; gỡ bớt nguồn trước khi thử lại.');
      draft=plan.draft;if(!persist())throw new Error('Đã giữ dữ liệu trong trang nhưng chưa lưu được nháp. Giữ trang mở và thử lưu lại.');
      const available=new Set(draft.rows.map(row=>row.sha256));selected=new Set([...selected].filter(sha=>available.has(sha)));
      syncMessage=(plan.changed?'Đã cập nhật nguồn từ NAS':'Đã kiểm tra nguồn mới nhất')+' · giữ chỉnh sửa nháp';syncKind='success';if(notify)announce(syncMessage,'success');
      return true;
    })().catch(error=>{syncMessage=error.name==='TimeoutError'?'Đồng bộ quá thời gian · nháp vẫn giữ nguyên, thử lại ở Tùy chọn':error.message;syncKind='error';announce(syncMessage,'error');return false;}).finally(()=>{syncing=false;syncPromise=null;dateInput.disabled=wasDisabled;renderWorkspace();renderLibrary();});
    return syncPromise;
  }
  async function submit(){
    if(window.SunnyUiInspector?.getState?.().previewMode){window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');return;}
    if(sourceLocked()||!draft)return;submitting=true;renderWorkspace();
    try{
      const initial=draft,resumable=draft.import_id?await sourceImportRequest(live.project_root,draft.import_id,false,announce):null;
      if(draft!==initial)return;
      if(!['committing','committed'].includes(resumable?.status)&&!await syncSources({resume:true}))return;
      const p=packet();if(!p)throw new Error('Chọn kịch bản đang có trong ngày làm việc.');
      if(!draft.rows.length)throw new Error('Giỏ chưa có video. Chọn nguồn cho hồ sơ trước khi xác nhận.');
      const activeIds=activeSkuIds();
      let autoPickedSku=false,autoClassifiedCount=0;
      if(!draft.primary_sku_id||!activeIds.has(draft.primary_sku_id)){
        const inferred=inferPrimarySku(draft.rows);
        if(!inferred)throw new Error('Dự án chưa có sản phẩm (SKU) đang hoạt động. Thêm ít nhất 1 SKU trong Kho video trước khi xác nhận B-roll.');
        draft.primary_sku_id=inferred;autoPickedSku=true;
      }
      if(p.script_hash!==draft.script_hash&&!resumable)throw new Error('Kịch bản vừa thay đổi. Xác nhận lại nguồn để nhận nội dung mới.');
      draft.rows.forEach(r=>{
        if(!r.classified||!r.metadata.sku_id||!activeIds.has(r.metadata.sku_id)){
          r.metadata={...r.metadata,sku_id:draft.primary_sku_id};
          r.classified=true;
          autoClassifiedCount++;
        }
      });
      if(autoPickedSku||autoClassifiedCount>0){changed();renderWorkspace();}
      const updates=draft.rows.filter(r=>r.existing&&!same(r.metadata,r.original)),newRows=draft.rows.filter(r=>!r.existing),other=draft.rows.filter(r=>r.metadata.sku_id!==draft.primary_sku_id);
      if(!draft.import_id){
        const autoNotice=(autoPickedSku||autoClassifiedCount>0)?`<p class="sw-notice">Tự động gán sản phẩm mặc định <strong>${esc(skuName(draft.primary_sku_id))}</strong>${autoClassifiedCount?` cho ${autoClassifiedCount} video mới chưa phân loại`:''} (anh có thể đổi lại ở mục Phân loại sản phẩm SKU nếu muốn).</p>`:'';
        const directNote=(newRows.length && newRows.every(r=>r.local_ready))?' (đọc thẳng từ ổ đĩa máy này · bỏ qua bước tải qua trình duyệt)':'';
        const body=`<p><strong>${newRows.length}</strong> video mới sẽ được chuyển lên NAS${directNote}; <strong>${draft.rows.length-newRows.length}</strong> video đã có sẽ được dùng lại.</p><p>Sản phẩm chính của bài: <strong>${esc(skuName(draft.primary_sku_id))}</strong>.</p>${autoNotice}${other.length?`<p class="sw-notice">${other.length} video khác sản phẩm chính vẫn lưu trong kho nhưng không tự được dùng dựng bài một sản phẩm này.</p>`:''}${updates.length?'<h3>Nhãn kho chung sẽ thay đổi</h3>'+diffHTML(updates.map(row=>({row,metadata:row.metadata}))):''}<p class="sw-small">Xác nhận tại đây cũng lưu sản phẩm của bài. Không cần sang màn hình khác xác nhận lần nữa.</p>`;
        if(!await ask('Kiểm tra trước khi gửi NAS',body,'Xác nhận & bắt đầu'))return;
      }
      busy=true;renderWorkspace();
      try{
        let imported;
        if(draft.import_id)imported=await sourceImportRequest(live.project_root,draft.import_id,false,announce);
        else{imported=await request('prepare',{content_id:draft.content_id,script_hash:draft.script_hash,primary_sku_id:draft.primary_sku_id,expected_intent_revision:draft.expected_intent_revision,expected_links_revision:draft.expected_links_revision,confirmed:true,items:draft.rows.map(r=>({sha256:r.sha256,file_name:r.file_name,size_bytes:r.size_bytes,expected_revision:r.revision,decision:r.existing?(same(r.metadata,r.original)?'keep':'update'):'new',metadata:r.metadata,confirm_update:r.existing&&!same(r.metadata,r.original)}))});draft.import_id=imported.id;persist();}
        if(imported.status!=='committed' && imported.status!=='committing'){
          imported=await transferSourceFiles(imported,{projectRoot:live.project_root,getFile:sha=>files.get(sha),fileName:sha=>draft.rows.find(row=>row.sha256===sha)?.file_name || sha,onProgress:(sent,total,current)=>announce('Đang chuyển '+(draft.rows.find(row=>row.sha256===current.sha256)?.file_name || 'video')+' · '+current.index+'/'+current.count+' · '+Math.round(total?sent/total*100:100)+'%. Phần đã nhận được giữ lại.','',total?sent/total*80:80),onRetry:announce});
          if(!['committing','committed'].includes(imported.status))imported=await sourceImportRequest(live.project_root,imported.id,true,announce);
        }
        while(imported.status==='committing'){announce(imported.phase,'',90);await new Promise(r=>setTimeout(r,1100));imported=await sourceImportRequest(live.project_root,imported.id,false,announce);}
        if(imported.status!=='committed')throw new Error(imported.error || 'Lô chưa hoàn tất; có thể tiếp tục, không cần tải lại phần đã nhận.');
        lastUndo=(imported.result?.changed || []).filter(c=>updates.some(r=>r.sha256===c.sha256));localStorage.removeItem(key());const id=draft.content_id;draft=null;await refresh();loadDraft(id);persist();window.SunnyWorkflow?.invalidate?.({checkNow: true});const okMsg='Đã lưu '+(imported.result?.new_count || 0)+' video mới, tận dụng '+(imported.result?.reused_count || 0)+' video có sẵn. Sản phẩm và giỏ nguồn của bài đã được xác nhận.';announce(okMsg,'success',100);window.showToast?.('✓ '+okMsg+' Sẵn sàng dựng!');
      }finally{busy=false;renderWorkspace();renderLibrary();}
    }finally{submitting=false;renderWorkspace();}
  }
  function libraryTargetContext(hashes){
    return {project_root:live.project_root,production_date:live.production_date,hashes:unique(hashes),state:live,content_id:'',sequence:0,loading:false,submitting:false,controller:null};
  }
  function addLibrary(hashes){
    if(window.SunnyUiInspector?.getState?.().previewMode){window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');return;}
    if(sourceLocked())return;
    const target=libraryTargetContext(hashes),dayLabel=day=>day.split('-').reverse().join('/');
    if(!target.hashes.length){showDialog('Chọn video trước', '<p>Bấm vào các card video trong Thư viện, rồi chọn “Đưa vào bài”.</p>');return;}
    const dates=unique([target.production_date,...(live.available_dates || [])]).sort().reverse();
    showDialog('Chọn hồ sơ nhận video',`<p class="sw-caption"><strong>${target.hashes.length} video đã chọn.</strong> Chọn đúng ngày và hồ sơ cần nhận; chưa đưa vào bài nào cho đến khi anh xác nhận.</p><div class="sw-target-filters"><label class="sw-field"><span>Ngày của hồ sơ</span><select id="swTargetDate">${dates.map(day=>`<option value="${esc(day)}" ${day===target.production_date?'selected':''}>${esc(dayLabel(day))}${day===target.production_date?' · đang xem':''}</option>`).join('')}</select></label><label class="sw-field"><span>Tìm hồ sơ</span><input id="swTargetSearch" type="search" placeholder="Tên bài hoặc nội dung kịch bản…"></label></div><p class="sw-small" id="swTargetCount" role="status"></p><div class="sw-target-list" id="swTargetList" role="radiogroup" aria-label="Hồ sơ nhận video" aria-describedby="swTargetSummary"></div><p class="sw-notice" id="swTargetSummary" role="status">Chọn một hồ sơ để tiếp tục.</p><p class="sw-small">Video và nhãn gốc giữ nguyên. Bước này chỉ đưa vào giỏ hồ sơ trên trình duyệt; kiểm tra rồi bấm “Xác nhận & gửi lên NAS” để lưu nguồn của bài.</p>`,async()=>{
      if(target.submitting)return false;
      if(sourceLocked())throw new Error('Chờ xử lý nguồn hiện tại hoàn tất trước khi đưa video vào bài.');
      if(target.loading||!target.content_id||!target.state?.contents.some(p=>p.content_id===target.content_id))throw new Error('Chọn hồ sơ nhận video trước khi xác nhận.');
      if(live.project_root!==target.project_root)throw new Error('Dự án đã thay đổi. Đóng hộp này và chọn lại video trong đúng thư viện.');
      target.submitting=true;dateInput.disabled=true;searchInput.disabled=true;list.querySelectorAll('input').forEach(input=>input.disabled=true);
      try{
        if(target.production_date!==live.production_date){
          if(!persist())throw new Error('Chưa lưu được giỏ bài đang mở. Giữ trang mở và thử lại sau khi giải phóng bộ nhớ trình duyệt.');
          $('shootDateInput').value=target.production_date;await selectEditorWorkingDate();
        }
        if(!dialog.open||$('swTargetList')!==list)return false;
        const p=live.contents.find(p=>p.content_id===target.content_id);
        if(live.project_root!==target.project_root||live.production_date!==target.production_date||!p)throw new Error('Hồ sơ đã thay đổi hoặc chưa tải được ngày đã chọn. Chọn lại ngày và hồ sơ để thử lại.');
        const items=target.hashes.map(sha=>source.items.find(item=>item.sha256===sha));
        if(items.some(item=>!item))throw new Error('Một video không còn trong thư viện hiện tại. Đóng hộp này, tải lại kho rồi chọn lại.');
        if(draft?.content_id!==p.content_id){
          if(!persist())throw new Error('Chưa lưu được giỏ bài đang mở. Giữ trang mở và thử lại sau khi giải phóng bộ nhớ trình duyệt.');
          pauseProfileAudio();loadDraft(p.content_id);
        }
        const additions=items.filter(item=>!draft.rows.some(row=>row.sha256===item.sha256));
        draft.rows.push(...additions.map(serverRow));
        if(!draft.primary_sku_id)draft.primary_sku_id=inferPrimarySku(draft.rows);
        if(additions.length){draft.import_id=null;draft.removed_hashes=(draft.removed_hashes || []).filter(sha=>!target.hashes.includes(sha));}
        if(!persist())throw new Error('Giỏ video vẫn đang giữ trong trang này nhưng chưa lưu được nháp. Giữ trang mở và thử lại.');
        target.hashes.forEach(sha=>{selected.add(sha);libSelected.delete(sha);});
        try{sessionStorage.setItem(activeProfileKey(),p.content_id);}catch{}
        renderWorkspace();renderLibrary();showWorkspace();
        announce('Đã đưa '+additions.length+' video vào giỏ “'+(p.title || p.audio_name || 'Kịch bản')+'”.'+(items.length>additions.length?' '+(items.length-additions.length)+' video đã có sẵn, không thêm trùng.':'')+' Kiểm tra rồi xác nhận nguồn để lưu lên NAS.','success');
        requestAnimationFrame(()=>$('sw-profile-'+p.content_id)?.focus({preventScroll:true}));
        setTimeout(()=>{if(draft?.content_id===p.content_id&&!sourceLocked()&&!dialog.open)syncSources().then(()=>$('sw-profile-'+p.content_id)?.focus({preventScroll:true}));},0);
        return true;
      }finally{target.submitting=false;if(dialog.open&&$('swTargetList')===list){dateInput.disabled=false;searchInput.disabled=false;renderTargets();}}
    },'Đưa vào hồ sơ');
    const list=$('swTargetList'),dateInput=$('swTargetDate'),searchInput=$('swTargetSearch'),summary=$('swTargetSummary'),confirm=dialog.querySelector('[data-sw="dialog-confirm"]');
    function renderTargets(){
      const contents=target.state?.contents || [],query=searchInput.value.trim().toLocaleLowerCase('vi');
      const rows=contents.filter(p=>[p.title,p.audio_name,p.script_preview].join(' ').toLocaleLowerCase('vi').includes(query));
      list.setAttribute('aria-busy',String(target.loading));
      $('swTargetCount').textContent=target.loading?'Đang tải hồ sơ…':rows.length+'/'+contents.length+' hồ sơ · '+dayLabel(target.production_date);
      list.innerHTML=target.loading?'<p class="sw-target-empty">Đang đọc hồ sơ của ngày đã chọn…</p>':rows.map(p=>{
        const basket=p.content_id===draft?.content_id?draft:storedDraft(p.content_id),count=basket?.rows.length ?? target.state.source_workspace?.links?.[p.content_id]?.source_hashes?.length ?? target.state.product_scope?.intents?.[p.content_id]?.record?.intent?.source_hashes?.length ?? 0;
        return `<label class="sw-target-profile"><input type="radio" name="sw-target-content" value="${esc(p.content_id)}" ${target.content_id===p.content_id?'checked':''}><span class="sw-target-copy"><strong>${esc(p.title || p.audio_name || 'Kịch bản')}</strong><span>${esc(p.script_preview || 'Chưa có nội dung kịch bản.')}</span><small>${p.has_audio!==false?'Có audio':'Chờ audio'} · ${count} video trong giỏ${p.content_id===draft?.content_id?' · hồ sơ đang mở':''}</small></span>${icon('check')}</label>`;
      }).join('') || `<p class="sw-target-empty">${contents.length?'Không có hồ sơ khớp từ khóa.':'Ngày này chưa có hồ sơ. Chọn ngày khác hoặc tạo kịch bản ở Content.'}</p>`;
      updateTargetSummary();
    }
    function updateTargetSummary(){
      const p=target.state?.contents.find(p=>p.content_id===target.content_id);
      confirm.disabled=target.loading||target.submitting||!p;
      if(!p){summary.textContent='Chọn một hồ sơ để tiếp tục.';return;}
      const basket=p.content_id===draft?.content_id?draft:storedDraft(p.content_id),links=target.state.source_workspace?.links?.[p.content_id],intent=target.state.product_scope?.intents?.[p.content_id]?.record?.intent,existing=new Set(basket?.rows.map(row=>row.sha256) || links?.source_hashes || intent?.source_hashes || []);
      const duplicates=target.hashes.filter(sha=>existing.has(sha)).length;
      const sku=basket?.primary_sku_id ?? intent?.primary_sku_id;
      const other=sku?target.hashes.filter(sha=>source.items.find(item=>item.sha256===sha)?.metadata.sku_id!==sku).length:0;
      summary.textContent='Nhận vào “'+(p.title || p.audio_name || 'Kịch bản')+'” · '+dayLabel(target.production_date)+': '+(target.hashes.length-duplicates)+' video mới trong giỏ'+(duplicates?', '+duplicates+' đã có sẵn (không thêm trùng)':'')+'.'+(other?' '+other+' video khác sản phẩm chính; giữ nhãn gốc, không tự dùng sai sản phẩm.':'');
    }
    list.addEventListener('change',event=>{if(event.target.name!=='sw-target-content')return;target.content_id=event.target.value;updateTargetSummary();});
    searchInput.addEventListener('input',renderTargets);
    dateInput.addEventListener('change',async()=>{
      target.controller?.abort();target.content_id='';target.production_date=dateInput.value;target.state=null;target.loading=true;searchInput.value='';const sequence=++target.sequence;renderTargets();
      target.controller=new AbortController();
      try{
        const response=await fetch('/api/state?'+new URLSearchParams({project_root:target.project_root,production_date:target.production_date,auto_date:'0'}),{signal:target.controller.signal});
        const state=await response.json();if(!dialog.open||$('swTargetList')!==list||sequence!==target.sequence)return;
        if(!response.ok||!state.ok||state.project_root!==target.project_root||state.production_date!==target.production_date)throw new Error(state.error || 'Chưa tải được hồ sơ. Chọn lại ngày để thử lại.');
        target.state=state;$('swDialogStatus').textContent='';
      }catch(error){if(error.name==='AbortError'||sequence!==target.sequence||$('swTargetList')!==list)return;$('swDialogStatus').textContent=error.message;}
      finally{if(dialog.open&&$('swTargetList')===list&&sequence===target.sequence){target.loading=false;renderTargets();}}
    });
    dialog.addEventListener('close',()=>target.controller?.abort(),{once:true});
    renderTargets();
  }
  function openLibraryPickerDialog(){
    if(sourceLocked()){announce('Đang xử lý nguồn của bài hiện tại; chờ hoàn tất trước khi lấy thêm video.','error');return;}
    if(!live||!source||!draft){announce('Chọn một kịch bản trước khi lấy video từ kho.','error');return;}
    const pkt=packet();
    const articleTitle=pkt?.title || pkt?.audio_name || 'Kịch bản đang chọn';
    const primarySku=draft.primary_sku_id || '';
    const pickerFilter={sku:primarySku,variant:'',attr:'',action:'',search:'',hideInBasket:false};
    const pickerSelected=new Set();
    const existingSet=()=>new Set((draft.rows || []).map(r=>r.sha256));
    const attrTerms=()=>source.terms.filter(t=>t.active && t.kind==='attribute' && t.group!=='quality');
    const actionTerms=()=>source.terms.filter(t=>t.active && t.kind==='action');
    const variantTerms=()=>source.terms.filter(t=>t.active && t.kind==='variant' && (!pickerFilter.sku || t.sku_id===pickerFilter.sku));

    const commitHashes=(hashes,keepOpen=false)=>{
      const inBasket=existingSet();
      const uniqueHashes=unique(hashes).filter(sha=>!inBasket.has(sha));
      const items=uniqueHashes.map(sha=>source.items.find(i=>i.sha256===sha)).filter(Boolean);
      if(!items.length){
        if($('swDialogStatus'))$('swDialogStatus').textContent='Các video này đã có sẵn trong giỏ bài.';
        return false;
      }
      draft.rows.push(...items.map(serverRow));
      if(!draft.primary_sku_id)draft.primary_sku_id=inferPrimarySku(draft.rows);
      draft.import_id=null;
      draft.removed_hashes=(draft.removed_hashes || []).filter(sha=>!uniqueHashes.includes(sha));
      uniqueHashes.forEach(sha=>{selected.add(sha);pickerSelected.delete(sha);});
      persist();
      window.SunnyModes?.syncBasketHashes?.(draft.content_id, draft.rows.map(r=>r.sha256));
      renderWorkspace();
      const otherCnt=primarySku?items.filter(i=>i.metadata.sku_id && i.metadata.sku_id!==primarySku).length:0;
      const msg='✓ Đã đưa '+items.length+' video từ Kho vào bài “'+articleTitle+'”.'+(otherCnt?' ('+otherCnt+' clip khác SKU chính — giữ nguyên nhãn gốc).':'');
      announce(msg,'success');
      window.showToast?.(msg);
      if(keepOpen){renderPickerGrid();return false;}
      return true;
    };

    const bodyHtml=`
      <div class="sw-lib-picker">
        <div class="sw-lib-picker-head">
          <div>
            <p class="sw-small" style="margin:0;">Đang lấy thẳng vào giỏ kịch bản (không rời trang · không cần mở tab Kho video):</p>
            <strong style="color:#f7efe0; font-size:14px;">${esc(articleTitle)}</strong>
            ${primarySku?`<span class="sw-tag" style="margin-left:6px; border-color:#e7ca96; color:#f3dfc1;">SKU chính: ${esc(skuName(primarySku))}</span>`:''}
          </div>
          <div class="sw-actions">
            ${primarySku?`<button type="button" class="sw-tax-pill is-active" id="swLibPickerSkuOnlyBtn" data-picker-act="toggle-sku-scope">🎯 Đúng SKU bài này</button>`:''}
            <button type="button" class="sw-tax-pill" id="swLibPickerAllSkuBtn" data-picker-act="all-skus">🌐 Tất cả SKU (${source.items.length})</button>
          </div>
        </div>

        <div class="sw-lib-picker-filters">
          <input type="search" id="swLibPickerSearch" placeholder="🔎 Tìm tên file, màu sắc, hành động, biến thể (hỗ trợ không dấu)…" aria-label="Tìm video trong kho">
          <select id="swLibPickerSku" aria-label="Lọc theo sản phẩm (SKU)"><option value="">Tất cả sản phẩm (SKU)</option>${skuOptions(pickerFilter.sku,false)}</select>
          <select id="swLibPickerVariant" aria-label="Lọc theo biến thể"></select>
          <select id="swLibPickerAction" aria-label="Lọc theo hành động quay"><option value="">Tất cả hành động</option>${actionTerms().map(a=>`<option value="${esc(a.name)}">${esc(a.name)}</option>`).join('')}</select>
        </div>

        <div class="sw-lib-picker-subbar">
          <div class="sw-tax-pills" id="swLibPickerAttrPills">
            <button type="button" class="sw-tax-pill is-active" data-picker-attr="">Tất cả thuộc tính</button>
            ${attrTerms().map(t=>`<button type="button" class="sw-tax-pill" data-picker-attr="${esc(t.group+'::'+t.name)}">${esc(t.name)}</button>`).join('')}
          </div>
          <label class="toggle-pill-3d" style="padding:4px 10px; font-size:11.5px; margin-left:auto;">
            <input type="checkbox" id="swLibPickerHideInBasket">
            <span>Ẩn video đã có trong giỏ bài này</span>
          </label>
        </div>

        <div class="sw-lib-picker-toolbar">
          <div class="sw-inline">
            <button type="button" class="btn-3d" style="padding:5px 10px; font-size:12px;" data-picker-act="select-all">Chọn tất cả đang lọc</button>
            <button type="button" class="btn-3d" style="padding:5px 10px; font-size:12px;" data-picker-act="select-none">Bỏ chọn</button>
            <button type="button" class="atelier-text-action" data-picker-act="reset-filters">Xóa bộ lọc</button>
            <small class="sw-small">Rê chuột xem nhanh · Bấm card chọn nhiều · Kéo vùng trống quét chọn</small>
          </div>
          <span class="badge-3d badge-stock" id="swLibPickerCount">0 kết quả · 0 đang chọn</span>
        </div>

        <div class="sw-grid sw-lib-picker-grid" id="swLibPickerGrid" tabindex="0" aria-label="Canvas chọn video từ Kho"></div>
      </div>`;

    showDialog('Canvas Lấy Video Từ Kho Vào Kịch Bản', bodyHtml, async()=>{
      if(!pickerSelected.size)throw new Error('Bấm chọn ít nhất 1 video (hoặc bấm "+ Vào bài" ngay trên từng thẻ video).');
      return commitHashes([...pickerSelected], false);
    }, 'Đưa vào bài này');

    const rootEl=dialog.querySelector('.sw-lib-picker');
    const gridEl=$('swLibPickerGrid');
    const confirmBtn=dialog.querySelector('[data-sw="dialog-confirm"]');

    function syncVariantSelect(){
      const vSel=$('swLibPickerVariant');if(!vSel)return;
      const list=variantTerms();
      if(pickerFilter.variant && !list.some(v=>v.id===pickerFilter.variant))pickerFilter.variant='';
      vSel.innerHTML='<option value="">Tất cả biến thể</option>'+list.map(v=>`<option value="${esc(v.id)}" ${v.id===pickerFilter.variant?'selected':''}>${esc(v.name)}</option>`).join('');
    }

    function filteredPickerItems(){
      const terms=librarySearchKey(pickerFilter.search).split(' ').filter(Boolean);
      const inBasket=existingSet();
      return source.items.filter(row=>{
        const meta=row.metadata, segments=meta.segments || [];
        if(pickerFilter.hideInBasket && inBasket.has(row.sha256))return false;
        if(pickerFilter.sku && meta.sku_id!==pickerFilter.sku)return false;
        if(pickerFilter.variant && ![meta,...segments].some(it=>it.variant_ids?.includes(pickerFilter.variant)))return false;
        if(pickerFilter.action && ![meta,...segments].some(it=>it.actions?.includes(pickerFilter.action)))return false;
        if(pickerFilter.attr){
          const [grp,val]=pickerFilter.attr.split('::');
          if(![meta,...segments].some(it=>it.attributes?.[grp]?.includes(val)))return false;
        }
        if(!terms.length)return true;
        const segTags=segments.flatMap(s=>[...(s.variant_ids||[]).map(termName),...Object.values(s.attributes||{}).flat(),...(s.actions||[])]);
        const hay=librarySearchKey([row.file_name,meta.sku_id,...tagged(meta),...segTags].join(' '));
        return terms.every(t=>hay.includes(t));
      });
    }

    function syncConfirmLabel(visibleCount){
      const n=pickerSelected.size;
      const badge=$('swLibPickerCount');
      if(badge)badge.textContent=`${visibleCount} video khớp · ${n} đang chọn`;
      if(confirmBtn){
        confirmBtn.disabled=n===0;
        confirmBtn.innerHTML=icon('check')+' '+(n?`Đưa ${n} video đã chọn vào bài này`:'Chọn video để đưa vào bài');
      }
      const skuOnlyBtn=$('swLibPickerSkuOnlyBtn'), allSkuBtn=$('swLibPickerAllSkuBtn');
      if(skuOnlyBtn)skuOnlyBtn.classList.toggle('is-active', !!primarySku && pickerFilter.sku===primarySku);
      if(allSkuBtn)allSkuBtn.classList.toggle('is-active', !pickerFilter.sku);
    }

    function renderPickerGrid(){
      window.SunnyQuickPreview?.stop();
      const items=filteredPickerItems(), inBasket=existingSet();
      if(!items.length){
        gridEl.innerHTML=`<div class="sw-empty">${icon('film')}<div><strong>Không tìm thấy video khớp bộ lọc</strong><p>${pickerFilter.sku?'Thử bấm <b>🌐 Tất cả SKU</b> hoặc xóa bớt bộ lọc để xem toàn kho.':'Thử đổi từ khóa hoặc xóa bộ lọc.'}</p></div></div>`;
        syncConfirmLabel(0);
        return;
      }
      gridEl.innerHTML=items.map(row=>{
        const already=inBasket.has(row.sha256);
        const isSel=!already && pickerSelected.has(row.sha256);
        const otherSku=primarySku && row.metadata.sku_id && row.metadata.sku_id!==primarySku;
        const badgeText=already?'✓ Đã có trong bài':otherSku?'⚠ Khác SKU chính':(states[row.state] || 'Sẵn sàng');
        const badgeCls=already?'in-basket':otherSku?'warn':'';
        return `<article class="sw-card ${isSel?'selected':''} ${already?'is-in-basket':''}" data-sha="${row.sha256}" data-gif-url="${esc(row.preview_gif_url || '')}" data-library="true">
          <button type="button" class="sw-card-select" data-picker-act="toggle-card" data-sha="${row.sha256}" aria-label="Chọn ${esc(row.file_name)}" aria-pressed="${isSel}" ${already?'disabled':''}></button>
          <div class="sw-thumb">
            ${row.thumbnail_url?`<img loading="lazy" src="${esc(row.thumbnail_url)}" alt="Khung hình ${esc(row.file_name)}" onerror="this.hidden=true">`:`<span class="sw-thumb-fallback">${icon('film')}<span>VIDEO</span></span>`}
            <span class="sw-selection-mark" aria-hidden="true">${icon('check')}</span>
            <span class="sw-quick-state" hidden></span>
            <span class="sw-duration">${row.duration_us?(row.duration_us/1e6).toFixed(1)+'s':'—'}</span>
          </div>
          <div class="sw-card-copy">
            <span class="sw-badge ${badgeCls}">${esc(badgeText)}</span>
            <h4 title="${esc(row.file_name)}">${esc(row.file_name)}</h4>
            <div class="sw-tags">${tagged(row.metadata).slice(0,5).map(t=>`<span class="sw-tag">${esc(t)}</span>`).join('')}${row.metadata.segments?.length?`<span class="sw-tag">${row.metadata.segments.length} đoạn</span>`:''}</div>
            <div class="sw-card-foot">
              ${already?`<span class="sw-small" style="color:#a8d8cb; font-weight:700;">✓ Đã gắn vào giỏ</span>`:`<button type="button" class="sw-picker-quick-add" data-picker-act="add-one" data-sha="${row.sha256}">+ Vào bài ngay</button>`}
            </div>
          </div>
        </article>`;
      }).join('');
      syncConfirmLabel(items.length);
    }

    function updatePickerSelectionOnly(){
      const inBasket=existingSet();
      gridEl.querySelectorAll('.sw-card').forEach(card=>{
        const sha=card.dataset.sha;
        const yes=!inBasket.has(sha) && pickerSelected.has(sha);
        card.classList.toggle('selected', yes);
        card.querySelector('.sw-card-select')?.setAttribute('aria-pressed', String(yes));
      });
      syncConfirmLabel(gridEl.querySelectorAll('.sw-card').length);
    }

    // Marquee drag-select inside Popup Canvas grid
    gridEl.addEventListener('pointerdown', event=>{
      if(event.target!==gridEl || event.pointerType==='touch')return;
      const inBasket=existingSet(), origin={x:event.clientX,y:event.clientY}, base=event.ctrlKey||event.metaKey?new Set(pickerSelected):new Set();
      const box=document.createElement('div');box.className='sw-marquee';gridEl.append(box);gridEl.setPointerCapture(event.pointerId);
      const move=e=>{
        const g=gridEl.getBoundingClientRect(),left=Math.min(origin.x,e.clientX),top=Math.min(origin.y,e.clientY),right=Math.max(origin.x,e.clientX),bottom=Math.max(origin.y,e.clientY);
        Object.assign(box.style,{left:(left-g.left+gridEl.scrollLeft)+'px',top:(top-g.top+gridEl.scrollTop)+'px',width:(right-left)+'px',height:(bottom-top)+'px'});
        pickerSelected.clear();base.forEach(s=>pickerSelected.add(s));
        gridEl.querySelectorAll('.sw-card').forEach(card=>{
          if(inBasket.has(card.dataset.sha))return;
          const r=card.getBoundingClientRect();
          if(r.left<right&&r.right>left&&r.top<bottom&&r.bottom>top)pickerSelected.add(card.dataset.sha);
        });
        updatePickerSelectionOnly();
      };
      const end=()=>{box.remove();gridEl.removeEventListener('pointermove',move);gridEl.removeEventListener('pointerup',end);gridEl.removeEventListener('pointercancel',end);};
      gridEl.addEventListener('pointermove',move);gridEl.addEventListener('pointerup',end);gridEl.addEventListener('pointercancel',end);
    });

    rootEl.addEventListener('click', event=>{
      const attrBtn=event.target.closest('[data-picker-attr]');
      if(attrBtn){
        pickerFilter.attr=attrBtn.dataset.pickerAttr;
        rootEl.querySelectorAll('[data-picker-attr]').forEach(b=>b.classList.toggle('is-active', b===attrBtn));
        renderPickerGrid();
        return;
      }
      const actBtn=event.target.closest('[data-picker-act]');
      if(!actBtn)return;
      const act=actBtn.dataset.pickerAct, sha=actBtn.dataset.sha;
      if(act==='toggle-card'){
        if(existingSet().has(sha))return;
        pickerSelected.has(sha)?pickerSelected.delete(sha):pickerSelected.add(sha);
        updatePickerSelectionOnly();
      }else if(act==='add-one'){
        commitHashes([sha], true);
      }else if(act==='toggle-sku-scope'){
        pickerFilter.sku=primarySku;
        $('swLibPickerSku').value=primarySku;
        syncVariantSelect();renderPickerGrid();
      }else if(act==='all-skus'){
        pickerFilter.sku='';
        $('swLibPickerSku').value='';
        syncVariantSelect();renderPickerGrid();
      }else if(act==='select-all'){
        const inBasket=existingSet();
        filteredPickerItems().forEach(r=>{if(!inBasket.has(r.sha256))pickerSelected.add(r.sha256);});
        updatePickerSelectionOnly();
      }else if(act==='select-none'){
        pickerSelected.clear();updatePickerSelectionOnly();
      }else if(act==='reset-filters'){
        pickerFilter.sku='';pickerFilter.variant='';pickerFilter.attr='';pickerFilter.action='';pickerFilter.search='';pickerFilter.hideInBasket=false;
        $('swLibPickerSku').value='';$('swLibPickerAction').value='';$('swLibPickerSearch').value='';$('swLibPickerHideInBasket').checked=false;
        rootEl.querySelectorAll('[data-picker-attr]').forEach(b=>b.classList.toggle('is-active', b.dataset.pickerAttr===''));
        syncVariantSelect();renderPickerGrid();
      }
    });

    let pTimer;
    $('swLibPickerSearch').addEventListener('input', e=>{pickerFilter.search=e.target.value;clearTimeout(pTimer);pTimer=setTimeout(renderPickerGrid,100);});
    $('swLibPickerSku').addEventListener('change', e=>{pickerFilter.sku=e.target.value;syncVariantSelect();renderPickerGrid();});
    $('swLibPickerVariant').addEventListener('change', e=>{pickerFilter.variant=e.target.value;renderPickerGrid();});
    $('swLibPickerAction').addEventListener('change', e=>{pickerFilter.action=e.target.value;renderPickerGrid();});
    $('swLibPickerHideInBasket').addEventListener('change', e=>{pickerFilter.hideInBasket=e.target.checked;renderPickerGrid();});

    syncVariantSelect();
    renderPickerGrid();
    $('swLibPickerSearch').focus();
  }
  function termDialog(initialKind=''){
    if(window.SunnyUiInspector?.getState?.().previewMode){window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');return;}
    if(!live||!source){window.showToast?.('Đang tải dữ liệu danh mục từ NAS…');return;}
    const defaultKind = initialKind || (draft?.primary_sku_id ? 'variant' : 'product');
    const presetGroups = [{key:'color',label:'🎨 Màu sắc',hint:'Trắng ánh trăng, Xanh băng…'},{key:'clarity',label:'✨ Độ trong / Chủng',hint:'Băng chủng, Cao băng…'},{key:'size',label:'📏 Bản vòng / Cỡ',hint:'Bản hẹ 12ly, Bản to 14ly…'},{key:'condition',label:'💎 Bề mặt / Ánh',hint:'Ánh ngọc trai, Lên nước bóng…'}];
    const actionSuggestions = ['Đeo lên tay dưới nắng','Xoay cổ tay bắt sáng','Soi đèn xuyên thấu','Cận cảnh mặt đá','Mở hộp nhung'];
    const modeDefs = [
      {id:'product',icon:'💎',title:'Sản phẩm (SKU)',desc:'Dòng hàng gốc (chống nhầm đá)',guide:'Khóa cứng dòng sản phẩm trên NAS.',placeholder:'VD: Vòng Bạch Nguyệt Quang, Nhẫn Phỉ Thúy'},
      {id:'variant',icon:'🏷',title:'Biến thể theo SKU',desc:'Phiên bản con của 1 SKU',guide:'Gắn phiên bản vào đúng 1 SKU cha (VD: Bản To 14ly VIP).',placeholder:'VD: Bản To 14ly VIP, Bản Tròn 10ly'},
      {id:'attribute',icon:'🎨',title:'Thuộc tính chung',desc:'Màu, độ trong, kích cỡ…',guide:'Dùng chung cho mọi sản phẩm trong kho.',placeholder:'VD: Trắng ánh trăng, Xanh băng'},
      {id:'action',icon:'🎬',title:'Hành động quay',desc:'Động tác trong clip',guide:'Giúp AI khớp đúng động tác với lời thoại.',placeholder:'VD: Đeo lên tay, Xoay cổ tay, Soi đèn'}
    ];
    let stateKind = modeDefs.some(m=>m.id===defaultKind)?defaultKind:'variant', stateGroup='color', customGroupMode=false;
    const parseEntries = raw => unique(String(raw||'').split(/[,\n;]+/).map(s=>s.trim()).filter(Boolean));
    showDialog('Thêm lựa chọn phân loại nhanh',`<div class="sw-tax-wizard"><p class="sw-caption" style="margin:0 0 8px;">Chọn nhóm cần thêm — hỗ trợ nhập hàng loạt cách nhau dấu phẩy <code>,</code>.</p><div class="sw-tax-modes" role="radiogroup">${modeDefs.map(m=>`<button type="button" class="sw-tax-mode-card" role="radio" data-tax-mode="${m.id}" aria-checked="${m.id===stateKind}"><span class="sw-tax-mode-icon">${m.icon}</span><span class="sw-tax-mode-copy"><strong>${esc(m.title)}</strong><small>${esc(m.desc)}</small></span></button>`).join('')}</div><div class="sw-tax-guide" id="swTaxGuideBox"></div><div class="sw-tax-step-box" id="swTaxSkuBox" hidden><label class="sw-field"><span>1. Thuộc Sản phẩm (SKU) nào?</span><select id="swTermSku">${skuOptions(draft?.primary_sku_id || live.skus?.[0]?.sku_id || '')}</select></label></div><div class="sw-tax-step-box" id="swTaxGroupBox" hidden><span class="sw-tax-label">1. Chọn nhóm thuộc tính</span><div class="sw-tax-pills" id="swTaxGroupPills">${presetGroups.map(g=>`<button type="button" class="sw-tax-pill" data-tax-group="${esc(g.key)}">${esc(g.label)}</button>`).join('')}<button type="button" class="sw-tax-pill sw-tax-pill-new" data-tax-group="__custom__">+ Nhóm mới…</button></div><div id="swTaxCustomGroupWrap" style="margin-top:8px;" hidden><input id="swTermGroupCustom" type="text" placeholder="Tên nhóm mới…"></div></div><div class="sw-tax-step-box"><div class="sw-between" style="margin-bottom:4px;"><label class="sw-tax-label" for="swTermName" id="swTaxInputLabel">Tên lựa chọn</label><span class="sw-tax-preview-badge" id="swTaxBatchCount">0 mục</span></div><textarea id="swTermName" rows="2"></textarea><div id="swTaxActionQuick" class="sw-tax-quick-row" hidden>${actionSuggestions.map(a=>`<button type="button" class="sw-tax-quick-chip" data-tax-suggest="${esc(a)}">+ ${esc(a)}</button>`).join('')}</div><div id="swTaxBatchPreview" class="sw-tax-batch-preview"></div></div><div class="sw-tax-existing"><div class="sw-between"><span class="sw-small" id="swTaxExistingTitle">Đang có sẵn</span><span class="sw-small" id="swTaxExistingCount"></span></div><div class="sw-tax-existing-chips" id="swTaxExistingList"></div></div></div>`,async()=>{
      const entries=parseEntries($('swTermName').value);if(!entries.length)throw new Error('Nhập ít nhất 1 tên lựa chọn.');
      const grp=stateKind==='attribute'?(customGroupMode?$('swTermGroupCustom').value.trim():stateGroup):'';
      for(const name of entries){
        if(stateKind==='product'){const r=await fetch('/api/editor/quick-create-sku',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({project_root:live.project_root,production_date:live.production_date,product_name:name})});const d=await r.json();if(!r.ok||!d.ok)throw new Error(d.error||'Lỗi tạo SKU');}
        else await request('term',{kind:stateKind,name,group:grp,sku_id:stateKind==='variant'?$('swTermSku').value:'',expected_revision:0});
      }
      await refresh();renderWorkspace();renderLibrary();window.showToast?.(`Đã thêm ${entries.length} lựa chọn phân loại!`);return true;
    },'Lưu lựa chọn phân loại');
    const getExisting=()=>{if(stateKind==='product')return(live.skus||[]).map(s=>s.name+' ('+s.sku_id+')');if(stateKind==='variant'){const sku=$('swTermSku')?.value||'';return(source.terms||[]).filter(t=>t.active&&t.kind==='variant'&&(!sku||t.sku_id===sku)).map(t=>t.name);}if(stateKind==='attribute'){const grp=customGroupMode?$('swTermGroupCustom')?.value.trim():stateGroup;return(source.terms||[]).filter(t=>t.active&&t.kind==='attribute'&&t.group===grp).map(t=>t.name);}return(source.terms||[]).filter(t=>t.active&&t.kind==='action').map(t=>t.name);};
    const sync=()=>{const def=modeDefs.find(m=>m.id===stateKind)||modeDefs[0];dialog.querySelectorAll('[data-tax-mode]').forEach(b=>{const on=b.dataset.taxMode===stateKind;b.setAttribute('aria-checked',String(on));b.classList.toggle('is-active',on);});$('swTaxGuideBox').innerHTML=`<strong>${def.icon} ${esc(def.title)}:</strong> ${esc(def.guide)}`;$('swTaxSkuBox').hidden=stateKind!=='variant';$('swTaxGroupBox').hidden=stateKind!=='attribute';$('swTaxActionQuick').hidden=stateKind!=='action';$('swTaxCustomGroupWrap').hidden=!(stateKind==='attribute'&&customGroupMode);dialog.querySelectorAll('[data-tax-group]').forEach(p=>p.classList.toggle('is-active',(p.dataset.taxGroup==='__custom__'&&customGroupMode)||(!customGroupMode&&p.dataset.taxGroup===stateGroup)));$('swTermName').placeholder=def.placeholder;const ex=getExisting();$('swTaxExistingCount').textContent=ex.length+' mục';$('swTaxExistingList').innerHTML=ex.map(i=>`<span class="sw-tag">${esc(i)}</span>`).join('')||'<span class="sw-small">Chưa có.</span>';const entries=parseEntries($('swTermName').value);$('swTaxBatchCount').textContent=entries.length?`Sẽ thêm ${entries.length} mục`:'Nhập tên';$('swTaxBatchCount').dataset.active=entries.length?'true':'false';$('swTaxBatchPreview').innerHTML=entries.map(e=>`<span class="sw-tax-new-chip">+ ${esc(e)}</span>`).join('');};
    dialog.querySelector('.sw-tax-modes').addEventListener('click',e=>{const c=e.target.closest('[data-tax-mode]');if(!c)return;stateKind=c.dataset.taxMode;sync();$('swTermName').focus();});
    $('swTaxGroupPills').addEventListener('click',e=>{const p=e.target.closest('[data-tax-group]');if(!p)return;customGroupMode=p.dataset.taxGroup==='__custom__';if(!customGroupMode)stateGroup=p.dataset.taxGroup;sync();});
    $('swTaxActionQuick').addEventListener('click',e=>{const c=e.target.closest('[data-tax-suggest]');if(!c)return;const cur=parseEntries($('swTermName').value);if(!cur.includes(c.dataset.taxSuggest))cur.push(c.dataset.taxSuggest);$('swTermName').value=cur.join(', ');sync();});
    $('swTermSku').addEventListener('change',sync);$('swTermGroupCustom').addEventListener('input',sync);$('swTermName').addEventListener('input',sync);sync();
  }
  async function retireTerm(id,active){if(window.SunnyUiInspector?.getState?.().previewMode){window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');return;}const term=source.terms.find(t=>t.id===id);if(!term)return;if(!await ask(active?'Khôi phục nhãn?':'Ngừng dùng nhãn?',`<p>${esc(term.name)}: ${active?'hiện lại trong lựa chọn phân loại.':'ẩn khỏi lựa chọn mới. Nhãn lịch sử, video và draft không bị xóa.'}</p>`))return;await request('term',{...term,expected_revision:term.revision,active});await refresh();renderWorkspace();renderLibrary();}
  async function undo(){if(window.SunnyUiInspector?.getState?.().previewMode){window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');return;}if(!lastUndo.length)return;if(!await ask('Hoàn tác nhãn vừa sửa?',`<p>Khôi phục phiên bản trước của ${lastUndo.length} video. Nếu một video đã được sửa tiếp, tool sẽ báo xung đột thay vì ghi đè.</p>`,'Hoàn tác'))return;let count=0;for(const item of lastUndo){await request('undo',{source_hash:item.sha256,expected_revision:item.revision,confirmed:true});count++;}lastUndo=[];await syncSources({notify:true});announce('Đã hoàn tác nhãn '+count+' video.','success');}
  function render(next){
    mount();if(!next?.source_workspace)return;let loaded=false;
    const different=live && (live.project_root!==next.project_root || live.production_date!==next.production_date);if(different && sourceLocked()){announce('Đang xử lý lô hiện tại. Giữ nguyên bài cho đến khi hoàn tất.','error');return;}
    const missing=draft&&!next.contents?.some(p=>p.content_id===draft.content_id);
    if(missing&&!different&&sourceLocked()){announce('Hồ sơ đang xử lý đã đổi ở máy khác; hoàn tất hoặc kiểm tra lại lô hiện tại trước khi chuyển bài.','error');return;}
    if(draft&&(different||missing)&&!persist())return;
    live=next;source=next.source_workspace;
    const isOldDate = swIsPastDate(next.production_date);
    if(!draft || different || missing){
      pauseProfileAudio();draft=null;
      if(different){profileSearch='';if($('swProfileSearch'))$('swProfileSearch').value='';}
      let active='';try{active=sessionStorage.getItem(activeProfileKey()) || '';}catch{}
      const matchedActive=next.contents?.find(p=>p.content_id===active)?.content_id || '';
      const id = isOldDate
        ? (!different ? matchedActive : '')
        : (matchedActive || next.contents?.[0]?.content_id || '');
      if(id){loadDraft(id);loaded=true;}
    }
    if(draft){renderWorkspace();}else{
      renderProfiles();renderProfileDetail();
      $('sourceWorkspaceRoot').innerHTML = isOldDate
        ? `<section class="sw-panel sw-empty"><div><strong>Đang xem ngày cũ (${esc(next.production_date)})</strong><p>Bấm mở 1 bài cũ trong Danh sách bài để chọn/thêm B-roll cho bài cũ đó — hoặc tạo bài mới để tự chuyển sang hôm nay (${esc(swToday())}).</p><button type="button" class="sw-button primary" style="margin-top:8px;" onclick="window.SunnyScriptSource?.resetSingleForm(true)">📅 Về hôm nay (${esc(swToday())}) &amp; Tạo bài mới</button></div></section>`
        : '<section class="sw-panel sw-empty"><div><strong>Tạo hoặc chọn 1 bài ở Bước 1 để gắn video B-roll</strong><p>Sau khi lưu bài ở Bước 1, kéo thả thư mục hoặc file video trực tiếp vào đây.</p></div></section>';
    }
    renderLibrary();animateNumbers($('sourceLibraryRoot'));
    if(loaded&&!sourceLocked()&&!dialog.open){const id=draft?.content_id;setTimeout(()=>{if(draft?.content_id===id&&!sourceLocked()&&!dialog.open)syncSources({fetchLatest:false});},0);}
  }
  document.addEventListener('change',event=>{
    const e=event.target;
    if(e.id==='swFileInput'){addFiles(e.files).catch(error=>announce(error.message,'error'));return;}
    if(e.id==='swLocalFileInput'||e.id==='swLocalFolderInput'){const picked=[...(e.files||[])];e.value='';if(picked.length)ingestNativePickedFiles(picked).catch(error=>announce(error.message,'error'));return;}
    if(e.id==='swPrimary'){if(sourceLocked())return;draft.primary_sku_id=e.value;changed();renderProfileDetail();$('swBulkLabels').outerHTML=labelFields(emptyMeta(e.value),'swBulkLabels');return;}
    if(e.id==='swFilter'){workspaceFilter=e.value;renderGrid();return;}
    if(e.id==='swNasSku'){nasFilter.sku=e.value;nasFilter.limit=24;renderNasGridOnly();return;}
    if(e.id==='swLibSku'){libFilter.sku=e.value;delete libFilter.variant;delete libFilter.group;delete libFilter.value;renderLibrary();return;}
    if(e.matches('[data-label-sku]')){const container=e.closest('.sw-labels'),meta=readLabels(container);meta.variant_ids=[];container.outerHTML=labelFields(meta,container.id);if(container.id==='swEditLabels' && dialogSegments.length){dialogSegments.forEach(s=>{s.variant_ids=[];});appliedLabels=null;$('swDialogStatus').textContent='Đã đổi sản phẩm. Kiểm tra rồi áp lại nhãn vào từng đoạn hoặc tất cả đoạn; biến thể sản phẩm cũ đã bỏ.';}return;}
    if(e.matches('[data-label-type]')){const details=e.closest('details'),count=details.querySelectorAll('input:checked').length,summary=details.querySelector('summary');summary.textContent=summary.textContent.split(' · ')[0]+(count?' · '+count:'');}
  });
  let searchTimer;
  document.addEventListener('input',event=>{
    if(event.target.id==='swProfileSearch'){profileSearch=event.target.value;renderProfiles();}
    if(event.target.id==='swSearch'){search=event.target.value;clearTimeout(searchTimer);searchTimer=setTimeout(renderGrid,120);}
    if(event.target.id==='swNasSearch'){nasFilter.search=event.target.value;nasFilter.limit=24;clearTimeout(searchTimer);searchTimer=setTimeout(renderNasGridOnly,120);}
    if(event.target.id==='swLibSearch'){libFilter.search=event.target.value;const input=event.target,position=input.selectionStart;clearTimeout(searchTimer);searchTimer=setTimeout(()=>{renderLibrary();$('swLibSearch').focus();$('swLibSearch').setSelectionRange(position,position);},160);}
  });
  async function dispatch(button){
    const action=button.dataset.sw,sha=button.dataset.sha,library=button.dataset.library==='true';
    if(action==='dialog-close'){closeDialog();return;}
    if(action==='dialog-confirm'){if(!dialogAction)return;const action=dialogAction;button.disabled=true;try{const result=await action();if(result!==false&&dialogAction===action)closeDialog();}catch(error){if($('swDialogStatus'))$('swDialogStatus').textContent=error.message;}finally{button.disabled=false;}return;}
    if(action==='select-library'){if(!source?.items.some(i=>i.sha256===sha))return;libSelected.has(sha)?libSelected.delete(sha):libSelected.add(sha);updateSelection(true);return;}
    if(action==='toggle-basket-expand'){basketExpanded=!basketExpanded;renderGrid();return;}
    if(action==='toggle-nas-drawer'){nasDrawerOpen=!nasDrawerOpen;renderNasDrawer();return;}
    if(action==='toggle-classify'){const d=$('swBulkDrawer');if(d&&!d.hidden){d.open=!d.open;button.classList.toggle('is-active',d.open);button.setAttribute('aria-expanded',String(d.open));}return;}
    if(action==='nas-more'){nasFilter.limit+=24;renderNasGridOnly();return;}
    if(sourceLocked())return;
    if(action==='select-source'){if(!draft?.rows.some(row=>row.sha256===sha))return;selected.has(sha)?selected.delete(sha):selected.add(sha);updateSelection();return;}
    if(action==='nas-add'){addSingleNasToBasket(sha);return;}
    if(action==='nas-remove'){removeRowsFromBasket([sha]);return;}
    if(action==='pick-dropzone'){$('swLocalFileInput')?.click();return;}
    if(action==='pick-local-files'){if(live?.native_dialog_available){await pickLocalSources('files');}else{$('swLocalFileInput')?.click();}return;}
    if(action==='pick-local-folder'){if(live?.native_dialog_available){await pickLocalSources('folder');}else if(typeof window.showDirectoryPicker==='function'){await pickNativeFolderViaBrowser();}else{$('swLocalFolderInput')?.click();}return;}
    if(action==='browse-local-web')await openLocalDiskBrowser('files');
    if(action==='paste-local-paths')openPasteLocalPathsDialog();
    if(action==='files')$('swFileInput').click();
    if(action==='apply')await applyBulk();
    if(action==='save-draft'){persist();announce('Đã lưu nháp trên trình duyệt này. Tệp mới chưa gửi NAS.','success');}
    if(action==='remove')removeRowsFromBasket([sha]);
    if(action==='remove-selected')removeRowsFromBasket([...selected]);
    if(action==='restore-removed')restoreLastRemoved();
    if(action==='select-all'){visibleRows().forEach(r=>selected.add(r.sha256));updateSelection();}
    if(action==='select-none'){selected.clear();updateSelection();}
    if(action==='edit')edit(sha,library);
    if(action==='edit-library-many')edit('',true,true);
    if(action==='submit'){if(window.SunnyUiInspector?.getState?.().previewMode){window.showToast?.('Chế độ Xem trước UI ẩn: thao tác ghi thật đã được chặn an toàn.');return;}if(isBasketCommitted().fullySynced&&!draft.import_id)return;await submit();}
    if(action==='reload'){if(window.SunnyUiInspector?.getState?.().previewMode)return;await syncSources({notify:true});document.querySelector('.sw-source-more summary')?.focus({preventScroll:true});}
    if(action==='library')openLibraryPickerDialog();
    if(action==='workspace')showWorkspace();
    if(action==='choose-profile'){await openContent(button.dataset.cid);$('sw-profile-'+button.dataset.cid)?.focus({preventScroll:true});}
    if(action==='content-sources')await openContent(button.dataset.cid);
    if(action==='add-library-one')addLibrary([sha]);
    if(action==='add-library-selected')addLibrary([...libSelected]);
    if(action==='select-library-all'){filteredLibrary().slice(0,libLimit).forEach(r=>libSelected.add(r.sha256));updateSelection(true);}
    if(action==='filter-library'){libFilter={sku:button.dataset.sku,variant:button.dataset.variant,group:button.dataset.group,value:button.dataset.value};libLimit=24;renderLibrary();$('swLibraryGrid').scrollIntoView({behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'instant':'smooth',block:'start'});}
    if(action==='pending-library'){libFilter={pending:true};renderLibrary();}
    if(action==='reset-library'){libFilter={};libSelected.clear();libLimit=24;renderLibrary();}
    if(action==='more-library'){libLimit+=24;renderLibrary();}
    if(action==='term')termDialog();
    if(action==='sku-status')await openAtelierSkuStatus(button.dataset.sku,button.dataset.action);
    if(action==='retire-term')await retireTerm(button.dataset.id,false);
    if(action==='restore-term')await retireTerm(button.dataset.id,true);
    if(action==='undo')await undo();
    if(action==='segment-time'){const player=$('swEditPlayer');if(player)$('swSegStart').value=player.currentTime.toFixed(3);}
    if(action==='edit-segment'){
      editingSegment=Number(button.dataset.index);const segment=dialogSegments[editingSegment],meta={...emptyMeta($('swEditLabels').querySelector('[data-label-sku]').value),...clone(segment)};delete meta.start_us;delete meta.end_us;
      $('swEditLabels').outerHTML=labelFields(meta,'swEditLabels');appliedLabels=readLabels($('swEditLabels'));$('swSegStart').value=(segment.start_us/1e6).toFixed(3);$('swSegEnd').value=(segment.end_us/1e6).toFixed(3);$('swSaveSegment').textContent='Lưu đoạn đang sửa';$('swEditLabels').scrollIntoView({block:'nearest'});
    }
    if(action==='all-segments'){
      const meta=readLabels($('swEditLabels'));if(!dialogSegments.length)throw new Error('Chưa có đoạn riêng để áp dụng.');
      if(!confirm('Thay bộ nhãn của tất cả '+dialogSegments.length+' đoạn bằng lựa chọn phía trên? Khoảng thời gian giữ nguyên.'))return;
      dialogSegments=dialogSegments.map(segment=>({...segment,variant_ids:clone(meta.variant_ids),attributes:preserveLegacyQuality(meta.attributes,segment.attributes),actions:clone(meta.actions)}));appliedLabels=meta;editingSegment=-1;$('swSaveSegment').textContent='+ Đoạn với nhãn này';$('swSegments').innerHTML=dialogSegments.map(segmentCard).join('');$('swDialogStatus').textContent='Đã áp nhãn vào mọi đoạn; chưa lưu vào kho.';
    }
    if(action==='add-segment'){
      const start=Math.round(Number($('swSegStart').value)*1e6),end=Math.round(Number($('swSegEnd').value)*1e6),duration=editingRows[0].duration_us;
      if(!(end>start&&start>=0)||duration&&end>duration)throw new Error('Khoảng đoạn phải nằm trong video và có thời lượng dương.');
      if(dialogSegments.some((s,index)=>index!==editingSegment&&start<s.end_us&&end>s.start_us))throw new Error('Đoạn mới đang chồng đoạn đã gán.');
      const m=readLabels($('swEditLabels')),segment={start_us:start,end_us:end,variant_ids:m.variant_ids,attributes:m.attributes,actions:m.actions};
      if(editingSegment>=0)dialogSegments[editingSegment]=segment;else dialogSegments.push(segment);
      dialogSegments.sort((a,b)=>a.start_us-b.start_us);appliedLabels=m;editingSegment=-1;$('swSaveSegment').textContent='+ Đoạn với nhãn này';$('swSegments').innerHTML=dialogSegments.map(segmentCard).join('');$('swDialogStatus').textContent='Đã ghi nhận đoạn trong nháp.';
    }
    if(action==='remove-segment'){dialogSegments.splice(Number(button.dataset.index),1);editingSegment=-1;$('swSaveSegment').textContent='+ Đoạn với nhãn này';$('swSegments').innerHTML=dialogSegments.map(segmentCard).join('');}

  }
  function closeLabelPickers(except=null){document.querySelectorAll('.sw-picker[open]').forEach(picker=>{if(picker!==except)picker.open=false;});}
  document.addEventListener('click',event=>closeLabelPickers(event.target.closest('.sw-picker')),true);
  document.addEventListener('keydown',event=>{
    if(event.key==='Delete'||event.key==='Backspace'){
      if(dialog.open||sourceLocked()||!draft||!selected.size)return;
      if(event.target?.closest?.('input,textarea,select,[contenteditable="true"]'))return;
      if(!event.target?.closest?.('#sourceWorkspaceRoot'))return;
      event.preventDefault();
      removeRowsFromBasket([...selected]);
      return;
    }
    if(event.key!=='Escape')return;
    const picker=document.querySelector('.sw-picker[open]');if(!picker||picker.closest('dialog'))return;event.preventDefault();closeLabelPickers();if(picker.contains(event.target))picker.querySelector('summary').focus();
  },true);
  document.addEventListener('click',event=>{const button=event.target.closest('[data-sw]');if(!button)return;dispatch(button).catch(error=>{if(dialog.open&&$('swDialogStatus'))$('swDialogStatus').textContent=error.message;else{announce(error.message,'error');window.showToast?.('⚠ '+error.message);document.querySelector('#sourceWorkspaceRoot [data-sw-status]')?.scrollIntoView({block:'nearest',behavior:'smooth'});}});});
  async function readEntryFiles(entry, prefix = '') {
    if (!entry) return [];
    if (entry.isFile) {
      return new Promise(resolve => {
        entry.file(f => {
          const rel = prefix ? `${prefix}/${f.name}` : f.name;
          try { Object.defineProperty(f, '_relativePath', { value: rel, configurable: true }); } catch { f._relativePath = rel; }
          resolve([f]);
        }, () => resolve([]));
      });
    }
    if (entry.isDirectory) {
      const reader = entry.createReader();
      const children = [];
      const readBatch = () => new Promise(resolve => {
        reader.readEntries(batch => {
          if (!batch.length) { resolve(); return; }
          children.push(...batch);
          readBatch().then(resolve);
        }, () => resolve());
      });
      await readBatch();
      const nextPrefix = prefix ? `${prefix}/${entry.name}` : entry.name;
      const nested = await Promise.all(children.map(ch => readEntryFiles(ch, nextPrefix)));
      return nested.flat();
    }
    return [];
  }
  async function swCollectDroppedFiles(dt) {
    if (!dt) return [];
    const items = [...(dt.items || [])];
    const entries = items.map(it => (typeof it.webkitGetAsEntry === 'function' ? it.webkitGetAsEntry() : null)).filter(Boolean);
    if (entries.length) {
      const collected = (await Promise.all(entries.map(en => readEntryFiles(en, '')))).flat();
      if (collected.length) return collected;
    }
    return [...(dt.files || [])];
  }
  const swRootEl = $('sourceWorkspaceRoot');
  if (swRootEl) {
    swRootEl.addEventListener('keydown', event => {
      const dz = event.target?.closest?.('#swDropzone');
      if (!dz || (event.key !== 'Enter' && event.key !== ' ')) return;
      event.preventDefault();
      if (!sourceLocked()) $('swLocalFileInput')?.click();
    });
    swRootEl.addEventListener('dragover', event => {
      const dz = event.target?.closest?.('#swDropzone');
      if (!dz) return;
      event.preventDefault();
      dz.classList.add('is-dragover');
    });
    swRootEl.addEventListener('dragleave', event => {
      const dz = event.target?.closest?.('#swDropzone');
      if (!dz || dz.contains(event.relatedTarget)) return;
      dz.classList.remove('is-dragover');
    });
    swRootEl.addEventListener('drop', async event => {
      const dz = event.target?.closest?.('#swDropzone');
      if (!dz) return;
      event.preventDefault();
      dz.classList.remove('is-dragover');
      if (!draft || sourceLocked()) return;
      const files = await swCollectDroppedFiles(event.dataTransfer);
      if (files.length) ingestNativePickedFiles(files).catch(err => announce(err.message, 'error'));
    });
  }
  dialog.addEventListener('cancel',event=>{event.preventDefault();const picker=dialog.querySelector('.sw-picker[open]');if(picker){closeLabelPickers();picker.querySelector('summary').focus();return;}closeDialog();});
  window.addEventListener('beforeunload',event=>{if(busy||adding){event.preventDefault();event.returnValue='';}});
  function captureSwPreviewSnapshot(){
    if(previewSnapshot)return;
    const root=$('sourceWorkspaceRoot');
    const libDlg=$('sourceLibraryDialog');
    previewSnapshot={
      live:live?clone(live):null,
      source:source?clone(source):null,
      draft:draft?clone(draft):null,
      selected:[...selected],
      libSelected:[...libSelected],
      workspaceFilter,
      search,
      libFilter:clone(libFilter),
      libLimit,
      nasDrawerOpen,
      nasFilter:clone(nasFilter),
      progress,
      status,
      statusKind,
      basketExpanded,
      rootHtml:root?root.innerHTML:'',
      libOpen:!!(libDlg&&libDlg.open)
    };
  }
  function ensureSwPreviewData(){
    const sampleItems=[
      {sha256:'prev_sw_01',file_name:'nhan_18k_macro_01.mp4',size_bytes:14800000,duration_us:5400000,existing:true,revision:2,state:'confirmed',thumbnail_url:SW_PREVIEW_THUMB('Macro 18K','#1c3952'),preview_gif_url:'',media_url:'',affected_contents:['prev_c1'],metadata:{sku_id:'SKU-NHAN-18K',variant_ids:['v_gold'],attributes:{color:['Vàng 18K']},actions:['Cận cảnh'],note:'',segments:[]}},
      {sha256:'prev_sw_02',file_name:'nhan_deotay_02.mp4',size_bytes:18200000,duration_us:6200000,existing:true,revision:1,state:'confirmed',thumbnail_url:SW_PREVIEW_THUMB('Đeo tay','#27403e'),preview_gif_url:'',media_url:'',affected_contents:['prev_c1'],metadata:{sku_id:'SKU-NHAN-18K',variant_ids:['v_gold'],attributes:{color:['Vàng 18K']},actions:['Đeo trên tay'],note:'',segments:[]}},
      {sha256:'prev_sw_03',file_name:'hop_nhung_unbox_03.mp4',size_bytes:11500000,duration_us:4800000,existing:true,revision:1,state:'pending',thumbnail_url:SW_PREVIEW_THUMB('Mở hộp','#3d2f4d'),preview_gif_url:'',media_url:'',affected_contents:[],metadata:{sku_id:'SKU-LAC-Y',variant_ids:[],attributes:{color:['Vàng Ý']},actions:['Mở hộp'],note:'',segments:[]}},
      {sha256:'prev_sw_04',file_name:'bong_tai_studio_04.mp4',size_bytes:16400000,duration_us:5900000,existing:true,revision:1,state:'confirmed',thumbnail_url:SW_PREVIEW_THUMB('Bông tai','#3a3020'),preview_gif_url:'',media_url:'',affected_contents:[],metadata:{sku_id:'SKU-BONG-NGOC',variant_ids:[],attributes:{color:['Trắng']},actions:['Xoay 360'],note:'',segments:[]}}
    ];
    if(!live||!live.contents?.length){
      live={
        project_root:'C:\\Sample\\Preview_Project',
        production_date:'2026-12-06',
        native_dialog_available:false,
        client_on_server:true,
        skus:[
          {sku_id:'SKU-NHAN-18K',name:'Nhẫn Kim Cương 18K'},
          {sku_id:'SKU-LAC-Y',name:'Lắc Tay Vàng Ý'},
          {sku_id:'SKU-BONG-NGOC',name:'Bông Tai Ngọc Trai'}
        ],
        contents:[
          {content_id:'prev_c1',title:'Nhẫn Moissanite 18K (Preview)',audio_name:'voice_nhan.wav',script_preview:'Nhẫn kim cương Moissanite sáng rực rỡ mọi góc nhìn.',has_audio:true,duration_us:18400000,script_hash:'prev_hash_1'}
        ],
        source_workspace:{links:{prev_c1:{source_hashes:['prev_sw_01','prev_sw_02'],intent_revision:1,links_revision:1}}},
        product_scope:{intents:{}}
      };
    }
    if(!source||!source.items?.length){
      source={
        items:sampleItems,
        links:live.source_workspace?.links || {},
        terms:[
          {id:'v_gold',kind:'variant',sku_id:'SKU-NHAN-18K',name:'Bản mảnh 18K',active:true},
          {id:'a_color_1',kind:'attribute',group:'color',name:'Vàng 18K',active:true},
          {id:'act_1',kind:'action',name:'Cận cảnh',active:true}
        ],
        products:live.skus || [],
        summary:{
          total:sampleItems.length,
          ready:3,
          skus:[
            {sku_id:'SKU-NHAN-18K',name:'Nhẫn Kim Cương 18K',total:2,variants:[{id:'v_gold',name:'Bản mảnh 18K',count:2}],attributes:{color:[{name:'Vàng 18K',count:2}]},actions:[{name:'Cận cảnh',count:1}]},
            {sku_id:'SKU-LAC-Y',name:'Lắc Tay Vàng Ý',total:1,variants:[],attributes:{color:[{name:'Vàng Ý',count:1}]},actions:[{name:'Mở hộp',count:1}]},
            {sku_id:'SKU-BONG-NGOC',name:'Bông Tai Ngọc Trai',total:1,variants:[],attributes:{color:[{name:'Trắng',count:1}]},actions:[{name:'Xoay 360',count:1}]}
          ]
        }
      };
    }
    if(!draft||!draft.rows?.length){
      const cid=live.contents[0]?.content_id || 'prev_c1';
      draft={
        content_id:cid,
        script_hash:live.contents[0]?.script_hash || 'prev_hash_1',
        primary_sku_id:live.skus?.[0]?.sku_id || 'SKU-NHAN-18K',
        rows:sampleItems.slice(0,2).map(serverRow),
        import_id:null,
        removed_hashes:[],
        expected_intent_revision:1,
        expected_links_revision:1
      };
    }else{
      draft.rows=draft.rows.map(r=>({...r,thumbnail_url:r.thumbnail_url||SW_PREVIEW_THUMB(r.file_name||'Clip','#1c3952'),preview_gif_url:''}));
    }
  }
  function previewSample(mode='basket'){
    captureSwPreviewSnapshot();
    ensureSwPreviewData();
    if(mode==='basket'){
      if(draft.rows.length)selected=new Set([draft.rows[0].sha256]);
      renderWorkspace();
      announce('Đang xem trước tiến độ kiểm tra & phân loại B-roll (68%)','',68);
      const bulk=$('swBulkDrawer');
      if(bulk){bulk.hidden=false;bulk.open=true;}
      const clsBtn=$('swToggleClassifyBtn');
      if(clsBtn){clsBtn.hidden=false;clsBtn.classList.add('is-active');clsBtn.setAttribute('aria-expanded','true');}
      const root=$('sourceWorkspaceRoot');
      root?.querySelectorAll('.sw-unified-bar, .sw-selection').forEach(el=>{el.hidden=false;});
      return true;
    }
    if(mode==='nas_drawer'){
      nasDrawerOpen=true;
      renderWorkspace();
      renderNasDrawer();
      return true;
    }
    if(mode==='nas_drawer_off'){
      nasDrawerOpen=false;
      renderNasDrawer();
      return true;
    }
    if(mode==='library'){
      libFilter={};
      libLimit=24;
      renderLibrary();
      const libDlg=$('sourceLibraryDialog');
      if(libDlg&&!libDlg.open)libDlg.showModal();
      return true;
    }
    if(mode==='library_off'){
      const libDlg=$('sourceLibraryDialog');
      if(libDlg&&libDlg.open)libDlg.close();
      return true;
    }
    return false;
  }
  function restoreLiveSnapshot(){
    const libDlg=$('sourceLibraryDialog');
    if(libDlg&&libDlg.open)libDlg.close();
    if(dialog.open)closeDialog();
    if(!previewSnapshot)return;
    const snap=previewSnapshot;
    previewSnapshot=null;
    live=snap.live;
    source=snap.source;
    draft=snap.draft;
    selected=new Set(snap.selected);
    libSelected=new Set(snap.libSelected);
    workspaceFilter=snap.workspaceFilter;
    search=snap.search;
    libFilter=snap.libFilter;
    libLimit=snap.libLimit;
    nasDrawerOpen=snap.nasDrawerOpen;
    nasFilter=snap.nasFilter;
    progress=snap.progress;
    status=snap.status;
    statusKind=snap.statusKind;
    basketExpanded=snap.basketExpanded;
    if(draft&&live){
      renderWorkspace();
    }else{
      const root=$('sourceWorkspaceRoot');
      if(root)root.innerHTML=snap.rootHtml;
    }
    announce(status,statusKind,progress);
    renderLibrary();
  }
  window.SunnySources={render,renderProfiles,openContent,renderEditorLibraryLayout,openTermWizard:termDialog,pickLocalPaths:(paths)=>pickLocalSources('files',paths),resolveLocalFiles:(files,roots)=>ingestNativePickedFiles(files,roots),openDiskBrowser:(mode='files')=>openLocalDiskBrowser(mode),isBusy:sourceLocked,activeContentId(){return draft?.content_id || '';},basketStatus(id){return isBasketCommitted(id || draft?.content_id);},previewContext(sha,library=false){const row=library?source?.items.find(item=>item.sha256===sha):draft?.rows.find(item=>item.sha256===sha);return {project_root:live?.project_root,local_url:!library?(urls.get(sha)||(row?.local_ready&&row?.media_url)||''):'',existing:!!row&&(library||!!row.existing)};},openLibrary(sku=''){libFilter=sku?{sku}:{};libLimit=24;renderLibrary();const libDlg=$('sourceLibraryDialog');if(libDlg&&!libDlg.open)libDlg.showModal();},previewSample,restoreLiveSnapshot};
  mount();if(typeof currentLiveState!=='undefined' && currentLiveState)render(currentLiveState);
})();

(() => {
  'use strict';
  let active=null;
  const players=new Map();
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  const cardFor=element=>element instanceof Element?element.closest('#swGrid .sw-card, #swLibraryGrid .sw-card, #swLibPickerGrid .sw-card, #swNasGrid .sw-mini-card'):null;
  function clearPlaybackHandlers(video){video.onloadeddata=null;video.onerror=null;video.onloadedmetadata=null;video.ontimeupdate=null;video.onended=null;}
  function dispose(video){video.pause();clearPlaybackHandlers(video);video.removeAttribute('src');video.load();video.remove();}
  function release(token){
    if(token.gifImg){
      token.gifImg.onload=null;token.gifImg.onerror=null;token.gifImg.remove();token.gifImg=null;
    }
    const video=token.video;if(!video)return;video.pause();clearPlaybackHandlers(video);video.remove();
    if(token.result && !token.failed && video.readyState>=2){
      const old=players.get(token.sourceKey);if(old && old.video!==video)dispose(old.video);
      players.delete(token.sourceKey);players.set(token.sourceKey,{video,key:token.result.key});
      while(players.size>3){const key=players.keys().next().value;dispose(players.get(key).video);players.delete(key);}
    }else dispose(video);
    token.video=null;
  }
  function stop(){
    const token=active;if(!token)return;active=null;clearTimeout(token.timer);token.controller.abort();token.observer?.disconnect();
    release(token);
    token.card.classList.remove('sw-previewing','sw-previewing-gif');token.note.hidden=true;token.card.removeAttribute('aria-busy');
  }
  function message(token,text){if(active!==token)return;token.note.textContent=text;token.note.hidden=false;}
  function delay(ms,signal){return new Promise(resolve=>{const done=()=>{clearTimeout(timer);signal.removeEventListener('abort',done);resolve();};const timer=setTimeout(done,ms);signal.addEventListener('abort',done,{once:true});});}
  async function fetchPreview(token,enqueue){
    if(window.SunnyUiInspector?.getState?.().previewMode)return {status:'idle',preview_url:''};
    const fields={project_root:token.context.project_root,source_hash:token.card.dataset.sha};
    const response=await fetch('/api/editor/sources/preview'+(enqueue?'':'?'+new URLSearchParams(fields)),enqueue?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(fields),signal:token.controller.signal}:{cache:'no-store',signal:token.controller.signal});
    const data=await response.json();if(!response.ok || !data.ok)throw new Error('Xem nhanh chưa sẵn sàng.');return data;
  }
  function localPlayback(token,video){
    const setup=()=>{
      video.onloadedmetadata=null;const seconds=video.duration;if(!Number.isFinite(seconds)||seconds<=0)return;
      const starts=seconds>32?[0,(seconds-3)/3,2*(seconds-3)/3,seconds-3]:null;let part=0;
      video.loop=!starts;video.playbackRate=starts?2:Math.max(1,seconds/6);video.currentTime=0;
      if(!starts)return;
      const advance=()=>{if(active!==token)return;part=(part+1)%starts.length;video.currentTime=starts[part];if(video.paused)video.play().catch(()=>{});};
      video.ontimeupdate=()=>{if(!video.seeking&&part<starts.length-1&&video.currentTime>=starts[part]+3)advance();};video.onended=advance;
    };
    if(video.readyState>=1)setup();else video.onloadedmetadata=setup;
  }
  async function load(token){
    try{
      if(token.gifUrl){
        const thumb=token.card.querySelector('.sw-thumb');
        if(thumb){
          message(token,'GIF…');
          const img=document.createElement('img');
          img.className='sw-quick-gif';
          img.alt='';
          img.draggable=false;
          img.setAttribute('aria-hidden','true');
          token.gifImg=img;
          let handled=false;
          const finishGif=()=>{
            if(handled || active!==token || !token.card.isConnected)return;
            handled=true;
            token.card.classList.add('sw-previewing-gif');
            token.card.removeAttribute('aria-busy');
            message(token,'GIF');
          };
          const ok=await new Promise(resolve=>{
            img.onload=()=>{finishGif();resolve(true);};
            img.onerror=()=>{img.onload=img.onerror=null;img.remove();if(token.gifImg===img)token.gifImg=null;resolve(false);};
            img.src=token.gifUrl;
            thumb.prepend(img);
            if(img.complete && img.naturalWidth>0){finishGif();resolve(true);}
          });
          if(ok || active!==token)return;
        }
      }
      if(!token.context?.local_url&&!token.context?.existing){token.card.removeAttribute('aria-busy');message(token,'Chọn lại tệp trên máy để xem nhanh.');return;}
      let result=token.context.local_url?{status:'ready',preview_url:token.context.local_url,key:token.context.local_url,local:true}:await fetchPreview(token,true);const started=Date.now();
      while(active===token && ['queued','waiting','encoding','busy'].includes(result.status) && Date.now()-started<90000){
        message(token,result.message || 'Đang chuẩn bị xem nhanh…');await delay(result.retry_after_ms || 1200,token.controller.signal);
        if(active!==token)return;result=await fetchPreview(token,result.status==='busy');
      }
      if(active!==token || !token.card.isConnected)return;
      if(result.status!=='ready' || !result.preview_url)throw new Error('Xem nhanh chưa sẵn sàng.');
      const saved=players.get(token.sourceKey);players.delete(token.sourceKey);
      if(saved && saved.key!==result.key)dispose(saved.video);
      const video=saved?.key===result.key?saved.video:document.createElement('video');token.video=video;token.result=result;video.className='sw-quick-video';video.muted=true;video.defaultMuted=true;video.loop=true;video.playbackRate=1;video.playsInline=true;video.preload='none';video.setAttribute('aria-hidden','true');video.tabIndex=-1;
      const ready=()=>{if(active===token){token.card.classList.add('sw-previewing');token.card.removeAttribute('aria-busy');token.note.hidden=true;}};
      video.onloadeddata=ready;
      video.onerror=()=>{if(active===token){token.failed=true;token.card.classList.remove('sw-previewing');token.card.removeAttribute('aria-busy');message(token,'Chưa phát được xem nhanh.');}};
      if(!saved || saved.key!==result.key)video.src=result.preview_url;
      if(result.local)localPlayback(token,video);
      token.card.querySelector('.sw-thumb').prepend(video);if(video.readyState>=2)ready();await video.play();
    }catch(error){if(active!==token || error.name==='AbortError')return;token.card.removeAttribute('aria-busy');message(token,'Chưa có xem nhanh · thử rê lại.');}
  }
  function start(card,explicit=false){
    if(window.SunnyUiInspector?.getState?.().previewMode)return;
    if(!card || document.hidden || reduced.matches&&!explicit)return;
    if(active?.card===card)return;stop();
    const gifUrl=card.dataset.gifUrl || '';
    const context=card.dataset.sha ? window.SunnySources?.previewContext(card.dataset.sha,card.dataset.library==='true') : null;
    if(!gifUrl && !context?.project_root)return;
    const sourceKey=gifUrl || JSON.stringify([context.project_root,card.dataset.sha,context.local_url||'nas']);
    const token={card,gifUrl,context,sourceKey,explicit,sticky:explicit&&matchMedia('(hover:none)').matches,note:card.querySelector('.sw-quick-state'),controller:new AbortController()};if(!token.note)return;
    active=token;token.card.setAttribute('aria-busy','true');
    token.observer=new IntersectionObserver(entries=>{if(active===token&&entries.some(e=>!e.isIntersecting))stop();},{threshold:0.01});token.observer.observe(card.querySelector('.sw-thumb'));
    token.timer=setTimeout(()=>load(token),explicit||players.has(sourceKey)?0:180);
  }
  document.addEventListener('pointerover',event=>{if(event.pointerType==='touch')return;const card=cardFor(event.target);if(card && !card.contains(event.relatedTarget))start(card);});
  document.addEventListener('pointerout',event=>{const card=cardFor(event.target);if(active?.card===card && !card.contains(event.relatedTarget) && !active.sticky)stop();});
  document.addEventListener('focusin',event=>{if(event.target.matches('.sw-card-select')&&!matchMedia('(hover:none)').matches)start(cardFor(event.target));});
  document.addEventListener('focusout',event=>{const card=cardFor(event.target);if(active?.card===card&&!card.contains(event.relatedTarget))stop();});
  document.addEventListener('click',event=>{
    const button=event.target.closest('[data-sw]');if(button?.matches('.sw-card-select')){const card=cardFor(button);if(button.disabled)return;if(active?.card===card&&active.sticky&&!card.classList.contains('selected'))stop();else start(card,true);return;}
    if(button || active&&!active.card.contains(event.target))stop();
  });
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stop();});document.addEventListener('keydown',event=>{if(event.key==='Escape')stop();});
  window.addEventListener('pagehide',()=>{stop();players.forEach(entry=>dispose(entry.video));players.clear();});
  reduced.addEventListener('change',()=>{if(reduced.matches)stop();});window.SunnyQuickPreview={stop};
})();
