#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Release integrity helpers: SHA-256 manifests and optional code signing.

Nothing here claims a file is signed. Signing only happens when a real
certificate is explicitly configured through environment variables.

Usage:
    python scripts/release_security.py status
    python scripts/release_security.py hash [--release-dir release]
    python scripts/release_security.py verify [--release-dir release]
    python scripts/release_security.py sign release\\installers\\*.exe

Signing environment variables:
    AJOUBY_SIGN_CERT      path to a .pfx/.p12 code-signing certificate
    AJOUBY_SIGN_PASSWORD  certificate password (never commit it)
    AJOUBY_SIGNTOOL       optional full path to signtool.exe
    AJOUBY_TIMESTAMP_URL  optional RFC3161 timestamp URL
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RELEASE = ROOT / "release"
MANIFEST_NAME = "SHA256SUMS.txt"
ASSET_SUFFIXES = {".exe", ".msi", ".zip", ".7z", ".cab"}
SIGNABLE_SUFFIXES = {".exe", ".msi", ".cab"}
TIMESTAMP_URL = "http://timestamp.digicert.com"


class SigningUnavailableError(RuntimeError):
    """Raised when signing is requested without a real certificate/tool."""


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def release_assets(release_dir=DEFAULT_RELEASE):
    """Every distributable file under release/, excluding manifests/logs."""
    release_dir = Path(release_dir)
    assets = []
    if not release_dir.is_dir():
        return assets
    for path in sorted(release_dir.rglob("*")):
        if not path.is_file():
            continue
        if path.name == MANIFEST_NAME or path.suffix.lower() == ".log":
            continue
        if path.suffix.lower() in ASSET_SUFFIXES:
            assets.append(path)
    return assets


def write_manifest(release_dir=DEFAULT_RELEASE, manifest_path=None):
    release_dir = Path(release_dir)
    manifest_path = Path(manifest_path or (release_dir / MANIFEST_NAME))
    assets = release_assets(release_dir)
    if not assets:
        raise FileNotFoundError(
            "No release assets found in %s (build the installers first)."
            % release_dir)
    lines = [
        "# Ajouby PDF release checksums (SHA-256).",
        "# Verify with: python scripts/release_security.py verify",
        "# The installer EXEs are unsigned unless a real certificate was used.",
    ]
    for path in assets:
        lines.append("%s  %s" % (sha256_file(path),
                                 path.relative_to(release_dir).as_posix()))
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest_path, assets


def parse_manifest(manifest_path=DEFAULT_RELEASE / MANIFEST_NAME):
    entries = []
    with open(manifest_path, "r", encoding="utf-8") as handle:
        for raw in handle:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(None, 1)
            if len(parts) != 2:
                raise ValueError("invalid checksum line: %s" % line)
            entries.append((parts[0].lower(), parts[1].strip()))
    return entries


def verify_manifest(release_dir=DEFAULT_RELEASE, manifest_path=None):
    release_dir = Path(release_dir)
    manifest_path = Path(manifest_path or (release_dir / MANIFEST_NAME))
    entries = parse_manifest(manifest_path)
    if not entries:
        raise ValueError("checksum manifest is empty")
    problems = []
    for expected, relative in entries:
        target = release_dir / relative
        if not target.is_file():
            problems.append("missing: %s" % relative)
        elif sha256_file(target) != expected:
            problems.append("hash mismatch: %s" % relative)
    listed = {relative for _digest, relative in entries}
    for asset in release_assets(release_dir):
        relative = asset.relative_to(release_dir).as_posix()
        if relative not in listed:
            problems.append("not listed: %s" % relative)
    return problems, entries


def find_signtool():
    configured = os.environ.get("AJOUBY_SIGNTOOL", "").strip()
    if configured and Path(configured).is_file():
        return configured
    found = shutil.which("signtool")
    if found:
        return found
    kits = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
    for candidate in sorted(
            (kits / "Windows Kits" / "10" / "bin").glob(
                "*/x64/signtool.exe"), reverse=True):
        if candidate.is_file():
            return str(candidate)
    return ""


