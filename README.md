# hC-idlebench

**Your hardware. Your workload. Your kernel.**

A standalone Linux CPU idle governor benchmark for exploring the trade-offs between energy efficiency, wakeup latency and responsiveness. It does not attempt to identify a universally superior governor. linux-hC and NAP are not required.

## Features

- Keyboard-driven TUI and CLI; automatic detection of available governors.
- Repeated workloads, rotating governor order, raw measurements and CSV summaries.
- Efficiency, Balanced and Responsive recommendations; no forced winner.
- Offline HTML reports, background activity diagnostics, retry and resume.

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

All three use idle, periodic, random, cyclic-1000, cyclic-5000, schbench-0, schbench-75 and race-to-idle. Warmup/rest are 15/5 seconds. Custom selections and the diagnostic extension profile are available. Estimates exclude some overhead and calibration.

## Preparing your system

Keep power source, power policy, display brightness and background activity constant. Exclude the benchmark directory from file indexing (e.g. Baloo or Tracker). Check inhibition status and manually prevent sleep, locking and display changes if necessary. Do not close the lid. Avoid active charging transitions where possible. For controlled governor comparisons use the same kernel; a governor-specific AutoFDO profile may influence results.

## Understanding results

Open `report.html` in a browser or use View results in the TUI. No network is required. Generate a report for older runs without sudo:

```sh
python3 report.py results/quick
python3 recommend.py results/quick
```

Method 3 uses five categories with these weights (percent):

| Priority | Idle efficiency | Mixed efficiency | Wakeup latency | Responsiveness | Throughput |
|---|---:|---:|---:|---:|---:|
| Efficiency | 35 | 35 | 10 | 10 | 10 |
| Balanced | 25 | 25 | 20 | 20 | 10 |
| Responsive | 10 | 15 | 30 | 35 | 10 |

Scores use medians, paired repetitions and tolerance bands. Differences within two points or inconsistent paired rounds can prevent a unique recommendation. Fewer than three repetitions are preliminary. Missing metrics and quality failures can prevent scoring. These are descriptive heuristics, not statistical confidence intervals. C-state counters are diagnostic, not scored. Package energy is not total system energy or battery life.

Raw per-measurement data, summary.txt, summary-full.txt, recommendation.txt, diagnostics.txt and results.csv remain available. Failed workload attempts are archived separately and retried once. The background monitor samples process activity outside the measurement window.

## Public export and privacy

```sh
python3 export_results.py results/quick public-results.tar.gz
```

The reduced export excludes raw logs, command lines, process snapshots and sysfs paths. It retains CPU model, kernel release and selected measurements. It retains selected diagnostic counters, known quality warnings and the number of failed attempts, but not their raw logs. Unknown warning text is omitted. Inspect it before sharing; CPU model and custom kernel names may still identify a system. It is not a complete backup and cannot be resumed. Generate public HTML from the extracted export, not from the original results. Raw results and HTML reports may contain identifying system information.

## Tested hardware and limitations

Development testing covered Intel Kaby Lake Refresh (ThinkPad T480s), AMD Zen 4 (Ryzen 7 8845HS) and Zen 5 (Ryzen 9 9950X). A Quick run with the official Arch Linux kernel (MENU and TEO only) was also validated on the ThinkPad T480s. Other hardware and desktop environments need further validation. Inhibition is best effort. Short-lived background processes may be missed; thermal stabilization is not automatic. Normal cleanup restores the original governor; forced termination or power loss cannot guarantee restoration. The release candidates were tested on linux-hC and stock Arch Linux; this does not establish compatibility with all systems.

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

## 1.1.0 diagnostics

A 30-second preflight samples CPU activity before calibration. Interactive runs can retry, continue or abort; non-interactive runs continue with a warning. Median system Busy >= 1% or a process using >= 5% of one logical CPU in four of six samples triggers a diagnostic warning, not a score penalty. These provisional thresholds are hardware-dependent.

NAP settings are read only. The manifest records available power_profile and prewake values; per-measurement nap-before.json and nap-after.json capture configuration, structure, latency and stats. Configuration differences or missing previously recorded values invalidate integrated recommendations. Boundary sampling cannot detect transient changes between snapshots. Older runs remain readable; resume requires the same runner version.

Inhibition cleanup is recorded in inhibition-cleanup.json. Helper exit is not independent proof that the desktop released an inhibitor. Raw process and NAP diagnostics remain private and are excluded from public exports.

The TUI displays NAP configuration read-only. Missing interfaces are omitted; read failures are marked `[unreadable]` and invalidate comparisons. Run `python3 -m unittest discover -s tests` for configuration regression tests.
