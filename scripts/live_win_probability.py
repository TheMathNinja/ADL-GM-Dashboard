"""Shared H2H simulation and Bonus probabilities. Continuous NIG uses fitted game-state means, variance and shared NFL-game dependence; legacy shapes remain supported."""
import hashlib,html,json
from pathlib import Path
import numpy as np

def nig_increment(rng,a,b,f,n):
    gamma=np.sqrt(a*a-b*b)
    # IG(delta/gamma, delta^2) is the mixing subordinator at exposure delta=f.
    v=rng.wald(f/gamma,f*f,n)
    return (b*(v-f/gamma)+np.sqrt(v)*rng.standard_normal(n))/np.sqrt(a*a/gamma**3)

def effective_projection(player):
    return float(player.get('calibratedPregameProjection',player.get('pregameProjection')) or 0)

def simulate(teams,model,draws=20000,seed=62813):
    """One joint simulation for all clubs; reciprocal odds share the same draws."""
    if model.get('shape')=='ContinuousNIG':
        from live_continuous_nig import simulate as continuous_simulate
        return continuous_simulate(teams,model,draws,seed)
    rng=np.random.default_rng(seed);samples={t['id']:np.full(draws,float(t['score'])) for t in teams}
    pending=[]
    for t in teams:
        for p in t.get('starters',[]):
            from player_availability import remaining_exposure
            f=remaining_exposure(p)
            if not f:continue
            pending.append((t,p,f))
    projections=[max(0,effective_projection(p)) for t in teams for p in t.get('starters',[]) if p.get('pregameProjection') is not None]
    level=float(np.mean(projections)) if projections else model['referenceLevel']
    # Stabilize season scale for unusual/incomplete lineups, without changing means.
    level=max(model['referenceLevel']*.5,min(model['referenceLevel']*2,level))
    shared={}
    for game in sorted({p.get('nflGame') or 'unknown:'+p['id'] for _,p,_ in pending}):
        fractions=sorted({f for _,p,f in pending if (p.get('nflGame') or 'unknown:'+p['id'])==game})
        pace=np.zeros(draws);adv=np.zeros(draws);last=0
        for f in fractions:
            pace=pace+rng.standard_normal(draws)*np.sqrt(f-last)
            adv=adv+rng.standard_normal(draws)*np.sqrt(f-last)
            shared[game,f]=(pace.copy(),adv.copy());last=f
    pace_var=model['paceVariance'];adv_var=model['advantageVariance'];independent=max(0,1-pace_var-adv_var)
    for t,p,f in pending:
        mu=effective_projection(p)
        spec=model['positions'].get(p.get('position'),model['fallback'])
        sd=level*np.sqrt(spec['floorVariance']+spec['projectionVariance']*(max(mu,0)/level)**2)
        game=p.get('nflGame') or 'unknown:'+p['id'];pace,adv=shared[game,f]
        side=float(p.get('gameSide',1))
        z=rng.standard_normal(draws)*np.sqrt(f) if model['shape']=='Normal' else nig_increment(rng,model['a'],model['b'],f,draws)
        samples[t['id']]+=f*mu+sd*(np.sqrt(independent)*z+np.sqrt(pace_var)*pace+side*np.sqrt(adv_var)*adv)
    return samples

def bonus_outcomes(ap,points,potential,potential_complete):
    """Rank APW, then PF, then known Potential; split unresolved boundary ties.

    Return team x [win,tie,loss]. Fractional allocation avoids inventing IDs or
    deterministic simulated Potential for an unfinished NFL roster.
    """
    ap=np.asarray(ap);points=np.asarray(points);potential=np.broadcast_to(potential,ap.shape)
    complete=np.asarray(potential_complete,dtype=bool);result=[]
    for i in range(ap.shape[1]):
        same=(ap==ap[:,i,None])&(points==points[:,i,None])
        unresolved=(same&~complete[None,:]).any(1)
        better=(ap>ap[:,i,None])|((ap==ap[:,i,None])&(points>points[:,i,None]))|((~unresolved[:,None])&same&(potential>potential[:,i,None]))
        equal=same&(unresolved[:,None]|(potential==potential[:,i,None]))
        rank=better.sum(1);size=equal.sum(1)
        win=np.clip(15-rank,0,size)/size
        tie=np.clip(17-rank,0,size)/size-win
        result.append([float(win.mean()),float(tie.mean()),float((1-win-tie).mean())])
    return np.array(result)

