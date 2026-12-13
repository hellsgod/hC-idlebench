# Changelog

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
