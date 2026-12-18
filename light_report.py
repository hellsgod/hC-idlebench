# SPDX-License-Identifier: GPL-3.0-only
"""Desktop Light diagnostics. Keep these independent of the scoring engine."""
from statistics import median
import desktop_light as light
import everyday as daily
import multitasking as multi
from repeatability import table


def warmups(rows,governors):
    flags=[]
    for gov in governors:
        group=[r for r in rows if r['governor']==gov]
        first=next((r for r in group if r['round']==1),None)
        if not first:
            continue
        for app in (*light.APPS,'browser'):
            key='light_'+app+'_launch_ms'
            later=[r[key] for r in group if r['round']>1 and r.get(key,0)>0]
            if len(later)<2 or key not in first:
                continue
            base=median(later)
            value=first[key]
            if value-base>=max(20,.25*base):
                flags.append([gov.upper(),app.capitalize(),f'{value:.1f}',f'{base:.1f}',f'+{100*(value/base-1):.1f}%'])
    return flags


def diagnostics(rows,governors,paths,n,legacy):
    out=[]
    add=out.append
    everyday=any(r.get('workload') in (daily.WORK,multi.WORK) for r in rows)
    targets=daily.TARGETS if everyday else light.APPS[:2]
    count=12 if everyday else 2 if legacy else 8
    pooled=[]
    raw=[]
    corrections=[]
    for gov in governors:
        group=sorted((r for r in rows if r['governor']==gov),key=lambda r:r['round'])
        values=[]
        counts=[]
        for row in group:
            directory=paths.get(f"r{row['round']:02d}-{gov}-{row.get('workload',light.WORK)}")
            times=light.switch_values(row,directory)
            if len(times)==count:
                values.extend(times)
                raw.append([gov.upper(),row['round'],*[f'{v:.3f}' for v in times]])
            if 'light_corrections' in row:
                counts.append(row['light_corrections'])
        if counts:
            corrections.append([gov.upper(),min(counts),median(counts),max(counts),len(counts)])
        if values:
            pooled.append([gov.upper(),f'{len(values)}/{count*n}',f'{median(values):.3f}',
                           *[f'{median(values[i::len(targets)]):.3f}' for i in range(len(targets))],
                           f'{min(values):.3f}',f'{max(values):.3f}'])
    add('<h3>Individual focus switches</h3>')
    if pooled:
        add('<p>All available switches pooled in milliseconds. The session median combines all destinations. Switches within a session share the same conditions.</p>')
        add(table(['Governor','Recorded','Median',*['To '+t.capitalize() for t in targets],'Min','Max'],pooled))
        headers=[targets[i%len(targets)].capitalize()+f' {i//len(targets)+1}' for i in range(count)]
        add('<details><summary>Each switch in sequence (ms)</summary>'+table(['Governor','Round',*headers],raw)+'</details>')
    if len(raw)<n*len(governors):
        add('<p class="warn">Individual switch timings are missing for some sessions.</p>')
    if corrections:
        varied=len({r['light_corrections'] for r in rows if 'light_corrections' in r})>1
        add('<h3>Pointer positioning</h3>')
        if varied:
            add('<p class="warn">Correction counts vary. Each extra positioning step adds a scheduled 120 ms wait to the active phase. Compare session duration alongside energy.</p>')
        else:
            add('<p>Recorded correction counts match across sessions.</p>')
        add(table(['Governor','Min','Median','Max','Sessions'],corrections))
    if n>=3:
        flags=warmups(rows,governors)
        add('<h3>First launch check</h3><p>Round 1 is flagged when it exceeds the median of at least two later rounds for the same application and governor by at least 25% and 20 ms. This may reflect warm-up or other activity. All timings are retained.</p>')
        if flags:
            add(table(['Governor','Application','Round 1 ms','Later median ms','Difference'],flags))
        else:
            add('<p>No slow first launches flagged among eligible comparisons.</p>')
    return ''.join(out)
