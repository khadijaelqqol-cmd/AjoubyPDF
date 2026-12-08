# -*- coding: utf-8 -*-
"""مكتبة PDF — فهرس محلي لملفات المستخدم دون نسخها.

تحفظ المكتبة المسار الأصلي لكل ملف فقط، مع الاسم وعدد الصفحات والحجم
وتاريخ الإضافة والفئة والمفضلة. تُخزَّن البيانات في ``QSettings`` نفسه
المستخدم لبقية إعدادات البرنامج، وتُولَّد الصور المصغّرة في الذاكرة عند
العرض (لا تُنشأ ملفات إضافية ولا تُنسخ ملفات PDF).
"""

import datetime
import json
import os
import unicodedata
from functools import lru_cache

from .fitz_lazy import fitz

from .qt_compat import (
    Qt, QSize, QRectF, QTimer, QFileDialog, QMessageBox, QInputDialog,
    QDialog, QLabel, QLineEdit, QComboBox, QToolButton, QPushButton,
    QListWidget, QListWidgetItem, QListView, QAbstractItemView,
    QVBoxLayout, QHBoxLayout, QDialogButtonBox, QMenu,
    QPixmap, QPainter, QColor, QPen, QImage, QIcon, QCheckBox,
    QThread, Signal,
)
from . import i18n, proc_tasks
from .theme import icon as theme_icon

ITEMS_KEY = "library_items"
CATEGORIES_KEY = "library_categories"
VIEW_KEY = "library_view"
SORT_KEY = "library_sort"
CONTENT_KEY = "library_content_search"
CONTENT_MAX_CHARS = 2_000_000
LAST_DIR_KEY = "last_dir"

THUMB_SIZE = QSize(132, 160)
GRID_ITEM_SIZE = QSize(178, 242)
LIST_ITEM_HEIGHT = 62
MAX_THUMBS = 240

FILTER_ALL = "__all__"
FILTER_FAV = "__fav__"
FILTER_NONE = "__none__"

SORT_CHOICES = (
    ("date_desc", "library_sort_date_desc"),
    ("date_asc", "library_sort_date_asc"),
    ("name_asc", "library_sort_name_asc"),
    ("name_desc", "library_sort_name_desc"),
)

FAV_COLOR = QColor("#e0a12a")


def _norm(path):
    """مفتاح موحّد لمقارنة المسارات على ويندوز (حالة الأحرف والفواصل)"""
    return os.path.normcase(os.path.abspath(str(path)))


def _format_size(num):
    try:
        num = int(num)
    except (TypeError, ValueError):
        return "—"
    if num <= 0:
        return "—"
    size = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            if unit == "B":
                return "%d %s" % (int(size), unit)
            return "%.1f %s" % (size, unit)
        size /= 1024.0
    return "—"


def _short(text, limit=42):
    text = str(text)
    if len(text) <= limit:
        return text
    return text[:max(1, limit - 1)].rstrip() + "…"


_AR_SEARCH_MAP = str.maketrans({
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
    "ى": "ي", "ئ": "ي", "ؤ": "و", "ة": "ه",
})


@lru_cache(maxsize=8192)
def _search_key(text):
    """توحيد النص للبحث: يتجاهل التشكيل والتطويل وفروق الهمزات.

    النتائج مُخبّأة لأن نفس النص (اسم/مسار/فئة) يُطبَّع مع كل ضغطة مفتاح.
    """
    text = unicodedata.normalize("NFKD", str(text or "").casefold())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = "".join(ch for ch in text if not ("\u064b" <= ch <= "\u065f"))
    text = text.replace("\u0640", "").translate(_AR_SEARCH_MAP)
    return " ".join(text.split())


