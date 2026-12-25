# -*- coding: utf-8 -*-
"""Parity test: Rust native bridge vs the original Python implementation.

Run enabled:
    python tests/test_native_parity.py
Run disabled:
    set AJOURY_DISABLE_NATIVE=1 && python tests/test_native_parity.py

Compares `ajoubi.pdf_ops.normalize_digits` / `parse_ranges` and
`ajoubi.library._search_key` / `ajoubi.proc_tasks._search_key` (and the
native functions directly when enabled) against a verbatim copy of the
original 1.8.0 Python code, including exception types and messages.
"""

import os
import shutil
import sys
import tempfile
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ajoubi import library, native, pdf_ops, proc_tasks  # noqa: E402

# ---------------------------------------------------------------------------
# Verbatim reference implementation copied from AjoubyPDF 1.8.0 pdf_ops.py
# ---------------------------------------------------------------------------
_REF_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def ref_normalize_digits(text):
    return str(text).translate(_REF_DIGITS)


def ref_parse_ranges(text, page_count):
    groups = []
    text = ref_normalize_digits(text).replace(" ", "").replace("،", ",")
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


_REF_AR_SEARCH_MAP = str.maketrans({
    "\u0623": "\u0627", "\u0625": "\u0627", "\u0622": "\u0627", "\u0671": "\u0627",
    "\u0649": "\u064a", "\u0626": "\u064a", "\u0624": "\u0648", "\u0629": "\u0647",
})


def ref_search_key(text):
    """Verbatim copy of the 1.8.0 `_search_key` implementation."""
    text = unicodedata.normalize("NFKD", str(text or "").casefold())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = "".join(ch for ch in text if not ("\u064b" <= ch <= "\u065f"))
    text = text.replace("\u0640", "").translate(_REF_AR_SEARCH_MAP)
    return " ".join(text.split())


def outcome(fn, *args):
    try:
        return ("ok", fn(*args))
    except Exception as exc:  # noqa: BLE001 - we compare exact type + text
        return ("err", type(exc).__name__, str(exc))


class _RaisesBool:
    def __bool__(self):
        raise ValueError("bool boom")

    def __str__(self):
        return "never"


class _RaisesStr:
    def __bool__(self):
        return True

    def __str__(self):
        raise RuntimeError("str boom")


class _NonStr:
    def __bool__(self):
        return True

    def __str__(self):
        return 42


class _Truthy:
    def __bool__(self):
        return True

    def __str__(self):
        return "  Hello  "


class _FalsySideEffect:
    calls = 0

    def __bool__(self):
        return False

    def __str__(self):
        type(self).calls += 1
        return "never"


SEARCH_CASES = [
    "",
    "   ",
    "\t\r\n",
    None,
    0,
    123,
    True,
    False,
    ["Mixed Case"],
    "  \u0627\u0644\u0645\u064f\u062d\u064e\u0627\u0633\u064e\u0628\u064e\u0629\u064f \u0661\u0662\u0663 \u0640\u0640 Hello  ",
    "\u0623\u0625\u0622\u0671 \u0649\u0626\u0624\u0629",
    "\u064b\u064c\u064d\u064e\u064f\u0650\u0651\u0652\u0653\u0654\u0655\u0656\u0657\u0658\u0659\u065a\u065b\u065c\u065d\u065e\u065f",
    "\u0640\u0640\u0640",
    "Stra\u00dfe \u1e9e \u0130 \ufb01le \uff21\uff22\uff23 \u2460\u2461",
    "\u03a3\u03c2\u03c3 \u01c5 \u1f88",
    "\u0627\u0644\u0639\u0631\u0628\u064a\u0629 \u0641\u0627\u0631\u0633\u06cc \u0660\u0669\u06f0\u06f9",
    "\u4e2d\u6587 \ud55c\uad6d\uc5b4 \u65e5\u672c\u8a9e \U0001f600",
    "a\u001cb\u001dc\u001ed\u001fe",
    "a\u00a0b\u1680c\u2000d\u2003e\u2028f\u2029g\u202fh\u205fi\u3000j",
    "\ufeff\u200f\u200e\u200d\u200b\u2066\u2069",
    "Cafe\u0301 q\u0301\u0327 \u1e0d\u0323\u0307",
    " \t\u001c\u001f\u00a0\u3000 ",
    "a\u0301" * 50,
    "lone \ud800 surrogate \udfff end",
    _RaisesBool(),
    _RaisesStr(),
    _NonStr(),
    _Truthy(),
]


