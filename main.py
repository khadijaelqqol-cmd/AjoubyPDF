# -*- coding: utf-8 -*-
"""اجوبي PDF - نقطة تشغيل البرنامج"""

import os
import sys

from ajoubi.qt_compat import (
    Qt, QSettings, QTimer, QApplication, QIcon, app_exec, enable_high_dpi,
    app_icon_path,
)
from ajoubi import i18n, APP_NAME, ORG_NAME
from ajoubi.theme import set_dark
from ajoubi.main_window import MainWindow


def _installer_language(base_dir):
    """قراءة اللغة التي كتبها المثبّت في ``language.txt`` (أو نص فارغ)."""
    if base_dir is None:
        if getattr(sys, "frozen", False):
            base_dir = os.path.dirname(sys.executable)
        else:
            base_dir = os.path.dirname(os.path.abspath(__file__))
    try:
        with open(os.path.join(base_dir, "language.txt"),
                  "r", encoding="utf-8-sig") as fh:
            code = fh.read().strip()
    except OSError:
        return ""
    return code if code in i18n.LANGUAGES else ""


def initial_language(settings, base_dir=None):
    """لغة البداية: اختيار المثبّت، ثم المحفوظ في البرنامج، ثم الإنجليزية (الافتراضية).

    يكتب المثبّت رمز اللغة في ``language.txt`` بجانب البرنامج. يُطبَّق
    الاختيار عند أول تشغيل، أو عند تثبيت/ترقية يختار فيها المثبّت لغة
    مختلفة. وإذا أعاد المستخدم التثبيت باللغة نفسها يبقى اختياره داخل
    البرنامج كما هو.
    """
    code = _installer_language(base_dir)
    if code:
        previous = settings.value("installer_language", "")
        if not settings.contains("language") or previous != code:
            settings.setValue("language", code)
            settings.setValue("installer_language", code)
            return code

    if settings.contains("language"):
        return settings.value("language", i18n.DEFAULT_LANGUAGE)
    return i18n.DEFAULT_LANGUAGE


def _selftest_out(argv):
    for index, value in enumerate(argv):
        if value == "--selftest-out" and index + 1 < len(argv):
            return argv[index + 1]
    return os.path.join(os.getcwd(), "ajouby_selftest.json")


