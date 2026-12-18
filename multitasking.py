# SPDX-License-Identifier: GPL-3.0-only
"""A paced, unprivileged local backup simulation for Desktop Everyday."""
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
from statistics import median
import select
import subprocess
import sys
import time
import zlib

WORK='desktop-multitasking'
VERSION=3
RESERVE=b'\xff'
GUARD_MS=200
WARN_MS=20
JOBS=96
PERIODIC=80
PERIOD_MS=1200
CHECK_PERIODIC=4
CHECK_JOBS=CHECK_PERIODIC+7
MISS='Incomplete targeted overlap'
BLOCK=4*1024*1024
METRICS={'multi_jobs','multi_mib','multi_cpu_ms','multi_busy_ms','multi_late',
         'multi_focus_overlap','multi_launch_overlap','multi_pause_ms','multi_active_ms',
         'multi_periodic_jobs','multi_targeted_jobs','multi_targeted_ms','multi_periodic_ms',
         'multi_sync_ms','multi_missed'}


DIAGNOSTICS={'multi_sync_median_ms','multi_sync_p95_ms','multi_sync_max_ms',
             'multi_collisions','multi_slow_sync','multi_full_focus','multi_launch_pct',
             'multi_focus_pct','multi_focus_filtered_ms','multi_slow_focus'}
METRICS.update(DIAGNOSTICS)


def config():
    return dict(version=VERSION,jobs=JOBS,bytes_per_job=BLOCK,period_ms=PERIOD_MS,
                periodic=PERIODIC,focus=12,launch=4,
                zlib=zlib.ZLIB_RUNTIME_VERSION,level=1)


def worker(root,count):
    if os.geteuid()==0:
        raise SystemExit('Run the background worker as the desktop user')
    payload=b''.join(p.read_bytes() for p in sorted((root/'notes').glob('*.txt')))
    if len(payload)!=BLOCK:
        raise ValueError('Invalid background dataset')
    print('ready',flush=True)
    line=sys.stdin.buffer.raw.readline(32)
    if not line:
        return
    origin=int(line)
    spans=[]
    targets=[]
    periodic=0
    slots=CHECK_PERIODIC if count==CHECK_JOBS else PERIODIC
    cpu=time.process_time_ns()
    reserved=False
    while len(spans)<count:
        deadline=origin+periodic*PERIOD_MS*10**6
        timeout=max(0,(deadline-time.monotonic_ns())/1e9) if periodic<slots and not reserved else None
        pending=select.select([sys.stdin],[],[],timeout)[0]
        if pending:
            request=os.read(0,1)
            if not request:
                return
            # A reservation is sent during an existing pause or scroll.
            # Keep the original deadlines so deferred jobs retain their slots.
            if request==RESERVE:
                reserved=True
                continue
            reserved=False
            if len(targets)>=count-slots:
                raise ValueError('Too many targeted requests')
        else:
            periodic+=1
        start_ns=time.monotonic_ns()
        # Use the same two input chunks for every job. Acknowledge actual
        # compression progress, not just receipt of the foreground request.
        encoder=zlib.compressobj(1)
        view=memoryview(payload)
        first=encoder.compress(view[:65536])
        if pending:
            targets.append([len(spans),request[0],(time.monotonic_ns()-origin)/1e6])
            os.write(1,request)
        packed=first+encoder.compress(view[65536:])+encoder.flush()
        if zlib.decompress(packed)!=payload:
            raise ValueError('Background verification failed')
        end=time.monotonic_ns()
        spans.append([(start_ns-origin)/1e6,(end-origin)/1e6])
    print(json.dumps(dict(version=VERSION,spans_ms=spans,targets=targets,
                          cpu_ms=(time.process_time_ns()-cpu)/1e6,
                          bytes_verified=count*len(payload)),allow_nan=False),flush=True)


def reserve(proc):
    proc.stdin.write(RESERVE)
    proc.stdin.flush()


def trigger(proc,index):
    token=bytes([index])
    proc.stdin.write(token)
    proc.stdin.flush()
    if not select.select([proc.stdout],[],[],5)[0] or proc.stdout.read(1)!=token:
        raise RuntimeError('No matching background start confirmation')


@contextmanager
def prepared(root,check):
    """Prepare before the relay starts. Closing stdin also cancels an orphan."""
    count=CHECK_JOBS if check else JOBS
    args=[sys.executable,'-I',str(Path(__file__).resolve()),str(root),str(count)]
    with subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            if not select.select([proc.stdout],[],[],10)[0] or proc.stdout.readline(32)!=b'ready\n':
                raise RuntimeError('Background worker failed to initialise')
            yield proc
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def start(proc,origin):
    proc.stdin.write(f'{origin}\n'.encode())
    proc.stdin.flush()


def collect(proc):
    result,_=proc.communicate(timeout=4)
    if proc.returncode or not result:
        raise RuntimeError('Background compression failed')
    return json.loads(result)


