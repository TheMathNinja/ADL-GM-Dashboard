'use strict';
let bank;
async function loadExt(d){
 const bytes=Uint8Array.from(atob(d.extDisplay),c=>c.charCodeAt(0));
 bank=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate'))).json();
 if(bank.views.length!==d.quotes.length)throw Error('Incomplete EXT display');
}
function rankContent(p){
 if(!p.metric){
  // Keep only the requested extra rank, as in the original salary hover.
  const {max,html}=bank.salary[p.position],wrap=document.createElement('template');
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
 const rows=bank.points[[p.year,p.position,p.metric].join(' ')]||[];
 if(avg)add(box,'div',!current?'Ranked pool: 8+ games. Gray players are excluded.':rows.length?
  'PPG comparison pool: '+bank.min+'+ Active games (maximum NFL games played at start of week = '+bank.max+')':'PPG comparison pool unavailable.','rank-popover-note');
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
let publishedSeason;
function extension(d){
 publishedSeason=d.season;
 const start=d.quotes.find(q=>q.id===params.get('player_id')&&(!params.has('conference')||q.conference===params.get('conference')));
 const group=add(add(filters,'div',null,'gm-conference-toggle'),'div',null,'shiny-options-group');
 const team=control('Franchise',[]),search=control('Search player'),player=control('Player',[]);
 const week=add(filters,'div',null,'ext-week-slider');
 add(week,'b','Extension week');
 add(week,'div','Current EXT Week = '+d.week,'slider-helper current-week-helper');
 add(week,'div','Official ranks published Thurs 4 a.m. ET','slider-helper');
 const years=control('Years to add');years.type='range';years.min=1;years.value=1;
 const count=add(years.parentElement,'span','','slider-helper');
 const option=control('Fifth-year option',[[0,'Existing terms'],[1,'Include available option']]);
 const refresh=add(filters,'button','Refresh published rosters');refresh.onclick=()=>location.reload();
 filters.append(notice);
 function teams(conf){
  team.replaceChildren();add(team,'option','All teams').value='';
  for(const id of [...new Set(d.quotes.filter(q=>!conf||q.conference===conf).map(q=>q.team))].sort())add(team,'option',id).value=id;
  if(conf&&team.options.length>1)team.selectedIndex=1;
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
   if(team.value!=='both'&&((conf&&conf!==q.conference)||(team.value&&team.value!==q.team)))continue;
   add(options,'option',q.name,/^Ineligible/.test(q.note)?'ext-ineligible-option':'').value=i;
  }
  player.replaceChildren(options);reset();
 }
 function reset(){close();option.value='0';years.value=1;draw()}
 function draw(){
  out.replaceChildren();
  const q=d.quotes[player.value],v=bank.views[player.value];
  option.parentElement.hidden=!q?.option;
  if(!q){years.disabled=true;return add(out,'p','No matching rostered player. Try another team or name.')}
  const simulated=q.option&&option.value==='1',prices=simulated?q.option:q.prices;
  years.max=Math.max(1,prices.length);years.disabled=prices.length<2;
  count.textContent=prices.length?years.value+' of '+prices.length+' available years (6 contract years max)':'No extension years available';
  const identity=add(out,'div');identity.innerHTML=v.identity;
  for(const image of identity.querySelectorAll('img'))image.onerror=()=>{
   if(image.classList.contains('player-headshot')){
    const initials=identity.querySelector('.player-name').firstChild.textContent.trim().split(/ +/).map(word=>word[0]).join('');
    add(image.parentElement,'span',initials,'player-headshot-fallback');
   }
   image.remove();
  };
  const zone=add(out,'div',null,'ext-rank-neighborhood');
  add(zone,'div').innerHTML=v.badge;zone.firstChild.id='eligibility_badge';
  add(zone,'div').innerHTML=v.summary;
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
  const note=source?(year?year+' ':'')+'Position Rank ('+source.dataset.salaryPosition+source.dataset.salaryPr+')':'Floor: 75% of current salary';
  step('Estimated Player Value (EPV)',dollar(base),note);
  add(bridge,'span','×','pricing-operator');
  step('Years Adj.',(delta>=0?'+':'')+delta+'%',y+' extension year'+(y===1?'':'s'),delta<0?'discount-good':delta?'discount-bad':'');
  add(bridge,'span','=','pricing-operator');
  step('Extended Years Salary (EYS)',dollar(e),e<=2.01||s<=2.01?'SD minimum applied':'');
  add(bridge,'span','→','pricing-operator pricing-contract-arrow');
  const result=add(bridge,'div',null,'pricing-step new-contract-highlight');
  add(result,'span','New Contract','pricing-label');
  const line=add(result,'div',null,'new-contract-line');
  for(const [label,value] of [['Salary',dollar(s)],['Years',q.years+y],['Type',d.season+(d.week?' iEXT':' oEXT')]]){
   const cell=add(line,'div');add(cell,'span',value,'pricing-value new-sal');add(cell,'span',label,'pricing-subtext');
  }
  timeline(out,q,d.week,y,s,e,hasOption?bank.fifth[player.value]:null,d.season);
  const compare=add(out,'details');add(compare,'summary','Compare extension lengths');
  table('Extension estimates · Week '+d.week,['Years added','Total years','Extension rate','New salary'],prices.map(([n,s,e])=>[n,n+q.years,money(e),money(s)]));
  compare.append(out.querySelector('.section-heading'),out.querySelector('.scroll'));
 }
 team.onchange=()=>{
  for(const radio of group.querySelectorAll('input'))radio.checked=team.value!=='both'&&radio.value===conference;
  filter();
 };player.onchange=reset;option.onchange=years.oninput=draw;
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
  const tr=add(floor,'tr');add(tr,'td',pos+item.rank,'starter-floor-position');add(tr,'td',cash(item.amount),'starter-floor-rank')
 }
}
