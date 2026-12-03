"""Build one reviewed revision on one disposable Hetzner VM, or reap expired VMs."""
import argparse
import base64
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import resource
import secrets
import signal
import subprocess
import tempfile
import time
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


REPO = "margelo/nitro-ui"
REPOSITORY_ID = "1373493776"
WORKFLOW = "fork-worker.yml"
OWNER = {"managed-by": "nitro-fork-check", "github-repo-id": REPOSITORY_ID}
# Includes cold provisioning and the Android build. Reaping starts after this deadline.
BUILD_SECONDS = 3 * 60 * 60
MAX_APK = 256 * 1024 * 1024
BOOTSTRAP = Path(__file__).with_name("bootstrap-runner.sh")


class Api:
    def __init__(self, url, token, github=False):
        self.url = url
        self.headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
        if github:
            self.headers.update({"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2026-03-10"})

    def request(self, method, path, body=None, *, missing_ok=False):
        data = json.dumps(body).encode() if body is not None else None
        req = Request(self.url + path, data=data, headers=self.headers, method=method)
        for attempt in range(3):
            try:
                with urlopen(req, timeout=30) as response:
                    payload = response.read()
                break
            except HTTPError as error:
                if missing_ok and error.code == 404:
                    return None
                if method != "GET" or attempt == 2 or error.code not in (429, 502, 503, 504):
                    # Error bodies can contain credentials or runner user-data.
                    raise RuntimeError(f"{method} {path}: HTTP {error.code}") from None
            except (URLError, TimeoutError):
                if method != "GET" or attempt == 2:
                    raise
            time.sleep(2 ** attempt)
        return json.loads(payload) if payload else {}


def name_for(key):
    return "nitro-fork-" + key


def labels_for(key, arm):
    return {**OWNER, "worker": key, "arm": arm}


def owned(server, key, arm):
    labels = server["labels"]
    return (re.fullmatch("[0-9a-f]{32}", key) is not None
            and arm in ("baseline", "candidate") and server["name"] == name_for(key)
            and labels_for(key, arm).items() <= labels.items())


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError("The disposable build exceeded its deadline")
    return seconds


def wait(deadline, interval=5):
    time.sleep(min(interval, remaining(deadline)))


