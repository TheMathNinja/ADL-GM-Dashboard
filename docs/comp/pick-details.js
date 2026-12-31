'use strict';
// Optional data must never delay the picks or leave an old popup after a team switch.
function createCompPickDetails(d,teams,read){
  const tip=document.createElement('div');
  tip.id='comp-pick-tip';
  tip.setAttribute('role','tooltip');
  tip.hidden=true;
  document.body.append(tip);
  let active,hideTimer,history,auctions;
  const teamName=id=>teams.find(t=>t.franchise_id===id)?.franchise_name;
  const money=value=>'$'+value.toFixed(2)+'m';
  function hide(){
    clearTimeout(hideTimer);
    active?.button.removeAttribute('aria-describedby');
    active=null;
    tip.hidden=true;
  }
  function leave(){
    clearTimeout(hideTimer);
    hideTimer=setTimeout(hide,160);
  }
  function render(){
    if(!active)return;
    const {button,content}=active;
    if(!button.isConnected)return hide();
    const {label,title,rows,note}=content();
    tip.replaceChildren();
    el(tip,'div',label,'comp-tip-label');
    el(tip,'strong',title,'comp-tip-heading');
    const list=el(tip,'dl');
    for(const [key,value] of rows){
      el(list,'dt',key);
      el(list,'dd',value);
    }
    if(note)el(tip,'p',note);
    tip.hidden=false;
    const r=button.getBoundingClientRect();
    if(r.bottom<0||r.top>innerHeight||!r.width)return hide();
    const left=Math.min(innerWidth-tip.offsetWidth-8,Math.max(8,r.left+(r.width-tip.offsetWidth)/2));
    const below=innerHeight-r.bottom-8;
    const top=below>=tip.offsetHeight+8||below>r.top?r.bottom+8:r.top-8-tip.offsetHeight;
    tip.style.left=left+'px';
    tip.style.top=Math.max(8,Math.min(top,innerHeight-tip.offsetHeight-8))+'px';
  }
  tip.onpointerenter=()=>clearTimeout(hideTimer);
  tip.onpointerleave=leave;
  document.addEventListener('keydown',e=>{if(e.key==='Escape')hide()});
  document.addEventListener('pointerdown',e=>{
    if(active&&!tip.contains(e.target)&&!active.button.contains(e.target))hide();
  });
  window.addEventListener('resize',hide);
  window.addEventListener('scroll',e=>{
    if(!active||tip.contains(e.target))return;
    // A scroll event may arrive after the new cell gets focus or pointer entry.
    if(active.button.matches(':focus-visible, :hover'))render();
    else hide();
  },true);
  read('comp-history.json').catch(()=>null).then(data=>{history=data;render()});
  read('views/comp-auctions.json').catch(()=>null).then(data=>{
    auctions=data?.built===d.comp.built_at&&Array.isArray(data.auctions)?data.auctions:null;
    render();
  });

  function bind(cell,content){
    const button=document.createElement('button');
    button.type='button';
    button.className='comp-tip-trigger';
    button.append(...cell.childNodes);
    cell.append(button);
    function show(){
      hide();
      active={button,content};
      render();
      button.setAttribute('aria-describedby',tip.id);
    }
    button.onpointerenter=e=>{if(e.pointerType==='mouse')show()};
    button.onpointerleave=e=>{if(e.pointerType==='mouse')leave()};
    button.onfocus=()=>requestAnimationFrame(()=>{
      if(button.matches(':focus-visible'))show();
    });
    button.onblur=()=>{if(active?.button===button)hide()};
    button.onclick=e=>{
      if(e.pointerType==='touch'&&active?.button===button)hide();
      else show();
    };
  }

  function teamCard(team){
    const rows=[];
    for(let year=d.season;year>=2021;year--){
      const slots=history?.[year]?.[team.franchise_id]??[];
      const value=history===undefined?'Loading…':!history?.[year]?'Unavailable':
        slots.length?slots.length+'  ·  '+slots.join(', '):'0';
      rows.push([String(year),value]);
    }
    return {label:'Compensatory picks won',title:team.franchise_name,rows,
      note:'Original awards by draft year. ADL began in 2016 and introduced compensatory picks in 2021.'};
  }
  function contractCard(id,conf,title){
    const q=d.quotes.find(p=>p.id===id&&p.conference===conf);
    const roster=d.teams.find(t=>teams.some(c=>c.code===t.id&&c.conference===conf)&&
      t.roster.some(p=>p.player_id===id));
    const player=roster?.roster.find(p=>p.player_id===id);
    const club=roster?.id??q?.team;
    const salary=player?.prev_salary??q?.salary,years=player?.prev_years??q?.years;
    const rows=[];
    if(club)rows.push(['ADL team',teams.find(t=>t.code===club)?.franchise_name??club]);
    if(q?.team===club&&q?.contract)rows.push(['Contract',q.contract]);
    if(Number.isFinite(salary))rows.push(['Salary',money(salary)]);
    if(Number.isInteger(years)&&years>0)rows.push(['Years left',years],['Final season',d.season+years-1]);
    return {label:'Current contract',title,rows,note:club?null:'No current contract on the '+conf+' roster.'};
  }
  function bidCard(id,conf,title){
    const win=d.comp.events.find(e=>e.player_id===id&&e.conference===conf&&
      e.cfa_event==='GAINED'&&e.acquired==='auction');
    const rows=[];
    if(!win)return {label:'UFA auction',title,rows,note:'Auction details unavailable.'};
    const date=new Date(win.date+'T00:00:00Z').toLocaleDateString('en-US',
      {month:'short',day:'numeric',year:'numeric',timeZone:'UTC'});
    rows.push(['Won on',date],['Won by',teamName(win.franchise_id)]);
    const bid=auctions?.find(b=>b.player===id&&b.winner===win.franchise_id);
    if(bid){
      rows.push(['Nominated by',teamName(bid.nominated)]);
      if(bid.forced)rows.push(['Forced by',teamName(bid.forced)]);
      else rows.push(['Competing bidder',teamName(bid.competitor)??'None recorded']);
    }
    return {label:conf+' UFA auction',title,rows,note:!bid?
      (auctions===undefined?'Loading bid history…':'Bid history unavailable.'):
      bid.forced?'The competing bidder forced the winning team’s automatic bid increase.':
      bid.competitor?'The winner outbid the previous high bidder directly.':null};
  }
  function attach(conf){
    for(const row of document.querySelectorAll('.comp-board-table tbody tr')){
      const name=row.querySelector('.comp-board-team span').textContent;
      const team=teams.find(t=>t.conference===conf&&t.franchise_name===name);
      if(team)bind(row.querySelector('.comp-board-team'),()=>teamCard(team));
      const id=row.dataset.playerId;
      if(!id)continue;
      const title=row.cells[2].textContent;
      bind(row.cells[2],()=>contractCard(id,conf,title));
      bind(row.cells[3],()=>bidCard(id,conf,title));
    }
  }
  return {hide,attach};
}
