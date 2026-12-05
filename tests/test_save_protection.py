# -*- coding: utf-8 -*-
"""اختبار حفظ PDF محمي: بقاء التشفير وكلمة المرور، وذرّية Save As."""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ajoubi.qt_compat import (  # noqa: E402
    QApplication, QSettings, QMessageBox, QFileDialog, QInputDialog,
)

QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning = staticmethod(lambda *a, **k: None)
QMessageBox.critical = staticmethod(lambda *a, **k: None)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Discard)

QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, tempfile.mkdtemp())

import pymupdf as fitz  # noqa: E402
from ajoubi import i18n  # noqa: E402

i18n.set_language("ar")
app = QApplication([])
tmp = tempfile.mkdtemp()

source = os.path.join(tmp, "plain.pdf")
doc = fitz.open()
page = doc.new_page(width=400, height=300)
page.insert_text((30, 40), "protected text", fontsize=12)
doc.save(source)
doc.close()

protected = os.path.join(tmp, "protected.pdf")
doc = fitz.open(source)
doc.save(protected, encryption=fitz.PDF_ENCRYPT_AES_256,
         owner_pw="owner-pass", user_pw="user-pass")
doc.close()

from ajoubi.main_window import MainWindow  # noqa: E402

original_get_text = QInputDialog.getText
QInputDialog.getText = staticmethod(lambda *a, **k: ("user-pass", True))
try:
    w = MainWindow()
    assert w.load_file(protected) is True
    w.rotate_page(90)
    assert w.save() is True
finally:
    QInputDialog.getText = original_get_text

# الملف المحفوظ ما زال مشفراً ويقبل كلمتي المرور الأصلية.
check = fitz.open(protected)
assert check.needs_pass, "encryption was lost after Save"
assert check.authenticate("user-pass") in (2, 6), "user password changed"
assert check.authenticate("owner-pass") in (4, 6), "owner password changed"
assert "protected text" in check[0].get_text()
assert check[0].rotation == 90
check.close()

# Save As إلى مسار جديد يحافظ أيضاً على التشفير.
target = os.path.join(tmp, "copy.pdf")
original_save = QFileDialog.getSaveFileName
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (target, ""))
try:
    assert w.save_as() is True
finally:
    QFileDialog.getSaveFileName = original_save
assert w.file_path == target
copy_doc = fitz.open(target)
assert copy_doc.needs_pass, "encryption was lost after Save As"
assert copy_doc.authenticate("user-pass") in (2, 6)
copy_doc.close()

# الملف الأصلي لم يُحذف أو يُستبدل عند Save As.
assert os.path.exists(protected)

# الضغط يحافظ على التشفير والجودة النصية.
from ajoubi import pdf_ops  # noqa: E402
compressed = os.path.join(tmp, "compressed.pdf")
pdf_ops.compress_pdf(protected, compressed, password="user-pass")
comp = fitz.open(compressed)
assert comp.needs_pass, "encryption was lost after compression"
assert comp.authenticate("user-pass") in (2, 6)
assert "protected text" in comp[0].get_text()
comp.close()

# الحفظ التزايدي يحافظ على بايتات التوقيع الأصلية وعلى SigFlags.
signed = os.path.join(tmp, "signed.pdf")
doc = fitz.open()
doc.new_page().insert_text((72, 72), "signed text")
doc.xref_set_key(doc.pdf_catalog(), "AcroForm", "<</SigFlags 3>>")
doc.save(signed)
doc.close()
before = open(signed, "rb").read()
w2 = MainWindow()
assert w2.load_file(signed) is True
assert w2._doc_is_signed() is True
w2.rotate_page(90)

# تعديل مستند موقّع يتطلب تأكيداً صريحاً؛ الإلغاء لا يغيّر الملف.
old_warning = QMessageBox.warning
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Cancel)
assert w2.save() is False
assert open(signed, "rb").read() == before
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Save)
assert w2.save() is True
QMessageBox.warning = old_warning

after = open(signed, "rb").read()
assert after.startswith(before), "incremental save changed signed bytes"
signed_doc = fitz.open(signed)
assert signed_doc.get_sigflags() > 0, "signature flag was lost"
signed_doc.close()
w2.close()

# على Windows: إذا كان هدف Save As مفتوحاً حصرياً يفشل الاستبدال بأمان
# ويبقى المستند الأصلي مفتوحاً دون فقدان بيانات.
if os.name == "nt":
    import ctypes
    locked = os.path.join(tmp, "locked.pdf")
    with open(locked, "wb") as fh:
        fh.write(b"old")
    errors = []
    old_critical = QMessageBox.critical
    QMessageBox.critical = staticmethod(lambda *a, **k: errors.append(a))
    old_save = QFileDialog.getSaveFileName
    QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (locked, ""))
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.CreateFileW(
        locked, 0x80000000, 0, None, 3, 0, None)
    try:
        assert handle != ctypes.c_void_p(-1).value
        assert w.save_as() is False
        assert errors, "failure was not reported"
        assert w.file_path != locked, "file path changed after failed save"
        assert w.doc is not None and not w.doc.is_closed
        kernel32.CloseHandle(handle)
        handle = ctypes.c_void_p(-1).value
        with open(locked, "rb") as fh:
            assert fh.read() == b"old", "locked target was overwritten"
    finally:
        if handle != ctypes.c_void_p(-1).value:
            kernel32.CloseHandle(handle)
        QMessageBox.critical = old_critical
        QFileDialog.getSaveFileName = old_save

w.close()
print("SAVE PROTECTION OK: encryption and passwords preserved")
print("SIGNATURE INCREMENTAL SAVE OK")
if os.name == "nt":
    print("WINDOWS ATOMIC SAVE FAILURE OK")