NORMALIZE_CASES = [
    "",
    "abc",
    "Page ٣ of ٩",
    "٠١٢٣٤٥٦٧٨٩",
    "۰۱۲۳۴۵۶۷۸۹",
    "mixed ١۲3 ٠۰",
    "Arabic comma ، stays",
    None,
    123,
    12.5,
    ["٠"],
    "lone \ud800 surrogate",
    "a\ud800b",
    "\udcff",
]

PARSE_CASES = [
    # (text, page_count)
    # normal inputs
    ("1", 3),
    ("3", 3),
    ("1-3", 3),
    (" 1 - 2 , 2 ", 3),
    ("1,2,3", 3),
    ("1 2", 12),
    ("+2", 3),
    ("1\t", 3),
    ("1_0", 12),
    # multiple ranges
    ("1-3,5,8-10", 10),
    ("1,3-4,6", 6),
    # Arabic and Persian digits / Arabic comma U+060C
    ("١-٣،٥", 5),
    ("١-٢", 2),
    ("١٢٣", 130),
    ("۳", 5),
    ("۱-۲،۲", 2),
    ("١-3, ۵", 6),
    ("٣،١-٢", 5),
    # empty inputs
    ("", 3),
    ("   ", 3),
    (None, 3),
    # empty parts
    (",", 3),
    ("1,", 3),
    ("1,,2", 3),
    ("1, ,2", 3),
    # reversed / malformed ranges
    ("5-1", 2),
    ("1-2-3", 3),
    ("1--2", 3),
    ("0-2", 3),
    ("1-", 3),
    ("-1", 3),
    ("1-", 0),
    # zero and out-of-range pages
    ("0", 3),
    ("0-1", 3),
    ("4", 3),
    ("1-4", 3),
    ("1", 0),
    ("1", -1),
    ("1", 2**63 - 1),
    ("2", 2**63),
    ("1", 10**30),
    ("1", -10**30),
    ("99999999999999999999999999999999999999999", 3),
    ("1-99999999999999999999999999999999999999999", 3),
    # non-numeric input
    ("abc", 3),
    ("\ud800", 3),
    ("1,\ud800", 3),
    ("\ud800-2", 3),
    ("1.5", 3),
    ("1a", 3),
    ("١x", 3),
    ("a-b", 3),
    ("1-b", 3),
    ("a-1", 3),
    ("1_", 3),
    ("a'b", 3),
    ('a"b', 3),
    ("a'\"b", 3),
]


def _search_key_via_library(text):
    return library._search_key(text)


def _search_key_via_proc_tasks(text):
    return proc_tasks._search_key(text)


def _exhaustive_search_parity(fn, label):
    for start in range(0, 0x110000, 4096):
        chunk = "".join(
            chr(cp) for cp in range(start, min(start + 4096, 0x110000))
            if not (0xD800 <= cp <= 0xDFFF))
        expected = ref_search_key(chunk)
        actual = fn(chunk)
        assert actual == expected, ("search_key unicode sweep", label, hex(start))


def check_search_key_against_reference(label, exhaustive=False):
    library._search_key.cache_clear()
    for fn_name, fn in (("library", _search_key_via_library),
                        ("proc_tasks", _search_key_via_proc_tasks)):
        for text in SEARCH_CASES:
            if fn_name == "library" and isinstance(text, list):
                # Baseline library._search_key is lru_cache-wrapped, so an
                # unhashable argument fails before the normalization body.
                expected = ("err", "TypeError", "unhashable type: 'list'")
            else:
                expected = outcome(ref_search_key, text)
            actual = outcome(fn, text)
            assert actual == expected, ("search_key", fn_name, label, repr(text), expected, actual)
    if exhaustive:
        library._search_key.cache_clear()
        _exhaustive_search_parity(_search_key_via_proc_tasks, label)
        _exhaustive_search_parity(_search_key_via_library, label + " (cached)")
        library._search_key.cache_clear()
    # lru_cache contract on library._search_key is preserved.
    library._search_key.cache_clear()
    first = library._search_key("  \u0627\u0644\u0645\u064f\u062d\u064e\u0627\u0633\u064e\u0628\u064e\u0629\u064f  ")
    hits_before = library._search_key.cache_info().hits
    second = library._search_key("  \u0627\u0644\u0645\u064f\u062d\u064e\u0627\u0633\u064e\u0628\u064e\u0629\u064f  ")
    info = library._search_key.cache_info()
    assert first == second == "\u0627\u0644\u0645\u062d\u0627\u0633\u0628\u0647"
    assert info.hits == hits_before + 1
    library._search_key.cache_clear()
    # Falsy input must not invoke __str__ (same short-circuit as `text or ""`).
    _FalsySideEffect.calls = 0
    for fn in (_search_key_via_library, _search_key_via_proc_tasks):
        assert fn(_FalsySideEffect()) == ""
    assert _FalsySideEffect.calls == 0
    print("SEARCH_KEY PARITY OK [%s]: %d cases%s" % (
        label, len(SEARCH_CASES),
        " + exhaustive U+0000..U+10FFFF sweep (surrogates excluded)" if exhaustive else ""))


