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
  add(out,'h2',title,'section-heading');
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
  const div=add(out,'div',null,'cap-metrics');
  for(const [k,v] of Object.entries(obj)){const tile=add(div,'div',null,'cap-metric');add(tile,'span',k);add(tile,'strong',v);}
}
function basicExtension(d){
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
    const stack=add(add(out,'div',null,'current-contract-line'),'div',null,'player-contract-stack');
    const icon=add(stack,'div',null,'player-identity');
    if(q.photo?.startsWith('https://static.www.nfl.com/')){
      const img=add(icon,'img',null,'player-headshot');img.alt='';img.src=q.photo;
      img.onerror=()=>img.remove();
    }
    add(icon,'span',q.name,'player-name');
    const detail=add(stack,'div',null,'contract-details-block');
    add(detail,'span','ADL Contract Details','contract-details-heading');
    const fields=add(detail,'div',null,'contract-details-row');
    for(const [label,value] of Object.entries({Salary:money(q.salary),Years:q.years,Contract:q.contract})){
      const item=add(fields,'span',null,'contract-field');
      add(item,'span',label,'contract-label');add(item,'span',value,'contract-value');
    }
    add(detail,'p',q.note,'contract-eligibility-line');
    add(out,'p','Base value · '+money(prices[0]?.[3]));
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
    const banner=add(out,'div',null,'comp-hero comp-team-banner');
    const brand=s.brands?.find(x=>x.franchise_name===t.franchise_name);
    for(const [key,value] of [['primary',brand?.team_color||'#203d5c'],['secondary',brand?.team_color2||'#d65757']]){
      if(!/^#[0-9a-f]{6}$/i.test(value))continue;
      const L=value.slice(1).match(/../g).reduce((n,v,i)=>{
        const x=parseInt(v,16)/255;
        return n+[.2126,.7152,.0722][i]*(x<=.04045?x/12.92:((x+.055)/1.055)**2.4);
      },0);
      banner.style.setProperty('--comp-'+key,value);
      banner.style.setProperty('--comp-'+key+'-text',(L+.05)**2>=.0525?'#000000':'#FFFFFF');
    }
    const identity=add(banner,'div',null,'comp-team-identity');
    if(brand?.team_logo_espn?.startsWith('https://a.espncdn.com/')){
      const img=add(add(identity,'div',null,'comp-team-logo'),'img');img.alt='';img.onerror=()=>img.parentNode?.remove();img.src=brand.team_logo_espn;
    }
    add(identity,'h2',t.franchise_name);
    add(add(banner,'div',null,'comp-total'),'strong',s.conferences[t.conference].picks.filter(own).length);
    add(banner,'div','Projected '+s.award_year+' Compensatory Draft Picks','comp-team-footer');
    const strip=add(out,'div',null,'comp-threshold-strip');
    (s.rates||[]).forEach((v,i)=>{
      const tile=add(strip,'div',null,'comp-threshold comp-threshold-'+(i+3));
      add(tile,'span','ROUND '+(i+3)+' · ESTIMATE');add(tile,'strong','$'+v.toFixed(2)+'m+');
      add(tile,'small','Current '+[90,80,65][i]+'th percentile ADL salary');
    });
    add(out,'p',t.n_lost+' lost · '+t.n_gained+' gained · '+t.net_cfas_lost+' net losses · '+t.max_comp_picks+' maximum picks');
    table(t.conference+' · '+s.award_year+' projected picks',['Pick','Team','Player','Salary'],board.map(x=>[x.Pick,x.Team,x.Player,x.Salary]));
    table('Cancellations',['Lost','Gained'],s.cancel.cancels.filter(own).map(x=>[x.lost_player_name,x.gained_player_name]));
    for(const [title,events] of [['Qualifying activity',s.events],['Below threshold',s.below_threshold_events]])
      table(title,['Date','Player','Move','Bid','Round'],events.filter(own).map(x=>[x.date,x.player_name,x.cfa_event,money(x.win_bid),x.comp_round]));
  }
  choice.onchange=draw;draw();
}
async function start(){
  const res=await fetch(tool==='ext'?'../team-tools/board.json':'https://raw.githubusercontent.com/TheMathNinja/ADL-GM-Dashboard/main/docs/team-tools/board.json',{cache:'no-cache',signal:AbortSignal.timeout(12000)});
  if(!res.ok)throw Error();
  const d=await res.json();
  if(d.teams.length!==32||!d.quotes.length||d.comp.teams.length!==32)throw Error();
  if(tool==='ext' && d.extDisplay){
    await loadExt(d);
    extension(d);
  }else ({ext:basicExtension,cap,comp})[tool](d);
  notice.textContent=tool==='comp'?'Published '+new Date(d.comp.built_at.replace(' ','T').replace(' UTC','Z')).toLocaleString('en-US',{timeZone:'America/New_York',month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit',timeZoneName:'short'}):(d.officialWeek<d.week?'UNOFFICIAL Week '+d.week+' estimates · Official scores through Week '+d.officialWeek:'Official scores through Week '+d.week)+' · Rosters '+new Date(d.rosterDate.replace(' ','T')+'Z').toLocaleString('en-US',{timeZone:'America/New_York',month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit',timeZoneName:'short'});
  const timestamp=Date.parse((tool==='comp'?d.comp.built_at:d.rosterDate+' UTC').replace(' ','T').replace(' UTC','Z'));
  if(!Number.isFinite(timestamp)||Date.now()-timestamp>86400000){
    notice.dataset.state='review';notice.textContent+=' · Check freshness before relying on this snapshot.';
  }
}
start().catch(()=>{filters.replaceChildren();out.replaceChildren();notice.dataset.state='review';notice.textContent='Published data unavailable. Check the original tool below.';});
