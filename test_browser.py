"""Optional synthetic DOM regression tests: pip install playwright; playwright install chromium."""
import json, os
from playwright.sync_api import sync_playwright
from web_tools import page_script

CASES=[
('semantic count','<nav><div role="treeitem"><span title="Inbox">Inbox</span> <span>1</span></div></nav>',1),
('aria count','<div role="treeitem" aria-label="Inbox, 12 unread messages">Inbox</div>',12),
('split siblings','<nav><div><span title="Inbox">Inbox</span> <span>7</span></div></nav>',7),
('zero','<nav><div role="treeitem">Inbox</div></nav>',0),
('duplicates','<nav><div role="treeitem">Inbox</div><div role="treeitem">Inbox 2</div></nav>',2),
('conflict','<nav><div role="treeitem">Inbox 2</div><div role="treeitem">Inbox 5</div></nav>',None),
('message excluded','<div role="grid"><div role="row">Inbox 22</div></div>',None),
('hidden row','<nav><div style="display:none" role="treeitem">Inbox 5</div></nav>',None),
('loading','<nav aria-busy="true"><div role="treeitem">Inbox</div></nav>',None),
('no folders','<main>Sign in</main>',None),
('comma count','<nav><div role="treeitem">Inbox 1,234</div></nav>',1234),
('plain div Outlook screenshot','''<div style="width:220px;margin-left:50px"><div>Favorites</div><div style="display:flex;justify-content:space-between;height:34px"><span>Inbox</span><span>1</span></div><div>Sent Items</div><div>Drafts</div><div style="display:flex;justify-content:space-between;height:34px"><span>Inbox</span><span>1</span></div><div>Junk Email</div><div>Deleted Items</div></div>''',1),
('plain folder inside main','<main><div style="width:220px;margin-left:50px"><div style="display:flex;justify-content:space-between;height:34px"><span>Inbox</span><span>1</span></div><div>Sent Items</div><div>Drafts</div></div></main>',1),
('plain div no count','''<div style="width:220px;margin-left:50px"><div>Favorites</div><div style="display:flex;height:34px"><span>Inbox</span></div><div>Sent Items</div><div>Drafts</div></div>''',0),
('unrelated plain text','<div style="margin-left:450px;width:300px"><span>Inbox</span><span>1</span><div>Drafts</div><div>Sent Items</div></div>',None),
]
AD='''<div style="display:flex;width:1100px;margin-left:60px"><div style="width:170px">Folders</div><div id="mail" style="flex:1"><div id="promo" style="display:flex;height:38px;align-items:center;gap:10px"><span>Microsoft Outlook</span><span>Ad</span><span>Upgrade Your Account</span><span>Get premium</span></div><div id="genuine" role="row">Microsoft Outlook Upgrade Your Account</div></div><div id="rail" style="width:165px;height:450px"><div style="height:90px">icon</div><div>It looks like you're using an ad blocker. To maximize the space in your inbox, sign up for <a>Ad-Free Outlook</a>.</div><span>Ad</span></div></div>'''
def main():
 with sync_playwright() as p:
    opts={'executable_path':os.environ['CHROMIUM_PATH']} if os.environ.get('CHROMIUM_PATH') else {}
    browser=p.chromium.launch(headless=True,**opts);page=browser.new_page(viewport={'width':1200,'height':800})
    def run(enabled=True,host='outlook.live.com'):
        return json.loads(page.evaluate('(function(location){return '+page_script(enabled)+'})({protocol:"https:",hostname:'+repr(host)+',pathname:"/mail/0/"})'))
    for name,body,expected in CASES:
        page.set_content(body);d=run();assert d['count']==expected,(name,d,expected);print('PASS',name)
    page.set_content(AD);d=run();assert d['adsHidden']==2,d
    assert page.locator('#promo').is_hidden() and page.locator('#rail').is_hidden() and page.locator('#genuine').is_visible();print('PASS screenshot-style promo and rail hidden; genuine mail preserved')
    assert page.locator('#mail').bounding_box()['width']>800;print('PASS reclaimed ad rail space in flex layout')
    d=run(False);assert page.locator('#promo').is_visible() and page.locator('#rail').is_visible();print('PASS toggle restores original display')
    assert run(True,'login.live.com')['state']=='not-mail' and page.locator('#promo').is_visible();print('PASS login origin excluded')
    page.set_content('<div data-message-ad-id="x">Ad</div><div data-testid="ad-sidebar">Ad</div><div role="row">A genuine message</div>');d=run();assert d['adsHidden']==2;print('PASS explicit ad markers')
    page.set_content('<nav><div role="treeitem">Inbox 1</div></nav>');assert run()['count']==1;page.locator('[role="treeitem"]').evaluate('(e)=>e.textContent="Inbox"');assert run()['count']==0;print('PASS live count updates to zero')
    # Regression: Outlook may render the whole row as the label (not a child span).
    page.set_content('<div style="width:205px;margin-left:48px"><div id="inbox" style="height:36px;display:flex;align-items:center;justify-content:space-between">Inbox<span id="badge">2</span></div><div>Sent Items</div><div>Drafts</div></div>')
    d=run();assert d['count']==2,d;page.locator('#badge').evaluate('(e)=>e.remove()');d=run();assert d['count']==0,d
    page.locator('#inbox').evaluate('(e)=>{const b=document.createElement("span");b.textContent="1";e.append(b)}');assert run()['count']==1;print('PASS direct full-width Inbox row: 2 → 0 → 1')
    page.set_content('<div style="width:210px;margin-left:50px"><section><div style="height:35px">Inbox 2</div><div>Sent Items</div><div>Drafts</div></section><section><div style="height:35px" id="primary">Inbox</div><div>Junk Email</div><div>Deleted Items</div><div>Archive</div></section></div>')
    d=run();assert d['count']==0,d;page.locator('#primary').evaluate('(e)=>e.textContent="Inbox 1"');assert run()['count']==1;print('PASS verified main Inbox overrides stale Favorites badge')
    page.set_content('<nav><div role="treeitem"><span>Inbox</span><span role="status">2</span></div></nav>');assert run()['count']==2;page.locator('[role="status"]').evaluate('(e)=>e.style.display="none"');assert run()['count']==0;print('PASS status badge hidden on read becomes zero')
    page.set_content('<nav><div role="treeitem" aria-label="Inbox, 5 unread messages"><span>Inbox</span><span>1</span></div></nav>');assert run()['count']==1;print('PASS rendered count overrides stale accessibility label')
    page.set_content('<div style="width:210px;margin-left:50px"><div style="height:36px">Inbox</div></div>');assert run()['count'] is None;print('PASS standalone unverified Inbox not interpreted as zero')
    page.set_content('<div style="width:205px;margin-left:48px"><div style="height:36px" aria-label="Inbox, 3 unread messages">Inbox</div><div>Sent Items</div><div>Drafts</div></div>');assert run()['count']==3;print('PASS plain row accessible count not mistaken for zero')
    page.set_content('<nav><div role="treeitem"><span>Inbox</span><span style="display:inline-block;width:12px;height:12px" aria-label="2 unread"></span></div></nav>');assert run()['count']==2;print('PASS visible accessible-only badge')
    page.set_content(AD);assert run()['adsHidden']==2
    d=json.loads(page.evaluate('(function(location){return '+page_script(True,False)+'})({protocol:"https:",hostname:"outlook.live.com",pathname:"/mail/0/"})'));assert d['adsHidden']==2 and page.locator('#promo').is_hidden() and page.locator('#rail').is_hidden();print('PASS fast unread-only sample preserves ad hiding')
    page.set_content("""<meta http-equiv="Content-Security-Policy" content="style-src 'none'"><div data-message-ad-id="csp">Ad</div>""");assert run()['adsHidden']==1 and page.locator('[data-message-ad-id]').is_hidden();print('PASS CSSOM hide with restrictive style CSP')
    # Outlook can leave icon/action controls beside the Inbox label when its badge disappears.
    page.set_content('''<div style="width:210px;margin-left:50px"><section><div style="height:36px;display:flex;align-items:center;gap:8px"><span aria-hidden="true">&#xf123;</span><div><span>Inbox</span></div><span id="n">2</span><button aria-label="More options">⋯</button></div><div>Junk Email</div><div>Deleted Items</div><div>Archive</div></section></div>''')
    assert run()['count']==2;page.locator('#n').evaluate('(e)=>e.remove()');d=run();assert d['count']==0,d;print('PASS nested Outlook row with decorative icon and action control transitions 2 to 0')
    page.set_content('<nav><div role="treeitem" aria-label="Inbox, unread: 3">Inbox</div></nav>');assert run()['count']==3;print('PASS unread-first accessible label')
    page.set_content('<nav><div role="treeitem"><span>Inbox</span><span>Loading…</span></div></nav>');assert run()['count'] is None;print('PASS unknown trailing content is not zero')
    page.set_content('<nav><div role="treeitem"><i>&#xf123;</i><span>Inbox</span><button>⋯</button></div></nav>');assert run()['count']==0;print('PASS decorative icon font glyph is not unread evidence')
    browser.close()
if __name__=='__main__':main()
