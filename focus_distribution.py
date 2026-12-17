# SPDX-License-Identifier: GPL-3.0-only
"""Raw desktop focus distributions. Never used for scoring."""
from html import escape
from statistics import median
import json
import math
from repeatability import table
from desktop import APPS

LIMIT = 6
BINS = 48  # quarter milliseconds plus an overflow bin


def collect(root, manifest, record, row):
    if manifest.get('public_export') or not record['governor'].isalnum():
        return None
    folder = 'r{round:02d}-{governor}-{workload}'.format(**record)
    try:
        data = json.loads((root/folder/'workload.txt').read_text())
        samples = {}
        for app in APPS:
            values = data[app]
            if (not isinstance(values,list) or not values or len(values)!=row['focus_pairs']
                    or not all(type(t) in (float,int) and 0<t<30000 for t in values)
                    or median(values)!=row[app+'_focus_median_ms']
                    or max(values)!=row[app+'_focus_max_ms']):
                return None
            bins = [0]*(BINS+1)
            for t in values:
                bins[min(int(t*4),BINS)] += 1
            samples[app] = dict(bins=bins,above=sum(t>LIMIT for t in values))
        samples['slow'] = [i for i,t in enumerate(v for pair in zip(data['kate'],data['dolphin']) for v in pair) if t>LIMIT]
        if record.get('gc_mode') in ('trace','disabled'):
            from focus_gc import analyse
            try:
                record['gc']=analyse(data.get('trace'),data,record['gc_mode'])
            except ValueError:
                record['gc']=None
        return samples
    except (OSError,KeyError,TypeError,ValueError):
        return None


def chart(bins):
    peak = max(bins)
    size = sum(bins)
    out = ['<svg viewBox="0 0 784 154" style="width:100%;min-width:470px" role="img" aria-label="Focus latency histogram in milliseconds">',
           '<g fill="currentColor" font-size="13">']
    for i in range(0,BINS+1,8):
        x = 20+15*i
        out.append(f'<path d="M{x} 27v101" stroke="currentColor" opacity=".15"/>'
                   f'<text x="{x}" y="146" text-anchor="middle">{i//4}{"+" if i==BINS else ""}</text>')
    out.append(f'<text x="20" y="17">Peak bin · {peak} of {size} switches</text></g>')
    for i,count in enumerate(bins):
        if count:
            height = max(1,100*count/peak)
            label = f'{i/4:g}–{(i+1)/4:g}' if i<BINS else '≥12'
            color = '#69b9f7' if i<4*LIMIT else '#efb95c'
            out.append(f'<rect x="{20+15*i}" width="13" height="{height:.2f}" y="{128-height:.2f}" fill="{color}">'
                       f'<title>{label} ms · {count} ({100*count/size:.2f}%)</title></rect>')
    return ''.join(out)+'</svg>'


def panel(records):
    if not records:
        return ''
    out = ['<h3>Focus latency distribution</h3>',
           '<p>Each chart pools Kate and Dolphin across governors and rounds for one run and load. '
           'Bins span 0.25 ms, with values ≥12 ms grouped at the right. Each chart scales to its highest bin. '
           'The table counts switches strictly above 6 ms. This diagnostic threshold separates the two groups seen on the test desktop. '
           'It is neither a performance target nor a scoring rule.</p>']
    for run,work in sorted({(r['run'],r['workload']) for r in records}):
        group = [r for r in records if (r['run'],r['workload'])==(run,work)]
        valid = [r for r in group if r.get('distribution')]
        out.append(f'<h4>Run {run} · {escape(work)}</h4>')
        if len(valid)!=len(group):
            out.append(f'<p>Raw samples available and consistent for {len(valid)} of {len(group)} measurements.</p>')
        if not valid:
            continue
        def counts(subset, apps):
            entries = [r['distribution'][app] for r in subset for app in apps]
            bins = list(map(sum,zip(*(e['bins'] for e in entries))))
            n,slow = sum(bins),sum(e['above'] for e in entries)
            return bins, f'{slow} / {n} ({100*slow/n:.2f}%)'
        bins,total = counts(valid,APPS)
        out.append(f'<strong>Above 6 ms · {total}</strong><div class="scroll">'+chart(bins)+'</div>')
        rows = []
        for g in sorted({r['governor'] for r in valid}):
            subset = [r for r in valid if r['governor']==g]
            rows.append([g.upper(),*[counts(subset,a)[1] for a in [('kate',),('dolphin',),APPS]]])
        out.append(table(['Governor','Kate >6 ms','Dolphin >6 ms','Combined'],rows))
        out.append('<details><summary>Switch positions above 6 ms</summary><p>Positions start at 1. Odd positions are Kate, even positions are Dolphin. Each row starts a new measurement.</p>')
        for r in valid:
            indices = r['distribution']['slow']
            n = 2*sum(r['distribution']['kate']['bins'])
            out.append(f'<div>R{r["round"]} · {escape(r["governor"].upper())} · {len(indices)} / {n}</div>'
                       '<svg viewBox="0 0 960 18" style="width:100%;background:#80808026" role="img" aria-label="Slow switch positions">')
            out.extend(f'<rect x="{960*i/n:.2f}" width="2" height="18" fill="#efb95c"><title>#{i+1}</title></rect>' for i in indices)
            out.append('</svg>')
        out.append('</details>')
    return ''.join(out)