def _run_selftest(out_path):
    """Internal frozen-build check: multiprocessing, OCR and missing packs."""
    import json
    import tempfile
    import time
    import traceback

    try:
        import pymupdf as fitz
    except ImportError:
        import fitz

    from ajoubi import pdf_ops, proc_tasks

    result = {"ok": False}
    try:
        work = tempfile.mkdtemp(prefix="ajouby_selftest_")
        text_pdf = os.path.join(work, "text.pdf")
        image_pdf = os.path.join(work, "image.pdf")

        doc = fitz.open()
        doc.new_page().insert_text((72, 100), "Frozen search needle 12345")
        doc.save(text_pdf)
        doc.close()

        src = fitz.open()
        page = src.new_page()
        page.insert_text((80, 140), "FROZEN OCR 54321", fontsize=40)
        pix = page.get_pixmap(dpi=200)
        out = fitz.open()
        target = out.new_page(width=pix.width * 72 / 200,
                              height=pix.height * 72 / 200)
        target.insert_image(target.rect, pixmap=pix)
        out.save(image_pdf)
        out.close()
        src.close()

        def run(target, args, timeout=120):
            proc, conn, _cancel = proc_tasks.start_process(target, args)
            deadline = time.time() + timeout
            payload = None
            while time.time() < deadline:
                if conn.poll(0.2):
                    payload = conn.recv()
                    break
                if not proc.is_alive():
                    if conn.poll(0.5):
                        payload = conn.recv()
                    break
            proc.join(5)
            if proc.is_alive():
                proc.terminate()
                proc.join(2)
            if payload is None:
                raise RuntimeError("worker produced no result")
            ok, value = payload
            if not ok:
                raise RuntimeError(str(value))
            return value

        hits = run(proc_tasks.content_search_worker,
                   ([{"path": text_pdf}], "needle 12345"))
        result["search"] = bool(hits)

        # Phase 4 persistent content-search worker (spawned, cached, shutdown)
        service_hits = proc_tasks.search_content(
            [{"path": text_pdf}], "needle 12345")
        result["content_service"] = bool(service_hits)
        proc_tasks.shutdown_content_service()

        zip_out = os.path.join(work, "compressed.pdf")
        run(proc_tasks.compress_worker, (text_pdf, zip_out, None))
        result["compress"] = os.path.exists(zip_out) and os.path.getsize(zip_out) > 0

        status = pdf_ops.ocr_status()
        result["installed_languages"] = sorted(status.get("languages") or [])
        result["missing_languages"] = list(status.get("missing") or [])
        ocr_out = os.path.join(work, "ocr.pdf")
        try:
            run(proc_tasks.ocr_worker,
                (image_pdf, ocr_out, "ara+fra+eng", None))
            check = fitz.open(ocr_out)
            text = "".join(p.get_text() for p in check)
            check.close()
            result["ocr_text_54321"] = "54321" in text
        except Exception as exc:
            message = str(exc)
            result["ocr_error"] = message
            requested = ("ara", "fra", "eng")
            missing_requested = [code for code in requested
                                 if code not in (status.get("languages") or ())]
            result["missing_message_ok"] = bool(
                "Missing Tesseract" in message and missing_requested
                and all(code in message for code in missing_requested))
        result["ok"] = bool(
            result.get("search") and result.get("content_service")
            and result.get("compress")
            and (result.get("ocr_text_54321") or result.get("missing_message_ok")))
    except Exception:
        result["error"] = traceback.format_exc()

    try:
        with open(out_path, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=1)
    except OSError:
        pass
    return 0 if result.get("ok") else 1


def main():
    import multiprocessing
    multiprocessing.freeze_support()
    from ajoubi import error_log
    error_log.configure()
    error_log.install_excepthook()
    if "--selftest" in sys.argv:
        sys.exit(_run_selftest(_selftest_out(sys.argv)))
    enable_high_dpi()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    try:
        from ajoubi import theme as _theme
        _theme.apply_app_font(app)
    except Exception:
        pass
    app.setOrganizationName(ORG_NAME)
    # نمط Fusion يعطي مظهراً متطابقاً على ويندوز 7 و10 و11
    app.setStyle("Fusion")

    # استرجاع الإعدادات (اللغة + الوضع الليلي)
    settings = QSettings(ORG_NAME, APP_NAME)
    dark = str(settings.value("dark_mode", False)).strip().lower() in (
        "true", "1", "yes", "on")
    set_dark(dark)
    # يتم تطبيق QSS مرة واحدة داخل MainWindow.set_dark_mode بعد إنشاء النافذة.

    # أيقونة البرنامج
    icon_path = app_icon_path()
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    # استرجاع اللغة المحفوظة أو اللغة التي اختارها المستخدم أثناء التثبيت
    lang = initial_language(settings)
    i18n.set_language(lang)

    # اتجاه الواجهة: من اليمين لليسار للعربية والفارسية، وإلا فمن اليسار لليمين
    app.setLayoutDirection(
        Qt.RightToLeft if i18n.is_rtl(lang) else Qt.LeftToRight)

    window = MainWindow()
    window.show()

    # فتح الملف مباشرة عند التشغيل عبر «فتح باستخدام» أو سطر الأوامر
    for candidate in sys.argv[1:]:
        if (not candidate.startswith("-")
                and candidate.lower().endswith(".pdf")
                and os.path.exists(candidate)):
            QTimer.singleShot(0, lambda p=candidate: window.load_file(p))
            break

    sys.exit(app_exec(app))


if __name__ == "__main__":
    main()
