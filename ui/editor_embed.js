'use strict';
(() => {
  const origin = 'https://barotool.indevs.in';
  const nonce = document.currentScript?.dataset.nonce;
  if (!/^[a-f0-9]{32}$/.test(nonce || '') || window.parent === window) return;
  const send = data => parent.postMessage({...data,nonce},origin);
  function reveal() {const toggle=document.getElementById('atelierEnvironmentToggle');if(toggle?.getAttribute('aria-expanded')!=='true')toggle?.click();}
  window.SunnyEditorEmbed = {prompt: kind=>send({type:'sunny-editor:support',kind}),reveal};
  document.addEventListener('click',event=>{
    const link=event.target.closest('nav[aria-label="Chuyển ứng dụng"] a');
    if (!link) return;
    event.preventDefault();
    if (new URL(link.href).pathname==='/content') send({type:'sunny-editor:navigate',route:'content'});
  },true);
  let moved=0;
  document.addEventListener('mousemove',event=>{if(performance.now()-moved>34){moved=performance.now();send({type:'sunny-editor:pointer',x:event.clientX,y:event.clientY});}},{passive:true});
  function ready() {
    send({type:'sunny-editor:ready'});
    const details=document.getElementById('wsDetails');
    if(details&&!document.getElementById('sunnyDisconnectWeb')){
      const button=document.createElement('button');button.id='sunnyDisconnectWeb';button.type='button';button.className='btn-3d';button.textContent='Đóng kết nối web · giữ lượt dựng';button.addEventListener('click',()=>send({type:'sunny-editor:disconnect'}));details.append(button);
      const retry=document.createElement('button');retry.type='button';retry.className='btn-3d';retry.textContent='Kết nối lại khung web';retry.addEventListener('click',()=>send({type:'sunny-editor:reconnect'}));details.append(retry);
    }
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',ready,{once:true});else ready();
})();
