import numpy as np

def orderkeys(*keys):return np.lexsort(tuple(keys[::-1]),axis=-1)

def rank_field(wins,ap,pts,pot,credits,opp,conf,div):
 # All inputs have leading simulation dimension, including a single deterministic forecast.
 s=len(wins);rr=np.arange(s);dw=np.zeros((s,32),bool)
 for ix in div:
  tied=np.round(wins[:,ix],10)==np.round(wins[:,ix].max(1,keepdims=True),10)
  mini=np.full((s,len(ix)),-np.inf)
  for j,t in enumerate(ix):
   opponents=opp[:,t];num=np.zeros(s);den=np.zeros(s)
   for k,o in enumerate(opponents):
    match=np.flatnonzero(ix==o)
    if len(match):
     include=tied[:,match[0]]&tied[:,j];num+=include*credits[:,k,t];den+=include
   np.divide(num,den,out=mini[:,j],where=den>0)
  o=orderkeys(-np.round(wins[:,ix],10),-mini,-ap[:,ix],-pts[:,ix],-pot[:,ix])
  dw[rr,ix[o[:,0]]]=True
 q=dw.copy();seed=np.zeros((s,32),int)
 for ix in conf:
  o=orderkeys(np.where(dw[:,ix],np.inf,-np.round(wins[:,ix],10)),-ap[:,ix],-pts[:,ix],-pot[:,ix])
  q[rr[:,None],ix[o[:,:3]]]=True
  o=orderkeys(-ap[:,ix],-pts[:,ix],-pot[:,ix]);sq=np.take_along_axis(q[:,ix],o,axis=1)
  ranked=np.where(sq,np.cumsum(sq,1),7+np.cumsum(~sq,1));seed[rr[:,None],ix[o]]=ranked
 assert (q.sum(1)==14).all() and (dw.sum(1)==8).all()
 return q,dw,seed


from functools import lru_cache
import json
from pathlib import Path
import re

@lru_cache(maxsize=1)
def baseline():
    path = Path(__file__).resolve().parents[1] / 'docs/playoff-picture/week-12-pregame.html'
    html = path.read_text(encoding='utf8')
    marker = re.search(r'\bconst data\s*=\s*', html)
    return json.JSONDecoder().raw_decode(html[marker.end():])[0]

