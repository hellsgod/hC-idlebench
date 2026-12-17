# SPDX-License-Identifier: GPL-3.0-only
import json
import shutil
import subprocess
import unittest
from unittest.mock import Mock, patch

import desktop
import desktop_drift as drift
import desktop_focus as helper


class TestFocusModes(unittest.TestCase):
    def desk(self):
        d=object.__new__(helper.Desktop)
        d.name,d.service,d.owner='hc','service','kwin'
        d.waiter,d.sequence,d.loop=None,0,Mock()
        d.GLib=Mock()
        d.GLib.Variant=lambda sig,v:v
        d.load=Mock(return_value='/path')
        d.call=Mock()
        d.scripting=Mock()
        return d

    def test_persistent(self):
        d=self.desk()
        def receive(seq,state):
            invocation=Mock()
            invocation.return_value.side_effect=lambda v: receive(seq+1,'changed') if v[0] else None
            params=Mock()
            params.unpack.return_value=(json.dumps([seq,state]),)
            d.next_request('kwin',params,invocation)
        d.call.side_effect=lambda *args:receive(0,'ready')
        with d.session('persistent'):
            for name in desktop.APPS*8:
                self.assertGreaterEqual(d.focus(name),0)
        d.load.assert_called_once()
        d.scripting.assert_called_once_with('unloadScript','s','hc')
        self.assertEqual(d.sequence,16)
        self.assertIsNone(d.waiter)

    def test_handshake_timeout_cleans_up(self):
        d=self.desk()
        with self.assertRaisesRegex(RuntimeError,'handshake'),d.session('persistent'):
            self.fail('no handshake')
        d.scripting.assert_called_once_with('unloadScript','s','hc')

    def test_unexpected_sender(self):
        d=self.desk()
        d.pending=1
        d.next_request('other',Mock(),Mock())
        self.assertIsNone(d.waiter)

    def test_legacy_interval(self):
        d=self.desk()
        d.path=Mock()
        d.scripting.return_value=(7,)
        def callback(*_):
            d.received_ns=7_000_000
            d.result='changed'
        d.call.side_effect=callback
        with patch('desktop_focus.time.monotonic_ns',side_effect=[0,0,4_000_000,8_000_000,9_000_000]):
            with d.session('legacy'):
                self.assertEqual(d.focus('kate'),7)
        self.assertEqual((d.load_ms,d.unload_ms),(4,1))

    def test_timing_envelope(self):
        values={'kate':[1,1,2,2,3,3,4,4],'dolphin':[2]*8,
                'diagnostics':dict(mode='persistent',setup_ms=3,kate_dispatch_ms=2,dolphin_dispatch_ms=2)}
        row=desktop.parse(json.dumps(values),0,4,'persistent')
        self.assertEqual((row['kate_q1_ms'],row['kate_q4_ms']),(1,4))
        with self.assertRaises(ValueError):
            desktop.parse(json.dumps(values),0,4,'legacy')

    def test_rotation_and_ties(self):
        gs=['menu','teo','nap']
        rows=[]
        for i in range(1,4):
            for j,g in enumerate(drift.order(gs,i),1):
                rows.append(dict(run=1,workload='desktop-50',round=i,governor=g,position=j,
                                 kate_median_ms=j,dolphin_median_ms=3))
        trends,positions=drift.summarise(rows)
        self.assertEqual(positions[0][-3:],['3 / 0 / 0',0,'Review'])
        self.assertEqual(positions[1][-3:],['0 / 0 / 0',3,'—'])
        self.assertEqual(drift.order(gs,4),gs[::-1])

    @unittest.skipUnless(shutil.which('node'),'Optional JS runtime')
    def test_kwin_script(self):
        js="""
const assert=require('node:assert');
let calls=[],callback,listener;
function callDBus(service,path,iface,method,message,cb) {
  calls.push(JSON.parse(message)); callback=cb;
}
const windows=['kate','dolphin'].map(caption=>({normalWindow:true,caption}));
const workspace={windowList:()=>windows,windowActivated:{connect:f=>listener=f},
  get activeWindow(){return this.win},set activeWindow(w){this.win=w;listener(w)}};
""" + helper.PERSISTENT.replace('SERVICE','"service"') + """
for(let i=1;i<=480;i++) callback(JSON.stringify([i,i%2?'kate':'dolphin']));
assert.equal(calls.length,481);
assert.deepEqual(calls[0],[0,'ready']);
assert.deepEqual(calls[480],[480,'changed']);
callback('[481,"dolphin"]');callback('[482,"absent"]');callback('');
assert.deepEqual(calls[481],[481,'already']);assert.deepEqual(calls[482],[482,'missing']);
"""
        subprocess.run(['node','-e',js],check=True,timeout=10)

    def test_legacy_quarters(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            d=root/'r01-teo-desktop-0'
            d.mkdir()
            (d/'workload.txt').write_text(json.dumps(dict(kate=[1,2,3,4],dolphin=[5,6,7,8])))
            row=dict(focus_pairs=4,kate_focus_median_ms=2.5,dolphin_focus_median_ms=6.5)
            q=drift.get_quarters(root,{},'teo','desktop-0',1,row)
            self.assertEqual((q['kate_q1_ms'],q['dolphin_q4_ms']),(1,8))
            row['focus_pairs']=6
            self.assertEqual(drift.get_quarters(root,{},'teo','desktop-0',1,row),{})

    def test_process_stat(self):
        import os
        from pathlib import Path
        d=self.desk()
        self.assertIsNone(d.snapshot())
        d.proc=Path('/proc/self/stat')
        start,cpu,rss=d.snapshot()
        self.assertGreater(int(start),0)
        self.assertGreaterEqual(cpu,0)
        self.assertGreater(rss,0)