def check_against_reference(label, exhaustive_search=False):
    for text in NORMALIZE_CASES:
        expected = outcome(ref_normalize_digits, text)
        actual = outcome(pdf_ops.normalize_digits, text)
        assert actual == expected, ("normalize_digits", label, text, expected, actual)
    for text, page_count in PARSE_CASES:
        expected = outcome(ref_parse_ranges, text, page_count)
        actual = outcome(pdf_ops.parse_ranges, text, page_count)
        assert actual == expected, ("parse_ranges", label, text, page_count, expected, actual)
    check_search_key_against_reference(label, exhaustive=exhaustive_search)
    print("PARITY OK [%s]: %d normalize + %d parse cases" % (
        label, len(NORMALIZE_CASES), len(PARSE_CASES)))


def run_split_pdf(tag):
    import pymupdf as fitz

    src = os.path.join(TMP, "source.pdf")
    if not os.path.exists(src):
        doc = fitz.open()
        for i in range(4):
            page = doc.new_page(width=300, height=400)
            page.insert_text((40, 60), "Ajouby native split page %d" % (i + 1))
        doc.save(src)
        doc.close()

    out_a = os.path.join(TMP, tag + "_a")
    out_b = os.path.join(TMP, tag + "_b")
    n_a = pdf_ops.split_pdf(src, out_a, ranges_text="1-2,4")
    n_b = pdf_ops.split_pdf(src, out_b, ranges_text="١-٣،٢")
    assert (n_a, n_b) == (2, 2), (n_a, n_b)

    def page_counts(folder):
        names = sorted(os.listdir(folder))
        counts = []
        for name in names:
            d = fitz.open(os.path.join(folder, name))
            try:
                counts.append(d.page_count)
            finally:
                d.close()
        return counts

    counts_a = page_counts(out_a)
    counts_b = page_counts(out_b)
    assert counts_a == [2, 1], counts_a
    assert counts_b == [3, 1], counts_b
    return counts_a, counts_b


