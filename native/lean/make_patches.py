"""Build the lean Glint patch set for one Chromium version from the reviewed originals.

Glint needs only what Chromium has no switch for: hardware limits and an ordinary name for a
hidden browser, plus one fix that lets a non-English Windows build it. 0004-profile-device.patch (another
graphics card of the same generation, a right screen at any scale) is written by hand on top of these three. Everything else (WebRTC routing, text rendering, languages, screen, automation
flag) uses stock switches; see app/core/glint_launch.py.

Usage: make_patches.py <directory with original files of the version> <output directory>
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

PATCHES = Path(__file__).resolve().parents[1] / "patches"
FRAME = "third_party/blink/renderer/core/frame/"


def split(patch: Path) -> dict[str, str]:
    text = patch.read_text(encoding="utf-8")
    return {re.match(r"a/(\S+) b/", block).group(1): "diff --git " + block
            for block in re.split(r"(?m)^diff --git ", text)[1:]}


def insert_once(path: Path, anchor: str, addition: str) -> None:
    text = path.read_bytes().decode("utf-8")
    if text.count(anchor) != 1:
        raise SystemExit(f"{path}: expected one anchor {anchor!r}, found {text.count(anchor)}")
    path.write_bytes(text.replace(anchor, addition + anchor if anchor.startswith('  "coop') else anchor + addition).encode("utf-8"))


def build(source: Path, output: Path, name: str, original: str, manual, skipped=(), then="") -> None:
    blocks = {key: value for key, value in split(next(PATCHES.glob(original))).items() if key not in skipped}
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)

        def git(*arguments: str) -> str:
            return subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "user.name=glint", "-c", "user.email=glint@localhost", *arguments],
                                  cwd=work, check=True, capture_output=True, text=True, encoding="utf-8").stdout

        git("init", "-q")
        for file, block in blocks.items():
            if "\nnew file mode" not in block:
                target = work / file
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((source / file).read_bytes())
        git("add", "-A")
        git("commit", "-q", "-m", "base")
        for file, block in blocks.items():
            if file in manual:
                manual[file](work / file)
                continue
            single = work / ".git" / "single.patch"
            single.write_text(block, encoding="utf-8", newline="\n")
            git("apply", "--whitespace=nowarn", str(single))
        for file, block in (split(Path(__file__).with_name(then)) if then else {}).items():
            if file in blocks:
                single = work / ".git" / "single.patch"
                single.write_text(block, encoding="utf-8", newline="\n")
                git("apply", "--whitespace=nowarn", str(single))
        git("add", "-A")
        result = git("diff", "--cached", "--no-color", "--full-index")
        output.mkdir(parents=True, exist_ok=True)
        (output / name).write_text(result, encoding="utf-8", newline="\n")
        print(name, len(blocks), "files,", result.count("\n+") - result.count("\n+++"), "added lines")


def midl(path: Path) -> None:
    insert_once(path, "from functools import reduce\n", "\nfrom midl_locale import normalize_windows_name_hashes\n")
    insert_once(path, "    # Also blank out the minor version number.\n    if filename.endswith('.tlb'):\n",
                "        # Hashes must use the library locale, not the build host's user locale.\n"
                "        contents = normalize_windows_name_hashes(contents)\n")


def main() -> None:
    source, output = Path(sys.argv[1]), Path(sys.argv[2])
    build(source, output, "0001-hardware-limits.patch", "0001-*.patch", {
        FRAME + "build.gni": lambda path: insert_once(
            path, '  "coop_access_violation_report_body.cc",\n',
            '  "camouflow_hardware_configuration.h",\n  "camouflow_hardware_limits.h",\n'),
        FRAME + "DEPS": lambda path: insert_once(
            path, "specific_include_rules = {\n",
            '  "camouflow_hardware_configuration\\\\.h": [\n    "+base/command_line.h",\n  ],\n'),
    }, then="safe-buffers.patch")  # Chromium refuses raw pointer arithmetic
    build(source, output, "0002-hidden-user-agent.patch", "0006-*.patch", {},
          skipped={"components/embedder_support/user_agent_utils_unittest.cc"})
    # Build tooling only: on a non-English Windows midl.exe writes locale-dependent hashes.
    build(source, output, "0003-midl-locale.patch", "0002-midl-*.patch", {"build/toolchain/win/midl.py": midl})


if __name__ == "__main__":
    main()
