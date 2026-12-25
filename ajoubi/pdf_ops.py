# -*- coding: utf-8 -*-
"""عمليات PDF الأساسية: دمج، تقسيم، ضغط، حماية، تحويل، OCR

ملاحظات:
  • تُغلق كل الملفات المفتوحة حتى عند حدوث خطأ (لا تسريب مقابض ملفات).
  • أرقام الصفحات تقبل الأرقام العربية/الفارسية أيضاً (١-٣).
"""

import os
import re
import shutil
import threading

from .fitz_lazy import fitz  # يُحمَّل PyMuPDF عند أول عملية PDF
from . import native as _native

# MuPDF يُهيَّأ بوضع single-threaded، لذلك تُسلسَل كل استدعاءات PyMuPDF
# المشتركة بين خيط الواجهة وخيوط المهام الخلفية عبر قفل واحد.
FITZ_LOCK = threading.RLock()

# أرقام عربية-هندية وفارسية -> أرقام لاتينية
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def normalize_digits(text):
    impl = _native.function("normalize_digits")
    if impl is not None:
        try:
            result = impl(text)
        except (RuntimeError, TypeError, OverflowError):
            result = None
        if result is not None:
            return result
    return str(text).translate(_DIGITS)


# ---------------------- كشف التوقيعات ----------------------
_XREF_RE = re.compile(r"(\d+)\s+0\s+R")


def _xrefs_from_value(kind, value):
    if kind == "xref":
        try:
            return [int(str(value).split()[0])]
        except (ValueError, IndexError):
            return []
    if kind == "array":
        return [int(m.group(1)) for m in _XREF_RE.finditer(str(value))]
    return []


def _signature_xrefs(doc, scan_all=True):
    """يعيد xrefs الحقول/القواميس التي تمثل توقيعاً رقمياً.

    يفحص AcroForm وحقول /FT /Sig و/V و/ByteRange، ثم يمسح كل الكائنات
    كاحتياط للتوقيعات المخفية أو غير المرتبطة بشجرة الحقول.
    """
    found = set()

    def inspect(xref):
        try:
            keys = set(doc.xref_get_keys(xref))
        except Exception:
            return
        if "FT" in keys:
            try:
                if doc.xref_get_key(xref, "FT")[1] == "/Sig":
                    found.add(xref)
            except Exception:
                pass
        if "ByteRange" in keys:
            found.add(xref)
        try:
            if doc.xref_get_key(xref, "Type")[1] == "/Sig":
                found.add(xref)
        except Exception:
            pass

    seen = set()

    def walk(xref):
        if xref in seen:
            return
        seen.add(xref)
        inspect(xref)
        for key in ("V", "Kids"):
            try:
                kind, value = doc.xref_get_key(xref, key)
            except Exception:
                continue
            if kind == "dict" and key == "V":
                if "ByteRange" in value or "/Type /Sig" in value:
                    found.add(xref)
            for ref in _xrefs_from_value(kind, value):
                walk(ref)

    try:
        root = doc.pdf_catalog()
        kind, value = doc.xref_get_key(root, "AcroForm")
        if kind == "dict" and ("/Sig" in value or "ByteRange" in value):
            found.add(root)
        for ref in _xrefs_from_value(kind, value):
            walk(ref)
    except Exception:
        pass

    if scan_all:
        try:
            for xref in range(1, doc.xref_length()):
                try:
                    obj = doc.xref_object(xref, compressed=True)
                except Exception:
                    continue
                if obj.startswith("<<") and (
                        "/ByteRange" in obj or "/FT /Sig" in obj
                        or "/Type /Sig" in obj):
                    found.add(xref)
        except Exception:
            pass
    return found


def pdf_has_signature(doc):
    try:
        if doc is None or doc.is_closed:
            return False
        if doc.get_sigflags() > 0:
            return True
    except Exception:
        pass
    try:
        return bool(_signature_xrefs(doc))
    except Exception:
        return False


