"""Outlook Hub — Windows desktop client. No credentials are collected by this app."""
import os, sys, json, queue, threading, uuid, webbrowser
from pathlib import Path
from urllib.parse import quote, urlparse
from datetime import datetime, timezone, timedelta
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

APP = 'Outlook Hub'
ROOT = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'OutlookHub'
SCOPES = ['User.Read', 'Mail.ReadWrite', 'Mail.Send', 'Calendars.ReadWrite', 'Contacts.ReadWrite']
GRAPH = 'https://graph.microsoft.com/v1.0'
FOLDERS = {'Inbox':'inbox', 'Sent':'sentitems', 'Archive':'archive', 'Deleted':'deleteditems'}

def valid_id(value):
    try: return str(uuid.UUID(value))
    except (ValueError, TypeError, AttributeError): raise ValueError('Enter the Application (client) ID, a UUID from Microsoft Entra.')

def msg_path(mid): return '/me/messages/' + quote(mid, safe='')
def sender(m):
    return (m.get('from') or {}).get('emailAddress', {})
def date_text(s):
    try: return datetime.fromisoformat(s.replace('Z','+00:00')).astimezone().strftime('%b %d, %H:%M')
    except (ValueError, AttributeError): return s or ''

def matches(m, term, unread):
    a = sender(m)
    hay = ' '.join(str(x or '') for x in (m.get('subject'), m.get('bodyPreview'), a.get('name'), a.get('address'), m.get('_account'))).lower()
    return (not unread or not m.get('isRead')) and all(w in hay for w in term.lower().split())

class Graph:
    def __init__(self, client_id):
        if sys.platform != 'win32': raise RuntimeError('Live sign-in is supported on Windows only; demo mode works elsewhere.')
        import msal, requests
        from msal_extensions import FilePersistenceWithDataProtection, PersistedTokenCache
        self.requests = requests
        ROOT.mkdir(parents=True, exist_ok=True)
        self.app = msal.PublicClientApplication(valid_id(client_id), authority='https://login.microsoftonline.com/common', token_cache=PersistedTokenCache(FilePersistenceWithDataProtection(str(ROOT / ('tokens-' + valid_id(client_id) + '.bin')))))
    def accounts(self):
        return sorted(self.app.get_accounts(), key=lambda a: a.get('username','').lower())
    def key(self,a): return a['home_account_id'] + '|' + a.get('realm','')
    def label(self,a): return a.get('username') or self.key(a)
    def add(self):
        r = self.app.acquire_token_interactive(scopes=SCOPES, prompt='select_account', timeout=300)
        if 'access_token' not in r: raise RuntimeError(r.get('error_description', r.get('error','Sign-in failed.')))
        return self.accounts()
    def remove(self,a): self.app.remove_account(a)
    def token(self,a):
        r = self.app.acquire_token_silent(SCOPES, account=a)
        if not r or 'access_token' not in r: raise RuntimeError('Sign-in required for ' + self.label(a) + '. Use Add / sign in and select that account.')
        return r['access_token']
    def call(self,a,method,path,**kwargs):
        url = path if path.startswith('https://') else GRAPH + path
        u = urlparse(url)
        if u.scheme != 'https' or u.netloc != 'graph.microsoft.com' or not u.path.startswith('/v1.0/'):
            raise ValueError('Unexpected Microsoft Graph URL.')
        headers = {'Authorization':'Bearer '+self.token(a), 'Prefer':'outlook.body-content-type="text", IdType="ImmutableId"'}
        r = self.requests.request(method,url,headers=headers,timeout=25,allow_redirects=False,**kwargs)
        if not 200 <= r.status_code < 300:
            try: detail = r.json().get('error',{}).get('message','')
            except ValueError: detail = ''
            if r.status_code == 429: detail = 'Microsoft rate limit reached. Try again later. ' + detail
            raise RuntimeError(f'Graph {r.status_code}: {detail or r.reason}')
        return r.json() if r.content else None
    def page(self,a,folder,next_url=None):
        if next_url: data = self.call(a,'GET',next_url)
        else: data = self.call(a,'GET','/me/mailFolders/'+FOLDERS[folder]+'/messages',params={'$top':50,'$orderby':('sentDateTime' if folder=='Sent' else 'receivedDateTime')+' desc','$select':'id,subject,from,toRecipients,receivedDateTime,sentDateTime,isRead,bodyPreview,hasAttachments,webLink'})
        return data.get('value',[]),data.get('@odata.nextLink')
    def read(self,a,m): return self.call(a,'GET',msg_path(m['id']),params={'$select':'id,body,subject,from,toRecipients,hasAttachments,webLink'})
    def mark(self,a,m,value): self.call(a,'PATCH',msg_path(m['id']),json={'isRead':value})
    def move(self,a,m,destination): self.call(a,'POST',msg_path(m['id'])+'/move',json={'destinationId':destination})
    def send(self,a,to,subject,body): self.call(a,'POST','/me/sendMail',json={'message':{'subject':subject,'body':{'contentType':'Text','content':body},'toRecipients':[{'emailAddress':{'address':x}} for x in to]},'saveToSentItems':True})
    def reply(self,a,m,body): self.call(a,'POST',msg_path(m['id'])+'/reply',json={'comment':body})

