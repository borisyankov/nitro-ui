"""Measure two Release apps on one booted iOS simulator in successive AB/BA blocks."""

import argparse
import errno
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import platform
import plistlib
import re
import secrets
import statistics
import subprocess
import time
import uuid


ARMS = ("baseline", "candidate")
METRICS = ("elapsedNs", "threadCpuNs")


def run(*arguments, env=None, timeout=60):
    return subprocess.check_output(arguments, text=True, env=env, timeout=timeout).strip()


def simctl(*arguments, **kwargs):
    return run("xcrun", "simctl", *arguments, **kwargs)


def write_json(path, value):
    with path.open("w") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")


def identify_app(app, revision, name):
    if re.fullmatch(r"[a-f0-9]{40}", revision) is None:
        raise ValueError(f"{app}: expected a full Git commit SHA")
    with (app / "Info.plist").open("rb") as stream:
        info = plistlib.load(stream)
    if "iPhoneSimulator" not in info["CFBundleSupportedPlatforms"]:
        raise ValueError(f"{app}: expected an iOS Simulator build")
    if info.get("NitroPerfConfiguration") != "Release" or info.get("NitroPerfRevision") != revision:
        raise ValueError(f"{app}: fixture is not a Release build of {revision}")
    bundle = info["CFBundleIdentifier"]
    if bundle != f"com.margelo.nitroui.performance.{name}":
        raise ValueError(f"{app}: unexpected {name} bundle identifier {bundle}")
    return {"bundleID": bundle, "revision": revision}


def simulator_metadata(device):
    inventory = simctl("list", "devices", "--json", timeout=180)
    devices = json.loads(inventory)["devices"]
    for runtime, entries in devices.items():
        for entry in entries:
            if entry["udid"] == device and entry["state"] == "Booted" and entry["isAvailable"]:
                return {"udid": device, "name": entry["name"], "type": entry["deviceTypeIdentifier"], "runtime": runtime}
    raise ValueError(f"Expected booted simulator {device}")


