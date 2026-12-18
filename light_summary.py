# SPDX-License-Identifier: GPL-3.0-only
"""Descriptive comparisons for complete Desktop Light rounds. No scoring inputs."""
from html import escape
from math import isfinite, fsum
from statistics import median
from itertools import combinations

from desktop_light import switch_values, APPS
import everyday as daily
import multitasking as multi
from repeatability import table

CSS = """
.app-bars td{min-width:108px}
.app-track{height:7px;border-radius:4px;background:var(--border);margin:5px 0}
.app-track i{display:block;height:100%;border-radius:4px;background:#269589}
.app-bars td:nth-child(3) i{background:#5488ce}
.app-bars td:nth-child(4) i{background:#ac79c8}
.light-summary .grid{grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));margin:14px 0}
.light-summary .tile{background:var(--bg);padding:16px}
.light-summary .tile strong{display:block;font-size:20px;line-height:1.35;margin:4px 0 8px}
.light-summary .tile small{font-weight:650;letter-spacing:.055em;text-transform:uppercase}
.light-summary .tile p{font-size:14px;margin-bottom:0}
.light-summary table{font-variant-numeric:tabular-nums}
.light-summary th,.light-summary td{white-space:nowrap;text-align:right;padding:8px}
.light-summary td:first-child,.light-summary th:first-child{text-align:left}
.light-summary h3{margin-top:18px}
.light-summary details{padding:12px;margin:12px 0 0}
.light-summary .scroll{margin:8px 0}
"""


def valid(value):
    return type(value) in (int,float) and isfinite(value) and value>0


def pct(value,base):
    return 100*(value/base-1)


def delta(value,base):
    change=pct(value,base)
    return f'{change:+.1f}%' if abs(change)>=.05 else '≈0%'


def card(title,headline,text):
    return ('<div class="tile"><small>'+escape(title)+'</small><strong>'+
            escape(headline)+'</strong><p>'+escape(text)+'</p></div>')


def series(groups,key):
    data={g:[r.get(key) for r in rows] for g,rows in groups.items()}
    return data if all(valid(x) for values in data.values() for x in values) else {}


def evidence(values,base,limited=False):
    """Compare the same rounds and count gaps beyond the descriptive band."""
    if limited or len(values)<3:
        return 'Limited'
    changes=[pct(v,b) for v,b in zip(values,base)]
    if all(x>5+1e-9 for x in changes):
        return 'Consistently higher'
    if all(x< -5-1e-9 for x in changes):
        return 'Consistently lower'
    if all(abs(x)<=5+1e-9 for x in changes):
        return 'Within 5%'
    return 'Mixed'


def power(groups,label,key,prefix,limited):
    sessions=series(groups,key)
    if not sessions:
        return '', ''
    center={g:median(v) for g,v in sessions.items()}
    lo=min(center,key=center.get)
    hi=max(center,key=center.get)
    phases=[series(groups,prefix+suffix) for suffix in ('active_W','pause_W')]
    title=label+' power'
    if center[hi]==center[lo]:
        headline=f'{center[lo]:.3f} W'
        detail='All session medians match.'
    else:
        headline=f'{hi.upper()} {delta(center[hi],center[lo])}'
        detail=(f'{center[hi]-center[lo]:.3f} W more than {lo.upper()} across the session medians. '
                +evidence(sessions[hi],sessions[lo],limited)+'.')
    lines=[]
    for g in sorted(center,key=center.get):
        def cell(data):
            if not data:
                return '—'
            value=median(data[g])
            return f'{value:.3f} W'+('' if g==lo else '  '+delta(value,median(data[lo])))
        lines.append([g.upper(),cell(sessions),*[cell(d) for d in phases],
                      'Reference' if g==lo else evidence(sessions[g],sessions[lo],limited)])
    body='<h3>'+escape(label)+' · relative to '+escape(lo.upper())+'</h3>'
    body+=table(['Governor','Session','Active','Pause','Session evidence'],lines)
    if all(phases) and hi!=lo:
        parts=[]
        for name,d in zip(('active blocks','pauses'),phases):
            pairs=[a-b for a,b in zip(d[hi],d[lo])]
            parts.append(f'{median(d[hi])-median(d[lo]):+.3f} W during {name} ({sum(x>0 for x in pairs)}/{len(pairs)} rounds higher)')
        body+='<p>'+escape(f'{hi.upper()} vs {lo.upper()} · '+', '.join(parts)+'.')+'</p>'
        energies=[series(groups,prefix+suffix) for suffix in ('active_J','pause_J')]
        if all(energies):
            active,pause=[fsum(d[hi])-fsum(d[lo]) for d in energies]
            body+='<p class="muted">'+escape(
                f'Energy difference summed over {len(groups[lo])} paired rounds · '
                f'{active:+.2f} J active, {pause:+.2f} J during pauses.')+'</p>'
    if any(not d for d in phases):
        body+='<p class="muted">A dash means complete phase measurements were unavailable.</p>'
    return card(title,headline,detail),body


