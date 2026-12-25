# -*- coding: utf-8 -*-
"""OCR language manager and multi-language picker (1.7)."""

from __future__ import annotations

from .qt_compat import (
    Qt, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QPushButton,
    QDialogButtonBox, QMessageBox, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QApplication, dialog_exec,
    fit_window_to_screen,
)
from . import i18n, ocr_langs


def _mb(size):
    return "%.1f MB" % (size / 1048576.0) if size else "-"


class OCRLanguageManagerDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(i18n.tr("ocr_manager"))
        self.resize(760, 540)
        self.discovery = None
        root = QVBoxLayout(self)
        hint = QLabel(i18n.tr("ocr_manager_hint"))
        hint.setWordWrap(True)
        root.addWidget(hint)

        top = QHBoxLayout()
        top.addWidget(QLabel(i18n.tr("ocr_variant")))
        self.variant = QComboBox()
        self.variant.addItem(i18n.tr("ocr_variant_fast"), "fast")
        self.variant.addItem(i18n.tr("ocr_variant_best"), "best")
        top.addWidget(self.variant)
        self.refresh_btn = QPushButton(i18n.tr("ocr_refresh"))
        self.refresh_btn.clicked.connect(self.refresh)
        top.addWidget(self.refresh_btn)
        top.addStretch(1)
        self.status = QLabel("")
        top.addWidget(self.status)
        root.addLayout(top)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([
            "", i18n.tr("ocr_lang"), i18n.tr("ocr_native"),
            i18n.tr("ocr_code"), i18n.tr("ocr_size"),
            i18n.tr("ocr_rtl")])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.table, 1)

        self.note = QLabel(i18n.tr("ocr_offline"))
        self.note.setWordWrap(True)
        root.addWidget(self.note)

        buttons = QDialogButtonBox()
        self.download_btn = buttons.addButton(
            i18n.tr("ocr_download_selected"),
            QDialogButtonBox.ActionRole)
        self.close_btn = buttons.addButton(QDialogButtonBox.Close)
        self.close_btn.setText(i18n.tr("close"))
        self.download_btn.clicked.connect(self.download_selected)
        self.close_btn.clicked.connect(self.accept)
        root.addWidget(buttons)
        self.refresh()

    def showEvent(self, ev):
        super().showEvent(ev)
        fit_window_to_screen(self)

    def refresh(self):
        try:
            self.discovery = ocr_langs.discover()
            rows = ocr_langs.installable_languages(self.discovery.installed)
        except Exception as exc:
            QMessageBox.warning(self, self.windowTitle(), str(exc))
            return
        self.table.setRowCount(0)
        variant = self.variant.currentData()
        for row in rows:
            r = self.table.rowCount()
            self.table.insertRow(r)
            check = QTableWidgetItem("")
            if row["installed"]:
                check.setFlags(Qt.ItemIsEnabled)
            else:
                check.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
                check.setCheckState(Qt.Unchecked)
            self.table.setItem(r, 0, check)
            self.table.setItem(r, 1, QTableWidgetItem(row["name"]))
            self.table.setItem(r, 2, QTableWidgetItem(row["native"]))
            self.table.setItem(r, 3, QTableWidgetItem(row["code"]))
            size = row["best_size"] if variant == "best" else row["fast_size"]
            self.table.setItem(r, 4, QTableWidgetItem(_mb(size)))
            self.table.setItem(r, 5, QTableWidgetItem(
                "RTL" if row["rtl"] else ""))
        installed = len(self.discovery.installed)
        self.status.setText(i18n.tr("ocr_installed_count", installed))
        if not self.discovery.tesseract:
            self.status.setText(i18n.tr("ocr_install_help").split("\n")[0])

    def selected_codes(self):
        codes = []
        for r in range(self.table.rowCount()):
            item = self.table.item(r, 0)
            if item is not None and item.checkState() == Qt.Checked:
                codes.append(self.table.item(r, 3).text())
        return codes

    def download_selected(self):
        codes = self.selected_codes()
        if not codes:
            QMessageBox.information(self, self.windowTitle(),
                                    i18n.tr("ocr_select_one"))
            return
        variant = self.variant.currentData()
        total = sum(ocr_langs.pack_size(c, variant) for c in codes)
        answer = QMessageBox.question(
            self, self.windowTitle(),
            i18n.tr("ocr_download_confirm", len(codes), _mb(total)) + "\n\n" +
            i18n.tr("ocr_offline"),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        self.download_btn.setEnabled(False)
        from .qt_compat import QProgressDialog
        prog = QProgressDialog(i18n.tr("ocr_download_selected"),
                               i18n.tr("cancel"), 0, 100, self)
        prog.setWindowTitle(self.windowTitle())
        prog.setWindowModality(Qt.WindowModal)
        prog.setMinimumDuration(0)
        prog.setAutoClose(False)
        prog.setValue(0)
        total_bytes = max(1, sum(ocr_langs.pack_size(c, variant)
                                 for c in codes))

        def on_progress(n):
            if prog.wasCanceled():
                return False
            prog.setValue(min(99, int(n * 100 / total_bytes)))
            QApplication.processEvents()
            return True

        try:
            dest = ocr_langs.install_target_dir()
            ocr_langs.install_languages(
                codes, dest_dir=dest, variant=variant, confirmed=True,
                progress=on_progress)
            prog.setValue(100)
            QMessageBox.information(self, self.windowTitle(),
                                    i18n.tr("ocr_download_done"))
        except getattr(ocr_langs, "DownloadCancelled", Exception) as exc:
            QMessageBox.information(self, self.windowTitle(),
                                    i18n.tr("cancel") + ": " + str(exc))
        except Exception as exc:
            QMessageBox.warning(self, self.windowTitle(),
                                i18n.tr("ocr_download_failed", str(exc)))
        finally:
            prog.close()
            self.download_btn.setEnabled(True)
            self.refresh()


class OCRLanguagePickDialog(QDialog):
    """Multi-select installed packs for one document."""

    def __init__(self, installed, parent=None):
        super().__init__(parent)
        self.setWindowTitle(i18n.tr("ocr_lang"))
        self.resize(420, 460)
        self.installed = sorted(installed)
        self._checks = {}
        root = QVBoxLayout(self)
        root.addWidget(QLabel(i18n.tr("ocr_pick_multi")))
        from .qt_compat import QTreeWidget, QTreeWidgetItem
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([i18n.tr("ocr_lang"),
                                   i18n.tr("ocr_code")])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        required = [c for c in pdf_required() if c in self.installed]
        for code in self.installed:
            name = ocr_langs.OCR_CATALOG.get(code, (code,))[0]
            item = QTreeWidgetItem(["%s%s" % (
                name, " (RTL)" if ocr_langs.is_rtl(code) else ""), code])
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(0, Qt.Checked if code in required
                               else Qt.Unchecked)
            item.setData(0, Qt.UserRole, code)
            self.tree.addTopLevelItem(item)
        root.addWidget(self.tree, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok |
                                   QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(i18n.tr("ok"))
        buttons.button(QDialogButtonBox.Cancel).setText(i18n.tr("cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def showEvent(self, ev):
        super().showEvent(ev)
        fit_window_to_screen(self)

    def selected(self):
        out = []
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            if item.checkState(0) == Qt.Checked:
                out.append(item.data(0, Qt.UserRole))
        return ocr_langs.normalize_lang_code(out)


def pdf_required():
    return ["ara", "fra", "eng"]


def choose_languages(parent, installed):
    if not installed:
        return ""
    dlg = OCRLanguagePickDialog(installed, parent)
    if dialog_exec(dlg):
        return dlg.selected()
    return ""


def run_manager(parent=None):
    dlg = OCRLanguageManagerDialog(parent)
    dialog_exec(dlg)
    return 0
