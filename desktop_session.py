# SPDX-License-Identifier: GPL-3.0-only
"""Describe desktop context and flag large within-run changes."""
import json
import math
import re
from repeatability import table


def number(x):
    return type(x) in (int,float) and 0<=x<1e14


def cpu_ms(row):
    before,after,n=(row.get(k) for k in ('kwin_cpu_before_s','kwin_cpu_after_s','focus_pairs'))
    if all(map(number,(before,after,n))) and n and after>=before:
        return (after-before)*500/n


def context(row):
    pointer=row.get('pointer')
    result=dict(pointer=pointer if pointer in ('inside','outside','unknown') else 'unknown',
                kwin_ms_per_switch=cpu_ms(row))
    for k in ('uptime_s','kwin_age_s'):
        result[k]=row.get(k) if number(row.get(k)) else None
    return result


def read_baseline(root,sid):
    try:
        row=json.loads((root/f'desktop-session-{sid}'/'baseline.json').read_text())
        if not isinstance(row,dict) or row.get('focus_pairs')!=16:
            return
        out=context(row)
        for k in ('governor','kwin','plasma'):
            value=row.get(k)
            if isinstance(value,str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,48}',value):
                out[k]=value
        for app in ('kate','dolphin'):
            value=row.get(app+'_focus_median_ms')
            if not number(value):
                return
            out[app]=value
        return out
    except (OSError,ValueError):
        return


def attach(root,manifest,row,record,cache):
    if manifest.get('public_export'):
        return
    record.update(context(row))
    record['pointer_scope']='both' if manifest.get('version') in ('1.4.0-rc6','1.4.0-rc7') else 'dolphin'
    sid=row.get('desktop_session')
    record['desktop_session']=None
    if type(sid)==int and 0<sid<10**9:
        record['desktop_session']=sid
        if sid not in cache:
            cache[sid]=read_baseline(root,sid)
            record['baseline']=cache[sid]


def flags(records):
    groups={}
    for r in records:
        key=(r['run'],r['workload'],r['governor'])
        groups.setdefault(key,[]).append(r)
    for key,group in groups.items():
        ordered=sorted(group,key=lambda r:r['round'])
        first,last=ordered[0],ordered[-1]
        if len(ordered)<2:
            continue
        for field,label in [('kate_median_ms','Kate'),('dolphin_median_ms','Dolphin'),
                            ('kwin_ms_per_switch','KWin CPU')]:
            a,b=first.get(field),last.get(field)
            if number(a) and number(b) and a and abs(b-a)>=.2*a-1e-12:
                yield [*key,label,f"R{first['round']} → R{last['round']}",f'{a:.3f}',f'{b:.3f}',f'{100*(b/a-1):+.1f}%']


def fmt(x):
    return f'{x:.3f}' if number(x) else '—'


def hours(row,k):
    return f'{row[k]/3600:.2f}' if number(row.get(k)) else '—'


def panel(records):
    if not records:
        return ''
    out=[]
    if any(r.get('desktop_session') for r in records):
        out.append('<h3>Desktop session</h3>')
        baselines=[]
        for r in records:
            b=r.get('baseline')
            if b:
                baselines.append([r['run'],r['desktop_session'],b.get('governor','—'),b.get('plasma','—'),
                    b.get('kwin','—'),hours(b,'uptime_s'),hours(b,'kwin_age_s'),b['pointer'],
                    fmt(b['kate']),fmt(b['dolphin']),fmt(b['kwin_ms_per_switch'])])
        if baselines:
            out.append('<p>Baseline per launch · 16 pairs without workers under the original governor. '
                       'Installed versions and process ages provide context. The baseline is excluded from scoring and drift checks.</p>')
            out.append(table(['Run','Launch','Governor','Plasma','KWin','Uptime h','KWin age h','Pointer','Kate ms','Dolphin ms','KWin CPU ms/switch'],baselines))
        else:
            out.append('<p>Baseline unavailable.</p>')
        inside=sum(r.get('pointer')=='inside' for r in records)
        unknown=sum(r.get('pointer')=='unknown' for r in records)
        target='a test window (Kate or Dolphin)' if records[0].get('pointer_scope')=='both' else 'the Dolphin test window'
        out.append(f'<p>Inside means the pointer was within the frame of {target}.</p>')
        if inside:
            out.append(f'<p class="warn">Pointer inside {target} before {inside} of {len(records)} blocks. Hover activity may affect KWin CPU time.</p>')
        out.append(f'<p>Pointer sampled once before each block · unknown in {unknown} of {len(records)} blocks. '
                   'KWin CPU is the process CPU time over the entire loop divided by the switch count.</p>')
        out.append('<details><summary>Session and pointer by measurement</summary>'+table(
            ['Run','Launch','Round','Governor','Load','Pointer','Uptime h','KWin age h','KWin CPU ms/switch'],
            [[r['run'],r.get('desktop_session'),r['round'],r['governor'],r['workload'],r.get('pointer','unknown'),
              hours(r,'uptime_s'),hours(r,'kwin_age_s'),fmt(r.get('kwin_ms_per_switch'))] for r in records])+'</details>')
    changes=list(flags(records))
    if changes:
        out.append('<p class="warn">Review changes of at least 20% between the first and last available rounds of the same run, governor and load. This diagnostic threshold does not establish a trend or a cause.</p>')
        out.append(table(['Run','Load','Governor','Metric','Rounds','First ms/switch','Last ms/switch','Change'],changes))
    return ''.join(out)