class LibraryStore:
    """تخزين بيانات المكتبة فوق QSettings (بدون قواعد بيانات إضافية)"""

    def __init__(self, settings):
        self.settings = settings
        self.thumbs = {}
        self.items = self._load_items()
        self.categories = self._load_categories()
        self._sync_categories()

    # ------------------------------------------------------------------
    # تحميل وحفظ
    # ------------------------------------------------------------------
    def _load_items(self):
        raw = self.settings.value(ITEMS_KEY, "")
        if not raw:
            return []
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            return []
        if not isinstance(data, list):
            return []
        items = []
        seen = set()
        for row in data:
            if not isinstance(row, dict):
                continue
            path = str(row.get("path") or "")
            if not path or _norm(path) in seen:
                continue
            seen.add(_norm(path))
            try:
                pages = int(row.get("pages") or 0)
            except (TypeError, ValueError):
                pages = 0
            try:
                size = int(row.get("size") or 0)
            except (TypeError, ValueError):
                size = 0
            items.append({
                "path": path,
                "name": str(row.get("name") or os.path.basename(path)),
                "pages": max(0, pages),
                "size": max(0, size),
                "added": str(row.get("added") or ""),
                "category": str(row.get("category") or ""),
                "favorite": bool(row.get("favorite")),
            })
        return items

    def _load_categories(self):
        raw = self.settings.value(CATEGORIES_KEY, [])
        if isinstance(raw, str):
            raw = [raw]
        if not raw:
            raw = []
        out = []
        seen = set()
        for name in raw:
            name = " ".join(str(name).split())[:40]
            if not name or name.casefold() in seen:
                continue
            seen.add(name.casefold())
            out.append(name)
        return out

    def save(self):
        self.settings.setValue(
            ITEMS_KEY, json.dumps(self.items, ensure_ascii=False))
        self.settings.setValue(CATEGORIES_KEY, list(self.categories))

    def _sync_categories(self):
        """يضمن ظهور كل فئة مستخدمة في القائمة حتى لو حُذفت إعداداتها"""
        changed = False
        known = {c.casefold() for c in self.categories}
        for item in self.items:
            name = item.get("category") or ""
            if name and name.casefold() not in known:
                self.categories.append(name)
                known.add(name.casefold())
                changed = True
        if changed:
            self.save()

    # ------------------------------------------------------------------
    # عمليات على العناصر
    # ------------------------------------------------------------------
    def get(self, path):
        key = _norm(path)
        for item in self.items:
            if _norm(item["path"]) == key:
                return item
        return None

    def _inspect(self, path):
        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0
        pages = 0
        try:
            doc = fitz.open(path)
            try:
                pages = int(doc.page_count)
            finally:
                doc.close()
        except Exception:
            pages = 0
        return pages, size

    def add_paths(self, paths):
        """يضيف مسارات PDF جديدة فقط، ويعيد عدد ما أُضيف فعلاً"""
        added = 0
        for raw in paths:
            path = os.path.abspath(str(raw))
            if not path.lower().endswith(".pdf") or self.get(path):
                continue
            pages, size = self._inspect(path)
            self.items.append({
                "path": path,
                "name": os.path.basename(path),
                "pages": pages,
                "size": size,
                "added": datetime.datetime.now().isoformat(timespec="seconds"),
                "category": "",
                "favorite": False,
            })
            added += 1
        if added:
            self.save()
        return added

    def remove(self, path):
        """يحذف السجل من المكتبة فقط — لا يمسّ ملف PDF الأصلي"""
        key = _norm(path)
        before = len(self.items)
        self.items = [it for it in self.items
                      if _norm(it["path"]) != key]
        if len(self.items) != before:
            self.save()
            return True
        return False

    def toggle_favorite(self, path):
        item = self.get(path)
        if not item:
            return False
        item["favorite"] = not bool(item.get("favorite"))
        self.save()
        return item["favorite"]

    def assign_category(self, path, category):
        item = self.get(path)
        if not item:
            return False
        item["category"] = str(category or "")
        self.save()
        return True

    def add_category(self, name):
        name = " ".join(str(name or "").split())[:40]
        if not name:
            return ""
        for existing in self.categories:
            if existing.casefold() == name.casefold():
                return existing
        self.categories.append(name)
        self.save()
        return name

    # ------------------------------------------------------------------
    # الصور المصغرة (في الذاكرة فقط)
    # ------------------------------------------------------------------
    def has_thumbnail(self, path):
        pm = self.thumbs.get(_norm(path))
        return pm is not None and not pm.isNull()

    def thumbnail(self, path):
        key = _norm(path)
        pm = self.thumbs.get(key)
        if pm is not None:
            return pm
        pm = self._render_thumbnail(path)
        if len(self.thumbs) >= MAX_THUMBS:
            self.thumbs.pop(next(iter(self.thumbs)), None)
        self.thumbs[key] = pm
        return pm

    def _render_thumbnail(self, path):
        width, height = THUMB_SIZE.width(), THUMB_SIZE.height()
        canvas = QPixmap(THUMB_SIZE)
        canvas.fill(Qt.transparent)
        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.setPen(QPen(QColor("#dfe6ee"), 1))
        painter.setBrush(QColor("#ffffff"))
        painter.drawRoundedRect(QRectF(0.5, 0.5, width - 1, height - 1), 7, 7)

        cover = self._cover(path, width - 12, height - 12)
        if cover is not None and not cover.isNull():
            x = (width - cover.width()) / 2.0
            y = (height - cover.height()) / 2.0
            painter.drawPixmap(int(x), int(y), cover)
        else:
            icon = theme_icon("page", 64, QColor("#a7b4c3"))
            pm = icon.pixmap(64, 64)
            painter.drawPixmap(int((width - pm.width()) / 2.0),
                               int((height - pm.height()) / 2.0), pm)
        painter.end()
        return canvas

    def _cover(self, path, max_w, max_h):
        if not os.path.exists(path):
            return None
        doc = None
        try:
            doc = fitz.open(path)
            if doc.needs_pass or doc.page_count < 1:
                return None
            page = doc[0]
            rect = page.rect
            if rect.width <= 0 or rect.height <= 0:
                return None
            zoom = float(max_w) / rect.width
            if rect.height * zoom > max_h:
                zoom = float(max_h) / rect.height
            if zoom <= 0:
                return None
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom),
                                  alpha=False)
            # نبقي مرجعاً حياً للـ samples حتى ينتهي copy
            samples = pix.samples
            fmt = (QImage.Format_RGBA8888 if pix.alpha
                   else QImage.Format_RGB888)
            img = QImage(samples, pix.width, pix.height, pix.stride, fmt)
            pm = QPixmap.fromImage(img.copy())
            del pix
            return pm
        except Exception:
            return None
        finally:
            if doc is not None:
                try:
                    doc.close()
                except Exception:
                    pass


