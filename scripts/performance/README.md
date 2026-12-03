# Paired Release benchmarks on ADC

The workflow builds the example app from the PR base and head. Each APK embeds the same benchmark entry and workload, compiled with that revision's Android Release pipeline. React, its reconciler and the Nitro renderer run through Static Hermes. The benchmark app loads its optimized Hermes bytecode from the APK. It uses the existing Harness test collector, executor, assertions and render root. The regular functional E2E suite has its own entry.

## Running the comparison

Enable `ENABLE_ANDROID_PERFORMANCE=true` for same-repository PRs. A manual workflow dispatch accepts two Git refs, a maximum pair count and a precision target. The npm SDK depends on `com.callstack:performance-analytics-android:0.2.1`. Gradle downloads it from GitHub Packages using the build job’s automatic `GITHUB_TOKEN` with `packages: read`. ADC uses its own device credential and the CI runner uses its S3 credentials to upload results. [GitHub Packages authentication](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-gradle-registry)

On an enabled PR the runner measures 64 pairs for the renderer suite. For a manual run select `renderer_suite`. It exercises the standard MMKV workload, a renderer mount, retained updates, native IME text editing and a touch-driven scroll. The interaction driver reads PerfKit's Android frame-deadline counts for the tagged gesture. Its ratio of janky frames to total frames measures missed deadlines. The host records dropped reports and checks counter coverage. A green comparison requires every simultaneous upper bound to rule out a regression above the applicable limit. An unresolved interval is reported as **needs review**. [Benchmark definitions and contribution guide](../../README.md#contributing-performance-coverage)

The manual `thread_counters` option runs the standard fixture for exactly 64 pairs and reports CPU cycles, retired instructions, thread CPU time and elapsed time for both workloads. The runner checks that each APK contains native libraries for the device ABI before installation. ADC can assign ARM64 or x86_64 for the same phone and API-level request. [Hardware counter setup](thread-counters/README.md)

The optional `workload` dispatch input selects a repository-relative fixture from the workflow revision for both builds. Locally, pass the same `--workload path/to/workloads.tsx` to both invocations of `prepare.py`. The driver checks the fixture digest on every launch. The default fixture shows the Harness registration and the two timing fields used by the stopping rule. Custom fixtures that send loopback requests must consume the response body after each acknowledgement so Cronet can reuse the connection.

For a local run, use expendable baseline and candidate checkouts next to the prototype checkout. Preparation stages the SDK, app entry and benchmark-only Android receiver in each checkout. Set `PERF_MAVEN_USER` to your GitHub username and `PERF_MAVEN_TOKEN` to a classic personal access token with `read:packages` for the local Gradle build. Use the same Android toolchain as example CI.

```sh
for arm in baseline candidate; do
  root="../$arm"
  git -C "$root" submodule update --init --recursive
  python3 scripts/performance/prepare.py "$root" "$arm"
  (cd "$root" && bun install && cd apps/example && bun run android --release --build-only --abi arm64-v8a)
  metadata="$root/apps/example/.nitro/android/apks/release.json"
  cp "$(jq -er '.elements[0].outputFile' "$metadata")" "../$arm.apk"
done
bun install --frozen-lockfile --ignore-scripts
adc run --purpose ci --form-factor phone --api-level 35 --width 720 --height 1600 --dpi 320 -- \
  python3 scripts/performance/run.py --pairs 256 --target-pp 5 --output ../performance-run \
    --baseline ../baseline ../baseline.apk --candidate ../candidate ../candidate.apk
python3 scripts/performance/analyze.py --session ../performance-run/session.json ../performance-run/raw.jsonl
```

Use the same APKs for the fixed renderer comparison that CI runs.

```sh
adc run --purpose ci --form-factor phone --api-level 35 --width 720 --height 1600 --dpi 320 -- \
  python3 scripts/performance/run.py --fixed --pairs 64 --suite --output ../renderer-run \
    --baseline ../baseline ../baseline.apk --candidate ../candidate ../candidate.apk
python3 scripts/performance/scenarios/report.py --markdown --require-non-regression ../renderer-run
```

