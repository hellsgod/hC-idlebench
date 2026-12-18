# SPDX-License-Identifier: GPL-3.0-only
"""Desktop session protocol and validation. The GUI runs as the desktop user."""
import contextlib
import json
import os
from pathlib import Path
import random
import re
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile

import desktop
import everyday as daily
import multitasking as multi

WORK = 'desktop-light'
BROWSER_WORKS = [daily.WORK,multi.WORK]
WORKS = [WORK,*BROWSER_WORKS]
APPS = ('dolphin','kate','konsole')
TOOLS = (*APPS,'ydotool')
BACKENDS = ('auto','socket','cli')
HELPER = Path(__file__).with_name('light_helper.py').resolve()
VERSION = 2
RELAY = str(HELPER.with_name('light_relay.py'))
METRICS = {'light_'+a+'_launch_ms' for a in APPS} | {
    'light_focus_ms','light_controller_cpu_ms','light_duration_s','light_idle_s',
    'light_scrolls','light_moves','light_corrections','light_actions','light_switches','light_irq_s','light_prewake_delta',
    'light_active_J','light_pause_J','light_active_W','light_pause_W','light_active_s',
    'light_focus_dolphin_ms','light_focus_kate_ms'}


METRICS.update('light_psys_'+phase+'_'+unit for phase in ('active','pause') for unit in ('W','J'))
SWITCHES=tuple(f'light_switch_{i}_ms' for i in range(1,9))


def source_label(sources):
    return ', '.join(f'{k}={v}' for k,v in sorted(sources.items())) or 'unavailable'


def preflight():
    import light_relay
    sources=light_relay.sources(light_relay.counters())
    print('Desktop phase meters:',source_label(sources),flush=True)
    if not any(k.startswith('package-') for k in sources):
        print('WARNING: No readable package phase meter. Overall turbostat readings may still be available.',flush=True)
    if 'psys' not in sources:
        print('Optional PSys phase readings unavailable.',flush=True)
    return sources


def plan(round_no, check=False):
    # Permute the same waiting times. Never use governor or retry as seed.
    pauses = [3,5,8,12,2,6]
    random.Random(1500+round_no).shuffle(pauses)
    if check:
        pauses = [.3]*6
    if not check:
        # Five active blocks separated by six reading pauses.
        steps=[]
        for i in range(5):
            steps.append(('idle',pauses[i]))
            for app in APPS[:2]:
                steps.extend([('launch' if i==0 else 'activate',app),('interact',app)])
        return steps+[('launch','konsole'),('wait_exit','konsole'),('idle',pauses[5])]
    return [('idle',pauses[0]),('launch','dolphin'),('interact','dolphin'),
            ('idle',pauses[1]),('launch','kate'),('interact','kate'),
            ('idle',pauses[2]),('activate','dolphin'),('interact','dolphin'),
            ('idle',pauses[3]),('activate','kate'),('interact','kate'),
            ('idle',pauses[4]),('launch','konsole'),('wait_exit','konsole'),
            ('idle',pauses[5])]


