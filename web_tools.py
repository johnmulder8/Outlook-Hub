"""Local Outlook UI helpers. No private APIs, credentials or message content returned."""
import json
OUTLOOK_HOSTS = frozenset({'outlook.live.com','outlook.office.com','outlook.office365.com','outlook.cloud.microsoft'})
AD_HOSTS = ('adnxs.com','doubleclick.net','googlesyndication.com','adform.net','adsrvr.org')

def is_outlook_mail(host, path):
    return host.lower().rstrip('.') in OUTLOOK_HOSTS and (path == '/mail' or path.startswith('/mail/'))

def block_ad_request(first_host, first_path, request_host, main_frame=False):
    host = request_host.lower().rstrip('.')
    return not main_frame and is_outlook_mail(first_host, first_path) and any(host == d or host.endswith('.'+d) for d in AD_HOSTS)

# These selectors identify explicit ad containers, never message subject keywords.
AD_SELECTORS = '''[data-message-ad-id], [data-testid="ad-container"], [data-testid="ad-banner"], [data-testid="ad-row"], [data-testid="ad-sidebar"], [data-testid="ad-slot"], [role="complementary"][aria-label="Advertisement" i], [role="complementary"][aria-label="Advertisements" i], iframe[title="Advertisement" i], iframe[title="Advertisements" i], div[role="complementary"][data-skip-link-name][id] div[id*="-"]:has(> div:not([class]) > div[class] img[src$="/images/ads-olk-icon.png"])'''

