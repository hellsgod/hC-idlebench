#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
import math, threading, fcntl, re, argparse, csv, json, os, pathlib, random, signal, statistics, subprocess, sys, time, shutil, hashlib
P=pathlib.Path
SYS=P('/sys/devices/system/cpu/cpuidle'); GOV=SYS/'current_governor'
BASE=P(__file__).resolve().parent
import desktop as focus
import desktop_light as light
import everyday as daily
import multitasking as multi
VERSION='1.8.0'

def read(p): return p.read_text().strip()
def writegov(g):
    GOV.write_text(g+'\n')
    if read(GOV)!=g: raise RuntimeError('Governor switch failed')
def snapshot():
    out={}
    for p in P('/sys/devices/system/cpu').glob('cpu[0-9]*/cpuidle/state*/*'):
        if p.name in ('usage','time','above','below','rejected'):
            try: out[str(p)]=int(read(p))
            except (OSError,ValueError): pass
    return out

def system_supply(d):
    try:
        kind=read(d/"type")
        scope=read(d/"scope") if (d/"scope").exists() else "Unknown"
        return scope!="Device" and (kind=="Battery" and (scope=="System" or d.name.startswith("BAT")) or kind in ("Mains","USB","USB_C","USB_PD","Wireless"))
    except OSError: return False

def dump(p,obj):
    tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n'); tmp.replace(p)
def command(args,path,stdin=None):
    with path.open('w') as f, path.with_name('stderr.txt').open('w') as err:
        proc=subprocess.Popen(args,stdin=stdin,stdout=f,stderr=err,start_new_session=True)
        try:
            if proc.wait(): raise subprocess.CalledProcessError(proc.returncode,args)
        finally:
            # Also clean up surviving descendants when the leader already exited.
            try: os.killpg(proc.pid,signal.SIGTERM)
            except ProcessLookupError: pass
            if proc.poll() is None:
                try: proc.wait(timeout=5)
                except subprocess.TimeoutExpired: pass
            try: os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError: pass
            proc.wait()