## Running a fork PR with /check

A maintainer with repository write access can comment `/check <full commit SHA>` on an open fork PR after reviewing that revision. A bare `/check` uses the commenter's latest approved review if it matches the current head. A push between review and authorization requires a new approval or command. The workflow receives comments after it lands on the default branch. The `ADC /check` status on the reviewed SHA links to the run summary. The summary gives the path to the raw readings in private CI storage, where run artifacts expire after one day. A green status means that all 13 primary intervals rule out a regression beyond the specified limits. The status distinguishes a confirmed regression, incomplete measurements and an inconclusive result that needs review.

The private `hetzner-cx23` runners authorize the request, supervise the builds and run the comparison. Builds share one queue across PRs so only one disposable VM is needed at a time. Each build gets a fresh Hetzner CX33 (4 shared vCPUs, 8 GB RAM) in Falkenstein in the `HetznerDefault` project. The supervisor stages the six PerfKit Maven files over SSH, registers the VM with GitHub for one job and calls the worker workflow with a unique label. The worker builds the reviewed commit in a container, validates the APK and applies a fresh signing key. The supervisor verifies which runner finished the job, collects the APK over SSH, uploads it to private CI storage and deletes the VM. An hourly cleanup removes abandoned project VMs older than 3½ hours after checking their repository label, name and ownership.