def metrics(trace,events,duration,check,*,version=VERSION):
    count=CHECK_JOBS if check else JOBS
    slots=CHECK_PERIODIC if check else PERIODIC
    if (not isinstance(trace,dict) or version not in (2,VERSION) or trace.get('version')!=version or
            trace.get('bytes_verified')!=count*BLOCK or not isinstance(trace.get('spans_ms'),list)
            or len(trace['spans_ms'])!=count):
        raise ValueError('Incomplete background work')
    def number(v):
        return type(v) in (float,int) and math.isfinite(v) and 0<=v<=duration
    spans=trace['spans_ms']
    cpu=trace.get('cpu_ms')
    if not number(cpu) or not cpu:
        raise ValueError('Invalid background CPU time')
    actions=[i for i,e in enumerate(events) if e['action'] in ('launch','activate')]
    targets=trace.get('targets')
    if (not isinstance(targets,list) or len(targets)!=count-slots or
            len(actions)!=len(targets) or sum(events[i]['action']=='launch' for i in actions)!=4):
        raise ValueError('Incomplete background targets')
    targeted={}
    last=-1
    for entry,index in zip(targets,actions):
        if not isinstance(entry,list) or len(entry)!=3:
            raise ValueError('Invalid target record')
        job,event,confirmed=entry
        if (type(job)!=int or not last<job<count or type(event)!=int or event!=index
                or not number(confirmed)):
            raise ValueError('Invalid background job mapping')
        targeted[job]=(event,confirmed)
        last=job
    previous=periodic=late=0
    target_ms=sync=0
    waits=[]
    collisions=full=slow_focus=0
    focus={}
    fractions={'activate':[],'launch':[]}
    hits={'activate':0,'launch':0}
    for i,span in enumerate(spans):
        if not isinstance(span,list) or len(span)!=2 or not all(map(number,span)):
            raise ValueError('Invalid background interval')
        a,b=span
        if a<previous or b<=a:
            raise ValueError('Background schedule mismatch')
        previous=b
        if i not in targeted:
            if a<PERIOD_MS*periodic:
                raise ValueError('Periodic job started early')
            periodic+=1
            late+=int(b>PERIOD_MS*periodic)
            continue
        index,confirmed=targeted[i]
        event=events[index]
        t=event['start_ms']
        wait=event.get('sync_ms')
        before=events[index-1] if index else None
        prior=before['start_ms']+before['elapsed_ms'] if before else 0
        if (not number(wait) or t-wait<prior-.001 or t-wait>a+.001 or
                not a<=confirmed<=min(t,b)):
            raise ValueError('Invalid background start confirmation')
        waits.append(wait)
        requested=t-wait
        collisions+=any(j not in targeted and x<=requested<y
                        for j,(x,y) in enumerate(spans[:i]))
        length=event['elapsed_ms']
        if not number(length) or length<=0:
            raise ValueError('Invalid foreground duration')
        fractions[event['action']].append(max(0,min(1,(b-t)/length)))
        if event['action']=='activate':
            full+=b>=t+length
            slow_focus+=wait>WARN_MS
            bucket=focus.setdefault(event.get('target'),[])
            if wait<=WARN_MS:
                bucket.append(length)
        sync+=wait
        target_ms+=b-a
        # Only the matched job counts. A periodic job cannot rescue a miss.
        if t<b and event['elapsed_ms']>0:
            hits[event['action']]+=1
    total=sum(b-a for a,b in spans)
    pause=0
    for event in events:
        if event['action']=='idle':
            t=event['start_ms']
            end=t+event['elapsed_ms']
            pause+=sum(max(0,min(end,b)-max(t,a)) for a,b in spans)
    result=dict(multi_jobs=count,multi_mib=count*BLOCK//1048576,multi_cpu_ms=cpu,
                multi_busy_ms=total,multi_late=late,multi_pause_ms=pause,
                multi_active_ms=max(0,total-pause),multi_focus_overlap=hits['activate'],
                multi_launch_overlap=hits['launch'],multi_periodic_jobs=periodic,
                multi_targeted_jobs=len(targets),multi_sync_ms=sync,
                multi_periodic_ms=total-target_ms,multi_targeted_ms=target_ms,
                multi_missed=len(targets)-sum(hits.values()),
                multi_sync_median_ms=median(waits),
                multi_sync_p95_ms=sorted(waits)[math.ceil(.95*len(waits))-1],
                multi_sync_max_ms=max(waits),multi_collisions=collisions,
                multi_slow_sync=sum(w>WARN_MS for w in waits),multi_full_focus=full,
                multi_slow_focus=slow_focus,
                multi_focus_pct=100*median(fractions['activate']),
                multi_launch_pct=100*median(fractions['launch']))
    if len(focus)==3 and all(focus.values()):
        result['multi_focus_filtered_ms']=math.fsum(median(v) for v in focus.values())/3
    return result


def enrich_v2(row,path):
    """Recover diagnostics from an older trace without modifying saved results."""
    try:
        data=json.loads(path.read_text())
        extra=metrics(data['background'],data['events'],data['elapsed_ms'],False,version=2)
    except (KeyError,ValueError,OSError,TypeError,OverflowError,IndexError,AttributeError):
        return
    row.update({k:v for k,v in extra.items() if k in DIAGNOSTICS})


if __name__=='__main__':
    worker(Path(sys.argv[1]),int(sys.argv[2]))
