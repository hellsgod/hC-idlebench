# Changelog

## 1.4.0 — Stable release

The first public release since v1.2.0 includes the stability tools developed in v1.3.0.

- Add optional Plasma Wayland focus measurements with Kate and Dolphin. Choose any combination of 0%, 50% and 100% worker levels, alone or alongside the regular workloads.
- Run an unprivileged desktop check from the CLI or TUI. Detect the Wayland socket and check the pointer against the Dolphin test window.
- Capture a separate unloaded baseline, session information and KWin CPU and memory use. Flag large changes across rounds and repeated leads by schedule position.
- Report latency histograms, slow switch positions, pairwise focus comparisons, package power and available C-state counters. Export desktop timing and optional Python GC diagnostics.
- Use Persistent mode, fixed 250 ms pauses and normal Python GC by default. Offer Legacy mode, alternative intervals and collection tracing for diagnostics.
- Keep desktop tests off by default and outside scoring. Preserve existing profile timings and both scoring methods.

## 1.3.0 — Internal release

- Show how often a governor leads across rounds and whether the full ranking changes.
- Compare independent runs in the TUI or CLI. Inspect metric spread, pairwise results, cyclictest histograms and recommendation stability.
- Reuse validated calibration settings and check benchmark executable hashes across runs.
- Include overall scores in standalone single-run reports. Save analyses as `stability.html` and keep older TUI reports accessible.
- Keep benchmark workloads, timings and scoring unchanged. Resume unfinished runs with their original runner version.

## 1.2.0 — Stable release

- Explain each recommendation in plain language and show paired comparisons under Scoring details for runs with at least three rounds.
- Keep Method 4 scoring and measurement settings unchanged from RC2. Method 3 remains available for historical comparisons.
- Validate Quick runs on the Ryzen 7 8845HS and Ryzen 9 9950X with RC1 and the Core i7-8550U with RC2.
- Finish interrupted runs with the same runner version that started them. Use the current reports to reanalyse completed runs.

## 1.2.0-rc2

- Use Method 4 for new runs with a 2 µs wakeup tolerance floor and a 10 µs request floor.
- Use paired score variation to qualify recommendations from three rounds onwards.
- Share tolerance rules between scoring and governor descriptions.
- Keep Method 3 available in the TUI, CLI reports, text recommendations and public exports.
- Label HTML reports and write separate files for offline comparisons.
- Keep workloads, timing, quality checks and category weights unchanged. Resume RC1 runs with RC1.

## 1.2.0-rc1

- Run cyclictest in quiet mode and retry a missing or empty histogram once.
- Publish changed files between measurements and make a full copy on exit under sudo.
- Skip the sampling thread when no system supply is detected. Refresh paths at measurement boundaries.
- Move sensor scans and diagnostic writes outside CPUIdle snapshots. Record wrapper and battery sample intervals.
- Keep Method 3, workload order, durations and passive warmup unchanged. Resume older runs with their original runner.

## 1.1.0 — Stable release

- Finalize rc2 after a successful 24-measurement Quick run on AMD Zen 4 with MENU, TEO and NAP.
- Record NAP configuration and diagnostic snapshots, preflight activity and inhibitor cleanup.
- Display NAP configuration read-only in the TUI and include configuration regression tests.
- Preserve benchmark workloads, inhibition strategy and Method 3 scoring.
- Resume requires the same runner version; finish release-candidate runs with their original version.

## 1.1.0-rc2

- Fix NAP manifest path and share configuration capture with measurement snapshots.
- Distinguish absent interfaces from read failures; preserve empty snapshots.
- Display read-only NAP configuration in benchmark setup and system information.
- Add NAP configuration regression tests.
- Keep inhibition, workloads and Method 3 unchanged.

## 1.1.0-rc1

- Read-only NAP configuration and per-measurement diagnostic snapshots.
- 30-second preflight with retry, continue or abort in interactive runs.
- Sustained idle activity diagnostics and inhibitor cleanup logging.
- Preserve Method 3 weights and workloads; configuration changes invalidate comparisons.

## 1.0.0 — First public release

- Finalize the validated release candidate, including retry progress and corrected overall score charts.
- Include offline public example reports and documentation screenshots.
- Keep Method 3, workloads and measurement logic unchanged.
- Resume requires the same runner version; finish release-candidate runs with their original version.

## 1.0.0-rc2

- Fix HTML overall score charts by correctly parsing decimal scores.

- Show measurement progress and attempt number after each warmup.
- Preserve selected diagnostics and quality warnings in reduced public exports.
- Document stock Arch kernel validation and public report workflow.
- Benchmark workloads and scoring unchanged.

## 1.0.0-rc1
- Validate configuration and saved calibration arguments.
- Acquire the benchmark lock before staging and import.
- Start privileged benchmark actions from an unprivileged TUI using sudo.
- Improve startup errors and document public export and limitations.
- Adopt GPL-3.0-only, pending confirmation of third-party provenance.
- Retain Method 3, workload definitions and graphical reports from v0.12.
