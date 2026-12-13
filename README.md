# hC-idlebench

**Your hardware. Your workload. Your kernel.**

A standalone Linux CPU idle governor benchmark for exploring the trade-offs between energy efficiency, wakeup latency and responsiveness. It does not attempt to identify a universally superior governor. linux-hC and NAP are not required.

## Features

- Keyboard-driven TUI and CLI; automatic detection of available governors.
- Repeated workloads, rotating governor order, raw measurements and CSV summaries.
- Efficiency, Balanced and Responsive recommendations; no forced winner.
- Offline HTML reports with technical diagnostics.
- Preflight background activity checks and sustained background activity diagnostics.
- Read-only NAP configuration detection, consistency checks and per-measurement diagnostics.
- Automatic workload retry, resume and inhibitor cleanup logging.

## Screenshots

Screenshots from the v1.0.0-rc2 validation on a stock Arch Linux kernel.

### Terminal interface

| Main menu | Benchmark configuration |
|---|---|
| ![Main menu](docs/screenshots/main-menu.png) | ![Benchmark configuration](docs/screenshots/configuration.png) |

### Custom workload selection

![Custom workload selection](docs/screenshots/workloads.png)

### Benchmark in progress

![Benchmark progress](docs/screenshots/benchmark.png)

### Offline HTML report

![System overview and recommendations](docs/screenshots/report-overview.png)

| Package power | Wakeup latency |
|---|---|
| ![Package power](docs/screenshots/report-power.png) | ![Wakeup latency](docs/screenshots/report-latency.png) |

![Overall scores](docs/screenshots/report-scores.png)

