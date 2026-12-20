const assert=require('node:assert/strict');
require('../docs/assets/bonus-live-watch.js');
const {applyConfirmedNflFinals}=globalThis.BonusLiveWatchCore;
const record=require('../docs/nfl-confirmed-finals/2026-15.json');
const p={gameStatus:'Awaiting final status',nflGame:'LAC|SFO',kickoff:1797556500,score:46.1,projectionSeconds:600,liveProjection:52};
const data={publicationGeneratedAt:'2026-12-17T18:15:28Z',teams:[
 {id:'1',opponentIds:['2'],starters:[p],liveMatchups:{'2':{win:.6}}},
 {id:'2',opponentIds:['1'],bench:[p],liveMatchups:{'1':{win:.4}}}
]};
const fixed=applyConfirmedNflFinals(data,[],{},record.games);
assert.equal(fixed.teams[0].starters[0].gameStatus,'Final');
assert.equal(fixed.teams[1].bench[0].projectionSeconds,0);
assert.equal(fixed.teams[0].projectedScore,46.1);
assert.deepEqual(fixed.teams[1].liveMatchups,{});
assert.equal(applyConfirmedNflFinals(data,[],{},[]),data);
assert.equal(applyConfirmedNflFinals(data,[],{},[{game:p.nflGame,kickoff:p.kickoff+86400}]),data);
