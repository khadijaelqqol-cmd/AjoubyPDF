# -*- coding: utf-8 -*-
"""اختبارات سلامة الإصدار: SHA-256، تغطية كل الملفات، وعدم ادعاء التوقيع."""

import os
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

from release_security import (  # noqa: E402
    SigningUnavailableError, parse_manifest, release_assets, sign_file,
    signing_config, verify_manifest, write_manifest,
)
import package_release  # noqa: E402

root = Path(__file__).resolve().parents[1]
tmp = Path(tempfile.mkdtemp())
(tmp / "installers").mkdir()
(tmp / "installers" / "setup.exe").write_bytes(b"installer-bytes")
(tmp / "source.zip").write_bytes(b"source-bytes")

manifest, assets = write_manifest(tmp)
assert manifest.is_file()
assert len(assets) == 2
entries = parse_manifest(manifest)
assert {name for _digest, name in entries} == {
    "installers/setup.exe", "source.zip"}
problems, _ = verify_manifest(tmp)
assert not problems, problems
print("SHA-256 MANIFEST OK (all release assets)")

# تغيير بايت واحد يجب أن يُكتشف
(tmp / "installers" / "setup.exe").write_bytes(b"tampered")
problems, _ = verify_manifest(tmp)
assert any("hash mismatch" in problem for problem in problems), problems
print("TAMPER DETECTION OK")

# ملف إصدار غير مدرج في البيان يُكتشف
(tmp / "installers" / "setup.exe").write_bytes(b"installer-bytes")
(tmp / "extra.exe").write_bytes(b"new-asset")
problems, _ = verify_manifest(tmp)
assert any("not listed" in problem for problem in problems), problems
print("UNLISTED ASSET DETECTION OK")

# لا توقيع وهمي: بدون شهادة حقيقية يرفض التوقيع بوضوح
old_cert = os.environ.pop("AJOUBY_SIGN_CERT", None)
old_pfx = os.environ.pop("AJOUBY_SIGN_PFX", None)
try:
    config = signing_config()
    assert config["certificate"] == ""
    try:
        sign_file(tmp / "installers" / "setup.exe")
    except SigningUnavailableError as exc:
        assert "NOT signed" in str(exc)
    else:
        raise AssertionError("sign_file claimed to sign without a cert")
finally:
    if old_cert is not None:
        os.environ["AJOUBY_SIGN_CERT"] = old_cert
    if old_pfx is not None:
        os.environ["AJOUBY_SIGN_PFX"] = old_pfx
print("NO FALSE SIGNING CLAIM OK")

# الملف غير التنفيذي لا يُنسب إليه إصدار وهمي.
assert package_release.installer_product_version(
    tmp / "installers" / "setup.exe") == ""

# نسخة مثبّت قديمة تمنع التجهيز بدل نشرها باسم الإصدار الجديد.
original_probe = package_release.installer_product_version
try:
    package_release.installer_product_version = lambda path: "1.4.0"
    stale = package_release.stale_installers("1.4.1")
    assert len(stale) == 2, stale
    package_release.installer_product_version = lambda path: "1.4.1"
    assert package_release.stale_installers("1.4.1") == []
finally:
    package_release.installer_product_version = original_probe
print("STALE INSTALLER VERSION GUARD OK")

# أرشيف المصدر لا يحتوي على مثبّتات أو أرشيفات متداخلة.
for source_zip in sorted((root / "release").glob("AjoubyPDF-*-source.zip")):
    with zipfile.ZipFile(source_zip) as bundle:
        names = bundle.namelist()
    assert not any(name.lower().endswith((".exe", ".zip")) for name in names), \
        source_zip.name
    assert not any("/installers/" in name for name in names), source_zip.name
    assert not any(name.endswith("/release/SHA256SUMS.txt")
                   for name in names), source_zip.name
    print("SOURCE ARCHIVE CLEAN OK:", source_zip.name, len(names), "files")

# بيان الإصدار الفعلي (إن وُجدت ملفات) يجب أن يطابق البصمات
actual = root / "release"
if release_assets(actual):
    problems, entries = verify_manifest(actual)
    assert not problems, problems
    print("ACTUAL RELEASE MANIFEST OK (%d files)" % len(entries))
else:
    print("ACTUAL RELEASE MANIFEST SKIPPED (no release assets)")

print("ALL RELEASE SECURITY TESTS PASSED")
