'use strict';
let bank;
async function loadExt(d){
 const bytes=Uint8Array.from(atob(d.extDisplay),c=>c.charCodeAt(0));
 bank=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate'))).json();
 bank.week=d.week;
 if(bank.views.length!==d.quotes.length)throw Error('Incomplete EXT display');
}
function rankContent(p){
 if(!p.metric){
  // Keep only the requested extra rank, as in the original salary hover.
  const {max,html}=(Number(p.week)===0&&bank.detail?bank.detail.offseason:bank.salary)[p.position],wrap=document.createElement('template');
  wrap.innerHTML=html;
  const table=wrap.content.querySelector('template').content;
  let last=2*Math.floor((max+2)/2)-2;
  for(const cell of table.querySelectorAll('[data-salary-pr],[data-salary-epv]')){
   const rank=Number(cell.dataset.salaryPr||cell.dataset.salaryEpv);
   if(rank===Number(p.rank)||Number.isInteger(rank)&&rank<=(max+2)/2){
    if(cell.dataset.salaryComponents)last=Math.max(last,...cell.dataset.salaryComponents.split(',').map(Number));
   }else cell.remove();
  }
  for(const row of table.querySelectorAll('[data-component-rank]'))if(Number(row.dataset.componentRank)>Math.max(max,last))row.remove();
  return wrap.innerHTML;
 }
 const wrap=document.createElement('template'),box=wrap.content;
 const avg=p.metric==='avg',current=Number(p.year)===Number(publishedSeason);
 add(box,'div',p.year+' '+p.position+(avg?' PPG':' Total points')+' Rankings','rank-popover-title');
 if(p.note)add(box,'div',p.note,'rank-popover-note');
 const pool=current&&bank.detail?bank.detail.pools[Number(p.week)-1]:null;
 let rows=bank.points[[p.year,p.position,p.metric].join(' ')]||[];
 if(current&&bank.detail||!rows.length&&bank.detail){
  const all=current?pool?.rows:bank.detail.priorPools[p.year];
  rows=(all||[]).filter(r=>r.pos===p.position).map(r=>({...r,value:r[p.metric],excluded:avg&&r.gp<(pool?.min??8)}))
   .sort((a,b)=>Number(b.value)-Number(a.value)||a.label.localeCompare(b.label));
 }
 if(avg)add(box,'div',!current?'Ranked pool: 8+ games. Gray players are excluded.':rows.length?
  'PPG comparison pool: '+(pool?.min??bank.min)+'+ Active games (maximum NFL games through Week '+p.week+' = '+(pool?.max??bank.max)+')':'PPG comparison pool unavailable.','rank-popover-note');
 if(!rows.length)add(box,'p','No scores available for this week.');
 else{
  const table=add(add(box,'div',null,'rank-popover-scroll'),'table'),head=add(add(table,'thead'),'tr');
  for(const name of ['Rank','Player','GP',avg?'PPG':'Points'])add(head,'th',name);
  const body=add(table,'tbody');
  for(const r of rows){
   const selected=String(r.player_id)===p.player;
   const tr=add(body,'tr',null,[r.excluded?'rank-excluded':'',selected?'rank-selected':''].join(' '));
   let rank=(avg?r.pr_avg:r.pr_total)??'--';
   if(r.excluded)rank=current&&selected&&rank!=='--'?'('+rank+')':'--';
   for(const value of [rank,r.label,r.gp,r.value])add(tr,'td',value);
  }
 }
 return '<template>'+wrap.innerHTML+'</template>';
}
// Reuse exported R ranks and salary curves. No requests or writes on slider movement.
function rankInputs(q,w,season){
 const detail=bank.detail;
 if(!detail.byPlayer){
  detail.byPlayer=new Map();
  for(const row of detail.history){
   const id=String(row.player_id);
   if(!detail.byPlayer.has(id))detail.byPlayer.set(id,[]);
   const recent=detail.byPlayer.get(id);
   if(recent.length<2)recent.push(row);
  }
  detail.byWeek=detail.pools.map(pool=>new Map(pool.rows.map(r=>[String(r.player_id),r])));
 }
 const current=detail.byWeek[w-1]?.get(q.id);
 const prior=detail.byPlayer.get(q.id)||[];
 const now={gp:0,pos:q.name.split(' ').at(-1),...current,season};
 const list=[now,...(now.robust_pr?[now,...prior]:prior)].slice(0,3);
 const salary=w?bank.salary:detail.offseason;
 const rows=list.map(r=>{
  const floor=bank.floors[r.pos].rank;
  const n=Math.min(r.pr_final??floor,floor);
  return {...r,n,epv:salary[r.pos].values[n]};
 });
 return {rows,salary,robust:rows.length>1,best:Math.max(...rows.map(row=>row.epv))};
}
function hypotheticalRates(salary,years,w,best){
 function round(n){
  const x=n*100,a=Math.floor(x);
  return (a+Number(x-a>=.5-2*Number.EPSILON*Math.max(1,x)))/100;
 }
 function annuity(n){let sum=0;for(let i=0;i<n;i++)sum+=1.1**i;return sum}
 const base=Math.max(best,.75*salary),f=w/17;
 return Array.from({length:6-years},(_,i)=>{
  const y=i+1,e=Math.max(2.01,round(base*(1.15-.05*y)));
  const amount=salary*annuity(years)-salary*f+e*1.1**years*annuity(y);
  return [y,Math.max(2.01,round(amount/(annuity(years+y)-f))),e,round(base)];
 });
}
function showInputs(zone,q,w,d,info){
 const panel=add(zone,'div',null,'pr-summary-row');
 const used=info.rows[1]?.season===d.season&&info.rows[1].epv===info.best?1:info.rows.findIndex(r=>r.epv===info.best);
 function trigger(parent,label,attrs,desc){
  const b=add(add(parent,'span',null,'rank-popover-host'),'button',label,'rank-popover-trigger');
  b.type='button';Object.assign(b.dataset,attrs);
  b.setAttribute('aria-haspopup','dialog');b.setAttribute('aria-expanded','false');b.setAttribute('aria-label',desc);
 }
 const report=add(zone.querySelector('.eligibility-wrap'),'div',null,'robust-season-report');
 for(let year=d.season;year>d.season-4;year--){
  const row=year===d.season?info.rows[0]:bank.detail.priorPools[year]?.find(r=>String(r.player_id)===q.id);
  const el=add(report,'div',null,'robust-season-row'+(info.rows.some(r=>r.season===year)?'':' not-used'));
  add(el,'span',year+':','robust-season-year');
  if(!row){add(el,'span','--');continue}
  add(el,'span',(row.gp||0)+' games','robust-season-gp');
  const state=add(el,'span',null,'robust-season-state'),yes=row.robust_pr,cls=yes?' robust':' not-robust';
  add(state,'span',yes?'Robust':'Not Robust','robust-season-status'+cls);
  add(state,'span',yes?'✓':'×','robust-season-icon'+cls);
  const ranks=add(el,'span',null,'robust-season-ranks'+cls);
  for(const [title,metric,n] of [['Tot','total',row.pr_total],['Avg','avg',row.pr_avg]]){
   if(n==null)add(ranks,'span',title+': --');
   else trigger(ranks,title+': '+row.pos+n,{pointsPosition:row.pos,pointsPlayer:q.id,pointsWeek:w,pointsYear:year,pointsMetric:metric},'Show '+year+' '+row.pos+' '+metric+' ranks');
  }
 }
 ['Current Pos Rank','Recent Robust Pos Rank','Previous Robust Pos Rank'].forEach((name,i)=>{
  const row=info.rows[i],p=row?.pos;
  const block=add(panel,'div',null,'pr-summary-section'),title=add(block,'div',null,'pr-summary-title');
  add(title,'span',name,'pr-summary-label');add(title,'span',row?.season??'--','pr-summary-year');
  if(!i)add(title,'span',w&&w<=d.officialWeek?'(official*)':'(unofficial*)','pr-summary-year-badge');
  const ranks=add(block,'div',null,'pr-summary-ranks');
  for(const [label,n,metric] of [['Tot',row?.pr_total,'total'],['Avg',row?.pr_avg,'avg'],['EPV',row?.n,row?.pr_avg===row?.pr_final?'avg':'total']]){
   const cell=add(ranks,'span'),final=label==='EPV';
   add(cell,'span',label,'pr-summary-rank-label');
   const price=add(cell,'span',null,(final?'pr-summary-epv-value':'pr-summary-rank-value')+(i===used&&(final||n===row?.pr_final&&n!=null)?' used':''));
   const note=add(cell,'span',null,'pr-summary-note');
   const value=n==null?null:info.salary[p].values[n];
   if(value==null)price.textContent='--';
   else trigger(price,'$'+value.toFixed(2)+'m',{salaryPosition:p,salaryWeek:w,salaryPr:n},'Show salary calculation for '+p+n);
   if(n==null)note.textContent='--';
   else if(final&&row.pr_final!==n)note.textContent=p+n+' (Starter Floor)';
   else trigger(note,p+n,{pointsPosition:p,pointsPlayer:q.id,pointsWeek:w,pointsYear:row.season,pointsMetric:metric},'Show '+row.season+' '+p+' '+metric+' ranks');
  }
  if(!i)add(block,'div',!w?'* No current-season games completed':w<=d.officialWeek?'* Scores through Week '+w+' are official':'* Week '+w+' scores are preliminary/unofficial','pr-summary-helper');
 });
}

