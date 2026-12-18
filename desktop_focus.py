# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
"""Unprivileged Plasma helper. Focus protocol adapted from hC-regression-tester
v0.5.1 desktop-workload-v1.0.sh. No synthetic keyboard or pointer events.
"""
import contextlib
import gc
import hashlib
import json
import os
from pathlib import Path
import random
import secrets
import signal
import socket
import subprocess
import statistics
import sys
import tempfile
import time

PERSISTENT = r'''var target = null;
var sequence = 0;
function next(state) {
    target = null;
    callDBus(SERVICE, '/Pointer', 'org.hc.Workload.Pointer', 'Next',
             JSON.stringify([sequence, state]), function(message) {
        if (!message) return;
        var req = JSON.parse(message);
        sequence = req[0];
        var w = workspace.windowList().find(x => x.normalWindow &&
            !x.minimized && x.caption.indexOf(req[1]) !== -1);
        if (!w) return next('missing');
        if (workspace.activeWindow === w) return next('already');
        target = w;
        workspace.activeWindow = w;
        if (target && workspace.activeWindow === target) next('changed');
    });
}
workspace.windowActivated.connect(function(w) {
    if (target && w === target) next('changed');
});
next('ready');
'''


POINTER = r'''function locationState() {
    try {
        var p = workspace.cursorPos;
        if (!p || !Number.isFinite(p.x) || !Number.isFinite(p.y)) return 'unknown';
        var matches = workspace.windowList().filter(w => w.normalWindow && !w.minimized &&
            w.caption.indexOf(DOLPHIN_TOKEN) !== -1);
        if (matches.length !== 1) return 'unknown';
        var r = matches[0].frameGeometry;
        if (!r || ![r.x,r.y,r.width,r.height].every(Number.isFinite) ||
            r.width <= 0 || r.height <= 0) return 'unknown';
        return p.x >= r.x && p.x < r.x+r.width && p.y >= r.y && p.y < r.y+r.height
            ? 'inside' : 'outside';
    } catch (e) { return 'unknown'; }
}
callDBus(SERVICE, '/Pointer', 'org.hc.Workload.Pointer', 'Result',
         JSON.stringify([PROBE_ID, locationState()]));
'''


