# -*- coding: utf-8 -*-
"""Verify English default, Settings switching (English/Arabic + RTL), and PDF text."""
import os
import shutil
import sys
import tempfile

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from main import initial_language  # noqa: E402
from ajoubi import i18n, guide  # noqa: E402
from ajoubi.qt_compat import (  # noqa: E402
    QApplication, QSettings, Qt, QMessageBox, QDialog, QDialogButtonBox,
)

QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning = staticmethod(lambda *a, **k: None)
QMessageBox.critical = staticmethod(lambda *a, **k: None)
QMessageBox.about = staticmethod(lambda *a, **k: None)

QSettings.setDefaultFormat(QSettings.IniFormat)
settings_dir = tempfile.mkdtemp(prefix="ajouby_settings_i18n_")
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, settings_dir)

import pymupdf as fitz  # noqa: E402
import ajoubi.main_window as mwmod  # noqa: E402

_RealQSettings = mwmod.QSettings


def _isolated_qsettings(*args, **kwargs):
    if len(args) == 2:
        return _RealQSettings(QSettings.IniFormat, QSettings.UserScope,
                              args[0], args[1])
    return _RealQSettings(*args, **kwargs)


mwmod.QSettings = _isolated_qsettings

from ajoubi.dialogs import SettingsDialog  # noqa: E402
from ajoubi.main_window import MainWindow  # noqa: E402
from ajoubi.theme import apply_app_font  # noqa: E402


class FakeSettings:
    def __init__(self, values=None):
        self.values = dict(values or {})
        self.writes = {}

    def contains(self, key):
        return key in self.values

    def value(self, key, default=None):
        return self.values.get(key, default)

    def setValue(self, key, value):
        self.values[key] = value
        self.writes[key] = value


