# SPDX-License-Identifier: GPL-3.0-only
"""Independent run decisions and cyclictest tail diagnostics."""
import csv
import tempfile
from html import escape
from pathlib import Path
from statistics import median

from recommend import PROFILES, SETS, evaluate, metric_groups

LIMITS = (2, 5, 10, 20, 50, 100, 250, 500, 1000)


def inputs(profile):
    workloads = SETS.get(profile, [])
    return {(w, k) for category in metric_groups(workloads) for family in category
            for w, k, _ in family if w in workloads}


def histogram(path, row):
    """Strictly greater than each limit, aggregated across CPUs for one measurement."""
    if not path.is_file() or row.get('cyclic_overflow'):
        return None
    above = {n:0 for n in LIMITS}
    count = 0
    active = False
    with path.open(errors='replace') as stream:
        for line in stream:
            if line.strip() == '# Histogram':
                active = True
                continue
            if not active:
                continue
            if line.startswith('#'):
                break
            cols = line.split()
            if not cols:
                continue
            if len(cols)<2 or not all(col.isdecimal() for col in cols):
                return None
            bucket = int(cols[0])
            samples = sum(map(int,cols[1:]))
            count += samples
            for limit in LIMITS:
                if bucket <= limit:
                    break
                above[limit] += samples
    if not count or count != row.get('cyclic_samples',count):
        return None
    return dict(samples=count, above=above)


def distributions(roots, runs):
    records = []
    for i,(root,run) in enumerate(zip(roots,runs),1):
        if run[0].get('public_export'):
            continue
        for (g,w,n),row in sorted(run[1].items()):
            if not w.startswith('cyclic-') or not g.isalnum() or not w[7:].isdigit():
                continue
            sample = histogram(root/f'r{n:02d}-{g}-{w}'/'workload.txt',row)
            if sample:
                records.append(dict(run=i,round=n,workload=w,governor=g,**sample))
    return records


def ranking(scores):
    return ' > '.join(' = '.join(sorted(g.upper() for g,v in scores.items() if v==score))
                      for score in sorted(set(scores.values()), reverse=True))


def summary(roots, method, rounds):
    decisions = []
    with tempfile.TemporaryDirectory() as tmp:
        for root in roots:
            result = {}
            evaluate(root,output=Path(tmp)/'scores.txt',method=method,decisions=result)
            if not result:
                return {}
            decisions.append(result)
    profiles = {}
    for name in PROFILES:
        scores = [d[name][0] for d in decisions]
        orders = [ranking(s) for s in scores]
        choices = [sorted(d[name][1]) for d in decisions]
        stats = {}
        for g in scores[0]:
            values = [s[g] for s in scores]
            mid = median(values)
            stats[g] = dict(values=values,median=mid,spread=max(values)-min(values),
                            mad=median(abs(v-mid) for v in values))
        profiles[name] = dict(scores=stats,rankings=orders,alternatives=choices,
                              same_order=len(set(orders))==1,
                              same_options=all(v==choices[0] for v in choices),
                              preliminary=rounds<3)
    return profiles


def table(head,rows):
    def cells(tag,items):
        return '<tr>'+''.join(f'<{tag}>{escape(str(item))}</{tag}>' for item in items)+'</tr>'
    return ('<div class="scroll"><table><thead>'+cells('th',head)+'</thead><tbody>'
            +''.join(cells('td',r) for r in rows)+'</tbody></table></div>')


def score_panel(data):
    profiles = data['profiles']
    if data['runs']==1:
        return ''
    if not profiles:
        return '<p>Score comparison unavailable. Check individual run quality and workload coverage.</p>'
    label = 'Preliminary options' if data['rounds']<3 else 'Recommendation or alternatives'
    out = [f"<h3>Score stability · Method {data['method']}</h3>"]
    if data['rounds']<3:
        out.append('<p>These are preliminary outcomes from separate short runs. Combining them does not produce a recommendation.</p>')
    if data['excluded']:
        out.append('<p class="warn">Full scores include workloads excluded from the metric comparison. Interpret the scores separately.</p>')
    out.append('<p>Rankings use unrounded points. Options ignore ordering. A change in first place can leave the same governors within tolerance.</p>')
    runs = [f'Run {i+1}' for i in range(data['runs'])]
    for name,profile in profiles.items():
        order = 'unchanged' if profile['same_order'] else 'changed'
        decision = 'unchanged' if profile['same_options'] else 'changed'
        out.append(f'<article class="tile"><h3>{escape(name)}</h3><p>Ranking {order} · {label} {decision}</p>')
        out.append(table(['Run','Ranking',label],[(r,k,', '.join(g.upper() for g in options))
                      for r,k,options in zip(runs,profile['rankings'],profile['alternatives'])]))
        out.append(table(['Governor',*runs,'Median','MAD','Range'],
                    [[g.upper(),*(f'{v:.2f}' for v in [*s['values'],s['median'],s['mad'],s['spread']])]
                     for g,s in profile['scores'].items()]))
        out.append('</article>')
    return ''.join(out)


