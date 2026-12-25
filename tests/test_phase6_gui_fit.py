# -*- coding: utf-8 -*-
"""Phase 6 regression test: top-level windows/dialogs fit the available screen.

On 1280x720 Windows the default MainWindow, LibraryDialog and GuideDialog
frames extended below the taskbar, hiding the bottom controls.  The helper
clamps the frame into QScreen.availableGeometry() while preserving native
frame margins and minimum sizes.
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


def _make_app():
    from ajoubi.qt_compat import QApplication, QSettings
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope,
                      tempfile.mkdtemp(prefix="ajouby_p6_qs_"))
    return QApplication.instance() or QApplication([])


def test_helper_clamps_and_preserves_small():
    from ajoubi.qt_compat import QDialog, fit_window_to_screen
    app = _make_app()
    avail = app.primaryScreen().availableGeometry()

    dlg = QDialog()
    dlg.setMinimumSize(120, 80)
    dlg.resize(avail.width() + 300, avail.height() + 300)
    dlg.move(avail.x() + 250, avail.y() + 180)
    dlg.show()
    app.processEvents()
    fit_window_to_screen(dlg)
    app.processEvents()
    assert dlg.width() <= avail.width(), (dlg.width(), avail.width())
    assert dlg.height() <= avail.height(), (dlg.height(), avail.height())
    assert avail.contains(dlg.frameGeometry()), (
        dlg.frameGeometry(), avail)

    # A window that already fits keeps its requested size and position.
    dlg.resize(200, 150)
    dlg.move(avail.x() + 20, avail.y() + 10)
    fit_window_to_screen(dlg)
    app.processEvents()
    assert (dlg.width(), dlg.height()) == (200, 150)
    assert dlg.frameGeometry().x() >= avail.x()
    assert dlg.frameGeometry().y() >= avail.y()
    dlg.close()
    app.processEvents()
    print("FIT HELPER OK")


def test_dialogs_fit_available_geometry():
    from ajoubi import dialogs, i18n, library, ocr_dialog
    from ajoubi.qt_compat import QSettings
    app = _make_app()
    i18n.set_language("ar")
    avail = app.primaryScreen().availableGeometry()
    store = library.LibraryStore(
        QSettings(QSettings.IniFormat, QSettings.UserScope,
                  "AjoubyP6", "FitTest"))
    store.settings.clear()
    cases = [
        ("guide", dialogs.GuideDialog(), (560, 420)),
        ("library", library.LibraryDialog(store), (820, 520)),
        ("split", dialogs.SplitDialog(5), (430, 260)),
        ("forms", dialogs.FormsDialog([]), (560, 400)),
        ("ocr_manager", ocr_dialog.OCRLanguageManagerDialog(), None),
        ("ocr_pick", ocr_dialog.OCRLanguagePickDialog(["ara", "eng"]), None),
    ]
    for name, dlg, minimum in cases:
        dlg.show()
        app.processEvents()
        fg = dlg.frameGeometry()
        extra_w = fg.width() - dlg.width()
        extra_h = fg.height() - dlg.height()
        min_w = dlg.minimumWidth() + extra_w
        min_h = dlg.minimumHeight() + extra_h
        assert fg.height() <= max(avail.height(), min_h), (name, fg, avail)
        assert fg.width() <= max(avail.width(), min_w), (name, fg, avail)
        assert fg.x() >= avail.x() and fg.y() >= avail.y(), (name, fg, avail)
        if min_w <= avail.width() and min_h <= avail.height():
            assert avail.contains(fg), (name, fg, avail)
        if minimum is not None:
            assert dlg.width() >= minimum[0] and dlg.height() >= minimum[1], name
        dlg.close()
        app.processEvents()
    print("DIALOGS FIT OK")


def test_main_window_fits_available_geometry():
    from ajoubi import i18n
    from ajoubi.qt_compat import QSettings
    import ajoubi.main_window as mw
    app = _make_app()
    avail = app.primaryScreen().availableGeometry()
    original = mw.QSettings

    def isolated(*_a, **_k):
        return QSettings(QSettings.IniFormat, QSettings.UserScope,
                         "AjoubyP6", "MainFitTest")

    mw.QSettings = isolated
    try:
        settings = isolated()
        settings.clear()
        i18n.set_language("ar")
        w = mw.MainWindow()
        w.show()
        app.processEvents()
        fg = w.frameGeometry()
        extra_w = fg.width() - w.width()
        extra_h = fg.height() - w.height()
        assert fg.width() <= max(avail.width(), 820 + extra_w), (fg, avail)
        assert fg.height() <= max(avail.height(), 560 + extra_h), (fg, avail)
        assert fg.x() >= avail.x() and fg.y() >= avail.y(), (fg, avail)
        if 820 + extra_w <= avail.width() and 560 + extra_h <= avail.height():
            assert avail.contains(fg), (fg, avail)
        assert w.height() >= 560
        w.close()
        app.processEvents()
    finally:
        mw.QSettings = original
    print("MAIN WINDOW FIT OK")


if __name__ == "__main__":
    test_helper_clamps_and_preserves_small()
    test_dialogs_fit_available_geometry()
    test_main_window_fits_available_geometry()
    print("PHASE6 GUI FIT TESTS PASSED")
