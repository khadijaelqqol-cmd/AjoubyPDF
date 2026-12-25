# -*- coding: utf-8 -*-
"""Phase 3 parity tests: Python-side optimizations keep exact behavior."""
import gc
import os
import random
import sys
import tempfile
from types import SimpleNamespace

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ajoubi.qt_compat import QApplication, QSettings, QImage, QPixmap  # noqa: E402

QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope,
                  tempfile.mkdtemp(prefix="ajouby_p3_qs_"))
app = QApplication.instance() or QApplication([])

import pymupdf as fitz  # noqa: E402

from ajoubi import editing, library  # noqa: E402
from ajoubi.main_window import MainWindow  # noqa: E402

# ----------------------------------------------------------------------
# _norm cache parity (absolute/relative, unhashable/Path-like inputs)
# ----------------------------------------------------------------------
def ref_norm(path):
    return os.path.normcase(os.path.abspath(str(path)))


norm_cases = [
    r"C:\Users\hp\Docs\file.pdf",
    r"c:/users/hp/../hp/Docs/file.pdf",
    r"C:\Users\hp\Docs\\file.pdf",
    r"relative\file.pdf",
    ".",
    r"..\parent\file.pdf",
    r"\\server\share\folder\file.pdf",
    r"C:\ملفات\تقرير ٢٠٢٦.PDF",
    r"C:\Program Files\App\file (1).pdf",
]
for item in norm_cases:
    assert library._norm(item) == ref_norm(item), item
assert library._norm(["a", "b"]) == ref_norm(["a", "b"])
class _PathLike:
    def __str__(self):
        return r"C:\Users\hp\Docs\from-str.pdf"
assert library._norm(_PathLike()) == ref_norm(_PathLike())

# Absolute normalization is cached; relative paths still follow cwd changes.
library._norm_abs.cache_clear()
first = library._norm(r"C:\Users\hp\Docs\file.pdf")
hits_before = library._norm_abs.cache_info().hits
second = library._norm(r"C:\Users\hp\Docs\file.pdf")
assert first == second
assert library._norm_abs.cache_info().hits == hits_before + 1

old_cwd = os.getcwd()
dir_a = tempfile.mkdtemp(prefix="ajouby_p3_norm_a_")
dir_b = tempfile.mkdtemp(prefix="ajouby_p3_norm_b_")
try:
    os.chdir(dir_a)
    norm_a = library._norm("same-relative.pdf")
    os.chdir(dir_b)
    norm_b = library._norm("same-relative.pdf")
    assert norm_a != norm_b, (norm_a, norm_b)
    assert norm_a == os.path.normcase(os.path.join(dir_a, "same-relative.pdf"))
    assert norm_b == os.path.normcase(os.path.join(dir_b, "same-relative.pdf"))
finally:
    os.chdir(old_cwd)
print("NORM CACHE PARITY OK")


# ----------------------------------------------------------------------
# Metadata search-key cache parity + cache invalidation on field changes
# ----------------------------------------------------------------------
def ref_metadata_key(name, path, category):
    return library._search_key(" ".join((
        name, os.path.basename(path), category, os.path.dirname(path),
    )))


meta_cases = [
    ("تقرير المحاسبة المالية 2026.pdf",
     r"C:\Users\hp\Documents\مجموعة التقارير\السنة 2026\تقرير المحاسبة المالية 2026.pdf",
     "تقارير مالية"),
    ("المُحَاسَبَةُ المــَالِيَّةُ ـــ Report.pdf",
     r"D:\أرشيف\٢٠٢٦\المُحَاسَبَةُ المــَالِيَّةُ ـــ Report.pdf", "أرشيف"),
    ("Rapport financier été 2026.pdf",
     r"C:\Users\hp\Documents\Rapports\Rapport financier été 2026.pdf",
     "Rapports financiers"),
    ("STRASSE / Straße / İSTANBUL / ﬁle.pdf",
     r"C:\Data\Straße\ﬁle.pdf", ""),
    ("empty-category.pdf", r"C:\simple\empty-category.pdf", ""),
    ("same.pdf", r"C:\a\same.pdf", "one"),
    ("same.pdf", r"C:\a\same.pdf", "two"),
]
library._metadata_search_key.cache_clear()
for name, path, category in meta_cases:
    expected = ref_metadata_key(name, path, category)
    actual = library._metadata_search_key(name, path, category)
    assert actual == expected, (name, path, category, expected, actual)
hits_before = library._metadata_search_key.cache_info().hits
assert library._metadata_search_key("same.pdf", r"C:\a\same.pdf", "one") == \
    ref_metadata_key("same.pdf", r"C:\a\same.pdf", "one")
