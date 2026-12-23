"""Make a Glint package for one-click installation from a finished build.

Usage: package.py <build output directory> <glint version> <output .tar.gz>
Prints the size and SHA-256 that belong in app/core/glint_install.py.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

# What Chromium's own Windows installer ships (chrome/installer/mini_installer/chrome.release).
FILES = ("chrome.exe", "chrome.dll", "chrome_elf.dll", "chrome_proxy.exe", "chrome_wer.dll", "d3dcompiler_47.dll", "dxcompiler.dll",
         "dxil.dll", "eventlog_provider.dll", "icudtl.dat", "libEGL.dll", "libGLESv2.dll", "resources.pak", "chrome_100_percent.pak",
         "chrome_200_percent.pak", "snapshot_blob.bin", "v8_context_snapshot.bin", "vk_swiftshader.dll", "vk_swiftshader_icd.json", "vulkan-1.dll")
REQUIRED = {"chrome.exe", "chrome.dll", "chrome_elf.dll", "icudtl.dat", "resources.pak", "libEGL.dll", "libGLESv2.dll"}
FOLDERS = ("locales", "MEIPreload", "PrivacySandboxAttestationsPreloaded", "IwaKeyDistribution")


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def chromium_version(executable: Path) -> str:
    command = f"(Get-Item -LiteralPath '{executable}').VersionInfo.ProductVersion"
    return subprocess.run(["powershell", "-NoProfile", "-Command", command], check=True, capture_output=True, text=True).stdout.strip()


def check_settings(build: Path) -> None:
    """Refuse a build made with other settings than args.gn next to this script."""
    def read(path: Path) -> dict[str, str]:
        lines = (line.split("#", 1)[0] for line in path.read_text(encoding="utf-8").splitlines())
        return {name.strip(): value.strip() for name, _, value in (line.partition("=") for line in lines) if value}

    expected, actual = read(Path(__file__).with_name("args.gn")), read(build / "args.gn") if (build / "args.gn").is_file() else {}
    different = sorted(name for name in expected.keys() | actual.keys() if expected.get(name) != actual.get(name))
    if different:
        raise SystemExit("the build has other settings: " + ", ".join(different))


def main() -> None:
    build, version, output = Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]).resolve()
    check_settings(build)
    names = [name for name in FILES if (build / name).is_file()]
    missing = REQUIRED - set(names)
    if missing:
        raise SystemExit("missing from the build: " + ", ".join(sorted(missing)))
    chromium = chromium_version(build / "chrome.exe")
    names += [f"{chromium}.manifest"] if (build / f"{chromium}.manifest").is_file() else []
    for folder in FOLDERS:
        names += sorted(path.relative_to(build).as_posix() for path in (build / folder).rglob("*")
                        if path.is_file() and path.suffix not in {".info", ".pdb", ".lib"}) if (build / folder).is_dir() else []
    checksums = {name: digest(build / name) for name in names}
    metadata = {"schema": 1, "native_version": version, "chromium_version": chromium, "platform": "win32", "architecture": "x64",
                "build_kind": "chromium-fork", "executable": "chrome.exe", "executable_sha256": checksums["chrome.exe"], "files_sha256": checksums}
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        manifest = Path(directory) / "native-release.json"
        manifest.write_text(json.dumps(metadata, indent=1), encoding="utf-8")

        def plain(info: tarfile.TarInfo) -> tarfile.TarInfo:
            info.mtime, info.uid, info.gid, info.uname, info.gname, info.mode = 0, 0, 0, "", "", 0o644
            return info

        with output.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=9, mtime=0, filename="") as packed, \
                tarfile.open(fileobj=packed, mode="w") as archive:
            archive.add(manifest, "native-release.json", filter=plain)
            for name in names:
                archive.add(build / name, name, filter=plain)
    print(json.dumps({"version": chromium, "files": len(names), "unpacked": sum((build / name).stat().st_size for name in names),
                      "size": output.stat().st_size, "sha256": digest(output)}))


if __name__ == "__main__":
    main()
