const assert=require('node:assert/strict');
require('../docs/assets/bonus-live-watch.js');
const {applyMflRefresh}=globalThis.BonusLiveWatchCore;
const teams=Array.from({length:32},(_,i)=>({id:String(i+1).padStart(4,'0'),score:1,projectedScore:20,lineupSubmittedAt:'old-submission',starters:[{id:'a',name:'A',position:'RB',score:1,seconds:3600,liveProjection:10}],bench:[{id:'b',name:'B',position:'RB',score:0,seconds:3600,liveProjection:12}],liveMatchups:{opponent:{win:.75}}}));
const prior={league:'ADL',season:2026,week:8,fetchedAt:'2026-11-01T15:53:47Z',teams};
const fresh={league:'ADL',season:2026,week:8,checkedAt:'2026-11-01T16:25:00Z',scoresCheckedAt:'2026-11-01T16:24:59Z',lineupsCheckedAt:'2026-11-01T16:24:59Z',source:'Fresh MFL',teams:teams.map(t=>({id:t.id,score:9,players:[{id:'a',status:'nonstarter',score:2,gameSecondsRemaining:3000},{id:'b',status:'starter',score:9,gameSecondsRemaining:3000}]})),rosters:teams.map(t=>({id:t.id,players:[{id:'a'},{id:'b'},{id:'new'}]})),profiles:{a:{name:'A',position:'RB',team:'CHI'},b:{name:'B',position:'RB',team:'MIA'},new:{name:'New player',position:'WR',team:'DAL'}},scoringDetails:{b:{total:10.5,rows:[{points:10.5,event:'Fresh raw stats'}],sourceUpdatedAt:'2026-11-01T16:24:59Z'}}};
const before=JSON.stringify(prior),result=applyMflRefresh(prior,fresh);
const gameday=applyMflRefresh(prior,fresh,true);
assert.equal(gameday.teams[0].projectedScore,null);
assert.equal(gameday.teams[0].starters[0].liveProjection,null);
assert.deepEqual(gameday.teams[0].liveMatchups,{});
assert.equal(gameday.teams[0].postseasonWin,null);
const pregameTeams=teams.map(t=>({...t,starters:t.starters.map(p=>({...p,score:0,gameStatus:'Pregame',nflTeam:'CHI'})),bench:t.bench.map(p=>({...p,gameStatus:'Pregame',nflTeam:'MIA'}))}));
const pregameFresh={...fresh,scoringDetails:{},teams:fresh.teams.map(t=>({...t,players:t.players.map(p=>({...p,status:'starter',score:0,gameSecondsRemaining:3600}))}))};
const pregame=applyMflRefresh({...prior,teams:pregameTeams},pregameFresh,true);
assert.equal(pregame.teams[0].projectedScore,22);
assert.equal(pregame.teams[0].starters.reduce((sum,p)=>sum+p.liveProjection,0),22);
assert.equal(JSON.stringify(prior),before);assert.equal(result.teams[0].starters[0].id,'b');assert.equal(result.teams[0].score,10.5);assert.equal(result.teams[0].bench.length,2);assert.equal(result.teams[0].bench.find(p=>p.id==='new').name,'New player');assert.equal(result.teams[0].lineupSubmittedAt,null);
assert.equal(result.teams[0].starters[0].liveProjection,12);assert.equal(result.teams[0].projectedScore,null);assert.deepEqual(result.teams[0].liveMatchups,{});assert.equal(result.forecastsPending,true);assert.equal(result.forecastAsOf,prior.fetchedAt);assert.equal(result.fetchedAt,fresh.checkedAt);
assert.throws(()=>applyMflRefresh(prior,{...fresh,week:7}));assert.throws(()=>applyMflRefresh(prior,{...fresh,teams:fresh.teams.slice(1)}));assert.throws(()=>applyMflRefresh(prior,{...fresh,rosters:fresh.rosters.map((t,i)=>i? t:{...t,players:[]})}));
console.log('PASS: manual scrape moves starters, refreshes raw scores and roster adds, preserves prior state/model outputs, withholds stale team odds and validates complete matching inputs.');