TMP = tempfile.mkdtemp(prefix="ajouby_native_parity_")
try:
    started_disabled = native._disabled()
    print("MODE:", "disabled (AJOURY_DISABLE_NATIVE)" if started_disabled else "enabled")

    if started_disabled:
        # Lazy loader must not load the native module when disabled.
        assert native.is_available() is False
        assert native.function("parse_ranges") is None
        assert native.function("normalize_digits") is None
        assert native.function("search_key") is None
    else:
        # Importing ajoubi.pdf_ops / ajoubi.native must not load the .pyd.
        assert native._loaded is False, "native module was imported eagerly"
        assert native.is_available() is True
        native_parse = native.function("parse_ranges")
        native_normalize = native.function("normalize_digits")
        native_search = native.function("search_key")
        assert callable(native_parse) and callable(native_normalize)
        assert callable(native_search)
        module = native.load()
        assert module.__unicode_version__ == unicodedata.unidata_version, (
            module.__unicode_version__, unicodedata.unidata_version)
        for text in NORMALIZE_CASES:
            expected = outcome(ref_normalize_digits, text)
            if isinstance(text, str) and any(0xD800 <= ord(c) <= 0xDFFF for c in text):
                # Lone surrogates are not UTF-8: native declines, Python falls back.
                assert native_normalize(text) is None
                continue
            assert outcome(native_normalize, text) == expected, ("native normalize", text)
        for text, page_count in PARSE_CASES:
            expected = outcome(ref_parse_ranges, text, page_count)
            if (isinstance(page_count, int) and
                    not (-(2**63) <= page_count <= 2**63 - 1)):
                # PyO3 converts page_count to i64; the wrapper falls back.
                actual = outcome(native_parse, text, page_count)
                assert actual[0] == "err" and actual[1] == "OverflowError", actual
                continue
            if (isinstance(text, str) and
                    any(0xD800 <= ord(c) <= 0xDFFF for c in text)):
                # Lone surrogates are not UTF-8: native declines via error and
                # the wrapper falls back to Python.
                assert outcome(native_parse, text, page_count)[0] == "err"
                continue
            actual = outcome(native_parse, text, page_count)
            assert actual == expected, ("native parse", text, page_count, expected, actual)
        for text in SEARCH_CASES:
            if isinstance(text, str) and any(0xD800 <= ord(c) <= 0xDFFF for c in text):
                # Lone surrogates are not UTF-8: native declines, Python falls back.
                assert native_search(text) is None
                continue
            expected = outcome(ref_search_key, text)
            actual = outcome(native_search, text)
            assert actual == expected, ("native search_key", repr(text), expected, actual)
        _exhaustive_search_parity(native_search, "direct native")
        assert native.function("missing_function_name") is None
        print("DIRECT NATIVE PARITY OK: %d normalize + %d parse + %d search_key cases" % (
            len(NORMALIZE_CASES), len(PARSE_CASES), len(SEARCH_CASES)))

    # Active path (native when enabled, fallback when disabled).
    check_against_reference("active", exhaustive_search=True)

    # Explicit in-process fallback check: env var disables native.
    previous = os.environ.get(native.DISABLE_ENV)
    try:
        os.environ[native.DISABLE_ENV] = "1"
        assert native.is_available() is False
        assert native.function("parse_ranges") is None
        assert native.function("search_key") is None
        check_against_reference("fallback AJOURY_DISABLE_NATIVE=1")
    finally:
        if previous is None:
            os.environ.pop(native.DISABLE_ENV, None)
        else:
            os.environ[native.DISABLE_ENV] = previous

    # Missing .pyd simulation: loader must swallow ImportError and fall back.
    original_import = native._import_native
    previous = os.environ.get(native.DISABLE_ENV)
    try:
        os.environ.pop(native.DISABLE_ENV, None)

        def _missing():
            raise ModuleNotFoundError(
                "No module named 'ajoubi._native'", name="ajoubi._native")

        native._import_native = _missing
        native.reset()
        assert native.is_available() is False
        assert native.function("parse_ranges") is None
        assert native.function("search_key") is None
        check_against_reference("fallback missing _native.pyd")
    finally:
        native._import_native = original_import
        if previous is None:
            os.environ.pop(native.DISABLE_ENV, None)
        else:
            os.environ[native.DISABLE_ENV] = previous
        native.reset()
    if not native._disabled():
        assert native.is_available() is True

    # split_pdf regression: native enabled vs disabled outputs must match.
    previous = os.environ.get(native.DISABLE_ENV)
    try:
        os.environ.pop(native.DISABLE_ENV, None)
        enabled_counts = run_split_pdf("native_on")
        os.environ[native.DISABLE_ENV] = "1"
        disabled_counts = run_split_pdf("native_off")
    finally:
        if previous is None:
            os.environ.pop(native.DISABLE_ENV, None)
        else:
            os.environ[native.DISABLE_ENV] = previous
    assert enabled_counts == disabled_counts
    print("SPLIT_PDF REGRESSION OK:", enabled_counts)

    # Runtime Unicode table guard: when the interpreter's unicodedata version
    # differs from the native tables, native search_key returns None and the
    # Python fallback runs (verified in a fresh process so the OnceLock is cold).
    if not native._disabled():
        import subprocess
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        guard_code = (
            "import sys, unicodedata\n"
            "sys.path.insert(0, %r)\n"
            "unicodedata.unidata_version = '12.1.0'\n"
            "from ajoubi import native, proc_tasks\n"
            "raw = '  \\u0627\\u0644\\u0645\\u064f\\u062d\\u064e\\u0627\\u0633\\u064e\\u0628\\u064e\\u0629\\u064f 2026 '\n"
            "fn = native.function('search_key')\n"
            "assert fn is not None\n"
            "assert fn(raw) is None\n"
            "assert proc_tasks._search_key(raw) == '\\u0627\\u0644\\u0645\\u062d\\u0627\\u0633\\u0628\\u0647 2026'\n"
            "print('UNICODE VERSION GUARD OK')\n"
        ) % repo_root
        guard_env = os.environ.copy()
        guard_env.pop(native.DISABLE_ENV, None)
        output = subprocess.check_output(
            [sys.executable, "-X", "utf8", "-c", guard_code],
            env=guard_env, text=True)
        assert "UNICODE VERSION GUARD OK" in output

    print("ALL NATIVE PARITY TESTS PASSED")
finally:
    shutil.rmtree(TMP, ignore_errors=True)
