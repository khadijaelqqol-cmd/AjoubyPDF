# -*- coding: utf-8 -*-
"""1.7.1 polish: font fallbacks, 19-language library, OCR progress/cancel/persistence."""

import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ajoubi.qt_compat import (  # noqa: E402
    QApplication, QSettings, Qt, QMessageBox,
)
for name in ("information", "warning", "critical"):
    setattr(QMessageBox, name, staticmethod(lambda *a, **k: None))
QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, tempfile.mkdtemp())
app = QApplication.instance() or QApplication([])

from ajoubi import i18n, theme  # noqa: E402

# --- 1. font fallback chain covers Arabic + CJK ------------------------
assert "Tahoma" in theme.APP_FONT_FAMILIES
assert any("YaHei" in f or "CJK" in f for f in theme.APP_FONT_FAMILIES)
assert any("Y Gothic" in f for f in theme.APP_FONT_FAMILIES) or \
    any("Meiryo" in f for f in theme.APP_FONT_FAMILIES)
font = theme.apply_app_font(app)
assert app.font().pointSize() == 10
families = list(font.families()) if hasattr(font, "families") else []
if families:
    assert "Segoe UI" in families
print("FONT FALLBACK OK:", len(theme.APP_FONT_FAMILIES), "families")

# --- 2. PDF Library works in all 19 languages --------------------------
from ajoubi.library import LibraryStore, LibraryDialog  # noqa: E402

settings = QSettings("Ajouby", "Ajouby PDF")
store = LibraryStore(settings)
dlg = LibraryDialog(store)
samples = ("library", "library_add", "library_search", "library_remove_confirm")
try:
    for code in i18n.LANGUAGES:
        i18n.set_language(code)
        dlg.retranslate()
        assert dlg.windowTitle() == i18n.tr("library"), code
        assert dlg.add_btn.text() == i18n.tr("library_add"), code
        assert dlg.search.placeholderText() == i18n.tr("library_search"), code
        assert dlg.sort.count() > 0 and dlg.sort.itemText(0), code
        for key in samples:
            assert i18n.tr(key), (code, key)
            if code != "en":
                assert i18n.tr(key) != i18n.TRANSLATIONS["en"][key] or \
                    key == "library_remove_confirm", (code, key)
        # formatted message keeps its placeholder, never leaks "{0}"
        msg = i18n.tr("library_remove_confirm", "X")
        assert "X" in msg and "{0}" not in msg, (code, msg)
        want = Qt.RightToLeft if code in ("ar", "fa") else Qt.LeftToRight
        assert dlg.layoutDirection() == want, code
    print("LIBRARY 19-LANGUAGE OK (%d langs)" % len(i18n.LANGUAGES))
finally:
    dlg.close()
    i18n.set_language("en")

# --- 2b. OCR dialogs localize their buttons ---------------------------
from ajoubi.ocr_dialog import (  # noqa: E402
    OCRLanguageManagerDialog, OCRLanguagePickDialog,
)
from ajoubi.qt_compat import QDialogButtonBox  # noqa: E402
for code in ("ar", "fr", "en", "zh"):
    i18n.set_language(code)
    mgr = OCRLanguageManagerDialog()
    assert mgr.close_btn.text() == i18n.tr("close"), code
    mgr.close()
    pick = OCRLanguagePickDialog({"eng", "ara"})
    assert pick.findChild(QDialogButtonBox) is not None, code
    box = pick.findChild(QDialogButtonBox)
    assert box.button(QDialogButtonBox.Ok).text() == i18n.tr("ok"), code
    assert box.button(QDialogButtonBox.Cancel).text() == i18n.tr("cancel"), code
    pick.close()
i18n.set_language("en")
print("OCR DIALOG BUTTONS LOCALIZED OK (4 langs)")

# --- 3. OCR progress, cancel and persistence --------------------------
from ajoubi import ocr_langs as O  # noqa: E402

payload = b"PACK" * 400
digest = O.hashlib.sha256(payload).hexdigest()


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def opener(url, timeout=60):
    return Resp(payload)


seen = []
tmp = tempfile.mkdtemp()
res = O.download_pack("ara", tmp, opener=opener, expected_sha256=digest,
                      progress=lambda n: seen.append(n))
assert res["verified"] and seen and seen[-1] == len(payload)
assert O.verify_installed(tmp) == []
print("OCR PROGRESS OK:", len(seen), "callbacks")

seen.clear()
try:
    O.download_pack("fra", tmp, opener=opener, progress=lambda n: False)
except O.DownloadCancelled:
    pass
else:
    raise AssertionError("cancel was not honoured")
assert not os.path.exists(os.path.join(tmp, "fra.traineddata"))
assert not [n for n in os.listdir(tmp) if n.endswith(".part")]
print("OCR CANCEL OK: no partial or final file")

# persistence: a new app version directory keeps packs + manifest
newdir = tmp + "_v171"
import shutil
shutil.copytree(tmp, newdir)
assert "ara" in O.read_manifest(newdir)
assert O.verify_installed(newdir) == []
assert os.path.isfile(os.path.join(newdir, "ara.traineddata"))
default_dir = O.install_target_dir()
assert "AjoubyPDF" in default_dir and os.path.isabs(default_dir)
assert not default_dir.startswith(tempfile.gettempdir())
print("OCR PERSISTENCE OK: packs + manifest survive version change")

# merged tessdata: packs from separate dirs become visible to Tesseract while
# an explicitly-set TESSDATA_PREFIX is still honoured (test isolation).
sys_dir = tempfile.mkdtemp(prefix="sys_td_")
usr_dir = tempfile.mkdtemp(prefix="usr_td_")
for folder, code in ((sys_dir, "eng"), (usr_dir, "ara")):
    with open(os.path.join(folder, code + ".traineddata"), "wb") as fh:
        fh.write(b"X" * 2048)
    with open(os.path.join(folder, "pdf.ttf"), "wb") as fh:
        fh.write(b"F" * 2048)
merged = tempfile.mkdtemp(prefix="merged_") + os.sep + "tessdata"

orig_dirs = O.candidate_tessdata_dirs
orig_merged = O.merged_tessdata_dir
old_prefix = os.environ.get("TESSDATA_PREFIX")
try:
    os.environ.pop("TESSDATA_PREFIX", None)
    O.candidate_tessdata_dirs = lambda *a, **k: [sys_dir, usr_dir]
    O.merged_tessdata_dir = lambda: merged
    out = O.prepare_tessdata_env()
    assert out == merged, out
    assert os.path.isfile(os.path.join(merged, "eng.traineddata"))
    assert os.path.isfile(os.path.join(merged, "ara.traineddata"))
    assert os.path.isfile(os.path.join(merged, "pdf.ttf"))
    assert os.environ["TESSDATA_PREFIX"] == merged
    # external prefix is left untouched
    os.environ["TESSDATA_PREFIX"] = sys_dir
    assert O.prepare_tessdata_env() == sys_dir
    assert os.environ["TESSDATA_PREFIX"] == sys_dir
    print("OCR MERGED-TESSDATA OK: system + user packs, prefix honoured")
finally:
    O.candidate_tessdata_dirs = orig_dirs
    O.merged_tessdata_dir = orig_merged
    if old_prefix is None:
        os.environ.pop("TESSDATA_PREFIX", None)
    else:
        os.environ["TESSDATA_PREFIX"] = old_prefix

print("ALL 1.7.1 POLISH TESTS PASSED")