def focus(groups,paths,legacy,limited):
    times=series(groups,'light_focus_ms')
    if not times:
        return card('Focus switching','Limited','Some sessions lack a complete focus measurement.'),''
    centers={g:median(v) for g,v in times.items()}
    ref=min(centers,key=centers.get)
    pool={}
    for g,rows in groups.items():
        parts=[switch_values(r,paths.get(f"r{r['round']:02d}-{g}-{r.get('workload','desktop-light')}")) for r in rows]
        expected=12 if rows[0].get('workload') in (daily.WORK,multi.WORK) else 2 if legacy else 8
        if all(len(v)==expected for v in parts):
            pool[g]=median([v for part in parts for v in part])
    complete=len(pool)==len(groups)
    def order(values,a,b):
        return (values[a]>values[b])-(values[a]<values[b])
    changed=complete and any(order(centers,a,b)!=order(pool,a,b) for a,b in combinations(groups,2))
    flags=[evidence(times[g],times[ref],limited) for g in groups if g!=ref]
    if limited or len(times[ref])<3 or not complete:
        headline='Limited evidence'
    elif changed:
        headline='Ranking changes'
    elif all(f=='Consistently higher' for f in flags):
        headline=ref.upper()+' consistently faster'
    elif all(f=='Within 5%' for f in flags):
        headline='Within 5% each round'
    else:
        headline='No consistent lead'
    def fastest(values):
        return ' / '.join(g.upper() for g in values if values[g]==min(values.values()))
    text='Lowest median of round medians · '+fastest(centers)+'. '
    text+=('Lowest pooled median · '+fastest(pool)+'.' if complete else 'Individual timings are incomplete.')
    if changed:
        if max(pool.values())-min(pool.values())<=.05*min(pool.values()):
            text+=' All pooled medians are within 5%.'
        else:
            text+=' The two methods order at least one pair differently.'
    lines=[]
    for g in sorted(centers,key=centers.get):
        lines.append([g.upper(),f'{centers[g]:.3f} ms',delta(centers[g],centers[ref]) if g!=ref else 'Reference',
                      f'{pool[g]:.3f} ms' if g in pool else '—',
                      'Reference' if g==ref else evidence(times[g],times[ref],limited)])
    body='<h3>Focus switching · shorter is faster</h3>'+table(
        ['Governor','Session median¹','vs '+ref.upper(),'Pooled median','Session evidence'],lines)
    body+='<p class="muted">¹ Median of session medians. Pooling gives each individual switch equal weight. Focus timing ends at KWin activation. The test does not measure when the frame appears.</p>'
    return card('Focus switching',headline,text),body


def residency(groups):
    # Use one observed counter, never add overlapping software and hardware states.
    for template,label,states in [('ts_Pkg%pc{}','Package',[10,9,8,7,6,3,2]),
                                  ('ts_CPU%c{}','CPU',[10,9,8,7,6,3]),
                                  ('ts_C{}%','Reported CPU',[10,9,8,7,6,3,2])]:
        for state in states:
            keys=[template.format(state)]
            if label=='Package' and state==10:
                keys.append('ts_Pk%pc10')
            for key in keys:
                data={g:[r.get(key) for r in rows] for g,rows in groups.items()}
                if not all(type(x) in (float,int) and 0<=x<=100 for v in data.values() for x in v):
                    continue
                values={g:median(v) for g,v in data.items()}
                if max(values.values())<1:
                    continue
                low=min(values,key=values.get)
                high=max(values,key=values.get)
                gap=values[high]-values[low]
                if gap<5:
                    continue
                return ('<p><b>'+escape(f'{label} C{state} residency')+'</b> · '+
                        escape(f'{high.upper()} {values[high]:.2f}% vs {low.upper()} {values[low]:.2f}% '
                               f'({gap:.2f} percentage points).')+
                        ' Residency alone cannot explain the power difference.</p>')
    return ''


