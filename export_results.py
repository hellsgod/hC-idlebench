# SPDX-License-Identifier: GPL-3.0-only
"""Reduced public export. Run as an ordinary user; review before sharing."""
import argparse,json,tarfile,tempfile,math,re
from pathlib import Path
from recommend import evaluate
from scoring import DEFAULT_METHOD, method_arg
from characteristics import battery_context

TOKEN=re.compile(r'[A-Za-z0-9_.+%-]{1,128}')
CPU=re.compile(r'[A-Za-z0-9 ()@.+_\-]{1,160}')
WARNINGS={'NAP configuration changed or unreadable','AC connection changed','Battery charging status changed','Direct RAPL unavailable','Battery window too short','Battery discharge measurement unavailable','More than 5% late bursts','Schbench calibration outside target','Schbench percentile parsing incomplete','Schbench average RPS unavailable'}
METRICS={'nap_config_changed','hash_operations','late_bursts_pct','cyclic_overflow','power_source_changed','battery_status_changed','hackbench_s','cyclic_max_us','Pkg_J_per_million_hashes','hashes_per_s','schbench_average_rps','schbench_percentiles_parsed','idle_above_pct','idle_below_pct','elapsed_s','Pkg_energy_J','Cor_energy_J','battery_discharge_W','battery_power_now_W'}
METRICS |= {f'{prefix}_p{q}_us' for prefix in ('cyclic','schbench_wakeup','schbench_request') for q in ('50','90','95','99','99.9')}
import desktop as focus
METRICS |= focus.FOCUS | focus.TIMING | focus.QUARTERS | {'governor_position'} | {'desktop_workers','focus_pairs'}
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
        if c.get('focus_mode') in ('legacy','persistent'):
            safe['focus_mode']=c['focus_mode']
            if c.get('focus_gc') in focus.GC_MODES:
                safe['focus_gc']=c['focus_gc']
            if c.get('focus_interval') in focus.INTERVALS and c.get('focus_seed')==1404:
                safe.update(focus_interval=c['focus_interval'],focus_seed=1404)
        mm={k:token(m[k]) for k in ('kernel','driver','version') if k in m};mm['governors']=[token(g) for g in m['governors']];mm['system_battery']=battery_context([(src,m,[])]);mm['config']=safe
        if m.get('original_governor'):mm['original_governor']=token(m['original_governor'])
        cpu=[]
        for l in m.get('cpu','').splitlines():
            k,sep,v=l.partition(':');k=k.strip();v=v.strip()
            if sep and k in ('model name','vendor_id','cpu family','model','stepping') and CPU.fullmatch(v) and k not in [x.split(':')[0].strip() for x in cpu]:cpu.append(f'{k}: {v}')
        mm['nap']={k:v for k,v in m.get('nap',{}).items() if k in ('/sys/devices/system/cpu/nap/power_profile','/sys/devices/system/cpu/nap/prewake') and isinstance(v,str) and TOKEN.fullmatch(v)}
        mm['cpu']='\n'.join(cpu);mm['public_export']=True
        mm['scoring_method']=method
        mm['archived_failed_attempts']=len(list(src.glob('r*/attempt-*/failure.json')))
        (dst/'manifest.json').write_text(json.dumps(mm,indent=2))
        for f in src.glob('r*/result.json'):
            r=json.loads(f.read_text());i=r['round'];g=token(r['governor']);w=token(r['workload'])
            if type(i) is not int or not 1<=i<=100:raise ValueError('Invalid round')
            d=dst/f'r{i:02d}-{g}-{w}';d.mkdir()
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