def pdf_signature_count(doc):
    """عدد حقول التوقيع إن وجدت، وإلا عدد كائنات التوقيع المكتشفة."""
    try:
        refs = _signature_xrefs(doc)
    except Exception:
        return 0
    fields = 0
    for xref in refs:
        try:
            if doc.xref_get_key(xref, "FT")[1] == "/Sig":
                fields += 1
        except Exception:
            pass
    return fields or len(refs)



# ---------------------- دمج ----------------------
def merge_pdfs(paths, out_path):
    if not paths:
        raise ValueError("no files")
    doc = fitz.open()
    try:
        for path in paths:
            with fitz.open(path) as src:
                if src.needs_pass:
                    raise PermissionError("encrypted: %s" % os.path.basename(path))
                doc.insert_pdf(src)
        if doc.page_count == 0:
            raise ValueError("empty document")
        doc.save(out_path)
    finally:
        doc.close()


# ---------------------- تقسيم ----------------------
def parse_ranges(text, page_count):
    """نص مثل '1-3,5,8-10' -> قائمة قوائم من أرقام الصفحات (0-based)"""
    impl = _native.function("parse_ranges")
    if impl is not None:
        try:
            return impl(text, page_count)
        except (OverflowError, TypeError, RuntimeError, ValueError):
            # Out-of-i64 page counts, lone surrogates or a native panic:
            # use Python semantics.
            pass
    groups = []
    text = normalize_digits(text).replace(" ", "").replace("،", ",")
    if not text:
        raise ValueError("empty")
    for part in text.split(","):
        if not part:
            raise ValueError("empty part")
        if "-" in part:
            pieces = part.split("-")
            if len(pieces) != 2:
                raise ValueError("range")
            a, b = int(pieces[0]) - 1, int(pieces[1]) - 1
            if a < 0 or b < a or b >= page_count:
                raise ValueError("range")
            groups.append(list(range(a, b + 1)))
        else:
            n = int(part) - 1
            if n < 0 or n >= page_count:
                raise ValueError("range")
            groups.append([n])
    if not groups:
        raise ValueError("empty")
    return groups


def split_pdf(src_path, out_dir, every=None, ranges_text=None, base_name="part"):
    """يرجع عدد الملفات الناتجة"""
    doc = fitz.open(src_path)
    try:
        n = doc.page_count
        if n == 0:
            raise ValueError("empty document")
        os.makedirs(out_dir, exist_ok=True)
        stem = os.path.splitext(os.path.basename(base_name))[0] or "part"

        if every:  # كل N صفحة في ملف
            every = max(1, int(every))
            count = 0
            for start in range(0, n, every):
                chunk = list(range(start, min(start + every, n)))
                _save_pages(doc, chunk,
                            os.path.join(out_dir, f"{stem}_{count + 1}.pdf"))
                count += 1
            return count

        # نطاقات يدوية
        groups = parse_ranges(ranges_text, n)
        for i, chunk in enumerate(groups):
            _save_pages(doc, chunk,
                        os.path.join(out_dir, f"{stem}_{i + 1}.pdf"))
        return len(groups)
    finally:
        doc.close()


def _save_pages(doc, page_numbers, out_path):
    new_doc = fitz.open()
    try:
        for pn in page_numbers:
            new_doc.insert_pdf(doc, from_page=pn, to_page=pn)
        new_doc.save(out_path)
    finally:
        new_doc.close()


def extract_pages(src, out_path, page_numbers):
    """حفظ صفحات محددة (0-based) في ملف PDF مستقل.

    يقبل مسار ملف أو مستند PyMuPDF مفتوحاً (حتى تشمل الصفحات التعديلات غير
    المحفوظة)، ولا يغلق المستند الذي يملكه المستدعي.
    """
    owns_doc = not hasattr(src, "page_count")
    doc = fitz.open(src) if owns_doc else src
    try:
        if not page_numbers:
            raise ValueError("no pages")
        for pn in page_numbers:
            if pn < 0 or pn >= doc.page_count:
                raise ValueError("page out of range")
        _save_pages(doc, page_numbers, out_path)
        return len(page_numbers)
    finally:
        if owns_doc:
            doc.close()