def destinations(row):
    return daily.TARGETS if row.get('workload') in (daily.WORK,multi.WORK) else APPS[:2]


def equal_focus(row):
    """Average destination medians inside one round. Never impute a missing app."""
    values=[row.get('light_focus_'+app+'_ms') for app in destinations(row)]
    if all(valid(v) for v in values):
        return fsum(values)/len(values)


def app_values(groups,targets):
    by_app={app:series(groups,'light_focus_'+app+'_ms') for app in targets}
    equal={g:[equal_focus(row) for row in rows] for g,rows in groups.items()} if all(by_app.values()) else {}
    return equal,by_app


def overview(groups,equal):
    metrics=[('Equal-app focus','ms',equal),('Package','W',series(groups,'ts_PkgWatt'))]
    if any('ts_SysWatt' in row or 'light_psys_pause_W' in row for rows in groups.values() for row in rows):
        metrics.append(('Platform (PSys)','W',series(groups,'ts_SysWatt')))
    out=['<h3>Focus and power</h3><p class="muted">Shorter bars mean lower values. Each column starts at zero and uses its own scale. A dash marks incomplete data.</p>',
         '<div class="scroll"><table class="app-bars"><thead><tr><th>Governor</th>']
    out.extend('<th>'+name+'</th>' for name,_,_ in metrics)
    out.append('</tr></thead><tbody>')
    for g in groups:
        out.append('<tr><th scope="row">'+escape(g.upper())+'</th>')
        for _,unit,data in metrics:
            if not data:
                out.append('<td>—</td>')
                continue
            value=median(data[g])
            width=100*value/max(map(median,data.values()))
            out.append(f'<td>{value:.3f} {unit}<div class="app-track" aria-hidden="true"><i style="width:{width:.3f}%"></i></div></td>')
        out.append('</tr>')
    out.append('</tbody></table></div>')
    if equal and len(groups)>1:
        fast=min(groups,key=lambda g:median(equal[g]))
        for name,_,data in metrics[1:]:
            if not data:
                continue
            low=min(groups,key=lambda g:median(data[g]))
            diff=median(equal[low])-median(equal[fast])
            watts=median(data[fast])-median(data[low])
            if diff>0 and watts>0:
                text=(f'{fast.upper()} vs {low.upper()} · {diff:.3f} ms shorter focus time '
                      f'and {watts:.3f} W more {name.lower()} power across the medians.')
                out.append('<p>'+escape(text)+'</p>')
    return ''.join(out)


def rounds_table(groups,metrics,limited,kind):
    """Keep every pair visible in the details, even if a third governor leads."""
    n=len(next(iter(groups.values())))
    rows=[]
    pairs=[]
    for name,data in metrics:
        if not data:
            rows.append([name,*['—']*len(groups)])
            continue
        rows.append([name,*[f'{median(data[g]):.3f}' for g in groups]])
        for a,b in combinations(groups,2):
            diffs=[delta(x,y) for x,y in zip(data[a],data[b])]
            pairs.append([name,a.upper()+' vs '+b.upper(),*diffs,evidence(data[a],data[b],limited)])
    body=table(['Timing (ms)',*[g.upper() for g in groups]],rows)
    if pairs:
        body+=('<details><summary>Round consistency · '+kind+'</summary>'
               '<p>Negative means faster for the first governor. Each percentage uses the second governor in that round as its baseline. Labels use unrounded values.</p>'
               +table(['Timing','Pair',*[f'R{i+1}' for i in range(n)],'Evidence'],pairs)+'</details>')
    return body


def slow_switches(groups,paths,targets):
    flagged=[]
    missing=False
    for g,rows in groups.items():
        samples={t:[] for t in targets}
        for row in rows:
            directory=paths.get(f"r{row['round']:02d}-{g}-{row['workload']}")
            values=switch_values(row,directory)
            if len(values)!=len(targets)*4:
                missing=True
                continue
            for i,v in enumerate(values):
                samples[targets[i%len(targets)]].append((row['round'],i+1,v))
        for app,events in samples.items():
            if len(events)!=4*len(rows):
                continue
            base=median([v for _,_,v in events])
            for rnd,index,v in events:
                if v>=2*base:
                    flagged.append((v/base,[g.upper(),app.capitalize(),rnd,index,f'{v:.3f}',f'{base:.3f}',f'{v/base:.2f}×']))
    if missing:
        return '<p class="warn">Slow-switch review unavailable because individual timings are incomplete.</p>'
    body='<h3>Slow focus switches · '+str(len(flagged))+'</h3>'
    body+='<p class="muted">Flags mark individual switches at least twice the median for that governor and destination across all rounds. They stay in the data. Switch numbers follow the session timeline.</p>'
    if flagged:
        body+=table(['Governor','To','Round','Switch','Time ms','Median ms','Ratio'],
                    [r for _,r in sorted(flagged,key=lambda item:-item[0])])
    return body


