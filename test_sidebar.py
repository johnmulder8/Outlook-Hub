import tempfile, unittest
from pathlib import Path
from workspace import (Workspace, atomic_json, new_account, COLORS, sidebar_width,
                       SIDEBAR_DEFAULT, SIDEBAR_MIN, SIDEBAR_MAX, account_matches,
                       startup_account, summary_text, profile_path)

class SidebarTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'workspace-v3.json'
        self.a=new_account('Personal Mail','cosmin@example.test','Personal',COLORS[0])
        self.b=new_account('Work Mail','work@example.test','Work / school',COLORS[1])
    def test_legacy_settings_migration(self):
        old={'accounts':[self.a,self.b],'dark':False,'tray':True,'startup':True,'auto_manager':True,'block_ads':False,'last':self.b['id']}
        atomic_json(self.path,old); w=Workspace(self.path)
        for k,v in old.items():
            if k!='auto_manager':self.assertEqual(w.data[k],v)
        self.assertNotIn('auto_manager',w.data)
        self.assertEqual(w.data['sidebar_width'],SIDEBAR_DEFAULT); self.assertFalse(w.data['sidebar_collapsed'])
        self.assertEqual(profile_path(w.accounts[1]['id']).name,self.b['id'])
        w.save(); self.assertEqual(Workspace(self.path).accounts,[self.a,self.b])
    def test_sidebar_persistence(self):
        w=Workspace(self.path);w.data.update(sidebar_width=390,sidebar_collapsed=True);w.save()
        other=Workspace(self.path);self.assertEqual(other.data['sidebar_width'],390);self.assertTrue(other.data['sidebar_collapsed'])
    def test_width_validation(self):
        self.assertEqual(sidebar_width(-2),SIDEBAR_MIN); self.assertEqual(sidebar_width(10000),SIDEBAR_MAX)
        for bad in [None,True,'300',[],3.5]: self.assertEqual(sidebar_width(bad),SIDEBAR_DEFAULT)
    def test_last_used(self):
        self.assertEqual(startup_account([self.a,self.b],self.b['id']),self.b['id'])
    def test_startup_fallback(self):
        self.assertEqual(startup_account([self.a,self.b],None),self.a['id']);self.assertEqual(startup_account([self.a],self.b['id']),self.a['id']);self.assertIsNone(startup_account([],None))
    def test_search_label_email_type(self):
        for q in ['PERSONAL','example.test personal','cosmin','   ','mail']: self.assertTrue(account_matches(self.a,q),q)
        self.assertFalse(account_matches(self.a,'work'));self.assertTrue(account_matches(self.b,'school work'))
    def test_search_does_not_change_saved_order(self):
        w=Workspace(self.path);w.add(self.a);w.add(self.b);matches=[a for a in w.accounts if account_matches(a,'work')]
        self.assertEqual(matches,[self.b]);self.assertEqual(Workspace(self.path).accounts,[self.a,self.b])
    def test_summary_known(self):
        self.assertEqual(summary_text([0,2,5]),'3 accounts · 7 unread'); self.assertEqual(summary_text([0]),'1 account · 0 unread')
    def test_summary_unknown(self):
        self.assertEqual(summary_text([None,2,0]),'3 accounts · 2 unread*');self.assertEqual(summary_text([None,None]),'2 accounts · unread pending')
    def test_summary_empty(self):
        self.assertEqual(summary_text([]),'0 accounts · 0 unread')
if __name__=='__main__':unittest.main()
