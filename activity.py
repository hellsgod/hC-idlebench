# SPDX-License-Identifier: GPL-3.0-only
"""Diagnostic-only /proc sampling outside benchmark measurement windows."""
import os,time,pathlib,statistics
P=pathlib.Path

def snapshot():
    cpu=list(map(int,(P('/proc/stat').read_text().splitlines()[0]).split()[1:9]))
    procs={}
    for p in P('/proc').glob('[0-9]*/stat'):
        try:
            s=p.read_text(); i=s.rindex(')'); f=s[i+2:].split()
            procs[(int(p.parent.name),int(f[19]))]=(s[s.index('(')+1:i],int(f[11])+int(f[12]))
        except (OSError,ValueError,IndexError): pass
    return cpu,procs

def sample(seconds=1):
    a,p=snapshot(); start=time.monotonic(); time.sleep(seconds); b,q=snapshot(); elapsed=time.monotonic()-start
    total=sum(b)-sum(a); idle=b[3]+b[4]-a[3]-a[4]
    top=[dict(pid=k[0],comm=v[0],cpu_pct=100*(v[1]-p[k][1])/os.sysconf('SC_CLK_TCK')/elapsed) for k,v in q.items() if k in p and v[1]>p[k][1]]
    mem=next((int(x.split()[1]) for x in P('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')),None)
    return dict(interval_s=elapsed,busy_pct=100*(total-idle)/total if total>0 else None,process_count=len(q),load_average=os.getloadavg(),mem_available_kib=mem,top_processes=sorted(top,key=lambda x:x['cpu_pct'],reverse=True)[:15])

def report(root,rows):
    lines=['Background activity diagnostics (not scored).','Process CPU percentages use one logical CPU = 100%. Short-lived processes may be missed.']
    for g in sorted({r['governor'] for r in rows}):
        idle=sorted((r for r in rows if r['governor']==g and r['workload']=='idle' and 'ts_Busy%' in r),key=lambda r:r['round'])
        vals=[r['ts_Busy%'] for r in idle]; lines.append(f'{g}: idle Busy% by round: {vals}')
        if len(vals)>=3 and statistics.median(vals)>=1: lines.append(f'WARNING: {g}: sustained idle CPU activity (median >= 1%); inspect process samples.')
        if len(vals)>=3 and vals[-1]-vals[0]>=0.3 and vals[-1]>=2*max(vals[0],0.01) and all(b>=a-0.05 for a,b in zip(vals,vals[1:])): lines.append(f'WARNING: {g}: rising idle background activity; inspect process samples.')
    for p in sorted(root.glob('r*/attempt-*/failure.json')): lines.append(f'Failed attempt: {p.relative_to(root)}')
    (root/'diagnostics.txt').write_text('\n'.join(lines)+'\n')


def preflight():
    samples=[sample(5) for _ in range(6)]
    busy=[s['busy_pct'] for s in samples if s['busy_pct'] is not None]
    warnings=[]
    if len(busy)!=6: warnings.append('Preflight CPU sampling incomplete')
    if busy and statistics.median(busy)>=1: warnings.append('Sustained system CPU activity (median >= 1%)')
    counts={}
    for s in samples:
        for p in s['top_processes']:
            if p['cpu_pct']>=5:
                key=(p['pid'],p['comm']);counts[key]=counts.get(key,0)+1
    for (pid,comm),n in counts.items():
        if n>=4: warnings.append(f'Sustained process activity: {comm} (PID {pid})')
    return dict(samples=samples,warnings=warnings)