let publishedSeason;
// Match each conference's copy independently. Preserve the immutable board indexes
// used for the rank, eligibility and fifth-year-option banks.
function refreshedQuotes(d,source,data){
 if(data.league!=='ADL'||data.season!==d.season||data.teams.length!==32||
    !Number.isFinite(Date.parse(data.checkedAt))||Math.abs(Date.now()-Date.parse(data.checkedAt))>180000)throw Error('Invalid feed');
 const clubs=new Map(d.comp.teams.map(t=>[t.franchise_id,{conference:t.conference,
  team:d.comp.brands.find(b=>b.franchise_name===t.franchise_name)?.franchise}]));
 const indexes=new Map(source.map((q,i)=>[q.conference+'-'+q.id,i]));
 const used=new Set(),seen=new Set(),quotes=source.slice();
 for(const team of data.teams){
  const club=clubs.get(team.id);
  if(!club?.team||seen.has(team.id)||!team.players.length)throw Error('Incomplete team');
  seen.add(team.id);
  for(const p of team.players){
   const i=indexes.get(club.conference+'-'+p.id),q=source[i];
   if(!q||used.has(i)||!(p.salary>=0&&Number.isFinite(p.salary))||!Number.isInteger(p.years)||p.years<1||p.years>6)throw Error('Contract requires new publication');
   used.add(i);
   if(!q.free&&q.salary===p.salary&&q.years===p.years&&q.contract===p.contract){
    quotes[i]={...q,team:club.team};continue;
   }
   // Never carry over stale option, draft, tag or cooldown assumptions.
   const match=/^(20\d\d) (UFA|iEXT|oEXT|mEXT|B\/R)$/.exec(p.contract);
   if(!match)throw Error('Special contract requires publication');
   const reasons=[];
   if(p.years>=2)reasons.push('2+ current contract years');
   if(+match[1]===d.season&&match[2]!=='UFA')reasons.push('Signed '+p.contract+'; next eligible EXT is '+(d.season+1)+' '+(match[2]==='iEXT'?'iEXT':'oEXT'));
   if(!rankInputs(q,d.week,d.season).robust)reasons.push('no Robust PRs');
   quotes[i]={...q,...p,team:club.team,free:false,repriced:true,option:null,
    note:reasons.length?'Ineligible: '+reasons.join('; '):'Likely EXT eligible'};
  }
 }
 for(let i=0;i<source.length;i++){
  const q=source[i];
  if(!q.free&&!used.has(i)){

   quotes[i]={...q,free:true,team:'Free Agents',option:null,identity:bank.views[i].identity,
    note:rankInputs(q,d.week,d.season).robust?'Likely EXT eligible':'Ineligible: no Robust PRs'};
  }
 }
 return quotes;
}

