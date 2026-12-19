# SPDX-License-Identifier: GPL-3.0-only
"""Plain-language interpretation of saved measurements. Never participates in scoring."""
from html import escape
from statistics import median
import desktop
import desktop_light
import light_summary
import multitasking
from recommend import CORE
from repeatability import table

CSS = """
.glance{border-top:4px solid #269589;padding:clamp(14px,3vw,28px);overflow-wrap:anywhere}
.glance .eyebrow{letter-spacing:.08em;font-size:.76rem;text-transform:uppercase;font-weight:700}
.glance h2{font-size:clamp(1.25rem,3vw,1.7rem);margin:10px 0}
.glance .tile{background:var(--bg);padding:14px}
.glance .tile strong{display:block;font-size:1.08rem;margin:4px 0}
.glance .tile small{font-weight:650}
.glance .next{border-top:1px solid var(--border);padding-top:12px;margin-top:16px}
.glance td{font-variant-numeric:tabular-nums}
.glance .grid{margin:14px 0}
.glance summary{font-weight:600}
.glance details{margin:12px 0;padding:10px}
"""
PRIORITIES={'Balanced':'Everyday balance','Efficiency':'Lower energy use','Responsive':'Faster responses'}
LABELS=dict(zip(desktop_light.WORKS,('Light','Everyday','Multitasking')))
LABELS.update({w:'Focus at '+w.split('-')[-1]+'% load' for w in desktop.WORK})


def names(options):
    return ' / '.join(g.upper() for g in options)


def synthetic(decisions,priority=None,preliminary=False):
    """Use the existing candidate sets. Never break a tie by score or order."""
    cards=[]
    for name in sorted(PRIORITIES,key=lambda key:key!=priority):
        label=PRIORITIES[name]
        options=decisions[name][1]
        note=('Early lead' if preliminary else 'Clear lead') if len(options)==1 else 'No clear winner'
        if name==priority:
            label='Your priority · '+label
        cards.append(f'<div class="tile"><small>{label}</small><strong>{escape(names(options))}</strong>{note}</div>')
    return '<div class="grid">'+''.join(cards)+'</div>'


def first_impression(decisions,priority):
    groups=[decisions[k][1] for k in ([priority] if priority else PRIORITIES)]
    scope='for '+PRIORITIES[priority].lower() if priority else 'across all three priorities'
    if all(len(group)==1 and group==groups[0] for group in groups):
        title=f'{names(groups[0])} looks promising {scope}'
    elif priority:
        title=f'No clear lead {scope}'
    elif any(len(group)==1 for group in groups):
        title='Early leads depend on your priority'
    else:
        title='No clear lead so far'
    reason='First impression only. Fewer than three rounds cannot establish a repeatable lead. Keep your settings for now.'
    step='Choose Standard in Guided benchmark to check whether the result holds over three rounds.'
    if priority=='Efficiency':
        step+=' Keep the power source and charging conditions the same.'
    return title,reason,step


def power_note(rows,base,gs,works,n):
    """Compare matched rounds. This display filter never changes a score."""
    values={(r['workload'],r['governor'],r['round']):r.get('ts_PkgWatt') for r in rows}
    largest=0
    note=''
    for work in works:
        ref=[values.get((work,base,i)) for i in range(1,n+1)]
        if not ref or not all(map(light_summary.valid,ref)):
            continue
        start=median(ref)
        for g in gs:
            if g==base:
                continue
            other=[values.get((work,g,i)) for i in range(1,n+1)]
            if not all(map(light_summary.valid,other)):
                continue
            end=median(other)
            delta=end-start
            if abs(delta)<0.5 or abs(delta)<start*0.25 or abs(delta)<=largest:
                continue
            if not all((a-b)*delta>0 for a,b in zip(other,ref)):
                continue
            largest=abs(delta)
            note=(f'{LABELS.get(work,work)} · {g.upper()} used {end:.2f} W compared with '
                  f'{start:.2f} W for {base.upper()} ({delta:+.2f} W, {100*delta/start:+.1f}%).')
    if not note:
        return ''
    label='Preliminary · ' if n<3 else ''
    return (f'<h3>{label}CPU package power</h3><p>{escape(note)}</p>'
            '<p class="muted">Largest gap of at least 0.50 W and 25% with the same direction in every round. This applies to one workload. '
            'It does not predict battery life.</p>')