# One isolated-world pass. CSSOM properties avoid injected stylesheet restrictions;
# restore the exact prior inline property if the blocker is disabled or a row reused.
_SCRIPT = r'''(() => {
  const report = {version: '3.3', count: null, inboxRows: 0, explicitCounts: 0, adsHidden: 0, state: 'not-mail', pane: 'unchanged'};
  if (location.protocol !== 'https:' || !__HOSTS__.includes(location.hostname) || !/^\/mail(?:\/|$)/.test(location.pathname)) return JSON.stringify(report);
  try {
    const norm = s => (s || '').replace(/[\uE000-\uF8FF]/g,'').replace(/[\s\u200e\u200f\u200b]+/g,' ').trim();
    const text = e => norm(e.innerText);
    const rect = e => e.getBoundingClientRect();
    const visible = e => e.getClientRects().length > 0 && rect(e).width > 0 && rect(e).height > 0 && getComputedStyle(e).visibility !== 'hidden';
    const excluded = e => e.closest('[role="listbox"], [role="grid"], [role="document"], [contenteditable="true"], [role="dialog"]');
    const semantic = e => e.matches('[role="treeitem"], [data-folder-name], [data-testid="folder-row"]');
    const label = e => norm(e.getAttribute('aria-label'));
    const title = e => norm(e.getAttribute('title'));
    const parse = s => {
      const m=norm(s).replace(/^Inbox\s*[,:(–-]?\s*(?:unread(?: messages?)?[: ]+)(?=\d)/i,'Inbox ').match(/^Inbox\s*[,:(\-–]?\s*([0-9][0-9,]*)(?:\s+unread(?:\s+(?:messages?|items?|emails?))?)?\s*\)?$/i);
      if(!m) return null;
      const n=Number(m[1].replace(/,/g,'')); return Number.isSafeInteger(n)&&n>=0?n:null;
    };
    const isInbox = s => /^Inbox$/i.test(s) || parse(s)!==null;
    const labels = [...document.querySelectorAll('div,span,a,button,label,[role="treeitem"],[data-folder-name],[aria-label],[title]')];
    const leafText = e => e.childElementCount===0 ? text(e) : norm([...e.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent).join(' '));
    const peers = new Map();
    const folderNames = /^(?:Sent Items|Sent|Drafts|Junk Email|Deleted Items|Archive|Notes|Conversation History|Favorites)(?:\s+[0-9,]+)?$/i;
    for (const e of labels) {
      const folderName=[leafText(e),label(e),title(e)].find(s=>folderNames.test(s));
      if (!folderName || !visible(e) || excluded(e)) continue;
      for(let p=e.parentElement,d=0;p&&d<8&&p!==document.body;d++,p=p.parentElement){
        if(rect(p).width>Math.min(450,innerWidth*.55)) break;
        if(!peers.has(p)) peers.set(p,new Set());
        peers.get(p).add(folderName.replace(/\s+[0-9,]+$/,'').toLowerCase());
      }
    }
    const leftRow = e => {const r=rect(e);return r.left>=-5&&r.left<Math.min(330,innerWidth*.42)&&r.right<=Math.min(520,innerWidth*.65)&&r.height<=82&&r.width<=420;};
    const folderContext = e => {
      for(let p=e,d=0;p&&d<8&&p!==document.body;d++,p=p.parentElement){
        if ((peers.get(p)?.size||0)>=2) return true;
        if(rect(p).width>Math.min(450,innerWidth*.55)) break;
      }return false;
    };
    const nav = e=>e.closest('[role="tree"],nav,[role="navigation"],[data-testid="folder-pane"],[data-testid="FolderPane"],[aria-label="Folders" i],[aria-label="Folder pane" i],[data-folder-pane]');
    const candidates = []; const rows=new Set();
    // A compact folder button can expose an explicit count in its accessible
    // name even when the text is not rendered. Never use message list rows or
    // the general Mail app icon as the Inbox count.
    const compactFolder = e => e.matches('button,[role="button"],a') &&
      !!e.closest('[role="tree"],[data-testid="folder-pane"],[data-testid="FolderPane"],[aria-label="Folders" i],[aria-label="Folder pane" i],[data-folder-pane]');
    const numeric = s => {
      const m=norm(s).match(/^([0-9][0-9,]*)(?:\s+unread(?:\s+(?:messages?|items?|emails?))?)?$/i);
      if(!m)return null;const n=Number(m[1].replace(/,/g,''));return Number.isSafeInteger(n)?n:null;
    };
    const complete = (row,e,sem,bounded) => !!sem || ((bounded||nav(e))&&leftRow(row)&&rect(row).width>=65&&rect(row).height>=14&&folderContext(row));
    // A real account folder group often contains Junk, Deleted and Archive,
    // unlike Favorites. Only prefer it when the nearest folder group proves it.
    const rank = row => {
      for(let p=row.parentElement,d=0;p&&d<8&&p!==document.body;d++,p=p.parentElement){
        const names=peers.get(p);if(names&&names.size>=2)return [...names].some(n=>/^(?:Junk Email|Deleted Items|Archive)(?:\s|$)/i.test(n))?2:1;
      }return 1;
    };
    for(const e of labels){
      const own=[leafText(e),label(e),title(e),norm(e.getAttribute('data-folder-name'))];
      if(!own.some(isInbox) || !visible(e) || excluded(e)) continue;
      const sem=e.closest('[role="treeitem"],[data-folder-name],[data-testid="folder-row"]');
      const bounded=leftRow(e)&&folderContext(e);
      const compact=compactFolder(e);
      if(!sem&&!nav(e)&&!bounded&&!compact) continue;
      let row=sem||e;
      if(!sem&&!compact){
        // Plain div-based Outlook folder navigation: locate the smallest row containing
        // the Inbox label and its separate badge, before crossing into other folders.
        for(let p=e,d=0;p&&d<6&&p!==document.body;d++,p=p.parentElement){
          if(p!==e && (p.querySelectorAll('[role="treeitem"]').length>1 || (peers.get(p)?.size||0)>0)) break;
          if(p!==e && p===nav(e)) break;
          if(!nav(e)&&!leftRow(p)) break;
          if(rect(p).height>82) break;
          row=p;
          if(parse(text(p))!==null && (rect(p).width>=65 || p===e)) break;
          // With flex children, innerText can concatenate the label and badge.
          if(/^Inbox\s*\d/i.test(text(p)) && rect(p).width>=65) break;
        }
      }
      if(rows.has(row) || !visible(row) || row.closest('[aria-busy="true"]') || row.querySelector('[aria-busy="true"],[role="progressbar"]')) continue;
      rows.add(row);
      const rendered = text(row);
      const confirmed = complete(row,e,sem,bounded) || (leftRow(row)&&folderContext(row)&&rect(row).width>=65&&rect(row).height>=14);
      // Outlook often appends a folder action control (ellipsis) or icon text.
      // Read only visible non-decorative text; don't require the entire row to equal Inbox.
      const parts = [...row.querySelectorAll('*'),row].filter(x=>visible(x)&&!x.closest('svg,[aria-hidden="true"],[role="img"], [data-icon-name]')).map(leafText).filter(Boolean);
      const plainInbox = parts.some(t=>/^Inbox$/i.test(t)) && parts.every(t=>/^Inbox$/i.test(t)||/^[.…⋯·\s]+$/.test(t)||/^(?:More options|More actions)$/i.test(t));
      const visibleCounts = [parse(rendered)].filter(n=>n!==null);
      // A visible badge takes precedence over potentially stale aria/title text.
      for(const child of row.querySelectorAll('span,div,[aria-label],[title]')){
        if(!visible(child))continue;
        const n=numeric(leafText(child));if(n!==null)visibleCounts.push(n);
      }
      const unique = new Set(visibleCounts);
      let count=null;
      if(unique.size===1)count=[...unique][0];
      else if(unique.size===0){
        const attrs=[label(row),title(row),...own].map(parse).filter(n=>n!==null);
        const accessible=new Set();
        for(const child of row.querySelectorAll('[aria-label],[title]')){
          if(!visible(child))continue;
          for(const v of [label(child),title(child)]){const n=numeric(v);if(n!==null)accessible.add(n);}
        }
        // An accessible-only visible badge is still explicit evidence.
        if(accessible.size===1)count=[...accessible][0];
        else if(accessible.size===0&&new Set(attrs).size===1)count=attrs[0];
        else if(accessible.size===0&&!attrs.length&&confirmed&&rect(row).width>=65&&(/^Inbox$/i.test(rendered)||plainInbox))count=0;
      }
      if(count!==null)candidates.push({count,rank:rank(row)});
    }
    const bestRank=Math.max(0,...candidates.map(c=>c.rank));
    const values=new Set(candidates.filter(c=>c.rank===bestRank).map(c=>c.count));
    const positive=[...values].filter(n=>n>0);
    report.inboxRows=rows.size;report.explicitCounts=values.size;
    // In an indistinguishable duplicate folder group, an explicit badge is
    // stronger than an inferred zero; never choose between two positive counts.
    report.count=positive.length===1?positive[0]:positive.length>1?null:values.has(0)?0:null;
    report.state=positive.length>1?'conflicting-counts':report.count!==null?'ok':rows.size?'badge-unrecognized':'folder-not-found';
    // If Outlook unmounts the entire folder pane, no DOM count is available.
    // Only operate a uniquely identified, visible, explicitly labelled pane
    // toggle. Reopen briefly, sample on the next poll, then restore. Never
    // guess a count from the visible (possibly virtualized) message list.
    if(__RECOVER_PANE__){
      const now=Date.now();
      const controls=()=>[...document.querySelectorAll('button,[role="button"]')].filter(e=>visible(e)&&!excluded(e)&&!e.disabled&&e.getAttribute('aria-disabled')!=='true'&&rect(e).left>=-5&&rect(e).left<180&&rect(e).top>=0&&rect(e).top<260).map(e=>{
        const names=[label(e),title(e),text(e)];
        const noun='(?:folder(?:s| pane| panel| list)?|navigation pane|navigation panel)';
        const open=new RegExp('^(?:show|expand|open) (?:the )?'+noun+'$','i');
        const close=new RegExp('^(?:hide|collapse|close) (?:the )?'+noun+'$','i');
        const toggle=new RegExp('^(?:toggle (?:the )?)?'+noun+'$','i');
        let state=names.some(n=>open.test(n))?'closed':names.some(n=>close.test(n))?'open':null;
        const expanded=e.getAttribute('aria-expanded');
        if(!state&&names.some(n=>toggle.test(n))&&['true','false'].includes(expanded))state=expanded==='true'?'open':'closed';
        if(state&&expanded!==null&&expanded!==(state==='open'?'true':'false'))state=null;
        return {e,state};
      }).filter(x=>x.state);
      let recovery=globalThis.__outlookHubPaneRecovery;
      if(!recovery||recovery.body!==document.body){
        recovery={body:document.body,next:0,active:null};globalThis.__outlookHubPaneRecovery=recovery;
      }
      if(!globalThis.__outlookHubPaneUserGuard){
        const stop=e=>{const r=globalThis.__outlookHubPaneRecovery;if(e.isTrusted&&r&&r.active){r.active=null;r.next=Date.now()+60000;}};
        document.addEventListener('pointerdown',stop,true);document.addEventListener('keydown',stop,true);
        globalThis.__outlookHubPaneUserGuard=true;
      }
      if(recovery.active){
        const a=recovery.active;
        if(report.count!==null||now-a.started>=8000){
          const candidates=controls().filter(x=>x.state==='open');
          // Only restore the original control or its uniquely identified
          // replacement in the same toolbar location.
          const match=candidates.filter(x=>x.e===a.control|| (Math.abs(rect(x.e).left-a.left)<8&&Math.abs(rect(x.e).top-a.top)<8));
          recovery.active=null;
          if(match.length===1){match[0].e.click();report.pane='restored';}
          else report.pane='restore-unverified';
        }else report.pane='sampling';
      }else if(report.count===null&&report.state!=='conflicting-counts'&&now>=recovery.next&&!document.querySelector('[role="dialog"][aria-modal="true"]')&&!document.activeElement?.closest('input,textarea,[contenteditable="true"],[role="textbox"]')){
        const candidates=controls().filter(x=>x.state==='closed');
        if(candidates.length===1){
          const e=candidates[0].e,r=rect(e);
          recovery.next=now+60000;recovery.active={control:e,left:r.left,top:r.top,started:now};
          e.click();report.pane='opening';
        }
      }
    }
    if(!__CHECK_ADS__){report.adsHidden=(globalThis.__outlookHubAdNodes||new Map()).size;return JSON.stringify(report);}
    // Collect ads before hiding. Restore first to avoid stale hiding when Outlook
    // recycles DOM nodes (or when the switch is turned off).
    const old=globalThis.__outlookHubAdNodes||new Map();
    for(const [e,prior] of old){ if(e.style.getPropertyValue('display')==='none'&&e.style.getPropertyPriority('display')==='important'){if(prior[0])e.style.setProperty('display',prior[0],prior[1]);else e.style.removeProperty('display');} }
    old.clear();globalThis.__outlookHubAdNodes=old;
    if(__BLOCK__){
      const targets=new Set(document.querySelectorAll(__AD_SELECTORS__));
      // First-party upgrade banner in the screenshot: require the explicit Ad
      // badge, the exact Microsoft sender and the exact upgrade heading together.
      for(const e of labels){
        if(leafText(e)!=='Ad'||!visible(e))continue;
        for(let p=e.parentElement,d=0;p&&d<8&&p!==document.body;d++,p=p.parentElement){
          const r=rect(p);if(r.height>100)break;
          // A collapsed folder pane moves the first-party ad row left.
          if(r.width<180||r.left<0)continue;
          const leaves=[...p.querySelectorAll('span,div,strong,b,[aria-label]')].map(leafText);
          if(leaves.includes('Microsoft Outlook')&&leaves.includes('Upgrade Your Account')){targets.add(p);break;}
        }
      }
      // Outlook's anti-ad-block placeholder: require both distinctive phrases and
      // the right-hand narrow rail. Do not hide reading panes or message rows.
      for(const e of labels){
        const s=leafText(e);if(!/^(?:It looks like you['’]re using an ad blocker\.?)/i.test(s))continue;
        let chosen=null;
        for(let p=e,d=0;p&&d<9&&p!==document.body;d++,p=p.parentElement){
          const r=rect(p);if(r.width>Math.min(330,innerWidth*.38)||r.left<innerWidth*.65)break;
          const t=text(p);
          if(/It looks like you['’]re using an ad blocker/i.test(t)&&/Ad-Free Outlook/i.test(t)&&r.height>=70&&!p.closest('[role="listbox"],[role="grid"],[role="document"],[contenteditable="true"]')&&!p.querySelector('[role="listbox"],[role="grid"],[role="document"],[contenteditable="true"],textarea,[role="tree"]')&&!/\b(?:Reply all|Forward|New mail)\b/i.test(t))chosen=p;
        }
        if(chosen)targets.add(chosen);
      }
      for(const e of targets){if(!e.isConnected||!visible(e))continue;old.set(e,[e.style.getPropertyValue('display'),e.style.getPropertyPriority('display')]);e.style.setProperty('display','none','important');}
      report.adsHidden=old.size;
    }
    return JSON.stringify(report);
  }catch(e){report.state='script-error';report.error=e.name||'Error';return JSON.stringify(report);}
})()'''

