"""Method 2: conservative, profile-specific comparison; no forced winner."""
import json, statistics as st, math, argparse
from pathlib import Path
from characteristics import battery_context, describe
PROFILES={'Efficiency':(35,35,10,10,10),'Balanced':(25,25,20,20,10),'Responsive':(10,15,30,35,10)}
NAMES=['Idle efficiency','Mixed efficiency','Wakeup latency','Responsiveness under load','Throughput']
CY=[f'cyclic-{i}' for i in (200,1000,5000,10000)]
BASE=['idle','periodic','random',*CY,'hackbench']
EXT=['partial-25','partial-50','partial-75','schbench-0','schbench-50','schbench-75','race-to-idle']
SETS={'quick':BASE+['schbench-0','schbench-75','race-to-idle'],'standard':BASE+['partial-50','schbench-0','schbench-50','schbench-75','race-to-idle'],'extended':BASE+EXT}
def load(root):
    return json.loads((root/'manifest.json').read_text()),[json.loads(p.read_text()) for p in root.glob('r*/result.json')]
def evaluate(root, extension=None, output=None):
    root=Path(root); m,rows=load(root); sources=[(root,m,rows)]; issues=[]; notes=[]
    if extension:
        e=Path(extension); em,er=load(e); sources.append((e,em,er))
        for k in ('cpu','kernel','driver','cmdline','power_policy','states','nap'):
            if m.get(k)!=em.get(k): issues.append('Source metadata differs: '+k)
        if set(m['governors'])!=set(em['governors']) or m['config']['rounds']!=em['config']['rounds']: issues.append('Source governor/repetition mismatch')
        if em['config'].get('profile')!='extension': issues.append('Second source must be extension profile')
        rows=rows+er
    gs=m['governors']; n=m['config']['rounds']; profile=m['config'].get('profile','standard'); required=SETS.get(profile,[])
    lines=['hC-idlebench — Governor recommendation (method 2)',f'Profile: {profile}; repetitions: {n}; measurements: {len(rows)}','Kernel: '+m['kernel'],'Governors: '+', '.join(gs),'Package energy is not whole-system energy.']
    if extension: lines+=['Combined historical runs: separate sessions; round pairing only within each workload.','Standard scoring uses the standard subset; additional extension measurements are diagnostic.']
    dest=Path(output) if output else root/'recommendation.txt'
    def emit(extra):
        dest.write_text('\n'.join(lines+extra)+'\n');return dest
    if len(gs)<2:return emit(['No comparison available.'])
    if not required:return emit(['No integrated score for extension-only/custom profile.'])
    data={}; index={}
    for src,meta,rr in sources:
        for r in rr:
            w=r['workload'];g=r['governor'];i=r['round'];key=(g,w,i)
            if w not in required:continue
            if key in index:issues.append('Duplicate measurement: '+str(key))
            index[key]=r
            changed=r.get('power_source_changed')
            if changed and meta.get('version')=='0.4':
                f=src/f'r{i:02d}-{g}-{w}'/'power-samples.json'
                if f.exists():
                    samples=json.loads(f.read_text()); states={tuple(sorted((k,v) for k,v in x.items() if k.endswith('/online') and x.get(k.rsplit('/',1)[0]+'/type') in ('Mains','USB','USB_C','USB_PD','Wireless'))) for x in samples}
                    if len(states)==1 and (any(states) or (samples and all(all(k=="monotonic_s" or "/hidpp_battery_" in k for k in x) for x in samples))):changed=False;notes.append('Legacy peripheral power warning rechecked.')
            if i not in range(1,n+1) or g not in gs: issues.append('Unexpected measurement: '+str(key))
            if changed or r.get('late_bursts_pct',0)>5 or r.get('cyclic_overflow',0):issues.append('Quality warning: '+str(key))
            if r.get('battery_status_changed'):notes.append('Battery charging status changed during measurement.')
            if w.startswith('schbench-'):
                target=int(w.split('-')[1]); busy=r.get('ts_Busy%',-1)
                if not target+10<=busy<=target+20 or not r.get('schbench_percentiles_parsed') or not meta['config'].get('schbench_calibration',{}).get('target_met'):issues.append('Schbench quality: '+str(key))
    for w in required:
        for i in range(1,n+1):
            rr=[index.get((g,w,i)) for g in gs]
            if any(r is None for r in rr):issues.append(f'Missing measurement: {w} round {i}');continue
            if w in ('periodic','random','race-to-idle') and (len({(r.get('hash_operations'),r.get('schedule_sha256')) for r in rr})!=1 or not all(r.get('schedule_sha256') for r in rr)):issues.append(f'Work mismatch: {w} round {i}')
    sch=[w for w in required if w.startswith('schbench-') and w!='schbench-0']; partial=[w for w in required if w.startswith('partial-')]
    # Equal weighting of workload families; each tuple is (workload, metric, direction).
    groups=[[[('idle','ts_PkgWatt',-1)]], [[(w,'Pkg_J_per_million_hashes',-1) for w in ('periodic','random','race-to-idle')],[(w,'ts_PkgWatt',-1) for w in CY]], [[(w,k,-1) for w in CY for k in ('cyclic_p99_us','cyclic_p99.9_us')],[('schbench-0',k,-1) for k in ('schbench_wakeup_p99_us','schbench_wakeup_p99.9_us')]], [[(w,k,-1) for w in sch for k in ('schbench_wakeup_p99_us','schbench_wakeup_p99.9_us')],[(w,k,-1) for w in sch for k in ('schbench_request_p99_us','schbench_request_p99.9_us')],[(w,'schbench_average_rps',1) for w in sch]], [[('hackbench','hackbench_s',-1)],[(w,'hashes_per_s',1) for w in partial],[(w,'hashes_per_s',1) for w in sch]]]
    for group in groups:
        for family in group:
            for w,k,d in family:
                for g in gs:
                    vals=[index.get((g,w,i),{}).get(k) for i in range(1,n+1)]
                    if any(not isinstance(v,(int,float)) or not math.isfinite(v) or v<0 or (v==0 and not k.endswith('_us')) for v in vals):issues.append(f'Missing/invalid {g} {w} {k}')
                    else:data[g,w,k]=vals
    if issues:return emit(['Inconclusive — complete comparable data required.']+sorted(set(issues))+sorted(set(notes)))
    def points(vals,k,d):
        b=(max if d==1 else min)(vals.values());tol=max(.05*b,10) if k.endswith('_us') else max(.02*b,.02 if k=='ts_PkgWatt' else 0)
        return {g:100 if d*(b-v)<=tol else (100*v/(b-tol) if d==1 else 100*(b+tol)/v) for g,v in vals.items()}
    def score(round_idx=None):
        out={g:[] for g in gs}
        for group in groups:
            fams={g:[] for g in gs}
            for family in filter(None,group):
                pp={g:[] for g in gs}
                for w,k,d in family:
                    vals={g:st.median(data[g,w,k]) if round_idx is None else data[g,w,k][round_idx] for g in gs};p=points(vals,k,d)
                    if k=='schbench_average_rps':
                        bg={g:st.median(data[g,w,'hashes_per_s']) if round_idx is None else data[g,w,'hashes_per_s'][round_idx] for g in gs}
                        # Cap request credit by background throughput score.
                        bp=points(bg,'hashes_per_s',1);p={g:min(p[g],bp[g]) for g in gs}
                    for g in gs:pp[g].append(p[g])
                for g in gs:fams[g].append(st.mean(pp[g]))
            for g in gs:out[g].append(st.mean(fams[g]))
        return out
    scores=score(); rounds=[score(i) for i in range(n)]
    lines+=['','Category scores (0–100):','Governor | '+' | '.join(NAMES)]+[g+' | '+' | '.join(f'{x:.2f}' for x in scores[g]) for g in gs]
    for name,weights in PROFILES.items():
        total=lambda x:sum(a*b for a,b in zip(x,weights))/100
        s={g:total(scores[g]) for g in gs}; order=sorted(gs,key=lambda g:-s[g]);best=order[0]
        alternatives=[g for g in order if s[best]-s[g]<=2 or any(total(r[best])-total(r[g])<=2 for r in rounds)]
        lines+=['',name+': '+', '.join(f'{g} {s[g]:.2f}' for g in order)]
        if n<3:lines.append('Preliminary only: fewer than three repetitions.')
        if len(alternatives)>1:lines.append('Comparable or uncertain alternatives: '+', '.join(alternatives)+'. Keep current governor if among these.')
        else:lines.append(('Preliminary leader: ' if n<3 else 'Recommended under tested conditions: ')+best)
        lines.append('Round scores: '+'; '.join(g+' '+', '.join(f'{total(r[g]):.2f}' for r in rounds) for g in order))
    lines+=describe(gs,data,groups,n,battery_context(sources))
    return emit(['','Heuristic scores, not statistical confidence. Equal weight per metric family within categories.','Request score capped by background throughput score; C-state counters diagnostic only.']+sorted(set(notes)))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory');p.add_argument('--extension');p.add_argument('--output');a=p.parse_args();print(evaluate(a.directory,a.extension,a.output).read_text())
