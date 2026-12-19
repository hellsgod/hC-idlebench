#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Inspect repeated measurements or compare independent runs of the same setup."""
import argparse
import pairwise
import desktop_drift as drift
import desktop as focus
import desktop_light as light
import everyday as daily
import multitasking as background
import csv
import hashlib
import html
import json
import math
from collections import Counter
from pathlib import Path
from statistics import median

from scoring import tolerance, method_arg, DEFAULT_METHOD
import repeatability as rep

PERCENTILES = (50, 90, 95, 99, 99.9)
LATENCIES = {f'{prefix}_p{q}_us' for prefix in ('cyclic','schbench_wakeup','schbench_request')
             for q in PERCENTILES}
METRICS = LATENCIES | {'ts_PkgWatt','ts_Busy%','Pkg_J_per_million_hashes',
                       'schbench_average_rps','hashes_per_s','ts_PkgTmp',
                       'Tctl_after_C','Package0_after_C','race_total_work_s','hackbench_s'}
METRICS |= focus.FOCUS
TEMP = {'ts_PkgTmp','Tctl_after_C','Package0_after_C'}
ORDER = ['Variable','Review','Incomplete','Low spread','Insufficient']
LABEL = {'ts_PkgWatt':'Package W','ts_Busy%':'Busy %','ts_PkgTmp':'Package °C (turbostat)',
         'Tctl_after_C':'Tctl °C (after)','Package0_after_C':'Package 0 °C (after)',
         'Pkg_J_per_million_hashes':'J/MHash','hashes_per_s':'Hashes/s','schbench_average_rps':'Requests/s'}


def read(path):
    return json.loads(path.read_text())


def numeric(x):
    return type(x) in (int, float) and math.isfinite(x)


def band(metric, center):
    if metric in focus.FOCUS or metric in light.METRICS or metric in daily.METRICS or metric in background.METRICS:
        return .05*center
    if metric in TEMP:
        return 3
    if metric == 'ts_Busy%':
        return max(.1, .05 * center)
    return tolerance(metric, center, 4)


def describe(metric, values):
    valid = [x for x in values if numeric(x)]
    result = dict(values=values, n=len(valid), median=None, mad=None, spread=None,
                  spread_pct=None, band=None, trend='', state='Incomplete')
    if not valid:
        return result
    center = median(valid)
    width = max(valid) - min(valid)
    mad = median(abs(v-center) for v in valid)
    limit = band(metric, center)
    result.update(median=center, band=limit)
    if len(valid) >= 2:
        result.update(mad=mad, spread=width,
                      spread_pct=100*width/abs(center) if center and metric not in TEMP else None)
    if len(valid) != len(values):
        return result
    if len(valid) < 3:
        result['state'] = 'Insufficient'
        return result
    result['state'] = ('Variable' if mad > limit else
                       'Review' if width > 2*limit else 'Low spread')
    # Descriptive order check only. No assumption about elapsed time between runs.
    if width > limit:
        if valid == sorted(valid):
            result['trend'] = 'Rising'
        elif valid == sorted(valid, reverse=True):
            result['trend'] = 'Falling'
    return result


def temperature(path):
    if not path.exists():
        return {}
    after = read(path).get('after', {})
    for key, label in after.items():
        if not key.endswith('_label'):
            continue
        chip = after.get(key.rsplit('/',1)[0]+'/name')
        name = {('k10temp','Tctl'):'Tctl_after_C',
                ('coretemp','Package id 0'):'Package0_after_C'}.get((chip,label))
        if name:
            try:
                value = float(after[key[:-6]+'_input']) / 1000
                if -40 <= value <= 150:
                    return {name:value}
            except (ValueError, TypeError, KeyError):
                pass
    return {}