def page_script(block_ads, check_ads=True, recover_pane=False):
    return (_SCRIPT.replace('__HOSTS__',json.dumps(sorted(OUTLOOK_HOSTS)))
            .replace('__BLOCK__','true' if block_ads else 'false')
            .replace('__CHECK_ADS__','true' if check_ads else 'false')
            .replace('__RECOVER_PANE__','true' if recover_pane else 'false')
            .replace('__AD_SELECTORS__',json.dumps(AD_SELECTORS)))

def decode_report(value):
    """Qt callback returns a JSON string, not a JS object or an ambiguous number."""
    try:
        d=json.loads(value) if isinstance(value,str) else None
    except (ValueError,TypeError):d=None
    if not isinstance(d,dict) or d.get('version')!='3.3':return {'count':None,'state':'no-script-result','inboxRows':0,'explicitCounts':0,'adsHidden':0}
    count=d.get('count'); d['count']=count if type(count) is int and 0<=count<=9007199254740991 and d.get('state')=='ok' else None
    return d

def choose_badge(web, graph, email, now, max_age=45):
    if web is not None:
        count, timestamp = web
        if type(count) is int and count >= 0 and 0 <= now-timestamp <= max_age:return count, 'Outlook web'
    n=graph.get(email.strip().casefold()) if email else None
    if type(n) is int and n>=0:return n,'Microsoft Graph (matched email)'
    return None,'Not available; expand Outlook folder pane if automatic recovery cannot identify its control'


def sidebar_badge(count):
    """Separate presentation: known zero is not an unknown sample."""
    if type(count) is not int or count<0:return '', 'unknown'
    if count==0:return '', 'zero'
    return ('999+' if count>999 else str(count)), 'positive'


# Fixed for all views: changing the selected account must not age a sample.
WEB_FRESH_SECONDS = 20
WEB_REQUEST_TIMEOUT = 12
STALE_SOURCE = 'Last known Outlook web count (not live)'

def stable_badge(web, graph, email, now, report_state=None):
    """Keep verified samples during transient DOM failures/hidden-page throttling.

    Prefer a valid Graph fallback to an aged web sample. Explicit zero is a
    successful sample. Non-mail navigation may retain a last-known value only
    if the window has independently verified that it is still an Outlook view.
    """
    current = web if report_state in (None, 'ok') else None
    count, source = choose_badge(current, graph, email, now, max_age=WEB_FRESH_SECONDS)
    if count is not None:
        return count, source
    if web is not None:
        count, timestamp = web
        if type(count) is int and count >= 0 and 0 <= now-timestamp:
            return count, STALE_SOURCE
    return None, source

def stable_sidebar_badge(count, source):
    return sidebar_badge(count)