class _ContentSearchWorker(QThread):
    """بحث نصي داخل ملفات PDF في خيط منفصل حتى لا تتجمد الواجهة."""

    found = Signal(str, list)

    def __init__(self, items, query, parent=None):
        super().__init__(parent)
        self.items = list(items)
        self.query = query
        self._proc = None
        self._conn = None
        self._cancel = None

    def run(self):
        # PyMuPDF يعمل في عملية منفصلة فقط؛ هذا الخيط ينتظر النتيجة.
        try:
            self._proc, self._conn, self._cancel = proc_tasks.start_process(
                proc_tasks.content_search_worker, (self.items, self.query))
            while True:
                if self.isInterruptionRequested():
                    self._cancel.set()
                    break
                if self._conn.poll(0.1):
                    ok, payload = self._conn.recv()
                    if ok and not self.isInterruptionRequested():
                        self.found.emit(self.query, payload)
                    break
                if not self._proc.is_alive():
                    break
        except Exception:
            pass
        finally:
            if self._proc is not None:
                if self._proc.is_alive():
                    self._cancel.set()
                    self._proc.join(1)
                if self._proc.is_alive():
                    self._proc.terminate()
                    self._proc.join(1)
            if self._conn is not None:
                try:
                    self._conn.close()
                except Exception:
                    pass


