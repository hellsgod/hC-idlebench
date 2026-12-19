# Changelog

## 1.8.0 — Stable release (2026-12-19)

- Guide new users from their first comparison to a recommendation based on their chosen priority.
- Open reports in Simple view with measurement quality, preliminary leads and workload-specific power differences. Keep full diagnostics in Detailed view.
- Update the README, terminal examples and sample reports. Retain the rc4 measurement and scoring behaviour.
- See [release notes](RELEASE-NOTES-v1.8.0.md) for upgrade instructions.

## 1.8.0-rc4 — Guidance after a benchmark

- Show preliminary leads and close results by priority in Quick reports. Keep switch advice for repeated measurements.
- Suggest a next test based on the selected priority and the available measurements.
- Highlight large workload-specific CPU package power differences without changing scoring or measurements.

## 1.8.0-rc3 — Guided benchmark

- Limit guided comparisons to available MENU, TEO and NAP plus the active governor. Include LADDER only when active. Advanced selection and saved runs are unchanged.
- Start with a priority, an estimated duration and a review of your system. Check required commands before launching the existing benchmark runner.
- Keep the previous setup under Advanced benchmark. Add an introduction to CPU idle governors.
- Use the selected priority in the HTML summary. Preserve all three ratings, the original scoring rules, the workload schedules and the measurement process.
- Save the display preference separately from benchmark settings. Preserve it on resume and in reduced exports. Resume older runs with the version that started them.

## 1.8.0-rc2 — Report views and measurement quality

- Header fix. Display the CPU model in both views and preserve AMD model names containing `w/` in reduced exports. Show a readable fallback when the model is unavailable.

- Open benchmark reports in Simple view. Switch to Detailed view for all previous sections, with optional controls to expand or collapse the technical details.
- Show completion, repetitions, warnings and variation separately. Use the existing spread rules and distinguish rounds within one run from independent runs.
- Bring background and timing warnings into the first screen, including recovered Multitasking v2 diagnostics. Keep the measurement protocol, scoring rules and terminal interface unchanged.
- Regenerate reports locally with `report.py`. Resume unfinished measurements with their original runner.


## 1.8.0-rc1 — Your results at a glance

- Start the offline report with a plain-language interpretation and a next step based on the governor recorded before testing.
- Reuse the existing recommendation sets for all three priorities. Distinguish short runs, incomplete data, warnings and missing comparisons.
- Show desktop activation and package power changes in milliseconds and watts. Keep desktop measurements outside the overall scores.
- Refresh the three paired examples. Workloads, scoring, defaults and TUI controls remain unchanged. Use the original runner to resume interrupted runs.

## 1.7.0 — Stable release (2026-12-18)

- Bring Desktop Light, Everyday and Multitasking together in the TUI and CLI. Desktop sessions remain optional, experimental and separate from synthetic scoring.
- Compare paired rounds, individual applications, synchronization and background coverage using the Multitasking v3 schedule validated in rc3.
- Add three reduced paired reports and updated terminal examples. Use the installed runner version for the report generator footer while preserving the original measurement version in the header.
- Resume unfinished measurements with the original runner. See the entries below for the changes developed in each candidate.

## 1.7.0-rc3 — Multitasking timing and paired round consistency

- Reserve the background worker before each switch and launch. Keep all 80 periodic and 16 targeted jobs. Start a new Multitasking v3 run.
- Report synchronization waits, periodic job collisions, full switch coverage and launch coverage. Flag waits above 20 ms and show a separate focus sensitivity check.
- Compare paired changes by round and application. Recover diagnostics from original v2 timelines when available. Desktop results remain diagnostic only.

## 1.7.0-rc2 — Targeted background work

- Split 96 verified compression jobs into 80 periodic jobs and one job for each of the 12 focus switches and four launches. Keep the 384 MiB total and the Everyday foreground sequence.
- Start each action timer after confirmation of compression progress. Record sync wait separately and verify overlap with the assigned job.
- Show coverage by governor and round. Warn about missed overlaps and withhold paired comparisons when coverage is incomplete. Include per-application focus and launch changes in paired reports.
- Preserve v1 reports. Start a new run for Multitasking v2. Existing CLI and TUI selections still apply.

