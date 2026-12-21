const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path');
const ctx={};vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(__dirname,'../docs/assets/bonus-live-watch.js'),'utf8'),ctx);const c=ctx.BonusLiveWatchCore;
const data={league:'ADL',season:2026,week:8,modelId:'v5',fetchedAt:'2026-10-30T01:00:00Z'};
const live={...data,liveProbabilityModel:{id:'v5'}};
assert(c.canOverlay(data,live));
for(const change of [{week:7},{season:2025},{league:'FAFL'},{fetchedAt:'2026-10-30T00:59:59Z'},{fetchedAt:'bad'},{liveProbabilityModel:{id:'v4'}}])assert(!c.canOverlay(data,{...live,...change}));
assert(!c.canOverlay({...data,final:true},live));
const displayContract=JSON.parse(fs.readFileSync(path.join(__dirname,'fixtures/live_display_contract.json'),'utf8'));
const policyLiteral=JSON.stringify({...displayContract.policy,version:displayContract.policyVersion});
assert(sourcePolicy().includes('const liveDisplayPolicy=Object.freeze('+policyLiteral+');'),'Renderer settings and reviewed display fixture must be updated together');
function sourcePolicy(){return fs.readFileSync(path.join(__dirname,'../docs/assets/bonus-live-watch.js'),'utf8')}
for(const sample of displayContract.probabilities)assert.equal(c.probabilityText(sample.value,sample.done),sample.expected,JSON.stringify(sample));
for(const sample of displayContract.ties)assert.equal(c.tieMarkup({tie:sample.value}),sample.expected,JSON.stringify(sample));
assert.equal(c.teamAbbr({id:'0030',name:'Kansas City Chiefs'}),'KCC');
const prior={week:12},post={week:13,bonusSnapshot:prior};assert.equal(c.bonusView(post),prior);
assert(!c.matchupDone([{starters:[]}]));assert(!c.matchupDone([{starters:[{gameStatus:'Awaiting overtime',seconds:0}]}]));
assert(c.matchupDone([{starters:[{gameStatus:'Final',seconds:0},{gameStatus:'Bye',seconds:0}]}]));
assert.equal(c.activeLineup([{position:'QB',gameStatus:'Bye'}]).active,0);
assert.equal(c.activeLineup([{position:'QB',gameStatus:'Final'}]).active,1);
const matchups=fs.readFileSync(path.join(__dirname,'../docs/assets/weekly-matchups.js'),'utf8');
const lineupMarkup=sourcePolicy().split(' function lineupStatus(')[1].split(' const matchupIdentityCache')[0];
const lineupInfo=vm.runInNewContext('function lineupStatus('+lineupMarkup+'\nlineupInfo',{
 activeLineup:c.activeLineup,LINEUP_RULES:{count:21},escape:String,submissionMarkup:()=>''
});
const submitted=Array.from({length:21},(_,i)=>({position:'LB',gameStatus:'Final',injuryStatus:i<2?'O':''}));
assert.match(lineupInfo({starters:submitted},true),/19 active starters \(2 inactive\).*Semi-Active Lineup/);
assert.match(lineupInfo({starters:submitted},true),/title="Semi-Active Lineup"[^>]*><\/span> Semi-Active Lineup/);
assert.match(lineupInfo({starters:submitted.slice(2)},true),/title="Incomplete Lineup"[^>]*><\/span> Incomplete Lineup/);
assert.match(lineupInfo({starters:submitted},true),/Needs 1 Active QB, 1 Active RB/);
assert.match(lineupInfo({starters:submitted.slice(2)},true),/19 active starters<\/span>.*Incomplete Lineup/);
assert.match(lineupInfo({starters:submitted.slice(2)},true),/Needs 1 QB, 1 RB/);
assert.match(lineupInfo({starters:submitted.map(p=>({...p,injuryStatus:''}))},true),/21 active starters.*Full Active Lineup/);
assert(matchups.includes('shared().lineupInfo(t,true)'));
const progressCode=matchups.slice(matchups.indexOf(' function progressMarkup('),matchups.indexOf(' function cardTeam('));
const byeProgress=vm.runInNewContext(progressCode+'progressMarkup({id:"0001"},null)',{
 data:{final:false},escape:String,shared:()=>({weekStarted:()=>true,activityMarkup:(_,clubs)=>clubs.map(t=>t.id).join()})
});
assert(byeProgress.includes('data-wm-progress="0001">0001'));
console.log('Shared snapshot, probability, bye, overtime, acronym and Bonus-horizon contracts passed');

// A rolling collector can still publish the previous fit under the same simulator ID.
{
 const fit={candidateBWeeks:{202608:{RB:{weights:[1,2]}}},modelAWeeks:{202608:{dl:[1,2]}}};
 const release={...data,liveProbabilityModel:{id:'v5',pregameCalibration:fit}};
 const incoming=cal=>({...live,fetchedAt:'2026-10-30T02:00:00Z',liveProbabilityModel:{id:'v5',pregameCalibration:cal}});
 assert(!c.canOverlay(release,incoming({})));
 assert(!c.canOverlay(release,incoming({...fit,modelAWeeks:{}})));
 assert(!c.canOverlay(release,incoming({...fit,candidateBWeeks:{202608:{RB:{weights:[1,3]}}}})));
 assert(c.canOverlay(release,incoming(JSON.parse(JSON.stringify(fit)))));
}

{
 const now=Date.parse('2026-12-21T05:00:00Z');
 const score=(minutes,status)=>({fetchedAt:new Date(now-minutes*60000).toISOString(),
  teams:[{starters:[{gameStatus:status,kickoff:now/1000-3600}]}]});
 assert(c.recentScore(score(1,'3Q 12:00'),now));
 assert(!c.recentScore(score(6,'3Q 12:00'),now));
 assert(!c.recentScore(score(70,'Pregame'),now),'a kickoff passed since the preview');
 assert(c.recentScore(score(70,'Final'),now),'settled results are useful between games');
 assert(!c.recentScore(score(1440,'Final'),now));
 assert(!c.recentScore({fetchedAt:'bad'},now));
}
