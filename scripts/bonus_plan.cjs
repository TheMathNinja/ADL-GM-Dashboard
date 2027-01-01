// Execute the same pure ranking and note functions as the deployed bridge.
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const ctx = vm.createContext({});
vm.runInContext(fs.readFileSync(path.join(__dirname,'BonusMFL.gs'),'utf8'),ctx);
const {reports, due} = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(due.map(week=>({week,rows:ctx.bonusMflPlan(reports,week)}))));
