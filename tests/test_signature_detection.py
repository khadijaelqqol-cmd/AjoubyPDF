# -*- coding: utf-8 -*-
"""كشف التوقيعات المخفية/المتعددة بدون SigFlags + الحفظ التزايدي الذرّي."""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ajoubi.qt_compat import QApplication, QSettings, QMessageBox  # noqa: E402

QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.critical = staticmethod(lambda *a, **k: None)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Save)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Discard)
QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, tempfile.mkdtemp())

import pymupdf as fitz  # noqa: E402
from ajoubi import pdf_ops  # noqa: E402

app = QApplication([])
tmp = tempfile.mkdtemp()


def add_field(doc, name, hidden=False, with_ft=True, with_v=True):
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.xref_set_key(xref, "Type", "/Annot")
    doc.xref_set_key(xref, "Subtype", "/Widget")
    doc.xref_set_key(xref, "T", "(%s)" % name)
    doc.xref_set_key(xref, "Rect", "[0 0 0 0]")
    if hidden:
        doc.xref_set_key(xref, "F", "2")
    if with_ft:
        doc.xref_set_key(xref, "FT", "/Sig")
    if with_v:
        doc.xref_set_key(
            xref, "V",
            "<< /Type /Sig /ByteRange [0 0 0 0] /Contents <00> >>")
    return xref


def make_pdf(path, fields):
    doc = fitz.open()
    doc.new_page()
    refs = [add_field(doc, *args, **kwargs) for args, kwargs in fields]
    doc.xref_set_key(
        doc.pdf_catalog(), "AcroForm",
        "<< /Fields [%s] >>" % " ".join("%d 0 R" % r for r in refs))
    doc.save(path)
    doc.close()


def open_pdf(path):
    doc = fitz.open(path)
    try:
        return pdf_ops.pdf_has_signature(doc), pdf_ops.pdf_signature_count(doc)
    finally:
        doc.close()


hidden = os.path.join(tmp, "hidden.pdf")
make_pdf(hidden, [(("Hidden",), {"hidden": True})])
assert fitz.open(hidden).get_sigflags() <= 0
assert open_pdf(hidden) == (True, 1), open_pdf(hidden)

multi = os.path.join(tmp, "multi.pdf")
make_pdf(multi, [(("A",), {}), (("B",), {})])
assert open_pdf(multi) == (True, 2), open_pdf(multi)

value_only = os.path.join(tmp, "value-only.pdf")
make_pdf(value_only, [(("ValOnly",), {"with_ft": False})])
assert open_pdf(value_only) == (True, 1), open_pdf(value_only)

plain = os.path.join(tmp, "plain.pdf")
doc = fitz.open()
doc.new_page().insert_text((72, 72), "plain")
doc.save(plain)
doc.close()
assert open_pdf(plain) == (False, 0), open_pdf(plain)
print("SIGNATURE DETECTION OK: hidden, multiple, no SigFlags, V-only")

# الحفظ التزايدي الذرّي: تعديل مستند موقّع مخفي بدون SigFlags.
from ajoubi.main_window import MainWindow  # noqa: E402
from ajoubi import i18n  # noqa: E402
i18n.set_language("ar")

w = MainWindow()
assert w.load_file(hidden) is True
assert w._doc_is_signed() is True
before = open(hidden, "rb").read()
w.on_highlight(0, (fitz.Point(10, 10), fitz.Point(100, 30)))
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Cancel)
assert w.save() is False
assert open(hidden, "rb").read() == before
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Save)
assert w.save() is True
after = open(hidden, "rb").read()
assert after.startswith(before), "not incremental"
assert open_pdf(hidden) == (True, 1)
assert not any(n.endswith(".ajouby_inc_tmp") for n in os.listdir(tmp))
print("ATOMIC INCREMENTAL SAVE OK: original prefix + signature kept")

# فشل الاستبدال: الأصل يبقى دون تغيير ويُزال المؤقت.
w.on_highlight(0, (fitz.Point(10, 10), fitz.Point(100, 30)))
before = open(hidden, "rb").read()
real_replace = os.replace


def fail_replace(*args, **kwargs):
    raise OSError("simulated locked target")


os.replace = fail_replace
try:
    assert w.save() is False
finally:
    os.replace = real_replace
assert open(hidden, "rb").read() == before, "original changed on failure"
assert w.doc is not None and not w.doc.is_closed
assert not any(n.endswith(".ajouby_inc_tmp") for n in os.listdir(tmp))
w.close()
print("ATOMIC INCREMENTAL FAILURE OK: original unchanged")
print("ALL SIGNATURE DETECTION TESTS PASSED")
