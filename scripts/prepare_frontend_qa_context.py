"""Isolated QA build using the committed lock; never overwrite an edited host lock.

Refuses dependency changes: only missing platform metadata or non-version lock flags
may differ. The normal Compose build still uses the working tree package-lock.
"""

import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
frontend = root / "frontend"
runtime = root / "tests/.runtime"
runtime.mkdir(parents=True, exist_ok=True)
committed = subprocess.run(
    ["git", "show", "HEAD:frontend/package-lock.json"],
    cwd=root,
    check=True,
    capture_output=True,
).stdout
canonical = json.loads(committed)
local_bytes = (frontend / "package-lock.json").read_bytes()
local = json.loads(local_bytes)
package = json.loads((frontend / "package.json").read_text(encoding="utf-8"))
for kind in ["dependencies", "devDependencies", "optionalDependencies"]:
    if package.get(kind, {}) != canonical["packages"][""].get(kind, {}):
        raise SystemExit("Refusing canonical lock: package dependencies changed")
    if local["packages"][""].get(kind, {}) != canonical["packages"][""].get(kind, {}):
        raise SystemExit("Refusing canonical lock: local locked dependencies changed")
for name, value in local["packages"].items():
    original = canonical["packages"].get(name)
    if original is None or any(
        value.get(key) != original.get(key)
        for key in ["version", "resolved", "integrity"]
    ):
        raise SystemExit(
            "Refusing canonical lock: a retained package version/source changed"
        )

context = Path(tempfile.mkdtemp(prefix="qa-frontend-", dir=runtime))
shutil.copytree(
    frontend,
    context,
    dirs_exist_ok=True,
    ignore=shutil.ignore_patterns("node_modules", "dist", ".env", ".env.*", ".git"),
)
(context / "package-lock.json").write_bytes(committed)
assert (
    hashlib.sha256((frontend / "package-lock.json").read_bytes()).digest()
    == hashlib.sha256(local_bytes).digest()
)
override = runtime / "qa-frontend-context.yaml"
override.write_text(
    "services:\n  web:\n    build:\n      context: "
    + json.dumps(context.as_posix())
    + "\n",
    encoding="utf-8",
)
print(
    "PASS: retained dependency versions/sources match committed lock; host lock unchanged"
)
print("QA build override:", override.relative_to(root))
