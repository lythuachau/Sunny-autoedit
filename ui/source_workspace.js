(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const clone = value => JSON.parse(JSON.stringify(value));
  const same = (a,b) => JSON.stringify(a) === JSON.stringify(b);
  const unique = values => [...new Set(values.filter(Boolean))];
  const paths = {plus:'M12 5v14M5 12h14',upload:'M12 16V3m-5 5 5-5 5 5M4 16v4h16v-4',film:'M4 3h16v18H4zM8 3v18M16 3v18M4 8h4m-4 8h4M16 8h4m-4 8h4',play:'m9 5 11 7-11 7Z',check:'m5 12 4 4L19 6',refresh:'M20 7v5h-5M4 17v-5h5M6 6a8 8 0 0 1 14 4M4 14a8 8 0 0 0 14 4',library:'M3 4h18v16H3zM3 9h18M9 9v11',close:'m6 6 12 12M18 6 6 18',link:'m10 14 4-4M8 16l-2 2a4 4 0 0 1-6-6l5-5a4 4 0 0 1 6 0m2 1 2-2a4 4 0 0 1 6 6l-5 5a4 4 0 0 1-6 0',undo:'M4 10h10a6 6 0 0 1 0 12M4 10l6-6M4 10l6 6'};
  const icon = name => `<svg class="sw-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[name] || paths.film}"/></svg>`;
  const btn = (label,action,kind='',extra='') => `<button type="button" class="sw-button ${kind}" data-sw="${action}" ${extra}>${label}</button>`;
  const labels = {color:'Màu sắc',quality:'Hạng',condition:'Tình trạng',size:'Bản vòng',clarity:'Độ trong'};
  const states = {confirmed:'Đã phân loại',catalog_confirmed:'Nhãn từ kho cũ',conflict:'Cần đối soát',missing_file:'Thiếu tệp NAS',inactive_product:'Sản phẩm ngừng dùng'};
  const files = new Map(), urls = new Map();
  let live=null, source=null, draft=null, selected=new Set(), libSelected=new Set(), busy=false, adding=false, status='', statusKind='', progress=0;
  let workspaceFilter='all', search='', libFilter={}, libLimit=24, lastUndo=[];
  let dialogResolve=null, editingRows=[], dialogSegments=[], editingSegment=-1, appliedLabels=null;
  let profileSearch='', profileDetailKey='';
  let syncing=false,submitting=false,syncPromise=null,syncMessage='Tự đồng bộ khi mở hồ sơ',syncKind='';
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
  function announce(text,kind='',amount=null){status=text;statusKind=kind;if(amount!==null)progress=amount;document.querySelectorAll('[data-sw-status]').forEach(e=>{e.textContent=text;e.className='sw-status '+kind;});document.querySelectorAll('[data-sw-progress]').forEach(e=>{e.style.width=progress+'%';});}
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
  function serverRow(item){return {sha256:item.sha256,file_name:item.file_name,size_bytes:item.size_bytes,duration_us:item.duration_us,existing:true,revision:item.revision,state:item.state,metadata:normalizeMeta(item.metadata),original:normalizeMeta(item.metadata),classified:['confirmed','catalog_confirmed'].includes(item.state),thumbnail_url:item.thumbnail_url,media_url:item.media_url,affected_contents:item.affected_contents || []};}
  function sourceSnapshot(state,id){
    const intent=state.product_scope?.intents?.[id],link=state.source_workspace.links?.[id];
    return {primary_sku_id:intent?.record?.intent?.primary_sku_id || '',allow_library:link?.allow_library || false,source_hashes:link?.source_hashes || intent?.record?.intent?.source_hashes || [],intent_revision:intent?.revision || 0,links_revision:link?.revision || 0};
  }
  function sourcePayload(value){return {script_hash:value.script_hash,primary_sku_id:value.primary_sku_id,allow_library:value.allow_library,expected_intent_revision:value.expected_intent_revision,expected_links_revision:value.expected_links_revision,rows:value.rows.map(row=>({sha256:row.sha256,revision:row.revision,existing:row.existing,metadata:row.metadata}))};}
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
    for(const field of ['primary_sku_id','allow_library']){
      const original=base[field],left=local[field],right=remote[field];
      const describe=field==='primary_sku_id'?skuName:value=>value?'Cho phép dùng toàn kho':'Chỉ dùng video trong giỏ';
      next[field]=original===null||(!same(left,original)&&!same(right,original))?choose(field,field==='primary_sku_id'?'Sản phẩm chính của bài':'Phạm vi dùng video',left,right,describe):same(left,original)?right:left;
    }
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
    const p=live.contents.find(p=>p.content_id===id),intent=live.product_scope?.intents?.[id],link=source.links?.[id];
    draft=saved && saved.content_id===id?saved:{content_id:id,script_hash:p?.script_hash || '',primary_sku_id:intent?.record?.intent?.primary_sku_id || '',allow_library:link?.allow_library || false,rows:(link?.source_hashes || intent?.record?.intent?.source_hashes || []).map(h=>source.items.find(i=>i.sha256===h)).filter(Boolean).map(serverRow),import_id:null};
    draft.rows.forEach(row=>{row.metadata=normalizeMeta(row.metadata);row.original=normalizeMeta(row.original);});
    draft.expected_intent_revision ??= intent?.revision || 0;draft.expected_links_revision ??= link?.revision || 0;
    if(!draft.sync_base){const remote=sourceSnapshot(live,id);draft.sync_base={...remote,primary_sku_id:draft.expected_intent_revision===remote.intent_revision?remote.primary_sku_id:null,allow_library:draft.expected_links_revision===remote.links_revision?remote.allow_library:null,source_hashes:draft.expected_links_revision===remote.links_revision?remote.source_hashes:null};}
  }
  function mount(){
    if(!$('sourceWorkspaceRoot'))return;
    if(!$('sourceLibraryRoot')){const library=$('editorTab3'),old=document.createElement('div');old.hidden=true;old.id='swLegacyLibrary';[...library.children].forEach(e=>old.append(e));const lib=document.createElement('div');lib.id='sourceLibraryRoot';lib.className='source-app';library.append(lib,old);}
  }
  function renderProfiles(){
    const list=$('realNasContentsContainer');if(!list || !live)return;
    const contents=live.contents || [],query=profileSearch.trim().toLocaleLowerCase('vi');
    const rows=contents.filter(p=>(p.title+' '+p.audio_name+' '+p.script_preview).toLocaleLowerCase('vi').includes(query));
    $('realContentsBadge').textContent=contents.length+' bài';
    list.innerHTML=rows.map((p,index)=>{const saved=p.content_id===draft?.content_id?draft:storedDraft(p.content_id),links=source.links?.[p.content_id],count=saved?.rows.length ?? links?.source_hashes?.length ?? 0,active=p.content_id===draft?.content_id,hasAudio=p.has_audio!==false;
      return `<button type="button" id="sw-profile-${esc(p.content_id)}" class="atelier-pixel-card sw-profile-row ${active?'is-active':''}" data-sw="choose-profile" data-cid="${esc(p.content_id)}" aria-pressed="${active}" ${sourceLocked()?'disabled':''}><span class="sw-profile-row-top"><span>HỒ SƠ ${String(contents.indexOf(p)+1).padStart(2,'0')}</span><span class="sw-profile-audio ${hasAudio?'':'pending'}">${hasAudio?'Có audio':'Chờ audio'}</span></span><strong>${esc(p.title || p.audio_name || 'Kịch bản '+(index+1))}</strong><span class="sw-profile-excerpt">${esc(p.script_preview || 'Chưa có nội dung kịch bản.')}</span><span class="sw-profile-row-bottom"><span>${count} video trong giỏ</span><span>${hasAudio?(Number(p.duration_us || 0)/1e6).toFixed(1)+' giây':'Chờ bổ sung'}</span></span></button>`;
    }).join('') || `<div class="sw-profile-empty">${contents.length?'Không có hồ sơ khớp từ khóa.':'Chưa có hồ sơ trong ngày. Thêm kịch bản ở Content hoặc chọn ngày cũ.'}</div>`;
    $('swProfileCount').textContent=rows.length+'/'+contents.length+' hồ sơ · '+contents.filter(p=>p.has_audio!==false).length+' có audio';
  }
  function renderProfileDetail(){
    const p=packet(),root=$('sourceProfileDetail');if(!root)return;
    if(!p){pauseProfileAudio();root.innerHTML='';root.hidden=true;profileDetailKey='';return;}
    root.hidden=false;const intent=live.product_scope?.intents?.[p.content_id],confirmed=intent?.state==='confirmed'&&(intent.record?.intent?.primary_sku_id || '')===draft.primary_sku_id;
    const signature=JSON.stringify([live.project_root,p.content_id,p.script_hash,p.updated_at,p.has_audio,p.audio_file_name,intent?.state,intent?.revision,(live.skus || []).map(sku=>[sku.sku_id,sku.name])]);
    if(signature!==profileDetailKey){
      pauseProfileAudio();profileDetailKey=signature;
      const audioUrl='/api/editor/sources/content-audio?'+new URLSearchParams({project_root:live.project_root,content_id:p.content_id,version:p.updated_at || p.created_at || ''});
      root.innerHTML=`<div class="sw-between"><div><p class="sw-eyebrow">Hồ sơ đang làm</p><h2>${esc(p.title || p.audio_name || 'Kịch bản')}</h2></div><span class="sw-profile-status">${p.has_audio!==false?'Có audio':'Chờ audio'}</span></div>
        <div class="sw-profile-product"><label class="sw-field"><span>Sản phẩm trong kịch bản · một lựa chọn</span><select id="swPrimary">${skuOptions(draft.primary_sku_id)}</select></label><div class="sw-profile-product-state"><span id="swProductStatus" role="status"></span><button type="button" class="sw-subtle" data-product-intent="${esc(p.content_id)}">Phạm vi sản phẩm</button></div></div>
        <p id="swProfileScriptNotice" class="sw-notice" hidden>Kịch bản đã thay đổi. Khi xác nhận nguồn, tool sẽ hỏi dùng kịch bản mới và giữ các chỉnh sửa nháp.</p>
        <div class="sw-profile-media"><div><h3>Kịch bản</h3><div class="sw-profile-script" tabindex="0" aria-label="Kịch bản đầy đủ">${esc(p.script || p.script_preview || 'Chưa có kịch bản.')}</div></div><div class="sw-profile-voice"><h3>Audio lời đọc</h3>${p.has_audio!==false?`<audio id="swProfileAudio" controls preload="none" src="${esc(audioUrl)}" aria-label="Nghe lời đọc của ${esc(p.title || p.audio_name)}"></audio><p class="sw-small">${esc(p.audio_name || '')} · ${(Number(p.duration_us || 0)/1e6).toFixed(1)} giây</p>`:'<p class="sw-small">Bổ sung audio từ Content để dựng bài này.</p>'}<span id="swProfileSourceCount" class="sw-profile-status"></span><p class="sw-small">Nguồn thiếu sẽ dùng khung chờ trong draft, không lấy nhầm sản phẩm.</p></div></div>`;
    }
    $('swPrimary').value=draft.primary_sku_id;$('swPrimary').disabled=sourceLocked();
    $('swProductStatus').textContent=confirmed?'Đã xác nhận sản phẩm':'Chưa xác nhận sản phẩm';
    root.querySelector('[data-product-intent]').disabled=sourceLocked();
    $('swProfileScriptNotice').hidden=p.script_hash===draft.script_hash;
    $('swProfileSourceCount').textContent=draft.rows.length?draft.rows.length+' video trong giỏ bài':'Chưa gắn video · có thể dựng nháp';
  }
  function showWorkspace(){switchEditorTab(1);$('sourceWorkspaceRoot')?.scrollIntoView({block:'nearest',behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'instant':'smooth'});}
  async function openContent(id){
    if(!live?.contents.some(p=>p.content_id===id))return;
    if(sourceLocked()){announce('Đang xử lý nguồn của bài hiện tại; chờ hoàn tất trước khi đổi hồ sơ.','error');return;}
    if(draft?.content_id!==id){if(!persist())return;pauseProfileAudio();loadDraft(id);status='';statusKind='';progress=0;}
    try{sessionStorage.setItem(activeProfileKey(),id);}catch{}
    renderWorkspace();switchEditorTab(1);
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
      const mediaActions=`<span class="sw-selection-mark" aria-hidden="true">${icon('check')}</span><span class="sw-quick-state" hidden></span>`;
      return `<article class="sw-card ${selection.has(row.sha256)?'selected':''}" data-sha="${row.sha256}" data-library="${library}">${selectButton}<div class="sw-thumb">${image?`<img loading="lazy" src="${esc(image)}" alt="Khung hình ${esc(row.file_name)}" onerror="this.hidden=true">`:`<span class="sw-thumb-fallback">${icon('film')}<span>${url?'VIDEO TRÊN MÁY':'VIDEO'}</span></span>`}${mediaActions}<span class="sw-duration">${row.duration_us?(row.duration_us/1e6).toFixed(1)+'s':'Chờ kiểm tra'}</span></div><div class="sw-card-copy"><span class="sw-badge ${!row.classified?'warn':row.existing?'':'new'}">${esc(library?(states[row.state] || row.state):rowState(row))}</span><h4 title="${esc(row.file_name)}">${esc(row.file_name)}</h4><div class="sw-tags">${tagged(row.metadata).slice(0,5).map(t=>`<span class="sw-tag">${esc(t)}</span>`).join('')}${row.metadata.segments?.length?`<span class="sw-tag">${row.metadata.segments.length} đoạn đã gán</span>`:''}</div><div class="sw-card-foot"><button type="button" data-sw="edit" data-sha="${row.sha256}" data-library="${library}">Phân loại / đoạn</button>${library?`<button type="button" data-sw="add-library-one" data-sha="${row.sha256}">+ Vào bài</button>`:`<button type="button" data-sw="remove" data-sha="${row.sha256}" aria-label="Gỡ ${esc(row.file_name)} khỏi giỏ bài">Gỡ khỏi bài</button>`}</div></div></article>`;
    }).join('');
  }
  function visibleRows(){return (draft?.rows || []).filter(r=>(workspaceFilter==='all' || workspaceFilter==='new'&&!r.existing || workspaceFilter==='existing'&&r.existing || workspaceFilter==='pending'&&!r.classified) && (!search || (r.file_name+' '+tagged(r.metadata).join(' ')).toLocaleLowerCase('vi').includes(search.toLocaleLowerCase('vi'))));}
  function renderWorkspace(){
    if(!draft || !$('sourceWorkspaceRoot'))return;const p=packet(),rows=visibleRows();
    window.SunnyQuickPreview?.stop();
    renderProfiles();renderProfileDetail();
    $('sourceWorkspaceRoot').innerHTML=`${!p?'<p class="sw-notice">Bài này không thuộc ngày đang xem. Chọn lại ngày hoặc kịch bản.</p>':''}<section class="sw-panel sw-canvas"><div class="sw-classifier"><div class="sw-classifier-head"><h3>Canvas phân loại <span class="sw-count" data-sw-selected>· ${selected.size} đang chọn</span></h3><div class="sw-actions">${btn(icon('plus')+' Thêm nhãn','term')}${btn(icon('upload')+' Chọn video','files','',sourceLocked()?'disabled':'')}${btn(icon('library')+' Lấy từ thư viện','library')}</div></div>${labelFields(emptyMeta(draft.primary_sku_id),'swBulkLabels')}<div class="sw-between"><div class="sw-inline"><select id="swApplyMode" aria-label="Cách áp dụng nhãn" style="width:auto"><option value="add">Thêm nhãn đã chọn</option><option value="replace">Thay toàn bộ bộ nhãn</option></select>${btn(icon('check')+' Áp dụng cho video đã chọn','apply','',busy?'disabled':'')}</div><small class="sw-small">Mỗi video chỉ một sản phẩm. Nhiều biến thể / thuộc tính được phép.</small></div></div><div class="sw-canvas-body"><div class="sw-selection"><div class="sw-inline">${btn('Chọn tất cả đang lọc','select-all')}${btn('Bỏ chọn','select-none')}<small class="sw-small">Rê chuột để xem · Bấm card để chọn · Kéo vùng trống để chọn nhiều</small></div><div class="sw-filterbar"><input id="swSearch" type="search" value="${esc(search)}" placeholder="Tìm tên hoặc nhãn…" aria-label="Tìm video trong giỏ bài"><select id="swFilter" aria-label="Lọc trạng thái">${[['all','Tất cả'],['new','Video mới'],['existing','Đã có trong kho'],['pending','Chưa phân loại']].map(([v,n])=>`<option value="${v}" ${workspaceFilter===v?'selected':''}>${n}</option>`).join('')}</select></div></div><div class="sw-grid" id="swGrid" tabindex="0" aria-label="Video trong giỏ kịch bản">${rows.length?cards(rows):`<div class="sw-empty">${icon('upload')}<div><strong>${draft.rows.length?'Chưa có video khớp bộ lọc':'Đưa hình ảnh vào câu chuyện'}</strong><p>Chọn video trên máy hoặc lấy từ thư viện. Tệp chưa gửi lên NAS cho đến khi anh xác nhận.</p></div></div>`}</div><div class="sw-progress" aria-hidden="true"><span data-sw-progress style="width:${progress}%"></span></div><p class="sw-status ${statusKind}" data-sw-status role="status">${esc(status)}</p><p class="sw-sync-status ${syncKind}" data-sw-sync role="status">${esc(syncMessage)}</p><div class="sw-footer"><div><label class="sw-checkline"><input id="swAllowLibrary" type="checkbox" ${draft.allow_library?'checked':''} ${sourceLocked()?'disabled':''}>Cho phép dùng video trong kho để dựng</label><small class="sw-small">Gỡ khỏi bài không xóa video trong kho. Draft đã dựng giữ nguyên.</small></div><div class="sw-actions"><details class="sw-source-more"><summary>Tùy chọn</summary><div>${btn(icon('refresh')+' Đồng bộ lại từ NAS','reload','',sourceLocked()?'disabled':'')}</div></details>${btn('Lưu nháp','save-draft','',sourceLocked()?'disabled':'')}${btn(icon('undo')+' Hoàn tác nhãn kho','undo','',lastUndo.length?'':'hidden')}${btn(icon(busy?'refresh':'check')+(busy?' Đang xử lý…':syncing?' Đang đồng bộ…':submitting?' Đang kiểm tra…':draft.import_id?' Tiếp tục / kiểm tra lô':' Xác nhận & gửi lên NAS'),'submit','primary '+(busy?'busy':''),sourceLocked()||!draft.rows.length?'disabled':'')}</div></div></div></section><input id="swFileInput" type="file" accept="video/*,.mov,.mkv,.avi,.m4v" multiple hidden>`;
    if(sourceLocked())$('sourceWorkspaceRoot').querySelectorAll('input,select,[data-sw="apply"],[data-sw="edit"],[data-sw="remove"]').forEach(input=>input.disabled=true);
    installMarquee();localThumbnails();animateNumbers($('sourceWorkspaceRoot'));
  }
  function updateSelection(library=false){
    const set=library?libSelected:selected,root=$(library?'sourceLibraryRoot':'sourceWorkspaceRoot');
    root.querySelectorAll('.sw-card').forEach(e=>{const yes=set.has(e.dataset.sha);e.classList.toggle('selected',yes);e.querySelector('.sw-card-select')?.setAttribute('aria-pressed',String(yes));});
    root.querySelectorAll(library?'[data-sw-lib-selected]':'[data-sw-selected]').forEach(e=>{e.textContent=(library?'': '· ')+set.size+' đang chọn';});
  }
  function renderGrid(){window.SunnyQuickPreview?.stop();const rows=visibleRows();$('swGrid').innerHTML=cards(rows)||'<div class="sw-empty">Không có video khớp bộ lọc.</div>';installMarquee();localThumbnails();}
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
    const grid=$('swGrid');if(!grid || grid.dataset.marquee)return;grid.dataset.marquee='yes';
    grid.addEventListener('pointerdown',event=>{
      if(event.target!==grid || event.pointerType==='touch' || busy)return;const origin={x:event.clientX,y:event.clientY},base=event.ctrlKey||event.metaKey?new Set(selected):new Set();const box=document.createElement('div');box.className='sw-marquee';grid.append(box);grid.setPointerCapture(event.pointerId);
      const move=e=>{const g=grid.getBoundingClientRect(),left=Math.min(origin.x,e.clientX),top=Math.min(origin.y,e.clientY),right=Math.max(origin.x,e.clientX),bottom=Math.max(origin.y,e.clientY);Object.assign(box.style,{left:(left-g.left)+'px',top:(top-g.top)+'px',width:(right-left)+'px',height:(bottom-top)+'px'});selected=new Set(base);grid.querySelectorAll('.sw-card').forEach(card=>{const r=card.getBoundingClientRect();if(r.left<right&&r.right>left&&r.top<bottom&&r.bottom>top)selected.add(card.dataset.sha);});updateSelection();};
      const end=()=>{box.remove();grid.removeEventListener('pointermove',move);grid.removeEventListener('pointerup',end);grid.removeEventListener('pointercancel',end);};grid.addEventListener('pointermove',move);grid.addEventListener('pointerup',end);grid.addEventListener('pointercancel',end);
    });
  }
  function filteredLibrary(){return source.items.filter(i=>(!libFilter.sku || i.metadata.sku_id===libFilter.sku)&&(!libFilter.variant || i.metadata.variant_ids?.includes(libFilter.variant)||i.metadata.segments?.some(s=>s.variant_ids?.includes(libFilter.variant)))&&(!libFilter.group || [...(i.metadata.attributes?.[libFilter.group] || []),...(i.metadata.segments || []).flatMap(s=>s.attributes?.[libFilter.group] || [])].includes(libFilter.value))&&(!libFilter.search || (i.file_name+' '+tagged(i.metadata).join(' ')).toLocaleLowerCase('vi').includes(libFilter.search.toLocaleLowerCase('vi')))&&(!libFilter.pending || !['confirmed','catalog_confirmed'].includes(i.state)));}
  function bar(name,count,total,attrs){return `<div class="sw-bar-row"><button class="sw-bar-button" type="button" data-sw="filter-library" ${attrs}>${esc(name)}<span class="sw-bar"><span style="width:${total?Math.max(1,100*count/total):0}%"></span></span></button><span class="sw-bar-count">${count}/${total}</span></div>`;}
  function renderLibrary(){
    if(!source || !$('sourceLibraryRoot'))return;window.SunnyQuickPreview?.stop();const sum=source.summary,items=filteredLibrary();
    $('sourceLibraryRoot').innerHTML=`<section class="sw-panel sw-library-header"><div class="sw-topline"><div><p class="sw-eyebrow">Thư viện chung · một video, nhiều câu chuyện</p><h2 class="sw-title"><span>Nguồn hình,</span> <span><em>đã có hệ thống.</em></span></h2><p class="sw-caption">Đếm video duy nhất. Các nhóm biến thể và thuộc tính có thể giao nhau; không cộng các nhóm thành tổng.</p></div><div class="sw-actions">${btn(icon('plus')+' Thêm nhãn','term')}${btn(icon('upload')+' Hồ sơ & nguồn','workspace')}</div></div><div class="sw-metrics"><div class="sw-metric"><div><strong data-sw-number="${sum.total}" data-number-key="library-total">${sum.total}</strong><span>video duy nhất</span></div></div><div class="sw-metric"><div><strong data-sw-number="${sum.ready}" data-number-key="library-ready">${sum.ready}</strong><span>nguồn đã phân loại</span></div></div><div class="sw-metric"><div><strong data-sw-number="${sum.total-sum.ready}" data-number-key="library-pending">${sum.total-sum.ready}</strong><span>cần xử lý</span></div></div></div></section><div class="sw-sku-grid">${sum.skus.map(s=>`<section class="sw-panel sw-sku"><div class="sw-between"><div><p class="sw-eyebrow">${esc(s.sku_id)}</p><h3>${esc(s.name)}</h3></div><strong class="sw-sku-total">${s.total}<small class="sw-small"> video</small></strong></div><p class="sw-small">${s.variants.length} biến thể có nguồn · ${Object.keys(s.attributes).length} nhóm thuộc tính</p>${s.variants.length?s.variants.map(v=>bar(v.name,v.count,s.total,`data-sku="${s.sku_id}" data-variant="${esc(v.id)}"`)).join(''):'<p class="sw-small">Chưa gán biến thể riêng.</p>'}<details><summary>Thuộc tính & hành động</summary>${Object.entries(s.attributes).map(([k,v])=>`<p class="sw-small">${esc(labels[k] || k)}</p>${v.map(a=>bar(a.name,a.count,s.total,`data-sku="${s.sku_id}" data-group="${esc(k)}" data-value="${esc(a.name)}"`)).join('')}`).join('')}${s.actions.length?'<p class="sw-small">Hành động</p>'+s.actions.map(a=>`<span class="sw-tag">${esc(a.name)} · ${a.count}/${s.total}</span>`).join(' '):''}</details><div class="sw-actions" style="margin-top:14px">${btn('Xem '+s.total+' video','filter-library','',`data-sku="${s.sku_id}"`)}</div></section>`).join('')}</div><section class="sw-panel sw-library-results"><div class="sw-between"><h3 style="margin:0">Video trong kho <span class="sw-small" id="swLibCount">${items.length} kết quả</span></h3><div class="sw-actions">${btn('Cần xử lý','pending-library')}${btn('Xóa bộ lọc','reset-library')}</div></div><div class="sw-filterbar" style="margin:15px 0"><input type="search" id="swLibSearch" placeholder="Tìm video hoặc nhãn…" value="${esc(libFilter.search || '')}" aria-label="Tìm trong thư viện"><select id="swLibSku" aria-label="Lọc sản phẩm"><option value="">Tất cả sản phẩm</option>${skuOptions(libFilter.sku,false)}</select></div><div class="sw-between" style="margin:0 0 15px"><span class="sw-small" data-sw-lib-selected>${libSelected.size} đang chọn</span><div class="sw-actions">${btn('Chọn kết quả đang hiển thị','select-library-all')}${btn('Sửa nhãn đã chọn','edit-library-many')}${btn(icon('link')+' Đưa vào bài','add-library-selected','primary')}</div></div><div class="sw-grid" id="swLibraryGrid">${cards(items.slice(0,libLimit).map(serverRow),true)||'<div class="sw-empty">Chưa có video khớp bộ lọc.</div>'}</div>${items.length>libLimit?'<div class="sw-actions" style="margin-top:15px">'+btn('Xem thêm video','more-library')+'</div>':''}<details class="sw-management"><summary>Quản lý danh mục nhãn · ngừng dùng không xóa video</summary><h4>Sản phẩm · SKU</h4><div class="sw-term-list">${(source.products || live.skus).map(p=>`<span class="sw-term">${esc(p.sku_id+' · '+p.name)}<button type="button" data-sw="sku-status" data-sku="${esc(p.sku_id)}" data-action="${live.skus.some(s=>s.sku_id===p.sku_id)?'archive':'restore'}">${live.skus.some(s=>s.sku_id===p.sku_id)?'Ngừng sử dụng':'Khôi phục'}</button></span>`).join('')}</div><h4>Biến thể · thuộc tính · hành động</h4><div class="sw-term-list">${source.terms.map(t=>`<span class="sw-term">${esc((t.kind==='variant'?skuName(t.sku_id)+' · ':t.kind==='attribute'?(labels[t.group]||t.group)+' · ':'')+t.name)}${t.active?`<button type="button" data-sw="retire-term" data-id="${esc(t.id)}" aria-label="Ngừng dùng ${esc(t.name)}">×</button>`:`<button type="button" data-sw="restore-term" data-id="${esc(t.id)}">Khôi phục</button>`}</span>`).join('')}</div></details></section>`;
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
  function closeDialog(){dialog.querySelectorAll('video').forEach(v=>v.pause());dialog.close();dialogAction=null;if(dialogResolve){const resolve=dialogResolve;dialogResolve=null;resolve(false);}}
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
    if(!draft || sourceLocked())return;adding=true;const incoming=[...list],targetDraft=draft,targetRoot=live.project_root;let attached=0;renderWorkspace();
    try{
      const additions=[],fileErrors=[];
      for(let index=0;index<incoming.length;index++){
        const file=incoming[index];let sha;
        try{
          if(!/\.(mp4|mov|mkv|webm|avi|m4v)$/i.test(file.name) || !file.size || file.size>8*1024**3)throw new Error('Video cần hợp lệ và tối đa 8 GB.');
          sha=await hashFile(file,n=>announce('Đang kiểm tra '+file.name+' · '+(index+1)+'/'+incoming.length,'',100*(index+n)/incoming.length));
        }catch(error){fileErrors.push(file.name+': '+error.message);continue;}
        if(draft!==targetDraft || live.project_root!==targetRoot)throw new Error('Ngữ cảnh bài đã đổi. Chọn lại video trong bài đúng.');
        files.set(sha,file);if(!urls.has(sha))urls.set(sha,URL.createObjectURL(file));
        const existing=draft.rows.find(r=>r.sha256===sha);if(existing){selected.add(sha);attached++;continue;}
        if(additions.some(r=>r.sha256===sha))continue;
        if(draft.rows.length+additions.length>=500)throw new Error('Mỗi giỏ tối đa 500 video.');
        additions.push({sha256:sha,file_name:file.name,size_bytes:file.size,duration_us:0,existing:false,revision:0,state:'new',metadata:emptyMeta(),original:null,classified:false});
      }
      if(additions.length){const lookup=await request('lookup',{hashes:additions.map(r=>r.sha256)}),found=new Map(lookup.items.map(i=>[i.sha256,i]));additions.forEach(row=>{const known=found.get(row.sha256);draft.rows.push(known?serverRow(known):row);selected.add(row.sha256);});}
      if(additions.length)changed();else persist();announce((attached?'Đã nhận lại '+attached+' tệp trên máy; giữ nguyên tiến độ tải. ':'')+'Đã nhận '+additions.length+' video vào nháp. '+additions.filter(r=>draft.rows.find(i=>i.sha256===r.sha256)?.existing).length+' video đã có được điền nhãn từ kho. Chưa gửi tệp mới lên NAS.','success',0);
      if(fileErrors.length)announce('Đã giữ '+additions.length+' video nhận thành công. '+fileErrors.length+' tệp cần chọn lại: '+fileErrors.join(' · '),'error',0);
    }finally{adding=false;renderWorkspace();}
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
    if(sourceLocked()||!draft)return;submitting=true;renderWorkspace();
    try{
      const initial=draft,resumable=draft.import_id?await sourceImportRequest(live.project_root,draft.import_id,false,announce):null;
      if(draft!==initial)return;
      if(!['committing','committed'].includes(resumable?.status)&&!await syncSources({resume:true}))return;
      const p=packet();if(!p)throw new Error('Chọn kịch bản đang có trong ngày làm việc.');
      if(!draft.rows.length)throw new Error('Giỏ chưa có video. Chọn nguồn cho hồ sơ trước khi xác nhận.');
      if(!draft.primary_sku_id)throw new Error('Chọn sản phẩm chính của bài trước khi gửi.');
      if(p.script_hash!==draft.script_hash&&!resumable)throw new Error('Kịch bản vừa thay đổi. Xác nhận lại nguồn để nhận nội dung mới.');
      if(draft.rows.some(r=>!r.classified || !r.metadata.sku_id))throw new Error('Còn video chưa phân loại. Lọc “Chưa phân loại” để xử lý hoặc gỡ khỏi giỏ gửi.');
      const updates=draft.rows.filter(r=>r.existing&&!same(r.metadata,r.original)),newRows=draft.rows.filter(r=>!r.existing),other=draft.rows.filter(r=>r.metadata.sku_id!==draft.primary_sku_id);
      if(!draft.import_id){
        const body=`<p><strong>${newRows.length}</strong> video mới sẽ được chuyển lên NAS; <strong>${draft.rows.length-newRows.length}</strong> video đã có sẽ được dùng lại.</p><p>Sản phẩm chính của bài: <strong>${esc(skuName(draft.primary_sku_id))}</strong>.</p>${other.length?`<p class="sw-notice">${other.length} video khác sản phẩm chính vẫn lưu trong kho nhưng không tự được dùng dựng bài một sản phẩm này.</p>`:''}${updates.length?'<h3>Nhãn kho chung sẽ thay đổi</h3>'+diffHTML(updates.map(row=>({row,metadata:row.metadata}))):''}<p class="sw-small">Xác nhận tại đây cũng lưu sản phẩm của bài. Không cần sang màn hình khác xác nhận lần nữa.</p>`;
        if(!await ask('Kiểm tra trước khi gửi NAS',body,'Xác nhận & bắt đầu'))return;
      }
      busy=true;renderWorkspace();
      try{
        let imported;
        if(draft.import_id)imported=await sourceImportRequest(live.project_root,draft.import_id,false,announce);
        else{imported=await request('prepare',{content_id:draft.content_id,script_hash:draft.script_hash,primary_sku_id:draft.primary_sku_id,expected_intent_revision:draft.expected_intent_revision,expected_links_revision:draft.expected_links_revision,allow_library:draft.allow_library,confirmed:true,items:draft.rows.map(r=>({sha256:r.sha256,file_name:r.file_name,size_bytes:r.size_bytes,expected_revision:r.revision,decision:r.existing?(same(r.metadata,r.original)?'keep':'update'):'new',metadata:r.metadata,confirm_update:r.existing&&!same(r.metadata,r.original)}))});draft.import_id=imported.id;persist();}
        if(imported.status!=='committed' && imported.status!=='committing'){
          imported=await transferSourceFiles(imported,{projectRoot:live.project_root,getFile:sha=>files.get(sha),fileName:sha=>draft.rows.find(row=>row.sha256===sha)?.file_name || sha,onProgress:(sent,total,current)=>announce('Đang chuyển '+(draft.rows.find(row=>row.sha256===current.sha256)?.file_name || 'video')+' · '+current.index+'/'+current.count+' · '+Math.round(total?sent/total*100:100)+'%. Phần đã nhận được giữ lại.','',total?sent/total*80:80),onRetry:announce});
          if(!['committing','committed'].includes(imported.status))imported=await sourceImportRequest(live.project_root,imported.id,true,announce);
        }
        while(imported.status==='committing'){announce(imported.phase,'',90);await new Promise(r=>setTimeout(r,1100));imported=await sourceImportRequest(live.project_root,imported.id,false,announce);}
        if(imported.status!=='committed')throw new Error(imported.error || 'Lô chưa hoàn tất; có thể tiếp tục, không cần tải lại phần đã nhận.');
        lastUndo=(imported.result?.changed || []).filter(c=>updates.some(r=>r.sha256===c.sha256));localStorage.removeItem(key());const id=draft.content_id;draft=null;await refresh();loadDraft(id);persist();announce('Đã lưu '+(imported.result?.new_count || 0)+' video mới, tận dụng '+(imported.result?.reused_count || 0)+' video có sẵn. Sản phẩm và giỏ nguồn của bài đã được xác nhận.','success',100);
      }finally{busy=false;renderWorkspace();renderLibrary();}
    }finally{submitting=false;renderWorkspace();}
  }
  function libraryTargetContext(hashes){
    return {project_root:live.project_root,production_date:live.production_date,hashes:unique(hashes),state:live,content_id:'',sequence:0,loading:false,submitting:false,controller:null};
  }
  function addLibrary(hashes){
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
  function termDialog(){
    showDialog('Thêm lựa chọn phân loại',`<p class="sw-caption">Biến thể thuộc một sản phẩm. Màu, kích thước và hành động không cần tạo thành SKU mới.</p><div class="sw-term-form"><label class="sw-field"><span>Loại lựa chọn</span><select id="swTermKind"><option value="variant">Biến thể</option><option value="attribute">Thuộc tính</option><option value="action">Hành động</option><option value="product">Sản phẩm / SKU</option></select></label><label class="sw-field"><span>Tên</span><input id="swTermName" type="text" maxlength="150" placeholder="Ví dụ: Bản To Trắng"></label><label class="sw-field"><span>Sản phẩm của biến thể</span><select id="swTermSku">${skuOptions(draft?.primary_sku_id)}</select></label><label class="sw-field"><span>Nhóm thuộc tính (khi thêm thuộc tính)</span><input id="swTermGroup" list="swGroupNames" type="text" placeholder="color, size, clarity hoặc nhóm mới"><datalist id="swGroupNames">${unique(source.terms.filter(t=>t.kind==='attribute').map(t=>t.group)).map(g=>`<option value="${esc(g)}">${esc(labels[g] || g)}</option>`).join('')}</datalist></label></div>`,async()=>{
      const kind=$('swTermKind').value,name=$('swTermName').value.trim();if(!name)throw new Error('Điền tên lựa chọn.');
      if(kind==='product'){const response=await fetch('/api/editor/quick-create-sku',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({project_root:live.project_root,product_name:name})});const result=await response.json();if(!response.ok || !result.ok)throw new Error(result.error || 'Chưa thêm được sản phẩm.');}
      else await request('term',{kind,name,group:kind==='attribute'?$('swTermGroup').value.trim():'',sku_id:kind==='variant'?$('swTermSku').value:'',expected_revision:0});
      await refresh();renderWorkspace();renderLibrary();announce('Đã thêm lựa chọn. Metadata video chưa thay đổi.','success');return true;
    },'Thêm lựa chọn');
  }
  async function retireTerm(id,active){const term=source.terms.find(t=>t.id===id);if(!term)return;if(!await ask(active?'Khôi phục nhãn?':'Ngừng dùng nhãn?',`<p>${esc(term.name)}: ${active?'hiện lại trong lựa chọn phân loại.':'ẩn khỏi lựa chọn mới. Nhãn lịch sử, video và draft không bị xóa.'}</p>`))return;await request('term',{...term,expected_revision:term.revision,active});await refresh();renderWorkspace();renderLibrary();}
  async function undo(){if(!lastUndo.length)return;if(!await ask('Hoàn tác nhãn vừa sửa?',`<p>Khôi phục phiên bản trước của ${lastUndo.length} video. Nếu một video đã được sửa tiếp, tool sẽ báo xung đột thay vì ghi đè.</p>`,'Hoàn tác'))return;let count=0;for(const item of lastUndo){await request('undo',{source_hash:item.sha256,expected_revision:item.revision,confirmed:true});count++;}lastUndo=[];await syncSources({notify:true});announce('Đã hoàn tác nhãn '+count+' video.','success');}
  function render(next){
    mount();if(!next?.source_workspace)return;let loaded=false;
    const different=live && (live.project_root!==next.project_root || live.production_date!==next.production_date);if(different && sourceLocked()){announce('Đang xử lý lô hiện tại. Giữ nguyên bài cho đến khi hoàn tất.','error');return;}
    const missing=draft&&!next.contents?.some(p=>p.content_id===draft.content_id);
    if(missing&&!different&&sourceLocked()){announce('Hồ sơ đang xử lý đã đổi ở máy khác; hoàn tất hoặc kiểm tra lại lô hiện tại trước khi chuyển bài.','error');return;}
    if(draft&&(different||missing)&&!persist())return;
    live=next;source=next.source_workspace;
    if(!draft || different || missing){pauseProfileAudio();draft=null;if(different){profileSearch='';if($('swProfileSearch'))$('swProfileSearch').value='';}let active='';try{active=sessionStorage.getItem(activeProfileKey()) || '';}catch{}const id=next.contents?.find(p=>p.content_id===active)?.content_id || next.contents?.[0]?.content_id;if(id){loadDraft(id);loaded=true;}}
    if(draft){renderWorkspace();}else{renderProfiles();renderProfileDetail();$('sourceWorkspaceRoot').innerHTML='<section class="sw-panel sw-empty"><div><strong>Chưa có kịch bản trong ngày này</strong><p>Thêm kịch bản ở Content hoặc chọn ngày đã có hồ sơ. Thư viện chung vẫn xem được.</p></div></section>';}
    renderLibrary();animateNumbers($('sourceLibraryRoot'));
    if(loaded&&!sourceLocked()&&!dialog.open){const id=draft?.content_id;setTimeout(()=>{if(draft?.content_id===id&&!sourceLocked()&&!dialog.open)syncSources({fetchLatest:false});},0);}
  }
  document.addEventListener('change',event=>{
    const e=event.target;
    if(e.id==='swFileInput'){addFiles(e.files).catch(error=>announce(error.message,'error'));return;}
    if(e.id==='swPrimary'){if(sourceLocked())return;draft.primary_sku_id=e.value;changed();renderProfileDetail();$('swBulkLabels').outerHTML=labelFields(emptyMeta(e.value),'swBulkLabels');return;}
    if(e.id==='swAllowLibrary'){if(sourceLocked())return;draft.allow_library=e.checked;changed();return;}
    if(e.id==='swFilter'){workspaceFilter=e.value;renderGrid();return;}
    if(e.id==='swLibSku'){libFilter.sku=e.value;delete libFilter.variant;delete libFilter.group;delete libFilter.value;renderLibrary();return;}
    if(e.matches('[data-label-sku]')){const container=e.closest('.sw-labels'),meta=readLabels(container);meta.variant_ids=[];container.outerHTML=labelFields(meta,container.id);if(container.id==='swEditLabels' && dialogSegments.length){dialogSegments.forEach(s=>{s.variant_ids=[];});appliedLabels=null;$('swDialogStatus').textContent='Đã đổi sản phẩm. Kiểm tra rồi áp lại nhãn vào từng đoạn hoặc tất cả đoạn; biến thể sản phẩm cũ đã bỏ.';}return;}
    if(e.matches('[data-label-type]')){const details=e.closest('details'),count=details.querySelectorAll('input:checked').length,summary=details.querySelector('summary');summary.textContent=summary.textContent.split(' · ')[0]+(count?' · '+count:'');}
  });
  let searchTimer;
  document.addEventListener('input',event=>{if(event.target.id==='swProfileSearch'){profileSearch=event.target.value;renderProfiles();}if(event.target.id==='swSearch'){search=event.target.value;clearTimeout(searchTimer);searchTimer=setTimeout(renderGrid,120);}if(event.target.id==='swLibSearch'){libFilter.search=event.target.value;const input=event.target,position=input.selectionStart;clearTimeout(searchTimer);searchTimer=setTimeout(()=>{renderLibrary();$('swLibSearch').focus();$('swLibSearch').setSelectionRange(position,position);},160);}});
  async function dispatch(button){
    const action=button.dataset.sw,sha=button.dataset.sha,library=button.dataset.library==='true';
    if(action==='dialog-close'){closeDialog();return;}
    if(action==='dialog-confirm'){if(!dialogAction)return;const action=dialogAction;button.disabled=true;try{const result=await action();if(result!==false&&dialogAction===action)closeDialog();}catch(error){if($('swDialogStatus'))$('swDialogStatus').textContent=error.message;}finally{button.disabled=false;}return;}
    if(action==='select-library'){if(!source?.items.some(i=>i.sha256===sha))return;libSelected.has(sha)?libSelected.delete(sha):libSelected.add(sha);updateSelection(true);return;}
    if(sourceLocked())return;
    if(action==='select-source'){if(!draft?.rows.some(row=>row.sha256===sha))return;selected.has(sha)?selected.delete(sha):selected.add(sha);updateSelection();return;}
    if(action==='files')$('swFileInput').click();
    if(action==='apply')await applyBulk();
    if(action==='save-draft'){persist();announce('Đã lưu nháp trên trình duyệt này. Tệp mới chưa gửi NAS.','success');}
    if(action==='remove'){draft.rows=draft.rows.filter(r=>r.sha256!==sha);draft.removed_hashes=unique([...(draft.removed_hashes || []),sha]);selected.delete(sha);changed();renderWorkspace();}
    if(action==='select-all'){visibleRows().forEach(r=>selected.add(r.sha256));updateSelection();}
    if(action==='select-none'){selected.clear();updateSelection();}
    if(action==='edit')edit(sha,library);
    if(action==='edit-library-many')edit('',true,true);
    if(action==='submit')await submit();
    if(action==='reload'){await syncSources({notify:true});document.querySelector('.sw-source-more summary')?.focus({preventScroll:true});}
    if(action==='library')switchEditorTab(3);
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
  document.addEventListener('keydown',event=>{if(event.key!=='Escape')return;const picker=document.querySelector('.sw-picker[open]');if(!picker||picker.closest('dialog'))return;event.preventDefault();closeLabelPickers();if(picker.contains(event.target))picker.querySelector('summary').focus();},true);
  document.addEventListener('click',event=>{const button=event.target.closest('[data-sw]');if(!button)return;dispatch(button).catch(error=>{if(dialog.open&&$('swDialogStatus'))$('swDialogStatus').textContent=error.message;else announce(error.message,'error');});});
  dialog.addEventListener('cancel',event=>{event.preventDefault();const picker=dialog.querySelector('.sw-picker[open]');if(picker){closeLabelPickers();picker.querySelector('summary').focus();return;}closeDialog();});
  window.addEventListener('beforeunload',event=>{if(busy||adding){event.preventDefault();event.returnValue='';}});
  window.SunnySources={render,renderProfiles,openContent,isBusy:sourceLocked,activeContentId(){return draft?.content_id || '';},previewContext(sha,library=false){const row=library?source?.items.find(item=>item.sha256===sha):draft?.rows.find(item=>item.sha256===sha);return {project_root:live?.project_root,local_url:!library?urls.get(sha)||'':'',existing:!!row&&(library||!!row.existing)};},openLibrary(sku=''){libFilter=sku?{sku}:{};libLimit=24;renderLibrary();switchEditorTab(3);}};
  mount();if(typeof currentLiveState!=='undefined' && currentLiveState)render(currentLiveState);
})();

