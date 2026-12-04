# -*- coding: utf-8 -*-
"""اختبارات OCR: الاكتشاف، غياب الحزم، الفشل الآمن، والتكامل إن توفر Tesseract."""

import os
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import pymupdf as fitz  # noqa: E402
from ajoubi import pdf_ops  # noqa: E402

tmp = tempfile.mkdtemp()

# --- واجهة الحالة تعمل دائماً حتى لو لم يكن Tesseract مثبتاً ---
status = pdf_ops.ocr_status()
assert set(status) >= {"pytesseract", "tesseract", "languages", "missing",
                       "error"}
assert isinstance(status["languages"], set)
assert isinstance(status["missing"], list)
print("OCR STATUS OK:", "tesseract=%s" % bool(status["tesseract"]),
      "pytesseract=%s" % status["pytesseract"],
      "missing=%s" % ",".join(status["missing"]) or "none")

# --- غياب حزمة مطلوبة يعطي رسالة واضحة قبل أي معالجة ---
original_status = pdf_ops.ocr_status
try:
    pdf_ops.ocr_status = lambda: {
        "pytesseract": True,
        "tesseract": r"C:\Tesseract-OCR\tesseract.exe",
        "languages": {"eng", "fra"},
        "missing": ["ara"],
        "error": "",
    }
    try:
        pdf_ops._check_ocr_languages("ara+fra+eng")
    except pdf_ops.OCRUnavailableError as exc:
        assert "ara" in str(exc)
    else:
        raise AssertionError("missing language pack was not reported")
finally:
    pdf_ops.ocr_status = original_status

# --- فشل OCR أثناء الصفحة الثانية ينظف الملف الجزئي ولا ينهار ---
src = os.path.join(tmp, "scan.pdf")
doc = fitz.open()
for _ in range(2):
    doc.new_page(width=300, height=200)
doc.save(src)
doc.close()

empty_pdf = fitz.open()
empty_pdf.new_page(width=100, height=100)
empty_bytes = empty_pdf.tobytes()
empty_pdf.close()

calls = {"n": 0}


def flaky_ocr(*args, **kwargs):
    calls["n"] += 1
    if calls["n"] == 1:
        return empty_bytes
    raise RuntimeError("engine stopped")


fake = types.ModuleType("pytesseract")
fake.image_to_pdf_or_hocr = flaky_ocr
old_module = sys.modules.get("pytesseract")
sys.modules["pytesseract"] = fake
out = os.path.join(tmp, "ocr_failed.pdf")
try:
    pdf_ops.ocr_status = lambda: {
        "pytesseract": True,
        "tesseract": r"C:\Tesseract-OCR\tesseract.exe",
        "languages": {"ara", "fra", "eng"},
        "missing": [],
        "error": "",
    }
    try:
        pdf_ops.ocr_pdf(src, out, "ara+fra+eng", dpi=72)
    except pdf_ops.OCRUnavailableError as exc:
        assert "page 2" in str(exc)
    else:
        raise AssertionError("OCR page failure was not reported")
    assert not os.path.exists(out), "partial OCR output was not removed"
finally:
    pdf_ops.ocr_status = original_status
    if old_module is None:
        sys.modules.pop("pytesseract", None)
    else:
        sys.modules["pytesseract"] = old_module

# --- تكامل حقيقي فقط عند توفر Tesseract وحزم ara/fra/eng ---
real = pdf_ops.ocr_status()
required = set(pdf_ops.OCR_REQUIRED_LANGS)
if real["tesseract"] and real["pytesseract"] and required <= real["languages"]:
    sample = os.path.join(tmp, "trilingual.pdf")
    d = fitz.open()
    page = d.new_page(width=1100, height=500)
    page.insert_text((60, 90), "Hello English", fontsize=34)
    page.insert_text((60, 160), "Bonjour le monde", fontsize=34)
    page.insert_htmlbox(
        fitz.Rect(60, 210, 1040, 330),
        '<div dir="rtl" style="font-size:34px">مرحبا بالعالم</div>')
    d.save(sample)
    d.close()
    result = os.path.join(tmp, "trilingual_ocr.pdf")
    pdf_ops.ocr_pdf(sample, result, "ara+fra+eng", dpi=300)
    with fitz.open(result) as rd:
        text = rd[0].get_text()
    assert "Hello" in text or "English" in text, "English OCR missing"
    assert "Bonjour" in text or "monde" in text, "French OCR missing"
    assert any("\u0600" <= ch <= "\u06FF" for ch in text), "Arabic OCR missing"
    print("REAL OCR ara/fra/eng + RTL OK")
else:
    print("REAL OCR SKIPPED: Tesseract or ara/fra/eng packs are not installed")

# --- فشل OCR من الواجهة لا يغلق المستند ولا ينهار البرنامج ---
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from ajoubi.qt_compat import (  # noqa: E402
    QApplication, QMessageBox, QSettings, QInputDialog,
)

QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope,
                  tempfile.mkdtemp())
QMessageBox.information = staticmethod(lambda *a, **k: None)
warnings = []
QMessageBox.warning = staticmethod(lambda *a, **k: warnings.append(a))
errors = []
QMessageBox.critical = staticmethod(lambda *a, **k: errors.append(a))
app = QApplication.instance() or QApplication([])
from ajoubi import i18n  # noqa: E402
i18n.set_language("ar")
from ajoubi.main_window import MainWindow  # noqa: E402

window = MainWindow()
assert window.load_file(src) is True
ui_status = pdf_ops.ocr_status
try:
    pdf_ops.ocr_status = lambda: {
        "pytesseract": False,
        "tesseract": "",
        "languages": set(),
        "missing": ["ara", "fra", "eng"],
        "error": "",
    }
    window.run_ocr()  # محاكاة غياب المحرك من الواجهة
finally:
    pdf_ops.ocr_status = ui_status
assert not window.doc.is_closed, "OCR failure closed the document"
assert warnings, "missing OCR engine did not show a clear message"
window.close()
print("OCR UI SAFE FAILURE OK (document stays open)")

print("OCR DETECTION + MISSING PACK + SAFE FAILURE OK")
print("ALL OCR TESTS PASSED")
