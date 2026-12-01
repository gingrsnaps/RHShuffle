/* Authenticated, bounded diagnostics—no gameplay hooks or extra update loop. */
(() => {
  'use strict';
  const root=document.getElementById('systemHealth'); if(!root) return;
  const find=id=>document.getElementById(id);
  const set=(n,s)=>{if(n && n.textContent!==String(s)) n.textContent=String(s)};
  let health=null;
  function attention(){
    const issues=(health?.components||[]).filter(x=>x.state!=='good');
    const list=find('adminIssueList');
    if(list){list.replaceChildren(...issues.map(x=>{const li=document.createElement('li');li.textContent=x.label+': '+x.detail;return li}));list.hidden=!issues.length;}
    const status=find('adminAttention');if(status) status.dataset.state=issues.length?'warning':'good';
    set(find('attentionSummary'),issues.length?'Needs attention':'Provider health and storage ready');
  }
  function render(value){
    if(!value?.components) return;health=value;
    for(const card of root.querySelectorAll('[data-health-card]')){
      const data=value.components.find(x=>x.key===card.dataset.healthCard);
      if(!data)continue;
      card.dataset.state=data.state;
      set(card.querySelector('[data-health-status]'),data.status);
      set(card.querySelector('[data-health-detail]'),data.detail);
      set(card.querySelector('[data-health-time]'),data.last_success?new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',dateStyle:'medium',timeStyle:'short'}).format(new Date(data.last_success*1000))+' ET':'No verified update');
    }
    const m=value.metrics||{},storage=m.storage||{};
    const items=[['Requests',m.requests??0],['Server errors',m.server_errors??0],['Request p95',(m.latency?.p95_ms??0)+' ms'],
      ['Disk writes',storage.writes??0],['Save p95',(storage.write?.p95_ms??0)+' ms'],['State size',((storage.bytes??0)/1048576).toFixed(2)+' MB']];
    const details=find('healthMetrics');if(details)details.replaceChildren(...items.map(([label,value])=>{
      const box=document.createElement('div'),span=document.createElement('span'),strong=document.createElement('strong');
      span.textContent=label;strong.textContent=String(value);box.append(span,strong);return box;
    }));
    attention();
  }
  globalThis.RedHealth={render,attention};
  try{render(JSON.parse(root.dataset.health))}catch{}
  find('copyHealthReport')?.addEventListener('click',async event=>{
    const button=event.currentTarget,feedback=find('healthReportFeedback');button.disabled=true;
    try{
      const r=await fetch('/admin/health-report',{credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'},signal:AbortSignal.timeout(12000)});
      if(!r.ok)throw Error(r.status===401?'Sign in again to access diagnostics.':'Support report unavailable.');
      const content=JSON.stringify(await r.json(),null,2);
      try{await navigator.clipboard.writeText(content);set(feedback,'Support report copied.');}
      catch{const url=URL.createObjectURL(new Blob([content],{type:'application/json'}));const link=document.createElement('a');link.href=url;link.download='redhunllef-diagnostics.json';link.click();setTimeout(()=>URL.revokeObjectURL(url),1500);set(feedback,'Downloaded diagnostics report.');}
    }catch(e){set(feedback,e.message)}finally{button.disabled=false;if(feedback)feedback.hidden=false}
  });
})();