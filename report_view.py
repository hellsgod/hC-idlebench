# SPDX-License-Identifier: GPL-3.0-only
"""Offline view controls and evidence for interpreting a single run."""
from collections import Counter, defaultdict
from html import escape
import json
import re

import overview
import multitasking
import light_summary
from recommend import CORE, metric_groups
from stability import describe, numeric
from repeatability import table

CSS = """
main{overflow-wrap:anywhere}
.mast{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin:0 0 18px}
.mast h1{margin:0;font-size:26px}
.mast small{display:block;margin-top:4px}
.mode{position:absolute;width:1px;height:1px;clip-path:inset(50%);overflow:hidden}
.view-switch,.expand-tools{display:flex;flex-wrap:wrap;gap:4px}
.view-switch{border:1px solid var(--border);background:var(--panel);padding:4px;border-radius:12px}
.view-switch label,.expand-tools button,.back-top{cursor:pointer;font:inherit;font-size:14px;font-weight:600;padding:9px 14px;border-radius:8px}
.expand-tools{justify-content:end;margin:0 0 12px}
.expand-tools button,.back-top{color:inherit;background:var(--panel);border:1px solid var(--border)}
#simple:checked~.mast [for=simple],#detailed:checked~.mast [for=detailed]{background:#15675e;color:white}
#simple:focus-visible~.mast [for=simple],#detailed:focus-visible~.mast [for=detailed],.expand-tools button:focus-visible{outline:3px solid #588bcc;outline-offset:2px}
#simple:checked~#full-report{display:none}
#detailed:checked~.view-hint{display:none}
.view-hint{text-align:center;font-size:14px}
.quality .checks{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(min(100%,196px),1fr));margin:14px 0}
.checks div{border-left:4px solid #74869a;background:var(--bg);padding:12px;border-radius:5px}
.checks .good{border-color:#269589}.checks .review{border-color:#cc902b}
.checks strong,.checks small{display:block}
.checks strong{font-size:17px;margin:3px 0}
.quality details{padding:12px;margin:12px 0 0}
.quality p,.checks small{font-size:14px}
.quality .scroll{margin-top:8px}
.quality ul{padding-left:22px}
.quality summary{font-weight:600}
.quality td{font-variant-numeric:tabular-nums}
.spread-row{display:grid;grid-template-columns:minmax(155px,1fr) 1.4fr 1.1fr;gap:14px;align-items:center;padding:10px 0;border-top:1px solid var(--border);font-size:14px}
.spread-row small{display:block;font-size:13px;font-variant-numeric:tabular-nums}
.spread-bar{display:flex;border-radius:4px;height:7px;margin-top:5px;overflow:hidden;background:var(--border)}
.spread-bar .low{background:#269589}.spread-bar .check{background:#dba747}.spread-bar .variable{background:#bd6571}
@media(max-width:600px){.spread-row{grid-template-columns:1fr;gap:4px}}
.quality h2{margin-bottom:6px}
.back-top{display:inline-block}
@media(max-width:560px){main{padding:10px}section,header{padding:14px}.mast{padding:6px}.view-switch{width:100%}.view-switch label{text-align:center;flex:1;padding:10px 4px}}
@media print{.mode,.view-switch,.expand-tools,.back-top,.view-hint{display:none}.checks div,.glance .tile{break-inside:avoid}}
"""

# Radio buttons work without scripts. The optional script only operates native disclosures.
def mast(cpu,profile):
    return ('<input class="mode" id="simple" type="radio" name="view" aria-controls="full-report" checked>'
            '<input class="mode" id="detailed" type="radio" name="view" aria-controls="full-report">'
            '<div class="mast"><div><h1>hC-idlebench</h1><small class="muted">'
            +escape(str(cpu))+' · '+escape(str(profile).capitalize())+'</small></div>'
            '<div class="view-switch"><label for="simple">Simple view</label>'
            '<label for="detailed">Detailed view</label></div></div>')


OPEN=('<p class="view-hint muted">Choose Detailed view above for scores, individual measurements and diagnostics.</p>'
      '<div id="full-report"><div id="tools"></div>')
