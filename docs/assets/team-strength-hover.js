/* Read the published Playoff report, without executing its scripts. */
(()=>{
 const root=document.getElementById('bonus-design');if(!root)return;
 const popup=document.createElement('div');popup.id='wm-strength-popup';popup.className='wm-strength-popup';popup.hidden=true;popup.setAttribute('role','tooltip');root.append(popup);
 const escape=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const cache=new Map();let anchor=null,timer=null,sequence=0;
 function close(){clearTimeout(timer);sequence++;if(anchor)anchor.setAttribute('aria-expanded','false');anchor=null;popup.hidden=true}
 function position(){if(!anchor?.isConnected){close();return}const r=anchor.getBoundingClientRect(),w=popup.offsetWidth,h=popup.offsetHeight;popup.style.left=Math.max(8,Math.min(innerWidth-w-8,r.right+10))+'px';popup.style.top=Math.max(8,Math.min(innerHeight-h-8,r.top))+'px'}
 function ordinal(n){const m=n%100;return n+(m>=11&&m<=13?'th':({1:'st',2:'nd',3:'rd'}[n%10]||'th'))}
 function rankInk(n,total=32){const hue=120*(total-n)/Math.max(1,total-1);return `light-dark(hsl(${hue} 65% 28%),hsl(${hue} 68% 72%))`}
 function rank(rows,t,key){const v=Number(t[key]);if(t[key]==null||!Number.isFinite(v))return null;const vals=rows.filter(r=>r[key]!=null).map(r=>Number(r[key]));return {rank:1+vals.filter(v2=>v2>v+1e-8).length,tied:vals.filter(v2=>Math.abs(v2-v)<1e-8).length>1}}
 function divisionStandings(t,rows){
 if(t.division==null)return null;
 const members=rows.filter(x=>String(x.division)===String(t.division));
 const record=x=>{const [w,l,ties=0]=String(x.record).split('-').map(Number);return {w,l,ties,pct:w+l+ties?(w+.5*ties)/(w+l+ties):0};};
 const stats=new Map(members.map(x=>{const r=record(x),tied=new Set(members.filter(y=>Math.abs(record(y).pct-r.pct)<1e-10).map(y=>y.name));const games=(x.actualDetails?.matchups||[]).filter(g=>tied.has(g.opponent));const mini=games.length?games.reduce((sum,g)=>sum+(g.result==='W'?1:g.result==='T'?.5:g.result==='L'?0:Number(g.teamScore)>Number(g.opponentScore)?1:Number(g.teamScore)===Number(g.opponentScore)?.5:0),0)/games.length:-Infinity;return [x.franchise_id,{...r,mini,ap:Number(x.apPct),pf:Number(x.pointsTotal),pot:Number(x.potentialPointsTotal??Math.round(Number(x.pot)*(x.actualDetails?.weeks?.length||1)*10)/10)}];}));
 const order=[...members].sort((a,b)=>{const x=stats.get(a.franchise_id),y=stats.get(b.franchise_id);for(const key of ['pct','mini','ap','pf','pot'])if(x[key]!==y[key])return x[key]>y[key]?-1:1;return Number(b.qual==='y')-Number(a.qual==='y')||Number(a.seed)-Number(b.seed);});
 const lead=stats.get(order[0]?.franchise_id);if(!lead)return null;
 return {rows:order.map((team,i)=>({...team,divisionPosition:i+1,divisionGB:Math.max(0,((lead.w-stats.get(team.franchise_id).w)+(stats.get(team.franchise_id).l-lead.l))/2)}))};
}
 function markup(t,rows,through,context,profiles={},scoring=null){
  const matchup=context.teams.find(r=>r.id===t.franchise_id);
  const bracketTeam=context.bracketTeams.find(r=>r.name===t.name);
  const elo=bracketTeam?.elo??matchup?.elo;
  const eloRank=bracketTeam?rank(context.bracketTeams,bracketTeam,'elo'):matchup?rank(context.teams,matchup,'elo'):null;
  const record=String(bracketTeam?.record??t.record??'—').replace(/^(\d+)-(\d+)-0$/, '$1-$2');
  const num=v=>v==null||!Number.isFinite(Number(v))?'—':Number(v).toFixed(1);
  const scoringTeam=scoring?.find(row=>row.franchise_id===t.franchise_id)??t;
  const metric=(label,key)=>{const value=num(scoringTeam[key]);const r=scoring?rank(scoring,scoringTeam,key):t.ranks?.[key]||rank(rows,t,key);return `<div class="wm-strength-row" style="--rank-ink:${r?rankInk(r.rank,rows.length):'var(--gm-muted)'}"><span>${label}</span><strong>${value}</strong><span class="wm-strength-rank">${r?(r.tied?'T-':'')+ordinal(r.rank):'—'}</span></div>`};
  const ahead=r=>Number(r.apPct)>Number(t.apPct)+1e-8||(Math.abs(Number(r.apPct)-Number(t.apPct))<1e-8&&(Number(r.pointsTotal)>Number(t.pointsTotal)+1e-8||(Math.abs(Number(r.pointsTotal)-Number(t.pointsTotal))<1e-8&&Number(r.pot)>Number(t.pot)+1e-8)));
  const teamRank=1+rows.filter(ahead).length,ink=rankInk(teamRank,rows.length);
  const divisionRow=divisionStandings(t,rows)?.rows.find(r=>r.franchise_id===t.franchise_id);
  const divisionRank=divisionRow?.divisionPosition,gb=divisionRow?.divisionGB;
  const divisionLabel=divisionRank==null?'—':ordinal(divisionRank)+(divisionRank===1?' (— GB)':` (${gb} GB)`);
  const odds=t.playoffProbability==null?parseFloat(t.odds):100*Number(t.playoffProbability),seed=Number(t.seed);
  const post=(label,value,color)=>`<div class="wm-strength-post-row"><span>${label}</span><strong style="color:${color}">${value}</strong></div>`;
  const postseason=context.week>12;
  const apPct=bracketTeam?.allPlayPct;
  const apRank=bracketTeam?rank(context.bracketTeams,bracketTeam,'allPlayPct'):null;
  const apLabel=apPct==null?(t.apPct==null?'—':(100*Number(t.apPct)).toFixed(1)+'%'):Number(apPct).toFixed(1)+'%';
  const source=postseason?`Entering Week ${context.week} · scoring through Week ${scoring?context.week-1:through}`:`Week ${context.week} Outlook · through Week ${through}`;
  return `<header class="wm-strength-identity"><div><strong>${escape(t.name)}</strong>${profiles[t.name]?.gm?`<span class="wm-strength-owner">${escape(profiles[t.name].gm)}</span>`:''}<span class="wm-strength-record"><b>${escape(record)}</b> record</span></div>${t.logo?`<img src="${escape(t.logo)}" alt="">`:''}</header><div class="wm-strength-note">${source}</div><div class="wm-strength-highlights"><div class="wm-strength-highlight" style="--rank-ink:${apRank?rankInk(apRank.rank):ink}"><div><strong>${apLabel}</strong><b>${apRank?(apRank.tied?'T-':'')+ordinal(apRank.rank):ordinal(teamRank)}</b></div><span>All-Play Win%</span></div><div class="wm-strength-highlight wm-strength-elo" style="--rank-ink:${eloRank?rankInk(eloRank.rank,context.teams.length):'var(--gm-muted)'}"><div><strong>${elo==null?'—':Math.round(elo)}</strong><b>${eloRank?(eloRank.tied?'T-':'')+ordinal(eloRank.rank):'—'}</b></div><span>Elo</span></div></div><div class="wm-strength-label"><span>Scoring</span><span>League rank</span></div>${metric('PPG','ppg')}${metric('Offensive PPG','off')}${metric('Defensive PPG','deff')}${metric('Potential PPG*','pot')}<div class="wm-strength-label"><span>Postseason</span></div>${post('Division rank',divisionLabel,rankInk(Number(divisionRank),4))}${post(bracketTeam?'Bracket seed':'Seed',bracketTeam?'#'+bracketTeam.seed:Number.isFinite(seed)?'#'+String(seed):'—',rankInk(bracketTeam?.seed??seed,16))}${post(postseason?'Final qualification':'Playoff odds',Number.isFinite(odds)?Math.round(odds)+'%':'—',Number.isFinite(odds)?`light-dark(hsl(${1.2*odds} 65% 28%),hsl(${1.2*odds} 68% 72%))`:'var(--gm-muted)')}`;
 }
 async function show(el){
  clearTimeout(timer);if(anchor===el&&!popup.hidden)return;close();anchor=el;el.setAttribute('aria-expanded','true');const seq=++sequence;
  const context=window.WeeklyMatchups?.strengthContext?.();
  const week=context?.week;
  const through=Math.min(12,week-1,context?.publishedThroughWeek);
  popup.innerHTML='<span class="wm-strength-note">Loading team strengths…</span>';popup.hidden=false;position();
  if(week===1){
   const t=context.teams.find(team=>team.id===el.dataset.wmStrength);
   const eloRank=t&&rank(context.teams,t,'elo');
   popup.innerHTML=`<header class="wm-strength-identity"><div><strong>${escape(t?.name??el.dataset.wmStrengthName)}</strong></div></header><div class="wm-strength-note">Entering Week 1 · no completed games</div><div class="wm-strength-row"><span>Elo</span><strong>${t?.elo==null?'—':Math.round(t.elo)}</strong><span>${eloRank?ordinal(eloRank.rank):'—'}</span></div>`;
   position();return;
  }
  try{
   if(!(through>0))throw Error('No completed outlook');
   const outlook=String(through+1).padStart(2,'0');
   const file=DATA.league==='FAFL'?`week-${outlook}.html`:`ADL_${DATA.season}_W${outlook}_playoff_and_draft_forecast.html`;
   const url='../playoff-picture/'+file;
   let saved=cache.get(url);
   if(!saved||Date.now()-saved.at>300000){
    const response=await fetch(url,{cache:'no-cache',signal:AbortSignal.timeout(15000)});
    if(!response.ok)throw Error('Report unavailable');
    const text=await response.text();
    const match=text.match(/const\s+data\s*=\s*(\{[\s\S]*?\});\s*const\s+draft\s*=/);
    if(!match)throw Error('Metrics unavailable');
    const rows=Object.values(JSON.parse(match[1])).flat();
    if(rows.length!==32||new Set(rows.map(t=>t.franchise_id)).size!==32||
       rows.some(t=>t.actualDetails?.weeks?.at(-1)?.week!==through))throw Error('Wrong outlook data');
    const gm=text.match(/const\s+gmProfiles\s*=\s*(\{[\s\S]*?\});/);
    saved={at:Date.now(),rows,profiles:gm?JSON.parse(gm[1]):{}};
    cache.set(url,saved);
   }
   let scoring=null;
   if(week>13){
    const scoringUrl='../bonus-games/matchups/postseason-scoring.json';
    try{
     let archive=cache.get(scoringUrl);
     if(!archive||Date.now()-archive.at>300000){
      const response=await fetch(scoringUrl,{cache:'no-cache',signal:AbortSignal.timeout(15000)});
      if(!response.ok)throw Error('Postseason scoring unavailable');
      const data=await response.json();
      if(data.season!==DATA.season||data.league!==DATA.league)throw Error('Wrong postseason scoring archive');
      archive={at:Date.now(),data};cache.set(scoringUrl,archive);
     }
     const rows=archive.data.weeks[String(week-1)];
     if(rows?.length===32&&new Set(rows.map(row=>row.franchise_id)).size===32&&
        rows.every(row=>saved.rows.some(t=>t.franchise_id===row.franchise_id)))scoring=rows;
    }catch{/* Keep the labeled regular-season averages while postseason data is unavailable. */}
   }
   if(seq!==sequence||anchor!==el)return;
   const t=saved.rows.find(t=>t.franchise_id===el.dataset.wmStrength);
   if(!t)throw Error('Team unavailable');
   popup.innerHTML=markup(t,saved.rows,through,context,saved.profiles,scoring);position();
  }catch{if(seq===sequence){popup.innerHTML='<span class="wm-strength-note">Team strength metrics are unavailable for this outlook.</span>';position()}}
 }
 function later(){clearTimeout(timer);timer=setTimeout(close,140)}
 root.addEventListener('pointerover',e=>{const el=e.target.closest('[data-wm-strength]');if(el)show(el)});
 root.addEventListener('pointerout',e=>{if(e.target.closest('[data-wm-strength]')&&!e.relatedTarget?.closest?.('[data-wm-strength]'))later()});
 root.addEventListener('focusin',e=>{const el=e.target.closest('[data-wm-strength]');if(el)show(el)});
 root.addEventListener('focusout',e=>{if(e.target.closest('[data-wm-strength]'))later()});
 root.addEventListener('click',e=>{const el=e.target.closest('[data-wm-strength]');if(el){e.preventDefault();e.stopPropagation();show(el)}});
 popup.addEventListener('pointerenter',()=>clearTimeout(timer));popup.addEventListener('pointerleave',later);
 document.addEventListener('keydown',e=>{if(e.key==='Escape')close()});document.addEventListener('pointerdown',e=>{if(!e.target.closest('[data-wm-strength],#wm-strength-popup'))close()});
 window.addEventListener('scroll',close,true);window.addEventListener('resize',close);document.addEventListener('bonus-live-update',close);
})();