def add_bonus_probabilities(snapshot,samples,remaining=None):
    teams=snapshot['teams'];ids=[t['id'] for t in teams];week=int(snapshot['week'])
    if len(ids)!=32:raise ValueError('Bonus probabilities require all 32 teams')
    current=np.rint(np.column_stack([samples[i] for i in ids])*10)
    def ap2(x):return 2*(x[:,:,None]>x[:,None,:]).sum(2)+(x[:,:,None]==x[:,None,:]).sum(2)-1
    weekly_ap=ap2(current);history={int(w['week']):{t['id']:t for t in w['teams']} for w in snapshot['completed']}
    later_ap=[];later_pf=[];later_pot=[]
    if remaining is not None:
        order=[remaining['ids'].index(i) for i in ids]
        future=remaining['future'][:,:,order];future_potential=remaining['potential'][:,:,order]
        if future.shape!=(len(current),12-week,32):raise ValueError('Later-week trajectory dimensions disagree')
        for j in range(12-week):
            scores=np.rint(future[:,j]*10);later_ap.append(ap2(scores));later_pf.append(scores);later_pot.append(future_potential[:,j])
    for race,start,end in [('quarter',3*((week-1)//3)+1,3*((week-1)//3)+3),('season',1,12)]:
        ap=weekly_ap.copy();points=current.copy();pot=np.array([float(t.get('potential') or 0) for t in teams]);complete=np.array([bool(t.get('potentialComplete',False)) and t.get('potential') is not None for t in teams])
        for w in range(start,week):
            if w not in history or any(i not in history[w] for i in ids):raise ValueError('Completed-week carry-forward is incomplete')
            past=[history[w][i] for i in ids];scores=np.rint([[float(t['score'])*10 for t in past]])
            ap+=ap2(scores);points+=scores
            pot+=np.array([float(t.get('potential') or 0) for t in past]);complete&=np.array([t.get('potential') is not None for t in past])
        if remaining is not None:
            pot=np.broadcast_to(pot,ap.shape).copy()
            for j in range(end-week):ap+=later_ap[j];points+=later_pf[j];pot+=later_pot[j]
        probs=bonus_outcomes(ap,points,pot,complete)
        for t,p in zip(teams,probs):t.setdefault('liveBonusProbabilities',{})[race]=dict(zip(['win','tie','loss'],map(float,p)))
    snapshot['liveBonusProbabilityBasis']='final_event_outcome' if remaining is not None else 'end_of_current_week'
    if remaining is not None:snapshot['liveBonusForecast']=remaining.get('metadata',{})
    return snapshot

def attach_h2h_probabilities(teams,model,draws=20000):
    originals={t["id"]:t for t in teams}
    teams=sorted(teams,key=lambda t:t["id"])
    teams=[{**t,"starters":sorted(t.get("starters",[]),key=lambda p:p["id"])} for t in teams]
    snapshot={"teams":teams}
    # Identical score/clock/lineup snapshots yield identical odds across refreshes.
    evidence=[(t['id'],t['score'],t.get('opponentIds',[]),[(p['id'],p['seconds'],p.get('projectionSeconds',p['seconds']),p.get('gameStatus'),p.get('pregameProjection'),p.get('calibratedPregameProjection'),p.get('nflGame'),p.get('gameSide'),p.get('score'),p.get('nflScoreboard')) for p in t.get('starters',[])]) for t in snapshot['teams']]
    seed=int.from_bytes(hashlib.sha256(json.dumps(evidence,sort_keys=True).encode()).digest()[:8],'big')
    samples=simulate(snapshot['teams'],model,draws,seed)
    finished={t['id'] for t in snapshot['teams'] if t.get('starters') and
              all(p.get('gameStatus') in ('Final','Bye') for p in t['starters'])}
    teams={t['id']:t for t in snapshot['teams']}
    for t in snapshot['teams']:
        t['liveMatchups']={}
        for other in t.get('opponentIds',[]):
            if other not in samples:continue
            if t["id"] in finished and other in finished:
                margin=round(t["score"]*10)-round(teams[other]["score"]*10)
                t["liveMatchups"][other]=dict(win=float(margin>0),tie=float(margin==0),loss=float(margin<0))
                continue
            # League scoring precision is 0.1 points. Compare rounded final totals.
            diff=np.rint(samples[t['id']]*10)-np.rint(samples[other]*10)
            t['liveMatchups'][other]=dict(win=float(np.mean(diff>0)),tie=float(np.mean(diff==0)),loss=float(np.mean(diff<0)))
    for t in snapshot["teams"]:originals[t["id"]]["liveMatchups"]=t["liveMatchups"]
    return samples,seed


def attach_postseason_probabilities(teams, samples, league, season, week, postseason_context=None):
    """Use the existing score draws and banked points for a deciding leg."""
    if week not in (13, 14, 15, 16, 17):
        return
    docs = Path(__file__).resolve().parents[1] / 'docs'
    if postseason_context is None:
        postseason_context = (
            json.loads((docs / 'playoff-picture/bracket-data.json').read_text(encoding='utf8')),
            json.loads((docs / 'bonus-games/snapshots.json').read_text(encoding='utf8')),
        )
    bracket, directory = postseason_context
    if (bracket['league'], bracket['season']) != (league, season) or directory['season'] != season:
        return
    ids = {html.unescape(team['name']): team['id']
           for team in directory['weeks'][str(directory['through_week'])]}
    current = {team['id']: team for team in teams}
    title = 'Wild Card Round' if week == 14 else '5th Place Game'
    for game in bracket['games']:
        if game['week'] != week:
            continue
        weekly = len(game['teams']) == 3 and (game.get('category') == 'ladder' or game.get('remainingWeeks') == 2)
        if not weekly and (week not in (14, 16) or game['title'] != title):
            continue
        entrants = sorted(game['teams'], key=lambda team: team['seed'])
        game_ids = [ids[team['name']] for team in entrants]
        if not all(fid in samples for fid in game_ids):
            continue
        banked = [0] * len(entrants) if weekly else [int(round(team['bankedPoints'] * 10)) for team in entrants]
        totals = [np.rint(samples[fid] * 10) + bank for fid, bank in zip(game_ids, banked)]
        winners = np.argmax(totals, axis=0)
        for i, fid in enumerate(game_ids):
            current[fid]['postseasonWin'] = {
                'week': week,
                'banked': dict(zip(game_ids, banked)),
                'win': float(np.mean(winners == i)),
            }


def attach_seed_watch(snapshot,samples):
    week=snapshot.get('week',0)
    if not 13<=week<=17:
        return
    root=Path(__file__).resolve().parents[1]
    try:
        bracket=json.loads((root/'docs/playoff-picture/bracket-data.json').read_text(encoding='utf-8'))
        identity=json.loads((root/'docs/bonus-games/matchups/week-13.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):
        return
    if any(source.get('league')!=snapshot['league'] or source.get('season')!=snapshot['season'] for source in (bracket,identity)):
        return
    ids={t['name']:t['id'] for t in identity['teams']}
    teams=snapshot['teams']
    if len(teams)!=32 or any(t['id'] not in samples for t in teams):
        return
    index={t['id']:i for i,t in enumerate(teams)}
    history={row['week']:{t['id']:t for t in row['teams']} for row in snapshot.get('completed',[])}
    if any(w not in history or set(history[w])!=set(index) for w in range(1,week)):
        return
    past=np.array([[history[w][t['id']]['score'] for t in teams] for w in range(1,week)])
    ap=((past[:,:,None]>past[:,None,:]).sum(2)+.5*((past[:,:,None]==past[:,None,:]).sum(2)-1)).sum(0)
    pf=past.sum(0)
    def club(t):
        return index[ids[t['name']]]
    def outcomes(scores):
        total_ap=ap+(scores[:,:,None]>scores[:,None,:]).sum(2)+.5*((scores[:,:,None]==scores[:,None,:]).sum(2)-1)
        total_pf=np.rint((pf+scores)*10)
        result=np.zeros(scores.shape,dtype=int)
        for conf in ('NFC','AFC'):
            field=sorted((t for g in bracket['games'] if g['week']==13 and g['conference']==conf for t in g['teams']),key=lambda t:t['seed'])
            if [t['seed'] for t in field]!=list(range(1,17)):
                raise ValueError('Incomplete conference seed field')
            indices=[club(t) for t in field]
            # Initial qualification fixes the two branches. Series results
            # determine matchups only and never affect All-Play seed order.
            group=np.broadcast_to([0]*7+[1]*9,(len(scores),16))
            order=np.lexsort((np.broadcast_to(np.arange(16),group.shape),-total_pf[:,indices],-total_ap[:,indices],group),axis=1)
            np.put_along_axis(result,np.asarray(indices)[order],np.broadcast_to(np.arange(1,17),group.shape),axis=1)
        return result
    try:
        scores=np.column_stack([samples[t['id']] for t in teams])
        simulated=outcomes(np.rint(scores*10)/10)
        current=outcomes(np.array([[t['score'] for t in teams]]))[0]
        projected=outcomes(np.array([[round(t['projectedScore'],1) for t in teams]]))[0]
    except (KeyError,TypeError,ValueError,IndexError):
        return
    snapshot['liveSeedWatchBasis']='all-play-within-branch'
    snapshot['liveSeedWatch']={t['id']:dict(current=int(current[i]),projected=int(projected[i]),
        probabilities=(np.bincount(simulated[:,i],minlength=17)[1:]/len(simulated)).tolist()) for i,t in enumerate(teams)}


def align_divisional_opponents(snapshot, postseason_context=None):
    """Use the published divisional field before MFL reconciles preliminary scores."""
    if snapshot.get('week') != 15 or snapshot.get('final') or snapshot.get('complete'):
        return
    if postseason_context is None:
        docs = Path(__file__).resolve().parents[1] / 'docs'
        postseason_context = tuple(json.loads((docs / path).read_text(encoding='utf8'))
                                   for path in ('playoff-picture/bracket-data.json', 'bonus-games/snapshots.json'))
    bracket, directory = postseason_context
    if (bracket['league'], bracket['season'], bracket['completedWeek']) != (snapshot['league'], snapshot['season'], 14):
        return
    ids = {html.unescape(t['name']): t['id'] for t in directory['weeks'][str(directory['through_week'])]}
    opponents = {}
    for game in bracket['games']:
        if game['week'] != 15 or game['title'] not in ('Divisional Round', '5th Place Game'):
            continue
        ranked = sorted(game['teams'], key=lambda t: (-t['allPlayPct'], t['seed']))
        home, away, *third = [ids[t['name']] for t in ranked]
        opponents[home], opponents[away] = [away], [home]
        for fid in third:
            opponents[fid] = []
    if len(opponents) != 14 or len(snapshot['teams']) != 32:
        raise ValueError('Incomplete divisional bracket')
    for team in snapshot['teams']:
        if team['id'] in opponents:
            team['opponentIds'] = opponents[team['id']]


def add_probabilities(snapshot,model,draws=20000,include_bonus=True,postseason_context=None):
    align_divisional_opponents(snapshot, postseason_context)
    samples,seed=attach_h2h_probabilities(snapshot["teams"],model,draws)
    attach_seed_watch(snapshot,samples)
    if snapshot.get('week') in (13, 14, 15, 16, 17):
        try:
            attach_postseason_probabilities(snapshot["teams"], samples, snapshot['league'],
                                            snapshot['season'], snapshot['week'], postseason_context)
        except (OSError, ValueError, KeyError) as error:
            print(f'Cumulative Gameday odds unavailable: {error}', flush=True)
    teams={t["id"]:t for t in snapshot["teams"]}
    snapshot['liveProbabilityModel']=dict(id=model['id'],draws=draws,trainingYears=model['trainingYears'],method=('Game-state mean and matched variance; continuous fitted-rate NIG with shared NFL-game copula and player identity' if model['shape']=='ContinuousNIG' else 'Player '+model['shape']+' increments with shared NFL-game effects'),inGameValidation=model.get('inGameValidation',False),pregameCalibration=model.get('pregameCalibration',{}),seed=str(seed),numpyVersion=np.__version__,parameters=model)
    # Archive the candidate next to the exact odds it will later be calibrated
    # against. No fitted possession effect exists yet, so it does not alter draws.
    starters=[p for t in snapshot['teams'] for p in t.get('starters',[])]
    snapshot['liveProbabilityModel']['candidateFeatures']={'unitOnField':dict(recorded=any('unitOnField' in p for p in starters),knownPlayers=sum(p.get('unitOnField') is not None for p in starters),usedForOdds=False,definitionVersion=snapshot.get('unitOnFieldDefinition',{}).get('version',1),gamePhaseRecorded=any('nflGamePhase' in p for p in starters))}
    if include_bonus and len(teams)==32 and snapshot["week"]<=12:
        try:
            from live_bonus_forecast import remaining_forecast
            remaining=remaining_forecast(snapshot['league'],snapshot['season'],snapshot['week'],draws)
            add_bonus_probabilities(snapshot,samples,remaining)
        except Exception as error:
            snapshot['liveBonusProbabilityUnavailable']=True
            print('Final Bonus probabilities unavailable:',type(error).__name__,str(error)[:180],flush=True)
    if include_bonus and len(teams)==32 and snapshot.get("week")==12 and snapshot.get("season",0)>=2026:
        try:
            from live_playoff_odds import week12_playoff_odds
            snapshot['livePlayoffOdds'] = week12_playoff_odds(snapshot, samples)
        except (ValueError, KeyError, TypeError, OSError) as error:
            print('Live playoff odds unavailable:', str(error)[:180], flush=True)
    if include_bonus and len(teams)==32 and snapshot.get('week',0)>12:
        attach_completed_bonus(snapshot)
    return snapshot


def attach_completed_bonus(snapshot):
    history={w['week']:w for w in snapshot['completed']}
    frozen=dict(league=snapshot['league'],season=snapshot['season'],week=12,
        fetchedAt=snapshot['fetchedAt'],complete=True,teams=[{**t,'potentialComplete':t.get('potential') is not None} for t in history[12]['teams']],
        completed=[w for w in snapshot['completed'] if w['week']<12])
    final_samples={t['id']:np.array([t['score']]) for t in frozen['teams']}
    add_bonus_probabilities(frozen,final_samples)
    frozen['liveBonusProbabilityBasis']='final_event_outcome'
    snapshot['bonusSnapshot']=frozen

def load_model(league):
    return json.loads((Path(__file__).resolve().parents[1]/'data/live_win_probability.json').read_text())[league]

