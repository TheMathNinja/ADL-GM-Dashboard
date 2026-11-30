// NFL aliases from the reviewed config/nfl_teams.json contract.
const trophyNflAliases=Object.freeze({"ARZ":"ARI","JAX":"JAC","KC":"KCC","GB":"GBP","NO":"NOS","NOR":"NOS","NE":"NEP","SF":"SFO","TB":"TBB","LV":"LVR","LA":"LAR","OAK":"LVR","SD":"LAC","SDC":"LAC","STL":"LAR","WSH":"WAS","WFT":"WAS"});
const slRanges={team:{start:1,end:12},player:{start:1,end:12}};
const slRangeDetails=new Map();
let slRangeArchive=null,slRangePromise=null;
const slRangeLabel=range=>'Weeks '+range.start+'–'+range.end;
function setupWeekRanges(){
 for(const kind of ['team','player']){
  const group=document.querySelector('[data-sl-'+kind+'-phase]').parentElement;
  const button=document.createElement('button');
  button.type='button';button.dataset[kind==='team'?'slTeamPhase':'slPlayerPhase']='range';
  button.textContent='Week Range';button.setAttribute('aria-pressed','false');group.append(button);
  const controls=document.createElement('div');controls.className='sl-phase-controls';controls.style.display='none';
  controls.id='sl-'+kind+'-range';
  for(const edge of ['start','end']){
   const select=document.createElement('select');
   const label=document.createElement('label');label.textContent=edge==='start'?'Start week ':'End week ';
   select.setAttribute('aria-label',kind==='team'?'Team '+label.textContent.trim():'Individual '+label.textContent.trim());
   for(let week=1;week<=17;week++)select.add(new Option(String(week),String(week)));
   select.value=slRanges[kind][edge];label.append(select);controls.append(label);
   select.addEventListener('change',()=>{
    const range=slRanges[kind];range[edge]=Number(select.value);
    if(range.start>range.end)range[edge==='start'?'end':'start']=range[edge];
    renderSeasonlong();
   });
  }
  group.after(controls);
 }
}
async function loadWeekRanges(){
 const last=slData.meta.completedThroughSeason;
 const current=slData.meta.throughSeason;
 const years=Array.from({length:last-slData.meta.firstSeason+1},(_,i)=>slData.meta.firstSeason+i);
 if(current>last)years.push(current);
 return Promise.all(years.map(async year=>{
  const response=await fetch('week-range/'+year+'.json',{cache:'no-cache'});
  if(!response.ok)throw Error('Week range unavailable for '+year);
  return response.json();
 }));
}
const slRangeRecord=()=>({wins:0,losses:0,ties:0});
function slWeekResults(results){
 const record=slRangeRecord();
 for(const result of results.filter(r=>['W','L','T'].includes(r)))record[{W:'wins',L:'losses',T:'ties'}[result]]++;
 return record;
}
function slRangeWinPct(record){
 const total=record.wins+record.losses+record.ties;
 return total?(record.wins+record.ties/2)/total:null;
}
function slRankRange(rows,limit){
 rows.sort((a,b)=>b.score-a.score||a.year-b.year||a.key.localeCompare(b.key));
 let rank=0;
 return rows.flatMap((row,index)=>{
  if(index===0||row.score!==rows[index-1].score)rank=index+1;
  const tied=row.score===rows[index-1]?.score||row.score===rows[index+1]?.score;
  return rank<=limit?[{...row,rank,tied}]:[];
 });
}
function slRangeTeamRows(range,conference){
 const rows=[];
 for(const season of slRangeArchive){
  if(season.through<range.end)continue;
  for(const team of season.modes[slScoring].teams){
   if(team.conference!==conference)continue;
   const weeks=team.weeks.filter(w=>w.week>=range.start&&w.week<=range.end);
   if(!weeks.length)continue;
   const bonusEvents=team.bonusEvents.filter(e=>e.start>=range.start&&e.end<=range.end);
   const results=weeks.flatMap(w=>w.results);
   const h2h=slWeekResults(results),bonus=slWeekResults(bonusEvents.map(e=>e.result));
   const record=Object.fromEntries(Object.keys(h2h).map(k=>[k,h2h[k]+bonus[k]]));
   let score;
   if(slMetric==='record'){
    if(results.some(r=>!r))continue;
    score=slRangeWinPct(record);
   }else if(slMetric==='allplay'){
    if(weeks.some(w=>!w.allplay))continue;
    const allplay=slRangeRecord();
    for(const w of weeks)for(const k of Object.keys(allplay))allplay[k]+=w.allplay[k];
    score=slRangeWinPct(allplay);
   }else{
    if(weeks.some(w=>w[slMetric]==null))continue;
    score=weeks.reduce((sum,w)=>sum+Math.round(w[slMetric]*10),0)/10/weeks.length;
   }
   if(score==null)continue;
   const key=season.year+':'+team.id,detail=slScoring+':season-team:range:'+conference+':'+key;
   const row={key,detail,year:season.year,franchise:team.franchise,gm:team.gm,score,games:weeks.length,record,h2h,bonus};
   slRangeDetails.set(detail,{...row,kind:'season-team',mode:slScoring,phase:'range',rangeLabel:slRangeLabel(range),metric:slMetric,weeks,bonusEvents,url:'https://api.myfantasyleague.com/'+season.year+'/standings?L='+season.leagueId});
   rows.push(row);
  }
 }
 return slRankRange(rows,10);
}
function slRangePlayerRows(range){
 const rows=[];
 for(const season of slRangeArchive){
  if(season.through<range.end)continue;
  for(const [id,name,position,nflTeam,scores,byes] of season.modes[slScoring].players){
   if(position!==slPosition)continue;
   const selected=scores.slice(range.start-1,range.end);
   if(selected.includes(false))continue;
   let games=0,total=0;
   const weeks=selected.map((points,index)=>{
    const week=range.start+index;
    if(points!==null){games++;total+=points;}
    return {week,score:points===null?null:points/10,cumulativeAverage:games?total/10/games:null,status:byes.includes(week)?'Bye':'Did not play',url:'https://api.myfantasyleague.com/'+season.year+'/top?L='+season.leagueId+'&SEARCHTYPE=ADVANCED&START_WEEK='+week+'&END_WEEK='+week+'&POSITION='+position+'&COUNT=100&SORT=TOT'};
   });
   if(!games)continue;
   const key=season.year+':'+id,detail=slScoring+':season-player:range:'+key;
   const row={key,detail,year:season.year,name,position,nflTeam,score:total/10,games,average:total/10/games};
   slRangeDetails.set(detail,{...row,kind:'season-player',mode:slScoring,phase:'range',rangeLabel:slRangeLabel(range),playerId:id,weeks});
   rows.push(row);
  }
 }
 return slRankRange(rows,25);
}
function renderWeekRanges(){
 const active=slTeamPhase==='range'||slPlayerPhase==='range';
 for(const [kind,phase] of [['team',slTeamPhase],['player',slPlayerPhase]]){
  const controls=$('sl-'+kind+'-range');controls.style.display=phase==='range'?'':'none';
  const [start,end]=controls.querySelectorAll('select');
  start.value=slRanges[kind].start;end.value=slRanges[kind].end;
 }
 if(!active)return;
 if(!slRangeArchive&&!slRangePromise){
  slRangePromise=loadWeekRanges().then(seasons=>{slRangeArchive=seasons;renderSeasonlong();}).catch(()=>{
   for(const id of ['sl-nfc','sl-afc','sl-players']){
    if((id==='sl-players'?slPlayerPhase:slTeamPhase)==='range')$(id).textContent='Week Range could not load. Select Week Range to retry.';
   }
   slRangePromise=null;
  });
 }
 const loading='<p class="performance-empty">Loading week range…</p>';
 if(slTeamPhase==='range')for(const conf of ['NFC','AFC']){
  const id='sl-'+conf.toLowerCase();
  $(id+'-phase').textContent=slRangeLabel(slRanges.team);
  $(id).innerHTML=slRangeArchive?slTable(slRangeTeamRows(slRanges.team,conf)):loading;
 }
 if(slPlayerPhase==='range')$('sl-players').innerHTML=slScoring==='current'&&slPosition==='KR'?'<p class="performance-empty">KR has no current-scoring equivalent. Select Native Scoring for historical returners.</p>':slRangeArchive?slTable(slRangePlayerRows(slRanges.player),true):loading;
 if(slRangeArchive){
  const current=slRangeArchive.find(s=>s.year===slData.meta.throughSeason);
  $('sl-status').textContent=current?'Week Range includes '+current.year+' for ranges ending by Week '+current.through+'.':'Week Range uses completed weeks.';
 }
}
