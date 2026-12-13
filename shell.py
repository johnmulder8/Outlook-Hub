"""Outlook Hub 3.7 — independent Chromium profiles plus Graph management companion."""
import sys, os, uuid, html, tempfile, time
from pathlib import Path
from workspace import (ROOT, Workspace, COLORS, URLS, new_account, clean_account, profile_path,
                       account_url, PROVIDERS, UNGROUPED, gmail_profile_path, read_badges, badge_text, launch_args, startup,
                       SIDEBAR_MIN, SIDEBAR_MAX, sidebar_width, account_matches, startup_account, summary_text, preload_targets)

from gmail_browser import open_gmail, GMAIL_URL

from web_tools import (is_outlook_mail, block_ad_request, page_script, decode_report,
                       stable_badge, stable_sidebar_badge, STALE_SOURCE, WEB_REQUEST_TIMEOUT, OUTLOOK_HOSTS)

# The packaged EXE can also launch the existing Tk management window.
if '--manager' in sys.argv:
    import app as manager
    manager.main()
    sys.exit(0)

from PySide6.QtCore import Qt, QUrl, QTimer, QProcess, QLockFile, QSize, QRect, QMimeData
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QDesktopServices, QAction, QDrag, QPen
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLabel,
    QPushButton,QListWidget,QListWidgetItem,QAbstractItemView,QStackedWidget,QDialog,QFormLayout,
    QLineEdit,QComboBox,QDialogButtonBox,QMessageBox,QFileDialog,QMenu,QSystemTrayIcon,QCheckBox,
    QInputDialog,QToolButton,QSplitter,QFrame,QSizePolicy,QStyledItemDelegate,QStyleOptionViewItem,QStyle)
from PySide6.QtWebEngineCore import QWebEngineProfile,QWebEnginePage,QWebEngineSettings,QWebEngineUrlRequestInterceptor,QWebEngineUrlRequestInfo,QWebEngineScript
from PySide6.QtWebEngineWidgets import QWebEngineView

ROLE=Qt.ItemDataRole.UserRole
BADGE_ROLE=int(ROLE)+1
BADGE_KIND_ROLE=int(ROLE)+2
GROUP_ROLE=int(ROLE)+3
ACCOUNT_MIME="application/x-outlookhub-account"

def display_url(url):
    if url.scheme() in ('http','https'):
        return url.scheme()+'://'+url.host()+(':'+str(url.port()) if url.port()!=-1 else '')+url.path()
    return 'Local preview' if url.scheme() in ('about','data') else url.scheme()

def app_icon():
    return QIcon(str(Path(__file__).with_name('outlookhub.ico')))

def icon_for(text,color):
    p=QPixmap(48,48);p.fill(Qt.GlobalColor.transparent);q=QPainter(p);q.setRenderHint(QPainter.RenderHint.Antialiasing);q.setBrush(QColor(color));q.setPen(Qt.PenStyle.NoPen);q.drawRoundedRect(2,2,44,44,12,12);q.setPen(QColor('white'));font=q.font();font.setBold(True);font.setPixelSize(17);q.setFont(font);q.drawText(p.rect(),Qt.AlignmentFlag.AlignCenter,text[:2].upper());q.end();return QIcon(p)

class AccountDialog(QDialog):
    def __init__(self,parent,account=None,group=UNGROUPED):
        super().__init__(parent);self.account=account;self.setWindowTitle('Edit mailbox' if account else 'Add mailbox');self.setMinimumWidth(440)
        form=QFormLayout(self);self.label=QLineEdit(account['label'] if account else '');self.email=QLineEdit(account['email'] if account else '');self.email.setPlaceholderText('Optional email label');self.kind=QComboBox();self.kind.addItems(PROVIDERS);self.route=QComboBox();self.route.addItems(list(URLS));self.group=QComboBox();self.color=QComboBox()
        for g in parent.ws.group_rows():self.group.addItem(g['name'],g['id'])
        self.group.setCurrentIndex(max(0,self.group.findData(account['group'] if account else group)))
        for i,c in enumerate(COLORS):self.color.addItem(icon_for('•',c),['Blue','Teal','Violet','Amber','Rose','Slate'][i],c)
        if account:self.kind.setCurrentText(account['kind']);self.kind.setEnabled(False);self.route.setCurrentText(account.get('outlook_mode','Personal'));self.route.setEnabled(False);self.color.setCurrentIndex(COLORS.index(account['color']))
        form.addRow('Display name',self.label);form.addRow('Email address',self.email);form.addRow('Account type',self.kind);form.addRow('Outlook sign-in route',self.route);form.addRow('Group',self.group);form.addRow('Icon color',self.color)
        self.note=QLabel();self.note.setWordWrap(True);form.addRow(self.note)
        def provider_changed(*_):
            is_outlook=self.kind.currentText()=='Outlook';self.route.setVisible(is_outlook);form.labelForField(self.route).setVisible(is_outlook)
            self.note.setText('Outlook opens inside the hub with an independent local profile. Email is a label, not identity verification.' if is_outlook else 'Gmail opens in a dedicated Edge or Chrome browser window with its own profile. Sign in there; unread sync is not available for Gmail in this version.')
        self.kind.currentTextChanged.connect(provider_changed);provider_changed()
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(self.validate);buttons.rejected.connect(self.reject);form.addRow(buttons)
    def validate(self):
        try:
            details=dict(label=self.label.text(),email=self.email.text(),color=self.color.currentData(),group=self.group.currentData())
            self.result_account=clean_account(dict(self.account,**details)) if self.account else new_account(kind=self.kind.currentText(),outlook_mode=self.route.currentText(),**details);self.accept()
        except ValueError as e:QMessageBox.warning(self,'Mailbox details',str(e))