class Desktop:
    def __init__(self, scratch, name):
        from gi.repository import Gio, GLib
        self.GLib = GLib
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.loop = GLib.MainLoop()
        self.path = Path(scratch) / 'kwin.js'
        self.name = name
        self.sequence = 0
        self.pending = None
        self.waiter = None
        self.service = self.bus.get_unique_name()
        self.owner = self.call('org.freedesktop.DBus', '/org/freedesktop/DBus',
                               'org.freedesktop.DBus', 'GetNameOwner', 's', 'org.kde.KWin')[0]
        try:
            pid = self.call('org.freedesktop.DBus','/org/freedesktop/DBus','org.freedesktop.DBus',
                            'GetConnectionUnixProcessID','s',self.owner)[0]
            self.proc = Path('/proc')/str(pid)/'stat'
        except GLib.Error:
            pass
        xml = """<node><interface name="org.hc.Workload.Pointer">
            <method name="Result"><arg type="s" direction="in"/></method>
            <method name="Next"><arg type="s" direction="in"/><arg type="s" direction="out"/></method>
            </interface></node>"""
        interface = Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0]
        self.bus.register_object('/Pointer', interface, self.receive, None, None)

    def call(self, dest, path, interface, method, signature='', *args):
        params = self.GLib.Variant('(' + signature + ')', args)
        return self.bus.call_sync(dest, path, interface, method, params,
                                  None, 0, 5000, None).unpack()

    def receive(self, bus, sender, path, interface, method, params, invocation):
        if method == 'Next':
            return self.next_request(sender,params,invocation)
        invocation.return_value(None)
        if sender != self.owner or self.pending is None:
            return
        try:
            seq, result = json.loads(params.unpack()[0])
        except (TypeError, ValueError):
            return
        if seq == self.pending:
            self.received_ns = time.monotonic_ns(); self.result = result
            self.loop.quit()

    def scripting(self, method, signature, *args):
        return self.call(self.owner, '/Scripting', 'org.kde.kwin.Scripting',
                         method, signature, *args)

    def next_request(self, sender, params, invocation):
        # Hold one request until Python releases the next activation. No polling.
        if sender == self.owner and self.pending is not None and self.waiter is None:
            try:
                seq, state = json.loads(params.unpack()[0])
            except (ValueError,TypeError):
                seq, state = None, None
            if seq == self.pending and state in ('ready','changed','missing','already'):
                self.received_ns = time.monotonic_ns()
                self.waiter = invocation
                self.result = state
                self.loop.quit()
                return
        invocation.return_value(self.GLib.Variant('(s)',('',)))

    def reply(self, value):
        waiter,self.waiter = self.waiter,None
        waiter.return_value(self.GLib.Variant('(s)',(value,)))

    def wait_result(self,timeout_ms=2000):
        timer = self.GLib.timeout_source_new(timeout_ms)
        timer.set_callback(lambda *_: (self.loop.quit(), False)[1])
        timer.attach(None)
        try:
            if self.result is None:
                self.loop.run()
            return self.result
        finally:
            self.pending = None
            timer.destroy()

    def load(self,script):
        self.path.write_text(script)
        sid = self.scripting('loadScript','ss',str(self.path),self.name)[0]
        if sid < 0:
            raise RuntimeError('KWin rejected script')
        return '/Scripting/Script'+str(sid)

    @contextlib.contextmanager
    def session(self,mode):
        self.mode = mode
        self.setup_ms = 0
        if mode == 'legacy':
            yield
            return
        start = time.monotonic_ns()
        path = self.load(getattr(self,'program',PERSISTENT).replace('SERVICE',json.dumps(self.service)))
        try:
            self.pending,self.result = 0,None
            self.call(self.owner,path,'org.kde.kwin.Script','run')
            if self.wait_result() != 'ready':
                raise RuntimeError('No persistent KWin handshake. Try --focus-mode legacy')
            self.setup_ms = (self.received_ns-start)/1e6
            yield
        finally:
            try:
                if self.waiter is not None:
                    self.reply('')
            finally:
                self.scripting('unloadScript','s',self.name)

    def run_script(self, script, query=False):
        begin = time.monotonic_ns()
        path = self.load(script)
        try:
            self.dispatch_ns = time.monotonic_ns()
            self.load_ms = (self.dispatch_ns-begin)/1e6
            if query:
                self.pending,self.result = self.sequence,None
            self.call(self.owner,path,'org.kde.kwin.Script','run')
            if query:
                return self.wait_result()
            time.sleep(.4)
        finally:
            start = time.monotonic_ns()
            self.scripting('unloadScript', 's', self.name)
            self.unload_ms = (time.monotonic_ns()-start)/1e6

    def pointer(self):
        # Negative IDs keep delayed replies separate from subsequent probes.
        self.probe_id = getattr(self,'probe_id',0)-1
        script = POINTER.replace('DOLPHIN_TOKEN',json.dumps(self.token('dolphin')))
        self.sequence = self.probe_id
        script = script.replace('PROBE_ID',str(self.probe_id))
        try:
            state = self.run_script(script.replace('SERVICE',json.dumps(self.service)),query=True)
            return state if state in ('inside','outside') else 'unknown'
        except (self.GLib.Error,RuntimeError,OSError):
            return 'unknown'
        finally:
            self.sequence = 0
            self.pending = None

    def snapshot(self):
        try:
            fields = self.proc.read_text().rsplit(')',1)[1].split()
            return (fields[19], (int(fields[11])+int(fields[12]))/os.sysconf('SC_CLK_TCK'),
                    int(fields[21])*os.sysconf('SC_PAGE_SIZE')/1048576)
        except (AttributeError,OSError,ValueError,IndexError):
            return None

    def token(self, kind):
        return self.name + '-' + kind

    def focus(self, kind):
        if getattr(self,'mode','legacy') == 'persistent':
            self.sequence += 1
            self.pending,self.result = self.sequence,None
            request = json.dumps([self.sequence,self.token(kind)])
            self.dispatch_ns = time.monotonic_ns()
            self.reply(request)
            result = self.wait_result()
            if result != 'changed':
                raise RuntimeError(f'Focus {kind}: {result or "timeout"}')
            return (self.received_ns-self.dispatch_ns)/1e6
        # Legacy retains the rc2 write/load/IPC interval, excluding unload.
        self.sequence += 1
        script = """
var target = workspace.windowList().find(w => w.normalWindow &&
    !w.minimized && w.caption.indexOf(TOKEN) !== -1);
var sent = false;
function reportFocus(state) {
    if (sent) return;
    sent = true;
    callDBus(SERVICE, '/Pointer', 'org.hc.Workload.Pointer', 'Result',
             JSON.stringify([SEQUENCE, state]));
}
if (!target) reportFocus('missing');
else if (workspace.activeWindow === target) reportFocus('already');
else {
    workspace.windowActivated.connect(function(w) {
        if (w === target) reportFocus('changed');
    });
    workspace.activeWindow = target;
    if (workspace.activeWindow === target) reportFocus('changed');
}
""".replace('TOKEN', json.dumps(self.token(kind))).replace(
            'SERVICE', json.dumps(self.service)).replace('SEQUENCE', str(self.sequence))
        start = time.monotonic_ns()
        result = self.run_script(script, query=True)
        if result != 'changed':
            raise RuntimeError(f'Focus {kind}: {result or "timeout"}')
        return (self.received_ns-start)/1e6

    def close_windows(self):
        self.run_script("""
for (const w of workspace.windowList()) {
    if (w.normalWindow && w.caption.includes(TOKEN)) w.closeWindow();
}
""".replace('TOKEN', json.dumps(self.name + '-')))


