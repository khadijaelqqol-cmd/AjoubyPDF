# -*- coding: utf-8 -*-
"""Phase 1 UI integration: selection overlay, zoom/rotation mapping, undo."""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ajoubi.qt_compat import (  # noqa: E402
    QApplication, QSettings, QMessageBox, QPixmap, QPainter,
)

for name in ("information", "warning", "critical"):
    setattr(QMessageBox, name, staticmethod(lambda *a, **k: None))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope,
                  tempfile.mkdtemp())

import pymupdf as fitz  # noqa: E402
from ajoubi import i18n  # noqa: E402

app = QApplication.instance() or QApplication([])

tmp = tempfile.mkdtemp(prefix="ajouby_editor_ui_")
path = os.path.join(tmp, "edit.pdf")
doc = fitz.open()
page = doc.new_page(width=420, height=520)
page.insert_text((60, 80), "Selectable text", fontsize=16)
page.add_text_annot((80, 180), "note to move")
doc.save(path)
doc.close()

from ajoubi.main_window import MainWindow  # noqa: E402

w = MainWindow()
w.load_file(path, new_tab=False)
assert w.doc is not None
assert w.tool_mode == "select"

# selection by rectangle
w.edit_select_rect(0, fitz.Rect(0, 0, 420, 520))
assert len(w.edit_selection) >= 2
# selection by click on the text line
w.set_tool("select")
text_el = next(e for e in w._edit_model(0).elements if e.kind == "text")
w.edit_select_at(0, text_el.rect().top_left + (1, 1))
assert len(w.edit_selection) >= 1
print("UI SELECTION OK:", len(w.edit_selection), "elements")

# display<->page mapping with zoom and rotation
w.set_zoom(2.0)
p = fitz.Point(75, 95)
disp = w.page_rect_to_display(0, fitz.Rect(p.x, p.y, p.x, p.y))
back = w.display_to_page_point(0, fitz.Point(disp.x(), disp.y()))
assert abs(back.x - p.x) < 0.01 and abs(back.y - p.y) < 0.01, back
w.doc[0].set_rotation(90)
w._reset_edit_state()
w.set_zoom(1.5)
disp2 = w.page_rect_to_display(0, fitz.Rect(p.x, p.y, p.x, p.y))
back2 = w.display_to_page_point(0, fitz.Point(disp2.x(), disp2.y()))
assert abs(back2.x - p.x) < 0.01 and abs(back2.y - p.y) < 0.01, back2
w.doc[0].set_rotation(0)
w._reset_edit_state()
print("UI ZOOM/ROTATION MAPPING OK")

# selection overlay paints without errors
pm = QPixmap(420, 520)
pm.fill()
painter = QPainter(pm)
w.edit_select_rect(0, fitz.Rect(0, 0, 420, 520))
w.paint_edit_selection(painter, 0, (5, 4))
painter.end()
print("UI OVERLAY PAINT OK")

# move a selected annotation and undo it through the document history
w.set_zoom(1.0)
annot = next(e for e in w._edit_model(0).elements if e.kind == "annotation")
w.edit_selection.clear()
w.edit_selection.add(annot)
old = annot.rect()
before_pages = w.page_count()
w.edit_move_selection(0, 25, 20)
page = w.doc[0]
live = next(a for a in page.annots())
assert abs(live.rect.x0 - (old.x0 + 25)) < 0.6, (old, live.rect)
assert w.page_count() == before_pages
assert w._tab_states[w._active_tab].undo
w.undo()
page = w.doc[0]
live = next(a for a in page.annots())
assert abs(live.rect.x0 - old.x0) < 0.6, (old, live.rect)
assert next(e for e in w._edit_model(0).elements
            if e.kind == "text").text.strip()
print("UI MOVE + DOCUMENT UNDO OK")

# switching tools clears the overlay and keeps the document valid
w.set_tool("pointer")
assert len(w.edit_selection) == 0
assert i18n.tr("tool_select")
w.close()
print("PHASE 1 UI TESTS PASSED")
