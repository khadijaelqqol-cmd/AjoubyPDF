# -*- coding: utf-8 -*-
"""عمليات PDF الثقيلة في عمليات منفصلة (multiprocessing).

كل عملية تفتح مستندها بنفسها؛ لا تُمرَّر كائنات Document/Page/Pixmap بين
العمليات. هذا يمنع استدعاء PyMuPDF داخل QThread أو أي خيط خلفي.
"""

import multiprocessing
import os
import unicodedata

try:
    import pymupdf as fitz  # PyMuPDF >= 2.0
except ImportError:
    import fitz  # إصدارات أقدم

from . import pdf_ops

_AR_SEARCH_MAP = str.maketrans({
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
    "ى": "ي", "ئ": "ي", "ؤ": "و", "ة": "ه",
})
CONTENT_MAX_CHARS = 2_000_000


def _search_key(text):
    text = unicodedata.normalize("NFKD", str(text or "").casefold())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = "".join(ch for ch in text if not ("\u064b" <= ch <= "\u065f"))
    text = text.replace("\u0640", "").translate(_AR_SEARCH_MAP)
    return " ".join(text.split())


def _send(conn, ok, payload):
    try:
        conn.send((ok, payload))
    except Exception:
        pass
    finally:
        conn.close()


def compress_worker(conn, cancel, src_path, out_path, password):
    try:
        pdf_ops.compress_pdf(src_path, out_path, password=password,
                             cancel_event=cancel)
        _send(conn, True, None)
    except pdf_ops.OperationCancelled:
        _send(conn, False, "cancelled")
    except Exception as exc:
        _send(conn, False, str(exc))


def ocr_worker(conn, cancel, src_path, out_path, lang_code, password):
    try:
        pdf_ops.ocr_pdf(src_path, out_path, lang_code, dpi=300, psm=3,
                        password=password, cancel_event=cancel)
        _send(conn, True, None)
    except pdf_ops.OperationCancelled:
        _send(conn, False, "cancelled")
    except Exception as exc:
        _send(conn, False, str(exc))


def content_search_worker(conn, cancel, items, query):
    try:
        tokens = _search_key(query).split()
        hits = []
        for item in items:
            if cancel.is_set():
                _send(conn, False, "cancelled")
                return
            path = item.get("path")
            if not path or not os.path.exists(path):
                continue
            chunks = []
            size = 0
            matched = False
            doc = None
            try:
                doc = fitz.open(path)
                count = int(doc.page_count)
                for page_no in range(count):
                    if cancel.is_set():
                        _send(conn, False, "cancelled")
                        return
                    text = doc[page_no].get_text("text")
                    chunks.append(_search_key(text))
                    size += len(text)
                    if all(token in " ".join(chunks) for token in tokens):
                        matched = True
                        break
                    if size >= CONTENT_MAX_CHARS:
                        break
            except Exception:
                continue
            finally:
                if doc is not None:
                    try:
                        doc.close()
                    except Exception:
                        pass
            if matched:
                hits.append(path)
        _send(conn, True, hits)
    except Exception as exc:
        _send(conn, False, str(exc))


def start_process(target, args):
    """يشغّل target(conn, cancel, *args) ويعيد (process, conn, cancel)."""
    ctx = multiprocessing.get_context("spawn")
    parent_conn, child_conn = ctx.Pipe(duplex=False)
    cancel = ctx.Event()
    proc = ctx.Process(target=target, args=(child_conn, cancel) + tuple(args))
    proc.daemon = True
    proc.start()
    child_conn.close()
    return proc, parent_conn, cancel