class Demo:
    def __init__(self):
        self.aa=[{'username':'personal@example.test','id':'personal'},{'username':'work@example.test','id':'work'},{'username':'projects@example.test','id':'projects'}]
        self.data={a['id']:[] for a in self.aa}
        samples=[('Alex Morgan','Weekend plans','Are you free this Saturday?'),('Jamie Lee','Project update','The new draft is ready for review.'),('Taylor Kim','Invoice reminder','Please review the invoice when you have a moment.'),('Sam Rivera','Meeting notes','Here are the key decisions from our meeting.'),('Morgan Chen','Welcome to Outlook Hub','This is a sample message. No real mail has been accessed.')]
        for i,a in enumerate(self.aa):
            for j,(name,subject,body) in enumerate(samples):
                self.data[a['id']].append({'id':f'{i}-{j}','subject':subject,'from':{'emailAddress':{'name':name,'address':name.split()[0].lower()+'@example.test'}},'receivedDateTime':(datetime.now(timezone.utc)-timedelta(hours=i+j*4)).isoformat(),'isRead':j%2==1,'bodyPreview':body,'body':{'contentType':'text','content':body+'\n\nThis is fictional demo mail.'},'_folder':'inbox','hasAttachments':False})
    def accounts(self): return self.aa[:]
    def key(self,a): return a['id']
    def label(self,a): return a['username']
    def add(self):
        a={'id':str(uuid.uuid4()),'username':f'account{len(self.aa)+1}@example.test'}; self.aa.append(a); self.data[a['id']]=[]; return self.accounts()
    def remove(self,a): self.aa.remove(a)
    def page(self,a,folder,next_url=None): return [dict(m) for m in self.data[a['id']] if m['_folder']==FOLDERS[folder]],None
    def read(self,a,m): return next(x for x in self.data[a['id']] if x['id']==m['id'])
    def mark(self,a,m,value): self.read(a,m)['isRead']=value
    def move(self,a,m,destination): self.read(a,m)['_folder']=destination
    def send(self,a,to,subject,body):
        self.data[a['id']].append({'id':str(uuid.uuid4()),'subject':subject,'from':{'emailAddress':{'name':a['username'],'address':a['username']}},'receivedDateTime':datetime.now(timezone.utc).isoformat(),'isRead':True,'bodyPreview':body,'body':{'contentType':'text','content':body},'_folder':'sentitems','hasAttachments':False})
    def reply(self,a,m,body): self.send(a,[sender(m).get('address','')],'Re: '+m.get('subject',''),body)