def parse(text,round_no,backend,check=False,browser=None,multitask=False):
    data=json.loads(text)
    expected=(daily.plan if browser else plan)(round_no,check)
    if browser and (not isinstance(data,dict) or data.get('everyday_version')!=daily.VERSION
                    or data.get('browser')!=browser or browser not in daily.BROWSERS):
        raise ValueError('Desktop Everyday version or browser mismatch')
    if (not isinstance(data,dict) or data.get('version')!=VERSION or backend not in BACKENDS[1:]
            or data.get('backend')!=backend or data.get('round')!=round_no
            or not isinstance(data.get('events'),list) or len(data['events'])!=len(expected)):
        raise ValueError('Desktop session protocol or workload mismatch')
    def value(obj,key):
        v=obj.get(key)
        if type(v) not in (float,int) or not 0<=v<1e9:
            raise ValueError('Invalid desktop session '+key)
        return v
    row={'light_actions':len(expected),'light_controller_cpu_ms':value(data,'cpu_ms'),
         'light_duration_s':value(data,'elapsed_ms')/1000,'light_idle_s':0,
         'light_scrolls':0,'light_moves':0,'light_corrections':0}
    focus=[]
    by_app={a:[] for a in (daily.TARGETS if browser else APPS[:2])}
    end=0
    for event,(action,target) in zip(data['events'],expected):
        if not isinstance(event,dict) or (event.get('action'),event.get('target'))!=(action,target):
            raise ValueError('Incomplete desktop session sequence')
        start=value(event,'start_ms')
        elapsed=value(event,'elapsed_ms')
        if start+.001<end or elapsed<=0:
            raise ValueError('Invalid desktop session timestamps')
        end=start+elapsed
        if action=='idle':
            if elapsed+1<target*1000:
                raise ValueError('Short desktop session pause')
            row['light_idle_s']+=elapsed/1000
        elif action=='launch':
            row['light_'+target+'_launch_ms']=elapsed
        elif action=='activate':
            focus.append(elapsed)
            by_app[target].append(elapsed)
        elif action=='files':
            if (event.get('files'),event.get('bytes'),event.get('matches'))!=(
                    daily.FILES,daily.FILES*daily.SIZE,daily.FILES//4 if target=='search' else 0):
                raise ValueError('Incomplete Desktop Everyday file task')
            row['everyday_'+target+'_ms']=elapsed
        elif action=='interact':
            for k,count in [('moves',4 if check else 16),('scrolls',2 if check else 8),('corrections',None)]:
                v=value(event,k)
                if type(v)!=int or (count is not None and v!=count) or (k=='corrections' and v>16):
                    raise ValueError('Incomplete desktop session input')
                row['light_'+k]+=v
    if abs(end-data['elapsed_ms'])>1000 or end>data['elapsed_ms']+.001:
        raise ValueError('Inconsistent desktop session duration')
    row['light_focus_ms']=statistics.median(focus)
    row['light_switches']=len(focus)
    for app,values in by_app.items():
        row['light_focus_'+app+'_ms']=statistics.median(values)
    row['light_active_s']=row['light_duration_s']-row['light_idle_s']
    if not check:
        row.update(zip(SWITCHES+daily.EXTRA_SWITCHES,focus))
        trace=data.get('powercap') or {}
        row.update(phase_energy(trace,row))
        if 'sources' in trace:
            row['light_sources']=source_label(trace['sources'])
    if multitask:
        if not browser:
            raise ValueError('Desktop Multitasking requires a browser')
        row.update(multi.metrics(data.get('background'),data['events'],data['elapsed_ms'],check))
    elif 'background' in data:
        raise ValueError('Unexpected background load')
    return row


def phase_energy(trace,row):
    if not trace or not trace.get('max_uj'):
        return {}
    samples=trace.get('samples',[])
    if [s[0] for s in samples]!=list('PAPAPAPAPAPE'):
        return {}
    out={}
    for prefix,pattern in [('light_',r'package-\d+'),('light_psys_','psys')]:
        limits={k:v for k,v in trace['max_uj'].items() if re.fullmatch(pattern,k)}
        if limits:
            out.update(domain_energy(prefix,limits,samples,row))
    return out


def domain_energy(prefix,limits,samples,row):
    seconds={'P':0.,'A':0.}
    joules={'P':0.,'A':0.}
    for (phase,t,a),(_,end,b) in zip(samples,samples[1:]):
        if end<=t:
            return {}
        seconds[phase]+=(end-t)/1e9
        for k,limit in limits.items():
            if type(a.get(k))!=int or type(b.get(k))!=int or type(limit)!=int or limit<=0:
                return {}
            if not (0<=a[k]<=limit and 0<=b[k]<=limit) or a[k]==b[k]:
                return {}
            joules[phase]+=((b[k]-a[k])%limit)/1e6
    if abs(seconds['P']-row['light_idle_s'])>.25 or abs(seconds['A']-row['light_active_s'])>.25:
        return {}
    return {prefix+label+'_'+unit:v for phase,label in [('P','pause'),('A','active')]
            for unit,v in [('J',joules[phase]),('W',joules[phase]/seconds[phase])]}


def diagnostics(row,before,after):
    import re
    irq,seconds=row.get('ts_IRQ'),row.get('ts_duration_s')
    if isinstance(irq,(int,float)) and isinstance(seconds,(int,float)) and seconds>0:
        row['light_irq_s']=irq/seconds
    if row.get('governor')!='nap' or row.get('nap_config_changed'):
        return
    def counter(d):
        match=re.search(r'^prewake\s+(\d+)\b',str(d.get('stats','')),re.M)
        return int(match[1]) if match else None
    a,b=counter(before),counter(after)
    if a is not None and b is not None and b>=a:
        row['light_prewake_delta']=b-a


def enrich(row,directory):
    if row.get('workload') not in WORKS:
        return
    def snapshot(which):
        try:
            d=json.loads((directory/('nap-'+which+'.json')).read_text())
            return d if isinstance(d,dict) else {}
        except (OSError,ValueError):
            return {}
    diagnostics(row,snapshot('before'),snapshot('after'))


def switch_values(row,directory):
    # Prefer compact numeric results. Older raw runs retain the original timeline.
    count=row.get('light_switches',2)
    everyday=row.get('workload') in BROWSER_WORKS
    if type(count)!=int or count not in ((12,) if everyday else (2,8)):
        return []
    values=[row.get(k) for k in (SWITCHES+daily.EXTRA_SWITCHES)[:count]]
    if None in values and directory:
        try:
            raw=json.loads((directory/'workload.txt').read_text())
            events=[e for e in raw['events'] if e['action']=='activate']
            if [e['target'] for e in events]!=(list(daily.TARGETS)*4 if everyday else ['dolphin','kate']*(count//2)):
                return []
            values=[e['elapsed_ms'] for e in events]
        except (KeyError,TypeError,ValueError,OSError):
            return []
    if all(type(v) in (int,float) and 0<v<1e9 for v in values):
        return values
    return []


def options(display,browser=None):
    opts=desktop.user_options(display)
    if browser:
        opts['env']['HC_BROWSER_LANGUAGE']=json.dumps(daily.language(os.environ))
    if os.getenv('YDOTOOL_SOCKET'):
        opts['env']['YDOTOOL_SOCKET']=os.environ['YDOTOOL_SOCKET']
    return opts


def probe(display,backend,browser=None):
    opts=options(display)
    for name in TOOLS+((browser,) if browser else ()):
        if not shutil.which(name,path=opts['env']['PATH']):
            raise ValueError('Desktop session requires '+name)
    p=subprocess.run([sys.executable,'-I',str(HELPER),'probe',backend],**opts,
                     timeout=30,capture_output=True,text=True)
    actual=p.stdout.strip()
    if p.returncode or actual not in BACKENDS[1:] or backend not in ('auto',actual):
        raise ValueError('Desktop session preflight failed. Check Plasma, python-gobject and ydotoold. '+p.stderr[-600:])
    return actual


@contextlib.contextmanager
def ready(display,backend,round_no,directory,check=False,browser=None,toolkit=daily.DEFAULT_TOOLKIT,multitask=False):
    with contextlib.ExitStack() as stack:
        parent,child=socket.socketpair()
        stack.enter_context(parent)
        stack.enter_context(child)
        log=stack.enter_context((directory/'desktop.log').open('w'))
        args=[sys.executable,'-I',str(HELPER),'check' if check else 'run',backend,str(round_no)]
        if browser:
            args.extend([browser,toolkit])
        if multitask:
            args.append(multi.WORK)
        proc=subprocess.Popen(args,stdin=child,stdout=log,stderr=log,**options(display,browser))
        child.close()
        try:
            parent.settimeout(45)
            if parent.recv(1)!=b'R':
                raise ValueError('Desktop session setup failed. See desktop.log')
            yield parent
        except (KeyboardInterrupt,SystemExit):
            if proc.poll() is None:
                proc.terminate()
            raise
        except TimeoutError as exc:
            raise ValueError('Desktop session startup timeout') from exc
        finally:
            parent.close()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:
                    proc.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
        if proc.returncode:
            raise ValueError('Desktop session helper failed. See desktop.log')


def browser_check(display,browser,toolkit=daily.DEFAULT_TOOLKIT):
    opts=options(display,browser)
    print(daily.context_label(toolkit,os.environ),flush=True)
    print(f"{browser} · {opts['env']['WAYLAND_DISPLAY']} · temporary profile · no input or governor changes",flush=True)
    result=subprocess.run([sys.executable,'-I',str(HELPER),'browser-check',browser,toolkit],**opts)
    if result.returncode:
        raise ValueError(f'{browser} check failed. See the startup messages above.')


def smoke(display,backend,browser=None,toolkit=daily.DEFAULT_TOOLKIT,multitask=False):
    if browser:
        print(daily.context_label(toolkit,os.environ),flush=True)
    display=desktop.resolve_display(display)
    actual=probe(display,backend,browser)
    title=('Desktop Multitasking · ' if multitask else 'Desktop Everyday · ')+browser if browser else 'Desktop Light'
    print(f'{title} · {display} · {actual} · moving the pointer and scrolling. Leave the desktop untouched.',flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        try:
            with ready(display,actual,1,folder,True,browser,toolkit,multitask) as channel:
                raw=subprocess.check_output([sys.executable,'-I','-c',desktop.RELAY,'100'],stdin=channel)
            row=parse(raw,1,actual,True,browser,multitask)
            if multitask:
                print(f"Background · {row['multi_jobs']} verified jobs · {row['multi_mib']} MiB · {row['multi_late']} overruns")
                print(f"Targeted overlap · focus {row['multi_focus_overlap']}/3 · launches {row['multi_launch_overlap']}/4 · sync wait {row['multi_sync_ms']:.1f} ms")
                print(f"Sync · median {row['multi_sync_median_ms']:.2f} ms · p95 {row['multi_sync_p95_ms']:.2f} ms · max {row['multi_sync_max_ms']:.2f} ms · {row['multi_collisions']} collisions")
                print(f"Full focus overlap {row['multi_full_focus']}/3 · median launch coverage {row['multi_launch_pct']:.1f}%")
                if row['multi_slow_sync']:
                    print(f"WARNING: Sync wait exceeded {multi.WARN_MS} ms")
                if row['multi_missed']:
                    raise ValueError(multi.MISS)
        except (ValueError,subprocess.SubprocessError):
            if (folder/'desktop.log').exists():
                log=(folder/'desktop.log').read_text(errors='replace')
                print(log if len(log)<=16000 else log[:8000]+'\n[...]\n'+log[-8000:],file=sys.stderr)
            raise
    print(f"{title} passed · {row['light_actions']} steps · {row['light_moves']} moves · {row['light_scrolls']} wheel events · no governor changes")
