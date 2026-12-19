#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Offline HTML report. Uses the existing recommendation engine unchanged."""
import argparse, html, json, math, re, statistics, tempfile, os
from pathlib import Path
from scoring import DEFAULT_METHOD, method_arg
from recommend import evaluate, load
from idlebench import VERSION as RUNNER_VERSION
import desktop as focus
import desktop_light as light
import everyday as daily
import multitasking as multi
import light_summary
import overview
import report_view

def esc(x): return html.escape(str(x), quote=True)
def finite(x): return isinstance(x,(int,float)) and math.isfinite(x)
COLORS=['#5684b8','#c18a32','#388d79','#9365b8','#bd6571']
CSS="""*{box-sizing:border-box} :root{color-scheme:light dark;--bg:#f5f7fa;--panel:#fff;--ink:#202b38;--muted:#526273;--border:#dce2e9} @media(prefers-color-scheme:dark){:root{--bg:#15191f;--panel:#20262e;--ink:#e6edf5;--muted:#aab8c8;--border:#3c4653}} body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,sans-serif} main{max-width:1050px;margin:auto;padding:28px 18px} header,section,details{background:var(--panel);border:1px solid var(--border);border-radius:12px;padding:20px;margin:0 0 18px} h1,h2,h3{line-height:1.2;margin:0 0 12px} h1{font-size:32px} h2{font-size:22px} h3{font-size:16px} p{margin:8px 0} .muted,small{color:var(--muted)} .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px} .tile{border:1px solid var(--border);border-radius:8px;padding:12px;min-width:0;overflow-wrap:anywhere} .barrow{display:grid;grid-template-columns:75px 1fr 100px;gap:8px;align-items:center;margin:5px 0} .track{background:var(--bg);height:17px;border-radius:4px;overflow:hidden} .fill{height:100%;border-radius:4px} .num{text-align:right;font-variant-numeric:tabular-nums} .metric{margin:15px 0;break-inside:avoid} .legend{display:flex;gap:15px;flex-wrap:wrap} .dot{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:5px} svg{width:100%;height:auto;color:var(--muted)} pre{white-space:pre-wrap;overflow-wrap:anywhere;font:12px/1.5 monospace} summary{cursor:pointer;font-weight:600} .warn{border-left:4px solid #c18a32;padding-left:12px} table{border-collapse:collapse;width:100%;font-size:13px} td,th{padding:6px;border-bottom:1px solid var(--border);text-align:left} .scroll{overflow-x:auto} @media print{:root{color-scheme:light;--bg:#fff;--panel:#fff;--ink:#111;--muted:#444;--border:#ccc} main{padding:0} section{break-inside:auto} .tile,.metric{break-inside:avoid} *{print-color-adjust:exact}} @media(max-width:480px){.barrow{grid-template-columns:55px 1fr 78px} main{padding:10px} section,header,details{padding:12px}}"""
CSS += light_summary.CSS + overview.CSS + report_view.CSS
CSS += ".decision{padding:16px;margin-bottom:12px}.decision details{padding:10px;margin:12px 0 0}.decision summary{font-weight:600}.decision td,.decision th{white-space:nowrap;text-align:right}.decision :is(td,th):first-child{text-align:left}.decision h3{margin-bottom:6px}.decision .scroll{margin:8px 0}"

CSS += ".stability details{padding:12px;margin:10px 0}.stability summary{font-weight:600}.stability .scroll{overflow-x:auto}.stability td,.stability th{white-space:nowrap;text-align:right;font-variant-numeric:tabular-nums}.stability tr>:nth-child(-n+3){text-align:left}.stability tbody tr:nth-child(odd){background:var(--bg)}"

