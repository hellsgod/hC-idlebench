# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
"""Unprivileged Desktop Light worker. Input protocol adapted from
hC-autofdo v1.4.0, workloads/desktop-workload-v1.0.sh.
"""
import contextlib
import json
import os
from pathlib import Path
import secrets
import select
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time

if __name__=='__main__':
    if os.geteuid()==0:
        raise SystemExit('Desktop Light must run as a desktop user')
    sys.path.insert(0,str(Path(__file__).resolve().parent))

from desktop_focus import Desktop
import desktop_light as light
import everyday as daily
import multitasking as multi

EVENT = struct.Struct('@llHHi')


def packets(dx, dy, wheel):
    # Linux input_event, as sent by ydotool mousemove on x86-64.
    x, y = (6, 8) if wheel else (0, 1)
    return (EVENT.pack(0, 0, 2, x, dx), EVENT.pack(0, 0, 2, y, dy),
            EVENT.pack(0, 0, 0, 0, 0))


def cli_move(dx, dy, wheel, env=None):
    command = ['ydotool', 'mousemove']
    if wheel:
        command.append('--wheel')
    subprocess.run(command + ['-x', str(dx), '-y', str(dy)], check=True,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=5, env=env)


def connect_input(mode):
    if mode == 'cli':
        return None
    path = os.getenv('YDOTOOL_SOCKET') or os.path.join(
        os.getenv('XDG_RUNTIME_DIR') or '/tmp', '.ydotool_socket')
    try:
        # Check both encodings using zero deltas on a private socket.
        with tempfile.TemporaryDirectory(prefix='hc-input-', dir='/tmp') as tmp:
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as probe:
                probe.bind(tmp + '/probe')
                probe.settimeout(0.25)
                for wheel in (False, True):
                    cli_move(0, 0, wheel, dict(os.environ, YDOTOOL_SOCKET=tmp+'/probe'))
                    for packet in packets(0, 0, wheel):
                        if probe.recv(128) != packet:
                            raise ValueError('unexpected ydotool event format')
        client = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        try:
            client.settimeout(1)
            client.connect(path)
        except OSError:
            client.close()
            raise
        return client
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        if mode == 'socket':
            raise
        print('WARNING: using ydotool CLI:', exc, file=sys.stderr)
        return None


# One persistent KWin script, one outstanding Next request. Target checks use
# the window under the cursor as well as the active window before every wheel.
PROGRAM = r"""
function next(sequence, state) {
    callDBus(SERVICE, '/Pointer', 'org.hc.Workload.Pointer', 'Next',
             JSON.stringify([sequence,state]), function(message) {
        if (!message) return;
        var q = JSON.parse(message);
        if (q.op === 'launch') {
            // Popen may have returned after activation. Inspect the current window too.
            var watched=null, finished=false;
            var checkActive=function() {
                if (finished) return;
                var active=workspace.activeWindow;
                if (watched !== active) {
                    if (watched && watched.captionChanged) watched.captionChanged.disconnect(checkActive);
                    watched=active;
                    if (watched && watched.captionChanged) watched.captionChanged.connect(checkActive);
                }
                if (handle(q) !== 'active') return;
                finished=true;
                workspace.windowActivated.disconnect(checkActive);
                if (watched && watched.captionChanged) watched.captionChanged.disconnect(checkActive);
                next(q.seq,'active');
            };
            workspace.windowActivated.connect(checkActive);
            checkActive();
            return;
        }
        var result = 'error';
        try { result = handle(q); } catch (e) { result = 'error'; }
        next(q.seq,result);
    });
}
function handle(q) {
    var candidates = workspace.windowList().filter(w => w.normalWindow && !w.minimized &&
        (q.pid ? (w.pid === q.pid && String(w.resourceClass).toLowerCase().includes('konsole'))
               : w.caption.includes(q.token)));
    if (candidates.length !== 1) return 'missing';
    var w = candidates[0];
    if (q.op === 'activate') {
        if (workspace.activeWindow === w) return 'already';
        workspace.activeWindow = w;
    }
    if (workspace.activeWindow !== w) return 'inactive';
    if (q.op !== 'position') return 'active';
    var r=w.frameGeometry, p=workspace.cursorPos;
    var stack=typeof workspace.stackingOrder === 'function' ? workspace.stackingOrder() : workspace.stackingOrder;
    if (!p || !stack || r.width < 160 || r.height < 160) return 'error';
    var top=null;
    for (var v of stack) {
        if (v.minimized || v.deleted || v.hidden || v.isOnCurrentDesktop === false ||
            v.isOnCurrentActivity === false) continue;
        if (!v.onAllDesktops && v.desktops && v.desktops.length && v.desktops.indexOf(workspace.currentDesktop)<0) continue;
        if (v.activities && v.activities.length && v.activities.indexOf(workspace.currentActivity)<0) continue;
        var g=v.frameGeometry;
        if (p.x>=g.x && p.x<g.x+g.width && p.y>=g.y && p.y<g.y+g.height) top=v;
    }
    return [Math.round(r.x+r.width*q.x-p.x),Math.round(r.y+r.height*q.y-p.y),top===w];
}
next(0,'ready');
"""


