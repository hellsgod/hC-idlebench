# SPDX-License-Identifier: GPL-3.0-only
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

import tui
import idlebench
import desktop


class DesktopMenu(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        (self.root/'config.json').write_text(json.dumps(dict(governors=['menu','teo','nap'])))
        (self.root/'available_governors').write_text('menu teo nap')
        self.gov=self.root/'current_governor'
        self.gov.write_text('teo')
        self.enterContext(patch.multiple(tui,BASE=self.root,SYS=self.root,GOV=self.gov))

    def test_teo_validation_run(self):
        path=[0,0,list(tui.PROFILES).index('quick'),1,0,2,3,3,2,7,0,1,2,4,9,8,0]
        with patch('tui.menu',side_effect=path) as menu,patch('desktop.check',return_value='wayland-1'):
            args=tui.setup(None)
        options=dict(zip(args[::2],args[1::2]))
        self.assertEqual(options['--governors'],'teo')
        self.assertEqual(options['--reference'],'teo')
        self.assertEqual(options['--workloads'],'desktop-50')
        self.assertEqual(options['--profile'],'quick')
        self.assertEqual(options['--runs'],'3')
        self.assertEqual(options['--focus-gc'],'normal')
        self.assertEqual(options['--focus-mode'],'persistent')
        self.assertEqual(options['--focus-interval'],'fixed')
        estimate=menu.call_args_list[-2].args[2][8]
        self.assertIn('3 measurements',estimate)
        with patch.multiple(idlebench,SYS=self.root,GOV=self.gov),patch.object(
                sys,'argv',['idlebench.py',*args,'--estimate']),patch('builtins.print') as output:
            idlebench.main()
        self.assertIn(output.call_args.args[0].split(': ')[1].split(' minutes')[0]+' min',estimate)

    def test_only_full_load_and_custom_check(self):
        with patch('tui.menu',side_effect=[0,7,1,2,3,5,1,6,3,7,0,8,None,8,0]),patch(
                'desktop.check',return_value='wayland-1'),patch('tui.desktop_check') as check:
            args=tui.setup(None)
        options=check.call_args.args[2]
        self.assertEqual((options.mode,options.interval,options.gc),('legacy','long','trace'))
        self.assertEqual(args[args.index('--workloads')+1],'desktop-100')
        self.assertTrue(set(options.options()).issubset(args))

    def test_off_restores_synthetic_selection(self):
        with patch('tui.menu',side_effect=[0,7,1,0,9,8,0]),patch('desktop.check') as check:
            args=tui.setup(None)
        self.assertNotIn('--focus-mode',args)
        self.assertEqual(args[args.index('--workloads')+1].split(','),tui.PROFILE_WORK['standard'])
        check.assert_not_called()

    def test_main_check_without_governor_interface(self):
        self.gov.unlink()
        with patch('tui.menu',side_effect=[4,6]),patch('tui.desktop_check') as check:
            self.assertIsNone(tui.setup(None))
        self.assertEqual(check.call_args.args[2],tui.DesktopOptions())

    def test_check_returns_to_screen_after_error(self):
        screen=Mock()
        with patch('tui.os.geteuid',return_value=1000),patch('tui.curses') as curses,patch(
                'tui.subprocess.run',side_effect=subprocess.CalledProcessError(1,'test')) as run,patch(
                'builtins.input'),patch('builtins.print'):
            tui.desktop_check(screen,{'wayland_display':'wayland-2'},tui.DesktopOptions(gc='disabled'))
        args=run.call_args.args[0]
        self.assertNotIn('sudo',args)
        self.assertIn('--check-desktop',args)
        self.assertIn('disabled',args)
        self.assertIn('wayland-2',args)
        curses.reset_prog_mode.assert_called_once()
        screen.refresh.assert_called_once()

    def test_check_version(self):
        with patch.object(sys,'argv',['idlebench.py','--check-desktop']),patch(
                'os.geteuid',return_value=1000),patch('desktop.smoke') as smoke,patch('builtins.print') as output:
            idlebench.main()
        self.assertIn(idlebench.VERSION,output.call_args.args[0])
        smoke.assert_called_once()
