import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from pooled_start_counts import start_counts,with_start_counts
from fs_pregame_calibration import calibrated_projection

class ModelAFallback(unittest.TestCase):
    def test_component_floors_and_routing(self):
        legacy = dict(intercept=2, slope=1)
        pair = [[-10,1,0,0,0,0],[0,1,1,2,3,4]]
        fit = dict(positions={'DT':pair, 'PK':pair}, dl=[1,.5])
        cal = dict(unifiedYTDPositions={'DT':legacy}, unifiedYTDGeneralPositions={'DT':legacy},
                   unifiedFSPositions={'DT':legacy}, playerYTDOverrides={'17074':legacy},
                   modelAWeeks={'202615':fit}, _startCountsContext={'season':2026,'week':15})
        def evaluate(pos='DT',source='YTD PPG',**kwargs):
            return calibrated_projection(4,pos,source,cal,start_counts={'ADL':2,'FAFL':1},**kwargs)
        self.assertEqual(evaluate(),3.5)
        self.assertEqual(evaluate('PK'),5)
        self.assertEqual(evaluate(source='Fantasy Sharks'),6)
        self.assertEqual(evaluate(submitted_starter=False),6)
        self.assertEqual(evaluate(fs_feed_available=False),6)
        self.assertEqual(evaluate(player_id='17074'),6)
        cal['_startCountsContext']['week']=14
        self.assertEqual(evaluate(),6)