def advice(decisions,base,priority=None):
    if priority in PRIORITIES:
        label=PRIORITIES[priority].lower()
        options=decisions[priority][1]
        if base in options:
            reason=(f'{base.upper()} led for {label}.' if len(options)==1 else
                    f'For {label}, the results do not clearly separate {names(options)}.')
            return (f'Keep {base.upper()} for now',reason,
                    'Check the other priorities below if your needs change.')
        if len(options)==1:
            return (f'Consider switching to {names(options)}',
                    f'For {label}, {names(options)} cleared the recommendation threshold against every alternative.',
                    'Check whether the benefit matters in your usual applications before changing your default.')
        return ('Several options fit your priority',
                f'For {label}, the leading options are {names(options)}. No single option clearly led.',
                'Repeat the comparison before changing your default.')

    options=[d[1] for d in decisions.values()]
    if all(base in group for group in options):
        return (f'Keep {base.upper()} for now',
                'Your starting governor is among the leading options for all three priorities. '
                'A small score difference alone is a poor reason to change.',
                'No further test is needed unless you want to check a particular application.')
    if all(group==options[0] and len(group)==1 for group in options):
        choice=names(options[0])
        return (f'Consider switching to {choice}',
                f'{choice} cleared the recommendation threshold for every priority across these tests.',
                'Check the trade-offs below before changing your default.')
    leaders=[f"{names(d[1])} for {PRIORITIES[k].lower()}" for k,d in decisions.items() if len(d[1])==1]
    if leaders:
        return ('Choose according to your priorities',
                'The tests favour '+' and '.join(leaders)+'. Other priorities can give different results.',
                'Use the card that best matches your needs. Check the trade-offs before changing your default.')
    return ('Choose according to your priorities',
            'The tests do not point to a single replacement for every use. '
            'Each card lists the leading options for that priority.',
            'Start with Everyday balance if you are unsure. Keep your starting governor if it is listed there.')


def focus_value(r):
    if r['workload'] in desktop.WORK:
        values=[r.get(app+'_focus_median_ms') for app in desktop.APPS]
        return sum(values)/len(values) if all(map(light_summary.valid,values)) else None
    return light_summary.equal_focus(r)


def direction(a,b):
    """-1 or 1 only for a repeated difference outside the descriptive band."""
    if len(a)<3:
        return 0
    if all(x<y*.95 for x,y in zip(a,b)):
        return -1
    if all(x>y*1.05 for x,y in zip(a,b)):
        return 1
    return 0


def sessions(rows,works,gs,base,n,allow):
    lines=[]
    observations=[]
    findings=[]
    missing=False
    for work in works:
        data={g:sorted((r for r in rows if r['workload']==work and r['governor']==g),
                       key=lambda r:r['round']) for g in gs}
        values={}
        for g,group in data.items():
            focus=[focus_value(r) for r in group]
            power=[r.get('ts_PkgWatt') for r in group]
            values[g]=[v if len(v)==n and all(map(light_summary.valid,v)) else [] for v in (focus,power)]
        for g in gs:
            cells=[LABELS[work],g.upper()+(' (start)' if g==base else '')]
            for v,unit,precision in zip(values[g],('ms','W'),(3,2)):
                cells.append(f'{median(v):.{precision}f} {unit}' if v else '—')
            lines.append(cells)
            if not allow or g==base or base not in values:
                continue
            f,p=values[g]
            bf,bp=values[base]
            if not all([f,p,bf,bp]):
                missing=True
                continue
            faster=direction(f,bf)
            watts=direction(p,bp)
            if not (faster or watts):
                continue
            findings.append((work,g,faster,watts))
            def change(v,ref,sign,unit,lower,higher,precision):
                if not sign:
                    return 'No steady lead'
                diff=abs(median(v)-median(ref))
                value=f'{diff:.{precision}f}' if diff>=10**-precision else f'<{10**-precision:g}'
                return f'{value} {unit} {lower if sign<0 else higher}'
            observations.append([LABELS[work],g.upper(),
                                 change(f,bf,faster,'ms','faster','slower',3),
                                 change(p,bp,watts,'W','lower','higher',2)])
    body='<h3>Desktop results</h3>'
    if observations:
        body+=table(['Session','Alternative','Activation vs '+base.upper(),'Power vs '+base.upper()],observations)
        body+='<p class="muted">Only pairs with a steady difference in at least one column are shown. Differences compare medians. A consistent lead here requires more than 5% in the same direction in every round relative to the starting governor.</p>'
    elif allow and n>=3 and not missing:
        body+='<p>No repeated advantage established with both timing and power data available. Check the individual applications below.</p>'
    if missing:
        body+='<p class="warn">Some activation or power readings are missing. Comparisons need both measurements.</p>'
    body+='<details><summary>Window activation and CPU package power by governor</summary>'
    body+=table(['Session','Governor','Activation','Power'],lines)+'</details>'
    body+=('<p class="muted">Activation ends when KWin confirms focus. Visible frame timing and battery life are not measured. '
                 'Desktop sessions are separate from the overall scores.</p>')


    return body,findings,missing


def desktop_advice(findings,missing,base):
    if missing:
        return 'Check the missing desktop readings', 'The available data only cover part of the comparison.'
    for work,g,f,w in findings:
        if f<0 and w>0:
            return (f'{LABELS[work]} · {g.upper()} switched windows faster but used more power',
                    f'{g.upper()} activated windows faster than {base.upper()} in every round of this session. '
                    'Consider the size of the gain before trading extra power for it.')
    efficient=sorted({g for _,g,f,w in findings if w<0 and f<=0})
    if efficient:
        return ('Lower power use is possible',
                f'{names(efficient)} used less CPU package power than {base.upper()} in at least one session '
                'without a consistent activation penalty there. Check the applications you use most.')
    faster=sorted({g for _,g,f,w in findings if f<0})
    if faster:
        return ('Faster window switching in specific sessions',
                f'{names(faster)} activated windows faster than {base.upper()} in at least one session. '
                'Check the size of the difference below.')
    return (f'No clear reason to switch from {base.upper()} for window activation',
            'No alternative showed a steady activation advantage. Check individual application launches separately.')


