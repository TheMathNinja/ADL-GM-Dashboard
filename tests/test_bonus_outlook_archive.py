import unittest,tempfile,json
from pathlib import Path
from copy import deepcopy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from bonus_outlook_archive import merge_outlooks,preserve_playoff_pages,observed_weeks
import numpy as np

def payload(last=4,season=2026):
 d=dict(league='ADL',season=season,through_week=last)
 for section in ['weeks','cutoffs','models','observations','outlooks']:d[section]={str(w):{'value':section+str(w)} for w in range(1,last+1)}
 return d
class OutlookArchiveTests(unittest.TestCase):
 def test_model_upgrade_does_not_rewrite_published_prior_weeks(self):
  old=payload();new=payload();old['models']['1']={'version':'old-live-calibration'};new['models']['1']={'version':'fully-retrained-calibration'};merge_outlooks(new,old);self.assertEqual(new['models']['1']['version'],'old-live-calibration')
 def test_earlier_scores_models_and_cutoffs_survive_rebuild(self):
  old=payload();new=payload();new['weeks']['1']={'corrected':True};new['models']['1']={'new_model':True};new['observations']['1']={'later_correction':True};merge_outlooks(new,old)
  for section in ['weeks','cutoffs','models','observations','outlooks']:self.assertEqual(new[section]['1'],old[section]['1'])
  new['weeks']['1']['value']='mutation';self.assertNotEqual(new['weeks']['1'],old['weeks']['1'])
 def test_legacy_reconstructions_use_current_model(self):
  old=payload();old['outlooks']['1']={'kind':'reconstructed'};new=payload();new['models']['1']={'new_model':True};merge_outlooks(new,old);self.assertEqual(new['models']['1'],{'new_model':True})
 def test_active_week_can_refresh(self):
  old=payload();new=payload();new['models']['4']={'new_model':True};merge_outlooks(new,old);self.assertEqual(new['models']['4'],{'new_model':True})
 def test_last_week_freezes_on_advance(self):
  old=payload();new=payload(5);new['weeks']['4']={'changed':True};merge_outlooks(new,old);self.assertEqual(new['weeks']['4'],old['weeks']['4'])
 def test_season_reset_and_rollback(self):
  old=payload();new=payload(1,2027);self.assertEqual(merge_outlooks(deepcopy(new),old),new)
  with self.assertRaises(ValueError):merge_outlooks(payload(3),old)
 def test_saved_playoffs_restored_and_current_refreshed(self):
  with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as folder:
   assert Path(folder).resolve().is_relative_to(Path(__file__).resolve().parent)
   root=Path(folder);out=root/'docs/bonus-games';pp=root/'docs/playoff-picture';pp.mkdir(parents=True);archive=out/'outlooks/2026';archive.mkdir(parents=True)
   for w in range(1,4):
    (archive/f'through-week-{w:02}-playoffs.html').write_text('saved'+str(w));(pp/f'ADL_2026_W{w+1:02}_playoff_and_draft_forecast.html').write_text('rebuilt')
   (pp/'index.html').write_text('current');preserve_playoff_pages(root,out,payload())
   for w in range(1,4):self.assertEqual((pp/f'ADL_2026_W{w+1:02}_playoff_and_draft_forecast.html').read_text(),'saved'+str(w))
   self.assertEqual((archive/'through-week-04-playoffs.html').read_text(),'current')
 def test_weekly_ties_and_records_use_own_scores(self):
  ids=[str(i).zfill(4) for i in range(32)];s=np.array([np.arange(32,dtype=float),np.arange(32,dtype=float)]);s[0,0]=1;p=s+10;data=observed_weeks(ids,s,p);self.assertEqual(data['1'][0]['record'],'0-30-1');self.assertEqual(data['1'][0]['ap'],.5);self.assertTrue(data['1'][0]['tied']);self.assertEqual(data['2'][0]['record'],'0-31-0')

 def test_archived_playoff_keeps_selection_and_gets_latest_week(self):
  with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as folder:
   root=Path(folder);out=root/'docs/bonus-games';pp=root/'docs/playoff-picture';pp.mkdir(parents=True);archive=out/'outlooks/2026';archive.mkdir(parents=True)
   old='<p>frozen forecast</p><div class="adl-outlook-nav"><select><option value="ADL_2026_W02_playoff_and_draft_forecast.html" selected>Week 2 Outlook</option></select></div>'
   latest='<p>latest forecast</p><div class="adl-outlook-nav"><select><option value="ADL_2026_W05_playoff_and_draft_forecast.html" selected>Week 5 Outlook</option><option value="ADL_2026_W04_playoff_and_draft_forecast.html">Week 4 Outlook</option><option value="ADL_2026_W03_playoff_and_draft_forecast.html">Week 3 Outlook</option><option value="ADL_2026_W02_playoff_and_draft_forecast.html">Week 2 Outlook</option></select></div>'
   for w in range(1,4):(archive/f'through-week-{w:02}-playoffs.html').write_text(old,encoding='utf8')
   (pp/'index.html').write_text(latest,encoding='utf8');preserve_playoff_pages(root,out,payload())
   page=(pp/'ADL_2026_W02_playoff_and_draft_forecast.html').read_text(encoding='utf8')
   self.assertIn('frozen forecast',page);self.assertIn('Week 5 Outlook',page)
   self.assertIn('value="ADL_2026_W02_playoff_and_draft_forecast.html" selected',page)
   self.assertNotIn('value="ADL_2026_W05_playoff_and_draft_forecast.html" selected',page)

if __name__=='__main__':unittest.main()

class ArchiveAssetTests(unittest.TestCase):
 def test_asset_depth_and_restore(self):
  from bonus_outlook_archive import playoff_assets
  import re
  root=Path(__file__).resolve().parents[1]
  pages=list((root/'docs/bonus-games/outlooks').glob('*/*-playoffs.html'))
  self.assertTrue(pages)
  for path in pages:
   page=path.read_text()
   self.assertEqual(page,playoff_assets(page,archive=True))
   restored=playoff_assets(page,archive=False)
   self.assertEqual(page,playoff_assets(restored,archive=True))
   for folder,html in [(path.parent,page),(root/'docs/playoff-picture',restored)]:
    for asset in re.findall(r'''(?:src|href)=["']([^"'?]*?/assets/[^"'?]+)''',html):
     if asset.startswith('../'):
      self.assertTrue((folder/asset).is_file(),(path,asset))
