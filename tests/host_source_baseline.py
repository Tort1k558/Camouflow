"""Regenerate the record that lets frozen Glint evidence checks ignore later product changes.

Recorded Glint measurements pin the SHA-256 of every Python source under ``app/``.
Product work changes those sources after the measurement. Instead of rewriting old
evidence, the tests reverse a patch to reconstruct the measured bytes. Run this
after changing, adding or removing a Python file under ``app/``::

    python tests/host_source_baseline.py

It rewrites ``native/drafts/environment/post-evidence-host-sources.patch`` and
``.json``. It needs the baseline commit in the local Git history; the tests do not.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "5e39b29ad2d6ee800ea8f2f3ebe9b063e634e5a0"
DIRECTORY = ROOT / "native/drafts/environment"
PATCH = DIRECTORY / "post-evidence-host-sources.patch"
RECORD = DIRECTORY / "post-evidence-host-sources.json"


def git(*arguments: str) -> bytes:
    return subprocess.run(["git", "-c", "core.autocrlf=true", "-c", "core.quotepath=false", *arguments],
                          cwd=ROOT, check=True, capture_output=True).stdout


def main() -> int:
    changed, added = [], []
    for line in git("diff", "--name-status", "--no-renames", BASELINE, "--", "app").decode("utf-8").splitlines():
        status, name = line.split("\t", 1)
        if not name.endswith(".py"):
            continue
        if status == "M":
            changed.append(name)
        elif status == "A":
            added.append(name)
        else:
            raise SystemExit(f"Unsupported change {status} for {name}: extend the baseline record by hand")
    added += [name for name in git("ls-files", "--others", "--exclude-standard", "--", "app").decode("utf-8").splitlines()
              if name.endswith(".py")]
    changed.sort()
    added = sorted(set(added))
    patch = b""
    if changed:
        diff = git("diff", "--no-color", "--no-ext-diff", BASELINE, "--", *changed).replace(b"\r\n", b"\n")
        patch = b"\n".join(line for line in diff.split(b"\n") if not line.startswith(b"index "))
    sources = {}
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        for name in changed:
            target = base / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((ROOT / name).read_bytes().decode("utf-8-sig").replace("\r\n", "\n").encode("utf-8"))
        if changed:
            (base / "p.patch").write_bytes(patch)
            subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "--reverse", "--whitespace=error", "p.patch"],
                           cwd=base, check=True, capture_output=True)
        for name in changed:
            measured = git("show", f"{BASELINE}:{name}")
            if b"\r" in measured or (base / name).read_bytes() != measured:
                raise SystemExit(f"Reversed patch does not reproduce the baseline for {name}")
            if b"\r\n" in (ROOT / name).read_bytes():
                measured = measured.replace(b"\n", b"\r\n")
            sources[name] = hashlib.sha256(measured).hexdigest()
    PATCH.write_bytes(patch)
    record = {"schema": 1, "baseline_commit": BASELINE, "patch": PATCH.name,
              "patch_sha256": hashlib.sha256(patch).hexdigest(), "sources": sources, "added": added}
    RECORD.write_bytes((json.dumps(record, indent=2) + "\n").encode("utf-8"))
    print(f"{len(sources)} changed, {len(added)} added since {BASELINE[:7]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
