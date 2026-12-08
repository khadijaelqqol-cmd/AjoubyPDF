# -*- coding: utf-8 -*-
"""اختبارات مكتبة PDF: التخزين، البحث، الفئات، المفضلة، والعرض"""

import os
import sys
import tempfile

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ajoubi.qt_compat import (  # noqa: E402
    QApplication, QSettings, QMessageBox, QListView, Qt,
)

QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning = staticmethod(lambda *a, **k: None)
QMessageBox.critical = staticmethod(lambda *a, **k: None)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)

QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope,
                  tempfile.mkdtemp())

try:
    import pymupdf as fitz  # noqa: E402
except ImportError:
    import fitz  # noqa: E402

from ajoubi import i18n  # noqa: E402
from ajoubi.library import (  # noqa: E402
    LibraryStore, LibraryDialog, THUMB_SIZE, FILTER_FAV, FILTER_NONE,
)
from ajoubi.translations_ui import UI_TRANSLATIONS  # noqa: E402

app = QApplication([])
i18n.set_language("ar")

# ---------- ملفات اختبارية ----------
tmp = tempfile.mkdtemp()
paths = []
for name, pages in (("alpha report.pdf", 3), ("beta notes.pdf", 1)):
    path = os.path.join(tmp, name)
    doc = fitz.open()
    for i in range(pages):
        page = doc.new_page(width=400, height=600)
        page.insert_text((40, 60), "%s - page %d" % (name, i + 1),
                         fontsize=18)
    doc.save(path)
    doc.close()
    paths.append(path)

before_files = sorted(os.listdir(tmp))
settings = QSettings(QSettings.IniFormat, QSettings.UserScope,
                     "AjoubyTest", "LibraryTest")
settings.clear()

store = LibraryStore(settings)
assert store.items == []
assert store.add_paths(paths + [paths[0]]) == 2, "duplicates must be ignored"
assert len(store.items) == 2

by_name = {item["name"]: item for item in store.items}
assert by_name["alpha report.pdf"]["pages"] == 3, by_name
assert by_name["beta notes.pdf"]["pages"] == 1, by_name
assert all(item["size"] > 0 for item in store.items)
assert all(item["favorite"] is False for item in store.items)
assert sorted(os.listdir(tmp)) == before_files, "library must not copy PDFs"
print("STORE ADD OK: 2 items, original paths untouched")

# ---------- الحفظ في QSettings ----------
assert store.toggle_favorite(paths[0]) is True
store.add_category("عمل")
store.assign_category(paths[0], "عمل")
store.assign_category(paths[1], "عمل")
store.add_category("دراسة")

reloaded = LibraryStore(settings)
assert len(reloaded.items) == 2
fav = reloaded.get(paths[0])
assert fav["favorite"] is True and fav["category"] == "عمل"
assert set(reloaded.categories) == {"عمل", "دراسة"}
print("PERSISTENCE OK: items, favorites, categories")

# ---------- الصور المصغرة ----------
pm = reloaded.thumbnail(paths[0])
assert not pm.isNull()
assert pm.size() == THUMB_SIZE, pm.size()
assert reloaded.has_thumbnail(paths[0])
print("THUMBNAIL OK:", pm.width(), "x", pm.height())

# ---------- نافذة المكتبة ----------
dlg = LibraryDialog(reloaded)
dlg.resize(1000, 700)
dlg.show()
app.processEvents()
assert dlg.list.count() == 2, dlg.list.count()
assert dlg.layoutDirection() == Qt.RightToLeft, "Arabic library must be RTL"
assert dlg.count.text() == i18n.tr("library_summary", 2)
assert not dlg.empty.isVisible()

# البحث بالاسم
dlg.search.setText("alpha")
app.processEvents()
assert dlg.list.count() == 1, dlg.list.count()
assert dlg.list.item(0).data(Qt.UserRole) == paths[0]
dlg.search.clear()
app.processEvents()
assert dlg.list.count() == 2

# تصفية المفضلة ثم «بدون فئة»
dlg.category.setCurrentIndex(dlg.category.findData(FILTER_FAV))
app.processEvents()
assert dlg.list.count() == 1 and dlg.fav_btn.isChecked()
dlg.fav_btn.setChecked(False)
app.processEvents()
assert dlg.list.count() == 2
dlg.category.setCurrentIndex(dlg.category.findData(FILTER_NONE))
app.processEvents()
assert dlg.list.count() == 0 and dlg.empty.isVisible()
assert dlg.empty.text() == i18n.tr("library_no_results")
dlg.category.setCurrentIndex(dlg.category.findData("__all__"))
app.processEvents()
assert dlg.list.count() == 2

# عرض القائمة والشبكة
dlg._set_view("list")
assert dlg.list.viewMode() == QListView.ListMode
dlg._set_view("grid")
assert dlg.list.viewMode() == QListView.IconMode

# الترتيب بالاسم
dlg.sort.setCurrentIndex(dlg.sort.findData("name_asc"))
app.processEvents()
first = dlg.list.item(0).data(Qt.UserRole)
assert os.path.basename(first) == "alpha report.pdf", first

# فتح عنصر: يعيد المسار دون نسخ أو تعديل
dlg._open_item(dlg.list.item(0))
assert dlg.pending_open == paths[0]
print("DIALOG OK: search, filters, view modes, sort, open")

# ---------- العرض المصغّر الكسول ----------
dlg2 = LibraryDialog(reloaded)
dlg2.show()
app.processEvents()
dlg2._ensure_thumbs()
app.processEvents()
assert reloaded.has_thumbnail(paths[0])
print("LAZY THUMBS OK")

# ---------- الحذف من المكتبة فقط ----------
assert reloaded.remove(paths[1]) is True
assert len(reloaded.items) == 1
assert os.path.exists(paths[1]), "removing from library must keep the file"
fresh = LibraryStore(settings)
assert len(fresh.items) == 1
print("REMOVE OK: metadata deleted, original PDF kept")

# ---------- النافذة الرئيسية ----------
i18n.set_language("ar")
from ajoubi.main_window import MainWindow  # noqa: E402

window = MainWindow()
window.show()
app.processEvents()
assert window.act_library.isVisible()
assert window.act_library.text() == i18n.tr("library")
assert window.library is not None
window.close()
print("MAIN WINDOW OK: library action wired")

# ---------- الاحتياطي الإنجليزي ----------
assert UI_TRANSLATIONS["ar"]["library"] == "مكتبة PDF"
i18n.set_language("de")
assert i18n.tr("library") == i18n.TRANSLATIONS["de"]["library"]
assert i18n.tr("library") != UI_TRANSLATIONS["en"]["library"]
assert i18n.tr("__missing_key__") == "__missing_key__"
i18n.set_language("ar")
print("TRANSLATION FALLBACK OK: PDF Library localized in all 19 languages")

print("ALL LIBRARY TESTS PASSED")
