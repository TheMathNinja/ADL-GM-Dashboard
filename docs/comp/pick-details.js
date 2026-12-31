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
    const {label,title,rows,note,compact,team}=content();
    tip.classList.toggle('comp-tip-ledger',!!compact);
    tip.replaceChildren();
    const header=team?el(tip,'div',null,'comp-tip-team'):tip;
    el(header,'div',label,'comp-tip-label');
    el(header,'strong',title,'comp-tip-heading');
    if(team)compLogo(header,d.comp,team);
    const list=el(tip,'dl');
    for(const [key,value,kind] of rows){
      el(list,'dt',key,kind);
      el(list,'dd',value,kind);
    }
    if(note)el(tip,'p',note);
    tip.hidden=false;
    const r=button.getBoundingClientRect();
    if(r.bottom<0||r.top>innerHeight||!r.width)return hide();
    // Place tall ledgers beside their cell when there's room, keeping the trigger reachable.
    const below=innerHeight-r.bottom,above=r.top,width=tip.offsetWidth;
    tip.style.maxHeight='calc(100dvh - 16px)';
    let left,top;
    if(tip.offsetHeight+16>Math.max(above,below)&&Math.max(r.left,innerWidth-r.right)>=width+16){
      left=r.left>=width+16?r.left-width-8:r.right+8;
      top=r.top+(r.height-tip.offsetHeight)/2;
    }else{
      tip.style.maxHeight=Math.max(120,Math.max(above,below)-16)+'px';
      left=Math.min(innerWidth-width-8,Math.max(8,r.left+(r.width-width)/2));
      top=below>=tip.offsetHeight+16||below>above?r.bottom+8:r.top-8-tip.offsetHeight;
    }
    tip.style.left=left+'px';
    tip.style.top=Math.max(8,Math.min(top,innerHeight-tip.offsetHeight-8))+'px';
  }
  tip.onpointerenter=()=>clearTimeout(hideTimer);
  tip.onpointerleave=e=>{if(e.pointerType==='mouse')leave()};
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape')hide();
    if(active?.button===e.target&&tip.scrollHeight>tip.clientHeight&&['ArrowUp','ArrowDown'].includes(e.key)){
      e.preventDefault();
      tip.scrollTop+=e.key==='ArrowUp'?-60:60;
    }
  });
  tip.addEventListener('mousedown',e=>e.preventDefault());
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

  function bind(cell,content,label){
    const button=document.createElement('button');
    button.type='button';
    if(label)button.setAttribute('aria-label',label);
    button.className='comp-tip-trigger';
    button.append(...cell.childNodes);
    cell.append(button);
    function show(){
      hide();
      active={button,content};
      render();
      tip.scrollTop=0;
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
    return {label:'Compensatory Picks History',title:team.franchise_name,team,rows,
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
  function summaryCards(team,awards,labels){
    const id=team.franchise_id,title=team.franchise_name;
    const events=d.comp.events.filter(e=>e.franchise_id===id).sort((a,b)=>b.win_bid-a.win_bid);
    const lost=events.filter(e=>e.cfa_event==='LOST');
    const gained=events.filter(e=>e.cfa_event==='GAINED');
    const net=lost.length-gained.length;
    const sum=group=>group.reduce((total,e)=>total+Math.round(e.win_bid*100),0);
    const dollars=cents=>(cents<0?'−':'')+money(Math.abs(cents)/100);
    const loss=sum(lost),gain=sum(gained),balance=dollars(loss-gain);
    const player=e=>e.player_name.split(', ').reverse().join(' ')+(labels.get(e.player_id)??'');
    const lines=group=>group.map(e=>[player(e),money(e.win_bid)]);
    const bonuses=awards.filter(a=>!a.player);
    function players(group,label,total){
      return {title,label,rows:[...lines(group),['Total winning bids',dollars(total),'total']],
        note:group.length?null:'No qualifying players.'};
    }
    function netCard(){
      const pairs=d.comp.cancel.cancels.filter(pair=>pair.franchise_id===id);
      const unmatched=net<0?gained.filter(e=>!pairs.some(p=>p.gained_player_id===e.player_id)):
        d.comp.cancel.remaining_lost.filter(e=>e.franchise_id===id);
      const rows=[[lost.length+' lost − '+gained.length+' gained',String(net),'total'],...lines(unmatched)];
      const note=net===0?'No unmatched CFAs.':net>0?'Unmatched losses are shown before pick limits.':
        'Unmatched gains are shown after offsets.';
      return {label:'Net CFAs',title,rows,note};
    }
    function bonusCard(){
      const rows=bonuses.map(a=>[a.pick,a.draftSlot?
        team.conference+' draft order #'+a.draftSlot:'Net salary loss of '+balance]);
      const note=[];
      if(bonuses.some(a=>!a.draftSlot))note.push('Equal CFA counts and a net salary loss earned a fifth-round bonus.');
      if(bonuses.some(a=>a.draftSlot))note.push('Remaining fifth-round picks follow the finalized draft order.');
      if(!rows.length)note.push('No salary or draft-order bonus is projected.');
      return {label:'Bonus picks',title,rows,note:note.join(' ')};
    }
    function picksCard(){
      const rows=[[awards.length-bonuses.length+' CFA + '+bonuses.length+' bonus',String(awards.length),'total'],
        ...awards.map(a=>[a.pick,a.reason])];
      const board=d.comp.conferences[team.conference];
      const note=[];
      for(const [list,limit] of [[board.team_trim,'team'],[board.conference_trim,'conference']]){
        for(const e of list.filter(e=>e.franchise_id===id))note.push(player(e)+' fell outside the '+limit+' limit.');
      }
      if(!awards.length&&!note.length)note.push('No compensatory picks are projected.');
      return {label:'Net picks',title,rows,note:note.join(' ')};
    }
    function ledger(){
      return {label:'Net $ · Winning bids',title,compact:true,rows:[
        [dollars(loss)+' − '+dollars(gain),balance,'total'],
        ['Lost',dollars(loss),'subtotal'],...lines(lost),
        ['Gained',dollars(gain),'subtotal'],...lines(gained)
      ]};
    }
    return [()=>teamCard(team),()=>players(lost,'CFAs lost',loss),()=>players(gained,'CFAs gained',gain),
      netCard,bonusCard,picksCard,ledger];
  }

  function attach(conf,labels){
    const byTeam=new Map();
    for(const row of document.querySelectorAll('.comp-board-table tbody tr')){
      const name=row.querySelector('.comp-board-team span').textContent;
      const team=teams.find(t=>t.conference===conf&&t.franchise_name===name);
      if(!team)continue;
      bind(row.querySelector('.comp-board-team'),()=>teamCard(team));
      const id=row.dataset.playerId,draftSlot=row.dataset.draftSlot;
      const title=row.cells[2].textContent;
      const awards=byTeam.get(team.franchise_id)??[];
      awards.push({pick:row.cells[0].textContent.trim(),player:id,draftSlot,
        reason:id||draftSlot?title:'Net salary bonus'});
      byTeam.set(team.franchise_id,awards);
      if(!id)continue;
      bind(row.cells[2],()=>contractCard(id,conf,title));
      bind(row.cells[3],()=>bidCard(id,conf,title));
    }
    const table=document.querySelector('.comp-conference-summary table');
    for(const row of table.tBodies[0].rows){
      const team=teams.find(t=>t.franchise_id===row.dataset.franchiseId);
      const cards=summaryCards(team,byTeam.get(team.franchise_id)??[],labels);
      cards.forEach((content,i)=>{
        const cell=row.cells[i];
        const trigger=i===0?cell.querySelector('.comp-summary-team'):cell;
        const label=i===0?team.franchise_name:team.code+' '+table.tHead.rows[0].cells[i].textContent+' '+cell.textContent;
        bind(trigger,content,label);
      });
    }
  }
  return {hide,attach};
}
