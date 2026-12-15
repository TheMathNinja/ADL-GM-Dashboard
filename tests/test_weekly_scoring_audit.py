import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from weekly_scoring_audit import collect

class AuditTest(unittest.TestCase):
    def test_receipt_uses_official_total_and_counts_incomplete_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            cache = root/'artifacts/top-performance-cache'
            cache.mkdir(parents=True)
            labels = root/'data/trophy_room/mfl-stat-labels.json'
            labels.parent.mkdir(parents=True)
            labels.write_text(json.dumps(dict(PD='Passes defended',ICY='Return')))
            for league,lid in [('ADL','60206'),('FAFL','22686')]:
                players = [dict(id=k,position='DT',name='Player') for k in ['16233','2','3']]
                (cache/f'2026-players-{lid}.json').write_text(json.dumps(dict(players=dict(player=players))))
                rules = [dict(event=k,range='0-100',points=v) for k,v in [('PD','*3'),('ICY','*0.1')]]
                (cache/f'{league}-2026-rules.json').write_text(json.dumps(dict(rules=dict(positionRules=[dict(positions='DT',rule=rules)]))))
                (cache/'mfl-events-2026-13.txt').write_text('16233|PD 12|ICY 6\n2|PD 1\n3|PD bad\n')
                snapshot=dict(week=13,season=2026,league_id=lid,digest='x',scores={'16233':'33.6','2':'3','3':'0','4':'4'})
                result=collect(root,lid,2026,13,snapshot)
                self.assertEqual((result['checked'],result['available']),(2,4))
                self.assertEqual(result['differences'],[dict(name='Player',id='16233',official=33.6,calculated=36.6,difference=3)])
                self.assertEqual(snapshot['scores']['16233'],'33.6')
                with self.assertRaises(ValueError):
                    collect(root,lid,2026,14,snapshot)
