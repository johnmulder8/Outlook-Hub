"""Persistent workspace metadata. No browser cookies, tokens or email content here."""
import json, os, time, uuid, sys, subprocess
from pathlib import Path

ROOT = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'OutlookHub'
WORKSPACE = ROOT / 'workspace-v3.json'
PROFILES = ROOT / 'web-profiles-v3'
URLS = {'Personal': 'https://outlook.live.com', 'Work / school': 'https://outlook.office.com'}
PROVIDERS = ('Outlook', 'Gmail')
UNGROUPED = 'ungrouped'
GMAIL_PROFILES = ROOT / 'gmail-profiles-v3'
SIDEBAR_MIN, SIDEBAR_MAX, SIDEBAR_DEFAULT = 215, 520, 265

def sidebar_width(value):
    return max(SIDEBAR_MIN, min(SIDEBAR_MAX, value)) if type(value) is int else SIDEBAR_DEFAULT

def account_matches(account, query):
    hay = ' '.join((account['label'], account.get('email',''), account['kind'], account.get('outlook_mode',''))).casefold()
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
    mode = a.get('outlook_mode', 'Personal')
    # Preserve the exact legacy Outlook endpoint, UUID and browser storage.
    if kind in URLS: mode, kind = kind, 'Outlook'
    if not label or kind not in PROVIDERS or color not in COLORS: raise ValueError('Invalid account details.')
    if kind == 'Outlook' and mode not in URLS: raise ValueError('Invalid Outlook sign-in route.')
    if email and ('@' not in email or any(c.isspace() for c in email)): raise ValueError('Enter a valid email address or leave it blank.')
    group = a.get('group', UNGROUPED)
    if group != UNGROUPED: group = str(uuid.UUID(group))
    result = dict(id=ident, label=label, email=email, kind=kind, color=color, group=group)
    if kind == 'Outlook': result['outlook_mode'] = mode
    return result

def new_account(label, email, kind, color, group=UNGROUPED, outlook_mode='Personal'):
    return clean_account(dict(id=str(uuid.uuid4()),label=label,email=email,kind=kind,color=color,group=group,outlook_mode=outlook_mode))

def clean_group(group):
    ident = str(uuid.UUID(group['id']))
    name = str(group['name']).strip()
    if not name or len(name)>60 or name.casefold()=='ungrouped': raise ValueError('Enter a unique group name (1–60 characters).')
    return dict(id=ident,name=name,collapsed=group.get('collapsed') is True)

def account_url(account, section='mail'):
    if account['kind']!='Outlook': raise ValueError('Not an Outlook account.')
    return outlook_url(account['outlook_mode'], section)

def gmail_profile_path(ident): return GMAIL_PROFILES / str(uuid.UUID(ident))

