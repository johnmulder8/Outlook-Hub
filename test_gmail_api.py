"""Offline Gmail OAuth, identity, API and native mailbox regression checks."""
import ast, base64, json, tempfile, threading, time, unittest, uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, Mock
from urllib.parse import urlsplit, parse_qs, urlencode
from email.message import EmailMessage
from email.parser import BytesParser
from email import policy
import requests
import gmail_api as g

CLIENT={'client_id':'test.apps.googleusercontent.com','client_secret':'test-secret'}
ACCOUNT={'id':str(uuid.uuid4()),'email':'one@example.test','kind':'Gmail','label':'One'}
class Store:
    def __init__(self):self.data={None:CLIENT}
    def load(self,ident=None):
        if ident not in self.data:raise g.NeedsAuth('Missing authorization')
        return self.data[ident].copy()
    def save(self,value,ident=None):self.data[ident]=value.copy()
    def exists(self,ident=None):return ident in self.data
    def remove(self,ident):self.data.pop(ident,None)
def response(status=200,data=None):
    r=Mock();r.status_code=status;r.ok=status<400;r.json.return_value={} if data is None else data;return r

def token(email=ACCOUNT['email'],expires=None):return dict(access_token='access-test',refresh_token='refresh-test',email=email,client_id=CLIENT['client_id'],expires=time.time()+3600 if expires is None else expires)