def signing_config():
    cert = (os.environ.get("AJOUBY_SIGN_CERT")
            or os.environ.get("AJOUBY_SIGN_PFX") or "").strip()
    password = os.environ.get("AJOUBY_SIGN_PASSWORD", "")
    return {
        "certificate": cert,
        "certificate_exists": bool(cert and Path(cert).is_file()),
        "password_set": bool(password),
        "signtool": find_signtool(),
        "timestamp_url": os.environ.get("AJOUBY_TIMESTAMP_URL",
                                        TIMESTAMP_URL),
    }


def sign_file(path):
    """Sign one EXE only when a real certificate and signtool exist."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(str(path))
    config = signing_config()
    if not config["certificate"]:
        raise SigningUnavailableError(
            "No code-signing certificate configured. Set AJOUBY_SIGN_CERT "
            "to a real .pfx file. The file was NOT signed.")
    if not config["certificate_exists"]:
        raise SigningUnavailableError(
            "AJOUBY_SIGN_CERT does not point to an existing certificate.")
    if not config["signtool"]:
        raise SigningUnavailableError(
            "signtool.exe was not found. Install the Windows SDK or set "
            "AJOUBY_SIGNTOOL.")
    command = [
        config["signtool"], "sign", "/fd", "sha256", "/td", "sha256",
        "/tr", config["timestamp_url"], "/f", config["certificate"],
    ]
    if config["password_set"]:
        command += ["/p", os.environ.get("AJOUBY_SIGN_PASSWORD", "")]
    command.append(str(path))
    subprocess.run(command, check=True)
    return path


def _authenticode_status(path):
    """Return signed/unsigned/unknown using PowerShell, without guessing."""
    script = (
        "$s=Get-AuthenticodeSignature -LiteralPath '%s';"
        "Write-Output $s.Status" % str(path).replace("'", "''"))
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             script],
            capture_output=True, text=True, timeout=30)
    except Exception:
        return "unknown"
    value = (result.stdout or "").strip()
    if value == "Valid":
        return "signed"
    if value in ("NotSigned", "HashMismatch", "NotTrusted",
                 "UnknownError"):
        return "unsigned"
    return "unknown"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "hash", "verify", "sign"))
    parser.add_argument("files", nargs="*")
    parser.add_argument("--release-dir", default=str(DEFAULT_RELEASE))
    args = parser.parse_args(argv)
    release_dir = Path(args.release_dir)

    if args.action == "status":
        config = signing_config()
        print("certificate configured:", bool(config["certificate"]))
        print("certificate exists:", config["certificate_exists"])
        print("signtool:", config["signtool"] or "not found")
        for asset in release_assets(release_dir):
            if asset.suffix.lower() in SIGNABLE_SUFFIXES:
                print("%-12s %s" % (_authenticode_status(asset), asset.name))
            else:
                print("%-12s %s (archive, not signable)" % ("n/a", asset.name))
        return 0

    if args.action == "hash":
        manifest, assets = write_manifest(release_dir)
        print("Wrote %d checksums to %s" % (len(assets), manifest))
        return 0

    if args.action == "verify":
        problems, entries = verify_manifest(release_dir)
        for problem in problems:
            print("ERROR:", problem)
        if problems:
            return 1
        print("Verified %d release file(s)." % len(entries))
        return 0

    files = [Path(item) for item in args.files]
    if not files:
        files = [asset for asset in release_assets(release_dir)
                 if asset.suffix.lower() in SIGNABLE_SUFFIXES]
    if not files:
        print("No signable files (.exe/.msi/.cab) found.")
        return 1
    for path in files:
        if path.suffix.lower() not in SIGNABLE_SUFFIXES:
            raise SigningUnavailableError(
                "Not a signable file (expected .exe/.msi/.cab): %s" % path)
        sign_file(path)
        print("Signed with the configured certificate:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