# ---------------------- ضغط ----------------------
class OperationCancelled(Exception):
    """أُلغيت العملية الطويلة بطلب من المستخدم."""


def compress_pdf(src_path, out_path, password=None, cancel_event=None):
    """ضغط بلا فقدان للجودة: لا يُعاد ترميز الصور ولا يُمسّ المحتوى.

    ``clean`` كان يغيّر تدفقات المحتوى وقد يؤثر في المظهر؛ أُزيل. ويعاد
    استخدام التشفير الحالي عبر PDF_ENCRYPT_KEEP حتى لا تُفقد الحماية.
    """
    if cancel_event is not None and cancel_event.is_set():
        raise OperationCancelled("cancelled")
    with FITZ_LOCK:
        doc = fitz.open(src_path)
    try:
        if doc.needs_pass:
            if password is None or not doc.authenticate(password):
                raise PermissionError("wrong password")
        if cancel_event is not None and cancel_event.is_set():
            raise OperationCancelled("cancelled")
        with FITZ_LOCK:
            doc.save(out_path, garbage=4, deflate=True, deflate_images=True,
                     deflate_fonts=True,
                     encryption=fitz.PDF_ENCRYPT_KEEP)
    finally:
        with FITZ_LOCK:
            doc.close()


# ---------------------- حماية ----------------------
def encrypt_pdf(src_path, out_path, password):
    if not password:
        raise ValueError("empty password")
    with FITZ_LOCK:
        doc = fitz.open(src_path)
    try:
        perms = (fitz.PDF_PERM_ACCESSIBILITY | fitz.PDF_PERM_PRINT
                 | fitz.PDF_PERM_COPY | fitz.PDF_PERM_ANNOTATE)
        with FITZ_LOCK:
            doc.save(out_path, encryption=fitz.PDF_ENCRYPT_AES_256,
                     owner_pw=password, user_pw=password, permissions=perms)
    finally:
        with FITZ_LOCK:
            doc.close()


def decrypt_pdf(src_path, out_path, password):
    with FITZ_LOCK:
        doc = fitz.open(src_path)
    try:
        if doc.needs_pass and not doc.authenticate(password):
            raise PermissionError("wrong password")
        with FITZ_LOCK:
            doc.save(out_path, encryption=fitz.PDF_ENCRYPT_NONE)
    finally:
        with FITZ_LOCK:
            doc.close()


# ---------------------- تحويل ----------------------
def pdf_to_images(src_path, out_dir, fmt="png", dpi=150):
    fmt = fmt if fmt in ("png", "jpg", "jpeg") else "png"
    doc = fitz.open(src_path)
    try:
        os.makedirs(out_dir, exist_ok=True)
        stem = os.path.splitext(os.path.basename(src_path))[0]
        count = 0
        for i, page in enumerate(doc):
            pix = page.get_pixmap(dpi=dpi)
            try:
                out_file = os.path.join(out_dir, f"{stem}_p{i + 1}.{fmt}")
                pix.save(out_file)
            finally:
                pix = None
            count += 1
        return count
    finally:
        doc.close()


def images_to_pdf(paths, out_path):
    doc = fitz.open()
    try:
        for path in paths:
            with fitz.open(path) as img:
                pdf_bytes = img.convert_to_pdf()
            with fitz.open("pdf", pdf_bytes) as src:
                doc.insert_pdf(src)
        if doc.page_count == 0:
            raise ValueError("no images")
        doc.save(out_path)
    finally:
        doc.close()


def extract_text(src_path, out_txt_path):
    doc = fitz.open(src_path)
    try:
        parts = []
        for i, page in enumerate(doc):
            parts.append(f"----- [{i + 1}] -----\n" + page.get_text())
        with open(out_txt_path, "w", encoding="utf-8") as f:
            f.write("\n".join(parts))
    finally:
        doc.close()


