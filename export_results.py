"""Allowlisted public export: no raw host identifiers or sysfs paths."""
import argparse,json,tarfile,tempfile
from pathlib import Path
from recommend import evaluate
from characteristics import battery_context
p=argparse.ArgumentParser();p.add_argument('directory');p.add_argument('archive');a=p.parse_args();src=Path(a.directory)
with tempfile.TemporaryDirectory() as t:
    dst=Path(t)/'idlebench-results';dst.mkdir();m=json.loads((src/'manifest.json').read_text());c=m['config']; safe={k:c[k] for k in ('rounds','profile','workloads','reference','duration','idle_duration','cyclic_duration','burst_hashes','hackbench_loops') if k in c}; mm={k:m[k] for k in ('kernel','driver','governors','version') if k in m};safe['schbench_calibration']={'target_met':c.get('schbench_calibration',{}).get('target_met',False)}; mm['system_battery']=battery_context([(src,m,[])]);mm['config']=safe;mm['cpu']='\n'.join(l for l in m.get('cpu','').splitlines() if l.split(':')[0].strip() in ('model name','vendor_id','cpu family','model','stepping'));(dst/'manifest.json').write_text(json.dumps(mm,indent=2))
    keys={'round','governor','workload','hash_operations','schedule_sha256','late_bursts_pct','cyclic_overflow','power_source_changed','battery_status_changed','hackbench_s','cyclic_max_us'}|{'Pkg_J_per_million_hashes','hashes_per_s','schbench_average_rps','schbench_percentiles_parsed','cyclic_p99_us','cyclic_p99.9_us','schbench_wakeup_p99_us','schbench_wakeup_p99.9_us','schbench_request_p99_us','schbench_request_p99.9_us'}
    for f in src.glob('r*/result.json'):
        r=json.loads(f.read_text()); d=dst/f.parent.name;d.mkdir();(d/'result.json').write_text(json.dumps({k:v for k,v in r.items() if k in keys or k.startswith('ts_')},indent=2))
    evaluate(dst)
    with tarfile.open(a.archive,'w:gz') as z:z.add(dst,arcname=dst.name)
