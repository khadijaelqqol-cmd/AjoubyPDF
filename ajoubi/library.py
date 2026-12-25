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
    QThread, Signal, fit_window_to_screen,
)
from . import i18n, native as _native, proc_tasks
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
ROW_SIGNATURE_ROLE = int(Qt.UserRole) + 1
_GRID_ALIGN = Qt.AlignHCenter | Qt.AlignTop
_LIST_ALIGN = Qt.AlignVCenter | Qt.AlignLeading
_LIST_SIZE_HINT = QSize(0, LIST_ITEM_HEIGHT)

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


@lru_cache(maxsize=16384)
def _norm_abs(path_text):
    return os.path.normcase(os.path.abspath(path_text))


def _norm(path):
    """مفتاح موحّد لمقارنة المسارات على ويندوز (حالة الأحرف والفواصل)"""
    text = str(path)
    # Fast path for drive-absolute and UNC paths (the overwhelming majority
    # in the library): matches ``drive and os.path.isabs(text)`` on Windows
    # without paying for splitdrive/isabs on every row.
    if len(text) >= 3 and text[1] == ":" and text[2] in "\\/":
        return _norm_abs(text)
    if len(text) >= 2 and text[0] in "\\/" and text[1] in "\\/":
        return _norm_abs(text)
    return os.path.normcase(os.path.abspath(text))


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
    native_fn = _native.function("search_key")
    if native_fn is not None:
        try:
            result = native_fn(text)
        except Exception:
            result = None
        if result is not None:
            return result
    text = unicodedata.normalize("NFKD", str(text or "").casefold())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = "".join(ch for ch in text if not ("\u064b" <= ch <= "\u065f"))
    text = text.replace("\u0640", "").translate(_AR_SEARCH_MAP)
    return " ".join(text.split())


@lru_cache(maxsize=8192)
def _metadata_search_key(name, path, category):
    """Normalized metadata haystack cached per item fields.

    Repeated library keystrokes normally see unchanged item metadata; caching
    the final key avoids re-running path splitting and Unicode normalization
    for every row on every refresh. ``_search_key.__wrapped__`` bypasses the
    public query LRU so raw joined haystacks are not stored twice.
    """
    return _search_key.__wrapped__(" ".join((
        name, os.path.basename(path), category, os.path.dirname(path),
    )))


