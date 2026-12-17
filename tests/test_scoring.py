# SPDX-License-Identifier: GPL-3.0-only
import json
import tempfile
import unittest
from pathlib import Path
from scoring import paired_margin, tolerance
from recommend import evaluate, CORE
from report import generate


class ScoringTests(unittest.TestCase):
    def test_latency_bands(self):
        for key in ('cyclic_p99_us', 'schbench_wakeup_p99.9_us'):
            self.assertEqual(tolerance(key,4,3),10)
            self.assertEqual(tolerance(key,4,4),2)
            self.assertEqual(tolerance(key,300,4),15)
        self.assertEqual(tolerance('schbench_request_p99_us',5,4),10)
        self.assertEqual(tolerance('schbench_request_p99_us',1000,4),50)

    def test_non_latency(self):
        for method in (3,4):
            self.assertEqual(tolerance('ts_PkgWatt',.5,method),.02)
            self.assertEqual(tolerance('hashes_per_s',100,method),2)

    def test_paired_margin(self):
        self.assertEqual(paired_margin([4,6,8],4),4)
        self.assertEqual(paired_margin([4,6,8],3),2)
        self.assertEqual(paired_margin([4,6],4),2)
        self.assertEqual(paired_margin([6,6,6,6,90],4),2)

    def make_run(self, watts, peer=None):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        meta=dict(governors=['menu','teo'],kernel='test',driver='test',config=dict(
            rounds=len(watts),profile='standard',workloads=CORE,schbench_calibration=dict(target_met=True)))
        (root/'manifest.json').write_text(json.dumps(meta))
        for g in meta['governors']:
            for i,power in enumerate(watts,1):
                for w in CORE:
                    row=dict(workload=w,round=i,governor=g,hash_operations=1,schedule_sha256='same',
                             ts_PkgWatt=(power if g=='menu' else peer[i-1] if peer else 1) if w=='idle' else 1,
                             Pkg_J_per_million_hashes=1,schbench_percentiles_parsed=1,
                             schbench_average_rps=1,hashes_per_s=1)
                    row['ts_Busy%']=90 if w=='schbench-75' else 15
                    for metric in ('schbench_request','schbench_wakeup','cyclic'):
                        for q in ('99','99.9'):
                            row[f'{metric}_p{q}_us']=4
                    d=root/f'r{i:02d}-{g}-{w}'
                    d.mkdir()
                    (d/'result.json').write_text(json.dumps(row))
        return root

    def test_dispersion_changes_decision(self):
        # Efficiency gaps of roughly 8, 3.5 and 17 points. Median-based lead is 3.5.
        root=self.make_run([1.09,1.133,4],[.82,1,2])
        for method in (3,4):
            rec=evaluate(root,method=method).read_text()
            efficiency=rec.split('Efficiency: ')[1].split('Balanced:')[0]
            self.assertEqual('Recommended under tested conditions: teo' in efficiency,method==3)
            self.assertEqual('Paired gaps' in efficiency,method==4)

    def test_stable_and_preliminary(self):
        stable=self.make_run([2]*3)
        self.assertIn('Recommended under tested conditions: teo',evaluate(stable).read_text())
        quick=self.make_run([2])
        rec=evaluate(quick).read_text()
        self.assertIn('Preliminary only',rec)
        self.assertNotIn('Recommended under tested conditions',rec)
        self.assertNotIn('Paired gaps',rec)

    def test_missing_measurement(self):
        root=self.make_run([2]*3)
        (root/'r01-menu-idle'/'result.json').unlink()
        for method in (3,4):
            self.assertIn('Inconclusive',evaluate(root,method=method).read_text())

    def test_method_labels_and_historical_text(self):
        root=self.make_run([1]*3)
        saved=root/'recommendation.txt'
        saved.write_text('original')
        for method in (3,4):
            doc=generate(root,root/f'm{method}.html',method).read_text()
            self.assertIn(f'Method {method}',doc)
            self.assertIn('Overall scores',doc)
            self.assertEqual(saved.read_text(),'original')

    def test_report_explanations(self):
        root=self.make_run([1.09,1.133,4],[.82,1,2])
        doc=generate(root).read_text()
        self.assertEqual(doc.count('<summary>Scoring details</summary>'),3)
        self.assertIn('Rounds only',doc)
        self.assertIn('median absolute deviation',doc)
        self.assertNotIn('<p>Paired gaps (points)',doc)
        legacy=generate(root,method=3).read_text()
        self.assertNotIn('<th>MAD</th>',legacy)
        self.assertIn('Recommended under tested conditions',legacy)

    def test_quick_card(self):
        doc=generate(self.make_run([1])).read_text()
        self.assertIn('Preliminary alternatives',doc)
        self.assertNotIn('Scoring details',doc)

    def test_round_rankings(self):
        from repeatability import round_summary
        a=dict(teo=99,menu=98,nap=97)
        b=dict(teo=99,menu=97,nap=98)
        p=round_summary({'Balanced':[a,b,a]})['Balanced']
        self.assertTrue(p['same_leaders'])
        self.assertFalse(p['same_order'])
        self.assertEqual(p['first_counts'],{'TEO':3})
        self.assertEqual(p['rounds'][0]['deficits'],dict(teo=0,menu=1,nap=2))

    def test_round_ties_and_precision(self):
        from repeatability import round_summary
        p=round_summary({'Efficiency':[dict(menu=90,teo=v) for v in (90,90.001,89.999)]})['Efficiency']
        self.assertEqual(p['first_counts'],{'MENU = TEO':1,'TEO':1,'MENU':1})
        self.assertEqual(p['rounds'][0]['gap'],0)
        self.assertFalse(p['same_leaders'])

    def test_round_consistency_exports(self):
        import csv,stability
        for profile,n in [('standard',3),('extended',5)]:
            root=self.make_run([2]*n)
            path=root/'manifest.json'
            m=json.loads(path.read_text())
            m.update(version='test')
            m['config']['profile']=profile
            path.write_text(json.dumps(m))
            for method in (3,4):
                data=stability.analyse([root],method)
                stability.write(data,root/'out')
                with (root/'out/round-scores.csv').open() as f:
                    self.assertEqual(len(list(csv.DictReader(f))),n*6)
                self.assertEqual(data['round_consistency']['Balanced']['first_counts'],{'TEO':n})
                self.assertEqual(generate(root,method=method).read_text().count('Round consistency'),1)
                self.assertIn('Round consistency',(root/'out/stability.html').read_text())

    def test_round_limits(self):
        for n in (1,2):
            self.assertNotIn('Round consistency',generate(self.make_run([2]*n)).read_text())
        root=self.make_run([2]*3)
        (root/'r01-menu-idle/result.json').unlink()
        self.assertNotIn('Round consistency',generate(root).read_text())

    def test_round_lead_without_recommendation(self):
        root=self.make_run([1.03]*3)
        scores,decisions={},{}
        evaluate(root,round_scores=scores,decisions=decisions)
        self.assertTrue(all(row['teo']>row['menu'] for row in scores['Balanced']))
        self.assertEqual(len(decisions['Balanced'][1]),2)

    def test_standalone_overall_matches_full(self):
        import stability
        for n,profile in [(1,'quick'),(3,'standard'),(5,'extended')]:
            root=self.make_run([2]*n)
            path=root/'manifest.json'
            m=json.loads(path.read_text())
            m.update(version='test')
            m['config']['profile']=profile
            path.write_text(json.dumps(m))
            for method in (3,4):
                stability.write(stability.analyse([root],method),root/'out')
                self.assertFalse((root/'out/index.html').exists())
                doc=(root/'out/stability.html').read_text()
                full=generate(root,method=method).read_text()
                for text in (doc,full):
                    self.assertEqual(text.count('<h2>Overall scores</h2>'),1)
                    self.assertEqual('Preliminary scores' in text,n<3)
                block=doc.split('<h2>Overall scores</h2>')[1].split('</section>')[0]
                self.assertIn(block,full)
                if n>=3:
                    self.assertLess(doc.index('Overall scores'),doc.index('Round consistency'))
