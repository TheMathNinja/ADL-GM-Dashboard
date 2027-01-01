/* Public provisional standings. Official snapshots/model forecasts are untouched. */
(()=>{
/* Official NFL headshots keyed by MFL identity, shared across leagues. */

 const zones=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',weekday:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
 function inWindow(date=new Date()){const p=Object.fromEntries(zones.formatToParts(date).map(x=>[x.type,x.value])),m=Number(p.hour)*60+Number(p.minute);return (p.weekday==='Sun'&&m>=540)||(['Mon','Thu'].includes(p.weekday)&&m>=1200)||(['Mon','Tue','Fri'].includes(p.weekday)&&m<=30)}
 function clock(seconds){const n=Math.max(0,Math.round(Number(seconds)||0));return Math.floor(n/60)+':'+String(n%60).padStart(2,'0')}
 function liveWeekLabel(snapshot,published,projected=false){
  if(projected)return 'Projected End of Week '+snapshot.week;
  // The live feed remains unofficial even when archived results are official.
  const posted=published.league===snapshot.league&&Number(published.season)===Number(snapshot.season)&&Number(published.through_week)>=snapshot.week&&Array.isArray(published.weeks?.[snapshot.week]);
  return posted?'unofficial Week '+snapshot.week+' results':'Week '+snapshot.week+' live';
 }
 const positionOrder=['QB','RB','WR','TE','PK','PN','DT','DE','LB','CB','S'];
 const alphabet=new Intl.Collator('en',{sensitivity:'base',numeric:true});
 function displayPlayerName(value){const name=String(value??'').trim(),comma=name.indexOf(',');return comma<0?name:(name.slice(comma+1).trim()+' '+name.slice(0,comma).trim()).trim()}
 function sortedStarters(players){const rank=p=>{const i=positionOrder.indexOf(p.position);return i<0?99:i},name=p=>String(p.name||'').split(',').map(x=>x.trim());return [...players].sort((a,b)=>rank(a)-rank(b)||alphabet.compare(name(a)[0],name(b)[0])||alphabet.compare(name(a).slice(1).join(','),name(b).slice(1).join(','))||alphabet.compare(a.id,b.id))}
 function reserveLabel(p){
  const status=String(p.rosterStatus||'').trim().toUpperCase().replace(/[ -]+/g,'_');
  if(status==='INJURED_RESERVE'||status==='IR')return 'IR';
  if(status==='TAXI_SQUAD'||status==='TAXI')return 'Taxi';
  return '';
 }
 function eligibleBench(players){return (players||[]).filter(p=>!reserveLabel(p))}
 function playerLive(p){return !reserveLabel(p)&&(p.seconds>0||p.gameStatus?.startsWith('Awaiting'))&&p.gameStatus!=='Pregame'&&p.gameStatus!=='Final'&&p.gameStatus!=='Bye'&&(!!p.gameStatus||p.seconds<3600)}
 // Join the history popup to the score region so crossing into it never
 // enters the adjacent Mins Rem trigger, even at fractional browser zoom.
 function historyPopupLeft(bounds,matchupLeft,width,viewport){
  const edge=Math.floor(Math.min(bounds.right,matchupLeft))-1;
  const left=edge+width<=viewport-8?edge:bounds.left-width+1;
  return Math.max(8,Math.min(left,viewport-width-8));
 }
 function currentOpponent(p,view,report){
  const code=report?.games?.[view.week]?.[p.nflTeam]?.[0];
  if(!code)return null;
  return {code,label:code.startsWith('@')?code:'vs. '+code};
 }
 function matchupMarkup(p,view,report){
  const game=report.games[view.week]?.[p.nflTeam];
  if(!game)return 'No matchup available.';
  const [opponent,weather]=game;
  const position=escape(p.position),team=opponent.replace(/^@/,'');
  const stats=report.allowed[team]?.[p.position];
  const forecast=weather==='Dome'?'Dome':/^https?:\/\/www\.weather\.com\/weather\/tenday\/l\/\w+$/.test(weather)?
   `<a data-game-weather href="${escape(weather)}" target="_blank" rel="noopener noreferrer" style="color:inherit;text-decoration:underline">Game weather ↗</a>`:'Weather unavailable';
  const rates=Object.values(report.allowed).map(row=>row[p.position]?.[1]).filter(Number.isFinite);
  const average=rates.length===32?Number((rates.reduce((sum,v)=>sum+v,0)/32).toFixed(1)):null;
  // Reverse the standings gradient because #1 allows the fewest points.
  const tone=rank=>{
   const hue=120*(rank-1)/31;
   return `light-dark(hsl(${hue} 65% 28%),hsl(${hue} 68% 72%))`;
  };
  const row=(label,value,color)=>`<dt>${label}</dt><dd style="color:${color}">${value}</dd>`;
  let allowed='Points allowed unavailable.';
  if(stats){
   const delta=stats[1]-average;
   allowed=`<dl class="wm-allowed">
    ${row('Total',`${stats[0].toFixed(1)} (#${stats[2]})`,tone(stats[2]))}
    ${row('Per game',`${stats[1].toFixed(1)} (#${stats[3]})`,tone(stats[3]))}
    ${average===null?'':row(`vs. NFL avg. (${average.toFixed(1)})`,`${delta>0?'+':''}${delta.toFixed(1)} PPG`,tone(stats[3]))}
   </dl>`;
  }
  return `<div class="wm-matchup">
   <div><strong>${escape(p.nflTeam)} ${opponent.startsWith('@')?'':'vs. '}${escape(opponent)}</strong><span>Week ${view.week}</span></div>
   <b>${escape(team)} points allowed to ${position}</b>
   ${allowed}
   <div><span>Through Week ${report.through}</span><span>${forecast}</span></div>
  </div>`;
 }
 function usePlayerHistory(p,final,now){
  return !final && Number(p.kickoff)*1000>now &&
   (p.gameStatus==='Pregame'||(!p.gameStatus&&(p.nflGamePhase==='pregame'||playerToPlay(p))));
 }
 function playerNewsUrl(league,season,pid){
  const leagueSite=league==='ADL'?'www46':'www43';
  const news=new URL(`https://${leagueSite}.myfantasyleague.com/${season}/news_articles`);
  news.search=new URLSearchParams({L:league==='ADL'?'60206':'22686',PLAYERS:pid,PROJSRC:'mfl'});
  return news;
 }
 function playerToPlay(p){return !reserveLabel(p)&&p.seconds>0&&(p.gameStatus==='Pregame'||(!p.gameStatus&&p.seconds>=3600))}
 function teamProgress(t){if(!Array.isArray(t.starters))return {completed:t.completed||0,playing:t.playing||0,yet:t.yet||0,seconds:t.seconds||0};return {completed:t.starters.filter(p=>p.gameStatus==='Final').length,playing:t.starters.filter(playerLive).length,yet:t.starters.filter(playerToPlay).length,seconds:t.starters.reduce((n,p)=>n+Number(p.seconds||0),0)}}
 function activityMarkup(t,clubs,split=false){const p=teamProgress(t);if(matchupDone([t])||(p.completed>0&&p.playing===0&&p.yet===0))return '<strong style="font:inherit;font-weight:700">FINAL</strong>';if(!matchupLive(clubs))return `<span>${p.completed} Completed</span><span>· ${p.yet} to Play</span>`;if(split)return `<span>${p.playing} Live ${unitOnFieldMarkup(t)} · ${clock((t.starters||[]).filter(playerLive).reduce((n,p)=>n+p.seconds,0))} rem.</span><span>${p.yet} to Play · ${clock((t.starters||[]).filter(playerToPlay).reduce((n,p)=>n+p.seconds,0))} rem.</span>`;return `<span>${p.playing} Live ${unitOnFieldMarkup(t)}</span><span>· ${p.yet} to Play</span><span>· ${clock(p.seconds)} rem.</span>`}
 function matchupLive(clubs){return clubs.some(t=>teamProgress(t).playing>0)}
 function playerUnavailableForLiveDisplay(p){return ['H','S','O','I','IR','IR-R','IR-PUP','IR-NFI','PUP','NFI'].includes(String(p.injuryStatus||'').trim().toUpperCase())}
 function playerOnField(p){return !playerUnavailableForLiveDisplay(p)&&playerLive(p)&&p.unitOnField===true&&['QB','RB','WR','TE','DT','DE','DL','EDGE','LB','CB','S','DB'].includes(p.position)&&!['halftime','between_periods','awaiting_overtime','awaiting_final'].includes(p.nflGamePhase)&&!(/^(Halftime|Awaiting|Between)/).test(p.gameStatus||'')}
 function playerOnFieldBall(p){return playerOnField(p)?'<svg class="gm-live-unit-ball" width="12" height="9" viewBox="0 0 20 14" role="img" aria-label="Unit on field" style="vertical-align:-1px;margin-right:4px"><title>Player’s unit is on field</title><path d="M1 7Q10-5 19 7Q10 19 1 7Z" fill="#87512f"/><path d="M5 7h10M8 5v4m4-4v4" fill="none" stroke="#fff" stroke-width="1.3"/></svg>':''}
 function unitOnFieldProgress(t){const live=(t.starters||[]).filter(playerLive).filter(p=>['QB','RB','WR','TE','DT','DE','DL','EDGE','LB','CB','S','DB'].includes(p.position));return {count:live.filter(playerOnField).length,unknown:live.filter(p=>p.unitOnField==null).length}}
 function unitOnFieldMarkup(t){const p=unitOnFieldProgress(t);return `<span class="gm-live-on-field" title="On field means their NFL unit: offense with possession, defense without possession. Kickers and punters are excluded. Zero can mean a paused game, the other unit on field, or unavailable possession; snapshots keep these states separate.">[${p.count} on Field]</span>`}
 function bonusPercentages(p){if(!p)return null;const raw=[p.win,p.tie,p.loss].map(v=>100*v),rounded=raw.map(Math.floor),order=[0,1,2].sort((a,b)=>(raw[b]-rounded[b])-(raw[a]-rounded[a])||a-b);const rest=100-rounded.reduce((a,b)=>a+b,0);for(let k=0;k<rest;k++)rounded[order[k%3]]++;return rounded}
 function matchingScoringDetails(p,week){const d=p.scoringDetails;if(d?.week!==week||!Number.isFinite(Number(d.total))||!Array.isArray(d.rows))return null;const total=Number(d.total),sum=d.rows.reduce((n,r)=>n+Number(r.points),0);return Math.abs(total-Number(p.score))<.05&&Math.abs(sum-total)<.05?d:null}
 function hoverBreakdown(p,source,clubId,samples){
  const direct=matchingScoringDetails(p,source.week);
  if(direct||p.scoringDetails?.week===source.week||!p.score||!source.league||!source.season||!source.week)return direct;
  for(const sample of samples){
   if(sample?.league!==source.league||sample.season!==source.season||sample.week!==source.week)continue;
   const team=sample.teams?.find(t=>t.id===clubId);
   const player=team&&[...(team.starters||[]),...(team.bench||[])].find(x=>x.id===p.id);
   if(player?.scoringDetails?.week!==source.week)continue;
   if(player.score!==p.score||!matchingScoringDetails(player,source.week))return null;
   return player.scoringDetails;
  }
  return null;
 }
 function sameStatsRegion(a,b){const x=a?.closest?.('[data-live-stats]'),y=b?.closest?.('[data-live-stats]');return !!x&&!!y&&x.dataset.matchup===y.dataset.matchup&&x.dataset.liveStats===y.dataset.liveStats&&x.closest('tr')===y.closest('tr');}
 function liveApWeeks(s,id,panel,outlook=null,endOverride=null){
  const start=panel==='season'?1:3*Math.floor((s.week-1)/3)+1,end=endOverride??(panel==='season'?12:start+2),history=new Map((s.completed||[]).map(w=>[Number(w.week),w.teams])),out=[];
  const finished=matchupDone(s.teams)||s.final===true||(s.teams.every(t=>!Array.isArray(t.starters))&&outlook?.through>=s.week);
  function actual(teams,week){const ap=allPlay(teams),t=teams.find(t=>t.id===id);if(!t)return;const values=teams.map(t=>({...t,ap:ap[t.id].ap})),tie=values.filter(v=>v.ap===ap[id].ap&&v.score===t.score),complete=tie.every(v=>v.potential!=null),better=v=>v.ap>ap[id].ap||(v.ap===ap[id].ap&&(v.score>t.score||(v.score===t.score&&complete&&v.potential>t.potential))),equal=v=>v.ap===ap[id].ap&&v.score===t.score&&(!complete||v.potential===t.potential);out.push({week,projected:false,live:week===s.week&&weekStarted(s)&&!finished,current:week===s.week,ap:ap[id].ap,record:ap[id].w+'-'+ap[id].l+'-'+ap[id].t,points:t.score,rank:1+values.filter(better).length,tied:values.filter(equal).length>1});}
  for(let week=start;week<=end;week++){
   if(week<s.week){const teams=history.get(week);if(teams)actual(teams,week);else out.push({week,missing:true});continue;}
   if(week===s.week)actual(s.teams,week);
   if(week===s.week&&finished)continue;
   if(s.forecastsPending){out.push({week,projected:true,missing:true});continue;}
   if(week===s.week){const projected=s.teams.map(t=>({...t,score:t.projectedScore??t.score})),before=out.length;actual(projected,week);const row=out[out.length-1];if(out.length>before){row.projected=true;row.live=false;row.source='Current projected scores ranked against all league teams';}continue;}
   const values=(outlook?.rows||[]).map(t=>{const q=t.events?.find(e=>e.event==='Q'+Math.ceil(week/3)),n=q?Math.max(0,q.end-Math.max(outlook.through,q.start-1)):0;return {id:t.id,ap:n?(q.projected_ap-q.ap)/n:null,points:outlook.means?.[t.id]};}).filter(t=>Number.isFinite(t.ap)&&Number.isFinite(t.points)),t=values.find(t=>t.id===id);
   out.push(t?{week,projected:true,ap:t.ap,points:t.points,rank:1+values.filter(v=>v.ap>t.ap+1e-9).length,tied:values.filter(v=>Math.abs(v.ap-t.ap)<1e-9).length>1,source:'Published quarter outlook: expected weekly APW and average future PF, matching quarter breakdowns'}:{week,projected:true,missing:true});
  }
  return {start,end,rows:out};
 }
 function projectedPointsStanding(teams,id,conferences={},final=false){
  const value=t=>{const v=final?t.pregameProjectedScore:t.projectedScore;return v==null||v===''||!Number.isFinite(Number(v))?null:Math.round(Number(v)*10)},rows=(teams||[]).map(t=>({id:t.id,value:value(t)})).filter(t=>t.value!==null),team=rows.find(t=>t.id===id);if(!team)return null;
  const rank=1+rows.filter(t=>t.value>team.value).length,tied=rows.filter(t=>t.value===team.value).length>1,conference=conferences[id],group=['NFC','AFC'].includes(conference)?rows.filter(t=>conferences[t.id]===conference):[];
  return {rank,total:rows.length,tied,conference,conferenceLeader:group.length>0&&team.value===Math.max(...group.map(t=>t.value))};
 }
 function projectedPointsMarkup(t,teams,conferences={},final=false,compact=false,moneyPlacement='inside'){
  const s=projectedPointsStanding(teams,t.id,conferences,final);if(!s)return '';const n=s.rank,suffix=n%100>=11&&n%100<=13?'th':({1:'st',2:'nd',3:'rd'}[n%10]||'th'),label=(s.tied&&!compact?'T-':'')+n+suffix,hue=120*(s.total-s.rank)/Math.max(1,s.total-1);
  const money=s.conferenceLeader?`<span style="color:light-dark(#218447,#71d991);${compact?'font:inherit':moneyPlacement==='outside'?'font-size:11px;font-weight:800':'font-size:13px;font-weight:750'}" role="img" aria-label="${s.conference} projected weekly scoring leader" title="${s.conference} projected weekly scoring leader">$</span>`:'';
  return `<span class="wm-projected-standing" style="display:inline-flex;align-items:baseline;gap:4px;margin-left:${compact?0:5}px;white-space:nowrap;${compact?'font:inherit':'font-size:11px;font-weight:600'}"><span style="color:light-dark(hsl(${hue} 65% 28%),hsl(${hue} 68% 72%))" title="${final?'Pregame projected':'Projected'} points rank among ${s.total} league teams${s.tied?'; tied at displayed precision':''}">(${label}${moneyPlacement==='inside'?money:''})</span>${moneyPlacement==='outside'&&money?' '+money:''}</span>`;
 }
 function weeklyMoneyLeaders(rows,conferences){const leaders=new Set();for(const conf of ['NFC','AFC']){const teams=rows.filter(t=>conferences[t.id]===conf);if(!teams.length)continue;const best=Math.max(...teams.map(t=>t.weekly.ap));for(const t of teams)if(t.weekly.ap===best)leaders.add(t.id)}return leaders}
 function allPlay(teams){return Object.fromEntries(teams.map(t=>{let w=0,l=0,ties=0;for(const other of teams)if(t.id!==other.id){if(t.score>other.score)w++;else if(t.score<other.score)l++;else ties++}return [t.id,{w,l,t:ties,ap:w+ties/2}]}))}
 function standings(snapshot,seasonRace=false,projected=false){
  if(projected)snapshot={...snapshot,teams:snapshot.teams.map(t=>({...t,score:t.projectedScore??t.score,potential:'projectedPotential' in t?t.projectedPotential:t.potential}))};
  if(snapshot.teams.length!==32||new Set(snapshot.teams.map(t=>t.id)).size!==32)throw Error('Live scoring is missing teams');
  const week=snapshot.week,start=seasonRace?1:3*Math.floor((week-1)/3)+1,history=new Map(snapshot.completed.map(w=>[w.week,w.teams]));history.set(week,snapshot.teams);
  const result=snapshot.teams.map(t=>({...t,w:0,l:0,t:0,ap:0,points:0,potentialTotal:0})),byId=Object.fromEntries(result.map(t=>[t.id,t]));
  for(let w=start;w<=week;w++){
   const scores=history.get(w);if(!scores||scores.length!==32)throw Error('Completed-week carry-forward is incomplete');const ap=allPlay(scores);
   for(const t of scores){const r=byId[t.id],a=ap[t.id];r.w+=a.w;r.l+=a.l;r.t+=a.t;r.ap+=a.ap;r.points+=Math.round(t.score*1e6);r.potentialTotal=r.potentialTotal===null||t.potential===null?null:r.potentialTotal+Math.round(t.potential*1e6)}
  }
  // If any potential value is unavailable at an APW/PF tie, keep that whole tie
  // unresolved rather than inventing a franchise-ID tiebreaker.
  const incomplete=new Set(result.filter(r=>r.potentialTotal===null).map(r=>r.ap+':'+r.points));
  const compare=(a,b)=>b.ap-a.ap||b.points-a.points||(incomplete.has(a.ap+':'+a.points)?0:b.potentialTotal-a.potentialTotal);
  result.sort((a,b)=>compare(a,b)||a.id.localeCompare(b.id));
  for(const r of result){r.rank=1+result.filter(o=>compare(o,r)<0).length;r.rankEnd=r.rank+result.filter(o=>compare(o,r)===0).length-1;r.weekly=allPlay(snapshot.teams)[r.id];r.result=r.rankEnd<=15?'Win':r.rank>=16&&r.rankEnd<=17?'Tie':r.rank>=18?'Loss':'Tied at cutoff'}
  for(const r of result)r.points/=1e6;
  return {rows:result,start,week,winCutoff:(result[14].ap+result[15].ap)/2,tieCutoff:(result[16].ap+result[17].ap)/2};
 }
 function nflScoreMarkup(p,includeFinal=false){
  const final=p.gameStatus==='Final';
  if((!(includeFinal&&final)&&!playerLive(p))||!Array.isArray(p.nflScoreboard)||p.nflScoreboard.length!==2)return '';
  const teams=p.nflScoreboard;if(teams.some(t=>!(/^[A-Z]{2,4}$/).test(t.team)||!Number.isInteger(t.score)||t.score<0))return '';
  const ball=team=>`<svg class="gm-live-possession" width="10" height="8" viewBox="0 0 20 14" role="img" aria-label="${team} has possession" style="vertical-align:-1px;margin-right:2px"><title>${team} has possession</title><path d="M1 7Q10-5 19 7Q10 19 1 7Z" fill="#87512f"/><path d="M5 7h10M8 5v4m4-4v4" fill="none" stroke="#fff" stroke-width="1.3"/></svg>`;
  return `<span class="gm-live-nfl-score" style="display:block;font-size:10px;font-weight:400;line-height:1.35;white-space:nowrap">${teams.map(t=>`<span${final&&t.score>Math.min(...teams.map(o=>o.score))?' style="font-weight:700"':''}>${!final&&t.possession?ball(t.team):''}${t.team} ${t.score}</span>`).join(' · ')}</span>`;
 }
 // MFL-confirmed default copies in snapshots predating lineupDefaulted.
 const archivedDefaultCopies=new Set([]);
 function submissionMarkup(team){
  const copied=team.lineupDefaulted??archivedDefaultCopies.has(team.id+'|'+team.lineupSubmittedAt);
  if(copied)return '<span style="color:light-dark(#b42318,#ff8a80)">Lineup Not Submitted</span>';
  return 'Lineup Submitted: '+escape(submissionTime(team.lineupSubmittedAt));
 }
 function submissionTime(value){if(!value)return 'Not available';const date=new Date(value);if(Number.isNaN(date.getTime()))return 'Not available';const parts=Object.fromEntries(new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',weekday:'short',month:'short',day:'numeric',hour:'numeric',minute:'2-digit',hour12:true}).formatToParts(date).map(p=>[p.type,p.value]));return `${parts.weekday} ${parts.month} ${parts.day} ${parts.hour}:${parts.minute} ${parts.dayPeriod.toLowerCase()} ET`;}
 const LINEUP_RULES={"count":21,"positions":{"QB":[1,1],"RB":[1,2],"WR":[2,4],"TE":[1,2],"PK":[1,1],"PN":[1,1],"DT":[2,3],"DE":[2,3],"LB":[1,3],"CB":[2,4],"S":[2,3]},"groups":{"offensive":{"positions":["QB","RB","WR","TE"],"total":7},"defensive":{"positions":["DT","DE","LB","CB","S"],"total":12}}};
 function lineupEfficiency(team,startedOnly=false,finishedOnly=false){
  const starters=team.starters||[], starting=new Set(starters.map(p=>p.id));
  const score=p=>Number(p.score)||0;
  const started=p=>p.gameStatus==='Final'||(!finishedOnly&&playerLive(p));
  const fixed=p=>startedOnly&&starting.has(p.id)&&!started(p);
  const byPoints=(a,b)=>Number(fixed(b))-Number(fixed(a))||score(b)-score(a)||Number(starting.has(b.id))-Number(starting.has(a.id))||String(a.id).localeCompare(String(b.id));
  const roster=[...new Map([...starters,...eligibleBench(team.bench)].map(p=>[p.id,p])).values()];
  const official=startedOnly?null:team.optimalLineup;
  const optimalIds=new Set(official?.ids||[]);
  const units=[...Object.values(LINEUP_RULES.groups),{positions:['PK'],total:1},{positions:['PN'],total:1}];
  const swaps=[];let potential=Number(team.scoreAdjustment)||0,complete=true;
  for(const {positions,total} of units){
   let chosen=[];const flex=[];
   for(const pos of positions){
    const candidates=roster.filter(p=>p.position===pos&&(!startedOnly||starting.has(p.id)||started(p))&&(starting.has(p.id)||score(p)!==0||(p.gameStatus!=='Bye'&&!['H','S','O','I','IR','PUP','NFI'].includes(p.injuryStatus)))).sort(byPoints);
    const [min,max]=LINEUP_RULES.positions[pos];
    if(candidates.length<min)complete=false;
    chosen.push(...candidates.slice(0,min));flex.push(...candidates.slice(min,max));
   }
   chosen.push(...flex.sort(byPoints).slice(0,total-chosen.length));
   if(official)chosen=roster.filter(p=>positions.includes(p.position)&&optimalIds.has(p.id));
   if(chosen.length!==total)complete=false;
   potential+=chosen.reduce((n,p)=>n+score(p),0);
   const selected=new Set(chosen.map(p=>p.id));
   const out=starters.filter(p=>positions.includes(p.position)&&!selected.has(p.id)).sort(byPoints);
   const incoming=chosen.filter(p=>!starting.has(p.id)).sort(byPoints);
   const pair=(p,index)=>swaps.push({up:p,down:index<0?null:out.splice(index,1)[0]});
   const unmatched=[];
   for(const p of incoming){const index=out.findIndex(q=>q.position===p.position);if(index>=0)pair(p,index);else unmatched.push(p);}
   for(const p of unmatched)pair(p,out.length?0:-1);
   for(const p of out)swaps.push({up:null,down:p});
  }
  if(official){potential=official.points;complete=true;}
  const unitPoints=unit=>starters.filter(p=>LINEUP_RULES.groups[unit].positions.includes(p.position)).reduce((n,p)=>n+score(p),0);
  const special=starters.filter(p=>['PK','PN'].includes(p.position)).reduce((n,p)=>n+score(p),0);
  return {special,offense:unitPoints('offensive'),defense:unitPoints('defensive'),potential:complete?potential:null,efficiency:complete&&potential>0?100*team.score/potential:null,swaps};
 }

 function activeLineup(players=[]){
  // Mirrors commissioner_alerts.R: position bounds, group totals, then minimum-first flex shortages.
  const rules=LINEUP_RULES,counts=Object.fromEntries(Object.keys(rules.positions).map(p=>[p,0]));
  const activePlayers=players.filter(p=>String(p.gameStatus||'').toLowerCase()!=='bye'&&!['H','S','O','I','IR','IR-R','IR-PUP','IR-NFI','PUP','NFI'].includes(String(p.injuryStatus||'').trim().toUpperCase()));
  let unknown=0;for(const p of activePlayers){const pos=String(p.position||'').toUpperCase();if(pos in counts)counts[pos]++;else unknown++;}
  const needs=[],corrections=[],adjusted={...counts};
  for(const [pos,[min,max]] of Object.entries(rules.positions)){
   if(counts[pos]<min){needs.push(`${min-counts[pos]} ${pos}`);adjusted[pos]=min;}
   if(counts[pos]>max)corrections.push(`remove ${counts[pos]-max} excess ${pos}`);
  }
  for(const [group,{positions,total}] of Object.entries(rules.groups)){
   const count=positions.reduce((n,p)=>n+counts[p],0),remaining=total-positions.reduce((n,p)=>n+adjusted[p],0);
   if(remaining>0){const eligible=positions.filter(p=>adjusted[p]<rules.positions[p][1]);needs.push(`${remaining} ${eligible.join('/')}`);}
   if(count>total)corrections.push(`remove ${count-total} excess ${group} starter${count-total===1?'':'s'}`);
  }
  if(unknown)corrections.push(`verify ${unknown} unrecognized position${unknown===1?'':'s'}`);
  const active=activePlayers.length,complete=players.length===rules.count&&active===rules.count&&!needs.length&&!corrections.length;
  if(!complete&&!needs.length&&!corrections.length)corrections.push('remove unavailable or extra submitted starters');
  return {active,complete,needs,corrections};
 }
 function weekStarted(data,now=Date.now()){return !!data&&(data.final===true||matchupStarted((data.teams||[]).map(t=>({starters:[...(t.starters||[]),...eligibleBench(t.bench)]})),now))}
 function matchupStarted(teams,now=Date.now()){
  return teams.some(t=>(t.starters||[]).some(p=>p.gameStatus!=='Bye'&&(p.gameStatus==='Final'||/^(?:[1-4]Q|OT|Awaiting|Halftime|Live)/.test(p.gameStatus||'')||(Number(p.kickoff)>0&&Number(p.kickoff)*1000<=now))));
 }
 const mflAbbreviations={"0001":"DAL","0002":"NYG","0003":"PHI","0004":"WAS","0005":"CHI","0006":"DET","0007":"GBP","0008":"MIN","0009":"ATL","0010":"CAR","0011":"NOS","0012":"TBB","0013":"ARI","0014":"LAR","0015":"SFO","0016":"SEA","0017":"BUF","0018":"MIA","0019":"NEP","0020":"NYJ","0021":"BAL","0022":"CIN","0023":"CLE","0024":"PIT","0025":"HOU","0026":"IND","0027":"JAC","0028":"TEN","0029":"DEN","0030":"KCC","0031":"LVR","0032":"LAC"};
 function teamAbbr(t){return mflAbbreviations[t.id]||t.abbrev||t.name;}

 function matchupDone(clubs){if(clubs.some(t=>!t))return false;const ps=clubs.flatMap(t=>t.starters||[]);return ps.length>0&&ps.every(p=>p.gameStatus==='Final'||p.gameStatus==='Bye')}
 // BEGIN GENERATED LIVE DISPLAY POLICY
 const liveDisplayPolicy=Object.freeze({"lowCutoff":0.0005,"highCutoff":0.9995,"lowLabel":"0.1%","highLabel":"99.9%","tieMinimumExclusive":0.01,"version":"2026-11-15.1"});
 // END GENERATED LIVE DISPLAY POLICY
 function probabilityText(p,done=false){return p==null?'—':p===0?'0%':p===1?'100%':!done&&p<liveDisplayPolicy.lowCutoff?liveDisplayPolicy.lowLabel:!done&&p>liveDisplayPolicy.highCutoff?liveDisplayPolicy.highLabel:(100*p).toFixed(1).replace(/^(0|100)\.0$/, '$1')+'%'}
 function tieMarkup(p){return p?.tie>liveDisplayPolicy.tieMinimumExclusive?`<small class="gm-h2h-tie">Tie ${(100*p.tie).toFixed(1)}%</small>`:''}
 // The simulator ID can stay fixed across pregame recalibrations. Compare
 // the actual weekly fits before allowing a newer poll to replace a release.
 function sameCalibration(base,live){
  const expected=base?.liveProbabilityModel?.pregameCalibration;
  if(!expected)return true;
  const incoming=live?.liveProbabilityModel?.pregameCalibration;
  const day=Number(base.season)*100+Number(base.week);
  function equal(a,b){
   if(a===b)return true;
   if(!a||!b||typeof a!=='object'||typeof b!=='object')return false;
   const keys=Object.keys(a);
   return keys.length===Object.keys(b).length&&keys.every(k=>equal(a[k],b[k]));
  }
  return ['candidateBWeeks','modelAWeeks'].every(key=>{
   const fits=expected[key];
   if(!fits)return true;
   const week=Math.max(...Object.keys(fits).map(Number).filter(n=>n<=day));
   return !Number.isFinite(week)||equal(fits[week],incoming?.[key]?.[week]);
  });
 }
 // A settled Sunday snapshot can stay useful overnight. Once play is in
 // progress, only a recent read is safe to show while the next one loads.
 function recentScore(data,now=Date.now()){
  const age=now-Date.parse(data?.fetchedAt);
  if(!Number.isFinite(age)||age< -60000||age>6*3600000)return false;
  if(age<=5*60000)return true;
  // A scoreboard final cannot extend the lifetime of MFL fantasy scores.
  if(data.unverifiedFinalScores)return false;
  return !data.teams.some(t=>(t.starters||[]).some(p=>
   p.gameStatus!=='Bye'&&p.gameStatus!=='Final'&&p.kickoff>0&&p.kickoff*1000<=now&&
   !playerUnavailableForLiveDisplay(p)));
 }
 function completeGamedayForecast(data,base=null){
  if(!sameCalibration(base,data))return false;
  return !data?.forecastsPending&&!data?.liveProbabilityUnavailable&&!!data?.liveProbabilityModel&&
   data.teams?.length===32&&new Set(data.teams.map(t=>t.id)).size===32&&
   data.teams.every(t=>Number.isFinite(t.projectedScore)&&Array.isArray(t.starters)&&
    t.starters.every(p=>Number.isFinite(p.liveProjection))&&
    (t.opponentIds||[]).every(id=>Number.isFinite(t.liveMatchups?.[id]?.win)));
 }
 function sameOpponents(a,b){
  return JSON.stringify([...(a?.opponentIds||[])].sort())===JSON.stringify([...(b?.opponentIds||[])].sort());
 }
 function recoverySchedule(base,fresh,context=fresh){
  const teams=new Map(fresh.teams.map(t=>[t.id,t]));
  const schedule=new Map(context.teams.map(t=>[t.id,t]));
  const bank=t=>JSON.stringify(Object.entries(t?.postseasonWin?.banked||{}).sort());
  if(base.teams.every(t=>sameOpponents(t,teams.get(t.id))&&bank(t)===bank(schedule.get(t.id))))return base;
  // The corrected matchup page owns the schedule during a scores-only read.
  // Never carry probabilities or banked points over to a different opponent.
  return {...base,rerunSchedule:true,teams:base.teams.map(t=>{
   const current=teams.get(t.id);
   if(!current||!Array.isArray(current.opponentIds)||current.opponentIds.some(id=>
      id===t.id||!teams.get(id)?.opponentIds?.includes(t.id)))throw Error('Incomplete corrected schedule');
   return {...t,opponentIds:current.opponentIds,liveMatchups:{},
     postseasonWin:schedule.get(t.id)?.postseasonWin};
  })};
 }
 function overlayIssue(data,live){
  if(!data||!live)return 'No matchup or live snapshot yet';
  if(data.final)return 'Matchup archive is final';
  if(live.publicationGeneratedAt&&Date.parse(live.publicationGeneratedAt)<Date.parse(data.generatedAt))
   return 'Forecast predates the corrected publication';
  if(live.week!==data.week||live.league!==data.league||live.season!==data.season)return 'Week, league or season differs';
  if(live.liveProbabilityModel?.id!==data.modelId)return 'Forecast model differs';
  if(!sameCalibration(data,live))return 'Pregame calibration differs';
  if(!Number.isFinite(Date.parse(live.fetchedAt)))return 'Invalid live snapshot timestamp';
  if(Date.parse(live.fetchedAt)<Date.parse(data.fetchedAt))return 'Older than displayed matchup';
  return '';
 }
 function canOverlay(data,live){return !overlayIssue(data,live);}
 function bonusView(s){return s?.week>12?s.bonusSnapshot:s}
 function injuryCode(status){
  const code=String(status||'').trim().toUpperCase();
  return ({QUESTIONABLE:'Q',DOUBTFUL:'D',PROBABLE:'P',OUT:'O',SUSPENDED:'S',HOLDOUT:'H','HOLD OUT':'H',INACTIVE:'I',ACTIVE:'',HEALTHY:''})[code]??code;
 }
 function injuryBadge(status){
  const code=injuryCode(status);
  return /^(?:IR(?:[- ].*)?|PUP|NFI|INJURED RESERVE.*|INACTIVE)$/.test(code)?'I':code;
 }
 function applyMflRefresh(prior,fresh,refreshGamedayProjection=false){
  if(!prior||fresh.league!==prior.league||fresh.season!==prior.season||fresh.week!==prior.week||fresh.teams?.length!==32||fresh.rosters?.length!==32||!Number.isFinite(Date.parse(fresh.checkedAt)))throw Error('Incomplete or mismatched MFL refresh');
  const injuries=fresh.injuries??prior.injuries;
  const known=new Map(prior.teams.flatMap(t=>[...(t.starters||[]),...(t.bench||[])]).map(p=>[p.id,p])),live=new Map(fresh.teams.map(t=>[t.id,t])),rosters=new Map(fresh.rosters.map(t=>[t.id,t]));
  const teams=prior.teams.map(t=>{
   const feed=live.get(t.id),roster=rosters.get(t.id);if(!feed||!roster)throw Error('Missing team in MFL refresh');
   const old=new Map([...(t.starters||[]),...(t.bench||[])].map(p=>[p.id,p])),reported=new Map(feed.players.map(p=>[p.id,p])),owned=new Map(roster.players.map(p=>[p.id,p.status]));
   if(feed.players.some(p=>p.status==='starter'&&!owned.has(p.id)))throw Error('MFL lineup and roster changed during refresh; please retry');
   const starters=[],bench=[];
   for(const [id,rosterStatus] of owned){const p=reported.get(id),previous=old.get(id)||known.get(id)||prior.cachedPlayers?.get(id),meta=fresh.profiles[id];if(!meta&&!previous)throw Error('MFL player identity missing');
    const detail=fresh.scoringDetails?.[id],score=detail?.total??p?.score??fresh.scores?.[id]??0,seconds=p?.gameSecondsRemaining??previous?.seconds??0;
    let gameStatus=previous?.gameStatus||'Pregame';if(seconds!==previous?.seconds)gameStatus=seconds<=0?'Awaiting final status':seconds>=3600?'Pregame':(4-Math.floor((seconds-1)/900))+'Q '+clock(seconds-(4-(4-Math.floor((seconds-1)/900)))*900);
    const injury=injuries?{injuryStatus:injuryCode(injuries[id]?.status),injuryDetails:injuries[id]?.details||''}:{};
    const player={...previous,...injury,id,rosterStatus,name:meta?.name||previous?.name||id,position:meta?.position||previous?.position||'',nflTeam:meta?.team||previous?.nflTeam||'',score,seconds,gameStatus,mflReportedScore:p?.score??null,scoreSource:detail?'MFL live raw stats':'MFL liveScoring',scoreUpdatedAt:detail?.sourceUpdatedAt??fresh.scoresCheckedAt,scoringDetails:detail||null};
    const reserve=reserveLabel(player);
    if(reserve){
     if(p?.status==='starter')throw Error('MFL lineup and roster disagree on reserve eligibility');
     bench.push({...player,gameStatus:reserve,seconds:0,projectionSeconds:0,liveProjection:null,
      unitOnField:false,nflGamePhase:null,nflScoreboard:[]});
     continue;
    }
    if(seconds!==previous?.seconds){player.unitOnField=false;player.nflGamePhase=null;}
    if(refreshGamedayProjection){
     const sameInputs=gameStatus===previous?.gameStatus&&seconds===previous?.seconds&&score===previous?.score&&
      injuryCode(player.injuryStatus)===injuryCode(previous?.injuryStatus)&&player.nflTeam===previous?.nflTeam&&player.position===previous?.position;
     player.liveProjection=gameStatus==='Final'?score:sameInputs&&Number.isFinite(previous?.liveProjection)?previous.liveProjection:null;
    }
    (p?.status==='starter'?starters:bench).push(player);
   }
   const changed=[...starters.map(p=>p.id)].sort().join(',')!==[...(t.starters||[]).map(p=>p.id)].sort().join(',');
   // Aggregate only when every current starter has a usable projection.
   // A complete collector snapshot supplies the simulation-based odds.
   return {...t,starters,bench,score:Math.round(starters.reduce((s,p)=>s+p.score,0)*10)/10,mflReportedScore:feed.score,lineupDefaulted:changed?false:t.lineupDefaulted,lineupSubmittedAt:changed?null:t.lineupSubmittedAt,projectedScore:refreshGamedayProjection&&starters.length&&starters.every(p=>Number.isFinite(p.liveProjection))?starters.reduce((sum,p)=>sum+p.liveProjection,0):null,projectedPotential:null,liveMatchups:{},postseasonWin:null,liveBonusProbabilities:{},forecastsPending:true,potential:null,potentialComplete:false};
  });
  return {...prior,teams,injuries,injuriesCheckedAt:fresh.injuriesCheckedAt??prior.injuriesCheckedAt,fetchedAt:fresh.checkedAt,scoresCheckedAt:fresh.scoresCheckedAt,lineupsCheckedAt:fresh.lineupsCheckedAt,forecastAsOf:prior.forecastAsOf||prior.fetchedAt,forecastsPending:true,manualFreshAt:fresh.checkedAt,liveProbabilityUnavailable:true,liveBonusProbabilityBasis:null,source:fresh.source};
 }
 // Only automatic forecast reads back off. Keep reading publications and
 // checking independent score evidence during a provider outage.
 let outageKey='', retryAt=0, delayMs=0;
 async function readGamedayForecast(base,fetcher=fetch,manual=false){
  const key=JSON.stringify([base.league,base.season,base.week,base.generatedAt]);
  if(!manual&&key===outageKey&&Date.now()<retryAt)
   throw Object.assign(Error('Forecast retry pending'),{forecastStatus:503});
  try{
   const result=await (manual?fetchForecast(base,fetcher):readWatchBackup(base,fetcher));
   outageKey='';retryAt=delayMs=0;
   return result;
  }catch(e){
   if(e.forecastStatus===503){
    delayMs=key===outageKey?Math.min(300000,delayMs*2):60000;
    outageKey=key;retryAt=Date.now()+delayMs;
   }
   throw e;
  }
 }
 // Automatic recovery uses the second public Watch file. Never invoke
 // hosted compute on a timer, tab activation, or failed publication read.
 async function readWatchBackup(base,fetcher){
  const unavailable=()=>Object.assign(Error('Waiting for fresh Watch forecast'),{forecastStatus:503});
  if(!['ADL','FAFL'].includes(base.league))throw unavailable();
  let data;
  try{
   const url='https://raw.githubusercontent.com/TheMathNinja/'+base.league+
    '-GM-Dashboard/live-bonus-watch/live.json?minute='+Math.floor(Date.now()/60000);
   const res=await fetcher(url,{signal:AbortSignal.timeout(6000)});
   if(!res.ok)throw unavailable();
   data=await res.json();
  }catch{throw unavailable()}
  const model=base.liveProbabilityModel?.id??base.modelId;
  if(data?.league!==base.league||data.season!==base.season||data.week!==base.week||
     !completeGamedayForecast(data,base)||!recentScore(data)||
     (model&&data.liveProbabilityModel.id!==model)||
     Date.parse(data.fetchedAt)<Date.parse(base.fetchedAt)||
     Date.now()-Date.parse(data.fetchedAt)>90000)throw unavailable();
  return data;
 }
 async function fetchForecast(base,fetcher){
  const url='https://'+base.league.toLowerCase()+'-gameday-forecast.vercel.app/api/forecast?'+new URLSearchParams({league:base.league,week:String(base.week)});
  const response=await fetcher(url,{cache:'no-store',signal:AbortSignal.timeout(30000)});
  if(!response.ok)throw Object.assign(Error('Complete forecast temporarily unavailable'),{forecastStatus:response.status});
  const data=await response.json();
  const checked=Date.parse(data.fetchedAt),published=Date.parse(data.publicationGeneratedAt);
  if(!sameCalibration(base,data)||data.league!==base.league||data.season!==base.season||data.week!==base.week||
    !Number.isFinite(checked)||checked<Date.parse(base.fetchedAt)||!Number.isFinite(published)||
    published<Date.parse(base.generatedAt)||!data.liveProbabilityModel||data.liveProbabilityUnavailable||
    (base.liveProbabilityModel?.id&&data.liveProbabilityModel.id!==base.liveProbabilityModel.id)||
    data.teams?.length!==32||new Set(data.teams.map(t=>t.id)).size!==32)
   throw Error('Complete forecast does not match the displayed outlook');
  return data;
 }
 function applyRecovery(base,fresh,patch,local=false){
  if(!patch||patch.base!==base.fetchedAt||patch.league!==fresh.league||patch.week!==fresh.week||
    patch.season!==fresh.season||Math.abs(Date.parse(patch.checked)-Date.parse(fresh.fetchedAt))>90000)return false;
  const rows=Object.entries(patch.updates);
  if(!rows.length)return false;
  for(const [id,row] of rows){
   const team=fresh.teams.find(t=>t.id===id);
   if(!team||Object.keys(row.liveMatchups||{}).some(id=>!team.opponentIds?.includes(id))||
      team.opponentIds?.some(id=>!Number.isFinite(row.liveMatchups?.[id]?.win))||team.score!==row.score||!Number.isFinite(row.total)||row.players.length!==team.starters.length||
      !team.starters.every(p=>row.players.some(([pid,score,value,seconds])=>pid===p.id&&p.score===score&&Number.isFinite(value)&&
        (local?seconds===p.seconds:(p.seconds===0||p.seconds===3600&&p.kickoff*1000>Date.now())))))return false;
  }
  for(const [id,row] of rows){
   const team=fresh.teams.find(t=>t.id===id);
   for(const p of team.starters){
    p.liveProjection=row.players.find(r=>r[0]===p.id)[2];
    if(p.seconds===0||p.seconds===3600)p.gameStatus=p.seconds?'Pregame':'Final';
    p.cachedKickoffEstimate=p.seconds===3600;
   }
   Object.assign(team,{projectedScore:row.total,liveMatchups:row.liveMatchups,postseasonWin:row.postseasonWin});
  }
  fresh.recoveryCheckedAt=patch.checked;
  return true;
 }
 async function recoverChanges(base,fresh,feed){
  if(!base||!feed||base.unverifiedFinalScores||!fresh.teams.some(t=>t.projectedScore==null||
      t.opponentIds?.some(id=>!t.liveMatchups?.[id])))return;
  try{
   if(base.rerunSchedule)throw Error('Recompute corrected matchups locally');
   const url='https://raw.githubusercontent.com/TheMathNinja/'+base.league+'-GM-Dashboard/live-bonus-watch/recovery.json?minute='+Math.floor(Date.now()/60000);
   const res=await fetch(url,{cache:'no-store',signal:AbortSignal.timeout(1200)});
   if(res.ok&&applyRecovery(base,fresh,await res.json()))return;
  }catch{}
  try{
   const worker=new Worker(new URL('../assets/gameday-recovery.js?v=3',location.href));
   const result=await new Promise(resolve=>{
    const stop=value=>{clearTimeout(timer);worker.terminate();resolve(value)};
    const timer=setTimeout(()=>stop(null),12000);
    worker.onmessage=e=>stop(e.data);
    worker.onerror=()=>stop(null);
    const finals=fresh.teams.flatMap(t=>t.starters.filter(p=>p.gameStatus==='Final'&&p.seconds===0).map(p=>p.nflGame));
    worker.postMessage({base,feed,finals,leads:fresh.recoveryLeads});
   });
   applyRecovery(base,fresh,result,true);
  }catch{}
 }
 async function readMflRefresh(base,fetcher=fetch,refreshGamedayProjection=false,recover=false,capture=null){
  const r=await fetcher('https://mfl-live-refresh.fili-mikey.chatgpt.site/live?'+new URLSearchParams({league:base.league,week:String(base.week),refresh:String(Date.now())}),{cache:'no-store',signal:AbortSignal.timeout(35000)}),fresh=await r.json();if(!r.ok)throw Error(fresh.error||'Fresh MFL scrape unavailable');if(capture)capture(fresh);return recover?emergencyScores(base,fresh):applyMflRefresh(base,fresh,refreshGamedayProjection);
 }

 // A fallback total covers only confirmed finals and unchanged pregame
 // estimates. Never imply that a running game has been simulated.
 function cachedPregameInputs(base,publication,now=Date.now()){
  // Recover newly rostered players only. Live points, lineups and odds must
  // never come from a stale publication.
  if(!publication||publication.league!==base.league||publication.season!==base.season||
     publication.week!==base.week||publication.publicationGeneratedAt!==base.generatedAt||
     publication.refreshPolicy!=='coherent-v1'||publication.liveProbabilityModel?.id!==base.liveProbabilityModel?.id||
     !completeGamedayForecast(publication,base))return base;
  const extra=new Map();
  for(const t of publication.teams)for(const p of [...t.starters,...(t.bench||[])]){
   if(p.gameStatus==='Pregame'&&p.score===0&&p.seconds===3600&&p.kickoff*1000>now&&
      p.liveProjectionModel===base.liveProbabilityModel.id&&Number.isFinite(p.liveProjection))
    extra.set(p.id,p);
  }
  const enrich=p=>p.kickoff?p:extra.get(p.id)||p;
  return {...base,teams:base.teams.map(t=>({...t,starters:t.starters.map(enrich),bench:(t.bench||[]).map(enrich)})),
   cachedPlayers:extra};
 }
 function forecastContext(base){return base.forecastsPending?{...base,fetchedAt:base.generatedAt}:base;}
 // Keep a separately dated simulation only between games. Validate each
 // lineup against the independent score sample, including all playoff legs.
 function retainSettledOdds(base,fresh,publication,now=Date.now()){
  if(!publication||!canOverlay(forecastContext(base),publication)||!completeGamedayForecast(publication,base)||
     publication.unverifiedFinalScores||!(Date.parse(publication.fetchedAt)<=Date.parse(fresh.fetchedAt)&&
     now-Date.parse(publication.fetchedAt)<=24*3600000))return;
  const verified=new Map();
  for(const t of fresh.teams){
   const prior=publication.teams.find(x=>x.id===t.id);
   // Display only. Never feed historical estimates back into score or model fields.
   if(prior)t.lastSimulation={at:publication.fetchedAt,projectedScore:prior.projectedScore,
    liveMatchups:prior.liveMatchups,postseasonWin:prior.postseasonWin};
   if(!prior||prior.score!==t.score||!t.starters.length||prior.starters.length!==t.starters.length)continue;
   const players=new Map(prior.starters.map(p=>[p.id,p]));
   if(!t.starters.every(p=>{
    const q=players.get(p.id);
    return q&&p.score===q.score&&p.seconds===q.seconds&&p.nflTeam===q.nflTeam&&p.position===q.position&&
     (q.gameStatus==='Final'&&q.seconds===0||q.gameStatus==='Pregame'&&q.seconds===3600&&
      q.kickoff*1000>now&&q.score===0&&(!p.backupInjury||injuryCode(p.backupInjury)===injuryCode(q.injuryStatus)));
   }))continue;
   for(const p of t.starters){
    const q=players.get(p.id);
    Object.assign(p,{injuryStatus:q.injuryStatus,injuryDetails:q.injuryDetails,gameStatus:q.gameStatus,kickoff:q.kickoff,liveProjection:q.liveProjection,
     cachedKickoffEstimate:q.gameStatus==='Pregame'});
   }
   t.projectedScore=prior.projectedScore;
   verified.set(t.id,prior);
  }
  for(const t of fresh.teams){
   const prior=verified.get(t.id);
   if(!prior)continue;
   for(const [id,prob] of Object.entries(prior.liveMatchups||{}))
    if(verified.has(id))t.liveMatchups[id]=prob;
   const odds=prior.postseasonWin;
   if(odds?.banked&&Object.keys(odds.banked).every(id=>verified.has(id)))t.postseasonWin=odds;
  }
  if(verified.size)fresh.forecastAsOf=fresh.retainedForecastAt=publication.fetchedAt;
 }
 function fallbackTotal(starters){
  if(!starters.length||!starters.every(p=>Number.isFinite(p.liveProjection)&&
     (p.gameStatus==='Final'||(p.gameStatus==='Pregame'&&p.cachedKickoffEstimate))))return null;
  return Math.round(starters.reduce((sum,p)=>sum+p.liveProjection,0)*1e6)/1e6;
 }
 // An independent score read cannot certify a forecast or advance its timestamp.
 function emergencyScores(base,fresh,now=Date.now()){
  const times=[fresh.scoresCheckedAt,fresh.lineupsCheckedAt,fresh.rostersCheckedAt,fresh.checkedAt].map(x=>Date.parse(x));
  const oldest=Math.min(...times);
  if(base.final||base.teams.length!==32||new Set(base.teams.map(t=>t.id)).size!==32||
     !Number.isFinite(oldest)||oldest<now-90000||Math.max(...times)>now+30000||
     !(oldest>Date.parse(base.fetchedAt)))throw Error('Stale MFL recovery');
  for(const t of fresh.teams){
   if(!Number.isFinite(t.score)||!t.players.length||new Set(t.players.map(p=>p.id)).size!==t.players.length||
      t.players.some(p=>p.status==='starter'&&(!Number.isFinite(p.score)||!Number.isFinite(p.gameSecondsRemaining))))
    throw Error('Incomplete MFL lineup');
  }
  // Use one MFL scoring sample. Optional raw detail can be ahead of the team feed.
  const result=applyMflRefresh(base,{...fresh,scoringDetails:{}},true);
  for(const t of result.teams){
   if(!t.starters.length||Math.abs(t.score-t.mflReportedScore)>0.001)throw Error('MFL totals do not reconcile');
   t.postseasonWin=undefined;t.potential=null;
   for(const p of [...t.starters,...t.bench]){
    const meta=fresh.profiles?.[p.id];
    p.backupInjury=fresh.injuries?.[p.id]?.status||meta?.injuryStatus;
    const available=meta&&typeof meta.injuryStatus==='string'&&
     !['I','H','S','O','IR','IR-R','PUP','NFI','IR-PUP','IR-NFI'].includes(injuryBadge(meta.injuryStatus));
    const age=now-Date.parse(base.generatedAt);
    p.cachedKickoffEstimate=!!(age>=0&&age<=48*3600000&&available&&
     base.liveProbabilityModel?.id&&base.liveProbabilityModel.id===p.liveProjectionModel&&
     p.gameStatus==='Pregame'&&p.seconds===3600&&p.score===0&&p.kickoff*1000>now&&
     Number.isFinite(p.liveProjection)&&Number.isFinite(p.pregameProjection)&&
     p.nflTeam===meta.team&&p.position===meta.position);
    if(!p.cachedKickoffEstimate)p.liveProjection=p.gameStatus==='Final'?p.score:null;
    p.scoringDetails=null;p.unitOnField=false;p.nflScoreboard=[];
   }
   t.projectedScore=fallbackTotal(t.starters);
  }
  return {...result,cachedPlayers:undefined,estimatePublishedAt:base.generatedAt,fetchedAt:new Date(oldest).toISOString()};
 }
 function applyConfirmedNflFinals(data,events,contract,recorded=[],now=Date.now()){
  const verified=new Map(recorded.map(game=>[game.game,game])),teams=new Set(contract?.teams||[]);
  for(const event of events){
   if(Number(event.season?.year)!==data.season||Number(event.week?.number)!==data.week)continue;
   for(const competition of event.competitions||[]){
    const status=competition.status||event.status;
    if(status?.type?.completed!==true||status.type.state!=='post')continue;
    const scores=(competition.competitors||[]).map(entry=>{
     const alias=entry.team?.abbreviation;
     return {team:contract.aliases[alias]||alias,score:Number(entry.score),possession:false,known:entry.score!=null&&entry.score!==''};
    });
    if(scores.length!==2||scores[0].team===scores[1].team||!scores.every(s=>teams.has(s.team)&&s.known&&Number.isFinite(s.score)))continue;
    if(scores[0].score===scores[1].score&&!(Number(status.period)>4))continue;
    const kickoff=Date.parse(competition.date||event.date)/1000;
    if(!Number.isFinite(kickoff))continue;
    const game=scores.map(s=>s.team).sort().join('|');
    verified.set(game,{kickoff,scoreboard:scores.map(({team,score,possession})=>({team,score,possession}))});
   }
  }
  if(!verified.size)return data;
  const finish=player=>{
   if(reserveLabel(player)||player.gameStatus==='Final'||player.gameStatus==='Bye')return player;
   if(data.publicationGeneratedAt&&!player.gameStatus?.startsWith('Awaiting')&&
      !(now-Date.parse(data.fetchedAt)>90000&&player.kickoff>0&&player.kickoff*1000<=now))return player;
   const game=verified.get(player.nflGame);
   if(!game||!Number.isFinite(game.kickoff)||!Number.isFinite(player.kickoff)||Math.abs(player.kickoff-game.kickoff)>3600)return player;
   return {...player,gameStatus:'Final',seconds:0,projectionSeconds:0,liveProjection:player.score,nflGamePhase:'final',unitOnField:false,nflScoreboard:game.scoreboard};
  };
  const affected=new Set();
  let changed=false;
  const corrected=data.teams.map(t=>{
   const starters=(t.starters||[]).map(finish),bench=(t.bench||[]).map(finish);
   const update=starters.some((p,i)=>p!==t.starters[i]);
   if(!update&&!bench.some((p,i)=>p!==t.bench[i]))return t;
   changed=true;
   if(update)affected.add(t.id);
   return {...t,starters,bench,projectedPotential:null,
    projectedScore:data.forecastsPending?(data.estimatePublishedAt?fallbackTotal(starters):null):update?starters.reduce((sum,p)=>sum+p.liveProjection,0):t.projectedScore};
  });
  if(!changed)return data;
  // Suppress odds that depended on fictitious overtime until the server resimulates.
  return {...data,unverifiedFinalScores:data.unverifiedFinalScores||affected.size>0,teams:corrected.map(t=>{
   const impacted=affected.has(t.id)||(t.opponentIds||[]).some(id=>affected.has(id));
   const series=Object.keys(t.postseasonWin?.banked||{}).some(id=>affected.has(id));
   return impacted||series?{...t,liveMatchups:impacted?{}:t.liveMatchups,postseasonWin:undefined}:t;
  })};
 }
 if(typeof document==='undefined'){globalThis.BonusLiveWatchCore={publishedRead,recoverySchedule,alternateDue,pregameRecoveryDue,applyRecovery,hoverBreakdown,retainSettledOdds,eligibleBench,reserveLabel,cachedPregameInputs,historyPopupLeft,matchupMarkup,currentOpponent,usePlayerHistory,playerNewsUrl,applyConfirmedNflFinals,injuryBadge,lineupEfficiency,finishedLineupMetrics,playerUnavailableForLiveDisplay,finishedLineupArrow,liveApWeeks,sameStatsRegion,projectedPointsStanding,projectedPointsMarkup,readMflRefresh,readGamedayForecast,emergencyScores,recentScore,completeGamedayForecast,applyMflRefresh,weekStarted,activityMarkup,matchupLive,displayPlayerName,submissionTime,activeLineup,matchupStarted,teamAbbr,matchupDone,probabilityText,tieMarkup,canOverlay,bonusView,inWindow,clock,liveWeekLabel,sortedStarters,playerLive,playerToPlay,teamProgress,weeklyMoneyLeaders,matchingScoringDetails,allPlay,standings,bonusPercentages,nflScoreMarkup,unitOnFieldProgress,unitOnFieldMarkup,playerOnField,playerOnFieldBall};return}

 const gameday=!!document.querySelector('[data-gameday]');
 const snapshotKey='gameday:snapshot:v3:'+DATA.league+':'+DATA.season;
 // Keep one complete result per league and season. A read/write transaction
 // prevents a slower tab from overwriting a newer score in another tab.
 function sharedScore(write){
  return new Promise(resolve=>{
   const open=indexedDB.open('gameday-scores',1);
   open.onupgradeneeded=()=>open.result.createObjectStore('latest');
   open.onerror=open.onblocked=()=>resolve(null);
   open.onsuccess=()=>{
    const db=open.result;
    try{
     const tx=db.transaction('latest',write?'readwrite':'readonly');
     const store=tx.objectStore('latest'),read=store.get(snapshotKey);
     tx.onabort=()=>resolve(null);
     tx.oncomplete=()=>resolve(read.result);
     read.onsuccess=()=>{
      if(write&&!(Date.parse(read.result?.fetchedAt)>=Date.parse(write.fetchedAt)))store.put(write,snapshotKey);
     };
    }catch{resolve(null)}finally{db.close()}
   };
  }).catch(()=>null);
 }
 const savedScore=gameday?sharedScore():Promise.resolve(null);
 let snapshot=null,busy=false,error='',lastAttempt=-1,view='current',refreshNotice='';
 async function restoreLatest(base){
  if(!gameday)return;
  const saved=await Promise.race([savedScore,new Promise(resolve=>setTimeout(resolve,300))]);
  if(window.WeeklyMatchups?.refreshContext?.()!==base)return;
  let tab;
  try{tab=JSON.parse(sessionStorage.getItem(snapshotKey))}catch{}
  // Even an older complete cache may supply model inputs, never stale scores.
  for(const item of [tab,saved]){
   if(item&&canOverlay(base,item)&&completeGamedayForecast(item,base)&&
      Date.now()-Date.parse(item.fetchedAt)<86400000&&(!lastForecast||Date.parse(item.fetchedAt)>Date.parse(lastForecast.fetchedAt)))lastForecast=item;
  }
  const valid=item=>canOverlay(base,item)&&completeGamedayForecast(item,base)&&recentScore(item);
  if(snapshot&&!valid(snapshot))snapshot=null;
  for(const item of [tab,saved]){
   if(valid(item)&&(!snapshot||Date.parse(item.fetchedAt)>Date.parse(snapshot.fetchedAt)))snapshot=item;
  }
 }
 const diagnosticKey='gameday:diagnostics:v1:'+DATA.league+':'+DATA.season;
 let diagnosticEntries=[];
 if(gameday)try{const saved=JSON.parse(sessionStorage.getItem(diagnosticKey));if(Array.isArray(saved))diagnosticEntries=saved.slice(-64)}catch{}
 function note(event,data,detail=''){
  if(!gameday)return;
  const clock=data?.fetchedAt||'';
  const summary=[event,data?.week!=null?'Week '+data.week:'',clock,detail].filter(Boolean).join(' | ');
  if(diagnosticEntries.at(-1)?.summary===summary)return;
  diagnosticEntries.push({at:new Date().toISOString(),summary});
  diagnosticEntries=diagnosticEntries.slice(-64);
  try{sessionStorage.setItem(diagnosticKey,JSON.stringify(diagnosticEntries))}catch{}
 }
 if(gameday){
  note('Gameday opened',snapshot,snapshot?'Restored tab snapshot':'No saved snapshot');
 }

 let nflTeamContract, nflFinalFeed, recordedNflFinals;
 async function reconcileNflFinals(data){
  // Published forecasts can also lose their NFL scoreboard during an outage.
  const now=Date.now(),stale=now-Date.parse(data.fetchedAt)>90000;
  if(!data.teams?.some(t=>[...(t.starters||[]),...(t.bench||[])].some(p=>p.nflGame&&((data.forecastsPending&&p.seconds>0&&p.seconds<3600)||p.gameStatus?.startsWith('Awaiting')||(stale&&p.gameStatus!=='Final'&&p.gameStatus!=='Bye'&&p.kickoff>0&&p.kickoff*1000<=now)))))return data;
  const get=async url=>{
   const response=await fetch(url,{signal:AbortSignal.timeout(4500)});
   if(!response.ok)throw Error('NFL final lookup unavailable');
   return response.json();
  };
  const key=data.season+':'+data.week;
  if(!recordedNflFinals||recordedNflFinals.key!==key){
   const path='../nfl-confirmed-finals/'+data.season+'-'+data.week+'.json';
   recordedNflFinals={key,request:get(path).then(report=>report.season===data.season&&report.week===data.week&&Array.isArray(report.games)?report.games:[]).catch(()=>[])};
  }
  if(!nflFinalFeed||nflFinalFeed.key!==key||now-nflFinalFeed.at>=60000){
   nflFinalFeed={key,at:now,request:get('https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?dates='+data.season+'&week='+data.week+'&seasontype=2')};
  }
  nflTeamContract??=get('https://raw.githubusercontent.com/TheMathNinja/'+DATA.league+'-GM-Dashboard/main/config/nfl_teams.json').catch(error=>{
   nflTeamContract=null;throw error;
  });
  const [feed,contract,recorded]=await Promise.allSettled([nflFinalFeed.request,nflTeamContract,recordedNflFinals.request]);
  if(feed.status==='rejected'||contract.status==='rejected')note('NFL final lookup failed',data,'Retaining verified final records');
  if(data.forecastsPending&&contract.value&&feed.value){
   const leads={};
   for(const e of feed.value.events||[]){
    if(Number(e.season?.year)!==data.season||Number(e.week?.number)!==data.week)continue;
    for(const c of e.competitions||[]){
     if((c.status||e.status)?.type?.state!=='in'||c.competitors?.length!==2)continue;
     const [a,b]=c.competitors.map(x=>contract.value.aliases[x.team.abbreviation]||x.team.abbreviation);
     const [x,y]=c.competitors.map(t=>t.score==null||t.score===''?NaN:Number(t.score));
     if(Number.isFinite(x-y)&&a!==b)leads[[a,b].sort().join('|')]={[a]:x-y,[b]:y-x};
    }
   }
   data={...data,recoveryLeads:leads};
  }
  return applyConfirmedNflFinals(data,contract.value?feed.value?.events||[]:[],contract.value,recorded.value||[]);
 }
 async function readSeedForecast(data, recheck=false){
  try{
   const url='https://raw.githubusercontent.com/TheMathNinja/'+DATA.league+'-GM-Dashboard/live-bonus-watch/seed-watch.json?'+(recheck?'refresh='+Math.floor(Date.now()/4000):'minute='+Math.floor(Date.now()/60000));
   const response=await fetch(url,{cache:'no-store',signal:AbortSignal.timeout(5000)});
   if(!response.ok)return null;
   const saved=await response.json();
   if(saved.liveSeedWatchBasis!=='all-play-within-branch'||saved.league!==data.league||saved.season!==data.season||saved.week!==data.week||
      !Number.isFinite(Date.parse(saved.fetchedAt))||Date.parse(saved.fetchedAt)>Date.parse(data.fetchedAt)||
      !data.teams.every(t=>saved.liveSeedWatch?.[t.id]?.probabilities?.length===16))return null;
   return saved;
  }catch{return null}
 }
 function applySeedForecast(data,saved){
  data.liveSeedWatch=saved.liveSeedWatch;
  data.liveSeedWatchBasis=saved.liveSeedWatchBasis;
  data.seedForecastAt=saved.fetchedAt===data.fetchedAt?null:saved.fetchedAt;
 }
 function followSeedForecast(data,remaining=5){
  if(!remaining||!watchActive())return;
  setTimeout(async()=>{
   if(snapshot!==data||state.race!=='Live')return;
   const saved=await readSeedForecast(data,true);
   if(snapshot!==data||state.race!=='Live')return;
   if(saved?.fetchedAt===data.fetchedAt){applySeedForecast(data,saved);draw();return}
   followSeedForecast(data,remaining-1);
  },4000);
 }
 async function acceptSnapshot(data){
  if(gameday&&!completeGamedayForecast(data))throw Error('Incomplete forecast; keeping the last complete lineup and projections.');
  if(gameday&&snapshot?.week===data.week&&Date.parse(snapshot.fetchedAt)>Date.parse(data.fetchedAt))return;
  let resolved=await reconcileNflFinals(data);
  if(gameday&&resolved!==data&&!completeGamedayForecast(resolved)){
   try{
    const fresh=await readGamedayForecast(data);
    if(completeGamedayForecast(fresh,data))resolved=await reconcileNflFinals(fresh);
   }catch{note('Confirmed NFL final',data,'Waiting for corrected forecast probabilities');}
  }
  snapshot=resolved;
  if(!gameday&&seedWatch(snapshot)&&(snapshot.liveSeedWatchBasis!=='all-play-within-branch'||!snapshot.liveSeedWatch)){
   snapshot={...snapshot,liveSeedWatch:null};
   const saved=await readSeedForecast(snapshot);
   if(saved)applySeedForecast(snapshot,saved);
   if(!saved||saved.fetchedAt!==snapshot.fetchedAt)followSeedForecast(snapshot);
  }
  if(!gameday&&$('bonus-live-tab'))$('bonus-live-tab').textContent=seedWatch(snapshot)?'Live Playoff Seed Watch':'Live Bonus Game Watch';
  data=snapshot;
  note('Snapshot accepted',data,data.forecastsPending?'Forecasts pending':'Forecasts available');
  if(gameday&&completeGamedayForecast(data)){
   sharedScore(data);
   try{sessionStorage.setItem(snapshotKey,JSON.stringify(data))}catch{/* Storage may be disabled or full. */}
  }
 }
 let lineupTarget=null,lineupHideTimer;const expandedBenches=new Set();
 const nflPhotoPromise=fetch('https://raw.githubusercontent.com/TheMathNinja/ADL-GM-Dashboard/main/docs/assets/nfl-player-photo-urls.json?v=20261112-clear-headshots',{cache:'no-cache'}).then(r=>{if(!r.ok)throw Error('Photo directory unavailable');return r.json()}).catch(()=>({}));
 const lineup=document.createElement('div');lineup.id='bonus-live-lineup-popup';lineup.className='gm-popup gm-live-lineup';lineup.hidden=true;lineup.setAttribute('role','dialog');lineup.setAttribute('aria-label','Starting player projections');$('bonus-design').append(lineup);
 const statPopup=document.createElement('div');statPopup.id='bonus-live-stat-popup';statPopup.className='gm-live-stat-popup';statPopup.hidden=true;statPopup.setAttribute('role','dialog');statPopup.setAttribute('aria-label','Player scoring breakdown');$('bonus-design').append(statPopup);let statTarget=null,statHideTimer;

 const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const sorts={quarter:{key:'rank',dir:1},season:{key:'rank',dir:1}};
 const seedSorts={quarter:{key:'rank',dir:1},season:{key:'rank',dir:1}};
 const nf=new Intl.NumberFormat('en-US',{maximumFractionDigits:2}),stamp=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',weekday:'short',hour:'numeric',minute:'2-digit',second:'2-digit',timeZoneName:'short'});
 function stalledKickoff(data){
  const now=Date.now();
  return data.teams.some(t=>(t.starters||[]).some(p=>{
   const elapsed=now-Number(p.kickoff)*1000;
   return p.gameStatus==='Pregame'&&!playerUnavailableForLiveDisplay(p)&&elapsed>=120000&&elapsed<=21600000;
  }));
 }
 function watchActive(){
  if(!snapshot)return inWindow();
  const now=Date.now();
  return snapshot.teams.some(t=>[...(t.starters||[]),...(t.bench||[])].some(p=>{
   const sinceKickoff=now-Number(p.kickoff)*1000;
   return p.gameStatus!=='Bye'&&p.gameStatus!=='Final'&&Number(p.kickoff)>0&&sinceKickoff>=-300000&&sinceKickoff<21600000;
  }));
 }
 const container=document.createElement('section');container.id='bonus-live-panels';container.hidden=true;container.setAttribute('role','tabpanel');container.setAttribute('aria-labelledby','bonus-live-tab');
 container.innerHTML='<div class="gm-toolbar"><div class="gm-conferences" role="group" aria-label="Live standings view"><button type="button" data-live-view="current" aria-pressed="true">Current</button><button type="button" data-live-view="projected" aria-pressed="false">Projected</button></div><input id="gm-live-search" class="gm-search" type="search" aria-label="Find a live team" placeholder="Find a team"></div><div class="gm-live-grid">'+['quarter','season'].map(panel=>`<section class="gm-surface gm-live-panel"><header><h3 id="live-${panel}-title"></h3><div id="live-${panel}-summary" class="gm-live-cutoffs"></div><label class="gm-portrait-sort"><select id="live-${panel}-portrait-sort" data-portrait-live-sort="${panel}" aria-label="Sort ${panel==='quarter'?'quarter':'Reg Season'} standings"></select></label></header><div class="gm-scroll"><table class="gm-live-standings" aria-label="${panel==='quarter'?'Current quarter':'Regular Season'} live Bonus standings"><colgroup><col style="width:5%"><col style="width:35%"><col style="width:17%"><col style="width:14%"><col style="width:20%"><col style="width:9%"></colgroup><thead id="live-${panel}-head"></thead><tbody id="live-${panel}-rows"></tbody></table></div><div id="live-${panel}-conference"></div></section>`).join('')+'</div>';
 if(!gameday){$('race-view').before(container);for(const scroll of container.querySelectorAll('.gm-scroll'))scroll.addEventListener('scroll',closePopup);
 $('gm-live-search').addEventListener('input',e=>{$('search').value=e.target.value;draw()});}
 function leave(){hideLiveAp();closeLineup();document.querySelector('.gm-outlook-nav').hidden=false;document.querySelector('.gm-method').hidden=false;$('download').hidden=false;$('race-view').hidden=false;container.hidden=true}
 function panelMarkup(panel){
  const snapshot=bonusView(window.BonusLiveWatch.getSnapshot());
  const liveTable=$('live-'+panel+'-head').closest('table');
  if(liveTable.classList.contains('gm-seed-table')){
   liveTable.classList.remove('gm-seed-table');
   liveTable.setAttribute('aria-label','Live standings');
   liveTable.querySelector('colgroup').innerHTML='<col><col><col><col><col><col>';
  }
  const isSeason=panel==='season',s=standings(snapshot,isSeason,view==='projected'),label=isSeason?'Reg Season':'Q'+Math.ceil(snapshot.week/3),cfg=sorts[panel],names=Object.fromEntries(DATA.weeks[DATA.through_week].map(t=>[t.id,t]));
  $('live-'+panel+'-title').textContent=isSeason?'Reg Season '+(view==='projected'?'Projected':'Current')+' Standings':label+' '+(view==='projected'?'Projected':'Current')+' Standings';
  $('live-'+panel+'-summary').innerHTML=`<span>${Number(s.start)===Number(s.week)?`Week ${s.start} only`:`Weeks ${s.start}–${s.week}`} · ${liveWeekLabel(snapshot,DATA,view==='projected')}</span><span class="gm-outcome-win">Win Cutoff <strong>${nf.format(s.winCutoff)}</strong> APW</span><span class="gm-outcome-tie">Tie Cutoff <strong>${nf.format(s.tieCutoff)}</strong> APW</span>`;
  const head=(label,key)=>`<th><button type="button" class="gm-sort-heading" data-live-panel="${panel}" data-live-sort="${key}">${label} ${cfg.key===key?(cfg.dir===1?'↑':'↓'):'↕'}</button></th>`;
  $('live-'+panel+'-head').innerHTML='<tr>'+head('Rank','rank')+head('Team','name')+head('All-Play Record','ap')+head(view==='projected'?'Proj. Points':'Points','points')+head('W/T/L Prob','bonusProb')+head('Result','result')+'</tr>';
  const portraitSort=$('live-'+panel+'-portrait-sort');
  portraitSort.replaceChildren(new Option('Sort: '+([ ...$('live-'+panel+'-head').querySelectorAll('[data-live-sort]') ].find(button=>button.dataset.liveSort===cfg.key)?.textContent.trim()||'Choose column'),''),...[...$('live-'+panel+'-head').querySelectorAll('[data-live-sort]')].map(button=>new Option(button.textContent.replace(/[↑↓↕]/g,'').trim(),button.dataset.liveSort)));
  const moneyLeaders=weeklyMoneyLeaders(s.rows,CONFERENCES);
  let rows=s.rows.filter(t=>names[t.id].name.toLowerCase().includes($('search').value.toLowerCase()));
  const value=t=>cfg.key==='bonusProb'?((t.liveBonusProbabilities?.[panel]?.win??-1)+.5*(t.liveBonusProbabilities?.[panel]?.tie??0)):cfg.key==='name'?names[t.id].name:cfg.key==='result'?({Win:2,Tie:1,Loss:0}[t.result]??.5):t[cfg.key];rows.sort((a,b)=>{const x=value(a),y=value(b);return cfg.dir*(typeof x==='string'?x.localeCompare(y):x-y)||a.rank-b.rank});
  const composites=conferenceGroups(s.rows).map(group=>{const conf=group.conference,ts=s.rows.filter(t=>group.ids.includes(t.id)),sum=k=>ts.reduce((n,t)=>n+t[k],0),probs=ts.map(t=>t.liveBonusProbabilities?.[panel]),known=snapshot.liveBonusProbabilityBasis==='final_event_outcome'&&probs.every(Boolean),count=result=>ts.filter(t=>t.result===result).length;const weeks=[];for(let week=s.start;week<=s.week;week++){const scores=week===snapshot.week?snapshot.teams.map(t=>({...t,score:view==='projected'?(t.projectedScore??t.score):t.score})):snapshot.completed.find(w=>w.week===week).teams,ap=allPlay(scores),members=scores.filter(t=>group.ids.includes(t.id));weeks.push({week,record:conferenceRecord(members.map(t=>`${ap[t.id].w}-${ap[t.id].l}-${ap[t.id].t}`)),points:members.reduce((n,t)=>n+t.score,0),projected:week===snapshot.week&&view==='projected'})}return [group,conferenceRecordButton(conf,`${sum('w')}-${sum('l')}-${sum('t')}`,weeks,group.fullLabel,ts.length),conferencePPG(sum('points'),ts.length,weeks.length),known?['win','tie','loss'].map(k=>probs.reduce((n,p)=>n+p[k],0).toFixed(2)).join(' / '):'—',`${count('Win')}-${count('Loss')}-${count('Tie')}${count('Tied at cutoff')?' + '+count('Tied at cutoff')+' unresolved':''}`]});
  $('live-'+panel+'-conference').innerHTML=conferenceTable(['Group','All-Play Avg.',view==='projected'?'Proj. PPG':'PPG','Exp. W / T / L','Result W-L-T'],composites,'');
  $('live-'+panel+'-rows').innerHTML=rows.map(t=>`<tr data-live-team="${t.id}" class="gm-conference-row ${CONFERENCES[t.id].toLowerCase()}${((cfg.key==='rank'&&cfg.dir===1)||(cfg.key==='ap'&&cfg.dir===-1))&&(t.rank===16||t.rank===18)?' gm-live-boundary':''}"><td><span class="gm-live-primary">${t.rankEnd>t.rank?'T-':''}${t.rank}</span></td><td>${liveTeam(names[t.id],panel)}${weekStarted(snapshot)?`<div class="gm-live-small gm-live-meta">${activityMarkup(t,[t,...snapshot.teams.filter(o=>(t.opponentIds||[]).includes(o.id))])}</div>`:""}</td><td><button type="button" class="gm-metric gm-live-primary" data-live-ap="${t.id}" data-live-ap-panel="${panel}" aria-describedby="bonus-live-ap-popup" aria-expanded="false" style="font:inherit;font-weight:700;color:inherit;border:0;background:none;padding:0;cursor:pointer;width:100%">${t.w}-${t.l}-${t.t}</button><div class="gm-live-small gm-live-weekly-apw"><span>W${s.week}: ${nf.format(t.weekly.ap)} APW</span>${moneyLeaders.has(t.id)?`<span class="gm-live-weekly-money" data-weekly-money="${CONFERENCES[t.id]}" role="img" aria-label="${view==='projected'?'Projected':'Current'} ${CONFERENCES[t.id]} weekly money leader" title="${view==='projected'?'Projected':'Current'} ${CONFERENCES[t.id]} weekly money leader">$</span>`:''}</div></td><td ${view==='current'?`data-score-key="race:${panel}:${t.id}" data-score-value="${Number(t.points).toFixed(1)}"`:""}><span class="gm-live-primary">${Number(t.points).toFixed(1)}</span><div class="gm-live-small">W${s.week}: ${Number(t.score).toFixed(1)}</div></td><td><span class="gm-live-primary gm-live-bonus-prob" data-live-bonus-prob title="Final ${isSeason?'Reg Season':label} Bonus Win / Tie / Loss probabilities, including all remaining weeks">${bonusPercentages(snapshot.liveBonusProbabilityBasis==='final_event_outcome'?t.liveBonusProbabilities?.[panel]:null)?.map((v,i)=>`<span class="${['gm-outcome-win','gm-outcome-tie','gm-outcome-loss'][i]}">${v}%</span>`).join('/')??'—'}</span></td><td class="${t.result==='Win'?'gm-outcome-win':t.result==='Tie'?'gm-outcome-tie':'gm-outcome-loss'}"><strong class="gm-live-primary">${t.result}</strong></td></tr>`).join('');
 }
 function fallbackGameStatus(seconds){if(seconds<=0)return 'Awaiting final status';if(seconds>=3600)return 'Pregame';const quarter=4-Math.floor((seconds-1)/900);return quarter+'Q '+clock(seconds-(4-quarter)*900)}
 const kickoffTime=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',weekday:'short',hour:'numeric',minute:'2-digit'});
 function playerGameLabel(p){const status=p.gameStatus||fallbackGameStatus(p.seconds);return status==='Pregame'?(p.kickoff?kickoffTime.format(new Date(p.kickoff*1000)).replace(/,/g,'').replace(/\s+(AM|PM)/,(_,period)=>period.toLowerCase())+' ET':'Kickoff pending'):status}
 // Official NFL club acronyms and primary colors from ESPN teams metadata.
const clubStyles={"Arizona Cardinals":{"abbr":"ARI","color":"#a40227"},"Atlanta Falcons":{"abbr":"ATL","color":"#a71930"},"Baltimore Ravens":{"abbr":"BAL","color":"#29126f"},"Buffalo Bills":{"abbr":"BUF","color":"#00338d"},"Carolina Panthers":{"abbr":"CAR","color":"#0085ca"},"Chicago Bears":{"abbr":"CHI","color":"#0b1c3a"},"Cincinnati Bengals":{"abbr":"CIN","color":"#fb4f14"},"Cleveland Browns":{"abbr":"CLE","color":"#472a08"},"Dallas Cowboys":{"abbr":"DAL","color":"#002a5c"},"Denver Broncos":{"abbr":"DEN","color":"#0a2343"},"Detroit Lions":{"abbr":"DET","color":"#0076b6"},"Green Bay Packers":{"abbr":"GBP","color":"#204e32"},"Houston Texans":{"abbr":"HOU","color":"#021018"},"Indianapolis Colts":{"abbr":"IND","color":"#003b75"},"Jacksonville Jaguars":{"abbr":"JAC","color":"#007487"},"Kansas City Chiefs":{"abbr":"KCC","color":"#e31837"},"Las Vegas Raiders":{"abbr":"LVR","color":"#000000"},"Los Angeles Chargers":{"abbr":"LAC","color":"#0080c6"},"Los Angeles Rams":{"abbr":"LAR","color":"#003594"},"Miami Dolphins":{"abbr":"MIA","color":"#008e97"},"Minnesota Vikings":{"abbr":"MIN","color":"#4f2683"},"New England Patriots":{"abbr":"NEP","color":"#002a5c"},"New Orleans Saints":{"abbr":"NOS","color":"#d3bc8d"},"New York Giants":{"abbr":"NYG","color":"#003c7f"},"New York Jets":{"abbr":"NYJ","color":"#115740"},"Philadelphia Eagles":{"abbr":"PHI","color":"#06424d"},"Pittsburgh Steelers":{"abbr":"PIT","color":"#000000"},"San Francisco 49ers":{"abbr":"SFO","color":"#aa0000"},"Seattle Seahawks":{"abbr":"SEA","color":"#002a5c"},"Tampa Bay Buccaneers":{"abbr":"TBB","color":"#bd1c36"},"Tennessee Titans":{"abbr":"TEN","color":"#4495d2"},"Washington Commanders":{"abbr":"WAS","color":"#5a1414"}};
 function liveWinMarkup(c,clubs){
  const other=clubs.find(x=>x.id!==c.id),p=other&&c.liveMatchups?.[other.id];
  if(!p)return '<div class="gm-live-h2h-win gm-live-small" data-h2h-win>Win Prob. —</div>';
  const value=probabilityText(p.win,matchupDone(clubs)),hue=120*Math.max(0,Math.min(1,p.win)),ink=`light-dark(hsl(${hue} 65% 28%),hsl(${hue} 68% 72%))`;
  return `<div class="gm-live-h2h-win" data-h2h-win title="Chance of winning this week's head-to-head matchup from the shared game-state scoring simulation. Tie probability is separate."><span>Win probability</span> <strong style="color:${ink}">${value}</strong>${tieMarkup(p)}</div>`;
 }
 function matchupCaption(clubs,weekData){
  const teams=weekData?.teams||clubs,players=teams.flatMap(c=>c.starters||[]),finished=p=>p.gameStatus==='Final'||p.gameStatus==='Bye';
  if(players.length&&players.every(finished))return 'Unofficial results';
  if(weekStarted(weekData||{teams}))return 'Live scores'+(clubs.some(c=>(c.starters||[]).some(playerLive))?' <span class="gm-live-live-key"><span class="gm-live-status-dot" aria-hidden="true">●</span> Game live</span>':'');
  return 'Pregame';
 }
 function lineupStatus(players,info,gameday){
  if(!gameday)return info.complete?'Complete Lineup':'Incomplete Lineup';
  if(players.length!==LINEUP_RULES.count)return 'Incomplete Lineup';
  return players.length>info.active?'Semi-Active Lineup':'Full Active Lineup';
 }
 function lineupDot(t,gameday=false){
  const players=t.starters||[],info=activeLineup(players),label=lineupStatus(players,info,gameday);
  const detail=!gameday&&info.needs.length?' · Needs: '+info.needs.join(', '):'';
  return `<span class="wm-lineup-dot ${info.complete?'wm-complete':'wm-incomplete'}" role="img" aria-label="${escape(label+detail)}" title="${escape(label+detail)}"></span>`;
 }
 function lineupInfo(t,gameday=false){
  const players=t.starters||[],info=activeLineup(players),inactive=players.length-info.active;
  const status=lineupStatus(players,info,gameday);
  const count=info.active+' active starters'+(gameday&&inactive?' ('+inactive+' inactive)':'');
  const needs=gameday&&status==='Semi-Active Lineup'?info.needs.map(need=>need.replace(/^(\d+) /,'$1 Active ')):info.needs;
  return `<div class="wm-lineup-status"><span class="wm-muted">${count}</span><span class="wm-lineup-flag ${info.complete?'wm-complete':'wm-incomplete'}">${lineupDot(t,gameday)} ${status}</span>${info.needs.length?`<span class="wm-lineup-needs">Needs${gameday?' ':': '}${escape(needs.join(', '))}</span>`:''}${info.corrections.length?`<span class="wm-lineup-needs">${escape(info.corrections.join('; '))}</span>`:''}</div><div class="wm-muted wm-lineup-submitted">${submissionMarkup(t)}</div>`;
 }
 const matchupIdentityCache=new Map();
 function matchupIdentity(id){
  const team=matchupIdentityCache.get(snapshot?.week)?.teams?.find(t=>t.id===id);
  if(!team)return '';
  const record=String(team.record??'—').replace(/^(\d+)-(\d+)-0$/, '$1-$2');
  return escape(record)+' · Elo '+(team.elo==null?'—':Math.round(team.elo));
 }
 function loadMatchupIdentity(){
  const week=snapshot?.week;if(!week)return;
  const cached=matchupIdentityCache.get(week);
  if(cached?.pending||cached?.at&&Date.now()-cached.at<300000)return;
  matchupIdentityCache.set(week,{...cached,pending:true});
  fetch(`${gameday?'../bonus-games/':''}matchups/week-${String(week).padStart(2,'0')}.json?identity=${Math.floor(Date.now()/300000)}`,{cache:'no-cache'})
   .then(r=>{if(!r.ok)throw Error('Matchup identity unavailable');return r.json()})
   .then(d=>{if(Number(d.week)!==Number(week)||!Array.isArray(d.teams))throw Error('Wrong matchup week');matchupIdentityCache.set(week,{teams:d.teams,at:Date.now()});if(snapshot?.week===week)lineup.querySelectorAll('[data-live-record-elo]').forEach(el=>{el.innerHTML=matchupIdentity(el.dataset.liveRecordElo)})})
   .catch(()=>{matchupIdentityCache.set(week,{...cached,pending:false,at:Date.now()-240000})});
 }
 function matchupHeader(t){
  const original=snapshot.teams.find(c=>c.id===lineupTarget?.anchorId)||t,ids=[original.id,...(original.opponentIds||[])];
  const clubs=ids.map(id=>{const named=DATA.weeks[DATA.through_week].find(c=>c.id===id),live=snapshot.teams.find(c=>c.id===id);return named&&live?{...named,...live}:null}).filter(Boolean);
  const tabs=clubs.map(c=>{const style=clubStyles[c.name]||{abbr:c.name,color:'#235789'},rgb=style.color.slice(1).match(/../g).map(h=>parseInt(h,16)),ink=rgb[0]*.299+rgb[1]*.587+rgb[2]*.114>160?'#111':'#fff',selected=c.id===t.id;return `<button type="button" role="tab" id="live-lineup-tab-${c.id}" class="gm-live-match-tab" style="--team-color:${style.color};--team-ink:${ink}" data-live-opponent="${c.id}" aria-label="${escape(c.name)} lineup" aria-selected="${selected}" aria-controls="live-starter-lineup-panel" tabindex="${selected?0:-1}">${escape(teamAbbr(c))}</button>`}).join('');
  const cards=clubs.map(c=>`<section class="gm-live-h2h-card" data-h2h-team="${c.id}">${c.logo?`<img src="${escape(c.logo)}" alt="">`:''}<div class="gm-live-h2h-name">${escape(c.name)}</div><div class="gm-live-h2h-record" data-live-record-elo="${c.id}">${matchupIdentity(c.id)}</div><strong class="gm-live-h2h-score" data-h2h-score><span class="wm-projection-anchor" ${weekStarted(snapshot)?`data-score-key="team:${c.id}" data-score-value="${Number(c.score).toFixed(1)}"`:""}>${Number(weekStarted(snapshot)?c.score:c.projectedScore??c.score).toFixed(1)}${weekStarted(snapshot)?'':projectedPointsMarkup(c,snapshot.teams,CONFERENCES)}${lineupDot(c)}</span><small>${weekStarted(snapshot)?"Points":"Proj. points"}</small></strong><span class="gm-live-h2h-proj" data-h2h-projection>${snapshot.forecastsPending?'Forecast updating…':weekStarted(snapshot)?"Proj. points "+Number(c.projectedScore??c.score).toFixed(1)+projectedPointsMarkup(c,snapshot.teams,CONFERENCES):"Points "+Number(c.score).toFixed(1)}</span>${liveWinMarkup(c,clubs)}${weekStarted(snapshot)?`<div class="gm-live-h2h-progress" data-h2h-progress>${activityMarkup(c,clubs,true)}</div>`:""}</section>`).join('<span class="gm-live-h2h-versus" aria-hidden="true">vs.</span>');
  return `<header class="gm-live-match-header"><div class="gm-live-h2h-caption">Week ${snapshot.week} · ${matchupCaption(clubs,snapshot)}</div><div class="gm-live-h2h-board" style="grid-template-columns:${clubs.map(()=> 'minmax(0,1fr)').join(' 18px ')}">${cards}</div><div class="gm-live-lineup-tabs" role="tablist" aria-label="Choose team lineup">${tabs}</div></header>`;
 }
 function finishedLineupMetrics(club){
  const swaps=lineupEfficiency(club,true,true).swaps.filter(m=>m.up&&m.down&&m.up.gameStatus==='Final'&&m.down.gameStatus==='Final'&&Number(m.up.score)>Number(m.down.score)+.000001);
  const potential=Number(club.score||0)+swaps.reduce((n,m)=>n+Number(m.up.score)-Number(m.down.score),0);
  return {...lineupEfficiency(club),swaps,potential,efficiency:potential>0?100*Number(club.score||0)/potential:null};
 }
 function finishedLineupArrow(p,club){
  if(!club||p.gameStatus!=='Final')return '';
  const swaps=finishedLineupMetrics(club).swaps;
  const up=swaps.some(m=>m.up.id===p.id),down=swaps.some(m=>m.down.id===p.id);if(!up&&!down)return '';
  return `<svg viewBox="0 0 10 8" width="9" height="8" role="img" aria-label="${up?'Should start':'Should bench'}" style="margin-left:4px;vertical-align:baseline;color:${up?'light-dark(#18713e,#79dca3)':'light-dark(#b32828,#ff9494)'}"><title>${up?'Finished bench player improves the legal lineup':'Finished starter can be replaced for a higher score'}</title><path d="${up?'M0 8H10L5 0Z':'M0 0H10L5 8Z'}" fill="currentColor"/></svg>`;
 }
 function playerRowMarkup(p,fmt,club=null,gameday=false){
  const reserve=reserveLabel(p);
  const matchup=!reserve&&gameday&&usePlayerHistory(p,false,Date.now())?
   ` data-matchup="true" data-live-stats="${escape(p.id)}" role="button" tabindex="0" aria-haspopup="dialog" aria-expanded="false" aria-label="${escape(displayPlayerName(p.name))} matchup and weather" style="cursor:pointer"`:'';
  const badge=injuryBadge(p.injuryStatus);return `<tr class="${playerLive(p)&&!playerUnavailableForLiveDisplay(p)?'gm-live-player-active':''}${playerOnField(p)?' gm-live-player-on-field':''}"><td class="gm-live-player-name" data-live-stats="${escape(p.id)}"><button type="button" class="gm-live-player-stat-name" data-live-stats="${escape(p.id)}" aria-label="${escape(displayPlayerName(p.name))} scoring breakdown" aria-haspopup="dialog" aria-controls="bonus-live-stat-popup" aria-expanded="false" style="border:0;background:none;padding:0;text-align:left;font:inherit;color:inherit;cursor:pointer;white-space:inherit">${playerOnFieldBall(p)}${escape(displayPlayerName(p.name))} ${escape(p.nflTeam)} ${escape(p.position)}${badge?` (<span class="gm-live-injury" title="${escape(p.injuryDetails||p.injuryStatus)}">${escape(badge)}</span>)`:''}</button></td><td data-player-label="Points" data-live-stats="${escape(p.id)}"><button type="button" class="gm-live-points" data-score-key="player:${escape(p.id)}" data-score-value="${Number(p.score).toFixed(1)}" data-live-stats="${escape(p.id)}" aria-label="${escape(displayPlayerName(p.name))} scoring breakdown" aria-haspopup="dialog" aria-controls="bonus-live-stat-popup" aria-expanded="false">${p.gameStatus==='Final'?`<strong>${fmt(p.score)}</strong>`:fmt(p.score)}${finishedLineupArrow(p,club)}</button></td><td data-player-label="Mins Rem"${matchup}${p.gameStatus==='Final'?' data-game-final="true"':''}>${reserve?`<span class="gm-reserve-label">${reserve}</span>`:p.gameStatus==='Final'?'<span class="gm-final-label">Final</span>':`${clock(p.seconds)} <span class="gm-live-game-clock">[${escape(playerGameLabel(p))}]</span>${nflScoreMarkup(p)}`}</td><td data-player-label="FS Pregame Proj.">${fmt(p.pregameProjection)}${p.projectionSource==='YTD PPG'?'<span class="gm-live-no-fs" title="Uses YTD PPG because no Fantasy Sharks projection is available">†</span>':p.pregameProjection===null?' <span class="gm-live-no-fs" title="No Fantasy Sharks projection or YTD PPG available; adds zero remaining projected points">*</span>':''}</td><td data-player-label="Proj. Pts." title="${escape(p.pregameCalibrationId?`Calibrated pregame: ${fmt(p.calibratedPregameProjection)}. Expected final points use current scoring, calibrated pregame projection, game clock and NFL score context.`:`Expected final points use the shared game-state scoring model.`)}"><em>${fmt(p.liveProjection)}</em></td></tr>`}
 window.BonusLiveLineup={eligibleBench,lineupEfficiency,finishedLineupMetrics,sameStatsRegion,projectedPointsStanding,projectedPointsMarkup,weekStarted,activityMarkup,matchupLive,lineupDot,lineupInfo,projectionNotes,ytdFallbackNote,benchTotal,submissionTime,activeLineup,matchupStarted,teamAbbr,matchupDone,probabilityText,tieMarkup,canOverlay,bonusView,showStats,showTeamStats,closeStats,delayStatsClose,playerRowMarkup,finishedLineupArrow,sortedStarters,clock,matchupCaption,teamProgress,unitOnFieldMarkup};
 function ytdFallbackNote(players){return players.some(p=>p.projectionSource==='YTD PPG')?'<p class="gm-live-small">† No Fantasy Sharks projection available; using calibrated YTD PPG fallback</p>':''}
 function projectionNotes(players,fallbackPlayers=players){return `${ytdFallbackNote(fallbackPlayers)}${players.some(p=>p.pregameProjection===null)?'<p class="gm-live-small">* No FS projection or YTD PPG; zero additional projected points.</p>':''}`}
 function benchTotal(players){players=eligibleBench(players);const fmt=v=>v==null?'—':Number(v).toFixed(1);return `<tfoot><tr><th>Bench Total</th><td data-player-label="Points" data-score-key="bench-total" data-score-value="${fmt(players.reduce((n,p)=>n+p.score,0))}">${fmt(players.reduce((n,p)=>n+p.score,0))}</td><td data-player-label="Mins Rem">${clock(players.reduce((n,p)=>n+p.seconds,0))}</td><td data-player-label="FS Pregame Proj.">${fmt(players.reduce((n,p)=>n+(p.pregameProjection??0),0))}</td><td data-player-label="Proj. Pts."><em>${fmt(players.every(p=>Number.isFinite(p.liveProjection))?players.reduce((n,p)=>n+p.liveProjection,0):null)}</em></td></tr></tfoot>`}
 function benchMarkup(t){
  const players=sortedStarters(t.bench||[]),open=expandedBenches.has(t.id),fmt=v=>v===null||v===undefined?'—':Number(v).toFixed(1);
  return `<button type="button" class="gm-live-bench-toggle" data-live-bench="${t.id}" aria-expanded="${open}" aria-controls="live-bench-panel-${t.id}">${open?'Hide bench':'Show bench'}</button><div id="live-bench-panel-${t.id}" class="gm-live-bench-panel" ${open?'':'hidden'}><table class="gm-live-players" aria-label="Bench players"><colgroup><col><col style="width:55px"><col style="width:125px"><col style="width:78px"><col style="width:65px"></colgroup><thead><tr><th>Bench</th><th>Points</th><th>Mins Rem</th><th>FS Pregame Proj.</th><th>Proj. Pts.</th></tr></thead><tbody>${players.length?players.map(p=>playerRowMarkup(p,fmt,t)).join(''):'<tr><td colspan="5">No bench players reported.</td></tr>'}</tbody>${benchTotal(players)}</table></div>`;
 }
 function starterMarkup(t){
  const players=sortedStarters(t.starters||[]),fmt=v=>v===null||v===undefined?'—':Number(v).toFixed(1);
  return `${matchupHeader(t)}<div class="gm-live-player-wrap" id="live-starter-lineup-panel" role="tabpanel" aria-labelledby="live-lineup-tab-${t.id}">${lineupInfo(t)}<table class="gm-live-players" aria-label="${escape(t.id)} starting players"><colgroup><col><col style="width:55px"><col style="width:125px"><col style="width:78px"><col style="width:65px"></colgroup><thead><tr><th>Starter</th><th>Points</th><th>Mins Rem</th><th>FS Pregame Proj.</th><th>Proj. Pts.</th></tr></thead><tbody>${players.map(p=>playerRowMarkup(p,fmt,t)).join('')}</tbody><tfoot><tr><th>Total Points</th><td data-player-label="Points" data-score-key="total:${t.id}" data-score-value="${Number(t.score).toFixed(1)}">${players.every(p=>p.gameStatus==='Final'||p.gameStatus==='Bye')?`<strong>${fmt(players.reduce((n,p)=>n+p.score,0))}</strong>`:fmt(players.reduce((n,p)=>n+p.score,0))}</td><td data-player-label="Mins Rem">${clock(players.reduce((n,p)=>n+p.seconds,0))}</td><td data-player-label="FS Pregame Proj.">${fmt(players.reduce((n,p)=>n+(p.pregameProjection??0),0))}</td><td data-player-label="Proj. Pts."><em>${fmt(t.projectedScore)}</em></td></tr></tfoot></table>${benchMarkup(t)}${projectionNotes(players.concat(t.bench||[]))}</div>`;
 }
 const apPopup=document.createElement('div');apPopup.id='bonus-live-ap-popup';apPopup.className='gm-popup';apPopup.hidden=true;apPopup.setAttribute('role','tooltip');apPopup.style.cssText='position:fixed;z-index:1200;width:330px;max-width:calc(100vw - 16px);max-height:calc(100vh - 16px);overflow:auto';$('bonus-design').append(apPopup);let apAnchor=null,apTimer;
 function hideLiveAp(){clearTimeout(apTimer);if(apAnchor)apAnchor.setAttribute('aria-expanded','false');apAnchor=null;apPopup.hidden=true;}
 function delayLiveAp(){clearTimeout(apTimer);apTimer=setTimeout(hideLiveAp,180);}
 function showLiveAp(anchor){
  clearTimeout(apTimer);const live=window.BonusLiveWatch.getSnapshot(),postseason=seedWatch(live),s=postseason?live:bonusView(live);if(!s)return;const id=anchor.dataset.liveAp,panel=postseason?'season':anchor.dataset.liveApPanel,period=liveApWeeks(s,id,panel,{through:Number(DATA.through_week),rows:DATA.weeks[DATA.through_week],means:DATA.models[DATA.through_week]?.team_means},postseason?s.week:null),named=DATA.weeks[DATA.through_week]?.find(t=>t.id===id)||s.teams.find(t=>t.id===id),stand=standings(s,panel==='season',view==='projected').rows,t=stand.find(t=>t.id===id);if(!t)return;
  if(apAnchor&&apAnchor!==anchor)apAnchor.setAttribute('aria-expanded','false');apAnchor=anchor;anchor.setAttribute('aria-expanded','true');
  const past=period.rows.filter(r=>!r.projected),future=period.rows.filter(r=>r.projected),done=past.filter(r=>r.week<s.week||!future.some(f=>f.week===r.week)),known=future.every(r=>!r.missing)&&done.every(r=>!r.missing),total=(rows,key)=>rows.reduce((n,r)=>n+(r[key]||0),0),rank={rank:t.rank,tied:t.rankEnd>t.rank};
  const summaryWeek=postseason?s.week-1:s.week;
  const previous=postseason?s.completed.find(entry=>entry.week===summaryWeek):null;
  const summaryTable=postseason?(previous?standings({...s,week:summaryWeek,teams:previous.teams},true).rows:[]):stand;
  const summaryTeam=summaryTable.find(row=>row.id===id);
  const summaryRank=summaryTeam?{rank:summaryTeam.rank,tied:summaryTeam.rankEnd>summaryTeam.rank}:null;
  const summaryPrefix=!postseason&&view==='projected'?'Projected ':'';
  const projectedTable=postseason&&known
   ?standings(s,true,future.some(row=>row.week===s.week)).rows:[];
  const projectedTeam=projectedTable.find(row=>row.id===id);
  const projectedAp=projectedTeam?.ap??(total(done,'ap')+total(future,'ap'));
  const projectedPf=projectedTeam?.points??(total(done,'points')+total(future,'points'));
  const projectedApRank=projectedTeam?{rank:projectedTeam.rank,tied:projectedTeam.rankEnd>projectedTeam.rank}:null;
  const projectedPfRank=projectedTeam?popupRank(projectedPf,projectedTable.map(row=>row.points)):null;
  const label=postseason?'Season to Date':panel==='season'?'Reg Season':'Q'+Math.ceil(s.week/3),top=popupFeature(Number(t.ap.toFixed(1)),view==='projected'?'Projected Current APW':'Current APW',rank)+`<div class="gm-live-ap-identity"><span class="gm-live-ap-team-name">${escape(named.name)}</span>${popupLogo(named)}</div>`;
  const rows=period.rows.map(r=>{const ink=r.rank?rankInk(r.rank):'var(--gm-muted)',value=r.missing?'—':r.projected?(r.record||r.ap.toFixed(1)+' APW'):r.record,pf=r.missing?'—':Number(r.points).toFixed(1);return `<div style="grid-template-columns:55px minmax(0,1fr) 55px 40px" class="gm-history-row gm-quarter-history-row${r.projected?' gm-projected-history':''}" title="${escape(r.projected?r.source||'Projected All-Play and PF':'Observed weekly All-Play record and PF')}"><span>W${r.week}${r.projected?' · Proj':r.live?' · Live':r.current?' · Current':''}</span><span style="color:${ink}">${value}</span><span style="color:${ink}">${pf}</span><span style="color:${ink}">${r.rank?(r.tied?'T-':'')+ordinal(r.rank):'—'}</span></div>`;}).join('');
  apPopup.innerHTML=`<div class="gm-popup-top">${top}</div><div class="gm-breakdown-label">${label} · Weeks ${period.start}–${period.end}</div>`+popupBreakdown(summaryPrefix+(postseason?'All-Play':'Record')+' through W'+summaryWeek,summaryTeam?(postseason?summaryTeam.ap.toFixed(1):summaryTeam.w+'-'+summaryTeam.l+'-'+summaryTeam.t):'—',summaryRank)+popupBreakdown(summaryPrefix+'PF through W'+summaryWeek,summaryTeam?Number(summaryTeam.points).toFixed(1):'—',summaryTeam?popupRank(summaryTeam.points,summaryTable.map(row=>row.points)):null)+popupBreakdown(postseason?'Proj. APW through W'+s.week:'Projected Final APW',known?projectedAp.toFixed(1):'—',projectedApRank)+popupBreakdown(postseason?'Proj. PF through W'+s.week:'Projected Final PF',known?projectedPf.toFixed(1):'—',projectedPfRank)+'<div class="gm-win-section gm-quarter-history-row" style="grid-template-columns:55px minmax(0,1fr) 55px 40px"><span>Week</span><span>All-Play</span><span>PF</span><span>Rank</span></div>'+rows;
  apPopup.hidden=false;const a=anchor.getBoundingClientRect(),p=apPopup.getBoundingClientRect();apPopup.style.left=Math.max(8,Math.min(a.right+8,innerWidth-p.width-8))+'px';apPopup.style.top=Math.max(8,Math.min(a.top,innerHeight-p.height-8))+'px';
 }
 container.addEventListener('pointerover',e=>{const a=e.target.closest('[data-live-ap]');if(a&&!a.contains(e.relatedTarget))showLiveAp(a);});
 container.addEventListener('pointerout',e=>{const a=e.target.closest('[data-live-ap]');if(a&&!a.contains(e.relatedTarget))delayLiveAp();});
 container.addEventListener('focusin',e=>{const a=e.target.closest('[data-live-ap]');if(a)showLiveAp(a);});
 container.addEventListener('focusout',e=>{if(e.target.closest('[data-live-ap]'))delayLiveAp();});
 container.addEventListener('click',e=>{const a=e.target.closest('[data-live-ap]');if(a){e.preventDefault();e.stopPropagation();showLiveAp(a);}});
 apPopup.addEventListener('pointerenter',()=>clearTimeout(apTimer));apPopup.addEventListener('pointerleave',delayLiveAp);document.addEventListener('keydown',e=>{if(e.key==='Escape')hideLiveAp();});document.addEventListener('pointerdown',e=>{if(!apPopup.contains(e.target)&&!e.target.closest('[data-live-ap]'))hideLiveAp();});window.addEventListener('resize',hideLiveAp);window.addEventListener('scroll',e=>{if(!apPopup.contains(e.target))hideLiveAp();},true);
 function liveTeam(t,panel){const live=(seedWatch(snapshot)?snapshot:bonusView(snapshot))?.teams.find(row=>row.id===t.id),dot=live&&teamProgress(live).playing>0?'<span class="gm-live-status-dot" role="img" aria-label="Players live" title="Players live" style="display:inline-block;margin-left:3px;vertical-align:middle;color:var(--gm-live-blue,#2585e6)"></span>':'';return team(t).replace(/(<img\b[^>]*class="gm-conference-logo"[^>]*>)/,'$1'+dot).replace('data-team=','data-live-lineup=').replace('aria-describedby="bonus-team-popup"','aria-controls="bonus-live-lineup-popup"').replace(': show details',': show starting lineup').replace('<button ',`<button data-live-panel="${panel}" `)}
 function closeStats(){clearTimeout(historyTimer);clearTimeout(statHideTimer);document.querySelectorAll('[data-live-stats][aria-expanded="true"]').forEach(b=>b.setAttribute('aria-expanded','false'));statPopup.hidden=true;statTarget=null}
 function delayStatsClose(){clearTimeout(statHideTimer);statHideTimer=setTimeout(closeStats,180)}
 // Position-specific event ordering from CHI Weekly Projections (lib/scoring-order.ts).
 const orderedScoreEvents = (() => {
 const labels = {"PC":"Completions","#FR":"Offensive Fumble Recovery TDs","#N":"Punts","BLP":"Blocked Punts","QH":"QB Hits","EM":"Extra Points Missed","FY":"Penalty Yards","EP":"Extra Points","FL":"Fumbles Lost (to Opponent)","C2":"Receiving 2 Pointers","FCY":"Opponent Fumble Recovery Yards","RY":"Rushing Yards","CC":"Receptions","PD":"Passes Defended","RA":"Rushes","TYA":"Total Net Yards Allowed","P2":"Passing 2 Pointers","ICY":"Interception Return Yards","#IR":"Interception Return TDs","TKL":"Tackles for a Loss","F":"Penalties","FF":"Forced Fumbles","#P":"Passing TDs","#R":"Rushing TDs","HBP":"Punts Had Blocked","#M":"Field Goals Missed","BLF":"Blocked Field Goals","SKY":"Sack Yards","SF":"Safeties","#T":"Defensive/Special Teams TDs","FUD":"Fumbles on Defense","TSK":"Sacks Against","#C":"Receiving TDs","CY":"Receiving Yards","TSY":"Sack Yards Lost","FD":"First Downs","FR":"yd Offensive Fumble Recovery TD","#F":"Field Goals Made","FUO":"Fumbles on Offense","BLE":"Blocked Extra Points","PA":"Pass Attempts","IT":"yd Int Had Returned for TD","FG":"yd Field Goal","FC":"Fumble Recoveries (from Opponent)","PI":"Punts Inside 20","PY":"Passing Yards","#IT":"Had Pass Ints Returned TDs","TPA":"Total Points Allowed","R2":"Rushing 2 Pointers","#BP":"Blocked Punt TDs","IC":"Interceptions","FUS":"Fumbles on Special Teams","D2":"Defensive Conversion Returns","IN":"Interceptions","OFC":"Number of Own Fumble Recoveries","#DR":"Defensive Fumble Recovery TDs","SK":"Sacked a QB","TK":"Tackles","#BF":"Blocked Field Goal TDs","AS":"Assists","TGT":"Targets","OFCY":"Own Fumble Recovery Yardage","PNY":"Punt Yards","SF1":"Safeties for 1 Point"};
 const display = {order:["#P","P2","#IT","IT","#R","R2","#C","C2","#F","FG","#M","EP","EM","#N","PNY","PI","HBP","FUO","FUS","FUD","FL","#DR","FCY","#FR","FR","OFC","OFCY","#IR","IC","ICY","PD","#BF","BLF","#BP","BLP","BLE","TK","AS","FF","FC","QH","SK","SKY","TKL","SF","TPA","TYA","D2","SF1","#T","FY","F","PA","PC","PY","IN","TSK","TSY","RY","RA","CY","CC","TGT","FD"]};
const order = new Map(display.order.map((code, index) => [code, index]));
const names = Object.entries(labels).sort((a, b) => b[1].length - a[1].length);
function scoringEventCode(row, passing = false) {
    if (row.eventCode)
        return row.eventCode;
    if (String(row.event).endsWith(' Interceptions'))
        return passing ? 'IN' : 'IC';
    // Historical browser caches predate eventCode; reorder them without refetching.
    return names.find(([, label]) => String(row.event).endsWith(' ' + label))?.[0];
}
const qbCodes = ['PC', 'PA', 'PY', '#P', 'P2', 'IN', 'TSK', 'TSY', 'RA', 'RY', '#R', 'R2', 'FD', 'FUO', 'FL', 'FUS', 'OFC', 'OFCY', '#FR', 'FR'];
const qbOrder = new Map(qbCodes.map((code, index) => [code, index]));
const skillCodes = ['RA', 'RY', '#R', 'R2', 'CC', 'TGT', 'CY', '#C', 'C2', 'FD', 'FUO', 'FL', 'FUS', 'FUD', 'OFC', 'OFCY', '#FR', 'FR', 'FC', 'FCY', '#DR', 'TK', 'AS', 'TKL'];
const skillOrder = new Map(skillCodes.map((code, index) => [code, index]));
const defenseCodes = ['TK', 'AS', 'TKL', 'QH', 'SK', 'SKY', 'PD', 'FF', 'FC', 'FCY', '#DR', 'IC', 'ICY', '#IR', 'F', 'FY'];
const defenseOrder = new Map(defenseCodes.map((code, index) => [code, index]));
function orderScoringRows(rows, position) {
    const passing = rows.some(row => ['PA', 'PC', 'PY', 'IN'].includes(row.eventCode) || / (?:Pass Attempts|Completions|Passing Yards)$/.test(String(row.event)));
    const skill = ['RB', 'WR', 'TE'].includes(position ?? '') || (!position && !passing && rows.some(row => ['RA', 'RY', '#R', 'CC', 'TGT', 'CY', '#C'].includes(scoringEventCode(row, false) ?? '')));
    const defense = ['DT', 'DE', 'LB', 'CB', 'S'].includes(position ?? '') || (!position && !passing && !skill && rows.some(row => defenseCodes.includes(scoringEventCode(row, false) ?? '')));
    const selected = position === 'QB' || (!position && passing) ? qbOrder : skill ? skillOrder : defense ? defenseOrder : null;
    return rows.map((row, index) => { const code = scoringEventCode(row, passing) ?? ''; return { row, index, rank: selected ? (selected.get(code) ?? 1000 + (order.get(code) ?? 1000)) : (order.get(code) ?? Number.MAX_SAFE_INTEGER) }; })
        .sort((a, b) => a.rank - b.rank || a.index - b.index).map(x => x.row);
}
const teamSections = {
 'Passing': ['PC','PA','PY','#P','P2','IN','TSK','TSY','#IT','IT'],
 'Rushing': ['RA','RY','#R','R2'],
 'Receiving': ['CC','TGT','CY','#C','C2'],
 'First Downs': ['FD'],
 'Fumbles': ['FUO','FL','FUS','FUD','OFC','OFCY','#FR','FR'],
 'Defense': ['TK','AS','TKL','QH','SK','SKY','PD','FF','FC','FCY','#DR','IC','ICY','#IR','SF','SF1','D2','TPA','TYA'],
 'Special Teams': ['#F','FG','#M','EP','EM','#N','PNY','PI','HBP','BLF','#BF','BLP','#BP','BLE','#T'],
 'Penalties': ['F','FY']
};
const sectionForCode = new Map(Object.entries(teamSections).flatMap(([section,codes])=>codes.map(code=>[code,section])));
function teamStatRows(team,week){
 const groups=new Map(),missing=[];
 for(const player of team.starters||[]){
  const detail=matchingScoringDetails(player,week);
  if(!detail){
   if(Number(player.score)||player.gameStatus==='Final')missing.push(player);
   continue;
  }
  const passing=player.position==='QB'||detail.rows.some(r=>/ (?:Pass Attempts|Completions|Passing Yards)$/.test(r.event));
  for(const row of detail.rows){
   const match=String(row.event).match(/^([+-]?(?:\d+\.?\d*|\.\d+))\s+(.+)$/);
   const code=scoringEventCode(row,passing),label=match?.[2]||row.event,key=code||label;
   const item=groups.get(key)||{key,label:code==='IN'?'Interceptions thrown':code==='IC'?'Defensive interceptions':label,values:[],points:0};
   if(match)item.values.push(Number(match[1]));
   item.points+=Math.round(row.points*10);
   groups.set(key,item);
  }
 }
 const sequence=Array.from(sectionForCode.keys());
 const rank=key=>{const i=sequence.indexOf(key);return i<0?sequence.length:i;};
 const rows=Array.from(groups.values()).sort((a,b)=>rank(a.key)-rank(b.key)).map(item=>{
  const amount=item.values.reduce((sum,v)=>sum+v,0);
  const event=item.key==='FG'?(item.values.length+' Field '+(item.values.length===1?'goal':'goals')+' made ('+item.values.join(', ')+' yd)'):((item.values.length?Number(amount.toFixed(2))+' ':'')+item.label);
  return {event,points:item.points/10,section:sectionForCode.get(item.key)||'Other scoring'};
 });
 const adjustment=Number(team.scoreAdjustment)||0;
 if(adjustment)rows.push({section:'Scoring adjustments',event:'Team scoring adjustment',points:adjustment});
 const pending=missing.reduce((total,p)=>total+Number(p.score||0),0);
 if(pending)rows.push({section:'Scoring adjustments',event:'Starter points awaiting detail',points:pending});
 const difference=Math.round((team.score-rows.reduce((s,r)=>s+r.points,0))*10)/10;
 if(difference)rows.push({section:'Scoring adjustments',event:'Team total awaiting reconciliation',points:difference});
 return {rows,missing};
}
 orderScoringRows.teamStatRows=teamStatRows;
 return orderScoringRows;
 })();
 let jerseyDirectory;
 function showJerseyNumber(pid,player,season){
  if(Number(season)!==2026)return;
  jerseyDirectory??=fetch('https://raw.githubusercontent.com/TheMathNinja/ADL-GM-Dashboard/main/docs/assets/nfl-player-jerseys-2026.json',{cache:'no-cache'})
   .then(response=>response.ok?response.json():{}).catch(()=>({}));
  jerseyDirectory.then(directory=>{
   const label=statPopup.querySelector('[data-jersey-player]');
   const entry=directory[pid];
   if(label?.dataset.jerseyPlayer===String(pid)&&entry?.[0]===player.nflTeam&&/^\d{1,2}$/.test(entry[1])){
    label.textContent='#'+entry[1]+' ';
   }
  });
 }
 const historyRequests=new Map();
 let historyTimer;
 function bindWeeklyScores(body,weeks,p){
  let active,detail,suppressHover=false;
  function dismiss(){
   active?.setAttribute('aria-expanded','false');
   detail?.remove();
   detail=active=null;
  }
  function reveal(button){
   if(!button||active===button)return;
   dismiss();
   const week=Number(button.dataset.historyWeek);
   const [score,opponent,events]=weeks[week-1];
   const rows=orderedScoreEvents(events.map(([event,points])=>({event,points})),p.position);
   const delta=Math.round((score-rows.reduce((sum,r)=>sum+r.points,0))*10)/10;
   if(rows.length&&delta)rows.push({event:'Difference from MFL total',points:delta});
   detail=document.createElement('section');
   detail.className='gm-live-stat-popup';
   detail.setAttribute('role','group');
   detail.setAttribute('aria-label','Week '+week+' scoring details');
   detail.style.cssText='display:block;position:fixed;z-index:1201;max-height:calc(100dvh - 24px);overflow:auto';
   detail.innerHTML=`<header><strong>Week ${week} ${escape(opponent||'')} · ${score.toFixed(1)} points</strong><button type="button" aria-label="Close weekly breakdown" style="position:absolute;top:5px;right:8px;border:none;background:none;color:inherit;font-size:18px;cursor:pointer">×</button></header>${rows.length?`<table><thead><tr><th>Points</th><th>Event</th></tr></thead><tbody>${rows.map(r=>`<tr><td>${r.points.toFixed(1)}</td><td>${escape(r.event)}</td></tr>`).join('')}</tbody><tfoot><tr><th>${score.toFixed(1)}</th><th>Total</th></tr></tfoot></table>${delta?'<p class="gm-live-stat-note">Archived events differ from the MFL score. The exact stat correction is unavailable.</p>':''}`:`<p>${score===0?'No scoring events reported.':'MFL event details unavailable.'}</p>`}`;
   active=button;
   active.setAttribute('aria-expanded','true');
   body.append(detail);
   const box=statPopup.getBoundingClientRect(),row=button.getBoundingClientRect(),rect=detail.getBoundingClientRect();
   const right=box.right+rect.width+8<=innerWidth,left=box.left>=rect.width+8;
   detail.style.left=(right?box.right:left?box.left-rect.width:Math.max(8,box.left))+'px';
   const y=right||left?row.top-30:row.top>innerHeight/2?row.top-rect.height-4:row.bottom+4;
   detail.style.top=Math.max(8,Math.min(y,innerHeight-rect.height-8))+'px';
   detail.querySelector('button').onclick=e=>{e.stopPropagation();suppressHover=true;active.focus({preventScroll:true});dismiss()};
  }
  body.addEventListener('pointermove',()=>{suppressHover=false});
  body.addEventListener('pointerover',e=>{
   if(suppressHover||e.pointerType==='touch')return;
   const button=e.target.closest('[data-history-week]');
   if(button)reveal(button);
   else if(!detail?.contains(e.target)&&!e.target.closest('[data-history-row]'))dismiss();
  });
  body.addEventListener('focusin',e=>reveal(e.target.closest('[data-history-week]')));
  body.addEventListener('click',e=>reveal(e.target.closest('[data-history-week]')));
  body.addEventListener('keydown',e=>{
   if(e.key==='Escape'&&detail){e.stopPropagation();active.focus();dismiss()}
  });
  statPopup.onscroll=dismiss;
 }

 function pregameReport(view){
   const url=new URL('../bonus-games/matchups/pregame.json?rank=fewest',location.href);
   url.searchParams.set('week',view.week);
   if(!historyRequests.has(url.href)){
    historyRequests.set(url.href,fetch(url).then(r=>{
     if(!r.ok)throw Error('Missing matchup');
     return r.json();
    }));
   }
   const request=historyRequests.get(url.href);
   return request.then(report=>{
    if(report.league!==DATA.league||report.season!==view.season)throw Error('Wrong league or season');
    return report;
   }).catch(error=>{
    if(historyRequests.get(url.href)===request)historyRequests.delete(url.href);
    throw error;
   });
 }
 function showSeasonHistory(p,view,anchor){
  const body=statPopup.querySelector('[data-season-history]');
  const heading=statPopup.querySelector('[data-current-opponent]');
  let opponent=null;
  function updateOpponent(){
   if(!opponent||!body.isConnected)return;
   heading.textContent=opponent.label;
   const cell=body.querySelector('[data-week-opponent]');
   if(cell)cell.textContent=opponent.code;
  }
  pregameReport(view).then(report=>{
   if(target!==statTarget)return;
   opponent=currentOpponent(p,view,report);
   updateOpponent();
   positionStatsPopup(anchor);
  }).catch(()=>{/* Keep the week label and completed scores if the schedule is unavailable. */});
  const target=statTarget;
  const url=new URL('../bonus-games/matchups/player-history/'+(Number(p.id)%64)+'.json',location.href);
  url.searchParams.set('v',view.generatedAt||view.season);
  if(!historyRequests.has(url.href)){
   historyRequests.set(url.href,fetch(url).then(response=>{
    if(!response.ok)throw Error('Missing history');
    return response.json();
   }));
  }
  const request=historyRequests.get(url.href);
  request.then(history=>{
   if(target!==statTarget||!body.isConnected)return;
   if(history.league!==DATA.league||history.season!==view.season||history.through<view.week-1)throw Error('Stale history');
   const weeks=Array.from({length:view.week-1},(_,index)=>history.players[p.id]?.[index]||[]);
   const scores=weeks.map(row=>row[0]).filter(Number.isFinite);
   const total=scores.reduce((sum,value)=>sum+value,0);
   const max=Math.max(1,...scores.map(Math.abs));
   const rows=weeks.map(([points,opponent],i)=>{
    const valid=Number.isFinite(points);
    const width=valid?100*Math.abs(points)/max:0;
    return `<tr data-history-row><td style="text-align:left">${i+1}</td><td>${escape(opponent||'—')}</td><td><span style="display:block;width:${width}%;height:6px;border-radius:3px;background:${points<0?'#c45345':'#4286bd'}"></span></td><td style="text-align:right;font-weight:600">${valid?`<button type="button" data-history-week="${i+1}" aria-expanded="false" aria-label="Week ${i+1}, ${points.toFixed(1)} points, show breakdown" style="font:inherit;color:inherit;background:none;border:none;padding:2px 0;width:100%;text-align:right;cursor:pointer;text-decoration:underline dotted;text-underline-offset:3px">${points.toFixed(1)}</button>`:'—'}</td></tr>`;
   }).join('');
   const ranks=history.through===view.week-1&&history.ranks?.[p.id];
   const rank=i=>ranks?.[0]===p.position?` (${escape(p.position)}${ranks[i]})`:'';
   const upcoming=`<tr data-current-week style="font-weight:600;color:var(--gm-blue,#2365a4)"><td style="text-align:left">${view.week}</td><td data-week-opponent>—</td><td style="text-align:center;font-size:11px;white-space:nowrap">${escape(playerGameLabel(p))}</td><td style="text-align:right">—</td></tr>`;
   body.innerHTML=`<table aria-label="Weekly fantasy points" style="font-variant-numeric:tabular-nums"><colgroup><col style="width:45px"><col style="width:55px"><col><col style="width:56px"></colgroup><thead><tr><th style="text-align:left">Week</th><th title="Away games are marked with @">Opp.</th><th></th><th style="text-align:right">Points</th></tr></thead><tbody>${rows}${upcoming}</tbody></table>${scores.length?`<p style="text-align:right;font-size:12px;margin:7px 0"><b>${total.toFixed(1)}</b> total${rank(1)} · <b>${(total/scores.length).toFixed(1)}</b> avg.${rank(2)}</p>`:''}`;
   updateOpponent();
   bindWeeklyScores(body,weeks,p);
   positionStatsPopup(anchor);
  }).catch(()=>{
   if(historyRequests.get(url.href)===request)historyRequests.delete(url.href);
   if(target===statTarget&&body.isConnected)body.textContent='Weekly scores temporarily unavailable.';
  });
 }
 function showStats(pid,context=null){
  const sourceSnapshot=context?.snapshot||snapshot;
  const club=context?.club||snapshot?.teams.find(t=>t.id===lineupTarget?.id),p=[...(club?.starters||[]),...(club?.bench||[])].find(p=>p.id===pid),anchor=context?.anchor||lineup.querySelector(`[data-live-stats="${pid}"]`);if(!p||!anchor){closeStats();return}
  clearTimeout(statHideTimer);clearTimeout(lineupHideTimer);document.querySelectorAll('[data-live-stats][aria-expanded="true"]').forEach(b=>b.setAttribute('aria-expanded','false'));for(const trigger of anchor.closest('tr')?.querySelectorAll('[data-live-stats]')||[anchor])if(trigger.dataset.matchup===anchor.dataset.matchup&&trigger.dataset.liveStats===String(pid))trigger.setAttribute('aria-expanded','true');statTarget={id:pid,teamId:club.id};statPopup.dataset.playerId=pid;
  const rawDetails=p.scoringDetails?.week===sourceSnapshot.week?p.scoringDetails:null,d=hoverBreakdown(p,sourceSnapshot,club.id,[snapshot,lastPublication,lastForecast]),source=`https://api.myfantasyleague.com/${sourceSnapshot.season}/player?L=${DATA.league==='ADL'?'60206':'22686'}&P=${encodeURIComponent(pid)}`;
  const gameIsLive=playerLive(p)&&!/^Awaiting/i.test(p.gameStatus||'');
  clearTimeout(historyTimer);
  statPopup.onscroll=null;
  const untilKickoff=Number(p.kickoff)*1000-Date.now();
  if(anchor.dataset.matchup){
   if(!context||!usePlayerHistory(p,sourceSnapshot.final,Date.now()))return closeStats();
   const target=statTarget;
   historyTimer=setTimeout(closeStats,Math.min(untilKickoff+10,2147483647));
   statPopup.textContent='Loading matchup…';
   positionStatsPopup(anchor);
   pregameReport(sourceSnapshot).then(report=>{
    if(target!==statTarget)return;
    statPopup.innerHTML=matchupMarkup(p,sourceSnapshot,report);
    positionStatsPopup(anchor);
   }).catch(()=>{
    if(target===statTarget)statPopup.textContent='Matchup temporarily unavailable.';
   });
   return;
  }
  if(context&&document.querySelector('main[data-gameday]')&&usePlayerHistory(p,sourceSnapshot.final,Date.now())){
   const news=playerNewsUrl(DATA.league,sourceSnapshot.season,pid);
   statPopup.innerHTML=`<header><div class="gm-live-stat-heading"><img class="gm-live-stat-photo" data-nfl-photo-id="${escape(pid)}" style="visibility:hidden" alt="${escape(displayPlayerName(p.name))}" width="40" height="54" onerror="this.style.visibility='hidden'"><div class="gm-live-stat-identity"><strong><span data-jersey-player="${escape(pid)}" style="color:var(--gm-muted)"></span>${escape(displayPlayerName(p.name))} ${escape(p.nflTeam)} ${escape(p.position)}</strong><span style="white-space:nowrap"><span data-current-opponent style="display:inline">Week ${sourceSnapshot.week}</span> · ${escape(playerGameLabel(p))}</span><a data-player-news href="${escape(news.href)}" target="_blank" rel="noopener noreferrer" style="display:inline-block;margin-top:3px;font-size:12px;color:var(--gm-blue,#2365a4);font-weight:600">MFL player news ↗</a></div></div></header><div data-season-history>Loading weekly scores…</div><footer><a href="${escape(source)}" target="_blank" rel="noopener noreferrer">Player page on MFL ↗</a></footer>`;
   statPopup.scrollTop=0;
   showSeasonHistory(p,sourceSnapshot,anchor);
   const target=statTarget;
   historyTimer=setTimeout(()=>{
    if(target!==statTarget||statPopup.hidden)return;
    if(anchor.isConnected)showStats(pid,context);else closeStats();
   },Math.min(untilKickoff+10,2147483647));
  }else{
  statPopup.innerHTML=`<header><div class="gm-live-stat-heading"><img class="gm-live-stat-photo" data-nfl-photo-id="${escape(pid)}" style="visibility:hidden" alt="${escape(displayPlayerName(p.name))}" width="40" height="54" onerror="this.style.visibility='hidden'"><div class="gm-live-stat-identity"><strong><span data-jersey-player="${escape(pid)}" style="color:var(--gm-muted)"></span>${escape(displayPlayerName(p.name))} ${escape(p.nflTeam)} ${escape(p.position)}</strong><span>Week ${sourceSnapshot.week} · Scoring Details${gameIsLive?' · <span aria-hidden="true" style="color:#2563eb">●</span> Live':''}</span><div class="gm-live-stat-game" style="margin-top:5px;font-size:11px;line-height:1.4">${p.gameStatus==='Final'?`<span class="gm-final-nfl-line"><span class="gm-final-label">Final</span>${nflScoreMarkup(p,true)}</span>`:`${clock(p.seconds)} rem. <span class="gm-live-game-clock">[${escape(playerGameLabel(p))}]</span>${nflScoreMarkup(p,true)}`}</div></div><div class="gm-live-stat-total"><strong data-score-key="player:${pid}" data-score-value="${Number(p.score).toFixed(1)}">${Number(p.score).toFixed(1)}</strong><span>Points</span>${gameIsLive?`<div class="gm-live-stat-projected" style="display:grid;gap:2px;margin-top:5px"><strong style="font-size:13px;font-weight:600">${p.liveProjection==null?'—':Number(p.liveProjection).toFixed(1)}</strong><span style="font-size:9px">Proj. Points</span></div>`:''}</div></div>${d?.context?.map(text=>`<small>${escape(text)}</small>`).join('')||''}</header>${d?`<table aria-label="Player scoring events"><colgroup><col style="width:57px"><col></colgroup><thead><tr><th>Points</th><th>Event</th></tr></thead><tbody>${orderedScoreEvents(d.rows,p.position).map(r=>`<tr><td>${Number(r.points).toFixed(1)}</td><td>${escape(r.event)}</td></tr>`).join('')}</tbody><tfoot><tr><th>${Number(d.total).toFixed(1)}</th><th>Total</th></tr></tfoot></table>${Math.abs(d.total-p.score)>.05?'<p class="gm-live-stat-note">Scoring details are catching up to live Points.</p>':''}`:`<p class="gm-live-stat-note">${rawDetails?'MFL’s scoring breakdown is updating to match the current score.':p.score===0?'No scoring events reported yet.':'Detailed scoring is unavailable right now.'}</p>`}<footer>${d?.fetchedAt?`<span>MFL checked ${escape(stamp.format(new Date(d.fetchedAt)))}</span>`:''}<a href="${escape(source)}" target="_blank" rel="noopener noreferrer">Player page on MFL ↗</a></footer>`;
  }
  showJerseyNumber(pid,p,sourceSnapshot.season);
  nflPhotoPromise.then(photos=>{const img=statPopup.querySelector('[data-nfl-photo-id]');if(img?.dataset.nflPhotoId===String(pid)&&photos[pid]){img.src=photos[pid].replace(/(\/image\/(?:private|upload)\/).*?(\/league\/)/,'$1f_auto,q_auto,w_160,h_160,c_fill$2');img.style.visibility='visible'}});positionStatsPopup(anchor);
 }
 function potentialLineupMarkup(club){
  const metrics=finishedLineupMetrics(club),score=p=>Number(p?.score)||0,position=move=>{const i=positionOrder.indexOf(move.down?.position||move.up?.position);return i<0?99:i;};
  const ordered=metrics.swaps.slice().sort((a,b)=>position(a)-position(b)||(score(b.up)-score(b.down))-(score(a.up)-score(a.down))||displayPlayerName(a.down?.name||a.up?.name||'').localeCompare(displayPlayerName(b.down?.name||b.up?.name||'')));
  const entry=(p,up)=>{if(!p)return '<span style="color:var(--gm-muted)">Open slot</span>';const arrow=up?'M0 8H10L5 0Z':'M0 0H10L5 8Z',ink=up?'light-dark(#18713e,#79dca3)':'light-dark(#b32828,#ff9494)';return '<span style="display:flex;align-items:center;gap:.35em;width:100%;font:inherit"><span style="min-width:0;overflow-wrap:anywhere;color:var(--gm-text);font:inherit">'+escape(p.position)+' '+escape(displayPlayerName(p.name))+'</span><span style="white-space:nowrap;color:var(--gm-muted);font-family:var(--lineup-points-family,inherit);font-size:var(--lineup-points-size,inherit)">('+score(p).toFixed(1)+')</span><svg viewBox="0 0 10 8" role="img" aria-label="'+(up?'Should start':'Should bench')+'" style="margin-left:auto;flex-shrink:0;width:.7em;height:.7em;color:'+ink+'"><path d="'+arrow+'" fill="currentColor"/></svg></span>';};
  const swaps=metrics.potential==null?'A full legal lineup is unavailable.':metrics.potential<=club.score+.05?'No improving substitutions among players whose games have finished.':ordered.map(({up,down})=>'<tr><td style="width:50%;text-align:left;white-space:normal;font:inherit">'+entry(down,false)+'</td><td style="width:50%;text-align:left;white-space:normal;font:inherit">'+entry(up,true)+'</td></tr>').join('');
  const hasSwaps=metrics.potential>club.score+.05&&ordered.length;
  return '<section class="gm-lineup-moves" style="font-family:var(--lineup-name-family,inherit);font-size:var(--lineup-name-size,inherit);line-height:var(--lineup-name-height,inherit)">'+(hasSwaps?'<table aria-label="Lineup changes" style="font:inherit"><thead><tr><th style="width:50%;text-align:left;font:inherit;font-weight:600">Should Bench</th><th style="width:50%;text-align:left;font:inherit;font-weight:600">Should Start</th></tr></thead><tbody>'+swaps+'</tbody></table>':'<p>'+swaps+'</p>')+'</section>';
 }
 function showTeamStats(club,anchor,week){
  closeStats();clearTimeout(lineupHideTimer);
  for(const trigger of anchor.closest('tr').querySelectorAll('button[data-live-stats]'))trigger.setAttribute('aria-expanded','true');
  const logo=club.logo?'<img src="'+escape(club.logo)+'" alt="" width="32" height="32" style="object-fit:contain;vertical-align:middle;margin-right:7px">':'';
  const header='<header><strong>'+logo+escape(club.name)+'</strong><small>Week '+escape(week)+' · '+(anchor.dataset.liveStats==='team-potential'?'Optimal lineup substitutions':'Starting lineup')+'</small></header>';
  if(anchor.dataset.liveStats==='team-potential'){
   const host=anchor.closest('.wm-lineup,.gm-live-lineup')||lineup,cell=host.querySelector('.gm-live-player-name')||anchor,names=getComputedStyle(cell),points=getComputedStyle(cell.closest('tr')?.cells?.[1]||cell);
   statPopup.style.setProperty('--lineup-name-family',names.fontFamily);statPopup.style.setProperty('--lineup-name-size',names.fontSize);statPopup.style.setProperty('--lineup-name-height',names.lineHeight);statPopup.style.setProperty('--lineup-points-family',points.fontFamily);statPopup.style.setProperty('--lineup-points-size',points.fontSize);
   statPopup.innerHTML=header+potentialLineupMarkup(club)+'<p class="gm-muted">If MFL shows a different Potential Points total, the difference comes from how MFL selects lineup substitutions.</p>';
   positionStatsPopup(anchor);
   return;
  }
  const {rows,missing}=orderedScoreEvents.teamStatRows(club,week);
  const groups=new Map();
  for(const row of rows){
   if(!groups.has(row.section))groups.set(row.section,[]);
   groups.get(row.section).push(row);
  }
  const body=Array.from(groups,([section,events])=>{
   const heading='<tr><th colspan="2" scope="rowgroup" style="text-align:left;padding:3px 7px;background:#eaf0f5;color:#354b5c;font-size:11px">'+escape(section)+'</th></tr>';
   const lines=events.map(r=>'<tr><td>'+Number(r.points).toFixed(1)+'</td><td>'+escape(r.event)+'</td></tr>').join('');
   return '<tbody>'+heading+lines+'</tbody>';
  }).join('');
  const teamLogo=club.logo?'<img src="'+escape(club.logo)+'" alt="" width="64" height="64" style="object-fit:contain;flex:none">':'';
  const totalHeader='<header style="display:flex;align-items:flex-start;justify-content:space-between;gap:8px"><div style="min-width:0"><strong>'+escape(club.name)+'</strong><small style="display:block">Week '+escape(week)+' · Starting lineup</small></div>'+teamLogo+'</header>';
  statPopup.innerHTML=totalHeader+'<table aria-label="Team scoring breakdown"><thead><tr><th>Points</th><th>Team stat line</th></tr></thead>'+(body||'<tbody><tr><td colspan="2">No scoring events reported yet.</td></tr></tbody>')+'<tfoot><tr><th>'+Number(club.score).toFixed(1)+'</th><th>Total Points</th></tr></tfoot></table>'+(missing.length?'<p class="gm-live-stat-note">Awaiting detail for '+missing.map(p=>escape(displayPlayerName(p.name))).join(', ')+'.</p>':'');
  positionStatsPopup(anchor);
 }
 function positionStatsPopup(anchor){
  statPopup.style.maxHeight='calc(100vh - 16px)';
  statPopup.style.overflowY='auto';
  statPopup.hidden=false;
  const cells=!anchor.dataset.matchup&&anchor.closest('tr')?.cells;
  const name=cells?.[0]?.getBoundingClientRect(),score=cells?.[1]?.getBoundingClientRect();
  const a=name&&score?{left:Math.min(name.left,score.left),right:Math.max(name.right,score.right),top:Math.min(name.top,score.top)}:anchor.getBoundingClientRect();
  const b=statPopup.getBoundingClientRect();
  const matchup=cells?.[2]?.matches('[data-matchup]')?cells[2].getBoundingClientRect():null;
  const left=matchup&&statPopup.querySelector('[data-season-history]')?
   historyPopupLeft(a,matchup.left,b.width,innerWidth):
   Math.max(8,Math.min(a.right+7+b.width<=innerWidth-8?a.right+7:a.left-b.width-7,innerWidth-b.width-8));
  statPopup.style.left=left+'px';
  statPopup.style.top=Math.max(8,Math.min(a.top-8,innerHeight-b.height-8))+'px';
 }
 function closeLineup(){closeStats();clearTimeout(lineupHideTimer);container.querySelectorAll('[data-live-lineup][aria-expanded="true"]').forEach(b=>b.setAttribute('aria-expanded','false'));lineup.hidden=true;lineupTarget=null}
 function delayLineupClose(){clearTimeout(lineupHideTimer);lineupHideTimer=setTimeout(closeLineup,180)}
 function showLineup(id,panel,anchorId=id){
  loadMatchupIdentity();
  if(gameday||state.race!=='Live'||!snapshot)return;clearTimeout(lineupHideTimer);closePopup();
  const button=container.querySelector(`[data-live-panel="${panel}"][data-live-lineup="${anchorId}"]`),t=snapshot.teams.find(t=>t.id===id),named=DATA.weeks[DATA.through_week].find(t=>t.id===id);if(!button||!t)return;
  container.querySelectorAll('[data-live-lineup][aria-expanded="true"]').forEach(b=>b.setAttribute('aria-expanded','false'));button.setAttribute('aria-expanded','true');lineupTarget={id,panel,anchorId};lineup.dataset.teamId=id;lineup.dataset.anchorId=anchorId;
  lineup.innerHTML=starterMarkup({...named,...t,starters:t.starters,bench:t.bench,projectedScore:t.projectedScore,opponentIds:t.opponentIds});lineup.hidden=false;
  const box=$('bonus-design').getBoundingClientRect(),target=button.getBoundingClientRect();const cells=[...lineup.querySelectorAll('.gm-live-player-name')],ctx=document.createElement('canvas').getContext('2d');ctx.font=cells.length?getComputedStyle(cells[0]).font:'10px sans-serif';const starterWidth=Math.ceil(Math.max(0,...cells.map(c=>{ctx.font=getComputedStyle(c).font;const text=c.cloneNode(true);text.querySelectorAll('svg').forEach(n=>n.remove());return ctx.measureText(text.textContent).width+(c.querySelector('svg')?16:0)})))+10;lineup.querySelectorAll('.gm-live-players col:first-child').forEach(c=>c.style.width=starterWidth+'px');const scrollbarWidth=Math.max(0,lineup.offsetWidth-lineup.clientWidth-2);lineup.style.width=Math.min(starterWidth+349+scrollbarWidth,window.innerWidth-24)+'px';lineup.style.maxHeight=Math.min(660,window.innerHeight-24)+'px';
  const bounds=lineup.getBoundingClientRect();lineup.style.left=Math.max(12,Math.min(target.right+10,window.innerWidth-bounds.width-12))-box.left+'px';lineup.style.top=Math.max(12,Math.min(target.bottom+9,window.innerHeight-bounds.height-12))-box.top+'px';
  if(statTarget){if(statTarget.teamId===id)showStats(statTarget.id);else closeStats()}
 }
 container.addEventListener('mouseover',e=>{const b=e.target.closest('[data-live-lineup]');if(b&&!b.contains(e.relatedTarget))showLineup(b.dataset.liveLineup,b.dataset.livePanel)});
 container.addEventListener('mouseout',e=>{const b=e.target.closest('[data-live-lineup]');if(b&&!b.contains(e.relatedTarget)&&!lineup.contains(e.relatedTarget))delayLineupClose()});
 container.addEventListener('focusin',e=>{const b=e.target.closest('[data-live-lineup]');if(b)showLineup(b.dataset.liveLineup,b.dataset.livePanel)});
 container.addEventListener('focusout',e=>{if(e.target.closest('[data-live-lineup]')&&!lineup.contains(e.relatedTarget))delayLineupClose()});
 lineup.addEventListener('click',e=>{const b=e.target.closest('[data-live-bench]');if(!b)return;e.preventDefault();e.stopPropagation();const id=b.dataset.liveBench,open=!expandedBenches.has(id);if(open)expandedBenches.add(id);else expandedBenches.delete(id);b.setAttribute('aria-expanded',String(open));b.textContent=open?'Hide bench':'Show bench';const panel=lineup.querySelector(`#live-bench-panel-${id}`);if(panel)panel.hidden=!open;lineup.style.maxHeight=Math.min(660,Math.max(180,window.innerHeight-lineup.getBoundingClientRect().top-12))+'px';clearTimeout(lineupHideTimer)});
 lineup.addEventListener('click',e=>{const b=e.target.closest('[data-live-opponent]');if(!b||!lineupTarget)return;e.preventDefault();e.stopPropagation();const {panel,anchorId}=lineupTarget;showLineup(b.dataset.liveOpponent,panel,anchorId);lineup.querySelector('[data-live-opponent][aria-selected="true"]')?.focus({preventScroll:true})});
 lineup.addEventListener('keydown',e=>{const tab=e.target.closest('.gm-live-match-tab');if(!tab||!['ArrowLeft','ArrowRight','Home','End'].includes(e.key)||!lineupTarget)return;e.preventDefault();e.stopPropagation();const tabs=[...lineup.querySelectorAll('.gm-live-match-tab')],i=tabs.indexOf(tab),next=e.key==='Home'?0:e.key==='End'?tabs.length-1:(i+(e.key==='ArrowRight'?1:-1)+tabs.length)%tabs.length,{panel,anchorId}=lineupTarget;showLineup(tabs[next].dataset.liveOpponent,panel,anchorId);lineup.querySelector('[aria-selected="true"]')?.focus({preventScroll:true})});
 lineup.addEventListener('mouseenter',()=>clearTimeout(lineupHideTimer));lineup.addEventListener('mouseleave',e=>{if(!statPopup.contains(e.relatedTarget))delayLineupClose()});lineup.addEventListener('focusin',()=>clearTimeout(lineupHideTimer));lineup.addEventListener('focusout',e=>{if(!lineup.contains(e.relatedTarget)&&!statPopup.contains(e.relatedTarget))delayLineupClose()});
 document.addEventListener('keydown',e=>{if(e.key==='Escape'){if(!statPopup.hidden)closeStats();else closeLineup()}});document.addEventListener('click',e=>{if(!e.target.closest('[data-live-lineup],[data-live-stats]')&&!lineup.contains(e.target)&&!statPopup.contains(e.target))closeLineup()});
 lineup.addEventListener('mouseover',e=>{const b=e.target.closest('[data-live-stats]');if(b&&!sameStatsRegion(b,e.relatedTarget))showStats(b.dataset.liveStats)});
 lineup.addEventListener('mouseout',e=>{const b=e.target.closest('[data-live-stats]');if(b&&!sameStatsRegion(b,e.relatedTarget)&&!statPopup.contains(e.relatedTarget))delayStatsClose()});
 lineup.addEventListener('focusin',e=>{const b=e.target.closest('[data-live-stats]');if(b)showStats(b.dataset.liveStats)});
 lineup.addEventListener('click',e=>{const b=e.target.closest('[data-live-stats]');if(b){e.preventDefault();e.stopPropagation();showStats(b.dataset.liveStats)}});
 lineup.addEventListener('scroll',closeStats,true);
 statPopup.addEventListener('mouseenter',()=>{clearTimeout(statHideTimer);clearTimeout(lineupHideTimer)});statPopup.addEventListener('mouseleave',e=>{delayStatsClose();if(!lineup.contains(e.relatedTarget))delayLineupClose()});
 statPopup.addEventListener('focusin',()=>{clearTimeout(statHideTimer);clearTimeout(lineupHideTimer)});statPopup.addEventListener('focusout',e=>{if(!statPopup.contains(e.relatedTarget)){delayStatsClose();if(!lineup.contains(e.relatedTarget))delayLineupClose()}});
 const repositionLineup=()=>{if(lineupTarget)showLineup(lineupTarget.id,lineupTarget.panel,lineupTarget.anchorId)};window.addEventListener('resize',repositionLineup);window.addEventListener('scroll',repositionLineup,{passive:true});for(const scroll of container.querySelectorAll('.gm-scroll'))scroll.addEventListener('scroll',closeLineup);
 function paintStatus(intro='Hover over a team for live scoring details',displaySnapshot=snapshot){
  const shown=displaySnapshot,notice=shown?.fetchedAt===snapshot?.fetchedAt?refreshNotice:'';
  const age=shown?Date.now()-Date.parse(shown.fetchedAt):Infinity,stale=watchActive()&&age>150000;
  $('status-dot').className='gm-dot '+(error||stale?'preliminary':shown?'live':'');$('status').textContent=error?(shown?'Could not load newer scores · showing last update':'Live feed unavailable'):busy?'Refreshing MFL lineups and scores…':notice&&(!shown||stale)?notice+(stale?' · Waiting for newer scores':''):shown?(stale?'Waiting for newer scores · ':'')+(stale?'Updated ':'Live '+String.fromCodePoint(183)+' Updated ')+stamp.format(new Date(shown.fetchedAt)):'Loading live scores…';$('status').setAttribute('aria-live','polite');
  if(gameday&&shown&&(busy||error||age>150000)){
   $('status').textContent='Last update '+stamp.format(new Date(shown.fetchedAt))+
    (busy?' · Refreshing…':error?' · Refresh failed':'');
  }
  if(gameday&&shown?.forecastsPending&&recentScore(shown)&&!busy&&!error)
   $('status').textContent='MFL scores '+stamp.format(new Date(shown.fetchedAt))+(shown.recoveryCheckedAt?' · Recalculated estimates · Watch update pending':shown.retainedForecastAt?' · Last forecast '+stamp.format(new Date(shown.retainedForecastAt))+' · Refresh pending':' · Forecast pending');
  const showLiveStatus=$('status').textContent.startsWith('Live ');
  $('status-dot').parentElement.classList.toggle('gm-live-update',showLiveStatus);
  if(showLiveStatus){
    $('status-dot').classList.add('gm-live-update-dot');
    const label=document.createElement('span');
    label.className='gm-live-status-label';
    label.textContent='Live';
    $('status').replaceChildren(label,$('status').textContent.slice(4));
  }
  $('race-summary').hidden=false;$('race-summary').innerHTML=`<span>${intro}</span><div class="gm-live-refresh-controls"><div class="gm-live-refresh-copy"><span>${shown?.forecastsPending?(gameday?(shown.generatedAt&&shown.teams.some(t=>t.starters.some(p=>p.cachedKickoffEstimate))?'MFL scores with confirmed finals and cached pregame estimates from '+escape(new Date(shown.generatedAt).toLocaleString('en-US',{timeZone:'America/New_York',month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit',timeZoneName:'short'}))+'. Incomplete totals and live odds are withheld.':'Lineups and scores refreshed. Win probabilities and any missing projections will update with the next forecast.'):'Lineups and scores are fresh · model projections and odds await the next complete collector update.'):watchActive()?'Scores re-scraped about once per minute during live hours.':'Lineups refresh hourly outside live hours.<br>Click Refresh to update lineups, scores, and forecasts.'}</span></div><button type="button" class="gm-live-refresh" data-live-refresh ${busy?'disabled aria-busy="true"':''}>${busy?'Refreshing…':'Refresh'}</button></div>`;
 }
 const activeLiveTab=()=>gameday?window.WeeklyMatchups?.isLiveWeek():state.race==='Live';
 const announce=()=>document.dispatchEvent(new CustomEvent('bonus-live-update'));
 function seedWatch(s){return s?.week>12&&s.bonusSnapshot?.week===12&&Number(s.officialCorrectionWeek)>=12;}
 function seedPanel(panel,conference){
  const projected=view==='projected',s=standings(snapshot,true,projected),cfg=seedSorts[panel];
  const names=Object.fromEntries(DATA.weeks[DATA.through_week].map(t=>[t.id,t]));
  const seedData=snapshot.liveSeedWatch||{};
  const columns=[['rank','Seed'],['name','Team'],['ap','All-Play Record'],['points',projected?'Proj. Points':'Points']];
  if(!columns.some(([key])=>key===cfg.key)){cfg.key='rank';cfg.dir=1;}
  const rank=t=>seedData[t.id]?.[view];
  const name=t=>names[t.id]?.name||t.name||t.id;
  const value=t=>cfg.key==='rank'?rank(t)??99:cfg.key==='name'?name(t):t[cfg.key];
  const bracketGroup=t=>rank(t)==null?2:rank(t)<=7?0:1;
  const rows=s.rows.filter(t=>CONFERENCES[t.id]===conference&&name(t).toLowerCase().includes($('search').value.trim().toLowerCase())).sort((a,b)=>{
   const x=value(a),y=value(b);
   return bracketGroup(a)-bracketGroup(b)||cfg.dir*(typeof x==='string'?x.localeCompare(y):x-y)||a.rank-b.rank;
  });
  const table=$('live-'+panel+'-head').closest('table');
  table.classList.add('gm-seed-table');
  table.setAttribute('aria-label',conference+' live playoff seed standings');
  table.querySelector('colgroup').innerHTML='<col><col><col><col><col>';
  $('live-'+panel+'-title').innerHTML='<img class="gm-conference-logo" alt="" src="https://a.espncdn.com/i/teamlogos/nfl/500/'+conference.toLowerCase()+'.png"> '+conference+' · '+(projected?'Projected':'Current')+' Standings';
  $('live-'+panel+'-summary').textContent='Weeks 1–'+snapshot.week;
  $('live-'+panel+'-portrait-sort').setAttribute('aria-label','Sort '+conference+' standings');
  $('live-'+panel+'-conference').innerHTML='';
  $('live-'+panel+'-head').innerHTML='<tr>'+columns.map(([key,label])=>'<th scope="col" aria-sort="'+(cfg.key===key?(cfg.dir===1?'ascending':'descending'):'none')+'"><button type="button" class="gm-sort-heading" data-live-panel="'+panel+'" data-live-sort="'+key+'">'+label+' '+(cfg.key===key?(cfg.dir===1?'↑':'↓'):'↕')+'</button></th>').join('')+'<th scope="col">'+(snapshot.week<17?'W'+(snapshot.week+1):'Final')+' Seed Probabilities</th></tr>';
  $('live-'+panel+'-portrait-sort').replaceChildren(...columns.map(([key,label])=>new Option('Sort: '+label,key,key===cfg.key,key===cfg.key)));
  const formatChance=p=>p===1?'100%':p>.999?'>99.9%':(100*p).toFixed(1).replace(/\.0$/,'')+'%';
  $('live-'+panel+'-rows').innerHTML=rows.map((t,index)=>{
   const info=names[t.id]||{...t,name:name(t)},conf=CONFERENCES[t.id],seeds=seedData[t.id]?.probabilities;
   const seed=rank(t),group=bracketGroup(t);
   const boundary=index>0&&group===1&&bracketGroup(rows[index-1])===0;
   const eligible=Array.isArray(seeds)?seeds.flatMap((p,i)=>p>=.001&&(group===2||(i<7)===(group===0))?[{seed:i+1,p}]:[]):[];
   const shown=eligible.length>6?[...eligible].sort((a,b)=>b.p-a.p||a.seed-b.seed).slice(0,6).sort((a,b)=>a.seed-b.seed):eligible;
   const highest=Math.max(0,...eligible.map(item=>item.p));
   const chance=({seed,p})=>`<span class="gm-seed-chance"><strong>#${seed}:</strong> <span class="${p===highest?'gm-seed-top-prob':''}">${escape(formatChance(p))}</span></span>`;
   const more=eligible.filter(item=>!shown.includes(item));
   const details=more.length?`<details class="gm-seed-more"><summary aria-label="Show ${more.length} more seed probabilities">+${more.length}</summary><div class="gm-seed-chance-grid" style="--seed-more-rows:${Math.ceil(more.length/2)}">${more.map(chance).join('')}</div></details>`:'';
   const odds=shown.length?`<div class="gm-seed-chance-grid">${shown.map(chance).join('')}</div>${details}`:'—';
   return `<tr class="gm-conference-row ${escape(String(conf||'').toLowerCase())}${boundary?' gm-seed-boundary':''}" data-live-team="${escape(t.id)}"><td><strong class="gm-live-primary">${Number.isInteger(seed)?'#'+seed:'—'}</strong></td><td>${conf?liveTeam(info,panel):escape(name(t))}</td><td data-label="All-Play"><button type="button" class="gm-metric gm-live-primary" data-live-ap="${escape(t.id)}" data-live-ap-panel="${panel}" aria-describedby="bonus-live-ap-popup" aria-expanded="false" style="font:inherit;font-weight:700;color:inherit;border:0;background:none;padding:0;cursor:pointer;width:100%">${t.w}-${t.l}${t.t?'-'+t.t:''}</button><div class="gm-live-small">W${s.week}: ${nf.format(t.weekly.ap)} APW</div></td><td data-label="${projected?'Proj. Points':'Points'}"><strong class="gm-live-primary">${nf.format(t.points)}</strong><div class="gm-live-small">W${s.week}: ${Number(t.score).toFixed(1)}</div></td><td data-label="${snapshot.week<17?'W'+(snapshot.week+1)+' Seed Odds':'Final Seed Odds'}"><div class="gm-seed-chances">${odds||'—'}</div></td></tr>`;
  }).join('');
 }
 function draw(){hideLiveAp();
  if(gameday||state.race!=='Live')return;if(snapshot?.forecastsPending&&view==='projected')view='current';closePopup();container.hidden=false;$('race-view').hidden=true;document.querySelector('.gm-outlook-nav').hidden=true;document.querySelector('.gm-method').hidden=true;$('download').hidden=true;
  document.querySelectorAll('[data-race]').forEach(b=>{const yes=b.dataset.race==='Live';b.setAttribute('aria-selected',yes);b.tabIndex=yes?0:-1});container.querySelectorAll('[data-live-view]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.liveView===view));$('gm-live-search').value=$('search').value;
  const postseason=seedWatch(snapshot);$('outlook').textContent=postseason?'Live Playoff Seed Watch':'Live Bonus Game Watch';$('through').textContent=snapshot?.bonusComplete?'Bonus Games complete · Live matchups: Week '+snapshot.week:snapshot?'Week '+snapshot.week+' · '+(matchupCaption(snapshot.teams,snapshot)==='Unofficial results'?'Unofficial results':'Provisional live standings'):'Current MFL live scoring';$('race-caption').textContent='';$('table-guide').textContent=view==='projected'?'Projected points use current scoring, calibrated pregame estimates, game clock and NFL score context.':'';
  paintStatus();
  if(!snapshot){$('footer').textContent='Waiting for a complete 32-team MFL live snapshot.';return}
  container.querySelector('.gm-live-grid').classList.toggle('gm-seed-grid',postseason);
  if(postseason){seedPanel('quarter','NFC');seedPanel('season','AFC');if(lineupTarget)showLineup(lineupTarget.id,lineupTarget.panel,lineupTarget.anchorId);$('footer').textContent=snapshot.seedForecastAt?'Seeds and odds from the last complete forecast · '+stamp.format(new Date(snapshot.seedForecastAt)):snapshot.liveSeedWatch?'Seeds follow All-Play within each bracket, with Points For breaking ties.':'Seed odds are waiting for a complete forecast update.';return;}
  panelMarkup('quarter');panelMarkup('season');if(lineupTarget)showLineup(lineupTarget.id,lineupTarget.panel,lineupTarget.anchorId);
  $('footer').textContent=(view==='projected'?'Projections finish the current week only; later weeks are not added. Missing FS projections use YTD PPG when available. ':'')+(snapshot.bonusComplete||snapshot.complete?'Regular-season Bonus Games complete. ':'Provisional MFL live scores; official results remain in the quarterly tabs. ')+(watchActive()&&!snapshot.complete?'Automatic refresh every minute.':'Automatic refresh paused outside live-watch hours.')+(snapshot.teams.some(t=>t.potential===null)?' An unavailable Potential tiebreaker remains tied.':'');
 }
 let lastPregameCheck=0;
 // The primary Watch file is still read on every poll. Avoid demanding a
 // 90-second backup of an hourly publication far from the first kickoff.
 // A speculative download can expire while the rest of the page loads.
 // Retry the free published file once before requesting live computation.
 async function publishedRead(pending,started,url,read=fetch){
  const early=pending&&Date.now()-started<20000;
  if(early){
   const response=await pending;
   if(response?.ok||[401,403,429].includes(response?.status))return response;
  }
  try{return await read(url,{cache:'no-store',signal:AbortSignal.timeout(early?10000:20000)});}
  catch(e){if(!early)throw e;return {ok:false,status:0};}
 }
 function alternateDue(data,force,active,automaticGameday,now){
  const fetched=Date.parse(data.fetchedAt);
  if(!(force||active)||!(now-fetched>90000))return false;
  if(active||!automaticGameday||!completeGamedayForecast(data)||data.unverifiedFinalScores)return true;
  return pregameRecoveryDue(data,Date.parse(data.lineupsCheckedAt??data.manualFreshAt??data.fetchedAt),now);
 }
 function pregameRecoveryDue(latest,fresh,now){
  if(!Number.isFinite(fresh)||now-fresh<10*60000)return false;
  if(now-fresh>=75*60000||!completeGamedayForecast(latest)||latest.unverifiedFinalScores)return true;
  const players=latest.teams.flatMap(t=>[...t.starters,...(t.bench||[])]);
  const scheduled=players.filter(p=>p.gameStatus!=='Bye'&&!(p.gameStatus==='Final'&&Number(p.kickoff)>0&&Number(p.kickoff)*1000<=now)&&!(p.nflTeam==='FA'&&!p.kickoff));
  return !scheduled.length||scheduled.some(p=>!(Number(p.kickoff)*1000>now+3600000));
 }
 function stalePregameMatchup(now){
  if(!gameday||watchActive()||now-lastPregameCheck<5*60000)return null;
  const matchup=window.WeeklyMatchups?.refreshContext?.();
  if(!matchup||matchup.final)return null;
  const latest=canOverlay(matchup,snapshot)?snapshot:matchup;
  const fresh=Date.parse(latest.lineupsCheckedAt??latest.manualFreshAt??latest.fetchedAt);
  return pregameRecoveryDue(latest,fresh,now)?matchup:null;
 }
 // Start the first public score read alongside the matchup manifest.
 // Consume it once, leaving manual refresh and subsequent polling independent.
 const firstReadAt=Date.now();
 let firstRead=gameday?(window.gameDayEarlyRead||fetch('https://raw.githubusercontent.com/TheMathNinja/'+DATA.league+
  '-GM-Dashboard/live-bonus-watch/gameday.json?refresh='+firstReadAt,
  {cache:'no-store',signal:AbortSignal.timeout(6000)}).catch(()=>null)):null;
 function previewScore(candidate,base){
  if(!base||!canOverlay(base,candidate)||!completeGamedayForecast(candidate,base)||
     !recentScore(candidate)||stalledKickoff(candidate))return;
  if(candidate.teams.some(t=>[...t.starters,...(t.bench||[])].some(p=>p.nflGame&&p.gameStatus?.startsWith('Awaiting'))))return;
  if(window.WeeklyMatchups?.previewScore?.(candidate))sharedScore(candidate);
 }
 let lastRecovery=0,lastPublication,lastForecast;
 async function refresh(force=false,full=false,pregamePoll=false,matchup=null){
  if(busy||(!force&&!watchActive()&&!pregamePoll)||!activeLiveTab())return;const minute=Math.floor(Date.now()/60000);if(!force&&minute===lastAttempt)return;lastAttempt=minute;busy=true;error='';refreshNotice='';draw();announce();
  try{if(full&&(matchup||snapshot)){
   const sameWeek=snapshot&&matchup&&sameCalibration(matchup,snapshot)&&snapshot.league===matchup.league&&snapshot.season===matchup.season&&snapshot.week===matchup.week;
   const base=matchup&&(!sameWeek||Date.parse(matchup.fetchedAt)>Date.parse(snapshot.fetchedAt))?matchup:snapshot;
   note('Requesting MFL refresh',base);await acceptSnapshot(await (gameday?readGamedayForecast(base,fetch,true):readMflRefresh(base)));error='';refreshNotice='Lineups and scores refreshed from MFL at '+stamp.format(new Date(snapshot.fetchedAt));return;}const snapshotFile=gameday?'gameday.json':'live.json';const url=`https://raw.githubusercontent.com/TheMathNinja/${DATA.league}-GM-Dashboard/live-bonus-watch/${snapshotFile}?${force?'refresh='+Date.now()+'-'+Math.random().toString(36).slice(2):'minute='+minute}`;note('Requesting published snapshot',null,force?'manual':'poll');const pending=firstRead;
   firstRead=null;
   const r=await publishedRead(pending,firstReadAt,url);
   if(!r.ok){
    if(gameday){
     const context=matchup??window.WeeklyMatchups?.refreshContext?.();
     if(context&&!context.final){await acceptSnapshot(await readGamedayForecast(context));error='';return;}
    }
    note('Published snapshot HTTP error',null,String(r.status));throw Error('Live snapshot unavailable');
   }let data=await r.json();note('Published snapshot received',data);
   if(gameday&&data?.refreshPolicy==='coherent-v1')lastPublication=data;
   if(gameday&&completeGamedayForecast(data)&&(!lastForecast||Date.parse(data.fetchedAt)>=Date.parse(lastForecast.fetchedAt)))lastForecast=data;
   if(gameday&&!full)previewScore(data,matchup??window.WeeklyMatchups?.refreshContext?.());
   // An on-demand forecast can be newer than the scheduled file for hours.
   // Check the age of the displayed lineup before rejecting an older file.
   if(gameday&&!full&&pregamePoll&&snapshot?.publicationGeneratedAt&&
      snapshot.week===data.week&&Date.parse(snapshot.fetchedAt)>Date.parse(data.fetchedAt)){
    const due=stalePregameMatchup(Date.now());
    if(due){
     lastPregameCheck=Date.now();
     await acceptSnapshot(await readGamedayForecast(due));
     error='';return;
    }
    if(!watchActive()&&recentScore(snapshot))return;
   }
   if(stalledKickoff(data)||(alternateDue(data,force,watchActive(),gameday&&!full,Date.now()))||(snapshot&&Date.parse(data.fetchedAt)<Date.parse(snapshot.fetchedAt))){
    // Raw branch URLs can serve an older CDN copy despite cache-busting. Use
    // the public contents API only when that copy is stale or moves backward.
    note('Requesting alternate snapshot',data,stalledKickoff(data)?'Pregame clock after kickoff':'Snapshot timestamp');
    try{const latest=await fetch(`https://api.github.com/repos/TheMathNinja/${DATA.league}-GM-Dashboard/contents/${snapshotFile}?ref=live-bonus-watch&check=${Date.now()}`,{cache:'no-store',headers:{Accept:'application/vnd.github.raw+json'},signal:AbortSignal.timeout(gameday&&pending?2500:15000)});if(!latest.ok){note('Alternate snapshot HTTP error',null,String(latest.status));throw Error('Newest score check unavailable');}let candidate=await latest.json();if(candidate.encoding==='base64'&&candidate.content)candidate=JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(candidate.content.replace(/\s/g,'')),c=>c.charCodeAt(0))));note('Alternate snapshot received',candidate);if(Date.parse(candidate.fetchedAt)>=Date.parse(data.fetchedAt))data=candidate;else note('Alternate snapshot skipped',candidate,'Older than published snapshot');}catch(e){note('Alternate check failed',null,e.name);error=String(e.message||e)}
   }if(gameday&&(!recentScore(data)||!completeGamedayForecast(data,matchup??window.WeeklyMatchups?.refreshContext?.())||(watchActive()&&Date.now()-Date.parse(data.fetchedAt)>90000))){
    const context=matchup??window.WeeklyMatchups?.refreshContext?.();
    if(context&&!context.final){
     if(!full)previewScore(data,context);
     note('Published forecast incomplete or stale; requesting complete forecast',data);
     try{await acceptSnapshot(await readGamedayForecast(context));error='';return;}
     catch(directError){if(watchActive()||!recentScore(data)||!completeGamedayForecast(data,matchup??window.WeeklyMatchups?.refreshContext?.()))throw directError;}
    }
    if(!completeGamedayForecast(data,matchup??window.WeeklyMatchups?.refreshContext?.()))throw Error('Complete forecast temporarily unavailable');
   }if(data.league!==DATA.league||data.season!==DATA.season){note('Snapshot rejected',data,'Wrong league or season');throw Error('Wrong scoring season');}const races=bonusView(data);if(!races){note('Snapshot rejected',data,'Completed Bonus standings unavailable');throw Error('Completed Bonus standings unavailable');}standings(races);standings(races,true);standings(races,false,true);standings(races,true,true);const unchanged=snapshot&&JSON.stringify(snapshot.teams)===JSON.stringify(data.teams)&&JSON.stringify(snapshot.completed)===JSON.stringify(data.completed);if(snapshot?.forecastsPending&&data.week===snapshot.week&&Date.parse(data.fetchedAt)<Date.parse(snapshot.fetchedAt)){note('Snapshot skipped',data,'Keeping newer manual refresh');refreshNotice='Lineups and scores are fresh · waiting for updated model forecasts';return;}if(full&&snapshot&&Date.parse(data.fetchedAt)<Date.parse(snapshot.fetchedAt))data=snapshot;if(gameday&&snapshot?.publicationGeneratedAt&&data.week===snapshot.week&&Date.parse(data.fetchedAt)<Date.parse(snapshot.fetchedAt))return;if(snapshot&&Date.parse(data.fetchedAt)<Date.parse(snapshot.fetchedAt)){note('Snapshot rejected',data,'Older than latest accepted snapshot');throw Error('Older live snapshot received');}if(full){data=await (gameday?readGamedayForecast(data,fetch,true):readMflRefresh(data));error='';}await acceptSnapshot(data);if(!full&&pregamePoll){
    const stale=stalePregameMatchup(Date.now());
    if(stale){
     lastPregameCheck=Date.now();
     await acceptSnapshot(await readGamedayForecast(stale));
     error='';
    }
   }
   if(full)refreshNotice='Lineups and scores refreshed from MFL at '+stamp.format(new Date(data.fetchedAt));else if(force)refreshNotice='Loaded published MFL snapshot from '+stamp.format(new Date(data.fetchedAt))}catch(e){
   const stale=!full&&pregamePoll?stalePregameMatchup(Date.now()):null;
   if(stale){
    lastPregameCheck=Date.now();
    try{await acceptSnapshot(await readGamedayForecast(stale));error='';return}
    catch(directError){e=directError}
   }
   const context=gameday&&(matchup??window.WeeklyMatchups?.refreshContext?.());
   if(context&&!context.final&&(e.forecastStatus===503||watchActive())&&Date.now()-lastRecovery>=55000&&
      !(snapshot?.week===context.week&&!snapshot.forecastsPending&&recentScore(snapshot)&&Date.now()-Date.parse(snapshot.fetchedAt)<90000)){
    lastRecovery=Date.now();
    try{
     let sample;
     const raw=await readMflRefresh(cachedPregameInputs(context,lastPublication),fetch,true,true,x=>sample=x);
     const fresh=await reconcileNflFinals(raw).catch(()=>raw);
     const prior=[snapshot,lastForecast,lastPublication,context].filter(x=>x&&canOverlay(forecastContext(context),x)&&completeGamedayForecast(x,context))
      .sort((a,b)=>Date.parse(b.fetchedAt)-Date.parse(a.fetchedAt))[0];
     const aligned=prior&&recoverySchedule(prior,fresh,context);
     if(!aligned?.rerunSchedule)retainSettledOdds(context,fresh,aligned);
     await recoverChanges(aligned,fresh,sample);
     for(const team of fresh.teams)team.seconds=team.starters.reduce((sum,p)=>sum+p.seconds,0);
     if(prior)lastForecast=prior;
     if(canOverlay(context,fresh)&&!(snapshot?.week===fresh.week&&Date.parse(snapshot.fetchedAt)>Date.parse(fresh.fetchedAt))){
      snapshot=fresh;error='';note('MFL scores verified, forecast pending',fresh);return;
     }
    }catch{note('MFL score recovery unavailable',context);}
   }
   note('Refresh failed',null,e.name);error=String(e.message||e);
  }finally{if(snapshot)snapshot=await reconcileNflFinals(snapshot).catch(()=>snapshot);busy=false;draw();announce()}
 }
 function renderLive(){draw();if(!snapshot)refresh(true);else refresh(false)}
 window.BonusLiveWatch={recentScore,restoreLatest,render:renderLive,leave,refresh,paintStatus,getSnapshot:()=>snapshot,getBusy:()=>busy,note,overlayIssue,inWindow:watchActive};
 container.addEventListener('change',e=>{const panel=e.target.dataset.portraitLiveSort,key=e.target.value;if(panel&&key)$('live-'+panel+'-head').querySelector('[data-live-sort="'+key+'"]').click();});
 document.addEventListener('click',e=>{if(gameday||state.race!=='Live')return;const b=e.target.closest('[data-live-refresh],[data-live-sort],[data-live-view],[data-live-lineup]');if(!b)return;if(b.hasAttribute('data-live-view')){view=b.dataset.liveView;draw()}else if(b.hasAttribute('data-live-lineup')){showLineup(b.dataset.liveLineup,b.dataset.livePanel)}else if(b.hasAttribute('data-live-refresh'))refresh(true,!seedWatch(snapshot));else{const cfg=(seedWatch(snapshot)?seedSorts:sorts)[b.dataset.livePanel],key=b.dataset.liveSort;cfg.dir=key===cfg.key?-cfg.dir:key==='rank'||key==='name'?1:-1;cfg.key=key;draw()}});
 document.addEventListener('visibilitychange',()=>{if(!document.hidden&&activeLiveTab())refresh(false,false,true)});
 function tick(){if(!document.hidden&&activeLiveTab()){draw();announce();refresh(false,false,true)}setTimeout(tick,60100-Date.now()%60000)}setTimeout(tick,60100-Date.now()%60000);
 if(!gameday&&state.race==='Live')renderLive();
})();