class AdInterceptor(QWebEngineUrlRequestInterceptor):
    def __init__(self, enabled, parent):
        super().__init__(parent); self.enabled=enabled
    def interceptRequest(self, info):
        if not self.enabled: return
        first=info.firstPartyUrl()
        if block_ad_request(first.host(),first.path(),info.requestUrl().host(),info.resourceType()==QWebEngineUrlRequestInfo.ResourceType.ResourceTypeMainFrame):
            info.block(True)

class MailPage(QWebEnginePage):
    def __init__(self,profile,window,owner_id,parent):
        super().__init__(profile,parent);self.window=window;self.owner_id=owner_id
        self.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls,False)
        self.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls,False)
        self.settings().setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard,False)
        self.certificateError.connect(lambda error:error.rejectCertificate())
        if hasattr(self,'permissionRequested'):self.permissionRequested.connect(lambda permission:permission.deny())
    def acceptNavigationRequest(self,url,kind,is_main):
        # Never launch arbitrary file/protocol URLs from an embedded page.
        if url.scheme() in ('https','about','data','blob'): return True
        if url.scheme()=='http' and is_main:
            if kind==QWebEnginePage.NavigationType.NavigationTypeLinkClicked:QDesktopServices.openUrl(url)
        return False
    def createWindow(self,kind):return self.window.popup(self.owner_id).page()

class MailView(QWebEngineView):
    def __init__(self,profile,window,ident,parent=None):
        super().__init__(parent);self.setPage(MailPage(profile,window,ident,self));self.ident=ident

class AccountDelegate(QStyledItemDelegate):
    """Paint the badge separately, preserving the native list selection and drag/drop."""
    def paint(self,painter,option,index):
        opt=QStyleOptionViewItem(option);self.initStyleOption(opt,index)
        badge=index.data(BADGE_ROLE) or '';kind=index.data(BADGE_KIND_ROLE) or 'unknown'
        style=opt.widget.style() if opt.widget else QApplication.style()
        if not badge:
            style.drawControl(QStyle.ControlElement.CE_ItemViewItem,opt,painter,opt.widget);return
        width=max(24,opt.fontMetrics.horizontalAdvance(badge)+14);height=22
        r=QRect(opt.rect.right()-10-width+1,opt.rect.center().y()-height//2,width,height)
        text_rect=style.subElementRect(QStyle.SubElement.SE_ItemViewItemText,opt,opt.widget)
        opt.text=opt.fontMetrics.elidedText(opt.text,Qt.TextElideMode.ElideRight,max(0,r.left()-text_rect.left()-9))
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem,opt,painter,opt.widget)
        painter.save();painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg,fg=('#c52232','#ffffff') if kind=='positive' else ('#64748b','#ffffff') if kind in ('zero','stale') else ('#e2e8f0','#475569')
        painter.setPen(Qt.PenStyle.NoPen);painter.setBrush(QColor(bg));painter.drawRoundedRect(r,11,11)
        painter.setPen(QColor(fg));font=painter.font();font.setPixelSize(11);font.setBold(True);painter.setFont(font);painter.drawText(r,Qt.AlignmentFlag.AlignCenter,badge);painter.restore()

class AccountList(QListWidget):
    """Flat list with group headers; only account rows can be dragged.
    Custom MIME prevents Qt from deleting the source row after a move.
    """
    def __init__(self,*args):
        super().__init__(*args);self.drop_hint=None;self.setDropIndicatorShown(False)
    def startDrag(self,actions):
        item=self.currentItem();ident=item.data(ROLE) if item else None
        if not ident or self.window().search.text().strip():return
        mime=QMimeData();mime.setData(ACCOUNT_MIME,ident.encode('ascii'));drag=QDrag(self);drag.setMimeData(mime);drag.exec(Qt.DropAction.MoveAction);self.drop_hint=None;self.viewport().update()
    def allowed(self,event):
        return event.source() is self and event.mimeData().hasFormat(ACCOUNT_MIME) and not self.window().search.text().strip()
    def dragEnterEvent(self,event):
        if self.allowed(event):event.setDropAction(Qt.DropAction.MoveAction);event.accept()
        else:event.ignore()
    def target(self,event):
        pos=event.position().toPoint();item=self.itemAt(pos)
        if not item:return None
        return item,self.visualItemRect(item),pos.y()>self.visualItemRect(item).center().y()
    def dragMoveEvent(self,event):
        if self.allowed(event):
            y=event.position().toPoint().y();bar=self.verticalScrollBar()
            if y<20:bar.setValue(bar.value()-bar.singleStep())
            elif y>self.viewport().height()-20:bar.setValue(bar.value()+bar.singleStep())
        target=self.target(event) if self.allowed(event) else None
        self.drop_hint=(target[1],target[2],not target[0].data(ROLE)) if target else None;self.viewport().update()
        if target:event.setDropAction(Qt.DropAction.MoveAction);event.accept()
        else:event.ignore()
    def dragLeaveEvent(self,event):
        self.drop_hint=None;self.viewport().update();event.accept()
    def paintEvent(self,event):
        super().paintEvent(event)
        if self.drop_hint:
            rect,after,header=self.drop_hint;p=QPainter(self.viewport());p.setPen(QPen(QColor('#3478f6'),2))
            if header:p.drawRect(rect.adjusted(1,1,-2,-2))
            else:
                y=rect.bottom() if after else rect.top();p.drawLine(rect.left()+2,y,rect.right()-2,y)
            p.end()
    def dropEvent(self,event):
        target=self.target(event) if self.allowed(event) else None;self.drop_hint=None;self.viewport().update()
        if not target:event.ignore();return
        item,_,after=target;ident=bytes(event.mimeData().data(ACCOUNT_MIME)).decode('ascii');group=item.data(GROUP_ROLE);other=item.data(ROLE)
        if self.window().move_mailbox(ident,group,other,after):event.setDropAction(Qt.DropAction.MoveAction);event.accept()
        else:event.ignore()

