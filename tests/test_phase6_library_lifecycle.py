# -*- coding: utf-8 -*-
"""Phase 6 regression: closed Library dialogs must be released.

Before the fix, three lambdas in ``LibraryDialog._build`` captured ``self``
(signal -> lambda -> dialog -> child widget -> signal), so a closed dialog and
its two combo-box popup frames stayed alive.  ``MainWindow.show_library`` also
kept the parented dialog alive because ``exec()`` does not delete it.
"""

import gc
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QListView

QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope,
                  tempfile.mkdtemp(prefix="ajouby_p6_lib_qs_"))

import pymupdf as fitz  # noqa: E402

import ajoubi.main_window as mwmod  # noqa: E402
from ajoubi import i18n, proc_tasks  # noqa: E402
from ajoubi.library import LibraryDialog  # noqa: E402
from ajoubi.qt_compat import QTimer  # noqa: E402

mwmod.QSettings = lambda *a, **k: QSettings(
    QSettings.IniFormat, QSettings.UserScope, "AjoubyP6", "LibraryLifecycle")


def main():
    app = QApplication.instance() or QApplication([])
    i18n.set_language("ar")
    settings = mwmod.QSettings()
    settings.clear()

    tmp = tempfile.mkdtemp(prefix="ajouby_p6_lib_")
    paths = []
    for name in ("life_one.pdf", "life_two.pdf"):
        path = os.path.join(tmp, name)
        doc = fitz.open()
        doc.new_page().insert_text((72, 72), "lifecycle " + name)
        doc.save(path)
        doc.close()
        paths.append(path)

    w = mwmod.MainWindow()
    w.resize(900, 600)
    w.show()
    QTest.qWait(150)
    w._refit_timer.stop()
    assert w.library.add_paths(paths) == 2
    baseline = set(app.topLevelWidgets())

    # 1) Direct dialog: view buttons still work, and after close+del there is
    # no lingering dialog or combo-box popup frame.
    dlg = LibraryDialog(w.library)
    dlg.show()
    QTest.qWait(120)
    dlg.list_btn.click()
    assert dlg.list.viewMode() == QListView.ListMode
    dlg.grid_btn.click()
    assert dlg.list.viewMode() == QListView.IconMode
    dlg.list.verticalScrollBar().setValue(10)
    QTest.qWait(30)
    dlg.close()
    QTest.qWait(30)
    del dlg
    gc.collect()
    QTest.qWait(60)
    gc.collect()
    assert not [x for x in app.topLevelWidgets()
                if isinstance(x, LibraryDialog)], "closed LibraryDialog leaked"
    assert set(app.topLevelWidgets()) == baseline, "combo popup frames leaked"

    # 2) Real MainWindow.show_library path: repeated open/close and pending_open
    # must keep working while every dialog is deleted afterwards.
    opened = []
    w.load_file = lambda p: opened.append(p)

    def arm(open_first):
        def act():
            modal = app.activeModalWidget()
            if isinstance(modal, LibraryDialog):
                if open_first:
                    assert modal.list.count() >= 1
                    modal._open_item(modal.list.item(0))
                else:
                    modal.close()
            else:
                QTimer.singleShot(20, act)
        QTimer.singleShot(20, act)

    for i in range(3):
        arm(open_first=(i == 2))
        w.show_library()
        QTest.qWait(90)
        gc.collect()
        QTest.qWait(30)
        gc.collect()
        assert not [x for x in app.topLevelWidgets()
                    if isinstance(x, LibraryDialog)], "show_library leaked dialog"
        assert len(w.findChildren(LibraryDialog)) == 0
        assert set(app.topLevelWidgets()) == baseline
    assert len(opened) == 1 and opened[0] in paths, opened

    w.close()
    QTest.qWait(150)
    assert len(__import__("multiprocessing").active_children()) == 0
    assert not proc_tasks.content_service_running()
    print("PHASE6 LIBRARY LIFECYCLE TESTS PASSED")


if __name__ == "__main__":
    try:
        main()
    finally:
        try:
            proc_tasks.shutdown_content_service()
        except Exception:
            pass