def render(m,rows,decisions,issues=()):
    cfg=m['config']
    gs=m['governors']
    n=cfg['rounds']
    base=m.get('original_governor')
    priority=m.get('report_priority')
    if not isinstance(priority,str) or priority not in PRIORITIES:
        priority=None
    works=list(dict.fromkeys(cfg.get('workloads',[])))
    desk=[w for w in works if w in LABELS]
    expected={(g,w,i) for g in gs for w in works for i in range(1,n+1)}
    actual={(r['governor'],r['workload'],r['round']) for r in rows}
    complete=bool(expected) and expected==actual and len(rows)==len(expected)
    targeted=(cfg.get('multitasking') or {}).get('version') in (2,3)
    warnings=bool(issues) or any(r.get(k) for r in rows for k in ('warnings','power_source_changed',
        'battery_status_changed','nap_config_changed','multi_late','multi_missed','multi_slow_sync'))
    warnings|=any(r['workload']==multitasking.WORK and (r.get('multi_jobs')!=multitasking.JOBS
                  or (targeted and not light_summary.covered(r))) for r in rows)
    tested=base in gs
    scored=all(k in decisions for k in PRIORITIES)
    compare=len(set(gs))>=2
    quality=complete and not warnings
    ready=quality and compare and tested and n>=3
    desktop_only=bool(desk) and len(desk)==len(works)
    panel=''
    if desk and complete and compare:
        panel,findings,missing=sessions(rows,desk,gs,base,n,ready)
    standard='Run Standard with at least two governors and three rounds for a general recommendation.'
    if not works or not rows:
        title='No measurements to compare'
        reason='This report contains no usable test selection.'
        next_step=standard
    elif not complete:
        title='Incomplete measurements'
        reason='Some expected measurements are missing, duplicated or unexpected.'
        next_step='Check the run log. Resume interrupted runs with the original version or start a fresh run.'
    elif not compare:
        title='One governor tested'
        reason='A single governor gives you a baseline. Choosing between governors requires a comparison.'
        next_step='If your kernel offers another governor, include it in the same run.'
    elif warnings:
        title='Review the measurement warnings first'
        reason='At least one check needs attention. Treat any rankings below as provisional.'
        next_step='Open Detailed view and check the diagnostics and repeat the affected workload under stable conditions.'
    elif not tested:
        title='No comparison with your starting governor'
        reason='The starting governor was not recorded or was absent from the comparison.'
        next_step='Include your usual governor in the next run before deciding whether to switch.'
    elif not scored and set(CORE)<=set(works):
        title='Review the scoring checks'
        reason='The standard comparison could not be calculated reliably. See the detailed findings below.'
        next_step='Resolve the reported issues before repeating the comparison.'
    elif n<3 and scored:
        title,reason,next_step=first_impression(decisions,priority)
    elif n<3:
        title='First impression only'
        reason='Fewer than three rounds cannot show whether a lead holds up. Keep your settings for now.'
        next_step='Repeat the same desktop selection for at least three rounds.' if desktop_only else standard
    elif scored:
        title,reason,next_step=advice(decisions,base,priority)
    elif desktop_only:
        title,reason=desktop_advice(findings,missing,base)
        next_step=('Check the missing readings before comparing these sessions.' if missing else
                   'Review individual app launches in Detailed view if startup speed matters to you.')
    else:
        title='No general recommendation yet'
        reason='This selection covers only part of the standard comparison.'
        next_step=standard
    status=f"{n} round{'s' if n!=1 else ''} in one run"
    if priority and not desktop_only:
        status+=' · Your priority · '+PRIORITIES[priority]
    elif m.get('report_priority')=='All':
        status+=' · All priorities'
    if base:
        status+=' · Started with '+str(base).upper()
    body=('<section class="glance"><div class="eyebrow">Your results at a glance</div>'
          f'<h2>{escape(title)}</h2><p class="muted">{escape(status)}</p><p>{escape(reason)}</p>')
    if scored and quality and compare and tested:
        if desk:
            body+='<p>Advice above uses synthetic tests only. Review the desktop results separately.</p>'
        body+=synthetic(decisions,priority,n<3)
        body+='<p class="muted">These choices reflect the synthetic tests. Multiple names mean the evidence does not separate them reliably.</p>'
        if priority=='Responsive' and not desk:
            next_step+=(' Optional on KDE Plasma Wayland, open Advanced benchmark → Desktop sessions '
                        'and choose Everyday + Multitasking only to compare app launches and window switching '
                        'with and without background work.')
    if quality and compare and tested:
        body+=power_note(rows,base,gs,works,n)
    body+=panel
    return body+f'<p class="next"><strong>Next step</strong> · {escape(next_step)}</p></section>'
