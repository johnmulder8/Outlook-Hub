"""Outlook Hub 2.0. Start here."""
import json, sys, time, queue, threading, tempfile
from workspace import atomic_json, bridge_snapshot
from pathlib import Path
from datetime import datetime, timezone, timedelta
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from hub import Hub, ROOT, APP, valid_id, matches, sender, date_text, FOLDERS
from features import Live, DemoPlus, DEFAULT_RULES, category, local_summary, ai_summary, event_payload, contact_payload, bulk_apply, startup

CFG=ROOT/'preferences-v2.json'
BRIDGE=None
OFFLINE='--offline' in sys.argv
def preferences():
    try:return json.loads(CFG.read_text(encoding='utf-8'))
    except (OSError,ValueError):return {}

class Hub2(Hub):
    def __init__(self,root):
        self.cfg=preferences(); self.counts={}; self.seen={}; self.tray=None; self.tray_events=queue.Queue(); self.sync_errors=[];self.rules=self.cfg.get('rules',DEFAULT_RULES);self.last_sync=0
        self.auto=tk.BooleanVar(root,value=self.cfg.get('auto',True)); self.notify=tk.BooleanVar(root,value=self.cfg.get('notify',True));self.dark=tk.BooleanVar(root,value=self.cfg.get('dark',False));self.sort=tk.BooleanVar(root,value=self.cfg.get('sort',False));self.keep_tray=tk.BooleanVar(root,value=self.cfg.get('tray',False));self.autostart=tk.BooleanVar(root,value=self.cfg.get('startup',False));self.resume=tk.BooleanVar(root,value=self.cfg.get('resume',False));self.interval=tk.IntVar(root,value=self.cfg.get('interval',120));self.model=self.cfg.get('model','');self.full_text=''; self._syncing=False
        super().__init__(root);root.title('Outlook Hub 3.0 — Advanced mail manager');root.geometry('1450x850');root.protocol('WM_DELETE_WINDOW',self.close);self.theme();self.root.after(1000,self.tick)
        if self.resume.get() and not OFFLINE:root.after(1200,self.reconnect)
    def save(self):
        self.cfg.update(auto=self.auto.get(),notify=self.notify.get(),dark=self.dark.get(),sort=self.sort.get(),tray=self.keep_tray.get(),startup=self.autostart.get(),resume=self.resume.get(),interval=self.interval.get(),model=self.model,rules=self.rules)
        try:
            ROOT.mkdir(parents=True,exist_ok=True);temp=CFG.with_suffix('.tmp');temp.write_text(json.dumps(self.cfg,indent=2),encoding='utf-8');temp.replace(CFG)
        except OSError as e:self.status.set('Preferences could not be saved: '+str(e))
    def make_ui(self):
        super().make_ui();r=self.root
        menu=tk.Menu(r);r.configure(menu=menu)
        m=tk.Menu(menu,tearoff=False);menu.add_cascade(label='Mailbox',menu=m)
        m.add_command(label='Sync all accounts now',command=self.sync);m.add_command(label='Sync details',command=lambda:messagebox.showinfo(APP,'\n'.join(self.sync_errors) or 'No errors in the last sync.'));m.add_command(label='Calendar',command=lambda:self.records_window('Calendar'));m.add_command(label='Contacts',command=lambda:self.records_window('Contacts'));m.add_command(label='Simulate new demo email',command=self.simulate);m.add_command(label='Exit',command=self.exit)
        b=tk.Menu(menu,tearoff=False);menu.add_cascade(label='Bulk actions',menu=b);b.add_command(label='Select all visible',command=lambda:self.tree.selection_set(self.tree.get_children()))
        for label,op in [('Mark read','read'),('Mark unread','unread'),('Archive','archive'),('Move to Inbox','inbox'),('Move to Deleted Items','deleteditems')]:b.add_command(label=label,command=lambda op=op:self.bulk(op))
        v=tk.Menu(menu,tearoff=False);menu.add_cascade(label='Settings',menu=v)
        for label,var,fn in [('Automatic sync',self.auto,self.save),('New mail notifications',self.notify,self.save),('Dark mode',self.dark,self.theme),('Auto-sort by category',self.sort,self.sort_changed),('Minimize to tray on close',self.keep_tray,self.tray_changed),('Launch at Windows sign-in',self.autostart,self.startup_changed),('Reconnect cached accounts on launch',self.resume,self.save)]:v.add_checkbutton(label=label,variable=var,command=fn)
        v.add_command(label='Sync interval…',command=self.set_interval);v.add_command(label='Edit sorting keywords…',command=self.edit_rules);v.add_command(label='Configure local AI model…',command=self.set_model);v.add_command(label='Hide to system tray',command=self.hide)
        # Additional toolbar, with all features discoverable without menus.
        bar=ttk.Frame(r,padding=(12,5));bar.pack(fill='x',before=r.winfo_children()[1]);
        for label,fn in [('Sync all',self.sync),('Calendar',lambda:self.records_window('Calendar')),('Contacts',lambda:self.records_window('Contacts')),('Attachments',self.attachments),('Summarize',self.summarize),('Bulk archive',lambda:self.bulk('archive')),('Bulk trash',lambda:self.bulk('deleteditems')),('Dark / light',self.toggle_theme)]:ttk.Button(bar,text=label,command=fn).pack(side='left',padx=2)
        self.tree.configure(columns=('account','sender','subject','category','date'))
        self.tree.heading('category',text='Category');self.tree.column('category',width=100,minwidth=70,stretch=False)
        # Remove outdated manual-sync label.
        def walk(w):
            for c in w.winfo_children():
                if isinstance(c,ttk.Label) and c.cget('text')=='Mail is loaded on demand.':c.configure(text='Sync all accounts automatically')
                walk(c)
        walk(r)
    def start_demo(self):
        if self.busy:return
        self.service=DemoPlus(); self.demo=True;self.mode.set('DEMO • FICTIONAL MAIL');self.folder.set('Inbox');self.seen={};self.counts={};self.set_accounts(self.service.accounts());self.last_sync=0
    def connect(self):
        if OFFLINE:return messagebox.showinfo(APP,'Offline preview: real sign-in is disabled.')
        if self.busy:return
        old=self.cfg.get('client_id','')
        if not old:
            try:old=json.loads((ROOT/'settings.json').read_text()).get('client_id','')
            except (OSError,ValueError):pass
        value=simpledialog.askstring(APP,'Microsoft Entra client ID (see README).',initialvalue=old,parent=self.root)
        if value:self.connect_id(value)
    def reconnect(self):
        if OFFLINE:return
        if self.busy:self.root.after(1000,self.reconnect);return
        if self.cfg.get('client_id'):self.connect_id(self.cfg['client_id'])
    def connect_id(self,value):
        try:value=valid_id(value.strip())
        except ValueError as e:messagebox.showerror(APP,str(e));return
        def done(result):
            self.service,aa=result;self.demo=False;self.mode.set('MICROSOFT • LIVE MAIL');self.seen={};self.counts={};self.cfg['client_id']=value;self.save();self.set_accounts(aa);self.last_sync=0
        def work():g=Live(value);return g,g.accounts()
        self.run('Connecting…',work,done)
    def set_accounts(self,aa):
        if BRIDGE:
            try:BRIDGE.unlink(missing_ok=True)
            except OSError:pass
        self.accounts=aa;keys={self.service.key(a) for a in aa};self.counts={k:v for k,v in self.counts.items() if k in keys};self.seen={k:v for k,v in self.seen.items() if k in keys};self.update_counts(0);self.refresh();self.last_sync=0
    def update_counts(self,index=None):
        if BRIDGE and self.demo:
            try:BRIDGE.unlink(missing_ok=True)
            except OSError:pass
        sel=self.account_list.curselection();i=(sel[0] if sel else 0) if index is None else index
        self.account_list.delete(0,'end');known=[self.counts.get(self.service.key(a)) for a in self.accounts];total=str(sum(x for x in known if x is not None))+('+' if any(x is None for x in known) else '')
        self.account_list.insert('end',f'All accounts ({len(self.accounts)}) · {total} unread')
        for a,count in zip(self.accounts,known):self.account_list.insert('end',f'{self.service.label(a)} · {count if count is not None else "?"}')
        self.account_list.selection_set(min(i,len(self.accounts)))
    def render(self):
        selected_keys={(self.rows[x]['_key'],self.rows[x]['id']) for x in self.tree.selection() if x in self.rows}
        self.tree.delete(*self.tree.get_children());self.rows={};messages=self.messages[:]
        if self.sort.get():messages.sort(key=lambda m:category(m,self.rules))
        for i,m in enumerate(messages):
            if not matches(m,self.search.get(),self.unread.get()):continue
            iid=str(i);self.rows[iid]=m;a=sender(m);self.tree.insert('','end',iid=iid,values=(m['_account'],a.get('name') or a.get('address') or '',m.get('subject') or '(No subject)',category(m,self.rules),date_text(m.get('sentDateTime') if self.folder.get()=='Sent' else m.get('receivedDateTime'))),tags=('unread',) if not m.get('isRead') else ())
            if (m['_key'],m['id']) in selected_keys:self.tree.selection_add(iid)
        if not self.tree.selection():self.clear_preview()
    def select_message(self,event=None):
        if self.busy:return
        if len(self.tree.selection())!=1:
            self.clear_preview();self.subject.set(f'{len(self.tree.selection())} messages selected');return
        m=self.current_message()
        if m and self.selected and (m['_key'],m['id'])==(self.selected['_key'],self.selected['id']):self.selected=m;return
        super().select_message(event)
    def tick(self):
        try:
            while True:
                fn=self.tray_events.get_nowait();fn()
        except queue.Empty:pass
        if self.auto.get() and not self.busy and not self.root.grab_current() and time.monotonic()-self.last_sync>=self.interval.get():self.sync()
        self.root.after(1000,self.tick)
    def sync(self):
        if self.busy or not self.service:return
        service=self.service;aa=self.accounts[:];seen={k:(set(ids),ts) for k,(ids,ts) in self.seen.items()};current_counts=self.counts.copy();chosen={service.key(a) for a in self.chosen()};folder=self.folder.get();signature=(folder,tuple(service.key(a) for a in self.chosen()));self.last_sync=time.monotonic()
        def work():
            results={};errors=[];new=0;next_seen=seen.copy();counts=current_counts.copy();display=[]
            for a in aa:
                k=service.key(a);label=service.label(a)
                try:
                    rows,nxt=service.page(a,'Inbox');results[k]=(rows,nxt);ids={m['id'] for m in rows};latest=max((m.get('receivedDateTime') or '' for m in rows),default='');prev=seen.get(k)
                    if prev:new+=sum(m['id'] not in prev[0] and (m.get('receivedDateTime') or '')>prev[1] for m in rows)
                    next_seen[k]=(ids,max(latest,prev[1] if prev else ''))
                except Exception as e:errors.append(label+' inbox: '+str(e))
                try:counts[k]=service.unread_count(a)
                except Exception as e:counts.pop(k,None);errors.append(label+' unread: '+str(e))
                if k in chosen:
                    try:
                        batch,nxt=results[k] if folder=='Inbox' else service.page(a,folder)
                        display.append((a,k,batch,nxt))
                    except Exception as e:
                        if folder!='Inbox':errors.append(label+' '+folder+': '+str(e))
            return counts,next_seen,new,errors,display
        def done(result):
            self.counts,self.seen,new,errors,display=result;self.sync_errors=errors;self.update_counts()
            if BRIDGE and not self.demo:
                try:atomic_json(BRIDGE,bridge_snapshot(self.accounts,self.service,self.counts,self.interval.get()))
                except OSError:pass
            now=(self.folder.get(),tuple(service.key(a) for a in self.chosen()))
            if now==signature:
                # Refresh latest page and retain the previous page only for failed mailboxes.
                prior=self.messages if getattr(self,'signature',None)==signature else [];merged={(m['_key'],m['id']):m for m in prior};pages=self.pages.copy() if prior else {}
                for a,k,batch,nxt in display:
                    old=[m for m in prior if m['_key']==k];old.sort(key=lambda m:m.get('sentDateTime') or m.get('receivedDateTime') or '',reverse=True)
                    # Rebuild successful mailboxes to avoid stale older-page rows.
                    for m in old:merged.pop((k,m['id']),None)
                    for m in batch:m.update(_key=k,_account=service.label(a),_obj=a);merged[(k,m['id'])]=m
                    pages[k]=nxt
                self.messages=sorted(merged.values(),key=lambda m:m.get('sentDateTime') if folder=='Sent' and m.get('sentDateTime') else m.get('receivedDateTime') or '',reverse=True);self.pages=pages;self.signature=signature;self.render()
            else:self.refresh()
            self.status.set(f'Synced {datetime.now().strftime("%H:%M:%S")} · {new} new · {len(errors)} issues'+(' (Mailbox > Sync details)' if errors else ''))
            if new and self.notify.get():self.notification(new)
        self.run('Synchronizing every account…',work,done)
    def simulate(self):
        if not self.demo or self.busy:return
        self.service.new_mail();self.sync()
    def notification(self,new):
        try:
            from winotify import Notification
            if sys.platform!='win32':raise RuntimeError('Windows only')
            Notification(app_id='Outlook Hub',title='New demo mail' if self.demo else 'New Outlook mail',msg=f'{new} new message(s) across your accounts.').show()
        except Exception as e:self.status.set(self.status.get()+f' · Notification unavailable: {e}')
    def current_message(self):
        rows=self.selected_messages();return rows[0] if len(rows)==1 else None
    def mark(self):
        self.selected=self.current_message();super().mark()
    def move(self,dest):
        self.selected=self.current_message();super().move(dest)
    def compose(self,reply=False):
        if reply:self.selected=self.current_message()
        super().compose(reply)
    def open_web(self):
        self.selected=self.current_message();super().open_web()
    def selected_messages(self):
        sig=(self.folder.get(),tuple(self.service.key(a) for a in self.chosen()))
        if getattr(self,'signature',None)!=sig:return []
        return [self.rows[x] for x in self.tree.selection() if x in self.rows]
    def bulk(self,op):
        if self.busy:return
        rows=self.selected_messages()
        if not rows:return messagebox.showinfo(APP,'Select messages with Ctrl or Shift first.')
        if op=='deleteditems' and self.folder.get()=='Deleted':return messagebox.showinfo(APP,'Permanent deletion is not supported.')
        if not messagebox.askyesno(APP,f'Apply {op} to {len(rows)} selected message(s) in {len({m["_key"] for m in rows})} account(s)?\n'+('Demo only.' if self.demo else 'This changes your real mailbox.')):return
        def done(result):
            ok,errors=result;messagebox.showinfo(APP,f'{ok} succeeded; {len(errors)} failed.\n'+'\n'.join(errors[:10]));self.last_sync=0;self.refresh()
        self.run('Applying bulk action…',lambda:bulk_apply(self.service,rows,op),done)
    def attachments(self):
        m=self.current_message()
        if self.busy or not m:return
        service=self.service
        def done(rows):
            if not rows:return messagebox.showinfo(APP,'No listed attachments.')
            win=tk.Toplevel(self.root);win.title('Attachments');win.geometry('600x330');win.transient(self.root);win.grab_set();lb=tk.Listbox(win);lb.pack(fill='both',expand=True,padx=12,pady=12)
            for a in rows:lb.insert('end',f'{a.get("name","Attachment")} ({a.get("size",0):,} bytes)')
            def download():
                if self.busy or not lb.curselection():return
                a=rows[lb.curselection()[0]];name=(a.get('name') or 'attachment').replace('\\','/').split('/')[-1];path=filedialog.asksaveasfilename(parent=win,initialfile=name)
                if not path:return
                def work():
                    raw=service.attachment_bytes(m['_obj'],m,a)
                    if len(raw)>25*1024*1024:raise ValueError('Attachment exceeds 25 MB.')
                    Path(path).write_bytes(raw)
                self.run('Downloading file…',work,lambda _:messagebox.showinfo(APP,'File saved. Scan untrusted attachments before opening.',parent=win))
            ttk.Button(win,text='Save selected file…',command=download).pack(pady=8);win.protocol('WM_DELETE_WINDOW',lambda:None if self.busy else win.destroy())
        self.run('Listing attachments…',lambda:service.attachments(m['_obj'],m),done)
    def summarize(self):
        m=self.current_message()
        if self.busy or not m:return
        model=self.model;service=self.service
        if model and not messagebox.askyesno(APP,'Send this email text to Ollama on this computer?\nConfirm you have disabled Ollama Cloud and selected a downloaded local model. AI summaries can contain mistakes.'):return
        def work():
            full=service.read(m['_obj'],m);body=full.get('body',{});text=body.get('content','') if body.get('contentType','').lower()=='text' else m.get('bodyPreview','');return ai_summary(text,model) if model else local_summary(text)
        def done(txt):
            win=tk.Toplevel(self.root);win.title('Local AI summary' if model else 'Offline extract (not AI)');win.geometry('600x350');ttk.Label(win,text='Check against original email. '+('Local model: '+model if model else 'Configure Ollama in Settings for AI summaries.'),wraplength=550).pack(padx=10,pady=10);t=tk.Text(win,wrap='word');t.pack(fill='both',expand=True,padx=10,pady=10);t.insert('1.0',txt);t.configure(state='disabled')
        self.run('Summarizing…',work,done)
    def set_model(self):
        value=simpledialog.askstring(APP,'Ollama model name (downloaded locally, e.g. llama3.2).\nDisable Ollama Cloud first. Blank disables AI and uses offline excerpt.',initialvalue=self.model,parent=self.root)
        if value is not None:self.model=value.strip();self.save()
    def set_interval(self):
        value=simpledialog.askinteger(APP,'Sync interval in seconds (60–3600):',initialvalue=self.interval.get(),minvalue=60,maxvalue=3600,parent=self.root)
        if value:self.interval.set(value);self.save()
    def edit_rules(self):
        win=tk.Toplevel(self.root);win.title('Sorting rules — first match wins');win.geometry('590x430');ttk.Label(win,text='JSON: category names mapped to keyword lists. Categories are local; mail is not moved.',wraplength=550).pack(padx=12,pady=10);t=tk.Text(win);t.pack(fill='both',expand=True,padx=12);t.insert('1.0',json.dumps(self.rules,indent=2));
        def save():
            try:
                value=json.loads(t.get('1.0','end'));assert isinstance(value,dict) and all(isinstance(k,str) and k.strip() and isinstance(v,list) and all(isinstance(x,str) for x in v) for k,v in value.items());self.rules=value
            except (ValueError,AssertionError):return messagebox.showerror(APP,'Use a JSON object with string arrays.',parent=win)
            self.sort_changed();win.destroy()
        ttk.Button(win,text='Save rules',command=save).pack(pady=10)
    def sort_changed(self):self.save();self.render()
    def toggle_theme(self):self.dark.set(not self.dark.get());self.theme()
    def theme(self):
        dark=self.dark.get();bg,fg,field,selected=('#17212f','#e1e9f5','#233247','#38567b') if dark else ('#f0f4f8','#1f2937','#ffffff','#dbeafe');s=ttk.Style(self.root);s.configure('.',background=bg,foreground=fg,fieldbackground=field);s.configure('Treeview',background=field,fieldbackground=field,foreground=fg);s.configure('Treeview.Heading',background=bg,foreground=fg);s.configure('Accent.TButton',background='#1766c2',foreground='white');s.map('Treeview',background=[('selected',selected)],foreground=[('selected',fg)]);s.map('TButton',background=[('active',selected)]);self.root.configure(bg=bg)
        def walk(w):
            for c in w.winfo_children():
                if isinstance(c,tk.Frame) and c.cget('bg')!='#14283f':c.configure(bg=bg)
                elif isinstance(c,tk.Label) and c.cget('bg')!='#14283f':c.configure(bg=bg,fg=fg)
                elif isinstance(c,(tk.Listbox,tk.Text)):c.configure(bg=field,fg=fg,selectbackground=selected,selectforeground=fg)
                walk(c)
        walk(self.root);self.save()
    def ensure_tray(self):
        if self.tray:return True
        if sys.platform!='win32':return False
        try:
            import pystray
            from PIL import Image, ImageDraw
            im=Image.new('RGB',(64,64),'#1766c2');d=ImageDraw.Draw(im);d.rectangle((9,16,55,48),outline='white',width=4);d.line((10,17,32,34,54,17),fill='white',width=4)
            self.tray=pystray.Icon('OutlookHub',im,'Outlook Hub',menu=pystray.Menu(pystray.MenuItem('Open',lambda *_:self.tray_events.put(self.show),default=True),pystray.MenuItem('Sync now',lambda *_:self.tray_events.put(self.sync)),pystray.MenuItem('Exit',lambda *_:self.tray_events.put(self.exit))))
            threading.Thread(target=self.tray.run,daemon=True).start();return True
        except Exception as e:self.tray=None;messagebox.showerror(APP,'Tray unavailable: '+str(e));return False
    def tray_changed(self):
        if self.keep_tray.get() and not self.ensure_tray():self.keep_tray.set(False)
        self.save()
    def hide(self):
        if self.ensure_tray():self.root.withdraw()
        else:messagebox.showinfo(APP,'System tray is available on Windows with the required packages.')
    def show(self):self.root.deiconify();self.root.lift()
    def close(self):
        if self.keep_tray.get() and self.ensure_tray():self.root.withdraw()
        else:self.exit()
    def exit(self):
        if self.busy:return messagebox.showinfo(APP,'An operation is running. Try Exit after it finishes.')
        if self.tray:self.tray.stop()
        if BRIDGE:
            try:BRIDGE.unlink(missing_ok=True)
            except OSError:pass
        self.root.destroy()
    def startup_changed(self):
        if OFFLINE or BRIDGE:
            self.autostart.set(False);return messagebox.showinfo(APP,'Configure Windows startup in the Outlook Hub 3.0 workspace settings.')
        try:startup(self.autostart.get());self.save()
        except Exception as e:self.autostart.set(not self.autostart.get());messagebox.showerror(APP,str(e))
    def records_window(self,kind):
        if self.busy or not self.accounts:return
        service=self.service;aa=self.accounts[:];win=tk.Toplevel(self.root);win.title(kind+' — '+('next 30 days (UTC)' if kind=='Calendar' else 'default contacts folder'));win.geometry('820x500');win.transient(self.root);win.grab_set();bar=ttk.Frame(win,padding=10);bar.pack(fill='x');combo=ttk.Combobox(bar,values=[service.label(a) for a in aa],state='readonly');combo.current(0);combo.pack(side='left',fill='x',expand=True);lb=tk.Listbox(win);lb.pack(fill='both',expand=True,padx=10,pady=8);rows=[]
        def load():
            if self.busy:return
            a=aa[combo.current()];combo.configure(state='disabled')
            def work():
                try:return service.records(a,kind),None
                except Exception as e:return [],str(e)
            def done(result):
                data,error=result;combo.configure(state='readonly');rows[:]=data;lb.delete(0,'end')
                for x in rows:lb.insert('end',x.get('subject','')+' | '+x.get('start',{}).get('dateTime','')[:16] if kind=='Calendar' else x.get('displayName','')+' | '+', '.join(y.get('address','') for y in x.get('emailAddresses',[])))
                if error:messagebox.showerror(APP,error,parent=win)
            self.run('Loading '+kind+'…',work,done)
        def edit(existing):
            if self.busy:return
            idx=lb.curselection();x=rows[idx[0]] if existing and idx else None
            if existing and not x:return
            a=aa[combo.current()]
            if kind=='Calendar':
                if x and (x.get('isAllDay') or x.get('type') not in (None,'singleInstance') or x.get('attendees')):return messagebox.showinfo(APP,'Use Outlook to edit recurring, all-day or attendee meetings.',parent=win)
                now=datetime.now(timezone.utc)+timedelta(hours=1);defaults=[(x or {}).get('subject',''),(x or {}).get('start',{}).get('dateTime',now.strftime('%Y-%m-%dT%H:%M'))[:16].replace('T',' '),(x or {}).get('end',{}).get('dateTime',(now+timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M'))[:16].replace('T',' '),(x or {}).get('location',{}).get('displayName','')];fields=['Subject','Start UTC (YYYY-MM-DD HH:MM)','End UTC (YYYY-MM-DD HH:MM)','Location'];builder=event_payload
            else:
                if x and (len(x.get('emailAddresses',[]))>1 or len(x.get('businessPhones',[]))>1):return messagebox.showinfo(APP,'Use Outlook to edit contacts with multiple email addresses or business phones.',parent=win)
                defaults=[(x or {}).get('displayName',''),next(iter((x or {}).get('emailAddresses',[])),{}).get('address',''),next(iter((x or {}).get('businessPhones',[])),'')];fields=['Name','Email','Business phone'];builder=contact_payload
            vals=[]
            for field,default in zip(fields,defaults):
                value=simpledialog.askstring(APP,field,initialvalue=default,parent=win)
                if value is None:return
                vals.append(value)
            try:payload=builder(*vals)
            except ValueError as e:return messagebox.showerror(APP,str(e),parent=win)
            if not messagebox.askyesno(APP,'Save to '+service.label(a)+'?',parent=win):return
            self.run('Saving…',lambda:service.save_record(a,kind,payload,x['id'] if x else None),lambda _:load())
        def delete():
            if self.busy or not lb.curselection():return
            x=rows[lb.curselection()[0]];a=aa[combo.current()]
            if kind=='Calendar' and (x.get('attendees') or x.get('isAllDay') or x.get('type') not in (None,'singleInstance')):return messagebox.showinfo(APP,'Use Outlook to delete meetings or recurring/all-day events.',parent=win)
            if messagebox.askyesno(APP,'Delete selected record from '+service.label(a)+'?',parent=win):self.run('Deleting…',lambda:service.delete_record(a,kind,x['id']),lambda _:load())
        combo.bind('<<ComboboxSelected>>',lambda _:load());ttk.Button(bar,text='Refresh',command=load).pack(side='left');buttons=ttk.Frame(win);buttons.pack(fill='x',padx=10,pady=10)
        for label,fn in [('Add',lambda:edit(False)),('Edit',lambda:edit(True)),('Delete',delete)]:ttk.Button(buttons,text=label,command=fn).pack(side='left',padx=4)
        win.protocol('WM_DELETE_WINDOW',lambda:None if self.busy else win.destroy());load()

def main():
    global BRIDGE,CFG
    if '--bridge' in sys.argv:
        path=Path(sys.argv[sys.argv.index('--bridge')+1]).resolve()
        if path.parent==ROOT.resolve() and path.name.startswith('badges-') and path.suffix=='.json':BRIDGE=path
    if OFFLINE:
        with tempfile.TemporaryDirectory(prefix='outlookhub-manager-preview-') as tmp:
            CFG=Path(tmp)/'preferences.json';root=tk.Tk();app=Hub2(root);root.mainloop()
    else:
        root=tk.Tk();app=Hub2(root);root.mainloop()

if __name__=='__main__':main()
