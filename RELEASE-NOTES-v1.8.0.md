# hC-idlebench v1.8.0 — Guided benchmarks and clearer results

Which CPU idle governor makes sense for your machine? v1.8.0 helps you choose a test, understand the results and decide whether switching is worth it.

## Start with a guided benchmark

Run `python3 idlebench.py` as your regular user and choose **Guided benchmark → Everyday balance → Standard** for a first comparison.

- Choose a priority and review the estimated time, power source, governors and required tools before starting.
- Compare available MENU, TEO and NAP governors. The active governor is always included as a reference. LADDER is included automatically only when active.
- Use **Advanced benchmark** for custom selections, calibration reuse and optional Plasma Wayland workloads.

## Read the result at a glance

**Simple view** opens with a recommendation relative to your starting governor. It explains close results, highlights large workload-specific CPU package power differences and suggests a next step when useful. Quick runs show preliminary leads. A close result can be a good reason to keep your current setting.

**Measurement quality** shows completion, repetitions, warnings and variation. Switch to **Detailed view** for scores, individual measurements and diagnostics. Both views work offline.

Your priority changes which result is explained first. The measurement protocol, scoring rules and category weights are unchanged. Desktop results remain separate from synthetic scores.

## Upgrading from v1.7.0

- The README now includes a first-run guide, time estimates, examples and troubleshooting.
- Reanalyse compatible saved runs without repeating measurements. Run `python3 report.py results/<run-directory>` after replacing the path with your saved run folder. This writes `report-method4.html` alongside the original report.
- Resume unfinished runs with the exact version that started them, including release candidates. Keep that version available until the run finishes.