def collect(root):
    manifest = read(root/'manifest.json')
    cfg = manifest['config']
    expected = {(g,w,i) for g in manifest['governors'] for w in cfg['workloads']
                for i in range(1,cfg['rounds']+1)}
    rows, supplies, notes = {}, set(), set()
    fingerprint = hashlib.sha256()
    for path in sorted(root.glob('r*/result.json')):
        r = read(path)
        key = r['governor'], r['workload'], r['round']
        if key in rows or key not in expected:
            raise ValueError(f'Duplicate or unexpected measurement {key}')
        fingerprint.update(json.dumps(r,sort_keys=True).encode())
        if not manifest.get('public_export') and not numeric(r.get('ts_PkgTmp')):
            r.update(temperature(path.with_name('thermal.json')))
        light.enrich(r,path.parent)
        rows[key] = r
        if key[1].startswith('schbench-'):
            target = int(key[1].rsplit('-',1)[1])
            busy = r.get('ts_Busy%')
            if not numeric(busy) or not target+10 <= busy <= target+20 or not r.get('schbench_percentiles_parsed'):
                notes.add('Schbench outside target or missing percentiles.')
        if r.get('warnings'):
            notes.add('Measurement warnings recorded. Inspect the original run.')
        if any(r.get(k) for k in ('nap_config_changed','power_source_changed','battery_status_changed','cyclic_overflow')):
            notes.add('Configuration, power state or histogram quality changed.')
        power = path.with_name('power-samples.json')
        if power.is_file():
            samples = read(power)
            if not samples:
                supplies.add(None)
            for sample in samples:
                supplies.add(tuple(sorted((k,v) for k,v in sample.items()
                                          if k.endswith(('/online','/status')))))
        else:
            supplies.add(None)
    if not rows:
        raise ValueError('No completed measurements')
    if len(rows) != len(expected):
        notes.add(f'{len(expected)-len(rows)} missing measurements.')
    if len(supplies)>1:
        notes.add('Power supply evidence varies across measurements.')
    if (root/'preflight.json').exists() and read(root/'preflight.json').get('warnings'):
        notes.add('Preflight reported background activity.')
    if any(root.glob('r*/attempt-*/failure.json')):
        notes.add('Archived failed attempts excluded.')
    return manifest,rows,supplies,notes,fingerprint.hexdigest()


def controls(root, manifest):
    keys = ('cpu','kernel','driver','cmdline','power_policy','states','nap','system_battery',
            'governors','original_governor','version')
    if manifest.get('public_export') or any(k not in manifest for k in keys):
        raise ValueError('A/A needs full raw runs with system metadata')
    if '[unreadable]' in manifest['nap'].values():
        raise ValueError('Unreadable NAP configuration')
    out = {k:manifest[k] for k in keys}
    cfg = manifest['config'].copy()
    cfg.pop('reference',None)
    # Calibration readings vary. The selected arguments must match.
    sch = cfg.pop('schbench_calibration',{})
    if any(w.startswith('schbench-') for w in cfg['workloads']):
        if not sch.get('target_met') or not sch.get('args'):
            raise ValueError('Invalid schbench calibration')
        out['schbench args'] = sch['args']
    cfg.pop('race_calibration',None)
    out['configuration'] = cfg
    hashes = manifest.get('binary_sha256')
    if hashes is not None:
        needed = {'python','turbostat'}
        if set(light.WORKS).intersection(cfg['workloads']):
            needed.update(light.TOOLS)
            if set(light.BROWSER_WORKS).intersection(cfg['workloads']):
                needed.add(cfg.get('everyday_browser'))
                if manifest['version']=='1.6.0-rc1':
                    needed.add('dbus-run-session')
        if set(cfg['workloads']).intersection(focus.WORK):
            needed.update(focus.APPS)
        if any(w.startswith('schbench-') for w in cfg['workloads']):
            needed.add('schbench')
        if any(w.startswith('cyclic-') for w in cfg['workloads']):
            needed.add('cyclictest')
        if 'hackbench' in cfg['workloads']:
            needed.add('hackbench')
        if 'video' in cfg['workloads']:
            needed.add('mpv')
        if not isinstance(hashes,dict) or not needed.issubset(hashes) or any(
            not isinstance(h,str) or len(h)!=64 or set(h)-set('0123456789abcdef') for h in hashes.values()):
            raise ValueError('Missing or invalid tool hashes')
    elif manifest['version'] in ('1.3.0-rc2','1.3.0-rc3','1.3.0-rc4','1.3.0-rc5','1.3.0','1.4.0-rc1','1.4.0-rc2','1.4.0-rc3','1.4.0-rc4','1.4.0-rc5','1.4.0-rc6','1.4.0-rc7','1.4.0-rc8','1.4.0-rc9','1.4.0','1.5.0-rc1','1.5.0-rc2','1.5.0-rc3','1.5.0-rc4','1.5.0','1.6.0-rc1','1.6.0-rc2','1.6.0-rc3','1.6.0-rc4','1.6.0-rc5','1.6.0-rc6','1.6.0','1.7.0-rc1','1.7.0-rc2','1.7.0-rc3','1.7.0','1.8.0-rc1','1.8.0-rc2','1.8.0-rc3','1.8.0-rc4','1.8.0'):
        raise ValueError('Missing tool hashes')
    out['binary_sha256'] = hashes
    out['tools'] = None if hashes else read(root/'tool-versions.json')
    return out