assert library._metadata_search_key.cache_info().hits == hits_before + 1
# Different category yields a distinct cache entry/normalized result.
assert library._metadata_search_key("same.pdf", r"C:\a\same.pdf", "one") != \
    library._metadata_search_key("same.pdf", r"C:\a\same.pdf", "two")
print("METADATA SEARCH-KEY CACHE PARITY OK")


# ----------------------------------------------------------------------
# _filtered_items exact result parity across queries/filters/sorts
# ----------------------------------------------------------------------
items = []
names = [
    "تقرير المحاسبة المالية 2026.pdf",
    "المُحَاسَبَةُ المَالِيَّةُ ٢٠٢٦.pdf",
    "Rapport financier été 2026.pdf",
    "STRASSE Straße report.pdf",
    "invoice-report-2026.pdf",
    "عقد إيجار 2026.pdf",
    "ملف بدون فئة.pdf",
    "duplicate.pdf",
]
cats = ["تقارير مالية", "تقارير مالية", "Rapports", "Rapports",
        "Invoices", "عقود", "", "عقود"]
for i in range(48):
    base = names[i % len(names)]
    name = "%s %d.pdf" % (base[:-4], i)
    cat = cats[i % len(cats)]
    path = "C:\\Users\\hp\\Documents\\%s\\%s" % (cat or "عام", name)
    items.append({
        "name": name,
        "path": path,
        "category": cat,
        "added": "2026-%02d-%02d" % ((i % 12) + 1, (i % 28) + 1),
        "pages": (i % 7) + 1,
        "size": 1000 + i,
        "favorite": bool(i % 4 == 0),
    })
items[5]["name"] = "duplicate.pdf"
items[6]["name"] = "duplicate.pdf"


def ref_filtered(fake):
    query = library._search_key(fake.search.text())
    tokens = query.split()
    content_ready = (fake.content_btn.isChecked() and
                     fake._content_query == query and bool(tokens))
    flt = fake.category.currentData() or library.FILTER_ALL
    rows = []
    for item in fake.store.items:
        category = item.get("category") or ""
        if flt == library.FILTER_FAV and not item.get("favorite"):
            continue
        if flt == library.FILTER_NONE and category:
            continue
        if flt not in (library.FILTER_ALL, library.FILTER_FAV,
                       library.FILTER_NONE) and category != flt:
            continue
        if tokens:
            haystack = ref_metadata_key(
                item["name"], item["path"], category)
            metadata_ok = all(token in haystack for token in tokens)
            content_ok = content_ready and item["path"] in fake._content_matches
            if not (metadata_ok or content_ok):
                continue
        rows.append(item)
    if fake._sort.startswith("name"):
        rows.sort(key=lambda it: (os.path.splitext(it["name"])[0].casefold(),
                                  it["name"].casefold()),
                  reverse=fake._sort == "name_desc")
    else:
        rows.sort(key=lambda it: (it.get("added") or "",
                                  it["name"].casefold()),
                  reverse=fake._sort == "date_desc")
    return rows


queries = [
    "", "محاسبة 2026", "المحاسبة المالية", "المُحَاسَبَةُ المَالِيَّةُ ٢٠٢٦",
    "Rapport 2026", "strasse", "STRASSE", "invoice report",
    "عقد إيجار", "لا نتائج", "٢٠٢٦", "été",
]
filters = [library.FILTER_ALL, library.FILTER_FAV, library.FILTER_NONE,
           "تقارير مالية", "Invoices", ""]
sorts = ["date_desc", "date_asc", "name_asc", "name_desc"]
checked = 0
for query in queries:
    for flt in filters:
        for sort in sorts:
            for content in (False, True):
                fake = SimpleNamespace()
                fake.search = SimpleNamespace(text=lambda q=query: q)
                fake.content_btn = SimpleNamespace(isChecked=lambda c=content: c)
                fake.category = SimpleNamespace(currentData=lambda f=flt: f)
                fake._sort = sort
                fake.store = SimpleNamespace(items=items)
                qkey = library._search_key(query)
                fake._content_query = qkey if content else ""
                if content and qkey.split():
                    fake._content_matches = {
                        it["path"] for idx, it in enumerate(items) if idx % 3 == 0}
                else:
                    fake._content_matches = set()
                actual = library.LibraryDialog._filtered_items(fake)
                expected = ref_filtered(fake)
                assert [id(x) for x in actual] == [id(x) for x in expected], (
                    query, flt, sort, content)
                checked += 1
