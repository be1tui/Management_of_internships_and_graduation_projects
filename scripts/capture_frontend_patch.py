"""Snapshot exact pre-edit sources, then export only the phase's unified diff.

Usage: capture_frontend_patch.py snapshot phase2c frontend/src/path.tsx
       capture_frontend_patch.py export phase2c
"""

import difflib
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
command, phase, *files = sys.argv[1:]
if not phase.isalnum():
    raise SystemExit("Phase name must be alphanumeric")
directory = ROOT / "tests/.runtime" / (phase + "-baseline")
manifest = ROOT / "docs/changes" / (phase + "-baseline.json")
if command == "snapshot":
    hashes = (
        json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
    )
    for name in files:
        source = (ROOT / name).resolve()
        if ROOT not in source.parents:
            raise SystemExit("Source must be inside the workspace")
        relative = source.relative_to(ROOT)
        saved = directory / relative
        if saved.exists():
            raise SystemExit("Baseline already saved; refusing to replace: " + name)
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_bytes(source.read_bytes())
        hashes[relative.as_posix()] = hashlib.sha256(source.read_bytes()).hexdigest()
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps(hashes, indent=2) + "\n", encoding="utf-8")
elif command == "export":
    hashes = json.loads(manifest.read_text(encoding="utf-8"))
    with (manifest.parent / (phase + "-frontend.patch")).open(
        "w", encoding="utf-8", newline="\n"
    ) as output:
        for name, digest in hashes.items():
            saved = directory / name
            assert hashlib.sha256(saved.read_bytes()).hexdigest() == digest
            before = saved.read_text(encoding="utf-8")
            after = (ROOT / name).read_text(encoding="utf-8")
            if before != after:
                output.write(f"diff --git a/{name} b/{name}\n")
                output.writelines(
                    difflib.unified_diff(
                        before.splitlines(keepends=True),
                        after.splitlines(keepends=True),
                        fromfile="a/" + name,
                        tofile="b/" + name,
                    )
                )
else:
    raise SystemExit("Expected snapshot or export")
print("Frontend phase patch:", command, phase)
