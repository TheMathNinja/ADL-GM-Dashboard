const assert=require('node:assert/strict');
require('../docs/assets/bonus-live-watch.js');
;(async()=>{
 const read=globalThis.BonusLiveWatchCore.readGamedayForecast;
 let calls=0;
 const unavailable=async()=>{calls++;return {ok:false,status:503}};
 const context={league:'ADL',season:2026,week:16};
 for(const manual of [false,false,true])
  await assert.rejects(read(context,unavailable,manual),{forecastStatus:503});
 assert.equal(calls,2);
 await assert.rejects(read({...context,week:17},unavailable),{forecastStatus:503});
 assert.equal(calls,3);
})().catch(e=>{console.error(e);process.exitCode=1});