def burn(parent):
    while os.getppid() == parent:
        hashlib.sha256(bytes(16384)).digest()


@contextlib.contextmanager
def background(count):
    children = []
    def check():
        if any(p.poll() is not None for p in children):
            raise RuntimeError('Desktop CPU worker exited early')
    try:
        for _ in range(count):
            children.append(subprocess.Popen(
                [sys.executable,'-I',__file__,'burn',str(os.getpid())],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL))
        time.sleep(2)
        check()
        yield
        check()
    finally:
        for child in children:
            child.terminate()
        for child in children:
            child.wait()


def pauses(pairs, interval, seed):
    if interval in ('fixed','short','long'):
        return [{'fixed':250,'short':125,'long':500}[interval]] * (2*pairs)
    if interval != 'jitter':
        raise ValueError('Unknown focus interval')
    rng = random.Random(seed)
    def series():
        offsets = [rng.randint(0,50) for _ in range(pairs//2)]
        values = [250+d for d in offsets] + [250-d for d in offsets] + [250]*(pairs%2)
        rng.shuffle(values)
        return values
    return [ms for pair in zip(series(),series()) for ms in pair]


@contextlib.contextmanager
def track_gc(mode):
    """Observe only this helper during sampling. Keep the callback small."""
    if mode not in ('trace','disabled','normal'):
        raise ValueError('Invalid GC mode')
    events = []
    enabled = gc.isenabled()
    start = None

    def callback(phase, info):
        nonlocal start
        now = time.monotonic_ns()
        if phase == 'start':
            start = now
        elif phase == 'stop' and start is not None:
            events.append((start,now,info['generation']))
            start = None

    try:
        if mode == 'disabled':
            gc.disable()
        elif mode == 'trace':
            gc.enable()
        if mode != 'normal':
            gc.callbacks.append(callback)
        yield events
    finally:
        if callback in gc.callbacks:
            gc.callbacks.remove(callback)
        if enabled:
            gc.enable()
        else:
            gc.disable()


def sample(desktop, pairs, timings=None, schedule=None, trace=None, origin_ns=None):
    delays = iter(schedule if schedule is not None else [250]*(2*pairs))
    values = {'kate':[], 'dolphin':[]}
    for _ in range(pairs):
        for app in values:
            values[app].append(desktop.focus(app))
            if timings is not None:
                timings[app+'_dispatch_ms'].append((desktop.received_ns-desktop.dispatch_ns)/1e6)
                if desktop.mode == 'legacy':
                    timings['load_ms'].append(desktop.load_ms)
                    timings['unload_ms'].append(desktop.unload_ms)
            if trace is not None:
                start = desktop.received_ns - round(values[app][-1]*1e6)
                if not trace:
                    origin = start
                    if origin_ns is not None:
                        origin_ns.append(start)
                trace.append(start-origin)
            time.sleep(next(delays)/1000)
    return values


def pointer_check(channel,desk,phase):
    state=desk.pointer()
    if phase in ('check','baseline') and state=='inside':
        channel.sendall(b'W')
        deadline=time.monotonic()+10
        while state=='inside' and time.monotonic()<deadline:
            time.sleep(.5)
            state=desk.pointer()
    return state


def deliver(channel,values):
    channel.sendall(json.dumps(values,allow_nan=False).encode()+b'\n')
    # Keep load constant until turbostat has completed its final snapshot.
    channel.recv(1)


def serve(channel, desk, root, count, pairs, mode, interval, seed, gc_mode, phase='measure'):
    kate = root / (desk.token('kate')+'.txt')
    kate.write_text('hC-idlebench focus test\n')
    dolphin = root / desk.token('dolphin')
    dolphin.mkdir()
    apps = []
    try:
        for cmd in (['kate','-n',str(kate)], ['dolphin','--new-window',str(dolphin)]):
            apps.append(subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL))
            time.sleep(2)
        pointer = pointer_check(channel,desk,phase)
        with desk.session(mode):
            # Confirm both windows and leave Dolphin active before the first pair.
            for app in ('kate','dolphin'):
                try:
                    desk.focus(app)
                except RuntimeError as exc:
                    if str(exc) != f'Focus {app}: already':
                        raise
            with background(count):
                timings = {'kate_dispatch_ms':[], 'dolphin_dispatch_ms':[]}
                if mode=='legacy':
                    timings.update(load_ms=[],unload_ms=[])
                schedule = pauses(pairs,interval,seed)
                trace = []
                before = desk.snapshot()
                uptime = time.clock_gettime(time.CLOCK_BOOTTIME)
                age = max(0,uptime-int(before[0])/os.sysconf('SC_CLK_TCK')) if before else None
                channel.sendall({'inside':b'I','outside':b'R','unknown':b'U'}[pointer])
                if channel.recv(1) != b'G':
                    return
                origin = []
                with track_gc(gc_mode) as events:
                    values = sample(desk,pairs,timings,schedule,trace,origin)
                after = desk.snapshot()
                meta = dict(mode=mode,setup_ms=desk.setup_ms,pointer=pointer,uptime_s=uptime,kwin_age_s=age,
                            **{key:statistics.median(v) for key,v in timings.items()})
                if before and after and before[0]==after[0]:
                    for name,reading in [('before',before),('after',after)]:
                        meta['kwin_cpu_'+name+'_s'] = reading[1]
                        meta['kwin_rss_'+name+'_mib'] = reading[2]
                values['trace'] = dict(start_ns=trace,pause_ms=schedule,interval=interval,seed=seed)
                values['trace']['gc_mode'] = gc_mode
                if gc_mode != 'normal':
                    values['trace']['gc_events'] = [[a-origin[0],b-origin[0],gen] for a,b,gen in events]
                values['diagnostics'] = meta
                if phase!='check':
                    deliver(channel,values)
        if phase=='check':
            # The persistent script must be unloaded before loading another query.
            meta['pointer_end']=desk.pointer()
            deliver(channel,values)
    finally:
        desk.close_windows()
        for app in apps:
            # Never terminate an application that may also host user windows.
            with contextlib.suppress(subprocess.TimeoutExpired):
                app.wait(timeout=.5)


def main():
    if os.geteuid()==0:
        raise SystemExit('Run the Plasma helper as a desktop user')
    if sys.argv[1]=='burn':
        return burn(int(sys.argv[2]))
    def stop(*_):
        raise SystemExit(130)
    signal.signal(signal.SIGTERM,stop)
    with tempfile.TemporaryDirectory(prefix='hc-focus-') as tmp:
        desk = Desktop(tmp,'hc-focus-'+secrets.token_hex(10))
        if sys.argv[1]=='check':
            with desk.session(sys.argv[2]):
                if desk.mode == 'legacy':
                    desk.run_script('void 0;')
            return
        with socket.socket(fileno=0) as channel:
            channel.settimeout(45)
            serve(channel,desk,Path(tmp),int(sys.argv[1]),int(sys.argv[2]),sys.argv[3],sys.argv[4],int(sys.argv[5]),sys.argv[6],sys.argv[7])


if __name__=='__main__':
    main()
