# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace

import desktop
import desktop_focus as helper
import focus_distribution as dist
import idlebench


class Intervals(unittest.TestCase):
    def test_schedule(self):
        for n in (8,9,120,240):
            self.assertEqual(helper.pauses(n,'fixed',1404),[250]*2*n)
            p=helper.pauses(n,'jitter',1404)
            self.assertEqual(p,helper.pauses(n,'jitter',1404))
            self.assertNotEqual(p,helper.pauses(n,'jitter',1405))
            self.assertTrue(all(200<=ms<=300 for ms in p))
            for i in (0,1):
                self.assertEqual(sum(p[i::2]),250*n)

    def test_trace(self):
        for mode in ('legacy','persistent'):
            for interval in ('fixed','jitter'):
                p=helper.pauses(240,interval,1404)
                desk=Mock(mode=mode,received_ns=0)
                def change(app):
                    desk.received_ns+=300000000
                    return 3.5
                desk.focus.side_effect=change
                trace=[]
                with patch('desktop_focus.time.sleep') as sleep:
                    data=helper.sample(desk,240,schedule=p,trace=trace)
                self.assertEqual(trace,[300000000*i for i in range(480)])
                self.assertEqual([c.args[0] for c in sleep.call_args_list],[v/1000 for v in p])
                data['trace']=dict(start_ns=trace,pause_ms=p,interval=interval,seed=1404)
                data['diagnostics']=dict(mode=mode,**dict.fromkeys(desktop.TIMING,2))
                desktop.parse(json.dumps(data),16,120,mode,interval)
                trace[1]=0
                with self.assertRaises(ValueError):
                    desktop.parse(json.dumps(data),16,120,mode,interval)

    def test_distribution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            folder=root/'r01-menu-desktop-50'
            folder.mkdir()
            raw=json.dumps(dict(kate=[6]*8,dolphin=[4]*6+[6.001,15]))
            (folder/'workload.txt').write_text(raw)
            row=desktop.parse(raw,16,4)
            info=dict(run=1,round=1,governor='menu',workload='desktop-50')
            d=dist.collect(root,{},info,row)
            self.assertEqual(d['slow'],[13,15])
            self.assertEqual(d['dolphin']['bins'][-1],1)
            self.assertIn('2 / 16 (12.50%)',dist.panel([dict(info,distribution=d)]))
            self.assertIsNone(dist.collect(root,{'public_export':True},info,row))
            row['kate_focus_max_ms']=7
            self.assertIsNone(dist.collect(root,{},info,row))

    def test_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'available_governors').write_text('menu teo nap')
            args=SimpleNamespace(config=idlebench.BASE/'config.json',resume=False,
                quick=True,profile=None,wayland_display=None,governors=None,
                workloads='desktop-50',desktop_focus=None,runs=3,reference=None,
                no_inhibit=False,focus_gc='disabled',focus_interval='jitter',focus_mode=None,estimate=False)
            with patch.object(idlebench,'SYS',root),patch('os.geteuid',return_value=0),patch(
                    'idlebench.execute') as execute,patch('builtins.print'):
                idlebench.prepare(args,root,None)
                cfg=execute.call_args.args[1]
                self.assertEqual((cfg['focus_mode'],cfg['focus_interval'],cfg['focus_seed']),('persistent','jitter',1404))
                (root/'manifest.json').write_text(json.dumps(dict(version=idlebench.VERSION,config=cfg)))
                self.assertEqual(cfg['focus_gc'],'disabled')
                args.focus_gc=None
                args.resume=True
                args.quick=False
                args.workloads=args.runs=args.focus_interval=None
                idlebench.prepare(args,root,None)
                self.assertEqual(execute.call_args.args[1],cfg)
