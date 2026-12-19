# hC-idlebench

**Your hardware. Your workload. Your kernel.**

hC-idlebench compares Linux CPU idle governors on your own machine. It helps you decide whether to keep your current setting or try another governor for lower power use or faster responses. You can use your distribution's kernel. Neither linux-hC nor NAP is required.

[Requirements](#requirements-and-installation) · [Advanced benchmark](#advanced-benchmark) · [Example reports](#example-reports) · [Scoring](#methodology-and-scoring) · [Troubleshooting](#troubleshooting)

## New to CPU idle governors? Start here!

**Unsure what to pick? Choose Guided benchmark → Everyday balance → Standard.** You can review the estimated duration and cancel before any settings change.

### What does a governor do?

When a CPU has no work to do, it can enter a sleep state. Deeper sleep can save energy, but waking up can take longer. The CPU idle governor chooses how deeply to sleep during each pause. This happens while your computer is running, even between keystrokes.

The best choice depends on your hardware and what you do with it. Faster CPU wakeups may make little difference to how quickly an application opens.

### Run your first comparison

1. Check the [requirements](#requirements-and-installation). Extract the release into a folder you own and open a terminal in the folder containing `idlebench.py`.
2. Start the menu as your regular user with `python3 idlebench.py`. Select **Guided benchmark · Start here**. Use the arrow keys to move, Enter to select and Q to go back.
3. Choose your priority and how long you can leave the machine unused. The tables below explain the choices.
4. Review the governors, power source, required tools and estimated time. Close unnecessary applications, keep the power source steady and select **Start benchmark**. The benchmark requests `sudo` to switch governors and read hardware counters. Leave the machine awake and unused until it finishes.
5. Open `report.html` in the new folder under `results/`. From the menu, choose **View results → your run → Method 4 → View graphical report**.

The benchmark temporarily switches governors and restores the original one on normal exit. It never edits your boot configuration or applies a recommendation automatically. After a forced shutdown or interruption, [check the active governor](#troubleshooting).

### Which priority fits me?

| I want to… | Choose |
|---|---|
| Balance power use and response times | **Everyday balance** |
| Give response times more weight | **Faster responses** |
| Prioritise lower power use | **Lower energy use** |
| See all three perspectives side by side | **Compare all priorities** |

Your choice tells the report which result to explain first. All three scores use the same measurements, so you can explore another priority without repeating the benchmark.

### How much time do I need?

| Profile | When to use it | 2 governors | 3 governors |
|---|---|---:|---:|
| **Quick** | Try it out in one round | 20 min | 29 min |
| **Standard** | Make a first decision with three rounds | 1 h 47 min | 2 h 40 min |
| **Extended** | Check close or inconsistent results over five rounds | 2 h 58 min | 4 h 27 min |

These estimates cover the default guided tests. Allow extra time for setup, calibration and retries. The menu calculates an estimate for the governors on your machine.

### What should I do with the result?

Start with **Simple view**. Read **Your results at a glance**, then check **Measurement quality** for warnings. A Quick result is preliminary. If it looks promising, run Standard before changing your default.

> **No clear winner is a valid result.** If your current governor is among the leading options for your priority, keeping it is a reasonable choice.

## Screenshots

| Choose a priority | Review before starting |
|---|---|
| ![Guided priority selection](docs/screenshots/guided-priority.png) | ![Review of a Standard benchmark](docs/screenshots/guided-review.png) |

The terminal examples use the v1.8.0 interface with sample hardware and tool availability.

### Simple view

![Five rounds on the IdeaPad. TEO is among the leading options for every priority.](docs/screenshots/simple-view.svg)

This condensed preview uses the [IdeaPad Extended report](docs/examples/IdeaPad.html). See [example reports](#example-reports) for the full offline HTML files.

<details>
<summary>More terminal screens and desktop options</summary>

| Main menu | Choose a duration |
|---|---|
| ![Main menu](docs/screenshots/main-menu.png) | ![Guided test duration](docs/screenshots/guided-profile.png) |

![Advanced benchmark](docs/screenshots/configuration.png)

| Checks and input settings | Paired workload selection |
|---|---|
| ![Desktop checks](docs/screenshots/desktop-sessions.png) | ![Desktop workloads](docs/screenshots/desktop-choices.png) |

</details>

## Requirements and installation

Use Linux with a writable CPUIdle governor interface. A comparison needs at least two available governors. Check what your kernel offers with

```sh
cat /sys/devices/system/cpu/cpuidle/available_governors
```

Install the following tools through trusted sources for your distribution.

| For | Requirements |
|---|---|
| Guided benchmark | Python 3.12+ with curses, `sudo`, `turbostat`, `cyclictest` (rt-tests) and `schbench` |
| Optional sleep inhibition | python-dbus and `systemd-inhibit` |
| Open reports from the menu | `xdg-open` |
| Optional workloads | `hackbench` for Hackbench, `mpv` for video, additional tools listed under each desktop workload |

On Arch Linux, availability of `schbench` may vary. Power counters depend on your hardware and kernel. Only run trusted code and configuration with sudo. Avoid passwordless sudo rules for scripts in user-writable folders.

Extract the release into a directory owned by your user. From that directory, run

```sh
python3 idlebench.py
```

No system-wide installation of hC-idlebench is needed. Checking desktop support and analysing saved results work as your regular user. Starting or resuming a benchmark requests sudo.


## Features

- Guided and advanced terminal setup, plus a CLI with automatic detection of available governors.
- Repeated workloads, rotating governor order, raw measurements and CSV summaries.
- Efficiency, Balanced and Responsive recommendations that allow ties.
- Offline HTML reports with a plain-language summary, round rankings, metric stability and A/A comparisons across independent runs.
- Optional Plasma Wayland focus measurements with Kate and Dolphin at three CPU loads.
- Optional Desktop Light sessions with app launches, pointer movement, scrolling and pauses.
- Optional Desktop Everyday sessions with a temporary browser profile, a local page and verified file operations.
- Optional Desktop Multitasking sessions with paced background compression and a paired comparison against Everyday.
- Preflight background activity checks and sustained background activity diagnostics.
- Read-only NAP configuration detection, consistency checks and per-measurement diagnostics.
- Automatic workload retry, resume and inhibitor cleanup logging.

## Guided benchmark

Choose **Guided benchmark** for a synthetic CPU idle comparison. The guided benchmark selects MENU, TEO and NAP when available. It always includes the active governor as the reference, even if it is LADDER. The time estimate uses this selection. If fewer than two qualify, use **Advanced benchmark** to select any governors the kernel offers. Open **About CPU idle governors** for a short introduction.

The review screen shows the processor, power source, selected governors, estimated time, requested sleep inhibition and required commands. Use **PgUp/PgDn** on smaller terminals. You can recheck missing tools or change your selection before starting.

The runner checks permissions and samples background activity before measurements. Your priority stays the same on battery power. The [preparation guide](#preparing-your-system) covers power settings, indexing and background activity.

## Advanced benchmark

Use **Advanced benchmark** for custom selections, one-governor baselines, calibration reuse or Plasma desktop sessions. The CLI option `--report-priority` accepts `Balanced`, `Responsive`, `Efficiency` and `All`. This optional preference is saved in the manifest and retained in reduced exports. It does not affect compatibility checks between runs.

### Command line

To run a Quick benchmark, estimate a Standard run or resume an interrupted Quick run from the CLI, use the corresponding command below.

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

## Desktop workloads

Guided runs use synthetic tests. To see how your desktop behaves on KDE Plasma Wayland, open **Advanced benchmark**. Choose **Desktop responsiveness** for window activation alone, or **Desktop sessions** for application launches and interaction. Start with the relevant check before running a session.

## Desktop Light (experimental)

Desktop Light measures the cost of a short, repeatable Plasma Wayland session. It is off by default and does not change the governor scores. Use it to compare package energy and CPU activity for the same sequence of work.

You need KWin scripting, PyGObject (Arch package `python-gobject`), Dolphin, Kate, Konsole and `ydotool` with a running `ydotoold` accessible to your desktop user. **Save your work, leave the session unlocked and take your hands off the mouse and keyboard.** Both the check and the benchmark move the real pointer and scroll. They send no clicks or keystrokes. The helper checks focus and pointer placement before scrolling. An unexpected target can interrupt the test. Check for leftover windows after an interruption.

In **Advanced benchmark → Desktop sessions**, select **Run Desktop Light check** as your regular user. Choose **Light only** for an isolated measurement or **Append Light** to keep your other selected workloads. The equivalent CLI commands for a short check and one TEO measurement are

```bash
./idlebench.py --check-desktop-light
sudo ./idlebench.py --quick --governors teo --workloads desktop-light --runs 1 --output results/desktop-light-single
```

The check uses shorter pauses and fewer inputs without changing governors. A measured session opens a Dolphin folder with 4,096 links and a 4,096-line document in Kate, switches between those windows eight times and briefly opens Konsole running `sleep`. It sends 160 movement commands plus positioning corrections and 80 wheel commands. Six pauses total 36 seconds. Their order varies by round and stays the same across governors and retries. Dataset creation and window cleanup take place outside the timed interval.

The default `--input-backend auto` checks the local ydotool event format on a private socket before selecting direct socket input. It can fall back to the CLI at startup. Use `--input-backend socket` or `--input-backend cli` to require a specific backend. Compare results with the same backend and similar window layouts. If you use a custom `YDOTOOL_SOCKET`, make sure it reaches the benchmark through sudo.

The HTML report summarises each session. See `workload.txt` for the action timeline and `desktop.log` for diagnostics. The helper listens for KWin activation and caption changes and checks whether the requested window is already active. Launch timing runs from process creation to confirmation of the matching active window. The original session median covers eight explicit switches. The summary also gives each application equal weight. Neither metric measures the first visible frame. Wheel counts describe commands sent, so check visually that both views scroll. Helper CPU time excludes KWin, the applications and child processes such as the CLI.

For a three-round comparison with the governors available on your machine, run

```bash
sudo ./idlebench.py --quick --governors menu,teo,nap --workloads desktop-light --runs 3 --output results/desktop-light-comparison
```

Start with **Desktop Light summary** to see how much power the governors used and whether the same pattern held across rounds. Each meter uses its lowest whole-session median as the reference for both active blocks and pauses. A negative phase difference means a governor used fewer watts than that reference during that phase. Energy differences in joules add up the actual phase readings across paired rounds.

**Focus and power** shows CPU package power, platform power (PSys) where available and the time to confirm focus. The two meters may overlap. Read them separately. A lower latency can come with higher power, so the report shows the absolute differences between the fastest and lowest-power medians when they differ. These are descriptive results.

**Equal-app focus** first takes the median switch time for each destination within a round. It averages those medians, then takes the median of the round averages. For example, 4, 2 and 0.6 ms give 2.2 ms for that Everyday round. Light v2 uses Dolphin and Kate. Everyday adds the browser. A missing destination prevents a complete comparison. Expand **All switches** to compare the original session and pooled medians. Older two-switch Light sessions retain their original summary.

**Round consistency** compares every governor pair separately for each destination and application launch. **Slow focus switches** lists individual switches at least twice the pooled median for that governor and destination, with their round and position. The threshold helps locate unusual samples. All samples remain in the analysis.

The summary compares the same round numbers. **Consistently higher** or **Consistently lower** requires at least three rounds with a gap over 5% in the same direction every time. **Within 5%** means all paired gaps fall inside that band. **Mixed** includes reversals and smaller gaps in some rounds. Warnings or too few rounds limit interpretation. Missing or duplicate sessions and detected supply or NAP configuration changes suppress comparisons. These labels describe this run and do not affect governor scores.

**Ranking changes** means the order of at least one pair depends on how focus timings are combined. Small differences can change the order. The summary also highlights a residency gap of at least five percentage points, checking deeper package states first. Residency alone cannot establish the cause of a power difference.

The report plots focus latency, package power, interrupts per second and the change in the NAP prewake counter across rounds. The overview takes the median of session medians. **Individual focus switches** pools all recorded switches and shows every timing by round and destination. These two summaries can rank close results differently.

The report lists pointer corrections by governor. Each correction adds a scheduled 120 ms wait during active use. With at least three rounds, **First launch check** flags a first-round launch that exceeds the median of the same governor’s later launches by at least 25% and at least 20 ms. This diagnostic threshold is provisional. A slow launch can have several causes and stays in the results.

The prewake snapshots include setup and cleanup. A falling count alone cannot identify its cause. Inspect the planned governor order and the spread of individual rounds before interpreting a difference.

The privileged benchmark preflight prints the available phase meters before measurements begin. The short desktop check only tests the interaction sequence. On machines exposing the same package twice, the runner prefers a readable `intel-rapl` counter and uses `intel-rapl-mmio` as a fallback. Check `manifest.json` for the selection and `workload.txt` for the actual sources and boundary snapshots. A change of source during the run invalidates the attempt.

When Linux powercap exposes readable package counters, the relay takes 12 snapshots at the boundaries of five active blocks and six pauses. It adds energy across packages and divides by the time spent in each phase to obtain average watts. The short Konsole session belongs to the active block. Background work can continue during a pause. The full turbostat measurement includes relay startup and shutdown, so its energy can differ slightly. Missing readings leave phase values blank.

Where supported, the PSys counter measures platform energy over the same active blocks and pauses. PSys coverage is hardware dependent and can include CPU package energy. Never add the two. A failed PSys reading leaves valid package readings intact and vice versa. Historical session totals cannot reconstruct missing phase readings.

Desktop Light version 2 changes both timing and pacing. Use a fresh results directory. You can still open version 1 results and reconstruct IRQ rates and NAP counter changes from raw logs. Keep the versions separate for stability comparisons.

## Desktop Everyday (experimental)

Desktop Everyday extends the Plasma Wayland workload with a local browser page and file tasks inspired by hC-autofdo v1.5.1. Use it to compare the same sequence of actions across governors. It is opt-in, runs independently of Desktop Light and leaves the overall scores unchanged.

You need the Desktop Light prerequisites plus one supported browser. Automatic selection tries `brave`, `brave-browser` and `chromium` in that order. Use `--everyday-browser chromium` or select **Browser** in the TUI to pin the executable. The runner records the actual choice. Use the same browser and input backend for comparisons.

**Save your work, leave the screen unlocked and keep the mouse and keyboard untouched.** The check and benchmark both move the real pointer and scroll. Neither sends clicks or keystrokes. The browser opens a generated local page with a fresh temporary profile in a normal Wayland window on your desktop session bus. The workload needs no website or account. The browser runs with its ordinary network permissions. A first-run dialog, missing window title or unexpected focus change can interrupt the session.

To troubleshoot startup, run `./idlebench.py --check-everyday-browser` as your desktop user. This opens only the local page and checks that its window still has focus after four seconds. Leave the window active. The check needs no ydotool input and prints browser diagnostics in the terminal. Add `--everyday-browser brave` to test that executable specifically.

Everyday requests GTK integration for Brave and Chromium by default. This avoids a Brave startup crash observed on Plasma when the browser selected its own toolkit. To test automatic selection, use `--everyday-toolkit auto` or choose **Browser toolkit → auto** in the TUI. Use the same setting for checks and measurements. Both modes request native Wayland and leave the KDE applications’ Qt settings alone.

Everyday passes available `LANG`, `LANGUAGE`, `LC_MESSAGES` and `LC_ALL` values to the browser. Compare the check output with the benchmark startup line because sudo may filter variables. The raw manifest and local HTML report record the requested toolkit and language variables. The browser decides which translations to use. The generated notes stay in English. Resume and A/A comparisons require matching settings. Reduced public exports omit language variables.

In **Advanced benchmark → Desktop sessions**, run **Run Desktop Everyday check** as your desktop user. Check that the page, Dolphin and Kate all scroll. Choose **Everyday only** for a standalone run, **Light + Everyday only** for both sessions or an **Append** mode to keep your other selected tests. The CLI equivalents for a short check and a single TEO measurement are

```bash
./idlebench.py --check-desktop-everyday
sudo ./idlebench.py --quick --governors teo --workloads desktop-everyday --runs 1 --output results/everyday-single
```

The short check exercises all four applications and all file tasks with fewer inputs, three explicit switches and shortened pauses. It leaves the governor unchanged. A measured session uses five active blocks separated by six pauses totalling 60 seconds. The helper opens Dolphin, Kate and a browser, returns to each application four times and briefly runs Konsole. It sends 240 pointer moves plus positioning corrections and 120 wheel commands. The order of pauses varies by round and is shared across governors and retries.

Before timing begins, the helper generates 128 text files of 32 KiB each in its temporary directory. The first four blocks each include one file task in sequence.

1. Copy the 4 MiB dataset and rename the copied directory.
2. Search all notes and verify the expected 32 matches.
3. Create a ZIP archive with a fixed compression level.
4. Restore the archive and compare all 128 files byte for byte.

File tasks run as the desktop user. Their timings include worker startup. The temporary directory may reside in RAM, and caches can affect the results. Treat these as desktop operations, not as storage throughput measurements.

To regenerate an Everyday report, use the directory containing its manifest. Choose a fresh output filename to keep the original HTML.

```bash
python3 report.py results/desktop-everyday-9950X-3runs --output everyday-updated.html
```

The HTML report keeps Light and Everyday separate. It includes browser activation, focus by destination, each file task, package and available PSys phase readings, and controller CPU time. The latter excludes browser and file worker processes. Focus confirmation cannot establish when a frame was displayed. The workload column distinguishes sessions sharing the existing `light_*` CSV metrics. File task durations use `everyday_*_ms`. Inspect `workload.txt` for the timeline and `desktop.log` for errors.

## Desktop Multitasking (experimental)

How much does a recurring background job change application starts, focus switching and energy use? Multitasking repeats the Everyday foreground and pause schedule. One separate process runs as the desktop user. It reads a private copy of the generated notes before measurement, then compresses the same 4 MiB block in memory with zlib level 1. Each job decompresses the output and checks it byte for byte. This models intermittent CPU and memory activity. It does not write backups, scan your home directory or use a network service.

Use the Everyday prerequisites and leave the desktop unlocked and untouched. The short check moves the pointer, scrolls and runs 11 background jobs (44 MiB, four periodic jobs plus three switches and four launches) without changing governors. In **Advanced benchmark → Desktop sessions**, select **Run Desktop Multitasking check**. Then choose **Multitasking only** or **Everyday + Multitasking only** under **Workloads**. Both share the browser, toolkit and input selections.

```bash
./idlebench.py --check-desktop-multitasking
sudo ./idlebench.py --quick --workloads desktop-multitasking --runs 1 --output results/multitasking-test
```

For a comparison, include both workloads in the same run.

```bash
sudo ./idlebench.py --quick --governors menu,teo,nap \
    --workloads desktop-everyday,desktop-multitasking --runs 3 \
    --output results/everyday-multitasking
```

**Multitasking v3** processes 384 MiB in 96 jobs. Start a fresh run when switching from v1 or v2. The report generator can still read those runs and recover synchronization details from v2 raw timelines.

- **80 periodic jobs** follow a 1.2 s schedule. About 200 ms before a planned switch or launch, the controller reserves the worker during the existing pause or final two scroll steps. A running job can finish. New periodic work waits until the targeted job completes, then resumes on the original schedule. A periodic job that finishes after its slot counts as an overrun.
- **16 targeted jobs** cover 12 focus switches and four launches. The worker finishes any previous job, begins a new one and confirms that it has processed the first 64 KiB. Only then does the foreground timer start. Each action waits for its own confirmation. Total sync wait is shown separately. It contributes to session duration and power.
- **Targeted overlap** counts an action only when its own job is still running at the start of the timed action. A periodic job cannot make up for a miss. Simultaneous execution on different cores is possible. Overlap alone does not establish CPU contention.
- **Synchronization and duration coverage** shows per-round wait times, requests made during periodic jobs, fully covered switches and the median share of launch time spent overlapping each assigned job. With 16 samples, nearest-rank p95 equals the maximum. The 20 ms warning is exploratory. The focus sensitivity check drops switches above that threshold and recomputes equal-app focus only when all three apps remain. All recorded actions still contribute to the main results.
- **Background compression** reports worker CPU time and elapsed job durations. The controller CPU figure excludes the worker. Foreground pauses can contain background work. Missing or invalid jobs fail the measurement. Incomplete overlap produces a warning and prevents a paired interpretation. The short check requires 3/3 switches and 4/4 launches.
- **Background work · paired changes** shows the median of Multitasking minus Everyday within each round for each governor. Positive values mean longer timings or higher power. Expand **Round consistency** to see changes relative to Everyday by round, including individual applications. A consistent direction requires every paired change to exceed 5% in that direction. This descriptive band does not establish statistical significance. Incomplete rounds, changed settings and row warnings suppress the comparison. Governors rotate, while workloads run in the selected order. Reverse workload order in a second run to investigate cache effects.

For raw timing data, see `workload.txt`. The worker records `background.spans_ms` relative to session start. Each entry in `background.targets` gives the zero-based job and foreground event indices followed by the confirmation time in milliseconds. Foreground events record `sync_ms` separately from `elapsed_ms`. Standard profiles and scores are unchanged.

## Desktop responsiveness (experimental)

Start **Desktop check** from the main menu as your desktop user. It shows the runner version and tries eight unloaded Kate/Dolphin pairs with Persistent, Fixed and Normal GC. No governor changes or sudo are involved. Press Enter after the check to return to the menu.

In **Advanced benchmark → Desktop responsiveness**, switch **Enable desktop tests** to **Yes**. Desktop tests are off by default. Choose any combination of **Idle (0%)**, **Medium load (50%)** and **Full load (100%)**. The estimated duration and measurement count update as you change the selection.

- Leave **Include synthetic tests** enabled to append the selected desktop loads to the benchmark.
- Choose **No** to run only the selected desktop loads. Your synthetic selection is preserved while you edit this benchmark. Turning desktop tests off restores that selection.
- Choose **Focus mode**, **Switch interval** and **Python cyclic GC**. **Run desktop check** uses these settings for eight unloaded pairs and returns to the same submenu. The check is available even when desktop measurements are off.

For a short validation, select **Quick** first, choose **TEO** as the only governor if available and set **Repetitions** to **3**. Enable desktop tests, disable synthetic tests and leave only **Medium load** selected. Return with **Back** or **Q**. **Start** should show three measurements. Desktop measurements are diagnostic and leave both scoring methods unchanged.

Use an unlocked Plasma Wayland session with KWin scripting, Kate, Dolphin and PyGObject (Arch package `python-gobject`). Leave `wayland_display` set to `auto`. The check and TUI use the active `WAYLAND_DISPLAY`. If the variable is unavailable, the runner looks for a single user-owned `wayland-N` socket. The TUI passes its selection through sudo. For multiple sessions, pass `--wayland-display "$WAYLAND_DISPLAY"` on the CLI or set the socket name in `config.json`. The runner uses the invoking user's session bus and launches the helper with that user's credentials. The focus test alone requires no input injection daemon.

Save any open work and park the pointer outside the **Dolphin test window**, including its title bar and borders. When Kate fills the screen, move the pointer over an area of Kate that Dolphin does not cover. Keep it still throughout the run. The helper checks only the temporary Dolphin window, even when Kate has focus. It never moves the pointer or stores coordinates. Missing or ambiguous Dolphin geometry or unavailable cursor information gives **unknown**.

During `--check-desktop` and the initial baseline, an **inside** result gives you up to 10 seconds to move outside Dolphin. The helper rechecks about twice per second and continues as soon as it detects **outside**. After the timeout it continues with a warning. The standalone check reads the position again after the last focus pair and prints both the start and end states. A successful focus test only confirms window switching.

Timed benchmark blocks use one pre-measurement snapshot. Keep the pointer still during these blocks. No polling runs inside a timed focus loop.

Leave the desktop untouched. Temporary Kate and Dolphin windows take focus repeatedly. The helper asks KWin to close windows with the run's unique token on exit. If cleanup is interrupted, check for leftover test windows. Disable automatic locking during the test if inhibition is unavailable.

```sh
# Verify eight focus pairs without sudo, background load or governor changes
./idlebench.py --check-desktop

# Only the focus workload, once per available governor
sudo ./idlebench.py --quick --workloads desktop-0 --output results/focus-smoke

# Standard benchmark with all three additional loads
sudo ./idlebench.py --profile standard --desktop-focus all --output results/standard-focus
```

For CLI runs, `--desktop-focus idle` appends only the unloaded test. Use `--workloads desktop-0,desktop-50,desktop-100` for a standalone comparison. A focus-only selection has no overall score. The older custom `desktop_command` workload is separate.

When a desktop workload is selected, a short baseline runs before the first governor change. It uses the current governor, 16 Kate/Dolphin pairs and no background workers. Allow about 17 extra seconds at the default interval. Resume creates a separate baseline if desktop blocks are still pending. Each launch stores its reference in `desktop-session-N/baseline.json`. These samples are excluded from round statistics and scoring.

Worker counts are zero, half the available logical CPUs rounded down, or one per available logical CPU. Workers continuously hash 16 KiB blocks. They are scheduled normally. Check actual Busy % in the report. The middle setting requires at least two logical CPUs.

The measurement alternates Kate and Dolphin, sleeping 250 ms after each activation by default. Quick collects 120 pairs per measurement and Standard or Extended collects 240. Elapsed time includes focus delays. Application startup, the initial focus check, worker startup and cleanup take place outside the turbostat interval. The interval includes a small relay process and the KWin script calls. The estimate includes approximate setup time.

To check whether regular pauses influence the timing pattern, choose **Jitter** in the TUI after opening **Switch interval**. On the command line, run the same workload twice with different pause settings.

```sh
sudo ./idlebench.py --quick --workloads desktop-50 --runs 3 --focus-interval fixed --output results/focus-fixed
sudo ./idlebench.py --quick --workloads desktop-50 --runs 3 --focus-interval jitter --output results/focus-jitter
```

**Fixed** uses 250 ms. **Jitter** varies the requested pause from 200 to 300 ms with an exact mean of 250 ms per application. Each round uses its own seed (1404 for round one, then 1405, 1406 and so on). Governors, retries and resumed measurements share the same schedule for a given round and pair count. Actual time between requests also includes processing and scheduling delays. Compare the two reports separately. A/A analysis requires matching pause settings.

For a wider timing check, **Short** requests 125 ms and **Long** requests 500 ms. Both keep the same number of activations. A Quick block spends 30, 60 or 120 seconds in planned pauses with Short, Fixed or Long respectively. Check the estimated runtime before starting.

Select **Persistent** (default) or **Legacy** in the TUI. Both modes time the trip to KWin and back to the helper, including IPC and scheduling. Neither measures physical input or the time until the monitor displays a frame.

- **Persistent** loads one script for each governor, workload and round before sampling. KWin asks for the next target over D-Bus and waits for the helper to reply. The interval begins with that reply and ends at the activation confirmation. The script is released after measurement.
- **Legacy** starts timing when the helper writes the script and includes loading it for each activation. Timing ends at focus confirmation. Unloading follows the timed interval. The report also shows dispatch to confirmation separately. This mode follows the focus protocol used by hC-regression-tester v0.5.1. The isolated workload omits file operations and other application phases.

Use a fresh output directory for each mode. There is no automatic fallback. A/A comparisons and calibration reuse require matching modes. Run the short check before a longer measurement.

```sh
./idlebench.py --check-desktop
./idlebench.py --check-desktop --focus-mode legacy
sudo ./idlebench.py --quick --workloads desktop-50 --runs 3 --focus-mode persistent --output results/focus-persistent
sudo ./idlebench.py --quick --workloads desktop-50 --runs 3 --focus-mode legacy --output results/focus-legacy
```

Run each command separately under comparable conditions. Compare the trend and order effects within each mode. Absolute times cover different intervals. For repeated comparisons, alternate which mode runs first.

### Checking Python garbage collection

The **Python cyclic GC** menu controls the desktop helper during each sampling loop. **Normal** (default) leaves the runtime alone and installs no callback. **Trace** records automatic and explicit collections. **Disabled** temporarily suspends automatic cyclic collection while keeping callbacks active for explicit collections. The helper restores the previous state even if sampling fails. Reference counting continues in every mode. Other processes, including KWin and the background workers, are outside this measurement.

For a short diagnostic, keep the governor, load, pause and focus protocol constant. Substitute any available governor for `teo`. Start with the first run and check for overlaps before trying the second.

```sh
./idlebench.py --check-desktop --focus-gc trace
sudo ./idlebench.py --quick --governors teo --workloads desktop-50 --runs 3 --focus-gc trace --output results/gc-trace
sudo ./idlebench.py --quick --governors teo --workloads desktop-50 --runs 3 --focus-gc disabled --output results/gc-disabled
```

Use `--focus-gc normal` to check whether tracing itself changes the pattern. Review different modes in separate reports. Resume restores the saved mode. A/A comparisons and calibration reuse require matching settings.

## Understanding results

Open `report.html`. **Simple view** opens with **Your results at a glance** and **Measurement quality**. Select **Detailed view** at the top for the full report, including scores where available, diagnostics and individual measurements. Use the arrow keys when the view selector has focus. Both views work offline without JavaScript. An optional inline script adds **Expand all details** and **Collapse all details** for the technical sections. Printing uses the selected view.

Start with the recommendation. The starting governor is the one recorded before the benchmark. Your current setting may have changed since then.

- **First impression only** applies to fewer than three rounds. A governor that looks promising has an early lead under the existing scoring rules. Keep your settings and use Standard to check repeatability.
- **Keep** means the starting governor is among the leading options for your selected priority. **Consider switching** requires a clear alternative for that priority. With all priorities shown equally, these recommendations require agreement across all three. Everyday balance, Lower energy use and Faster responses correspond to Balanced, Efficiency and Responsive.
- For **Faster responses**, you can check how synthetic results translate to application launches and window switching on KDE Plasma Wayland. Choose **Advanced benchmark → Desktop sessions → Everyday + Multitasking only**.
- **CPU package power** highlights the largest absolute gap of at least 0.50 W and 25% relative to your starting governor. The report compares medians for the same workload and requires valid positive readings with the same direction in every round. This display filter leaves scores unchanged. A single workload cannot predict battery life.
- Desktop comparisons use window activation and CPU package power. The summary highlights changes above 5% relative to the starting governor in the same direction in every round. The displayed differences use the medians. Open the table for the absolute readings. A faster activation can still be too small to notice, and application launches can behave differently.
- Missing measurements, warnings or a starting governor outside the tested set prevent a personal switch recommendation. The summary describes one run. Compare independent runs to assess reproducibility.

### Reading measurement quality

Completion counts distinct planned measurements. The checks call out problems such as changed power settings, background activity and missed overlap. A successful retry counts once. Archived failed attempts are listed separately. Reduced public exports omit background logs, so the summary can only assess the available evidence.

**Preliminary** means fewer than three rounds. **Repeated measurements** describes a single run with at least three rounds. **Review needed** highlights an issue with coverage, comparison or recorded checks. A complete run can still have variable latency or power readings.

The coloured bars show how many measurement series had low variation. Each series follows a single metric for one governor and workload across rounds. The summary uses the existing spread rules for scored synthetic metrics, desktop package power and equal-weight window activation. The latter uses each application's median within the round. Expand **How to read variation** for counts and definitions. The bars describe the consistency of the readings, not confidence in a governor.

In Detailed view, look at **Round consistency** to see whether the leader changed across rounds. Use **Metric stability** to identify the measurements behind those changes. A governor can lead in every round by too little to earn a clear recommendation.

New runs use **Method 4** and save `report.html` and `recommendation.txt`. To compare scoring methods on a saved run, choose **View results** in the TUI and select a method. You can also run these commands offline without sudo.

```sh
python3 report.py results/quick --method 4
python3 report.py results/quick --method 3
python3 recommend.py results/quick --method 4
python3 recommend.py results/quick --method 3
```

Reanalysis writes `report-method4.html` and `recommendation-method4.txt` or their Method 3 equivalents. The original reports and measurements stay in place. Both commands default to Method 4 and accept `--output` for a custom filename. You can reanalyse compatible runs from earlier versions without repeating any workloads.

### Reading desktop results

Open **Desktop responsiveness** in `report.html` for each application's median, p90, p95, p99 and maximum in milliseconds. Each table cell uses the median of the per-round summaries. Check the number of samples before drawing conclusions about tails. The same section shows package power, energy, duration, Busy % and available C-state residency. Raw ordered timings are in the measurement's `workload.txt`. Inspect `desktop.log` for helper errors.

Under **Metric stability → Desktop timing and order**, **Focus latency distribution** shows 0.25 ms bins and the fraction of focus changes above 6 ms. The threshold falls in a gap observed on one Ryzen 9 9950X. Other systems can have very different distributions. Open **Switch positions above 6 ms** to check whether slower events recur at similar positions. Earlier desktop results can be reanalysed when the ordered samples are still available. Reduced public exports omit the raw observations.

In `workload.txt`, `trace.start_ns` records monotonic measurement start times relative to the first activation in that block. `trace.pause_ms` records the requested pause **after** each activation. Both arrays alternate Kate and Dolphin starting with Kate. For example, the pause at index 0 precedes the activation at index 1. The last pause remains inside the measurement interval.

**Python garbage collection** shows how many slow (>6 ms) and faster (≤6 ms) activations intersect a collection. Each activation counts once even when several collections overlap it. The duration columns include only the portions inside the timing window. Collections between activations contribute to the collection count alone. Open **Overlapping activations** for the individual measurements. A trace with zero collections differs from an unavailable trace. Coincidence alone cannot identify the cause of a delay.

The helper stores `trace.gc_events` as arrays of `[start_ns, stop_ns, generation]` on the same time axis as `trace.start_ns`. An event can start before the first activation. The standalone stability analysis writes `desktop-gc.csv` for traced blocks. Public exports keep the mode and omit event traces. Historical runs have no GC data.

With at least three rounds or three comparable runs, **Desktop focus pairs** compares median focus times separately using a provisional 5% band around the faster median. See `desktop-pairs.csv` and `stability.json`. The band describes repeatability and makes no claim about perceptibility. Keep display configuration, compositor settings and application versions constant.

Under **Desktop session**, check the launch baseline, system uptime, KWin process age and installed Plasma and KWin versions where available. Process age is measured from the start of the compositor. A new compositor can be younger than the login session. KWin CPU time per switch includes other compositor work during the sample loop. Use the same pointer placement and comparable session conditions across runs. The reduced public export omits the baseline, pointer checks and session ages.

A review warning marks a change of at least 20% in either direction between the first and last available rounds for the same run, governor and workload. This provisional rule checks the Kate and Dolphin medians and KWin CPU time per switch. Inspect the intermediate rounds and any changes in the session before attributing a difference to the governor. The unloaded baseline is never compared with loaded blocks for this warning.

**Desktop timing and order** compares the median of the first quarter of each ordered sample series with its last quarter. It also tracks round medians and counts first places by governor position in the schedule. Review flags a position leading every complete round (minimum three). Exact ties are counted separately. These checks are diagnostic and do not apply the 5% pairwise band.

The report includes script setup, median dispatch times, legacy load and unload medians and KWin process snapshots where available. CPU time is cumulative, RSS is resident memory. Changes include other compositor activity. The standalone analysis writes `desktop-drift.csv`. For older desktop runs without saved positions it reconstructs positions from the scheduled rotation and reads quarter medians from validated raw samples. Missing timings remain blank.

## Methodology and scoring

Method 4 and the historical Method 3 use the same category weights (percent).

| Priority | Idle efficiency | Mixed efficiency | Wakeup latency | Responsiveness | Throughput |
|---|---:|---:|---:|---:|---:|
| Efficiency | 35 | 35 | 10 | 10 | 10 |
| Balanced | 25 | 25 | 20 | 20 | 10 |
| Responsive | 10 | 15 | 30 | 35 | 10 |

Scores use the median for each metric. Values within the tolerance of the best result receive full credit for that metric. Method 4 uses the larger of 5% and 2 µs for cyclictest and schbench wakeup latencies. For schbench request latencies the minimum is 10 µs. Method 3 uses a 10 µs minimum for both. Both methods use 2% for other metrics, with a minimum of 0.02 W for package power.

A clear recommendation requires a lead of more than two points over each alternative in every paired round and overall. With three or more rounds, Method 4 also accounts for variation in the lead. For each competitor, it takes the median absolute deviation (MAD) of the signed round score gaps and adds it to the two-point threshold for the overall lead. For example, a MAD of 1.5 points requires an overall lead above 3.5 points. This changes only the recommendation. The scores keep their original weights.

For Standard and Extended runs with at least three complete, scorable rounds, **Round consistency** follows the overall scores. Read across a priority to see who led each round. A shared first place counts as one tied outcome. Expand **Scores and gaps** to check how often each full ranking occurred, the individual scores and the distance between first and second. Rankings use unrounded values, so two displayed scores can look identical. Even a 5/5 leader can fall short of the recommendation margin.

Open **Scoring details** under a priority in the HTML report to see which comparisons passed the overall and per-round checks. A negative round gap means the other governor led in that round. Runs with fewer than three repetitions show preliminary results without a scoring table. Missing metrics and quality failures can prevent scoring. These are descriptive heuristics, not statistical confidence intervals. C-state counters are diagnostic, not scored. Package energy is not total system energy or battery life.

Raw per-measurement data, summary.txt, summary-full.txt, recommendation.txt, diagnostics.txt and results.csv remain available. Failed workload attempts are archived separately and retried once. The background monitor samples process activity outside the measurement window and provides diagnostics for sustained background activity.

When started through sudo, hC-idlebench copies new and changed files to the output directory after each measurement and makes a full copy on exit. Let the runner finish before archiving the results.

### Measurement timing

Use `ts_duration_s` for the interval reported by turbostat. The runner records how long the command took in `elapsed_s`. Their difference, `wrapper_delta_s`, includes startup and shutdown outside the turbostat interval. It cannot tell you how much CPU time the benchmark itself consumed. CPUIdle snapshots bracket the command, with thermal scans and file writes outside those snapshots.

The runner checks system power supplies at both boundaries. If it finds a relevant supply at the start, it also samples the detected paths every 15 seconds by default (`power_sampling_enabled=1`). Otherwise it skips the sampling thread. A transient connection between checks can go unnoticed. Battery discharge uses the time between boundary samples (`power_window_s`).

### NAP diagnostics and measurement quality

Per-measurement `nap-before.json` and `nap-after.json` snapshots capture available configuration values and diagnostic data from `structure`, `latency` and `stats`. The HTML report includes NAP diagnostics. Configuration changes, unreadable settings or disappearance of previously recorded settings invalidate integrated recommendations. Changes in learned latency and statistics are diagnostic, not score penalties. Boundary sampling cannot detect transient configuration changes between snapshots.

Inhibitor cleanup is recorded in `inhibition-cleanup.json`, including helper termination and release information. Successful helper exit is not independent proof that the desktop released an inhibitor. Older benchmark results remain readable even when these diagnostic files are absent.

## Stability and reproducibility

### Comparing independent runs

For an A/A check, benchmark the same machine three times under the same conditions. Use fresh output directories and keep the kernel, power source, governor order, NAP settings and background activity constant. The first run sets the work amounts for the other two.

In the TUI, start the first **Advanced benchmark** with **Calibration** set to **Automatic**. For the next two runs, choose the same settings and select the first run under **Calibration**. Start each run separately. The runner validates compatibility at launch.

Choose **Stability analysis → Compare independent runs (A/A)**. Select the runs from oldest to newest with Space or Enter. The numbers show their analysis order. Choose **Continue**, then the scoring method. Read the summary in the terminal or open the HTML report. **Saved analyses** reopens reports under `reports/`. Analysis runs as your desktop user and works without a CPUIdle interface. Place each extracted run directly under `results/` with its own `manifest.json`.

The equivalent CLI sequence is

```sh
sudo ./idlebench.py --profile quick --output results/quick-aa-1 &&
sudo ./idlebench.py --profile quick --calibration-from results/quick-aa-1 --output results/quick-aa-2 &&
sudo ./idlebench.py --profile quick --calibration-from results/quick-aa-1 --output results/quick-aa-3 &&
python3 stability.py results/quick-aa-1 results/quick-aa-2 results/quick-aa-3 --output reports/quick-aa
```

Use `--calibration-from` only with your own trusted raw run from the same runner version. It reuses the race-to-idle operation counts and schbench thread settings. A five-second schbench check confirms the saved settings still reach the 10–20% system busy target. If the check fails, inspect background activity before trying again with a fresh output directory. Resume interrupted measurements with `--resume` alone and the saved output directory.

The runner records SHA-256 hashes for the Python interpreter, turbostat and selected benchmark tools (cyclictest, schbench, hackbench or mpv). A/A checks these hashes even when a tool lacks a version flag. They cover the executables at startup. Shared libraries, custom desktop commands and input media remain outside this check. Older runs without hashes use recorded tool output with a warning.

Open `reports/quick-aa/stability.html` to compare numerical rankings and recommendation sets separately. A tie shares a rank. Swapping first and second place can leave the same alternatives within tolerance. Quick results stay preliminary even across three runs. The report recomputes each full score using Method 4 by default. Add `--method 3` for historical scoring. If work differs, the report separates full scores from the narrower metric comparison. The original results stay unchanged.

### Measurement stability

Choose **Stability analysis → Within one run** to inspect repeated rounds. The terminal summary and HTML report show the round rankings for a scorable Standard or Extended run. The standalone analysis also saves full-precision scores and gaps to first place in `round-scores.csv` and `round_consistency` in `stability.json`. A/A analyses compare independent runs separately. The HTML report shows variation by governor, workload and metric. Open **View results** to regenerate a report for a saved run. For standalone HTML, CSV and JSON output, run the following commands as an ordinary user. Use a separate output directory for each analysis.

```sh
# Compare rounds in a single Standard or Extended run
python3 stability.py results/extended --output reports/extended

# Compare three independent runs of the same setup in chronological order
python3 stability.py results/quick-1 results/quick-2 results/quick-3 --output reports/aa
```

Open `stability.html` in the output directory. For a single scorable run, **Overall scores** uses the same scoring method and charts as the full benchmark report (`report.html`). Runs with fewer than three rounds are marked preliminary. A/A reports show scores for each run separately. The TUI can still open older analyses saved as `index.html`. The **Role** column distinguishes direct score inputs from diagnostic values. Quality checks can still use diagnostic values. `scores.csv` contains the per-run results for A/A comparisons with complete scores. `cyclic-thresholds.csv` shows counts and percentages strictly above 2, 5, 10, 20, 50, 100, 250, 500 and 1000 µs for each available cyclictest histogram. Each measurement pools all CPU columns. Thresholds overlap, so their percentages do not add up to 100%. Missing or overflowed histograms are omitted. Files without applicable data contain only column headings.

`stability.csv` and `stability.json` contain the ordered observations, median, median absolute deviation (MAD), range and thresholds. The report uses recorded percentiles (p50, p90, p95, p99 and p99.9 where available). Older cyclictest results can lack p90 and schbench can omit p95. Temperature uses turbostat package temperature when available, otherwise the post-workload Tctl or Package 0 sensor. Compare like sensors only.

**Pairwise consistency** compares each pair of governors on each available score input. It needs at least three rounds or three independent runs. The selected method sets the tolerance using the better value in the pair for each observation. A consistent lead means the same governor exceeded tolerance every time. Within tolerance means every observation tied. Mixed means one governor led some of the time and tied otherwise. A reversal means each governor led at least once. Missing observations make a comparison incomplete. In `pairwise.csv` and the JSON pairs, a positive gap favours the left governor. These comparisons never change the scores.

A fixed governor order in repeated Quick runs can make drift look like a consistent advantage. A repeatable wakeup advantage may have little effect on request latency. Check application performance separately before changing defaults.

One run shows variation across its rounds. A/A uses one median per independent run and reports within-run variation separately. A Quick run alone is insufficient. For A/A, use at least three full raw result directories from the same machine with matching runner, kernel, power settings, governor order, workloads and durations. Keep the actual tool builds and environment constant. Recorded metadata cannot prove hardware identity or independence. Copies with identical measurement data, missing measurements and incompatible controls are rejected. Differing work schedules exclude the affected workload, which can happen after race-to-idle recalibration.

The following provisional rules are diagnostic only. They never change scores or recommendations.

- **Variable** means the MAD exceeds one band around the median.
- **Review** means the range exceeds two bands even though the MAD stays within one band. Check individual rounds for spikes.
- **Low spread** means neither limit was exceeded. **Incomplete** marks missing values and **Insufficient** means fewer than three complete observations.
- Bands use Method 4 tolerances regardless of report method. Temperature uses 3 °C and CPU busy uses the larger of 0.1 percentage points and 5% of the median.
- Rising and falling flags require a monotonic sequence spanning more than one band. Equal adjacent values are allowed. These flags describe observation order and cannot establish thermal causation. Random workloads also vary by seed between rounds.

Repeatability alone cannot establish whether a synthetic result translates into better application performance.

## Troubleshooting

| What happened? | What to do |
|---|---|
| Guided benchmark finds fewer than two governors | Check **Advanced benchmark** for other available governors. With only one available, you can record a baseline. |
| The review lists missing commands | Install the missing tools and recheck them before starting. |
| Background activity is high | Close busy applications, let indexing finish and retry the [preflight](#background-activity-and-preflight). |
| A workload failed twice | Check the failed attempt logs. Use **Resume benchmark** with the same version, kernel and configuration after resolving the cause. |
| The HTML report does not open | Open the run's `report.html` directly in a browser or check that `xdg-open` is available. |
| The report says **Review needed** | Read the warnings in **Detailed view** before acting on the ranking. |

After an interruption, compare the active governor with the original governor recorded in the run's `manifest.json` under `original_governor`.

```sh
cat /sys/devices/system/cpu/cpuidle/current_governor
```

## Public export and privacy

```sh
python3 export_results.py results/quick public-results.tar.gz
```

The export defaults to Method 4. Pass `--method 3` for historical scoring. The reduced export excludes raw logs, command lines, process snapshots, raw NAP diagnostics and most sysfs paths. It retains CPU model, kernel release, selected measurements and available NAP settings with their two fixed sysfs keys. It retains selected diagnostic counters, known quality warnings and the number of failed attempts, but not their raw logs. Unknown warning text is omitted. Inspect it before sharing; CPU model and custom kernel names may still identify a system. It is not a complete backup and cannot be resumed. Generate public HTML from the extracted export, not from the original results. Raw results and HTML reports may contain identifying system information.

## Tested hardware and limitations

Development testing covered Intel Kaby Lake Refresh (ThinkPad T480s), AMD Zen 4 (Ryzen 7 8845HS) and Zen 5 (Ryzen 9 9950X). A Quick run with the official Arch Linux kernel (MENU and TEO only) was also validated on the ThinkPad T480s. Other hardware and desktop environments need further validation. Inhibition is best effort. Short-lived background processes may be missed; thermal stabilization is not automatic. Normal cleanup restores the original governor; forced termination or power loss cannot guarantee restoration. The experimental focus workload was tested on a Ryzen 9 9950X with Plasma Wayland and KWin 6.8.4.

## Example reports

### Desktop Everyday and Multitasking

These reduced reports use v1.7.0-rc3 measurements and the v1.8.0 report generator. Each run contains three paired rounds with MENU, TEO and NAP. Open the HTML files in a browser. Expand **Round consistency** to see how the direction of the change varies across rounds.

| Hardware | Paired report | Local copy |
|---|---|---|
| Ryzen 9 9950X | [View report](https://hellsgod.github.io/hC-idlebench/examples/Paired-9950X.html) | [HTML](docs/examples/Paired-9950X.html) |
| Ryzen 7 8845HS | [View report](https://hellsgod.github.io/hC-idlebench/examples/Paired-IdeaPad.html) | [HTML](docs/examples/Paired-IdeaPad.html) |
| Core i7-8550U | [View report](https://hellsgod.github.io/hC-idlebench/examples/Paired-ThinkPad.html) | [HTML](docs/examples/Paired-ThinkPad.html) |

### Synthetic benchmarks

Open the [Guided Quick example](docs/examples/Guided-Quick-IdeaPad.html) locally to see a preliminary result for **Faster responses**. Compare it with the [IdeaPad Extended](docs/examples/IdeaPad.html) or [ThinkPad Extended](docs/examples/ThinkPad.html) report for repeated measurements. These examples use saved runs reanalysed with v1.8.0. The desktop CPU and stock Arch examples below retain their historical report layouts.

| Hardware | Architecture | Profile | Report |
|---|---|---|---|
| AMD Ryzen 9 9950X | Zen 5 | Extended | [View report](https://hellsgod.github.io/hC-idlebench/examples/Desktop.html) |
| AMD Ryzen 7 8845HS | Zen 4 | Extended | [View report](https://hellsgod.github.io/hC-idlebench/examples/IdeaPad.html) |
| Intel Core i7-8550U | Kaby Lake-R | Extended | [View report](https://hellsgod.github.io/hC-idlebench/examples/ThinkPad.html) |
| Intel Core i7-8550U (Arch Linux kernel) | Kaby Lake-R | Quick | [View report](https://hellsgod.github.io/hC-idlebench/examples/Arch.html) |

These illustrate the report format, not universal governor rankings.

## Development and validation

Run the automated regression tests without sudo:

```sh
python3 -m unittest discover -s tests
```

Read the [v1.8.0 release notes](RELEASE-NOTES-v1.8.0.md) for upgrade instructions. See [CHANGELOG.md](CHANGELOG.md) for version-specific changes.

## License

GPL-3.0-only. See LICENSE. The desktop helpers retain their GPL-3.0-or-later notices. Desktop Light adapts input handling from hC-autofdo v1.4.0. External benchmark tools are separate projects with their own licenses.