def rank_interval(values, comparisons):
    # Invert the two-sided exact sign test for the population median. Bonferroni
    # covers every prespecified metric and look without assuming independence between them.
    n = len(values)
    rank = 0
    tail = 0
    for i in range(n // 2):
        tail += math.comb(n, i)
        if 40 * comparisons * tail > 2 ** n:
            break
        rank += 1
    if not rank:
        return None
    ordered = sorted(values)
    return [ordered[rank - 1], ordered[-rank]]


def percent(log_ratio):
    return 100 * math.expm1(log_ratio)


def metric_summary(pairs, metric, comparisons):
    baseline = [pair["baseline"][metric] for pair in pairs]
    candidate = [pair["candidate"][metric] for pair in pairs]
    changes = [math.log(b / a) for a, b in zip(baseline, candidate)]
    # A two-pair block includes one launch in each position for both apps.
    blocks = [(ab + ba) / 2 for ab, ba in zip(changes[::2], changes[1::2])]
    change = percent(statistics.median(blocks))
    interval = rank_interval(blocks, comparisons)
    result = {
        "baselineMedianNs": statistics.median(baseline),
        "candidateMedianNs": statistics.median(candidate),
        "changePct": change, "intervalPct": None, "radiusPp": None,
    }
    if interval:
        low, high = map(percent, interval)
        result["intervalPct"] = [low, high]
        result["radiusPp"] = max(change - low, high - change)
    return result


def planned_looks(count):
    return [look for look in (16, 32, 64) if look < count] + [count]


def process_alive(pid):
    # CoreSimulator apps share the macOS host's PID namespace.
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def wait_for_exit(pid):
    deadline = time.monotonic() + 60
    while process_alive(pid):
        if time.monotonic() > deadline:
            raise TimeoutError(f"Simulator app PID {pid} did not exit after writing its result")
        time.sleep(0.05)


def app_sample(device, arm, container, sample_id):
    env = os.environ.copy()
    env["SIMCTL_CHILD_NITRO_PERF_SAMPLE"] = sample_id
    env["SIMCTL_CHILD_NITRO_PERF_LAYOUT_PASSES"] = str(arm["iterations"])
    launch = simctl("launch", device, arm["bundleID"], env=env, timeout=180)
    bundle = re.escape(arm["bundleID"])
    match = re.fullmatch(rf"{bundle}: ([1-9][0-9]*)", launch)
    if not match:
        raise ValueError(f"Expected launched app PID from simctl, got {launch!r}")
    pid = int(match[1])
    output = container / "Documents" / f"nitro-perf-{sample_id}.json"
    deadline = time.monotonic() + 60
    while True:
        alive = process_alive(pid)
        if output.exists():
            break
        if not alive:
            raise ValueError(f"Simulator app PID {pid} exited before writing sample {sample_id}")
        if time.monotonic() > deadline:
            raise TimeoutError(f"{arm['bundleID']} did not finish sample {sample_id} within 60 seconds")
        time.sleep(0.1)
    if output.is_symlink() or output.stat().st_size > 65536:
        raise ValueError(f"Unexpected result file for sample {sample_id}")
    with output.open() as stream:
        report = json.load(stream)
    return report, pid


def precision(looks):
    # A descriptive precision target, evaluated at the same planned looks used for inference.
    target = 5.0
    for look in looks:
        radii = [metric["radiusPp"] for metric in look["metrics"].values()]
        if all(radius is not None and radius <= target for radius in radii):
            return {"targetRadiusPp": target, "firstPairs": look["pairs"], "elapsedSeconds": look["elapsedSeconds"]}
    return {"targetRadiusPp": target, "firstPairs": None, "elapsedSeconds": None}


def markdown(session, looks, achieved):
    rows = [
        "## iOS Simulator Release comparison", "",
        f"Baseline `{session['arms']['baseline']['revision'][:12]}`, candidate `{session['arms']['candidate']['revision'][:12]}`.",
        f"{session['mode']} on {session['simulator']['name']}, `{session['simulator']['runtime']}`, {session['host']['arch']}.", "",
        "| Pairs | Measured time | Metric | Baseline median | Candidate median | Paired change | Simultaneous 95% interval |",
        "|---:|---:|---|---:|---:|---:|---:|",
    ]
    for look in looks:
        for name, result in look["metrics"].items():
            bounds = result["intervalPct"]
            interval = f"[{bounds[0]:+.2f}%, {bounds[1]:+.2f}%]" if bounds else "insufficient pairs"
            rows.append(f"| {look['pairs']} | {look['elapsedSeconds']:.1f} s | {name} | "
                        f"{result['baselineMedianNs'] / 1e6:.3f} ms | {result['candidateMedianNs'] / 1e6:.3f} ms | "
                        f"{result['changePct']:+.2f}% | {interval} |")
    if achieved["firstPairs"] is None:
        rows.extend(["", "At the planned looks, at least one metric still exceeded the 5 percentage point precision target or had no finite interval."])
    else:
        rows.extend(["", f"Both intervals first reached a radius of 5 percentage points or less at {achieved['firstPairs']} pairs "
                     f"({achieved['elapsedSeconds']:.1f} s of measured launches)."])
    rows.extend(["", "Each complete AB/BA block contributes one mean log ratio. The change is the median across blocks. "
                 "The intervals assume independent blocks with a common median and cover the listed metrics and planned looks together. "
                 "Measured time excludes installation and warmup."])
    return "\n".join(rows) + "\n"


def validate(report, sample_id, iterations, pid):
    if not isinstance(report, dict):
        raise ValueError(f"Expected a JSON object in sample {sample_id}")
    if report.get("error"):
        raise ValueError(f"Fixture failed sample {sample_id}: {report['error']}")
    required = {
        "sample": sample_id, "processId": pid, "workload": "layout-update", "verified": True, "thread": "main",
        "leafCount": 256, "iterations": iterations, "appliedLeafFrames": 256 * iterations,
        "countersAvailable": False, "counterErrno": errno.ENOTSUP,
    }
    for key, expected in required.items():
        value = report.get(key)
        if type(value) is not type(expected) or value != expected:
            raise ValueError(f"Invalid {key} in sample {sample_id}")
    tid = report.get("threadId")
    if type(tid) is not int or tid <= 0:
        raise ValueError(f"Missing thread ID in sample {sample_id}")
    metrics = report["metrics"]
    if set(metrics) != set(METRICS):
        raise ValueError(f"Unexpected metrics in sample {sample_id}")
    for name in METRICS:
        if type(metrics[name]) is not int or metrics[name] <= 0:
            raise ValueError(f"Invalid {name} in sample {sample_id}")


def session_plan(args):
    arms = {
        "baseline": identify_app(args.baseline, args.baseline_revision, "baseline"),
        "candidate": identify_app(args.candidate, args.candidate_revision, "candidate"),
    }
    comparing_revisions = args.baseline_revision != args.candidate_revision
    arms["baseline"]["iterations"] = 128
    arms["candidate"]["iterations"] = 128
    mode = "Revision comparison" if comparing_revisions else "A/A calibration"
    if args.positive_control:
        if comparing_revisions:
            raise ValueError("The positive control requires identical source revisions")
        arms["candidate"]["iterations"] = 136
        mode = "Positive control (136 vs 128 layout passes, +6.25% candidate work)"
    github = {}
    for key in ("GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT", "GITHUB_JOB", "GITHUB_REPOSITORY", "GITHUB_SHA",
                "RUNNER_ENVIRONMENT", "RUNNER_OS", "RUNNER_ARCH", "ImageOS", "ImageVersion"):
        if key in os.environ:
            github[key] = os.environ[key]
    return {
        "mode": mode, "workload": "layout-update", "thread": "main", "metrics": list(METRICS),
        "pairs": args.pairs, "looks": planned_looks(args.pairs), "warmupPairs": 2, "first": secrets.choice(ARMS),
        "arms": arms,
        "simulator": simulator_metadata(args.device), "github": github, "host": {
            "arch": platform.machine(), "macOS": run("sw_vers", "-productVersion"),
            "hostBuild": run("sw_vers", "-buildVersion"), "xcode": run("xcodebuild", "-version"),
            "cpu": run("sysctl", "-n", "machdep.cpu.brand_string"), "logicalCPUs": int(run("sysctl", "-n", "hw.logicalcpu")),
        },
        "startedAt": datetime.now(timezone.utc).isoformat(), "completedPairs": 0, "status": "running",
    }


def compare(args):
    if args.pairs < 2 or args.pairs % 2:
        raise ValueError("Choose an even number of at least two measured pairs")
    session = session_plan(args)
    args.output.mkdir(parents=True, exist_ok=False)
    state_path = args.output / "session.json"
    write_json(state_path, session)
    containers = {}
    measurements = []
    summaries = []
    try:
        for name in ARMS:
            app = getattr(args, name)
            simctl("install", args.device, str(app), timeout=180)
            bundle = session["arms"][name]["bundleID"]
            path = simctl("get_app_container", args.device, bundle, "data")
            containers[name] = Path(path)
        first_order = ARMS if session["first"] == "baseline" else ARMS[::-1]
        comparisons = len(METRICS) * len(session["looks"])
        with (args.output / "raw.jsonl").open("x") as raw:
            for phase, count in (("warmup", session["warmupPairs"]), ("measurement", args.pairs)):
                start = time.monotonic()
                for pair in range(1, count + 1):
                    order = first_order if pair % 2 else first_order[::-1]
                    metrics = {}
                    for position, name in enumerate(order, 1):
                        sample_id = str(uuid.uuid4())
                        arm = session["arms"][name]
                        report, pid = app_sample(args.device, arm, containers[name], sample_id)
                        validate(report, sample_id, arm["iterations"], pid)
                        row = {"phase": phase, "pair": pair, "position": position, "variant": name,
                               "completedSeconds": time.monotonic() - start, "report": report}
                        raw.write(json.dumps(row, allow_nan=False) + "\n")
                        raw.flush()
                        wait_for_exit(pid)
                        metrics[name] = report["metrics"]
                    if phase == "measurement":
                        measurements.append(metrics)
                        session["completedPairs"] = pair
                        if pair in session["looks"]:
                            summaries.append({
                                "pairs": pair,
                                "elapsedSeconds": time.monotonic() - start,
                                "metrics": {name: metric_summary(measurements, name, comparisons) for name in METRICS},
                            })
                            print(f"Completed {pair}/{args.pairs} pairs", flush=True)
        achieved = precision(summaries)
        write_json(args.output / "results.json", {"familywiseConfidence": 0.95, "looks": summaries, "precision": achieved})
        summary = markdown(session, summaries, achieved)
        (args.output / "summary.md").write_text(summary)
        print(summary)
        session["status"] = "completed"
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        session["status"] = "failed"
        session["error"] = str(error)
        raise
    finally:
        session["finishedAt"] = datetime.now(timezone.utc).isoformat()
        write_json(state_path, session)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", required=True, help="UDID of one booted simulator")
    for name in ARMS:
        parser.add_argument("--" + name, type=Path, required=True, help="Built simulator .app bundle")
        parser.add_argument("--" + name + "-revision", required=True, help="Full source commit embedded in the bundle")
    parser.add_argument("--pairs", type=int, default=32)
    parser.add_argument("--positive-control", action="store_true", help="Run 136 candidate layout passes against 128 on the identical baseline")
    parser.add_argument("--output", type=Path, required=True, help="New directory for raw samples, session metadata and comparison")
    args = parser.parse_args()
    try:
        compare(args)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