CLOSE="""<a class="back-top" href="#top">Back to view selection ↑</a></div>
<script type="text/javascript">
(function () {
    const root = document.getElementById('full-report');
    const tools = document.getElementById('tools');
    tools.className = 'expand-tools';
    for (const [text, open] of [['Expand all details', true], ['Collapse all details', false]]) {
        const button = document.createElement('button');
        button.type = 'button';
        button.textContent = text;
        button.addEventListener('click', () => {
            for (const panel of root.querySelectorAll('details')) panel.open = open;
        });
        tools.appendChild(button);
    }
})();
</script>"""


def warnings(root,rows,version=None):
    messages=[]
    pre=root/'preflight.json'
    if pre.is_file():
        try:
            if json.loads(pre.read_text()).get('warnings'):
                messages.append('The preflight check flagged background activity or incomplete sampling.')
        except (ValueError,OSError,AttributeError):
            messages.append('The preflight record could not be read.')
    diag=root/'diagnostics.txt'
    if diag.is_file() and any(x.startswith('WARNING:') for x in diag.read_text().splitlines()):
        messages.append('Background activity was flagged during idle measurements.')
    for r in rows:
        if r.get('warnings'):
            messages.append('A measurement reported a warning. See Data quality in Detailed view.')
        if any(r.get(k) for k in ('power_source_changed','battery_status_changed','nap_config_changed')):
            messages.append('Power or governor settings changed during testing.')
        if r['workload']==multitasking.WORK and (r.get('multi_jobs')!=multitasking.JOBS or
                ((version in (2,3) or "multi_targeted_jobs" in r) and not light_summary.covered(r))):
            messages.append('The background workload or its overlap was incomplete.')
        if r.get('multi_late') or r.get('multi_missed') or r.get('multi_slow_sync'):
            messages.append('Check the timing of background work in Desktop Multitasking.')
        if r.get('cyclic_overflow') or (r.get('late_bursts_pct') or 0)>5:
            messages.append('Some timing samples exceeded the recording or scheduling limits.')
        match=re.fullmatch(r'schbench-(\d+)',r['workload'])
        if match:
            low=int(match[1])+10
            busy=r.get('ts_Busy%')
            if not numeric(busy) or not low<=busy<=low+10 or not r.get('schbench_percentiles_parsed'):
                messages.append('The load test missed its CPU target or lacks latency measurements.')
    return list(dict.fromkeys(messages))


def spread(rows,works,gs,n):
    """One series per workload, governor and key metric. Do not count optional diagnostics."""
    keys=defaultdict(dict)
    for family_group in metric_groups(CORE):
        for family in family_group:
            for w,k,_ in family:
                if w in works:
                    keys[w][k]='Power and energy' if k in ('ts_PkgWatt','Pkg_J_per_million_hashes') else (
                        'Latency' if k.endswith('_us') else 'Throughput')
    for w in works:
        if w in overview.LABELS:
            keys[w].update(ts_PkgWatt='Power and energy',focus='Window activation')
    index={(r['workload'],r['governor'],r['round']):r for r in rows}
    counts=defaultdict(Counter)
    for w,metrics in keys.items():
        for g in gs:
            series=[index.get((w,g,i),{}) for i in range(1,n+1)]
            for k,category in metrics.items():
                if k=='focus':
                    values=[overview.focus_value(r) if r else None for r in series]
                    metric='light_focus_ms'
                else:
                    values=[r.get(k) for r in series]
                    metric=k
                valid=[v if numeric(v) and (v>0 or (k.endswith('_us') and v==0)) else None for v in values]
                counts[category][describe(metric,valid)['state']]+=1
    return counts


def card(label,value,note,style=''):
    return (f'<div class="{style}"><small>{escape(label)}</small><strong>{escape(value)}</strong>'
            f'<small>{escape(note)}</small></div>')


