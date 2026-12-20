"""Gmail desktop OAuth + API, with DPAPI-protected local credentials.
No mail or OAuth secrets are written to workspace JSON, logs, or the repository.
"""
import base64, hashlib, json, secrets, time, uuid, webbrowser, threading
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlencode, urlsplit, parse_qs, quote
from email import policy
from email.parser import BytesParser
from email.message import EmailMessage
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor
import requests
from workspace import ROOT
from onboarding import developer_client

AUTH = 'https://accounts.google.com/o/oauth2/v2/auth'
TOKEN = 'https://oauth2.googleapis.com/token'
API = 'https://gmail.googleapis.com/gmail/v1/users/me/'
SCOPE = 'https://www.googleapis.com/auth/gmail.modify'
POLL_SECONDS = 30
FRESH_SECONDS = 90

class GmailError(RuntimeError): pass
class NeedsAuth(GmailError): pass


def b64(data): return base64.urlsafe_b64encode(data).decode('ascii').rstrip('=')
def unb64(data): return base64.urlsafe_b64decode(data + '=' * (-len(data) % 4))

def parse_client(raw):
    try:
        d = json.loads(raw)['installed']
        cid, secret = d['client_id'], d['client_secret']
        if not isinstance(cid,str) or not cid.endswith('.apps.googleusercontent.com') or not isinstance(secret,str) or not secret: raise ValueError()
        return {'client_id':cid,'client_secret':secret}
    except (ValueError, TypeError, KeyError, AttributeError):
        raise GmailError('Choose a Google OAuth client JSON created for a Desktop app (not a Web application).') from None

class ProtectedStore:
    def __init__(self, root=None): self.root=Path(root) if root is not None else ROOT/'gmail-api-v4'
    def path(self, ident=None): return self.root/('client.bin' if ident is None else str(uuid.UUID(ident))+'.bin')
    def exists(self, ident=None): return self.path(ident).is_file() or (ident is None and developer_client() is not None)
    def load(self, ident=None):
        if ident is None and not self.path().is_file() and developer_client():return developer_client()
        from msal_extensions import FilePersistenceWithDataProtection
        try: return json.loads(FilePersistenceWithDataProtection(str(self.path(ident))).load())
        except Exception: raise NeedsAuth('Local Gmail authorization is missing or cannot be decrypted. Contact the application administrator or reconnect this account.') from None
    def save(self, value, ident=None):
        from msal_extensions import FilePersistenceWithDataProtection
        p=self.path(ident);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+'.'+uuid.uuid4().hex+'.tmp')
        try:
            FilePersistenceWithDataProtection(str(tmp)).save(json.dumps(value));tmp.replace(p)
        finally:tmp.unlink(missing_ok=True)
    def remove(self, ident): self.path(ident).unlink(missing_ok=True)
    def import_client(self, path): self.save(parse_client(Path(path).read_text(encoding='utf-8-sig')))

def oauth_url(client, redirect, state, verifier, email=''):
    params=dict(client_id=client['client_id'],redirect_uri=redirect,response_type='code',scope=SCOPE,
        state=state,code_challenge=b64(hashlib.sha256(verifier.encode('ascii')).digest()),code_challenge_method='S256',access_type='offline',prompt='consent select_account')
    if email:params['login_hint']=email
    return AUTH+'?'+urlencode(params)

def callback_result(path,state):
    p=urlsplit(path);q=parse_qs(p.query)
    if p.path!='/callback' or not secrets.compare_digest(q.get('state',[''])[0],state):return None
    if q.get('error'):return ('error',None)
    if q.get('code'):return ('code',q['code'][0])
    return None

