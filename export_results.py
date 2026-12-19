# SPDX-License-Identifier: GPL-3.0-only
"""Reduced public export. Run as an ordinary user; review before sharing."""
import argparse,json,tarfile,tempfile,math,re
from pathlib import Path
from recommend import evaluate
from scoring import DEFAULT_METHOD, method_arg
from characteristics import battery_context

TOKEN=re.compile(r'[A-Za-z0-9_.+%-]{1,128}')
CPU=re.compile(r'[A-Za-z0-9 ()@.+_\-]{1,160}')
WARNINGS={'Incomplete targeted overlap','Background job overrun','NAP configuration changed or unreadable','AC connection changed','Battery charging status changed','Direct RAPL unavailable','Battery window too short','Battery discharge measurement unavailable','More than 5% late bursts','Schbench calibration outside target','Schbench percentile parsing incomplete','Schbench average RPS unavailable'}
METRICS={'nap_config_changed','hash_operations','late_bursts_pct','cyclic_overflow','power_source_changed','battery_status_changed','hackbench_s','cyclic_max_us','Pkg_J_per_million_hashes','hashes_per_s','schbench_average_rps','schbench_percentiles_parsed','idle_above_pct','idle_below_pct','elapsed_s','Pkg_energy_J','Cor_energy_J','battery_discharge_W','battery_power_now_W'}
METRICS |= {f'{prefix}_p{q}_us' for prefix in ('cyclic','schbench_wakeup','schbench_request') for q in ('50','90','95','99','99.9')}
import desktop as focus
import desktop_light as light
import everyday as daily
import multitasking as multi
METRICS |= light.METRICS | set(light.SWITCHES+daily.EXTRA_SWITCHES) | daily.METRICS | multi.METRICS | {"Sys_energy_J"}
METRICS |= focus.FOCUS | focus.TIMING | focus.QUARTERS | {'governor_position'} | {'desktop_workers','focus_pairs'}
def cpu_field(key,value):
    # AMD model names can include "w/ Radeon". Keep paths out of reduced exports.
    if key=='model name':
        value=value.replace(' w/ ', ' w  ')
    return CPU.fullmatch(value)


def token(v):
    if not isinstance(v,str) or not TOKEN.fullmatch(v): raise ValueError('Invalid public metadata token')
    return v