One cold ARM64 candidate build took 15 min 38 s in GitHub Actions and 17 min 17 s from provisioning through cleanup. The resulting APK passed signature verification with debugging disabled. [CX33 Release build](https://github.com/margelo/nitro-ui/actions/runs/46461949749)

Only the persistent supervisors have access to the cloud and runner-management credentials. The worker has read access to the source repository for checkout. The fork's build container receives the source tree, Android toolchain and dependency files. It has public network access for dependencies and submodules. The trusted upstream driver runs the signed apps on ADC. Fork code can misrepresent its timings, so review the implementation before relying on the measurements. The fork check runs the suite from the upstream default branch. A proposed benchmark in a fork receives maintainer review before it becomes part of that suite.

#### Credentials for the supervisors

Use a GitHub Environment named `nitro-fork-infrastructure` restricted to the default branch. Store a dedicated read/write API token for the intended Hetzner project as `HETZNER_FORK_TOKEN`. Store a GitHub fine-grained access token scoped to this repository with the **Administration: write** permission as `FORK_RUNNER_ADMIN_TOKEN`. GitHub requires this permission to issue single-job runner registrations. The upstream authorization job downloads the six Maven files with its automatic `GITHUB_TOKEN` and `packages: read`. Only the files reach the fork build container. ADC and private CI storage credentials stay in their respective upstream steps. [GitHub runner registration](https://docs.github.com/en/rest/actions/self-hosted-runners#create-configuration-for-a-just-in-time-runner-for-a-repository)

On this public repository, restrict access to persistent self-hosted runners to trusted workflow refs. Run fork code on disposable workers. A condition inside a fork-editable workflow cannot enforce that runner policy. [GitHub Actions security guidance](https://docs.github.com/en/actions/reference/security/secure-use)

## AWS Device Farm physical calibration

Build both package IDs from the same Git revision with the Release steps above. The physical calibration runs A/A first and then increases candidate MMKV read passes from 128 to 141. Each comparison gets its own warmups and stopping decisions on the same phone. The test package contains both signed APKs, the compiled Linux launcher and the Python wheels for an offline test host.

```sh
python3 scripts/performance/pack_devicefarm.py \
  --baseline ../baseline ../baseline.apk --candidate ../candidate ../candidate.apk \
  --output ../paired-tests.zip
```

The package records Git refs, fixture and APK hashes, and the checkpoint schedule from `devicefarm/study.json`. Supply `--study path/to/study.json` to use a different registered calibration. A supplied `apkSHA256` pins both artifacts before packaging.

Upload the baseline APK as `ANDROID_APP`, `paired-tests.zip` as `APPIUM_PYTHON_TEST_PACKAGE`, and `devicefarm/test-spec.yml` as `APPIUM_PYTHON_TEST_SPEC` in one Oregon Device Farm project. Set the three upload ARNs below after their status is `SUCCEEDED`. Set `PROJECT_ARN` to the project and `DEVICE_ARN` to one physical ARM64 Android handset, preferably Android 15 for comparison with ADC. The following command schedules one job on an existing unmetered Android automated-testing slot. [AWS upload instructions](https://docs.aws.amazon.com/devicefarm/latest/developerguide/how-to-create-test-run.html) · [AWS device slots](https://docs.aws.amazon.com/devicefarm/latest/developerguide/how-to-purchase-device-slots.html)

```sh
export AWS_REGION=us-west-2
settings=$(aws devicefarm get-account-settings --output json) &&
  jq -e '.accountSettings.unmeteredDevices.ANDROID > 0' <<<"$settings" >/dev/null &&
  aws devicefarm schedule-run --project-arn "$PROJECT_ARN" --app-arn "$APP_ARN" \
    --device-selection-configuration "maxDevices=1,filters=[{attribute=ARN,operator=EQUALS,values=[$DEVICE_ARN]}]" \
    --test "type=APPIUM_PYTHON,testPackageArn=$TEST_PACKAGE_ARN,testSpecArn=$TEST_SPEC_ARN" \
    --configuration billingMethod=UNMETERED \
    --execution-configuration jobTimeoutMinutes=120,videoCapture=false,skipAppResign=true
```

Download the job's customer artifacts. Under `performance/`, `device.json` records the AWS job and physical device identity, and `aa.zip` and `control.zip` contain each comparison's raw timings, SDK sessions and report. Each test archives its available files when it exits, including after a failed launch.

## Measurements

Both package IDs stay installed on one leased VM. The driver checks the installed APK hashes, clears both packages, warms up each arm and starts a fresh process for every measurement. Each adjacent pair of launches alternates AB, BA. The default sustained workload times 262,144 MMKV reads and 96 React commits updating 48 rows on the device. React timing ends at commit. Display presentation is a different measurement.

For each launch, the CI host forwards a loopback port with ADB. The app returns a unique launch nonce, the embedded workload digest, the compiled Static Hermes framework ID and the actual read count. A benchmark-only broadcast receiver restricted to Android's DUMP permission reads the SDK's current session through its native API. The host acknowledges SDK CPU snapshots bracketing the workload and saves the final PSS sample. The process CPU delta also includes work between those samples outside the two timed sections. The APK can run with the debuggable flag disabled.

During an earlier Debug calibration on macOS, another service answered the shared Harness host's IPv4 request for `/client.js` with HTTP 404. That run ended after 23 of 40 planned launches. The Release prototype binds its CI receiver directly to `127.0.0.1:0` and forwards the port assigned to that open socket.

Set both refs to the same commit for an A/A calibration. For a positive control, add `--candidate-read-passes 141` to increase the candidate's reads from 262,144 to 288,768 (10.15625% more reads) with the same APK and bytecode. Use `--fixed` to collect every planned pair and replay earlier decisions. Keep interrupted series separate and restart a complete campaign on a fresh lease.

## Precision and stopping

The default maximum is 256 measured pairs, plus one warmup per arm. The runner estimates the two timing changes after 20, 24, 32, 48, 64, 96, 128, 192 and 256 pairs. Each AB/BA block contributes one average log ratio. The estimate is the median of those blocks, expressed as a percent change. An even ceiling of at least 20 includes the preceding looks and the chosen ceiling. The interval calculation uses the entire selected schedule from the start.

A two-sided order-statistic interval uses the binomial sign distribution. The total error budget is 5% per lease across the two primary metrics and all planned looks (Bonferroni). The rule assumes independent blocks with a common median effect within the lease. Both endpoints must be within the requested number of percentage points of the estimate for both timings before the run may stop early. At the cap the run reports any remaining uncertainty. Serial correlation, device drift and differences between host days limit transfer of an interval to future leases. [Median confidence limits](https://itl.nist.gov/div898/software/dataplot/refman1/auxillar/mediancl.htm) · [Simultaneous confidence intervals](https://online.stat.psu.edu/stat505/Lesson05)

The practical comparison band is ±5%. An interval wholly above +5% signals a regression, wholly below −5% signals an improvement, and wholly inside the band supports practical equivalence. Crossing a boundary leaves that decision open even if the estimate is precise. SDK CPU and PSS are secondary observations. The job publishes the result in the GitHub summary and writes per-launch JSON, SDK data and checkpoint decisions to the private CI bucket. The adaptive two-timing calibration is advisory. The renderer suite uses the fixed-endpoint PR decision described above. Build errors, failed Harness tests and incomplete sessions fail the job.

## ADC Release calibration

On November 29, 2026, three A/A comparisons and two MMKV positive controls each completed 64 pairs on separate Android 15 ARM64 ADC VMs. The original workload of 32,768 MMKV reads and twelve React commits took about four minutes of measurement per lease. No calibration run reached joint precision of ±10 percentage points at any planned look. Extending the short A/A series to 256 pairs still left a 12.5-point radius for the less precise metric.

The default uses eight times as much timed work per launch. Two subsequent adaptive comparisons ran with a 256-pair ceiling and a ±5-point target. One measured identical code, the other added 10.15625% more MMKV operations to the candidate. A pair is two measured app starts. The times below exclude installation and warmup.

| Sustained workload | First jointly precise look | Measurement time | MMKV change and interval | React change and interval |
|---|---:|---:|---:|---:|
| Identical code | 256 pairs | 16 min 46 s | 0.00% [−4.74%, +4.35%] | +0.30% [−0.84%, +1.37%] |
| Extra MMKV reads | 192 pairs | 12 min 50 s | +7.45% [+2.90%, +12.22%] | −0.86% [−2.35%, +0.58%] |

React alone first reached the precision target at 48 pairs in both adaptive runs, about 3 min 13 s of measured launches. The positive control's MMKV interval supports a slowdown and overlaps the practical +5% threshold. Hardware scheduling, workload and testing day can change the required pair count. Keep classifications advisory when setting up a new workload. These observations describe throughput across many operations. Use a dedicated short fixture to measure a single interaction.

## Renderer suite calibration on ADC

On November 30, 2026, two non-debuggable Android 15 ARM64 APKs built from `b4d118ea` ran identical workloads under separate package IDs on one two-vCPU ADC device. The 64 alternating pairs took 13 min 23 s of measurement, or 14 min 7 s including setup and two warmup launches. All 640 measured Harness tests passed. Every one of the 768 thread windows had full hardware-counter coverage.

The fixed-endpoint check ruled out the specified regression margin for 11 of its 13 primary metrics. Update elapsed time and text input cycles still admitted a slowdown above 5%, so the overall result was **needs review**.

| Primary metric | Candidate change | Simultaneous 95% interval |
|---|---:|---:|
| Update elapsed time | +2.45% | [−7.46%, +13.78%] |
| Text input cycles | +2.05% | [−0.55%, +6.63%] |
| Mount elapsed time | +0.54% | [−1.89%, +4.97%] |
| Update instructions | +0.00% | [−0.01%, +0.12%] |
| Scroll jank | 0.00 pp | [0.00, 0.00] pp |

Each arm reported 3,136 scroll frames with no missed deadlines or dropped reports. The jank interval describes the median paired change on this VM during these scripted drags.

A positive control on a fresh lease of the same host added a 35 ms wait for each native scroll move in the candidate's Android main thread. Both APKs embedded identical benchmark sources and Hermes bytecode. Each arm received its own temporary signing key and ran through the fork workflow's prebuilt-APK entry point. The run collected 24 pairs in 5 min 7 s of measurement, or 6 min 3 s including setup and warmups.

| Primary metric | Candidate change | Simultaneous 95% interval |
|---|---:|---:|
| Scroll jank | +29.59 pp | [+26.53, +35.71] pp |
| Scroll elapsed time | +10.55% | [+9.96%, +12.13%] |

The candidate missed 355 of 1,176 scroll frame deadlines. The baseline missed 0 of 1,176. No frame reports were dropped. The check classified both scroll metrics as regressions and exited with status 2. These durations describe one host and the injected delay.

## Physical Android Release calibration

On November 30, 2026, one Samsung Galaxy S25 Ultra (Android 15) ran both comparisons with the same APKs, workload and stopping rule as the sustained ADC runs. The times cover measured app launches. Both tests, including installation and warmup, took 2 min 27 s together. The Device Farm run took 5 min 17 s from creation to completion. [AWS Device Farm run](https://us-west-2.console.aws.amazon.com/devicefarm/home?region=us-west-2#/mobile/projects/d2b6a358-e6bb-48fb-9d4a-1a3ccfc727a4/runs/dc479bbc-74e3-4762-96a3-f6bee5c9c04b)

| Sustained workload | First jointly precise look | Measurement time | MMKV change and interval | React change and interval |
|---|---:|---:|---:|---:|
| Identical code | 32 pairs | 1 min 21 s | +0.16% [−3.76%, +3.89%] | +0.34% [−0.82%, +1.36%] |
| Extra MMKV reads | 20 pairs | 51 s | +9.10% [+7.58%, +13.12%] | +0.36% [−1.80%, +1.71%] |

On the phone, the positive control's entire MMKV interval cleared the +5% regression threshold. The matched ADC interval crossed that threshold. These observations cover one handset on one day and one run per condition.

## ADC hardware counters in the Release app

The original PoC used benchmark-only native bindings for the calibration below. The current harness obtains the same per-thread metrics from PerfKit 0.2.1. On November 30, 2026, the instrumented fixture ran twice on one native ARM64 Android 15 ADC VM in separate leases. Each comparison ran 64 pairs in alternating order. All 512 measured MMKV and React windows had full hardware-counter coverage. ADC also assigned an x86_64 VM for the same device request. Its native loader failed before the first warmup completed, so that attempt contributed no observations.

| MMKV metric | Identical code | Candidate doing 10.15625% more reads |
|---|---:|---:|
| Elapsed time | +1.35% [−8.42%, +10.34%] | +8.87% [−2.27%, +23.41%] |
| Thread CPU time | +0.82% [−2.99%, +3.11%] | +10.08% [+5.93%, +16.58%] |
| CPU cycles | +0.25% [−1.39%, +1.28%] | +10.55% [+9.37%, +13.14%] |
| Retired instructions | 0.00% [0.00%, 0.00%] | +10.1561% [+10.1561%, +10.1561%] |

The intervals account for all eight outcomes at one fixed endpoint per lease. In the A/A trial, all 128 measured launches retired exactly 631,522,940 instructions in the MMKV section. Extra MMKV reads cleared the +5% regression threshold in cycles and thread CPU time. The React workload stayed the same. Its cycle interval was [−4.21%, +3.64%] in A/A and [−3.55%, +1.63%] in the positive control.

A separate replay checked 20, 24, 32, 48 and 64 pairs, correcting for all eight outcomes and five looks. For both workloads together, instruction counts first reached a five-percentage-point radius after 24 pairs (2 min 14 s in A/A and 2 min 13 s with extra reads). Cycles reached it after 64 pairs (5 min 36 s and 5 min 29 s). Elapsed time and thread CPU time did not reach that joint precision in either series. These times cover measured launches and describe this VM and fixture.

Instructions quantify executed work. Cycles also reflect stalls and can vary with CPU frequency. Both counters here cover user-space execution on the Hermes thread. Elapsed time to React commit also includes waits and scheduling delays. [Linux performance event definitions](https://man7.org/linux/man-pages/man2/perf_event_open.2.html)
