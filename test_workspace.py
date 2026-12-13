import json, tempfile, unittest, uuid
from pathlib import Path
from unittest.mock import patch
from workspace import Workspace, new_account, clean_account, COLORS, outlook_url, profile_path, atomic_json, bridge_snapshot, read_badges, badge_text, launch_args
from features import DemoPlus

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'workspace.json';self.ws=Workspace(self.path)
        self.a=new_account('Personal','a@example.test','Personal',COLORS[0]);self.b=new_account('Work','b@example.test','Work / school',COLORS[1])
    def test_add_restore(self):
        self.ws.add(self.a);self.ws.add(self.b);self.ws.data['last']=self.b['id'];self.ws.save();other=Workspace(self.path);self.assertEqual(other.accounts,[self.a,self.b]);self.assertEqual(other.data['last'],self.b['id'])
    def test_reorder(self):
        self.ws.add(self.a);self.ws.add(self.b);self.ws.reorder([self.b['id'],self.a['id']]);self.assertEqual(Workspace(self.path).accounts,[self.b,self.a]);self.assertRaises(ValueError,self.ws.reorder,[self.a['id']])
    def test_edit_remove(self):
        self.ws.add(self.a);self.ws.edit(dict(self.a,label='New label'));self.assertEqual(self.ws.accounts[0]['label'],'New label');self.ws.data['last']=self.a['id'];self.ws.remove(self.a['id']);self.assertEqual(Workspace(self.path).accounts,[]);self.assertIsNone(self.ws.data['last'])
    def test_profile_isolation(self):
        self.assertNotEqual(profile_path(self.a['id']),profile_path(self.b['id']));self.assertRaises(ValueError,profile_path,'../other');self.assertEqual(profile_path(self.a['id']).name,self.a['id'])
    def test_account_validation(self):
        for update in [dict(id='../../other'),dict(label=' '),dict(kind='Other'),dict(color='red'),dict(email='not an email')]:self.assertRaises(ValueError,clean_account,dict(self.a,**update))
    def test_corrupt_settings_preserved(self):
        self.path.write_text('bad json');w=Workspace(self.path);self.assertTrue(w.warning);self.assertRaises(RuntimeError,w.save);self.assertEqual(self.path.read_text(),'bad json')
    def test_duplicate_id_rejected(self):
        atomic_json(self.path,{'accounts':[self.a,self.a]});self.assertTrue(Workspace(self.path).warning)
    def test_urls(self):
        self.assertEqual(outlook_url('Personal'),'https://outlook.live.com/mail/0/');self.assertEqual(outlook_url('Work / school','calendar'),'https://outlook.office.com/calendar/0/');self.assertRaises(ValueError,outlook_url,'Personal','https://other.test')
    def test_badges_live_and_stale(self):
        atomic_json(self.path,{'time':100,'ttl':300,'counts':{'a@example.test':5,'b@example.test':None,'bad':-1,'bool':True}});self.assertEqual(read_badges(self.path,now=200),{'a@example.test':5});self.assertEqual(read_badges(self.path,now=401),{});self.assertEqual(read_badges(self.path,now=99),{});self.assertEqual(badge_text('A@EXAMPLE.TEST',{'a@example.test':5}),'5');self.assertEqual(badge_text('',{}),'?');self.assertEqual(badge_text('x',{'x':1000}),'999+')
    def test_bridge_ambiguous(self):
        d=DemoPlus();accounts=d.accounts();counts={d.key(a):3 for a in accounts};snap=bridge_snapshot(accounts,d,counts,120);self.assertEqual(len(snap['counts']),3);self.assertTrue(all(x==3 for x in snap['counts'].values()));second=dict(accounts[0],id='other');self.assertIsNone(bridge_snapshot([accounts[0],second],d,counts,120)['counts'][d.label(accounts[0]).casefold()])
    def test_launch_args(self):
        a=launch_args('shell.py','--manager');self.assertTrue(a[1].endswith('shell.py'));self.assertEqual(a[-1],'--manager')
    def test_zero_badge(self):self.assertEqual(badge_text('x',{'x':0}),'0')
if __name__=='__main__':unittest.main()
