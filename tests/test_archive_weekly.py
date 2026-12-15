import csv
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from archive_weekly import archive


class ArchiveTests(unittest.TestCase):
    def test_both_leagues(self):
        for league,lid in [('ADL','60206'),('FAFL','22686')]:
            with self.subTest(league=league), TemporaryDirectory() as tmp:
                data = Path(tmp)
                (data/'refresh_receipts').mkdir()
                receipt = data/'refresh_receipts/corrections.json'
                report = dict(season=2026, league_id=lid, week=16, status='success',
                              process='corrections', bonus_mfl_verified=True, payouts_verified=True)
                receipt.write_text(json.dumps(report))
                adl = league=='ADL'
                target = data/('bonus_history.csv' if adl else 'historical_weekly.csv')
                fields = 'points_for_week,potential_points_week' if adl else 'points,potential,off,division,conference,allplay,def'
                header = 'season,week,franchise_id,'+fields+'\n'
                target.write_text(header)
                with self.assertRaises(ValueError):
                    archive(data,league,2026)
                report['week'] = 17
                receipt.write_text(json.dumps(report))
                (data/'score_metadata.csv').write_text('season,week,official_week\n2026,17,17\n')
                ctx = dict(week=17,status='official',divmap={'00':'00'},
                           meta=[dict(id=f'{i:04}',division='00') for i in range(1,33)])
                (data/'weekly_source_context.json').write_text(json.dumps(ctx))
                file = data/('weekly_team_metrics.csv' if adl else 'current_weekly.csv')
                raw = 'season,week,franchise_id,franchise_score,potential_points,points,potential,off,deff\n'
                raw += ''.join(f'2026,{w},{i:04},100,120,100,120,70,30\n'
                               for w in range(1,18) for i in range(1,33))
                file.write_text(raw.replace('2026,1,0001,','2026,1,0002,'))
                with self.assertRaises(ValueError):
                    archive(data,league,2026)
                self.assertEqual(target.read_text(),header)
                file.write_text(raw)
                self.assertTrue(archive(data,league,2026))
                saved = target.read_bytes()
                self.assertFalse(archive(data,league,2026))
                self.assertEqual(saved,target.read_bytes())
                with target.open() as f:
                    rows = list(csv.DictReader(f))
                self.assertEqual(len(rows),32*(12 if adl else 17))
                if not adl:
                    self.assertTrue(all(float(row['allplay'])==.5 for row in rows))