def applications(groups,paths,limited):
    targets=destinations(next(iter(groups.values()))[0])
    equal,by_app=app_values(groups,targets)
    launches=[(t.capitalize(),series(groups,'light_'+t+'_launch_ms')) for t in (*targets,'konsole')]
    body=overview(groups,equal)
    body+=('<p>Each round gives equal weight to the median focus time for each destination. '
           'The report shows the median of those round averages. KWin confirms activation before we stop the timer. Frame presentation is unmeasured.</p>')
    body+='<h3>Focus by destination</h3>'
    body+=rounds_table(groups,[('Equal-app focus',equal)]+[(t.capitalize(),data) for t,data in by_app.items()],limited,'focus')
    body+='<h3>Application launches</h3>'
    body+=rounds_table(groups,launches,limited,'launches')
    body+=slow_switches(groups,paths,targets)
    if not equal:
        return card('Equal-app focus','Unavailable','At least one destination timing is missing.'),body
    centers={g:median(v) for g,v in equal.items()}
    low=min(centers,key=centers.get)
    flags=[evidence(equal[g],equal[low],limited) for g in groups if g!=low]
    if not flags or limited or len(equal[low])<3:
        title='Limited evidence'
    elif all(f=='Consistently higher' for f in flags):
        title=low.upper()+' consistently faster'
    elif all(f=='Within 5%' for f in flags):
        title='Within 5% each round'
    else:
        title='No consistent lead'
    gap=max(centers.values())-min(centers.values())
    return card('Equal-app focus',title,f'{gap:.3f} ms separates the lowest and highest medians.'),body


def render(rows,governors,paths,n,legacy):
    if not governors:
        return ''
    groups={g:sorted((r for r in rows if r['governor']==g),key=lambda r:r['round']) for g in governors}
    if n<1 or len(groups)!=len(governors) or len(rows)!=n*len(groups) or any([r['round'] for r in seq]!=list(range(1,n+1)) for seq in groups.values()):
        return '<p class="warn">Incomplete or duplicate rounds. Comparative interpretation withheld.</p>'
    if any(any(r.get(k) for k in ('power_source_changed','battery_status_changed','nap_config_changed')) for r in rows):
        return '<p class="warn">Power supply or NAP configuration changed or was unreadable. Comparative interpretation withheld.</p>'
    limited=any(r.get('warnings') for r in rows)
    modern=not legacy and rows[0].get('workload') in (daily.WORK,multi.WORK,'desktop-light')
    if len(governors)==1:
        note='<p>One governor recorded. Cross-governor comparisons require at least two.</p>'
        return note+('<div class="light-summary">'+applications(groups,paths,True)[1]+'</div>' if modern else '')
    panels=[]
    for label,key,prefix in [('Platform (PSys)','ts_SysWatt','light_psys_'),('CPU package','ts_PkgWatt','light_')]:
        if any(key in r for r in rows):
            head,body=power(groups,label,key,prefix,limited)
            panels.append((head or card(label,'Limited','Missing or invalid session power readings.'),body))
    if not panels:
        panels.append((card('Power','Unavailable','No package or platform readings.'),''))
    original=focus(groups,paths,legacy,limited)
    panels.append(applications(groups,paths,limited) if modern else original)
    label='Desktop Multitasking' if rows[0].get('workload')==multi.WORK else 'Desktop Everyday' if rows[0].get('workload') in (daily.WORK,multi.WORK) else 'Desktop Light'
    out=['<div class="light-summary"><h3>'+label+' summary</h3>']
    if limited or n<3:
        out.append('<p class="warn">Limited evidence. Fewer than three rounds or measurement warnings.</p>')
    out.append('<div class="grid">'+''.join(h for h,_ in panels)+'</div>')
    if modern:
        out.append(panels[-1][1])
    note='In the power tables below, each meter uses its lowest session median as the reference for all three columns.'
    if any('ts_SysWatt' in row for row in rows):
        note+=' PSys covers hardware-dependent platform components and may include the package. Never add the two.'
    if len(panels)>1 and any('ts_SysWatt' in row or 'ts_PkgWatt' in row for row in rows):
        out.append('<p class="muted">'+note+'</p>')
    if modern:
        out.append('<details><summary>All switches · session and pooled medians</summary>'+original[0]+original[1]+'</details>')
    out.extend(b for _,b in panels[:-1])
    out.append(residency(groups))
    if not modern:
        out.append(panels[-1][1])
    out.append('<details><summary>How to read the evidence</summary><p>Each comparison pairs governors by round. '
               'Consistent means every paired gap exceeds 5% in the same direction over at least three rounds. '
               'Within 5% includes exact ties. Mixed covers all other complete patterns. '
               'The 5% band is a descriptive guide. It does not establish statistical significance or change scores.</p>'
               '<p>Residency highlights one reported state with at least a five percentage point median gap, '
               'checking deeper package states first. Comparisons apply to this run and workload.</p></details></div>')
    return ''.join(out)


