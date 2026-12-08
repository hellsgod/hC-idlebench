# v0.12 — Visualization & Usability

A standalone English HTML report (`report.html`) is generated when a benchmark exits,
including incomplete runs where a manifest exists. Existing scoring, workloads and
measurement durations are unchanged. The report uses Method 3 and does not force a winner.
Historical results can be rendered without root privileges:

```sh
python3 report.py results/20261207-140213
python3 report.py /path/to/old/results --output /path/to/report.html
```

Open `report.html` in any modern browser, or use **View results → View graphical report**
in the TUI as your normal desktop user (`xdg-open` required for automatic opening).
No network, JavaScript or third-party Python libraries are required. Print to PDF using
the browser. Expand technical details before printing if desired. Historical reports are
re-evaluated using Method 3 without modifying existing TXT/JSON/CSV files; older runs
may lack metrics required by Method 3. Only v0.12 runs can be resumed with v0.12.
Bars use separate scales per metric except scores and C-state percentages.
The HTML report is diagnostic presentation, not a new scoring method.

# v0.9 — Integrated benchmark suite

The v0.9 section below supersedes historical version notes.

# hC-idlebench v0.4

Standalone Linux CPUIdle governor benchmark. Run from the logged-in desktop session with `sudo ./idlebench.py` for the TUI. CLI: `sudo ./idlebench.py --profile standard --output results/standard`. Use `--estimate` to estimate without running, `--resume --output results/standard` to resume the same version/configuration/kernel.

## Requirements
Python 3 with curses, turbostat, rt-tests (cyclictest and hackbench), root access and a writable CPUIdle governor interface. For automatic desktop inhibition install `python-dbus` on Arch Linux; systemd-inhibit and sudo are also used. Optional video workload requires mpv and a local video. Desktop workload requires a configured command. These optional workloads are experimental and CLI-only.

## Profiles
| Profile | Idle | Periodic/random each | Cyclic each (4 intervals) | Rounds | Estimated duration (3 governors) |
|---|---:|---:|---:|---:|---:|
| Quick | 60 s | 60 s | 30 s | 1 | 23 min |
| Standard (default) | 180 s | 120 s | 60 s | 3 | 123 min |
| Extended | 600 s | 300 s | 120 s | 5 | 501 min |

Each includes one hackbench per governor/round. Estimates include warmup/rest, not all process overhead. Governor order rotates. Select governors, workloads, repetitions and reference in TUI or with `--governors`, `--workloads`, `--runs`, `--reference`. Fixed burst work defaults to 250 hashes; schedules are seeded per round.

## Measurement conditions
Keep power source, display brightness, power policy and background activity constant. Automatic inhibition is enabled by default; toggle in TUI or use `--no-inhibit`. A session-user D-Bus helper holds screen-lock and power-management inhibitors, while systemd-inhibit holds sleep/idle inhibition. Check startup output and inhibition.json: acquisition is best effort and desktop-specific; if incomplete, manually disable dimming, screen-off, locking and suspend. No periodic artificial input is generated. Helpers release on pipe EOF. Do not close the laptop lid during testing.

## Results
manifest.json records configuration including inhibition preference; inhibition.json records actual acquisition for the latest invocation. results.csv, summary.txt and summary-full.txt contain measurements and statistics; per-test directories retain raw turbostat, workload, power, thermal, RAPL and CPUIdle data. RAPL paths are canonicalized and domain names/ranges recorded. Package energy is estimated from turbostat power and duration. Battery estimates are omitted for short windows or unsuitable power conditions. AC changes and battery status changes are distinct warnings. Cyclictest uses default system PM QoS and a 10000 us histogram; overflow counts are reported, and percentiles beyond histogram coverage are omitted. Temperature differences are absolute Celsius differences. Do not combine results across different power modes or versions as controlled repeats.

## Limitations
Hardware and desktop inhibition need validation on target systems. AC changes between samples may be missed. No automatic thermal stabilization. Resume is restricted to identical saved configuration and kernel. Ctrl+C restores the original governor under normal cleanup; forced termination cannot guarantee restoration.

## v0.5 — Recommendations and public export

After a run, `recommendation.txt` ranks the tested governors for Balanced,
Efficiency and Responsive priorities. The TUI View results menu offers this
report and both technical summaries. Reanalyse an existing extracted run without
root or new measurements: `python recommend.py /path/to/run`.

The four categories (idle, mixed, latency, performance) have weights 30/30/30/10,
40/40/15/5 and 15/20/50/15 respectively. Each metric uses the median of complete
rounds. Within each category metrics have equal weight: idle package watts;
periodic/random package joules per million hashes and four cyclic package watts;
P99 and P99.9 for four cyclic intervals; hackbench seconds. Lower is better.
For best value b, tolerance t is max(2% of b, 0.02 W) for watts, 2% for energy
and runtime, and max(5% of b, 10 us) for latency. Values <= b+t score 100;
others score 100*(b+t)/value. Category means are weighted to obtain total scores.
Within two points or if a challenger comes within two points in any paired
round, the report lists comparable or uncertain alternatives. These are
heuristics, not statistical confidence intervals. Fewer than three repetitions
are preliminary. Missing metrics, incomplete standard workload sets, mismatched
hash schedules, AC changes, >5% late bursts or histogram overflows prevent a
recommendation. Legacy v0.4 AC warnings can be rechecked using raw samples.
Package power is not battery or wall power. No universal architecture ranking.

