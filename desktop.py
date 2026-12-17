# SPDX-License-Identifier: GPL-3.0-only
"""Launch a desktop helper as the invoking user and validate its numeric output."""
import contextlib
import json
import math
import os
from pathlib import Path
import pwd
import re
import stat
import shutil
import signal
import socket
import statistics
import subprocess
import sys

INTERVALS = {'fixed':250,'jitter':250,'short':125,'long':500}
GC_MODES = ('trace','disabled','normal')
WORK = ['desktop-0','desktop-50','desktop-100']
APPS = ('kate','dolphin')
HELPER = Path(__file__).resolve().with_name('desktop_focus.py')
FOCUS = {f'{a}_focus_{q}_ms' for a in APPS for q in ('median','p90','p95','p99','max')}
# A socket on stdin preserves the normal turbostat output and error streams.
RELAY = """import socket,sys
s=socket.socket(fileno=0)
s.settimeout(int(sys.argv[1]))
s.sendall(b'G')
line=s.makefile('rb').readline(16777216)
if not line.endswith(b'\\n'): raise SystemExit('Incomplete focus measurements')
sys.stdout.buffer.write(line)
"""


def workers(work):
    n = len(os.sched_getaffinity(0))
    if work=='desktop-50' and n < 2:
        raise ValueError('desktop-50 requires at least two available logical CPUs')
    return {'desktop-0':0,'desktop-50':n//2,'desktop-100':n}[work]


def pairs(seconds):
    return max(8,seconds*2)


def session():
    uid = os.geteuid() or int(os.environ.get('SUDO_UID','0'))
    if uid <= 0:
        raise ValueError('Start via sudo from your Plasma Wayland session')
    runtime = Path('/run/user') / str(uid)
    if os.geteuid() == uid and os.environ.get('XDG_RUNTIME_DIR'):
        runtime = Path(os.environ['XDG_RUNTIME_DIR'])
    if not runtime.is_absolute() or not runtime.is_dir() or runtime.stat().st_uid != uid:
        raise ValueError(f'No user runtime directory at {runtime}. Start from a Plasma Wayland terminal.')
    return uid, runtime


def resolve_display(configured='auto'):
    uid, runtime = session()
    def valid(path):
        try:
            info = path.lstat()
        except OSError:
            return False
        return stat.S_ISSOCK(info.st_mode) and info.st_uid == uid

    if not isinstance(configured,str):
        raise ValueError('Expected a Wayland socket name or auto')
    requested = configured if configured not in ('','auto') else os.environ.get('WAYLAND_DISPLAY','')
    if requested:
        path = Path(requested)
        if not path.is_absolute():
            if path.name != requested or requested in ('.','..'):
                raise ValueError('Use a Wayland socket name or absolute socket path')
            path = runtime / requested
        if valid(path):
            return path.name if path.parent == runtime else str(path)
        if configured not in ('','auto'):
            raise ValueError(f'Wayland socket {path} unavailable for UID {uid}. Set wayland_display to auto or select the active socket.')
    candidates = sorted(p.name for p in runtime.iterdir()
                        if re.fullmatch(r'wayland-[0-9]+',p.name) and valid(p))
    if len(candidates)==1:
        return candidates[0]
    found = ', '.join(candidates) or 'none'
    raise ValueError(f'Cannot select Wayland socket in {runtime} (found {found}, WAYLAND_DISPLAY={requested!r}). '
                     'Run from Plasma Wayland or use --wayland-display "$WAYLAND_DISPLAY".')


def user_options(display):
    uid, runtime = session()
    user = pwd.getpwuid(uid)
    display = resolve_display(display)
    env = dict(HOME=user.pw_dir,USER=user.pw_name,LOGNAME=user.pw_name,
               PATH=os.defpath, XDG_RUNTIME_DIR=str(runtime),WAYLAND_DISPLAY=display,
               DBUS_SESSION_BUS_ADDRESS=f'unix:path={runtime}/bus',QT_QPA_PLATFORM='wayland',
               XDG_CURRENT_DESKTOP='KDE',XDG_SESSION_TYPE='wayland')
    opts = dict(env=env,cwd=user.pw_dir,start_new_session=True)
    if os.geteuid()==0:
        opts.update(user=uid,group=user.pw_gid,extra_groups=os.getgrouplist(user.pw_name,user.pw_gid))
    return opts


def check(display,mode='persistent'):
    opts = user_options(display)
    for app in APPS:
        if not shutil.which(app,path=opts['env']['PATH']):
            raise ValueError('Desktop focus requires '+app)
    result = subprocess.run([sys.executable,'-I',str(HELPER),'check',mode],**opts,
                            capture_output=True,text=True,timeout=20)
    if result.returncode:
        raise ValueError('Desktop focus needs Plasma Wayland, KWin scripting and python-gobject. '+
                         result.stderr.strip().split('\n')[-1])
    return opts['env']['WAYLAND_DISPLAY']


@contextlib.contextmanager
def ready(display, count, seconds, directory, mode='persistent', interval='fixed', seed=1404, gc_mode='normal', phase='measure'):
    parent,child = socket.socketpair()
    with parent,child, (directory/'desktop.log').open('w') as log:
        proc = subprocess.Popen([sys.executable,'-I',str(HELPER),str(count),str(pairs(seconds)),mode,interval,str(seed),gc_mode,phase],
                                stdin=child,stdout=log,stderr=log,**user_options(display))
        child.close()
        try:
            parent.settimeout(40)
            state=parent.recv(1)
            if state==b'W' and phase in ('check','baseline'):
                print('Pointer inside the Dolphin test window. Move it outside Dolphin now. Rechecking for up to 10 seconds...',flush=True)
                state=parent.recv(1)
                if state==b'R':
                    print('Pointer is now outside the Dolphin test window.',flush=True)
            if state==b'I':
                print('WARNING: Pointer inside Dolphin at the start. Continuing with this placement.',flush=True)
            elif state==b'U':
                print('Pointer position unavailable. Keep the mouse outside the Dolphin test window.',flush=True)
            elif state!=b'R':
                raise ValueError('Window preparation failed. See desktop.log')
            yield parent
        except TimeoutError as exc:
            raise ValueError('Desktop startup timeout') from exc
        finally:
            parent.close()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(proc.pid,signal.SIGKILL)
                    proc.wait()
        if proc.returncode:
            raise ValueError('Desktop helper failed. See desktop.log')


TIMING = {'setup_ms','load_ms','unload_ms','kate_dispatch_ms','dolphin_dispatch_ms'}
PROCESS = {f'kwin_{field}_{when}_{unit}' for field,unit in [('cpu','s'),('rss','mib')]
           for when in ('before','after')}
QUARTERS = {f'{app}_q{i}_ms' for app in APPS for i in (1,4)}


def quarters(data):
    result = {}
    for app in APPS:
        values = data[app]
        n = len(values)//4
        if n:
            result[app+'_q1_ms'] = statistics.median(values[:n])
            result[app+'_q4_ms'] = statistics.median(values[-n:])
    return result


def parse(text, count, seconds, mode=None, interval=None, seed=1404, gc_mode=None):
    data = json.loads(text)
    trace = data.pop('trace',None) if isinstance(data,dict) else None
    if interval is not None:
        from desktop_focus import pauses
        starts = trace.get('start_ns') if isinstance(trace,dict) else None
        if (not isinstance(starts,list) or len(starts)!=2*pairs(seconds)
                or not all(type(t) is int and 0<=t<2**63 for t in starts)
                or starts[0]!=0 or any(b<=a for a,b in zip(starts,starts[1:]))
                or trace.get('interval')!=interval or trace.get('seed')!=seed
                or trace.get('pause_ms')!=pauses(pairs(seconds),interval,seed)):
            raise ValueError('Invalid desktop trace or pause schedule')
    meta = data.pop('diagnostics',{}) if isinstance(data,dict) else {}
    if not isinstance(data,dict) or set(data)!=set(APPS):
        raise ValueError('Missing desktop focus observations')
    row = dict(desktop_workers=count,focus_pairs=pairs(seconds))
    for app in APPS:
        vals = data[app]
        if not isinstance(vals,list) or len(vals)!=pairs(seconds) or not all(
                type(v) in (int,float) and 0<v<30000 for v in vals):
            raise ValueError('Invalid focus measurements for '+app)
        vals = sorted(vals)
        row[app+'_focus_median_ms'] = statistics.median(vals)
        row[app+'_focus_max_ms'] = vals[-1]
        for q in (90,95,99):
            row[f'{app}_focus_p{q}_ms'] = vals[math.ceil(len(vals)*q/100)-1]
    row.update(quarters(data))
    if gc_mode is not None:
        from focus_gc import analyse
        analyse(trace,data,gc_mode)
    if mode is not None:
        if not isinstance(meta,dict) or meta.get('mode')!=mode:
            raise ValueError('Desktop measurement mode mismatch')
        if 'pointer' in meta:
            if meta['pointer'] not in ('inside','outside','unknown'):
                raise ValueError('Invalid pointer status')
            row['pointer']=meta['pointer']
            if meta.get('pointer_end') in ('inside','outside','unknown'):
                row['pointer_end']=meta['pointer_end']
            for key in ('uptime_s','kwin_age_s'):
                val=meta.get(key)
                if val is not None:
                    if type(val) not in (float,int) or not 0<=val<1e12:
                        raise ValueError('Invalid session age')
                    row[key]=val
        required = TIMING if mode=='legacy' else TIMING-{'load_ms','unload_ms'}
        if not required.issubset(meta):
            raise ValueError('Incomplete desktop timing data')
        for key in (TIMING|PROCESS).intersection(meta):
            v = meta[key]
            if type(v) not in (int,float) or not 0<=v<1e12:
                raise ValueError('Invalid desktop timing data')
            row[key] = v
    return row


def smoke(display,mode='persistent',interval='fixed',gc_mode='normal'):
    import tempfile
    display = resolve_display(display)
    print('Wayland display:',display,flush=True)
    check(display,mode)
    print('Opening Kate and Dolphin. Keep the pointer outside the Dolphin test window.',flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        try:
            with ready(display,0,4,folder,mode,interval,gc_mode=gc_mode,phase='check') as channel:
                data = subprocess.check_output([sys.executable,'-I','-c',RELAY,'30'],stdin=channel)
            row=parse(data,0,4,mode,interval,gc_mode=gc_mode)
            print('Dolphin pointer at start:',row.get('pointer','unknown'))
            print('Dolphin pointer at end:',row.get('pointer_end','unknown'))
        except (ValueError,subprocess.SubprocessError):
            if (folder/'desktop.log').exists():
                print((folder/'desktop.log').read_text(errors='replace')[-1500:],file=sys.stderr)
            raise
    print(f'Focus switching passed · {mode} · {interval} · GC {gc_mode} · 8 focus pairs · no governor changes')


def versions(display):
    opts=user_options(display)
    result={}
    for key,binary in [('plasma','plasmashell'),('kwin','kwin_wayland')]:
        try:
            info=subprocess.run([binary,'--version'],capture_output=True,text=True,
                                timeout=4,check=True,**opts)
            match=re.search(r'(?im)^'+('(?:kwin_wayland|kwin)' if key=='kwin' else binary)+r'\s+([0-9]+(?:\.[0-9]+){1,3})\b',info.stdout+'\n'+info.stderr)
            if match:
                result[key]=match[1]
        except (OSError,subprocess.SubprocessError,UnicodeError):
            pass
    return result


def baseline(root,c,governor):
    """One diagnostic block per launch, outside result discovery and scoring."""
    n=1
    while (root/f'desktop-session-{n}').exists():
        n+=1
    folder=root/f'desktop-session-{n}'
    folder.mkdir()
    display=c['wayland_display']
    args=(c['focus_mode'],c['focus_interval'],c['focus_seed'],c['focus_gc'])
    info=versions(display)
    print(f'Desktop baseline · {governor} · 16 pairs without workers · keep the pointer outside the Dolphin test window',flush=True)
    with ready(display,0,8,folder,*args,phase='baseline') as channel:
        raw=subprocess.check_output([sys.executable,'-I','-c',RELAY,'45'],stdin=channel)
    row=parse(raw,0,8,*args)
    (folder/'workload.txt').write_bytes(raw)
    info.update(row,governor=governor)
    (folder/'baseline.json').write_text(json.dumps(info,indent=2,allow_nan=False)+'\n')
    print(f"Baseline · Kate {row['kate_focus_median_ms']:.3f} ms · Dolphin {row['dolphin_focus_median_ms']:.3f} ms · Dolphin pointer {row.get('pointer','unknown')}",flush=True)
    return n
