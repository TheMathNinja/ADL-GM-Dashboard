'use strict';
const tool=document.body.dataset.tool, out=document.querySelector('#output'), filters=document.querySelector('#filters'), statusBox=document.querySelector('#status');
const params=new URLSearchParams(location.search);
function el(parent,tag,text,cls){
  const node=document.createElement(tag);
  if(text!=null)node.textContent=text;
  if(cls)node.className=cls;
  parent.append(node);
  return node;
}
function button(parent,name,action,cls){
  const b=el(parent,'button',name,cls);b.type='button';b.onclick=action;return b;
}
function fragment(parent,html){
  // Only locally built, escaped R markup, never HTML from a live provider.
  const tpl=document.createElement('template');
  tpl.innerHTML=html;
  for(const n of tpl.content.querySelectorAll('*')){
    if(!/^(DIV|P|SPAN|STRONG|SMALL|IMG|TABLE|THEAD|TBODY|TFOOT|TH|TD|TR|BR|H[234]|A|DETAILS|SUMMARY|UL|LI|B|EM)$/.test(n.tagName))throw Error(n.tagName);
    for(const a of [...n.attributes]){
      if(a.name.startsWith('on'))n.removeAttribute(a.name);
      if(['src','href'].includes(a.name)&&!a.value.startsWith('https://'))n.removeAttribute(a.name);
    }
    if(n.tagName==='IMG')n.onerror=()=>n.hidden=true;
  }
  parent.append(tpl.content);
}
async function json(path){
  const res=await fetch('../team-tools/'+path,{cache:'no-cache',signal:AbortSignal.timeout(12000)});
  if(!res.ok)throw Error();
  return res.json();
}
function warning(text){statusBox.dataset.state='review';statusBox.textContent=text;}
function chart(parent,v,t,d){
  const controls=el(parent,'div'), lines=el(parent,'div',null,'cap-history-lines');
  el(lines,'b','Show lines');
  const grid=el(lines,'div',null,'shiny-options-group'), graph=el(parent,'div',null,'cap-history-chart');
  let view=0;
  const colors={Franchise:'#235789',Conference:'#b7791f',ADL:'#098579'}, selected=new Set(['Franchise - Weekly']);
  ['Expenditures','Cap Space'].forEach((name,i)=>{
    const label=el(controls,'label'),r=el(label,'input');r.type='radio';r.name='view';r.checked=i===0;
    r.onchange=()=>{view=i;draw()};label.append(' '+name);
  });
  for(const kind of ['Weekly','Cumulative avg.'])for(const group in colors){
    const key=group+' - '+kind,label=el(grid,'label',null,'checkbox-inline'),c=el(label,'input');
    c.type='checkbox';c.checked=selected.has(key);label.append(group+' ('+(kind==='Weekly'?(group==='Franchise'?'Weekly Spend':'Weekly avg.'):kind)+')');
    c.onchange=()=>{if(c.checked)selected.add(key);else selected.delete(key);draw()};
  }
  function draw(){
    graph.replaceChildren();
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    graph.append(svg);svg.setAttribute('viewBox','0 0 520 344');svg.setAttribute('role','img');svg.setAttribute('aria-label',view?'Weekly cap space':'Weekly expenditures');
    function mark(tag,attrs,text){
      const n=document.createElementNS(svg.namespaceURI,tag);
      for(const [a,b] of Object.entries(attrs))n.setAttribute(a,b);
      if(text)n.textContent=text;svg.append(n);return n;
    }
    const h=v.history[view],limits=view?[0,d.leagueCap*.1]:[t.limit,t.limit-d.leagueCap*.1];
    const values=[...limits,...Array.from(selected,k=>h[k]).flat().filter(Number.isFinite)];
    const low=Math.floor(Math.min(...values)/5)*5-5,high=Math.ceil(Math.max(...values)/5)*5+5;
    const x=i=>52+i*28,y=n=>251-(n-low)/(high-low)*221;
    const txt=(a,b,s,color='#536374',anchor='middle')=>mark('text',{x:a,y:b,'text-anchor':anchor,'font-size':11,fill:color},s);
    mark('rect',{x:45,width:464,y:y(Math.max(...limits)),height:Math.abs(y(limits[0])-y(limits[1])),fill:'#94a3b8',opacity:.07});
    for(let n=low;n<=high;n+=Math.ceil((high-low)/35)*5){
      mark('line',{x1:45,x2:508,y1:y(n),y2:y(n),stroke:'#e9edf2'});txt(40,y(n)+4,String(n),'#536374','end');
    }
    for(let i=0;i<17;i++)txt(x(i),269,String(i+1));
    limits.forEach((n,i)=>{
      mark('line',{x1:45,x2:508,y1:y(n),y2:y(n),stroke:'#9ca3af','stroke-dasharray':'2 3'});
      txt(502,y(n)-5,(view?(i?'Max rollover: $'+n.toFixed(2)+'m space':'Franchise cap: $0 space'):(i?'Max rollover spending level':'Franchise salary cap')+': $'+n.toFixed(2)+'m'),'#6b7280','end');
    });
    for(const key of selected){
      const color=colors[key.split(' ')[0]];
      h[key].forEach((n,i,a)=>{
        if(!Number.isFinite(n))return;
        if(Number.isFinite(a[i-1]))mark('line',{x1:x(i-1),x2:x(i),y1:y(a[i-1]),y2:y(n),stroke:color,'stroke-width':2,'stroke-dasharray':key.includes('Cumulative')?'6 4':'none'});
        const dot=mark('circle',{cx:x(i),cy:y(n),r:3,fill:color});
        dot.append(mark('title',{},key+' · Week '+(i+1)+' · $'+n.toFixed(2)+'m'));
      });
    }
    txt(270,286,'Week','#344357');
    mark('text',{transform:'translate(11 142) rotate(-90)','text-anchor':'middle','font-size':10,'font-weight':700,fill:'#344357'},view?'Cap space ($m)':'Expenditures ($m)');
    const groups=Object.keys(colors).filter(g=>[...selected].some(k=>k.startsWith(g)));
    function legend(i,count,step,y,text,color,dash){
      const pos=260+(i-(count-1)/2)*step-step/2+8;
      mark('line',{x1:pos,x2:pos+24,y1:y,y2:y,stroke:color,'stroke-width':2,'stroke-dasharray':dash?'6 4':'none'});
      txt(pos+29,y+4,text,'#344357','start');
    }
    groups.forEach((g,i)=>legend(i,groups.length,115,307,g,colors[g],false));
    const kinds=['Weekly','Cumulative avg.'].filter(k=>[...selected].some(line=>line.endsWith(k)));
    kinds.forEach((k,i)=>legend(i,kinds.length,175,328,k+(k==='Weekly'?' (solid)':' (dashed)'),'#1f2937',k!=='Weekly'));
  }
  draw();
}
let scenarioData;
function cap(v,t,d){
  fragment(out,v.banner);
  const tabs=el(out,'div',null,'nav-tabs'),panels=[];
  function tab(label){
    const b=button(tabs,label,()=>panels.forEach(([key,p])=>{
      key.setAttribute('aria-selected',String(key===b));p.hidden=key!==b;
    }));
    b.setAttribute('role','tab');
    const pane=el(out,'section',null,'cap-tab-content');panels.push([b,pane]);return pane;
  }
  tabs.setAttribute('role','tablist');
  const current=tab(d.season+' Cap Manager'), next=tab((d.season+1)+' Cap Manager'),scenario=tab('Scenario Builder');
  const card=(p,name)=>{
    const c=el(p,'div',null,'card');if(name)el(c,'div',name,'card-header');
    return el(c,'div',null,'card-body');
  };
  fragment(el(card(current),'div',null,'cap-current-summary'),v.summary);
  const history=el(current,'div',null,'cap-history-comparison');
  el(history,'div','Weekly Ledger','card-header');
  const pane=()=>el(el(history,'div',null,'cap-history-pane'),'div',null,'cap-comparison-body');
  fragment(pane(),v.ledger);chart(pane(),v,t,d);
  const future=card(next,'Next-season cap and roster outlook');
  fragment(future,v.outlook);el(future,'h4','Next-season roster snapshot','cap-roster-heading');fragment(future,v.roster);
  const builder=el(card(scenario,'Build a Scenario'),'div',null,'cap-scenario-controls');
  const open=panels[2][0],display=open.onclick;
  open.onclick=async()=>{
    display();
    if(builder.dataset.loading)return;
    builder.dataset.loading='true';builder.textContent='Loading contracts…';
    try{
      scenarioData??=json('views/scenarios.json');
      const s=await scenarioData;
      if(s.scoreDate!==d.scoreDate||s.rosterDate!==d.rosterDate||s.season!==d.season)throw Error();
      capScenarios.mount(builder,future,s,d,t);
      builder.dataset.ready='true';
    }catch(e){
      scenarioData=null;delete builder.dataset.loading;
      builder.textContent='Contract snapshot unavailable or out of sync. Reopen Scenario Builder to retry.';
    }
  };
  const quick=el(scenario,'details',null,'card');
  el(quick,'summary','Quick spending estimate (independent of queued moves)','card-header');
  const controls=el(quick,'div',null,'cap-scenario-controls card-body');
  const editor=el(controls,'div',null,'cap-move-editor'),queue=el(controls,'div',null,'cap-move-queue');
  const delta=el(el(editor,'label','Hypothetical weekly spending change ($M)','form-group'),'input');
  delta.type='number';delta.step='0.01';delta.value='0';
  el(editor,'p','Applies to the remaining '+t.projection.remaining+' weeks. This preview does not change your roster.');
  el(queue,'h4','Roster Scenario');
  const metrics=el(queue,'div',null,'cap-metrics');
  function project(){
    metrics.replaceChildren();
    const n=t.projection.remaining, amount=t.spend.spending+delta.valueAsNumber;
    if(!delta.validity.valid||!Number.isFinite(amount)||amount<0)return el(metrics,'p','Enter a valid amount in $0.01m increments.');
    const cents=a=>Math.round(a*100);
    const total=t.finals.slice(0,t.projection.weeks).reduce((a,b)=>a+cents(b),0)+n*cents(amount);
    const avg=Math.round(total/17)/100,roll=Math.min(cents(t.limit)-cents(avg),Math.round(d.leagueCap*10))/100;
    for(const [key,val] of [['Weekly spend',amount],['Projected average',avg],['Projected rollover',roll]]){
      const cell=el(metrics,'div',null,'cap-metric');el(cell,'span',key);el(cell,'strong','$'+val.toFixed(2)+'M');
    }
  }
  delta.oninput=project;button(editor,'Clear Scenario',()=>{delta.value='0';project()});project();
  const roster=card(scenario,'Roster'),table=el(el(roster,'div',null,'cap-roster-scroll'),'table',null,'cap-roster-table');
  const heading=el(el(table,'thead'),'tr');
  for(const label of ['Player','Status','Salary','Years','Counts'])el(heading,'th',label);
  const body=el(table,'tbody');
  for(const r of t.roster){
    const row=el(body,'tr');
    for(const value of [r.player,r.roster_status,'$'+r.prev_salary.toFixed(2)+'m',r.prev_years,r.paid?'Yes':'No'])el(row,'td',value);
  }
  // A synthetic click would dismiss a dashboard menu opened while data loaded.
  panels[0][0].onclick();
}
// Read the same published JSON as war_order() in R/war_room.R. Never execute the report.
async function draftForecast(){
  const res=await fetch('../playoff-picture/index.html',{cache:'no-cache',signal:AbortSignal.timeout(6000)});
  if(!res.ok)throw Error();
  const html=await res.text();
  const season=html.match(/<title>ADL (\d{4}) Playoff Picture<\/title>/)?.[1];
  const payload=html.match(/const draft=(\{[\s\S]*?\});const /)?.[1];
  return {season:Number(season),draft:JSON.parse(payload)};
}
function finalDraftOrder(forecast,d,conference){
  if(forecast?.season!==d.season||d.comp.award_year!==d.season+1)return null;
  const rows=forecast.draft?.[conference];
  const teams=d.comp.teams.filter(t=>t.conference===conference);
  if(!Array.isArray(rows)||rows.length!==16||new Set(rows.map(r=>r?.franchise_id)).size!==16)return null;
  const order=new Map();
  for(const row of rows){
    const team=teams.find(t=>t.franchise_id===row?.franchise_id);
    if(!team)return null;
    const p=row.postseason;
    if(!p)continue; // Regular-season projections cannot award a pick.
    if(p.franchise_id!==team.franchise_id||!Number.isInteger(p.currentPick)||
       p.currentPick<1||p.currentPick>16||order.has(p.currentPick))return null;
    order.set(p.currentPick,p.final===true?team:null);
  }
  return order;
}
function compPlayers(d){
  // Both roster and free-agent labels end with the NFL team and position.
  const suffix=name=>name?.match(/ [A-Z]{2,3} [A-Z]{1,3}$/)?.[0];
  const labels=new Map(d.quotes.map(q=>[q.id,suffix(q.name)]));
  const events=[...d.comp.events,...d.comp.below_threshold_events].filter(e=>e.cfa_event!=='RE-SIGNED');
  return async team=>{
    const ledger=events.filter(e=>e.franchise_id===team.franchise_id);
    const board=d.comp.conferences[team.conference];
    if([...ledger,...board.picks].some(r=>r.player_id&&!labels.get(r.player_id))){
      scenarioData??=json('views/scenarios.json').catch(()=>null);
      const pool=await scenarioData;
      if(pool?.season===d.season&&pool.rosterDate===d.rosterDate){
        for(const p of pool.agents??[]){
          if(!labels.get(p.player_id))labels.set(p.player_id,suffix(p.player));
        }
      }
    }
    return {board,ledger,labels};
  };
}
function applyCompPlayerLabels({board,ledger,labels}){
  // Older exports lack player IDs. Only use an unambiguous name on the same
  // team's side of the ledger for those snapshots.
  const key=name=>name.toLowerCase().replace(/[^a-z0-9]/g,'');
  for(const [side,event] of [['lost','LOST'],['won','GAINED']]){
    const ids=new Map();
    for(const e of ledger.filter(e=>e.cfa_event===event)){
      const name=key(e.player_name.split(', ').reverse().join(' ').replace(/ (jr|sr|ii|iii|iv)\.?$/i,''));
      ids.set(name,ids.has(name)&&ids.get(name)!==e.player_id?null:e.player_id);
    }
    for(const node of out.querySelectorAll('.comp-'+side+'-cell .comp-person-copy strong')){
      const id=node.closest('.comp-ledger-player').dataset.playerId??ids.get(key(node.textContent));
      const suffix=labels.get(id);
      if(suffix)node.append(suffix);
    }
  }
  // Salary ties can change the order across franchises. Within a franchise
  // the raw and displayed player picks share the same round and salary order.
  const remaining=board.picks.filter(p=>p.pick_source==='NET');
  out.querySelectorAll('.comp-board-table tbody tr').forEach((row,i)=>{
    const award=board.display[i];
    const index=remaining.findIndex(p=>p.franchise_name===award.Team&&award.Pick.startsWith(p.comp_round+'.'));
    if(index<0)return;
    const [pick]=remaining.splice(index,1);
    row.dataset.playerId=pick.player_id;
    const suffix=labels.get(pick.player_id);
    if(suffix)row.cells[2].textContent=award.Player+suffix;
  });
}
function compLogo(parent,comp,team){
  const logo=comp.brands.find(b=>b.franchise_name===team.franchise_name)?.team_logo_espn;
  if(!logo?.startsWith('https://'))return;
  const img=el(parent,'img');
  img.alt='';img.loading='lazy';img.onerror=()=>img.hidden=true;img.src=logo;
}
function applyDraftOrder(d,selected,forecast){
  const conf=selected.conference,board=d.comp.conferences[conf];
  const counts=new Map();
  function award(id,source){
    const tally=counts.get(id)??{picks:0,bonus:0};
    tally.picks++;
    if(source==='BONUS'||source==='FILLER')tally.bonus++;
    counts.set(id,tally);
  }
  for(const pick of board.picks){
    if(pick.pick_source!=='FILLER')award(pick.franchise_id,pick.pick_source);
  }
  const fillers=board.picks.filter(p=>p.pick_source==='FILLER').length;
  if(!fillers)return counts;
  const order=finalDraftOrder(forecast,d,conf);
  // The last fifth-round slots follow conference order, after all CFA and bonus awards.
  const rows=[...out.querySelectorAll('.comp-board-table tbody tr')].slice(-fillers);
  rows.forEach((row,i)=>{
    const slot=i+1,team=order?.get(slot);
    const cell=row.querySelector('.comp-board-team');
    cell.replaceChildren();
    if(team)compLogo(cell,d.comp,team);
    el(cell,'span',team?.franchise_name??'Pending');
    row.cells[2].textContent=conf+' draft order #'+slot;
    row.classList.toggle('is-selected-team',team?.franchise_id===selected.franchise_id);
    if(team)award(team.franchise_id,'FILLER');
  });
  return counts;
}
function conferenceSummary(comp,teams,selected,counts){
  const conf=selected.conference;
  const board=out.querySelector('.comp-pick-board');
  const pair=document.createElement('div');
  pair.className='comp-conference-boards';
  board.before(pair);
  const switcher=el(pair,'div',null,'comp-board-switch');
  switcher.setAttribute('role','group');
  switcher.setAttribute('aria-label','Conference tables');
  pair.append(board);
  const summary=el(pair,'section',null,'comp-ledger comp-conference-summary comp-board-'+conf.toLowerCase());
  function show(view){
    out.dataset.boardView=pair.dataset.view=view;
    picksButton.setAttribute('aria-pressed',String(view==='picks'));
    summaryButton.setAttribute('aria-pressed',String(view==='summary'));
  }
  const picksButton=button(switcher,'Projected picks',()=>show('picks'));
  const summaryButton=button(switcher,'Team summary',()=>show('summary'));
  show(out.dataset.boardView??'picks');

  const title=conf+' CFA Summary by Team';
  el(el(summary,'div',null,'comp-section-head'),'h3',title);
  const table=el(el(summary,'div',null,'comp-summary-scroll'),'table');
  table.setAttribute('aria-label',title);
  const header=el(el(table,'thead'),'tr');
  for(const name of ['Team','Lost','Gained','Net CFAs','Bonus Pick','Net Picks','Net Salary'])el(header,'th',name).scope='col';
  const body=el(table,'tbody');
  // Start with all franchises. Teams without qualifying events have no team_net row.
  const totals=new Map(comp.cancel.team_net.map(r=>[r.franchise_id,r]));
  const rows=teams.filter(t=>t.conference===conf).map(team=>{
    const r=totals.get(team.franchise_id);
    const lost=r?.n_lost??0,gained=r?.n_gained??0;
    const salary=Math.round(((r?.salary_lost_total??0)-(r?.salary_gained_total??0))*100);
    const {bonus=0,picks=0}=counts.get(team.franchise_id)??{};
    return {team,lost,gained,net:lost-gained,bonus,picks,salary};
  });
  rows.sort((a,b)=>b.picks-a.picks||b.net-a.net||b.salary-a.salary||a.team.code.localeCompare(b.team.code));
  for(const {team,lost,gained,net,bonus,picks,salary} of rows){
    const row=el(body,'tr');
    if(team.franchise_id===selected.franchise_id)row.setAttribute('aria-current','true');
    const cell=el(row,'th');
    cell.scope='row';
    const identity=el(cell,'div',null,'comp-summary-team');
    compLogo(identity,comp,team);
    el(identity,'abbr',team.code).title=team.franchise_name;
    for(const n of [lost,gained,net,bonus])el(row,'td',n);
    el(el(row,'td'),'span',picks,picks?'comp-pick-count':'');
    el(row,'td',(salary<0?'−':'')+'$'+(Math.abs(salary)/100).toFixed(2)+'m');
  }
  el(summary,'p','Net CFAs and salary are losses minus gains. Bonus picks include net salary awards and finalized draft-order picks. Net picks include all awards.','comp-board-note');
}
async function start(){
  const comp=tool==='comp';
  const forecast=comp?draftForecast().catch(()=>null):null;
  const d=await json('board.json');
  const players=comp?compPlayers(d):null;
  const teams=d.comp.teams.map(t=>({...t,code:d.comp.brands.find(b=>b.franchise_name===t.franchise_name).franchise})).sort((a,b)=>a.code.localeCompare(b.code));
  if(new Set(teams.map(t=>t.code)).size!==32)throw Error();
  const details=comp?window.createCompPickDetails?.(d,teams,json):null;
  const initial=teams.find(t=>[t.code,t.franchise_id].includes(params.get('team')));
  let conf=initial?.conference||(params.get('conference')==='AFC'?'AFC':'NFC'),version=0,download;
  if(comp){
    const radios=el(el(filters,'div',null,'gm-conference-toggle'),'div',null,'shiny-options-group');
    for(const name of ['NFC','AFC']){
      const label=el(radios,'label',null,'radio-inline'),r=el(label,'input');
      r.type='radio';r.name='conference';r.value=name;r.checked=name===conf;el(label,'span',name);
      r.onchange=()=>{conf=name;options();draw()};
    }
  }
  const bar=el(filters,'div',null,comp?'comp-toolbar':'cap-team-controls');
  const select=el(el(bar,'label',comp?'':'ADL Franchise','form-group shiny-input-container'),'select');
  select.setAttribute('aria-label',comp?'Team':'ADL Franchise');
  if(comp)download=button(bar,'↓  Download team events',()=>{});
  else{
    window.rosterRefresh(button(bar,'Refresh ADL Rosters',null,'btn-primary'),d,()=>({team:select.value}));
    el(el(bar,'p',null,'cap-source'),'strong','Last Updated: '+new Date(d.rosterDate.replace(' ','T')+'Z').toLocaleString('en-US',{timeZone:'America/New_York',month:'short',day:'numeric',year:'numeric',hour:'2-digit',minute:'2-digit'})+' ET');
  }
  function options(){
    select.replaceChildren();
    for(const t of teams.filter(t=>!comp||t.conference===conf))el(select,'option',comp?t.franchise_name:t.code).value=comp?t.franchise_id:t.code;
  }
  async function draw(){
    const ticket=++version;
    details?.hide();
    out.replaceChildren();statusBox.textContent='Loading published data…';
    if(download)download.disabled=true;
    try{
      const t=teams.find(t=>(comp?t.franchise_id:t.code)===select.value);
      if(!/^[A-Z]{2,3}$/.test(t.code))throw Error();
      const [v,order,labels]=await Promise.all([json('views/'+t.code+'.json'),forecast,players?.(t)]);
      if(ticket!==version)return;
      if(v.code!==t.code||(comp?v.built!==d.comp.built_at:v.rosterDate!==d.rosterDate))throw Error();
      if(comp){
        fragment(out,v.comp);
        applyCompPlayerLabels(labels);
        const counts=applyDraftOrder(d,t,order);
        for(const total of out.querySelectorAll('.comp-total strong, .comp-summary-picks strong')){
          total.textContent=counts.get(t.franchise_id)?.picks??0;
        }
        conferenceSummary(d.comp,teams,t,counts);
        details?.attach(t.conference);
        download.onclick=()=>{
          const a=document.createElement('a');
          a.href=URL.createObjectURL(new Blob([v.events],{type:'text/csv'}));a.download='comp-picks-'+t.franchise_id+'.csv';a.click();
          setTimeout(()=>URL.revokeObjectURL(a.href),1000);
        };
        download.disabled=false;
      }else cap(v,d.teams.find(r=>r.id===t.code),d);
      out.dataset.team=t.code;statusBox.textContent='';delete statusBox.dataset.state;
      const stamp=Date.parse((comp?v.built:v.rosterDate+' UTC').replace(' ','T').replace(' UTC','Z'));
      if(!Number.isFinite(stamp)||Date.now()-stamp>86400000)warning('Check freshness before relying on this snapshot.');
    }catch(e){
      if(ticket===version){out.replaceChildren();warning('Published team data unavailable or out of sync. Reload to retry.');}
    }
  }
  options();if(initial)select.value=comp?initial.franchise_id:initial.code;
  select.onchange=draw;await draw();
}
start().catch(()=>warning('Published data unavailable. Reload to retry.'));
