import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from player_availability import historical_metadata
from collect_live_bonus import player_projection

class WeeklyIdentity(unittest.TestCase):
    def test_stat_team_saved_team_and_wrong_week(self):
        current={'1':{'team':'FA'},'2':{'team':'MIN'}}
        saved={'week':6,'final':True,'teams':[{'starters':[{'id':'2','weeklyNFLTeam':'ATL'}],'bench':[]}]}
        details={'1':{'nflTeam':'CHI','week':6},'2':{'nflTeam':'DET','week':5}}
        meta=historical_metadata(current,details,6,saved)
        self.assertEqual([meta[k]['team'] for k in current],['CHI','ATL'])
        self.assertEqual(current['1']['team'],'FA')
        self.assertEqual(historical_metadata(current,details,7,saved),current)

    def test_missing_zero_and_true_bye(self):
        def project(team,fs):
            return player_projection({'id':'1','gameSecondsRemaining':3600},
                {'1':{'team':team}},fs,{'CHI':{}},{'1':7.5})
        self.assertEqual(project('FA',{})['projectionSource'],'YTD PPG')
        self.assertEqual(project('CHI',{'1':0})['projectionSource'],'Fantasy Sharks')
        self.assertEqual(project('CHI',{'1':''})['pregameProjection'],7.5)
        self.assertEqual(project('DET',{})['gameStatus'],'Bye')
