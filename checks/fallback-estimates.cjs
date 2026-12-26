const assert=require('node:assert/strict');
require('../docs/assets/bonus-live-watch.js');
const {emergencyScores}=globalThis.BonusLiveWatchCore;
const now=Date.UTC(2026,11,25),at=new Date(now).toISOString();
const teams=Array.from({length:32},(_,i)=>({id:String(i),starters:[{id:String(i),nflTeam:'CHI',position:'RB',kickoff:now/1000+3600,gameStatus:'Pregame',seconds:3600,score:0,pregameProjection:6,liveProjection:7,liveProjectionModel:'model'}],bench:[]}));
const base={teams,league:'ADL',season:2026,week:16,generatedAt:new Date(now-600000).toISOString(),fetchedAt:new Date(now-500000).toISOString(),liveProbabilityModel:{id:'model'}};
const rows=teams.map(({id})=>({id,score:0,players:[{id,status:'starter',score:0,gameSecondsRemaining:3600}]}));
const fresh={...base,teams:rows,rosters:rows,checkedAt:at,scoresCheckedAt:at,lineupsCheckedAt:at,rostersCheckedAt:at,profiles:Object.fromEntries(rows.map(({id})=>[id,{team:'CHI',position:'RB',injuryStatus:''}]))};
const get=()=>emergencyScores(base,fresh,now).teams[0];
assert.equal(get().projectedScore,7);
assert.deepEqual(get().liveMatchups,{});
for(const [o,k,v] of [[fresh.profiles[0],'injuryStatus','Out'],[fresh.profiles[0],'team','BUF'],[base,'generatedAt','2026-12-10'],[base.liveProbabilityModel,'id','other'],[teams[0].starters[0],'kickoff',now/1000],[rows[0].players[0],'gameSecondsRemaining',1234]]){
 const before=o[k];o[k]=v;assert.equal(get().projectedScore,null,k);o[k]=before;
}
const {cachedPregameInputs}=globalThis.BonusLiveWatchCore;
const publication={...base,publicationGeneratedAt:base.generatedAt,refreshPolicy:'coherent-v1',teams:teams.map(t=>({...t,projectedScore:7}))};
const missing={...base,teams:teams.map(t=>({...t,starters:[]}))};
const restore=source=>emergencyScores(cachedPregameInputs(missing,source,now),fresh,now).teams[0];
assert.equal(restore(publication).projectedScore,7);
for(const change of [{week:17},{league:'other'},{publicationGeneratedAt:'old'},{forecastsPending:true},{liveProbabilityModel:{id:'other'}}])
 assert.equal(restore({...publication,...change}).projectedScore,null);

const {retainSettledOdds}=globalThis.BonusLiveWatchCore;
const context={...base,modelId:'model'};
const forecast=structuredClone(publication);
for(const t of forecast.teams)t.score=0;
Object.assign(forecast.teams[0],{projectedScore:0,liveMatchups:{1:{win:.24}},postseasonWin:{banked:{0:10,1:20,2:30},win:.18}});
Object.assign(forecast.teams[0].starters[0],{injuryStatus:'O',liveProjection:0});
function replay(change=()=>{}){
 const sample=emergencyScores(base,fresh,now);
 change(sample.teams);
 retainSettledOdds({...context,forecastsPending:true,fetchedAt:at},sample,forecast,now);
 return sample.teams[0];
}
assert.equal(replay().projectedScore,0);
assert.equal(replay().liveMatchups[1].win,.24);
assert.equal(replay().postseasonWin.win,.18);
assert.equal(replay(t=>t[2].score++).postseasonWin,undefined);
for(const change of [{seconds:3599},{score:1},{id:'new'},{backupInjury:'Out'}])
 assert.deepEqual(replay(t=>Object.assign(t[1].starters[0],change)).liveMatchups,{});