def tail_panel(records):
    if not records:
        return ''
    out = ['<details><summary>Cyclictest · Wakeups above each threshold</summary>',
           '<p>Percentage of samples strictly above each threshold in µs, pooled across CPUs within each measurement. Columns overlap. These thresholds are diagnostic only.</p>']
    for work in sorted({r['workload'] for r in records}):
        rows = []
        for r in records:
            if r['workload']!=work:
                continue
            rows.append([r['run'],r['round'],r['governor'].upper(),r['samples'],
                         *(f'{100*v/r["samples"]:.4f}%' for v in r['above'].values())])
        out.append('<h3>'+escape(work)+'</h3>')
        out.append(table(['Run','Round','Governor','Samples',*(f'> {n} µs' for n in LIMITS)],rows))
    return ''.join(out)+'</details>'


def extra_csv(data, output):
    with (output/'scores.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['method','priority','run','governor','points','median','mad','range','ranking','options','preliminary','excluded_from_metrics'])
        for name,p in data['profiles'].items():
            for g,stats in p['scores'].items():
                for i,v in enumerate(stats['values']):
                    writer.writerow([data['method'],name,i+1,g,v,stats['median'],stats['mad'],stats['spread'],
                                     p['rankings'][i],','.join(p['alternatives'][i]),p['preliminary'],','.join(data['excluded'])])
    with (output/'cyclic-thresholds.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['run','round','governor','workload','threshold_us','samples','above_count','above_pct'])
        for r in data['distributions']:
            for n,v in r['above'].items():
                writer.writerow([r['run'],r['round'],r['governor'],r['workload'],n,r['samples'],v,100*v/r['samples']])


def round_summary(scores):
    """Count exact first-place sets and complete orders before display rounding."""
    from collections import Counter
    profiles = {}
    for priority, observations in scores.items():
        if len(observations) < 3:
            continue
        rows = []
        for points in observations:
            top, second = sorted(points.values(), reverse=True)[:2]
            leaders = sorted(g for g,v in points.items() if v == top)
            rows.append(dict(scores=points,leaders=leaders,ranking=ranking(points),
                             gap=top-second,deficits={g:top-v for g,v in points.items()}))
        first = Counter(' = '.join(g.upper() for g in r['leaders']) for r in rows)
        orders = Counter(r['ranking'] for r in rows)
        profiles[priority] = dict(rounds=rows,first_counts=dict(first),ranking_counts=dict(orders),
                                  same_leaders=len(first)==1,same_order=len(orders)==1)
    return profiles


def counts_text(counts):
    n = sum(counts.values())
    return ' · '.join(f'{key} {count}/{n}' for key,count in
                      sorted(counts.items(),key=lambda x:(-x[1],x[0])))


def round_panel(profiles, method):
    if not profiles:
        return ''
    n = len(next(iter(profiles.values()))['rounds'])
    rows = []
    details = []
    for name,p in profiles.items():
        rounds = p['rounds']
        leaders = [' = '.join(g.upper() for g in r['leaders']) for r in rounds]
        rows.append([name,*leaders,counts_text(p['first_counts']),
                     'Unchanged' if p['same_order'] else f"{len(p['ranking_counts'])} orders"])
        governors = list(rounds[0]['scores'])
        details.append('<details><summary>'+escape(name)+' · Scores and gaps</summary>')
        details.append('<p>Full rankings · '+escape(counts_text(p['ranking_counts']))+'</p>')
        details.append(table(['Round','Ranking',*[g.upper() for g in governors],'First − second'],
            [[i,r['ranking'],*[f"{r['scores'][g]:.2f}" for g in governors],f"{r['gap']:.2f}"]
             for i,r in enumerate(rounds,1)]))
        details.append('</details>')
    return ('<section class="stability"><h2>Round consistency</h2>'
            f'<p>Method {method} · {n} rounds in one run. Each column shows who scored highest. '
            'An equals sign marks a shared first place. Counts use unrounded scores.</p>' +
            table(['Priority',*[f'R{i}' for i in range(1,n+1)],'Leader consistency','Full ranking'],rows) +
            '<p>Even a lead in every round can be too small for a recommendation. '
            'The overall score uses the median of each metric across rounds.</p>' +
            ''.join(details)+'</section>')


def round_csv(profiles, method, output):
    with (output/'round-scores.csv').open('w',newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['method','priority','round','governor','points','gap_to_first',
                         'first_minus_second','leaders','ranking'])
        for name,p in profiles.items():
            for i,r in enumerate(p['rounds'],1):
                for g,v in r['scores'].items():
                    writer.writerow([method,name,i,g,v,r['deficits'][g],r['gap'],
                                     ','.join(r['leaders']),r['ranking']])
