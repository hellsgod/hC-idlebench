# SPDX-License-Identifier: GPL-3.0-only
import unittest
import overview


class Guidance(unittest.TestCase):
    def setUp(self):
        self.m=dict(config=dict(rounds=1,workloads=['cyclic-1000']),
                    original_governor='teo',governors=['teo','nap'],report_priority='Responsive')
        self.d={k:({},['teo'],[]) for k in overview.PRIORITIES}
        self.d['Responsive']=({},['nap'],[])
        self.rows=[dict(governor=g,round=1,workload='cyclic-1000',ts_PkgWatt=w)
                   for g,w in [('teo',2),('nap',2.5)]]

    def view(self):
        return overview.render(self.m,self.rows,self.d)

    def test_early(self):
        s=self.view()
        self.assertIn('NAP looks promising for faster responses',s)
        self.assertIn('Everyday + Multitasking only',s)
        self.assertNotIn('Consider switching',s)
        self.assertNotIn('Clear lead',s)

    def test_all(self):
        self.m['report_priority']='All'
        self.assertIn('depend on your priority',self.view())
        self.d['Responsive']=self.d['Balanced']
        self.assertIn('TEO looks promising across all three',self.view())

    def test_tie(self):
        self.d['Responsive']=({},['teo','nap'],[])
        self.assertIn('No clear lead for faster responses',self.view())

    def test_efficiency(self):
        self.m['report_priority']='Efficiency'
        self.assertIn('charging conditions',self.view())
        self.assertNotIn('Multitasking only',self.view())

    def test_warning(self):
        self.rows[0]['warnings']=['noise']
        self.assertNotIn('looks promising',self.view())
        self.assertNotIn('CPU package power',self.view())

    def test_thresholds(self):
        self.assertIn('+0.50 W, +25.0%',self.view())
        for a,b in [(2,2.49),(1,1.4),(5,6),(0,4),(None,3),(2,float('nan'))]:
            self.rows[0]['ts_PkgWatt']=a
            self.rows[1]['ts_PkgWatt']=b
            self.assertNotIn('CPU package power',self.view())

    def test_reversal(self):
        self.m['config']['rounds']=3
        self.rows=[dict(r,round=i) for i in (1,2,3) for r in self.rows]
        self.rows[-1]['ts_PkgWatt']=1
        self.assertNotIn('CPU package power',self.view())

    def test_largest(self):
        self.m['config']['workloads'].append('idle')
        self.rows.extend(dict(r,workload='idle',ts_PkgWatt=w) for r,w in zip(self.rows[:],[4,2]))
        self.assertIn('-2.00 W, -50.0%',self.view())
        self.assertNotIn('+0.50 W',self.view())
