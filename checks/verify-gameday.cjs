// Run from a checkout with Playwright installed. No dispatch or manual forecast calls.
const {chromium}=require('playwright'),fs=require('fs'),assert=require('node:assert/strict');
(async()=>{
 const league=JSON.parse(fs.readFileSync('docs/bonus-games/matchups/index.json')).league;
 const b=await chromium.launch({executablePath:process.env.CHROMIUM,args:['--no-sandbox']});
 try{
 const p=await b.newPage({ignoreHTTPSErrors:true}),errors=[];
 p.on('pageerror',e=>errors.push(e.message));
 const [basePath,feedPath]=process.argv.slice(2);
 if(basePath){
  const pub=JSON.parse(fs.readFileSync(basePath)),feed=JSON.parse(fs.readFileSync(feedPath));
  await p.route('**/*',r=>{
   const u=new URL(r.request().url());
   const json=data=>r.fulfill({json:data,headers:{'Access-Control-Allow-Origin':'*'}});
   if(u.host.includes('mfl-live-refresh')){
    for(const key of ['checkedAt','rostersCheckedAt','lineupsCheckedAt','scoresCheckedAt','startedAt'])feed[key]=new Date().toISOString();
    return json(feed);
   }
   if(u.pathname.endsWith('gameday.json'))return json(pub);
   if(u.pathname.endsWith('live.json')||u.pathname.endsWith('recovery.json'))return r.abort();
   if(u.host.includes('vercel.app')){errors.push('Unexpected automatic compute');return r.abort()}
   if(!process.env.PUBLIC){
    const path=(league==='FAFL'&&u.pathname.includes('ADL-GM-Dashboard/assets/')?'../adl/docs/':'docs/')+u.pathname.split('-GM-Dashboard/').pop();
    if(!u.pathname.includes('..')&&fs.existsSync(path)&&fs.statSync(path).isFile())return r.fulfill({path});
    return r.abort();
   }
   return r.continue();
  });
 }
 const start=Date.now();
 await p.goto('https://themathninja.github.io/'+league+'-GM-Dashboard/gameday/index.html?verify='+start,{waitUntil:'domcontentloaded'});
 await p.waitForSelector('.wm-card',{state:'attached',timeout:45000});
 const elapsed=Date.now()-start;
 await p.waitForFunction(()=>window.BonusLiveWatch?.getSnapshot()&&!BonusLiveWatch.getBusy(),null,{timeout:60000});
 const report=await p.evaluate(()=>{
  const s=BonusLiveWatch.getSnapshot();
  const mini=[...document.querySelectorAll('.wm-mini-card')];
  return {league:s.league,teams:s.teams.length,unprojected:s.teams.filter(t=>!Number.isFinite(t.projectedScore)).map(t=>t.id),
   status:document.querySelector('#status').textContent,missing:[...document.querySelectorAll('.wm-mini-win')].filter(n=>!/BYE|%/.test(n.textContent)).length,
   count:document.querySelectorAll('.wm-mini-win').length,
   inconsistent:mini.filter(el=>{
    const full=document.querySelector('[data-wm-match="'+el.dataset.wmJump+'"]');
    if(!full||el.querySelector('.wm-bye-label'))return false;
    const odds=(node,q)=>[...node.querySelectorAll(q)].map(x=>x.textContent.trim()).sort().join(',');
    return odds(el,'.wm-mini-win')!==odds(full,'.wm-win b');
   }).map(x=>x.dataset.wmJump)};
 });
 console.log(league,elapsed,report,errors);
 assert.equal(report.league,league);assert.equal(report.teams,32);assert.equal(report.count,32);
 assert.deepEqual(report.unprojected,[]);assert.equal(report.missing,0);assert.deepEqual(report.inconsistent,[]);assert.deepEqual(errors,[]);
 }finally{await b.close()}
})()