def analyse(roots, method=DEFAULT_METHOD, *, include_rounds=True):
    roots = [Path(p) for p in roots]
    if len(roots) == 2 or not roots:
        raise ValueError('Use one run or at least three independent runs for A/A')
    multi = len(roots)>1
    runs = [collect(p) for p in roots]
    manifest = runs[0][0]
    cfg = manifest['config']
    rounds = cfg['rounds']
    notes = sorted(set.union(*(run[3] for run in runs)))
    if multi:
        if len({run[4] for run in runs}) != len(runs):
            raise ValueError('Repeated input or identical measurement data')
        if rounds == 1 and len(manifest['governors']) > 1:
            notes.append('All runs use the same governor order (' + ' → '.join(manifest['governors']) +
                         '). Warm-up or drift may systematically favour one position.')
        baseline = controls(roots[0],manifest)
        for i,(path,(m,rows,power,warnings,_)) in enumerate(zip(roots,runs),1):
            other = controls(path,m)
            diff = [key for key in baseline if baseline[key]!=other.get(key)]
            if diff:
                raise ValueError(f'Run {i} differs in ' + ', '.join(diff))
            for (_,work,_), row in rows.items():
                if work in focus.WORK and (row.get('desktop_workers') != cfg.get('desktop_workers',{}).get(work)
                        or row.get('focus_pairs') != focus.pairs(cfg['duration'])
                        or not all(numeric(row.get(k)) and row[k]>0 for k in focus.FOCUS)):
                    raise ValueError(f'Run {i} has inconsistent desktop focus data')
            if len(power)!=1 or None in power or power!=runs[0][2] or (m['system_battery'] and not any(power)):
                raise ValueError(f'Run {i} has missing or inconsistent power evidence')
            if len(rows)!=len(m['governors'])*len(cfg['workloads'])*rounds:
                raise ValueError(f'Run {i} is incomplete')
            if any(note.startswith('Schbench outside') for note in warnings):
                raise ValueError(f'Run {i} failed schbench quality checks')
            if any(any(r.get(k) for k in ('nap_config_changed','power_source_changed','battery_status_changed','cyclic_overflow'))
                   for r in rows.values()):
                raise ValueError(f'Run {i} has a power, NAP or histogram quality failure')
        if not baseline['binary_sha256']:
            notes.append('Legacy runs lack binary hashes. Only recorded tool output could be compared.')
        if 'unrecognized option' in str(baseline['tools']):
            notes.append('At least one tool did not report its version. Verify the installed builds manually.')
        notes.append('Verify the same physical machine and independent runs. Columns follow input order.')
    if set(cfg['workloads']).intersection(focus.WORK):
        notes.append('Desktop focus metrics use a provisional 5% spread band. They do not change scores. Focus confirmation excludes display presentation.')
    if not multi and 'random' in cfg['workloads']:
        notes.append('Random uses a different seed per round. Its spread includes changes in the scheduled work.')
    if set(light.WORKS).intersection(cfg['workloads']):
        label='Desktop sessions use' if set(light.BROWSER_WORKS).intersection(cfg['workloads']) else 'Desktop Light uses'
        notes.append(label+' a provisional 5% spread band. KWin activation excludes frame presentation. Phase power includes background work.')
    scored = rep.inputs(cfg.get('profile','standard'))
    excluded = []
    results = []
    for work in cfg['workloads']:
        if multi and work in ('random','periodic','race-to-idle'):
            schedules = [{(r.get('schedule_sha256'),r.get('hash_operations'))
                          for _,rows,*_ in runs for (g,w,n),r in rows.items() if w==work and n==i}
                         for i in range(1,rounds+1)]
            if any(len(s)!=1 or not all(next(iter(s))) for s in schedules):
                excluded.append(work)
                notes.append(f'{work} excluded because work amounts or schedules differ.')
                continue
        for gov in manifest['governors']:
            if not all(v and v[0].isalnum() for v in (gov, work)):
                raise ValueError('Invalid governor or workload name')
            groups = [[rows.get((gov,work,i),{}) for i in range(1,rounds+1)] for _,rows,*_ in runs]
            peers = [r for _,rows,*_ in runs for (_,w,_),r in rows.items() if w == work]
            keys = METRICS.intersection(set().union(*(r.keys() for r in peers)))
            if work in light.WORKS:
                available=set().union(*(r.keys() for r in peers))
                keys.update((light.METRICS|daily.METRICS|background.METRICS|{'Pkg_energy_J','ts_SysWatt','Sys_energy_J'}) & available)
                if gov!='nap':
                    keys.discard('light_prewake_delta')
            if work in focus.WORK:
                keys.update(focus.FOCUS)
                keys.add('Pkg_energy_J')
            if work.startswith('cyclic-'):
                keys.update(('cyclic_p99_us','cyclic_p99.9_us'))
            if work.startswith('schbench-'):
                keys.update(('schbench_wakeup_p99_us','schbench_wakeup_p99.9_us',
                             'schbench_request_p99_us','schbench_request_p99.9_us'))
            for metric in sorted(keys):
                if metric=='hashes_per_s' and work=='schbench-0':
                    continue
                series = [[x if numeric(x) and (x>=0 or metric in TEMP) else None
                           for r in group for x in [r.get(metric)]] for group in groups]
                within = [describe(metric,v) for v in series]
                if multi:
                    d = describe(metric,[x['median'] if x['n']==rounds else None for x in within])
                else:
                    d = within[0].copy()
                results.append(dict(workload=work,governor=gov,metric=metric,scored=(work,metric) in scored,**d,
                    within_mad=[x['mad'] for x in within],within_state=[x['state'] for x in within]))
    if not results:
        raise ValueError('No comparable metrics available')
    results.sort(key=lambda r:(ORDER.index(r['state']),r['workload'],r['metric'],r['governor']))
    distributions = rep.distributions(roots,runs)
    expected = sum(w.startswith('cyclic-') for _,rows,*_ in runs for _,w,_ in rows)
    if expected>len(distributions):
        notes.append(f'{expected-len(distributions)} cyclictest histogram(s) unavailable, inconsistent or overflowed. Thresholds omitted for those measurements.')
    round_scores, decisions = {}, {}
    if include_rounds and not multi and set(cfg['workloads']).difference(focus.WORK+light.WORKS) and cfg.get('profile','standard') in rep.SETS:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            rep.evaluate(roots[0],method=method,output=Path(tmp)/'scores.txt',round_scores=round_scores,decisions=decisions)
        if not decisions:
            notes.append('Overall scores unavailable. Check workload coverage and scoring quality checks.')
    return dict(method=method,desktop_drift=drift.collect(roots,runs),desktop_pairs=pairwise.compare(results,method,desktop=True),overall_scores={k:v[0] for k,v in decisions.items()},
                round_consistency=rep.round_summary(round_scores),sources=[p.name for p in roots],pairs=pairwise.compare(results,method),excluded=excluded,distributions=distributions,
                hashes_verified=bool(multi and baseline['binary_sha256']),
                profiles=rep.summary(roots,method,rounds) if multi else {},
                mode='Between runs' if multi else 'Within run',runs=len(runs),rounds=rounds,
                kernel=manifest['kernel'],version=manifest['version'],notes=notes,
                counts=dict(Counter(r['state'] for r in results)),metrics=results)