def number(v): return type(v) in (int,float,bool) and math.isfinite(v)
def export(src,archive,method=DEFAULT_METHOD):
    src=Path(src)
    with tempfile.TemporaryDirectory() as t:
        dst=Path(t)/'idlebench-results';dst.mkdir()
        m=json.loads((src/'manifest.json').read_text());c=m['config']
        safe={k:c[k] for k in ('rounds','duration','idle_duration','cyclic_duration','burst_hashes','hackbench_loops') if k in c and number(c[k])}
        safe.update(profile=token(c['profile']),workloads=[token(w) for w in c['workloads']],schbench_calibration={'target_met':c.get('schbench_calibration',{}).get('target_met') is True})
        if set(light.WORKS).intersection(safe['workloads']) and c.get('light_backend') in light.BACKENDS[1:] and c.get('light_version') in (1,light.VERSION):
            safe.update(light_version=int(c['light_version']),light_backend=c['light_backend'])
            if set(light.BROWSER_WORKS).intersection(safe['workloads']) and c.get('everyday_browser') in daily.BROWSERS and c.get('everyday_version') in (1,2,daily.VERSION):
                safe.update(everyday_browser=c['everyday_browser'],everyday_version=int(c['everyday_version']))
                if c.get('everyday_toolkit') in daily.TOOLKITS:
                    safe['everyday_toolkit']=c['everyday_toolkit']
            bg=c.get('multitasking')
            if multi.WORK in safe['workloads'] and isinstance(bg,dict):
                runtime=bg.get('zlib')
                if isinstance(runtime,str) and TOKEN.fullmatch(runtime):
                    spec=multi.config()
                    if bg.get('version')==2: spec['version']=2
                    if bg.get('version')==1:
                        spec=dict(version=1,jobs=96,period_ms=1000,bytes_per_job=4194304,level=1)
                    spec['zlib']=runtime
                    if bg==spec:
                        safe['multitasking']=spec
            meters=c.get('light_sources')
            if isinstance(meters,dict):
                safe['light_sources']={k:v for k,v in meters.items() if re.fullmatch(r'package-\d+|psys',k)
                                       and isinstance(v,str) and re.fullmatch(r'intel-rapl(?:-mmio)?:\d+',v)}
        if c.get('focus_mode') in ('legacy','persistent'):
            safe['focus_mode']=c['focus_mode']
            if c.get('focus_gc') in focus.GC_MODES:
                safe['focus_gc']=c['focus_gc']
            if c.get('focus_interval') in focus.INTERVALS and c.get('focus_seed')==1404:
                safe.update(focus_interval=c['focus_interval'],focus_seed=1404)
        mm={k:token(m[k]) for k in ('kernel','driver','version') if k in m};mm['governors']=[token(g) for g in m['governors']];mm['system_battery']=battery_context([(src,m,[])]);mm['config']=safe
        if m.get('report_priority') in ('Balanced','Responsive','Efficiency','All'):
            mm['report_priority']=m['report_priority']
        if m.get('original_governor'):mm['original_governor']=token(m['original_governor'])
        cpu=[]
        for l in m.get('cpu','').splitlines():
            k,sep,v=l.partition(':');k=k.strip();v=v.strip()
            if sep and k in ('model name','vendor_id','cpu family','model','stepping') and cpu_field(k,v) and k not in [x.split(':')[0].strip() for x in cpu]:cpu.append(f'{k}: {v}')
        mm['nap']={k:v for k,v in m.get('nap',{}).items() if k in ('/sys/devices/system/cpu/nap/power_profile','/sys/devices/system/cpu/nap/prewake') and isinstance(v,str) and TOKEN.fullmatch(v)}
        mm['cpu']='\n'.join(cpu);mm['public_export']=True
        mm['scoring_method']=method
        mm['archived_failed_attempts']=len(list(src.glob('r*/attempt-*/failure.json')))
        (dst/'manifest.json').write_text(json.dumps(mm,indent=2))
        for f in src.glob('r*/result.json'):
            r=json.loads(f.read_text());i=r['round'];g=token(r['governor']);w=token(r['workload'])
            if type(i) is not int or not 1<=i<=100:raise ValueError('Invalid round')
            d=dst/f'r{i:02d}-{g}-{w}';d.mkdir()
            light.enrich(r,f.parent)
            if w in light.WORKS:
                r.update(zip(light.SWITCHES+daily.EXTRA_SWITCHES,light.switch_values(r,f.parent)))
            out={k:v for k,v in r.items() if (k in METRICS or (k.startswith('ts_') and TOKEN.fullmatch(k))) and number(v)}
            out.update(round=i,governor=g,workload=w)
            if re.fullmatch(r'[0-9a-f]{64}',str(r.get('schedule_sha256',''))):out['schedule_sha256']=r['schedule_sha256']
            warnings=[]
            for msg in str(r.get('warnings','')).split('; '):
                if msg in WARNINGS or re.fullmatch(r'Cyclictest histogram overflow: [0-9]+',msg):warnings.append(msg)
                elif msg:warnings.append('Other warning (details omitted)')
            out['warnings']='; '.join(warnings)
            (d/'result.json').write_text(json.dumps(out,indent=2,allow_nan=False))
        evaluate(dst,method=method)
        with tarfile.open(archive,'w:gz') as z:z.add(dst,arcname=dst.name)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('directory');p.add_argument('archive');method_arg(p);a=p.parse_args();export(a.directory,a.archive,a.method)
if __name__=='__main__':main()
