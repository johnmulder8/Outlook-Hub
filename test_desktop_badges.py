import ast, io, json, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from PIL import Image
from icon_badges import unread_state, icon_png, overlay_ico, render_icon, SIZES
from windows_taskbar import set_overlay, taskbar_message, is_taskbar_message
from workspace import Workspace

class IconPolicy(unittest.TestCase):
    def test_total_includes_last_known_and_marks_unknown(self):
        state=unread_state([2,None,0],[3]);self.assertEqual((state.total,state.label,state.stale,state.unavailable),(5,'5',1,1));self.assertIn('1 last known, 1 unavailable',state.tooltip)
    def test_confirmed_zero_unknown_and_no_accounts(self):
        self.assertEqual(unread_state([0]).label,'');self.assertEqual(unread_state([None]).label,'');self.assertIn('pending',unread_state([None]).tooltip);self.assertIn('No accounts',unread_state([]).tooltip)
    def test_cap_does_not_change_exact_total(self):
        self.assertEqual(unread_state([99]).label,'99');s=unread_state([100,120]);self.assertEqual(s.label,'99+');self.assertIn('220',s.tooltip)
    def test_invalid_samples_not_counted(self):
        s=unread_state([True,-1,None,5.5],[2]);self.assertEqual((s.total,s.unavailable),(2,4))
    def test_icons_at_all_sizes(self):
        for size in SIZES:
            for label in ('1','12','99+'):
                with Image.open(io.BytesIO(icon_png(label,size))) as im:
                    self.assertEqual(im.size,(size,size));self.assertTrue(any(r>140 and g<100 and b<125 and a>200 for r,g,b,a in im.getdata()))
            self.assertNotEqual(icon_png('1',size),icon_png('',size))
    def test_overlay_ico_sizes_and_transparency(self):
        with Image.open(io.BytesIO(overlay_ico('8'))) as im:
            self.assertEqual(im.ico.sizes(),{(16,16),(32,32)});self.assertLess(im.convert('RGBA').getpixel((0,0))[3],128)
    def test_nonwindows_noop(self):
        import sys
        if sys.platform!='win32':self.assertFalse(set_overlay(0,'1','test'));self.assertEqual(taskbar_message(),0);self.assertFalse(is_taskbar_message(0,0))
    def test_old_auto_manager_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'workspace.json';p.write_text(json.dumps({'accounts':[],'auto_manager':True,'dark':False}));ws=Workspace(p);self.assertNotIn('auto_manager',ws.data);self.assertFalse(ws.data['dark']);ws.save();self.assertNotIn('auto_manager',json.loads(p.read_text()))

class Integration(unittest.TestCase):
    def test_desktop_updates_only_on_change_and_clears(self):
        shell=ast.parse(Path(__file__).with_name('shell.py').read_text());window=next(x for x in shell.body if isinstance(x,ast.ClassDef) and x.name=='Window');method=next(x for x in window.body if isinstance(x,ast.FunctionDef) and x.name=='update_desktop_badges');events=[]
        ns={'badged_icon':lambda label:'icon:'+label,'app_icon':lambda:'base','set_overlay':lambda hwnd,label,tip:events.append(('overlay',label)) or True}
        exec(compile(ast.Module(body=[method],type_ignores=[]),'shell.py','exec'),ns)
        w=SimpleNamespace(icon_state=None,icon_label=None,tray=None,taskbar_ready=False,winId=lambda:123,setWindowIcon=lambda icon:events.append(('window',icon)))
        update=ns['update_desktop_badges'];update(w,unread_state([5]));self.assertEqual(events,[])
        w.tray=SimpleNamespace(setToolTip=lambda t:events.append(('tip',t)),setIcon=lambda i:events.append(('tray',i)))
        update(w,w.icon_state,True);self.assertIn(('window','icon:5'),events);w.taskbar_ready=True;update(w,w.icon_state,True);self.assertIn(('overlay','5'),events);self.assertEqual(events[-1],('window','base'))
        before=len(events);update(w,unread_state([5]));self.assertEqual(len(events),before)
        update(w,unread_state([0]));self.assertIn(('overlay',''),events);self.assertIn(('tray','icon:'),events)
    def test_manager_not_exposed_or_autostarted(self):
        shell=ast.parse(Path(__file__).with_name('shell.py').read_text());window=next(x for x in shell.body if isinstance(x,ast.ClassDef) and x.name=='Window');self.assertFalse(any(isinstance(x,ast.FunctionDef) and x.name=='open_manager' for x in window.body));self.assertNotIn('auto_manager',ast.unparse(window));self.assertNotIn('Advanced manager',ast.unparse(window))
if __name__=='__main__':unittest.main()
