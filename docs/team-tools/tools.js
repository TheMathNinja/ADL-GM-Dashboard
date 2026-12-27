'use strict';
const tool=document.body.dataset.tool, out=document.querySelector('#output'), filters=document.querySelector('#filters');
const notice=document.querySelector('#status'), params=new URLSearchParams(location.search);
const money=n=>Number.isFinite(n)?'$'+n.toFixed(2)+'M':'—';
function add(parent,tag,text,cls){
  const n=document.createElement(tag);
  if(text!=null)n.textContent=text;
  if(cls)n.className=cls;
  parent.append(n);
  return n;
}
function control(label,choices,initial){
  const wrap=add(filters,'label',label), node=add(wrap,choices?'select':'input');
  if(choices)for(const [key,name] of choices)add(node,'option',name).value=key;
  if(initial!=null)node.value=initial;
  return node;
}
function table(title,head,rows){
  add(out,'h2',title);
  if(!rows.length)return add(out,'p','No matching records.');
  const tab=add(add(out,'div',null,'scroll'),'table'), h=add(add(tab,'thead'),'tr');
  head.forEach(x=>add(h,'th',x));
  const body=add(tab,'tbody');
  for(const row of rows){
    const tr=add(body,'tr');
    row.forEach(x=>add(tr,'td',x??'—'));
  }
}
function stats(obj){
  const div=add(out,'div',null,'stats');
  for(const [k,v] of Object.entries(obj))add(add(div,'div',k),'strong',v);
}
function extension(d){
  const team=control('Franchise',[['','All teams'],...d.teams.map(t=>[t.id,t.id]).sort()]);
  const search=control('Search player');
  const player=control('Player',[]);
  const options=control('Fifth-year option',[[0,'Existing terms'],[1,'Include available option']]);
  const first=d.quotes.find(q=>q.id===params.get('player_id')&&(!params.has('conference')||params.get('conference')===q.conference));
  function draw(){
    out.replaceChildren();
    const q=d.quotes[player.value];
    options.parentElement.hidden=!q?.option;
    if(!q)return add(out,'p','No matching rostered player. Try another team or name.');
    const prices=q.option&&options.value==='1'?q.option:q.prices;
    stats({'Current salary':money(q.salary),'Contract years':q.years,'Base value':money(prices[0]?.[3])});
    add(out,'p',q.note);
    table('Extension estimates · Week '+d.week,['Years added','Total years','Extension rate','New salary'],prices.map(([y,s,e])=>[y,y+q.years,money(e),money(s)]));
    add(out,'p','Estimates do not establish eligibility. Use the original tool for different scoring weeks, free agents and salary timelines.');
  }
  function filter(){
    player.replaceChildren();
    d.quotes.forEach((q,i)=>{
      if((!team.value||q.team===team.value)&&q.name.toLowerCase().includes(search.value.trim().toLowerCase()))
        add(player,'option',q.team+' · '+q.name).value=i;
    });
    if(first&& !team.value && !search.value)player.value=d.quotes.indexOf(first);
    options.value='0';draw();
  }
  team.onchange=search.oninput=filter;
  player.onchange=()=>{options.value='0';draw();};
  options.onchange=draw;filter();
}
function cap(d){
  const choice=control('Franchise',d.teams.map(t=>[t.id,t.id]).sort());
  const delta=control('Hypothetical weekly spending change ($M)',null,'0');
  delta.type='number';delta.step='0.01';
  function draw(){
    out.replaceChildren();
    const t=d.teams.find(t=>t.id===choice.value), p=t.projection, n=p.remaining;
    if(!delta.validity.valid||!Number.isFinite(delta.valueAsNumber))return add(out,'p','Enter a change in cents of a million.');
    const amount=t.spend.spending+delta.valueAsNumber;
    if(amount<0)return add(out,'p','Spending cannot be negative.');
    const cents=v=>Math.round(v*100);
    const total=t.finals.slice(0,p.weeks).reduce((a,b)=>a+cents(b),0)+n*cents(amount);
    const avg=Math.round(total/17)/100,roll=Math.min(cents(t.limit)-cents(avg),Math.round(d.leagueCap*10))/100;
    stats({'Team cap':money(t.limit),'Weekly spend':money(amount),'Projected average':money(avg),'Projected rollover':money(roll)});
    add(out,'p','Includes '+money(t.adjustment)+' in adjustments and '+money(t.spend.vacancy)+' in vacancies. Scenario applies to the remaining '+n+' weeks. Use the original tool for trades and next-season planning.');
    table('Official ledger',['Week','Expenditure','Cumulative space'],p.snapshot_balances.map((b,i)=>[i+1,money(t.finals[i]),money(b)]));
    table('Roster',['Player','Status','Salary','Years','Counts'],t.roster.map(r=>[r.player,r.roster_status,money(r.prev_salary),r.prev_years,r.paid?'Yes':'No']));
  }
  delta.oninput=choice.onchange=draw;draw();
}
function comp(d){
  const s=d.comp, choice=control('Franchise',s.teams.map(t=>[t.franchise_id,t.franchise_name]).sort((a,b)=>a[1].localeCompare(b[1])));
  function draw(){
    out.replaceChildren();
    const own=x=>x.franchise_id===choice.value;
    const t=s.cancel.team_net.find(own), board=s.conferences[t.conference].display;
    stats({'Lost':t.n_lost,'Gained':t.n_gained,'Net losses':t.net_cfas_lost,'Maximum picks':t.max_comp_picks});
    table(t.conference+' · '+s.award_year+' projected picks',['Pick','Team','Player','Salary'],board.map(x=>[x.Pick,x.Team,x.Player,x.Salary]));
    table('Cancellations',['Lost','Gained'],s.cancel.cancels.filter(own).map(x=>[x.lost_player_name,x.gained_player_name]));
    for(const [title,events] of [['Qualifying activity',s.events],['Below threshold',s.below_threshold_events]])
      table(title,['Date','Player','Move','Bid','Round'],events.filter(own).map(x=>[x.date,x.player_name,x.cfa_event,money(x.win_bid),x.comp_round]));
  }
  choice.onchange=draw;draw();
}
async function start(){
  const res=await fetch('https://raw.githubusercontent.com/TheMathNinja/ADL-GM-Dashboard/main/docs/team-tools/board.json',{cache:'no-cache',signal:AbortSignal.timeout(12000)});
  if(!res.ok)throw Error();
  const d=await res.json();
  if(d.teams.length!==32||!d.quotes.length||d.comp.teams.length!==32)throw Error();
  ({ext:extension,cap,comp})[tool](d);
  notice.textContent=tool==='comp'?'Published '+d.comp.built_at:'Official scores through Week '+d.week+' · Rosters '+d.rosterDate+' UTC';
  const timestamp=Date.parse((tool==='comp'?d.comp.built_at:d.rosterDate+' UTC').replace(' ','T').replace(' UTC','Z'));
  if(!Number.isFinite(timestamp)||Date.now()-timestamp>86400000){
    notice.dataset.state='review';notice.textContent+=' · Check freshness before relying on this snapshot.';
  }
}
start().catch(()=>{filters.replaceChildren();out.replaceChildren();notice.dataset.state='review';notice.textContent='Published data unavailable. Check the original tool below.';});