def covered(row):
    return (row.get('multi_focus_overlap')==12 and row.get('multi_launch_overlap')==4
            and row.get('multi_missed')==0 and row.get('multi_targeted_jobs')==16
            and row.get('multi_periodic_jobs')==80)


def coverage(rows,governors,n,version=multi.VERSION):
    body=f'<h3>Targeted overlap · Multitasking v{3 if version==3 else 2}</h3>'
    body+='<p>80 periodic jobs and 16 triggered jobs. Each action counts only if its own job is still running at the start of timing. Overlap does not prove CPU contention.</p>'
    lines=[]
    summaries=[]
    complete=True
    for g in governors:
        group=sorted((r for r in rows if r['governor']==g),key=lambda r:r['round'])
        for r in group:
            lines.append([g.upper(),r['round'],str(r.get('multi_focus_overlap','—'))+'/12',
                          str(r.get('multi_launch_overlap','—'))+'/4',
                          'Complete' if covered(r) else 'Incomplete'])
        full=n>0 and [r['round'] for r in group]==list(range(1,n+1))
        complete=complete and full and all(map(covered,group))
        def rate(key,expected):
            if not full or not all(type(r.get(key))==int and 0<=r[key]<=expected for r in group):
                return '—'
            hits=sum(r[key] for r in group)
            return f'{hits}/{expected*n} ({100*hits/(expected*n):.1f}%)'
        summaries.append([g.upper(),rate('multi_focus_overlap',12),rate('multi_launch_overlap',4)])
    if not complete:
        body+='<p class="warn">Incomplete targeted overlap. Check individual rounds before interpreting timings.</p>'
    return (body+table(['Governor','Focus','Launches'],summaries)
            +'<details><summary>Coverage by round</summary>'
            +table(['Governor','Round','Focus','Launches','Coverage'],lines)+'</details>'
            +sync_report(rows))


