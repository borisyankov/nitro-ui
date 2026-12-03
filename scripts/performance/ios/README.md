# iOS Simulator performance

The [iOS Simulator performance workflow](../../../.github/workflows/ios-performance.yml) compares two Nitro UI commits on one standard GitHub-hosted Intel Mac (`macos-26-intel`). Start it manually with two full commit SHAs. Leave both blank to measure two builds of the same revision (A/A). Select the positive control with identical revisions to run a second comparison with eight extra layout passes in the candidate (+6.25% work).

Set the repository variable `ENABLE_IOS_PERFORMANCE=true` to run a comparison on pull requests touching the Yoga provider, layout interface, or benchmark. A PR uses the fixture and driver from its base revision. Each revision supplies its own production layout library. The workflow has read-only repository access. A successful check means the two apps produced valid measurements. The job summary shows the estimated change and its uncertainty.

## What one launch measures

The fixture mounts 32 rows of eight UIKit views. On the main thread it warms up the layout, opens PerfKit's `ThreadBenchmark`, changes all 256 leaf widths, solves with Nitro UI's Yoga provider, and applies the resulting frames. One sample covers 128 of these passes. It verifies the final geometry and the number of frame updates after closing the measurement window. The fixture compiles the released iOS timing implementation from PerfKit v0.2.1 using its pinned commit and SHA-256 digest.

Both apps are Release builds with different bundle IDs installed on one iPhone 17 simulator running iOS 26.5. The outputs are wall time and main-thread CPU time for the layout work. App launch, tree construction, and verification fall outside the timed section. The simulator executes on the Mac's CPU. Physical-iPhone frame pacing, GPU rendering, JavaScript, and hardware performance counters are outside this fixture's coverage.

## Reading the comparison

The driver discards two warmup pairs, randomizes which arm launches first, then alternates AB and BA. Each two-pair block yields an order-balanced log ratio. The report converts the median block ratio to a percentage change. Positive means the candidate took longer.

The job finishes the requested 16, 32, or 64 pairs. At each planned checkpoint it computes rank-based intervals with simultaneous 95% coverage across both metrics and all planned checkpoints, assuming independent blocks with a common median. It records when both intervals first fit within five percentage points of their respective estimated changes. That precision target is separate from the size of regression a maintainer considers acceptable. For example, an interval from −2% to +6% still allows a 5% slowdown.

The Actions artifact contains `session.json` with revisions, launch order, host and simulator details, `raw.jsonl` with each launch, and `results.json` and `summary.md` with the checkpoint estimates. Each calibration and positive control has its own directory. Reported checkpoint time covers measured launches. Build, simulator boot, installation, and warmup also count toward CI latency.
