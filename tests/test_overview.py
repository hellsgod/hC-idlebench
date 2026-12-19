# SPDX-License-Identifier: GPL-3.0-only
import unittest
import overview as o


class Overview(unittest.TestCase):
    def setUp(self):
        self.m=dict(config=dict(rounds=3,workloads=['desktop-everyday']),
                    original_governor='teo',governors=['teo','nap'])
        self.rows=[dict(governor=g,round=i,workload='desktop-everyday',ts_PkgWatt=p,
                        light_focus_kate_ms=f,light_focus_browser_ms=f,light_focus_dolphin_ms=f)
                   for g,p,f in [('teo',2,3),('nap',3,2)] for i in range(1,4)]

    def view(self):
        return o.render(self.m,self.rows,{})

    def test_tradeoff(self):
        s=self.view()
        self.assertIn('Everyday · NAP switched windows faster',s)
        self.assertIn('1.000 ms faster',s)
        self.assertIn('1.00 W higher',s)

    def test_reversal(self):
        self.rows[-1]['light_focus_kate_ms']=12
        self.assertIn('No steady lead',self.view())
        self.assertNotIn('NAP switched windows faster',self.view())

    def test_incomplete_and_duplicate(self):
        self.rows[-1]=self.rows[0]
        self.assertIn('Incomplete measurements',self.view())

    def test_warn(self):
        self.rows[-1]['multi_slow_sync']=1
        self.assertIn('Review the measurement warnings',self.view())
        self.assertNotIn('NAP switched',self.view())

    def test_missing(self):
        self.rows[-1].pop('ts_PkgWatt')
        self.assertIn('missing desktop readings',self.view())

    def test_quick(self):
        self.m['config']['rounds']=1
        self.rows=[r for r in self.rows if r['round']==1]
        self.assertIn('First impression',self.view())
        self.assertNotIn('NAP switched',self.view())

    def test_one(self):
        self.m['governors']=['teo']
        self.rows=self.rows[:3]
        self.assertIn('One governor tested',self.view())

    def test_unrecorded(self):
        self.m['original_governor']='<script>'
        self.assertNotIn('<script>',self.view())
        self.assertIn('No comparison with your starting governor',self.view())

    def test_margin(self):
        self.assertEqual(o.direction([95]*3,[100]*3),0)
        self.assertEqual(o.direction([106]*2,[100]*2),0)

    def test_candidate_sets(self):
        d={k:({},['nap','teo'],[]) for k in o.PRIORITIES}
        self.assertIn('Keep TEO',o.advice(d,'teo')[0])
        d['Balanced']=({},['nap'],[])
        self.assertIn('priorities',o.advice(d,'teo')[0])
        d={k:({},['nap'],[]) for k in o.PRIORITIES}
        self.assertIn('Consider switching to NAP',o.advice(d,'teo')[0])
