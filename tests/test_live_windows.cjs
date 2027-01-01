const assert = require('node:assert/strict');
require('../docs/assets/bonus-live-watch.js');
const cases = require('./fixtures/live_watch_windows.json');
for (const [iso, expected] of cases) {
  assert.equal(globalThis.BonusLiveWatchCore.inWindow(new Date(iso)), expected, iso);
}
console.log('Thursday, international Sunday, Monday, midnight and DST windows passed');

// Both dashboards read hourly Watch publications well before kickoff.
const {pregameRecoveryDue}=globalThis.BonusLiveWatchCore;
const now=Date.parse('2026-12-31T05:23:00Z');
const player={kickoff:now/1000+7200,liveProjection:10};
const sample={liveProbabilityModel:{id:'test'},teams:Array.from({length:32},(_,id)=>({
 id,starters:[player],projectedScore:10,opponentIds:[1],liveMatchups:{1:{win:0.5}}
}))};
const due=(minutes,fields={})=>pregameRecoveryDue({...sample,...fields},now-minutes*60000,now);
assert.equal(due(54),false);
assert.equal(due(75),true);
assert.equal(due(12,{forecastsPending:true}),true);
assert.equal(due(12,{teams:sample.teams.slice(1)}),true);
sample.teams[4].bench=[{nflTeam:"FA",kickoff:null}];
assert.equal(due(54),false);
sample.teams[4].bench=[{nflTeam:"CHI",kickoff:null}];
assert.equal(due(54),true);
sample.teams[4].bench=[{kickoff:now/1000+3600}];
assert.equal(due(10),true);
assert.equal(due(9),false);
assert.equal(due(12,{teams:sample.teams.map(t=>({...t,starters:[],bench:[]}))}),true);

const {alternateDue}=globalThis.BonusLiveWatchCore;
const publication={...sample,fetchedAt:new Date(now-54*60000).toISOString()};
assert.equal(alternateDue(publication,true,false,true,now),true); // bench kickoff within an hour
sample.teams[4].bench=[];
assert.equal(alternateDue(publication,true,false,true,now),false);
assert.equal(alternateDue(publication,true,false,false,now),true); // manual
assert.equal(alternateDue(publication,false,true,true,now),true); // live
assert.equal(alternateDue({...publication,forecastsPending:true},true,false,true,now),true);

// The Thursday final must not drive minute refreshes throughout the Friday gap.
const finished={kickoff:now/1000-7*3600,gameStatus:'Final',liveProjection:9};
sample.teams[1].starters.push(finished);
sample.teams[4].bench=[finished,{nflTeam:'FA',kickoff:null,gameStatus:'Awaiting final status'}];
assert.equal(due(54),false);
assert.equal(alternateDue(publication,true,false,true,now),false);
assert.equal(due(75),true);
assert.equal(due(20,{unverifiedFinalScores:true}),true);
assert.equal(alternateDue(publication,true,true,true,now),true);
sample.teams[4].bench.push({kickoff:now/1000+1200,gameStatus:'Pregame'});
assert.equal(due(54),true);
sample.teams[4].bench=[{...finished,gameStatus:'Awaiting final status'}];
assert.equal(due(54),true);
sample.teams[4].bench=[{...finished,kickoff:null,nflTeam:'CHI'}];
assert.equal(due(54),true);

(async()=>{
 const {publishedRead}=globalThis.BonusLiveWatchCore;
 let calls=0;
 const good={ok:true},read=async()=>{calls++;return good;};
 for(const response of [good,{ok:false,status:429},{ok:false,status:403},{ok:false,status:401}]){
  assert.equal(await publishedRead(Promise.resolve(response),Date.now(),'file',read),response);
 }
 assert.equal(calls,0);
 for(const response of [null,{ok:false,status:503}]){
  assert.equal(await publishedRead(Promise.resolve(response),Date.now(),'file',read),good);
 }
 assert.equal(calls,2);
 assert.equal((await publishedRead(Promise.resolve(null),Date.now(),'file',async()=>{calls++;throw Error('offline')})).ok,false);
 assert.equal(calls,3);
 await assert.rejects(publishedRead(null,0,'file',async()=>{throw Error('offline')}),/offline/);
})().catch(e=>{console.error(e);process.exitCode=1;});
