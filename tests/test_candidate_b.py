import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from fs_pregame_calibration import calibrated_projection


class CandidateB(unittest.TestCase):
    def test_weekly_curves(self):
        import json
        model = json.loads((Path(__file__).resolve().parents[1]/'data/live_win_probability.json').read_text())
        cal = next(v['pregameCalibration'] for v in model.values() if 'candidateBWeeks' in v.get('pregameCalibration', {}))
        for week in range(1, 17):
            cal['_startCountsContext'] = dict(season=2026, week=week)
            specs = cal['candidateBWeeks'][str(202600+min(week,15))]
            self.assertEqual(len(specs),11)
            for pos, fit in specs.items():
                for a,b in [(0,0),(1,0),(0,2),(2,1),(2,2)]:
                    x = 7.25
                    z = x**fit['power']
                    w = fit['weights']
                    expected = w[0]+w[1]*z+sum(w[2:2+a])+sum(w[4:4+b])+w[6]*(a+b)*z+w[7]*(4*z+(a+b)*fit['median'])/(z+fit['median'])
                    self.assertAlmostEqual(expected, calibrated_projection(x,pos,'Fantasy Sharks',cal,start_counts=dict(ADL=a,FAFL=b)))
