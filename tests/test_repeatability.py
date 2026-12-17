# SPDX-License-Identifier: GPL-3.0-only
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import idlebench
import repeatability as rep
import stability


class RepeatabilityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.path=self.root/'manifest.json'
        self.cfg=dict(profile='quick',rounds=1,governors=['teo','menu'],workloads=['race-to-idle','schbench-0'],
                      duration=60, idle_duration=60, cyclic_duration=30, warmup=15,rest=5,
                      burst_hashes=250,battery_sample_s=15,inhibit=True)
        self.current=dict(config=self.cfg,version=idlebench.VERSION,cpu='cpu',kernel='kernel',
                          driver='driver',cmdline='',states={},power_policy={},nap={},original_governor='teo',
                          governors=['teo','menu'],system_battery=False,
                          binary_sha256={'turbostat':'a'*64,'schbench':'b'*64,'python':'c'*64})
        self.saved=dict(self.current,config=dict(self.cfg,race_calibration=[1,2,3,4,5],
                         schbench_calibration=dict(args=['-m','1','-t','1'],busy_pct=12,target_met=True)))

    def reuse(self):
        self.path.write_text(json.dumps(self.saved))
        return idlebench.reuse_calibration(self.root,self.current)

    def test_calibration(self):
        self.assertEqual(self.reuse(),self.saved['config'])
        self.assertNotIn('race_calibration',self.cfg)

    def test_controls(self):
        self.saved['kernel']='different'
        with self.assertRaisesRegex(ValueError,'kernel'):
            self.reuse()

    def test_invalid_saved_calibration(self):
        self.saved['config']['schbench_calibration']['args'][3]='0'
        with self.assertRaisesRegex(ValueError,'schbench'):
            self.reuse()

    def test_invalid_race(self):
        self.saved['config']['race_calibration']=[0]*5
        with self.assertRaisesRegex(ValueError,'race'):
            self.reuse()

    def test_hash(self):
        self.path.write_bytes(b'test')
        with patch('shutil.which',return_value=str(self.path)):
            h=idlebench.binary_hashes(['schbench'])
        self.assertEqual(h['schbench'],hashlib.sha256(b'test').hexdigest())

    def test_binary_mismatch(self):
        self.saved['binary_sha256']=dict(self.current['binary_sha256'],python='e'*64)
        with self.assertRaisesRegex(ValueError,'binary_sha256'):
            self.reuse()

    def test_missing_hash(self):
        self.saved.pop('binary_sha256')
        with self.assertRaisesRegex(ValueError,'hashes'):
            stability.controls(self.root,self.saved)

    def test_thresholds(self):
        self.path.write_text('status\n# Histogram\n2 2 2\n5 1 1\n11 1 0\n# Min Latencies: 2 2\n')
        d=rep.histogram(self.path,{'cyclic_samples':7})
        self.assertEqual(d['above'][2],3)
        self.assertEqual(d['above'][5],1)
        self.assertEqual(d['above'][10],1)
        self.assertEqual(d['above'][20],0)
        self.assertIsNone(rep.histogram(self.path,{'cyclic_samples':8}))
        self.assertIsNone(rep.histogram(self.path,{'cyclic_overflow':1}))

    def test_roles(self):
        self.assertEqual(len(rep.inputs('standard')),18)
        self.assertIn(('schbench-75','schbench_average_rps'),rep.inputs('quick'))
        self.assertNotIn(('schbench-0','schbench_average_rps'),rep.inputs('quick'))
        self.assertNotIn(('cyclic-1000','cyclic_p90_us'),rep.inputs('quick'))

    def test_tie(self):
        self.assertEqual(rep.ranking(dict(teo=99,menu=99,nap=90)),'MENU = TEO > NAP')

    def test_reordered_alternatives(self):
        def feed(root,output,method,decisions):
            for profile in rep.PROFILES:
                scores=dict(menu=99,teo=100) if root==1 else dict(menu=100,teo=99)
                decisions[profile]=(scores,sorted(scores,key=scores.get,reverse=True),[])
        with patch.object(rep,'evaluate',feed):
            p=rep.summary([1,2,3],4,1)['Responsive']
        self.assertFalse(p['same_order'])
        self.assertTrue(p['same_options'])
        self.assertTrue(p['preliminary'])
        self.assertEqual(p['scores']['menu']['spread'],1)
