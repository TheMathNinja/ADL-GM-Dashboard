import csv,json,unittest,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from weekly_matchup_stakes import add_rows

class WeeklyMatchupsTests(unittest.TestCase):
    def test_player_history(self):
        from build_weekly_matchups import write_player_history
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            meta=dict(league='ADL',season=2026,publishedThroughWeek=1)
            club=dict(starters=[dict(id='1',nflTeam='CHI',nflGame='CHI|DET',score=3)],
                      bench=[dict(id='2',gameStatus='Bye',nflTeam='MIA',score=0)])
            (folder/'week-01.json').write_text(json.dumps(dict(**meta,week=1,final=True,teams=[club])))
            (folder/'data').mkdir()
            (folder/'data/nfl_schedule_2026.csv').write_text('week,mfl_team,home_away,opponent\n1,CHI,away,DET\n')
            write_player_history(folder,meta,{1:{'1':0,'3':-1.5},2:{'1':45}},folder,{1:{'3':dict(week=1,total=-1.5,rows=[dict(event='Penalty',points=-1.5)])}})
            players={k:v for f in (folder/'player-history').glob('*.json') for k,v in json.loads(f.read_text())['players'].items()}
            self.assertEqual(players,{'1':[[0,'@DET',[]]],'2':[[None,'Bye',[]]],'3':[[-1.5,None,[['Penalty',-1.5]]]]})

    def test_published_weeks_and_lineup_results(self):
        folder=ROOT/'docs/bonus-games/matchups';index=json.loads((folder/'index.json').read_text())
        self.assertEqual(index['currentWeek'],min(17,index['publishedThroughWeek']+1))
        self.assertEqual(index['weeks'],list(range(1,index['currentWeek']+1)))
        for week in index['weeks']:
            d=json.loads((folder/f'week-{week:02}.json').read_text());teams={t['id']:t for t in d['teams']}
            self.assertEqual(len(teams),32);self.assertEqual(d['week'],week)
            pairs=set()
            postseason = week > 12
            pending = postseason and not d['final'] and week == index['currentWeek'] and all(
                not t['opponentIds'] for t in teams.values())
            for t in teams.values():
                self.assertIsInstance(t['elo'],(int,float));self.assertNotEqual(t['record'],'—')
                if postseason:
                    self.assertLessEqual(len(t['opponentIds']),1)
                else:
                    self.assertEqual(len(t['opponentIds']),1)
                other=next(iter(t['opponentIds']),None)
                if other is not None:
                    self.assertNotEqual(t['id'],other)
                    self.assertIn(t['id'],teams[other]['opponentIds'])
                    pairs.add(tuple(sorted([t['id'],other])))
                self.assertEqual(len({p['id'] for p in t['starters']}),len(t['starters']))
                if d['final']:
                    self.assertAlmostEqual(t['score'],sum(p['score'] for p in t['starters'])+t['scoreAdjustment'],places=4)
                    self.assertTrue(all(p['gameStatus'] in ['Final','Bye'] for p in t['starters']))
                else:self.assertAlmostEqual(t['projectedScore'],sum(p['liveProjection'] for p in t['starters']),places=4)
                for field in ['liveMatchups','pregameMatchups']:
                    if other in t.get(field,{}):
                        p=t[field][other];q=teams[other][field][t['id']]
                        self.assertAlmostEqual(sum(p.values()),1);self.assertTrue(all(0<=v<=1 for v in p.values()))
                        self.assertEqual(p['win'],q['loss']);self.assertEqual(p['tie'],q['tie'])
            if postseason and not pending:
                self.assertGreater(len(pairs),0)
            elif not postseason:
                self.assertEqual(len(pairs),16)

    def test_stakes_use_email_metric_and_competition_rank(self):
        with (ROOT/'data/playoff_swing.csv').open() as f:rows=list(csv.DictReader(f))
        if not rows:return
        data={};add_rows(data,rows,int(rows[0]['season']));values=data['weeks'][str(rows[0]['target_week'])]
        for original,row in zip(rows,values):
            self.assertAlmostEqual(row['combinedSwing'],float(original['team_a_swing'])+float(original['team_b_swing']))
            self.assertEqual(row['rank'],1+sum(round(x['combinedSwing'],6)>round(row['combinedSwing'],6) for x in values))

if __name__=='__main__':unittest.main()
