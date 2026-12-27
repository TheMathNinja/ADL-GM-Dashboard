const assert=require('node:assert/strict');
require('../docs/assets/bonus-live-watch.js');
(async()=>{
 const read=globalThis.BonusLiveWatchCore.readGamedayForecast;
 const base={league:'ADL',season:2026,week:16,liveProbabilityModel:{id:'model'}};
 const data={...base,fetchedAt:new Date().toISOString(),
  teams:Array.from({length:32},(_,id)=>({id,projectedScore:1,starters:[]}))};
 const urls=[];
 const get=async url=>{urls.push(new URL(url));return {ok:true,json:async()=>data}};
 assert.equal(await read(base,get),data);
 assert.equal(urls[0].hostname,'raw.githubusercontent.com');
 assert.equal(urls[0].pathname,'/TheMathNinja/'+base.league+'-GM-Dashboard/live-bonus-watch/live.json');
 data.week=15;
 await assert.rejects(read(base,get),{forecastStatus:503});
 assert.equal(urls.length,2);
 assert.ok(urls.every(u=>u.hostname==='raw.githubusercontent.com'));
 await assert.rejects(read(base,get,true));
 assert.equal(urls[2].hostname,base.league.toLowerCase()+'-gameday-forecast.vercel.app');
})().catch(e=>{console.error(e);process.exitCode=1});