def keys(directory, key):
    def generate(name):
        path = directory / name
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", path], check=True)
        public = path.with_suffix(".pub").read_text().strip()
        return path, public

    identity, public = generate("client")
    host, host_public = generate("host")
    known = directory / "known_hosts"
    alias = name_for(key)
    known.write_text(f"{alias} {host_public}\n")
    # JSON is valid YAML. This supplies only keys specific to this disposable VM.
    config = {"disable_root": False, "ssh_pwauth": False,
              "users": [{"name": "root", "lock_passwd": True, "ssh_authorized_keys": [public]}],
              # Hetzner expires the initial root password after cloud-init creates the user.
              # Lock it at final boot and allow noninteractive access with the disposable key.
              "runcmd": [["passwd", "--lock", "root"], ["chage", "--lastday", "-1", "root"]],
              "ssh_keys": {"ed25519_private": host.read_text(), "ed25519_public": host_public}}
    user_data = "#cloud-config\n" + json.dumps(config)
    ssh = ["ssh", "-F", "/dev/null", "-i", str(identity), "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
           "-o", f"HostKeyAlias={alias}", "-o", f"UserKnownHostsFile={known}", "-o", "GlobalKnownHostsFile=/dev/null",
           "-o", "StrictHostKeyChecking=yes", "-o", "HostKeyAlgorithms=ssh-ed25519",
           "-o", "ConnectTimeout=5", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=4"]
    return user_data, ssh


def find_server(cloud, key):
    query = urlencode({"name": name_for(key)})
    matches = cloud.request("GET", "/servers?" + query)["servers"]
    return matches[0] if matches else None


def delete_server(cloud, server_id, key, arm):
    path = f"/servers/{server_id}"
    result = cloud.request("GET", path, missing_ok=True)
    if result is None:
        return
    if not owned(result["server"], key, arm):
        raise RuntimeError("Refusing to delete a server whose identity or ownership differs")
    cloud.request("DELETE", path, missing_ok=True)
    deadline = time.monotonic() + 120
    while cloud.request("GET", path, missing_ok=True) is not None:
        wait(deadline, 3)
    print(f"Deleted Hetzner server {server_id} ({name_for(key)})", flush=True)


def remove_runner(admin, name, runner_id=None):
    if runner_id is None:
        data = admin.request("GET", "/actions/runners?" + urlencode({"name": name}))
        runners = [item for item in data["runners"] if item["name"] == name]
        if len(runners) != 1:
            if runners:
                raise RuntimeError("Multiple registrations match one disposable runner")
            return
        runner_id = runners[0]["id"]
    path = f"/actions/runners/{runner_id}"
    deadline = time.monotonic() + 120
    while True:
        runner = admin.request("GET", path, missing_ok=True)
        if runner is None:
            return
        if runner["name"] != name or name not in [label["name"] for label in runner["labels"]]:
            raise RuntimeError("Refusing to remove an unrelated runner")
        if not runner.get("busy"):
            break
        wait(deadline, 5)
    admin.request("DELETE", path, missing_ok=True)


def ready(ssh):
    deadline = time.monotonic() + 5 * 60
    while True:
        probe = subprocess.run([*ssh, "true"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        if probe.returncode == 0:
            break
        wait(deadline)
    boot = subprocess.run([*ssh, "cloud-init status --wait --format json"], timeout=240, capture_output=True)
    if boot.returncode not in (0, 2):
        boot.check_returncode()
    status = json.loads(boot.stdout)
    if status["status"] != "done" or status["errors"]:
        raise RuntimeError("Cloud-init did not complete successfully")
    # Hetzner's Ubuntu image uses deprecated cloud-init password configuration.
    # Exit 2 also covers operational warnings, which must still stop provisioning.
    warnings = status["recoverable_errors"]
    if (warnings or boot.returncode == 2) and set(warnings) != {"DEPRECATED"}:
        raise RuntimeError("Cloud-init reported an unexpected warning category")
    check_access = "sshd -T | grep -qx 'passwordauthentication no' && test \"$(passwd -S root | cut -d' ' -f2)\" = L"
    subprocess.run([*ssh, check_access], timeout=15, check=True)


def stage(ssh, maven):
    with BOOTSTRAP.open("rb") as script:
        subprocess.run([*ssh, "bash -se"], stdin=script, timeout=30 * 60, check=True)
    with tempfile.TemporaryFile() as dependencies:
        subprocess.run(["tar", "-C", maven, "-cf", "-", "."], stdout=dependencies, check=True)
        dependencies.seek(0)
        subprocess.run([*ssh, "mkdir -p /opt/nitro-fork/maven && tar -xf - -C /opt/nitro-fork/maven"],
                       stdin=dependencies, timeout=180, check=True)


def receive(ssh, command, destination, limit, timeout):
    def limit_output_size():
        # Limit the local receiver even if the guest ignores the requested command.
        resource.setrlimit(resource.RLIMIT_FSIZE, (limit + 1, limit + 1))

    subprocess.run([*ssh, command], stdout=destination, stderr=subprocess.DEVNULL,
                   preexec_fn=limit_output_size, timeout=timeout, check=True)
    if destination.tell() > limit:
        raise ValueError("Worker response exceeded the allowed size")


def collect_apk(ssh, output):
    source = "/home/nitro-runner/output.apk"
    check = f"test -f {source} && test ! -L {source} && stat --format='%s' {source} && sha256sum {source}"
    with tempfile.TemporaryFile() as metadata:
        receive(ssh, check, metadata, limit=256, timeout=120)
        metadata.seek(0)
        info = metadata.read().decode("ascii").splitlines()
    if len(info) != 2:
        raise ValueError("Invalid signed APK metadata")
    size = int(info[0])
    digest, filename = info[1].split()
    if not 0 < size <= MAX_APK or filename != source or re.fullmatch("[0-9a-f]{64}", digest) is None:
        raise ValueError("Invalid signed APK on worker")
    with tempfile.NamedTemporaryFile(dir=output.parent) as staged:
        receive(ssh, "cat " + source, staged, limit=size, timeout=300)
        if staged.tell() != size:
            raise ValueError("Truncated APK transfer")
        staged.seek(0)
        checksum = hashlib.sha256()
        for block in iter(lambda: staged.read(1024 * 1024), b""):
            checksum.update(block)
        if checksum.hexdigest() != digest:
            raise ValueError("Signed APK checksum mismatch")
        os.link(staged.name, output)
    print(f"Signed APK SHA-256 {digest}", flush=True)


def dispatched_run(actions, run_id):
    # A successful dispatch can return its immutable ID before the run GET is available.
    deadline = time.monotonic() + 120
    path = f"/actions/runs/{run_id}"
    while True:
        run = actions.request("GET", path, missing_ok=True)
        if run is not None:
            return run
        wait(deadline, 3)


def verify_job(actions, run_id, runner_id, name, branch, deadline, listener):
    path = f"/actions/runs/{run_id}"
    run = dispatched_run(actions, run_id)
    disconnected = None
    while run["status"] != "completed":
        if listener.poll() is not None:
            if disconnected is None:
                disconnected = time.monotonic()
            elif time.monotonic() > disconnected + 60:
                raise RuntimeError("Worker disconnected before GitHub recorded completion")
        wait(deadline, 15)
        run = actions.request("GET", path)
    # The ID comes from dispatch. GitHub can still be populating metadata on the first poll.
    if run["event"] != "workflow_dispatch" or run["head_branch"] != branch or run["display_title"] != "Fork worker " + name:
        raise RuntimeError("Unexpected worker workflow identity")
    if run["conclusion"] != "success":
        raise RuntimeError(f"Worker workflow {run_id} finished with {run['conclusion']}")
    jobs_deadline = min(deadline, time.monotonic() + 120)
    while True:
        page = actions.request("GET", path + "/jobs", missing_ok=True)
        jobs = page["jobs"] if page else []
        if jobs and all(job.get("conclusion") is not None for job in jobs):
            break
        wait(jobs_deadline, 3)
    if len(jobs) != 1 or jobs[0]["name"] != "build" or jobs[0]["conclusion"] != "success":
        raise RuntimeError("Expected exactly one successful worker build")
    if jobs[0]["runner_id"] != runner_id or jobs[0]["runner_name"] != name:
        raise RuntimeError("The worker build ran on a different machine")


def cancel_active_run(actions, run_id):
    path = f"/actions/runs/{run_id}"
    run = dispatched_run(actions, run_id)
    if run["status"] == "completed":
        return
    try:
        actions.request("POST", path + "/cancel")
    except RuntimeError:
        # Completion can race the cancellation request.
        run = actions.request("GET", path, missing_ok=True)
        if run is None or run["status"] == "completed":
            return
        raise
    deadline = time.monotonic() + 120
    while True:
        run = actions.request("GET", path, missing_ok=True)
        if run is None or run["status"] == "completed":
            return
        wait(deadline, 5)


def build(args, cloud, admin):
    actions = Api("https://api.github.com/repos/" + REPO, os.environ["ACTIONS_TOKEN"], github=True)
    control = os.environ["GITHUB_SHA"]
    if any(re.fullmatch("[0-9a-f]{40}", value) is None for value in (control, args.source_sha)):
        raise ValueError("Expected full immutable commit SHAs")
    if not args.maven.is_dir() or args.output.exists():
        raise ValueError("Expected a staged Maven directory and a new APK destination")
    branch = actions.request("GET", "")["default_branch"]
    key = secrets.token_hex(16)
    name = name_for(key)
    server = None
    runner_id = None
    run_id = None
    deadline = time.monotonic() + BUILD_SECONDS
    print(f"Provisioning {name} for {args.arm}", flush=True)

    with tempfile.TemporaryDirectory() as directory:
        user_data, ssh = keys(Path(directory), key)
        try:
            params = {"name": name, "location": "fsn1", "image": "ubuntu-24.04", "server_type": "cx33",
                      "public_net": {"enable_ipv4": True, "enable_ipv6": False}, "user_data": user_data,
                      "labels": labels_for(key, args.arm)}
            server = cloud.request("POST", "/servers", params)["server"]
            address = ipaddress.IPv4Address(server["public_net"]["ipv4"]["ip"])
            ssh.append("root@" + str(address))
            ready(ssh)
            stage(ssh, args.maven)
            jit = admin.request("POST", "/actions/runners/generate-jitconfig", {
                "name": name, "runner_group_id": 1,
                "labels": ["self-hosted", "linux", "X64", "nitro-fork-build", name], "work_folder": "_work"})
            runner_id = jit["runner"]["id"]
            # Keep the short-lived JIT value off the command line and out of cloud-init metadata.
            credential = jit.pop("encoded_jit_config").encode()
            base64.b64decode(credential, validate=True)
            with subprocess.Popen([*ssh, "/usr/local/sbin/nitro-start-runner"], stdin=subprocess.PIPE,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as listener:
                try:
                    listener.stdin.write(credential)
                    listener.stdin.close()
                    online_deadline = time.monotonic() + 180
                    while True:
                        status = admin.request("GET", f"/actions/runners/{runner_id}", missing_ok=True)
                        if status is not None and status["status"] == "online":
                            break
                        if listener.poll() is not None:
                            raise RuntimeError("The one-job runner failed to start")
                        wait(online_deadline)
                    inputs = {"arm": args.arm, "source_sha": args.source_sha, "control_sha": control, "job_label": name}
                    dispatch = actions.request("POST", f"/actions/workflows/{WORKFLOW}/dispatches",
                                               {"ref": branch, "inputs": inputs})
                    run_id = int(dispatch["workflow_run_id"])
                    print(f"Worker run https://github.com/{REPO}/actions/runs/{run_id}", flush=True)
                    verify_job(actions, run_id, runner_id, name, branch, deadline, listener)
                    run_id = None
                    collect_apk(ssh, args.output)
                finally:
                    try:
                        if run_id is not None:
                            cancel_active_run(actions, run_id)
                    finally:
                        if listener.poll() is None:
                            listener.kill()
        finally:
            # Signal interruption or an ambiguous POST can leave a server without a local ID.
            # Never retry creation. Resolve this job's unique name and verify its labels.
            if server is None:
                find_deadline = time.monotonic() + 45
                while server is None and time.monotonic() < find_deadline:
                    server = find_server(cloud, key)
                    if server is None:
                        time.sleep(3)
            try:
                if server:
                    delete_server(cloud, server["id"], key, args.arm)
            finally:
                remove_runner(admin, name, runner_id)


def reap(cloud, admin):
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=BUILD_SECONDS + 1800)
    selector = ",".join(f"{k}={v}" for k, v in OWNER.items())
    page = 1
    expired = []
    while page:
        query = urlencode({"label_selector": selector, "page": page, "per_page": 50})
        result = cloud.request("GET", "/servers?" + query)
        for server in result["servers"]:
            key = server["labels"].get("worker", "")
            arm = server["labels"].get("arm", "")
            created = datetime.fromisoformat(server["created"].replace("Z", "+00:00"))
            if created < cutoff and owned(server, key, arm):
                expired.append((server["id"], key, arm))
        page = result["meta"]["pagination"]["next_page"]
    failures = []
    for server_id, key, arm in expired:
        try:
            delete_server(cloud, server_id, key, arm)
            if admin is None:
                raise RuntimeError("VM deleted; checking the GitHub registration requires FORK_RUNNER_ADMIN_TOKEN")
            remove_runner(admin, name_for(key))
        except (RuntimeError, OSError) as error:
            failures.append(f"{server_id}: {error}")
    if failures:
        raise RuntimeError("Incomplete cleanup: " + ", ".join(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("build")
    create.add_argument("--arm", required=True, choices=("baseline", "candidate"))
    create.add_argument("--source-sha", required=True)
    create.add_argument("--maven", required=True, type=Path)
    create.add_argument("--output", required=True, type=Path)
    commands.add_parser("reap")
    args = parser.parse_args()
    if os.environ.get("GITHUB_REPOSITORY") != REPO or os.environ.get("GITHUB_REPOSITORY_ID") != REPOSITORY_ID:
        parser.error("Run from the trusted nitro-ui repository")
    required = ["HETZNER_FORK_TOKEN"]
    if args.command == "build":
        required.extend(["FORK_RUNNER_ADMIN_TOKEN", "ACTIONS_TOKEN"])
    for name in required:
        if not os.environ.get(name):
            parser.error(f"Missing {name} on the trusted controller")
    cloud = Api("https://api.hetzner.cloud/v1", os.environ["HETZNER_FORK_TOKEN"])
    admin_token = os.environ.get("FORK_RUNNER_ADMIN_TOKEN")
    admin = Api("https://api.github.com/repos/" + REPO, admin_token, github=True) if admin_token else None

    def stop(_signal, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    if args.command == "build":
        build(args, cloud, admin)
    else:
        reap(cloud, admin)


if __name__ == "__main__":
    main()
