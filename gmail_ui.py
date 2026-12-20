"""Native Gmail mailbox widgets. All HTTP and OAuth work runs off the Qt thread."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import threading,time
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QTextCharFormat,QFont
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QLineEdit,QComboBox,
    QListWidget,QListWidgetItem,QSplitter,QPlainTextEdit,QTextEdit,QDialog,QFormLayout,QDialogButtonBox,QMessageBox,QFileDialog)
from gmail_api import GmailClient,ProtectedStore,GmailError,NeedsAuth,POLL_SECONDS

class GmailJobs:
    def __init__(self,window):
        self.window=window;self.store=ProtectedStore();self.cancel=threading.Event();self.pool=ThreadPoolExecutor(max_workers=4);self.jobs={};self.auth_cancel={};self.paused=set();self.due={};self.samples={};self.reports={}
        self.timer=QTimer(window);self.timer.timeout.connect(self.drain);self.timer.start(150)
    def busy(self,ident):return ident in self.jobs
    def submit(self,account,fn,done=None,kind='action'):
        ident=account['id']
        if self.cancel.is_set() or self.busy(ident):return False
        event=threading.Event() if kind=='auth' else self.cancel
        if kind=='auth':self.auth_cancel[ident]=event
        client=GmailClient(account,self.store,event);self.jobs[ident]=(self.pool.submit(fn,client),done,kind);return True
    def cancel_auth(self,ident):
        event=self.auth_cancel.get(ident)
        if event:event.set()
    def authorizing(self,ident):return ident in self.auth_cancel
    def import_client(self,parent):
        if self.jobs:QMessageBox.information(parent,'Gmail','Wait for current Gmail operations to finish, then try again.');return False
        path,_=QFileDialog.getOpenFileName(parent,'Import Google Desktop OAuth client JSON','','JSON files (*.json)')
        if not path:return False
        try:self.store.import_client(path)
        except (OSError,GmailError,ImportError):QMessageBox.warning(parent,'Gmail','Could not import this Desktop OAuth client or protect it with Windows encryption.');return False
        self.samples.clear();self.reports.clear();self.due.clear();
        for panel in self.window.gmail_panels.values():panel.clear();panel.loaded=False;panel.update_controls()
        self.window.render_badges();return True
    def poll(self,accounts):
        now=time.monotonic()
        for a in accounts:
            ident=a['id']
            if a['kind']!='Gmail' or self.busy(ident) or ident in self.paused:continue
            if not self.store.exists(ident):self.samples.pop(ident,None);self.reports[ident]='not connected';continue
            if not self.store.exists():self.samples.pop(ident,None);self.reports[ident]='authorization required';continue
            if now<self.due.get(ident,0) or len(self.jobs)>=4:continue
            if self.reports.get(ident)=='authorization required':continue
            if self.submit(a,lambda c:c.count(),kind='count'):
                self.due[ident]=now+POLL_SECONDS
                panel=self.window.gmail_panels.get(ident)
                if panel:panel.update_controls()
    def drain(self):
        for ident,(future,done,kind) in list(self.jobs.items()):
            if not future.done():continue
            self.jobs.pop(ident,None)
            self.auth_cancel.pop(ident,None)
            if self.cancel.is_set():continue
            try:result=future.result();error=None
            except NeedsAuth as e:result=None;error=str(e);self.samples.pop(ident,None);self.reports[ident]='authorization required'
            except GmailError as e:result=None;error=str(e)
            except Exception:result=None;error='Gmail operation failed. Check configuration and retry.'
            if kind=='count':
                if error is None:self.samples[ident]=(result,time.monotonic());self.reports[ident]='ok'
                elif self.reports.get(ident)!='authorization required':self.reports[ident]='sync failed'
            elif error is None:self.due[ident]=0
            if done:done(result,error)
            panel=self.window.gmail_panels.get(ident)
            if panel:
                if kind!='auth' or not error:panel.update_controls()
                if kind=='count' and error is None and self.window.current==ident and not self.busy(ident) and (not panel.loaded or (panel.message is None and panel.page is None and not panel.search.text().strip())):panel.reload()
                elif kind=='count' and error:panel.notice.setText(error)
            self.window.render_badges()
    def disconnect(self,ident):
        if self.busy(ident):raise GmailError('Wait for the current Gmail operation to finish.')
        self.store.remove(ident);self.samples.pop(ident,None);self.reports[ident]='not connected';self.due.pop(ident,None);self.window.render_badges()
    def close(self):
        self.cancel.set()
        for event in self.auth_cancel.values():event.set()
        self.timer.stop();self.pool.shutdown(wait=False,cancel_futures=True)

class SendDialog(QDialog):
    def __init__(self,parent):super().__init__(parent);self.sending=False
    def reject(self):
        if not self.sending:super().reject()
    def closeEvent(self,event):
        if self.sending:event.ignore()
        else:super().closeEvent(event)

class GmailPanel(QWidget):
    def __init__(self,window,account,jobs):
        super().__init__(window);self.window=window;self.account=dict(account);self.jobs=jobs;self.ident=account['id'];self.page=None;self.next_page=None;self.message_id=None;self.message=None;self.loaded=False;self.rows=[]
        layout=QVBoxLayout(self);layout.setContentsMargins(20,16,20,16);layout.setSpacing(12)
        top=QHBoxLayout();title=QLabel('Gmail mailbox');title.setObjectName('heading');top.addWidget(title,1)
        self.identity=QLabel();self.identity.setTextFormat(Qt.TextFormat.PlainText);top.addWidget(self.identity)
        self.connect_btn=QPushButton('Sign in with Google');self.connect_btn.setObjectName('accent');self.connect_btn.clicked.connect(self.connect_google);top.addWidget(self.connect_btn)
        self.disconnect_btn=QPushButton('Disconnect');self.disconnect_btn.clicked.connect(self.disconnect);top.addWidget(self.disconnect_btn);layout.addLayout(top)
        self.notice=QLabel();self.notice.setWordWrap(True);self.notice.setTextFormat(Qt.TextFormat.PlainText);layout.addWidget(self.notice)
        actions=QHBoxLayout();self.folder=QComboBox()
        for label,value in [('Inbox','INBOX'),('Sent','SENT'),('Starred','STARRED'),('Drafts','DRAFT'),('Primary','CATEGORY_PERSONAL'),('Social','CATEGORY_SOCIAL'),('Promotions','CATEGORY_PROMOTIONS'),('All mail',None),('Spam','SPAM'),('Trash','TRASH')]:self.folder.addItem(label,value)
        self.folder.currentIndexChanged.connect(lambda _:self.reload());actions.addWidget(self.folder)
        self.search=QLineEdit();self.search.setPlaceholderText('Search Gmail (e.g. is:unread)');self.search.setClearButtonEnabled(True);self.search.returnPressed.connect(self.reload);actions.addWidget(self.search,1)
        self.controls=[]
        for label,fn in [('Search',self.reload),('Refresh',self.reload),('Compose',self.compose)]:
            b=QPushButton(label);b.clicked.connect(fn);actions.addWidget(b);self.controls.append(b)
            if label=='Compose':b.setObjectName('accent')
        layout.addLayout(actions)
        split=QSplitter(Qt.Orientation.Horizontal);split.setChildrenCollapsible(False);self.list=QListWidget();self.list.setObjectName('gmailMessages');self.list.setSpacing(3);self.list.setAlternatingRowColors(True);self.list.setMinimumWidth(220);self.list.itemClicked.connect(self.open_item);self.list.itemActivated.connect(self.open_item);split.addWidget(self.list)
        reader=QWidget();r=QVBoxLayout(reader);r.setContentsMargins(8,0,0,0);self.header=QLabel('Select a message');self.header.setObjectName('messageHeader');self.header.setWordWrap(True);self.header.setTextFormat(Qt.TextFormat.PlainText);r.addWidget(self.header)
        self.body=QPlainTextEdit();self.body.setReadOnly(True);r.addWidget(self.body,1)
        row=QHBoxLayout();self.message_buttons=[]
        for label,fn in [('Reply',lambda:self.compose(reply=True)),('Read',lambda:self.change('read')),('Unread',lambda:self.change('unread')),('Archive',lambda:self.change('archive')),('Trash',lambda:self.change('trash')),('Attachments',self.attachments)]:
            b=QPushButton(label);b.clicked.connect(fn);row.addWidget(b);self.message_buttons.append(b)
        r.addLayout(row);split.addWidget(reader);split.setSizes([380,650]);layout.addWidget(split,1)
        nav=QHBoxLayout();self.first=QPushButton('First page');self.first.clicked.connect(self.reload);nav.addWidget(self.first);self.next=QPushButton('Next page');self.next.clicked.connect(lambda:self.load_page(self.next_page));nav.addWidget(self.next);nav.addStretch();layout.addLayout(nav);self.update_controls()
    def update_controls(self):
        connected=self.jobs.store.exists(self.ident) and self.jobs.store.exists() and not self.window.offline
        busy=self.jobs.busy(self.ident);self.identity.setText(self.account.get('email') or self.account['label']);self.connect_btn.setText('Reconnect Google' if connected else 'Sign in with Google')
        auth=self.jobs.authorizing(self.ident)
        if auth:self.connect_btn.setText('Cancel Google sign-in')
        self.connect_btn.setEnabled((auth or not busy) and not self.window.offline and self.jobs.store.exists());self.disconnect_btn.setEnabled(connected and not busy)
        for widget in [self.folder,self.search,self.list,self.first,*self.controls]:widget.setEnabled(connected and not busy)
        self.next.setEnabled(connected and not busy and bool(self.next_page))
        for b in self.message_buttons:b.setEnabled(connected and not busy and self.message is not None)
        if not connected and not busy:self.notice.setText(('Sign in with Google to open your mailbox here.' if self.jobs.store.exists() else 'Google sign-in is not configured for this installation. Contact your administrator or open Settings for administrator setup.') if not self.window.offline else 'Offline demonstration — no Gmail network access.')
    def activate(self,account):
        if self.account.get('email')!=account.get('email'):
            self.clear();self.loaded=False
        self.account=dict(account);self.update_controls()
        if not self.loaded and self.jobs.store.exists(self.ident) and not self.window.offline:self.reload()
    def run(self,fn,done,notice='Working…',kind='action'):
        def finish(result,error):
            self.update_controls()
            if error:self.notice.setText(error)
            else:done(result)
            if not error:self.update_controls()
        if not self.jobs.submit(self.account,fn,finish,kind=kind):self.notice.setText('Gmail is busy. Retry in a moment.');return False
        self.notice.setText(notice);self.update_controls();return True
    def connect_google(self):
        if self.jobs.authorizing(self.ident):
            self.jobs.cancel_auth(self.ident);self.notice.setText('Canceling Google sign-in. You can retry shortly.');return
        if not self.jobs.store.exists():
            self.notice.setText('Google sign-in is not configured. Contact your administrator.');return
        def done(email):
            if not self.account.get('email'):
                try:
                    updated=dict(self.window.account(self.ident),email=email);self.window.ws.edit(updated);self.account=updated
                except Exception:
                    self.jobs.disconnect(self.ident);self.notice.setText('Could not save the verified email. Enter the mailbox email and reconnect.');return
            self.clear();self.loaded=False;self.notice.setText('Connected as '+email);self.jobs.reports.pop(self.ident,None);self.jobs.samples.pop(self.ident,None);self.reload()
        self.run(lambda c:c.connect(),done,'Complete Google authorization in your browser, or click Cancel Google sign-in to retry.',kind='auth')
    def disconnect(self):
        if QMessageBox.question(self,'Disconnect Gmail','Remove this account’s local OAuth authorization? You can revoke Google access separately in your Google account.')!=QMessageBox.StandardButton.Yes:return
        try:self.jobs.disconnect(self.ident);self.clear();self.loaded=False;self.update_controls()
        except (OSError,GmailError) as e:self.notice.setText(str(e))
    def clear(self):self.list.clear();self.rows=[];self.next_page=None;self.message_id=None;self.message=None;self.header.setText('Select a message');self.body.clear()
    def reload(self):self.load_page(None)
    def load_page(self,page):
        folder=self.folder.currentData();q=self.search.text().strip()
        if folder and folder.startswith('CATEGORY_'):q=('in:inbox '+q).strip()
        def done(result):
            self.clear();self.rows,self.next_page=result;self.loaded=True;self.page=page
            for m in self.rows:
                item=QListWidgetItem(('● ' if m['unread'] else '')+m['subject']+'\n'+m['sender']+' · '+m['date']);item.setData(Qt.ItemDataRole.UserRole,m['id']);font=item.font();font.setBold(m['unread']);item.setFont(font);self.list.addItem(item)
            self.notice.setText(f'{len(self.rows)} messages · Gmail API' if self.rows else 'No messages found.')
        self.run(lambda c:c.list(folder,q,page),done,'Loading Gmail messages…')
    def open_item(self,item):
        ident=item.data(Qt.ItemDataRole.UserRole)
        def done(m):
            self.message_id=ident;self.message=m;self.header.setText(m['subject']+'\nFrom: '+m['sender']+'\nTo: '+m['to']+'\n'+m['date']);self.body.setPlainText(m['text']);self.notice.setText('Message loaded. Remote images and HTML are not executed.')
        self.run(lambda c:c.message(ident),done,'Loading message…')
    def change(self,action):
        ident=self.message_id
        if not ident:return
        if action=='trash' and QMessageBox.question(self,'Move to Trash','Move this message to Gmail Trash?')!=QMessageBox.StandardButton.Yes:return
        def operation(c):
            if action=='trash':return c.trash(ident)
            if action=='read':return c.modify(ident,remove=['UNREAD'])
            if action=='unread':return c.modify(ident,add=['UNREAD'])
            return c.modify(ident,remove=['INBOX'])
        self.run(operation,lambda _:self.reload(),'Updating Gmail…')
    def attachments(self):
        if not self.message:return
        files=self.message['attachments']
        if not files:QMessageBox.information(self,'Attachments','No named attachments.');return
        d=QDialog(self);d.setWindowTitle('Save attachment');l=QVBoxLayout(d);items=QListWidget();l.addWidget(items)
        for name,data in files:items.addItem(f'{name} ({len(data):,} bytes)')
        b=QPushButton('Save selected');l.addWidget(b)
        def save():
            index=items.currentRow()
            if index<0:return
            name,data=files[index];name=Path(name.replace('\\','/')).name or 'attachment';path,_=QFileDialog.getSaveFileName(d,'Save attachment',name)
            if path:
                try:Path(path).write_bytes(data);d.accept()
                except OSError:QMessageBox.warning(d,'Attachment','Could not save the file.')
        b.clicked.connect(save);d.exec()
    def compose(self,reply=False):
        if self.jobs.busy(self.ident):return
        reply_data=dict(self.message) if reply and self.message else None
        self.jobs.paused.add(self.ident)
        try:
            d=SendDialog(self);d.setWindowTitle('Compose Gmail message');d.resize(620,440);l=QVBoxLayout(d);form=QFormLayout();to=QLineEdit(reply_data['reply_to'] if reply_data else '');subject=QLineEdit(('Re: '+reply_data['subject'] if not reply_data['subject'].lower().startswith('re:') else reply_data['subject']) if reply_data else '');form.addRow('To',to);form.addRow('Subject',subject);l.addLayout(form);body=QTextEdit();body.setAcceptRichText(False);format_row=QHBoxLayout();format_buttons=[]
            for label,method in [('Bold',lambda checked:body.setFontWeight(QFont.Weight.Bold if checked else QFont.Weight.Normal)),('Italic',body.setFontItalic),('Underline',body.setFontUnderline)]:
                button=QPushButton(label);button.setCheckable(True);button.toggled.connect(method);format_row.addWidget(button);format_buttons.append(button)
            format_row.addStretch();l.addLayout(format_row);l.addWidget(body,1)
            files=[];file_label=QLabel('No attachments');file_label.setWordWrap(True);file_label.setTextFormat(Qt.TextFormat.PlainText);l.addWidget(file_label)
            attach=QPushButton('Choose attachments…');l.addWidget(attach)
            def choose():
                paths,_=QFileDialog.getOpenFileNames(d,'Choose attachments')
                if not paths:return
                try:
                    if sum(Path(p).stat().st_size for p in paths)>20*1024*1024:raise ValueError()
                    selected=[(Path(p).name,Path(p).read_bytes()) for p in paths]
                    if sum(len(data) for _,data in selected)>20*1024*1024:raise ValueError()
                except (OSError,ValueError):QMessageBox.warning(d,'Attachments','Could not read attachments, or total size exceeds 20 MiB.');return
                files[:]=selected;file_label.setText(', '.join(name for name,_ in files))
            attach.clicked.connect(choose)
            buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel);send=buttons.addButton('Send',QDialogButtonBox.ButtonRole.AcceptRole);buttons.rejected.connect(d.reject);l.addWidget(buttons)
            def submit():
                recipient=to.text().strip();sub=subject.text();text=body.toPlainText();rich=body.toHtml()
                if not recipient or '\n' in recipient or '\r' in recipient:QMessageBox.warning(d,'Send','Enter a recipient.');return
                if QMessageBox.question(d,'Send email','Send this message from '+(self.account.get('email') or self.account['label'])+' to '+recipient+'?')!=QMessageBox.StandardButton.Yes:return
                for w in (to,subject,body,attach,buttons,*format_buttons):w.setEnabled(False)
                d.sending=True
                def done(result,error):
                    d.sending=False
                    if error:
                        for w in (to,subject,body,attach,buttons,*format_buttons):w.setEnabled(True)
                        QMessageBox.warning(d,'Send failed',error+'\nCheck Sent before retrying. Your draft is still here.')
                    else:self.notice.setText('Message sent.');d.accept()
                    self.update_controls()
                if not self.jobs.submit(self.account,lambda c:c.send(recipient,sub,text,tuple(files),reply_data,html_body=rich),done):
                    d.sending=False
                    for w in (to,subject,body,attach,buttons,*format_buttons):w.setEnabled(True)
                    QMessageBox.warning(d,'Send','Gmail is busy. Try again.')
                else:d.setWindowTitle('Sending Gmail message…')
            send.clicked.connect(submit);d.exec()
        finally:self.jobs.paused.discard(self.ident);self.update_controls()