Hackbench now defaults to 2000 loops (previously 200); old runs can be scored
individually but their absolute performance is not directly comparable to new
runs. The duration estimate is approximate. Old incomplete runs should finish
with their original runner. System power supplies are filtered by type and scope;
unknown-scope batteries are accepted only with conventional BAT names.

Create a reduced, allowlisted public archive using
`python export_results.py /path/to/run public-results.tar.gz`. This excludes
raw logs, command line, sysfs paths and host identifiers; review the archive
before publication. It is not a complete raw-data backup. Python standard library
only for scoring/export; benchmark dependencies and inhibition remain as before.

## v0.6 experimental extension

Select `extension` in the TUI profile menu, or run:

```sh
sudo ./idlebench.py --profile extension --output results/extension
```

Requires `schbench` in PATH in addition to turbostat. Seven workloads, 120 seconds each, three repetitions, 15 s warmup and 5 s rest: 147 minutes estimated for three governors. Standard, quick and extended retain the original workload set. Selecting a profile resets the workload selection.

Partial load uses independent SHA-256 worker processes, rounded to 25/50/75% of allowed logical CPUs, without affinity pinning. This is a worker-count target, not a measured utilization target. Work is time-limited and throughput and package joules per million hashes are reported. Schbench uses two messaging threads and half the allowed logical CPUs as worker threads, with zero/50/75% additional hash workers. Raw schbench output is retained; percentile parsing depends on its output format. Race to idle calibrates fixed hash counts once under the initial governor, saves them in the manifest, and uses identical scheduled work for all governors. The calibration is approximate; actual burst durations vary. Extension reports are experimental and not included in recommendation scores. Existing standard results remain separate. No hardware validation of these new workloads has yet been performed.

## v0.7 extension validation

The extension profile still runs only the seven experimental workloads. Before
measurement, schbench tests several concurrency settings for five seconds each
under the original governor and selects the setting closest to 15% system CPU
busy time. The target is 10–20%; if no candidate reaches it, the nearest setting
is retained and a warning is recorded. Calibration adds time to the estimate.
The selected arguments and all trials are saved in the manifest. Actual busy
percentages are reported for every measurement. Wakeup, request and RPS
percentiles are separate; unavailable percentiles are not fabricated. Average
RPS is taken from the final average RPS line. Race-to-idle reports count, median
and maximum duration separately for each target burst size. Core power and
energy are reported when turbostat provides them.

When invoked through sudo, results are written in a private temporary workspace
and published using the original UID/GID after each completed measurement and
on normal exit or handled interruption. No recursive privileged chown is used.
Use an empty output directory for a new run. Direct root invocation retains root
ownership. Abrupt termination (SIGKILL or power loss) may lose the current
measurement; already published results remain. Resume only trusted runs from
this version, with the same configuration. The output directory must be writable
by the invoking user. Existing root-owned runs may need manual ownership repair.
The experimental extension is still excluded from the existing recommendation
score. Hardware validation of calibration is required before full comparisons.

## v0.8 — Current usage and scoring

Quick adds schbench-0, schbench-75 and race-to-idle to the original eight
workloads. Standard additionally includes partial-50 and schbench-50.
Extended includes all fifteen workloads. Extension remains available for
standalone diagnostics (no integrated score). CLI and TUI use the same sets.
With three governors, estimated times excluding calibration are 35.6, 229.8
and 1098.0 minutes respectively (actual hackbench duration varies).

Run `sudo ./idlebench.py --profile standard --output results/new-run` or use
`sudo ./idlebench.py` for the TUI. Schbench is now required for all default
profiles. Custom selections missing required metrics receive no integrated score.
Resume requires v0.8; finish older runs with their original runner.

Reanalyse extracted historical runs without sudo or new measurements:

```sh
python recommend.py /path/to/standard --extension /path/to/extension --output combined.txt
```

The original files are unchanged when --output is supplied. The source CPU,
kernel, command line, idle states, power policy, NAP settings, governor set and
round count must match. Separate sessions are not simultaneous measurements;
round pairing is within each workload. Only the standard subset is scored when
combining historical standard and extension runs. Historical hackbench settings
remain as recorded; do not compare absolute scores across different profiles.

Method 2 weights (idle efficiency, mixed efficiency, wakeup latency,
responsiveness under load, throughput): Efficiency 35/35/10/10/10,
Balanced 25/25/20/20/10, Responsive 10/15/30/35/10.
Within each category metric families have equal weight:

- Idle: package watts.
- Mixed: periodic/random/race-to-idle package joules per million hashes;
  cyclic package watts (two families).