class LightDesk(Desktop):
    program=PROGRAM

    def next_request(self,sender,params,invocation):
        if sender==self.owner and self.pending is not None and self.waiter is None:
            try:
                seq,state=json.loads(params.unpack()[0])
            except (TypeError,ValueError):
                seq,state=None,None
            if seq==self.pending and state is not None:
                self.received_ns=time.monotonic_ns()
                self.waiter,self.result,self.pending=invocation,state,None
                self.loop.quit()
                return
        invocation.return_value(self.GLib.Variant('(s)',('',)))

    def request(self,op,kind,pid=0):
        self.sequence+=1
        self.pending,self.result=self.sequence,None
        self.reply(json.dumps(dict(seq=self.sequence,op=op,token=self.token(kind),
                                   pid=pid,x=.65 if kind=='dolphin' else .6,y=.6 if kind=='dolphin' else .55)))
        result=self.wait_result(12000 if op=='launch' else 2000)
        if result in (None,'error'):
            raise RuntimeError(f'KWin failed to confirm {op} for {kind}')
        return result

    def connected(self):
        if select.select([self.channel],[],[],0)[0]:
            raise InterruptedError('Controller disconnected')

    def move(self,dx,dy,wheel=False):
        self.connected()
        if self.client is None:
            cli_move(dx,dy,wheel)
        else:
            for packet in packets(dx,dy,wheel):
                self.client.send(packet)

    def position(self,kind,correct):
        for i in range(9):
            state=self.request('position',kind)
            if not isinstance(state,list) or len(state)!=3:
                raise RuntimeError('Target lost before input: '+kind)
            dx,dy,top=state
            if type(dx)!=int or type(dy)!=int:
                raise RuntimeError('Invalid cursor geometry')
            if top is True and max(abs(dx),abs(dy))<(14 if correct else 40):
                return i
            if not correct or i==8 or max(abs(dx),abs(dy))<2:
                raise RuntimeError('Pointer outside verified target: '+kind)
            self.move(*(max(-500,min(500,round(v*.65))) for v in (dx,dy)))
            time.sleep(.12)

    def interact(self,kind,check,reservation=None):
        corrections=self.position(kind,True)
        moves=scrolls=0
        # Short closed paths reduce excursions on small windows.
        for _ in range(1 if check else 4):
            for dx,dy in ((4,2),(-2,4),(-4,-2),(2,-4)):
                self.position(kind,False)
                self.move(dx,dy)
                moves+=1
                time.sleep(.08)
        corrections+=self.position(kind,True)
        for remaining in range(2 if check else 8,0,-1):
            if reservation is not None and remaining==2:
                multi.reserve(reservation)
            self.position(kind,False)
            self.move(0,-1,True)
            scrolls+=1
            time.sleep(.1)
        self.position(kind,False)
        return dict(moves=moves,scrolls=scrolls,corrections=corrections)