class LibraryStore:
    """تخزين بيانات المكتبة فوق QSettings (بدون قواعد بيانات إضافية)"""

    def __init__(self, settings):
        self.settings = settings
        self.thumbs = {}
        self._thumb_sigs = {}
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
            self.thumbs.pop(key, None)
            self._thumb_sigs.pop(key, None)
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

    @staticmethod
    def _thumbnail_signature(path):
        try:
            st = os.stat(path)
        except OSError:
            return None
        return (st.st_mtime_ns, st.st_size)

    def thumbnail_is_stale(self, path):
        """True when the cached thumbnail is missing or its source changed."""
        key = _norm(path)
        pm = self.thumbs.get(key)
        if pm is None or pm.isNull():
            return True
        return self._thumb_sigs.get(key) != self._thumbnail_signature(path)

    def thumbnail(self, path):
        key = _norm(path)
        sig = self._thumbnail_signature(path)
        pm = self.thumbs.get(key)
        if pm is not None and self._thumb_sigs.get(key) == sig:
            return pm
        pm = self._render_thumbnail(path)
        if key not in self.thumbs and len(self.thumbs) >= MAX_THUMBS:
            old_key = next(iter(self.thumbs))
            self.thumbs.pop(old_key, None)
            self._thumb_sigs.pop(old_key, None)
        self.thumbs[key] = pm
        self._thumb_sigs[key] = sig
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
            # samples/pix stay alive across fromImage, which copies the pixels
            # into Qt-owned storage; the extra img.copy() is unnecessary.
            pm = QPixmap.fromImage(img)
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
        # Phase 4: يستخدم عامل البحث الدائم مع إمكانية الإلغاء.
        try:
            paths = proc_tasks.search_content(
                self.items, self.query, self.isInterruptionRequested)
            if paths is not None and not self.isInterruptionRequested():
                self.found.emit(self.query, paths)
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
        self._row_items = {}
        self._row_sigs = {}
        self._row_order = []
        self._sorted_cache = None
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
        self.grid_btn.clicked.connect(self._on_grid_clicked)
        self.list_btn.clicked.connect(self._on_list_clicked)
        self.list.itemDoubleClicked.connect(self._open_item)
        self.list.itemActivated.connect(self._open_item)
        self.list.customContextMenuRequested.connect(self._context_menu)
        self.list.verticalScrollBar().valueChanged.connect(self._on_list_scrolled)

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

    def _on_grid_clicked(self, *_args):
        self._set_view("grid")

    def _on_list_clicked(self, *_args):
        self._set_view("list")

    def _on_list_scrolled(self, *_args):
        self._ensure_thumbs()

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
    def _fill_context(self):
        """Localized templates resolved once per refresh instead of per row."""
        return {
            "grid": self._view == "grid",
            "pages_fmt": i18n.tr("library_pages"),
            "category_fmt": i18n.tr("library_category"),
            "date_fmt": i18n.tr("library_date"),
            "favorites": i18n.tr("library_favorites"),
        }

    def _filtered_items(self):
        query = _search_key(self.search.text())
        tokens = query.split()
        content_ready = (self.content_btn.isChecked() and
                         self._content_query == query and bool(tokens))
        flt = self.category.currentData() or FILTER_ALL
        items = self.store.items
        sort_mode = self._sort
        # Cache the sorted store order: filtering preserves relative order,
        # so repeated keystrokes avoid re-sorting thousands of rows.
        sig = (sort_mode, id(items), len(items),
               tuple((id(it), it.get("name"), it.get("added"))
                     for it in items))
        cached = getattr(self, "_sorted_cache", None)
        if cached is not None and cached[0] == sig:
            ordered = cached[1]
        else:
            ordered = list(items)
            if sort_mode.startswith("name"):
                ordered.sort(
                    key=lambda it: (
                        os.path.splitext(it["name"])[0].casefold(),
                        it["name"].casefold()),
                    reverse=sort_mode == "name_desc")
            else:
                ordered.sort(
                    key=lambda it: (it.get("added") or "",
                                    it["name"].casefold()),
                    reverse=sort_mode == "date_desc")
            try:
                self._sorted_cache = (sig, ordered)
            except Exception:
                pass
        rows = []
        for item in ordered:
            category = item.get("category") or ""
            if flt == FILTER_FAV and not item.get("favorite"):
                continue
            if flt == FILTER_NONE and category:
                continue
            if flt not in (FILTER_ALL, FILTER_FAV, FILTER_NONE) and \
                    category != flt:
                continue
            if tokens:
                haystack = _metadata_search_key(
                    item["name"], item["path"], category)
                metadata_ok = all(token in haystack for token in tokens)
                content_ok = (content_ready and
                              item["path"] in self._content_matches)
                if not (metadata_ok or content_ok):
                    continue
            rows.append(item)
        return rows

    def _row_signature(self, item, has_thumb):
        return (
            self._view,
            i18n.get_language(),
            bool(item.get("favorite")),
            int(item.get("pages") or 0),
            int(item.get("size") or 0),
            str(item.get("category") or ""),
            str(item.get("added") or ""),
            str(item.get("name") or ""),
            str(item.get("path") or ""),
            bool(has_thumb),
        )

    def _has_thumb_key(self, key):
        thumbs = getattr(self.store, "thumbs", None)
        if thumbs is not None:
            pm = thumbs.get(key)
            return pm is not None and not pm.isNull()
        return self.store.has_thumbnail(key)

    def _write_row(self, row, item, placeholder_icon, signature, ctx=None):
        if row.data(Qt.UserRole) != item["path"]:
            row.setData(Qt.UserRole, item["path"])
        self._fill_item(row, item, placeholder_icon,
                        has_thumb=bool(signature[-1]), ctx=ctx)
        if signature[0] == "grid":
            row.setSizeHint(GRID_ITEM_SIZE)
            row.setTextAlignment(_GRID_ALIGN)
        else:
            row.setSizeHint(_LIST_SIZE_HINT)
            row.setTextAlignment(_LIST_ALIGN)
        row.setData(ROW_SIGNATURE_ROLE, signature)

    def _rebuild_row_cache_from_list(self):
        self._row_items = {}
        self._row_sigs = {}
        self._row_order = []
        for index in range(self.list.count()):
            row = self.list.item(index)
            path = row.data(Qt.UserRole)
            key = _norm(path) if path else None
            if key is None or key in self._row_items:
                continue
            self._row_items[key] = row
            self._row_sigs[key] = row.data(ROW_SIGNATURE_ROLE)
            self._row_order.append(key)

    def _refresh(self):
        current = self.list.currentItem()
        selected = current.data(Qt.UserRole) if current is not None else None

        rows = self._filtered_items()
        placeholder_icon = theme_icon("page", 64, QColor("#b7c2cf"))
        fill_ctx = self._fill_context()

        # If something else cleared/edited the widget directly, resync.
        if self.list.count() != len(self._row_order):
            self._rebuild_row_cache_from_list()
        cache_items = self._row_items
        cache_sigs = self._row_sigs
        old_order = self._row_order

        desired = []
        desired_keys = []
        item_by_key = {}
        new_sigs = {}
        changed = set()
        for item in rows:
            key = _norm(item["path"])
            desired.append((key, item))
            desired_keys.append(key)
            item_by_key[key] = item
            signature = self._row_signature(item, self._has_thumb_key(key))
            new_sigs[key] = signature
            old_sig = cache_sigs.get(key)
            if old_sig != signature or key not in cache_items:
                changed.add(key)

        self.list.blockSignals(True)
        self.list.setUpdatesEnabled(False)
        try:
            if desired_keys == old_order:
                for key in changed:
                    row = cache_items.get(key)
                    if row is None:
                        continue
                    item = item_by_key[key]
                    self._write_row(row, item, placeholder_icon,
                                    new_sigs[key], fill_ctx)
            else:
                desired_set = set(desired_keys)
                old_index = {key: idx for idx, key in enumerate(old_order)}
                # Is the new list an order-preserving subset of the old one?
                new_subset = (all(key in old_index for key in desired_keys) and
                              all(old_index[desired_keys[i]] <
                                  old_index[desired_keys[i + 1]]
                                  for i in range(len(desired_keys) - 1)))
                # Is the old list an order-preserving subset of the new one?
                desired_index = {key: idx for idx, key in enumerate(desired_keys)}
                old_subset = (all(key in desired_index for key in old_order) and
                              all(desired_index[old_order[i]] <
                                  desired_index[old_order[i + 1]]
                                  for i in range(len(old_order) - 1)))
                if new_subset:
                    remove = [idx for idx, key in enumerate(old_order)
                              if key not in desired_set]
                    for idx in reversed(remove):
                        self.list.takeItem(idx)
                    for key in old_order:
                        if key not in desired_set:
                            cache_items.pop(key, None)
                            cache_sigs.pop(key, None)
                    self._row_order = list(desired_keys)
                    for key in changed:
                        row = cache_items.get(key)
                        if row is None:
                            continue
                        item = item_by_key[key]
                        self._write_row(row, item, placeholder_icon,
                                        new_sigs[key], fill_ctx)
                elif old_subset:
                    new_order = []
                    cursor = 0
                    for target_idx, (key, item) in enumerate(desired):
                        if cursor < len(old_order) and old_order[cursor] == key:
                            cursor += 1
                            row = cache_items[key]
                        else:
                            row = QListWidgetItem()
                            row.setData(Qt.UserRole, item["path"])
                            self.list.insertItem(target_idx, row)
                            cache_items[key] = row
                            changed.add(key)
                        if key in changed:
                            self._write_row(row, item, placeholder_icon,
                                            new_sigs[key], fill_ctx)
                        new_order.append(key)
                    self._row_order = new_order
                else:
                    # General reorder: detach all rows, reinsert reusing
                    # retained item objects in the new order.
                    kept = {}
                    for idx in range(self.list.count() - 1, -1, -1):
                        row = self.list.takeItem(idx)
                        if row is None:
                            continue
                        path = row.data(Qt.UserRole)
                        key = _norm(path) if path else None
                        if key in desired_set and key not in kept:
                            kept[key] = row
                    new_items = {}
                    new_order = []
                    for key, item in desired:
                        row = kept.get(key) or cache_items.get(key)
                        if row is None:
                            row = QListWidgetItem()
                            row.setData(Qt.UserRole, item["path"])
                            changed.add(key)
                        if key in changed:
                            self._write_row(row, item, placeholder_icon,
                                            new_sigs[key], fill_ctx)
                        self.list.addItem(row)
                        new_items[key] = row
                        new_order.append(key)
                    cache_items.clear()
                    cache_items.update(new_items)
                    cache_sigs.clear()
                    cache_sigs.update(new_sigs)
                    self._row_order = new_order
                for key in list(cache_sigs):
                    if key not in desired_set:
                        cache_sigs.pop(key, None)
            cache_sigs.update(new_sigs)
        finally:
            self.list.setUpdatesEnabled(True)
            self.list.blockSignals(False)

        self.count.setText(i18n.tr("library_summary", len(rows)))
        if rows:
            self.empty.hide()
            self.list.show()
            if selected:
                candidate = cache_items.get(_norm(selected))
                if candidate is not None:
                    self.list.setCurrentItem(candidate)
        else:
            self.list.hide()
            self.empty.setText(
                i18n.tr("library_empty") if not self.store.items
                else i18n.tr("library_no_results"))
            self.empty.show()
        QTimer.singleShot(0, self._ensure_thumbs)

    def _fill_item(self, row, item, placeholder_icon=None, has_thumb=None,
                   ctx=None):
        if ctx is None:
            ctx = self._fill_context()
        favorite = bool(item.get("favorite"))
        mark = "★ " if favorite else ""
        pages = item.get("pages")
        pages_text = ctx["pages_fmt"].format(pages) if pages else ""
        size_text = _format_size(item.get("size"))
        category = item.get("category") or ""
        added = item.get("added")
        details = []
        if pages_text:
            details.append(pages_text)
        if size_text != "—":
            details.append(size_text)

        if ctx["grid"]:
            text = mark + _short(item["name"])
            if details:
                text += "\n" + " • ".join(details)
        else:
            meta = list(details)
            if category:
                meta.append(category)
            if added:
                meta.append(str(added)[:10])
            text = mark + item["name"]
            if meta:
                text += "   —   " + " • ".join(meta)
        row.setText(text)

        tooltip = [item["path"]]
        if pages_text:
            tooltip.append(pages_text)
        if size_text != "—":
            tooltip.append(size_text)
        if category:
            tooltip.append(ctx["category_fmt"].format(category))
        if added:
            tooltip.append(ctx["date_fmt"].format(str(added)[:10]))
        if favorite:
            tooltip.append(ctx["favorites"])
        row.setToolTip("\n".join(tooltip))

        if has_thumb is None:
            has_thumb = self.store.has_thumbnail(item["path"])
        if has_thumb:
            row.setIcon(QIcon(self.store.thumbnail(item["path"])))
        else:
            if placeholder_icon is None:
                placeholder_icon = theme_icon("page", 64, QColor("#b7c2cf"))
            row.setIcon(placeholder_icon)

    def _visible_rows(self):
        """Return row indices intersecting the viewport, or None to fall back.

        Row rectangles are laid out top-to-bottom in list order, so a binary
        search skips the thousands of off-screen rows instead of calling
        visualItemRect for every item on each scroll tick.
        """
        count = self.list.count()
        if count <= 0:
            return []
        viewport = self.list.viewport().rect()
        top = viewport.top()
        lo, hi = 0, count
        while lo < hi:
            mid = (lo + hi) // 2
            rect = self.list.visualItemRect(self.list.item(mid))
            if not rect.isValid():
                return None
            if rect.bottom() < top:
                lo = mid + 1
            else:
                hi = mid
        rows = []
        for index in range(lo, count):
            rect = self.list.visualItemRect(self.list.item(index))
            if not rect.isValid():
                continue
            if rect.top() > viewport.bottom():
                break
            if rect.intersects(viewport):
                rows.append(index)
        return rows

    def _ensure_thumbs(self):
        """يرسم صور المصغّرات للعناصر المرئية فقط (توفير للوقت والرام)"""
        if self.list.count() == 0 or not self.list.isVisible():
            return
        visible = self._visible_rows()
        if visible is None:
            visible = range(self.list.count())
        loaded = 0
        for index in visible:
            row = self.list.item(index)
            path = row.data(Qt.UserRole)
            stale_fn = getattr(self.store, "thumbnail_is_stale", None)
            if stale_fn is not None:
                if not stale_fn(path):
                    continue
            elif self.store.has_thumbnail(path):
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
        fit_window_to_screen(self)
        self.search.setFocus()
        QTimer.singleShot(0, self._ensure_thumbs)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        QTimer.singleShot(0, self._ensure_thumbs)

    def closeEvent(self, ev):
        self._cancel_content_search()
        clean = True
        if self._content_worker is not None:
            # إلغاء تعاوني وانتظار محدود؛ لا انتظار بلا نهاية.
            self._content_worker.requestInterruption()
            if not self._content_worker.wait(4000):
                self._content_worker.terminate()
                self._content_worker.wait(1000)
                clean = False
            self._content_worker = None
        if clean:
            # لا نُبقي عملية بحث دائمة بعد إغلاق نافذة المكتبة.
            proc_tasks.shutdown_content_service()
        super().closeEvent(ev)
