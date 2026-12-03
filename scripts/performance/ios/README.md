# iOS Simulator performance

The [iOS Simulator performance workflow](../../../.github/workflows/ios-performance.yml) compares two Nitro UI commits on one GitHub-hosted Mac. Start it manually with two full commit SHAs. Leave both blank to measure two builds of the same revision (A/A). Select the positive control with identical revisions to run a second comparison with eight extra layout passes in the candidate (+6.25% work).

Set the repository variable `ENABLE_IOS_PERFORMANCE=true` to run a comparison on pull requests touching the Yoga provider, layout interface, or benchmark. A PR uses the fixture and driver from its base revision. Each revision supplies its own production layout library. The workflow has read-only repository access. A successful check means the two apps produced valid measurements. The job summary shows the estimated change and its uncertainty.

## What one launch measures

The fixture mounts 32 rows of eight UIKit views. On the main thread it warms up the layout, opens PerfKit's `ThreadBenchmark`, changes all 256 leaf widths, solves with Nitro UI's Yoga provider, and applies the resulting frames. One sample covers 128 of these passes. It verifies the final geometry and the number of frame updates after closing the measurement window. The fixture compiles the released iOS timing implementation from PerfKit v0.2.1 using its pinned commit and SHA-256 digest.

Both apps are Release builds with different bundle IDs installed on one iPhone 17 simulator running iOS 27.0. The outputs are wall time and main-thread CPU time for the layout work. App launch, tree construction, and verification fall outside the timed section. The simulator executes on the Mac's CPU. Physical-iPhone frame pacing, GPU rendering, JavaScript, and hardware performance counters are outside this fixture's coverage.

## Reading the comparison

The driver discards two warmup pairs, randomizes which arm launches first, then alternates AB and BA. Each two-pair block yields an order-balanced log ratio. The report converts the median block ratio to a percentage change. Positive means the candidate took longer.

The job finishes the requested 16, 32, or 64 pairs. At each planned checkpoint it computes rank-based intervals with simultaneous 95% coverage across both metrics and all planned checkpoints, assuming independent blocks with a common median. It records when both intervals first fit within five percentage points of their respective estimated changes. That precision target is separate from the size of regression a maintainer considers acceptable. For example, an interval from −2% to +6% still allows a 5% slowdown.

The Actions artifact contains `session.json` with revisions, launch order, host and simulator details, `raw.jsonl` with each launch, and `results.json` and `summary.md` with the checkpoint estimates. Each calibration and positive control has its own directory. Reported checkpoint time covers measured launches. Build, simulator boot, installation, and warmup also count toward CI latency.

## Release Harness renderer smoke

The manual **iOS Release Harness smoke** workflow launches the full example app three times on the same iPhone 17 simulator. Each fresh process runs the two React workloads from [PR #774](https://github.com/margelo/nitro-ui/pull/774). The first mounts 256 rows and checks every native label. The second keeps 64 views mounted through 31 renders and checks their identities and final properties. PerfKit 0.2.1 measures elapsed time and CPU time on the Hermes thread. Each launch produces a JSON report with its assertions, timings and compiled framework ID.

The workflow checks out the workload at a pinned commit while the Android suite is in review. The staging script copies its TSX into a disposable checkout, updates the two pre-rename package imports, and selects it through the example Xcode target's entry. Three launches verify the integration. A regression estimate requires paired runs of two builds.
