#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Offline HTML report. Uses the existing recommendation engine unchanged."""
import argparse, html, json, math, re, statistics, tempfile, os
from pathlib import Path
from scoring import DEFAULT_METHOD, method_arg
from recommend import evaluate, load
import desktop as focus

def esc(x): return html.escape(str(x), quote=True)
def finite(x): return isinstance(x,(int,float)) and math.isfinite(x)
COLORS=['#5684b8','#c18a32','#388d79','#9365b8','#bd6571']
CSS="""*{box-sizing:border-box} :root{color-scheme:light dark;--bg:#f5f7fa;--panel:#fff;--ink:#202b38;--muted:#526273;--border:#dce2e9} @media(prefers-color-scheme:dark){:root{--bg:#15191f;--panel:#20262e;--ink:#e6edf5;--muted:#aab8c8;--border:#3c4653}} body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,sans-serif} main{max-width:1050px;margin:auto;padding:28px 18px} header,section,details{background:var(--panel);border:1px solid var(--border);border-radius:12px;padding:20px;margin:0 0 18px} h1,h2,h3{line-height:1.2;margin:0 0 12px} h1{font-size:32px} h2{font-size:22px} h3{font-size:16px} p{margin:8px 0} .muted,small{color:var(--muted)} .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px} .tile{border:1px solid var(--border);border-radius:8px;padding:12px;min-width:0;overflow-wrap:anywhere} .barrow{display:grid;grid-template-columns:75px 1fr 100px;gap:8px;align-items:center;margin:5px 0} .track{background:var(--bg);height:17px;border-radius:4px;overflow:hidden} .fill{height:100%;border-radius:4px} .num{text-align:right;font-variant-numeric:tabular-nums} .metric{margin:15px 0;break-inside:avoid} .legend{display:flex;gap:15px;flex-wrap:wrap} .dot{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:5px} svg{width:100%;height:auto;color:var(--muted)} pre{white-space:pre-wrap;overflow-wrap:anywhere;font:12px/1.5 monospace} summary{cursor:pointer;font-weight:600} .warn{border-left:4px solid #c18a32;padding-left:12px} table{border-collapse:collapse;width:100%;font-size:13px} td,th{padding:6px;border-bottom:1px solid var(--border);text-align:left} .scroll{overflow-x:auto} @media print{:root{color-scheme:light;--bg:#fff;--panel:#fff;--ink:#111;--muted:#444;--border:#ccc} main{padding:0} section{break-inside:auto} .tile,.metric{break-inside:avoid} *{print-color-adjust:exact}} @media(max-width:480px){.barrow{grid-template-columns:55px 1fr 78px} main{padding:10px} section,header,details{padding:12px}}"""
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
    def trend(title,key,unit):
        vals={g:{r['round']:r[key] for r in rows if r.get('governor')==g and r.get('workload')=='idle' and finite(r.get(key))} for g in gs}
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
    cpu=re.search(r'^model name\s*:\s*(.+)$',str(m.get('cpu','')),re.M)
    expected={(g,w,i) for g in gs for w in cfg.get('workloads',[]) for i in range(1,n+1)}
    actual={(r['governor'],r['workload'],r['round']) for r in rows}
    add('<header><h1>hC-idlebench</h1><p class="muted">Your hardware. Your workload. Your kernel.</p><div class="grid">')
    for k,v in [('CPU',cpu.group(1) if cpu else 'Unknown'),('Kernel',m.get('kernel','Unknown')),('Idle driver',m.get('driver','Unknown')),('Profile',cfg.get('profile','Unknown')),('Measurements',f'{len(actual & expected)} / {len(expected)}'),('Repetitions',n),('Benchmark version',m.get('version','Unknown')),('Original governor',m.get('original_governor','Unknown'))]:add(tile(k,v))
    add('</div></header>')
    if 'nap' in gs:
        section('NAP configuration','Read-only snapshots; older runs may not contain these settings.')
        for key in ('power_profile','prewake'):
            value=m.get('nap',{}).get('/sys/devices/system/cpu/nap/'+key,'Not recorded')
            add(tile(key,value))
        checked=[r for r in rows if 'nap_config_changed' in r]
        add(tile('Configuration consistency','Changed or unreadable' if any(r['nap_config_changed'] for r in checked) else 'Unchanged at sampled boundaries' if checked and any('/sys/devices/system/cpu/nap/'+k in m.get('nap',{}) for k in ('power_profile','prewake')) else 'No recorded configuration' if checked else 'Not checked'))
        end()
    only_focus=bool(cfg.get('workloads')) and set(cfg['workloads']).issubset(focus.WORK)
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
    add('<p class="muted">CPU package energy is not total system energy or battery life. C-state counters are diagnostic, not scored. Report generated by hC-idlebench v1.4.0.</p>')
    dest=Path(output) if output else root/'report.html'
    document='<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>hC-idlebench report</title><style>'+CSS+'</style></head><body><main>'+''.join(out)+'</main></body></html>'
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=dest.parent,delete=False) as f:
        tmp=Path(f.name);f.write(document)
    try:os.replace(tmp,dest)
    finally:tmp.unlink(missing_ok=True)
    return dest

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('directory');p.add_argument('--output');method_arg(p)
    a=p.parse_args()
    print(generate(a.directory,a.output or Path(a.directory)/f'report-method{a.method}.html',a.method))
