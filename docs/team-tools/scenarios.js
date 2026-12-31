'use strict';
// All math uses integer units of $10,000. No transactions leave the page.
const capScenarios=(()=>{
  const units=x=>Math.sign(x)*Math.round(Math.abs(x)*100+1e-8);
  const cash=x=>(x<0?'−':'')+'$'+(Math.abs(x)/100).toFixed(2)+'m';
  const raise=x=>Math.floor((11*x+5)/10);
  const sum=(a,f)=>a.reduce((n,r)=>n+f(r),0);
  const fail=msg=>{throw new Error(msg)};
  function calculate(s,d,t,moves){
    const team=s.teams[t.id], p=t.projection;
    const rows=new Map(team.rows.map(r=>[r.player_id,{...r}]));
    const used=new Set(),balances={},limit=Math.round(units(d.leagueCap)/20);
    let paid=t.spend.paid,salaries=units(t.spend.roster),adjustment=units(t.adjustment),penalties=0;
    function change(id,delta){
      if(!Number.isFinite(s.teams[id]?.cash))fail('Cash balance unavailable.');
      balances[id]=(balances[id]??units(s.teams[id].cash))+delta;
      if(Math.abs(balances[id])>limit)fail(id+' would exceed the net cash limit of '+cash(limit)+'.');
    }
    for(const m of moves){
      if(m.partner){
        change(t.id,m.net);change(m.partner,-m.net);adjustment-=m.net;continue;
      }
      const r=m.r,id=r.player_id;
      if(used.has(id))fail('Player already included.');
      used.add(id);
      if(m.action==='Trade Away'||m.action==='Drop'){
        if(r.paid){paid--;salaries-=units(r.prev_salary)}
        adjustment+=m.penalty||0;penalties+=m.deferred||0;
        const original=rows.get(id);
        if(original)rows.set(id,{...original,next_salary:0,next_years:0,next_status:'Leaves in scenario'});
      }else if(m.action==='Trade For'){
        const incoming=s.teams[r.franchise].rows.find(x=>x.player_id===id);
        if(!incoming)fail('Next-season contract unavailable.');
        rows.set(id,{...incoming,next_status:incoming.next_status==='Current contract'?'Scenario acquisition':incoming.next_status});
        paid++;salaries+=units(r.prev_salary);
      }else{
        const sign=m.action==='Sign Player';
        if(sign){paid++;salaries+=m.salary}
        else if(r.paid)salaries+=m.salary-units(r.prev_salary);
        rows.set(id,{player:r.player,player_id:id,next_salary:m.years>1?raise(m.salary)/100:0,
          next_years:Math.max(0,m.years-1),contract:d.season+(sign?' scenario signing':' EXT scenario'),
          next_status:sign?'Scenario signing':'Scenario extension'});
      }
    }
    const vacancy=Math.max(0,45-paid)*units(d.minimum),forward=salaries+adjustment+vacancy;
    if(!Number.isFinite(forward)||forward<0)fail('Invalid total expenditures.');
    const avg=Math.round((sum(t.finals.slice(0,p.weeks),units)+forward*p.remaining)/17);
    const roll=Math.min(units(t.limit)-avg,Math.round(units(d.leagueCap)/10));
    const retained=[...rows.values()].filter(x=>x.next_years>0);
    const empty=Math.max(0,45-retained.length),reserve=empty*units(s.minimum);
    const wages=sum(retained,x=>units(x.next_salary)),cap=units(team.league)+roll;
    const charges=units(team.adjustment)+penalties,total=wages+reserve+charges;
    return {conf:s.players.find(r=>r.franchise===t.id).conference,minimum:units(s.minimum),forward,salaries,vacancy,adjustment,avg,roll,balances,limit,
      next:{cap,wages,reserve,empty,charges,total,space:cap-total,penalties,retained,
        lost:[...rows.values()].filter(x=>!x.next_years)}};
  }
  function futureView(parent,model,base,d){
    const dollars=x=>cash(x).slice(0,-1);
    const n=model.next,metrics=parent.querySelectorAll('.cap-metric');
    const picks=sum(n.retained.filter(r=>r.next_status==='Draft rookie assumed signed'),r=>units(r.next_salary));
    for(const [index,value] of [[0,n.cap],[1,n.total],[2,n.space],[4,n.wages-picks],[7,n.penalties],[8,n.reserve]]){
      const cell=metrics[index];cell.querySelector('strong').textContent=cash(value);
      const change=cell.querySelector('.cap-change');
      if(change){
        const delta=value-(index===1?base.next.total:base.next.space);
        change.textContent=(delta>0?'+':'')+cash(delta)+' vs current';
        change.className='cap-change '+(!delta?'neutral':(index===1?delta<0:delta>0)?'favorable':'unfavorable');
      }
    }
    const note=metrics[0].querySelector('small');
    note.textContent=cash(n.cap-model.roll)+' ADL Salary Cap + '+cash(model.roll)+' '+d.season+' Cap Rollover';
    metrics[8].querySelector('small').textContent=n.empty+' empty paid slots at '+cash(model.minimum);
    const count=parent.querySelector('p');
    count.textContent=n.retained.length+' projected paid players, including '+n.retained.filter(x=>x.next_status==='ERFA tag assumed').length+' assumed ERFA tags and '+n.retained.filter(x=>x.next_status==='Draft rookie assumed signed').length+' draft picks.';
    const table=parent.querySelector('.cap-roster-table'),body=table.tBodies[0];
    const rank=r=>{const i=['QB','RB','WR','TE','PK','PN','DT','DE','LB','CB','S'].indexOf(r.player.split(' ').at(-1));return i<0?11:i};
    function rows(target,players,lost){
      for(const r of players.sort((a,b)=>rank(a)-rank(b)||a.player.localeCompare(b.player))){
        const tr=el(target,'tr');el(tr,'td',r.player,'cap-roster-player');
        const prior=d.quotes.find(q=>q.conference===model.conf&&q.id===r.player_id);
        el(tr,'td',lost?(prior?dollars(raise(units(prior.salary))):'—'):dollars(units(r.next_salary)));el(tr,'td',r.next_years);
        const td=el(tr,'td',r.next_status==='ERFA tag assumed'&&!lost?(d.season+1)+' ERFA (assumed)':r.contract);
        if(['Scenario acquisition','Scenario extension','Scenario signing','Exercised fifth-year option'].includes(r.next_status))el(td,'small',r.next_status,'cap-roster-assumption');
      }
    }
    body.querySelectorAll('tr:not(.cap-roster-section)').forEach(r=>r.remove());rows(body,n.retained,false);
    const totals=table.tFoot.rows;
    totals[0].cells[0].textContent=n.retained.length+' TOTAL PLAYERS';
    totals[0].cells[2].textContent=sum(n.retained,r=>r.next_years);
    totals[2].cells[0].textContent='Empty Roster Slots ('+n.empty+'):';
    [n.wages,n.charges,n.reserve,n.total,n.cap,n.space].forEach((v,i)=>totals[i].cells[1].textContent=dollars(v));
    let lost=parent.querySelector('.cap-lost-roster tbody');
    if(!lost&&n.lost.length){
      const last=parent.lastElementChild;
      if(last?.textContent.includes('No players lost'))last.remove();
      const copy=table.cloneNode(false);copy.classList.add('cap-lost-roster');copy.append(table.tHead.cloneNode(true));
      el(parent,'div',null,'cap-roster-scroll').append(copy);lost=el(copy,'tbody');
    }
    if(lost){lost.replaceChildren();rows(lost,n.lost,true)}
  }
  function mount(root,future,s,d,t){
    const code=t.id,conf=s.players.find(r=>r.franchise===code).conference;
    const players=s.players.filter(r=>r.conference===conf);
    const initial=future.cloneNode(true),base=calculate(s,d,t,[]);
    let moves=[];
    root.replaceChildren();
    const editor=el(root,'div',null,'cap-move-editor'),queue=el(root,'div',null,'cap-move-queue');
    function select(parent,label,items){
      const box=el(parent,'label',label,'form-group'),input=el(box,'select');
      for(const [k,v] of items)el(input,'option',v).value=k;
      return input;
    }
    const actions=['Extend','Drop','Trade Away','Trade For','Sign Player','Cash Trade'];
    const action=select(editor,'Transaction',actions.map(a=>[a,a]));
    const fields=el(editor,'div'),preview=el(editor,'div');
    function number(parent,label,value,min){
      const n=el(el(parent,'label',label,'form-group'),'input');n.type='number';n.step='.01';n.min=min;n.value=value;
      return ()=>{if(!n.validity.valid||!Number.isFinite(n.valueAsNumber))fail('Use a valid amount in $0.01m increments.');return units(n.valueAsNumber)};
    }
    function check(parent,text){
      const label=el(parent,'label',null,'scenario-check'),x=el(label,'input');x.type='checkbox';label.append(' '+text);return x;
    }
    function amountSelect(parent,label,max){
      return select(parent,label,Array.from({length:max},(_,i)=>[i+1,i+1]));
    }
    function draw(){
      const model=calculate(s,d,t,moves);
      future.replaceChildren(...[...initial.cloneNode(true).childNodes]);
      if(moves.length)futureView(future,model,base,d);
      queue.replaceChildren();el(queue,'h4','Roster Scenario');
      const list=el(queue,'ol',null,'cap-queue');
      moves.forEach((m,i)=>{
        const li=el(list,'li');
        button(li,'×',()=>{
          const rest=moves.filter((_,j)=>i!==j);
          try{calculate(s,d,t,rest)}catch(e){el(li,'p',e.message,'alert-warning');return}
          moves=rest;draw();
        },'cap-move-remove').setAttribute('aria-label','Remove '+m.title);
        el(li,'strong',m.title);el(li,'p',m.detail);
        const delta=calculate(s,d,t,moves.slice(0,i+1)).forward-calculate(s,d,t,moves.slice(0,i)).forward;
        el(li,'small','Net spending change (with slots): '+cash(delta));
      });
      if(!moves.length)el(queue,'p','No transactions added.');
      const summary=el(queue,'div',null,'cap-queue-total cap-scenario-deltas');
      el(summary,'strong','Expenditures '+cash(model.forward-base.forward));
      el(summary,'strong','Years '+sum(moves,m=>m.yearDelta||0));
      button(queue,'Clear Scenario',()=>{moves=[];draw()});
      const box=el(queue,'div',null,'cap-scenario-projection'),metrics=el(box,'div',null,'cap-metrics');
      function metric(label,value,note){
        const cell=el(metrics,'div',null,'cap-metric');el(cell,'span',label+' (scenario)');el(cell,'strong',cash(value));el(cell,'small',note,'cap-metric-note');
      }
      metric('Current Expenditures',model.forward,'Salaries: '+cash(model.salaries)+' · Empty Roster Slots: '+cash(model.vacancy)+' · Adjustments: '+cash(model.adjustment));
      if(t.projection.remaining){
        const headroom=units(t.projection.next_limit)-model.forward;
        metric('Week '+(t.projection.weeks+1)+' Snapshot Headroom',headroom,'Spending limit for this snapshot: '+cash(units(t.projection.next_limit)));
        if(headroom<0)el(box,'p','This scenario would exceed the cap at the next snapshot.','alert-warning');
      }else el(box,'p','All 17 weeks are recorded. Transactions cannot change this year’s rollover.');
      metric('Projected Seasonlong Expenditures',model.avg,t.projection.remaining+' remaining weeks');
      metric('Projected '+(d.season+1)+' Rollover',model.roll,'Maximum rollover: '+cash(Math.round(units(d.leagueCap)/10)));
      if(model.roll<0)el(box,'p','This scenario projects spending above the franchise cap.','alert-warning');
      configure();
    }
    function configure(){
      fields.replaceChildren();preview.replaceChildren();
      const a=action.value,sign=a==='Sign Player',trade=a==='Trade For';
      let proposal;
      if(a==='Cash Trade'){
        const partner=select(fields,'Trade partner',[...new Set(players.map(r=>r.franchise))].filter(k=>k!==code).sort().map(k=>[k,k]));
        const range=el(fields,'div',null,'cap-cash-range');
        const direction=select(fields,'Direction',[[1,'Receive cash'],[-1,'Send cash']]);
        const amount=number(fields,'Cash amount ($m)',.01,.01);
        const qualifies=check(fields,'Both sides include an SD-minimum contract or a Round 1/2 pick');
        proposal=()=>{
          const id=partner.value,model=calculate(s,d,t,moves),balance=k=>model.balances[k]??units(s.teams[k].cash);
          range.replaceChildren();
          if(!Number.isFinite(s.teams[id]?.cash)||!Number.isFinite(s.teams[code].cash))fail('Cash balance unavailable.');
          el(range,'strong',code+' and '+id+' available cash trade');
          const values=el(range,'div',null,'cap-cash-range-values');
          const send=el(values,'div');el(send,'small','Send up to');
          el(send,'strong','−'+cash(Math.max(0,Math.min(model.limit+balance(code),model.limit-balance(id)))));
          el(values,'div','0','cap-cash-zero');
          const receive=el(values,'div');el(receive,'small','Receive up to');
          el(receive,'strong','+'+cash(Math.max(0,Math.min(model.limit-balance(code),model.limit+balance(id)))));
          el(range,'div',null,'cap-cash-range-track');
          el(range,'p','Negative = send cash. Positive = receive cash. Includes queued moves and both teams’ limits.');
          el(range,'p',code+' net: '+cash(balance(code))+' | '+id+' net: '+cash(balance(id)));
          if(!qualifies.checked)fail('Confirm both sides qualify before adding the trade.');
          const net=direction.value*amount();
          return {partner:id,net,title:'[Cash Trade] '+id,detail:(net>0?'Receive ':'Send ')+cash(Math.abs(net))};
        };
      }else{
        const available=(sign?(s.agents||[]).filter(r=>r.conference===conf):players.filter(r=>(r.franchise!==code)===trade&&(a!=='Extend'||r.extend)))
          .filter(r=>!moves.some(m=>m.r?.player_id===r.player_id));
        if(trade)available.sort((a,b)=>a.player.localeCompare(b.player));
        if(!available.length){el(fields,'p',sign&&!s.agents?'Free-agent list unavailable.':'No eligible players available for this transaction.');return}
        const search=el(fields,'input');search.type='search';search.placeholder='Search players';search.setAttribute('aria-label','Search players');
        const pick=select(fields,'Player',available.map(r=>[r.player_id,(r.label||r.player)+(trade?' - '+r.franchise:'')]));
        const sub=el(fields,'div');
        function choose(){
          const r=available.find(r=>r.player_id===pick.value);
          sub.replaceChildren();proposal=null;
          if(!r)return;
          const basic={action:a,r,title:'['+a+'] '+r.player};
          if(a==='Extend'){
            const q=d.quotes.find(x=>x.team===code&&x.id===r.player_id);
            if(!q?.prices.length)return;
            const years=amountSelect(sub,'Years to add',q.prices.length);
            el(sub,'small','EXT week '+d.week);
            const fifth=q.option?.length&&check(sub,'Include available fifth-year option');
            proposal=()=>{
              const y=Number(years.value),price=(fifth?.checked?q.option:q.prices).find(x=>x[0]===y);
              if(!price)fail('Extension pricing unavailable.');
              return {...basic,title:'[Extend '+y+(y===1?' year':' years')+'] '+r.player,salary:units(price[1]),years:r.prev_years+y,yearDelta:y,detail:'Salary '+cash(units(r.prev_salary))+' → '+cash(units(price[1]))+' · '+(r.prev_years+y)+' total years'};
            };
          }else if(a==='Drop'){
            const claimed=check(sub,'Player is claimed on waivers (no penalty)');
            const accelerate=check(sub,'Accelerate '+(d.season+1)+' cap penalty into '+d.season+'.');
            const early=()=>Number(new Intl.DateTimeFormat('en-US',{month:'numeric',timeZone:'America/New_York'}).format(new Date()))<7;
            const tender=early()&&check(sub,'Use an available July 1 Tender');
            proposal=()=>{
              if(r.penalty==null)fail('Guarantee or option amount unavailable.');
              const now=accelerate.checked||(early()&&!tender?.checked);
              const penalty=claimed.checked?0:units(now?r.accelerated:r.penalty),deferred=claimed.checked||now?0:units(r.deferred);
              return {...basic,penalty,deferred,yearDelta:-r.prev_years,detail:d.season+' penalty '+cash(penalty)+' · '+(d.season+1)+' penalty '+cash(deferred)};
            };
          }else if(sign){
            const years=amountSelect(sub,'Contract years',Date.now()<s.kickoff*1000?6:1);
            const get=number(sub,'Final contract salary ($m)',d.minimum,d.minimum);
            proposal=()=>{
              const y=Number(years.value);if(y>1&&Date.now()>=s.kickoff*1000)fail('Only one-year signings are available.');
              return {...basic,years:y,yearDelta:y,salary:get(),detail:'Sign at '+cash(get())+' for '+y+' year(s)'};
            };
          }else proposal=()=>({...basic,yearDelta:(trade?1:-1)*r.prev_years,detail:(trade?'Acquire from '+r.franchise:'Trade away')+' at '+cash(units(r.prev_salary))});
        }
        search.oninput=()=>{
          let match=null;
          for(const opt of pick.options){opt.hidden=!opt.text.toLowerCase().includes(search.value.toLowerCase());if(!opt.hidden&&!match)match=opt}
          pick.value=match?.value||'';choose();
        };
        pick.onchange=()=>{choose();show()};choose();
      }
      function show(){
        preview.replaceChildren();
        try{
          if(!proposal)fail('Select a player with available data.');
          const move=proposal(),next=calculate(s,d,t,[...moves,move]);
          const p=el(preview,'div',null,'cap-move-preview');el(p,'p',move.detail);el(p,'p','Net spending change (with slots): '+cash(next.forward-calculate(s,d,t,moves).forward));
          button(preview,'Add Transaction',()=>{moves.push(proposal());draw()},'btn-primary');
        }catch(e){el(preview,'p',e.message)}
      }
      fields.oninput=show;fields.onchange=show;show();
    }
    action.onchange=configure;draw();
  }
  return {mount,calculate};
})();
if(typeof module!=='undefined')module.exports=capScenarios;