def fmt(x):
    return '—' if x is None else f'{x:.5g}'


def panel(data):
    esc = html.escape
    multi = data['runs']>1
    title = 'Run medians' if multi else 'Round values'
    out = ['<section class="stability"><h2>Metric stability</h2>',
           f"<p>{data['mode']} · {data['runs']} run(s) · {data['rounds']} round(s) per run · Diagnostic only</p>"]
    if multi:
        out.append('<details><summary>Run order</summary><ol>' +
                   ''.join('<li>'+esc(name)+'</li>' for name in data['sources'])+'</ol></details>')
    out.extend(f'<p class="warn">{esc(note)}</p>' for note in data['notes'])
    if data['hashes_verified']:
        out.append('<p>Recorded benchmark executable hashes match across all runs.</p>')
    out.append('<p>Repeated synthetic results describe these workloads. Faster wakeups may leave request latency and application performance unchanged.</p>')
    out.append(rep.score_panel(data))
    out.append(pairwise.panel(data,LABEL))
    out.append(drift.panel(data['desktop_drift']))
    out.append(pairwise.panel(data,LABEL,desktop=True))
    out.append(rep.tail_panel(data['distributions']))
    if not multi and data['rounds']<3:
        out.append('<p>At least three rounds are needed to assess variation within a run. You can also compare three independent Quick runs.</p></section>')
        return ''.join(out)
    scored = [r for r in data['metrics'] if r['scored']]
    out.append('<h3>Metric spread</h3>')
    out.append(rep.table(['Role',*ORDER],[[label,*[sum(r['state']==state for r in items) for state in ORDER]]
        for label,items in [('Score input',scored),('Diagnostic',[r for r in data['metrics'] if not r['scored']])]]))
    out.append('<p>Score input identifies metrics used in a complete standard comparison. Diagnostic metrics may still affect quality checks.</p>')
    out.append('<p>Each row covers one metric for one governor and workload. Low spread describes repeatability under these conditions. It does not predict application performance.</p>')
    if multi:
        out.append('<p>States describe variation between run medians. Check the last column separately for variation inside each run. Quick runs have one observation each.</p>')
    out.append('<details><summary>How to read the flags</summary><p>MAD is the median absolute deviation from the median. Variable means MAD exceeds one band. Review marks a range wider than two bands despite a lower MAD. Low spread passes both checks. Incomplete means values are missing. These provisional bands are diagnostic heuristics.</p><p>Bands use the Method 4 tolerances around the median, with 3 °C for temperature and the larger of 0.1 percentage points or 5% for CPU busy. Arrows indicate a monotonic change greater than one band in observation order. Only recorded percentiles are shown. A trend alone cannot establish a thermal cause.</p></details>')
    for state in ORDER:
        subset = [r for r in data['metrics'] if r['state']==state]
        if not subset:
            continue
        count = sum(bool(r['trend']) for r in subset)
        opened = ' open' if state=='Variable' and len(subset)<=12 else ''
        out.append(f'<details{opened}><summary>{state} · {len(subset)} metrics · {count} trends</summary><div class="scroll"><table><thead><tr>')
        heads = ['Workload','Metric','Governor','Role','Median','MAD','Range','Band','Trend',title]
        if multi:
            heads.append('Within each run')
        out.append(''.join(f'<th>{x}</th>' for x in heads)+'</tr></thead><tbody>')
        for r in subset:
            k = r['metric']
            cells = [r['workload'],LABEL.get(k,k.replace('_us',' µs').replace('_',' ')),r['governor'].upper(),'Score input' if r['scored'] else 'Diagnostic',
                     *(fmt(r[x]) for x in ('median','mad','spread','band')),
                     {'Rising':'↑ Rising','Falling':'↓ Falling','':'—'}[r['trend']],
                     ' / '.join(map(fmt,r['values']))]
            if multi:
                cells.append(' / '.join(r['within_state']))
            out.append('<tr>'+''.join('<td>'+esc(v)+'</td>' for v in cells)+'</tr>')
        out.append('</tbody></table></div></details>')
    return rep.round_panel(data['round_consistency'],data['method']) + ''.join(out)+'</section>'