class GmailTests(unittest.TestCase):
    def setUp(self):self.store=Store();self.client=g.GmailClient(ACCOUNT,self.store)
    def authorized(self,**kwargs):self.store.save(token(**kwargs),ACCOUNT['id']);return self.client
    def test_desktop_client_only(self):
        self.assertEqual(g.parse_client(json.dumps({'installed':CLIENT})),CLIENT)
        for bad in [{},{'web':CLIENT},{'installed':{'client_id':'wrong','client_secret':'x'}}]:
            with self.assertRaises(g.GmailError):g.parse_client(json.dumps(bad))
    def test_oauth_pkce_state_loopback_scope(self):
        u=g.oauth_url(CLIENT,'http://127.0.0.1:4231/callback','state','verifier','one@example.test');p=urlsplit(u);q=parse_qs(p.query)
        self.assertEqual(p.netloc,'accounts.google.com');self.assertEqual(q['scope'],[g.SCOPE]);self.assertEqual(q['code_challenge_method'],['S256']);self.assertEqual(q['access_type'],['offline']);self.assertNotIn('client_secret',q);self.assertEqual(q['login_hint'],['one@example.test']);self.assertEqual(q['state'],['state']);self.assertNotEqual(q['code_challenge'],['verifier'])
    def test_invalid_callback_not_accepted(self):
        self.assertIsNone(g.callback_result('/callback?code=x&state=wrong','right'));self.assertIsNone(g.callback_result('/other?code=x&state=right','right'));self.assertEqual(g.callback_result('/callback?code=x&state=right','right'),('code','x'));self.assertEqual(g.callback_result('/callback?error=denied&state=right','right'),('error',None))
    def test_real_loopback_pkce_callback(self):
        def browser(url):
            q=parse_qs(urlsplit(url).query);target=q['redirect_uri'][0];state=q['state'][0]
            def send():
                self.assertEqual(requests.get(target+'?code=bad&state=wrong',timeout=3).status_code,400)
                self.assertEqual(requests.get(target+'?'+urlencode({'code':'test-code','state':state}),timeout=3).status_code,200)
            threading.Thread(target=send,daemon=True).start();return True
        with patch('gmail_api.webbrowser.open',side_effect=browser):code,uri,verifier=g.get_code(CLIENT,ACCOUNT['email'],threading.Event(),timeout=5)
        self.assertEqual(code,'test-code');self.assertTrue(uri.startswith('http://127.0.0.1:'));self.assertTrue(43<=len(verifier)<=128)
    def test_cancel(self):
        flag=threading.Event();flag.set()
        with patch('gmail_api.webbrowser.open',return_value=True),self.assertRaises(g.GmailError):g.get_code(CLIENT,'',flag,timeout=1)
    def test_connect_correct_identity_and_store(self):
        with patch('gmail_api.get_code',return_value=('c','http://127.0.0.1:8/callback','v')),patch('gmail_api.token_request',return_value={'access_token':'access','refresh_token':'refresh','expires_in':3600}) as tr,patch('gmail_api.requests.request',return_value=response(data={'emailAddress':ACCOUNT['email']})):
            self.assertEqual(self.client.connect(),ACCOUNT['email']);self.assertEqual(self.store.load(ACCOUNT['id'])['email'],ACCOUNT['email']);self.assertEqual(tr.call_args.kwargs['code_verifier'],'v')
    def test_mismatch_does_not_store_wrong_token_even_if_short_lived(self):
        with patch('gmail_api.get_code',return_value=('c','http://127.0.0.1:8/callback','v')),patch('gmail_api.token_request',return_value={'access_token':'access','refresh_token':'refresh','expires_in':0}),patch('gmail_api.requests.request',return_value=response(data={'emailAddress':'other@example.test'})),self.assertRaises(g.NeedsAuth):self.client.connect()
        self.assertFalse(self.store.exists(ACCOUNT['id']))
    def test_mismatch_on_edited_account(self):
        self.authorized(email='wrong@example.test')
        with patch('gmail_api.requests.request') as req,self.assertRaises(g.NeedsAuth):self.client.count()
        req.assert_not_called()
    def test_client_change_requires_reauth(self):
        self.authorized();self.store.data[None]=dict(CLIENT,client_id='other.apps.googleusercontent.com')
        with self.assertRaises(g.NeedsAuth):self.client.count()
    def test_refresh_retains_old_refresh_token(self):
        self.authorized(expires=0)
        with patch('gmail_api.token_request',return_value={'access_token':'new','expires_in':3600}),patch('gmail_api.requests.request',return_value=response(data={'messagesUnread':0})) as req:
            self.assertEqual(self.client.count(),0);self.assertEqual(req.call_args.kwargs['headers'],{'Authorization':'Bearer new'});self.assertEqual(self.store.load(ACCOUNT['id'])['refresh_token'],'refresh-test')
    def test_refresh_grant_revoked(self):
        self.authorized(expires=0)
        with patch('gmail_api.requests.post',return_value=response(400,{'error':'invalid_grant'})),self.assertRaises(g.NeedsAuth):self.client.count()
    def test_missing_scope_rejected(self):
        with patch('gmail_api.requests.post',return_value=response(200,{'access_token':'x','scope':'other'})),self.assertRaises(g.NeedsAuth):g.token_request(CLIENT,grant_type='refresh_token')
    def test_count_exact_not_list_estimate(self):
        self.authorized()
        with patch('gmail_api.requests.request',return_value=response(data={'messagesUnread':11,'messagesTotal':200})) as req:
            self.assertEqual(self.client.count(),11);self.assertEqual(req.call_args.args[:2],('GET',g.API+'labels/INBOX'))
        for bad in ({},{'messagesUnread':False},{'messagesUnread':-1}):
            with self.assertRaises(g.GmailError):g.read_count(bad)
    def test_list_pagination_and_search(self):
        self.authorized()
        with patch.object(self.client,'request',side_effect=[{'messages':[{'id':'id1'}],'nextPageToken':'p2'},{'payload':{'headers':[{'name':'Subject','value':'Test'}]},'labelIds':['UNREAD']}]) as req:
            rows,nxt=self.client.list('INBOX','is:unread','p1');self.assertEqual(nxt,'p2');self.assertTrue(rows[0]['unread']);self.assertEqual(req.call_args_list[0].kwargs['params'],{'maxResults':20,'labelIds':'INBOX','q':'is:unread','pageToken':'p1'})
    def test_plain_mime_and_attachment(self):
        m=EmailMessage();m['From']='one@example.test';m['To']='two@example.test';m['Subject']='subject';m.set_content('hello');m.add_attachment(b'bytes',maintype='application',subtype='octet-stream',filename='file.txt');r=g.parse_message(m.as_bytes());self.assertEqual(r['text'].strip(),'hello');self.assertEqual(r['attachments'],[('file.txt',b'bytes')])
    def test_html_no_remote_resources_or_scripts(self):
        m=EmailMessage();m.set_content('<p>Hello<img src="https://example.test/track"><script>evil()</script><style>css</style> world</p>',subtype='html');r=g.parse_message(m.as_bytes());self.assertIn('Hello',r['text']);self.assertNotIn('evil',r['text']);self.assertNotIn('https:',r['text']);self.assertNotIn('css',r['text'])
    def test_send_mime_with_thread_and_attachment(self):
        self.authorized()
        with patch.object(self.client,'request',return_value={'id':'sent'}) as req:
            self.client.send('two@example.test','Re: hi','body',[('a.txt',b'abc')],{'message_id':'<a@example.test>','thread_id':'thread1','references':''});data=req.call_args.kwargs['body'];m=BytesParser(policy=policy.default).parsebytes(g.unb64(data['raw']));self.assertEqual(str(m['From']),ACCOUNT['email']);self.assertEqual(data['threadId'],'thread1');self.assertEqual(str(m['In-Reply-To']),'<a@example.test>');self.assertEqual(next(m.iter_attachments()).get_payload(decode=True),b'abc')
    def test_mutation_not_retried(self):
        self.authorized()
        with patch('gmail_api.requests.request',return_value=response(401)) as req,self.assertRaises(g.NeedsAuth):self.client.modify('id',remove=['UNREAD'])
        self.assertEqual(req.call_count,1)
    def test_no_redirect_or_token_leak(self):
        self.authorized()
        with patch('gmail_api.requests.request',return_value=response(302)) as req,self.assertRaises(g.GmailError) as e:self.client.count()
        self.assertFalse(req.call_args.kwargs['allow_redirects']);self.assertNotIn('access-test',str(e.exception))
    def test_token_path_isolated(self):
        with tempfile.TemporaryDirectory() as t:
            store=g.ProtectedStore(t);self.assertNotEqual(store.path(ACCOUNT['id']),store.path(str(uuid.uuid4())));self.assertRaises(ValueError,store.path,'../other');self.assertNotEqual(store.path(),store.path(ACCOUNT['id']))
    def test_gmail_badge_fresh_stale_reauth_zero(self):
        self.assertEqual(g.gmail_badge((0,100),'ok',101),(0,'Gmail API'));self.assertEqual(g.gmail_badge((5,100),'ok',191),(5,'Last known Gmail count (not live)'));self.assertEqual(g.gmail_badge((5,100),'sync failed',101)[0],5);self.assertIsNone(g.gmail_badge((5,100),'authorization required',101)[0])

