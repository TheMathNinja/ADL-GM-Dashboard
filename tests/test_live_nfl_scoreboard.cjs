const assert=require('node:assert/strict');require('../docs/assets/bonus-live-watch.js');
const {nflScoreMarkup}=globalThis.BonusLiveWatchCore;
const p={seconds:600,gameStatus:'4Q 10:00',nflScoreboard:[{team:'KCC',score:17,possession:true},{team:'SEA',score:14,possession:false}]};
let html=nflScoreMarkup(p);assert.match(html,/KCC 17/);assert.match(html,/SEA 14/);assert.match(html,/aria-label="KCC has possession"/);assert.equal((html.match(/<svg /g)||[]).length,1);
assert.equal(nflScoreMarkup({...p,gameStatus:'Final',seconds:0}),'');assert.equal(nflScoreMarkup({...p,gameStatus:'Pregame',seconds:3600}),'');assert.equal(nflScoreMarkup({...p,nflScoreboard:[]}),'');
assert.doesNotMatch(nflScoreMarkup({...p,nflScoreboard:p.nflScoreboard.map(t=>({...t,possession:false}))}),/<svg /);
assert.equal(nflScoreMarkup({...p,nflScoreboard:[{team:'<img>',score:10},p.nflScoreboard[1]]}),'');
console.log('Live NFL score and possession rendering passed; missing/stale possession is not invented.');

{
 const {applyConfirmedNflFinals,recentScore}=globalThis.BonusLiveWatchCore;
 const record=require('../docs/nfl-confirmed-finals/2026-16.json');
 const player={nflGame:'HOU|PHI',gameStatus:'4Q 0:22',kickoff:1798161300,seconds:22,score:7,unitOnField:true};
 const input={season:2026,week:16,publicationGeneratedAt:'2026-12-24T00:00:00Z',fetchedAt:'2026-12-25T04:13:02Z',
  teams:[{id:'0001',score:9,starters:[player],bench:[player]}]};
 const now=Date.parse(input.fetchedAt)+301000;
 assert.strictEqual(applyConfirmedNflFinals(input,[],{},record.games,now-300000),input);
 const output=applyConfirmedNflFinals(input,[],{},record.games,now);
 for(const row of [...output.teams[0].starters,...output.teams[0].bench]){
  assert.equal(row.gameStatus,'Final');assert.equal(row.seconds,0);assert.equal(row.unitOnField,false);
  assert(!row.nflScoreboard.some(s=>s.possession));assert.equal(row.score,7);
 }
 assert.equal(output.fetchedAt,input.fetchedAt);assert.equal(output.teams[0].score,9);
 assert(!recentScore(output,Date.parse(input.fetchedAt)+301000));
 assert.strictEqual(applyConfirmedNflFinals(input,[],{},[]),input);
 assert.strictEqual(applyConfirmedNflFinals(input,[],{},[{...record.games[0],kickoff:1798261300}],now),input);
}
