# SPDX-License-Identifier: GPL-3.0-only
"""Separate chronological desktop diagnostics. No input to governor scoring."""
import csv
import focus_gc
import desktop_session
import focus_distribution as dist
import json
import math
from statistics import median

import desktop as focus
from repeatability import table


def valid(x):
    return type(x) in (int,float) and math.isfinite(x) and x>0


def change(a,b):
    return 100*(b/a-1) if valid(a) and valid(b) else None


def order(governors, n):
    i = n-1
    seq = governors[i%len(governors):]+governors[:i%len(governors)]
    return seq[::-1] if (i//len(governors))%2 else seq


def get_quarters(root,manifest,g,w,n,row):
    if focus.QUARTERS.issubset(row) or manifest.get('public_export'):
        return row
    if not g.isalnum():
        return {}
    try:
        data=json.loads((root/f'r{n:02d}-{g}-{w}'/'workload.txt').read_text())
        for a in focus.APPS:
            vals=data[a]
            if (not isinstance(vals,list) or len(vals)<4 or len(vals)!=row.get('focus_pairs')
                    or not all(map(valid,vals)) or median(vals)!=row.get(a+'_focus_median_ms')):
                return {}
        return focus.quarters(data)
    except (OSError,ValueError,KeyError,TypeError):
        return {}


def collect(roots, runs):
    records=[]
    for run,(root,(manifest,rows,*_)) in enumerate(zip(roots,runs),1):
        cache={}
        cfg=manifest['config']
        gs=manifest['governors']
        for n in range(1,cfg['rounds']+1):
            seq=order(gs,n)
            for g in seq:
                for work in cfg['workloads']:
                    r=rows.get((g,work,n))
                    if not r or work not in focus.WORK:
                        continue
                    q=get_quarters(root,manifest,g,work,n,r)
                    record=dict(run=run,mode=cfg.get('focus_mode','legacy'),workload=work,
                                round=n,position=r.get('governor_position',seq.index(g)+1),governor=g)
                    for a in focus.APPS:
                        first,last=q.get(a+'_q1_ms'),q.get(a+'_q4_ms')
                        record.update({a+'_median_ms':r.get(a+'_focus_median_ms'),
                                       a+'_q1_ms':first,a+'_q4_ms':last,a+'_drift_pct':change(first,last)})
                    record.update({k:r.get(k) for k in sorted(focus.TIMING|focus.PROCESS)})
                    record['interval']=cfg.get('focus_interval','fixed')
                    record['gc_mode']=cfg.get('focus_gc')
                    record['distribution']=dist.collect(root,manifest,record,r)
                    desktop_session.attach(root,manifest,r,record,cache)
                    records.append(record)
    return records


def summarise(records):
    trends,positions=[],[]
    for run,w in sorted({(r['run'],r['workload']) for r in records}):
        subset=[r for r in records if (r['run'],r['workload'])==(run,w)]
        rounds=sorted({r['round'] for r in subset})
        gs=sorted({r['governor'] for r in subset})
        for app in focus.APPS:
            key=app+'_median_ms'
            for g in gs:
                values=[r[key] for r in subset if r['governor']==g]
                if len(values)>1:
                    trends.append([run,w,app.title(),g.upper(),' / '.join(map(fmt,values)),fmt(change(values[0],values[-1]))])
            counts=[0]*len(gs)
            ties=0
            for n in rounds:
                rr=sorted((r for r in subset if r['round']==n),key=lambda r:r['position'])
                if [r['position'] for r in rr]!=list(range(1,len(gs)+1)) or not all(valid(r[key]) for r in rr):
                    continue
                vals=[r[key] for r in rr]
                if vals.count(min(vals))>1:
                    ties+=1
                else:
                    counts[vals.index(min(vals))]+=1
            total=sum(counts)+ties
            if total>=3 and len(gs)>1:
                positions.append([run,w,app.title(),total,' / '.join(map(str,counts)),ties,
                                  'Review' if total in counts else '—'])
    return trends,positions


def fmt(x):
    return f'{x:.3f}' if type(x) in (int,float) and math.isfinite(x) else '—'


def panel(records):
    if not records:
        return ''
    trends,positions=summarise(records)
    out=['<h3>Desktop timing and order</h3>',
         '<p>Timing mode · '+('Persistent' if records[0]['mode']=='persistent' else 'Legacy')+
         '. Compare only matching modes. Times include IPC and helper scheduling.</p>']
    out.append('<p>Pause after activation · '+{'short':'125 ms','long':'500 ms','jitter':'200–300 ms jitter'}.get(records[0].get('interval'),'250 ms fixed')+'</p>')
    out.append(desktop_session.panel(records))
    out.append(focus_gc.panel(records))
    out.append(dist.panel(records))
    if positions:
        out.append('<p>Counts show how often the first, second and subsequent governors in the schedule had the lowest focus median. Review means one position led every complete round. Small differences count. This pattern alone cannot establish a cause.</p>')
        out.append(table(['Run','Load','App','Rounds','Leads by position','Ties','Flag'],positions))
    if trends:
        out.append('<details open><summary>Across rounds · first to last available</summary>'+
                   table(['Run','Load','App','Governor','Round medians (ms)','Change %'],trends)+'</details>')
    head=['Run','Round','Position','Governor','Load']
    def prefix(r):
        return [r['run'],r['round'],r['position'],r['governor'].upper(),r['workload']]
    out.append('<details><summary>Within measurements · first and last quarter</summary>'+
               table(head+['App','First (ms)','Last (ms)','Change %'],
                     [prefix(r)+[a.title(),fmt(r[a+'_q1_ms']),fmt(r[a+'_q4_ms']),fmt(r[a+'_drift_pct'])]
                      for r in records for a in focus.APPS])+'</details>')
    if any(r['setup_ms'] is not None for r in records):
        keys=['setup_ms','load_ms','unload_ms','kate_dispatch_ms','dolphin_dispatch_ms']
        out.append('<details><summary>KWin script and dispatch timing (ms)</summary><p>Persistent setup occurs once before sampling. Legacy load includes writing the script. Dispatch runs from request to confirmation. Load, unload and dispatch are separate medians.</p>'+
                   table(head+['Setup','Load','Unload','Kate dispatch','Dolphin dispatch'],
                         [prefix(r)+[fmt(r[k]) for k in keys] for r in records])+'</details>')
        out.append('<details><summary>KWin process snapshots</summary><p>Cumulative process CPU time in seconds and resident memory in MiB around the sample loop. Missing counters are shown as gaps.</p>'+
                   table(head+['CPU before','CPU after','RSS before','RSS after'],
                         [prefix(r)+[fmt(r[f'kwin_{field}_{when}_{unit}']) for field,unit in [('cpu','s'),('rss','mib')]
                                     for when in ('before','after')] for r in records])+'</details>')
    else:
        out.append('<p>Historical data. Positions follow the scheduled rotation. Separate script and process timings were not recorded.</p>')
    return ''.join(out)


def write(records,output):
    focus_gc.write(records,output)
    if records:
        with (output/'desktop-drift.csv').open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=[k for k in records[0] if k not in ('distribution','gc','baseline')],extrasaction='ignore')
            writer.writeheader()
            writer.writerows(records)
