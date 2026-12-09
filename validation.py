# SPDX-License-Identifier: GPL-3.0-only
"""Validate configuration before privileged workload execution."""
import math, re, os

def validate(c, profiles, workloads, resume=False):
    if not isinstance(c,dict): raise ValueError('Configuration must be an object')
    def integer(k,lo,hi):
        v=c.get(k)
        if type(v) is not int or not lo<=v<=hi: raise ValueError(f'{k}: expected integer {lo}..{hi}')
    for k,lo,hi in [('rounds',1,100),('duration',1,86400),('idle_duration',1,86400),('cyclic_duration',1,86400),('warmup',0,3600),('rest',0,3600),('burst_hashes',1,1000000),('battery_sample_s',1,3600)]: integer(k,lo,hi)
    if 'hackbench_loops' in c: integer('hackbench_loops',1,1000000)
    if c.get('profile') not in profiles: raise ValueError('Invalid profile')
    for k in ('governors','workloads'):
        v=c.get(k)
        if not isinstance(v,list) or not v or any(not isinstance(x,str) for x in v) or len(set(v))!=len(v): raise ValueError(f'Invalid or duplicate {k}')
    if any(not re.fullmatch(r'[a-zA-Z0-9_-]+',g) for g in c['governors']): raise ValueError('Invalid governor name')
    if any(w not in workloads for w in c['workloads']): raise ValueError('Invalid workload')
    if type(c.get('inhibit')) is not bool: raise ValueError('inhibit must be boolean')
    if not isinstance(c.get('video',''),str) or not isinstance(c.get('wayland_display',''),str): raise ValueError('Invalid GUI settings')
    cmd=c.get('desktop_command',[])
    if not isinstance(cmd,list) or any(not isinstance(x,str) or '\0' in x for x in cmd): raise ValueError('Invalid desktop_command')
    if resume and any(w.startswith('schbench-') for w in c['workloads']):
        s=c.get('schbench_calibration'); a=s.get('args') if isinstance(s,dict) else None
        if not isinstance(a,list) or len(a)!=4 or a[0]!='-m' or a[1]!='1' or a[2]!='-t' or not isinstance(a[3],str) or not re.fullmatch(r'[1-9][0-9]{0,5}',a[3]) or int(a[3])>max(1,len(os.sched_getaffinity(0))//4): raise ValueError('Invalid saved schbench arguments')
        if type(s.get('target_met')) is not bool or type(s.get('busy_pct')) not in (int,float) or not math.isfinite(s['busy_pct']) or not 0<=s['busy_pct']<=100: raise ValueError('Invalid saved schbench calibration')
    if resume and 'race-to-idle' in c['workloads']:
        a=c.get('race_calibration')
        if not isinstance(a,list) or len(a)!=5 or any(type(x) is not int or not 1<=x<=100000000 for x in a): raise ValueError('Invalid saved race calibration')