class Hub:
    def __init__(self,root):
        self.root=root; root.title(APP); root.geometry('1240x760'); root.minsize(950,590)
        self.service=None; self.demo=False; self.accounts=[]; self.messages=[]; self.pages={}; self.rows={}; self.busy=False; self.q=queue.Queue(); self.selected=None
        self.folder=tk.StringVar(value='Inbox'); self.search=tk.StringVar(); self.unread=tk.BooleanVar(); self.status=tk.StringVar(value='Choose Demo or Connect to get started.'); self.mode=tk.StringVar(value='NOT CONNECTED')
        self.make_ui(); root.after(80,self.poll)
        self.start_demo()
    def make_ui(self):
        r=self.root; r.configure(bg='#f0f4f8'); s=ttk.Style(r); s.theme_use('clam'); s.configure('.',font=('Segoe UI',10)); s.configure('TButton',padding=(10,7)); s.configure('Treeview',rowheight=32,background='#ffffff',fieldbackground='#ffffff',foreground='#1f2937'); s.configure('Treeview.Heading',font=('Segoe UI',10,'bold')); s.map('Treeview',background=[('selected','#dbeafe')],foreground=[('selected','#173b70')]); s.configure('Accent.TButton',background='#1766c2',foreground='white'); s.map('Accent.TButton',background=[('active','#12549f')]);
        top=tk.Frame(r,bg='#14283f',height=67); top.pack(fill='x'); top.pack_propagate(False)
        tk.Label(top,text='OUTLOOK  /  HUB',font=('Segoe UI',19,'bold'),fg='white',bg='#14283f').pack(side='left',padx=22)
        tk.Label(top,textvariable=self.mode,bg='#14283f',fg='#a7d6ff',font=('Segoe UI',10,'bold')).pack(side='left')
        ttk.Button(top,text='Connect Microsoft',command=self.connect).pack(side='right',padx=12,pady=12); ttk.Button(top,text='Demo',command=self.start_demo).pack(side='right',pady=12)
        main=ttk.Panedwindow(r,orient='horizontal'); main.pack(fill='both',expand=True,padx=12,pady=12)
        side=tk.Frame(main,bg='#e4ecf5',width=245); main.add(side,weight=0)
        tk.Label(side,text='MAILBOXES',font=('Segoe UI',10,'bold'),bg='#e4ecf5',fg='#4b617a').pack(anchor='w',padx=14,pady=(16,7))
        self.account_list=tk.Listbox(side,font=('Segoe UI',10),bg='#e4ecf5',fg='#18324e',selectbackground='#c2dbf7',selectforeground='#173b70',relief='flat',highlightthickness=0,exportselection=False,height=12); self.account_list.pack(fill='both',expand=True,padx=8); self.account_list.bind('<<ListboxSelect>>',lambda e:self.refresh())
        ttk.Button(side,text='+ Add / sign in',command=self.add_account).pack(fill='x',padx=12,pady=4); ttk.Button(side,text='Remove account',command=self.remove_account).pack(fill='x',padx=12,pady=4)
        tk.Label(side,text='FOLDERS',font=('Segoe UI',10,'bold'),bg='#e4ecf5',fg='#4b617a').pack(anchor='w',padx=14,pady=(20,4))
        for name in FOLDERS: ttk.Radiobutton(side,text=name,variable=self.folder,value=name,command=self.refresh).pack(anchor='w',padx=15,pady=4)
        ttk.Label(side,text='Mail is loaded on demand.').pack(anchor='w',padx=12,pady=15)
        middle=ttk.Frame(main); main.add(middle,weight=3)
        tools=ttk.Frame(middle); tools.pack(fill='x',pady=(0,8)); ttk.Button(tools,text='+ Compose',style='Accent.TButton',command=self.compose).pack(side='left'); ttk.Button(tools,text='Refresh',command=self.refresh).pack(side='left',padx=5); ttk.Button(tools,text='Load more',command=lambda:self.refresh(True)).pack(side='left')
        searchbar=ttk.Frame(middle); searchbar.pack(fill='x',pady=(0,8)); ttk.Label(searchbar,text='Search loaded mail').pack(side='left',padx=(0,8)); ttk.Entry(searchbar,textvariable=self.search).pack(side='left',fill='x',expand=True); ttk.Checkbutton(searchbar,text='Unread only',variable=self.unread,command=self.render).pack(side='left',padx=8); self.search.trace_add('write',lambda *_:self.render())
        frame=ttk.Frame(middle); frame.pack(fill='both',expand=True)
        self.tree=ttk.Treeview(frame,columns=('account','sender','subject','date'),show='headings',selectmode='extended'); scroll=ttk.Scrollbar(frame,orient='vertical',command=self.tree.yview); self.tree.configure(yscrollcommand=scroll.set); scroll.pack(side='right',fill='y'); self.tree.pack(fill='both',expand=True)
        for col,label,w in [('account','Account',145),('sender','From',125),('subject','Subject',215),('date','Date',110)]: self.tree.heading(col,text=label); self.tree.column(col,width=w,minwidth=70,stretch=col=='subject')
        self.tree.tag_configure('unread',font=('Segoe UI',10,'bold')); self.tree.bind('<<TreeviewSelect>>',self.select_message)
        right=ttk.Frame(main); main.add(right,weight=2)
        self.subject=tk.StringVar(value='Select a message'); self.meta=tk.StringVar(value=''); ttk.Label(right,textvariable=self.subject,font=('Segoe UI',15,'bold'),wraplength=310).pack(fill='x',pady=(5,8)); ttk.Label(right,textvariable=self.meta,wraplength=310,foreground='#53657a').pack(fill='x',pady=(0,10))
        buttons=ttk.Frame(right); buttons.pack(fill='x',pady=(0,6)); ttk.Button(buttons,text='Reply',command=lambda:self.compose(True)).pack(side='left'); ttk.Button(buttons,text='Read / unread',command=self.mark).pack(side='left',padx=4)
        buttons2=ttk.Frame(right); buttons2.pack(fill='x',pady=(0,8)); ttk.Button(buttons2,text='Archive',command=lambda:self.move('archive')).pack(side='left'); ttk.Button(buttons2,text='Trash',command=lambda:self.move('deleteditems')).pack(side='left',padx=4); ttk.Button(buttons2,text='Open in Outlook',command=self.open_web).pack(side='left')
        bf=ttk.Frame(right); bf.pack(fill='both',expand=True); self.body=tk.Text(bf,wrap='word',font=('Segoe UI',11),padx=12,pady=12,relief='flat',bg='white',state='disabled'); bs=ttk.Scrollbar(bf,command=self.body.yview); self.body.configure(yscrollcommand=bs.set); bs.pack(side='right',fill='y'); self.body.pack(fill='both',expand=True)
        ttk.Label(r,textvariable=self.status,anchor='w',padding=(14,8)).pack(fill='x',side='bottom')
    def run(self,label,work,done):
        if self.busy: return False
        self.busy=True; self.status.set(label)
        def task():
            try: self.q.put((True,work(),done))
            except Exception as e: self.q.put((False,str(e),None))
        threading.Thread(target=task,daemon=True).start(); return True
    def poll(self):
        try:
            while True:
                ok,result,done=self.q.get_nowait(); self.busy=False
                if ok:
                    try: done(result)
                    except Exception as e: self.status.set('Error: '+str(e)); messagebox.showerror(APP,str(e))
                else: self.status.set('Error: '+result); messagebox.showerror(APP,result)
        except queue.Empty: pass
        self.root.after(80,self.poll)
    def start_demo(self):
        if self.busy:return
        self.service=Demo(); self.demo=True; self.mode.set('DEMO • FICTIONAL MAIL'); self.folder.set('Inbox'); self.set_accounts(self.service.accounts())
    def connect(self):
        if self.busy:return
        cfg=ROOT/'settings.json'; old=''
        try: old=json.loads(cfg.read_text()).get('client_id','')
        except (OSError,ValueError): pass
        value=simpledialog.askstring(APP,'Enter your Microsoft Entra Application (client) ID.\nSee README for the one-time registration steps.',initialvalue=old,parent=self.root)
        if not value:return
        try: value=valid_id(value.strip())
        except ValueError as e: messagebox.showerror(APP,str(e));return
        def work():
            g=Graph(value); aa=g.accounts(); ROOT.mkdir(parents=True,exist_ok=True); cfg.write_text(json.dumps({'client_id':value})); return g,aa
        def done(result):
            self.service,aa=result; self.demo=False; self.mode.set('MICROSOFT • LIVE MAIL'); self.set_accounts(aa)
        self.run('Connecting to Microsoft…',work,done)
    def set_accounts(self,aa):
        self.accounts=aa; self.account_list.delete(0,'end'); self.account_list.insert('end','All accounts  ('+str(len(aa))+')')
        for a in aa:self.account_list.insert('end',self.service.label(a))
        self.account_list.selection_set(0); self.refresh()
    def chosen(self):
        sel=self.account_list.curselection(); i=sel[0] if sel else 0
        return self.accounts if i==0 else self.accounts[i-1:i]
    def add_account(self):
        if self.service and not self.busy:self.run('Opening sign-in…' if not self.demo else 'Adding demo account…',self.service.add,self.set_accounts)
    def remove_account(self):
        if self.busy:return
        sel=self.account_list.curselection()
        if not sel or sel[0]==0:messagebox.showinfo(APP,'Select an individual account first.');return
        a=self.accounts[sel[0]-1]; label=self.service.label(a)
        if messagebox.askyesno(APP,f'Remove {label} from this app? This does not delete the mailbox.'):
            def work():self.service.remove(a);return self.service.accounts()
            self.run('Removing account…',work,self.set_accounts)
    def clear_preview(self): self.selected=None; self.subject.set('Select a message'); self.meta.set(''); self.show_body('')
    def show_body(self,txt): self.body.configure(state='normal'); self.body.delete('1.0','end'); self.body.insert('1.0',txt); self.body.configure(state='disabled')
    def refresh(self,more=False):
        if self.busy or not self.service:return
        aa=self.chosen()[:]; folder=self.folder.get(); signature=(folder,tuple(self.service.key(a) for a in aa)); previous=getattr(self,'signature',None)
        more=more and signature==previous
        base=self.messages[:] if more else []; oldpages=self.pages.copy() if more else {}; self.clear_preview()
        if not more:self.messages=[];self.render()
        def work():
            rows=base[:]; pages=oldpages.copy(); errors=[]
            for a in aa:
                k=self.service.key(a)
                if more and not pages.get(k):continue
                try:
                    batch,nxt=self.service.page(a,folder,pages.get(k) if more else None); pages[k]=nxt
                    for m in batch:m['_key']=k;m['_account']=self.service.label(a);m['_obj']=a;rows.append(m)
                except Exception as e:errors.append(self.service.label(a)+': '+str(e))
            unique={(m['_key'],m['id']):m for m in rows}; sortfield='sentDateTime' if folder=='Sent' else 'receivedDateTime'; return sorted(unique.values(),key=lambda m:m.get(sortfield) or m.get('receivedDateTime') or '',reverse=True),pages,errors
        def done(result):
            self.messages,self.pages,errors=result;self.signature=signature;self.render(); count=len(self.messages);self.status.set(f'{count} loaded • {sum(not m.get("isRead") for m in self.messages)} unread in loaded mail'+(' • More available' if any(self.pages.values()) else '')+(' • Some accounts failed; see details' if errors else ''))
            if errors:messagebox.showwarning(APP,'Some mailboxes could not be loaded:\n\n'+'\n\n'.join(errors))
            current=(self.folder.get(),tuple(self.service.key(a) for a in self.chosen()))
            if current!=signature:self.refresh()
        self.run('Loading mail…',work,done)
    def render(self):
        self.tree.delete(*self.tree.get_children());self.rows={}
        for i,m in enumerate(self.messages):
            if not matches(m,self.search.get(),self.unread.get()):continue
            iid=str(i); self.rows[iid]=m; a=sender(m); self.tree.insert('','end',iid=iid,values=(m['_account'],a.get('name') or a.get('address') or '',m.get('subject') or '(No subject)',date_text((m.get('sentDateTime') or m.get('receivedDateTime')) if self.folder.get()=='Sent' else m.get('receivedDateTime'))),tags=('unread',) if not m.get('isRead') else ())
        self.clear_preview()
    def select_message(self,event=None):
        selected=self.tree.selection()
        if not selected:return
        m=self.rows.get(selected[0]);self.selected=m
        if not m:return
        self.subject.set(m.get('subject') or '(No subject)');self.meta.set('From: '+sender(m).get('address','')+'\nAccount: '+m['_account']);self.show_body(m.get('bodyPreview','')+'\n\n(Loading full message…)')
        def done(full):
            if self.selected is m:
                body=full.get('body') or {}; content=body.get('content','')
                if body.get('contentType','').lower()=='html': content=m.get('bodyPreview','')+'\n\nHTML message: use Open in Outlook for full formatting.'
                self.show_body(content+('\n\n[Attachments: use the Attachments button]' if full.get('hasAttachments') else ''))
            self.status.set('Message loaded.')
            current=self.tree.selection()
            if current and self.rows.get(current[0]) is not m:self.select_message()
            elif getattr(self,'signature',None)!=(self.folder.get(),tuple(self.service.key(a) for a in self.chosen())):self.refresh()
        if not self.run('Reading message…',lambda:self.service.read(m['_obj'],m),done):self.show_body(m.get('bodyPreview','')+'\n\n(Busy — select again to load full message.)')
    def mark(self):
        m=self.selected
        if not m or self.busy:return
        val=not m.get('isRead');self.run('Updating message…',lambda:self.service.mark(m['_obj'],m,val),lambda _:self.refresh())
    def move(self,dest):
        m=self.selected
        if not m or self.busy:return
        if dest=='deleteditems' and self.folder.get()=='Deleted':messagebox.showinfo(APP,'This app does not permanently delete messages.');return
        if dest=='deleteditems' and not messagebox.askyesno(APP,'Move this message to Deleted Items?\n'+m.get('subject','')+'\n'+m['_account']):return
        self.run('Moving message…',lambda:self.service.move(m['_obj'],m,dest),lambda _:self.refresh())
    def open_web(self):
        m=self.selected
        if not m:return
        url=m.get('webLink',''); u=urlparse(url)
        if u.scheme=='https' and u.hostname in ('outlook.live.com','outlook.office.com','outlook.office365.com','outlook.cloud.microsoft'):webbrowser.open(url)
        else:messagebox.showinfo(APP,'No supported Outlook web link for this message (demo mail has none).')
    def compose(self,reply=False):
        if self.busy or not self.accounts:return
        m=self.selected if reply else None
        if reply and not m:return
        win=tk.Toplevel(self.root);win.title('Reply' if reply else 'New message');win.geometry('600x490');win.transient(self.root);win.grab_set()
        frm=ttk.Frame(win,padding=16);frm.pack(fill='both',expand=True);labels=[self.service.label(a) for a in self.accounts]; selected=self.chosen(); default=self.accounts.index(m['_obj']) if m else (self.accounts.index(selected[0]) if len(selected)==1 else 0)
        ttk.Label(frm,text='Send from').pack(anchor='w'); combo=ttk.Combobox(frm,values=labels,state='disabled' if reply else 'readonly');combo.current(default);combo.pack(fill='x',pady=(2,9));to=tk.StringVar(value='Original reply recipient (determined by Outlook)' if m else '');sub=tk.StringVar(value='Re: '+m.get('subject','') if m else '')
        for name,var in [('To (comma-separated)',to),('Subject',sub)]:ttk.Label(frm,text=name).pack(anchor='w');ttk.Entry(frm,textvariable=var,state='readonly' if reply else 'normal').pack(fill='x',pady=(2,9))
        body=tk.Text(frm,wrap='word',font=('Segoe UI',11),height=10);body.pack(fill='both',expand=True)
        def send():
            if self.busy:return
            idx=combo.current();a=self.accounts[idx]; recipients=[x.strip() for x in to.get().replace(';',',').split(',') if x.strip()];content=body.get('1.0','end-1c');subject=sub.get()
            if (not reply and (not recipients or any('@' not in x or ' ' in x for x in recipients))) or not content.strip():messagebox.showwarning(APP,'Enter valid recipients and message text.',parent=win);return
            if not messagebox.askyesno(APP,('Simulate sending' if self.demo else 'Send real email')+' from '+self.service.label(a)+'?\nTo: '+to.get(),parent=win):return
            sendbtn.configure(state='disabled')
            def work():
                try:
                    if reply:self.service.reply(a,m,content)
                    else:self.service.send(a,recipients,subject,content)
                    return None
                except Exception as e:return str(e)
            def done(err):
                if err:sendbtn.configure(state='normal');self.status.set('Send failed.');messagebox.showerror(APP,err,parent=win)
                else:win.destroy();self.status.set('Demo message saved.' if self.demo else 'Microsoft accepted the send request.');messagebox.showinfo(APP,'Demo only — no email sent.' if self.demo else 'Microsoft accepted the message for sending.')
            self.run('Sending…',work,done)
        sendbtn=ttk.Button(frm,text='Send demo' if self.demo else 'Send',style='Accent.TButton',command=send);sendbtn.pack(anchor='e',pady=(10,0));win.protocol('WM_DELETE_WINDOW',lambda:None if self.busy else win.destroy())

if __name__=='__main__':
    root=tk.Tk(); Hub(root); root.mainloop()
