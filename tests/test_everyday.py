# SPDX-License-Identifier: GPL-3.0-only
import json
import socket
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

import desktop_light as light
import everyday as daily
import export_results, idlebench, light_helper, report, stability, tui
from test_light import simulate


def simulate_day(root,check=False,channel=None):
    desk=object.__new__(light_helper.LightDesk)
    desk.browser_language={}
    desk.channel=channel or Mock()
    if not channel:
        desk.channel.recv.return_value=b'K'
    desk.backend='socket'
    desk.connected=Mock()
    desk.move=Mock()
    desk.request=lambda op,*a:[0,0,True] if op=='position' else 'active'
    t=0
    def clock():
        nonlocal t
        t+=1000000
        return t
    def sleep(seconds):
        nonlocal t
        t+=round(seconds*1e9)
    commands=dict.fromkeys((*light.APPS,'browser'),[str(root/'note.txt')])
    def task(path,op):
        return dict(files=128,bytes=4194304,matches=32 if op=='search' else 0)
    with patch.object(daily,'run_files',task),patch('light_helper.time.monotonic_ns',clock),patch(
          'light_helper.time.sleep',sleep),patch('light_helper.subprocess.Popen',
          return_value=Mock(pid=123,poll=Mock(return_value=None),wait=Mock(return_value=0))):
        return light_helper.session(desk,commands,1,check,{},'brave')


class EverydayTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def test_real_local_tasks(self):
        args=daily.prepare(self.root,'hc-window','brave')
        self.assertIn('--user-data-dir='+str(self.root/'profile'),args)
        self.assertEqual(args[0],'brave')
        self.assertEqual(args[-2:],['--new-window',(self.root/'hc-window.html').as_uri()])
        self.assertNotIn('--no-sandbox',args)
        for folder in ('profile','share','state','cache'):
            self.assertTrue((self.root/folder).is_dir())
        self.assertIn('<title>hc-window</title>',(self.root/'hc-window.html').read_text())
        for op in daily.OPERATIONS:
            values=daily.operation(self.root,op)
            self.assertEqual(values['bytes'],4194304)
        self.assertEqual(len((self.root/'index.txt').read_text().splitlines()),32)
        self.assertEqual(len(list((self.root/'restored').iterdir())),128)

    def test_corrupted_copy(self):
        daily.prepare(self.root,'hc-window','chromium')
        daily.operation(self.root,'copy')
        (self.root/'copied'/daily.filename(0)).write_text('broken')
        with self.assertRaises(ValueError):
            daily.operation(self.root,'search')

    def test_session(self):
        for check in [True,False]:
            data=simulate_day(self.root,check)
            row=light.parse(json.dumps(data),1,'socket',check,'brave')
            self.assertEqual(row['light_switches'],3 if check else 12)
            self.assertEqual(row['light_scrolls'],12 if check else 120)
            self.assertEqual(row['light_moves'],24 if check else 240)
            self.assertEqual(row['light_actions'],24 if check else 42)
            self.assertTrue(daily.METRICS.issubset(row))
        for n in range(1,10):
            self.assertEqual(sum(t for a,t in daily.plan(n) if a=='idle'),60)
        self.assertNotEqual(daily.plan(1),daily.plan(2))

    def test_reject_incomplete(self):
        data=simulate_day(self.root)
        for binary in ['chromium',None]:
            with self.assertRaises(ValueError):
                light.parse(json.dumps(data),1,'socket',browser=binary)
        next(e for e in data['events'] if e['action']=='files')['files']=127
        with self.assertRaises(ValueError):
            light.parse(json.dumps(data),1,'socket',browser='brave')

    def test_real_relay(self):
        a,b=socket.socketpair()
        with a,b,subprocess.Popen([sys.executable,'-I',light.RELAY],stdin=b,
                                  stdout=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
            a.settimeout(4)
            self.assertEqual(a.recv(1),b'G')
            a.sendall(json.dumps(simulate_day(self.root,channel=a)).encode()+b'\n')
            raw,err=proc.communicate(timeout=4)
            self.assertEqual(proc.returncode,0,err)
            self.assertEqual(light.parse(raw,1,'socket',browser='brave')['light_switches'],12)

    def test_browser_choice(self):
        with patch('everyday.shutil.which',side_effect=lambda n,path:n=='chromium'):
            self.assertEqual(daily.browser(),'chromium')
            with self.assertRaises(ValueError):
                daily.browser('brave')
            with self.assertRaises(ValueError):
                daily.browser('/tmp/other')

    def test_mixed_reports(self):
        cfg=dict(workloads=light.WORKS[:2],profile='quick',rounds=1,duration=60,light_backend='socket',
                 light_version=2,everyday_toolkit='auto',everyday_language={'LANG':'de_CH.UTF-8'},everyday_browser='brave',everyday_version=daily.VERSION)
        manifest=dict(config=cfg,kernel='test',driver='acpi_idle',version=idlebench.VERSION,governors=['teo','menu'])
        (self.root/'manifest.json').write_text(json.dumps(manifest))
        for g in manifest['governors']:
            for work in light.WORKS[:2]:
                day=work==daily.WORK
                d=self.root/f'r01-{g}-{work}'
                d.mkdir()
                raw=simulate_day(self.root) if day else simulate()
                row=light.parse(json.dumps(raw),1,'socket',browser='brave' if day else None)
                row.update(workload=work,round=1,governor=g,ts_PkgWatt=11 if day else 5)
                (d/'result.json').write_text(json.dumps(row))
        html=report.generate(self.root).read_text()
        for phrase in ['LANG=de_CH.UTF-8','Requested toolkit: auto','Desktop Light summary','Desktop Everyday summary','Browser 4','12/12','8/8','Restore ms']:
            self.assertIn(phrase,html)
        self.assertNotIn('Individual switch timings are missing',html)
        self.assertNotIn('<h2>Overall scores',html)
        metrics=stability.analyse([self.root])['metrics']
        self.assertFalse(any(m['scored'] for m in metrics))
        self.assertEqual({m['workload'] for m in metrics if m['metric']=='everyday_search_ms'},{daily.WORK})
        archive=self.root/'public.tar.gz'
        export_results.export(self.root,archive)
        with tarfile.open(archive) as f:
            self.assertEqual(json.load(f.extractfile('idlebench-results/manifest.json'))['config']['everyday_browser'],'brave')
            self.assertNotIn('everyday_language',json.load(f.extractfile('idlebench-results/manifest.json'))['config'])
            self.assertIn('light_switch_12_ms',json.load(f.extractfile('idlebench-results/r01-teo-desktop-everyday/result.json')))

    def test_tui_cli(self):
        (self.root/'config.json').write_text('{"governors":["teo"]}')
        gov=self.root/'available_governors'
        gov.write_text('teo')
        for mode,expected in [(3,daily.WORK),(5,','.join(light.WORKS[:2]))]:
            with patch.multiple(tui,BASE=self.root,SYS=self.root,GOV=gov),patch('desktop.resolve_display',return_value='wayland-1'),patch(
                    'tui.menu',side_effect=[0,8,0,mode,3,1,7,6,0,9,0]):
                args=tui.setup(None)
            self.assertEqual(args[args.index('--workloads')+1],expected)
            self.assertEqual(args[args.index('--everyday-browser')+1],'brave')
            self.assertEqual(args[args.index('--everyday-toolkit')+1],'gtk')
            with patch.multiple(idlebench,SYS=self.root,GOV=gov),patch.object(
                    sys,'argv',['idlebench.py',*args,'--estimate']),patch('builtins.print') as output:
                idlebench.main()
            self.assertIn(('3' if mode==3 else '6')+' measurements',output.call_args.args[0])

    def test_check_without_sudo(self):
        with patch('idlebench.os.geteuid',return_value=1000),patch('everyday.browser',return_value='chromium'),patch(
            'desktop_light.smoke') as run,patch.object(sys,'argv',['idlebench.py','--check-desktop-everyday',
            '--wayland-display','wayland-1','--input-backend','socket']),patch('builtins.print'):
            idlebench.main()
        run.assert_called_once_with('wayland-1','socket','chromium','gtk',False)

    def test_browser_does_not_leak_into_light(self):
        data=simulate_day(self.root)
        data['events'][1]['target']='browser'
        with self.assertRaises(ValueError):
            light.parse(json.dumps(data),1,'socket',browser='brave')

    def test_default_profiles(self):
        self.assertTrue(all(daily.WORK not in items for items in idlebench.PROFILE_WORK.values()))


class BrowserTests(unittest.TestCase):
    def test_exit_before_window(self):
        desk=Mock(browser_language={})
        apps={}
        with tempfile.TemporaryDirectory() as tmp:
            def missing(*args):
                apps['browser'].wait(timeout=5)
                raise RuntimeError('missing window')
            desk.request.side_effect=missing
            with self.assertRaisesRegex(RuntimeError,'exit status 7'):
                light_helper.launch_browser(desk,Path(tmp),[sys.executable,'-c','raise SystemExit(7)'],apps)

    def test_signal(self):
        with self.assertRaisesRegex(RuntimeError,'SIGSEGV'):
            light_helper.check_browser(Mock(poll=Mock(return_value=-11)),'brave')

    def test_browser_only(self):
        import contextlib
        desk=Mock(browser_language={})
        desk.token.return_value='test-browser'
        desk.session.return_value=contextlib.nullcontext()
        desk.request.return_value='active'
        proc=Mock()
        proc.poll.return_value=None
        with tempfile.TemporaryDirectory() as tmp, patch('builtins.print'), patch('light_helper.time.sleep'), patch(
                'light_helper.subprocess.Popen',return_value=proc) as start:
            light_helper.browser_only(desk,Path(tmp),'brave')
            self.assertEqual(start.call_args.args[0][0],'brave')
            self.assertEqual(start.call_args.kwargs['env']['XDG_CACHE_HOME'],tmp+'/cache')
            self.assertEqual([c.args[0] for c in desk.request.call_args_list],['launch','observe'])
            desk.close_windows.assert_called_once()
            desk.interact.assert_not_called()

    def test_platform_override_is_local_to_browser(self):
        import os
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,
                QT_QPA_PLATFORM='wayland',WAYLAND_DISPLAY='wayland-1'):
            root=Path(tmp)
            desk=Mock(browser_language={})
            apps={}
            def confirm(*args):
                self.assertEqual(apps['browser'].wait(timeout=5),0)
                return 'active'
            desk.request.side_effect=confirm
            args=daily.browser_command(root,'token','brave')
            self.assertIn('--ui-toolkit=gtk',args)
            self.assertIn('--ozone-platform=wayland',args)
            script="""import os
assert 'QT_QPA_PLATFORM' not in os.environ
assert os.environ['WAYLAND_DISPLAY']=='wayland-1'
"""
            with self.assertRaisesRegex(RuntimeError,'exit status 0'):
                light_helper.launch_browser(desk,root,[sys.executable,'-c',script],apps)
            self.assertEqual(os.environ['QT_QPA_PLATFORM'],'wayland')

    def test_browser_environment(self):
        import os
        locale={'LANG':'de_CH.UTF-8','LANGUAGE':'de_CH:de','LC_MESSAGES':'de_DE.UTF-8','LC_ALL':'de_CH.UTF-8'}
        with patch.dict(os.environ,{**locale,'UNRELATED':'secret'},clear=True),patch(
                'desktop.user_options',side_effect=lambda d:dict(env={'WAYLAND_DISPLAY':d})):
            self.assertNotIn('HC_BROWSER_LANGUAGE',light.options('wayland-1')['env'])
            values=json.loads(light.options('wayland-1','brave')['env']['HC_BROWSER_LANGUAGE'])
            self.assertEqual(values,locale)
        desk=Mock(browser_language=values)
        desk.request.return_value='active'
        with patch('light_helper.subprocess.Popen') as start:
            start.return_value.poll.return_value=None
            light_helper.launch_browser(desk,Path('/tmp'),['brave'],{})
            self.assertEqual(daily.language(start.call_args.kwargs['env']),locale)

    def test_auto_opt_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            args=daily.browser_command(Path(tmp),'token','brave','auto')
            self.assertNotIn('--ui-toolkit=gtk',args)
            self.assertIn('--ozone-platform=wayland',args)
        with self.assertRaises(ValueError):
            daily.browser_command(Path('/tmp'),'token','brave','invalid')

    def test_invalid_locale(self):
        self.assertEqual(daily.language({'LC_ALL':'','LANG':'../foo','LANGUAGE':'de\n','LC_MESSAGES':'C'}),{'LC_MESSAGES':'C'})

    def test_browser_cli_default_and_override(self):
        for extra,expected in [([], 'gtk'),(['--everyday-toolkit','auto'], 'auto')]:
            with patch('idlebench.os.geteuid',return_value=1000),patch('everyday.browser',return_value='brave'),patch(
                    'desktop_light.browser_check') as check,patch.object(sys,'argv',['idlebench.py',
                    '--check-everyday-browser','--wayland-display','wayland-1',*extra]),patch('builtins.print'):
                idlebench.main()
            check.assert_called_once_with('wayland-1','brave',expected)
