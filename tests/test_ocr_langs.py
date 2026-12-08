# -*- coding: utf-8 -*-
"""Phase 4: Tesseract discovery, catalog, secure download, atomic install."""

import hashlib
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ajoubi import ocr_langs as O  # noqa: E402

tmp = tempfile.mkdtemp(prefix="ajouby_ocr_")
tessdata = os.path.join(tmp, "tessdata")
os.makedirs(tessdata)
with open(os.path.join(tessdata, "eng.traineddata"), "wb") as fh:
    fh.write(b"x" * 4096)
with open(os.path.join(tessdata, "ara.traineddata"), "wb") as fh:
    fh.write(b"y" * 4096)

orig_find = O.find_tesseract
orig_dirs = O.candidate_tessdata_dirs
O.find_tesseract = lambda: ""
O.candidate_tessdata_dirs = lambda *_a, **_k: [tessdata]
try:
    d = O.discover()
    assert {"eng", "ara"} <= d.installed
    assert d.tessdata_dirs == [tessdata]
    assert d.tesseract == ""

    rows = O.languages_table(d.installed)
    assert len(rows) == 19
    ar = next(r for r in rows if r["ui"] == "ar")
    assert ar["ocr_codes"] == ["ara"] and ar["installed"]
    assert O.missing_languages("ara+fra+eng", d.installed) == ["fra"]
    assert O.normalize_lang_code(["ara", "fra", "ara", "x y"]) == "ara+fra"
    assert O.is_rtl("ara") and O.is_rtl("fas") and O.is_rtl("heb")
    assert not O.is_rtl("eng")
    assert O.pytesseract_config("ara+fra", 6) == "--psm 6 -l ara+fra"
    print("DISCOVERY + 19-LANGUAGE TABLE OK:", len(d.installed), "installed")

    # --- secure download + SHA-256 + atomic install -------------------
    payload = b"TRAINEDDATA" * 500
    digest = hashlib.sha256(payload).hexdigest()

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.close()

    calls = []

    def opener(url, timeout=60):
        calls.append(url)
        return Resp(payload)

    res = O.download_pack("fra", tessdata, variant="fast", opener=opener,
                          expected_sha256=digest)
    assert res["verified"] and res["sha256"] == digest
    final = os.path.join(tessdata, "fra.traineddata")
    assert os.path.isfile(final)
    with open(final, "rb") as fh:
        assert fh.read() == payload
    assert O.verify_installed(tessdata) == []
    assert calls and calls[0].startswith("https://")
    assert not [n for n in os.listdir(tessdata) if n.endswith(".part")]
    print("SHA-256 + ATOMIC INSTALL OK")

    # cached / force
    cached = O.download_pack("fra", tessdata, opener=opener,
                             expected_sha256=digest)
    assert cached.get("cached") and cached["sha256"] == digest

    # --- mismatch rejected, no leftover file -------------------------
    try:
        O.download_pack("deu", tessdata, opener=opener,
                        expected_sha256="0" * 64)
    except ValueError as exc:
        assert "SHA-256" in str(exc)
    else:
        raise AssertionError("hash mismatch was not rejected")
    assert not os.path.exists(os.path.join(tessdata, "deu.traineddata"))
    assert not [n for n in os.listdir(tessdata) if n.endswith(".part")]

    # --- interrupted download leaves no target -----------------------
    class Broken(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.close()

        def read(self, *a):
            raise OSError("network lost")

    try:
        O.download_pack("ita", tessdata,
                        opener=lambda *a, **k: Broken(b""))
    except OSError:
        pass
    assert not os.path.exists(os.path.join(tessdata, "ita.traineddata"))
    assert not [n for n in os.listdir(tessdata) if n.endswith(".part")]
    print("HASH MISMATCH + INTERRUPTION SAFETY OK")

    # --- HTTPS / host allow-list -------------------------------------
    for bad in ("http://raw.githubusercontent.com/x",
                "https://evil.example/x.traineddata"):
        try:
            O._check_url(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("unsafe URL accepted: " + bad)
    assert O._check_url(
        "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/"
        "main/eng.traineddata")
    print("HTTPS + HOST ALLOW-LIST OK")

    # --- explicit consent and multi-language install ------------------
    try:
        O.install_languages(["fra"], dest_dir=tessdata, opener=opener)
    except PermissionError:
        pass
    else:
        raise AssertionError("install ran without consent")
    results = O.install_languages(
        ["eng", "ara"], dest_dir=tessdata, opener=opener, confirmed=True,
        expected_hashes={"eng": digest, "ara": digest})
    assert len(results) == 2 and all(r["verified"] for r in results)
    print("CONSENT + MULTI-LANGUAGE INSTALL OK")

    # --- offline discovery sees installed packs ----------------------
    d2 = O.discover()
    assert {"eng", "ara", "fra"} <= d2.installed
    assert O.missing_languages("ara+fra+eng", d2.installed) == []
    table = O.installable_languages(d2.installed)
    assert any(row["code"] == "ara" and row["installed"] for row in table)
    assert O.pack_size("ara", "best") > O.pack_size("ara", "fast") > 0
    print("OFFLINE INSTALLED-PACK DETECTION OK")
finally:
    O.find_tesseract = orig_find
    O.candidate_tessdata_dirs = orig_dirs

print("PHASE 4 TESTS PASSED")
