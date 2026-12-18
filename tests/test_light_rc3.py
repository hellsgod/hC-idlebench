# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import desktop_light as light
import light_relay as relay
import light_report as report


class PhaseMeters(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def zone(self,name,key):
        d=self.root/name
        d.mkdir(parents=True)
        (d/'name').write_text(key+'\n')
        (d/'energy_uj').write_text('1234')
        (d/'max_energy_range_uj').write_text('5000000')
        return d

    def test_aliases(self):
        self.zone('intel-rapl-mmio:0','package-0')
        primary=self.zone('intel-rapl/intel-rapl:0','package-0')
        (self.root/'intel-rapl:0').symlink_to(primary)
        self.zone('intel-rapl:1','psys')
        self.zone('intel-rapl:0:1','dram')
        self.assertEqual(relay.sources(relay.counters(self.root)),
                         {'package-0':'intel-rapl:0','psys':'intel-rapl:1'})
        (primary/'energy_uj').unlink()
        self.assertEqual(relay.sources(relay.counters(self.root))['package-0'],'intel-rapl-mmio:0')

    def test_partial_package(self):
        self.zone('intel-rapl:0','package-0')
        self.zone('intel-rapl:1','package-1').joinpath('max_energy_range_uj').write_text('0')
        self.zone('intel-rapl:2','psys')
        self.assertEqual(set(relay.counters(self.root)),{'psys'})

    def test_missing_domains(self):
        with patch.object(relay,'counters',return_value={}),patch('builtins.print') as show:
            self.assertEqual(light.preflight(),{})
            self.assertIn('WARNING',str(show.call_args_list))

    def test_independent_energy(self):
        zone={'package-0':1,'package-1':2,'psys':8}
        samples=[]
        for i,phase in enumerate('PAPAPAPAPAPE'):
            samples.append([phase,i*10**9,{k:(i*v*1000000)%25000000 for k,v in zone.items()}])
        def parse():
            return light.phase_energy(dict(samples=samples,max_uj=dict.fromkeys(zone,25000000)),
                                      dict(light_idle_s=6,light_active_s=5))
        result=parse()
        self.assertEqual(result['light_pause_W'],3)
        self.assertEqual(result['light_psys_active_W'],8)
        self.assertEqual(result['light_psys_pause_J'],48)
        self.assertEqual(result['light_active_J'],15)
        old=samples[1][2]['psys']
        samples[1][2]['psys']=None
        self.assertNotIn('light_psys_pause_W',parse())
        self.assertEqual(parse()['light_active_W'],3)
        samples[1][2]['psys']=old
        samples[4][2]['package-0']=None
        self.assertEqual(parse()['light_psys_active_W'],8)
        self.assertNotIn('light_active_W',parse())

    def test_session_summary(self):
        rows=[dict(round=i,governor='menu',light_switches=8,light_corrections=14+i,
                   light_dolphin_launch_ms=value,**dict.fromkeys(light.SWITCHES,i))
              for i,value in enumerate([611,273,295],1)]
        html=report.diagnostics(rows,['menu'],{},3,False)
        for phrase in ('24/24','Correction counts vary','611.0','284.0','2.000'):
            self.assertIn(phrase,html)
        self.assertEqual(report.warmups(rows[:2],['menu']),[])
        rows[0]['light_dolphin_launch_ms']=300
        self.assertEqual(report.warmups(rows,['menu']),[])

    def test_dual_domain_report_and_export(self):
        import json
        import tarfile
        import report as html
        import export_results
        import idlebench
        src=self.root
        meters={'package-0':'intel-rapl:0','psys':'intel-rapl:1'}
        cfg=dict(workloads=[light.WORK],profile='quick',rounds=1,duration=60,
                 light_backend='socket',light_version=2,light_sources=meters)
        manifest=dict(config=cfg,kernel='test',driver='intel_idle',version=idlebench.VERSION,governors=['menu'])
        (src/'manifest.json').write_text(json.dumps(manifest))
        d=src/'r01-menu-desktop-light'
        d.mkdir()
        row=dict(workload=light.WORK,round=1,governor='menu',light_switches=8,
                 light_psys_active_W=4.123,light_psys_pause_W=2.123,light_psys_pause_J=76.428,
                 light_psys_active_J=82.46,ts_SysWatt=2.84,Sys_energy_J=158.886,
                 ts_PkgWatt=1,light_active_W=1.2,light_pause_W=.55,**dict.fromkeys(light.SWITCHES,3))
        (d/'result.json').write_text(json.dumps(row))
        content=html.generate(src).read_text()
        for phrase in ['Platform energy · PSys','psys=intel-rapl:1','4.123','2.123','8/8']:
            self.assertIn(phrase,content)
        self.assertNotIn('PSys phase readings unavailable',content)
        export_results.export(src,src/'share.tar.gz')
        with tarfile.open(src/'share.tar.gz') as f:
            self.assertEqual(json.load(f.extractfile('idlebench-results/manifest.json'))['config']['light_sources'],meters)
            self.assertEqual(json.load(f.extractfile('idlebench-results/r01-menu-desktop-light/result.json'))['light_psys_pause_J'],76.428)
