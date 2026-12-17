# SPDX-License-Identifier: GPL-3.0-only
"""Descriptive pair comparisons of aligned rounds or independent run medians."""
import csv
import json
import math
from itertools import combinations

from recommend import CORE, metric_groups
from scoring import tolerance
from repeatability import table

DIRECTION = {(w,k):d for category in metric_groups(CORE) for family in category
             for w,k,d in family}
STATES = ('Consistent lead', 'Within tolerance', 'Mixed', 'Reversal', 'Incomplete')
FIELDS = ('workload','metric','left','right','state','leader','outcomes','gaps','bands')


def compare(metrics, method):
    groups = {}
    for r in metrics:
        if r['scored'] and len(r['values']) >= 3:
            groups.setdefault((r['workload'],r['metric']),{})[r['governor']] = r['values']
    rows = []
    for (work,key), values in sorted(groups.items()):
        direction = DIRECTION[work,key]
        for a,b in combinations(sorted(values),2):
            gaps, bands, outcomes = [], [], []
            for x,y in zip(values[a],values[b],strict=True):
                if x is None or y is None:
                    gaps.append(None)
                    bands.append(None)
                    outcomes.append('?')
                    continue
                best = max(x,y) if direction > 0 else min(x,y)
                band = tolerance(key,best,method)
                gap = direction * (x-y)
                tied = abs(gap) <= band or math.isclose(abs(gap),band,rel_tol=1e-12)
                gaps.append(gap)
                bands.append(band)
                outcomes.append('=' if tied else a if gap > 0 else b)
            seen = set(outcomes)
            leader = ''
            if '?' in seen:
                state = 'Incomplete'
            elif seen == {'='}:
                state = 'Within tolerance'
            elif {a,b} <= seen:
                state = 'Reversal'
            elif '=' in seen:
                state = 'Mixed'
            else:
                state = 'Consistent lead'
                leader = outcomes[0]
            rows.append(dict(workload=work,metric=key,left=a,right=b,state=state,
                             leader=leader,outcomes=outcomes,gaps=gaps,bands=bands))
    return rows


def write(rows, output):
    with (output/'pairwise.csv').open('w',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k:json.dumps(v) if isinstance(v,list) else v for k,v in row.items()})


def panel(data, labels):
    rows = data['pairs']
    if not rows:
        return ''
    unit = 'run median' if data['runs'] > 1 else 'round'
    out = [f"<h3>Pairwise consistency · Method {data['method']}</h3>",
           f'<p>Each comparison uses the better value of the pair to set the tolerance for each {unit}. '
           'A governor name marks a lead beyond tolerance. An equals sign marks a tie and ? indicates missing data. '
           'Mixed combines ties with one leader. A reversal means both governors led at least once.</p>',
           table(STATES, [[sum(r['state']==s for r in rows) for s in STATES]])]
    for state in STATES:
        subset = [r for r in rows if r['state']==state]
        if not subset:
            continue
        out.append(f'<details><summary>{state} · {len(subset)}</summary>')
        out.append(table(['Workload','Metric','Pair','Outcomes in order','Gap (+ favours left)','Tolerance'],
            [[r['workload'],labels.get(r['metric'],r['metric'].replace('_us',' µs').replace('_',' ')),
              (r['left']+' / '+r['right']).upper(),' / '.join(r['outcomes']).upper(),
              *[' / '.join('—' if v is None else f'{v:.5g}' for v in r[k]) for k in ('gaps','bands')]]
             for r in subset]))
        out.append('</details>')
    return ''.join(out)
