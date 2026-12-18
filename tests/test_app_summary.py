# SPDX-License-Identifier: GPL-3.0-only
import unittest
from light_summary import render, equal_focus


class ApplicationReport(unittest.TestCase):
    def setUp(self):
        self.gs=['menu','teo']
        self.rows=[]
        for i in range(1,4):
            for g,scale in zip(self.gs,[1,1.1]):
                row=dict(governor=g,round=i,workload='desktop-everyday',light_switches=12,
                         light_focus_ms=2*scale,ts_PkgWatt=3/scale)
                for j,app in enumerate(('dolphin','kate','browser')):
                    value=[6,2,1][j]*scale
                    row['light_focus_'+app+'_ms']=value
                    row['light_'+app+'_launch_ms']=value*100
                    for k in range(4):
                        row[f'light_switch_{3*k+j+1}_ms']=value
                self.rows.append(row)

    def report(self):
        return render(self.rows,self.gs,{},3,False)

    def test_equal_weight_and_tradeoff(self):
        html=self.report()
        self.assertIn('3.000 ms',html)
        self.assertIn('0.300 ms shorter',html)
        self.assertIn('Round consistency · launches',html)
        self.assertIn('Round consistency · focus',html)
        self.assertIn('Consistently lower',html)
        self.assertNotIn('PSys',html)
        self.assertNotIn('report_equal_focus_ms',self.rows[0])

    def test_aggregate_within_round_first(self):
        for row,values in zip(self.rows[::2],[(1,1,10),(1,10,1),(10,1,1)]):
            for app,value in zip(('browser','kate','dolphin'),values):
                row['light_focus_'+app+'_ms']=value
        self.assertIn('4.000 ms',self.report())

    def test_slow_sample_by_destination(self):
        self.assertIn('Slow focus switches · 0',self.report())
        self.rows[0]['light_switch_9_ms']=2
        html=self.report()
        self.assertIn('Slow focus switches · 1',html)
        self.assertIn('Browser</td><td>1</td><td>9</td><td>2.000',html)
        del self.rows[0]['light_switch_9_ms']
        self.assertIn('Slow-switch review unavailable',self.report())

    def test_partial_and_light(self):
        for row in self.rows:
            row.pop('light_focus_browser_ms')
        self.assertIsNone(equal_focus(self.rows[0]))
        self.assertIn('At least one destination timing is missing',self.report())
        self.rows[0]['workload']='desktop-light'
        self.assertEqual(equal_focus(self.rows[0]),4)

    def test_single_governor_and_psys(self):
        for row in self.rows:
            row['ts_SysWatt']=4
        html=render(self.rows[::2],['menu'],{},3,False)
        self.assertIn('4.000 W',html)
        self.assertNotIn('Round consistency',html)
        self.assertIn('One governor',html)

    def test_invalid_rounds(self):
        self.rows[0]['round']=2
        self.assertNotIn('Equal-app focus',self.report())
        self.assertIn('withheld',self.report())