work = tempfile.mkdtemp(prefix="ajouby_settings_work_")
try:
    # ---------- 1) English default at initial language resolution ----------
    s = FakeSettings()
    assert initial_language(s, os.path.join(work, "missing")) == "en"
    assert s.writes == {}, s.writes
    assert i18n.DEFAULT_LANGUAGE == "en"
    assert i18n.get_language() == "en"

    # ---------- 2) All 19 language tables include new Settings keys ----------
    missing = i18n.missing_translations()
    assert missing == {}, missing
    for code in i18n.LANGUAGES:
        table = i18n.TRANSLATIONS[code]
        for key in ("settings", "settings_menu", "settings_language",
                    "settings_language_hint"):
            assert str(table.get(key, "")).strip(), (code, key)
    assert i18n.is_rtl("ar") and not i18n.is_rtl("en")
    assert "الإعدادات" in guide.markdown("ar")
    assert "Settings" in guide.markdown("en")
    print("TRANSLATIONS + DEFAULT EN OK:", len(i18n.TRANSLATIONS["en"]), "keys")

    app = QApplication.instance() or QApplication([])
    apply_app_font(app)
    app.setLayoutDirection(Qt.LeftToRight)
    i18n.set_language("en")

    # ---------- 3) Main window starts in English + Settings action ----------
    w = MainWindow()
    w.resize(1000, 700)
    try:
        assert i18n.get_language() == "en"
        assert app.layoutDirection() == Qt.LeftToRight
        assert w.home.title.text() == "Welcome to Ajouby PDF"
        assert w.act_settings.text() == "Settings…"
        assert w.act_settings.shortcut().toString() == "Ctrl+,"
        menu_texts = [a.text()
                      for menu_act in w.menuBar().actions()
                      if menu_act.menu() is not None
                      for a in menu_act.menu().actions()]
        assert "Settings…" in menu_texts, menu_texts
    except Exception:
        raise
    print("ENGLISH DEFAULT WINDOW OK")

    # ---------- 4) Settings dialog content in English and Arabic ----------
    dlg_en = SettingsDialog("en", w)
    assert dlg_en.windowTitle() == "Settings"
    assert dlg_en.selected_language() == "en"
    assert dlg_en.lang_combo.count() == 19
    assert dlg_en.lang_combo.findData("ar") >= 0
    buttons_en = dlg_en.findChild(QDialogButtonBox)
    assert buttons_en.button(QDialogButtonBox.Ok).text() == "OK"
    assert buttons_en.button(QDialogButtonBox.Cancel).text() == "Cancel"
    dlg_en.lang_combo.setCurrentIndex(dlg_en.lang_combo.findData("ar"))
    assert dlg_en.selected_language() == "ar"
    dlg_en.accept()
    assert dlg_en.result() == QDialog.Accepted
    dlg_en.deleteLater()

    i18n.set_language("ar")
    app.setLayoutDirection(Qt.RightToLeft)
    dlg_ar = SettingsDialog("ar", w)
    assert dlg_ar.windowTitle() == i18n.tr("settings")
    assert dlg_ar.selected_language() == "ar"
    buttons_ar = dlg_ar.findChild(QDialogButtonBox)
    assert buttons_ar.button(QDialogButtonBox.Ok).text() == i18n.tr("ok")
    assert buttons_ar.button(QDialogButtonBox.Cancel).text() == i18n.tr("cancel")
    dlg_ar.deleteLater()
    i18n.set_language("en")
    app.setLayoutDirection(Qt.LeftToRight)
    print("SETTINGS DIALOG EN/AR OK")

    # ---------- 5) Switch English → Arabic through Settings ----------
    orig_exec = mwmod.dialog_exec

    def choose(code, accepted=True):
        def fake_exec(dialog):
            dialog.lang_combo.setCurrentIndex(
                dialog.lang_combo.findData(code))
            return QDialog.Accepted if accepted else QDialog.Rejected
        return fake_exec

    try:
        mwmod.dialog_exec = choose("ar")
        w.show_settings()
        assert i18n.get_language() == "ar"
        assert app.layoutDirection() == Qt.RightToLeft
        assert w.home.title.text() == i18n.tr("home_welcome")
        assert w.act_settings.text() == i18n.tr("settings_menu")
        assert w.settings.value("language") == "ar"

        # Cancel must not change the language.
        mwmod.dialog_exec = choose("en", accepted=False)
        w.show_settings()
        assert i18n.get_language() == "ar"
        assert app.layoutDirection() == Qt.RightToLeft
        assert w.settings.value("language") == "ar"

        # Switch Arabic → English through Settings.
        mwmod.dialog_exec = choose("en")
        w.show_settings()
        assert i18n.get_language() == "en"
        assert app.layoutDirection() == Qt.LeftToRight
        assert w.home.title.text() == "Welcome to Ajouby PDF"
        assert w.act_settings.text() == "Settings…"
        assert w.settings.value("language") == "en"
    finally:
        mwmod.dialog_exec = orig_exec
        i18n.set_language("en")
        app.setLayoutDirection(Qt.LeftToRight)
    print("SETTINGS SWITCH EN <-> AR + RTL + PERSIST OK")

    # ---------- 6) English and Arabic text render inside a PDF ----------
    pdf_path = os.path.join(work, "bilingual.pdf")
    doc = fitz.open()
    page = doc.new_page(width=500, height=240)
    MainWindow._insert_text(
        None, page, fitz.Point(35, 45),
        "English settings: Ajouby PDF 1.8.1", 16)
    MainWindow._insert_text(
        None, page, fitz.Point(35, 110),
        "مرحباً بك في إعدادات البرنامج", 16)
    doc.save(pdf_path)
    doc.close()

    check = fitz.open(pdf_path)
    assert check.page_count == 1
    extracted = check[0].get_text()
    assert "English settings: Ajouby PDF 1.8.1" in extracted
    assert any(("\u0600" <= ch <= "\u06ff")
               or ("\ufb50" <= ch <= "\ufeff") for ch in extracted), repr(extracted)

    def ink_pixels(clip):
        pix = check[0].get_pixmap(dpi=120, clip=clip)
        count = 0
        samples = pix.samples
        step = pix.n
        for i in range(0, len(samples) - step + 1, step):
            if min(samples[i:i + 3]) < 240:
                count += 1
        return count

    assert ink_pixels(fitz.Rect(0, 20, 500, 75)) > 100
    assert ink_pixels(fitz.Rect(0, 80, 500, 160)) > 100
    check.close()
    print("PDF ENGLISH + ARABIC RENDERING OK")
    print("SETTINGS LANGUAGE TESTS PASSED")
finally:
    try:
        w.close()
        w.deleteLater()
    except Exception:
        pass
    shutil.rmtree(work, ignore_errors=True)
    shutil.rmtree(settings_dir, ignore_errors=True)
