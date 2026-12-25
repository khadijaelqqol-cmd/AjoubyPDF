# -*- coding: utf-8 -*-
"""النافذة الرئيسية لبرنامج اجوبي PDF

واجهة بسيطة وديناميكية:
  • شاشة رئيسية كبيرة بأزرار واضحة عند عدم وجود ملف.
  • شريط أدوات أساسي دائماً + شريط أدوات الرسم يظهر عند فتح ملف فقط.
  • صور مصغرة تُرسم عند الحاجة فقط (توفير للرام والسرعة).
  • عرض كسول لصفحات المستند (الصفحات المرئية فقط).
"""

import os
import shutil
import time
from contextlib import contextmanager
from functools import lru_cache
from html import escape as html_escape

from .fitz_lazy import fitz

from .qt_compat import (
    Qt, QSettings, QRectF, QSize, QAction, QActionGroup, QImage, QPixmap,
    QPainter, QColor, QKeySequence, QIcon, QPixmapCache, QPen, QTimer, QEvent,
    QMainWindow, QApplication, QWidget, QLabel, QScrollArea, QVBoxLayout,
    QGridLayout, QListWidget, QListWidgetItem, QToolBar, QStatusBar,
    QFileDialog, QMessageBox, QInputDialog, QSpinBox, QLineEdit, QToolButton,
    QSizePolicy, QSplitter, QDialog, dialog_exec, QFrame, QMenu, QTabBar,
    QHBoxLayout, QProgressDialog,
    app_png_path, fit_window_to_screen,
)

from . import editing, i18n, pdf_ops, proc_tasks
from . import __version__, APP_NAME, ORG_NAME
from .theme import (
    icon as theme_icon, card_icon, CARD_COLORS, build_qss, set_dark,
)

PDF_FILTER = "PDF (*.pdf)"
IMG_FILTER = "Images (*.png *.jpg *.jpeg *.bmp *.gif *.webp)"
IMG_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp")

# الحد الأقصى لبكسلات الصفحة الواحدة عند العرض (حماية الرام عند التكبير الكبير)
MAX_RENDER_PIXELS = 12_000_000
MIN_ZOOM, MAX_ZOOM = 0.1, 5.0
THUMB_WIDTH = 104
RECENT_MAX = 6
UNDO_LIMIT = 20
UNDO_MAX_BYTES = 64 * 1024 * 1024

# مفاتيح الترجمة لأدوات التعليق (إصلاح: المفتاح الصحيح tool_signature)
TOOL_KEYS = {
    "pointer": "tool_pointer",
    "select": "tool_select",
    "highlight": "tool_highlight",
    "note": "tool_note",
    "freehand": "tool_freehand",
    "text": "tool_text",
    "sign": "tool_signature",
}
TOOL_MODES = tuple(TOOL_KEYS.keys())

# Search normalization is shared with the library/content search (native
# implementation when available, identical Python fallback otherwise).  The
# small LRU avoids re-normalizing the same extracted words on every page.
@lru_cache(maxsize=16384)
def _norm_search_key(text):
    return proc_tasks._search_key(text)


@lru_cache(maxsize=4096)
def _norm_char(ch):
    """Normalize one extracted character with the shared search rules."""
    return proc_tasks._search_key(ch)


def _normalized_page_hits(page, query_key):
    """Return highlight rects for a normalized query on one page.

    Uses ``rawdict`` character boxes rather than whitespace-split ``words``:
    Arabic diacritics/tatweel can make MuPDF split one word into several
    pieces, which would otherwise break normalized Arabic phrase matching.
    Characters are normalized individually (same rules as ``_search_key``),
    concatenated in reading order without inventing spaces, and each match's
    normalized character boxes are unioned into one highlight rectangle.
    """
    if not query_key:
        return []
    try:
        flags = fitz.TEXTFLAGS_RAWDICT & ~fitz.TEXT_PRESERVE_IMAGES
        data = page.get_text("rawdict", flags=flags)
    except Exception:
        try:
            data = page.get_text("rawdict")
        except Exception:
            return []
    hits = []
    qlen = len(query_key)
    for block in data.get("blocks", []):
        for line in block.get("lines", []):
            chars = []
            boxes = []
            last_space = True
            for span in line.get("spans", []):
                for ch in span.get("chars", []):
                    value = ch.get("c")
                    if not value:
                        continue
                    if value.isspace():
                        if not last_space:
                            chars.append(" ")
                            boxes.append(None)
                            last_space = True
                        continue
                    normalized = _norm_char(value)
                    if not normalized:
                        continue
                    bbox = ch.get("bbox")
                    for norm_ch in normalized:
                        chars.append(norm_ch)
                        boxes.append(bbox)
                    last_space = False
            while chars and chars[-1] == " ":
                chars.pop()
                boxes.pop()
            if not chars:
                continue
            text = "".join(chars)
            search_from = 0
            while True:
                found = text.find(query_key, search_from)
                if found < 0:
                    break
                end = found + qlen
                x0 = y0 = float("inf")
                x1 = y1 = float("-inf")
                matched = False
                for pos in range(found, end):
                    bbox = boxes[pos]
                    if bbox is None:
                        continue
                    matched = True
                    if bbox[0] < x0:
                        x0 = bbox[0]
                    if bbox[1] < y0:
                        y0 = bbox[1]
                    if bbox[2] > x1:
                        x1 = bbox[2]
                    if bbox[3] > y1:
                        y1 = bbox[3]
                if matched:
                    hits.append(fitz.Rect(x0, y0, x1, y1))
                search_from = max(end, found + 1)
    return hits


# Pre-computed alignments/sizes avoid re-creating Qt enums/objects per row.
_GRID_ALIGN = Qt.AlignHCenter | Qt.AlignTop
_LIST_ALIGN = Qt.AlignVCenter | Qt.AlignLeading


def _clamp(value, low, high):
    return max(low, min(high, value))


class _LazyLibraryStore:
    """يبني فهرس المكتبة عند أول استخدام فقط (بدل إبطاء بدء التشغيل)."""

    def __init__(self, settings):
        self._settings = settings
        self._store = None

    def _load(self):
        if self._store is None:
            from .library import LibraryStore
            self._store = LibraryStore(self._settings)
        return self._store

    def __getattr__(self, name):
        return getattr(self._load(), name)


# ======================================================================
# بطاقة في الشاشة الرئيسية
# ======================================================================
class HomeCard(QFrame):
    """بطاقة كبيرة قابلة للنقر: أيقونة + عنوان + شرح قصير"""

    def __init__(self, icon_name, color, title, hint, callback, parent=None):
        super().__init__(parent)
        self.setObjectName("homeCard")
        self.setFrameShape(QFrame.NoFrame)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(158, 148)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setToolTip(hint)
        self._callback = callback

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 10)
        layout.setSpacing(5)

        self.icon_label = QLabel(self)
        self.icon_label.setPixmap(card_icon(icon_name, color, 40))
        self.icon_label.setAlignment(Qt.AlignCenter)
        self.icon_label.setStyleSheet("background: transparent;")
        self.icon_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("homeCardTitle")
        self.title_label.setAlignment(Qt.AlignCenter)
        self.title_label.setWordWrap(True)
        self.title_label.setMinimumHeight(20)
        self.title_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        self.hint_label = QLabel(hint, self)
        self.hint_label.setObjectName("homeCardHint")
        self.hint_label.setAlignment(Qt.AlignCenter)
        self.hint_label.setWordWrap(True)
        self.hint_label.setMinimumHeight(38)
        self.hint_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        layout.addWidget(self.icon_label, 0, Qt.AlignHCenter)
        layout.addWidget(self.title_label)
        layout.addWidget(self.hint_label)
        layout.addStretch(1)

    def set_texts(self, title, hint):
        self.title_label.setText(title)
        self.hint_label.setText(hint)
        self.setToolTip(hint)

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.LeftButton and self.rect().contains(ev.pos()):
            self._callback()
            return
        super().mouseReleaseEvent(ev)


# ======================================================================
# الشاشة الرئيسية (تظهر عند عدم فتح ملف)
# ======================================================================
class HomeWidget(QWidget):
    """شاشة ترحيب ديناميكية: تتكيّف البطاقات مع عرض النافذة"""

    def __init__(self, handlers, parent=None):
        super().__init__(parent)
        self.setObjectName("homePanel")
        self._handlers = handlers
        self._cols = 0
        self._recent_paths = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(26, 8, 26, 8)
        outer.setSpacing(0)
        outer.addStretch(1)

        self.logo = QLabel(self)
        self.logo.setAlignment(Qt.AlignCenter)
        pm = QPixmap(app_png_path())
        if not pm.isNull():
            self.logo.setPixmap(pm.scaled(72, 72, Qt.KeepAspectRatio,
                                          Qt.SmoothTransformation))

        self.title = QLabel(self)
        self.title.setObjectName("homeTitle")
        self.title.setAlignment(Qt.AlignCenter)
        self.title.setMinimumHeight(48)
        self.title.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)

        self.subtitle = QLabel(self)
        self.subtitle.setObjectName("homeSubtitle")
        self.subtitle.setAlignment(Qt.AlignCenter)
        self.subtitle.setMinimumHeight(28)
        self.subtitle.setMaximumWidth(700)
        self.subtitle.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)

        self.cards_host = QWidget(self)
        self.cards_host.setMaximumWidth(1000)
        self.cards_host.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.grid = QGridLayout(self.cards_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(14)
        self.grid.setVerticalSpacing(14)

        self.cards = []
        card_defs = (
            ("open", CARD_COLORS["open"], "home_open", "home_open_hint",
             handlers["open"]),
            ("images", CARD_COLORS["images"], "home_images", "home_images_hint",
             handlers["images"]),
            ("merge", CARD_COLORS["merge"], "home_merge", "home_merge_hint",
             handlers["merge"]),
            ("guide", CARD_COLORS["guide"], "home_guide", "home_guide_hint",
             handlers["guide"]),
        )
        for icon_name, color, title_key, hint_key, callback in card_defs:
            card = HomeCard(icon_name, color, i18n.tr(title_key),
                            i18n.tr(hint_key), callback, self.cards_host)
            card._title_key = title_key
            card._hint_key = hint_key
            self.cards.append(card)

        self.drop = QLabel(self)
        self.drop.setObjectName("dropHint")
        self.drop.setAlignment(Qt.AlignCenter)
        self.drop.setMinimumHeight(54)
        self.drop.setMaximumWidth(700)
        self.drop.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

        self.recent_title = QLabel(self)
        self.recent_title.setObjectName("recentTitle")
        self.recent_title.setAlignment(Qt.AlignCenter)
        self.recent_title.setMinimumHeight(20)

        self.recent_host = QWidget(self)
        self.recent_host.setMaximumWidth(620)
        self.recent_layout = QVBoxLayout(self.recent_host)
        self.recent_layout.setContentsMargins(0, 0, 0, 0)
        self.recent_layout.setSpacing(2)

        outer.addWidget(self.logo, 0, Qt.AlignHCenter)
        outer.addSpacing(6)
        outer.addWidget(self.title, 0, Qt.AlignHCenter)
        outer.addWidget(self.subtitle, 0, Qt.AlignHCenter)
        outer.addSpacing(16)
        outer.addWidget(self.cards_host, 0, Qt.AlignHCenter)
        outer.addSpacing(14)
        outer.addWidget(self.drop, 0, Qt.AlignHCenter)
        outer.addSpacing(16)
        outer.addWidget(self.recent_title, 0, Qt.AlignHCenter)
        outer.addSpacing(2)
        outer.addWidget(self.recent_host, 0, Qt.AlignHCenter)
        outer.addStretch(1)

        self.retranslate()

    # ------------------------------------------------------------------
    def retranslate(self):
        self.title.setText(i18n.tr("home_welcome"))
        self.subtitle.setText(i18n.tr("home_subtitle"))
        self.drop.setText(i18n.tr("home_drop"))
        self.recent_title.setText(i18n.tr("home_recent"))
        for card in self.cards:
            card.set_texts(i18n.tr(card._title_key), i18n.tr(card._hint_key))
        self.set_recent(self._recent_paths)

    def set_recent(self, paths):
        self._recent_paths = list(paths or [])
        while self.recent_layout.count():
            item = self.recent_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

        valid = [p for p in self._recent_paths if os.path.exists(p)][:3]
        if not valid:
            empty = QLabel(i18n.tr("home_no_recent"), self.recent_host)
            empty.setObjectName("recentEmpty")
            empty.setAlignment(Qt.AlignCenter)
            empty.setMinimumHeight(30)
            self.recent_layout.addWidget(empty)
            return

        for path in valid:
            btn = QToolButton(self.recent_host)
            btn.setObjectName("recentItem")
            btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            btn.setIcon(theme_icon("page", 18))
            btn.setText(os.path.basename(path))
            btn.setToolTip(path)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            btn.clicked.connect(
                lambda *a, p=path: self._handlers["recent"](p))
            self.recent_layout.addWidget(btn)

    def reflow(self, width):
        """إعادة ترتيب البطاقات حسب العرض: 4 أو 2 أو 1 في الصف"""
        avail = max(300, int(width) - 90)
        cols = 4 if avail >= 700 else (2 if avail >= 380 else 1)
        if cols == self._cols:
            return
        self._cols = cols
        for card in self.cards:
            self.grid.removeWidget(card)
        for i, card in enumerate(self.cards):
            self.grid.addWidget(card, i // cols, i % cols)
        for col in range(4):
            self.grid.setColumnStretch(col, 1 if col < cols else 0)

    def set_drag_active(self, active):
        self.drop.setProperty("dragActive", bool(active))
        self.drop.style().unpolish(self.drop)
        self.drop.style().polish(self.drop)

    def set_compact(self, compact):
        """في النوافذ القصيرة نخفي الشعار لتظهر كل البطاقات دون تمرير"""
        compact = bool(compact)
        if getattr(self, "_compact", None) == compact:
            return
        self._compact = compact
        self.logo.setVisible(not compact)


# ======================================================================
# عنصر صفحة: يعرض الصورة ويتعامل مع نقرات/سحب المستخدم حسب الأداة النشطة
# ======================================================================
class PageLabel(QLabel):
    def __init__(self, index, window, parent=None):
        super().__init__(parent)
        self.index = index
        self.win = window
        self.zoom = 1.0
        self._drag_pts = []
        self._rubber = None
        self._sel_start = None
        self._sel_rect = None
        self._sel_add = False
        self._move_start = None
        self._move_delta = None
        self.setObjectName("pageLabel")
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setAlignment(Qt.AlignCenter)
        self.setScaledContents(True)

    def _display_pt(self, ev):
        # توافق Qt5/Qt6: position() غير موجودة في PySide2
        try:
            p = ev.position()
        except AttributeError:
            p = ev.localPos()
        return fitz.Point(p.x(), p.y())

    def _page_pt(self, ev):
        return self.win.display_to_page_point(self.index, self._display_pt(ev))

    def mousePressEvent(self, ev):
        mode = self.win.tool_mode
        if ev.button() == Qt.LeftButton and self.win.doc:
            if mode in ("note", "text", "sign"):
                self.win.on_page_click(self.index, self._page_pt(ev))
                return
            if mode in ("highlight", "freehand"):
                self._drag_pts = [self._page_pt(ev)]
                self._rubber = None
                return
            if mode == "select":
                self._sel_start = self._display_pt(ev)
                self._sel_rect = None
                self._sel_add = bool(ev.modifiers() & Qt.ControlModifier)
                self._move_delta = None
                if self.win.edit_selection_start(
                        self.index, self._page_pt(ev), self._sel_add):
                    self._move_start = self._sel_start
                else:
                    self._move_start = None
                    self._sel_rect = QRectF(
                        self._sel_start.x, self._sel_start.y, 0, 0)
                self.update()
                return
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev):
        if self._drag_pts:
            pt = self._page_pt(ev)
            if self.win.tool_mode == "freehand":
                self._drag_pts.append(pt)
            else:
                self._rubber = (self._drag_pts[0], pt)
            self.update()
            return
        if self._sel_start is not None:
            cur = self._display_pt(ev)
            if self._move_start is not None:
                self._move_delta = (cur.x - self._move_start.x,
                                    cur.y - self._move_start.y)
            else:
                x0 = min(self._sel_start.x, cur.x)
                y0 = min(self._sel_start.y, cur.y)
                self._sel_rect = QRectF(
                    x0, y0, abs(cur.x - self._sel_start.x),
                    abs(cur.y - self._sel_start.y))
            self.update()
            return
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev):
        if self._drag_pts:
            pts = self._drag_pts
            rect = self._rubber
            self._drag_pts = []
            self._rubber = None
            self.update()
            if self.win.tool_mode == "highlight" and rect:
                self.win.on_highlight(self.index, rect)
            elif self.win.tool_mode == "freehand" and len(pts) > 1:
                self.win.on_freehand(self.index, pts)
            return
        if self._sel_start is not None:
            start, rect = self._sel_start, self._sel_rect
            delta = self._move_delta
            self._sel_start = None
            self._sel_rect = None
            self._move_start = None
            self._move_delta = None
            self.update()
            if delta and (abs(delta[0]) > 2 or abs(delta[1]) > 2):
                self.win.edit_move_selection(self.index, delta[0], delta[1])
            elif rect is not None and (rect.width() > 3 or rect.height() > 3):
                self.win.edit_select_rect(
                    self.index, self.win.display_rect_to_page(self.index, rect),
                    self._sel_add)
            else:
                self.win.edit_select_at(self.index, self._page_pt(ev),
                                        self._sel_add)
            return
        super().mouseReleaseEvent(ev)

    def paintEvent(self, ev):
        super().paintEvent(ev)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if self.win.tool_mode == "select":
            self.win.paint_edit_selection(
                painter, self.index, self._move_delta)
        if self._drag_pts:
            if self.win.tool_mode == "freehand":
                painter.setPen(QPen(QColor(200, 30, 30), 2))
                for a, b in zip(self._drag_pts, self._drag_pts[1:]):
                    pa = self.win.page_rect_to_display(
                        self.index, fitz.Rect(a.x, a.y, a.x, a.y)).top_left
                    pb = self.win.page_rect_to_display(
                        self.index, fitz.Rect(b.x, b.y, b.x, b.y)).top_left
                    painter.drawLine(pa.x(), pa.y(), pb.x(), pb.y())
            else:
                painter.setPen(QPen(QColor(30, 120, 220), 1, Qt.DashLine))
                painter.setBrush(QColor(255, 230, 0, 60))
                r0, r1 = self._rubber or (self._drag_pts[0], self._drag_pts[0])
                pa = self.win.page_rect_to_display(
                    self.index, fitz.Rect(r0.x, r0.y, r0.x, r0.y)).top_left
                pb = self.win.page_rect_to_display(
                    self.index, fitz.Rect(r1.x, r1.y, r1.x, r1.y)).top_left
                painter.drawRect(QRectF(
                    min(pa.x, pb.x), min(pa.y, pb.y),
                    abs(pb.x - pa.x), abs(pb.y - pa.y)))
        elif self._sel_rect is not None:
            painter.setPen(QPen(QColor(30, 120, 220), 1, Qt.DashLine))
            painter.setBrush(QColor(30, 120, 220, 35))
            painter.drawRect(self._sel_rect)
        painter.end()


