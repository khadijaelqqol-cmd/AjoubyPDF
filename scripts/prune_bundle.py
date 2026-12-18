#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Trim a PyInstaller onedir bundle down to runtime essentials.

Usage:
    python scripts\\prune_bundle.py dist\\_new_win10\\AjoubyPDF

Only removes libraries/plugins/models that Ajouby PDF never loads:
* optional NumPy (kept optional by pytesseract and openpyxl),
* PyMuPDF layout-analysis ONNX models and development headers/libs,
* unused Qt Quick/QML/OpenGL/Network/Svg/Pdf binaries, translations
  and plugins (the app only uses QtCore, QtGui and QtWidgets).
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

# Directories (relative to the bundle's _internal folder, or bundle root).
REMOVE_DIRS = (
    "numpy",
    "numpy.libs",
    "numpy-*.dist-info",
    "pymupdf/layout",
    "pymupdf/mupdf-devel",
    "PySide6/translations",
    "PySide2/translations",
    "PySide6/plugins/platforminputcontexts",
    "PySide6/plugins/tls",
    "PySide6/plugins/networkinformation",
    "PySide6/plugins/iconengines",
    "PySide6/plugins/generic",
    "PySide2/plugins/platforminputcontexts",
    "PySide2/plugins/tls",
    "PySide2/plugins/networkinformation",
    "PySide2/plugins/iconengines",
    "PySide2/plugins/generic",
)

# Individual files: Qt binaries for modules the app never imports.
REMOVE_FILES = (
    "PySide6/opengl32sw.dll",
    "PySide6/Qt6Quick.dll",
    "PySide6/Qt6Qml.dll",
    "PySide6/Qt6QmlModels.dll",
    "PySide6/Qt6QmlMeta.dll",
    "PySide6/Qt6QmlWorkerScript.dll",
    "PySide6/Qt6QuickControls2.dll",
    "PySide6/Qt6QuickTemplates2.dll",
    "PySide6/Qt6OpenGL.dll",
    "PySide6/Qt6OpenGLWidgets.dll",
    "PySide6/Qt6Pdf.dll",
    "PySide6/Qt6PdfWidgets.dll",
    "PySide6/Qt6PdfQuick.dll",
    "PySide6/Qt6Network.dll",
    "PySide6/Qt6Svg.dll",
    "PySide6/Qt6SvgWidgets.dll",
    "PySide6/Qt6DBus.dll",
    "PySide6/Qt6VirtualKeyboard.dll",
    "PySide6/plugins/imageformats/qsvg.dll",
    "PySide6/plugins/imageformats/qpdf.dll",
    "PySide6/plugins/platforms/qdirect2d.dll",
    "PySide6/plugins/platforms/qminimal.dll",
    "PySide2/opengl32sw.dll",
    "PySide2/d3dcompiler_47.dll",
    "PySide2/Qt5Quick.dll",
    # PySide2's pyside2.abi3.dll hard-depends on Qt5Qml/Qt5Network; keep both.
    "PySide2/Qt5QmlModels.dll",
    "PySide2/Qt5QuickControls2.dll",
    "PySide2/Qt5QuickTemplates2.dll",
    "PySide2/Qt5OpenGL.dll",
    "PySide2/Qt5Pdf.dll",
    "PySide2/Qt5Svg.dll",
    "PySide2/Qt5SvgWidgets.dll",
    "PySide2/Qt5DBus.dll",
    "PySide2/Qt5VirtualKeyboard.dll",
    "PySide2/plugins/imageformats/qsvg.dll",
    "PySide2/plugins/imageformats/qpdf.dll",
    "PySide2/plugins/platforms/qdirect2d.dll",
    "PySide2/plugins/platforms/qminimal.dll",
)


def _size(path):
    if path.is_file():
        return path.stat().st_size
    total = 0
    for child in path.rglob("*"):
        if child.is_file():
            total += child.stat().st_size
    return total


def prune(bundle_root):
    root = Path(bundle_root)
    internal = root / "_internal"
    base = internal if internal.is_dir() else root
    removed_bytes = 0
    removed = []

    for pattern in REMOVE_DIRS:
        for target in base.glob(pattern):
            if not target.exists():
                continue
            size = _size(target)
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()
            removed_bytes += size
            removed.append((target.relative_to(base).as_posix(), size))

    for relative in REMOVE_FILES:
        target = base / relative
        if not target.is_file():
            continue
        size = _size(target)
        target.unlink()
        removed_bytes += size
        removed.append((relative, size))

    return removed, removed_bytes


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1:
        print(__doc__)
        return 2
    root = Path(argv[0])
    if not root.is_dir():
        print("Bundle folder not found: %s" % root)
        return 1
    removed, total = prune(root)
    print("Pruned %d items (%.1f MB) from %s" % (
        len(removed), total / 1_000_000.0, root))
    for name, size in sorted(removed, key=lambda item: -item[1])[:12]:
        print("  %-55s %6.1f MB" % (name, size / 1_000_000.0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
