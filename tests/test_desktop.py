# SPDX-License-Identifier: GPL-3.0-only
import json
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
import desktop
import desktop_focus
import idlebench
import report
import stability
import tui


class DesktopTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def test_workers(self):
        with patch('os.sched_getaffinity',return_value=set(range(8))):
            self.assertEqual(list(map(desktop.workers,desktop.WORK)),[0,4,8])
        with patch('os.sched_getaffinity',return_value={0}),self.assertRaises(ValueError):
            desktop.workers('desktop-50')

    def test_relay_and_cleanup(self):
        helper=self.root/'dummy.py'
        helper.write_text("""import socket,json
s=socket.socket(fileno=0)
s.sendall(b'R')
assert s.recv(1)==b'G'
s.sendall(json.dumps(dict(kate=[5]*8,dolphin=[6]*8)).encode()+b'\\n')
assert not s.recv(1)
print('closed')
""")
        with patch.object(desktop,'user_options',return_value=dict(start_new_session=True)),patch.object(desktop,'HELPER',helper):
            with desktop.ready('',0,4,self.root) as channel:
                data=subprocess.check_output([sys.executable,'-I','-c',desktop.RELAY,'2'],stdin=channel)
        self.assertIn('closed',(self.root/'desktop.log').read_text())
        self.assertEqual(desktop.parse(data,0,4)['kate_focus_median_ms'],5)

    def test_order(self):
        desk=Mock()
        desk.focus.return_value=3
        with patch('desktop_focus.time.sleep') as sleep:
            desktop_focus.sample(desk,8)
        self.assertEqual([call.args[0] for call in desk.focus.call_args_list],['kate','dolphin']*8)
        self.assertEqual(sleep.call_count,16)
        sleep.assert_called_with(.25)

    def test_focus_rejects_invalid_activation(self):
        desk=object.__new__(desktop_focus.Desktop)
        desk.name,desk.sequence,desk.service='test',0,'mock'
        for status in ('already','missing',None):
            desk.run_script=Mock(return_value=status)
            with self.assertRaises(RuntimeError):
                desk.focus('kate')

    def test_partial_data(self):
        for invalid in ([1]*7,[False]*8,[0]*8,[float('nan')]*8):
            with self.assertRaises(ValueError):
                desktop.parse(json.dumps(dict(kate=invalid,dolphin=[1]*8)),0,4)
        data=desktop.parse(json.dumps(dict(kate=list(range(1,9)),dolphin=[5]*8)),2,4)
        self.assertEqual(data['kate_focus_median_ms'],4.5)
        self.assertEqual(data['kate_focus_p99_ms'],8)

    def test_tui(self):
        (self.root/'config.json').write_text('{"governors":["menu","teo"]}')
        (self.root/'available_governors').write_text('menu teo')
        with patch.multiple(tui,BASE=self.root,SYS=self.root,GOV=self.root/'available_governors'), patch(
                'tui.menu',side_effect=[0,7,0,6,1,7,1,9,9,0]),patch('desktop.check',return_value='wayland-1') as check:
            args=tui.setup(None)
        check.assert_called_once()
        self.assertEqual(args[args.index('--focus-gc')+1],'disabled')
        self.assertEqual(args[args.index("--focus-interval")+1],"jitter")
        self.assertEqual(args[args.index('--wayland-display')+1],'wayland-1')
        self.assertTrue(args[args.index('--workloads')+1].endswith(','.join(desktop.WORK)))

    def test_report(self):
        cfg=dict(workloads=desktop.WORK,profile='standard',rounds=3,duration=120)
        (self.root/'manifest.json').write_text(json.dumps(dict(config=cfg,kernel='test',
            version=idlebench.VERSION,governors=['menu','teo'])))
        for i in range(1,4):
            for work in desktop.WORK:
                for g,ms in [('menu',6),('teo',5)]:
                    d=self.root/f'r{i:02d}-{g}-{work}'
                    d.mkdir()
                    data=desktop.parse(json.dumps({a:[ms]*240 for a in desktop.APPS}),0,120)
                    data.update(workload=work,round=i,governor=g,ts_PkgWatt=3,Pkg_energy_J=365)
                    (d/'result.json').write_text(json.dumps(data))
        doc=report.generate(self.root).read_text()
        self.assertIn('Desktop responsiveness',doc)
        self.assertNotIn('<h2>Overall scores',doc)
        result=stability.analyse([self.root])
        self.assertFalse(result['pairs'])
        self.assertEqual(len(result['desktop_pairs']),6)
        self.assertTrue(all(r['leader']=='teo' for r in result['desktop_pairs']))
        stability.write(result,self.root/'out')
        self.assertTrue((self.root/'out/desktop-pairs.csv').exists())

    def test_cli_selection(self):
        (self.root/'available_governors').write_text('teo menu')
        gov=self.root/'current_governor'
        gov.write_text('teo')
        for args, expected in [([],[]),(['--desktop-focus','all'],desktop.WORK),
                               (['--desktop-focus','idle'],['desktop-0'])]:
            with patch.multiple(idlebench,SYS=self.root,GOV=gov),patch.object(
                sys,'argv',['idlebench.py','--quick','--estimate','--output',str(self.root),*args]),patch(
                'idlebench.estimate',return_value=100) as estimate,patch('builtins.print'):
                idlebench.main()
            self.assertEqual(estimate.call_args.args[-1],idlebench.PROFILE_WORK['quick']+expected)

    def test_failed_worker(self):
        worker=Mock()
        worker.poll.return_value=1
        with patch('desktop_focus.subprocess.Popen',return_value=worker),patch('desktop_focus.time.sleep'):
            with self.assertRaises(RuntimeError),desktop_focus.background(1):
                self.fail('dead worker accepted')
        worker.terminate.assert_called_once()
        worker.wait.assert_called_once()