# ---------------------- تحويل إلى Word / Excel ----------------------
def pdf_to_word(src_path, out_docx_path, page_sep=True):
    """تصدير نص PDF إلى ملف Word مع الحفاظ على ترتيب الصفحات والفقرات"""
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    doc = fitz.open(src_path)
    try:
        wd = docx.Document()
        for i, page in enumerate(doc):
            if page_sep and i > 0:
                wd.add_page_break()
            for block in page.get_text("blocks"):
                text = block[4].strip()
                if not text:
                    continue
                p = wd.add_paragraph(text)
                # كشف RTL: نسبة كبيرة من أحرف عربية/فارسية/عبرانية
                rtl_chars = sum(1 for c in text if "\u0600" <= c <= "\u06FF"
                                or "\u0750" <= c <= "\u077F"
                                or "\u0590" <= c <= "\u05FF")
                if rtl_chars > len(text) * 0.3:
                    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        wd.save(out_docx_path)
    finally:
        doc.close()


def pdf_to_excel(src_path, out_xlsx_path):
    """تصدير نص PDF إلى Excel: ورقة لكل صفحة، كل سطر نص في صف"""
    import openpyxl

    doc = fitz.open(src_path)
    try:
        wb = openpyxl.Workbook()
        wb.remove(wb.active)
        for i, page in enumerate(doc):
            ws = wb.create_sheet(title=f"Page {i + 1}")
            row_num = 1
            for block in page.get_text("blocks"):
                for line in block[4].strip().splitlines():
                    if line.strip():
                        ws.cell(row=row_num, column=1, value=line.strip())
                        row_num += 1
            ws.column_dimensions["A"].width = 100
        if not wb.sheetnames:
            wb.create_sheet(title="Page 1")
        wb.save(out_xlsx_path)
    finally:
        doc.close()


# ---------------------- OCR ----------------------
# أكواد Tesseract المقابلة للغات البرنامج
OCR_REQUIRED_LANGS = ("ara", "fra", "eng")


class OCRUnavailableError(RuntimeError):
    """خطأ واضح عند غياب Tesseract أو حزمة لغة مطلوبة."""


OCR_LANG_CODES = {
    "ara": "العربية", "eng": "English", "fra": "Français", "spa": "Español",
    "deu": "Deutsch", "ita": "Italiano", "por": "Português", "tur": "Türkçe",
    "rus": "Русский", "chi_sim": "中文", "jpn": "日本語", "kor": "한국어",
    "hin": "हिन्दी", "nld": "Nederlands", "pol": "Polski", "swe": "Svenska",
    "ell": "Ελληνικά", "fas": "فارسی", "ukr": "Українська",
}


