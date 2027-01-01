"""No network. Test the actual bridge ranking code and a two-submit MFL editor."""
import copy
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import reconcile_bonus as r
from mfl_standings import Editor, parse


def data():
    return {key:{fid:[float(int(fid)+offset)]*12 for fid in sorted(r.IDS)}
            for key,offset in [('TPF',100),('PPF',200)]}


def receipt(league='ADL'):
    return dict(mode='official',status='success',season=2026,league=league,
                run_id='987',week=16,due_weeks=list(r.WEEKS),source_sha256='a'*64,
                verified_at='2026-12-31T15:00:00Z',results=r.plan(data(),r.WEEKS))


class Fake:
    def __init__(self, entries):
        self.live = copy.deepcopy(entries)
        self.live[10,'0005'] = dict(note='Commissioner adjustment')
        self.posts = []
        self.interrupt = False

    def read(self):
        return Editor({'C':'STANDADJ'},copy.deepcopy(self.live),
                      {(w,k):(f'D_{w:02}_{k}','on') for w,k in self.live},
                      {(k,w):str(w) for k in r.IDS for w in r.WEEKS})

    def submit(self,fields):
        self.posts.append(fields)
        for name in fields:
            if name.startswith('D_'):
                _,w,k = name.split('_')
                del self.live[int(w),k]
            if name.startswith('WEEK'):
                k,w = name[4:],int(fields[name])
                if (w,k) in self.live:
                    raise AssertionError('duplicate adjustment')
                self.live[w,k] = dict(id=k,week=w,note=fields['EXP'+k],
                                      **{s:int(fields[s+k] or 0) for s in 'WLT'})
        if self.interrupt:
            self.interrupt = False
            raise TimeoutError('after accepted post')
        return self.read()


class ReconcileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ack = receipt()
        cls.old = r.indexed(cls.ack['results'])
        cls.data = data()
        cls.data['TPF']['0017'][0] = 190.
        cls.target = r.indexed(r.plan(cls.data,r.WEEKS))

    def test_quarter_and_regular_season_changes_and_no_duplicate(self):
        m = Fake(self.old)
        changes = r.reconcile(m,self.old,self.target,False)
        self.assertEqual(set(changes),{3,12})
        self.assertEqual(m.posts,[])
        self.assertNotEqual(self.old[12,'0017']['note'],self.target[12,'0017']['note'])
        r.reconcile(m,self.old,self.target,True)
        self.assertEqual(m.live,{**self.target,(10,'0005'):dict(note='Commissioner adjustment')})
        self.assertEqual(len(m.posts),4)
        self.assertEqual(r.reconcile(m,self.old,self.target,True),{})
        self.assertEqual(len(m.posts),4)

    def test_note_only_and_partial_recovery(self):
        reports = data()
        reports['TPF']['0002'][10] = 100.
        target = r.indexed(r.plan(reports,r.WEEKS))
        m = Fake(self.old)
        self.assertEqual(set(r.preflight(m.live,self.old,target)),{12})
        self.assertTrue(all(all(a[k]==target[key][k] for k in 'WLT') for key,a in self.old.items()))
        m.interrupt = True
        with self.assertRaises(TimeoutError):
            r.reconcile(m,self.old,target,True)
        self.assertLess(len(m.live),129)
        r.reconcile(m,self.old,target,True)
        self.assertEqual(len(m.posts),2)
        self.assertIn('ASUBMIT',m.posts[1])
        self.assertFalse(r.preflight(m.live,self.old,target))

    def test_unknown_later_row_stops_entire_plan(self):
        m = Fake(self.old)
        m.live[12,'0001']['note']='Unrelated manual decision'
        with self.assertRaisesRegex(ValueError,'Unrecognized'):
            r.reconcile(m,self.old,self.target,True)
        self.assertFalse(m.posts)

    def test_concurrent_edit_before_submission(self):
        m = Fake(self.old)
        read = m.read
        first = read()
        m.live[10,'0005']['note']='Changed'
        m.read = Mock(side_effect=[first,read()])
        with self.assertRaisesRegex(ValueError,'changed'):
            r.reconcile(m,self.old,self.target,True)
        self.assertFalse(m.posts)

    def test_changed_while_deleting_stops(self):
        m = Fake(self.old)
        submit = m.submit
        def concurrent(fields):
            m.live[1,'0002'] = dict(note='Another row')
            return submit(fields)
        m.submit = concurrent
        with self.assertRaisesRegex(ValueError,'Removal not confirmed'):
            r.reconcile(m,self.old,self.target,True)
        self.assertEqual(len(m.posts),1)

    def test_failed_add_only_retries_missing_verified_gap(self):
        m = Fake(self.old)
        submit = m.submit
        skipped = []
        def drop_one(fields):
            if 'ASUBMIT' in fields and not skipped:
                key = next(k[4:] for k in fields if k.startswith('WEEK'))
                fields.pop('WEEK'+key)
                skipped.append(key)
            return submit(fields)
        m.submit = drop_one
        with patch.object(r.time,'sleep'):
            r.reconcile(m,self.old,self.target,True)
        self.assertEqual([k[4:] for k in m.posts[2] if k.startswith('WEEK')],skipped)
        self.assertFalse(r.preflight(m.live,self.old,self.target))

    def test_missing_starter_points_block_live_source(self):
        with patch.object(r,'mfl',return_value={'week':3,'matchup':[]}):
            with self.assertRaisesRegex(ValueError,'32 unique'):
                r.week_scores('FAFL',2026,3,None,False)
        clubs = [dict(id=k,score='7',starters='123,',opt_pts='7',player=[
            dict(id='123',score='6',status='starter',shouldStart='1')]) for k in r.IDS]
        with patch.object(r,'mfl',return_value={'week':3,'franchise':clubs}):
            with self.assertRaisesRegex(ValueError,'Starter total'):
                r.week_scores('FAFL',2026,3,None,False)

    def test_tied_cutoff_is_blocked(self):
        import subprocess
        reports = data()
        for field in reports.values():
            field['0017'] = field['0018']
        with self.assertRaises(subprocess.CalledProcessError):
            r.plan(reports,r.WEEKS)

    def test_dated_receipt_and_exact_league(self):
        with tempfile.TemporaryDirectory() as name:
            f = Path(name)/'prior.json'
            f.write_text(json.dumps(self.ack))
            with patch.object(r,'STATE',f),patch.object(r,'WEEKLY',Path(name)/'other'):
                now = datetime(2027,1,2,tzinfo=timezone.utc)
                self.assertEqual(r.prior('ADL',2026,now),self.ack)
                with self.assertRaises(ValueError):
                    r.prior('FAFL',2026,now)
                self.assertIsNone(r.prior('ADL',2027,now))

    def test_stable_input_and_successive_corrections(self):
        for league in ('ADL','FAFL'):
            with tempfile.TemporaryDirectory() as d:
                prior = Path(d)/'weekly'
                prior.write_text(json.dumps(dict(self.ack,league=league)))
                state = Path(d)/'daily'
                m = Fake(self.old)
                with patch.dict(os.environ,{'GITHUB_RUN_ID':'123','GITHUB_ACTIONS':''}), \
                     patch.object(r,'STATE',state),patch.object(r,'WEEKLY',prior), \
                     patch.object(r,'current_season',return_value=2026), \
                     patch.object(r,'season_year',return_value=2026), \
                     patch.object(r,'Standings',return_value=m),patch.object(r,'live_reports') as fetch, \
                     patch.object(r,'datetime',wraps=datetime) as clock:
                    clock.now.return_value=datetime(2027,1,2,tzinfo=timezone.utc)
                    clock.fromisoformat.side_effect=datetime.fromisoformat
                    fetch.side_effect=[self.data,data()]
                    with self.assertRaisesRegex(ValueError,'Source drift'):
                        r.run(league,True)
                    self.assertFalse(m.posts)
                    fetch.side_effect=None
                    fetch.return_value=self.data
                    r.run(league,False)
                    self.assertFalse(state.exists())
                    self.assertFalse(m.posts)
                    r.run(league,True)
                    self.assertEqual(r.indexed(json.loads(state.read_text())['results']),self.target)
                    fetch.return_value=data()
                    r.run(league,True)
                    self.assertEqual(r.indexed(json.loads(state.read_text())['results']),self.old)

    def test_mfl_form_names_week_padding_and_wrong_league(self):
        page = '<form action=csetup method=post name=sadj>'
        for k,v in [('LEAGUE_ID','22686'),('C','STANDADJ'),('form_name','sadj'),('input_expires','ok')]:
            page+=f'<input type=hidden name={k} value={v}>'
        for k in sorted(r.IDS):
            page+=f'<select name=WEEK{k}><option value="03">3</option></select>'
            page+=''.join(f'<input type=text name={f}{k}>' for f in ('W','L','T','EXP'))
        page+='<input name=ASUBMIT value="Adjust Standings"><input name=DSUBMIT value="Delete Selected Standings Adjustments">'
        page+='<table><tr id=row_D_03_0005><td><input type=checkbox name=D_03_0005></td><td></td><td>3</td><td>+1 Ties</td><td>Q1 Bonus Game (#16 - 47 APW)</td></tr></table></form>'
        form = parse(page,'22686')
        self.assertEqual(form.rows[3,'0005']['T'],1)
        mixed = parse(page.replace('+1 Ties', '+1&nbsp; Wins, +1&nbsp;Ties, '),'22686')
        self.assertEqual([mixed.rows[3,'0005'][k] for k in 'WLT'],[1,0,1])
        for invalid in (', ', '+1 Games'):
            with self.assertRaises(ValueError):
                parse(page.replace('+1 Ties',invalid),'22686')
        self.assertEqual(form.removals(3,['0005'])['D_03_0005'],'on')
        self.assertEqual(form.additions(3,{'0005':form.rows[3,'0005']})['WEEK0005'],'03')
        with self.assertRaises(ValueError):
            parse(page,'60206')
        with self.assertRaises(ValueError):
            parse(page.replace('D_03_0005></td>','D_03_0001></td>'),'22686')
