# SPDX-License-Identifier: GPL-3.0-only
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import time
import unittest
from unittest.mock import patch

import desktop_light as light
import everyday as daily
import export_results
import idlebench
import multitasking as multi
import report
import stability
import tui
from test_everyday import simulate_day


def trace(events,check=False):
    tasks=[]
    for j,e in enumerate(events):
        if e['action'] in ('activate','launch'):
            e['sync_ms']=.5
            tasks.append((e['start_ms']-.4,j))
    periodic=multi.CHECK_PERIODIC if check else multi.PERIODIC
    tasks.extend((i*1200+.01,None) for i in range(periodic))
    spans=[]
    targets=[]
    for start,idx in sorted(tasks):
        if idx is not None:
            targets.append([len(spans),idx,start+.1])
        spans.append([start,start+(.8 if idx is not None else .05)])
    return dict(version=multi.VERSION,bytes_verified=len(spans)*multi.BLOCK,cpu_ms=1,
                spans_ms=spans,targets=targets)


def short():
    events=[dict(action=a,start_ms=i*200+100,elapsed_ms=2)
            for i,a in enumerate(['launch']*4+['activate']*3)]
    return trace(events,True),events


class Multitasking(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def test_intersections(self):
        data,events=short()
        result=multi.metrics(data,events,6000,True)
        self.assertEqual(result['multi_focus_overlap'],3)
        self.assertEqual(result['multi_launch_overlap'],4)
        self.assertEqual(result['multi_sync_ms'],3.5)
        self.assertEqual(result['multi_late'],0)
        data['spans_ms'][-1][-1]=5000
        self.assertEqual(multi.metrics(data,events,6000,True)['multi_late'],1)

    def test_periodic_cannot_cover_target_miss(self):
        data,events=short()
        events[5].update(start_ms=1200,sync_ms=100.5)
        result=multi.metrics(data,events,6000,True)
        self.assertEqual(result['multi_missed'],1)
        self.assertEqual(result['multi_focus_overlap'],2)

    def test_invalid_target(self):
        for idx,value in [(0,999),(1,4),(2,100.2)]:
            data,events=short()
            data['targets'][0][idx]=value
            with self.assertRaises(ValueError):
                multi.metrics(data,events,6000,True)

    def test_reject_invalid_work(self):
        for span in ([1,2],[5090,5080],[5001,8000],[5000,float('nan')]):
            data,events=short()
            data['spans_ms'][-1]=span
            with self.assertRaises(ValueError):
                multi.metrics(data,events,6000,True)
        with self.assertRaises(ValueError):
            multi.metrics(*short(),110000,False)

    @unittest.skipIf(os.geteuid()==0,'The helper runs unprivileged')
    def test_worker_and_cancellation(self):
        daily.prepare(self.root,'test','brave')
        with multi.prepared(self.root,True) as proc:
            origin=time.monotonic_ns()
            multi.start(proc,origin)
            events=[]
            for i,a in enumerate(['launch']*4+['activate']*3):
                requested=time.monotonic_ns()
                multi.trigger(proc,i)
                now=time.monotonic_ns()
                events.append(dict(action=a,start_ms=(now-origin)/1e6,
                                   sync_ms=(now-requested)/1e6,elapsed_ms=.001))
                time.sleep(.002)
            proc.wait(timeout=10)
            data=multi.collect(proc)
            self.assertEqual(multi.metrics(data,events,20000,True)['multi_mib'],44)
        with multi.prepared(self.root,False) as proc:
            multi.start(proc,time.monotonic_ns())
        self.assertIsNotNone(proc.poll())

    def test_protocol(self):
        data=simulate_day(self.root)
        with self.assertRaises(ValueError):
            light.parse(json.dumps(data),1,'socket',browser='brave',multitask=True)
        data['background']=trace(data['events'])
        with self.assertRaises(ValueError):
            light.parse(json.dumps(data),1,'socket',browser='brave')

    def test_tui_and_estimate(self):
        (self.root/'config.json').write_text('{"governors":["teo"]}')
        gov=self.root/'available_governors'
        gov.write_text('teo')
        for mode,works in [(7,[multi.WORK]),(9,light.BROWSER_WORKS),(11,light.WORKS)]:
            with patch.multiple(tui,BASE=self.root,SYS=self.root,GOV=gov),patch('desktop.resolve_display',return_value='wayland-1'),patch(
                    'tui.menu',side_effect=[0,8,0,mode,7,9,0]):
                args=tui.setup(None)
            self.assertEqual(args[args.index('--workloads')+1],','.join(works))
            with patch.multiple(idlebench,SYS=self.root,GOV=gov),patch.object(
                    sys,'argv',['idlebench.py',*args,'--estimate']),patch('builtins.print') as output:
                idlebench.main()
            self.assertIn(f'{len(works)*3} measurements',output.call_args.args[0])
        self.assertFalse(any(multi.WORK in x for x in idlebench.PROFILE_WORK.values()))

    def test_desktop_check(self):
        with patch('idlebench.os.geteuid',return_value=1000),patch('everyday.browser',return_value='brave'),patch(
                'desktop_light.smoke') as run,patch.object(sys,'argv',['idlebench.py','--check-desktop-multitasking',
                '--wayland-display','wayland-1']),patch('builtins.print'):
            idlebench.main()
        run.assert_called_once_with('wayland-1','auto','brave','gtk',True)

    def test_report_and_public_export(self):
        cfg=dict(workloads=light.BROWSER_WORKS,profile='quick',rounds=1,duration=60,light_backend='socket',
                 light_version=2,everyday_toolkit='gtk',everyday_browser='brave',everyday_version=daily.VERSION,
                 multitasking=multi.config())
        manifest=dict(config=cfg,kernel='test',driver='acpi_idle',version=idlebench.VERSION,governors=['teo','menu'])
        (self.root/'manifest.json').write_text(json.dumps(manifest))
        for g in manifest['governors']:
            for work in light.BROWSER_WORKS:
                d=self.root/f'r01-{g}-{work}'
                d.mkdir()
                raw=simulate_day(self.root)
                raw['events'][-1]['start_ms']+=5000
                raw['elapsed_ms']+=5000
                if work==multi.WORK:
                    raw['background']=trace(raw['events'])
                row=light.parse(json.dumps(raw),1,'socket',browser='brave',multitask=work==multi.WORK)
                row.update(workload=work,round=1,governor=g,ts_PkgWatt=11 if work==multi.WORK else 10)
                (d/'result.json').write_text(json.dumps(row))
        html=report.generate(self.root).read_text()
        for phrase in ['Desktop Everyday summary','Desktop Multitasking summary','Background compression','Targeted overlap','Focus by destination · change','Application launch · change','+1.000','12/12']:
            self.assertIn(phrase,html)
        self.assertNotIn('<h2>Overall scores',html)
        metrics=stability.analyse([self.root])['metrics']
        self.assertFalse(any(m['scored'] for m in metrics))
        self.assertTrue(any(m['metric']=='multi_jobs' for m in metrics))
        archive=self.root/'public.tar.gz'
        export_results.export(self.root,archive)
        with tarfile.open(archive) as f:
            result=json.load(f.extractfile('idlebench-results/r01-teo-desktop-multitasking/result.json'))
            self.assertEqual(result['multi_mib'],384)
            self.assertIn('light_switch_12_ms',result)

    def test_paired_differences_and_guardrails(self):
        from light_summary import background_comparison
        rows=[]
        for i,(baseline,loaded) in enumerate([(1,2),(5,6),(8,4)],1):
            for workload,watts in zip(light.BROWSER_WORKS,(baseline,loaded)):
                rows.append(dict(governor='menu',workload=workload,round=i,ts_PkgWatt=watts,
                                 multi_jobs=multi.JOBS,light_focus_kate_ms=2,light_focus_dolphin_ms=2,
                                 light_focus_browser_ms=2))
        self.assertIn('+1.000',background_comparison(rows,['menu'],3))
        self.assertIn('withheld',background_comparison(rows[:-1],['menu'],3))
        rows[-1]['multi_late']=1
        self.assertIn('withheld',background_comparison(rows,['menu'],3))

    def test_coverage_warning_and_paired_suppression(self):
        from light_summary import coverage,background_comparison
        row=dict(governor='teo',round=1,workload=multi.WORK,multi_jobs=96,multi_periodic_jobs=80,
                 multi_targeted_jobs=16,multi_launch_overlap=4,multi_focus_overlap=11,multi_missed=1)
        html=coverage([row],['teo'],1)
        self.assertIn('11/12 (91.7%)',html)
        self.assertIn('Incomplete targeted overlap',html)
        base=dict(governor='teo',round=1,workload=daily.WORK)
        self.assertIn('withheld',background_comparison([base,row],['teo'],1,True))
        self.assertNotIn('withheld',background_comparison([base,row],['teo'],1,False))

    def test_failed_acknowledgement(self):
        with patch('multitasking.select.select',return_value=([1],[],[])):
            worker=unittest.mock.Mock()
            worker.stdout.read.return_value=b'\x02'
            with self.assertRaises(RuntimeError):
                multi.trigger(worker,3)

    def test_duration_and_collision(self):
        data,events=short()
        data['spans_ms'][0][1]=80
        events[0]['sync_ms']=25
        result=multi.metrics(data,events,6000,True)
        self.assertEqual(result['multi_collisions'],1)
        self.assertEqual(result['multi_slow_sync'],1)
        self.assertEqual(result['multi_slow_focus'],0)
        self.assertEqual(result['multi_full_focus'],0)
        self.assertAlmostEqual(result['multi_launch_pct'],20)
        self.assertEqual(result['multi_sync_p95_ms'],25)
        self.assertEqual(result['multi_sync_median_ms'],.5)

    def test_filtered_focus_needs_all_apps(self):
        data,events=short()
        for e,app in zip(events[4:],daily.TARGETS):
            e['target']=app
        self.assertEqual(multi.metrics(data,events,6000,True)['multi_focus_filtered_ms'],2)
        events[4]['sync_ms']=21
        self.assertNotIn('multi_focus_filtered_ms',multi.metrics(data,events,6000,True))
        data['version']=2
        with self.assertRaises(ValueError):
            multi.metrics(data,events,6000,True)
        self.assertEqual(multi.metrics(data,events,6000,True,version=2)['multi_slow_focus'],1)

    @unittest.skipIf(os.geteuid()==0,'The helper runs unprivileged')
    def test_reservation_defers_due_job(self):
        daily.prepare(self.root,'test','brave')
        with multi.prepared(self.root,True) as proc:
            proc.stdin.write(f'{time.monotonic_ns()}\n'.encode()+multi.RESERVE)
            proc.stdin.flush()
            time.sleep(.05)
            for i in range(7):
                multi.trigger(proc,i)
            proc.wait(timeout=10)
            trace=multi.collect(proc)
            self.assertEqual(trace['targets'][0][0],0)
            self.assertEqual(len(trace['spans_ms']),11)

    def test_paired_round_labels(self):
        from light_summary import background_comparison
        rows=[]
        for i,watts in enumerate((9,10,11),1):
            for work,value in zip(light.BROWSER_WORKS,(10,watts)):
                rows.append(dict(workload=work,governor='menu',round=i,ts_PkgWatt=value,multi_jobs=96))
        self.assertIn('Reversal</td>',background_comparison(rows,['menu'],3))
        rows[1]['ts_PkgWatt']=9.5
        self.assertIn('Mixed</td>',background_comparison(rows,['menu'],3))