(() => {
  'use strict';
  let active=null;
  const players=new Map();
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  const cardFor=element=>element instanceof Element?element.closest('#swGrid .sw-card, #swLibraryGrid .sw-card'):null;
  function clearPlaybackHandlers(video){video.onloadeddata=null;video.onerror=null;video.onloadedmetadata=null;video.ontimeupdate=null;video.onended=null;}
  function dispose(video){video.pause();clearPlaybackHandlers(video);video.removeAttribute('src');video.load();video.remove();}
  function release(token){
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
    token.card.classList.remove('sw-previewing');token.note.hidden=true;token.card.removeAttribute('aria-busy');
  }
  function message(token,text){if(active!==token)return;token.note.textContent=text;token.note.hidden=false;}
  function delay(ms,signal){return new Promise(resolve=>{const done=()=>{clearTimeout(timer);signal.removeEventListener('abort',done);resolve();};const timer=setTimeout(done,ms);signal.addEventListener('abort',done,{once:true});});}
  async function fetchPreview(token,enqueue){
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
      if(!token.context.local_url&&!token.context.existing){token.card.removeAttribute('aria-busy');message(token,'Chọn lại tệp trên máy để xem nhanh.');return;}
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
    if(!card || document.hidden || reduced.matches&&!explicit)return;
    if(active?.card===card)return;stop();const context=window.SunnySources?.previewContext(card.dataset.sha,card.dataset.library==='true');if(!context?.project_root)return;
    const sourceKey=JSON.stringify([context.project_root,card.dataset.sha,context.local_url||'nas']);
    const token={card,context,sourceKey,explicit,sticky:explicit&&matchMedia('(hover:none)').matches,note:card.querySelector('.sw-quick-state'),controller:new AbortController()};if(!token.note)return;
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