def prepare(root,desk):
    doc=root/(desk.token('kate')+'.txt')
    doc.write_text(''.join(f'{i:04d}    scheduler  memory  filesystem  desktop\n' for i in range(4096)))
    folder=root/desk.token('dolphin')
    folder.mkdir()
    for i in range(4096):
        (folder/f'document-{i:04d}.txt').symlink_to(doc)
    return {'dolphin':['dolphin','--new-window',str(folder)],'kate':['kate','-n',str(doc)],
            'konsole':['konsole','--separate','--workdir',str(root),'-e','/usr/bin/sleep','4']}


def launch_browser(desk,root,args,apps):
    env=dict(os.environ,XDG_DATA_HOME=str(root/'share'),XDG_CACHE_HOME=str(root/'cache'),
             XDG_STATE_HOME=str(root/'state'))
    # The KDE applications need this override, but the browser may load a different Qt build.
    env.pop('QT_QPA_PLATFORM',None)
    for key in daily.LANG_KEYS:
        env.pop(key,None)
    env.update(desk.browser_language)
    proc=apps['browser']=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=sys.stderr,
                                          start_new_session=True,env=env)
    try:
        if desk.request('launch','browser')!='active':
            raise RuntimeError('No active browser test window')
    finally:
        check_browser(proc,args[0])


def check_browser(proc,binary):
    code=proc.poll()
    if code is not None:
        reason=signal.Signals(-code).name if code<0 else f'exit status {code}'
        raise RuntimeError(f'{binary} exited before the browser check completed ({reason})')


def close_apps(desk,apps):
    try:
        if apps:
            desk.close_windows()
    finally:
        proc=apps.get('browser')
        if proc is not None:
            for sig in (signal.SIGTERM,signal.SIGKILL):
                try:
                    proc.wait(timeout=1.5)
                    break
                except subprocess.TimeoutExpired:
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(proc.pid,sig)
        for app in apps.values():
            with contextlib.suppress(subprocess.TimeoutExpired):
                app.wait(timeout=.5)


def browser_only(desk,root,binary,toolkit=daily.DEFAULT_TOOLKIT):
    args=daily.browser_command(root,desk.token('browser'),binary,toolkit)
    apps={}
    try:
        with desk.session('persistent'):
            launch_browser(desk,root,args,apps)
            time.sleep(4)
            check_browser(apps['browser'],binary)
            if desk.request('observe','browser')!='active':
                raise RuntimeError('The test page lost focus or closed')
    finally:
        close_apps(desk,apps)
    print(f'{binary} passed · KWin confirmed the local page and focus after 4 seconds')


