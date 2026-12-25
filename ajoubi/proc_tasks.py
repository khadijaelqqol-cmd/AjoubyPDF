# -*- coding: utf-8 -*-
"""عمليات PDF الثقيلة في عمليات منفصلة (multiprocessing).

كل عملية تفتح مستندها بنفسها؛ لا تُمرَّر كائنات Document/Page/Pixmap بين
العمليات. هذا يمنع استدعاء PyMuPDF داخل QThread أو أي خيط خلفي.
"""

import atexit
import collections
import multiprocessing
import os
import threading
import time
import unicodedata

from .fitz_lazy import fitz
from . import native as _native, pdf_ops

_AR_SEARCH_MAP = str.maketrans({
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
    "ى": "ي", "ئ": "ي", "ؤ": "و", "ة": "ه",
})
CONTENT_MAX_CHARS = 2_000_000


def _search_key(text):
    native_fn = _native.function("search_key")
    if native_fn is not None:
        try:
            result = native_fn(text)
        except Exception:
            result = None
        if result is not None:
            return result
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
            remaining = set(tokens)
            size = 0
            matched = not remaining
            doc = None
            try:
                doc = fitz.open(path)
                count = int(doc.page_count)
                for page_no in range(count):
                    if cancel.is_set():
                        _send(conn, False, "cancelled")
                        return
                    text = doc[page_no].get_text("text")
                    page_key = _search_key(text)
                    size += len(text)
                    if remaining:
                        # الكلمات لا تحتوي فراغات، لذا يكفي فحص كل صفحة
                        # وحدها: يمنع إعادة دمج النص المتراكم كل صفحة.
                        remaining.difference_update(
                            [token for token in remaining if token in page_key])
                        matched = not remaining
                    if matched:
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


# ----------------------------------------------------------------------
# Phase 4: persistent, cancellable content-search worker with bounded cache
# ----------------------------------------------------------------------
# The old path spawned a brand-new Python/PyMuPDF process for every query.
# On Windows that startup dominates small searches (~1-2 s).  This optional
# service keeps one daemon worker alive while the library is being searched,
# caches normalized page text (keyed by path + mtime + size) inside the
# worker, and exits after an idle timeout.  ``content_search_worker`` and
# ``start_process`` above are intentionally unchanged for frozen selftest
# and compatibility.

CONTENT_CACHE_MAX_CHARS = 4_000_000
CONTENT_CACHE_MAX_FILES = 256
CONTENT_WORKER_IDLE_SECONDS = 30.0


