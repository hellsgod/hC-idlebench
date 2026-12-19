# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import tempfile
import unittest
import overview
import report_view as view


class TestViews(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.m=dict(config=dict(rounds=3,workloads=['desktop-everyday']),
                    original_governor='teo',governors=['teo','nap'])
        self.rows=[dict(governor=g,round=i,workload='desktop-everyday',ts_PkgWatt=2,
                        light_focus_kate_ms=f,light_focus_browser_ms=f,light_focus_dolphin_ms=f)
                   for g in ['teo','nap'] for i,f in enumerate([1,1,1.3],1)]
        self.expected=self.keys()

    def keys(self):
        return {(r['governor'],r['workload'],r['round']) for r in self.rows}

    def quality(self):
        return view.quality(self.root,self.m,self.rows,{},self.expected,
                            self.keys(),view.warnings(self.root,self.rows))

    def test_modes(self):
        h=view.mast('<b>','standard')
        self.assertIn('&lt;b&gt;',h)
        self.assertEqual(h.count(' checked'),1)
        self.assertIn('id="simple"',h.split(' checked')[0])
        self.assertIn('#simple:checked~#full-report{display:none}',view.CSS)
        self.assertIn('id="full-report"',view.OPEN)
        self.assertIn('Collapse all details',view.CLOSE)

    def test_completed_variable(self):
        h=self.quality()
        self.assertIn('6 / 6',h)
        self.assertIn('2 of 2 with low variation',h)
        self.assertIn('Check individual rounds',h)
        self.assertNotIn('Review needed',h)

    def test_quick(self):
        self.rows=self.rows[::3]
        self.expected=self.keys()
        self.m['config']['rounds']=1
        h=self.quality()
        self.assertIn('Preliminary',h)
        self.assertNotIn('spread-bar',h)

    def test_duplicate(self):
        self.rows.append(self.rows[0])
        self.assertIn('Review needed',self.quality())
        self.assertNotIn('spread-bar',self.quality())

    def test_missing_metric(self):
        del self.rows[1]['light_focus_kate_ms']
        self.assertIn('lack valid readings',self.quality())

    def test_background_diagnostics(self):
        (self.root/'diagnostics.txt').write_text('WARNING: sustained background activity')
        issues=view.warnings(self.root,self.rows)
        self.assertIn('Review the measurement warnings',overview.render(self.m,self.rows,{},issues))
        self.assertIn('Background activity',self.quality())

    def test_preflight(self):
        (self.root/'preflight.json').write_text('{"warnings":["<b>"]}')
        self.assertIn('preflight',self.quality())
        self.assertNotIn('<b>',self.quality())

    def test_archived(self):
        self.m.update(public_export=True,archived_failed_attempts=2)
        self.assertIn('2 archived failed',self.quality())
        self.assertIn('Reduced export',self.quality())

    def test_slow_wait(self):
        self.rows[0]['multi_slow_sync']=1
        self.assertIn('timing of background work',self.quality())

    def test_no_double_count(self):
        self.rows[0]['ts_Busy%']=3
        self.rows[0]['light_launch_ms']=12
        c=view.spread(self.rows,self.m['config']['workloads'],self.m['governors'],3)
        self.assertEqual(sum(sum(vals.values()) for vals in c.values()),4)
