"""Persistent workspace metadata. No browser cookies, tokens or email content here."""
import json, os, time, uuid, sys, subprocess
from pathlib import Path

ROOT = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'OutlookHub'
WORKSPACE = ROOT / 'workspace-v3.json'
PROFILES = ROOT / 'web-profiles-v3'
URLS = {'Personal': 'https://outlook.live.com', 'Work / school': 'https://outlook.office.com'}
SIDEBAR_MIN, SIDEBAR_MAX, SIDEBAR_DEFAULT = 215, 520, 265

def sidebar_width(value):
    return max(SIDEBAR_MIN, min(SIDEBAR_MAX, value)) if type(value) is int else SIDEBAR_DEFAULT

def account_matches(account, query):
    hay = ' '.join((account['label'], account.get('email',''), account['kind'])).casefold()
    return all(word in hay for word in query.casefold().split())

def startup_account(accounts, last):
    return last if any(a['id']==last for a in accounts) else accounts[0]['id'] if accounts else None

def summary_text(counts, stale_counts=()):
    known = [n for n in counts if type(n) is int and n >= 0]
    stale = [n for n in stale_counts if type(n) is int and n >= 0]
    total = len(counts)+len(stale_counts)
    label = f'{total} account' + ('s' if total != 1 else '')
    if total and not (known or stale): return label + ' · unread pending'
    partial = len(known) != total
    return label + f' · {sum(known)+sum(stale):,} unread' + ('*' if partial else '')

COLORS = ['#3478f6','#159c89','#865ad5','#b66b30','#c04b76','#536981']

def atomic_json(path, data):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)

def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def clean_account(a):
    ident = str(uuid.UUID(a['id']))
    label = str(a['label']).strip()[:80]
    email = str(a.get('email','')).strip()[:254]
    kind = a['kind']; color = a.get('color', COLORS[0])
    if not label or kind not in URLS or color not in COLORS: raise ValueError('Invalid account details.')
    if email and ('@' not in email or any(c.isspace() for c in email)): raise ValueError('Enter a valid email address or leave it blank.')
    return dict(id=ident, label=label, email=email, kind=kind, color=color)

def new_account(label, email, kind, color):
    return clean_account(dict(id=str(uuid.uuid4()),label=label,email=email,kind=kind,color=color))

class Workspace:
    def __init__(self, path=WORKSPACE):
        self.path=Path(path); self.data={'accounts':[], 'dark':True,'tray':False,'startup':False,'auto_manager':False,'block_ads':True,'last':None,'sidebar_width':SIDEBAR_DEFAULT,'sidebar_collapsed':False,'preload_mailboxes':True}; self.warning=''
        try:
            d=read_json(self.path); accounts=[clean_account(a) for a in d.get('accounts',[])]; ids=[a['id'] for a in accounts]
            if len(set(ids))!=len(ids): raise ValueError('Duplicate account IDs.')
            self.data.update(accounts=accounts,last=d.get('last') if d.get('last') in ids else None)
            for k in ('dark','tray','startup','auto_manager','block_ads','sidebar_collapsed','preload_mailboxes'): self.data[k]=d.get(k,self.data[k]) is True
            self.data['sidebar_width']=sidebar_width(d.get('sidebar_width'))
        except FileNotFoundError: pass
        except (OSError,ValueError,KeyError,TypeError,AttributeError) as e:
            self.warning=f'Workspace could not be read: {e}. Original settings preserved; close app and repair or rename the file.'
    @property
    def accounts(self): return self.data['accounts']
    def save(self):
        if self.warning: raise RuntimeError(self.warning)
        atomic_json(self.path,self.data)
    def add(self,a):
        a=clean_account(a)
        if any(x['id']==a['id'] for x in self.accounts):raise ValueError('Duplicate account ID.')
        self.accounts.append(a); self.save()
    def edit(self,a):
        a=clean_account(a); i=self.index(a['id']); self.accounts[i]=a; self.save()
    def index(self,ident): return next(i for i,a in enumerate(self.accounts) if a['id']==ident)
    def remove(self,ident):
        self.accounts.pop(self.index(ident))
        if self.data['last']==ident: self.data['last']=None
        self.save()
    def reorder(self,ids):
        lookup={a['id']:a for a in self.accounts}
        if len(ids)!=len(lookup) or set(ids)!=set(lookup): raise ValueError('Invalid account order.')
        self.data['accounts']=[lookup[i] for i in ids]; self.save()

def profile_path(ident): return PROFILES / str(uuid.UUID(ident))

def outlook_url(kind, section='mail'):
    if section not in ('mail','calendar','people'): raise ValueError('Unknown Outlook section.')
    return URLS[kind] + '/' + section + '/0/'

def bridge_snapshot(accounts, service, counts, interval):
    """Ambiguous Graph usernames must never produce a misleading badge."""
    rows={}; dup=set()
    for a in accounts:
        email=service.label(a).strip().casefold(); count=counts.get(service.key(a))
        if email in rows: dup.add(email)
        rows[email]=count if type(count) is int and count>=0 else None
    for email in dup: rows[email]=None
    return {'time':time.time(),'ttl':max(300,min(7500,2*int(interval)+120)),'counts':rows}

def read_badges(path, now=None):
    try:
        d=read_json(path); age=(time.time() if now is None else now)-float(d['time'])
        if not 0<=age<=min(7500,float(d['ttl'])): return {}
        return {k:v for k,v in d['counts'].items() if isinstance(k,str) and type(v) is int and v>=0}
    except (OSError,ValueError,TypeError,KeyError,AttributeError): return {}

def badge_text(email, counts):
    n=counts.get(email.strip().casefold()) if email else None
    return '?' if n is None else '999+' if n>999 else str(n)

def launch_args(script, *args):
    if getattr(sys,'frozen',False): return [sys.executable,*args]
    return [sys.executable,str(Path(__file__).with_name(script).resolve()),*args]

def startup(enabled):
    if sys.platform!='win32': raise RuntimeError('Windows only.')
    import winreg
    args=launch_args('shell.py','--startup')
    if not getattr(sys,'frozen',False): args[0]=str(Path(sys.executable).with_name('pythonw.exe'))
    command=subprocess.list2cmdline(args)
    if enabled and len(command)>260: raise ValueError('Install in a shorter path for Windows startup.')
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Run') as key:
        if enabled: winreg.SetValueEx(key,'OutlookHub3',0,winreg.REG_SZ,command)
        else:
            try: winreg.DeleteValue(key,'OutlookHub3')
            except FileNotFoundError: pass


def preload_targets(accounts, initial, limit=None):
    """All startup views in saved order, optionally bounded by a caller."""
    targets = [a['id'] for a in accounts if a['id'] != initial]
    return targets if limit is None else targets[:max(0,limit-1)]