def workload(kind,seconds,seed,hashes=1000):
    rng=random.Random(seed); schedule=[]; offset=0
    while offset < seconds:
        n=hashes if kind=='periodic' else rng.randint(max(1,hashes//3),hashes*4)
        schedule.append((offset,n)); offset += .053 if kind=='periodic' else rng.uniform(.025,.16)
    start=time.monotonic(); count=0; late=0; max_late=0; busy=0; payload=b'x'*4096
    for offset,n in schedule:
        deadline=start+offset; time.sleep(max(0,deadline-time.monotonic()))
        t=time.monotonic(); delay=t-deadline; late+=delay>.001; max_late=max(max_late,delay)
        for _ in range(n): hashlib.sha256(payload).digest()
        busy+=time.monotonic()-t; count+=n
    time.sleep(max(0,start+seconds-time.monotonic()))
    print(json.dumps(dict(hash_operations=count,bursts=len(schedule),late_bursts=late,max_lateness_s=max_late,worker_busy_s=busy,worker_elapsed_s=time.monotonic()-start, schedule_sha256=hashlib.sha256(json.dumps(schedule).encode()).hexdigest())))

def collect(paths):
    out={}
    for p in paths:
        try: out[str(p)]=read(p)
        except OSError: pass
    return out

def supply_paths():
    return tuple(d / key for d in P('/sys/class/power_supply').glob('*') if system_supply(d)
                 for key in ('type','status','online','energy_now','power_now','current_now','voltage_now')
                 if (d / key).is_file())


def read_power(paths):
    return {'monotonic_s': time.monotonic(), **collect(paths)}


def measure(cmd, directory, interval, row, channel=None):
    # Keep file writes and slow sensor scans outside the CPUIdle snapshots.
    t0 = thermal()
    paths = supply_paths()
    power = [read_power(paths)]
    stop = threading.Event()

    def sample():
        while not stop.wait(interval):
            power.append(read_power(paths))

    sampler = threading.Thread(target=sample, daemon=True) if paths else None
    e0 = rapl()
    before = snapshot()
    if sampler:
        sampler.start()
    try:
        start = time.monotonic()
        command(['turbostat','--quiet','--Summary','--out',str(directory/'turbostat.txt'),'--'] + cmd,
                directory/'workload.txt',channel)
        end = time.monotonic()
    finally:
        stop.set()
        if sampler:
            sampler.join()
    after = snapshot()
    e1 = rapl()
    power.append(read_power(supply_paths()))
    t1 = thermal()
    row['power_sampling_enabled'] = int(sampler is not None)
    row['elapsed_s'] = end - start
    row['power_window_s'] = power[-1]['monotonic_s'] - power[0]['monotonic_s']
    return before, after, power, t0, t1, e0, e1


def parse_cyclic(log, row):
    hist = []
    overflow = 0
    for line in log.splitlines():
        parts = line.split()
        if len(parts)>1 and all(x.isdigit() for x in parts):
            hist.append((int(parts[0]),sum(map(int,parts[1:]))))
        if line.startswith('# Max Latencies:'):
            row['cyclic_max_us'] = max(map(int,re.findall(r'\d+',line)))
        if line.startswith('# Histogram Overflows:'):
            overflow = sum(map(int,re.findall(r'\d+',line)))
    total = sum(n for _,n in hist) + overflow
    if not total:
        raise ValueError('Missing or empty cyclictest histogram')
    row['cyclic_samples'] = total
    row['cyclic_overflow'] = overflow
    if overflow:
        row['warnings'] = '; '.join(filter(None,[row.get('warnings'),f'Cyclictest histogram overflow: {overflow}']))
    for q in (50,90,95,99,99.9):
        acc = 0
        for latency,n in hist:
            acc += n
            if acc >= total*q/100:
                row[f'cyclic_p{q}_us'] = latency
                break


def thermal():
    return collect(p for pattern in ('thermal_zone*/temp','thermal_zone*/type') for p in P('/sys/class/thermal').glob(pattern)) | collect(p for pattern in ('hwmon*/temp*_input','hwmon*/temp*_label','hwmon*/name') for p in P('/sys/class/hwmon').glob(pattern))

def rapl():
    paths={p.resolve() for pattern in ('*/energy_uj','*/*/energy_uj','*/*/*/energy_uj') for p in P('/sys/class/powercap').glob(pattern)}
    return collect(q for p in sorted(paths) for q in (p,p.parent/'name',p.parent/'max_energy_range_uj'))

def metadata():
    cpu=read(P('/proc/cpuinfo')).split('\n\n')[0]
    cpu='\n'.join(l for l in cpu.splitlines() if l.split(':')[0].strip() not in ('cpu MHz','bogomips'))
    paths=list(P('/sys/devices/system/cpu').glob('cpufreq/policy*/scaling_governor'))+list(P('/sys/devices/system/cpu').glob('cpufreq/policy*/energy_performance_preference'))+[P('/sys/firmware/acpi/platform_profile')]
    states=collect(p for p in P('/sys/devices/system/cpu').glob('cpu[0-9]*/cpuidle/state*/*') if p.name in ('name','desc','latency','residency','disable'))
    from napdiag import configuration
    nap=collect(p for d in (SYS/'nap',P('/sys/module/nap/parameters')) for p in d.glob('*') if p.is_file() and p.name in ('budget_ppm','power_milli','version','rating','power_profile','prewake'))
    nap.update(configuration())
    return dict(cpu=cpu,power_policy=collect(paths),states=states,nap=nap,system_battery=any(system_supply(d) and collect([d/'type']).get(str(d/'type'))=='Battery' for d in P('/sys/class/power_supply').glob('*')))

def parse_turbostat(path,row):
    lines=read(path).splitlines()
    for i,line in enumerate(lines):
        m=re.fullmatch(r'\s*([0-9.]+) sec\s*',line)
        if m: row['ts_duration_s']=float(m[1])
        keys=line.split()
        if ('Busy%' in keys or 'PkgWatt' in keys) and i+1<len(lines):
            vals=lines[i+1].split()
            if len(keys)==len(vals):
                for k,v in zip(keys,vals):
                    try:
                        n=float(v)
                        if math.isfinite(n): row['ts_'+k]=n
                    except ValueError: pass
    if 'ts_duration_s' in row:
        for k in ('Pkg','Cor','RAM','GFX','Sys'):
            if 'ts_'+k+'Watt' in row: row[k+'_energy_J']=row['ts_'+k+'Watt']*row['ts_duration_s']

def summarize(root):
    rows=[]
    for p in sorted(root.glob('r*/result.json')):
        d=json.loads(read(p)); rows.append(d)
    if not rows:
        from activity import report
        report(root,rows);return
    from activity import report
    report(root,rows)
    keys=sorted(set().union(*(r.keys() for r in rows)))
    with (root/'results.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
    with (root/'summary-full.txt').open('w') as f:
        for kind in sorted({r['workload'] for r in rows}):
            print('\n'+kind,file=f)
            for g in sorted({r['governor'] for r in rows}):
                rr=[r for r in rows if r['governor']==g and r['workload']==kind]
                if not rr:continue
                print(f'  {g}: n={len(rr)}',file=f)
                for k in keys:
                    vals=[r[k] for r in rr if isinstance(r.get(k),(int,float)) and k!='round']
                    if vals: print(f'    {k}: median={statistics.median(vals):.5g}, min={min(vals):.5g}, max={max(vals):.5g}, sd={statistics.stdev(vals) if len(vals)>1 else float("nan"):.5g}',file=f)

    compact=sorted(focus.FOCUS|light.METRICS|daily.METRICS|multi.METRICS)+['ts_PkgWatt','Pkg_energy_J','ts_Pkg%pc8','ts_CPU%c1','idle_above_pct','idle_below_pct','hash_operations','Pkg_J_per_million_hashes','cyclic_p50_us','cyclic_p99_us','cyclic_p99.9_us','cyclic_max_us','cyclic_overflow','hackbench_s','worker_count','hashes_per_s','race_median_ms','race_total_work_s','race_max_ms','schbench_p50_us','schbench_p95_us','schbench_p99_us','schbench_p99.9_us','schbench_percentiles_parsed','battery_discharge_W','battery_power_now_W','late_bursts_pct','max_lateness_s','ts_CoreTmp','ts_PkgTmp']
    compact += ['ts_Busy%','ts_CorWatt','Cor_energy_J'] + [k for k in keys if k.startswith(('schbench_wakeup_','schbench_request_','schbench_rps_','race_')) and k not in compact] + ['schbench_average_rps']
    reference=json.loads(read(root/'manifest.json'))['config'].get('reference','menu')
    with (root/'summary.txt').open('w') as f:
        print('Median values; relative change vs '+reference+'; sample SD in full summary.',file=f)
        for kind in sorted({r['workload'] for r in rows}):
            groups={g:[r for r in rows if r['governor']==g and r['workload']==kind] for g in sorted({r['governor'] for r in rows})}
            groups={g:rr for g,rr in groups.items() if rr}
            print('\n'+kind+' | '+' | '.join(f'{g} (n={len(rr)})' for g,rr in groups.items()),file=f)
            for k in compact:
                med={g:statistics.median(v) for g,rr in groups.items() if (v:=[r[k] for r in rr if isinstance(r.get(k),(int,float))])}
                if not med:continue
                ref=med.get(reference); cells=[]
                for g in groups:
                    v=med.get(g);cells.append('—' if v is None else f'{v:.5g}'+((f' ({v-ref:+.1f} °C)' if k in ('ts_CoreTmp','ts_PkgTmp') else f' ({(v/ref-1)*100:+.1f}%)' if ref else '') if ref is not None and g!=reference else ''))
                print(k+' | '+' | '.join(cells),file=f)
            for g,rr in groups.items():
                for w in sorted({r.get('warnings','') for r in rr}-{''}):print(f'  {g}: {w}',file=f)

from extension import WORK as EXT_WORK, calibrate, calibrate_schbench
PROFILES={'extension':(3,180,120,60,15,5),'quick':(1,60,60,30,15,5),'standard':(3,180,120,60,15,5),'extended':(5,180,120,60,15,5)}
WORK=['idle','periodic','random','cyclic-200','cyclic-1000','cyclic-5000','cyclic-10000','hackbench']
from recommend import SETS
from scoring import DEFAULT_METHOD
PROFILE_WORK={**SETS, 'extension':EXT_WORK}
def duration_for(c,k):
    if k in light.BROWSER_WORKS: return 140
    if k==light.WORK: return 85
    return c['idle_duration'] if k=='idle' else c['cyclic_duration'] if k.startswith('cyclic') else 12 if k=='hackbench' else c['duration']
def estimate(c,gs,kinds):
    overhead=9+32*focus.INTERVALS[c.get('focus_interval','fixed')]/1000 if set(kinds).intersection(focus.WORK) else 0
    return overhead+len(gs)*c['rounds']*sum((9+2*focus.pairs(c['duration'])*(focus.INTERVALS[c.get('focus_interval','fixed')]/1000+.01) if k in focus.WORK else duration_for(c,k))+c['warmup']+c['rest']+1 for k in kinds)
def expanded(c):
    return [x for k in c['workloads'] for x in ([f'cyclic-{i}' for i in c['cyclic_intervals']] if k=='cyclic' else [k])]
def binary_hashes(required):
    binaries = {name:shutil.which(name) for name in required}
    binaries['python'] = sys.executable
    result = {}
    for name,path in binaries.items():
        if not path:
            raise RuntimeError('Missing executable: '+name)
        with open(path,'rb') as f:
            result[name] = hashlib.file_digest(f,'sha256').hexdigest()
    return result


def reuse_calibration(source, current):
    """Import only validated calibration data, never commands or paths."""
    from validation import validate
    saved = json.loads(read(P(source)/'manifest.json'))
    if saved.get('public_export'):
        raise ValueError('Calibration requires a local raw run')
    for key in ('version','cpu','kernel','driver','cmdline','states','power_policy',
                'nap','original_governor','governors','system_battery','binary_sha256'):
        if key not in saved or saved[key]!=current[key]:
            raise ValueError('Calibration source differs in '+key)
    ignored = {'schbench_calibration','race_calibration','reference'}
    def setup(config):
        return {k:v for k,v in config.items() if k not in ignored}
    old = saved['config']
    if setup(old)!=setup(current['config']):
        raise ValueError('Calibration requires matching benchmark settings')
    cfg = current['config'].copy()
    if 'race-to-idle' in cfg['workloads']:
        cfg['race_calibration'] = old.get('race_calibration')
    if any(w.startswith('schbench-') for w in cfg['workloads']):
        cfg['schbench_calibration'] = old.get('schbench_calibration')
    validate(cfg,PROFILES,WORK+EXT_WORK+focus.WORK+light.WORKS+['video','desktop'],True)
    if 'schbench_calibration' in cfg and not cfg['schbench_calibration']['target_met']:
        raise ValueError('Source schbench calibration outside target')
    return cfg


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--config',default=str(BASE/'config.json'));ap.add_argument('--output');ap.add_argument('--resume',action='store_true');ap.add_argument('--quick',action='store_true');ap.add_argument('--profile',choices=PROFILES);ap.add_argument('--governors');ap.add_argument('--workloads');ap.add_argument('--runs',type=int);ap.add_argument('--reference');ap.add_argument('--estimate',action='store_true');ap.add_argument('--tui',action='store_true');ap.add_argument('--no-inhibit',action='store_true')
    ap.add_argument('--calibration-from',metavar='RUN',help='Reuse validated race work and schbench thread settings from a matching raw run')
    ap.add_argument('--desktop-focus',choices=['idle','all'],help='Append Plasma focus tests with zero or all worker levels')
    ap.add_argument('--check-desktop',action='store_true',help='Try eight focus pairs without sudo, load or governor changes')
    ap.add_argument('--wayland-display',metavar='SOCKET',help='Select the desktop Wayland socket (default: auto)')
    ap.add_argument('--focus-mode',choices=('persistent','legacy'),help='KWin focus protocol for desktop tests (default persistent)')
    ap.add_argument('--focus-interval',choices=tuple(focus.INTERVALS),help='Pause in ms (fixed 250, jitter 200–300, short 125, long 500)')
    ap.add_argument('--focus-gc',choices=focus.GC_MODES,help='Desktop helper cyclic GC (normal by default, trace, or disabled during sampling)')
    ap.add_argument('--check-desktop-light',action='store_true',help='Short desktop usage check with real pointer movement and scrolling, without sudo')
    ap.add_argument('--check-everyday-browser',action='store_true',help='Check only the temporary Everyday browser window without input')
    ap.add_argument('--check-desktop-multitasking',action='store_true',help='Check the Everyday foreground and paced background work')
    ap.add_argument('--check-desktop-everyday',action='store_true',help='Test Desktop Everyday without changing governors')
    ap.add_argument('--everyday-toolkit',choices=daily.TOOLKITS,help=f'Browser UI integration for browser sessions (default: {daily.DEFAULT_TOOLKIT})')
    ap.add_argument('--everyday-browser',choices=('auto',*daily.BROWSERS),help='Browser for Everyday or Multitasking')
    ap.add_argument('--input-backend',choices=light.BACKENDS,help='Desktop session input transport (default auto)')
    ap.add_argument('--report-priority',choices=('Balanced','Responsive','Efficiency','All'),
                    help='Highlight a priority in the HTML report without changing scores')
    a=ap.parse_args()
    if a.report_priority and (a.resume or a.tui or not a.output or a.check_desktop or
                              a.check_desktop_light or a.check_desktop_everyday or
                              a.check_desktop_multitasking or a.check_everyday_browser):
        ap.error('Use --report-priority with a new benchmark only')
    if (a.everyday_browser or a.everyday_toolkit) and (a.resume or a.tui or a.check_desktop or a.check_desktop_light):
        ap.error('Select the browser for a new Desktop Everyday run')
    if a.check_desktop_light or a.check_desktop_everyday or a.check_desktop_multitasking or a.check_everyday_browser:
        if os.geteuid()==0 or any((sum((a.check_desktop_light,a.check_desktop_everyday,a.check_desktop_multitasking,a.check_everyday_browser))>1,a.check_everyday_browser and a.input_backend,a.check_desktop,a.tui,a.output,a.resume,a.estimate,a.workloads,a.profile,a.governors,a.quick,a.runs,a.desktop_focus,a.focus_gc,a.focus_mode,a.focus_interval,a.calibration_from)):
            ap.error('Run one desktop check alone as the desktop user')
        if a.check_everyday_browser:
            print(f'hC-idlebench v{VERSION} · Everyday browser check',flush=True)
            light.browser_check(a.wayland_display or json.loads(read(P(a.config))).get('wayland_display','auto'),
                                daily.browser(a.everyday_browser or 'auto'),a.everyday_toolkit or daily.DEFAULT_TOOLKIT)
            return
        browser=daily.browser(a.everyday_browser or 'auto') if a.check_desktop_everyday or a.check_desktop_multitasking else None
        label='Desktop Multitasking' if a.check_desktop_multitasking else 'Desktop Everyday' if browser else 'Desktop Light'
        print(f'hC-idlebench v{VERSION} · {label} check',flush=True)
        light.smoke(a.wayland_display or json.loads(read(P(a.config))).get('wayland_display','auto'),a.input_backend or 'auto',browser,a.everyday_toolkit or daily.DEFAULT_TOOLKIT,a.check_desktop_multitasking)
        return
    if a.input_backend and (a.tui or a.resume or a.check_desktop):
        ap.error('Select the input backend for a new desktop session')
    if (a.focus_mode or a.focus_interval or a.focus_gc) and (a.resume or a.tui):
        ap.error('Resume uses saved focus settings. Select mode and interval in the TUI for new runs.')
    if a.wayland_display is not None and (a.resume or a.tui):
        ap.error('Display selection is saved on the initial run. Use config.json for the TUI.')
    if a.check_desktop:
        if os.geteuid()==0 or any((a.output,a.tui,a.resume,a.estimate,a.desktop_focus,a.workloads,a.profile,a.runs,a.governors,a.quick,a.calibration_from)):
            ap.error('Use --check-desktop by itself as a desktop user')
        print(f'hC-idlebench v{VERSION} · Desktop check',flush=True)
        focus.smoke(a.wayland_display or json.loads(read(P(a.config))).get('wayland_display','auto'),a.focus_mode or 'persistent',a.focus_interval or 'fixed',a.focus_gc or 'normal')
        return
    if a.desktop_focus and (a.resume or a.tui):
        ap.error('Use --desktop-focus with a new CLI run')
    if a.calibration_from and (a.resume or a.tui):
        ap.error('Use --calibration-from with a new CLI run')
    if sys.version_info < (3,12): ap.error('Python 3.12 or newer required')
    if a.tui or len(sys.argv)==1:
        from tui import launch
        return launch()
    if not a.output: ap.error('--output required in CLI mode')
    root=P(a.output).absolute()
    if not (SYS/'available_governors').is_file() or not GOV.is_file(): ap.error('CPUIdle governor interface unavailable')
    if a.estimate:
        if a.resume: ap.error('--estimate is not supported with --resume')
        return prepare(a,root,lambda:None)
    if os.geteuid()!=0: ap.error('Run as root (sudo)')
    from ownership import output_workspace
    lockfd=os.open('/run/lock/hc-idlebench.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    with os.fdopen(lockfd,'r+') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: ap.error('Another hC-idlebench run is active')
        with output_workspace(root,a.resume) as (stage,publish):
            prepare(a,stage,publish)

def prepare(a,root,publish):
    ap=argparse.ArgumentParser(prog='idlebench.py')
    c={} if a.resume else json.loads(read(P(a.config)))
    if not isinstance(c,dict): ap.error('Configuration must be an object')
    if a.resume:
        if json.loads(read(root/'manifest.json')).get('version')!=VERSION: ap.error('Resume requires the same runner version; use recommend.py for older results')
        if any((a.profile,a.quick,a.governors,a.workloads,a.runs,a.reference,a.no_inhibit)): ap.error('Resume uses saved configuration; omit overrides')
        c=json.loads(read(root/'manifest.json'))['config']
    else:
        profile='quick' if a.quick else a.profile or 'standard'
        r,i,d,cy,w,re_=PROFILES[profile];c.update(profile=profile,rounds=r,idle_duration=i,duration=d,cyclic_duration=cy,warmup=w,rest=re_)
        if a.wayland_display: c['wayland_display']=a.wayland_display
        if a.governors:c['governors']=a.governors.split(',')
        c['workloads']=PROFILE_WORK[profile].copy()
        if a.workloads:c['workloads']=a.workloads.split(',')
        if a.desktop_focus:
            c['workloads'].extend(focus.WORK[:1] if a.desktop_focus=='idle' else focus.WORK)
        if a.runs is not None:c['rounds']=a.runs
        if a.reference:c['reference']=a.reference
        c['inhibit']=c.get('inhibit',True) and not a.no_inhibit
    from validation import validate
    validate(c,PROFILES,WORK+EXT_WORK+focus.WORK+light.WORKS+['video','desktop'],a.resume)
    kinds=expanded(c);c['workloads']=kinds
    if set(kinds).intersection(light.WORKS):
        if not a.resume:
            c.update(light_version=light.VERSION,light_backend=a.input_backend or 'auto')
        if c.get('light_backend') not in light.BACKENDS or c.get('light_version')!=light.VERSION:
            ap.error('Invalid desktop session configuration')
    elif getattr(a,'input_backend',None):
        ap.error('--input-backend requires a desktop session')
    if set(light.BROWSER_WORKS).intersection(kinds):
        if not a.resume:
            c.update(everyday_toolkit=a.everyday_toolkit or daily.DEFAULT_TOOLKIT,everyday_version=daily.VERSION,everyday_browser=a.everyday_browser or 'auto')
        if c.get('everyday_toolkit') not in daily.TOOLKITS or c.get('everyday_version')!=daily.VERSION or c.get('everyday_browser') not in (daily.BROWSERS if a.resume else ('auto',*daily.BROWSERS)):
            ap.error('Invalid Desktop Everyday configuration')
    elif getattr(a,'everyday_toolkit',None):
        ap.error('--everyday-toolkit requires desktop-everyday or desktop-multitasking')
    elif getattr(a,'everyday_browser',None):
        ap.error('--everyday-browser requires desktop-everyday or desktop-multitasking')
    if multi.WORK in kinds:
        if not a.resume:
            c['multitasking']=multi.config()
        if c.get('multitasking')!=multi.config():
            ap.error('Background workload or zlib version changed')
    if set(kinds).intersection(focus.WORK):
        if not a.resume:
            c['focus_mode']=a.focus_mode or 'persistent'
            c['focus_interval']=a.focus_interval or 'fixed'
            c['focus_seed']=1404
            c['focus_gc']=a.focus_gc or 'normal'
        if c.get('focus_gc') not in focus.GC_MODES:
            ap.error('Invalid desktop GC mode')
        if c.get('focus_interval') not in focus.INTERVALS or c.get('focus_seed')!=1404:
            ap.error('Invalid desktop interval settings')
        if c.get('focus_mode') not in ('persistent','legacy'):
            ap.error('Invalid desktop focus mode')
    elif a.focus_mode or a.focus_interval or a.focus_gc:
        ap.error('A focus option requires a desktop focus workload')
    if any(k not in WORK+EXT_WORK+focus.WORK+light.WORKS+['video','desktop'] for k in kinds) or len(set(kinds))!=len(kinds):ap.error('Invalid or duplicate workloads')
    if any(c[k]<=0 for k in ('burst_hashes','battery_sample_s','duration','rounds','idle_duration','cyclic_duration')):ap.error('Positive settings required')
    available=read(SYS/'available_governors').split();gs=[g for g in c['governors'] if g in available]
    if not gs or len(set(gs))!=len(gs):ap.error('Select available unique governors')
    c['reference']=c.get('reference') if c.get('reference') in gs else gs[0]
    print(f'Estimated duration: {estimate(c,gs,kinds)/60:.1f} minutes; {len(gs)*len(kinds)*c["rounds"]} measurements',flush=True)
    if a.estimate:return
    if os.geteuid()!=0:ap.error('Run as root (sudo)')
    execute(a,c,kinds,gs,root,publish)

def execute(a,c,kinds,gs,root,publish):
    root.mkdir(parents=True,exist_ok=True)
    print('Governors:',gs,'; unavailable:',set(c['governors'])-set(gs),flush=True)
    required=['turbostat']+(['cyclictest'] if any(k.startswith('cyclic-') for k in kinds) else [])+(['hackbench'] if 'hackbench' in kinds else [])+(['schbench'] if any(k.startswith('schbench-') for k in kinds) else [])+(['mpv'] if 'video' in kinds else [])
    for x in required:
        if not shutil.which(x): raise RuntimeError('Missing executable: '+x)
    if 'video' in kinds and not P(c['video']).is_file(): raise RuntimeError('Set video to a local file')
    if 'desktop' in kinds and not c['desktop_command']: raise RuntimeError('Set desktop_command')
    if any(k in kinds for k in ('video','desktop')) and not os.environ.get('SUDO_USER'): raise RuntimeError('GUI workloads require sudo from desktop user')
    if set(kinds).intersection(focus.WORK+light.WORKS+['video','desktop']):
        c['wayland_display']=focus.resolve_display(c.get('wayland_display','auto'))
        print('Wayland display:',c['wayland_display'],flush=True)
    hashes = binary_hashes(required)
    if set(kinds).intersection(light.WORKS):
        print('Desktop input moves the pointer and scrolls. Leave the unlocked desktop untouched.',flush=True)
        browser=None
        if set(light.BROWSER_WORKS).intersection(kinds):
            browser=c['everyday_browser']=daily.browser(c['everyday_browser'])
            current=daily.language(os.environ)
            if a.resume and c.get('everyday_language')!=current:
                raise ValueError('Everyday browser language changed. Resume with the original locale.')
            c['everyday_language']=current
            print('Desktop session browser:',browser,flush=True)
            print(daily.context_label(c['everyday_toolkit'],current),flush=True)
        c['light_backend']=light.probe(c['wayland_display'],c['light_backend'],browser)
        print('Desktop input:',c['light_backend'],flush=True)
        c['light_sources']=light.preflight()
        for binary in light.TOOLS+((browser,) if browser else ()):
            with open(shutil.which(binary,path=os.defpath),'rb') as f:
                hashes[binary]=hashlib.file_digest(f,'sha256').hexdigest()
    if set(kinds).intersection(focus.WORK):
        focus.check(c['wayland_display'],c['focus_mode'])
        for app in focus.APPS:
            with open(shutil.which(app,path=os.defpath),'rb') as f:
                hashes[app] = hashlib.file_digest(f,'sha256').hexdigest()
        plan={k:focus.workers(k) for k in kinds if k in focus.WORK}
        if a.resume and c.get('desktop_workers') != plan:
            raise ValueError('Desktop CPU availability changed')
        c['desktop_workers']=plan
        print('Desktop focus will switch Kate and Dolphin windows. Leave Plasma unlocked and untouched.',flush=True)
    from activity import preflight
    print('Preflight: sampling background activity for 30 seconds...',flush=True)
    while True:
        check=preflight()
        dump(root/'preflight.json',check);publish()
        if not check['warnings']: break
        print('WARNING: '+ '; '.join(check['warnings']),flush=True)
        if not sys.stdin.isatty():
            print('Non-interactive run: continuing with diagnostic warning.',flush=True);break
        choice=input('Retry, continue or abort? [r/c/a, default a] ').strip().lower()
        if choice=='r':continue
        if choice=='c':break
        raise SystemExit('Preflight aborted')
    original=read(GOV)
    meta={'binary_sha256':hashes,'scoring_method':DEFAULT_METHOD,'config':c,'governors':gs,'kernel':os.uname().release,'driver':read(SYS/'current_driver'),'cmdline':read(P('/proc/cmdline')),'version':VERSION,'original_governor':original,**metadata()}
    priority=(json.loads(read(root/'manifest.json')).get('report_priority') if a.resume
              else getattr(a,'report_priority',None))
    if priority is not None:
        meta['report_priority']=priority
    if not a.resume:
        source = a.calibration_from
        if source:
            c.update(reuse_calibration(source,meta))
            print('Using saved calibration. Checking schbench load if selected.',flush=True)
        if 'race-to-idle' in kinds and not source:
            c['race_calibration']=calibrate()
        if any(k.startswith('schbench-') for k in kinds):
            threads = int(c['schbench_calibration']['args'][3]) if source else None
            c['schbench_calibration']=calibrate_schbench(threads)
            if source and not c['schbench_calibration']['target_met']:
                raise ValueError('Saved schbench settings outside target on this run. Check background activity.')
            print('Schbench calibration:',c['schbench_calibration'],flush=True)
    if (root/'manifest.json').exists():
        if not a.resume or json.loads(read(root/'manifest.json'))!=meta: raise RuntimeError('Existing run: use --resume with identical configuration and kernel')
    else:
        if any(root.glob('r*/result.json')): raise RuntimeError('Output already contains results')
        dump(root/'manifest.json',meta)
    versions={}
    for x in required:
        try:
            v=subprocess.run([x,'--version'],capture_output=True,text=True,timeout=5); versions[x]=(v.stdout+v.stderr)[:4000]
        except (OSError,subprocess.TimeoutExpired): pass
    dump(root/'tool-versions.json',versions)
    listed=subprocess.run(['turbostat','--list'],capture_output=True,text=True,check=True); (root/'turbostat-columns.txt').write_text(listed.stdout+listed.stderr)
    publish()
    def stop(*_): raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,stop)
    from inhibit import inhibit
    with inhibit(c.get('inhibit',True), cleanup=lambda result: dump(root/'inhibition-cleanup.json',result)) as status:
        dump(root/'inhibition.json',status)
        print('Inhibition:',status,flush=True)
        if status['enabled'] and any(status.get(k)!='acquired' for k in ('display','screen_lock','suspend')):
            print('WARNING: Inhibition incomplete; configure desktop power settings manually.',flush=True)
        try:
            session_id=None
            if set(kinds).intersection(focus.WORK) and any(
                    not (root/f'r{i:02d}-{g}-{w}'/'result.json').exists()
                    for i in range(1,c['rounds']+1) for g in gs for w in kinds if w in focus.WORK):
                session_id=focus.baseline(root,c,original)
                publish()
            for r in range(c['rounds']):
                order=gs[r%len(gs):]+gs[:r%len(gs)]
                if (r//len(gs))%2: order.reverse()
                for g in order:
                    for selected in kinds:
                        kind='cyclic' if selected.startswith('cyclic-') else selected
                        intervals=[int(selected.split('-')[1])] if kind=='cyclic' else [0]
                        for interval in intervals:
                            name=kind+(f'-{interval}' if interval else ''); d=root/f'r{r+1:02d}-{g}-{name}';d.mkdir(exist_ok=True)
                            if (d/'result.json').exists():continue
                            writegov(g)
                            progress = r*len(gs)*len(kinds)+order.index(g)*len(kinds)+kinds.index(selected)+1
                            total = c['rounds']*len(gs)*len(kinds)
                            duration=duration_for(c,name)
                            if kind=='idle': cmd=['sleep',str(duration)]
                            elif kind in ('periodic','random'):cmd=[sys.executable,__file__,'worker',kind,str(duration),str(r),str(c['burst_hashes'])]
                            elif kind in EXT_WORK:cmd=[sys.executable,str(BASE/'extension.py'),kind,str(duration),json.dumps(c.get('race_calibration',[])),json.dumps(c.get('schbench_calibration'))]
                            elif kind=='cyclic':cmd=['cyclictest','--quiet','--mlockall','--smp','--priority=80','--interval='+str(interval),'--distance=0','--default-system','--histogram=10000','-D',str(c['cyclic_duration'])]
                            elif kind=='hackbench':cmd=['hackbench','-s','512','-l',str(c.get('hackbench_loops',2000)),'-g','15','-f','25','-P']
                            elif kind in light.WORKS:
                                cmd=[sys.executable,'-I',light.RELAY]
                            elif kind in focus.WORK:
                                cmd=[sys.executable,'-I','-c',focus.RELAY,str(duration*3+30)]
                            elif kind in ('video','desktop'):
                                user=os.environ['SUDO_USER']; uid=os.stat('/run/user/'+str(os.environ['SUDO_UID'])).st_uid
                                prefix=['sudo','-u',user,'env','XDG_RUNTIME_DIR=/run/user/'+str(uid),'WAYLAND_DISPLAY='+c['wayland_display'],'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/'+str(uid)+'/bus']
                                cmd=prefix+(['mpv','--no-config','--hwdec=auto','--loop-file=inf','--length='+str(duration),'--no-osc',c['video']] if kind=='video' else c['desktop_command'])
                                cmd=['timeout','--signal=INT','--kill-after=10',str(duration+15)]+cmd
                            else:raise RuntimeError('Unknown workload '+kind)
                            from activity import sample as activity_sample
                            for attempt in range(2):
                                row={'round':r+1,'governor':g,'workload':name}
                                time.sleep(c['warmup']);time.sleep(c['rest'])
                                print(f'[{progress}/{total}] Round {r+1}: {g} / {name} (attempt {attempt+1}/2)',flush=True)
                                try: dump(d/'background.json',activity_sample())
                                except (OSError,ValueError) as e: dump(d/'background.json',{'error':str(e)})
                                from napdiag import capture, config_changed
                                nap_before=capture() if 'nap' in gs else {}
                                if 'nap' in gs: dump(d/'nap-before.json',nap_before)
                                try:
                                    if kind in light.WORKS:
                                        app=c['everyday_browser'] if kind in light.BROWSER_WORKS else None
                                        with light.ready(c['wayland_display'],c['light_backend'],r+1,d,browser=app,toolkit=c.get('everyday_toolkit',daily.DEFAULT_TOOLKIT),multitask=kind==multi.WORK) as channel:
                                            before,after,power,t0,t1,e0,e1 = measure(cmd,d,c['battery_sample_s'],row,channel)
                                        row.update(light.parse(read(d/'workload.txt'),r+1,c['light_backend'],browser=app,multitask=kind==multi.WORK))
                                        if row.get('light_sources')!=light.source_label(c['light_sources']):
                                            raise ValueError('Powercap selection changed after preflight')
                                    elif kind in focus.WORK:
                                        count=c['desktop_workers'][kind]
                                        with focus.ready(c['wayland_display'],count,duration,d,c['focus_mode'],c['focus_interval'],c['focus_seed']+r,c['focus_gc']) as channel:
                                            before,after,power,t0,t1,e0,e1 = measure(cmd,d,c['battery_sample_s'],row,channel)
                                        row.update(focus.parse(read(d/'workload.txt'),count,duration,c['focus_mode'],c['focus_interval'],c['focus_seed']+r,c['focus_gc']))
                                        row['desktop_session']=session_id
                                        row['governor_position']=order.index(g)+1
                                    else:
                                        before,after,power,t0,t1,e0,e1 = measure(cmd,d,c['battery_sample_s'],row)
                                    if kind == 'cyclic':
                                        parse_cyclic(read(d/'workload.txt'),row)
                                except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError) as e:
                                    idx=1
                                    while (d/f'attempt-{idx:03d}').exists(): idx+=1
                                    failed=d/f'attempt-{idx:03d}';failed.mkdir()
                                    for filename in ('workload.txt','stderr.txt','desktop.log','turbostat.txt','background.json','nap-before.json'):
                                        if (d/filename).exists(): shutil.move(d/filename,failed/filename)
                                    dump(failed/'failure.json',{'error':str(e),'returncode':getattr(e,'returncode',None),'command':getattr(e,'cmd',cmd)})
                                    publish()
                                    if attempt: raise SystemExit('Measurement failed twice. Resume using sudo ./idlebench.py --resume --output '+str(a.output)) from e
                                    print('Measurement failed; retrying after warmup.',flush=True)
                                else: break
                            nap_after=capture() if 'nap' in gs else {}
                            if 'nap' in gs: dump(d/'nap-after.json',nap_after)
                            row['nap_config_changed']=int(config_changed(meta['nap'],nap_before,nap_after)) if 'nap' in gs else 0
                            dump(d/'power-samples.json',power)
                            dump(d/'thermal.json',{'before':t0,'after':t1})
                            dump(d/'rapl.json',{'before':e0,'after':e1})
                            delta={k:after[k]-v for k,v in before.items() if k in after and after[k]>=v};dump(d/'idle-delta.json',delta)
                            for key in ('usage','above','below','rejected','time'): row['idle_'+key]=sum(v for k,v in delta.items() if k.endswith('/'+key))
                            parse_turbostat(d/'turbostat.txt',row)
                            if kind in light.WORKS:
                                row['governor_position']=order.index(g)+1
                                light.diagnostics(row,nap_before,nap_after)
                            if row['idle_usage']:
                                for k in ('above','below'):
                                    if any(x.endswith('/'+k) for x in delta): row['idle_'+k+'_pct']=100*row['idle_'+k]/row['idle_usage']
                            if kind in ('periodic','random') or kind in EXT_WORK:
                                w=json.loads(read(d/'workload.txt').splitlines()[-1]); row.update(w)
                                if 'Pkg_energy_J' in row and w['hash_operations'] and not kind.startswith('schbench'): row['Pkg_J_per_million_hashes']=row['Pkg_energy_J']*1e6/w['hash_operations']
                            elapsed=row['elapsed_s']
                            if 'ts_duration_s' in row:
                                row['wrapper_delta_s']=elapsed-row['ts_duration_s']
                            for k,v in power[-1].items():
                                if k.endswith('/energy_now') and k in power[0]:
                                    try: row['battery_'+P(k).parent.name+'_delta_Wh']=(int(power[0][k])-int(v))/1e6
                                    except ValueError: pass
                            discharge=[v for k,v in row.items() if k.startswith('battery_') and k.endswith('_delta_Wh')]
                            samples=power[:-1] if row['power_sampling_enabled'] else []
                            states={tuple(sorted((k,v) for k,v in x.items() if k.endswith('/online'))) for x in power}
                            row['power_source_changed']=int(len(states)>1)
                            row['battery_status_changed']=int(len({tuple(sorted((k,v) for k,v in x.items() if k.endswith('/status'))) for x in power})>1)
                            on_ac=any(k.endswith('/online') and v=='1' for x in power for k,v in x.items())
                            row['rapl_available']=int(bool(e0))
                            row['battery_samples']=len(samples)
                            if elapsed>=60 and not on_ac and not row['power_source_changed'] and not row['battery_status_changed'] and samples and all(any(k.endswith('/status') and v=='Discharging' for k,v in x.items()) for x in samples):
                                watts=[sum(int(v) for k,v in x.items() if k.endswith('/power_now'))/1e6 for x in samples if any(k.endswith('/power_now') for k in x)]
                                if len(watts)>=3:row['battery_power_now_W']=statistics.mean(watts)
                                if discharge:row['battery_discharge_W']=sum(discharge)*3600/row['power_window_s']
                            if 'bursts' in row:row['late_bursts_pct']=100*row['late_bursts']/row['bursts']
                            warnings=[]
                            if row.get('multi_missed'): warnings.append(multi.MISS)
                            if row.get('multi_late'): warnings.append('Background job overrun')
                            if row['nap_config_changed']: warnings.append('NAP configuration changed or unreadable')
                            if row['power_source_changed']:warnings.append('AC connection changed')
                            if row['battery_status_changed']:warnings.append('Battery charging status changed')
                            if not e0:warnings.append('Direct RAPL unavailable')
                            if not on_ac and any(k.endswith('/status') for x in power for k in x):
                                if elapsed<60:warnings.append('Battery window too short')
                                elif 'battery_discharge_W' not in row and 'battery_power_now_W' not in row:warnings.append('Battery discharge measurement unavailable')
                            if row.get('late_bursts_pct',0)>5:warnings.append('More than 5% late bursts')
                            if kind.startswith('schbench'):
                                if not c['schbench_calibration']['target_met']: warnings.append('Schbench calibration outside target')
                                if not row.get('schbench_percentiles_parsed'): warnings.append('Schbench percentile parsing incomplete')
                                if 'schbench_average_rps' not in row: warnings.append('Schbench average RPS unavailable')
                            row['warnings']='; '.join(filter(None,[*warnings,row.get('warnings')]))
                            if kind=='hackbench':
                                for l in read(d/'workload.txt').splitlines():
                                    if l.startswith('Time:'):row['hackbench_s']=float(l.split()[1])
                            dump(d/'result.json',row);summarize(root);publish()
        finally:
            writegov(original);summarize(root)
            from recommend import evaluate
            if list(root.glob('r*/result.json')): evaluate(root)
            try:
                from report import generate
                generate(root)
            except Exception as e:
                print('WARNING: HTML report generation failed: '+str(e),file=sys.stderr)
            if any(k in EXT_WORK for k in kinds) and (root/'summary.txt').exists(): shutil.copyfile(root/'summary.txt',root/'extension-summary.txt')
if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='worker':workload(sys.argv[2],float(sys.argv[3]),int(sys.argv[4]),int(sys.argv[5]))
    else:
        try: main()
        except (OSError,ValueError,KeyError,RuntimeError,subprocess.SubprocessError) as e:
            print(f'hC-idlebench: {e}',file=sys.stderr);sys.exit(1)