assert checked == len(queries) * len(filters) * len(sorts) * 2
print("LIBRARY FILTER PARITY OK: %d combinations" % checked)


# ----------------------------------------------------------------------
# editing.hit_test parity (random, inverted boxes, ties, duck types)
# ----------------------------------------------------------------------
_KIND_ORDER = editing._KIND_ORDER


def ref_hit_test(elements, point, tolerance=2.0):
    p = fitz.Point(point)
    best, best_score = None, -1
    for el in elements:
        r = el.rect()
        if (r.x0 - tolerance <= p.x <= r.x1 + tolerance and
                r.y0 - tolerance <= p.y <= r.y1 + tolerance):
            score = _KIND_ORDER.get(el.kind, 0) * 1_000_000
            score -= r.get_area()
            if score > best_score:
                best, best_score = el, score
    return best


rng = random.Random(20261220)
kinds = ["text", "image", "shape", "annotation", "font", "unknown"]
els = []
for i in range(300):
    x0 = rng.uniform(-100, 550)
    y0 = rng.uniform(-100, 750)
    x1 = rng.uniform(-100, 550)
    y1 = rng.uniform(-100, 750)
    if i % 7 == 0:          # exact zero-area / inverted edge cases
        x1, y1 = x0, y0
    els.append(editing.Element(rng.choice(kinds), (x0, y0, x1, y1)))
# Exact score ties must keep the first matching element.
els.append(editing.Element("text", (10, 10, 50, 50)))
els.append(editing.Element("text", (10, 10, 50, 50)))
els.append(editing.Element("annotation", (10, 10, 50, 50)))
points = [
    fitz.Point(10, 10), fitz.Point(50, 50), (10, 10), [30, 30],
    fitz.Point(-100, -100), fitz.Point(550, 750), fitz.Point(0, 0),
]
for _ in range(1200):
    points.append(fitz.Point(rng.uniform(-150, 600), rng.uniform(-150, 800)))
for tolerance in (2.0, 0.0, 5.5, -0.5):
    for pt in points:
        expected = ref_hit_test(els, pt, tolerance)
        actual = editing.hit_test(els, pt, tolerance)
        assert actual is expected, (pt, tolerance, expected, actual)


class _DuckElement:
    def __init__(self, kind, bbox):
        self.kind = kind
        self._bbox = bbox
    def rect(self):
        return fitz.Rect(*self._bbox)


class _RectOverride(editing.Element):
    def rect(self):
        x0, y0, x1, y1 = self.bbox
        return fitz.Rect(x0 - 5, y0 - 5, x1 + 5, y1 + 5)


duck = [_DuckElement("text", (10, 10, 30, 30)),
        _DuckElement("image", (20, 20, 40, 40))]
sub = [_RectOverride("text", (100, 100, 110, 110))]
for custom in (duck, sub):
    for pt in (fitz.Point(15, 15), fitz.Point(25, 25), fitz.Point(97, 97),
               fitz.Point(112, 112)):
        assert editing.hit_test(custom, pt) is ref_hit_test(custom, pt)
print("HIT_TEST PARITY OK: 300+ elements, 4 tolerances, duck/custom elements")


# ----------------------------------------------------------------------
# Pixmap direct conversion parity + lifetime
# ----------------------------------------------------------------------
def ref_pix_to_pixmap(pix):
    fmt = QImage.Format_RGBA8888 if pix.alpha else QImage.Format_RGB888
    samples = pix.samples
    img = QImage(samples, pix.width, pix.height, pix.stride, fmt)
    return QPixmap.fromImage(img.copy())


for alpha in (False, True):
    color = (fitz.csRGB, fitz.IRect(0, 0, 64, 48), alpha)
    px = fitz.Pixmap(*color)
    px.set_rect(px.irect, (12, 34, 56, 78) if alpha else (12, 34, 56))
    direct = MainWindow._pix_to_qpixmap(None, px)
    reference = ref_pix_to_pixmap(px)
    assert not direct.isNull() and direct.size() == reference.size()
    assert direct.toImage() == reference.toImage()
    before = direct.toImage().copy()
    del px, reference
    gc.collect()
    # The returned QPixmap must own its pixels after the source pixmap dies.
    img = direct.toImage()
    assert img == before
    assert img.pixelColor(0, 0).alpha() == (78 if alpha else 255)
    del direct, before, img
    gc.collect()
print("PIXMAP CONVERSION PARITY OK: RGB + RGBA, detached lifetime")

print("ALL PHASE 3 OPTIMIZATION TESTS PASSED")
