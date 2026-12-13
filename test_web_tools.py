import tempfile, unittest
from pathlib import Path
from web_tools import block_ad_request, is_outlook_mail, choose_badge, page_script, decode_report, sidebar_badge
from workspace import Workspace, atomic_json

class WebToolsTests(unittest.TestCase):
    def test_mail_scope(self):
        self.assertTrue(is_outlook_mail('outlook.live.com','/mail/0/'))
        self.assertTrue(is_outlook_mail('outlook.office.com','/mail'))
        for h,p in [('outlook.live.com.evil.test','/mail/'),('login.live.com','/mail/'),('outlook.live.com','/calendar/'),('outlook.live.com','/mailbox')]:self.assertFalse(is_outlook_mail(h,p))
    def test_ad_block(self):
        self.assertTrue(block_ad_request('outlook.live.com','/mail/0/','ib.adnxs.com'))
        self.assertTrue(block_ad_request('outlook.live.com','/mail/0/','adnxs.com'))
        for host in ['login.microsoftonline.com','outlook.live.com','graph.microsoft.com','notadnxs.com','adnxs.com.example.test','res.cdn.office.net']:
            self.assertFalse(block_ad_request('outlook.live.com','/mail/0/',host))
        self.assertFalse(block_ad_request('outlook.live.com','/mail/0/','adnxs.com',True))
        self.assertFalse(block_ad_request('login.live.com','/mail/0/','adnxs.com'))
    def test_badge_priority(self):
        self.assertEqual(choose_badge((1,100),{'x':9},'x',101),(1,'Outlook web'))
        self.assertEqual(choose_badge((0,100),{'x':9},'x',101)[0],0)
        self.assertEqual(choose_badge((1,100),{'x':9},'X',146)[0],9)
        self.assertIsNone(choose_badge((1,100),{},'',146)[0])
        self.assertIsNone(choose_badge(None,{'x':True},'x',100)[0])
    def test_existing_workspace_defaults(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'workspace.json';atomic_json(p,{'accounts':[],'dark':False});w=Workspace(p);self.assertTrue(w.data['block_ads']);self.assertFalse(w.data['dark']);w.data['block_ads']=False;w.save();self.assertFalse(Workspace(p).data['block_ads'])
    def test_script_toggle(self):
        self.assertIn('if(true)',page_script(True));self.assertIn('if(false)',page_script(False))
    def test_sidebar_badge(self):
        for count,expected in [(None,('','unknown')),(0,('','zero')),(1,('1','positive')),(1000,('999+','positive')),(True,('','unknown'))]:self.assertEqual(sidebar_badge(count),expected)
    def test_fast_sample(self):
        self.assertIn('if(!false)',page_script(True,False))
        self.assertEqual(choose_badge((1,100),{},'',105,max_age=4)[0],None)
        self.assertEqual(choose_badge((0,105),{},'',105,max_age=4)[0],0)
    def test_decode(self):
        self.assertEqual(decode_report('{"version":"3.3","state":"ok","count":1}')['count'],1)
        self.assertIsNone(decode_report('{"version":"3.3","state":"script-error","count":1}')['count'])
        self.assertEqual(decode_report(None)['state'],'no-script-result')
        self.assertIsNone(decode_report('{"version":"3.3","state":"ok","count":true}')['count'])
if __name__=='__main__':unittest.main()