## 1.7.0-rc1 — Desktop Multitasking

- Add an opt-in Everyday session with a separate compression worker, fixed input size, verification and interval logging. Keep the existing foreground actions and default profiles.
- Run the unprivileged check with `--check-desktop-multitasking` or use **Desktop sessions** in the TUI. Select Everyday and Multitasking together for paired comparisons.
- Include background work, timing overlap and overruns in desktop diagnostics, stability analysis and reduced exports. The HTML report compares focus and power within each governor. Desktop data stays outside the scores.

## 1.6.0 — Internal release (2026-12-18)

Desktop Everyday adds local browsing and verified file operations to the Plasma Wayland sessions. The final release preserves the rc6 measurements and reporting, including equal-app focus, paired round comparisons and PSys readings where available. Synthetic profiles and scores are unchanged.

## 1.6.0-rc6 — Desktop focus and power

- Show equal-app focus alongside package and available PSys power for Desktop Light v2 and Everyday. Keep the original switch medians available for comparison.
- Compare paired rounds for each focus destination and launch. Flag slow individual switches without dropping samples.
- Regenerate reports directly from rc5 results. Workloads, scoring and governor recommendations are unchanged.

## 1.6.0-rc5 — Desktop Everyday browser default

- Request GTK integration by default for both browser checks and measured sessions in the CLI and TUI. Automatic toolkit selection remains available for testing. Keep native Wayland, language handling and the Everyday v3 sequence unchanged.

## 1.6.0-rc4 — Desktop Everyday browser language

- Pass the runner’s available language settings to the temporary browser profile. Keep the generated page identical across systems.
- Let the browser select its toolkit by default. Choose GTK in the TUI or with `--everyday-toolkit gtk` to reproduce the rc3 toolkit request. Native Wayland remains enabled.
- Record the requested toolkit and language variables in the local report and manifest. Keep language variables out of public exports. Start fresh runs for Everyday v3.

## 1.6.0-rc3 — Browser integration on Plasma

- Request GTK integration for Brave and Chromium while retaining native Wayland. Remove the forced Qt platform from the browser environment only. The standalone check and the measured workload share this launch path.

## 1.6.0-rc2 — Everyday browser startup

- Open the local page in a regular Wayland browser window using the desktop session bus. Create the temporary profile, data, cache and state directories before launch.
- Run `--check-everyday-browser` to check startup and focus without pointer input. Show browser output and early exit status in the terminal.
- Everyday v2 changes the browser launch path. Start a new run and keep v1 and v2 measurements separate. Existing Light results remain comparable.

## 1.6.0-rc1 — Desktop Everyday

- Add an optional Plasma Wayland session that switches among Dolphin, Kate and a local page in a temporary Brave or Chromium profile. The session also launches Konsole and verifies copy, search, ZIP and restore tasks.
- Select Light, Everyday or both in the TUI. Check Everyday without sudo using `--check-desktop-everyday`. Pin the browser with `--everyday-browser`.
- Report browser and file timings, per-application switches, phase energy and stability separately for each workload. Keep standard profiles and governor scoring unchanged.


## 1.5.0 — Internal release (2026-12-18)

Desktop Light adds an optional KDE Plasma Wayland session to hC-idlebench. Existing profiles, governor scores and recommendations remain unchanged.

- Run a short desktop check from the TUI or CLI. Choose Desktop Light alone or alongside other workloads. The helper verifies the local ydotool protocol and records the input backend.
- Launch Dolphin, Kate and Konsole. Each measured session includes eight focus switches, ten interactions, 160 pointer moves, 80 wheel commands and six pauses totalling 36 seconds. KWin confirms activation. Visible frame presentation is outside the measurement.
- Measure package and optional PSys energy separately during activity and pauses. Select one readable counter per package and record the source. Use MMIO as a fallback when the native interface is unavailable.
- Compare session medians and pooled focus timings. Inspect phase power, IRQ rates, NAP prewake changes, C-state residency, pointer corrections and unusual first launches. The summary flags inconsistent rankings and limited evidence.
- Open earlier Desktop Light runs offline. Historical results keep their original runner version and unavailable phase data remains blank. Resume interrupted runs with the original runner.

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