- Wakeup: cyclic P99/P99.9 and unloaded schbench wakeup P99/P99.9.
- Responsiveness: loaded schbench wakeup P99/P99.9, request P99/P99.9,
  and average requests/s (three families).
- Throughput: hackbench runtime, partial-load hashes/s (when selected),
  loaded schbench background hashes/s.

Request throughput credit is capped by the corresponding background throughput
score. The background metric also serves as a throughput check. Tolerances are
2% for energy/runtime/throughput, max(2%, 0.02 W) for watts, max(5%, 10 us)
for latency. Values within tolerance score 100; outside it, lower-is-better
scores are 100*(best+tolerance)/value, higher-is-better scores are
100*value/(best-tolerance). Medians and per-round scores are reported.
A gap of at most two points, or a challenger within two points in any round,
prevents a unique recommendation. Fewer than three rounds are preliminary.
Missing metrics, work mismatch, AC changes, histogram overflow, excessive late
bursts or schbench outside its busy target block scoring. Known legacy HID++
peripheral-only power warnings can be rechecked from raw logs. C-state counters
are diagnostic only. Scores are heuristics, not confidence intervals.

## v0.9 — Governor characteristics and energy context

The method 2 scores, profile weights and workloads are unchanged. Integrated
recommendations now include strengths, weaknesses, comparable metric counts,
uncertain comparisons, energy impact and trade-offs. Each metric is compared
against the best other governor by median. A confirmed difference requires at
least three repetitions and every matched round to exceed the existing practical
tolerance in the same direction. This is deliberately conservative, not a
statistical significance test. Energy impact uses the scored package power and
energy-per-work metrics; it is not an estimate of whole-system battery runtime.
Repeated higher consumption means confirmed differences in at least two distinct
workloads. A governor can have both advantages and energy disadvantages.
System battery presence is recorded in the manifest using the existing system
power-supply filter. Historical runs use archived power samples (System scope or
BAT-prefixed battery names, excluding Device scope); absent or conflicting
records may be unknown. Battery context never changes scores. Peripheral batteries
are excluded. A battery warning does not imply testing on battery power.
Re-evaluate old runs with `python recommend.py RUN --extension EXTENSION --output REPORT`.
Incomplete or quality-rejected integrated comparisons do not produce characteristics.
Resume requires v0.9; use the original runner for unfinished older runs.

## v0.10 — Reduced benchmark suite (current defaults)

This section supersedes earlier profile and scoring descriptions. Quick,
Standard and Extended all select eight workloads: idle, periodic, random,
cyclic-1000, cyclic-5000, schbench-0, schbench-75 and race-to-idle.
Quick uses one repetition; Standard three; Extended five. Standard and
Extended use identical durations and warmup/rest settings. Idle is 180 s,
cyclic tests 60 s each, other workloads 120 s each. Quick uses 60 s idle
and other workloads, 30 s cyclic tests. All use 15 s warmup and 5 s rest.
For three governors the estimates are 29, 159 and 265 minutes respectively,
excluding calibration and overhead. The other workloads remain selectable
via --workloads or the TUI workload menu. Extension remains available.

Method 3 retains the five category weights and tolerances of method 2.
Only the eight core workloads contribute to integrated scores; additional
selected workloads are diagnostic. Throughput uses loaded schbench background
hashes/s; request throughput remains in responsiveness and is capped by the
background score. This avoids adding request throughput twice. Missing core
workloads prevent integrated scoring. Historical standard and extension runs
can be reanalysed with the same command as before; method 3 scores are not
numerically interchangeable with method 2. Battery context and governor
characteristics are unchanged. Resume requires v0.10; finish older runs with
their original runner. Selection was informed by three tested platforms and
is not proof that omitted workloads are redundant on every CPU.

## v0.11: reliability and background activity diagnostics

Workloads, measurement durations and recommendation method 3 are unchanged.
Each measurement attempt now includes a one-second `/proc` activity sample outside
its measurement window (`background.json`). CPU usage per process is expressed
relative to one logical CPU; short-lived processes may be missed. The technical
`diagnostics.txt` report lists failed attempts and flags a rising idle Busy% trend
(at least three rounds, increase of at least 0.3 percentage points and at least
2x, allowing a 0.05 percentage-point dip between rounds). This is a diagnostic
heuristic, not a scoring rule or proof of interference. Public exports omit raw
process diagnostics. Allow roughly two extra minutes for a three-governor Extended run.

A nonzero workload exit triggers one retry with fresh warmup and measurement
baselines. Failed attempts are preserved under `attempt-NNN` with stdout
(`workload.txt`), stderr, turbostat output if available, and failure metadata.
A second failure stops the run with a resume command. Resume requires v0.11;
older results remain usable for offline evaluation. Calibration and setup failures
are not automatically retried. Process-group cleanup covers descendants that
remain in the workload process group, not independently detached processes.

Exclude the benchmark and results directories from desktop file indexers (e.g.
Baloo or Tracker) before testing. The benchmark does not change indexer settings.
