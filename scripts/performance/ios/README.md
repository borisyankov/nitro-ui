# iOS Simulator performance

The [iOS Simulator performance workflow](../../../.github/workflows/ios-performance.yml) compares two Nitro UI commits on one standard GitHub-hosted Intel Mac (`macos-26-intel`). Start it manually with two full commit SHAs. Leave both blank to measure two builds of the same revision (A/A). Select the positive control with identical revisions to run a second comparison with eight extra layout passes in the candidate (+6.25% work).

Set the repository variable `ENABLE_IOS_PERFORMANCE=true` to run a comparison on pull requests touching the Yoga provider, layout interface, or benchmark. A PR uses the fixture and driver from its base revision. Each revision supplies its own production layout library. The workflow has read-only repository access. A successful check means the two apps produced valid measurements. The job summary shows the estimated change and its uncertainty.

## What one launch measures

The fixture mounts 32 rows of eight UIKit views. On the main thread it warms up the layout, opens PerfKit's `ThreadBenchmark`, changes all 256 leaf widths, solves with Nitro UI's Yoga provider, and applies the resulting frames. One sample covers 128 of these passes. It verifies the final geometry and the number of frame updates after closing the measurement window. The fixture compiles the released iOS timing implementation from PerfKit v0.2.1 using its pinned commit and SHA-256 digest.

Both apps are Release builds with different bundle IDs installed on one iPhone 17 simulator running iOS 26.5. The outputs are wall time and main-thread CPU time for the layout work. App launch, tree construction, and verification fall outside the timed section. The simulator executes on the Mac's CPU. Physical-iPhone frame pacing, GPU rendering, JavaScript, and hardware performance counters are outside this fixture's coverage.

## Reading the comparison

Each app writes its nonce and process ID with the result, then exits. The driver validates the result and waits for that process to exit before launching the next arm. A failed launch ends the experiment and leaves the completed samples in the artifact.

The driver discards two warmup pairs, randomizes which arm launches first, then alternates AB and BA. Each two-pair block yields an order-balanced log ratio. The report converts the median block ratio to a percentage change. Positive means the candidate took longer.

The job finishes the requested 16, 32, or 64 pairs. At each planned checkpoint it computes rank-based intervals with simultaneous 95% coverage across both metrics and all planned checkpoints, assuming independent blocks with a common median. It records when both intervals first fit within five percentage points of their respective estimated changes. That precision target is separate from the size of regression a maintainer considers acceptable. For example, an interval from −2% to +6% still allows a 5% slowdown.

The Actions artifact contains `session.json` with revisions, launch order, host and simulator details, `raw.jsonl` with each launch, and `results.json` and `summary.md` with the checkpoint estimates. Each calibration and positive control has its own directory. Reported checkpoint time covers measured launches. Build, simulator boot, installation, and warmup also count toward CI latency.

## Calibration

Both apps used Nitro UI commit `9c13ee891421`. The table shows the change at 32 pairs with simultaneous 95% intervals. Each positive control added 6.25% more layout passes.

| Host and experiment | Measured launches | Wall-time change | Main-thread CPU change |
| --- | ---: | ---: | ---: |
| GitHub Intel, identical builds | 4m06s | −1.11% [−20.02%, +15.65%] | −0.54% [−8.85%, +6.78%] |
| GitHub Intel, positive control | 4m38s | +4.63% [−7.62%, +21.48%] | +8.48% [−0.61%, +19.13%] |
| GitHub ARM, identical builds | 1m56s | −7.44% [−15.28%, +11.62%] | −7.46% [−15.07%, +11.45%] |
| GitHub ARM, positive control | 1m37s | +6.23% [−4.21%, +16.05%] | +6.30% [−3.83%, +15.97%] |
| Local M2 Pro, identical builds | 2m39s | −0.63% [−2.74%, +1.82%] | −0.64% [−2.70%, +1.80%] |
| Local M2 Pro, positive control | 2m25s | +6.43% [+5.07%, +8.79%] | +6.43% [+5.11%, +8.84%] |

The Intel job waited 36m46s and took 24m21s to run both experiments. The ARM job used an iPhone 17 simulator on iOS 27.0, waited 1h43m for a runner and took 11m48s to run. At 32 pairs the hosted intervals still allowed both zero change and a 5% slowdown. The local simulator used iOS 27.0 on an iPhone 18 Pro device model. Both local comparisons reached the five-point precision target by 16 pairs. [Intel run](https://github.com/margelo/nitro-ui/actions/runs/47147452527) · [ARM run](https://github.com/margelo/nitro-ui/actions/runs/47147360586)

A second completed Intel comparison ran identical builds for 64 pairs in 9m01s of measured launches. Wall time was −1.78% [−15.25%, +4.23%]. Main-thread CPU time was +1.29% [−7.47%, +7.47%]. Wall time ruled out a 5% slowdown in that run. CPU time still allowed one, and neither metric reached a five-point interval radius. One earlier attempt stopped after three complete pairs when CoreSimulator exceeded its 60-second launch timeout. The repeat allowed 180 seconds for the launch command. No failed samples were retried or pooled. [64-pair result](https://github.com/margelo/nitro-ui/actions/runs/47164590706) · [Incomplete attempt](https://github.com/margelo/nitro-ui/actions/runs/47157888129)

## Release Harness renderer smoke

The manual **iOS Release Harness smoke** workflow launches the full example app three times on the same iPhone 17 simulator. Each fresh process runs the two React workloads from [PR #774](https://github.com/margelo/nitro-ui/pull/774). The first mounts 256 rows and checks every native label. The second keeps 64 views mounted through 31 renders and checks their identities and final properties. PerfKit 0.2.1 measures elapsed time and CPU time on the Hermes thread. Each launch produces a JSON report with its assertions, timings and compiled framework ID.

The workflow checks out the workload at a pinned commit while the Android suite is in review. The staging script copies its TSX into a disposable checkout, updates the two pre-rename package imports, and selects it through the example Xcode target's entry. Three launches verify the integration. A regression estimate requires paired runs of two builds.