(async()=>{let calls=0;const freshResult=await globalThis.BonusLiveWatchCore.readMflRefresh(prior,async url=>{calls++;assert.ok(url.startsWith('https://mfl-live-refresh.fili-mikey.chatgpt.site/live?'));return {ok:true,json:async()=>fresh};});assert.equal(calls,1);assert.equal(freshResult.fetchedAt,fresh.checkedAt);await assert.rejects(()=>globalThis.BonusLiveWatchCore.readMflRefresh(prior,async()=>({ok:false,json:async()=>({error:'MFL down'})})),/MFL down/);console.log('PASS: manual Refresh requests MFL service directly without any GitHub/CDN dependency; failed reads are rejected.');})().catch(e=>{console.error(e);process.exitCode=1;});

const fs=require('node:fs');assert.ok(fs.readFileSync(require('node:path').join(__dirname,'../docs/assets/weekly-matchups.js'),'utf8').includes('forecastsPending:!!live.forecastsPending'),'Matchup status must explain pending model forecasts after a direct MFL refresh');

// A failed forecast must not strand the scores behind a stale fourth-quarter clock.
{
 const {emergencyScores}=globalThis.BonusLiveWatchCore;
 const now=Date.now(),at=new Date(now).toISOString();
 const teams=Array.from({length:32},(_,i)=>({id:String(i),starters:[{id:'p'+i,seconds:22,gameStatus:'4Q 0:22',liveProjection:7}],bench:[],postseasonWin:{},liveMatchups:{x:1}}));
 const base={league:'ADL',week:16,season:2026,fetchedAt:new Date(now-600000).toISOString(),teams};
 const live={league:'ADL',week:16,season:2026,checkedAt:at,lineupsCheckedAt:at,scoresCheckedAt:at,rostersCheckedAt:at,profiles:{},
  teams:teams.map(t=>({id:t.id,score:5,players:[{id:'p'+t.id,status:'starter',score:5,gameSecondsRemaining:0}]}))};
 live.rosters=live.teams;
 const result=emergencyScores(base,live,now);
 assert.equal(result.teams[0].score,5);
 assert.equal(result.teams[0].starters[0].gameStatus,'Awaiting final status');
 assert.equal(result.teams[0].projectedScore,null);
 assert.equal(result.teams[0].postseasonWin,undefined);
 assert.deepEqual(result.teams[0].liveMatchups,{});
 assert.equal(result.forecastsPending,true);
 assert.equal(base.teams[0].starters[0].seconds,22);
 for(const change of [{week:15},{league:'FAFL'},{teams:live.teams.slice(1)},{scoresCheckedAt:base.fetchedAt},{lineupsCheckedAt:null},{teams:live.teams.map(t=>({...t,score:8}))}])
  assert.throws(()=>emergencyScores(base,{...live,...change},now));
}
assert.equal(globalThis.BonusLiveWatchCore.matchupDone([{starters:[{gameStatus:'Final'}]},null]),false);

{
 const {eligibleBench,reserveLabel,lineupEfficiency}=globalThis.BonusLiveWatchCore;
 const feed=structuredClone(fresh);
 for(const roster of feed.rosters){
  roster.players.find(p=>p.id==='a').status='INJURED_RESERVE';
  roster.players.find(p=>p.id==='new').status='TAXI_SQUAD';
 }
 for(const t of feed.teams)t.players=t.players.filter(p=>p.id!=='a');
 const team=applyMflRefresh(prior,feed,true).teams[0];
 assert.deepEqual(team.bench.map(reserveLabel),['IR','Taxi']);
 assert(team.bench.every(p=>p.seconds===0&&p.projectionSeconds===0&&p.gameStatus===reserveLabel(p)));
 assert.equal(eligibleBench(team.bench).length,0);
 assert.equal(eligibleBench([{injuryStatus:'IR',rosterStatus:'ROSTER'}]).length,1);
 const bench=team.bench.map(p=>({...p,score:999,liveProjection:999,seconds:3600}));
 assert.deepEqual(lineupEfficiency({...team,bench}),lineupEfficiency({...team,bench:[]}));
}
