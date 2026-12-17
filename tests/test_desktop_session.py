# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch,Mock

import desktop
import desktop_focus
import desktop_session as session


class DesktopSession(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'Optional JS runtime')
    def test_geometry(self):
        js=desktop_focus.POINTER.replace('PROBE_ID','-1').replace('DOLPHIN_TOKEN','"dolphin"').replace('SERVICE','"test"')
        subprocess.run(['node','-e',"""
const assert=require('node:assert');
let workspace={},state;
function callDBus(...args){state=JSON.parse(args.at(-1));}
function probe(){"""+js+""";return state;}
let windows=['kate','dolphin'].map((caption,i)=>({caption,normalWindow:true,
 frameGeometry:{x:-100+i*50,y:50,width:100,height:100}}));
windows[0].frameGeometry={x:-1920,y:0,width:3840,height:1080};
workspace.windowList=()=>windows;
assert.deepStrictEqual(probe(),[-1,'unknown']);
for (let [x,y,status] of [[-100,50,'outside'],[-50,50,'inside'],[1000,600,'outside'],[49,149,'inside'],[50,50,'outside'],
                          [-101,100,'outside'],[10,150,'outside'],[-40,51,'inside']]){
 workspace.cursorPos={x,y};assert.deepStrictEqual(probe(),[-1,status]);
}
windows.push({...windows[1]});
assert.deepStrictEqual(probe(),[-1,'unknown']);
windows.pop();
windows.pop();
assert.deepStrictEqual(probe(),[-1,'unknown']);
"""],check=True)

    def test_dolphin_only(self):
        desk=object.__new__(desktop_focus.Desktop)
        desk.name='test'
        desk.service=':1.0'
        desk.run_script=Mock(return_value='outside')
        self.assertEqual(desk.pointer(),'outside')
        script=desk.run_script.call_args.args[0]
        self.assertIn('test-dolphin',script)
        self.assertNotIn('test-kate',script)
        self.assertNotIn('DOLPHIN_TOKEN',script)

    def test_probe_failure(self):
        desk=object.__new__(desktop_focus.Desktop)
        desk.name='test'
        desk.service=':1.0'
        desk.GLib=Mock(Error=OSError)
        desk.run_script=Mock(side_effect=RuntimeError('timeout'))
        self.assertEqual(desk.pointer(),'unknown')
        self.assertEqual(desk.sequence,0)
        self.assertIsNone(desk.pending)

    def test_flags(self):
        first=dict(run=1,workload='desktop-50',governor='teo',round=1,kate_median_ms=2,
                   dolphin_median_ms=2,kwin_ms_per_switch=10)
        last=dict(first,round=3,kate_median_ms=2.4,dolphin_median_ms=1.61,kwin_ms_per_switch=7)
        self.assertEqual([r[3] for r in session.flags([last,first])],['Kate','KWin CPU'])
        for k,v in [('governor','menu'),('run',2),('workload','desktop-0')]:
            self.assertFalse(list(session.flags([first,dict(last,**{k:v})])))
        self.assertIsNone(session.cpu_ms(dict(kwin_cpu_before_s=20,kwin_cpu_after_s=10,focus_pairs=8)))

    def test_baseline(self):
        cfg=dict(wayland_display='test',focus_mode='persistent',focus_interval='fixed',
                 focus_gc='normal',focus_seed=1404)
        raw=json.dumps(dict(kate=[2]*16,dolphin=[3]*16,trace=dict(gc_mode='normal',
            start_ns=[n*260000000 for n in range(32)],pause_ms=[250]*32,interval='fixed',seed=1404),
            diagnostics=dict(mode='persistent',setup_ms=3,kate_dispatch_ms=2,dolphin_dispatch_ms=3,
                pointer='outside',uptime_s=7200,kwin_age_s=600,kwin_cpu_before_s=1,kwin_cpu_after_s=1.32))).encode()
        with tempfile.TemporaryDirectory() as tmp,patch('desktop.ready') as ready,patch(
                'desktop.versions',return_value=dict(kwin='6.6.1')),patch(
                'desktop.subprocess.check_output',return_value=raw),patch('builtins.print'):
            root=Path(tmp)
            for i in (1,2):
                self.assertEqual(desktop.baseline(root,cfg,'teo'),i)
                self.assertEqual(ready.call_args.args[1:3],(0,8))
            self.assertFalse(list(root.rglob('result.json')))
            info=session.read_baseline(root,1)
            self.assertEqual(info['kwin'],'6.6.1')
            self.assertAlmostEqual(info['kwin_ms_per_switch'],10)
            record=dict(run=1,round=1,workload='desktop-0',governor='teo')
            session.attach(root,{},dict(desktop_session=1,pointer='inside'),record,{})
            self.assertIn('Pointer inside',session.panel([record]))
            out={}
            session.attach(root,dict(public_export=True),dict(desktop_session=1),out,{})
            self.assertFalse(out)

    def test_versions(self):
        with patch('desktop.user_options',return_value={}),patch('desktop.subprocess.run',
                side_effect=[Mock(stdout='plasmashell 6.6.5\n',stderr=''),OSError()]):
            self.assertEqual(desktop.versions('test'),dict(plasma='6.6.5'))