# ======================================================================
# النافذة الرئيسية
# ======================================================================
class _TabState:
    """حالة مستند واحد داخل تبويب: تبقى محفوظة عند تبديل التبويبات."""

    def __init__(self, doc=None, file_path=None, password=None):
        self.doc = doc
        self.file_path = file_path
        self.dirty = False
        self.zoom = 1.2
        self.zoom_mode = "fit_width"
        self.password = password
        self.search_hits = {}
        self.search_text = ""
        self.search_normalized = False
        self.page_sizes = []
        self.page = 0
        self.undo = []
        self.redo = []
        self.undo_bytes = 0
        self.redo_bytes = 0

    def reset(self, doc, file_path, password=None):
        self.doc = doc
        self.file_path = file_path
        self.dirty = False
        self.zoom = 1.2
        self.zoom_mode = "fit_width"
        self.password = password
        self.search_hits = {}
        self.search_text = ""
        self.search_normalized = False
        self.page_sizes = []
        self.page = 0
        self.undo = []
        self.redo = []
        self.undo_bytes = 0
        self.redo_bytes = 0


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings(ORG_NAME, APP_NAME)

        self.doc = None
        self.file_path = None
        self.dirty = False
        self.zoom = 1.2
        self.zoom_mode = "fit_width"
        self.tool_mode = "select"
        self.sign_path = None
        self.edit_selection = editing.Selection()
        self._edit_models = {}
        self.edit_command_stack = editing.CommandStack(limit=100)
        self._password = None
        self.search_hits = {}
        self.page_labels = []
        self._page_sizes = []
        self._thumb_cache = {}
        self._thumb_loaded = set()
        self._thumb_item_h = 154
        self._sidebar_user_visible = self._setting_bool("sidebar_visible", True)
        self._sidebar_forced = False
        self._sidebar_auto_hidden = False
        self._searching = False
        self._search_cancel = False
        self._task_proc = None
        self._task_conn = None
        self._task_cancel = None
        self._task_timer = None
        self._task_dialog = None
        self._first_show = True
        self.recent = self._load_recent()
        self.library = _LazyLibraryStore(self.settings)  # فهرس كسول

        # حالة التبويبات: كل مستند مفتوح له حالته الخاصة (صفحة/تكبير/تراجع)
        self._tab_states = [_TabState()]
        self._active_tab = 0
        self._switching_tab = False
        self.dark_mode = self._setting_bool("dark_mode", False)
        self.undo_max_mb = max(8, self._setting_int("undo_max_mb", 64))
        self.undo_max_bytes = self.undo_max_mb * 1024 * 1024

        QPixmapCache.setCacheLimit(32768)  # 32 MB — يقلّل استهلاك الرام
        self.setAcceptDrops(True)
        self.setMinimumSize(820, 560)
        self.resize(1180, 780)

        self._refit_timer = QTimer(self)
        self._refit_timer.setSingleShot(True)
        self._refit_timer.timeout.connect(self._apply_fit)

        self._build_widgets()
        self._build_toolbar()
        self._build_shortcuts()
        self._retranslate()
        self.set_dark_mode(self.dark_mode, persist=False)
        self._restore_state()
        self._show_document(False)
        self._update_title()
        self._update_actions_enabled()

    # ------------------------------------------------------------------
    # إعدادات محفوظة
    # ------------------------------------------------------------------
    def _setting_bool(self, key, default):
        value = self.settings.value(key, default)
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() not in ("false", "0", "", "none")

    def _setting_int(self, key, default):
        try:
            return int(self.settings.value(key, default))
        except (TypeError, ValueError):
            return default

    def _restore_state(self):
        geo = self.settings.value("geometry")
        if geo:
            try:
                self.restoreGeometry(geo)
            except Exception:
                pass
        self.act_sidebar.setChecked(self._sidebar_user_visible)
        self._update_sidebar()

    # ------------------------------------------------------------------
    # التبويبات: حفظ/استرجاع حالة كل مستند
    # ------------------------------------------------------------------
    def _tab_title(self, state):
        name = os.path.basename(state.file_path) if state.file_path else ""
        if not name:
            return i18n.tr("app_title")
        return name + (" •" if state.dirty else "")

    def _store_active_tab(self):
        if not (0 <= self._active_tab < len(self._tab_states)):
            return
        st = self._tab_states[self._active_tab]
        st.doc = self.doc
        st.file_path = self.file_path
        st.dirty = self.dirty
        st.zoom = self.zoom
        st.zoom_mode = self.zoom_mode
        st.password = self._password
        st.search_hits = dict(self.search_hits)
        if hasattr(self, "find_edit"):
            st.search_text = self.find_edit.text()
        if hasattr(self, "act_normalized_search"):
            st.search_normalized = bool(
                self.act_normalized_search.isChecked())
        st.page_sizes = list(self._page_sizes)
        st.page = self.current_page()

    def _sync_active_tab(self):
        self._store_active_tab()
        self._update_tab_titles()

    def _update_tab_titles(self):
        if not hasattr(self, "tab_bar"):
            return
        self.tab_bar.blockSignals(True)
        for i, st in enumerate(self._tab_states[:self.tab_bar.count()]):
            self.tab_bar.setTabText(i, self._tab_title(st))
            if st.file_path:
                self.tab_bar.setTabToolTip(i, st.file_path)
        self.tab_bar.blockSignals(False)

    def _update_tab_strip_visibility(self):
        if not hasattr(self, "tab_strip"):
            return
        self.tab_strip.setVisible(
            bool(self.doc) and self.tab_bar.count() > 0)

    def _restore_tab_state(self, st):
        self._switching_tab = True
        try:
            if hasattr(self, "tab_bar") and 0 <= self._active_tab < self.tab_bar.count():
                self.tab_bar.blockSignals(True)
                self.tab_bar.setCurrentIndex(self._active_tab)
                self.tab_bar.blockSignals(False)
            self.doc = st.doc
            self.file_path = st.file_path
            self.dirty = st.dirty
            self.zoom = st.zoom
            self.zoom_mode = st.zoom_mode
            self._password = st.password
            self.search_hits = dict(st.search_hits)
            self._page_sizes = list(st.page_sizes)
            self._thumb_cache = {}
            # أعد استخدام عناصر الصفحات والصور المصغرة نفسها عند تساوي العدد
            for lbl in self.page_labels:
                lbl.clear()
            self._rebuild_thumb_items()
            if not self.doc:
                self._clear_pages()
            self._show_document(bool(self.doc))
            if self.doc:
                self.page_spin.setRange(1, max(1, self.page_count()))
                self.page_spin.blockSignals(True)
                self.page_spin.setValue(min(st.page + 1, self.page_count()))
                self.page_spin.blockSignals(False)
                self.render_all()
                self.goto_page(st.page)
            else:
                self.page_spin.setRange(1, 1)
                self.page_spin.blockSignals(True)
                self.page_spin.setValue(1)
                self.page_spin.blockSignals(False)
            if hasattr(self, "find_edit"):
                self.find_edit.blockSignals(True)
                self.find_edit.setText(st.search_text)
                self.find_edit.blockSignals(False)
            if hasattr(self, "act_normalized_search"):
                self.act_normalized_search.blockSignals(True)
                self.act_normalized_search.setChecked(
                    bool(st.search_normalized))
                self.act_normalized_search.blockSignals(False)
            self._update_title()
            self._update_page_label()
            self._update_zoom_label()
            self._update_actions_enabled()
            self._update_undo_actions()
            self._update_tab_strip_visibility()
            self._schedule_refit()
        finally:
            self._switching_tab = False

    def _activate_tab(self, index):
        if not (0 <= index < len(self._tab_states)):
            return
        if index == self._active_tab:
            return
        self._store_active_tab()
        self._active_tab = index
        self._restore_tab_state(self._tab_states[index])
        self._reset_edit_state()

    def _on_tab_changed(self, index):
        if self._switching_tab or index < 0 or index == self._active_tab:
            return
        self._activate_tab(index)

    def _add_tab_for_state(self, state, activate=True):
        idx = len(self._tab_states)
        self._tab_states.append(state)
        self.tab_bar.blockSignals(True)
        self.tab_bar.addTab(self._tab_title(state))
        if state.file_path:
            self.tab_bar.setTabToolTip(idx, state.file_path)
        if activate:
            self.tab_bar.setCurrentIndex(idx)
        self.tab_bar.blockSignals(False)
        if activate:
            self._active_tab = idx
        return idx

    def _remove_tab_widget(self, index):
        self.tab_bar.blockSignals(True)
        self.tab_bar.removeTab(index)
        self.tab_bar.blockSignals(False)

    # ------------------------------------------------------------------
    # بناء الواجهة
    # ------------------------------------------------------------------
    def _build_widgets(self):
        self.central = QWidget(self)
        self.central_layout = QVBoxLayout(self.central)
        self.central_layout.setContentsMargins(0, 0, 0, 0)
        self.central_layout.setSpacing(0)

        # شريط التبويبات (يظهر عند وجود مستند مفتوح)
        self.tab_strip = QWidget(self.central)
        self.tab_strip.setObjectName("tabStrip")
        tab_lay = QHBoxLayout(self.tab_strip)
        tab_lay.setContentsMargins(6, 0, 6, 0)
        tab_lay.setSpacing(2)
        self.tab_bar = QTabBar(self.tab_strip)
        self.tab_bar.setObjectName("docTabs")
        self.tab_bar.setExpanding(False)
        self.tab_bar.setMovable(False)
        self.tab_bar.setTabsClosable(True)
        self.tab_bar.setDocumentMode(True)
        self.tab_bar.setElideMode(Qt.ElideMiddle)
        self.tab_bar.setUsesScrollButtons(True)
        self.tab_bar.currentChanged.connect(self._on_tab_changed)
        self.tab_bar.tabCloseRequested.connect(self.close_tab)
        self.new_tab_btn = QToolButton(self.tab_strip)
        self.new_tab_btn.setObjectName("newTab")
        self.new_tab_btn.setIcon(theme_icon("plus", 18))
        self.new_tab_btn.setIconSize(QSize(18, 18))
        self.new_tab_btn.setToolTip(i18n.tr("tab_new"))
        self.new_tab_btn.clicked.connect(
            lambda *a: self.open_file(new_tab=True))
        tab_lay.addWidget(self.tab_bar, 0)
        tab_lay.addWidget(self.new_tab_btn, 0)
        tab_lay.addStretch(1)
        self.tab_strip.hide()
        self.central_layout.addWidget(self.tab_strip)

        self.splitter = QSplitter(Qt.Horizontal, self.central)
        self.central_layout.addWidget(self.splitter, 1)
        self.setCentralWidget(self.central)

        # لوحة الصور المصغرة (تظهر فقط عند فتح ملف)
        self.thumb_list = QListWidget(self)
        self.thumb_list.setObjectName("sidebar")
        self.thumb_list.setIconSize(QSize(THUMB_WIDTH, 140))
        self.thumb_list.setFixedWidth(146)
        self.thumb_list.setUniformItemSizes(True)
        self.thumb_list.setSpacing(2)
        self.thumb_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.thumb_list.currentRowChanged.connect(self._goto_row)
        self.thumb_list.verticalScrollBar().valueChanged.connect(
            self._on_thumb_scroll)
        self.thumb_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.thumb_list.customContextMenuRequested.connect(
            self._thumb_context_menu)
        self.splitter.addWidget(self.thumb_list)

        # منطقة العرض
        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setAlignment(Qt.AlignHCenter)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.canvas = QWidget(self)
        self.canvas.setObjectName("canvas")
        self.canvas_layout = QVBoxLayout(self.canvas)
        self.canvas_layout.setContentsMargins(18, 18, 18, 18)
        self.canvas_layout.setSpacing(16)

        self.home = HomeWidget({
            "open": self.open_file,
            "images": self.images_to_pdf,
            "merge": self.merge_files,
            "guide": self.show_guide,
            "recent": self._open_recent,
        }, self.canvas)
        self.canvas_layout.addWidget(self.home)
        self.canvas_layout.addStretch(1)

        self.scroll.setWidget(self.canvas)
        self.scroll.verticalScrollBar().valueChanged.connect(
            self._on_scroll_changed)
        # تكبير بعجلة الفأرة مع Ctrl (حتى فوق الصفحة أو الهامش)
        self.scroll.viewport().installEventFilter(self)
        self.canvas.installEventFilter(self)
        self.splitter.addWidget(self.scroll)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([146, 1034])
        self.splitter.setCollapsible(0, True)

        # شريط الحالة
        self.status = QStatusBar(self)
        self.setStatusBar(self.status)
        self.page_label = QLabel(self)
        self.zoom_label = QLabel(self)
        self.status.addPermanentWidget(self.page_label)
        self.status.addPermanentWidget(self.zoom_label)
        self.status.showMessage(i18n.tr("status_ready"), 4000)

    def _build_toolbar(self):
        toolbar = QToolBar(self)
        toolbar.setObjectName("mainToolBar")
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        toolbar.setIconSize(QSize(26, 26))
        self.addToolBar(Qt.TopToolBarArea, toolbar)
        self.toolbar = toolbar
        self._toolbar_texts = []
        self._main_doc_actions = []
        self._main_separators = []

        def add(icon_name, text_key, slot, checkable=False, needs_doc=True,
                mirror=False):
            act = QAction(theme_icon(icon_name, 26, None, mirror),
                          i18n.tr(text_key), self)
            act.setProperty("icon_name", icon_name)
            act.setProperty("icon_mirror", bool(mirror))
            act.setCheckable(checkable)
            act.triggered.connect(lambda *a, s=slot: s())
            if needs_doc:
                act.setData("doc")
            toolbar.addAction(act)
            self._toolbar_texts.append((act, text_key))
            return act

        def separator():
            sep = toolbar.addSeparator()
            self._main_separators.append(sep)
            return sep

        self.act_open = add("open", "open", self.open_file, needs_doc=False)
        self.act_library = add("library", "library", self.show_library,
                               needs_doc=False)
        self.act_save = add("save", "save", self.save)

        separator()
        self.act_zoom_in = add("zoom_in", "zoom_in", self.zoom_in)
        self.act_zoom_out = add("zoom_out", "zoom_out", self.zoom_out)
        self.act_fit_width = add("fit_width", "fit_width", self.fit_width)
        self.act_fit_page = add("fit_page", "fit_page", self.fit_page)

        separator()
        self.act_prev = add("prev", "prev_page",
                            lambda: self.goto_page(self.current_page() - 1),
                            mirror=i18n.is_rtl())
        self.page_spin = QSpinBox(self)
        self.page_spin.setRange(1, 1)
        self.page_spin.setFixedWidth(54)
        self.page_spin.setAlignment(Qt.AlignCenter)
        self.page_spin.setKeyboardTracking(False)
        self.page_spin.valueChanged.connect(self._spin_goto)
        self._page_spin_action = toolbar.addWidget(self.page_spin)
        self.page_total_label = QLabel(self)
        self.page_total_label.setMinimumWidth(28)
        self._page_total_action = toolbar.addWidget(self.page_total_label)
        self.act_next = add("next", "next_page",
                            lambda: self.goto_page(self.current_page() + 1),
                            mirror=i18n.is_rtl())

        separator()
        self.find_edit = QLineEdit(self)
        self.find_edit.setFixedWidth(190)
        self.find_edit.setClearButtonEnabled(True)
        self.find_edit.setPlaceholderText(i18n.tr("find"))
        self.find_edit.returnPressed.connect(self.do_search)
        self._find_action = toolbar.addWidget(self.find_edit)

        self.act_normalized_search = QAction(
            i18n.tr("search_normalized"), self)
        self.act_normalized_search.setCheckable(True)
        self.act_normalized_search.setToolTip(
            i18n.tr("search_normalized_hint"))
        self.act_normalized_search.setData("doc")
        self.act_normalized_search.toggled.connect(
            self._on_search_mode_toggled)
        self._find_norm_action = toolbar.addAction(
            self.act_normalized_search)

        separator()
        self.act_sidebar = QAction(theme_icon("sidebar", 26), "", self)
        self.act_sidebar.setProperty("icon_name", "sidebar")
        self.act_sidebar.setCheckable(True)
        self.act_sidebar.setChecked(self._sidebar_user_visible)
        self.act_sidebar.setToolTip(i18n.tr("sidebar_toggle"))
        self.act_sidebar.setData("doc")
        self.act_sidebar.triggered.connect(
            lambda *a: self._toggle_sidebar(self.act_sidebar.isChecked()))
        toolbar.addAction(self.act_sidebar)

        self.act_guide = add("guide", "guide_short", self.show_guide,
                             needs_doc=False)

        self._main_doc_actions = [
            self.act_save, self.act_zoom_in, self.act_zoom_out,
            self.act_fit_width, self.act_fit_page, self.act_prev,
            self.act_next, self.act_sidebar, self.act_normalized_search,
        ]

        # ---------- شريط أدوات الرسم (يظهر عند فتح ملف) ----------
        tools = QToolBar(self)
        tools.setObjectName("toolsToolBar")
        tools.setMovable(False)
        tools.setFloatable(False)
        tools.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        tools.setIconSize(QSize(26, 26))
        self.addToolBarBreak(Qt.TopToolBarArea)
        self.addToolBar(Qt.TopToolBarArea, tools)
        self.tools_bar = tools

        self.annot_group = QActionGroup(self)
        self.annot_group.setExclusive(True)
        self.tool_actions = {}
        for mode in TOOL_MODES:
            key = TOOL_KEYS[mode]
            act = QAction(theme_icon(mode, 26), i18n.tr(key), self)
            act.setProperty("icon_name", mode)
            act.setCheckable(True)
            act.setData("doc")
            act.triggered.connect(lambda *a, m=mode: self.set_tool(m))
            self.annot_group.addAction(act)
            tools.addAction(act)
            self._toolbar_texts.append((act, key))
            self.tool_actions[mode] = act

        tools.addSeparator()

        # قائمة الصفحة
        self.page_menu_btn = QToolButton(self)
        self.page_menu_btn.setPopupMode(QToolButton.InstantPopup)
        self.page_menu_btn.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        self.page_menu_btn.setIcon(theme_icon("page", 26))
        self.page_menu_btn.setMenu(QMenu(self.page_menu_btn))
        tools.addWidget(self.page_menu_btn)
        self.page_menu = self.page_menu_btn.menu()

        # قائمة أدوات الملف
        self.file_menu_btn = QToolButton(self)
        self.file_menu_btn.setPopupMode(QToolButton.InstantPopup)
        self.file_menu_btn.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        self.file_menu_btn.setIcon(theme_icon("sliders", 26))
        self.file_menu_btn.setMenu(QMenu(self.file_menu_btn))
        tools.addWidget(self.file_menu_btn)
        self.file_menu = self.file_menu_btn.menu()

        tools.addSeparator()
        act = QAction(theme_icon("close", 26), i18n.tr("close_file"), self)
        act.setProperty("icon_name", "close")
        act.setData("doc")
        act.triggered.connect(lambda *a: self.close_file())
        tools.addAction(act)
        self._toolbar_texts.append((act, "close_file"))

        self.set_tool("select")

    def _build_shortcuts(self):
        self.act_focus_find = QAction(self)
        self.act_focus_find.setShortcut(QKeySequence("Ctrl+F"))
        self.act_focus_find.triggered.connect(self._focus_search)
        self.addAction(self.act_focus_find)

        self.act_escape = QAction(self)
        self.act_escape.setShortcut(QKeySequence("Escape"))
        self.act_escape.triggered.connect(lambda *a: self.set_tool("pointer"))
        self.addAction(self.act_escape)

        # التنقل بين التبويبات
        for seq, delta in (("Ctrl+Tab", 1), ("Ctrl+Shift+Tab", -1)):
            act = QAction(self)
            act.setShortcut(QKeySequence(seq))
            act.triggered.connect(
                lambda *a, d=delta: self._cycle_tab(d))
            self.addAction(act)

    def _cycle_tab(self, delta):
        count = self.tab_bar.count()
        if count < 2:
            return
        self.tab_bar.setCurrentIndex(
            (self._active_tab + int(delta)) % count)

    # ------------------------------------------------------------------
    # القوائم
    # ------------------------------------------------------------------
    def _menu_action(self, menu, key, slot, icon_name=None,
                     shortcut=None, needs_doc=False, needs_file=False,
                     checkable=False, checked=False):
        if icon_name:
            act = QAction(theme_icon(icon_name), i18n.tr(key), menu)
            act.setProperty("icon_name", icon_name)
        else:
            act = QAction(i18n.tr(key), menu)
        if shortcut is not None:
            act.setShortcut(shortcut)
        act.setCheckable(checkable)
        if checkable:
            act.setChecked(checked)
        if needs_doc:
            act.setData("doc")
        elif needs_file:
            act.setData("file")
        act.triggered.connect(lambda *a, s=slot: s())
        menu.addAction(act)
        return act

    def _build_menus(self):
        bar = self.menuBar()
        bar.clear()

        # --- ملف ---
        m_file = bar.addMenu(i18n.tr("file_menu"))
        self._menu_action(m_file, "open", self.open_file, "open",
                          QKeySequence.Open)
        self._menu_action(m_file, "tab_new",
                          lambda: self.open_file(new_tab=True), "open",
                          QKeySequence("Ctrl+T"))
        self._menu_action(m_file, "library", self.show_library, "library",
                          QKeySequence("Ctrl+L"))
        self.recent_menu = m_file.addMenu(theme_icon("recent"),
                                          i18n.tr("open_recent"))
        self._rebuild_recent_menu()
        m_file.addSeparator()
        self._menu_action(m_file, "save", self.save, "save",
                          QKeySequence.Save, needs_doc=True)
        self._menu_action(m_file, "save_as", self.save_as, "save",
                          QKeySequence.SaveAs, needs_doc=True)
        self._menu_action(m_file, "close_file", self.close_file, "close",
                          QKeySequence("Ctrl+W"), needs_doc=True)
        m_file.addSeparator()
        self._menu_action(m_file, "export_images", self.export_images,
                          "images", needs_file=True)
        self._menu_action(m_file, "export_text", self.export_text, "text",
                          needs_file=True)
        act_word = self._menu_action(
            m_file, "export_word", self.export_word, "export",
            needs_file=True)
        act_word.setToolTip(i18n.tr("export_word_hint"))
        act_excel = self._menu_action(
            m_file, "export_excel", self.export_excel, "export",
            needs_file=True)
        act_excel.setToolTip(i18n.tr("export_excel_hint"))
        self._menu_action(m_file, "images_to_pdf", self.images_to_pdf, "images")
        m_file.addSeparator()
        self._menu_action(m_file, "exit", self.close, "close",
                          QKeySequence("Ctrl+Q"))

        # --- تحرير ---
        m_edit = bar.addMenu(i18n.tr("edit_menu"))
        self.act_undo = self._menu_action(
            m_edit, "undo", self.undo, None, QKeySequence("Ctrl+Z"),
            needs_doc=True)
        self.act_redo = self._menu_action(
            m_edit, "redo", self.redo, None, QKeySequence("Ctrl+Y"),
            needs_doc=True)
        self.act_redo.setShortcuts([QKeySequence("Ctrl+Y"),
                                    QKeySequence("Ctrl+Shift+Z")])
        self._menu_action(m_edit, "undo_memory",
                          self.configure_undo_memory)
        m_edit.addSeparator()
        self._menu_action(m_edit, "insert_pages", self.insert_pages, "page",
                          needs_doc=True)
        self._menu_action(m_edit, "delete_page", self.delete_page, "delete",
                          needs_doc=True)
        self._menu_action(m_edit, "move_page_up",
                          lambda: self.move_page(-1), "prev", needs_doc=True)
        self._menu_action(m_edit, "move_page_down",
                          lambda: self.move_page(1), "next", needs_doc=True)
        self._menu_action(m_edit, "duplicate_page", self.duplicate_page,
                          "page", needs_doc=True)
        self._menu_action(m_edit, "insert_blank_page",
                          self.insert_blank_page, "page", needs_doc=True)
        self._menu_action(m_edit, "extract_page",
                          self.extract_current_page, "export", needs_doc=True)
        self._menu_action(m_edit, "rotate_cw", lambda: self.rotate_page(90),
                          "rotate", needs_doc=True)
        self._menu_action(m_edit, "rotate_ccw", lambda: self.rotate_page(-90),
                          "rotate", needs_doc=True)
        m_edit.addSeparator()
        self._menu_action(m_edit, "tool_select",
                          lambda: self.set_tool("select"), "pointer",
                          needs_doc=True)
        self._menu_action(m_edit, "clear_selection",
                          self.clear_edit_selection, "close", needs_doc=True)
        m_edit.addSeparator()
        self._menu_action(m_edit, "forms", self.fill_forms, "text",
                          needs_doc=True)
        m_edit.addSeparator()
        self.act_settings = self._menu_action(
            m_edit, "settings_menu", self.show_settings, "sliders",
            QKeySequence("Ctrl+,"))

        # --- أدوات ---
        m_tools = bar.addMenu(i18n.tr("tools_menu"))
        self._menu_action(m_tools, "library", self.show_library, "library")
        m_tools.addSeparator()
        self._menu_action(m_tools, "merge", self.merge_files, "merge")
        self._menu_action(m_tools, "split", self.split_file, "split",
                          needs_file=True)
        self._menu_action(m_tools, "compress", self.compress_file, "compress",
                          needs_file=True)
        self._menu_action(m_tools, "protect", self.protect_file, "protect",
                          needs_file=True)
        self._menu_action(m_tools, "unlock", self.unlock_file, "unlock",
                          needs_file=True)
        self._menu_action(m_tools, "ocr", self.run_ocr, "text",
                          needs_file=True)
        self._menu_action(m_tools, "ocr_manager",
                          self.manage_ocr_languages, "text")

        # --- عرض ---
        m_view = bar.addMenu(i18n.tr("view_menu"))
        self._menu_action(m_view, "zoom_in", self.zoom_in, "zoom_in",
                          QKeySequence.ZoomIn, needs_doc=True)
        self._menu_action(m_view, "zoom_out", self.zoom_out, "zoom_out",
                          QKeySequence.ZoomOut, needs_doc=True)
        self._menu_action(m_view, "fit_width", self.fit_width, "fit_width",
                          QKeySequence("Ctrl+1"), needs_doc=True)
        self._menu_action(m_view, "fit_page", self.fit_page, "fit_page",
                          QKeySequence("Ctrl+0"), needs_doc=True)
        m_view.addSeparator()
        self._menu_action(m_view, "first_page", lambda: self.goto_page(0),
                          "first", QKeySequence("Ctrl+Home"), needs_doc=True)
        self._menu_action(m_view, "prev_page",
                          lambda: self.goto_page(self.current_page() - 1),
                          "prev", QKeySequence.MoveToPreviousPage,
                          needs_doc=True)
        self._menu_action(m_view, "next_page",
                          lambda: self.goto_page(self.current_page() + 1),
                          "next", QKeySequence.MoveToNextPage,
                          needs_doc=True)
        self._menu_action(m_view, "last_page",
                          lambda: self.goto_page(self.page_count() - 1),
                          "last", QKeySequence("Ctrl+End"),
                          needs_doc=True)
        m_view.addSeparator()
        act = QAction(theme_icon("sidebar"), i18n.tr("sidebar_toggle"), m_view)
        act.setCheckable(True)
        act.setChecked(self._sidebar_user_visible)
        act.setData("doc")
        act.triggered.connect(lambda checked=False: self._toggle_sidebar(checked))
        m_view.addAction(act)
        self.act_sidebar_menu = act
        m_view.addSeparator()
        self.act_dark = self._menu_action(
            m_view, "dark_mode", self._toggle_dark, "star",
            checkable=True, checked=self.dark_mode)

        # --- اللغة ---
        m_lang = bar.addMenu(i18n.tr("language_menu"))
        self.lang_actions = {}
        for code in i18n.available_languages():
            name, _rtl = i18n.LANGUAGES[code]
            act = m_lang.addAction(name)
            act.setCheckable(True)
            act.setChecked(code == i18n.get_language())
            act.triggered.connect(
                lambda _checked=False, c=code: self.change_language(c))
            self.lang_actions[code] = act

        # --- مساعدة ---
        m_help = bar.addMenu(i18n.tr("help_menu"))
        self._menu_action(m_help, "guide", self.show_guide, "guide",
                          QKeySequence("F1"))
        self._menu_action(m_help, "about", self.show_about, "help")

    def _rebuild_recent_menu(self):
        if not hasattr(self, "recent_menu"):
            return
        self.recent_menu.clear()
        valid = [p for p in self.recent if os.path.exists(p)]
        if not valid:
            empty = self.recent_menu.addAction(i18n.tr("home_no_recent"))
            empty.setEnabled(False)
            return
        for path in valid[:5]:
            act = self.recent_menu.addAction(
                theme_icon("page"), os.path.basename(path))
            act.setToolTip(path)
            act.triggered.connect(
                lambda *a, p=path: self._open_recent(p))
        self.recent_menu.addSeparator()
        clear = self.recent_menu.addAction(i18n.tr("clear_recent"))
        clear.triggered.connect(lambda *a: self._clear_recent())

    def _fill_page_menu(self):
        self.page_menu.clear()
        for key, icon_name, slot in (
            ("rotate_cw", "rotate", lambda: self.rotate_page(90)),
            ("rotate_ccw", "rotate", lambda: self.rotate_page(-90)),
            ("move_page_up", "prev", lambda: self.move_page(-1)),
            ("move_page_down", "next", lambda: self.move_page(1)),
            ("duplicate_page", "page", self.duplicate_page),
            ("insert_blank_page", "page", self.insert_blank_page),
            ("delete_page", "delete", self.delete_page),
            ("insert_pages", "page", self.insert_pages),
            ("extract_page", "export", self.extract_current_page),
        ):
            act = QAction(theme_icon(icon_name), i18n.tr(key), self.page_menu)
            act.setProperty("icon_name", icon_name)
            act.setData("doc")
            act.triggered.connect(lambda *a, s=slot: s())
            self.page_menu.addAction(act)
        self.page_menu_btn.setText(i18n.tr("page_tools"))

    def _fill_file_menu(self):
        self.file_menu.clear()
        entries = (
            ("merge", "merge", self.merge_files, None),
            ("split", "split", self.split_file, "file"),
            ("compress", "compress", self.compress_file, "file"),
            ("protect", "protect", self.protect_file, "file"),
            ("unlock", "unlock", self.unlock_file, "file"),
            ("ocr", "text", self.run_ocr, "file"),
            ("export_images", "images", self.export_images, "file"),
            ("export_word", "export", self.export_word, "file"),
        )
        hints = {
            "export_word": "export_word_hint",
            "ocr": "ocr_offline",
        }
        for key, icon_name, slot, req in entries:
            act = QAction(theme_icon(icon_name), i18n.tr(key), self.file_menu)
            act.setProperty("icon_name", icon_name)
            if req:
                act.setData(req)
            if key in hints:
                act.setToolTip(i18n.tr(hints[key]))
            act.triggered.connect(lambda *a, s=slot: s())
            self.file_menu.addAction(act)
        self.file_menu_btn.setText(i18n.tr("file_tools"))

    # ------------------------------------------------------------------
    # تحديث النصوص بعد تغيير اللغة
    # ------------------------------------------------------------------
    def _retranslate(self):
        self._build_menus()
        self._fill_page_menu()
        self._fill_file_menu()
        for act, key in self._toolbar_texts:
            if key:
                act.setText(i18n.tr(key))
        self.act_sidebar.setToolTip(i18n.tr("sidebar_toggle"))
        self.find_edit.setPlaceholderText(i18n.tr("find"))
        self.find_edit.setToolTip(i18n.tr("find"))
        self.act_normalized_search.setText(i18n.tr("search_normalized"))
        self.act_normalized_search.setToolTip(
            i18n.tr("search_normalized_hint"))
        sign_act = getattr(self, "tool_actions", {}).get("sign")
        if sign_act is not None:
            sign_act.setToolTip(i18n.tr("signature_hint"))
        self.page_menu_btn.setToolTip(i18n.tr("page_tools"))
        self.file_menu_btn.setToolTip(i18n.tr("file_tools"))
        self.new_tab_btn.setToolTip(i18n.tr("tab_new"))
        if getattr(self, "act_dark", None) is not None:
            self.act_dark.setChecked(self.dark_mode)
        self.home.retranslate()
        self.home.reflow(self.scroll.viewport().width())
        self._update_title()
        if self.doc:
            self.page_spin.setRange(1, self.page_count())
            self.page_spin.blockSignals(True)
            self.page_spin.setValue(self.current_page() + 1)
            self.page_spin.blockSignals(False)
        self._update_page_label()
        self._update_zoom_label()
        self._update_actions_enabled()
        self._update_tab_titles()
        self._update_undo_actions()

    # ------------------------------------------------------------------
    # أدوات مساعدة
    # ------------------------------------------------------------------
    def page_count(self):
        return self.doc.page_count if self.doc else 0

    def current_page(self):
        if not self.doc or self.page_count() == 0:
            return 0
        return min(max(1, self.page_spin.value()), self.page_count()) - 1

    def _page_status_text(self):
        if not self.doc:
            return ""
        return i18n.tr("page_status").format(
            self.page_spin.value(), self.page_count())

    def _update_page_label(self):
        if hasattr(self, "page_label"):
            self.page_label.setText(self._page_status_text())
        if hasattr(self, "page_total_label"):
            self.page_total_label.setText(
                "/ %d" % self.page_count() if self.doc else "")

    def _update_zoom_label(self):
        if hasattr(self, "zoom_label"):
            self.zoom_label.setText("%d%%" % int(round(self.zoom * 100)))

    def _update_title(self):
        name = os.path.basename(self.file_path) if self.file_path else ""
        star = " •" if self.dirty else ""
        self.setWindowTitle(
            f"{name}{star} — {i18n.tr('app_title')}" if name
            else i18n.tr("app_title"))

    def _update_actions_enabled(self):
        has_doc = self.doc is not None
        has_file = bool(has_doc and self.file_path
                        and os.path.exists(self.file_path))
        for act in self.findChildren(QAction):
            req = act.data()
            if req == "doc":
                act.setEnabled(has_doc)
            elif req == "file":
                act.setEnabled(has_file)
        for attr in ("page_spin", "find_edit", "act_sidebar",
                     "act_focus_find", "act_normalized_search"):
            widget = getattr(self, attr, None)
            if widget is not None:
                widget.setEnabled(has_doc)
        if hasattr(self, "toolbar"):
            for mode, act in getattr(self, "tool_actions", {}).items():
                act.setEnabled(has_doc)
        self._update_undo_actions()

    def _need_doc(self):
        if not self.doc:
            QMessageBox.information(self, i18n.tr("app_title"),
                                    i18n.tr("no_document"))
        return bool(self.doc)

    def _need_file(self):
        """للعمليات التي تقرأ الملف من القرص (يجب أن يكون محفوظاً)"""
        if not self._need_doc():
            return False
        if not self.file_path or not os.path.exists(self.file_path):
            QMessageBox.information(self, i18n.tr("app_title"),
                                    i18n.tr("need_save_first"))
            return False
        return True

    def _reset_edit_state(self):
        """Drop cached page objects when the document geometry changes."""
        self.edit_selection.clear()
        self._edit_models = {}
        self.edit_command_stack.clear()
        for lbl in getattr(self, "page_labels", []):
            lbl.update()

    def _mark_dirty(self):
        self._edit_models.clear()
        self.dirty = True
        # أي تعديل يبطل نتائج البحث المحفوظة (منع نتائج قديمة عند إعادة البحث)
        self.search_hits = {}
        if 0 <= self._active_tab < len(self._tab_states):
            self._tab_states[self._active_tab].search_hits = {}
        if 0 <= self._active_tab < len(self._tab_states):
            self._tab_states[self._active_tab].dirty = True
        self._update_title()
        self._update_tab_titles()

    def _info(self, key):
        """رسالة نجاح غير مقيّدة بنافذة (أسهل للأطفال وأقل إزعاجاً)"""
        self.status.showMessage(i18n.tr(key), 5000)

    def _error(self, detail=""):
        try:
            from . import error_log
            error_log.log_error(detail or "unknown error")
        except Exception:
            pass
        QMessageBox.critical(self, i18n.tr("error_title"),
                             detail or i18n.tr("error_title"))

    @contextmanager
    def _busy(self, label=""):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        if label:
            self.status.showMessage(label)
        try:
            yield
        finally:
            QApplication.restoreOverrideCursor()
            self.status.clearMessage()

    def _run_task(self, label, target, args, on_success):
        """يشغّل عملية PDF ثقيلة في عملية منفصلة (multiprocessing)."""
        if self._task_proc is not None:
            return
        try:
            proc, conn, cancel = proc_tasks.start_process(target, args)
        except Exception as exc:
            self._error(str(exc))
            return
        dlg = QProgressDialog(label, i18n.tr("cancel"), 0, 0, self)
        dlg.setWindowTitle(i18n.tr("app_title"))
        dlg.setWindowModality(Qt.ApplicationModal)
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        dlg.canceled.connect(cancel.set)
        dlg.rejected.connect(cancel.set)
        dlg.show()
        timer = QTimer(self)
        timer.setInterval(100)
        self._task_proc = proc
        self._task_conn = conn
        self._task_cancel = cancel
        self._task_timer = timer
        self._task_dialog = dlg

        def finish():
            if proc.is_alive():
                proc.join(1)
            if proc.is_alive():
                proc.terminate()
                proc.join(1)
            try:
                conn.close()
            except Exception:
                pass
            timer.stop()
            timer.deleteLater()
            # إغلاق الحوار برمجياً يجب ألا يبدو كإلغاء من المستخدم
            # (QProgressDialog.close() يبث canceled فيُسكت رسالة خطأ العامل).
            dlg.blockSignals(True)
            dlg.close()
            dlg.deleteLater()
            self._task_proc = None
            self._task_conn = None
            self._task_cancel = None
            self._task_timer = None
            self._task_dialog = None

        def poll():
            if self._task_proc is not proc:
                return
            try:
                ready = conn.poll()
            except Exception:
                ready = False
            if ready:
                try:
                    ok, payload = conn.recv()
                except Exception as exc:
                    finish()
                    if not cancel.is_set():
                        self._error(str(exc) or i18n.tr("error_title"))
                    return
                finish()
                if ok:
                    try:
                        on_success(payload)
                    except Exception as exc:
                        self._error(str(exc))
                elif not cancel.is_set() and payload != "cancelled":
                    self._error(str(payload))
                return
            if not proc.is_alive():
                finish()
                if not cancel.is_set():
                    self._error(i18n.tr("error_title"))

        timer.timeout.connect(poll)
        timer.start()

    def _dialog_dir(self):
        return self.settings.value("last_dir", "")

    def _remember_dir(self, path):
        if path:
            self.settings.setValue("last_dir", os.path.dirname(path))

    def _out_save_path(self, suggest="output.pdf"):
        path, _ = QFileDialog.getSaveFileName(
            self, i18n.tr("output_pdf"),
            os.path.join(self._dialog_dir(), suggest), PDF_FILTER)
        if path:
            self._remember_dir(path)
        return path

    def _out_folder(self):
        path = QFileDialog.getExistingDirectory(
            self, i18n.tr("output_folder"), self._dialog_dir())
        if path:
            self._remember_dir(path)
        return path

    # ------------------------------------------------------------------
    # ملفات حديثة
    # ------------------------------------------------------------------
    def _load_recent(self):
        value = self.settings.value("recent_files", [])
        if isinstance(value, str):
            value = [value]
        if not value:
            return []
        return [str(p) for p in value if p][:RECENT_MAX]

    def _add_recent(self, path):
        path = os.path.abspath(path)
        seen = set()
        ordered = []
        for item in [path] + list(self.recent):
            key = os.path.normcase(os.path.abspath(item))
            if key in seen:
                continue
            seen.add(key)
            ordered.append(item)
        self.recent = ordered[:RECENT_MAX]
        self.settings.setValue("recent_files", self.recent)
        self._rebuild_recent_menu()
        self.home.set_recent(self.recent)

    def _clear_recent(self):
        self.recent = []
        self.settings.setValue("recent_files", [])
        self._rebuild_recent_menu()
        self.home.set_recent([])

    def _open_recent(self, path):
        if not os.path.exists(path):
            self._error(i18n.tr("recent_missing"))
            self.recent = [p for p in self.recent if p != path]
            self.settings.setValue("recent_files", self.recent)
            self._rebuild_recent_menu()
            return
        self.load_file(path, new_tab=True)

    # ------------------------------------------------------------------
    # فتح / حفظ / إغلاق
    # ------------------------------------------------------------------
    def _confirm_discard(self):
        if not self.dirty:
            return True
        ret = QMessageBox.question(
            self, i18n.tr("unsaved_title"), i18n.tr("unsaved_text"),
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if ret == QMessageBox.Save:
            self.save()
            return not self.dirty
        return ret == QMessageBox.Discard

    def open_file(self, new_tab=True):
        paths, _ = QFileDialog.getOpenFileNames(
            self, i18n.tr("open"), self._dialog_dir(), PDF_FILTER)
        for i, path in enumerate(paths):
            use_new = (new_tab if i == 0 else True)
            if not self.load_file(path, new_tab=use_new):
                break

    def load_file(self, path, new_tab=False):
        if not path or not os.path.exists(path):
            self._error(i18n.tr("recent_missing"))
            return False
        if not new_tab and self.doc is not None and not self._confirm_discard():
            return False
        try:
            doc = fitz.open(path)
        except Exception as e:
            self._error(str(e))
            return False

        # كلمة المرور
        password = None
        while doc.needs_pass:
            pw, ok = QInputDialog.getText(
                self, i18n.tr("app_title"), i18n.tr("enter_password"),
                QLineEdit.Password)
            if not ok:
                doc.close()
                return False
            if doc.authenticate(pw):
                password = pw
                break
            QMessageBox.warning(self, i18n.tr("app_title"),
                                i18n.tr("wrong_password"))

        # افتح في تبويب جديد إن طُلب وكان هناك مستند مفتوح
        if new_tab and self.doc is not None:
            self._store_active_tab()
            st = _TabState(doc, path, password)
            self._add_tab_for_state(st, activate=True)
            self._active_tab = len(self._tab_states) - 1
        else:
            st = self._tab_states[self._active_tab]
            old = self.doc
            if old is not None and old is not doc:
                try:
                    old.close()
                except Exception:
                    pass
            st.reset(doc, path, password)
            if self.tab_bar.count() == 0:
                self.tab_bar.blockSignals(True)
                self.tab_bar.addTab(self._tab_title(st))
                self.tab_bar.blockSignals(False)
            else:
                self._update_tab_titles()

        self.doc = doc
        self.file_path = path
        self._reset_edit_state()
        self.dirty = False
        self.search_hits = {}
        self.sign_path = None
        self._password = password
        self.zoom_mode = "fit_width"
        self._remember_dir(path)

        self._clear_pages()
        self._cache_page_sizes()
        self._rebuild_thumb_items()
        if hasattr(self, "find_edit"):
            self.find_edit.clear()
        if hasattr(self, "act_normalized_search"):
            self.act_normalized_search.blockSignals(True)
            self.act_normalized_search.setChecked(False)
            self.act_normalized_search.blockSignals(False)
        self._update_title()
        self._show_document(True)
        self.page_spin.setRange(1, max(1, self.page_count()))
        self.page_spin.blockSignals(True)
        self.page_spin.setValue(1)
        self.page_spin.blockSignals(False)
        self.zoom = self._compute_fit_width()
        self.render_all()
        if self.page_count():
            self.goto_page(0)
        self._add_recent(path)

        st.doc = doc
        st.file_path = path
        st.dirty = False
        st.zoom = self.zoom
        st.zoom_mode = self.zoom_mode
        st.search_hits = {}
        st.search_text = ""
        st.search_normalized = False
        st.page_sizes = list(self._page_sizes)
        st.page = 0
        st.undo = []
        st.redo = []
        st.undo_bytes = 0
        st.redo_bytes = 0
        self._update_tab_titles()
        self._update_tab_strip_visibility()
        self._update_undo_actions()

        self._update_page_label()
        self._update_zoom_label()
        self._update_actions_enabled()
        self.status.showMessage(i18n.tr("status_ready"), 3500)
        self._schedule_refit()
        # ملاءمة دقيقة بعد أن يستقر التخطيط (شريط الصفحات المصغّرة/أشرطة التمرير)
        QTimer.singleShot(0, self._apply_fit)
        return True

    def _open_saved(self, path):
        """فتح ملف محفوظ مع إعادة توثيق كلمة المرور (حتى كلمة فارغة)."""
        with pdf_ops.FITZ_LOCK:
            doc = fitz.open(path)
        if doc.needs_pass:
            if self._password is None or not doc.authenticate(self._password):
                doc.close()
                raise PermissionError("saved file requires a password")
        return doc

    def _reopen_saved(self):
        """إعادة فتح الملف الحالي بعد الحفظ مع إعادة توثيق كلمة المرور."""
        return self._open_saved(self.file_path)

    def _doc_is_signed(self):
        try:
            return bool(self.doc and pdf_ops.pdf_has_signature(self.doc))
        except Exception:
            return False

    @staticmethod
    def _same_prefix(path_a, path_b, size):
        try:
            with open(path_a, "rb") as fa, open(path_b, "rb") as fb:
                left = size
                while left > 0:
                    chunk = fa.read(min(1 << 20, left))
                    if not chunk or fb.read(len(chunk)) != chunk:
                        return False
                    left -= len(chunk)
            return True
        except OSError:
            return False

    def _save_signed_incremental_atomic(self, dest):
        """حفظ تزايدي على نسخة مؤقتة ثم استبدال الأصل بعد التحقق.

        لا يُلمس الملف الأصلي حتى ينجح الحفظ والتحقق. عند أي فشل يُعاد
        فتح الأصل ويبقى كما هو.
        """
        folder = os.path.dirname(dest) or os.getcwd()
        tmp = os.path.join(folder, "." + os.path.basename(dest) + ".ajouby_inc_tmp")
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
            shutil.copyfile(dest, tmp)
            original_size = os.path.getsize(dest)
            before_count = pdf_ops.pdf_signature_count(self.doc)
            before_signed = pdf_ops.pdf_has_signature(self.doc)
            old_name = self.doc.name
            try:
                self.doc._name = tmp
                with pdf_ops.FITZ_LOCK:
                    self.doc.save(tmp, incremental=True,
                                  encryption=fitz.PDF_ENCRYPT_KEEP)
            finally:
                self.doc._name = old_name

            # تحقق: الملف المؤقت سليم، بايتات الأصل لم تتغير، والتوقيعات باقية.
            check = self._open_saved(tmp)
            try:
                if check.page_count <= 0:
                    raise ValueError("saved document is empty")
                after_count = pdf_ops.pdf_signature_count(check)
                if before_count and after_count < before_count:
                    raise ValueError("signature lost during incremental save")
                if before_signed and not pdf_ops.pdf_has_signature(check):
                    raise ValueError("signature not detected after save")
            finally:
                check.close()
            if not self._same_prefix(dest, tmp, original_size):
                raise ValueError("incremental save changed original bytes")

            with pdf_ops.FITZ_LOCK:
                self.doc.close()
            try:
                os.replace(tmp, dest)
            except Exception:
                self.doc = self._reopen_saved()
                if 0 <= self._active_tab < len(self._tab_states):
                    self._tab_states[self._active_tab].doc = self.doc
                raise
            self.file_path = dest
            self.doc = self._open_saved(dest)
            return True
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass

    def _save_document_to(self, dest):
        """حفظ ذرّي: ملف مؤقت ثم استبدال، مع الحفاظ على التشفير الأصلي.

        لا يُستبدل الملف الأصلي إلا بعد نجاح الحفظ والتحقق من الملف المؤقت،
        لذلك لا تفقد البيانات إذا فشل الحفظ في منتصفه.
        """
        dest = os.path.abspath(dest)
        old_path = self.file_path
        same_path = bool(old_path) and (
            os.path.normcase(os.path.abspath(old_path)) ==
            os.path.normcase(dest))
        if self._doc_is_signed():
            can_incremental = same_path and bool(
                getattr(self.doc, "can_save_incrementally", lambda: False)())
            if can_incremental:
                if self.dirty:
                    ret = QMessageBox.warning(
                        self, i18n.tr("app_title"),
                        i18n.tr("signed_edit_warning"),
                        QMessageBox.Save | QMessageBox.Cancel)
                    if ret != QMessageBox.Save:
                        return False
                # الحفظ التزايدي على نسخة مؤقتة ثم استبدال ذرّي.
                return self._save_signed_incremental_atomic(dest)
            ret = QMessageBox.warning(
                self, i18n.tr("app_title"),
                i18n.tr("signed_save_warning"),
                QMessageBox.Save | QMessageBox.Cancel)
            if ret != QMessageBox.Save:
                return False
        folder = os.path.dirname(dest) or os.getcwd()
        tmp = os.path.join(folder, "." + os.path.basename(dest) + ".ajouby_tmp")
        try:
            with pdf_ops.FITZ_LOCK:
                # KEEP يحافظ على تشفير المستند وكلمات مروره بدل إزالته.
                self.doc.save(tmp, garbage=3, deflate=True,
                              encryption=fitz.PDF_ENCRYPT_KEEP)
            check = self._open_saved(tmp)
            try:
                if check.page_count <= 0:
                    raise ValueError("saved document is empty")
            finally:
                check.close()
            with pdf_ops.FITZ_LOCK:
                self.doc.close()
            try:
                os.replace(tmp, dest)
            except Exception:
                # الملف الأصلي ما زال سليماً: أعد فتحه قبل تمرير الخطأ.
                self.doc = self._reopen_saved()
                raise
            self.file_path = dest
            try:
                self.doc = self._open_saved(dest)
            except Exception:
                self.file_path = old_path
                self.doc = self._reopen_saved() if old_path else None
                raise
            return True
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass

    def _after_saved(self, path):
        self._cache_page_sizes()
        self.dirty = False
        if 0 <= self._active_tab < len(self._tab_states):
            st = self._tab_states[self._active_tab]
            st.doc = self.doc
            st.file_path = path
            st.dirty = False
            st.password = self._password
            st.page_sizes = list(self._page_sizes)
        self._remember_dir(path)
        self._update_title()
        self._update_tab_titles()
        self._update_actions_enabled()
        self._info("saved")

    def save(self):
        if not self.doc:
            return False
        if not self.file_path:
            return self.save_as()
        try:
            with self._busy(i18n.tr("save")):
                if not self._save_document_to(self.file_path):
                    return False
            self._after_saved(self.file_path)
            return True
        except Exception as e:
            self._error(str(e))
            return False

    def save_as(self):
        if not self.doc:
            return False
        suggest = (os.path.basename(self.file_path)
                   if self.file_path else "document.pdf")
        path, _ = QFileDialog.getSaveFileName(
            self, i18n.tr("save_as"),
            os.path.join(self._dialog_dir(), suggest), PDF_FILTER)
        if not path:
            return False
        try:
            with self._busy(i18n.tr("save")):
                if not self._save_document_to(path):
                    return False
            self._add_recent(path)
            self._after_saved(path)
            return True
        except Exception as e:
            self._error(str(e))
            return False

    # ------------------------------------------------------------------
    # التراجع/الإعادة (لقطات من المستند قبل كل تعديل)
    # ------------------------------------------------------------------
    def _doc_bytes(self):
        if not self.doc:
            return None
        try:
            # KEEP يمنع tobytes من إزالة تشفير المستند (وهو ما كان يفقد
            # الحماية عند أول عملية تراجع/تدوير قبل الحفظ).
            return self.doc.tobytes(garbage=0, deflate=False,
                                    encryption=fitz.PDF_ENCRYPT_KEEP)
        except Exception:
            return None

    def _history_bytes(self, st):
        """إجمالي بايتات لقطات التراجع والإعادة للمستند نفسه."""
        return st.undo_bytes + st.redo_bytes

    def _trim_history(self, st):
        """يفرض ميزانية واحدة على قائمتي Undo وRedo معاً.

        تُحذف أقدم لقطة تراجع أولاً. أما لقطات الإعادة فتُحذف الأبعد عن
        الحالة الحالية أولاً (بداية القائمة) حتى تبقى خطوات Ctrl+Y التالية
        متسلسلة، ولا تُحذف أبداً بيانات المستند الحالية نفسها.
        """
        while st.undo and (len(st.undo) > UNDO_LIMIT or
                           self._history_bytes(st) > self.undo_max_bytes):
            old = st.undo.pop(0)
            st.undo_bytes = max(0, st.undo_bytes - len(old[0]))
        while st.redo and (len(st.redo) > UNDO_LIMIT or
                           self._history_bytes(st) > self.undo_max_bytes):
            old = st.redo.pop(0)
            st.redo_bytes = max(0, st.redo_bytes - len(old[0]))

    def _push_undo(self):
        if not self.doc:
            return
        data = self._doc_bytes()
        if data is None:
            return
        st = self._tab_states[self._active_tab]
        st.undo.append((data, self.current_page()))
        st.undo_bytes += len(data)
        # أي تعديل جديد يلغي فرع الإعادة بالكامل ويحرر ذاكرته فوراً.
        st.redo.clear()
        st.redo_bytes = 0
        self._trim_history(st)
        self._update_undo_actions()

    def _update_undo_actions(self):
        if not (0 <= self._active_tab < len(self._tab_states)):
            return
        st = self._tab_states[self._active_tab]
        for attr, enabled in (("act_undo", bool(st.undo)),
                              ("act_redo", bool(st.redo))):
            act = getattr(self, attr, None)
            if act is not None:
                act.setEnabled(enabled)

    def _load_doc_bytes(self, data, page):
        try:
            with pdf_ops.FITZ_LOCK:
                doc = fitz.open("pdf", data)
            if doc.needs_pass:
                if self._password is None or not doc.authenticate(self._password):
                    doc.close()
                    raise PermissionError("document requires a password")
        except Exception as e:
            self._error(str(e))
            return False
        old = self.doc
        self.doc = doc
        self._reset_edit_state()
        if old is not None:
            try:
                old.close()
            except Exception:
                pass
        self.search_hits = {}
        self._thumb_cache = {}
        self._thumb_loaded = set()
        self._cache_page_sizes()
        self._clear_pages()
        self._rebuild_thumb_items()
        self.render_all()
        self.page_spin.setRange(1, max(1, self.page_count()))
        self.goto_page(min(max(0, page), max(0, self.page_count() - 1)))
        st = self._tab_states[self._active_tab]
        st.doc = self.doc
        st.page_sizes = list(self._page_sizes)
        st.search_hits = {}
        st.page = self.current_page()
        self._mark_dirty()
        self._update_undo_actions()
        return True

    def configure_undo_memory(self):
        value, ok = QInputDialog.getInt(
            self, i18n.tr("undo_memory"), i18n.tr("undo_memory_mb"),
            self.undo_max_mb, 8, 2048, 8)
        if not ok:
            return
        self.undo_max_mb = int(value)
        self.undo_max_bytes = self.undo_max_mb * 1024 * 1024
        self.settings.setValue("undo_max_mb", self.undo_max_mb)
        for st in self._tab_states:
            self._trim_history(st)
        self._update_undo_actions()
        self.status.showMessage(
            i18n.tr("undo_memory_set", self.undo_max_mb), 3500)

    def undo(self):
        if not self.doc:
            return
        st = self._tab_states[self._active_tab]
        if not st.undo:
            return
        current = self._doc_bytes()
        data, page = st.undo.pop()
        st.undo_bytes = max(0, st.undo_bytes - len(data))
        moved = None
        if current is not None:
            moved = (current, self.current_page())
            st.redo.append(moved)
            st.redo_bytes += len(current)
        if not self._load_doc_bytes(data, page):
            # فشل تحميل اللقطة: أعد القوائم كما كانت حتى لا يضيع أي سجل.
            if moved is not None:
                st.redo.pop()
                st.redo_bytes = max(0, st.redo_bytes - len(moved[0]))
            st.undo.append((data, page))
            st.undo_bytes += len(data)
            self._update_undo_actions()
            return
        self._trim_history(st)
        self._update_undo_actions()
        self.status.showMessage(i18n.tr("undo_done"), 2500)

    def redo(self):
        if not self.doc:
            return
        st = self._tab_states[self._active_tab]
        if not st.redo:
            return
        current = self._doc_bytes()
        data, page = st.redo.pop()
        st.redo_bytes = max(0, st.redo_bytes - len(data))
        moved = None
        if current is not None:
            moved = (current, self.current_page())
            st.undo.append(moved)
            st.undo_bytes += len(current)
        if not self._load_doc_bytes(data, page):
            if moved is not None:
                st.undo.pop()
                st.undo_bytes = max(0, st.undo_bytes - len(moved[0]))
            st.redo.append((data, page))
            st.redo_bytes += len(data)
            self._update_undo_actions()
            return
        self._trim_history(st)
        self._update_undo_actions()
        self.status.showMessage(i18n.tr("redo_done"), 2500)

    def close_file(self):
        """إغلاق التبويب الحالي (يبقى البرنامج جاهزاً لفتح ملف آخر)."""
        return self.close_tab(self._active_tab)

    @staticmethod
    def _release_tab_resources(st):
        """تحرير ذاكرة المستند فوراً عند إغلاق تبويبه."""
        if st.doc is not None:
            try:
                st.doc.close()
            except Exception:
                pass
            st.doc = None
        st.search_hits.clear()
        st.search_text = ""
        st.search_normalized = False
        st.page_sizes = []
        st.undo.clear()
        st.redo.clear()
        st.undo_bytes = 0
        st.redo_bytes = 0
        st.password = None

    def close_tab(self, index):
        if not (0 <= index < len(self._tab_states)):
            return False
        if index != self._active_tab:
            self._activate_tab(index)
        else:
            # احفظ نص البحث والصفحة قبل الإغلاق (قد تغيّرا منذ آخر تبديل).
            self._store_active_tab()
        st = self._tab_states[index]
        if st.doc is not None and st.dirty:
            if not self._confirm_discard():
                return False
        self._release_tab_resources(st)
        self._tab_states.pop(index)
        self._remove_tab_widget(index)

        if not self._tab_states:
            self._tab_states.append(_TabState())
            self._active_tab = 0
        else:
            self._active_tab = min(index, len(self._tab_states) - 1)
        self._restore_tab_state(self._tab_states[self._active_tab])
        self._reset_edit_state()
        self.status.showMessage(i18n.tr("status_ready"), 3000)
        return True

    # ------------------------------------------------------------------
    # إظهار/إخفاء الأجزاء حسب الحالة
    # ------------------------------------------------------------------
    def _show_document(self, has_doc):
        self.home.setVisible(not has_doc)
        if hasattr(self, "tools_bar"):
            self.tools_bar.setVisible(bool(has_doc))
        # شريط البداية يعرض زرّي «فتح» و«دليل» فقط — أبسط ما يمكن
        for act in getattr(self, "_main_doc_actions", []):
            act.setVisible(bool(has_doc))
        for sep in getattr(self, "_main_separators", []):
            sep.setVisible(bool(has_doc))
        for widget in (self.page_spin, self.page_total_label, self.find_edit):
            widget.setVisible(bool(has_doc))
        for action in (self._page_spin_action, self._page_total_action,
                       self._find_action):
            action.setVisible(bool(has_doc))
        self.page_spin.setEnabled(has_doc)
        self.find_edit.setEnabled(has_doc)
        self.page_label.setVisible(bool(has_doc))
        self.zoom_label.setVisible(bool(has_doc))
        if hasattr(self, "act_sidebar"):
            self.act_sidebar.setToolTip(i18n.tr("sidebar_toggle"))
        self._update_sidebar()
        self._update_actions_enabled()

    def _update_sidebar(self):
        if not hasattr(self, "thumb_list"):
            return
        if not self.doc:
            self.thumb_list.hide()
            return
        if self._sidebar_forced:
            self.thumb_list.setVisible(self._sidebar_user_visible)
            return
        narrow = self.width() < 880
        if narrow:
            self.thumb_list.hide()
            self._sidebar_auto_hidden = True
        else:
            self.thumb_list.setVisible(self._sidebar_user_visible)
            if self._sidebar_user_visible:
                self._sidebar_auto_hidden = False

    def _toggle_sidebar(self, visible):
        self._sidebar_user_visible = bool(visible)
        self._sidebar_forced = True
        self.act_sidebar.setChecked(self._sidebar_user_visible)
        if getattr(self, "act_sidebar_menu", None) is not None:
            self.act_sidebar_menu.setChecked(self._sidebar_user_visible)
        self.settings.setValue("sidebar_visible", self._sidebar_user_visible)
        self._update_sidebar()
        self._schedule_refit()

    # ------------------------------------------------------------------
    # العرض الكسول
    # ------------------------------------------------------------------
    def _cache_page_sizes(self):
        self._page_sizes = []
        if not self.doc:
            return
        for i in range(self.page_count()):
            try:
                rect = self.doc[i].rect
                self._page_sizes.append((rect.width, rect.height))
            except Exception:
                self._page_sizes.append((595.0, 842.0))

    def _clear_pages(self):
        for lbl in self.page_labels:
            self.canvas_layout.removeWidget(lbl)
            lbl.hide()
            lbl.setParent(None)
            lbl.deleteLater()
        self.page_labels = []

    def render_all(self):
        """يبني عناصر الصفحات بأحجامها لكن يرسم المرئي فقط (توفير الرام)"""
        if not self.doc:
            return
        count = self.page_count()
        if len(self.page_labels) != count:
            self._clear_pages()
            for i in range(count):
                lbl = PageLabel(i, self, self.canvas)
                self.canvas_layout.insertWidget(
                    self.canvas_layout.count() - 1, lbl, 0, Qt.AlignHCenter)
                self.page_labels.append(lbl)
        for i, lbl in enumerate(self.page_labels):
            w, h = self._page_sizes[i] if i < len(self._page_sizes) else (595, 842)
            size = QSize(max(1, int(w * self.zoom)), max(1, int(h * self.zoom)))
            if lbl.size() != size:
                lbl.setFixedSize(size)
            lbl.zoom = self.zoom
            current = lbl.pixmap()
            if current is not None and not current.isNull():
                if current.size() != size:
                    lbl.clear()
        self.update_visible_pages()

    def _pix_to_qimage(self, pix):
        """تحويل مباشر من ذاكرة MuPDF إلى QImage (أسرع وأخف من PNG)"""
        fmt = QImage.Format_RGBA8888 if pix.alpha else QImage.Format_RGB888
        # مهم جداً: pix.samples كائن مؤقت. يجب إبقاء مرجع حيّ طوال النسخ،
        # وإلا يُحرَّر المخزن قبل img.copy() فينهار البرنامج (use-after-free).
        samples = pix.samples
        img = QImage(samples, pix.width, pix.height, pix.stride, fmt)
        return img.copy()  # نسخ حتى لا يُحتفظ بذاكرة MuPDF

    def _pix_to_qpixmap(self, pix):
        """تحويل مباشر إلى QPixmap بنسخة واحدة (يتجنب نسخة QImage وسيطة).

        يبقى ``samples`` حياً حتى يكتمل ``QPixmap.fromImage`` الذي ينسخ
        البكسل إلى ذاكرة Qt؛ لذلك لا يلزم ``img.copy()`` إضافي.
        """
        fmt = QImage.Format_RGBA8888 if pix.alpha else QImage.Format_RGB888
        samples = pix.samples
        img = QImage(samples, pix.width, pix.height, pix.stride, fmt)
        return QPixmap.fromImage(img)

    def render_page(self, i):
        if not self.doc or i >= self.page_count() or i >= len(self.page_labels):
            return
        lbl = self.page_labels[i]
        if lbl.height() <= 1:
            return
        try:
            with pdf_ops.FITZ_LOCK:
                page = self.doc[i]
                rect = page.rect
                scale = self.zoom
                if rect.width and rect.height:
                    pixels = rect.width * rect.height * scale * scale
                    if pixels > MAX_RENDER_PIXELS:
                        scale = (MAX_RENDER_PIXELS /
                                 (rect.width * rect.height)) ** 0.5
                pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale),
                                      alpha=False)
            pm = self._pix_to_qpixmap(pix)
            del pix
            if pm.isNull() or pm.width() < 2:
                return

            # رسم نتائج البحث (بمقياس الصورة الفعلي)
            hits = self.search_hits.get(i)
            if hits and rect.width and rect.height:
                painter = QPainter(pm)
                painter.setBrush(QColor(255, 230, 0, 130))
                painter.setPen(Qt.NoPen)
                sx = pm.width() / rect.width
                sy = pm.height() / rect.height
                for r in hits:
                    painter.drawRect(QRectF(
                        r.x0 * sx, r.y0 * sy,
                        (r.x1 - r.x0) * sx, (r.y1 - r.y0) * sy))
                painter.end()

            lbl.zoom = self.zoom
            lbl.setPixmap(pm)
        except Exception:
            lbl.clear()

    def _on_scroll_changed(self, _value):
        self.update_visible_pages()

    def update_visible_pages(self):
        """يرسم الصفحات المرئية + هامش صغير، ويحرر البعيدة من الذاكرة."""
        if not self.doc or not self.page_labels:
            return
        sb = self.scroll.verticalScrollBar()
        top = sb.value() - 300
        bottom = sb.value() + self.scroll.viewport().height() + 300

        margins = self.canvas_layout.contentsMargins()
        y = margins.top()
        spacing = self.canvas_layout.spacing()

        for i, lbl in enumerate(self.page_labels):
            y0 = y
            y1 = y0 + lbl.height()
            y = y1 + spacing
            near = y1 >= top and y0 <= bottom
            has_pm = lbl.pixmap() is not None and not lbl.pixmap().isNull()
            if near and not has_pm:
                self.render_page(i)
            elif not near and has_pm:
                lbl.clear()

    # ------------------------------------------------------------------
    # الصور المصغرة (تُرسم عند الحاجة فقط)
    # ------------------------------------------------------------------
    def _rebuild_thumb_items(self):
        thumb_list = self.thumb_list
        thumb_list.blockSignals(True)
        thumb_list.setUpdatesEnabled(False)
        try:
            count = self.page_count() if self.doc is not None else 0
            if thumb_list.count() == count:
                # نفس العدد: حدّث العناصر بدل حذفها وإعادة إنشائها (أسرع للتنقل)
                for i in list(self._thumb_loaded):
                    item = thumb_list.item(i)
                    if item is not None:
                        item.setIcon(QIcon())
                for i in range(count):
                    item = thumb_list.item(i)
                    if item is not None:
                        item.setToolTip(str(i + 1))
                        item.setData(Qt.UserRole, i)
            else:
                thumb_list.clear()
                if self.doc is not None:
                    self._thumb_item_h = int(THUMB_WIDTH * 1.32) + 18
                    size = QSize(THUMB_WIDTH + 12, self._thumb_item_h)
                    for i in range(count):
                        item = QListWidgetItem()
                        item.setSizeHint(size)
                        item.setTextAlignment(Qt.AlignCenter)
                        item.setToolTip(str(i + 1))
                        item.setData(Qt.UserRole, i)
                        thumb_list.addItem(item)
            self._thumb_cache = {}
            self._thumb_loaded = set()
        finally:
            thumb_list.setUpdatesEnabled(True)
            thumb_list.blockSignals(False)
        self._update_thumbs_visible()

    def _thumb_pixmap(self, index):
        cached = self._thumb_cache.get(index)
        if cached is not None:
            return cached
        if self.doc is None:
            return QPixmap()
        with pdf_ops.FITZ_LOCK:
            page = self.doc[index]
            z = THUMB_WIDTH / max(1.0, page.rect.width)
            pix = page.get_pixmap(matrix=fitz.Matrix(z, z), alpha=False)
        pm = self._pix_to_qpixmap(pix)
        del pix

        # شارة رقم الصفحة
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.Antialiasing)
        label = str(index + 1)
        font = painter.font()
        font.setPointSize(8)
        painter.setFont(font)
        width = max(22, painter.fontMetrics().horizontalAdvance(label) + 14)
        rect = QRectF((pm.width() - width) / 2.0, pm.height() - 20, width, 16)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(38, 49, 60, 210))
        painter.drawRoundedRect(rect, 8, 8)
        painter.setPen(QColor(255, 255, 255))
        painter.drawText(rect, Qt.AlignCenter, label)
        painter.end()

        if len(self._thumb_cache) >= 40:
            self._thumb_cache.pop(next(iter(self._thumb_cache)), None)
        self._thumb_cache[index] = pm
        return pm

    def _thumb_icon(self, index):
        """أيقونة مع أوضاع Normal/Selected مطابقة حتى لا تُلوَّن عند التحديد"""
        pm = self._thumb_pixmap(index)
        ic = QIcon()
        ic.addPixmap(pm, QIcon.Normal, QIcon.Off)
        ic.addPixmap(pm, QIcon.Selected, QIcon.Off)
        ic.addPixmap(pm, QIcon.Active, QIcon.Off)
        return ic

    def _update_thumbs_visible(self):
        if self.doc is None or self.thumb_list.count() == 0:
            return
        sb = self.thumb_list.verticalScrollBar()
        row_h = max(1, self._thumb_item_h)
        top = sb.value() // row_h
        visible = self.thumb_list.viewport().height() // row_h + 2
        start = max(0, top - 2)
        end = min(self.thumb_list.count(), top + visible + 2)

        for i in range(start, end):
            if i in self._thumb_loaded:
                continue
            item = self.thumb_list.item(i)
            if item is None:
                continue
            try:
                item.setIcon(self._thumb_icon(i))
            except Exception:
                pass
            self._thumb_loaded.add(i)

        # تحرير صور الصفحات البعيدة عن الشاشة (ومنها ذاكرة التخزين المؤقت)
        for i in list(self._thumb_loaded):
            if i < start - 25 or i > end + 25:
                item = self.thumb_list.item(i)
                if item is not None:
                    item.setIcon(QIcon())
                self._thumb_loaded.discard(i)
        for i in list(self._thumb_cache):
            if i < start - 25 or i > end + 25:
                self._thumb_cache.pop(i, None)

    def _on_thumb_scroll(self, _value):
        self._update_thumbs_visible()

    def _goto_row(self, row):
        if row < 0 or row >= len(self.page_labels):
            return
        self.page_spin.blockSignals(True)
        self.page_spin.setValue(row + 1)
        self.page_spin.blockSignals(False)
        self._update_page_label()
        self.scroll.ensureWidgetVisible(self.page_labels[row], 0, 0)
        self.update_visible_pages()
        if row < self.thumb_list.count():
            self.thumb_list.blockSignals(True)
            self.thumb_list.setCurrentRow(row)
            self.thumb_list.blockSignals(False)

    def goto_page(self, n):
        if not self.doc or self.page_count() == 0:
            return
        n = max(0, min(n, self.page_count() - 1))
        self._goto_row(n)

    def _spin_goto(self, val):
        if self.doc and self.page_count():
            self._goto_row(_clamp(val - 1, 0, self.page_count() - 1))
        self._update_page_label()

    # ------------------------------------------------------------------
    # التكبير والملاءمة
    # ------------------------------------------------------------------
    def zoom_in(self):
        if not self.doc:
            return
        self.set_zoom(min(MAX_ZOOM, self.zoom * 1.25))

    def zoom_out(self):
        if not self.doc:
            return
        self.set_zoom(max(MIN_ZOOM, self.zoom / 1.25))

    def set_zoom(self, z):
        if not self.doc:
            return
        self.zoom_mode = "custom"
        self.zoom = _clamp(z, MIN_ZOOM, MAX_ZOOM)
        self.render_all()
        self._update_zoom_label()

    def fit_width(self):
        if not self.doc:
            return
        self.zoom_mode = "fit_width"
        self._apply_fit()

    def fit_page(self):
        if not self.doc:
            return
        self.zoom_mode = "fit_page"
        self._apply_fit()

    def _compute_fit_width(self):
        if not self._page_sizes:
            return self.zoom
        max_w = max(w for w, _h in self._page_sizes)
        viewport = self.scroll.viewport().width() or self.width()
        return _clamp((viewport - 50) / max(1.0, max_w), MIN_ZOOM, MAX_ZOOM)

    def _compute_fit_page(self):
        if not self._page_sizes:
            return self.zoom
        max_w = max(w for w, _h in self._page_sizes)
        max_h = max(h for _w, h in self._page_sizes)
        viewport = self.scroll.viewport()
        vw = (viewport.width() or self.width()) - 50
        vh = (viewport.height() or self.height()) - 50
        return _clamp(min(vw / max(1.0, max_w), vh / max(1.0, max_h)),
                      MIN_ZOOM, MAX_ZOOM)

    def _apply_fit(self):
        if self.doc is None:
            return
        if self.zoom_mode == "fit_page":
            new_zoom = self._compute_fit_page()
        else:
            new_zoom = self._compute_fit_width()
        if (abs(new_zoom - self.zoom) < 1e-9 and
                len(self.page_labels) == self.page_count()):
            # Layout settled without changing the fit: no need to resize or
            # re-render every page; just make sure visible pages are drawn.
            self.update_visible_pages()
            self._update_zoom_label()
            return
        self.zoom = new_zoom
        self.render_all()
        self._update_zoom_label()

    def _schedule_refit(self):
        if self.zoom_mode in ("fit_width", "fit_page") and self.doc:
            self._refit_timer.start(140)

    # ------------------------------------------------------------------
    # محرر PDF: تحديد العناصر والإحداثيات (طبقة تأسيسية)
    # ------------------------------------------------------------------
    def _edit_mapper(self, idx):
        with pdf_ops.FITZ_LOCK:
            return editing.CoordinateMapper(self.doc[idx], self.zoom)

    def display_to_page_point(self, idx, point):
        if not self.doc or idx >= self.page_count():
            return fitz.Point(0, 0)
        try:
            with pdf_ops.FITZ_LOCK:
                return self._edit_mapper(idx).display_to_page(
                    fitz.Point(point.x, point.y))
        except Exception:
            return fitz.Point(point.x / self.zoom, point.y / self.zoom)

    def display_rect_to_page(self, idx, rect):
        if not self.doc or idx >= self.page_count():
            return fitz.Rect(0, 0, 0, 0)
        try:
            with pdf_ops.FITZ_LOCK:
                return self._edit_mapper(idx).display_to_rect(rect)
        except Exception:
            r = QRectF(rect).normalized()
            return fitz.Rect(r.x() / self.zoom, r.y() / self.zoom,
                             (r.x() + r.width()) / self.zoom,
                             (r.y() + r.height()) / self.zoom)

    def page_rect_to_display(self, idx, rect):
        if not self.doc or idx >= self.page_count():
            return QRectF(0, 0, 0, 0)
        try:
            with pdf_ops.FITZ_LOCK:
                r = self._edit_mapper(idx).rect_to_display(rect)
                return QRectF(r.x0, r.y0, r.width, r.height)
        except Exception:
            return QRectF(rect.x0 * self.zoom, rect.y0 * self.zoom,
                          (rect.x1 - rect.x0) * self.zoom,
                          (rect.y1 - rect.y0) * self.zoom)

    def _edit_model(self, idx):
        model = self._edit_models.get(idx)
        if model is None:
            with pdf_ops.FITZ_LOCK:
                model = editing.analyze_page(self.doc[idx], idx)
            self._edit_models[idx] = model
        return model

    def _edit_selection_msg(self):
        self.status.showMessage(
            i18n.tr("selection_count", len(self.edit_selection)), 3000)

    def _refresh_edit_labels(self):
        for lbl in self.page_labels:
            lbl.update()

    def edit_select_at(self, idx, page_point, additive=False):
        if not self.doc:
            return
        try:
            el = editing.hit_test(self._edit_model(idx).elements,
                                  page_point)
            if not additive:
                self.edit_selection.clear()
            if el is not None:
                self.edit_selection.add(el, toggle=additive)
            self._refresh_edit_labels()
            self._edit_selection_msg()
        except Exception as exc:
            self._error(str(exc))

    def edit_select_rect(self, idx, page_rect, additive=False):
        if not self.doc:
            return
        try:
            rect = editing.normalize_rect(page_rect)
            found = (editing.elements_in_rect(self._edit_model(idx).elements,
                                              rect) if rect else [])
            if not additive:
                self.edit_selection.clear()
            for el in found:
                self.edit_selection.add(el)
            self._refresh_edit_labels()
            self._edit_selection_msg()
        except Exception as exc:
            self._error(str(exc))

    def edit_selection_start(self, idx, page_point, additive=False):
        """Select on press; return True when a drag should move the selection."""
        try:
            el = editing.hit_test(self._edit_model(idx).elements, page_point)
            if el is None:
                if not additive:
                    self.edit_selection.clear()
                    self._refresh_edit_labels()
                return False
            current = self.edit_selection.for_page(idx)
            if el not in current:
                if not additive:
                    self.edit_selection.clear()
                self.edit_selection.add(el)
                self._refresh_edit_labels()
                self._edit_selection_msg()
            return bool(self.edit_selection.movable_items())
        except Exception as exc:
            self._error(str(exc))
            return False

    def edit_move_selection(self, idx, dx, dy):
        """Move selected annotations (original page content stays untouched)."""
        items = [e for e in self.edit_selection.for_page(idx) if e.movable]
        if not items:
            return
        try:
            with pdf_ops.FITZ_LOCK:
                mapper = self._edit_mapper(idx)
                pdx, pdy = mapper.delta_to_page(dx, dy)
                page = self.doc[idx]
                before = {e.xref for e in items}
                self._push_undo()
                moved = editing.translate_annotations(page, items, pdx, pdy)
            if not moved:
                return
            self._mark_dirty()
            self.render_page(idx)
            # Keep the same annotations selected after they moved.
            self.edit_selection.remove_page(idx)
            with pdf_ops.FITZ_LOCK:
                model = editing.analyze_page(self.doc[idx], idx)
            self._edit_models[idx] = model
            for el in model.elements:
                if el.kind == "annotation" and el.xref in before:
                    self.edit_selection.add(el)
            self._refresh_edit_labels()
            self.status.showMessage(i18n.tr("selection_moved"), 3000)
        except Exception as exc:
            self._error(str(exc))

    def clear_edit_selection(self):
        self.edit_selection.clear()
        self._refresh_edit_labels()
        self.status.showMessage(i18n.tr("selection_cleared"), 3000)

    def paint_edit_selection(self, painter, idx, display_delta=None):
        items = self.edit_selection.for_page(idx)
        if not items:
            return
        ox, oy = display_delta or (0, 0)
        pen = QPen(QColor(25, 110, 230), 2)
        painter.setPen(pen)
        painter.setBrush(QColor(25, 110, 230, 35))
        rects = []
        for el in items:
            r = self.page_rect_to_display(idx, el.rect())
            r = QRectF(r.x() + ox, r.y() + oy, r.width(), r.height())
            painter.drawRect(r)
            rects.append(r)
        if rects:
            outer = QRectF(rects[0])
            for r in rects[1:]:
                outer = outer.united(r)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(25, 110, 230), 1, Qt.DashLine))
            painter.drawRect(outer)
            painter.setBrush(QColor(255, 255, 255))
            painter.setPen(QPen(QColor(25, 110, 230), 1))
            for px, py in ((outer.left(), outer.top()),
                           (outer.right(), outer.top()),
                           (outer.left(), outer.bottom()),
                           (outer.right(), outer.bottom())):
                painter.drawRect(QRectF(px - 3, py - 3, 6, 6))

    # ------------------------------------------------------------------
    # أدوات التعليق التوضيحي
    # ------------------------------------------------------------------
    def set_tool(self, mode):
        if mode not in TOOL_MODES:
            return  # تجاهل الوسائط غير الصحيحة
        self.tool_mode = mode
        for m, act in getattr(self, "tool_actions", {}).items():
            act.setChecked(m == mode)
        cursor = (Qt.ArrowCursor if mode in ("pointer", "select")
                  else Qt.CrossCursor)
        if hasattr(self, "canvas"):
            self.canvas.setCursor(cursor)
        if mode != "select":
            self.edit_selection.clear()
            self._refresh_edit_labels()
        if self.doc and mode != "pointer":
            key = "signature_hint" if mode == "sign" else TOOL_KEYS[mode]
            self.status.showMessage(i18n.tr(key), 5000)

    def on_page_click(self, idx, pt):
        if not self._need_doc():
            return
        page = self.doc[idx]
        mode = self.tool_mode
        try:
            if mode == "note":
                text, ok = QInputDialog.getMultiLineText(
                    self, i18n.tr("tool_note"), i18n.tr("note_text"))
                if not ok or not text.strip():
                    return
                self._push_undo()
                page.add_text_annot(pt, text)
                self.status.showMessage(i18n.tr("annot_added"), 3000)
            elif mode == "text":
                text, ok = QInputDialog.getMultiLineText(
                    self, i18n.tr("tool_text"), i18n.tr("text_content"))
                if not ok or not text.strip():
                    return
                size, ok = QInputDialog.getInt(
                    self, i18n.tr("font_size"), i18n.tr("font_size"), 14, 6, 96)
                if not ok:
                    return
                self._push_undo()
                self._insert_text(page, pt, text, size)
                self.status.showMessage(i18n.tr("annot_added"), 3000)
            elif mode == "sign":
                if not self.sign_path:
                    path, _ = QFileDialog.getOpenFileName(
                        self, i18n.tr("signature_pick"), self._dialog_dir(),
                        IMG_FILTER)
                    if not path:
                        return
                    self.sign_path = path
                    self._remember_dir(path)
                # حجم منطقي: عرض 140 نقطة مع الحفاظ على النسبة
                img = QImage(self.sign_path)
                if img.isNull():
                    raise ValueError(i18n.tr("signature_pick"))
                ratio = img.height() / max(1, img.width())
                w = 140.0
                h = min(220.0, w * ratio)
                rect = fitz.Rect(pt.x, pt.y, pt.x + w, pt.y + h)
                self._push_undo()
                page.insert_image(rect, filename=self.sign_path)
                self.status.showMessage(i18n.tr("annot_added"), 3000)
            self._mark_dirty()
            self.render_page(idx)
        except Exception as e:
            self._error(str(e))

    def _insert_text(self, page, pt, text, size):
        """إدراج نص مع دعم كامل للعربية (تشكيل الحروف واتجاه RTL)"""
        if any(ord(c) > 127 for c in text):
            # insert_htmlbox يدعم العربية/RTL والتشكيل الصحيح
            try:
                lines = max(1, text.count("\n") + 1)
                rect = fitz.Rect(pt.x, pt.y, pt.x + 350,
                                 pt.y + size * 1.8 * lines + 10)
                escaped = html_escape(text).replace("\n", "<br>")
                page.insert_htmlbox(
                    rect,
                    f'<div style="font-size:{size}px" dir="auto">{escaped}</div>')
                return
            except Exception:
                pass  # fallback أدناه
        # fallback: خط لاتيني أو إخفاق htmlbox
        fontfile = None
        fontname = "helv"
        if any(ord(c) > 127 for c in text):
            cand = r"C:\Windows\Fonts\arial.ttf"
            if os.path.exists(cand):
                fontfile = cand
                fontname = "AjoubyFont"
        page.insert_text(pt, text, fontsize=size, fontname=fontname,
                         fontfile=fontfile, color=(0, 0, 0))

    def on_highlight(self, idx, rect_pair):
        if not self._need_doc():
            return
        r0, r1 = rect_pair
        rect = fitz.Rect(min(r0.x, r1.x), min(r0.y, r1.y),
                         max(r0.x, r1.x), max(r0.y, r1.y))
        if rect.is_empty or rect.is_infinite:
            return
        try:
            self._push_undo()
            page = self.doc[idx]
            annot = page.add_highlight_annot(rect)
            if annot:
                annot.set_colors(stroke=(1.0, 0.85, 0.1))
                annot.update()
            self._mark_dirty()
            self.render_page(idx)
            self.status.showMessage(i18n.tr("annot_added"), 3000)
        except Exception as e:
            self._error(str(e))

    def on_freehand(self, idx, pts):
        if not self._need_doc():
            return
        try:
            self._push_undo()
            page = self.doc[idx]
            # إصلاح: add_freehand_annot غير موجودة في PyMuPDF الحديثة
            annot = page.add_ink_annot([list(pts)])
            if annot:
                annot.set_colors(stroke=(0.8, 0.12, 0.12))
                try:
                    annot.set_border(width=1.6)
                except Exception:
                    pass
                annot.update()
            self._mark_dirty()
            self.render_page(idx)
            self.status.showMessage(i18n.tr("annot_added"), 3000)
        except Exception as e:
            self._error(str(e))

    # ------------------------------------------------------------------
    # البحث
    # ------------------------------------------------------------------
    def _focus_search(self):
        if not self.doc:
            return
        self.find_edit.setFocus()
        self.find_edit.selectAll()

    def _request_search_cancel(self):
        self._search_cancel = True

    def _on_search_mode_toggled(self, checked):
        if getattr(self, "_switching_tab", False):
            return
        if self._searching:
            # A search is running with the previous mode; keep the action in
            # sync with the mode that actually produced the pending results.
            old = False
            if 0 <= self._active_tab < len(self._tab_states):
                old = bool(self._tab_states[self._active_tab].search_normalized)
            self.act_normalized_search.blockSignals(True)
            self.act_normalized_search.setChecked(old)
            self.act_normalized_search.blockSignals(False)
            return
        if 0 <= self._active_tab < len(self._tab_states):
            st = self._tab_states[self._active_tab]
            st.search_hits = {}
            st.search_text = ""
            st.search_normalized = bool(checked)
        self.search_hits = {}
        if self.doc is not None and self.find_edit.text().strip():
            self.do_search()
        else:
            self.render_all()

    def do_search(self):
        if self.doc is None or self._searching:
            return
        text = self.find_edit.text().strip()
        normalized = bool(self.act_normalized_search.isChecked())
        st = (self._tab_states[self._active_tab]
              if 0 <= self._active_tab < len(self._tab_states) else None)
        if (text and st is not None and st.search_text == text and
                bool(st.search_normalized) == normalized and st.search_hits):
            # نفس النص والوضع والنتائج صالحة: لا تُعِد مسح الصفحات.
            self._search_cancel = False
            self.search_hits = dict(st.search_hits)
            total = sum(len(v) for v in self.search_hits.values())
            self.goto_page(min(self.search_hits))
            self.status.showMessage(
                i18n.tr("search_results").format(total), 5000)
            self.render_all()
            return
        self.search_hits = {}
        if st is not None:
            st.search_text = text
            st.search_normalized = normalized
            st.search_hits = {}
        if not text:
            self.render_all()
            return
        query_key = _norm_search_key(text) if normalized else ""
        if normalized and not query_key:
            self.status.showMessage(i18n.tr("find_none"), 4000)
            self.render_all()
            return
        self._searching = True
        self._search_cancel = False
        search_doc = self.doc
        search_tab = self._active_tab
        if hasattr(self, "act_normalized_search"):
            self.act_normalized_search.setEnabled(False)
        count = self.page_count()
        total = 0
        progress = None
        if count >= 300:
            # المستندات الكبيرة فقط: نافذة تقدم قابلة للإلغاء دون تكلفة
            # إنشاء النافذة في البحث السريع.
            progress = QProgressDialog(
                i18n.tr("searching"), i18n.tr("cancel"), 0, count, self)
            progress.setWindowTitle(i18n.tr("app_title"))
            progress.setWindowModality(Qt.WindowModal)
            progress.setMinimumDuration(400)
            progress.setAutoClose(False)
            progress.setAutoReset(False)
            progress.canceled.connect(self._request_search_cancel)
        self.status.showMessage(i18n.tr("searching"))
        QApplication.setOverrideCursor(Qt.WaitCursor)
        last_pump = time.monotonic()
        aborted = False
        try:
            for i in range(count):
                if self._search_cancel or self.doc is not search_doc:
                    aborted = True
                    break
                try:
                    with pdf_ops.FITZ_LOCK:
                        page = search_doc[i]
                        if normalized:
                            hits = _normalized_page_hits(page, query_key)
                        else:
                            hits = page.search_for(text)
                except Exception:
                    hits = []
                if hits:
                    self.search_hits[i] = hits
                    total += len(hits)
                if progress is not None:
                    progress.setValue(i + 1)
                # processEvents مكلف؛ ننفّذه كل ~100ms بدل كل صفحة
                # فيبقى البحث أسرع والواجهة مستجيبة.
                now = time.monotonic()
                if now - last_pump >= 0.1:
                    QApplication.processEvents()
                    last_pump = now
        finally:
            self._searching = False
            QApplication.restoreOverrideCursor()
            if progress is not None:
                try:
                    progress.canceled.disconnect(self._request_search_cancel)
                except Exception:
                    pass
                progress.close()
                progress.deleteLater()
            self.find_edit.setEnabled(True)
            if hasattr(self, "act_normalized_search"):
                self.act_normalized_search.setEnabled(self.doc is not None)

        cancelled = bool(self._search_cancel or aborted)
        doc_changed = self.doc is not search_doc
        tab_changed = self._active_tab != search_tab
        if doc_changed or tab_changed:
            # Partial hits belong to a document/tab that is no longer active.
            self.search_hits = {}
        if cancelled:
            self.status.showMessage(i18n.tr("search_cancelled"), 4000)
        elif self.search_hits:
            self.goto_page(min(self.search_hits))
            self.status.showMessage(
                i18n.tr("search_results").format(total), 5000)
        else:
            self.status.showMessage(i18n.tr("find_none"), 4000)
        if st is not None:
            if cancelled or doc_changed or tab_changed:
                # Never cache partial results from a cancelled/aborted scan.
                st.search_text = ""
                st.search_normalized = False
                st.search_hits = {}
            else:
                st.search_hits = dict(self.search_hits)
        self._search_cancel = False
        self.render_all()

    # ------------------------------------------------------------------
    # عمليات المستند
    # ------------------------------------------------------------------
    def rotate_page(self, delta):
        if not self._need_doc():
            return
        idx = self.current_page()
        try:
            self._push_undo()
            page = self.doc[idx]
            page.set_rotation((page.rotation + delta) % 360)
            self._mark_dirty()
            self._reset_edit_state()
            self._cache_page_sizes()
            self.render_all()
            self._rebuild_thumb_items()
            self._goto_row(idx)
            self.status.showMessage(i18n.tr("page_rotated"), 3000)
        except Exception as e:
            self._error(str(e))

    def delete_page(self):
        if not self._need_doc() or self.page_count() <= 1:
            return
        idx = self.current_page()
        try:
            self._push_undo()
            self.doc.delete_page(idx)
            self.search_hits = {}
            self._mark_dirty()
            self._cache_page_sizes()
            self.render_all()
            self._rebuild_thumb_items()
            self.page_spin.setRange(1, self.page_count())
            self.goto_page(min(idx, self.page_count() - 1))
            self.status.showMessage(i18n.tr("page_deleted"), 3000)
        except Exception as e:
            self._error(str(e))

    def insert_pages(self):
        if not self._need_doc():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, i18n.tr("source_file"), self._dialog_dir(), PDF_FILTER)
        if not path:
            return
        choice, ok = QInputDialog.getItem(
            self, i18n.tr("insert_pages"), i18n.tr("target_position"),
            [i18n.tr("after_current"), i18n.tr("at_end")], 0, False)
        if not ok:
            return
        try:
            self._push_undo()
            start_at = (self.current_page() + 1 if choice == i18n.tr("after_current")
                        else self.page_count())
            with fitz.open(path) as src:
                self.doc.insert_pdf(src, start_at=start_at)
            self._mark_dirty()
            self._cache_page_sizes()
            self.render_all()
            self._rebuild_thumb_items()
            self.page_spin.setRange(1, self.page_count())
            self.goto_page(min(start_at, self.page_count() - 1))
            self._remember_dir(path)
            self.status.showMessage(i18n.tr("pages_inserted"), 3000)
        except Exception as e:
            self._error(str(e))

    def _thumb_context_menu(self, pos):
        item = self.thumb_list.itemAt(pos)
        if item is None or not self.doc:
            return
        self.goto_page(self.thumb_list.row(item))
        menu = QMenu(self)
        entries = (
            ("rotate_cw", "rotate", lambda: self.rotate_page(90)),
            ("rotate_ccw", "rotate", lambda: self.rotate_page(-90)),
            ("move_page_up", "prev", lambda: self.move_page(-1)),
            ("move_page_down", "next", lambda: self.move_page(1)),
            ("duplicate_page", "page", self.duplicate_page),
            ("insert_blank_page", "page", self.insert_blank_page),
            ("extract_page", "export", self.extract_current_page),
            ("delete_page", "delete", self.delete_page),
        )
        for key, icon_name, slot in entries:
            act = menu.addAction(theme_icon(icon_name), i18n.tr(key))
            act.triggered.connect(lambda *a, s=slot: s())
        menu.exec(self.thumb_list.viewport().mapToGlobal(pos))

    def _after_page_change(self, page=None):
        self.search_hits = {}
        self._cache_page_sizes()
        self.render_all()
        self._rebuild_thumb_items()
        self.page_spin.setRange(1, max(1, self.page_count()))
        if page is not None and self.page_count():
            self.goto_page(min(max(0, page), self.page_count() - 1))
        st = self._tab_states[self._active_tab]
        st.page_sizes = list(self._page_sizes)
        st.page = self.current_page()
        st.search_hits = {}
        self._update_page_label()
        self._update_undo_actions()

    def move_page(self, delta):
        if not self._need_doc() or self.page_count() < 2:
            return
        idx = self.current_page()
        new = idx + int(delta)
        if new < 0 or new >= self.page_count() or new == idx:
            return
        try:
            self._push_undo()
            self.doc.move_page(idx, new)
            self._mark_dirty()
            self._after_page_change(new)
            self.status.showMessage(i18n.tr("page_moved"), 3000)
        except Exception as e:
            self._error(str(e))

    def duplicate_page(self):
        if not self._need_doc():
            return
        idx = self.current_page()
        try:
            self._push_undo()
            src = fitz.open()
            try:
                src.insert_pdf(self.doc, from_page=idx, to_page=idx)
                self.doc.insert_pdf(src, start_at=idx + 1)
            finally:
                src.close()
            self._mark_dirty()
            self._after_page_change(idx + 1)
            self.status.showMessage(i18n.tr("page_duplicated"), 3000)
        except Exception as e:
            self._error(str(e))

    def insert_blank_page(self):
        if not self._need_doc():
            return
        idx = self.current_page()
        try:
            rect = self.doc[idx].rect
            self._push_undo()
            self.doc.new_page(pno=idx + 1, width=rect.width,
                              height=rect.height)
            self._mark_dirty()
            self._after_page_change(idx + 1)
            self.status.showMessage(i18n.tr("blank_page_added"), 3000)
        except Exception as e:
            self._error(str(e))

    def extract_current_page(self):
        if not self._need_doc():
            return
        idx = self.current_page()
        out = self._out_save_path("page_%d.pdf" % (idx + 1))
        if not out:
            return
        try:
            pdf_ops.extract_pages(self.doc, out, [idx])
            self._remember_dir(out)
            self._info("page_extracted")
        except Exception as e:
            self._error(str(e))

    def fill_forms(self):
        if not self._need_doc():
            return
        from .dialogs import FormsDialog
        dlg = FormsDialog(self.doc, self)
        if dialog_exec(dlg) == QDialog.Accepted:
            try:
                self._push_undo()
                changed = dlg.apply_values(self.doc)
                if changed:
                    self._mark_dirty()
                    self.render_all()
                self._info("forms_saved")
            except Exception as e:
                self._error(str(e))

    # ------------------------------------------------------------------
    # أدوات الملفات
    # ------------------------------------------------------------------
    def merge_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, i18n.tr("select_pdf"), self._dialog_dir(), PDF_FILTER)
        if paths:
            self._merge_paths(paths)

    def _merge_paths(self, paths):
        out = self._out_save_path("merged.pdf")
        if not out:
            return
        try:
            with self._busy(i18n.tr("merge")):
                pdf_ops.merge_pdfs(paths, out)
            self._remember_dir(out)
            self._info("merged")
            # من الشاشة الرئيسية: افتح الناتج مباشرة ليراه المستخدم
            if self.doc is None and os.path.exists(out):
                self.load_file(out)
        except Exception as e:
            self._error(str(e))

    def split_file(self):
        if not self._need_file():
            return
        from .dialogs import SplitDialog
        dlg = SplitDialog(self.page_count(), self)
        if dialog_exec(dlg) != QDialog.Accepted:
            return
        mode, value = dlg.get_result()
        if mode == "ranges" and not value:
            self._error(i18n.tr("invalid_ranges"))
            return
        out_dir = self._out_folder()
        if not out_dir:
            return
        try:
            with self._busy(i18n.tr("split")):
                pdf_ops.split_pdf(
                    self.file_path, out_dir,
                    every=value if mode == "every" else None,
                    ranges_text=value if mode == "ranges" else None,
                    base_name=os.path.basename(self.file_path))
            self._info("split_done")
        except ValueError:
            self._error(i18n.tr("invalid_ranges"))
        except Exception as e:
            self._error(str(e))

    def compress_file(self):
        if not self._need_file():
            return
        out = self._out_save_path("compressed.pdf")
        if not out:
            return
        self._run_task(
            i18n.tr("compress"),
            proc_tasks.compress_worker,
            (self.file_path, out, self._password),
            lambda _result: self._info("compressed"))

    def protect_file(self):
        if not self._need_file():
            return
        pw, ok = QInputDialog.getText(
            self, i18n.tr("protect"), i18n.tr("password"), QLineEdit.Password)
        if not ok or not pw:
            return
        pw2, ok = QInputDialog.getText(
            self, i18n.tr("protect"), i18n.tr("confirm_password"),
            QLineEdit.Password)
        if not ok or pw != pw2:
            self._error(i18n.tr("wrong_password"))
            return
        out = self._out_save_path("protected.pdf")
        if not out:
            return
        try:
            with self._busy(i18n.tr("protect")):
                pdf_ops.encrypt_pdf(self.file_path, out, pw)
            self._info("protected")
        except Exception as e:
            self._error(str(e))

    def unlock_file(self):
        if not self._need_file():
            return
        pw, ok = QInputDialog.getText(
            self, i18n.tr("unlock"), i18n.tr("password"), QLineEdit.Password)
        if not ok:
            return
        out = self._out_save_path("unlocked.pdf")
        if not out:
            return
        try:
            with self._busy(i18n.tr("unlock")):
                pdf_ops.decrypt_pdf(self.file_path, out, pw)
            self._info("unlocked")
        except PermissionError:
            self._error(i18n.tr("wrong_password"))
        except Exception as e:
            self._error(str(e))

    def export_images(self):
        if not self._need_file():
            return
        dpi_s, ok = QInputDialog.getItem(
            self, i18n.tr("export_images"), i18n.tr("dpi"),
            ["72", "150", "300"], 1, False)
        if not ok:
            return
        fmt, ok = QInputDialog.getItem(
            self, i18n.tr("export_images"), i18n.tr("image_format"),
            ["png", "jpg"], 0, False)
        if not ok:
            return
        out_dir = self._out_folder()
        if not out_dir:
            return
        try:
            with self._busy(i18n.tr("export_images")):
                pdf_ops.pdf_to_images(self.file_path, out_dir,
                                      fmt=fmt, dpi=int(dpi_s))
            self._info("images_exported")
        except Exception as e:
            self._error(str(e))

    def export_text(self):
        if not self._need_file():
            return
        path, _ = QFileDialog.getSaveFileName(
            self, i18n.tr("export_text"),
            os.path.join(self._dialog_dir(), "document.txt"), "Text (*.txt)")
        if not path:
            return
        try:
            with self._busy(i18n.tr("export_text")):
                pdf_ops.extract_text(self.file_path, path)
            self._remember_dir(path)
            self._info("text_exported")
        except Exception as e:
            self._error(str(e))

    def export_word(self):
        if not self._need_file():
            return
        path, _ = QFileDialog.getSaveFileName(
            self, i18n.tr("export_word"),
            os.path.join(self._dialog_dir(), "document.docx"), "Word (*.docx)")
        if not path:
            return
        self.status.showMessage(i18n.tr("export_word_hint"), 6000)
        try:
            with self._busy(i18n.tr("export_word")):
                pdf_ops.pdf_to_word(self.file_path, path)
            self._remember_dir(path)
            self._info("saved")
        except Exception as e:
            self._error(str(e))

    def export_excel(self):
        if not self._need_file():
            return
        path, _ = QFileDialog.getSaveFileName(
            self, i18n.tr("export_excel"),
            os.path.join(self._dialog_dir(), "document.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        self.status.showMessage(i18n.tr("export_excel_hint"), 6000)
        try:
            with self._busy(i18n.tr("export_excel")):
                pdf_ops.pdf_to_excel(self.file_path, path)
            self._remember_dir(path)
            self._info("saved")
        except Exception as e:
            self._error(str(e))

    def images_to_pdf(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, i18n.tr("select_images"), self._dialog_dir(), IMG_FILTER)
        if paths:
            self._images_to_pdf_paths(paths)

    def _images_to_pdf_paths(self, paths):
        out = self._out_save_path("images.pdf")
        if not out:
            return
        try:
            with self._busy(i18n.tr("images_to_pdf")):
                pdf_ops.images_to_pdf(paths, out)
            self._remember_dir(out)
            self._info("saved")
            if self.doc is None and os.path.exists(out):
                self.load_file(out)
        except Exception as e:
            self._error(str(e))

    def manage_ocr_languages(self):
        try:
            from .ocr_dialog import run_manager
            run_manager(self)
        except Exception as exc:
            self._error(str(exc))

    def run_ocr(self):
        if not self._need_file():
            return
        status = pdf_ops.ocr_status()
        if not status["pytesseract"]:
            QMessageBox.warning(self, i18n.tr("ocr"),
                                i18n.tr("ocr_install_help"))
            return
        cmd = status["tesseract"]
        if not cmd:
            QMessageBox.warning(self, i18n.tr("ocr"),
                                i18n.tr("ocr_install_help"))
            return
        if status["error"]:
            QMessageBox.warning(self, i18n.tr("ocr"), status["error"])
            return
        installed = status["languages"]
        if not installed:
            QMessageBox.warning(self, i18n.tr("ocr"),
                                i18n.tr("ocr_install_help"))
            return
        self.status.showMessage(cmd, 4000)

        # اللغات المهمة لهذا البرنامج: عربية + فرنسية + إنجليزية
        wanted = [c for c in pdf_ops.OCR_REQUIRED_LANGS if c in installed]
        missing = [c for c in pdf_ops.OCR_REQUIRED_LANGS
                   if c not in installed]
        if missing:
            QMessageBox.warning(
                self, i18n.tr("ocr"),
                i18n.tr("ocr_missing_lang", ", ".join(missing)) + "\n\n" +
                i18n.tr("ocr_offline"))

        code = ""
        if len(installed) == 1:
            code = next(iter(installed))
        else:
            try:
                from .ocr_dialog import choose_languages
                code = choose_languages(self, installed)
            except Exception as exc:
                self._error(str(exc))
                return
            if not code:
                return
        if not code:
            QMessageBox.warning(self, i18n.tr("ocr"),
                                i18n.tr("ocr_no_langs"))
            return
        out = self._out_save_path("ocr.pdf")
        if not out:
            return
        self._run_task(
            i18n.tr("ocr"),
            proc_tasks.ocr_worker,
            (self.file_path, out, code, self._password),
            lambda _result: (self._remember_dir(out), self._info("ocr_done")))

    # ------------------------------------------------------------------
    # اللغة والمساعدة
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # الوضع الليلي
    # ------------------------------------------------------------------
    def _toggle_dark(self):
        act = getattr(self, "act_dark", None)
        self.set_dark_mode(bool(act and act.isChecked()))

    def set_dark_mode(self, dark, persist=True):
        self.dark_mode = bool(dark)
        set_dark(self.dark_mode)
        app = QApplication.instance()
        if app is not None:
            # لا تُعِد تطبيق نفس QSS عند إنشاء نافذة جديدة بالوضع نفسه.
            if (app.property("ajouby_dark") != self.dark_mode
                    or not app.styleSheet()):
                app.setStyleSheet(build_qss(self.dark_mode))
                app.setProperty("ajouby_dark", self.dark_mode)
        if getattr(self, "_icons_dark", None) != self.dark_mode:
            self._refresh_icons()
            self._icons_dark = self.dark_mode
        if hasattr(self, "home"):
            self.home.set_recent(self.recent)
        act = getattr(self, "act_dark", None)
        if act is not None and act.isChecked() != self.dark_mode:
            act.blockSignals(True)
            act.setChecked(self.dark_mode)
            act.blockSignals(False)
        if persist:
            self.settings.setValue("dark_mode", self.dark_mode)
            self.status.showMessage(
                i18n.tr("dark_mode_on" if self.dark_mode
                        else "dark_mode_off"), 2500)

    def _refresh_icons(self):
        for act in self.findChildren(QAction):
            name = act.property("icon_name")
            if name:
                act.setIcon(theme_icon(
                    name, 26, None, bool(act.property("icon_mirror"))))
        for btn, name in ((getattr(self, "page_menu_btn", None), "page"),
                          (getattr(self, "file_menu_btn", None), "sliders"),
                          (getattr(self, "new_tab_btn", None), "plus")):
            if btn is not None:
                btn.setIcon(theme_icon(name, 26))

    def show_settings(self):
        """فتح إعدادات البرنامج وتطبيق اللغة المختارة فوراً."""
        from .dialogs import SettingsDialog
        dlg = SettingsDialog(i18n.get_language(), self)
        try:
            if dialog_exec(dlg) == QDialog.Accepted:
                code = dlg.selected_language()
                if code and code != i18n.get_language():
                    self.change_language(code)
        finally:
            dlg.deleteLater()

    def change_language(self, code):
        if code not in i18n.LANGUAGES:
            return
        i18n.set_language(code)
        self.settings.setValue("language", code)
        app = QApplication.instance()
        if app is not None:
            app.setLayoutDirection(
                Qt.RightToLeft if i18n.is_rtl(code) else Qt.LeftToRight)
        self._retranslate()
        self.status.showMessage(i18n.tr("language_changed"), 3000)

    def show_guide(self):
        from .dialogs import GuideDialog
        dlg = GuideDialog(self)
        dialog_exec(dlg)

    def show_library(self):
        """فتح مكتبة PDF؛ يُفتح الملف المختار في القارئ بعد إغلاق المكتبة"""
        from .library import LibraryDialog
        dlg = LibraryDialog(self.library, self)
        path = None
        try:
            dialog_exec(dlg)
            path = dlg.pending_open
        finally:
            dlg.deleteLater()
        if path:
            self.load_file(path)

    def show_about(self):
        QMessageBox.about(self, i18n.tr("about"),
                          i18n.tr("about_text") + f"\n\nv{__version__}")

    # ------------------------------------------------------------------
    # السحب والإفلات
    # ------------------------------------------------------------------
    def _drop_paths(self, paths):
        pdfs = [p for p in paths if p.lower().endswith(".pdf")]
        images = [p for p in paths if p.lower().endswith(IMG_EXTS)]
        if len(pdfs) == 1:
            self.load_file(pdfs[0], new_tab=True)
        elif len(pdfs) > 1:
            self._merge_paths(pdfs)
        elif images:
            self._images_to_pdf_paths(images)

    def dragEnterEvent(self, ev):
        urls = ev.mimeData().urls() if ev.mimeData() else []
        for url in urls:
            if url.isLocalFile():
                path = url.toLocalFile().lower()
                if path.endswith(".pdf") or path.endswith(IMG_EXTS):
                    ev.acceptProposedAction()
                    self.home.set_drag_active(True)
                    return
        ev.ignore()

    def dragMoveEvent(self, ev):
        ev.acceptProposedAction()

    def dragLeaveEvent(self, ev):
        self.home.set_drag_active(False)
        super().dragLeaveEvent(ev)

    def dropEvent(self, ev):
        self.home.set_drag_active(False)
        urls = ev.mimeData().urls() if ev.mimeData() else []
        paths = [u.toLocalFile() for u in urls if u.isLocalFile()]
        if paths:
            ev.acceptProposedAction()
            self._drop_paths(paths)

    # ------------------------------------------------------------------
    # أحداث النافذة
    # ------------------------------------------------------------------
    def eventFilter(self, obj, ev):
        """Ctrl + عجلة الفأرة = تكبير/تصغير"""
        try:
            if (self.doc is not None and ev.type() == QEvent.Wheel
                    and ev.modifiers() & Qt.ControlModifier):
                delta = ev.angleDelta().y()
                if delta > 0:
                    self.zoom_in()
                elif delta < 0:
                    self.zoom_out()
                ev.accept()
                return True
        except Exception:
            pass
        return super().eventFilter(obj, ev)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if hasattr(self, "home"):
            self.home.set_compact(self.height() < 660)
            self.home.reflow(self.scroll.viewport().width())
        self._update_sidebar()
        self._update_thumbs_visible()
        self._schedule_refit()

    def showEvent(self, ev):
        super().showEvent(ev)
        if self._first_show:
            self._first_show = False
            fit_window_to_screen(self)
            self.home.set_compact(self.height() < 660)
            self.home.reflow(self.scroll.viewport().width())
            self._schedule_refit()

    def closeEvent(self, ev):
        # اسأل عن كل تبويب فيه تعديلات غير محفوظة
        for i, st in enumerate(self._tab_states):
            if st.doc is not None and st.dirty:
                self._activate_tab(i)
                if not self._confirm_discard():
                    ev.ignore()
                    return
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("sidebar_visible", self._sidebar_user_visible)
        self._search_cancel = True
        self.doc = None
        if self._task_proc is not None:
            # إلغاء تعاوني ثم انتظار محدود، وليس انتظاراً بلا نهاية.
            if self._task_cancel is not None:
                self._task_cancel.set()
            if self._task_proc.is_alive():
                self._task_proc.join(2)
            if self._task_proc.is_alive():
                self._task_proc.terminate()
                self._task_proc.join(1)
            self._task_proc = None
        if self._task_timer is not None:
            self._task_timer.stop()
        if self._task_dialog is not None:
            self._task_dialog.close()
        if self._task_conn is not None:
            try:
                self._task_conn.close()
            except Exception:
                pass
        self._task_conn = None
        for st in self._tab_states:
            self._release_tab_resources(st)
        self._tab_states = []
        self._clear_pages()
        self._thumb_cache.clear()
        self._thumb_loaded.clear()
        self._edit_models = {}
        self.edit_command_stack.clear()
        if hasattr(self, "thumb_list"):
            self.thumb_list.verticalScrollBar().blockSignals(True)
            self.thumb_list.blockSignals(True)
            self.thumb_list.clear()
            self.thumb_list.blockSignals(False)
            self.thumb_list.verticalScrollBar().blockSignals(False)
        self.search_hits = {}
        self.doc = None
        ev.accept()
