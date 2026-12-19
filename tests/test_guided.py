# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch,Mock
import curses
import guided
import tui
import idlebench
import overview


class Guided(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.gov=self.root/'current_governor'
        self.gov.write_text('teo')
        (self.root/'available_governors').write_text('menu teo nap')
        (self.root/'config.json').write_text(json.dumps({'governors':['teo']}))
        self.enterContext(patch.multiple(tui,BASE=self.root,SYS=self.root,GOV=self.gov))
        self.enterContext(patch('guided.shutil.which',return_value='/usr/bin/tool'))

    def run_steps(self,steps):
        with patch('tui.menu',side_effect=[0,8]),patch('guided.page',side_effect=steps) as pages:
            args=tui.setup(None)
        self.assertEqual(self.gov.read_text(),'teo')
        self.assertFalse((self.root/'results').exists())
        return args,pages

    def test_estimates(self):
        for index,name in enumerate(guided.PROFILES_ORDER):
            args,pages=self.run_steps([1,index,0])
            options=dict(zip(args[::2],args[1::2]))
            self.assertEqual(options['--reference'],'teo')
            self.assertEqual(options['--profile'],name)
            self.assertEqual(options['--report-priority'],'Responsive')
            self.assertEqual(options['--governors'],'menu,teo,nap')
            count=guided.plan(name,['menu','teo','nap'])[1]
            with patch.multiple(idlebench,SYS=self.root,GOV=self.gov),patch.object(
                    sys,'argv',['idlebench.py',*args,'--estimate']),patch('builtins.print') as log:
                idlebench.main()
            self.assertIn(f'{count} measurements',log.call_args.args[0])
            self.assertIn(f'{count} measurements',' '.join(pages.call_args.args[2]))

    def test_change_priority(self):
        args,_=self.run_steps([0,1,2,2,0,0])
        self.assertIn('Efficiency',args)
        self.assertIn('quick',args)

    def test_unsure(self):
        args,_=self.run_steps([3,2,0])
        self.assertIn('All',args)

    def test_stock(self):
        (self.root/'available_governors').write_text('menu teo')
        args,_=self.run_steps([0,1,0])
        self.assertIn('menu,teo',args)

    def test_cancel(self):
        self.assertIsNone(self.run_steps([0,1,3])[0])
        self.assertIsNone(self.run_steps([0,1,None,None,None])[0])

    def test_missing(self):
        with patch('guided.shutil.which',return_value=None):
            args,pages=self.run_steps([0,1,0,3])
        self.assertIsNone(args)
        self.assertIn('cyclictest',' '.join(pages.call_args.args[2]))
        self.assertNotIn('Start benchmark',pages.call_args.args[3])

    def test_single(self):
        (self.root/'available_governors').write_text('teo')
        args,pages=self.run_steps([0])
        self.assertIsNone(args)
        self.assertIn('at least two',pages.call_args.args[2][0])

    def test_about(self):
        with patch('tui.menu',side_effect=[7,8]),patch('tui.viewer') as viewer:
            self.assertIsNone(tui.setup(None))
        self.assertEqual(viewer.call_args.args[2],guided.ABOUT)

    def test_power(self):
        for d,kind in [('BAT0','Battery'),('AC','Mains')]:
            (self.root/d).mkdir()
            (self.root/d/'type').write_text(kind)
        (self.root/'BAT0/status').write_text('Discharging')
        self.assertIn('Battery',guided.power_source(self.root))
        (self.root/'AC/online').write_text('1')
        self.assertEqual(guided.power_source(self.root),'External power')

    def test_navigation(self):
        screen=Mock()
        screen.getmaxyx.return_value=(24,80)
        screen.getch.side_effect=[curses.KEY_DOWN,10]
        self.assertEqual(guided.page(screen,'Title',['Help'],['One','Two']),1)
        screen.getmaxyx.return_value=(14,48)
        screen.getch.side_effect=[10,ord('q')]
        self.assertIsNone(guided.page(screen,'Title',['line']*20,['Start benchmark']))

    def test_preference(self):
        d={name:({},['menu','teo'],[]) for name in overview.PRIORITIES}
        d['Responsive']=({},['nap'],[])
        self.assertEqual(overview.advice(d,'teo','Responsive')[0],'Consider switching to NAP')
        self.assertIn('Keep TEO',overview.advice(d,'teo','Balanced')[0])
        self.assertIn('priorities',overview.advice(d,'teo')[0])
        self.assertLess(overview.synthetic(d,'Responsive').index('Faster responses'),
                        overview.synthetic(d,'Responsive').index('Everyday balance'))

    def test_metadata_resume(self):
        from types import SimpleNamespace
        (self.root/'current_driver').write_text('test')
        args=SimpleNamespace(resume=False,report_priority='Responsive',calibration_from=None)
        output=self.root/'test-run'
        config={'profile':'standard','workloads':['idle'],'governors':['menu','teo']}
        with patch.multiple(idlebench,SYS=self.root,GOV=self.gov,metadata=lambda:{},binary_hashes=lambda req:{}),patch(
                'activity.preflight',return_value={'warnings':[]}),patch('builtins.print'),patch(
                'idlebench.subprocess.run',side_effect=RuntimeError('stop before measurement')):
            for resume in (False,True):
                args.resume=resume
                if resume:
                    args.report_priority=None
                with self.assertRaisesRegex(RuntimeError,'stop before measurement'):
                    idlebench.execute(args,config,['idle'],['menu','teo'],output,lambda:None)
                m=json.loads((output/'manifest.json').read_text())
                self.assertEqual(m['report_priority'],'Responsive')
                self.assertNotIn('report_priority',m['config'])

    def test_ladder_excluded_in_preview_and_runner(self):
        (self.root/'available_governors').write_text('ladder menu teo nap')
        for i,n in enumerate((24,72,120)):
            args,pages=self.run_steps([0,i,0])
            self.assertEqual(args[args.index('--governors')+1],'menu,teo,nap')
            self.assertEqual(args[args.index('--reference')+1],'teo')
            self.assertIn(f'{n} measurements',' '.join(pages.call_args.args[2]))
            self.assertIn('Compare       MENU, TEO, NAP',pages.call_args.args[2])
            with patch.multiple(idlebench,SYS=self.root,GOV=self.gov),patch.object(
                    sys,'argv',['idlebench.py',*args,'--estimate']),patch('builtins.print') as log:
                idlebench.main()
            self.assertIn(f'{n} measurements',log.call_args.args[0])

    def test_active_ladder_is_reference(self):
        (self.root/'available_governors').write_text('ladder menu teo nap')
        self.gov.write_text('ladder')
        with patch('guided.page',side_effect=[0,1,0]) as pages:
            args=guided.wizard(None,self.root,self.root,self.gov,{})
        self.assertEqual(args[args.index('--reference')+1],'ladder')
        self.assertIn('ladder,menu,teo,nap',args)
        self.assertIn('96 measurements',' '.join(pages.call_args.args[2]))

    def test_ladder_only_alternative(self):
        (self.root/'available_governors').write_text('ladder teo')
        args,pages=self.run_steps([0])
        self.assertIsNone(args)
        self.assertIn('Advanced benchmark to add LADDER',pages.call_args.args[2][0])

    def test_advanced_ladder_selectable(self):
        (self.root/'available_governors').write_text('ladder menu teo')
        with patch('tui.menu',side_effect=[1,1,0,3,9,0]):
            args=tui.setup(None)
        self.assertIn('teo,ladder',args)