# Exercise the real scheduler method without Qt; verify background scheduling and isolation.
class SchedulerTests(unittest.TestCase):
    def test_poll_connected_background_accounts_only(self):
        tree=ast.parse(Path(__file__).with_name('gmail_ui.py').read_text());cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='GmailJobs');fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='poll');ns=dict(time=time,POLL_SECONDS=30);exec(compile(ast.Module(body=[fn],type_ignores=[]),'gmail_ui.py','exec'),ns)
        accounts=[dict(ACCOUNT,id=str(uuid.uuid4())) for _ in range(5)];accounts[4]['kind']='Outlook';store=Store();store.data.update({a['id']:token() for a in accounts[:3]});w=SimpleNamespace(store=store,jobs={},due={},paused={accounts[1]['id']},samples={},reports={},window=SimpleNamespace(gmail_panels={}));w.busy=lambda i:i in w.jobs;calls=[];w.submit=lambda a,f,kind:calls.append(a['id']) or True
        ns['poll'](w,accounts);self.assertEqual(calls,[accounts[0]['id'],accounts[2]['id']]);self.assertEqual(w.reports[accounts[3]['id']],'not connected');self.assertNotIn(accounts[4]['id'],w.due);ns['poll'](w,accounts);self.assertEqual(len(calls),2)

if __name__=='__main__':unittest.main()