function extension(d){
 publishedSeason=d.season;
 if(bank.detail)d={...d,quotes:d.quotes.concat(bank.detail.agents)};
 const start=d.quotes.find(q=>q.id===params.get('player_id')&&(!params.has('conference')||q.conference===params.get('conference')));
 const group=add(add(filters,'div',null,'gm-conference-toggle'),'div',null,'shiny-options-group');
 const team=control('Franchise',[]),search=control('Search player'),player=control('Player',[]);
 const switcher=add(filters.parentElement,'div',null,'ext-mobile-mode');
 filters.before(switcher);
 const fold=add(filters.parentElement,'button',null,'ext-fold');
 fold.type='button';
 fold.setAttribute('aria-controls',filters.id);
 function collapse(collapsed){
  fold.parentElement.classList.toggle('ext-collapsed',collapsed);
  fold.setAttribute('aria-expanded',String(!collapsed));
  fold.setAttribute('aria-label',collapsed?'Show calculator inputs':'Hide calculator inputs');
 }
 fold.onclick=()=>collapse(fold.getAttribute('aria-expanded')==='true');
 collapse(false);
 for(const [panel,label] of [[filters,'Inputs'],[out,'Results']]){
  const button=add(switcher,'button',label);
  button.type='button';button.setAttribute('aria-controls',panel.id);
  button.setAttribute('aria-pressed',String(panel===filters));
  button.onclick=()=>{
   for(const tab of switcher.children)tab.setAttribute('aria-pressed',String(tab===button));
   switcher.parentElement.classList.toggle('show-results',panel===out);
   switcher.parentElement.scrollIntoView({block:'start'});
  };
 }
 const fee=control('Hypothetical current salary ($m)');
 fee.inputMode='decimal';fee.autocomplete='off';
 const term=control('Hypothetical current contract years');
 term.type='range';term.min=1;term.max=6;term.step=1;
 const termTrack=add(term.parentElement,'span',null,'ext-track');
 termTrack.append(term);
 const termValue=add(termTrack,'output',1,'ext-bubble');
 const week=add(filters,'div',null,'ext-week-slider');
 const years=control('Years to add');years.type='range';years.value=1;
 const yearBox=years.parentElement;
 yearBox.className='ext-years-slider';
 const count=add(yearBox,'span','','slider-helper');
 const yearTrack=add(yearBox,'span',null,'ext-track');
 yearTrack.append(years);
 const thumb=add(yearTrack,'span',null,'ext-bubble');
 const ticks=add(yearBox,'span',null,'slider-grid years-grid');
 function position(n,min,max){return (n-min)*100/Math.max(1,max-min)+'%'}
 let selectedWeek=d.week;
 function calendar(q){
  week.replaceChildren();
  const cal=d.extCalendar,team=q.name.split(' ').at(-2);
  const clock=new Date(),tz='America/New_York';
  const date=clock.toLocaleDateString('sv-SE',{timeZone:tz});
  const days=(Date.parse(date)-Date.parse(cal?.firstThursday))/86400000;
  const now=Math.min(18,Math.max(0,1+Math.floor((days+2)/7)));
  if(Number.isFinite(now))add(week,'div','Current NFL Week = '+now,'slider-helper current-week-helper');
  add(week,'b','Extension week');
  add(week,'div','Current EXT Week = '+d.week,'slider-helper current-week-helper');
  add(week,'div','Latest completed NFL week','slider-helper completed-week-helper');
  const next=d.week+1,kickoff=cal?.kickoffs?.[team+'-'+next];
  if(cal?.byes?.[team]===next)add(week,'div',team+' Week '+next+': Bye','slider-helper next-kickoff-helper');
  else if(kickoff)add(week,'div',team+' Week '+next+' begins at '+kickoff,'slider-helper next-kickoff-helper');
  const status=add(week,'div',null,'score-publication-helper');
  const preliminary=d.officialWeek<d.week;
  add(status,'span',null,'score-publication-dot '+(preliminary?'unofficial':'official'));
  add(status,preliminary?'strong':'span','Week '+d.week+(preliminary?' scores are UNOFFICIAL · Estimated prices':' scores are official'));
  const pending=add(week,'div',null,'slider-helper');
  pending.role='status';pending.style.color='#8a5a00';
  function checkDate(){
   const instant=new Date(),today=instant.toLocaleDateString('sv-SE',{timeZone:tz});
   const hour=Number(instant.toLocaleString('en-GB',{timeZone:tz,hour:'2-digit',hourCycle:'h23'}));
   const elapsed=(Date.parse(today)-Date.parse(cal?.firstThursday))/86400000;
   const expected=Math.min(16,Math.floor((elapsed+2)/7));
   const final=Math.min(16,Math.floor((elapsed-(hour<4?1:0))/7));
   pending.textContent=expected>d.week?'Week '+expected+' rank update pending. Showing Week '+d.week+'.':
    final>d.officialWeek?'Official Week '+final+' update pending. Published status unchanged.':'';
   pending.hidden=!pending.textContent;
  }
  clearInterval(calendar.timer);checkDate();calendar.timer=setInterval(checkDate,60000);
  add(week,'div','Unofficial ranks published Tues 1 a.m. ET','slider-helper rank-availability-helper');
  add(week,'div','Official ranks published Thurs 5 a.m. ET','slider-helper rank-availability-helper');
  const track=add(week,'div',null,'ext-track');
  const input=add(track,'input');
  input.type='range';input.min=0;input.max=d.week;input.step=1;
  input.setAttribute('aria-label','Extension week');
  input.disabled=(!q.free&&!bank.weeks?.[player.value])||!d.week;
  if(input.disabled)selectedWeek=d.week;
  input.value=selectedWeek;
  const bubble=add(track,'span',selectedWeek,'ext-bubble');
  const label=add(week,'div','','slider-helper');
  label.setAttribute('aria-live','polite');
  function showWeek(){
   const pct=position(selectedWeek,0,16);
   track.style.setProperty('--point',pct);
   input.style.width='calc('+position(d.week,0,16)+' + 22px)';
   bubble.textContent=selectedWeek;
   label.textContent=selectedWeek===d.week?'':(selectedWeek?'Week '+selectedWeek:'Offseason')+' estimate · Current contract';
  }
  input.oninput=()=>{selectedWeek=Number(input.value);showWeek();draw()};
  showWeek();
  const grid=add(week,'div',null,'slider-grid week-grid');
  const bye=cal?.byes?.[team];
  let needed=Math.max(0,8-(cal?.gp?.[q.id]??0));
  for(let n=0;n<=16;n++){
   const tick=add(grid,'span',n,'slider-tick week-'+(n<d.week?'past':n===d.week?'current':'future'));
   tick.style.left=position(n,0,16);
   if(n<=d.week&&!input.disabled){tick.style.cursor='pointer';tick.onclick=()=>{input.value=n;input.oninput()}}
   const line=add(tick,'span',null,'slider-marker-line');
   if(n===bye)add(line,'span','B','slider-marker bye');
   if(n>d.week&&n!==bye&&needed>0)needed--;
   if(cal&&n>=d.week&&needed===0){add(line,'span','R','slider-marker robust');needed=-1}
  }
  if(cal)add(week,'div','B = bye week\nR = earliest possible Robust season','slider-legend');
 }
 const option=control("Simulate exercising player's 5YO");
 option.type='checkbox';option.parentElement.className='fifth-year-sim fifth-year-sim-row';
 const refresh=add(filters,'button','Refresh ADL Rosters');
 refresh.type='button';
 const original=d.quotes;
 let nextRead=0;
 refresh.onclick=async()=>{
  if(Date.now()<nextRead||refresh.disabled)return;
  nextRead=Date.now()+60000;
  refresh.disabled=true;refresh.textContent='Checking MFL…';
  try{
   const res=await fetch('https://mfl-live-refresh.fili-mikey.chatgpt.site/ext-rosters',
    {credentials:'omit',redirect:'error',signal:AbortSignal.timeout(16000)});
   if(!res.ok)throw Error('Read unavailable');
   const data=await res.json();
   const quotes=refreshedQuotes(d,original,data);
   const i=player.value,y=years.value,opt=option.checked,old=d.quotes[i],q=quotes[i];
   const salary=fee.value,length=term.value;
   d.quotes=quotes;
   for(const item of ordered)item.q=quotes[item.i];
   if(team.value&&team.value!=='both'&&q)team.value=q.team;
   filter();
   if(q){
    player.value=i;reset();
    if(q.free&&old.free){fee.value=salary;term.value=length}
    if(q.option)option.checked=opt;
    years.value=y;draw();
   }
   notice.dataset.state='live';
   notice.textContent='MFL rosters checked '+new Date(data.checkedAt).toLocaleString('en-US',{timeZone:'America/New_York',timeZoneName:'short'})+
    ' · '+(d.officialWeek<d.week?'Unofficial':'Official')+' ranks through Week '+d.week+' · This session only';
  }catch{
   notice.dataset.state='review';
   notice.textContent='Could not verify fresh MFL contracts. The previous roster remains in use. Try again in a minute.';
  }finally{
   refresh.textContent='Refresh available in 1 min';
   setTimeout(()=>{refresh.disabled=false;refresh.textContent='Refresh ADL Rosters'},Math.max(0,nextRead-Date.now()));
  }
 };
 const shared=add(filters,'button');
 window.rosterRefresh(shared,d,()=>({player_id:d.quotes[player.value]?.id,conference:d.quotes[player.value]?.conference}));
 shared.textContent='Check shared publication';
 filters.append(notice);
 function teams(conf){
  team.replaceChildren();add(team,'option','All teams').value='';
  for(const id of [...new Set(d.quotes.filter(q=>!q.free&&(!conf||q.conference===conf)).map(q=>q.team))].sort())add(team,'option',id).value=id;
  if(conf&&team.options.length>1)team.selectedIndex=1;
  if(bank.detail)add(team,'option','Free Agents').value='Free Agents';
  add(team,'option','Both conferences').value='both';
  search.value='';filter(conf);
 }
 let conference='';
 for(const c of ['NFC','AFC']){
  const label=add(group,'label',null,'radio-inline'),radio=add(label,'input');
  radio.type='radio';radio.value=c;radio.name='conference';radio.checked=false;
  add(label,'span',c);radio.onchange=()=>{conference=c;teams(conference)};
 }
 // Keep the board index as the identity. The same NFL player can appear in both conferences.
 const positions=['QB','RB','WR','TE','PK','PN','DT','DE','LB','CB','S'];
 const ordered=d.quotes.map((q,i)=>({q,i,pos:positions.indexOf(q.name.split(' ').at(-1))}))
  .sort((a,b)=>a.pos-b.pos||a.q.name.localeCompare(b.q.name));
 const field=search.parentElement;
 field.firstChild.textContent='Player';
 field.className='selectize-control';
 player.parentElement.hidden=true;
 const menu=add(field,'div',null,'selectize-dropdown');
 menu.id='ext-choices';menu.role='listbox';menu.hidden=true;
 search.role='combobox';search.autocomplete='off';
 search.setAttribute('aria-controls',menu.id);
 search.setAttribute('aria-autocomplete','list');
 search.setAttribute('aria-label','Player');
 function close(){
  menu.hidden=true;search.setAttribute('aria-expanded','false');
  search.removeAttribute('aria-activedescendant');
  const current=player.selectedOptions[0];
  search.title=current?.classList.contains('ext-ineligible-option')?d.quotes[current.value].note:'';
  search.value=current?.textContent||'';
  search.classList.toggle('ext-ineligible-selected',!!current?.classList.contains('ext-ineligible-option'));
 }
 let active;
 function highlight(item){
  active?.classList.remove('active');active=item;
  if(!item)return search.removeAttribute('aria-activedescendant');
  item.classList.add('active');search.setAttribute('aria-activedescendant',item.id);
  // Scroll inside the list without moving the entire dashboard.
  const top=item.offsetTop,bottom=top+item.offsetHeight;
  if(top<menu.scrollTop)menu.scrollTop=top;
  else if(bottom>menu.scrollTop+menu.clientHeight)menu.scrollTop=bottom-menu.clientHeight;
 }
 function open(query=''){
  const term=query.trim().toLowerCase();
  const fragment=document.createDocumentFragment();
  let selected;
  for(const option of player.options){
   if(!option.textContent.toLowerCase().includes(term))continue;
   const item=add(fragment,'div',option.textContent,option.className);
   item.id='choice-'+option.value;item.role='option';item.dataset.value=option.value;
   item.setAttribute('aria-selected',String(option.selected));
   if(option.selected)selected=item;
   if(!team.value||team.value==='both'){
    const q=d.quotes[option.value];
    add(item,'small',q.conference+' · '+q.team);
   }
  }
  menu.replaceChildren(fragment);menu.hidden=false;search.setAttribute('aria-expanded','true');
  highlight(term?menu.firstElementChild:selected||menu.firstElementChild);
  if(!term&&active&&menu.scrollTop>0)menu.scrollTop+=Math.min(10,active.offsetTop-menu.scrollTop);
  if(!active)add(menu,'div','No matching players','empty');
 }
 function choose(item){
  if(!item)return;
  player.value=item.dataset.value;reset();search.select();
 }
 menu.onpointermove=e=>{
  const row=e.target.closest('[role=option]');
  if(row&&row!==active&&e.pointerType==='mouse')highlight(row);
 };
 menu.onmousedown=e=>e.preventDefault();
 menu.onclick=e=>{e.preventDefault();choose(e.target.closest('[role=option]'))};
 search.onclick=()=>{if(menu.hidden){open();search.select()}};
 search.onblur=close;
 search.oninput=()=>{search.classList.remove('ext-ineligible-selected');open(search.value)};
 search.onkeydown=e=>{
  if(e.key==='Escape'){close();search.select()}
  if(e.key==='Enter'&&!menu.hidden){e.preventDefault();choose(active)}
  if(e.key==='ArrowDown'||e.key==='ArrowUp'){
   e.preventDefault();
   if(menu.hidden){open();search.select()}
   else if(active)highlight((e.key==='ArrowDown'?active.nextElementSibling:active.previousElementSibling)||active);
  }
 };
 function filter(conf=conference){
  const options=document.createDocumentFragment();
  for(const {q,i} of ordered){
   if(q.free&&team.value!=='Free Agents')continue;
   if(team.value!=='both'&&((conf&&conf!==q.conference)||(team.value&&team.value!==q.team)))continue;
   add(options,'option',q.name,/^Ineligible/.test(q.note)?'ext-ineligible-option':'').value=i;
  }
  player.replaceChildren(options);reset();
 }
 function reset(){close();week.replaceChildren();if(d.quotes[player.value])calendar(d.quotes[player.value]);option.checked=false;fee.value='';term.value=1;years.max=6;years.value=1;draw()}
 function draw(){
  out.replaceChildren();
  const sourceQuote=d.quotes[player.value],fa=sourceQuote?.free;
  fee.parentElement.hidden=term.parentElement.hidden=!fa;
  termValue.textContent=term.value;termTrack.style.setProperty('--point',position(+term.value,1,6));
  const q=fa?{...sourceQuote,salary:Number(fee.value),years:Number(term.value)}:sourceQuote;
  const v=fa||q?.repriced?{identity:q.identity||bank.views[player.value].identity,option:false}:bank.views[player.value];
  option.parentElement.hidden=!q?.option;
  if(!q){years.disabled=true;return add(out,'p','No matching rostered player. Try another team or name.')}
  const simulated=q.option&&option.checked;
  const historical=selectedWeek!==d.week;
  const h=historical?bank.weeks?.[player.value]?.[selectedWeek]:null;
  let prices=simulated?q.option:q.prices;
  const info=bank.detail&&(historical||fa||q.repriced)?rankInputs(q,selectedWeek,d.season):null;
  const ready=!fa||Number.isFinite(q.salary)&&q.salary>0;
  if(fa||q.repriced)prices=ready?hypotheticalRates(q.salary,q.years,selectedWeek,info.best):[];
  else if(historical){
   const pairs=simulated?h?.option:h?.prices;
   if(!h||(prices.length&&pairs?.length!==2*prices.length))return add(out,'p','Selected week is unavailable.');
   prices=prices.map((_,i)=>[i+1,pairs[2*i],pairs[2*i+1],h.base]);
  }
  years.min=prices.length?1:0;
  years.max=prices.length;if(prices.length&&+years.value<1)years.value=1;years.disabled=prices.length<2;
  count.textContent=!ready?'Enter hypothetical salary':prices.length?'Maximum: '+prices.length+' (6 contract years max)':'No extension years available';
  thumb.textContent=years.value;
  yearTrack.style.setProperty('--point',position(+years.value,+years.min,+years.max));
  ticks.replaceChildren();
  for(let n=+years.min;n<=prices.length;n++)add(ticks,'span',n,'slider-tick').style.left=position(n,+years.min,+years.max);
  const identity=add(out,'div');identity.innerHTML=v.identity;
  if(fa||q.repriced){
   const values=identity.querySelectorAll('.contract-value');
   values[0].textContent=ready?'$'+q.salary.toFixed(2)+'m':'--';
   values[1].textContent=q.years;
   values[2].textContent=fa?'Hypothetical':q.contract;
   for(const el of identity.querySelectorAll('.fifth-year-stack,.contract-eligibility-line'))el.remove();
  }
  for(const image of identity.querySelectorAll('img'))image.onerror=()=>{
   if(image.classList.contains('player-headshot')){
    const initials=identity.querySelector('.player-name').firstChild.textContent.trim().split(/ +/).map(word=>word[0]).join('');
    add(image.parentElement,'span',initials,'player-headshot-fallback');
   }
   image.remove();
  };
  const zone=add(out,'div',null,'ext-rank-neighborhood');
  const badge=add(zone,'div');badge.id='eligibility_badge';
  if(info){
   const reasons=(q.note||'').replace(/^Ineligible: /,'').split('; ').filter(x=>x&&x!=='Likely EXT eligible'&&x!=='no Robust PRs'&&x!=='2+ current contract years');
   if(q.years>=2)reasons.unshift('2+ current contract years');
   if(!info.robust)reasons.push('no Robust PRs');
   const chip=add(add(badge,'div',null,'eligibility-wrap'),'span',reasons.length?'EXT Ineligible':'EXT Eligible','eligibility-pill '+(reasons.length?'ineligible':'eligible'));
   add(chip,'span',reasons.length?'×':'✓','eligibility-icon');
   const sub=add(chip,'span',null,'eligibility-subtext');
   for(const reason of reasons)add(sub,'span',reason,'eligibility-subtext-line');
  }else badge.innerHTML=v.badge;
  if(info)showInputs(zone,q,selectedWeek,d,info);
  else if(h){
   const panel=add(zone,'div',null,'pr-summary-row');
   add(panel,'strong',selectedWeek?'Week '+selectedWeek+' estimate':'Offseason estimate');
   add(panel,'div',selectedWeek?(h.rank==null?'No qualifying rank · starter floor':h.pos+h.rank+' · '+h.gp+' games · $'+h.epv.toFixed(2)+'m'):'Preseason salary curve');
   if(h.used!==selectedWeek)add(panel,'div','Latest available rank from Week '+h.used);
   add(panel,'div',h.prior+' prior robust season'+(h.prior===1?'':'s')+' considered. Eligibility above is current.');
  }else add(zone,'div').innerHTML=v.summary;
  if(!ready)return add(out,'p','Enter a positive hypothetical salary to calculate an extension.');
  if(!prices.length)return;
  const [y,s,e,base]=prices[Number(years.value)-1];
  const hasOption=simulated||v.option,delta=15-5*(y-Number(hasOption));
  const dollar=x=>'$'+x.toFixed(2)+'m',bridge=add(zone,'div',null,'pricing-bridge');
  function step(title,value,note,cls=''){
   const el=add(bridge,'div',null,'pricing-step');
   add(el,'span',title,'pricing-label');add(el,'span',value,'pricing-value '+cls);add(el,'span',note,'pricing-subtext');
  }
  const source=[...zone.querySelectorAll('.pr-summary-epv-value [data-salary-pr]')].find(el=>el.textContent.trim()===dollar(base));
  const year=source?.closest('.pr-summary-section').querySelector('.pr-summary-year')?.textContent.trim();
  const note=h&&!info?(h.epv===base?h.pos+h.rank:Math.abs(base-q.salary*.75)<.005001?'Floor: 75% of current salary':'Prior robust season'):source?(year?year+' ':'')+'Position Rank ('+source.dataset.salaryPosition+source.dataset.salaryPr+')':'Floor: 75% of current salary';
  step('Estimated Player\nValue (EPV)',dollar(base),note);
  add(bridge,'span','×','pricing-operator');
  step('Years Adj.',(delta>=0?'+':'')+delta+'%',y+' extension year'+(y===1?'':'s'),delta<0?'discount-good':delta?'discount-bad':'');
  add(bridge,'span','=','pricing-operator');
  step('Extended Years\nSalary (EYS)',dollar(e),e<=2.01||s<=2.01?'SD minimum applied':'');
  add(bridge,'span','→','pricing-operator pricing-contract-arrow');
  const result=add(bridge,'div',null,'pricing-step new-contract-highlight');
  add(result,'span','New Contract','pricing-label');
  const line=add(result,'div',null,'new-contract-line');
  for(const [label,value] of [['Salary',dollar(s)],['Years',q.years+y],['Type',d.season+(selectedWeek?' iEXT':' oEXT')]]){
   const cell=add(line,'div');add(cell,'span',value,'pricing-value new-sal');add(cell,'span',label,'pricing-subtext');
  }
  timeline(out,q,selectedWeek,y,s,e,hasOption?bank.fifth[player.value]:null,d.season);
  const compare=add(out,'details');add(compare,'summary','Compare extension lengths');
  table('Extension estimates · Week '+selectedWeek,['Years added','Total years','Extension rate','New salary'],prices.map(([n,s,e])=>[n,n+q.years,money(e),money(s)]));
  compare.append(out.querySelector('.section-heading'),out.querySelector('.scroll'));
 }
 team.onchange=()=>{
  for(const radio of group.querySelectorAll('input'))radio.checked=team.value!=='both'&&radio.value===conference;
  filter();
 };player.onchange=reset;option.onchange=fee.oninput=term.oninput=years.oninput=draw;
 {
  conference=start?.conference||(['NFC','AFC'].includes(params.get('conference'))?params.get('conference'):'NFC');
  group.querySelector('input[value="'+conference+'"]').checked=true;
 }
 teams(conference);
 if(start){team.value=start.team;filter();player.value=d.quotes.indexOf(start);reset()}
}
function timeline(parent,q,week,years,salary,rate,option,season){
 const wrap=add(parent,'div',null,'smoothing-table-wrap'),main=add(wrap,'div',null,'smoothing-table-main');
 add(add(main,'div',null,'smoothing-table-title'),'span','Smoothing Breakdown','smoothing-table-title-main');
 const t=add(main,'table',null,'smoothing-table'),h=add(add(t,'thead'),'tr');
 for(const label of ['Year','','Type','','Unsmoothed\n'+season+' $','','Unsmoothed\nFuture/Actual $','','Smoothed\nFuture/Actual $'])add(h,'th',label);
 function cents(n){
  const x=Math.abs(n)*100,whole=Math.floor(x);
  return Math.sign(n)*(whole+Number(x-whole>=0.5-2*Number.EPSILON*Math.max(1,x)));
 }
 const b=add(t,'tbody'),cash=n=>'$'+(cents(n)/100).toFixed(2)+'m';
 let original=0,smoothed=0;
 function row(year,type,amount,factor,after,formula,excluded=false){
  const tr=add(b,'tr',null,excluded?'excluded-row':'');
  add(tr,'td',year);add(tr,'td','','type-spacer');add(tr,'td',type,'year-type');add(tr,'td','','type-spacer');add(tr,'td',cash(amount),'number');
  const bridge=add(tr,'td',formula,'bridge-cell');
  if(year>2){bridge.textContent='(x 1.1';add(bridge,'sup',year-1);bridge.append(' =)')}
  add(tr,'td',cash(amount*factor),'number');add(tr,'td','','spacer-cell');
  const cell=add(tr,'td',cash(after),'smoothed-number');
  if(year==='1b')add(cell,'span','('+(17-week)+'/17) * '+cash(salary),'smoothing-calc');
  if(!excluded){original+=cents(amount*factor);smoothed+=cents(after)}
 }
 if(q.years>=1){
  const span=(a,b)=>a===b?'week '+a:'weeks '+a+'-'+b;
  const f=week/17;
  if(week>0)row('1a','(pre-EXT) '+span(1,week),q.salary*f,1,q.salary*f,'('+week+'/17) * '+cash(q.salary),true);
  if(week<17)row(week?'1b':'1',week?'(post-EXT) '+span(week+1,17):'current contract',q.salary*(1-f),1,salary*(1-f),week?'('+(17-week)+'/17) * '+cash(q.salary):'');
 }
 for(let year=q.years?2:1;year<=q.years+years;year++){
  const factor=1.1**(year-1),current=year<=q.years,fifth=option!=null&&year===q.years+1;
  row(year,current?'current contract':fifth?'5th year option':'extended years',current?q.salary:fifth?option/factor:rate,factor,salary*factor,year===1?'':'(x 1.1 =)');
 }
 const sum=add(b,'tr',null,'sum-row');add(sum,'td','').colSpan=2;add(sum,'td','TOTAL','sum-label');add(sum,'td','').colSpan=3;
 add(sum,'td',cash(original/100),'number sum-emphasis');add(sum,'td','','spacer-cell');add(sum,'td',cash(smoothed/100),'smoothed-number sum-emphasis');
 const ref=add(wrap,'div',null,'starter-floor-reference');
 add(ref,'div','PR Starter Floors','starter-floor-title');
 const floor=add(add(ref,'table',null,'starter-floor-table'),'tbody');
 const min=add(floor,'tr',null,'starter-floor-min');
 add(min,'td','Min SD Sal','starter-floor-position');add(min,'td',cash(2.01),'starter-floor-rank');
 for(const [pos,item] of Object.entries(bank.floors)){
  const tr=add(floor,'tr');add(tr,'td',pos+item.rank,'starter-floor-position');add(tr,'td',cash(!week&&bank.detail?bank.detail.offseason[pos].values[item.rank]:item.amount),'starter-floor-rank')
 }
}
