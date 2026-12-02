# -*- coding: utf-8 -*-
"""اختبارات التبويبات والتراجع والوضع الليلي وإدارة الصفحات."""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ajoubi.qt_compat import (  # noqa: E402
    QApplication, QSettings, QMessageBox, Qt,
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
from ajoubi.theme import build_qss  # noqa: E402

i18n.set_language("ar")
app = QApplication([])

tmp = tempfile.mkdtemp()
first = os.path.join(tmp, "first.pdf")
second = os.path.join(tmp, "second.pdf")

d = fitz.open()
for _ in range(3):
    d.new_page(width=400, height=300)
d.save(first)
d.close()

d = fitz.open()
for _ in range(2):
    d.new_page(width=420, height=320)
d.save(second)
d.close()

from ajoubi.main_window import MainWindow  # noqa: E402

w = MainWindow()
assert w.load_file(first) is True
assert w.tab_bar.count() == 1
assert w.page_count() == 3

# فتح ملف ثانٍ في تبويب مستقل
assert w.load_file(second, new_tab=True) is True
assert w.tab_bar.count() == 2, "second document did not open in a new tab"
assert w.page_count() == 2
assert w.doc is w._tab_states[1].doc

# التبديل بين التبويبين يحفظ ويعيد الحالة
w.tab_bar.setCurrentIndex(0)
app.processEvents()
assert w.doc is w._tab_states[0].doc
assert w.page_count() == 3
w.tab_bar.setCurrentIndex(1)
app.processEvents()
assert w.page_count() == 2

# التراجع/الإعادة بعد تدوير الصفحة
w.tab_bar.setCurrentIndex(0)
app.processEvents()
before = w.doc[0].rotation
w.rotate_page(90)
assert w.doc[0].rotation == (before + 90) % 360
assert w.act_undo.isEnabled()
w.undo()
assert w.doc[0].rotation == before, "undo did not restore rotation"
assert w.act_redo.isEnabled()
w.redo()
assert w.doc[0].rotation == (before + 90) % 360, "redo did not reapply"
w.undo()

# تكرار صفحة ثم التراجع
count = w.page_count()
w.goto_page(0)
w.duplicate_page()
assert w.page_count() == count + 1
w.undo()
assert w.page_count() == count, "undo did not remove duplicated page"

# نقل صفحة ثم التراجع
w.goto_page(0)
w.move_page(1)
assert w.current_page() == 1
w.undo()
assert w.page_count() == count

# إدراج صفحة فارغة ثم التراجع
w.goto_page(0)
w.insert_blank_page()
assert w.page_count() == count + 1
w.undo()
assert w.page_count() == count

# الحفظ يحافظ على التبويب ويحدّث عنوانه
w.tab_bar.setCurrentIndex(0)
app.processEvents()
w.goto_page(0)
w.rotate_page(90)
assert w.dirty is True
assert "•" in w.tab_bar.tabText(0)
assert w.save() is True
assert w.dirty is False
assert "•" not in w.tab_bar.tabText(0)
saved_rotation = w.doc[0].rotation
w.tab_bar.setCurrentIndex(1)
app.processEvents()
w.tab_bar.setCurrentIndex(0)
app.processEvents()
assert w.doc[0].rotation == saved_rotation

# إغلاق تبويب لا يمس التبويب الآخر
w.tab_bar.setCurrentIndex(0)
app.processEvents()
w.close_tab(0)
assert w.tab_bar.count() == 1
assert w.page_count() == 2, "closing a tab must keep the other document"

# الوضع الليلي
w.set_dark_mode(True)
assert w.dark_mode is True
assert w.act_dark.isChecked()
assert "#151b23" in app.styleSheet()
assert build_qss(True) != build_qss(False)
w.set_dark_mode(False)
assert "#eef2f7" in app.styleSheet()

# الترجمة الجديدة موجودة
assert i18n.tr("tab_new") != "tab_new"
i18n.set_language("fr")
assert i18n.tr("undo") == "Annuler"
i18n.set_language("ar")

# إغلاق آخر تبويب يعيد الشاشة الرئيسية، ثم الفتح من جديد يعمل
w.close_tab(w._active_tab)
assert w.tab_bar.count() == 0
assert w.doc is None
assert w.home.isVisible() or w.home.isVisibleTo(w)
assert w.load_file(first) is True
assert w.tab_bar.count() == 1
assert w.load_file(second, new_tab=True) is True
assert w.tab_bar.count() == 2
w.tab_bar.setCurrentIndex(0)
app.processEvents()
w.close_tab(1)  # إغلاق تبويب غير نشط
assert w.tab_bar.count() == 1
assert w.page_count() == 3

# البحث العربي يتجاهل التشكيل وفروق الهمزات
from ajoubi.library import _search_key  # noqa: E402
assert _search_key("أحمد") == _search_key("احمد")
assert _search_key("مُحَمَّد") == _search_key("محمد")
assert "الفرنسيه" == _search_key("الفرنسية")

w.close()
print("TABS OK")
print("UNDO/REDO OK")
print("PAGE TOOLS OK")
print("DARK MODE OK")
print("ALL TAB/UNDO TESTS PASSED")