See [example reports](#example-reports) for complete offline browser reports.

## Requirements

Linux with a writable CPUIdle governor interface, Python 3.12+ with curses, sudo, turbostat, cyclictest (rt-tests), and schbench. Hackbench is needed for its optional workload. Optional desktop inhibition uses python-dbus and systemd-inhibit; opening reports from the TUI uses xdg-open. Optional video requires mpv. Availability of power counters depends on hardware and kernel support.

On Arch Linux, install the relevant packages from trusted repositories (schbench availability may vary). Run only trusted code and configuration with sudo. Do not grant passwordless sudo specifically to this user-writable script.

## Getting started

Extract the release into a directory owned by your user. From a logged-in desktop session:

```sh
python3 idlebench.py
```

The TUI requests sudo when starting or resuming a measurement. For CLI usage:

```sh
sudo ./idlebench.py --profile quick --output results/quick
python3 idlebench.py --profile standard --estimate --output results/standard
sudo ./idlebench.py --resume --output results/quick
```

Resume requires the same runner version, kernel and saved configuration. Only resume your own trusted results. Use a new output directory for each new run. CLI options include `--governors menu,teo`, `--workloads idle,schbench-0`, `--runs`, `--reference` and `--no-inhibit`.

## Profiles

| Profile | Repetitions | Idle | Periodic/random/schbench/race each | Cyclic each |
|---|---:|---:|---:|---:|
| Quick | 1 | 60 s | 60 s | 30 s |
| Standard | 3 | 180 s | 120 s | 60 s |
| Extended | 5 | 180 s | 120 s | 60 s |

All three use idle, periodic, random, cyclic-1000, cyclic-5000, schbench-0, schbench-75 and race-to-idle. Before each attempt the system rests for 20 seconds (15 seconds of warmup followed by 5 seconds of rest). Both phases are passive. Custom selections and the diagnostic extension profile are available. Estimates exclude some overhead and calibration.

Cyclictest runs with `--quiet` and saves the final histogram in `workload.txt`. An empty or missing histogram triggers the same retry as a failed workload.

## Preparing your system

Keep power source, power policy, display brightness and background activity constant. Exclude the benchmark directory from file indexing (e.g. Baloo or Tracker). Check inhibition status and manually prevent sleep, locking and display changes if necessary. Do not close the lid. Avoid active charging transitions where possible. For controlled governor comparisons use the same kernel; a governor-specific AutoFDO profile may influence results.

### Background activity and preflight

Before calibration, a 30-second preflight samples CPU activity in six intervals. A median system Busy of at least 1%, or a process using at least 5% of one logical CPU in four of six samples, triggers a diagnostic warning. Interactive runs can retry, continue or abort; non-interactive runs continue with a warning. These provisional thresholds are hardware-dependent and do not affect scores.

### NAP configuration

When available, NAP's `power_profile` and `prewake` settings are displayed in the TUI and recorded in the run manifest. hC-idlebench never changes these settings. Configure them externally before starting a run and keep them constant throughout the comparison. Missing interfaces are supported; unreadable settings are marked `[unreadable]`.

## Understanding results

New runs use **Method 4** and save `report.html` and `recommendation.txt`. To compare scoring methods on a saved run, choose **View results** in the TUI and select a method. You can also run these commands offline without sudo.

```sh
python3 report.py results/quick --method 4
python3 report.py results/quick --method 3
python3 recommend.py results/quick --method 4
python3 recommend.py results/quick --method 3
```

Reanalysis writes `report-method4.html` and `recommendation-method4.txt` or their Method 3 equivalents. The original reports and measurements stay in place. Both commands default to Method 4 and accept `--output` for a custom filename. You can reanalyse compatible runs from earlier versions without repeating any workloads.

Both methods use the same category weights (percent).

| Priority | Idle efficiency | Mixed efficiency | Wakeup latency | Responsiveness | Throughput |
|---|---:|---:|---:|---:|---:|
| Efficiency | 35 | 35 | 10 | 10 | 10 |
| Balanced | 25 | 25 | 20 | 20 | 10 |
| Responsive | 10 | 15 | 30 | 35 | 10 |

Scores use the median for each metric. Values within the tolerance of the best result receive full credit for that metric. Method 4 uses the larger of 5% and 2 µs for cyclictest and schbench wakeup latencies. For schbench request latencies the minimum is 10 µs. Method 3 uses a 10 µs minimum for both. Both methods use 2% for other metrics, with a minimum of 0.02 W for package power.

A clear recommendation requires a lead of more than two points over each alternative in every paired round and overall. With three or more rounds, Method 4 also accounts for variation in the lead. For each competitor, it takes the median absolute deviation (MAD) of the signed round score gaps and adds it to the two-point threshold for the overall lead. For example, a MAD of 1.5 points requires an overall lead above 3.5 points. This changes only the recommendation. The scores keep their original weights.

Open **Scoring details** under a priority in the HTML report to see which comparisons passed the overall and per-round checks. A negative round gap means the other governor led in that round. Runs with fewer than three repetitions show preliminary results without a scoring table. Missing metrics and quality failures can prevent scoring. These are descriptive heuristics, not statistical confidence intervals. C-state counters are diagnostic, not scored. Package energy is not total system energy or battery life.

Raw per-measurement data, summary.txt, summary-full.txt, recommendation.txt, diagnostics.txt and results.csv remain available. Failed workload attempts are archived separately and retried once. The background monitor samples process activity outside the measurement window and provides diagnostics for sustained background activity.

When started through sudo, hC-idlebench copies new and changed files to the output directory after each measurement and makes a full copy on exit. Let the runner finish before archiving the results.

### Measurement timing

Use `ts_duration_s` for the interval reported by turbostat. The runner records how long the command took in `elapsed_s`. Their difference, `wrapper_delta_s`, includes startup and shutdown outside the turbostat interval. It cannot tell you how much CPU time the benchmark itself consumed. CPUIdle snapshots bracket the command, with thermal scans and file writes outside those snapshots.

The runner checks system power supplies at both boundaries. If it finds a relevant supply at the start, it also samples the detected paths every 15 seconds by default (`power_sampling_enabled=1`). Otherwise it skips the sampling thread. A transient connection between checks can go unnoticed. Battery discharge uses the time between boundary samples (`power_window_s`).

### NAP diagnostics and measurement quality

Per-measurement `nap-before.json` and `nap-after.json` snapshots capture available configuration values and diagnostic data from `structure`, `latency` and `stats`. The HTML report includes NAP diagnostics. Configuration changes, unreadable settings or disappearance of previously recorded settings invalidate integrated recommendations. Changes in learned latency and statistics are diagnostic, not score penalties. Boundary sampling cannot detect transient configuration changes between snapshots.

Inhibitor cleanup is recorded in `inhibition-cleanup.json`, including helper termination and release information. Successful helper exit is not independent proof that the desktop released an inhibitor. Older benchmark results remain readable even when these diagnostic files are absent.

## Public export and privacy

```sh
python3 export_results.py results/quick public-results.tar.gz
```

The export defaults to Method 4. Pass `--method 3` for historical scoring. The reduced export excludes raw logs, command lines, process snapshots, raw NAP diagnostics and most sysfs paths. It retains CPU model, kernel release, selected measurements and available NAP settings with their two fixed sysfs keys. It retains selected diagnostic counters, known quality warnings and the number of failed attempts, but not their raw logs. Unknown warning text is omitted. Inspect it before sharing; CPU model and custom kernel names may still identify a system. It is not a complete backup and cannot be resumed. Generate public HTML from the extracted export, not from the original results. Raw results and HTML reports may contain identifying system information.

## Tested hardware and limitations

Development testing covered Intel Kaby Lake Refresh (ThinkPad T480s), AMD Zen 4 (Ryzen 7 8845HS) and Zen 5 (Ryzen 9 9950X). A Quick run with the official Arch Linux kernel (MENU and TEO only) was also validated on the ThinkPad T480s. Other hardware and desktop environments need further validation. Inhibition is best effort. Short-lived background processes may be missed; thermal stabilization is not automatic. Normal cleanup restores the original governor; forced termination or power loss cannot guarantee restoration. The release candidates were tested on linux-hC and stock Arch Linux; this does not establish compatibility with all systems.

## Development and validation

Run the automated NAP configuration regression tests without sudo:

```sh
python3 -m unittest discover -s tests
```

See [CHANGELOG.md](CHANGELOG.md) for version-specific changes.

## License

GPL-3.0-only; see LICENSE. External benchmark tools are separate projects with their own licenses.

## Example reports

Explore real benchmark results directly in your browser. No download or installation required.

| Hardware | Architecture | Profile | Report |
|---|---|---|---|
| AMD Ryzen 9 9950X | Zen 5 | Extended | [View report](https://hellsgod.github.io/hC-idlebench/examples/Desktop.html) |
| AMD Ryzen 7 8845HS | Zen 4 | Extended | [View report](https://hellsgod.github.io/hC-idlebench/examples/IdeaPad.html) |
| Intel Core i7-8550U | Kaby Lake-R | Extended | [View report](https://hellsgod.github.io/hC-idlebench/examples/ThinkPad.html) |
| Intel Core i7-8550U (Arch Linux kernel) | Kaby Lake-R | Quick | [View report](https://hellsgod.github.io/hC-idlebench/examples/Arch.html) |

These illustrate the report format, not universal governor rankings.