def _file_signature(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


def _cache_store(cache, state, path, entry, max_chars, max_files):
    """Store ``entry`` in an OrderedDict cache and enforce char/file bounds."""
    old = cache.pop(path, None)
    if old is not None:
        state[0] -= old.get("chars", 0)
    if entry.get("chars", 0) > max_chars:
        return
    cache[path] = entry
    state[0] += entry.get("chars", 0)
    while cache and (len(cache) > max_files or state[0] > max_chars):
        _old_path, evicted = cache.popitem(last=False)
        state[0] -= evicted.get("chars", 0)


def _service_search_items(items, query, cancel, cache, cache_state,
                          cache_max_chars=CONTENT_CACHE_MAX_CHARS,
                          cache_max_files=CONTENT_CACHE_MAX_FILES):
    """Search items using a page-key cache; returns ``(hits, cancelled)``.

    Cache entries contain the normalized key and original text length for
    each already-scanned page, plus the document page count and file
    signature.  This keeps the original early-exit and CONTENT_MAX_CHARS
    semantics: later pages are only extracted when a new query needs them.
    """
    tokens = _search_key(query).split()
    hits = []
    for item in items:
        if cancel.is_set():
            return hits, True
        try:
            path = item.get("path")
        except Exception:
            continue
        if not path or not os.path.exists(path):
            continue
        sig = _file_signature(path)
        if sig is None:
            continue

        cached = cache.get(path)
        if cached is not None and cached.get("sig") != sig:
            old = cache.pop(path, None)
            if old is not None:
                cache_state[0] -= old.get("chars", 0)
            cached = None

        used_cache = cached is not None
        pages = list(cached.get("pages") or []) if used_cache else []
        count = cached.get("count") if used_cache else None
        remaining = set(tokens)
        matched = not remaining
        size = 0
        idx = 0
        doc = None
        cancelled = False
        error = False
        cache_changed = False
        try:
            if used_cache:
                while idx < len(pages):
                    if cancel.is_set():
                        cancelled = True
                        break
                    page_key, text_len = pages[idx]
                    size += text_len
                    if remaining:
                        remaining.difference_update(
                            [token for token in remaining if token in page_key])
                        matched = not remaining
                    idx += 1
                    if matched or size >= CONTENT_MAX_CHARS:
                        break

            need_extract = (not cancelled and not matched and
                            size < CONTENT_MAX_CHARS and
                            (count is None or idx < count))
            if not cancelled and (need_extract or not used_cache):
                doc = fitz.open(path)
                actual_count = int(doc.page_count)
                if used_cache and count is not None and actual_count != count:
                    # Same mtime/size but a different page count: discard the
                    # cached prefix and rescan from page 0.
                    pages = []
                    idx = 0
                    size = 0
                    remaining = set(tokens)
                    matched = not remaining
                    cache_changed = True
                elif not used_cache:
                    cache_changed = True
                count = actual_count
                while idx < actual_count:
                    if cancel.is_set():
                        cancelled = True
                        break
                    text = doc[idx].get_text("text")
                    page_key = _search_key(text)
                    pages.append((page_key, len(text)))
                    cache_changed = True
                    size += len(text)
                    if remaining:
                        remaining.difference_update(
                            [token for token in remaining if token in page_key])
                        matched = not remaining
                    idx += 1
                    if matched or size >= CONTENT_MAX_CHARS:
                        break
        except Exception:
            error = True
            old = cache.pop(path, None)
            if old is not None:
                cache_state[0] -= old.get("chars", 0)
            pages = []
            cache_changed = False
        finally:
            if doc is not None:
                try:
                    doc.close()
                except Exception:
                    pass

        if not error and cache_changed and count is not None:
            chars = sum(len(key) + length for key, length in pages)
            _cache_store(
                cache, cache_state, path,
                {"sig": sig, "pages": pages, "count": count, "chars": chars},
                cache_max_chars, cache_max_files)
        if cancelled:
            return hits, True
        if not error and matched:
            hits.append(path)
    return hits, False


def content_search_service(conn, cancel, idle_timeout=CONTENT_WORKER_IDLE_SECONDS,
                           cache_max_chars=CONTENT_CACHE_MAX_CHARS,
                           cache_max_files=CONTENT_CACHE_MAX_FILES):
    """Persistent worker loop: search requests over one duplex pipe."""
    cache = collections.OrderedDict()
    cache_state = [0]
    try:
        while True:
            try:
                ready = conn.poll(idle_timeout)
            except (EOFError, OSError):
                break
            if not ready:
                break
            try:
                message = conn.recv()
            except (EOFError, OSError):
                break
            if not isinstance(message, tuple) or not message:
                continue
            kind = message[0]
            if kind == "shutdown":
                try:
                    conn.send(("shutdown", None, None))
                except Exception:
                    pass
                break
            if kind != "search":
                continue
            req_id = message[1] if len(message) > 1 else None
            items = message[2] if len(message) > 2 else ()
            query = message[3] if len(message) > 3 else ""
            try:
                hits, cancelled = _service_search_items(
                    items, query, cancel, cache, cache_state,
                    cache_max_chars, cache_max_files)
                if cancelled:
                    conn.send(("cancelled", None, req_id))
                else:
                    conn.send(("ok", hits, req_id))
            except Exception as exc:
                try:
                    conn.send(("error", str(exc), req_id))
                except Exception:
                    pass
    finally:
        try:
            conn.close()
        except Exception:
            pass


class _ContentService:
    __slots__ = ("proc", "conn", "cancel")

    def __init__(self, proc, conn, cancel):
        self.proc = proc
        self.conn = conn
        self.cancel = cancel


_content_service = None
_content_service_lock = threading.RLock()
_shutdown_event = threading.Event()
_content_request_counter = 0


def _start_content_service():
    ctx = multiprocessing.get_context("spawn")
    parent_conn, child_conn = ctx.Pipe(duplex=True)
    cancel = ctx.Event()
    proc = ctx.Process(target=content_search_service, args=(child_conn, cancel))
    proc.daemon = True
    proc.start()
    try:
        child_conn.close()
    except Exception:
        pass
    return _ContentService(proc, parent_conn, cancel)


def _dispose_service(svc, graceful=False, terminate=False):
    proc = svc.proc
    conn = svc.conn
    try:
        alive = proc.is_alive()
    except Exception:
        alive = False
    if alive and graceful and not terminate:
        try:
            conn.send(("shutdown", None, None))
        except Exception:
            pass
    if alive and not terminate:
        try:
            proc.join(1.5 if graceful else 0.2)
        except Exception:
            pass
    try:
        alive = proc.is_alive()
    except Exception:
        alive = False
    if alive:
        try:
            proc.terminate()
        except Exception:
            pass
        try:
            proc.join(1.0)
        except Exception:
            pass
    try:
        conn.close()
    except Exception:
        pass
    try:
        proc.close()
    except Exception:
        pass


def _ensure_content_service_locked():
    global _content_service
    svc = _content_service
    if svc is not None:
        try:
            if svc.proc.is_alive():
                return svc
        except Exception:
            pass
        _content_service = None
        _dispose_service(svc)
    try:
        svc = _start_content_service()
    except Exception:
        return None
    _content_service = svc
    return svc


def _drop_service_locked(svc, terminate=False):
    global _content_service
    if _content_service is svc:
        _content_service = None
    _dispose_service(svc, terminate=terminate)


def search_content(items, query, is_cancelled=None):
    """Run one content search through the persistent worker.

    Returns the list of matching paths, or ``None`` when cancelled/failed.
    ``is_cancelled`` is an optional callable polled every 100 ms; cancelling
    sets the shared event and waits briefly for the worker to acknowledge
    before falling back to terminating it.  Serialized by a lock so two
    dialogs cannot interleave pipe requests.
    """
    global _content_request_counter
    with _content_service_lock:
        if _shutdown_event.is_set():
            return None
        svc = None
        for _attempt in (0, 1):
            svc = _ensure_content_service_locked()
            if svc is None:
                return None
            _content_request_counter += 1
            req_id = _content_request_counter
            try:
                svc.cancel.clear()
                svc.conn.send(("search", req_id, list(items), query))
                break
            except Exception:
                _drop_service_locked(svc)
                svc = None
        if svc is None:
            return None

        cancel_sent_at = None
        cancel_timeout = 2.0
        try:
            while True:
                shutdown = _shutdown_event.is_set()
                want_cancel = shutdown
                if not want_cancel and is_cancelled is not None:
                    try:
                        want_cancel = bool(is_cancelled())
                    except Exception:
                        want_cancel = False
                if want_cancel and cancel_sent_at is None:
                    svc.cancel.set()
                    cancel_sent_at = time.monotonic()
                    # During shutdown we only need to stop the worker, not
                    # preserve results: do not wait long for a cold-starting
                    # or busy worker to acknowledge.
                    cancel_timeout = 0.5 if shutdown else 2.0
                try:
                    ready = svc.conn.poll(0.1)
                except (EOFError, OSError):
                    ready = False
                if ready:
                    try:
                        message = svc.conn.recv()
                    except (EOFError, OSError):
                        _drop_service_locked(svc)
                        return None
                    if not isinstance(message, tuple) or len(message) < 3:
                        continue
                    kind, payload, rid = message[0], message[1], message[2]
                    if rid != req_id:
                        continue
                    if kind == "ok":
                        svc.cancel.clear()
                        return payload
                    if kind == "cancelled":
                        svc.cancel.clear()
                        return None
                    if kind == "error":
                        svc.cancel.clear()
                        raise RuntimeError(str(payload))
                if (cancel_sent_at is not None and
                        time.monotonic() - cancel_sent_at >= cancel_timeout):
                    _drop_service_locked(svc, terminate=True)
                    return None
                try:
                    alive = svc.proc.is_alive()
                except Exception:
                    alive = False
                if not alive:
                    try:
                        if svc.conn.poll(0.2):
                            continue
                    except Exception:
                        pass
                    _drop_service_locked(svc)
                    return None
        except RuntimeError:
            raise
        except Exception:
            _drop_service_locked(svc)
            return None


def shutdown_content_service():
    """Stop the persistent worker (called on dialog close and at exit)."""
    global _content_service
    # Signal any in-flight search before waiting for the serialization lock so
    # shutdown does not have to wait for a long scan to finish.
    _shutdown_event.set()
    try:
        with _content_service_lock:
            svc = _content_service
            _content_service = None
            if svc is not None:
                try:
                    svc.cancel.set()
                except Exception:
                    pass
                _dispose_service(svc, graceful=True)
    finally:
        _shutdown_event.clear()


def content_service_running():
    """Diagnostic helper: True when the persistent worker is alive."""
    with _content_service_lock:
        svc = _content_service
        if svc is None:
            return False
        try:
            return bool(svc.proc.is_alive())
        except Exception:
            return False


atexit.register(shutdown_content_service)