def decision_card(name, decision, n, method):
    scores, options, pairs = decision
    best = options[0]
    mad = method == 4 and n >= 3
    labels = ', '.join(g.upper() for g in options)
    if n < 3:
        title = 'Preliminary leader' if len(options) == 1 else 'Preliminary alternatives'
        reason = 'At least three rounds are needed for a recommendation.'
        if len(options) > 1 and n == 1:
            reason += ' These governors finished within two points of each other.'
    elif len(options) == 1:
        title = 'Recommended under tested conditions'
        reason = 'The leader cleared the overall threshold against every other governor and led by more than two points in every round.'
    else:
        title = 'No clear winner'
        overall = any(lead <= margin for _, lead, margin, low in pairs)
        rounds = any(low <= 2 for _, lead, margin, low in pairs)
        if overall and rounds:
            reason = 'The overall lead was too small against at least one alternative, and the lead fell to two points or less in at least one round.'
        elif overall:
            reason = 'The overall lead did not clear the required threshold against every alternative.'
        else:
            reason = 'The overall lead cleared the threshold, but it fell to two points or less in at least one round.'
        reason += ' Keep your current governor if listed.'
    out = [f'<div class="tile decision"><h3>{esc(name)}</h3>',
           f'<p><strong>{title} · {esc(labels)}</strong></p><p>{reason}</p>']
    if n >= 3:
        out.append('<details><summary>Scoring details</summary>')
        if mad:
            out.append('<p>MAD (median absolute deviation) measures how much the score gap varies across paired rounds. '
                       'The overall lead must exceed two points plus MAD.</p>')
        else:
            out.append('<p>Method 3 requires an overall lead above two points.</p>')
        out.append('<p>Each round must also show a lead above two points. A negative gap means the other governor led that round. '
                   'All values are in points. Decisions use unrounded scores.</p>')
        out.append('<div class="scroll"><table><thead><tr><th>Comparison</th><th>Overall lead</th>')
        if mad:
            out.append('<th>MAD</th>')
        out.append('<th>Required lead</th><th>Smallest round gap</th><th>Checks passed</th></tr></thead><tbody>')
        for g, lead, margin, low in pairs:
            passed = 'Both' if lead > margin and low > 2 else 'Overall only' if lead > margin else 'Rounds only' if low > 2 else 'Neither'
            out.append(f'<tr><th scope="row">{esc(best.upper())} vs {esc(g.upper())}</th><td>{lead:.2f}</td>')
            if mad:
                out.append(f'<td>{margin-2:.2f}</td>')
            out.append(f'<td>&gt; {margin:.2f}</td><td>{low:.2f}</td><td>{passed}</td></tr>')
        out.append('</tbody></table></div></details>')
    return ''.join(out) + '</div>'


def governor_colors(gs):
    return {g:dict(menu=COLORS[0],teo=COLORS[1],nap=COLORS[2]).get(g,COLORS[3+i%2]) for i,g in enumerate(gs)}


def charts(gs, colors, add):
    def legend(): return '<div class="legend">'+''.join(f'<span><i class="dot" style="background:{colors[g]}"></i>{esc(g.upper())}</span>' for g in gs)+'</div>'
    def bars(label,vals,unit='',limit=None):
        valid=[v for v in vals.values() if finite(v) and v>=0]
        if not valid:return
        scale=limit or max(valid) or 1
        add('<div class="metric"><h3>'+esc(label)+'</h3>')
        for g in gs:
            v=vals.get(g); ok=finite(v) and v>=0
            add(f'<div class="barrow"><span>{esc(g.upper())}</span><div class="track">'+(f'<div class="fill" style="background:{colors[g]};width:{min(100,100*v/scale):.4f}%"></div>' if ok else '')+'</div><span class="num">'+(esc((f'{v:.2f}' if limit==100 and not unit else f'{v:.4g} {unit}'.strip())) if ok else '—')+'</span></div>')
        add('</div>')
    return legend, bars


def overall_panel(scores, method, rounds):
    if not scores:
        return ''
    gs = list(next(iter(scores.values())))
    out = ['<section><h2>Overall scores</h2>']
    if rounds < 3:
        out.append('<p class="warn">Preliminary scores · Fewer than three rounds.</p>')
    out.append(f'<p class="muted">Method {method} · Higher scores are better on a 0–100 scale. '
               'The point totals use the median of each metric. A small lead may fall within tolerance.</p>')
    legend, bars = charts(gs, governor_colors(gs), out.append)
    out.append(legend())
    for name, values in scores.items():
        bars(name, values, '', 100)
    return ''.join(out) + '</section>'