def write(data, output):
    output=Path(output)
    output.mkdir(parents=True,exist_ok=True)
    (output/'stability.json').write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')
    with (output/'stability.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(data['metrics'][0]))
        writer.writeheader()
        for row in data['metrics']:
            writer.writerow({k:json.dumps(v) if isinstance(v,list) else v for k,v in row.items()})
    rep.extra_csv(data,output)
    drift.write(data['desktop_drift'],output)
    rep.round_csv(data['round_consistency'],data['method'],output)
    pairwise.write(data["pairs"],output)
    if any(m['workload'] in focus.WORK for m in data['metrics']):
        pairwise.write(data['desktop_pairs'],output,'desktop-pairs.csv')
    from report import CSS, overall_panel
    overall = overall_panel(data["overall_scores"],data["method"],data["rounds"])
    head='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>hC-idlebench · Stability</title>'
    header='<header><h1>hC-idlebench</h1><p>'+html.escape(data['kernel'])+' · Runner '+html.escape(data['version'])+'</p></header>'
    (output/'stability.html').write_text(head+'<style>'+CSS+'</style><main>'+header+overall+panel(data)+'</main></html>')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs',nargs='+',type=Path)
    parser.add_argument('--output',required=True,type=Path)
    method_arg(parser)
    args=parser.parse_args()
    try:
        data=analyse(args.runs,args.method)
        write(data,args.output)
    except (OSError,ValueError,TypeError,KeyError) as e:
        parser.error(str(e))
    print(data['mode'],data['counts'])
    for note in data['notes']:
        print(note)
    print(args.output/'stability.html')


if __name__=='__main__':
    main()
