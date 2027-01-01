/* Published-week selection; shared Live Watch player formatting and model. */
(()=>{
 const escape=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const rankInk=rank=>{const hue=120*(32-rank)/31;return `light-dark(hsl(${hue} 65% 28%),hsl(${hue} 68% 72%))`};
 const fmt=v=>v==null?'—':Number(v).toFixed(1),percent=v=>v==null?'—':(100*v).toFixed(1)+'%';
 function rankingWeek(matchupWeek){return Math.min(matchupWeek-1,12);}
 function standingsForWeek(context,matchupWeek){return context?.weeks?.[String(rankingWeek(matchupWeek))];}
 function publicationChanged(a,b){return !!a&&['generatedAt','publishedThroughWeek','modelId'].some(k=>String(a[k]??'')!==String(b[k]??''));}
 function pairs(teams){const byId=new Map(teams.map(t=>[t.id,t])),seen=new Set(),out=[];for(const t of teams)for(const id of t.opponentIds||[]){const other=byId.get(id),key=[t.id,id].sort().join('-');if(other&&id!==t.id&&!seen.has(key)){seen.add(key);out.push([t,other])}}return out}
 const verifiedScore=value=>typeof value==='number'&&Number.isFinite(value)?value:null;
 function orderGames(games,week,bracket,conferences){
  const side=clubs=>conferences[clubs[0].id]==='NFC'?0:1;
  const elo=clubs=>clubs.reduce((sum,t)=>sum+(Number.isFinite(t.elo)?t.elo:-Infinity),0);
  if(week<=12)return games.sort((a,b)=>side(a)-side(b)||elo(b)-elo(a));
  const seeds=new Map();
  for(const g of bracket)if(g.week===13||g.week===week){
   for(const t of g.teams)if(Number.isInteger(t.seed)&&(g.week===13||!seeds.has(g.conference+':'+t.name)))seeds.set(g.conference+':'+t.name,t.seed);
  }
  const best=clubs=>Math.min(...clubs.map(t=>seeds.get(conferences[t.id]+':'+t.name)??Infinity));
  function priority(clubs){
   const game=postseasonGame(bracket,week,clubs);
   if(game?.category==='championship')return 0;
   if(game?.category==='placement')return Number.parseInt(game.title.replace(/^Bragging Rights Game /,""),10)||50;
   const rung=ladderNumber(bracket,week,clubs);
   return rung?100+rung:200;
  }
  if(week===17){
   for(const clubs of games)clubs.sort((a,b)=>side([a])-side([b]));
   return games.sort((a,b)=>priority(a)-priority(b)||side(a)-side(b)||best(a)-best(b));
  }
  return games.sort((a,b)=>side(a)-side(b)||priority(a)-priority(b)||best(a)-best(b));
 }
 function conferenceColumns(entries,conferences){
  const nfc=[],afc=[];
  for(const entry of entries)(conferences[entry.clubs[0].id]==='NFC'?nfc:afc).push(entry);
  return Array.from({length:Math.max(nfc.length,afc.length)},(_,i)=>[nfc[i],afc[i]]).flat().filter(Boolean);
 }
 function ladderNumber(games,week,clubs){
  // Earlier rounds show just the MFL pair for the three-team bottom rung.
  const game=games.find(g=>g.week===week&&g.category==='ladder'&&clubs.every(t=>g.teams.some(p=>p.name===t.name)));
  return Number(game?.title.match(/^Consolation (?:Ladder )?Game (\d+)$/)?.[1]||0);
 }
 function postseasonGame(games,week,clubs){
  return games.find(g=>g.week===week&&g.teams.length===clubs.length&&clubs.every(t=>g.teams.some(p=>p.name===t.name)));
 }
 function mixedByeCard(games,week,clubs){
  if(clubs.length!==2)return false;
  const belongs=(team,category,title)=>games.some(g=>g.week===week&&g.category===category&&g.title===title&&g.teams.some(p=>p.name===team.name));
  return clubs.some((team,i)=>belongs(team,'championship','Bye')&&belongs(clubs[1-i],'ladder','Consolation Game 4'));
 }
 function postseasonScoring(games,week,clubs,final){
  const game=postseasonGame(games,week,clubs);
  const sameTeams=g=>g.teams.length===clubs.length&&clubs.every(t=>g.teams.some(p=>p.name===t.name));
  if(!game)return null;
  const sameEvent=g=>g.conference===game.conference&&g.category===game.category&&g.title===game.title&&sameTeams(g);
  const prior=games.find(g=>g.week===week-1&&g.remainingWeeks===2&&sameEvent(g));
  const rematch=game.category==='ladder'&&Number.isInteger(game.series?.startWeek)&&game.series.startWeek<week;
  if(!prior&&!rematch)return null;
  const past=rematch?games.filter(g=>g.week>=game.series.startWeek&&g.week<week&&sameEvent(g)).sort((a,b)=>a.week-b.week):[prior];
  const wins=rematch?{...(final&&game.series.winsAfter||game.series.priorWins)}:null;
  if(wins&&final&&!game.series.winsAfter&&clubs.every(t=>verifiedScore(t.score)!==null)){
   const ranked=[...clubs].sort((a,b)=>b.score-a.score||game.teams.find(t=>t.name===a.name).seed-game.teams.find(t=>t.name===b.name).seed);
   wins[ranked[0].name]++;
  }
  const scores=new Map(clubs.map(t=>{
   const previous=past.map(g=>[g.week,verifiedScore(g.teams.find(p=>p.name===t.name)?.points)]);
   const current=verifiedScore(t.score);
   const bank=previous[0]?.[1];
   return [t.id,{bank, weeks:[...previous,[week,current]],total:!rematch&&bank!=null&&(current!=null||!final)?bank+(current??0):null,
     record:wins?`${wins[t.name]}–${wins[clubs.find(o=>o.id!==t.id).name]}`:null}];
  }));
  return {title:game.title,scores,rematch};
 }
 function nextKickoff(teams,now=Date.now()){
  const players=teams.flatMap(t=>[...(t.starters||[]),...(t.bench||[])]),game=p=>p.nflGame||p.nflTeam||p.id;
  const confirmed=p=>!!p.gameStatus&&!['IR','Taxi','Pregame','Bye','Postponed','Suspended','Canceled','Cancelled'].includes(p.gameStatus)&&!p.gameStatus.startsWith('Awaiting');
  const started=new Set(players.filter(confirmed).map(game));
  const eligible=p=>p.gameStatus==='Pregame'&&!started.has(game(p))&&!['H','S','O','I','IR','IR-R','IR-PUP','IR-NFI','PUP','NFI'].includes(String(p.injuryStatus||'').toUpperCase())&&Number.isFinite(Number(p.kickoff))&&Number(p.kickoff)>0;
  const times=teams.flatMap(t=>(t.starters||[]).filter(eligible).map(p=>Number(p.kickoff)));if(!times.length)return null;
  const at=Math.min(...times);return {at,seconds:Math.ceil(at-now/1000),counts:teams.map(t=>(t.starters||[]).filter(p=>eligible(p)&&Number(p.kickoff)===at).length)};
 }
 function kickoffClock(seconds){seconds=Math.ceil(seconds);const sign=seconds<0?'-':'';seconds=Math.abs(seconds);const days=Math.floor(seconds/86400),hours=Math.floor(seconds%86400/3600),minutes=Math.floor(seconds%3600/60),rest=seconds%60;return sign+`${days?days+'d ':''}${String(hours).padStart(2,'0')}:${String(minutes).padStart(2,'0')}:${String(rest).padStart(2,'0')}`;}
 function stakeStanding(rows,id){
  const teams=new Map();for(const row of rows||[])for(const [team,value] of Object.entries(row.teamSwings||{})){if(value!=null&&Number.isFinite(Number(value)))teams.set(team,Number(value));}
  if(!teams.has(id))return null;const shift=teams.get(id),values=[...teams.values()],rounded=v=>Math.round(v*1e6)/1e6;
  return {shift,rank:1+values.filter(v=>rounded(v)>rounded(shift)).length,total:teams.size,hue:120*Math.max(0,shift)/Math.max(1e-9,...values)};
 }
 const {submissionTime,activeLineup,matchupStarted,teamAbbr}=globalThis.BonusLiveWatchCore||window.BonusLiveLineup;
 if(typeof document==='undefined'){globalThis.WeeklyMatchupsCore={orderGames,conferenceColumns,ladderNumber,rankingWeek,standingsForWeek,publicationChanged,pairs,postseasonScoring,submissionTime,nextKickoff,kickoffClock,activeLineup,stakeStanding,matchupStarted};return}
 const panel=document.getElementById('weekly-matchups');
 if(!panel)return;
 const toolbar=document.getElementById('gameday-week-toolbar')||panel;
 const matchupUrl=path=>new URL('../bonus-games/matchups/'+path,location.href);
 document.getElementById('season').textContent=DATA.season;
 let archivedOptimal;
 function withOfficialLineups(d,archive){
  if(!archive)return d;
  return {...d,teams:d.teams.map(t=>({...t,optimalLineup:t.optimalLineup||archive[t.id]}))};
 }
 let stakes={weeks:{},gamesOfTheWeek:[]};
 let manifest=null,week=null,data=null,error='',busy=false,request=0;const cache=new Map(),expanded=new Set(),collapsedBenches=new Set();
 const shared=()=>window.BonusLiveLineup;
 const liveService=()=>window.BonusLiveWatch;
 const isLiveWeek=()=>week===manifest?.currentWeek&&!data?.final;
 function applyLive(candidate){
  const service=liveService(),live=candidate??service?.getSnapshot();
  if(!isLiveWeek()||!live)return false;
  if(!shared().canOverlay(data,live)){
   service.note?.('Matchup overlay skipped',live,service.overlayIssue?.(data,live));
   return false;
  }
  if(week===15 && !data.final && data.teams.some(t=>{
   const fresh=live.teams.find(x=>x.id===t.id);
   return !fresh || String(fresh.opponentIds)!==String(t.opponentIds);
  }))return false;
  service.note?.('Matchup overlay applied',live);
  const names=new Map(data.teams.map(t=>[t.id,t]));data={...data,fetchedAt:live.fetchedAt,liveProbabilityModel:live.liveProbabilityModel,forecastsPending:!!live.forecastsPending,recoveryCheckedAt:live.recoveryCheckedAt,retainedForecastAt:live.retainedForecastAt,forecastAsOf:live.forecastAsOf,manualFreshAt:live.manualFreshAt,scoresCheckedAt:live.scoresCheckedAt,lineupsCheckedAt:live.lineupsCheckedAt,teams:live.teams.map(t=>{
   const previous=names.get(t.id);
   return {...previous,...t,lastSimulation:t.lastSimulation,postseasonWin:t.postseasonWin};
  })};cache.set(week,data);return true;
 }

 const stakeFmt=v=>v==null?'—':String(Math.round(Number(v)));
 function matchupStakes(a,b){
  if(Number(data?.week??week)>12)return '';
  const row=(stakes.weeks?.[week]||[]).find(r=>r.teamIds.includes(a.id)&&r.teamIds.includes(b.id));
  return `<div class="wm-stakes"><button type="button" class="wm-stakes-trigger" data-wm-stakes="${a.id},${b.id}" aria-describedby="wm-stakes-popup">Playoff Percentage Points on the Line: ${row?`<strong>${stakeFmt(row.combinedSwing)}%</strong>`:'Not archived'}</button>${row?`${Number(stakeFmt(row.combinedSwing))!==0&&row.teamSwings?` (${escape(teamAbbr(a))} ${stakeFmt(row.teamSwings[a.id])} | ${escape(teamAbbr(b))} ${stakeFmt(row.teamSwings[b.id])})`:''}`:''}</div>`;
 }
 const stakesPopup=document.createElement('div');stakesPopup.id='wm-stakes-popup';stakesPopup.className='wm-stakes-popup';stakesPopup.setAttribute('role','tooltip');stakesPopup.hidden=true;panel.parentElement.append(stakesPopup);
 let stakesAnchor=null,stakesTimer=null;
 function hideStakes(){clearTimeout(stakesTimer);stakesPopup.hidden=true;stakesAnchor=null;}
 function delayHideStakes(){clearTimeout(stakesTimer);stakesTimer=setTimeout(hideStakes,120);}
 function showStakes(anchor){
  clearTimeout(stakesTimer);stakesAnchor=anchor;
  const ids=anchor.dataset.wmStakes.split(','),row=(stakes.weeks?.[week]||[]).find(r=>ids.every(id=>r.teamIds.includes(id)));
  stakesPopup.innerHTML=`<strong class="wm-stakes-title">Playoff odds · Week ${week}</strong><table><thead><tr><th>Team</th><th>With win</th><th>With loss</th><th>Shift</th></tr></thead><tbody>${ids.map(id=>{const t=data.teams.find(t=>t.id===id),o=row?.teamPlayoffOdds?.[id],shift=o?o.ifWin-o.ifLoss:null,standing=stakeStanding(stakes.weeks?.[week],id);return `<tr><th>${t?.logo?`<img src="${escape(t.logo)}" alt="">`:''}${escape(teamAbbr(t||{id}))}</th><td>${o?stakeFmt(o.ifWin)+'%':'—'}</td><td>${o?stakeFmt(o.ifLoss)+'%':'—'}</td><td>${shift==null?'—':`<span class="wm-stakes-shift" style="color:light-dark(hsl(${standing?.hue||0} 65% 28%),hsl(${standing?.hue||0} 68% 72%))"${standing?` title="Weekly league rank: ${standing.rank} of ${standing.total}; largest shift first"`:''}>${stakeFmt(shift)}%${standing?` <span class="wm-stakes-rank">(#${standing.rank})</span>`:''}</span>`}</td></tr>`}).join('')}</tbody></table>${ids.every(id=>row?.teamPlayoffOdds?.[id])?'':'<small>Conditional odds were not archived for this week.</small>'}`;
  stakesPopup.hidden=false;const r=anchor.getBoundingClientRect(),w=stakesPopup.offsetWidth,h=stakesPopup.offsetHeight;
  stakesPopup.style.left=Math.max(8,Math.min(innerWidth-w-8,r.left+r.width/2-w/2))+'px';stakesPopup.style.top=Math.max(8,r.bottom+h+8<=innerHeight?r.bottom+8:r.top-h-8)+'px';
 }
 panel.addEventListener('pointerover',e=>{const a=e.target.closest('[data-wm-stakes]');if(a&&a!==stakesAnchor)showStakes(a);});
 panel.addEventListener('pointerout',e=>{if(e.target.closest('[data-wm-stakes]')&&!e.relatedTarget?.closest?.('[data-wm-stakes]'))delayHideStakes();});
 panel.addEventListener('focusin',e=>{const a=e.target.closest('[data-wm-stakes]');if(a)showStakes(a);});
 panel.addEventListener('focusout',e=>{if(e.target.closest('[data-wm-stakes]'))delayHideStakes();});
 panel.addEventListener('click',e=>{const a=e.target.closest('[data-wm-stakes]');if(a){e.preventDefault();e.stopPropagation();showStakes(a);}});
 stakesPopup.addEventListener('pointerenter',()=>clearTimeout(stakesTimer));stakesPopup.addEventListener('pointerleave',delayHideStakes);
 document.addEventListener('keydown',e=>{if(e.key==='Escape')hideStakes();});document.addEventListener('pointerdown',e=>{if(!e.target.closest('[data-wm-stakes],#wm-stakes-popup'))hideStakes();});window.addEventListener('resize',hideStakes);window.addEventListener('scroll',hideStakes,true);
 function featuredMatchup(a,b){
  const matches=(label,t)=>label===teamAbbr(t)||label===t.name;
  return stakes.gamesOfTheWeek?.find(r=>Number(r.week)===week&&((matches(r.team_a,a)&&matches(r.team_b,b))||(matches(r.team_a,b)&&matches(r.team_b,a))));
 }
 function blurbAttributes(featured){
  const blurb=featured?.blurb?.trim();
  return blurb?` title="${escape(blurb)}" aria-description="${escape(blurb)}"`:'';
 }
 function goldStar(a,b){
  const featured=featuredMatchup(a,b);if(!featured)return '';
  return `<span class="wm-gotw"${blurbAttributes(featured)}><svg width="15" height="15" viewBox="0 0 24 24" role="img" aria-label="Game of the Week"><path d="m12 2 3 6.3 7 .9-5.1 4.9 1.3 6.9-6.2-3.3L5.8 21l1.3-6.9L2 9.2l7-.9Z" fill="#c7911e"/></svg> Game of the Week</span>`;
 }
 let refreshedStandings=null, postseasonBracket=null;
 const postseasonGameday=()=>week>12&&location.pathname.split('/').includes('gameday');
 function seasonRank(t,compact=false){
  if(postseasonGameday()){
   const conference=CONFERENCES[t.id];
   const entry=(postseasonBracket?.games||[]).filter(g=>g.week===13&&g.conference===conference)
    .flatMap(g=>g.teams).find(team=>team.name===t.name);
   if(!Number.isInteger(entry?.seed))return '';
   return `<span class="${compact?'wm-mini-rank':'wm-rank'}" title="${escape(conference)} bracket seed">${entry.seed}</span>`;
  }
  const rows=(standingsForWeek(refreshedStandings,week)||standingsForWeek(DATA,week)||[]).map(t=>({id:t.id,e:(t.events||[]).find(e=>e.event==='All-Season')})).filter(t=>t.e&&t.e.elapsed>0);
  rows.sort((a,b)=>b.e.ap-a.e.ap||b.e.points-a.e.points||b.e.potential_points-a.e.potential_points);
  if(compact)return '';
  const ix=rows.findIndex(r=>r.id===t.id);if(ix<0)return '';
  const e=rows[ix].e,rank=1+rows.filter(r=>r.e.ap>e.ap||(r.e.ap===e.ap&&(r.e.points>e.points||(r.e.points===e.points&&r.e.potential_points>e.potential_points)))).length;
  return `<span class="wm-rank" title="${week>12?'Final regular-season':'Seasonlong'} All-Play rank${week>12?'':' entering Week '+week}; PF, then Potential Points break ties">${rank}</span>`;
 }
 function kickoffMarkup(...clubs){
  if(data?.final)return '';const next=nextKickoff(clubs);if(!next)return '';
  const hue=140-100*Math.max(0,Math.min(1,next.seconds/21600)),color=next.seconds>86400?'var(--gm-muted,#687386)':`light-dark(hsl(${hue} 80% 33%),hsl(${hue} 85% 72%))`;
  const when=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',weekday:'short',hour:'numeric',minute:'2-digit',timeZoneName:'short'}).format(new Date(next.at*1000));
  return `<span class="wm-kickoff" style="--wm-kickoff-color:${color}" title="Scheduled NFL kickoff: ${escape(when)}. Counts include available starters, not bench players."><span>${shared().weekStarted(data)?'Next Kickoff':'First Kickoff'}: <strong>${kickoffClock(next.seconds)}</strong></span><small>${clubs.map((team,i)=>escape(teamAbbr(team))+' '+next.counts[i]).join(' · ')} starters kicking off</small></span>`;
 }
 function updateKickoffs(){if(!data)return;for(const {clubs,bye} of gamedayEntries()){const key=bye?byeKey(clubs):clubs.map(t=>t.id).sort().join('-'),node=panel.querySelector(`[data-wm-kickoff="${key}"]`);if(node)node.innerHTML=kickoffMarkup(...clubs);const card=panel.querySelector(`[data-wm-match="${key}"]`);if(card&&card.dataset.wmStarted!==String(data.final||shared().weekStarted(data))){draw();return;}}}
 function teamLive(t){return !data?.final&&shared().teamProgress(t).playing>0;}
 function teamLiveBadge(t){return teamLive(t)?'<span class="wm-team-live" style="display:inline-flex;align-items:center;gap:3px;margin-left:4px;white-space:nowrap;font-size:10px;font-weight:600;color:var(--gm-live-blue-ink,light-dark(#1765ae,#79baff))"><span aria-hidden="true" style="width:6px;height:6px;border-radius:50%;background:var(--gm-live-blue,#2585e6);display:inline-block"></span>Live</span>':'';}
 const lineupDot=t=>shared().lineupDot(t,true);
 const teamScore=t=>Number(t.score)===0&&t.score!=null&&!data?.final&&!matchupStarted([t])?'0':fmt(t.score);
 function actualMoneyLeader(t){
  const conference=CONFERENCES[t.id],score=v=>v==null||v===''||!Number.isFinite(Number(v))?null:Math.round(Number(v)*10);
  if(!['NFC','AFC'].includes(conference)||score(t.score)===null||score(t.score)===0)return false;
  const peers=(data?.teams||[]).filter(x=>CONFERENCES[x.id]===conference&&score(x.score)!==null);
  if(!peers.length||(!data?.final&&!peers.some(x=>score(x.score)!==0)))return false;
  return score(t.score)===Math.max(...peers.map(x=>score(x.score)).filter(value=>value!==0));
 }
 const projectionRank=(t,inheritFont=false,showMoney=true)=>{
  const rank=shared().projectedPointsMarkup(t,data?.teams||[],CONFERENCES,!!data?.final,inheritFont,'none');
  return rank+(!showMoney||inheritFont||data?.final?'':actualMoneyMarker(t));
 };
 function finalScoreRank(t,afterDot=false){
  const score=verifiedScore(t.score);
  if(!data.final||score===null)return '';
  const rank=1+data.teams.filter(team=>verifiedScore(team.score)!==null&&Math.round(team.score*10)>Math.round(score*10)).length;
  const ending=rank%100>=11&&rank%100<=13?'th':({1:'st',2:'nd',3:'rd'}[rank%10]||'th');
  return ` <span class="wm-metric-rank" style="color:${rankInk(rank)}${afterDot?';position:absolute;left:calc(100% + 22px);top:50%;transform:translateY(-50%);white-space:nowrap;font-size:11px;font-weight:600':''}" title="Final weekly score rank across the league; equal scores share a rank">(${rank}${ending})</span>`;
 }
 const actualMoneyMarker=t=>actualMoneyLeader(t)?`<span style="color:light-dark(#218447,#71d991);font-size:11px;font-weight:800" role="img" aria-label="${CONFERENCES[t.id]} highest actual weekly score" title="${CONFERENCES[t.id]} highest actual weekly score">$</span> ` : '';
 function progressMarkup(t){
  if(data.final||!shared().weekStarted(data))return '';
  return `<div class="wm-team-progress" data-wm-progress="${escape(t.id)}">${shared().activityMarkup(t,[t])}</div>`;
 }
 function cumulativeProbability(t,postseason){
  const odds=t.postseasonWin;
  if(!odds||odds.week!==week)return null;
  if(Object.keys(odds.banked).length!==postseason.scores.size)return null;
  for(const [id,scoring] of postseason.scores){
   const points=scoring.weeks[0][1];
   if(points==null||odds.banked[id]!==Math.round(points*10))return null;
  }
  return odds;
 }
 function threeTeamOdds(t,clubs,postseason){
  if(postseason&&!postseason.rematch)return cumulativeProbability(t,postseason);
  const odds=t.postseasonWin;
  if(odds?.week===week&&Object.keys(odds.banked||{}).length===3&&clubs.every(c=>odds.banked[c.id]===0))return odds;
 }
 // Each refresh checks the actual pair or playoff group, including banked scores.
 function forecastNotice(t,other,bye,postseason,clubs,projection,prob){
  if(data.final)return '';
  const missingPoints=verifiedScore(projection)==null;
  const missingOdds=!bye&&(other||clubs.length===3)&&!(Number.isFinite(prob?.win)&&prob.win>=0&&prob.win<=1);
  if(!missingPoints&&!missingOdds)return '';
  const old=t.lastSimulation,values=[];
  const age=Date.now()-Date.parse(old?.at);
  if(age>=0&&age<=86400000){
   const prior={...old,id:t.id};
   const round=postseason&&!postseason.rematch;
   const odds=clubs.length===3?threeTeamOdds(prior,clubs,postseason):round?cumulativeProbability(prior,postseason):prior.liveMatchups?.[other?.id];
   const bank=round?verifiedScore(postseason.scores.get(t.id)?.bank):0;
   if(missingPoints&&bank!=null&&verifiedScore(old.projectedScore)!=null)values.push('Proj. '+fmt(bank+old.projectedScore));
   if(missingOdds&&Number.isFinite(odds?.win)&&odds.win>=0&&odds.win<=1)values.push('Win '+escape(shared().probabilityText(odds.win,false)));
  }
  const history=values.length?' · Last simulation (not current) '+new Date(old.at).toLocaleString('en-US',{timeZone:'America/New_York',month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit',timeZoneName:'short'})+' · '+values.join(' · '):'';
  return '<span data-forecast-pending style="display:block;white-space:normal;line-height:1.35">Forecast pending'+history+'</span>';
 }
 function cardTeam(t,other,bye=false,postseason=null,participants=[t,other]){
  const final=data.final,weeklyProb=(final?t.pregameMatchups:t.liveMatchups)?.[other?.id],projection=final?t.pregameProjectedScore:t.projectedScore,hue=120*Math.max(0,Math.min(1,weeklyProb?.win??.5));
  const scoring=postseason?.scores.get(t.id);
  const prob=participants.length===3?threeTeamOdds(t,participants,postseason):scoring&&!postseason.rematch?cumulativeProbability(t,postseason):weeklyProb;
  const twoLeg=!!scoring&&!postseason.rematch;
  const secondLegProjection=verifiedScore(t.projectedScore);
  const roundProjection=twoLeg&&scoring.bank!=null&&secondLegProjection!=null?scoring.bank+secondLegProjection:null;
  const headline=scoring?postseason.rematch?scoring.record:fmt(scoring.total):null;
  const seriesMarkup=scoring?`<strong class="wm-score"><span class="wm-projection-anchor"${postseason.rematch?'':` data-score-key="team:${t.id}" data-score-value="${headline}"`}>${headline}${lineupDot(t)}</span><small>${postseason.rematch?(final?'Series record · Final':'Series record'):(final?'Final':'Points')}</small></strong><div class="wm-week-breakdown">${scoring.weeks.map(([w,points])=>`<span>Week ${w}: ${final&&w===week?actualMoneyMarker(t):''}<span${final&&w===week&&actualMoneyLeader(t)?' class="wm-final-money-score wm-money-leader"':''}>${w===week?teamScore(t):fmt(points)}</span>${w===week?finalScoreRank(t):''}</span>`).join('')}</div>`:null;
  return `<div class="wm-team"><div class="wm-team-heading">${seasonRank(t)}${t.logo?`<img src="${escape(t.logo)}" alt="">`:''}<div><button type="button" class="wm-team-strength" data-wm-strength="${escape(t.id)}" data-wm-strength-name="${escape(t.name)}" aria-describedby="wm-strength-popup" aria-expanded="false">${escape(t.name)}<span class="wm-muted">${escape(String(t.record??'').replace(/^(\d+)-(\d+)-0$/, '$1-$2'))} · Elo ${t.elo==null?'—':Math.round(t.elo)}</span></button></div></div><div class="wm-numbers">${seriesMarkup??`<strong class="wm-score${actualMoneyLeader(t)?' wm-money-score-block':''}"><span class="wm-projection-anchor" data-score-key="team:${t.id}" data-score-value="${teamScore(t)}">${final?actualMoneyMarker(t):''}${teamScore(t)}${lineupDot(t)}${finalScoreRank(t,true)}</span><small>${final?'Final':'Points'}</small></strong>`}${progressMarkup(t,other)}${twoLeg&&!final?`<span>Proj. points ${fmt(roundProjection)}${roundProjection!=null?` (W${week} ${fmt(secondLegProjection)}${projectionRank(t,false,false)})`:''}</span>`:`<span>${final?'Pregame proj. '+fmt(projection)+projectionRank(t):'Proj. points '+fmt(t.projectedScore)+projectionRank(t)}</span>`}${!other&&!bye&&!twoLeg&&participants.length!==3?'':bye?'<span class="wm-bye-label"><b>BYE</b></span>':`<span class="wm-win" style="color:light-dark(hsl(${hue} 65% 28%),hsl(${hue} 68% 72%))">${twoLeg?'Win probability':scoring?'Weekly win probability':final?'Pregame win':'Win probability'} <b>${shared().probabilityText(prob?.win,!final&&shared().matchupDone(participants))}</b>${shared().tieMarkup(prob)}</span>`}${forecastNotice(t,other,bye,postseason,participants,twoLeg?roundProjection:projection,prob)}</div></div>`;
 }
 const lineupColumns='<colgroup><col style="width:36%"><col style="width:12%"><col style="width:24%"><col style="width:15%"><col style="width:13%"></colgroup>';
 let lineupStats=null;
 function projectedMetrics(team){
  const total=data.final?team.pregameProjectedScore:team.projectedScore;
  if(!Number.isFinite(total))return {};
  const project=p=>({...p,score:data.final?(p.calibratedPregameProjection??p.pregameProjection??0):p.liveProjection});
  const starters=team.starters.map(project),bench=shared().eligibleBench(team.bench).map(project);
  if(!starters.every(p=>Number.isFinite(p.score)))return {};
  // Never reuse the actual optimal lineup to choose projected starters.
  const stats=shared().lineupEfficiency({starters,bench,score:total});
  const best=bench.length===(team.bench||[]).length&&!data.final&&Number.isFinite(team.projectedPotential)?team.projectedPotential:
   bench.every(p=>Number.isFinite(p.score))?stats.potential:null;
  const potential=best==null?null:Math.max(total,best);
  return {...stats,potential,efficiency:potential>0?100*total/potential:null};
 }
 function lineup(t){
  const players=shared().sortedStarters(t.starters||[]),bench=shared().sortedStarters(shared().eligibleBench(t.bench)),final=data.final,info=activeLineup(players);
  lineupStats??=data.teams.map(team=>({id:team.id,actual:shared().finishedLineupMetrics(team),projected:projectedMetrics(team)}));
  const current=lineupStats.find(row=>row.id===t.id);
  const rankedMetric=(kind,getValue,suffix='')=>{
   const metrics=current[kind],leagueMetrics=lineupStats.map(row=>row[kind]);
   const value=getValue(metrics);if(value==null||!Number.isFinite(value))return '—';
   if(kind==='actual'&&!final&&value===0&&leagueMetrics.every(m=>getValue(m)===0))return fmt(value)+suffix;
   const rank=1+leagueMetrics.map(getValue).filter(v=>v!=null&&Number.isFinite(v)&&Math.round(v*1e6)>Math.round(value*1e6)).length;
   const ending=rank%100>=11&&rank%100<=13?'th':({1:'st',2:'nd',3:'rd'}[rank%10]||'th');
   return fmt(value)+suffix+' <span class="wm-metric-rank" style="color:'+rankInk(rank)+'" title="Weekly league rank; higher is better; equal values share a rank">('+rank+ending+')</span>';
  };
  const potentialButton=text=>'<button type="button" class="gm-live-points" data-live-stats="team-potential" aria-haspopup="dialog" aria-controls="bonus-live-stat-popup" aria-expanded="false">'+text+'</button>';
  function grid(kind,title){
   const cell=(label,value)=>'<div><span class="wm-stat-label">'+label+'</span><span class="wm-stat-value">'+value+'</span></div>';
   const link=text=>kind==='actual'?potentialButton(text):text;
   return '<div class="wm-stat-group wm-'+kind+'" role="group" aria-label="'+title+'"><div class="wm-stat-title">'+title+'</div><div class="wm-stat-grid">'
    +cell('Off/ST',rankedMetric(kind,m=>m.offense+m.special))
    +cell('Def',rankedMetric(kind,m=>m.defense))
    +cell(link('Potential'),link(rankedMetric(kind,m=>m.potential)))
    +cell('Efficiency',rankedMetric(kind,m=>m.efficiency,'%'))+'</div></div>';
  }
  const summary='<tr class="wm-metric-pair"><td colspan="5"><div class="wm-stat-comparison">'+grid('actual','Actual')+grid('projected','Projected')+'</div></td></tr>';
  const rows=players.map(p=>shared().playerRowMarkup(p,fmt,t,!final)).join('');
  const benchRows=bench.map(p=>shared().playerRowMarkup(p,fmt,t,!final)).join('');
  return `<section class="wm-lineup" data-lineup-team="${t.id}"><h3><button type="button" class="wm-team-strength" style="display:inline-flex;align-items:center;gap:8px;font:inherit" data-wm-strength="${escape(t.id)}" data-wm-strength-name="${escape(t.name)}" aria-describedby="wm-strength-popup" aria-expanded="false">${t.logo?`<img src="${escape(t.logo)}" alt="">`:''}${escape(t.name)}</button></h3>${shared().lineupInfo(t,true)}<table class="gm-live-players" aria-label="${escape(t.name)} starting lineup">${lineupColumns}<thead><tr><th>Starter</th><th>Points</th><th>Mins Rem</th><th>FS Pregame Proj.</th><th>Proj. Pts.</th></tr></thead><tbody>${rows||'<tr><td colspan="5">MFL has not supplied a starting lineup yet.</td></tr>'}${Math.abs(t.scoreAdjustment||0)>.05?`<tr><td>Team scoring adjustment</td><td data-player-label="Points">${fmt(t.scoreAdjustment)}</td><td></td><td></td><td></td></tr>`:''}</tbody><tfoot><tr><th><button type="button" class="gm-live-points" data-live-stats="team-total" aria-haspopup="dialog" aria-expanded="false" aria-controls="bonus-live-stat-popup">Total Points</button></th><td data-player-label="Points" data-score-key="total:${t.id}" data-score-value="${teamScore(t)}"><button type="button" class="gm-live-points" data-live-stats="team-total" aria-haspopup="dialog" aria-expanded="false" aria-controls="bonus-live-stat-popup">${final?'<strong>':''}${teamScore(t)}${final?'</strong>':''}${finalScoreRank(t)}</button></td><td data-player-label="Mins Rem">${shared().clock(players.reduce((n,p)=>n+(p.seconds||0),0))}</td><td data-player-label="FS Pregame Proj.">${fmt(players.reduce((n,p)=>n+(p.pregameProjection||0),0))}</td><td data-player-label="Proj. Pts."><em>${fmt(t.projectedScore)}</em></td></tr>${summary}</tfoot></table><details class="wm-bench" data-bench-key="${week}:${t.id}" ${collapsedBenches.has(week+':'+t.id)?'':'open'}><summary><span class="wm-bench-arrow" aria-hidden="true">▸</span> Bench <small style="margin-left:4px;font-size:.8em;font-weight:400;color:var(--gm-muted)">${bench.length} ${bench.length===1?'player':'players'}</small></summary><table class="gm-live-players" aria-label="${escape(t.name)} bench">${lineupColumns}<thead><tr><th>Bench</th><th>Points</th><th>Mins Rem</th><th>FS Pregame Proj.</th><th>Proj. Pts.</th></tr></thead><tbody>${benchRows||'<tr><td colspan="5">No bench players supplied for this week.</td></tr>'}</tbody>${shared().benchTotal(bench)}</table></details>${shared().projectionNotes(players.concat(bench))}</section>`;
 }
 function gamedayPairs(){
  const games=pairs(data.teams);
  if(!location.pathname.split('/').includes('gameday'))return games;
  if(!postseasonGameday()||!postseasonBracket)return orderGames(games,week,[],CONFERENCES);
  for(const game of postseasonBracket.games||[]){
   if(game.week!==week||game.teams.length!==3||!(game.category==='placement'||(week>=15&&game.category==='ladder')))continue;
   const clubs=game.teams.map(p=>data.teams.find(t=>t.name===p.name&&CONFERENCES[t.id]===game.conference));
   if(!clubs.every(Boolean))continue;
   for(let i=games.length-1;i>=0;i--)if(games[i].some(t=>clubs.includes(t)))games.splice(i,1);
   games.push(clubs);
  }
  return orderGames(games,week,postseasonBracket.games||[],CONFERENCES);
 }
 function gamedayEntries(columns=false){
  const games=gamedayPairs(),entries=games.map(clubs=>({clubs}));
  if(location.pathname.split('/').includes('gameday')&&Number(data.week??week)>12){
   const scheduled=new Set(games.flat().map(t=>t.id));
   for(const conference of ['NFC','AFC']){
    const byes=data.teams.filter(t=>CONFERENCES[t.id]===conference&&!scheduled.has(t.id)&&Array.isArray(t.opponentIds)&&!t.opponentIds.length);
    const after=entries.findLastIndex(({clubs})=>clubs.some(t=>CONFERENCES[t.id]===conference));
    const cards=[];
    for(let i=0;i<byes.length;i+=2)cards.push({clubs:byes.slice(i,i+2),bye:true});
    entries.splice(after<0?entries.length:after+1,0,...cards);
   }
  }
  if(week===17&&location.pathname.split('/').includes('gameday')){
   const cross=entries.filter(({clubs})=>new Set(clubs.map(t=>CONFERENCES[t.id])).size>1);
   const ladder=entries.filter(e=>!cross.includes(e));
   return cross.concat(columns?conferenceColumns(ladder,CONFERENCES):ladder);
  }
  return columns&&location.pathname.split('/').includes('gameday')?conferenceColumns(entries,CONFERENCES):entries;
 }
 const matchupKey=clubs=>clubs.map(t=>t.id).sort().join('-');
 const scoreEvent=clubs=>postseasonGameday()?postseasonScoring(postseasonBracket?.games||[],week,clubs,data.final):null;
 const byeKey=clubs=>'bye-'+clubs.map(team=>team.id).join('-');
 function byeCard(clubs){
  const key=byeKey(clubs),caption=data.final?'Results':shared().matchupCaption(clubs,data);
  const live=caption.match(/<span class="gm-live-live-key">.*<\/span>$/)?.[0]||'';
  return `<details class="wm-card wm-bye-card" data-wm-match="${key}" data-wm-started="${data.final||shared().weekStarted(data)}" ${expanded.has(week+':'+key)?'open':''}><summary><div class="wm-caption"><span>Week ${week} · ${caption.replace(live,'').trim()}</span><span class="wm-caption-center" data-wm-kickoff="${key}">${kickoffMarkup(...clubs)}</span><span class="wm-caption-actions">${live.replace('Game live','Teams live')}</span></div><div class="wm-preview${clubs.length===1?' wm-bye-single':''}">${clubs.map(team=>cardTeam(team,null,true)).join('')}</div></summary><div class="wm-lineups">${clubs.map(lineup).join('')}</div></details>`;
 }
 function miniMatchups(){
  if(!data)return '';
  return `<nav class="wm-mini-grid" aria-label="All weekly matchups and playoff byes">${gamedayEntries().map(({clubs,bye})=>{
   const [a,b]=clubs,postseason=bye?null:scoreEvent(clubs);
   const team=(t,o)=>{const twoLeg=!!postseason&&!postseason.rematch,bank=twoLeg?postseason.scores.get(t.id).bank:null;const score=postseason&&!postseason.rematch?fmt(postseason.scores.get(t.id).total):teamScore(t);const p=shared().teamProgress(t),prob=clubs.length===3?threeTeamOdds(t,clubs,postseason):postseason&&!postseason.rematch?cumulativeProbability(t,postseason):(data.final?t.pregameMatchups:t.liveMatchups)?.[o?.id],projection=data.final?t.pregameProjectedScore:t.projectedScore,hue=120*Math.max(0,Math.min(1,prob?.win??.5));return `<span class="wm-mini-team${actualMoneyLeader(t)?' wm-money-leader':''}"${actualMoneyLeader(t)?' title="Actual conference weekly-money leader"':''}><span class="wm-mini-heading">${t.logo?`<img src="${escape(t.logo)}" alt="">`:''}<strong><span class="wm-mini-identity">${seasonRank(t,true)}${escape(teamAbbr(t))}</span>${teamLiveBadge(t)}</strong><strong class="wm-mini-score" data-score-key="mini:${t.id}" data-score-value="${score}" aria-label="${postseason&&!postseason.rematch?'Cumulative points':'Points'} ${score}">${score}</strong>${data.final?`<span class="wm-mini-final-rank">${twoLeg?'W'+week+' ':''}${finalScoreRank(t)}</span>`:''}</span><span class="wm-mini-progress">${data.final||shared().matchupDone([t])||(p.completed>0&&p.playing===0&&p.yet===0)?'<strong style="font:inherit;font-weight:700">FINAL</strong>':`${teamLive(t)?p.playing+' Live':p.completed+' comp'} · ${p.yet} to Play`}</span><span class="wm-mini-forecast" title="${bye?'Projected points; playoff bye':data.final?'Pregame projection and win probability':'Projected points and win probability'}"><span class="wm-mini-projection">Proj. <b${twoLeg?' title="Projected two-leg total; rank is for this week only"':''}>${fmt(twoLeg?(bank!=null&&verifiedScore(projection)!=null?bank+projection:null):projection)} ${projectionRank(t,true)}</b></span> · <span class="wm-mini-win${bye?' wm-bye-label':''}"${bye?'':` style="color:light-dark(hsl(${hue} 65% 28%),hsl(${hue} 68% 72%))"`}><b>${bye?'BYE':o||clubs.length===3?shared().probabilityText(prob?.win,!data.final&&shared().matchupDone(clubs)):'—'}</b></span></span>${forecastNotice(t,o,bye,postseason,clubs,twoLeg&&bank==null?null:projection,prob)}</span>`};
   if(bye){const clubs=[a,b].filter(Boolean);return `<button type="button" class="wm-mini-card" data-wm-jump="${byeKey(clubs)}" aria-label="Open ${CONFERENCES[a.id]} playoff byes">${clubs.map(t=>team(t)).join('')}</button>`;}
   const key=matchupKey(clubs);
   const breakRow=week===17&&ladderNumber(postseasonBracket?.games||[],week,clubs)===1&&CONFERENCES[a.id]==='NFC';
   const featured=clubs.length===2?featuredMatchup(a,b):null;
   return `<button type="button" ${breakRow?'style="grid-column-start:1" ':''}class="wm-mini-card${featured?' wm-mini-gotw':''}"${blurbAttributes(featured)} data-wm-jump="${key}" aria-label="Open ${clubs.map(t=>escape(t.name)).join(' versus ')}">${clubs.map(t=>team(t,clubs.length===2?clubs.find(o=>o!==t):null)).join('')}</button>`;
  }).join('')}</nav>`;
 }
 function draw(){
  lineupStats=null;
  hideStakes();shared().closeStats();
  $('race-summary').hidden=true;
  $('status-dot').className='gm-dot '+(error?'preliminary':data?.final?'official':'live');$('status').textContent=busy?'Loading matchups…':error|| (data?((!data.final&&data.teams.some(teamLive))?'Live '+String.fromCodePoint(183)+' ':'')+'Updated '+new Date(data.fetchedAt).toLocaleString('en-US',{timeZone:'America/New_York',weekday:'short',hour:'numeric',minute:'2-digit',second:'2-digit',timeZoneName:'short'}):'');
  const gamedayLive=location.pathname.split('/').includes('gameday')&&$('status').textContent.startsWith('Live ');
  $('status-dot').parentElement.classList.toggle('gm-live-update',gamedayLive);
  if(gamedayLive){
    $('status-dot').classList.add('gm-live-update-dot');
    const label=document.createElement('span');
    label.className='gm-live-status-label';
    label.textContent='Live';
    $('status').replaceChildren(label,$('status').textContent.slice(4));
  }
  const controls=`<div class="wm-toolbar"><label><select id="matchup-week" aria-label="Matchup week">${(manifest?.weeks||[]).map(w=>`<option value="${w}" ${w===week?'selected':''}>Week ${w}${w===manifest.currentWeek?' · Current':''}</option>`).reverse().join('')}</select></label><span class="wm-muted">${week>=1&&week<=12&&location.pathname.split('/').includes('gameday')?'Matchups ordered by combined Elo rating. ':''}Click a matchup to see full lineups.</span><button class="gm-live-refresh" type="button" data-wm-refresh ${busy||liveService()?.getBusy()?'disabled':''}>${busy?'Loading…':'Refresh'}</button></div>`;
  if(toolbar!==panel)toolbar.innerHTML=controls;
  // The weekly file supplies matchup context even when its scores are days old.
  // Never render its stale scores in either the mini cards or the lineups.
  if(data&&isLiveWeek()&&!liveService().recentScore(data)){
   const waiting=busy||liveService().getBusy();
   const message=waiting?'Loading latest scores…':'Recent scores unavailable. Please refresh to try again.';
   $('status').textContent=message;
   $('status-dot').className='gm-dot preliminary';
   $('status-dot').parentElement.classList.remove('gm-live-update');
   panel.innerHTML=(toolbar===panel?controls:'')+'<p class="wm-muted" role="status">'+escape(message)+'</p>';
   return;
  }
  panel.innerHTML=`${toolbar===panel?controls:''}${error?`<p role="alert">${escape(error)}</p>`:''}${miniMatchups()}<div class="wm-grid">${data?gamedayEntries(true).map(({clubs,bye})=>{if(bye)return byeCard(clubs);const [a,b]=clubs,duel=clubs.length===2,postseason=scoreEvent(clubs),key=matchupKey(clubs),game=postseasonGameday()?(postseasonGame(postseasonBracket?.games||[],week,clubs)||(postseasonBracket?.games||[]).find(g=>g.week===week&&g.category==='ladder'&&g.teams.length===3&&duel&&clubs.every(t=>g.teams.some(p=>p.name===t.name)))):null,roundTitle=postseasonGameday()&&mixedByeCard(postseasonBracket?.games||[],week,clubs)?'Byes':week===17&&game?.title==='Super Bowl'?'🏆 Super Bowl':week===17&&ladderNumber(postseasonBracket?.games||[],week,clubs)===1?'🏆 Consolation Ladder Championship':game?.category==='ladder'?game.title.replace(/^Consolation Game (\d+)$/,'Consolation Ladder Game $1'):game?.title,caption=data.final?'Results':shared().matchupCaption(clubs,data),liveIndicator=caption.match(/<span class="gm-live-live-key">.*<\/span>$/)?.[0]||'',statusCaption=caption.replace(liveIndicator,'').trim();return `<details ${week===17&&ladderNumber(postseasonBracket?.games||[],week,clubs)===1&&CONFERENCES[a.id]==='NFC'?'style="grid-column-start:1" ':''}class="wm-card" data-wm-match="${key}" data-wm-started="${data.final||shared().weekStarted(data)}" ${expanded.has(week+':'+key)?'open':''}><summary><div class="wm-caption"><span>${roundTitle?'<strong>'+escape(roundTitle)+'</strong><br>':''}Week ${week} · ${statusCaption}</span><span class="wm-caption-center">${duel?goldStar(a,b):''}<span data-wm-kickoff="${key}">${kickoffMarkup(...clubs)}</span></span><span class="wm-caption-actions">${liveIndicator}</span></div><div class="wm-preview${duel?'':' wm-multi-preview'}">${duel?`${cardTeam(a,b,false,postseason)}<span class="wm-vs">vs.</span>${cardTeam(b,a,false,postseason)}`:clubs.map(t=>cardTeam(t,null,false,postseason,clubs)).join('')}</div>${duel?matchupStakes(a,b):''}</summary><div class="wm-lineups">${clubs.map(lineup).join('')}</div></details>`}).join(''):busy?'<p>Loading matchups…</p>':'<p>Matchups are unavailable. Use Refresh to try again.</p>'}</div>`;
  $('footer').textContent=data?.final?'Pregame estimates use the current calibration and historical starting lineups. Record and Elo are entering the selected week.':'Projections and probabilities use the same player model as Live Bonus Game Watch. MFL starting lineups can change before kickoff.';
  if(data&&isLiveWeek()){
   const live=liveService().getSnapshot();
   liveService().paintStatus('',data);const button=toolbar.querySelector('[data-wm-refresh]');if(button)button.hidden=true;
   $('footer').textContent='';
  }

 }
 async function getJSON(url){const r=await fetch(url,{cache:'no-store',signal:AbortSignal.timeout(20000)});if(!r.ok)throw Error('Matchup data could not be loaded');return r.json()}
 async function load(force=false,manual=false){
  const seq=++request;busy=true;error='';draw();
  try{
   if(!manifest||force){const m=await getJSON(matchupUrl('index.json?v='+Date.now()));if(seq!==request)return;if(m.league!==DATA.league||m.season!==DATA.season)throw Error('Wrong matchup season');if(!week||!m.weeks.includes(week)||week===manifest?.currentWeek)week=m.currentWeek;manifest=m}
   const chosen=week;
   const needBracket=postseasonGameday()&&(!postseasonBracket?.games?.some(g=>g.week===chosen)||force);
   const needStandings=rankingWeek(chosen)>0&&!standingsForWeek(DATA,chosen)&&!standingsForWeek(refreshedStandings,chosen);
   const [matchup,bracket,standings,latestStakes]=await Promise.all([
    (!force&&cache.get(chosen))||getJSON(matchupUrl(`week-${String(chosen).padStart(2,'0')}.json?v=${Date.now()}`)),
    needBracket?getJSON(new URL('../playoff-picture/bracket-data.json?v='+Date.now(),location.href)).catch(()=>null):null,
    needStandings?getJSON('../bonus-games/snapshots.json?v='+Date.now()).catch(()=>null):null,
    getJSON(matchupUrl('stakes.json?v='+Date.now())).catch(()=>null)
   ]);
   if(seq!==request)return;
   if(latestStakes)stakes=latestStakes;
   if(bracket?.league===DATA.league&&bracket.season===DATA.season)postseasonBracket=bracket;
   if(standings?.league===DATA.league&&standings.season===DATA.season)refreshedStandings=standings;
   let d=matchup;
   if(seq!==request)return;if(d.week!==chosen||d.league!==DATA.league||d.season!==DATA.season)throw Error('Wrong matchup week');if(chosen===manifest.currentWeek&&Date.parse(d.generatedAt)<Date.parse(manifest.generatedAt))throw Error('The corrected matchup publication is still updating; keeping the previous results.');
   if(d.final&&d.season===2026&&chosen<=7&&d.teams.some(t=>!t.optimalLineup)){
    archivedOptimal??=getJSON(matchupUrl('optimal-2026.json')).catch(()=>{archivedOptimal=null;return null;});
    d=withOfficialLineups(d,(await archivedOptimal)?.[chosen]);
   }
   if(seq!==request)return;cache.set(chosen,d);data=d;
   if(isLiveWeek()){
    await liveService().restoreLatest(data);
    if(seq!==request)return;
    applyLive();
    await liveService().refresh(force||!liveService().getSnapshot(),manual,!manual,data);
    if(seq===request)applyLive();
   }
  }catch(e){if(seq===request)error=String(e.message||e)}finally{if(seq===request){busy=false;draw()}}
 }
 let publicationChecking=false;
 async function checkPublication(){
  if(publicationChecking||busy||!manifest||document.hidden)return;
  publicationChecking=true;const seq=request;
  try{
   const next=await getJSON(matchupUrl('index.json?v='+Date.now()));
   if(seq!==request||busy)return;
   if(next.league!==DATA.league||next.season!==DATA.season)throw Error('Wrong matchup publication');
   if(Date.parse(next.generatedAt)<Date.parse(manifest.generatedAt))throw Error('Older publication received');
   if(publicationChanged(manifest,next)){cache.clear();archivedOptimal=null;await load(true);}else if((postseasonGameday()&&!postseasonBracket?.games?.some(g=>g.week===week))||(rankingWeek(week)>0&&!standingsForWeek(refreshedStandings,week)&&!standingsForWeek(DATA,week))){await load();}else{const latest=await getJSON(matchupUrl('stakes.json?v='+Date.now()));if(seq===request&&!busy&&JSON.stringify(latest)!==JSON.stringify(stakes)){stakes=latest;draw();}}
  }catch(e){$('status').textContent='Publication update unavailable; showing the last loaded results.';}
  finally{publicationChecking=false;}
 }
 setInterval(checkPublication,60000);
 window.addEventListener('focus',checkPublication);
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)checkPublication()});
 panel.addEventListener('toggle',e=>{const bench=e.target;if(!bench.matches?.('details[data-bench-key]')||!bench.isConnected)return;if(bench.open)collapsedBenches.delete(bench.dataset.benchKey);else collapsedBenches.add(bench.dataset.benchKey);},true);
 panel.addEventListener('keydown',e=>{
  if(e.target.matches('[data-matchup]')&&['Enter',' '].includes(e.key)){e.preventDefault();playerStats(e.target)}
 });
 function playerStats(anchor){const club=data?.teams.find(t=>t.id===anchor.closest('[data-lineup-team]')?.dataset.lineupTeam);if(club&&["team-total","team-potential"].includes(anchor.dataset.liveStats))return shared().showTeamStats(club,anchor,data.week);if(club)shared().showStats(anchor.dataset.liveStats,{club,anchor,snapshot:data})}
 panel.addEventListener('pointerover',e=>{const a=e.target.closest('[data-live-stats]');if(e.pointerType!=='touch'&&a&&!shared().sameStatsRegion(a,e.relatedTarget))playerStats(a)});
 panel.addEventListener('pointerout',e=>{const a=e.target.closest('[data-live-stats]');if(e.pointerType!=='touch'&&a&&!shared().sameStatsRegion(a,e.relatedTarget))shared().delayStatsClose()});
 // On touch, opening on focus covers the target before its click arrives.
 let touchTrigger=null;
 panel.addEventListener('pointerdown',e=>{touchTrigger=e.pointerType==='touch'?e.target.closest('[data-live-stats]'):null});
 panel.addEventListener('focusin',e=>{const a=e.target.closest('[data-live-stats]');if(a&&a!==touchTrigger)playerStats(a);touchTrigger=null});
 panel.addEventListener('focusout',e=>{if(e.target.closest('[data-live-stats]'))shared().delayStatsClose()});
 panel.addEventListener('click',e=>{const a=e.target.closest('[data-live-stats]');if(a){e.preventDefault();e.stopPropagation();playerStats(a)}});
 panel.addEventListener('scroll',()=>shared().closeStats(),true);
 panel.addEventListener('click',e=>{const button=e.target.closest('[data-wm-jump]');if(!button)return;const key=button.dataset.wmJump,card=panel.querySelector(`[data-wm-match="${key}"]`);if(card){card.open=true;expanded.add(week+':'+key);card.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth',block:'start'});card.querySelector('summary')?.focus({preventScroll:true})}});
 toolbar.addEventListener('change',e=>{if(e.target.id==='matchup-week'){week=Number(e.target.value);data=null;load()}});
 toolbar.addEventListener('click',e=>{if(e.target.closest('[data-wm-refresh]'))load(true,true)});
 panel.addEventListener('toggle',e=>{const key=e.target.dataset?.wmMatch;if(key){const id=week+':'+key;if(e.target.open)expanded.add(id);else expanded.delete(id)}},true);
 function previewScore(candidate){
  if(!data||!isLiveWeek()||Date.parse(candidate.fetchedAt)<=Date.parse(data.fetchedAt))return;
  if(!applyLive(candidate))return false;
  draw();
  return true;
 }
 window.WeeklyMatchups={previewScore,refreshContext:()=>isLiveWeek()?data:null,strengthContext:()=>({week,publishedThroughWeek:manifest?.publishedThroughWeek,teams:data?.teams||[],bracketTeams:(postseasonBracket?.games||[]).filter(g=>g.week===week).flatMap(g=>g.teams)}),isLiveWeek,render(){checkPublication();applyLive();draw();if(!data&&!busy)load();else if(isLiveWeek())liveService().refresh(!liveService().getSnapshot())}};
 setInterval(updateKickoffs,1000);
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)updateKickoffs()});
 document.addEventListener('bonus-live-update',()=>{if(isLiveWeek()){applyLive();draw()}});
 document.addEventListener('click',e=>{if(isLiveWeek()&&e.target.closest('[data-live-refresh]'))liveService().refresh(true,true,false,data)});
 window.WeeklyMatchups.render();
})();