def cpu_label(raw):
    for line in str(raw or '').splitlines():
        key,sep,value=line.partition(':')
        if sep and key.strip()=='model name' and value.strip():
            return value.strip()
    return 'CPU model unavailable'


def generate(root, output=None, method=DEFAULT_METHOD):
    root=Path(root); m,rows=load(root); cfg=m['config']; gs=m['governors']; n=cfg['rounds']
    colors=governor_colors(gs)
    # Recompute with the same engine into a private temporary file; never overwrite historical TXT.
    with tempfile.TemporaryDirectory() as tmp:
        decisions, round_scores = {}, {}
        rec=evaluate(root,method=method,decisions=decisions,round_scores=round_scores,output=Path(tmp)/'recommendation.txt').read_text()
    lines=rec.splitlines(); out=[]
    def add(s): out.append(s)
    def section(title,subtitle=''):
        add('<section><h2>'+esc(title)+'</h2>'+('<p class="muted">'+esc(subtitle)+'</p>' if subtitle else ''))
    def end(): add('</section>')
    def tile(k,v): return '<div class="tile"><small>'+esc(k)+'</small><div><strong>'+esc(v)+'</strong></div></div>'
    legend, bars = charts(gs, colors, add)
    def med(w,k):
        return {g:statistics.median(v) for g in gs if (v:=[r[k] for r in rows if r.get('governor')==g and r.get('workload')==w and finite(r.get(k))])}
    def trend(title,key,unit,work='idle'):
        vals={g:{r['round']:r[key] for r in rows if r.get('governor')==g and r.get('workload')==work and finite(r.get(key))} for g in gs}
        allv=[v for a in vals.values() for v in a.values()]
        if not allv:return
        top=max(allv) or 1; x=lambda i:60+580*(i-1)/max(1,n-1); y=lambda v:175-145*v/top
        add('<div class="metric"><h3>'+esc(title)+'</h3><svg viewBox="0 0 680 210" role="img" aria-label="'+esc(title)+'">')
        for i in range(5):
            v=top*i/4; yy=y(v);add(f'<line x1="60" x2="640" y1="{yy}" y2="{yy}" stroke="currentColor" opacity=".2"/><text x="53" y="{yy+4}" text-anchor="end" fill="currentColor" font-size="11">{v:.3g}</text>')
        for i in range(1,n+1):add(f'<text x="{x(i)}" y="195" text-anchor="middle" fill="currentColor" font-size="11">{i}</text>')
        for g,a in vals.items():
            for i,v in sorted(a.items()):
                if i-1 in a:add(f'<line x1="{x(i-1)}" y1="{y(a[i-1])}" x2="{x(i)}" y2="{y(v)}" stroke="{colors[g]}" stroke-width="2"/>')
                add(f'<circle cx="{x(i)}" cy="{y(v)}" r="4" fill="{colors[g]}"><title>{esc(g)} round {i}: {v:.4g} {esc(unit)}</title></circle>')
        add('</svg><small>Round number · '+esc(unit)+' · Missing rounds are not connected.</small></div>')
    cpu=cpu_label(m.get('cpu'))
    expected={(g,w,i) for g in gs for w in cfg.get('workloads',[]) for i in range(1,n+1)}
    actual={(r['governor'],r['workload'],r['round']) for r in rows}
    bg_version=(cfg.get('multitasking') or {}).get('version',2)
    if bg_version==2:
        for r in rows:
            if r['workload']==multi.WORK and 'multi_targeted_jobs' in r and r['governor'] in gs:
                path=root/f"r{r['round']:02d}-{r['governor']}-{multi.WORK}"/'workload.txt'
                multi.enrich_v2(r,path)
    targeted=(cfg.get('multitasking') or {}).get('version') in (2,3) or any('multi_targeted_jobs' in r for r in rows)
    issues=report_view.warnings(root,rows,(cfg.get('multitasking') or {}).get('version'))
    add(report_view.mast(cpu,cfg.get('profile','Unknown')))
    add(overview.render(m,rows,decisions,issues))
    add(report_view.quality(root,m,rows,decisions,expected,actual,issues))
    add(report_view.OPEN)
    add('<header><h2>Test setup</h2><div class="grid">')
    for k,v in [('CPU',cpu),('Kernel',m.get('kernel','Unknown')),('Idle driver',m.get('driver','Unknown')),('Profile',cfg.get('profile','Unknown')),('Measurements',f'{len(actual & expected)} / {len(expected)}'),('Repetitions',n),('Benchmark version',m.get('version','Unknown')),('Original governor',m.get('original_governor','Unknown'))]:add(tile(k,v))
    add('</div></header>')
    if 'nap' in gs:
        section('NAP configuration','Read-only snapshots; older runs may not contain these settings.')
        for key in ('power_profile','prewake'):
            value=m.get('nap',{}).get('/sys/devices/system/cpu/nap/'+key,'Not recorded')
            add(tile(key,value))
        checked=[r for r in rows if 'nap_config_changed' in r]
        add(tile('Configuration consistency','Changed or unreadable' if any(r['nap_config_changed'] for r in checked) else 'Unchanged at sampled boundaries' if checked and any('/sys/devices/system/cpu/nap/'+k in m.get('nap',{}) for k in ('power_profile','prewake')) else 'No recorded configuration' if checked else 'Not checked'))
        end()
    only_focus=bool(cfg.get('workloads')) and set(cfg['workloads']).issubset(focus.WORK+light.WORKS)
    if not only_focus:
        section('Governor recommendations',f'Method {method} · ' + ('Wakeup floor 2 µs · Request floor 10 µs · 5% relative tolerance' if method == 4 else 'Historical scoring · 10 µs latency floor · 5% relative tolerance'))
    scores = {}
    for name, decision in decisions.items():
        scores[name] = decision[0]
        add(decision_card(name, decision, n, method))
    if not scores and not only_focus:
        ix=next((i for i,l in enumerate(lines) if l.startswith(('Inconclusive','No comparison','No integrated'))),None)
        add('<p class="warn">'+esc(lines[ix] if ix is not None else 'No recommendation available.')+'</p>')
        if ix is not None and lines[ix+1:]:add('<details><summary>Why no recommendation?</summary><pre>'+esc('\\n'.join(lines[ix+1:]))+'</pre></details>')
    if not only_focus: end()
    add(overall_panel(scores,method,n))
    from repeatability import round_panel, round_summary
    add(round_panel(round_summary(round_scores),method))
    if 'Governor characteristics' in lines:
        section('Governor characteristics','Differences must persist across at least three paired rounds.')
        add('<div class="grid">')
        for g in gs:
            start=lines.index(g.upper(),lines.index('Governor characteristics'))
            block=[]
            for l in lines[start+1:]:
                if not l:break
                block.append(l)
            add('<div class="tile"><h3 style="color:'+colors[g]+'">'+esc(g.upper())+'</h3>')
            bucket=''
            for l in block:
                if l.startswith(('Strengths:','Weaknesses:','Comparable results:','Uncertain results:','Energy impact:')):bucket=l.split(':')[0]
                if l.startswith('  - ') and bucket in ('Strengths','Weaknesses'):
                    msg=l[4:].replace('ts_PkgWatt','package power').replace('Pkg_J_per_million_hashes','energy per work').replace('schbench_wakeup_','wakeup ').replace('schbench_request_','request ').replace('cyclic_','').replace('_us','').replace('hashes_per_s','hashes/s').replace('schbench_average_rps','requests/s')
                    add('<p><small>'+esc(bucket[:-1] if bucket=='Strengths' else 'Weakness')+' · '+esc(msg)+'</small></p>')
                if l.startswith(('Strengths:','Weaknesses:','Comparable results:','Uncertain results:','Energy impact:','Trade-off:','Battery context:')):add('<p>'+esc(l)+'</p>')
            add('<details><summary>Metric details</summary><pre>'+esc('\n'.join(block))+'</pre></details></div>')
        add('</div>');end()
    ws=list(dict.fromkeys(cfg.get('workloads',[])+[r['workload'] for r in rows]))
    if set(light.BROWSER_WORKS).issubset(ws):
        section('Background work · paired changes','Diagnostic only · '+str(n)+' paired round(s)')
        add(light_summary.background_comparison(rows,gs,n,targeted))
        end()
    for session_work in light.WORKS:
        if session_work not in ws:
            continue
        everyday=session_work in light.BROWSER_WORKS
        label='Desktop Multitasking' if session_work==multi.WORK else 'Desktop Everyday' if everyday else 'Desktop Light'
        from repeatability import table
        legacy=not everyday and cfg.get('light_version',1)==1
        sessions=[r for r in rows if r['workload']==session_work]
        paths={path.parent.name:path.parent for path in root.glob('r*/result.json')}
        for r in sessions:
            directory=paths.get(f"r{r['round']:02d}-{r['governor']}-{session_work}")
            if directory:
                light.enrich(r,directory)
            if not legacy:
                r.pop('report_equal_focus_ms',None)
                value=light_summary.equal_focus(r)
                if value is not None:
                    r['report_equal_focus_ms']=value
        section(label+' · experimental','Diagnostic only · '+str(cfg.get('light_backend','unknown'))+' input · '+str(n)+' round'+('s' if n!=1 else ''))
        if session_work==multi.WORK:
            if targeted:
                add(light_summary.coverage(sessions,gs,n,bg_version))
            else:
                add('<p>Multitasking v1 · 96 periodic jobs. Incidental overlap only.</p>')
            add('<p>Pauses describe the foreground only. Power includes the background worker.</p>')
        add(light_summary.render(sessions,gs,paths,n,legacy))
        end()
        section(label+' measurements','Medians across available rounds')
        if everyday:
            add('<p>Everyday v'+esc(str(cfg.get('everyday_version',1)))+' · '+esc(cfg.get('everyday_browser','unknown'))+' · local page in a temporary profile · 12 switches · 60 s of scheduled pauses.</p>')
            if cfg.get('everyday_toolkit') in daily.TOOLKITS:
                lang=cfg.get('everyday_language')
                label=daily.context_label(cfg['everyday_toolkit'],lang) if isinstance(lang,dict) else 'Requested toolkit: '+cfg['everyday_toolkit']
                add('<p>'+esc(label)+'</p>')
            add('<p>File operations use 128 notes (4 MiB). Each timing includes worker startup. Restore includes verification. Cache and temporary filesystem placement can affect results.</p>')
        elif legacy:
            add('<p>Version 1 · Launch detection used 50 ms polling. Two explicit switches per session. Phase energy was not recorded.</p>')
        else:
            add('<p>Version 2 · KWin activation signals and an immediate active-window check. Eight explicit switches per session.</p>')
        add('<p>Launch and focus timing end at window confirmation. Frame presentation is unmeasured. Wheel counts describe sent events.</p>')
        def light_table(headers,keys):
            def cell(g,k):
                value=med(session_work,k).get(g)
                return '—' if value is None else f'{value:.5g}'
            add('<div style="overflow-x:auto">'+table(['Governor']+headers,[[g.upper(),*[cell(g,k) for k in keys]] for g in gs])+'</div>')
        light_table(['Dolphin ms','Kate ms','Konsole ms','All switches ms','Helper CPU ms'],
                    ['light_'+app+'_launch_ms' for app in light.APPS]+['light_focus_ms','light_controller_cpu_ms'])
        if session_work==multi.WORK:
            add('<h3>Background compression · medians per session</h3>')
            light_table(['Jobs','MiB','Worker CPU ms','Elapsed work ms','Overruns'],
                        ['multi_jobs','multi_mib','multi_cpu_ms','multi_busy_ms','multi_late'])
            light_table(['During pauses ms','Outside pauses ms','Switches / 12','Launches / 4'],
                        ['multi_pause_ms','multi_active_ms','multi_focus_overlap','multi_launch_overlap'])
            if targeted:
                light_table(['Periodic jobs','Targeted jobs','Periodic ms','Targeted ms','Sync wait ms','Misses'],
                            ['multi_periodic_jobs','multi_targeted_jobs','multi_periodic_ms','multi_targeted_ms','multi_sync_ms','multi_missed'])
                add('<p>Worker durations are elapsed time. Sync wait is included in session power and excluded from launch and focus timings. An overrun means a periodic job finished after its 1.2 s slot.</p>')
            else:
                add('<p>Overlap counts include actions whose timing intersects a background job. They do not establish CPU contention. An overrun means a job finished after its one-second slot.</p>')
        if everyday:
            light_table(['Browser launch ms','To browser ms','Copy ms','Search ms','Archive ms','Restore ms'],
                        ['light_browser_launch_ms','light_focus_browser_ms']+['everyday_'+op+'_ms' for op in daily.OPERATIONS])
        light_table(['Steps','Moves','Corrections','Wheel','Pauses s','Session s','Busy %','Package W','Package J'],
                    ['light_actions','light_moves','light_corrections','light_scrolls','light_idle_s','light_duration_s','ts_Busy%','ts_PkgWatt','Pkg_energy_J'])
        if not legacy:
            light_table(['Switches','To Dolphin ms','To Kate ms','Active s','Active W','Pause W','Active J','Pause J'],
                        ['light_switches','light_focus_dolphin_ms','light_focus_kate_ms','light_active_s','light_active_W','light_pause_W','light_active_J','light_pause_J'])
            add('<p>Package counters are sampled at activity and pause boundaries. Active blocks include the short Konsole session. Pauses include any work still running. The full turbostat window also includes relay overhead.</p>')
            if any('light_active_W' not in r for r in sessions):
                add('<p class="warn">Phase energy is unavailable for one or more sessions. Medians use available readings only.</p>')
            meters=cfg.get('light_sources')
            if isinstance(meters,dict):
                add('<p>Phase meters · '+esc(light.source_label(meters))+'</p>')
            if any('ts_SysWatt' in r or 'light_psys_active_W' in r for r in sessions) or (meters or {}).get('psys'):
                add('<h3>Platform energy · PSys</h3>')
                light_table(['Session W','Session J','Active W','Pause W','Active J','Pause J'],
                            ['ts_SysWatt','Sys_energy_J','light_psys_active_W','light_psys_pause_W',
                             'light_psys_active_J','light_psys_pause_J'])
                add('<p>PSys coverage depends on the hardware. It can overlap package energy. Do not sum these counters.</p>')
                if any('light_psys_active_W' not in r for r in sessions):
                    add('<p class="warn">PSys phase readings unavailable for one or more sessions. No values are inferred from whole-session data.</p>')
        from light_report import diagnostics as light_diagnostics
        add(light_diagnostics(sessions,gs,paths,n,legacy))
        light_table(['IRQs/s','NAP prewake Δ'],['light_irq_s','light_prewake_delta'])
        add('<p>Prewake is the change in the NAP counter over the measurement including setup and cleanup. Missing or decreasing counters are omitted.</p>')
        if n>1:
            from stability import describe
            add('<h3>Round stability</h3>'+legend())
            add('<div class="grid">')
            for name,key,unit in [('Equal-app focus (ms)','report_equal_focus_ms','ms'),('All switches (ms)','light_focus_ms','ms'),('Package power (W)','ts_PkgWatt','W'),
                                  ('Interrupts per second','light_irq_s','/s'),('NAP prewake Δ','light_prewake_delta','events')]:
                trend(name,key,unit,session_work)
            add('</div>')
            schedule=[]
            for i in range(n):
                planned=gs[i%len(gs):]+gs[:i%len(gs)]
                if (i//len(gs))%2:
                    planned.reverse()
                schedule.append([i+1,' → '.join(g.upper() for g in planned)])
            add('<details><summary>Planned governor order</summary>'+table(['Round','Order'],schedule)+'</details>')
            detail=[]
            for g in gs:
                series={r['round']:r for r in sessions if r['governor']==g}
                for key,label in [('report_equal_focus_ms','Equal-app focus ms'),('light_focus_ms','All switches ms'),('ts_PkgWatt','Package W'),('light_active_W','Active W'),
                                  ('light_pause_W','Pause W'),('ts_SysWatt','PSys W'),('light_psys_active_W','PSys active W'),('light_psys_pause_W','PSys pause W'),('light_irq_s','IRQs/s'),('light_prewake_delta','Prewake Δ')]:
                    values=[series.get(i,{}).get(key) for i in range(1,n+1)]
                    if not any(finite(x) for x in values):
                        continue
                    stat=describe(key,values)
                    fmt=lambda x:f'{x:.5g}' if finite(x) else '—'
                    detail.append([g.upper(),label,*map(fmt,values),fmt(stat['mad']),stat['state'],stat['trend'] or '—'])
            add(table(['Governor','Metric',*[f'R{i}' for i in range(1,n+1)],'MAD','Spread','Trend'],detail))
            add('<p>MAD is the median absolute deviation. Bands are 2% for whole-session power (minimum 0.02 W for package power) and 5% for the other metrics shown. Variable means MAD exceeds one band. Review means the range exceeds two bands despite lower MAD. Trends require monotonic change above one band over at least three rounds. Drift alone cannot establish learning.</p>')
        for row in sessions:
            row.pop('report_equal_focus_ms',None)
        add('<p>Helper CPU excludes child processes and KWin. Setup and cleanup are outside the energy window.</p>')
        end()
    desktop_work = [w for w in ws if w in focus.WORK]
    if desktop_work:
        from repeatability import table
        section('Desktop responsiveness','Diagnostic only. The timer ends at KWin confirmation, before we can verify screen presentation.')
        add('<p>Focus mode · '+esc(cfg.get('focus_mode','legacy'))+' · '+esc(cfg.get('focus_interval','fixed'))+' pauses · Python GC '+esc(cfg.get('focus_gc','unrecorded'))+' · Desktop results do not affect the overall scores.</p>')
        add('<p>0, 50 and 100 specify CPU worker counts as a percentage of available logical CPUs. Busy shows actual activity. Each value is the median across completed rounds.</p>')
        add(legend())
        for w in desktop_work:
            add('<h3>'+esc(w)+'</h3>')
            for app in focus.APPS:
                bars(app.title()+' · Median focus',med(w,app+'_focus_median_ms'),'ms')
            def cell(g,key):
                v=med(w,key).get(g)
                return '—' if v is None else f'{v:.5g}'
            add('<div style="overflow-x:auto">'+table(['Governor','App','Samples/round','Median ms','P90 ms','P95 ms','P99 ms','Max ms'],
                [[g.upper(),a.title(),cell(g,'focus_pairs'),*[cell(g,a+'_focus_'+q+'_ms') for q in ('median','p90','p95','p99','max')]]
                 for g in gs for a in focus.APPS])+table(['Governor','Workers','Busy %','Package W','Package J','Seconds'],
                 [[g.upper(),*[cell(g,k) for k in ('desktop_workers','ts_Busy%','ts_PkgWatt','Pkg_energy_J','ts_duration_s')]] for g in gs])+'</div>')
            residency=sorted({k for r in rows if r['workload']==w for k in r if (k.startswith(('ts_CPU%c','ts_Pkg%pc')) or re.fullmatch(r'ts_(?:C[0-9]+[A-Za-z]*|POLL)%',k))})
            if residency:
                add('<details><summary>C-state residency (%)</summary><div style="overflow-x:auto">'+table(
                    ['Governor',*[k[3:] for k in residency]],[[g.upper(),*[cell(g,k) for k in residency]] for g in gs])+'</div></details>')
        add('<p>Short runs have few tail samples. P99 can equal the maximum. Compare power and elapsed time alongside energy.</p>')
        end()
    for title,metrics,subset in [
        ('Power consumption',[('ts_PkgWatt','Package power','W')],ws),
        ('Energy per unit of work',[('Pkg_J_per_million_hashes','Package energy','J/MHash')],ws),
        ('Wakeup latency',[(f'cyclic_p{q}_us',f'Cyclic P{q}','µs') for q in (50,99,99.9)]+[(f'schbench_wakeup_p{q}_us',f'Schbench P{q}','µs') for q in (50,99,99.9)],ws),
        ('Throughput and request latency',[('schbench_average_rps','Requests','/s'),('hashes_per_s','Hashes','/s'),('schbench_request_p99_us','Request P99','µs'),('schbench_request_p99.9_us','Request P99.9','µs')],ws)]:
        entries=[(w,label,unit,med(w,k)) for w in subset for k,label,unit in metrics if med(w,k)]
        if not entries:continue
        section(title,'Medians of available successful measurements; missing values shown as —. Each chart has its own scale.')
        add(legend())
        for w,label,unit,v in entries:bars(w+' · '+label,v,unit)
        end()
    if 'idle' in ws:
        section('Measurement stability','Idle measurements across repetitions; lower CPU activity generally indicates a quieter baseline.')
        add(legend());trend('Idle package power','ts_PkgWatt','W');trend('Idle CPU busy','ts_Busy%','%');end()
    from stability import analyse, panel
    try:
        add(panel(analyse([root],method,include_rounds=False)))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        add('<p class="warn">Metric stability unavailable · '+esc(exc)+'</p>')
    section('Data quality')
    if m.get('public_export'):add('<p class="muted">Reduced public export: raw logs and background diagnostics omitted.</p>')
    add('<p>'+esc(f'{len(actual & expected)} of {len(expected)} planned measurements completed.')+'</p>')
    if expected-actual:add('<p class="warn">'+esc(f'{len(expected-actual)} planned measurements missing.')+'</p>')
    if len(rows)!=len(actual):add('<p class="warn">Duplicate measurement keys detected.</p>')
    warnings=[f"Round {r['round']} · {r['governor']} · {r['workload']}: {r['warnings']}" for r in rows if r.get('warnings')]
    for r in rows:
        w=r['workload']; b=r.get('ts_Busy%')
        if w.startswith('schbench-') and finite(b) and not int(w.split('-')[1])+10<=b<=int(w.split('-')[1])+20:warnings.append(f"Round {r['round']} · {r['governor']} · {w}: CPU busy {b}% outside target")
    failures=list(root.glob('r*/attempt-*/failure.json'))
    add('<p>'+esc(f'{(m.get('archived_failed_attempts',0) if m.get('public_export') else len(failures))} archived failed attempts; not included in measurement charts.')+'</p>')
    if warnings:add('<div class="warn"><strong>Measurement warnings</strong><pre>'+esc('\n'.join(warnings))+'</pre></div>')
    else:add('<p>No warnings recorded in successful measurement rows.</p>')
    diag=root/'diagnostics.txt'
    if diag.exists():
        for l in diag.read_text().splitlines():
            if l.startswith('WARNING:'):add('<p class="warn">'+esc(l)+'</p>')
        add('<details><summary>Background diagnostics</summary><pre>'+esc(diag.read_text())+'</pre></details>')
    else:add('<p class="muted">Background diagnostics unavailable for this run.</p>')
    end()
    add('<details><summary>Technical details · C-states'+('' if only_focus else ' and full recommendation')+'</summary>')
    for w in ws:
        for k in sorted({k for r in rows for k in r if k.startswith(('ts_Pkg%','ts_CPU%')) or re.fullmatch(r'ts_(?:C[0-9]+[A-Za-z]*|POLL)%',k) or k in ('idle_above_pct','idle_below_pct')}):
            bars(w+' · '+k.removesuffix('_pct')+(' (%)' if k.endswith('_pct') else ''),med(w,k),'%',100)
    if not only_focus: add('<pre>'+esc(rec)+'</pre>')
    add('</details>')
    for name in ('summary.txt','summary-full.txt'):
        f=root/name
        if f.exists():add('<details><summary>'+esc(name)+'</summary><pre>'+esc(f.read_text())+'</pre></details>')
    add(report_view.CLOSE)
    add(f'<p class="muted">CPU package energy is not total system energy or battery life. C-state counters are diagnostic, not scored. Report generated by hC-idlebench v{RUNNER_VERSION}.</p>')
    dest=Path(output) if output else root/'report.html'
    document='<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>hC-idlebench report</title><style>'+CSS+'</style></head><body><main id="top">'+''.join(out)+'</main></body></html>'
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=dest.parent,delete=False) as f:
        tmp=Path(f.name);f.write(document)
    try:os.replace(tmp,dest)
    finally:tmp.unlink(missing_ok=True)
    return dest

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('directory');p.add_argument('--output');method_arg(p)
    a=p.parse_args()
    print(generate(a.directory,a.output or Path(a.directory)/f'report-method{a.method}.html',a.method))
