"""Workspace migration, account drag/drop model and Gmail browser tests."""
import tempfile, unittest, uuid, json
from pathlib import Path
from unittest.mock import patch
from workspace import (Workspace, atomic_json, new_account, COLORS, UNGROUPED,
                       account_url, profile_path, gmail_profile_path, preload_targets)
from gmail_browser import launch_args, open_gmail, GMAIL_URL, find_browser

class GroupTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'workspace-v3.json';self.w=Workspace(self.path)
        self.a=new_account('A','a@example.test','Outlook',COLORS[0]);self.b=new_account('B','b@example.test','Outlook',COLORS[1],outlook_mode='Work / school');self.c=new_account('C','c@example.test','Gmail',COLORS[2]);
        for a in (self.a,self.b,self.c):self.w.add(a)
    def ids(self,g):return [a['id'] for a in self.w.accounts if a['group']==g]
    def test_real_legacy_schema_migrates(self):
        old=[{k:v for k,v in a.items() if k not in ('group','outlook_mode')} for a in (self.a,self.b)]
        old[0]['kind']='Personal';old[1]['kind']='Work / school';atomic_json(self.path,{'accounts':old,'last':self.b['id'],'block_ads':False})
        w=Workspace(self.path);self.assertFalse(w.warning);self.assertEqual(w.accounts,[self.a,self.b]);self.assertEqual(w.data['last'],self.b['id']);self.assertFalse(w.data['block_ads']);self.assertEqual(account_url(w.accounts[1]),'https://outlook.office.com/mail/0/');self.assertEqual(profile_path(w.accounts[0]['id']).name,old[0]['id'])
    def test_reorder_within_group(self):
        g=self.w.add_group('Team');self.w.move_account(self.a['id'],g);self.w.move_account(self.b['id'],g);self.w.move_account(self.b['id'],g,self.a['id']);self.assertEqual(self.ids(g),[self.b['id'],self.a['id']]);self.w.move_account(self.b['id'],g,self.a['id'],True);self.assertEqual(self.ids(g),[self.a['id'],self.b['id']])
    def test_cross_group_drop_before_after(self):
        g=self.w.add_group('Team');h=self.w.add_group('Clients');self.w.move_account(self.a['id'],g);self.w.move_account(self.b['id'],h);self.w.move_account(self.c['id'],h,self.b['id']);self.w.move_account(self.a['id'],h,self.b['id'],True);self.assertEqual(self.ids(g),[]);self.assertEqual(self.ids(h),[self.c['id'],self.b['id'],self.a['id']]);self.assertEqual(Workspace(self.path).accounts,self.w.accounts)
    def test_empty_and_collapsed_group_drop(self):
        g=self.w.add_group('Empty');self.w.toggle_group(g);self.w.move_account(self.c['id'],g);self.assertTrue(Workspace(self.path).groups[0]['collapsed']);self.assertEqual(self.ids(g),[self.c['id']])
    def test_delete_group_keeps_ids_last_and_route(self):
        g=self.w.add_group('Team');self.w.move_account(self.b['id'],g);self.w.data['last']=self.b['id'];self.w.delete_group(g);self.assertEqual(self.w.accounts[self.w.index(self.b['id'])],self.b);self.assertEqual(self.w.data['last'],self.b['id']);self.assertEqual(len(self.w.accounts),3)
    def test_group_order_and_rename(self):
        a=self.w.add_group('First');b=self.w.add_group('Second');self.w.move_group(b,-1);self.w.rename_group(a,'Renamed');self.assertEqual([(g['id'],g['name']) for g in Workspace(self.path).groups],[(b,'Second'),(a,'Renamed')]);self.assertEqual(self.w.group_rows()[0]['id'],UNGROUPED)
    def test_invalid_group_or_target(self):
        g=self.w.add_group('Team');before=self.path.read_bytes();self.assertRaises(ValueError,self.w.add_group,'team');self.assertRaises(ValueError,self.w.add_group,'Ungrouped');self.assertRaises(ValueError,self.w.delete_group,UNGROUPED);self.assertRaises(ValueError,self.w.move_account,self.a['id'],g,self.b['id']);self.assertRaises(ValueError,self.w.move_account,self.a['id'],str(uuid.uuid4()));self.assertEqual(self.path.read_bytes(),before)
    def test_group_save_failure_rolls_back(self):
        with patch.object(self.w,'save',side_effect=OSError('disk')):self.assertRaises(OSError,self.w.add_group,'Test')
        self.assertEqual(self.w.groups,[])
    def test_gmail_provider_immutable_and_no_outlook_route(self):
        self.assertEqual(self.c['kind'],'Gmail');self.assertNotIn('outlook_mode',self.c);self.assertRaises(ValueError,account_url,self.c);self.assertRaises(ValueError,self.w.edit,dict(self.c,kind='Outlook'))
    def test_gmail_not_preloaded(self):
        self.assertEqual(preload_targets(self.w.accounts,self.a['id']),[self.b['id']]);self.assertEqual(preload_targets(self.w.accounts,self.c['id']),[self.a['id'],self.b['id']])
    def test_profile_separation(self):
        self.assertNotEqual(gmail_profile_path(self.c['id']),profile_path(self.c['id']));self.assertNotEqual(gmail_profile_path(self.c['id']),gmail_profile_path(self.a['id']));self.assertRaises(ValueError,gmail_profile_path,'../')
    def test_ungrouped_collapse_persists(self):
        self.w.toggle_group(UNGROUPED);self.assertTrue(Workspace(self.path).group_rows()[0]['collapsed'])

class GmailBrowserTests(unittest.TestCase):
    def test_args_safe(self):
        args=launch_args('C:/Program Files/browser.exe',Path('C:/Users/A B/profile'));self.assertEqual(args[0],'C:/Program Files/browser.exe');self.assertIn('--user-data-dir=C:/Users/A B/profile',args);self.assertTrue(args[-1].endswith(GMAIL_URL));self.assertRaises(ValueError,launch_args,'x','y','https://example.com')
    def test_preferred_browser_retained(self):
        with tempfile.TemporaryDirectory() as t,patch('gmail_browser.gmail_profile_path',return_value=Path(t)),patch('gmail_browser.find_browser',return_value=('edge',Path('edge.exe'))) as find,patch('gmail_browser.subprocess.Popen') as popen:
            open_gmail(str(uuid.uuid4()));find.assert_called_with(None);open_gmail(str(uuid.uuid4()));find.assert_called_with('edge');self.assertFalse(popen.call_args.kwargs['shell']);self.assertIn('--user-data-dir='+str(Path(t)/'edge'),popen.call_args.args[0])
    def test_browser_detection(self):
        with tempfile.TemporaryDirectory() as t,patch.dict('os.environ',{'PROGRAMFILES':t},clear=True):
            p=Path(t)/'Google/Chrome/Application/chrome.exe';p.parent.mkdir(parents=True);p.touch();self.assertEqual(find_browser(),('chrome',p));self.assertRaises(RuntimeError,find_browser,'edge')

if __name__=='__main__':unittest.main()
