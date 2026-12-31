const assert=require('node:assert/strict');
const test=require('node:test');
const fs=require('node:fs');
const vm=require('node:vm');
const src=fs.readFileSync(__dirname+'/../docs/team-tools/roster-refresh.js','utf8');
const board={season:2026,teams:Array(32),quotes:[{}],comp:{teams:Array(32)},rosterDate:'2026-12-31 21:04:02'};
async function run(value,runs){
  const nodes={}, button={}, window={}, modal={style:{},
    setAttribute(){},querySelector(k){return nodes[k]??={}},showModal(){this.open=true}
  };
  const document={createElement:()=>modal,body:{append(){}}};
  const fetch=async (url,options)=>{
    assert.equal(options.credentials,'omit');
    assert.equal(options.method,undefined);
    return {ok:true,json:async()=>url.includes('github.com')?{workflow_runs:runs}:value};
  };
  vm.runInNewContext(src,{window,document,location:{href:'https://example.org/cap/'},fetch,AbortSignal,URL});
  window.rosterRefresh(button,board,()=>({team:'CHI'}));
  await button.onclick();
  return [nodes['[role=status]'].textContent,nodes.a.href];
}
test('distinguish published from pending and unknown',async()=>{
  const [text,url]=await run(board,[]);
  assert.match(text,/latest published/);
  assert.equal(url,'https://github.com/TheMathNinja/ADL-GM-Dashboard/actions/workflows/refresh_rosters.yml');
  assert.match((await run(board,[{status:'queued'}]))[0],/avoid a duplicate/);
  assert.match((await run(board,null))[0],/Could not verify/);
  assert.equal((await run({...board,rosterDate:'2026-12-31 21:30:02'},[]))[1],'https://example.org/cap/?team=CHI');
  assert.match((await run({...board,teams:[],rosterDate:'2026-12-31 21:30:02'},[]))[0],/Could not confirm/);
});
