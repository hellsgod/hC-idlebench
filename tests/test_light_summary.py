# SPDX-License-Identifier: GPL-3.0-only
import unittest
from desktop_light import SWITCHES
from light_summary import evidence, render


class Summary(unittest.TestCase):
    def setUp(self):
        self.gs=['menu','teo']
        self.rows=[]
        for i in range(1,4):
            for gov,power,psys,pc8,focus in [('menu',.84,2.93,64.08,3.1),('teo',.96,4.45,34.62,3)]:
                self.rows.append(dict(governor=gov,round=i,ts_PkgWatt=power,ts_SysWatt=psys,
                    light_active_W=power*2,light_pause_W=1-power/2,
                    light_active_J=power*10,light_pause_J=power*20,
                    light_focus_ms=focus,light_switches=8,**dict.fromkeys(SWITCHES,focus),
                    **{'ts_Pkg%pc8':pc8}))

    def summary(self):
        return render(self.rows,self.gs,{},3,False)

    def test_reference_and_domains(self):
        html=self.summary()
        for expected in ['TEO +51.9%','TEO +14.3%','29.46 percentage points','-10.3%',
                         '+3.60 J active, +7.20 J during pauses','Within 5% each round']:
            self.assertIn(expected,html)

    def test_bands(self):
        for series,expected in [([105]*3,'Within 5%'),([95]*3,'Within 5%'),
                                ([100]*3,'Within 5%'),([106]*3,'Consistently higher'),
                                ([94]*3,'Consistently lower'),([101,111,112],'Mixed'),
                                ([115,115,80],'Mixed'),([120,120],'Limited')]:
            self.assertEqual(evidence(series,[100]*len(series)),expected)

    def test_focus_conflict(self):
        for r in self.rows:
            if r['governor']=='teo':
                r.update(dict.fromkeys(SWITCHES,3.2))
        self.assertIn('Ranking changes',self.summary())
        del self.rows[0][SWITCHES[0]]
        self.assertIn('Limited evidence',self.summary())
        self.assertNotIn('Ranking changes',self.summary())

    def test_quality(self):
        self.rows[0]['warnings']='preflight'
        self.assertNotIn('Consistently higher',self.summary())
        self.rows[0]['nap_config_changed']=1
        self.assertIn('withheld',self.summary())
        self.rows[0]['nap_config_changed']=0
        self.rows.pop()
        self.assertIn('withheld',self.summary())
        self.rows.append(self.rows[1])
        self.assertIn('withheld',self.summary())

    def test_missing(self):
        self.rows[0]['ts_PkgWatt']=0
        self.rows[1]['ts_SysWatt']=float('nan')
        html=self.summary()
        self.assertEqual(html.count('Missing or invalid session'),2)
        self.assertNotIn('TEO +',html)
        self.assertIn('One governor',render(self.rows[::2],['menu'],{},3,False))

    def test_tie_and_missing_phases(self):
        for r in self.rows:
            r['ts_PkgWatt']=1
            del r['ts_SysWatt']
            del r['light_pause_W']
        html=self.summary()
        self.assertIn('All session medians match',html)
        self.assertNotIn('PSys',html)
        self.assertIn('A dash means',html)

    def test_escaping(self):
        self.gs[1]='<script>'
        for row in self.rows[1::2]:
            row['governor']=self.gs[1]
        html=self.summary()
        self.assertIn('&lt;SCRIPT&gt;',html)
        self.assertNotIn('<script>',html.lower())