def quality(root,m,rows,decisions,expected,actual,issues):
    cfg=m['config']
    n=cfg['rounds']
    works=cfg.get('workloads',[])
    total=len(expected)
    done=len(actual & expected)
    complete=bool(total) and expected==actual and len(rows)==total
    comparable=len(set(m['governors']))>1
    failed=m.get('archived_failed_attempts',0) if m.get('public_export') else len(list(root.glob('r*/attempt-*/failure.json')))
    notes=list(issues)
    if not complete:
        notes.append('Check for missing, unexpected or duplicate measurements before interpreting the results.')
    if set(CORE)<=set(works) and comparable and not decisions:
        notes.append('The full synthetic comparison did not pass the scoring checks.')
    if not comparable:
        notes.append('A single governor cannot establish a relative advantage.')
    counts=spread(rows,works,m['governors'],n) if complete else {}
    summary=sum(counts.values(),Counter())
    missing=summary['Incomplete']
    if missing:
        notes.append(f'{missing} key measurement series lack valid readings. Interpret only the available metrics.')
    if notes:
        level='Review needed'
    elif n<3:
        level='Preliminary'
    else:
        level='Repeated measurements'
    body='<section class="quality"><h2>Measurement quality</h2><p>'+level+' · One benchmark run</p><div class="checks">'
    body+=card('Completion',f'{done} / {total}', 'Planned measurements recorded' if complete else 'Check the measurement list',
               'good' if complete else 'review')
    body+=card('Repetitions',str(n)+' planned' if not complete else str(n)+(' round' if n==1 else ' rounds'),
               'Within this run' if n>=3 else 'At least three rounds help assess variation', 'good' if complete and n>=3 else '')
    body+=card('Checks','Review needed' if notes else 'No flags found',
               'See notes below' if notes else ('Available records only' if m.get('public_export') else 'Recorded checks only'),
               'review' if notes else 'good')
    body+='</div>'
    if notes:
        body+='<ul class="warn">'+''.join('<li>'+escape(note)+'</li>' for note in notes)+'</ul>'
    if failed:
        body+='<p>'+escape(str(failed))+' archived failed attempt(s) excluded. Successful measurements are shown.</p>'
    if complete and n>=3 and counts:
        body+='<h3>How much did the results vary?</h3>'
        body+='<p class="muted">Each series follows one measurement for one governor and workload. A longer green segment means more series stayed close across rounds.</p>'
        breakdown=[]
        for name,c in sorted(counts.items()):
            total_series=sum(c.values())
            low=c['Low spread']
            if c['Incomplete']:
                label='Incomplete readings'
            elif c['Variable']:
                label='Varied across rounds'
            elif c['Review']:
                label='Check individual rounds'
            else:
                label='Low variation'
            bars=''.join(f'<span class="{cls}" style="width:{100*c[state]/total_series:.5f}%"></span>'
                         for cls,state in [('low','Low spread'),('check','Review'),('variable','Variable')])
            body+=(f'<div class="spread-row"><strong>{name}</strong><span>{label}</span><div>'
                   f'<small>{low} of {total_series} with low variation</small>'
                   f'<div class="spread-bar" aria-hidden="true">{bars}</div></div></div>')
            breakdown.append([name,low,c['Review'],c['Variable'],c['Incomplete']])
        body+=('<details><summary>How to read variation</summary>'
               +table(['Group','Low variation','Check','Variable','Missing'],breakdown)
               +'<p>Green shows low variation, amber flags individual rounds, red shows wider typical variation and grey marks missing readings. '
               'This summary checks the main synthetic metrics and desktop activation and package power. '
               'Activation combines the median times for each application with equal weight. '
               'The same spread rules apply as in Metric stability. A large range can flag a single unusual round even when typical values are close. '
               'Low variation does not establish a winner.</p></details>')
    elif n<3:
        body+='<p>Too few rounds to judge variation.</p>'
    else:
        body+='<p>Variation unavailable for this selection.</p>'
    body+='<p class="muted">Independent runs have not been compared here. Use Stability analysis to check reproducibility.</p>'
    if m.get('public_export'):
        body+='<p class="muted">Reduced export · Raw logs and background diagnostics are omitted.</p>'
    return body+'</section>'
