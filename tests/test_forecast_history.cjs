const assert=require('node:assert/strict');
const test=require('node:test');
require('../docs/assets/bonus-live-watch.js');
const {retainSettledOdds}=globalThis.BonusLiveWatchCore;
const now=Date.parse('2026-12-27T06:00:00Z');
function sample(overrides={}){
 const base={league:'TEST',week:16,season:2026,modelId:'m',fetchedAt:new Date(now-2*86400000).toISOString()};
 const publication={...base,fetchedAt:new Date(now-3600000).toISOString(),liveProbabilityModel:{id:'m'},
  teams:Array.from({length:32},(_,id)=>({id,score:10,projectedScore:100,starters:[{id,liveProjection:100}],liveMatchups:{[id^1]:{win:0}}})),...overrides};
 const fresh={fetchedAt:new Date(now).toISOString(),teams:[{id:0,score:11,starters:[],projectedScore:null,liveMatchups:{}}]};
 retainSettledOdds(base,fresh,publication,now);
 return fresh.teams[0];
}
test('changed score keeps dated display evidence only, including genuine zero odds',()=>{
 const t=sample();
 assert.equal(t.lastSimulation.projectedScore,100);
 assert.equal(t.lastSimulation.liveMatchups[1].win,0);
 assert.equal(Date.parse(t.lastSimulation.at),now-3600000);
 assert.equal(t.projectedScore,null);
 assert.deepEqual(t.liveMatchups,{});
 assert.equal(t.score,11);
});
test('reject unrelated, incomplete, future, stale or unverified history',()=>{
 for(const patch of [{week:15},{league:'OTHER'},{season:2025},{teams:[]},{unverifiedFinalScores:true},
  {liveProbabilityModel:{id:'wrong'}},{fetchedAt:new Date(now+1000).toISOString()},
  {fetchedAt:new Date(now-86400001).toISOString()}])assert.equal(sample(patch).lastSimulation,undefined);
});