def background_comparison(rows,governors,n,targeted=False):
    """Within-governor changes over matching Everyday and Multitasking rounds."""
    works=(daily.WORK,multi.WORK)
    data=[r for r in rows if r['workload'] in works]
    index={(r['workload'],r['round'],r['governor']):r for r in data}
    expected={(work,i,g) for work in works for i in range(1,n+1) for g in governors}
    if (not expected or set(index)!=expected or len(index)!=len(data) or
            any(r.get('warnings') or r.get('nap_config_changed') or r.get('power_source_changed')
                or r.get('battery_status_changed') or r.get('multi_late') for r in data) or
            any(r.get('multi_jobs')!=multi.JOBS or (targeted and not covered(r)) for r in data if r['workload']==multi.WORK)):
        return '<p class="warn">Comparison withheld. Check missing or duplicate sessions, warnings and background work.</p>'
    stability=[]
    def differences(columns):
        lines=[]
        for g in governors:
            cells=[g.upper()]
            for name,key in columns:
                def metric(row):
                    return equal_focus(row) if key is None else row.get(key)
                pairs=[tuple(metric(index[w,i,g]) for w in works) for i in range(1,n+1)]
                if all(valid(x) and valid(y) for x,y in pairs):
                    cells.append(f'{median([y-x for x,y in pairs]):+.3f}')
                    changes=[pct(y,x) for x,y in pairs]
                    up=sum(v>5+1e-9 for v in changes)
                    down=sum(v< -5-1e-9 for v in changes)
                    state=('Higher' if up==n else 'Lower' if down==n else 'Reversal' if up and down
                           else 'Mixed' if up or down else 'Within 5%')
                    label='Focus · '+name if key and key.startswith('light_focus_') else name
                    if key and key.endswith('_launch_ms'):
                        label='Launch · '+name
                    stability.append([g.upper(),label,*[f'{v:+.1f}%' for v in changes],state])
                else:
                    cells.append('—')
            lines.append(cells)
        return table(['Governor']+[name for name,key in columns],lines)
    columns=[('Equal-app focus ms',None),('Package W','ts_PkgWatt')]
    if any('ts_SysWatt' in r for r in data):
        columns.append(('PSys W','ts_SysWatt'))
    body=('<p>Multitasking minus Everyday for the same governor. Values are medians of paired round differences. '
          'Positive values mean longer timings or higher power. Session order and cache state may affect the differences.</p>'
          +differences(columns))
    if targeted:
        body+='<h3>Focus by destination · change</h3>'+differences([
            (app.capitalize()+' ms','light_focus_'+app+'_ms') for app in daily.TARGETS])
        body+='<h3>Application launch · change</h3>'+differences([
            (app.capitalize()+' ms','light_'+app+'_launch_ms') for app in (*daily.TARGETS,'konsole')])
    if n>=2 and stability:
        body+=('<details><summary>Round consistency · paired changes</summary>'
               '<p>Each percentage uses Everyday in the same round as its baseline. Higher or lower requires '
               'every round to exceed 5% in that direction. Reversal means both directions exceeded 5%. '
               'Mixed includes rounds inside the band. Labels use unrounded values.</p>'
               +table(['Governor','Metric',*[f'R{i}' for i in range(1,n+1)],'Pattern'],stability)+'</details>')
    if any(r.get('multi_slow_sync') for r in data):
        body+='<p class="warn">Long synchronization waits detected. Review the Multitasking timing check below before interpreting these changes. All actions are retained.</p>'
    return body


def sync_report(rows):
    keys=multi.DIAGNOSTICS-{'multi_focus_filtered_ms'}
    lines=[]
    checks=[]
    for r in sorted(rows,key=lambda r:(r['governor'],r['round'])):
        if not keys.issubset(r):
            continue
        ident=[r['governor'].upper(),r['round']]
        lines.append(ident+[f"{r['multi_sync_'+key+'_ms']:.2f}" for key in ('median','p95','max')]
                     +[r['multi_collisions'],r['multi_slow_sync'],f"{r['multi_full_focus']}/12",
                       f"{r['multi_launch_pct']:.1f}%"])
        if r['multi_slow_focus']:
            values=[equal_focus(r),r.get('multi_focus_filtered_ms')]
            checks.append(ident+[r['multi_slow_focus']]+[f'{v:.3f}' if valid(v) else '—' for v in values])
    if not lines:
        return '<p>Synchronization details unavailable. Older runs need the raw workload timeline.</p>'
    body=('<h3>Synchronization and duration coverage</h3>'
          '<p>Waits in ms across 16 actions per round. With 16 samples the nearest-rank p95 equals the maximum. '
          'A collision means a periodic job was running at request time. Full focus counts entire switches. '
          'Launch coverage is the median fraction of each launch covered by its assigned job.</p>')
    if len(lines)!=len(rows):
        body+='<p class="warn">Some timing records are unavailable.</p>'
    if any(r.get('multi_slow_sync') for r in rows):
        body+=f'<p class="warn">At least one wait exceeded {multi.WARN_MS} ms. This diagnostic threshold does not invalidate a run.</p>'
    body+=table(['Governor','Round','Median','p95','Max','Collisions',f'>{multi.WARN_MS} ms','Full focus','Launch coverage'],lines)
    if checks:
        body+=(f'<h3>Focus sensitivity · ms</h3><p>Only affected rounds. The check excludes switches with waits above {multi.WARN_MS} ms '
               'and recomputes the mean of the three app medians. A missing app leaves the estimate unavailable. Original timings remain unchanged.</p>'
               +table(['Governor','Round','Excluded','Original','Check'],checks))
    return body
