# SPDX-License-Identifier: GPL-3.0-only
import gc
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import desktop
import desktop_focus as helper
import focus_gc
import idlebench


class FocusGC(unittest.TestCase):
    def test_gc_restore(self):
        enabled=gc.isenabled()
        callbacks=list(gc.callbacks)
        try:
            for initial in (True,False):
                for mode in desktop.GC_MODES:
                    (gc.enable if initial else gc.disable)()
                    with self.assertRaises(InterruptedError),helper.track_gc(mode) as events:
                        self.assertEqual(gc.isenabled(),initial if mode=='normal' else mode=='trace')
                        gc.collect(0)
                        raise InterruptedError()
                    self.assertEqual(bool(events),mode!='normal')
                    self.assertEqual(gc.isenabled(),initial)
                    self.assertEqual(gc.callbacks,callbacks)
        finally:
            (gc.enable if enabled else gc.disable)()

    def test_clipping(self):
        data={'kate':[8],'dolphin':[6]}
        trace=dict(start_ns=[0,20000000],gc_mode='trace',gc_events=[
            [-1000000,1000000,0],[7000000,10000000,1],[10000000,20000000,0],
            [21000000,22000000,2],[26000000,27000000,0]])
        result=focus_gc.analyse(trace,data,'trace')
        self.assertEqual((result['slow_ns'],result['total_ns']),(2000000,3000000))
        self.assertEqual([h['position'] for h in result['hits']],[1,2])
        record=dict(run=1,workload='desktop-50',round=1,governor='teo',gc=result,gc_mode='trace')
        self.assertIn('Overlapping activations',focus_gc.panel([record]))
        with tempfile.TemporaryDirectory() as d:
            focus_gc.write([record],Path(d))
            self.assertIn('trace,5,1,1,1,1,2000000,3000000',(Path(d)/'desktop-gc.csv').read_text())

    def test_missing_and_invalid(self):
        data={'kate':[2],'dolphin':[2]}
        self.assertIsNone(focus_gc.analyse({'gc_mode':'normal'},data,'normal'))
        for events in (None,[[1,0,1]],[[0,1,3]],[[True,2,0]],[[0,4,0],[2,6,2]]):
            with self.assertRaises(ValueError):
                focus_gc.analyse(dict(gc_mode='trace',start_ns=[0,3000000],gc_events=events),data,'trace')

    def test_intervals(self):
        for key,ms in [('short',125),('long',500)]:
            self.assertEqual(helper.pauses(120,key,1),[ms]*240)
            c=dict(duration=60,focus_interval=key,rounds=1,warmup=15,rest=5)
            self.assertAlmostEqual(idlebench.estimate(c,['teo'],['desktop-50']),41.4+272*ms/1000)

    def test_helper_integration(self):
        class Desk:
            mode='persistent'
            def focus(self,app):
                import time
                self.dispatch_ns=time.monotonic_ns()
                gc.collect(0)
                self.received_ns=time.monotonic_ns()
                return (self.received_ns-self.dispatch_ns)/1e6
        for mode in desktop.GC_MODES:
            trace,origin=[],[]
            pauses=helper.pauses(8,'short',1404)
            with patch('desktop_focus.time.sleep'),helper.track_gc(mode) as events:
                data=helper.sample(Desk(),8,schedule=pauses,trace=trace,origin_ns=origin)
            t=dict(start_ns=trace,pause_ms=pauses,interval='short',seed=1404,gc_mode=mode)
            if mode!='normal':
                t['gc_events']=[[a-origin[0],b-origin[0],g] for a,b,g in events]
                self.assertEqual(len(focus_gc.analyse(t,data,mode)['hits']),16)
            data['trace']=t
            desktop.parse(json.dumps(data),0,4,interval='short',gc_mode=mode)
