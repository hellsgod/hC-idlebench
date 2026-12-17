# SPDX-License-Identifier: GPL-3.0-only
"""Experimental workloads. CPU worker counts refer to allowed logical CPUs."""
import hashlib, json, multiprocessing as mp, os, sys, time, math, subprocess, re, statistics
PAYLOAD=b'x'*4096
WORK=['partial-25','partial-50','partial-75','schbench-0','schbench-50','schbench-75','race-to-idle']
def count(n):
    for _ in range(n): hashlib.sha256(PAYLOAD).digest()
def calibrate():
    start=time.monotonic(); n=0
    while time.monotonic()-start<1: count(1000); n+=1000
    rate=n/(time.monotonic()-start)
    return [max(1,round(rate*t)) for t in (.01,.05,.1,.5,1)]
def worker(start,end,q,stop=None):
    time.sleep(max(0,start-time.monotonic())); n=0
    while time.monotonic()<end and (stop is None or not stop.is_set()):
        count(100); n+=100
    q.put(n)
def parse_schbench(log):
    out={}; group=None
    for line in log.splitlines():
        for heading,key in [('Wakeup Latencies','wakeup'),('Request Latencies','request'),('RPS percentiles','rps')]:
            if line.strip().startswith(heading): group=key; break
        else:
            m=re.match(r'^\s*\*?\s*(\d+(?:\.\d+)?)th:\s*(\d+(?:\.\d+)?)',line)
            if m and group:
                q=format(float(m[1]),'g'); out[f'schbench_{group}_p{q}'+('_us' if group!='rps' else '')]=float(m[2])
            m=re.search(r'min=(\d+), max=(\d+)',line)
            if m and group: out[f'schbench_{group}_max'+('_us' if group!='rps' else '')]=int(m[2])
            m=re.search(r'average rps:\s*([\d.]+)',line,re.I)
            if m: out['schbench_average_rps']=float(m[1])
    out['schbench_percentiles_parsed']=int(all(f'schbench_{g}_p99_us' in out for g in ('wakeup','request')))
    return out

def calibrate_schbench(fixed_threads=None):
    # Measure actual system busy time, not the requested worker count.
    def cpu():
        v=list(map(int,open('/proc/stat').readline().split()[1:9])); return sum(v),v[3]+v[4]
    cpus=len(os.sched_getaffinity(0)); trials=[]
    # -m/-t are supported by the existing benchmark. Limit concurrency first.
    candidates = [fixed_threads] if fixed_threads else sorted({1,max(1,cpus//16),max(1,cpus//8),max(1,cpus//4)})
    for threads in candidates:
        for messages in (1,):
            args=['-m',str(messages),'-t',str(threads)]
            a,b=cpu(); subprocess.run(['schbench',*args,'-r','5'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True,timeout=20); c,d=cpu()
            busy=100*(1-(d-b)/(c-a)); trials.append(dict(args=args,busy_pct=busy))
    best=min(trials,key=lambda t:abs(t['busy_pct']-15))
    return dict(args=best['args'],busy_pct=best['busy_pct'],trials=trials,target_met=10<=best['busy_pct']<=20)

def run(kind,duration,cal,sch=None):
    cpus=len(os.sched_getaffinity(0)); start=time.monotonic()+.3; end=start+duration
    if kind=='race-to-idle':
        gaps=(.1,.5,1,2,5); targets=(.01,.05,.1,.5,1); schedule=[]; offset=0; i=0
        while offset+targets[i%5]+gaps[i%5]<=duration:
            j=i%5; schedule.append((offset,cal[j]));offset+=targets[j]+gaps[j];i+=1
        times=[]; delays=[]; n=0; groups=[[] for _ in targets]
        for idx,(offset,ops) in enumerate(schedule):
            deadline=start+offset;time.sleep(max(0,deadline-time.monotonic())); t=time.monotonic();delays.append(t-deadline);count(ops);times.append(time.monotonic()-t);n+=ops; groups[idx%5].append(times[-1]*1000)
        time.sleep(max(0,end-time.monotonic()))
        return dict(**{f"race_{int(targets[i]*1000)}ms_{k}":v for i,vals in enumerate(groups) if vals for k,v in (("count",len(vals)),("median_ms",statistics.median(vals)),("max_ms",max(vals)))},hash_operations=n,bursts=len(times),late_bursts=sum(x>.001 for x in delays),max_lateness_s=max(delays,default=0),race_median_ms=statistics.median(times)*1000 if times else 0,race_total_work_s=sum(times),race_max_ms=max(times,default=0)*1000,schedule_sha256=hashlib.sha256(json.dumps(schedule).encode()).hexdigest())
    pct=int(kind.split('-')[1]); is_sch=kind.startswith('schbench'); workers=max(1,round(cpus*pct/100)) if pct else 0
    q=mp.Queue(); stop=mp.Event(); ps=[mp.Process(target=worker,args=(start,end+(.0 if not is_sch else 10),q,stop)) for _ in range(workers)]
    started=[]
    try:
        for p in ps:p.start();started.append(p)
        if is_sch:
            time.sleep(max(0,start-time.monotonic())); t=time.monotonic()
            result=subprocess.run(['schbench',*sch['args'],'-r',str(int(duration))],capture_output=True,text=True,check=False,timeout=duration+15)
            elapsed=time.monotonic()-t; print(result.stdout,flush=True); print(result.stderr,file=sys.stderr,flush=True); result.check_returncode()
        else:
            time.sleep(max(0,end-time.monotonic()));elapsed=duration
    finally:
        stop.set()
        for p in started:
            p.join(5)
            if p.is_alive():p.terminate();p.join(2)
            if p.is_alive():p.kill();p.join()
    if any(p.exitcode!=0 for p in ps):raise RuntimeError('Background worker failed')
    n=sum(q.get(timeout=2) for p in ps); out=dict(worker_count=workers,hash_operations=n,hashes_per_s=n/elapsed,worker_elapsed_s=elapsed)
    if is_sch:
        out.update(parse_schbench(result.stdout+'\n'+result.stderr))
    return out
if __name__=='__main__':
    try: print(json.dumps(run(sys.argv[1],float(sys.argv[2]),json.loads(sys.argv[3]),json.loads(sys.argv[4]) if len(sys.argv)>4 else None)))
    except subprocess.TimeoutExpired as e:
        for stream,value in ((sys.stdout,e.stdout),(sys.stderr,e.stderr)):
            if value: print(value.decode(errors='replace') if isinstance(value,bytes) else value,file=stream,flush=True)
        raise
