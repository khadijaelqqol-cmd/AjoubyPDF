# -*- coding: utf-8 -*-
"""Phase 3: all 19 languages, library keys, RTL and instant switching."""

import os
import re
import sys
import tempfile

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ajoubi import i18n  # noqa: E402
from ajoubi.qt_compat import (  # noqa: E402
    QApplication, QSettings, Qt, QMessageBox,
)

QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning = staticmethod(lambda *a, **k: None)
QMessageBox.critical = staticmethod(lambda *a, **k: None)

QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope,
                  tempfile.mkdtemp())
app = QApplication.instance() or QApplication([])

# --- every English key exists in every one of the 19 languages ---------
assert len(i18n.LANGUAGES) == 19
missing = i18n.missing_translations()
assert missing == {}, missing
print("KEY COMPLETENESS OK: 19/19 languages, %d keys" %
      len(i18n.TRANSLATIONS["en"]))

# --- placeholders stay identical --------------------------------------
ph = re.compile(r"\{[0-9]+\}")
for code, table in i18n.TRANSLATIONS.items():
    for key, value in table.items():
        expected = set(ph.findall(i18n.TRANSLATIONS["en"].get(key, "")))
        actual = set(ph.findall(str(value)))
        if expected != actual:
            raise AssertionError((code, key, expected, actual))
print("PLACEHOLDER CHECK OK")

# --- library keys present everywhere and not silently English ---------
lib_keys = sorted(k for k in i18n.TRANSLATIONS["en"]
                  if k.startswith("library"))
assert len(lib_keys) >= 35
for code in i18n.LANGUAGES:
    table = i18n.TRANSLATIONS[code]
    for key in lib_keys:
        assert key in table, (code, key)
        assert str(table[key]).strip(), (code, key)
        # "Name" is legitimately identical in German; only allow values
        # that contain no translatable words (sort order labels).
        if code != "en" and key not in (
                "library_sort_name_asc", "library_sort_name_desc"):
            assert table[key] != i18n.TRANSLATIONS["en"][key], (code, key)
print("LIBRARY TRANSLATIONS OK:", len(lib_keys), "keys x 19 languages")

# --- all library keys used by the source are translated ---------------
source = open(os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "ajoubi", "library.py"),
    "r", encoding="utf-8").read()
used = set(re.findall(r"i18n\.tr\(\s*[\"']([^\"']+)[\"']", source))
assert used, "no i18n keys found in library.py"
for code in i18n.LANGUAGES:
    for key in used:
        assert key in i18n.TRANSLATIONS.get(code, {}), (code, key)
print("SOURCE KEYS OK:", len(used), "library.py keys")

# --- RTL and instant switching through the real dialog ----------------
from ajoubi.library import LibraryStore, LibraryDialog  # noqa: E402

settings = QSettings(i18n.ORG_NAME, i18n.APP_NAME) \
    if hasattr(i18n, "ORG_NAME") else QSettings("Ajouby", "Ajouby PDF")
store = LibraryStore(settings)
dlg = LibraryDialog(store)
originals = (i18n.get_language(),)
try:
    for code in i18n.LANGUAGES:
        i18n.set_language(code)
        dlg.retranslate()
        assert dlg.windowTitle() == i18n.tr("library"), code
        assert dlg.title.text() == i18n.tr("library"), code
        assert dlg.add_btn.text() == i18n.tr("library_add"), code
        assert dlg.search.placeholderText() == i18n.tr("library_search"), code
        expected_dir = (Qt.RightToLeft if code in ("ar", "fa")
                        else Qt.LeftToRight)
        assert dlg.layoutDirection() == expected_dir, code
        assert i18n.is_rtl(code) == (code in ("ar", "fa"))
    # instant switch in the running dialog
    i18n.set_language("ar")
    dlg.retranslate()
    arabic_title = dlg.title.text()
    i18n.set_language("fr")
    dlg.retranslate()
    assert dlg.title.text() != arabic_title
    i18n.set_language("en")
    dlg.retranslate()
    assert dlg.title.text() == "PDF Library"
    print("INSTANT SWITCH + RTL OK")
finally:
    dlg.close()
    i18n.set_language(originals[0])

print("PHASE 3 TESTS PASSED")
