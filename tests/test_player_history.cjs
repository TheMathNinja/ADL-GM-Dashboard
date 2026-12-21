const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const spec = require('./fixtures/player_history.json');
const source = fs.readFileSync(path.join(__dirname, '../docs/assets/bonus-live-watch.js'), 'utf8');
require('node:vm').runInThisContext(source);
const {usePlayerHistory, playerNewsUrl} = globalThis.BonusLiveWatchCore;
for (const [gameStatus,final,offset,expected] of spec.cases) {
  const player={gameStatus,kickoff:spec.kickoff};
  assert.equal(usePlayerHistory(player,final,spec.kickoff*1000+offset),expected);
}
for (const [league,[server,id]] of Object.entries(spec.news)) {
  const link=playerNewsUrl(league,2026,'12345');
  assert.equal(link.hostname,server+'.myfantasyleague.com');
  assert.equal(link.pathname,'/2026/news_articles');
  assert.equal(link.searchParams.get('L'),id);
  assert.equal(link.searchParams.get('PLAYERS'),'12345');
}

const {currentOpponent}=globalThis.BonusLiveWatchCore;
const report={games:{15:{KCC:['NEP'],NEP:['@KCC']}}};
assert.deepEqual(currentOpponent({nflTeam:'KCC'},{week:15},report),{code:'NEP',label:'vs. NEP'});
assert.deepEqual(currentOpponent({nflTeam:'NEP'},{week:15},report),{code:'@KCC',label:'@KCC'});
assert.equal(currentOpponent({nflTeam:'KCC'},{week:16},report),null);