class Workspace:
    def __init__(self, path=WORKSPACE):
        self.path=Path(path); self.data={'accounts':[], 'groups':[], 'ungrouped_collapsed':False, 'dark':True,'tray':False,'startup':False,'auto_manager':False,'block_ads':True,'last':None,'sidebar_width':SIDEBAR_DEFAULT,'sidebar_collapsed':False,'preload_mailboxes':True}; self.warning=''
        try:
            d=read_json(self.path); accounts=[clean_account(a) for a in d.get('accounts',[])]; ids=[a['id'] for a in accounts]
            if len(set(ids))!=len(ids): raise ValueError('Duplicate account IDs.')
            groups=[clean_group(g) for g in d.get('groups',[])]; gids=[g['id'] for g in groups]
            if len(set(gids))!=len(gids) or len({g['name'].casefold() for g in groups})!=len(groups): raise ValueError('Duplicate groups.')
            if any(a['group'] not in [UNGROUPED,*gids] for a in accounts): raise ValueError('Account references a missing group.')
            self.data.update(accounts=accounts,groups=groups,ungrouped_collapsed=d.get('ungrouped_collapsed') is True,last=d.get('last') if d.get('last') in ids else None)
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
        a=clean_account(a); self.check_group(a['group'])
        if any(x['id']==a['id'] for x in self.accounts):raise ValueError('Duplicate account ID.')
        self.accounts.append(a); self.save()
    def edit(self,a):
        a=clean_account(a); self.check_group(a['group']); i=self.index(a['id'])
        if a['kind']!=self.accounts[i]['kind'] or a.get('outlook_mode')!=self.accounts[i].get('outlook_mode'): raise ValueError('Add a new account to change provider or Outlook sign-in route.')
        self.accounts[i]=a; self.save()
    def index(self,ident): return next(i for i,a in enumerate(self.accounts) if a['id']==ident)
    def remove(self,ident):
        self.accounts.pop(self.index(ident))
        if self.data['last']==ident: self.data['last']=None
        self.save()
    def reorder(self,ids):
        lookup={a['id']:a for a in self.accounts}
        if len(ids)!=len(lookup) or set(ids)!=set(lookup): raise ValueError('Invalid account order.')
        self.data['accounts']=[lookup[i] for i in ids]; self.save()

    @property
    def groups(self): return self.data['groups']
    def group_rows(self):
        return [dict(id=UNGROUPED,name='Ungrouped',collapsed=self.data['ungrouped_collapsed']),*self.groups]
    def check_group(self,ident):
        if ident!=UNGROUPED and not any(g['id']==ident for g in self.groups): raise ValueError('Unknown group.')
    def commit(self, **changes):
        previous=self.data.copy();self.data.update(changes)
        try:self.save()
        except Exception:self.data=previous;raise
    def add_group(self,name):
        g=clean_group(dict(id=str(uuid.uuid4()),name=name));self.unique_group(g)
        self.commit(groups=[*self.groups,g]);return g['id']
    def unique_group(self,g):
        if any(x['name'].casefold()==g['name'].casefold() and x['id']!=g['id'] for x in self.groups):raise ValueError('A group with that name already exists.')
    def rename_group(self,ident,name):
        self.check_group(ident)
        if ident==UNGROUPED:raise ValueError('Ungrouped cannot be renamed.')
        g=clean_group(dict(next(x for x in self.groups if x['id']==ident),name=name));self.unique_group(g)
        self.commit(groups=[g if x['id']==ident else x for x in self.groups])
    def delete_group(self,ident):
        self.check_group(ident)
        if ident==UNGROUPED:raise ValueError('Ungrouped cannot be deleted.')
        self.commit(groups=[g for g in self.groups if g['id']!=ident],accounts=[dict(a,group=UNGROUPED) if a['group']==ident else a for a in self.accounts])
    def move_group(self,ident,delta):
        self.check_group(ident)
        if ident==UNGROUPED or delta not in (-1,1):return
        groups=list(self.groups);i=next(i for i,g in enumerate(groups) if g['id']==ident);j=i+delta
        if 0<=j<len(groups):groups[i],groups[j]=groups[j],groups[i];self.commit(groups=groups)
    def toggle_group(self,ident):
        self.check_group(ident)
        if ident==UNGROUPED:self.commit(ungrouped_collapsed=not self.data['ungrouped_collapsed']);return
        self.commit(groups=[dict(g,collapsed=not g['collapsed']) if g['id']==ident else g for g in self.groups])
    def move_account(self,ident,group,target=None,after=False):
        self.check_group(group);a=self.accounts[self.index(ident)]
        if target==ident:return
        if target is not None and not any(x['id']==target and x['group']==group for x in self.accounts):raise ValueError('Invalid account drop target.')
        rows=[x for x in self.accounts if x['id']!=ident]
        if target is not None:i=next(i for i,x in enumerate(rows) if x['id']==target)+int(after)
        else:i=next((i+1 for i in range(len(rows)-1,-1,-1) if rows[i]['group']==group),len(rows))
        rows.insert(i,dict(a,group=group));self.commit(accounts=rows)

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
    targets = [a['id'] for a in accounts if a['id'] != initial and a.get('kind') != 'Gmail']
    return targets if limit is None else targets[:max(0,limit-1)]