class Window(QMainWindow):
    def __init__(self,workspace,offline=False):
        super().__init__();self.ws=workspace;self.offline=offline;self.profiles={};self.views={};self.popups={};self.current=None;self.badges={};self.web_badges={};self.web_reports={};self.pending={};self.ad_checks={};self.interceptors={};self.exiting=False;self.preload_skipped=set();self.manager=QProcess(self);self.manager.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels);self.bridge=ROOT/('badges-'+uuid.uuid4().hex+'.json');self.manager.readyReadStandardOutput.connect(lambda:self.manager.readAllStandardOutput());self.manager.finished.connect(self.manager_finished);self.manager.errorOccurred.connect(lambda _:self.status.setText('Advanced manager could not start: '+self.manager.errorString()));self.setWindowTitle('Outlook Hub 3.7');self.resize(1380,850);self.setMinimumSize(850,550);self.setWindowIcon(app_icon());self.build();self.apply_theme();self.rebuild();self.show_home(remember=False)
        self.tray=QSystemTrayIcon(self.windowIcon(),self);menu=QMenu(self);menu.addAction('Open Outlook Hub',self.restore);menu.addAction('Advanced mail manager',self.open_manager);menu.addAction('Exit',self.quit);self.tray.setContextMenu(menu);self.tray.activated.connect(lambda r:self.restore() if r==QSystemTrayIcon.ActivationReason.Trigger else None)
        if QSystemTrayIcon.isSystemTrayAvailable():self.tray.show()
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll_badges);self.timer.start(3000)
        self.fast_timer=QTimer(self);self.fast_timer.timeout.connect(self.poll_active);self.fast_timer.start(1000)
        if self.ws.warning:QMessageBox.warning(self,'Workspace settings',self.ws.warning);self.add_btn.setEnabled(False);self.group_btn.setEnabled(False)
        else:
            initial=startup_account(self.ws.accounts,self.ws.data['last'])
            if initial:QTimer.singleShot(0,lambda:self.switch(initial))
            if initial and not offline and self.ws.data['preload_mailboxes']:
                for index,ident in enumerate(preload_targets(self.ws.accounts,initial)):
                    QTimer.singleShot(3000*(index+1),lambda i=ident:self.preload(i))
        QTimer.singleShot(0,self.restore_sidebar)
        if self.ws.data['auto_manager'] and not offline:QTimer.singleShot(500,self.open_manager)
    def build(self):
        root=QWidget();self.setCentralWidget(root);layout=QHBoxLayout(root);layout.setContentsMargins(0,0,0,0);layout.setSpacing(0)
        self.splitter=QSplitter(Qt.Orientation.Horizontal);self.splitter.setChildrenCollapsible(False);self.splitter.setOpaqueResize(False);self.splitter.setHandleWidth(6);layout.addWidget(self.splitter)
        side=self.side=QWidget();side.setObjectName('sidebar');side.setMinimumWidth(SIDEBAR_MIN);side.setMaximumWidth(SIDEBAR_MAX);s=QVBoxLayout(side);s.setContentsMargins(12,18,12,12);s.setSpacing(9)
        brand=QLabel('OUTLOOK  /  HUB');brand.setObjectName('brand');s.addWidget(brand)
        self.summary=QLabel('');self.summary.setObjectName('muted');self.summary.setWordWrap(True);s.addWidget(self.summary)
        self.search=QLineEdit();self.search.setPlaceholderText('Search accounts…');self.search.setClearButtonEnabled(True);s.addWidget(self.search)
        self.list_hint=QLabel('MAILBOXES  ·  DRAG TO REORDER');self.list_hint.setObjectName('muted');s.addWidget(self.list_hint)
        self.list=AccountList();self.list.setObjectName('accounts');self.list.setItemDelegate(AccountDelegate(self.list));self.list.setIconSize(QSize(38,38));self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove);self.list.setDefaultDropAction(Qt.DropAction.MoveAction);self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection);self.list.itemClicked.connect(self.activate_row);self.list.itemActivated.connect(lambda i:self.switch(i.data(ROLE)) if i.data(ROLE) else None);self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu);self.list.customContextMenuRequested.connect(self.account_menu);s.addWidget(self.list,1);self.search.textChanged.connect(self.filter_accounts)
        self.group_btn=QPushButton('+   Add group');self.group_btn.clicked.connect(self.add_group);s.addWidget(self.group_btn)
        self.add_btn=QPushButton('+   Add account');self.add_btn.setObjectName('accent');self.add_btn.clicked.connect(self.add_account);s.addWidget(self.add_btn)
        self.settings_btn=QPushButton('⚙   Settings');self.settings_btn.clicked.connect(self.settings);s.addWidget(self.settings_btn);self.splitter.addWidget(side)
        body=QWidget();b=QVBoxLayout(body);b.setContentsMargins(0,0,0,0);b.setSpacing(0);bar=QWidget();bar.setObjectName('toolbar');top=QHBoxLayout(bar);top.setContentsMargins(15,10,15,10);self.toggle_btn=QToolButton();self.toggle_btn.setText('☰');self.toggle_btn.setAccessibleName('Toggle mailbox sidebar');self.toggle_btn.setToolTip('Hide or show mailbox sidebar');self.toggle_btn.clicked.connect(self.toggle_sidebar);top.addWidget(self.toggle_btn);self.title=QLabel('Your workspace');self.title.setTextFormat(Qt.TextFormat.PlainText);self.title.setObjectName('heading');top.addWidget(self.title);top.addStretch();self.nav=[]
        for label,fn in [('Mail',lambda:self.go('mail')),('Calendar',lambda:self.go('calendar')),('Contacts',lambda:self.go('people')),('←',lambda:self.web_action('back')),('↻',lambda:self.web_action('reload')),('Browser',self.external)]:
            button=QPushButton(label);button.clicked.connect(fn);top.addWidget(button);self.nav.append(button)
        b.addWidget(bar);self.address=QLabel('');self.address.setObjectName('address');self.address.setTextFormat(Qt.TextFormat.PlainText);self.address.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred);self.address.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse);b.addWidget(self.address)
        self.stack=QStackedWidget();self.home=QWidget();h=QVBoxLayout(self.home);h.setContentsMargins(42,35,42,35);h.addStretch();headline=QLabel('Outlook and Gmail.\nOne workspace.');headline.setObjectName('hero');h.addWidget(headline);desc=QLabel('Switch mailboxes from the sidebar without mixing login sessions.\nOpen Settings to access advanced cross-account management.');desc.setWordWrap(True);desc.setObjectName('description');h.addWidget(desc);h.addSpacing(20)
        for text,fn in [('＋ Add your first / next account',self.add_account)]:
            button=QPushButton(text);button.setMaximumWidth(300);button.setObjectName('accent' if text.startswith('＋') else '');button.clicked.connect(fn);h.addWidget(button)
        info=QLabel('Unread badges read the visible Outlook Inbox folder automatically.\nGmail opens in a separate browser window. Graph features are Outlook-only.');info.setWordWrap(True);info.setObjectName('muted');h.addSpacing(15);h.addWidget(info);h.addStretch();self.stack.addWidget(self.home);self.gmail_home=QWidget();gh=QVBoxLayout(self.gmail_home);gh.setContentsMargins(42,35,42,35);gh.addStretch();gtitle=QLabel('Gmail');gtitle.setObjectName('hero');gh.addWidget(gtitle);self.gmail_info=QLabel();self.gmail_info.setTextFormat(Qt.TextFormat.PlainText);self.gmail_info.setWordWrap(True);gh.addWidget(self.gmail_info);self.gmail_open=QPushButton('Open Gmail in its browser window');self.gmail_open.setObjectName('accent');self.gmail_open.clicked.connect(lambda:self.open_current_gmail());self.gmail_open.setMaximumWidth(350);gh.addWidget(self.gmail_open);gh.addStretch();self.stack.addWidget(self.gmail_home);b.addWidget(self.stack,1);self.status=QLabel('Ready');self.status.setObjectName('status');self.status.setTextFormat(Qt.TextFormat.PlainText);b.addWidget(self.status);self.splitter.addWidget(body);self.splitter.setStretchFactor(0,0);self.splitter.setStretchFactor(1,1);self.splitter.splitterMoved.connect(self.sidebar_resized)
    def restore_sidebar(self):
        if self.ws.data['sidebar_collapsed']:
            self.side.hide();self.toggle_btn.setToolTip('Show mailbox sidebar')
        else:
            self.side.show();w=self.ws.data['sidebar_width'];self.splitter.setSizes([w,max(1,self.splitter.width()-w-self.splitter.handleWidth())]);self.toggle_btn.setToolTip('Hide mailbox sidebar')
    def toggle_sidebar(self):
        if not self.ws.data['sidebar_collapsed']:
            self.ws.data['sidebar_width']=sidebar_width(self.side.width())
        self.ws.data['sidebar_collapsed']=not self.ws.data['sidebar_collapsed'];self.restore_sidebar();self.save()
    def sidebar_resized(self,*_):
        if not self.ws.data['sidebar_collapsed'] and self.side.isVisible():
            self.ws.data['sidebar_width']=sidebar_width(self.splitter.sizes()[0]);self.save()
    def filter_accounts(self,*_):
        query=self.search.text();filtering=bool(query.strip());visible=0
        lookup={a['id']:a for a in self.ws.accounts};groups={g['id']:g for g in self.ws.group_rows()}
        matches={a['id']:account_matches(a,query) or (filtering and all(w in groups[a['group']]['name'].casefold() for w in query.casefold().split())) for a in self.ws.accounts}
        for i in range(self.list.count()):
            item=self.list.item(i);ident=item.data(ROLE);group=item.data(GROUP_ROLE)
            if ident:
                match=matches[ident];item.setHidden(not match or (not filtering and groups[group]['collapsed']));visible+=int(match)
            else:item.setHidden(filtering and not any(matches[a['id']] for a in self.ws.accounts if a['group']==group))
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.NoDragDrop if filtering else QAbstractItemView.DragDropMode.InternalMove)
        self.list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.list_hint.setText(f'{visible} MATCHING ACCOUNT'+('S' if visible!=1 else '')+' · CLEAR SEARCH TO MOVE' if filtering else 'GROUPS · DRAG ACCOUNTS TO MOVE')
        self.list_hint.setWordWrap(True)
    def apply_theme(self):
        dark=self.ws.data['dark'];bg,side,panel,fg,muted,line,hover=('#131720','#1c2330','#242e3d','#edf2fb','#9caec5','#364457','#303e52') if dark else ('#f7f9fc','#e9eff7','#ffffff','#172b45','#526780','#cbd7e6','#dbe8f8')
        self.setStyleSheet(f'''QWidget{{background:{bg};color:{fg};font-family:Segoe UI;font-size:13px}} QWidget#sidebar{{background:{side};border-right:1px solid {line}}} QWidget#sidebar QLabel{{background:{side}}} QWidget#toolbar{{background:{panel};border-bottom:1px solid {line}}} QLabel#heading{{font-size:17px;font-weight:700;background:{panel}}} QLabel#brand{{font-size:18px;font-weight:800}} QLabel#hero{{font-size:35px;font-weight:750}} QLabel#description{{font-size:15px;color:{muted}}} QLabel#muted{{color:{muted};font-size:11px}} QLabel#address,QLabel#status{{color:{muted};padding:7px 14px;border-bottom:1px solid {line};font-size:11px}} QPushButton{{text-align:left;background:{panel};border:1px solid {line};border-radius:7px;padding:9px 12px}} QPushButton:hover{{background:{hover}}} QPushButton:disabled{{color:{muted}}} QToolButton{{background:{panel};border:1px solid {line};border-radius:6px;padding:8px;font-size:15px}} QToolButton:hover{{background:{hover}}} QSplitter::handle{{background:{line}}} QPushButton#accent{{background:#2869d9;color:white;border:1px solid #2869d9;font-weight:650}} QListWidget{{background:{side};border:0;outline:0}} QListWidget::item{{padding:8px 4px;border-radius:7px;margin:2px 0}} QListWidget::item:selected{{background:{hover};color:{fg}}} QListWidget::item:hover:!selected{{background:{"#263241" if dark else "#e2eaf4"}}} QLineEdit,QComboBox{{background:{panel};border:1px solid {line};padding:7px;border-radius:5px}} QMenu{{background:{panel};border:1px solid {line}}} QMenu::item:selected{{background:{hover}}}''')
    def save(self):
        try:self.ws.save()
        except Exception as e:self.status.setText('Settings not saved: '+str(e))
    def account(self,ident):return next(a for a in self.ws.accounts if a['id']==ident)
    def rebuild(self):
        self.list.clear()
        for group in self.ws.group_rows():
            gid=group['id'];accounts=[a for a in self.ws.accounts if a['group']==gid]
            header=QListWidgetItem(('▸ ' if group['collapsed'] else '▾ ')+group['name']+f'  ({len(accounts)})');header.setData(GROUP_ROLE,gid);header.setFlags(Qt.ItemFlag.ItemIsEnabled|Qt.ItemFlag.ItemIsSelectable|Qt.ItemFlag.ItemIsDropEnabled);font=header.font();font.setBold(True);header.setFont(font);header.setToolTip('Click to expand/collapse. Right-click for group management. Drop an account here to move it to the end of this group.');self.list.addItem(header)
            for a in accounts:
                i=QListWidgetItem(icon_for('G' if a['kind']=='Gmail' else 'O',a['color']),a['label']);i.setData(ROLE,a['id']);i.setData(GROUP_ROLE,gid);i.setFlags(i.flags()|Qt.ItemFlag.ItemIsDragEnabled|Qt.ItemFlag.ItemIsDropEnabled);self.list.addItem(i)
        self.poll_badges();self.filter_accounts()
        for i in range(self.list.count()):
            if self.current and self.list.item(i).data(ROLE)==self.current and not self.list.item(i).isHidden():self.list.setCurrentRow(i);break
    def activate_row(self,item):
        ident=item.data(ROLE)
        if ident:self.switch(ident)
        elif not self.search.text().strip():self.group_action(self.ws.toggle_group,item.data(GROUP_ROLE))
    def group_action(self,fn,*args):
        try:fn(*args);self.rebuild()
        except Exception as e:QMessageBox.warning(self,'Group management',str(e))
    def add_group(self):
        if self.ws.warning:return
        name,ok=QInputDialog.getText(self,'Add group','Group name')
        if ok:self.group_action(self.ws.add_group,name)
    def rename_group(self,gid):
        g=next(g for g in self.ws.groups if g['id']==gid);name,ok=QInputDialog.getText(self,'Rename group','Group name',text=g['name'])
        if ok:self.group_action(self.ws.rename_group,gid,name)
    def delete_group(self,gid):
        if QMessageBox.question(self,'Delete group','Move all accounts in this group to Ungrouped and delete the group? No mailbox or login session will be deleted.')==QMessageBox.StandardButton.Yes:self.group_action(self.ws.delete_group,gid)
    def move_mailbox(self,ident,gid,target=None,after=False):
        try:self.ws.move_account(ident,gid,target,after);self.rebuild();return True
        except Exception as e:QMessageBox.warning(self,'Cannot move account',str(e));return False
    def add_account(self,group=UNGROUPED):
        if self.ws.warning:return
        if not isinstance(group,str):group=UNGROUPED
        d=AccountDialog(self,group=group)
        if d.exec():
            try:self.ws.add(d.result_account);self.search.clear();self.rebuild();self.switch(d.result_account['id'])
            except Exception as e:QMessageBox.warning(self,'Cannot add mailbox',str(e))
    def account_menu(self,pos):
        item=self.list.itemAt(pos);menu=QMenu(self)
        if not item:menu.addAction('Add group',self.add_group);menu.exec(self.list.viewport().mapToGlobal(pos));return
        ident=item.data(ROLE);gid=item.data(GROUP_ROLE)
        if not ident:
            menu.addAction('Add account here',lambda:self.add_account(gid));menu.addAction('Expand / collapse',lambda:self.group_action(self.ws.toggle_group,gid))
            if gid!=UNGROUPED:
                menu.addAction('Rename group…',lambda:self.rename_group(gid));menu.addAction('Move group up',lambda:self.group_action(self.ws.move_group,gid,-1));menu.addAction('Move group down',lambda:self.group_action(self.ws.move_group,gid,1));menu.addAction('Delete group…',lambda:self.delete_group(gid))
        else:
            menu.addAction('Edit name / email / color / group',lambda:self.edit_account(ident));sub=menu.addMenu('Move to group')
            for g in self.ws.group_rows():
                action=sub.addAction(g['name'],lambda checked=False,group=g['id']:self.move_mailbox(ident,group));action.setEnabled(g['id']!=gid)
            if self.account(ident)['kind']=='Outlook':menu.addAction('Unload web view (free memory)',lambda:self.unload(ident))
            else:menu.addAction('Open Gmail window',lambda:self.launch_gmail(ident))
            menu.addAction('Remove from workspace…',lambda:self.remove_account(ident))
        menu.exec(self.list.viewport().mapToGlobal(pos))
    def edit_account(self,ident):
        d=AccountDialog(self,self.account(ident))
        if d.exec():
            try:
                self.ws.edit(d.result_account);self.rebuild();self.update_title()
                if self.current==ident and d.result_account['kind']=='Gmail':self.switch(ident)
            except Exception as e:QMessageBox.warning(self,'Cannot edit',str(e))
    def unload(self,ident):
        self.preload_skipped.add(ident)
        for w in list(self.popups.get(ident,[])):w.close()
        self.web_badges.pop(ident,None);self.web_reports.pop(ident,None);self.pending.pop(ident,None);self.ad_checks.pop(ident,None)
        if ident in self.views:
            v=self.views.pop(ident);self.stack.removeWidget(v);v.stop();v.deleteLater()
        if self.current==ident:self.show_home(remember=False)
        # Keep the profile alive until all pages are destroyed; disk sessions persist.
    def remove_account(self,ident):
        a=self.account(ident);path=gmail_profile_path(ident) if a['kind']=='Gmail' else profile_path(ident)
        if QMessageBox.question(self,'Remove workspace mailbox',f'Remove {a["label"]} from this workspace?\nThis does not delete mail, sign out of the provider or remove a Graph account. Local browser data remains until you close the app and its browser windows and delete the profile folder.\nFolder: {path}')!=QMessageBox.StandardButton.Yes:return
        self.unload(ident)
        try:
            self.ws.remove(ident);self.rebuild();next_id=startup_account(self.ws.accounts,self.ws.data['last'])
            if self.current is None and next_id:self.switch(next_id)
        except Exception as e:QMessageBox.warning(self,'Cannot remove',str(e))
    def show_home(self,remember=True):
        self.current=None;self.stack.setCurrentWidget(self.home);self.list.clearSelection();self.title.setText('Your workspace');self.address.setText('');self.address.hide();[x.setEnabled(False) for x in self.nav]
        if remember is True:self.ws.data['last']=None;self.save()
    def profile(self,ident):
        if ident not in self.profiles:
            if self.offline:p=QWebEngineProfile(self)
            else:
                path=profile_path(ident);path.mkdir(parents=True,exist_ok=True);p=QWebEngineProfile(ident,self);p.setPersistentStoragePath(str(path/'storage'));p.setCachePath(str(path/'cache'));p.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
            interceptor=AdInterceptor(self.ws.data['block_ads'] and not self.offline,p);p.setUrlRequestInterceptor(interceptor);self.interceptors[ident]=interceptor
            p.downloadRequested.connect(self.download);self.profiles[ident]=p
        return self.profiles[ident]
    def ensure_view(self,ident):
        if ident in self.views:return self.views[ident]
        a=self.account(ident)
        v=MailView(self.profile(ident),self,ident,self.stack);self.views[ident]=v;self.stack.addWidget(v)
        v.resize(self.stack.size())
        v.page().setLifecycleState(QWebEnginePage.LifecycleState.Active)
        v.urlChanged.connect(lambda url,i=ident,view=v:self.update_url(i,url) if self.views.get(i) is view else None)
        v.loadFinished.connect(lambda ok,i=ident,view=v:self.loaded(i,ok) if self.views.get(i) is view else None)
        v.loadStarted.connect(lambda i=ident,view=v:self.invalidate_web(i) if self.views.get(i) is view else None)
        if self.offline:v.setHtml('<h2>Offline preview: '+html.escape(a['label'])+'</h2><p>No connection to Microsoft.</p>')
        else:v.setUrl(QUrl(account_url(a)))
        return v
    def preload(self,ident):
        # Staggered startup warm-up. Never change the selection or reopen unloaded views later.
        if self.exiting or self.offline or not self.ws.data['preload_mailboxes'] or ident in self.views or ident in self.preload_skipped:return
        if any(a['id']==ident and a.get('kind')!='Gmail' for a in self.ws.accounts):self.ensure_view(ident)
    def switch(self,ident):
        if not any(a['id']==ident for a in self.ws.accounts):return
        a=self.account(ident);self.current=ident;self.ws.data['last']=ident;self.save();self.update_title();self.address.show()
        if a['kind']=='Gmail':
            self.stack.setCurrentWidget(self.gmail_home);self.gmail_info.setText(a['label']+'\n'+a['email']+'\n\nOpen Gmail in a dedicated Edge or Chrome window. Its own browser profile keeps your sign-in separate from other accounts. Read, compose, search, organize and manage mail in Gmail. Unread badges are unavailable for Gmail.');self.gmail_open.setEnabled(not self.offline);self.address.setText('https://mail.google.com/ · Separate browser profile');self.status.setText('Gmail · open a dedicated browser window');
            for index,button in enumerate(self.nav):button.setEnabled(not self.offline and index in (0,1,2,5))
        else:
            v=self.ensure_view(ident);self.stack.setCurrentWidget(v);self.update_url(ident,v.url());[x.setEnabled(not self.offline) for x in self.nav];self.poll_web(ident)
        self.list.clearSelection()
        for i in range(self.list.count()):
            if self.list.item(i).data(ROLE)==ident and not self.list.item(i).isHidden():self.list.setCurrentRow(i);break
        self.render_badges()
    def update_title(self):
        if self.current:
            a=self.account(self.current);self.title.setText(a['label']+' · '+a['kind'])
    def launch_gmail(self,ident,url=GMAIL_URL):
        if self.offline:return
        try:open_gmail(ident,url);self.status.setText('Opened '+self.account(ident)['label']+' in its dedicated browser window.')
        except (OSError,RuntimeError,ValueError) as e:QMessageBox.warning(self,'Cannot open Gmail',str(e))
    def open_current_gmail(self):
        if self.current and self.account(self.current)['kind']=='Gmail':self.launch_gmail(self.current)
    def invalidate_web(self,ident,clear_count=False):
        # Navigation cancels outstanding JS callbacks but does not erase a verified
        # count during a reload/SPA route change in the same Outlook mailbox.
        self.web_reports.pop(ident,None);self.pending.pop(ident,None);self.ad_checks.pop(ident,None)
        if clear_count:self.web_badges.pop(ident,None)
    def update_url(self,ident,url):
        if not is_outlook_mail(url.host(),url.path()):
            # Clear on sign-in / external origins. For Outlook Calendar/People,
            # preserve the last Inbox count as stale, not as a fresh web result.
            same_outlook=url.scheme()=='https' and url.host().lower() in OUTLOOK_HOSTS and url.path().startswith(('/calendar/','/people/'))
            self.invalidate_web(ident,clear_count=not same_outlook)
            self.web_reports[ident]={'state':'not-mail'}
        if ident==self.current:self.address.setText(display_url(url))
    def loaded(self,ident,ok):
        if ok:self.poll_web(ident)
        else:self.web_reports[ident]={'state':'page-load-failed'}
        if ident==self.current:self.status.setText('Ready' if ok else 'Page failed to load. Retry, or use Browser / Advanced manager. Organization policy may block embedded sign-in.')
    def go(self,section):
        if not self.current or self.offline:return
        a=self.account(self.current)
        if a['kind']=='Gmail':self.launch_gmail(self.current,{'mail':GMAIL_URL,'calendar':'https://calendar.google.com/','people':'https://contacts.google.com/'}[section])
        else:self.views[self.current].setUrl(QUrl(account_url(a,section)))
    def web_action(self,action):
        if self.current in self.views and not self.offline:getattr(self.views[self.current],action)()
    def external(self):
        if self.current and not self.offline:
            a=self.account(self.current)
            if a['kind']=='Gmail':self.launch_gmail(self.current)
            else:QDesktopServices.openUrl(QUrl(account_url(a)))
    def popup(self,ident):
        dlg=QDialog(self);dlg.setWindowTitle(self.account(ident)['label']+' · Outlook window');dlg.resize(900,700);dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose);l=QVBoxLayout(dlg);url=QLabel();url.setTextFormat(Qt.TextFormat.PlainText);l.addWidget(url);v=MailView(self.profile(ident),self,ident,dlg);v.urlChanged.connect(lambda u:url.setText(display_url(u)));l.addWidget(v);self.popups.setdefault(ident,[]).append(dlg);dlg.finished.connect(lambda _:self.popups[ident].remove(dlg) if dlg in self.popups.get(ident,[]) else None);dlg.show();return v
    def download(self,request):
        name=Path(request.downloadFileName().replace('\\','/')).name or 'attachment';path,_=QFileDialog.getSaveFileName(self,'Save downloaded attachment',str(Path.home()/'Downloads'/name))
        if not path:request.cancel();return
        request.setDownloadDirectory(str(Path(path).parent));request.setDownloadFileName(Path(path).name);request.accept();self.status.setText('Download requested. Scan files before opening.')
    def open_manager(self):
        if self.manager.state()!=QProcess.ProcessState.NotRunning:
            self.status.setText('Advanced manager already running — select its window from the taskbar or tray.');return
        args=launch_args('shell.py','--manager','--bridge',str(self.bridge),*(['--offline'] if self.offline else []));self.manager.start(args[0],args[1:]);self.status.setText('Opening advanced manager · Graph sign-in is separate from web sessions.')
    def manager_finished(self,*_):
        try:self.bridge.unlink(missing_ok=True)
        except OSError:pass
        self.poll_badges();self.status.setText('Advanced manager closed. Web unread counts remain available for loaded mailboxes.')
    def poll_web(self,ident):
        v=self.views.get(ident)
        if self.offline or v is None or self.exiting:return
        url=v.url()
        if url.scheme()!='https' or not is_outlook_mail(url.host(),url.path()):return
        v.page().setLifecycleState(QWebEnginePage.LifecycleState.Active)
        # A hidden Chromium page may be throttled; retry stalled requests without erasing counts.
        now=time.monotonic(); previous=self.pending.get(ident)
        if previous and now-previous[0]<WEB_REQUEST_TIMEOUT:return
        token=(now,uuid.uuid4().hex);self.pending[ident]=token
        check_ads=now-self.ad_checks.get(ident,-1e9)>=5
        if check_ads:self.ad_checks[ident]=now
        def received(result):
            if self.pending.get(ident)!=token:return
            self.pending.pop(ident,None)
            if self.exiting or self.views.get(ident) is not v:return
            current=v.url()
            if current.scheme()!='https' or not is_outlook_mail(current.host(),current.path()):return
            report=decode_report(result);self.web_reports[ident]=report
            count=report['count']
            if count is not None:self.web_badges[ident]=(count,time.monotonic())
            if ident==self.current:
                self.status.setText('Web check: '+report.get('state','unknown')+' · Inbox rows: '+str(report.get('inboxRows',0))+' · Ads hidden: '+str(report.get('adsHidden',0)))
            self.render_badges()
        v.page().runJavaScript(page_script(self.ws.data['block_ads'],check_ads),int(QWebEngineScript.ScriptWorldId.ApplicationWorld.value),received)
    def poll_active(self):
        if self.current:self.poll_web(self.current)
        self.render_badges()
    def poll_badges(self):
        self.badges=read_badges(self.bridge) if self.manager.state()!=QProcess.ProcessState.NotRunning else {}
        for ident in list(self.views):self.poll_web(ident)
        self.render_badges()
    def render_badges(self):
        counts=[];stale_counts=[];values={};now=time.monotonic()
        for a in self.ws.accounts:
            ident=a['id']
            if a.get('kind')=='Gmail':n,source=None,'Gmail unread sync unavailable; open Gmail to see its unread count'
            else:n,source=stable_badge(self.web_badges.get(ident),self.badges,a['email'],now,self.web_reports.get(ident,{}).get('state'))
            if source==STALE_SOURCE:stale_counts.append(n)
            else:counts.append(n)
            values[ident]=(a,n,source)
        for i in range(self.list.count()):
            item=self.list.item(i);ident=item.data(ROLE)
            if ident not in values:continue
            a,n,source=values[ident];badge,kind=stable_sidebar_badge(n,source)
            item.setData(BADGE_ROLE,badge);item.setData(BADGE_KIND_ROLE,kind)
            item.setToolTip(a['label']+' · '+a.get('kind','Outlook')+'\n'+(a['email'] or 'No email label')+'\nInbox unread: '+('Unavailable' if n is None else str(n))+' · '+source+(' · sampled '+str(max(0,int(now-self.web_badges[ident][1])))+'s ago' if ident in self.web_badges and source in (STALE_SOURCE,'Outlook web') else '')+'\nWeb check: '+self.web_reports.get(ident,{}).get('state','not checked'))
        self.summary.setText(summary_text(counts,stale_counts));self.summary.setToolTip('Inbox totals across all accounts, including last-known values. * Some counts are not live. '+str(len(stale_counts))+' last known; '+str(counts.count(None))+' unavailable. Hover an account for details.')
    def settings(self):
        d=QDialog(self);d.setWindowTitle('Workspace settings');l=QVBoxLayout(d);opts={}
        for key,label in [('dark','Dark workspace appearance'),('tray','Hide workspace to system tray when closing'),('startup','Open workspace at Windows sign-in'),('auto_manager','Start advanced manager with workspace'),('block_ads','Block Outlook web advertisements (experimental)'),('preload_mailboxes','Load Outlook mailboxes in background at startup (uses more memory)')]:
            c=QCheckBox(label);c.setChecked(self.ws.data[key]);l.addWidget(c);opts[key]=c
        advanced=QPushButton('Open advanced Outlook manager');advanced.clicked.connect(lambda:d.done(2));l.addWidget(advanced)
        note=QLabel('The advanced manager opens in a separate window and uses separate Microsoft Graph sign-in. Opening it also applies these settings. If Outlook stops loading with ad blocking enabled, turn it off and refresh. Outlook web pages use their own theme settings. For Graph sync and notifications, enable cached reconnect in the advanced manager. Do not enable both v2 and v3 startup entries.');note.setWordWrap(True);l.addWidget(note);buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(d.accept);buttons.rejected.connect(d.reject);l.addWidget(buttons)
        result=d.exec()
        if result:
            try:
                if not self.offline and opts['startup'].isChecked()!=self.ws.data['startup']:startup(opts['startup'].isChecked())
                self.ws.data.update({k:c.isChecked() for k,c in opts.items()});self.save();self.apply_theme();[setattr(x,'enabled',self.ws.data['block_ads'] and not self.offline) for x in self.interceptors.values()];self.ad_checks.clear();self.poll_badges()
                if self.ws.data['preload_mailboxes'] and not self.offline:
                    for index,ident in enumerate(preload_targets(self.ws.accounts,self.current)):
                        QTimer.singleShot(3000*(index+1),lambda i=ident:self.preload(i))
                if result==2:self.open_manager()
            except Exception as e:QMessageBox.warning(self,'Settings',str(e))
    def restore(self):self.showNormal();self.raise_();self.activateWindow()
    def quit(self):self.exiting=True;self.close()
    def closeEvent(self,event):
        if not self.exiting and self.ws.data['tray'] and self.tray.isVisible():event.ignore();self.hide();return
        if self.manager.state()!=QProcess.ProcessState.NotRunning:
            event.ignore();self.exiting=False;QMessageBox.information(self,'Advanced manager running','Exit the advanced mail manager first (Mailbox > Exit or its tray menu), then close Outlook Hub. This avoids interrupting a mailbox operation.');return
        self.exiting=True;self.save();self.tray.hide()
        for ident in list(self.views):
            for w in list(self.popups.get(ident,[])):w.close()
            self.views[ident].stop()
        event.accept();QTimer.singleShot(0,QApplication.instance().quit)

def main():
    app=QApplication(sys.argv);app.setApplicationName('Outlook Hub 3.7');app.setWindowIcon(app_icon());ROOT.mkdir(parents=True,exist_ok=True);lock=QLockFile(str(ROOT/'workspace-v3.lock'))
    if not lock.tryLock(0):QMessageBox.information(None,'Outlook Hub','The workspace is already running. Check your taskbar or system tray.');return 0
    offline='--offline' in sys.argv
    if offline:
        with tempfile.TemporaryDirectory(prefix='outlookhub-preview-') as tmp:
            ws=Workspace(Path(tmp)/'preview.json')
            g=ws.add_group('Projects');h=ws.add_group('Personal');ws.add(new_account('Work Outlook','work@example.test','Outlook',COLORS[0],g,'Work / school'));ws.add(new_account('Personal Outlook','personal@example.test','Outlook',COLORS[1],h));ws.add(new_account('Sample Gmail','gmail@example.test','Gmail',COLORS[2],h))
            w=Window(ws,offline=True);w.show();return app.exec()
    w=Window(Workspace());w.show();return app.exec()

if __name__=='__main__':sys.exit(main())