def session(desk,commands,round_no,check,apps,browser=None,worker=None):
    events=[]
    start_cpu=time.process_time_ns()
    origin=time.monotonic_ns()
    if worker is not None:
        multi.start(worker,origin)
    phase=None
    def mark(label):
        desk.channel.sendall((label+'\n').encode())
        if desk.channel.recv(1)!=b'K':
            raise InterruptedError('Phase relay disconnected')
    steps=list((daily.plan if browser else light.plan)(round_no,check))
    for pos,(action,target) in enumerate(steps):
        reserve_next=(worker is not None and pos+1<len(steps)
                      and steps[pos+1][0] in ('launch','activate'))
        current='P' if action=='idle' else 'A'
        if not check and current!=phase:
            mark(current)
            phase=current
        desk.connected()
        extra={}
        if worker is not None and action in ('launch','activate'):
            requested=time.monotonic_ns()
            multi.trigger(worker,len(events))
            start=time.monotonic_ns()
            extra['sync_ms']=(start-requested)/1e6
        else:
            start=time.monotonic_ns()
        if action=='idle':
            if reserve_next:
                end_idle=start+int(target*1e9)
                time.sleep(max(0,target-multi.GUARD_MS/1000))
                multi.reserve(worker)
                time.sleep(max(0,(end_idle-time.monotonic_ns())/1e9))
            else:
                time.sleep(target)
        elif action=='launch':
            if target=='browser':
                launch_browser(desk,Path(commands['kate'][-1]).parent,commands[target],apps)
            else:
                proc=subprocess.Popen(commands[target],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL)
                apps[target]=proc
                pid=proc.pid if target=='konsole' else 0
                if desk.request('launch',target,pid)!='active':
                    raise RuntimeError('No active test window: '+target)
        elif action=='files':
            if reserve_next:  # Short check only, before Konsole
                multi.reserve(worker)
            extra=daily.run_files(Path(commands['kate'][-1]).parent,target)
        elif action=='wait_exit':
            if apps[target].wait(timeout=12):
                raise RuntimeError('Konsole failed')
        elif action=='activate':
            state=desk.request('activate',target)
            deadline=time.monotonic()+2
            while state=='inactive' and time.monotonic()<deadline:
                time.sleep(.01)
                state=desk.request('observe',target)
            if state!='active':
                raise RuntimeError(f'Unexpected focus for {target}: {state}')
        elif action=='interact':
            extra=desk.interact(target,check,worker) if reserve_next else desk.interact(target,check)
        else:
            raise ValueError(action)
        end=time.monotonic_ns()
        events.append(dict(action=action,target=target,start_ms=(start-origin)/1e6,
                           elapsed_ms=(end-start)/1e6,**extra))
    if not check:
        mark("E")
    metadata=dict(everyday_version=daily.VERSION,browser=browser) if browser else {}
    if worker is not None:
        metadata['background']=multi.collect(worker)
    return dict(version=light.VERSION,backend=desk.backend,round=round_no,events=events,**metadata,
                elapsed_ms=(end-origin)/1e6,cpu_ms=(time.process_time_ns()-start_cpu)/1e6)


def main():
    phase,backend=sys.argv[1:3]
    def stop(*_):
        raise SystemExit(130)
    signal.signal(signal.SIGTERM,stop)
    with tempfile.TemporaryDirectory(prefix='hc-light-') as temp,contextlib.ExitStack() as stack:
        desk=LightDesk(temp,'hc-light-'+secrets.token_hex(10))
        desk.browser_language=daily.language(json.loads(os.environ.pop('HC_BROWSER_LANGUAGE','{}')))
        if phase=='browser-check':
            return browser_only(desk,Path(temp),daily.browser(backend),sys.argv[3])
        desk.client=connect_input(backend)
        desk.backend='socket' if desk.client else 'cli'
        if desk.client is not None:
            stack.callback(desk.client.close)
        else:
            cli_move(0,0,False)
        if phase=='probe':
            with desk.session('persistent'):
                print(desk.backend)
            return
        commands=prepare(Path(temp),desk)
        browser=daily.browser(sys.argv[4]) if len(sys.argv)>4 else None
        if browser:
            commands['browser']=daily.prepare(Path(temp),desk.token('browser'),browser,sys.argv[5])
        worker=None
        if len(sys.argv)>6 and sys.argv[6]==multi.WORK:
            worker=stack.enter_context(multi.prepared(Path(temp),phase=='check'))
        channel=stack.enter_context(socket.socket(fileno=0))
        channel.settimeout(45)
        desk.channel=channel
        apps={}
        try:
            with desk.session('persistent'):
                channel.sendall(b'R')
                if channel.recv(1)!=b'G':
                    return
                data=session(desk,commands,int(sys.argv[3]),phase=='check',apps,browser,worker)
                channel.sendall(json.dumps(data,allow_nan=False).encode()+b'\n')
                channel.recv(1)
        finally:
            close_apps(desk,apps)


if __name__=='__main__':
    main()
