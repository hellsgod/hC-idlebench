# SPDX-License-Identifier: GPL-3.0-only
"""Descriptive comparisons; never modify recommendation scores."""
import json, statistics as st
from scoring import DEFAULT_METHOD, tolerance

def battery_context(sources):
    evidence=[]
    for root,meta,rows in sources:
        if isinstance(meta.get('system_battery'),bool):
            evidence.append(meta['system_battery']); continue
        seen=False; found=False
        for p in root.glob('r*/power-samples.json'):
            try: samples=json.loads(p.read_text())
            except (OSError,ValueError): continue
            for s in samples:
                seen=True
                for k,v in s.items():
                    if k.endswith('/type') and v=='Battery':
                        base=k.rsplit('/',1)[0]; scope=s.get(base+'/scope')
                        if scope!='Device' and (scope=='System' or base.rsplit('/',1)[-1].startswith('BAT')): found=True
        if seen: evidence.append(found)
    return evidence[0] if evidence and len(set(evidence))==1 else None

def describe(gs,data,groups,n,battery,method=DEFAULT_METHOD):
    lines=['','Governor characteristics','System battery: '+{True:'detected',False:'not detected',None:'unknown or conflicting evidence'}[battery]+'. Weights unchanged.']
    metrics=list(dict.fromkeys((w,k,d) for group in groups for family in group for w,k,d in family))
    for g in gs:
        buckets={x:[] for x in ('Strengths','Weaknesses','Comparable results','Uncertain results')}; energy_bad=set(); energy_good=set(); energy=[]; energy_uncertain=set()
        for w,k,d in metrics:
            a=data[g,w,k]; peers=[h for h in gs if h!=g]
            # Compare against best other median, with matched round checks.
            h=max(peers,key=lambda h:d*st.median(data[h,w,k])); b=data[h,w,k]; x,y=st.median(a),st.median(b)
            def tol(u,v):
                ref = v if method == 3 else (max if d == 1 else min)(u,v)
                return tolerance(k,ref,method)
            diff=d*(x-y); direction=1 if diff>tol(x,y) else -1 if diff < -tol(x,y) else 0
            consistent=n>=3 and direction!=0 and all(direction*d*(u-v)>tol(u,v) for u,v in zip(a,b))
            comparable=direction==0 and n>=3 and all(abs(u-v)<=tol(u,v) for u,v in zip(a,b))
            category=('Strengths' if direction>0 else 'Weaknesses') if consistent else 'Comparable results' if comparable else 'Uncertain results'
            pct=f' ({(x-y)/y:+.1%})' if y else ''
            unit='us' if k.endswith('_us') else 'W' if k=='ts_PkgWatt' else 'J/MHash' if k=='Pkg_J_per_million_hashes' else 'requests/s' if k=='schbench_average_rps' else 'hashes/s' if k=='hashes_per_s' else 's'
            msg=f'{w} / {k}: {x:.4g} vs {h} {y:.4g} {unit}{pct}'
            buckets[category].append(msg)
            if k in ('ts_PkgWatt','Pkg_J_per_million_hashes'):
                if category=='Uncertain results': energy_uncertain.add(w)
                if consistent and direction<0: energy_bad.add(w); energy.append(msg)
                if consistent and direction>0: energy_good.add(w); energy.append(msg)
        lines+=['',g.upper()]
        for label,items in buckets.items():
            lines.append(f'{label}: '+(str(len(items))+' metric comparisons' if items else 'none established'))
            if label!='Comparable results': lines.extend('  - '+s for s in items)
        lines.append('Energy impact: '+('Repeated higher consumption' if len(energy_bad)>=2 else 'Higher consumption in a specific workload' if energy_bad else 'No repeat-confirmed higher consumption against the best other median')+('; lower consumption in '+str(len(energy_good))+' workload(s)' if energy_good else '')+'.')
        lines.extend('  - '+s for s in energy)
        if energy_uncertain: lines.append('Energy differences uncertain in: '+', '.join(sorted(energy_uncertain))+'.')
        if energy_bad and buckets['Strengths']: lines.append('Trade-off: measured advantages coexist with higher energy consumption; choose according to your priorities.')
        if energy_bad and battery is True: lines.append('Battery context: higher CPU package consumption may reduce battery runtime; actual runtime was not measured.')
    return lines+['','Comparisons use the best other median for each metric and require all matched rounds beyond tolerance for a confirmed difference. Not a significance test. Uncertain includes preliminary results and variable rounds. CPU package energy is not whole-system energy.']