def get_code(client,email,cancel,timeout=180):
    if cancel.is_set():raise GmailError('Google sign-in canceled. You can retry.')
    state=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(64);received=[]
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(2);super().setup()
        def log_message(self,*_):pass
        def do_GET(self):
            result=callback_result(self.path,state)
            if result:received.append(result)
            self.send_response(200 if result else 400);self.send_header('Content-Type','text/plain; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers()
            self.wfile.write(b'Authorization received. Return to Outlook Hub.' if result else b'Invalid authorization callback.')
    with HTTPServer(('127.0.0.1',0),Handler) as server:
        server.timeout=.5;redirect=f'http://127.0.0.1:{server.server_port}/callback'
        if not webbrowser.open(oauth_url(client,redirect,state,verifier,email)):raise GmailError('Could not open your default browser.')
        deadline=time.monotonic()+timeout
        while not received and time.monotonic()<deadline and not cancel.is_set():server.handle_request()
    if cancel.is_set():raise GmailError('Google sign-in canceled. You can retry.')
    if not received:raise GmailError('Google sign-in timed out. You can retry.')
    if received[0][0]!='code':raise GmailError('Google authorization was declined.')
    return received[0][1],redirect,verifier

def token_request(client,**params):
    try:r=requests.post(TOKEN,data={**client,**params},timeout=(5,20),allow_redirects=False);d=r.json()
    except (requests.RequestException,ValueError):raise GmailError('Could not reach Google authorization. Check the network and retry.') from None
    if not 200<=r.status_code<300:
        if d.get('error')=='invalid_grant':raise NeedsAuth('Google authorization expired or was revoked. Reconnect this account.')
        raise GmailError('Google authorization failed. Verify the Desktop client and consent configuration.')
    if not d.get('access_token'):raise GmailError('Google did not return an access token.')
    if 'scope' in d and SCOPE not in d['scope'].split():raise NeedsAuth('Gmail mail-management permission was not granted. Reconnect and approve access.')
    return d

def make_token(response,client,email='',old=None):
    old=old or {};refresh=response.get('refresh_token') or old.get('refresh_token')
    if not refresh:raise NeedsAuth('No offline authorization was granted. Reconnect and allow Gmail access.')
    return {'access_token':response['access_token'],'refresh_token':refresh,'expires':time.time()+int(response.get('expires_in',3600)),'client_id':client['client_id'],'email':email or old.get('email','')}

def verify_identity(expected, actual):
    if not actual or (expected and expected.strip().casefold()!=actual.casefold()):raise NeedsAuth('The Google account does not match this mailbox email. Select the correct Google account or edit the mailbox email first.')
    return actual

def read_count(data):
    n=data.get('messagesUnread')
    if type(n) is not int or n<0:raise GmailError('Google did not return a valid Inbox unread count.')
    return n

def gmail_badge(sample,report,now):
    if report in ('not connected','authorization required','identity changed'):return None,'Gmail '+report
    if sample is None:return None,'Gmail '+(report or 'unread sync pending')
    n,stamp=sample
    if report=='ok' and 0<=now-stamp<=FRESH_SECONDS:return n,'Gmail API'
    return n,'Last known Gmail count (not live)'

class GmailClient:
    def __init__(self,account,store=None,cancel=None):
        self.account=dict(account);self.ident=account['id'];self.store=store or ProtectedStore();self.cancel=cancel or threading.Event();self.client=None;self.token=None;self.lock=threading.RLock()
    def check_cancel(self):
        if self.cancel.is_set():raise GmailError('Operation canceled.')
    def connect(self):
        self.client=self.store.load();code,redirect,verifier=get_code(self.client,self.account.get('email',''),self.cancel)
        self.check_cancel();response=token_request(self.client,grant_type='authorization_code',code=code,redirect_uri=redirect,code_verifier=verifier)
        self.token=make_token(response,self.client);actual=self.request('GET','profile',refresh=False,access_token=self.token['access_token'])['emailAddress'];verify_identity(self.account.get('email',''),actual)
        self.token['email']=actual;self.check_cancel();self.store.save(self.token,self.ident);return actual
    def access(self,force=False):
        self.check_cancel()
        with self.lock:
            if self.client is None:self.client=self.store.load()
            if self.token is None:
                self.token=self.store.load(self.ident)
                verify_identity(self.account.get('email',''),self.token.get('email'))
            if self.token['client_id']!=self.client['client_id']:raise NeedsAuth('OAuth client changed. Reconnect this Gmail account.')
            if force or time.time()+60>=self.token['expires']:
                response=token_request(self.client,grant_type='refresh_token',refresh_token=self.token['refresh_token'])
                self.token=make_token(response,self.client,old=self.token);self.check_cancel();self.store.save(self.token,self.ident)
            return self.token['access_token']
    def request(self,method,path,params=None,body=None,refresh=True,access_token=None):
        self.check_cancel();token=access_token or self.access()
        try:
            r=requests.request(method,API+path,params=params,json=body,headers={'Authorization':'Bearer '+token},timeout=(5,20),allow_redirects=False)
            # Retry GET only; never automatically replay a send or mutation.
            if r.status_code==401 and refresh and method=='GET':
                token=self.access(force=True);r=requests.request(method,API+path,params=params,json=body,headers={'Authorization':'Bearer '+token},timeout=(5,20),allow_redirects=False)
        except requests.RequestException:raise GmailError('Gmail network request failed. Check your connection and retry. For sends, check Sent before retrying.') from None
        if r.status_code==401:raise NeedsAuth('Google authorization expired. Reconnect this account.')
        if not 200<=r.status_code<300:raise GmailError(f'Gmail request failed (HTTP {r.status_code}). Check permissions, quota, or connection.')
        try:return r.json()
        except ValueError:raise GmailError('Invalid response from Gmail.') from None
    def count(self):return read_count(self.request('GET','labels/INBOX'))
    def list(self,folder='INBOX',query='',page=None):
        params={'maxResults':20}
        if folder:params['labelIds']=folder
        if folder in ('SPAM','TRASH'):params['includeSpamTrash']='true'
        if query:params['q']=query
        if page:params['pageToken']=page
        data=self.request('GET','messages',params=params)
        def metadata(row):
            m=self.request('GET','messages/'+quote(row['id'],safe=''),params={'format':'metadata','metadataHeaders':['From','Subject','Date']})
            h={x['name'].lower():x['value'] for x in m.get('payload',{}).get('headers',[])}
            return {'id':row['id'],'subject':h.get('subject','(No subject)'),'sender':h.get('from',''),'date':h.get('date',''),'snippet':m.get('snippet',''),'unread':'UNREAD' in m.get('labelIds',[])}
        self.access() # refresh once before parallel metadata requests
        with ThreadPoolExecutor(max_workers=4) as pool:rows=list(pool.map(metadata,data.get('messages',[])))
        return rows,data.get('nextPageToken')
    def message(self,ident):
        d=self.request('GET','messages/'+quote(ident,safe=''),params={'format':'raw'})
        m=parse_message(unb64(d['raw']));m['unread']='UNREAD' in d.get('labelIds',[]);m['thread_id']=d.get('threadId');return m
    def modify(self,ident,add=(),remove=()):return self.request('POST','messages/'+quote(ident,safe='')+'/modify',body={'addLabelIds':list(add),'removeLabelIds':list(remove)})
    def trash(self,ident):return self.request('POST','messages/'+quote(ident,safe='')+'/trash')
    def send(self,to,subject,text,attachments=(),reply=None,html_body=None):
        self.access();message=EmailMessage();message['From']=self.token['email'];message['To']=to;message['Subject']=subject;message.set_content(text)
        if html_body is not None:message.add_alternative(html_body,subtype='html')
        if reply and reply.get('message_id'):
            message['In-Reply-To']=reply['message_id'];message['References']=' '.join(filter(None,[reply.get('references'),reply['message_id']]))
        for name,data in attachments:message.add_attachment(data,maintype='application',subtype='octet-stream',filename=name)
        body={'raw':b64(message.as_bytes(policy=policy.SMTP))}
        if reply and reply.get('message_id') and reply.get('thread_id'):body['threadId']=reply['thread_id']
        return self.request('POST','messages/send',body=body)

class PlainHTML(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ('style','script','head'):self.skip+=1
        elif not self.skip and tag in ('p','br','div','li','tr','blockquote'):self.parts.append('\n')
    def handle_endtag(self,tag):
        if tag in ('style','script','head') and self.skip:self.skip-=1
        elif not self.skip and tag in ('p','div','li','tr'):self.parts.append('\n')
    def handle_data(self,data):
        if not self.skip:self.parts.append(data)

def parse_message(raw):
    m=BytesParser(policy=policy.default).parsebytes(raw);body=m.get_body(preferencelist=('plain','html'));text=''
    if body:
        try:text=body.get_content()
        except Exception:text=(body.get_payload(decode=True) or b'').decode('utf-8','replace')
        if body.get_content_type()=='text/html':p=PlainHTML();p.feed(text);text=''.join(p.parts)
    attachments=[]
    for part in m.iter_attachments():
        name=part.get_filename()
        if name:attachments.append((name,part.get_payload(decode=True) or b''))
    return {'sender':str(m.get('From','')),'reply_to':str(m.get('Reply-To',m.get('From',''))),'message_id':str(m.get('Message-ID','')),'references':str(m.get('References','')),'to':str(m.get('To','')),'subject':str(m.get('Subject','(No subject)')),'date':str(m.get('Date','')),'text':str(text),'attachments':attachments}
