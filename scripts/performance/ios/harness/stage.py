"""Stage the shared renderer suite in an expendable example app checkout."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("checkout", type=Path)
parser.add_argument("workload", type=Path, help="The Android suite's scenarios/render.tsx")
args = parser.parse_args()
app = args.checkout / "apps/example"
destination = app / "src/performance"
destination.mkdir()
workload = args.workload.read_text()
# PR #774 predates the package rename. Stage its existing TSX bodies and assertions.
workload = workload.replace("'react-nitro-harness'", "'nitro-ui-harness'")
workload = workload.replace("'react-nitro-renderer'", "'nitro-ui-renderer'")
staged = destination / "render.tsx"
staged.write_text(workload)
entry = Path(__file__).with_name("entry.tsx")
shutil.copyfile(entry, destination / entry.name)
# The example Xcode target explicitly passes --entry src/index.tsx.
(app / "src/index.tsx").write_text("import './performance/entry'\n")
manifest = app / "package.json"
package = json.loads(manifest.read_text())
package["dependencies"]["@callstack/performance-analytics-react-nitro"] = "0.2.1"
contents = json.dumps(package, indent=2)
manifest.write_text(contents + "\n")
digest = hashlib.sha256(staged.read_bytes()).hexdigest()
print(f"Staged mount/update workload SHA-256 {digest}")
