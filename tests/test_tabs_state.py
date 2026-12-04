# -*- coding: utf-8 -*-
"""اختبارات حالة التبويبات، ميزانية Undo/Redo، دورة حفظ المستند، والصفحات."""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from ajoubi.qt_compat import (  # noqa: E402
    QApplication, QSettings, QMessageBox, QFileDialog, QInputDialog,
)

QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning = staticmethod(lambda *a, **k: None)
QMessageBox.critical = staticmethod(lambda *a, **k: None)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Discard)

QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope,
                  tempfile.mkdtemp())

import pymupdf as fitz  # noqa: E402
from ajoubi import i18n  # noqa: E402

i18n.set_language("ar")
app = QApplication([])
tmp = tempfile.mkdtemp()


def make_pdf(name, pages, text="page"):
    path = os.path.join(tmp, name)
    doc = fitz.open()
    for i in range(pages):
        page = doc.new_page(width=400, height=300)
        page.insert_text((30, 40), "%s %d" % (text, i + 1), fontsize=12)
    doc.save(path)
    doc.close()
    return path


first = make_pdf("first.pdf", 6, "alpha")
second = make_pdf("second.pdf", 4, "beta")
source = make_pdf("source.pdf", 2, "inserted")
big = make_pdf("big.pdf", 300, "large")

from ajoubi.main_window import MainWindow, UNDO_LIMIT  # noqa: E402

w = MainWindow()
assert w.load_file(first) is True
assert w.load_file(second, new_tab=True) is True

# --- نص البحث ونتائجه والصفحة الحالية لكل تبويب ---
w.tab_bar.setCurrentIndex(0)
app.processEvents()
w.find_edit.setText("alpha")
w.do_search()
assert w.search_hits, "search did not find text in tab 0"
w.goto_page(3)
assert w.current_page() == 3
w.tab_bar.setCurrentIndex(1)
app.processEvents()
w.find_edit.setText("beta")
w.do_search()
assert w.search_hits, "search did not find text in tab 1"
w.goto_page(2)
assert w.current_page() == 2
w.tab_bar.setCurrentIndex(0)
app.processEvents()
assert w.find_edit.text() == "alpha", "search text was not restored"
assert w.search_hits, "search results were not restored"
assert set(w.search_hits) <= set(range(6))
assert w.current_page() == 3, "current page was not restored"
assert w.doc is w._tab_states[0].doc
w.tab_bar.setCurrentIndex(1)
app.processEvents()
assert w.find_edit.text() == "beta"
assert set(w.search_hits) <= set(range(4))
assert w.current_page() == 2
assert w.doc is w._tab_states[1].doc

# --- حفظ وإغلاق وإعادة فتح مع بقاء التدوير ---
w.tab_bar.setCurrentIndex(1)
app.processEvents()
w.goto_page(0)
before = w.doc[0].rotation
w.rotate_page(90)
assert w.save() is True
assert w.dirty is False
assert w.close_tab(1) is True
assert w.tab_bar.count() == 1
w.tab_bar.setCurrentIndex(0)
app.processEvents()
assert w.load_file(second, new_tab=True) is True
assert w.doc[0].rotation == (before + 90) % 360, "saved rotation was lost"
w.close_tab(1)

# --- حذف/إدراج/استخراج الصفحات مع التراجع ---
w.tab_bar.setCurrentIndex(0)
app.processEvents()
w.goto_page(0)
count = w.page_count()
w.delete_page()
assert w.page_count() == count - 1
w.undo()
assert w.page_count() == count, "undo did not restore deleted page"

orig_open = QFileDialog.getOpenFileName
orig_item = QInputDialog.getItem
try:
    QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (source, ""))
    QInputDialog.getItem = staticmethod(
        lambda *a, **k: (i18n.tr("at_end"), True))
    w.insert_pages()
    assert w.page_count() == count + 2, "insert pages failed"
    w.undo()
    assert w.page_count() == count, "undo did not remove inserted pages"
finally:
    QFileDialog.getOpenFileName = orig_open
    QInputDialog.getItem = orig_item

out_pdf = os.path.join(tmp, "extracted.pdf")
w._out_save_path = lambda suggest="": out_pdf
w.goto_page(1)
w.extract_current_page()
assert os.path.exists(out_pdf)
with fitz.open(out_pdf) as extracted:
    assert extracted.page_count == 1
    assert "alpha 2" in extracted[0].get_text()

# --- تعليق قابل للتراجع ---
orig_multiline = QInputDialog.getMultiLineText
try:
    QInputDialog.getMultiLineText = staticmethod(
        lambda *a, **k: ("note", True))
    w.set_tool("note")
    before_annots = len(list(w.doc[1].annots() or []))
    w.on_page_click(1, fitz.Point(40, 60))
    after_annots = len(list(w.doc[1].annots() or []))
    assert after_annots == before_annots + 1, "annotation was not added"
    w.undo()
    restored = len(list(w.doc[1].annots() or []))
    assert restored == before_annots, "undo did not remove annotation"
    w.set_tool("pointer")
finally:
    QInputDialog.getMultiLineText = orig_multiline

# --- ميزانية موحدة للتراجع والإعادة على مستند كبير ---
assert w.load_file(big, new_tab=True) is True
w.undo_max_bytes = 250_000
st = w._tab_states[w._active_tab]
for i in range(30):
    w.goto_page(i)
    w.rotate_page(90)
    assert (st.undo_bytes + st.redo_bytes) <= w.undo_max_bytes, (
        "undo/redo budget exceeded: %d" % (st.undo_bytes + st.redo_bytes))
    assert len(st.undo) <= UNDO_LIMIT
assert st.undo, "history should retain at least the newest snapshots"
for _ in range(12):
    w.undo()
    assert (st.undo_bytes + st.redo_bytes) <= w.undo_max_bytes, (
        "budget exceeded after undo")
    assert w.doc is not None and not w.doc.is_closed
for _ in range(12):
    w.redo()
    assert (st.undo_bytes + st.redo_bytes) <= w.undo_max_bytes, (
        "budget exceeded after redo")
    assert w.doc is not None and not w.doc.is_closed
assert len(st.redo) <= UNDO_LIMIT

w.close()
print("TAB STATE + SEARCH RESTORE OK")
print("SAVE/REOPEN OK")
print("PAGE EXTRACT/INSERT/DELETE + ANNOTATION UNDO OK")
print("UNDO/REDO MEMORY BUDGET OK (large PDF)")
print("ALL TAB STATE TESTS PASSED")
