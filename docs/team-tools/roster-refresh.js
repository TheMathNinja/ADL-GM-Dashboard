// Static Pages cannot hold a dispatch credential. Keep the write at GitHub's
// authenticated workflow form. Never infer publication from opening that form.
window.rosterRefresh = function (button, board, selection) {
  const repo='TheMathNinja/ADL-GM-Dashboard';
  const workflow='actions/workflows/refresh_rosters.yml';
  const url='https://github.com/'+repo+'/'+workflow;
  const modal=document.createElement('dialog');
  modal.style.cssText='width:min(430px,90vw);padding:22px;border:1px solid #d0d5dd;border-radius:10px;color:#17283c;font:16px/1.5 Inter,system-ui,sans-serif';
  modal.setAttribute('aria-label','Refresh ADL Rosters');
  modal.innerHTML='<h3 style="font-size:18px">Refresh ADL Rosters</h3><p role="status"></p><p class="hint"></p><p><a target="_blank" rel="noopener noreferrer">Open Refresh Rosters on GitHub</a></p><button type="button">Close</button>';
  document.body.append(modal);
  const status=modal.querySelector('[role=status]'), hint=modal.querySelector('.hint');
  const link=modal.querySelector('a'), close=modal.querySelector('button');
  link.href=url;
  close.onclick=()=>modal.close();
  let seq=0;
  modal.onclose=()=>{seq++};
  button.textContent='Refresh ADL Rosters';
  button.title='Check for newer rosters or open the authorized recalculation workflow';
  button.onclick=async()=>{
    if(modal.open)return;
    const id=++seq;
    modal.showModal();
    link.hidden=true;
    hint.textContent='';
    status.textContent='Checking the published data and refresh queue…';
    const read=async path=>{
      const res=await fetch(path,{cache:'no-cache',credentials:'omit',signal:AbortSignal.timeout(8000)});
      if(!res.ok)throw Error('Unavailable');
      return res.json();
    };
    const [data,queue]=await Promise.allSettled([
      read('../team-tools/board.json'),
      read('https://api.github.com/repos/'+repo+'/'+workflow+'/runs?branch=main&per_page=5')
    ]);
    if(id!==seq||!modal.open)return;
    const newer=data.value, runs=queue.value?.workflow_runs;
    if(newer?.season===board.season&&newer.teams?.length===32&&newer.quotes?.length&&
       newer.comp?.teams?.length===32&&/^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$/.test(newer.rosterDate)&&
       newer.rosterDate>board.rosterDate){
      const target=new URL(location.href);
      for(const [key,v] of Object.entries(selection()))if(v)target.searchParams.set(key,v);
      status.textContent='Newer rosters were published at '+new Date(newer.rosterDate.replace(' ','T')+'Z').toLocaleString('en-US',{timeZone:'America/New_York',month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit',timeZoneName:'short'})+'.';
      hint.textContent='Open the updated calculation in a new tab to keep your current work.';
      link.textContent='View updated rosters';
      link.href=target.href;
      link.hidden=false;
      return;
    }
    const active=Array.isArray(runs)&&runs.some(r=>r.status!=='completed');
    link.href=url;
    link.hidden=false;
    link.textContent=active?'Follow the existing run':'Open Refresh Rosters on GitHub';
    status.textContent=active?'A refresh is already queued or running. Please avoid a duplicate.':
      !Array.isArray(runs)?'Could not verify the queue. Check for an active run first.':
      newer?.rosterDate===board.rosterDate?'You have the latest published rosters.':'Could not confirm the published roster version.';
    hint.textContent=active?'Check again after publication.':
      'For a new calculation, a dashboard maintainer can select Run workflow on main. Other GMs receive the next scheduled update. Opening GitHub alone does not start a run.';
  };
};