class LibraryDialog(QDialog):
    """نافذة المكتبة: بحث، فئات، مفضلة، شبكة/قائمة، وفتح الملف في القارئ"""

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.pending_open = None
        self._menu = None

        view = str(store.settings.value(VIEW_KEY, "grid") or "grid")
        self._view = view if view in ("grid", "list") else "grid"
        sort = str(store.settings.value(SORT_KEY, "date_desc") or "date_desc")
        self._sort = sort if sort in [c[0] for c in SORT_CHOICES] else "date_desc"
        self._content_matches = set()
        self._content_query = ""
        self._content_worker = None
        self._content_pending = False
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.timeout.connect(self._start_content_search)

        self.setObjectName("libraryDialog")
        self.setWindowTitle(i18n.tr("library"))
        self.setLayoutDirection(
            Qt.RightToLeft if i18n.is_rtl() else Qt.LeftToRight)
        self.resize(1000, 700)
        self.setMinimumSize(820, 520)

        self._build()
        self._reload_categories()
        self._update_texts()
        self._apply_view()

    # ------------------------------------------------------------------
    # البناء
    # ------------------------------------------------------------------
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(10)
        self.title = QLabel(self)
        self.title.setObjectName("libraryTitle")
        self.count = QLabel(self)
        self.count.setObjectName("libraryCount")
        head.addWidget(self.title)
        head.addWidget(self.count)
        head.addStretch(1)
        root.addLayout(head)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.add_btn = QPushButton(self)
        self.add_btn.setIcon(theme_icon("open", 18, QColor("#ffffff")))
        bar.addWidget(self.add_btn)

        self.search = QLineEdit(self)
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(170)
        self.search.setMaximumWidth(340)
        bar.addWidget(self.search, 1)

        self.content_btn = QCheckBox(self)
        self.content_btn.setChecked(
            str(self.store.settings.value(CONTENT_KEY, False)).lower()
            in ("true", "1", "yes", "on"))
        bar.addWidget(self.content_btn)

        self.category = QComboBox(self)
        self.category.setMinimumWidth(140)
        bar.addWidget(self.category)

        self.fav_btn = QToolButton(self)
        self.fav_btn.setObjectName("libTool")
        self.fav_btn.setCheckable(True)
        self.fav_btn.setIcon(theme_icon("star", 18, FAV_COLOR))
        bar.addWidget(self.fav_btn)

        self.sort = QComboBox(self)
        self.sort.setMinimumWidth(150)
        for value, key in SORT_CHOICES:
            self.sort.addItem(i18n.tr(key), value)
        index = self.sort.findData(self._sort)
        if index >= 0:
            self.sort.setCurrentIndex(index)
        bar.addWidget(self.sort)

        self.grid_btn = QToolButton(self)
        self.grid_btn.setObjectName("libTool")
        self.grid_btn.setCheckable(True)
        self.grid_btn.setAutoExclusive(True)
        self.grid_btn.setIcon(theme_icon("grid", 18))
        bar.addWidget(self.grid_btn)

        self.list_btn = QToolButton(self)
        self.list_btn.setObjectName("libTool")
        self.list_btn.setCheckable(True)
        self.list_btn.setAutoExclusive(True)
        self.list_btn.setIcon(theme_icon("list", 18))
        bar.addWidget(self.list_btn)

        root.addLayout(bar)

        self.list = QListWidget(self)
        self.list.setObjectName("libraryList")
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.setUniformItemSizes(False)
        self.list.setMovement(QListView.Static)
        self.list.setResizeMode(QListView.Adjust)
        self.list.setWordWrap(True)
        self.list.setSpacing(6)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        root.addWidget(self.list, 1)

        self.empty = QLabel(self)
        self.empty.setObjectName("libraryEmpty")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setWordWrap(True)
        self.empty.hide()
        root.addWidget(self.empty, 1)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.note = QLabel(self)
        self.note.setObjectName("libraryNote")
        self.note.setWordWrap(True)
        self.status = QLabel(self)
        self.status.setObjectName("libraryStatus")
        foot.addWidget(self.note, 1)
        foot.addWidget(self.status, 0)
        root.addLayout(foot)

        self.buttons = QDialogButtonBox(QDialogButtonBox.Close, parent=self)
        self.buttons.rejected.connect(self.reject)
        root.addWidget(self.buttons)

        self.add_btn.clicked.connect(self._add_files)
        self.search.textChanged.connect(self._on_query_changed)
        self.content_btn.toggled.connect(self._on_content_toggled)
        self.category.currentIndexChanged.connect(self._on_category_changed)
        self.fav_btn.toggled.connect(self._on_fav_toggled)
        self.sort.currentIndexChanged.connect(self._on_sort_changed)
        self.grid_btn.clicked.connect(lambda: self._set_view("grid"))
        self.list_btn.clicked.connect(lambda: self._set_view("list"))
        self.list.itemDoubleClicked.connect(self._open_item)
        self.list.itemActivated.connect(self._open_item)
        self.list.customContextMenuRequested.connect(self._context_menu)
        self.list.verticalScrollBar().valueChanged.connect(
            lambda *a: self._ensure_thumbs())

    def _update_texts(self):
        self.setWindowTitle(i18n.tr("library"))
        self.setLayoutDirection(
            Qt.RightToLeft if i18n.is_rtl() else Qt.LeftToRight)
        self.title.setText(i18n.tr("library"))
        sort_keys = dict(SORT_CHOICES)
        for i in range(self.sort.count()):
            key = sort_keys.get(self.sort.itemData(i))
            if key:
                self.sort.setItemText(i, i18n.tr(key))
        self._reload_categories()
        # Size each menu to its widest translated label so long French/Russian
        # text is not elided ("Toutes les catég…", "Plus récents d'ab…").
        for combo, minimum in ((self.category, 150), (self.sort, 170)):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
            self._fit_combo(combo, minimum)
        self.add_btn.setText(i18n.tr("library_add"))
        self.search.setPlaceholderText(i18n.tr("library_search"))
        self.search.setToolTip(i18n.tr("library_search"))
        self.content_btn.setText(i18n.tr("library_content"))
        self.content_btn.setToolTip(i18n.tr("library_content_hint"))
        self.fav_btn.setToolTip(i18n.tr("library_favorites"))
        self.sort.setToolTip(i18n.tr("library_sort"))
        self.grid_btn.setToolTip(i18n.tr("library_grid"))
        self.list_btn.setToolTip(i18n.tr("library_list"))
        self.note.setText(i18n.tr("library_note"))
        close_btn = self.buttons.button(QDialogButtonBox.Close)
        if close_btn is not None:
            close_btn.setText(i18n.tr("close"))
        self.grid_btn.setChecked(self._view == "grid")
        self.list_btn.setChecked(self._view != "grid")
        if hasattr(self, "count") and hasattr(self, "empty"):
            self._refresh()

    @staticmethod
    def _fit_combo(combo, minimum):
        """Set a combo's minimum width from its widest item text."""
        metrics = combo.fontMetrics()
        advance = getattr(metrics, "horizontalAdvance", None) or metrics.width
        widest = 0
        for i in range(combo.count()):
            try:
                widest = max(widest, advance(combo.itemText(i)))
            except Exception:
                pass
        # leave room for the drop-down arrow and frame padding
        combo.setMinimumWidth(max(minimum, widest + 42))
        combo.updateGeometry()

    def retranslate(self):
        """Public hook for instant language switching."""
        self._update_texts()

    # ------------------------------------------------------------------
    # الفئات والعرض
    # ------------------------------------------------------------------
    def _reload_categories(self):
        current = self.category.currentData()
        self.category.blockSignals(True)
        self.category.clear()
        self.category.addItem(i18n.tr("library_all"), FILTER_ALL)
        self.category.addItem("★ " + i18n.tr("library_favorites"), FILTER_FAV)
        self.category.addItem(i18n.tr("library_uncategorized"), FILTER_NONE)
        for name in self.store.categories:
            self.category.addItem(name, name)
        index = self.category.findData(current) if current is not None else 0
        self.category.setCurrentIndex(max(0, index))
        self.category.blockSignals(False)

    def _on_category_changed(self, *_args):
        self.fav_btn.blockSignals(True)
        self.fav_btn.setChecked(self.category.currentData() == FILTER_FAV)
        self.fav_btn.blockSignals(False)
        self._refresh()

    def _on_fav_toggled(self, checked):
        target = FILTER_FAV if checked else FILTER_ALL
        index = self.category.findData(target)
        if index >= 0:
            self.category.blockSignals(True)
            self.category.setCurrentIndex(index)
            self.category.blockSignals(False)
        self._refresh()

    def _on_sort_changed(self, *_args):
        value = self.sort.currentData()
        if value in [c[0] for c in SORT_CHOICES]:
            self._sort = value
            self.store.settings.setValue(SORT_KEY, value)
        self._refresh()

    def _apply_view(self):
        grid = self._view == "grid"
        self.list.setViewMode(QListView.IconMode if grid else QListView.ListMode)
        self.list.setGridSize(GRID_ITEM_SIZE if grid else QSize())
        self.list.setIconSize(THUMB_SIZE if grid else QSize(44, 52))
        self.list.setSpacing(8 if grid else 3)
        self.grid_btn.setChecked(grid)
        self.list_btn.setChecked(not grid)
        self._refresh()

    def _set_view(self, view):
        if view not in ("grid", "list"):
            return
        if view != self._view:
            self._view = view
            self.store.settings.setValue(VIEW_KEY, view)
        self._apply_view()

    # ------------------------------------------------------------------
    # البحث النصي داخل الملفات (في خيط منفصل)
    # ------------------------------------------------------------------
    def _on_query_changed(self, *_args):
        self._refresh()
        self._schedule_content_search()

    def _on_content_toggled(self, checked):
        self.store.settings.setValue(CONTENT_KEY, bool(checked))
        if not checked:
            self._cancel_content_search()
            self._content_matches = set()
            self._content_query = ""
        self._refresh()
        self._schedule_content_search()

    def _schedule_content_search(self):
        query = _search_key(self.search.text())
        if not self.content_btn.isChecked() or not query.split():
            self._cancel_content_search()
            return
        self._search_timer.start(450)

    def _start_content_search(self):
        query = _search_key(self.search.text())
        if not self.content_btn.isChecked() or not query.split():
            return
        if query == self._content_query and not self._content_pending:
            self.status.clear()
            return
        if self._content_worker is not None and self._content_worker.isRunning():
            self._content_pending = True
            self._content_worker.requestInterruption()
            return
        self._content_pending = False
        self._content_worker = _ContentSearchWorker(
            self.store.items, query, self)
        self._content_worker.found.connect(self._apply_content_results)
        self._content_worker.finished.connect(self._content_finished)
        self.status.setText(i18n.tr("library_searching_content"))
        self._content_worker.start()

    def _apply_content_results(self, query, paths):
        if query != _search_key(self.search.text()):
            return
        self._content_query = query
        self._content_matches = set(paths)
        self._refresh()

    def _content_finished(self):
        if self.sender() is not self._content_worker:
            return
        self._content_worker = None
        self.status.clear()
        if self._content_pending and self.content_btn.isChecked():
            self._content_pending = False
            self._schedule_content_search()

    def _cancel_content_search(self):
        self._search_timer.stop()
        if self._content_worker is not None and self._content_worker.isRunning():
            self._content_worker.requestInterruption()

    # ------------------------------------------------------------------
    # القائمة
    # ------------------------------------------------------------------
    def _filtered_items(self):
        query = _search_key(self.search.text())
        tokens = query.split()
        content_ready = (self.content_btn.isChecked() and
                         self._content_query == query and bool(tokens))
        flt = self.category.currentData() or FILTER_ALL
        rows = []
        for item in self.store.items:
            category = item.get("category") or ""
            if flt == FILTER_FAV and not item.get("favorite"):
                continue
            if flt == FILTER_NONE and category:
                continue
            if flt not in (FILTER_ALL, FILTER_FAV, FILTER_NONE) and \
                    category != flt:
                continue
            if tokens:
                haystack = _search_key(" ".join((
                    item["name"], os.path.basename(item["path"]),
                    category, os.path.dirname(item["path"]),
                )))
                metadata_ok = all(token in haystack for token in tokens)
                content_ok = (content_ready and
                              item["path"] in self._content_matches)
                if not (metadata_ok or content_ok):
                    continue
            rows.append(item)

        if self._sort.startswith("name"):
            rows.sort(
                key=lambda it: (os.path.splitext(it["name"])[0].casefold(),
                                it["name"].casefold()),
                reverse=self._sort == "name_desc")
        else:
            rows.sort(
                key=lambda it: (it.get("added") or "",
                                it["name"].casefold()),
                reverse=self._sort == "date_desc")
        return rows

    def _refresh(self):
        current = self.list.currentItem()
        selected = current.data(Qt.UserRole) if current is not None else None

        rows = self._filtered_items()
        self.list.blockSignals(True)
        self.list.clear()
        for item in rows:
            row = QListWidgetItem()
            row.setData(Qt.UserRole, item["path"])
            self._fill_item(row, item)
            if self._view == "grid":
                row.setSizeHint(GRID_ITEM_SIZE)
                row.setTextAlignment(Qt.AlignHCenter | Qt.AlignTop)
            else:
                row.setSizeHint(QSize(0, LIST_ITEM_HEIGHT))
                row.setTextAlignment(Qt.AlignVCenter | Qt.AlignLeading)
            self.list.addItem(row)
        self.list.blockSignals(False)

        self.count.setText(i18n.tr("library_summary", len(rows)))
        if rows:
            self.empty.hide()
            self.list.show()
            if selected:
                for index in range(self.list.count()):
                    candidate = self.list.item(index)
                    if _norm(candidate.data(Qt.UserRole)) == _norm(selected):
                        self.list.setCurrentItem(candidate)
                        break
        else:
            self.list.hide()
            self.empty.setText(
                i18n.tr("library_empty") if not self.store.items
                else i18n.tr("library_no_results"))
            self.empty.show()
        QTimer.singleShot(0, self._ensure_thumbs)

    def _fill_item(self, row, item):
        favorite = bool(item.get("favorite"))
        mark = "★ " if favorite else ""
        details = []
        if item.get("pages"):
            details.append(i18n.tr("library_pages", item["pages"]))
        size_text = _format_size(item.get("size"))
        if size_text != "—":
            details.append(size_text)

        if self._view == "grid":
            text = mark + _short(item["name"])
            if details:
                text += "\n" + " • ".join(details)
        else:
            meta = list(details)
            if item.get("category"):
                meta.append(item["category"])
            if item.get("added"):
                meta.append(str(item["added"])[:10])
            text = mark + item["name"]
            if meta:
                text += "   —   " + " • ".join(meta)
        row.setText(text)

        tooltip = [item["path"]]
        if item.get("pages"):
            tooltip.append(i18n.tr("library_pages", item["pages"]))
        if size_text != "—":
            tooltip.append(size_text)
        if item.get("category"):
            tooltip.append(i18n.tr("library_category", item["category"]))
        if item.get("added"):
            tooltip.append(i18n.tr("library_date", str(item["added"])[:10]))
        if favorite:
            tooltip.append(i18n.tr("library_favorites"))
        row.setToolTip("\n".join(tooltip))

        if self.store.has_thumbnail(item["path"]):
            row.setIcon(QIcon(self.store.thumbnail(item["path"])))
        else:
            row.setIcon(theme_icon("page", 64, QColor("#b7c2cf")))

    def _ensure_thumbs(self):
        """يرسم صور المصغّرات للعناصر المرئية فقط (توفير للوقت والرام)"""
        if self.list.count() == 0 or not self.list.isVisible():
            return
        viewport = self.list.viewport().rect()
        loaded = 0
        for index in range(self.list.count()):
            row = self.list.item(index)
            path = row.data(Qt.UserRole)
            if self.store.has_thumbnail(path):
                continue
            rect = self.list.visualItemRect(row)
            if rect.isValid() and not rect.intersects(viewport):
                continue
            pm = self.store.thumbnail(path)
            if pm is not None and not pm.isNull():
                row.setIcon(QIcon(pm))
            loaded += 1
            if loaded >= 10:
                break

    # ------------------------------------------------------------------
    # الإضافة والحذف والفتح
    # ------------------------------------------------------------------
    def _add_files(self):
        start = str(self.store.settings.value(LAST_DIR_KEY, "") or "")
        paths, _ = QFileDialog.getOpenFileNames(
            self, i18n.tr("library_add"), start, "PDF (*.pdf)")
        if not paths:
            return
        added = self.store.add_paths(paths)
        if not added:
            self.status.setText(i18n.tr("library_already"))
            QTimer.singleShot(4000, lambda: self.status.setText(""))
            return
        try:
            self.store.settings.setValue(
                LAST_DIR_KEY, os.path.dirname(os.path.abspath(paths[0])))
        except Exception:
            pass
        self._reload_categories()
        self._reset_filters()
        self._refresh()
        self.status.setText(i18n.tr("library_added_count", added))
        QTimer.singleShot(4000, lambda: self.status.setText(""))

    def _reset_filters(self):
        """بعد الإضافة نعرض كل الملفات حتى يرى المستخدم ما أُضيف"""
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.category.blockSignals(True)
        index = self.category.findData(FILTER_ALL)
        if index >= 0:
            self.category.setCurrentIndex(index)
        self.category.blockSignals(False)
        self.fav_btn.blockSignals(True)
        self.fav_btn.setChecked(False)
        self.fav_btn.blockSignals(False)

    def _open_item(self, row):
        if row is None or self.pending_open:
            return
        path = row.data(Qt.UserRole)
        if not path:
            return
        if not os.path.exists(path):
            QMessageBox.warning(self, i18n.tr("library"),
                                i18n.tr("library_missing"))
            return
        self.pending_open = path
        self.accept()

    def _toggle_favorite(self, path):
        self.store.toggle_favorite(path)
        self._refresh()

    def _assign_category(self, path, category):
        self.store.assign_category(path, category)
        self._reload_categories()
        self._refresh()

    def _new_category(self, path=None):
        name, ok = QInputDialog.getText(
            self, i18n.tr("library"), i18n.tr("library_category_prompt"))
        if not ok:
            return
        name = self.store.add_category(name)
        if not name:
            return
        if path:
            self._assign_category(path, name)
        else:
            self._reload_categories()
            self._refresh()

    def _remove_item(self, path, name):
        ret = QMessageBox.question(
            self, i18n.tr("library"),
            i18n.tr("library_remove_confirm", name),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ret != QMessageBox.Yes:
            return
        self.store.remove(path)
        self._refresh()

    def _context_menu(self, pos):
        row = self.list.itemAt(pos)
        if row is None:
            return
        path = row.data(Qt.UserRole)
        item = self.store.get(path)
        if not item:
            return

        menu = QMenu(self)
        act_open = menu.addAction(theme_icon("open", 18),
                                  i18n.tr("library_open"))
        act_open.triggered.connect(lambda *a: self._open_item(row))

        menu.addSeparator()
        if item.get("favorite"):
            fav_text = i18n.tr("library_unfavorite")
        else:
            fav_text = i18n.tr("library_favorite")
        act_fav = menu.addAction(theme_icon("star", 18, FAV_COLOR), fav_text)
        act_fav.triggered.connect(
            lambda *a, p=path: self._toggle_favorite(p))

        cat_menu = menu.addMenu(theme_icon("library", 18),
                                i18n.tr("library_set_category"))
        act_none = cat_menu.addAction(i18n.tr("library_uncategorized"))
        act_none.setCheckable(True)
        act_none.setChecked(not item.get("category"))
        act_none.triggered.connect(
            lambda *a, p=path: self._assign_category(p, ""))
        for name in self.store.categories:
            act = cat_menu.addAction(name)
            act.setCheckable(True)
            act.setChecked(item.get("category") == name)
            act.triggered.connect(
                lambda *a, p=path, c=name: self._assign_category(p, c))
        cat_menu.addSeparator()
        act_new = cat_menu.addAction(i18n.tr("library_new_category"))
        act_new.triggered.connect(lambda *a, p=path: self._new_category(p))

        menu.addSeparator()
        act_remove = menu.addAction(theme_icon("delete", 18),
                                    i18n.tr("library_remove"))
        act_remove.triggered.connect(
            lambda *a, p=path, n=item["name"]: self._remove_item(p, n))

        self._menu = menu
        menu.popup(self.list.viewport().mapToGlobal(pos))

    # ------------------------------------------------------------------
    # أحداث
    # ------------------------------------------------------------------
    def showEvent(self, ev):
        super().showEvent(ev)
        self.search.setFocus()
        QTimer.singleShot(0, self._ensure_thumbs)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        QTimer.singleShot(0, self._ensure_thumbs)

    def closeEvent(self, ev):
        self._cancel_content_search()
        if self._content_worker is not None:
            # إلغاء تعاوني وانتظار محدود؛ لا انتظار بلا نهاية.
            self._content_worker.requestInterruption()
            if not self._content_worker.wait(4000):
                self._content_worker.terminate()
                self._content_worker.wait(1000)
            self._content_worker = None
        super().closeEvent(ev)
