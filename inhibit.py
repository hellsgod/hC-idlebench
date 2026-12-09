# SPDX-License-Identifier: GPL-3.0-only
import os, sys, subprocess, json, select, contextlib

def helper():
    import dbus
    bus=dbus.SessionBus(); held=[]; status={}
    for key,service,path,iface in [('screen_lock','org.freedesktop.ScreenSaver','/ScreenSaver','org.freedesktop.ScreenSaver'),('display','org.freedesktop.PowerManagement','/org/freedesktop/PowerManagement/Inhibit','org.freedesktop.PowerManagement.Inhibit')]:
        try:
            obj=dbus.Interface(bus.get_object(service,path),iface)
            cookie=obj.Inhibit('hC-idlebench','Benchmark',timeout=5); held.append((obj,cookie)); status[key]='acquired'
        except Exception as e: status[key]=str(e)
    print(json.dumps(status),flush=True)
    try: sys.stdin.read()
    finally:
        for obj,cookie in held:
            try: obj.UnInhibit(cookie,timeout=5)
            except Exception: pass

@contextlib.contextmanager
def inhibit(enabled):
    procs=[]; status={'enabled':enabled}
    def launch(args):
        p=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,start_new_session=True); procs.append(p)
        if not select.select([p.stdout],[],[],20)[0]: raise RuntimeError('Inhibitor startup timed out')
        return p.stdout.readline().strip()
    try:
        if enabled:
            try: status['suspend']='acquired' if launch(['systemd-inhibit','--what=sleep:idle','--mode=block','--who=hC-idlebench','--why=Benchmark','sh','-c','echo ready; cat >/dev/null'])=='ready' else 'failed'
            except Exception as e: status['suspend']=str(e)
            try:
                uid=int(os.environ['SUDO_UID']); runtime=f'/run/user/{uid}'
                status.update(json.loads(launch(['sudo','-u',os.environ['SUDO_USER'],'env',f'XDG_RUNTIME_DIR={runtime}',f'DBUS_SESSION_BUS_ADDRESS=unix:path={runtime}/bus',sys.executable,__file__])))
            except Exception as e: status['display']=status['screen_lock']=str(e)
        yield status
    finally:
        for p in reversed(procs):
            p.stdin.close()
            try: p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                p.kill(); p.wait()

if __name__=='__main__': helper()
