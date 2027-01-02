const fs=require('fs'),vm=require('vm'),zlib=require('zlib');
const d=JSON.parse(fs.readFileSync('docs/team-tools/board.json'));
const bank=JSON.parse(zlib.inflateSync(Buffer.from(d.extDisplay,'base64')));
const c={};vm.createContext(c);
vm.runInContext(fs.readFileSync('docs/ext/calculator.js','utf8'),c);c.b=bank;vm.runInContext('bank=b',c);
let count=0,bad=0,missing=0;
d.quotes.forEach((q,i)=>{
 for(let w=0;w<=d.week;w++){
 const {best,rows}=c.rankInputs(q,w,d.season);
 const vals=c.hypotheticalRates(q.salary,q.years,w,best);
 const h=bank.weeks[i][w];
 if(!Number.isFinite(best))missing++;
 if(bank.views[i].option)continue;
 vals.forEach(([n,s,e,b],j)=>{
 count++;
 if(h.prices[2*j]!==s||h.prices[2*j+1]!==e||h.base!==b){
 if(bad++<3)console.log(i,q.id,w,n,s,e,b,h.prices.slice(2*j,2*j+2),h.base,h.used);
 }
 })
 }
});
console.log({count,bad,missing});if(!count||bad||missing)process.exitCode=1;