def configure_tesseract():
    """اكتشاف tesseract.exe تلقائياً دون فرض تثبيت أو مسار ثابت."""
    try:
        import pytesseract
    except ImportError:
        return None
    current = getattr(pytesseract.pytesseract, "tesseract_cmd", "")
    if current and os.path.isfile(current):
        return current
    found = shutil.which("tesseract")
    candidates = [
        os.path.join(os.environ.get("LOCALAPPDATA", ""),
                     "Programs", "Tesseract-OCR", "tesseract.exe"),
        os.path.join(os.environ.get("ProgramFiles", ""),
                     "Tesseract-OCR", "tesseract.exe"),
        os.path.join(os.environ.get("ProgramFiles(x86)", ""),
                     "Tesseract-OCR", "tesseract.exe"),
        r"C:\Tesseract-OCR\tesseract.exe",
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            found = path
            break
    if found:
        pytesseract.pytesseract.tesseract_cmd = found
    return found


def ocr_installed_languages():
    """حزم لغات Tesseract المثبّتة محلياً (تعمل دون إنترنت)."""
    try:
        import pytesseract
    except ImportError:
        return set()
    configure_tesseract()
    try:
        return set(pytesseract.get_languages(config=""))
    except Exception:
        return set()


def ocr_status():
    """حالة OCR المحلية: وجود Tesseract وحزم اللغات المطلوبة."""
    try:
        import pytesseract  # noqa: F401
        has_pytesseract = True
    except ImportError:
        has_pytesseract = False
    cmd = configure_tesseract()
    installed = set()
    error = ""
    if cmd:
        try:
            from .ocr_langs import prepare_tessdata_env
            prepare_tessdata_env()
        except Exception:
            pass
        try:
            installed = ocr_installed_languages()
        except Exception as exc:  # Tesseract موجود لكنه لا يعمل
            error = str(exc)
    missing = [code for code in OCR_REQUIRED_LANGS if code not in installed]
    return {
        "pytesseract": has_pytesseract,
        "tesseract": cmd,
        "languages": installed,
        "missing": missing,
        "error": error,
    }


def _check_ocr_languages(lang_code):
    status = ocr_status()
    if not status["pytesseract"]:
        raise OCRUnavailableError(
            "pytesseract is not installed. Install it with: "
            "pip install pytesseract")
    if not status["tesseract"]:
        raise OCRUnavailableError(
            "Tesseract-OCR executable was not found. Install Tesseract and "
            "the ara/fra/eng language packs, then restart Ajouby PDF.")
    if status["error"]:
        raise OCRUnavailableError(
            "Tesseract could not list its languages: %s" % status["error"])
    requested = [c.strip() for c in str(lang_code).split("+") if c.strip()]
    missing = [c for c in requested if c not in status["languages"]]
    if missing:
        raise OCRUnavailableError(
            "Missing Tesseract language pack(s): %s. Install the matching "
            "traineddata files locally; no document is uploaded online."
            % ", ".join(missing))
    return status


def ocr_pdf(src_path, out_path, lang_code, dpi=300, psm=3, password=None,
            cancel_event=None):
    """إنشاء PDF قابل للبحث عبر Tesseract (محلي بالكامل، دون إنترنت).

    dpi=300 يعطي دقة أفضل للعربية والفرنسية، وpsm=3 يفهم تخطيط الصفحة
    العادي. تُحفظ كل صفحة كطبقة نصية فوق صورتها الأصلية. عند غياب Tesseract
    أو إحدى الحزم تُرفع OCRUnavailableError برسالة واضحة دون إغلاق البرنامج.
    """
    _check_ocr_languages(lang_code)
    try:
        from PIL import Image
        import pytesseract
    except ImportError as exc:
        raise OCRUnavailableError(
            "OCR dependencies are missing (Pillow/pytesseract): %s" % exc)

    config = "--oem 3 --psm %d" % int(psm)
    with FITZ_LOCK:
        doc = fitz.open(src_path)
        out_doc = fitz.open()
        page_count = doc.page_count
    try:
        if doc.needs_pass:
            if password is None or not doc.authenticate(password):
                raise PermissionError("wrong password")
        for page_no in range(1, page_count + 1):
            if cancel_event is not None and cancel_event.is_set():
                raise OperationCancelled("cancelled")
            try:
                with FITZ_LOCK:
                    page = doc[page_no - 1]
                    pix = page.get_pixmap(dpi=dpi)
                    img = Image.frombytes(
                        "RGB", [pix.width, pix.height], pix.samples)
                pix = None
                pdf_bytes = pytesseract.image_to_pdf_or_hocr(
                    img, lang=lang_code, config=config, extension="pdf")
                with FITZ_LOCK:
                    tmp = fitz.open("pdf", pdf_bytes)
                try:
                    with FITZ_LOCK:
                        out_doc.insert_pdf(tmp)
                finally:
                    with FITZ_LOCK:
                        tmp.close()
            except OperationCancelled:
                raise
            except Exception as exc:
                raise OCRUnavailableError(
                    "OCR failed on page %d: %s" % (page_no, exc))
        with FITZ_LOCK:
            out_doc.save(out_path, garbage=3, deflate=True)
    except Exception:
        # لا تترك ملفاً جزئياً ولا مستندات مفتوحة بعد الفشل.
        try:
            if os.path.exists(out_path):
                os.remove(out_path)
        except OSError:
            pass
        raise
    finally:
        with FITZ_LOCK:
            out_doc.close()
            doc.close()