def week12_playoff_odds(snapshot, samples):
    conferences = baseline()
    rows = sorted((t for group in conferences.values() for t in group), key=lambda t:t['franchise_id'])
    ids = [t['franchise_id'] for t in rows]
    if len(set(ids)) != 32 or set(ids) != set(samples): raise ValueError('Incomplete playoff field')
    names = {t['name']:i for i,t in enumerate(rows)}
    by_id = {t['id']:t for t in snapshot['teams']}
    conf = [np.array(sorted(ids.index(t['franchise_id']) for t in group)) for group in conferences.values()]
    div = [np.array([i for i in c if rows[i]['division']==d]) for c in conf for d in sorted({rows[i]['division'] for i in c})]
    if sorted(map(len,conf)) != [16,16] or sorted(map(len,div)) != [4]*8: raise ValueError('Invalid playoff alignment')
    opp = np.full((12,32),-1)
    for i,t in enumerate(rows):
        for game in t['actualDetails']['matchups'] + t['winDetails']['matchups']:
            opp[int(game['week'])-1,i] = names[game['opponent']]
    if np.any(opp<0) or not np.all(np.take_along_axis(opp,opp,axis=1)==np.arange(32)): raise ValueError('Invalid Week 12 schedule')
    if any(by_id[fid]['opponentIds'] != [ids[opp[-1,i]]] for i,fid in enumerate(ids)): raise ValueError('Live schedule differs from Week 12 archive')
    historical = {int(w['week']):{t['id']:t for t in w['teams']} for w in snapshot['completed']}
    scores = np.rint(np.array([[float(historical[w][fid]['score']) for fid in ids] for w in range(1,12)])*10)
    potential = np.array([[float(historical[w][fid]['potential']) for fid in ids] for w in range(1,12)])
    current = np.rint(np.column_stack([samples[fid] for fid in ids])*10)
    # MFL has no distribution for live optimal lineups. Use its live projected
    # Potential Points for the final tiebreak, with sampled actual PF as a floor.
    live_potential = np.array([float(by_id[fid]['projectedPotential'])
        if by_id[fid].get('projectedPotential') is not None else np.nan for fid in ids])
    # Score-only snapshots can omit potential projections; retain the team's
    # observed scoring-to-potential gap for the last-resort tiebreak.
    prior_gap = np.maximum(0, (potential-scores/10).mean(0))
    live_pot = np.where(np.isfinite(live_potential), np.maximum(current/10,live_potential), current/10+prior_gap)
    if not np.isfinite(current).all() or not np.isfinite(live_pot).all() or not np.isfinite(potential).all(): raise ValueError('Missing playoff scores')
    past_ap = (scores[:,:,None]>scores[:,None,:]).sum(2)+.5*((scores[:,:,None]==scores[:,None,:]).sum(2)-1)
    live_ap = (current[:,:,None]>current[:,None,:]).sum(2)+.5*((current[:,:,None]==current[:,None,:]).sum(2)-1)
    all_ap = past_ap.sum(0)+live_ap
    all_pf = scores.sum(0)+current
    all_pot = np.rint((potential.sum(0)+live_pot)*10)
    prior_opp=np.take_along_axis(scores,opp[:11],axis=1)
    past_credit=(scores>prior_opp)+.5*(scores==prior_opp)
    live_opp=current[:,opp[11]]
    live_credit=(current>live_opp)+.5*(current==live_opp)
    wins=past_credit.sum(0)+live_credit
    past_bonuses=np.zeros(32)
    for a,b in [(0,3),(3,6),(6,9)]:
        order=orderkeys(-past_ap[a:b].sum(0),-scores[a:b].sum(0),-np.rint(potential[a:b].sum(0)*10))
        past_bonuses[order[:15]]+=1
        past_bonuses[order[15:17]]+=.5
    wins+=past_bonuses
    bonus_means=[]
    q4_ap=past_ap[9:].sum(0)+live_ap
    q4_pf=scores[9:].sum(0)+current
    q4_pot=np.rint((potential[9:].sum(0)+live_pot)*10)
    for ap,pf,pot in [(q4_ap,q4_pf,q4_pot),(all_ap,all_pf,all_pot)]:
        order=orderkeys(-ap,-pf,-pot)
        draws=np.arange(len(current))[:,None]
        bonus=np.zeros_like(wins)
        bonus[draws,order[:,:15]]=1
        bonus[draws,order[:,15:17]]=.5
        wins+=bonus
        bonus_means.append(bonus.mean(0))
    credits=np.concatenate((np.broadcast_to(past_credit,(len(current),11,32)),live_credit[:,None,:]),axis=1)
    qualified,division,seeds=rank_field(wins,all_ap,all_pf,all_pot,credits,opp,conf,div)
    # Rank one complete projected field using the same expected season totals
    # and H2H credits as the live simulations.
    field,field_div,field_seed=rank_field(
        wins.mean(0,keepdims=True), all_ap.mean(0,keepdims=True),
        all_pf.mean(0,keepdims=True), all_pot.mean(0,keepdims=True),
        credits.mean(0,keepdims=True),opp,conf,div)
    return {fid:dict(projectedSeed=int(field_seed[0,i]),
        projectedQualification='y' if field_div[0,i] else 'x' if field[0,i] else '',
        projectedAllPlayPct=float(all_ap[:,i].mean()/372*100),playoff=float(qualified[:,i].mean()),division=float(division[:,i].mean()),
        projectedWins=float(wins[:,i].mean()), currentWins=float(past_credit[:,i].sum()+past_bonuses[i]),
        matchup=dict(probability=float(live_credit[:,i].mean()), projectedScore=float(current[:,i].mean()/10), opponentProjectedScore=float(live_opp[:,i].mean()/10)),
        bonus=dict(q4=float(bonus_means[0][i]), rs=float(bonus_means[1][i])),
        seeds=(np.bincount(seeds[:,i],minlength=17)[1:17]/len(seeds)).tolist()) for i,fid in enumerate(ids)}
