# SPDX-License-Identifier: GPL-3.0-only
import json
import tempfile
import unittest
from pathlib import Path
import stability as s


class Diagnostics(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def run_data(self, name, vals, kernel='test'):
        root=self.root/name
        root.mkdir()
        m=dict(cpu='cpu',driver='acpi_idle',kernel=kernel,cmdline='cmd',power_policy={},
               states={},nap={},system_battery=False,governors=['menu'],original_governor='menu',
               version='test',config=dict(workloads=['idle'],rounds=len(vals)))
        (root/'manifest.json').write_text(json.dumps(m))
        (root/'tool-versions.json').write_text('{}')
        for i,v in enumerate(vals,1):
            d=root/f'r{i:02d}-menu-idle'
            d.mkdir()
            row={'round':i,'workload':'idle','governor':'menu','ts_PkgWatt':v}
            (d/'result.json').write_text(json.dumps(row))
            (d/'power-samples.json').write_text('[{"monotonic_s": 1}]')
        return root

    def test_mad_range_and_trend(self):
        r=s.describe('cyclic_p99_us',[5,5,5,5,30])
        self.assertEqual((r['mad'],r['state'],r['trend']),(0,'Review','Rising'))
        self.assertEqual(s.describe('ts_PkgTmp',[60,54,50])['trend'],'Falling')
        self.assertEqual(s.describe('ts_PkgWatt',[1,2,3])['state'],'Variable')
        self.assertEqual(s.describe('ts_Busy%',[0,0,0])['state'],'Low spread')

    def test_insufficient(self):
        self.assertEqual(s.describe('ts_PkgWatt',[1])['state'],'Insufficient')
        self.assertEqual(s.describe('ts_PkgWatt',[1,None,1])['state'],'Incomplete')
        self.assertIsNone(s.describe('ts_Busy%',[0,0,1])['spread_pct'])

    def test_one_run(self):
        root=self.run_data('a',[2,2,2])
        data=s.analyse([root])
        self.assertEqual(data['counts'],{'Low spread':1})
        s.write(data,self.root/'report')
        for f in ['stability.html','stability.csv','stability.json']:
            self.assertTrue((self.root/'report'/f).is_file())

    def test_between_medians(self):
        roots=[self.run_data(str(i),[i, i+1, i+2]) for i in (1,2,3)]
        row=s.analyse(roots)['metrics'][0]
        self.assertEqual(row['values'],[2,3,4])
        self.assertEqual(row['within_mad'],[1,1,1])
        self.assertEqual(row['trend'],'Rising')

    def test_quick_aa(self):
        roots=[self.run_data(str(i),[i]) for i in (1,2,3)]
        row=s.analyse(roots)['metrics'][0]
        self.assertEqual(row['state'],'Variable')
        self.assertEqual(row['within_state'],['Insufficient']*3)
        with self.assertRaises(ValueError):
            s.analyse(roots[:2])

    def test_duplicates(self):
        roots=[self.run_data(str(i),[1]) for i in (1,2,3)]
        with self.assertRaisesRegex(ValueError,'identical'):
            s.analyse(roots)

    def test_mismatch(self):
        roots=[self.run_data(str(i),[i],str(i)) for i in (1,2,3)]
        with self.assertRaisesRegex(ValueError,'kernel'):
            s.analyse(roots)

    def test_power(self):
        roots=[self.run_data(str(i),[i]) for i in (1,2,3)]
        (roots[1]/'r01-menu-idle/power-samples.json').write_text('[{"/AC/online":"1"}]')
        with self.assertRaisesRegex(ValueError,'power'):
            s.analyse(roots)

    def test_temperature(self):
        f=self.root/'thermal.json'
        f.write_text(json.dumps({'after':{'chip/name':'k10temp','chip/temp1_label':'Tctl','chip/temp1_input':'43250'}}))
        self.assertEqual(s.temperature(f),{'Tctl_after_C':43.25})

    def test_changed_race_amount(self):
        roots=[self.run_data(str(i),[i]) for i in (1,2,3)]
        for i,root in enumerate(roots,1):
            m=s.read(root/'manifest.json')
            m['config']['workloads'].append('race-to-idle')
            m['config']['race_calibration']=[i]
            (root/'manifest.json').write_text(json.dumps(m))
            d=root/'r01-menu-race-to-idle'
            d.mkdir()
            row=dict(round=1,workload='race-to-idle',governor='menu',hash_operations=i,schedule_sha256=str(i))
            (d/'result.json').write_text(json.dumps(row))
            (d/'power-samples.json').write_text('[{"monotonic_s":1}]')
        result=s.analyse(roots)
        self.assertTrue(any('race-to-idle excluded' in n for n in result['notes']))
        self.assertEqual({x['workload'] for x in result['metrics']},{'idle'})

    def test_new_p90(self):
        from idlebench import parse_cyclic
        row={}
        parse_cyclic('1 89\n2 1\n3 10',row)
        self.assertEqual(row['cyclic_p90_us'],2)
        self.assertEqual(row['cyclic_p95_us'],3)
