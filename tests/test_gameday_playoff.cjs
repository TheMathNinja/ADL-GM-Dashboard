const assert = require('node:assert/strict');
const test = require('node:test');
globalThis.BonusLiveWatchCore = {};
const fs = require('node:fs');
const path = require('node:path');
const { runInThisContext } = require('node:vm');
const asset = process.env.GAMEDAY_ASSET || path.join(__dirname, '../docs/assets/weekly-matchups.js');
runInThisContext(fs.readFileSync(asset, 'utf8'), { filename: asset });
const { postseasonScoring } = globalThis.WeeklyMatchupsCore;
const game = (week, title, category, scores, extra = {}) => ({
  week, title, category, conference: 'NFC',
  teams: scores.map(([name, points], index) => ({ name, points, seed: index + 1 })),
  ...extra,
});
const clubs = scores => scores.map(([name, score]) => ({ id: name, name, score }));
test('Wild Card combines Week 13 with live Week 14 in franchise order', () => {
  const games = [game(13, 'Wild Card Round', 'championship', [['A', 110.1], ['B', 99]], { remainingWeeks: 2 }),
    game(14, 'Wild Card Round', 'championship', [['A', null], ['B', null]])];
  const score = postseasonScoring(games, 14, clubs([['B', 80], ['A', 83.2]]), false);
  assert.equal(score.scores.get('A').total.toFixed(1), '193.3');
  assert.deepEqual(score.scores.get('B').weeks, [[13, 99], [14, 80]]);
  assert.equal(postseasonScoring(games, 14, clubs([['A', null], ['B', null]]), false).scores.get('B').total, 99);
  assert.equal(postseasonScoring(games, 14, clubs([['A', null], ['B', null]]), true).scores.get('B').total, null);
});
test('5th Place combines Weeks 15 and 16 for all three franchises', () => {
  const games = [game(15, '5th Place Game', 'placement', [['A', 121], ['B', 110], ['C', 94]], { remainingWeeks: 2 }),
    game(16, '5th Place Game', 'placement', [['C', 135], ['A', 111], ['B', 101]])];
  const score = postseasonScoring(games, 16, clubs([['A', 111], ['B', 101], ['C', 135]]), true);
  assert.deepEqual([...score.scores.values()].map(t => t.total), [232, 211, 229]);
  assert.equal(postseasonScoring(games, 16, clubs([['A', 111], ['B', 101]]), true), null);
});
test('Consolation rematch records exclude older series and keep each weekly score', () => {
  const games = [game(13, 'Consolation Game 1', 'ladder', [['A', 200], ['B', 20]]),
    game(14, 'Consolation Game 1', 'ladder', [['A', 100], ['C', 70]]),
    game(15, 'Consolation Game 1', 'ladder', [['A', 73], ['B', 89]]),
    game(16, 'Consolation Game 1', 'ladder', [['A', null], ['B', null]],
      { series: { startWeek: 15, priorWins: { A: 0, B: 1 } } })];
  const lineup = clubs([['A', 94], ['B', 94]]);
  const live = postseasonScoring(games, 16, lineup, false);
  assert.equal(live.scores.get('A').record, '0–1');
  assert.equal(live.scores.get('A').total, null);
  assert.deepEqual(live.scores.get('A').weeks, [[15, 73], [16, 94]]);
  const final = postseasonScoring(games, 16, lineup, true);
  assert.equal(final.scores.get('A').record, '1–1');
});
test('a fresh pairing, a bye and single-week rounds retain their existing scores', () => {
  const games = [game(17, 'Consolation Game 1', 'ladder', [['A', 100], ['B', 80]],
    { series: { startWeek: 17, priorWins: { A: 0, B: 0 } } }),
    game(17, 'ADL Bowl', 'championship', [['C', 100], ['D', 80]]), game(14, 'Bye', 'championship', [['E', 100]])];
  assert.equal(postseasonScoring(games, 17, clubs([['A', 100], ['B', 80]]), true), null);
  assert.equal(postseasonScoring(games, 17, clubs([['C', 100], ['D', 80]]), true), null);
  assert.equal(postseasonScoring(games, 14, clubs([['E', 100]]), true), null);
});

test('ladder order follows the current bracket, including partial bottom-rung pairs', () => {
  const { ladderNumber } = globalThis.WeeklyMatchupsCore;
  const games = [game(13,'Consolation Game 1','ladder',[['A',0],['B',0]]),
    game(14,'Consolation Game 2','ladder',[['A',0],['B',0]]),
    game(14,'Consolation Game 1','ladder',[['C',0],['D',0]]),
    game(14,'Consolation Game 4','ladder',[['E',0],['F',0],['G',0]])];
  const rank = names => ladderNumber(games,14,names.map(name=>({name})));
  assert.deepEqual([rank(['A','B']),rank(['C','D']),rank(['E','G']),rank(['E','F','G']),rank(['H','I'])],[2,1,4,4,0]);
});

test('regular-season Elo order runs across mini rows and down conference columns',()=>{
 const {orderGames,conferenceColumns}=globalThis.WeeklyMatchupsCore;
 const sides={}, game=(side,id,elo)=>elo.map((n,i)=>{
  const key=id+i;sides[key]=side;return {id:key,elo:n};
 });
 const a=game('AFC','a',[1700,1200]),b=game('NFC','b',[1800,1100]);
 const c=game('NFC','c',[1500,1501]),d=game('AFC','d',[1600,1500]);
 const ordered=orderGames([a,b,c,d],12,[],sides);
 assert.deepEqual(ordered,[c,b,d,a]);
 assert.deepEqual(conferenceColumns(ordered.map(clubs=>({clubs})),sides).map(e=>e.clubs),[c,d,b,a]);
});

test('championship games sort by best seed ahead of placement and numbered ladder games',()=>{
 const {orderGames}=globalThis.WeeklyMatchupsCore;
 const sides={},bracket=[];
 function make(category,title,seeds){
  const teams=seeds.map(seed=>({name:'team'+seed,seed}));
  bracket.push({week:15,conference:'NFC',category,title,teams});
  return teams.map(({name})=>{sides[name]='NFC';return {name,id:name}});
 }
 const a=make('championship','Divisional Round',[6,1]),b=make('championship','Divisional Round',[2,4]);
 const c=make('placement','5th Place Game',[3,5,7]);
 const d=make('ladder','Consolation Game 1',[10,13]),e=make('ladder','Consolation Game 2',[8,11]);
 assert.deepEqual(orderGames([e,c,b,d,a],15,bracket,sides),[a,b,c,d,e]);
});
