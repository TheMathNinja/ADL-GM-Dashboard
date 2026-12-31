import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from bracket import score_sum, score_order_key


class PostseasonScores(unittest.TestCase):
    def test_series(self):
        contract = json.loads((Path(__file__).parent / 'fixtures/postseason_scores.json').read_text())
        for case in contract['examples']:
            teams = [dict(seed=seed, aggregate=score_sum(*legs))
                     for seed, legs in zip(case['seeds'], case['legs'])]
            winner = min(teams, key=lambda t: score_order_key(t, True))
            self.assertEqual(teams.index(winner), case['winner'])

    def test_advancement_does_not_partition_conference_seeds(self):
        from bracket import make_games
        field = {c: [dict(name=c+str(i), seed=i, apPct=(17-i)/17,
                          record='6-6', logo='', ppg=120, pot=150)
                     for i in range(1,17)] for c in ('NFC','AFC')}
        teams = [t for group in field.values() for t in group]
        # No. 7 upsets No. 2 despite a large cumulative All-Play deficit.
        scores = {w: {t['name']: dict(points=101 if t['seed']==7 else 100,
                                      potential=120) for t in teams} for w in range(13,17)}
        elo = {w: {t['name']: 1500 for t in teams} for w in range(12,17)}
        games = make_games(field,16,scores,elo,30)
        for week in (15,16,17):
            current = {t['name']: t for g in games if g['week']==week for t in g['teams']}
            for conf in field:
                playoff = [current[conf+str(i)] for i in range(1,8)]
                ordered = sorted(playoff,key=lambda t: -t['allPlayPct'])
                self.assertEqual([t['seed'] for t in ordered],list(range(1,8)))
                self.assertEqual(current[conf+'2']['seed'],2)
        self.assertTrue(any(g['week']==15 and g['title']=='Divisional Round'
                            and {t['name'] for t in g['teams']}=={'NFC1','NFC7'} for g in games))

    def test_schedule_matches_gameday_columns(self):
        """Tuesday, revised upcoming slate and completed Thursday reconciliation."""
        import subprocess
        from preview import plan
        from write_mfl import schedule_rows
        root = Path(__file__).resolve().parents[1]
        games = json.loads((root/'tests/fixtures/adl_2025_bracket.json').read_text())['games']
        teams = [t for g in games if g['week'] == 13 for t in g['teams']]
        directory = [dict(name=t['name'], id=f'{n:04}') for n,t in enumerate(teams,1)]
        names = {t['id']:t['name'] for t in directory}
        for g in games:
            if g['category'] == 'ladder':
                g['title'] = g['title'].replace('Ladder Championship','Ladder Game 1').replace('Ladder Game','Consolation Game')
        js = """
        globalThis.BonusLiveWatchCore={};
        require('./docs/assets/weekly-matchups.js');
        const {orderGames,conferenceColumns}=globalThis.WeeklyMatchupsCore;
        const games=JSON.parse(require('fs').readFileSync(0,'utf8'));
        const conf={};
        for(const g of games.filter(g=>g.week===13))for(const t of g.teams)conf[t.name]=g.conference;
        const expected=[];
        for(let w=13;w<=17;w++){
          const clubs=games.filter(g=>g.week===w&&g.teams.length>1)
            .map(g=>g.teams.map(t=>({id:t.name,name:t.name})));
          const entries=orderGames(clubs,w,games,conf).map(clubs=>({clubs}));
          const cross=e=>new Set(e.clubs.map(t=>conf[t.name])).size>1;
          expected.push([...entries.filter(cross),...conferenceColumns(entries.filter(e=>!cross(e)),conf)]
            .map(e=>e.clubs.map(t=>t.name)));
        }
        console.log(JSON.stringify(expected));
        """
        expected = json.loads(subprocess.check_output(['node','-e',js],cwd=root,
                              input=json.dumps(games),text=True))
        for league, lid in [('ADL','60206'),('FAFL','22686')]:
            for g in games:
                if g['conference'] not in ('NFC','AFC'):
                    g['conference'] = league
            export = dict(league=dict(id=lid,franchises=dict(franchise=directory)))
            for week, order in enumerate(expected,13):
                for completed, revised in [(False,False),(False,True),(True,True)]:
                    through = week if completed else week-1
                    bracket = dict(league=league,season=2025,completedWeek=through,
                                   games=games[::-1] if revised else games)
                    slate = plan(bracket,export,through,completed=completed,reconcile=completed)
                    rows = [(names[a],names[h]) for a,h in schedule_rows(slate) if h!='BYE']
                    self.assertEqual(len(rows),len(order))
                    for pair, card in zip(rows,order):
                        self.assertTrue(set(pair)<=set(card),(league,week,pair,card))
                    if week == 17:
                        self.assertEqual(slate['games'][0]['title'],'Super Bowl')

    def test_regular_gameday_order(self):
        from unittest.mock import patch
        import os
        from gameday_order import build
        from write_mfl import schedule_rows
        root = Path(__file__).resolve().parents[1]
        ids = [f'{i:04}' for i in range(1,33)]
        conf = {fid:'NFC' if i < 16 else 'AFC' for i,fid in enumerate(ids)}
        data = dict(week=2,season=2030,league='ADL',final=False,
                    teams=[dict(id=fid,elo=1500+i,opponentIds=[ids[i^1]]) for i,fid in enumerate(ids)])
        previous = Path.cwd()
        try:
            os.chdir(root)
            with patch('gameday_order.read',return_value=data), patch.object(
                    Path,'read_text',return_value='const CONFERENCES='+json.dumps(conf)+';'):
                rows = schedule_rows(build('ADL',2030,2,False))
                self.assertEqual(rows[:2],[('0015','0016'),('0031','0032')])
                data['teams'][0]['elo'] += 100
                self.assertEqual(schedule_rows(build('ADL',2030,2,False))[0],('0001','0002'))
                with self.assertRaises(ValueError):
                    build('ADL',2030,2,True)
        finally:
            os.chdir(previous)
