const assert=require('node:assert/strict');
const {calculate}=require('../docs/team-tools/scenarios.js');
const s=require('../docs/team-tools/views/scenarios.json'),d=require('../docs/team-tools/board.json');
assert.equal(s.scoreDate,d.scoreDate);
assert.equal(s.rosterDate,d.rosterDate);
assert.equal(d.teams.length,32);
for(const t of d.teams){
 const run=(...moves)=>calculate(s,d,t,moves),b=run();
 assert.equal(b.forward,Math.round(t.spend.spending*100));
 assert.equal(b.roll,Math.round(t.projection.projected_rollover*100));
 const r=s.players.find(x=>x.franchise===t.id&&x.paid);
 const drop={action:'Drop',r,penalty:0,deferred:0};
 assert.throws(()=>run(drop,drop),/already/);
 assert.equal(run(drop).forward,b.forward-Math.round(r.prev_salary*100)+(t.spend.paid<=45?Math.round(100*d.minimum):0));
 const partner=s.players.find(x=>x.conference===r.conference&&x.franchise!==t.id).franchise;
 assert.throws(()=>run({partner,net:b.limit*3}));
 const sign={action:'Sign Player',r:{player_id:'test',player:'Test'},years:2,salary:135};
 assert.equal(run(sign).next.wages,b.next.wages+149);
 assert.equal(run(drop,sign).forward,b.forward-Math.round(r.prev_salary*100)+135);
 assert.deepEqual(run(),b);
}
console.log('All franchises verified');
