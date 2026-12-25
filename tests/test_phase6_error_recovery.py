# -*- coding: utf-8 -*-
"""Phase 6 regression: unexpected background-worker death must be reported.

Before the fix, ``finish()`` closed the progress dialog before checking
``cancel.is_set()``; ``QProgressDialog.close()`` emits ``canceled`` which set
the cancel event and silently suppressed the error message.
"""

import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope,
                  tempfile.mkdtemp(prefix="ajouby_p6_err_qs_"))

import pymupdf as fitz  # noqa: E402

import ajoubi.main_window as mwmod  # noqa: E402
from ajoubi import i18n, proc_tasks  # noqa: E402

mwmod.QSettings = lambda *a, **k: QSettings(
    QSettings.IniFormat, QSettings.UserScope, "AjoubyP6", "ErrorRecovery")


def sleep_worker(conn, cancel, seconds):
    time.sleep(seconds)
    try:
        conn.send((True, None))
    finally:
        conn.close()


def wait_until(cond, timeout=10.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        QTest.qWait(50)
    return bool(cond())


def main():
    app = QApplication.instance() or QApplication([])
    i18n.set_language("ar")
    errors = []
    orig_critical = QMessageBox.critical
    QMessageBox.critical = staticmethod(
        lambda *a, **k: (errors.append(a[1:]), QMessageBox.Ok)[1])
    try:
        tmp = tempfile.mkdtemp(prefix="ajouby_p6_err_")
        pdf = os.path.join(tmp, "doc.pdf")
        d = fitz.open()
        d.new_page().insert_text((72, 72), "error recovery")
        d.save(pdf)
        d.close()

        w = mwmod.MainWindow()
        w.resize(900, 600)
        w.show()
        QTest.qWait(150)
        assert w.load_file(pdf) is True
        QTest.qWait(250)
        w._refit_timer.stop()

        called = []
        w._run_task("test", sleep_worker, (30.0,), lambda r: called.append(r))
        assert wait_until(lambda: w._task_proc is not None and w._task_proc.is_alive())
        proc = w._task_proc
        proc.terminate()
        proc.join(3)
        assert not proc.is_alive()
        assert wait_until(lambda: w._task_proc is None, 8)
        QTest.qWait(100)

        assert len(errors) >= 1, "unexpected worker death was not reported"
        assert w._task_proc is None and w._task_dialog is None
        assert not called
        assert w.isVisible()
        w.close()
        QTest.qWait(150)
        assert len(__import__("multiprocessing").active_children()) == 0
        print("PHASE6 ERROR RECOVERY TESTS PASSED")
    finally:
        QMessageBox.critical = orig_critical
        try:
            proc_tasks.shutdown_content_service()
        except Exception:
            pass


if __name__ == "__main__":
    main()
