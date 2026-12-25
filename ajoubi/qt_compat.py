# -*- coding: utf-8 -*-
"""طبقة توافق Qt: PySide6 (ويندوز 10+) أو PySide2 (ويندوز 7/8)
الاستيراد دائماً من هذه الوحدة بدلاً من PySide مباشرة"""

try:
    # ---------- Qt 6 (PySide6) ----------
    IS_QT6 = True

    from PySide6.QtCore import (
        Qt, QSettings, QRectF, QSize, QPointF, QTimer, QUrl, QEvent,
        QThread, Signal,
    )
    from PySide6.QtGui import (
        QAction, QActionGroup, QImage, QPixmap, QPainter, QColor, QKeySequence,
        QIcon, QPixmapCache, QPen, QBrush, QFont, QPolygonF, QPainterPath,
    )
    from PySide6.QtWidgets import (
        QMainWindow, QApplication, QWidget, QLabel, QScrollArea, QVBoxLayout,
        QHBoxLayout, QGridLayout, QListWidget, QListWidgetItem, QToolBar,
        QStatusBar, QFileDialog, QMessageBox, QInputDialog, QSpinBox, QLineEdit,
        QToolButton, QSizePolicy, QSplitter, QDialog, QDialogButtonBox,
        QRadioButton, QTableWidget, QTableWidgetItem, QHeaderView, QButtonGroup,
        QPushButton, QTextBrowser, QFrame, QMenu, QComboBox, QListView,
        QAbstractItemView, QTabBar, QCheckBox, QProgressDialog,
        QTreeWidget, QTreeWidgetItem,
    )

    def app_exec(app):
        return app.exec()

    def dialog_exec(dlg):
        return dlg.exec()


except ImportError:
    # ---------- Qt 5 (PySide2) - ويندوز 7/8 ----------
    IS_QT6 = False

    from PySide2.QtCore import (
        Qt, QSettings, QRectF, QSize, QPointF, QTimer, QUrl, QEvent,
        QThread, Signal,
    )
    from PySide2.QtGui import (
        QImage, QPixmap, QPainter, QColor, QKeySequence, QIcon, QPixmapCache,
        QPen, QBrush, QFont, QPolygonF, QPainterPath,
    )
    from PySide2.QtWidgets import (
        QMainWindow, QApplication, QWidget, QLabel, QScrollArea, QVBoxLayout,
        QHBoxLayout, QGridLayout, QListWidget, QListWidgetItem, QToolBar,
        QStatusBar, QFileDialog, QMessageBox, QInputDialog, QSpinBox, QLineEdit,
        QToolButton, QSizePolicy, QSplitter, QDialog, QDialogButtonBox,
        QRadioButton, QTableWidget, QTableWidgetItem, QHeaderView, QButtonGroup,
        QPushButton, QTextBrowser, QFrame, QMenu, QComboBox, QListView,
        QAbstractItemView, QTabBar, QCheckBox, QProgressDialog,
        QTreeWidget, QTreeWidgetItem,
        QAction, QActionGroup,  # في Qt5 هذه في QtWidgets
    )

    def app_exec(app):
        return app.exec_()

    def dialog_exec(dlg):
        return dlg.exec_()


def enable_high_dpi():
    """تمكين دقة الشاشات العالية (ضروري على Qt5، افتراضي في Qt6)"""
    if not IS_QT6:
        QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
        QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
        try:
            # Keep fractional scale factors (e.g. 150%) instead of rounding
            # them up to 200%, so QScreen reports the real available desktop
            # and windows fit on screen. Must run before QApplication().
            QApplication.setHighDpiScaleFactorRoundingPolicy(
                Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        except Exception:
            pass


def fit_window_to_screen(widget, margin=0):
    """Clamp a top-level window's frame into the current screen's available area.

    Qt's default window sizes are logical pixels and do not account for the
    Windows title bar or the taskbar.  On small or scaled displays the bottom
    of the window (and dialog buttons) can end up off-screen.  This helper
    keeps the requested size when it fits, shrinks only as much as needed
    (never below the widget's minimum size) and moves the frame back inside
    the available geometry while preserving native frame margins.
    """
    try:
        if widget is None or widget.isMaximized() or widget.isFullScreen():
            return
        screen = None
        try:
            screen = widget.screen()
        except Exception:
            screen = None
        if screen is None:
            screen = QApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        geom = widget.geometry()
        frame = widget.frameGeometry()
        # Native frame margins (e.g. the 30px title bar on Windows).
        left = max(0, geom.x() - frame.x())
        top = max(0, geom.y() - frame.y())
        right = max(0, (frame.x() + frame.width()) -
                    (geom.x() + geom.width()))
        bottom = max(0, (frame.y() + frame.height()) -
                     (geom.y() + geom.height()))
        max_w = avail.width() - left - right - 2 * margin
        max_h = avail.height() - top - bottom - 2 * margin
        if max_w <= 0 or max_h <= 0:
            return
        new_w = min(widget.width(), max(widget.minimumWidth(), max_w))
        new_h = min(widget.height(), max(widget.minimumHeight(), max_h))
        if new_w != widget.width() or new_h != widget.height():
            widget.resize(new_w, new_h)
        frame_w = new_w + left + right
        frame_h = new_h + top + bottom
        fx = geom.x() - left
        fy = geom.y() - top
        min_fx = avail.x() + margin
        min_fy = avail.y() + margin
        max_fx = avail.x() + avail.width() - margin - frame_w
        max_fy = avail.y() + avail.height() - margin - frame_h
        new_fx = min(max(fx, min_fx), max_fx) if max_fx >= min_fx else min_fx
        new_fy = min(max(fy, min_fy), max_fy) if max_fy >= min_fy else min_fy
        if new_fx != fx or new_fy != fy:
            # QWidget.move() positions the top-level frame (including the
            # native title bar), so pass frame coordinates directly.
            widget.move(new_fx, new_fy)
    except Exception:
        pass


def _base_dir():
    import os
    import sys
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def app_icon_path():
    """مسار أيقونة البرنامج (يعمل في التطوير وفي الملف المجمّع)"""
    import os
    return os.path.join(_base_dir(), "assets", "ajouby.ico")


def app_png_path():
    """مسار نسخة PNG من الأيقونة (لشاشة الترحيب)"""
    import os
    return os.path.join(_base_dir(), "assets", "ajouby.png")
