#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Copy the built installers into release/installers and write SHA256SUMS.txt.

Run after scripts\\build_installers.bat:

    python scripts\\package_release.py
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "dist" / "installers"
DST = ROOT / "release" / "installers"
sys.path.insert(0, str(ROOT / "scripts"))
from release_security import sha256_file, write_manifest  # noqa: E402

INSTALLERS = (
    ("AjoubyPDF_Setup_win10.exe", "Windows 10/11 (64-bit)"),
    ("AjoubyPDF_Setup_win7.exe", "Windows 7/8 (64-bit + SP1)"),
)


def app_version() -> str:
    text = (ROOT / "ajoubi" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    return match.group(1) if match else "unknown"


def human_size(size: int) -> str:
    return "%.1f MB" % (size / 1_000_000)


def installer_product_version(path: Path) -> str:
    """Read the Windows ProductVersion resource, or "" when unavailable."""
    try:
        with path.open("rb") as handle:
            if handle.read(2) != b"MZ":
                return ""
    except OSError:
        return ""
    script = (
        "(Get-Item -LiteralPath '%s').VersionInfo.ProductVersion"
        % str(path).replace("'", "''"))
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             script],
            capture_output=True, text=True, timeout=30)
    except Exception:
        return ""
    return (result.stdout or "").strip()


def stale_installers(version: str):
    problems = []
    for name, _target in INSTALLERS:
        found = installer_product_version(SRC / name)
        if found and found != version and not found.startswith(version + "."):
            problems.append((name, found))
    return problems


def main() -> int:
    version = app_version()
    missing = [name for name, _ in INSTALLERS if not (SRC / name).is_file()]
    if missing:
        print("Missing installer(s) in dist\\installers:")
        for name in missing:
            print("  - " + name)
        print("\nRun scripts\\build_installers.bat first.")
        return 1

    stale = stale_installers(version)
    if stale:
        print("Installer version mismatch (refusing to package stale binaries):")
        for name, found in stale:
            print("  - %s reports %s, expected %s" % (name, found, version))
        print(
            "\nRebuild with scripts\\build_win10.bat, scripts\\build_win7.bat "
            "and scripts\\build_installers.bat, then run this script again.\n"
            "Publishing old installers as %s would be misleading." % version)
        return 1

    DST.mkdir(parents=True, exist_ok=True)
    print("Ajouby PDF %s - release assets\n" % version)

    for name, target in INSTALLERS:
        source = SRC / name
        destination = DST / name
        shutil.copy2(source, destination)
        size = destination.stat().st_size
        print("  %-32s %10s  %s" % (name, human_size(size), target))

    source_zip = ROOT / "dist" / ("AjoubyPDF-%s-source.zip" % version)
    if source_zip.is_file():
        shutil.copy2(source_zip, ROOT / "release" / source_zip.name)
        print("  %-32s %10s  source archive" % (
            source_zip.name, human_size(source_zip.stat().st_size)))

    manifest, assets = write_manifest(ROOT / "release")
    print("\nChecksums: %s (%d files)" % (manifest, len(assets)))
    for asset in assets:
        print("  %s  %s" % (sha256_file(asset), asset.name))
    print(
        "\nPublish on GitHub:\n"
        "  1. Open the repository -> Releases -> Draft a new release\n"
        "  2. Tag: v%s   Title: Ajouby PDF %s\n"
        "  3. Attach both .exe files from release\\installers\\\n"
        "  4. Paste SHA256SUMS.txt into the release notes\n"
        "  5. Publish\n\n"
        "Do not commit the .exe files: they belong in GitHub Releases.\n"
        "See release\\README.md for details." % (version, version)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
