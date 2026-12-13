"""Regression tests for the switch-triggered badge flicker in 3.4."""
import ast, time, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from web_tools import (choose_badge, stable_badge, stable_sidebar_badge,
                       STALE_SOURCE, WEB_FRESH_SECONDS, is_outlook_mail, OUTLOOK_HOSTS)
from workspace import summary_text, preload_targets
from icon_badges import unread_state
from gmail_api import gmail_badge

# Exercise the actual Window methods without importing Qt in an offline environment.
tree=ast.parse(Path(__file__).with_name('shell.py').read_text(encoding='utf-8'))
window=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Window')
names={'render_badges','invalidate_web','update_url','preload'}
ns=dict(time=time,gmail_badge=gmail_badge,stable_badge=stable_badge,stable_sidebar_badge=stable_sidebar_badge,
        STALE_SOURCE=STALE_SOURCE,unread_state=unread_state,summary_text=summary_text,ROLE=0,BADGE_ROLE=1,
        BADGE_KIND_ROLE=2,is_outlook_mail=is_outlook_mail,OUTLOOK_HOSTS=OUTLOOK_HOSTS,
        display_url=lambda u:u.path())
exec(compile(ast.Module(body=[n for n in window.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[]),'shell.py','exec'),ns)
class Item:
    def __init__(self,ident):self.d={0:ident};self.tip=''
    def data(self,r):return self.d.get(r)
    def setData(self,r,v):self.d[r]=v
    def setToolTip(self,v):self.tip=v
class Label:
    def setText(self,v):self.text=v
    def setToolTip(self,v):self.tip=v
class TestWindow:
    pass
for name in names:setattr(TestWindow,name,ns[name])

class StabilityTests(unittest.TestCase):
    def setUp(self):
        self.w=TestWindow();self.w.ws=SimpleNamespace(accounts=[{'id':i,'label':i,'email':i+'@example.test'} for i in 'abc'],data={'preload_mailboxes':True,'last':'a'})
        self.items=[Item(i) for i in 'abc'];self.w.list=SimpleNamespace(count=lambda:len(self.items),item=lambda i:self.items[i]);self.w.summary=Label();self.w.address=Label();self.w.current='a';self.w.web_badges={'c':(1,100)};self.w.badges={};self.w.web_reports={};self.w.pending={};self.w.ad_checks={};self.w.views={'a':object()};self.w.preload_skipped=set();self.w.exiting=False;self.w.offline=False
        self.w.ensure_view=lambda i:self.w.views.setdefault(i,object())
        self.w.update_desktop_badges=lambda state:setattr(self.w,"icon_state",state)
    def render(self,now):
        with patch('time.monotonic',return_value=now):self.w.render_badges()
        return self.items[2].data(1),self.items[2].data(2)
    def test_original_expiry_switch_reproduced(self):
        self.assertEqual(choose_badge((1,100),{},'',106,max_age=45)[0],1)
        self.assertIsNone(choose_badge((1,100),{},'',106,max_age=4)[0])
    def test_recorded_switch_sequence_no_dash(self):
        for selected,now in [('a',105),('c',106),('a',107),('c',108),('a',109)]:
            self.w.current=selected;self.assertEqual(self.render(now),('1','positive'))
    def test_old_sample_kept_and_distinguished(self):
        for selected in 'acac':
            self.w.current=selected;self.assertEqual(self.render(125),('1','positive'))
        self.assertEqual(self.w.summary.text,'3 accounts · 1 unread*');self.assertIn('1 last known',self.w.summary.tip);self.assertIn('2 unavailable',self.w.summary.tip)
        self.assertIn('sampled 25s ago',self.items[2].tip)
    def test_temporary_failure_then_confirmed_zero(self):
        self.w.web_reports['c']={'state':'folder-not-found'}
        self.assertEqual(self.render(107),('1','positive'))
        self.w.web_badges['c']=(0,108);self.w.web_reports['c']={'state':'ok'}
        self.assertEqual(self.render(108),('','zero'))
        self.assertEqual(self.render(140),('','zero'))
    def test_unknown_and_zero_tooltips_differ(self):
        self.w.web_badges['c']=(0,100);self.w.web_reports['c']={'state':'ok'}
        self.assertEqual(self.render(101),('','zero'));self.assertIn('Inbox unread: 0',self.items[2].tip)
        self.assertIn('Inbox unread: Unavailable',self.items[0].tip)
    def test_failed_sample_not_reported_as_live(self):
        self.w.web_reports['c']={'state':'badge-unrecognized'}
        self.assertEqual(self.render(101),('1','positive'));self.assertIn(STALE_SOURCE,self.items[2].tip)
    def test_navigation_cancels_callbacks_not_count(self):
        self.w.pending['c']=(105,'token');self.w.invalidate_web('c')
        self.assertNotIn('c',self.w.pending);self.assertEqual(self.render(106),('1','positive'))
    def test_non_mail_and_sign_in(self):
        def url(host,path):return SimpleNamespace(host=lambda:host,path=lambda:path,scheme=lambda:'https')
        self.w.update_url('c',url('outlook.live.com','/calendar/0/'));self.assertEqual(self.render(106),('1','positive'))
        self.w.update_url('c',url('login.live.com','/login'));self.assertEqual(self.render(106),('','unknown'))
    def test_graph_fallback_when_stale(self):
        self.w.badges['c@example.test']=3;self.assertEqual(self.render(125),('3','positive'))
    def test_preload_keeps_selection_and_last(self):
        self.w.preload('b');self.w.preload('c');self.assertEqual(set(self.w.views),set('abc'));self.assertEqual(self.w.current,'a');self.assertEqual(self.w.ws.data['last'],'a')
    def test_preload_respects_skip_disable_and_loads_beyond_four(self):
        self.w.preload_skipped.add('b');self.w.preload('b');self.assertNotIn('b',self.w.views)
        self.w.ws.data['preload_mailboxes']=False;self.w.preload('c');self.assertNotIn('c',self.w.views)
        self.w.ws.data['preload_mailboxes']=True;self.w.views.update({i:object() for i in 'def'});self.w.preload('c');self.assertIn('c',self.w.views)
    def test_group_header_and_gmail_do_not_use_graph(self):
        self.w.ws.accounts[1]['kind']='Gmail';self.w.badges['b@example.test']=99;self.items.insert(0,Item(None))
        with patch('time.monotonic',return_value=101):self.w.render_badges()
        self.assertIsNone(self.items[0].data(1));self.assertEqual(self.items[2].data(2),'unknown');self.assertIn('Gmail not connected',self.items[2].tip);self.assertEqual(self.w.summary.text,'3 accounts · 1 unread*')
    def test_gmail_included_in_desktop_total_and_stale(self):
        self.w.ws.accounts[1]['kind']='Gmail';self.w.gmail_jobs=SimpleNamespace(samples={'b':(5,100)},reports={'b':'ok'})
        self.render(101);self.assertEqual(self.items[1].data(1),'5');self.assertEqual(self.w.icon_state.total,6);self.assertIn('Gmail API',self.items[1].tip)
        self.w.gmail_jobs.reports['b']='sync failed';self.render(102);self.assertEqual(self.w.icon_state.total,6);self.assertEqual(self.w.icon_state.stale,1)
        self.w.gmail_jobs.reports['b']='authorization required';self.render(103);self.assertEqual(self.w.icon_state.total,1);self.assertEqual(self.items[1].data(2),'unknown')
    def test_desktop_total_tracks_hidden_and_removed_accounts(self):
        self.w.web_badges["a"]=(4,100);self.render(101);self.assertEqual(self.w.icon_state.total,5)
        self.w.current="b";self.render(125);self.assertEqual(self.w.icon_state.total,5)
        self.w.ws.accounts.pop();self.render(125);self.assertEqual(self.w.icon_state.total,4)
        self.w.web_badges["a"]=(0,126);self.render(126);self.assertEqual(self.w.icon_state.label,"")
    def test_preload_targets_order_and_bound(self):
        self.assertEqual(preload_targets([{'id':i} for i in 'abcdef'],'e'),list('abcdf'))
        self.assertEqual(preload_targets([{'id':i} for i in 'abcdef'],'e',limit=4),list('abc'))
    def test_summary_flags_partial_totals(self):
        self.assertEqual(summary_text([0,None],[2]),'3 accounts · 2 unread*')
        self.assertEqual(summary_text([],[0]),'1 account · 0 unread*')
if __name__=='__main__':unittest.main()
