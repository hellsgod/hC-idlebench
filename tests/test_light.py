# SPDX-License-Identifier: GPL-3.0-only
import contextlib
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import Mock,patch
import desktop_light as light
import light_helper as helper
import idlebench, report, stability, tui, export_results


def simulate(round_no=1,check=False,channel=None):
    desk=object.__new__(helper.LightDesk)
    desk.connected=Mock()
    desk.move=Mock()
    desk.channel=Mock()
    desk.channel.recv.return_value=b'K'
    if channel is not None:
        desk.channel=channel
    desk.backend='socket'
    desk.request=lambda op,*a:[0,0,True] if op=='position' else 'active'
    t=0
    def clock():
        nonlocal t
        t+=1000000
        return t
    def sleep(seconds):
        nonlocal t
        t+=round(seconds*1e9)
    with patch('light_helper.time.monotonic_ns',clock),patch('light_helper.time.sleep',sleep),patch(
            'light_helper.subprocess.Popen',return_value=Mock(pid=123,wait=Mock(return_value=0))):
        data=helper.session(desk,dict.fromkeys(light.APPS,['dummy']),round_no,check,{})
    return data


class LightTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def test_schedule(self):
        self.assertEqual(light.plan(2),light.plan(2))
        self.assertNotEqual(light.plan(1),light.plan(2))
        for n in range(1,21):
            self.assertEqual(sum(v for a,v in light.plan(n) if a=='idle'),36)
        for check in (True,False):
            raw=simulate(1,check)
            row=light.parse(json.dumps(raw),1,'socket',check)
            self.assertEqual(row['light_actions'],16 if check else 28)
            self.assertEqual(row['light_switches'],2 if check else 8)
            self.assertEqual(row['light_moves'],16 if check else 160)
            self.assertEqual(row['light_scrolls'],8 if check else 80)

    def test_reject_partial_and_wrong_runs(self):
        raw=simulate()
        for n,backend in [(1,'cli'),(2,'socket')]:
            with self.assertRaises(ValueError):
                light.parse(json.dumps(raw),n,backend)
        raw['events'][2]['scrolls']=19
        with self.assertRaises(ValueError):
            light.parse(json.dumps(raw),1,'socket')
        raw=simulate()
        raw['events'].pop()
        with self.assertRaises(ValueError):
            light.parse(json.dumps(raw),1,'socket')

    def test_persistent_handshake(self):
        desk=object.__new__(helper.LightDesk)
        desk.owner='kwin'
        desk.service='helper'
        desk.name='light'
        desk.waiter=None
        desk.GLib=Mock()
        desk.loop=Mock()
        desk.load=Mock(return_value='/script')
        desk.scripting=Mock()
        params=Mock()
        params.unpack.return_value=(' [0,"ready"]',)
        request=Mock()
        desk.call=lambda *_:desk.next_request('kwin',params,request)
        with desk.session('persistent'):
            self.assertGreaterEqual(desk.setup_ms,0)
            self.assertIs(desk.waiter,request)
        request.return_value.assert_called_once()
        desk.scripting.assert_called_once_with('unloadScript','s','light')

    def test_phase_relay(self):
        import light_relay
        import concurrent.futures
        directory=self.root/'pkg'
        directory.mkdir()
        (directory/'name').write_text('package-0')
        (directory/'max_energy_range_uj').write_text('100000000')
        meter=directory/'energy_uj'
        meter.write_text('0')
        trace=simulate()
        phases='PAPAPAPAPAPE'
        with contextlib.ExitStack() as stack:
            a,b=socket.socketpair()
            stack.enter_context(a)
            stack.enter_context(b)
            a.settimeout(2)
            b.settimeout(2)
            with concurrent.futures.ThreadPoolExecutor(1) as pool:
                f=pool.submit(light_relay.relay,b,light_relay.counters(self.root))
                self.assertEqual(a.recv(1),b'G')
                for i,c in enumerate(phases):
                    meter.write_text(str((99000000+2000000*i)%100000000))
                    a.sendall(c.encode()+b'\n')
                    self.assertEqual(a.recv(1),b'K')
                a.sendall(json.dumps(trace).encode()+b'\n')
                data=f.result(timeout=2)
        samples=data['powercap']['samples']
        t=0
        for i,entry in enumerate(samples):
            entry[1]=t
            t+=int(1e9*(6 if i%2==0 else 4))
        row=dict(light_idle_s=36,light_active_s=20)
        result=light.phase_energy(data['powercap'],row)
        self.assertEqual(result['light_pause_J'],12)
        self.assertEqual(result['light_active_J'],10)
        self.assertEqual(result['light_active_W'],.5)
        samples.pop()
        self.assertEqual(light.phase_energy(data['powercap'],row),{})
        self.assertEqual(light.phase_energy(None,row),{})

    def test_real_relay_command(self):
        a,b=socket.socketpair()
        with a,b,subprocess.Popen([sys.executable,'-I',light.RELAY],stdin=b,
                                  stdout=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
            a.settimeout(4)
            self.assertEqual(a.recv(1),b'G')
            a.sendall(json.dumps(simulate(channel=a)).encode()+b'\n')
            raw,err=proc.communicate(timeout=4)
            self.assertEqual(proc.returncode,0,err)
            self.assertEqual(light.parse(raw,1,'socket')['light_switches'],8)

    def test_nap_irq(self):
        row={'governor':'nap','ts_IRQ':600,'ts_duration_s':30}
        start={'stats':'other 132\nprewake 21 promote 1'}
        end={'stats':'prewake 63 promote 1'}
        light.diagnostics(row,end,start)
        self.assertNotIn('light_prewake_delta',row)
        light.diagnostics(row,start,end)
        self.assertEqual(row['light_prewake_delta'],42)
        self.assertEqual(row['light_irq_s'],20)
        for g,changed in [('menu',0),('nap',1)]:
            row={'governor':g,'nap_config_changed':changed}
            light.diagnostics(row,start,end)
            self.assertNotIn('light_prewake_delta',row)

    def test_dataset(self):
        desk=object.__new__(helper.LightDesk)
        desk.name='hc-test'
        commands=helper.prepare(self.root,desk)
        folder=Path(commands['dolphin'][-1])
        self.assertEqual(len(list(folder.iterdir())),4096)
        self.assertEqual((folder/'document-4095.txt').resolve(),Path(commands['kate'][-1]))

    def test_lost_focus_and_occlusion(self):
        for bad in ('inactive','missing',[0,0,False]):
            desk=object.__new__(helper.LightDesk)
            desk.request=Mock(side_effect=[[0,0,True]]*6+[bad])
            desk.move=Mock()
            with patch('light_helper.time.sleep'),self.assertRaises(RuntimeError):
                desk.interact('kate',True)
            self.assertEqual(desk.move.call_count,4)

    def test_abort_stops_input(self):
        desk=object.__new__(helper.LightDesk)
        desk.channel=Mock()
        desk.client=Mock()
        with patch('light_helper.select.select',return_value=([desk.channel],[],[])),self.assertRaises(InterruptedError):
            desk.move(0,-1,True)
        desk.client.send.assert_not_called()

    def test_protocol(self):
        with patch('light_helper.socket.socket') as sock,patch('light_helper.cli_move'),patch('sys.stderr'):
            probe=sock.return_value.__enter__.return_value
            probe.recv.side_effect=[bytes(24),bytes(24)]
            self.assertIsNone(helper.connect_input('auto'))
            with self.assertRaises(ValueError):
                helper.connect_input('socket')
            probe.recv.side_effect=[p for wheel in (False,True) for p in helper.packets(0,0,wheel)]
            self.assertIs(helper.connect_input('socket'),sock.return_value)
            sock.return_value.connect.assert_called_once()

    @unittest.skipUnless(shutil.which('node'),'Optional JS runtime')
    def test_kwin_program(self):
        code="""
const assert=require('node:assert');
let reply,latest;
function callDBus(s,p,i,m,payload,cb){reply=cb;latest=JSON.parse(payload);}
let win={normalWindow:true,caption:'hc-kate',frameGeometry:{x:0,y:0,width:1000,height:800}};
let term={normalWindow:true,caption:'Terminal',pid:123,resourceClass:'konsole',frameGeometry:win.frameGeometry};
let workspace={windowList:()=>[win,term],activeWindow:term,stackingOrder:[term,win],cursorPos:{x:600,y:440}};
"""+helper.PROGRAM.replace('SERVICE','"mock"')+"""
assert.deepEqual(latest,[0,'ready']);
let q={seq:1,op:'position',token:'hc-kate',x:0.6,y:0.55};
function ask(op,pid=0){reply(JSON.stringify({...q,op,pid}));return latest[1];}
function signal() {
  const handlers=new Set();
  return {connect:f=>handlers.add(f), disconnect:f=>handlers.delete(f),
          emit:()=>[...handlers].forEach(f=>f()),count:()=>handlers.size};
}
workspace.windowActivated=signal();
term.captionChanged=signal();
win.captionChanged=signal();
assert.equal(ask('launch',123),'active');
assert.equal(workspace.windowActivated.count(),0);
win.caption='pending';
let previous=latest;
ask('launch');
assert.strictEqual(latest,previous);
workspace.activeWindow=win;
workspace.windowActivated.emit();
assert.strictEqual(latest,previous);
win.caption='hc-kate';
win.captionChanged.emit();
assert.equal(latest[1],'active');
assert.equal(workspace.windowActivated.count()+term.captionChanged.count()+win.captionChanged.count(),0);
workspace.activeWindow=term;
assert.equal(ask('position'),'inactive');
assert.equal(ask('observe',123),'active');
assert.equal(ask('observe',124),'missing');
assert.equal(ask('activate'),'active');
assert.equal(ask('activate'),'already');
assert.deepEqual(ask('position'),[0,0,true]);
workspace.stackingOrder=[win,term];
assert.deepEqual(ask('position'),[0,0,false]);
reply('');
"""
        subprocess.run(['node','-e',code],check=True)

    def test_report_export(self):
        cfg=dict(workloads=[light.WORK],profile='quick',rounds=3,duration=60,light_backend='socket',light_version=2)
        manifest=dict(config=cfg,kernel='test',driver='acpi_idle',version=idlebench.VERSION,governors=['teo'])
        (self.root/'manifest.json').write_text(json.dumps(manifest))
        for i in range(1,4):
            d=self.root/f'r{i:02d}-teo-desktop-light'
            d.mkdir()
            row=light.parse(json.dumps(simulate(i)),i,'socket')
            row.update(workload=light.WORK,round=i,governor='teo',ts_PkgWatt=15,ts_Busy=1,Pkg_energy_J=900)
            (d/'result.json').write_text(json.dumps(row))
        html=report.generate(self.root).read_text()
        self.assertIn('Desktop Light · experimental',html)
        self.assertNotIn('<h2>Overall scores',html)
        self.assertNotIn('Metric stability unavailable',html)
        self.assertIn('Round stability',html)
        self.assertIn('Eight explicit switches',html)
        self.assertIn('Phase energy is unavailable',html)
        self.assertIn('Planned governor order',html)
        analysis=stability.analyse([self.root])
        self.assertFalse(any(r['scored'] for r in analysis['metrics']))
        archive=self.root/'public.tar.gz'
        export_results.export(self.root,archive)
        with tarfile.open(archive) as f:
            self.assertIn('light_scrolls',json.load(f.extractfile('idlebench-results/r01-teo-desktop-light/result.json')))

    def test_tui(self):
        (self.root/'config.json').write_text('{"governors":["teo"]}')
        gov=self.root/'available_governors'
        gov.write_text('teo')
        with patch.multiple(tui,BASE=self.root,SYS=self.root,GOV=gov),patch('desktop.resolve_display',return_value='wayland-1'),patch(
                'tui.menu',side_effect=[1,8,0,1,1,1,7,9,0]):
            args=tui.setup(None)
        self.assertEqual(args[args.index('--workloads')+1],light.WORK)
        self.assertEqual(args[args.index('--input-backend')+1],'socket')
        with patch.multiple(idlebench,SYS=self.root,GOV=gov),patch.object(
                sys,'argv',['idlebench.py',*args,'--estimate']),patch('builtins.print') as output:
            idlebench.main()
        self.assertIn('3 measurements',output.call_args.args[0])
