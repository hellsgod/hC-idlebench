# SPDX-License-Identifier: GPL-3.0-only
"""Correlate Python cyclic GC with focus confirmations in the same helper."""
import csv
from repeatability import table


def analyse(trace,data,mode):
    if not isinstance(trace,dict) or trace.get('gc_mode')!=mode:
        raise ValueError('Missing or mismatched Python GC trace')
    if mode=='normal' and 'gc_events' not in trace:
        return None
    events=trace.get('gc_events')
    starts=trace.get('start_ns')
    if (mode not in ('disabled','trace') or not isinstance(events,list)
            or not isinstance(starts,list) or len(starts)!=2*len(data['kate'])
            or not starts or starts[0]!=0):
        raise ValueError('Invalid Python GC trace')
    last=None
    for event in events:
        if (not isinstance(event,list) or len(event)!=3
                or any(type(t)!=int or abs(t)>=2**63 for t in event)
                or event[0]>event[1] or event[2] not in (0,1,2)
                or (last is not None and event[0]<last)):
            raise ValueError('Invalid Python GC event')
        last=event[1]
    result=dict(events=len(events),slow=0,fast=0,hits=[],total_ns=0,slow_ns=0)
    cursor=0
    end=0
    for i,start in enumerate(starts):
        if type(start)!=int or not end<=start<2**63:
            raise ValueError('Invalid activation order')
        app=('kate','dolphin')[i%2]
        ms=data[app][i//2]
        end=start+round(ms*1e6)
        result['slow' if ms>6 else 'fast']+=1
        while cursor<len(events) and events[cursor][1]<=start:
            cursor+=1
        j=cursor
        overlap=0
        while j<len(events) and events[j][0]<end:
            a,b,_=events[j]
            overlap+=min(b,end)-max(a,start)
            j+=1
        if overlap:
            result['hits'].append(dict(position=i+1,app=app,latency_ms=ms,overlap_ns=overlap))
            result['total_ns']+=overlap
            if ms>6:
                result['slow_ns']+=overlap
    return result


def groups(records):
    for run,work in sorted({(r['run'],r['workload']) for r in records}):
        yield run,work,[r for r in records if (r['run'],r['workload'])==(run,work)]


def summary(group):
    traced=[r['gc'] for r in group if r.get('gc')]
    hits=[hit for t in traced for hit in t['hits']]
    slow=sum(h['latency_ms']>6 for h in hits)
    def total(key):
        return sum(t[key] for t in traced)
    return [f'{len(traced)}/{len(group)}',total('events'),
            f"{slow}/{total('slow')}",f"{len(hits)-slow}/{total('fast')}",
            f"{total('slow_ns')/1e6:.3f}",f"{total('total_ns')/1e6:.3f}"]


def panel(records):
    if not any(r.get('gc_mode') for r in records):
        return ''
    out=['<h3>Python garbage collection</h3>',
         '<p>Only the desktop helper is observed. Counts show switches overlapping a collection divided by all switches in each latency group. '
         'Time is clipped to the measured activation window. An overlap alone cannot establish causality. KWin and Qt internals are outside this trace.</p>']
    for run,work,group in groups(records):
        mode=group[0]['gc_mode']
        label={'trace':'Automatic GC with tracing','disabled':'Automatic GC disabled during sampling','normal':'Normal GC without tracing'}.get(mode,'Unrecorded')
        out.append(f'<h4>Run {run} · {work} · {label}</h4>')
        if not any(r.get('gc') for r in group):
            out.append('<p>No GC trace available.</p>')
            continue
        rows=[['All',*summary(group)]]
        for g in sorted({r['governor'] for r in group}):
            subset=[r for r in group if r['governor']==g]
            if any(r.get('gc') for r in subset):
                rows.append([g.upper(),*summary(subset)])
        out.append(table(['Governor','Blocks traced','Collections','Hits >6 ms','Hits ≤6 ms',
                          'Overlap >6 ms group (ms)','All overlap (ms)'],rows))
        hits=[[r['round'],r['governor'].upper(),h['position'],h['app'].title(),
               f"{h['latency_ms']:.3f}",f"{h['overlap_ns']/1e6:.6f}"]
              for r in group if r.get('gc') for h in r['gc']['hits']]
        if hits:
            out.append('<details><summary>Overlapping activations</summary>'+
                       table(['Round','Governor','Position','App','Latency (ms)','Overlap (ms)'],hits)+'</details>')
    return ''.join(out)


def write(records,output):
    if any(r.get('gc') for r in records):
        with (output/'desktop-gc.csv').open('w',newline='') as f:
            writer=csv.writer(f)
            writer.writerow(['run','workload','round','governor','gc_mode','collections',
                             'slow','slow_hits','fast','fast_hits','slow_overlap_ns','all_overlap_ns'])
            for r in records:
                gc=r.get('gc')
                if gc:
                    slow=sum(h['latency_ms']>6 for h in gc['hits'])
                    writer.writerow([r[k] for k in ('run','workload','round','governor','gc_mode')]+[
                        gc['events'],gc['slow'],slow,gc['fast'],len(gc['hits'])-slow,gc['slow_ns'],gc['total_ns']])
